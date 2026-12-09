# WK155 R1i — Compare normal-launch initial checkpoints

Task: Verify equal initial state on the explicitly corrected pre-motion reference before another long neutrality pair.

Scope:
- In scope: two sequential actual-CLI initial-checkpoint prefix probes, observed/control flags preserved, with parent-controlled interruption after the initial artifact is durable.
- Out of scope: probe/schema/game edits, hooks/runpy, full comparison, GPU, baseline or movement behavior.

Files you MAY edit:
- Agent12: child-limited wrappers/manifests, own log and `evidence/wk155_measurement/r1i_initial/**`.
- Agent11: independent evidence readback and own log under `evidence/wk155_qa/r1i_initial/**`.

Files you MUST NOT edit:
- Production/tools/tests/schema/assets, corrected or accepted archives, prior artifacts, other logs, PM hub or release metadata.

Acceptance:
- Reference is explicitly W2 plus deterministic-floor: archive SHA9338f4677b1e9e487177c6cf566da692bc7ff2a18ffc0b3025a3524ff8726f1a. Preserve original accepted W2 archive76bc… and the one approved source exception. Installed review/coverage: `wk155_qa/noise_install/**`.
- Launch unchanged `tools/probe_motion_quality.py` directly with original full M2 arguments and observed/control flags. Use a fresh explicit prefix-only runtime manifest; no source or entrypoint hook.
- Each child has a30s wall cap. Read only a completely parsed `progress_initial_state.json`, verify its sim_ms0/source/provenance, then stop that owned child tree and confirm closure before the second probe. No broad Python/GPU process termination.
- Retain raw exit/stop outcomes. Compare initial state only. Do not call intentional interruption a successful full run, claim zero total updates, or infer unknown post-checkpoint work. Record actual last reported progress/lower bounds and interruption limitations.
- Match all initial fields without dropping/normalizing values. If unequal, stop and localize before further runtime. If equal, independently report readiness for root's later full-pair release; no full retry is automatic.
- Source/reference/harness/QA/asset pins stay frozen throughout. No native framing changes yet.

Commands (from repo root, PowerShell):
Record the exact direct CLI and child environment. The wrapper may use `taskkill /PID <owned-live-child> /T /F` with a live Popen handle and verified descendant ownership; retain closure evidence.

Report back with:
- Both exact initial hashes/equality and sim_ms0 artifacts
- Raw child exits, bounded timing and owned-process closure
- Frozen manifest/dependency/reference pins and honest post-checkpoint uncertainty
- Own validated `wk155_smooth_motion/r1i_initial_checkpoint` log

Agent12 (high intelligence) runs the bounded prefixes;11 (high intelligence) independently reads evidence. Local Codex fallback; no SDK receipt. Root retains full-pair/baseline/behavior release.
