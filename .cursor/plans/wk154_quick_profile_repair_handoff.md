# WK154 R30 — Restore the observation harness contract

Full r28 pytest passes 3,008 tests with five historical skips and one H6 xfail; assets pass. The quick gate stops at its 0.1x observation profile, so it remains red. The failed run and source fence are retained under `evidence/wk154_qa/final_r28/quick_early`.

## Causal ticket: observation loop services and scripted clock

Owner11, with03 physical/clock and06 AI review. The exact profile is `observe_sync.py --seconds 120.0 --heroes 10 --seed 3 --log-every 240 --qa --bounty --speed-multiplier 0.1`: 7,200 updates and12 simulated seconds, final live stamp11,998ms.

Actual: the standalone loop never resets the shared per-frame planning budget. It saturates at8 plans/86 expansions and returns71,903 deferred requests. Scripted castle damage repeats every180 updates: every300 simulated ms at0.1x, beginning before bounty selection's2,500ms cooldown. All79,200 hero decisions run castle defense; neither bounty selection nor the new ambient reflex runs. Initial near Goblin is legal and dies at3,885ms; the injected attacker dies at4,006ms. Heroes then pursue the actual live far Goblin under continuing artificial castle urgency. No new AI policy defect was demonstrated.

Complete accepted W1 passes the same assertion through an incidental proximity claim despite zero bounty selections. The current budget-only counterfactual does likewise. Cadence-only yields two actual bounty selections but retains63,847 deferred paths. Both corrections yield two selections, one claim,7,200 resets and one deferred path. All comparisons preserve the seed,12 simulated seconds and actor layout.

Expected: the standalone harness supplies the same bounded per-frame planning service as the real game, and its scripted3-second damage cadence uses simulation time at every speed. Normal1x event timing, caps, scenario actors, duration and all QA assertions remain intact.

## Standard handoff

Task: Make the speed-scaled observation harness exercise real bounty behavior with valid frame services and timing.

Scope:
- In scope: exactly the existing-budget reset once per active step and simulation-time scripted castle-damage cadence; evidence and scoped regression checks.
- Out of scope: AI policy, combat tuning, gate/threshold relaxation, longer warm-up, changed seeds, new actor layout algorithms, full engine rewrite, provider or Git/version actions.

Files you MAY edit:
- Agent11: `tools/observe_sync.py`, scoped evidence and own log.
- Evidence-only runners may enumerate the unchanged quick gate's13 declared observation profiles.

Files you MUST NOT edit:
- Production game/AI, `tools/qa_smoke.py`, existing test expectations, other agent logs, PM hub or historical evidence.

Acceptance:
- Exact0.1x live-tool scenario has actual bounty selection and claim, bounded replenished planning, unchanged duration/population/assertions.
- Normal1x scripted damage times match the preimage; every speed uses the same3-second simulated cadence.
- All13 unchanged observation profiles pass before the next full gate. Mandatory full quick QA remains required on the final revision.
-03 reviews the two seams and06 confirms task-policy conclusions. Preserve failed and counterfactual receipts; no incidental claim is presented as proof of bounty acquisition.

Commands (from repo root, PowerShell):
```powershell
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
.\.venv\Scripts\python.exe tools/validate_assets.py --report
```

Report back with:
- Files touched
- Commands run + exit codes
- Agent log path + sprint/round entry written
- Any follow-ups / risks

Send order:11(high) implementation and exact profiles;03(high) narrow contract review;06(high) read-only policy consult, already complete. Local Codex fallback; no SDK receipt.

## Separate bounded follow-ups

The observer directly creates an exposed peasant at the castle center and a tester/attacker pair inside an unbuilt marketplace. These are fixture births, not proof that production spawning remains broken. Independent nearest-point repairs can break the pair's original48px interaction geometry, so new joint placement is deferred to a separate parallel-QA ticket. Preserve and disclose the current layout during this causal harness repair; it is not general physical acceptance evidence. The real W2 physical soaks and native captures remain required.

06 also records the pre-existing global-enemy choice under recent castle damage as a separate behavior-review ticket. No production priority or target-policy change is authorized by this harness failure.
