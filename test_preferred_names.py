"""Members stand on GitHub under the name they want, whoever wrote the text."""
import io
import json
import logging
import os

import pytest

import fish_bot

ANNA = "@anna:x.example"


@pytest.fixture
def listed(tmp_path):
    file = tmp_path / "names.json"
    turn = iter(range(1, 1000))

    def write(*members, raw=None):
        file.write_text(raw if raw is not None else json.dumps({"members": list(members)}))
        os.utime(file, ns=(next(turn) * 10**9,) * 2)

    write()
    fish_bot.PREFERRED_NAMES.use(file)
    write.file = file
    yield write
    fish_bot.PREFERRED_NAMES.use(None)


def member(*names, preferred="", settled=False, accounts=(ANNA,)):
    return {"accounts": list(accounts), "names": list(names), "preferred": preferred, "settled": settled}


@pytest.mark.parametrize("text, public", [
    ("Asked by Anna Example.", "Asked by a member."),
    ("ANNA  example's wish", "a member's wish"),
    ("由林小樹提出", "由a member提出"),
    ("@Anna Example said", "a member said"),
    ("sent by tree\\_li", "sent by a member"),
    ("Rene\u0301 Weiß", "a member"),
    ("RENÉ WEISS", "a member"),
    ("Joanna Examples is somebody else", "Joanna Examples is somebody else"),
])
def test_a_name_that_is_not_settled_becomes_a_member(listed, text, public):
    listed(member("Anna Example", "林小樹", "tree_li", "René Weiß", "René Weiss"))
    assert fish_bot.for_github(text) == public


def test_the_settled_name_is_used_without_a_restart_and_stays_whole(listed):
    listed(member("Anna", "Anna Example"))
    assert fish_bot.for_github("Anna asks") == "a member asks"
    listed(member("Anna", "Anna Example", preferred="Anna E.", settled=True))
    assert fish_bot.for_github("Anna Example asks, Anna E. adds, Anna ends") == "Anna E. asks, Anna E. adds, Anna E. ends"


def test_a_name_that_is_only_wished_for_is_not_used_yet(listed):
    listed(member("Anna", preferred="Lin", settled=False))
    assert fish_bot.for_github("Anna") == "a member"


def test_a_name_two_members_share_is_hidden_until_both_have_settled(listed):
    listed(member("Lin", "Lin B", preferred="Lin", settled=True, accounts=["@b:x.example"]), member("Lin"))
    assert fish_bot.for_github("Lin and Lin B") == "a member and Lin"


def test_an_entry_needs_no_account_and_aliases_count(listed, tmp_path):
    listed({"names": ["Anna"], "settled": False}, member("Carl"))
    store = fish_bot.Store(tmp_path / "chat.sqlite3")
    store.db.execute("INSERT INTO identities(canonical, aliases, mxids, updated_at) VALUES('Carl C.', '[\"Charly\"]', ?, 1)", (json.dumps([ANNA]),))
    store.tell_names()
    assert fish_bot.for_github("Anna, Carl C., Charly") == "a member, a member, a member"


def test_every_name_the_account_ever_had_counts(listed, tmp_path):
    listed(member("Anna"))
    store = fish_bot.Store(tmp_path / "chat.sqlite3")
    store.set_display_name("!r:x", ANNA, "Old Name")
    store.set_display_name("!r:x", ANNA, "New Name")
    store.set_display_name("!r:x", "@b:x.example", "Berta")
    said = "Old Name, New Name, Berta"
    assert fish_bot.for_github(said) == "a member, a member, Berta"
    fish_bot.PREFERRED_NAMES.use(listed.file)
    store.tell_names()
    assert fish_bot.for_github(said) == "a member, a member, Berta"


def footer(names):
    rows = [{"sender": sender} for sender in names]
    decision = fish_bot.Decision(open=True, title="T", body="Body", reply="", labels=(), reason="", duplicate_of=None, confidence=1.0)
    return fish_bot.issue_body(decision, "!r:x", "Dev", rows, names, "2026-12-29").rsplit("\n", 1)[-1]


def test_the_line_of_participants_names_them_once(listed):
    listed(member("Anna"), member("Carl", accounts=["@c:x.example"]))
    assert footer({ANNA: "Anna", "@c:x.example": "Carl", "@b:x.example": "Berta"}).endswith("Participants: Berta, a member.")


@pytest.mark.parametrize("raw", ["{", "[]", '{"members": {}}', '{"members": [{}]}', '{"members": ["Anna"]}',
                                 '{"members": [{"accounts": ["@a:x"], "names": ["Anna"], "settled": true}]}', None])
def test_a_missing_or_broken_file_stops_the_line_of_participants(listed, caplog, raw):
    if raw is None:
        listed.file.unlink()
    else:
        listed(raw=raw)
    with caplog.at_level(logging.WARNING):
        line = footer({ANNA: "Anna"})
    assert line.endswith("on 2026-12-29.") and "Anna" not in line
    assert "preferred names" in caplog.text and "Anna" not in caplog.text


def test_a_file_that_breaks_later_still_hides_the_names(listed):
    listed(member("Anna"))
    assert fish_bot.for_github("Anna") == "a member"
    listed(raw="{")
    assert fish_bot.for_github("Anna") == "a member"
    assert "Participants" not in footer({"@b:x.example": "Berta"})
    listed(member("Anna"))
    assert "Berta" in footer({"@b:x.example": "Berta"})


def test_titles_texts_and_comments_are_cleaned_right_before_they_leave(listed, monkeypatch, tmp_path):
    listed(member("Anna"))
    left = []

    def urlopen(request, timeout=None):
        left.append(json.loads(request.data))
        return io.BytesIO(b'{"number": 1, "html_url": "https://github.com/o/r/issues/1"}')

    monkeypatch.setattr(fish_bot.urllib.request, "urlopen", urlopen)
    github = fish_bot.GitHub("o/r", "token")
    github.create_issue("Wish of Anna", "> Anna: please", [])
    github.comment_issue(1, "Anna agrees")
    assert len(left) == 2 and "Anna" not in json.dumps(left)
    store = fish_bot.Store(tmp_path / "chat.sqlite3")
    store.keep_elsewhere("$a", "o/other", "!r:x", "Wish of Anna", "Anna asks", "en")
    row = store.elsewhere("$a", "o/other")
    assert (row["title"], row["body"]) == ("Wish of a member", "a member asks")
