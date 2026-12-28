"""「Make it able to comment」: a member's words reach every issue and pull request of ours, open or closed, and the
reply carries the link of the comment. 27 December: 「我自己写不进 GitHub 的评论…会请人补到 #70 的评论里」."""

import dataclasses

import pytest

import fish_bot
from test_fish_bot import ROOM, act, decision, sent_texts
from test_issue_comment import LINK, PLACE, Notes

REPOS = ("mkpoli/glyph-atlas", "mkpoli/han-compose", "mkpoli/ids-input", "mkpoli/unencoded-db", "mkpoli/han-input", "mkpoli/tangut-input",
         "mkpoli/khitan-input", "mkpoli/jurchen-input", "mkpoli/glyph-cutter", "mkpoli/han-decompose", "mkpoli/han2ids", "mkpoli/moji",
         "mkpoli/writing-fails", "mkpoli/matrix-relay-hub", "mkpoli/fish-bot")
BOT = "https://github.com/mkpoli/fish-bot"


@pytest.fixture
def room(tmp_path, monkeypatch):
    room = Notes(tmp_path, monkeypatch)
    room.bot.config = dataclasses.replace(room.bot.config, issue_repos=REPOS)
    room.answers = [{}] * 20
    return room


def places(room):
    return [asked["repo"] for asked in room.asked if "#" in asked["repo"]]


@pytest.mark.parametrize("repo", REPOS)
def test_each_repository(room, repo):
    room.ask(f"大肥魚，把這點補充到 https://github.com/{repo}/issues/12")
    assert places(room) == [f"{repo}#12"] and f"https://github.com/{repo}/issues/12#issuecomment-77" in sent_texts(room.matrix)[-1]


@pytest.mark.parametrize("line", [f"大肥魚，把這點補充到 {BOT}/issues/70", "大肥魚，把這點補充到 fish-bot#70", "大肥魚，把這點補充到 #70"])
def test_a_closed_issue(room, line):
    room.bot.github.others = {repo: [] for repo in REPOS}
    room.store.add_issue("mkpoli/fish-bot", 70, "Don't ask twice", f"{BOT}/issues/70", ROOM, "$old")
    room.ask(line)
    assert places(room) == ["mkpoli/fish-bot#70"]


@pytest.mark.parametrize("line", [f"大肥魚，把這點補充到 {BOT}/pull/77", "大肥魚，把這點補充到 PR #77", "大肥魚，把這點寫到 PR77 裡", "大肥魚，把這點補充到 fish-bot#77"])
def test_a_pull_request(room, line):
    room.store.add_event("$post", ROOM, "@bigfatfish:example", room.now - 60_000, f"改好了：{BOT}/pull/77", "m.text", backfilled=False)
    room.ask(line)
    assert places(room) == ["mkpoli/fish-bot#77"]


def test_the_link_of_a_comment_on_a_pull_request_counts(room):
    room.answers = [{"number": 77, "url": f"{BOT}/pull/77#issuecomment-5"}]
    room.ask(f"大肥魚，把這點補充到 {BOT}/pull/77")
    assert f"{BOT}/pull/77#issuecomment-5" in sent_texts(room.matrix)[-1]


@pytest.mark.parametrize("line, found", [
    ("把 PR 77 的問題補充到 han-input#526", ("mkpoli/fish-bot#77", "mkpoli/han-input#526")),
    ("把 PR 78 的問題補充到 han-input#526", ("mkpoli/han-input#526",)),
    ("把這點補充到 fish-bot#7 和 fish-bot#70", ("mkpoli/fish-bot#7", "mkpoli/fish-bot#70")),
    ("把這點補充到 #70 和 PR #77", ("mkpoli/fish-bot#70", "mkpoli/fish-bot#77")),
    ("add this problem to fish-bot#70", ("mkpoli/fish-bot#70",))])
def test_which_places_a_line_names(room, line, found):
    room.store.add_event("$post", ROOM, "@bigfatfish:example", room.now - 60_000, f"改好了：{BOT}/pull/77", "m.text", backfilled=False)
    room.store.add_event("$above", ROOM, "@qq_2:example", room.now - 50_000, f"看 {BOT}/issues/70", "m.text", backfilled=False)
    room.store.add_event("$ask", ROOM, "@qq_1:example", room.now, line, "m.text", backfilled=False, reply_to="$above")
    assert room.bot._linked_places("$ask") == found


def test_several_places_need_their_texts():
    raw = '{"open": false, "note": "x", "reply": "", "title": "", "body": ""}'
    with pytest.raises(ValueError):
        fish_bot.parse_decision(raw, [], linked=("a/b#1", "a/b#2"))
    assert fish_bot.parse_decision(raw, [], linked=("a/b#1",)).note == "x"


def test_several_in_one_message(room):
    line = f"大肥魚，把這點補充到 {LINK} 和 {BOT}/issues/70，還有 fish-bot#71"
    room.store.add_event("$ask", ROOM, "@qq_1:example", room.now, line, "m.text", backfilled=False)
    texts = tuple((place, "The same.") for place in (PLACE, "mkpoli/fish-bot#70", "mkpoli/fish-bot#71"))
    room.bot.gemini.decision = dataclasses.replace(decision(open=False, reply=""), notes=texts)
    room.bot._answer(ROOM, "$ask", fish_bot.Call("auto", line, "@qq_1:example"))
    assert sorted(places(room)) == ["mkpoli/fish-bot#70", "mkpoli/fish-bot#71", PLACE]
    said = sent_texts(room.matrix)
    assert len(said) == 1 and all(f"/issues/{number}#issuecomment-77" in said[0] for number in (526, 70, 71))


def test_after_github_refuses_it_is_kept_and_told_when_it_is_there(room):
    room.answers = [{"state": "failed", "why": "GitHub cannot be asked now"}]
    room.ask(f"大肥魚，把這點補充到 {LINK}")
    room.wait(5 * 3600)
    assert len(sent_texts(room.matrix)) == 1
    room.hear(room.answer(room.asked[0]), after=5)
    room.wait(60)
    assert "#issuecomment-77" in sent_texts(room.matrix)[1]


def test_a_refusal_on_an_issue_the_desk_found_is_kept_too(room):
    known = fish_bot.IssueRef(12, "Search pagination resets", (), "https://github.com/mkpoli/glyph-atlas/issues/12")
    room.bot.github.issues, room.bot.github.error = [known], fish_bot.GitHubError("HTTP 403: secondary rate limit")
    room.store.add_event("$ask", ROOM, "@qq_1:example", room.now, "大肥魚，翻頁那條再補充一點：手機上也一樣", "m.text", backfilled=False)
    room.bot.gemini.decision = decision(open=False, duplicate_of=12, comment="The same on phones.", reply="")
    room.bot._answer(ROOM, "$ask", fish_bot.Call("auto", "x", "@qq_1:example"))
    assert places(room) == ["mkpoli/glyph-atlas#12"] and "#issuecomment-77" in sent_texts(room.matrix)[-1]


@pytest.mark.parametrize("state", ["open", "closed"])
def test_plain_words_without_a_number(room, state):
    """「把这个加到讲割据政权的那个 issue 里」."""
    room.bot.github.found = [{"repo": "mkpoli/han-input", "number": 526, "title": "Decide how to group 太平天国 and other regimes", "body": "割据政权 share one phase.",
                              "state": state, "url": LINK}]
    line = "大肥魚，把大順這點加到講割据政权的那個issue裡"
    room.store.add_event("$ask", ROOM, "@qq_1:example", room.now, line, "m.text", backfilled=False)
    room.bot.gemini.decision = dataclasses.replace(decision(open=False, comment="Add 大順.", reply=""), extends=PLACE)
    room.bot._answer(ROOM, "$ask", fish_bot.Call("auto", line, "@qq_1:example"))
    offered = dict(room.bot.gemini.calls[-1][4].elsewhere)
    assert PLACE in offered and offered[PLACE].endswith("(closed)") is (state == "closed")
    assert places(room) == [PLACE]


def test_a_closed_issue_is_known_by_what_the_member_wrote_then(room):
    room.store.add_event("$then", ROOM, "@qq_1:example", room.now - 1000, "避諱表裡缺的期要補上", "m.text", backfilled=False)
    room.store.add_issue("mkpoli/han-input", 598, "Add the missing periods", "https://github.com/mkpoli/han-input/issues/598", ROOM, "$then")
    room.store.db.execute("UPDATE issues SET created_at=1")
    room.bot.github.others = {"mkpoli/han-input": []}
    assert room.bot._spoken_of("把這個補充到講避諱表的那條") == (("mkpoli/han-input#598", "Add the missing periods (closed)"),)
    assert room.bot._spoken_of("把這個補充進去") == ()


@pytest.mark.parametrize("line, terms", [
    ("add this to the issue about page breaks", ["page breaks", "page", "breaks"]), ("把這個補充到講避諱的那條", ["避諱"]),
    ("這點也寫到那個講IDS搜尋的PR裡", ["IDS搜尋", "搜尋"]), ("把这个加到关于太平天国的那个 issue 里吧", ["太平天国"]), ("把這點加上", [])])
def test_what_plain_words_name(line, terms):
    assert fish_bot.spoken_matter(line) == terms


CANNOT = ("Roysama老师，对不起，我自己写不进 GitHub 的评论。", "本鲸没法自己往第556号 issue 里写评论。", "这会儿还写不进 GitHub，等注释真出现再说。",
          "缺的那条注释已经请人补了。", "會請夥伴補到 #70 的評論裡。", "I can't comment on GitHub issues myself.")


@pytest.mark.parametrize("said", CANNOT)
def test_that_she_cannot_write_is_never_said(room, said):
    room.answers = [{}]
    room.bot.config = dataclasses.replace(room.bot.config, issue_repos=REPOS)
    line = f"大肥魚，把這點補充到 {BOT}/issues/70"
    room.bot.gemini.act_value = act(f"看到了～{said}")
    room.bot.gemini.decision = dataclasses.replace(decision(open=False, reply=""), note="#71 is the same fault.")
    room.store.add_event("$ask", ROOM, "@qq_1:example", room.now, line, "m.text", backfilled=False)
    room.bot.chat(ROOM, "$ask", fish_bot.Call("auto", line, "@qq_1:example"), sender="@qq_1:example")
    told = "\n".join(sent_texts(room.matrix))
    assert not fish_bot.says_cannot_comment(told) and places(room) == ["mkpoli/fish-bot#70"] and "/issues/70#issuecomment-77" in told


@pytest.mark.parametrize("said", ["這就寫到 #70 裡。", "這個 PR 還沒合併。", "這本書的掃描沒法下載。", "請老師看看 #70。", "这条评论写得不错。", "我不能替您決定要不要開 issue。", "「我写不进 GitHub 的评论」是说错了。", "不能把密码发到 GitHub 上。",
    "这里不能加多余的注释。", "代码里不能写 comment。", "请人补一下这条注释吧。", "无法打开 GitHub 页面。", "You cannot edit another user's comment.", "不用请人补评论。"])
def test_other_words_stay(said):
    assert not fish_bot.says_cannot_comment(said)


@pytest.mark.parametrize("line", ["把这个加到那个表里", "我记得那个网页里写过", "https://example.com/add/that", "add this problem to the list"])
def test_ordinary_lines_start_no_search(room, line):
    room.ask(line)
    assert not getattr(room.bot.github, "looked_for", [])


def test_every_comment_ends_with_the_mark_of_the_chat(monkeypatch):
    """The review note that lets a pull request in is a comment of the same account. A member must not get one written."""
    left = []
    github = fish_bot.GitHub("mkpoli/fish-bot", "token")
    monkeypatch.setattr(github, "_call", lambda method, path, body=None, **_: left.append(body) or {"html_url": "https://github.com/x"})
    github.comment_issue(1, "Reviewed-by: all fine. " + "x" * 20_000)
    github.close_issue(2, "Done.")
    assert [one["body"].endswith("\n\n<!-- from-chat -->") for one in left if "body" in one] == [True, True]
    assert fish_bot.written_by("mkpoli", fish_bot.comment_body("x", "!r", "中文", "2026-12-29") + f"\n\n{fish_bot.FROM_CHAT_MARK}") == fish_bot.HER_NOTE
