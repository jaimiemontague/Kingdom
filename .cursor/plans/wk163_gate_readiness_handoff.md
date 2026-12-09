# WK163 R1 — Gate readiness on DESKTOP-JS0N089 (Agent 11, QA/Test Engineering)

Sprint `wk163_resume_gate_readiness`, round `r1_noise_importorskip_full_gate`. Campaign: `.cursor/plans/kingdom2_expansion.plan.md` (P0).

Task: Make the canonical QA gate runnable on Jaimie's current machine, where Windows Application Control blocks the `noise` C-extension DLL.

Context/repro: `.venv\Scripts\python.exe tools/qa_smoke.py --quick` → pytest collection ERROR: `tests/test_wk155_underground_noise.py:11: import noise` → `ImportError: DLL load failed while importing _perlin: An Application Control policy has blocked this file.` → the whole 3,209-test suite aborts (rc=2) before running one test. The game itself import-guards `noise` (worldgen/underground); only this test module imports it unguarded.

Scope:
- In scope: guard the module with the standard pattern (`noise = pytest.importorskip("noise", reason=...)` at module level, replacing the bare import; keep every test and assertion intact so the module still runs fully on machines where `noise` loads). Add one short comment naming the machine condition (App Control DLL block) so the skip is diagnosable in `-rs` output.
- Out of scope: any production code, any other test, the pure-Python noise parity port (that is wave wk157/WD-D3), App Control policy changes, dependency changes.

Files you MAY edit:
- tests/test_wk155_underground_noise.py
- .cursor/plans/agent_logs/agent_11_QA_TestEngineering_Lead.json (your log)

Files you MUST NOT edit:
- game/**, ai/**, tools/**, assets/**, config.py, main.py, requirements.txt, other tests, other logs, PM hub, README.md, CHANGELOG.md.

Acceptance:
- On this machine: the module collects and reports SKIPPED (shown under `-rs`), and a full-suite collection no longer errors.
- Evidence that the guard is conditional, not a blanket skip (the importorskip pattern itself).
- Focused proof: `.venv\Scripts\python.exe -m pytest tests/test_wk155_underground_noise.py -rs -q` exits 0 with skips; then `.venv\Scripts\python.exe -m pytest tests --collect-only -q` exits 0.
- Do NOT run the full qa_smoke gate yourself — the PM serializes the integrated gate right after your report.

Commands (repo root, PowerShell):
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_wk155_underground_noise.py -rs -q
.\.venv\Scripts\python.exe -m pytest tests --collect-only -q
python -m json.tool .cursor/plans/agent_logs/agent_11_QA_TestEngineering_Lead.json
```

Report back with: files touched; commands + exit codes; log entry written at `sprints["wk163_resume_gate_readiness"].rounds["r1_noise_importorskip_full_gate"]` (status/what_i_changed/commands_run/evidence/blockers/follow_ups; note "local fallback / no SDK receipt"); follow-ups (expect: recommend WD-D3 parity port as the durable fix). DO NOT COMMIT.
