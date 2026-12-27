"""The evening of 27 December: a member asked when the page of unit characters goes live. She called it a mere candidate
without a pull request, while the pull request had been open since the afternoon and posted in the same room."""

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, act, issue_room, talk_to

ASKED = "魚 度量衡 和民族名頁面什麽時候上綫"
LINK = "https://github.com/mkpoli/han-input/pull/538"
UNITS = ("@NGWU YOH老師 度量衡用字有更正：重讀吳承洛1935年文，發現先前給您看的圖漏了幾組字，現已補齊。\n" + "・同案（1）至（3）的十公斤用字也已補上。\n" * 20
         + "頁面已經做好，還沒有上線；形式仍等您看過再定。\n" + LINK)


@pytest.fixture
def room(tmp_path):
    bot, _, store, _ = issue_room(tmp_path, desk=None, act_value=act("還在等大家看樣圖～"))
    now = fish_bot.now_ms()

    def post(event_id, body, hours):
        store.add_event(event_id, ROOM, USER, now - int(hours * 3_600_000), body, "m.text", backfilled=False)
        store.add_relay_post(event_id)
    post("$pr", UNITS, 20)
    post("$names", "@NGWU YOH老師 族名表的樣圖畫好了，還沒有上線。", 19)
    for number in range(12):
        post(f"$o{number}", f"樂譜頁新增第{number}則", 2)
    for number in range(6):
        post(f"$u{number}", f"度量衡頁又補了第{number}組字。", 5)
    bot.post = post
    return bot


def test_the_posts_on_the_subject_come_with_the_question(room):
    talk_to(room, ASKED, "$q", sender="@m:example")
    found = room.gemini.room_facts["agent_posts_on_this"]
    assert LINK in [link for one in found for link in one.get("links", [])]
    assert any("族名表" in one["body"] for one in found)
    assert len(found) <= fish_bot.PROGRESS_POSTS_SHOWN and not any("樂譜" in one["body"] for one in found)


def test_other_lines_bring_nothing(room):
    talk_to(room, "魚 度量衡是什麼意思", "$q", sender="@m:example")
    assert "agent_posts_on_this" not in room.gemini.room_facts


@pytest.mark.parametrize("line, subjects", [
    (ASKED, ["度量衡", "民族名"]), ("大肥魚，乐谱页进度怎么样？", ["乐谱页"]), ("魚，部首異形表做好了嗎", ["部首異形表"]),
    ("when will the roadmap page go live?", ["roadmap"]), ("魚什麼時候吃飯", ["吃飯"]), ("早安", []), ("度量衡", []), ("做好了嗎？", [])])
def test_what_is_asked_about(line, subjects):
    assert fish_bot.progress_subjects(line) == [fish_bot._fold_cjk(one) for one in subjects]
