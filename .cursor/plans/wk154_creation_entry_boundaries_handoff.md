Task: Prevent automatic buildings from trapping existing units and prevent remaining enemy birth paths from creating units on blocked terrain or footprints.

Scope:
- In scope: exact creation seams in evidence/wk154_engine/final_r22_physical_review/owner05_entry_boundary_ticket.md: House/FoodStand/Farm plot publication, normal EnemySpawner births and WaveEvent planned/queued births; minimal03 live-roster/context integration.
- Out of scope: movement/recovery policy changes, shortening grace periods, idle eviction, W3 path smoothing, W8 wave/pacing retunes, AI reflex (06 owns separate r26), assets/rendering, workload/assertion/replay baseline changes.

Files you MAY edit:
- game/systems/neutral_buildings.py, game/systems/spawner.py, game/systems/wave_events.py; narrowly scoped tests; own05 log and evidence/wk154_gameplay/creation_entry_boundaries/**.

Files you MUST NOT edit:
- Engine/relocation/protocol sources without03 coordination, other entities/systems/AI/graphics/UI/assets/tools/config, other logs/PM hub, old results or replay expectation.

Acceptance:
- Actual neutral tick publishes HP1 unconstructed plots with final blocking footprint. There is no separate construction activation fix. Use existing plan_placement_relocations semantics before publication with all live exposed surface actors, reserved legal destinations, intentional interior/capture/layer exclusions and all-or-nothing no-space behavior. Preserve legal plot preference/caps/pacing and existing builder spawn preflight; do not move an actor before the plot transaction can commit.
- Coordinate the smallest optional full-roster/context hook with03 before editing the neutral tick signature. Current call includes only buildings/heroes/peasants; do not silently protect a partial roster. Actual engine call/protocol belongs to03.
- Normal EnemySpawner and WaveEvent constructor/drain paths validate actual pending terrain/current-footprint birth positions, including queued plans invalidated by later geometry. Preserve already-legal positions exactly and use existing bounded deterministic legal placement for invalid ones.
- True no-space defers without losing or duplicating pending actors, constructor/ID/RNG/count/queue/order state or claiming a completed wave. Do not reroll repeatedly, change timers/stats/composition/stagger, trim bosses or bypass live geometry. Keep r21 first-archer protection intact.
- Real-class before/after controls exercise all3neutral types, stationary fighting actor/two occupants, no-space→release exactly once and intended exclusions; normal trickle and initial/table/queued wave births on water/tree/buildings, true no-space, changed geometry and exact legal baseline order/RNG/timing.
- Preserve the newly validated WK67 expected hash41502108308bff1fb5b32c16738f9e6e8b688f9c6e31cb503502718d87374907. Report any effect; no unrelated rebaseline or seed/ID exception. Leave intentional Builder RETURN_TO_CASTLE despawn unchanged.
- The11neutral-footprint and39natural-terrain episodes are measured; exact historical birth stacks are not. Do not claim your focused repro proves every archived constructor call.
- Freeze after focused and relevant existing owner regressions. Coordinate06 r26 disjoint AI changes for final integration; no broad balance/soak/GPU runs while sources move. All earlier failures retained.

Commands (from repo root, PowerShell; final integration serialized byPM):
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
.\.venv\Scripts\python.exe -m pytest tests/test_wk67_ai_boundary.py -q
.\.venv\Scripts\python.exe tools/validate_assets.py --report # assets/manifests only

Report back with:
- Files touched and agreed03 context seam
- Commands run + durable exit codes
- Own log wk154_clipping/r25_creation_entry_boundaries entry
- Failed-before/passed-after real-caller evidence, final source hashes and follow-ups/risks

Local Codex fallback; no SDK receipt. No child without slot coordination.
