"""A member asks to add something to an issue that is open: it becomes a comment there, and the link follows."""

import dataclasses

import pytest

import fish_bot
from test_fish_bot import ROOM, decision, sent_texts
from test_issue_repository import Room

LINK = "https://github.com/mkpoli/han-input/issues/526"
PLACE = "mkpoli/han-input#526"
WRITTEN = f"{LINK}#issuecomment-77"


class Notes(Room):
    def answer(self, asked, state="opened", number=501, **more):
        found = super().answer(asked, state, number, **more)
        repo, _, on = asked["repo"].partition("#")
        if on and state == "opened":
            found["content"] |= {"number": int(on), "url": f"https://github.com/{repo}/issues/{on}#issuecomment-77", **more}
        return found

    def ask(self, line, *, note="A member proposes one phase for both.", reply="", event_id="$ask", reply_to=""):
        self.store.add_event(event_id, ROOM, "@qq_1:example", self.now, line, "m.text", backfilled=False, reply_to=reply_to)
        self.bot.gemini.decision = dataclasses.replace(decision(open=False, reply=reply), note=note)
        self.bot._answer(ROOM, event_id, fish_bot.Call("auto", line, "@qq_1:example"))


@pytest.fixture
def room(tmp_path, monkeypatch):
    return Notes(tmp_path, monkeypatch)


@pytest.mark.parametrize("line", [f"大肥魚，尝试解决issue 526 {LINK}, 并把你的建议放在issue上，添加注释", f"大肥魚，继续放错误报道到issue 526，报告到 {LINK}", f"大肥魚，把这点补充到 {LINK}"])
def test_it_is_written_on_the_issue_that_is_linked(room, line):
    room.answers = [{}]
    room.ask(line, reply="好的，这就写。已经记上了。")
    (asked,) = room.asked
    assert asked["repo"] == PLACE and "one phase for both" in asked["body"] and "https://matrix.to/#/" in asked["body"]
    assert sent_texts(room.matrix) == [f"写上去了：\n#526: {WRITTEN} 🐳"]
    assert room.store.outcome("$ask")[0] == "commented" and room.bot.github.created == room.bot.github.commented == []


def test_nothing_is_claimed_while_the_computer_is_off_and_the_link_follows(room):
    room.ask(f"大肥魚，把這點補充到 {LINK}")
    assert sent_texts(room.matrix) == [fish_bot.NOTE_LINES["zh-Hant"]["later"].format(repo=PLACE)]
    room.hear(room.answer(room.asked[0]), after=60)
    room.wait(60)
    assert sent_texts(room.matrix)[1:] == [f"之前說的那條寫到 #526 了：{WRITTEN} 🐳"]


def test_the_answer_must_be_about_that_issue(room):
    room.ask(f"大肥魚，把這點補充到 {LINK}")
    for number, url in ((527, WRITTEN), (526, LINK), (526, WRITTEN.replace("mkpoli/", "other/"))):
        room.hear(room.answer(room.asked[0], number=number, url=url) | {"content": {**room.asked[0], "state": "opened", "number": number, "url": url}}, after=5)
    assert room.store.elsewhere("$ask", PLACE)["state"] == ""


def test_her_own_repository_goes_the_same_way(room):
    room.answers = [{}]
    room.ask("大肥魚，把這點補充到 https://github.com/mkpoli/glyph-atlas/issues/12")
    assert room.asked[0]["repo"] == "mkpoli/glyph-atlas#12" and room.bot.github.commented == []


def test_the_line_counts_before_the_one_above_it(room):
    room.store.add_event("$above", ROOM, "@qq_2:example", room.now, f"看 {LINK}", "m.text", backfilled=False)
    room.store.add_issue("mkpoli/ids-input", 527, "Other", "https://github.com/mkpoli/ids-input/issues/527", ROOM, "$old")
    room.answers = [{}, {}]
    room.ask("把這點補充到 #527", reply_to="$above")
    room.ask("把這點補充進去", event_id="$b", reply_to="$above")
    assert [asked["repo"] for asked in room.asked] == ["mkpoli/ids-input#527", PLACE]


@pytest.mark.parametrize("line, place", [
    ("Add this to mkpoli/ids-input#527", "mkpoli/ids-input#527"), ("把這點補充到ids-input#7裡", "mkpoli/ids-input#7"),
    ("Please record this on #526", PLACE), ("把這點補充到#526裡", PLACE), ("把這點補充到issue 526裡", PLACE)])
def test_the_repository_comes_from_the_words_or_the_talk(room, line, place):
    room.store.add_event("$above", ROOM, "@qq_2:example", room.now, f"看 {LINK}", "m.text", backfilled=False)
    room.store.add_issue("mkpoli/ids-input", 526, "Other", "https://github.com/mkpoli/ids-input/issues/526", ROOM, "$old")
    room.answers = [{}]
    room.ask(line, reply_to="$above")
    assert [asked["repo"] for asked in room.asked] == [place]


def test_the_words_above_name_the_repository_too(room):
    room.store.add_event("$above", ROOM, "@qq_2:example", room.now, "看 mkpoli/ids-input#526", "m.text", backfilled=False)
    room.store.add_issue("mkpoli/han-input", 526, "Other", LINK, ROOM, "$old")
    room.answers = [{}]
    room.ask("把這點補充到 #526", reply_to="$above")
    assert [asked["repo"] for asked in room.asked] == ["mkpoli/ids-input#526"]


@pytest.mark.parametrize("line", ["add this to PR#526", "add this to other#526", "add this, see https://example.com/spec#526"])
def test_another_thing_with_that_number_is_not_the_issue(room, line):
    room.store.add_issue("mkpoli/han-input", 526, "Phases", LINK, ROOM, "$old")
    room.ask(line)
    assert not [asked for asked in room.asked if "#" in asked["repo"]]


@pytest.mark.parametrize("claim, goes", [("I'm writing this on #526.", True), ("這就補到 #7 裡。", True), ("已經寫到 #7 了。", True), ("要補到 #7 嗎？", False), ("還沒寫到 #7。", False), ("#7 還開著。", False)])
def test_words_about_writing_wait_for_the_link(claim, goes):
    assert (fish_bot.without_claims(claim) == "") is goes


def test_an_issue_that_is_only_mentioned_gets_no_comment(room):
    room.answers = [{}]
    line = f"把這點補充到 {LINK}，情況和 #999 一樣"
    assert fish_bot.named_issues(line, [])[1] == {"999"}
    room.store.add_event("$ask", ROOM, "@qq_1:example", room.now, line, "m.text", backfilled=False)
    room.bot.gemini.decision = dataclasses.replace(decision(open=False, reply=""), notes=((PLACE, "The same case."), ("other/repo#1", "x")))
    room.bot._answer(ROOM, "$ask", fish_bot.Call("auto", line, "@qq_1:example"))
    assert [asked["repo"] for asked in room.asked] == [PLACE]


@pytest.mark.parametrize("line", [f"大肥魚，{LINK} 進度怎樣？", "大肥魚，把這點補充到 #526", "大肥魚，把這點補充到 https://github.com/stranger/repo/issues/3", "大肥魚，添加一個表"])
def test_without_the_wish_or_a_sure_place_nothing_is_written(room, line):
    room.ask(line)
    assert not [asked for asked in room.asked if "#" in asked["repo"]] and room.bot.github.commented == []


def test_a_number_alone_is_known_by_the_issues_she_opened(room):
    room.store.add_issue("mkpoli/han-input", 526, "Phases", LINK, ROOM, "$old")
    room.answers = [{}]
    room.ask("大肥魚，把這點補充到 #526")
    assert room.asked[0]["repo"] == PLACE


def test_the_comment_that_is_sent_opens_with_her_name(room):
    room.store.db.execute("INSERT INTO people(room_id, user_id, display_name) VALUES(?, ?, '大肥魚')", (ROOM, room.bot.user_id))
    room.store.add_event("$hers", ROOM, room.bot.user_id, room.now, "在這裡～", "m.text", backfilled=False)
    room.answers = [{}]
    room.ask(f"大肥魚，把這點補充到 {LINK}")
    assert room.asked[0]["body"].startswith(fish_bot.COMMENT_OPENING)
