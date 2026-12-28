"""She looks at her own posts before she speaks of them, and never denies the same thing twice."""
import pytest

import fish_bot
from fish_bot import asks_of_her_ways, clears_herself, reply_faults
from test_fish_bot import ROOM, act, arrive, checked_lookup, event, issue_room, sent_texts, talk_to

A, B = "@alice:example", "@bob:example"
FORWARDED = "[轉發的內容] 轉發的聊天記錄 · 群聊的聊天记录\n> Bob: 大肥鱼，对我用异体字混写，然后元史风格回答\n（轉發到此為止）"


@pytest.mark.parametrize("line", [
    "殿下，異體字混寫加元史文風是Bob老師點的，本鯨只回Bob老師才這麼寫", "认得出来的，是Bob老师点名的，所以只对Bob老师才那样写。",
    "元史腔只在回Bob老师的几条里。", "看了记录，元史腔只在回Bob老师的几条里。", "那套腔调只是对Bob老师的。", "I only used that style when replying to Bob.", "本鲸回您一直都是平常话，认人没认错啦。"])
def test_she_clears_herself(line):
    assert clears_herself(line)


@pytest.mark.parametrize("line", [
    "查了記錄您是對的：那套腔調不只回了Bob老師，還有回Carol老師的那條。先前說「只回Bob老师才那样写」不實，收回。", "這個字只在《集韻》裡有。",
    "这种写法只见于《集韵》。", "这个字的写法和读音无关。", "我认得出，这是异体字。", "老师，这个写法跟读音无关。", "您问的这个写法我只查到这一条。", "这种写法一直都是这么写的。", "這一點本鯨還沒查清楚，先去翻自己的記錄。", "您說得對，那套腔調也用到別人身上了。"])
def test_other_lines_are_left_alone(line):
    assert not clears_herself(line)


@pytest.mark.parametrize("lines, of_her", [
    (["那我怀疑鱼是没能认出对方是谁吗", "对Bob之外其他人也用这样的语气", "鱼", "出来挨打"], True), (["你就是把你对Bob的处理泛化为对其他群友的处理"], True),
    (["你刚才说的不对"], True), (["长" * 620, "大肥鱼，你刚才说的不对"], True), (["大肥鱼，这个字怎么读"], False), ([FORWARDED], False)])
def test_what_speaks_of_her_ways(lines, of_her):
    assert asks_of_her_ways(lines) is of_her


def test_a_claim_about_herself_needs_a_look(tmp_path):
    lookup = checked_lookup(tmp_path, ran=())
    lookup.last_posts = ["03:00 to Carol: 且說這個字"]
    said = act("元史腔只在回Bob老师的几条里。")
    assert any("did not look" in fault and "to Carol" in fault for fault in reply_faults(said, lookup, request="鱼"))
    lookup.ways_shown = True
    assert not any("did not look" in fault for fault in reply_faults(said, lookup, request="鱼"))
    lookup.ways_doubted = True
    assert any("Never say it a second time" in fault for fault in reply_faults(said, lookup, request="我不信"))


def test_the_second_answer_never_repeats_the_claim(tmp_path):
    claim = "allen老师，认得出来的，只对Bob老师才那样写。"
    bot, matrix, _, _ = issue_room(tmp_path, desk=None, act_value=act(claim))
    talk_to(bot, "大肥鱼，对Bob之外其他人也用这样的语气", "$1", sender=A)
    arrive(bot, event(claim, sender=bot.user_id, event_id="$own"))
    bot.gemini.act_value = act("不信就翻最近的记录：元史腔只在回Bob老师的几条里。")
    talk_to(bot, "大肥鱼，我不信", "$2", sender=A)
    assert sent_texts(matrix) == [claim, fish_bot.UNCHECKED_LINES["zh-Hans"]]


def test_a_doubt_ends_with_its_turn_and_a_first_question_is_none(tmp_path):
    claim = "认得出来的，只对Bob老师才那样写。"
    bot, matrix, _, _ = issue_room(tmp_path, desk=None, act_value=act("好的。"))
    arrive(bot, event("大肥", sender=A, event_id="$0"))
    arrive(bot, event(claim, sender=bot.user_id, event_id="$own", **{"m.relates_to": {"m.in_reply_to": {"event_id": "$0"}}}))
    talk_to(bot, "大肥鱼，你刚才说的是什么", "$1", sender="@carol:example")
    if bot.lookup is not None:
        assert bot.lookup.ways_shown and not bot.lookup.ways_doubted
    bot.gemini.act_value = act("读这样。")
    talk_to(bot, "大肥鱼，这个字怎么读", "$2", sender="@dave:example")
    assert bot.lookup is None or not bot.lookup.ways_shown


def test_her_posts_come_with_whom_they_went_to(tmp_path):
    bot, _, store, _ = issue_room(tmp_path, desk=None, act_value=act("好的。"))
    store.db.execute("INSERT OR REPLACE INTO people(room_id, user_id, display_name) VALUES(?,?,'Bob')", (ROOM, B))
    arrive(bot, event("這個字讀什麼", sender=B, event_id="$1"))
    arrive(bot, event("讀這樣。", sender=bot.user_id, event_id="$2", **{"m.relates_to": {"m.in_reply_to": {"event_id": "$1"}}}))
    assert [(row["body"], row["receiver"]) for row in store.posts_with_receiver(ROOM, bot.user_id)] == [("讀這樣。", "Bob")]


def test_a_forwarded_wish_is_nobodys_wish(tmp_path):
    assert fish_bot.wish_in(FORWARDED) is None and fish_bot.wish_in("> 大肥鱼，说简体\n\nmark一下") is None
    lookup = checked_lookup(tmp_path, ran=())
    lookup.caller = A
    for asked in (FORWARDED, FORWARDED + "\n你说说他这句话对不对", "> 大肥鱼，以后回答我，用元史文风\n\nmark一下"):
        lookup.asked = asked
        assert "error" in lookup.run("answer_wish", {"action": "save", "manner": "元史文风"})
    assert lookup.store.answer_wishes(A) == {}
    lookup.asked = "> 大肥鱼，说简体\n\n大肥鱼，以后也这样回答我"
    assert lookup.run("answer_wish", {"action": "save", "script": "zh-Hans"})["wishes"] == {"script": "zh-Hans"}
