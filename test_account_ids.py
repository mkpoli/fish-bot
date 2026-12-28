"""No chat account of a person gets into a public issue."""
import io
import json
import time

import pytest

import fish_bot

QQ = "@qq_0123456789ABCDEF0123456789ABCDEF:glyphatlas.org"


@pytest.mark.parametrize("text, public", [
    (f"Requested by 某某 ({QQ}).", "Requested by 某某."),
    (f"Proposer: 某某（{QQ}）", "Proposer: 某某"),
    (f"- 某某 (`{QQ}`)\n- next", "- 某某\n- next"),
    (f"Asked by {QQ} on Monday", "Asked by on Monday"),
    ("From discord_123456789012345678 and 某某", "From and 某某"),
    ("某某 (@someone:glyphatlas.org) said so", "某某 said so"),
    (f"[某某](https://matrix.to/#/{QQ}) asks", "某某 asks"),
    ("由@someone:glyphatlas.org提出", "由提出"),
    ("由discord_123456789012345678提出", "由提出"),
    (f"來自{QQ}的建議", "來自的建議"),
    ("qq_0123456789ABCDEF:glyphatlas.org asks", " asks"),
    ("某某 (http://matrix.to/#/@a:b.example) asks", "某某 asks"),
    ("[某某](https://matrix.to/#/%40qq_0123456789ABCDEF%3Aglyphatlas.org) asks", "某某 asks"),
])
def test_an_account_goes_and_the_name_stays(text, public):
    assert fish_bot.without_account_ids(text) == public


@pytest.mark.parametrize("text", [
    "Room [#中文](https://matrix.to/#/!zh:glyphatlas.org)", "mail a@b.example:80", "npm i @types/node", "`telegram_bot_token` in qq_bridge",
    "    code:  two  spaces", "⿰亻(U+4EBB) @ 3:15", "https://social.example/@name:x.y", "discord_user_id",
    "https://a.example/page?user=@alice:example.org", "https://archive.example/?url=https://matrix.to/#/@a:b.example",
])
def test_other_text_is_untouched(text):
    assert fish_bot.without_account_ids(text) == text


def test_every_issue_and_comment_is_cleaned_right_before_it_leaves(monkeypatch):
    left = []

    def urlopen(request, timeout=None):
        left.append(json.loads(request.data))
        return io.BytesIO(b'{"number": 1, "html_url": "https://github.com/o/r/issues/1"}')

    monkeypatch.setattr(fish_bot.urllib.request, "urlopen", urlopen)
    github = fish_bot.GitHub("o/r", "token")
    github.create_issue(f"Wish of 某某 ({QQ})", f"Requested by 某某 ({QQ})", [])
    github.comment_issue(1, f"{QQ} agrees")
    assert "qq_" not in json.dumps(left)
    assert [one.get("title") for one in left] == ["Wish of 某某", None]


def test_a_person_without_a_name_is_left_out_of_the_footer():
    rows = [{"sender": QQ}, {"sender": "@a:glyphatlas.org"}]
    decision = fish_bot.Decision(open=True, title="T", body="Body", reply="", labels=(), reason="", duplicate_of=None, confidence=1.0)
    body = fish_bot.issue_body(decision, "!r:glyphatlas.org", "中文", rows, {"@a:glyphatlas.org": "某某"}, "2026-12-28")
    assert body.endswith("Participants: 某某.")
    assert fish_bot.issue_body(decision, "!r:glyphatlas.org", "中文", rows[:1], {}, "2026-12-28").endswith("Participants: the room.")


def test_a_long_text_takes_no_time():
    begun = time.monotonic()
    for text in (" " * 60_000 + "x", "[" * 60_000, "@" * 60_000, "(" * 60_000, "qq_" * 20_000):
        fish_bot.without_account_ids(text)
    assert time.monotonic() - begun < 2


def test_an_issue_for_another_repository_is_cleaned_before_it_waits(tmp_path):
    store = fish_bot.Store(tmp_path / "chat.sqlite3")
    store.keep_elsewhere("$a", "o/other", "!r:x", f"Wish of 某某 ({QQ})", f"Requested by 某某 ({QQ})", "en")
    row = store.elsewhere("$a", "o/other")
    assert (row["title"], row["body"]) == ("Wish of 某某", "Requested by 某某")
