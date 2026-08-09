# QA Test Plan (Prototype)

## Goals
- Prevent **crashes**, softlocks, and obvious economy/combat regressions.
- Make bugs **reproducible** (seeded, scripted where possible).
- Keep checks **cheap** to run locally before changes merge.

## Test Layers
- **Automated smoke (headless)**: `tools/qa_smoke.py` (wraps `tools/observe_sync.py`)
- **Manual smoke (interactive)**: short in-game checklist
- **Regression scenarios**: targeted “known fragile” behaviors that frequently break

## High-Risk Areas (focus)
- **Combat targeting**: retarget-on-hit, lair interactions, multi-attacker accounting
- **Economy**: taxes, hero shopping loops, potion research, building costs/prereqs
- **AI + LLM**: cooldown gating, decision application, graceful fallback when provider fails
- **Construction / peasants**: new building build/repair priorities (esp. castle repair)
- **Performance**: entity count scaling, pathfinding spikes

## Automated Smoke (recommended)
Run:
- `python tools/qa_smoke.py --quick`

What it covers (via `observe_sync`):
- Headless boot and N-second sim tick
- Basic AI loop + movement updates
- Combat system execution
- Peasant construction/repair exercise
- Optional mock-LLM decision path
- **QA assertions** (nonzero exit on failure):
  - At least one bounty exists (in bounty-enabled profiles)
  - At least one bounty responder appears after warmup
  - If/when `hero.intent` is implemented, it must become non-empty after warmup
- **wk12 Chronos**: `--speed-multiplier` headless runs at 0.1x, 0.25x, 0.5x, 1.0x (sim-time equivalent); occupancy assertions when Building has `occupants`/`get_occupant_count()` or Inn `heroes_resting`
- **wk13 Living Interiors**: `interior_view` scenario — MicroViewManager `enter_interior()`/`exit_interior()` no-crash in headless; building-destroyed path (`exit_interior(reason="destroyed")`); occupancy assertions still run
- **wk14 Persona and Presence**: `quest_panel` scenario — MicroViewManager `enter_quest()`/`exit_quest()` no-crash in headless; `conversation` scenario — mock provider `request_conversation`/`get_conversation_response` cycle no-crash (with `--llm`)

## Manual Smoke (5–10 minutes)
Run one of:
- `python main.py --provider mock`
- `python main.py --no-llm`

Checklist:
- **Boot**: game starts without exceptions, no frozen black screen.
- **Input**:
  - Build selection hotkeys (at least `1`, `2`) highlight/enter placement mode.
  - Cancel selection and pause works (`Esc`).
  - Debug panel toggle works (`F1`).
- **Core loop**:
  - Place a building and verify it starts unconstructed (low HP) and peasants respond.
  - Hire a hero and verify they roam/engage enemies.
  - Place a bounty and verify at least one hero responds over time.
- **UI sanity**: HUD renders, no massive text overlap, no rapid spam messages.

## Regression Scenarios (add as we find bugs)
Keep a short list of “always re-check” items here. Suggested starters:
- **Peasants prioritize castle repair over construction** after castle takes damage.
- **Goblin retarget-on-hit** works (attacker shifts off a building when a hero hits it).
- **No duplicate hero names** in a single run (or if duplicates exist, confirm it’s harmless).
- **Bounty responders update**: after placing a bounty, responders count should go from 0 to >0 within ~30s in typical conditions.
- **Hero intent display** (when implemented): selected hero shows a non-empty “Current intent” and updates as behavior changes.

## Reporting
Use `BUG_REPORT_TEMPLATE.md` for consistent, actionable bug reports.

## WK148 Ranger Rest Stability / WK149 Monster Damage

- Ranger lifecycle regression: `tests/test_wk148_ranger_rest_monster_damage.py` keeps a wounded ranger inside a permanently chipped but safe Rangers Guild through healing, then requires exactly one enter and one exit event. The pre-WK148 `is_damaged` AI ejection fails this test on its first resting update.
- Temporal observer: run `python tools/observe_sync.py --seconds 8 --seed 3 --scenario ranger_guild_rest_stability --no-enemies --qa --log-every 120 --trace-out docs/screenshots/wk148_ranger_rest_stability/ranger_rest_trace_seed3_after_fix.json`. Repeat with seeds 1 and 7. Each seed must report one entry, one exit, positive healing, zero rapid-oscillation events, and zero teleport violations.
- Hostile damage matrix: the focused test enumerates all ten canonical enemy archetypes at Easy, Normal, and Hard difficulty, preserves each pre-WK148 -> WK148 -> WK149 value, exercises the real attack-delivery boundary, and pins deterministic 7/5 total rounding exactly once after difficulty and additive modifiers. It explicitly rejects applying 7/5 to the already-scaled WK148 value (the unintended 1.68x stack).
- Modifier ordering: Easy Goblin effective hits 12 and 16 must deliver 17 and 22 after elite/frenzy/aura composition, including live `do_attack` delivery from both the self-modified elite and aura ally.
- Ashwing exception path: `tests/test_wk143_dragon_fire_telegraph.py` requires the fire-breath payload's scaled 34 damage at the boss ability resolution boundary, plus defense-derived hero HP loss.
- Friendly scope guard: base hero, Guard, and both Guardhouse arrows must remain 10, 8, and 12 damage respectively.

## WK150 Unit/Building Clipping Evidence Audit

- Focused contract suite: `python -m pytest tests/test_wk150_clipping_audit.py -q` validates the dedicated tools-only fixture and capture metadata without launching the 20-minute Ursina evidence run.
- Fixture registry: exactly 60 active non-lair/non-POI buildings from `BUILDING_DEFS` -- 20 houses, 10 farms, 10 food stands, and one of each other active type including Herald's Post. Every footprint must be finalized, in bounds, non-overlapping, and separated by at least one empty tile.
- Hero cohorts: exactly six warriors, rangers, rogues, wizards, and clerics. Initial spawn tiles must be distinct and outside every building footprint; home types and `heroes_hired` counters must match. Final validation deliberately permits later hero convergence while retaining all stable roster/building assertions.
- Runtime/cadence: the locked full run is 24,000 fixed updates at `dt=0.05` (1,200 simulated seconds), captured every 60 updates for 400 shots. Each simulated minute contains all 20 unique camera poses once.
- Capture integrity: every output must retain its indexed tick/ms cadence, SHA-256 match, structured candidate JSON, canonical non-unknown building render mode, and the fixed 1536x864 resolution. The synthetic regression exercises finalization at all 400 outputs without performing framebuffer capture.
- Evidence run remains manual and separate from the automated gate: `python tools/capture_clipping_audit.py --full --overwrite`. Do not run it until the 20-image proof/contact sheet has passed visual inspection.
