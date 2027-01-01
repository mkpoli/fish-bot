"""「let fish able to confirm progress」: how far a job is comes from the agent's line, and "not made" is never guessed."""

import json

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, act, sent_texts
from test_tell_dianxia import Account
from test_tell_dianxia import Room as Telling

MINUTE = 60_000
MEMBER = "@reader:example"


class Room(Telling):
    """The room with the board of the jobs. `replies` are what the computer reports, one for each look."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.replies, self.chunk = [], []
        self.bot.lookup.progress = self.lookup.progress = self.progress = fish_bot.Progress(self.store, self.matrix, USER)
        self.matrix.messages = lambda room_id, limit=0, from_token=None: self.look()

    def look(self):
        if self.replies:
            self.chunk.insert(0, self.event(**self.replies.pop(0)))
        return {"chunk": self.chunk}

    def event(self, state, sender=USER, event_id="", **more):
        return {"type": fish_bot.PROGRESS_STATE_TYPE, "sender": sender, "content": {"event_id": event_id or f"$ask{self.count}", "state": state, **more}}

    def board(self, *jobs, at=0):
        self.progress.hear_board({"at": at or self.now, "jobs": [
            {"id": f"j{n}", "title": "白文點校本", "state": "running", "line": "", "at": 0, "ref": "", "ref_state": "", "event_id": "", "room_id": "", "owner": "idle", **job}
            for n, job in enumerate(jobs)]})

    def ask(self, line="魚，白文做得怎麼樣了", about="白文點校本", reply_to="", **args):
        self.count += 1
        self.store.add_event(f"$ask{self.count}", ROOM, MEMBER, self.now, line, "m.text", backfilled=False, **({"reply_to": reply_to} if reply_to else {}))
        self.lookup.asked_in, self.lookup.caller = f"$ask{self.count}", MEMBER
        return self.lookup.run("job_progress", {"about": about, **args})

    @property
    def asked(self):
        return [content for _, kind, content in self.matrix.events if kind == fish_bot.PROGRESS_TYPE]


@pytest.fixture
def room(tmp_path, monkeypatch):
    return Room(tmp_path, monkeypatch)


def test_a_fresh_line_is_given_at_once(room):
    room.board({"line": "點校完成一半", "at": room.now - 30 * MINUTE})
    done = room.ask()
    assert done["confirmed"] is True and done["line"] == "點校完成一半" and done["line_written"] == fish_bot.stamp(room.now - 30 * MINUTE)
    assert room.asked == [] and not room.lookup.unconfirmed


@pytest.mark.parametrize("state, confirmed", [("sent", True), ("stopped", True), ("ready", False), ("waiting", False)])
def test_only_an_ended_job_does_not_age(room, state, confirmed):
    room.board({"line": "已送出", "state": state, "at": room.now - 40 * 3_600_000})
    assert room.ask()["confirmed"] is confirmed


def test_an_old_line_is_asked_about_and_the_answer_comes_under_the_question(room):
    """白文, 28 December 2026: the file was made and sent, and she said that nobody had begun."""
    room.board({"line": "準備中", "at": room.now - 5 * 3_600_000})
    done = room.ask()
    assert done["confirmed"] is False and "Never say that it is not made" in done["note"] and sum(room.pauses) <= 6
    assert room.asked == [{"event_id": "$ask1", "job": "j0"}]
    faults = fish_bot.reply_faults(act("這件事還沒開始做"), room.lookup, request="白文做得怎麼樣了")
    assert any("nobody confirmed" in fault for fault in faults)
    room.now += MINUTE
    room.bot.tell_progress()
    assert sent_texts(room.matrix) == []
    room.progress.hear(ROOM, room.event("answered", line="做好了，已經發到群裡", at=room.now, job="j0", job_state="sent"))
    room.bot.tell_progress()
    room.bot.tell_progress()
    (text,) = sent_texts(room.matrix)
    assert "做好了，已經發到群裡" in text and fish_bot.stamp(room.now) in text


def test_an_answer_at_once_is_said_in_the_turn(room):
    room.board({"line": "準備中", "at": room.now - 5 * 3_600_000})
    room.replies = [{"state": "asked", "owner": "working"}, {"state": "answered", "line": "做好了", "at": room.now, "job_state": "ready"}]
    done = room.ask()
    assert done["confirmed"] is True and done["line"] == "做好了" and done["state"] == "ready"
    room.now += 11 * MINUTE
    room.bot.tell_progress()
    assert sent_texts(room.matrix) == []


@pytest.mark.parametrize("state, after", [("silent", MINUTE), ("gone", MINUTE), ("", 10 * MINUTE)])
def test_a_silence_gives_the_last_line_unconfirmed_and_a_late_answer_follows(room, state, after):
    room.board({"line": "等掃描", "at": room.now - 5 * 3_600_000})
    room.ask()
    if state:
        room.progress.hear(ROOM, room.event(state))
    room.now += after
    room.bot.tell_progress()
    room.bot.tell_progress()
    (text,) = sent_texts(room.matrix)
    assert "等掃描" in text and "還沒確認" in text and not fish_bot._NOT_MADE_RE.search(text)
    room.now += 30 * MINUTE
    room.progress.hear(ROOM, room.event("answered", line="掃描到了，今天做", at=room.now))
    room.bot.tell_progress()
    assert "掃描到了" in sent_texts(room.matrix)[1]


def test_a_job_without_a_line_is_asked_by_its_number(room):
    room.board()
    assert room.ask(ref="mkpoli/glyph-atlas#12")["confirmed"] is False
    assert room.asked == [{"event_id": "$ask1", "ref": "mkpoli/glyph-atlas#12"}]
    room.now += 10 * MINUTE
    room.bot.tell_progress()
    assert sent_texts(room.matrix) == [f"{fish_bot.PROGRESS_LINES['zh-Hant']['nothing']} 🐳"]


def test_the_question_carries_no_word_of_the_member(room):
    room.board()
    room.ask(line="魚，我那本很私密的書呢", about="很私密的書")
    assert room.asked == [{"event_id": "$ask1"}]


def test_a_computer_that_is_off_is_not_asked(room):
    room.board({"line": "準備中", "at": room.now - 9 * 3_600_000}, at=room.now - 8 * 3_600_000)
    assert "cannot be reached" in room.ask()["note"] and room.asked == [] and room.lookup.unconfirmed


def test_which_one_is_asked_when_two_fit_and_the_thread_decides(room):
    room.board({"title": "廣韻點校", "line": "一", "at": room.now}, {"title": "廣韻點校二", "line": "二", "at": room.now, "event_id": "$began"})
    assert len(room.ask(about="廣韻點校")["which"]) == 2
    assert room.ask(about="廣韻點校", reply_to="$began")["line"] == "二"


@pytest.mark.parametrize("line", ["見 ~/projects/a/b.md", "寫在/home/x/y", "w85:pM 在做", "花了 $3", "token 在這", "日志:/var/log/fish.log", "config=/srv/a/b", "￥500", "在w1:p2运行中", "读取/data/private/out.txt", "拿到token了", "api-key=xyz"])
def test_private_lines_stay_out(room, line):
    room.board({"line": line, "at": room.now})
    assert room.progress.board()["jobs"][0]["line"] == ""


@pytest.mark.parametrize("sender, more", [("@other:example", {}), (USER, {"event_id": "$unknown"})])
def test_only_the_own_account_answers(room, sender, more):
    room.board({"line": "準備中", "at": 1})
    room.ask()
    room.progress.hear(ROOM, room.event("answered", sender=sender, line="假的", at=1, **more))
    assert room.store.progress_ask("$ask1")["state"] == ""


def test_an_older_board_does_not_replace_a_newer_one(room):
    room.board({"line": "新"})
    room.progress.hear_board({"at": room.now - 1, "jobs": []})
    room.progress.hear_board({"at": True, "jobs": []})
    assert len(room.progress.board()["jobs"]) == 1


def test_it_is_off_until_it_is_switched_on(room):
    assert "job_progress" in {tool["name"] for tool in room.lookup.specs()}
    room.lookup.progress = None
    assert "job_progress" not in {tool["name"] for tool in room.lookup.specs()}
    room.bot.tell_progress()
    assert isinstance(room.matrix, Account) and json.loads(fish_bot.FILTER)["account_data"]["types"] == [fish_bot.TOLD_KEY, fish_bot.JOBS_KEY]


@pytest.mark.parametrize("line", ["上線了 https://han.mkpo.li/taboo/a", "做了12/20頁", "已經合併 mkpoli/glyph-atlas#12"])
def test_links_and_counts_are_not_private(line):
    assert not fish_bot._PRIVATE_LINE_RE.search(line)


def test_a_job_of_a_private_room_is_known_there_only(room):
    room.board({"line": "準備中", "at": room.now, "room_id": "!private:example", "ref": "a/b#9"})
    assert "line" not in room.ask(ref="a/b#9")
    room.progress.shared = lambda room_id: room_id == "!private:example"
    assert room.ask(ref="a/b#9")["line"] == "準備中"


def test_one_message_asks_about_one_job(room):
    room.board({"title": "廣韻點校", "line": "一", "at": 1}, {"title": "集韻索引", "line": "二", "at": 1})
    room.replies = [{"state": "answered", "line": "做好了", "at": 1, "job_state": "sent"}]
    assert room.ask(about="廣韻點校")["line"] == "做好了"
    second = room.lookup.run("job_progress", {"about": "集韻索引"})
    assert second["line"] == "二" and second["confirmed"] is False and len(room.asked) == 1 and room.lookup.unconfirmed


def test_a_silence_at_once_is_said_once(room):
    room.board({"line": "等掃描", "at": 1})
    room.replies = [{"state": "silent"}]
    room.ask()
    room.bot.tell_progress()
    assert sent_texts(room.matrix) == []


def test_a_question_that_was_not_sent_promises_nothing(room, monkeypatch):
    room.board({"line": "等掃描", "at": 1})

    def refuse(*_, **__):
        raise fish_bot.MatrixError(500, "no")

    monkeypatch.setattr(room.matrix, "send", refuse)
    assert "promise no answer" in room.ask()["note"] and room.pauses == [] and room.store.progress_ask("$ask1") is None


def test_a_room_asks_only_so_often(room):
    room.board()
    for _ in range(fish_bot.PROGRESS_ASKS_PER_HOUR + 2):
        room.ask()
    assert len(room.asked) == fish_bot.PROGRESS_ASKS_PER_HOUR


@pytest.mark.parametrize("line, denies", [("まだ作業中です", False), ("まだ始めたばかり", False), ("还没动静", False), ("还没人动工", True), ("這件還沒開始", True), ("まだ作られていません", True), ("まだ作られています", False)])
def test_what_says_that_nothing_is_made(line, denies):
    assert bool(fish_bot._NOT_MADE_RE.search(line)) is denies


def test_a_line_without_a_time_is_not_confirmed(room):
    room.board({"line": "已送出", "state": "sent"})
    done = room.ask()
    assert done["confirmed"] is False and "line_written" not in done


def test_a_job_is_numbered_like_its_issue(room):
    """As the listener writes it: the number of an issue is the number of the job."""
    room.board({"id": "mkpoli/han-input#651", "ref": "mkpoli/han-input#651", "state": "sent", "line": "已上線。", "at": room.now - 1})
    assert room.ask(ref="mkpoli/han-input#651")["confirmed"] is True


def test_the_switch_stands_at_the_top_of_the_config(tmp_path):
    rest = '[matrix]\ntoken_file = "t"\n[gemini]\napi_key_file = "k"\n[bot]\nuser_id = "@a:b"\nrooms = ["!one:example"]\n'
    path = tmp_path / "config.toml"
    path.write_text("job_progress = true\n" + rest, encoding="utf-8")
    assert fish_bot.Config.load(path).job_progress is True


class Hub:
    def __init__(self, **item):
        self.read, self.value = [], {"title": "點校", "state": "closed", "url": "https://github.com/a/b/issues/98", "pull_request": False, "closed": "2026-12-28 09:39",
                                     "closed_as": "completed", "comments": [{"author": "", "body": "已補上三處"}, {"author": "review[bot]", "body": "summary"}], **item}

    def item(self, repo, number):
        self.read.append((repo, number))
        if self.value["title"] == "":
            raise fish_bot.GitHubError("503")
        return self.value


@pytest.mark.parametrize("item, ended", [
    ({}, "completed"), ({"closed_as": "not planned"}, "not planned"), ({"closed_as": "duplicate"}, "duplicate"), ({"closed_as": ""}, "closed"),
    ({"pull_request": True, "merged": True, "closed_as": ""}, "merged"), ({"pull_request": True, "merged": False, "closed_as": ""}, "closed without being merged"),
    ({"pull_request": True, "closed_as": ""}, "closed")])
@pytest.mark.parametrize("on_board", [True, False])
def test_a_closed_issue_without_a_line_is_told_from_github(room, item, ended, on_board):
    """29 December 2026: some forty jobs stood as waiting whose issue had long been closed."""
    room.lookup.github = Hub(**item)
    room.board(*[{"ref": "a/b#98", "state": "waiting", "ref_state": "closed"}] * on_board)
    done = room.ask(ref="a/b#98")
    assert done["github"] == ended and done["confirmed"] is True and "state" not in done and "never say live" in done["note"]
    assert done["last_comments"] == ["已補上三處"] and done["closed"] == "2026-12-28 09:39"
    assert room.asked == [] and room.lookup.github.read == [("a/b", 98)] and not room.lookup.unconfirmed


@pytest.mark.parametrize("item", [{"state": "open"}, {"title": ""}])
def test_an_open_issue_or_a_silent_github_leaves_the_question_to_the_agent(room, item):
    room.lookup.github = Hub(**item)
    room.board({"ref": "a/b#98", "state": "waiting", "ref_state": "open"})
    assert room.ask(ref="a/b#98")["confirmed"] is False and len(room.asked) == 1


def test_an_old_line_of_a_closed_issue_is_still_asked_about(room):
    room.lookup.github = Hub()
    room.board({"ref": "a/b#98", "state": "running", "line": "準備中", "at": room.now - 5 * 3_600_000, "ref_state": "open"})
    done = room.ask(ref="a/b#98")
    assert done["github"] == "completed" and done["ref_state"] == "closed" and done["line"] == "準備中" and done["confirmed"] is False and len(room.asked) == 1


def test_of_two_jobs_a_closed_one_without_a_line_is_not_called_waiting(room):
    room.board({"ref": "a/b#1", "state": "waiting", "ref_state": "closed"}, {"ref": "a/b#2", "state": "waiting", "ref_state": "open"})
    assert {job["ref"]: job["state"] for job in room.ask()["which"]} == {"a/b#1": "closed", "a/b#2": "waiting"}


@pytest.mark.parametrize("written, here", [("2026-12-28T19:48:33Z", "2026-12-29 04:48"), ("", ""), (None, ""), ("yesterday", "")])
def test_times_of_github_are_told_in_the_time_of_the_rooms(written, here):
    """29 December 2026, 11:32: an issue closed at 04:48 that morning was said to be closed on the evening before."""
    assert fish_bot.hub_time(written) == here


FORWARDED = "[轉發的內容] 轉發的聊天記錄 · 群聊的聊天记录\n> 大肥魚:\n> 朝鮮國字聲韻圖按您說的次序重排了，見圖：\n> ・韻：收唇、收喉、收舌。"


@pytest.mark.parametrize("before, room_name, start, line", [
    (["没让你搞成这样mermaid的形式", FORWARDED, "[image] [轉發的內容] DE0EE311.png"], "中文", "刚才问的进度：", "图还没做好"),
    ([FORWARDED], "中文", "刚才问的进度：", "图还没做好"),
    (["這張圖畫得真好，謝謝"], "中文", "剛才問的進度：", "圖還沒做好"),
    ([], "English", "How far it is: ", "圖還沒做好"),
])
def test_a_bare_call_is_answered_in_the_language_of_its_writer(room, before, room_name, start, line):
    """「鱼」 of 29 December 2026: the answer began in English, and went into Traditional after posts of hers were forwarded."""
    room.store.set_room(ROOM, room_name, "")
    for n, body in enumerate(before):
        room.store.add_event(f"$before{n}", ROOM, MEMBER, room.now - MINUTE + n, body, "m.text", backfilled=False)
    room.board({"line": "", "at": 0})
    room.ask("鱼" if room_name == "中文" else "fish?")
    room.bot.lookup.progress.hear(ROOM, room.event("answered", line="图还没做好", at=room.now, job_state="running"))
    room.bot.tell_progress()
    said = sent_texts(room.matrix)[-1]
    assert said.startswith(start) and line in said


def test_proactive_milestone_posts_single_bubble_reply_and_dedupes(room):
    room.store.set_room(ROOM, "中文", "")
    room.store.add_event("$orig", ROOM, MEMBER, room.now - MINUTE, "鱼，帮我看下这个功能什么时候好", "m.text", backfilled=False)
    milestone = {
        "type": fish_bot.PROGRESS_STATE_TYPE,
        "sender": USER,
        "origin_server_ts": room.now,
        "content": {
            "news": "milestone",
            "job": "mkpoli/fish-bot#186",
            "state": "ready",
            "line": "贴纸页面已经做好，正在等合入",
            "ref": "mkpoli/fish-bot#186",
            "reply_to": "$orig",
        },
    }
    room.progress.hear(ROOM, milestone)
    # Duplicate event replay must be ignored.
    room.progress.hear(ROOM, milestone)
    room.bot.tell_progress()
    room.bot.tell_progress()
    assert len(sent_texts(room.matrix)) == 1
    msg = sent_texts(room.matrix)[0]
    assert "\n" not in msg
    assert "贴纸页面已经做好" in msg
    assert "https://github.com/mkpoli/fish-bot/issues/186" in msg
    assert msg.endswith("🐳")
    posted_content = room.matrix.sent[-1][1]
    assert posted_content.get("m.relates_to", {}).get("m.in_reply_to", {}).get("event_id") == "$orig"


def test_proactive_milestone_respects_quiet_hours_muted_room_and_ref_boundaries(room, monkeypatch):
    room.store.set_room(ROOM, "English", "")
    # Prefix #120 or other repo link must NOT suppress appending the URL for a/b#12.
    formatted = fish_bot.format_milestone("en", "Finished #120 (see https://github.com/a/b/issues/99)", "ready", "a/b#12")
    assert "https://github.com/a/b/issues/12" in formatted

    monkeypatch.setattr(fish_bot, "agents_may_answer", lambda now: False)
    room.progress.hear(ROOM, {
        "type": fish_bot.PROGRESS_STATE_TYPE,
        "sender": USER,
        "origin_server_ts": room.now,
        "content": {
            "news": "milestone",
            "job": "mkpoli/fish-bot#200",
            "state": "sent",
            "line": "Live on the site now (mkpoli/fish-bot#200)",
            "ref": "mkpoli/fish-bot#200",
            "reply_to": "",
        },
    })
    room.bot.tell_progress()
    assert sent_texts(room.matrix) == []
    monkeypatch.setattr(fish_bot, "agents_may_answer", lambda now: True)
    # Muted room (quiet:{room_id}) must also suppress proactive milestones until unmuted.
    room.store.set_setting(f"quiet:{ROOM}", "1")
    room.bot.tell_progress()
    assert sent_texts(room.matrix) == []
    room.store.set_setting(f"quiet:{ROOM}", "")
    room.bot.tell_progress()
    (msg,) = sent_texts(room.matrix)
    assert msg.startswith("Update: Live on the site now (mkpoli/fish-bot#200)")
    # Ref already present in line, so no duplicate URL appended.
    assert "github.com" not in msg


def test_redundant_followup_progress_bubble_is_suppressed_when_unchanged(room):
    """18:45-18:47 #zh: don't post a second '刚才问的进度：排队中' bubble 10s after already reporting queued."""
    room.board({"state": "waiting", "line": "排队中", "at": room.now - 5 * 3_600_000})
    room.ask()
    room.progress.hear(ROOM, room.event("answered", line="排队中，尚未启动", at=room.now, job="j0", job_state="waiting"))
    room.bot.tell_progress()
    assert sent_texts(room.matrix) == []
    assert room.store.progress_ask("$ask1")["said"] == "answered"

    # When state or concrete progress actually changes, the follow-up MUST still be sent.
    room.board({"state": "waiting", "line": "排队中", "at": room.now - 5 * 3_600_000})
    room.ask()
    room.progress.hear(ROOM, room.event("answered", line="已开 PR #215，正在跑测试", at=room.now, job="j0", job_state="running"))
    room.bot.tell_progress()
    assert len(sent_texts(room.matrix)) == 1
    assert "PR #215" in sent_texts(room.matrix)[0]


@pytest.mark.parametrize("bad_event", [
    {"type": fish_bot.PROGRESS_STATE_TYPE, "sender": "@other:example", "content": {"news": "milestone", "job": "j1", "state": "running", "line": "done"}},
    {"type": fish_bot.PROGRESS_STATE_TYPE, "sender": USER, "content": {"news": "milestone", "job": "j1", "state": "running", "line": "see /home/user/secret.txt"}},
    {"type": fish_bot.PROGRESS_STATE_TYPE, "sender": USER, "origin_server_ts": 1, "content": {"news": "milestone", "job": "j1", "state": "running", "line": "old update"}},
])
def test_proactive_milestone_filters_untrusted_private_and_stale_events(room, bad_event):
    room.progress.hear(ROOM, bad_event)
    room.bot.tell_progress()
    assert sent_texts(room.matrix) == []


class HubWithPRs(Hub):
    def __init__(self, pulls, merged_nums=(), fail_detail=False, **item):
        super().__init__(state="open", **item)
        self.pulls = pulls
        self.merged_nums = set(merged_nums)
        self.fail_detail = fail_detail

    def issues_about(self, terms, repos, kind="issue"):
        assert kind == "pr"
        return list(self.pulls)

    def item(self, repo, number):
        self.read.append((repo, number))
        if self.fail_detail and number != 98:
            raise fish_bot.GitHubError("GitHub answered 403: rate limit")
        if number in self.merged_nums:
            return {"title": f"PR {number}", "state": "closed", "pull_request": True, "merged": True, "url": f"https://github.com/{repo}/pull/{number}", "comments": []}
        return super().item(repo, number)


def test_open_issue_progress_checks_linked_open_and_merged_prs(room):
    room.lookup.github = HubWithPRs(
        pulls=[
            {"repo": "a/b", "number": 98, "title": "self", "body": "", "state": "open", "url": "https://github.com/a/b/issues/98"},
            {"repo": "a/b", "number": 100, "title": "Fix other/repo#98", "body": "Touches other/repo#98 and #980", "state": "open", "url": "https://github.com/a/b/pull/100"},
            {"repo": "a/b", "number": 101, "title": "fix(ui): add comparison tab", "body": "Closes #98", "state": "open", "url": "https://github.com/a/b/pull/101", "updated": "2027-01-01"},
            {"repo": "a/b", "number": 102, "title": "feat: merged helper", "body": "Fixes a/b#98", "state": "closed", "url": "https://github.com/a/b/pull/102", "updated": "2027-01-01"},
            {"repo": "a/b", "number": 103, "title": "abandoned draft", "body": "Refs #98", "state": "closed", "url": "https://github.com/a/b/pull/103", "updated": "2026-12-30"},
        ],
        merged_nums={102},
    )
    room.board({"ref": "a/b#98", "state": "waiting", "ref_state": "open"})
    done = room.ask(ref="a/b#98")
    assert done["confirmed"] is False
    assert [pr["ref"] for pr in done["linked_prs"]] == ["a/b#101", "a/b#102"]
    assert [pr["state"] for pr in done["linked_prs"]] == ["open", "merged"]
    assert "linked_prs" in done["note"] and "report their number" in done["note"]


def test_linked_pr_detail_stops_immediately_on_rate_limit(room):
    hub = HubWithPRs(
        pulls=[{"repo": "a/b", "number": n, "title": f"PR {n}", "body": "Fixes #98", "state": "closed", "url": f"https://github.com/a/b/pull/{n}"} for n in range(110, 118)],
        fail_detail=True,
    )
    room.lookup.github = hub
    room.board({"ref": "a/b#98", "state": "waiting", "ref_state": "open"})
    room.ask(ref="a/b#98")
    # One call for _closed_issue(98) + at most ONE failed detail call (stopped on first GitHubError).
    assert len([n for _, n in hub.read if n != 98]) == 1
