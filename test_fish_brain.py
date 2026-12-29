"""Tests for fish_brain customizable config, plugin system, and DeepSeek-only default."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from typing import Any

import pytest

import fish_bot
import fish_brain


class FakeModel:
    def __init__(self, name: str, model: str, *, fail: bool = False, depleted: bool = False,
                 breaker: bool = False, reply: str = "ok") -> None:
        self.name = name
        self.model = model
        self.fail = fail
        self._depleted = depleted
        self._breaker = breaker
        self.reply = reply
        self.purse: Any = None
        self.on_call: Any = None
        self.calls: list[str] = []
        self.checked = False

    def breaker_open(self) -> bool:
        return self._breaker

    def check(self) -> None:
        self.checked = True

    def act(self, *args: Any, **kwargs: Any) -> fish_bot.Action:
        self.calls.append("act")
        if self.fail:
            raise fish_bot.ModelError(f"{self.name} failed")
        return fish_bot.Action(say=(self.reply,), interest=0.9)

    def decide(self, *args: Any, **kwargs: Any) -> fish_bot.Decision:
        self.calls.append("decide")
        if self.fail:
            raise fish_bot.ModelError(f"{self.name} failed")
        return fish_bot.Decision(action="ignore", confidence=0.9)

    def remember(self, *args: Any, **kwargs: Any) -> fish_bot.Memory:
        self.calls.append("remember")
        if self.fail:
            raise fish_bot.ModelError(f"{self.name} failed")
        return fish_bot.Memory(summary=self.reply, keywords=(), edits=())

    def digest(self, *args: Any, **kwargs: Any) -> str:
        self.calls.append("digest")
        if self.fail:
            raise fish_bot.ModelError(f"{self.name} failed")
        return self.reply

    def recap(self, *args: Any, **kwargs: Any) -> str:
        self.calls.append("recap")
        if self.fail:
            raise fish_bot.ModelError(f"{self.name} failed")
        return self.reply

    def translate(self, *args: Any, **kwargs: Any) -> str:
        self.calls.append("translate")
        if self.fail:
            raise fish_bot.ModelError(f"{self.name} failed")
        return self.reply

    def search(self, query: str) -> list[dict[str, str]]:
        self.calls.append("search")
        if self.fail:
            raise fish_bot.ModelError(f"{self.name} failed")
        return [{"title": f"{self.name}:{query}", "url": "https://example.org"}]

    def fetch(self, url: str) -> str:
        self.calls.append("fetch")
        if self.fail:
            raise fish_bot.ModelError(f"{self.name} failed")
        return f"{self.name}:{url}"


def _write_key(tmp_path: Path, name: str, value: str = "secret-value") -> Path:
    p = tmp_path / name
    p.write_text(value, encoding="utf-8")
    return p


def test_gemini_disabled_by_default_even_when_key_configured(tmp_path: Path) -> None:
    _write_key(tmp_path, "matrix-token", "m-tok")
    _write_key(tmp_path, "gemini-key", "g-key")
    _write_key(tmp_path, "deepseek-key", "d-key")
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        '[matrix]\ntoken_file = "matrix-token"\n'
        '[gemini]\napi_key_file = "gemini-key"\nmodel = "gemini-helium"\n'
        '[deepseek]\napi_key_file = "deepseek-key"\n',
        encoding="utf-8",
    )
    cfg = fish_bot.Config.load(cfg_path)
    assert cfg.brain.providers["deepseek"].enabled is True
    assert cfg.brain.providers["gemini"].enabled is False
    assert cfg.brain.enabled_providers() == ("deepseek",)

    brain = fish_brain.FishBrain.build(
        cfg.brain,
        fish_bot.default_brain_registry(),
        secret_reader=fish_bot._secret,
        context={"repo": cfg.github_repo},
    )
    assert brain.order == ("deepseek",)
    assert brain.provider("deepseek") is not None
    assert brain.provider("gemini") is None
    assert brain.primary_model_name == fish_bot.DEEPSEEK_MODEL


def test_config_example_loads_deepseek_only_by_default() -> None:
    example = fish_bot.Config.load(Path(__file__).with_name("config.example.toml"))
    assert example.brain.providers["deepseek"].enabled is True
    assert example.brain.providers["gemini"].enabled is False
    assert example.brain.enabled_providers() == ("deepseek",)


def test_gemini_can_be_opted_in_and_ordered_via_brain_config(tmp_path: Path) -> None:
    _write_key(tmp_path, "matrix-token", "m-tok")
    _write_key(tmp_path, "gemini-key", "g-key")
    _write_key(tmp_path, "deepseek-key", "d-key")
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        '[matrix]\ntoken_file = "matrix-token"\n'
        '[brain]\norder = ["deepseek", "gemini"]\n'
        '[brain.tasks]\nrecap = ["gemini", "deepseek"]\n'
        '[brain.providers.deepseek]\nenabled = true\napi_key_file = "deepseek-key"\nmodel = "deepseek-flash"\n'
        '[brain.providers.gemini]\nenabled = true\napi_key_file = "gemini-key"\nmodel = "gemini-helium"\n',
        encoding="utf-8",
    )
    cfg = fish_bot.Config.load(cfg_path)
    assert cfg.brain.enabled_providers() == ("deepseek", "gemini")
    assert cfg.brain.tasks["recap"] == ("gemini", "deepseek")

    brain = fish_brain.FishBrain.build(
        cfg.brain,
        fish_bot.default_brain_registry(),
        secret_reader=fish_bot._secret,
        context={"repo": cfg.github_repo},
    )
    assert [n for n, _ in brain.candidates("chat")] == ["deepseek", "gemini"]
    assert [n for n, _ in brain.candidates("recap")] == ["gemini", "deepseek"]
    assert [n for n, _ in brain.candidates("fetch")] == ["gemini"]


def test_external_plugin_registration_and_task_routing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_key(tmp_path, "matrix-token", "m-tok")
    _write_key(tmp_path, "deepseek-key", "d-key")
    _write_key(tmp_path, "local-key", "l-key")

    created_options: list[dict[str, Any]] = []
    mod = types.ModuleType("fake_custom_brain_plugin")

    def register(registry: fish_brain.BrainRegistry) -> None:
        def factory(pcfg: fish_brain.ProviderConfig, ctx: dict[str, Any]) -> FakeModel:
            created_options.append(dict(pcfg.options))
            return FakeModel("local_llm", pcfg.model or "qwen-local", reply="from-plugin")

        registry.register(fish_brain.BrainPlugin(
            name="local_llm",
            factory=factory,
            default_enabled=True,
            default_model="qwen-local",
            default_weekly_usd=0.0,
            purse_prefix="local_llm:",
            capabilities=fish_brain.DEFAULT_CAPABILITIES,
            requires_api_key=False,
        ))

    mod.register = register  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "fake_custom_brain_plugin", mod)

    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        '[matrix]\ntoken_file = "matrix-token"\n'
        '[brain]\nplugins = ["fake_custom_brain_plugin:register"]\n'
        'order = ["local_llm", "deepseek"]\n'
        '[brain.tasks]\ndigest = ["local_llm"]\n'
        '[deepseek]\napi_key_file = "deepseek-key"\n'
        '[brain.providers.local_llm]\nenabled = true\nmodel = "qwen-32b"\nendpoint = "http://127.0.0.1:11434"\n',
        encoding="utf-8",
    )
    cfg = fish_bot.Config.load(cfg_path)
    brain = fish_brain.FishBrain.build(
        cfg.brain,
        fish_bot.default_brain_registry(),
        secret_reader=fish_bot._secret,
        context={"repo": cfg.github_repo},
    )
    assert brain.order == ("local_llm", "deepseek")
    assert brain.primary_model_name == "qwen-32b"
    assert created_options == [{"endpoint": "http://127.0.0.1:11434"}]
    assert [n for n, _ in brain.candidates("digest")] == ["local_llm"]
    assert [n for n, _ in brain.candidates("search")] == ["deepseek"]


def test_bot_and_services_work_deepseek_only_without_gemini(tmp_path: Path) -> None:
    store = fish_bot.Store(tmp_path / "chat.sqlite3")
    try:
        ds = FakeModel("DeepSeek", "deepseek-flash", reply="from-deepseek")
        brain = fish_brain.FishBrain.from_models(
            deepseek=ds,
            store=store,
            purse_cls=fish_bot.Purse,
            deepseek_weekly_usd=5.0,
        )
        assert brain.provider("gemini") is None
        assert brain.provider("deepseek") is ds
        assert brain.has_budget(0.1) is True
        assert brain.short() is False
        assert brain.may_visit(0.5) is True

        # Lookup works without Gemini (search uses DeepSeek; fetch skips Gemini).
        lookup = fish_bot.Lookup(None, None, store, owner="mkpoli", deepseek=ds, brain=brain)
        res = lookup.run("web_search", {"query": "tangut"})
        assert res["source"] == "deepseek-search"
        assert ds.calls == ["search"]

        # TranslateService works without Gemini.
        ts = fish_bot.TranslateService(token="tok", brain=brain)
        assert ts.translate("hello") == "from-deepseek"
        assert "translate" in ds.calls

        # Bot initializes cleanly with brain=DeepSeek-only and no Gemini.
        cfg = fish_bot.Config(user_id="@fish:example.org", memory_enabled=False, lookup_enabled=True)
        bot = fish_bot.Bot(cfg, store, matrix=object(), brain=brain)  # type: ignore[arg-type]
        assert bot.gemini is None
        assert bot.deepseek is ds
        assert bot._remember("room", [], {}, {}) == fish_bot.Memory(summary="from-deepseek", keywords=(), edits=())
        bot.report_outages()
    finally:
        store.close()


def test_brain_config_validation_errors(tmp_path: Path) -> None:
    _write_key(tmp_path, "matrix-token", "m-tok")
    bad_task = tmp_path / "bad_task.toml"
    bad_task.write_text(
        '[matrix]\ntoken_file = "matrix-token"\n[brain.tasks]\nunknown_task = ["deepseek"]\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="not a known task"):
        fish_bot.Config.load(bad_task)

    bad_enabled = tmp_path / "bad_enabled.toml"
    bad_enabled.write_text(
        '[matrix]\ntoken_file = "matrix-token"\n[gemini]\nenabled = "yes"\n',
        encoding="utf-8",
    )
    with pytest.raises(TypeError, match="must be true or false"):
        fish_bot.Config.load(bad_enabled)


def test_main_check_uses_only_enabled_providers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    _write_key(tmp_path, "matrix-token", "m-tok")
    _write_key(tmp_path, "deepseek-key", "d-key")
    _write_key(tmp_path, "gemini-key", "g-key")
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        '[matrix]\ntoken_file = "matrix-token"\n'
        '[gemini]\napi_key_file = "gemini-key"\nmodel = "gemini-helium"\n'
        '[deepseek]\napi_key_file = "deepseek-key"\n'
        '[github]\ntoken_file = "missing-gh"\n',
        encoding="utf-8",
    )

    class FakeMatrix:
        def __init__(self, homeserver: str, token: str) -> None:
            pass

        def whoami(self) -> str:
            return "@bigfatfish:glyphatlas.org"

    ds_checked: list[str] = []

    def fake_ds_check(self: Any) -> None:
        ds_checked.append(self.model)

    def fail_gemini_init(self: Any, *args: Any, **kwargs: Any) -> None:
        raise AssertionError("Gemini must not be constructed when disabled by default")

    monkeypatch.setattr(fish_bot, "Matrix", FakeMatrix)
    monkeypatch.setattr(fish_bot.DeepSeek, "check", fake_ds_check)
    monkeypatch.setattr(fish_bot.Gemini, "__init__", fail_gemini_init)

    fish_bot.main(["--config", str(cfg_path), "--check"])
    out = capsys.readouterr().out
    assert "brain: deepseek (deepseek-flash)" in out
    assert ds_checked == ["deepseek-flash"]


def test_review_regressions_purses_routing_and_plugin_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # 1. Budget clamping matches Config (max 140.0).
    _write_key(tmp_path, "matrix-token", "m-tok")
    _write_key(tmp_path, "deepseek-key", "d-key")
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        '[matrix]\ntoken_file = "matrix-token"\n'
        '[deepseek]\napi_key_file = "deepseek-key"\n'
        '[budget]\ndeepseek_weekly_usd = 500.0\n',
        encoding="utf-8",
    )
    cfg = fish_bot.Config.load(cfg_path)
    assert cfg.deepseek_weekly_usd == 140.0
    assert cfg.brain.providers["deepseek"].weekly_usd == 140.0

    # 2. Unknown provider in brain.order / brain.tasks raises ValueError.
    bad_route = tmp_path / "bad_route.toml"
    bad_route.write_text(
        '[matrix]\ntoken_file = "matrix-token"\n'
        '[deepseek]\napi_key_file = "deepseek-key"\n'
        '[brain.tasks]\nchat = ["deepskee"]\n',
        encoding="utf-8",
    )
    bad_cfg = fish_bot.Config.load(bad_route)
    with pytest.raises(ValueError, match="deepskee"):
        fish_brain.FishBrain.build(bad_cfg.brain, fish_bot.default_brain_registry(), secret_reader=fish_bot._secret)

    # 3. Plugin default_enabled=False and default_model are honored when omitted in config.
    reg = fish_bot.default_brain_registry()
    seen_models: list[str] = []
    reg.register(fish_brain.BrainPlugin(
        name="opt_in",
        factory=lambda pcfg, ctx: FakeModel("opt_in", pcfg.model),
        default_enabled=False,
        default_model="opt-v1",
        requires_api_key=False,
    ))
    reg.register(fish_brain.BrainPlugin(
        name="auto_on",
        factory=lambda pcfg, ctx: (seen_models.append(pcfg.model), FakeModel("auto_on", pcfg.model))[1],
        default_enabled=True,
        default_model="auto-v2",
        requires_api_key=False,
    ))
    plug_cfg_path = tmp_path / "plug.toml"
    plug_cfg_path.write_text(
        '[matrix]\ntoken_file = "matrix-token"\n'
        '[deepseek]\napi_key_file = "deepseek-key"\n'
        '[brain]\norder = ["auto_on", "deepseek"]\n'
        '[brain.providers.opt_in]\nendpoint = "http://127.0.0.1:9999"\n'
        '[brain.providers.auto_on]\nendpoint = "http://127.0.0.1:9998"\n',
        encoding="utf-8",
    )
    plug_cfg = fish_bot.Config.load(plug_cfg_path)
    plug_brain = fish_brain.FishBrain.build(plug_cfg.brain, reg, secret_reader=fish_bot._secret)
    assert plug_brain.provider("opt_in") is None
    assert plug_brain.provider("auto_on") is not None
    assert seen_models == ["auto-v2"]
    # Explicit brain.order is respected even when prefer=("deepseek",) is passed.
    assert [n for n, _ in plug_brain.candidates("remember", prefer=("deepseek",))] == ["auto_on", "deepseek"]

    # 4. Prefixed Purse.may_visit() counts prefixed visit spend, and unasked() wraps all candidate purses.
    store = fish_bot.Store(tmp_path / "chat.sqlite3")
    try:
        bot = fish_bot.Bot(plug_cfg, store, matrix=object(), brain=plug_brain)  # type: ignore[arg-type]
        assert bot.deepseek is not None and bot.deepseek.purse is not None
        assert plug_brain.provider("auto_on").purse is not None
        with plug_brain.unasked("visit", task="visit"):
            assert bot.deepseek.purse.work == "visit"
            assert plug_brain.provider("auto_on").purse.work == "visit"
        # Spend over the DeepSeek visit cap and confirm may_visit() rejects it.
        day = fish_bot.local_day(fish_bot.now_ms())
        store.count_usage("deepseek:visit", tokens_in=100, tokens_out=100, cost=50.0, day=day)
        assert bot.deepseek.purse.may_visit(0.5) is False
    finally:
        store.close()

    # 5. DeepSeek.check() validates /models response without live network calls.
    class FakeResp:
        status = 200

        def read(self) -> bytes:
            return b'{"data": [{"id": "deepseek-flash"}]}'

        def __enter__(self) -> FakeResp:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

    monkeypatch.setattr(fish_bot.urllib.request, "urlopen", lambda req, timeout=30: FakeResp())
    fish_bot.DeepSeek("key", "deepseek-flash").check()
    with pytest.raises(fish_bot.ModelError, match="does not serve"):
        fish_bot.DeepSeek("key", "missing-model").check()


