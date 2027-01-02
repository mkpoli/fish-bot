"""2 January 2027: a member asked what had become of the things they gave her to do, heard of the work of others, and had to ask again."""

import types

import pytest

import fish_bot
from test_fish_bot import ROOM, act, talk_to
from test_job_progress import MEMBER, room  # noqa: F401

HAN = "mkpoli/han-input"
OTHER = "@roysama:example"


@pytest.mark.parametrize("line", [
    "魚 前幾天讓你做的事怎麼樣了", "我讓你辦那幾樁呢", "大肥鱼，我要你做的事怎么样了", "大肥鱼，进度咋样了，我叫你做的事情", "我今天讓你辦的事一樣沒辦",
    "我提的那幾個 issue 呢", "How are my requests going?", "how are the things I gave you to do", "お願いした件どうなった？", "내가 부탁한 일은 어떻게 됐어?"])
def test_who_asks_about_their_own_jobs(line):
    assert fish_bot.asks_own_jobs(line)


@pytest.mark.parametrize("line", ["我要你做一件事", "讓你做個表情", "避讳字表加新条目有进度了吗", "他說「我讓你辦的事」", "這件事做得怎麼樣了", "幫我開個 issue", "I finished my tasks today.", "他讓你做的事怎麼樣了"])
def test_a_new_request_or_one_job_is_something_else(line):
    assert not fish_bot.asks_own_jobs(line)


def given(room, number, sender, line, *, title="Add a table", place=ROOM, days=1):
    event_id = f"$w{number}"
    room.store.add_event(event_id, place, sender, room.now - days * 86_400_000, line, "m.text", backfilled=False)
    room.store.add_issue(HAN, number, title, f"https://github.com/{HAN}/issues/{number}", place, event_id)
    room.store.db.execute("UPDATE issues SET created_at=? WHERE number=?", (room.now - days * 86_400_000, number))


@pytest.fixture
def busy(room):
    given(room, 805, MEMBER, "二重語也做一個表", title="Add doublets", days=2)
    given(room, 845, OTHER, "方言大詞典呢", title="Import dialects")
    room.board({"ref": f"{HAN}#805", "state": "running", "line": "表已畫好一半", "at": room.now - 1000}, {"ref": f"{HAN}#845", "line": "併了", "at": room.now})
    room.lookup.github = types.SimpleNamespace(open_in=lambda repo: [(845, "Import dialects")])
    return room


def test_only_their_own_jobs_are_listed(busy):
    (one,) = busy.ask("魚 前幾天讓你做的事怎麼樣了", mine=True)["jobs_of_this_member"]
    assert one["ref"] == f"{HAN}#805" and one["their_words"] == "二重語也做一個表" and one["line"] == "表已畫好一半" and one["issue"] == "closed"
    assert busy.asked == []


def test_a_comment_and_a_job_without_an_issue_count_too(busy):
    busy.store.add_event("$c", ROOM, MEMBER, busy.now, "琉球語也加進去", "m.text", backfilled=False)
    busy.store.keep_elsewhere("$c", f"{HAN}#845", ROOM, "Comment on #845", "text", "zh-Hant")
    busy.store.set_elsewhere("$c", f"{HAN}#845", state="opened", number=845, url="u")
    busy.store.add_event("$s", ROOM, MEMBER, busy.now, "畫一隻鯨魚", "m.text", backfilled=False)
    busy.board({"event_id": "$s", "room_id": ROOM, "title": "鯨魚圖", "line": "在畫", "at": busy.now}, at=busy.now + 1)
    jobs = busy.lookup.jobs_of(MEMBER, ROOM)
    assert {(one["ref"], one["title"]) for one in jobs} == {(f"{HAN}#845", "Import dialects"), (f"{HAN}#805", "Add doublets"), ("", "鯨魚圖")}


def test_another_account_counts_only_when_it_was_named(busy):
    assert busy.lookup.jobs_of("@second:example", ROOM) == []
    busy.store.merge_identities([{"canonical": "Reader", "aliases": []}])
    busy.store.db.execute("UPDATE identities SET mxids=? WHERE canonical='Reader'", (f'["{MEMBER}", "@second:example"]',))
    assert [one["ref"] for one in busy.lookup.jobs_of("@second:example", ROOM)] == [f"{HAN}#805"]


def test_what_began_in_a_private_room_stays_there(busy):
    given(busy, 900, MEMBER, "私下說的", place="!private:example")
    assert f"{HAN}#900" not in {one["ref"] for one in busy.lookup.jobs_of(MEMBER, ROOM)}
    assert f"{HAN}#900" in {one["ref"] for one in busy.lookup.jobs_of(MEMBER, "!private:example")}


def test_a_line_from_a_private_room_is_not_told_elsewhere(busy):
    busy.board({"ref": f"{HAN}#805", "room_id": "!private:example", "line": "launch cancelled", "at": busy.now}, at=busy.now + 1)
    (one,) = busy.lookup.jobs_of(MEMBER, ROOM)
    assert "line" not in one and one["ref"] == f"{HAN}#805"


def test_github_is_left_alone_after_a_failure(busy):
    read = []

    def fails(repo):
        read.append(repo)
        raise fish_bot.GitHubError("timed out")

    for number in range(3):
        busy.store.add_event(f"$m{number}", ROOM, MEMBER, busy.now, "x", "m.text", backfilled=False)
        busy.store.add_issue(f"mkpoli/r{number}", 10 + number, "T", "u", ROOM, f"$m{number}")
    busy.lookup.github = types.SimpleNamespace(open_in=fails)
    jobs = busy.lookup.jobs_of(MEMBER, ROOM)
    assert len(read) == 1 and len(jobs) == 4 and {one["issue"] for one in jobs} == {"unknown"}


def test_the_newest_come_first_whatever_they_are(busy):
    for number in range(20):
        given(busy, 300 + number, MEMBER, "old", days=3)
    busy.store.add_event("$s", ROOM, MEMBER, busy.now, "畫一隻鯨魚", "m.text", backfilled=False)
    busy.board({"event_id": "$s", "room_id": ROOM, "title": "鯨魚圖", "line": "在畫", "at": busy.now}, at=busy.now + 1)
    jobs = busy.lookup.jobs_of(MEMBER, ROOM)
    assert len(jobs) == 20 and jobs[0]["title"] == "鯨魚圖"


@pytest.mark.parametrize("say, back", [
    ("mkpoli/han-input#845 is complete.", True), ("https://github.com/other/repo/issues/805 is complete.", True), ("mkpoli/han-input#805 is half done.", False),
    ("還沒有，#845 是別人的。", False), ("表做好一半了。", False)])
def test_which_issue_a_reply_names(busy, say, back):
    busy.ask("我讓你辦那幾樁呢", mine=True)
    assert any("other work" in fault for fault in fish_bot.reply_faults(act(say), busy.lookup, request="我讓你辦那幾樁呢")) is back


def test_an_answer_about_others_goes_back(busy):
    line = "我讓你辦那幾樁呢"
    busy.ask(line, mine=True)
    assert any("you tell of other work" in fault for fault in fish_bot.reply_faults(act("han-input #845 併進爻，方言字表增到 815 條。"), busy.lookup, request=line))
    assert not any("other work" in fault for fault in fish_bot.reply_faults(act("二重語 #805 做好一半爻。"), busy.lookup, request=line))
    assert not any("other work" in fault for fault in fish_bot.reply_faults(act("han-input #845 併進爻。"), busy.lookup, request="方言字表呢"))


def test_she_has_the_list_before_she_answers(busy):
    bot = busy.bot
    bot.lookup.github = busy.lookup.github
    bot.gemini.act_value = act("二重語做好一半爻。")
    talk_to(bot, "大肥魚 前幾天讓你做的事怎麼樣了", "$q", sender=MEMBER)
    assert [one["ref"] for one in bot.gemini.room_facts["jobs_of_this_member"]] == [f"{HAN}#805"]
    talk_to(bot, "大肥魚 方言字表有進度了嗎", "$r", sender=MEMBER)
    assert "jobs_of_this_member" not in bot.gemini.room_facts and bot.lookup.their_jobs is None
