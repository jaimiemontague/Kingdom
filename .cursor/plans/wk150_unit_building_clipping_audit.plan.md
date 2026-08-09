# WK150 — Unit/Building Clipping Evidence Audit

## Goal

Create a reproducible, angle-diverse visual evidence set that identifies unit/building clipping before any production collision, pathfinding, depth-sorting, or occlusion behavior is changed.

This is an evidence sprint, not a clipping-fix sprint.

## Operating mode

- Agent 01 owns planning, delegation, definitions, evidence synthesis, and the final findings report.
- Native Codex subagents act in the existing studio-owner roles. The AI Studio orchestrator, SDK receipts, Studio Gateway, and other launch mechanisms are not used for this sprint, per Jaimie's instruction.
- The current interface does not expose a `5.6 Sol` model selector. Subagents use the available runtime; the intelligence tags below express review rigor, not a model override.
- No version bump, release metadata change, commit, or push is authorized.

## Industry research summary

The transferable pattern across RTS/MOBA development is layered rather than one universal collision radius:

1. **Static footprint clearance and dynamic avoidance are separate.** StarCraft II-style authored footprints stop units from entering model-occupied space, while modern engines distinguish static NavMesh clearance from local moving-agent avoidance. [StarCraft II footprint guide](https://s2editor-guides.readthedocs.io/New_Tutorials/04_Data_Editor/073_Footprints/) · [Unity agent radius](https://docs.unity3d.com/2020.2/Documentation/ScriptReference/AI.NavMeshBuildSettings-agentRadius.html) · [Unreal avoidance](https://dev.epicgames.com/documentation/en-us/unreal-engine/using-avoidance-with-the-navigation-system-in-unreal-engine)
2. **Dense crowds need scalable shared routing plus local steering.** Age of Empires IV combines flow fields, hierarchical A*, and steering; Riot replaced dense per-agent A* collision checks in Swarm with flow fields and size-dependent collision stamps after overlap, clumping, scattering, and overdraw problems. [Age of Empires IV GDC session](https://www.gdcvault.com/play/1028036/) · [Riot Swarm engineering](https://www.riotgames.com/en/news/the-tech-behind-swarm)
3. **Visual, pathing, selection, and gameplay radii are distinct contracts.** Riot has publicly retuned champion radii when apparent size and gameplay behavior diverged. [League patch 14.9 radii notes](https://www.leagueoflegends.com/en-ph/news/game-updates/patch-14-9-notes/#patch-champion-radii-radiuses)
4. **2D/3D hybrid ordering should use a ground/foot anchor and camera-relative depth.** Center-based sprite sorting is insufficient for tall sprites or rotating/isometric cameras; pivot sort points, custom axes, explicit groups, and deterministic unique sort priorities are established solutions. [Unity 2D sorting](https://docs.unity3d.com/2018.3/Documentation/Manual/2DSorting.html)
5. **Occlusion is not the same as collision.** A unit can be physically valid yet unreadable behind a building. Fades/outlines/silhouettes are readability treatments, not substitutes for valid navigation or depth ordering. [League clarity principles](https://www.leagueoflegends.com/en-us/news/dev/clarity-in-league/) · [GDC camera design](https://media.gdcvault.com/gdc05/slides/GD_Haigh-Hutchinson_FundamentalsReal-TimeCameraDesign2.pdf)
6. **Deterministic replay and fixed camera coverage make regressions reproducible.** Riot uses record/replay validation for fixed-input outcomes; the same principle lets this suite compare identical ticks and camera poses before/after later fixes. [Riot determinism implementation](https://www.riotgames.com/en/news/determinism-league-legends-implementation)

### Direction for later fix sprints (not authorized here)

- Author separate building navigation footprints and view-dependent occlusion envelopes.
- Give units a ground anchor, navigation radius/footprint, core visual silhouette, stable entity ID, and camera-relative sort key.
- Expand static building clearance by the applicable unit radius before path search; use local steering for comfort and unit-to-unit separation.
- Treat fade/outline behavior as a separate readability feature.

## Fixture contract

### Buildings — exactly 60

Use `game.content.buildings.BUILDING_DEFS` as the live registry, not the stale asset manifest.

- `house`: 20
- `farm`: 10
- `food_stand`: 10
- Exactly one of every other active non-lair/non-POI type: `castle`, `warrior_guild`, `ranger_guild`, `rogue_guild`, `wizard_guild`, `marketplace`, `blacksmith`, `inn`, `trading_post`, `temple`, `temple_agrela`, `temple_dauros`, `temple_fervus`, `temple_krypta`, `temple_krolm`, `temple_helia`, `temple_lunord`, `guardhouse`, `herald_post`, `palace`.

Five hostile lairs and 17 POIs are excluded from this stable fixture. They are separate content categories and would introduce destructive combat/spawn drift. They belong in a later hostile-unit/lair audit.

### Units — exactly 30 heroes

- Six warriors homed to `warrior_guild`.
- Six rangers homed to `ranger_guild`.
- Six rogues homed to `rogue_guild`.
- Six wizards homed to `wizard_guild`.
- Six clerics homed to `temple` as supplemental full-class coverage.

The literal four guild cohorts remain exactly six each. Clerics extend coverage without weakening that acceptance check.

### Layout and runtime

- Seed: `3`; deterministic sim enabled; no LLM.
- Deterministically row-pack the 60 buildings around the castle with at least one empty tile between occupied footprints.
- All buildings begin constructed, full-health, in bounds, and non-overlapping.
- Heroes start on distinct perimeter tiles outside all occupied footprints.
- Disable enemies, waves, lairs, POIs, further neutral auto-spawn, and destructive roster drift.
- For this audit renderer only, retain heightmapped/colored ground, all 60 buildings, and all 30 unit billboards, while suppressing nature scatter plus decorative tree/rock/grass and per-tile path/water meshes that obscure boundaries or trigger missing-model load churn. Ground tile colors retain district/path context. Record this presentation pruning in manifest metadata and the final report; it means the evidence covers unit/building interaction, not unit/nature-prop clipping.
- Keep normal deterministic hero activity/pathfinding active so units traverse the district rather than remaining staged.
- Run 24,000 fixed updates at `dt=0.05`: 1,200 simulated seconds at 20 Hz.

## Capture suite contract

### Output

- Raw evidence: `docs/screenshots/wk150_unit_building_clipping_audit/raw/`
- Machine-readable manifest: `docs/screenshots/wk150_unit_building_clipping_audit/manifest.json`
- Candidate telemetry: `docs/screenshots/wk150_unit_building_clipping_audit/candidates.csv`
- Curated copies: `screenshots/clipping/`
- Findings report: `.cursor/plans/wk150_unit_building_clipping_findings.md`

### Cadence and count

- Capture once every 60 fixed ticks (three simulated seconds).
- Produce exactly 20 images in each completed simulated minute and exactly 400 PNGs total.
- Use one persistent Ursina process. Do not restart the game per screenshot.
- Camera changes and framebuffer readback must not advance or mutate simulation state.

### Twenty-pose catalog, repeated every minute

1. Eight base-wide compass context views at a fixed normal gameplay pitch near 40 degrees: N, NE, E, SE, S, SW, W, NW. Frame against rotated bounds so diagonal views do not crop district corners.
2. Eight lower-pitch district-sector close views near 25 degrees, one per azimuth, each focused on a deterministic populated sector containing roughly 5-10 buildings. These replace a second set of whole-base views so feet/torso intersections remain readable.
3. One near-top-down whole-base overview.
4. One targeted view centered on the densest hero cluster.
5. One targeted view centered on the smallest unit/building signed clearance.
6. One targeted view centered on the highest-priority overlap/depth candidate.

Each pose records yaw, pitch, position, focus point/sector, zoom or span, effective camera transform/view data, sequence number, simulated minute/second, sim tick/ms, resolution, applied seed, entity counts, SHA-256, building render mode, and nearby unit/building candidate data. `SIM_SEED=3` must be set before importing game/Ursina modules and the manifest must verify the applied seed rather than merely echoing a requested value. Camera transforms are absolute with EditorCamera input/smoothing disabled; after a pose change, render at least two frames without advancing the fixed simulation before framebuffer capture. Use fixed FOV and fixed native-resolution output. This workstation's validated audit resolution is 1536x864.

All 400 primary PNGs are world-clean: hide HUD, panels, minimap, toasts, debug/FPS overlays, name/gold labels, and HP bars. Context shots may show small units but cannot independently confirm S2/S3 findings. At the validated 1536x864 resolution, sector views require projected unit core height of at least 16 pixels. The three candidate close-ups require at least 26 pixels and keep the candidate unit plus intersecting local building surface inside the central 70% of the frame with at least a 12-pixel margin. Fit the complete target building when compatible with that unit scale; for castle/palace/large guild/temple geometry, local-surface close evidence is paired with the sector/overview context rather than shrinking the unit below adjudicable size. Candidate span scales with building footprint/visual size; yaw comes from the unit-facing side with a deterministic anti-edge offset or visible-area alternative when nearly coincident.

Dynamic target selection uses a deterministic recency cooldown and favors under-covered building types/render modes when scores are close. The final manifest must contain at least one adjudicable close view of every active building type that had a unit within the audit radius.

## What counts as clipping

Every finding receives one primary class, severity, and confidence.

### P — Physical footprint penetration

A unit ground-contact point or navigation footprint enters solid occupied building space while the unit is not in an intentional `is_inside_building` presentation. The WK150 candidate telemetry measures the unit ground anchor against the building's occupied tile rectangle; it does **not** claim a full unit-radius/footprint intersection. P is telemetry-assisted: a fully hidden ground anchor can still be inside occupied tiles, while screenshots adjudicate visible body penetration. Any clear feet/torso penetration is a failure; if the source view cannot show it, capture an alternate close angle before curation.

### D — Depth/order failure

- **D-front:** camera-space anchor/surface depth says the unit belongs in front at the overlapping screen region, but an opaque building surface incorrectly hides it.
- **D-back:** camera-space anchor/surface depth says the unit belongs behind the overlapping surface, but it renders over the roof or façade (“on top”).

Compass intuition alone is insufficient; without camera-space evidence, classify the image as ambiguous.

### V — Visual-envelope intersection

The navigation state is legal and depth order is correct, but the core body visibly intersects an opaque, solid, front-facing wall, roof edge, post, or façade surface. Do not infer a 3D façade volume from a transparent billboard building; classify those cases as D or ambiguous.

### R — Readability occlusion (tracked separately)

Position and depth are plausible, but more than half the core silhouette is hidden for at least ten fixed ticks / 0.5 simulated seconds without an approved outline, silhouette, or fade. A single still is only an `R-candidate`. This is professional-polish evidence, not automatically a collision-root-cause finding.

### Screenshot threshold and exclusions

- Define each class's eroded core silhouette as head, torso, and legs only. Fail an incorrect connected overlap at least four pixels wide and four pixels high, or at least 2% of that core silhouette; obvious feet/torso penetration always fails regardless of area.
- Do not count shadows, HP/name/gold labels, weapons/capes/VFX outside the core body, valid doorway thresholds, intended inside-building bubbles, or alpha fringes of two pixels or less.
- The `is_inside_building` exclusion applies globally to P/D/V/R because intentional rest/shop presentation uses special renderer anchoring and compositing.
- If color imagery alone cannot distinguish valid behind-building occlusion from penetration, mark `ambiguous` and use the manifest/candidate telemetry before promotion to a finding.

### Severity

- **S1 major:** torso/feet visibly inside solid geometry, unit appears on a roof, or wrong ordering hides/exposes at least half the core body.
- **S2 moderate:** persistent or obvious partial core-body intersection below the S1 threshold.
- **S3 polish:** small but reproducible boundary or readability defect above the exclusion threshold.

## Curated screenshot naming and report fields

Curated PNG names use chronological finding order and a 3–8 word description, for example:

`1. Ranger clipping under Inn.png`

For every curated PNG, the report records:

- Source raw filename and SHA-256.
- Sim minute/second and camera pose.
- Unit class/name/ID and building type/ID.
- Screen location and, where practical, a pixel bounding box.
- Primary class (`P`, `D`, `V`, or `R`), severity, confidence, and supporting telemetry.
- Plain-language explanation of what is clipping into/under/on top of what.
- Whether the screenshot contains additional clipping instances.

## Ownership and send order

### Wave 1 — tooling implementation

- **Agent 12 — ToolsDevEx (high intelligence):** implement only `tools/clipping_audit_scenario.py`, `tools/capture_clipping_audit.py`, and its own log entry. Reuse the persistent Ursina/readback pattern from `tools/mythos_fps_soak.py`. Do not edit `game/**`, collision behavior, renderer behavior, existing screenshot scenarios, or assets.

### Wave 2 — regression and contract verification

- **Agent 11 — QA (medium intelligence):** after Agent 12 lands, add focused regression coverage for exact building/unit counts, layout validity, runtime/cadence, 20-pose coverage, manifest integrity, and exact 400-shot completion. May edit a new focused test, `QA_TEST_PLAN.md`, and its own log. Avoid broad gate wiring unless needed.
- **Agent 03 — Technical Director (medium intelligence, review only):** confirm the tools-only patch does not mutate production engine/sim contracts or violate determinism boundaries.
- **Agent 09 — Art Director (medium intelligence, review only):** review camera coverage and the clipping rubric for visual blind spots before the long run.

### Wave 3 — evidence run and inspection

- Agent 12 runs the exact 20-minute/400-shot capture and validates the manifest.
- Agent 01 plus visual-review subagents inspect all 400 images in non-overlapping batches, then perform a second pass on candidates and ambiguous images.
- Agent 12 or the assigned evidence curator copies confirmed findings to `screenshots/clipping/` using the required names.
- Agent 01 writes the final Markdown findings report under `.cursor/plans/`.

## Gates and acceptance

Before the evidence run:

- Focused tests for the fixture and dry-run/capture manifest pass.
- `python tools/qa_smoke.py --quick` passes after code changes.
- `python tools/validate_assets.py --report` is required only if assets/manifests change; no asset changes are planned.
- A 20-image proof capture and contact sheet are visually inspected before the 20-minute run. They must show world-clean output, 20 distinct effective poses, uncropped overview corners, populated sector anchors, the required unit scales, exact camera metadata, and one deliberately selected near-clearance pair adjudicable from both normal and low views.

Final acceptance:

- Exactly 60 buildings with the specified counts and no footprint overlap.
- Exactly six heroes in each of the four required guild classes plus six clerics; all start outside buildings.
- Exactly 1,200 simulated seconds, 24,000 fixed updates, and no roster/building drift.
- Exactly 400 valid PNGs, indices 1–400, 20 per minute, with all 20 poses represented in every minute.
- Every raw image is inspected; confirmed findings are copied to `screenshots/clipping/` and numbered chronologically with 3–8 word descriptions.
- The Markdown report describes each curated finding and cites its source evidence.
- No production clipping/pathfinding/depth/occlusion fix is made in this sprint.
