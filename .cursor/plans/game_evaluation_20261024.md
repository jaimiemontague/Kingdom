# Kingdom Sim evaluation — 2026-10-24

Follow-up: dependency installation, full current QA, and live 3D evaluation are recorded in `current_build_evaluation_20261024.md`. That report supersedes the runtime-unverified limitation below; this original document retains the initial review evidence and recommendations.

Agent 01 / Executive Producer review. Scope: assessment, evidence, and proposed follow-ups. No implementation sprint was started, and WK151 remains paused.

## Assessment

Kingdom Sim has a coherent player fantasy and substantial implemented systems. Its best opportunity is the combination of indirect rule and attachment to individual adventurers: funding an expedition, watching a particular hero take the risk, and living with the result. The project has enough breadth to test that promise now.

I would classify it as an advanced prototype whose next milestone should be a convincing, understandable playtest experience. I cannot certify release readiness or rate how fun it feels from this review: a fresh runtime session was blocked by missing dependencies. The strongest next investment is reliability, readable behavior, and a complete session arc. More content is a lower priority until unfamiliar players can understand and influence what already exists.

## Evidence and limits

- Reviewed AGENTS.md, studio rules, vision pillars, Early Access scope, README, changelog, recent PM/QA logs, and WK144–WK151 plans.
- Inspected six saved PNGs: an early v1.6 3D town view; WK146's 3D quest launcher; WK147's 2D Go-To command bar; a Mythos 3D stress capture; WK142's 2D pinned-chat capture; and a curated WK150 clipping capture. These are historical or staged evidence, not new captures of today's checkout. Stress fixtures do not establish ordinary-play frequency.
- Python reported 3.13.15. `python tools/qa_smoke.py --quick` exited 1: the static determinism guard passed, then pytest could not import because it is not installed. No gameplay smoke profiles completed in this attempt.
- `python tools/validate_assets.py --report` exited 0, reporting 0 errors and 46 missing-model warnings. Warnings do not prove missing player-visible assets; the project also uses prefabs, sprites, and fallbacks.
- Both fresh screenshot attempts exited 1 with `ModuleNotFoundError: No module named 'pygame'`. No live play, current FPS, current animation, audio, or real-provider behavior was verified.
- The latest detailed QA evidence inspected was WK150: 2,077 passed, 1 failed, 5 skipped, and 1 xpassed in 979.09 seconds. The failed WK131 item-sale soak passed alone afterward. WK151 records a collection-order seed issue and proposes a repair. These are historical results, not a fresh pass.
- General `git status --short` did not return during the review window; checkout cleanliness was not established. No game source, tests, tools, assets, versions, branches, or commits were intentionally edited by this assessment.

Current-run logs are in `tmp/evaluation_qa_20261024.log`, `tmp/evaluation_assets_20261024.log`, `tmp/evaluation_3d_20261024.log`, and `tmp/evaluation_ui_20261024.log`.

## What is working conceptually

**The central interaction is distinctive and coherent.** Buildings, hiring, bounties, and reward funding give the sovereign meaningful ways to affect autonomous actors. The vision's emphasis on explaining why a hero acted is especially appropriate: readable causality is what turns apparent randomness into strategy.

**The story systems fit the core.** Equipment, individual inventories, the Adventure Ledger, Blackbanner, Ashwing, rescue/revenge, and hero memories can make outcomes personally meaningful. Their value comes from recognizable consequences and recurring characters. The most convincing demonstration would follow one hero through preparation, a risky choice, and a remembered outcome.

**There is real engineering discipline.** Simulation/presentation separation, deterministic timing, validated LLM actions, offline behavior, regression coverage, screenshot tooling, and the documented performance work are substantial foundations. The architecture is directionally appropriate. Remaining isolation and snapshot-purity issues mean the intended boundaries should not yet be described as completely proven.

**Enough content exists for a focused evaluation.** Several hero classes, economy, construction, combat, exploration, equipment, contracts, and boss chains provide plenty of material. The current constraint appears to be integration and presentation rather than a shortage of features. That is an assessment from the evidence, not a measured retention result.

## Main product risks

**1. The player can lose sight of the heroes and their stories.** In the inspected 3D stress capture, names, gold values, and health bars overlap heavily around the castle. The ordinary town reference also shows small heroes competing with detailed ground and large building silhouettes. The mixed presentation—pixel characters, textured stone buildings, angular foliage, and flat UI—could work, but its scale, contrast, and emphasis currently feel inconsistent in these samples.

Prioritize selection and danger legibility, zoom-aware label density, clear front/behind treatment, and recognizable class silhouettes. Reproduce on the current default 3D renderer before deciding what remains a defect. A 2D screenshot is not proof of 3D readability.

**2. The interface exposes systems more readily than decisions.** The saved quest modal contains large quiet areas while the Adventure Ledger is compressed into tiny text. The hero panel mixes identity, stats, equipment, machine-like state labels, and chat. Useful information exists, but its hierarchy makes the player's immediate question harder to answer: what is happening, why, and what can I do about it?

A selected hero should prominently explain intention and reason—for example, an illustrative state-derived sentence such as “Resting because health is low; then returning to the bounty.” Quest UI should emphasize the next objective, danger, reward, and participant before showing detailed history. Existing debug traces can support this without requiring generated prose.

**3. Autonomous behavior must earn trust.** WK140, WK144, WK145, and WK148 document work on daily life, bounty commitment, motive switching, and rest stability. These fixes address a central product risk: surprising autonomy can be entertaining, but unexplained abandonment or oscillation makes the player's choices feel ineffective. I am not claiming those repaired defects still reproduce.

Judge the AI by whether players understand and can influence it. More capable language models cannot substitute for coherent priorities, reliable movement, and visible refusal reasons. Offline behavior should remain a satisfying complete experience; optional LLM conversations should add personality and reflection on real events.

**4. Session structure needs stronger proof.** The Early Access target is a 30–45 minute kingdom arc. I found a concrete loss condition, quest-chain completion, and draft scenario proposals, but did not establish a complete new-player path from learning the controls to achieving a kingdom-level objective and choosing to replay. The inspected pause menu offers Resume, Graphics, Audio, Controls, Difficulty, and Quit; I found no player-facing save/load path in the inspected entry points. Save/load is also explicitly outside WK151.

These findings need a capability audit, not an assumption that every absent search hit proves missing functionality. Before release, demonstrate onboarding, a clear session goal, a useful loss/win summary, and persistence appropriate to the intended session length.

**5. Harder combat does not by itself prove deeper strategy.** WK149 sets hostile damage to 1.40x the pre-WK148 baseline. That may suit the desired challenge, but the recorded harness results include substantial early hero losses, and a developer familiar with the systems is not a first-time player. Test whether players can predict danger, change their investment, and recover from a setback.

The economy also merits an outcome comparison. Config includes marketplace passive taxable income of 100–400 gold every 120 simulated seconds as well as transactional income. This is not inherently wrong, and collection timing matters. Measure whether hero spending and player investment visibly change treasury outcomes or whether passive sources dominate. Compare defensive, economic, and expedition-focused openings under the same seeds before changing tuning.

**6. Verification confidence is behind feature breadth.** A large passing test count is useful, but the most recent recorded broad run reviewed still failed, and today's run cannot start its test suite. WK151 already identifies global state reset, snapshot purity, seed isolation, and a faster presubmit as prerequisites. Complete those bounded repairs before adding another influence layer. The historical 44–49 FPS claims are prior-machine measurements; they are not a present hardware guarantee.

## Recommended order

1. Restore a reproducible development environment and obtain a full current gate result. Carry the already-planned WK151 readiness work forward only when implementation is resumed. Resolve the known seed/isolation issues through the owning agents. Keep the decree feature separate from readiness acceptance.
2. Make one existing 15-minute slice easy to understand. Focus on hero intent, bounty response, danger, selected-unit visibility, quest hierarchy, and the known clipping family. Establish current screenshots before changing anything.
3. Test one complete 30-minute session with unfamiliar players. Use an existing chain and existing systems. Observe whether they can fund an objective, identify a hero, explain a retreat or refusal, recover from a loss, and describe a meaningful consequence without coaching.
4. Use those observations to choose the next feature. Chart the Wilds is consistent with indirect control, but it earns its place only if it creates a useful, understandable decision beyond the current bounty and Go-To tools. New quests, classes, or multiplayer should not displace the preceding evidence.

Suggested evaluation measures, not established results: time to first understood bounty response; whether the player can explain three sampled hero decisions; number of memorable named heroes after a session; whether different spending plans change the outcome; recovery after the first loss; and willingness to begin another session. Also measure frame-time spikes and response latency on the replacement machine.

## Tickets and owner handoffs — proposed, not dispatched

Existing issues should remain on their existing tickets: WK151 readiness covers seed isolation, reset, snapshot purity, and presubmit; WK150 covers clipping. The later `wk150_unit_building_clipping_reaudit.md` lists broader visual intersections than the original 13-confirmed-image report. Do not use the original 13/400 as a comprehensive prevalence estimate; the definitions and review changed.

### EVAL-UI-01 — Quest objective hierarchy

- Repro/evidence: inspect `docs/screenshots/wk146_ursina_quest_chain_launcher/wk146_ursina_quest_chain_launcher_20260618_070023_440.png`; reproduce the active Blackbanner modal with the existing capture scenario on the current build.
- Expected: the next objective, participant, and reward can be read at ordinary viewing scale.
- Actual in saved evidence: the ledger is compressed into very small text while the modal retains substantial unused space.
- Acceptance: inspect fresh 3D and 2D captures at 1024x576 and 1920x1080; essential objective text is readable without image enlargement, truncation, or overlap; all existing controls remain usable. Current reproduction is required before implementation.

```text
Task: Make the existing active quest's next objective, participant, and reward readable in the Create Quest modal.

Scope:
- In scope: Reproduce EVAL-UI-01 on the current build, then adjust the existing modal's information hierarchy and layout if it persists.
- Out of scope: New quest content, new mechanics, economy tuning, and general HUD redesign.

Files you MAY edit:
- game/ui/quest_create_panel.py (confirm the current owning module before editing)
- game/ui/quest_view_panel.py
- Existing quest UI tests directly covering the changed layout
- .cursor/plans/agent_logs/agent_08_UX_UI_Director.json

Files you MUST NOT edit:
- ai/**, game/systems/**, game/sim/**, game/graphics/**, tools/**, assets/**
- config.py, main.py, README.md, CHANGELOG.md

Acceptance:
- Fresh evidence establishes whether the historical defect persists.
- The active objective, participant, and reward are readable at both supported capture sizes.
- Existing modal buttons and ledger interactions remain usable.
- Inspect both renderer paths; coordinate missing capture support with Agent 12.

Commands (from repo root, PowerShell):
python tools/qa_smoke.py --quick
python tools/validate_assets.py --report  # only if assets/manifests changed

Report back with:
- Files touched
- Commands run + exit codes
- Agent log path + sprint/round entry written
- Any follow-ups / risks
```

### EVAL-VIS-02 — Busy-scene hero readability

- Repro/evidence: inspect `docs/screenshots/mythos_soak/out_fast_maximized_d1/shot_m19_57.png`; reproduce an equivalent current 3D scene with documented camera and label settings.
- Expected: the selected hero, nearby threats, and critical health changes remain visually distinguishable.
- Actual in saved stress evidence: names and gold values merge into overlapping stacks around the castle, obscuring units and combat. Ordinary-play frequency is unmeasured.
- Acceptance: current before/after captures at ordinary and zoomed-out views; selected hero and immediate threats remain readable; secondary labels do not overwhelm combat; performance remains within the agreed existing budget.

```text
Task: Keep heroes and immediate threats readable in busy 3D combat scenes.

Scope:
- In scope: Reproduce EVAL-VIS-02, then make the smallest necessary label-density or visibility adjustment if it persists.
- Out of scope: Art replacement, new gameplay, simulation changes, and unrelated rendering refactors.

Files you MAY edit:
- game/graphics/** (existing unit overlay/label owners only)
- Existing graphics tests directly covering the adjustment
- .cursor/plans/agent_logs/agent_09_ArtDirector_Pixel_Animation_VFX.json

Files you MUST NOT edit:
- ai/**, game/entities/**, game/systems/**, game/sim/**, game/ui/**, tools/**, assets/**
- config.py, main.py, README.md, CHANGELOG.md

Acceptance:
- Current 3D evidence reproduces and characterizes the problem before any fix.
- Selected-hero and critical-threat information remain visible in normal and dense scenes.
- Inspect before/after PNGs; a 2D-only proof is insufficient.
- Read the FPS guardrails and coordinate the existing performance scenario with Agent 10.
- Route capture-tool changes to Agent 12 and engine-contract changes to Agent 03.

Commands (from repo root, PowerShell):
python tools/qa_smoke.py --quick
python tools/validate_assets.py --report  # only if assets/manifests changed

Report back with:
- Files touched
- Commands run + exit codes
- Agent log path + sprint/round entry written
- Any follow-ups / risks
```

Proposed send order after resumption: Agent 12 + Agent 11 (environment and reproducible baseline, high reasoning); WK151 readiness owners in its existing dependency order (03/05/06/11/12, high reasoning); Agent 08 (quest hierarchy, high reasoning); Agent 09 with Agent 10 consult (3D readability, high/medium reasoning); Agent 02 + Agent 11 (unfamiliar-player session evaluation, high/medium reasoning). This is a recommendation, not a dispatch or approval to resume WK151.

For the eventual human playtest, from the repository root:

```powershell
python main.py --no-llm
```

Use a fresh normal game for 30 minutes, fund an existing quest chain, follow one hero, and note confusing decisions, recoverability after losses, and the session's stopping point. Repeat with a different investment plan. Optional provider evaluation should be a separate comparison after offline play is established.
