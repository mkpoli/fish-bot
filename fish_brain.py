"""Customizable configuration and plugin system for fish-bot model providers (fish-brain).

Stdlib-only (Python 3.11+). By default DeepSeek is enabled and Gemini (Helium/Hydrogen)
is disabled; both built-in and external provider plugins can be configured, ordered,
and routed per task through ``[brain]`` in ``config.toml``.
"""

from __future__ import annotations

import contextlib
import dataclasses
import importlib
import importlib.metadata
import logging
import math
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger("fish-bot")

MAX_WEEKLY_USD = 140.0

BRAIN_TASKS = frozenset({
    "chat",
    "visit",
    "decide",
    "remember",
    "digest",
    "recap",
    "translate",
    "search",
    "fetch",
})

DEFAULT_CAPABILITIES = frozenset({
    "chat",
    "visit",
    "decide",
    "remember",
    "digest",
    "recap",
    "translate",
})

DEEPSEEK_CAPABILITIES = DEFAULT_CAPABILITIES | frozenset({"search"})
GEMINI_CAPABILITIES = DEFAULT_CAPABILITIES | frozenset({"search", "fetch"})


def _finite(value: Any, default: float) -> float:
    if isinstance(value, bool):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _resolve_path(value: Any, base_dir: Path, field_name: str) -> Path | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a path")
    resolved = Path(value).expanduser()
    return resolved if resolved.is_absolute() else (base_dir / resolved)


def _breaker_open(model: Any) -> bool:
    return bool(hasattr(model, "breaker_open") and model.breaker_open())


@dataclasses.dataclass(frozen=True)
class ProviderConfig:
    """Configuration for a single fish-brain model provider."""

    name: str
    enabled: bool
    model: str = ""
    api_key_file: Path | None = None
    weekly_usd: float | None = None
    options: dict[str, Any] = dataclasses.field(default_factory=dict)
    enabled_explicit: bool = False


@dataclasses.dataclass(frozen=True)
class BrainConfig:
    """Parsed ``[brain]`` configuration merged with top-level provider tables."""

    order: tuple[str, ...] = ()
    tasks: dict[str, tuple[str, ...]] = dataclasses.field(default_factory=dict)
    plugins: tuple[str, ...] = ()
    providers: dict[str, ProviderConfig] = dataclasses.field(default_factory=dict)
    explicit_order: bool = False

    def enabled_providers(self) -> tuple[str, ...]:
        """Return enabled provider names in configured priority order."""
        ordered: list[str] = []
        for name in self.order:
            cfg = self.providers.get(name)
            if cfg is not None and cfg.enabled and name not in ordered:
                ordered.append(name)
        for name, cfg in self.providers.items():
            if cfg.enabled and name not in ordered:
                ordered.append(name)
        return tuple(ordered)

    def provider(self, name: str) -> ProviderConfig | None:
        return self.providers.get(name)

    @classmethod
    def from_toml(
        cls,
        raw: dict[str, Any],
        base_dir: Path,
        *,
        default_deepseek_model: str = "deepseek-flash",
        default_gemini_model: str = "gemini-helium",
        default_gemini_url: str = "https://generativelanguage.googleapis.com/v1beta/interactions",
        default_weekly_usd: float = 5.25,
        default_deepseek_weekly_usd: float = 2.0,
    ) -> BrainConfig:
        brain = raw.get("brain") or {}
        if not isinstance(brain, dict):
            raise TypeError("brain must be a table")
        gemini_top = raw.get("gemini") or {}
        deepseek_top = raw.get("deepseek") or {}
        budget_top = raw.get("budget") or {}
        if not isinstance(gemini_top, dict) or not isinstance(deepseek_top, dict) or not isinstance(budget_top, dict):
            raise TypeError("gemini, deepseek and budget must be tables")

        raw_plugins = brain.get("plugins", [])
        if not isinstance(raw_plugins, list) or any(not isinstance(item, str) or not item.strip() for item in raw_plugins):
            raise ValueError("brain.plugins must be a list of module specifications")
        plugins = tuple(item.strip() for item in raw_plugins)

        raw_order = brain.get("order", [])
        if not isinstance(raw_order, list) or any(not isinstance(item, str) or not item.strip() for item in raw_order):
            raise ValueError("brain.order must be a list of provider names")
        order = tuple(dict.fromkeys(item.strip().lower() for item in raw_order))

        raw_tasks = brain.get("tasks") or {}
        if not isinstance(raw_tasks, dict):
            raise TypeError("brain.tasks must be a table")
        tasks: dict[str, tuple[str, ...]] = {}
        for task_name, task_providers in raw_tasks.items():
            if not isinstance(task_name, str) or task_name.strip().lower() not in BRAIN_TASKS:
                raise ValueError(f"brain.tasks.{task_name} is not a known task")
            if not isinstance(task_providers, list) or any(
                not isinstance(item, str) or not item.strip() for item in task_providers
            ):
                raise ValueError(f"brain.tasks.{task_name} must be a list of provider names")
            tasks[task_name.strip().lower()] = tuple(dict.fromkeys(item.strip().lower() for item in task_providers))

        raw_providers = brain.get("providers") or {}
        if not isinstance(raw_providers, dict):
            raise TypeError("brain.providers must be a table")

        providers: dict[str, ProviderConfig] = {}

        def _parse_bool(table: dict[str, Any], key: str, label: str) -> bool | None:
            if key not in table:
                return None
            val = table[key]
            if not isinstance(val, bool):
                raise TypeError(f"{label}.{key} must be true or false")
            return val

        def _parse_budget(table: dict[str, Any], fallback: float | None) -> float | None:
            if "weekly_usd" not in table:
                return fallback
            val = _finite(table["weekly_usd"], fallback if fallback is not None else 0.0)
            return max(0.0, min(MAX_WEEKLY_USD, val))

        # Built-in: DeepSeek (enabled by default).
        ds_brain = raw_providers.get("deepseek") or {}
        if not isinstance(ds_brain, dict):
            raise TypeError("brain.providers.deepseek must be a table")
        ds_merged = {**deepseek_top, **ds_brain}
        ds_enabled_explicit = _parse_bool(ds_brain, "enabled", "brain.providers.deepseek")
        if ds_enabled_explicit is None:
            ds_enabled_explicit = _parse_bool(deepseek_top, "enabled", "deepseek")
        ds_key = _resolve_path(ds_merged.get("api_key_file"), base_dir, "deepseek.api_key_file")
        ds_enabled = True if ds_enabled_explicit is None else ds_enabled_explicit
        ds_model = str(ds_merged.get("model", default_deepseek_model)).strip() or default_deepseek_model
        ds_budget_default = max(
            0.0,
            min(MAX_WEEKLY_USD, _finite(budget_top.get("deepseek_weekly_usd", default_deepseek_weekly_usd), default_deepseek_weekly_usd)),
        )
        ds_weekly = _parse_budget(ds_merged, ds_budget_default)
        ds_options = {
            k: v for k, v in ds_merged.items() if k not in ("enabled", "model", "api_key_file", "weekly_usd")
        }
        providers["deepseek"] = ProviderConfig(
            name="deepseek",
            enabled=ds_enabled,
            model=ds_model,
            api_key_file=ds_key,
            weekly_usd=ds_weekly,
            options=ds_options,
            enabled_explicit=ds_enabled_explicit is not None,
        )

        # Built-in: Gemini (Helium/Hydrogen) — disabled by default due to cost.
        gm_brain = raw_providers.get("gemini") or {}
        if not isinstance(gm_brain, dict):
            raise TypeError("brain.providers.gemini must be a table")
        gm_merged = {**gemini_top, **gm_brain}
        gm_enabled_explicit = _parse_bool(gm_brain, "enabled", "brain.providers.gemini")
        if gm_enabled_explicit is None:
            gm_enabled_explicit = _parse_bool(gemini_top, "enabled", "gemini")
        gm_enabled = False if gm_enabled_explicit is None else gm_enabled_explicit
        gm_key = _resolve_path(gm_merged.get("api_key_file"), base_dir, "gemini.api_key_file")
        gm_model = str(gm_merged.get("model", default_gemini_model)).strip() or default_gemini_model
        gm_url = str(gm_merged.get("url", default_gemini_url)).strip() or default_gemini_url
        gm_budget_default = max(
            0.0,
            min(MAX_WEEKLY_USD, _finite(budget_top.get("weekly_usd", default_weekly_usd), default_weekly_usd)),
        )
        gm_weekly = _parse_budget(gm_merged, gm_budget_default)
        gm_options = {
            k: v for k, v in gm_merged.items() if k not in ("enabled", "model", "api_key_file", "weekly_usd")
        }
        gm_options.setdefault("url", gm_url)
        providers["gemini"] = ProviderConfig(
            name="gemini",
            enabled=gm_enabled,
            model=gm_model,
            api_key_file=gm_key,
            weekly_usd=gm_weekly,
            options=gm_options,
            enabled_explicit=gm_enabled_explicit is not None,
        )

        # Custom plugin providers from [brain.providers.<name>].
        for raw_name, table in raw_providers.items():
            name = str(raw_name).strip().lower()
            if name in ("deepseek", "gemini"):
                continue
            if not name:
                raise ValueError("brain.providers names must not be empty")
            if not isinstance(table, dict):
                raise TypeError(f"brain.providers.{name} must be a table")
            enabled_val = _parse_bool(table, "enabled", f"brain.providers.{name}")
            enabled = True if enabled_val is None else enabled_val
            key_file = _resolve_path(table.get("api_key_file"), base_dir, f"brain.providers.{name}.api_key_file")
            model_name = str(table.get("model", "")).strip()
            weekly = _parse_budget(table, None)
            options = {
                k: v for k, v in table.items() if k not in ("enabled", "model", "api_key_file", "weekly_usd")
            }
            providers[name] = ProviderConfig(
                name=name,
                enabled=enabled,
                model=model_name,
                api_key_file=key_file,
                weekly_usd=weekly,
                options=options,
                enabled_explicit=enabled_val is not None,
            )

        explicit_order = bool(order)
        if not order:
            # Default order: DeepSeek first, then any custom enabled providers, then Gemini last.
            default_order: list[str] = []
            if providers["deepseek"].enabled:
                default_order.append("deepseek")
            for name, cfg in providers.items():
                if name not in ("deepseek", "gemini") and cfg.enabled:
                    default_order.append(name)
            if providers["gemini"].enabled:
                default_order.append("gemini")
            order = tuple(default_order)

        return cls(
            order=order,
            tasks=tasks,
            plugins=plugins,
            providers=providers,
            explicit_order=explicit_order,
        )


@dataclasses.dataclass(frozen=True)
class BrainPlugin:
    """Descriptor for a registered fish-brain model provider plugin."""

    name: str
    factory: Callable[[ProviderConfig, dict[str, Any]], Any]
    default_enabled: bool = False
    default_model: str = ""
    default_weekly_usd: float = 2.0
    purse_prefix: str = ""
    capabilities: frozenset[str] = DEFAULT_CAPABILITIES
    requires_api_key: bool = True


class BrainRegistry:
    """Registry of built-in and dynamically loaded fish-brain provider plugins."""

    def __init__(self) -> None:
        self._plugins: dict[str, BrainPlugin] = {}

    def register(self, plugin: BrainPlugin) -> None:
        key = plugin.name.strip().lower()
        if not key:
            raise ValueError("plugin name must not be empty")
        self._plugins[key] = dataclasses.replace(plugin, name=key)

    def get(self, name: str) -> BrainPlugin | None:
        return self._plugins.get(name.strip().lower())

    def names(self) -> tuple[str, ...]:
        return tuple(self._plugins)

    def load_plugin(self, spec: str) -> None:
        """Load an external plugin from ``module.path`` or ``module.path:attr``."""
        module_name, _, attr = spec.strip().partition(":")
        if not module_name:
            raise ValueError(f"invalid plugin spec: {spec!r}")
        module = importlib.import_module(module_name)
        target = getattr(module, attr) if attr else getattr(module, "register", None)
        if isinstance(target, BrainPlugin):
            self.register(target)
            return
        if callable(target):
            result = target(self)
            if isinstance(result, BrainPlugin):
                self.register(result)
            return
        raise TypeError(f"plugin {spec!r} must expose a BrainPlugin or callable register(registry)")

    def load_entry_points(self, group: str = "fish_brain.plugins") -> None:
        """Discover installed plugins registered under the ``fish_brain.plugins`` entry-point group."""
        try:
            eps = importlib.metadata.entry_points(group=group)
        except Exception:
            return
        for ep in eps:
            try:
                loaded = ep.load()
                if isinstance(loaded, BrainPlugin):
                    self.register(loaded)
                elif callable(loaded):
                    result = loaded(self)
                    if isinstance(result, BrainPlugin):
                        self.register(result)
            except Exception as error:
                log.warning("could not load fish-brain entry point %s: %s", ep.name, error)


class FishBrain:
    """Routes chat, issue, memory, digest, recap, translate, and lookup tasks across enabled providers."""

    def __init__(
        self,
        providers: dict[str, Any],
        *,
        order: tuple[str, ...] = (),
        tasks: dict[str, tuple[str, ...]] | None = None,
        capabilities: dict[str, frozenset[str]] | None = None,
        explicit_order: bool = False,
        provider_budgets: dict[str, tuple[float, str]] | None = None,
    ) -> None:
        self._providers: dict[str, Any] = {
            name.strip().lower(): model for name, model in providers.items() if model is not None
        }
        resolved_order: list[str] = []
        for name in order:
            key = name.strip().lower()
            if key in self._providers and key not in resolved_order:
                resolved_order.append(key)
        for key in self._providers:
            if key not in resolved_order:
                resolved_order.append(key)
        self.order: tuple[str, ...] = tuple(resolved_order)
        self.tasks: dict[str, tuple[str, ...]] = {
            k.strip().lower(): tuple(v) for k, v in (tasks or {}).items()
        }
        self._capabilities: dict[str, frozenset[str]] = {
            k.strip().lower(): v for k, v in (capabilities or {}).items()
        }
        self.explicit_order: bool = explicit_order
        self._provider_budgets: dict[str, tuple[float, str]] = {
            k.strip().lower(): v for k, v in (provider_budgets or {}).items()
        }

    def bind(
        self,
        *,
        store: Any = None,
        state: Any = None,
        purse_cls: Any = None,
        on_call: Callable[[str, Any], None] | None = None,
        default_weekly_usd: float = 2.0,
    ) -> None:
        """Wire purses, circuit-breaker persistence, and outage callbacks on every active provider."""
        for name in self.order:
            model = self._providers[name]
            if store is not None and purse_cls is not None and getattr(model, "purse", None) is None:
                weekly, prefix = self._provider_budgets.get(
                    name,
                    (default_weekly_usd, "" if name == "gemini" else f"{name}:"),
                )
                model.purse = purse_cls(store, weekly, prefix=prefix)
            if state is not None and hasattr(model, "restore_breaker"):
                model_name = getattr(model, "name", name)
                if getattr(model, "_on_breaker_change", None) is None:
                    saved = state.load_breaker(model_name)
                    if saved is not None:
                        model.restore_breaker(
                            until_epoch=saved.get("until") or 0.0,
                            streak=saved.get("streak") or 0,
                            depleted=bool(saved.get("depleted")),
                        )
                    model._on_breaker_change = (
                        lambda until, streak, depleted, n=model_name: state.save_breaker(
                            n, until=until, streak=streak, depleted=depleted
                        )
                    )
            if on_call is not None and getattr(model, "on_call", None) is None:
                model_name = getattr(model, "name", name)
                model.on_call = lambda error, n=model_name: on_call(n, error)

    @classmethod
    def build(
        cls,
        brain_config: BrainConfig,
        registry: BrainRegistry,
        *,
        secret_reader: Callable[[Path], str],
        context: dict[str, Any] | None = None,
        store: Any = None,
        state: Any = None,
        purse_cls: Any = None,
        on_call: Callable[[str, Any], None] | None = None,
        load_entry_points: bool = False,
    ) -> FishBrain:
        if load_entry_points:
            registry.load_entry_points()
        for spec in brain_config.plugins:
            registry.load_plugin(spec)

        # Validate every provider referenced in brain.order and brain.tasks.
        for name in brain_config.order:
            if registry.get(name) is None:
                raise ValueError(f"unknown fish-brain provider in brain.order: {name!r}")
        for task_name, task_providers in brain_config.tasks.items():
            for name in task_providers:
                if registry.get(name) is None:
                    raise ValueError(f"unknown fish-brain provider in brain.tasks.{task_name}: {name!r}")

        ctx = dict(context or {})
        ctx["secret_reader"] = secret_reader
        built: dict[str, Any] = {}
        capabilities: dict[str, frozenset[str]] = {}
        budgets: dict[str, tuple[float, str]] = {}

        for name in brain_config.enabled_providers():
            pcfg = brain_config.providers[name]
            plugin = registry.get(name)
            if plugin is None:
                raise ValueError(f"unknown fish-brain provider plugin: {name!r}")
            is_enabled = pcfg.enabled if pcfg.enabled_explicit else plugin.default_enabled
            if not is_enabled:
                continue
            if plugin.requires_api_key and pcfg.api_key_file is None:
                continue
            effective_cfg = dataclasses.replace(
                pcfg,
                enabled=is_enabled,
                model=pcfg.model or plugin.default_model,
            )
            model = plugin.factory(effective_cfg, ctx)
            if model is None:
                continue
            weekly = effective_cfg.weekly_usd if effective_cfg.weekly_usd is not None else plugin.default_weekly_usd
            built[name] = model
            capabilities[name] = plugin.capabilities
            budgets[name] = (weekly, plugin.purse_prefix)

        brain = cls(
            built,
            order=brain_config.order,
            tasks=brain_config.tasks,
            capabilities=capabilities,
            explicit_order=brain_config.explicit_order,
            provider_budgets=budgets,
        )
        brain.bind(store=store, state=state, purse_cls=purse_cls, on_call=on_call)
        return brain

    @classmethod
    def from_models(
        cls,
        *,
        gemini: Any = None,
        deepseek: Any = None,
        extra: dict[str, Any] | None = None,
        order: tuple[str, ...] = (),
        tasks: dict[str, tuple[str, ...]] | None = None,
        store: Any = None,
        state: Any = None,
        purse_cls: Any = None,
        weekly_usd: float = 5.25,
        deepseek_weekly_usd: float = 2.0,
        on_call: Callable[[str, Any], None] | None = None,
    ) -> FishBrain:
        providers: dict[str, Any] = {}
        capabilities: dict[str, frozenset[str]] = {}
        if deepseek is not None:
            providers["deepseek"] = deepseek
            capabilities["deepseek"] = DEEPSEEK_CAPABILITIES
            if store is not None and purse_cls is not None and getattr(deepseek, "purse", None) is None:
                deepseek.purse = purse_cls(store, deepseek_weekly_usd, prefix="deepseek:")
        if gemini is not None:
            providers["gemini"] = gemini
            capabilities["gemini"] = GEMINI_CAPABILITIES
            if store is not None and purse_cls is not None and getattr(gemini, "purse", None) is None:
                gemini.purse = purse_cls(store, weekly_usd)
        for name, model in (extra or {}).items():
            if model is not None:
                key = name.strip().lower()
                providers[key] = model
                capabilities.setdefault(key, DEFAULT_CAPABILITIES)
        for name, model in providers.items():
            if state is not None and hasattr(model, "restore_breaker"):
                model_name = getattr(model, "name", name)
                saved = state.load_breaker(model_name)
                if saved is not None:
                    model.restore_breaker(
                        until_epoch=saved.get("until") or 0.0,
                        streak=saved.get("streak") or 0,
                        depleted=bool(saved.get("depleted")),
                    )
                model._on_breaker_change = (
                    lambda until, streak, depleted, n=model_name: state.save_breaker(
                        n, until=until, streak=streak, depleted=depleted
                    )
                )
            if on_call is not None:
                model_name = getattr(model, "name", name)
                model.on_call = lambda error, n=model_name: on_call(n, error)
        if not order:
            # Preserve legacy caller order when both gemini and deepseek are explicitly injected
            # directly into Bot(..., gemini=..., deepseek=...).
            order = tuple(k for k in ("gemini", "deepseek", *(extra or ())) if k in providers)
        return cls(providers, order=order, tasks=tasks, capabilities=capabilities)

    @property
    def primary_name(self) -> str:
        return self.order[0] if self.order else ""

    @property
    def primary(self) -> Any | None:
        return self._providers.get(self.order[0]) if self.order else None

    @property
    def primary_model_name(self) -> str:
        model = self.primary
        return str(getattr(model, "model", "")) if model is not None else ""

    def provider(self, name: str) -> Any | None:
        return self._providers.get(name.strip().lower())

    def set_provider(
        self,
        name: str,
        model: Any | None,
        *,
        capabilities: frozenset[str] | None = None,
    ) -> None:
        """Attach, replace, or remove a provider on this brain at runtime."""
        key = name.strip().lower()
        if model is None:
            self._providers.pop(key, None)
            self.order = tuple(item for item in self.order if item != key)
            return
        self._providers[key] = model
        if capabilities is not None:
            self._capabilities[key] = capabilities
        elif key not in self._capabilities:
            if key == "deepseek":
                self._capabilities[key] = DEEPSEEK_CAPABILITIES
            elif key == "gemini":
                self._capabilities[key] = GEMINI_CAPABILITIES
            else:
                self._capabilities[key] = DEFAULT_CAPABILITIES
        if key not in self.order:
            self.order = (*self.order, key)

    def active_models(self) -> tuple[Any, ...]:
        return tuple(self._providers[name] for name in self.order)

    def supports(self, name: str, task: str) -> bool:
        caps = self._capabilities.get(name.strip().lower(), DEFAULT_CAPABILITIES)
        return task.strip().lower() in caps

    def candidates(
        self,
        task: str,
        *,
        prefer: tuple[str, ...] = (),
        skip_open_breaker: bool = True,
    ) -> list[tuple[str, Any]]:
        """Return ordered ``(name, model)`` candidates for ``task``."""
        task_key = task.strip().lower()
        if task_key in self.tasks:
            seq = self.tasks[task_key]
        elif prefer and not self.explicit_order:
            seq = tuple(dict.fromkeys((*prefer, *self.order)))
        else:
            seq = self.order
        out: list[tuple[str, Any]] = []
        for name in seq:
            model = self._providers.get(name)
            if model is None or not self.supports(name, task_key):
                continue
            if skip_open_breaker and _breaker_open(model):
                continue
            out.append((name, model))
        return out

    def has_budget(self, floor: float, *, task: str = "chat") -> bool:
        models = [m for _, m in self.candidates(task, skip_open_breaker=False)]
        if not models:
            models = list(self.active_models())
        return any(
            getattr(m, "purse", None) is None or m.purse.remaining() >= floor
            for m in models
        )

    def short(self, *, task: str = "chat") -> bool:
        models = [m for _, m in self.candidates(task, skip_open_breaker=True)]
        if not models:
            models = [m for _, m in self.candidates(task, skip_open_breaker=False)]
        if not models:
            return True
        return all(getattr(m, "purse", None) is not None and m.purse.short() for m in models)

    def may_visit(self, day_passed: float) -> bool:
        for _, model in self.candidates("visit", skip_open_breaker=True):
            purse = getattr(model, "purse", None)
            if purse is None or purse.may_visit(day_passed):
                return True
        return False

    def unasked(self, kind: str, *, task: str = "chat") -> contextlib.AbstractContextManager[Any]:
        """Protect every candidate provider's purse for an unsolicited turn."""
        cands = self.candidates(task, skip_open_breaker=False)
        purses: list[Any] = []
        seen: set[int] = set()
        for _, model in cands:
            purse = getattr(model, "purse", None)
            if purse is not None and id(purse) not in seen:
                seen.add(id(purse))
                purses.append(purse)
        if not purses:
            return contextlib.nullcontext()
        if len(purses) == 1:
            return purses[0].unasked(kind)

        @contextlib.contextmanager
        def _multi() -> Any:
            with contextlib.ExitStack() as stack:
                for purse in purses:
                    stack.enter_context(purse.unasked(kind))
                yield

        return _multi()

    def check(self) -> list[tuple[str, str]]:
        """Validate every active provider and return ``(provider_name, model_id)`` pairs."""
        results: list[tuple[str, str]] = []
        for name in self.order:
            model = self._providers[name]
            if hasattr(model, "check"):
                model.check()
            results.append((name, str(getattr(model, "model", name))))
        return results
