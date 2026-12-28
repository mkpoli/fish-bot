"""The morning of 28 December: she told the room that 殿下 had written comments on an issue which she and a program had
written with the shared account, and went by one that was wrong."""

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, act, arrive, checked_lookup, event, faults, issue_room

HERS = "### Progress check\n\n---\nFrom the Matrix discussion in [#中文](https://matrix.to/#/!r) on 2026-12-28.\n\n<!-- from-chat 956b -->"
PROGRAM = "No draft pull request came of this: 文件也尚未生成。"


def github(monkeypatch, *, hidden=(), broken=False):
    github = fish_bot.GitHub("token", "mkpoli/glyph-atlas")
    comments = [{"id": 1, "user": {"login": "mkpoli"}, "body": PROGRAM}, {"id": 2, "user": {"login": "mkpoli"}, "body": HERS},
                {"id": 3, "user": {"login": "someone"}, "body": "me too"}]

    def call(method, path, body=None, accept="", timeout=None):
        if path == "/graphql":
            assert body["variables"] == {"owner": "mkpoli", "name": "unencoded-db", "number": 682}
            if broken:
                raise fish_bot.GitHubError("GitHub answered 502")
            return {"data": {"repository": {"issueOrPullRequest": {"comments": {"nodes": [{"databaseId": one, "isMinimized": one in hidden} for one in (1, 2, 3)]}}}}}
        return comments if "/comments" in path else {"title": "t", "user": {"login": "mkpoli"}, "body": "b", "comments": 3}

    monkeypatch.setattr(github, "_call", call)
    return github.item("mkpoli/unencoded-db", 682)


def test_each_comment_says_who_wrote_it(monkeypatch):
    item = github(monkeypatch)
    assert [one["author"] for one in item["comments"]] == [fish_bot.SHARED_NOTE, fish_bot.HER_NOTE, "someone"]
    assert item["author"] == fish_bot.SHARED_NOTE


def test_an_outdated_comment_is_left_out(monkeypatch):
    assert [one["body"] for one in github(monkeypatch, hidden={1})["comments"]] == [HERS, "me too"]
    assert len(github(monkeypatch, hidden={1}, broken=True)["comments"]) == 3


@pytest.mark.parametrize("line, wrong", [
    ("unencoded-db #682 还开着，殿下在评论里写了「In work」", True), ("最后一条还是殿下那边的回话：这轮不改代码", True), ("殿下在 #682 說過先不做", True),
    ("殿下的留言說文件還沒好", True), ("#682 還開著，底下的留言說文件還沒好", False), ("這條留給殿下決定", False), ("殿下說明天再看", False),
    ("可以在 #682 留言給殿下", False), ("本鯨在 #682 留了一條", False), ("不能確定這是殿下的留言。", False), ("這不是殿下的留言，是本鯨寫的。", False)])
def test_words_on_an_issue_are_not_given_to_the_owner(tmp_path, line, wrong):
    found = faults(checked_lookup(tmp_path, ran=("github_item",)), line)
    assert any("same account" in fault for fault in found) is wrong
    assert not any("same account" in fault for fault in faults(checked_lookup(tmp_path, ran=("site_state",)), line))


def test_a_quoted_mark_is_no_mark():
    assert fish_bot.written_by("mkpoli", "Please remove the `<!-- from-chat ` marker from the template.") == fish_bot.SHARED_NOTE
    assert fish_bot.written_by("mkpoli", HERS + "\n\nThat was wrong.") == fish_bot.SHARED_NOTE
    assert fish_bot.written_by("mkpoli", fish_bot.comment_body("Noted.", "!r:x", "中文", "2026-12-28")) == fish_bot.HER_NOTE


def test_hidden_comments_do_not_crowd_out_the_others(monkeypatch):
    github = fish_bot.GitHub("token", "mkpoli/glyph-atlas")
    comments = [{"id": number, "user": {"login": "x"}, "body": f"c{number}"} for number in range(1, 7)]

    def call(method, path, body=None, accept="", timeout=None):
        if path == "/graphql":
            return {"data": {"repository": {"issueOrPullRequest": {"comments": {"nodes": [{"databaseId": one, "isMinimized": one > 1} for one in range(1, 7)]}}}}}
        if "/comments" in path:
            page = int(path.rsplit("page=", 1)[1])
            return comments[page * 5 - 5:page * 5]
        return {"title": "t", "comments": 6}

    monkeypatch.setattr(github, "_call", call)
    assert [one["body"] for one in github.item("mkpoli/glyph-atlas", 7)["comments"]] == ["c1"]


def test_the_comments_carry_their_time(monkeypatch):
    assert all("written" in one for one in github(monkeypatch)["comments"])


def test_a_bare_question_takes_its_subject_from_the_line_above(tmp_path):
    """09:22: 「问你伙伴啊，进度」 under her line about the 白文 files, which a tab had reported as made."""
    bot, _, store, _ = issue_room(tmp_path, desk=None, act_value=act("已經做好，等站主決定。"))
    now = fish_bot.now_ms()
    made = "@渚老师，白文的xlsx和PDF已经做好，共304条。要先请站主看过，现在还不能发出来。"
    for number, body in enumerate([made, *(f"樂譜頁第{one}則" for one in range(12))]):
        store.add_event(f"$p{number}", ROOM, USER, now - 50_000_000 + number, body, "m.text", backfilled=False)
        store.add_relay_post(f"$p{number}")
    store.add_event("$hers", ROOM, USER, now - 60_000, "Roysama老师，#682 还开着，白文那份 xlsx 和 PDF 还没生成。", "m.text", backfilled=False)
    arrive(bot, {**event("鱼，问你伙伴啊，进度", sender="@r:example", event_id="$q"),
                 "content": {"msgtype": "m.text", "body": "鱼，问你伙伴啊，进度", "m.relates_to": {"m.in_reply_to": {"event_id": "$hers"}}}})
    assert [one["body"] for one in bot.gemini.room_facts["agent_posts_on_this"]] == [made]


def test_a_comment_opens_with_who_wrote_it():
    body = fish_bot.comment_body("The export is asked for again.", "!r:x", "中文", "2026-12-29")
    assert body.startswith("**From 大肥魚, the bot of the chat, for a member there:**\n\nThe export is asked for again.")
    assert fish_bot.comment_body(body, "!r:x", "中文", "2026-12-29") == body
    assert fish_bot.for_github(body) == body and fish_bot.written_by("mkpoli", body) == fish_bot.HER_NOTE


def test_her_name_stays_where_the_names_of_members_go():
    body = fish_bot.comment_body("千千结 asks for it.", "!r:x", "中文", "2026-12-29")
    cleaned = fish_bot.nameless(body, ["千千结", "大肥魚", "大肥鱼 🐳"], ["大肥魚"])
    assert cleaned.startswith(fish_bot.COMMENT_OPENING) and "千千结" not in cleaned


def test_the_last_line_is_kept_whole_in_a_long_comment():
    ends = "on 2026-12-29."
    long = fish_bot.comment_body("a" * 9000, "!r:x", "中文", "2026-12-29")
    assert len(long) <= fish_bot.MAX_BODY and long.endswith(ends)
    older = long.removeprefix(fish_bot.COMMENT_OPENING).lstrip()
    assert fish_bot.comment_body(older, "!r:x", "中文", "2026-12-29").endswith(ends)
