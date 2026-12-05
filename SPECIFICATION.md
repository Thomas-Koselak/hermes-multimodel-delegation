# Multi-Model Delegation Plugin for Hermes Agent
**Proposal and Implementation Specification**  
**Author:** Thomas Koselak, Fort St John, BC, Canada
**Version:** 1.0.1

## Overview

Hermes Agent natively supports delegating tasks to subagents via the
`delegate_task` tool. The default backend (`plugins/delegation/default`)
statically routes all child subagents to `delegation.model` and
`delegation.provider`, or falls back to the parent session's model.

When running heterogeneous agent swarms (deep technical web extraction vs. fast
JSON aggregation vs. code execution), users need to route individual tasks
within a single `delegate_task` call to different providers, models, or
profiles. `multimodel-delegation` provides that routing without modifying
Hermes core.

## Security requirements

The backend must never let the model invent a route:

1. **Profiles are allowlisted.** `worker_profile` is a free string only in
   config; the model-facing schema is an `enum` of
   `delegation.backends.multimodel.profiles`. If that list is empty, the
   parameter is omitted entirely.
2. **Providers and models are allowlisted.** `target_provider` and
   `target_model` are enum-constrained to `providers` and `models` under
   `delegation.backends.multimodel`. Empty lists omit the parameter. Runtime
   checks raise `DelegationRouteError` for values outside the list, covering a
   stale session schema or a direct call.
3. **Provider overrides do not inherit credentials.** When `target_provider`
   is set, `base_url`, `api_key`, and `api_mode` from the `delegation` block are
   removed from the route. The selected provider resolves its own endpoint and
   credentials.
4. **Unknown route keys are dropped.** The final route is filtered to
   `ROUTE_KEYS` recognized by Hermes core.

## Architecture

### Schema extension via `task_parameters(config)`

The backend adds only the parameters the user has enabled:

```python
def task_parameters(self, config):
    settings = self.settings(config)
    profiles = _allowed(settings, "profiles")
    providers = _allowed(settings, "providers")
    models = _allowed(settings, "models")
    parameters = {}
    if models:
        parameters["target_model"] = {"type": "string", "enum": models, ...}
    if providers:
        parameters["target_provider"] = {"type": "string", "enum": providers, ...}
    if profiles:
        parameters["worker_profile"] = {"type": "string", "enum": profiles, ...}
    parameters["tier"] = {"type": "string", "enum": ["fast", "normal", "ultrafast"]}
    return parameters
```

If no allowlists are configured, the schema contains only `tier`.

### Task routing via `route_task(task, config)`

```python
def route_task(self, task, config):
    profile = str(task.get("worker_profile") or "").strip()
    if profile:
        if profile not in _allowed(settings, "profiles"):
            raise DelegationRouteError(...)
        return {"profile": profile}

    route = dict(config)
    model = str(task.get("target_model") or "").strip()
    if model:
        if model not in _allowed(settings, "models"):
            raise DelegationRouteError(...)
        route["model"] = model
    provider = str(task.get("target_provider") or "").strip()
    if provider:
        if provider not in _allowed(settings, "providers"):
            raise DelegationRouteError(...)
        route["provider"] = provider
        route.pop("base_url", None)
        route.pop("api_key", None)
        route.pop("api_mode", None)
    if task.get("tier"):
        route["service_tier"] = task["tier"]
    return {key: value for key, value in route.items() if key in ROUTE_KEYS}
```

A profile route returns only `{"profile": name}` because core ignores the other
route keys when a profile is set.

## Benefits

1. **No core changes:** implements the public `DelegationProvider` interface.
2. **Heterogeneous swarms:** one call can fan out to different models,
   providers, and profiles.
3. **Budget control:** only allowlisted models and providers can be selected,
   so the model cannot bill an arbitrary provider.
4. **Failure is explicit:** an unlisted target raises `DelegationRouteError`
   instead of silently falling back to a different route.

## File structure

- `plugin.yaml` — manifest registering the `multimodel` backend.
- `__init__.py` — provider implementation and allowlist validation.
- `README.md` — user documentation and configuration examples.
- `tests/test_multimodel.py` — unit tests for schema, routing, allowlists, and
  credential isolation.
