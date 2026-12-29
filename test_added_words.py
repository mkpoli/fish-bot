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
    assert "「做一下在線辭典」" in night.asked[0]["body"]
    assert not any("記進去" in text for text in sent_texts(night.matrix))


@pytest.mark.parametrize("more", [
    {"body": "做一下在線辭典", "sender": "@other:example"}, {"body": "什麼時候能做好？"}, {"body": "好的"}, {"body": "好的，謝謝老師"}, {"body": "什麼時候能做好"}, {"body": "算了，不用做了"}, {"body": "不需要了"}, {"body": "先不做了"}, {"body": "yes"}, {"body": "好的，謝謝Misura老師"},
    {"body": "做一下在線辭典", "above": ""}, {"body": "做一下在線辭典", "reply": "古壯字的字表還在找。"}])
def test_nothing_else_is_written(night, more):
    answer(night, **more)
    assert not night.places
    assert not any("記進去" in text for text in sent_texts(night.matrix))


@pytest.mark.parametrize("text, left", [
    ("Misura老師，本鯨已經記下了。", ""), ("allen老师，记上了。🐳", ""), (DESK, ""), ("Misura老師，早安。", "Misura老師，早安。"),
    ("Misura老師。", "Misura老師。"), ("是王力先生。這條記進去了。", "是王力先生。"), ("王力先生。這條記上了。", "王力先生。"), ("看過了。這條記進去了。", "看過了。"), ("謝謝老師！記上了。", "謝謝老師！"),
    ("你忘記進去了。", "你忘記進去了。"), ("記進去了吧？", "記進去了吧？")])
def test_an_address_alone_is_no_reply(text, left):
    assert fish_bot.without_claims(text) == left


def test_the_held_reply_does_not_end_as_a_name(night):
    night.line("做一下在線辭典", "$more", "$link607")
    night.bot._awaiting[ROOM] = "$more"
    night.bot._outbox[ROOM] = [{"due": 0, "content": {"msgtype": "m.text", "body": "Misura老師，記到 #607 了。"}, "key": "k",
                                "type": "m.room.message", "task": "chat", "held": True, "answers": "$more"}]
    night.bot._settle_held(ROOM, "字表還在找。")
    assert sent_texts(night.matrix) == ["字表還在找。 🐳"]


def test_what_is_left_of_the_reply_goes_out_too(night):
    answer(night, "做一下在線辭典", reply="記進去了。現有字表可在右上角搜尋讀音。")
    said = "\n".join(sent_texts(night.matrix))
    assert "現有字表可在右上角搜尋讀音。" in said and "記進去" not in said and night.places == [f"{HAN}#607"]


def test_a_second_try_keeps_the_answer(night):
    answer(night, "做一下在線辭典")
    row = night.store.elsewhere("$more", f"{HAN}#607")
    night.bot.elsewhere.plainer(row)
    assert "做一下在線辭典" in night.store.elsewhere("$more", f"{HAN}#607")["body"]


def test_another_issue_they_mention_is_left_alone(night):
    night.line("再做一個諧聲頁", "$ask2")
    night.opened(608, "$ask2", "Add a phonetic series page")
    answer(night, "順便說一下 #608 也能用")
    assert night.places == [f"{HAN}#607"]


def test_only_an_answer_to_her_own_link_counts(night):
    night.line("我看 #607 這個想法不錯", "$other", "$link607", sender="@other:example")
    answer(night, "那我再補一句說明", above="$other")
    assert not night.places


def test_a_refused_comment_is_told_once(night):
    night.answers = [{"state": "refused", "why": "blocked"} for _ in range(20)]
    answer(night, "做一下在線辭典")
    said = sent_texts(night.matrix)
    assert len(said) == 1 and "607" in said[0]


def test_a_name_in_a_bubble_of_its_own_goes_too(night):
    night.line("做一下在線辭典", "$more", "$link607")
    night.bot._awaiting[ROOM] = "$more"
    night.bot._outbox[ROOM] = [{"due": 0, "content": {"msgtype": "m.text", "body": body}, "key": body, "type": "m.room.message",
                                "task": "chat", "held": True, "answers": "$more"} for body in ("Misura老師。", "這條記進去了。")]
    night.bot._settle_held(ROOM, "字表還在找。")
    assert sent_texts(night.matrix) == ["字表還在找。 🐳"]


def test_the_link_may_stand_under_other_numbers(night):
    """Her real line named two older issues before the link."""
    body = ("Misura老師，跟古壯字有關的追蹤是 han-input 的 #518 和 #542，兩條都是講本字的。您想要的是哪種檢索？\n\n"
            f"#607: https://github.com/{HAN}/issues/607")
    night.store.add_event("$real", ROOM, night.bot.user_id, night.now, body, "m.text", backfilled=False)
    answer(night, "做一下在線辭典", above="$real")
    assert night.places == [f"{HAN}#607"]


def test_the_lines_of_an_answer_stay_apart(night):
    answer(night, "做一下在線辭典\n- 字形\n- 讀音")
    assert "做一下在線辭典\n- 字形\n- 讀音" in night.asked[0]["body"]


@pytest.mark.parametrize("bubble, left", [("是王力先生。", ["是王力先生。 🐳", "字表還在找。 🐳"]), ("Misura老師。", ["字表還在找。 🐳"])])
def test_an_answer_that_ends_in_a_title_stays(night, bubble, left):
    night.line("這是誰", "$more", "$link607")
    night.bot._awaiting[ROOM] = "$more"
    night.bot._outbox[ROOM] = [{"due": 0, "content": {"msgtype": "m.text", "body": body}, "key": body, "type": "m.room.message",
                                "task": "chat", "held": True, "answers": "$more"} for body in (bubble, "這條記進去了。")]
    night.bot._settle_held(ROOM, "字表還在找。")
    assert sent_texts(night.matrix) == left
