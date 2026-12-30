"""Tests for full structured Roadmap search, live-submission visibility, and URL verification."""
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


def test_roadmap_search_returns_all_matches_without_silent_truncation(tmp_path, monkeypatch):
    seen_urls: list[str] = []
    curated = [
        {
            "title": f"古籍{i:02d}",
            "other_titles": [],
            "edition": f"宋刻本（中華再造善本 ZHSY{i:06d}）",
            "holder": "中國國家圖書館",
            "href": f"https://commons.wikimedia.org/wiki/File:ZHSY{i:06d}.pdf",
            "iiif": "",
            "source": "",
            "brief": "中華再造善本影印",
            "credit": "",
            "part": "",
            "status": "planned",
            "stage": "classics",
        }
        for i in range(1, 31)
    ]
    # 250 live submissions with 35 ZHSY entries, including ZHSY000042 at index 189.
    submissions = [
        {
            "id": f"sub-{i}",
            "title": f"他書{i}",
            "edition": "清刻本",
            "holder": "某館",
            "source_url": f"https://example.org/book/{i}",
            "status": "planned",
        }
        for i in range(250)
    ]
    for k in range(35):
        idx = 160 + k
        submissions[idx] = {
            "id": f"sub-zhsy-{k}",
            "title": "春秋左傳" if idx == 189 else f"再造書{k:02d}",
            "edition": "宋刻本" if idx == 189 else f"元刻本{k:02d}",
            "holder": "中國國家圖書館",
            "source_url": (
                "https://commons.wikimedia.org/wiki/File:ZHSY000042_春秋經傳集解三十卷.pdf"
                if idx == 189
                else f"https://commons.wikimedia.org/wiki/File:ZHSY10{k:04d}.pdf"
            ),
            "note": "中華再造善本影印",
            "status": "planned",
        }

    def fake_json(url, **_):
        seen_urls.append(url)
        if "/atlas/collection/status" in url:
            return {"phase": "discovering", "total": 10, "completed": 5, "pending": 5, "pages": 100, "additions": []}
        if "/api/roadmap/submissions" in url:
            assert "limit=100" not in url and "limit=200" not in url, f"unexpected cap in {url}"
            return {"items": submissions, "overrides": []}
        if "/atlas/books" in url:
            return {"total": 0, "books": []}
        raise AssertionError(url)

    lookup = _make_lookup(tmp_path)
    monkeypatch.setattr(fish_bot, "_site_json", fake_json)
    monkeypatch.setattr(lookup, "_roadmap_entries", lambda: curated)

    res = lookup.run("site_state", {"site": "glyphatlas", "kind": "roadmap", "query": "ZHSY"})
    assert res["curated_matches_total"] == 30
    assert res["community_matches_total"] == 35
    assert res["matched_count"] == 65
    # Every delivered page must fit within MAX_TOOL_RESULT so tool delivery never slices JSON.
    all_curated = list(res.get("curated_matches") or [])
    all_community = list(res.get("community_matches") or [])
    total_parts = int(res.get("parts") or 1)
    assert len(json.dumps(res, ensure_ascii=False)) <= fish_bot.MAX_TOOL_RESULT
    for p in range(2, total_parts + 1):
        nxt = lookup.run("site_state", {"site": "glyphatlas", "kind": "roadmap", "query": "ZHSY", "part": p})
        assert len(json.dumps(nxt, ensure_ascii=False)) <= fish_bot.MAX_TOOL_RESULT
        all_curated.extend(nxt.get("curated_matches") or [])
        all_community.extend(nxt.get("community_matches") or [])
    assert len(all_curated) == 30
    assert len(all_community) == 35
    z42 = [m for m in all_community if m["id"] == "sub-zhsy-29"]
    assert len(z42) == 1
    assert z42[0]["title"] == "春秋左傳"
    assert "ZHSY000042" in z42[0]["source_url"]
    assert z42[0]["note"] == "中華再造善本影印"
    assert any(u.endswith("/api/roadmap/submissions") for u in seen_urls)


def test_read_page_on_roadmap_with_query_or_find_uses_structured_api(tmp_path, monkeypatch):
    z42_url = "https://commons.wikimedia.org/wiki/File:ZHSY000042_春秋經傳集解三十卷.pdf"
    submissions = [
        {"id": f"pad-{i}", "title": f"書{i}", "source_url": f"https://example.org/{i}", "status": "planned"}
        for i in range(189)
    ] + [
        {
            "id": "sub-z42",
            "title": "春秋左傳",
            "edition": "宋刻本",
            "holder": "中國國家圖書館",
            "source_url": z42_url,
            "note": "中華再造善本影印",
            "status": "planned",
        }
    ]

    def fake_json(url, **_):
        if "/atlas/collection/status" in url:
            return {"phase": "idle", "total": 0, "completed": 0, "pending": 0, "pages": 0, "additions": []}
        if "/api/roadmap/submissions" in url:
            return {"items": submissions, "overrides": []}
        if "/atlas/books" in url:
            return {"total": 0, "books": []}
        raise AssertionError(url)

    def fail_html(url, **_):
        raise AssertionError(f"should not fetch HTML for queried roadmap: {url}")

    lookup = _make_lookup(tmp_path)
    monkeypatch.setattr(fish_bot, "_site_json", fake_json)
    monkeypatch.setattr(fish_bot, "_fetch_page_text", fail_html)
    monkeypatch.setattr(lookup, "_roadmap_entries", lambda: [])

    by_qs = lookup.run("read_page", {"url": "https://glyphatlas.org/zh-Hant/roadmap?q=ZHSY000042"})
    assert by_qs["source"] == "structured_roadmap_api"
    assert by_qs["community_matches_total"] == 1
    assert by_qs["community_matches"][0]["source_url"] == z42_url

    by_find = lookup.run("read_page", {"url": "https://glyphatlas.org/roadmap", "find": "春秋左傳"})
    assert by_find["source"] == "structured_roadmap_api"
    assert by_find["community_matches"][0]["id"] == "sub-z42"


def test_live_editions_includes_live_submissions_and_no_truncation(tmp_path, monkeypatch):
    curated = [
        {
            "title": "春秋左傳",
            "edition": f"明刻本第{i}種",
            "holder": "某館",
            "href": f"https://example.org/curated/{i}",
            "iiif": "",
            "source": "",
            "brief": "",
            "status": "planned",
        }
        for i in range(1, 11)
    ]
    z42_url = "https://commons.wikimedia.org/wiki/File:ZHSY000042_春秋經傳集解三十卷.pdf"
    submissions = [
        {"id": f"pad-{i}", "title": f"他書{i}", "source_url": f"https://example.org/o/{i}"}
        for i in range(189)
    ] + [
        {
            "id": "sub-z42",
            "title": "春秋左傳",
            "edition": "宋刻本",
            "holder": "中國國家圖書館",
            "source_url": z42_url,
            "note": "中華再造善本",
            "status": "planned",
        },
        {
            "id": "sub-extra",
            "title": "春秋左傳",
            "edition": "元相臺岳氏本",
            "holder": "國立公文書館",
            "source_url": "https://digital.archives.go.jp/img/12345",
            "status": "planned",
        },
    ]

    monkeypatch.setattr(fish_bot, "_site_json", lambda url, **_: {"items": submissions, "overrides": []})
    monkeypatch.setattr(
        fish_bot,
        "_roadmap_post",
        lambda ep, path, tok, body, **_: (200, {"override": {"id": "ov-1"}}),
    )
    lookup = _make_lookup(tmp_path)
    monkeypatch.setattr(lookup, "_roadmap_entries", lambda: curated)

    res = lookup.run(
        "edit_roadmap_entry",
        {
            "target_type": "edition",
            "work_title": "春秋左傳",
            "edition_match": "明刻本第1種",
            "op": "patch",
            "patch": {"holder": "上海圖書館"},
        },
    )
    assert res["ok"] is True
    assert len(res["live_now"]) == 12
    sub_entries = [row for row in res["live_now"] if row.get("source") == "submission"]
    assert {row["id"] for row in sub_entries} == {"sub-z42", "sub-extra"}
    assert any(row.get("source_url") == z42_url for row in sub_entries)


def test_update_roadmap_submission_beyond_200_and_roadmap_editions_beyond_100(tmp_path, monkeypatch):
    z42_url = "https://commons.wikimedia.org/wiki/File:ZHSY000042_春秋經傳集解三十卷.pdf"
    submissions = [
        {"id": f"pad-{i}", "title": f"他書{i}", "source_url": f"https://example.org/p/{i}"}
        for i in range(240)
    ] + [
        {
            "id": "sub-z42-240",
            "title": "春秋左傳",
            "edition": "宋刻本",
            "holder": "中國國家圖書館",
            "source_url": z42_url,
            "note": "中華再造善本",
            "status": "planned",
        }
    ]

    monkeypatch.setattr(fish_bot, "_site_json", lambda url, **_: {"items": submissions, "overrides": []})
    monkeypatch.setattr(
        fish_bot,
        "_roadmap_patch",
        lambda ep, path, tok, body, **_: (
            200,
            {"item": {"id": "sub-z42-240", "title": "春秋左傳", "source_url": z42_url, "edition": body.get("edition", "宋刻本")}},
        ),
    )
    lookup = _make_lookup(tmp_path)
    monkeypatch.setattr(lookup, "_roadmap_entries", lambda: [])

    editions = lookup.roadmap_editions("春秋左傳")
    assert len(editions) == 1
    assert editions[0]["link"] == z42_url and editions[0]["scan"] == "yes"

    updated = lookup.run("update_roadmap_submission", {"url": z42_url, "edition": "宋刻本（三十卷）"})
    assert updated["ok"] is True
    assert updated["verified_url"] == z42_url


def test_update_roadmap_submission_does_not_claim_unconfirmed_url_as_verified(tmp_path, monkeypatch):
    monkeypatch.setattr(fish_bot, "_site_json", lambda url, **_: {"items": [], "overrides": []})
    monkeypatch.setattr(
        fish_bot,
        "_roadmap_patch",
        lambda ep, path, tok, body, **_: (200, {"item": {"id": "actual-id", "title": "春秋左傳"}}),
    )
    lookup = _make_lookup(tmp_path)
    res = lookup.run(
        "update_roadmap_submission",
        {"id": "actual-id", "url": "https://example.org/unrelated", "holder": "中國國家圖書館"},
    )
    assert res["ok"] is True
    assert "verified_url" not in res


def test_roadmap_search_flags_incomplete_when_live_submissions_fail_or_malformed(tmp_path, monkeypatch):
    def fake_json(url, **_):
        if "/atlas/collection/status" in url:
            return {"phase": "idle", "total": 0, "completed": 0, "pending": 0, "pages": 0, "additions": []}
        if "/api/roadmap/submissions" in url:
            return ["unexpected-list"]
        if "/atlas/books" in url:
            return {"total": 0, "books": []}
        raise AssertionError(url)

    lookup = _make_lookup(tmp_path)
    monkeypatch.setattr(fish_bot, "_site_json", fake_json)
    monkeypatch.setattr(lookup, "_roadmap_entries", lambda: [])

    res = lookup.run("read_page", {"url": "https://glyphatlas.org/zh-Hant/roadmap?q=ZHSY000042"})
    assert res["incomplete"] is True
    assert res["live_submissions_loaded"] is False
    assert res["community_proposals_total"] is None
    assert "no silent truncation" not in res["note"]
    assert "do not claim" in res["note"].lower()


def test_large_published_matches_do_not_starve_roadmap_pagination(tmp_path, monkeypatch):
    huge_books = [
        {"id": f"book-{i}", "title": f"中華再造善本長書名_{i}_" + "甲" * 600, "page_count": 100, "box_count": 500, "dating": "宋刻本"}
        for i in range(15)
    ]
    submissions = [
        {"id": f"sub-{i}", "title": f"再造書{i}", "edition": "宋刻本", "source_url": f"https://example.org/ZHSY{i:06d}.pdf"}
        for i in range(40)
    ]

    def fake_json(url, **_):
        if "/atlas/collection/status" in url:
            return {"phase": "idle", "total": 0, "completed": 0, "pending": 0, "pages": 0, "additions": []}
        if "/api/roadmap/submissions" in url:
            return {"items": submissions, "overrides": []}
        if "/atlas/books" in url:
            return {"total": 15, "books": huge_books}
        raise AssertionError(url)

    lookup = _make_lookup(tmp_path)
    monkeypatch.setattr(fish_bot, "_site_json", fake_json)
    monkeypatch.setattr(lookup, "_roadmap_entries", lambda: [])

    first = lookup.run("site_state", {"site": "glyphatlas", "kind": "roadmap", "query": "ZHSY"})
    total_parts = int(first.get("parts") or 1)
    assert total_parts <= 4
    assert len(json.dumps(first, ensure_ascii=False)) <= fish_bot.MAX_TOOL_RESULT
    seen = list(first.get("community_matches") or [])
    for p in range(2, total_parts + 1):
        nxt = lookup.run("site_state", {"site": "glyphatlas", "kind": "roadmap", "query": "ZHSY", "part": p})
        assert len(json.dumps(nxt, ensure_ascii=False)) <= fish_bot.MAX_TOOL_RESULT
        seen.extend(nxt.get("community_matches") or [])
    assert len(seen) == 40
