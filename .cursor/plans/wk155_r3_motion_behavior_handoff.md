# WK155 R3 — Displayed motion, legal routes and bounded crowd force

Status: RELEASED2026-11-01 after independent R2 ordinary-state/new-value acceptance. Start from complete frozen additive archiveb5a8e5a2cad26ce1c21c1e1f6563a28ba88420228078fd66a9462840a0d61fef (374members). Only the disjoint owner scope below is released; integrated after/runtime gates remain root-scheduled.

Task: Make units animate their actual displayed travel, face combat consistently, and move through routes/crowds without the measured defects.

Scope:
-09: shared render-only gait/facing/strike resolver and both native unit paths, using accepted primitive projections and one latest actual-step own/ground window. Preserve W1 feedback/W2 anchors/depth/occupancy/picking.
-05: explicit nonhero octile/string-pull goals/cache/replan work and reproduced Guard-home fix, preserving normal hero defaults and strict movement contracts.
-03: enemy-present separation phase2 under the accepted exact radius/cap/cadence/safety policy.
- Out of scope: other waves, hero smoothing by default, balance retuning, provider/assets/art re-export, replay rebaseline or release/git changes.

Files you MAY edit:
-09: game/graphics/** and narrowly scoped meaningful motion/strike tests; own evidence/log.
-05: game/entities/** and game/systems/** only for declared path/goal/caller work; focused tests; own evidence/log. Do not edit03 separation source concurrently.
-03: game/systems/separation.py, narrow required engine/sim phase state/contracts and focused tests; own evidence/log. Explicit cross-owner assignment for separation;05 reviews gameplay consequences.
- Shared files/API changes must be agreed before writes.12 owns shared measurement/capture tools.11 owns QA profile/oracle checks when separately dispatched.

Files you MUST NOT edit:
- Other owners' source/tests without explicit coordination, AI/providers, assets/config/release metadata, fixed digests, historical raw/archives/locks, other logs/PM hub. No pinned input edits during a runtime job.

Acceptance:
- Use immutable accepted threshold file wk155_threshold_lock_accepted.json SHA4ed449bf7b77c8fed5c76a85f21d16df07b2074a2c59fc28e6c97e632efdeca7 and the actual accepted R2 source reference. No threshold changes based on after results. Preserve all before censors, primary original12 native actors and producer-verified incidental births.
-09 follows the actual before art table b867a4a9... and staged implementation_handoff.md, with finite Wizard/Cleric hold decisions from the final before review. Live gait advances min(norm(displayed own delta),norm(displayed ground delta))/stride with fractional accumulation; pure shove/stuck/repeated pause does not walk or turn. Ordinary clip switches and Collector walk/return retain phase. Deterministic gait uses completed sim-ms with own-motion gating, separately declared from live distance gait.
- Valid combat target/pending windup has facing priority; ordinary movement uses three distinct actual samples,0.5px deadband and150sim-ms dwell. Do not treat an arbitrary building target coordinate as proof of a committed strike. Use actual available semantics or flag a concrete missing primitive before guessing.
- Ground and own totals share the actual latest consecutive-step window and blend. No future extrapolation, second trailing filter or optional reversing-heading mean. Body/overlays/bars/picking use one ground pose. Preserve forced snap/reset/hidden/layer/session/identity behavior and W1 expiry/ghosts.
- Each real strike uses the conservative single-hit segment pool. Hero/Guard landed evidence begins at impact; enemy anticipation maps to actual windup and reaches impact only on landed evidence. No merged-sheet spill, invented hit, bow Guard, hurt restart or full-cooldown freeze. Handle0valid timestamps, skipped events, cancel/pause/speed changes and missing/unmeasured art honestly.
-05 follows evidence/wk155_gameplay_preparation/r1l_path_handoff/handoff.md. Guard-home allthree cases must arrive within9000/12314/13251ms. Other M1 cases remain legal/reachable within frozen bounds. Preserve None(deferred) vs[](failure), budgets8plans/8000expansions, partial-prefix progress/no-space retries, deterministic ties and strict supercover footprint/corner checks. Nonhero mode/cache keys must be explicitly isolated from unchanged hero defaults; diagonal edge cost stays1.414, so admissible octile uses that exact cost. Existing guarded hero-vs-Enemy trim is already present; do not duplicate it.
- Record path length/outcomes/expansions alongside actual progress. A planner route is not an actual movement trace. Ranged e66 wait remains bounded endpoint/budget/topology attribution; no inferred entombment or larger search budget/new cohort. Any claimed CPU improvement needs existing isolated benchmark evidence on matched input, not timing during correctness capture.
-03 uses accepted before-only policy_recommendation.json and PM pre_source_policy. Hero-hero/unmeasured pairs16px; other known pairs use declared body-proxy sums. Fixed16px endpoint overlap remains a transparent diagnostic; the policy-aligned hard rates are431/350414(seed3),359/350935(seed11). Radii are crowd proxies, not demonstrated floor colliders.
- Ordinary force uses declared smoothstep and aggregate cap min(120*dt,0.3*sum(norm(qualified own phase delta))) since prior scheduled opportunity. Consume on zero-force/veto/attack-skip, no banking/speed minimum. Stable alternating halves at20Hz gives10opportunities/s; missing previous checkpoint zero/unknown. Collector completed late movement is counted at the next phase. Keep exact no-enemy legacy branch and actual WK67 first-enemy tick300 unchanged.
- Preserve bounded W2 exact-coincidence/recovery safety separately; a coincident neighbour cannot uncap unrelated force. Ordinary+exception attribution and legal slide/veto must be observable with exact denominators. Verify actual committed swept segments, not merely accepted endpoints. Do not call a single ineffective nudge successful coincidence resolution; retain real progress/latency and physical bounds.
- Pending authoritative enemy windup skips ordinary pair force; no future hero swing/cosmetic/cooldown inference. Keep Guard damage policy unchanged.
- Simulation must never read DTO/render caches or presentation own/ground history to make decisions. If a real-transfer marker or new phase history is used by physics, classify that actual fact/state as authoritative for the new source and include it in the ordinary state contract; do not keep it hidden under R2 presentation-only exclusions. R2 proof remains an immutable statement about pre-physics source. Coordinate exact transfer-fact API/classification with05/11 before runtime, keeping all clocks/RNG deterministic.
- Source-qualified geometry/progress/exposure and all locked per-seed scalar/policy-overlap ceilings must pass. Reduced roster/exposure or early deaths are not an improvement. Preserve the accepted W2 fixed30 gameplay cohort as before and run the same after set once when combined source freezes; do not tune to casualties.

Commands (repo root, PowerShell):
Use .venv\Scripts\python.exe for focused controls and actual tests/test_wk67_ai_boundary.py. Owners coordinate source freezes/test lane; no edits to a run's inputs. Root/11/12 schedule the combined finite after measurements, mandatory tools/qa_smoke.py --quick and quiet stress rawp10>=40 separately. Asset validation only if an explicitly approved asset/manifest change occurs; none is released here. Visible changes require actual native PNG inspection/fix/recapture; retain missing slots and per-alias limits.

Report back with:
- Exact files/API/state classification and owner cross-reviews
- Focused commands/exits, raw improvements/non-regression evidence and canonical digest
- Readiness for single combined after source freeze; no unsupported FPS/footplant/all-kind exposure claim
- Own validated wk155_smooth_motion/r3_motion_behavior log; local fallback/no SDK receipt

Dispatch after R2 acceptance:09(high intelligence) render paths,05(high intelligence) routes/Guard-home,03(high intelligence) separation.11 independently checks combined controls/after metrics after owners freeze;12 owns shared harness adaptation/capture runtime. No automatic source release by this draft.

R2 acceptance: final_review.md SHA23af796bbe13dc6aaaa700f6ed82d1870321743998631cc3489be4c9f2b3044d. R3 is an intentional movement/render change; the R2 pure-data proof remains immutable for that earlier source. If a previously render-only actual-transfer marker becomes a physics input, document the new authoritative classification/ordinary contract explicitly before runtime. Do not silently carry its R2 exclusion into a new determinism proof.
