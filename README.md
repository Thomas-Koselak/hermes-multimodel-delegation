# Multi-Model Delegation Plugin for Hermes Agent

**Author:** Thomas Koselak, Fort St John, BC, Canada  
**License:** MIT  
**Version:** 1.0.1

A pluggable delegation backend for [Hermes Agent](https://github.com/NousResearch/hermes-agent) that unlocks **heterogeneous multi-agent execution**.

## Why?

By default, Hermes Agent routes all child subagents dispatched via `delegate_task` to the same statically configured model (`delegation.model`).

When running complex multi-stage tasks or high-throughput queues, you often need different agents to specialize:

- **Scraper / Researcher Subagent:** runs on high-throughput, web-optimized models.
- **Data Extractor / JSON Shaper Subagent:** runs on fast, free models.
- **Deep Reasoning / Architecture Subagent:** runs on flagship models.

With `multimodel-delegation`, every subagent in a single batch can be explicitly routed to its own model, provider, or profile.

## Security model

Routing is **opt-in and allowlisted**. The backend reads its settings from
`delegation.backends.multimodel`:

```yaml
delegation:
  backend: multimodel
  backends:
    multimodel:
      profiles: [researcher, coding]          # optional
      providers: [nous, xai-oauth]            # optional
      models: [grok-4.6, upstage/solar-mini-4-5:free]  # optional
```

- If `profiles` is empty or absent, `worker_profile` is **not added to the
  `delegate_task` schema at all**.
- If `providers` is empty or absent, `target_provider` is not added.
- If `models` is empty or absent, `target_model` is not added.
- `tier` is always available (`normal`, `fast`, `ultrafast`).

The model can only pick values from the lists you configure. It never sees raw
provider credentials or endpoint fields.

### Profile routes are powerful

A listed profile lets this profile's subagents use that profile's **credentials,
credential pool, `SOUL.md`, skills, and terminal policy**. Only list profiles
whose keys and terminal access you are happy for this agent to use.

### Provider overrides do not inherit endpoint credentials

When `target_provider` is set, the route uses that provider's own endpoint and
credentials. The backend deliberately drops the inherited `base_url`, `api_key`,
and `api_mode` from the `delegation` block.

## Installation

From GitHub (works before the catalog entry is merged):

```bash
hermes plugins install Thomas-Koselak/hermes-multimodel-delegation
hermes plugins enable multimodel-delegation
hermes config set delegation.backend multimodel
```

After the catalog entry is merged:

```bash
hermes plugins install multimodel-delegation
hermes plugins enable multimodel-delegation
hermes config set delegation.backend multimodel
```

The provider name is `multimodel` (the value for `delegation.backend`); the
plugin/directory name is `multimodel-delegation`.

> The `delegate_task` tool schema is built when a session starts. Open a new
> session after changing the backend or its allowlists, otherwise the current
> session keeps the old schema. Use `/delegation multimodel --now` to rebuild
> the current session's tools where that command is available.

## Configuration examples

### Route to a different provider and model

```yaml
delegation:
  backend: multimodel
  backends:
    multimodel:
      providers: [nous, xai-oauth]
      models: [grok-4.6, upstage/solar-mini-4-5:free]
```

```json
{
  "tasks": [
    {
      "goal": "Deep web search for high-pressure valves",
      "target_provider": "xai-oauth",
      "target_model": "grok-4.6"
    },
    {
      "goal": "Reformat raw text into clean CSV tables",
      "target_provider": "nous",
      "target_model": "upstage/solar-mini-4-5:free"
    }
  ]
}
```

### Route to another Hermes profile

```yaml
delegation:
  backend: multimodel
  backends:
    multimodel:
      profiles: [researcher, coding]
```

```json
{
  "tasks": [
    {
      "goal": "Audit the latest dependency changes",
      "worker_profile": "coding"
    }
  ]
}
```

A `worker_profile` route takes precedence over `target_model`,
`target_provider`, and `tier`.

## How routing resolves

1. `worker_profile`, when present, must be allowlisted and owns the entire child
   route.
2. Otherwise the configured `delegation` route is copied.
3. `target_model` and `target_provider` must each be allowlisted and replace the
   matching route fields.
4. A provider override removes `base_url`, `api_key`, and `api_mode` from the
   inherited route.
5. `tier` becomes `service_tier`.
6. Unknown route fields are dropped before the route reaches Hermes core.

## Upstream compatibility

This plugin adheres to the official `DelegationProvider` interface defined in
`agent/delegation_provider.py` and requires zero modifications to Hermes core.
