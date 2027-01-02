"""2 January 2027: a member asked for the IDS of a character in a picture. The reader was off, nothing took its place, and the
answer that was written all the same was replaced by 「没把握的就不报了」."""

import shutil
import struct
import types

import pytest

import fish_bot
from test_fish_bot import act, make_bot, sent_texts, talk_to
from test_known_issue import issue_room

MXC = "mxc://glyphatlas.org/glyph1"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def reader(tmp_path, monkeypatch, *, first, second, offered=True):
    _, _, store = make_bot(tmp_path)
    lookup = fish_bot.Lookup(None, None, store, owner="mkpoli", han2ids_url="http://127.0.0.1:1", codex_vision_url="http://127.0.0.1:2" if offered else "")
    asked = []

    def answer(value):
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(lookup, "_han2ids_read", lambda source, top_k=5: answer(first))
    monkeypatch.setattr(lookup, "_codex_vision", lambda sources, question, **how: asked.append((sources, how)) or answer(second))
    monkeypatch.setattr(lookup, "_codex_vision_available", lambda: offered)
    return lookup, asked


def reading(ids="⿱宜小", confidence=0.97, valid=True):
    return {"checkpoint": "x", "readings": [{"ids": ids, "confidence": confidence, "valid": valid, "variant": ""}]}


SECOND = {"answer": "⿱宜小; the lower part is not clear", "model": "gpt-6-astra", "effort": "medium", "images_analyzed": 1}
AWAY = fish_bot.ModelError("han2ids bridge failed: Connection refused")


def test_a_certain_reading_stands_alone(tmp_path, monkeypatch):
    lookup, asked = reader(tmp_path, monkeypatch, first=reading(), second=SECOND)
    assert lookup.run("han2ids_read", {"source": MXC})["readings"][0]["ids"] == "⿱宜小" and asked == []


@pytest.mark.parametrize("first", [AWAY, fish_bot.MatrixError("media download timed out"), reading(confidence=0.4), reading(valid=False), {"checkpoint": "x", "readings": []}])
def test_the_second_reader_sees_the_enlarged_picture(tmp_path, monkeypatch, first):
    lookup, asked = reader(tmp_path, monkeypatch, first=first, second=SECOND)
    got = lookup.run("han2ids_read", {"source": MXC})
    assert got["second_reading"]["answer"].startswith("⿱宜小") and "open" in got["note"]
    assert asked == [([MXC], {"effort": "medium", "enlarge": True, "timeout": fish_bot.SECOND_READER_SECONDS})]
    assert got.get("readers_away", []) == (["han2ids"] if isinstance(first, Exception) else [])


@pytest.mark.parametrize("offered", [True, False])
def test_with_no_reader_she_reads_it_herself(tmp_path, monkeypatch, offered):
    lookup, _ = reader(tmp_path, monkeypatch, first=AWAY, second=fish_bot.ModelError("timed out"), offered=offered)
    got = lookup.run("han2ids_read", {"source": MXC})
    assert "error" not in got and "Read the picture yourself" in got["note"] and "han2ids" in got["readers_away"]


def test_a_picture_of_another_room_is_still_refused(tmp_path, monkeypatch):
    lookup, asked = reader(tmp_path, monkeypatch, first=ValueError("image was not posted in this room"), second=SECOND)
    assert "not posted in this room" in lookup.run("han2ids_read", {"source": MXC})["error"] and asked == []


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg enlarges the picture")
def test_a_small_picture_is_enlarged():
    small = fish_bot._png(4, 2, [b"\x00\x01\x00\x01", b"\x01\x00\x01\x00"], b"\x00\x00\x00\xff\xff\xff", None)
    data, mime = fish_bot.enlarged(small)
    assert mime == "image/png" and struct.unpack(">II", data[16:24]) == (1200, 600)
    assert fish_bot.enlarged(data) is None


def faults(line, request, **state):
    lookup = types.SimpleNamespace(ran=["han2ids_read"], evidence=[], allow_roadmap_submit=False, **state)
    return any("give up on the whole character" in fault for fault in fish_bot.reply_faults(act(line), lookup, request=request))


@pytest.mark.parametrize("line, request_, back", [
    ("老师，这一题本鲸写出来的跟查到的对不上，没把握的就不报了", "鱼你自己再看看ids应该是什么", True), ("那张字卡本鲸确实没认准，不敢乱报，您说说看出来的构字式吗？", "ids应该是什么", True),
    ("I can't tell what it is.", "What is the structure of this one?", True),
    ("上面是「宜」，这点有把握；下面没认准，是「小」还是「示」。", "ids应该是什么", False), ("⿱宜小，下面的「小」没把握。", "ids应该是什么", False),
    ("上面是宜，下面可能是小，也可能是示，下面没把握。", "ids应该是什么", False), ("下面是什么本鲸看不清，没把握。", "ids应该是什么", True),
    ("这本书的年代本鲸没把握。", "这本是哪年的", False)])
def test_giving_up_goes_back(line, request_, back):
    assert faults(line, request_) is back


def test_the_answer_stays_when_a_claim_goes():
    left = fish_bot.without_write_claims(("这个字是 ⿱宜小，上面的「宜」很清楚。R+0322 已更新。",), set(), seen_codes={"R+0322"}, context_codes=set())
    assert left == ("这个字是 ⿱宜小，上面的「宜」很清楚。",)
    assert fish_bot.without_write_claims(("⿱宜小。R+0322 已更新。",), set(), seen_codes={"R+0322"}, context_codes=set()) == ("⿱宜小。",)
    for more in ("I saved it to the database.", "I successfully saved it to the database.", "已经存进去了。", "データベースに追加しました。"):
        assert fish_bot.without_write_claims((f"这个字是⿱宜小。R+0322 已更新。{more}",), set(), seen_codes={"R+0322"}, context_codes=set()) == ()
    assert fish_bot.without_write_claims(("R+0322 已更新。",), set(), seen_codes={"R+0322"}, context_codes=set()) == ()
    assert fish_bot.without_write_claims(("见 R+9999，结构相同。",), set(), seen_codes={"R+0322"}, context_codes=set()) == ()


@pytest.mark.parametrize("say, kept", [
    ("老師，這個字是 ⿱宜小，上面的「宜」很清楚。R+0322 已更新。", True), ("老師，R+0322 已更新。", False)])
def test_a_turn_keeps_the_answer_without_the_claim(tmp_path, say, kept):
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=act(say))
    bot.lookup = fish_bot.Lookup(None, None, store, owner="mkpoli", matrix=matrix)
    bot.lookup.chat_codes = {"R+0322"}
    talk_to(bot, "大肥魚 R+0322 這個字的ids應該是什麼", "$s")
    said = "\n".join(sent_texts(matrix))
    assert ("⿱宜小" in said) is kept and "已更新" not in said and "對不上" not in said


def test_a_low_reading_stays_when_the_second_reader_fails(tmp_path, monkeypatch):
    lookup, _ = reader(tmp_path, monkeypatch, first=reading(confidence=0.4), second=fish_bot.MatrixError("timed out"))
    got = lookup.run("han2ids_read", {"source": MXC})
    assert got["readings"][0]["ids"] == "⿱宜小" and got["readers_away"] == ["second reader"]


def test_the_reading_is_offered_with_the_second_reader_alone(tmp_path):
    _, _, store = make_bot(tmp_path)
    lookup = fish_bot.Lookup(None, None, store, owner="mkpoli", codex_vision_url="http://127.0.0.1:2")
    assert any(spec["name"] == "han2ids_read" for spec in lookup.specs())


@pytest.mark.parametrize("say", ["R+0322 已更新。老师您好。", "R+0322 已更新，结构是⿱宜小。其他部分没把握的就不报了。"])
def test_what_is_left_has_to_be_an_answer(say):
    assert fish_bot.without_write_claims((say,), set(), seen_codes={"R+0322"}, context_codes=set()) == ()
