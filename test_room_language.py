"""The language of the lines she has ready: that of the message, else of what its writer wrote before, else of the room."""

import pytest

import fish_bot
from test_fish_bot import ROOM, event, make_bot, sent_texts

ZHUANG = "byal laaux feiz，yawj caz https://han.mkpo.li/abbreviations?lang=zh-Hant&c=4EBA gij lawz mbouj dwg ryakuji？"


@pytest.mark.parametrize(("line", "language"), [
    (ZHUANG, "zh-Hans"),
    ("[image] E5327BB85C1909BD752FFEBA68B0CB69.jpg", "zh-Hans"),
    ("大肥鱼，看下能不能切这本书，chữ Nôm mới ，1932年的书", "zh-Hans"),
    ("> Can you please look at this one\n\n👍🏻", "zh-Hans"),
    ("字", "zh-Hans"),
    ("這個字怎麼讀", "zh-Hant"),
    ("Can you check why this glyph is missing?", "en"),
    ("hello", "en"),
    ("Hello! I'm Kariwa Maki!", "en"),
    ("No, wrong link", "en"),
    ("Doesn't work anymore", "en"),
    ("[image] this one is wrong, please fix it", "en"),
    ("[image] 這個字切錯了，幫忙開個 issue", "zh-Hant"),
    ("[image] image", "zh-Hans"),
    ("查「說」字", "zh-Hans"),
    ("この字は何と読みますか", "ja"),
    ("이 글자는 어떻게 읽어요?", "ko"),
    ("Chữ này đọc là gì vậy?", "vi"),
])
def test_a_room_for_chinese(line, language):
    earlier = ("OK", "please have a look at this", "这个字还在不在", "這個字怎麼讀")
    assert fish_bot._reply_language(line, room_name="中文", aliases=("大肥鱼",), earlier=earlier) == language


@pytest.mark.parametrize(("room_name", "earlier", "language"), [
    ("中文", (), "zh-Hant"), ("日本語", (), "ja"), ("한국어", (), "ko"), ("Tiếng Việt", (), "vi"), ("English", (), "en"),
    ("字形大圖譜 · Atlas", (), "zh-Hant"), ("字形大圖譜 · Atlas", ("この字は何と読みますか",), "ja"),
    ("字形大圖譜 · Atlas", ("why is this one missing?",), "en"), ("", (), "en"),
])
def test_a_picture_shows_no_language(room_name, earlier, language):
    assert fish_bot._reply_language("[image] a.jpg", room_name=room_name, earlier=earlier) == language


@pytest.mark.parametrize(("line", "room_name", "earlier", "language"), [
    ("Chữ này là 說文解字", "Tiếng Việt", (), "vi"),
    ("Chữ này đọc là gì: 說文解字卷一二", "契丹 · Khitan", (), "vi"),
    ("修正", "日本語", ("この字は何と読みますか",), "ja"),
    ("文字", "日本語", (), "ja"),
    ("字", "開發 · Dev", ("这个字还在不在",), "zh-Hans"),
    ("我也不知道这个在哪", "日本語", (), "zh-Hans"),
])
def test_lines_that_mix_or_share_characters(line, room_name, earlier, language):
    assert fish_bot._reply_language(line, room_name=room_name, earlier=earlier) == language


def test_short_english_stays_english_in_a_room_for_all():
    for line in ("Hello! I'm Kariwa Maki!", "Cutter Improvements"):
        assert fish_bot._reply_language(line, room_name="開發 · Dev", earlier=("この字は何と読みますか",)) == "en"


def chinese_room(tmp_path):
    bot, matrix, store = make_bot(tmp_path)
    bot.active_rooms = {ROOM}
    store.set_room(ROOM, "中文", "")
    bot.ingest(ROOM, event("你检查那个字还在不在，把它移除", event_id="$before", ts=fish_bot.now_ms() - 60_000), backfilled=False)
    return bot, matrix


def hold(bot, event_id):
    bot._awaiting[ROOM] = event_id
    bot._outbox[ROOM] = [{"due": 0.0, "content": {"msgtype": "m.text", "body": "本鲸已经记下来交给殿下她们了～"}, "key": "k",
                          "type": "m.room.message", "held": True}]
    bot._settle_held(ROOM)


def test_a_picture_in_a_talk_gets_no_question_about_issues(tmp_path):
    """27 December, 10:22: a reaction picture after the issue was opened."""
    bot, matrix = chinese_room(tmp_path)
    bot.ingest(ROOM, event("a.jpg", event_id="$pic", msgtype="m.image", url="mxc://example/a"), backfilled=False)
    hold(bot, "$pic")
    assert sent_texts(matrix) == [] and ROOM not in bot._outbox


def test_words_under_a_picture_get_the_question(tmp_path):
    bot, matrix = chinese_room(tmp_path)
    bot.store.add_event("$cap", ROOM, "@reader:example", fish_bot.now_ms(), "[image] 这个字切错了，帮忙开个 issue", "m.image", backfilled=False)
    hold(bot, "$cap")
    assert sent_texts(matrix) == [f"{fish_bot.ISSUE_QUESTIONS['detail']['zh-Hans']} 🐳"]


def test_a_picture_sent_as_a_reply_and_words_are_answered_in_the_rooms_language(tmp_path):
    bot, matrix = chinese_room(tmp_path)
    bot.ingest(ROOM, event("a.jpg", event_id="$pic", msgtype="m.image", url="mxc://example/a",
                           **{"m.relates_to": {"m.in_reply_to": {"event_id": "$before"}}}), backfilled=False)
    hold(bot, "$pic")
    bot.ingest(ROOM, event(ZHUANG, event_id="$words"), backfilled=False)
    hold(bot, "$words")
    assert sent_texts(matrix) == [fish_bot.SEEN_LINES["zh-Hans"]] * 2


@pytest.mark.parametrize("body", [ZHUANG, "OK"])
def test_the_lines_for_a_failure_and_for_no_money(tmp_path, body):
    bot, matrix = chinese_room(tmp_path)
    bot.ingest(ROOM, event(body, event_id="$z"), backfilled=False)
    bot._say_failed(ROOM, "$z", body)
    bot._say_broke(ROOM, "$z", body)
    assert sent_texts(matrix)[:2] == [fish_bot.FAILED_LINES["retry"]["zh-Hans"], f"{fish_bot.BROKE_LINES['zh-Hans'][0]} 🐳"]
