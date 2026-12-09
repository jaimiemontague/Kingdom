# WK155 R1 — Promote and validate the finite movement harness

Task: Make the reviewed W3 movement and native-capture measurements runnable against accepted W2 before changing game behavior.

Scope:
- In scope: complete the existing bounded drafts, validate actual fixtures and independent observer neutrality, and prepare exact baseline commands/manifests. Protocol: `evidence/wk155_measurement_preparation/protocol.md`.
- Out of scope: simulation/renderer/UI behavior, DTO additions, balance, stride/radius final tuning, provider work, version/Git actions, expanded cohorts or a general telemetry/serialization framework.

Files you MAY edit:
- Agent12: `tools/probe_motion_quality.py`, `tools/capture_motion_quality.py`; own log and `evidence/wk155_measurement/**`.
- Agent11: `tools/motion_quality_state.py`, `tools/motion_quality_state_contract.json` (explicit narrow QA-tool assignment coordinated/reviewed by12); focused `tests/test_wk155_motion_observer.py`; own log and `evidence/wk155_qa/**`.
- Both consult03/05/09/15 for existing contracts. No other production changes are released.

Files you MUST NOT edit:
- `game/**`, `ai/**`, config/main, assets, other tests/tools, fixed replay, accepted archives, historical outputs, other logs, PM hub, release metadata.

Acceptance:
- Accepted W2 source is `evidence/wk154_qa/accepted_w2_source.zip`, SHA76bc6586b2635c03795f9eed87967074c29c2c5bb26dbbb164d40ee22a1387e2. Acceptance/provenance: `accepted_w2_validation.json`. Verify all373 runtime entries remain unchanged.
- Promote only the finite measurement code from the reviewed drafts. Resolve actual API/constructor/geometry contracts through short fixture validation. Preserve real producer goals, no prewarming queries, no refill, actual positive sim-time and all missing exposure/censoring. Guard-home failure remains a before result. Do not repair gameplay while setting up its baseline.
- QA validates independent exact state/event/RNG coverage and rational swept-geometry controls. Certify only actually reviewed sections; unknown fields or incomplete transfers block own-motion acceptance. Full initial plus1200-step seed3 observed/unobserved trace equality is required before accepting the observer. No observer-derived metrics can serve as its oracle. Keep the declared output/runtime bounds; static preparation is not proof of runtime success.
- Both native backends use actual resolver/clock/anchor/framebuffer results;480 actual50ms updates, no extra renderFrames, source-bound actor/camera/action manifest, maximum108PNGs/run and explicit missing slots. The unchanged fixture's native layer-transition gap is accepted; R0 controlled layer reset remains required. Do not add a dungeon to manufacture coverage.
- Runtime release now covers only bounded constructor/fixture/control validation and the declared first-M2 neutrality pair after coverage is reviewed. Agent12 coordinates one runtime lane, records every command/exit and requests root scheduling for GPU use. No full before batch until the repaired fixture/observer and manifest are frozen and QA reports readiness. Root then releases the already-declared M1/M2/M3/R0/R1 baseline, with no new workload.
- New harness source may accompany a complete baseline archive, provided every accepted W2 behavior entry remains exact and harness files are separately pinned. No historical/current module hybrid or unpinned fallback import.
- After valid baseline, root/owners lock thresholds, strides/radii and separation denominator before W3 behavior or after measurements. Existing15 body/stride candidates are at `wk155_art_preparation/motion_measures/review.md`; no final lock has occurred.

Commands (from repo root, PowerShell):
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_wk155_motion_observer.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_wk67_ai_boundary.py -q
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
```
Root schedules the complete integrated quick gate after the final combined W3 candidate; component handoffs remain ready-for-QA, not accepted W3 completion. Exact new CLI commands must come from the implemented tools and frozen manifest, not invented flags in this prompt. Asset validation remains required if a later authorized asset change occurs; none is released here.

Report back with:
- Files touched, before/current source/fixture/harness pins
- Actual commands, exit codes, time/output/coverage and failures preserved
- Own validated log entry `wk155_smooth_motion/r1_measurement_validation`
- Concrete baseline launch commands and unresolved blockers/risks

Send order:12 (high intelligence) promotes the two tools;11 (high intelligence) independently validates state/geometry/neutrality with the scoped QA adapter; owners consult on concrete seams only. Local Codex fallback has no SDK receipt. Default AI remains in use.
