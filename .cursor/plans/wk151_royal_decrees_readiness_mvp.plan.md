# WK151 — Royal Decrees Readiness MVP

- Sprint ID: `wk151_royal_decrees_readiness_mvp`
- Status: **planned and paused for the hardware swap**
- Execution model: native Codex subagents, coordinated by Agent 01
- Release policy: **no version bump**
- Implementation authority: **not granted yet**

## Decision record

WK150 is preserved at commit `b4e69e797eab4718a69d548f89730c89c5e4590e` and pushed to `origin/main` before this plan was written. WK151 must not begin until Jaimie has completed the new-drive migration and explicitly says to resume.

The Royal Decrees MVP is intentionally narrow:

- One decree: **Chart the Wilds**.
- Activated only from the Castle panel.
- At most one active decree.
- It influences existing AI scoring; it never directly orders or retargets a hero.
- Combat, survival, healing, hunger, accepted quests, quest chains, bounties, direct prompts, and existing commitments outrank it.
- No LLM calls or prompt changes.
- Plain-language player explanation; numeric score modifiers are debug-only.
- Cost, duration, cooldown, and score bonus are chosen from the Step 2 baseline, not guessed in advance.
- Development flag: `KINGDOM_ROYAL_DECREES=1`; unset or `0` is fully hidden and behaviorally inert.
- The flag remains default-off until all Step 5 evidence passes and Jaimie explicitly approves enabling it.

## Scope boundaries

In scope:

- Hermetic repair of the order-dependent WK131 item-sale soak.
- A 30–90 second presubmit gate without changing the existing `--quick` close-gate behavior.
- New-game isolation for ambient AI memory, deterministic IDs, and navigation/pathfinding caches.
- Snapshot-purity and render/headless parity for existing bounty UI metrics.
- Deterministic no-decree baseline telemetry.
- Product contract and static UI mockup approval.
- Default-off Chart the Wilds state, economy, AI influence, UI, tests, telemetry, and evidence.
- Paired A/B validation, screenshots, performance check, and a human playtest.

Out of scope:

- Defend the Realm, Prosperity First, decree queues, stacking, cancellation, refunds, tiers, Palace upgrades, save/load, or multiplayer replication.
- New hero activities, destinations, POIs, quests, assets, icons, animation, VFX, audio, or LLM behavior.
- General combat/economy rebalance, clipping fixes, HUD redesign, or intent-taxonomy refactor.
- Repairing the native terrain/noise crash caused by large `SIM_SEED` values; file a separate Tech/WorldGen ticket.
- Version stamps, release headers, tags, release-note work, or version-like commit messages.

## Wave 0 — Recover onto the fresh Windows drive

Do this only after the hardware swap. Prefer a local development path such as `C:\Dev\Kingdom`, not a OneDrive-synchronized folder.

Install the current Git for Windows, Python 3.13+ x64, current graphics drivers, and Codex. Then run in PowerShell:

```powershell
New-Item -ItemType Directory -Path C:\Dev -Force
Set-Location C:\Dev
git clone https://github.com/jaimiemontague/Kingdom.git
Set-Location C:\Dev\Kingdom
git status --short
git log -1 --oneline

python -m venv .venv
& .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

python -m pytest tests\test_wk150_clipping_audit.py -q
python tools\validate_assets.py --report
```

Expected Git checkpoint before WK151 work: `b4e69e79 wk150: Unit/Building Clipping Evidence Audit`, unless a later planning-only commit is separately authorized and pushed.

Migration notes:

- `.env` and machine credentials are not in Git. Recreate only the credentials actually needed. WK151 must run with `--no-llm`, so provider credentials are not required for its deterministic gates.
- The 13 curated WK150 screenshots are in Git.
- The ignored 445-file raw/proof/contact-sheet WK150 corpus is about 919 MB and is not in Git. Regenerate it only if needed:

```powershell
python tools\capture_clipping_audit.py --full --out docs\screenshots\wk150_unit_building_clipping_audit --overwrite
```

- Do not migrate `tmp\`, the duplicate `*-WINDOWS-8CTPAU2.*` files, or the three stale WK148 local orchestrator receipts.
- Before dispatching any subagent, Agent 01 re-reads `AGENTS.md` and `.cursor\rules\**`, records the new Python version/CPU, verifies a clean intended worktree, and obtains Jaimie's explicit resume instruction.

## Execution sequence

All five steps are gated. A later step does not begin while an earlier acceptance gate is red. Native Codex subagents write their own agent logs, but this sprint does not use the AI Studio SDK/orchestrator receipt flow.

### Step 1 — Make the foundation hermetic and fast

#### 1A. Repair the WK131 collection-order failure

- Owner: Agent 11 (QA, high reasoning)
- Consult: Agent 03 (architecture/seed contract, medium reasoning)

Known root cause, already reproduced read-only:

- `tests/test_wk150_clipping_audit.py` mutates `SIM_SEED=3` at collection time.
- The WK131 child inherits that environment and does not pin its own authoritative engine seed.
- Its pre-engine `set_sim_seed(20260609)` is overwritten by `SimEngine.__init__` from `config.SIM_SEED`.
- Pinning that date-sized seed caused Windows access violation `3221225477`, likely in native terrain/noise. The passing isolated behavior has actually used small seed `1`.

Required repair:

- Use an explicit small soak seed, recommended `1`.
- Set `env["SIM_SEED"] = "1"` in the WK131 child process and assert the effective config seed in the child.
- Remove the WK150 module-import environment mutation. Patch the required config/sim seed only inside its fixture or child process.
- Correct misleading comments and telemetry. Do not tune item/shop behavior to make the soak pass.
- Add a collection-order/environment-contamination regression.
- File, but do not fix, a separate Tech/WorldGen seed-range crash ticket.

Files Agent 11 may edit:

- `tests/test_wk131_items_soak.py`
- `tests/test_wk150_clipping_audit.py`
- `QA_TEST_PLAN.md`
- Agent 11's own log

Acceptance commands:

```powershell
$env:SIM_SEED = "3"
python -m pytest tests -k "test_soak_hero_sells_backpack_loot_at_shop" -q -s
$wk131Exit = $LASTEXITCODE
Remove-Item Env:SIM_SEED -ErrorAction SilentlyContinue
if ($wk131Exit -ne 0) { exit $wk131Exit }

python -m pytest tests\test_wk150_clipping_audit.py tests\test_wk131_items_soak.py -q
python -m pytest tests\test_wk131_items_soak.py -q
```

Pass means the test passes isolated, after hostile collection/import, and as its full module with the same deterministic telemetry.

#### 1B. Add a genuine presubmit gate

- Implementation owner: Agent 12 (Tools/DevEx, medium reasoning)
- Selection/signoff owner: Agent 11 (QA, medium reasoning)
- Policy/doc owner: Agent 01 (PM, high reasoning)

CLI contract:

- Add `python tools\qa_smoke.py --presubmit`.
- Keep today's `--quick` behavior unchanged as the broad sprint-close/integration gate; do not silently redefine an existing CLI.
- Reject incompatible flags and fail loudly for missing manifest entries.
- Print each phase's exit code and elapsed time plus total elapsed time.

Presubmit contents:

- Determinism guard.
- A tool-owned manifest of stable core contracts: sim/engine boundary, hero/building/economy/combat/bounty, pathfinding budget, core AI urgency/commitment/exploration/shopping/stuck behavior, direct-prompt validation, snapshot purity, items/inventory, daily-life/hysteresis, and automatic discovery of `tests/test_wk151_*.py`.
- Only four short headless profiles: bounty/intent, stuck recovery, no-enemy economy, and direct-prompt integration.
- Exclude long soaks, balance matrices, screenshot/live-render tests, realtime mock-LLM tests, and repeated subprocess digests; they remain in `--quick`.

After the new command is proven, Agent 01 may update `AGENTS.md`/workflow rules so `--presubmit` is the per-change minimum and the unchanged `--quick` remains mandatory for sprint integration/close. This policy edit is part of the health sprint, not a version bump.

Acceptance:

- Five consecutive passes on the replacement machine.
- Each run completes in 30–90 seconds; record Python version, CPU, collected count, and all five timings.
- A deliberately failing selected test, determinism guard, or profile is propagated as a nonzero exit in a test fixture—not by leaving the repository broken.
- Missing manifest entries fail loudly.
- The existing `--quick` still runs its current broad suite/profile scope.

```powershell
1..5 | ForEach-Object {
    $timer = [System.Diagnostics.Stopwatch]::StartNew()
    python tools\qa_smoke.py --presubmit
    $exitCode = $LASTEXITCODE
    $timer.Stop()
    "run=$($_) exit=$exitCode seconds=$([Math]::Round($timer.Elapsed.TotalSeconds, 2))"
    if ($exitCode -ne 0) { exit $exitCode }
}
```

#### 1C. Establish a production new-game reset contract

Dependency order: Agent 06 reset hook review → Agent 05 navigation reset helpers → Agent 03 lifecycle wiring → Agent 11 black-box tests.

The production `SimEngine` new-game lifecycle must clear:

- `ai.behaviors.daily_life._AMBIENT_MEMORY`, including stale live `target_ref` objects.
- `Bounty._NEXT_ID`.
- Pathfinding budget counters/pending queue, path cache, and blocked-tile cache/key.
- Existing research/entity/quest ID and deterministic AI RNG state already covered by `_reset_global_sim_state`.

Do not mask leaks with an autouse pytest fixture. Add `tests/test_wk151_new_game_isolation.py` proving:

- Contaminated hero `h1` ambient state is absent in a new engine.
- Warm navigation caches/budgets are clean in the new engine.
- Sequential no-decree → decree-enabled → no-decree construction leaves both no-decree runs byte-identical for stable state.
- Constructing engine two cannot mutate engine one's owned state.
- No wall-clock values enter the digest.

#### 1D. Make snapshots read-only

- Owner: Agent 03 (architecture, high reasoning)
- QA: Agent 11

`SimEngine.build_snapshot` currently calls `BountySystem.update_ui_metrics`, which mutates live bounty responder/tier/score fields during a read. Move the existing cadence into simulation update or calculate immutable presentation metrics without writing to live bounties. Extend snapshot-purity coverage to those fields and prove different render/snapshot sampling cadences end at the same authoritative digest.

Step 1 closes only after:

```powershell
python -m pytest tests\test_wk151_new_game_isolation.py tests\test_wk65_snapshot_no_mutation.py -q
python tools\determinism_guard.py
python tools\qa_smoke.py --presubmit
python tools\qa_smoke.py --quick
```

The broad `--quick` gate must pass twice on the repaired tree before baseline collection.

### Step 2 — Record the no-decree baseline before tuning

- Probe owner: Agent 12 (Tools/DevEx, high reasoning)
- Consult/signoff: Agents 06 (AI), 10 (performance), and 11 (QA), all medium reasoning

Add `tools/wk151_decree_probe.py`. Every run launches a fresh child with a small authoritative `SIM_SEED` pinned before game/AI imports. Do not trust `tools/observe_sync.py --seed` until its bootstrap is shown authoritative.

Default matrix:

- Seeds: `1,3,7,11,17`.
- Checkpoints: 5, 15, and 30 simulated minutes.
- Fixed ten-hero roster balanced across relevant classes/personalities.
- `agency_isolation`: no enemy spawning, isolates ambient motive/exploration behavior.
- `normal_safety`: normal combat/spawning, measures survival and protected priorities.
- LLM disabled and request count asserted zero.

Capture:

- Motive starts and active seconds by motive/class/hero.
- Unique heroes choosing wilderness exploration or POI scouting.
- Pre-modifier candidate-score margins.
- Seen/visible tile growth, POIs discovered, and median/maximum castle distance.
- Quests/bounties accepted, completed, abandoned.
- Deaths, survival, urgent-state response, idle share.
- Economy transactions and treasury.
- Tick mean/p95/p99 as non-deterministic performance metadata.
- A separate deterministic digest that excludes wall-clock measurements.

```powershell
python tools\wk151_decree_probe.py --mode baseline --profiles agency_isolation,normal_safety --seeds 1,3,7,11,17 --checkpoints 5,15,30 --out tmp\wk151_decree_baseline.json
```

Baseline acceptance:

- Every same-seed repeat has an exact deterministic digest match.
- Seed, profile, roster, config, and commit are recorded.
- Agent 06 can explain score-gap distribution and protected commitments from the output.
- Agent 10 records tick timing without putting it into deterministic state.
- Outputs stay under `tmp\`; Agent 01 records the compact conclusions in the plan/log.

Evidence selects tuning:

- Bonus should overcome roughly 35–65% of eligible baseline score gaps, not all gaps.
- Duration should cover at least the p75 eligible travel-and-dwell cycle.
- Cooldown should keep the decree duty cycle at or below roughly 50%.
- Cost should be meaningful but affordable relative to baseline 15-minute treasury income.

### Step 3 — Lock the contract and approve a static mockup

- Product owner: Agent 02 (medium reasoning)
- Architecture owner: Agent 03 (high reasoning)
- UX owner: Agent 08 (high reasoning)
- Human gate: Jaimie

No runtime feature code begins in this step.

Architecture contract:

```text
Castle action
  -> GameCommands.activate_royal_decree("chart_the_wilds")
  -> atomic SimEngine validation + treasury debit
  -> SimEngine-owned runtime state and simulation-time expiry/cooldown
  -> frozen RoyalDecreeSnapshot
  -> explicit AiGameView and UI/FrameContext read models
```

Rules:

- Expiry/cooldown changes only in `SimEngine.update`, never during reads/rendering.
- Disabled, insufficient-gold, already-active, and cooldown failures charge nothing.
- Do not add loose decree keys to the catch-all `game_state` dictionary or expose mutable runtime objects.
- One frozen frame snapshot feeds Castle and HUD so their timers cannot disagree.
- “Responding” means an alive hero currently performing an eligible ambient activity for which the decree modifier was decisive versus the same candidate evaluation without it. It may legitimately be zero.
- Normal player copy never shows numeric scores. F1 debug may show base/modifier/final score.
- Countdown presentation updates at most once per whole second; no per-frame all-hero scan.

Recommended copy:

- `Encourages heroes to explore the wilderness and scout distant places.`
- `Proclaim for $N`
- `Need $N more gold`
- `ACTIVE - Chart the Wilds`
- `Heroes responding: N`
- `Available again in M:SS`
- Selected responder: `Why: Inspired by Chart the Wilds`

Agent 08 creates an annotated static contact sheet from current captures, without production code:

- 1024×576 Castle available/unaffordable.
- 1024×576 active Castle + compact top-bar chip.
- 1024×576 selected responding hero and F1 debug variant.
- 1920×1080 sanity layout.
- Castle with pinned watch card to prove the narrow panel scroll plan.

Jaimie explicitly approves placement, copy, active chip, responder presentation, hero “Why,” and visual hierarchy before Step 4.

### Step 4 — Implement Chart the Wilds behind the default-off flag

Dispatch in this DAG, with primary-owner review for every crossed domain:

1. **Agent 03, high:** typed runtime/snapshot/AI-view/command contracts and SimEngine wiring. Likely files: `game/sim/contracts.py`, `game/sim/ai_view.py`, `game/sim/snapshot.py`, `game/sim_engine.py`, `game/game_commands.py`, `game/engine.py`, and narrowly required facades.
2. **Agent 05, high:** instance-owned decree system, atomic economy transaction, evidence-based tuning in `config.py`, pause-frozen duration/cooldown. No UI-side economy mutation.
3. **Agent 06, high:** minimal scoring modifier for existing `wilderness_explore` and `poi_scout` candidates. Do not create candidates, retarget heroes, draw new RNG, cancel work at expiry, or call an LLM. Record base/modifier/final diagnostic context and whether the bonus was decisive. Explicitly suppress for accepted quest/chain, live bounty, direct prompt, and other commitments; add the `slay_enemy_type` idle-case regression.
4. **Agent 08, high:** approved Castle card, active HUD chip, responder count, hero reason, narrow-panel scrolling/hit boxes. UI emits a command and reads one immutable snapshot only.
5. **Agent 12, medium:** deterministic probe compare mode and screenshot scenario.
6. **Agent 11, high:** focused contract/gameplay/AI/priority/isolation/UI/parity tests and full integration signoff.

Prospective focused tests:

- `tests/test_wk151_royal_decree_contract.py`
- `tests/test_wk151_royal_decree_gameplay.py`
- `tests/test_wk151_royal_decree_ai.py`
- `tests/test_wk151_royal_decree_priority.py`
- `tests/test_wk151_royal_decree_ui.py`
- `tests/test_wk151_royal_decree_isolation.py`
- `tests/test_wk151_render_headless_parity.py`

Every implementer runs focused tests plus `python tools\qa_smoke.py --presubmit`, validates their own JSON log, and reports files, commands, exit codes, risks, and owner-review needs. Agent 11 runs the unchanged broad `--quick` at the integration boundary.

### Step 5 — Prove behavior, usability, parity, and performance

- QA owner: Agent 11 (high reasoning)
- Performance consult: Agent 10 (medium reasoning)
- Visual review: Agents 08 and 09 (high/medium reasoning)
- Final synthesis: Agent 01 (high reasoning)
- Human gate: Jaimie

Paired A/B command:

```powershell
python tools\wk151_decree_probe.py --mode paired --decree chart_the_wilds --profiles agency_isolation,normal_safety --seeds 1,3,7,11,17 --checkpoints 5,15,30 --out tmp\wk151_decree_ab.json
```

Provisional quantitative acceptance, frozen after Step 2 rather than goal-posted after implementation:

- Same-seed telemetry digests match exactly on repeats.
- Feature-off preserves the WK67 digest and produces no decree UI/effect.
- At five minutes, eligible active-time share rises by at least 10 percentage points or 25% relative.
- Between 30% and 80% of eligible heroes respond; never 100%.
- At least four ambient motive categories remain represented at 15 minutes; no motive exceeds 70% of ambient active time.
- Seen-tile or POI discovery improves at 15/30 minutes without saturating the metric.
- Decree-caused quest/bounty/direct-prompt abandonment is zero.
- Survival loss is no more than 10 percentage points and paired median deaths rise by no more than one hero.
- LLM request count remains zero in no-LLM runs and unchanged in mock runs.
- Headless and render-sampled runs end with identical authoritative state.
- Inactive path is statistically indistinguishable; active mean regression is at most the more forgiving of 5% or 0.2 ms, and p99 regression at most 1 ms.

Screenshot loop:

```powershell
Remove-Item Env:KINGDOM_ROYAL_DECREES -ErrorAction SilentlyContinue
python tools\capture_screenshots.py --scenario wk151_royal_decrees_ui --seed 3 --out docs\screenshots\wk151_royal_decrees_ui\disabled_1024 --size 1024x576 --ticks 480
python tools\capture_screenshots.py --scenario wk151_royal_decrees_ui --seed 3 --out docs\screenshots\wk151_royal_decrees_ui\disabled_1920 --size 1920x1080 --ticks 480

$env:KINGDOM_ROYAL_DECREES = "1"
python tools\capture_screenshots.py --scenario wk151_royal_decrees_ui --seed 3 --out docs\screenshots\wk151_royal_decrees_ui\enabled_1024 --size 1024x576 --ticks 480
python tools\capture_screenshots.py --scenario wk151_royal_decrees_ui --seed 3 --out docs\screenshots\wk151_royal_decrees_ui\enabled_1920 --size 1920x1080 --ticks 480
Remove-Item Env:KINGDOM_ROYAL_DECREES -ErrorAction SilentlyContinue
```

The scenario stages flag-off, affordable, unaffordable, active-zero-response, active-multiple-response, cooldown, responding hero, F1 debug, and pinned-watch-card states. Every generated PNG is visually inspected; fix and recapture until no clipping, overlap, inconsistent timer, or hit-box mismatch remains. Pygame evidence does not replace a live default-Ursina pointer-routing check.

Final automated gate:

```powershell
python -m pytest tests\test_wk151_royal_decree_contract.py tests\test_wk151_royal_decree_gameplay.py tests\test_wk151_royal_decree_ai.py tests\test_wk151_royal_decree_priority.py tests\test_wk151_royal_decree_ui.py tests\test_wk151_royal_decree_isolation.py tests\test_wk151_render_headless_parity.py -q
python -m pytest tests\test_wk67_ai_boundary.py tests\test_wk68_determinism_reset.py tests\test_wk65_snapshot_no_mutation.py -q
python tools\determinism_guard.py
python tools\qa_smoke.py --presubmit
python tools\qa_smoke.py --quick
```

Run `python tools\validate_assets.py --report` only if an asset or manifest unexpectedly changes; no asset change is planned.

Final 15–20 minute human playtest:

```powershell
Remove-Item Env:KINGDOM_ROYAL_DECREES -ErrorAction SilentlyContinue
python main.py --no-llm
```

Confirm for two minutes that the Castle has no decree UI. Close, then:

```powershell
$env:KINGDOM_ROYAL_DECREES = "1"
python main.py --no-llm
```

Hire at least six mixed heroes; read the Castle copy; activate once; verify one exact debit, timer, chip, and disabled reactivation; inspect a responder and non-responder; confirm urgent/committed heroes do not abandon work; pause 30 seconds; resume and use Fast speed through expiry/cooldown; verify chip removal and reavailability. Finish with:

```powershell
Remove-Item Env:KINGDOM_ROYAL_DECREES -ErrorAction SilentlyContinue
```

Jaimie must explicitly approve the final playtest and any later default-on change. Step 5 can close with the rollout flag still default-off.

## Native Codex send list and order

| Wave | Agents | Reasoning | Deliverable / gate |
|---|---|---|---|
| 0 | 01 | high | Fresh-drive bootstrap, rules onboarding, checkpoint verification, explicit resume |
| 1A | 11, then 03 review | high / medium | Hermetic soak and seed-range ticket |
| 1B | 12 + 11, then 01 | medium / medium / high | Presubmit command, selection proof, policy update |
| 1C | 06 → 05 → 03 → 11 | medium / medium / high / high | New-game reset contract and isolation tests |
| 1D | 03 → 11 | high / high | Snapshot purity and render/headless parity |
| 2 | 12 with 06/10/11 | high / medium | Baseline probe and frozen tuning targets |
| 3 | 02 + 03 + 08 | medium / high / high | Product/architecture contract and static mockup; **human stop** |
| 4 | 03 → 05 → 06 → 08; 12/11 integrate | high | Default-off vertical slice |
| 5 | 11 + 10 + 08/09, then 01 | high / medium | A/B, performance, screenshots, broad gate, report; **human stop** |

Do not dispatch Agents 04, 07, 13, 14, or 15 unless a concrete blocker enters their ownership. Do not create user-owned Codex tasks; use native subagents within this task when execution resumes.

## Stop conditions

- Any broad gate failure is diagnosed before progressing; it is not xfailed or hidden to close the sprint.
- Any required cross-domain change outside the listed ownership becomes a new ticket and owner handoff.
- Any visual defect causes fix → recapture → inspect iteration.
- Any default-off digest difference, test-order dependence, new LLM request, render mutation, forced hero retarget, or survival collapse blocks release.
- No WK151 commit/push occurs without explicit authorization. No version bump occurs under this plan.

## Definition of done

- Steps 1–5 and both human gates pass with evidence in agent logs and the PM report.
- The final feature remains hidden/off by default unless Jaimie explicitly authorizes rollout.
- The repository is clean except for disclosed local evidence, all intended artifacts are committed only after authorization, and the pushed commit uses a `wk151:` sprint message rather than a Prototype version.
