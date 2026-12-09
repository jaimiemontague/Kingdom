# WK154 R36 — Apply approved test policy and isolate UI capture artifacts

Task: Complete the unchanged production candidate's full gate by aligning one test with the prior R28 product decision and making UI screenshot outputs writable without touching historical PNGs.

Scope:
- In scope: only the original-five H8 minimum already retired by PM before R30; screenshot destination isolation for the WK142 rescue UI tests.
- Out of scope: new balance waivers, a replacement casualty floor, production changes, weakened UI/render assertions, retrying away failures or altering old screenshots.

Files you MAY edit:
- Agent11: `tests/test_wk137_initial_wave_balance.py`, `tests/test_wk142_rescue_ui.py`, own log, and scoped evidence/wrappers under `.cursor/plans/evidence/wk154_qa/r36_gate_fixture/**` and a fresh final-R36 gate directory.

Files you MUST NOT edit:
- Production, other tests/criteria, guard rules, replay, historical outputs/PNGs, other logs, PM hub, release metadata.

Acceptance:
- Preserve the R35 complete failed gate: static passes; pytest3failed/3119passed/5skipped/1xfailed in627.08s; assets0errors/46warnings; profiles not executed.
- H8 test must implement the existing R28 decision: remove only minimum4, retain upper6 and all clear/win checks. H10 band and every other assertion remain unchanged. Update the stale explanation so it no longer asks for a death quota. This applies prior authorization, not a post-result threshold decision.
- Diagnose the two `pygame.image.save` failures non-destructively. Use an isolated writable per-run screenshot destination through the minimal test fixture/helper; retain filenames, save/existence checks and every content/layout assertion. Preserve existing historical images. Do not add blanket catches or mark tests skipped.
- Record hashes/diff and assertion preservation. Run affected tests and inspect newly saved UI PNGs; these are test-output changes, not a visible product change.
- Freeze the two test-only edits. QA binds unchanged production and explicitly reuses prior correctness/native/performance evidence. Prepare a fresh complete quick/assets run; root runs it, with all scenario profiles required. Preserve every prior failure.

Commands (from repo root, PowerShell):
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_wk137_initial_wave_balance.py tests/test_wk142_rescue_ui.py -q
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
.\.venv\Scripts\python.exe tools/validate_assets.py --report
```
The full integrated command is serialized by root after the focused freeze.

Report back with:
- Files touched, exact policy/assertion and destination diff
- Commands/exit codes and screenshot diagnosis/inspection evidence
- Own validated `wk154_clipping/r36_gate_fixture` log entry
- Fresh manifest/launch command, reused evidence lineage and risks

Send order:11 (high intelligence), then root integrated gate. Local Codex fallback; no SDK receipt exists.
