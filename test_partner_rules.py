"""渚 asked what ✴️ at the end of a post means, and she said that she had not asked the partners."""

import re
from pathlib import Path

import pytest

import fish_bot
from test_fish_bot import act

REFERENCE = Path.home() / ".agents/references/fish-say.md"
# What each rule rests on, in the words of the reference. A change there means that the rule is read again.
RESTS_ON = (
    ("Sending as 大肥魚",),
    ("appends a single model-specific emoji at the end",),
    ("Answer with the printed `--reply-to` command", "means 大肥魚 leaves this one to you and the member was told it was passed on"),
    ("One clear yes from a member who has been in the rooms for", "with no open objection", "Bots and agents never count, and an unclear answer is not a yes", "The user's own answer decides at once",
     "Silence is never a yes", "QQ members can only answer by reply"),
    ("Deleting data, sign-in, permissions, secrets, billing, licences and rights, making a repository public, the bots and fish-say itself, and PRs on hold.",),
    ("none between 00:00 and 08:00 JST", "Between 23:50 and 08:00 JST she hands nothing over"),
    ("A room with one language", "include all four languages in the order **ZH > KR > JA > EN**"),
    ("try to answer it yourself with every source at hand", "have at least two other models work on it independently", "few items, each with the picture, what was found and the best answer so far"),
)


@pytest.mark.skipif(not REFERENCE.exists(), reason="the reference is on the computer of the partners")
def test_the_rules_say_what_the_reference_says():
    text = " ".join(REFERENCE.read_text().split())
    assert len(RESTS_ON) == len(fish_bot.PARTNER_RULES)
    missing = [part for parts in RESTS_ON for part in parts if part.casefold() not in text.casefold()]
    assert not missing, "read the reference again and correct PARTNER_RULES"
    icons = re.search(r"\\*\\*Agent icons:\\*\\*.*?\\((DeepSeek [^)]*)\\)", text)[1]
    marks = {name.split("/")[0]: mark for name, mark in re.findall(r"(\\w[\\w/]*) `([^`]+)`", icons)}
    assert marks == fish_bot.PARTNER_MARKS


def test_the_rules_are_in_every_prompt_and_hold_nothing_internal():
    for rule in fish_bot.PARTNER_RULES:
        assert rule in fish_bot.PERSONA_PROMPT
        assert not re.search(r"[~`]|/(?:home|etc|usr)|--|\\bw\\d+\\w*:|token|\\.toml|\\.md|\\$ ?\\d", rule), rule


@pytest.mark.parametrize("request_, say, fault", [
    ("大肥鱼，✴️ 是什么意思", "那是负责的伙伴在自己所发的帖子里使用的记号，我没问过他们，不敢乱说。", True), ("What does the sign at the end mean?", "I never asked them, sorry.", True),
    ("大肥鱼，✴️ 是什么意思", "这个记号说的是哪个模型写的：✴️ 是 Claude，🐳 是本鲸自己。", False), ("这个字怎么读", "没有书证，本鲸不敢乱说。", False)])
def test_she_answers_about_her_own_posts(request_, say, fault):
    assert any("how the partners post" in line for line in fish_bot.reply_faults(act(say), None, request=request_)) is fault
