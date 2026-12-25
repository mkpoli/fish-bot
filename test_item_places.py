"""Where the characters of a posted picture stand in their books, asked for in #中文 on 2026-12-25:
「你这图里A只有字头 没有释文 那你能说出他的所在卷册 页 行 之类的吗」."""
import pytest

import fish_bot
from test_fish_bot import ROOM, USER, make_bot

ITEMS = [{"n": "A", "now": "免", "to": "兔", "found": "a dot", "places": [
    {"page": "pianhai-npm-chenghua:222", "box": [1, 2, 3, 4], "line": 15, "nth": 2, "id": "aq4g0000", "reading": "他故切", "gloss": "毛可為筆"}]}]
RECORD = {"document_title": "改併五音類聚四聲篇海卷六（明成化刊本，國立故宮博物院藏）", "holder": "國立故宮博物院", "seq": 221}
LINK = "https://glyphatlas.org/zh-Hant/pages/pianhai-npm-chenghua:222?crop=aq4g0000"


def picture(event_id, items, ts, *, sender=USER, url="mxc://glyphatlas.org/one"):
    return {"type": "m.room.message", "event_id": event_id, "sender": sender, "origin_server_ts": ts,
            "content": {"msgtype": "m.image", "body": "sheet-1.png", "url": url, fish_bot.PLACES_KEY: items}}


@pytest.fixture
def lookup(tmp_path, monkeypatch):
    bot, _, store = make_bot(tmp_path)
    monkeypatch.setattr(fish_bot, "_site_json", lambda url, **_: RECORD if url.endswith("/atlas/pages/pianhai-npm-chenghua%3A222") else {})
    found = fish_bot.Lookup(None, None, store, owner="mkpoli", memory=False)
    found.here = ROOM
    return bot, found


def test_an_item_is_found_in_the_newest_picture_that_has_it(lookup):
    bot, found = lookup
    bot.ingest(ROOM, picture("$old", [{"n": "A", "places": [{"page": "x:1", "line": 1}]}], 1_000), backfilled=False)
    bot.ingest(ROOM, picture("$new", ITEMS, 2_000), backfilled=False)
    bot.ingest(ROOM, picture("$b", [{"n": "B", "places": [{"page": "x:1"}]}], 3_000), backfilled=False)
    answer = found.run("item_place", {"item": "a"})
    assert answer["places"] == [{"book": RECORD["document_title"], "holder": "國立故宮博物院", "page": 222, "line_from_the_right": 15,
                                 "headword_in_line": 2, "反切": "他故切", "釋文": "毛可為筆", "link": LINK}]
    assert "2 pictures" in answer["note"]


def test_the_picture_replied_to_decides(lookup):
    bot, found = lookup
    bot.ingest(ROOM, picture("$one", ITEMS, 1_000), backfilled=False)
    bot.ingest(ROOM, picture("$two", [{"n": "A", "places": [{"page": "x:1"}]}], 2_000, url="mxc://glyphatlas.org/two"), backfilled=False)
    found.reply_image_mxc = "mxc://glyphatlas.org/one"
    assert found.run("item_place", {"item": "A"})["places"][0]["link"] == LINK


def test_an_unknown_item_is_not_guessed(lookup):
    bot, found = lookup
    bot.ingest(ROOM, picture("$someone", ITEMS, 1_000, sender="@other:example"), backfilled=False)
    assert "never guess" in found.run("item_place", {"item": "A"})["error"]
    bot.ingest("!elsewhere:example", picture("$far", ITEMS, 1_000), backfilled=False)
    assert "error" in found.run("item_place", {"item": "A"})


def test_a_crop_leads_to_its_page_and_says_what_is_not_recorded(lookup, monkeypatch):
    _, found = lookup
    monkeypatch.setattr(fish_bot, "_site_get", lambda url, **_: (200, {}, b'<a href="/zh-Hant/pages/pianhai-npm-chenghua%3A222?crop=aq4g0000">'))
    place = found.run("item_place", {"crop": "https://glyphatlas.org/zh-Hant/crop/aq4g0000"})["places"][0]
    assert place["page"] == 222 and place["link"] == LINK and place["not_recorded"] == ["line", "釋文"]


@pytest.mark.parametrize("value", [None, "x", [None], [{"n": 1}], [{"n": 1, "places": ["x", {}]}], [{"places": [{"page": "x:1"}]}]])
def test_a_malformed_list_is_left_out(value):
    assert fish_bot._place_items(value) == []
