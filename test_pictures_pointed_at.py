"""A request that points at the pictures above gets those, whoever posted them, and no picture without the character becomes evidence."""
import json

import pytest

import fish_bot
from test_fish_bot import PNG, ROOM, USER, FakeMatrix, event, make_bot, picture
from test_record_source import ASKER, MINUTE, MORNING, OTHER, desk  # noqa: F401

CARD = "@idsbot:example"
ASKED = "大肥鱼，把以上四张画片，均加入珍中的⿰飠旋"
FOUR = [f"mxc://example/four{number}" for number in range(1, 5)]
JOKE, STICKER = "mxc://example/joke", "mxc://example/sticker"


@pytest.mark.parametrize("text, many", [
    (ASKED, 4), ("上面两张图加一下", 2), ("这四张图都加", 4), ("以上图片均加入", -1), ("上面這幾張圖", -1), ("上面一张图", 1), ("以上十二張圖", 12),
    ("add the four pictures above", 4), ("add the last 3 images", 3), ("add the pictures above", -1),
    ("上の4枚を追加して", 4), ("위 사진 네 장 추가", 4), ("thêm 4 ảnh ở trên", 4),
    ("以上四個字都加", 0), ("昨天的以上四张", 0), ("这张图", 0), ("桌上两张图", 0), ("这两个图书馆", 0), ("以上三點", 0), ("马上三张", 0), ("last two weeks", 0),
    ("他说「以上四张」", 0), ("以上四张均加入", 4), ("the above two pictures", 2), ("上の写真を全部追加して", -1), ("위 사진들을 모두 추가해 줘", -1),
    ("thêm tất cả ảnh ở trên", -1), ("Add the four pictures above; the earlier photo is unrelated.", 4), ("上面四张图加入，之前那张不要", 4),
    ("Put the caption above two pictures on the webpage.", 0), ("以上三張表格請填完", 0), ("この二枚の切符の値段を教えて", 0),
])
def test_a_message_says_how_many_pictures_above_it_means(text, many):
    assert fish_bot.pictures_pointed_at(text) == many


@pytest.fixture
def logged(tmp_path):
    """The lines of 2 January 2027: a joke picture and a sticker of the asker, then four photos of another member."""
    matrix = FakeMatrix()
    matrix.pictures = {media: PNG for media in (*FOUR, JOKE, STICKER, "mxc://example/card", "mxc://example/more")}
    bot, _, store = make_bot(tmp_path, matrix=matrix)
    start = fish_bot.now_ms() - 400_000

    def post(media, sender, second, *, sticker=False):
        bot.ingest(ROOM, picture(f"${media[14:]}", sender=sender, url=media, ts=start + second * 1000, sticker=sticker), backfilled=False)

    for number in range(40):
        bot.ingest(ROOM, event(f"line {number}", event_id=f"$l{number}", sender=OTHER, ts=start - 900_000 + number), backfilled=False)
    post(STICKER, ASKER, 0, sticker=True)
    post(JOKE, ASKER, 236)
    for number, media in enumerate(FOUR):
        post(media, OTHER, 257 + number)

    def ask(body=ASKED, **more):
        bot.ingest(ROOM, {**event(body, event_id="$ask", sender=ASKER, ts=start + 361_000), **more}, backfilled=False)
        rows = store.context(ROOM, fish_bot.now_ms(), 20)
        at = next(index for index, row in enumerate(rows) if row["event_id"] == "$ask")
        return [rows[index]["media"] for index, _ in bot.pictures(rows, fish_bot.IMAGES_CALLED, stop_at_bot=True, trigger=at)]

    return ask, post, store


def test_the_four_pictures_above_are_the_ones_she_sees(logged):
    ask, _, _ = logged
    assert ask() == FOUR


def test_pictures_without_a_number_are_those_posted_together_last(logged):
    ask, _, _ = logged
    assert ask("以上图片均加入") == FOUR


def test_four_posted_together_are_meant_also_when_another_picture_and_a_card_followed(logged):
    ask, post, _ = logged
    post("mxc://example/more", ASKER, 300)
    post("mxc://example/card", CARD, 310)
    assert ask() == FOUR


def test_with_fewer_pictures_than_named_she_sees_what_she_saw_before(logged):
    ask, _, store = logged
    assert JOKE in ask("把以上九张图加入") and store.pictures_above(ROOM, "$ask", USER) == []


def test_an_older_request_for_fewer_does_not_take_pictures_away(logged):
    ask, _, store = logged
    store.add_event("$two", ROOM, OTHER, fish_bot.now_ms() - 60_000, "上面两张图加一下", "", backfilled=False)
    assert ask() == FOUR


def test_a_question_that_points_at_nothing_keeps_the_askers_own_picture(logged):
    ask, _, _ = logged
    assert JOKE in ask("大肥鱼，这是什么字")


def test_only_the_pictures_pointed_at_go_on_the_record(desk):  # noqa: F811
    _, _, say, write = desk
    say("$joke", ASKER, MORNING + MINUTE, "[image] j.jpg", media=JOKE)
    for number, media in enumerate(FOUR):
        say(f"$f{number}", OTHER, MORNING + MINUTE + 20_000 + number, "[image] f.jpg", media=media)
    say("$four", ASKER, MORNING + 2 * MINUTE, ASKED)
    answer, written = write("$four", pictures=[{"url": JOKE}])
    assert written is None and JOKE in answer["error"] and all(media in answer["error"] for media in FOUR)
    answer, written = write("$four", pictures=[{"url": FOUR[0]}])
    assert "error" not in answer and written["pictures"] == [{"url": FOUR[0]}]
    say("$extra", OTHER, MORNING - 600 * MINUTE, "[image] e.jpg", media="mxc://example/extra")
    say("$link", ASKER, MORNING + 3 * MINUTE, f"還有這個 https://matrix.to/#/{ROOM}/$extra")
    answer, written = write("$four", pictures=[{"url": "mxc://example/extra"}])
    assert "error" not in answer and written["pictures"] == [{"url": "mxc://example/extra"}]


@pytest.mark.parametrize("note", [
    "渚所貼之戲圖，丫頭捧桶傾油入口，取「油」之意，並不寫字形；依渚所命並附為證。", "圖中無字", "圖中無字！", "The picture shows no character."])
def test_a_picture_that_shows_no_character_by_its_own_note_is_no_evidence(desk, note):  # noqa: F811
    _, _, say, write = desk
    say("$page", ASKER, MORNING + MINUTE, "[image] p.jpg", media=JOKE)
    answer, written = write("$ask", pictures=[{"url": JOKE}], note=note)
    assert answer == {"error": fish_bot.NO_GLYPH_NOTE} and written is None


@pytest.mark.parametrize("note, marks", [("攤車招牌上的「旋」仍作通行寫法，未寫飠旁", None), ("此頁無字頭，釋義在下", None), ("圖中並非沒有字。", None), ("文字が見えないわけではない。", None),
    ("This does not show the character clearly, but the strokes are legible.", None), ("左圖無字，右圖見此字", [[0.1, 0.1, 0.2, 0.2]])])
def test_a_note_about_something_else_keeps_its_picture(desk, note, marks):  # noqa: F811
    _, _, say, write = desk
    say("$page", ASKER, MORNING + MINUTE, "[image] p.jpg", media=JOKE)
    answer, written = write("$ask", pictures=[{"url": JOKE, **({"marks": marks} if marks else {})}], note=note)
    assert "error" not in answer and json.dumps(JOKE) in json.dumps(written)
