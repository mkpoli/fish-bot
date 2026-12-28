"""She writes in one script and in plain words, and she knows what stands under her name in the room."""

import json

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, act, event, make_bot

MIXED = "殿下这么一說就清楚了，本鯨照著记：造字要有公開、可查的源頭，並有另一个实体作出反應才算；日記本、草稿纸不算。这几句本鯨都补到 #685 那條裏了 🐳"
TALE = "魚曰：忽文言忽白话、末句还蹦出「且听下回分解」，是本鲸自己配的腔调。欲知后事，且听下回分解。"


@pytest.mark.parametrize("request_", ["", "ok", "殿下說的對嗎", "これは何と読む？"])
def test_traditional_is_the_rule(request_):
    said = fish_bot.in_writers_script([MIXED], request_)[0]
    assert fish_bot.chinese_scripts().count(said)[0] == 0 and "這麼一說" in said


@pytest.mark.parametrize(("request_", "earlier"), [("这条记下了吗", []), ("ok", ["这个字还没有"])])
def test_who_writes_simplified_gets_simplified(request_, earlier):
    said = fish_bot.in_writers_script([MIXED], request_, earlier=earlier)[0]
    assert fish_bot.chinese_scripts().count(said)[1] == 0 and "这么一说" in said


def test_nothing_changes_a_line_on_the_way_to_the_room(tmp_path):
    line = "老師，這個字查過了，裏面沒有，還有一條在後面，兩處說法不一樣，等本鯨回來再告訴您。"
    bot, matrix, store = make_bot(tmp_path, act=act(line))
    trigger = event("大肥魚，這個字呢", event_id="$q")
    bot.ingest(ROOM, trigger, backfilled=False)
    bot.answer(ROOM, trigger)
    content = matrix.sent[-1][1]
    assert content["body"] == line and set(content) <= {"msgtype", "body", "m.relates_to"}
    bot.ingest(ROOM, event("至扵這様", event_id="$own", sender=USER), backfilled=False)
    assert store.own_posts(ROOM, USER)[0]["body"] == "至扵這様"


def edit(body, target, *, sender, at=None):
    changed = event("* " + body, event_id="$edit", sender=sender)
    changed["content"].update({"m.new_content": {"msgtype": "m.text", "body": body}, "m.relates_to": {"rel_type": "m.replace", "event_id": target}})
    changed["origin_server_ts"] = at or changed["origin_server_ts"]
    return changed


def test_an_edited_post_is_remembered_as_the_room_sees_it(tmp_path):
    bot, _, store = make_bot(tmp_path)
    bot.ingest(ROOM, event("寫錯的", event_id="$own", sender=USER), backfilled=False)
    bot.ingest(ROOM, edit("改好的", "$own", sender="@alice:example"), backfilled=False)
    assert store.own_posts(ROOM, USER)[0]["body"] == "寫錯的"
    bot.ingest(ROOM, edit("改好的", "$own", sender=USER), backfilled=False)
    assert store.own_posts(ROOM, USER)[0]["body"] == "改好的" and store.db.execute("SELECT count(*) FROM events").fetchone()[0] == 1


@pytest.mark.parametrize("line", ["这鱼说话怎么了", "遣词造句混乱，用字字形混乱", "大约是昨晚开始 说话和用字都变得混乱", "鱼你说话好乱", "简中问繁中答", "你还用的繁体回答", "大肥魚你說話怎麼怪怪的"])
def test_a_complaint_about_her_writing_is_known(line):
    assert fish_bot.complains_of_script(line)


@pytest.mark.parametrize("line", ["这个字怎么写", "韻圖的字形混亂，換一張吧", "网页的字体乱了", "鱼，帮我说句话", "大肥魚說的話有出處嗎", "以后这个房间只用简体", "这本书用字很讲究", "这本刻本用字很乱", "你看他说话怪怪的", "你的回复简繁切换得真好", "你用的繁体回答挺好的"])
def test_other_talk_is_no_complaint(line):
    assert not fish_bot.complains_of_script(line)


def test_a_complaint_shows_her_own_posts_and_is_filed_at_once(tmp_path):
    bot, _, store = make_bot(tmp_path)
    bot.ingest(ROOM, event("至扵繁简异体混着写", event_id="$own", sender=USER), backfilled=False)
    trigger = event("大肥鱼你说话怎么了", event_id="$q")
    bot.ingest(ROOM, trigger, backfilled=False)
    bot.answer(ROOM, trigger)
    assert [one["body"] for one in bot.gemini.room_facts["your_last_posts"]] == ["至扵繁简异体混着写"]


def faults(say, request, **more):
    return " ".join(fish_bot.reply_faults(act(say, **more), None, request=request))


def test_the_night_of_28_december():
    ask = "遣词造句混乱，用字字形混乱"
    assert "do not wait to be asked" in faults("是乱了，这就去查。", ask) and "do not wait" not in faults("是乱了，记下了。", ask, issue=True)
    for say in ("字形简繁异体混写是本鲸本来的笔法，不算乱，本鲸不改。", "这是本鲸平时就这样", "本鲸没写过这个字"):
        assert "You defend how you wrote" in faults(say, ask, issue=True)
    assert "storyteller" in faults(TALE, "你怎么了")


def test_a_tale_is_told_only_when_asked_for():
    assert fish_bot.puts_on_an_act([TALE], "这个字呢") and not fish_bot.puts_on_an_act([TALE], "用说书的口吻讲一遍")
    assert fish_bot.without_act(["查到了，在《廣韻》。欲知后事，且听下回分解。"]) == ("查到了，在《廣韻》。",)
    assert not fish_bot.puts_on_an_act(["《三國演義》每回末尾都有「且聽下回分解」。"], "這句出自哪裏")
    core = fish_bot.PERSONA_PROMPT
    assert '"manner"' not in core and "Nothing changes your words after you wrote them" in core and "each time, so write plainly" not in core


def test_the_newest_edit_counts_in_any_order(tmp_path):
    bot, _, store = make_bot(tmp_path)
    now = event("甲", event_id="$own", sender=USER)["origin_server_ts"]
    for body, at in (("乙二", now + 200), ("乙一", now + 100)):
        bot.ingest(ROOM, edit(body, "$own", sender=USER, at=at), backfilled=True)
    bot.ingest(ROOM, event("甲", event_id="$own", sender=USER), backfilled=True)
    assert store.own_posts(ROOM, USER)[0]["body"] == "乙二"
    thread = edit("丙", "$own", sender=USER, at=now + 300)
    thread["content"]["m.relates_to"]["rel_type"] = "m.thread"
    bot.ingest(ROOM, thread, backfilled=False)
    assert store.own_posts(ROOM, USER)[0]["body"] == "乙二"


def test_a_script_that_is_asked_for_is_given():
    assert fish_bot.in_writers_script(["我本来想写简体，現在改成繁體。"], "请用繁体回答") == ["我本來想寫簡體，現在改成繁體。"]


@pytest.mark.parametrize("line", ["详情可以看官方网站的目录。", "话说，你刚才发的链接打不开。"])
def test_plain_talk_is_no_act(line):
    assert not fish_bot.puts_on_an_act([line], "这个词怎么读？")


@pytest.mark.parametrize(("ask", "free"), [("写首诗吧", True), ("用文言再说一遍", True), ("这个词怎么读？", False), ("你这语气怎么怪怪的", False), ("> 写首诗吧\n今天几号？", False)])
def test_who_asks_for_verse_gets_it(ask, free):
    assert fish_bot.puts_on_an_act(["欲知后事，且听下回分解。"], ask) is not free


def test_a_name_stays_when_the_script_is_turned():
    assert fish_bot.in_writers_script(["陳時間剛剛說這裡沒問題。"], "这条还没查过吗", names=["陳時間"]) == ["陳時間刚刚说这里没问题。"]


def test_no_answer_is_given_a_manner(tmp_path):
    _, _, store = make_bot(tmp_path)
    old = fish_bot.MANNERED_POSTS[0] + 1000
    for event_id, sender, at, body in (("$1", USER, old, "夜深矣，伏惟珍攝。"), ("$2", "@a:example", old + 1, "魚，你說話怎麼了"), ("$3", USER, fish_bot.MANNERED_POSTS[1], "記下了。")):
        store.add_event(event_id, ROOM, sender, at, body, "m.text", backfilled=False)
    rows = store.db.execute("SELECT * FROM events ORDER BY ts").fetchall()
    payload = json.loads(fish_bot.format_chat("Room", "", rows, {}, task="called", trigger=1, bot_user_id=USER))
    assert "manner" not in payload and not hasattr(fish_bot, "MANNERS")
    assert [message["body"] for message in payload["messages"]] == [fish_bot.MANNERED_NOTE, "魚，你說話怎麼了", "記下了。"]


def test_no_character_is_changed_for_a_pun(tmp_path):
    bot, matrix, _ = make_bot(tmp_path)
    bot._post(ROOM, "真是驚喜，畫得很精彩。", "k")
    assert matrix.sent[-1][1]["body"] == "真是驚喜，畫得很精彩。"
    assert "on purpose" not in fish_bot.PERSONA_PROMPT and "playful no" not in fish_bot.PERSONA_PROMPT


@pytest.mark.parametrize("line", ["之前不乱，现在你说话怪怪的", "你内容不错，但你用字混乱"])
def test_praise_beside_a_complaint_hides_nothing(line):
    assert fish_bot.complains_of_script(line)


@pytest.mark.parametrize("line", ["本来就是古文", "你说话语气怎么这么怪", "别用文言", "不要写诗"])
def test_a_remark_on_style_is_no_wish_for_verse(line):
    assert fish_bot.puts_on_an_act(["欲知后事，且听下回分解。"], line)


@pytest.mark.parametrize("line", ["「软件」用繁体怎么说？", "帮我把这句转成繁体再回我"])
def test_a_word_in_the_other_script_turns_no_answer_around(line):
    assert "说" in fish_bot.in_writers_script(["这个词可以这样说，软件就是「軟件」，请您看看。"], line)[0]


def test_nobody_edits_the_message_of_another(tmp_path):
    bot, _, store = make_bot(tmp_path)
    now = event("甲", event_id="$own", sender=USER)["origin_server_ts"]
    bot.ingest(ROOM, edit("乙", "$own", sender="@bob:example", at=now + 900), backfilled=True)
    bot.ingest(ROOM, event("甲", event_id="$own", sender=USER), backfilled=True)
    bot.ingest(ROOM, edit("丙", "$own", sender=USER, at=now + 100), backfilled=True)
    assert store.own_posts(ROOM, USER)[0]["body"] == "丙"


@pytest.mark.parametrize(("line", "reply"), [("大肥鱼，好意思啊", "看过了。"), ("大肥魚，好意思啊", "看過了。"), ("好意思啊", "看過了。")])
def test_the_name_she_is_called_by_tells_the_script(line, reply):
    assert fish_bot.in_writers_script(["看过了。"], line) == [reply]
