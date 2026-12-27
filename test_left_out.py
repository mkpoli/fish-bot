"""27 December, 21:03 and 21:05: two members marked lines 「（鱼不用看这条）」, and one of the lines was passed on."""

import pytest

import fish_bot
from test_fish_bot import ROOM, event
from test_handover import OTHER, Talk
from test_relay_replies import called


@pytest.fixture
def room(tmp_path, monkeypatch):
    room = Talk(tmp_path, monkeypatch)
    room.now = 1_798_160_400_000  # 10:00 in Japan.
    room.member("《如西記》的字表", "$old")
    room.agent("查好了", "$post", "$old")
    called(room.bot).clear()
    return room


def kept(room):
    return {row[0] for row in room.store.db.execute("SELECT event_id FROM events")}


@pytest.mark.parametrize("line, out", [
    ("还行（鱼不用看这条）", True), ("（鱼不用看这条）就因为这个我以前还被批评了一餐[大哭]", True), ("(魚別看)", True), ("鱼不用看这条", True), ("大肥魚不用回。", True),
    ("我说了鱼不用看这条，但鱼还是在传递，加issue到fish-bot，错误报告", False), ("> （鱼不用看这条）\n\n為什麼魚不看？", False),
    ("鱼，不用看这条，看下一条", False), ("（魚字旁不用看）", False), ("魚，看看這條", False)])
def test_which_lines_are_left_alone(line, out):
    assert fish_bot.left_out(line) is out


def test_such_a_line_is_not_kept_answered_or_passed_on(room):
    before = len(room.matrix.events)
    room.member("（鱼不用看这条）就因为这个我以前还被批评了一餐", "$a", to="$post")
    room.member("大肥魚，今天好冷（魚不用看）", "$b")
    room.wait(3600)
    assert called(room.bot) == [] and room.said == [] and len(room.matrix.events) == before
    assert not kept(room) & {"$a", "$b"} and room.store.outcome("$a")[0] == "left-out"


def test_its_picture_goes_with_it_and_a_later_one_does_not(room):
    room.picture("$before", after=20)
    room.member("还行（鱼不用看这条）", "$a", after=1)
    room.picture("$with", after=1)
    room.picture("$others", after=1, sender=OTHER)
    room.member("這是新的", "$new", after=5)
    room.picture("$later", after=1)
    assert kept(room) >= {"$others", "$new", "$later"} and not kept(room) & {"$before", "$a", "$with"}


def test_reading_the_room_again_does_not_bring_it_back(room):
    room.member("还行（鱼不用看这条）", "$a")
    room.picture("$with", after=1)
    for event_id, more in (("$with", {"msgtype": "m.image", "url": "mxc://example/with"}), ("$a", {})):
        room.bot.ingest(ROOM, event("还行（鱼不用看这条）" if event_id == "$a" else "image.jpg", event_id=event_id, **more), backfilled=True)
    assert not kept(room) & {"$a", "$with"}
