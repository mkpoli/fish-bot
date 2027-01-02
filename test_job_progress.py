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


# #zh, 2 January 2027: the files went out at 06:30, two jobs got their lines at 06:41, and both lines were posted at 08:00.
ERRATA = "已將校正後的 USourceData-18.0.0.txt 勘誤（935 條／614 項，含 .xlsx 與 .pdf）發送至 #zh 回覆 Roysama"
ERRATA_MORE = "已將校正後的 USourceData-18.0.0.txt 勘誤（935 條／614 項，剔除 17 條 UAX #45 允許項目，含 .xlsx 與 .pdf）發送至 #zh 回覆 Roysama"
ERRATA_POST = ("@Roysama老师，您要的 USourceData-18.0.0.txt 的勘误表做好了，Excel 和 PDF 各一份，内容相同 🐳\n\n3689 条全部用程序核过，共列出 935 处，涉及 614 个条目。例如：\n"
               "· IDS 残缺或多出部件：8 处（UK-01545 𰻜 只写了「⿺辶」）\n\n这些是程序挑出来的，还没有逐条人工确认。\n\n表只在群里校对用，没有寄给任何人。 ✴️")
ELSEWHERE = "!elsewhere:example"


@pytest.fixture
def news(room, monkeypatch):
    """Report milestones and give what was posted for them, by room."""
    monkeypatch.setattr(fish_bot, "agents_may_answer", lambda now: True)
    room.store.set_room(ROOM, "中文", "")
    room.store.set_room(ELSEWHERE, "Glyph Atlas", "")
    room.bot.active_rooms.add(ELSEWHERE)
    room.matrix.canonical_alias = lambda room_id: {ROOM: "#zh:example", ELSEWHERE: "#atlas:example"}.get(room_id, "")

    class News:
        posts = 0

        def hear(self, line, ref="mkpoli/ids-input#1410", state="sent", room_id=ROOM, at=0, **more):
            room.progress.hear(room_id, {"type": fish_bot.PROGRESS_STATE_TYPE, "sender": USER, "origin_server_ts": fish_bot.now_ms(), "content": {
                "news": "milestone", "job": ref, "state": state, "line": line, "ref": ref, "at": at or room.now, **more}})

        def agent(self, body, room_id=ROOM, ago=11 * MINUTE, relay=True):
            self.posts += 1
            room.store.add_event(f"$post{self.posts}", room_id, USER, room.now - ago, body, "m.text", backfilled=False)
            if relay:
                room.store.add_relay_post(f"$post{self.posts}")

        def told(self, room_id=ROOM):
            room.bot.tell_progress()
            return [content["body"] for where, content, *_ in room.matrix.sent if where == room_id]

    return News()


def test_the_two_lines_on_files_already_in_the_room_stay_out(room, news):
    news.agent(ERRATA_POST)
    news.hear(ERRATA_MORE)
    news.hear(ERRATA, "mkpoli/han-input#800", at=room.now + 1000)
    assert news.told() == []
    assert room.store.milestones_pending() == []
    # A restart reads the events again, and nothing comes back.
    room.store.db.execute("DELETE FROM events")
    news.hear(ERRATA_MORE)
    news.hear(ERRATA, "mkpoli/han-input#800", at=room.now + 1000)
    assert news.told() == []


@pytest.mark.parametrize("line", [
    "已將校正後的 USourceData-18.0.0.txt 勘誤（935 條／614 項）整理成表",
    "USourceData-18.0.0.txt 勘誤表做好了，共 935 處、614 個條目",
])
def test_a_post_in_the_room_shows_that_it_was_delivered(news, line):
    news.agent(ERRATA_POST)
    news.hear(line)
    assert news.told() == []


@pytest.mark.parametrize("line", [
    ERRATA, "表已做好，已發到 #zh。", "原圖已核對，結果記於 #3630 並回覆 #中文。", "常春州5首已合併部署至 https://han.mkpo.li/thanh-hoa 並在房內回報。",
    "《廣韻》35 條已上線，說明已發到 #zh", "Retagged 27 records, and replied in #atlas & #zh.", "Posted the errata to #zh", "Posted the errata to #zh:example",
])
def test_a_line_that_names_this_room_as_the_receiver_is_enough(news, line):
    news.hear(line)
    assert news.told() == []


@pytest.mark.parametrize("line", [
    "發送至 #zh 的圖片現在都附說明，已上線", "#zh 的回覆規則已修好並上線", "修好後會發到 #zh", "還沒發到 #zh", "尚未發送至 #zh", "未能發到 #zh",
    "聲韻圖已發到群裡了。現在也可以直接叫大肥魚把某一頁的表格發成一張圖。", "圖已發到 #zh-archive", "《廣韻》35 條已上線，舊版勘誤已發到 #zh", "《廣韻》的字頭索引已修好，索引的錯誤截圖已發到 #zh", "《廣韻》35 條已上線，《廣韻》舊版勘誤已發到 #zh", "已將《字貫》勘誤 41 條發送至 #atlas，並通知群友", "《廣韻》35 條，請發到 #zh", "《廣韻》35 条、#zh に投稿します", "Posted the errata to #zh:other.example", "Not yet posted to #zh", "Will be posted to #zh",
])
def test_a_line_that_only_mentions_the_room_is_posted(news, line):
    news.hear(line)
    assert len(news.told()) == 1


def test_a_delivery_to_another_room_silences_only_that_room(news):
    news.agent(ERRATA_POST, room_id=ELSEWHERE)
    news.hear("USourceData-18.0.0.txt 勘誤表做好了，共 935 處、614 個條目")
    news.hear("已將《字貫》勘誤 41 條發送至 #atlas", "mkpoli/ids-input#7")
    assert len(news.told()) == 2
    news.hear("已將《字貫》勘誤 41 條發送至 #zh", "mkpoli/ids-input#7", room_id=ELSEWHERE)
    assert len(news.told(ELSEWHERE)) == 1


@pytest.mark.parametrize("post", [
    "",
    "《廣韻》的 35 條避諱字做好了，等合併後上線（#820）",   # made, and not live yet
    "《廣韻》的 35 條避諱字做好了（#820）",                # says nothing of going live
    "《廣韻》的 24 條避諱字已上線（#820）",                # other numbers
    "《集韻》的 35 條避諱字已上線（#819）",                # another book
    "《廣韻》的 35 條避諱字排隊中，《集韻》已上線（#820）",
    "【要不要上線？】《廣韻》的 35 條避諱字做好了（#820），可以就回覆「可以」",
    "《廣韻》的 35 條避諱字沒有上線，部署失敗了（#820）",
    "《廣韻》的 35 條避諱字已做好，《集韻》已上線（#820）",
    "《廣韻》的 35 條避諱字已做好，首頁已上線（#820）",
    "《廣韻》的 35 條避諱字還不能上線（#820）",
    "《廣韻》的 35 條避諱字可以上線了（#820）",
    "《廣韻》的 35 條避諱字已做好，《廣韻》的 24 條反切已上線（#820）",
    "《廣韻》的 35 條避諱字已做好，已部署首頁（#820）",
    "《廣韻》的 35 條避諱字已做好，避諱字說明頁已上線（#820）",
    "《廣韻》的 35 條反切已上線（#819）",                  # another matter of the same book
])
def test_a_fix_that_went_live_and_was_not_announced_is_posted(news, post):
    if post:
        news.agent(post)
    news.hear("《廣韻》的 35 條避諱字已上線", "mkpoli/han-input#820")
    (said,) = news.told()
    assert "35" in said


def test_a_fix_that_was_announced_as_live_is_not_posted_again(news):
    news.agent("@甲老師，《廣韻》的 35 條避諱字上線了，謝謝您 https://github.com/mkpoli/han-input/issues/820")
    news.hear("《廣韻》的 35 條避諱字已上線", "mkpoli/han-input#820")
    assert news.told() == []


@pytest.mark.parametrize("post, line", [
    ("《廣韻》的 35 條避諱字已上線（#820）", "《廣韻》的 35 條避諱字已上線，手機版的顯示也已修好"),
    ("《廣韻》的 35 條避諱字已上線，手機版的顯示仍有錯誤（#820）", "《廣韻》的 35 條避諱字已上線，手機版的顯示也已修好"),
    ("《廣韻》的 35 條避諱字已上線（#820）", "《廣韻》的 35 條避諱字已撤回"),
    ("《廣韻》的 35 條避諱字已上線（#820）", "《廣韻》的 35 條避諱字已刪除"),
    ("《廣韻》的 35 條避諱字桌面版已上線（#820）", "《廣韻》的 35 條避諱字手機版已上線"),
    ("35 records are not live (#820)", "35 records are live"),
])
def test_what_an_earlier_post_did_not_tell_is_posted(news, post, line):
    news.agent(post)
    news.hear(line, "mkpoli/han-input#820")
    assert len(news.told()) == 1


def test_her_own_line_that_it_is_ready_does_not_hide_that_it_is_live(news):
    news.hear("《廣韻》的 35 條避諱字已做好", "mkpoli/han-input#820", state="ready")
    (said,) = news.told()
    news.agent(said, relay=False, ago=0)
    news.hear("《廣韻》的 35 條避諱字已做好", "mkpoli/han-input#820", state="sent")
    assert len(news.told()) == 2


TWIN = "USourceData-18.0.0.txt 勘誤表共 935 處、614 個條目，說明頁已上線"
TWIN_MORE = "USourceData-18.0.0.txt 勘誤表共 935 處、614 個條目（剔除 17 條允許項目），說明頁已上線"


@pytest.mark.parametrize("first, second", [(TWIN, TWIN_MORE), (TWIN_MORE, TWIN), (TWIN, TWIN), (TWIN, TWIN.replace("已上線", "上線了")), (TWIN, TWIN.replace("上線", "部署")), (TWIN, "USourceData-18.0.0.txt 勘误表共 935 处、614 个条目，说明页已上线。")])
@pytest.mark.parametrize("together", [True, False])
def test_near_copies_of_two_jobs_are_posted_once(room, news, first, second, together):
    news.hear(first)
    if not together:
        assert len(news.told()) == 1
    news.hear(second, "mkpoli/han-input#800", at=room.now + 1000)
    assert len(news.told()) == 1
    assert room.store.milestones_pending() == []
    # Long after the window the second one still stays out.
    room.store.db.execute("UPDATE progress_milestones SET posted_at=posted_at-?", (fish_bot.SAME_NEWS_MS * 2,))
    news.hear(second, "mkpoli/han-input#800", at=room.now + 1000)
    assert len(news.told()) == 1


@pytest.mark.parametrize("first, second", [
    ("《廣韻》的 35 條避諱字已上線", "《廣韻》的 24 條避諱字已上線"),
    ("《廣韻》的 35 條避諱字已上線", "《集韻》的 35 條避諱字已上線"),
    ("說文的字頭索引已改正並上線，手機上也能正常顯示", "玉篇的字頭索引已改正並上線，手機上也能正常顯示"),
    ("「㮺」的切圖已補上並上線", "「楍」的切圖已補上並上線"),
    ("方言字 23 條已上線", "方言字第二批 23 條已上線"),
    ("避諱字表的手機版已上線", "避諱字表已上線"),
    ("《廣韻》35 條、《集韻》24 條避諱字已上線", "《廣韻》35 條、《集韻》24 條避諱字未上線"),
    ("已修好並上線", "已修好並上線"),
    ("《廣韻》35 條避諱字已做好", "《廣韻》35 條避諱字已做好並上線"),
    ("《廣韻》35 條避諱字已上線", "《廣韻》35 條避諱字已上線，撤回 2 條"),
    ("《廣韻》35 條避諱字已上線", "《廣韻》35 條避諱字（撤回 2 條）已上線"),
    ("「後」的切圖已補上並上線", "「后」的切圖已補上並上線"),
    ("《廣韻》35 條避諱字（測試站）已上線", "《廣韻》35 條避諱字已上線"),
    ("《廣韻》35 條避諱字（僅限管理員）已上線", "《廣韻》35 條避諱字已上線"),
    ("《字彙》3 條的 ⿰亻後 已上線", "《字彙》3 條的 ⿰亻后 已上線"),
])
def test_lines_that_share_words_and_differ_in_substance_are_both_posted(room, news, first, second):
    news.hear(first)
    news.hear(second, "mkpoli/han-input#800", at=room.now + 1000)
    assert len(news.told()) == 2


def test_another_state_or_another_room_is_news(room, news):
    news.hear(TWIN, state="ready")
    news.hear(TWIN, state="sent", at=room.now + 1000)
    news.hear(TWIN, state="sent", room_id=ELSEWHERE)
    assert len(news.told()) == 2 and len(news.told(ELSEWHERE)) == 1


def test_a_number_that_comes_later_is_news_and_so_is_the_line_of_the_next_day(room, news):
    news.hear(TWIN)
    assert len(news.told()) == 1
    news.hear(TWIN_MORE, at=room.now + 60 * MINUTE)
    assert len(news.told()) == 2
    room.store.db.execute("UPDATE progress_milestones SET posted_at=posted_at-?", (fish_bot.SAME_NEWS_MS + MINUTE,))
    news.hear(TWIN, "mkpoli/han-input#800", at=room.now + 24 * 60 * MINUTE)
    assert len(news.told()) == 3


def test_a_copy_waits_for_the_first_to_go_out(room, news, monkeypatch):
    """A line that could not be sent does not count as told."""
    send, tries = room.matrix.send, []

    def refuse_once(*args, **more):
        tries.append(args)
        if len(tries) == 1:
            raise fish_bot.MatrixError(500, "no")
        return send(*args, **more)

    monkeypatch.setattr(room.matrix, "send", refuse_once)
    news.hear(TWIN)
    news.hear(TWIN, "mkpoli/han-input#800")
    assert len(news.told()) == 1
    assert len(news.told()) == 1 and room.store.milestones_pending() == []
