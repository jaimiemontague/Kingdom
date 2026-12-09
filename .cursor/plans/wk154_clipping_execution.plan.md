# WK154 / W2 — Clipping execution preparation

Status: **ACCEPTED** at final R36 after the complete quick/assets gate. No git/version action was performed. Historical checkpoints below retain their original chronology.

User decision: Jaimie approved fixing all building corner-cutting and updating the expected replay baseline after validation. The old immutable-hash constraint is superseded only for this documented physical-correction scope. Preserve old evidence and validate repeatability/task outcomes before QA records a new expected hash.

Latest checkpoint: W2 accepted at final_r36:3,122passed/5historicalskips/1H6xfail, all15quick stages including13scenario profiles, assets0errors/46warnings, source drift[]. Complete373-file runtime archive and695-pin gate provenance: `evidence/wk154_qa/accepted_w2_validation.json`; accepted source SHA76bc6586b2635c03795f9eed87967074c29c2c5bb26dbbb164d40ee22a1387e2. R34 fixed30current/30reusedW1, both35-minute physical runs and quiet45.5rawp10 measurement, plus explicitly reused R33native400, received bounded independent acceptance. Exact replay41502108308bff1fb5b32c16738f9e6e8b688f9c6e31cb503502718d87374907. Seed41/67pressure, geometry/support exposure gaps and one legal endpoint-censored archer wait remain disclosed/carry-forward items. W3 is next; W4-W10/safeWD remain outstanding.

## Outcome

Units leave and approach buildings at legal perimeter locations, cannot be pushed permanently inside footprints, and render with a consistent ground anchor and occlusion. Inside-building heroes use a door transition and occupancy indicator. Terrain pads line up with their actual footprints if the reported row mirror is confirmed. Preserve W0 and W1 feedback, default AI, deterministic WK67 with the explicitly authorized validated physical-correction rebaseline, and all pre-existing work.

## Evidence and sequencing

### R28 product decision before the next fixed cohort

PM accepts Agent02's narrow recommendation: retire only the original-five H8 minimum of four hero deaths from future acceptance, without a replacement minimum. R22's measured mean3.0 remains a **historical failure of the then-retained [4,6] protocol**. This decision follows the R22 evidence and precedes the next consolidated r26-production cohort; it is not claimed to precede all observed data.

The old minimum penalizes the intended improvements when legal movement and appropriate self-defense let more heroes survive. It must not motivate damage tuning or restoration of unsafe paths. Preserve the original-five H8 upper bound of6 and win/clear requirements, the H10 band, all expanded clear/castle comparisons, worse-mean/new-maximum causal review holds, actual attack/damage delivery, valid target identity/layer and movement/commitment checks. Broad loss of pressure still requires product review; zero casualties alone is neither a pass nor a failure. A dead party followed by tower cleanup remains a material tail, not healthy hero victory. No other threshold, seed, workload, source or balance parameter changes.

Final W2 product acceptance still depends on the fixed results and their causal review. This is a scoped product-policy decision under Jaimie's delegated implementation judgement, separate from the authorized physical replay rebaseline.

W0 locked-resolution WK150 spot proof captured 20 PNGs/1200 ticks. All 105 Fervus candidate rows use the new prefab. Nine geometric overlaps across four heroes remain; these are neither nine confirmed pixel clips nor a full audit. Evidence is under `evidence/wk152_integration` and `docs/screenshots/wk152_clipping_spot_locked`.

1. 03 (high) and 05 (high) investigate and implement physical placement/separation/endpoints in disjoint ownership. They agree one deterministic legal-perimeter helper before duplicating geometry. 09 (high) prepares renderer depth/foot/height tests independently.
2. 09 captures depth/bin and heightmap A/B in the real Ursina path before choosing defaults. No unconditional depth-state flip from headless tests alone. Preserve W1 instanced ghost/FX depth behavior.
3. 11 (medium) builds an independent clipping ratchet and full WK150 classification, then the long movement/entombment soak. 12 (medium) owns shared capture fixes if the locked framebuffer wrapper needs promotion.
4. Final native inspection, digest/balance tests, 35-sim-minute soak and quick QA precede acceptance and W3 release.

## Tickets and ownership

| Ticket | Owner | Reproduction / actual | Expected and acceptance |
|---|---|---|---|
| W2-EXIT | 05 | Leave a width>=3 building using centre+one tile; create guards/collectors/givers or defend/work/retreat targets | Deterministic legal perimeter slot, varied by stable identity and per-building counter; apply changed route only when legacy point is illegal. Existing legal two-wide exits remain identical. Include Cora's temple in WK67 analysis. |
| W2-PUSH | 03 | Separation pushes a unit onto a blocked footprint or exactly coincident pair remains locked | Reject/slide illegal pushes using shared blocked geometry; deterministic coincidence tie-break; bounded periodic eviction to nearest free tile; command placement evicts exposed occupants. Skip intentional inside/captured entities. No W3 crowd-radius/falloff changes yet. |
| W2-PATH | 05 | A* starts inside a footprint, goals lie inside a footprint, diagonal corners cross buildings, no path returns repeatedly | Escape/remap only failing cases with deterministic ordering; preserve reachable paths and W0 valid-ingress regressions; bounded recovery instead of permanent freeze. Full corner correction is authorized, with validated replay update. No hero smoothing. |
| W2-DEPTH | 09 | Tilted transparent sprites slice building facades or appear on roofs | Captured per-pixel depth/bin/feet-anchor comparison chooses a tested default; alpha discard, units and prefabs draw coherently; selected hero remains identifiable. Per-kind art foot row adjusts bars/labels/picking consistently. |
| W2-INSIDE | 09 | Resting/shopping heroes remain pinned on facade | Door fade to hidden body plus building occupancy indicator; selected/occluded exterior heroes use bounded depth-tested silhouette; overlays obey documented exceptions. D2 explicitly reverses WK129. |
| W2-HEIGHT | 09 | Asymmetric world height samples and flattened pads allegedly mirrored in rendered row mapping | First prove mismatch with asymmetric fixture; repair renderer sampling only, preserve generated heightmap bytes/worldgen RNG. Footprint-flatness regression and before/after native images. |
| W2-QA | 11 | Old audit mixes intentional interiors, physical overlaps and visual occlusion | Headless ratchet by building and unit kind, zero target for temples; independent full image classification; movement soak proves no persistent entombment. Count thresholds may only improve unless PM reviews evidence. |
| W2-ZERO-INSTANCE | 09 | W1 real presentation-reset capture retains one base warrior and HP bar after all unit lists are empty; W1 ghost/effect counts are zero | Verify existing instance-count-zero semantics and hide/show lifecycle. Empty unit batches render no stale body/bar; repopulation restores correct batches. Include native before/after reset proof. This is separate from W1 effect cleanup and is not a claim about the full new-game UI. |

## Owner boundaries and constraints

- 03: `game/sim/**`, `game/sim_engine.py`, minimal command-time placement hooks in owned facades. 05: `game/entities/**`, `game/systems/**`. 09: `game/graphics/**`. 11: QA tools/tests/scenarios;12: shared tooling. All may edit focused WK154 tests, their own logs and scoped evidence.
- Any necessary AI caller change goes to06 or is explicitly coordinated, narrow and reviewed by06. No owner rewrites another owner's source or log.
-06 owns repair-only defense/retreat callers in `ai/behaviors/defense.py`, the shared `movement.py` no-space fallback, and the required subsequent `recovery.py` retreat destination overwrite. Preserve target/threat/potion/state policy and legal legacy destinations. Failed destination queries need bounded sim-time retry; simply clearing the goal is insufficient. Agree05's bounded query helper before source application.
- Deterministic candidate ordering and stable IDs only. No wall-clock/global RNG. Preserve the old pin and trace as evidence; Jaimie explicitly authorizes the scoped corner-cutting rebaseline only after repeatability and task-progress validation. Unrelated changes remain prohibited.
- Do not reduce tree density/grass, change worldgen layout, add GeoMipTerrain, tune combat stats or expand into W3 smoothing. B17 changes only after proof.
- Preserve W1 windup cancellation and projectile/effect visibility on placement/eviction/layer changes. Moving an entity cosmetically must not invent a hit, death or impact.
- Forced relocation must reset the entity's display interpolation anchors where needed. W1 preserves tick/blend while paused, so paused command-time placement must show the new legal position immediately rather than blending from an old point inside the footprint until resume. Ordinary movement interpolation and historical effect coordinates remain unchanged.
-03 may add the read-only `UnitDTO.inside_building_id` projection from the actual stable building identity for09's occupancy/fade logic. No simulation-state mutation, new event or digest change is needed.
- Preparation findings require explicit verification: current separation may mix captured/cross-layer units; surface eviction skips intentional interiors, captured and underground entities. Tax collector starts at the castle center and peasants use center-based work/idle routes, so trace indirect WK67 changes before applying unconditional periodic eviction. Never add seed- or hero-ID-specific exceptions to preserve a digest.

## Standard handoff

Task: Implement the assigned W2 ticket so units occupy legal ground and render in the right place.

Scope:
- In scope: assigned tickets, minimal coordinated hooks and focused regressions.
- Out of scope: other waves, digest rebaseline, optional hero smoothing, balance retunes and release/git changes.

Files you MAY edit:
- Your owned paths above after explicit PM dispatch; focused WK154 tests, your log and evidence.

Files you MUST NOT edit:
- Other owner sources without coordination, other logs, PM hub, release/version metadata.

Acceptance:
- Meet ticket acceptance and inspect native screenshots for visible work; headless tests alone do not accept Ursina graphics.
- Record exact commands, exit codes, evidence and unresolved limitations. Use local Codex fallback; no SDK receipt is applicable.

Commands (from repo root, PowerShell):
`.\.venv\Scripts\python.exe tools/qa_smoke.py --quick`
`.\.venv\Scripts\python.exe tools/validate_assets.py --report` (assets/manifests changed)
`.\.venv\Scripts\python.exe -m pytest tests/test_wk67_ai_boundary.py -q`

Report back with:
- Files touched
- Commands run + exit codes
- Agent log path + sprint/round entry written
- Any follow-ups / risks

GPU captures and full gates are serialized by PM. Long soaks use fresh subprocesses per seed with SIM_SEED set before imports. Exact capture/soak commands are recorded when scenarios are ready, not invented as already executed.

Additional W1 evidence routed to09/W2: `W2-RUBBLE-GROUND` — synthetic house rubble has three brown nodes but no clearly visible pile on its site, while masonry and a real housecollapse pile are visible. Existing height sampling occurs at footprint center before scattering low fragments. Investigate per-fragment ground anchoring/slope; B17 is not yet proven causal. Preserve fragment count/lifetime and capture before/after.

Preparation evidence for W2-HEIGHT:09's pure asymmetric probe (`evidence/wk154_render/height_alignment_probe.json`) confirms that mesh and height query agree with each other but both mirror the authored simulation rows. A north flat pad at13 is sampled48.5–57.5 at its intended location and13 at the mirrored location; source heightmap hash is unchanged. Repair must keep mesh/query/winding/normals/fog-UV mappings consistent, then pass native before/after proof. This is not yet an implemented fix, and no GeoMip rewrite is authorized.

## Integration checkpoint

03's owned implementation is applied and frozen:94 focused tests pass, combined03/05 WK67 has10 passes and the exact pinned seed3 digest, and root verified all ten03 final hashes plus the unchanged digest fixture. See `evidence/wk154_engine/implementation_result.md` and `final_source_hashes.json`. This does not accept W2 as a whole.

05's shared query and entity changes are applied. Its expanded run exposed three builder regressions under diagnosis; preserve isolated versus combined behavior and do not weaken assertions.06 is released to integrate the narrow AI callers against the tested query seam while05 handles those owned failures.

05 subsequently found four new/replacement builder creation paths in owned `NeutralBuildingSystem` that bypass the engine spawn hooks and still start at the castle center. These required W2-EXIT integrations are authorized through the same pure spawn preflight/commit API, preserving failure ordering and avoiding resource/RNG consumption on rejected placement. Recheck the unchanged lifecycle deadlines after repair; evidence-only clock/frame wrappers are diagnostic, not acceptance substitutes.

09's terrain orientation, empty-batch lifecycle and relocation consumers are applied, with55 initial focused checks reported. Native depth/feet/height/reset comparisons are underway; interior, selection and rubble proof remain required. No performance claim is made from captures running alongside correctness tests.

11's final movement fixtures use predeclared seeds3 and11,35 simulation minutes each. Before measurement,11 must record fixed population targets, replenishment cadence, gold and castle protection. Keep actual actor/building exposure in the report. These fixtures prove movement/recovery under sustained load, not organic kingdom survival. Native400-shot classification remains separate from the headless geometry ratchet and long soak.

W3 has a preparation document only (`wk155_smooth_motion_execution.plan.md`); its source remains unreleased until W2 acceptance/archive and boundary log rolling.
