"""Nobody switches a room to one Chinese script: the exchange of 26 December 2026 and what follows from it."""

import json

import pytest

import fish_bot
from test_fish_bot import ROOM, act, checked_lookup, event, make_bot, save, sent_texts

COMPLAINT = "鱼好像在简繁混用"
PROMISE = ("Roysama 老师，是本鲸的错：刚才那条里把「伙伴」写成了「夥伴」，书名也一会儿繁一会儿简，混着用了。"
           "以后在这个房间里本鲸只用简体，书名也照简体写。")
SECOND = "应该是「伙伴」。这是本鲸自己的疏忽，不是喜欢哪个写法；在这个房间只用简体，书名也一样。"
THIRD = "是本鲸的错，说好的全简体却又混进了繁体。这个房间里本鲸从这条起整段只用简体，书名也一样。"
FACT = "Roysama 注意到大肥魚在中文房间简繁混用（如写「夥伴」），责怪并要求大肥魚整段只用简体、书名也用简体；大肥魚答应从 2026-12-26 起在本房间只用简体。"
EPISODE = "Roysama 提供两张书影，大肥魚开 glyph-atlas #3500 并追加评论，并因简繁混用被 Roysama 批评后承诺本房间只用简体。"


def ask(bot, body, number, sender):
    trigger = event(f"大肥魚，{body}", event_id=f"${number}", sender=sender)
    bot.ingest(ROOM, trigger, backfilled=False)
    bot.answer(ROOM, trigger)


@pytest.mark.parametrize("promise", [PROMISE, SECOND, THIRD])
def test_the_promise_is_not_sent_and_the_next_writer_gets_their_own_script(tmp_path, promise):
    bot, matrix, _ = make_bot(tmp_path, act=act(promise))
    ask(bot, COMPLAINT, "a", "@roysama:example")
    said = sent_texts(matrix)[-1]
    assert "只用简体" not in said and "是本鲸" in said
    bot.gemini.act_value = act("这条还没写。")
    ask(bot, "這條避諱寫了嗎", "b", "@other:example")
    assert sent_texts(matrix)[-1] == "這條還沒寫。"
    ask(bot, "这条避讳写了吗", "c", "@roysama:example")
    assert sent_texts(matrix)[-1] == "这条还没写。"


@pytest.mark.parametrize(("body", "sent"), [
    ("以后这个房间只用简体", "这里简体、繁体都可以，您用哪种写，本鲸就用哪种回。"),
    ("以後這個房間只用繁體", "這裡簡體、繁體都可以，您用哪種寫，本鯨就用哪種回。"),
])
def test_a_wish_for_one_script_gets_the_rule(tmp_path, body, sent):
    bot, matrix, _ = make_bot(tmp_path, act=act("以后这个房间里本鲸只用简体。"))
    ask(bot, body, "a", "@roysama:example")
    assert sent_texts(matrix) == [sent]


def test_a_post_to_the_whole_room_keeps_its_script(tmp_path):
    bot, matrix, _ = make_bot(tmp_path)
    bot._post(ROOM, "新的字形表上線了，歡迎來看。", "k")
    assert sent_texts(matrix) == ["新的字形表上線了，歡迎來看。"]


def test_the_promise_is_not_remembered():
    raw = json.dumps({"summary": EPISODE, "facts": [
        {"op": "add", "about": "self", "text": FACT}, {"op": "update", "id": 3, "text": FACT}, {"op": "add", "about": "self", "text": "大肥魚開了 #3500。"}]})
    memory = fish_bot.parse_memory(raw, {}, [3])
    assert [edit.text for edit in memory.edits] == ["大肥魚開了 #3500。"]
    assert memory.summary == "Roysama 提供两张书影，大肥魚开 glyph-atlas #3500 并追加评论。"


@pytest.mark.parametrize("text", [
    "千千结指出Roadmap目前只能用繁体搜索，简体搜不到繁体条目；大肥魚已记录为glyph-atlas issue #2588。",
    "这里不会只用简体，本鲸看您用哪种。", "避諱表的書名一律用繁體。", "本鲸刚才全用繁体写了，抱歉。", "渚 只用简体写。", fish_bot.ANY_SCRIPT_LINE,
])
def test_what_sets_no_script_stays(text):
    assert not fish_bot.sets_one_script(text) and fish_bot.without_script_rule(text) == text


@pytest.mark.parametrize("content", ["在中文房间只用简体。", "回复时一律用繁体。", "Always answer in Simplified Chinese in this room."])
def test_nobody_teaches_one_script(tmp_path, content):
    lookup = checked_lookup(tmp_path)
    with pytest.raises(ValueError, match="nobody sets one Chinese script"):
        lookup._learn_memory({"action": "save", "topic": "script", "content": content, "kind": "rule"})


def test_an_older_summary_is_read_without_the_promise(tmp_path):
    lookup = checked_lookup(tmp_path)
    save(lookup.store, ROOM, ts=1_000, summary=EPISODE)
    lookup.allowed_rooms = {ROOM}
    told = json.dumps(lookup.recall("glyph-atlas"), ensure_ascii=False)
    assert "只用简体" not in told
    assert fish_bot.without_script_rule(EPISODE).endswith("追加评论。")
