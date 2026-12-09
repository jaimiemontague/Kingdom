# WK154 R35 — Deterministic POI preview construction

Task: Preserve the transactional POI birth preview while satisfying the mandatory static determinism gate.

Scope:
- In scope: the local preview RNG construction introduced by R32; exact state cloning, focused equivalence and gate evidence.
- Out of scope: any POI placement, retry, ordering, balance, RNG policy, replay or renderer change; suppressing the guard or concealing a constructor through an alias.

Files you MAY edit:
- Agent03: `game/sim_engine.py`; a minimal explicit helper in `game/sim/determinism.py` only if necessary; meaningful focused tests; own log and `evidence/wk154_engine/r35_rng_clone/**`.
- Agent11: own evidence wrappers/manifests and log under plans. Coordinate the source freeze with03.

Files you MUST NOT edit:
- Other production, guard rules, historical evidence, fixed replay, other agent logs, PM hub, release metadata.

Acceptance:
- Actual final R34 quick gate failed at its first static stage: `sim_engine.py:444:18`, direct `random.Random(0)` in simulation. No pytest/profile result was produced by that attempted gate. Preserve that receipt.
- Use an explicit deterministic state-clone/preview mechanism with no additional draws, global RNG or premature mutation of the committed source RNG. Preserve legal-batch coordinates, IDs, stats, order, event timing and failed/pending transaction semantics.
- Owner proves exact before/after preview outputs and source-state preservation, runs the existing focused POI regressions, canonical replay and static guard. No fixture/seed exception or threshold relaxation.
- QA independently binds the minimal source delta and assesses reuse of R34 affected correctness/performance and R33 native evidence. Reuse requires an explicit semantic/dependency proof; do not fabricate a new capture/run receipt. Preserve every failed/raw output.
- Fresh full quick gate on corrected frozen source must pass before W2 acceptance. Root serializes it. Broad gameplay/physical/native repetitions require a relevant changed dependency or unresolved concern.

Commands (from repo root, PowerShell):
```powershell
.\.venv\Scripts\python.exe tools/determinism_guard.py
.\.venv\Scripts\python.exe -m pytest tests/test_wk67_ai_boundary.py -q
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
.\.venv\Scripts\python.exe tools/validate_assets.py --report
```
The integrated quick/assets command is root-run after the source freeze; do not overlap heavy runtime jobs.

Report back with:
- Files touched and exact before/after hashes
- Commands run and exit codes, equivalence evidence and remaining limitations
- Own validated agent log entry `wk154_clipping/r35_rng_clone`
- Any follow-ups or risks; local Codex fallback has no SDK receipt

Send order:03 (high intelligence) fixes the owned construction;11 (high intelligence) reviews provenance/reuse and prepares the fresh gate; root runs it and makes acceptance decisions. Product R34 review remains valid only to the extent established by the explicit equivalence proof.
