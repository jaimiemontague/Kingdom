# WK160 / W8 — Threat and consequence preparation

Status: preparation only, no source release. W0 already shipped the75-second lair opening dormancy and ramp to six minutes; do not reimplement or silently retune them. W7 economy telemetry and final preceding-wave acceptance inform remaining pacing choices. Default AI only; no provider dependency or version/git action.

## Player result

Sessions have a readable opening, increasing pressure, distinct bosses and a useful ending. A lost kingdom offers Restart with a clean session, while victory and quest history explain what happened. Preserve bounded80-enemy presentation and the existing immutable replay baseline unless a later specific human decision says otherwise.

## Bounded owner sequence

1. Agent05 repairs Warchief rally re-arm against the actual cooldown and telegraph lifecycle. Use max3 uses, nearby limit6 and spawn cap3 from the roadmap; preserve W1 windup cancellation and same-layer targeting. Prove the second and third uses occur only after six seconds and no use/constructor/RNG consumption happens on a rejected or no-space spawn. Re-run the fixed10-seed H10/H8/H6 matrix and actual engagement/progress, not only death totals. Do not restore invalid movement or cross-layer damage to meet an old casualty characterization.
2. Agent05 clusters later table waves using existing deterministic placement. Agent03 coordinates soft crowd cap/timer scaling from60 to80 alive, preserving bosses/elites in overflow and schedule progress with a straggler. All spawn positions use current W2 live footprint legality and transactional no-space behavior. No freeze-then-burst, unbounded queue or timer draw from wall time.
3. Agent05 adds the planned late HP ramp beginning minute10, capped1.6, with damage unchanged; lair regrowth only below3 living, at least40tiles away, every240sim seconds, total cap5, visibly announced and bounty-targetable. Declare exact caps/timers before measuring the30-minute threat curve. Preserve opening difficulty and fixed cohort seeds. Any additional opening warning/trigger retune waits the W10 novice matrix.
4. Agent05 separates generic Bandit Warlord identity from named Rusk and gives Demon Overlord an actual announced slam with authoritative geometry/impact. Elite table-wave insertions fill the boss gap on the planned cadence. Agent08 renders boss HP/phases/tells and direction/countdown/attack pings; Agent09/14 reuse bounded VFX/audio event contracts. Native tests show real events and cancellation, not synthetic graphics alone.
5. Agent03/08 implement one GameOutcome latch and Restart through the existing WK151 reset contract. Defeat and optional scenario victory show actual survived time, hero losses, bosses slain and gold. Record quest Chronicle completion/failure history and bounded20 gravestones. Restart must clear old outcome, entity/event sequence, pending UI/AI callbacks, VFX/ghosts, counters and selected references while creating one new seeded session; pause, audio and camera should have intentional new-session defaults. Exercise actual UI Restart after loss and victory.
6. Hero class milestones at3/5/8/10 remain stretch after core pacing/outcome gates. Any perk is combat-gated; explore XP can level a canonical hero, so verify actual replay rather than assuming all leveling is inert. Titles must reflect actual earned perks, never fictitious progression.

## Measurements and gates

Agent11 declares fixed threat-curve and realistic default-AI workload inputs before changes. Record living enemy counts by source, wave/lair spawn attempts, queues, damage, hero movement/deaths, castle HP, boss uses and economy at actual sim time. Compare accepted predecessor source on the same inputs and retain all failed attempts. Product02 reviews pacing/meaningful consequences separately from technical determinism.

Carry W2's actual pressure risks rather than treating legal movement as a safety gain: the R34 fixed full-opening cohort has52 building losses versus W1's34, seed41 ends at57castleHP after seven hero deaths, and seed67 loses its castle155346ms after a surviving ranger personally clears the original wave. Product accepted the corrected engagement with those risks disclosed (`evidence/wk154_balance_review/final_r34/review.md`). Earlier defeat censors later casualties; seven versus eight deaths is not demonstrated survival improvement. These cases inform the already-planned pacing review, not an instruction to tune toward a casualty quota or restore invalid paths.

Native captures must cover direction alert, each boss tell/impact/cancel, low-castle warning, outcome modal, Chronicle and clean Restart. Use pygame for UI-only layout and actual Ursina for world/reset evidence; inspect and iterate. Verify raw FAST maximum-zoom80-enemy performance with no simultaneous heavy jobs. Full quickQA, relevant assets and canonical replay remain mandatory. Correct docs/scenarios.md only for actual shipped outcome behavior through the responsible documentation owner.

At dispatch use exact standard AGENTS.md owner prompts, disjoint files and own logs. No mutation is released by this document.

```powershell
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
.\.venv\Scripts\python.exe tools/validate_assets.py --report # assets/manifests only
.\.venv\Scripts\python.exe -m pytest tests/test_wk67_ai_boundary.py -q
```
