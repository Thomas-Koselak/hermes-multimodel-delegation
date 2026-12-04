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

for p in (str(HERMES), str(PLUGIN)):
    if p not in sys.path:
        sys.path.insert(0, p)

from agent.delegation_provider import DelegationProvider, RESERVED_TASK_PARAMETERS, ROUTE_KEYS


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
    "max_iterations": 100,
    "max_concurrent_children": 3,
    "fallback_providers": [{"provider": "xai-oauth", "model": "grok-4.6"}],
}


def main() -> None:
    mod = load_plugin()
    provider = mod.MultiModelDelegationProvider()

    assert isinstance(provider, DelegationProvider)
    assert provider.name == "multimodel"
    assert provider.display_name == "Multi-Model Delegation"

    declared = provider.task_parameters(BASE)
    assert set(declared) == {"target_model", "target_provider", "worker_profile", "tier"}
    assert not (set(declared) & RESERVED_TASK_PARAMETERS)

    # Default: config route survives, including the fallback chain; lifecycle keys are dropped.
    route = provider.route_task({"goal": "g"}, BASE)
    assert route["provider"] == "nous"
    assert route["model"] == "deepseek/deepseek-v4.1-flash-1017"
    assert route["fallback_providers"] == BASE["fallback_providers"]
    assert "max_iterations" not in route
    assert set(route) <= ROUTE_KEYS

    # Model only: provider and fallbacks stay.
    route = provider.route_task(
        {"goal": "g", "target_model": "upstage/solar-mini-4-5:free"}, BASE
    )
    assert route["provider"] == "nous"
    assert route["model"] == "upstage/solar-mini-4-5:free"
    assert route["fallback_providers"] == BASE["fallback_providers"]
    assert route["label"] == "nous:upstage/solar-mini-4-5:free"

    # Provider only: model stays configured (caller must pick a compatible model).
    route = provider.route_task({"goal": "g", "target_provider": "xai-oauth"}, BASE)
    assert route["provider"] == "xai-oauth"
    assert route["model"] == "deepseek/deepseek-v4.1-flash-1017"

    # Both: explicit override + descriptive label.
    route = provider.route_task(
        {"goal": "g", "target_provider": "xai-oauth", "target_model": "grok-4.6"}, BASE
    )
    assert route["provider"] == "xai-oauth"
    assert route["model"] == "grok-4.6"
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

    # Unknown keys never leak into the route.
    route = provider.route_task({"goal": "g", "something_else": "x"}, BASE)
    assert "something_else" not in route

    print("all multimodel-delegation tests passed")


if __name__ == "__main__":
    main()
