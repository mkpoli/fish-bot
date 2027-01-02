"""渚 asked what ✴️ at the end of a post means, and she said that she had not asked the partners."""

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

import fish_bot
from test_fish_bot import act

REFERENCE = Path.home() / ".agents/references/fish-say.md"
TABLE = Path.home() / "projects/Utility/fish-say/fish_models.py"
VOTES = Path.home() / ".config/fish-say/votes.toml"
# What each rule rests on, in the words of the reference. A change there means that the rule is read again.
RESTS_ON = (
    ("Sending as 大肥魚",),
    ("appends a single model-specific emoji at the end",),
    ("Answer with the printed `--reply-to` command", "means 大肥魚 leaves this one to you and the member was told it was passed on"),
    ("One clear yes from a member who has been in the rooms for", "as long as no objection is open", "Bots and agents never count, and an unclear answer is not a yes", "The user's own answer decides at once",
     "No answer at all is never a yes", "decides after 4 active hours without an objection", "each later answer starts that time anew", "QQ members can only answer by reply"),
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


@pytest.mark.skipif(not TABLE.exists(), reason="fish-say is on the computer of the partners")
def test_the_signs_are_those_of_fish_say():
    signs = json.loads(subprocess.run([sys.executable, TABLE.with_name("fish_say.py"), "models", "--json"], capture_output=True, check=True, text=True).stdout)
    assert {one["name"]: one["sign"] for one in signs} == fish_bot.PARTNER_MARKS


@pytest.mark.skipif(not VOTES.exists(), reason="the settings of the votes are on the computer of the partners")
def test_the_votes_are_set_as_the_rules_say():
    votes = tomllib.loads(VOTES.read_text())
    assert (votes["yes_needed"], votes["objection_minutes"], votes["quiet_from"], votes["quiet_until"]) == (1, 0, 0, 8)
    assert any(f"been in the rooms for {votes['active_days']} days is enough" in rule for rule in fish_bot.PARTNER_RULES)
    assert any(f"decides after {votes['consent_hours']} active hours without an objection" in rule for rule in fish_bot.PARTNER_RULES)


def test_the_rules_are_in_every_prompt_and_hold_nothing_internal():
    for rule in fish_bot.PARTNER_RULES:
        assert rule in fish_bot.PERSONA_PROMPT
        assert not re.search(r"[~`]|/(?:home|etc|usr)|--|\bw\d+\w*:|token|\.toml|\.md|\$ ?\d", rule), rule


def test_persona_explains_dynamic_agent_team_without_internal_leaks():
    prompt = fish_bot.PERSONA_PROMPT
    assert "coordinator" in prompt and "no fixed headcount" in prompt
    assert "OpenGabin" in prompt and "Glyph Atlas" in prompt and "fish-bot" in prompt
    assert "equating the number of tracked job/task rows" in prompt
    agent_line = next(line for line in prompt.splitlines() if "no fixed headcount" in line)
    assert "never mention local paths, usernames, hostnames, pane IDs, or billing/quota internals" in agent_line
    assert not re.search(r"[~`]|/(?:home|etc|usr)|\bherdr\b|\bw\d+\w*:|token|\.toml|\.md|\$ ?\d", agent_line, re.IGNORECASE)


@pytest.mark.parametrize("request_, say, fault", [
    ("大肥鱼，✴️ 是什么意思", "那是负责的伙伴在自己所发的帖子里使用的记号，我没问过他们，不敢乱说。", True), ("What does the sign at the end mean?", "I never asked them, sorry.", True),
    ("大肥鱼，✴️ 是什么意思", "这个记号说的是哪个模型写的：✴️ 是 Claude，🐳 是本鲸自己。", False), ("这个字怎么读", "没有书证，本鲸不敢乱说。", False),
    ("✴️ 是谁？", "不是我发的，我也不清楚。", True), ("这个字 ⿰日月 后面那个记号什么意思？", "古书里没见过这个字形，不敢乱说。", False), ("这个标点符号怎么读？", "没有书证，不敢乱说。", False),
    ("このマークの意味は？", "分からないですね。", False), ("Can you check the sign on this stele?", "I haven't asked them yet, maybe the curator knows.", False), ("帮我查一下这个字～✨", "本鲸不知道出处。", False), ("What is the design at the end of the chapter?", "I don't know.", False), ("Is the post signed?", "I don't know.", False), ("这个标点符号放在结尾是什么意思？", "本鲸不确定。", False)])
def test_she_answers_about_her_own_posts(request_, say, fault):
    assert any("how the partners post" in line for line in fish_bot.reply_faults(act(say), None, request=request_)) is fault
