"""Work a member asked for is never put off by a count per hour; what a site asks to wait goes on by itself."""
import io
import urllib.error

import pytest

import fish_bot
from test_han_input import han  # noqa: F401
from test_request_jobs import SAVED, failing, listed, room  # noqa: F401


@pytest.fixture
def slept(monkeypatch):
    pauses = []
    monkeypatch.setattr(fish_bot.time, "sleep", pauses.append)
    return pauses


def answers(monkeypatch, *codes):
    left = list(codes)

    def urlopen(request, timeout=None):
        code = left.pop(0) if len(left) > 1 else left[0]
        if code != 200:
            raise urllib.error.HTTPError(request.full_url, code, "Too Many Requests", {}, io.BytesIO(b""))
        reply = io.BytesIO(b'{"rev": 7, "result": {"content": [{"text": "{}"}]}}')
        reply.status, reply.headers = 200, {}
        return reply

    monkeypatch.setattr(fish_bot.urllib.request, "urlopen", urlopen)


def test_a_site_that_asks_for_a_pause_is_asked_again(monkeypatch, slept):
    answers(monkeypatch, 429, 429, 200)
    site = fish_bot.HanInput("https://han.example", "tok")
    assert site.publish("taboo", "a", 1, {}) == {"ok": True, "revision": 7}
    answers(monkeypatch, 429, 200)
    assert fish_bot.Compendium("https://rare.example/mcp", None).call("add_record", {}) == {"result": {}}
    assert slept == [10.0, 25.0, 10.0]


def test_a_long_pause_is_told_to_the_model_as_a_pause(monkeypatch, slept, tmp_path):
    answers(monkeypatch, 429)
    lookup = fish_bot.Lookup(None, None, fish_bot.Store(tmp_path / "chat.sqlite3"), owner="mkpoli", memory=False)
    for write in (lambda *_: fish_bot.HanInput("https://han.example", "tok").publish("taboo", "a", 1, {}),
                  lambda *_: fish_bot._roadmap_delete("https://glyphatlas.example", "/x", "tok"),
                  lambda *_: fish_bot.Compendium("https://rare.example/mcp", None).call("add_record", {})):
        lookup.paused = False
        monkeypatch.setattr(lookup, "_run", write)
        assert lookup.run("set_han_radical", {}) == {"error": fish_bot.PAUSED_NOTE}
        assert lookup.paused


def test_a_reading_does_not_hold_the_bot_up(monkeypatch, slept):
    answers(monkeypatch, 429)
    with pytest.raises(fish_bot.PausedError):
        fish_bot.Compendium("https://rare.example/mcp", None).tools()
    assert slept == []


def test_a_job_that_was_asked_to_wait_goes_on_by_itself(room, monkeypatch):  # noqa: F811
    here = room(([], listed("甲")), *(failing("這個小時的次數到上限") for _ in range(6)), (["甲"], SAVED))
    paused = [True] * 6 + [False]
    act = here.model.act

    def turn(*args, lookup=None, **kwargs):
        if kwargs.get("room_facts", {}).get("this_job"):
            lookup.paused = paused.pop(0)
        return act(*args, lookup=lookup, **kwargs)

    here.call()
    monkeypatch.setattr(here.model, "act", turn)
    for _ in range(7):
        here.clock += 400_000
        here.bot.run_jobs()
    assert here.states() == ["done"] and here.titles == ["甲"]
    assert len(here.said) == 1, "nothing is said while it waits"
    here.go_on()
    assert here.said[-1].startswith("做好了：甲") and "1. " not in here.said[-1]


def test_a_pause_holds_every_job_and_ends_after_two_days(room, monkeypatch):  # noqa: F811
    here = room(([], listed("甲", "乙")), *(failing("這個小時的次數到上限") for _ in range(12)))
    act = here.model.act
    tried = []

    def turn(*args, lookup=None, **kwargs):
        if job := kwargs.get("room_facts", {}).get("this_job"):
            lookup.paused = True
            tried.append(job)
        return act(*args, lookup=lookup, **kwargs)

    here.call()
    monkeypatch.setattr(here.model, "act", turn)
    here.clock += 400_000
    here.bot.run_jobs()
    here.bot.run_jobs()
    assert len(tried) == 1 and here.states() == ["waiting", "waiting"]
    for _ in range(9):
        here.clock += fish_bot.JOB_PAUSED_FOR * 1000 + 1
        here.bot.run_jobs()
    assert set(here.states()) == {"failed"}


def test_a_message_that_leads_to_two_hundred_changes_is_stopped(han, caplog):  # noqa: F811
    han.asked_in = "$ask"
    for number in range(fish_bot.EDITS_PER_MESSAGE):
        assert han.run("set_han_radical", {"parent": number % 214 + 1, "glyph": "尾", "split": True, "requested_by": "A"}).get("ok") is True
    stopped = han.run("set_han_radical", {"parent": 9, "glyph": "尾", "split": True, "requested_by": "A"})
    assert "stopped" in stopped["error"] and "$ask led to 200 changes" in caplog.text
    han.asked_in = "$next"
    assert han.run("set_han_radical", {"parent": 9, "glyph": "尻", "split": True, "requested_by": "A"})["ok"] is True
