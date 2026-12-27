"""Han Input edits: what the bot reads, what it sends, and when it refuses."""
import json
import re

import pytest

import fish_bot

ENTRY = {
    "id": "qing-xuan-old", "char": "玄", "tabooForm": "𢆯", "altForms": ["𬺤"], "formIds": {"𢆯": "⿱幺丨", "𬺤": "⿱亠公"},
    "evidence": "secondary", "dynasty": "qing", "ruler": "清聖祖玄燁（康熙）", "rulerEn": "Xuanye", "kind": "component-substitution",
    "omissionZh": "舊本改寫字形", "omissionEn": "Reshaped", "sourceId": "zhang-1928", "citation": "張惟驤《歷代諱字譜》卷上葉24下",
}
SHIPPED = {
    "data/taboo.json": json.dumps({"entries": [ENTRY]}, ensure_ascii=False),
    "src/radicals.js": "  { id: '102.男', parent: 102, glyph: '男' },\n  { id: '30.㗊', parent: 30, glyph: '㗊' },\n",
    "app/public/charsets/dialect_rows.json": json.dumps([
        {"id": "row-1", "char": "冇", "ids": "⿵冂一", "sets": ["dialect_guan", "dialect_yue"], "def": "没有", "readings": [["武漢", "mau˧"]]},
        {"id": "row-2", "char": "", "ids": "⿱十八", "sets": ["dialect_wu"], "def": "姓", "readings": [["金華", "tɛ˥"]], "note": "即戴"},
    ], ensure_ascii=False),
}


@pytest.fixture
def han(tmp_path, monkeypatch):
    site = fish_bot.HanInput("https://han.example", "tok")
    rows = {"taboo": [], "radicals": [], "dialects": []}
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
    edit = {"id": "qing-xuan-old", "rev": 0, "patch": {"ids": "⿱幺丨", "citation": "張惟驤《歷代諱字譜》p. 31：缺末兩筆"}}
    han.asked = "鱼，这个是缺了末两笔，更改IDS和避讳描述"
    assert "have not opened it" in han.run("edit_han_taboo", edit)["error"] and not han.posted
    han.asked = "鱼，出處應為 p. 31"
    assert han.run("edit_han_taboo", edit)["ok"] is True
    han.asked = ""
    again = {"id": "qing-xuan-old", "rev": 1, "patch": {"citation": "張惟驤《歷代諱字譜》卷上葉24下"}}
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
