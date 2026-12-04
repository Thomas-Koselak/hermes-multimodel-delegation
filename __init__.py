"""Multi-Model Delegation Backend (``delegation.backend: multimodel``).

Author: Thomas Koselak, Fort St John, BC, Canada

Enables heterogeneous subagent swarms: each subagent within a single
``delegate_task`` invocation can specify its own model, provider, profile, or tier.
"""

from __future__ import annotations

from typing import Any, Mapping
from agent.delegation_provider import DelegationProvider, ROUTE_KEYS


class MultiModelDelegationProvider(DelegationProvider):
    """Dynamic per-task model and provider routing for subagents."""

    @property
    def name(self) -> str:
        return "multimodel"

    @property
    def display_name(self) -> str:
        return "Multi-Model Delegation"

    @property
    def summary(self) -> str:
        return "Enables per-task model, provider, and profile routing inside delegate_task."

    def task_parameters(self, config: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
        """Declare per-task routing parameters for the delegate_task schema."""
        return {
            "target_model": {
                "type": "string",
                "description": (
                    "Optional model override for this subagent (e.g. 'grok-4.6', "
                    "'upstage/solar-mini-4-5:free', 'gpt-6-sol-900k')."
                ),
            },
            "target_provider": {
                "type": "string",
                "description": (
                    "Optional provider override for this subagent (e.g. 'xai-oauth', "
                    "'nous', 'gemini', 'openai-codex'). Without 'target_model', the "
                    "configured delegation model is kept."
                ),
            },
            "worker_profile": {
                "type": "string",
                "description": (
                    "Optional Hermes profile name to execute this child under. A profile "
                    "route takes precedence over target_model/target_provider/tier."
                ),
            },
            "tier": {
                "type": "string",
                "enum": ["normal", "fast", "ultrafast"],
                "description": "Optional service tier.",
            },
        }

    def description(self, config: Mapping[str, Any]) -> str:
        return (
            "Multi-model routing enabled: each subagent task may optionally include "
            "'target_model', 'target_provider', 'worker_profile', or 'tier' to override "
            "the default delegation routing. A 'worker_profile' takes precedence over "
            "the other routing overrides."
        )

    def route_task(self, task: Mapping[str, Any], config: Mapping[str, Any]) -> dict[str, Any]:
        """Route an individual subagent task based on config defaults + task overrides."""
        # A profile route owns the whole child route; core ignores the other route keys
        # when ``profile`` is set, so return it alone rather than sending misleading extras.
        if task.get("worker_profile"):
            return {"profile": str(task["worker_profile"]).strip()}

        route = {k: v for k, v in config.items() if k != "service_tier"}

        model_overridden = bool(task.get("target_model"))
        provider_overridden = bool(task.get("target_provider"))
        if model_overridden:
            route["model"] = str(task["target_model"]).strip()
        if provider_overridden:
            route["provider"] = str(task["target_provider"]).strip()
        if task.get("tier"):
            route["service_tier"] = str(task["tier"]).strip()

        if model_overridden or provider_overridden:
            route["label"] = f"{route.get('provider') or 'inherit'}:{route.get('model') or 'inherit'}"

        # Sanitize to valid ROUTE_KEYS recognized by core
        return {k: v for k, v in route.items() if k in ROUTE_KEYS}


def register(ctx) -> None:
    ctx.register_delegation_provider(MultiModelDelegationProvider())
