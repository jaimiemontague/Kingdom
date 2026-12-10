# KINGDOM II — Expansion Campaign Master Prompt

- **Date authored:** 2026-12-09
- **Author/executor:** Claude (main session, Agent 01 / Executive Producer + Director), running on Jaimie's GPU box (DESKTOP-JS0N089)
- **Mandate (Jaimie, 2026-12-09, verbatim intent):** review GBT's recent changes and the whole codebase; make quests smooth, correct, and fun; figure out long-horizon playtesting for quests; then draft and execute a campaign of improvements so large the result "feels like Kingdom II — like buying the expansion." Jaimie is **out of the loop**: "I don't have any time to guide you but I'd like you to use the compute however you see best fit." Compute is explicitly funded (Ultra plan, unused, 3 resets).
- **Status:** EXECUTING. This document is the standing self-prompt for the whole campaign. Each wave still gets a per-sprint execution entry in the PM hub at dispatch.

---

## 0. Prime directives (never violated, regardless of autonomy)

1. **No version bumps.** No `Prototype vX.Y.Z` anywhere (commits, config, README, CHANGELOG headers, tags). All commits are WK-sprint-named save states: `wk###: <outcome>`. "Kingdom II" is a campaign codename for planning docs only — it never appears in player-facing or release metadata.
2. **No paid/live LLM calls, no API-key requests.** Default AI + mock provider only (standing steering from 2026-10-31/11-01). Provider selection happens later with Jaimie.
3. **Determinism boundary is sacred.** No wall-clock / global RNG in sim code. Render-side wall-clock OK. Multi-seed matrices are subprocess-only with `SIM_SEED` set before config import.
4. **Digest discipline.** The WK67 replay (300 ticks, Aldous/Brina/Cora, first enemy at update 300) stays byte-identical under every change unless a pre-authorized rebaseline applies (only W2's corner-cut correction was authorized). New gameplay ships **gated-inert** for the digest scenario (no-giver / no-enemy / player-command-gated paths — the WK124/W0 precedent). Gated-inert changes additionally require behavior evidence on realistic soaks, because digests structurally cannot see them.
5. **Never:** cut tree/grass density, re-propose GeoMipTerrain, gate AI on `Building.is_damaged` (use `building_threatened()` / `is_under_attack`), add per-frame full-window HUD uploads, uncached per-frame `get_game_state()`, unbounded per-frame allocation, remove the sim dt-clamp, or name a custom GLSL sampler `p3d_*`.
6. **Gates before "done", every round:** `.venv\Scripts\python.exe tools/qa_smoke.py --quick` (+ `tools/validate_assets.py --report` when assets/manifests change) + `pytest tests/test_wk67_ai_boundary.py -q`. Player-visible changes require captured-and-inspected images (pygame captures for HUD panels; **native Ursina captures for world rendering** — this machine has the GPU, the main session runs them). Perf-relevant changes re-check the stress case: FAST (2×) + max zoom-out + ~80-enemy swarm, raw p10 ≥ 40, via `tools/mythos_fps_soak.py` in a quiet GPU lane.
7. **Process (REVISED 2026-12-09, Jaimie: "you don't need to follow the AI studio infrastructure — that was set up a year ago when agents were a lot dumber"):** the ceremonial layer is DROPPED — no per-agent JSON log rounds, no json.tool validation ritual, no orchestrator receipts, no role-onboarding reading lists, no PM-hub sprint/round entries per dispatch, no log rolling. The Director dispatches subagents with lean briefs (goal, binding docs, exact file locks, verification commands, report-back format), serializes integrated gates + native captures, commits (`wk###: …` + Co-Authored-By), and pushes. THE RECORD = this plan file's status table + git commit messages + the audits dir. What REMAINS mandatory is engineering, not ceremony: determinism/digest discipline, test + asset gates, screenshot-verify loops, FPS guardrails, realistic soaks, disjoint-file partitioning between concurrent agents, DO-NOT-COMMIT for subagents, WK-named commits, no version bumps. Agents still in flight under the old briefs finish harmlessly; their logs are inert.
8. **Machine conventions (DESKTOP-JS0N089):** always `.venv\Scripts\python.exe`; for runtime/game processes set `PYTHON_DOTENV_DISABLED=1` and `PYTHONPYCACHEPREFIX=$env:LOCALAPPDATA\Kingdom\pycache` (OneDrive workarounds). Windows App Control blocks the `noise` C-extension DLL here — the game import-guards it; the test suite must `importorskip` it (wk163) and WD's pure-Python parity port is the durable fix. One GPU job at a time; no perf claims from runs with concurrent CPU load.
9. **Honest reporting.** Every wave report-out carries: digest hash, gate exits, test counts, soak/probe CSV paths, capture paths, and explicit limitations. No estimated savings presented as measured; no "trust me" claims. Failed experiments are recorded, not hidden.

## 0b. Decision authority

- **Already decided under Jaimie's delegation (2026-10-31, D1–D12, binding):** hide-full-HP-bars with grace (D1), interior door-fade + occupancy pip reversing WK129 (D2), defer hero path smoothing/rebaseline (D3), B17 via render-mapping only after proof (D4), contact shadows opt-in off (D5), Call to Arms before Chart the Wilds (D6), Warchief rally re-arm as the H6 lever (D7), 50% no-fault quest escrow refund / death forfeits (D8), opening retune only after the W10 novice matrix (D9), palette from captures (D10), ambient ~0.3 on + vsync off w/ option (D11), time-of-day off by default (D12).
- **Delegated to the Director now (per "use compute as you see best fit" + the wave preps' "delegated judgement"):** taste defaults with captured A/B evidence, wave sequencing, new-wave scoping (this document), R3 target-primitive choice (§2), and quest-overhaul design within D8 and the digest rules.
- **Still Sovereign-only (do NOT do):** version bumps, paid provider setup, git history rewrites, worldgen layout changes beyond dedicated-RNG opt-ins, density cuts, Move 12 (`propose()` re-arch), save/load implementation (groundwork memo only).

---

## 1. Campaign overview — why this adds up to "Kingdom II"

The sim is deep; the accepted W0–W2 waves made it visible and loud; W3 R3 makes it move right. What still separates "Kingdom" from "Kingdom II" is: **(a) quests that reliably generate story** (the flagship complaint), **(b) an instrumented definition of fun** (long-horizon playtests with evidence instead of vibes), **(c) an RTS-grade camera/feel layer, (d) a world that looks lit and inhabited, (e) real sovereign verbs and an economy you can read, (f) sessions with an arc — opening, crisis, climax, ending, chronicle — and (g) a first ten minutes a stranger survives.** Those are exactly the remaining waves below, executed in this order:

| Phase | Sprint | Wave | State (2026-12-09 evening) |
|---|---|---|---|
| P0 | — | Save state ae802278 + wk163 gate readiness (9a8bd486) | **SHIPPED** |
| P1 | wk155 | W3 Smooth Motion complete: R3 + separation amendment + verdict (f44ade0a) | **SHIPPED** |
| P2 | wk164 | Playtest Lab (1711561f) — already caught the opening-lethality + giver-death findings | **SHIPPED** |
| P3 | wk165+wk166 | Quest Saga I (fe06ee55 + c914156f) & II (8b605e43 with wk156) | **SHIPPED** |
| P4 | wk156 | Camera & Control Feel (8b605e43) — native feel-pass deferred to Jaimie per W4 acceptance | **SHIPPED** |
| P5 | wk157 | Noise parity port shipped (be7682cf — terrain relief restored); hitch-hunt telemetry/flatten remainder NOT run (needs quiet perf lane; soaks already pass p10≥40) | **PARTIAL** |
| P6 | wk158 | Living Kingdom (f08adbe1 + 9b586ef4 prefabs + 94154c20 perf-panel) — smoke/glow deferred (W5 templates + D12) | **SHIPPED** |
| P7 | wk159 | Sovereign's Hand (12079814) — Call to Arms DEFAULT-ON after A/B | **SHIPPED** |
| P8 | wk160 | Threat & Consequence (12079814) — H6 lever evidence filed, Sovereign item open | **SHIPPED** |
| P9 | wk161 | Believability remainder + recall-conflict fix | **IN FLIGHT** |
| P10 | wk162 | First Ten Minutes (0fa6b2c9) — novice matrix: the band is a wall (ledger #7) | **SHIPPED** |
| P11 | wk167/wk169 | Opening retune + flicker/M3 + isolation (9da19b06, 63a7e382) + the final matrices + NORMAL triage levers (3b1acdb9: chains 4→7, sweep alive-at-20 doubled). Campaign bar ≥5/10-alive-at-20 is STRUCTURALLY BLOCKED on the Sovereign warband decision (ledger #7) — ceiling proven, not tunable in-mandate | **CLOSED (bar blocked on Sovereign)** |
| P9+ | wk168 | Footprint-aware quest reach (Relic chain structurally completable) + Lab motive column (328245ab) | **SHIPPED** |
| Stretch | wk170+ | Revenge-generalization, second chain family, scenario goals, save/load memo; new tickets: 15:00 lair-cap cliff smoothing, recall-resist damage-rate trigger, pathfinder nearest-perimeter, redundant-defender idling, W5 telemetry/flatten remainder | handed to next campaign |

Sequencing notes: wk156–162 keep their reserved numbers (plan files + evidence already use them) even though wk163–167 execute earlier — the PM hub records dispatch order. P2 lands before the quest waves so Quest Saga ships with before/after fun telemetry. P4+ order follows the roadmap's dependency logic (W5 templates feed W6; W7 probe feeds W8; W10 last). The QA parallel track items (seeded qa_smoke ✅ done, fail-loud captures ✅ done, ratchet ✅ W2, movement probe ✅ W3 R1, batch capture + pixel diff — land with W6; behavior_delta_probe — lands with wk164 as part of the Lab; budgets — W5).

---

## 2. P1 — Finish W3 R3 (wk155, already released to owners 09/05/03)

Everything is spec'd in `wk155_r3_motion_behavior_handoff.md`, `wk155_smooth_motion_execution.plan.md` §R2-accepted/R3-released, the pause doc, and the per-owner evidence handoffs (R1l path handoff for 05; implementation_handoff + art table for 09; policy_recommendation.json + pre_source_policy for 03). Acceptance thresholds are **immutable** (`wk155_threshold_lock_accepted.json`, SHA 4ed449…ca7). The interrupted round produced zero runtime edits, so owners start clean from the accepted R2 source (archive b5a8e5…1ef).

**Director's resolution of the pending R3 target-primitive question** (pause doc ¶4, taken under delegated judgment, recorded here as the PM decision of record):
- Adopt the **narrow metadata addition**: a per-unit authoritative `committed_target_id/_xy` physics fact, set only when a combat commitment actually exists (locked windup / valid combat target), never inferred from `target_x` building goals. Guards get it from their actual committed target when one exists; absent a committed target, facing falls back to **bounded landed-only evidence** (actual enemy windup starts + landed W1 target positions). The existing actual-transfer marker is **promoted to an authoritative physics fact** (03/05 already agree), explicitly added to the ordinary-state contract and the new-source determinism statement — never hidden under R2's presentation-only exclusions. New phase registry reads no render DTO/history. 12/11 adapt the after-observer for the new phase-2 opportunity/cap/component state; **no new cohort**.

Flow: dispatch 09/05/03 in parallel with disjoint-file locks per the handoff → owners freeze → 11 runs combined after-measurements against the locked thresholds + the W2 fixed-30 cohort once → native captures (gait/facing/strikes at Normal+FAST, melee scrum) run by the main session and inspected → mandatory fullquick + quiet stress raw p10 ≥ 40 → W3 acceptance entry, sprint close, save-state commit + push, log roll.

## 3. P2 — wk164: The Playtest Lab (how we playtest long-horizon fun)

**Player-facing goal (indirect):** every later wave can prove "a full session is coherent and fun," with cited timestamps, instead of asserting it. This is the direct answer to Jaimie's "how do you playtest quests / longer-horizon things" question, built to the idle-bug standard (realistic enemies+gold soaks, per-minute telemetry — sanitized harnesses masked WK127 twice; never again).

Owner: 12 (tools) with 11 (QA assertions) and 06 consult (AI telemetry taps). New files only (`tools/playtest_*.py`, `tests/test_wk164_*.py`) + minimal read-only taps; zero sim behavior change; zero RNG draws; no new dependencies.

Deliverables:
1. **`tools/playtest_session.py`** — headless scripted-sovereign session runner. Subprocess-safe (SIM_SEED before config import), mock/no-LLM enforced, N sim-minutes (default 35–60) at FAST, with: (a) a **sovereign script** — declarative schedule of player commands through the real facades (hire, build, typed bounty, quest create, chain launch, speed changes) with affordability/precondition checks, several canned archetypes (defensive / expedition / quest-focused / passive baseline); (b) **event-timeline JSONL** (every game event with sim-time, plus command log and outcomes); (c) **per-minute telemetry rows**: treasury + faucets/sinks, hero count/levels/deaths/idle share, per-hero movement (idle-bug standard), enemy pressure (alive counts by source, wave/lair spawns), quest/chain funnel states (offered/accepted/phase/completed/failed with reasons), buildings built/lost, POIs discovered, decision cadence (available verbs exercised).
2. **`tools/playtest_report.py`** — turns a run (or a seed-matrix directory) into one markdown+JSON artifact: session narrative timeline ("3:12 Warband from N — 4:01 Aldric accepts Blackbanner ph1 — 7:44 herald post destroyed, chain refunds 50%…"), funnel tables, economy curves, threat curve, **stall detectors** (chain in same phase > X sim-min with assigned hero alive+idle; quest offered > Y with eligible heroes nearby; zero player-verb efficacy; hero oscillation), and a **fun-heuristics scorecard** (events-of-interest per minute, quiet-gap maximum, comeback/loss arcs, quest completion share by cause). Design the artifact so an AI judge (me) reads ONE file per run and can cite timestamps.
3. **Judge loop**: the Director reads the artifacts for a 10-seed matrix and writes a verdict memo per wave (kept under `.cursor/plans/evidence/wk164_playtest/`). Narrative/fun verdicts stay with the Director — the tool measures, the judge judges.
4. **`behavior_delta_probe` integration** (roadmap QA#7): baseline-vs-after comparison mode over the same seeds (idle share, deaths, gold, explored tiles, state-toggle rates) — required evidence for every later gated-inert change.
5. **qa_smoke `--playtest-smoke` stage (optional, off by default in --quick)**: one 10-sim-min seed with stall detectors as assertions — the long-horizon canary.

Acceptance: 10-seed × 35-sim-min matrix completes unattended on this machine; artifacts reviewed; stall detectors catch a seeded synthetic stall (fixture test); runtime recorded; zero digest/behavior change (probe proves baseline == current on no-command runs); docs in tools/README or module docstrings with exact PowerShell lines.

## 4. P3 — wk165/wk166: The Quest Saga (flagship)

Evidence base: **`.cursor/plans/kingdom2_audits/quest_audit_20261209.md`** (the binding defect register: 3 P0, 9 P1, 9 P2, UX gaps, coverage gaps, ranked top-10) + scout `[play:quests]` (Oct 31) + wk161/W9 prep + D8.

Already fixed in W0 (verified by the audit, don't redo): unassigned chain launch auto-picks a healthy hero or stays offered (B1); unseen critical quest notices persist until displayed; quest lifecycle toasts exist (hud_notifications.py).

**wk165 — Quest Saga I: correctness & flow** (owners 05 systems / 03 engine-contracts / 06 AI; 11 QA). Binds audit top-10 items 1–5, 7, 8:
1. **Event-driven defeat facts for every chain target** (audit #1; fixes P0-1 Ashwing out-of-phase stall, P0-3 ctx-aliasing accident, P2-17 lost killer): subscribe Ashwing like Blackbanner; stamp `*_defeated` facts at kill time regardless of current phase; stop depending on corpse polling and the stale pre-cull `ctx.enemies` alias; guard/tower kills of chain targets must also record facts. 03 owns the sim_engine ctx/cull-order contract; 05 owns quest_chain facts. Digest discipline mandatory.
2. **Stall watchdog + phase/offer timeouts** (audit #2; fixes P0-2 orphaned captive, P1-9 dangling quests, P1-10 immortal offers): compare `current_phase_started_ms`/`offered_at_ms` against per-objective budgets; emit `QUEST_CHAIN_STALLED{reason}`; auto-remediate (re-pin assigned hero, refresh target, re-offer on `hero_lost`, release captive when a rescue dies); simple quests get the same watchdog + timeout.
3. **Assignment discipline** (audit #3; fixes P1-5 kingdom hijack, P1-6 double-booking): one hero per chain; `_nearest_healthy_chain_hero` excludes already-assigned; moment/fallback focus only the hero's own chain; QUEST_CHAIN stops outranking post-combat-injured for non-assigned heroes. Deterministic pursuit hardened per W9 (timed `continue_phase` fallback; mock decline randomness removed for chain heroes; LLM never load-bearing).
4. **Live target positions** (audit #4; fixes P1-7): refresh `*_target_position` facts from the live entity each tick; tracker/radar/pursuit walk to where the target is. Plus **zombie-giver fix** (audit #5; fixes P1-4): chain-only open givers never stage reward-0 simple-quest offers / decline cooldowns.
5. **Organic chain offers + economics** (audit #7, #8; W9 prep): POI discovery (fortress/cave/ruins) with a built Herald Post auto-offers the matching chain once per type ('!', status offered — digest has no givers); chains get an escrow/launch cost; D8 50% no-fault refund for quests AND chains (death still forfeits) with exactly-once semantics under destruction/reset/expiry orderings; `reward_title`/`reward_item` facts for Blackbanner + Relic; rescued-hero buff; Ashwing requires a real dragon-cave POI (no shrine/castle fallback spawn — P1-11); revenge accept re-checks boss-alive (P2-16).
Gates: digest + focused suites + the audit's missing coverage closed where touched (out-of-phase kills, guard kills, rescuer death, zombie giver, no-LLM pursuit through the real task_router).
Gates: digest + full quick + subprocess multi-seed soak with the **Playtest Lab quest-funnel report before/after** (target: in a 10-seed × 35-min matrix with a quest-focused sovereign script, ≥80% of launched chains reach a terminal state, zero silent stalls, every failure carries a reason).

**wk166 — Quest Saga II: presentation & payoffs** (owners 08 HUD / 09 world+markers / 14 audio / 05 snapshot facts; 11 QA). Binds audit top-10 items 6, 9:
1. **Quest Journal panel** (audit #6; fixes P1-12 vanishing history + UX gaps 1-5): standalone hotkey panel (out of the Create Quest modal): active + recent-resolved quests/chains with assigned hero name, phase timeline, per-phase elapsed time, stall reason, click-to-center on target/hero, Abandon button wired to the existing `abandon_chain` + quest-fail-with-refund. Reads the new completed/failed history snapshots (bounded, last ~10). Tracker gains Hero + reward lines; finished card pinned ~20 s.
2. **Dedicated quest notification lane** (audit #9; fixes P1-12 banner drops, P2-20 copy gaps): quest lifecycle banners queue independently of wave toasts; failures never age out unseen; reason-specific copy incl. hero_captured/target_missing/captured_target_missing; `QUEST_CHAIN_STALLED` renders actionable ("Brina can't reach the Relic — path blocked"); combat-spawned offers stop claiming "Herald's Post"; sfx mapped (quest_completed→bounty_claimed, chain_completed→lair_cleared, failed→ui_error, phase→ui_confirm — files exist).
3. **World presence** (09): '!' giver marker + active-phase target marker in 3D (instanced marker pass; consult W2/W5 marker work); captured-hero location pin during Rescue (offered rescue/revenge become visible — P1-10 surface half).
4. **Payoff surfacing**: `current_title` under nameplate + hero panel; victory sting on chain/boss completion; chain buttons get description/reward/prereq/recommended-strength text (feeds wk162's under-strength warning).
Gates: Phase 4b capture loop for every panel state (pygame) + native Ursina captures for markers/nameplates at both zooms, inspected-and-iterated; alignment/layering checked first; digest + full quick; Playtest Lab re-run shows the funnel telemetry unchanged (presentation-only) while screenshot storyboard shows each lifecycle beat.

## 5. P11 — wk167: Fun Pass at Scale (campaign acceptance)

1. Fleet: Playtest Lab across ≥16 seeds × {Normal, Hard} × 45 sim-min × 2 sovereign archetypes, run unattended (batched, one at a time or CPU-safe parallel; no GPU contention).
2. Director triages artifacts into a ranked fun-blocker list (stalls, dead air > N min, un-answered threats, economy runaways, unused verbs, repetitive barks…).
3. One fix round per owning lane for the top items (S/M only — anything L becomes a stretch ticket for Jaimie's backlog).
4. Final acceptance evidence pack: before(wk163)/after(wk167) comparison on the same seeds — quest funnel, decision cadence at minute 5/15/30, threat curve shape, deaths/arc stats, p10 FPS at stress, plus the native capture storyboard (opening → first crisis → quest beat → boss → defeat-or-victory → chronicle).
5. Agent 13 drafts player-facing patch notes **from CHANGELOG-style wave summaries, no version number**, saved to `.cursor/plans/` for Jaimie to use whenever a release is cut.
6. Final report to Jaimie (chat): what shipped per wave, every commit, the evidence paths, the fun-metrics deltas, known limits, and the recommended Sovereign decisions that remain (provider choice, save/load go/no-go, any W10 opening retune per D9).

---

## 6. Standing wave-execution loop (the Director's algorithm)

For each wave, in order, skipping nothing:
1. **Pre-flight**: read the wave's prep/plan + relevant owner handoffs + current source for drift; write the PM hub sprint/round entries (`sprint_meta.created_utc`, plan_ref, `pm_agent_prompts` per owner from the AGENTS.md template — exact MAY/MUST-NOT file lists, acceptance, commands, DO NOT COMMIT, log round id, "local fallback / no SDK receipt").
2. **Dispatch** owner agents in parallel only when their file locks are disjoint; serialize shared-file work. High effort for sim/engine/AI lanes; every agent re-verifies cited lines before editing (scout claims are hypotheses).
3. **Verify** per owner: focused tests + their gate runs; then the main session serializes the integrated gate (full quick + digest + assets when applicable), runs native captures on the GPU for anything visible and **inspects them, iterating with the owner until the PNGs show the acceptance state** (alignment/layering first), and runs perf checks for per-frame-touching waves (quiet lane, stress fixture).
4. **Fun evidence** (from wk164 onward): behavior probe + Playtest Lab matrix when the wave touches behavior; Director verdict memo filed.
5. **Close**: PM hub acceptance entry with all evidence paths; owner-log validation; `roll_agent_logs --keep 7` (dry-run inspected first); save-state commit `wk###: <outcome>` + push; memory notes updated.
6. **Interrupt insurance**: if the session is interrupted, the next session reads this file + the latest PM hub sprint + `git log` — every wave leaves the tree committed and gates green, so resume cost is one read. Mid-wave, owner work sits uncommitted but logged; write a `wk###_paused_<date>.md` if a pause is user-ordered (precedent: wk155).

Budget stance: quality over speed; parallelize scouts/owners when disjoint; never run two heavy gates concurrently; keep ~15% of the token budget in reserve for the wk167 triage + final report.

## 7. Context snapshot for resumers (2026-12-09)

- HEAD at campaign start: `7c280b98` (wk151). Working tree = accepted W0/W1/W2 + W3-R1/R2 (~+33k/−8.8k, 199 modified + ~150 new files); R3 produced no runtime edits before the 2026-11-01 pause; committed by this campaign as the P0 save state (see git log thereafter).
- Gate quirk: `tests/test_wk155_underground_noise.py` imports `noise` whose DLL is App-Control-blocked on this machine → collection error kills the suite; wk163 fixes via importorskip; D-3 parity port is the durable fix. Suite-minus-that-module result at campaign start: see wk163 PM entry.
- Evidence dirs (`.cursor/plans/evidence/` 3.2 GB, `tmp/`, root `.mythos_soak_runner_*`) stay untracked by design; `wk155_threshold_lock_accepted.json` and the SHA-pinned acceptance docs are committed.
- PM hub sprints to date: wk150, wk151, evaluation_polish_20261024, wk152, wk153, wk154, wk155 (open at R3).
- Deep-audit reports filed under `.cursor/plans/kingdom2_audits/` (quest_audit_20261209.md, playtest_harness_inventory_20261209.md, delta_review_20261209.md); their P0/P1 findings bind the corresponding wave tickets at dispatch.

## 8. Findings ledger (running — soak/measurement discoveries awaiting their wave)

1. **Castle-recall vs quest commitment (wk165-06 soak, quantified):** `scout_fortress` never completes on defense-heavy seeds — the castle-defense recall-from-anywhere yanks the chain assignee home every wave (twice within ~4 tiles of the fortress in 35 min). Director direction for wk161 (believability): chain/bounty-committed heroes resist generic recall unless `building_threatened(castle)` or castle HP below threshold; pair with a behavior probe. 
2. **Hard-seed band at NORMAL (wk165-06):** seeds 3/11/23 lose the castle at 1–7 sim-min with a passive-ish sovereign; seed 41 holds 35 min. Feeds wk160 pacing review + wk162 novice matrix; also the seed-selection guide for soak assertions.
3. **Playtest Lab sampler bug:** reads nonexistent `hero.current_intent` → intent column empty (Agent 12 follow-on).
4. **M2 jitter/overlap regressions from separation phase-2 budget mechanics** — fix lane running; thresholds immutable.
5. **M3 rest-oscillation pre-existing at HEAD (227 toggles vs October's 35)** — investigation lane running; prime suspect: noise-DLL absence changing underground/rest data on this machine.
6. **poi_windmill_ruin_v1** worst clipping offender in shipped content (1.19-tile overhang, 1.39u sunk) — FIXED in the W6 wave (validator 0/0).
7. **SOVEREIGN DECISION ITEM — warband toll vs opening survivability (wk167-pre, quantified):** the sacred 0:30 Goblin Warband kills 5-7 of the defensive script's 8 front-loaded heroes on ~half of NORMAL seeds (minute-0 deaths across 10 seeds: 5/6/1/2/3/7/6/3/0/7); the wk137-accepted H=8 "mean deaths ≤6" band is now the binding constraint on opening survivability — half of NORMAL seeds enter minute 2 with ≤3 heroes. Same decision class as the open H6 lever (D7/D9): revisit the band, or give the opening recovery room (cheaper re-hires in minute 1 / warning+guidance). Parked for Jaimie; wk160's wave-table work (Goblin Raid 1:52, Boss Wave 12:58 are the post-retune killers) proceeds either way.
8. **Mid-game ambient swarm shreds periphery buildings** (heralds built past min 8.5 die to roam pressure) — wk160 building-survivability scope; keeps quest giver_destroyed share elevated until addressed.
10. **Pathfinder corner detour (wk168):** `find_path_to_any` toward a building-center goal picks the FIRST perimeter tile (NW corner), so heroes from every direction walk around the building and pin diagonally — reach is fixed (hull check), but the detour walk is wasted motion; nearest-perimeter selection is the fix (03-lane, deterministic tie-break required).
11. **Full-session fingerprint nondeterminism on hero-rich seeds (wk168, reproduced at clean HEAD):** seed-41 quest_focused 35-min fingerprints differ run-to-run (PYTHONHASHSEED pinned); the 300-tick WK67 digest IS deterministic, so divergence accumulates later — wk164's determinism proof used a passive seed that dies in a minute. Investigation candidate: suspects include set/dict iteration over id()-keyed registries, float accumulation order, or a wall-clock leak past the digest window. Until resolved, same-seed replay claims hold only for the digest window.
9. **Post-wk160 late-arc pressure at NORMAL (HEAD 12079814 after-matrix, tmp/k2_wk167_after_matrix):** quest_focused 10-seed × 35-min: 8/10 castle losses (3 = the sacred warband/first-raid band at min 1-2 — ledger #7; the rest at min 4-30 under the new elites + clustered columns + minute-10 HP ramp). wk160's own threat-curve evidence anticipated the direction (seed 23: 6.8→3.1 min). wk167 triage target: NORMAL-tier late-arc knobs (elite cadence / ramp cap / column size vs guard capability), warband + opening untouched. Also: chains 0/7 completed with 3 phase-stalls on surviving seeds — the recall-conflict fix (wk161 item 6, in flight) is the expected flip.
- Machine debt on this box (details in delta_review §risk 8-9): App-Control-blocked noise DLL (wk163), M2 observer contract staleness (wk155 R3, Agent 12), OneDrive cloud provider not running with ~3k dehydrated placeholders inside .git — local git configured with gc.auto=0 / renames off; NO gc/fsck/repack here until .git hydrates; recommend moving the repo out of OneDrive.
