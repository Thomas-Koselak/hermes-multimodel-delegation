# Multi-Model Delegation Plugin for Hermes Agent

**Author:** Thomas Koselak, Fort St John, BC, Canada  
**License:** MIT  

A pluggable delegation backend for [Hermes Agent](https://github.com/NousResearch/hermes-agent) that unlocks **heterogeneous multi-agent execution**.

## Why?
By default, Hermes Agent routes all child subagents dispatched via `delegate_task` to the same statically configured model (`delegation.model`).

When running complex multi-stage tasks or high-throughput queues, you often need different agents to specialize:
- **Scraper / Researcher Subagent:** runs on high-throughput, web-optimized models (e.g. `grok-4.6` via `xai-oauth`).
- **Data Extractor / JSON Shaper Subagent:** runs on fast, free models (e.g. `upstage/solar-mini-4-5:free` via `nous`).
- **Deep Reasoning / Architecture Subagent:** runs on flagship models (e.g. `gpt-6-sol-900k` or `gemini-2.5-pro`).

With `multimodel-delegation`, every subagent in a single batch can be explicitly routed to its own model, provider, or profile!

---

## Installation

```bash
# Clone or copy into your Hermes plugins directory:
git clone https://github.com/Thomas-Koselak/hermes-multimodel-delegation "$LOCALAPPDATA/hermes/plugins/multimodel-delegation"

# Enable and set as active backend:
hermes plugins enable multimodel-delegation
hermes config set delegation.backend multimodel
```

The provider name is `multimodel` (the value for `delegation.backend`); the
plugin/directory name is `multimodel-delegation`.

> The `delegate_task` tool schema is built when a session starts. Open a new
> session after switching the backend, otherwise the current session keeps the
> old schema without `target_model` / `target_provider` / `worker_profile` / `tier`.

---

## How It Works in Practice

When `multimodel` is set as the active delegation backend, Hermes Agent injects the following optional parameters into `delegate_task`:
- `target_model`: e.g. `"grok-4.6"`, `"upstage/solar-mini-4-5:free"`, `"gpt-6-sol-900k"`
- `target_provider`: e.g. `"xai-oauth"`, `"nous"`, `"gemini"`, `"openai-codex"`
- `worker_profile`: e.g. `"researcher"`, `"coding"`
- `tier`: `"normal"`, `"fast"`, `"ultrafast"`

### Example Call from Hermes:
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
Both subagents run simultaneously in the background, each powered by the optimal model for its specific job!

---

## Upstream Compatibility
This plugin strictly adheres to the official `DelegationProvider` interface defined in `agent/delegation_provider.py` and requires zero modifications to Hermes core. It can be installed as a local plugin or contributed directly upstream to `NousResearch/hermes-agent`.
