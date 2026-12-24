"""Han Input edits: what the bot reads, what it sends, and when it refuses."""
import json

import pytest

import fish_bot

ENTRY = {
    "id": "qing-xuan-old", "char": "玄", "tabooForm": "𢆯", "altForms": ["𬺤"], "formIds": {"𢆯": "⿱幺丨", "𬺤": "⿱亠公"},
    "evidence": "secondary", "dynasty": "qing", "ruler": "清聖祖玄燁（康熙）", "rulerEn": "Xuanye", "kind": "component-substitution",
    "omissionZh": "舊本改寫字形", "omissionEn": "Reshaped", "related": [], "sourceId": "zhang-1928", "citation": "張惟驤《歷代諱字譜》",
}
SHIPPED = {
    "data/taboo.json": json.dumps({"entries": [ENTRY]}, ensure_ascii=False),
    "src/radicals.js": "  { id: '102.男', parent: 102, glyph: '男' },\n  { id: '30.㗊', parent: 30, glyph: '㗊' },\n",
}


@pytest.fixture
def han(tmp_path, monkeypatch):
    site = fish_bot.HanInput("https://han.example", "tok")
    rows = {"taboo": [], "radicals": []}
    posted = []
    monkeypatch.setattr(site, "_shipped", SHIPPED.__getitem__)

    def read(url, **_):
        page, after = url.rsplit("page:/", 1)[1].split("&after=")
        return [row for row in rows[page] if row["rev"] > int(after)][:64]

    def post(endpoint, path, token, body, **_):
        posted.append((path, token, body))
        rev = 1 + max((row["rev"] for row in rows[path.rsplit("/", 1)[1]]), default=0)
        rows[path.rsplit("/", 1)[1]].append({"id": body["id"], "rev": rev, "action": body["action"], "data": body["data"]})
        return 200, {"rev": rev}

    monkeypatch.setattr(fish_bot, "_site_json", read)
    monkeypatch.setattr(fish_bot, "_roadmap_post", post)
    lookup = fish_bot.Lookup(None, None, fish_bot.Store(tmp_path / "han.db"), owner="mkpoli", memory=False, han_input=site)
    lookup.allow_roadmap_submit = True
    lookup.caller = "@a:example"
    lookup.rows, lookup.posted = rows, posted
    return lookup


def test_tools_are_offered_only_with_a_token_and_a_direct_request(han, tmp_path):
    names = {tool["name"] for tool in han.specs()}
    assert {"han_input_entries", "edit_han_taboo", "set_han_radical"} <= names
    han.allow_roadmap_submit = False
    names = {tool["name"] for tool in han.specs()}
    assert "han_input_entries" in names and not names & fish_bot.HAN_INPUT_WRITE_TOOLS
    assert "error" in han.run("set_han_radical", {"parent": 44, "glyph": "尾", "split": True, "requested_by": "Misura"})
    plain = fish_bot.Lookup(None, None, fish_bot.Store(tmp_path / "plain.db"), owner="mkpoli", memory=False)
    plain.allow_roadmap_submit = True
    assert not {tool["name"] for tool in plain.specs()} & {"han_input_entries", *fish_bot.HAN_INPUT_WRITE_TOOLS}


def test_a_taboo_edit_keeps_every_field_it_does_not_name(han):
    assert han.run("han_input_entries", {"kind": "taboo", "query": "玄"})["entries"][0]["rev"] == 0
    done = han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 0, "patch": {"kind": "substitution"}})
    assert done["ok"] is True
    assert done["changed"] == {"kind": {"from": "component-substitution", "to": "substitution"}}
    path, token, body = han.posted[0]
    assert (path, token) == ("/api/wiki?topic=page:/taboo", "tok")
    assert (body["id"], body["base"], body["action"]) == ("taboo-qing-xuan-old", 0, "publish")
    kept = {name: ENTRY[name] for name in ("id", "char", "tabooForm", "altForms", "formIds", "evidence", "dynasty", "ruler",
                                           "rulerEn", "omissionZh", "omissionEn", "related")}
    assert body["data"] == {"kind": "taboo", "rule": "substitution", "source": ENTRY["citation"], **kept}
    # The next edit starts from the published revision, and an equal one is not sent.
    assert han.run("han_input_entries", {"kind": "taboo", "query": "𬺤"})["entries"][0]["kind"] == "substitution"
    assert "unchanged" in han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 1, "patch": {"kind": "substitution"}})
    han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 1, "patch": {"omissionEn": "Replaced", "altForms": []}})
    assert han.posted[1][2]["base"] == 1
    assert han.posted[1][2]["data"]["rule"] == "substitution"
    assert han.posted[1][2]["data"]["formIds"] == {"𢆯": "⿱幺丨"}
    # A form that was taken out stays out of the next edit.
    han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 2, "patch": {"omissionEn": "Again"}})
    assert "altForms" not in han.posted[2][2]["data"]


def test_fields_a_record_omits_are_read_as_the_site_shows_them(han):
    data = {"kind": "taboo", "id": "qing-xuan-old", "char": "玄", "tabooForm": "𢆯", "rule": "substitution", "dynasty": "qing",
            "ruler": "清聖祖", "rulerEn": "", "omissionZh": "改", "omissionEn": "", "related": [], "source": "書"}
    han.rows["taboo"].append({"id": "taboo-qing-xuan-old", "rev": 3, "action": "publish", "data": data})
    entry = han.han_input.taboo()["qing-xuan-old"]
    assert (entry["evidence"], entry["formIds"]) == (ENTRY["evidence"], ENTRY["formIds"])
    assert "altForms" not in entry
    data["tabooForm"] = "元"
    assert "formIds" not in han.han_input.taboo()["qing-xuan-old"]


def test_a_new_form_does_not_keep_the_structure_of_the_old_one(han):
    han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 0, "patch": {"ids": "⿱幺丨"}})
    han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 1, "patch": {"tabooForm": "元", "altForms": []}})
    assert han.posted[0][2]["data"]["ids"] == "⿱幺丨"
    assert not {"ids", "altForms"} & set(han.posted[1][2]["data"])


def test_an_edit_keeps_the_wording_and_leaves_an_entry_with_unknown_fields_alone(han, monkeypatch):
    chai = {**ENTRY, "id": "chai", "kind": "decomposition", "wording": "從木從勻", "witnessImg": "/x.webp"}
    ivd = {**ENTRY, "id": "ivd", "ivd": "玄󠄀"}
    shipped = {**SHIPPED, "data/taboo.json": json.dumps({"entries": [chai, ivd]})}
    monkeypatch.setattr(han.han_input, "_shipped", shipped.__getitem__)
    assert han.run("edit_han_taboo", {"id": "chai", "rev": 0, "patch": {"omissionEn": "Spelled out"}})["ok"] is True
    assert (han.posted[0][2]["data"]["rule"], han.posted[0][2]["data"]["wording"]) == ("decomposition", "從木從勻")
    assert "ivd" in han.run("edit_han_taboo", {"id": "ivd", "rev": 0, "patch": {"omissionEn": "x"}})["error"]
    assert len(han.posted) == 1


def test_an_edit_made_since_the_lookup_is_not_overwritten(han):
    han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 0, "patch": {"omissionZh": "他人改過"}})
    for rev in (0, None, "1"):
        refused = han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": rev, "patch": {"omissionZh": "舊文"}})
        assert "look it up again" in refused["error"]
    assert len(han.posted) == 1


@pytest.mark.parametrize("args", [
    {"id": "missing", "patch": {"kind": "blank"}},
    {"id": "qing-xuan-old", "patch": {}},
    {"id": "qing-xuan-old", "rev": 0, "patch": {"witnessImg": "/x.webp"}},
    {"id": "qing-xuan-old", "rev": 0, "patch": {"kind": "改字"}},
    {"id": "qing-xuan-old", "rev": 0, "patch": {"citation": ""}},
    {"id": "qing-xuan-old", "new": True, "patch": {"char": "玄"}},
    {"id": "new-one", "new": True, "patch": {"char": "玄"}},
    {"id": "../x", "patch": {"kind": "blank"}},
])
def test_a_wrong_taboo_edit_is_not_sent(han, args):
    assert "error" in han.run("edit_han_taboo", args)
    assert han.posted == []


def test_radicals_are_split_and_put_back(han):
    done = han.run("set_han_radical", {"parent": 40, "glyph": "𪧇", "split": True, "requested_by": "Misura"})
    assert done["url"] == "https://han.example/radicals?q=40.%F0%AA%A7%87"
    body = han.posted[0][2]
    assert (body["id"], body["base"]) == ("radical-40-2a9c7", 0)
    assert body["data"]["split"] is True and "Misura" in body["data"]["source"]
    assert "set_han_radical" in han.han_input_writes_succeeded
    assert "unchanged" in han.run("set_han_radical", {"parent": 40, "glyph": "𪧇", "split": True, "requested_by": "Misura"})
    # A note written on the page survives a change of the split.
    han.rows["radicals"][0]["data"]["note"] = "說文部首"
    han.run("set_han_radical", {"parent": 40, "glyph": "𪧇", "split": False, "requested_by": "Misura"})
    assert han.posted[-1][2]["data"]["note"] == "說文部首"
    # A listed one goes back under its radical, and a removed record is written over at its revision.
    assert han.run("set_han_radical", {"parent": 102, "glyph": "男", "split": False, "requested_by": "Misura"})["ok"] is True
    assert han.run("han_input_entries", {"kind": "radical", "query": "男"})["split_radicals"] == []
    han.rows["radicals"].append({**han.rows["radicals"][0], "rev": 9, "action": "remove"})
    han.run("set_han_radical", {"parent": 40, "glyph": "𪧇", "split": True, "requested_by": "Misura"})
    assert han.posted[-1][2]["base"] == 9


def test_a_radical_is_written_over_the_revision_it_was_read_at(han, monkeypatch):
    reads = []
    heads = han.han_input.heads
    monkeypatch.setattr(han.han_input, "heads", lambda page: (reads.append(page), heads(page))[1])
    han.run("set_han_radical", {"parent": 44, "glyph": "尾", "split": True, "requested_by": "A"})
    assert reads == ["radicals"]


def test_edits_stop_at_the_hourly_limit_for_one_person(han):
    for number in range(fish_bot.HAN_INPUT_EDITS_PER_PERSON_PER_HOUR):
        han.run("set_han_radical", {"parent": number + 1, "glyph": "尾", "split": True, "requested_by": "A"})
    refused = han.run("set_han_radical", {"parent": 44, "glyph": "尾", "split": True, "requested_by": "A"})
    assert "this hour" in refused["error"]
    han.caller = "@b:example"
    assert han.run("set_han_radical", {"parent": 44, "glyph": "尾", "split": True, "requested_by": "B"})["ok"] is True


def test_a_refused_edit_is_reported_and_does_not_count_as_done(han, monkeypatch):
    monkeypatch.setattr(fish_bot, "_roadmap_post", lambda *a, **k: (409, {"rev": 4}))
    answer = han.run("set_han_radical", {"parent": 44, "glyph": "尾", "split": True, "requested_by": "A"})
    assert "look it up again" in answer["error"]
    assert not han.han_input_writes_succeeded
    act = fish_bot.Act(("已將尾部加到拆分部首啦",), None, "", False)
    assert any("Han Input" in fault for fault in fish_bot.reply_faults(act, han))
    han.han_input_writes_succeeded.add("set_han_radical")
    assert not any("Han Input" in fault for fault in fish_bot.reply_faults(act, han))
