"""Shapes of components (IRG UCV) in the IDS that the bot writes to 珍字集覽."""
import json

import pytest

import fish_bot
import make_variants
from test_own_homework import compendium

SPLIT = "艹\U000e0102"


def test_every_shape_of_a_described_entry_has_a_description():
    entries = fish_bot.variants_data().entries
    for number, shapes in make_variants.SHAPES.items():
        assert len(shapes) == entries[number]["count"], number
        assert len(set(shapes)) == len(shapes), number


@pytest.mark.parametrize(("component", "shape", "written"), [
    ("艹", "兩個十", SPLIT), ("艹", "两个十", SPLIT), ("⺿", "四筆 兩個十", SPLIT), ("艹", "三畫", "艹\U000e0100"),
    ("辶", "兩點", "辶\U000e0100"), ("辶", "两点", "辶\U000e0100"), ("糸", "三點", "糹"), ("", "草字頭 三畫", "艹\U000e0100"),
    ("羊", "出頭", "羊"),
])
def test_a_shape_is_found_by_component_and_words(component, shape, written):
    data = fish_bot.variants_data()
    found = data.lookup(component, shape)["entries"][0]
    fitting = [data.expand(form["write"]) for form in found["forms"] if form.get("fits_the_words")]
    assert fitting == [written]


def test_words_that_fit_two_shapes_leave_the_choice_open():
    found = fish_bot.variants_data().lookup("艹", "斷開")["entries"][0]
    assert found["ucv"] == "152" and [form.get("fits_the_words", False) for form in found["forms"]] == [False, True, True]


def test_an_entry_without_descriptions_says_not_to_choose():
    answer = fish_bot.variants_data().lookup("壬", "")
    assert "do not choose" in answer["note"] and "shape" not in answer["entries"][0]["forms"][0]


def test_every_spelling_stands_as_one_component():
    for entry in fish_bot.variants_data().entries.values():
        for form in entry["forms"]:
            assert fish_bot.validate_ids(f"⿰氵{form['write']}") is None, form
            assert fish_bot.plain_ids(form["write"]) == fish_bot.plain_ids(form["plain"] or form["write"]), form


def written_ids(server):
    return [args["ids"] for name, args in server.calls if name == "add_record"]


@pytest.mark.parametrize(("given", "saved"), [
    ("⿰⿱{UCV152.3}十⿳ㄏㄨㄚ", [f"⿰⿱{SPLIT}十⿳ㄏㄨㄚ"]), (f"⿰⿱{SPLIT}十⿳ㄏㄨㄚ", [f"⿰⿱{SPLIT}十⿳ㄏㄨㄚ"]),
    ("⿰⿱⺿十⿳ㄏㄨㄚ", ["⿰⿱⺿十⿳ㄏㄨㄚ"]), ("⿺{UCV245.3}木", ["⿺&GW-u8fb6-t;木", "⿺辶木"]),
])
def test_a_shape_reaches_the_record_as_it_was_given(tmp_path, monkeypatch, given, saved):
    lookup, server = compendium(tmp_path, monkeypatch)
    monkeypatch.setattr(fish_bot, "_download", lambda url, limit: b"")
    assert "error" not in lookup.run("rare_add_record", {"ids": [given], "sightings": [{"place": "p"}]})
    assert written_ids(server) == [saved]


@pytest.mark.parametrize(("ids", "why"), [
    ("⿰⿱艹\U000e0117十木", "no shape"), ("⿰⿱⿰十十十⿳ㄏㄨㄚ", "UCV152.3"), ("⿱{UCV152.9}木", "not a listed shape"),
])
def test_made_up_shapes_are_not_written(tmp_path, monkeypatch, ids, why):
    lookup, server = compendium(tmp_path, monkeypatch)
    lookup.shown = "入珍，草字頭斷開的那種"
    assert why in json.dumps(lookup.run("rare_add_record", {"ids": [ids], "sightings": [{"place": "p"}]}), ensure_ascii=False)
    assert not written_ids(server)
    if "UCV152.3" == why:
        lookup.shown = f"入珍 {ids}"
        assert "error" not in lookup.run("rare_add_record", {"ids": [ids], "sightings": [{"place": "p"}]})


def test_the_drawing_of_a_shaped_record_is_posted(tmp_path, monkeypatch):
    lookup, _ = compendium(tmp_path, monkeypatch)
    asked = []
    monkeypatch.setattr(fish_bot, "_download", lambda url, limit: asked.append(url) or b"png")
    monkeypatch.setattr(fish_bot, "_image_dimensions", lambda data: (1200, 630))
    assert "drawing" in lookup.run("rare_add_record", {"ids": ["⿱{UCV152.3}木"], "sightings": [{"place": "p"}]})
    assert asked == ["https://rare.example/zh-Hant/R+20A5/card.png"]
    assert [image[2:] for image in lookup.pending_images] == [("rare-R20A5.png", 1200, 630)]
    lookup.run("rare_add_record", {"ids": ["⿱艹木"], "sightings": [{"place": "p"}]})
    assert len(asked) == 1


def test_a_search_by_the_plain_component_finds_the_shaped_record(tmp_path, monkeypatch):
    lookup, _ = compendium(tmp_path, monkeypatch)
    similar = [{"code": "R+20A7", "ids": "⿰⿱⺿十⿳ㄏㄨㄚ"}, {"code": "R+1064", "ids": "⿰木⿱⿱艹冖⿵几十"}]
    monkeypatch.setattr(lookup.compendium, "call", lambda *_: {"result": {"same": [], "similar": similar}})
    found = lookup.run("rare_search_records", {"query": "⿰⿱艹十⿳ㄏㄨㄚ"})["result"]
    assert [one["code"] for one in found["records"]] == ["R+20A7"] and [one["code"] for one in found["similar"]] == ["R+1064"]


def test_the_catalogues_ids_annotation_keeps_the_shape():
    text = f"入珍 ⿰⿱{SPLIT}十⿳ㄏㄨㄚ 謝謝"
    assert fish_bot._annotate_ids(text) == (f"入珍 <ids>⿰⿱{SPLIT}十⿳ㄏㄨㄚ</ids> 謝謝", [f"⿰⿱{SPLIT}十⿳ㄏㄨㄚ"])


@pytest.mark.parametrize(("ids", "plain"), [
    ("⿰&GW-u8fb6-t;木", "⿰辶木"), ("⿰&GW-u2ff1-u516b-u5902-04;木", "⿰&GW-u2ff1-u516b-u5902-04;木"),
    ("⿰&GW-u8fb6x;木", "⿰&GW-u8fb6x;木"), ("⿰&GW-u534a 不是字;木", "⿰&GW-u534a 不是字;木"),
])
def test_only_a_name_that_starts_from_a_character_has_a_plain_form(ids, plain):
    assert fish_bot.plain_ids(ids) == plain


def test_prose_and_a_second_selector_end_an_ids():
    assert fish_bot._annotate_ids("⿰&GW-u534a 不是字;木")[1] == []
    assert fish_bot._annotate_ids("⿰艹\U000e0100\U000e0102木")[1] == []


def test_the_plain_form_beside_a_shape_changes_nothing_else():
    shaped = fish_bot.Lookup._shaped_ids
    assert shaped(["⿰{UCV245.3}⺿"]) == ["⿰&GW-u8fb6-t;⺿", "⿰辶⺿"]
    assert len(shaped(["⿰{UCV245.3}木", *(f"⿰木{chr(0x4E00 + n)}" for n in range(19))])) == 20
    assert all("⿱木" not in one for one in shaped(["⿰{UCV429.1}木"]))


def test_a_shape_the_member_wrote_with_parts_is_kept(tmp_path, monkeypatch):
    lookup, server = compendium(tmp_path, monkeypatch)
    monkeypatch.setattr(fish_bot, "_download", lambda url, limit: b"")
    lookup.shown = "上面是⿰十十，下面是木"
    assert "error" not in lookup.run("rare_add_record", {"ids": ["⿱⿰十十木"], "sightings": [{"place": "p"}]})
    assert written_ids(server) == [["⿱⿰十十木"]]
