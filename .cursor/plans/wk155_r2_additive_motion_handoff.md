# WK155 R2 — Additive motion and strike projections

Status: RELEASED2026-11-01 after complete bounded before/threshold acceptance. Active threshold lock: wk155_threshold_lock_accepted.json; immutable prepared packet5aee3229… preserved. Source release is additive data/metadata only; renderer/path/separation behavior remains held.

Task: Supply the renderers with actual own movement, ground history and strike identity while preserving ordinary gameplay exactly.

Scope:
- In scope:03's eight primitive DTO projections and presentation-only bookkeeping,05's minimal Guard strike metadata and necessary actual-transfer epoch notifications, independent projection/parity controls.
- Out of scope: consuming the fields in rendering, changing path/AI/separation/combat behavior, animation art/anchors, balance, providers/dependencies, replay rebaseline or release/git actions.

Files you MAY edit:
-03: game/sim/**, game/sim_engine.py, game/engine.py and the narrow relevant projection/lifecycle facade under game/engine_facades/**; focused tests and own evidence/log. Prefer an owned game/sim presentation helper over crossing systems ownership.
-05: game/entities/** only for metadata at existing Guard damage commit and minimal presentation-epoch notifications at already-existing real transfer commits, coordinated with03; focused tests and own evidence/log.
-11: narrow focused projection tests and independent plans-only parity/readback helpers; explicit minimal state-oracle contract extension for new presentation-only metadata only after root reviews the exact fields/reason. No weakening of existing state content.

Files you MUST NOT edit:
- Other production domains, graphics consumers, AI, assets, dependency/build/version files, fixed replay expected value, historical accepted archives/raw, other logs or PM hub. Do not edit12's measurement tools without a concrete coordinated follow-up assignment.

Acceptance:
- Use the exact corrected pre-motion reference9338f4677b1e9e487177c6cf566da692bc7ff2a18ffc0b3025a3524ff8726f1a and R1l collection_index.json. Before game/runtime373 entries are frozen; preserve their baseline. All ordinary old gameplay state/events/RNG must remain exact after additive work.
- Implement the seven projections from engine_preparation/contracts.md: attack_seq, cooldown duration/remaining normalized to ms, last_strike_time_ms(-1sentinel;0valid), cumulative signed own_motion_total_px, immutable at-most3 actual timestamped own-motion samples including zero, and motion_epoch. Preserve all existing DTO fields/defaults and primitive-only/read-only boundaries. Guard seconds convert to milliseconds without writing rounded/clamped values back.
- Add the optional timestamped actual previous completed ground XY sample selected in wk155_motion_projection_decision.md. Same consecutive real fixed-step interval, actor incarnation, motion epoch/layer as the current DTO XY. No invented ground from own movement, assumed50ms step, speed-derived sample or extrapolation. This field is data only in R2; graphics consumption remains held.
- Separate actual own movement from actual committed ordinary separation vectors without changing call order, arguments, returns, update rates, target selection, cooldowns, damage, RNG or budgets. Account for early movers, Collector late movement and actual recovery/transfer exclusions from source-qualified boundary contracts. A returned push vector is not a committed endpoint until the caller applies it. Store presentation bookkeeping outside authoritative AI/digest/save decisions; no new gameplay reader, global RNG or wall clock.
- Detect actual transfer boundaries even if an enter/exit occurs within one completed update and final flags match. Preserve existing relocation_seq semantics; use a distinct presentation epoch if necessary. Capture/release, indoor/layer/refuge/departure repair, recovery, reuse/new session and time regression reset appropriate own/ground history. Missing first history is unknown/zero, never fabricated speed travel.05/03 coordinate the minimum metadata notification calls at existing owned commit boundaries; flag all cross-owner seams.
- Same-tick paused relocation must retain W2 immediate snap and clear stale travel. Repeated snapshot reads/paused frames cannot advance gameplay or motion history; snapshots/AI views/digest retain their intended read boundaries. Ordinary clip switches will later preserve gait in09; no graphics change here.
- Guard attack_seq and last-strike time stamp only at the existing real damage commitment, including valid time0. Hurt generic trigger remains distinct; no extra attack event/damage/animation callback, invented windup or cooldown freeze. Defaults remain safe for noncombat/unmeasured kinds.
- Meaningful focused controls cover actual own movement plus shove, stationary shove, early/late Collector phases, verified/vetoed pushes, transfers including same-update enter/exit, lifecycle/identity reuse, pause placement and tick jumps. Independently compare DTO own deltas/previous-ground endpoints to the existing passive observer and source clocks within1e-6sim-pixel arithmetic tolerance; no occupancy waiver. Bound history and memory cleanup.
- Before09 consumption or03/05 gameplay edits, prove exact ordinary initial+all1200 M2seed3 state/event/RNG parity against preserved R1j reference, reusing the existing before trace rather than running another control. A new after-additive run is scheduled only after source/contract review and focused checks. New presentation-only fields may be separately named in an explicit reviewed comparison projection; every existing state/global/object field remains exact and raw outputs are preserved. No normalization/removal of preexisting world, floor, RNG, event or actor data. If the current oracle already excludes this actual presentation sidecar, retain that existing boundary instead of inventing a schema revision.
- The actual WK67 test must remain41502108308bff1fb5b32c16738f9e6e8b688f9c6e31cb503502718d87374907, including the first-enemy update300. No seed/ID/timer exception or new baseline.
- First owners report focused readiness and exact field/state boundary/diff to11/root. Root then schedules the one bounded additive parity run; do not launch full heavy/runtime jobs concurrently. Native before capture is complete; no GPU work is needed merely to add data fields. The final integrated W3 quick/screenshot/perf gates remain mandatory after actual rendering/gameplay implementation.

Commands (from repo root, PowerShell):
Use .venv\Scripts\python.exe for focused tests and tests/test_wk67_ai_boundary.py. Exact parity wrapper/manifests come from11/12 after the frozen source/schema review, not invented CLI flags. Root serializes tools/qa_smoke.py --quick at final W3 integration. Assets are not changed; asset validation is required if a later explicit asset/manifest change occurs.

Report back with:
- Files/diffs/hash, exact new primitive field/sidecar boundary and required owner review
- Commands/exits, focused actual-producer controls, memory/reset limits and exact WK67 result
- Proposed one-run independent parity comparison/reuse of preserved R1j, with no old fields dropped
- Own validated wk155_smooth_motion/r2_additive_projection log; local Codex fallback/no SDK receipt

Send order:03(high intelligence) owns projections/bookkeeping;05(high intelligence) owns minimal Guard/transfer metadata in disjoint entity paths;11(high intelligence) independently verifies exact ordinary-state and projection semantics. No renderer, path or separation implementation until this additive phase is accepted.

Runtime coordination:03 and05 write disjoint owned paths, agree transfer notification API explicitly, and freeze combined source before any game-import tests.11 reviews exact new presentation-only state boundary before any oracle extension. Root schedules the full1200-step additive parity run only after focused/source/schema review. No competing runtime or edit of pinned inputs during a run.
