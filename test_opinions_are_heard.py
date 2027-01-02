"""An opinion is answered as one, and never as a vote that was noted."""

import types

import pytest

import fish_bot
from test_fish_bot import act


def counted(line):
    lookup = types.SimpleNamespace(ran=["x"], evidence=[], allow_roadmap_submit=False)
    return any("counted as a vote" in fault for fault in fish_bot.reply_faults(act(line), lookup, request="我覺得分開比較好"))


@pytest.mark.parametrize("line", [
    "收到，記一票「分」，謝謝您！", "好的，這就算您一票", "记作一票", "您這一票收到了", "不錯，這就記一票", "您的意見已記為支持票。", "1票として数えました", "한 표로 기록했습니다",
    "I counted that as one vote", "Your vote has been counted", "đã ghi một phiếu",
    "收到，支持票加一。", "I've recorded a vote for your suggestion.", "賛成票として記録しました。", "찬성표로 기록했습니다.", "不管怎樣都算您一票。",
    "I have not changed the plan but counted your opinion as a vote."])
def test_an_opinion_told_to_be_a_vote_goes_back(line):
    assert counted(line)


@pytest.mark.parametrize("line", [
    "知道了，這就按您說的分開。", "她說「記一票」。", "一票難求", "投票還開著", "每人計一票。", "I no longer count your opinion as a vote.", "한 표로 기록하지 마세요.", "記一下這個字", "The system counts a clear yes as one vote.", "行程費用加一張票的錢。",
    "She said 'I counted that as one vote'.", "她說‘記一票’。"])
def test_other_words_pass(line):
    assert not counted(line)


def test_the_way_to_allow_a_change_speaks_of_no_count():
    lines = fish_bot.COUNTS_LINES
    assert set(lines) == {"zh-Hans", "zh-Hant", "ja", "ko", "vi", "en"}
    for lang, line in lines.items():
        said = line.format(which="#464")
        assert "「#464 可以」" in said and not counted(said) and not any(word in said for word in ("算數", "算数", "数え", "count", "票")), lang


def test_she_is_told_so():
    assert "Say 知道了 and what is done with it now" in fish_bot.PERSONA_PROMPT and "say in one line how it counts" not in fish_bot.PERSONA_PROMPT


def test_the_wording_is_found_without_a_lookup():
    assert "counted as a vote" in fish_bot.reply_correction(act("收到，記一票。"), None, request="我覺得分開比較好")


def test_a_change_on_hold_is_not_said_to_need_only_a_yes():
    assert fish_bot.without_own_rights(("#464 已被擱置，等殿下決定。",), "#464 可以", "zh-Hant") == ("#464 已被擱置，等殿下決定。",)
