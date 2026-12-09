Task: Keep the temple entrance and walkway above local sloped terrain with a grounded masonry foundation.

Scope:
- In scope: temple_v1-specific renderer support derived from its actual entrance/foundation extents; minimal native before/after proof for the established doorway intersection and flat control; legacy/instanced/stage/rebuild parity.
- Out of scope: global building offsets, worldgen/heightmap edits, universal terrain flattening, collision footprint changes, W6 look additions, asset authoring without15 handoff, balance/AI/version/git work.

Files you MAY edit:
- game/graphics/ursina_entity_render_collab.py and game/graphics/ursina_prefabs.py plus narrow rendering tests AFTER PM releases the source lane.
- Own09 log and evidence/wk154_visual_review/temple_slope_support/** including scoped probe scripts.

Files you MUST NOT edit:
- Other production/assets/tools/config/tests, other logs/PM hub and immutable historical outputs. If temple_v1.json metadata is necessary, identify exact15-owned seam first.

Acceptance:
- Preserve frozen-r18 evidence: Lunord130,133 door base2.01995 versus actual surface2.48282to2.61699; actual triangle and native bounds correspondence; footprint unflattened because fixture adds buildings after sole startup flatten. Production placement semantics must be exercised, not assumed from fixture.
- Derive local elevation/support from authored doorway/walkway geometry and actual triangle terrain. Flat sites stay unchanged; no grid/seed/entity exception. Raise only enough to clear service entrance and extend existing masonry to terrain without floating steps, buried door or new visible seams.
- Heightmap/worldgen bytes unchanged. Preserve W2 query/mesh/fog alignment and shared cache safety: never modify cached model/template used by other instances, stage rebuilds or later placements. Preserve paused placement and render-only behavior.
- Use native BEFORE and AFTER at identical source-bound scene/camera/tick/resolution for failed slope and flat control, plus actual engine placement/construction. Inspect crops/fullframes and iterate. Capture legacy/instanced equivalent transforms and supported temple stages. Record exact source/asset/height identities and limitations; no wholeW2 acceptance claim.
- Root owns source timing: before probe may run now on oneGPU lane; graphics edits wait root release after pending same-input frozenr22 CPU measurements. Final full400/performance/quickQA follow finalfreeze.

Commands (from repo root, PowerShell):
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick # Final integrated gate serialized byPM
.\.venv\Scripts\python.exe tools/validate_assets.py --report # Only if assets/manifests change

Report back with:
- Files touched
- Commands run + durable exit codes
- Own log wk154_clipping/r23_temple_slope_support entry
- Causal before/after native evidence, focused regressions, frozen identities and follow-ups/risks

Local Codex fallback; no SDK receipt applies.
