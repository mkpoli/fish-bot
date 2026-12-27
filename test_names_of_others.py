"""She calls people by the name they use themselves and takes no nickname for somebody else."""

import pytest

import fish_bot
from test_fish_bot import ROOM, checked_lookup, faults

# 27 December, 14:06, with other names.
ASKED = "> 好的甲老师，本鲸不称TA老师了，就叫山中客。\n\n以后遇到 山中客，改称 小跟班 就行"


@pytest.mark.parametrize("line", [
    ASKED, "以後看到「山中客」就叫「小跟班」", "叫他小跟班", "提到山中客都喊小跟班", "把山中客改叫小跟班", "from now on call him Shorty",
])
def test_a_name_for_somebody_else_is_seen(line):
    assert fish_bot.names_somebody_else(line)


@pytest.mark.parametrize("line", [
    "以后叫我小隹", "不要叫我雀師，叫我小隹", "以后看到新书就叫我", "这个字叫什么", "把这个字叫做什么好？", "记住：叫她殿下", "鱼，你叫什么", "把王老師叫來", "《字海》把字贯提要简称为字贯",
    "> 以后遇到 山中客，改称 小跟班 就行\n\n不要这样", "记住：国图指中国国家图书馆", "R+0A19 的來源改成難僻字字典",
])
def test_other_lines_name_nobody_else(line):
    assert not fish_bot.names_somebody_else(line)


@pytest.fixture
def lookup(tmp_path):
    lookup = checked_lookup(tmp_path)
    lookup.caller, lookup.here = "@asker:example", ROOM
    return lookup


def test_the_nickname_of_27_december_is_not_kept(lookup):
    lookup.asked = ASKED
    lesson = {"action": "save", "topic": "shanzhongke", "content": "以后遇到「山中客」就称「小跟班」", "kind": "preference"}
    assert "not saved" in lookup.run("learn_memory", lesson)["error"]
    assert "not saved" in lookup.run("user_identity", {"action": "set", "canonical": "小跟班", "aliases": ["山中客"]})["error"]
    assert lookup.store.list_lessons() == [] and not lookup.store.find_identity("小跟班")
    assert not lookup.local_writes_succeeded
    assert any("use themselves" in fault for fault in faults(lookup, "好的乙老师，本鲸记下了，以后就叫小跟班～", request=ASKED))
    assert not faults(lookup, "乙老师，本鲸只用各人自己用的名字哦～", request=ASKED)


def test_a_name_for_a_thing_is_kept(lookup):
    lookup.asked = "以后看到國圖本就叫甲本"
    lesson = {"action": "save", "topic": "甲本", "content": "國圖本叫甲本", "thing": True}
    assert lookup.run("learn_memory", lesson)["ok"]
    assert not any("use themselves" in fault for fault in faults(lookup, "记下了，以后就叫甲本。", request=lookup.asked))


def test_a_name_for_oneself_is_kept(lookup):
    lookup.asked = "以后叫我小隹"
    assert "error" not in lookup.run("user_identity", {"action": "set", "canonical": "小隹"})


def test_the_rule_is_in_what_she_reads_and_writes():
    for prompt in (fish_bot.PERSONA_PROMPT, fish_bot.MEMORY_PROMPT, fish_bot.SYSTEM_PROMPT):
        assert "name they use themselves" in prompt and "banned" in prompt
