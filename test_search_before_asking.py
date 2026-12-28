"""Before she says that a matter has no issue, all our repositories are searched. 27 December: she asked four times what
to note although han-input#526 and #553 were open."""

import pytest

import fish_bot
from test_fish_bot import act, decision, issue_room, sent_texts, talk_to

LINE = "大肥魚，「WS2024-02217」那條「⿱召灬」的拆分還是錯的，衝突了"
ASKED = tuple(line for lines in (fish_bot.ISSUE_QUESTIONS["detail"], fish_bot.ISSUE_QUESTIONS["confirm"]) for line in lines.values())


def issue(repo="mkpoli/han-input", number=553, state="open", title="Taboo entry: fix ⿱召灬 and the WS2024-02217 collision", body=""):
    return {"repo": repo, "number": number, "title": title, "body": body, "state": state, "url": f"https://github.com/{repo}/issues/{number}"}


def ask(tmp_path, found, *, line=LINE, say="這件事還沒開成 issue。", desk=""):
    bot, matrix, store, github = issue_room(tmp_path, desk=decision(open=False, reply=desk), act_value=act(say, issue=True))
    github.found = found
    talk_to(bot, line, "$l")
    return "\n".join(sent_texts(matrix)), github, bot


@pytest.mark.parametrize("repo", ["mkpoli/han-input", "mkpoli/ids-input", "mkpoli/fish-bot"])
@pytest.mark.parametrize("state", ["open", "closed"])
def test_the_issue_is_named_wherever_it_is(tmp_path, repo, state):
    said, github, _ = ask(tmp_path, [issue(repo, state=state)])
    assert said == fish_bot.FOUND_LINES["zh-Hant"][state].format(link=f"#553: https://github.com/{repo}/issues/553")
    assert not github.created


def test_one_that_a_member_opened_in_other_words_is_found_by_its_code(tmp_path):
    said, _, _ = ask(tmp_path, [issue(title="Wrong decomposition", body="Entry WS2024-02217 shows ⿱召灬.")])
    assert "/issues/553" in said


def test_the_question_of_the_desk_is_not_asked_either(tmp_path):
    said, _, _ = ask(tmp_path, [issue()], say="", desk=fish_bot.ISSUE_QUESTIONS["detail"]["zh-Hant"])
    assert "/issues/553" in said and not any(question in said for question in ASKED)


def test_another_code_is_another_matter(tmp_path):
    said, _, _ = ask(tmp_path, [issue(title="Taboo entry collision", body="WS2024-09999 拆分")])
    assert "/issues/553" not in said


def test_her_own_words_never_say_it_when_an_issue_is_there(tmp_path):
    said, _, _ = ask(tmp_path, [issue()], say="這條我看過了。這件事還沒開成 issue。")
    assert "這條我看過了。" in said and "還沒開成" not in said and "/issues/553" in said


def test_a_quotation_of_the_old_sentence_stays():
    apology = "這件事早就開成 #526 了，我還問「這件事還沒開成 issue」。"
    assert not fish_bot.says_unrecorded(apology) and fish_bot.without_unrecorded(apology) == apology
    assert fish_bot.without_unrecorded("看過了。這件事還沒開成 issue。") == "看過了。"


def test_what_was_said_before_leads_to_the_issue_it_made(tmp_path):
    bot, matrix, store, github = issue_room(tmp_path, desk=decision(open=False, reply=""), act_value=None)
    store.add_event("$first", "!r", "@a:example", 1, "諱字表裡太平天國和大順應該合成一期", "m.text", backfilled=False)
    store.add_event("$again", "!r", "@a:example", 2, "太平天國和大順應該合成一期，諱字表裡", "m.text", backfilled=False)
    store.add_issue("mkpoli/glyph-atlas", 77, "Merge the rebel regimes", "https://github.com/mkpoli/glyph-atlas/issues/77", "!r", "$first")
    assert "/issues/77" in bot._found_issue("!r", "$again")
    assert bot._found_issue("!r", "$first") == ""


def test_when_github_does_not_answer_she_asks_as_before(tmp_path):
    bot, _, store, github = issue_room(tmp_path, desk=decision(open=False, reply=""), act_value=None)

    def refuse(*_, **__):
        raise fish_bot.GitHubError("HTTP 403: secondary rate limit")

    github.issues_about = refuse
    store.add_event("$l", "!r", "@a:example", 1, LINE, "m.text", backfilled=False)
    assert bot._found_issue("!r", "$l") == ""


def test_one_search_covers_every_repository(monkeypatch):
    asked = []
    github = fish_bot.GitHub("mkpoli/glyph-atlas", "token")
    monkeypatch.setattr(github, "_get", lambda path, **_: asked.append(path) or {"items": []})
    assert github.issues_about(["WS2024-02217", "太平天国"], ["mkpoli/han-input", "mkpoli/fish-bot"]) == []
    (path,), words = asked, fish_bot.urllib.parse.unquote_plus(asked[0])
    assert "repo:mkpoli/han-input" in words and "repo:mkpoli/fish-bot" in words and " OR " in words and "is:open" not in words
