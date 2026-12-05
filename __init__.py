"""Multi-Model Delegation Backend (``delegation.backend: multimodel``).

Author: Thomas Koselak, Fort St John, BC, Canada

Enables heterogeneous subagent swarms: each subagent within a single
``delegate_task`` invocation can specify its own model, provider, profile, or tier.

Routing is allowlisted. The backend reads its allowlists from
``delegation.backends.multimodel`` and only exposes a per-task parameter when its
allowlist is non-empty. See ``README.md`` for the configuration surface.
"""

from __future__ import annotations

import logging
from typing import Any, Mapping

from agent.delegation_provider import (
    DelegationProvider,
    DelegationRouteError,
    ROUTE_KEYS,
)

logger = logging.getLogger(__name__)

SETTINGS_PATH = "delegation.backends.multimodel"
TIERS = frozenset({"normal", "fast", "ultrafast"})
_warned: set[str] = set()


def _warn_once(message: str, *args: Any) -> None:
    text = message % args
    if text not in _warned:
        _warned.add(text)
        logger.warning(text)


def _allowed(settings: Mapping[str, Any], key: str) -> list[str]:
    """Read a non-empty, deduplicated string allowlist from this backend's settings."""
    raw = settings.get(key)
    if raw is None:
        return []
    if not isinstance(raw, list):
        _warn_once("%s.%s must be a list of strings; ignoring it.", SETTINGS_PATH, key)
        return []
    values: list[str] = []
    seen: set[str] = set()
    for index, value in enumerate(raw):
        if not isinstance(value, str) or not value.strip():
            _warn_once(
                "%s.%s[%d] is not a non-empty string; skipped.",
                SETTINGS_PATH,
                key,
                index,
            )
            continue
        value = value.strip()
        if value in seen:
            _warn_once(
                "%s.%s[%d] repeats %r; skipped.",
                SETTINGS_PATH,
                key,
                index,
                value,
            )
            continue
        seen.add(value)
        values.append(value)
    return values


def _refusal(parameter: str, value: str, key: str, allowed: list[str]) -> DelegationRouteError:
    if allowed:
        options = ", ".join(repr(item) for item in allowed)
        return DelegationRouteError(
            f"{parameter} {value!r} is not allowlisted. Use one of: {options}. "
            f"Configure {SETTINGS_PATH}.{key} to change the list."
        )
    return DelegationRouteError(
        f"{parameter} is not available: no values are allowlisted. "
        f"Configure {SETTINGS_PATH}.{key} in config.yaml to enable it."
    )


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
        """Declare only the per-task routing parameters the user has allowlisted."""
        settings = self.settings(config)
        profiles = _allowed(settings, "profiles")
        providers = _allowed(settings, "providers")
        models = _allowed(settings, "models")

        parameters: dict[str, dict[str, Any]] = {}
        if models:
            parameters["target_model"] = {
                "type": "string",
                "enum": models,
                "description": (
                    "Optional model override for this subagent. Must be one of the models "
                    f"allowlisted in {SETTINGS_PATH}.models."
                ),
            }
        if providers:
            parameters["target_provider"] = {
                "type": "string",
                "enum": providers,
                "description": (
                    "Optional provider override for this subagent. Must be one of the providers "
                    f"allowlisted in {SETTINGS_PATH}.providers. The provider's own endpoint and "
                    "credentials are used; the delegation block's base_url/api_key/api_mode are "
                    "not carried over."
                ),
            }
        if profiles:
            parameters["worker_profile"] = {
                "type": "string",
                "enum": profiles,
                "description": (
                    "Optional Hermes profile name to execute this child under. Must be one of the "
                    f"profiles allowlisted in {SETTINGS_PATH}.profiles. A profile route takes "
                    "precedence over target_model/target_provider/tier."
                ),
            }
        parameters["tier"] = {
            "type": "string",
            "enum": sorted(TIERS),
            "description": "Optional service tier.",
        }
        return parameters

    def description(self, config: Mapping[str, Any]) -> str:
        settings = self.settings(config)
        available: list[str] = []
        if _allowed(settings, "models"):
            available.append("'target_model'")
        if _allowed(settings, "providers"):
            available.append("'target_provider'")
        if _allowed(settings, "profiles"):
            available.append("'worker_profile'")
        if not available:
            return (
                "Multi-model routing is enabled, but no per-task model, provider, or profile "
                f"overrides are allowlisted. Configure {SETTINGS_PATH} to expose them. The "
                "'tier' override remains available."
            )
        if len(available) == 1:
            choices = available[0]
        else:
            choices = ", ".join(available[:-1]) + f", or {available[-1]}"
        return (
            f"Multi-model routing enabled: each subagent task may optionally include {choices}, "
            "or 'tier' to override the default delegation routing. Every target must be "
            f"allowlisted in {SETTINGS_PATH}. A 'worker_profile' takes precedence over the "
            "other routing overrides."
        )

    def route_task(self, task: Mapping[str, Any], config: Mapping[str, Any]) -> dict[str, Any]:
        """Route one subagent task after validating every override against its allowlist."""
        settings = self.settings(config)

        # A profile route owns the whole child route; core ignores the other route keys
        # when ``profile`` is set, so return it alone rather than sending misleading extras.
        profile = str(task.get("worker_profile") or "").strip()
        if profile:
            allowed_profiles = _allowed(settings, "profiles")
            if profile not in allowed_profiles:
                raise _refusal("worker_profile", profile, "profiles", allowed_profiles)
            return {"profile": profile}

        route = {key: value for key, value in config.items() if key != "service_tier"}

        model = str(task.get("target_model") or "").strip()
        if model:
            allowed_models = _allowed(settings, "models")
            if model not in allowed_models:
                raise _refusal("target_model", model, "models", allowed_models)
            route["model"] = model

        provider = str(task.get("target_provider") or "").strip()
        if provider:
            allowed_providers = _allowed(settings, "providers")
            if provider not in allowed_providers:
                raise _refusal("target_provider", provider, "providers", allowed_providers)
            route["provider"] = provider
            # An explicit provider override must resolve that provider's own endpoint and
            # credentials. Never inherit the delegation block's direct endpoint or key.
            route.pop("base_url", None)
            route.pop("api_key", None)
            route.pop("api_mode", None)

        tier = str(task.get("tier") or "").strip()
        if tier:
            if tier not in TIERS:
                raise DelegationRouteError(
                    f"tier {tier!r} is not valid. Use one of: "
                    + ", ".join(sorted(TIERS))
                    + "."
                )
            route["service_tier"] = tier

        if model or provider:
            route["label"] = f"{route.get('provider') or 'inherit'}:{route.get('model') or 'inherit'}"

        # Sanitize to valid ROUTE_KEYS recognized by core.
        return {key: value for key, value in route.items() if key in ROUTE_KEYS}


def register(ctx) -> None:
    ctx.register_delegation_provider(MultiModelDelegationProvider())
