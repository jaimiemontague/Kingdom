# wk170 — Feel-Pass Response Wave (2026-12-10)

Jaimie played the first live session after the Kingdom II campaign close and reported. This wave answers that report. Orchestrator: main Claude session (gates/commits). Implementers: parallel subagents (Opus 5.5, xhigh), DO NOT COMMIT.

## Jaimie's report (condensed, his words where possible)

1. **Big picture**: "A lot of the basic gameplay components are either now missing or have reverted over the course of time… not exactly my vision at the moment."
2. **Lairs must pump out monsters** (flagship): "the goblin lairs are supposed to kind of stream out monsters… randomly spawning monsters on a sort of regular basis… those monsters aren't coming to my base, which they should be. That used to be a pretty good working feature… constant stream of monsters coming in. It's even better if it's wave-like."
3. **Heroes should hunt lairs naturally**: "heroes should probably go towards the lairs eventually. Especially certain hero classes, like rangers and warriors… Depending on the difficulty and their level, they may have to band up with other heroes to go fight them… quests drive that, but there should be some of that behavior naturally" — with default AI, no LLM.
4. **Idle/patrol bugs**: ranger "tweaking back and forth" right on an abandoned-camp POI; villager "randomly walking in place for a while" then back to castle; tax collector similar; "Guards are just standing around, not patrolling."
5. **Visuals**: water "way better but… the coastline of the water is really rough"; Warriors Guild roof/wall junction has geometry "sticking out on both sides… at the halfway point in the middle of the building"; "fire animations could use a little bit of an overhaul"; units taking damage/dying get "this full black background square behind them" (dictated as "bulls" — no such entity in the bestiary; treat as unit damage/death VFX alpha bug, identify exact victim during repro).
6. **Praise**: map zoom "so much easier to control, so much more intuitive"; water improved overall.
7. Message cut off at "I don't know if the music is supposed to be" — music item pending Jaimie finishing the thought.

## Orienting facts (pre-launch scan)

- `game/systems/lairs.py` `LairSystem` already has `spawn_enemies`, `_opening_rate`, `_opening_cap`, `_maybe_regrow_lair`; `game/systems/spawner.py:91` comment says "Lair trickle is intentionally NOT ramped: ambient". So a lair trickle EXISTS — the suspected gap is raid intent (monsters not heading to the base) and stream/wave feel, not a missing spawn mechanism. Lane a must diagnose before redesigning.
- "patrol" already appears in ai/task_router.py, ai/basic_ai.py, ai/behaviors/daily_life.py, ai/behaviors/exploration.py, game/systems/wave_events.py, game/sim_engine.py — guards standing around may be a regression or an unwired path, not a missing concept.

## Lanes

| Lane | Scope | Owner files | Status |
|---|---|---|---|
| wk170a | Lair monster streaming → raid the base, wave-like pulses | game/systems/lairs.py, game/entities/lair.py, config.py (LAIR_RAID_*), 2 new test files (spawner.py/wave_events.py untouched) | CODE COMPLETE (interim-final; agent may have a stray soak child). KEY DIAGNOSIS: lair monsters NEVER had base-attack intent (chase-nearest-unit only); what Jaimie remembers = pre-wk152 full-rate lair volume spilling into town; wk152/wk167 opening throttles turned that into field skirmishes. SHIPPED: typed war parties per lair on cadence from 15:00 (offset lairs, ramp 15:00→19:00, march on nearest player building, fight-back-then-resume, lair death ends stream, siege hold via recent-damage never is_damaged, zero RNG, ambient spawns byte-identical, HUD line + lair_raid_departed event). 93-95% of raiders reach base; EASY 10/10 survive both arms (+3.6 arrivals/min); NORMAL no measurable harm on seeds reaching 15:00 (n=5) after tune-down (80s interval, caps 6/9/14). WK67 digest intact; 142 tests passed. LIMIT: nothing visible before 15:00 — a pre-15:00 stream requires unsealing the protected opening rules = Jaimie's pacing decision (same decision as audit P0 #1). |
| wk170b | Natural hero lair-hunting (rangers/warriors, banding by level/difficulty) | ai/lair_hunting.py (new), 5 scoped task_router edits, 1-line basic_ai edit, playtest script, 26 new tests | CODE COMPLETE. Diagnosis: 3 pre-existing lair paths all dead (journey recalled mid-march, daily-life outscored, ranger roam needs full map reveal). Shipped: 8:00→18:00 desire ramp, class interest (warrior/ranger 1.0, rogue .45, wizard .35), readiness = party HP+potions vs predicted damage (2.0x party / 3.0x solo / 1.4x timeout / 0.75x abort), rally-muster-staging-assault pipeline, hidden-lair tracking, bounty/quest supremacy + defense supremacy + recall-resist alignment, KINGDOM_LAIR_HUNT=0 kill switch. A/B: 10 lairs razed vs 0 control; first hunt median ~10:30; hero deaths and quest outcomes equal. WK67 digest byte-identical. Known cosmetic gap: heroes stand idle-posed while striking the lair structure (animation polish ticket). Commit in convergence battery. |
| wk170c | Idle fixes: ranger POI oscillation, villager/taxman walk-in-place, guard patrols | ai/behaviors/**, entities (guard/peasant/tax_collector/builder_peasant), new tests | CODE COMPLETE, commit held for convergence battery. All 4 bugs repro'd+fixed w/ 35-min A/B telemetry (collector frozen 18→0 min; peasant walk-in-place 1071→88 windows; guard coverage 532→1887 px/min). Guards NEVER patrolled in repo history — first real patrol implemented. WK67 digest byte-identical (orchestrator re-verified, 22 tests green). WK66 fog golden moved (454/13 agent vs 460/37/0 orchestrator-now) — tracks other lanes' in-flight edits, so rebaseline ONCE at convergence (orchestrator-authorized; cause proven = peasant idle fix via one-file revert bisect). |
| wk170d | VFX/water: coastline smoothing, fire overhaul, black-square damage/death alpha bug | game/graphics/** (+10 sprite PNGs, 2 new modules ursina_shoreline/ursina_fire_vfx), new tests | CODE COMPLETE + ORCHESTRATOR VISUAL REVIEW PASSED (black square = full-canvas tint in wolf/peasant hurt/dead placeholder PNGs — "bulls" were the cow-like wolf sprites; coast = smooth shore field + foam/wet-sand, KINGDOM_ENV_SHORELINE=0 reverts; fire = instanced flames/embers/glow, KINGDOM_FIRE_VFX=0 reverts). 992 graphics tests green, digests 13/13, validate_assets 0 errors. Commit held for convergence battery + FPS stress RERUN REQUIRED on idle GPU (both A/B arms ~30 p10 vs historical 43-56 because owner was gaming; features-on vs off within noise: 29.2 vs 30.1). |
| wk170e | Warriors Guild prefab roof artifact + building prefab regression sweep | assets/prefabs/**, validate_assets | SHIPPED 54fd5391 — root cause: battlement.glb imports Z-mirrored vs glTF bounds; 84-prefab sweep: only warrior_guild_v2 changed; validate_assets 0 errors/46 warns (baseline); orchestrator reviewed before/after sheets + in-game capture |
| wk170f | Core-loop regression audit (what else is missing/reverted vs the Majesty vision) | read-only + .cursor/plans/kingdom2_audits/core_loop_audit_20261210.md | launched |

Statuses are updated by the orchestrator as lanes land. Nothing below is claimed done until gate evidence exists.

## Tickets spawned by this wave (wk171 candidates)
- **Pathfinding footprint-aware goal remap** (wk170c handoff, shared root cause): game/sim/pathfinding.py:137-152 remaps unwalkable targets ignoring building footprints, and :258 lets A* end inside footprints — source of both ranger-POI oscillation and builder-tree stalls. Fix with is_legal_tile; touches shared path cache → own digest check. (wk170c shipped behavior-level mitigations; this is the root fix.)
- **POI interaction range vs large footprints** (wk170c handoff, unverified-by-soak): poi_interaction._INTERACTION_RANGE_TILES = 2 measured from POI center → 4x4/5x5 POIs may never trigger from outside their footprint.
- **Food-stand buy_meal door jitter** (pre-existing, equal in both A/B arms, around (127,128)/(131,107)).
- **Builder give-up missing**: unreachable tree/plot → stall windows remain (28 on seed 11 post-fix); naive reachability search violated the WK154 zero-path-plan rule and was reverted.
- **Guard mortality after patrol** (balance consequence to tune): patrolling guards engage more and die more (seed 11: 108→65 guard-minutes alive).
- **HUD labels IDLE peasants "Working"** (game/ui/hud_summaries.py:39-53 treats unknown states as Working) — one-line UI fix.
- **test_ursina_compute_anim_frame_seq_gating_headless is env-sensitive (pre-existing, fails at clean HEAD too)**: under DETERMINISTIC_SIM=1 the anim clock is sim-tick-derived, so the test's perf_counter t0-rewind never elapses. Passes under qa_smoke's env. Make the test pin its own clock mode.
- **wk170b follow-ups**: post-shopping journey sends warriors at lairs with no readiness check (pre-existing, now mostly shadowed by the hunt drive); typed lair_hunt event for game/events.py; hero-panel wiring for describe_hunt(); hunt assault animation polish (heroes stand idle-posed while striking the lair structure).
- **wk170a note for waves owner**: _reserve_wave_spawn_slots silently removes live ordinary enemies on overflow; raid tracking tolerates via 300s bound.
- **Raise-the-ramp design dependency**: lair raids before 15:00 + Normal build-up arc + guard mortality tuning + the 15:00 cap-lift surge are ONE pacing redesign — do them together when Jaimie rules (audit P0 #1 / ledger #7).
- **lair_bandit_camp_v1 relayout** (from wk170e sweep): oversized tent clips the stone wall blocks (frame rises out of wall tops), banner floats, fences a tile inboard — same mirrored-Z authoring trap; no single-transform fix exists, needs relayout. Evidence: docs/screenshots/wk170e_prefabs/zoom_bandit_camp.png.
- **tools/validate_prefab_bounds.py mirrored-axis blind spot** (from wk170e): the validator trusts glTF-reported bounds, but the glTF→Panda import mirrors Z, so the warrior-guild clipping passed with 0 findings. Teach it the imported-space bounds.
- wk170e flagged-not-touched (judgment calls, revisit with Jaimie): rogue/wizard guild props hidden inside walls; windmill-ruin sail hub inside tower; inn_v2 dormer shingle jaggies; marketplace awning overlap; wolf-den/dragon-cave placeholder cliff block; cave/mine entrance slab.
- Core-loop audit register (wk170f): 18 items at .cursor/plans/kingdom2_audits/core_loop_audit_20261210.md — headline P0s: Normal-pacing razes town (Sovereign decision w/ Jaimie), 8 deleted Majesty buildings restorable, underground hero sink, no music system.

## Hard constraints (all lanes)
- Determinism boundary; sacred tuning (0:30 warband, wk137 bands, LAIR_OPENING_*, wk169 difficulty tables); WK67 digest hash 41502108… unchanged (gate new behavior inert in the 300-tick scenario); never gate AI on Building.is_damaged; no paid LLM calls; subagents do not commit; focused tests only (orchestrator runs full gate); multi-seed = subprocess + SIM_SEED.

## Acceptance (orchestrator gate before commit)
- qa_smoke --quick green incl. digest; validate_assets PASS if assets changed.
- Lair stream: soak evidence of per-minute lair-sourced arrivals at base across ≥3 seeds; easy stays survivable vs k2_final_matrix baseline.
- Hero hunting: lairs die to unprompted hero parties in ≥25-min soaks; quests unimpaired.
- Idle: movement telemetry before/after (WK127 standard, enemies+gold present).
- Visuals: before/after native captures reviewed by orchestrator.
- FPS stress guardrail intact (raw p10 ≥ 40) if graphics/spawn-count changes.
