"""29 December 2026 to 1 January 2027: further wishes went as comments on issues that were closed by a pull request hours later,
and nobody made them (⿰亞十 on han-input#756, 《科學單位》 on #766, the dialect scans on #820)."""

import dataclasses

import pytest

import fish_bot
from test_fish_bot import decision, sent_texts
from test_job_progress import Hub, room  # noqa: F401
from test_one_issue import HAN, ROOM, TITLES, night, settle, wish  # noqa: F401

FOLLOWS = f"Follows on {HAN}#598, which can be closed without this."


@pytest.mark.parametrize("quiet, mode", [(False, "auto"), (True, "noticed")])
def test_a_further_item_gets_its_own_issue(night, quiet, mode):
    night.line("元朝怎麼也沒", "$yuan")
    night.desk("$yuan", wish(TITLES[600], further="own", extends=f"{HAN}#598"), quiet=quiet, mode=mode)
    (asked,) = night.asked
    assert asked["repo"] == HAN and FOLLOWS in asked["body"] and asked["title"] == TITLES[600]


def test_a_title_of_the_same_series_is_no_duplicate(night):
    """Two kinds of are differ by a word, and so do their titles."""
    title = "Add pre-Qin (兩周、春秋、戰國、徐) entries to the 避諱表"
    assert fish_bot.similar_title(title, TITLES[599])
    night.line("徐國呢", "$xu")
    night.desk("$xu", wish(title, further="own", extends=f"{HAN}#599"))
    assert night.places == [HAN]


def test_the_same_title_is_still_one():
    known = [fish_bot.IssueRef(12, "Add a dark theme", (), "https://github.com/a/b/issues/12")]
    assert fish_bot.find_duplicate("Add a dark theme.", known, further=True) and not fish_bot.find_duplicate("Add a dark blue theme", known, further=True)


def test_a_further_item_of_her_own_repository(night):
    night.bot.github.issues = [fish_bot.IssueRef(12, "Read poems aloud", (), "https://github.com/a/b/issues/12")]
    night.line("大肥魚也要會唱歌", "$sing")
    night.desk("$sing", dataclasses.replace(decision(title="Sing songs", duplicate_of=12), further="own"))
    (made,) = night.bot.github.created
    assert made[0] == "Sing songs" and "#12, which can be closed without this." in made[1]


def test_who_wants_one_issue_keeps_it_and_it_is_to_stay_open(night):
    night.line("和598合併", "$merge", "$link599")
    settle(night, "$merge")
    night.line("元朝怎麼也沒", "$yuan", "$link599")
    night.desk("$yuan", wish(TITLES[600], further="own", extends=f"{HAN}#598"))
    assert night.places == [f"{HAN}#598"] * 2
    assert night.asked[1]["body"].count(fish_bot.FURTHER_MARK) == 1 and "Yuan dynasty" in night.asked[1]["body"] and "Follows on" not in night.asked[1]["body"]


@pytest.mark.parametrize("further, marked", [("", False), ("here", True), ("own", True)])
def test_a_detail_is_a_plain_comment(night, further, marked):
    night.line("元朝怎麼也沒", "$yuan")
    night.desk("$yuan", dataclasses.replace(decision(open=False, reply=""), extends=f"{HAN}#598", comment="Yuan is missing too.", further=further))
    (asked,) = night.asked
    assert asked["repo"] == f"{HAN}#598" and (fish_bot.FURTHER_MARK in asked["body"]) is marked


def test_the_desk_says_what_it_is():
    raw = '{"open": true, "confidence": 1, "title": "T", "body": "B", "reply": "r", "further": "%s", "extends": "a/b#1"}'
    assert fish_bot.parse_decision(raw % "own", [], places=["a/b#1"]).further == "own"
    assert fish_bot.parse_decision(raw % "yes", [], places=["a/b#1"]).further == ""


def test_closed_is_not_done_for_what_was_asked_later(room):
    later = {"author": "", "written": "2026-12-28 08:00", "body": f"{fish_bot.COMMENT_OPENING}\n\n⿰亞十 is missing too."}
    closing = {"author": "", "written": "2026-12-28 09:38", "body": f"{fish_bot.CLOSING_MARK}\n{fish_bot.COMMENT_OPENING}\n\nDone, as a member says."}
    room.lookup.github = Hub(comments=[later, closing])
    done = room.ask(ref="a/b#98")
    assert done["asked_later"] == ["⿰亞十 is missing too."] and "never call such a wish done" in done["asked_later_note"]
    room.lookup.github = Hub()
    assert "asked_later" not in room.ask(ref="a/b#98")


def test_a_further_item_does_not_vanish_behind_one_under_way(night):
    night.answers = []
    night.line("兩周呢", "$zhou2")
    night.desk("$zhou2", wish("Add pre-Qin (兩周、春秋) entries to the 避諱表", further="own", extends=f"{HAN}#598"))
    night.line("徐國呢", "$xu")
    night.desk("$xu", wish("Add pre-Qin (兩周、春秋、徐) entries to the 避諱表", body="Add Xu entries.", further="own", extends=f"{HAN}#598"))
    assert [asked["repo"] for asked in night.asked if "Xu entries" in asked["body"]] == [HAN]


def test_the_same_title_in_the_other_repository_is_found(night):
    night.bot.github.others[HAN].append((600, TITLES[600]))
    night.line("元朝怎麼也沒", "$yuan")
    night.desk("$yuan", wish(TITLES[600], further="own", extends=f"{HAN}#598"))
    assert night.places == [f"{HAN}#600"] and "Follows on" not in night.asked[0]["body"]


def test_a_later_wish_for_one_issue_counts_for_what_waited(night):
    night.line("元朝怎麼也沒", "$yuan")
    found = night.bot._followed(wish(TITLES[600], further="own", extends=f"{HAN}#598"), fish_bot.Call("auto", "", "@a:example"))
    night.line("不要新開，和598合併", "$merge", "$link599")
    assert night.bot._on_the_one_issue(ROOM, "$merge", found, {}, wish="$merge")
    assert night.places == [f"{HAN}#598"] and "Yuan dynasty" in night.asked[0]["body"] and "Follows on" not in night.asked[0]["body"]
