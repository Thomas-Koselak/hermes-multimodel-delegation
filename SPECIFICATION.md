# Multi-Model Delegation Plugin for Hermes Agent
**Proposal and Implementation Specification**  
**Author:** Thomas Koselak, Fort St John, BC, Canada

## Overview
Hermes Agent natively supports delegating tasks to subagents via the `delegate_task` tool. Currently, the default backend (`plugins/delegation/default`) statically routes all child subagents to whatever is configured in `delegation.model` and `delegation.provider` (or falls back to the parent session's model).

When running heterogeneous agent swarms (e.g., deep technical web extraction vs. fast JSON aggregation vs. code execution), users need the flexibility to route individual tasks within a single `delegate_task` call to different providers, models, or profiles.

Hermes provides an extensible abstract base class in `agent/delegation_provider.py` (`DelegationProvider`), allowing custom delegation backends to:
1. Define custom per-task parameters (`task_parameters`) exposed directly to the model in the `delegate_task` tool schema.
2. Route each task individually (`route_task`) to any provider, model, profile, or endpoint.

---

## Architecture Design

### 1. Tool Schema Extension via `task_parameters(config)`
Hermes core reserves certain parameters (`RESERVED_TASK_PARAMETERS`):
`goal`, `context`, `index`, `output_schema`, `images`, `group`, `role`, `toolsets`, `acp_command`, `acp_args`, `provider`, `model`, `base_url`, `api_key`, `api_mode`.

To remain 100% compliant and avoid clashing with reserved words, our custom backend defines clean routing parameters:
- `target_model` (string, optional): Model identifier (e.g. `grok-4.6`, `upstage/solar-mini-4-5:free`, `gemini-2.5-flash`).
- `target_provider` (string, optional): Provider identifier (e.g. `xai-oauth`, `nous`, `gemini`, `openai-codex`).
- `worker_profile` (string, optional): Target Hermes profile name.
- `tier` (string, optional, enum `["normal", "fast", "ultrafast"]`): Service tier.

### 2. Task Routing via `route_task(task, config)`
When a task is processed, `route_task` merges the base configuration with the per-task specifications:
```python
def route_task(self, task: Mapping[str, Any], config: Mapping[str, Any]) -> dict[str, Any]:
    route = dict(config)
    
    # Allow per-task model and provider overrides
    if task.get("target_model"):
        route["model"] = task["target_model"]
    if task.get("target_provider"):
        route["provider"] = task["target_provider"]
    if task.get("worker_profile"):
        route["profile"] = task["worker_profile"]
    if task.get("tier"):
        route["service_tier"] = task["tier"]
        
    return route
```

### 3. Benefits
1. **Zero Breaking Changes:** Inherits from `DelegationProvider`, fully compatible with upstream Hermes architecture.
2. **Heterogeneous Swarms:** One call to `delegate_task` can fan out:
   - Task 1: `grok-4.6` on `xai-oauth` for real-time web research
   - Task 2: `upstage/solar-mini-4-5:free` on `nous` for free-tier JSON shaping
   - Task 3: `gemini-2.5-pro` on `gemini` for complex multimodal reasoning
3. **Budget Optimization:** Users can deliberately direct high-token mechanical tasks to free/unmetered models while keeping difficult analytical tasks on flagship models.

---

## File Structure of the Plugin
`C:/Users/Admin/Documents/Hermes-Work-Setup/multimodel-delegation-plugin/`
- `plugin.yaml`: Plugin manifest registering backend name `multimodel`.
- `__init__.py`: Plugin entrypoint registering `MultiModelDelegationProvider`.
- `README.md`: User documentation and configuration guide.
