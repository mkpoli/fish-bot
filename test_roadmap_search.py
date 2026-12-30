"""Tests for the unified dynamic Roadmap catalog API (GET /api/roadmap + works/editions CRUD)."""
from __future__ import annotations

import json

import fish_bot
from test_fish_bot import FakeGitHub, FakeWeb


def _make_lookup(tmp_path):
    lookup = fish_bot.Lookup(
        FakeWeb(),
        FakeGitHub(),
        fish_bot.Store(tmp_path / "rm.sqlite3"),
        owner="mkpoli",
        roadmap_endpoint="https://glyphatlas.org",
        roadmap_token="tok-secret",
    )
    lookup.allow_roadmap_submit = True
    return lookup


def _catalog(*stages):
    return {"dynamic": True, "stages": list(stages), "accounts": {}}


def test_unified_roadmap_search_paginates_all_matches_under_max_tool_result(tmp_path, monkeypatch):
    seen_urls: list[str] = []
    works = []
    for i in range(1, 61):
        wid = f"w:work-{i:03d}"
        eid = f"e:ed-{i:03d}"
        is_z42 = i == 42
        works.append({
            "id": wid,
            "stage": "classics",
            "title": "春秋左傳" if is_z42 else f"古籍{i:02d}",
            "aliases": ["春秋經傳集解"] if is_z42 else [],
            "editions": [{
                "id": eid,
                "work_id": wid,
                "edition": "宋刻本" if is_z42 else f"宋刻本（中華再造善本 ZHSY{i:06d}）",
                "holder": "中國國家圖書館",
                "href": (
                    "https://commons.wikimedia.org/wiki/File:ZHSY000042_春秋經傳集解三十卷.pdf"
                    if is_z42
                    else f"https://commons.wikimedia.org/wiki/File:ZHSY{i:06d}.pdf"
                ),
                "brief": "中華再造善本影印",
                "status": "planned",
            }],
        })
    # Also include a planned work with 0 editions.
    works.append({"id": "w:planned-only", "stage": "classics", "title": "ZHSY待補書", "editions": []})

    def fake_json(url, **_):
        seen_urls.append(url)
        if "/atlas/collection/status" in url:
            return {"phase": "discovering", "total": 10, "completed": 5, "pending": 5, "pages": 100, "additions": []}
        if url.endswith("/api/roadmap"):
            return _catalog({"key": "classics", "works": works})
        if "/atlas/books" in url:
            return {"total": 0, "books": []}
        raise AssertionError(url)

    lookup = _make_lookup(tmp_path)
    monkeypatch.setattr(fish_bot, "_site_json", fake_json)

    res = lookup.run("site_state", {"site": "glyphatlas", "kind": "roadmap", "query": "ZHSY"})
    assert res["dynamic"] is True
    assert res["total_works"] == 61
    assert res["total_editions"] == 60
    assert res["matches_total"] == 61
    all_matches = list(res.get("matches") or [])
    total_parts = int(res.get("parts") or 1)
    assert len(json.dumps(res, ensure_ascii=False)) <= fish_bot.MAX_TOOL_RESULT
    for p in range(2, total_parts + 1):
        nxt = lookup.run("site_state", {"site": "glyphatlas", "kind": "roadmap", "query": "ZHSY", "part": p})
        assert len(json.dumps(nxt, ensure_ascii=False)) <= fish_bot.MAX_TOOL_RESULT
        all_matches.extend(nxt.get("matches") or [])
    assert len(all_matches) == 61
    z42 = [m for m in all_matches if m["id"] == "e:ed-042"]
    assert len(z42) == 1
    assert z42[0]["work_id"] == "w:work-042"
    assert z42[0]["title"] == "春秋左傳"
    assert "ZHSY000042" in z42[0]["href"]
    assert any(m["id"] == "w:planned-only" and m.get("editions_count") == 0 for m in all_matches)
    assert any(u.endswith("/api/roadmap") for u in seen_urls)


def test_read_page_on_roadmap_with_query_or_find_uses_unified_api(tmp_path, monkeypatch):
    z42_url = "https://commons.wikimedia.org/wiki/File:ZHSY000042_春秋經傳集解三十卷.pdf"
    catalog = _catalog({
        "key": "classics",
        "works": [{
            "id": "w:zuozhuan",
            "stage": "classics",
            "title": "春秋左傳",
            "editions": [{
                "id": "e:z42",
                "work_id": "w:zuozhuan",
                "edition": "宋刻本",
                "holder": "中國國家圖書館",
                "href": z42_url,
                "note": "中華再造善本影印",
                "status": "planned",
            }],
        }],
    })

    def fake_json(url, **_):
        if "/atlas/collection/status" in url:
            return {"phase": "idle", "total": 0, "completed": 0, "pending": 0, "pages": 0, "additions": []}
        if url.endswith("/api/roadmap"):
            return catalog
        if "/atlas/books" in url:
            return {"total": 0, "books": []}
        raise AssertionError(url)

    lookup = _make_lookup(tmp_path)
    monkeypatch.setattr(fish_bot, "_site_json", fake_json)
    monkeypatch.setattr(fish_bot, "_fetch_page_text", lambda url, **_: (_ for _ in ()).throw(AssertionError(url)))

    by_qs = lookup.run("read_page", {"url": "https://glyphatlas.org/zh-Hant/roadmap?q=ZHSY000042"})
    assert by_qs["source"] == "structured_roadmap_api"
    assert by_qs["matches_total"] == 1
    assert by_qs["matches"][0]["id"] == "e:z42"
    assert by_qs["matches"][0]["href"] == z42_url

    by_find = lookup.run("read_page", {"url": "https://glyphatlas.org/roadmap", "find": "春秋左傳"})
    assert by_find["source"] == "structured_roadmap_api"
    assert by_find["matches"][0]["work_id"] == "w:zuozhuan"


def test_unified_crud_works_and_editions_by_id(tmp_path, monkeypatch):
    calls: list[tuple[str, str, dict | None]] = []
    catalog = _catalog({
        "key": "classics",
        "works": [
            {
                "id": "w:1",
                "stage": "classics",
                "title": "春秋左傳",
                "editions": [
                    {"id": "e:1", "work_id": "w:1", "edition": "宋刻本", "holder": "中國國家圖書館", "href": "https://example.org/1", "status": "planned"},
                    {"id": "e:2", "work_id": "w:1", "edition": "明刻本", "holder": "上海圖書館", "href": "https://example.org/2", "status": "planned"},
                ],
            },
            {"id": "w:2", "stage": "classics", "title": "左傳別本", "editions": []},
        ],
    })

    monkeypatch.setattr(fish_bot, "_site_json", lambda url, **_: catalog)
    monkeypatch.setattr(
        fish_bot,
        "_roadmap_post",
        lambda ep, path, tok, body, **_: (
            calls.append(("POST", path, body))
            or (
                (201, {"work": {"id": "w:new", **body}})
                if path == "/api/roadmap/works"
                else (200, {"merged": True, "from_id": "w:2", "target_id": body["target_work_id"]})
                if path.endswith("/merge")
                else (201, {"edition": {"id": "e:new", **body}})
            )
        ),
    )
    monkeypatch.setattr(
        fish_bot,
        "_roadmap_patch",
        lambda ep, path, tok, body, **_: (
            calls.append(("PATCH", path, body))
            or (
                (200, {"work": {"id": "w:1", "title": body.get("title", "春秋左傳")}})
                if "/works/" in path
                else (200, {"edition": {"id": "e:1", "work_id": "w:1", **body}})
            )
        ),
    )
    monkeypatch.setattr(
        fish_bot,
        "_roadmap_delete",
        lambda ep, path, tok, **_: calls.append(("DELETE", path, None)) or (200, {"deleted": True, "id": path.rsplit("/", 1)[-1]}),
    )
    lookup = _make_lookup(tmp_path)

    # 1. Add work
    r_add_w = lookup.run("edit_roadmap_entry", {"target_type": "work", "op": "add_work", "work_title": "新經", "patch": {"stage": "classics"}})
    assert r_add_w["ok"] is True and r_add_w["work"]["id"] == "w:new"

    # 2. Patch work by ID
    r_patch_w = lookup.run("edit_roadmap_entry", {"target_type": "work", "op": "patch", "work_id": "w:1", "patch": {"aliases": ["左氏傳"]}})
    assert r_patch_w["ok"] is True

    # 3. Merge work by title/id
    r_merge_w = lookup.run("edit_roadmap_entry", {"target_type": "work", "op": "merge_work", "work_id": "w:2", "patch": {"merge_into": "春秋左傳"}})
    assert r_merge_w["ok"] is True and r_merge_w["target_id"] == "w:1"

    # 4. Add edition by work_id
    r_add_e = lookup.run(
        "edit_roadmap_entry",
        {"target_type": "edition", "op": "add_edition", "work_id": "w:1", "patch": {"edition": "清刻本", "href": "https://example.org/3", "holder": "東京大學"}},
    )
    assert r_add_e["ok"] is True and r_add_e["verified_url"] == "https://example.org/3"

    # 5. Patch edition directly by e:... primary key (no work_title required!)
    r_patch_e = lookup.run(
        "edit_roadmap_entry",
        {"target_type": "edition", "op": "patch", "edition_id": "e:1", "patch": {"href": "https://example.org/replaced", "edition": "宋刻本（三十卷）"}},
    )
    assert r_patch_e["ok"] is True and r_patch_e["verified_url"] == "https://example.org/replaced"
    assert len(r_patch_e["live_now"]) == 2

    # 6. Delete edition directly by e:... primary key
    r_del_e = lookup.run("edit_roadmap_entry", {"target_type": "edition", "op": "delete", "edition_id": "e:2"})
    assert r_del_e["ok"] is True and r_del_e["deleted"] is True and r_del_e["id"] == "e:2"

    # 7. Delete work directly by w:... primary key
    r_del_w = lookup.run("edit_roadmap_entry", {"target_type": "work", "op": "delete", "work_id": "w:2"})
    assert r_del_w["ok"] is True and r_del_w["deleted"] is True and r_del_w["id"] == "w:2"

    assert [c[:2] for c in calls] == [
        ("POST", "/api/roadmap/works"),
        ("PATCH", "/api/roadmap/works/w%3A1"),
        ("POST", "/api/roadmap/works/w%3A2/merge"),
        ("POST", "/api/roadmap/editions"),
        ("PATCH", "/api/roadmap/editions/e%3A1"),
        ("DELETE", "/api/roadmap/editions/e%3A2"),
        ("DELETE", "/api/roadmap/works/w%3A2"),
    ]


def test_edit_roadmap_entry_omits_verified_url_when_server_omits_url(tmp_path, monkeypatch):
    monkeypatch.setattr(fish_bot, "_site_json", lambda url, **_: _catalog())
    monkeypatch.setattr(
        fish_bot,
        "_roadmap_patch",
        lambda ep, path, tok, body, **_: (200, {"edition": {"id": "e:1", "work_id": "w:1", "edition": "宋刻本"}}),
    )
    lookup = _make_lookup(tmp_path)
    res = lookup.run(
        "edit_roadmap_entry",
        {"target_type": "edition", "op": "patch", "edition_id": "e:1", "patch": {"holder": "中國國家圖書館"}},
    )
    assert res["ok"] is True
    assert "verified_url" not in res


def test_roadmap_search_flags_incomplete_when_catalog_malformed(tmp_path, monkeypatch):
    def fake_json(url, **_):
        if "/atlas/collection/status" in url:
            return {"phase": "idle", "total": 0, "completed": 0, "pending": 0, "pages": 0, "additions": []}
        if url.endswith("/api/roadmap"):
            return ["unexpected-list"]
        if "/atlas/books" in url:
            return {"total": 0, "books": []}
        raise AssertionError(url)

    lookup = _make_lookup(tmp_path)
    monkeypatch.setattr(fish_bot, "_site_json", fake_json)

    res = lookup.run("read_page", {"url": "https://glyphatlas.org/zh-Hant/roadmap?q=ZHSY000042"})
    assert res["incomplete"] is True
    assert res["roadmap_loaded"] is False
    assert res["total_works"] is None
    assert "no silent truncation" not in res["note"]
    assert "do not claim" in res["note"].lower()


def test_large_published_matches_do_not_starve_roadmap_pagination(tmp_path, monkeypatch):
    huge_books = [
        {"id": f"book-{i}", "title": f"中華再造善本長書名_{i}_" + "甲" * 600, "page_count": 100, "box_count": 500, "dating": "宋刻本"}
        for i in range(15)
    ]
    works = [
        {
            "id": f"w:{i}",
            "stage": "classics",
            "title": f"再造書{i}",
            "editions": [{"id": f"e:{i}", "work_id": f"w:{i}", "edition": "宋刻本", "href": f"https://example.org/ZHSY{i:06d}.pdf", "status": "planned"}],
        }
        for i in range(40)
    ]

    def fake_json(url, **_):
        if "/atlas/collection/status" in url:
            return {"phase": "idle", "total": 0, "completed": 0, "pending": 0, "pages": 0, "additions": []}
        if url.endswith("/api/roadmap"):
            return _catalog({"key": "classics", "works": works})
        if "/atlas/books" in url:
            return {"total": 15, "books": huge_books}
        raise AssertionError(url)

    lookup = _make_lookup(tmp_path)
    monkeypatch.setattr(fish_bot, "_site_json", fake_json)

    first = lookup.run("site_state", {"site": "glyphatlas", "kind": "roadmap", "query": "ZHSY"})
    total_parts = int(first.get("parts") or 1)
    assert total_parts <= 4
    assert len(json.dumps(first, ensure_ascii=False)) <= fish_bot.MAX_TOOL_RESULT
    seen = list(first.get("matches") or [])
    for p in range(2, total_parts + 1):
        nxt = lookup.run("site_state", {"site": "glyphatlas", "kind": "roadmap", "query": "ZHSY", "part": p})
        assert len(json.dumps(nxt, ensure_ascii=False)) <= fish_bot.MAX_TOOL_RESULT
        seen.extend(nxt.get("matches") or [])
    assert len(seen) == 40


def test_ambiguous_work_or_edition_resolution_raises_instead_of_guessing(tmp_path, monkeypatch):
    catalog = _catalog({
        "key": "classics",
        "works": [
            {
                "id": "w:dup1",
                "stage": "classics",
                "title": "同名書",
                "editions": [
                    {"id": "e:a", "work_id": "w:dup1", "edition": "明刻本", "href": "https://example.org/a", "status": "planned"},
                    {"id": "e:b", "work_id": "w:dup1", "edition": "明刻本", "href": "https://example.org/b", "status": "planned"},
                ],
            },
            {"id": "w:dup2", "stage": "classics", "title": "同名書", "editions": []},
        ],
    })
    monkeypatch.setattr(fish_bot, "_site_json", lambda url, **_: catalog)
    lookup = _make_lookup(tmp_path)

    r_work = lookup.run("edit_roadmap_entry", {"target_type": "work", "op": "patch", "work_title": "同名書", "patch": {"desc": "test"}})
    assert "error" in r_work and "w:dup1" in r_work["error"] and "w:dup2" in r_work["error"]

    r_ed = lookup.run(
        "edit_roadmap_entry",
        {"target_type": "edition", "op": "delete", "work_id": "w:dup1", "edition_match": "明刻本"},
    )
    assert "error" in r_ed and "e:a" in r_ed["error"] and "e:b" in r_ed["error"]


def test_id_only_edition_delete_returns_remaining_siblings_and_dynamic_false_flags_incomplete(tmp_path, monkeypatch):
    before = _catalog({
        "key": "classics",
        "works": [{
            "id": "w:1",
            "stage": "classics",
            "title": "春秋左傳",
            "editions": [
                {"id": "e:1", "work_id": "w:1", "edition": "宋刻本", "href": "https://example.org/1", "status": "planned"},
                {"id": "e:2", "work_id": "w:1", "edition": "明刻本", "href": "https://example.org/2", "status": "planned"},
            ],
        }],
    })
    after = _catalog({
        "key": "classics",
        "works": [{
            "id": "w:1",
            "stage": "classics",
            "title": "春秋左傳",
            "editions": [
                {"id": "e:1", "work_id": "w:1", "edition": "宋刻本", "href": "https://example.org/1", "status": "planned"},
            ],
        }],
    })
    deleted = {"done": False}
    monkeypatch.setattr(fish_bot, "_site_json", lambda url, **_: after if deleted["done"] else before)
    monkeypatch.setattr(
        fish_bot,
        "_roadmap_delete",
        lambda ep, path, tok, **_: deleted.__setitem__("done", True) or (200, {"deleted": True, "id": "e:2"}),
    )
    lookup = _make_lookup(tmp_path)
    res = lookup.run("edit_roadmap_entry", {"target_type": "edition", "op": "delete", "edition_id": "e:2"})
    assert res["ok"] is True
    assert [row["id"] for row in res["live_now"]] == ["e:1"]

    # dynamic: false must flag incomplete rather than pretending 0 matches
    def fake_unavail(url, **_):
        if "/atlas/collection/status" in url:
            return {"phase": "idle", "total": 0, "completed": 0, "pending": 0, "pages": 0, "additions": []}
        if url.endswith("/api/roadmap"):
            return {"dynamic": False, "stages": [], "accounts": {}}
        return {"total": 0, "books": []}

    monkeypatch.setattr(fish_bot, "_site_json", fake_unavail)
    lookup._site_json_cache.clear()
    unavail = lookup.run("site_state", {"site": "glyphatlas", "kind": "roadmap", "query": "春秋左傳"})
    assert unavail["incomplete"] is True and unavail["roadmap_loaded"] is False


def test_oversized_volume_manifests_edition_fits_under_max_tool_result(tmp_path, monkeypatch):
    huge_ed = {
        "id": "e:huge",
        "work_id": "w:huge",
        "edition": "百冊大部頭",
        "href": "https://example.org/main",
        "volume_manifests": [f"https://example.org/iiif/volume/{i:03d}/manifest.json" for i in range(100)],
        "status": "planned",
    }
    catalog = _catalog({"key": "classics", "works": [{"id": "w:huge", "stage": "classics", "title": "大部頭書", "editions": [huge_ed]}]})

    def fake_json(url, **_):
        if "/atlas/collection/status" in url:
            return {"phase": "idle", "total": 0, "completed": 0, "pending": 0, "pages": 0, "additions": []}
        if url.endswith("/api/roadmap"):
            return catalog
        return {"total": 0, "books": []}

    lookup = _make_lookup(tmp_path)
    monkeypatch.setattr(fish_bot, "_site_json", fake_json)
    res = lookup.run("site_state", {"site": "glyphatlas", "kind": "roadmap", "query": "volume/099"})
    assert res["matches_total"] == 1
    assert res["matches"][0]["volume_manifests_count"] == 100
    assert len(res["matches"][0]["volume_manifests"]) == 3
    assert len(json.dumps(res, ensure_ascii=False)) <= fish_bot.MAX_TOOL_RESULT
