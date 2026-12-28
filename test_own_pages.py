"""Our own pages as a visitor sees them: the link of 渚 on 27 December."""

import json

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, FakeGemini, act
from test_text_picture import PNG, quick  # noqa: F401

LINK = "https://han.mkpo.li/abbreviations?lang=zh-Hant&c=4EBA"
LIST = "[chosen] 略字\n258條記錄\nR+06A1\n→\n歷\n整字\n日本\nR+06B2\n→\n邊\n大陸\n人\nU+4EBA"
SAID = ("渚老师，这个页面本鲸刚才去抓过，链接里的内容是用浏览器现算的，抓下来是空壳，所以 c=人 那几行具体有哪些，本鲸看不到。"
        "看来要请您在页上按地区/子类筛一下")


class Room:
    def __init__(self, *answers, sender=USER):
        self.answers, self.sender, self.asked, self.shown = list(answers), sender, [], []

    def send(self, room_id, content, key, kind="m.room.message"):
        self.asked.append((content, kind))

    def messages(self, room_id, *, limit=30):
        if self.answers:
            content = {"look_id": self.asked[-1][0]["look_id"], "event_id": self.asked[-1][0]["event_id"], **self.answers.pop(0)}
            self.shown.insert(0, {"type": fish_bot.LOOK_STATE_TYPE, "sender": self.sender, "content": content})
        return {"chunk": self.shown}

    def download(self, mxc, limit=0, *, allow_thumbnail=True):
        return PNG


def done(text=LIST, **more):
    return {"state": "done", "page": LINK, "status": 200, "title": "略字 — 漢字檢索", "text": text, "whole": True, "chars": len(text),
            "links": [["珍字集覽", "https://rare.glyphatlas.org/zh-Hant"]], **more}


@pytest.fixture
def lookup(monkeypatch, tmp_path):
    found = fish_bot.Lookup(FakeGemini(), None, fish_bot.Store(tmp_path / "chat.sqlite3"), owner="mkpoli")
    found.here, found.asked_in = ROOM, "$w"

    def fetch(url, **_):
        raise AssertionError(f"{url} was fetched")

    monkeypatch.setattr(fish_bot, "_fetch_page_text", fetch)
    monkeypatch.setattr(fish_bot, "_fetch_rendered_page", fetch)
    return found


def test_the_page_comes_back_with_its_labels_and_the_open_character(lookup):
    room = Room({"state": "looking"}, done())
    lookup.looks = fish_bot.Looks(room, USER)
    page = lookup.run("read_page", {"url": LINK})
    assert "258條記錄" in page["text"] and "日本" in page["text"]
    assert page["address"]["c"].startswith("人 (") and "lang" not in page["address"]
    assert room.asked == [({"event_id": "$w", "look_id": room.asked[0][0]["look_id"], "url": LINK}, fish_bot.LOOK_TYPE)]
    assert (page["part"], page["parts"], "note" in page) == (1, 1, False)
    lookup.run("read_page", {"url": LINK})
    assert len(room.asked) == 1, "the page is kept for a while"


def test_a_long_page_is_read_in_parts_and_searched(lookup):
    text = "\n".join(f"第{n}行" for n in range(4000)) + "\n這裡有龍字"
    lookup.looks = fish_bot.Looks(Room(done(text)), USER)
    first = lookup.run("read_page", {"url": LINK})
    assert first["parts"] > 2 and "other parts" in first["note"] and len(json.dumps(first, ensure_ascii=False)) < fish_bot.MAX_TOOL_RESULT
    whole = "\n".join(lookup.run("read_page", {"url": LINK, "part": part})["text"] for part in range(1, first["parts"] + 1))
    assert whole == text
    near = lookup.run("read_page", {"url": LINK, "find": "龙"})
    assert near["found"] and near["text"].endswith("這裡有龍字") and "第1行" not in near["text"]
    assert lookup.run("read_page", {"url": LINK, "find": "鳳"})["found"] is False


def test_what_a_page_lacks_is_not_said_of_a_part(lookup, monkeypatch):
    lookup.looks = fish_bot.Looks(Room(done(whole=False)), USER)

    def gone(url, **_):
        raise fish_bot.ModelError("could not reach it")

    monkeypatch.setattr(fish_bot, "_fetch_page_text", gone)
    assert "Do not say that something is missing" in lookup.run("read_page", {"url": LINK})["note"]
    assert not lookup.own_pages


def test_a_list_too_long_for_an_event_is_taken_from_the_server(lookup, monkeypatch):
    lookup.looks = fish_bot.Looks(Room(done(whole=False, chars=50_000)), USER)
    monkeypatch.setattr(fish_bot, "_fetch_page_text", lambda url, **_: {"title": "Roadmap", "content": "由提議\n" * 20_000, "links": []})
    page = lookup.run("read_page", {"url": "https://glyphatlas.org/zh-Hant/roadmap"})
    assert page["parts"] > 5 and "not all of the page" not in page["note"]


@pytest.mark.parametrize("room", [Room(), Room({"state": "failed", "why": "busy"}), Room({"state": "looking"}), Room(done(), sender="@x:example"), Room(done(page="https://example.org/"))])
def test_a_reading_that_fails_is_handed_on_and_never_refused(lookup, monkeypatch, room):
    lookup.looks = fish_bot.Looks(room, USER)
    monkeypatch.setattr(fish_bot, "_fetch_page_text", lambda url, **_: {"title": "略字 — 漢字檢索", "content": "略字", "links": []})
    page = lookup.run("read_page", {"url": LINK})
    assert "not read this time" in page["error"] and '"issue" to true' in page["note"] and "Do not say that you cannot see it" in page["note"]


def test_what_the_server_sends_helps_when_the_computer_is_off(lookup, monkeypatch):
    monkeypatch.setattr(fish_bot, "_fetch_page_text", lambda url, **_: {"title": "Ranking", "content": "審閱者\n" * 200, "links": []})
    page = lookup.run("read_page", {"url": "https://glyphatlas.org/zh-Hant/ranking"})
    assert "審閱者" in page["text"] and "made in the browser" in page["note"]


def test_a_page_that_comes_whole_needs_no_browser(lookup, monkeypatch):
    room = Room()
    lookup.looks = fish_bot.Looks(room, USER)
    monkeypatch.setattr(fish_bot, "_fetch_page_text", lambda url, **_: {"title": "R+0A19", "content": "⿱⿰云云⿰云云\n大陸簡化字", "links": []})
    page = lookup.run("read_page", {"url": "https://rare.glyphatlas.org/zh-Hant/R+0A19"})
    assert "大陸簡化字" in page["text"] and room.asked == [] and "note" not in page


def test_an_address_without_a_page_is_said_to_be_that(lookup, monkeypatch):
    lookup.looks = fish_bot.Looks(Room(done(status=404)), USER)
    assert "no page at this address" in lookup.run("read_page", {"url": "https://han.mkpo.li/units"})["error"]


@pytest.mark.parametrize("url", ["https://glyphatlas.org/admin", "https://library.mkpo.li/x", "https://file.mkpo.li/x", "http://han.mkpo.li/", "https://a:b@han.mkpo.li/",
                                 "https://han.mkpo.li.example.org/", "https://han.mkpo.li:8443/", "https://glyphatlas.org/api/x", "https://han.mkpo.li:x/", "https://matrix.glyphatlas.org/"])
def test_closed_parts_are_not_our_open_pages(url):
    assert not fish_bot.own_page(url)


def test_the_filters_are_said_in_words():
    assert fish_bot.page_filters("https://han.mkpo.li/abbreviations?lang=zh-Hant&q=%E4%BA%91+region:cn") == {"q": "云 region:cn"}
    assert fish_bot.page_filters("https://rare.glyphatlas.org/?q=%E4%BA%91&c=4EBA") == {"q": "云", "c": "4EBA"}
    assert fish_bot.page_filters("https://han.mkpo.li/?c=D800") == {"c": "D800"}


def test_a_picture_of_our_page_is_taken_here(lookup, monkeypatch):
    lookup.allow_screenshot = True
    lookup.looks = fish_bot.Looks(Room(done(url="mxc://example/p")), USER)
    monkeypatch.setattr(fish_bot, "_capture_screenshot", lambda *_, **__: pytest.fail("the outside service was asked"))
    assert lookup._screenshot_page(LINK)["ok"] and lookup.pending_images[0][0] == PNG


def test_the_answer_of_that_day_is_sent_back():
    class Tools:
        asked = f"byal laaux feiz，yawj caz {LINK} gij lawz mbouj dwg ryakuji？"

    assert fish_bot._blind_to_page(SAID)
    for said in ("The page is rendered in your browser, so I cannot see the list.", "本鲸看不到那页的内容", "这页打不开"):
        assert fish_bot._blind_to_page(said), said
    for said in ("这页现在列着 258 条，日本的 41 条。", "看过那页了，人的面板也开着", "手机看不清楚的话放大就好", "这个字的第三笔看不到出头"):
        assert not fish_bot._blind_to_page(said), said


def test_the_reply_check_needs_a_link_of_ours():
    for link, wanted in ((LINK, True), ("https://example.org/x", False)):
        faults = " ".join(fish_bot.reply_faults(act(SAID), None, request=f"yawj caz {link} gij lawz mbouj dwg ryakuji？"))
        assert ("our own pages" in faults) is wanted


def test_the_check_is_quick():
    import time
    began = time.perf_counter()
    for text in ("页" * 5000, "请您" * 3000, "本鲸看" * 2000, "can't see " * 1000):
        fish_bot._blind_to_page(text)
    assert time.perf_counter() - began < 1
