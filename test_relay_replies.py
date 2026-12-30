"""Replies to posts agents make on the bot's account: passed on when an agent takes them, answered otherwise."""

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, event, make_bot, reading_bot


def sync(bot, clock, *events, after=0.0):
    """One pass of the main loop: a sync that brings these events, then the work that is due."""
    clock["now"] += after
    bot.matrix.sync = lambda since, timeout_ms=0: {
        "next_batch": "s", "rooms": {"join": {ROOM: {"timeline": {"events": list(events)}}}}}
    bot.cycle("s")
    bot.tick()


def post(event_id="$post", **marks):
    return event("The new page is up", sender=USER, event_id=event_id, **(marks or {fish_bot.RELAY_KEY: True}))


def reply(body="這個字的筆畫好像不對", event_id="$reply", to="$post", **content):
    return event(body, event_id=event_id, **{"m.relates_to": {"m.in_reply_to": {"event_id": to}}, **content})


def receipt(event_id="$reply", sender=USER, **content):
    return {"type": "m.reaction", "sender": sender, "event_id": f"$r{event_id[1:]}", "content": {
        "m.relates_to": {"rel_type": "m.annotation", "event_id": event_id, "key": "📨"},
        fish_bot.RECEIPT_KEY: True, **content}}


@pytest.fixture
def heard(tmp_path, monkeypatch):
    bot, matrix, store, clock = reading_bot(tmp_path, monkeypatch)
    bot.active_rooms = {ROOM}
    sync(bot, clock, post())
    return bot, matrix, store, clock


def called(bot):
    return [turn[0] for turn in bot.gemini.turns]


def test_a_reply_an_agent_takes_gets_one_line_and_no_answer(heard):
    bot, matrix, store, clock = heard
    sync(bot, clock, reply("請幫忙修正這個字的筆畫"))
    assert called(bot) == [] and bot._sync_wait_ms() == 15_000
    sync(bot, clock, receipt(), after=1)
    sync(bot, clock, after=60)
    assert called(bot) == [] and store.outcome("$reply")[0] == "relayed"
    (_, content, _), = matrix.sent
    assert content["body"] == fish_bot.RELAY_LINES["zh-Hant"] and content[fish_bot.RELAY_KEY] is True
    assert content["m.relates_to"]["m.in_reply_to"]["event_id"] == "$reply"
    sync(bot, clock, reply("還有這裡也請幫我改一下", "$second"), receipt("$second"))
    assert len(matrix.sent) == 1, "said once"
    sync(bot, clock, reply("明天請幫我再改這頁", "$later"), receipt("$later"), after=3700)
    assert len(matrix.sent) == 2 and called(bot) == []


@pytest.mark.parametrize("body", [
    "草 訛的",
    "> 自动识别→一览→人工审核→批量入珍\n\n感覺自動入還是不理想 萬一入錯了就挺折騰了 還是根據 @クリス 所說一覽然後再人工批量吧",
    "騙子 我怎麽沒刷新出來",
    "這個字的筆畫好像不對",
    "謝謝！",
    "好耶",
    "大肥魚辛苦了",
    "請 @小明 幫忙改一下",
    "請@小明幫忙改一下",
    "刚更新了",
    "我刚查了一下",
    "不用修改了",
    "「請幫我修正」這句很好笑",
    "Thanks for the update!",
    "The file is open",
    "it was already fixed",
    "鱼，我先看看",
])
def test_casual_or_unrelated_replies_stay_silent_when_relayed(heard, body):
    bot, matrix, store, clock = heard
    sync(bot, clock, reply(body))
    sync(bot, clock, receipt(), after=1)
    sync(bot, clock, after=60)
    assert called(bot) == [] and store.outcome("$reply")[0] == "relayed"
    assert matrix.sent == []


def test_silent_custom_receipt_event_works_without_reaction(heard):
    bot, matrix, store, clock = heard
    sync(bot, clock, reply("請幫忙修正這個字的筆畫"))
    silent_receipt = {
        "type": fish_bot.RECEIPT_KEY,
        "sender": USER,
        "event_id": "$silent1",
        "content": {"event_id": "$reply", fish_bot.RECEIPT_KEY: True},
    }
    sync(bot, clock, silent_receipt, after=1)
    assert called(bot) == [] and store.outcome("$reply")[0] == "relayed"
    assert len(matrix.sent) == 1
    assert matrix.sent[0][1]["body"] == fish_bot.RELAY_LINES["zh-Hant"]


@pytest.mark.parametrize("body, lang", [
    ("將龍飛御天歌和朝鮮王朝實錄裡的女真語記載加到女真文網站", "zh-Hant"),
    ("請幫我修正這個字的筆畫", "zh-Hant"),
    ("鱼，帮我查一下这个字的出处", "zh-Hans"),
    ("鱼，部署网站", "zh-Hans"),
    ("Explain this", "en"),
    ("Please fix the typo on this page", "en"),
    ("この誤字を修正してください", "ja"),
    ("이 오타 수정해 주세요", "ko"),
])
def test_explicit_requests_still_get_relay_ack(heard, body, lang):
    bot, matrix, store, clock = heard
    sync(bot, clock, reply(body))
    sync(bot, clock, receipt(), after=1)
    assert called(bot) == [] and store.outcome("$reply")[0] == "relayed"
    assert len(matrix.sent) == 1
    assert matrix.sent[0][1]["body"] == fish_bot.RELAY_LINES[lang]


def test_a_reply_nobody_takes_is_answered_after_the_wait(heard):
    bot, _, store, clock = heard
    sync(bot, clock, reply())
    sync(bot, clock, after=14)
    assert called(bot) == []
    sync(bot, clock, after=2)
    assert called(bot) == ["called"] and store.outcome("$reply")[0] == "chatted"
    sync(bot, clock, receipt(), after=1)
    assert store.outcome("$reply")[0] == "chatted", "a late receipt changes nothing"


def test_only_the_bot_accounts_own_receipt_counts(heard):
    bot, _, _, clock = heard
    sync(bot, clock, reply())
    sync(bot, clock, receipt(sender="@reader:example"), receipt(**{fish_bot.RECEIPT_KEY: "yes"}),
         {"type": "m.reaction", "sender": USER, "event_id": "$odd", "content": {"m.relates_to": "?"}})
    sync(bot, clock, after=16)
    assert called(bot) == ["called"]


def test_a_receipt_that_came_during_a_long_turn_is_read_first(heard):
    bot, _, store, clock = heard
    sync(bot, clock, reply())
    clock["now"] += 60
    bot.tick()
    assert called(bot) == [], "no sync has begun since the wait ended"
    sync(bot, clock, receipt())
    assert called(bot) == [] and store.outcome("$reply")[0] == "relayed"


def test_unmarked_posts_and_messages_that_are_no_reply_are_answered_at_once(heard):
    bot, _, _, clock = heard
    sync(bot, clock, post("$plain", other=1), reply(to="$plain"))
    sync(bot, clock, event("大肥魚 你好", event_id="$call"))
    assert called(bot) == ["called", "called"]


def test_a_member_cannot_mark_a_post(heard):
    bot, _, store, clock = heard
    sync(bot, clock, event("mine", event_id="$fake", **{fish_bot.RELAY_KEY: True}))
    assert not store.is_relay_post("$fake")


def test_a_mark_is_read_from_the_server_for_a_post_not_in_the_log(heard, monkeypatch):
    bot, _, _, clock = heard
    bot.matrix.event = lambda room, event_id: post(event_id)
    sync(bot, clock, reply(to="$older"))
    assert called(bot) == [] and list(bot._relayed) == ["$reply"]


def test_a_reply_taken_back_or_waved_off_is_dropped(heard):
    bot, _, store, clock = heard
    sync(bot, clock, reply())
    sync(bot, clock, {"type": "m.room.redaction", "redacts": "$reply"})
    sync(bot, clock, reply(event_id="$again"))
    sync(bot, clock, event("閉嘴！", event_id="$stop", **{"m.mentions": {"user_ids": [USER]}}))
    assert bot._relayed == {} and store.outcome("$again")[0] == "withdrawn"
    sync(bot, clock, after=20)
    assert called(bot) == []


def test_a_restart_waits_again_and_still_reads_the_receipt(heard, tmp_path):
    bot, _, store, clock = heard
    sync(bot, clock, reply())
    store.db.close()
    bot, _, store = make_bot(tmp_path)
    bot.active_rooms = {ROOM}
    bot.restore_held(bot.active_rooms)
    assert list(bot._relayed) == ["$reply"] and bot._held == {}
    sync(bot, clock, receipt())
    assert called(bot) == [] and store.outcome("$reply")[0] == "relayed"


def test_a_restart_keeps_what_kind_of_call_it_was(heard, tmp_path):
    bot, _, store, clock = heard
    sync(bot, clock, reply("!fish recap"))
    store.db.close()
    bot, _, _ = make_bot(tmp_path)
    bot.active_rooms = {ROOM}
    bot.restore_held(bot.active_rooms)
    assert bot._relayed["$reply"][1].call.mode == "recap"


def test_a_waiting_person_can_wave_her_off_without_naming_her(heard):
    bot, _, store, clock = heard
    sync(bot, clock, reply())
    sync(bot, clock, event("没问你", event_id="$stop"))
    assert bot._relayed == {} and store.outcome("$reply")[0] == "withdrawn"


def test_two_replies_nobody_takes_share_one_answer(heard):
    bot, _, store, clock = heard
    bot._call_pause = fish_bot.CALL_PAUSE
    sync(bot, clock, reply())
    sync(bot, clock, reply("還有這裡", "$second"), after=1)
    sync(bot, clock, after=16)
    sync(bot, clock, after=fish_bot.CALL_PAUSE)
    assert called(bot) == ["called"] and store.outcome("$reply")[0] == "joined"


def test_a_line_that_failed_to_send_is_said_next_time(heard):
    bot, matrix, _, clock = heard
    send = matrix.send

    def fail(*args):
        raise fish_bot.MatrixError(500, "down")
    matrix.send = fail
    sync(bot, clock, reply("請幫忙修正這個字的筆畫"), receipt())
    matrix.send = send
    sync(bot, clock, reply("還有這裡也請幫我改一下", "$second"), receipt("$second"))
    assert len(matrix.sent) == 1


def test_every_line_has_a_language():
    assert set(fish_bot.RELAY_LINES) == set(fish_bot.WORKING_LINES)
