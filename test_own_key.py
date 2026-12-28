import http.client
import io
import urllib.request

import pytest

import fish_bot


class Answers(urllib.request.HTTPSHandler):
    """Answers instead of the network, and keeps what was sent."""

    def __init__(self, moved=None):
        super().__init__()
        self.moved, self.sent = moved or {}, []

    def https_open(self, request):
        self.sent.append((request.full_url, dict(request.header_items())))
        to = self.moved.get(request.full_url)
        headers = http.client.parse_headers(io.BytesIO(f"Location: {to}\r\n\r\n".encode() if to else b"\r\n"))
        answer = urllib.request.addinfourl(io.BytesIO(b""), headers, request.full_url, 302 if to else 200)
        answer.msg = "Found" if to else "OK"
        return answer


def keys(url, moved=None):
    answers = Answers(moved)
    urllib.request.build_opener(answers, fish_bot.OwnKey("k")).open(url)
    return [headers.get("X-atlas-own") for _, headers in answers.sent]


@pytest.mark.parametrize("url", ["https://glyphatlas.org/en", "https://rare.glyphatlas.org/mcp", "https://han.mkpo.li/m/x", "https://GlyphAtlas.org./"])
def test_our_sites_get_the_key(url):
    assert keys(url) == ["k"]


@pytest.mark.parametrize("url", ["https://api.github.com/", "https://glyphatlas.org.example.com/", "https://notmkpo.li/", "https://example.com/?u=glyphatlas.org",
                                 "https://glyphatlas.org@example.com/"])
def test_other_sites_do_not(url):
    assert keys(url) == [None]


def test_a_redirect_elsewhere_leaves_the_key_behind():
    assert keys("https://glyphatlas.org/a", {"https://glyphatlas.org/a": "https://example.com/b"}) == ["k", None]


def test_the_plain_protocol_gets_no_key():
    assert not hasattr(fish_bot.OwnKey, "http_request")


@pytest.fixture
def shown():
    fish_bot.show_own_key("k")
    yield
    fish_bot.OWN_KEY.clear()
    urllib.request.install_opener(None)


def test_every_opener_shows_the_key(shown):
    for opener in (urllib.request._opener, fish_bot._opener(fish_bot._PublicRedirectHandler), fish_bot._opener(fish_bot._NoRedirect)):
        assert any(isinstance(handler, fish_bot.OwnKey) for handler in opener.handlers)
    source = fish_bot.Path(fish_bot.__file__).read_text(encoding="utf-8")
    assert source.count("build_opener(") == 1


def test_the_config_names_the_file(tmp_path):
    path, rest = tmp_path / "config.toml", """
[matrix]
token_file = "matrix-token"

[gemini]
api_key_file = "gemini-key"

[bot]
user_id = "@bigfatfish:glyphatlas.org"
rooms = ["!one:example"]
"""
    path.write_text('own_key_file = "own-key"' + rest, encoding="utf-8")
    assert fish_bot.Config.load(path).own_key_file == tmp_path / "own-key"
    path.write_text(rest, encoding="utf-8")
    assert fish_bot.Config.load(path).own_key_file is None
