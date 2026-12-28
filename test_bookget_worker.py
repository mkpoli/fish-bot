from __future__ import annotations

import datetime as dt
from pathlib import Path

import bookget_worker as bw


class FakeHub:
    def __init__(self, issues=None, working=None):
        self.issues = list(issues or [])
        self.working = list(working or [])
        self.transitions = []
        self.comments = []
        self.labels_by_issue: dict[int, set[str]] = {}
        for it in self.issues + self.working:
            num = int(it["number"])
            lbls = set()
            for item in it.get("labels") or []:
                lbls.add(item["name"] if isinstance(item, dict) else str(item))
            self.labels_by_issue[num] = lbls

    def labelled(self, repo, label):
        if label.endswith("-working"):
            return list(self.working)
        return list(self.issues)

    def transition(self, repo, number, *, add, remove):
        self.transitions.append((number, add, tuple(remove)))
        cur = self.labels_by_issue.setdefault(number, set())
        for r in remove:
            cur.discard(r)
        cur.add(add)

    def comment(self, repo, number, body):
        self.comments.append((number, body))


def fake_public_dns(host: str) -> list[str]:
    return ["93.184.216.34"]


def test_extract_urls_enforces_allowlist_ssrf_and_credentials():
    issue = {
        "body": (
            "Please fetch:\n"
            "- https://dl.ndl.go.jp/resource/resourceDetail?id=1012130&type=ziyuan\n"
            "- https://user:secret@dl.ndl.go.jp/resource/resourceDetail?id=999\n"
            "- https://github.com/mkpoli/glyph-atlas/issues/2271\n"
            "- https://file.mkpo.li/abc\n"
            "- http://172.16.0.5/book\n"
            "- http://169.254.169.254/latest/meta-data\n"
            "- http://[fe80::1]/book\n"
            "- https://evil.example.com/book\n"
        ),
        "comments": [{"body": "Also https://dl.ndl.go.jp/pid/1234567。"}],
    }
    urls = bw.extract_urls(issue, resolver=fake_public_dns)
    assert urls == [
        "https://dl.ndl.go.jp/resource/resourceDetail?id=1012130&type=ziyuan",
        "https://dl.ndl.go.jp/pid/1234567",
    ]
    assert not bw.is_allowed_bookget_url(
        "https://dl.ndl.go.jp/book",
        resolver=lambda _h: ["172.16.0.10"],
    )
    assert not bw.is_allowed_bookget_url(
        "https://dl.ndl.go.jp/book",
        resolver=lambda _h: ["fc00::1"],
    )


def test_books_of_the_national_library_of_china_are_refused(tmp_path: Path):
    def runner(cfg, urls, dest, log_path):
        ran.extend(urls)
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "0001.jpg").write_bytes(b"page")
        return 0

    cfg = bw.Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state", min_free_gb=0)
    for url in (
        "https://guji.nlc.cn/resource/resourceDetail?id=1402677&type=ziyuan",
        "http://read.nlc.cn/allSearch/searchDetail?fid=412000002824",
        "https://READ.NLC.CN./x",
        "https://nlc.cn/x",
        "https://guji。nlc。cn/x",
        "https://read.ｎｌｃ.cn/x",
    ):
        ran: list[str] = []
        issue = {"number": 7, "title": "x", "body": url, "comments": [], "labels": [{"name": "book scan"}]}
        hub = FakeHub([issue])
        worker = bw.BookgetWorker(cfg, hub=hub, runner=runner, resolver=fake_public_dns)
        assert worker.process_issue(issue) == "failed", url
        assert ran == []
        assert hub.labels_by_issue[7] == {"book scan-failed"}
        assert "nlc.cn are not taken by this request" in hub.comments[-1][1]

    # Another source in the same issue is still fetched, and the comment names the refused one.
    ran = []
    issue = {
        "number": 8,
        "title": "y",
        "body": "https://guji.nlc.cn/book1 https://dl.ndl.go.jp/pid/222",
        "comments": [],
        "labels": [{"name": "book scan"}],
    }
    hub = FakeHub([issue])
    worker = bw.BookgetWorker(cfg, hub=hub, runner=runner, resolver=fake_public_dns)
    assert worker.process_issue(issue) == "done"
    assert ran == ["https://dl.ndl.go.jp/pid/222"]
    assert "addresses of guji.nlc.cn are not taken" in hub.comments[-1][1]
    for terms in (bw.REFUSED_TERMS_URL, bw.REFUSED_TERMS_URL.replace("https://guji", "http://GUJI")):
        assert bw.refused_hosts({"body": f"See {terms}."}) == []


def test_worker_retry_clears_failed_label_and_runs_per_url(tmp_path: Path):
    issue = {
        "number": 2271,
        "title": "范文正公集",
        "body": "https://dl.ndl.go.jp/resource/resourceDetail?id=1011084&type=ziyuan",
        "comments": [],
        "labels": [{"name": "book scan"}, {"name": "book scan-failed"}],
    }
    hub = FakeHub([issue])
    calls = []

    def fake_runner(cfg, urls, dest, log_path):
        calls.append(list(urls))
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "0001.jpg").write_bytes(b"x" * 2048)
        return 0

    cfg = bw.Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state", min_free_gb=0)
    worker = bw.BookgetWorker(cfg, hub=hub, runner=fake_runner, resolver=fake_public_dns)
    assert worker.once() == 1
    assert calls == [["https://dl.ndl.go.jp/resource/resourceDetail?id=1011084&type=ziyuan"]]
    assert hub.labels_by_issue[2271] == {"book scan-done"}
    assert "complete" in hub.comments[-1][1]


def test_worker_fails_on_partial_multi_url_and_sanitizes_comment(tmp_path: Path):
    issue = {
        "number": 2299,
        "title": "two books",
        "body": "https://dl.ndl.go.jp/book1 https://dl.ndl.go.jp/pid/222",
        "comments": [],
        "labels": [{"name": "book scan"}],
    }
    hub = FakeHub([issue])

    def fake_runner(cfg, urls, dest, log_path):
        dest.mkdir(parents=True, exist_ok=True)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text("/home/secretuser/private token=SUPERSECRET\n", encoding="utf-8")
        if "book1" in urls[0]:
            (dest / "page1.jpg").write_bytes(b"ok")
        return 0  # bookget returns 0 even when second URL downloads nothing

    cfg = bw.Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state", min_free_gb=0)
    worker = bw.BookgetWorker(cfg, hub=hub, runner=fake_runner, resolver=fake_public_dns)
    assert worker.process_issue(issue) == "failed"
    assert hub.labels_by_issue[2299] == {"book scan-failed"}
    comment = hub.comments[-1][1]
    assert "1/2 URL(s) succeeded" in comment
    assert "secretuser" not in comment
    assert "SUPERSECRET" not in comment


def test_worker_exception_does_not_strand_working_and_recovers_stale(tmp_path: Path):
    issue = {
        "number": 2300,
        "title": "crash",
        "body": "https://dl.ndl.go.jp/book1",
        "comments": [],
        "labels": [{"name": "book scan"}],
    }
    stale = {
        "number": 2301,
        "title": "stale",
        "body": "https://dl.ndl.go.jp/book2",
        "comments": [],
        "labels": [{"name": "book scan-working"}],
        "updatedAt": (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3)).isoformat(),
    }
    hub = FakeHub([issue], working=[stale])

    def crashing_runner(cfg, urls, dest, log_path):
        raise OSError("spawn failed")

    cfg = bw.Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state", min_free_gb=0, stale_minutes=120)
    worker = bw.BookgetWorker(cfg, hub=hub, runner=crashing_runner, resolver=fake_public_dns)
    assert worker.once() == 1
    assert hub.labels_by_issue[2300] == {"book scan-failed"}
    assert hub.labels_by_issue[2301] == {"book scan"}


def test_interrupted_job_is_queued_again_until_the_retries_run_out(tmp_path: Path):
    old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=8)).isoformat()
    stale = {"number": 2901, "labels": [{"name": "book scan-working"}], "updatedAt": old}
    cfg = bw.Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state", min_free_gb=0, max_stall_retries=2)
    for expected in ("book scan", "book scan", "book scan-failed"):
        hub = FakeHub([], working=[stale])
        worker = bw.BookgetWorker(cfg, hub=hub, resolver=fake_public_dns)
        assert worker.recover_stale_working() == 1
        assert hub.labels_by_issue[2901] == {expected}
        assert len(hub.comments) == 1


def test_interrupted_job_fails_when_the_count_cannot_be_stored(tmp_path: Path, monkeypatch):
    old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=8)).isoformat()
    hub = FakeHub([], working=[{"number": 2901, "labels": [{"name": "book scan-working"}], "updatedAt": old}])
    cfg = bw.Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state", min_free_gb=0)
    worker = bw.BookgetWorker(cfg, hub=hub, resolver=fake_public_dns)

    def full(data):
        raise OSError("disk is full")

    monkeypatch.setattr(worker, "_save_retries", full)
    assert worker.recover_stale_working() == 1
    assert hub.labels_by_issue[2901] == {"book scan-failed"}


def test_failed_requeue_keeps_the_retry_and_the_run_going(tmp_path: Path):
    old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=8)).isoformat()
    hub = FakeHub([], working=[{"number": 2901, "labels": [{"name": "book scan-working"}], "updatedAt": old}])

    def refuse(*args, **kwargs):
        raise RuntimeError("GitHub is not answering")

    hub.transition = refuse
    cfg = bw.Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state", min_free_gb=0)
    worker = bw.BookgetWorker(cfg, hub=hub, resolver=fake_public_dns)
    assert worker.recover_stale_working() == 0
    assert worker._stall_count(2901) == 0
    assert hub.comments == []


def test_worker_reports_partial_files_on_timeout_and_rejects_incomplete_exit_zero(tmp_path: Path):
    # 1. Timeout (rc=124) after downloading partial pages must report actual new files/bytes, not 0.
    timeout_issue = {
        "number": 2301,
        "title": "集韻",
        "body": "https://dl.ndl.go.jp/resource/resourceDetail?id=1011216&type=ziyuan",
        "comments": [],
        "labels": [{"name": "book scan"}],
    }
    hub1 = FakeHub([timeout_issue])

    def timeout_runner(cfg, urls, dest, log_path):
        dest.mkdir(parents=True, exist_ok=True)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        (dest / "catalog.txt").write_text("toc", encoding="utf-8")
        for i in range(5):
            (dest / f"{i:04d}.jpg").write_bytes(b"x" * 1024)
        log_path.write_text("2026/12/15 12:45:03  1/10 volume, 84 pages \n", encoding="utf-8")
        return 124

    cfg1 = bw.Config(out_dir=tmp_path / "out1", state_dir=tmp_path / "state1", min_free_gb=0, max_stall_retries=0)
    w1 = bw.BookgetWorker(cfg1, hub=hub1, runner=timeout_runner, resolver=fake_public_dns)
    # A run that saved pages before timing out is queued again, since bookget skips saved pages.
    assert w1.process_issue(timeout_issue) == "continuing"
    assert hub1.labels_by_issue[2301] == {"book scan"}
    comment1 = hub1.comments[-1][1]
    assert "continues on the next run" in comment1
    assert "5 new file(s)" in comment1
    assert "timed out (5/84 pages)" in comment1

    # The next run times out without saving anything new: the source is stuck, so the issue fails.
    def stuck_runner(cfg, urls, dest, log_path):
        with log_path.open("a", encoding="utf-8") as out:
            out.write("2026/12/15 16:45:03  1/10 volume, 84 pages \n")
        return 124

    timeout_issue["labels"] = [{"name": "book scan"}]
    w1b = bw.BookgetWorker(cfg1, hub=hub1, runner=stuck_runner, resolver=fake_public_dns)
    assert w1b.process_issue(timeout_issue) == "failed"
    assert hub1.labels_by_issue[2301] == {"book scan-failed"}
    assert "timed out (5/84 pages)" in hub1.comments[-1][1]

    # A later run that exits cleanly with every page present is done even if it saved nothing new.
    def finishing_runner(cfg, urls, dest, log_path):
        for i in range(5, 84):
            (dest / f"{i:04d}.jpg").write_bytes(b"x" * 1024)
        with log_path.open("a", encoding="utf-8") as out:
            out.write("2026/12/15 17:45:03  1/1 volume, 84 pages \n")
        return 0

    def idle_runner(cfg, urls, dest, log_path):
        with log_path.open("a", encoding="utf-8") as out:
            out.write("2026/12/15 18:45:03  1/1 volume, 84 pages \n")
        return 0

    timeout_issue["labels"] = [{"name": "book scan-failed"}]
    w1c = bw.BookgetWorker(cfg1, hub=hub1, runner=finishing_runner, resolver=fake_public_dns)
    assert w1c.process_issue(timeout_issue) == "done"
    timeout_issue["labels"] = [{"name": "book scan-done"}]
    w1d = bw.BookgetWorker(cfg1, hub=hub1, runner=idle_runner, resolver=fake_public_dns)
    assert w1d.process_issue(timeout_issue) == "done"
    assert hub1.labels_by_issue[2301] == {"book scan-done"}

    # 2. Exit 0 with only 15/240 pages downloaded (like #2337) must NOT be marked bookget-done.
    partial_issue = {
        "number": 2337,
        "title": "全補切義玉篇廣韻",
        "body": "https://dl.ndl.go.jp/resource/resourceDetail?id=1002618&type=ziyuan",
        "comments": [],
        "labels": [{"name": "book scan"}],
    }
    hub2 = FakeHub([partial_issue])

    def partial_exit_zero_runner(cfg, urls, dest, log_path):
        dest.mkdir(parents=True, exist_ok=True)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        for i in range(15):
            (dest / f"{i:04d}.jpg").write_bytes(b"y" * 2048)
        log_path.write_text(
            "2026/12/15 15:00:24  1/4 volume, 62 pages \n"
            "2026/12/15 15:09:38  2/4 volume, 57 pages \n"
            "2026/12/15 15:22:53  3/4 volume, 52 pages \n"
            "2026/12/15 15:39:37  4/4 volume, 69 pages \n"
            "Download complete.\n",
            encoding="utf-8",
        )
        return 0

    cfg2 = bw.Config(out_dir=tmp_path / "out2", state_dir=tmp_path / "state2", min_free_gb=0, max_stall_retries=0)
    w2 = bw.BookgetWorker(cfg2, hub=hub2, runner=partial_exit_zero_runner, resolver=fake_public_dns)
    assert w2.process_issue(partial_issue) == "continuing"
    assert hub2.labels_by_issue[2337] == {"book scan"}
    comment2 = hub2.comments[-1][1]
    assert "15 new file(s)" in comment2
    assert "incomplete (15/240 pages)" in comment2
    # The same short result again saves nothing new, so the issue fails instead of looping.
    partial_issue["labels"] = [{"name": "book scan"}]
    (cfg2.state_dir / "logs" / "issue-2337.log").unlink()
    assert w2.process_issue(partial_issue) == "failed"
    assert hub2.labels_by_issue[2337] == {"book scan-failed"}
    assert "incomplete (15/240 pages)" in hub2.comments[-1][1]


def test_worker_takes_one_issue_a_run_least_recently_touched_first(tmp_path: Path):
    def issue(number, updated):
        return {"number": number, "title": f"{number}", "body": "https://dl.ndl.go.jp/x",
                "comments": [], "labels": [{"name": "book scan"}], "updatedAt": updated}

    listed = sorted(
        [issue(2301, "2026-12-18T02:00:00Z"), issue(2339, "2026-12-17T09:00:00Z")],
        key=lambda it: (str(it.get("updatedAt") or ""), int(it["number"])),
    )
    hub = FakeHub(listed)
    seen = []

    def runner(cfg, urls, dest, log_path):
        seen.append(dest.parent.name.split("-")[1])
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "0001.jpg").write_bytes(b"x")
        return 0

    cfg = bw.Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state", min_free_gb=0)
    worker = bw.BookgetWorker(cfg, hub=hub, runner=runner, resolver=fake_public_dns)
    assert worker.once() == 1
    assert seen == ["2339"]


def test_extract_urls_ignores_wikimedia_comments():
    issue = {
        "body": "https://dl.ndl.go.jp/resource/resourceDetail?id=1402677&type=ziyuan",
        "comments": [
            {"body": "Fallback on Commons: https://commons.wikimedia.org/wiki/File:ZHSY000538.pdf"},
        ],
    }
    urls = bw.extract_urls(issue, resolver=fake_public_dns)
    assert urls == ["https://dl.ndl.go.jp/resource/resourceDetail?id=1402677&type=ziyuan"]


def test_worker_retries_partial_stall_with_cooldown_and_yields_queue(tmp_path: Path, monkeypatch):
    clock = {"t": 1_000_000.0}
    monkeypatch.setattr(bw.time, "time", lambda: clock["t"])

    stalled = {
        "number": 2901,
        "title": "鮑氏國策",
        "body": "https://dl.ndl.go.jp/resource/resourceDetail?id=1402677&type=ziyuan",
        "comments": [],
        "labels": [{"name": "book scan"}],
        "updatedAt": "2026-12-20T01:00:00Z",
    }
    other = {
        "number": 3000,
        "title": "楝亭五種",
        "body": "https://dl.ndl.go.jp/resource/resourceDetail?id=9999999&type=ziyuan",
        "comments": [],
        "labels": [{"name": "book scan"}],
        "updatedAt": "2026-12-20T02:00:00Z",
    }
    hub = FakeHub([stalled, other])
    phase = {"2901": "partial"}
    ran: list[int] = []

    def runner(cfg, urls, dest, log_path):
        dest.mkdir(parents=True, exist_ok=True)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        if "1402677" in urls[0]:
            ran.append(2901)
            if phase["2901"] == "partial":
                for i in range(5):
                    (dest / f"{i:04d}.jpg").write_bytes(b"img")
                with log_path.open("a", encoding="utf-8") as out:
                    out.write("2026/12/20 02:00:00  1/2 volume, 20 pages \n")
                return 0
            if phase["2901"] == "more":
                for i in range(5, 8):
                    (dest / f"{i:04d}.jpg").write_bytes(b"img")
                with log_path.open("a", encoding="utf-8") as out:
                    out.write("2026/12/20 03:00:00  1/2 volume, 20 pages \n")
                return 0
            # Simulated NLC 404 stall: 0 new files
            with log_path.open("a", encoding="utf-8") as out:
                out.write("获取目录结构失败: 服务器返回错误状态码: 404\n")
            return 0
        ran.append(3000)
        (dest / "0001.jpg").write_bytes(b"ok")
        return 0

    cfg = bw.Config(
        out_dir=tmp_path / "out",
        state_dir=tmp_path / "state",
        min_free_gb=0,
        max_stall_retries=2,
        stall_cooldown_minutes=30,
    )
    worker = bw.BookgetWorker(cfg, hub=hub, runner=runner, resolver=fake_public_dns)

    # Run 1: partial download makes progress (5/20 pages) -> continuing, no cooldown
    assert worker.once() == 1
    assert ran[-1] == 2901
    assert hub.labels_by_issue[2901] == {"book scan"}

    # Run 2: NLC 404 stall (0 new files, 5 existing) -> retry 1/2 with 30m cooldown
    phase["2901"] = "stall"
    assert worker.once() == 1
    assert ran[-1] == 2901
    assert hub.labels_by_issue[2901] == {"book scan"}
    assert "retry (1/2) after 30m cooldown" in hub.comments[-1][1]

    # While 2901 is cooling down, a fresh worker instance skips 2901 and runs #3000 instead
    worker2 = bw.BookgetWorker(cfg, hub=hub, runner=runner, resolver=fake_public_dns)
    assert worker2.once() == 1
    assert ran[-1] == 3000
    assert hub.labels_by_issue[3000] == {"book scan-done"}
    hub.issues = [stalled]

    # Still cooling down -> once() returns 0
    assert worker2.once() == 0

    # After 30m cooldown expires, renewed progress resets stall count to 0
    clock["t"] += 30 * 60 + 1
    phase["2901"] = "more"
    assert worker2.once() == 1
    assert ran[-1] == 2901
    assert worker2._stall_count(2901) == 0

    # Two consecutive stalls after cooldowns, then exhaustion -> bookget-failed
    phase["2901"] = "stall"
    assert worker2.once() == 1
    assert "retry (1/2) after 30m cooldown" in hub.comments[-1][1]
    clock["t"] += 30 * 60 + 1
    assert worker2.once() == 1
    assert "retry (2/2) after 60m cooldown" in hub.comments[-1][1]
    clock["t"] += 60 * 60 + 1
    assert worker2.once() == 1
    assert hub.labels_by_issue[2901] == {"book scan-failed"}
    assert worker2._stall_count(2901) == 0

    # If retries.json cannot be written, stall fails immediately instead of looping forever
    def broken_save(_data):
        raise OSError("disk full")

    monkeypatch.setattr(worker2, "_save_retries", broken_save)
    assert worker2.process_issue(stalled) == "failed"
    assert hub.labels_by_issue[2901] == {"book scan-failed"}


def test_nothing_the_worker_writes_names_the_program(tmp_path):
    texts = []
    for outcome in ("done", "part", "nothing", "crash"):
        hub = FakeHub([{"number": 7, "title": "廣韻", "body": "https://dl.ndl.go.jp/pid/1", "comments": [], "labels": [{"name": "book scan"}]}])

        def runner(cfg, urls, dest, log_path, outcome=outcome):
            if outcome == "crash":
                raise OSError("bookget is gone")
            if outcome != "nothing":
                dest.mkdir(parents=True, exist_ok=True)
                (dest / "1.jpg").write_bytes(b"x")
            return 0 if outcome == "done" else 1

        cfg = bw.Config(out_dir=tmp_path / outcome / "out", state_dir=tmp_path / outcome / "state", min_free_gb=0)
        bw.BookgetWorker(cfg, hub=hub, runner=runner, resolver=fake_public_dns).once()
        texts += [text for _, text in hub.comments]
    assert len(texts) == 4 and not any(word in "\n".join(texts).lower() for word in ("bookget", "issue-7", "worker"))


def test_a_new_title_does_not_start_a_download_again_from_nothing(tmp_path):
    seen = []

    def runner(cfg, urls, dest, log_path):
        seen.append(dest)
        dest.mkdir(parents=True, exist_ok=True)
        (dest / f"{len(seen)}.jpg").write_bytes(b"x")
        return 0

    cfg = bw.Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state", min_free_gb=0)
    for title in ("bookget: 廣韻", "廣韻（元刻本）"):
        hub = FakeHub([{"number": 7, "title": title, "body": "https://dl.ndl.go.jp/pid/1", "comments": [], "labels": [{"name": "book scan"}]}])
        bw.BookgetWorker(cfg, hub=hub, runner=runner, resolver=fake_public_dns).once()
    assert seen[0] == seen[1]
