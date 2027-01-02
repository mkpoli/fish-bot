"""2 January 2027: a page of 新葉典 came back blank, and the member was told that the site keeps programs out. Such a
page is read once more in a browser."""

import io
import json
import urllib.error

import pytest

import fish_bot

URL = "http://dict.example.org/search?q=⿱山能"
BLANK = {"title": "字海网", "content": "", "links": []}


def read(tmp_path, monkeypatch, plain, browser=None, *, url=URL, render=False, rendered=None, endpoint="http://bridge.example:8794", find=None):
    asked = []

    def give(answer):
        if isinstance(answer, Exception):
            raise answer
        return dict(answer)

    def open_page(address, token, page_url, **_):
        asked.append((address, token, page_url))
        return give(browser)
    monkeypatch.setattr(fish_bot, "_fetch_page_text", lambda url, **_: give(plain))
    monkeypatch.setattr(fish_bot, "_fetch_rendered_page", lambda url, **_: give(rendered or fish_bot.ModelError("no render")))
    monkeypatch.setattr(fish_bot, "_fetch_browser_page", open_page)
    lookup = fish_bot.Lookup(None, None, fish_bot.Store(tmp_path / "s.sqlite3"), owner="mkpoli", page_browser_url=endpoint, page_browser_token="t")
    return lookup.run("read_page", json.dumps({"url": url, **({"find": find} if find else {}), **({"render": True} if render else {})})), asked


SEEN = {"title": "组字查字", "content": "⿱山能 的字", "links": [], "rendered": True}


@pytest.mark.parametrize("plain", [
    BLANK,
    {"title": "", "content": "Please enable JavaScript"},
    {"title": "", "content": "当前环境异常，完成验证后即可继续访问。"},
    fish_bot.ModelError(f"{URL} answered 403"),
    fish_bot.ModelError(f"{URL} answered 406"),
])
def test_a_page_that_a_plain_fetch_cannot_show_is_read_in_the_browser_once(tmp_path, monkeypatch, plain):
    found, asked = read(tmp_path, monkeypatch, plain, SEEN)
    assert found["text"] == SEEN["content"] and found["rendered"] is True
    assert asked == [("http://bridge.example:8794", "t", URL)]


@pytest.mark.parametrize("plain", [{"title": "a", "content": "a page with its text"}, fish_bot.ModelError(f"{URL} answered 404"), fish_bot.ModelError("could not reach it")])
def test_other_pages_never_reach_the_browser(tmp_path, monkeypatch, plain):
    assert read(tmp_path, monkeypatch, plain, SEEN)[1] == []


def test_the_browser_rests_when_the_outside_reader_has_the_text(tmp_path, monkeypatch):
    found, asked = read(tmp_path, monkeypatch, BLANK, SEEN, rendered={"title": "a", "content": "the whole text", "rendered": True})
    assert found["text"] == "the whole text" and not asked


@pytest.mark.parametrize("code, note", [("no_browser", fish_bot.UNOPENED_PAGE_NOTE), ("refused_address", fish_bot.UNOPENED_PAGE_NOTE), ("human_check", fish_bot.REFUSED_PAGE_NOTE)])
def test_a_page_that_stays_shut_is_said_to_be_shut(tmp_path, monkeypatch, code, note):
    found, _ = read(tmp_path, monkeypatch, BLANK, fish_bot.BrowserPageError("the browser is not there", code))
    assert found["error"] == "the page could not be opened: the browser is not there"
    assert found["note"] == note and "text" not in found


@pytest.mark.parametrize("plain", [BLANK, fish_bot.ModelError(f"{URL} answered 403")])
@pytest.mark.parametrize("code", ["no_room", "busy", "limit"])
def test_a_fault_that_passes_is_said_to_be_for_now(tmp_path, monkeypatch, plain, code):
    found, _ = read(tmp_path, monkeypatch, plain, fish_bot.BrowserPageError("the computer is too full", code))
    assert found["note"] == fish_bot.NOT_NOW_PAGE_NOTE and "text" not in found


def test_a_forced_reading_that_is_turned_away_reaches_the_browser(tmp_path, monkeypatch):
    found, asked = read(tmp_path, monkeypatch, fish_bot.ModelError(f"{URL} answered 403"), SEEN, render=True)
    assert found["text"] == SEEN["content"] and len(asked) == 1


def test_a_refusal_stays_a_refusal_while_the_browser_is_away(tmp_path, monkeypatch):
    found, _ = read(tmp_path, monkeypatch, fish_bot.ModelError(f"{URL} answered 403"), fish_bot.BrowserPageError("the browser is not there", "no_browser"))
    assert found["note"] == fish_bot.REFUSED_PAGE_NOTE


def test_a_site_that_refuses_the_browser_too_is_passed_on(tmp_path, monkeypatch):
    found, _ = read(tmp_path, monkeypatch, fish_bot.ModelError(f"{URL} answered 403"), fish_bot.BrowserPageError("the site answered 403", "http"))
    assert found["note"] == fish_bot.REFUSED_PAGE_NOTE and "text" not in found


MENU = {"title": "Quotes", "content": "Login\nNext page\nAbout the quotes of this site"}


def test_a_page_without_the_word_looked_for_is_read_in_the_browser(tmp_path, monkeypatch):
    found, asked = read(tmp_path, monkeypatch, MENU, {**SEEN, "content": "Albert  Einstein"}, find="albert einstein")
    assert found["text"] == "Albert  Einstein" and len(asked) == 1 and "note" not in found


def test_a_page_with_the_word_is_left_to_the_plain_fetch(tmp_path, monkeypatch):
    assert read(tmp_path, monkeypatch, MENU, SEEN, find="ＱＵＯＴＥＳ")[1] == []


def test_a_word_that_is_nowhere_is_said_to_be_nowhere(tmp_path, monkeypatch):
    found, _ = read(tmp_path, monkeypatch, MENU, {**SEEN, "content": "x"}, find="鯨")
    assert found["text"] == MENU["content"] and "in the browser either" in found["note"]


def test_a_missing_word_is_no_proof_while_the_browser_is_away(tmp_path, monkeypatch):
    found, _ = read(tmp_path, monkeypatch, MENU, fish_bot.BrowserPageError("the browser is not there", "no_browser"), find="鯨")
    assert found["text"] == MENU["content"] and "do not say that the page lacks it" in found["note"]


def test_a_shell_with_some_words_stays_when_the_browser_fails(tmp_path, monkeypatch):
    found, _ = read(tmp_path, monkeypatch, {"title": "", "content": "Loading... 字典"}, fish_bot.BrowserPageError("gone", "no_browser"))
    assert found["text"] == "Loading... 字典"


def test_without_a_browser_all_stays_as_it_was(tmp_path, monkeypatch):
    found, asked = read(tmp_path, monkeypatch, fish_bot.ModelError(f"{URL} answered 403"), SEEN, endpoint="")
    assert found["note"] == fish_bot.REFUSED_PAGE_NOTE and not asked


def answer(monkeypatch, result):
    sent = []

    def urlopen(request, timeout=None):
        sent.append(request)
        if isinstance(result, Exception):
            raise result
        return io.BytesIO(json.dumps(result).encode())
    monkeypatch.setattr(fish_bot, "_assert_public_url", lambda url: None)
    monkeypatch.setattr(fish_bot.urllib.request, "urlopen", urlopen)
    return sent


def test_the_bridge_is_asked_with_the_token(monkeypatch):
    sent = answer(monkeypatch, {"title": "t", "text": "x", "links": ["https://a.example/", 3], "unfinished": True})
    page = fish_bot._fetch_browser_page("http://bridge.example:8794/", "secret", URL)
    assert page["content"] == "x" and page["links"] == ["https://a.example/"] and "still loading" in page["note"]
    assert sent[0].full_url == "http://bridge.example:8794/page" and sent[0].get_header("Authorization") == "Bearer secret"
    assert json.loads(sent[0].data) == {"url": "http://dict.example.org/search?q=%E2%BF%B1%E5%B1%B1%E8%83%BD"}


@pytest.mark.parametrize("result, code", [
    (urllib.error.HTTPError("u", 409, "", {}, io.BytesIO(b'{"error": "a check", "code": "human_check"}')), "human_check"),
    (urllib.error.HTTPError("u", 502, "", {}, io.BytesIO(b"<html>")), "failed"),
    (urllib.error.URLError("refused"), "no_browser"), ({"text": " "}, "empty"), ([], "empty"),
])
def test_faults_of_the_bridge_are_named(monkeypatch, result, code):
    answer(monkeypatch, result)
    with pytest.raises(fish_bot.BrowserPageError) as caught:
        fish_bot._fetch_browser_page("http://bridge.example:8794", "secret", URL)
    assert caught.value.code == code


def test_a_name_without_an_address_is_a_fault_of_the_page(monkeypatch):
    def no_name(url):
        raise fish_bot.ModelError("could not resolve")
    monkeypatch.setattr(fish_bot, "_assert_public_url", no_name)
    with pytest.raises(fish_bot.BrowserPageError) as caught:
        fish_bot._fetch_browser_page("http://bridge.example:8794", "secret", URL)
    assert caught.value.code == "unreachable"


def test_private_addresses_never_leave_the_bot(monkeypatch):
    monkeypatch.setattr(fish_bot.urllib.request, "urlopen", lambda *a, **k: pytest.fail("asked for"))
    with pytest.raises(fish_bot.BrowserPageError) as caught:
        fish_bot._fetch_browser_page("http://bridge.example:8794", "secret", "http://192.168.1.1/")
    assert caught.value.code == "refused_address"
