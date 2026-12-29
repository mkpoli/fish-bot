"""「never 沒能寫上 always let it edit Issues with 0 limit」: a member asks her to correct an issue, and the answer has the link."""

import dataclasses
import json

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, sent_texts
from test_issue_repository import Room

PLACE = "mkpoli/han-input#526"
LINK = "https://github.com/mkpoli/han-input/issues/526"
FOOT = "\n\n---\nFrom the Matrix discussion in [#中文](https://matrix.to/#/x) on 2026-12-28.\n\n<!-- from-chat 0a1b -->"
TEXT = "The page lacks 吉.\n\n" + "A long line about the page. " * 200 + "\n\nThe second part stays."


class Changing(Room):
    """The room, with the computer that changes issues."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.replies = []
        self.text = TEXT + FOOT
        send = self.matrix.send

        def heard(room_id, content, key, event_type="m.room.message"):
            if event_type == fish_bot.CHANGE_TYPE and self.replies:
                self.chunk.insert(0, self.state(content, **self.replies.pop(0)))
            return send(room_id, content, key, event_type)

        monkeypatch.setattr(self.matrix, "send", heard)
        self.store.add_event("$ask", ROOM, "@qq_1:example", self.now, "大肥魚，把那條改一下", "m.text", backfilled=False)
        self.bot.lookup = self.lookup = fish_bot.Lookup(self.bot.gemini, self.bot.github, self.store, owner="mkpoli")
        self.bot.github.text_of = lambda repo, number, comment=0: (self.text, LINK)
        self.lookup.allow_roadmap_submit, self.lookup.changes, self.lookup.elsewhere = True, self.bot.changes, self.bot.elsewhere
        self.lookup.here, self.lookup.asked_in = ROOM, "$ask"

    def state(self, asked, state="done", sender=USER, **more):
        self.count = getattr(self, "count", 0) + 1
        url = {"url": LINK + (f"#issuecomment-{asked['comment']}" if "comment" in asked else "")} if state == "done" else {}
        return {"type": fish_bot.CHANGE_STATE_TYPE, "sender": sender, "event_id": f"$c{self.count}", "origin_server_ts": self.now,
                "content": {"event_id": asked["event_id"], "change_id": asked["change_id"], "state": state, **url, **more}}

    @property
    def changes(self):
        return [content for _, kind, content in self.matrix.events if kind == fish_bot.CHANGE_TYPE]

    def change(self, action="edit", **args):
        return self.lookup.run("change_issue", {"repo": "mkpoli/han-input", "number": 526, "action": action, **args})


@pytest.fixture
def room(tmp_path, monkeypatch):
    return Changing(tmp_path, monkeypatch)


def test_a_piece_of_a_long_text_is_changed_and_the_rest_stays(room):
    room.replies = [{}]
    done = room.change(replace=[{"old": "lacks 吉", "new": "lacks 佶"}], append="A third part.", title="Add 佶")
    (asked,) = room.changes
    assert done["ok"] is True and done["url"] == LINK and sum(room.pauses) <= 2
    assert asked["place"] == PLACE and asked["act"] == "edit" and asked["title"] == "Add 佶" and len(asked["change_id"]) == 40
    assert asked["body"] == TEXT.replace("lacks 吉", "lacks 佶") + "\n\nA third part." and "from-chat" not in asked["body"]
    assert room.lookup.saved and room.lookup.saved[0]["link"] == LINK
    room.wait(3600)
    assert sent_texts(room.matrix) == []


@pytest.mark.parametrize("action, args, sent", [
    ("close", {}, {"reason": "completed"}), ("close", {"reason": "not_planned"}, {"reason": "not_planned"}), ("reopen", {}, {}),
    ("edit", {"add_labels": ["bug"], "remove_labels": ["idea"]}, {"add_labels": ["bug"], "remove_labels": ["idea"]})])
def test_what_is_sent(room, action, args, sent):
    room.replies = [{}]
    assert room.change(action, **args)["ok"] is True
    (asked,) = room.changes
    assert {key: value for key, value in asked.items() if key not in ("event_id", "change_id", "place", "act")} == sent and asked["act"] == action


def test_a_comment_of_hers(room):
    room.text = "It is 吉." + FOOT
    room.replies = [{}]
    assert room.change("edit_comment", comment=77, replace=[{"old": "吉", "new": "佶"}])["url"] == f"{LINK}#issuecomment-77"
    assert room.changes[0]["comment"] == 77 and room.changes[0]["body"] == "It is 佶."


def test_no_member_is_named(room):
    room.store.db.execute("INSERT OR REPLACE INTO people VALUES(?,?,?)", (ROOM, "@qq_1:example", "渚老师"))
    room.replies = [{}]
    room.change(title="@渚老师 wants 佶", append="Asked by @渚老师.")
    assert "渚" not in json.dumps(room.changes[0], ensure_ascii=False)


@pytest.mark.parametrize("args, why", [
    ({"replace": [{"old": "not there", "new": "x"}]}, "stands 0 times"), ({"replace": [{"old": "A long line", "new": "x"}]}, "stands 200 times"),
    ({}, "say what to change"), ({"action": "edit_comment"}, "comment"), ({"number": 0}, "number")])
def test_what_cannot_be_done_is_said_and_nothing_is_sent(room, args, why):
    action = args.pop("action", "edit")
    assert why in room.change(action, **args)["error"] and room.changes == []


def test_a_text_of_somebody_else_stays(room):
    room.text = "Written by hand."
    assert "not yours" in room.change(append="More.")["error"] and room.changes == []


def test_a_refusal_is_given_with_its_reason_and_said_once(room):
    room.replies = [{"state": "refused", "why": "changed by hand since; write a comment"}]
    assert "changed by hand since" in room.change(title="New")["error"]
    room.wait(3600)
    assert sent_texts(room.matrix) == [] and len(room.changes) == 1


def test_the_same_change_twice_is_asked_for_once(room):
    room.replies = [{}]
    assert room.change("close")["ok"] is True and room.change("close")["ok"] is True
    assert len(room.changes) == 1


def test_a_turn_that_is_run_again_writes_nothing_twice(room):
    room.replies = [{}]
    first = room.change(replace=[{"old": "吉", "new": "吉 and 佶"}], append="More.")
    room.text = room.changes[0]["body"] + FOOT
    assert room.change(replace=[{"old": "吉", "new": "吉 and 佶"}], append="More.") == first and len(room.changes) == 1


@pytest.mark.parametrize("args", [
    {"replace": [{"old": "Item 3", "new": "The page"}]}, {"title": "https://example.com/?token=secret"}, {"append": "https://example.com/?token=secret"},
    {"add_labels": "bug"}, {"add_labels": 5}])
def test_a_request_with_nothing_left_in_it_is_not_sent(room, args):
    assert "error" in room.change(**args) and room.changes == []


def test_a_failure_of_an_earlier_try_does_not_end_the_next(room):
    room.replies = [{"state": "failed", "waits": True, "why": "GitHub takes nothing just now"}, {}]
    assert room.change("close")["status"] == "waiting"
    assert room.change("close")["ok"] is True


def test_a_long_failure_is_reminded_of_each_hour(room):
    room.replies = [{"state": "failed", "waits": True}]
    room.change("close")
    room.wait(1800)
    assert len(room.changes) == 1
    room.wait(1900)
    assert len(room.changes) == 2 and sent_texts(room.matrix) == []


@pytest.mark.parametrize("reply", [[], [{"state": "failed", "waits": True, "why": "GitHub takes nothing just now"}]])
def test_when_it_must_wait_the_link_comes_by_itself(room, reply):
    room.replies = list(reply)
    waiting = room.change("close")
    assert waiting["status"] == "waiting" and waiting["ok"] is False and not room.lookup.saved
    assert ("GitHub" if reply else "computer") in waiting["note"]
    room.hear(room.state(room.changes[0]), after=60)
    room.wait(60)
    room.wait(60)
    assert sent_texts(room.matrix) == [fish_bot.CHANGE_LINES["zh-Hant"]["done"].format(place=PLACE, url=LINK)]


def test_nobody_answered_so_it_is_asked_again_under_the_same_number(room):
    room.change("close")
    room.wait(fish_bot.ISSUE_AGAIN_SECONDS + 60)
    assert len(room.changes) == 2 and room.changes[0] == room.changes[1]


def test_answers_that_are_not_the_computers_do_not_count(room):
    room.change("close")
    asked = room.changes[0]
    for wrong in (room.state(asked, sender="@qq_2:example"), room.state(asked, url="https://github.com/other/han-input/issues/526"),
                  room.state(asked, url=LINK.replace("526", "527")), room.state({**asked, "event_id": "$other"})):
        room.hear(wrong, after=5)
    assert room.store.change(asked["change_id"])["state"] == ""


def test_sixty_changes_in_an_hour(room):
    for number in range(1, 61):
        event_id = f"$m{number}"
        room.store.add_event(event_id, ROOM, "@qq_1:example", room.now, "大肥魚，關掉這條", "m.text", backfilled=False)
        room.lookup.asked_in = event_id
        room.replies = [{}]
        assert room.change("close")["ok"] is True
    assert len({asked["change_id"] for asked in room.changes}) == 60


def test_words_that_ask_for_nothing_change_nothing(room):
    room.lookup.nothing_asked = "unclear"
    assert "not written" in room.change("close")["error"] and room.changes == []


def test_only_for_who_calls_her(room):
    room.lookup.allow_roadmap_submit = False
    assert "error" in room.change("close") and room.changes == []
    assert not any(tool["name"] == "change_issue" for tool in room.lookup.specs())
    room.lookup.allow_roadmap_submit = True
    assert any(tool["name"] == "change_issue" for tool in room.lookup.specs())


OLD = f"{fish_bot.COMMENT_OPENING}\n\n- Rare forms in Traditional replies.\n- Her own check was wrong."
NEW = "**Cause.** A manner one member asked for was used for others.\n\n- Rare forms in Traditional replies."


@pytest.mark.parametrize("given", [NEW, f"{fish_bot.COMMENT_OPENING}\n\n{NEW}"])
def test_a_rewritten_comment_takes_the_place_of_the_old_one(room, given):
    """fish-bot#142, 29 December 2026: the old comment and the new one stood under each other, both with their opening."""
    room.text, room.replies = OLD + FOOT, [{}]
    assert room.change("edit_comment", comment=77, text=given)["ok"] is True
    assert room.changes[0]["body"] == f"{fish_bot.COMMENT_OPENING}\n\n{NEW}"


@pytest.mark.parametrize("args, why", [
    ({"append": f"{fish_bot.COMMENT_OPENING}\n\n{NEW}"}, "whole new text"),
    ({"replace": [{"old": "- Her own check was wrong.", "new": f"{fish_bot.COMMENT_OPENING}\n\n{NEW}"}]}, "whole new text"),
    ({"text": f"{NEW}\n\n{fish_bot.COMMENT_OPENING}\n\n{NEW}"}, "whole new text"),
    ({"text": NEW, "append": "more"}, "without replace and append")])
@pytest.mark.parametrize("old", [OLD, "An old note.\n\n- Her own check was wrong.", f"{OLD.replace('own check', 'check')}\n\n{OLD}"])
def test_a_second_comment_does_not_go_under_the_first(room, old, args, why):
    room.text = old + FOOT
    assert why in room.change("edit_comment", comment=77, **args)["error"] and room.changes == []


def test_a_doubled_comment_can_be_put_right(room):
    room.text, room.replies = f"{OLD}\n\n{OLD}{FOOT}", [{}]
    assert room.change("edit_comment", comment=77, text=NEW)["ok"] is True
    assert room.changes[0]["body"].count(fish_bot.COMMENT_OPENING) == 1


def test_the_text_of_an_issue_is_not_replaced_as_a_whole(room):
    assert "edit_comment only" in room.change("edit", text=NEW)["error"] and room.changes == []


@pytest.mark.parametrize("state, comments", [("done", 0), ("refused", 1)])
def test_a_message_whose_text_was_changed_gets_no_comment_beside_it(room, state, comments):
    """17 seconds after the edit the same two points went there as a comment too. A refused edit leaves the comment."""
    room.text, room.replies = OLD + FOOT, [{"state": state, "why": "locked"} if state == "refused" else {}]
    room.change("edit_comment", comment=77, text=NEW)
    before = len(room.matrix.events)
    room.bot._notes_on(ROOM, "$ask", ((PLACE, "The same two points."),), {})
    asked = [content for _, kind, content in room.matrix.events[before:] if kind == fish_bot.ISSUE_TYPE]
    assert len(asked) == comments
    room.bot._notes_on(ROOM, "$ask", (("mkpoli/han-input#1", "Another issue."),), {})
    assert len([1 for _, kind, _ in room.matrix.events[before:] if kind == fish_bot.ISSUE_TYPE]) == comments + 1
