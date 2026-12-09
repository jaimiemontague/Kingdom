# Kingdom Sim — current-build evaluation, 2026-10-24

Agent 01 / Executive Producer. Authorized scope: install dependencies, run QA, launch and evaluate the current build. This supplements `game_evaluation_20261024.md` and supersedes its runtime-unverified limitation. WK151 implementation remains paused. No implementation agents were dispatched, and no release/version change or Git save state was made.

## Verdict

**A substantial, playable prototype with a promising core, but not a clean QA candidate yet.** The current build successfully launches and supports recruiting, construction, autonomous exploration/combat, hero progression, inventory inspection, pinning, and story-chain activation. The strongest part is seeing a named hero accumulate equipment, money, and experience while the town changes around them.

The next priority is making those systems understandable and trustworthy. In actual play, small text, overlapping labels, building occlusion, stale controls information, and a reproducible chat-input click problem get in the way of following a hero or understanding a consequence. Adding more content would have less immediate value than improving this existing loop.

The full automated gate remains **FAIL** because one loot-selling soak fails in suite context. All 13 gameplay smoke profiles pass independently. A passing isolated rerun does not clear the full-suite failure.

## Environment restored

- Checkout HEAD at evaluation: `7c280b9828aa0667b808672849ad4e4f08379b1f`. This identifies the checkout; a complete cleanliness audit was not established.
- Created the project `.venv` with Python 3.13.15 and installed all declared requirements.
- Installed Microsoft Visual Studio 2022 Build Tools, the C++ compiler, and Windows SDK to compile `noise==1.2.2` for Python 3.13. Installation completed without a requested restart.
- Added NumPy, which the optimized HUD path uses but `requirements.txt` does not declare.
- Verified `python -m pip check`: exit 0, no broken requirements.
- Evaluated versions include pygame 2.6.1, Ursina 8.3.0, Panda3D 1.10.16, Pillow 13.0.0, pytest 9.1.1, NumPy 2.5.4, and noise 1.2.2. The full freeze is `local/evaluation_20261024/installed_packages.txt`. These are freshly resolved versions from broad requirements, not a historical locked environment.
- OneDrive-hosted cached bytecode stalled imports, and reading the local `.env` failed. Evaluation processes used a fresh `PYTHONPYCACHEPREFIX` and `PYTHON_DOTENV_DISABLED=1`; the existing files were not repaired or deleted. These are session-local settings, not global changes.

Installation logs: `tmp/evaluation_install_base_20261024.log`, `tmp/evaluation_buildtools_install_20261024.log`, `tmp/evaluation_noise_install_20261024.log`, and `tmp/evaluation_numpy_install_20261024.log`.

## QA results

| Check | Result | Evidence |
|---|---|---|
| Dependency consistency | PASS, exit 0 | `python -m pip check`; package freeze above |
| Static determinism guard | PASS | Both full gate logs |
| Initial installed-environment gate | FAIL: 2,070 passed, 8 failed, 5 skipped, 1 xpassed; 499.96 s | `tmp/evaluation_full_qa_20261024.log` |
| Full gate after correcting test environment | **FAIL: 2,077 passed, 1 failed, 5 skipped, 1 xpassed; 487.04 s**, exit 1 | `tmp/evaluation_full_qa_normalized_20261024.log` |
| Isolated loot-sale test with `SIM_SEED=1` | PASS: 1 passed in 28.93 s, exit 0 | `tmp/evaluation_loot_isolated_20261024.log` |
| All 13 gameplay smoke profiles | PASS, every exit 0 | `local/evaluation_20261024/smoke_results.json`; per-profile logs in `tmp/evaluation_smoke_20261024_*.log` |
| Asset validation | PASS, exit 0: 0 errors, 46 warnings | `tmp/evaluation_assets_installed_20261024.log` |
| Fresh 2D UI captures | PASS, exit 0 for both capture commands | `docs/screenshots/evaluation_current_20261024/ui/` and `quests/` |
| Live 3D launches | Both sessions launched and exited normally, exit 0 | `tmp/evaluation_live_nollm_20261024.log`, `tmp/evaluation_live_mock_20261024.log` |

The seven setup-related failures in the first installed-environment run were five fake-client provider tests that still require a nonempty API-key setting, plus two path tests whose temporary directories must be outside the repository. The second full run used an explicitly fake key and an external pytest `--basetemp`. Those seven failures disappeared without source changes. No live provider quality or authentication was verified.

The remaining failure is `tests/test_wk131_items_soak.py::test_soak_hero_sells_backpack_loot_at_shop`: no `hero_sold_items` event occurred in its full-suite soak. The same test passes alone under the default seed. This is consistent with the seed/collection-order issue already documented in WK151; it is not proof that all ordinary-play loot selling is broken, and it remains an unresolved gate failure.

Five skipped cases cover one Ursina frame test with an outdated fake-object shape and four headless AI-contract cases without heroes. The xpass is the non-strict WK137 six-hero difficulty-band test. None of these is counted as a regular pass above.

Because `qa_smoke.py --quick` exits immediately after a failed pytest run, its 13 profiles were then run separately with the same arguments. Coverage: base combat/construction/bounty, intent bounty, stuck recovery, no-enemy economy, mock decision plumbing, speed multipliers 0.1/0.25/0.5/1.0, interiors, quest panel, mock conversation, and direct-prompt integration. The last profile itself ran 11 integration tests successfully. No profiles or assertions were removed to obtain these results.

The 46 asset warnings report missing conventional model files. They are not by themselves proof of 46 visibly missing assets, because this project also uses prefabs, sprites, and fallbacks.

## Live interaction findings

The first `--no-llm` session included human input before the user closed it. Its recruitment/build choices are not attributed to the agent. The second `--provider mock` session was controlled by the agent after the user explicitly said, “You control the next test.”

In the second session I recruited four warriors and four rangers; changed speed and zoom; selected heroes and buildings; entered and exited a guild interior; placed and completed a Herald Post; started Blackbanner from its quest menu; observed exploration, combat, an incoming warband and hero losses; pinned Aldric; inspected his inventory; and checked the Controls menu. The game exited through Quit normally.

**What works well**

- Recruitment gives immediate feedback and deducts the expected live cost. Selecting a guild exposes its roster, condition, and hiring action.
- Construction progresses from a visible frame to the finished building. Autonomous exploration expands the visible map, while the town gains activity and structures.
- Named heroes become differentiated through progression. Aldric reached level 6 with an Iron Sword and Hawk Signet in the observed session; his panel showed earned gold, taxation, recent discoveries, and combat intent.
- Pinning provides a persistent hero view. The inventory modal is clearer than the main hero panel, and its footer explicitly explains that equipment management is autonomous. Escape closed that modal correctly.
- The Herald Post provides a working path into Blackbanner; the active quest tracker named the first objective and target. This was activated through ordinary UI, not an injected capture fixture.

**What obstructs the experience**

1. **Chat input click dismisses the unpinned conversation.** Select Gareth, click Chat, then click the visible input box: the hero and chat panels disappear. Repeated twice while speed was paused. The pinned input instead remained open. Automated character entry did not produce visible text in either route, although Escape worked elsewhere; that keyboard result is unresolved and should be confirmed with physical typing before declaring a separate typing defect. Mock conversation plumbing passes headless tests, so that does not establish a working live chat interface.
2. **The UI asks the player to read too much small, competing text.** Tutorial text crosses the hero header. Intent, state, last decision, internal ID, and abbreviated career counters compete for space; long decision text extends beyond the rail. The Blackbanner Adventure Ledger is only a few tiny lines inside a large modal with ample unused space. Its objectives are difficult to scan at the actual displayed size.
3. **Following units becomes difficult during normal town activity.** Names, health bars, and gold values pile up around nearby heroes. Buildings hide units or make their apparent position hard to interpret. A second, oversized black status readout appears behind the main top HUD in these fresh 3D sessions. This was not limited to a heavy stress fixture.
4. **Controls information contradicts the actions.** The Controls menu says Hire Hero ($50) and Place Bounty ($50); observed costs were $100 and $25. Camera-control rows overlap. The build catalog also shows flat placeholder tiles for some entries.
5. **Bounty placement lacks an obvious mouse workflow.** Clicking its command-bar button immediately deducted $25 and placed a bounty, without letting me choose a point afterward. The tooltip describes placing at the mouse cursor, which is then over the command bar. This is a usability finding; a follow-up should explicitly decide the intended button behavior.
6. **Consequences need stronger explanation.** The party fell from eight to four heroes during the observed conflict, and the Herald Post was subsequently gone. Blackbanner had been activated during the warband, so this is not a controlled early-wave balance measurement. I could see the losses, but keeping track of who died, what failed, and what to do next was difficult amid transient messages and overlapping world text.

Fresh live PNGs are in `.cursor/plans/evidence/evaluation_20261024/`:

- `live_chat_open.png` and `live_chat_input_click_closes.png`
- `live_build_menu.png`
- `live_blackbanner_started.png`
- `live_combat_labels.png`
- `live_aldric_pinned.png`
- `live_inventory.png`
- `live_controls_prices_overlap.png`

These PNGs are saved window captures of the actual session. The separately generated 2D screenshots are staged fixtures and are not presented as 3D play evidence. Inspected fresh 2D examples include the hero panel, pinned chat, and quest launcher.

F12's in-game capture path failed with `Failed (no path returned)` in the first 3D session. The log is `tmp/evaluation_live_nollm_20261024.log`; native window capture provided the live evidence above.

## Performance

The completed 2.5-minute Mythos fast-speed, maximum-zoom-out, maximized-window run exited 0 after QA finished. Command: `python tools/mythos_fps_soak.py --zoom out --speed fast --window maximized --minutes 2.5 --window-start 1 --window-end 2.5 --shot-interval-sec 30 --label evaluation_20261024`. Evidence: `tmp/evaluation_performance_20261024.log`, `tmp/mythos/soak_out_fast_maximized_evaluation_20261024.log` and its CSV, plus `docs/screenshots/mythos_soak/out_fast_maximized_evaluation_20261024/`.

The 45 sampled EMA FPS rows averaged 74.9, median 76.0, p10 69.3, minimum 57.5. The full frame probe averaged 73.7 FPS over 9,408 frames (p10 39.2, median 83.8). Its minimum of 0.2 FPS includes a 4.15-second startup outlier; later 120–146 ms spikes followed scheduled screenshots. Mean stage times were tick 2.881 ms, renderer 3.426 ms, HUD compose 1.998 ms, HUD upload 0.660 ms, igloop 5.665 ms, camera 0.111 ms.

The fixture held roughly 22–24 living heroes and 78–86 enemies, with 46–65 buildings, at 2560x1440. Inspected images show limited map reveal and repeated castle-destroyed/game-over events while the fixture continues. This is useful short performance evidence, not a full-world, long-session, balance, or game-over acceptance result. Ordinary-play FPS observed while QA was consuming CPU is not used as a benchmark.

## Recommended owner handoffs — proposed, not dispatched

Send order: Agent 11 with Agent 05 consultation for the existing isolation failure; Agent 12 for reproducible bootstrap and screenshot tooling; Agent 08 with Agent 03 consultation for live chat routing; Agent 08 for help text and quest hierarchy; Agent 09 with Agent 10 consultation for world/HUD readability. Use high reasoning for isolation, input routing, and rendering work; medium reasoning is sufficient for the bounded controls-text repair. This is a recommendation for the next authorized implementation work, not a WK151 resume.

### EVAL-QA-03 — Full-suite loot-sale failure (P1 for the QA gate)

- Repro: run the normalized full gate; compare the isolated test with `SIM_SEED=1`.
- Expected: the same explicit scenario seed yields the same sale result regardless of collection order.
- Actual: zero sale events in the suite, isolated pass. Existing WK151 seed-isolation ticket is the implementation home; do not create a competing balance fix.
- Acceptance: explicit child-process seed provenance, isolated and full-suite passes, unchanged intended gameplay and deterministic digest.

```text
Task: Close the existing WK151 loot-soak isolation gap so the full QA gate is reproducible.

Scope:
- In scope: Reproduce EVAL-QA-03 and repair the existing test seed/isolation boundary through its assigned owner.
- Out of scope: Loot/economy tuning, new features, or masking the assertion.

Files you MAY edit:
- tests/test_wk131_items_soak.py and existing QA fixtures needed for the bounded isolation repair
- .cursor/plans/agent_logs/agent_11_QA_TestEngineering_Lead.json

Files you MUST NOT edit:
- game/**, ai/**, assets/**, tools/**, config.py, main.py, requirements.txt
- README.md, CHANGELOG.md

Acceptance:
- Explicit child-process seed is independent of test collection order.
- Isolated reproduction and the complete QA gate pass without deleting assertions.
- Consult Agent 05 for simulation findings; route production changes before editing them.

Commands (from repo root, PowerShell):
python tools/qa_smoke.py --quick
python tools/validate_assets.py --report  # only if assets/manifests changed

Report back with:
- Files touched
- Commands run + exit codes
- Agent log path + sprint/round entry written
- Any follow-ups / risks
```

### EVAL-TOOLS-04 — Bootstrap and screenshot reproducibility (P2)

- Repro: fresh Python 3.13 Windows environment; install requirements, launch the optimized HUD, run tests without real credentials, press F12.
- Expected: documented native build requirements, declared performance dependencies, self-contained mock tests, reliable PNG output.
- Actual: noise required a C++ toolchain, NumPy needed separate installation, fake-client tests depended on an API-key setting, and F12 returned no image path. OneDrive import/config failures were separate local-environment obstacles.
- Acceptance: a repeatable bootstrap and retained package provenance; fresh offline test setup; a verified F12 PNG at the reported path. Route game-owned screenshot changes to Agent 09.

```text
Task: Make fresh Windows setup and evaluation captures repeatable using the existing tooling.

Scope:
- In scope: Reproduce EVAL-TOOLS-04, document bootstrap prerequisites, verify dependency declaration and capture output.
- Out of scope: Gameplay, art changes, or broad dependency upgrades.

Files you MAY edit:
- tools/** (bootstrap/capture tooling only)
- .cursor/plans/** (setup findings and any required dependency-owner handoff)

Files you MUST NOT edit:
- game/**, ai/**, assets/**, config.py, main.py, requirements.txt
- README.md, CHANGELOG.md

Acceptance:
- Fresh setup prerequisites and the missing NumPy declaration have an explicit owner and reviewable change proposal.
- Offline fake-client test configuration is reproducible without using real credentials.
- Existing capture tooling yields an inspected PNG; route renderer helper changes to Agent 09.
- Preserve user's .env and existing OneDrive data.

Commands (from repo root, PowerShell):
python tools/qa_smoke.py --quick
python tools/validate_assets.py --report  # only if assets/manifests changed

Report back with:
- Files touched
- Commands run + exit codes
- Agent log path + sprint/round entry written
- Any follow-ups / risks
```

### EVAL-UI-05 — Live chat hit testing (P1 for hero conversation)

- Repro: default Ursina viewer with mock provider; recruit/select a hero, click Chat, click the unpinned input box at paused speed.
- Expected: input click focuses the conversation and preserves the hero selection.
- Actual: both panels disappear, reproduced twice; screenshot pair above.
- Acceptance: input clicks are consumed in pinned/unpinned layouts, physical typing and mock reply delivery work, and keyboard/world shortcuts do not steal chat input.

```text
Task: Keep hero conversation input usable in the live Ursina interface.

Scope:
- In scope: Reproduce EVAL-UI-05, repair owned UI click handling, and verify input/reply behavior live.
- Out of scope: Provider/prompt changes, new chat features, or unrelated sidebar redesign.

Files you MAY edit:
- game/ui/** (chat/HUD routing only)
- Existing UI tests directly covering the defect
- .cursor/plans/agent_logs/agent_08_UX_UI_Director.json

Files you MUST NOT edit:
- ai/**, game/systems/**, game/entities/**, game/graphics/**, tools/**, assets/**
- game/input/**, game/engine.py, config.py, main.py, requirements.txt, README.md, CHANGELOG.md

Acceptance:
- Click/type/send/reply works for pinned and unpinned heroes at paused and normal speeds.
- Physical keyboard verification distinguishes game behavior from automation limitations.
- Agent 03 reviews or owns any required engine-input change; Agent 09 owns renderer-pointer changes.
- Fresh screenshots demonstrate the final input layout; required QA passes.

Commands (from repo root, PowerShell):
python tools/qa_smoke.py --quick
python tools/validate_assets.py --report  # only if assets/manifests changed

Report back with:
- Files touched
- Commands run + exit codes
- Agent log path + sprint/round entry written
- Any follow-ups / risks
```

### EVAL-UI-06 — Accurate, readable guidance (P2)

- Repro: compare Controls prices with recruitment/bounty deductions; open a selected hero and active Blackbanner ledger.
- Expected: costs agree with live actions; labels do not collide; objective and participant are readable.
- Actual: $50 help text versus $100/$25 actions, overlapping camera rows, tutorial/header collision, tiny quest ledger.
- Acceptance: supported-size PNGs show correct costs and readable guidance. This also refreshes EVAL-UI-01 from the initial report with current 3D evidence.

```text
Task: Make existing player guidance accurate and the active quest easy to read.

Scope:
- In scope: EVAL-UI-06 costs, controls layout, hero/header overlap, and current EVAL-UI-01 quest hierarchy.
- Out of scope: Balance changes, new mechanics, content, or a general HUD redesign.

Files you MAY edit:
- game/ui/** (affected existing panels only)
- Existing UI tests directly covering the changed behavior
- .cursor/plans/agent_logs/agent_08_UX_UI_Director.json

Files you MUST NOT edit:
- ai/**, game/systems/**, game/entities/**, game/sim/**, game/graphics/**, tools/**, assets/**
- config.py, main.py, requirements.txt, README.md, CHANGELOG.md

Acceptance:
- Help prices use the same authoritative values as live actions.
- Controls and tutorial text do not overlap at supported sizes.
- Active quest objective, participant, and reward are legible in both renderer paths.
- Propose the bounty-button placement interaction separately before altering its behavior.

Commands (from repo root, PowerShell):
python tools/qa_smoke.py --quick
python tools/validate_assets.py --report  # only if assets/manifests changed

Report back with:
- Files touched
- Commands run + exit codes
- Agent log path + sprint/round entry written
- Any follow-ups / risks
```

### EVAL-VIS-07 — Current 3D unit/status readability (P2)

- Repro: recruit eight heroes, zoom to the town, observe clustered combat; compare `live_combat_labels.png` and `live_aldric_pinned.png`.
- Expected: selected hero, immediate threat, and critical health information remain distinguishable; one coherent top status display.
- Actual: labels/gold overlap, buildings obscure units, and an oversized black status line sits behind the top bar.
- Acceptance: fresh ordinary/crowded-scene captures with clear selected-unit emphasis and no duplicate status display; performance measured under existing fast/zoom-out guardrails. This adds current evidence to EVAL-VIS-02.

```text
Task: Make the current 3D town and combat view readable while preserving the existing performance budget.

Scope:
- In scope: EVAL-VIS-07 duplicate status display, hero/threat labels, and selection visibility.
- Out of scope: Art replacement, forest-density reduction, simulation/balance changes, or renderer rewrites.

Files you MAY edit:
- game/graphics/** (existing status/unit overlay owners only)
- Existing graphics tests directly covering the change
- .cursor/plans/agent_logs/agent_09_ArtDirector_Pixel_Animation_VFX.json

Files you MUST NOT edit:
- ai/**, game/entities/**, game/systems/**, game/sim/**, game/ui/**, tools/**, assets/**
- config.py, main.py, requirements.txt, README.md, CHANGELOG.md

Acceptance:
- Current before/after PNGs demonstrate readable selected heroes and immediate threats.
- The extra oversized status display is removed or correctly controlled by its intended debug setting.
- Read the FPS guardrails and consult Agent 10; route HUD ownership to Agent 08 and engine contracts to Agent 03.
- Required QA and the applicable live performance checks pass.

Commands (from repo root, PowerShell):
python tools/qa_smoke.py --quick
python tools/validate_assets.py --report  # only if assets/manifests changed

Report back with:
- Files touched
- Commands run + exit codes
- Agent log path + sprint/round entry written
- Any follow-ups / risks
```

## Limits and next product decision

This evaluation establishes working systems and current reproducible friction. It does not measure retention, audio quality, live-provider conversation quality, save/load continuity, a complete story-chain ending, or a full 30–45 minute new-player arc. The manual session used pauses and accelerated time for inspection, so its losses and progression are not controlled balance evidence.

After restoring a green gate and correcting the interaction/readability issues, use one existing chain for an unfamiliar-player session. The useful questions are whether the player can choose an investment, identify a hero, explain a retreat/refusal/loss, recover, and describe a memorable consequence. That evidence should determine the next feature.

For another offline launch from this repository root, using the installed environment and the same OneDrive workarounds:

```powershell
$env:PYTHONPYCACHEPREFIX = (Resolve-Path local/evaluation_20261024/pycache).Path
$env:PYTHON_DOTENV_DISABLED = '1'
& .\.venv\Scripts\python.exe main.py --no-llm
```

For mock AI, replace `--no-llm` with `--provider mock`. These commands intentionally use the offline evaluation configuration. Close the shell or remove the process-local variables before returning to a normal `.env`-backed provider setup.
