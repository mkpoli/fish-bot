"""Every round that answers a member has every tool. What a member forbids is refused when the call is made, and nobody
is asked to call again."""
import pytest

import fish_bot
from test_fish_bot import MEMBER, USER, asked_bot, compendium_lookup

SPLIT = ("鱼，把R+0E06按证据拆分，当前记录只保留《第三种是併字合写》，现在以《不要寫怪字》为证据创造记录“⿱旡及”，"
         "两者记录的释义、标签等应一致")
ADD = {"record": "R+0E06"}


def rare(lookup):
    return {tool["name"] for tool in lookup.specs() if tool["name"].startswith("rare_")}


@pytest.mark.parametrize("line", [SPLIT, "鱼，R+0E06 不要改", "鱼，R+0E06是什么字", "鱼，给R+0E06加上出处，标签不要改", "Fish, don't add anything"])
def test_every_line_gets_every_tool(tmp_path, monkeypatch, line):
    bot, _ = asked_bot(tmp_path, monkeypatch, [(MEMBER, line, "")])
    assert rare(bot.lookup) == {"rare_search_records", "rare_get_record", "rare_add_sighting"}
    assert bot.lookup.rounds() == fish_bot.LOOKUP_ROUNDS + fish_bot.COMPENDIUM_ROUNDS


def test_the_split_of_a_record_is_written(tmp_path, monkeypatch):
    bot, _ = asked_bot(tmp_path, monkeypatch, [(MEMBER, SPLIT, "")])
    assert "result" in bot.lookup.run("rare_add_sighting", ADD)


def test_what_a_member_forbids_is_not_written(tmp_path, monkeypatch):
    bot, server = asked_bot(tmp_path, monkeypatch, [(MEMBER, "鱼，R+0E06不要改，先看看", "")])
    for _ in range(2):
        assert "not written" in bot.lookup.run("rare_add_sighting", ADD)["error"]
    assert "add_sighting" not in [params.get("name") for method, params, _ in server.requests if method == "tools/call"]


def test_a_line_that_asks_and_forbids_is_read_once_more_and_then_done(tmp_path, monkeypatch):
    bot, _ = asked_bot(tmp_path, monkeypatch, [(MEMBER, "鱼，给R+0E06加上出处，标签不要改", "")])
    assert "标签不要改" in bot.lookup.run("rare_add_sighting", ADD)["error"]
    assert "result" in bot.lookup.run("rare_add_sighting", ADD)


def test_a_list_of_tools_that_cannot_be_read_again_stays(tmp_path, monkeypatch):
    lookup, _, _ = compendium_lookup(tmp_path, monkeypatch)
    names = rare(lookup)
    lookup.compendium._tools_at -= fish_bot.COMPENDIUM_TOOLS_SECONDS + 1

    def down(*_, **__):
        raise fish_bot.CompendiumError("502")

    monkeypatch.setattr(lookup.compendium, "_send", down)
    assert names and rare(lookup) == names and not lookup.tools_missing
    lookup.compendium._tools, lookup.compendium._tools_at = [], -1e9
    assert not rare(lookup) and lookup.tools_missing


LACKS = ["这轮只有查看的工具，没法写入。", "本鲸这一轮手上没有写入工具。", "這一輪沒有能改記錄的工具。", "写入的工具这轮没开。", "I don't have write tools in this turn."]


@pytest.mark.parametrize("line", [*LACKS, "这轮没来得及写完，老师再叫本鲸一声。"])
def test_a_reply_that_puts_the_member_off_goes_back(tmp_path, monkeypatch, line):
    bot, _ = asked_bot(tmp_path, monkeypatch, [(MEMBER, SPLIT, "")])
    act = fish_bot.Act(say=(line,), react_to=None, react="", issue=False)
    assert any("all your tools" in fault for fault in fish_bot.reply_faults(act, bot.lookup, request=SPLIT))


@pytest.mark.parametrize("line", ["切字工具已合併半字修正。", "需要的時候再喊我一聲就好 🐳", "現在的工具都夠用：IDS 工坊已經收了西夏文。", "本鯨沒有寫錯，工具書上就是這樣。",
                                  "這部工具書沒有收這個字。", "老师有事再喊我～"])
def test_plain_talk_of_tools_and_calls_stays(line):
    assert not fish_bot._lacks_tools([line]) and not fish_bot._asks_to_be_called([line])


@pytest.mark.parametrize("line", LACKS)
def test_what_a_round_could_not_do_becomes_a_job(tmp_path, monkeypatch, line):
    bot, _ = asked_bot(tmp_path, monkeypatch, [(MEMBER, SPLIT, "")])
    events = bot.store.db.execute("SELECT * FROM events ORDER BY ts").fetchall()
    act = fish_bot.Act(say=(line,), react_to=None, react="", issue=False)
    act = bot._take_jobs(events[0]["room_id"], "$e0", act, events, 0, task="called", room_name="Room")
    assert len(bot.store.jobs("$e0")) == 1 and "工具" not in act.say[0] and "tools" not in act.say[0]


def test_a_put_off_is_cut_where_nothing_was_asked_for():
    say = ("R+0E06 是「旡」。这轮没来得及查完，麻烦再叫本鲸一次。",)
    assert fish_bot.without_put_offs(say) == ("R+0E06 是「旡」。",)
    assert fish_bot.without_put_offs(("这轮没有工具，麻烦再叫本鲸一次。",)) == ("这轮没有工具，麻烦再叫本鲸一次。",)


def test_no_fixed_line_asks_for_another_call():
    lines = [line for kind in fish_bot.FAILED_LINES.values() for line in kind.values()]
    for lang in ("zh-Hans", "zh-Hant", "en"):
        for say, asked in ((("可能是 R+9999。",), False), (("已添加 R+9999。",), False), (("已添加 R+9999。",), True)):
            lines.append(fish_bot._rcc_unverified_fallback(say, set(), ["R+9999"], lang, asked=asked)[0])
    assert not [line for line in lines if fish_bot._CALL_AGAIN_RE.search(line) or "再問" in line or "再问" in line or "ask me again" in line]
