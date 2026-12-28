"""An agent who writes in her name asks first what she knows. Question and answer stand in the account data."""

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, act, issue_room

MEMBER = "@m:example"


class Timer:
    made: list["Timer"] = []

    def __init__(self, seconds, call):
        self.seconds, self.call, self.live = seconds, call, True
        Timer.made.append(self)

    def start(self):
        pass

    def cancel(self):
        self.live = False


@pytest.fixture
def bot(tmp_path, monkeypatch):
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=act(""))
    matrix.data = {}
    matrix.set_account_data = lambda user, kind, content: matrix.data.__setitem__(kind, content)
    matrix.account_data = lambda user, kind: matrix.data.get(kind, {})
    Timer.made = []
    monkeypatch.setattr(fish_bot.threading, "Timer", Timer)
    now = fish_bot.now_ms()

    def post(event_id, sender, body, minutes, reply_to="", agent=False):
        store.add_event(event_id, ROOM, sender, now - minutes * 60_000, body, "m.text", backfilled=False)
        store.db.execute("UPDATE events SET reply_to=? WHERE event_id=?", (reply_to, event_id))
        if agent:
            store.add_relay_post(event_id)
    post("$1", MEMBER, "大肥魚，白文那份檔案呢", 90)
    post("$2", USER, "還在做，做好就發給您～", 89, "$1")
    post("$3", MEMBER, "這個字不是「曆」，應該是「厯」", 60, "$2")
    post("$4", USER, "老師說得對，改成「厯」了。", 59, "$3", agent=True)
    post("$5", USER, fish_bot.WORKING_LINES["zh-Hant"], 58)
    post("$6", MEMBER, "還有方塊壯字呢", 1)
    bot.post = post
    return bot


def ask(bot, event_id="$6", *, room=ROOM, age=0, **more):
    asked = {"id": "one", "room_id": room, "event_id": event_id, "at": fish_bot.now_ms() - age * 1000, **more}
    bot._hear_brief({"account_data": {"events": [{"type": fish_bot.BRIEF_KEY, "content": asked}]}})
    return bot.matrix.data.get(fish_bot.BRIEF_ANSWER_KEY)


def test_a_brief_holds_what_was_said_promised_and_set_right(bot):
    found = ask(bot)
    assert found["id"] == "one" and "why" not in found
    assert [(one["member"], one["answer"], one["by"]) for one in found["exchanges"]] == [
        ("大肥魚，白文那份檔案呢", "還在做，做好就發給您～", "bot"), ("這個字不是「曆」，應該是「厯」", "老師說得對，改成「厯」了。", "agent")]
    assert [one["text"] for one in found["corrections"]] == ["這個字不是「曆」，應該是「厯」"]
    assert len(found["promises"]) == 1 and "做好就發給您" in found["promises"][0]["text"]
    assert found["voice"] == ["還在做，做好就發給您～"]


def test_a_promise_ends_with_the_next_answer(bot):
    bot.post("$7", USER, "檔案發到群裡了。", 5, "$1", agent=True)
    assert ask(bot)["promises"] == []


def test_the_character_and_the_rules_come_without_tools(bot):
    found = ask(bot)
    assert "whale girl" in found["character"] and "How posts under" not in found["character"]
    assert not any(word in found["character"] for word in ("learn_memory", "github_search", "JSON"))
    assert any("殿下" in rule for rule in found["rules"]) and len(found["rules"]) <= 8 and max(map(len, found["rules"])) <= 220


def test_reading_leaves_no_trace(bot):
    now = fish_bot.now_ms()
    bot.store.db.execute("INSERT INTO facts(subject, text, importance, created_at, updated_at, recalled_at) VALUES(?, '收方塊壯字的書', 4, ?, ?, 5)", (MEMBER, now, now))
    assert ask(bot)["notes"][0]["note"] == "收方塊壯字的書"
    assert bot.store.db.execute("SELECT recalled_at FROM facts").fetchone()[0] == 5


def test_a_member_who_asked_to_be_forgotten_has_none(bot):
    bot.store.forget_person(MEMBER)
    bot.post("$8", MEMBER, "這是新的一行", 0)
    found = ask(bot, "$8")
    assert not any(found[part] for part in ("notes", "earlier", "exchanges", "promises", "corrections")) and found["character"]


@pytest.mark.parametrize("how", [{"age": 61}, {"room": "!other:example"}])
def test_an_old_question_or_another_room_gets_no_answer(bot, how):
    assert ask(bot, **how) is None


def test_an_unknown_message_and_a_fault_say_why_without_text(bot, monkeypatch, caplog):
    assert set(ask(bot, "$none")) == {"id", "why"}
    monkeypatch.setattr(bot, "brief", lambda asked: (_ for _ in ()).throw(ValueError("還有方塊壯字呢")))
    assert set(ask(bot)) == {"id", "why"} and "方塊" not in caplog.text


def test_the_answer_is_emptied_after_a_minute(bot):
    ask(bot)
    ask(bot)
    assert [timer.live for timer in Timer.made] == [False, True] and Timer.made[-1].seconds == 60
    Timer.made[-1].call()
    assert bot.matrix.data[fish_bot.BRIEF_ANSWER_KEY] == {}


def test_no_text_of_a_brief_is_logged(bot, caplog):
    caplog.set_level("INFO")
    ask(bot)
    assert "a brief in" in caplog.text and not any(word in caplog.text for word in ("白文", "厯", "壯字"))


@pytest.mark.parametrize(("line", "promise"), [
    ("圖收到了。表做好就發給您～ 謝謝。", "表做好就發給您～ 謝謝。"), ("上線後再告訴您。", "上線後再告訴您。"), ("清單您想好了就發來，本鯨照著填～", ""),
    ("現在兩本都掛好了，先說這本，之後那本是同一個版本。", ""), ("I'll let you know when it is live.", "I'll let you know when it is live."),
])
def test_only_the_sentence_that_promises_is_given(bot, line, promise):
    bot.post("$9", USER, line, 0, "$6")
    texts = [one["text"].partition("」: ")[2] for one in bot.store.open_promises(ROOM, MEMBER, USER, 0)]
    assert texts == ["還在做，做好就發給您～", *([promise] if promise else [])]
