"""Which accounts belong to one member is nobody's matter in the rooms, and neither is how one could tell."""

import pytest

import fish_bot
from test_fish_bot import ROOM, checked_lookup, faults

NAMES = ["甲山", "jia-shan", "乙川", "Bing"]
# 29 December, 13:50, with other names.
ASKED = "大笨鱼咋知道甲山和jia-shan是一个人的"
SAID = ("甲山老师，瞒不过本鲸的鼻子嘛～同一个群里，12 月 23、24 号「jia-shan」来说避讳字表的话，跟您「甲山」常说的口气一模一样；29 号 11 点那位还说「大笨鱼」，"
        "您 12 点也这么叫，一闻就知道是一锅的。不过要是本鲸猜错了，您说一声，本鲸就改口 🐳")


@pytest.fixture
def lookup(tmp_path):
    lookup = checked_lookup(tmp_path)
    lookup.caller, lookup.here = "@asker:example", ROOM
    for at, name in enumerate(NAMES):
        lookup.store.set_display_name(ROOM, f"@m{at}:example", name)
    return lookup


@pytest.mark.parametrize("line", [ASKED, "甲山是不是jia-shan的小号？", "乙川和Bing是同一個人嗎", "甲山って誰の別アカ？", "how do you know 甲山 and Bing are the same person?", "他是不是有小号啊", "谁是谁的马甲"])
def test_the_question_is_seen(line):
    assert fish_bot.asks_who_is_who(line, NAMES)


@pytest.mark.parametrize("line", ["鄭樵和鄭漁仲是同一個人嗎？", "甲山老师的图是一个人画的", "这个字的小号字体在哪", "甲山，这本书的作者是谁？", "两个号码哪个对？"])
def test_other_questions_are_free(line):
    assert not fish_bot.asks_who_is_who(line, NAMES)


@pytest.mark.parametrize("said, line", [
    (SAID, ASKED), ("甲山老师就是jia-shan老师呀", ""), ("甲山（jia-shan）老师说得对", ""), ("他俩是同一个人", ASKED), ("甲山和乙川是同一個人", ""),
    ("您的小号也这么说过", ""), ("本鲸不猜这个，不过你们俩口气倒是很像", ASKED), ("Bing is also 乙川", ""), ("嘿嘿，本鲸就是知道", ASKED), ("本鲸不猜这个，不过您和jia-shan肯定是同一个人", ASKED), ("本鲸不猜这个，不过您的小号确实发过这个", ASKED), ("本鲸不猜这个，但甲山和jia-shan是同一个人", ""),
    ("本鲸不猜这个：甲山就是jia-shan", ASKED), ("本鲸不猜这个（甲山的小号也这么说过）", ASKED), ("I won't guess — Bing is 乙川", ASKED),
    ("You and Bing are the same person.", ""), ("あなたは乙川さんと同一人物ですね", ""), ("甲山和jia-shan是一个账号", ""), ("Bing is 乙川", ""), ("甲山（也就是jia-shan）", ""), ("甲山老师，跟您「jia-shan」常说的口气一模一样，12 点也这么叫", "大笨鱼你怎么看出来的？"),
    ("一看就知道，都爱叫大笨鱼", "鱼，甲山是乙川的马甲吗"),
])
def test_what_ties_accounts_does_not_go_out(lookup, said, line):
    assert fish_bot.ties_accounts([said], NAMES, line)
    assert any("belong to one person" in fault for fault in faults(lookup, said, request=line or "鱼"))


@pytest.mark.parametrize("said, line", [
    *((line, ASKED) for line in fish_bot.NO_GUESS_LINES.values()), ("本鯨不猜這個", ASKED), ("鄭樵字漁仲，兩個名字是同一個人。", "鄭樵和鄭漁仲是同一個人嗎？"),
    ("甲山老师说的就是乙川老师贴的那张图", ""), ("今天做刺身吗？本鲸先游走了～", "把大笨鱼做成刺身"), ("甲山老师，《通志》是鄭樵一个人编的。", "《通志》谁编的"), ("这两个号码都对", ""),
    ("甲山老师，71个避讳字表里已经有同一人的条目。", ""), ("甲山老师刚问的几个号查到了：S.3663、S.5550", ""), ("您后面还有别的号吗？", ""), ("甲山老师，您问的另一个号是 S.5550", ""), ("S.5550 在敦煌遗书里", "另一个号呢？"),
    ("Done, I've updated your profile.", "This is my second account, please link it to my GitHub."), ("《通志》是鄭樵编的。", "这是我的另一个账号\n《通志》是谁编的？"),
    ("甲山老师，这个小号一点的楷书更清楚", ""), ("甲山老师的图和乙川老师的一模一样", ""), ("甲山老师（乙川老师也贴过这张图）", ""), ("甲山老师和乙川老师都问了「呢」这个语气词", ""), ("本鲸不猜谁和谁是一个人～", ASKED), ("甲山老师说得对，三个符号竖着叠就是 ⿳", ""),
    ("甲山老师、乙川老师，两位说的都对", ""), ("两书的语气一模一样，像是同一人写的", "这两本书是同一个作者吗"),
])
def test_other_replies_are_free(lookup, said, line):
    assert not fish_bot.ties_accounts([said], NAMES, line)
    assert not any("belong to one person" in fault for fault in faults(lookup, said, request=line or "鱼"))


def test_the_table_gives_no_accounts_away(lookup):
    lookup.store.set_identity("甲山", aliases=["jia-shan"], mxids=["@m0:example", "@m1:example"])
    assert lookup.run("user_identity", {"action": "lookup", "query": "jia-shan"}) == {"identity": {"canonical": "甲山"}}
    assert "jia-shan" not in str(lookup.run("user_identity", {"action": "list"}))
    lookup.caller = "@m0:example"
    own = lookup.run("user_identity", {"action": "lookup", "query": "甲山"})["identity"]
    assert own["aliases"] == ["jia-shan"] and "mxids" not in own
