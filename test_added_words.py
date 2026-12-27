"""The morning of 28 December: she opened #607 for a member and asked which search they meant. Their answer was met with
「Misura老師。」 and a line saying that it was recorded on #607, and nothing had been written there."""

import pytest

import fish_bot
from test_fish_bot import ROOM, decision, sent_texts
from test_one_issue import HAN, MISURA, Night

DESK = "找到 #607 這條了，古壯字在線辭典就接在它上面，字形、讀音、釋義都記進去了，草案那邊有消息再跟你說～"
TITLE = "Add a 古壯字 (Sawndip) lookup page on han.mkpo.li"


@pytest.fixture
def night(tmp_path, monkeypatch):
    night = Night(tmp_path, monkeypatch)
    night.line("魚 能不能做一下古壯字檢索", "$ask")
    night.opened(607, "$ask", TITLE)
    return night


def answer(night, body, *, reply=DESK, sender=MISURA, above="$link607"):
    night.line(body, "$more", above, sender=sender)
    night.desk("$more", decision(open=False, reply=reply))


def test_the_answer_goes_on_the_issue(night):
    answer(night, "做一下在線辭典")
    assert night.places == [f"{HAN}#607"]
    assert "> 做一下在線辭典" in night.asked[0]["body"]
    assert not any("記進去" in text for text in sent_texts(night.matrix))


@pytest.mark.parametrize("more", [
    {"body": "做一下在線辭典", "sender": "@other:example"}, {"body": "什麼時候能做好？"}, {"body": "好的"},
    {"body": "做一下在線辭典", "above": ""}, {"body": "做一下在線辭典", "reply": "古壯字的字表還在找。"}])
def test_nothing_else_is_written(night, more):
    answer(night, **more)
    assert not night.places
    assert not any("記進去" in text for text in sent_texts(night.matrix))


@pytest.mark.parametrize("text, left", [
    ("Misura老師，本鯨已經記下了。", ""), ("allen老师，记上了。🐳", ""), (DESK, ""), ("Misura老師，早安。", "Misura老師，早安。"),
    ("Misura老師。", "Misura老師。"), ("王力先生。這條記上了。", ""), ("看過了。這條記進去了。", "看過了。")])
def test_an_address_alone_is_no_reply(text, left):
    assert fish_bot.without_claims(text) == left


def test_the_held_reply_does_not_end_as_a_name(night):
    night.line("做一下在線辭典", "$more", "$link607")
    night.bot._awaiting[ROOM] = "$more"
    night.bot._outbox[ROOM] = [{"due": 0, "content": {"msgtype": "m.text", "body": "Misura老師，記到 #607 了。"}, "key": "k",
                                "type": "m.room.message", "task": "chat", "held": True, "answers": "$more"}]
    night.bot._settle_held(ROOM, "字表還在找。")
    assert sent_texts(night.matrix) == ["字表還在找。"]
