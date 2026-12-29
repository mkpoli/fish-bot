"""Wall-clock deadline enforcement for model HTTP reads and memory consolidation (mkpoli/fish-bot#183)."""
from types import SimpleNamespace

import pytest

import fish_bot


class _FakeSock:
    def __init__(self) -> None:
        self.timeouts: list[float] = []

    def settimeout(self, value: float) -> None:
        self.timeouts.append(value)


class _TrickleResponse:
    """Simulates DeepSeek trickling keep-alive whitespace on every read1()."""

    def __init__(self, clock: list[float], chunks: list[tuple[float, bytes]]) -> None:
        self._clock = clock
        self._chunks = list(chunks)
        self.sock = _FakeSock()
        self.fp = SimpleNamespace(raw=SimpleNamespace(_sock=self.sock))

    def read1(self, _size: int = 16384) -> bytes:
        if not self._chunks:
            return b""
        delay, payload = self._chunks.pop(0)
        self._clock[0] += delay
        return payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def test_read_with_deadline_aborts_keepalive_trickle(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(fish_bot.time, "monotonic", lambda: clock[0])
    # Each keep-alive space arrives every 15s (< 60s socket timeout), but total exceeds 60s.
    resp = _TrickleResponse(clock, [(15.0, b" ")] * 10)
    with pytest.raises(TimeoutError, match="total timeout"):
        fish_bot._read_with_deadline(resp, deadline=160.0)
    # Socket timeout shrinks on each chunk and stops once deadline is reached.
    assert resp.sock.timeouts == [60.0, 45.0, 30.0, 15.0]


def test_read_with_deadline_reads_normal_chunked_response(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(fish_bot.time, "monotonic", lambda: clock[0])
    resp = _TrickleResponse(clock, [(1.0, b'{"ok":'), (1.0, b' true}')])
    assert fish_bot._read_with_deadline(resp, deadline=160.0) == b'{"ok": true}'


def test_send_does_not_retry_after_wall_clock_budget_exhausted(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(fish_bot.time, "monotonic", lambda: clock[0])
    calls = 0

    def slow_urlopen(_request, timeout=None):
        nonlocal calls
        calls += 1
        return _TrickleResponse(clock, [(20.0, b" ")] * 5)

    monkeypatch.setattr(fish_bot, "_require_service", lambda: None)
    monkeypatch.setattr(fish_bot.urllib.request, "urlopen", slow_urlopen)
    model = fish_bot.DeepSeek("key")
    model._sleep = lambda _s: None
    with pytest.raises(fish_bot.ModelError, match="could not be reached"):
        model._send({"messages": []}, timeout=60.0)
    # Must abort after the single 60s budget instead of retrying for another 60s.
    assert calls == 1


def test_remember_shares_single_memory_timeout_budget(monkeypatch):
    clock = [2000.0]
    monkeypatch.setattr(fish_bot.time, "monotonic", lambda: clock[0])
    seen_timeouts: list[float] = []

    model = fish_bot.DeepSeek("key")
    model._sleep = lambda _s: None

    def slow_empty_ask(*_args, timeout=None, **_kwargs):
        seen_timeouts.append(timeout)
        # First call consumes 56s of the 60s budget and returns empty content.
        clock[0] += 56.0
        return ""

    monkeypatch.setattr(model, "_ask", slow_empty_ask)
    row = {"event_id": "$e1", "sender": "@u:e", "ts": 1000, "body": "hello"}
    with pytest.raises(fish_bot.ModelError):
        model.remember("room", [row], {"@u:e": "U"}, [], bot_user_id="@bot:e")
    # Only 4s remained (< 5s), so remember() does not launch a second blocking attempt.
    assert seen_timeouts == [fish_bot.MEMORY_TIMEOUT]


def test_read_with_deadline_handles_real_content_length_http_response():
    """HTTPResponse.read1() closes the socket on final Content-Length byte; next loop must not touch closed sock."""
    import http.server
    import threading
    import urllib.request

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'{"ok": true}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5.0) as resp:
            assert fish_bot._read_with_deadline(resp, fish_bot.time.monotonic() + 5.0) == b'{"ok": true}'
    finally:
        thread.join(timeout=2.0)
        server.server_close()


def test_send_bounds_http_error_body_read(monkeypatch):
    import urllib.error

    clock = [100.0]
    monkeypatch.setattr(fish_bot.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(fish_bot, "_require_service", lambda: None)

    class SlowErr:
        def __init__(self):
            self.sock = _FakeSock()
            self.fp = SimpleNamespace(raw=SimpleNamespace(_sock=self.sock))

        def read1(self, _n=16384):
            clock[0] += 10.0
            return b"x" * 100

        def close(self):
            pass

    slow_err = SlowErr()
    err = urllib.error.HTTPError("https://example.invalid", 400, "Bad Request", {}, slow_err)
    monkeypatch.setattr(fish_bot.urllib.request, "urlopen", lambda *_a, **_kw: (_ for _ in ()).throw(err))
    model = fish_bot.DeepSeek("key")
    with pytest.raises(fish_bot.ModelError, match="400: Bad Request"):
        model._send({}, timeout=1.0)
    # Stopped after the single read exceeded the 1s deadline and updated the socket timeout.
    assert clock[0] == 110.0 and slow_err.sock.timeouts == [1.0]
