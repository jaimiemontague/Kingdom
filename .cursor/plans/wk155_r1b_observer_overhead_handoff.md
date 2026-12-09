# WK155 R1b — Bound observer overhead and retain progress

Task: Complete the same fixed M2 neutrality comparison without profiling its independent read-only serializer.

Scope:
- In scope: suspend MotionObserver profiling only around the QA sink between complete game updates; restore it in finally; bounded flushed progress/fault/partial evidence and fail-fast coverage handling.
- Out of scope: game changes, fewer snapshots or steps, relaxed coverage/equality, new fixture/cohort, native camera edits during this pair, general profiling infrastructure.

Files you MAY edit:
- Agent12: `tools/probe_motion_quality.py`, own validation wrappers/evidence and log.
- Agent11: `tests/test_wk155_motion_observer.py`, own evidence/log; a minimal read-only fault-status accessor in `tools/motion_quality_state.py` only if actually needed and explicitly coordinated.

Files you MUST NOT edit:
- Game/AI/config/assets, other tools/tests, state-contract semantics, historical attempts, other logs, PM hub or version/Git metadata.

Acceptance:
- Preserve observed-v1 exit124/1200.0476s and source-drift[] receipt. No control ran, no partial result exists and no completed-step count can be claimed. Process closure was verified.
- Full GameEngine.update and final event flush remain profiled. Only the reviewed read-only QA serialization is outside MotionObserver's profiler. Restore the exact callback on success/error; retain existing refusal of an incompatible prior profiler.
- Every initial/1200 completed50ms state, event, RNG, cache and identity comparison remains exact. No sampling reduction or state normalization to fit a timeout.
- Progress/failure output is bounded, flushed and distinguishes last reported actual progress from unknown work after an interrupted report. Stop on the first coverage fault; do not compute an invalid remainder. Preserve the first fault and partial diagnostic, without calling it a valid comparison.
- Focused tests demonstrate the update/flush/sink boundaries, exception restoration and fault handling. Fresh four-step observed/control integration must agree exactly under frozen new pins; report actual wall time/output.
- Root releases the same1200-step seed3 pair only after that readiness report and refreshed approval/manifest. No automatic full retry, new cohort or GPU job is released by this handoff. Accepted W2's373 runtime entries remain exact.

Commands (from repo root, PowerShell):
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_wk155_motion_observer.py tests/test_wk67_ai_boundary.py -q
```
The exact four-step CLI comes from the implemented frozen harness. Root schedules the final integrated quick gate with the combined W3 candidate.

Report back with:
- Minimal source/AST diff and unchanged QA state semantics
- Focused and four-step commands/exits/timings/pins
- Own validated `wk155_smooth_motion/r1b_observer_overhead` log
- Full-pair readiness, preserved failures and remaining risks

Send order:12 (high intelligence) tool fix;11 (high intelligence) independent boundary/equality checks, one headless lane. Local Codex fallback; no SDK receipt.
