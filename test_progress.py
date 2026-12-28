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


def test_posts_of_a_room_she_left_stay_there(room):
    room.store.add_event("$else", "!private:example", USER, fish_bot.now_ms(), "度量衡 https://github.com/mkpoli/han-input/pull/1", "m.text", backfilled=False)
    room.store.add_relay_post("$else")
    talk_to(room, ASKED, "$q", sender="@m:example")
    assert not any("pull/1" in link and "538" not in link for one in room.gemini.room_facts["agent_posts_on_this"] for link in one.get("links", []))


def posts(*bodies):
    return [{"body": body} for body in (*bodies, *(f"別的事情第{number}則 something else entirely" for number in range(12)))]


@pytest.mark.parametrize("line, post, other", [
    ("台灣修辭學會頁面什麼時候上線", "台灣修辭學會的表排好了", "學會了新的做法"),
    ("和製漢字頁面什麼時候上線", "和製漢字已收八十字", "製作樣圖中"),
    ("度量衡ページはいつ公開されますか？", "度量衡のページを準備中です", "公式サイトの話"),
    ("도량형은 언제 나와요?", "도량형 페이지 준비 중", "다른 이야기"),
    ("đơn vị đo bao giờ lên?", "Trang đơn vị đo đang chờ xem", "Bảng chữ Nôm"),
    ("when is the glyph-atlas roadmap ready?", "The roadmap for glyph-atlas is in review", "Unicode mapping"),
    ("when is the code done?", "The code is in review", "Fixed Unicode mapping for unencoded glyph")])
def test_the_post_on_the_subject_is_found(line, post, other):
    assert fish_bot.asks_progress(line)
    assert [found["body"] for found in fish_bot.posts_on(line, posts(other, post))] == [post]


@pytest.mark.parametrize("line", ["早安", "度量衡", "度量衡是什麼意思"])
def test_other_lines_ask_nothing(line):
    assert not fish_bot.asks_progress(line)


def test_no_post_on_it_is_none():
    assert not fish_bot.posts_on("魚什麼時候吃飯", posts("度量衡頁做好了"))


def test_the_newest_post_on_it_is_always_there():
    older = [f"樂譜頁多一個「按音高」的顯示方式，第{number}版 https://github.com/mkpoli/han-input/pull/560" for number in range(5)]
    live = "樂譜的「按音高」已經上線：樂譜頁搜尋框右邊有兩個按鈕。"
    found = [row["body"] for row in fish_bot.posts_on("樂譜按音高做好了嗎", [*posts(), *posts(*older)[:5], {"body": live}])]
    assert live in found and any("pull/560" in body for body in found)


@pytest.mark.parametrize("line", ["魚 度量衡頁面上線了嗎", "魚 樂譜按音高做好了嗎", "表格弄好了没", "IDS做完了嗎"])
def test_is_it_done_is_such_a_question(line):
    assert fish_bot.asks_progress(line)


def test_a_name_beside_chinese_words_is_found():
    assert fish_bot.posts_on("魚 IDS什麼時候上線", posts("IDS輸入法已完成"))


def test_a_subject_every_post_is_about_is_found():
    assert fish_bot.posts_on("魚 度量衡什麼時候上線", [{"body": f"度量衡第{number}次更新"} for number in range(4)])


def test_the_newest_link_is_not_crowded_out():
    """The order of 27 December: a survey that names both subjects, the pull request, then a post without a link."""
    survey, link, later = "下一個專題頁先做哪一類？度量衡、族名、化學", f"度量衡用字有更正，頁面已經做好 {LINK}", "度量衡查了一部分，頁面仍未上線"
    found = [row["body"] for row in fish_bot.posts_on(ASKED, [*posts(), {"body": survey}, {"body": link}, {"body": "族名用字的樣圖畫好了"}, {"body": later}])]
    assert link in found and later in found and "族名用字的樣圖畫好了" in found
