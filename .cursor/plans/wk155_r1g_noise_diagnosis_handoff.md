# WK155 R1g — Prepare a safe underground floor producer

Task: Diagnose and prepare a minimal producer correction for the actual underground floor-height variation found by the state oracle.

Scope:
- In scope: `game/underground.py` floor-height noise only; primary native-source/bounds review, isolated reproduction and a reviewable candidate patch under plans.
- Out of scope: installation before PM review, surface generation, layout/walls/exits, noise reimplementation/dependency migration, schema exclusions, gameplay movement, version/Git actions.

Files you MAY edit:
- Agent03: own log and diagnostics/candidate patch under `evidence/wk155_engine_preparation/noise_determinism/**` only.

Files you MUST NOT edit:
- Production/tools/tests/assets/schema, accepted archives, historical attempts, other logs, PM hub or release metadata.

Acceptance:
- Preserve the exact diagnostic limitation: direct initial captures match each other but not historical hashes. Cross-entry evidence nevertheless isolates57 differing actual float cells in `underground_169_90.floor_heightmap`, plus three accounted callable-filename hashes. Do not pretend exact historical reproduction.
- Review producer `game/underground.py:120–125`, actual base830 from `hash(area_id)%1000`, installed native module/version/hash, and primary upstream permutation indexing/table bounds. Distinguish source-level inference from proven compiled-binary identity.
- Run bounded fresh-subprocess numeric probes to contain possible native crashes; no parent-process unsafe stress. Use representative IDs and hash seeds0/1/42 and different launch/memory contexts. Primary docs/source only for external technical facts.
- Prepare a small candidate using the existing native function at proved-safe base0 and bounded stable coordinate offsets. Preserve octaves/frequency/amplitude; no guessed modulo256, global RNG draws or Python-hash dependence. Do not port the noise algorithm.
- Verify the exact floor-height consumer scope, surface byte hash, walls/layout/exit data and accepted WK67. Candidate overlay may be used without changing installed files. Underground cosmetic heights will intentionally acquire a stable reference; old unstable output is retained as evidence, not claimed byte-identical.
- Provide the concrete patch and focused proof, then wait for root's installation decision. No full1200 comparison or GPU work is released here; no schema change may hide the difference.

Commands (from repo root, PowerShell):
Record exact isolated diagnostic/overlay commands and exits. The unchanged WK67 check is `python -m pytest tests/test_wk67_ai_boundary.py -q`; root schedules full quick with the final integrated candidate after any authorized production installation.

Report back with:
- Primary source/binary evidence and bounded reproduction limits
- Candidate patch, safe bounds reasoning, stability/byte/layout/replay results
- Own validated `wk155_smooth_motion/r1g_noise_diagnosis` log
- Exact remaining risks and proposed installation scope

Agent03 (high intelligence) owns the producer investigation;11 supplies diagnostic evidence and09 consults on the visual consumer if needed. Local Codex fallback; no SDK receipt.
