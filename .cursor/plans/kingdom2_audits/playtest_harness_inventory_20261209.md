# Headless Playtest Harness Inventory — 2026-12-09 (Kingdom II campaign scout)

Read-only inventory for the wk164 Playtest Lab. Implementation spec: `.cursor/plans/wk164_playtest_lab_handoff.md` (recipes embedded there). Key durable facts:

## Canonical headless loop
- `GameEngine(headless=True)` (`game/engine.py:72-99`; null UI stubs `:265-294`; `setup_initial_state` `:297`); optional denser start `playtest_start=True` / `KINGDOM_PLAYTEST_START=1` → `game/sim/playtest_quick_start.py:17`.
- Test/soak loop: call `engine.update(1.0/SIM_TICK_HZ)` directly (SIM_TICK_HZ=60, `config.py:167`): 60 ticks = 1 sim-second; bypasses speed multiplier + 20 Hz accumulator; event bus flushes inside each update (headless flush at `engine.py:848-856`). Production loop (`lifecycle.py:122-246`) drains fixed 50 ms steps, max 4/frame; FAST=1.0 multiplier scales accumulated time — behaviorally identical per sim-second headless.
- Env BEFORE config import: `SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`, `DETERMINISTIC_SIM=1`, `SIM_SEED=<seed>`.

## Pitfalls (confirmed, each silently invalidates a soak)
1. `SimEngine.__init__` re-seeds from `config.SIM_SEED` (`sim_engine.py:109`) — in-process set_sim_seed pre-construction is discarded; matrices are subprocess-only (pattern: `tools/wk137_balance_probe.py:266-312`).
2. In-process back-to-back engine runs diverge after ~2–4 sim-min (module singletons: navigation `_pathfinding_budget`, path caches; `_reset_global_sim_state` does not reset them — `sim_engine.py:230-315`). One session per subprocess.
3. `DETERMINISTIC_SIM` governs RNG/order only (clock always monotonic); also gates `_AI_RNG` reseed; must be in env before config import (`config.py:166`).
4. LLM timing is wall-clock (worker thread, `ai/llm_brain.py:50-66`) — judged sessions use `BasicAI(llm_brain=None)` (deterministic fallback pipeline). Mock content deterministic, arrival timing not. Env guarantee: `LLM_PROVIDER=mock` + strip `*_API_KEY`; unknown providers fall back loudly to mock (`llm_brain.py:94-105`).
5. WK127 lesson: sanitized harnesses masked idle bugs twice — judged sessions keep spawner+lairs+gold ON, ≥35 sim-min, per-minute per-hero movement.
6. Heroes don't exist by default; spawn via guild `try_hire_hero` or direct Hero with `home_building` = a guild, never the castle (crash precedent `test_wk126_quest_soak.py:155-161`).
7. Death counting is event-based (`hero_died`) — dead heroes culled from `engine.heroes` after 30 sim-s (`sim_engine.py:80,1499-1507`).
8. `build_snapshot` mutates bounty UI metrics (`sim_engine.py:1154-1162`) — sample at coarse cadence; call `bounty_system.update_ui_metrics(...)` per minute for responder causality (observe_sync precedent `:799-803`).
9. Current WK67 golden digest: `41502108308bff1fb5b32c16738f9e6e8b688f9c6e31cb503502718d87374907` (seed 3, 300 ticks; `tests/test_wk67_ai_boundary.py:181-282`); anti-rebaseline guard also in `test_wk126_quest_soak.py:770`. WK65 pin: 600-tick dict incl. `{skeleton_archer:1}` post-W0 lair dormancy.
10. `events.py:121-125` swallows subscriber exceptions — a buggy tap yields a silently empty timeline; test the tap.

## Command surface (scripted sovereign)
`actions.try_hire_hero(engine)` (guild can_hire + $100, `actions.py:131`); building via soak pattern (direct Building + mark constructed) or `place_building` with a selected-building shim; `bounty_system.place_bounty(x,y,reward,type)` + `economy.add_bounty` debit (tiers 25/60/150); `sim.create_quest(giver_id, type∈{raid_lair,slay_enemy_type,find_poi,explore_far}, target, reward∈{60,140,280}, count)` (needs constructed herald_post giver; escrow via fund_quest); `sim.create_quest_chain(giver_id, chain∈{relic_of_the_old_shrine,blackbanners_toll,ashwings_hoard})`; `timebase.set_time_multiplier`; `engine.paused`; `game/console.py:process_command` (`/gold`, `/reveal`, …). Decrees: not implemented (WK151 = plan only; W7 ships Call to Arms).

## Observability
- Events: subscribe `engine.event_bus.subscribe("*", cb)`; full catalog mapped (combat: hero_attack/ranged_projectile/enemy_killed/enemy_died/hero_died/enemy_attack_landed/hero_attack_lair/lair_cleared/castle_destroyed; economy: building_placed/destroyed, bounty_placed/claimed, hero_hired; progression: hero_level_up, hero_heal, hero_entered/exited_building (live refs — copy scalars!); quests: quest_offered/started/declined/completed/failed + 6 chain lifecycle events + boss_encounter_* + elite_spawned; waves: wave_incoming (deadline_ms sim-time)/wave_cleared; narrative: hud_message).
- State: `engine.get_game_state()` (heavy, live refs); `engine.build_snapshot()` → frozen RenderSnapshot DTOs; direct per-hero reads (state/intent/last_decision/gold/level/hp) are the soak standard; `economy.transaction_log` (typed ledger; tax deposits NOT in it — derive residual faucet from Δgold).
- Existing rigs: observe_sync (entity-level, qa_smoke profiles, `--trace-out`), mythos_fps_soak (GPU perf standard, NOT headless), motion-quality suite (W3 A/B apparatus; reuse its authoritative-GLOBALS list `tools/motion_quality_state.py:31-51` for pre-flight sanity), wk123_scenario helpers, screenshot_scenarios prologues, clipping_audit_scenario.
- behavior_delta_probe (roadmap QA#7): does not exist — the Lab's `behavior_delta` block implements it; its economy table = W7 probe; its threat series = W8 curve.

## Judge-metric gaps the Lab fills
Quest funnel states over time; decision cadence incl. affordable-but-unused verbs; faucet/sink decomposition with tax residual; threat pressure (alive + near-castle counts); productized idle/stall detectors (wk127 thresholds); exploration progress (SEEN/VISIBLE + POI counts); narrative digest from hud_message/boss/wave/death/quest beats.
