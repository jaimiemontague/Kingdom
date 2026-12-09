# Current-build evaluation fixes

Sprint: `evaluation_polish_20261024`; implementation round: `r1_implementation`.

Jaimie authorized implementing as many evaluation recommendations as possible, asking only before fundamentally changing an existing feature. This authorizes the five concrete handoffs in `current_build_evaluation_20261024.md`. Royal Decrees, economy/combat tuning, save/load, new content, release/version changes, commits and pushes are outside this pass.

Execution uses native Codex owner subagents, following the established local workflow. Each owner onboards and writes/validates their own log. These are not SDK-launched agents, so no tokenized SDK receipt is invented. PM edits plans/logs only.

## Send list and order

1. Agent 11 (high intelligence): EVAL-QA-03 seed isolation, fake-provider hermetic fixtures, temporary-path robustness. Preserve assertions and gameplay.
2. In parallel, Agent 12 (medium intelligence): EVAL-TOOLS-04 repeatable Windows bootstrap, native noise prerequisites, missing NumPy declaration, environment provenance and non-destructive OneDrive workarounds. Requirements declaration is explicitly assigned to DevEx as a minimal cross-domain setup edit.
3. In parallel, Agent 08 (high intelligence): EVAL-UI-05 and EVAL-UI-06 chat input hit testing, authoritative prices, controls spacing, hero intent/header hierarchy, readable active quest ledger.
4. As a slot opens, Agent 09 (high intelligence): EVAL-VIS-07 duplicate status and clustered label/selection visibility, plus the F12 capture failure. Coordinate renderer input repairs with Agent 08. Consult Agent 03 for engine/input-owned work and Agent 10 for performance as needed.
5. Agent 11 runs the integrated full gate after owners finish. PM inspects fresh 2D and 3D evidence, verifies live interactions, and collects applicable fast/zoomed-out performance evidence. Serialise GUI tests and expensive gates to avoid contention.

## Tickets and acceptance

The structured repro/expected/actual/acceptance tickets EVAL-QA-03, EVAL-TOOLS-04, EVAL-UI-05, EVAL-UI-06 and EVAL-VIS-07 are incorporated from `current_build_evaluation_20261024.md` without weakening acceptance. Owners may make necessary minimal regression tests. Do not remove assertions, skip failures or reduce forest density.

QA must establish the explicit small child seed is independent of collection order and fake-client tests run without credentials. Bootstrap must be repeatable without overwriting `.env` or broad dependency upgrades. Chat input clicks must preserve selection and focus in pinned/unpinned layouts. Guidance must show live prices without overlaps. Hero intent and active quest objective, participant and reward must be readable at supported sizes. 3D selected heroes and immediate threats need clear emphasis without duplicate status text or uncontrolled label clutter. F12 must return an existing PNG path.

## Verification

Use `.venv/Scripts/python.exe`. For this OneDrive checkout, process-local `PYTHONPYCACHEPREFIX` may point to the existing `local/evaluation_20261024/pycache`; `PYTHON_DOTENV_DISABLED=1` is permitted for offline validation. Do not inspect or print secret `.env` content. Do not depend on a real API key. Use temporary files outside the repo for tests asserting external-path behavior.

Required integrated command: `python tools/qa_smoke.py --quick`. Asset validation is required only if assets/manifests change. Visible edits need capture/inspect/iterate at 1920x1080 and compact supported size; shared Pygame HUD captures do not replace actual Ursina verification. Read performance guardrails before per-frame edits. Owners run targeted checks and delegate the expensive integrated full gate to Agent 11; do not claim complete until its result and visual checks are recorded.

## Fundamental behavior decisions

The command-bar bounty action currently spends immediately. Changing it to a placement mode needs Jaimie's guidance; leave its semantics unchanged until approved. Clarifying current costs/help text is authorized. No other new mechanics are inferred from the evaluation.

**Approved follow-up:** Jaimie selected placement mode: click Bounty, then click the map to spend 25 gold; Escape cancels. EVAL-BOUNTY-10 assigns Agent03 (high intelligence) the input state/command routing, Agent08 (medium intelligence) the visible instruction and active button, and Agent09 only any required renderer pointer-origin contract. `B` should arm the same mode as its command-bar button; Shift/Ctrl variants retain their existing reward amounts. Arming/cancelling and HUD clicks spend nothing; a valid world click places exactly one bounty at the chosen world location using existing validity/economy rules. No balance change, new art, or unrelated command refactor.

Agent03 may edit its existing input/placement modules, command/facade forwarding and engine presentation snapshot plus focused tests. Agent08 may edit affected existing UI and tests. Agent09 may make only a minimal pointer-kind handoff if necessary. Each writes its own `r4_bounty_placement` log. Required acceptance includes arm/cancel/rearm, UI exclusion, exact one-time cost and map position, keyboard variants, fresh visible instructions, and a final full QA gate after all changes.

## Baseline

Before changes: 2077 passed, 1 failed, 5 skipped, 1 XPASS in normalized full pytest; 13 separately run smoke profiles passed; asset validation 0 errors/46 warnings. The one failure is WK131 loot-sale child seed contamination. Two-and-a-half-minute fast/zoom-out performance capture averaged 74.9 sampled EMA FPS, minimum 57.5; startup/capture frame spikes and repeated game-over fixture resets limit the claim. Logs and images are referenced in the evaluation report.

## Live verification follow-ups

The first integrated gate passed: 2,100 tests, five existing skips, one non-strict XPASS, and all 13 smoke profiles. Actual Ursina quest capture and F12 PNG creation passed. Live verification then identified two bounded follow-ups within the original chat/guidance acceptance. No new mechanic is authorized.

### EVAL-INPUT-08 — Printable text callback missing

- Owners: Agent03 input adapter + Agent09 renderer hook, high intelligence.
- Repro: launch current mock Ursina build, select Gareth, open unpinned Chat, click input, inject `h`. Selection now stays, but no character appears. Grave pause and F12 work.
- Expected: printable text reaches the focused existing chat/command input exactly once; control keys and gameplay shortcuts retain their roles.
- Actual: Agent03 found Ursina 8.3 sends printable text through `__main__.text_input`, while the game installs only `__main__.input`. This establishes an integration gap; it does not prove every physical keyboard path fails.
- Acceptance: connect text callback through the existing Unicode input path, suppress duplicate printable-key delivery only during text entry, test case/punctuation/controls and hotkeys, then demonstrate live type/send/mock reply for pinned and unpinned chat. Rerun full gate after final changes.
- Files: Agent03 owns `game/input/**` adapter and related tests; Agent09 owns existing Ursina input-hook modules and related tests. No provider or simulation edits.

### EVAL-UI-09 — Current-action wording must match evidence

- Owner: Agent08, medium intelligence.
- Repro: selected Gareth visibly shows `Now: Idle`, `State: MOVING`, and `goal:patrol` in the live capture.
- Expected: prominent wording distinguishes actual activity from recorded intent without inventing a plan.
- Actual: the new `Now` prefix describes an intent value as current activity.
- Acceptance: truthful existing-state presentation or explicit `Intent` label; fresh screenshot shows the corrected wording and no overlap. No AI/state-machine changes. Rerun full gate after final changes.
- Files: existing `game/ui/hero_panel.py`, relevant UI regression tests and own log only.

Live evidence: `.cursor/plans/evidence/evaluation_polish_20261024/live_chat_focus_kept_key_missing.png`. Working F12 image: `docs/screenshots/evaluation_polish_20261024/live/ursina_20261024_225816_571.png`. Actual 3D ledger: `docs/screenshots/evaluation_polish_3d_quest/active_ledger_20261024_225541_603.png` (staged scenario, not balance evidence).

## Resumed acceptance — 2026-10-24

Jaimie explicitly resumed the work and authorized control of the game for testing. Finish the approved bounty flow and text fixes, then repeat the full QA gate. The previous physical Escape interruption is superseded by this explicit resume.

Live diagnostic narrowed EVAL-INPUT-08: the installed Ursina text callback receives ordinary letter keys and Enter successfully sends the buffered text to the mock provider. The draft remains invisible before submission. Agent08 owns the bounded draft-rendering/cache follow-up, consulting Agent03/09 if a cross-domain contract is needed. Acceptance requires visible edits and submission in both pinned and unpinned chat. Clipboard-paste automation is separate from the verified ordinary key path and is not evidence of a physical-keyboard failure.

Diagnostic evidence: `tmp/evaluation_polish_resume_input_20261024.log`, F12 `docs/screenshots/evaluation_polish_20261024/resume/ursina_20261024_231330_648.png`. Final QA must follow the last code mutation and live restart.

The resumed live bounty check passed: button arm, instruction click, and Escape cancellation left gold at 2100; a valid map click at tile (131,129) placed one marker and reduced gold to2075; a subsequent map click left2075. Evidence: `tmp/evaluation_polish_final_live_20261024.log`, `docs/screenshots/evaluation_polish_20261024/final_live/ursina_20261024_231731_424.png`. Keyboard variants have focused regression coverage; the OS automation's printable-key injection does not produce physical hotkey events, so that attempt is not counted as live shortcut coverage.

Agent08 proved the draft cause is in `game/graphics/ursina_app_ui_overlay.py` HUD quick fingerprint: a four-byte-element memoryview is indexed using byte offsets, leaving draft rows unsampled. Agent09 owns the minimal byte-view correction and regression; Agent08 supplies real HUD pixel cases. This is within EVAL-INPUT-08's existing visible-text acceptance.


Final native chat acceptance passed after the byte-view fix, with debug input disabled: unpinned `hi` visible before submission; Backspace visibly removes `i`; retyping and Enter produce a mock reply. Pinning retains Gareth; `ok` is visible in the pinned input and Enter yields another reply. Evidence: `.cursor/plans/evidence/evaluation_polish_20261024/live_unpinned_draft_verified.png`, `live_unpinned_reply_verified.png`, `live_pinned_draft_verified.png`, `live_pinned_reply_verified.png`. Owned live process closed with exit0. All implementation owners frozen; Agent11 released to final full QA.

Computer-use preference: Jaimie requests that the app not show mouse/keyboard control between tests, and does not require advance notices. After live testing the native game was closed and the node_repl computer-use kernel was reset. Background QA continues without mouse/keyboard use; subsequent automated benchmark captures do not require a computer-use session.

Final QA attempt1 ran to completion: 2,155 passed, one failed, five existing skips and one existing XPASS (438.80seconds). The sole failure was the WK135 inventory Escape test's bare SimpleNamespace missing the InputHandler's new cancel_bounty_placement method. Agent11 is explicitly assigned the minimal fixture correction to real InputHandler with the same behavioral assertion, followed by targeted verification and a fresh full gate. No inventory gameplay change is requested.


## Closeout

Completed: approved bounty placement, callback/draft rendering fixes, native pinned/unpinned acceptance, full QA rerun (2,156 passed; five existing skips; one existing XPASS; all13 smoke profiles), assets/dependency checks, and both serial short performance checks. See `evaluation_implementation_results_20261024.md` for evidence, exact metrics and limitations. All test games exited; computer-use kernel reset. No version bump, commit or push.
