"""One matter of one person gets one answer, however many messages it came in."""

import dataclasses

import pytest

import fish_bot
from test_fish_bot import ROOM, act, event, hear, reading_bot

# 29 December 2026, 05:22:20 to 05:23:19, with other names and another number.
COMPLAINT = "鱼能不能开好issue，能不能加好comment，当时某甲明明说的是只对ta，你非得扩大到其他群友"
FIRST = ("某乙老师，评论改好了，#42 里补上了两点：一是那套文言腔和异体字是某甲老师只要给自己用的，本鲸却用到别人身上，繁体的回复也没除外；二是集句那几条繁体里"
         "「凑」「意思」「指正」「题目」还带着生僻异体，自查时也没认出来。https://github.com/mkpoli/fish-bot/issues/42#issuecomment-1 🐳")
SECOND = ("在的某乙老師。#42 還開著，05:22 那條評論裡寫了兩點：那套腔調和異體字本來是某甲老師只給自己用的，本鯨卻用到了別的群友身上；繁體回覆裡「凑」「意思」"
          "「指正」「题目」也還帶著異體，往上翻記錄才看出來。https://github.com/mkpoli/fish-bot/issues/42")
FORWARDS = [f"[轉發的內容] 轉發的聊天記錄 · 群聊的聊天记录\n> 某甲: 大肥鱼，{line}\n（轉發到此為止）" for line in ("对我用异体字混写，然后元史风格回答", "你以后回答我，用元史文风风格回答")]
WRITER, OTHER = "@reader:example", "@other:example"


@pytest.fixture
def bot(tmp_path, monkeypatch):
    bot, matrix, store, clock = reading_bot(tmp_path, monkeypatch)
    bot._random = lambda: 0.0
    bot.said = lambda: [content["body"] for _, content, _ in matrix.sent if content.get("msgtype") == "m.text"]
    bot.reactions = lambda: [content["m.relates_to"]["key"] for _, kind, content in matrix.events if kind == "m.reaction"]
    bot.clock = clock
    return bot


def brought(bot, *lines, sender=WRITER, name="between"):
    """Messages that came in while she was writing."""
    for at, line in enumerate(lines):
        content = {} if isinstance(line, str) else line
        bot.ingest(ROOM, event(line if isinstance(line, str) else line["body"], event_id=f"${name}{at}", sender=sender,
                               ts=fish_bot.now_ms() - 20_000 + at * 1000, **{key: value for key, value in content.items() if key != "body"}), backfilled=False)


def first_answer(bot, say=FIRST, sender=WRITER):
    bot.gemini.act_value = act(say)
    bot.ingest(ROOM, event(COMPLAINT, event_id="$complaint", sender=sender, ts=fish_bot.now_ms() - 30_000), backfilled=False)
    hear(bot, bot.clock, "鱼", "$name", sender=sender, ts=fish_bot.now_ms() - 29_000, after=10.0)
    assert len(bot.gemini.turns) == 1 and any(FIRST[:20] in line for line in bot.said())


def call_again(bot, say, body="鱼", sender=WRITER, name="$again"):
    before = len(bot.said())
    bot.gemini.act_value = say if isinstance(say, fish_bot.Act) else act(say)
    hear(bot, bot.clock, body, name, sender=sender, ts=fish_bot.now_ms() - 5_000, after=10.0)
    bot.clock["now"] += 10
    bot.tick()
    return bot.said()[before:]


def test_the_double_answer_of_29_december_is_sent_once(bot):
    first_answer(bot)
    brought(bot, *FORWARDS)
    assert call_again(bot, SECOND) == [] and bot.reactions() == ["🐳"]


def test_what_the_forwards_add_is_said(bot):
    first_answer(bot)
    brought(bot, *FORWARDS)
    assert call_again(bot, "看到了，某甲老师两次都写明是「我」。") == ["看到了，某甲老师两次都写明是「我」。"]


def test_nothing_new_is_a_reaction_and_no_failure(bot):
    first_answer(bot)
    brought(bot, *FORWARDS)
    assert call_again(bot, act()) == [] and bot.reactions() == ["🐳"]


@pytest.mark.parametrize("between", [[], [{"body": "[sticker]", "msgtype": "m.sticker"}]])
def test_the_name_alone_makes_no_turn(bot, between):
    first_answer(bot)
    brought(bot, *between)
    assert call_again(bot, SECOND) == [] and len(bot.gemini.turns) == 1


def test_another_matter_in_between_gets_its_answer(bot):
    first_answer(bot)
    brought(bot, FORWARDS[0], "还有，《玉篇》的书影上了吗")
    assert call_again(bot, "《玉篇》的书影昨天上了。") == ["《玉篇》的书影昨天上了。"]


def test_two_people_in_turn_each_get_their_answer(bot):
    first_answer(bot)
    brought(bot, FORWARDS[0])
    brought(bot, "《玉篇》的书影上了吗", sender=OTHER, name="other")
    assert call_again(bot, SECOND, sender=OTHER, name="$theirs")[0].startswith("在的某乙老")
    brought(bot, FORWARDS[1], name="later")
    assert call_again(bot, SECOND) == []


@pytest.mark.parametrize("told, asked, now", [
    ("明天的会议改到10:00，在3号会议室，请准时参加。", "鱼，几点开会？", "明天的会议改到14:00，在3号会议室，请准时参加。"),
    ("查到了两条：《玉篇》的书影昨天已经上传到网站上了，《广韵》的还在整理。", "鱼，哪个昨天上了？", "《玉篇》的书影昨天已经上传到网站上了。"),
    ("刚才查过了，这份古籍的书影目前已经上传到网站。", "鱼，到底传上去了吗？", "刚才查过了，这份古籍的书影目前还没上传到网站。")])
def test_a_question_never_goes_without_its_answer(bot, told, asked, now):
    bot.gemini.act_value = act(told)
    hear(bot, bot.clock, "鱼，说说看", "$first", ts=fish_bot.now_ms() - 30_000, after=10.0)
    bot.clock["now"] += 60
    assert call_again(bot, now, body=asked) == [now]


def test_who_asks_to_hear_it_again_hears_it(bot):
    first_answer(bot)
    bot.clock["now"] += 60
    assert call_again(bot, FIRST.replace("评论改好了", "再说一遍"), body="鱼，没看懂，再说一遍") != []


@pytest.mark.parametrize("before, now, same", [
    (FIRST, SECOND, True), (FIRST, FIRST, True), (FIRST, SECOND.replace("题目", "句子"), False),
    ("收到，本鯨改了，R+18C2 的字形已由 ⿰主止 更正為 ⿰真止，頁面在這：https://rare.glyphatlas.org/R+18C2", "收到，本鯨改了，R+18C3 的字形已由 ⿰衤禮 更正為 ⿰衤壹，頁面在這：https://rare.glyphatlas.org/R+18C3", False),
    ("好的", "好的", False), (FIRST, "《玉篇》的书影昨天上了。", False),
])
def test_what_counts_as_the_same(before, now, same):
    assert bool(fish_bot.says_the_same(before, now)) is same


def test_the_same_goes_back_once_and_a_direct_question_is_answered():
    class Lookup:
        told_just_now = FIRST
    lookup, again = Lookup(), dataclasses.replace(act(SECOND))
    assert "only what is new" in fish_bot.reply_correction(again, lookup, request="那两点是什么？")
    assert "only what is new" not in fish_bot.reply_correction(again, lookup, request="那两点是什么？")
