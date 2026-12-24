"""Word origins from Sinolog: when the tool is offered, what it asks and what it hands back."""
import urllib.parse

import pytest

import fish_bot

ANSWER = {
    "page": "https://sinolog.example/search?q=tofu", "more": True, "more_borrowings": False,
    "borrowed_by": [{"lang": "kor", "language": "Korean", "words": [{"id": "kor:wt/두부", "word": "두부", "gloss": "tofu"}], "more": True}],
    "results": [
        {"word": "tofu", "language": "English", "gloss": "bean curd", "connection": "Indirect loan", "record": "imported",
         "url": "https://sinolog.example/unit/eng:wt/tofu",
         "history": {"text": "Middle Chinese 豆腐 → Japanese 豆腐 → English tofu", "weakest_judgement": "reported", "steps": []}},
        {"word": "Tofu", "language": "German", "gloss": None, "connection": "No history recorded", "record": "imported",
         "url": "https://sinolog.example/unit/deu:wt/Tofu", "history": None},
    ],
}


def lookup(tmp_path, endpoint):
    return fish_bot.Lookup(None, None, fish_bot.Store(tmp_path / "s.db"), owner="mkpoli", memory=False, sinolog_endpoint=endpoint)


@pytest.fixture
def asked(monkeypatch):
    urls = []
    monkeypatch.setattr(fish_bot, "_site_json", lambda url, **_: urls.append(url) or ANSWER)
    return urls


def test_offered_only_with_an_endpoint(tmp_path):
    assert "word_origins" in {t["name"] for t in lookup(tmp_path, "https://sinolog.example").specs()}
    assert "word_origins" not in {t["name"] for t in lookup(tmp_path, "").specs()}


def test_history_and_judgement_reach_the_model(tmp_path, asked):
    out = lookup(tmp_path, "https://sinolog.example/").run("word_origins", {"query": "豆腐 & co", "language": "eng"})
    url = urllib.parse.urlsplit(asked[0])
    assert (url.netloc, url.path) == ("sinolog.example", "/api/search")
    assert urllib.parse.parse_qs(url.query) == {"q": ["豆腐 & co"], "limit": ["8"], "lang": ["eng"]}
    first, second = out["words"]
    assert first["history"].endswith("English tofu") and first["judgement"] == "reported"
    assert second["history"] is None and second["gloss"] == ""
    assert out["borrowed_by"] == {"Korean": ["두부", "…"]}
    assert out["more"] is True and out["page"] == ANSWER["page"]


def test_a_query_is_required(tmp_path, asked):
    assert "error" in lookup(tmp_path, "https://sinolog.example").run("word_origins", {})
    assert asked == []


def test_the_site_being_down_is_an_error_the_model_can_read(tmp_path, monkeypatch):
    def down(url, **_):
        raise fish_bot.ModelError("answered 503")
    monkeypatch.setattr(fish_bot, "_site_json", down)
    assert "503" in lookup(tmp_path, "https://sinolog.example").run("word_origins", {"query": "tea"})["error"]
