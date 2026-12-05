"""Unit tests for the multi-model delegation backend.

Run with:
    python tests/test_multimodel.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

HERMES = Path(
    r"C:\Program Files\WindowsApps\NousResearchInc.HermesAgent_2026.7946.591.0_x64__sznbd6dv1j3v4"
    r"\app\resources\agent-payload\hermes-agent"
)
PLUGIN = Path(__file__).resolve().parents[1]

for path in (str(HERMES), str(PLUGIN)):
    if path not in sys.path:
        sys.path.insert(0, path)

from agent.delegation_provider import (
    DelegationProvider,
    DelegationRouteError,
    RESERVED_TASK_PARAMETERS,
    ROUTE_KEYS,
)


def load_plugin():
    path = PLUGIN / "__init__.py"
    spec = importlib.util.spec_from_file_location("multimodel_delegation_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


BASE = {
    "provider": "nous",
    "model": "deepseek/deepseek-v4.1-flash-1017",
    "base_url": "https://api.example.invalid/v1",
    "api_key": "sk-config-only",
    "api_mode": "chat_completions",
    "max_iterations": 100,
    "max_concurrent_children": 3,
    "fallback_providers": [{"provider": "xai-oauth", "model": "grok-4.6"}],
    "backends": {
        "multimodel": {
            "profiles": ["researcher", "coding"],
            "providers": ["nous", "xai-oauth"],
            "models": ["grok-4.6", "upstage/solar-mini-4-5:free"],
        }
    },
}

EMPTY = {key: value for key, value in BASE.items() if key != "backends"}


def expect_refusal(call, needle: str) -> None:
    try:
        call()
    except DelegationRouteError as exc:
        assert needle in str(exc), str(exc)
    else:
        raise AssertionError(f"expected DelegationRouteError containing {needle!r}")


def main() -> None:
    mod = load_plugin()
    provider = mod.MultiModelDelegationProvider()

    assert isinstance(provider, DelegationProvider)
    assert provider.name == "multimodel"
    assert provider.display_name == "Multi-Model Delegation"

    # Allowlisted schema: all routing parameters are enum-constrained.
    declared = provider.task_parameters(BASE)
    assert set(declared) == {"target_model", "target_provider", "worker_profile", "tier"}
    assert declared["target_model"]["enum"] == ["grok-4.6", "upstage/solar-mini-4-5:free"]
    assert declared["target_provider"]["enum"] == ["nous", "xai-oauth"]
    assert declared["worker_profile"]["enum"] == ["researcher", "coding"]
    assert set(declared["tier"]["enum"]) == {"normal", "fast", "ultrafast"}
    assert not (set(declared) & RESERVED_TASK_PARAMETERS)

    # Default install: nothing is exposed except the service tier.
    declared_empty = provider.task_parameters(EMPTY)
    assert set(declared_empty) == {"tier"}

    # Default route survives, including the fallback chain; lifecycle keys are dropped.
    route = provider.route_task({"goal": "g"}, BASE)
    assert route["provider"] == "nous"
    assert route["model"] == "deepseek/deepseek-v4.1-flash-1017"
    assert route["base_url"] == BASE["base_url"]
    assert route["api_key"] == BASE["api_key"]
    assert route["api_mode"] == BASE["api_mode"]
    assert route["fallback_providers"] == BASE["fallback_providers"]
    assert "max_iterations" not in route
    assert set(route) <= ROUTE_KEYS

    # Model only: provider and endpoint credentials stay because no provider override occurred.
    route = provider.route_task(
        {"goal": "g", "target_model": "upstage/solar-mini-4-5:free"}, BASE
    )
    assert route["provider"] == "nous"
    assert route["model"] == "upstage/solar-mini-4-5:free"
    assert route["base_url"] == BASE["base_url"]
    assert route["api_key"] == BASE["api_key"]
    assert route["api_mode"] == BASE["api_mode"]
    assert route["fallback_providers"] == BASE["fallback_providers"]
    assert route["label"] == "nous:upstage/solar-mini-4-5:free"

    # Provider only: model stays configured, but inherited endpoint credentials are removed.
    route = provider.route_task({"goal": "g", "target_provider": "xai-oauth"}, BASE)
    assert route["provider"] == "xai-oauth"
    assert route["model"] == "deepseek/deepseek-v4.1-flash-1017"
    assert "base_url" not in route
    assert "api_key" not in route
    assert "api_mode" not in route

    # Both: explicit override + descriptive label, still no inherited credentials.
    route = provider.route_task(
        {"goal": "g", "target_provider": "xai-oauth", "target_model": "grok-4.6"}, BASE
    )
    assert route["provider"] == "xai-oauth"
    assert route["model"] == "grok-4.6"
    assert "base_url" not in route
    assert "api_key" not in route
    assert "api_mode" not in route
    assert route["label"] == "xai-oauth:grok-4.6"

    # Tier is a route key.
    route = provider.route_task({"goal": "g", "tier": "fast"}, BASE)
    assert route["service_tier"] == "fast"

    # Profile owns the route; conflicting overrides are not forwarded.
    route = provider.route_task(
        {
            "goal": "g",
            "worker_profile": "researcher",
            "target_provider": "xai-oauth",
            "target_model": "grok-4.6",
            "tier": "fast",
        },
        BASE,
    )
    assert route == {"profile": "researcher"}

    # Every unlisted target is refused, even if core's schema is stale.
    expect_refusal(
        lambda: provider.route_task({"goal": "g", "target_provider": "anthropic"}, BASE),
        "target_provider 'anthropic' is not allowlisted",
    )
    expect_refusal(
        lambda: provider.route_task({"goal": "g", "target_model": "gpt-6-sol-900k"}, BASE),
        "target_model 'gpt-6-sol-900k' is not allowlisted",
    )
    expect_refusal(
        lambda: provider.route_task({"goal": "g", "worker_profile": "admin"}, BASE),
        "worker_profile 'admin' is not allowlisted",
    )
    expect_refusal(
        lambda: provider.route_task({"goal": "g", "tier": "turbo"}, BASE),
        "tier 'turbo' is not valid",
    )

    # With no allowlist configured, every routing override fails closed.
    for parameter, value in (
        ("target_provider", "nous"),
        ("target_model", "grok-4.6"),
        ("worker_profile", "researcher"),
    ):
        expect_refusal(
            lambda parameter=parameter, value=value: provider.route_task(
                {"goal": "g", parameter: value}, EMPTY
            ),
            "no values are allowlisted",
        )

    # Unknown keys never leak into the route.
    route = provider.route_task({"goal": "g", "something_else": "x"}, BASE)
    assert "something_else" not in route

    print("all multimodel-delegation tests passed")


if __name__ == "__main__":
    main()
