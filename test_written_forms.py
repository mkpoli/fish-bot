"""Her own way of writing: forms that vary from message to message, and what stays exact."""

import json
import re

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, act, event, make_bot

LINE = "老师，这个字查过了，里面没有，还有一条在后面，两处说法不一样，等本鲸回来再告诉您～"


def test_the_same_line_is_written_differently_each_time():
    forms = fish_bot.written_forms()
    seen = {forms.vary(LINE, f"k{number}") for number in range(40)}
    assert len(seen) >= 36 and forms.vary(LINE, "k1") == forms.vary(LINE, "k1")
    places = {at for line in seen for at, (new, old) in enumerate(zip(line, LINE)) if new != old}
    assert len(places) >= 15
    assert {forms.plain(line) for line in seen} == {forms.plain(LINE)}


def test_every_form_belongs_to_its_character_and_is_common():
    forms = fish_bot.written_forms().forms
    assert len(forms) > 200 and all(re.fullmatch("[\u4e00-\u9fff]+", char + others) and char not in others for char, others in forms.items())


@pytest.mark.parametrize("exact", [
    "https://glyphatlas.org/zh-Hant/個/國?這個=關係", "R+136C", "U+8AAA 說", "⿰亻國", "「這個對於說」", "《國語關係》", "`這個 說明`", "'明天再來'", "一、明天再來", "時間,明天,兩個", "| 時間 | 兩個 |", "① 第一條記錄", "（一）第一條記錄", "同意/反對", "反對：請停止", "清刊本，國圖藏", "德川吉宗", "王國維",
    "《廣韻》德紅切", "#3500", "1. 國語關係 兩冊", "贊成／反對：這個還沒決定，請回覆「贊成」",
])
def test_data_stays_exact(exact):
    for number in range(30):
        assert exact in fish_bot.written_forms().vary(f"這個查過了：\n{exact}\n後來還有兩處。", f"k{number}")


def test_names_and_the_character_asked_about_stay():
    for number in range(30):
        line = fish_bot.written_forms().vary("來回老師，回字的异体字不少，这个回来再说。", f"k{number}", request="回 有哪些异体", names=["來回"])
        assert line.startswith("來回老") and "，回字的异体字" in line


def test_a_reply_goes_out_varied_and_is_read_plain(tmp_path):
    bot, matrix, store = make_bot(tmp_path, act=act(LINE))
    trigger = event("大肥魚，这个字呢", event_id="$q")
    bot.ingest(ROOM, trigger, backfilled=False)
    bot.answer(ROOM, trigger)
    content = matrix.sent[-1][1]
    assert content["body"] != LINE and content[fish_bot.PLAIN_KEY] == LINE and len(matrix.sent) == 1
    ours = event(content["body"], event_id="$own", sender=USER)
    ours["content"].update(content)
    bot.ingest(ROOM, ours, backfilled=False)
    assert store.db.execute("SELECT body FROM events WHERE event_id='$own'").fetchone()["body"] == LINE
    assert store.quoted_post(ROOM, USER, content["body"], ours["origin_server_ts"] + 1) == "$own"


def test_the_plain_copy_counts_from_her_alone(tmp_path):
    bot, _, store = make_bot(tmp_path)
    theirs = event("真的话", event_id="$x", sender="@alice:example")
    theirs["content"][fish_bot.PLAIN_KEY] = "假的话"
    bot.ingest(ROOM, theirs, backfilled=False)
    assert store.db.execute("SELECT body FROM events WHERE event_id='$x'").fetchone()["body"] == "真的话"


def test_the_line_a_program_waits_for_and_other_languages_are_left_alone(tmp_path):
    bot, _, _ = make_bot(tmp_path)
    for line in (*fish_bot.PRIVATE_LINES.values(), "この字はまだ見つかりません。", "It is not there yet."):
        item = {"content": {"msgtype": "m.text", "body": line}, "key": "k", "voice": "$q"}
        assert bot._voiced(ROOM, item) == item["content"]


def test_a_reply_goes_out_without_the_table(tmp_path, monkeypatch):
    def broken():
        raise OSError("gone")

    monkeypatch.setattr(fish_bot, "written_forms", broken)
    bot, matrix, _ = make_bot(tmp_path, act=act(LINE))
    trigger = event("大肥魚，这个字呢", event_id="$q")
    bot.ingest(ROOM, trigger, backfilled=False)
    bot.answer(ROOM, trigger)
    assert matrix.sent[-1][1]["body"] == LINE


def test_the_manner_changes(tmp_path):
    spoken = [fish_bot.next_manner() for _ in range(200)]
    assert set(spoken) == set(fish_bot.MANNERS)
    assert all(len(set(spoken[at:at + 12])) == 12 for at in range(188)) and '"manner"' in fish_bot.PERSONA_CORE


def test_a_link_does_not_freeze_its_line():
    line = "這裡找到兩個版本：https://example.org/iiif/123 您看看是不是要這個？"
    varied = fish_bot.written_forms().vary(line, "k")
    assert varied != line and "https://example.org/iiif/123" in varied


@pytest.mark.parametrize(("request_", "say", "exact"), [
    ("點的字形怎麼分析？", "點是上下結構，這個很清楚。", "點是上下"), ("", "這個字寫作 個，不是箇。", "個，不是箇"), ("", "那个字是 裡，不是另一個。", " 裡，"),
    ("個怎麼寫？", "這個字是個，不是人。", "是個，不是"), ("你說的對字呢", "應該是對。", "是對。"), ("", "這個字的編碼是 U+9EDE：點。", "：點。"), ("", "这是 查、査 的区别，后来分开了。", " 查、査 "), ("", "这是 點/奌 的区别，后来分开了。", " 點/奌 "),
    ("", "距离这里还有五公里，走了三里路，万里长城。", "五公里，走了三里路"), ("", "皇后面前的这个房间，时间还早。", "皇后面前"),
])
def test_what_is_talked_about_stays(request_, say, exact):
    for number in range(30):
        assert exact in fish_bot.written_forms().vary(say, f"k{number}", request=request_)


@pytest.mark.parametrize("name", ["王大明", "李查", "陳時間"])
def test_a_bare_name_stays(name):
    for number in range(30):
        assert name in fish_bot.written_forms().vary(f"{name}剛剛說這裡沒問題，年初回來再看。", f"k{number}", names=[name])


def test_a_bare_name_stays_when_the_script_is_turned():
    assert fish_bot.in_writers_script(["陳時間剛剛說這裡沒問題。"], "这条还没查过吗", names=["陳時間"]) == ["陳時間刚刚说这里没问题。"]
