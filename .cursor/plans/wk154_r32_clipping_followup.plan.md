# WK154 R32 — Remaining physical and sprite-wall defects

The fixed R30 runs completed without source drift:30 gameplay cells, two35-minute physical soaks, and400 native images. They are diagnostic evidence, not acceptance. All historical output remains immutable. No new broad measurements until this round's corrections are consolidated.

## Concrete tickets

| Ticket | Owner | Actual | Required result |
|---|---|---|---|
| R32-RALLY-BIRTH |05| An exact frozen105-second prefix captures Warchief Rally constructing Goblin e533 at104650ms inside existing farmb175. Actual constructor stack and resolved-event IDs match the original soak prefix. | Existing bounded legal-birth preflight at the actual producer; legal coordinates/RNG/counts/timing unchanged. No illegal construction or false IDs/counts on no-space. Preserve current rally phase/cap; H6 rearming remains W8. |
| R32-POI-BIRTH |03| `_on_poi_combat_triggered` uses POI-center ±16px, necessarily inside its2x2/3x3 footprint. Finite seeds67/83 show corresponding blocked starts, but historical call stacks were not retained. | Narrow engine-consumer repair after explicit release: actual event-producer regression, legal current geometry, no-space and duplicate-event/lifecycle behavior. Do not silently leave a combat-triggered POI with missing defenders or duplicate rewards. |
| R32-PATH-ATTRIBUTION |03diagnosis,05implementation if needed| Seven legal-anchor waits in full-opening seeds11/53 have attempted path failures before later acquisition. Direct steps first hit goblin-camp/spider-nest edges. No deferred-budget outcomes; per-attempt termination reason is absent. | Exact frozen prefix diagnostics only: seed11through127500ms,53through93000ms; five actors, passive planner return/cap/budget/endpoint/topology details and matching original prefixes. Distinguish legitimate failed route from repeated reachable-target stall before proposing a repair. No cap retuning or new seeds. |
| R32-BILLBOARD-WALL |09| Legal feet at+.125tile clearance still produce cleric/ranger head truncation. Actual camera basis, house triangles and eroded common opaque art cores show the tilted upper quad entering the wall. Shots119/139/159/178 are confirmed visual defects;19 remains uncertain. | Render-only native A/B using depth from camera-ray intersection with a vertical plane through the foot, preserving screen XY/UV/size and true depth occlusion. No blanket depth disable or through-roof bias. Inspect front/east contacts, open ground, genuine rear occlusion, temples/interiors and both renderer modes. |

Lethality/pressure currently looks acceptable: all30 original waves clear with surviving castles, maximum hero losses6, and original-five H8/H10 means4.2/3.6. Product approval remains held for the path/birth findings. The previously declared H8 minimum retirement is not needed to pass these original bands. The physical runs have zero temple/terrain overlaps; one10.4-second farm birth closes by removal/death, not escape.34 other overlaps are confirmed builder castle returns and two are initial collector departures. Seed11's occupied-slot retries leave Lunord absent for three sampled minutes; disclose actual exposure.

## Released source lanes

09 may preserve all R30 preimages and develop the six-file candidate: `game/graphics/unit_billboard_depth.py`(new), `instanced_unit_shader.py`, `instanced_unit_renderer.py`, `ursina_sprite_unlit_shader.py`, `ursina_renderer.py`, and `unit_ground_anchor.py` if needed. Optional depth uniform defaults off for other shader users. Preserve alpha rejection, selected silhouette, interior fade, feet, screen-space picking/bars, ghost/projectile contracts and depth-write policy.09 has the sole native GPU correctness lane; no performance claim. Exact animation frame/interpolated pose was not captured in R30, so reconstructed static native scenes must be labeled accordingly.

05 may edit `game/systems/boss_encounter.py`, narrowly coordinated owned helper use, focused rally-birth tests and own evidence/log after reporting the no-space policy. No phase rearming or balance change.03's planner work is currently diagnostic only; POI implementation gets a separate exact release after the consumer contract is reviewed.

## Standard owner handoff

Task: Resolve the assigned clipping defect with bounded, source-bound mechanism and native evidence.

Scope:
- In scope: the named ticket and explicitly released files, focused controls and own evidence/log.
- Out of scope: unrelated tuning, later-wave features, new cohorts, changed replay expectation, providers, Git/version actions and other owners' sources.

Files you MAY edit:
- Your explicitly released files above, scoped `.cursor/plans/evidence/wk154_*` and own log.

Files you MUST NOT edit:
- Other production/tools/assets/tests without coordination, PM hub, other logs and historical evidence.

Acceptance:
- Demonstrate the real producer or visual defect before and after; retain legal-case behavior and genuine invariants.
- Native changes require inspected real captures; source strings and geometry calculations alone are insufficient.
- Consolidate and review corrections before a new frozen final cohort/physical/native/performance run. No seed or casualty fitting.

Commands (from repo root, PowerShell):
```powershell
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
.\.venv\Scripts\python.exe tools/validate_assets.py --report # if assets/manifests changed
.\.venv\Scripts\python.exe -m pytest tests/test_wk67_ai_boundary.py -q
```

Full gates and broad native/runtime checks are centrally serialized by PM. Local Codex fallback has no SDK receipt.

Report back with:
- Files touched
- Commands run + exit codes
- Agent log path + sprint/round entry written
- Any follow-ups / risks

Send order:09(high) render candidate/native proof;03(high) bounded planner attribution;11(high) exact rally-origin prefix, completed; then05(high) rally birth repair. QA11 independent review follows available slots. Root continues second-half native inspection; first200 have five initially uncertain contacts, four now geometrically confirmed. No claim that all400 have been inspected yet.

## R32 implementation releases and review checkpoint

The earlier diagnostic-only restrictions above describe the initial dispatch. Subsequent PM releases are:

- **Rally (05):** omit an unplaceable slot for that one Rally, with no constructor, ID, retry or rearming. Preserve the single existing RNG draw and report actual spawned IDs/count. Frozen candidate has nine producer tests and176 exact legal comparisons. A narrow WK139 test fixture correction changes its unsupported `world=object()` to the supported `world=None`; all30 original assertions remain. Independent review is pending.
- **Navigation (05):** release only `pathfinding.py`, `navigation.py`, `enemy.py`, one focused test and committed geometry fixtures under `tests/fixtures/wk154_bounded_route_progress/`. The exact frozen prefixes proved89 local-cap failures, with reachable strict routes and no shared-budget deferrals. Only retained enemy obstacle routes may consume a deterministic strictly-closer legal prefix from the existing capped search. Default/full paths, caps,8-plan/8000-expansion budget and150/800ms throttles stay unchanged. A partial endpoint is never full arrival or a cached full route. All five captured static-target cases now reach attack range legally; arbitrary mazes needing retreat remain an explicit limitation. Owner report and independent review are pending.
- **POI (03, coordinated05):** release only `sim_engine.py`, the minimal `poi_interaction.py` producer/claim guard, and `test_wk154_poi_spawn_entry.py`. Full-batch legal preflight precedes construction. An engine-owned registry and primitive activation metadata preserve queued-event serialization. No-space keeps one pending encounter, no IDs or partial roster,500sim-ms retry and at most one queued attempt per positive update with fair rotation. Pending/cancelled outposts cannot claim; lifecycle changes cancel. Actual named RNG behavior creates a fresh deterministic sub-RNG per call, so preserve that existing behavior instead of inventing a persistent stream. Owner reports82 focused passes and27 legal preimage comparisons; independent review is pending.
- **Graphics (09):** candidate05 restores ordinary front/east contact readability but fails a new synthetic roof-covered control at82/89 degrees. Do not accept it. The six-file lane is released for a smooth bounded return toward original billboard depth at steep pitches, retaining full ordinary-angle correction. Require finite continuous depth and matched native roof/frontage controls in both backends. Synthetic roof placement is a rendering diagnostic, not a legal navigation position. Preserve all failed candidate evidence.09 retains the sole GPU correctness lane.

PM has now inspected all ten second-half contact sheets (201–400) and all30 corresponding dynamic native-resolution images. Five additional suspected house-front contacts are259,279,319,339,379; metadata binding is pending. Other reviewed frames show no distinct new defect family. First-half09 review plus second-halfPM review covers all400, but review coverage is not an acceptance claim. No broad rerun has been released.

### Independent review follow-up

09's archived-source geometry binding subsequently confirmed all five PM contacts as the same house-front billboard family. At379, rogue04 and warrior01 overlap at the recorded position; do not invent one visible identity. PM's second-half `review.md` and five ledger dispositions now record the binding and missing historical frame/interpolation limits.

The depth correction now stays full through60 degrees and returns by cubic smoothstep to original billboard depth at75.5225 degrees. Candidate06 exposed a legacy60-degree failure because Ursina's existing billboard transform contains a camera offset; candidate07 uses the separately supplied physical ground foot for the corrected plane while preserving XY/UV. PM inspected the80-image bounded-angle comparison: roof-covered controls remain hidden at60/67.5/75.5225/82/89, and frontage/roof crops at the final three angles match the original in each backend. Final ordinary legacy verification remains with09. This is rendering diagnostic evidence, not a replacement for the final native scenario.

QA11/03 identified a concrete navigation lifecycle concern: entering attack range releases the obstacle-route token while newly introduced partial path state may survive.05 is released for a narrowly reproduced partial-state cleanup on deliberate detour release, preserving existing full-route behavior. QA11 supplies the before regression; no duplicated broad run.05 also reviews03's minimal POI producer/claim seam read-only. A fresh consolidated manifest remains gated on those reviews and graphics freeze.
