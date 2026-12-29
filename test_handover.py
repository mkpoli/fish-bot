"""Messages that go on with what an agent answered: passed to that agent, and answered by her when it stays silent."""

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, event, make_bot, reading_bot
from test_relay_replies import called, receipt, sync

MEMBER = "@reader:example"
MINUTE = 60_000


class Talk:
    """A room in which an agent and she both write, with the clock of the messages kept beside the bot's."""

    def __init__(self, tmp_path, monkeypatch):
        self.bot, self.matrix, self.store, self.clock = reading_bot(tmp_path, monkeypatch, aliases=("魚", "大肥魚"))
        self.bot.active_rooms = {ROOM}
        monkeypatch.setattr(self.bot, "visit", lambda: None)
        self.now = 1_798_000_000_000
        monkeypatch.setattr(fish_bot, "now_ms", lambda: self.now)

    def hear(self, *events, after=0.0):
        self.now += int(after * 1000)
        for item in events:
            item["origin_server_ts"] = self.now
        sync(self.bot, self.clock, *events, after=after)

    def wait(self, seconds):
        self.hear(after=seconds)

    def member(self, body, event_id, to="", after=20.0, **content):
        if to:
            content["m.relates_to"] = {"m.in_reply_to": {"event_id": to}}
        self.hear(event(body, event_id=event_id, **content), after=after)

    def picture(self, event_id, after=15.0, **more):
        self.member("image.jpg", event_id, after=after, msgtype="m.image", url=f"mxc://example/{event_id[1:]}", **more)

    def agent(self, body, event_id, to, after=20.0):
        self.hear(event(body, sender=USER, event_id=event_id, **{
            fish_bot.RELAY_KEY: True, "m.relates_to": {"m.in_reply_to": {"event_id": to}}}), after=after)

    def fish(self, body, event_id, to, after=20.0):
        self.hear(event(body, sender=USER, event_id=event_id, **{"m.relates_to": {"m.in_reply_to": {"event_id": to}}}), after=after)

    def take(self, event_id):
        self.hear(receipt(event_id), after=1)

    @property
    def passed(self):
        return [(content["event_id"], content["post_id"]) for _, kind, content in self.matrix.events
                if kind == fish_bot.HANDOVER_TYPE]

    @property
    def said(self):
        return [content["body"] for _, content, _ in self.matrix.sent]


@pytest.fixture
def room(tmp_path, monkeypatch):
    talk = Talk(tmp_path, monkeypatch)
    talk.member("這本《如西記》的字表", "$ask")
    talk.agent("@Alice老師，《如西記》的兩張表都照改了", "$table", "$ask")
    return talk


def test_the_evening_of_26_december(room):
    """The thread of 23:09 to 23:42: one voice answers, and she says once that it was passed on."""
    room.picture("$photo", after=60)
    room.take("$photo")
    room.member("魚 研究一下這張", "$study", to="$photo")
    room.take("$study")
    room.agent("看過了，這是首頁", "$first", "$study")
    room.fish("這張是抄本的第一頁", "$hers", "$study")
    room.member("找出我發的圖片裏的其他譯名 比如樞姚國", "$names", to="$hers", after=900)
    room.take("$names")
    room.agent("譯名都找了一遍", "$found", "$names", after=70)
    room.picture("$p1", after=200, **{"m.relates_to": {"m.in_reply_to": {"event_id": "$found"}}})
    room.take("$p1")
    for number in range(2, 6):
        room.picture(f"$p{number}")
        room.take(f"$p{number}")
    room.member("魚 根據我剛發的更正錯字", "$fix", after=38)
    room.take("$fix")
    room.wait(340)
    room.agent("照新發的幾頁更正好了", "$done", "$fix")
    room.wait(3000)
    assert called(room.bot) == [] and room.bot._handed == {}
    assert room.said == [fish_bot.RELAY_LINES["zh-Hant"]]
    assert [event_id for event_id, _ in room.passed] == ["$photo", "$study", "$names", "$p2", "$p3", "$p4", "$p5", "$fix"]
    assert dict(room.passed)["$names"] == "$first" and dict(room.passed)["$fix"] == "$found"
    assert {room.store.outcome(key)[0] for key in ("$study", "$names", "$p1", "$p5", "$fix")} == {"relayed"}


def test_the_afternoon_of_26_december(room):
    """Three answers to her own reply went on with what an agent had answered above it."""
    room.member("三十姓與金史比較", "$clans", after=4000)
    room.member("魚", "$call", after=112)
    room.fish("三十姓前人已經比對過", "$hers", "$call")
    room.agent("對照表列好了，請您過目", "$list", "$clans", after=600)
    room.member("把爭議比較多的單列", "$split", to="$hers", after=400)
    assert room.passed[-1] == ("$split", "$list")


def test_she_answers_when_nobody_takes_it(room):
    room.member("魚 再看看《如西記》的地名", "$more")
    assert called(room.bot) == [] and room.passed == [("$more", "$table")]
    room.wait(16)
    assert called(room.bot) == ["called"] and room.store.outcome("$more")[0] == "chatted"
    room.member("魚 根據我剛發的更正", "$again")
    assert called(room.bot) == ["called", "called"], "the agent is not there, so the next one does not wait"


def test_she_answers_when_the_agent_stays_silent(room):
    room.member("魚 再看看《如西記》的地名", "$more")
    room.take("$more")
    room.wait(fish_bot.HANDOVER_WAIT - 30)
    assert called(room.bot) == []
    room.wait(60)
    assert called(room.bot) == ["called"] and room.store.outcome("$more")[0] == "chatted"
    room.member("魚 根據我剛發的更正", "$again")
    assert called(room.bot) == ["called", "called"]
    room.agent("地名也看過了", "$late", "$more")
    room.member("魚 根據我剛發的更正", "$third")
    assert room.passed[-1] == ("$third", "$late"), "the agent is back"


def test_a_picture_the_agent_leaves_needs_no_answer(room):
    """27 December, 19:55 and 19:58: stickers, which arrive as pictures without a word."""
    room.picture("$photo")
    room.take("$photo")
    room.wait(fish_bot.HANDOVER_WAIT + 5)
    room.wait(60)
    assert called(room.bot) == [] and len(room.passed) == 1 and room.said == []
    assert room.store.outcome("$photo")[0] == "left"


def test_an_answer_to_something_older_does_not_settle_a_question(room):
    room.member("魚 再看看《如西記》的地名", "$more")
    room.take("$more")
    room.agent("更正上一則", "$fixed", "$ask")
    room.wait(fish_bot.HANDOVER_WAIT + 5)
    assert called(room.bot) == ["called"]


@pytest.mark.parametrize("body", ["大肥魚 吳語裡有音無字的詞有哪些", "魚 幫母字讀ph的有哪些", "大肥魚 你怎麼這麼聰明",
                                  "大肥魚 這些詞在吳語裡怎麼讀", "大肥魚 繼續問個無關問題：幫母字讀ph的有哪些", "魚 如西記是什麼"])
def test_a_new_question_is_hers_at_once(room, body):
    room.member(body, "$new")
    assert called(room.bot) == ["called"] and room.passed == []


def test_a_question_long_after_the_agent_is_hers(room):
    room.member("鱼，是否合并这两项", "$merge", after=29 * 60)
    room.member("魚 看看我剛發的", "$old", after=2 * 60)
    assert called(room.bot) == ["called", "called"] and room.passed == []


def test_another_person_and_a_room_without_agents_are_hers(room):
    room.hear(event("魚 看看我剛發的", event_id="$other", sender="@other:example"), after=5)
    assert called(room.bot) == ["called"] and room.passed == []


def test_a_day_without_agents(tmp_path, monkeypatch):
    room = Talk(tmp_path, monkeypatch)
    room.member("魚 看看《如西記》", "$a")
    room.fish("看過了", "$b", "$a")
    room.member("魚 根據我剛發的更正", "$c")
    room.member("這裡也改", "$d", to="$b")
    assert called(room.bot) == ["called"] * 3 and room.matrix.events == []


def test_after_her_own_answer_a_loose_line_is_hers(room):
    room.fish("這頁本鯨也看過了", "$hers", "$ask")
    room.member("魚 看看我剛發的", "$next")
    assert called(room.bot) == ["called"] and room.passed == []


def test_a_direct_reply_whose_receipt_was_late_is_named_once_more(room):
    room.member("地名呢", "$a", to="$table")
    room.take("$a")
    room.member("兩張表生成excel發我", "$b", to="$table")
    room.wait(16)
    assert called(room.bot) == [] and room.passed == [("$b", "$table")]
    room.take("$b")
    room.agent("Excel 做好了", "$xlsx", "$b")
    room.wait(1000)
    assert called(room.bot) == []


def test_a_message_taken_back_or_waved_off_is_dropped(room):
    room.member("魚 看看我剛發的", "$a")
    room.hear({"type": "m.room.redaction", "redacts": "$a"})
    room.member("魚 看看我剛發的", "$b")
    room.take("$b")
    room.member("閉嘴！", "$stop", **{"m.mentions": {"user_ids": [USER]}})
    room.wait(1000)
    assert called(room.bot) == [] and room.bot._handed == {} and room.store.outcome("$b")[0] == "withdrawn"


def test_a_failed_send_leaves_it_with_her(room, monkeypatch):
    def refuse(*args, **kwargs):
        raise fish_bot.MatrixError("no", 403)
    send = room.matrix.send
    monkeypatch.setattr(room.matrix, "send", lambda room_id, content, key, kind="m.room.message": (
        refuse() if kind == fish_bot.HANDOVER_TYPE else send(room_id, content, key, kind)))
    room.member("魚 看看我剛發的", "$a")
    assert called(room.bot) == ["called"]


@pytest.mark.parametrize("answered", [True, False])
def test_a_restart_goes_on_waiting(room, tmp_path, answered):
    room.member("魚 看看我剛發的", "$a")
    room.take("$a")
    if answered:
        room.bot._handed.clear()
        room.agent("看過了", "$seen", "$a")
    room.store.db.close()
    bot, _, store = make_bot(tmp_path)
    bot.active_rooms = {ROOM}
    bot.restore_held(bot.active_rooms)
    room.bot, room.store = bot, store
    assert list(bot._handed) == ([] if answered else ["$a"])
    room.wait(fish_bot.HANDOVER_WAIT + 5)
    assert called(bot) == ([] if answered else ["called"])
    assert store.outcome("$a")[0] == ("relayed" if answered else "chatted")


def test_an_answer_to_the_line_that_passed_it_on_counts(room):
    room.member("魚 看看我剛發的", "$a")
    room.take("$a")
    room.hear(event(room.said[-1], sender=USER, event_id="$line", **{
        fish_bot.RELAY_KEY: True, "m.relates_to": {"m.in_reply_to": {"event_id": "$a"}}}))
    assert "$a" in room.bot._handed, "the line itself is no answer"
    room.agent("看過了", "$seen", "$line")
    assert room.bot._handed == {} and room.store.outcome("$a")[0] == "relayed"


def test_a_line_left_while_she_talks_with_somebody_else_is_kept(room):
    room.member("《如西記》的第三頁也是這樣", "$photo")
    room.take("$photo")
    room.wait(fish_bot.HANDOVER_WAIT - 5)
    later = room.clock["now"] + 900
    room.bot._talks[ROOM] = fish_bot.Talk(partner="@other:example", until=later, event_id="$x", sender="@other:example", due=later)
    room.wait(10)
    assert ROOM in room.bot._unread


@pytest.mark.parametrize("picture", [True, False])
def test_a_restart_before_the_receipt_still_reads_it(room, tmp_path, picture):
    if picture:
        room.picture("$a")
    else:
        room.member("魚 看看我剛發的", "$a")
    room.store.db.close()
    room.bot, _, room.store = make_bot(tmp_path)
    room.bot.active_rooms = {ROOM}
    room.bot.restore_held(room.bot.active_rooms)
    room.take("$a")
    room.agent("看過了", "$seen", "$a")
    room.wait(1000)
    assert called(room.bot) == [] and room.store.outcome("$a")[0] == "relayed"


def test_her_newer_answer_makes_a_loose_line_hers(room):
    room.member("收到", "$ok", to="$table")
    room.take("$ok")
    room.hear(event("這個字讀 nal", sender=USER, event_id="$hers"))
    room.member("魚 剛才說的那個字怎麼讀", "$next")
    assert called(room.bot) == ["called"] and room.passed == []


def test_a_common_word_in_a_title_is_no_same_work(room):
    room.agent("《方言》裡也有", "$book", "$ask")
    room.member("魚 吳語裡有這個方言詞嗎", "$new")
    assert called(room.bot) == ["called"] and room.passed == []
    room.member("魚 《方言》裡還有哪些", "$same", after=20)
    assert room.passed == [("$same", "$book")]


def test_an_old_post_of_an_agent_takes_nothing(room):
    room.fish("還有這個", "$hers", "$table", after=60)
    room.member("新的問題", "$new", after=2 * 3600)
    room.agent("看過了", "$fresh", "$new")
    room.member("這個呢", "$late", to="$hers")
    assert room.passed == []


def test_a_reply_to_the_line_that_passed_it_on_goes_to_the_same_post(room):
    room.member("魚 看看我剛發的", "$a")
    room.take("$a")
    room.hear(event(room.said[-1], sender=USER, event_id="$line", **{
        fish_bot.RELAY_KEY: True, "m.relates_to": {"m.in_reply_to": {"event_id": "$a"}}}))
    room.member("還有這個", "$more", to="$line")
    room.wait(16)
    assert room.passed == [("$a", "$table"), ("$more", "$table")]


def test_a_long_stop_loses_no_question(room, tmp_path):
    room.member("魚 看看我剛發的", "$a")
    room.take("$a")
    room.store.db.close()
    room.now += 40 * MINUTE
    room.bot, _, room.store = make_bot(tmp_path)
    room.bot.active_rooms = {ROOM}
    room.bot.restore_held(room.bot.active_rooms)
    room.wait(1)
    assert called(room.bot) == ["called"]


@pytest.mark.parametrize(("clock", "passed"), [
    ("23:42", True), ("23:52", False), ("00:10", False), ("04:00", False), ("07:58", False), ("08:05", True)])
def test_nothing_waits_for_agents_at_night(tmp_path, monkeypatch, clock, passed):
    """Agents may not post from midnight to eight, so she answers at once, and so in the ten minutes before."""
    room = Talk(tmp_path, monkeypatch)
    hour, minute = map(int, clock.split(":"))
    at = fish_bot.datetime.datetime(2026, 12, 27, hour, minute, tzinfo=fish_bot.JST)
    room.now = int(at.timestamp() * 1000) - 5 * MINUTE
    room.member("這本《如西記》的字表", "$ask", after=0)
    room.agent("兩張表都照改了", "$table", "$ask", after=60)
    room.member("魚 看看我剛發的", "$a", after=240)
    assert bool(room.passed) is passed and called(room.bot) == ([] if passed else ["called"])


ASK = ("@黄俊亮老師，更正一下：R+0A19附的圖其實是一部印刷字典的書影（第16頁，右欄「1073」條第1行），不只是那份表格。"
       "這部字典本鯨沒查到書名，您或哪位老師認得的話，請告訴一聲，謝謝！\nhttps://rare.glyphatlas.org/zh-Hant/R+0A19 ✴️")
OTHER = "@finder:example"


class Records:
    """珍字集覽, as far as a write to it goes."""
    instructions, agent = "", None

    def __init__(self):
        self.calls = []

    def tools(self):
        return [{"name": "edit_sighting", "description": "Edit", "inputSchema": {"type": "object", "properties": {}}}]

    def writes(self, name):
        return name == "edit_sighting"

    def takes_agent(self, name):
        return False

    def call(self, name, args):
        if self.writes(name):
            self.calls.append((name, args))
        return {"result": {"record": {"code": "R+0A19"}}}


@pytest.fixture
def dictionary(tmp_path, monkeypatch):
    """27 December, 11:19: an agent asks 黄俊亮, and everybody, for the title of a dictionary."""
    talk = Talk(tmp_path, monkeypatch)
    talk.records = Records()
    talk.bot.lookup = fish_bot.Lookup(talk.bot.gemini, None, talk.store, owner="mkpoli", compendium=talk.records, matrix=talk.matrix)
    talk.member("R+0A19 沒有出處", "$doubt")
    talk.agent(ASK, "$post", "$doubt")
    return talk


def quoting(event_id, text="难僻字字典 p.16", quoted=ASK):
    """A reply as the QQ bridge sends it: the quoted text, a mention of the quoted account and no link."""
    return event(f"> {quoted.replace(chr(10), ' ')}\n\n{text}", sender=OTHER, event_id=event_id, **{"m.mentions": {"user_ids": [USER]}})


def pictures():
    return [event(f"{name}.png", sender=OTHER, event_id=f"${name}", msgtype="m.image", url=f"mxc://example/{name}") for name in ("p1", "p2")]


def edits(room, before=lambda: None):
    """She tries to edit the record in her turn, after something else happened in the room."""
    results = []

    def act_(*args, lookup=None, **more):
        room.bot.gemini.turns.append((more["task"], more["trigger"], []))
        before()
        results.append(lookup.run("rare_edit_sighting", {"record": "R+0A19", "sighting": 2749, "title": "難僻字字典"}))
        return fish_bot.Act(say=("Done.",), react_to=None, react="", issue=False)

    room.bot.gemini.act = act_
    return results


def test_the_dictionary_of_27_december(dictionary):
    """A reply that quotes the agent's post, with two pictures, by somebody the agent had not written to."""
    room = dictionary
    results = edits(room)
    room.hear(event("难僻字字典 p.16", sender=OTHER, event_id="$first"), after=250)
    room.hear(quoting("$rb"), *pictures(), after=90)
    assert ("$rb", "$post") in room.passed and called(room.bot) == []
    for taken in ("$rb", "$p1", "$p2"):
        room.take(taken)
    room.agent("@Roysama老師，太感謝了！", "$thanks", "$p2", after=25)
    room.wait(900)
    assert called(room.bot) == [] and results == [] and room.records.calls == []
    assert room.store.outcome("$rb")[0] == "relayed"


def test_a_quote_no_agent_takes_is_answered(dictionary):
    room = dictionary
    results = edits(room)
    room.hear(quoting("$rb"), after=90)
    room.wait(16)
    assert called(room.bot) == ["called"] and "error" not in results[0], "it came back, so the record is hers to edit"
    assert "Done. 🐳" in room.said


def test_a_quote_that_calls_her_by_name_is_hers(dictionary):
    room = dictionary
    room.hear(quoting("$rb", "大肥魚，這是什麼字"), after=90)
    assert room.passed == [] and called(room.bot) == ["called"]


def test_a_quote_at_night_is_answered_at_once(dictionary, monkeypatch):
    monkeypatch.setattr(fish_bot, "agents_may_answer", lambda at: False)
    dictionary.hear(quoting("$rb"), after=90)
    assert dictionary.passed == [] and called(dictionary.bot) == ["called"]


def test_an_answer_of_the_agent_during_her_turn_ends_it(dictionary):
    """The agent posts while she works: she neither writes nor speaks."""
    room = dictionary

    def answer():
        room.now += 5_000
        room.matrix._messages = {"chunk": [event("謝謝，記下了", sender=USER, event_id="$agent", ts=room.now, **{
            fish_bot.RELAY_KEY: True, "m.relates_to": {"m.in_reply_to": {"event_id": "$rb"}}})]}

    results = edits(room, answer)
    room.hear(quoting("$rb"), after=90)
    room.wait(16)
    assert called(room.bot) == ["called"] and "agent" in results[0]["error"] and room.records.calls == []
    assert room.said == [] and room.store.outcome("$rb")[0] == "relayed"


def test_a_record_an_agent_works_on_is_left_to_it(dictionary):
    """A request of its own for the same record goes to the agent, and comes back when that stays silent."""
    room = dictionary
    results = edits(room)
    room.hear(event("大肥魚，R+0A19 的出處改成難僻字字典", sender=OTHER, event_id="$own"), after=60)
    assert "agent" in results[0]["error"] and room.records.calls == [] and "Done." not in room.said
    assert room.passed == [("$own", "$post")]
    room.take("$own")
    room.wait(601)
    assert len(room.records.calls) == 1 and "Done. 🐳" in room.said


def test_another_record_and_an_old_post_do_not_stop_her(dictionary):
    room = dictionary
    edits(room)
    room.hear(event("大肥魚，R+0A19 的出處改成難僻字字典", sender=OTHER, event_id="$own"), after=31 * 60)
    assert len(room.records.calls) == 1 and room.passed == []


def test_a_code_with_chinese_around_it_is_read(tmp_path, monkeypatch):
    room = Talk(tmp_path, monkeypatch)
    room.member("這個字沒有出處", "$doubt")
    room.agent("更正：r+0a19附的圖是書影", "$post", "$doubt")
    assert room.store.agent_post_on(ROOM, ["R+0A19"], room.now - 60_000) == "$post"
    assert room.store.agent_post_on(ROOM, ["R+0A1A"], room.now - 60_000) == ""


def test_an_answer_to_something_later_does_not_answer_the_quote(dictionary):
    """The agent answers what the same person sent two minutes on; what they sent together counts as one."""
    room = dictionary
    room.hear(quoting("$rb"), *pictures(), after=90)
    room.hear(event("另外一件事", sender=OTHER, event_id="$else"), after=120)
    room.agent("好的", "$agent", "$else", after=5)
    assert not room.store.agent_answered(ROOM, "$rb", USER)
    room.agent("謝謝", "$thanks", "$p2", after=5)
    assert room.store.agent_answered(ROOM, "$rb", USER)


def test_a_model_that_fails_after_the_refusal_is_not_asked_again(dictionary):
    room = dictionary

    def broken(*args, lookup=None, **more):
        room.bot.gemini.turns.append((more["task"], more["trigger"], []))
        lookup.run("rare_edit_sighting", {"record": "0A19", "sighting": 2749})
        raise fish_bot.ModelError("no JSON")

    room.bot.gemini.act = broken
    room.hear(event("大肥魚，R+0A19 的出處改成難僻字字典", sender=OTHER, event_id="$own"), after=60)
    assert called(room.bot) == ["called"] and room.passed == [("$own", "$post")] and room.records.calls == []


def test_a_follow_up_that_cannot_be_passed_on_is_answered(dictionary, monkeypatch):
    room = dictionary
    edits(room)
    monkeypatch.setattr(room.bot, "_hand_over", lambda *a, **k: False)
    room.hear(event("大肥魚，你好", sender=OTHER, event_id="$hello"), after=31 * 60)
    room.records.calls.clear()
    room.agent(ASK, "$again", "$doubt")
    room.hear(event("R+0A19 的出處改成難僻字字典", sender=OTHER, event_id="$more"), after=20)
    room.wait(60)
    assert len(room.records.calls) == 1 and room.said.count("Done. 🐳") >= 2


def test_a_record_that_a_note_only_mentions_does_not_stop_a_write(dictionary):
    room = dictionary

    def act_(*args, lookup=None, **more):
        lookup.run("rare_edit_sighting", {"record": "R+0B22", "sighting": 5, "note": "與 R+0A19 同書"})
        return fish_bot.Act(say=("Done.",), react_to=None, react="", issue=False)

    room.bot.gemini.act = act_
    room.hear(event("大肥魚，R+0B22 的出處加上與 R+0A19 同書", sender=OTHER, event_id="$own"), after=60)
    assert len(room.records.calls) == 1 and room.passed == [] and room.said == ["Done. 🐳"]


def test_the_first_post_of_an_agent_in_a_quiet_room_is_seen(dictionary):
    room = dictionary

    def answer():
        room.now += 5_000
        room.matrix._messages = {"chunk": [event("我來補", sender=USER, event_id="$agent", ts=room.now, **{
            fish_bot.RELAY_KEY: True, "m.relates_to": {"m.in_reply_to": {"event_id": "$own"}}})]}

    edits(room, answer)
    room.hear(event("大肥魚，R+0A19 的出處改成難僻字字典", sender=OTHER, event_id="$own"), after=40 * 60)
    assert called(room.bot) == ["called"] and room.records.calls == [] and room.said == []
    assert room.store.outcome("$own")[0] == "relayed"
