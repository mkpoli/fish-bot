"""「16:20 的进度」, and the member of the Chinese room had to ask whether that was Japan time."""

import datetime
import json

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, FakeGemini, act, sent_texts, talk_to
from test_job_progress import Room
from test_known_issue import issue_room

AT = int(datetime.datetime(2027, 1, 2, 16, 20, tzinfo=fish_bot.JST).timestamp() * 1000)


@pytest.mark.parametrize("name, zone", [
    ("中文", fish_bot.BEIJING), ("開發", fish_bot.BEIJING), ("歡迎 · Welcome", fish_bot.JST), ("日本語", fish_bot.JST), ("한국어", fish_bot.JST), ("English", fish_bot.JST), ("", fish_bot.JST)])
def test_the_zone_of_a_room(name, zone):
    assert fish_bot.zone_of_room(name) is zone


def test_a_time_is_shown_in_the_zone_of_the_turn():
    assert fish_bot.stamp(AT) == "2027-01-02 16:20"
    token = fish_bot.ROOM_ZONE.set(fish_bot.BEIJING)
    try:
        assert fish_bot.stamp(AT) == "2027-01-02 15:20" and fish_bot.stamp(AT, fish_bot.JST) == "2027-01-02 16:20"
        payload = json.loads(fish_bot.format_chat("中文", "", [], {}, task="called", trigger=None, bot_user_id=USER))
        assert "Beijing time" in payload["time_zone"]
    finally:
        fish_bot.ROOM_ZONE.reset(token)


@pytest.mark.parametrize("name, zone", [("中文", fish_bot.BEIJING), ("English", fish_bot.JST)])
def test_a_turn_runs_in_the_zone_of_its_room(tmp_path, monkeypatch, name, zone):
    bot, _, store, _ = issue_room(tmp_path, desk=None, act_value=act("好"))
    store.set_room(ROOM, name, "")
    seen = []
    plain = FakeGemini.act
    monkeypatch.setattr(FakeGemini, "act", lambda *args, **kwargs: seen.append(fish_bot.ROOM_ZONE.get()) or plain(*args, **kwargs))
    talk_to(bot, "大肥魚 在嗎", "$z")
    assert seen and set(seen) == {zone} and fish_bot.ROOM_ZONE.get() is fish_bot.JST


@pytest.mark.parametrize("text, request_, zone, fault", [
    ("16:20 的进度是逐格切图。", "进度呢", fish_bot.JST, True), ("日本時間 16:20 的進度是逐格切圖。", "進度呢", fish_bot.JST, False),
    ("The last note is from 16:20.", "how far is it", fish_bot.JST, True), ("The last note is from 16:20 JST.", "how far is it", fish_bot.JST, False),
    ("마지막 기록은 16:20이에요.", "어디까지?", fish_bot.JST, True), ("15:20 的进度是逐格切图。", "进度呢", fish_bot.BEIJING, False),
    ("日本时间 16:20 的进度。", "进度呢", fish_bot.BEIJING, True), ("日本时间是 16:20，北京时间 15:20。", "还是日本时间？", fish_bot.BEIJING, False),
    ("You wrote that at 16:20.", "I wrote at 16:20", fish_bot.JST, False), ("The picture is 16:9.", "", fish_bot.JST, False),
    ("16:20 JSTです。", "", fish_bot.JST, False), ("16:20 JST입니다.", "", fish_bot.JST, False), ("現在は16:20（日本標準時）です。", "", fish_bot.JST, False),
    ("北京时间15:20，日本时间16:20。", "现在几点？", fish_bot.BEIJING, False), ("The clip lasts 02:30.", "", fish_bot.JST, False),
    ("The aspect ratio is 16:10.", "", fish_bot.JST, False),
    ("「16:20」 is what it says.", "", fish_bot.JST, False), ("https://example.org/16:20", "", fish_bot.JST, False)])
def test_a_time_without_its_zone_goes_back(text, request_, zone, fault):
    assert bool(fish_bot.zone_fault(text, request_, zone)) is fault


def test_a_line_of_the_program_names_the_zone():
    assert fish_bot.zoned_stamp(AT, "zh-Hans", fish_bot.BEIJING) == "北京时间 2027-01-02 15:20"
    assert fish_bot.zoned_stamp(AT, "ko", fish_bot.JST) == "일본 시간 2027-01-02 16:20"
    assert fish_bot.zoned_stamp(AT, "fr", fish_bot.JST) == "JST 2027-01-02 16:20"


def test_progress_in_the_chinese_room_is_told_in_beijing_time(tmp_path, monkeypatch):
    room = Room(tmp_path, monkeypatch)
    room.store.set_room(ROOM, "中文", "")
    room.board({"line": "", "at": 0})
    room.ask("進度呢")
    room.bot.lookup.progress.hear(ROOM, room.event("answered", line="正在逐格切圖", at=AT, job_state="running"))
    room.bot.tell_progress()
    assert "北京時間 2027-01-02 15:20" in sent_texts(room.matrix)[-1]


def test_a_day_around_midnight_is_that_of_the_turn():
    late = int(datetime.datetime(2027, 1, 2, 0, 30, tzinfo=fish_bot.JST).timestamp() * 1000)
    assert fish_bot.local_day(late) == "2027-01-02" and fish_bot.local_day(late, fish_bot.BEIJING) == "2027-01-01"


def test_what_is_kept_or_goes_to_github_says_its_zone():
    call = fish_bot.Call("mention", "")
    issue = json.loads(fish_bot.format_context("中文", "", [], {}, call, [], allowed_repos=()))
    kept = json.loads(fish_bot.format_memory("中文", [], {}, [], bot_user_id=USER)[0])
    assert "JST" in issue["time_zone"] and "JST" in kept["time_zone"]
