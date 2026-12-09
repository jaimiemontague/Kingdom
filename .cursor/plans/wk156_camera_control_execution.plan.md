# WK156 / W4 — Camera and control feel

Status: preparation only. W2 validation is active and W3 remains next. This document does not release source edits, captures or benchmarks. It translates the authorized roadmap into owner assignments; no new features, version or git actions are authorized.

## Outcome

The 3D camera pans consistently from keyboard and screen edges, eases focus and zoom, and selects the visible hero under the pointer. Double-click follows a hero until the player pans. Use the default AI and preserve the accepted W1 combat and W2 placement/interior presentation.

## Owner sequence

1. Agent09 records the existing camera/input behavior and agrees the minimal camera facade with03. Keep one yaw-relative pan path for WASD and edge scrolling, FOV-scaled speed, approximately120ms velocity damping, a50ms maximum input delta and map bounds. Update the camera before renderer culling and LOD. Pointer-over-HUD, menus and window focus must suppress unintended edge scrolling.
2. Agent09 adds approximately250ms focus easing and120ms displayed-zoom easing. Keep requested zoom separate from displayed zoom, remove ineffective wheel steps and preserve the ground point under the pointer during ordinary zoom. Picking and culling use the actual displayed camera. Evaluate the roadmap's dolly alternative only with a matched capture; it is not an obligation to introduce a second conflicting zoom system.
3. Agent08 fixes the real virtual-pointer coordinate handoff and projected sprite-size selection radius, coordinating09's picking implementation. Overlapping candidates use a documented hero preference and deterministic tie break. A pointer-change-gated hover indicator uses the same projection and never selects an actor hidden by fog, interior or layer policy.
4. Agent08 owns double-click recognition in the input layer. Follow state refers to a stable hero identity, ends on any manual pan, and clears on death/removal/session change. Coordinate09's follow target easing. Pause permits camera motion while preserving all simulation and animation clocks.
5. Agent08 updates Controls/F3 from verified bindings. Agent11 independently tests projection, zoom clamps, input priority, follow cancellation and reset. Agent09 supplies native screenshot/sequence proof and a quiet matched stress comparison.

## Required review

- Native sequence at Normal and FAST, near and far zoom, two yaw orientations: keyboard/edge pan, focus, cursor-anchored zoom, moving-hero click, hover, double-click follow and manual cancellation.
- Show expected movement and settling with timestamps/trace as well as representative PNGs; one still cannot prove damping or stable follow.
- Exercise high-DPI/framebuffer coordinates, panel boundaries, overlapping units, fog-hidden units, interior heroes, selected silhouette, pause and window focus loss.
- Preserve W2 relocation resets: a followed hero's forced move must not leave the camera chasing stale coordinates indefinitely. Do not interpolate the authoritative unit position.
- Measure the same FAST/max-zoom/80-enemy fixture before and after in a quiet GPU lane. No density reduction, new full-window HUD upload or repeated per-frame game-state snapshot.
- Jaimie's broad implementation request delegates engineering/taste defaults. Record chosen defaults and meaningful tradeoffs; provide the final controls for optional hands-on feedback without blocking already-authorized work on another permission request.

## Dispatch contract

At release, place exact owner prompts and files in the PM hub using the AGENTS.md template.09 owns graphics;08 owns UI/input with explicit narrow cross-owner coordination;03 reviews engine facades;11 owns QA. Inspect current source before changing it and preserve pre-existing dirty work.

Run the integrated quick gate and unchanged WK67 after the frozen candidate, plus asset validation only if assets/manifests change. Inspect real Ursina screenshots and iterate before acceptance. Log rolling occurs at actual sprint boundaries. Provider integration, combat balance, world generation and release metadata remain out of scope.


Read-only implementation preparation completed during W2 frozen QA: `evidence/wk156_camera_preparation/implementation_seams.md` maps the current34-file reference, actual EditorCamera/frame-order conflict, virtual-pixel/displayed-pose picking and cache/selection seams. It releases no source. Use it when dispatching W4, and refresh only affected identities after W3.
