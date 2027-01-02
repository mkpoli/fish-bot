"""A list of jobs names each record once, under its own number, and says what was done to it."""
import json

import pytest

import fish_bot
from test_fish_bot import ROOM, no_network  # noqa: F401
from test_request_jobs import Turns, listed, room, said  # noqa: F401

RARE = "https://rare.glyphatlas.org/zh-Hant/"


def wrote(tool, record, sighting=None, *, code="", **args):
    """A write to 珍字集覽 as it is kept, in both shapes of the answer that the tools give."""
    answer = {"record": {"id": 1, "code": code or record, "url": f"https://rare.glyphatlas.org/{code or record}"}, **({"sighting": sighting} if sighting else {})}
    if tool == "add_record":
        answer = {"id": 2, "code": code, "url": f"https://rare.glyphatlas.org/{code}"}
    if tool == "edit_sighting":
        answer = json.dumps(answer) + "\nBelow is each place you marked"
    given = {**({} if tool == "add_record" else {"record": record}), **({"sighting": sighting} if sighting and tool != "add_sighting" else {}), **args}
    return fish_bot._saved_entry(f"rare_{tool}", given, {"result": answer})


# The writes of 2 January 2027, 21:17: a picture was put back, moved into a record of its own, and taken down again.
LOGGED = [
    wrote("restore_revision", "R+2028", 12088, put_back=True),
    wrote("add_record", "", code="R+272D", ids=["⿰饣旋"], related=[{"basis": "與 R+2028 ⿰飠旋 為繁簡偏旁之別"}], sightings=[{"from_sighting": 12088}]),
    wrote("remove_sighting", "R+2028", 12088),
    wrote("edit_sighting", "R+272D", 12089),
]


class Saving(Turns):
    def __init__(self, before, *turns):
        super().__init__(*turns)
        self.before = [before, [wrote("edit_sighting", "R+272D", 12089)]]

    def act(self, *args, lookup=None, **more):
        lookup.saved += self.before.pop(0) if self.before else []
        return super().act(*args, lookup=lookup, **more)


def test_the_logged_list_says_once_what_was_done(room):  # noqa: F811
    here = room(model=Saving(LOGGED, ([], listed("修正 R+272D 紅框")), ([], said(job_state="saved"))))
    here.call()
    first, *names = here.said[0].removesuffix(" 🐳").splitlines()
    assert "一共 2 件" in first and names == ["1. R+272D：已新增条目", "2. 修正 R+272D 紅框"]
    here.go_on(2)
    assert here.said[-1].removesuffix(" 🐳").splitlines() == ["2 件都做完了 🐳", f"1. R+272D：已新增条目 {RARE}R+272D", f"2. 修正 R+272D 紅框 {RARE}R+272D"]


def test_a_new_record_goes_by_its_own_number():
    assert LOGGED[1]["title"] == "R+272D" and LOGGED[1]["link"] == RARE + "R+272D"


@pytest.mark.parametrize("saved, told", [
    ([wrote("add_sighting", "R+2028", 7), wrote("edit_sighting", "R+2028", 7), wrote("remove_sighting", "R+2028", 7)], []),
    ([wrote("add_sighting", "R+2028", 7), wrote("remove_sighting", "R+2028", 8)], [["add_sighting", "remove_sighting"]]),
    ([wrote("remove_sighting", "R+2028", 7), wrote("edit_sighting", "R+2028", 8), wrote("restore_revision", "R+2028", 7, put_back=True)], [["edit_sighting"]]),
    # What an edit changed on other records stays.
    ([wrote("restore_revision", "R+2028", 7, put_back=True), wrote("edit_sighting", "R+2028", 7, sync_linked=True), wrote("remove_sighting", "R+2028", 7)], [["edit_sighting"]]),
    ([wrote("remove_sighting", "R+2028", 7), wrote("restore_revision", "R+2028", 7, put_back=True), wrote("remove_sighting", "R+2028", 7)], [["remove_sighting"]]),
    ([wrote("add_sighting", "R+2028", 7), wrote("remove_sighting", "R+2028", 7), wrote("restore_revision", "R+2028", 7, put_back=True)], [["add_sighting"]]),
    # An edit taken back is no piece of evidence put up, so its removal is told.
    ([wrote("restore_revision", "R+2028", 7), wrote("remove_sighting", "R+2028", 7)], [["restore_revision", "remove_sighting"]]),
    ([wrote("edit_record", "R+2028"), wrote("edit_record", "R+2029"), wrote("edit_record", "R+2028")], [["edit_record", "edit_record"], ["edit_record"]]),
])
def test_writes_on_one_record_are_one_job_without_what_cancels_out(saved, told):
    assert [[entry["tool"].removeprefix("rare_") for entry in entries] for entries in fish_bot._by_record(saved)] == told


@pytest.mark.parametrize("lang", list(fish_bot.JOB_LINES))
def test_every_language_says_what_was_done(lang):
    words = fish_bot.DEED_LINES[lang]
    assert set(words) == set(fish_bot.DEED_LINES["en"])
    rows = [{"number": 1, "name": "R+2028", "task": "", "state": "done", "reason": "",
             "saved": json.dumps([wrote("add_sighting", "R+2028", 7), wrote("add_sighting", "R+2028", 8), wrote("merge_records", "R+2028")])}]
    out = fish_bot.job_report(rows, lang)
    assert out.count("R+2028") == 2 and out.count(words["add_sighting"]) == 1 and words[""] in out


def test_writes_elsewhere_stay_jobs_of_their_own():
    saved = [fish_bot._saved_entry("submit_roadmap_iiif", {"title": title, "url": "https://example.org/a"}, {"ok": True, "item": {"id": 1}}) for title in ("甲", "甲")]
    assert fish_bot._by_record(saved) == [[saved[0]], [saved[1]]]
