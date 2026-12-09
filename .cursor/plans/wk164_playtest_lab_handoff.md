# WK164 R1 — The Playtest Lab (Agent 12, Tools/DevEx; Agent 11 consult for assertions)

Sprint `wk164_playtest_lab`, round `r1_session_runner_and_report`. Campaign: `.cursor/plans/kingdom2_expansion.plan.md` (P2). This builds the studio's long-horizon autonomous playtest instrument: run a full 35–60 sim-minute scripted-sovereign session headless, capture everything, and compile ONE artifact an AI judge can read to render a fun/coherence verdict with cited timestamps. It is also the substrate for roadmap QA item 7 (behavior_delta_probe), W7's economy probe, and W8's threat curve — one timeline, three lenses. Build it to the WK127 idle-bug standard: realistic world (spawner+lairs+gold ON), ≥35 sim-min, per-minute per-hero movement telemetry.

## Hard constraints

- New files only: `tools/playtest_session.py`, `tools/playtest_report.py`, `tests/test_wk164_playtest_lab.py` (+ optional `tools/playtest_scripts/*.json`). ZERO production-code edits. No new dependencies (stdlib + existing numpy ok).
- Zero sim-behavior influence: read-only taps; never touch wall clock inside the loop; never construct two engines in one process; subscriber callbacks must be bulletproof (the bus swallows subscriber exceptions — a buggy tap yields a silently empty timeline; test this failure mode explicitly, fail-loud per roadmap QA item 4).
- Determinism hygiene (all confirmed in source — follow exactly):
  - Child env BEFORE config import: `SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`, `DETERMINISTIC_SIM=1`, `SIM_SEED=<seed>`; one engine per subprocess, always (module-level nav/path caches make in-process reruns diverge after ~2–4 sim-min).
  - `GameEngine(headless=True)` (optional `--playtest-start` → playtest_quick_start), then `set_sim_seed(seed)` re-pin post-construction (wk127 pattern), `engine.ai_controller = BasicAI(llm_brain=None)` — zero LLM code imported. Belt-and-braces in the parent: `LLM_PROVIDER=mock` + strip all `*_API_KEY` from child env.
  - Tick loop: `engine.update(1.0/SIM_TICK_HZ)` (60 ticks = 1 sim-second); event bus flushes inside each update; scalars-only event copier (some events carry live object refs, e.g. hero_entered_building).
  - Death counting is event-based (`hero_died`) — dead heroes are culled from `engine.heroes` after 30 sim-s.
  - Bounty responders update only via the render path — call `bounty_system.update_ui_metrics(heroes, enemies, buildings)` at minute cadence if you report responder causality (observe_sync precedent).

## Deliverable 1 — tools/playtest_session.py (subprocess child; also importable)

- CLI: `--minutes N (default 35)`, `--out file.jsonl`, `--script scripts/<name>.json`, `--playtest-start`, `--fingerprint` (same-seed repeatability hash reusing the WK67 per-hero tuple idea). Prints a final `PLAYTEST_SUMMARY_JSON={...}` marker line; non-zero exit on ANY exception.
- One JSONL timeline, three record kinds, each stamped sim_ms + tick:
  - `{"kind":"event", ...}` — every bus event via `engine.event_bus.subscribe("*", tap)`, including the hud_message narrative feed.
  - `{"kind":"minute", ...}` — per sim-minute: gold, transaction_log count/delta, total_spent_by_heroes, wave number, enemies_alive (and within-N-tiles-of-castle pressure count), explored SEEN/VISIBLE tile count, POIs discovered, per-lair hp, and per-hero rows {id, x, y, hp, level, gold, state, intent, last_decision.action, displacement-since-last-minute, idle-share-of-minute}.
  - `{"kind":"command", ...}` — each scripted sovereign action at injection time, with result/affordability.
- Sovereign scripts: declarative JSON `[{at_sim_min, verb, args}]` mapping 1:1 onto the real seams: `actions.try_hire_hero(engine)`; direct Building construction via the soak pattern (herald_post etc.); `sim.bounty_system.place_bounty(x,y,reward,type)` + `economy.add_bounty(reward)` debit; `sim.create_quest(giver_id, qtype, target, reward, count)`; `sim.create_quest_chain(giver_id, chain_type)` (W0 auto-pick covers hero_id=None); `/gold`-style injections only via logged `economy` writes. Ship four canned archetypes under `tools/playtest_scripts/`: `passive_baseline.json` (no commands), `defensive.json`, `expedition.json`, `quest_focused.json` (herald post early, one-shot quests + a story chain as soon as a giver exists — pick affordable timings against starting gold + income; verify preconditions in-script and log failures loudly rather than silently skipping).
- Verb preconditions respected (constructed guild with can_hire + gold ≥ 100 for hire; constructed herald_post giver for quests; escrow affordability via economy.fund_quest return).

## Deliverable 2 — tools/playtest_report.py (pure files-in/files-out)

- Input: one or many timeline JSONLs (a seed-matrix directory). Output per seed: `report.json` + `report.md`; plus a matrix roll-up `matrix_report.{json,md}`.
- Aggregations: quest/chain funnel per type (offered→accepted→phase→completed/failed/declined with counts, median time-to-accept/complete, escrow in vs payouts, failure reasons); economy per-minute series with faucet/sink decomposition from transaction_log + claim/kill/quest events, unexplained residual labeled "tax/other"; threat curve (enemies_alive, near-castle pressure, wave/boss markers); hero arcs (deaths with killer_type + timestamps, level curve, per-hero idle share, stall flags); decision cadence per 5-min bucket (commands used + affordable-but-unused verbs from gold + building set).
- Stall/anomaly detectors (each emitted as `{sim_mm:ss, kind, evidence: raw JSONL line}`): chain stuck in one phase > 6 sim-min with assigned hero alive; quest offered > 8 sim-min with eligible heroes and no accept; hero idle ∧ near-anchor > 50% of a minute (wk127 threshold) or zero net displacement for 2 consecutive minutes outside REST/SHOPPING; zero-responder bounty older than 5 min; economy flatline (no faucet events 5+ min); 5+ min with no event above hud_message noise ("dead air").
- `report.md` is the judge artifact: header (seed/duration/script), funnel + economy + threat tables, a chronological highlights digest (hud_message/boss/wave/death/quest beats with timestamps), the anomaly list, and a stable `behavior_delta` sub-object (idle share, deaths, gold, explored tiles, state-toggle rates) with `--baseline <report.json>` diff mode — this IS roadmap QA item 7.

## Deliverable 3 — matrix runner + tests

- `tools/playtest_session.py --matrix "3,11,23,37,41,53,67,71,83,97" --minutes 35 --script quest_focused` (parent mode): subprocess per seed (env as above), sequential by default, `--jobs N` optional; per-seed timeout; aggregate via playtest_report.
- `tests/test_wk164_playtest_lab.py` (focused, fast): (a) 2-sim-min smoke session produces parseable timeline with ≥1 minute row + events; (b) a synthetic timeline fixture with a seeded stall is flagged by each detector class; (c) the scalar-only copier survives a poisoned event payload (object ref) without losing the timeline; (d) script scheduler fires at the right sim_ms and logs command rows; (e) `--fingerprint` identical across two subprocess runs of the same seed (subprocess-in-test, short).
- Optional qa_smoke stage `--playtest-smoke` (10 sim-min, 1 seed, detectors as assertions) — implement behind a flag, OFF in `--quick` (runtime recorded in your report; PM decides promotion later).

## Acceptance

- 10-seed × 35-sim-min quest_focused matrix completes unattended on this machine; wall-clock per seed recorded; artifacts present and readable; the passive_baseline matrix shows zero commands and clean funnel-empty reports (no false stalls from an empty kingdom beyond honest "dead air" flags).
- behavior_delta of passive_baseline vs itself (same seed re-run) is exactly zero — proving the harness is deterministic and non-invasive.
- Focused tests green; module docstrings carry exact PowerShell usage lines; no production file touched (`git status` discipline in your report).
- Machine conventions: `.venv\Scripts\python.exe`; runtime processes set `PYTHON_DOTENV_DISABLED=1` + `PYTHONPYCACHEPREFIX=$env:LOCALAPPDATA\Kingdom\pycache`; full-suite runs (if any) use `--ignore=tests/test_wk155_underground_noise.py` until wk163 lands. Do NOT run tools/qa_smoke.py full gate — PM serializes it.

Files you MAY edit: the new files above + `.cursor/plans/agent_logs/agent_12_ToolsDevEx_Lead.json` (+ scoped evidence under `.cursor/plans/evidence/wk164_playtest/`).
Files you MUST NOT edit: game/**, ai/**, config.py, existing tools/**, existing tests, other logs, PM hub, release metadata.

Report back with: files created; commands + exits; matrix wall-clock; log round at `sprints["wk164_playtest_lab"].rounds["r1_session_runner_and_report"]` validated via `python -m json.tool`; "local fallback / no SDK receipt"; follow-ups (e.g. promotion of --playtest-smoke, metrics the judge still lacks). DO NOT COMMIT.
