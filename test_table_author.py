"""The table 統外字登記, whose author 珍字集覽 has wrong: https://github.com/mkpoli/unencoded-db/issues/676"""

import json

import fish_bot


def answered(monkeypatch, value, **more):
    site = fish_bot.Compendium("https://rare.example/mcp", None)
    monkeypatch.setattr(site, "_send", lambda method, params: {
        "content": [{"type": "text", "text": value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}], **more})
    return site.call("get_record", {"record": "R+0A19"})


def record(title="統外字登記"):
    """R+0A19 on 27 December, with another name."""
    return {"code": "R+0A19", "sightings": [{"title": "难僻字字典", "author": "汤友祥主编", "vias": [
        {"title": title, "author": "某人", "publisher": "腾讯文档", "quote": "上傳者:某人;ids:⿱⿰云云⿰云云;來源:yedict;"}]}]}


def test_nobody_is_named_as_the_author_of_the_table(monkeypatch):
    answer = answered(monkeypatch, record())
    sighting, = answer["result"]["sightings"]
    via, = sighting["vias"]
    assert via["author"] is None and via["quote"].startswith("上傳者:某人"), "who submitted the row stays"
    assert sighting["author"] == "汤友祥主编" and "name nobody as its author" in answer["note"]


def test_other_sources_keep_their_authors(monkeypatch):
    assert answered(monkeypatch, record("另一份表")) == {"result": record("另一份表")}
    assert answered(monkeypatch, "plain text") == {"result": "plain text"}
    assert answered(monkeypatch, "no such record", isError=True) == {"error": "no such record"}
