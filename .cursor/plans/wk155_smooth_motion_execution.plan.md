# WK155 / W3 — Smooth motion preparation

Status: W2 accepted at finalR36; boundary logs rolled and R1 tooling promotion/finite fixture and observer validation released in `wk155_r1_measurement_handoff.md`. Game behavior and full baseline batch remain held until the concrete next PM releases. The authorized roadmap remains the scope. Before reference: `evidence/wk154_qa/accepted_w2_source.zip` (SHA76bc6586b2635c03795f9eed87967074c29c2c5bb26dbbb164d40ee22a1387e2), with acceptance in `accepted_w2_validation.json`. No git, release version or provider actions are authorized.

## Corrected pre-motion reference

R1g/R1h discovered and fixed actual native-noise nondeterminism in precomputed underground floor heights. The current explicit before reference is **W2 plus deterministic-floor correction**, archive `evidence/wk155_measurement/r1h_reference/w2_plus_deterministic_floor_pre_motion_source.zip`, SHA9338f4677b1e9e487177c6cf566da692bc7ff2a18ffc0b3025a3524ff8726f1a. Exactly one original runtime file changes (`game/underground.py`, fe110fe8…); the other372 and the original accepted W2 archive remain intact. Surface bytes, layout, RNG and WK67 match the corresponding original fixture; underground cosmetic heights intentionally acquire stable data. The sole height reader is dormant, so no renderer feature is restored. This is a documented reliability prerequisite, not W3 motion behavior or permission to rebaseline the replay. Installed43focused tests pass; final W3 full quick remains required. R1i normal-launch initial states match, and R1j independently proves exact initial plus1200state/event/RNG equality for fixedM2seed3 on this reference. R1k accepted proof-bound M2seed3 descriptive eligibility/metrics and399 source-qualified ranger intervals (zero illegal/unknown); raw flags/thirteen removal censors remain intact. The corrected60step instancedNormal closeup prefix passes actual framing review after one L1_chase span10→12 correction (22latestPNGs inspected, all12kinds have readable samples). This is framing readiness, not complete motion/footplant evidence. R1l now releases minimum existing-hook retention/R0/M3 wrapper and the remaining fixed before batch; seed3 full neutrality/capture is reused. The complete bounded before/threshold packet is now accepted at `wk155_threshold_lock_accepted.json`; R2 releases additive presentation projections/metadata only, with ordinary gameplay parity before renderer/path/separation consumption. All per-alias native limits remain part of that acceptance.

## Outcome and constraints

Units animate in proportion to their actual displayed travel, keep a stable combat facing, and play distinct readable attack segments. Crowds and nonhero routes should improve by measured criteria without changing the pinned WK67 behavior. Preserve W1 feedback and W2 legal placement, relocation revisions, depth, interior transitions and height alignment.

Preparation correction from03: the actual canonical WK67 trace first contains an enemy on update300. Enemy absence must be checked against real phase ordering; it is not a blanket guarantee that all enemy-gated changes are digest-inert. Exact unchanged digest verification is mandatory.

Normal hero path smoothing remains off. Do not use fixture-specific identities or seed exceptions. Jaimie explicitly authorized W2 corner-cutting correction and a validated replay rebaseline; use the final accepted W2 expected hash once QA records it, preserving the historical b7396134 trace as evidence. W3 is not separately authorized to rebaseline unrelated behavior. The roadmap's enemy-presence condition remains a production behavior boundary, not permission to conceal divergence.

## Sequencing and ownership

1. Agent11/12 establish movement measurements on accepted W2 before behavior edits: reversing headings, progress, jerk, route length, separation displacement and animation phase per traveled tile. Declare fixed seeds, populations, duration, sampling definitions and thresholds before collecting after results. Keep idle actors, attacks, forced relocation and intentional interiors separate. Preserve raw traces and denominators.
2. Agent09 owns render-only distance phase, facing hysteresis and attack segment selection in both render paths. Agent15 consults existing sheet segment metadata only; no sheet re-export in W3. Agent03 consults fixed-clock and DTO contracts. Reset interpolation/phase history appropriately on exceptional relocation, layer change, reuse and new session; ordinary clip switches must not reset walk phase. Pause and deterministic capture behavior remain explicit.
3. Agent05 owns enemy/guard/collector path optimizations, guarded hero-versus-enemy backtrack trim, tile-keyed goals and replan cadence. Preserve `None` deferred versus `[]` attempted failure, geometry legality, W2 reachability and no-space retries. String pulling needs supercover checks through every traversed tile and building corner; no diagonal shortcut through a footprint. Compare paths, expansions and real runtime before calling it an optimization.
4. Agent03 owns separation phase2, retaining the no-enemy legacy path. Use measured sprite bounds to choose documented radii, smoothstep falloff and a bounded displacement relative to an actor's own movement. Preserve W2 legal-push veto, coincidence resolution and fair trapped-unit recovery. Mid-attack skip semantics must match actual W1 windup/attack state. Agent05 reviews gameplay consequences; Agent10 reviews performance evidence if needed.
5. Agent11 independently checks metrics, scripted 0/1/2/4-tick render schedules, seeded default-AI outcomes, pinned digest and quick QA. Agent09 supplies real FAST melee/movement captures and inspect/iterate evidence. Agent12 owns any shared telemetry/capture tool edits.

The four-slot local team is scheduled dynamically; agents work on disjoint ownership and source freezes are explicit. Quiet performance runs use one GPU job and no competing heavy tests. Ordinary correctness captures are labeled accordingly.

## Planned implementation boundaries

- Distance phase uses actual blended position deltas and a documented per-kind stride; subthreshold motion is idle. Deterministic capture mode uses the declared tick-derived equivalent. A separation shove must not create a false walk direction or restart an attack.
- Facing uses target-first combat orientation, roughly three samples of stable heading, a small movement threshold and a minimum dwell in the relevant presentation clock. Confirm both pause and speed-tier effects rather than assuming wall-time and sim-time are interchangeable.
- Attack segment tables record start, length and impact frame for every class. Choose variants from existing trigger sequence, align playback to the real cooldown and actual impact event, and avoid a hurt frame restarting a swing. Keep damage timing authoritative in simulation.
- Optional reversing-heading smoothing is deferred unless baseline traces show a remaining visible need after primary fixes. It must be bounded, reset on relocation, preserve collision presentation and never become exponential trailing.
- Add the ranger rest-stability scenario to quick QA only through11, with runtime recorded. Movement thresholds require evidence, not relaxed post hoc assertions.

## Carried owner finding

W3-GUARD-HOME (Agent05, required movement caller follow-up): the W2 gameplay handoff reports that a guard without a combat target can set MOVING toward home and return before executing movement. Reproduce the default-AI branch after W2 acceptance; expected behavior is actual progress along the already-legal home route, then ordinary arrival. Keep threat/target selection and combat policy unchanged. Fix within05's guard goal/replan work only if reproduced, with a no-target real-step regression and an enemy-engagement control. Do not count a stationary guard as successful movement exposure in W2's soak merely because its state says MOVING.

W3-RANGED-APPROACH (Agent05, bounded attribution within the existing nonhero replan scope): R34 full-opening H8 seed67 SkeletonArcher e66 retargets from a destroyed guild to the castle and remains on legal ground for the recorded148461–154479ms interval, with failed paths and no attack. Defeat censors the interval; it proves neither later progress nor a reachable-target defect. Carry `evidence/wk154_engine/final_r34_finite_health/review.md` and its raw actor readback. Before claiming a fix, obtain only the necessary passive endpoint/termination/topology attribution in the declared movement work. Preserve budgets, ranged policy, legality and seed-independent behavior; do not create a new broad cohort or infer entombment from stationary intent.

## Standard owner handoff at release

Task: Implement the assigned W3 motion improvement and demonstrate its effect against accepted W2.

Scope:
- In scope: assigned items above, minimal coordinated seams, focused regressions and scoped evidence.
- Out of scope: other waves, hero path smoothing by default, digest rebaseline, balance retunes, provider integration and release/git actions.

Files you MAY edit:
- Your owned source paths after PM dispatch; narrow focused tests, your own log and evidence under `.cursor/plans/evidence/wk155_*`.

Files you MUST NOT edit:
- Other owner source or logs without explicit coordination; PM hub; historical accepted archives; version metadata or fixed digests.

Acceptance:
- Required before/after measures improve or preserve their predeclared bounds; native images show the expected effect; no W1/W2 regression.
- Record exact commands, exits, hashes, measurements and limitations. Local Codex fallback has no SDK receipt; never invent one.

Commands (from repo root, PowerShell; PM serializes the final integrated gate):
```powershell
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
.\.venv\Scripts\python.exe tools/validate_assets.py --report # only if assets/manifests changed
.\.venv\Scripts\python.exe -m pytest tests/test_wk67_ai_boundary.py -q
```

Report back with:
- Files touched
- Commands run and exit codes
- Own agent log path and sprint/round entry
- Before/after evidence, native capture locations and follow-ups/risks

No commands or measurements in this preparation are claims of completed W3 work. Add the concrete PM hub round and mandatory boundary log rolling only after W2 acceptance and source archive.

## PM contract decisions prepared during W2 R32

These decisions settle implementation choices; they do not release W3 source before W2 acceptance.

- Adopt03's proposed seven primitive DTO projections and bounded three-sample own-motion history, plus the optional timestamped previous-ground XY sample selected in `wk155_motion_projection_decision.md` for actual latest-step alignment when multiple ticks drain. Bookkeeping stays outside gameplay decisions, AI views and digest state; additive projection work must prove unchanged gameplay before renderer consumption. Use the existing blend window for displayed ground and own-motion totals. Do not add another trailing interpolator.
- Facing dwell is150 simulation milliseconds, with actual distinct samples and the declared movement deadband. Locked windup/valid combat target takes priority; pause freezes presentation time. Deterministic gait uses completed simulation milliseconds, preserving its explicitly time-based capture branch; live gait uses actual displayed own travel. These are different declared policies, not a claim of identical phase across unlike visible paths.
- Use15's single-strike eligibility table as the initial art pool. Melee guards use sword segments0/1 only. Exclude combo/beam variants whose suffix contains additional apparent strikes or no clean hold. Preserve and label the existing rogue bow-art mismatch until W6. Hero and guard landed strikes begin at the impact pose; never invent anticipation after damage. Enemy windups use their authoritative start/deadline and require the landed event before displaying impact. Native review decides uncertain wizard/cleric hold poses within that contract.
- A zero-own-motion ordinary separation cap must not disable the existing exact-coincidence escape or trapped-unit recovery. Keep those narrow safety exceptions at their accepted W2 bounds and report their displacement separately. Do not add a general speed-derived minimum. Keep the no-enemy branch exact, and verify the canonical last tick that first contains an enemy. On the shipped20Hz simulation, alternate halves give each actor10 ordinary applications/sec; report that actual rate. Baseline measurements must settle any displacement accumulation detail before source release.
- The first dispatch after W2 acceptance is11/12 measurement protocol preparation and accepted-source baseline, in parallel with03/05 read-only contract mapping and09's remaining art/stride choices. No tuning from after-results or casualty quotas. Required measurements need clear denominators and finite scenarios; do not expand into an unrelated telemetry framework.

During the final W2 gate window,12 may prepare **uninstalled tooling drafts under `.cursor/plans/evidence/wk155_measurement_preparation/drafts/` only**, using the reviewed finite protocol and current source contracts. Static syntax/AST validation is allowed. No production/tool/test/asset edit, game import, simulation, capture, benchmark or claimed baseline is released by this preparation. Promotion into `tools/`, actual fixture validation, accepted-W2 baseline and threshold locking remain separate post-acceptance dispatches. This uses the gate window without changing its frozen source.

The same restricted gate-window preparation permits11 to draft the independent M2 state/event neutrality adapter under `.cursor/plans/evidence/wk155_qa_preparation/drafts/` only. Reuse existing simulation serialization contracts where adequate and state the exact coverage/exclusions; do not introduce a general serialization framework. It must be independent of the observer's derived metric records. Static validation only, no game imports or runs. Runtime neutrality, controlled transition coverage and baseline approval remain post-W2 gates.

## R2 accepted / R3 implementation released

R2 pure-data sourceb5a8 (374members) passes exact ordinary initial+1200state/event/RNG comparison to preservedR1j; independent new-value proof joins30,485records with zero vector error and accounts for every push/reset/censor. Focused69pass/1historicalskip and WK67 unchanged. R3 now releases09 rendering,05 nonhero routes/Guard-home and03 separation under the frozen threshold lock. Current gameplay/render implementation and all combined after/native/perf/fullquick gates remain in progress; this is not W3 completion.
