Task: Make a meal destination lead to one successful purchase at the unchanged food-stall service radius.

Scope:
- In scope: actual legal cardinal meal service destinations and continued buy_meal progress when generic waypoint arrival fires outside32px service range; focused real-class controls.
- Out of scope: general AI self-defense, global waypoint/transaction radii, scoring/prices/timers, LLM work, shared navigation changes and replay expectation editing.

Files you MAY edit:
- ai/behaviors/hunger.py; new tests/test_wk154_meal_arrival.py; own06 log and evidence/wk154_ai/meal_service_contract/**.

Files you MUST NOT edit:
- Other production/tests/tools/assets/config, other logs/PM hub, immutable evidence and expected WK67. Any necessary Hero consumer edit requires a minimal05 handoff first.

Acceptance:
- Reproduce actual diagonal FoodStand destination45.255px from center versus unchanged32px purchase boundary; no radius inflation or global best_adjacent change.
- Handle generic <=48px waypoint-arrival dispatch without dropping/reissuing a meal task before service range. Preserve unrelated task arrival and existing hunger live-combat protection.
- Real Hero/FoodStand/BasicAI/navigation controls show legal progress and exactly-once purchase/gold/benefit/event; blocked/no-space retries bounded in simulation time, stand removal/replacement safe, no forced teleport or fixture-specific exception.
- Preserve old-source failure and current pass, source identities and durable command exits. Freeze after focused plus relevant existing hunger/task/W1/W2 regressions; keep old replay pin until separately reviewed canonical validation.

Commands (from repo root, PowerShell):
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick # Final integrated run serialized by PM
.\.venv\Scripts\python.exe tools/validate_assets.py --report # Only if assets/manifests change

Report back with:
- Files touched
- Commands run + exit codes
- Agent log path + wk154_clipping/r22_meal_service_contract entry written
- Focused failed-before/passed-after evidence, exact frozen identities and follow-ups/risks

Local Codex fallback; no SDK receipt applies. No broad runtime/GPU/provider call or child agent without coordination.
