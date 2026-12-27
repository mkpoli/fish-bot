"""Han Input edits: what the bot reads, what it sends, and when it refuses."""
import json
import re
import urllib.parse

import pytest

import fish_bot

ENTRY = {
    "id": "qing-xuan-old", "char": "玄", "tabooForm": "𢆯", "altForms": ["𬺤"], "formIds": {"𢆯": "⿱幺丨", "𬺤": "⿱亠公"},
    "evidence": "secondary", "dynasty": "qing", "ruler": "清聖祖玄燁（康熙）", "rulerEn": "Xuanye", "kind": "component-substitution",
    "omissionZh": "舊本改寫字形", "omissionEn": "Reshaped", "sourceId": "zhang-1928", "citation": "張惟驤《歷代諱字譜》",
}
SHIPPED = {
    "data/taboo.json": json.dumps({"entries": [ENTRY]}, ensure_ascii=False),
    "src/radicals.js": "  { id: '102.男', parent: 102, glyph: '男' },\n  { id: '30.㗊', parent: 30, glyph: '㗊' },\n",
    "app/public/charsets/dialect_rows.json": json.dumps([
        {"id": "row-1", "char": "冇", "ids": "⿵冂一", "sets": ["dialect_guan", "dialect_yue"], "def": "没有", "readings": [["武漢", "mau˧"]]},
        {"id": "row-2", "char": "", "ids": "⿱十八", "sets": ["dialect_wu"], "def": "姓", "readings": [["金華", "tɛ˥"]], "note": "即戴"},
    ], ensure_ascii=False),
    "data/music.json": json.dumps({
        "sources": [{"id": "l2-22-206", "shortLabel": "L2/22-206", "label": "陳永聰（2022）UTC L2/22-206"}],
        "entries": [{"id": "ll-jia", "system": "lulu", "subsystem": "yuljabo", "char": "㣣", "variants": ["夾"], "reading": "hyeop",
                     "pitch": "下倍夾鐘", "roleZh": "低兩八度", "roleEn": "Two octaves lower", "sourceId": "l2-22-206"}],
    }, ensure_ascii=False),
    "data/music-jianzi.json": json.dumps([{"id": "jz-1", "system": "jianzi", "subsystem": "initial", "ids": "⿱艹乚", "reading": "",
                                           "pitch": "散", "roleZh": "", "roleEn": "", "sourceId": "l2-22-206"}], ensure_ascii=False),
    "src/music.js": "export const MUSIC_SUBSYSTEMS = {\n  jianzi: ['initial'],\n  lulu: ['twelve-lulu', 'yuljabo'],\n}\n",
    "messages/zh-Hant.json": json.dumps({"music.system.lulu": "律呂", "music.subsystem.yuljabo": "律字譜八度"}, ensure_ascii=False),
}


@pytest.fixture
def han(tmp_path, monkeypatch):
    site = fish_bot.HanInput("https://han.example", "tok")
    rows = {"taboo": [], "radicals": [], "dialects": [], "music": []}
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
    # A page of the source was opened in the turn, and time passes between the edits.
    lookup.pages_read = ["清聖祖玄燁（康熙）：「玄」字缺末筆，亦作「元」，「絃」同"]
    monkeypatch.setattr(fish_bot, "TABLE_WAIT_MS", 0)
    return lookup


def test_tools_are_offered_only_with_a_token_and_a_direct_request(han, tmp_path):
    names = {tool["name"] for tool in han.specs()}
    assert {"han_input_entries", *fish_bot.HAN_INPUT_WRITE_TOOLS} <= names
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
                                           "rulerEn", "omissionZh", "omissionEn")}
    assert body["data"] == {"kind": "taboo", "rule": "substitution", "source": ENTRY["citation"], "change": [], "avoids": "", **kept}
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
    shipped = {**SHIPPED, "data/taboo.json": json.dumps({"entries": [chai, ivd]}), "worker/wiki.js": VALIDATOR}
    monkeypatch.setattr(han.han_input, "_shipped", shipped.__getitem__)
    assert han.run("edit_han_taboo", {"id": "chai", "rev": 0, "patch": {"omissionEn": "Spelled out"}})["ok"] is True
    assert (han.posted[0][2]["data"]["rule"], han.posted[0][2]["data"]["wording"]) == ("decomposition", "從木從勻")
    assert "ivd" in han.run("edit_han_taboo", {"id": "ivd", "rev": 0, "patch": {"omissionEn": "x"}})["error"]
    assert len(han.posted) == 1


XIAN = {**ENTRY, "id": "xian", "char": "絃", "tabooForm": "𬗌", "altForms": [], "formIds": {}, "kind": "stroke-omission", "avoids": "玄",
        "change": [{"part": "玄", "lost": "丶", "at": "last"}], "omissionZh": "", "omissionEn": ""}
VALIDATOR = """
  if (data.kind === 'taboo' && topic === 'page:/taboo' && /^taboo-[\\w-]{1,100}$/.test(id)) {
    const { char, tabooForm, rule, change, avoids, seal } = data
"""


@pytest.fixture
def xian(han, monkeypatch):
    shipped = {**SHIPPED, "data/taboo.json": json.dumps({"entries": [XIAN]}), "worker/wiki.js": VALIDATOR}
    monkeypatch.setattr(han.han_input, "_shipped", shipped.__getitem__)
    han.shipped = shipped
    return han


def test_an_edit_keeps_the_method_and_the_character_avoided(xian):
    shown = xian.run("han_input_entries", {"kind": "taboo", "query": "絃"})["entries"][0]
    assert (shown["change"], shown["avoids"]) == (XIAN["change"], "玄")
    assert xian.run("edit_han_taboo", {"id": "xian", "rev": 0, "patch": {"evidence": "primary"}})["ok"] is True
    assert (xian.posted[0][2]["data"]["change"], xian.posted[0][2]["data"]["avoids"]) == (XIAN["change"], "玄")


def test_the_method_and_the_character_avoided_are_changed_and_cleared(xian):
    steps = [{"part": "玄", "to": " 𤣥 ", "at": ""}]
    done = xian.run("edit_han_taboo", {"id": "xian", "rev": 0, "patch": {"kind": "component-substitution", "change": steps, "avoids": "弦"}})
    assert done["changed"]["change"] == {"from": XIAN["change"], "to": [{"part": "玄", "to": "𤣥"}]}
    assert xian.posted[0][2]["data"]["avoids"] == "弦"
    xian.run("edit_han_taboo", {"id": "xian", "rev": 1, "patch": {"change": [], "avoids": ""}})
    # The site shows the shipped values again unless the record says there are none.
    assert (xian.posted[1][2]["data"]["change"], xian.posted[1][2]["data"]["avoids"]) == ([], "")
    assert not {"change", "avoids"} & set(xian.han_input.taboo()["xian"])


def test_the_remarks_are_cleared_together(han):
    for name in ("omissionZh", "omissionEn"):
        assert "together" in han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 0, "patch": {name: ""}})["error"]
    assert han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 0, "patch": {"omissionZh": "", "omissionEn": ""}})["ok"] is True
    assert (han.posted[0][2]["data"]["omissionZh"], han.posted[0][2]["data"]["omissionEn"]) == ("", "")
    assert han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 1, "patch": {"omissionZh": "新註", "omissionEn": ""}})["ok"] is True


def test_a_new_form_or_kind_needs_the_method_said_again(xian):
    for patch in ({"tabooForm": ""}, {"kind": "substitution"}):
        assert "give change" in xian.run("edit_han_taboo", {"id": "xian", "rev": 0, "patch": patch})["error"]
    assert xian.run("edit_han_taboo", {"id": "xian", "rev": 0, "patch": {"tabooForm": "", "change": XIAN["change"]}})["ok"] is True
    assert len(xian.posted) == 1


@pytest.mark.parametrize("patch", [
    {"change": "缺末筆"},
    {"change": [{"lost": "丶"}] * 5},
    {"change": ["丶"]},
    {"change": [{"part": "玄"}]},
    {"change": [{"part": "玄", "lost": "丶", "to": "𤣥"}]},
    {"change": [{"to": "𤣥"}]},
    {"change": [{"part": "玄", "to": "𤣥", "at": "last"}]},
    {"change": [{"lost": "丶", "at": "末筆"}]},
    {"change": [{"lost": "丶" * 13}]},
    {"change": [{"lost": 1}]},
    {"change": [{"lost": "丶", "where": "last"}]},
    {"avoids": "玄朗"},
    {"avoids": ["玄"]},
    {"avoids": "絃"},
])
def test_a_method_the_site_would_refuse_is_not_sent(xian, patch):
    assert "error" in xian.run("edit_han_taboo", {"id": "xian", "rev": 0, "patch": patch})
    assert xian.posted == []


def test_an_older_record_shows_the_shipped_method_while_it_still_fits(xian):
    data = {"kind": "taboo", "id": "xian", "char": "絃", "tabooForm": "𬗌", "rule": "stroke-omission", "dynasty": "qing",
            "ruler": "清聖祖", "related": ["玄"], "source": "書"}
    xian.rows["taboo"].append({"id": "taboo-xian", "rev": 3, "action": "publish", "data": data})
    entry = xian.han_input.taboo()["xian"]
    assert (entry["change"], entry["avoids"]) == (XIAN["change"], "玄")
    assert "related" not in entry
    data["rule"] = "substitution"
    entry = xian.han_input.taboo()["xian"]
    assert "change" not in entry and entry["avoids"] == "玄"
    data["char"] = "弦"
    assert "avoids" not in xian.han_input.taboo()["xian"]


def test_a_field_new_to_the_bot_goes_back_unchanged_when_the_site_stores_it(xian):
    seal = {"style": ["zhuanshu"], "note": ""}
    xian.shipped["data/taboo.json"] = json.dumps({"entries": [{**XIAN, "seal": seal}]})
    assert xian.run("edit_han_taboo", {"id": "xian", "rev": 0, "patch": {"evidence": "primary"}})["ok"] is True
    assert xian.posted[0][2]["data"]["seal"] == seal
    assert "seal" in xian.run("edit_han_taboo", {"id": "xian", "rev": 1, "patch": {"seal": {}}})["error"]
    # When the validator cannot be read, nothing is taken for stored.
    xian.shipped["worker/wiki.js"] = "export {}"
    assert "seal" in xian.run("edit_han_taboo", {"id": "xian", "rev": 1, "patch": {"evidence": "secondary"}})["error"]
    assert len(xian.posted) == 1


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
    assert reads == ["radicals", "radicals"]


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


ROW = {"key": "⿰扌冇", "varieties": ["官話"], "readings": [["石首", "mau"]], "def": "丟", "note": "西南官話", "source": "《石首方志》（1958）頁26"}


def test_a_dialect_character_is_added_once(han):
    done = han.run("edit_han_dialect", {"patch": ROW})
    assert (done["ok"], done["url"]) == (True, "https://han.example/dialects")
    path, _, body = han.posted[0]
    assert path == "/api/wiki?topic=page:/dialects"
    assert (body["base"], body["action"]) == (0, "publish")
    assert re.fullmatch(r"new-[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", body["id"])
    assert body["data"] == {"kind": "dialect", "key": "⿰扌冇", "sets": ["dialect_guan"], "readings": [["石首", "mau"]],
                            "def": "丟", "note": "西南官話", "source": "《石首方志》（1958）頁26"}
    found = han.run("han_input_entries", {"kind": "dialect", "query": "⿰扌冇"})
    assert found["rows"] == [{"id": body["id"], "rev": 1, **ROW}]
    # The same use again, even with another source, points at the row that is there.
    assert body["id"] in han.run("edit_han_dialect", {"patch": {**ROW, "source": "另一書"}})["unchanged"]
    assert len(han.posted) == 1
    two = [["石首", "mau"], ["荊州", "mau"]]
    assert han.run("edit_han_dialect", {"id": body["id"], "rev": 1, "patch": {"readings": two}})["ok"] is True
    assert body["id"] in han.run("edit_han_dialect", {"patch": {**ROW, "readings": two[::-1]}})["unchanged"]
    assert len(han.posted) == 2
    # Another branch is a use of its own, and a note alone is enough for a row.
    assert han.run("edit_han_dialect", {"patch": {**ROW, "readings": two, "note": "江淮官話"}})["ok"] is True
    assert han.run("edit_han_dialect", {"patch": {**ROW, "key": "⿰扌毛", "readings": [], "def": ""}})["ok"] is True
    assert han.run("edit_han_dialect", {"patch": {**ROW, "key": "冇"}})["url"] == "https://han.example/dialects?c=5187"


def test_a_dialect_edit_keeps_every_field_it_does_not_name(han):
    entry = han.run("han_input_entries", {"kind": "dialect", "query": "冇"})["rows"][0]
    assert (entry["id"], entry["rev"], entry["varieties"]) == ("row-1", 0, ["官話", "粵語"])
    done = han.run("edit_han_dialect", {"id": "row-1", "rev": 0, "patch": {"def": " 沒有 ", "source": "《書》"}})
    assert done["changed"]["def"] == {"from": "没有", "to": "沒有"}
    assert han.posted[0][2]["id"] == "row-1"
    assert han.posted[0][2]["data"] == {"kind": "dialect", "key": "冇", "sets": ["dialect_guan", "dialect_yue"],
                                        "readings": [["武漢", "mau˧"]], "def": "沒有", "note": "", "source": "《書》"}
    assert "look it up again" in han.run("edit_han_dialect", {"id": "row-1", "rev": 0, "patch": {"def": "無"}})["error"]
    assert "unchanged" in han.run("edit_han_dialect", {"id": "row-1", "rev": 1, "patch": {"def": "沒有"}})
    # A removed edit shows the shipped row again, and the next edit is written over the removal.
    han.rows["dialects"].append({**han.rows["dialects"][0], "rev": 7, "action": "remove"})
    entry = han.run("han_input_entries", {"kind": "dialect", "query": "row-1"})["rows"][0]
    assert (entry["rev"], entry["def"]) == (7, "没有")


@pytest.mark.parametrize("args", [
    {"patch": {}},
    {"patch": {**ROW, "source": " "}},
    {"patch": {**ROW, "key": ""}},
    {"patch": {**ROW, "key": "⿰扌"}},
    {"patch": {**ROW, "varieties": ["西南官話"]}},
    {"patch": {**ROW, "varieties": []}},
    {"patch": {**ROW, "readings": ["mau"]}},
    {"patch": {**ROW, "readings": [["石首", ""]]}},
    {"patch": {**ROW, "readings": [], "def": "", "note": ""}},
    {"patch": {**ROW, "char": "冇"}},
    {"id": "row-9", "rev": 0, "patch": {"def": "無"}},
    {"id": "row-1", "patch": {"def": "無", "source": "書"}},
    {"id": "row-1", "rev": 0, "patch": {"def": "無"}},
])
def test_a_wrong_dialect_edit_is_not_sent(han, args):
    assert "error" in han.run("edit_han_dialect", args)
    assert han.posted == []


@pytest.mark.parametrize(("reply", "claimed"), [
    ("已將這個字加到方言字啦", True),
    ("已將這個字加進方言字頁啦", True),
    ("這個字《漢語方言字典》已收錄", False),
    ("這個方言字原書已經寫明讀音", False),
])
def test_a_claimed_dialect_edit_needs_one(han, reply, claimed):
    act = fish_bot.Act((reply,), None, "", False)
    assert any("Han Input" in fault for fault in fish_bot.reply_faults(act, han)) is claimed


@pytest.mark.parametrize(("entry", "labels", "line"), [
    ({"kind": "stroke-omission", "change": [{"part": "心", "to": "丆"}, {"part": "丁", "lost": "亅", "at": "last"}]}, ["改旁", "缺筆"],
     "「心」改作「丆」，「丁」缺末筆「亅」"),
    ({"kind": "component-omission", "change": [{"part": "心", "to": "丆"}, {"lost": "丁"}]}, ["改旁", "省旁"], "「心」改作「丆」，省「丁」"),
    ({"kind": "stroke-omission", "change": [{"part": "襄", "lost": "丿乀", "at": "last2"}]}, ["缺筆"], "「襄」缺末兩筆「丿」「乀」"),
    ({"kind": "stroke-omission", "alsoKinds": ["substitution"]}, ["缺筆", "改字"], ""),
    ({"kind": "substitution", "tabooForm": "甯", "altForms": ["寗"]}, ["改字"], "改作「甯」「寗」"),
    ({"kind": "decomposition", "wording": "從木從勻"}, ["拆字"], "拆作「從木從勻」"),
])
def test_an_entry_comes_with_the_words_of_its_page(entry, labels, line):
    assert fish_bot._han_taboo_shown(entry) == {"避諱方式": labels, "改動": line}


def test_the_words_credited_to_a_source_stay_until_it_is_opened(han):
    entry = han.run("han_input_entries", {"kind": "taboo", "query": "玄"})["entries"][0]
    assert entry["page_shows"]["避諱方式"] == ["改旁"]
    edit = {"id": "qing-xuan-old", "rev": 0, "patch": {"ids": "⿱幺丨", "citation": "張惟驤《歷代諱字譜》：缺末兩筆"}}
    han.asked = "鱼，这个是缺了末两笔，更改IDS和避讳描述"
    assert "have not opened it" in han.run("edit_han_taboo", edit)["error"] and not han.posted
    han.asked = "鱼，出處應為 p. 31"
    assert han.run("edit_han_taboo", edit)["ok"] is True
    han.asked = ""
    again = {"id": "qing-xuan-old", "rev": 1, "patch": {"citation": "張惟驤《歷代諱字譜》"}}
    assert "error" in han.run("edit_han_taboo", again)
    han._run, run = (lambda name, args: {"text": "…"}), han._run
    han.run("read_page", {"url": "https://han.mkpo.li/taboo"})
    han.run("read_file", {"source": "https://raw.githubusercontent.com/mkpoli/han-input/main/data/taboo.json"})
    assert not han.source_opened
    han.run("read_page", {"url": "https://archive.org/details/x"})
    han._run = run
    assert han.run("edit_han_taboo", again)["page_shows"]["避諱方式"] == ["改旁"]


def test_an_edit_the_page_does_not_show_is_not_done(han, monkeypatch):
    # 世: the structure was cleared, the site went on showing the one it ships, and she said it was cleared.
    shipped = {**ENTRY, "id": "tang-shi-middle", "char": "世", "tabooForm": "", "altForms": [], "formIds": {}, "ids": "⿻世丨"}
    monkeypatch.setitem(SHIPPED, "data/taboo.json", json.dumps({"entries": [shipped]}, ensure_ascii=False))
    cleared = han.run("edit_han_taboo", {"id": "tang-shi-middle", "rev": 0, "patch": {"ids": ""}})
    assert "not done" in cleared["error"] and cleared["not_shown"] == {"ids": {"wanted": "", "page_shows": "⿻世丨"}}
    assert not han.han_input_writes_succeeded
    done = han.run("edit_han_taboo", {"id": "tang-shi-middle", "rev": 1, "patch": {"ids": "㇯𠀍丨"}})
    assert done["ok"] is True and "edit_han_taboo" in han.han_input_writes_succeeded


def test_an_edit_that_cannot_be_read_back_says_so(han, monkeypatch):
    save = han.han_input.publish

    def publish(*args):
        answer = save(*args)
        monkeypatch.setattr(han.han_input, "taboo", lambda: (_ for _ in ()).throw(fish_bot.ModelError("down")))
        return answer

    monkeypatch.setattr(han.han_input, "publish", publish)
    done = han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 0, "patch": {"kind": "substitution"}})
    assert done["ok"] is True and "not seen it" in done["unchecked"]


def test_a_row_that_is_missing_afterwards_is_not_done(han, monkeypatch):
    whole = han.han_input.taboo
    first = han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 0, "patch": {"kind": "substitution"}})
    assert first["ok"] is True
    reads = iter((whole(), {}))
    monkeypatch.setattr(han.han_input, "taboo", lambda: next(reads))
    gone = han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 1, "patch": {"omissionZh": "", "omissionEn": ""}})
    assert "not done" in gone["error"]
    # What the first edit did stays done.
    assert "edit_han_taboo" in han.han_input_writes_succeeded


ROOM = "!zh:example"
PICTURE = "mxc://example/lunheng"
SECOND = "mxc://example/lunheng-2"
SONG = {**ENTRY, "id": "song-xuan-xian", "char": "弦", "tabooForm": "⿰弓𤣥", "altForms": [], "formIds": {}, "dynasty": "song", "ruler": "宋始祖趙玄朗"}
QING = {**SONG, "id": "qing-xuan-xian", "dynasty": "qing", "ruler": "清聖祖玄燁"}
ASKED = "鱼，添加至避讳字表的书影，来源为 论衡校释 p. 1298  from IRG N3010R, ⿰弓𤣥"


class PictureHub:
    """GitHub for her own repository, and the computer that opens the issues of the others."""
    repo = "mkpoli/glyph-atlas"

    def __init__(self, state="opened"):
        self.state, self.created, self.chunk = state, [], []

    def send(self, room_id, content, key, event_type="m.room.message"):
        assert event_type == fish_bot.ISSUE_TYPE
        self.created.append((content["repo"], content["title"], content["body"]))
        number = 3499 + len(self.created)
        if self.state:
            self.chunk.insert(0, {"event_id": f"$n{number}", "type": fish_bot.ISSUE_STATE_TYPE, "sender": "@fish:example", "origin_server_ts": fish_bot.now_ms(), "content": {
                "event_id": content["event_id"], "repo": content["repo"], "state": self.state, "number": number, "why": "not on the list",
                "url": f"https://github.com/{content['repo']}/issues/{number}"}})

    def messages(self, room_id, *, limit=100):
        return {"chunk": self.chunk}


@pytest.fixture
def desk(han, monkeypatch):
    """The turn of 13:43 on 26 December: a picture and the line that gives its source."""
    monkeypatch.setitem(SHIPPED, "data/taboo.json", json.dumps({"entries": [ENTRY, SONG, QING]}, ensure_ascii=False))
    png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + (92).to_bytes(4, "big") + (88).to_bytes(4, "big") + b"\x08\x02\x00\x00\x00"
    asked = []

    def download(mxc, limit=0, *, allow_thumbnail=True):
        asked.append((mxc, allow_thumbnail))
        return png

    han.github, han.matrix = PictureHub(), type("Homeserver", (), {"download": staticmethod(download)})()
    monkeypatch.setattr(fish_bot.time, "sleep", lambda _: None)
    han.elsewhere = fish_bot.Elsewhere(han.store, han.github, "@fish:example")
    han.here, han.bot_user_id, han.asked, han.sourced = ROOM, "@fish:example", ASKED, ASKED
    for number, (sender, mxc) in enumerate((("@roy:example", PICTURE), ("@roy:example", SECOND), ("@idsbot:example", "mxc://example/ids"))):
        han.store.add_event(f"$p{number}", ROOM, sender, 1_798_260_225_000 + number, "[image] a.png", "m.image", backfilled=False, media=mxc)
    han.downloads = asked
    return han


def lunheng(**more):
    return {"picture": PICTURE, "entries": ["song-xuan-xian"], "book": "论衡校释", "page": "p. 1298", "via": "IRG N3010R",
            "kind": "modern type", "form": "⿰弓𤣥", **more}


def test_a_picture_for_the_taboo_table_is_filed_with_its_file_and_its_source(desk):
    done = desk.run("file_taboo_picture", lunheng())
    assert "error" not in done, done
    assert (done["ok"], done["issue"], done["repo"]) == (True, 3500, "mkpoli/han-input")
    (repo, title, body), = desk.github.created
    assert title == "Taboo picture: ⿰弓𤣥 in 论衡校释, p. 1298"
    assert repo == "mkpoli/han-input"
    for line in ("- `song-xuan-xian`: 弦 ⿰弓𤣥 宋始祖趙玄朗", f"- Original file: `{PICTURE}`", "- Size: 92 × 88 px", "- Page: p. 1298",
                 "- Taken from: IRG N3010R", "- What it shows: modern type", "- Place on the page: not given", "- Rights: not given"):
        assert line in body, line
    assert "2026-12-26 " in body and "$p0" in body.replace("%24", "$") and "qing-xuan-xian" not in body
    assert desk.downloads == [(PICTURE, False)], "the original is read, and no thumbnail"
    assert desk.bookget_issues_created == [3500], "the reply may speak of an issue, and the issue desk opens no other"
    assert not desk.han_input_writes_succeeded, "nothing on the page has changed"


def test_a_picture_she_cannot_read_is_filed_without_a_guess(desk):
    assert desk.run("file_taboo_picture", {"picture": SECOND, "book": "论衡校释", "page": "p. 1298", "kind": "unknown"})["ok"]
    (_, title, body), = desk.github.created
    assert "Taboo picture: ? in" in title
    assert "- Character: not read" in body and "Not known." in body and "- What it shows: not known" in body


def test_the_same_picture_is_filed_once(desk):
    first = desk.run("file_taboo_picture", lunheng())
    desk.begin_roadmap_turn("")
    desk.asked = ASKED
    again = desk.run("file_taboo_picture", lunheng(picture=SECOND))  # The same file, posted again.
    assert (again["status"], again["issue"]) == ("duplicate", first["issue"])
    assert len(desk.github.created) == 1 and desk.picture_issues[0]["url"] == first["url"]


@pytest.mark.parametrize("change, why", [
    ({"picture": "mxc://example/elsewhere"}, "not posted in this room"),
    ({"picture": "mxc://example/ids"}, "a bot posted"),
    ({"entries": ["song-made-up"]}, "no entry has the id"),
    ({"kind": "stone"}, "kind must be"),
    ({"form": "⿰弓"}, "IDS"),
    ({"entries": ["song-xuan-xian"] * 7}, "at most 6"),
    ({"rights": "public domain"}, "did not write this"),
    ({"book": ""}, "book"),
])
def test_a_picture_is_not_filed_with_what_cannot_be_right(desk, change, why):
    answer = desk.run("file_taboo_picture", lunheng(**change))
    assert why in answer["error"] and not desk.github.created


def test_what_she_read_off_the_picture_is_marked_as_her_own_reading(desk):
    desk.pictures_shown = 1
    assert desk.run("file_taboo_picture", lunheng(page="p. 2077", place="line 5", rights=None, form="𤑻"))["ok"]
    (_, title, body), = desk.github.created
    assert title == "Taboo picture: ? in 论衡校释"
    for line in ("- Page: p. 2077 (the bot's own", "- Place on the page: line 5 (the bot's own", "- Character: 𤑻 (the bot's own"):
        assert line in body, line
    assert "- Book and edition: 论衡校释\n" in body and "- Taken from: IRG N3010R\n" in body


def test_the_rights_are_the_whole_line_of_the_person(desk):
    desk.sources.append('{"text": "public domain"}')
    assert "did not write" in desk.run("file_taboo_picture", lunheng(rights="public domain"))["error"]
    desk.asked += "\nThis is not public domain"
    assert desk.run("file_taboo_picture", lunheng(rights="public domain"))["ok"]
    assert '- Rights: "This is not public domain"' in desk.github.created[0][2]


def test_a_picture_from_a_forgotten_time_is_not_filed(desk):
    desk.store.forget_person("@roy:example")
    desk.store.add_event("$old", ROOM, "@roy:example", 1_798_260_225_000, "[image]", "m.image", backfilled=False, media=PICTURE)
    desk.store.db.execute("UPDATE forgotten SET until=1798260226000")
    assert "asked to be left out" in desk.run("file_taboo_picture", lunheng())["error"]
    desk.store.db.execute("UPDATE forgotten SET until=1798260224000")
    assert desk.run("file_taboo_picture", lunheng())["ok"]


def test_an_entry_without_a_form_is_named_by_its_structure(desk, monkeypatch):
    bare = {**SONG, "ids": "⿰弓𤣥"}
    del bare["tabooForm"]
    monkeypatch.setitem(SHIPPED, "data/taboo.json", json.dumps({"entries": [bare]}, ensure_ascii=False))
    assert desk.run("file_taboo_picture", lunheng())["ok"]
    assert "弦 ⿰弓𤣥 宋始祖" in desk.github.created[0][2]


def test_a_page_nobody_gave_is_not_put_on_record(desk):
    for change in ({"page": "p. 2077"}, {"page": "p. 129, line 3"}, {"form": "𤑻"}):
        assert "leave it out" in desk.run("file_taboo_picture", lunheng(**change))["error"], "no picture was shown to her"
    assert not desk.github.created


@pytest.mark.parametrize("state", ["", "refused"])
def test_a_picture_goes_nowhere_else(desk, state):
    desk.github.state = state
    done = desk.run("file_taboo_picture", lunheng())
    assert {repo for repo, _, _ in desk.github.created} == {"mkpoli/han-input"} and not desk.picture_issues
    if state:
        assert "not on the list" in done["error"]
    else:
        assert done["status"] == "waiting" and "as soon as that opens" in done["note"]
        assert desk.bookget_issues_created, "the issue desk opens no second one"


def test_a_picture_is_filed_only_when_someone_asks(desk):
    desk.nothing_asked = "silent"
    assert "not written" in desk.run("file_taboo_picture", lunheng())["error"]
    desk.nothing_asked, desk.allow_roadmap_submit = "", False
    assert "file_taboo_picture" not in {tool["name"] for tool in desk.specs()}
    assert "error" in desk.run("file_taboo_picture", lunheng())
    assert not desk.github.created


def test_the_reply_carries_the_link_of_a_filed_picture_once():
    issue = {"issue": 3500, "url": "https://github.com/mkpoli/glyph-atlas/issues/3500", "repo": "mkpoli/glyph-atlas"}
    act = fish_bot.Act(say=("书影交给负责的伙伴核对了。",), react_to=None, react="", issue=False, sticker="", interest=0)
    linked = fish_bot._with_links(act, [issue, issue])
    assert linked.say == (f"书影交给负责的伙伴核对了。\n#3500: {issue['url']}",)
    assert fish_bot._with_links(linked, [issue]) is linked
    assert fish_bot._with_links(act, []) is act
    short = {**issue, "issue": 350, "url": issue["url"][:-1]}
    assert fish_bot._with_links(linked, [short]).say[-1].endswith(f"#350: {short['url']}")
    silent = fish_bot.Act(say=(), react_to=None, react="", issue=False, sticker="", interest=0)
    assert fish_bot._with_links(silent, [issue]).say == (f"#3500: {issue['url']}",)


MUSIC_ASKED = "大肥魚，請把 ⿰南太 加到律呂，是南呂＋太簇，見《頖宮禮樂疏》卷四頁12"
SIGN = {"system": "lulu", "subsystem": "twelve-lulu", "ids": "⿰南太", "pitch": "南呂＋太簇", "citation": "《頖宮禮樂疏》卷四頁12"}
QUOTE = "⿰南太 加到律呂，是南呂＋太簇"


@pytest.fixture
def music(han):
    han.said = [MUSIC_ASKED]
    return han


def test_a_music_sign_is_added_with_what_the_message_gives(music):
    done = music.run("edit_han_music", {"evidence": QUOTE, "patch": SIGN})
    assert done["ok"] is True, done
    assert done["url"] == "https://han.example/music?q=%E2%BF%B0%E5%8D%97%E5%A4%AA"
    path, _, body = music.posted[0]
    assert path == "/api/wiki?topic=page:/music"
    assert re.fullmatch(r"music-new-[0-9a-f-]{36}", body["id"]) and body["base"] == 0
    assert body["data"] == {"kind": "music", "system": "lulu", "subsystem": "twelve-lulu", "ids": "⿰南太", "reading": "",
                            "pitch": "南呂＋太簇", "roleZh": "", "roleEn": "", "source": "《頖宮禮樂疏》卷四頁12"}
    assert "edit_han_music" in music.han_input_writes_succeeded
    shown = music.run("han_input_entries", {"kind": "music", "query": "⿰南太"})["entries"]
    assert [(entry["rev"], entry["citation"]) for entry in shown] == [(1, SIGN["citation"])]
    assert shown[0]["id"] in music.run("edit_han_music", {"evidence": QUOTE, "patch": SIGN})["unchanged"]
    assert len(music.posted) == 1


def test_a_music_edit_keeps_every_field_it_does_not_name(music):
    music.said = ["⿰彳夾不要用㣣顯示"]
    found = music.run("han_input_entries", {"kind": "music", "query": "律字譜八度"})
    assert (found["total"], found["entries"][0]["id"], found["sources"]) == (1, "ll-jia", {"l2-22-206": "陳永聰（2022）UTC L2/22-206"})
    assert found["groups"]["lulu"]["subsystems"]["yuljabo"] == "律字譜八度"
    edit = {"id": "ll-jia", "rev": 0, "evidence": "⿰彳夾不要用㣣顯示", "patch": {"char": "", "ids": "⿰彳夾"}}
    # UCV 147 unifies 夾 and 㚒 in 㣣, so the person's wish to keep them apart has to be named.
    assert [form["char"] for form in music.run("edit_han_music", edit)["may_be"]] == ["㣣"]
    done = music.run("edit_han_music", {**edit, "distinct_from": ["㣣"]})
    assert done["changed"]["char"] == {"from": "㣣", "to": ""}
    assert music.posted[0][2]["data"] == {
        "kind": "music", "system": "lulu", "subsystem": "yuljabo", "ids": "⿰彳夾", "variants": ["夾"], "reading": "hyeop",
        "pitch": "下倍夾鐘", "roleZh": "低兩八度", "roleEn": "Two octaves lower", "sourceId": "l2-22-206", "source": "陳永聰（2022）UTC L2/22-206"}
    assert "look it up again" in music.run("edit_han_music", edit)["error"]
    # A removed edit shows the shipped entry again.
    music.rows["music"].append({**music.rows["music"][0], "rev": 7, "action": "remove"})
    entry = music.han_input.music()[0]["ll-jia"]
    assert (entry["rev"], entry["char"]) == (7, "㣣")


@pytest.mark.parametrize("quoted", ["", "加到律呂，是黃鐘", "南呂"])
def test_a_music_edit_needs_words_someone_wrote(music, quoted):
    assert "error" in music.run("edit_han_music", {"evidence": quoted, "patch": SIGN})
    # What the bot wrote, remembers or looked up by itself is no evidence.
    music.said, music.shown = [], MUSIC_ASKED
    music.evidence.append(MUSIC_ASKED)
    assert "evidence is not in" in music.run("edit_han_music", {"evidence": QUOTE, "patch": SIGN})["error"]
    assert music.posted == []


def test_an_opened_page_is_evidence_and_a_lookup_is_not(music, monkeypatch):
    music.said = ["把這一頁的字加進去"]
    with monkeypatch.context() as patched:
        patched.setattr(music, "_run", lambda name, args: {"text": MUSIC_ASKED})
        music.run("ids_lookup", {"query": "⿰南太"})
        assert music.pages == []
        music.run("read_page", {"url": "https://example.org"})
        assert len(music.pages) == 1


@pytest.mark.parametrize("patch, said", [
    ({"ids": "⿰亻僉"}, "is encoded as 儉"),
    ({"ids": "⿰古黃"}, "turn wrote"),
    ({"ids": "⿰南"}, "invalid IDS"),
    ({"char": "南", "ids": "⿰南太"}, "is ⿱十"),
    ({"citation": "《律呂正義》"}, "律呂正義"),
    ({"citation": "《頖宮禮樂疏》頁99"}, "99"),
    ({"citation": ""}, "still needs"),
    ({"sourceId": "l2-22-206"}, "not both"),
    ({"citation": "", "sourceId": "nowhere"}, "lists no source"),
    ({"pitch": " "}, "still needs pitch"),
    ({"subsystem": "initial"}, "listed under groups"),
    ({"roleZh": "瑟譜"}, "together"),
    ({"image": "x"}, "no music field"),
    ({"variants": "南"}, "must be a list"),
])
def test_a_wrong_music_edit_is_not_sent(music, patch, said):
    music.said.append("⿰亻僉 ⿰南")
    answer = music.run("edit_han_music", {"evidence": QUOTE, "patch": {**SIGN, **patch}})
    assert said in answer["error"]
    assert music.posted == []


def test_an_encoded_sign_must_be_the_character_itself(music):
    music.said = ["⿰彳夾 用 㣣 代替也行吧，南呂＋太簇，見《頖宮禮樂疏》卷四頁12"]
    wrong = music.run("edit_han_music", {"evidence": "⿰彳夾 用 㣣 代替", "patch": {**SIGN, "char": "㣣", "ids": "⿰彳夾"}})
    assert "is ⿰彳㚒" in wrong["error"]


def test_ucv_forms_are_found_in_a_part_and_inside_a_component(music):
    assert [form["char"] for form in fish_bot.unified_forms(["⿰黒犬"])] == ["默"]
    assert [form["char"] for form in fish_bot.unified_forms(["⿰亻兌"])] == ["侻"]
    # 手 and 王 are one part only beside 辶, and 亻 and 彳 only in the frame of 修.
    assert fish_bot.unified_forms(["⿱奴王"]) == fish_bot.unified_forms(["⿰南太"]) == []
    music.said.append("還有 ⿰黒犬")
    add = {"evidence": "還有 ⿰黒犬", "patch": {**SIGN, "ids": "⿰黒犬"}}
    assert [form["char"] for form in music.run("edit_han_music", add)["may_be"]] == ["默"]
    assert music.posted == []
    assert music.run("edit_han_music", {**add, "distinct_from": ["默"]})["ok"] is True


@pytest.mark.parametrize("ids, char", [("⿲氵氵林", "㵉"), ("⿰氵⿰氵林", "㵉"), ("⿰⿱十早乞", "乾"), ("⿰木⿱宀子", "𣑑"), ("⿳亠口⿵冂口", "高")])
def test_an_encoded_character_is_known_in_every_spelling(music, ids, char):
    music.said.append(f"加 {ids} 這個字")
    add = {"evidence": f"加 {ids} 這個字", "patch": {**SIGN, "ids": ids}}
    assert f"is encoded as {char}" in music.run("edit_han_music", add)["error"]
    assert music.run("edit_han_music", {**add, "patch": {**SIGN, "ids": ids, "char": char}})["ok"] is True


def test_an_address_and_the_fields_around_a_page_are_no_evidence(music, monkeypatch):
    address = f"https://example.org/?q={MUSIC_ASKED}"
    with monkeypatch.context() as patched:
        patched.setattr(music, "_run", lambda name, args: {"url": address, "query": MUSIC_ASKED, "note": MUSIC_ASKED, "content": f"nothing here {address}"})
        music.said = ["看這頁"]
        music.run("read_page", {"url": address})
    assert "nothing here" in music.pages[0]
    for quoted in (QUOTE, '"content": '):
        assert "evidence is not in" in music.run("edit_han_music", {"evidence": quoted, "patch": SIGN})["error"]


@pytest.mark.parametrize("address", [f"https://example.org/search?q={MUSIC_ASKED}", f"https://example.org/search?q={urllib.parse.quote(MUSIC_ASKED)}&x=1"])
def test_a_page_that_repeats_its_query_is_no_evidence(music, monkeypatch, address):
    with monkeypatch.context() as patched:
        patched.setattr(music, "_run", lambda name, args: {"title": "Search", "content": f"No results for {MUSIC_ASKED}"})
        music.said = ["看這頁"]
        music.run("read_page", {"url": address})
    assert "evidence is not in" in music.run("edit_han_music", {"evidence": QUOTE, "patch": SIGN})["error"]


@pytest.mark.parametrize("address", [
    "https://lib.example.org/view?id=77&page=12", "https://zh.example.org/w/index.php?title=頖宮禮樂疏",
    "https://ctext.example.org/s?searchu=南呂", "https://lib.example.org/search?q=⿰南太"])
def test_a_page_opened_through_a_query_keeps_its_own_words(music, monkeypatch, address):
    page = "搜尋 登入 結果 1：⿰南太 是南呂＋太簇，found in 《頖宮禮樂疏》卷四頁12"
    with monkeypatch.context() as patched:
        patched.setattr(music, "_run", lambda name, args: {"title": "頖宮禮樂疏", "content": page})
        music.said = ["把《頖宮禮樂疏》的 ⿰南太 南呂 加進去"]
        music.run("read_page", {"url": address})
    assert music.run("edit_han_music", {"evidence": "是南呂＋太簇", "patch": SIGN}).get("ok") is True


@pytest.mark.parametrize("page", [
    "{} - Bing", "No items matched {}", "There is nothing for “{}” here", "沒有符合「{}」的條目。", "您輸入的是：{}", "The page “{}” does not exist."])
@pytest.mark.parametrize("query, repeated", [
    ("⿰南太 南呂＋太簇 《頖宮禮樂疏》卷四頁12", None), ("⿰南太  南呂＋太簇 《頖宮禮樂疏》卷四 12", "⿰南太, 南呂＋太簇, 《頖宮禮樂疏》卷四 12"),
    ("⿰南太。南呂＋太簇。《頖宮禮樂疏》卷四頁12", "⿰南太\n南呂＋太簇\n《頖宮禮樂疏》卷四頁12")])
def test_words_only_the_address_brought_up_are_no_evidence(music, monkeypatch, page, query, repeated):
    text = page.format(repeated or query)
    with monkeypatch.context() as patched:
        patched.setattr(music, "_run", lambda name, args: {"title": text, "content": text})
        music.said = ["看這頁"]
        music.run("read_page", {"url": f"https://example.org/search?q={urllib.parse.quote(query)}"})
    for quoted in (text, QUOTE, page.format("").strip(), "example"):
        assert "error" in music.run("edit_han_music", {"evidence": quoted, "patch": SIGN})
    assert music.posted == []
    assert not re.search("南|頖|12", music.pages[0])


def test_one_of_a_character_and_its_ids_has_to_be_shown(music):
    music.said = [f"{MUSIC_ASKED} 還有 㵉 和 U+0100"]
    for patch in ({"char": "㵉", "ids": "⿲氵氵林"}, {"char": "Ā", "ids": ""}):
        assert music.run("edit_han_music", {"evidence": QUOTE, "patch": {**SIGN, **patch}})["ok"] is True
    assert "turn wrote 乾" in music.run(
        "edit_han_music", {"evidence": QUOTE, "patch": {**SIGN, "char": "乾", "ids": "⿰⿱十早乞"}})["error"]


def test_each_copy_of_a_part_is_spelt_apart(music):
    assert {"⿰林⿰木木", "⿰⿰木木林", "⿰林林"} <= fish_bot.ids_data().equivalents("⿰⿰木木⿰木木")


@pytest.mark.parametrize("citation, fine", [("卷五頁四", True), ("五卷四頁", True), ("第五卷，第四頁", True), ("卷四頁五", False), ("第四卷", False)])
def test_a_volume_is_no_page(citation, fine):
    assert (not fish_bot._unsupported_citation(citation, "《頖宮禮樂疏》卷五頁四")) == fine


@pytest.mark.parametrize("query, page, left", [
    ("琴 譜字", "您輸入的是：琴，無結果。", "您輸入的是： ，無結果。"), ("南 譜字", "𠀁南𠀂", "𠀁南𠀂"), ("Smith 2019", "for Ｓｍｉｔｈ ２０１９.", "for .")])
def test_a_repeated_word_is_dropped_in_any_width(query, page, left):
    without = fish_bot._without_request(page, f"https://example.org/?q={urllib.parse.quote(query)}", "")
    assert "".join(without.split()) == "".join(left.split())


def test_a_listed_source_has_to_be_named(music):
    listed = {"evidence": QUOTE, "patch": {**SIGN, "citation": "", "sourceId": "l2-22-206"}}
    refs = {"evidence": QUOTE, "patch": {**SIGN, "refs": ["l2-22-206"]}}
    for edit in (listed, refs):
        assert "named this source: 陳永聰" in music.run("edit_han_music", edit)["error"]
    # An edit that leaves the source alone needs no word on it.
    assert music.run("edit_han_music", {"id": "ll-jia", "rev": 0, "evidence": QUOTE, "patch": {"sourceId": "l2-22-206", "reading": "x"}})["ok"] is True
    music.said.append("見 l2/22-206")
    assert music.run("edit_han_music", listed)["ok"] is True


@pytest.mark.parametrize("known, opened, named", [
    ("見《琴學備要》頁3", [], True), ("https://a.org/x.pdf#page=9", [], True), ("", ["https://www.a.org/x.pdf"], True), ("琴學備要", [], True),
    ("四庫全書", [], False), ("2004", [], False), ("", ["https://a.org/y.pdf"], False)])
def test_a_source_is_named_by_title_number_or_link(known, opened, named):
    source = {"id": "x", "shortLabel": "琴學備要 (2004)", "label": "顧梅羹《琴學備要》（2004），《四庫全書》本", "url": "https://a.org/x.pdf#page=2"}
    assert fish_bot._names_source(source, known, opened) == named


def test_a_source_is_named_by_its_whole_label():
    source = {"id": "x", "shortLabel": "敦煌 P.3808", "label": "法國國家圖書館藏敦煌琵琶譜（BnF Pelliot chinois 3808，晚唐五代）"}
    assert fish_bot._names_source(source, f"出處改成 {source['label']}", [])
    assert not fish_bot._names_source(source, "出處改成法國國家圖書館", [])


def test_half_a_character_is_refused(music):
    assert "is broken" in music.run("edit_han_music", {"evidence": QUOTE, "patch": {**SIGN, "ids": "⿰木\ud800"}})["error"]


def test_a_sign_only_the_bot_wrote_is_not_saved(music):
    music.said, music.shown = ["請加進律呂，是南呂＋太簇，見《頖宮禮樂疏》卷四頁12"], MUSIC_ASKED
    edit = {"evidence": "請加進律呂，是南呂＋太簇", "patch": SIGN}
    assert "ask the person to write it" in music.run("edit_han_music", edit)["error"]
    music.said.append("對，⿰南太")
    assert music.run("edit_han_music", edit)["ok"] is True


@pytest.mark.parametrize("citation, fine", [
    ("卷12頁4", True), ("12卷4頁", True), ("vol. 12, p. 4", True), ("卷4頁12", False), ("p. 12", False), ("頁30", True), ("卷30", True)])
def test_arabic_volumes_and_pages_are_kept_apart(citation, fine):
    assert (not fish_bot._unsupported_citation(citation, "《樂書》卷１２頁4，30")) == fine


@pytest.mark.parametrize("field, kept", [("q", False), ("search", False), ("page", True), ("id", True)])
def test_one_latin_word_is_a_request_in_a_search_field_alone(field, kept):
    page = fish_bot._without_request("No results for Smith2099", f"https://example.org/?{field}=Smith2099", "")
    assert ("Smith2099" in page) == kept


def test_words_of_a_latin_query_are_no_evidence_and_leave_other_words_whole(music, monkeypatch):
    def read(query, content):
        with monkeypatch.context() as patched:
            patched.setattr(music, "_run", lambda name, args: {"content": content})
            music.run("read_page", {"url": f"https://example.org/?q={urllib.parse.quote(query)}"})

    music.said = [f"{MUSIC_ASKED}，2012年版"]
    read("Smith 2019 p. 99", "No results for Smith 2019 p. 99")
    add = {"evidence": QUOTE, "patch": {**SIGN, "citation": "Smith 2019, p. 99"}}
    assert all(part in music.run("edit_han_music", add)["error"] for part in ("smith", "2019", "99"))
    read("工尺譜 in a book", "The sign is 南呂 in Lin 2019, a parallel. Example 工 尺譜")
    assert "is 南呂 in Lin 2019, a parallel. Example" in music.pages[-1] and "尺譜" not in music.pages[-1]
    read("琴 譜字", "《琴書》 琴")
    assert music.pages[-1].split() == ["《琴書》"]


@pytest.mark.parametrize("address", [
    "https://zh.wikisource.org/wiki/樂書（四庫全書本）/卷四", "https://en.wikipedia.org/wiki/Gongche_(notation)",
    f"https://zh.wikisource.org/wiki/{urllib.parse.quote('樂書')}_({urllib.parse.quote('四庫')})"])
def test_an_opened_address_with_brackets_can_be_cited(music, address):
    music.said, music.opened = [MUSIC_ASKED], [address]
    for link, pitch, fine in ((address, "南呂", True), (urllib.parse.unquote(address), "太簇", True), (f"{address}/99", "南呂＋太簇", False),
                              ("https://a.org/x_(y)", "南呂＋太簇", False)):
        done = music.run("edit_han_music", {"evidence": QUOTE, "patch": {**SIGN, "pitch": pitch, "citation": f"《頖宮禮樂疏》卷四頁12 {link}"}})
        assert (done.get("ok") is True) == fine, done


@pytest.mark.parametrize("given, opened, cited, fine", [
    ("https://a.org/book/section", "https://a.org/book", "https://a.org/book/section", True),
    ("https://zh.wikisource.org/wiki/三才圖會", "https://zh.wikisource.org/", "https://zh.wikisource.org/wiki/三才圖會", True),
    ("", "https://a.org/", "https://a.org/12", False), ("", "https://a.org/book", "https://a.org/book?page=12", False),
    ("", "https://a.org/book", "https://a.org/book。", True), ("", "https://a.org/book", "(https://a.org/book).", True)])
def test_an_opened_address_vouches_for_that_link_alone(music, given, opened, cited, fine):
    music.said, music.opened = [f"{MUSIC_ASKED} {given}"], [opened]
    done = music.run("edit_han_music", {"evidence": QUOTE, "patch": {**SIGN, "citation": f"《頖宮禮樂疏》卷四頁12 {cited}"}})
    assert (done.get("ok") is True) == fine, done


@pytest.mark.parametrize("message", [f"請加 ⿰南太 到律呂，是南呂＋太簇，見 https://a.org/b，《頖宮禮樂疏》卷四頁12", f"{MUSIC_ASKED}，https://a.org/b，謝謝",
                                     f"{MUSIC_ASKED} https://a.org/b？可以嗎",
                                     "⿰南太 是南呂＋太簇，https://a.org/b：《頖宮禮樂疏》卷四頁12", "⿰南太 是南呂＋太簇，https://a.org/b,《頖宮禮樂疏》卷四頁12"])
def test_a_link_ends_at_a_full_width_mark(music, message):
    music.said = [message]
    patch = {**SIGN, "citation": "《頖宮禮樂疏》卷四頁12，https://a.org/b"}
    assert music.run("edit_han_music", {"evidence": "南呂＋太簇", "patch": patch}).get("ok") is True


def test_a_page_is_quoted_as_it_stands(music, monkeypatch):
    page = 'the sign "⿰南太" is\n南呂＋太簇 (《頖宮禮\n樂疏》卷四頁12)'
    with monkeypatch.context() as patched:
        patched.setattr(music, "_run", lambda name, args: {"title": "x", "content": page})
        music.said = []
        music.run("read_page", {"url": "https://example.org"})
    done = music.run("edit_han_music", {"evidence": 'the sign "⿰南太" is 南呂＋太簇', "patch": SIGN})
    assert done.get("ok") is True, done


@pytest.mark.parametrize("citation, fine", [
    ("《頖宮禮樂疏》卷四頁12", True), ("頖宮禮樂疏，卷四，第12頁", True), ("《頖宮禮樂疏》卷四頁１２", True), ("《頖宮禮樂疏》（1993），12頁", True),
    ("朱載堉律呂精義內篇", False), ("《頖宮禮樂疏》卷四頁九十九", False), ("《頖宮禮樂疏》卷四十頁12", False), ("《頖宮禮樂疏》頁99", False),
    ("《頖宮禮樂疏》頁2", False), ("《頖宮禮樂疏》卷四p12", True), ("《頖宮禮樂疏》卷四p.12", True), ("《頖宮禮樂疏》卷四 十二頁", True),
    ("《頖宮禮樂疏》頁九", False), ("《頖宮禮樂疏》卷之四，頁12", True), ("《頖宮禮樂疏》卷四頁12 https://lib.example.org/工尺譜", True), ("《頖宮禮樂疏》卷四頁12 https://lib.example.org/9", False)])
def test_a_citation_holds_only_what_was_given(music, citation, fine):
    music.said = [f"{MUSIC_ASKED} 1993 12頁 https://a.org/99 九宮調用，又卷四 十二頁"]
    music.opened = ["https://lib.example.org/%E5%B7%A5%E5%B0%BA%E8%AD%9C"]
    answer = music.run("edit_han_music", {"evidence": QUOTE, "patch": {**SIGN, "citation": citation}})
    assert (answer.get("ok") is True) == fine, answer


def test_a_citation_is_corrected_without_repeating_it(music):
    music.run("edit_han_music", {"evidence": QUOTE, "patch": SIGN})
    entry = music.run("han_input_entries", {"kind": "music", "query": "⿰南太"})["entries"][0]
    music.said = ["⿰南太那條的頁碼錯了，應該是頁13"]
    fix = {"id": entry["id"], "rev": 1, "evidence": "應該是頁13", "patch": {"citation": "《頖宮禮樂疏》卷四頁13"}}
    assert music.run("edit_han_music", fix)["changed"]["citation"]["to"] == "《頖宮禮樂疏》卷四頁13"


def test_a_pitch_nobody_gave_is_refused(music):
    assert "part of the pitch: 黃鐘" in music.run("edit_han_music", {"evidence": QUOTE, "patch": {**SIGN, "pitch": "黃鐘"}})["error"]


def test_every_write_to_the_site_counts_as_saving():
    assert all(fish_bot._saves(name) for name in fish_bot.HAN_INPUT_WRITE_TOOLS)


def test_values_are_stored_as_the_site_takes_them(music):
    music.said.append("出自 L2/22-206")
    done = music.run("edit_han_music", {"evidence": QUOTE, "patch": {**SIGN, "citation": "", "sourceId": "l2-22-206", "refs": ["l2-22-206"] * 2,
                                                                     "variants": ["南", "南"], "roleZh": "甲\r\n乙", "roleEn": "a"}})
    assert done["ok"] is True
    data = music.posted[0][2]["data"]
    assert "refs" not in data and data["variants"] == ["南"] and data["roleZh"] == "甲\n乙"
    for patch in ({"ids": "〾⿰南太"}, {"variants": ["一二三四五六七八九"]}, {"variants": ["𠀀" * 5]}, {"pitch": "a\x00"}, {"char": "南太"}):
        assert "must" in music.run("edit_han_music", {"evidence": QUOTE, "patch": {**SIGN, "ids": "⿰南太", "pitch": "太簇", **patch}})["error"]
    # A record that names a source the page has dropped keeps its citation.
    music.rows["music"][0]["data"]["sourceId"] = "gone"
    entry = next(iter(entry for entry in music.han_input.music()[0].values() if entry["rev"] == 1))
    assert "sourceId" not in entry and entry["citation"] == "陳永聰（2022）UTC L2/22-206"


def test_an_ids_beside_an_unknown_character_must_have_been_shown(music):
    assert "turn wrote ⿰古黃" in music.run(
        "edit_han_music", {"evidence": QUOTE, "patch": {**SIGN, "char": "", "ids": "⿰古黃"}})["error"]
    music.said.append("ン")
    kana = {"evidence": QUOTE, "patch": {**SIGN, "char": "ン", "ids": ""}}
    assert music.run("edit_han_music", kana)["ok"] is True
    entry = music.run("han_input_entries", {"kind": "music", "query": "ン"})["entries"][0]
    edit = {"id": entry["id"], "rev": entry["rev"], "evidence": QUOTE, "patch": {"ids": "⿰古黃"}}
    assert "turn wrote" in music.run("edit_han_music", edit)["error"]


@pytest.mark.parametrize("line", ["已經把⿰南太加到樂譜了", "已更新工尺譜的條目", "已加到樂譜頁了"])
def test_saying_a_sign_was_added_needs_an_edit(music, line):
    act = fish_bot.Act((line,), None, "", False)
    assert any("Han Input" in fault for fault in fish_bot.reply_faults(act, music))


def test_a_turn_tells_other_peoples_messages_from_the_bots_own(tmp_path, monkeypatch):
    lookup = fish_bot.Lookup(None, None, fish_bot.Store(tmp_path / "said.db"), owner="mkpoli", memory=False)
    model = fish_bot.DeepSeek("key", "deepseek-chat", "https://api.example")
    monkeypatch.setattr(fish_bot, "_reply_check", lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt))
    row = {"event_id": "$1", "ts": 1, "sender": "@a:example", "body": "加 ⿰南太", "msgtype": "m.text", "reply_to": None}
    monkeypatch.setattr(fish_bot, "format_chat", lambda *a, **k: "{}")
    with pytest.raises(KeyboardInterrupt):
        model.act("r", "", [row, {**row, "sender": "@fish:example", "body": "⿰古南"}], {}, task="called", trigger=0,
                  bot_user_id="@fish:example", lookup=lookup, replied_thread=[{**row, "body": "舊訊息"}])
    assert lookup.said == ["舊訊息", "加 ⿰南太"]


@pytest.mark.parametrize("line", ["已更新《琴學備要》減字譜的切圖", "已收錄這本樂譜到文獻學書庫", "已補上俗字譜的掃描連結到 Roadmap"])
def test_work_on_other_sites_is_no_claim_about_the_music_page(music, line):
    act = fish_bot.Act((line,), None, "", False)
    assert not any("Han Input" in fault for fault in fish_bot.reply_faults(act, music))
