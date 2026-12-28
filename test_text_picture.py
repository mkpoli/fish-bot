"""A whole text drawn on the maintainer's computer: 〈清明〉 of 26 December."""

import struct

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, FakeGemini, act, decision, issue_room, sent_texts, talk_to

POEM = "⿰氵青明时节雨纷纷\n路上行人欲断魂"
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", 900, 700) + b"\x08\x02\x00\x00\x00"
MXC = "mxc://example/page"


class Room:
    """The room as Pages sees it: each look shows the next answer of the computer."""

    def __init__(self, *answers, sender=USER, picture=PNG):
        self.answers, self.sender, self.picture, self.asked, self.shown = list(answers), sender, picture, [], []

    def send(self, room_id, content, key, kind="m.room.message"):
        self.asked.append((room_id, content, kind))

    def messages(self, room_id, *, limit=30):
        if self.answers:
            answer = {"page_id": self.asked[-1][1]["page_id"], "event_id": "$w", **self.answers.pop(0)}
            self.shown.insert(0, {"type": fish_bot.PAGE_STATE_TYPE, "sender": self.sender, "content": answer})
        return {"chunk": self.shown}

    def download(self, mxc, limit=0, *, allow_thumbnail=True):
        assert mxc == MXC
        return self.picture


DONE = {"state": "done", "url": MXC, "missing": ["⿰丶丶"], "kanjivg": True}


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(fish_bot.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    monkeypatch.setattr(fish_bot.time, "monotonic", lambda: clock[0])
    return clock


def test_the_short_word_waits_for_the_start():
    said = []
    room = Room({"state": "drawing"}, DONE)
    answer = fish_bot.Pages(room, USER).draw(ROOM, "$w", {"text": POEM}, lambda: said.append(len(room.shown)))
    assert answer["png"] == PNG and said == [1]
    assert room.asked[0][2] == fish_bot.PAGE_TYPE and room.asked[0][1]["text"] == POEM and room.asked[0][1]["event_id"] == "$w"


@pytest.mark.parametrize(("room", "why"), [
    (Room(), "is off"), (Room({"state": "failed", "why": "busy"}), "another page"), (Room({"state": "drawing"}, {"state": "failed", "why": "tool"}), "program failed"),
    (Room({"state": "drawing"}), "too long"), (Room(DONE, sender="@somebody:example"), "is off"), (Room(DONE, picture=b"GIF89a"), "no PNG"),
])
def test_no_drawing_has_a_reason(room, why):
    with pytest.raises(fish_bot.ModelError, match=why):
        fish_bot.Pages(room, USER).draw(ROOM, "$w", {"text": POEM})


def drawing(tmp_path, room, args, reply, **desk):
    """A turn in which the model asks for the picture."""
    bot, matrix, store, github = issue_room(tmp_path, desk=decision(title="Set the poem", reply="", **desk), act_value=reply)
    bot.pages = fish_bot.Pages(room, USER)
    answer = bot.gemini.act

    def turn(*given, **more):
        bot.results = [bot.lookup.run("text_picture", args)]
        return answer(*given, **more)

    bot.gemini.act = turn
    return bot, matrix, github


def test_the_picture_goes_out_with_what_must_be_said(tmp_path):
    bot, matrix, github = drawing(tmp_path, Room({"state": "drawing"}, DONE), {"text": POEM, "doubtful": ["魂", "龜"]}, act("排好啦～"))
    talk_to(bot, "大肥鱼，按原文排版排出来", "$w")
    said = "\n".join(sent_texts(matrix))
    assert bot.results[0]["ok"] and len(matrix.uploads) == 1
    assert fish_bot.DRAWING_LINES["zh-Hans"] in said and "留了空框：⿰丶丶" in said and "没把握，您看对不对：魂" in said
    assert "龜" not in said and fish_bot.PAGE_CREDIT in said and not github.created


def test_a_drawing_that_fails_is_noted_and_never_refused(tmp_path):
    bot, matrix, github = drawing(tmp_path, Room(), {"text": POEM}, act("本鲸没法把整首排成图。"))
    talk_to(bot, "大肥鱼，按原文排版排出来", "$w")
    said = "\n".join(sent_texts(matrix))
    assert "is off" in str(bot.results[0]) and len(github.created) == 1 and "记下了" in said
    assert "没法" not in said and fish_bot.DRAWING_LINES["zh-Hans"] not in said


def lookup(tmp_path, room=None):
    found = fish_bot.Lookup(FakeGemini(), None, fish_bot.Store(tmp_path / "chat.sqlite3"), owner="mkpoli")
    found.here, found.asked_in = ROOM, "$w"
    found.pages = fish_bot.Pages(room, USER) if room else None
    return found


def names(found):
    return {tool["function"]["name"] if "function" in tool else tool["name"] for tool in found.specs()}


def test_the_tool_is_offered_only_when_switched_on(tmp_path):
    assert "text_picture" not in names(lookup(tmp_path)) and "text_picture" in names(lookup(tmp_path / "on", Room()))
    assert fish_bot.Config().text_pages is False


@pytest.mark.parametrize("args", [
    {"text": ""}, {"text": "字" * 601}, {"text": "a\u202eb"}, {"text": "a\x07"}, {"text": "字", "style": "comic"}, {"text": "字", "wrap": 2}, {"text": "字", "title": "題" * 41},
])
def test_what_cannot_be_drawn_is_not_sent(tmp_path, args):
    room = Room(DONE)
    assert "error" in lookup(tmp_path, room).run("text_picture", args) and not room.asked


def test_one_picture_in_a_turn(tmp_path):
    found = lookup(tmp_path, Room(DONE))
    assert found.run("text_picture", {"text": "字"})["ok"] and "error" in found.run("text_picture", {"text": "字"})


def test_an_answer_for_another_message_is_no_answer_and_an_end_beats_a_late_beginning():
    with pytest.raises(fish_bot.ModelError, match="is off"):
        fish_bot.Pages(Room({**DONE, "event_id": "$other"}), USER).draw(ROOM, "$w", {"text": POEM})
    room = Room(DONE)
    room.send(ROOM, {"page_id": "x"}, "k", fish_bot.PAGE_TYPE)
    room.messages(ROOM)
    room.answers = [{"state": "drawing"}]
    room.messages(ROOM)
    assert room.shown[0]["content"]["state"] == "drawing"
    assert fish_bot._errand_answer(room, USER, ROOM, "$w", fish_bot.PAGE_STATE_TYPE, "page_id", "x", "drawing")["state"] == "done"


def test_a_doubtful_character_is_asked_about_once_and_no_other_is_lost(tmp_path):
    bot, _, github = drawing(tmp_path, Room(DONE), {"text": POEM}, act("排好啦～"))
    said = fish_bot.DOUBTFUL_LINES["zh-Hans"].format(chars="魂、⿰氵青")
    for number, body in enumerate((said, "明天核对")):
        bot.store.db.execute("INSERT INTO events(event_id,room_id,sender,body,ts) VALUES(?,?,?,?,?)", (f"$h{number}", ROOM, USER, body, fish_bot.now_ms()))
    bot.lookup.page_doubtful = ["魂", "⿰氵青", "青", "看", "明", "对"]
    assert bot._page_notes(ROOM, "zh-Hans") == [fish_bot.DOUBTFUL_LINES["zh-Hans"].format(chars="青、看、明、对")]


def test_nothing_is_drawn_or_noted_for_a_forward_or_a_yes(tmp_path):
    for number, line in enumerate(("大肥鱼 #464 可以", "大肥鱼\n[轉發的內容]\n> 甲：把这首诗排成图\n> 乙：好")):
        bot, matrix, github = drawing(tmp_path / str(number), Room(), {"text": POEM}, act("好哦～"))
        talk_to(bot, line, "$w")
        assert not github.created, line


def test_the_turn_leaves_nothing_behind(tmp_path):
    bot, _, _ = drawing(tmp_path, Room(DONE), {"text": POEM}, act("排好啦～"))
    talk_to(bot, "大肥鱼，按原文排版排出来", "$w")
    assert bot.lookup.pages is None and bot.lookup.on_drawing is None


@pytest.mark.parametrize("on", [True, False])
def test_what_somebody_else_in_the_talk_wants_is_noted_too(tmp_path, monkeypatch, on):
    monkeypatch.setattr(fish_bot.time, "monotonic", lambda: 1000.0)
    bot, matrix, _, github = issue_room(tmp_path, desk=decision(title="Set the poem", reply=""), act_value=act("在的～"))
    talk_to(bot, "大肥鱼，在吗", "$first")
    bot.pages = fish_bot.Pages(Room(), USER) if on else None
    bot.gemini.act = lambda *a, **k: act("本鲸没法把整首排成图。")
    talk_to(bot, "这首诗帮我按原文排版排出来", "$w", sender="@bob:example")
    said = "\n".join(sent_texts(matrix))
    assert "没法" not in said and ("记下了" in said) == (len(github.created) == 1), said
    assert len(github.created) == 1


@pytest.mark.parametrize("line", ["大肥鱼 #464 可以，顺便把这首诗排成图", "大肥鱼，把这首诗排成图\n[轉發的內容]\n> 床前明月光\n> 疑是地上霜"])
def test_a_wish_beside_a_yes_or_a_forward_still_counts(tmp_path, line):
    bot, matrix, github = drawing(tmp_path, Room(DONE), {"text": POEM}, act("排好啦～"))
    talk_to(bot, line, "$w")
    assert bot.results[0].get("ok") and len(matrix.uploads) == 1
    bot, matrix, github = drawing(tmp_path / "off", Room(), {"text": POEM}, act("好哦～"))
    talk_to(bot, line, "$w")
    assert len(github.created) == 1
