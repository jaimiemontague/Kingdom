# Evaluation implementation and verification

Sprint: `evaluation_polish_20261024`. Work remains local and uncommitted. This report records the implemented evaluation recommendations; the original evaluation remains historical evidence.

## Implemented changes

| Area | Result |
|---|---|
| QA isolation | Child simulations pin a small deterministic seed; fake-provider tests need no real credentials; external-path tests no longer depend on where TEMP points. Assertions remain intact. |
| Windows setup | NumPy is declared; a non-destructive bootstrap checks prerequisites and the existing environment; an optional evaluated dependency snapshot and PowerShell setup guide record the working setup. |
| Chat and input | Chat-panel clicks preserve selection/focus; Ursina's printable-text callback reaches existing Unicode input without duplicate delivery; a HUD fingerprint byte-stride defect is corrected so drafts refresh while typing. |
| HUD and guidance | Authoritative prices, clearer controls, honest activity/intent wording, readable quest objective/hero/reward layout, and compact chat space. |
| 3D readability and capture | Duplicate status is hidden by default; selected/threat labels get bounded overlap priority; F12 saves and returns an existing PNG on Windows. |
| Approved bounty flow | Button or B arms placement; the next valid map click spends 25 gold once. Escape cancels free. HUD clicks cannot spend. Existing modifier reward tiers remain. |

## Live acceptance

The final native Ursina run used the mock provider, one-hero test fixture, and normal presentation settings with input diagnostics disabled. Chat was tested while simulation speed was paused; targeted tests also cover running input paths.

- Unpinned input accepts ordinary letter keys, displays the draft before Enter, and visually updates on Backspace. Clicking the field preserves Gareth's selection.
- Enter submits and displays the mock reply. The same draft-and-reply behavior passed after pinning Gareth.
- Bounty arm, instruction click, and Escape cancellation kept gold at 2,100. A valid map click at tile (131, 129) placed one marker and reduced gold exactly once to 2,075. A second map click left 2,075.
- Keyboard reward variants are covered by regression tests. The Windows automation's printable-key injection did not produce physical shortcut events, so that attempt is not counted as native shortcut coverage.
- F12 saved a real PNG. The earlier native quest scenario confirmed the expanded ledger in 3D.

Evidence:

- `.cursor/plans/evidence/evaluation_polish_20261024/live_unpinned_draft_verified.png`
- `.cursor/plans/evidence/evaluation_polish_20261024/live_unpinned_reply_verified.png`
- `.cursor/plans/evidence/evaluation_polish_20261024/live_pinned_draft_verified.png`
- `.cursor/plans/evidence/evaluation_polish_20261024/live_pinned_reply_verified.png`
- `docs/screenshots/evaluation_polish_20261024/final_live/ursina_20261024_231731_424.png`
- `docs/screenshots/evaluation_polish_3d_quest/active_ledger_20261024_225541_603.png`
- UI owner fixtures at 1920x1080 and 1024x576 under `docs/screenshots/evaluation_polish_agent08/`.

## Final QA

Full pytest passed on the final test state: **2,156 passed, five existing skips, one existing non-strict XPASS**, no failures, in 454.48 seconds. **All 13 smoke profiles passed**, including 11 direct-prompt integration tests. All 15 wrapper stages exited 0; total gate time 486.08 seconds. The determinism guard passed. Asset validation: **0 errors / 46 existing warnings**. Pip check: **no broken requirements**.

The first final-gate attempt exposed one stale inventory test stub. Agent11 replaced that stub with real InputHandler; the Escape-closes-inventory assertion is unchanged. All 31 focused inventory/bounty checks passed, followed by the successful full pytest rerun. No production change was needed for this fixture issue.

Final gate log: `tmp/evaluation_polish_final_qa_retry_20261024.log`.

## Scope and limits

No version bump, gameplay rebalance, density cut, save/load work, new campaign content, commit or push was authorized or performed. Mock chat verifies input/delivery/presentation; it does not assess a paid LLM service. Setup was verified against this installed Windows environment, not reconstructed on a fresh machine. Existing content-fallback warnings and long-session performance remain separate from this focused pass.


The five unchanged skips are one WK118 stub-shape fixture and four WK64 no-hero fixtures. The unchanged non-strict XPASS is the H6 initial-wave difficulty-band expectation; no balance changes were made to alter it. Asset warnings are existing content/fallback diagnostics, not new validation failures.


## Short performance verification

Both serial 2.5-minute Mythos checks exited 0 and explicitly passed the hard gate (every sampled FPS EMA row above 30) and soft p10 gate. Each used fast speed and the 24-live-hero/80-enemy fixture. The measurement window was minute 1 through 2.5, with three scheduled screenshots.

| Check | PNG size | Sample rows | Average FPS EMA | p10 | Minimum FPS EMA |
|---|---:|---:|---:|---:|---:|
| Full zoom-out | 2560x1421 |45|80.8|72.2|70.4|
| Normal zoom, labels visible |2560x1440|44|57.6|53.0|50.3|

The earlier zoom-out baseline averaged 74.9 sampled FPS EMA with minimum 57.5. The new run shows no obvious short-run regression, but the small resolution difference (baseline 2560x1440), population turnover and single-run variability prevent a controlled speedup claim. Normal zoom has no pre-change baseline and is reported as an absolute acceptance check.

Whole-run frame probes: zoom-out average 78.8 FPS, p10 42.7; normal-zoom average 58.0 FPS, p10 33.4. Both contain roughly 4-second startup outliers; scheduled capture spikes were about 115-136ms zoomed out and 258-276ms at normal zoom. Sampled EMA minima do not establish that every frame stays above 30 FPS. HUD upload averaged 0.650 ms and 0.694 ms respectively; no unconditional full-window upload was introduced.

Screenshots inspected: zoom-out `shot_m01_00.png` confirms far-zoom label culling; normal-zoom `shot_m01_30.png` shows crowded heroes and nearby threats with bounded name labels, no duplicate giant status. Ordinary selected-hero brackets and truthful activity text were verified in the native chat run.

Performance evidence:

- `tmp/evaluation_polish_compare_runner_20261024.log` and `tmp/mythos/soak_out_fast_maximized_evaluation_polish_compare_20261024.csv`
- `tmp/evaluation_polish_labels_runner_20261024.log` and `tmp/mythos/soak_normal_fast_maximized_evaluation_polish_labels_20261024.csv`
- `docs/screenshots/mythos_soak/out_fast_maximized_evaluation_polish_compare_20261024/`
- `docs/screenshots/mythos_soak/normal_fast_maximized_evaluation_polish_labels_20261024/`

Fixture limits remain: repeated castle-destroyed events, partial map reveal, replenished units and building attrition. Sampled living heroes ranged 21-24 at far zoom and 22-24 at normal zoom, enemies 77-85/78-85, buildings 45-46. These are short regression checks, not the established 20.5-minute soak or a long-session memory/balance certification.

## Verification commands

Run from the repository root in PowerShell, using the installed environment:

```powershell
$env:PYTHONPYCACHEPREFIX = Join-Path $env:LOCALAPPDATA 'Kingdom/verification-pycache'
$env:PYTHON_DOTENV_DISABLED = '1'
& .\.venv\Scripts\python.exe tools/qa_smoke.py --quick
& .\.venv\Scripts\python.exe tools/validate_assets.py --report
& .\.venv\Scripts\python.exe -m pip check
```

The QA owner's log records the additional process-local empty API key, small seed, dummy SDL and external temporary directories used for the offline gate. The exact benchmark commands are in the PM plan/log and runner logs.

All test games were closed. The computer-use kernel was reset after manual tests, in line with Jaimie's preference to release mouse/keyboard access between tests.
