"""The morning of 28 December: she told the room that 殿下 had written comments on an issue which she and a program had
written with the shared account, and went by one that was wrong."""

import pytest

import fish_bot
from test_fish_bot import checked_lookup, faults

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
    ("可以在 #682 留言給殿下", False), ("本鯨在 #682 留了一條", False)])
def test_words_on_an_issue_are_not_given_to_the_owner(tmp_path, line, wrong):
    found = faults(checked_lookup(tmp_path, ran=("github_item",)), line)
    assert any("same account" in fault for fault in found) is wrong
    assert not any("same account" in fault for fault in faults(checked_lookup(tmp_path, ran=("site_state",)), line))
