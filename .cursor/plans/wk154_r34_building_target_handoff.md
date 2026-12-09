# WK154 R34 — Reach the castle exterior

R33 correctness jobs all completed exit0 with689 pinned files unchanged. Physical review found zero temple, terrain or non-exempt footprint episodes across both35-minute runs. Native review covers all400 images and60 dynamic full-resolution originals with no confirmed remaining clipping defect. Product pressure is acceptable with the increased full-opening losses and late seed67 wipe disclosed; one remaining legal-anchor wait has a concrete cause.

## Ticket

Spider e136 in full-opening H8 seed67 remains legally positioned but repeatedly aims at castle center(4016,4016), tile(125,125), during177548–183566ms. Castle exposes compatibility x/y aliases, so ordinary Enemy.update misclassifies it as a moving unit and clears its legal perimeter approach. All eight strict planner attempts reject that blocked endpoint before expansion; the wrapper then performs1024 recovery expansions. Shared budget is available. Four captured topologies each contain a strict64-tile route to exterior(127,127).

Agent03's exact frozen replay reached the original183600ms, exited0 in52.749s and reproduced every retained serialized array. Evidence and exact owner ticket are under `.cursor/plans/evidence/wk154_engine/final_r33_finite_health/`. No extra seed or extended observation was used.

Task: Let ordinary enemies approach and attack a building at its legal exterior even when it exposes x/y aliases.

Scope:
- In scope: consistent real footprint classification before the moving-unit branch; existing legal approach selection and building windup range point; minimal current-geometry/lifecycle validation of the newly active cached approach.
- Out of scope: balance, damage, timing, target preference, ranged policy, path caps, hero smoothing, providers, replay expectation, graphics and Git/version actions.

Files you MAY edit:
- Agent05: `game/entities/enemy.py`, narrow focused tests and tracked captured geometry fixtures, own evidence/log.
- Additional owned helper changes require a concrete proposal first.

Files you MUST NOT edit:
- Other production, engine, graphics, tools, assets, config, PM hub, other owner logs and historical evidence.

Acceptance:
- Real captured Spider fails before and reaches the actual castle and lands a legal timed hit after; every movement segment and corner remains legal.
- Moving units, ranged behavior, original complete routes, partial-route cleanup, timers and budgets retain their existing contracts.
- Added obstruction, target footprint/world/layer/relocation changes cannot preserve a stale cached approach.
- Canonical replay remains41502108308bff1fb5b32c16738f9e6e8b688f9c6e31cb503502718d87374907.
- Agent03 independently reviews the frozen diff; QA11 consolidates the final freeze and required checks.

Commands (from repo root, PowerShell):
```powershell
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
.\.venv\Scripts\python.exe tools/validate_assets.py --report # only if assets/manifests changed
.\.venv\Scripts\python.exe -m pytest tests/test_wk67_ai_boundary.py -q
```

PM centrally serializes broad gates after the frozen repair. No quiet performance or full quick run has started on R33 because this repair changes the source. Repeat the affected fixed gameplay/physical checks on the final source; reuse R33 native evidence only after explicit dependency/zero-enemy proof. Do not rerun400 images merely because an irrelevant enemy-only file changed. Existing W1 controls remain immutable and reusable. No source edit or casualty retune is authorized by a failed measurement alone.

Report back with:
- Files touched
- Commands run and exit codes
- Agent log path and sprint/round entry written
- Source-bound evidence, follow-ups and risks

Send order:05 implementation and focused proof;03 independent architecture/geometry review;11 final freeze/gates;02 product and03 physical readback. Local Codex fallback; no SDK receipt.
