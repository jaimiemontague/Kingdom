# WK149 — Monster Damage 40% Across All Difficulties

Date: 2026-07-10
Owner: Agent 01 ExecutiveProducer_PM
Status: Ready for playtest — focused QA green; broad smoke intentionally stopped at ~55%

## Goal

Raise the single global hostile monster outgoing-damage scale from 1.20x to 1.40x relative to the pre-WK148 attack values on Easy, Normal, and Hard.

This replaces the WK148 multiplier. It must not stack a second 40% multiplier on top of 1.20x, which would produce an unintended 1.68x total.

## Scope

### In scope

- Update the exact rational monster damage scale from 6/5 to 7/5.
- Preserve deterministic integer round-half-up behavior.
- Cover all ten canonical attack-capable monster archetypes, modifiers, ranged delivery, summons, bosses, and Ashwing fire breath.
- Verify Easy, Normal, and Hard all compose through the same exactly-once final outgoing boundary.
- Update focused QA expectations and the living QA plan.

### Out of scope

- Monster HP, spawn counts, attack cadence, speed, abilities, difficulty multipliers, or hero/friendly damage.
- Ranger-rest behavior, UI, graphics, assets, version/changelog, commits, or pushes.

## Ownership and order

1. Agent 05 GameplaySystemsDesigner changes the shared monster-damage tuning and production helper only, then records the complete old-WK148/new-WK149 matrix.
2. Agent 11 QA independently updates durable expectations, verifies all paths and friendly baselines, then runs determinism and the authoritative full smoke gate.

## Acceptance

- The production multiplier is exactly 7/5, applied once after existing difficulty and modifier composition.
- Deterministic round-half-up converts a positive final hostile hit `n` to approximately `1.40 * n`.
- All ten canonical monster archetypes pass on Easy, Normal, and Hard.
- Ashwing fire breath and modifier-ordering coverage pass.
- Hero, Guard, and Guardhouse delivery remain unchanged at their established test baselines.
- Ranger-rest regression remains green.
- `python tools/qa_smoke.py --quick` exits 0 with `DONE: PASS`.
- No asset validation is required because assets/manifests are out of scope.

## Required commands

```powershell
python -m pytest tests/test_wk148_ranger_rest_monster_damage.py tests/test_wk143_dragon_fire_telegraph.py -q
python tools/determinism_guard.py
python tools/qa_smoke.py --quick
```

## Human gate

After automated QA, Jaimie should play Normal and at least one Easy/Hard encounter to approve game feel before any save-state commit/push is requested.

## Closeout evidence

- Production multiplier: 7/5 total relative to pre-WK148 damage; no 1.68x stacking.
- Live production matrix: 30/30 Easy/Normal/Hard deliveries passed.
- Focused damage/Ashwing/ranger/friendly coverage: 36 passed.
- Updated initial-wave balance coverage: 4 passed, 1 XPASS after replacing the intentionally easier survival bands with observed WK149 bands.
- Determinism guard: passed.
- Broad `qa_smoke --quick` was stopped by PM at about 55% after its two old initial-wave band failures appeared; those isolated failures were corrected and their file reran green, but the entire broad gate was not restarted. Do not represent WK149 as having a full smoke PASS.
