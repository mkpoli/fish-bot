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


def test_no_answer_is_longer_than_a_tool_may_give(lookup):
    text = "R+06A1\n→\n歷\n整字\n日本\n\n" * 1500 + "a" * 9000 + "\n\n" + '"\\' * 3000
    links = [["名", f"https://rare.glyphatlas.org/{'x' * 280}{n}"] for n in range(80)]
    lookup.looks = fish_bot.Looks(Room(done(text, links=links, title="題" * 300)), USER)
    long = LINK + "&q=" + "a" * 700
    first = lookup.run("read_page", {"url": long})
    parts = [first, *(lookup.run("read_page", {"url": long, "part": part}) for part in range(2, first["parts"] + 1))]
    assert max(len(json.dumps(part, ensure_ascii=False)) for part in parts) < fish_bot.MAX_TOOL_RESULT
    assert all(part["text"] for part in parts)
    assert "".join(part["text"] for part in parts).replace("\n", "") == text.replace("\n", "")


def test_a_computer_that_is_off_is_not_waited_for_twice(lookup, monkeypatch):
    room = Room()
    looks = fish_bot.Looks(room, USER)
    for _ in range(2):
        with pytest.raises(fish_bot.ModelError, match="off"):
            looks.look(ROOM, "$w", LINK)
    assert len(room.asked) == 1


def test_a_page_that_leads_to_a_closed_part_is_not_given(lookup, monkeypatch):
    monkeypatch.setattr(fish_bot, "_fetch_page_text", lambda url, **_: {"title": "x", "content": "sign in here " * 100, "links": [], "moved": "https://rare.glyphatlas.org/login"})
    assert "sign in" not in json.dumps(lookup.run("read_page", {"url": "https://rare.glyphatlas.org/zh-Hant/R+0A19"}))


def test_a_missing_record_is_not_looked_for_in_the_browser(lookup, monkeypatch):
    def gone(url, **_):
        raise fish_bot.ModelError(f"{url} answered 404")

    room = Room()
    lookup.looks = fish_bot.Looks(room, USER)
    monkeypatch.setattr(fish_bot, "_fetch_page_text", gone)
    assert "no page at this address" in lookup.run("read_page", {"url": "https://rare.glyphatlas.org/zh-Hant/R+FFFF"})["error"] and not room.asked


def test_a_closed_part_is_named_as_such(lookup, monkeypatch):
    monkeypatch.setattr(fish_bot, "_fetch_page_text", lambda *a, **k: pytest.fail("asked for"))
    assert "not open" in lookup.run("read_page", {"url": "https://glyphatlas.org/admin"})["error"]


def test_a_page_with_an_error_is_no_picture():
    with pytest.raises(fish_bot.ModelError, match="answered 404"):
        fish_bot.Looks(Room(done(status=404, w=10, h=10, size=5)), USER).look(ROOM, "$w", LINK, picture=True)


def test_a_slow_page_is_not_waited_for_again():
    room = Room({"state": "looking"})
    looks = fish_bot.Looks(room, USER)
    for _ in range(2):
        with pytest.raises(fish_bot.ModelError):
            looks.look(ROOM, "$w", LINK)
    assert len(room.asked) == 1


def test_a_page_that_leads_to_another_site_goes_through_the_browser(lookup, monkeypatch):
    monkeypatch.setattr(fish_bot, "_fetch_page_text", lambda url, **_: {"title": "x", "content": "Loading...", "links": [], "moved": "https://han.mkpo.li/abbreviations"})
    lookup.looks = fish_bot.Looks(Room(done("the list")), USER)
    assert lookup.run("read_page", {"url": "https://rare.glyphatlas.org/old"})["text"] == "the list"


def test_the_next_turn_reads_the_page_again(lookup):
    room = Room(done(), done("new"))
    lookup.looks = fish_bot.Looks(room, USER)
    lookup.run("read_page", {"url": LINK})
    lookup.own_pages = {}
    assert lookup.run("read_page", {"url": LINK})["text"] == "new"


def test_what_a_page_lacks_is_not_said_of_a_part(lookup, monkeypatch):
    lookup.looks = fish_bot.Looks(Room(done(whole=False)), USER)

    def gone(url, **_):
        raise fish_bot.ModelError("could not reach it")

    monkeypatch.setattr(fish_bot, "_fetch_page_text", gone)
    assert "Do not say that something is missing" in lookup.run("read_page", {"url": LINK})["note"]
    assert not lookup.own_pages


def test_a_list_too_long_for_an_event_is_taken_from_the_server(lookup, monkeypatch):
    lookup.looks = fish_bot.Looks(Room(done(whole=False, chars=60_000)), USER)
    monkeypatch.setattr(fish_bot, "_fetch_page_text", lambda url, **_: {"title": "Roadmap", "content": "由提議\n" * 20_000, "links": []})
    page = lookup.run("read_page", {"url": "https://glyphatlas.org/zh-Hant/roadmap"})
    assert page["parts"] > 5 and "not all of the page" not in page["note"]


@pytest.mark.parametrize("room", [Room(), Room({"state": "looking"}), Room(done(), sender="@x:example"), Room(done(page="https://example.org/"))])
def test_a_reading_that_fails_is_handed_on_and_never_refused(lookup, monkeypatch, room):
    lookup.looks = fish_bot.Looks(room, USER)
    monkeypatch.setattr(fish_bot, "_fetch_page_text", lambda url, **_: {"title": "略字 — 漢字檢索", "content": "略字", "links": []})
    page = lookup.run("read_page", {"url": LINK})
    assert "not read this time" in page["error"] and '"issue" to true' in page["note"] and "Do not say that you cannot see it" in page["note"]


def test_what_the_server_sends_helps_when_the_computer_is_off(lookup, monkeypatch):
    monkeypatch.setattr(fish_bot, "_fetch_page_text", lambda url, **_: {"title": "Ranking", "content": "審閱者\n" * 200, "links": []})
    page = lookup.run("read_page", {"url": "https://glyphatlas.org/zh-Hant/ranking"})
    assert "審閱者" in page["text"] and "made in the browser" in page["note"]


def test_a_page_waits_as_long_as_there_are_others_before_it(lookup, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(fish_bot.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(fish_bot.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    waits = [{"state": "looking", "ahead": 2}] * 130 + [{"state": "looking"}] * 70
    looks = fish_bot.Looks(Room(*waits, done()), USER)
    assert looks.look(ROOM, "$w", LINK)["state"] == "done" and clock[0] > 1199
    assert looks.off_until == 0
    # After its turn has come it has the usual time.
    with pytest.raises(fish_bot.ModelError, match="too long"):
        fish_bot.Looks(Room({"state": "looking", "ahead": 1}, {"state": "looking"}), USER).look(ROOM, "$w", LINK)
    assert clock[0] < 1199 + 85
    # A long line does not hold the bot up for good, and does not mean that the computer is off.
    started, looks = clock[0], fish_bot.Looks(Room({"state": "looking", "ahead": 200}), USER)
    with pytest.raises(fish_bot.ModelError, match="before this one"):
        looks.look(ROOM, "$w", LINK)
    assert clock[0] - started < fish_bot.LOOK_LONGEST + 5 and looks.off_until == 0


@pytest.mark.parametrize("why, words", [("limit", "forty pages"), ("invalid", "older than ten minutes")])
def test_a_refusal_says_what_it_is(lookup, why, words):
    looks = fish_bot.Looks(Room({"state": "failed", "why": why}), USER)
    with pytest.raises(fish_bot.ModelError, match=words):
        looks.look(ROOM, "$w", LINK)


def test_the_server_is_asked_when_the_browser_gets_an_error(lookup, monkeypatch):
    lookup.looks = fish_bot.Looks(Room(done(status=503)), USER)
    monkeypatch.setattr(fish_bot, "_fetch_page_text", lambda url, **_: {"title": "略字", "content": "一條\n" * 200, "links": []})
    page = lookup.run("read_page", {"url": LINK})
    assert "一條" in page["text"] and "made in the browser" in page["note"]


def test_without_the_setting_pages_are_read_as_before(lookup, monkeypatch):
    monkeypatch.setattr(fish_bot, "_fetch_page_text", lambda url, **_: {"title": "略字", "content": "略字", "links": []})
    monkeypatch.setattr(fish_bot, "_fetch_rendered_page", lambda url, **_: {"title": "略字", "content": "人 " * 300, "links": []})
    assert "人 人" in json.dumps(lookup.run("read_page", {"url": LINK, "render": True}), ensure_ascii=False)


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
                                 "https://han.mkpo.li.example.org/", "https://han.mkpo.li:8443/", "https://glyphatlas.org/api/x", "https://han.mkpo.li:x/", "https://glyphatlas.org/%2561dmin", "https://glyphatlas.org/zh-Hant/#/admin", "https://glyphatlas.org/admin%20", "https://glyphatlas.org/zh-Hant/#%2Fadmin", "https://glyphatlas.org/admin%23x", "https://glyphatlas.org/admin:panel", "https://glyphatlas.org/zh-Hant/#!/api?x=1", "https://matrix.glyphatlas.org/"])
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


GUKJA = "https://han.mkpo.li/gukja"


@pytest.mark.parametrize("tables, said", [(4, "all 4 tables"), (0, "only the top of the page")])
def test_the_tables_of_a_page_come_as_one_sheet(lookup, monkeypatch, tables, said):
    """fish-bot#173: 「能够依然根据现有数据做成图表的形式在聊天中给出吗，朝鲜国字声韵图」 got a tree of boxes."""
    room = Room({"state": "looking"}, done(url="mxc://example/p", page=GUKJA, tables=tables))
    lookup.allow_screenshot, lookup.looks, lookup.language = True, fish_bot.Looks(room, USER), lambda room_id, event_id: "zh-Hans"
    monkeypatch.setattr(fish_bot, "_capture_screenshot", lambda *_, **__: pytest.fail("the outside service was asked"))
    shown = lookup.run("screenshot_page", {"url": GUKJA, "tables": True, "full_page": True})
    assert shown["ok"] and said in shown["note"] and lookup.pending_images[0][0] == PNG
    asked = {key: value for key, value in room.asked[0][0].items() if key not in ("event_id", "look_id")}
    assert asked == {"url": GUKJA, "picture": True, "tables": True, "lang": "zh-Hans"}


@pytest.mark.parametrize("whole", [True, False])
def test_a_sheet_of_a_slow_page_is_not_called_complete(lookup, whole):
    lookup.allow_screenshot, lookup.looks = True, fish_bot.Looks(Room(done(url="mxc://example/p", tables=4, whole=whole)), USER)
    assert ("do not call the sheet complete" in lookup.run("screenshot_page", {"url": GUKJA, "tables": True})["note"]) is not whole


@pytest.mark.parametrize("url, looks", [("https://github.com/mkpoli/fish-bot", True), (GUKJA, False)])
def test_tables_need_a_page_of_ours_and_its_reader(lookup, url, looks):
    lookup.allow_screenshot, lookup.looks = True, fish_bot.Looks(Room(), USER) if looks else None
    assert "without tables" in lookup.run("screenshot_page", {"url": url, "tables": True})["error"] and not lookup.pending_images


def test_the_answer_of_that_day_is_sent_back():
    class Tools:
        asked = f"byal laaux feiz，yawj caz {LINK} gij lawz mbouj dwg ryakuji？"

    assert fish_bot._blind_to_page(SAID)
    for said in ("The page is rendered in your browser, so I cannot see the list.", "本鲸看不到那页的内容", "这页打不开"):
        assert fish_bot._blind_to_page(said), said
    for said in ("这个页面在浏览器里渲染得很慢", "在浏览器里跑测试就行了", "这一页上那个略字的第三笔看不到头", "您给的旧书影打不开，我换了新链接", "I can't open the NLC scan, so I checked glyphatlas.org instead.",
                 "想要在页面上看全部，可以点这里", "抓下来是空壳的问题已经修好了。", "请您在页面上自己切换繁体或简体查看。", "这个页面里的图片看不到，字倒是都在", "麻烦您到页面上点「导出」就能下载", "请您直接到页面上看结果", "这页现在列着 258 条，日本的 41 条。", "看过那页了，人的面板也开着", "手机看不清楚的话放大就好", "这个字的第三笔看不到出头"):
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
