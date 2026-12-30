"""Whenever 大肥魚 cites another book/edition in chat or adds a book sighting to 珍字集覽, attach an image."""

import types

import pytest

import fish_bot
from test_fish_bot import COMPENDIUM_TOOLS, PNG, ROOM, USER, FakeMatrix, act, compendium_lookup


def _fake_lookup(*, asked: str = "", pending_images: list | None = None, book_images_queued: int = 0):
    return types.SimpleNamespace(
        asked=asked,
        ran=[],
        evidence=[],
        pending_images=list(pending_images or []),
        book_images_queued=book_images_queued,
        pictures_shown=0,
        pictures_refused=False,
        may_write=False,
        allow_roadmap_submit=False,
        allow_screenshot=True,
    )


def test_zh_taiping_guangji_other_editions_without_image_is_flagged():
    asked = "太平廣記卷第五十五　神僊五十五 《蔡少霞》条第7行查下这个字"
    reply = (
        "赤霓老师，查到了：这字出自《太平广记》卷五十五〈蔡少霞〉里「遂为鹿幘人促之」的「幘」，"
        "此刻本字形是左阝右责的 ⿰阝責，本鲸已收进珍字集览：R+21DE https://rare.glyphatlas.org/R+21DE 。"
        "通行本和四库本都作「幘」（⿰巾責）。"
    )
    faults = fish_bot.reply_faults(act(reply), _fake_lookup(asked=asked), request=asked)
    assert any("通行本" in f and "四库本" in f and "show_glyph_images" in f for f in faults)


def test_other_book_title_with_form_claim_without_image_is_flagged():
    asked = "查下这个字"
    reply = "《玉篇》里也收录了这个字，写作「𠂤」。"
    faults = fish_bot.reply_faults(act(reply), _fake_lookup(asked=asked), request=asked)
    assert any("《玉篇》" in f for f in faults)


def test_same_book_trad_simp_and_demonstrative_copy_not_flagged():
    asked = "太平廣記卷第五十五 《蔡少霞》条第7行查下这个字"
    reply = "这字出自《太平广记》卷五十五〈蔡少霞〉，此刻本字形作 ⿰阝責，已收入珍字集览 R+21DE。"
    faults = fish_bot.reply_faults(act(reply), _fake_lookup(asked=asked), request=asked)
    assert not any("without posting its image" in f for f in faults)


def test_book_image_queued_satisfies_other_edition_check():
    asked = "太平廣記卷第五十五查下这个字"
    reply = "通行本和四库本都作「幘」，附上字谱切图。"
    lookup = _fake_lookup(asked=asked, pending_images=[(PNG, "image/png", "glyph-5E58-sheet.png", 10, 10)], book_images_queued=1)
    faults = fish_bot.reply_faults(act(reply), lookup, request=asked)
    assert not any("without posting its image" in f for f in faults)


def test_synthetic_ids_card_does_not_satisfy_book_image_check():
    asked = "太平廣記卷第五十五查下这个字"
    reply = "通行本和四库本都作「幘」。"
    lookup = _fake_lookup(asked=asked, pending_images=[(PNG, "image/png", "rare-R21DE.png", 10, 10)], book_images_queued=0)
    faults = fish_bot.reply_faults(act(reply), lookup, request=asked)
    assert any("通行本" in f for f in faults)


def test_no_scan_disclaimer_passes_without_image():
    asked = "太平廣記卷第五十五查下这个字"
    reply = "此刻本作 ⿰阝責；通行本与四库本手头未检得书影，暂不据文字版断言。"
    faults = fish_bot.reply_faults(act(reply), _fake_lookup(asked=asked), request=asked)
    assert not any("without posting its image" in f for f in faults)


@pytest.mark.parametrize("asked, reply", [
    ("《唐才子傳》是誰寫的？", "《唐才子传》是元人辛文房写的，共十卷。"),
    ("查下「東」的反切", "《廣韻》卷一東韻「東」，德紅切。"),
    ("把《說文解字》加進路線圖", "《說文解字》已加入路線圖。"),
    ("《說文解字》是誰寫的？", "《說文解字》的作者是許慎。"),
    ("系統設定怎麼讀取？", "其他版本會從快取讀取設定。"),
])
def test_non_comparison_book_mentions_are_not_flagged(asked, reply):
    faults = fish_bot.reply_faults(act(reply), _fake_lookup(asked=asked), request=asked)
    assert not any("without posting its image" in f for f in faults)


def test_codex_review_regressions_chat_faults():
    # Per-sentence disclaimer: disclaiming 《玉篇》 does not excuse 《說文》 in the next sentence.
    f1 = fish_bot.reply_faults(act("《玉篇》未檢得書影。《說文》寫作「東」。"), _fake_lookup(asked="查下這個字"), request="查下這個字")
    assert any("《說文》" in f and "《玉篇》" not in f for f in f1)

    # Positive availability statement ("手頭有書影") must NOT match the no-scan disclaimer.
    f2 = fish_bot.reply_faults(act("《玉篇》手頭有書影，寫作「東」。"), _fake_lookup(asked="查下這個字"), request="查下這個字")
    assert any("《玉篇》" in f for f in f2)

    # Diagram image does NOT count as a book page/crop image.
    lk_diag = _fake_lookup(asked="查下這個字", pending_images=[(PNG, "image/png", "diagram.png", 10, 10)], book_images_queued=0)
    f3 = fish_bot.reply_faults(act("《玉篇》寫作「東」。"), lk_diag, request="查下這個字")
    assert any("《玉篇》" in f for f in f3)

    # Explicit multi-book comparison request still requires images.
    f4 = fish_bot.reply_faults(act("《玉篇》作「東」，《說文》作「東」。"), _fake_lookup(asked="比較《玉篇》和《說文》"), request="比較《玉篇》和《說文》")
    assert any("《玉篇》" in f and "《說文》" in f for f in f4)


def test_codex_review_regressions_compendium_guards(comp):
    lookup, _, store = comp
    # Foreign image stripped from sighting 2 must NOT bypass the pictureless book-sighting check.
    foreign_mxc = "mxc://example/other_talk"
    store.add_event("$other", ROOM, "@qq_2:example", 1_798_500_000_000, "[image] old.jpg", "m.image", backfilled=False, media=foreign_mxc)
    store.add_event("$ask", ROOM, "@qq_1:example", 1_798_587_059_000, "入珍", "m.text", backfilled=False)
    lookup.caller = "@qq_1:example"
    lookup.request_events = ["$ask"]
    res = lookup.run("rare_add_record", {
        "ids": ["⿰阝責"],
        "sightings": [
            {"title": "太平廣記", "place": "明刻本卷五十五", "pictures": [{"url": "https://example.org/p1.png"}]},
            {"title": "四庫全書本太平廣記", "place": "卷五十五", "pictures": [{"url": foreign_mxc}]},
        ],
    })
    assert "error" in res and "四庫全書本太平廣記" in res["error"]

    # Place naming a book + volume without 《》 or title still requires a picture.
    res_vol = lookup.run("rare_add_record", {
        "ids": ["⿰阝責"],
        "sightings": [{"place": "太平廣記卷五十五"}],
    })
    assert "error" in res_vol and "without a picture" in res_vol["error"]

    # Unrelated photo posted by ANOTHER user just before a web citation must NOT be demanded.
    lunch_mxc = "mxc://example/lunch"
    store.add_event("$lunch", ROOM, "@qq_other:example", 1_798_587_050_000, "[image] lunch.jpg", "m.image", backfilled=False, media=lunch_mxc)
    store.add_event("$web", ROOM, "@qq_1:example", 1_798_587_059_000, "加這個網頁的字", "m.text", backfilled=False)
    lookup.caller = "@qq_1:example"
    lookup.request_events = ["$web"]
    ok_web = lookup.run("rare_add_record", {
        "ids": ["⿰阝責"],
        "sightings": [{"url": "https://example.org/article/1"}],
    })
    assert "error" not in ok_web


@pytest.fixture
def comp(tmp_path, monkeypatch):
    monkeypatch.setattr("test_fish_bot.COMPENDIUM_TOOLS", [*COMPENDIUM_TOOLS, {
        "name": "add_record", "description": "Add a record", "annotations": {"readOnlyHint": False},
        "inputSchema": {"type": "object", "properties": {"ids": {"type": "array", "items": {"type": "string"}}, "sightings": {"type": "array"}}}},
    ])
    lookup, server, store = compendium_lookup(tmp_path, monkeypatch)
    lookup.bot_user_id = USER
    lookup.matrix = FakeMatrix()
    lookup.matrix.download = lambda _mxc: PNG
    return lookup, server, store


def test_book_sighting_without_picture_is_refused(comp):
    lookup, _, _ = comp
    res = lookup.run("rare_add_record", {
        "ids": ["⿰阝責"],
        "sightings": [{"title": "太平廣記", "place": "卷五十五"}],
    })
    assert "error" in res and "without a picture" in res["error"] and "太平廣記" in res["error"]

    res2 = lookup.run("rare_add_sighting", {
        "record": "R+21DE",
        "place": "《太平廣記》四庫全書本卷五十五",
    })
    assert "error" in res2 and "without a picture" in res2["error"]


def test_second_book_sighting_without_picture_is_refused(comp):
    lookup, _, _ = comp
    res = lookup.run("rare_add_record", {
        "ids": ["⿰阝責"],
        "sightings": [
            {"title": "太平廣記", "place": "明刻本卷五十五", "pictures": [{"url": "https://example.org/p1.png"}]},
            {"title": "四庫全書本太平廣記", "place": "卷五十五"},
        ],
    })
    assert "error" in res and "四庫全書本太平廣記" in res["error"]


def test_book_sighting_with_picture_or_from_sighting_succeeds(comp):
    lookup, _, _ = comp
    ok_pic = lookup.run("rare_add_record", {
        "ids": ["⿰阝責"],
        "sightings": [{"title": "太平廣記", "place": "卷五十五", "pictures": [{"url": "https://example.org/p1.png"}]}],
    })
    assert "error" not in ok_pic

    ok_reuse = lookup.run("rare_add_sighting", {
        "record": "R+21DE",
        "title": "太平廣記",
        "from_sighting": 10680,
    })
    assert "error" not in ok_reuse


def test_separate_thread_image_is_required_on_add_record(comp):
    lookup, _, store = comp
    mxc = "mxc://example/scan1"
    store.add_event("$img1", ROOM, "@qq_1:example", 1_798_587_050_000, "[image] scan.jpg", "m.image", backfilled=False, media=mxc)
    store.add_event("$txt1", ROOM, "@qq_1:example", 1_798_587_059_000, "查下这个字，入珍", "m.text", backfilled=False)
    lookup.caller = "@qq_1:example"
    lookup.request_events = ["$txt1"]
    refused = lookup.run("rare_add_record", {
        "ids": ["⿰阝責"],
        "sightings": [{"place": "第7行"}],
    })
    assert "error" in refused and mxc in refused["error"]

    accepted = lookup.run("rare_add_record", {
        "ids": ["⿰阝責"],
        "sightings": [{"place": "第7行", "pictures": [{"url": mxc}]}],
    })
    assert "error" not in accepted
