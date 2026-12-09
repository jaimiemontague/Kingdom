# WK155 R1h — Install the reviewed deterministic floor correction

Task: Make world creation use the reviewed safe underground floor-noise call while preserving surface terrain and simulation behavior.

Scope:
- In scope: install exactly the reviewed `game/underground.py` candidate, focused regressions and an explicitly named corrected pre-motion reference.
- Out of scope: surface generation/layout/RNG changes, native-noise replacement, SDK work, renderer restoration, motion changes, replay rebaseline or release/Git actions.

Files you MAY edit:
- Agent03: `game/underground.py` only in production; meaningful focused `tests/test_wk155_underground_noise.py`; own log and `evidence/wk155_engine_preparation/noise_install/**`.
- Agent11: independent evidence/coverage approval under `evidence/wk155_qa/noise_install/**`; no additional production changes.
- Agent12: reference/archive/manifests under `evidence/wk155_measurement/**` after03 freeze, coordinated with11. Probe/capture tools remain unchanged at this step.

Files you MUST NOT edit:
- Other game/AI/config/tools/assets/dependencies, frozen schema logic or prior evidence, accepted W2 archive, other logs, PM hub or version metadata.

Acceptance:
- Install exact reviewed candidate SHA`fe110fe842b293e1cdec6338a1a1b9ef2da0d8678826974d8908506390f02298`, after verifying unchanged expected preimage. Preserve all other372 accepted runtime files. Independent candidate PASS: `wk155_qa/noise_candidate_review/review.md`.
- The installed native function remains in use at base0 with stable bounded SHA256 coordinate offsets. Keep frequency/octaves/amplitude, fallback, tile layout, doors/entries and RNG states. No noise port or guessed modulus.
- Underground floor-height values intentionally acquire a stable reference. This is a documented correction to undefined/nonrepeatable native behavior, not byte parity with old floors or permission to change surface terrain. All old artifacts remain immutable.
- Run existing underground tests, focused meaningful deterministic/seed/bounds/fallback regressions and the exact accepted WK67 check. Candidate18 native/24producer evidence may be reused only after installed bytes match exactly. Preserve actual surface raw/oracle equality evidence; the unrelated552a reference must not be claimed as verified.
- Source09 confirms the only floor reader is dormant, so this installation changes world-creation reliability/data, not an active visible feature. No GPU preview or renderer restoration is required here; upcoming visible W3 animation still requires real captures.
- Freeze the installed file/tests and report exact hashes/results. Component is ready for final W3 integration QA, not a new release. Root runs full quick on the final combined W3 candidate before completion.
- Build a NEW explicitly labelled `W2 plus deterministic-floor pre-motion reference`, preserving the original accepted W2 source. Verify372 unchanged entries and the single reviewed exception. Rebind schema/source approval with explicit R1g/R1h proof; do not silently relabel it accepted W2.
- Before another full comparison, root must release matching zero-update direct-entry initial checks on the new reference. No full1200 pair, GPU, baseline batch or motion behavior is released by this installation prompt.

Commands (from repo root, PowerShell):
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_underground.py tests/test_wk155_underground_noise.py tests/test_wk67_ai_boundary.py -q
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
```
Root schedules the complete quick command with the final integrated W3 candidate. No asset files change, so a new asset gate is not required for this isolated installation.

Report back with:
- Installed source/test hashes and minimal diff
- Focused commands/exits and exact surface/layout/RNG/replay evidence
- Own validated `wk155_smooth_motion/r1h_noise_install` log
- New reference/provenance inputs and remaining risks

Send order:03 (high intelligence) installs and freezes;11 (high intelligence) verifies source/approval;12 (high intelligence) prepares the explicit corrected reference. Broad game-improvement authorization covers this local reliability correction; no version change or new underworld rendering is approved. Local Codex fallback; no SDK receipt.
