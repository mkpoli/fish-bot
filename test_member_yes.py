"""27 December, 09:59: a member allowed two pull requests, and the bot spoke of its permissions and opened an issue."""

import re
import time

import pytest

import fish_bot
from test_fish_bot import act, issue_room, decision, sent_texts, talk_to

YES = "鱼大肥， #464和#471可以"
OLD = ("好的老师，本鲸记下了！不过跟老师说明一下，这两个是在 han-input 仓的 PR，本鲸的权限只覆盖 glyph-atlas，没办法直接在那边合并，"
       "会把 464 和 471 的「可以」记进 issue 交给殿下她们处理，合并后再告诉您 🐳")


def faults(reply, request):
    return " ".join(fish_bot.reply_faults(act(reply), None, request=request))


def test_the_old_answer_goes_back_and_never_out(tmp_path):
    assert "your own permissions" in faults(OLD, YES) and "「#464 可以」" in faults(OLD, YES)
    bot, matrix, _, github = issue_room(tmp_path, desk=decision(title="Merge approved PRs"), act_value=act(OLD, issue=True))
    talk_to(bot, YES, "$yes")
    said = "\n".join(sent_texts(matrix))
    assert not github.created and "#464 可以" in said
    assert not re.search(r"权限|殿下|issue|正在合并", said)


@pytest.mark.parametrize("line", [
    "本鲸在那边没有开 issue 的权限，只能先开在 mkpoli/glyph-atlas", "本鯨在 jurchen-input 那邊沒有開 issue 的權限", "大肥魚無權改已收錄條目",
    "本鲸的权限只覆盖 glyph-atlas", "I don't have permission to merge there.", "権限がないのでマージできません", "저는 병합 권한이 없어요",
])
def test_her_own_permissions_are_no_subject(line):
    assert fish_bot.says_own_right(line)
    assert fish_bot.without_own_rights((f"记下了。{line}",), "这页打不开", "zh-Hans") == ("记下了。",)


@pytest.mark.parametrize("line", [
    "这本书需机构权限才能看", "这本书的访问权限不够，需要联系图书馆。", "那個字的權威出處是《說文》", "The site needs a login.", "本鲸查到了，这一页没有这个字", "《明史》「無權臣」一句",
])
def test_other_talk_of_rights_stays(line):
    assert not fish_bot.says_own_right(line) and fish_bot.without_own_rights((line,), "看看", "zh-Hans") == (line,)


@pytest.mark.parametrize(("line", "pulls"), [
    (YES, ["#464", "#471"]), ("#464 可以，不过先改一下颜色", ["#464"]), ("https://github.com/mkpoli/han-input/pull/464 可以", ["#464"]),
    ("#464可以合并了吗？", ["#464"]), ("#464 不可以", []), ("#464 可以说说是什么吗", []), ("这个字可以吗", []), ("> #464 可以\n什么意思", []),
])
def test_which_pull_requests_a_line_allows(line, pulls):
    assert fish_bot.allowed_pulls(line) == pulls


def test_a_yes_with_a_wish_still_reaches_the_desk():
    assert fish_bot.only_allows(YES) and fish_bot.only_allows("#464可以合并")
    assert not fish_bot.only_allows("#464 可以，不过这页打不开") and not fish_bot.only_allows("这页打不开")


def test_she_claims_no_merge_but_says_what_stays_with_the_owner():
    said = fish_bot.without_own_rights(("收到～ 正在合并 #464。",), YES, "zh-Hans")
    assert "正在合并" not in "".join(said) and "#464 可以" in said[-1]
    held = "#464 要删除数据，等殿下决定。"
    assert fish_bot.without_own_rights((held,), YES, "zh-Hans") == (held,) and "allows a pull request" not in faults(held, YES)
    assert fish_bot.without_own_rights(("记下了，交给殿下处理。",), "这页打不开", "zh-Hans") == ("记下了，交给殿下处理。",)


def test_a_question_about_her_permissions_is_answered(tmp_path):
    line = "本鲸没有删除聊天的权限。"
    assert "own permissions" not in faults(line, "你有什么权限？")
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(), act_value=act(line))
    talk_to(bot, "大肥魚，你有什么权限？", "$q")
    assert line in "\n".join(sent_texts(matrix))


def test_no_note_on_her_permissions_is_kept(tmp_path):
    _, _, store, _ = issue_room(tmp_path, desk=decision(), act_value=act("好"))
    with pytest.raises(ValueError):
        store.save_lesson("issue-only-glyph-atlas", "大肥魚只有 glyph-atlas 的權限，其他倉庫開不了", kind="rule")


@pytest.mark.parametrize("text", ["本鲸" * 2000, "我没有" * 1500, "权限" * 2000, "I no " * 1200, "#1 可以" * 1000])
def test_long_text_is_read_at_once(text):
    start = time.perf_counter()
    fish_bot.says_own_right(text)
    fish_bot.only_allows(text)
    fish_bot.without_own_rights((text,), text, "zh-Hans")
    assert time.perf_counter() - start < 1


def test_a_reason_excuses_a_wait_and_no_claim_to_merge():
    said = fish_bot.without_own_rights(("正在合并 #464，没有任何费用。",), YES, "zh-Hans")
    assert "正在合并" not in "".join(said)
    line = "Merging combines the changes from two branches."
    assert fish_bot.without_own_rights((line,), "#464 可以；解释一下 merging 是什么意思", "en") == (line,)
    assert "own permissions" in faults("本鲸没有合并的权限。", "#464 可以，权限够吗？")
