"""A record takes a picture from the talk it is asked for in, and a via names who wrote the quoted message."""

import json

import pytest

import fish_bot
from test_fish_bot import MEMBER, PNG, ROOM, USER, FakeMatrix, asked_bot, compendium_lookup

ASKER, OTHER = "@telegram_1:example", "@qq_2:example"
SUTRA, PAGE = "mxc://example/sutra", "mxc://example/page"
MINUTE = 60_000
START = 1_798_349_568_000  # 27 December, 14:32
MORNING = START + 1180 * MINUTE
ASKED = "魚 犭梨犭蘇 昨天你說加 是不是沒加到珍字集覽"
POST = ("記下了。⿰犭梨和⿰犭蘇在珍字集覽裏都還沒有，字庫裏也查不到。我對過原書，字形清楚：曲木藏堯《西南夷族考察記》（拔提書店，1934年5月）"
        "第4頁「其他有所謂水田，⿰犭梨⿰犭蘇，獏狻，曲曲烏夷等族」，第5頁又見三次。")


@pytest.fixture
def desk(tmp_path, monkeypatch):
    lookup, server, store = compendium_lookup(tmp_path, monkeypatch)
    lookup.bot_user_id, lookup.caller, lookup.matrix = USER, ASKER, FakeMatrix()
    lookup.matrix.download = lambda _mxc: PNG
    for user, name in ((ASKER, "NGWU YOH"), (OTHER, "渚"), (USER, "大肥魚")):
        store.set_display_name(ROOM, user, name)
    store.set_identity("Misura", aliases=["NGWU YOH", "NGWO YONG"])
    store.set_identity("渚", aliases=["Sylvan"])

    def say(event_id, sender, at, body, *, media="", reply_to=""):
        store.add_event(event_id, ROOM, sender, at, body, "m.image" if media else "m.text", backfilled=False, media=media, reply_to=reply_to)

    def write(request, **sighting):
        lookup.request_events = [request]
        answer = lookup.run("rare_add_sighting", {"record": "R+06C2", "place": "第4頁", **sighting})
        row = store.db.execute("SELECT arguments FROM compendium_writes ORDER BY id DESC LIMIT 1").fetchone()
        return answer, json.loads(row[0]) if row else None

    say("$sutra", ASKER, START, "[image] image.jpg", media=SUTRA, reply_to="$gone")
    say("$post", USER, START + 200 * MINUTE, POST)
    say("$ask", ASKER, MORNING, ASKED)
    return lookup, store, say, write


def test_the_picture_of_another_talk_stays_off_the_record_and_the_quoted_post_keeps_its_writer(desk):
    _, _, _, write = desk
    answer, written = write("$ask", pictures=[{"url": SUTRA}],
                            vias=[{"author": "NGWU YOH", "quote": POST, "pictures": [SUTRA]}])
    assert "no picture was added" in answer["left_out"] and "大肥魚" in answer["writers_corrected"][0]
    assert "mxc://" not in json.dumps(written)
    assert written["vias"] == [{"author": "大肥魚", "quote": POST}] and written["place"] == "第4頁"


def test_a_right_picture_beside_a_foreign_one_is_kept_and_not_denied(desk):
    _, _, say, write = desk
    say("$page", ASKER, MORNING + MINUTE, "[image] page.jpg", media=PAGE)
    answer, written = write("$ask", pictures=[{"url": SUTRA}, {"url": PAGE}])
    assert written["pictures"] == [{"url": PAGE}] and SUTRA in answer["left_out"] and "no picture was added" not in answer["left_out"]


def test_with_a_picture_of_its_own_the_request_is_sent_back_once(desk):
    _, _, say, write = desk
    say("$page", OTHER, MORNING - 60 * MINUTE, "[image] page.jpg", media=PAGE)
    say("$add", ASKER, MORNING + MINUTE, "加這個", reply_to="$page")
    answer, written = write("$add", pictures=[{"url": SUTRA}])
    assert PAGE in answer["error"] and SUTRA in answer["error"] and written is None
    answer, written = write("$add", pictures=[{"url": PAGE}])
    assert "left_out" not in answer and written["pictures"] == [{"url": PAGE}]


@pytest.mark.parametrize("lines, request_id, theirs", [
    # The picture is answered through a line of text, whoever posted it and however long ago.
    ([("$page", OTHER, -300, "[image] p.jpg", PAGE, ""), ("$is", OTHER, -200, "⿰惠羽", "", "$page"), ("$add", ASKER, 1, "加", "", "$is")], "$add", [PAGE]),
    # Text and picture sent together: QQ and Telegram send them as two messages.
    ([("$page", ASKER, 2, "[image] p.jpg", PAGE, ""), ("$add", ASKER, 1, "入珍 第4頁", "", "")], "$add", [PAGE]),
    # A bare 「加」 after a picture that somebody just posted.
    ([("$page", OTHER, -1, "[image] p.jpg", PAGE, ""), ("$add", ASKER, 1, "@大肥魚，加", "", "")], "$add", [PAGE]),
    # A link to the message with the picture.
    ([("$page", OTHER, -300, "[image] p.jpg", PAGE, ""), ("$add", ASKER, 1, f"加 https://matrix.to/#/{ROOM}/$page?via=example", "", "")], "$add", [PAGE]),
    ([("$old:example.org", OTHER, -300, "[image] p.jpg", PAGE, ""), ("$add", ASKER, 1, f"加 https://matrix.to/#/{ROOM}/$old:example.org?via=a", "", "")],
     "$add", [PAGE]),
    # The source follows while she works, also for yesterday's matter.
    ([("$page", OTHER, -300, "[image] p.jpg", PAGE, ""), ("$more", ASKER, 1, f"出處 https://matrix.to/#/{ROOM}/$page", "", "")], "$ask", [PAGE]),
    # Yesterday's matter is not the picture that happens to stand above the request.
    ([("$page", OTHER, -1, "[image] p.jpg", PAGE, "")], "$ask", []),
    # An answer to a line without a picture names that line.
    ([("$page", OTHER, -1, "[image] p.jpg", PAGE, ""), ("$add", ASKER, 1, "加", "", "$post")], "$add", []),
    # The talk went on for some minutes between the picture and the request, and her answer and the IDS bot's card came between.
    ([("$page", OTHER, -300, "[image] p.jpg", PAGE, ""), ("$is", ASKER, -9, "這個字是⿰惠羽", "", "$page"),
      ("$card", "@idsbot:example", -1, "[image] ⿰惠羽", "mxc://example/card", "$is"), ("$add", ASKER, 1, "那就入珍吧", "", "")], "$add", [PAGE]),
    ([("$page", OTHER, -9, "[image] p.jpg", PAGE, ""), ("$own", USER, -2, "[image] pdf-page-9.png", "mxc://example/own", ""),
      ("$card", "@idsbot:example", -1, "[image] ⿰惠羽", "mxc://example/card", ""), ("$add", ASKER, 1, "加", "", "")], "$add", [PAGE]),
    # The picture a request answers rules out the one the same person asked about a little earlier.
    ([("$page", OTHER, -300, "[image] p.jpg", PAGE, ""), ("$before", ASKER, -5, "加", "", "$sutra"), ("$add", ASKER, 1, "加", "", "$page")], "$add", [PAGE]),
    # Long before.
    ([("$page", OTHER, -30, "[image] p.jpg", PAGE, ""), ("$add", ASKER, 1, "加", "", "")], "$add", []),
])
def test_which_pictures_belong_to_a_request(desk, lines, request_id, theirs):
    _, store, say, _ = desk
    for event_id, sender, minutes, body, media, reply_to in lines:
        say(event_id, sender, MORNING + minutes * MINUTE, body, media=media, reply_to=reply_to)
    assert store.request_pictures(ROOM, [request_id], USER) == theirs


def test_one_caller_who_speaks_of_yesterday_does_not_close_the_talk_of_another(desk):
    _, store, say, _ = desk
    say("$page", "@third:example", MORNING - 2 * MINUTE, "[image] p.jpg", media=PAGE)
    say("$add", OTHER, MORNING + MINUTE, "加")
    assert store.request_pictures(ROOM, ["$ask", "$add"], USER) == [PAGE]


def test_an_edit_whose_only_picture_is_foreign_leaves_the_pictures_of_the_record():
    kept = fish_bot.keep_pictures({"sighting": 1, "pictures": [{"url": SUTRA}], "vias": [{"pictures": []}]}, lambda _url: False)
    assert kept == {"sighting": 1, "vias": [{"pictures": []}]}
    assert fish_bot.keep_pictures({"pictures": ["https://example.org/a.jpg", SUTRA]}, lambda _url: False) == {"pictures": ["https://example.org/a.jpg"]}


@pytest.mark.parametrize("author, quote, written", [
    ("Misura", "昨天你說加 是不是沒加到珍字集覽", "Misura"),            # A registered second name of the writer.
    ("渚", "昨天你說加 是不是沒加到珍字集覽", "Misura"),
    ("@someone_on_x", "昨天你說加 是不是沒加到珍字集覽", "@someone_on_x"),  # Nobody of the chat: a passed-on post.
    ("渚", "I found this character on page four of the old book.", "Misura"),
    ("Sylvan", "這個字在贛州的族譜裏見過", "Sylvan"),                    # The same with another of the writer's names.
    ("渚", "加", "渚"),                                               # Too short to find its message by.
    ("渚", "這句話沒有人在這個房間裏說過", "渚"),
    ("渚", "這個字在贛州的族譜裏見過", "渚"),                            # A passed-on talk names its writer.
])
def test_the_via_names_the_writer_of_the_quoted_message(desk, author, quote, written):
    _, _, say, write = desk
    say("$bundle", ASKER, MORNING - MINUTE, "群聊記錄\n渚: 這個字在贛州的族譜裏見過")
    say("$english", ASKER, MORNING - MINUTE, "I found this character on\npage four of the old book.")
    answer, row = write("$ask", vias=[{"author": author, "quote": quote}])
    assert row["vias"][0]["author"] == written and ("writers_corrected" in answer) == (author != written)


def test_a_turn_knows_the_messages_of_its_request(tmp_path, monkeypatch):
    bot, _ = asked_bot(tmp_path, monkeypatch, [
        ("@else:example", "[image] other.png", ""), (USER, "好", ""), (MEMBER, "[image] page.png", ""), (MEMBER, "⿰惠羽 入珍", "")])
    assert "$e3" in bot.lookup.request_events
    assert bot.store.request_pictures(ROOM, bot.lookup.request_events) == ["mxc://example/2"]
