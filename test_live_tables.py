"""The afternoon of 27 December: 「吉」 went into the live taboo table on one line of the chat, and six answers about it
followed. A page has to bear an entry out, and a contradicted matter goes to the agent that keeps the table."""

import json

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, event, faults
from test_handover import Talk
from test_han_input import ENTRY, SHIPPED, han  # noqa: F401
from test_relay_replies import called

ROY, MISURA = "@qq_a:example", "@telegram_b:example"
PAGE = "第36頁 避諱欠筆是從中國傳來的。日本也有在評判記中將「吉」的最後一筆抹掉的習慣，是日本固有的習慣。"
JI = {"char": "吉", "tabooForm": "吉", "dynasty": "edo", "ruler": "德川吉宗", "kind": "stroke-omission", "citation": "笹原宏之《日本的漢字》第36頁"}
ADDED = "Misura老師，那本鯨補上了：「吉」缺末筆已進避諱字表，諱主記作德川吉宗（據您說的），來源引笹原宏之《日本的漢字》第36頁"


def add(han, entry=JI, name="taboo-japan-yoshimune-ji"):  # noqa: F811
    return han.run("edit_han_taboo", {"id": name, "new": True, "patch": entry})


@pytest.mark.parametrize("pages, says", [
    ([], "opened no page"), ([PAGE], "names 德川吉宗"), (["德川吉宗是第八代將軍"], "together with 「吉」"),
])
def test_a_claim_of_the_chat_enters_nothing(han, pages, says):  # noqa: F811
    han.pages_read = pages
    assert says in add(han)["error"] and han.posted == []


def test_a_page_that_names_the_ruler_bears_an_entry_out(han):  # noqa: F811
    han.pages_read = [PAGE, "吉宗公の諱を避け、「吉」の末画を欠く"]
    if "ok" not in add(han):
        pytest.fail("not written")
    assert len(han.posted) == 1


def test_the_rulers_name_in_the_other_script_counts():
    assert fish_bot.names_ruler("圣祖讳玄烨", "清聖祖玄燁（康熙）") and fish_bot.names_ruler("康熙年間", "清聖祖玄燁（康熙）")
    assert not fish_bot.names_ruler("雍正", "清聖祖玄燁（康熙）")


def test_her_own_pages_and_a_search_are_no_page_of_a_source(han, monkeypatch):  # noqa: F811
    han.pages_read = []
    monkeypatch.setattr(han, "_run", lambda name, args: {"text": "德川吉宗 吉"})
    han.run("read_page", {"url": "https://han.mkpo.li/taboo?q=吉"})
    han.run("web_search", {"query": "吉宗 避諱"})
    assert han.pages_read == []
    han.run("read_page", {"url": "https://example.org/book"})
    assert len(han.pages_read) == 1


def test_how_a_form_is_described_needs_no_page(han):  # noqa: F811
    han.pages_read = []
    assert han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 0, "patch": {"ids": "⿱幺丨"}})["ok"] is True


def test_an_entry_is_changed_once_an_hour(han, monkeypatch):  # noqa: F811
    monkeypatch.setattr(fish_bot, "TABLE_WAIT_MS", 3_600_000)
    now = [1_798_000_000_000]
    monkeypatch.setattr(fish_bot, "now_ms", lambda: now[0])
    edit = lambda rev, words: han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": rev, "patch": {"omissionEn": words}})  # noqa: E731
    assert edit(0, "One")["ok"] is True
    assert "less than an hour" in edit(1, "Two")["error"]
    now[0] += 3_600_000
    assert edit(1, "Two")["ok"] is True


def test_a_refused_entry_goes_to_the_agent_that_keeps_the_table(han):  # noqa: F811
    asked = []
    han.pages_read = []
    han.keeper_of = lambda table: asked.append(table) or fish_bot.AgentHasIt("$post")
    assert "end the turn" in add(han)["error"]
    assert asked == ["taboo"] and han.agent_has.post == "$post"


@pytest.fixture
def table(tmp_path, monkeypatch):
    room = Talk(tmp_path, monkeypatch)
    room.member("避諱字表加了哪些字", "$old", sender=ROY)
    room.agent("@Roysama老師，避諱字表的「徵」改好了", "$keeper", "$old")
    room.member("避諱將軍德川吉宗", "$claim", sender=MISURA, after=4 * 3600)
    room.bot.store.mark_handled("$claim", "chatted")
    room.fish(ADDED, "$added", "$claim")
    called(room.bot).clear()
    return room


def test_the_afternoon_of_27_december(table):
    table.member("大笨鱼告诉我虚假信息", "$false", to="$added", sender=ROY, after=36)
    assert table.passed[-1] == ("$false", "$keeper")
    table.take("$false")
    said = list(table.said)
    assert len(said) == 1 and said[0] in fish_bot.RELAY_LINES.values()
    for number, (body, to) in enumerate((("魚", ""), ("我說的虛假消息不是這一句", ""), ("魚 你這左右搖擺我一臉懵逼", "$keeper"))):
        table.member(body, f"$m{number}", to=to, sender=ROY)
        assert table.passed[-1] == (f"$m{number}", "$keeper")
        table.take(f"$m{number}")
    assert called(table.bot) == [] and table.said == said


def test_without_a_receipt_she_answers_once_and_leaves_it(table):
    table.member("大笨鱼告诉我虚假信息", "$false", to="$added", sender=ROY, after=36)
    table.wait(fish_bot.RELAY_WAIT + 1)
    table.wait(30)
    assert len(called(table.bot)) == 1
    assert table.bot._disputed(ROOM, "$false")
    table.bot.perform(ROOM, "$false", fish_bot.Act(react_to=None, react="", issue=False, say=("第36頁沒有寫到吉宗。", "這就改掉")), [], task="called", reply_to="$false")
    table.wait(60)
    said = list(table.said)
    assert "第36页没有写到吉宗。" in said and not any("改掉" in line for line in said)
    for number in range(3):
        table.member("還是不對", f"$n{number}", to="$added", sender=ROY)
        table.wait(60)
    assert table.said[len(said):] == [fish_bot.LEFT_LINES["zh-Hant"]] and len(called(table.bot)) == 1


@pytest.mark.parametrize("body, to, sender", [
    ("魚 「吉」有幾種寫法？", "", ROY), ("不對，今天是星期天", "", MISURA), ("謝謝", "$added", ROY), ("我說錯了", "$added", MISURA),
])
def test_other_talk_stays_hers(table, body, to, sender):
    before = len(table.passed)
    table.member(body, "$x", to=to, sender=sender)
    assert len(table.passed) == before and ROOM not in table.bot._disputes


def test_a_dispute_ends_after_an_hour(table):
    table.member("這是虛假信息", "$false", to="$added", sender=ROY)
    table.take("$false")
    table.member("魚", "$later", sender=ROY, after=fish_bot.DISPUTE_SECONDS + 1200)
    assert table.passed[-1][0] == "$false"


@pytest.mark.parametrize("line, wrong", [
    ("大笨鱼告诉我虚假信息[发怒]", True), ("你这左右摇摆", True), ("错了", True), ("No, that's wrong", True), ("違うよ", True),
    ("对不对？", False), ("没错", False), ("不错", False), ("不对劲", True), ("對不起", False), ("> 錯了\n\n好的", False), ("這個錯字我改", False),
])
def test_what_contradicts(line, wrong):
    assert fish_bot.contradicts(line) is wrong


def test_a_promise_to_change_a_disputed_entry_is_sent_back(han):  # noqa: F811
    for line, sent_back in (("我現在把這條撤掉", True), ("出處我這就改成只寫第36頁", True), ("第36頁沒有寫到吉宗", False)):
        han.disputed = True
        assert any("Promise no change" in fault for fault in faults(han, line)) is sent_back


def test_nothing_is_changed_in_a_dispute(han):  # noqa: F811
    han.disputed = True
    assert "contradicted" in han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 0, "patch": {"omissionEn": "x"}})["error"]
    assert han.posted == []
