"""Every issue is opened in the repository it is about: her own by her token, the others by a program on a maintainer's
computer that answers with the number."""

import dataclasses

import re

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, FakeGitHub, checked_lookup, decision, event, faults, make_bot, sent_texts
from test_handover import Talk

REPOS = ("mkpoli/glyph-atlas", "mkpoli/han-input", "mkpoli/unencoded-db", "mkpoli/ids-input")
# The three of 27 December that went to glyph-atlas: the member's line, the repository, and what the desk wrote.
TODAY = (
    ("鱼大肥， #464和#471可以", "mkpoli/han-input", "Merge approved han-input PRs #464 and #471", "> 鱼大肥， #464和#471可以\n> — 渚, 2026-12-27 09:59"),
    ("你检查 https://han.mkpo.li/abbreviations?lang=zh-Hant&q=云&c=4EBA 那⿱⿰云云⿰云云的字还在不在，把⿱⿰云云⿰云云移除han.mkpo.li的略字介面", "mkpoli/han-input",
     "Remove ⿱⿰云云⿰云云 from the abbreviations page", "渚老师 asks to remove it from the 略字 page only."),
    ("逐条查。像这种来源只写yedict的得找更直接出处", "mkpoli/unencoded-db", "Find direct sources for records that cite only yedict",
     "玄晖allen wants every record checked one by one; @玄晖allen老师 named R+0A19."),
)


class Room(Talk):
    """A room with the maintainer's computer on or off."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.now = 1_798_160_400_000  # 10:00 in Japan.
        self.pauses, self.answers, self.chunk = [], [], []
        monkeypatch.setattr(fish_bot.time, "sleep", self.pauses.append)
        monkeypatch.setattr(self.bot, "milestones", lambda: None)
        self.bot.github = FakeGitHub()
        self.bot.config = dataclasses.replace(self.bot.config, issue_repos=REPOS)
        send = self.matrix.send

        def heard(room_id, content, key, event_type="m.room.message"):
            if event_type == fish_bot.ISSUE_TYPE and self.answers:
                self.chunk.insert(0, self.answer(content, **self.answers.pop(0)))
            return send(room_id, content, key, event_type)

        monkeypatch.setattr(self.matrix, "send", heard)
        monkeypatch.setattr(self.matrix, "messages", lambda room_id, *, limit=100, from_token=None: {"chunk": self.chunk})
        self.store.set_room(ROOM, "中文", "")

    def answer(self, asked, state="opened", number=501, sender=USER, **more):
        opened = {"number": number, "url": f"https://github.com/{asked['repo']}/issues/{number}"} if state == "opened" else {}
        self.count = getattr(self, "count", 0) + 1
        return {"type": fish_bot.ISSUE_STATE_TYPE, "sender": sender, "event_id": f"$i{self.count}", "origin_server_ts": self.now,
                "content": {"event_id": asked["event_id"], "repo": asked["repo"], "state": state, **opened, **more}}

    @property
    def asked(self):
        return [content for _, kind, content in self.matrix.events if kind == fish_bot.ISSUE_TYPE]

    def file(self, line=TODAY[0][0], repo="mkpoli/han-input", title="Fix it", body="Details", event_id="$ask", after_chat=True):
        if self.store.db.execute("SELECT 1 FROM events WHERE event_id=?", (event_id,)).fetchone() is None:
            self.store.add_event(event_id, ROOM, "@qq_1:example", self.now, line, "m.text", backfilled=False)
        self.bot._file(ROOM, event_id, dataclasses.replace(decision(title=title, body=body), repo=repo), self.store.context(ROOM, self.now + 1000, 10),
                       {"@qq_1:example": "渚", "@qq_2:example": "玄晖allen"}, after_chat=after_chat)


@pytest.fixture
def room(tmp_path, monkeypatch):
    return Room(tmp_path, monkeypatch)


@pytest.mark.parametrize("line, repo, title, body", TODAY)
def test_the_three_of_today_go_where_they_belong(room, line, repo, title, body):
    room.answers = [{}]
    room.file(line, repo, title, body)
    (asked,), said = room.asked, sent_texts(room.matrix)
    assert asked["repo"] == repo and asked["title"] == title and room.bot.github.created == []
    assert not any(name in asked["title"] + asked["body"] for name in ("渚", "allen", "Participants"))
    assert "a member" in asked["body"] and "https://matrix.to/#/" in asked["body"]
    assert len(said) == 1 and re.match("[记記]下了", said[0]) and said[0].endswith(f"\n#501: https://github.com/{repo}/issues/501 🐳")
    assert room.store.outcome("$ask")[0] == "opened" and room.store.issues_today("2026-12-25") == 1
    assert sum(room.pauses) <= 2
    room.wait(60)
    assert len(sent_texts(room.matrix)) == 1


def test_her_own_repository_needs_no_computer(room):
    room.file(repo="mkpoli/glyph-atlas")
    assert room.asked == [] and room.pauses == [] and len(room.bot.github.created) == 1


def test_with_the_computer_off_the_number_comes_later(room):
    room.file()
    assert sum(room.pauses) == 20 and room.bot.github.created == []
    assert sent_texts(room.matrix) == [fish_bot.ELSEWHERE_LINES["zh-Hans"]["later"].format(repo="mkpoli/han-input")]
    assert not any(word in sent_texts(room.matrix)[0] for word in ("权限", "搬", "glyph-atlas"))
    room.wait(3600)
    assert len(sent_texts(room.matrix)) == 1 and len(room.asked) == 1
    room.hear(room.answer(room.asked[0], number=502), after=5)
    room.wait(60)
    assert sent_texts(room.matrix)[1:] == ["之前说的那条开好了：#502: https://github.com/mkpoli/han-input/issues/502 🐳"]
    assert room.matrix.sent[-1][1]["m.relates_to"]["m.in_reply_to"]["event_id"] == "$ask"


def test_a_number_that_comes_at_night_waits_for_the_morning(room):
    room.file()
    room.hear(room.answer(room.asked[0]), after=15 * 3600)
    assert len(sent_texts(room.matrix)) == 1
    room.wait(8 * 3600)
    assert "#501" in sent_texts(room.matrix)[1]


def test_a_refused_text_is_sent_once_more_without_quotes_and_names(room):
    room.store.db.execute("INSERT INTO people(room_id, user_id, display_name) VALUES(?, '@qq_9:example', '千千结')", (ROOM,))
    room.answers = [{"state": "refused", "why": "the member's name"}, {}]
    room.file(body="> 千千结: 不對\n\n千千结 found a wrong stroke.")
    assert len(room.asked) == 2 and "千千结" in room.asked[0]["body"]
    assert "千千结" not in room.asked[1]["body"] and "a member found a wrong stroke." in room.asked[1]["body"]
    assert [text.partition("\n")[2] for text in sent_texts(room.matrix)] == ["#501: https://github.com/mkpoli/han-input/issues/501 🐳"]


def test_what_stays_refused_is_told_and_goes_nowhere_else(room):
    room.answers = [{"state": "refused", "why": "x"}, {"state": "refused", "why": "這個倉庫不在名單上"}]
    room.file()
    assert "mkpoli/han-input：" in sent_texts(room.matrix)[0]
    room.wait(7200)
    assert len(sent_texts(room.matrix)) == 1 and room.bot.github.created == [] and len(room.asked) == 2


def test_a_failure_waits_for_the_computer_which_tries_again(room):
    room.answers = [{"state": "failed", "why": "GitHub cannot be asked now; it is tried again every hour"}]
    room.file()
    assert sum(room.pauses) <= 2 and len(sent_texts(room.matrix)) == 1
    room.wait(3 * 3600)
    assert len(room.asked) == 1 and len(sent_texts(room.matrix)) == 1
    room.hear(room.answer(room.asked[0]), after=5)
    room.wait(60)
    assert "#501" in sent_texts(room.matrix)[1]


def test_a_second_line_on_a_matter_that_waits_opens_no_second_issue(room):
    room.file(title="Add the phases of the Qing table", event_id="$one")
    room.file(title="Add the phases of the Qing table", event_id="$two")
    room.file(title="Search forgets its page on phones", event_id="$three")
    assert [asked["event_id"] for asked in room.asked] == ["$one", "$three"]


def test_too_many_is_never_the_last_word(room):
    """27 December, 19:47: 「这条还没能开进 mkpoli/fish-bot：too many issues were opened just now; send it again later」."""
    room.answers = [{"state": "refused", "why": "too many issues were opened just now; send it again later"}] * 2 + [{}]
    room.file()
    assert len(room.asked) == 1 and len(sent_texts(room.matrix)) == 1 and "too many" not in sent_texts(room.matrix)[0]
    room.wait(3600)
    assert len(room.asked) >= 2 and [asked["body"] for asked in room.asked] == [room.asked[0]["body"]] * len(room.asked)
    if len(room.asked) == 2:
        room.hear(room.answer(room.asked[1], "refused", why="too many"), after=5)
        room.wait(3600)
    room.hear(room.answer(room.asked[-1]), after=5)
    room.wait(60)
    assert len(sent_texts(room.matrix)) == 2 and "#501" in sent_texts(room.matrix)[1]


def test_what_was_too_many_is_still_sent_plainer_when_it_is_refused(room):
    room.answers = [{"state": "refused", "why": "too many issues"}, {"state": "refused", "why": "a name"}, {"state": "refused", "why": "a name"}, {}]
    room.file(body="> 千千結: 不對\n\nA wrong stroke.")
    assert sent_texts(room.matrix) == [fish_bot.ELSEWHERE_LINES["zh-Hans"]["failed"].format(repo="mkpoli/han-input")]
    for _ in range(6):
        room.wait(700)
        while room.chunk and room.chunk[0]["event_id"] != getattr(room, "last", ""):
            room.last = room.chunk[0]["event_id"]
            room.bot.elsewhere.hear(ROOM, room.chunk[0])
    assert any(">" not in asked["body"] for asked in room.asked)


def test_one_sent_again_without_an_answer_is_sent_until_there_is_one(room):
    room.answers = [{"state": "refused", "why": "too many issues"}]
    room.file()
    before = len(room.asked)
    room.wait(3600)
    room.wait(3600)
    assert len(room.asked) >= before + 2


def test_the_number_stays_with_the_first_line_that_asked(room):
    room.file(title="Add the phases of the Qing table", event_id="$one")
    room.file(title="Add the phases of the Qing table", event_id="$two")
    assert room.store.elsewhere("$one", "mkpoli/han-input")["told"] in ("later", "number") and room.store.elsewhere("$two", "mkpoli/han-input") is None


def test_a_refused_one_that_opens_later_is_told(room):
    room.answers = [{"state": "refused", "why": "x"}] * 2
    room.file()
    room.hear(room.answer(room.asked[0]), after=60)
    room.wait(60)
    assert "#501" in sent_texts(room.matrix)[1]


def test_only_the_own_account_and_the_right_link_count(room):
    room.file()
    asked = room.asked[0]
    for bad in (room.answer(asked, sender="@reader:example"), room.answer({**asked, "repo": "mkpoli/ids-input"}),
                room.answer(asked, url="https://evil.example/1"), room.answer(asked, number=True)):
        room.hear(bad, after=1)
    assert len(sent_texts(room.matrix)) == 1


def test_the_same_message_opens_one_issue(room):
    room.answers = [{}, {"number": 999}]
    room.file()
    room.file()
    assert len(room.asked) == 1 and [text.partition("\n")[2] for text in sent_texts(room.matrix)] == ["#501: https://github.com/mkpoli/han-input/issues/501 🐳"] * 2


def test_a_request_that_could_not_be_sent_goes_out_later(room, monkeypatch):
    send, down = room.matrix.send, [True]

    def broken(room_id, content, key, event_type="m.room.message"):
        if down[0] and event_type == fish_bot.ISSUE_TYPE:
            raise fish_bot.MatrixError(502, "down")
        return send(room_id, content, key, event_type)

    monkeypatch.setattr(room.matrix, "send", broken)
    room.file()
    assert room.asked == [] and room.pauses == [] and "一开就开" in sent_texts(room.matrix)[0]
    down[0] = False
    room.wait(fish_bot.ISSUE_AGAIN_SECONDS + 1)
    assert len(room.asked) == 1


def test_the_reply_that_waited_goes_out_with_the_number_or_with_the_truth(room):
    for number, answers, wanted in ((1, [{}], "#501"), (2, [], "一开就开")):
        room.answers = answers
        room.bot._awaiting[ROOM] = f"$w{number}"
        room.bot._outbox[ROOM] = [{"due": 0.0, "content": {"msgtype": "m.text", "body": "略字页确实还在列它。这就开一条 issue 记下。"}, "key": f"k{number}",
                                   "type": "m.room.message", "task": "called", "held": True}]
        room.file(event_id=f"$w{number}")
        said = "\n".join(sent_texts(room.matrix)[number - 1:])
        assert "略字页确实还在列它" in said and wanted in said
    assert "这就开一条" not in said


@pytest.mark.parametrize("line, denies", [
    ("这条是 mkpoli/han-input 的事，本鲸在那边没有开 issue 的权限，只能先开在 mkpoli/glyph-atlas，由负责的伙伴搬过去～", True),
    ("以后再有类似的事，本鲸先说清这条通道只能开在 glyph-atlas，再问要不要开 issue。", True), ("I have no permission to open issues there.", True),
    ("本鲸打算开在 mkpoli/ids-input，要不要开这条 issue？", False), ("这两个是 han-input 仓的 PR，本鲸没有合并的权限", False), ("這個 issue 已經開好了", False),
])
def test_she_never_says_that_she_may_not(tmp_path, line, denies):
    lookup = checked_lookup(tmp_path, ran=("github_read",))
    lookup.elsewhere = object()
    assert any("may not open issues" in fault for fault in faults(lookup, line)) is denies


@pytest.mark.parametrize("text, names, wanted", [
    ("渚老师 asks; 沙渚 is a place; — 渚, 09:59", ["渚"], "a member asks; 沙渚 is a place; — a member, 09:59"),
    ("@allen and han-allen/x; Allen's list", ["allen"], "a member and han-allen/x; a member's list"),
    ("nothing", ["", "@"], "nothing"),
])
def test_members_are_not_named(text, names, wanted):
    assert fish_bot.nameless(text, names) == wanted


@pytest.mark.parametrize("text, names, others, wanted", [
    ("渚さん asks", ["渚"], [], "a member asks"), ("The évaluation label; Éva said", ["Éva"], [], "The évaluation label; a member said"),
    ("https://han.mkpo.li/?q=allen", ["allen"], [], "https://han.mkpo.li/?q=allen"), ("「云」移除", ["云"], [], "「云」移除"),
    ("つまりかなり", ["かな"], [], "つまりかなり"), ("alice asked a member", ["alice", "member"], [], "a member asked a a member"),
    ("漢字の表 and 漢字老師", [], ["漢字"], "漢字の表 and a member"),
])
def test_names_go_and_words_stay(text, names, others, wanted):
    assert fish_bot.nameless(text, names, others) == wanted


def test_the_names_of_all_who_talk_go_whatever_they_are_called(room):
    room.store.db.execute("INSERT INTO people(room_id, user_id, display_name) VALUES(?, '@qq_1:example', '玄晖allen')", (ROOM,))
    room.answers = [{}]
    room.file(body="玄晖allen wants it. https://x.example/?token=abc")
    assert "allen" not in room.asked[0]["body"] and "token=" not in room.asked[0]["body"]


def test_an_answer_to_the_first_try_does_not_settle_the_second(room):
    room.answers = [{"state": "refused", "why": "x"}]
    room.file()
    assert sum(room.pauses) == 21 and room.store.elsewhere("$ask", "mkpoli/han-input")["state"] == ""


def test_a_number_that_did_not_reach_the_room_is_given_later(room, monkeypatch):
    room.answers, post = [{}], room.bot._post
    monkeypatch.setattr(room.bot, "_post", lambda *a, **k: (_ for _ in ()).throw(fish_bot.MatrixError(502, "down")))
    room.file()
    monkeypatch.setattr(room.bot, "_post", post)
    assert sent_texts(room.matrix) == []
    room.wait(60)
    assert "#501" in sent_texts(room.matrix)[0]


def test_an_answer_in_the_inbox_is_heard(room):
    room.bot.config = dataclasses.replace(room.bot.config, inbox_room="!inbox:example")
    room.store.keep_elsewhere("$mail", "mkpoli/unencoded-db", "!inbox:example", "t", "b", "en")
    room.store.set_elsewhere("$mail", "mkpoli/unencoded-db", told="later")
    answer = room.answer({"event_id": "$mail", "repo": "mkpoli/unencoded-db"})
    room.bot.process({"rooms": {"join": {"!inbox:example": {"timeline": {"events": [answer]}}}}}, live=True)
    room.wait(60)
    assert "#501" in sent_texts(room.matrix)[-1]


def test_one_message_opens_one_issue_in_a_repository(room, tmp_path):
    lookup = checked_lookup(tmp_path / "two")
    lookup.elsewhere, lookup.here, room.answers = room.bot.elsewhere, ROOM, [{}]
    assert lookup._open_elsewhere("$one", "mkpoli/writing-fails", "First", "a").number == 501
    with pytest.raises(ValueError, match="message of its own"):
        lookup._open_elsewhere("$one", "mkpoli/writing-fails", "Second", "b")


def test_a_failure_is_not_called_a_closed_workshop(room):
    room.answers = [{"state": "failed", "why": "GitHub cannot be asked now"}]
    room.file()
    assert "在排队" in sent_texts(room.matrix)[0] and "工作坊" not in sent_texts(room.matrix)[0]


def test_a_refusal_that_comes_later_gets_its_second_try(room):
    room.store.db.execute("INSERT INTO people(room_id, user_id, display_name) VALUES(?, '@qq_9:example', '千千结')", (ROOM,))
    room.file(body="千千结 found a wrong stroke.")
    room.answers = [{}]
    room.hear(room.answer(room.asked[0], state="refused", why="names the member"), after=60)
    room.wait(60)
    room.hear(*room.chunk, after=5)
    room.wait(60)
    assert len(room.asked) == 2 and "千千结" not in room.asked[1]["body"] and "#501" in sent_texts(room.matrix)[-1]


def test_a_held_reply_that_is_lost_gives_the_number_later(room, monkeypatch):
    room.answers, send = [{}], room.matrix.send
    room.bot._awaiting[ROOM] = "$ask"
    room.bot._outbox[ROOM] = [{"due": 0.0, "content": {"msgtype": "m.text", "body": "這就開一條 issue。"}, "key": "k", "type": "m.room.message", "task": "called", "held": True}]

    def broken(room_id, content, key, event_type="m.room.message"):
        if event_type == "m.room.message":
            raise fish_bot.MatrixError(502, "down")
        return send(room_id, content, key, event_type)

    monkeypatch.setattr(room.matrix, "send", broken)
    room.file()
    monkeypatch.setattr(room.matrix, "send", send)
    room.wait(60)
    assert "#501" in sent_texts(room.matrix)[-1]


# The three wishes of the afternoon of 27 December: what the member had written before, the wish, and the desk's title.
# The model named no repository for the last two.
AFTERNOON = (
    ((), "> 看过了，Roysama老师！NomNaTong v5.21 是今天发的，说明在 NomNaTongNotes_5.21.pdf 里\n\nhttps://han.mkpo.li/convert?s=nomnatong 这个是不是要加了",
     "Update NomNaTong conversion table to v5.21 in han.mkpo.li/convert"),
    (("日本度量衡有振假名的加上", "民族稱呼.xlsx"), "魚 民族名做一下", "Add an ethnic-name page from the uploaded 民族稱呼 spreadsheet"),
    (("魚　韓國收乙收叱尾等音譯字能否做成一張聲韻圖", "https://han.mkpo.li/dialects?c=9C57"), "口訣",
     "Add a rhyme table (聲韻圖) for Korean gugyeol (口訣) characters"),
)


@pytest.mark.parametrize("before, line, title", AFTERNOON)
def test_the_wishes_of_the_afternoon_go_to_han_input(room, before, line, title):
    for index, text in enumerate(before):
        room.store.add_event(f"$b{index}", ROOM, "@qq_1:example", room.now - 60_000 + index, text, "m.text", backfilled=False)
    room.answers = [{}]
    room.file(line, "", title)
    assert [asked["repo"] for asked in room.asked] == ["mkpoli/han-input"] and room.bot.github.created == []
    assert [text.partition("\n")[2] for text in sent_texts(room.matrix)] == ["#501: https://github.com/mkpoli/han-input/issues/501 🐳"]


def test_a_link_just_before_decides_when_the_title_says_nothing(room):
    room.store.add_event("$b", ROOM, "@qq_1:example", room.now - 60_000, "https://han.mkpo.li/dialects?c=9C57", "m.text", backfilled=False)
    room.answers = [{}]
    room.file("排成一張", "", "Add a chart of gugyeol characters")
    assert room.asked[0]["repo"] == "mkpoli/han-input"


@pytest.mark.parametrize("age, sender", [(11 * 60_000, "@qq_1:example"), (60_000, "@qq_2:example")])
def test_an_old_link_or_one_of_somebody_else_decides_nothing(room, age, sender):
    room.store.add_event("$b", ROOM, sender, room.now - age, "https://han.mkpo.li/dialects?c=9C57", "m.text", backfilled=False)
    room.file("排成一張", "", "Add a chart")
    assert room.asked == [] and len(room.bot.github.created) == 1


ALLOWED = ("mkpoli/glyph-atlas", "mkpoli/han-input", "mkpoli/unencoded-db", "mkpoli/ids-input", "mkpoli/han-compose",
           "mkpoli/khitan-input", "mkpoli/matrix-relay-hub")


@pytest.mark.parametrize("chosen, line, title, home", [
    ("", "鱼", "Define a default sort order for taboo-table rows", "han-input"),
    ("", "魚", "Add 𲑚 and seven hooked 工尺 forms to the music page", "han-input"),
    ("", "魚", "Add the 1935 units to the 度量衡 table", "han-input"),
    ("", "魚", "Extend 訓讀 readings", "han-input"),
    ("", "鱼", "Add a Cancel button to the 珍字 entry editor", "unencoded-db"),
    ("", "魚", "Fix rare.glyphatlas.org search flattening nested IDS", "unencoded-db"),
    ("", "魚", "Fix the proportions in the IDS Workshop", "ids-input"),
    ("", "魚", "Render multiple composed glyphs together", "han-compose"),
    ("", "鱼", "Add 《歷代諱字譜》, an edition on 避諱, to the roadmap", "glyph-atlas"),
    ("", "鱼", "Fix blank tiles on Typeset page", "glyph-atlas"),
    ("", "https://glyphatlas.org/zh-Hans/roadmap 這裡加一本樂譜", "Add a music book", "glyph-atlas"),
    ("", "https://rare.glyphatlas.org/R+0A19 不對", "Correct a wrong record", "unencoded-db"),
    ("", "https://rare.glyphatlas.org/R+1500 加到避讳字表", "Add 胤 to the taboo table", "han-input"),
    ("", "@qq_1:glyphatlas.org me@mkpo.li", "Add 避諱", "han-input"),
    ("mkpoli/unencoded-db", "https://han.mkpo.li/taboo?c=65E6 這條", "Fix a form", "han-input"),
    ("mkpoli/han-input", "> 珍字集覽 R+1500（https://rare.glyphatlas.org/R+1500）\n\n改", "Fix 胤 glyph", "han-input"),
    ("mkpoli/han-input", "https://ids.mkpo.li/%E2%BF%B0%E5%8F%A3%E7%B6%AD 加上", "Add a form", "han-input"),
    ("mkpoli/matrix-relay-hub", "https://han.mkpo.li/taboo 在QQ裡看不到", "Bridge drops links", "matrix-relay-hub"),
    ("mkpoli/han-compose", "https://ids.mkpo.li 畫得難看", "Fix proportions", "han-compose"),
    ("mkpoli/han-compose", "https://han.mkpo.li/convert 壞了", "Fix the converter", "han-input"),
    ("", "https://ids.mkpo.li/?q=木 查不到", "Fix a failing search", "ids-input"),
    ("", "魚", "Add 《歷代諱字譜》 to the library", "glyph-atlas"),
    ("", "魚", "Fix crop boxes in 珍字集覽", "unencoded-db"),
    ("", "魚", "Remove leftover crop boxes", "glyph-atlas"),
    ("", "https://han.mkpo.li.example.com 這本書", "Add a book", "glyph-atlas"),
    ("", "見 https://github.com/mkpoli/han-input.", "Fix it", "han-input"),
    ("mkpoli/not-on-the-list", "鱼", "Add 避諱", "han-input"),
])
def test_the_map_of_subjects(chosen, line, title, home):
    assert fish_bot.issue_home(chosen, ALLOWED[0], ALLOWED, line=line, title=title) == f"mkpoli/{home}"


def test_a_confirmation_keeps_the_home_of_the_wish(room):
    ask = room.now - 11 * 60_000
    room.store.add_event("$wish", ROOM, "@qq_1:example", ask, "https://han.mkpo.li/taboo 這個按鈕壞了", "m.text", backfilled=False)
    room.store.add_event("$yes", ROOM, "@qq_1:example", room.now, "開吧", "m.text", backfilled=False)
    room.answers = [{}]
    wish = dataclasses.replace(decision(title="Fix a broken button", body="Details"), repo="")
    room.bot._file_pending(ROOM, "$yes", fish_bot.IssueQuestion(wish, "$wish", ask, "@qq_1:example"))
    assert [asked["repo"] for asked in room.asked] == ["mkpoli/han-input"] and room.bot.github.created == []


def test_every_way_to_open_an_issue_asks_the_map():
    import inspect
    for name in ("_file", "_decide_quietly"):
        source = inspect.getsource(getattr(fish_bot.Bot, name))
        assert 0 < source.index("self._at_home(") < source.index("self._open_issue(")


def test_a_waiting_issue_names_no_cause_it_does_not_know():
    """28 December, 09:53: the day's number of issues was used up, and the room heard that GitHub could not be reached."""
    for lang, lines in fish_bot.ELSEWHERE_LINES.items():
        assert "GitHub" not in lines["failed"] and "{repo}" in lines["failed"], lang
