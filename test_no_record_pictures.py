"""While the choice of a picture is being repaired, the server switches pictures on records off."""

import json

import fish_bot
from test_fish_bot import compendium_lookup

PICTURE = "mxc://glyphatlas.org/53786JYDp1ho5YzBq4wxd3HI9uPU6zGL"


def test_a_sighting_is_written_without_its_pictures(tmp_path, monkeypatch):
    monkeypatch.setattr(fish_bot, "RECORD_PICTURES", False)
    lookup, _, store = compendium_lookup(tmp_path, monkeypatch)
    lookup.reply_image_mxc = PICTURE
    answer = lookup.run("rare_add_sighting", {"record": "R+06C2", "place": "第4頁", "pictures": [{"url": PICTURE}],
                                              "vias": [{"author": "x", "pictures": [PICTURE]}]})
    written = json.loads(store.db.execute("SELECT arguments FROM compendium_writes").fetchone()[0])
    assert "error" not in answer and answer["pictures"] == fish_bot.NO_RECORD_PICTURES
    assert "mxc://" not in json.dumps(written) and written["place"] == "第4頁" and written["vias"] == [{"author": "x"}]


def test_pictures_are_not_copied_from_another_sighting(tmp_path, monkeypatch):
    monkeypatch.setattr(fish_bot, "RECORD_PICTURES", False)
    lookup, _, store = compendium_lookup(tmp_path, monkeypatch)
    assert "from_sighting" in lookup.run("rare_add_sighting", {"record": "R+06C2", "from_sighting": 10429})["error"]
    assert not store.db.execute("SELECT count(*) FROM compendium_writes").fetchone()[0]


def test_nothing_is_said_when_no_picture_was_asked_for(tmp_path, monkeypatch):
    monkeypatch.setattr(fish_bot, "RECORD_PICTURES", False)
    lookup, _, _ = compendium_lookup(tmp_path, monkeypatch)
    assert "pictures" not in lookup.run("rare_add_sighting", {"record": "R+06C2", "place": "第4頁"})
