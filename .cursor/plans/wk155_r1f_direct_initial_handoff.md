# WK155 R1f — Locate the initial object digest difference

Task: Reproduce and localize the historical initial-state difference using the original direct-script execution path.

Scope:
- In scope: offline comparison and two initial-only captures with an evidence-only child-process startup hook; exact per-record returned payloads/digests before aggregate folding.
- Out of scope: game/probe/schema edits, dropping fields, new gameplay cases, full comparison retries or GPU work.

Files you MAY edit:
- Agent11: own log and diagnostic scripts/artifacts under `evidence/wk155_qa/r1f/**` only.

Files you MUST NOT edit:
- Game/AI/config/assets, measurement tools/schema/tests, previous outputs, other logs, PM hub, release metadata or persistent user environment settings.

Acceptance:
- Preserve both full1200 arms and their failed initial/all-step object aggregate comparison. Their roots/globals/relations/events/provenance agree; this does not establish object equality or observer neutrality.
- Prior two runpy/zero-step diagnostics matched each other but neither historical hash. Preserve that limitation; do not call the historical difference harmless.
- Run the actual unchanged direct-script command twice, with original max_steps1200 and observed/control flags preserved. Use a task-local child-only sitecustomize hook to tap the existing record return exactly once and stop after the original initial snapshot, before the first game update. Do not alter ordinary pre-snapshot construction merely to obtain equality.
- Each capture has a30s wall cap. Verify zero actual updates/sim time, construction/attachment/profile state separately, all source pins and bounded raw record evidence. A dedicated early-stop condition is diagnostic only, never a passing full comparison.
- Identify the exact differing record, key/type/value and source consumer, or report why reproduction remains unavailable. No normalization/exclusion before concrete source proof. A tiny stdlib-only microprobe is allowed if needed to verify a fingerprint hypothesis, without importing game modules.
- No further runtime beyond these two captures without root's next disposition.

Commands (from repo root, PowerShell):
Use the unchanged actual probe CLI with child-local diagnostic environment. Record exact commands, environment differences and exits; do not invent a new passing CLI mode.

Report back with:
- Historical hash reproduction and per-record difference or exact limitations
- Source/entrypoint/profiler evidence, commands/exits and unchanged373 runtime pins
- Own validated `wk155_smooth_motion/r1f_direct_initial` log
- Minimal proposed correction, with no implementation yet

Agent11 (high intelligence) owns diagnosis;12 consults on original launcher context. Local Codex fallback; no SDK receipt.
