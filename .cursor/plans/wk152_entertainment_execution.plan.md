# Entertainment overhaul execution — 2026-10-31

Status: implementation authorized by Jaimie; W0 in progress. W1–W10, WD and the QA track remain sequenced work, not completed claims. Source: `entertainment_overhaul_roadmap.plan.md` and its cited scout evidence.

User steering during implementation: the game currently uses default AI, not an LLM. Complete as much of the game/default-AI work as possible first. Live LLM integration and provider-specific cleanup are deferred until Jaimie sets up **one** model/provider, likely the cheapest suitable OpenAI model; compare current official Google pricing before choosing. Do not port/test four live providers or remove their SDKs on a false live-validation claim. The missing Gemini/Grok credential question is resolved by this scope change; no keys are requested now. Default-AI-safe dependency/build work can still proceed with honest validation limits.

## Execution contract

- Root session is Agent 01 (PM); implementation belongs to the owning agents.
- Preserve all pre-existing edits. Initial tracked patch and status are in `evidence/wk152_preexisting_worktree.patch` and `evidence/wk152_preexisting_status.txt`.
- Cursor SDK preflight found no `CURSOR_API_KEY` in process/User/Machine environment. Use local Codex owner agents, recording this fallback. They are not SDK-launched and must not invent completion tokens or receipts. Keep the studio log fields and onboarding contract. No commits, pushes, version changes or SDK uninstall yet.
- Use `.venv/Scripts/python.exe`; global Python lacks the game dependencies. Offline tests set process-local `PYTHON_DOTENV_DISABLED=1` and `PYTHONPYCACHEPREFIX=$env:LOCALAPPDATA\Kingdom\pycache`. Do not print credentials.
- Initial QA runs before source edits. Workers may investigate immediately but await PM release before writing code. Serialize full smoke gates and GPU tools; targeted independent tests can run concurrently. Each owner runs/records the required smoke, or explicitly delegates the final integrated gate to Agent 11 and waits for its result before marking complete.
- Player-visible changes require inspected screenshots, plus native Ursina captures for world rendering. PM coordinates GPU captures. Do not confuse pygame UI fixtures with world evidence.
- Required W0 gates: quick QA, asset validation when applicable, WK67 unchanged digest, focused regressions, multi-seed balance evidence, live screenshots, FAST/out/80-enemy performance check. Never change pinned digest constants or soften acceptance to hide a regression.

## Decisions made under Jaimie's implementation/judgment authorization

1. D1: healthy nonhero bars may hide with recent-hit grace; selected units and bosses stay readable. Inspect A/B before accepting default.
2. D2: W2 may replace inside-building facade sprites with a door fade and occupancy indicator; explicitly reverses WK129 for clipping/readability.
3. D3: defer hero path smoothing and digest re-baselining.
4. D4: explicitly assign B17 to W2 Agent09; repair render mapping only after asymmetric fixture/footprint-flatness proof, without changing worldgen data.
5. D5: subtle contact-shadow experiment stays off by default.
6. D6: Call to Arms precedes Chart the Wilds within the existing decree architecture.
7. D7: bounded Warchief rally re-arm, then H10/H8/H6 evidence.
8. D8: 50% no-fault quest escrow refund with reason-specific tests; hero death still forfeits.
9. D9: decide opening timing after survival matrix; prioritize warning/guidance.
10. D10: palette/tint defaults decided from captured comparisons, not numbers alone.
11. D11: ambient on conservatively (~0.3 effective); vsync remains off with player option.
12. D12: time-of-day feature remains off by default.

## Send order and ownership locks

- First parallel implementation: 03 (high: lifecycle/contracts), 05 (high: deterministic systems), 09 (medium: specified render repairs).
- Agent03 owns `sim_engine.py`, `engine.py`, `engine_facades/**`, `game_commands.py`, `game/sim/**` (including `game/sim/separation.py`), and the `game/events.py` event enum for this wave. Minimal `combat.py` castle-loss latch is coordinated with 05. HERO_DIED payload: `type, hero_id, name, x, y, killer_type`. Agent05 produces simulation-time `deadline_ms` in wave-warning events for Agent08's countdown.
- Agent05 owns other `game/entities/**` and `game/systems/**`; request lifecycle hooks from 03 instead of editing 03's files. Legal path-neighbor checks must reflect eight-way movement. Cache invalidation covers replacements, construction, removal and world/reset isolation.
- Coordinated minimal exceptions: Agent03 repairs the unassigned-OFFERED guard in `quest_chain.py` and owns its needed existing WK146 test adjustment; Agent05 passes enemy context at existing bounty-validity AI callers and clears `hero.target` in `ai/behaviors/defense.py`. Agent05 may extract the exact shared threat predicate to `game/systems/building_threat.py`, leaving AI memoization intact. Flag those AI edits for Agent06 review. Agent03 also owns the speed-pause overlay conditional in `engine_facades/render_coordinator.py`; Agent08 owns its button styling.
- Chain auto-selection uses living, noncaptured heroes at >=50% HP, nearest giver first and stable hero-id tie-break; explicit valid selections are preserved even if wounded. W0 enemy first-contact delay is 400ms once; W1 windup replaces it rather than stacking another delay.
- Agent09 owns `game/graphics/**`; request recenter/render-coordinator wiring from 03. Preserve existing label collision and HUD upload fixes. No camera/UI edits outside this ownership without coordination.
- Next: 08 (medium: HUD) after 03 freezes event payloads; 14 (medium: audio) owns audio and audio assets only. Agent08 owns click/confirm UI call sites, consulting 14. Agent03 integrates shared engine audio hooks.
- Parallel QA/tooling track: 12 (medium) for seeded/fail-loud tooling; 11 (medium) for integration, visual fixtures and gate evidence. Never edit a tooling file while its capture/gate process is using it.
- Later waves follow roadmap dependency order; agents must receive a new explicit round before moving beyond W0.

## Structured W0 tickets

| Ticket | Owner | Repro / current behavior | Expected / acceptance |
|---|---|---|---|
| W0-A | 03 | Launch unassigned story chain then tick; fill first guild; destroy castle; lose hero | Chain selects healthy living noncaptured hero or stays offered, Hire tries all guilds, one loss event pauses once, one HERO_DIED payload; inside-castle peasants excluded from separation |
| W0-B | 05 | Defend stale damaged building; run trickle escalation; replace equal-count footprints; contact enemy, retreat/potion spam | Live-threat validity, interval floor 8s, cache never stale, safe legal-goal rejection, no overshot backtrack, initial attack delay, retreat clears target, 3s potion cooldown; digest/balance green |
| W0-C | 09 | Render deity temples/palace, revise fog, place first flag, move workers left, pause, fire projectile/recenter | Real prefab mapping, byte-identical vectorized fog, primitives warm, correct facing/pause, invisible pygame particles skipped, larger directional projectiles, readable HP/label policy and working Space recenter |
| W0-D | 08 | Pause by speed bar, warn a wave at FAST/pause, trigger deaths/quests/boss, read alerts/help/modal | Obvious PAUSED state, sim-time countdown, glyph-safe and priority/coalesced lifecycle toasts, accurate controls and readable quest states |
| W0-E | 14 | Exit/reenter interior; play discovery/under-attack/purchase/UI events | Cached 44.1k OGG ambient, conservative audible default, resume without decode, mapped distinct assets and UI sounds, mixer/cooldown contract, attribution + asset gate |
| W0-Q-PERF | 12 | Existing stress fixture loses castle before its sampling window; B3 now correctly pauses the workload | Keep only the stress fixture castle alive via its instance damage wrapper (preserve damage timestamps/repair work), record protection, require advancing simulation clock and not-paused sampling; never bypass the real defeat listener |
| W0-B-OPENING | 05 | Paired ten-seed 180s/H8/Normal matrix worsened deaths5.7→6.7 and castle survival3/10→1/10 after W0; staging chase/contact alone still deaths6.6 and survival2/10 | Pull forward already-approved W8 lair opening: explicit session-relative75s dormancy, then0.5→1.0 spawn-rate ramp through360s; retain Warband30s/composition/stats/caps; no timer backlog burst; reset/boundary/digest/balance tests and ten-seed evidence |
| W0-Q-PATH | 05 | QA independent review: reverse-neighbor impossibility check rejects a direct legal step from an unwalkable start into its only walkable adjacent goal; remapping an unwalkable goal back to start also returns[] | Preserve direct legal start→goal ingress and trivial remapped arrival before early-out; regression tests reproduce both original valid paths, digest unchanged; no balance retune |
| W0-Q-NOTICE | 08 | QA independent review: wave warning now uses simulation time but unseen lifecycle notices expire after20 wall seconds while legacy failure text is suppressed; long pause/slow wave warning can erase the only failure notice | Keep unseen critical notices until displayed or preempt by priority, bounded queue retained, exactly one contextual failure after long pause/resume; no duplicate legacy/global line |

## Worker handoff template

Task: Implement your assigned W0 ticket and the corresponding roadmap round, preserving the existing polish pass.

Scope:
- In scope: the assigned W0 round, necessary focused regressions and explicit cross-owner hooks.
- Out of scope: later waves, unrelated refactors, version metadata, git operations, dependency removal.

Files you MAY edit:
- Your locked ownership paths above, focused `tests/test_wk152_<role>*.py`, your own agent log, and scoped evidence under `.cursor/plans/evidence/`.

Files you MUST NOT edit:
- Other agents' logs, PM hub, other owners' locked source paths, release metadata.

Acceptance:
- Re-verify findings against actual source; report already-fixed items instead of duplicating work.
- Satisfy assigned roadmap bullets and observable ticket acceptance.
- Preserve deterministic digest, previous uncommitted changes and performance safeguards.
- Complete visual capture/inspection and relevant tests; report exact unresolved items rather than claiming partial work complete.

Commands (from repo root, PowerShell):
`.\.venv\Scripts\python.exe tools/qa_smoke.py --quick`
`.\.venv\Scripts\python.exe tools/validate_assets.py --report` (assets/manifests only)
`.\.venv\Scripts\python.exe -m pytest tests/test_wk67_ai_boundary.py -q`

Report back with:
- Files touched
- Commands run + exit codes
- Agent log path + sprint `wk152_entertainment_overhaul` / assigned round entry written
- Any follow-ups / risks

## Evidence and status

- Initial asset gate: exit 0; 0 errors, 46 pre-existing warnings.
- Initial quick QA: exit 0, DONE PASS; 2,156 passed, five pre-existing skips, one pre-existing XPASS, all wrapper smoke scenarios passed. Log: `evidence/wk152_baseline_qa.log`.
- Initial native overview captured and inspected: `docs/screenshots/wk152_before/overview_20261031_154821_145.png`. Confirms teal trees/flat terrain before later look work. Live 3-minute FAST/out/80-swarm baseline started against unchanged source before owner patch release.
- Production write lock released to 03/05/09 only after initial quick QA completed. Integrated post-change full smoke delegated to Agent11/root to avoid racing the gate's shared outputs; owner focused tests remain required.
- Original 3-minute stress capture completed: CSV window 1–3 minutes has 60 rows, EMA FPS p10=63.8/mean68.5; per-frame probe p10=38.3. These are different metrics. Capture proves repeated castle-loss messages, and workload continues after defeat in old code. Concurrent CPU validation and the dead-castle fixture prevent a controlled speedup claim. Log `evidence/wk152_before_perf.log`, CSV `tmp/mythos/soak_out_fast_maximized_wk152_before.csv`.
- Agent03 focused engine/chain/hire/combat/digest suite: 49 passed. Agent05 focused/digest suite: 115 passed; balance suite: 53 passed, one existing XPASS. Integrated smoke and visual acceptance still pending.
- Pressure decision: B5 and potion cooldown did not explain the three-seed result; trajectory changes interact. Ten seeds confirmed worse opening survival. Staging chase trim/contact delay restored warband clear rate but not casualties. Preserve correctness and W0 quickwins, bring W8's intended lair dormancy/ramp forward rather than tune damage/HP. The audit's `spawn_timer=-45` shortcut is invalid for actual5–8s intervals; use explicit75s session-relative threshold. Agent05 round `r2_opening_pressure` owns this narrow change.
- Renderer native acceptance: compact/full instanced unit scenes, temple/palace scene and compact legacy fallback all captured successfully and inspected; all four paused frame pairs have identical RGB and PNG bytes. Evidence `evidence/wk152_render/native_pixel_checks.json`; final arrowhead correction is included. This proves these fixtures, not full WK150 clipping elimination.
- Opening final paired ten-seed evidence (H8,Normal,180sim-sec): original mean/median deaths5.7/6.5, castle survival3/10, Warband clears3/10; final W0+ramp mean/median deaths5.0/5.0, castle survival9/10, clears9/10. Deaths improved in7 seeds, worsened in3; mean paired delta−0.7, SD2.21. Clear median46.97→53.52s; successful-set mean is not a matched comparison because many additional seeds now clear. No further tuning. Agent05 records `r2_opening_pressure`; W10's novice H0/2/4 matrix still required.
- HUD native captures inspected by owner and PM: `docs/screenshots/wk152_hud/native/speed_pause.png` and `castle_defeat.png`; manifest confirms hidden-menu pause, frozen simulation clock, one loss message and defeat pause. Focused150 + WK67 boundary10 passed. Minimal event-binding hook reviewed by03; recenter native fixture still iterating due uncontrolled wheel/key input during first capture.
- Tooling ready: Agent12 focused48 + scenario4 tests, guard and seeded profile pass. Source now propagates capture errors, validates seed/scenario resolution, protects only stress-fixture castle, and rejects frozen/paused/incomplete stress windows. `--stress-smoke` measures3min FAST/out/24heroes/24buildings/80enemies; EMA and raw-frame metrics remain labeled separately.
- Integrated review found/fixed two P2 regressions: path early-out valid ingress/remapped arrival (40 focused tests including WK67) and unseen critical quest notice expiry (four before-failing/after-passing cases plus14 focused checks). Both owners froze source afterward.
- Native protected live stress passed: 3-minute run, raw frame window60–180s p10=56.6 FPS/mean74.5; sampled EMA p10=68.3. Simulation advanced and remained unpaused. This run loaded code before the two tiny QA corrections; final quick QA covers those corrections.
- WK150 locked-resolution spot proof passed:20 PNGs/1200ticks/60sim-sec at1536×864. All105 Fervus candidate rows use a prefab. Nine geometric overlaps across four heroes remain for W2; these are not nine confirmed pixel clips and not a full400-shot zero-clipping audit.
- First integrated quick suite:2288 passed,5 existing skips,1 existing XPASS, one historical WK65 default-behavior expectation failed because its10.2s enemy count assumed immediate lair spawning. QA causal A/B reproduced the entire old13-enemy pin under test-local legacy opening and deterministic new1-enemy pin twice. PM authorized updating only the three affected expected enemy fields, preserving all other assertions and unchanged WK67 hash `b73961340cd681e5c5d04d2735fe7e302fc23167433d7f566905597d8d148ded`. Full quick rerun follows. Asset gate remains0 errors/46 existing warnings.
- Later rounds must record quantitative output and capture paths here or in owner logs; no estimated performance/dependency savings presented as measured.

- Final W0 integrated acceptance: quick QA exit0, 2289 passed / 5 existing skips / 1 existing XPASS, all15 stages and13 smoke profiles passed. Assets exit0, 0errors/46existingwarnings. All121 recorded source/asset hashes unchanged during final gate. Receipt: `evidence/wk152_integration/integration_result.json`. W0 accepted for W1 continuation; physical clipping and subjective audio taste remain explicitly outside this acceptance. Source archive: `evidence/wk152_integration/accepted_w0_source.zip`.
