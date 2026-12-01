# Architecture (as built)
Workflow graph (agents/impl.py `build_specs`):
validate_evidence → {satellite, uav_vision} → survivor → geo → risk → {route, resources} → report.
`damage` depends on uav_vision + satellite. An agent whose dependency is not `ok` is skipped (never guessed).
Rules enforced in code: tool allow-list per agent, timeout + bounded retry, idempotency key per evidence fingerprint,
no agent writes arbitrary state (orchestrator persists results), numbers come only from deterministic modules,
all outputs carry `human_approval_required=true`.
Persistence swap-in point: `state.Store`.
