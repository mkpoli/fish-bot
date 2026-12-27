"""Work that is too much for a chat turn: noted, given to an agent, and told only as far as the agent reports it."""

import dataclasses
import json
import types
import urllib.parse

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, act, event
from test_handover import Talk
from test_relay_replies import called, receipt

LINK = "http://www.qznanyin.cn/nymqx/nymqxw3.pdf"
ASKED = f"{LINK}　魚　看下這篇還有哪些南管字沒收入樂譜"
# Her answers of 25 December, 22:02 to 22:20.
DECLINED = (
    "老師，這份 nymqxw3.pdf 本鯨開得出來，共 18 頁，可整份是掃描圖、沒有文字層，本鯨的細字視力又有限，頁面上的譜字形不敢自己猜著認。能不能像上次那樣，把文中出現的南管譜字打成文字貼過來（或告訴本鯨在第幾頁哪張圖）？",
    "老師，多謝授權，不過本鯨的細字視力真的有限，18 頁純掃描圖（沒有文字層）裡面的譜字形，就算放膽瞎猜也只會猜出一堆錯字，反而害了樂譜頁。要不老師像上次那樣把文中的譜字打成文字貼過來，或告訴本鯨譜字表在第幾頁",
    "老師，這篇本鯨開不了——fjnanyin.com 一直回 406 不給抓，只看得到搜尋摘要；老師把裡面的譜字打成文字貼過來，本鯨立刻拿去和樂譜頁逐字對、挑出還沒收的 🐳",
    "Misura老師，這份 w3 本鯨又重新整份翻了一遍：18 頁全是掃描圖，一頁都沒有文字層，頁上譜字的細形本鯨這雙眼睛認不了，不敢自己猜著抄。",
)
NOTED, STARTED, QUEUED, BEGAN = (fish_bot.WORK_LINES["zh-Hant"][key] for key in ("noted", "started", "queued", "began"))


class Work(Talk):
    def __init__(self, tmp_path, monkeypatch, value):
        super().__init__(tmp_path, monkeypatch)
        self.now = 1_798_160_400_000  # 25 December 2026, 10:00 in Japan.
        self.bot.gemini.act_value = value
        self.opened = []

        def create_issue(title, body, labels):
            self.opened.append((title, body))
            return fish_bot.IssueRef(3460, title, (), "https://github.com/mkpoli/glyph-atlas/issues/3460")

        self.bot.github = types.SimpleNamespace(repo="mkpoli/glyph-atlas", create_issue=create_issue, open_issues=lambda: [], _issues=[])
        self.seq = 0
        monkeypatch.setattr(self.bot, "milestones", lambda: None)

    def state(self, state, to="$ask", after=5.0, sender=USER, **more):
        self.seq += 1
        self.hear({"type": fish_bot.WORK_STATE_TYPE, "sender": sender, "event_id": f"$s{self.seq}",
                   "content": {"event_id": to, "seq": self.seq, "state": state, **more}}, after=after)

    @property
    def wanted(self):
        return [content for _, kind, content in self.matrix.events if kind == fish_bot.WORK_TYPE]


@pytest.fixture
def room(tmp_path, monkeypatch):
    return Work(tmp_path, monkeypatch, act(DECLINED[0]))


def with_work(value, want="找出w3裡還沒收的南管譜字"):
    return dataclasses.replace(value, work=fish_bot.Work("read", want))


@pytest.mark.parametrize("said", DECLINED)
def test_the_answers_of_25_december_become_work(room, said):
    room.bot.gemini.act_value = act(said)
    room.member(ASKED, "$ask")
    assert room.said == [] and [one["event_id"] for one in room.wanted] == ["$ask"]
    room.state("started")
    assert len(room.said) == 1 and room.said[0].startswith(STARTED) and "#3460: https://github.com/mkpoli/glyph-atlas/issues/3460" in room.said[0]
    assert not any(word in room.said[0] for word in ("視力", "眼睛", "打成文字", "貼過來"))
    (title, body), = room.opened
    assert "南管字沒收入樂譜" in title and LINK in body and "/$ask" in urllib.parse.unquote(body) and "看下這篇" not in body and "reader" not in body


def test_in_a_running_talk_no_name_is_needed(room):
    """The line of 22:01 as it was written: she was in the talk already."""
    room.bot.gemini.act_value = act("好呀")
    room.member("魚 在嗎", "$hello")
    room.bot.gemini.act_value = act(DECLINED[0])
    room.member(ASKED.replace("魚　", ""), "$ask", after=30)
    room.wait(60)
    assert "follow" in called(room.bot) and [one["event_id"] for one in room.wanted] == ["$ask"]
    assert not any("打成文字" in line for line in room.said)


def test_the_request_names_the_message_and_its_pictures(room):
    room.bot.gemini.act_value = with_work(act(""))
    room.picture("$p1")
    room.picture("$p2")
    room.member(ASKED, "$ask")
    assert room.wanted == [{"event_id": "$ask", "kind": "read", "want": "找出w3裡還沒收的南管譜字", "files": ["$p1", "$p2"], "lang": "zh-Hant",
                            "issue": "https://github.com/mkpoli/glyph-atlas/issues/3460"}]


def test_she_never_says_started_without_word_from_the_computer(room):
    room.member(ASKED, "$ask")
    room.wait(30)
    assert room.said == []
    room.wait(31)
    assert len(room.said) == 1 and room.said[0].startswith(NOTED)
    room.wait(3600)
    assert len(room.said) == 1
    room.state("started", who="樂譜", step="reading")
    assert room.said[1] == f"{BEGAN}\n負責：樂譜\n進度：正在讀"


def test_a_queue_is_not_a_start(room):
    room.member(ASKED, "$ask")
    room.state("queued", why="place", before=2)
    assert room.said[0].startswith(f"{QUEUED}\n前面還有2件") and STARTED not in room.said[0]
    room.member("魚 做到哪了？", "$far")
    assert room.said[-1] == "還在排隊。前面還有2件"


def test_without_qq_one_line_grows(room):
    room.member(ASKED, "$ask")
    room.state("started")
    room.state("step", after=30, step="reading", count="signs", done=9)
    room.state("step", after=60, step="reading", count="pages", done=6, total=18)
    _, content, _ = room.matrix.sent[-1]
    assert content["m.relates_to"] == {"rel_type": "m.replace", "event_id": "$sent"}
    assert content["m.new_content"]["body"].startswith(STARTED)
    assert content["m.new_content"]["body"].endswith("進度：正在讀，找到9個字，讀到第6頁，共18頁")
    room.state("step", after=5, step="reading", count="pages", done=7, total=18)
    assert len(room.matrix.sent) == 2
    room.wait(60)
    assert "第7頁" in room.matrix.sent[-1][1]["body"] and "9個字" in room.matrix.sent[-1][1]["body"]


def test_with_qq_a_line_comes_at_most_every_ten_minutes(room):
    room.bot.store.db.execute("INSERT INTO people(room_id, user_id, display_name) VALUES(?, '@qq_1:example', 'q')", (ROOM,))
    room.member(ASKED, "$ask")
    room.state("started")
    room.state("step", after=90, count="pages", done=2, total=18)
    assert len(room.said) == 1
    room.state("step", after=30, count="signs", done=1)
    assert len(room.said) == 2 and "找到1個字" in room.said[1]
    room.state("step", after=30, count="signs", done=2)
    assert len(room.said) == 2
    room.state("problem", after=30, why="unreadable")
    assert room.said[2] == "碰到問題：有的地方看不清。"
    room.state("step", after=30, count="pages", done=7, total=18)
    room.wait(610)
    assert len(room.said) == 4 and "第7頁" in room.said[3]
    room.state("review", after=30)
    assert room.said[4] == fish_bot.WORK_LINES["zh-Hant"]["review"]
    assert not any("m.new_content" in content for _, content, _ in room.matrix.sent)


def test_no_line_at_night_and_an_answer_when_asked(room):
    room.member(ASKED, "$ask")
    room.state("started")
    room.state("step", after=14 * 3600, step="reading", count="pages", done=6, total=18)  # 0:00
    assert len(room.matrix.sent) == 1
    room.member("魚 做到哪了？", "$far", to="$ask", after=240)
    assert room.said[1] == "正在做。正在讀，讀到第6頁，共18頁（4分鐘前的消息）" and called(room.bot) == ["called"]
    room.wait(8 * 3600)
    assert len(room.matrix.sent) == 3


def test_how_far_from_the_one_who_asked_needs_no_reply_mark(room):
    room.member(ASKED, "$ask")
    room.wait(61)
    room.member("魚 進度怎麼樣", "$far")
    assert room.said[-1] == "還沒開始，工作坊還沒開。"
    room.member("魚 進度怎麼樣", "$other", sender="@other:example")
    assert called(room.bot) == ["called", "called"]


def test_the_result_is_the_agents_and_she_adds_nothing(room):
    room.member(ASKED, "$ask")
    room.state("started")
    room.agent("讀完了，表在圖裡", "$result", "$ask")
    room.state("done", post_id="$result")
    room.wait(3600)
    assert len(room.said) == 1 and room.store.works() == []
    room.state("step", count="pages", done=1)
    assert len(room.said) == 1


@pytest.mark.parametrize("state, words", [("stopped", "這件停下來了，沒有做完。"), ("refused", "這件沒有接下來：權利上不允許。")])
def test_an_end_without_a_result_is_told(room, state, words):
    room.member(ASKED, "$ask")
    room.state("started")
    room.state(state, why="rights", text="網站關了")
    assert room.said[1] == words and room.store.works() == []


def test_a_word_in_the_thread_goes_to_the_agent(room):
    room.member(ASKED, "$ask")
    room.state("started")
    room.hear(event("魚 先看第4頁", event_id="$first", **{"m.relates_to": {"m.in_reply_to": {"event_id": "$ask"}}}), after=5)
    assert room.passed[-1] == ("$first", "$ask")
    room.hear(receipt("$first"), after=1)
    assert called(room.bot) == ["called"]


def test_the_same_document_is_not_asked_for_twice(room):
    room.member(ASKED, "$ask")
    room.state("started", count="pages", done=1)
    room.member(f"{LINK}　魚　讀下這個", "$again", after=900)
    assert len(room.wanted) == len(room.opened) == 1 and room.said[-1].startswith("正在做。讀到第1頁")


def test_only_her_own_account_reports_and_numbers_grow(room):
    room.member(ASKED, "$ask")
    room.state("started", sender="@reader:example")
    assert room.said == [] and room.store.work("$ask")["seq"] == 0
    room.state("started")
    room.seq = 0
    room.state("stopped", why="rights")
    assert room.store.work("$ask")["state"] == "started"


def test_no_word_of_a_report_reaches_the_chat(room):
    room.member(ASKED, "$ask")
    room.state("started", who="@all https://bad.example", text="壞話", found="壞話", step="壞話", why="壞話", count="壞話", done=3, unit="壞話")
    room.state("problem", after=900, why="rights", text="壞話")
    assert room.said[1] == "碰到問題。" and not any("壞話" in line or "bad.example" in line for line in room.said)
    for bad in ({"seq": 0}, {"seq": True}, {"state": "won"}, {"state": []}, {"event_id": 1}):
        assert fish_bot.work_state({"event_id": "$a", "seq": 1, "state": "step", **bad}) is None
    assert fish_bot.work_state({"event_id": "$a", "seq": 1, "state": "step", "count": "pages", "done": 9, "total": 3, "who": "壞話"})["counts"] == {"pages": [9, None]}


def test_the_issue_of_a_work_goes_to_its_repository(room, monkeypatch):
    asked = []

    def opens(room_id, event_id, repo, title, body, lang, *, names=()):
        asked.append(repo)
        room.store.keep_elsewhere(event_id, repo, room_id, title, body, lang)
        room.store.set_elsewhere(event_id, repo, state="opened", number=7, url=f"https://github.com/{repo}/issues/7")
        return room.store.elsewhere(event_id, repo)

    monkeypatch.setattr(room.bot.elsewhere, "open", opens)
    monkeypatch.setattr(room.bot, "_target_repo", lambda decision: "mkpoli/han-input")
    room.member(ASKED, "$ask")
    room.state("started")
    assert asked == ["mkpoli/han-input"] and room.opened == [] and "#7: https://github.com/mkpoli/han-input/issues/7" in room.said[0]


def test_a_failed_issue_or_request_does_not_lose_the_work(room, monkeypatch):
    def refuse(*args, **kwargs):
        raise fish_bot.GitHubError("GitHub answered 502")
    room.bot.github.create_issue = refuse
    send, down = room.matrix.send, [True]

    def broken(room_id, content, key, event_type="m.room.message"):
        if event_type == fish_bot.WORK_TYPE and down[0]:
            raise fish_bot.MatrixError(502, "down")
        return send(room_id, content, key, event_type)
    monkeypatch.setattr(room.matrix, "send", broken)
    room.member(ASKED, "$ask")
    assert room.wanted == []
    down[0] = False
    room.wait(5)
    assert len(room.wanted) == 1 and "issue" not in room.wanted[0]
    room.state("started")
    assert room.said == [STARTED]


def test_a_deleted_request_is_forgotten(room):
    room.member(ASKED, "$ask")
    room.hear({"type": "m.room.redaction", "sender": "@reader:example", "event_id": "$gone", "redacts": "$ask"})
    room.wait(120)
    assert room.said == [] and room.store.works() == []


def test_one_person_cannot_fill_the_queue(room):
    for number in range(fish_bot.WORKS_PER_DAY + 1):
        room.member(f"魚 看下這篇 https://example.org/{number}.pdf", f"$w{number}", after=90)
    assert len(room.wanted) == fish_bot.WORKS_PER_DAY and fish_bot.WORK_LINES["zh-Hant"]["limit"] in room.said


def test_the_turn_sees_the_work_and_a_key_in_a_link_stays_out_of_the_issue(room):
    room.member("魚 看下這篇 https://example.org/a.pdf?token=abc", "$ask")
    assert "abc" not in json.dumps(room.opened)
    room.state("step", step="reading", count="pages", done=2, total=9)
    shown, = room.bot._works_shown(ROOM)
    assert shown["state"] == "step" and shown["progress"] == "reading, read up to page 2 of 9" and shown["minutes_since_report"] == 0


def test_the_answer_is_sent_back_once_with_the_other_way():
    lookup = types.SimpleNamespace(ran=["read_pdf"], pictures_shown=0)
    for said in DECLINED:
        assert any('Set "work"' in fault for fault in fish_bot.reply_faults(act(said), lookup, request=ASKED))
    assert not any('Set "work"' in fault for fault in fish_bot.reply_faults(with_work(act("")), lookup, request=ASKED))


@pytest.mark.parametrize("said, request_line", [
    ("這個字讀作kong1，本鯨查過廣韻了", "這個字怎麼讀"),
    ("本鯨沒有權限刪除別人的紀錄，沒辦法處理這頁", "把這頁刪掉"),
    ("這頁有打不開的問題，已經記在 #3451", LINK),
    ("這篇連結打不開，只能循索引對到內文：共得九個譜字", LINK),
    ("哈哈哈，本鯨看不出來你在笑什麼", "哈哈"),
    ("caj 這種格式本鯨讀不了，轉成 pdf 就行", "魚 你能讀caj嗎"),
    ("九種資料都對過了。" * 26 + "只有這頁 pdf 打不開。", LINK),
])
def test_what_is_no_refusal(said, request_line):
    assert not fish_bot.declines_work(said, request_line)


@pytest.mark.parametrize("text, asked", [("做到哪了？", True), ("好了嗎", True), ("進度怎麼樣", True), ("how far is it?", True), ("终わった？", False),
                                         ("終わった？", True), ("先看第4頁", False), ("這個字是什麼", False),
                                         ("魚 這個方案你覺得怎麼樣", False), ("魚 這張圖有多久歷史", False), ("what is the status of U+20000?", False), ("魚 HTTP status 404 是什麼意思？", False),
                                         ("how long is this river?", False), ("どこまでが異体字ですか", False), ("做完了沒", True), ("那件做得怎麼樣了", True), ("這張圖好看嗎", False), ("讀了嗎這本書", False), ("還要多久？", True), ("魚", False)])
def test_asking_how_far(text, asked):
    assert fish_bot.asks_progress(text) is asked


def test_every_language_has_every_line():
    assert {lang: set(lines) for lang, lines in fish_bot.WORK_LINES.items()} == {lang: set(fish_bot.WORK_LINES["en"]) for lang in fish_bot.RELAY_LINES}


def test_a_turn_that_saved_something_is_left_as_it_is():
    lookup = types.SimpleNamespace(ran=["read_pdf"], pictures_shown=0, saved=[{"title": "x"}])
    assert not any('Set "work"' in fault for fault in fish_bot.reply_faults(act(DECLINED[0]), lookup, request=ASKED))


def test_a_second_asking_finds_the_document_further_up(room):
    room.bot.gemini.act_value = act("好呀")
    room.member(ASKED, "$link")
    room.store.db.execute("INSERT INTO events(event_id, room_id, sender, ts, msgtype, body, reply_to) VALUES('$hers', ?, ?, ?, 'm.text', '眼力有限', '$link')", (ROOM, USER, room.now))
    room.bot.gemini.act_value = act(DECLINED[1])
    room.member("魚 你就放膽讀吧", "$ask", to="$hers", after=30)
    assert [one["event_id"] for one in room.wanted] == ["$ask"] and LINK in room.opened[0][1]


def test_an_answer_that_mentions_a_closed_page_is_not_replaced(room):
    said = "老師，這兩個書目頁打不開，題名和年代抓不到，但版本已經記下了。"
    room.bot.gemini.act_value = act(said)
    room.member("魚 這本可以用 https://example.org/300098835", "$ask")
    assert room.wanted == [] and room.said == [said]


@pytest.mark.parametrize("said", ["這篇 pdf 無法直接截圖給您，但裡面寫著「東風」", "作者說「我的視力有限」，因此改用大字排版，這篇講的是字體。",
                                  "本鯨查了這個連結，內容是關於「輸入法」的歷史，但掃描頁的字跡太糊看不清"])
def test_a_good_answer_is_not_replaced(room, said):
    room.bot.gemini.act_value = act(said)
    room.member("魚 看這篇 https://example.org/a.pdf", "$ask")
    assert room.wanted == [] and room.said == [said]


def test_a_bare_refusal_becomes_work(room):
    room.bot.gemini.act_value = act("這個網站打不開。")
    room.member("魚 看這篇 https://example.org/a.pdf", "$ask")
    assert len(room.wanted) == 1 and room.said == []


def test_the_issue_names_no_secret_and_nobody(room):
    room.store.db.execute("INSERT INTO people(room_id, user_id, display_name) VALUES(?, '@qq_9:example', '千千结')", (ROOM,))
    room.bot.gemini.act_value = with_work(act(""), "讀千千结給的書")
    room.member("魚 讀 https://example.org/a.pdf?api-key=S1&auth_token=T9 ，開啟密碼是abc123", "$ask")
    room.bot.gemini.act_value = with_work(act(""), "用密碼abc123讀書")
    room.member("魚 讀 https://example.org/b.pdf", "$two", after=90)
    text = json.dumps(room.opened, ensure_ascii=False)
    assert len(room.opened) == 2 and not any(word in text for word in ("千千结", "S1", "T9", "abc123"))


def test_she_says_nothing_of_a_start_in_her_own_words(room):
    room.bot.gemini.act_value = with_work(act("專門的工作已經開始，正在讀第6頁。\n這本是明刊本。"))
    room.member(ASKED, "$ask")
    assert not any("第6頁" in line or "開始" in line for line in room.said)


def test_the_same_report_is_told_once_and_an_unknown_post_is_no_result(room):
    room.store.db.execute("INSERT INTO people(room_id, user_id, display_name) VALUES(?, '@qq_1:example', 'q')", (ROOM,))
    room.member(ASKED, "$ask")
    room.state("started")
    for _ in range(2):
        room.state("problem", why="unreadable")
    for _ in range(2):
        room.state("review")
    assert len(room.said) == 3
    room.state("done", post_id="$nowhere")
    assert room.said[3] == "做完了。"


def test_what_is_asked_after_a_work_has_ended_is_new_work(room):
    room.bot.gemini.act_value = with_work(act(""))
    room.member(ASKED, "$ask")
    room.state("stopped")
    room.member("魚 再幫我讀第三章", "$again", to="$ask", after=90)
    assert [one["event_id"] for one in room.wanted] == ["$ask", "$again"]


def test_an_open_work_is_not_forgotten(room):
    room.member(ASKED, "$ask")
    room.store.prune(room.now + 10 * 86_400_000)
    assert room.store.work("$ask") is not None
