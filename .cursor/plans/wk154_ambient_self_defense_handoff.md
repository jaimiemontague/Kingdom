Task: Let heroes interrupt ordinary ambient travel to defend themselves against a nearby live threat using default AI.

Scope:
- In scope: bring forward the already-authorized W9 self-defense reflex after r24 physical review; MOVING heroes with interruptible ambient targets engage actual enemies within2.5 tiles or assist an actually FIGHTING ally within6 tiles, using existing combat acquisition/commitment contracts.
- Out of scope: new stats, damage/range buffs, global aggression/scoring redesign, interrupted quest/bounty/retreat/shopping transactions, LLM/provider work, W9 dwell/social/bark/throttle changes, unrelated expected-digest edits.

Files you MAY edit:
- ai/behaviors/movement.py and a narrowly necessary AI combat/task-router seam after identifying it in your implementation note; focused real-class tests; own06 log and evidence/wk154_ai/ambient_self_defense/**.

Files you MUST NOT edit:
- Game entities/systems/engine, graphics/UI/assets/tools/config, other logs/PM hub, old accepted evidence or the newly validated replay expected value. If an entity/engine seam is truly needed, hand off before editing it.

Acceptance:
- Reproduce actual default-AI committed exploration under nearby enemy attacks using real Hero/Enemy/BasicAI, not a direct helper-only assertion. Retain r24 H8seed97 observations as motivation, not a fixture/seed special case.
- Use only actual live, roster-valid, same-layer enemies and valid active allies; respect existing reach/visibility/acquisition rules. Never fabricate an attacker identity from missing history. If existing state cannot identify a recent attacker, use the roadmap's actual-nearby threat condition rather than inventing source data.
- Interrupt only explicitly classified ambient travel; preserve player-assigned bounty/quest, retreat/capture/interior/dead and noninterruptible economic/task commitments. Keep existing retreat and critical-need priorities. Preserve W1 hunger/live-combat protection and r22 meal transaction/lifecycle behavior.
- Start the existing combat transition without restarting current windups, forcing immediate damage or clearing a real combat target. Avoid alternate-tick exploration/combat oscillation; verify actual hits and later ordinary task progression when the threat disappears.
- Fixed range boundaries and stable target tie ordering, no wall-clock/globalRNG or pre-gate seed/ID workaround. Confirm the accepted WK67 hash unchanged; a mismatch requires diagnosis, not a new baseline edit.
- Focused before/after real-caller tests cover out-of-range/wrong-layer/removed targets, protected task categories, ally assistance, actual retaliation and cleanup. Preserve existing movement/AI/hunger/layer tests. Record source freeze and exact exits; coordinate owner05 concurrent entry-boundary edits before integration measurements.
- Broader same-input paired/default-AI/35-minute evidence follows the final consolidated source freeze, with prior results retained. Do not tune to casualty floors or run outcome-selected seeds.

Commands (from repo root, PowerShell; PM serializes final integration):
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
.\.venv\Scripts\python.exe -m pytest tests/test_wk67_ai_boundary.py -q
.\.venv\Scripts\python.exe tools/validate_assets.py --report # only if assets/manifests change

Report back with:
- Files touched and precise ambient/protected-task classification
- Commands run + durable exit codes
- Own log wk154_clipping/r26_ambient_self_defense entry
- Actual failed-before/passed-after behavior, frozen identities, follow-ups and risks

This is a named pull-forward from the accepted roadmap, not an expansion of its feature list. Default AI only. Local Codex fallback; no SDK receipt applies. Source release follows PM activation after03 physical review.
