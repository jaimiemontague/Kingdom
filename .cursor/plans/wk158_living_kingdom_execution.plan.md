# WK158 / W6 — Living kingdom execution preparation

Status: preparation only. No W6 source or asset dispatch. The whole entertainment roadmap remains authorized; W2 physical/visual acceptance, W3 motion and W5 template/measurement contracts precede dependent work. User delegated judgement calls; do not interrupt for routine palette choices. No release/version/git/provider actions.

## Player result

The kingdom should look grounded, lit and inhabited at normal play distance and FAST maximum zoom. Preserve silhouettes and threat readability before adding decoration. Retain authored terrain bytes, tree/grass density, live simulation behavior and the accepted W2 physical/terrain/depth contracts.

## Execution order

1. Agent12 and15 establish warn-first prefab bounds versus footprint checks and the shared batch capture scenarios before authoring. Read actual glTF accessor bounds under authored transforms; report overhang per axis, stage and declared footprint without silently resizing collision. Doors, ramps, flags and roofs have different visual roles. W2 late door-mask investigations must have a concrete disposition first; center height agreement alone cannot prove every piece clears the ground.
2. Agent09 implements the small lighting foundation together: terrain normal shading, distance fog and matching horizon/clear color, slate fog-of-war, sky gradient and edge fade. Use one documented sun direction and preserve the fog upload/UV orientation already proven. Attribute cyan trees with actual texture/vertex/tint A/B evidence before selecting a grade. Capture identical seed/camera/tick before and after; no global brightness multiplier chosen from source guesses.
3. Agent09 adds deterministic graphics-only tree variation/wind, biome scatter/rocks, surface splat and lake water. Existing lake geometry only; no additional lakes, worldgen RNG or layout change. Wind uses the presentation clock and pauses consistently; simulation snapshots are read-only. One well-defined terrain surface upload/cache contract avoids repeated per-frame Python loops.
4. Agent15 authors distinct five monster-lair prefabs, guild identity props, missing construction ladders and deterministic house variants from shipped licensed assets. Validate bounds/stages/attribution before capture. Agent09 integrates banners, window glow, damage states and construction reveal using pristine W5 flattened templates. Never mutate a cached shared Ursina model instance. If template prerequisites are absent, sequence them rather than duplicate work.
5. Agent09 adds capped ambient life and smoke: at most64 ambient billboards and roughly30 smoke particles, culled at the documented distant FAST view. Caps and actual draw counts belong in evidence. Contact shading is a taste test behind its existing opt-in; default remains off. Time-of-day is implemented as render-only and default off, with no night mechanics.

## Decisions and acceptance

Palette/tint defaults will be selected from matched native captures for terrain, conifers, guilds and crowded combat, preserving class colors and HP/selection contrast. Remove overlapping multipliers only after tracing their actual contributions; a documented grade may have separately justified material values. Jaimie's delegated judgement authorizes this choice; preserve environment switches for comparison.

Require per-biome, shoreline, full-kingdom, construction-stage, damaged-building, boss and80-enemy maximum-zoom captures at fixed resolution. Inspect PNGs and iterate visible defects. The batch tool must fail loudly if a scenario/camera/renderer is wrong. Pixel difference alone is not an aesthetic pass. Keep intentional interior bodies hidden and normal occlusion depth-correct.

Use the accepted pre-wave source and identical FAST stress workload for before/after. Report raw per-frame p10, stage timing, actual active-building/enemy/hero counts and effect caps; all mandatory budgets remain. No density reduction or reduced combat population to obtain a performance pass. Quiet performance is separate from concurrent correctness work. Render-only changes preserve the accepted WK67 hash and source heightmap bytes.

## Ownership and handoff

09: game/graphics plus focused rendering tests;15: assets/prefabs and necessary attribution;12: capture/bounds tools and manifests;03 consults read-only renderer DTO contracts;11 independently validates. Disjoint files and one GPU job at a time. Each concrete dispatch uses the AGENTS.md standard prompt and names exact editable files, checks, evidence and own log round. Final mandatory commands from repo root, PowerShell:

```powershell
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
.\.venv\Scripts\python.exe tools/validate_assets.py --report
.\.venv\Scripts\python.exe -m pytest tests/test_wk67_ai_boundary.py -q
```

This document records sequencing and acceptance, not implemented work or measured results.
