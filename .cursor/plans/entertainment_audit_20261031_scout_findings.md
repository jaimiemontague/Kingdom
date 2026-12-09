# Scout reports — kingdom-fun-audit (wf_3e8bbc04-746)

Completed: 28 | Failed: []



# ============ TRACK: GRAPHICS ============


## [gfx:buildings]

**Current state:** Buildings are Kenney-kit prefab JSONs (assets/prefabs/buildings, 66 files). ursina_prefabs._load_prefab_instance spawns one Entity per piece. Construction swaps whole prefabs by progress: plot -> *_build_20 -> *_build_50 -> final, each swap destroying and rebuilding the entity (ursina_prefabs.py:158-195; collab:113-140). sync_prefab_building_entity (collab:272-311) only fit-scales, positions, and applies a root color multiply. Construction is grey 0.72 and damaged (hp<40%) is red-pink 0.78/0.42/0.42. Everything else is a flat COLOR_BUILDING light_gray, castle gold, lair brown. The only damage UI is a green/red HP bar, shown when hp<max, at fixed y=1.5 (ursina_building_ui.py:149-170). Destroyed buildings pop out instantly and leave 3 identical rocks (ursina_misc_props_sync.py:277-340). 11 placeable types plus castle, house, farm, food_stand, 5 lairs and 17 POIs. No per-building yaw/variation, no smoke/glow/animation, and DTO `level` is never read by the renderer.

**Strengths (do not break):**
- Prefab JSON + assembler pipeline is clean and schema-documented (assets/prefabs/schema.md); per-piece texture_override works and lets inn_v2, temple_v1 and others look hand-finished.
- Stage ladder exists and covers most player types (build_20/50 for farm, inn, guilds, blacksmith, market, temple, castle, guardhouse, trading_post, food_stand, house). Plots are non-square aware.
- Prewarm of all prefab models avoids first-spawn hitches (ursina_prefabs.py:337-370); dirty-gated pos/scale/color writes keep the sync cheap.
- Root color dirty-gating, scene-ignore marking and orphan-free swap (Mythos S1/S2) are perf wins that must be preserved.
- POI prefabs (ancient_ruins 54 pieces, graveyard, bandit_fortress, demon_portal) show real art-direction effort and good kit use.

**Issues:**
1. [HIGH] **Damage/construction tint is skipped on texture-override pieces** — The override shaders never read p3d_ColorScale, while the stock Kenney shader does. Any piece with texture_override ignores the root-color damaged and construction tints. Temple (51/53 pieces overridden), inn_v2 (19/25), lair (2/2) and parts of blacksmith, marketplace and trading_post therefore show no damage state at all.
   - evidence: game/graphics/prefab_texture_overrides.py:41-92 (_OBJECT_TEX_FRAG / _UV_TEX_FRAG have no p3d_ColorScale) vs kenney_material.py:85-96; ursina_entity_render_collab.py:300-309; prefab ov counts via assets/prefabs/buildings/temple_v1.json
2. [HIGH] **Construction is 2-3 hard pop-ins with 1-piece stages and a missing herald_post ladder** — There is no scaffolding growth or rise animation. Stage JSONs swap at 0/20/50%. Several stages are one piece: peasant_house build_20 is floor-flat only, trading_post build_20 is one stall, and food_stand build_50 equals the final stall. herald_post has no stage files, so it pops fully built at the first progress tick. Every swap destroys and reloads up to 37 child Entities, which risks a hitch.
   - evidence: ursina_prefabs.py:158-195; assets/prefabs/buildings (no herald_post_build_*); peasant_house_small_build_20_v1.json; trading_post_v1_build_20_v1.json
3. [HIGH] **All 5 monster lairs share one crypt prefab** — goblin_camp, wolf_den, skeleton_crypt, spider_nest and bandit_camp all resolve to lair_v1 (2 pieces) and differ only by fit-scale and a brown tint. Players cannot tell a goblin warband from a skeleton crypt. That weakens the threat read and the scout/clear/quest drama (WK137 warband, WK143 dragon hunt).
   - evidence: ursina_prefabs.py:222-225 (lair -> lair_v1.json); assets/prefabs/buildings/lair_v1.json; config BUILDING_DEFS lairs (content/buildings.py:~200)
4. [HIGH] **No life/flavor layer: no smoke, glow, flags or yaw variety** — Prefabs are static. No chimney smoke on inn/blacksmith (chimney pieces are present but inert), no window glow at night, no banner per guild class, and no rotation or variation per building. Every 1x1 house is the identical 2-piece wall+roof facing the same way, so the town reads as a repeated grey stamp (see wk150 low_ne capture). The renderer sets no yaw anywhere.
   - evidence: docs/screenshots/wk150_unit_building_clipping_audit/raw/shot_0010_m01_s30_low_ne.png; peasant_house_small_v1.json (2 pieces); ursina_entity_render_collab.py:272-311 (no rotation)
5. [MEDIUM] **Guild identity and tiers are weakly differentiated** — rogue_guild is 3 roofs + 2 windows + door, essentially a bigger peasant house. Guardhouse is a 3-piece tower on a 2x2 footprint. Warrior and rogue differ mainly by paint. No heraldry or class prop (anvil, bow rack, spellbook, dagger sign) marks the guilds. DTO.level and the Palace tiers are never rendered, so growth has no visual payoff.
   - evidence: rogue_guild_v1.json vs peasant_house_small_v1.json; guardhouse_v1.json; render_dto.py:105 (level) with no renderer use; ursina_building_sync.py (no level read)
6. [MEDIUM] **Damage presentation is one binary tint plus a misplaced bar** — Damaged buildings get a single red multiply below 40% hp, with no cracks, fire or smoke and no intermediate state. The HP bar sits at fixed y=1.5 regardless of height, so it is buried in the castle (2.75) and wizard guild (4.0), and it draws depth-off on top. Destruction removes the model at once and leaves 3 random rocks regardless of building type.
   - evidence: ursina_building_ui.py:149-170; ursina_building_sync.py:90-103,132-134; ursina_misc_props_sync.py:277-340
7. [MEDIUM] **Global grey tint makes the town look dull/desaturated** — COLOR_BUILDING=light_gray (0.75) multiplies all non-override pieces, on top of the Kenney albedo tint, and castle gold zeroes the blue channel. This is likely why houses and guilds read as flat grey stone in captures, while override-textured pieces (inn, temple) look richer. The mix is inconsistent between neighbors.
   - evidence: ursina_building_sync.py:62-64,128-133; kenney_material.py:280-290; wk150 shot_0010 (grey houses beside saturated wood scaffolds)
8. [LOW] **Non-placeable temples and palace fall back to procedural billboards** — temple_agrela/dauros/fervus/krypta/krolm/helia/lunord and palace have no prefab, so they draw as a flat-color rectangle with a roof stripe, which is the placeholder look. WK150 found 12 of 13 clipping hits on the billboard temple_fervus. They are not currently player-placeable, so this is latent debt.
   - evidence: ursina_prefabs.py:222-225 (no *_v1.json for these types); building_sprites.py:91-146; screenshots/clipping/*Fervus*.png; content/buildings.py placeable list excludes them

**Recommendations:**
1. **Make tint reach override shaders** [impact=high effort=S owner=09]
   - what: Add `uniform vec4 p3d_ColorScale` and multiply it into texel.rgb in _OBJECT_TEX_FRAG and _UV_TEX_FRAG. Safe because the root is white for built, untinted state. Then re-capture the temple, inn and lair in damaged and construction states.
   - why: Damaged or under-construction inns, temples and lairs actually look damaged or unfinished.
   - files: game/graphics/prefab_texture_overrides.py
   - risk: low: render-only, no sim/digest change; shader uniform cost negligible. Needs a live capture by Jaimie (Ursina).
2. **Progress-driven build-up instead of 3 hard swaps** [impact=high effort=M owner=09]
   - what: Render-side: for a constructing building, reveal pieces of the final prefab bottom-up by construction_progress in ~8 quantized buckets, with a short scale-Y pop per newly revealed piece. Keep plot and scaffold pieces (structure-poles, structure-cross, planks) as a skirt until 100%. Fall back to the existing build_20/50 files. Keep the entity across buckets and toggle child.enabled only on bucket change.
   - why: Watching a guild rise piece by piece sells the builders' work and makes every placement feel rewarding.
   - files: game/graphics/ursina_prefabs.py, game/graphics/ursina_entity_render_collab.py, game/graphics/ursina_building_sync.py
   - risk: perf: avoid destroy/reload per bucket (dirty-gate by bucket, reuse the root). No digest exposure (reads DTO construction_progress only).
3. **Distinct lair prefabs per monster type** [impact=high effort=M owner=15]
   - what: Author 5 lair prefabs and map by building_type: goblin_camp (tent.glb, tent-canvas, campfire-pit, fence-wood, banner-red), wolf_den (rock cave + bones/tree-log, rocks-graveyard), skeleton_crypt 3x3 (crypt-large-graveyard + crypt-large-roof, gravestone-broken, candle-multiple), spider_nest (tent-canvas-half + hedge, dark tint, pillar bundle), bandit_camp 3x3 (tents + palisade fence-wood, barrel, crate, campfire-stand). Extend _resolve_prefab_path for lairs by type with lair_v1 as fallback.
   - why: Threats become readable at a glance and each lair has its own identity.
   - files: assets/prefabs/buildings/, game/graphics/ursina_prefabs.py
   - risk: low: asset+resolver only; prewarm picks the new JSON automatically; 3x3 fit-scale must be checked with lair footprints.
4. **Cheap deterministic building variation** [impact=high effort=S owner=09]
   - what: Add render-only per-building variation keyed by zlib.crc32(entity_id): yaw in 90-degree steps for 1x1 and symmetric buildings (skip the door-facing guilds and castle), plus +/-4% brightness and a roof-tint pick from 3 shades. Author 2 extra peasant house variants (add chimney-fantasy-town, flower box, lantern, wall-window) and pick by hash.
   - why: The town stops looking like copy-paste stamps and feels organic.
   - files: game/graphics/ursina_entity_render_collab.py, assets/prefabs/buildings/peasant_house_small_v1.json
   - risk: low: never uses RNG/wall-clock, never touches sim state; keep root-color dirty gate.
5. **Ambient life: chimney smoke, window glow, guild banners** [impact=high effort=M owner=09]
   - what: Prefab JSON gets an optional `fx` list (type, local pos). Renderer adds 2-3 pooled billboard smoke quads rising and fading on inn, blacksmith and house chimneys (reuse the chimney-fantasy-town pieces). Add emissive warm window quads at dusk, a class-colored banner-red/green on each guild, and a fire-basket-graveyard flame at guardhouse and castle gate. All pooled and capped, and culled with frustum visibility.
   - why: Living, atmospheric settlements; guilds identifiable by banner color from the zoomed-out view.
   - files: game/graphics/ursina_building_sync.py, game/graphics/ursina_prefabs.py, tools/model_assembler_kenney.py
   - risk: perf: cap total live fx (~30) and skip at FAST+zoomed-out tier; verify with the .cursor/rules/11 FPS soak at 44-49 baseline. Renderer-only, no digest exposure.
6. **Graded damage and a proper collapse** [impact=medium effort=M owner=09]
   - what: Use 3 states (75%/50%/25% hp) via is_under_attack-independent hp ratios only for visuals: progressive darkening, hide roof pieces at 25%, add smoke/ember fx and debris-wood-graveyard / stone-wall-damaged props. Move the HP bar to prefab top height via _prefab_local_top_y. On destruction, spawn a short dust puff and make rubble type-aware (wood debris for houses, bricks for guilds) with a quick scale-in.
   - why: Raids look dramatic; players read which building is about to fall and feel loss on collapse.
   - files: game/graphics/ursina_building_ui.py, game/graphics/ursina_building_sync.py, game/graphics/ursina_misc_props_sync.py
   - risk: low: render-only (do not use Building.is_damaged in AI; this reads hp/max_hp from the DTO). Small perf cost from props, so pool them.
7. **Guild and tier identity pass with existing kits** [impact=medium effort=L owner=15]
   - what: Warrior: wall-fortified-paint, battlement and banner-red, weapon rack from workbench-grind. Ranger: lean into tent-canvas with the tree and a hay-bale target. Rogue: sheds the house look; dark wall-paint, signpost, lantern, barrel/crates, overhang-fantasy-town. Wizard: keep the tower and add pillar-obelisk and lantern-glass. Guardhouse: widen with wall-fortified, battlement and a gate. Add `level` upgrade variants (adds a tower/banner/second roof) wired to DTO.level for palace/guild upgrades.
   - why: Each guild is recognizable at a glance, and upgrades give a visible reward.
   - files: assets/prefabs/buildings/rogue_guild_v1.json, assets/prefabs/buildings/guardhouse_v1.json, assets/prefabs/buildings/warrior_guild_v1.json, assets/prefabs/buildings/herald_post_v1.json
   - risk: low: assets plus a level lookup in the resolver. Fit-scale and footprint contract must hold (schema rule 3). Run validate_assets.
8. **Fix stage ladders and unify the tint policy** [impact=medium effort=M owner=15]
   - what: Add herald_post_build_20/50 and richer peasant house and food_stand stages: foundation plus poles, then walls plus scaffold, then roof. Replace the flat light_gray multiplier with white (or a per-type tint in the prefab JSON) so override and non-override pieces match. Fix the castle gold tint, which zeroes blue. Add a QA test that every placeable type has both build stages with >=3 pieces.
   - why: Consistent, richer color across the town and no instant-complete buildings.
   - files: assets/prefabs/buildings/, game/graphics/ursina_building_sync.py, tools/validate_assets.py
   - risk: medium: a global tint change shifts the whole look, so Jaimie must approve captures; no sim impact.

**Quick wins:**
- Add p3d_ColorScale to the two override fragment shaders (about 4 lines). Damage and construction tints then work on inn, temple and lair.
- Move the building HP bar y from 1.5 to _prefab_local_top_y(ent)+0.2 (already computed for the gold label).
- Add herald_post_build_20/50 JSONs by copying and thinning herald_post_v1.json (signpost + barrel, then + stall).
- Apply a deterministic yaw (crc32(entity_id) % 4 * 90) to 1x1 house prefabs only. Houses are symmetric and carry no gameplay facing.
- Make rubble pick debris-wood-graveyard or bricks.glb by RubbleRecord.building_type (the field already exists) with a 0.3s scale-in.

**Open questions:**
- Do prefabs sit correctly on sloped terrain? Height is sampled only at the footprint center (ursina_building_sync.py:136-137), so corners may float or sink on hills. No screenshot confirms either way.
- Does the root color multiply really dim non-override pieces by 0.75 in the live build? The shader path suggests yes, but this needs a live A/B capture by Jaimie's GPU session.
- Is Entity creation for construction swaps measurable as a hitch at FAST speed with several simultaneous builds? Prewarm covers model parse, not Entity construction. A KINGDOM_FPS_SLOWLOG soak would answer it.
- Are the non-placeable temple variants and palace planned to ship? If so, they need prefabs before launch. If not, remove them from the fixtures that cause the WK150 clipping noise.


## [gfx:lighting]

**Current state:** Default (shadows OFF) render is effectively unlit with hand-baked shading. Entity.default_shader=unlit_shader (ursina_app.py:153). AmbientLight(0.34,0.38,0.44) + DirectionalLight (ursina_renderer.py:378-393) exist but no active shader reads p3d_LightSource, so they do nothing. Three separate hardcoded lighting models: factor_lit shader (kenney_material.py:83-98, VIEW-space key/fill), instanced nature shader (instanced_nature_renderer.py:140-154, world sun, ambient 0.55), and terrain_fog_shader (no lighting at all). Sky/clear color fixed (0.53,0.72,0.88) (ursina_app.py:165). Panda exp fog (density 0.005, ursina_app.py:180-190) is set, but no game shader consumes fog. Zone-fog color lerp (ursina_app_camera.py:302-363) runs each frame. Fog-of-war = charcoal (51,51,58) mixed in terrain shader. No time-of-day, no color grade, no vignette. Shadows opt-in via KINGDOM_URSINA_DIRECTIONAL_SHADOWS (config.py:330), off for perf (WK31). Unit blob shadows off by owner taste (instanced_unit_renderer.py:163-171).

**Issues:**
1. [HIGH] **Scene lights are decorative; three inconsistent hardcoded lighting models** — Ambient/Directional lights affect nothing in default mode. factor_lit computes light in VIEW space (camera-relative), so building shading shifts as the EditorCamera orbits. Nature shader uses a different world sun and ambient. Terrain and sprites have none. No single sun, so mood/time-of-day and shadow direction cannot be coherent.
   - evidence: ursina_renderer.py:378-393; kenney_material.py:90-95; instanced_nature_renderer.py:140-146; ursina_app.py:153; kenney_gltf_ursina_integration_guide.md:136-146
2. [HIGH] **Atmospheric distance fog is almost certainly dead; horizon is a hard cut** — WK53 sets Panda exp fog, but the default shader was switched to unlit_shader and no shader (terrain, nature, unit, sprite, factor_lit) implements fog; grep finds no p3d_Fog/gl_Fog in game/. The result is a hard charcoal silhouette against flat sky blue at zoom-out, and zone-fog color lerp does wasted per-frame work. If it were live, zone colors would still mismatch the constant clear color.
   - evidence: ursina_app.py:153,158,180-190; ursina_app_camera.py:19-25,302-363; ursina_app_frame.py:374-381; docs/screenshots/mythos_soak/out_fast_maximized_evaluation_20261024/shot_m02_00.png
3. [HIGH] **Terrain relief is unshaded: normals computed then ignored** — The ground mesh computes per-vertex normals for up to 5.0 units of height, but terrain_fog_shader declares no p3d_Normal and does no lambert. Hills read as flat texture, losing the easiest depth cue on the largest surface.
   - evidence: ursina_terrain_ground_mesh.py:164-193,208-224; terrain_fog_shader.py:19-95; config.py:476
4. [MEDIUM] **Fog-of-war charcoal clashes with sky; the world reads as a floating tile** — UNSEEN/SEEN overlay is flat (51,51,58) grey over a blue sky. Most of the 250x250 map is unexplored early, so the screen is dominated by dark slate with a hard edge. In the evaluation shots the explored patch floats in a void.
   - evidence: ursina_fog_overlay.py:82-91; config.py:359; docs/screenshots/evaluation_polish_20261024/final_live/ursina_20261024_231731_424.png; shot_m02_00.png
5. [MEDIUM] **Palette cohesion: saturated teal trees vs green ground and tan HUD** — Trees render cyan/teal against desaturated green terrain; palette is patched with ad-hoc multipliers (pack tint 0.75, tree 0.65, scatter 1.2, seen-prop 0.5) rather than one grade. Kenney vertex/base colors are linear and never gamma-encoded in the custom shaders (unverified). The 3D world has no unified color treatment, so it clashes with the brown HUD.
   - evidence: kenney_material.py:280-293; config.py:349,369; instanced_nature_renderer.py:152-154; evaluation_polish_20261024/final_live screenshot
6. [MEDIUM] **Shadow mode is unusable and units/buildings lack ground anchoring** — Directional shadows (when on) only affect entities using lit_with_shadows_shader (buildings). Terrain, trees and units use custom shaders with no shadow sampling, so shadows would be partial and inconsistent. Default off for cost, which is correct, but nothing replaces it. Buildings and billboard units have no contact shadow, so they look pasted on.
   - evidence: config.py:327-340; ursina_entity_render_collab.py:211-226,258-260; ursina_app.py:152-153; instanced_unit_renderer.py:163-171
7. [MEDIUM] **No time-of-day or mood variation; static sky** — No day/night or dusk logic exists anywhere in game/. A raid warning ('INCOMING: Goblin Raid') changes nothing in the scene, which wastes a free drama channel. pause-frozen timebase.now_ms() exists as a deterministic render-side clock source.
   - evidence: grep day_night|time_of_day|night in game/ finds nothing; ursina_app.py:165-168; timebase.py:61-71
8. [LOW] **No post-grade or vignette; HUD overlay is a full-window dirty-band texture** — No color grade, vignette or sky gradient. Baking vignette into the pygame HUD would dirty the whole texture each frame and violate the HUD upload guardrail, so it must be a separate static quad.
   - evidence: .cursor/rules/11-fps-performance-guardrails.mdc (Hard DON'Ts: full-window upload); ursina_app.py:239-250

**Recommendations:**
1. **Terrain lambert shading from existing normals** [impact=high effort=S owner=09]
   - what: Add p3d_Normal + u_sunDir/u_ambient uniforms to terrain_fog_shader. Compute shade in the VERTEX stage and pass it as one float. Normalize so flat ground (ny=1) keeps today's brightness. Optionally exaggerate the slope term in the CPU normal bake (~2-3x) so 5-unit relief reads.
   - why: Hills and valleys gain visible form on the largest surface, with flat areas unchanged.
   - files: game/graphics/terrain_fog_shader.py, game/graphics/ursina_terrain_ground_mesh.py
   - risk: Perf: vertex-stage only, zero added fragment ALU or draw calls; confirm at FAST+zoomed-out+80 swarm per rule 11. Digest: renderer-only, none.
2. **Real horizon fog in the terrain shader plus a matching FoW and sky palette** [impact=high effort=S owner=09]
   - what: Compute exp fog factor per vertex from view depth in terrain_fog_shader. Mix toward a u_horizonColor uniform. Drive that same color into base.setBackgroundColor/window.color. Retint UNSEEN/SEEN FoW from (51,51,58) to a blue-slate derived from the horizon. Delete or repurpose the dead Panda Fog and the per-frame zone-fog lerp (apply on zone change only).
   - why: The map edge fades into the sky instead of a hard charcoal cut, which gives scale and atmosphere when zoomed out, the game's main view.
   - files: game/graphics/terrain_fog_shader.py, game/graphics/ursina_app.py, game/graphics/ursina_app_camera.py, game/graphics/ursina_fog_overlay.py
   - risk: Perf: one exp per vertex plus one mix per fragment; removing the zone-fog per-frame Python is a small net win. No tree/grass density change. Digest: none.
3. **Single shared light/grade uniform block** [impact=high effort=M owner=09]
   - what: Define u_sunDir (world), u_sunColor, u_ambient, u_grade via render.set_shader_input. Port factor_lit (use world-space normals or CPU-rotated view-space sun), nature, terrain and unit shaders to read them. One GradeController owns the values; ursina_renderer lights become the source of truth.
   - why: One consistent sun across buildings, trees and ground. This is the prerequisite for coherent mood and time-of-day.
   - files: game/graphics/kenney_material.py, game/graphics/instanced_nature_renderer.py, game/graphics/instanced_unit_shader.py, game/graphics/ursina_renderer.py
   - risk: Perf: uniform reads only, no new passes. Must not re-trigger setShaderAuto black-render pitfall. Building shading will visibly change (needs live capture by the main session).
4. **Optional time-of-day cycle, gated OFF by default (KINGDOM_TIME_OF_DAY=1)** [impact=high effort=M owner=09]
   - what: Renderer-side controller reads pause-frozen timebase.now_ms() (read-only, never feeds the sim). It maps a ~10-sim-minute day to a keyframed preset (dawn/day/dusk/night): sun dir/color, ambient, horizon+clear color, grade. Apply at <=1 Hz, quantized, via render.set_color_scale plus the shared uniforms.
   - why: Dawn/dusk light makes long sessions visually dramatic and gives raids and boss fights a mood. Cost is free when off.
   - files: game/graphics/ursina_app_frame.py, game/graphics/ursina_app.py, config.py
   - risk: Perf: ~0 per frame, up to 1 state change per second on a root color scale (measure state-dirty cost at swarm). Determinism: reads sim clock only, no wall clock and no sim writes. Digest: none. Do NOT add night gameplay effects without a separate Sovereign decision.
5. **Raid/boss mood shift on wave warning** [impact=medium effort=S owner=09]
   - what: On the existing incoming-wave/boss-spawn event, tween the grade toward a cold dusk or red-tinted preset over ~4s and back after. Reuse the GradeController, read engine state read-only.
   - why: Threat becomes felt and readable before the first monster arrives.
   - files: game/graphics/ursina_app_frame.py
   - risk: Perf: none beyond R3/R4 controller. Digest: none if read-only on the render thread.
6. **One-pass palette and color-space audit** [impact=medium effort=M owner=09]
   - what: Decide gamma handling for linear baseColor/vertex colors in factor_lit and nature shaders (verify via an A/B capture). Collapse pack tint 0.75, tree 0.65, scatter 1.2 and seen-prop 0.5 into a documented palette/grade. Pull tree hue from teal toward the grass green. Use the KINGDOM_URSINA_ENV_SCATTER_BRIGHTNESS and KINGDOM_ENV_TREE_COLOR_MULT env knobs for A/B first.
   - why: Trees, ground and buildings read as one painted world instead of a collage.
   - files: game/graphics/kenney_material.py, game/graphics/ursina_environment.py, game/graphics/instanced_nature_renderer.py, config.py
   - risk: Perf: none. Protected: do not reduce tree/grass density. Needs main-session live captures (headless agents cannot judge).
7. **Baked contact-shadow decals under buildings** [impact=medium effort=M owner=09]
   - what: At building spawn, add a static low-alpha dark ellipse/rect quad on the terrain under each footprint (one shared mesh/texture, depth-write off, tied to terrain Y). Skip dynamic shadow maps.
   - why: Grounds buildings and gives depth, with far lower cost than shadow maps.
   - files: game/graphics/ursina_building_sync.py, game/graphics/ursina_prefabs.py
   - risk: Perf: +<=60 static transparent quads, far less than shadow-map cost; measure at swarm. Digest: none.
8. **Vignette plus subtle grade quad (opt-in)** [impact=low effort=S owner=09]
   - what: Add one static camera.ui quad with a prebaked radial-alpha texture, placed BELOW the pygame HUD overlay quad so HUD is not dimmed. Gate with KINGDOM_VIGNETTE=1. Do not bake into the HUD texture.
   - why: Focuses the eye on the center and unifies the image at near-zero authoring cost.
   - files: game/graphics/ursina_app.py, game/graphics/ursina_app_ui_overlay.py
   - risk: Perf: one full-screen alpha-blended quad (fill-rate; measure on integrated GPU, probably <0.5ms). Must not touch the HUD dirty-band path.

**Quick wins:**
- Retint FoW UNSEEN/SEEN constants at ursina_fog_overlay.py:84,91 from (51,51,58) to a blue-slate matching the horizon (A/B via the existing KINGDOM_URSINA_FOG_SEEN_ALPHA knob).
- Gate update_zone_fog_color (ursina_app_frame.py:374-381) to run only when zone target changes, or drop it until fog is live; it is a per-frame no-op that affects nothing on screen.
- Terrain shader: declare p3d_Normal and apply lambert in the vertex stage (3-line change, flats unchanged).
- Align the nature shader sunDir (instanced_nature_renderer.py:140) with the DirectionalLight vector (ursina_renderer.py:391-392) and document it as the single sun until R3 lands.
- Add capture scenario env presets (KINGDOM_URSINA_ENV_SCATTER_BRIGHTNESS, KINGDOM_ENV_TREE_COLOR_MULT, KINGDOM_UNIT_SHADOWS=1) so the main session can A/B palette and unit-shadow options in one capture run.

**Open questions:**
- Is Ursina 7's unlit_shader fog-free? Ursina is not installed in this environment, so this is inferred from the guide and the absence of fog code in game shaders. Confirm with a live capture that toggling the Panda fog density changes nothing.
- Does render.set_color_scale compose multiplicatively with per-entity Entity.color for the custom shaders? Terrain, factor_lit and sprite shaders read p3d_ColorScale, but the unit and nature shaders do not, so they need a uniform. Confirm cost at the swarm.
- Are the custom shaders under-gamma-encoding linear glTF base colors (cause of the teal trees and the repeated WK32 darkening)? Needs an A/B live capture.
- Why exactly did the owner dislike the instanced unit blob shadows (size, alpha, shape)? A softer, smaller, low-alpha variant may be acceptable; this needs taste input before any re-enable.


## [gfx:screens]

**Current state:** Read 14 PNGs (newest first). The shipped 3D (Ursina) look is a flat desaturated teal-green terrain patch floating in a flat grey-navy void, with a few Kenney stone/wood buildings, teal cone trees, tiny billboard units, and a tan/brown 2D HUD (top bar, bottom bar, speed buttons, perf overlay). Many wk142/wk143/manual shots are the older 2D pygame renderer (bright green tile grass, cobble road, fog-of-war black/dark-green). 80-monster swarm shots show hero name labels and green HP bars clumping into unreadable text. WK150 clipping audit shots are extreme-tilt cameras. Modal quest UI is a clean tan panel with an Adventure Ledger sub-pane. The art identity is split across two renderers, and the 3D scene lacks sky, atmosphere, horizon, lighting and depth cues.

**Strengths (do not break):**
- HUD tan/brown palette with gold Gold counter and red enemy counter is consistent and legible at 1920x1080.
- Kenney stone/wood kitbash buildings and windmills have good silhouette, texture and scale when viewed at normal 3D camera (shot_0001_m01_s03_normal_n.png).
- Orange 'INCOMING: Goblin Raid' banner and boss tell/phase tooltip give clear event messaging.
- Quest modal layout logic (1 type, 2 target, 3 reward, ledger pane) is clear and well-aligned left edges.
- Hero names/gold floaters and green HP bars convey state at close zoom (manual screenshot).

**Issues:**
1. [HIGH] **World floats in a flat grey void** — The 3D map is an irregular green blob with a feathered edge on solid #2f3036 background. There is no sky, horizon, fog gradient or edge treatment, so it reads as a debug tile patch, not a kingdom. This is the biggest amateur-vs-pro gap at first glance.
   - evidence: docs/screenshots/evaluation_polish_20261024/final_live/ursina_20261024_231731_424.png; docs/screenshots/mythos_soak/normal_fast_maximized_evaluation_polish_labels_20261024/shot_m02_00.png
2. [HIGH] **Swarm/combat is unreadable at gameplay zoom** — In the 24 heroes vs 80 enemies fight the units are ~6px dots. Overlapping name labels, green HP bars and '$200' gold text form one clump around the castle. The player cannot tell who is winning, and no dramatic focal point exists. The 'GAME OVER - Castle Destroyed!' line is also stacked 5x in red at top-left.
   - evidence: docs/screenshots/mythos_soak/normal_fast_maximized_evaluation_polish_labels_20261024/shot_m02_00.png (units near x=850-1150,y=480-700; duplicate red text x=8,y=50-106)
3. [HIGH] **Terrain is flat and monochrome** — Single desaturated teal-green, mid-value ground with repeated leaf-noise texture and no height variation or lighting. Teal cone trees and teal shrubs share nearly the same hue as the ground, so silhouettes lack contrast. Orange/red props are the only accent. Forest density is protected, so fix color/value separation, not count.
   - evidence: docs/screenshots/evaluation_polish_20261024/final_live/ursina_20261024_231731_424.png; docs/screenshots/wk150_unit_building_clipping_audit/proof/raw/shot_0001_m01_s03_normal_n.png
4. [HIGH] **Mixed 2D placeholder bars and 3D buildings** — Several building types render as flat brown label-bars with a tiny brown roof triangle (a 2D fallback billboard) beside textured 3D stone houses and windmills. The result is two incoherent visual languages, and the bars look like broken UI sitting on the ground.
   - evidence: docs/screenshots/wk150_unit_building_clipping_audit/proof/raw/shot_0001_m01_s03_normal_n.png (bars at ~y=200,290,665); shot_0018_m01_s54_dense_heroes.png (bars at left); shot_0020_m01_s00_priority_candidate.png
5. [MEDIUM] **Buildings tilt/slab and overlap at low camera angles** — At low/oblique camera, 3D models appear as giant slanted slabs. Towers and houses interpenetrate or stack with no contact shadow. Billboard heroes sit on top of the roofs or overlap walls, with no depth sorting cue. Contrived audit camera, but it shows how fragile close-ups are.
   - evidence: docs/screenshots/wk150_unit_building_clipping_audit/proof/raw/shot_0020_m01_s00_priority_candidate.png (right half); shot_0018_m01_s54_dense_heroes.png (center tower, heroes at x=1000-1100)
6. [HIGH] **Boss encounter visuals are low-impact and cut off** — The Ashwing the Red dragon scene is a tiny sprite on the far-left screen edge, so the star of the quest is not framed. 'FIRE BREATH' tell text and a 'LE' fragment collide with the castle, and 'Ashwing the Red' label is garbled over fire. A huge unlabeled dark-red square (lair?) dominates the frame instead.
   - evidence: docs/screenshots/wk143_dragon_hunt_showcase/dragon_hunt_showcase_world.png (dragon x=0-250,y=540-780; red square x=862-1062,y=443-642)
7. [MEDIUM] **HUD overlap and unfinished chrome** — Hero panel title/tip text overlaps ('Tip: Press B...' over 'Warrior Lv.1'), and the castle label 'CASTLE' is overprinted by a unit sprite ('CA_LE'). Top/bottom bars have decorative stripe artifacts floating mid-bar. The perf overlay sits on top of the minimap in 2 shots. The speed buttons are bright white, off-palette. HOUSE/HOUSE labels collide. The right sidebar is a blank tan slab with floating beige rectangles.
   - evidence: docs/screenshots/wk142_rescue_revenge_ui/ui_panels_hero.png (panel x=5-240,y=55-130; castle x=925-995,y=540); docs/screenshots/manual/screenshot_20260218_160457_377.png (HOUSE/HOUSE x=448-535,y=403; sidebar x=1545-1915); final_live/ursina_...231731_424.png (perf overlay on minimap x=0-316,y=890-1120)
8. [MEDIUM] **Modal quest UI is functional but visually flat** — Tan panel with grey-blue ledger pane has no ornament, icons, parchment texture, or hierarchy beyond font size. Reward amounts in tiny green are low contrast on tan. The Create Quest button is disabled-grey and nearly invisible. A big empty area sits below the buttons on the left. The modal sits over a 2D scene, with no dim/blur depth. It reads as a tool dialog, not fantasy quest-giving.
   - evidence: docs/screenshots/wk142_rescue_revenge_ui/wk142_blackbanner_rescue_modal_active_1920x1080.png (reward x=590-940,y=433; button x=1236-1416,y=805; empty x=504-1010,y=510-790); docs/screenshots/evaluation_current_20261024/quests/quest_chain_launcher_ui.png

**Recommendations:**
1. **Add sky/horizon backdrop and world-edge treatment** [impact=high effort=M owner=09]
   - what: Replace flat clear-color with a vertical gradient sky card or skybox, distance fog tinted to the sky, and dress map edges (cliffs/water ring or dark vignette fade). Keep the camera framing and unit counts untouched.
   - why: Instantly converts 'debug patch in void' into a place; largest perceived-quality jump per hour of effort.
   - files: game/graphics/ursina_environment.py, game/graphics/ursina_renderer.py
   - risk: perf: one static fullscreen/skybox draw plus fog; verify at FAST + zoomed-out + 80 monsters with KINGDOM_FPS_SLOWLOG. No sim/digest exposure.
2. **Terrain color grade, value contrast and sun lighting** [impact=high effort=M owner=09]
   - what: Shift ground toward warmer olive/green with patch variation (macro color noise, path-wear, darker forest-floor under trees). Move trees/shrubs off teal to darker green with light-edge tint. Add a directional light plus cheap blob shadows under buildings and units.
   - why: Silhouettes pop against ground, buildings seat in the world, and the palette matches the warm HUD.
   - files: game/graphics/ursina_terrain.py, game/graphics/ursina_environment.py, assets/
   - risk: perf: texture/tint and blob-shadow quads only; no tree density or grass stride changes. Use instanced shadow quads.
3. **Swarm readability: LOD labels, aggregate HP, threat focus** [impact=high effort=M owner=08]
   - what: Hide per-unit name labels and HP bars beyond a zoom threshold, except for selected, boss, or wounded units. Show a faint threat-ring or team-colored ground disc under units, plus an aggregate banner for fights ('24 heroes vs 80 goblins'). Dedupe the repeated 'GAME OVER' HUD line.
   - why: Large fights become legible and dramatic instead of a text smear.
   - files: game/graphics/instanced_unit_labels.py, game/ui/hud.py, game/presentation/
   - risk: perf-positive if labels are culled. Presentation-only; no digest exposure.
4. **Replace 2D fallback building bars with 3D prefabs** [impact=high effort=L owner=15]
   - what: Audit which building types still render as brown label-bar sprites in Ursina (those with no 3D prefab). Kitbash prefabs for each, or at minimum give the fallback a stand-in 3D low-poly box with roof and the same stone/wood palette. Keep floating name labels optional.
   - why: Visual coherence of the town; no more broken-looking ground bars.
   - files: assets/prefabs/, tools/assets_manifest.json, game/graphics/ursina_buildings.py
   - risk: low (asset validation: run tools/validate_assets.py --report). No digest exposure.
5. **Boss encounter framing and tell VFX** [impact=high effort=M owner=09]
   - what: Boost Ashwing sprite scale and add a ground telegraph (cone/circle with pulse) for Fire Breath. Auto-nudge camera to keep boss plus party in frame on encounter start. Fix the overlapping label/FIRE text with a single anchored callout. Label or replace the huge dark-red lair block with a real lair model.
   - why: Dragon hunt is the headline drama beat. It should read as epic at a glance.
   - files: game/graphics/vfx.py, game/graphics/ursina_camera.py, game/presentation/
   - risk: camera nudge is presentation-only; keep out of sim tick path.
6. **HUD polish pass: alignment, palette, panel chrome** [impact=medium effort=M owner=08]
   - what: Fix the hero panel header/tip overlap and sidebar empty state. Remove floating stripe decals or make them real ornaments. Restyle speed buttons to the tan/dark-brown palette with an active-state gold. Anchor perf overlay away from minimap. Add parchment texture, corner trims and icons to modal panels. Ensure the disabled Create Quest has clear enabled/disabled contrast and reward text uses a readable gold on dark chips.
   - why: A cohesive, finished-looking UI sells the 'fantasy kingdom' tone even when the world art is simple.
   - files: game/ui/hud.py, game/ui/, game/ui/quest_modal.py
   - risk: low; UI-only. Must run capture_screenshots and verify alignment before done.
7. **Building seating: contact shadows and billboard depth cues** [impact=medium effort=M owner=09]
   - what: Add soft AO/contact shadow decals under buildings, a small depth bias or outline so billboard units draw correctly vs walls/roofs, and clamp low-camera pitch to avoid the slab-wall view. Follow the wk150 audit candidate list.
   - why: Removes the visible interpenetration and floating sense that undermine 3D credibility.
   - files: game/graphics/ursina_buildings.py, game/graphics/ursina_camera.py, docs/screenshots/wk150_unit_building_clipping_audit/
   - risk: perf: decals are instanced quads; verify with soak tools. Camera clamp is presentation-only.
8. **Canonical capture suite for 3D hero shots** [impact=medium effort=S owner=12]
   - what: Add a fixed set of Ursina 1920x1080 scenarios (normal-zoom town, zoomed-out swarm, boss fight, quest modal over 3D) with named baselines. The docs/screenshots set is dominated by stale 2D-renderer captures and 1536x864 audit angles, so regressions are hard to judge.
   - why: Gives the team a before/after yardstick for every art change.
   - files: tools/capture_screenshots.py, tools/run_ursina_capture_once.py
   - risk: low; tooling only.

**Quick wins:**
- Dedupe the repeated 'GAME OVER - Castle Destroyed!' HUD lines (shot_m02_00.png shows 5 stacked copies).
- Move the hero-panel 'Tip: Press B...' line so it does not overprint the 'Warrior Lv.1' header (ui_panels_hero.png).
- Restyle speed buttons from white to tan/brown palette with a gold active state.
- Make the Create Quest disabled/enabled states and green reward numbers readable (higher-contrast gold on dark chip).
- Change the clear color from flat grey-navy to a warm dusk gradient or vignette behind the 3D map.


## [gfx:terrain]

**Current state:** Ground = one heightmap-displaced Mesh (62.5k verts, 2x sub-tile) using terrain_fog_shader: samples ONE texture (floor_ground_grass.png, tiled every 2 tiles, Texture(filtering=None)) times a fog-of-war texture; no lighting, no fog term, no noise (ursina_terrain_ground_mesh.py:139-225, terrain_fog_shader.py:59-93). Props are per-tile Entities from build_3d_terrain (ursina_terrain_build.py:272-453): PATH tile = path_stone model; WATER tile = flat unlit blue quad; grass clump on ~1/9 grass tiles (default profile (1,3)); doodad on ~1/11 grass tiles from one global list; rock via hash%503. Static props are flatten_strong'd into 8x8 fog batches. Trees (~2k) go to InstancedNatureRenderer (pos+scale only, one lambert shader). Zones (world_zones.py) only bias tree count, rock_density, elevation and fog color. Note: docs/screenshots/after_4x_graphics is the old 2D pygame look (Feb 2026), not current; current Ursina look is evaluation_polish_20261024/final_live.

**Strengths (do not break):**
- Hash-based deterministic scatter keeps placement stable per tile, no global RNG in render
- Static fog-batch flattening and instanced trees already deliver the perf budget; forest density intact
- Fog-of-war composed inside the ground shader in one draw (no z-fighting)
- Heightmap pipeline with castle plateau, zone elevation bias and get_terrain_height for all prop/unit Y
- Zone fog color lerp exists as a hook for biome mood
- 21 tree meshes, ~25 rock/stone meshes, flowers/mushrooms/logs/stumps already shipped and under-used

**Issues:**
1. [HIGH] **Palette reads wrong: cyan conifers, red-brown boulders, dark teal ground** — Latest live Ursina capture (2026-10-24) shows trees as saturated cyan/teal, rocks/stumps red-brown, ground a murky blue-green. Not the Kenney Nature Kit natural greens/greys; hurts the cozy Majesty feel. Tree tint 0.65 / pack tint 0.75 darkening is applied on top. Root cause unproven (see open_questions).
   - evidence: docs/screenshots/evaluation_polish_20261024/final_live/ursina_20261024_231731_424.png; docs/screenshots/instanced_melee.png/ursina_melee_combat_20260601_163344_735.png; game/graphics/kenney_material.py:426-444; instanced_nature_renderer.py:120-160
2. [HIGH] **Terrain is unlit and ignores its own normals; hills read flat, no aerial perspective** — Mesh builds per-vertex normals but the fragment shader only does texture*color mixed with fog texture. No lambert, no slope shading, no distance fog (Panda Fog does not affect custom GLSL). Trees do get lambert, so ground and trees are lit inconsistently and elevation (TERRAIN_HEIGHT_SCALE=5) is lost.
   - evidence: game/graphics/ursina_terrain_ground_mesh.py:164-193 (normals), terrain_fog_shader.py:59-93 (no p3d_Normal, no light/fog), instanced_nature_renderer.py:135-150 (trees lit)
3. [HIGH] **Ground is one tiled texture with no variation, nearest-filtered, no mipmaps** — A single 2-tile-repeat grass albedo across a 250x250 map gives visible repetition; Texture(filtering=None) means nearest sampling without mip chain, so zoomed-out (player's usual view) it shimmers/noises during pan and at FAST speed.
   - evidence: ursina_terrain_ground_mesh.py:139-146,307,321; docs/screenshots/wk66_after_w2/ursina_base/ursina_base_20260529_121014_024.png
4. [HIGH] **No biome look: zones affect counts only; WK132 rock_tiles never rendered** — Mountains/Canyon/Darkwood/Castle Town render with identical ground, same doodad list and same tree-model hash. world.rock_tiles (zone-biased, dedicated RNG) has no consumer; renderer still uses hash%503, so rock_density 3.0 in Mountains is invisible.
   - evidence: game/worldgen.py:137-165; grep rock_tiles = only worldgen.py; ursina_terrain_build.py:439-441; world_zones.py:50-139; _scatter_model_index ursina_environment.py:213
5. [MEDIUM] **Roads are floating stone hexes, not a path; dirt/sand/water textures unused** — Every PATH tile spawns a path_stone model on grass ground; in captures they read as scattered grey hexes with grass between. No worn dirt near buildings, no road edge blending, no shoreline sand. floor_ground_dirt/sand/water(_green)/grass_overlay PNGs ship in Textures but are referenced by no code.
   - evidence: ursina_terrain_build.py:280-296; docs/screenshots/instanced_melee.png/ursina_melee_combat_20260601_163344_735.png; grep floor_ground_dirt|sand|overlay = no code hits; worldgen.py:99-109 (straight 2-wide cross only)
6. [MEDIUM] **Trees are monotone: same facing, same size, uniform tint, no wind, no species by zone** — Instance buffer holds only (x,y,z,scale); no yaw, no scale/tint jitter, no sway. Model chosen by tile hash independent of zone (21 tree meshes available, so Darkwood and meadow look the same). Forest density is great but reads as copy-paste.
   - evidence: instanced_nature_renderer.py:96-118 (posScale only), 120-160; ursina_terrain_build.py:354-355,386-392; ursina_terrain_growth_sync.py:275
7. [MEDIUM] **Water is flat blue unlit per-tile quads with a hard heightmap clamp** — Each water tile is its own quad (color 0.24,0.48,0.82, unlit_shader), no animation, shore, foam or depth tint; lake edge is a hard clamp to TERRAIN_WATER_LEVEL=1.0 at 2x grid res. Only one lake per map. Shipped floor_ground_water*.png unused.
   - evidence: ursina_terrain_build.py:297-312; worldgen.py:36-48,274-279; config.py:486
8. [MEDIUM] **World feels static: no ambient life, no wind, no day/time mood** — No butterflies, birds, fireflies, drifting leaves, chimney smoke or dust anywhere in game/ or ai/ (grep). Only zone fog color shifts. Between combats the screen is motionless; adds nothing for the 'readable and dramatic' goal.
   - evidence: grep butterfl|critter|firefl|wildlife over game/ ai/ = 0 hits; ursina_app.py:164-194 (only static sky+fog color)

**Recommendations:**
1. **Unify terrain/tree shader lighting + distance fog + mip filtering** [impact=high effort=S owner=09]
   - what: In terrain_fog_shader add p3d_Normal lambert (same sunDir/ambient as instanced_nature_shader), slight slope darkening, and exp distance fog tinted to sky/zone fog color; apply the same fog to instanced_nature_shader. Switch ground texture to LINEAR_MIPMAP_LINEAR min, NEAREST mag, anisotropy 4.
   - why: Hills and vistas gain depth, shimmer when panning zoomed-out disappears, trees and ground match lighting.
   - files: game/graphics/terrain_fog_shader.py, game/graphics/ursina_terrain_ground_mesh.py, game/graphics/instanced_nature_renderer.py
   - risk: Perf: ~10 extra ALU/fragment over ~1.6M frags, mipmaps reduce texture-cache misses (net neutral); must soak at FAST+zoomed-out+80 swarm per rule 11. No digest/determinism exposure (render-only).
2. **Palette audit pass on nature assets** [impact=high effort=S owner=09]
   - what: Diff rendered tree/rock/ground colors against raw GLB/obj material colors (Nature Kit) and the albedo swatch capture in docs/screenshots/wk32_nature; find why foliage renders cyan (baked-vertex-color / sRGB / tint path) and fix; retune 0.65/0.75 tints and URSINA_ENV_SCATTER_BRIGHTNESS to natural green/grey/brown, with a warm-sun tint.
   - why: Single biggest first-impression fix: trees look green and the ground looks like grass, not teal fog.
   - files: game/graphics/kenney_material.py, game/graphics/instanced_nature_renderer.py, game/graphics/ursina_environment.py, config.py
   - risk: low (render-only; needs Jaimie live capture to confirm)
3. **Terrain splat layer: macro noise, biome tint, roads, worn paths, shore** [impact=high effort=M owner=09]
   - what: Add a per-tile RGBA 'surface' texture (1px/tile, sampled with existing v_fog_uv, same upload pattern as the fog texture): channels = dirt weight, sand weight, zone tint, wear. Fill at build from tile types + get_zone_blend; bilinear gives soft edges. Shader mixes dirt/sand/grass-overlay PNGs plus one 256px tileable noise tap (world-space, ~16-tile period) for brightness/hue breakup. Re-upload when buildings are placed to paint worn dirt around footprints and desire lines. Replace per-tile path_stone with dirt road + sparse stones.
   - why: Kills tiling, makes roads read as roads, towns look lived-in, biomes are distinguishable at a glance.
   - files: game/graphics/terrain_fog_shader.py, game/graphics/ursina_terrain_ground_mesh.py, game/graphics/ursina_terrain_build.py, game/graphics/ursina_terrain_fog_collab.py
   - risk: Perf: +2-3 texture taps per fragment on the single ground draw (watch iGPU per W6 note); path_stone removal cuts ~1k entities; texture re-upload is rare (building placement). Sim untouched: read tiles/zones/buildings only; no digest exposure.
4. **Tree variation and wind in the instanced shader** [impact=high effort=S owner=09]
   - what: Derive yaw (0-360), scale jitter (+-15%), and hue/value tint jitter from a hash of gl_InstanceID or instance position inside the vertex shader (no buffer layout change); add vertex sway weighted by height using one global time uniform (render clock, not sim clock). Optional autumn/dark tint per zone via tile-hash lookup.
   - why: Forests stop looking cloned and the world gently moves, at zero draw-call cost.
   - files: game/graphics/instanced_nature_renderer.py
   - risk: Perf: ~15 ALU/vertex on already-instanced draws, one uniform/frame; no extra draw calls. Determinism: use render time (wall clock is fine in graphics, not sim). Digest none.
5. **Zone-aware scatter: wire rock_tiles, species and doodad palettes per biome** [impact=high effort=M owner=09]
   - what: Replace hash%503 with world.rock_tiles; choose rock model by zone (Mountains/Canyon: tall/spire rocks and clusters; Castle Town: few small stones). Zone-keyed tree model sets (Darkwood tall pines, meadow oak/round, mountains small pines) and doodad sets (Darkwood mushrooms/logs/stumps, flowers near town). Keep tree tile positions from sim untouched; swap only the mesh index.
   - why: Walking north vs south now looks and feels different; WK132 rock work finally visible.
   - files: game/graphics/ursina_terrain_build.py, game/graphics/ursina_environment.py, game/worldgen.py
   - risk: Perf: static-batched props, build-time only; rock count rises in Mountains/Canyon (vertex load only). No digest exposure: rock_tiles already on dedicated RNG stream; renderer reads only.
6. **Real water: merged mesh, animated shader, shore blend** [impact=medium effort=M owner=09]
   - what: Merge water tiles into one mesh per lake (or one chunk mesh), shader with scrolling normal/ripple using floor_ground_water.png, depth tint from heightmap delta, foam line at shore, soft sand ring via the splat layer. Optionally 2-3 lakes/ponds via worldgen on the dedicated RNG stream.
   - why: Lake becomes a landmark with life instead of a blue sticker.
   - files: game/graphics/ursina_terrain_build.py, game/graphics/terrain_fog_shader.py, game/worldgen.py
   - risk: Perf: replaces N quads with ~1 draw; fragment cost only over water pixels. Extra lakes change world_gen layout, so any worldgen change must use a dedicated stream and be reviewed against the WK67 digest (scenario has no enemies but shares map) - default off or Sovereign approval.
7. **Instanced ambient life layer** [impact=medium effort=M owner=09]
   - what: One instanced billboard draw for butterflies/bees (day, near flowers), birds crossing high, fireflies, drifting leaves in Darkwood, dust/smoke wisps over castle chimney; motion computed in the vertex shader from time + instance seed; spawn only within a radius of camera focus; fade out when zoomed fully out. Use a graphics-local random.Random, never sim RNG.
   - why: Constant gentle motion makes quiet moments pleasant and the kingdom feel alive.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/ursina_renderer.py
   - risk: Perf: 1 draw call, <=64 instances, zero CPU per-instance updates, hidden at max zoom-out so the 80-monster FAST case is unaffected. Determinism: render-only, no sim reads beyond snapshot.
8. **Terrain capture scenarios for review loop** [impact=medium effort=S owner=12]
   - what: Add per-biome Ursina capture presets (Castle Town, Darkwood, Mountains, Canyon, lake shore; zoomed-out and close) using the env-knob capture tool so the PM/main session can verify terrain changes with crop+upscale; include before/after PNG diff.
   - why: Terrain look has no current evidence set; every change above needs live screenshot checks.
   - files: tools/run_ursina_capture_once.py, tools/capture_screenshots.py
   - risk: low (tools only)

**Quick wins:**
- Set ground texture mipmapped min filter + anisotropy (ursina_terrain_ground_mesh.py:307) - removes zoomed-out shimmer for free.
- Add `in vec3 p3d_Normal` lambert to terrain_fog_shader using the same sunDir/ambient constants as instanced_nature_shader (normals already built at ground_mesh.py:164-193).
- In instanced_nature_shader vertex stage, hash gl_InstanceID into yaw and +-15% scale; rotate posScale offset accordingly.
- Replace hash%503 rock gate (ursina_terrain_build.py:439-441) with `(tx,ty) in world.rock_tiles`.
- Remap _scatter_model_index tree/doodad choice by get_zone() (render-side only) so Darkwood gets tall pines and mushrooms, Mountains get tall rocks.

**Open questions:**
- Why do conifers render cyan: baked vertex-color path (_bake_per_geom_material_to_vertex_colors), GLB sRGB vs linear, or pack tint? Needs a live capture on Jaimie's GPU box.
- Lake water_level=1.0 vs surrounding flat ground heights (~0.3-1.0 after flatness exponent 2.5): is the lake a visibly raised plateau? Check a close shoreline capture.
- Does the default grass profile (1 clump on ~1/9 grass tiles) look sparse in current live play? Any increase must come from instancing grass, never from cuts elsewhere.
- Does URSINA_DIRECTIONAL_SHADOWS stay off in shipped builds (config.py:330-335)? If on, terrain/tree shaders need shadow sampling for consistency.


## [gfx:units]

**Current state:** Default path is the instanced renderer (game/graphics/instanced_unit_renderer.py): camera-facing quads, one 2048 atlas (unit_atlas.py, 48px cells, nearest), 3-texel instance buffer (pos+xscale, uv, yscale+3 spare floats). Clips come from Hero/Enemy/WorkerSpriteLibrary. Base clip is picked from state in _*_base_clip_dto: heroes idle/walk/inside, enemies idle/walk, guard idle/walk/attack/dead, peasants idle/walk/work/dead, tax collector idle/walk/collect/return/rest. Hurt/attack/dead are one-shots from sim anim_trigger_seq. Facing is a sticky x-delta flip for heroes and enemies only. HP bars are a single instanced draw (flat green/red/gray). Names and gold use a pooled 64-Text zoom-LOD label pool. Selection is a cyan "[ name ]" label only. Unit blob shadows are OFF by default (WK128, owner dislikes them). There is no hurt flash, outline or selection ring. VFX particles (hit, kill, heal) run only through the pygame VFXSystem.render. Ursina gets only projectile billboards.

**Strengths (do not break):**
- Instanced path covers all unit kinds with terrain-Y, linear tick interpolation and a bounded label pool; keep that perf profile.
- Anim state is keyed on stable entity_id with a sim-owned anim_trigger_seq; the clock is deterministic under capture.
- Nearest-neighbour sampling and a hard alpha cutout keep pixels crisp.
- Per-enemy size scaling already exists (WK137 bosses), and the atlas packs bosses.
- Label pool has collision rejection, a selected-unit priority bypass and zoom hysteresis.
- Spare instance texel2.y/z/w and a fixed-bin overlay pipeline make shader-side features cheap.
- Blob shadows were removed on explicit owner taste; any replacement must stay subtle.

**Issues:**
1. [HIGH] **Units hover; ground anchor differs by unit kind** — Hero, enemy and guard art ends at row 31 of the 48px cell, but the quad centre is terrain + scale/2. Feet float about 0.35 of quad height (about 0.33 world units, close to a hero's whole body height). Peasants and tax collectors end on row 48, so they are grounded. With shadows off, units look like they hover and are inconsistent with each other. It also detaches the visual position from the ground anchor that the WK150 clipping audit measured.
   - evidence: game/graphics/instanced_unit_renderer.py:~600 (wy = terrain_y + HERO_SCALE*0.5), ~655, ~680; alpha bbox of assets/sprites/heroes/warrior/idle = (15,12,41,31); workers/peasant/idle bottom=48; docs/screenshots/wk137_initial_wave/warchief_vs_goblin_crop8x.png
2. [HIGH] **No death, hit or kill feedback in 3D** — Dead enemies, guards and peasants are removed from the snapshot (sim cleanup) and also skipped by `if not is_alive`, so the exported 'dead' clips (4 frames on goblin, skeleton, bandit, guard) never show. Dead heroes vanish too. Hit sparks, kill puffs and heal motes exist only in the pygame particle path. There is no hurt flash and no damage numbers, so the only damage cue is a 0.24s hurt pose and the HP bar.
   - evidence: instanced_unit_renderer.py:~590 (`if not e.is_alive: continue`); game/sim_engine.py:1063-1066,1327-1332 (dead culled); game/graphics/vfx.py:343-425 (_spawn_hit/_spawn_kill/_spawn_heal) have no consumer in any ursina*.py; hero_sprites.py:56-62 (no dead action)
3. [HIGH] **Peasants, guards and tax collector never face their travel direction** — Only the hero and enemy loops call _facing_for_dto and flip the UV. Peasants, guards and the tax collector always face right, so they moonwalk when going left. A guard attacking a left-side enemy swings away from it. The legacy path and the pygame worker renderer have the same gap.
   - evidence: instanced_unit_renderer.py:~620-690 (peasant/guard/tc loops have no facing call); ursina_unit_sync.py:182,280 (facing only for heroes and enemies)
4. [MEDIUM] **Walk cycle is not tied to movement speed (skating)** — Walk plays at a fixed 0.10s/frame (0.8s cycle) on the wall-clock. A hero moves 120 px/s (3.75 world units, about 3 per cycle), a wolf 138 and a goblin 90, against a visible body of about 0.4 units. Feet visibly skate, and it is worse at 2x speed because the anim clock is not scaled. Units also keep walking in place while paused.
   - evidence: hero_sprites.py:51 (walk frame_time=0.10); enemy_sprites.py walk 0.10; config.py:266,289,299; ursina_units_anim.py:20-37 (clock is perf_counter, no speed term)
5. [MEDIUM] **Attack animation is late, truncated and always the same variant** — The attack one-shot is queued when damage lands, so the swing starts after the hit and the HP bar drop. Clips are merged multi-strip animations. Warrior is 28 frames at 0.07s = 1.96s against a 1.0s cooldown, so each hit restarts at frame 0 and only about the first 14 frames show (Attack01 plus 70% of Attack02, never Attack03). Bandit is 34 frames = 2.4s against 1.5s. A hurt trigger overwrites an attack trigger and restarts on every hit, so swarm melee flickers. Enemies in range sit on the idle clip between hits.
   - evidence: hero.py:770 (on_attack_landed queues attack); enemy.py:581; hero.py:141 attack_cooldown_max=1000; Map_actions.csv:4-6 (Knight 7+10+11 frames); ursina_units_anim.py:_unit_anim_state replace logic; instanced_unit_renderer.py:~500-522
6. [MEDIUM] **Instanced path ignores combat-target facing** — UnitDTO.target_x is populated (render_dto.py:164-175) and the legacy helper facing_from_dto uses it. The instanced default drops it, on the stale claim that the DTO has no target. Stationary fighters keep their last move-direction facing, and a kiting skeleton archer faces away from its target.
   - evidence: instanced_unit_renderer.py:~315 (_facing_for_dto docstring); ursina_units_anim.py:130-170; render_dto.py:79
7. [MEDIUM] **HP bar and label clutter; weak selection and threat readability** — Every live unit gets a full-width bar even at full HP (80 bars in a swarm), in raw (0,1,0)/(1,0,0) with a hard flip at 50% and no outline. Every goblin carries a 'Goblin' label at zoom >= 0.8, and labels overlap in dense packs (the Warchief label is unreadable). Selection is only a cyan text bracket. There is no rim or outline to separate green goblins from green grass.
   - evidence: instanced_unit_renderer.py:~455-475 (pack_hp_bar), instanced_hp_bar_shader.py frag; instanced_unit_labels.py:292-310; docs/screenshots/wk137_initial_wave/pack_engage_20260611_004423_362.png
8. [MEDIUM] **Sprite pixel integrity and scale inconsistency** — Wolf and spider are 32px sources upscaled 1.5x by nearest, which gives uneven 1px/2px pixels. 16 of 34 bandit attack frames, 6 of 28 warrior attack frames and all wolf attack frames touch the canvas edge, so weapon swings are clipped (and clipped again after the flip). Guards use 0.5x0.7 (pixels 1.4x taller than wide). Peasants use Y_MUL 0.55 (pixels about 0.55x). Pixel density differs between unit kinds. The projectile arrow quad is 0.075 world units (about 4 sprite px) and is not rotated to its direction of travel. It is blitted off-centre into a 48px cell.
   - evidence: assets/sprites/enemies/wolf/*, spider/* (32x32); pixel_scale.py:scale_surface_nearest; instanced_unit_renderer.py:112-113,119; visual_specs.py:_PEASANT_SY; vfx.py:1000-1013; unit_atlas.py:_pack_frame

**Recommendations:**
1. **Unify foot anchor and add soft contact shading** [impact=high effort=S owner=09]
   - what: Add a per-kind FOOT_ROW_FRAC (31/48 for Tiny RPG heroes, enemies and guards; 1.0 for Legacy Vania workers). Set wy = terrain + h*(0.5 - (1 - foot_frac)) so feet sit on the ground anchor. Shift HP bar and label offsets by the same amount. Optionally test a tiny, low-alpha (<=0.25) soft contact shadow behind an env flag, since the owner rejected the dark ellipses.
   - why: Units stand on the terrain and look grounded. It aligns visual feet with the physical anchor, which should reduce the 'stands on the roof' read from the WK150 audit.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/visual_specs.py, game/graphics/ursina_pick.py, game/graphics/ursina_unit_sync.py
   - risk: Render-only, no digest exposure. Needs the pick radius and label offsets rechecked, and Jaimie's live capture (Ursina captures are deferred). Perf neutral.
2. **Death, hurt flash and 3D hit particles** [impact=high effort=L owner=09]
   - what: (a) Renderer-side last-seen ghosts: when an enemy, guard or peasant id disappears from a VISIBLE tile with hp<=0 or a kill event, spawn a render-only instance playing 'dead' once (~0.8s) at the last pos and facing, using the existing clips. (b) Use the spare texel2.y/z/w as a flags/tint channel: white flash for 0.1s when the hurt one-shot starts, and a hero heal glow. (c) Add a pooled instanced particle quad fed from VFXSystem particles (hit, kill, heal) in Ursina. Dead heroes need a 'dead' clip (reuse hurt's last frame plus a fade) or a grave marker. Optionally add a snapshot death-event tuple (additive).
   - why: Kills, hits and deaths become readable and dramatic, which is the central payoff of the Majesty-style watch-from-above fantasy.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/instanced_unit_shader.py, game/graphics/vfx.py, game/sim/render_dto.py, game/sim/snapshot.py
   - risk: Snapshot additions must stay render-only and must not alter sim lists. The 300-tick digest scenario has no enemies, so it stays inert. Perf: ghosts add at most a few instances, particles stay pooled and bounded. Hits at 80 swarm FAST need a particle cap and a soak check against the FPS guardrails.
3. **Face direction for all unit kinds** [impact=high effort=S owner=09]
   - what: Call _facing_for_dto for peasants, guards and the tax collector, and flip the UV. For all kinds prefer dto.target_x when |dx|>0.01 (as the legacy facing_from_dto does) before falling back to movement delta. Mirror it in the legacy path.
   - why: Guards swing toward enemies and workers stop moonwalking. It is the cheapest visible polish.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/ursina_units_anim.py, game/graphics/ursina_unit_sync.py
   - risk: Render-only. The flip uses a negative UV width, so labels and HP bars are unaffected.
4. **Distance-driven walk cycle** [impact=high effort=M owner=09]
   - what: Keep a per-unit walk phase in the renderer. On each frame advance phase += |blended pos delta| / STRIDE_WORLD, and pick the walk frame from phase. Drop to idle when the displacement is under the threshold. The same value serves 2x speed and pause for free. STRIDE_WORLD is about 0.5-0.7 unit for a 0.4-unit body. Optionally add a small bob for walkers.
   - why: Removes foot-sliding at normal and FAST speed and makes units start and stop cleanly instead of skating.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/ursina_units_anim.py
   - risk: Render-only. It uses _interp_pos_by_id, which already holds prev/curr, so there is no per-unit allocation. The anim clock under DETERMINISTIC_SIM must derive from the tick, not from perf_counter.
5. **Impact-aligned attack playback** [impact=medium effort=M owner=09]
   - what: Per attack clip, set frame_time = min(cooldown*0.45, ~0.45s)/nframes so the whole swing fits. Or split merged strips into variants (Knight 7/10/11) and pick variant = trigger_seq % n. Give hurt a short lockout and no restart while a hurt or attack clip is mid-play. Optionally derive a 'windup' trigger from the cooldown so the strike frame lands on the damage tick. Hold the attack pose on ATTACKING and FIGHTING instead of idle.
   - why: Fights read as swings and hits, not twitching idle poses and half-played slashes.
   - files: game/graphics/hero_sprites.py, game/graphics/enemy_sprites.py, game/graphics/worker_sprites.py, game/graphics/ursina_units_anim.py, game/graphics/instanced_unit_renderer.py
   - risk: Frame-time constants live in the Sprite Libraries, which are render-side. A windup trigger would need a sim-side event (Agent 05) and must be gated inert, so keep it renderer-only for now. No digest exposure.
6. **Readability pass: bars, labels, selection, rim** [impact=medium effort=M owner=09]
   - what: Show enemy, peasant and guard HP bars only when hp<max or recently hit (hero bars always). Give bars a 1px dark border, a smooth green-yellow-red ramp, and a fatter shape for bosses. Label only elites, bosses, heroes and the selected or hovered unit. Add shader-side selection and threat feedback in texel2: a pulsing outline for the selected hero, and a faint red rim for enemies (4 neighbour alpha taps).
   - why: Cuts swarm clutter, makes the selected hero obvious from far away, and separates monsters from the terrain.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/instanced_hp_bar_shader.py, game/graphics/instanced_unit_shader.py, game/graphics/instanced_unit_labels.py
   - risk: Fewer bar instances is a perf win. Outline taps add fragment cost on small quads and need a FAST x zoomed-out x 80 swarm check against the rule-11 guardrails. The selected id has to be passed into update(). Render-only.
7. **Re-export and normalize sprite art** [impact=medium effort=L owner=12]
   - what: Re-export wolf and spider from the vendor strips at native pixel density in 48px cells (no 1.5x). Export attack actions on a larger canvas, or union-crop and scale down with headroom, so swings are not cut at the edge. Re-export peasants and tax collector at hero pixel density with uniform scale, and drop the guard 1.4x and peasant 0.55x non-uniform scales. Add a peasant idle animation (it is 1 frame) and builder hurt/dead. Reseat feet at a common row for a single FOOT_ROW_FRAC.
   - why: Crisp, consistent pixels. No clipped weapon swings, no stretched guards and no squashed peasants.
   - files: tools/tiny_rpg_export_frames.py, tools/legacy_vania_export_worker_frames.py, assets/sprites/enemies/wolf, assets/sprites/enemies/spider, assets/sprites/workers/peasant, assets/sprites/workers/guard
   - risk: Asset-only (agent 12 exporter, agent 15 assets). Atlas capacity is fine (about 1764 slots). Run validate_assets. Pick radii and label offsets need a pass after the scale changes.
8. **Bosses and projectiles: presence** [impact=medium effort=M owner=09]
   - what: Raise the boss scale cap (_ENEMY_SCALE_MAX_MULT 2.0) so the dragon and demon reach about 2.6-3.0x, kept identical in ursina_unit_sync. Give goblin_warchief, bandit_lord, demon_overlord and dragon dedicated or tinted art instead of procedural 48px shapes or a plain goblin alias. Enlarge the arrow quad about 3x, centre it in its cell, and add a left/right flip by travel direction. Add a short projectile trail.
   - why: Bosses and volleys carry the drama of a fight and should not look like slightly larger goblins or invisible ticks.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/ursina_unit_sync.py, game/graphics/enemy_sprites.py, game/graphics/vfx.py, game/graphics/unit_atlas.py
   - risk: Scale changes affect the HP bar, pick and label offsets, which derive from the spec. Render-only, no digest exposure. A larger boss quad slightly raises overdraw.

**Quick wins:**
- Add the facing flip to the peasant, guard and tax-collector loops using the existing _facing_for_dto (~10 lines).
- Make _facing_for_dto prefer dto.target_x for all kinds, since the field is already populated.
- Skip pack_hp_bar for enemy, peasant and guard at hp==max_hp (fewer instances, less clutter).
- Raise _ENEMY_SCALE_MAX_MULT for dragon and demon_overlord, keeping the duplicate constant in ursina_unit_sync.py in sync.
- Experiment: set_depth_write(True) on the outside unit geom. The shader hard-discards a<0.08, so GPU depth would order overlapping sprites. Today they draw in buffer order (heroes, enemies, workers) with depth_write off. It needs a live capture and a swarm perf check.

**Open questions:**
- Is the rogue meant to show Archer bow art (Map_actions.csv rogue->Archer) while fighting as melee, and do ranger and rogue differ only by recolour?
- Why is depth_write False on the outside unit geom (transparent bin 1)? Is there a known artifact if it is enabled with the cutout shader?
- Does the pause state still advance unit anim clocks (perf_counter) so units walk in place?
- Do WK150's 'on the roof' temple clips come from the sprite float (visual feet 0.33 above the ground anchor) rather than footprint penetration? That needs a live capture after the foot-anchor fix.
- Is the 32 -> 48 wolf/spider upscale the cause of visible pixel shimmer? That cannot be verified headless.


## [gfx:vfx]

**Current state:** VFXSystem (game/graphics/vfx.py) is event-bus driven (engine.py:228-230 subscribes "*") and pygame-first. It spawns hit sparks (hero_attack), kill puffs (enemy_killed), a lair_cleared burst, heal motes (hero_heal), debris decals, boss telegraph cones and impacts. All are drawn only by VFXSystem.render(), called from the pygame renderer. Ursina is the default path, and render_coordinator.py:58-81 skips the pygame world there. The only VFX that reaches Ursina is ProjectileVFX: engine.build_snapshot (engine.py:989-999) hands over projectiles and nothing else. They are packed as 0.075-scale billboards into the instanced unit buffer (instanced_unit_renderer.py:885-896), in 3 kinds (arrow, magic, heal). Other 3D tells: unit one-shot clips (hurt has a red overlay, attack, dead), HP bars, a rock-pile rubble prop (ursina_misc_props_sync.py:277), bounty flag entities, and audio. No floating numbers, level-up, loot or smoke VFX exist in any renderer.

**Strengths (do not break):**
- Projectile pipeline is solid: arrow, magic and heal kinds ride the instanced unit buffer with prebuilt cached atlas frames (vfx.py:996-1059). They are deterministic, presentation-only, and already cheap.
- The event bus already carries rich presentation hooks (damage, amount, x/y, ranged from/to, boss telegraph/resolve with shape, range and angle), so new VFX need no new sim plumbing.
- The one-shot hurt/attack/dead sprite clips and anim_trigger_seq on DTOs give a clean, deterministic, renderer-owned trigger source for flashes.
- The boss telegraph/impact geometry math (cone points, shape resolution) and tests (test_wk143_dragon_visuals.py) exist and can be reused as shapes in 3D.
- VFX update and render are exception-guarded and gated by an enabled flag, so a presentation failure cannot affect the sim.

**Issues:**
1. [HIGH] **Most VFX never reach the 3D renderer** — Hit sparks, kill puffs, lair-cleared burst, heal motes, debris decals and boss telegraph/impact cones exist only in pygame VFXSystem.render(). Ursina never draws them. The WK143 telegraph/impact PNGs are flat 2D pygame captures, so the dragon fire warning has no 3D visual. vfx.update() still simulates the particles on the CPU for nothing.
   - evidence: game/graphics/vfx.py:343-424,822-834,863-993; engine.py:989-999; engine_facades/render_coordinator.py:58-81; docs/screenshots/wk143_dragon_hunt_showcase/dragon_hunt_showcase_world.png (pygame look); .cursor/plans/hud_ui_performance_issue_resolution.md:49
2. [HIGH] **Enemies vanish instantly on death** — Dead enemies are filtered out of sim.enemies in the same tick, and the instanced renderer skips !is_alive units. The 'dead' clip and the kill puff never display in 3D. With 80 monsters there is no weight to a kill, and the arrow still flies to an empty spot.
   - evidence: game/sim_engine.py:1327; instanced_unit_renderer.py:776; entities/enemy.py:285-290; enemy_sprites.py:386-403
3. [HIGH] **No hit-confirm flash or damage numbers** — The instanced fragment shader only samples the texture (no tint or flash channel), and texel2.yzw is packed as zeros. The only damage tell is a 0.24s 'hurt' sprite frame (red overlay alpha 70) plus a shrinking HP bar. No floating damage or heal numbers exist anywhere. hero_attack events carry damage and hero_heal carries amount, but nothing consumes them visually.
   - evidence: instanced_unit_shader.py:66-77; instanced_unit_renderer.py:666-669; enemy_sprites.py:381-390; combat.py:193-199; cleric_heal.py:89-98
4. [MEDIUM] **Projectiles are tiny, unrotated, and out of sync with damage** — Billboards are 0.075 world units (about 15% of a unit sprite). Arrows are never rotated or flipped toward the target, so left-flying arrows point right. Flight time is a fixed 0.25-0.45s regardless of distance. Damage is applied instantly at fire time, so the target can die before the arrow lands, and there is no impact effect on arrival. The wizard orb is a pinhead at gameplay zoom.
   - evidence: ursina_misc_props_sync.py:51; instanced_unit_renderer.py:885-896; vfx.py:449-450,885-930; docs/screenshots/wk124_wizard_cast/wizard_cast_20260603_065344_449_centercrop.png
5. [MEDIUM] **Level-up, gold, loot and bounty have no world-space tell** — hero_level_up is consumed only by the HUD pin alerts and has no x/y. Gold from kills shows only as the pooled '$N' label ticking up. A claimed bounty flag is destroyed instantly with no sparkle or coin burst. Item drops (WK131) and the quest/chain milestones have no world glint. The economy loop that drives the game is silent visually, except through audio.
   - evidence: ui/pin_alert_watcher.py:36-38; entities/hero.py:585-593; ursina_misc_props_sync.py:269-274; systems/economy.py:92-98; audio/contract.py:34
6. [MEDIUM] **Building damage and destruction are nearly invisible** — A damaged building shows only a small HP bar. There is no hit shake, smoke, fire or low-HP state. building_destroyed spawns a pygame-only debris decal, while 3D shows 3 static rocks popping in with no collapse puff. A castle or guardhouse under siege reads the same as an idle one.
   - evidence: ursina_building_ui.py:164-183; ursina_misc_props_sync.py:277-340; vfx.py:336-341,493-517; entities/buildings/base.py:168-171
7. [MEDIUM] **Enemy melee hits on heroes, guards and buildings emit no event** — Only ranged enemy attacks produce a ranged_projectile event. do_attack applies melee damage with no event, and the one-shot 'attack' clip is the only tell. In a swarm there is no readable who-is-hurting-whom feedback, and the player cannot see a hero being focus-fired.
   - evidence: entities/enemy.py:580-640; entities/hero.py:535-549; entities/guard.py:79-90
8. [LOW] **Hit particles use a position-only seed** — The pygame spark/kill/heal spawns seed their RNG from int(x)<<16 ^ int(y). The same tile gives the same pattern every time, and all particles are 2px squares with gravity but no fade or size curve. The legacy design cannot be ported to 3D as-is.
   - evidence: vfx.py:343-424,878-882

**Recommendations:**
1. **Instanced GPU particle renderer for 3D (foundation)** [impact=high effort=M owner=09]
   - what: Add game/graphics/instanced_vfx_renderer.py, modeled on InstancedUnitRenderer: one quad GeomNode and one buffer texture holding a ring of up to 2048 particles. Per particle: p0.xyz+t0, v.xyz+life, color/size/atlas-uv. The vertex shader computes position, gravity, scale and alpha from (now - t0), and dead particles collapse to zero size. Write only on spawn. Use additive blending, depth-write off, and a fixed bin like the HP bars. Feed it from VFXSystem events via sim_px_to_world_xz.
   - why: Brings hit sparks, kill puffs, heal motes and lair bursts into 3D at one draw call and about 0 CPU per particle per frame.
   - files: game/graphics/instanced_vfx_renderer.py, game/graphics/vfx.py, game/graphics/ursina_renderer.py, game/graphics/ursina_prewarm.py
   - risk: Perf: one extra draw call and under 100KB buffer reload only on spawn frames. Needs a soak at 2x speed, zoomed out, 80 monsters (guardrail 11). Determinism: presentation-only; under DETERMINISTIC_SIM use anim_clock_seconds(frame_tick_id) instead of perf_counter. Digest: no sim touch.
2. **Per-instance hit flash (shader tint channel)** [impact=high effort=S owner=09]
   - what: Use the free instance texel2.y as a flash amount. The renderer detects dto.anim_trigger_seq advancing with trigger 'hurt' (it already tracks last_seq in _unit_anim_state), stores a flash start time, and packs flash=max(0,1-(now-t0)/0.12). In the fragment shader, mix(rgb, white, flash) or add a red rim for heroes. Pack a 2nd value for a 'dying' fade.
   - why: Every hit on any unit gets an unmistakable 120ms pop, so combat reads at zoomed-out swarm scale.
   - files: game/graphics/instanced_unit_shader.py, game/graphics/instanced_unit_renderer.py
   - risk: Perf: one extra vec4 component per instance and one mix in the fragment shader, negligible. Determinism: renderer-only, sim untouched, digest unaffected.
3. **Death poof and short corpse fade in 3D** [impact=high effort=M owner=09]
   - what: Renderer-side ghost list. When a dto's entity_id drops from the snapshot while its last hp was <=0 or an enemy_killed event matches by enemy_id, keep a ghost for 0.45s. Pack a 'dead'-clip frame with flash and shrink/alpha through the extra texel, and fire a kill puff from the particle renderer. Cap ghosts at 24 and skip any not in a VISIBLE fog tile.
   - why: Kills feel weighty instead of enemies blinking out of existence. This is the biggest swarm-fight payoff.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/enemy_sprites.py
   - risk: Perf: ghosts bounded at 24 instances. Determinism: purely presentation, no sim retention change (do NOT delay sim removal). Digest: none.
4. **Floating damage/heal/gold numbers via digit-atlas particles** [impact=high effort=M owner=09]
   - what: Diff dto.hp per entity_id frame to frame in the instanced renderer, with zero sim change, and aggregate per unit over 0.25s. Heal amounts come from the hero_heal event, and gold/xp from enemy_killed. Draw numbers as instanced digit quads from a prebuilt 0-9 atlas in the VFX renderer. Do not use Text entities. Default policy: show heroes' damage taken and dealt, heals, '+$gold' on kills, and bosses. Show swarm-enemy numbers only for hits over a threshold. Cap about 40 live numbers and drop the oldest. Settings toggle.
   - why: The player finally sees what heroes do, which makes indirect control satisfying (Majesty-style readability).
   - files: game/graphics/instanced_vfx_renderer.py, game/graphics/instanced_unit_renderer.py, game/graphics/unit_atlas.py
   - risk: Perf: bounded by the cap, digits are instanced quads, no per-number Entity. Determinism: derives from DTOs and events only. Digest: none.
5. **Projectile polish: scale, orientation, arrival impact, arc** [impact=medium effort=M owner=09]
   - what: Raise the projectile scale to about 0.15-0.2. Pack rotation or a left/right flip, plus a distance-scaled lifetime and a small parabolic y-arc, through texel2.zw and the shader. Spawn the impact burst at projectile expiry (the vfx.update expired branch), not at the fire event: arrow thunk, purple arcane pop, green heal ring. Add a 2-3 particle trail for magic and heal.
   - why: Arrows and spells become legible at gameplay zoom, and impacts land when the visual lands.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/instanced_unit_shader.py, game/graphics/vfx.py, game/graphics/ursina_misc_props_sync.py
   - risk: Perf: same instance buffer, no new draw call. Determinism: presentation-only because ProjectileVFX is already renderer-side. Digest: none.
6. **Economy and progression sparkle set** [impact=medium effort=S owner=09]
   - what: On hero_level_up, spawn a gold column burst and ring over the hero, looked up by hero_id in hero_dtos because the event has no x/y. On bounty_claimed or item drop, spawn a coin-burst and loot glint at the flag or drop position (needs the position from the bounty DTO before the flag is destroyed). Add a short rally sparkle ring when a goto/reward flag is placed or reached. All reuse the particle renderer with preset emitters.
   - why: Rewards the core loop: placing a bounty and seeing the hero cash in. Level-ups become a moment.
   - files: game/graphics/vfx.py, game/graphics/ursina_misc_props_sync.py, game/graphics/instanced_vfx_renderer.py
   - risk: Perf: about 12-20 particles per event, rate-capped. Determinism: presentation-only. Optional: add x/y to hero_level_up (Agent 05/03, event-only, no state change). Verify events are excluded from the WK67 digest before touching.
7. **3D boss telegraph decals and building-damage fx** [impact=high effort=M owner=09]
   - what: Port the boss telegraph/impact shapes (cone, circle) as one ground-projected quad per active boss, with an alpha pulse driven by age/life and a red-to-white impact flash. Add building states: smoke puffs below 50% HP and fire below 25%, driven by building DTO hp ratio or is_under_attack, never is_damaged. Add a collapse dust burst on building_destroyed.
   - why: The dragon fire becomes a fair, visible warning in the real renderer. Sieges look dangerous and defending feels urgent.
   - files: game/graphics/vfx.py, game/graphics/ursina_building_sync.py, game/graphics/ursina_misc_props_sync.py
   - risk: Perf: at most a few quads and emitters, only while a boss or building is in that state (WK143 'no heavy work when idle' rule). AI pitfall: gate on is_under_attack or the hp ratio only. Digest: none.
8. **VFX budget, LOD and QA capture scenarios** [impact=medium effort=M owner=11]
   - what: Define central caps: max spawns per frame, max live particles, coalescing of kills within about 1 tile, and a 0.6x particle count when zoomed out. Skip events whose tile is not VISIBLE. Add a vfx_swarm capture scenario (80 monsters, 2x, zoomed out) plus a kill/level-up/heal showcase, and a perf soak comparing FPS and frame_time with the VFX renderer on vs off.
   - why: Keeps the 44-49 FPS floor while giving juice. Evidence-based sign-off.
   - files: tools/capture_screenshots.py, tools/run_ursina_capture_once.py, tools/qa_smoke.py
   - risk: Perf is the whole point. Gate on KINGDOM_FPS_SLOWLOG and soak tools; no sim impact.

**Quick wins:**
- Short-circuit VFXSystem particle spawn and update when the Ursina renderer is active and no 3D consumer exists. This saves wasted CPU on hit/kill/heal particles that are simulated but never drawn (vfx.py:822-834), until the GPU renderer lands.
- Bump PROJECTILE_BILLBOARD_SCALE from 0.075 to about 0.15 (two constants: ursina_misc_props_sync.py:51 and instanced_unit_renderer.py:119) and flip the arrow UV when to_x < from_x (instanced_unit_renderer.py:889-896).
- Mix a white flash into the instanced fragment shader using texel2.y, driven by the existing 'hurt' trigger_seq change. About 15 lines in the shader and the pack function.
- Add 'x' and 'y' to hero_level_up, or look the hero up by hero_id in hero_dtos, so a level-up burst can be placed. Event-only, no sim state change.
- Replace the position-only RNG seed in the spawn helpers with a counter or event-field seed so repeated hits at one tile are not identical (vfx.py:344,363,383,406).



# ============ TRACK: SMOOTHNESS ============


## [smooth:camera]

**Current state:** 3D camera = Ursina EditorCamera rig (ursina_app_camera.py:162-202) with zoom_speed=0. Wheel/+/-/Q/E change engine.zoom in 2D-pygame space (camera_display.py:112-137); ursina_app_camera.py:291-299 maps zoom to camera.fov = ref/z clamped 8..95 (zoom is FOV, not dolly). WASD pans the EditorCamera pivot at fixed 55 u/s with raw held-key steps, no easing (ursina_app_frame.py:75,288-296). RMB orbit and MMB pan are EditorCamera defaults (rotation_speed 200). Home resets, L locks orbit, U toggles underground (ursina_app_input.py:244-254). Input is event-driven via __main__.input; pointer motion + floor raycast run every frame with a stationary-pointer cache (ursina_app_input.py:84-165); LMB is deferred one frame so placement preview is current. Selection = nearest-center screen-space pick (ursina_pick.py:151, fixed 42px) then legacy floor-ray radius fallbacks (selection.py:23-49,212-249). No drag-select, double-click, hover highlight, or follow-cam. Camera tuning constants (CAMERA_SPEED_PX_PER_SEC, CAMERA_EDGE_MARGIN_PX, ZOOM_*) in config.py:196-200 are 2D-era.

**Issues:**
1. [HIGH] **Edge-scroll is dead in the 3D build** — update_camera (edge scroll + WASD) only mutates engine.camera_x/y; the EditorCamera pivot is moved solely by the hk[] WASD block. Nothing in game/graphics reads camera_x to move the rig, so edge scroll (advertised in pause Controls) does nothing visible. Core RTS/Majesty-style feel feature missing.
   - evidence: camera_display.py:139-195; ursina_app_frame.py:288-306; grep camera_x in game/graphics/ursina*.py only hits ursina_app_input.py:108-157; pause_menu.py:153
2. [HIGH] **Space 'Center on Castle' does not move the 3D camera** — Space calls engine.center_on_castle which sets camera_x/y and zoom only; it never invokes _ursina_recenter_fn (only center_camera_on_world_pos does). In 3D it likely just resets FOV. Home does the real reset but is not documented in F3 help or pause Controls.
   - evidence: keyboard.py:211-213; camera_display.py:72-93; engine.py:898-911; ursina_app_input.py:246-248; hud.py:706; pause_menu.py:152-155
3. [HIGH] **Zoom is FOV-driven, instant, screen-center anchored, with dead notches** — Each wheel notch jumps engine.zoom by 1.15 with no smoothing and changes FOV (flattened telephoto at 8 deg, edge-stretched wide-angle at 95 deg) instead of dollying. zoom_by's cursor anchoring only edits 2D camera_x/y, so 3D zooms about screen center despite comment claiming cursor-anchored. ZOOM_MIN=0.3 but FOV clamps at 95 => zoom below ~0.44 is invisible: ~3 dead scroll notches out, then 3 dead notches back in.
   - evidence: camera_display.py:117-137; ursina_app_camera.py:291-299 (42/0.3=140>95); ursina_app_frame.py:212-233; config.py:198-200
4. [HIGH] **Screen-space unit pick likely compared in the wrong coordinate space** — MOUSEDOWN event.pos for world hits is pseudo-pixels (wx_sim-camera_x)*zoom, but pick_unit_at_screen compares it to true projected virtual-screen pixels from sim_xy_to_virtual_screen. camera_x never tracks the 3D rig, so the WK61 pick probably misses and selection falls back to floor-ray radius (1.5*size), where clicking an upright billboard's upper body lands on terrain behind the foot. Moving heroes feel hard to grab. Needs live confirmation.
   - evidence: ursina_app_input.py:156-159,178-183; mouse.py:86-89,326; ursina_pick.py:181-195; selection.py:154-172,37-40
5. [MEDIUM] **Pan speed ignores zoom and camera yaw; no map-bounds clamp** — Fixed 55 u/s regardless of FOV: crawling when zoomed out, twitchy when zoomed in. Pan writes world-axis x/z on the pivot, so after RMB orbit W is not screen-up. The 2D clamp_camera never applies to ecam, so the camera can pan off the map into void. Raw held-key steps, no accel/decel.
   - evidence: ursina_app_frame.py:75,288-296; camera_display.py:48-61 (2D only)
6. [MEDIUM] **Pick radius is fixed 42px with nearest-center only, no kind priority** — At max zoom-out, sprites are tiny and 42px spans several units; a peasant or monster nearer the click center beats the hero. At close zoom it is fine. No scaling with projected sprite size, no hero-first tiebreak, so selecting a hero inside a swarm is unreliable.
   - evidence: ursina_pick.py:161,175-196
7. [MEDIUM] **Camera moves are hard snaps and hotkeys are undiscoverable** — Recall/pin recenter sets ec.position instantly (jarring teleport during dramatic moments). Terrain clamp teleports camera.world_position each frame (can pop on hills). F3 help and pause Controls omit Home, L, U, Q/E, RMB-orbit, MMB-pan, and F3 help also omits N flag, so the orbit camera is effectively hidden. No hero follow-cam or double-click-to-focus.
   - evidence: ursina_app_camera.py:213-218; ursina_app_frame.py:325-336; hud.py:694-708; pause_menu.py:139-159
8. [LOW] **Orbit pitch/zoom interplay unbounded as far as read** — EditorCamera is created with defaults for pitch; the only vertical safeguard is the terrain min-height clamp. Wide pitch plus FOV zoom may allow sky/horizon views and billboard-edge-on angles that break the Majesty read. Cannot verify (ursina not importable here).
   - evidence: ursina_app_camera.py:162-167; ursina_app_frame.py:325-336

**Recommendations:**
1. **Wire edge-scroll and WASD to one rig-space pan with smoothing** [impact=high effort=M owner=09]
   - what: Add one camera_pan(dx,dz) in ursina_app_camera that applies WASD plus edge-scroll (reuse CAMERA_EDGE_MARGIN_PX against window size, skip when over UI or mouse unfocused) yaw-relative to camera forward, speed scaled by current FOV/zoom, with velocity damping (~0.12s). Clamp pivot to map bounds minus margin. Remove engine.camera_x WASD duplication.
   - why: Fixes dead edge scroll, pan-while-rotated confusion, off-map drift; pan stops feeling raw.
   - files: game/graphics/ursina_app_frame.py, game/graphics/ursina_app_camera.py, game/engine_facades/camera_display.py
   - risk: Render/presentation only; no sim, digest untouched. Perf: negligible per-frame math. Needs live GPU check of feel.
2. **Fix Space to recenter the 3D rig (and glide)** [impact=high effort=S owner=09]
   - what: In engine.center_on_castle, call _ursina_recenter_fn with the castle center when present; make the recenter a ~0.25s eased glide in ursina_app_camera (target pos lerp) used by Space, hero recall, and pin focus.
   - why: The advertised hotkey actually works and recalls feel cinematic instead of teleporting.
   - files: game/engine.py, game/engine_facades/camera_display.py, game/graphics/ursina_app_camera.py
   - risk: Engine facade touch is cross-domain (03 review); no sim state. Glide is presentation-only.
3. **Replace pseudo-pixel pick input with true virtual mouse pos; add hero priority and size-scaled radius** [impact=high effort=S owner=08]
   - what: In mouse.py:326 pass owner.input_manager.get_mouse_pos() (true virtual px) to try_ursina_select_unit_at_screen. In pick_unit_at_screen scale radius by projected sprite height, and weight heroes/guards ahead of peasants/enemies when within radius (e.g. effective d2 *= 0.6 for heroes). Keep floor-ray fallbacks.
   - why: Heroes and monsters become reliably clickable while moving; fixes wrong-space comparison.
   - files: game/input/mouse.py, game/graphics/ursina_pick.py, game/engine_facades/selection.py, game/graphics/ursina_app_input.py
   - risk: Input/UI path only, no sim. Needs Jaimie live test, including 2x speed swarm at max zoom-out.
4. **Smooth zoom with cursor anchoring in 3D and a real dolly+FOV blend** [impact=high effort=M owner=09]
   - what: Keep engine.zoom as target; render with exponential smoothing (~0.1s) of an applied zoom each frame. Make ZOOM_MIN/MAX match the usable FOV range (clamp min to ~0.45 or raise the 95 clamp via dolly). Zoom-toward-cursor: after FOV change, shift pivot so the floor point under cursor (pick_world_xz_on_floor_y0) stays under cursor. Consider dolly-in for first 60% of range to limit perspective distortion.
   - why: Removes dead notches and the jumpy wheel; zoom aims where the player points like Majesty/RTS.
   - files: game/graphics/ursina_app_camera.py, game/graphics/ursina_app_frame.py, game/engine_facades/camera_display.py, config.py
   - risk: Presentation only. Pointer cache key already includes cam pose. Perf: one extra raycast per zoom frame. Live GPU test mandatory (FOV/dolly look).
5. **Document the camera in F3 help and pause Controls** [impact=medium effort=S owner=08]
   - what: Add Home reset, L orbit lock, U underground, Q/E zoom, RMB-drag orbit, MMB-drag pan, N go-to flag, edge scroll to hud._render_help and PauseMenu._build_keybinds_list. Add one-time first-run toast 'RMB drag to orbit, Home to reset'.
   - why: Players discover the orbit camera and recovery key instead of getting lost.
   - files: game/ui/hud.py, game/ui/pause_menu.py
   - risk: low (UI text; help panel cached, invalidate cache)
6. **Add hover highlight on pickable units** [impact=medium effort=M owner=09]
   - what: Reuse the pick function each frame (only when pointer changes; cache already exists) to find the hover candidate and draw an outline/ring or tint on the billboard; cursor changes over selectable units.
   - why: Immediate feedback shows what a click will grab, making moving-target selection trustworthy.
   - files: game/graphics/ursina_pick.py, game/graphics/ursina_unit_sync.py, game/graphics/ursina_app_input.py
   - risk: Per-frame pick cost over ~80 monsters + heroes must be time-sliced/limited to heroes + nearest enemies; measure in swarm stress per rule 11.
7. **Double-click hero to focus-follow; double-click building to open** [impact=medium effort=M owner=08]
   - what: Detect double-click (<350ms wall-clock in input layer only, not sim) on a unit to enter a soft follow-cam (pivot lerps to hero, any pan input cancels). Reuse pinned-hero path.
   - why: Lets the player watch dramatic hero fights and revenge/rescue moments without constant panning.
   - files: game/input/mouse.py, game/graphics/ursina_app_frame.py, game/graphics/ursina_app_camera.py
   - risk: Wall-clock allowed only in input/presentation; must not enter sim. No digest impact. Live testing for follow smoothness.
8. **Add camera feel QA: pick-hit-rate and pan/zoom invariants** [impact=medium effort=M owner=11]
   - what: Headless test: project N moving entities with a stubbed lens, assert pick_unit_at_screen at true projected positions hits the right kind at several zoom levels; assert zoom clamp range matches FOV clamp; assert ecam bounds clamp. Add to qa_smoke quick if cheap.
   - why: Prevents regressions of the coordinate-space bug class.
   - files: tools/qa_smoke.py, tests/
   - risk: Test-only; none.

**Quick wins:**
- Pass input_manager.get_mouse_pos() (not event.pos) into try_ursina_select_unit_at_screen at mouse.py:326 (needs live click test).
- Raise ZOOM_MIN to ~0.45 in config.py or lift camera.fov clamp from 95, eliminating 3 dead wheel notches.
- Add Home / L / U / Q-E / RMB-orbit / MMB-pan lines to hud._render_help (hud.py:694-708) and invalidate _help_panel_cache.
- Make Space call _ursina_recenter_fn with castle center in center_on_castle (engine.py:898).
- Scale pan_speed in ursina_app_frame.py:75 by camera.fov/ref_fov (e.g. 55 * (fov/42)^0.7) for zoom-aware pan.


## [smooth:framepacing]

**Current state:** Fixed-step sim: GameEngine._FIXED_SIM_DT=1/20 (engine.py:1053), accumulator += dt*speed multiplier (NORMAL 0.5 gives 10 ticks/s wall, FAST 1.0 gives 20 ticks/s), max 4 ticks/frame, backlog clamped to 200ms (lifecycle.py). Render decoupled: ursina_app_frame.run_frame runs every frame (time.dt, unclamped): tick_simulation, build_snapshot, build_presentation_frame (blend = acc/dt), renderer.update, render_pygame HUD, HUD upload, camera pan. InstancedUnitRenderer._interp_visual_position lerps prev->curr tick pos by sim_blend_fraction for heroes/enemies/peasants/guards/tax collector (renders ~1 tick behind). vsync off, Panda clock-mode limited at 60 (ursina_app.py:75-85). LLM runs on a daemon worker thread. Measured stages at gate: igloop ~10ms, rend ~6, hudR ~3, tick ~2 (mythos plan).

**Strengths (do not break):**
- Unit position interpolation already exists and is correct (prev/curr window advances on tick id, snaps on teleport and inside-building transitions): instanced_unit_renderer.py:560-600. Do not replace it.
- dt-clamp / 4-tick cap prevents spiral of death (lifecycle.py); hitch frames blend gracefully because the interp window only advances once per frame.
- Frozen DTO snapshot boundary + PresentationFrameState keeps all render smoothing sim-safe by construction.
- LLM is off-thread (llm_brain.py:146); HUD zero-copy upload, gc.freeze, prewarm, spawn stagger all shipped; time-flat 44-49 FPS.
- sim_blend/anim clock already deterministic-switchable (anim_clock_seconds), so render-only changes stay capture-reproducible.

**Issues:**
1. [HIGH] **Projectiles step at sim-tick cadence (not interpolated)** — ProjectileVFX.progress only changes in vfx.update(dt), called from _finalize_update once per tick. Arrows live 250-450ms (5-9 positions at 20Hz, 100ms jumps at NORMAL 10Hz) while units glide smoothly. Instanced path packs proj.x/y raw. Ranged combat looks like teleporting dots.
   - evidence: game/graphics/vfx.py:464-477,836-845; game/engine.py:861; game/graphics/instanced_unit_renderer.py:885-899
2. [HIGH] **Hit/kill particles, boss telegraphs/impacts, debris are not drawn in the Ursina 3D view** — VFXSystem.render is only called from pygame _draw_world_layers when skip_pygame_world is False; Ursina sets it True. RenderSnapshot carries only vfx_projectiles; no ursina file references particles/telegraph. Combat has no impact feedback and boss attacks lack on-screen telegraphs. Cross-lane (09 graphics, 03 snapshot field).
   - evidence: game/graphics/pygame_renderer.py:244-270,301; game/graphics/vfx.py:171,822-834; grep telegraph game/graphics/ursina*.py = 0 hits
3. [MEDIUM] **Snapshot/DTO pass built twice per frame (Mythos candidate #11 never shipped)** — run_frame builds build_snapshot() for renderer.update, then render_pygame -> FrameContext.build rebuilds the full snapshot plus get_game_state() with no tick between; bounty update_ui_metrics (H x E x B) also runs in each. ~1.5-2.5ms of a ~22ms frame plus ~600 allocs/frame feeding GC.
   - evidence: game/graphics/ursina_app_frame.py:239; game/presentation/frame_context.py:45-49; game/engine_facades/render_coordinator.py:69; game/sim_engine.py:1015-1023; .cursor/plans/mythos_lag_fix_candidates.json:244
4. [MEDIUM] **Animation clock ignores game speed and pause** — anim_clock_seconds returns wall perf_counter. Paused sim keeps hero state MOVING so sprites walk in place while frozen; FAST moves units 2x with the same leg cycle (foot slide); Slow/SuperSlow glide with a fast cycle.
   - evidence: game/graphics/ursina_units_anim.py:20-36,131-139; game/graphics/instanced_unit_renderer.py:504-509
5. [MEDIUM] **Pygame HUD fully recomposed every render frame** — render() fills the screen and redraws HUD/panels each frame (hudR ~2.8-3.2ms, ~13% of a 22ms frame) although state changes mostly at tick cadence or on input; only the GPU upload is dirty-gated.
   - evidence: game/engine_facades/render_coordinator.py:52-150; game/graphics/ursina_app_frame.py:246-252; mythos plan results rows (hudR 2.8)
6. [MEDIUM] **Camera feel: unclamped dt, zoom-blind pan speed, instant zoom, post-render pan** — run_frame uses raw time.dt for pan (a 300ms hitch jumps ~16 units). pan_speed is a constant 55 u/s while FOV zoom varies 8-95 deg: about 5 screens/s zoomed in, 0.3 zoomed out. engine.zoom steps by 1.15x with no easing. Pan runs after renderer.update, so culling/label LOD use the previous frame's camera. No edge scroll in 3D.
   - evidence: game/graphics/ursina_app_frame.py:75,282-306; ursina_app_camera.py:291-299; engine_facades/camera_display.py:112-137
7. [LOW] **Position lags one tick but state/anim/HP do not** — Sprite pos = prev + (curr-prev)*blend (display ~1 tick old: 100ms NORMAL, 500ms SUPER_SLOW) while clip choice, one-shot triggers, HP bars and facing come from the newest DTO. Units can flip to idle/attack while still gliding, and hits look early.
   - evidence: game/graphics/instanced_unit_renderer.py:583-598,628-640; ursina_units_anim.py:131-139
8. [LOW] **vsync off gives tearing on pans and the cap is idle in play** — sync-video false + clock-mode limited 60. At 44-49 FPS the limiter never engages, so frames present unpaced (tearing on horizontal pans, uneven cadence on a 60Hz panel). No user-facing toggle; env KINGDOM_VSYNC only.
   - evidence: game/graphics/ursina_app.py:64-127; .cursor/rules/11-fps-performance-guardrails.mdc (Mythos addendum)

**Recommendations:**
1. **Render-side projectile interpolation + arrow arc** [impact=high effort=S owner=09]
   - what: In instanced packing, display progress = clamp((proj.age - (1-blend)*FIXED_SIM_DT)/proj.lifetime, 0, 1) (matches the 1-tick-delayed unit display); recompute x/y from from/to; add sin(pi*p)*arc height to Y for arrows, lower for magic/heal. Read-only on the VFX object. Mirror in legacy ursina_unit_sync.
   - why: Arrows and spells fly smoothly and read as ballistic shots instead of 10Hz teleporting dots.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/ursina_unit_sync.py, game/engine.py
   - risk: low: render-only, vfx object not mutated; no digest or perf exposure (O(projectiles))
2. **Single FrameContext per frame; ui_metrics once per tick** [impact=medium effort=S owner=03]
   - what: Build snapshot/FrameContext once in run_frame after tick, stash on engine keyed by frame serial; render_coordinator consumes it. Run bounty update_ui_metrics only when sim tick id changed. Keep pygame path building its own.
   - why: Frees 1.5-2.5ms/frame (about +2-4 FPS headroom at the swarm) and cuts GC allocs, which smooths frame times.
   - files: game/graphics/ursina_app_frame.py, game/presentation/frame_context.py, game/engine_facades/render_coordinator.py, game/sim_engine.py
   - risk: low: headless digest never builds snapshots (sim_engine.py:1008-1014 comment); verify qa_smoke + WK67 digest; perf win must be measured with mythos_fps_soak at FAST + 80 swarm
3. **Feed VFX particles/telegraphs/impacts into the 3D view** [impact=high effort=L owner=09]
   - what: Add frozen vfx_particles/boss_telegraph/impact tuples to the snapshot (copies of x,y,life ratio,color); render in Ursina via one pooled instanced quad batch (reuse instanced unit buffer pattern), capped count, terrain-Y placed, with ring decals for boss telegraphs. Interpolate by sim_blend.
   - why: Hits, kills and boss wind-ups become visible; combat and boss fights become readable and dramatic.
   - files: game/graphics/vfx.py, game/sim/snapshot.py, game/graphics/ursina_renderer.py, game/graphics/instanced_unit_renderer.py
   - risk: perf: must stay one draw call with a hard cap and be measured at FAST + 80 swarm per rule 11; sim untouched, digest-safe
4. **Speed-aware, pause-aware animation clock** [impact=medium effort=S owner=09]
   - what: Replace perf_counter in anim_clock_seconds with a presentation clock advanced once per frame by real_dt * clamp(get_time_multiplier()/SPEED_NORMAL, 0, 2). Pause freezes, FAST runs cycles 2x, Slow 0.5x. Keep DETERMINISTIC_SIM branch unchanged. Optionally force idle clip while paused.
   - why: No walking-in-place when paused, no foot sliding at Fast, cleaner Slow-mo feel.
   - files: game/graphics/ursina_units_anim.py, game/graphics/ursina_app_frame.py
   - risk: low: render-only; DETERMINISTIC_SIM path untouched so captures stay reproducible; test_wk128 parity must stay green
5. **Dirty-gate the pygame HUD recompose** [impact=medium effort=M owner=08]
   - what: Skip screen.fill + hud/panels render when (sim tick id, input-event counter, hover pos, message/toast timers, resize, modal state) are unchanged; reuse the previous surface (upload already dirty-banded). Keep animated widgets on a per-widget redraw timer.
   - why: About 2-3ms/frame reclaimed, steadier frame times during idle watching, which is most of the play time.
   - files: game/engine_facades/render_coordinator.py, game/ui/hud.py, game/graphics/ursina_app_ui_overlay.py
   - risk: render-only; risk of stale visuals if a widget animates without bumping the dirty key; verify via screenshot captures (wk142/143 UI scenarios)
6. **Camera smoothing pass (presentation only)** [impact=medium effort=M owner=09]
   - what: Clamp camera dt to <=50ms; scale pan speed by tan(fov/2)/tan(ref/2); add a display_zoom that eases toward engine.zoom (about 120ms) for FOV only and ensure picking uses the displayed zoom; add velocity easing on WASD; move pan block before renderer.update; optional edge-scroll gated to focused window.
   - why: Pan/zoom feel responsive at every zoom level and never lurches after a hitch.
   - files: game/graphics/ursina_app_frame.py, game/graphics/ursina_app_camera.py, game/graphics/ursina_app_input.py
   - risk: low for sim; picking/zoom coupling (ursina_app_input.py:108-156) must use the same eased zoom; no perf cost
7. **Env-gated Panda threading-model Cull/Draw A/B** [impact=high effort=M owner=10]
   - what: Add KINGDOM_PANDA_THREADING=1 -> loadPrcFileData threading-model Cull/Draw before Ursina(); soak with mythos_fps_soak at FAST + 80 swarm + zoomed out; verify instance buffer modify_ram_image and HUD texture writes stay correct. Ship default-off unless it wins.
   - why: Overlaps the ~10ms C++ cull/draw (igloop) with next-frame Python: potential 5-8 FPS and smoother cadence.
   - files: game/graphics/ursina_app.py
   - risk: perf/stability: pipelined-texture and Ursina thread-safety unknowns, 1 extra frame latency; opt-in only; no sim or digest exposure
8. **Expose vsync/cap as a player setting + tick-phase notes** [impact=low effort=S owner=08]
   - what: Add display-settings toggle for vsync (and cap 60/120/off) mapped to the existing KINGDOM_VSYNC/KINGDOM_FPS_CAP prc path (requires restart). Default stays vsync off per guardrails.
   - why: Players on high-refresh or high-end GPUs can trade latency for zero tearing.
   - files: game/graphics/ursina_app.py, game/ui/settings_panel.py
   - risk: low: default unchanged; do not alter accepted 44-49 FPS baseline

**Quick wins:**
- Clamp camera dt in run_frame: dt_cam = min(dt, 0.05) for pan/zoom rates (ursina_app_frame.py:75-306).
- Move the WASD pan block above build_snapshot/renderer.update so culling and label LOD see this frame's camera.
- Projectile display progress one-liner using snapshot sim_blend_fraction and proj.age (instanced_unit_renderer.py:885).
- Skip bounty_system.update_ui_metrics unless sim_tick_id changed since last build_snapshot (sim_engine.py:1015).
- Freeze unit anim clock when get_time_multiplier()==0 (pause) so paused sprites stop walking in place.

**Open questions:**
- Does mouse edge-scroll pan the 3D camera at all? update_camera edge logic only mutates 2D engine.camera_x and only runs on frames that drain a sim tick (lifecycle._prepare_sim_and_camera); ursina_app_frame handles WASD only.
- Is the pygame renderer_registry.update_animation per tick for every entity (lifecycle._update_render_animations) still needed in Ursina mode beyond the 10Hz watch-card minimap? Possible dead per-tick work at 80 enemies.
- Does Panda clock-mode limited sleep with sub-ms precision on Windows (timer resolution)? Matters only when frames beat 60 FPS (menus, light scenes).
- WASD pan moves ecam.x/z in scene axes, so after yaw orbit W may not be screen-up; confirm on the live build.
- KINGDOM_FAST_DT_SCALING (halves tick count at FAST) stays off pending a balance soak; with projectile/anim interpolation fixed, is the coarser 100ms step now acceptable?


## [smooth:instancing]

**Current state:** Instanced today: units (heroes, enemies, peasants, guards, tax collector, WK124 arrow/magic/heal projectiles) in 1 outside draw plus 1 inside-building draw; all unit HP bars in 1 draw; trees as 1 draw per model (~13) with a camera-chunk and fog filter; grass, doodads, rocks, paths and water as static flatten_strong batches per 8x8 fog cell. One shared 2048 atlas (FRAME_SIZE 48) with buffer-texture instance data (3 texels per unit). Blob shadows are off. Still per-Entity: every building (prefab root plus about 10.5 child Entities per piece on average, max 54; each piece is its own draw), building HP bars and gold Text, bounty flags (pole, pennant, Text), rubble rocks, quest-giver NPCs, and up to 64 pooled name/gold Text nodes (zoom-LOD gated). Not in the Ursina path at all: VFXSystem hit/boss/impact effects (pygame_renderer and engine only), selection rings, death fades, hit flashes. Master-plan Sprint 2 (UI batching, projectiles, shadows, default-on) is done via Mythos S6. Mythos S7 building batching and S8 SoA/spatial-grid were never executed. Perf: 44-49 fps at the gate; remaining wall is igloop ~10ms, rend ~6ms, hudR ~3ms, tick ~2ms.

**Strengths (do not break):**
- Instanced unit path has legacy parity with only 3 unit-related draws (units, inside heroes, HP bars); this is the main reason for the 15 to 45+ fps jump.
- Spare capacity in the instance layout: texel2.yzw is unused (instanced_unit_renderer.py:668), so flash, fade and tint can be added with no buffer or draw-call change.
- Label pool is bounded, so there is no leak or hitch, and selected-hero labels bypass the zoom LOD.
- Trees and static terrain batches are already solved; the instanced-nature pattern (buffer texture, Omni bounds, set_two_sided) is proven and reusable.
- test_wk128 and test_mythos_instanced_overlays pin UV parity and overlays, which makes atlas and shader changes safe to attempt.
- Render-side interpolation and animation state are keyed on stable entity_id, so render-only additions cannot touch the sim digest.

**Issues:**
1. [HIGH] **Buildings are still ~10 draws each and dominate remaining draw/cull cost** — Each prefab building instantiates a root plus one Entity per piece: 71 prefab JSONs average 10.5 pieces, up to 54 (temple 53, ancient ruins 54, farm 26, inn 25, castle 24). With 24-85 buildings at the gate that is roughly 300-900 separate GeomNode draws, against 3 for all units. Construction-stage swaps rebuild the whole prefab, a measured 11-64ms hitch every few seconds. Mythos candidate rank 21 (building-prefab-template-flatten) was never implemented.
   - evidence: game/graphics/ursina_prefabs.py:236-336 (Entity per piece, json.loads per instantiate); ursina_entity_render_collab.py:113-143; .cursor/plans/mythos_lag_fix_candidates.json rank 21; assets/prefabs/buildings (71 files, avg 10.5 pieces)
2. [HIGH] **Instanced units lost back-to-front sprite sorting** — Legacy per-Entity billboards used M_alpha in the transparent bin, which Panda sorts back-to-front per node. The instanced geom is one node with depth_write False, so overlapping sprites draw in buffer order: heroes, then enemies, then workers, then projectiles. In melee a goblin always draws over a hero, even when it is behind. Swarm overlap looks wrong in exactly the dramatic moments.
   - evidence: instanced_unit_renderer.py:384-388 (depth_write False, transparent bin), pack order :732-897; ursina_entity_render_collab.py:146-154 (legacy settings); no sort anywhere in the pack loop
3. [MEDIUM] **Atlas is minified with FT_nearest and no mipmaps or gutters, so sprites shimmer when zoomed out** — At the gate zoom (0.3) 48px sprites are drawn at roughly 10-15px with nearest minification and no mips, which causes pixel crawl and sparkle on animated walkers. Frames are packed edge to edge with no padding, so mips cannot be enabled today without cross-frame bleed. This is the player's real viewing condition.
   - evidence: instanced_unit_renderer.py:327-328; unit_atlas.py:_pack_frame (no gutter); config.py:177 UNIT_SPRITE_PIXELS=48; docs/screenshots/mythos_soak/out_fast_windowed_d1/shot_m15_30.png (units are specks)
4. [HIGH] **No combat feedback in the 3D path: no hit flash, death fade, or boss telegraph** — VFXSystem (particles, BossTelegraphVFX, BossImpactVFX, DebrisDecal) is consumed only by pygame_renderer and engine. In Ursina, units pop out of existence on death (is_alive filter), take hits silently, and boss telegraphs are invisible. For a swarm game this is the largest readability and drama gap, and instancing has spare per-instance floats for it.
   - evidence: grep VFXSystem: only game/engine.py, game/graphics/pygame_renderer.py, game/graphics/vfx.py; instanced_unit_renderer.py:732-735 and :775-778 (dead units skipped); instanced_unit_shader.py:71-77 (no tint input)
5. [MEDIUM] **HP bars draw for every full-health unit and show through buildings** — Legacy parity means ~130 full green bars at the gate (80 enemies, 24 heroes, workers), which is visual noise that hides which fights matter. The bars use depth_test off and fixed,110, so a unit behind a building or tree shows its bar through the geometry.
   - evidence: instanced_unit_renderer.py:688-712 (comment: legacy shows full-health bars); :412-416 (depth off, fixed 110)
6. [MEDIUM] **Unit shader is flat: no ambient, zone, or distance tint** — The fragment returns the raw texel (no lighting or tint input), while trees use ambient plus lambert and buildings use the scene shader. Sprites look pasted on, are not darkened by zone or atmosphere, and have no ground contact (shadows are off because the old ones were a harsh 0.65 alpha black blob).
   - evidence: instanced_unit_shader.py:66-77; instanced_nature_renderer.py:134-157; shadow_instanced_shader.py:67 (alpha 0.65); instanced_unit_renderer.py:162-171
7. [LOW] **Name labels are 64 Text draws when zoomed in and include ambient noise** — When zoom ratio is >= 0.8, up to 64 Text nodes draw, each its own state change at fixed,110. Workers get labels like 'Peasant' and 'Guard' (ranked last, but they still fill the pool when few combatants are on screen). The stress case (zoomed out) is unaffected; the zoomed-in fight view is where the player looks closely.
   - evidence: instanced_unit_labels.py:88-94, :250-262, :390-398; _labels_visible :137-146
8. [MEDIUM] **Markers (bounty flags, selection, quest '!') are per-Entity or absent; decrees will add more** — A bounty flag is 3 nodes (cube pole, quad pennant, Text) created per bounty. There is no 3D selection ring or class pip; selection is only a cyan name label. wk151 Royal Decrees will add more world markers, and there is no instanced marker pass to reuse.
   - evidence: ursina_misc_props_sync.py:176-267; instanced_unit_labels.py:307 (selection = label color only); .cursor/plans/wk151_royal_decrees_readiness_mvp.plan.md
9. [MEDIUM] **Instancing coverage cannot be measured: no draw-call or node counters, and the stage profile skips the default branch** — The soak CSV records scene_entities but not geoms, draws, or vertices. The KINGDOM_URSINA_STAGE_PROFILE _rec() calls exist only on the legacy path; the instanced branch returns early at line 642 and records nothing for buildings, units, or labels. perf_render_benchmark.py measures only before/after /revealmap, not the swarm, fast speed, or draw counts. So the 'buildings dominate draws' claim is currently inferred, not measured.
   - evidence: ursina_renderer.py:605-642 vs :646-668; tools/mythos_fps_soak.py:61,139,265; tools/perf_render_benchmark.py (module docstring)

**Recommendations:**
1. **Add draw/geom telemetry first and profile the instanced branch** [impact=medium effort=S owner=12]
   - what: Sample Panda SceneGraphAnalyzer (geom nodes, geoms, vertices) at 1Hz into the soak CSV and [frameavg]. Add _rec() stage timers around the instanced branch (buildings, unit pack, labels). Add an out/fast/80-swarm preset to mythos_fps_soak. Report building-vs-unit-vs-tree draws before any batching claim.
   - why: Converts the instancing ranking from inference to evidence, so the next FPS gains are provably aimed.
   - files: tools/mythos_fps_soak.py, tools/perf_render_benchmark.py, game/graphics/ursina_renderer.py, game/graphics/ursina_app_frame.py
   - risk: low: dead-by-default instrumentation, no sim contact; keep sampling at 1Hz so it does not become a hot-path cost
2. **Flatten each building prefab once and copy_to per instance (Mythos S7)** [impact=high effort=M owner=09]
   - what: At startup, build each unique prefab and construction stage once, apply color, tint and texture override BEFORE flatten_strong, then store a template NodePath. Instantiate by copy_to under one Ursina root Entity per building. Keep the root Entity so picking, overlay sync and free paths are unchanged. Cache the parsed JSON.
   - why: Cuts about 10-26 draws per building to 1-3 and removes the 11-64ms construction hitch; the largest remaining draw/cull lever at the swarm, scaling with city size.
   - files: game/graphics/ursina_prefabs.py, game/graphics/ursina_entity_render_collab.py, game/graphics/ursina_prewarm.py
   - risk: perf: GPU/cull win est. 2-4ms/frame at 85 buildings (unmeasured, see telemetry rec); flatten bakes render state so tint/texture ordering bugs can lose per-piece looks; needs live screenshots of every building type and stage (headless cannot verify); no digest exposure
3. **Restore correct unit overlap: depth-write + alpha-cutout (fallback: CPU depth sort)** [impact=high effort=S owner=09]
   - what: Preferred: set depth_write True and drop the transparent bin on the outside unit geom, since the shader already discards alpha < 0.08. Fallback: stable back-to-front sort of the packed outside instances by camera distance (~100-300 items). Keep the inside pass (fixed,100) and HP bars (fixed,110) unchanged.
   - why: Heroes stop being drawn behind goblins they stand in front of; melee reads correctly. Cutout also gives early-z and less blend fill.
   - files: game/graphics/instanced_unit_renderer.py
   - risk: perf: neutral to slightly positive. Visual: z-fight on interpenetrating quads and hard edges (invisible with nearest sampling); verify against terrain slopes and tree occlusion with an instanced-vs-legacy pixel diff; main-session live capture required
4. **Mipmapped atlas with gutters to kill zoom-out shimmer** [impact=medium effort=S owner=09]
   - what: Pad each atlas frame with a 2-4px edge-extruded gutter (keep the lookup_uv region unchanged so legacy and instanced paths stay in sync). Enable a mipmap min-filter with nearest mag, and leave alpha discard in place. Re-pin with test_wk128.
   - why: Animated units stop crawling and sparkling at the gate zoom, where the player spends their time.
   - files: game/graphics/unit_atlas.py, game/graphics/instanced_unit_renderer.py, game/graphics/instanced_unit_shader.py
   - risk: perf: neutral (better texture cache). Visual: mip alpha can fatten or thin silhouettes at the 0.08 discard threshold and dark halos if the gutter is not color-extruded; live capture at zoom 0.3, 0.6 and 1.0 needed; no digest exposure
5. **Use texel2.yzw for hit flash, death fade, and spawn pop (render-side only)** [impact=high effort=M owner=09]
   - what: Per instance, derive 'recently damaged' from the render-owned hp delta keyed on entity_id, and pack flash intensity into texel2.y. When an id disappears from active_ids, keep a short-lived ghost instance (last uv and position) fading over about 0.4s via texel2.z alpha. The shader multiplies tint and alpha. Optionally add a short ring pulse for boss telegraphs using the atlas.
   - why: Every hit and kill finally reads, and swarm fights become dramatic with zero extra draw calls.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/instanced_unit_shader.py, tests/test_mythos_instanced_overlays.py
   - risk: digest: low, because it reads frozen DTOs only and writes only render state, so no sim change. Perf: a few dict ops per unit; bound the ghost list (e.g. 64) to avoid GC churn. Needs a shader and buffer layout change plus parity test update
6. **HP-bar declutter and unit tint input** [impact=medium effort=S owner=08]
   - what: Pack hp bars only when hp < max (or for heroes, selected, and bosses), and fade the bar with distance or zoom. Add a uniform for global unit tint driven from the zone or ambient color already computed for fog, so sprites sit in the scene; optionally a soft contact shadow at about 0.25 alpha behind KINGDOM_UNIT_SHADOWS for taste testing.
   - why: Reduces 130 full green bars to the units that matter; units look grounded and consistent with terrain and buildings.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/instanced_hp_bar_shader.py, game/graphics/instanced_unit_shader.py, game/graphics/shadow_instanced_shader.py
   - risk: perf: fewer instances, tiny win. This is a taste and legacy-parity change, so it needs Jaimie sign-off; live capture
7. **Instanced marker pass for selection ring, class pip, flags, and decree/bounty markers** [impact=medium effort=M owner=09]
   - what: Add marker frames to the unit atlas and a flat-quad flag (shader branch on texel2.w), then pack them into a 4th instanced draw: selected-hero ground ring, a hero class pip readable at zoom 0.3, bounty/goto pennants, and the planned wk151 decree markers. Keep Text only for the selected hero and the reward number.
   - why: Heroes become identifiable at the zoomed-out play distance and decrees/bounties become cheap, readable world markers.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/unit_atlas.py, game/graphics/ursina_misc_props_sync.py
   - risk: perf: +1 draw, which should be offset by retiring about 3 nodes per bounty flag. Needs a ground-flat shader variant and layering against buildings; live capture; coordinate wk151 ownership (Agents 08/09)
8. **Hardware-instance flattened buildings per prefab (tier 2, after flatten)** [impact=medium effort=L owner=09]
   - what: Build one GeomNode per prefab and construction stage, instanced with per-instance position, scale_x, scale_z and tint in a buffer texture, using the instanced_nature_renderer pattern. Keep a per-building Ursina proxy only for picking and overlays, or pick analytically.
   - why: Collapses N identical buildings (farms, houses, neutral piles) to about 1 draw per type, giving headroom for much bigger kingdoms.
   - files: game/graphics/instanced_nature_renderer.py, game/graphics/ursina_prefabs.py, game/graphics/ursina_building_sync.py
   - risk: perf: gain beyond flatten is modest at 85 buildings, large at 200+; per-instance fit scale and tint complicate the shader; construction-stage swaps must repack; pixel-level live verification of all building types; no digest exposure
9. **Vectorize tree repack and add wind sway in the instanced tree shader** [impact=low effort=S owner=09]
   - what: Keep tree positions in numpy arrays and build the active slice by mask (fog and chunk) with one copy into modify_ram_image instead of a per-tree pack_into loop on every fog or chunk change. Then add a small time-driven vertex sway weighted by local height, using a once-per-frame uniform.
   - why: Cuts the fog-change repack cost (~2000 trees per dirty model) and makes the forest feel alive, with density untouched.
   - files: game/graphics/instanced_nature_renderer.py
   - risk: perf: sway is a trivial vertex cost; the repack win is unmeasured (verify via stage 08). Density and stride untouched (protected); live capture; keep the OmniBoundingVolume/two_sided invariants
10. **Defer numpy SoA and spatial grid until enemy counts rise** [impact=low effort=L owner=03]
   - what: Do not start the SoA unit store or the shared spatial grid until MAX_ALIVE_ENEMIES is actually raised past about 200 or the instanced pack exceeds about 2ms in the stage profile. Then do the SoA (render) and spatial grid (sim) as separate, gated efforts.
   - why: Avoids a large risky refactor with no player-visible payoff at the current 80-monster condition.
   - files: game/sim/render_dto.py, game/graphics/instanced_unit_renderer.py
   - risk: digest: the spatial grid changes tie-breaks and moves the WK67 digest, so it needs a Sovereign go-ahead and gating; the SoA changes the DTO boundary and needs parity tests

**Quick wins:**
- In instanced_unit_renderer.update, hoist the per-frame uv_proj_by_kind dict, and cache the eager fallback tuple in UnitAtlasBuilder.lookup_uv, so neither is rebuilt per unit or frame (micro, zero risk).
- Raise or log MAX_INSTANCES (1024) overflow with visible counters: units past the cap are silently invisible but alive, and enemies are dropped last-first; the instance buffers are tiny, so a 2048 cap costs nothing.
- Stop ranking peasant/guard/tax-collector name labels above empty pool slots unless the unit is selected or hovered; this saves Text draws when zoomed in.
- Add a once-per-run print of scene geom-node count and per-bucket counts (buildings, trees, labels) to the soak summary line.
- Cache the parsed prefab JSON (and its resolved model paths) in _load_prefab_instance instead of json.loads on every spawn and stage swap (OneDrive file reads).

**Open questions:**
- Does the Ursina atmospheric scene.fog apply to the custom-GLSL instanced units and trees? Neither shader has a fog term, so the intended zone/atmosphere fog may only affect Ursina-shader geometry; needs a live capture.
- Do the flattened prefab pieces share a single material/texture (Kenney colormap)? If any pieces use different textures or per-piece overrides, flatten_strong will leave several geoms per building and the flatten payoff estimate drops.
- How many building geom nodes are actually enabled at the gate (hidden vs culled)? The ~300-900 estimate is derived from prefab piece counts, not measured; the telemetry rec answers it.
- Is the owner's dislike of unit blob shadows about the 0.65-alpha hard ellipse specifically, or any shadow? A subtle contact shadow would help grounding but needs sign-off.
- Would depth-write ON break the inside-building heroes or HP bars layering (fixed,100 / fixed,110)? Expected to be unaffected since those passes use depth off, but untested.


## [smooth:movement]

**Current state:** Sim ticks at 20 Hz fixed (engine_facades/lifecycle.py:194-198); render blend = accumulator/_FIXED_SIM_DT (engine.py:1012). Default instanced renderer (instanced_unit_renderer.py) linearly lerps prev->curr tick positions (_interp_visual_position:557-595, snap >3 tiles). Entities steer at constant speed along A* tile-center waypoints (systems/navigation.py:220 follow_path; pathfinding.py grid_to_world_path); no turn rate, accel or smoothing. Sprite facing is a binary x-flip derived on the render side from DTO x-delta (instanced_unit_renderer.py:464-483), heroes/enemies only. Anim clips come from sim state (MOVING->walk) and advance on time.perf_counter (ursina_units_anim.py:20-36), unrelated to speed, game-speed tier or pause. One-shots (attack/hurt) restart on anim_trigger_seq. Soft separation runs in sim every 2nd tick (game/sim/separation.py).

**Strengths (do not break):**
- Linear sim-tick interpolation with sim_blend_fraction already exists and is correct for k<=1 ticks/frame; do not replace it with exponential trailing (rejected prior art).
- Inside-building hero pin and exit-snap (WK129) removed rubberband; snap threshold of 3 tiles handles teleports.
- Anim one-shots use sim-owned anim_trigger_seq (no write-back), and the anim clock is sim-tick-derived under DETERMINISTIC_SIM.
- Render state is renderer-owned and keyed on stable entity_id; DTO boundary is clean so render-only smoothing is safe.
- Pooled labels and HP bars share the blended positions, so overlays never desync from sprites.

**Issues:**
1. [HIGH] **Walk cycle is wall-clock, not distance-driven: foot-skate at FAST, walking-in-place on pause** — Walk plays at fixed 0.1s/frame on perf_counter. Hero 8 frames=0.8s cycle covers ~1.5 tiles at NORMAL but ~3 tiles at FAST (skating); wolf 156px/s vs peasant 96px/s share the same cadence. Sim paused (multiplier 0) leaves state MOVING, so units keep walking in place. Clip switches reset t0 to frame 0 (pose pop).
   - evidence: game/graphics/ursina_units_anim.py:34-36; instanced_unit_renderer.py:506,525-555; hero_sprites.py:55 (walk 0.10); config.py:266 HERO_SPEED=120, SPEED_NORMAL=0.5/FAST=1.0 (config.py:140-141); assets/sprites/heroes/*/walk = 8 frames
2. [HIGH] **Attack clips are 21-34 frame multi-move sheets played whole per hit, truncated at FAST** — Warrior attack = 28 frames x 0.07s = 1.96s containing ~5 different moves (slash, stab, overhead, fire burst; see contact sheet). Hero cooldown is 1000 sim-ms = 2.0s wall at NORMAL but 1.0s at FAST, so the clip is cut at ~50% by the next trigger and restarts from frame 0 (always the same opening swing). At NORMAL the fire-burst finisher plays on ordinary hits. Bandit 34 frames vs 1.5s cooldown, guard 21x0.12=2.5s. Clip starts when damage is already applied, so impact and swing are not aligned.
   - evidence: assets/sprites/heroes/warrior/attack (28 PNGs); hero_sprites.py:56; hero.py:141, hero.py:765-770 (on_attack_landed after damage); enemy.py:226, enemy.py:580-584; worker_sprites.py:77; ursina_units_anim.py:241-251 / instanced_unit_renderer.py:509-523 (restart on seq change)
3. [HIGH] **Crowd separation is a bang-bang controller: 6px shoves every other tick vibrate swarms and flip facing** — Push magnitude (16-d)*12.5px saturates the 6px max_step for any overlap >~0.5px, applied every 2nd tick (10 Hz square wave), equal to a hero's full 6px/tick walk step. Units held at attack_range by the target get shoved back then re-approach, so melee clumps vibrate; shoved units slide while in idle/attack clips. Shove deltas also feed the render facing (|dx|>0.01), flipping sprites repeatedly.
   - evidence: game/sim/separation.py:22-24 (tick%2), 29-31 (min_dist 16, strength 250, max_step=120*dt), 77-87; sim_engine.py:1281; instanced_unit_renderer.py:480
4. [HIGH] **Instanced facing ignores combat target and is flicker-prone; peasants, guards and tax collector never mirror** — _facing_for_dto drops the target branch (DTO already carries target_x) so a fighting hero/enemy faces its last movement direction, and kiting archers face away from what they shoot. Flip threshold is 0.01 sim px with no hysteresis or dwell, so path backtrack/shoves flip every tick. Worker loops never call facing: units walking left moonwalk right-facing sprites. Legacy facing_from_dto (target-first) is not the default path.
   - evidence: instanced_unit_renderer.py:464-483 (docstring 'target-based branch dropped'), 750/794/916 (only hero/enemy), 813-874 (workers no facing); sim/render_dto.py:79,176-208 (target_x exists); ursina_units_anim.py:172-202; enemy.py:785-787 (kite)
5. [MEDIUM] **Replans send units back to their current tile center first** — A* path begins with the start tile; follow_path steers to path[0] (own tile center) before heading on, with a Manhattan 10px pop radius. After every replan (hero goal-tile change, enemy chase commit expiry ~500ms) the unit steps up to ~16px backwards, then turns around: visible wobble plus facing flips when chasing.
   - evidence: game/systems/pathfinding.py:169-174 (path.append(start)); navigation.py:230-241; navigation.py:286-303 (replan cadence); hero.py:708-754
6. [MEDIUM] **Animation state is purely sim-state-driven: walk-in-place and sliding idle poses** — walk plays whenever state==MOVING even if blocked, deferred-path, or jammed in a crowd, while units displaced by separation (or ATTACKING/FIGHTING/idle) slide in idle/attack clips. No hysteresis on MOVING<->IDLE/FIGHTING toggles, and each clip switch restarts at frame 0.
   - evidence: ursina_units_anim.py:60-69,131-169; combat.py:70-80 (state rewritten to MOVING every chase tick); instanced_unit_renderer.py:546-549
7. [LOW] **Movement steps are uniform-speed with hard heading snaps; step leftovers discarded at waypoints** — Constant speed, instantaneous direction change each waypoint (tile-center polyline, no string-pulling), and step_towards returns exactly the waypoint on arrival discarding leftover distance, so velocity dips ~every 32px. Interpolation shows these as micro-stutter and corner kinks, worst on fast wolves and at FAST.
   - evidence: navigation.py:207-241; pathfinding.py:208-215; enemy.py:400-413
8. [LOW] **Interp window spans k ticks when a frame drains several ticks** — prev/curr advance per rendered tick id, not per sim tick: if a swarm frame drains k>1 ticks (up to MAX_TICKS_PER_FRAME=4), the blend (a fraction of ONE tick) sweeps k ticks of motion, making per-frame speed uneven during hitches at FAST. Mythos FAST dt-scaling (default off) would also make windows 100ms long.
   - evidence: instanced_unit_renderer.py:583-595; lifecycle.py:40-41,194-198; engine.py:1054

**Recommendations:**
1. **Distance-driven walk phase + pause-correct anim clock** [impact=high effort=M owner=09]
   - what: In the instanced anim resolver, drive loop walk/return frame index from distance traveled: phase += hypot(d_interp_pos)/stride_world, stride per unit kind tuned so NORMAL cadence is unchanged. Hold the last pose when pose delta ~0; freeze all clip clocks while paused. Reorder so interp position is computed before the clip. Preserve phase across clip switches.
   - why: Feet plant at every speed tier (NORMAL/FAST/SLOW), wolves and peasants stop looking identically paced, no moonwalking on pause.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/ursina_units_anim.py, game/graphics/ursina_renderer.py
   - risk: Render-only; zero digest exposure. Small per-unit dict; per-unit math is O(1) so perf-neutral at 80 monsters. DETERMINISTIC_SIM captures stay reproducible only if blend is fixed there (verify).
2. **Intent-based facing with hysteresis for every unit kind** [impact=high effort=S owner=09]
   - what: Rewrite _facing_for_dto: use dto.target_x when a combat target is >~4px away; else smoothed heading from the last 3 tick deltas with ~0.5px threshold and ~150ms min dwell between flips. Apply to peasants, guards, tax collector (and legacy path). Optionally treat shove-only displacement (state not MOVING) as non-turning.
   - why: Fighters face what they fight, archers shoot at their target while kiting, crowds stop flickering, workers stop moonwalking.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/ursina_units_anim.py, tests/test_wk89_ursina_anim.py
   - risk: Render-only; no digest exposure. Cost is one dict lookup per unit; keep state in existing _facing_by_id.
3. **Split and speed-fit attack animations; align impact to the hit** [impact=high effort=M owner=09]
   - what: Per-class table of attack segments (start,len,impact_frame) instead of the whole sheet; pick segment by anim_trigger_seq % n (deterministic). Scale playback so segment duration <= ~0.8x cooldown_wall (= cooldown / get_time_multiplier / 1000, read render-side from timebase). Start the clip offset so the impact frame displays when the trigger arrives. Same for bandit/guard sheets.
   - why: Every swing reads as a complete, readable blow at FAST and NORMAL; no accidental fire-burst on basic hits; hits feel connected.
   - files: game/graphics/hero_sprites.py, game/graphics/enemy_sprites.py, game/graphics/worker_sprites.py, game/graphics/ursina_units_anim.py, game/graphics/instanced_unit_renderer.py
   - risk: Render-only; no digest exposure. Needs one visual pass of each class sheet (assets metadata only, Agent 15/09 collaboration).
4. **Replace bang-bang separation with a soft, smoothed push** [impact=high effort=M owner=03]
   - what: Use smoothstep falloff, cap per-application step at ~0.3x the unit's own step, and alternate halves of the entities per tick (parity by stable index) instead of skipping whole ticks, so cost stays flat but pushes arrive at 20 Hz. Do not push a unit toward leaving attack range (skip pairs where either is ATTACKING its target). GATE: keep the old code path when no enemy is alive (len(sim.enemies)==0), which is the 300-tick digest scenario.
   - why: Melee swarms stop vibrating and sliding; combat reads dramatic instead of jittery.
   - files: game/sim/separation.py, game/sim_engine.py
   - risk: Sim behavior change: digest-inert only via the enemies>0 gate; run qa_smoke digest plus a SIM_SEED subprocess swarm soak. Perf: re-bench 80-monster swarm at FAST/zoomed-out (Agent 10) since pair work per tick may rise.
5. **Jitter-gated bounded window smoothing of render position** [impact=medium effort=M owner=09]
   - what: For units whose last ~4 tick displacements have reversing heading (net/path ratio <0.5), render the mean of the last 3 tick positions instead of raw prev->curr, blended in/out over ~100ms. Bounded lag (<=100ms), never exponential trailing (prior art rejected it as lurch-then-crawl). Also extrapolate prev to exactly one tick back when tick delta k>1.
   - why: Hides residual crowd shake and hitch-frame speed spikes without lagging normal walkers.
   - files: game/graphics/instanced_unit_renderer.py
   - risk: Render-only; no digest exposure. Adds per-unit ring state, small CPU; benchmark with KINGDOM_FPS_SLOWLOG at FAST + zoomed out + 80 swarm before accepting.
6. **Trim backtrack waypoint on chase replans (digest-gated)** [impact=medium effort=S owner=05]
   - what: After compute_path_worldpoints for enemies (advance_along_path_to) and for heroes only when hero.target is an Enemy (handle_fighting chase), drop path[0] when the unit is already past it (dot(path[0]-pos, path[1]-path[0]) < 0). Optionally carry leftover step distance across waypoint pops. GATE both to enemy-involved cases so the no-enemy digest scenario stays byte-identical.
   - why: Chasers run straight at targets instead of stepping back half a tile then turning; fewer facing flips.
   - files: game/systems/navigation.py, ai/behaviors/combat.py
   - risk: Sim movement change; digest-inert only because enemies are absent in the WK67 scenario and the hero gate requires an enemy target. Verify with qa_smoke digest and a multi-seed subprocess soak (SIM_SEED env before config import).
7. **Movement-quality telemetry gate** [impact=medium effort=M owner=12]
   - what: Add a headless tool/test that runs a seeded swarm scenario (subprocess, SIM_SEED env) and reports per-unit facing flips/sec, heading reversals/sec, position jerk, and walk-phase-per-tile; fail on regression thresholds. Feed the interpolated-position function directly (no GPU).
   - why: I cannot visually verify smoothness headless; metrics make these fixes verifiable and prevent regressions.
   - files: tools/, tests/
   - risk: Tooling only; no digest/perf exposure.
8. **Optional: velocity-aware animation state (render-side hysteresis)** [impact=medium effort=S owner=09]
   - what: Derive effective clip from observed render displacement: show walk only if moved >~0.15 tile/s over the last 4 ticks, idle otherwise, with ~120ms enter/exit hysteresis, overriding sim MOVING only for walk<->idle. Keep attack/hurt/dead/work from sim.
   - why: Blocked or jammed units stop walking in place and shoved units do not skate in idle poses.
   - files: game/graphics/ursina_units_anim.py, game/graphics/instanced_unit_renderer.py
   - risk: Render-only; no digest exposure. Constant small per-unit cost.

**Quick wins:**
- Mirror peasants/guards/tax collector with the existing _facing_for_dto + _flip_uv_horizontal (instanced_unit_renderer.py:813-874); ~10 lines.
- Pass dto.target_x into _facing_for_dto and raise the flip threshold from 0.01 to ~0.5 sim px (instanced_unit_renderer.py:480).
- Freeze the anim clock when engine.paused / time multiplier is 0 (anim_clock_seconds, ursina_units_anim.py:34-36).
- Clamp attack clip playback to the cooldown-derived wall duration (truncate warrior 28 frames to the first slash) as a stopgap before segmentation.
- Add 100-150ms min dwell between facing flips to remove 10 Hz flip flicker in swarms.

**Open questions:**
- Do hero states flicker MOVING<->FIGHTING/IDLE per tick during chases (combat.py:70-80 rewrites state each tick)? Needs per-unit clip-switch telemetry from a live soak.
- Which direction do the worker/guard/tax-collector walk sprites face by default, and are any 4-direction (front/back) sprites available? Facing is x-only, so vertical movement shows a sliding side profile.
- How often do frames drain k>=2 ticks at FAST with the 80-monster swarm? Needs KINGDOM_FPS_SLOWLOG data to justify the prev-extrapolation fix.
- Is sim_blend_fraction deterministic/fixed in DETERMINISTIC_SIM captures? Matters for any distance-driven phase staying byte-reproducible.
- Camera panning is instant-on/instant-off with no easing (ursina_app_frame.py:283-302); out of this assignment's scope, flag to the camera owner.


## [smooth:simtick]

**Current state:** SimEngine.update (sim_engine.py:1110-1426) runs a fixed 50ms tick, up to 4 per render frame (engine.py:1054). Order: A* budget reset, nature, AI (per-hero task_router), hero.update, fog, enemies, guards, spawn, separation, combat, buildings, POI. Mythos reports tick mean 2.3ms, p99 9ms, max 50ms at 24 heroes/24 buildings/80 enemies, so the sim is roughly 10% of a ~21ms frame. The cost that remains is p99 hitches and per-tick scan overhead. There is NO shared spatial index: the only grid is rebuilt inside game/sim/separation.py every 2nd tick. Every proximity query is a linear scan over self.enemies (80). Pathfinding is Python A* behind a per-tick budget of 8 plans / 8k expansions. LLM calls run on a daemon worker thread (llm_brain.py:146), so there is no network on the sim thread. Context building for LLM/fallback decisions does run on the sim thread. Measurement: mythos_tick_bench reports aggregate tick ms only; there is no per-system breakdown.

**Strengths (do not break):**
- Mythos S5 stack is sound: lazy hero profiles, incremental tree dict, tree blocking set, POI throttle, adaptive fog cadence, AI threat memo, tile-keyed A* goals, budget caps. All digest-identical; keep the env A/B hatches.
- Path budget is counted in A* expansions, not wall-clock, so it is deterministic. The deferred (None) contract keeps paths instead of wiping them.
- Hero replan stagger uses crc32(hero_id), a deterministic phase pattern to reuse for AI cadence.
- Separation already uses a cell grid with stable insertion order. Building_threatened memo and per-tick AiGameView memo infrastructure exist (defense.py:_view_tick_memo) and can host more caches.
- LLM work is off the sim thread (daemon worker plus queue); wave spawns are staggered; dt-clamp prevents catch-up cascades.

**Issues:**
1. [HIGH] **No shared spatial index: O(H*E) enemy scans repeated per hero per tick** — An idle hero scans all 80 enemies 4-6 times per tick: engage, get_drink, home-rest check, decision-moment checks, and defend_*. The task_router rest check scans enemies unmemoized. Guardhouses scan every enemy EVERY tick while off cooldown with no target in range. Each idle guard scans all enemies every tick. Cost is H*E + GH*E + G*E and grows with the swarm and hero count.
   - evidence: ai/behaviors/exploration.py:409,446; ai/task_router.py:145-148; ai/decision_moments.py:97,385; game/entities/buildings/defensive.py:59-70; game/entities/guard.py:112,136-137; game/systems/combat.py:157; only grid: game/sim/separation.py:42-53
2. [HIGH] **Idle-hero decision pipeline rebuilds heavy state every tick, unthrottled** — Each IDLE hero, every tick, runs build_daily_life_candidates. That copies four lists, runs about 10 building scans, builds a monster-patrol scored list over all enemies with string keys and a sort, and does a 21x21-tile black-fog frontier scan, then scores candidates with an O(H) crowding penalty. should_consult_llm rebuilds the legacy dict and runs up to 7 moment checks (each with enemy/building scans) BEFORE its cooldown check. In fallback mode (llm_brain None) last_llm_decision_time is never set, so there is no cooldown at all. Magnitude unmeasured.
   - evidence: ai/behaviors/exploration.py:553-557; ai/behaviors/daily_life.py:307-316,813-835,1321-1331,1352-1387; ai/behaviors/exploration.py:43-109 + config.py:465; ai/behaviors/llm_bridge.py:201-211; ai/behaviors/view_compat.py:154-179; ai/decision_moments.py:431-461,464-474; last_llm_decision_time written only at llm_bridge.py:232
3. [HIGH] **A* inner loop is slow, and the per-tick budget can overshoot by a whole plan** — get_neighbors calls world.is_walkable up to 16 times per expansion. Each call goes through get_tile and enum-set lookups. Budget is checked only BEFORE a plan, so the last plan can add up to 8000 more expansions. This matches the observed 50ms max tick. Goals that fail run to the expansion cap before returning [].
   - evidence: game/systems/pathfinding.py:61-81,84-205; game/world.py:113-136; game/systems/navigation.py:53-54,181-189; mythos_lag_fix.plan.md:168 (max 50ms)
4. [MEDIUM] **Enemy retarget storms: every enemy rescans all peasants, heroes, guards, and buildings** — find_target loops all buildings TWICE (near_town check, then bias pick) plus all peasants, heroes, and guards, using per-entity getattr and a distance_to method call. The storm trigger is a shared target becoming invalid, for example a hero entering a building. Then every enemy on that target retargets in the same tick, about 250 distance calls times N enemies. Enemies also never retarget a closer hero unless hit while targeting a building (combat.py:168).
   - evidence: game/entities/enemy.py:388-398,415-489,501-502; game/systems/combat.py:165-169
5. [MEDIUM] **Path-budget FIFO starvation plus straight-line steering can walk units through buildings** — Enemies update in fixed list order and the budget serves the first 8 replans per tick. Deferred or starved units direct-steer with move_towards, ignoring building footprints. Heroes/enemies also straight-line steer when the goal is over 20/12 tiles away. Also, A* exempts the goal tile from the blocked check, and a goal on a building centre (route_to_building fallback) is never snapped to a free tile. These are candidate sim-side causes of WK150 P-class clipping.
   - evidence: game/systems/navigation.py:181-182,310-314; game/sim_engine.py:1252-1253; game/entities/hero.py:704-706; game/entities/enemy.py:551-553; game/systems/pathfinding.py:118-131,184; ai/behaviors/movement.py:50-51; .cursor/plans/wk150_unit_building_clipping_findings.md
6. [MEDIUM] **Separation pushes units with no walkability or footprint check** — Units pushed up to 120*dt px per application can be nudged into building footprints or blocked trees when crowds press at walls. Separation runs every 2nd tick with an unscaled dt, which halves effective strength. The alive list and grid are reallocated each run.
   - evidence: game/sim/separation.py:22-25,34-53,81-87
7. [MEDIUM] **Guards: pixel-keyed chase goals and unthrottled acquisition** — Mythos tile-keyed goals were applied to enemies and heroes but NOT guards. A guard chasing a moving enemy changes its pixel goal every tick, so it replans after every 500ms commit and competes for the 8-plan budget. Guardhouse update also builds a [g for g in guards if home==b] list per guardhouse per tick.
   - evidence: game/entities/guard.py:167-181; game/sim_engine.py:1455; game/systems/navigation.py:266-268
8. [MEDIUM] **No per-system tick profile: all sim cost is one lump** — Tick is timed as one block in lifecycle (events+update) and slowlog. mythos_tick_bench prints only mean/p50/p95/p99/max. Candidate ranking is by reading code, not data. Spatial-grid was left as a reserve candidate (#34) and never evaluated.
   - evidence: game/engine_facades/lifecycle.py:192-204; tools/mythos_tick_bench.py:138-147; .cursor/plans/mythos_lag_fix.plan.md:128

**Recommendations:**
1. **Per-system tick profile in the bench (do first)** [impact=medium effort=S owner=12]
   - what: In mythos_tick_bench and wk123_scenario, wrap AI update, hero.update, enemy loop, guards, separation, combat, buildings, and boss/neutral systems with perf_counter buckets and optionally run cProfile top-30. Print a per-phase mean/p99 table. Keep all timing in tools, never in sim code.
   - why: Ranks the fixes below on data so sim work targets real p99 hitches, which is what players feel as stutter at FAST + 80-monster swarm.
   - files: tools/mythos_tick_bench.py, tools/wk123_scenario.py
   - risk: low (tools only; no sim state touched)
2. **Shared per-tick SpatialIndex with order-stable queries** [impact=high effort=L owner=03]
   - what: Build a uniform grid (cell about 4 tiles) of alive enemies once at tick start for the AI pass, and rebuild after enemy movement/separation for guards, combat, and guardhouse arrows. Buckets store list index; queries gather cells in range, sort by index, then run the existing strict-< nearest logic. Replace the linear scans in idle engage, get_drink, decision moments, guard.find_target, defensive arrows, and combat nearest. Use a bounded radius so results equal the full scan.
   - why: Cuts the O(H*E) scan cost and shrinks hitches in big fights. Smoother zoomed-out swarm battles with 24+ heroes.
   - files: game/sim_engine.py, game/sim/separation.py, ai/behaviors/exploration.py, ai/behaviors/defense.py, game/entities/guard.py, game/entities/buildings/defensive.py, game/systems/combat.py
   - risk: digest: exact-equivalence by construction, so it must stay byte-identical; add a fuzz parity test (grid vs linear, ties included). Perf: O(N) build per tick, 2-3 builds max.
3. **Per-tick AI view memos: alive enemies, buildings-by-slug, legacy context, frontier cache** [impact=high effort=M owner=06]
   - what: Extend the _view_tick_memo pattern. Memoize the alive-enemy tuple, buildings keyed by slug, and the view_to_legacy_context dict once per tick. Cache _find_black_fog_frontier_tiles per (sim._fog_revision, hero tile); expose fog_revision via WorldView. Move the cheap pending/cooldown early-outs ahead of determine_decision_moment where the cooldown is provably >= the base cooldown.
   - why: Idle heroes stop re-deriving identical world facts 24x per tick, so AI cost stops scaling with hero count and swarm size.
   - files: ai/behaviors/daily_life.py, ai/behaviors/exploration.py, ai/behaviors/llm_bridge.py, ai/behaviors/view_compat.py, ai/decision_moments.py, game/sim/ai_view.py
   - risk: low-medium: all caches are exact-equivalence; digest byte-identical if early-outs are applied only where the outcome is unchanged. Verify with WK67 digest + tests/test_mythos_sim_tick.py parity.
4. **Walkability bitmap for A* plus a hard per-tick expansion ceiling** [impact=high effort=M owner=05]
   - what: Replace per-neighbour world.is_walkable calls with a precomputed walkable-minus-blocked grid (bytearray), invalidated on tree-threshold crossings, tree removal, and building add/remove (hooks exist in _set_tree_growth and the blocked cache). Keep heuristic, tie-break, and neighbour order identical. Pass the remaining per-tick budget as the plan's max_expansions so the last plan cannot overshoot.
   - why: Removes the 30-50ms A* hitch ticks behind visible stutter when a wave reaches town or many heroes replan.
   - files: game/systems/pathfinding.py, game/systems/navigation.py, game/world.py
   - risk: digest: output paths must be byte-identical (same heuristic and order), so keep it a pure speed-up and do not change to octile. The ceiling changes deferral timing only when budget is exhausted (not in the digest). Cache invalidation correctness is the risk; add a parity test vs the old walkability.
5. **Fair, cheap enemy retargeting and path-budget fairness** [impact=medium effort=M owner=05]
   - what: Build per-tick shared candidate lists once (alive peasants not in castle, outside heroes, alive guards, targetable buildings with centres). find_target filters from them. Cap retargets per tick (deferred enemies keep their last heading). Rotate the enemy update start index by tick count so path budget is not always won by the oldest enemies. Snap goal tiles on building footprints to best_adjacent_tile in advance_along_path_to.
   - why: Monsters no longer pile into one tick or sit starved. Enemy arrival reads as a surge, not a stall, and fewer units steer through buildings.
   - files: game/entities/enemy.py, game/systems/navigation.py, game/sim_engine.py
   - risk: digest inert (scenario has no enemies). Changes enemy ordering and timing live, so soak at 80 monsters FAST and watch for new stuck monsters.
6. **Separation with walkability veto, on the shared grid** [impact=medium effort=S owner=03]
   - what: After computing each push, reject the axis component whose destination tile is in the cached blocked set or non-walkable (use the _BLOCKED_CACHE / world.is_walkable). Reuse the shared grid and preallocated buffers. Scale dt by 2 for the every-2nd-tick throttle.
   - why: Crowds at walls stop being shoved into building models and trees. This directly targets the WK150 clipping complaint.
   - files: game/sim/separation.py
   - risk: digest: the veto only fires when a push lands on a blocked tile; run the WK67 digest. If it moves, gate the veto to non-hero units.
7. **Guard/guardhouse acquisition cadence and tile-keyed goals** [impact=medium effort=S owner=05]
   - what: Switch guard chase goals to the tile key with the 150ms/500ms commit logic, and give guard.find_target a staggered 4Hz re-acquire (phase from crc32(id)) with the spatial index. Build guards_by_home dict once per tick for the guardhouse update.
   - why: Frees A* budget for heroes and enemies and removes constant guard scans. Guards stay responsive without per-tick cost.
   - files: game/entities/guard.py, game/entities/buildings/defensive.py, game/sim_engine.py
   - risk: digest inert (no guards in scenario). Live behaviour timing shifts slightly; verify guards still engage promptly in the 80-monster soak.
8. **Adaptive AI decision cadence for large hero counts** [impact=medium effort=M owner=06]
   - what: When alive heroes exceed about 12 (digest has 3, same pattern as the fog revealer threshold), heroes not FIGHTING/RETREATING and with no enemy inside 6 tiles run the full task_router decision pass on alternating ticks, with phase = crc32(hero_id) % 2. Movement still runs every tick.
   - why: Roughly halves AI cost at 24+ heroes on FAST (40 ticks/sec) without visible reaction lag.
   - files: ai/task_router.py, ai/basic_ai.py
   - risk: digest inert by threshold. Changes live decision timing, so it needs the realistic 35-minute enemies+gold soak with per-minute movement telemetry (idle-bug lesson) before shipping.

**Quick wins:**
- boss_encounter._sync_live_encounters (boss_encounter.py:211-212,436-452) walks all enemies every tick with about 10 attribute calls each. Run it only when an enemy was spawned since the last pass, or register bosses/elites at spawn. Also avoid the list(enemies) copy at :1366.
- sim_engine._update_buildings (sim_engine.py:1455) builds [g for g in guards if g.home_building == b] per guardhouse per tick. Build one guards_by_home dict per tick instead (exact equivalence).
- neutral_buildings.tick (neutral_buildings.py:238-246) computes hero_count and three _count passes over all buildings every tick, before the spawn-timer return at :249. Move them below the gate (the pending_builder_plots filter stays above).
- pathfinding._rebuild_blocked_cache key is only (len, n_constructed) and invalidate_blocked_cache() has zero callers (pathfinding.py:26-31,50). A same-tick replace keeps a stale footprint set. Add a sim buildings_revision counter and call invalidate on add/destroy/complete.
- bounty.py:144 gates defend_building bounty validity on Building.is_damaged, the banned sticky flag (it never expires once repairs stall, so the bounty stays valid forever). Use is_under_attack or building_threatened-style logic instead.

**Open questions:**
- How large is the daily-life/frontier/decision-moment cost in practice? Run cProfile on tools/mythos_tick_bench.py (24 heroes/80 enemies) before sizing rec 3. This agent was headless and did not measure.
- Does production main.py --no-llm wire BasicAI(llm_brain=None)? If so, fallback decisions have no cooldown (last_llm_decision_time is set only on a real request, llm_bridge.py:232). How many ticks per hero per minute does a decision moment stay live?
- Root cause of the WK150 deep penetration (1.08-1.5 tiles inside temple_fervus, persistent for minutes): sim-side (blocked-cache staleness, goal exemption at pathfinding.py:184, straight-line steering) or a render-anchor offset? Needs a headless repro that logs hero tile vs footprint.
- Does the 300-tick WK67 digest (15 sim-sec at 50ms) overlap the 6000ms daily-life activation gate (daily_life.py:822)? If yes, any cadence change to daily-life evaluation is NOT digest-inert.
- Is the 80-monster FAST stress spending its p99 in A* bursts or retarget storms? Per-phase profile (rec 1) should split these.


## [smooth:stutter]

**Current state:** Hitch defences already shipped: sim dt-clamp (lifecycle.py:186), gc.set_threshold(50000,500,1000) + gc.freeze at frame 90 (ursina_app.py:370, ursina_app_frame.py:83), Text font-cache patch, HUD zero-copy upload. Startup prewarm: prewarm_building_prefab_models() calls ursina load_model on ~164 unique prefab piece models (ursina_prefabs.py:374). prewarm_unit_spawn_assets() (ursina_prewarm.py) warms the unit atlas, VFX textures, Text/billboard states via prepare_scene, and the instanced renderer. tools/prewarm_panda_bam_cache.py is a manual dev tool that writes .bam files only for assets/models/environment OBJs (6 .bams exist). Frame-path prints are env-gated or one-shot. No autosave or telemetry exists. SFX preload at init. Frozen build (kingdom_sim.spec): onedir, console=True, upx=True, bundles all of assets/models (11.7k files, 6.4k in 'Kenny raw downloads'). test_frozen_exe.py only checks a 15s boot, with no frame-rate or gameplay assertion.

**Strengths (do not break):**
- Frame-path logging is clean: prints are env-gated (KINGDOM_FPS_SLOWLOG, debug flags) or one-shot, ai/basic_ai debug_log is gated by DEBUG_AI, and there is no autosave or telemetry hook.
- dt-clamp, GC tuning with freeze, pooled labels, Text font-cache patch, HUD zero-copy upload and wave spawn stagger are all in place and documented in rule 11. Do not undo them.
- The prewarm design is sound: build through the same cache keys, then prepare_scene with no draw, then orphan-free teardown. All stages are try/except guarded.
- The instanced renderer uses legacy-parity linear interpolation with snap thresholds. The slowlog, igLoop bracket and soak tools make perf claims checkable.

**Issues:**
1. [HIGH] **Fog overlay texture rebuilt with a 62,500-iteration Python loop on every fog revision** — Each fog_revision bump (every 3 ticks, 6 when over 20 revealers; at FAST roughly every 75-150ms wall) runs a per-tile dict lookup and slice write on the render thread. The Mythos candidate cost it at 16-19ms. It was ranked 27 and never built, so it is a rhythmic hitch at the player's FAST condition.
   - evidence: game/graphics/ursina_fog_overlay.py:108-116; game/sim/fog.py:63-70,165; .cursor/plans/mythos_lag_fix_candidates.json rank 27 (line ~522)
2. [HIGH] **Per-frame is_file() stat storms in building sync** — For every in-view building every frame, _resolve_prefab_path builds a Path and calls is_file(). For unconstructed buildings, _resolve_construction_staged_prefab builds candidate lists and calls is_file() up to about 10 more times. With 50-60 neutral buildings, that is 60-600 syscalls per frame. Path results never change and are not memoized.
   - evidence: game/graphics/ursina_building_sync.py:200-202; game/graphics/ursina_prefabs.py:168-233
3. [HIGH] **First primitive-model load (e.g. 'cube') triggers a full recursive filesystem glob** — ursina 8.3.0 load_model for an undotted name tries .bam first via folder.glob('**/name.bam') over application.asset_folder, which is the whole repo in dev and the exe dir in frozen. I measured 381ms for a miss on the repo tree. Result is cached only after the .ursinamesh hit. Startup only warms 'quad'. The first bounty flag (model='cube') therefore freezes the game for hundreds of ms. Other 'cube' sites are also cold.
   - evidence: .venv/Lib/site-packages/ursina/mesh_importer.py:29-32,54-62,74-96; ursina/application.py:14,44; game/graphics/ursina_misc_props_sync.py:233; ursina_entity_render_collab.py:33; underground_terrain.py:169; game/graphics/ursina_prewarm.py:136 (quad only)
4. [MEDIUM] **40MB 96kHz/24-bit ambient WAV fully decoded on the main thread on every interior exit** — set_ambient builds a new pygame.mixer.Sound every call. The file is 70s, 96kHz, 24-bit, stereo, and the mixer is 22050Hz/16-bit, so each decode includes a resample. It is called at engine init, on every interior enter (start_interior_ambient), and on every interior exit (stop_interior_ambient). Nothing is cached or streamed.
   - evidence: game/audio/ambient.py:55-71,102,111; game/engine.py:253; game/engine_facades/render_coordinator.py:116; game/audio/audio_system.py:59; assets/audio/ambient/ambient_loop.wav (40,215,314 bytes)
5. [MEDIUM] **Prefab spawn and construction-stage swap rebuilds everything from scratch** — Every spawn and every plot->20->50->final swap re-reads and parses the JSON, stats each piece file, creates up to 54 Entities, and runs a Python material-classification walk per piece. The prewarm only loads meshes: it never instantiates a prefab, compiles the factor-lit/object/uv GLSL shaders, or loads the 15 override textures (PIL decode on first use). Result is a 15-40ms-class single-frame cost per neutral spawn, plus a driver shader compile on the first draw.
   - evidence: game/graphics/ursina_prefabs.py:236-342,374-400; game/graphics/ursina_entity_render_collab.py:113-143; game/graphics/prefab_texture_overrides.py:129-143; game/graphics/kenney_material.py:100-109,112+
6. [MEDIUM] **Startup prewarm blocks the open window with no progress and forces a full GC late** — Ursina() opens the window, then ~164 sequential glb parses, the atlas build, and the instanced init run synchronously in __init__, so the window shows blank or Not Responding. The world, terrain and trees build lazily on the first renderer.update. gc.collect() plus freeze then fires at frame 90 mid-session as a full-heap collect, a visible one-time hitch right as play begins. There is no loading UI anywhere.
   - evidence: game/graphics/ursina_app.py:102,374-402; game/graphics/ursina_app_frame.py:83-89; ursina_renderer.py:573
7. [MEDIUM] **Frozen-build 'hero skip/teleport' note is stale and the frozen exe has no perf gate** — The packaging guide blames the pre-Mythos instanced renderer, but linear sim-tick interpolation replaced the trailing lerp afterwards. test_frozen_exe.py only checks boot, with no FPS probe or hero scenario, so there is no evidence the frozen exe matches the 44-49 FPS dev baseline. Frozen-specific multipliers: asset_folder is the exe dir while data sits in _internal, so the bundled models_compressed is never consulted by ursina; the spec ships 6.4k reference files; console=True; upx=True.
   - evidence: .cursor/plans/packaging_guide_pyinstaller.md:666-674; game/graphics/instanced_unit_renderer.py:566-595; tools/test_frozen_exe.py:66-104; kingdom_sim.spec:52,171,188 and datas 'assets/models'; ursina/application.py:14,44
8. [LOW] **prewarm_panda_bam_cache.py output appears unused by ursina's loader** — For dotted model names ursina restricts file_types to the given extension, so the .bam written to models_compressed/assets/models/environment is never read by Entity(model='...obj'). The tool's claim of faster starts is likely false. Only 6 bams exist and they are bundled into the exe. OBJ models still pay the pure-Python obj_to_ursinamesh parse on first use.
   - evidence: .venv/Lib/site-packages/ursina/mesh_importer.py:29-32,57-96; tools/prewarm_panda_bam_cache.py:1-23; models_compressed/ (6 files)

**Recommendations:**
1. **Vectorize fog overlay rebuild with numpy** [impact=high effort=S owner=09]
   - what: Replace the Python tile loops with a numpy lookup table over world.visibility, using np.take and a row flip, writing into the existing _fog_tile_buf. The output must be byte-identical (keep the WK23 row-order comment and the fog regression test). Optionally skip the upload when the visible-set diff is empty.
   - why: Removes a recurring 16-19ms spike every few frames at FAST, directly lifting the p10 floor and removing the rhythmic stutter.
   - files: game/graphics/ursina_fog_overlay.py, tests/test_terrain_perf.py
   - risk: Low. Render-only, so the digest is untouched. Perf must be verified with tools/mythos_fps_soak.py at the FAST swarm.
2. **Memoize prefab path resolution and staged selection** [impact=high effort=S owner=09]
   - what: Cache _resolve_prefab_path per (bts, is_lair) and _resolve_construction_staged_prefab per (base_path, tw, th, stage band), with a module-level dict and a lazily built set of existing files. Do the filesystem checks once at startup, then do dict lookups per frame. Keep KINGDOM_URSINA_PREFAB_TEST read once.
   - why: Removes 60-600 stat syscalls per frame, a steady smoothness cost that grows with the building count and is worse under Defender or in the frozen exe.
   - files: game/graphics/ursina_prefabs.py, game/graphics/ursina_building_sync.py
   - risk: Low. Render-only, so no digest exposure. Use the 80-monster FAST soak to confirm rend ms drops.
3. **Prewarm every primitive model name used at runtime** [impact=high effort=S owner=09]
   - what: In prewarm_unit_spawn_assets, call ursina.load_model for 'cube', 'quad' and any other primitive (sphere, circle) used by Entity(model=...), so imported_meshes is populated. Optionally set application.asset_folder or models_compressed_folder to a small dir to make misses cheap. Add a unit test that greps the model= string literals and checks they are all prewarmed.
   - why: Kills the 0.4s+ freeze on the first bounty flag or fallback building, the player's core interaction.
   - files: game/graphics/ursina_prewarm.py
   - risk: Low. Render-only, no digest exposure. Check that the warm bundle is destroyed orphan-free.
4. **Fix the ambient loop: cache or stream, and re-encode the asset** [impact=medium effort=S owner=14]
   - what: Re-encode ambient_loop.wav to 44.1k or 22.05k 16-bit OGG (about 1MB). Keep the decoded Sound object cached on AudioSystem (dict by track name), or use pygame.mixer.music for streaming, instead of constructing a new Sound each set_ambient. Preload the interior tracks at init.
   - why: Removes a roughly 40MB read plus resample on every interior exit and cuts frozen exe size and boot time.
   - files: game/audio/ambient.py, game/audio/audio_system.py, assets/audio/ambient/ambient_loop.wav
   - risk: Low. Audio is non-authoritative, no digest exposure. Needs licensing and attribution review for the re-encode (owner 14).
5. **Prefab template cache plus full-path prewarm via prepare_scene** [impact=medium effort=M owner=09]
   - what: Parse each prefab JSON once into a spec dict, stat each piece once, and cache the per-model material classification. At startup, instantiate one hidden instance per distinct prefab with its override textures and the factor-lit/object/uv shaders, run prepare_scene(gsg), then destroy it orphan-free. Longer term, instance a flattened or copied template NodePath, and spread construction-stage swaps across frames.
   - why: Smooths the neutral-building spawn and stage-swap hitch, including the first-draw GLSL compile on the first inn or food stand.
   - files: game/graphics/ursina_prefabs.py, game/graphics/ursina_prewarm.py, game/graphics/prefab_texture_overrides.py, game/graphics/kenney_material.py
   - risk: Low. Render-only, so the digest is unaffected. Perf: more startup time, and it must hold the C1 orphan-free contract.
6. **Staged startup: loading overlay, incremental prewarm, GC after world build** [impact=medium effort=M owner=09]
   - what: Show a simple loading overlay or text right after Ursina(). Run the prefab prewarm in time-budgeted chunks per frame, or via Panda async loader callbacks. Force the first renderer.update (terrain and trees) inside the loading phase. Do gc.collect() plus gc.freeze() once at the end of loading instead of at frame 90.
   - why: The window stays responsive and the first seconds of play have no collect-everything hitch, which matters in the frozen exe where cold-disk loads are slower.
   - files: game/graphics/ursina_app.py, game/graphics/ursina_app_frame.py, game/graphics/ursina_prefabs.py
   - risk: Low. Presentation-only, no digest exposure. Do not change the dt-clamp.
7. **Frozen exe perf gate plus spec hygiene** [impact=medium effort=M owner=12]
   - what: Extend test_frozen_exe.py to launch the exe with KINGDOM_URSINA_FPS_PROBE=1, KINGDOM_URSINA_HERO_FPS_PROBE_COUNT=20 and AUTO_EXIT_SEC, parse the [fps-probe] line from stdout, and assert avg fps and p10 against thresholds. In the spec: exclude 'Kenny raw downloads (for exact paths)', set upx=False, use console=False for release or disable QuickEdit, and drop or relocate the unused models_compressed bundle. Update the packaging guide Known Issue.
   - why: Gives a real answer on whether heroes still skip in the .exe, and shrinks the 14k-file tree that slows first-touch loads and AV scans.
   - files: tools/test_frozen_exe.py, kingdom_sim.spec, tools/build_executable.py, .cursor/plans/packaging_guide_pyinstaller.md
   - risk: Low. Tooling only, no digest exposure. Needs a frozen build rerun on the GPU box.
8. **Make frame pacing deterministic on Windows (hypothesis test)** [impact=low effort=S owner=10]
   - what: Call winmm.timeBeginPeriod(1) via ctypes at app start (and timeEndPeriod on exit), A/B-tested with [frameavg] and [slowframe] under the light early-game scene. Separately, delete or repurpose the bam prewarm tool if the loader check confirms it is unused.
   - why: If clock-mode limited sleeps on the default 15.6ms timer, early-game frames at under 16.7ms quantize to uneven pacing that reads as skipping.
   - files: game/graphics/ursina_app.py, tools/prewarm_panda_bam_cache.py
   - risk: Low. Presentation-only, so no digest exposure. Unproven; measure before keeping.

**Quick wins:**
- Add 'cube' (and any other primitive) to the startup prewarm: a 3-line change that kills the first-bounty-flag stall.
- Wrap _resolve_prefab_path in a functools.lru_cache keyed on (bts, is_lair), with a cache-clear hook for tests.
- Add 'Kenny raw downloads (for exact paths)' to the PyInstaller datas exclusion: about 6.4k fewer files in the exe.
- Set upx=False in kingdom_sim.spec (faster launch, fewer AV scans), and consider console=False for release builds or disable QuickEdit.
- Cache the pygame.mixer.Sound for ambient_loop on AudioSystem so repeated interior toggles stop reloading 40MB.

**Open questions:**
- Does ursina 8.3.0 ever read the .bam files from tools/prewarm_panda_bam_cache.py? Reading the code says no for dotted names. Panda's own loader may log the cache-miss noise instead. Verify with the Panda load log on a run.
- Does pygame's SDL_mixer decode the 96kHz/24-bit ambient_loop.wav at all, or is the exception swallowed silently in set_ambient (ambient.py:72-76)? That would mean no ambience plus wasted decode time.
- What is the real per-first-load cost of ursina's recursive glob inside the frozen KingdomSim\ tree on the build machine? I measured 381ms only on the dev repo.
- Is the frozen exe's hero skip/teleport still reproducible post-Mythos? It has not been re-measured since the 2026-05-12 guide.
- Do the empty Panda3D-1.10 and Panda3D-1.10.pz dirs in the repo root come from a model-cache-dir resolved relative to cwd? If so, a frozen exe launched from another cwd may be writing a cache somewhere unintended.



# ============ TRACK: CLIPPING ============


## [clip:buildings]

**Current state:** Sim footprints = Building.size tile rects. pathfinding.py builds a global blocked-tile set (cache keyed only on building count and constructed count) and runs 8-dir A* between tile centers. Heroes route to best_adjacent_tile (navigation.py:115) and "enter" by teleporting to building center: hero_rest.py:78/205 enter, :169 exit at center+TILE_SIZE. Inside heroes render as a depth-off sprite pinned on the building (instanced_unit_renderer.py:395-400). Direct-steer skips A* for hero >20 tiles, monster >12 tiles, and all peasants/builders. apply_entity_separation pushes units with no collision check. Placement only checks is_buildable plus building overlap, with no unit or slope check. Terrain heightmap is flattened and meshed once at init. Unit Y is a bilinear heightmap sample. WK150 audit: 13 curated shots, 12 on temple_fervus, which is non-placeable and has no prefab.

**Strengths (do not break):**
- Footprint blocking is tile-set based and shared by placement, A* and best_adjacent_tile, so the rules are consistent and cheap.
- Auto-spawned neutral buildings enforce a 1-tile gap and avoid sapling tiles; lairs spawn at free adjacent tiles.
- Hero routes use best_adjacent_tile, so heroes do not target the center for normal visits.
- Deterministic A* budget with deferred-return contract; do not break it.
- A single terrain_height module feeds units, buildings and props, with no per-system height divergence.
- WK150 tooling (candidates.csv with signed clearance, fixed poses) is a ready regression harness; build the fix tests on it.
- stuck_recovery exists with locked thresholds (2s).

**Issues:**
1. [HIGH] **Units pushed into 3-wide footprints are entombed forever** — Separation shoves units into footprints. From any tile whose 4 neighbours are all blocked (3x3 castle/temples/crypts, 3x4 temple), A* returns no path. stuck_recovery nudges only to free 4-neighbours, so it cannot extract them. The unit freezes inside the building. Measured: A* from the center of a 3x3 returns no path. WK150 cleric-04 went from +0.32 tiles at 42s to -1.279 at 45s, then held identical coordinates, and sat at -1.5 for 346 rows. warrior-03 sat at -1.083 for 120 rows. This is a soft-lock as well as a visual bug.
   - evidence: game/sim/separation.py:80-87; game/systems/pathfinding.py:182-185; ai/behaviors/stuck_recovery.py:131-161; docs/screenshots/wk150_unit_building_clipping_audit/candidates.csv (cleric-04, warrior-03 vs temple_fervus)
2. [HIGH] **Resting/shopping heroes are painted over the facade** — Inside heroes draw in a fixed bin 100 with depth test off, pinned at footprint center, so the sprite appears standing on the roof or wall. Peasants inside the castle are hidden instead, which is inconsistent. WK150 excluded inside heroes from candidates, so this visible effect was never audited. It likely explains many 'unit on guild roof' entries in the reaudit list. Guild rests last up to ~60s.
   - evidence: game/graphics/instanced_unit_renderer.py:395-400,899-945; game/graphics/ursina_entity_render_collab.py:157-167; instanced_unit_renderer.py:816 (peasant skip); tools/clipping_audit_scenario.py:409; .cursor/plans/wk150_unit_building_clipping_reaudit.md
3. [MEDIUM] **Exit/spawn points land inside or on footprint edges** — pop_out_of_building, guard spawn, quest-giver spawn and defend_* targets use center_x+TILE_SIZE. That is 0.5 tile inside for any 3-wide building (castle, temple, inn) and exactly on the edge for 2x2. The tax collector spawns at the castle center, and its own comment admits A* fails there, so it direct-steers out through the castle. Heroes pop out onto the wall with no door.
   - evidence: game/entities/hero_rest.py:169; game/entities/tax_collector.py:27,157-159; game/sim_engine.py:1457,1476; ai/behaviors/defense.py:147,192,306,384; game/entities/quest_giver.py:34
4. [MEDIUM] **Many movers go straight through buildings and forest** — Peasants and builders have no pathfinding and walk center-to-center. Heroes direct-steer when the target is over 20 tiles away or in black fog. Monsters direct-steer beyond 12 tiles. These legs cut through buildings and tree tiles; avoidance only starts near the goal. The 80-monster swarm approach and peasant traffic are the most visible cases.
   - evidence: game/entities/peasant.py:221; game/entities/builder_peasant.py:202,276,290,381; game/entities/hero.py:704-706; game/entities/enemy.py:551-553
5. [MEDIUM] **A* hugs walls and slips diagonally through corner gaps** — get_neighbors checks diagonals against terrain only, not building tiles, and path cost is uniform, so there is no wall clearance. Measured: a path squeezes between two corner-touching 2x2 buildings. Adjacent-tile centers are 0.5 tile from the wall, sprite half-width is 0.31, and prefabs are fit at inset 1.0 and 'read past the footprint'. Player placement allows touching buildings; auto-spawn enforces a 1-tile gap.
   - evidence: game/systems/pathfinding.py:72-79,187-191; game/graphics/ursina_prefabs.py:27; config.py:254-256; game/ui/building_menu.py:67-103; game/systems/neutral_buildings.py:62-85
6. [MEDIUM] **Player-placed buildings sit on scatter and slopes** — build_3d_terrain scatters grass, doodads and rocks once, skipping only tiles occupied at build time. The heightmap is flattened and meshed only at init. Every building the player places later has grass, bushes and rocks poking through it. Its Y is the center sample only, so on slopes the corners float or sink. Placement has no slope or unit check.
   - evidence: game/graphics/ursina_terrain_build.py:230,314-321,416,439; game/sim_engine.py:483-484; game/worldgen.py:282-302; game/graphics/ursina_building_sync.py:195; game/engine_facades/actions.py:202-241
7. [MEDIUM] **Heightmap rows are mirrored between authoring and render** — flatten_footprint, the castle plateau, water clamp and zone elevation index heightmap rows directly by sim row. The mesh and get_terrain_height place row 0 at the most-negative Z, which is sim row 250, so rows are flipped. Checked: tile row 3 of 20 samples heightmap row 33 of 40. Flattened plateaus and lake basins land at mirrored map positions, and buildings away from the center stand on unflattened ground. The castle only works by coincidence: its Y is compensated by the flip and its X is off by 1 tile. Visual impact not yet captured.
   - evidence: game/graphics/ursina_terrain_ground_mesh.py:150-154; game/graphics/terrain_height.py:81-82; game/graphics/ursina_coords.py:7; game/worldgen.py:199-203,272-277; game/graphics/terrain_height.py:200-232
8. [LOW] **Unit Y is a bilinear sample, not the mesh surface** — The ground mesh splits each half-tile cell on the i10-i01 diagonal, while get_terrain_height interpolates bilinearly, so feet can differ slightly on non-planar cells. Billboards are level quads anchored at the center sample, so on slopes the downhill bottom corner sinks into terrain, roughly 0.1-0.25 of a 0.62-unit sprite on steep flanks and none on the flat ~60-70% of the map.
   - evidence: game/graphics/ursina_terrain_ground_mesh.py:197-206; game/graphics/terrain_height.py:93-104; game/graphics/instanced_unit_renderer.py:93,756-757

**Recommendations:**
1. **Non-penetrating separation plus footprint eviction** [impact=high effort=M owner=03]
   - what: In separation.py, drop or slide any push whose destination tile is building-blocked or non-walkable, using the pathfinding blocked set. Add a deterministic evict_from_blocked_tiles pass every ~20 ticks that moves entities in blocked tiles (skip is_inside_building) to the nearest free tile center, with a row-major tie-break. Add the same eviction at place_building time.
   - why: Ends units standing inside castles and temples, and ends permanent hero soft-locks.
   - files: game/sim/separation.py, game/engine_facades/actions.py, game/sim_engine.py
   - risk: Digest: separation only differs when a push enters a blocked tile, so b73961 should hold; verify, and if it moves gate on enemies present. Eviction triggers only in invalid states. Perf: one set lookup per pushed entity.
2. **Hide inside heroes; add a door fade and occupancy cue** [impact=high effort=S owner=09]
   - what: Stop drawing the inside-hero billboard. Fade the sprite out over ~0.25s at its last outside position on entry and fade it in on exit. Show occupancy with a small pip or lit-window hint from the building DTO count. The HP bar and label are optional. Reverses the WK129 pin decision, so it needs PM sign-off.
   - why: Removes the 'hero standing on the roof' look for every rest, shop and drink visit.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/ursina_unit_sync.py, game/graphics/ursina_building_sync.py
   - risk: Render-only, no digest exposure. Perf: removes the inside geometry draw. Design reversal of WK129 needs PM approval.
3. **Render-space footprint push-out** [impact=high effort=M owner=09]
   - what: After interpolation in the instanced outside pass, if a unit's tile is in the occupied set, or it is within 0.3 tile of a footprint edge, lerp its visual position out to edge+0.35 tile. Skip units that are inside, and keep sim x/y untouched. Build the occupied set from building DTOs on change.
   - why: Hides footprint penetration, wall-hugging and edge spawn overlaps in one place, with no sim risk, while the sim fixes land.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/ursina_unit_sync.py
   - risk: Digest: none, presentation only. Perf: about 9 set lookups per unit at most; check FAST + zoomed-out + 80-monster stress against rule 11.
4. **Pathing quality and failure handling** [impact=high effort=M owner=05]
   - what: (a) If the goal tile is enclosed or start is blocked, retarget to the nearest free ring tile and return a path, instead of burning at least 800 expansions to return none. (b) Key the blocked cache on building id and rect. (c) Require both orthogonal neighbours to be building-free for diagonals. (d) Add a wall-clearance cost for tiles adjacent to footprints. Ship (a) and (b) first.
   - why: Heroes stop freezing on 3x3 targets, and units stop slicing corners and brushing walls.
   - files: game/systems/pathfinding.py, game/systems/navigation.py
   - risk: (a) and (b) change only currently failing paths. (c) and (d) move hero routes near the castle and guilds and likely shift the WK67 digest, so they need a Sovereign go-ahead or must be gated to non-hero entities first. A* budget stays 8000/tick.
5. **Path the civilians and fix spawn/exit points** [impact=medium effort=M owner=05]
   - what: Move peasants, builders, tax collector and guards onto advance_along_path_to with best_adjacent_tile targets. Spawn the tax collector, guards and quest giver on a free adjacent tile. For 3-wide buildings, make hero pop-out use the adjacent tile.
   - why: Workers stop walking through houses, and nobody emerges from inside the castle.
   - files: game/entities/peasant.py, game/entities/builder_peasant.py, game/entities/tax_collector.py, game/entities/hero_rest.py, game/sim_engine.py
   - risk: Digest: hero pop-out position change could move b73961, since cleric Cora's home temple is 3x4; leave hero pop-out to the render push-out unless the digest passes. Peasant and collector changes need a determinism_guard check. They add load to the 8-plan/tick A* budget.
6. **Unify the heightmap row convention with a test** [impact=medium effort=M owner=09]
   - what: Make the mesh and get_terrain_height index rows as sim rows: wz=-gz*dz, and gz_f=-world_z/world_h*(gh-1). Correct castle_hx/hz to the footprint center (+3). Add a headless test asserting that height variance under every building footprint is 0 and that water tiles sample at the water level, both in render space.
   - why: Building pads and lake basins appear where the buildings and water actually are.
   - files: game/graphics/ursina_terrain_ground_mesh.py, game/graphics/terrain_height.py, game/worldgen.py, tests/test_terrain_perf.py
   - risk: Digest: none, since the heightmap is not sim state (confirm it is not hashed). It shifts all terrain visually, so update the test_terrain_perf.py assumption and the dormant GeoMip path. Needs a live capture check.
7. **Ground runtime-placed buildings** [impact=medium effort=M owner=09]
   - what: On placement and on build complete: hide static grass, doodad, rock and path props under the footprint, using the existing per-tile registration in track_visibility_gated_terrain. Set building Y to the max of the corner samples and add a stone plinth down to the min sample. Optionally add a slope limit to can_place.
   - why: New buildings stop looking like they grew out of bushes or floated on hills. This is the core build loop.
   - files: game/graphics/ursina_terrain_build.py, game/graphics/ursina_terrain_fog_collab.py, game/graphics/ursina_building_sync.py, game/graphics/ursina_entity_render_collab.py
   - risk: Perf: props are batched into chunks, so per-prop hiding needs a cheap mechanism. This only hides props under footprints. Trees and grass stride are NOT touched. Slope limit is a gameplay change for 05/08. No digest exposure.
8. **Slope-aware unit grounding that matches the mesh** [impact=low effort=S owner=09]
   - what: Interpolate get_terrain_height on the same triangle split as the mesh (fx+fz<=1 uses plane h00,h10,h01). Precompute a per-cell 'max corner lift' grid at heightmap init and add half of it to unit Y, with O(1) lookup in the instanced loop.
   - why: Feet stay visible and planted on hills, with no half-buried billboards on slopes.
   - files: game/graphics/terrain_height.py, game/graphics/instanced_unit_renderer.py, game/graphics/ursina_unit_sync.py
   - risk: Perf: adds one grid lookup per unit in the hot loop, so verify with soak/bench per rule 11. No digest exposure.

**Quick wins:**
- Skip is_inside_building allies in _ally_needs_support (ai/behaviors/support.py:37-50). Clerics currently steer to an inside ally's x/y, which is the building center (:89). This is digest-safe, since the branch is already a no-op without wounded or fighting allies.
- Key _BLOCKED_CACHE on tuple((id, grid_x, grid_y, size, is_constructed)) instead of two counts (pathfinding.py:26-29). Reproduced: a 3x3 reused a stale 2x2 blocked set. invalidate_blocked_cache is never called anywhere.
- Map the 7 deity temples to temple_v1.json and the palace to castle_v1.json in _PREFAB_BUILDING_TYPE_TO_FILE (ursina_prefabs.py:29-40). This removes the flat billboard slab that produced 12 of 13 WK150 shots.
- In place_building (actions.py:202), after remove_trees_in_footprint, nudge any unit whose tile is in the new footprint to best_adjacent_tile. It is command-time, not in the tick, so it is digest-inert.
- Make find_path return [] immediately when the goal tile has all 4 neighbours blocked (before the A* loop). This saves at least 800 of the 8000 expansions per failed replan. Better: retarget to the ring tile as in rec 4.

**Open questions:**
- Why do fixture heroes crowd temple_fervus and the farms and houses? The ambient safe_rest and kingdom_roam candidate lists include deity temples. Is crowd density in the 30-hero fixture realistic for real play (about 5-12 heroes)?
- Are 3x3 lairs (skeleton_crypt, bandit_camp) and 3x3+ POIs actually reachable? quest.py:365 and poi_awareness.py:387 target the footprint center, and A* to an enclosed center returns no path. Check raid and visit completion telemetry.
- What are the real prefab mesh AABBs versus the sim footprint (eave overhang)? We need a glTF bounds tool before choosing _PREFAB_FIT_INSET or the push-out radius.
- Is the heightmap mirror visible as patchy lakes and bald plateaus? It needs a live capture on Jaimie's GPU box. Also confirm world.heightmap is not part of the QA digest.
- The audit captures show prefab towers and cylinders lying sideways (screenshots/clipping/1 and 2). Is that the audit camera or a prefab orientation bug?
- Does the digest hash hero x/y after pop_out_of_building? This decides whether sim-side exit-point fixes are digest-safe.


## [clip:depth]

**Current state:** World draw order is set by Panda bins. Terrain and trees use the default opaque bin (20), which writes depth. Default instanced units use ("transparent",1) with depth test on and depth write off (instanced_unit_renderer.py:386-388). Buildings, prefab pieces, props and billboard-mode buildings use Ursina render_queue=1, which is ("fixed",1) with depth write on (ursina_prefabs.py:315, ursina_entity_render_collab.py:219). Panda draws bin 30 (transparent) before bin 40 (fixed). Inside-building heroes use fixed,100 with depth off. HP bars, pooled name/gold labels and legacy overlays use fixed,110 with depth off (configure_ks_overlay, ursina_unit_overlays.py:21-72). The HUD is one pygame texture on camera.ui with depth off (ursina_app.py:240-255), painted in code order (hud.py:871-1174). Camera near/far are 0.1/10000 (ursina_app.py:221-222).

**Strengths (do not break):**
- Overlay bin contract (always_on_top, then depth off, then set_bin fixed 110 last) is documented and tested (tests/test_wk124_overlay_bin.py, test_mythos_instanced_overlays.py:241)
- Label pool is bounded, hysteretic and LOD-culled; collision reservation is allocation-light
- Instanced quads are consistently two-sided with an OmniBoundingVolume (C7 invariant); keep this
- HUD overlay depth off with multi-band dirty upload; do not add per-frame full uploads
- Fog is applied in the ground shader on the default heightmap path, so it does not constrain unit bin order
- KINGDOM_URSINA_DEBUG_STATUS is now opt-in, which removes the old duplicate status text

**Issues:**
1. [HIGH] **Default instanced units draw BEFORE buildings, so buildings paint over units that are in front of them** — Units sit in bin transparent (30) with depth write off. Buildings sit in bin fixed (40), drawn later, and depth-test only against terrain/trees, because units never wrote depth. Any building fragment therefore overwrites a unit pixel even when the unit is closer to the camera. Trees (opaque bin) occlude correctly, so occlusion is inconsistent. This is the likely mechanism behind 'buildings obscure units' and 'units clip under roofs'. The bin split is derived from the code; I could not render it.
   - evidence: instanced_unit_renderer.py:386-388; ursina_prefabs.py:315; ursina_entity_render_collab.py:219; ursina entity.py render_queue setter -> setBin('fixed'); .cursor/plans/current_build_evaluation_20261024.md:259 (EVAL-VIS-07); .cursor/plans/wk150_unit_building_clipping_reaudit.md (about 300 of 400 frames flagged); screenshots/clipping/3. Warrior buried in Fervus temple.png
2. [MEDIUM] **WK150 'P-class' clipping is probably mostly render order, not pathing** — The WK150 findings classify the temple_fervus cases as footprint penetration (P), and D (depth/order) was never promoted. temple_fervus is a flat billboard-mode building at fixed,1 with depth write off (apply_pixel_billboard_settings), drawn after the instanced hero. It overpaints heroes whether or not they are inside the footprint. Fixing pathing alone will not clear the screenshots.
   - evidence: wk150_unit_building_clipping_findings.md ('billboard render mode'; D never promoted); ursina_entity_render_collab.py:146-154; screenshots/clipping/11. Warrior standing on Fervus roof.png
3. [MEDIUM] **Overlapping units draw in buffer order, not depth order** — Outside instances are packed heroes, then enemies, then peasants, guards and tax collectors, with no sort. Depth write is off, so the last instance wins every overlap regardless of distance. In a swarm, a peasant behind a hero draws over the hero, and enemies stack in spawn order.
   - evidence: instanced_unit_renderer.py:387; loops at ~L722-875 (hero_dtos, enemy_dtos, peasant_dtos, guards, tax collectors)
4. [MEDIUM] **Spherical billboard tilt lifts feet and breaks anchor-based occlusion** — Quads are centered at terrain_y + scale/2 and tilted to face the camera (camUp), not vertical. With a pitched camera the feet float above the ground anchor, and in low/top views the sprite straddles the anchor. Sprites visibly overlap building edges even when the anchor is legal. Depth is the tilted plane's, not the feet's, so any depth-tested occlusion (trees now, buildings after a fix) clips tops and bottoms.
   - evidence: instanced_unit_shader.py (camUp offset); instanced_unit_renderer.py:~755 (wy = terrain_y + HERO_SCALE*0.5); wk150 reaudit 'low'/'overview_top' frames
5. [MEDIUM] **HP bars and labels bleed through geometry, leaving ghost HP bars and names** — All labels and HP bars use depth test off at fixed,110. A unit hidden behind a building still shows its floating name, $gold and HP bar. In live_aldric_pinned.png, 'Brock/Nova/Roland' and $146/$147 sit over the castle roof with no visible sprite. This was done on purpose for tax-gold $N (WK124), but it was applied to every unit.
   - evidence: ursina_unit_overlays.py:39-72; instanced_unit_renderer.py:414-416; instanced_unit_labels.py:164-167; .cursor/plans/evidence/evaluation_20261024/live_aldric_pinned.png (about x940-1030, y600-660)
6. [MEDIUM] **Label LOD/ranking lets enemies outrank heroes, so heroes lose names mid-melee** — Sort key is (selected, kind priority, distance) with enemy=0 and hero=1. Enemy names reserve screen rects first, and a hero whose name collides is skipped with `continue`, which also skips its gold label. The player's heroes lose their names exactly in crowded combat. Overlap rejection also ignores sprites and HP bars. The collision logic is uncommitted (file shows M in git status).
   - evidence: instanced_unit_labels.py:250-263, 303-304, 205-219; live_combat_labels.png (stacked 'Nova / Aldric Brock / $76(+1)$102(+14)')
7. [LOW] **Top-center HUD toasts collide and are drawn under the speed/command bars** — The wave toast sits at y=top+8 and the POI toasts at y=top+16, both centered. The wave toast is drawn after the POI toasts (hud.py:1081-1084), so it covers POI toast #1. The non-bounty placing banner is centered on the command bar and sits at bottom.y-h-6, which overlaps the speed bar (x=screen_w-308..-108, y=bottom.y-54) at roughly 1024-1280 wide. The speed bar is drawn later and covers it. Only the bounty branch was fixed.
   - evidence: hud_toasts.py:84 vs :197; hud.py:1043-1051 vs hud.py:1097; hud_layout.py:127-132
8. [LOW] **Depth precision: near=0.1 / far=10000 with sub-centimeter decal offsets** — A 24-bit depth buffer at this near/far ratio resolves only about d^2/1.7e6 world units at distance d. That is about 0.013 at d=150 and 0.054 at d=300. Water quads sit only +0.005 above the water level. Path-stone models are placed exactly at terrain height. Zoomed-out views are at risk of shimmer or z-fighting. No capture evidence, so unconfirmed.
   - evidence: ursina_app.py:221-222; ursina_terrain_build.py:~277-312

**Recommendations:**
1. **Move outside units after buildings in bin order, depth-tested** [impact=high effort=S owner=09]
   - what: Change the outside geom to set_bin('fixed', ~50), depth_test True, depth_write False, behind an env knob (e.g. KINGDOM_UNIT_BIN_AFTER_BUILDINGS, default on after a PM capture). Keep inside=100, projectiles=2, labels and bars=110. Add a bin-order test like test_wk124_overlay_bin.
   - why: Heroes in front of buildings stop disappearing and the clipping screenshots clear. It also gives one consistent occlusion model with trees.
   - files: game/graphics/instanced_unit_renderer.py, tests/test_wk124_overlay_bin.py
   - risk: Render-only; digest and determinism untouched. Verify live at FAST + zoomed out + 80 monsters per fps-guardrails. Cost should be negligible.
2. **Anchor-depth billboard shader plus back-to-front instance order** [impact=high effort=M owner=09]
   - what: In instanced_unit_shader, take clip-space z from the feet anchor (instancePos - camUp*0.5*scaleY) for the whole quad, so occlusion follows the ground point and tilt no longer clips tops or bottoms. Optionally sort outside instances by camera-forward distance, which needs a cheap numpy argsort in the pack path. Apply the same to the legacy path where feasible.
   - why: Units sort by where they stand, as in Majesty or Age. Overlapping units and building edges look correct from every camera angle.
   - files: game/graphics/instanced_unit_shader.py, game/graphics/instanced_unit_renderer.py, game/graphics/ursina_sprite_unlit_shader.py
   - risk: Hot-loop sort needs Agent 10 measurement at the 80-swarm and FAST speed. No digest exposure.
3. **Ghost silhouette for occluded units, and depth-test their bars and labels** [impact=high effort=M owner=09]
   - what: Add a second instanced draw (or shader pass) with DepthTestAttrib M_greater at about 0.35 alpha and a tint, so occluded units show as a faint silhouette. Then depth-test bars and labels against buildings, keeping a no-depth exception for the selected hero and tax-gold $N.
   - why: The player can still follow a hero behind the castle, but ghost HP bars and names vanish. Fights stay readable without sprites poking through walls.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/instanced_hp_bar_shader.py, game/graphics/ursina_unit_overlays.py, game/graphics/instanced_unit_labels.py
   - risk: One extra instanced draw call. Check GPU time at the swarm with Agent 10. Render-only.
4. **Re-rank labels: selected, then heroes, then bosses, then other enemies; nudge instead of dropping** [impact=medium effort=S owner=09]
   - what: Heroes get priority 0, bosses 1, ordinary enemies 2, workers 3. When a rect collides, try stacking up by one label-height up to N times before rejecting. Reserve each unit's HP bar rect before names. Keep the pool cap and per-frame cost bounded.
   - why: Your heroes keep readable names in melee. Enemy tags yield to the heroes the player cares about.
   - files: game/graphics/instanced_unit_labels.py, tests/test_mythos_instanced_overlays.py
   - risk: Low. Stay inside the existing bounded loop; no per-frame allocation growth.
5. **Re-test WK150 clipping with render-order fixes in place, before touching pathing** [impact=medium effort=M owner=11]
   - what: After the bin fix, rerun the WK150 capture harness on the same seed and compare against the 13 confirmed frames and the 400-frame re-audit. Split results into pure render-order frames and true footprint penetration. Only the residual goes to pathing, and temple_fervus gets a real prefab instead of a flat sprite.
   - why: Avoids spending a gameplay sprint on a bug that is actually draw order.
   - files: tools/, docs/screenshots/wk150_unit_building_clipping_audit/
   - risk: Harness only; none.
6. **Unify top-strip toast layout** [impact=low effort=S owner=08]
   - what: Stack the wave toast and POI toasts in one vertical queue (wave first, POI toasts below). Clamp the non-bounty placing banner away from speed_rect, as the bounty branch already does. Keep draw order: toasts last, then modals.
   - why: No toast covers another, and the speed bar never hides placement instructions at 1024-1280 wide.
   - files: game/ui/hud_toasts.py, game/ui/hud.py, game/ui/hud_layout.py
   - risk: Low. Stay inside the existing HUD dirty-band upload.
7. **Raise camera near plane and enlarge decal offsets** [impact=low effort=S owner=09]
   - what: Measure the minimum camera distance first. If it is above about 3 units, set clip_plane_near to 0.5-1.0 and far to about 3000. Raise the water quad offset from 0.005 to at least 0.03. Add a small depth offset to path stones. Check with a zoomed-out capture.
   - why: About 10x more depth precision at zoom-out removes shimmer risk on water and paths.
   - files: game/graphics/ursina_app.py, game/graphics/ursina_terrain_build.py
   - risk: Near-plane change can clip close geometry. Verify at max zoom-in. Render-only.
8. **Add a bin-order regression test for the world pass** [impact=medium effort=S owner=11]
   - what: Assert: terrain opaque; buildings fixed,1; units fixed,N>1 with depth test; inside=100; bars and labels=110. A fake-NodePath test is enough for headless CI. Add a PM live-capture scenario with a hero between the camera and a tall building.
   - why: The ordering contract is now only half-tested (overlays only). This stops silent regressions.
   - files: tests/test_wk124_overlay_bin.py, tools/
   - risk: None.

**Quick wins:**
- Rank hero above enemy in instanced_unit_labels.py:255 (priority = 0 if kind == 'hero').
- Offset the wave toast below POI toasts: hud_toasts.py:84 uses by = top + 8 and :197 starts POI toasts at top + 16. Use a shared y cursor.
- Apply the bounty banner's speed_rect clamp (hud.py:1047-1049) to the building-placement banner (hud.py:1043).
- Water quad offset 0.005 to 0.03 at ursina_terrain_build.py:~299.
- Add an env knob for the unit bin (default current) so the PM can A/B capture the fix with run_ursina_capture_once.py before flipping the default.

**Open questions:**
- Does a hero standing in front of a tall building really disappear in the live default (instanced) build? The bin-order reasoning is from code and Panda defaults (transparent 30 < fixed 40), not a render. Test with a hero between camera and the castle; the main session can run tools/run_ursina_capture_once.py.
- The 2026-10-24 screenshots show a large ghost status line and a black rectangle behind the top bar. Code now gates the Text behind KINGDOM_URSINA_DEBUG_STATUS (ursina_renderer.py:313-322). Is it fixed in a fresh capture?
- live_aldric_pinned.png appears to show the left hero card header inset about 8px while the watch card and minimap are flush at x=0, and the hero card Chat button is clipped by the watch card (live_controls_prices_overlap.png). Layout rects are aligned (hud_left_layout.py: x=0, w=246), so the inset likely comes from the panel's internal padding. Needs a fresh 1920 capture.
- What is the typical in-game camera pitch and minimum distance? Needed to size the tilt/feet-lift problem and to pick a safe near plane.
- Should units behind buildings be visible as a ghost, or hidden entirely? This is a design call (Majesty-style readability against a cleaner look).


## [clip:pathing]

**Current state:** Single 8-neighbour A* in game/systems/pathfinding.py (Manhattan heuristic, heapq on (f,node), tile-centre waypoints, no smoothing). Buildings enter only as a cached blocked-tile set; world.is_walkable covers terrain and grown trees only. navigation.py adds a deterministic per-tick budget (8 plans / 8k expansions), a deferred-None contract, tile-keyed chase goals with commit windows, and follow_path with a 10px Manhattan arrive radius. Heroes (hero.py:682-756) A* only within 20 tiles and direct-steer beyond that. Enemies direct-steer beyond 12 tiles (enemy.py:551). Peasants never path (peasant.py:221). Guards, tax collectors and kiters have their own inline replan blocks. Stuck recovery (ai/behaviors/stuck_recovery.py) covers heroes only: 2s no-progress, then repath, nudge, patrol, idle. There is no unit-unit separation anywhere in game/. WK150 confirmed 13 hero-in-footprint clips and 400-frame re-audit listed about 350 more, and it changed no code.

**Strengths (do not break):**
- PathfindingBudget is deterministic (expansion-based, not wall-clock) with a clear deferred-None contract (navigation.py:37-100,161-184).
- Tile-quantized chase goals plus commit windows already tamed replan bursts (navigation.py:273-307).
- Hero replans are staggered by a crc32(hero_id) offset (hero.py:723-728); this is determinism-safe and should be kept.
- Stuck state is exposed to the UI and QA contract (hero_memory.get_stuck_snapshot, hero_panel STUCK line).
- Heap tie-break by (f,(x,y)) is already deterministic, so any rewrite must keep a stable tie-break.

**Issues:**
1. [HIGH] **Units are placed or parked inside building footprints** — Heroes exit at center+1 tile and enter at exact center. Defend, retreat and peasant goals are building centres. A 3x3 temple centre is 1.5 tiles inside its edge, which matches the WK150 clip anchors (cleric 1.5, warrior 1.08). This is the main visible clipping source, and it is positional, not render depth.
   - evidence: game/entities/hero_rest.py:169-170,205-206; ai/behaviors/defense.py:147,192,306,384,397; ai/behaviors/recovery.py:46; game/entities/peasant.py:187-210,225-229; .cursor/plans/wk150_unit_building_clipping_findings.md shots 2-13
2. [HIGH] **A* cannot start inside a footprint or reach an interior goal; heroes freeze on []** — Blocked neighbours are skipped with no start exemption (a goal-only exception exists), so a hero standing on an interior tile gets [] and an interior goal is unreachable. Hero code assigns [] to path, follow_path no-ops, and there is no direct-steer fallback for [] (only for None). The hero stands still until the 2s stuck timer fires. Nudge also fails because all 4 neighbours are blocked.
   - evidence: game/systems/pathfinding.py:184-185; game/entities/hero.py:733-754; ai/behaviors/stuck_recovery.py:131-161
3. [HIGH] **No smoothing, an inadmissible heuristic, a start-tile backtrack and corner-cutting** — Manhattan h with diagonal moves overestimates and gives staircase paths. path[0] is the start tile, so every replan drags the unit back to its tile centre first (visible swim/jitter at the 150-500ms enemy replans). The diagonal test checks only world.is_walkable on the orthogonals, not building tiles, so paths slice building corners (edge and corner clipping).
   - evidence: pathfinding.py:56-58,72-79,169-174; navigation.py:230-241,289-307
4. [HIGH] **No unit-unit separation; everyone converges on one tile** — best_adjacent_tile picks the single Euclid-closest perimeter tile, so every hero or monster targeting a building takes the same door tile. With no separation or slots, an 80-monster swarm and hero packs collapse to a single stack. This reads as a pileup and hides combat. The perimeter ring also ignores path reachability.
   - evidence: game/systems/navigation.py:115-158; game/entities/enemy.py:519-534; grep for separation/crowd in game/entities,systems,sim returns no matches
5. [MEDIUM] **Long-range direct steering ignores terrain, buildings, trees and monster camps** — Heroes beyond 20 tiles, and black-fog goals beyond 12 tiles, walk a straight line through water, forest, buildings and lairs, then switch to A* inside 20 tiles (visible kink). Enemies do the same beyond 12 tiles. Nothing in ai/ carries a threat or avoidance cost, so heroes beeline through monster camps toward flags or bounties and land in a flank fight. The unit also teleports across blocked tiles, so it can end up inside obstacles.
   - evidence: game/entities/hero.py:693-706; game/entities/enemy.py:551-554; grep danger/avoid_lair in ai/ finds no pathing use
6. [MEDIUM] **Search failure semantics are poor and A* churn is uneven** — On hitting max_expansions (dist*12, floor 800, which is tight in dense forest or around lakes) find_path returns [] with no partial path. Guards re-run A* every tick on failure (no _next_replan_ms throttle, no fallback), use pixel-keyed goals, and burn the 8k budget. Kiting enemies key the goal on int(kite_x), which changes every tick, so they replan every tick. A failed enemy search falls to a straight line through obstacles.
   - evidence: pathfinding.py:112-115,163-165; guard.py:167-181; enemy.py:775-785; navigation.py:304-314
7. [MEDIUM] **Cache and blocked-set hygiene is a determinism and staleness hazard** — _PATH_CACHE is module-global, keyed only by (start,goal), and never cleared at engine init, so in-process multi-world runs can reuse paths from a different world. A cached path is reused while valid even when a shorter route has opened. The blocked cache key (len, constructed-count) collides when one building dies and another is placed between calls. invalidate_blocked_cache has no callers. The goal adjuster takes the first walkable tile in dx order (upper-left bias), not the nearest, and ignores building tiles.
   - evidence: pathfinding.py:10-53,117-148; grep _PATH_CACHE/invalidate_blocked shows only definitions
8. [MEDIUM] **Stuck recovery is narrow and inconsistent with the pathfinder** — It covers heroes only; enemies, peasants, guards and tax collectors have no detection. The nudge builds its own blocked rule (skips unconstructed non-castle sites, which A* does block), so the two disagree. The attempt key is only target class and type, and the 3 attempts are spent without verifying that movement resumed. After 'fallback_idle' the hero drops its target silently, which looks like random wandering.
   - evidence: ai/behaviors/stuck_recovery.py:20-28,100-116,131-161; game/systems/pathfinding.py:34-44

**Recommendations:**
1. **Exit and park units outside footprints** [impact=high effort=S owner=05]
   - what: Place pop-out and enter-briefly positions on the best_adjacent_tile centre (stable tie-break by tile coords). Retreat, defend and peasant-work goals use an adjacent tile instead of a building centre. Peasants work from the perimeter. Hero inside-building state is unchanged.
   - why: Removes the dominant hero-on-temple/farm clip family and workers standing in construction sites.
   - files: game/entities/hero_rest.py, ai/behaviors/defense.py, ai/behaviors/recovery.py, game/entities/peasant.py
   - risk: Digest: hero positions after any building exit or retreat. Gate by confirming the 300-tick scenario has no pop-out or retreat (no enemies, so likely inert), and run the digest check. Low determinism risk.
2. **Footprint-aware A* endpoints** [impact=high effort=M owner=05]
   - what: Allow find_path to leave a start tile that sits in blocked space (BFS to the nearest free perimeter tile, ordered by (dist,x,y)). Remap an interior goal to the nearest reachable perimeter tile. Hero: on [] fall back to a short direct-steer or wall-slide for N ms instead of a frozen no-op.
   - why: Kills the dead-stand-in-temple freeze and the 2s stuck wait.
   - files: game/systems/pathfinding.py, game/entities/hero.py, game/systems/navigation.py
   - risk: Only changes cases that currently return []. Likely digest-inert, but verify with the digest and a subprocess multi-seed soak with SIM_SEED.
3. **Octile heuristic plus line-of-sight string-pulling** [impact=high effort=M owner=05]
   - what: Switch to an octile heuristic with a deterministic tie-break (counter in the heap key). Drop the start-tile waypoint. Do a grid-LOS shortcut pass that uses supercover and treats blocked buildings and trees as obstacles, so corner cuts are impossible. Fix get_neighbors diagonals to test blocked building tiles. Cap pull length for perf. Ship for enemies, guards and tax collectors first (digest has no enemies), then heroes.
   - why: Straight natural movement, no zigzag staircase, no jitter at replans, no building-corner clipping.
   - files: game/systems/pathfinding.py, game/systems/navigation.py
   - risk: Hero path shapes change and may move the 300-tick digest if it hashes positions. Gate hero smoothing behind a flag until Sovereign signs off on a re-baseline. LOS adds CPU; run the 2x/zoomed-out/80-monster soak against the 44-49 FPS baseline.
4. **Deterministic local separation and approach slots** [impact=high effort=L owner=05]
   - what: Give each attacker of a building or target a slot index, from a stable id hash, over the perimeter tiles that best_adjacent_tile already enumerates. Add a spatial-hash soft separation step after movement, applied to monsters and to heroes in combat, iterating by sorted entity id. Keep the radius small and cap the cost per tick.
   - why: Swarms and hero packs spread into a readable ring instead of stacking on one pixel, which is the biggest drama and readability gain.
   - files: game/systems/navigation.py, game/entities/enemy.py, game/sim_engine.py
   - risk: Perf: O(n) hash on 80+ units, so profile per .cursor/rules/11. Digest: gate separation to combat and enemy presence so the no-enemy scenario is inert. Sort by id to stay deterministic.
5. **Replace long-range straight lines with a coarse route plus a danger cost** [impact=medium effort=L owner=05]
   - what: Add a chunked coarse grid (about 8x8 tiles) with blocked flags, updated on building and tree-growth change. Run cheap coarse A* beyond the 20-tile hero and 12-tile enemy thresholds, and refine with fine A* inside the window. Add an additive tile cost near known lairs for non-combat hero travel, so heroes route around camps unless the target is that lair.
   - why: No walking through lakes, forest and lairs, plus smarter and more dramatic hero journeys.
   - files: game/systems/pathfinding.py, game/systems/navigation.py, game/entities/hero.py, game/entities/enemy.py
   - risk: Perf: the coarse grid is cheap, but check the budget and invalidation rate. Digest-inert (no lairs, no long hops in the scenario). Use only deterministic costs with no RNG.
6. **Search failure handling and replan throttles** [impact=medium effort=S owner=05]
   - what: On the expansion cap return the best-so-far partial path toward the node with the lowest h. Add _next_replan_ms throttles and a tile-keyed goal for guard.py. Tile-key the kite goal and gate it on the kite commit window. Count cap hits and failures separately in perf_stats.
   - why: Fewer frozen units, smoother retreats and kites, and less wasted A* budget during swarms.
   - files: game/systems/pathfinding.py, game/entities/guard.py, game/entities/enemy.py, game/systems/perf_stats.py
   - risk: Low digest risk (changes only failure and enemy paths). Net perf positive.
7. **Cache and blocked-set hygiene** [impact=medium effort=M owner=03]
   - what: Add a nav_version counter incremented on building add, remove or constructed-change and on tree-growth threshold crossing, owned by the sim. Key the blocked set and path cache on it. Clear both at engine init. Make the goal adjuster ring-ordered nearest-first, preferring unblocked tiles. Wire or remove invalidate_blocked_cache.
   - why: Removes cross-run non-determinism and stale-path bugs, and makes obstacle updates after building placement immediate.
   - files: game/systems/pathfinding.py, game/sim_engine.py
   - risk: Low. It strengthens determinism, but verify with a subprocess multi-seed run. A cache miss can change timing, so check budget and perf.
8. **Pathing and clipping QA gate plus telemetry** [impact=medium effort=M owner=11]
   - what: Reuse the WK150 ground_anchor_signed_clearance metric in a headless soak that asserts no hero or peasant ground anchor stays inside a footprint for more than N seconds outside intended-inside state. Add counters for A* failures, cap hits and stuck episodes per entity class, with subprocess multi-seed runs.
   - why: Regression-proofs every fix above with a pass/fail number instead of screenshot eyeballing.
   - files: tools/qa_smoke.py, tools/clipping_audit_scenario.py, game/systems/perf_stats.py
   - risk: None to the sim. Test-only.

**Quick wins:**
- hero_rest.pop_out_of_building: set x,y to the centre of best_adjacent_tile instead of center_x+TILE_SIZE (hero_rest.py:169-170).
- In follow_path or find_path, drop path[0] (the start tile) when the unit is already within half a tile of path[1].
- guard.py: add the _next_replan_ms throttle and key on the goal tile; fall back to move_towards when the path is [].
- enemy.py kite: key the goal on the tile and replan only after _kite_commit_until_ms (enemy.py:775).
- Call a path/blocked cache clear in engine/sim init and delete the (len, constructed-count) key collision (pathfinding.py:26-31).

**Open questions:**
- What is the real failure and cap-hit rate in dense forest? perf_stats.pathfinding.failures exists, but I found no recorded numbers.
- Does the 300-tick digest hash hero positions or only AI decisions? This decides whether hero path smoothing needs a re-baseline.
- Which branch actually puts the cleric at the exact temple centre (1.5 tiles inside): enter_building_briefly, an idle-at-home state, or direct steering? Not traced.
- Do heroes repeatedly retreat to the castle centre, where A* returns [] and they freeze? This depends on arrival thresholds in the arrival handlers, which I did not read.
- Are GeoMip/instanced renderer anchors offset from the sim position? That would change clip severity independent of pathing (wk150 had no collision diagnosis).


## [clip:units]

**Current state:** wk150 (evidence-only; no fixes shipped) audited hero-vs-building only: 60 buildings, 30 heroes, enemies/peasants/guards deliberately removed (tools/clipping_audit_scenario.py:274-276,285). It confirmed 13/400 shots, all class P, 12 at temple_fervus plus one farm (shot 260, 0.2085 tile in); the re-audit lists ~330 frames of sprite/building overlap. Unit-unit overlap was never measured. The only unit separation is game/sim/separation.py, called at sim_engine.py:1281 before combat. It uses a uniform 16px (0.5 tile) radius for every class, a 32px grid, and a linear push capped at 120*dt per call. It runs every 2nd tick with undoubled dt, which gives about 60px/s effective. It skips only is_inside_building. It has no building awareness and ignores exactly coincident pairs (d2>1e-12). Units render in one instanced buffer with depth_write off (instanced_unit_renderer.py:386-388), packed in order heroes, enemies, peasants, guards, tax collector. Hero quad is 0.93 tile, enemy 0.75 tile and up to 1.5 tile for bosses, versus the 0.5-tile push radius. Melee stop distances are enemy 1.2 tile (enemy.py:227) and hero 1.5 tile (hero.py:150).

**Issues:**
1. [HIGH] **Unit-unit paint order is buffer order, not depth** — The outside unit geom has depth_write(False) in one instanced draw with no per-frame sort. Overlapping sprites paint in pack order: an enemy always covers a hero, and peasants and guards cover both, even when the hero is nearer the camera. In every scrum the sandwich order is arbitrary. Static reading only; not yet seen in a capture.
   - evidence: game/graphics/instanced_unit_renderer.py:386-388 (depth_write False, bin transparent); pack order :732 heroes, :775 enemies, :813 peasants, :837 guards, :859 tax collector; shader discards a<0.08 at instanced_unit_shader.py:73; no sort anywhere in the file
2. [HIGH] **Separation radius is smaller than the sprites and identical for all classes** — min_dist is 16px (0.5 tile) for everyone. Hero quads are 0.93 tile, enemies 0.75, bosses up to 1.5 (dragon 2.0x), guards 0.75 x 1.05. Resting neighbours can overlap about 40-50%. A boss sprite engulfs heroes at melee range (hero stands at 1.2-1.5 tiles from the centre, boss half-width is 0.75).
   - evidence: game/sim/separation.py:29; instanced_unit_renderer.py:93-94,103-108,113-116; enemy.py:227; hero.py:150
3. [HIGH] **Exactly coincident units never separate** — Pairs with d2<=1e-12 are skipped (no tie-break direction). Heroes exiting one building are all placed at the identical point center+1 tile, guards spawn at center+TS the same way. Same-class heroes share speed and path, so a convoy leaving together stays one stacked sprite. The poi spawn path jitters (sim_engine.py:386), but the exits do not.
   - evidence: game/sim/separation.py:75; game/entities/hero_rest.py:169-170; game/sim_engine.py:1457,1476
4. [HIGH] **Exit and route fallbacks put units inside 3-wide footprints (plausible driver of the wk150 temple P findings)** — pop_out places the hero at centre+1 tile. For 3-wide buildings (castle, inn 3x2, temple 3x4, temple_* 3x3, palace) that is 0.5 tile inside the footprint. route_to_building falls back to the building centre when best_adjacent_tile returns None (a dense town with 1-tile gaps, as in the audit). The wk150 cleric anchors read exactly 1.5 tiles inside temple_fervus (3x3), which is its centre. Unproven causal link.
   - evidence: hero_rest.py:169-170; content/buildings.py:144,153,156-162,179; ai/behaviors/movement.py:50-53; navigation.py:146-147; wk150_unit_building_clipping_findings.md shots 299,319,339
5. [MEDIUM] **Separation is blind to buildings** — Pushes write ent.x/y directly with no walkability check. Units get shoved into footprints, crops and tower bases, and A* then starts from a blocked tile. The shot-260 farm penetration of 0.2085 tile is the size of one capped step (6px = 0.19 tile at dt=0.05). Unproven.
   - evidence: game/sim/separation.py:86-87; findings.md shot 260
6. [MEDIUM] **Melee scrums form lopsided arcs** — Attackers stop at the first point inside range along their approach line, and best_adjacent_tile gives every requester the closest free perimeter tile with no occupancy or slotting. Units approaching from one side stack in one arc at the same radius, held apart only by the 0.5-tile push, so sprites overlap in the swarm.
   - evidence: enemy.py:536-546; hero.py:150; navigation.py:149-158; ai/behaviors/movement.py:142-159 (arrival at 1.5 tile)
7. [MEDIUM] **Separation is weak and leaky at scale** — It runs every 2nd tick with undoubled dt and is clamped to max_step=120*dt. Corrections are about 60px/s, half hero speed, and shrink under multi-neighbour sums in the 80-monster swarm. Peasants hidden in the castle (is_inside_castle) are not skipped, only is_inside_building, so they keep repelling units near the castle centre. In-place sequential updates also bias by list order.
   - evidence: separation.py:22-25,31,44,80-87; peasant.py:59,226; engine step :1281
8. [MEDIUM] **No instrument or test sees unit-unit overlap** — The wk150 fixture removes enemies, peasants and guards, and candidate telemetry is hero vs building only. The only separation test checks delegation, not behaviour. Headless agents cannot judge overlap from PNGs, so a numeric metric is the only regression guard.
   - evidence: tools/clipping_audit_scenario.py:274-276,285; tests/test_wk69_simengine_extraction.py:199-206; tools/capture_clipping_audit.py:285 (dense_heroes focus only)

**Recommendations:**
1. **Depth-correct unit-on-unit compositing** [impact=high effort=S owner=09]
   - what: Set depth_write(True) on the outside instanced unit geom (alpha-test already discards a<0.08 in the shader) so overlaps resolve per pixel by camera depth. Keep HP bars and the inside pass as they are. Fallback if fringes show: sort the pack loop by camera depth far to near (about 150 elements). Verify the projectile quads in the same buffer.
   - why: Scrums read correctly: the nearer fighter is drawn in front instead of whichever class packs last.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/instanced_unit_shader.py
   - risk: RENDER-ONLY. Zero sim or digest exposure. Perf: depth-write is negligible; a CPU sort would add per-frame cost, so measure at 2x speed, zoomed out, 80 monsters. Needs a live capture by Jaimie (headless cannot verify).
2. **Separation v2: per-class radii, deterministic tie-break, closed loop** [impact=high effort=M owner=03]
   - what: Radius table by class from sprite half-widths: hero 15px, enemy 12px, boss up to 24px, worker 8px. Pair distance is ri+rj, tuned so overlap is at most 25%. For d2<=1e-12 use a hashed angle (crc32 of the entity_id pair) instead of skipping. Skip is_inside_castle peasants. Run every tick, or at 2*dt with the cap scaled. Use a double-buffered displacement accumulator to remove list-order bias. Keep the grid.
   - why: Convoys unstack, scrums fan out, and bosses stop swallowing heroes.
   - files: game/sim/separation.py, config.py
   - risk: SIM-AFFECTING (positions). Digest gating: the 300-tick scenario has three heroes at distinct guilds and no enemies, so radius growth for enemy/boss pairs and hero-in-combat pairs is inert. Keep the hero-hero radius at 16px unless a hero is FIGHTING. The tie-break fires only when positions are bit-identical. Run the b73961 digest, test_wk69 and a subprocess SIM_SEED matrix. Per-tick cost is bounded by the grid; measure at the swarm.
3. **Building-aware separation (reject pushes into blocked tiles)** [impact=high effort=S owner=03]
   - what: After computing dx_sum and dy_sum, test the destination tile against the blocked cache (_rebuild_blocked_cache / world.is_walkable). On a block, drop that axis component, or push along the footprint tangent. Never push an entity out of a blocked tile into another one.
   - why: Closes the farm and temple penetration route that separation itself opens, and removes the P-class source created by crowds.
   - files: game/sim/separation.py, game/systems/navigation.py
   - risk: SIM-AFFECTING but inert in the digest scenario (no overlapping pairs). Cost is one set lookup per pushed entity, only for pairs already overlapping. Reuse the cached blocked set; do not rebuild per call. Do not touch Building.is_damaged.
4. **Hashed exit and spawn slots outside the footprint** [impact=high effort=S owner=05]
   - what: Replace the centre+TS point in pop_out_of_building and the guard spawns with a perimeter-ring slot. Angle = crc32(hero_id) plus a per-building exit counter, radius = half footprint + 0.6 tile, snapped to a free walkable tile (use best_adjacent_tile). Fall back to centre+TS only for 1x1 and 2x2 buildings.
   - why: No more stacked or buried exits at castle, inn and temples. Heroes visibly stream out around the door.
   - files: game/entities/hero_rest.py, game/sim_engine.py
   - risk: SIM-AFFECTING (post-exit position, so downstream pathing). Gate: apply only when the legacy point is inside the footprint (width>=3). 2x2 guild exits stay byte-identical. Verify that the digest scenario does not pop out of 3-wide buildings in 300 ticks (run b73961). Use crc32, never hash() or random.
5. **Kill the 'walk to building centre' fallback** [impact=medium effort=M owner=06]
   - what: When best_adjacent_tile returns None, widen the ring (2 tiles), then fall back to the nearest walkable tile to the building edge. Never set target_position to the centre of a solid footprint. Same fix for the enemy approach fallback (enemy.py:529). Add a per-hero hashed choice among the free perimeter tiles, not 'closest to me', but only when 2+ heroes target the same building within 3 tiles (crowd).
   - why: Heroes stop trying to enter solid temples and farms, and crowds spread around a door instead of piling on one tile.
   - files: ai/behaviors/movement.py, game/systems/navigation.py, game/entities/enemy.py
   - risk: SIM-AFFECTING. Gate: the fallback only triggers when the ring is fully blocked, and the crowd rule needs 2+ concurrent targeters. Both are inert in the digest scenario (verify with the b73961 test, test_wk85/wk74). Perf: at most one extra ring scan on rare paths.
6. **Melee ring slotting for scrums** [impact=high effort=M owner=05]
   - what: On first engagement, assign each attacker a hashed slot angle (crc32(attacker_id) blended with its approach bearing) on a ring of radius 0.9*attack_range around the target. Move toward that slot point, then attack once inside range. Applies to enemy-vs-hero, enemy-vs-guard and hero-vs-enemy (not ranged). Cap slots with the local neighbour count to avoid long detours.
   - why: Swarms wrap around targets in a readable ring, so a hero visibly fights a crowd rather than one stacked blob.
   - files: game/entities/enemy.py, ai/behaviors/combat.py, game/sim/separation.py
   - risk: SIM-AFFECTING (combat travel, about 0.1-0.5 tile). Digest: inert, because the scenario has no enemies, and the hero-vs-enemy path is gated on a living enemy target. Needs a balance soak via subprocess SIM_SEED with several seeds (determinism pitfall in the brief). Pathing budget: no extra A*, since the slot is just another goal point.
7. **Unit-unit overlap metrics and a regression test** [impact=high effort=M owner=11]
   - what: Extend candidates.csv with unit-unit rows (pair distance / sum of visual radii, coincident count, max cluster size). Add a headless sim-only tool and test: spawn 6 heroes exiting the castle plus 40 goblins surrounding one hero, then assert no coincident pairs, an overlap fraction under a threshold, and no unit in a blocked tile. Run it per seed in a subprocess. Include enemies/peasants/guards in an optional wk150 fixture mode.
   - why: Makes the fixes provable without a GPU and stops the issue silently returning.
   - files: tools/clipping_audit_scenario.py, tools/capture_clipping_audit.py, tests/
   - risk: low (tools and tests only). No determinism exposure: read-only on the sim, seeds are set via env in subprocesses.
8. **Optional render-only density spread (after the sim fixes)** [impact=medium effort=M owner=09]
   - what: In the instanced pack loop, offset a unit's sprite by a hashed 0 to 0.2 tile along the camera-right axis. Apply it only when the unit's 0.5-tile cell holds 3+ units, and ease the offset in and out over about 0.3s. Leave picking and labels on the sim position, or offset them identically.
   - why: A cheap visual de-clump for transient stacks, without touching the sim.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/ursina_pick.py
   - risk: RENDER-ONLY, no digest exposure. Perf: a hash grid over about 150 units per frame, so measure the swarm at 2x speed. Do not reduce tree or grass density. Offsets can push a sprite visually into a building, so cap the offset near footprints. Needs a live capture.

**Quick wins:**
- Skip is_inside_castle peasants in game/sim/separation.py:44 (one condition; hidden peasants stop repelling units at the castle).
- Add a deterministic tie-break for d2<=1e-12 at separation.py:75 (hashed angle from the list index or entity_id). Three lines, and the d2 test is cheap.
- Move the separation constants (16.0, 250.0, 120.0*dt) into config/hero_guardrails_tunables so a soak can tune them without edits.
- Add a per-class min_dist multiplier for boss-sized enemies (reuse enemy_billboard_scale thresholds) as a stopgap for boss engulfing.
- Log the pop-out position vs the footprint at hero_rest.py:169 behind a debug env, to confirm or refute the temple P-finding hypothesis from existing wk150 telemetry.

**Open questions:**
- Is the wk150 temple_fervus P cluster produced by the pop_out centre+TS placement, by the route_to_building centre fallback, or by something else? The 1.5-tile anchor equals the 3x3 centre, but the warrior's 1.08 tile does not. The wk150 telemetry rows (candidates.csv) could separate these by state and time.
- How opaque is the sprite within the 0.93-tile hero quad (actual body width)? This sets the right radius for separation v2 and needs a pixel measure of the atlas frames.
- Do heroes or peasants actually pop out of a 3-wide building within the 300 ticks of the b73961 digest? This gates how safe the exit-slot change is, and only a digest run answers it.
- Does enabling depth_write on the unit geom cause fringe or halo artefacts against the HP-bar/label passes or buildings? The shader is a hard cutout at 0.08 alpha, so it should be fine, but it cannot be checked headless.



# ============ TRACK: GAMEPLAY ============


## [play:agency]

**Current state:** Player verbs today (all paths read): (1) build 11 placeable types, hotkeys 1-9/T/U, via catalog/hotkey (game/content/buildings.py:118-178); all unlocked from t=0, BUILDING_PREREQUISITES={'temple':[]}, no count caps (config.py:235-240). (2) Hire H/button: first constructed guild, flat $100 (actions.py:129-190). (3) Explore bounty B/button: $25 (Shift $60, Ctrl $150), always BountyType.EXPLORE (actions.py:293). (4) Go-To flag N, $10, within 5 tiles of own building (actions.py:305). (5) Herald's Post quest modal: raid_lair/slay/find_poi/explore_far + 3 story chains, 3 reward tiers, one open quest per post. (6) Blacksmith research (2 x $200), demolish, enter building, P potion on selected hero, I inventory (view), pin/recall hero, LLM chat, speed tiers, camera. (7) Console cheats /gold /heal /kill. No sovereign powers, no tax lever, no upgrades. WK151 plans one decree (Chart the Wilds), default-off, 5 gated steps, paused pending hardware swap.

**Strengths (do not break):**
- Indirect-control contract is clean: right-click is an explicit no-op (mouse.py), all verbs are incentives/placements; hero AI keeps survival priority.
- Herald's Post quest flow (rich targets, escrowed rewards, story chains) is a genuinely meaningful verb with real consequences.
- Typed-bounty backend (attack_lair/defend_building) is already built end-to-end: Bounty.is_valid/get_goal_position, score_bounty, LAIR_CLEARED claim hook (sim_engine.py:~1551), hero_panel + ui_icons rendering, tests/test_bounty.py.
- Go-To flag ($10, tiered attraction radii) is a cheap, readable nudge; bounty commitment windows (WK144) stop hero thrash.
- Player-action code paths are structurally absent from the 300-tick digest scenario, so new player-only verbs are digest-safe by construction.
- WK151 plan has strong guardrails (flag, no LLM, priority ordering, paired A/B, human gate).

**Issues:**
1. [HIGH] **Attack/Defend flags exist in the sim but the player cannot place them** — place_bounty hard-codes EXPLORE; attack_lair/defend_building are only emitted by the one-time 90s starter nudge. The core Majesty verb (point heroes at a specific lair/threatened building) is missing, so lair-hunting depends on explore flags into risk-penalized ground or paying for Herald quests.
   - evidence: game/engine_facades/actions.py:293; game/sim/early_pacing.py (only attack_lair producer); game/systems/bounty.py:130-150; ai/behaviors/bounty_pursuit.py:175-272 (scoring supports types)
2. [HIGH] **Verb set does not grow: no progression after minute 2** — All 11 buildings are available at t=0 with 2100 starting gold and no prerequisites/caps, so build-order choice front-loads into the first 2 minutes, then collapses to waiting. Palace (3 upgrade levels, +peasants/collectors/guards) and 7 temple variants are fully coded but unplaceable/unreachable; marketplace potion research is dead because potions_researched=True at construction. Only blacksmith weapon/armor research (2x$200, global once) remains.
   - evidence: config.py:238-240; game/content/buildings.py:155-165,171 (temple_* and palace not placeable); game/entities/buildings/economic.py:37,56-66; game/entities/buildings/special.py:22-72
3. [HIGH] **Estimated meaningful-choice cadence is front-loaded then thin** — Minute 0-2: ~10-15 choices (placements, hires). Minute 5: ~1/min (next guild/inn spot, a $25 flag, react to wave). Minute 15: ~0.5-1/min (herald quest, flag), gold has few sinks (guild cap 8 x 5 classes is the only large sink). Minute 30: effectively spectating with gold accumulating. Estimate from system inventory, not telemetry.
   - evidence: config.py:25,262,407; verb inventory above; game/systems/quest.py:200-212 (one open quest per giver)
4. [MEDIUM] **No player verb during the stress moment (swarm/boss)** — When 80-monster waves, Warchief or Ashwing arrive, the player's only levers are slow ones (build, $25 flag, quest needing a Herald NPC to be approached). No panic-button/short-cooldown action; the most dramatic minutes are passive.
   - evidence: config.py:294 (MAX_ALIVE_ENEMIES 80), wk137/wk143 plans: 'player funds/posts opportunities'; game/input/keyboard.py (no emergency verb)
5. [MEDIUM] **WK151 first decree is low-drama and heavily gated** — Chart the Wilds only nudges ambient wilderness_explore/poi_scout scores; 'Heroes responding: N' may legitimately be 0 and effect is invisible to the player. Five gated steps (hermetic tests, presubmit, baselines, mockup, A/B) precede any player-visible value; Defend the Realm/Prosperity are explicitly out of scope.
   - evidence: .cursor/plans/wk151_royal_decrees_readiness_mvp.plan.md (Scope boundaries, Step 3 copy 'Heroes responding: N')
6. [MEDIUM] **Hire button silently picks the first guild, then says 'Guild is full'** — try_hire_hero picks the first constructed hirable guild in list order; if that guild is full it aborts with 'Guild is full!' even when other guilds have slots. With 4-5 guild types H becomes unreliable and the player has no class choice unless they select a guild first (tooltip says select, code does not enforce).
   - evidence: game/engine_facades/actions.py:140-160
7. [LOW] **Discoverability/UI drift for existing verbs** — Bounty button always arms the $25 tier; $60/$150 reachable only via Shift/Ctrl+B. Build tooltip still lists deleted hotkeys G,E,V,Y,O,F,I,R (I is now Inventory). F3 help omits 9 Herald's Post, N Go-To, I inventory, Enter console, Tab. Higher-value verbs are hidden.
   - evidence: game/ui/command_bar.py:55; game/ui/hud.py:689-706; game/input/placement.py:70-83
8. [LOW] **No economy dials: tax rate, shop prices, hero wages are constants** — TAX_RATE fixed 25%, no player lever to trade income vs hero happiness/gold, a core Majesty feel-good decision loop and mid-game gold-shaping verb.
   - evidence: config.py:408; game/systems/economy.py:62-72

**Recommendations:**
1. **Single best new verb: click-to-target Slay and Defend flags** [impact=high effort=S owner=05]
   - what: In bounty-armed placement, if the click lands on a discovered lair, place BountyType.ATTACK_LAIR with target=lair at LAIR_BOUNTY_COST scaled by lair tier; if on a threatened own building, place DEFEND_BUILDING. Show matching ghost cursor and reward-tier picker (Low/Med/High) on the Bounty button. Reuses existing scoring, claim hook, panel icons.
   - why: Restores the genre's core 'point heroes at that lair' decision; gives the player a readable, dramatic lever every few minutes with near-zero new AI.
   - files: game/engine_facades/actions.py, game/systems/bounty.py, game/input/mouse.py, game/input/placement.py, game/ui/command_bar.py
   - risk: Player-only path, absent from the WK67 digest scenario. MUST change Bounty.is_valid defend branch (bounty.py:144) to is_under_attack/building_threatened() only, never is_damaged (sticky-true pitfall). No perf exposure.
2. **Make Hire choose a guild with free slots and expose class choice** [impact=medium effort=S owner=03]
   - what: try_hire_hero: if selected guild is full or none selected, iterate hirable guilds to the first with can_hire(); only error if all are full. Optionally per-class Hire sub-buttons from Castle panel. Fix 'Guild is full' false negatives.
   - why: Removes a daily frustration; hiring becomes a trustworthy, readable choice.
   - files: game/engine_facades/actions.py, game/ui/command_bar.py
   - risk: low (player-only; hero spawn RNG unchanged)
3. **Rework WK151: ship a crisis decree first, defer Chart the Wilds** [impact=high effort=M owner=05]
   - what: Keep the flag/guardrail/priority architecture but make decree #1 'Call to Arms' (active only when enemies near castle/home or building_threatened; raises defend scoring, never retargets, never overrides survival/commitments). Chart the Wilds becomes decree #2. Skip decorative infra steps that do not gate decree #1 (move presubmit tooling to a parallel track).
   - why: Gives the player an on-demand, visible, dramatic verb during waves and bosses instead of an ambient nudge whose responder count can be 0.
   - files: .cursor/plans/wk151_royal_decrees_readiness_mvp.plan.md, game/sim/ai_view.py, ai/behaviors/defense.py
   - risk: Digest-safe by design: the decree is inert with no enemies and flag-off (WK67 scenario has no enemies; gate on combat state like WK124). Use building_threatened()/is_under_attack, not is_damaged. Needs paired A/B per plan Step 5.
4. **Unlock ladder via Castle upgrades (revive Palace content)** [impact=high effort=M owner=05]
   - what: Add 'Upgrade Castle' on the Castle panel using the coded Palace tiers ($500/$1000): tier gates guild count, Herald Posts, trading post, guardhouse, temple variants, and decree slots; tier also raises peasants/collectors/guards. Reuse Palace.upgrade() logic; hide unlocked-later items in the catalog with 'Requires Castle Lv2' text.
   - why: Restores a mid-game gold sink and a reason to look at the Castle at minute 10-30; stretches build-order choices across the session.
   - files: game/entities/buildings/castle.py, game/entities/buildings/special.py, config.py, game/ui/build_catalog_panel.py, game/ui/building_panel.py
   - risk: Gating buildings changes opening build flow; WK67 digest scenario uses fixed spawn so is unaffected; needs early-game balance check (wk137 wave at 30s). Use subprocess multi-seed A/B per harness rules.
5. **Make guilds upgradeable (Majesty-style) as hero-quality sink** [impact=medium effort=M owner=05]
   - what: Per-guild upgrade tier ($250/$500): raises hero level cap/starting stats or unlocks class skills for new recruits; research buttons live in the guild panel next to Hire. Replace dead marketplace potion research with a Marketplace stock tier unlock.
   - why: Gives every guild a reason to be revisited at minute 15+ and a meaningful where-to-invest-gold choice.
   - files: game/entities/buildings/hiring_mixin.py, game/entities/buildings/guilds.py, game/entities/buildings/economic.py, game/ui/building_panel.py
   - risk: Hero stat changes touch combat/balance; gate to new hires only so existing digest heroes (Aldous/Brina/Cora, hired pre-upgrade) are byte-identical.
6. **Tax-rate lever (Low/Normal/High)** [impact=medium effort=M owner=05]
   - what: Castle-panel 3-state tax setting scaling TAX_RATE for new hero gold; high tax reduces hero shopping/quest acceptance scores slightly, low tax boosts them. Single sim-owned setting, surfaced in top bar.
   - why: A recurring risk/reward dial that creates a decision every few minutes with no micromanagement.
   - files: config.py, game/systems/economy.py, game/ui/building_panel.py
   - risk: Default stays Normal = current 0.25, so digest unchanged; AI score modifier only when non-default.
7. **Discoverability pass: reward tiers, help text, stale tooltips** [impact=medium effort=S owner=08]
   - what: Add Low/Med/High cycle on the Bounty button (click again or mouse wheel); update F3 help to list 9 Herald's Post, N Go-To, I inventory, Enter console, Tab; fix Build tooltip hotkeys; first-time hints for Herald's Post at ~3 min.
   - why: Players currently cannot find their strongest verbs without reading code or keys.
   - files: game/ui/command_bar.py, game/ui/hud.py, game/input/placement.py
   - risk: low (UI text/input; screenshot loop required)
8. **Add a short-cooldown 'Hero Blessing' as phase-2 decree** [impact=medium effort=L owner=05]
   - what: After Call to Arms, add a gold-priced radius blessing (castle or flag location) giving heroes in radius temporary regen/damage reduction for ~20 sim-seconds with 2-minute cooldown; influences nothing about targeting.
   - why: A clutch, visible, spend-gold-to-turn-the-fight moment during swarms; stays indirect because heroes still decide where to fight.
   - files: game/systems/buffs.py, game/sim_engine.py, game/graphics/vfx.py
   - risk: Combat modifier must be inert when never cast (digest safe); VFX must respect the 44-49 FPS baseline at 2x/zoomed-out/80 monsters, so use a single ring decal plus existing aura sprites, no per-hero particle systems.

**Quick wins:**
- Fix try_hire_hero to fall through to the next guild with free slots instead of aborting on the first full one (actions.py:140-160).
- Update command_bar.py:55 tooltip and hud.py F3 help list (add 9 Herald's Post, N Go-To, I Inventory; remove G,E,V,Y,O,F,I,R).
- Let the Bounty button cycle Low/Med/High reward tiers (mouse path to $60/$150).
- Remove or mark dead UI/content: marketplace potion research button path, unplaceable temple_* and palace entries, so playtest notes stop counting them as verbs.
- Show a one-time toast at ~3:00 pointing to Herald's Post when player has >=300 gold unspent and no post.

**Open questions:**
- Is LLM hero chat a live verb under the default provider/--no-llm path, or dead for most players? (needs runtime check)
- How do the 25/60/150 explore-flag tiers actually compare against ambient daily_life scores in practice? score_bounty gives sqrt(reward)/(1+d^1.1) minus risk, but real hero response rates need the wk151 probe telemetry.
- Does the early-pacing starter lair bounty at 90s already teach players the attack flag, and does it suppress their own first flag?
- Is 'one open quest per Herald's Post' intentional throttling or an accident that makes quests feel scarce at minute 15+?
- Do any prefab/UI assets already exist for castle upgrade or guild upgrade buttons (affects effort for owner 15/08)?


## [play:audio]

**Current state:** Pygame mixer (init 22050Hz, 512 buf, default 8 channels, never raised) driven by AudioSystem facade (game/audio/audio_system.py) subscribed to EventBus "*" (engine.py:229). AUDIO_EVENT_MAP (contract.py:15-49) maps 16 event types to 1 flat sample each; per-key global cooldowns (contract.py:53); fog UNSEEN gate only. Enemy-type grunts/death/ambient (enemy_sounds.py) layer on hero_attack/enemy_killed, capped at 4, distance-attenuated from 2D camera. Ambient: one 70s Freesound loop (96kHz/24bit WAV, 40MB), started engine.py:253 but music slider defaults 0.0 (audio_system.py:42, CHANGELOG:157) so it is muted. No music, no stingers beyond dragon. All assets CC0, documented in assets/ATTRIBUTION.md:191-250. 32 sfx oggs present. Audio is non-authoritative; wall-clock cooldowns are OK because it never touches the sim/digest.

**Issues:**
1. [HIGH] **UI click/confirm never fire in real play** — ui_click/ui_confirm are mapped and have ogg files, but nothing in game/ emits those events or calls play_sfx for them; only tests emit them. Only ui_error (actions.py:57-290) and poi_discovered are triggered. Every button, menu and panel is silent; build-placement confirm gets only building_place.
   - evidence: grep ui_click: only game/audio/contract.py, tests/test_wk129_audio_frame_path.py:105, tests/test_wk79_audio_split.py:131. No emitter in game/ui, game/input or game/graphics
2. [HIGH] **Ambient bed is muted by default, and there is no music** — _music_volume=0.0 so ambient_loop plays at 0.4*0.8*0 = 0. The loop was muted as a lag-sprint side change, and the slider is not persisted. A new player hears only sparse one-shots and no atmosphere. There are no music tracks or states (day/night, wave, boss), so the 'Majesty feel' has no score.
   - evidence: game/audio/audio_system.py:42; mixer_volume.py:24; CHANGELOG.md:157-158; assets/audio/ambient has only ambient_loop.wav
3. [HIGH] **Major gameplay moments are silent** — Events emitted by the sim with no AUDIO_EVENT_MAP entry: wave_incoming / wave_cleared (the 30s warband), hero_level_up, quest_completed and quest_chain_*, boss_defeated, castle_destroyed (game over), hero_heal, elite_spawned, hero_entered_building and non_dragon boss encounters (Warchief etc. are explicitly returned silent at audio_system.py:197-203). Hero death has no event at all. Enemy melee hits on heroes and buildings produce no sound; only hero_attack does. Gold and tax pickup have no sound.
   - evidence: contract.py:15-49; events.py:11-58; wave_events.py:230,249,281; hero.py:585; quest.py:406; combat.py:367; boss_encounter.py:311; audio_system.py:197-203
4. [HIGH] **Repetition fatigue and swarm mush** — Every event plays the same sample, with no pitch or volume jitter and no variants. In an 80-monster fight, melee_hit (100ms cd) plus the enemy grunt repeat 10x/s. The grunts are only dispatched after the global cooldown passes, so they are tied to the same gate. Per-sound volume is 1.0 for everything, so there is no relative mix. 8 channels with ambient taking 1 means sound.play() silently drops bursts instead of prioritising kills, boss cues and stingers.
   - evidence: audio_system.py:209-237; contract.py:53-73; sfx_cache.py:84-86 (set_volume on a shared Sound object); no set_num_channels anywhere
5. [MEDIUM] **Missing and duplicated assets** — poi_discovered.ogg is mapped (contract.py:41) and played by hud_toasts.py:126 but the file does not exist, so it is silent (TODO at sfx_cache.py:29). lair_cleared.ogg and purchase.ogg are byte-identical (md5 b1f1e047...). All 7 interior ambient tracks are missing, so entering a building cuts the outdoor loop to silence and restarts it on exit. building_under_attack_rumble.ogg is also missing.
   - evidence: assets/audio/sfx listing; ambient.py:55-62,102,111; EVENT_CONTRACT.md:74-89
6. [MEDIUM] **Ambient loop is oversized and badly specced** — A 96kHz/24-bit stereo 70s WAV (40MB) is loaded uncompressed by pygame.mixer.Sound, and again on every interior exit (stop_interior_ambient calls set_ambient, which re-reads it and restarts it from 0). The mixer runs at 22050Hz so everything is downsampled, which dulls ogg SFX high-end. set_ambient does a synchronous 40MB read on the main thread, a likely hitch.
   - evidence: assets/audio/ambient/ambient_loop.wav (wave header: 96000Hz, 3 bytes, 69.8s); audio_system.py:59; ambient.py:64-71,111
7. [MEDIUM] **Spatial and priority model is thin** — World SFX have no distance attenuation or panning; only enemy grunts attenuate, from the stale 2D camera_x/y. The code itself notes that camera diverges from the Ursina 3D camera (audio_system.py:119-121), so grunt distance is likely wrong in the live renderer. Zoomed out, every global SFX plays at full volume wherever it happened. There is no ducking: a boss roar or stinger does not lower the ambient or combat bed.
   - evidence: audio_system.py:112-159,222-237; enemy_sounds.py:139-152; engine.py:870
8. [LOW] **Settings not persisted and Music slider conflates ambient/music** — The Music slider only scales the single ambient loop, defaults to 0, and resets on restart. EVENT_CONTRACT.md:213 still documents a default of 1.0, so docs and code conflict.
   - evidence: audio_system.py:41-43; EVENT_CONTRACT.md:208-232; pause_menu.py:211-241

**Recommendations:**
1. **Wire UI click/confirm SFX** [impact=high effort=S owner=08]
   - what: Call play_sfx('ui_click') / 'ui_confirm' from the central UI click dispatch in the Ursina and pygame input paths (menu buttons, panel buttons, build-catalog pick, hire/buy confirm). Reuse the existing 100/150ms cooldowns.
   - why: Instant tactile polish; the UI currently feels dead.
   - files: game/ui/ui_actions.py, game/ui/pause_menu.py, game/input/mouse.py, game/ui/build_catalog_panel.py
   - risk: low (presentation only; no sim, digest or perf exposure)
2. **Turn on a quiet ambient bed by default and fix the loop** [impact=high effort=M owner=14]
   - what: Set default _music_volume to ~0.5 (ambient base 0.25-0.3). Re-encode ambient_loop to 44.1kHz 16-bit ogg (~1MB), loop-trim, and load it once. Keep the outdoor Sound cached and pause/resume it for interiors instead of re-reading. Add interior beds (inn, market, forge, temple) as short CC0 loops. Persist slider values in a small settings json.
   - why: Gives the world constant life under the 44-49 FPS budget; fixes the load hitch and the silent interiors.
   - files: game/audio/audio_system.py, game/audio/ambient.py, game/audio/mixer_volume.py, assets/audio/ambient/, assets/ATTRIBUTION.md
   - risk: low; one-time decode cost and memory drop. Reload hitch removed.
3. **Event-coverage pass: wave horn, level-up, quest, boss and game-over stingers** [impact=high effort=M owner=14]
   - what: Add AUDIO_EVENT_MAP entries and CC0 samples for wave_incoming (war horn), wave_cleared (fanfare), hero_level_up, quest_completed, boss_defeated, castle_destroyed, hero_heal, and a generic boss_encounter_started for non-dragon bosses (Warchief). Add hero_died: sim emits a presentation-only event, with no state change. Add enemy melee-hit-on-hero/building sounds.
   - why: Makes waves, bosses and victories legible and dramatic by ear; the best impact per sound added.
   - files: game/audio/contract.py, game/audio/audio_system.py, game/events.py, game/entities/hero.py, game/systems/wave_events.py, assets/audio/sfx/
   - risk: Adding new events in sim code (hero_died) must be non-state-mutating and emitted after existing logic. Verify the WK67 digest stays byte-identical (no enemies in that scenario, so it should be inert).
4. **Variation, priority and channel budget** [impact=high effort=M owner=14]
   - what: Per-key variants (2-4 files, random.choice via a presentation-local RNG) plus pitch-like volume jitter of +/-10%. pygame.mixer.set_num_channels(24) with reserved channels (0 ambient, 1-2 priority for boss/stinger/UI). Give per-key base volumes (melee 0.6, UI 0.5, boss 1.0). Decouple enemy grunt dispatch from the melee_hit cooldown and add a per-type grunt cooldown (~400ms). Duck ambient -6dB for ~1.5s on stingers.
   - why: Removes the 80-monster mush and repeating-clink fatigue; boss and wave cues always cut through.
   - files: game/audio/audio_system.py, game/audio/sfx_cache.py, game/audio/contract.py, game/audio/enemy_sounds.py
   - risk: low. Use an audio-local random.Random (never the sim RNG). No sim or digest touch. CPU cost small at 24 channels.
5. **Fix asset gaps: poi_discovered, rumble, lair/purchase dupes, interior beds** [impact=medium effort=S owner=14]
   - what: Author poi_discovered.ogg (rising chime) and building_under_attack_rumble.ogg. Replace the purchase.ogg duplicate with a coin clink (CC0 Kenney/OGA). Add the missing interior ambient oggs. Update ATTRIBUTION.md, then run validate_assets.
   - why: Closes the silent POI toast and the lair-vs-purchase sound confusion.
   - files: assets/audio/sfx/, assets/audio/ambient/, assets/ATTRIBUTION.md, tools/validate_assets.py
   - risk: low (assets/manifest only)
6. **Mixer config: 44.1kHz init and loudness normalisation** [impact=medium effort=S owner=14]
   - what: pygame.mixer.init(frequency=44100, buffer=1024) (a slightly larger buffer stops crackle under load). Normalise all sfx to about -16 LUFS and trim peaks via a tools script. Update EVENT_CONTRACT.md defaults (music default, cooldown table) to match code.
   - why: Brighter SFX, a consistent mix, and a doc/code match.
   - files: game/audio/audio_system.py, tools/, game/audio/EVENT_CONTRACT.md
   - risk: low. A tiny CPU cost for 44.1k mixing; confirm via the FPS soak.
7. **Fix distance/pan model for the Ursina camera** [impact=medium effort=M owner=14]
   - what: Feed set_listener_view the actual 3D camera focus (ground-plane x,y) from the Ursina app, apply distance attenuation to all world SFX (not just enemies) with a zoom-scaled falloff, and add simple L/R pan via Channel.set_volume(l,r).
   - why: Fights sound located and zoom-aware instead of global; supports readable off-screen events.
   - files: game/audio/audio_system.py, game/audio/enemy_sounds.py, game/engine.py, game/graphics/ursina_app.py
   - risk: Touches game/graphics and engine wiring (Agent 09/03 consult). Presentation-only; avoid per-frame allocation in the swarm path.
8. **Dynamic music layer (calm / wave / boss) with crossfade** [impact=medium effort=L owner=14]
   - what: Add 3 CC0 looped tracks driven by wave_incoming, boss_encounter_started and wave_cleared, with 2-3s crossfades through Channel volumes. Retain the Music slider as true music and add a separate Ambient slider.
   - why: A Majesty-style emotional arc; waves and bosses feel dramatic.
   - files: game/audio/, assets/audio/music/, game/ui/pause_menu.py, assets/ATTRIBUTION.md
   - risk: Streaming via pygame.mixer.music avoids memory bloat. Presentation-only; no digest exposure.

**Quick wins:**
- Wire ui_click/ui_confirm calls on button handlers (assets and cooldowns already exist).
- Change _music_volume default from 0.0 to about 0.5 in game/audio/audio_system.py:42 (pure config; ambient plays at 0.4 base).
- pygame.mixer.init frequency 22050 -> 44100 and add set_num_channels(16-24) at audio_system.py:59.
- Add +/-8% random per-play volume jitter in sfx_cache.play_sfx and drop enemy-grunt dispatch to its own ~400ms cooldown.
- Fix the interior ambient restart: re-use the cached ambient Sound in stop_interior_ambient instead of re-reading the 40MB WAV.


## [play:combat]

**Current state:** Hero attacks: CombatSystem._run_combat (game/systems/combat.py:125-254) picks the nearest living enemy in range, deals flat hero.attack (compute_attack_damage hook at :177-181 is unimplemented on real Hero; only a stub at tests/conftest.py:69), 1000ms cooldown for every class (hero.py:141). Enemy attacks are instant inside Enemy.update/do_attack (enemy.py:539-543, 584): uniform 1500ms cadence (enemy.py:226), attack_cooldown starts at 0, damage = scale_monster_damage(atk) (7/5, enemy.py:32-44) minus flat hero defense, min 1 (hero.py:539). Level-1 numbers (HP60/ATK10/DEF5): goblin 40HP, hit 20-5=15 -> hero needs 4 swings (~3s), takes 30-45. Wolf 30HP hit 8-5=3; spider 18HP hit 1; skeleton 55HP (6 swings, ~5s) hit 8; bandit 42HP hit 8; Warchief 60HP hit 16 (kills L1 in 4 hits/6s). Solo boss fights are lethal: Demon (500HP) takes 28 swings (~28s) vs 33 dmg/1.5s; Dragon hits 46 vs L5 140HP. Retreat moment at <50% HP (decision_moments.py:22), potion at <60% instantly +50 (combat.py ai:26). Deaths: enemies culled same tick (sim_engine.py:1327); dead heroes dropped from render DTOs (:1063). Only scripted boss abilities telegraph (bosses.py:66,165; boss_encounter.py:839-861). WK67 digest scenario has NO enemies, so any change reachable only via enemy.update/do_attack/Hero.take_damage/CombatSystem is structurally inert there.

**Strengths (do not break):**
- Boss telegraph/resolve pipeline already exists (BOSS_ABILITY_TELEGRAPHED, telegraph_ms, Fire Breath 1400ms) - the pattern to generalize to normal monsters (boss_encounter.py:839-861, bosses.py:162-169)
- Hero death has narrative consequence layers: boss kill memory, Black Banner revenge, capture/rescue (hero.py:791-923, boss_encounter.py:464-520)
- monster damage scale is exact integer rational applied exactly once (enemy.py:32-44, 584) - clean seam for further combat modifiers
- Central damage seams: Enemy.take_damage, Hero.take_damage, CombatSystem compute_attack_damage hook, do_attack
- Gold split among attackers/nearby heroes and hero first-reach advantage (hero range 1.5 tiles vs melee enemy 1.2) give readable melee ordering
- Elite affix frenzy threshold (enemy.py:292-306) and cleric heal bolt VFX show state-driven combat beats work in this codebase
- DIGEST SAFETY: scenario has no enemies, so combat-path changes are structurally unreachable there

**Issues:**
1. [HIGH] **No telegraph: enemy hits land instantly, first strike on contact** — Enemy.update calls do_attack the frame dist<=attack_range with cooldown starting at 0; the 'attack' anim is queued in the same call as damage, so there is no wind-up frame. Every non-archer type shares 1500ms cadence, so wolf/goblin/skeleton/bandit swing identically. Fights read as HP-bar attrition, not exchanges.
   - evidence: game/entities/enemy.py:225-226, 539-543, 580-584; scripted-only telegraphs game/content/bosses.py:66,165
2. [HIGH] **Deaths have no weight: units vanish the tick they die** — Enemies are culled in the same tick as the kill; hero DTOs skip !is_alive; the 'dead' animation states exist but are unreachable. No HERO_DIED event/message/sound exists - a fallen hero is only surfaced via memorial card if pinned. Kills are 10 white particles then nothing.
   - evidence: game/sim_engine.py:1063,1299-1347; game/graphics/enemy_sprites.py:58; game/graphics/ursina_units_anim.py:80-96; game/events.py (no HERO_DIED); game/ui/hud.py:880-900; game/graphics/vfx.py:332-333,365-380
3. [HIGH] **Damage taken is invisible: no hit event for enemy->hero/guard/building** — Only hero attacks emit HERO_ATTACK (hit sparks, audio). Enemy do_attack emits nothing except ranged projectile visuals, so a hero being struck has no spark, grunt, or number; the player infers damage from the HP bar. No floating damage numbers anywhere.
   - evidence: game/entities/enemy.py:584-640; game/graphics/vfx.py:331-334; game/audio/audio_system.py:226-240; game/systems/combat.py:193-199
4. [MEDIUM] **Flat defense subtraction makes chaff harmless and swarms toothless** — max(1, atk-def): spider (6) does 1 to any hero, wolf (8) does 3 at L1 and 1 from L3 (def 7). Hero def grows +1/level so the 80-monster swarm of fast chaff only threatens peasants/buildings, while goblins/bandits/bosses stay lethal - an uneven threat curve and a cliff, not a gradient.
   - evidence: game/entities/hero.py:312,539; game/entities/enemy.py:105-114,87-95; config.py:263-265,297-299
5. [MEDIUM] **Zero variance, no crits, no class combat identity** — Hero damage is a deterministic flat number; every class swings at 1000ms for the same damage formula (wizard bolt = warrior sword, only range differs). No big-hit beats, no reason to cheer a swing; compute_attack_damage seam exists but is unimplemented on Hero.
   - evidence: game/systems/combat.py:175-182; game/entities/hero.py:141-150,288-299; tests/conftest.py:69
6. [MEDIUM] **Ranged damage resolves before the projectile is visible** — Hero ranger/wizard and Skeleton Archer apply damage instantly, then emit a visual-only projectile. Targets die and vanish before the arrow lands; archers' arrows fly at already-damaged/dead targets. Cause and effect are out of order.
   - evidence: game/systems/combat.py:182-222; game/entities/enemy.py:582-584 (comment: 'projectile event is visual only')
7. [MEDIUM] **Retreat/potion beats are cheap or futile** — Retreat fires at <50% HP (2 goblin hits from dead at L1) with a 4s consult cooldown; hero speed 120 < wolf 138 / spider 156, so fleeing just eats free hits. Potions heal 50 instantly in the AI tick with no cast time or cooldown (near full-heal at 60 max HP), so low-HP drama is erased. start_retreat does not clear hero.target and _hero_in_combat_state returns True for any live target, so a fleeing hero keeps swinging.
   - evidence: ai/decision_moments.py:22-23,215; ai/behaviors/combat.py:26-28; ai/behaviors/recovery.py:28-30; ai/behaviors/defense.py:389-397; game/systems/combat.py:62-63; config.py:266,299
8. [LOW] **Target selection has no focus-fire or aggro logic** — Heroes always hit the nearest in-range enemy (no finish-the-wounded preference). Enemies pick the nearest target once and only re-pick when it becomes invalid; the 'retarget the attacker' rule applies only to building-chewers, so a goblin ignores the hero stabbing it while it chases a peasant. Swarms stack on one victim.
   - evidence: game/systems/combat.py:157-169; game/entities/enemy.py:501-502

**Recommendations:**
1. **Enemy attack wind-up + landed-hit event** [impact=high effort=M owner=05]
   - what: Add windup_ms per ENEMY_STATS type (goblin 350, wolf 200, skeleton/bandit 500, bosses 700). When cooldown ready and in range: set _windup_until_ms (sim now_ms), queue 'attack' anim + emit ENEMY_ATTACK_WINDUP; apply damage when it elapses if target still valid and within 1.5x range; then emit ENEMY_ATTACK_LANDED{target_kind,x,y,damage}. Cooldown counts from windup start (DPS-neutral). Also seed first-acquire cooldown at ~400ms.
   - why: Every monster swing becomes a readable beat players can see coming and heroes can win the race against; hits finally have sparks/grunts/numbers.
   - files: game/entities/enemy.py, game/events.py, game/content/bosses.py
   - risk: Digest: inert (only reachable via enemy.update with enemies). Determinism: use timebase.now_ms, no RNG. Balance: kills during wind-up cancel hits, shaving enemy DPS - re-run tests/test_wk137_initial_wave_balance.py and WK148/149 damage tests (per-hit values unchanged).
2. **Death weight: linger corpses, HERO_DIED event, fallen-hero moment** [impact=high effort=M owner=03]
   - what: Keep self.enemies culling untouched; add a render-side _dying list in the snapshot builder holding (dto, expire_ms) for 900ms (heroes 2500ms) so the existing 'dead' anim plays. Emit HERO_DIED{hero_id,name,x,y,killer_type} at the one-shot _guild_death_processed block (sim_engine.py:1316-1326); wire HUD message, bell/sting audio, VFX burst, optional camera ping. Boss kills get a heavier flourish.
   - why: Kills and losses land emotionally instead of popping out of existence; the hero-death arc (memorial, revenge) finally has an on-screen trigger.
   - files: game/sim_engine.py, game/events.py, game/graphics/ursina_unit_sync.py, game/graphics/instanced_unit_renderer.py, game/audio/audio_system.py, game/ui/hud.py
   - risk: Digest: inert (no deaths). Perf: lingering sprites bounded by ~80 cap x 0.9s - verify instanced slot reuse with the fps-guardrails swarm/fast/zoomed-out test; must not add per-frame allocations. Determinism: sim lists unchanged.
3. **Implement Hero.compute_attack_damage: variance, crits, class flavor** [impact=high effort=M owner=05]
   - what: Add compute_attack_damage(target) on Hero: symmetric +/-15% variance and crit (8%, ranger 12%, 1.75x) driven by a pure hash of (hero_id, attack_seq) via zlib.crc32 - not global get_rng(). Shave base so mean DPS is unchanged. Return/flag crit in HERO_ATTACK payload for bigger spark/sound/number. Differentiate classes: warrior slower heavier swing (1200ms, +20%), ranger faster (800ms), wizard spell burst.
   - why: Combat gets peaks and valleys and class identity; crits become cheering moments.
   - files: game/entities/hero.py, game/systems/combat.py, game/events.py
   - risk: Digest: inert (hero attacks need enemies). Do not draw from the shared global RNG (call-order coupling). Update exact-TTK expectations in tests/test_combat.py and balance bands.
4. **Chip-damage floor instead of flat-defense cliff** [impact=medium effort=S owner=05]
   - what: Change mitigation to max(ceil(0.25*atk), atk-def) (min 1) for hero, guard and enemy take_damage, preserving existing values whenever atk-def >= 25% of atk. Wolf/spider/archer keep ~2 dmg at any level.
   - why: Swarms stay a presence at all levels; the threat curve becomes a gradient instead of 'harmless until boss'.
   - files: game/entities/hero.py, game/entities/enemy.py, game/entities/guard.py
   - risk: Digest: inert. Balance: raises damage vs leveled heroes by 1-2 per chaff hit at 80-monster scale - re-check survival bands (test_wk137_initial_wave_balance) and WK149 hero baselines.
5. **Last Stand + Second Wind: lethal-hit save and a real retreat** [impact=high effort=M owner=05]
   - what: In Hero.take_damage lethal path: if hp was >25% max and _last_stand_ready, survive at 1 HP, grant 1.5s damage immunity, +30% speed for 3s, force intent 'returning_to_safety', stagger adjacent enemies, emit HERO_LAST_STAND (HUD 'X stands firm!'). Re-arm in hero_rest on full rest. Exclude boss capture path (already handled by begin_capture).
   - why: Near-misses and dramatic escapes; retreat becomes survivable even from fast wolves, deaths feel earned rather than random.
   - files: game/entities/hero.py, game/entities/hero_rest.py, ai/behaviors/defense.py, game/events.py
   - risk: Digest: inert (reachable only on a lethal hit; scenario has none). Re-arm logic must not touch states in digest (only on rest completion with prior flag). Raises hero survival - retune hire pressure; check hero_died quest-fail paths (quest.py:240,284).
6. **Stagger/knockback on heavy hits; interrupt wind-ups** [impact=medium effort=M owner=05]
   - what: Enemy.take_damage: on crit or hit >=25% max_hp set _stagger_until_ms=now+350 (no attacks/movement) and displace 8px along attacker->target vector (deterministic, no RNG; bosses immune except wind-up interrupt option). A stagger during wind-up cancels the swing.
   - why: Heavy hits visibly matter; timing and focus-fire are rewarded, giving fights an interrupt rhythm.
   - files: game/entities/enemy.py, game/systems/combat.py, game/sim/separation.py
   - risk: Digest: inert. Cooldown/stagger interplay and separation.apply_entity_separation (sim/separation.py) push - cap displacement and test with 80-enemy perf probe; depends on wind-up rec for full effect.
7. **Focus-fire and aggro rules** [impact=medium effort=M owner=05]
   - what: Heroes: among enemies within 0.5 tile of the nearest, prefer lowest hp (tie-break entity_id). Enemies: extend the building->attacker retarget rule (combat.py:166-169) to any non-hero target, and soft-cap 3 melee attackers per victim by picking the next nearest. Mark struck enemies with a brief aggro-lock on the hitter.
   - why: Heroes finish wounded foes (visible kills, fewer lingering 1-HP enemies); monsters respond to who hurt them, so fights read as duels.
   - files: game/systems/combat.py, game/entities/enemy.py
   - risk: Digest: inert. Swarm behavior shifts - verify with subprocess multi-seed run (SIM_SEED before config import) and the swarm perf probe; nearest-target scans stay O(n) already.
8. **Projectile-timed ranged damage + potion/retreat polish** [impact=medium effort=M owner=05]
   - what: CombatSystem queues ranged hits (hero ranger/wizard, archers) as (resolve_ms = now + dist/projectile_speed) and applies damage on arrival, killing at impact; drop the hit if target died. Separately add 3s potion cooldown (sim ms) and clear hero.target on start_retreat so fleeing heroes stop swinging.
   - why: Arrows land then enemies die; potion use becomes a decision, retreats read as retreats.
   - files: game/systems/combat.py, game/entities/enemy.py, game/entities/hero_economy.py, ai/behaviors/defense.py
   - risk: Digest: inert (no enemies). Kill-attribution/gold-split timing changes (get_gold_recipients) and ranger rest tests (wk148); queue must be sim-time based and flushed on pause/load.

**Quick wins:**
- Emit HERO_DIED{hero_id,name,x,y,killer_type} + HUD message at sim_engine.py:1316-1326 (one-shot block already exists); digest-inert, reuses _emit_hud_message
- Emit a 'hero_hurt'/ENEMY_ATTACK_LANDED event from Enemy.do_attack (enemy.py:584) so vfx.py can spark and audio_system.py can grunt on hero hits
- Seed enemy attack_cooldown at ~400ms on first target acquisition so melee never lands a same-frame strike on contact (enemy.py:225,541)
- Add 3s sim-ms cooldown to Hero.use_potion (hero_economy.py:45) so low-HP potion chugging is a visible decision
- Clear hero.target in defense.start_retreat (defense.py:389) so fleeing heroes stop auto-swinging (combat.py:62-63)

**Open questions:**
- Does the Ursina/instanced renderer apply any despawn fade for removed enemy slots? Headless review could not confirm; if one exists the vanish is softer than the code suggests.
- Do tests/test_combat.py and test_wk137_initial_wave_balance.py pin exact kill timing or survival bands that wind-up/crit/chip-floor would break (need rebase plan from Agent 11)?
- Is hero retreat target (castle/marketplace) usually reachable before monster catch-up at L1-L3 in real play? Needs a soak with enemies+gold, not a screenshot.
- Is Hero.target stale after RETREATING in practice (LLM path may clear it elsewhere)? Code read shows start_retreat does not.


## [play:economy]

**Current state:** Treasury (economy.player_gold, start 2100) is fed by: monster kills (goblin 15g, bosses 200-650g; combat.py:231-237) and lair stashes (lair.py:150-158) and bounty/quest payouts, ALL routed through hero.add_gold which reserves 25% TAX_RATE for the home guild stash (hero_economy.py:23-31), later collected by a SINGLE TaxCollector (sim_engine.py:411) and deposited silently (tax_collector.py:216-221). Direct faucets: wave-clear reward (wave_events.py:247), TradingPost +10g/10s (economic.py:262-281), neutral houses/farms 9-12g/min, Marketplace passive 100-400g/2min into stash (economic.py:87-100). Sinks: buildings, hire 100, blacksmith research 2x200, bounty/quest escrow. Player levers: explore bounty 25/60/150 (actions.py:258-302), Go-To flag 10g (actions.py:305-351, scored bounty_pursuit.py:195-211), quest funding via Herald Post, one auto attack_lair starter bounty (early_pacing.py:64). Hero spending destroys 75% of each purchase (only sale-tax 25% re-enters stash). WK151 Royal Decrees is PLAN ONLY: paused, implementation authority not granted; no decree code exists in repo (grep: only ai/direct_prompt_validator.py incidental). WK147 goto flag is built and live. WK122 taxgold work was overlay polish + guardhouse arrows, not tax mechanics.

**Strengths (do not break):**
- Bounty reward scoring uses sqrt(reward)/(1+dist^1.1) (bounty_pursuit.py:265) so big bounties have diminishing pull - healthy, do not linearize.
- Goto flag has a clean local-attraction curve (strong 5 tiles, fade to 15) and is a reuse of Bounty (cheap, no new entity type); combat/retreat heroes ignore it (bounty_pursuit.py:196).
- Escrow-at-placement pattern (add_bounty, fund_quest) is consistent and deterministic; bounty commit windows are sim-time.
- WK151 plan is disciplined: flag default-off, frozen snapshot read-model, 'influence scoring never orders', baseline probe before tuning - keep this shape for any new lever.
- Tax-stash model (hold-G overlay, collector walking route) makes income physical and watchable - good Majesty feel.

**Issues:**
1. [HIGH] **Faucets uncapped, sinks finite: treasury loses meaning after ~10 min** — Marketplace costs 100g and passively yields avg 250g/2min; TradingPost costs 250g and pays 60g/min direct. No per-type cap (BUILDING_CONSTRAINTS empty) so spam is the dominant strategy. Combined with no upkeep/wages, bounties become free and the 'spend scarce gold to steer' fantasy dies.
   - evidence: config.py:131-133,235 (BUILDING_CONSTRAINTS = {}); economic.py:36,95-100,272-281; building_menu.py:84-103 only checks overlap/prereq; content/buildings.py:134-137,147-150
2. [HIGH] **Explore bounty is the only player bounty type; typed bounties are unreachable** — Player can only place BountyType.EXPLORE (and goto). attack_lair is placed once by the 90s starter nudge; hunt_enemy_type and defend_building are never placeable. 'Indirect control' collapses to 'drop gold on a tile'.
   - evidence: actions.py:293 (EXPLORE only); early_pacing.py:64 (sole attack_lair source); types.py:26-28; bounty.py:136-152 dead branches
3. [HIGH] **Bounties never expire and are claimable by any bystander** — cleanup() removes only claimed bounties; unclaimed gold is stuck forever (no refund, marker persists). check_claims pays the first hero within 2 tiles regardless of assignment, so a flag/bounty dropped near a guild is harvested by loiterers - gold converts to hero equipment funds with no exploring done. Explore reward is identical on already-visible safe ground.
   - evidence: bounty.py:129 (explore/goto always valid), :234 (any hero is_near), :355 (cleanup claimed only); actions.py:287-293 no fog/novelty check on explore
4. [MEDIUM] **Latent is_damaged gate in defend_building validity** — Bounty.is_valid keeps a defend bounty alive on target.is_damaged, which sticks true forever once repairs stall (known WK127 pitfall). Dormant now (type unplaceable) but will hijack heroes the moment defend bounties are exposed.
   - evidence: bounty.py:144
5. [MEDIUM] **Money flows invisible to the player** — Top bar shows only 'Gold: N'. Tax collector deposits with no event, toast, popup or sound; no income/min, no pending-stash total, no net delta after a bounty. Inn panel shows 'Gold from drinks: $N' that never reaches the treasury (misleading).
   - evidence: top_bar.py:262-274; tax_collector.py:216-221 (no emit); economic_panel.py:289-292; economic.py:247-259 + recovery.py:66 (counter only); config.py:431-437 (inn non-stash)
6. [MEDIUM] **Dead economy hooks: potion research, Palace/extra collectors** — Marketplace.potions_researched=True at init so the $100 'Research Potions' sink never appears. Palace upgrade (500/1000g, max_tax_collectors 2-3) is unreachable (castle is Castle; palace not placeable) and TaxCollector is a singleton - collector throughput is an unexploited, fun scaling lever.
   - evidence: economic.py:37; economic_panel.py:85; special.py:32-65; sim_engine.py:411; content/buildings.py:179
7. [MEDIUM] **No tax-policy decision despite 25% TAX_RATE being the economy's core** — TAX_RATE is a hard constant imported at module load in hero.add_gold and shop paths; the player has no stance (poor-but-strong heroes vs rich-but-weak treasury). The one economic dial is not a player choice.
   - evidence: hero_economy.py:13,28; config.py:408; hero_economy.py:76,140
8. [LOW] **WK151 MVP scope is a single ambient-explore nudge; no economy hook** — Chart the Wilds only adds a score modifier to wilderness_explore/poi_scout; it does not touch gold, bounty pull, or tax. Hero-gold hoarding by maxed-gear heroes has no decree/bounty answer. Plan correctly avoids tuning pre-baseline but leaves the gold-lever gap unaddressed in the roadmap.
   - evidence: .cursor/plans/wk151_royal_decrees_readiness_mvp.plan.md:13-24,309-318; daily_life.py:586-587,625-628 (hook site)

**Recommendations:**
1. **Diminishing returns on passive-income buildings** [impact=high effort=S owner=05]
   - what: Add per-type soft cap: marketplace passive tax and TradingPost yield multiplied by 1/(1+0.5*(n-1)) for n built, or hard cap marketplace<=2, trading_post<=3 in can_place + buy_building. Re-baseline treasury curve with WK151 probe economy telemetry.
   - why: Restores scarcity so every bounty/hire/decree is a real choice for the full session.
   - files: game/entities/buildings/economic.py, game/systems/economy.py, game/ui/building_menu.py, config.py
   - risk: Balance change; digest scenario (3 heroes, no enemies) likely has no multiples of these buildings - verify via test; no RNG/time added.
2. **Player-placeable typed bounties (Raze Lair, Hunt, Defend)** [impact=high effort=M owner=05]
   - what: Click a lair with the bounty tool -> attack_lair at LAIR_BOUNTY_COST (pays on lair_cleared already wired, sim_engine.py:1561); right-click threatened building -> defend_building; pick enemy type -> hunt_enemy_type reusing slay_enemy_type kill-counter plumbing. Fix bounty.is_valid to use building_threatened()/is_under_attack, never is_damaged.
   - why: Turns the single lever into a command vocabulary: aim the swarm at a lair, defend the farm, hunt wolves.
   - files: game/engine_facades/actions.py, game/systems/bounty.py, game/game_commands.py, ai/behaviors/bounty_pursuit.py
   - risk: Sim player-command path only; inert in digest (no player actions). Must replace is_damaged gate (WK127 pitfall). Hero scoring shared with maybe_take_bounty - re-run bounty commitment tests.
3. **Bounty lifecycle: expiry, refund, assigned-only claim, novelty rule** [impact=high effort=M owner=05]
   - what: In BountySystem.update (currently no-op) expire unclaimed bounties after N sim-minutes with 50% treasury refund; prefer assigned hero for claim when an assignment is fresh; explore bounty pays full only if tile was not VISIBLE at placement (else half or rejected with the existing center-error UI).
   - why: Stops gold dumps on safe ground and stuck money; makes explore bounties actually drive exploration.
   - files: game/systems/bounty.py, game/engine_facades/actions.py, game/sim_engine.py
   - risk: Sim-time ms only (sim_now_ms), no wall clock/RNG. Digest-safe: no bounties in WK67 scenario. Test claim-order change against test_wk144/wk140 bounty-commitment suites.
4. **Make money flow legible: income HUD + tax-delivery feedback** [impact=high effort=M owner=08]
   - what: Sim emits a tax_delivered event by diffing economy.total_tax_collected after tax_collector.update; HUD shows toast/floating '+N' at castle with coin sfx, top-bar income-per-minute (rolling sim-minute) and pending stash total. Route Inn drink gold into a stash (or remove the panel line).
   - why: Player sees the economy working, feels rewarded each collection, and can judge whether to spend or save.
   - files: game/ui/top_bar.py, game/sim_engine.py, game/ui/hud_toasts.py, game/audio/**
   - risk: Read-only on sim state; cadence-cache HUD text (no per-frame scans, per FPS guardrails). No digest impact if emitted from sim_engine without touching entities.
5. **Royal Decree catalogue as data, economy-aware (post-MVP)** [impact=high effort=L owner=06]
   - what: Keep WK151 architecture (frozen snapshot, score modifier, flag) but define decrees as table rows {id,cost,duration,cooldown,motive_mods,tax_mult,bounty_pull_mult}. Candidates: Hunt Season (+monster_patrol, +attack_lair bounty pull), Open Purse (tax_rate 0.10 for duration), Levy (tax 0.40, hero shop trips down), Defend the Realm. Hook at daily_life.score_daily_life_candidate and bounty_pursuit.score_bounty via view.decree_mods.
   - why: Gives the Castle panel multiple strategic stances so indirect control has verbs beyond bounty.
   - files: ai/behaviors/daily_life.py, ai/behaviors/bounty_pursuit.py, game/sim/ai_view.py, game/systems/economy.py
   - risk: Default-off flag; all mods inert when no decree active so WK67 digest stays byte-identical; economy mods change gold only. Must wait for WK151 Step 1-2 and Jaimie go-ahead (implementation not yet authorized).
6. **Player tax stance (Low/Normal/High) on Castle** [impact=medium effort=M owner=05]
   - what: Introduce economy.tax_rate (default = config.TAX_RATE 0.25) read by hero.add_gold and shop-tax paths; Castle button cycles stance with cooldown. Low: heroes buy gear faster; High: richer treasury, fewer shop trips.
   - why: Makes the core economic dial a visible risk/reward decision with consequences on hero strength.
   - files: game/entities/hero_economy.py, game/systems/economy.py, game/game_commands.py, config.py
   - risk: Default value keeps digest identical; add_gold is stubbed in many tests - keep signature. Sim-time cooldown only.
7. **Revive dead scaling levers: extra tax collectors and potion research** [impact=medium effort=M owner=05]
   - what: Make the 2nd/3rd TaxCollector a Castle-upgrade gold sink (500/1000g, reuse Palace numbers) so collection throughput scales; either make potion research real (gate potions_researched) or delete the dead button.
   - why: Adds mid-game gold sinks that also visibly improve the kingdom (more collectors on the road).
   - files: game/sim_engine.py, game/entities/tax_collector.py, game/entities/buildings/special.py, game/entities/buildings/economic.py
   - risk: Changing potions_researched default can alter shopping in WK67 digest scenario - keep default True unless gated; extra collectors add path-budget load (check Agent 10 pathfinding budget).
8. **Measure faucet/sink by source before any retune** [impact=medium effort=S owner=12]
   - what: Extend the planned wk151_decree_probe (or a sibling) to log treasury delta per source (kills, lair, wave, trading post, marketplace, neutrals, tax collector) and per sink over 30 sim-min, subprocess per seed with SIM_SEED set pre-import, agency_isolation and normal_safety profiles.
   - why: Converts the config-read inflation claims into numbers so rec #1/#3 are tuned on evidence.
   - files: tools/wk151_decree_probe.py
   - risk: Telemetry only; wall-clock tick metadata kept out of digest.

**Quick wins:**
- Fix Bounty.is_valid defend_building to use is_under_attack/building_threatened instead of is_damaged (bounty.py:144) before any defend bounty is exposed.
- Route Inn drink_income_gold into add_tax_gold (or hide the 'Gold from drinks' line) so the panel stops reporting income that never arrives (economic.py:257, economic_panel.py:289).
- Hard-cap marketplace at 2 and trading_post at 3 via can_place + buy_building as a stopgap until diminishing returns are tuned.
- Emit a HUD message/toast on tax deposit (>= TAX_COLLECTOR_NICE_HAUL_GOLD) using total_tax_collected diff in sim_engine.
- Add Go-To flag/bounty marker lifetime display and auto-expire+refund unclaimed Go-To flags after ~3 sim-min (10g stuck forever today).

**Open questions:**
- Does the WK67 300-tick digest scenario include a marketplace/inn/trading post or hero gold? If heroes hold gold there, tax-stance and inn changes need explicit gating; if digest excludes treasury, economy-only changes are free.
- Real treasury curve over 30 sim-min on normal_safety (faucet mix by source) is not measured - inflation severity is inferred from config constants (collector throughput may bound marketplace stash in practice).
- Is the 'bounty loop' (bounty -> hero gold -> shop -> 25% tax back) near net-zero in practice? Needs the per-source probe to confirm.
- Does TaxCollector singleton visibly bottleneck with 10+ stash buildings at FAST speed (stashes pile up)?
- Does the Ursina renderer draw typed-bounty icons (ui_icons.py:96-131 exists for pygame) so new bounty types would be legible in 3D?


## [play:firstrun]

**Current state:** Cold start is: python main.py goes straight into the Ursina 3D world (main.py:56-88). There is no title screen, difficulty pick, tutorial, objective or starter heroes. SimEngine.setup_initial_state (sim_engine.py:391) places the castle and 5 pre-built buildings (config.py:16: warrior and ranger guilds, marketplace, food stand, guardhouse), 5 lairs and POIs. The player starts with 2100 gold and 0 heroes, at sim speed 0.5x and not paused. The only guidance is a 90-sim-second "B: choose bounty" line (hud.py:1056-1071), a 35-sim-second pair of 3-second wall-clock HUD messages (early_pacing.py:38-41), a 90-sim-second auto starter lair bounty, and an F3 help panel that is off by default and stale (hud.py:111,689). The scripted Goblin Warband (11 goblins + warchief) spawns at 30 sim-seconds (config.py:77-78) and engages at about 32-35 sim-seconds. That is about 65-70 real seconds at Normal and about 33 at Fast. The WK146 story-chain launcher is player-facing in the Herald Post modal (quest_create_panel.py:580-594), but it is three bare pills with no text, cost or danger info.

**Strengths (do not break):**
- The starter town has guilds, market and guardhouse pre-built, so the first choice (hire) is available instantly.
- The early_pacing starter bounty and the Tip messages are sim-time driven and deterministic. The pattern is reusable.
- The WK146 Herald Post launcher is real and reachable, with duplicate guarding in the engine.
- Difficulty infrastructure (easy/normal/hard) already exists in config and the pause menu.
- The hire/bounty/Go-To command bar has hotkey chips and tooltips, and prices are now authoritative.
- KINGDOM_PLAYTEST_START (playtest_quick_start.py) gives QA a quick 10-hero town and must stay as a headless bypass.

**Issues:**
1. [HIGH] **Wave lands at ~65s real time with zero heroes and no instruction to hire** — Balance (wk137/wk147) is tuned for H=6-10 level-1 heroes. A new player starts with 0 heroes and nothing says to hire. A hero must be hired within ~60 real seconds via H or the Hire button. Time-to-first-combat is the same as time-to-first-choice, so a passive new player loses the castle in minute 1-2.
   - evidence: config.py:77-78,108; sim_engine.py:391-486 (no hero spawn); wave_events.py:267-299; early_pacing.py:35-41; commented tuning premise config.py:96-105
2. [HIGH] **Onboarding hints are timed after the threat, and too brief** — The 'Tip: Press B' fires at 35 sim-seconds, after the wave spawns at 30. Both messages show for 3 wall-seconds in a 5-slot FIFO (hud_messages.py:33-41), so they are easy to miss. The persistent bounty hint is a single faint line at the bottom, and the evaluation noted tutorial text colliding with the hero header. Nothing teaches hiring, building, speed controls or the Go-To flag.
   - evidence: early_pacing.py:35-41; hud_messages.py:34-41; hud.py:1056-1073; current_build_evaluation_20261024.md:66
3. [HIGH] **No game-over or end-state, and no session goal** — CASTLE_DESTROYED only produces a red HUD toast: sim_engine.py:1545-1546 emits the toast, and combat.py:365-368 emits the event with no latch. No modal, summary, restart or retry exists. There is no win condition or stated objective beyond surviving. The first death-by-wave dead-ends silently. The evaluation flagged the same gap.
   - evidence: combat.py:365-368; sim_engine.py:1545-1546; no 'game_over' hit in game/; game_evaluation_20261024.md:49-51
4. [MEDIUM] **Wave warning countdown uses wall-clock and lies at Normal speed** — The warning fires at 20 sim-seconds with a 10-second toast countdown on pygame wall time. At 0.5x the toast ends about 10 real seconds before the spawn, and the countdown keeps ticking while paused. The scripted first assault is the key dramatic beat. The player sees '(0s)' and then nothing for roughly 10 seconds.
   - evidence: hud_toasts.py:28-37,60-65; wave_events.py:277-284; config.py:142 (DEFAULT_SPEED_TIER 0.5)
5. [MEDIUM] **H without a selected guild fails with 'Guild is full!' even when another guild has room** — try_hire_hero picks the first constructed guild in buildings order (the warrior guild) and then checks can_hire on that guild only. After 8 warriors, further H presses say 'Guild is full!' while the ranger guild is empty. Tooltips say 'select a built guild first', but the code silently auto-picks, so the first 8 hires are all warriors. This hides class variety and hurts early army composition.
   - evidence: actions.py:140-162; hiring_mixin.py:41-43; command_bar.py:62
6. [MEDIUM] **Build catalog and Herald Post are unexplained; story chains launch blind** — Catalog rows show name and cost only, with no role or what-it-does text. Temple and Herald Post render flat placeholder tiles. The Herald Post is the gateway to quests but is never introduced. The Story Chains pills read 'Relic / Blackbanner / Ashwing' with no description. Chains are free to launch with no readiness check, so a new player can start the dragon chain with 3 heroes.
   - evidence: .cursor/plans/evidence/evaluation_20261024/live_build_menu.png; quest_create_panel.py:68-70,580-594,393-419; sim_engine.py:920-934
7. [LOW] **F3 help and Controls drift from reality** — The F3 panel is off by default (hud.py:111). It omits the N Go-To flag, I inventory, 9 Herald Post, Q/E zoom and the speed keys. The Go-To button reuses the bounty icon and says only 'Place near visible player buildings', not why you would use it. The Controls page has no onboarding framing.
   - evidence: hud.py:694-708; pause_menu.py:139-159; command_bar.py:73-84
8. [LOW] **No difficulty or speed choice at start** — Difficulty lives only in the pause menu page and defaults to Normal, which was just raised (wk147-149 harder monsters). The first-time player cannot pick Easy, and the starting speed is not surfaced or explained. The speed row is tiny in the bottom-right.
   - evidence: config.py:47-49; pause_menu.py:113-120; evaluation_polish final_live screenshot (speed row)

**Recommendations:**
1. **Royal Objectives: UI-owned starter chain with live checklist** [impact=high effort=M owner=08]
   - what: Add game/ui/onboarding_objectives.py, a read-only reader of game_state. Show a 5-step tracker top-left. 1) Hire 3 heroes (H). 2) Hold the line: survive the Goblin Warband. 3) Place a bounty on a lair. 4) Build an Inn or Temple. 5) Build a Herald Post and post a quest. Each step has a pulse and a completion toast. Steps complete by observing heroes, bounties, buildings and quests. No sim writes.
   - why: Gives minute-0 direction and a goal ladder up to the quest chains. The player always knows the next meaningful choice.
   - files: game/ui/onboarding_objectives.py, game/ui/hud.py, game/ui/hud_left_layout.py
   - risk: low (digest: UI/presentation only, no sim state or RNG; if it needs sim hooks, gate on elapsed > 5 sim-seconds)
2. **Welcome card on spawn: paused, 3 lines, dismiss to start** [impact=high effort=S owner=08]
   - what: On a fresh Ursina session, start paused with a short modal. Lines: 'Hire heroes (H) before the goblins come in ~60s; they act on their own. Guide them with Bounty (B) and Go-To (N). Space re-centers.' Offer Easy/Normal/Hard buttons wired to the existing difficulty system, then Begin. Use the existing set_time_multiplier / paused path.
   - why: Removes the cold plunge into a 60-second clock. It surfaces difficulty and speed and gives a read-before-play moment.
   - files: game/ui/pause_menu.py, game/graphics/ursina_app.py, game/engine.py
   - risk: low (UI only; sim starts after dismiss; QA/digest harnesses bypass the card via headless flag)
3. **Pre-wave hire nudge and honest wave countdown** [impact=high effort=S owner=08]
   - what: Move the tip logic into the hint layer: at about 8 sim-seconds with 0 heroes, show a persistent banner 'Hire heroes: H or the Hire button, $100'. Fix the wave toast to count down in sim time from the wave_incoming event, and carry the real spawn time in the event. Pin the message at the first wave and make HUD tip messages longer (6s) for tip-class text.
   - why: Hiring happens before the first wave. The warning countdown matches the actual spawn at every speed and while paused.
   - files: game/ui/hud_toasts.py, game/ui/hud_messages.py, game/sim/early_pacing.py
   - risk: low (read-only on sim events; wave_incoming emission is already outside the digest window)
4. **Real defeat and victory screens with a goal** [impact=high effort=M owner=03]
   - what: Latch CASTLE_DESTROYED once and pause the sim. Show a summary modal: time survived, heroes lost, kills, gold earned, with Restart / Quit. Add a first-session soft goal: survive N waves or clear a lair. Show a victory card on completing a story chain.
   - why: A loss becomes a story beat and a replay hook instead of a silent dead end.
   - files: game/systems/combat.py, game/sim_engine.py, game/engine.py, game/ui/pause_menu.py
   - risk: digest: latch lives in the presentation layer; combat emission change is a no-op without a destroyed castle (digest has no enemies)
5. **Fix hire routing: first guild with room, or class chooser** [impact=medium effort=S owner=05]
   - what: In try_hire_hero, skip guilds where can_hire() is False. When nothing is selected, round-robin or prompt among warrior/ranger. Update the Hire tooltip. Add a small class picker on the Hire button, or alternate the first two hires warrior then ranger.
   - why: Prevents the false 'Guild is full!' and gives early squads mixed classes (ranger plus warrior).
   - files: game/engine_facades/actions.py, game/ui/command_bar.py
   - risk: low (player action path, not in digest; heroes_hired counter semantics unchanged)
6. **Describe buildings and chains in-place** [impact=medium effort=M owner=08]
   - what: Add one-line role text to build catalog rows ('Inn: heroes rest and heal fast', 'Herald Post: fund quests'). Give the Temple and Herald Post real icons. Add a one-line subtitle, recommended hero count and danger tag under each Story Chain pill, reusing quest_chains.py content. Keep chains open to the player but warn when heroes are fewer than recommended.
   - why: The player can make informed building and quest choices. The dragon chain stops being an accidental trap.
   - files: game/ui/build_catalog_panel.py, game/ui/quest_create_panel.py, game/content/quest_chains.py, assets/ui
   - risk: low
7. **First-session pacing review of the opening (balance consult)** [impact=medium effort=M owner=05]
   - what: Run the subprocess seed matrix (SIM_SEED set before config import) at H=0, 2 and 4 hires by 30 sim-seconds, which is the realistic new-player condition, not H=6-10. Report castle-survival rate. Consider levers: a 45-60s warning window, the guardhouse arrow rate, or the initial-wave trigger_sec. These all need Sovereign approval because they move balance.
   - why: Verifies the first assault is threatening but not an unwinnable cliff for new players.
   - files: config.py, tests/test_wk137_initial_wave.py
   - risk: balance only; any change to trigger_sec stays out of the 300-tick digest window (5 sim-seconds)
8. **Refresh F3 help and surface it on first run** [impact=low effort=S owner=08]
   - what: Auto-show the F3 panel for the first 20 sim-seconds, or pin a '? Help' chip in the top bar. Add N Go-To, I inventory, 9 Herald Post, speed keys and Q/E. Give Go-To its own icon.
   - why: Consistent, current controls reference that new players can find.
   - files: game/ui/hud.py, game/ui/command_bar.py
   - risk: low

**Quick wins:**
- Make HUD tip-class messages last 6s instead of 3s and use bright colors; schedule the 'Hire heroes' tip at about 8 sim-seconds when heroes==0.
- Skip full guilds in try_hire_hero (actions.py:145-149) so H falls through to the ranger guild.
- Rewrite the F3 help lines to include N, I, 9 and speed keys. Default it open for the first 20 sim-seconds.
- Count down the wave toast in sim time, not pygame.time.get_ticks (hud_toasts.py:34-36).
- Add 6-word descriptions to the Temple, Inn and Herald Post catalog rows.


## [play:heroai]

**Current state:** Hero decisions flow through ai/task_router.update_hero: urgent tiers (castle/home/economic defense, cleric support, hunger, rest, bounty) then async LLM or synchronous fallback consult at named decision moments, then the state machine. IDLE heroes run ordered _IDLE_STEPS (exploration.py:533): bounty, meal, shop, engage enemy within 5 tiles, drink dice, POI dice, then WK140 daily_life.try_daily_life (11 scored motives, class/personality bias, crowding, target cooldowns, WK145 hysteresis, 6s digest gate). Shipped: WK140 motive layer, WK144 bounty commitment and 10-hero spread, WK145 significance hysteresis. Not shipped: any visible expression of motive (barks, glyphs, specific labels), real dwell or activity at ambient destinations, hero-to-hero interaction. LLM: one daemon worker with a FIFO queue serves decisions (5s timeout) and chat (30s); plan wk151 puts new activities and intent-taxonomy refactor out of scope.

**Strengths (do not break):**
- Hysteresis plus critical-HP bypass (daily_life.py:28-31,862-885) gives conviction; do not weaken.
- Class/personality bias, target cooldowns, crowding and crc32 tiebreak keep motives varied and deterministic (no wall-clock, no global RNG).
- Bounty commitment is protected from ambient takeover (daily_life.py:826-833).
- Digest rail via the 6s activation gate and the no-enemy scenario is a proven pattern for new behavior.
- building_threatened/is_under_attack used instead of is_damaged in task_router and rest paths.
- LLM path is robust: loud mock fallback, validated actions, sim-time watchdog (task_router.py:30), async worker never blocks the sim.
- Hunger meals, drinks, POI toasts ('prayed at...') and quest-giver walks already give some visible life.

**Issues:**
1. [HIGH] **Walking heroes never fight back** — Auto-engage exists only for IDLE heroes (5 tiles) and entity targets. A MOVING hero with a dict target (patrol, visit_poi, explore_frontier, get_drink, going_home) gets no FIGHTING transition. Combat refuses hero attacks unless FIGHTING or live-entity target. Committed types also skip LLM consult. Ambushed ambient walkers keep walking while being hit, and ignore allies fighting beside them.
   - evidence: game/systems/combat.py:37-70; ai/behaviors/movement.py:161-203; ai/behaviors/exploration.py:401-434; ai/basic_ai.py:31-48,144; ai/task_router.py:158
2. [HIGH] **Motive is invisible to the player** — Ambient motives set intent to idle for most motives. hero._update_intent_and_decision runs every tick via refresh_intent and overwrites intent and last_decision as soon as state/target key changes. Panel shows Activity Moving and Intent Idle while the hero crosses the map on poi_scout or wilderness_explore. Overhead labels are name and gold only; no barks, glyphs or hero-hero emotes.
   - evidence: ai/behaviors/daily_life.py:945-1030; game/entities/hero_memory.py:230-251; ai/task_router.py:44; game/ui/hero_panel.py:93-117,787; game/graphics/instanced_unit_labels.py:1-35
3. [HIGH] **Legacy dice preempt the ambient layer** — Drink (12%) and POI (8%) rolls fire every IDLE tick with no cooldown, before daily_life. A healthy hero with 10+ gold and an inn is near-certain to go to the inn within a second of arriving anywhere, and again after every pop-out until gold runs out. Rich healthy heroes become inn regulars; ambient variety is mostly bypassed for them.
   - evidence: ai/behaviors/exploration.py:437-474,533-556
4. [MEDIUM] **Ambient destinations have no payoff or dwell** — patrol-type targets (roam, road_watch, opportunity_check, non-inn social) have no arrival handler, so the hero just stops. The hold path re-sends the same target every IDLE tick, flipping IDLE/MOVING each tick at the destination. commit_until_ms is only a log label, so nothing expires a linger. Healthy safe_rest/home_or_guild_time enters the building and exits next update (hp>=max) with no visible dwell.
   - evidence: ai/arrival_handlers.py:337-346; ai/behaviors/daily_life.py:921,1078-1124; game/entities/hero_rest.py:93-150
5. [MEDIUM] **Rest/pray at castle, house or temple resolves to home guild** — safe_rest and home_or_guild_time candidates include castle, house and temples but apply going_home. Arrival calls start_resting() on home_building, snapping x/y to the guild. Hero walks to the temple, vanishes, reappears at the guild. A temple never reads as praying.
   - evidence: ai/behaviors/daily_life.py:1021-1026,1390-1422; ai/arrival_handlers.py:251-262; game/entities/hero_rest.py:50-92
6. [MEDIUM] **social_linger is anti-social** — The crowding penalty (-6 same cluster, -3 same target cluster, -2 within 3.5 tiles per other hero) applies uniformly to every motive, including social_linger, safe_rest at the inn and castle gatherings. Heroes are pushed apart exactly where co-presence would look alive. No pairing, shared dwell or emote.
   - evidence: ai/behaviors/daily_life.py:659,1502-1523
7. [MEDIUM] **LLM tug-of-war, stale replies, queue starvation** — apply_llm_decision never touches daily_life memory. An LLM explore/move_to yields to the stale active ambient target on next IDLE and the hero walks back. Replies apply with no staleness check (late retreat or fight after the fight). One FIFO worker means chat waits behind up to N decision calls of 5s each. Low-HP retreat is async with a 4s cooldown and no deterministic floor while the reply is pending.
   - evidence: ai/behaviors/llm_bridge.py:243-548; ai/llm_brain.py:50,155-180,379-390; ai/task_router.py:158-197; ai/decision_moments.py:206-222,374-398
8. [LOW] **Hold path does full work every tick and floods the trace** — Every IDLE hold tick rebuilds all candidates (frontier scan, all-enemy scan, crowding over all heroes), appends a behavior_trace entry and a decision record. The 20-entry trace is evicted by holds within about a second, so WK145 switch evidence is lost in real play. Cost is unmeasured but scales with idle heroes times the 80-monster swarm. _AMBIENT_MEMORY is a module global (new-game reset is planned in wk151 1C, not yet shipped).
   - evidence: ai/behaviors/daily_life.py:28,813-835,710-735,768-810; .cursor/plans/wk151_royal_decrees_readiness_mvp.plan.md:181

**Recommendations:**
1. **Self-defense and pile-on reflex for walking heroes** [impact=high effort=S owner=06]
   - what: New task_router tier after defense: if MOVING with an interruptible dict target (patrol, visit_poi, explore_frontier, get_drink) and a live enemy is within ~2.5 tiles, or an ally is FIGHTING within ~6 tiles, call defense.engage(). Skip bounty, shopping, quest_offer, direct_prompt, and any retreat/going_home when hp<=50%. Add a short commit window.
   - why: Removes the dumbest sight (hero strolling while goblin chews on him) and adds dramatic party pile-ons.
   - files: ai/task_router.py, ai/behaviors/defense.py, ai/behaviors/movement.py
   - risk: Digest-safe: inert with no enemies (WK67 scenario). Use is_under_attack/enemy distance, never is_damaged. Needs enemy-bearing tests; check combat-heavy soak for hero death rate.
2. **Show the motive in plain language** [impact=high effort=S owner=08]
   - what: Expose ambient_motive and detail on the hero profile snapshot; stop the derived-intent overwrite while an ambient motive is active. Map motives and goal: target types to phrases ('Scouting the Old Shrine', 'Walking the road', 'Heading to the Inn for a drink') in hero_panel activity/intent lines.
   - why: Every selected hero reads as intentional instead of 'Moving / Intent: Idle'.
   - files: game/ui/hero_panel.py, game/sim/hero_profile.py, game/entities/hero_memory.py, ai/behaviors/daily_life.py
   - risk: Read-model only; keep out of the WK67 digest; build once per snapshot, no extra get_game_state per frame (rule 11).
3. **Overhead barks and intent glyphs** [impact=high effort=M owner=09]
   - what: AI emits a motive_changed event on real switches only (not holds). A small crc32(hero_id, motive, switch_count) table picks one-line barks ('To the inn!', 'Fog ahead...'). Render for the selected hero and nearest few on screen through the existing bounded pooled label system with a ~4s TTL and the zoom LOD.
   - why: The single biggest believability win: players see heroes decide, at a glance.
   - files: game/graphics/instanced_unit_labels.py, game/graphics/ursina_unit_overlays.py, ai/behaviors/daily_life.py, game/events.py
   - risk: Perf: bounded pool, text mutation on change only, no per-frame all-hero scan; verify at 2x, zoomed out, 80 monsters. Ursina rendering is not headless-verifiable, so deferred live capture. Determinism: no RNG, event outside the digest (ambient inert <6s).
4. **Give ambient arrivals a timed payoff** [impact=high effort=M owner=06]
   - what: Add an arrival handler for linger targets: enter_building_briefly with a new task_durations 'linger' band (6-12s) or a timed rest. Honor commit_until_ms as expiry so the hero reselects after dwell. Rest at the actual target_ref, not home_building, so temples and castle read as rest or prayer. Add a min-dwell flag so full-HP rest does not exit instantly.
   - why: Roam, linger, pray and rest become visible beats instead of stop-and-flicker; temples finally get used.
   - files: ai/arrival_handlers.py, ai/behaviors/daily_life.py, ai/behaviors/task_durations.py, game/entities/hero_rest.py
   - risk: Digest-safe only if gated: set the flag solely from the ambient path (after the 6s gate). hero_rest.py is entities (Agent 05), keep it minimal and flagged. Run WK140/144/145 and WK67 tests.
5. **Fold drink and POI dice into ambient scoring** [impact=high effort=S owner=06]
   - what: Add a sim-time cooldown (about 60s after a completed drink or POI visit) to _idle_get_drink and _idle_visit_poi, or move them in as scored candidates. Apply only when now_ms>=6000 so existing RNG draw order stays unchanged before the gate.
   - why: Stops rich healthy heroes looping inn-to-inn and lets ambient variety actually show.
   - files: ai/behaviors/exploration.py, ai/behaviors/finalize_note_none
   - risk: Default-behavior change; digest-gate on the 6s window and verify tests/test_wk67_ai_boundary.py stays b73961; re-run WK144 spread test.
6. **Throttle ambient re-evaluation and fix the trace** [impact=medium effort=S owner=06]
   - what: Per hero, evaluate alternatives at most about once per 1s sim-time and reuse the active candidate between; skip the reapply and IDLE/MOVING flip when within 1.5 tiles of target; record trace and decision only on switch or every ~5s.
   - why: Smoother idle heroes (no jitter at destination) and a trace that can actually prove behavior.
   - files: ai/behaviors/daily_life.py, tests/test_wk145_hero_ai_significance_hysteresis.py
   - risk: Perf-positive but must be soaked at 2x, zoomed out, 80-monster swarm with KINGDOM_FPS_SLOWLOG. Inert before the 6s gate; WK145 tests may need trace-assertion updates.
7. **LLM latency hygiene** [impact=medium effort=M owner=06]
   - what: (a) Serve conversations on a separate worker or priority lane. (b) Stamp requests with moment type and sim time; drop stale replies on apply (retreat with no enemy within 8 tiles and hp>50%, fight with no target). (c) When an LLM action overrides, clear or override ambient memory to stop tug-of-war. (d) If FIGHTING at hp<=25% with a pending reply for >1s, run the fallback decision synchronously.
   - why: Chat feels instant, LLM heroes stop turning back or fleeing from finished fights, and low-HP heroes do not die waiting on the network.
   - files: ai/llm_brain.py, ai/behaviors/llm_bridge.py, ai/task_router.py, ai/behaviors/daily_life.py
   - risk: LLM is off in the WK67 digest; (d) fires only in combat, so inert in the no-enemy scenario. Async replies are inherently nondeterministic already; keep fallback path deterministic.
8. **Make social_linger actually social** [impact=medium effort=S owner=06]
   - what: Exempt social_linger and inn/castle rest clusters from the crowding penalty and add a small bonus for 1-2 co-lingerers (cap 3). On co-arrival, emit a paired bark or chat event.
   - why: Heroes gathering at the inn or castle reads as a living town rather than lone units avoiding each other.
   - files: ai/behaviors/daily_life.py, tests/test_wk144_hero_agency_daily_life.py
   - risk: Ambient-only, inert before the 6s gate and in the digest scenario. Watch the WK144 spread and no-clump tests (cap bonus to avoid clumping).

**Quick wins:**
- Extend hero_panel.activity_label_from_state (hero_panel.py:112-117) to map goal:visit_poi, goal:explore_frontier, goal:get_drink, goal:rest_inn, goal:going_home, goal:shopping (format from hero_profile.py:155) to readable phrases instead of 'Moving'.
- In _continue_ambient_behavior (daily_life.py:768-810) skip _append_behavior_trace and _record_ambient_decision unless the reason changed or 5s passed, so the 20-entry trace keeps real switches.
- Exempt social_linger from _crowding_penalty (daily_life.py:1502) or invert it for co-lingerers.
- In _reapply_ambient_target, return without re-sending when the hero is within 1.5 tiles of the target, and expire the motive once commit_until_ms has passed at the destination.
- Add 'explore_frontier' and 'defend_neutral' handling to the task_router self-defense tier test list, and a regression test: MOVING ranger on explore_frontier with a goblin at 1 tile must reach FIGHTING.


## [play:progression]

**Current state:** Session arc is an open-ended sandbox with no end state. Hero progression: Hero.level_up (game/entities/hero.py:573-578) gives +20 max HP, with +2 atk and +1 def per level (hero.py:299,312); xp_to_level scales x1.5 and is uncapped; no abilities or thresholds. Items (game/content/items.py, 4 rarities), POIs, Herald's Post quest givers and 3 one-shot chains (relic, Blackbanner's Toll, Ashwing's Hoard; sim_engine.py:887-897) are player-launched. Rescue/revenge exist only for Blackbanner (quest_chain.py:318-537). Pressure scales via wave_events.py (table to ~25 min, then cycles +0.5x counts, lines 302-330) and spawner epw capped at 6 (spawner.py:220). Only building tier is Palace L1-3 (special.py:22-77), which is not placeable. Castle death emits one HUD toast (sim_engine.py:1545-1546). Neither victory nor save/load exists. Pause menu is resume/graphics/audio/controls/quit.

**Issues:**
1. [HIGH] **Defeat has no consequence; victory does not exist** — Castle hp<=0 only emits CASTLE_DESTROYED, which sim_engine turns into a HUD toast. Nothing freezes, ends the run, or shows a summary. The emit sits in the per-tick combat loop, so it likely repeats. No win condition, so minute 60 has no goal.
   - evidence: game/systems/combat.py:365-368; game/sim_engine.py:1545-1546; docs/scenarios.md (claims 'pauses the game' - no code does); only test_combat.py references it
2. [HIGH] **No save/load, restart, or new-game flow** — A long session cannot be resumed or retried. The pause menu has no Restart, Save, or Main Menu. Hero stories, titles and boss kills die with the process, which undercuts the 60+ min attachment goal.
   - evidence: game/ui/pause_menu.py:114-127,265-269; grep for save_game/load_game in game/ returns nothing
3. [HIGH] **Hero levels are flat stat bumps with no felt milestones** — Levels add HP/atk/def only. There are no class perks, unlocks, level caps, or level-gated gear or POIs. Level 3 and level 12 feel alike, so growth is invisible and no hero becomes a legend.
   - evidence: game/entities/hero.py:559-590,299,312
4. [HIGH] **Attachment feedback is pin-only; most deaths and level-ups are silent** — Level-up and low-HP alerts and the Memorial Card fire only for the single pinned hero. There is no global hero-died event or toast. Unpinned fallen heroes vanish after the 30s retention cull, and no grave marks where they died.
   - evidence: game/ui/pin_alert_watcher.py:36-60; game/ui/hud.py:892-912; game/sim_engine.py:1317-1345; game/events.py (no HERO_DIED)
5. [MEDIUM] **Revenge/rescue is hard-wired to one boss template** — capture/rescue/revenge facts and kill hooks are Blackbanner-specific. Wolves, spiders, skeletons, the Warchief and Ashwing killing a hero create no grudge, so the Beowulf-style hook fires about once per game.
   - evidence: game/systems/quest_chain.py:318-537,1296-1360,1466-1520; game/content/bosses.py:100,157,202 (memory_tags killed_hero unused outside Blackbanner)
6. [MEDIUM] **Kingdom does not visibly mature** — The only tier mechanic (Palace L1-3: peasants, tax collectors, HP) is unreachable, since the building has cost 0 and is not placeable. The castle never changes. Population is capped by 8 heroes per guild. Nothing visual or unlockable marks minute 10 vs 40.
   - evidence: game/content/buildings.py:178-179; game/entities/buildings/special.py:22-77; game/ui/build_catalog_panel.py:26; config.py:25
7. [MEDIUM] **Mid/late pressure is quantitative only** — After the wave table ends, waves repeat with larger counts, and trickle spawns cap at 6 per wave. There are no new threat types, set-piece events or chapter shifts to pull a player from minute 30 to 60. Boss quests are player-launched, one-shot, and low in number.
   - evidence: game/systems/wave_events.py:62-71,302-330; game/systems/spawner.py:158-169,216-220; game/sim_engine.py:887-897
8. [MEDIUM] **Titles and scenarios are planned but unexposed** — Earned titles are stored on heroes (only the Ashwing-Bane chain mints one). Scenario goals (Frontier Hold, Lairbreaker, Prosperous Kingdom) exist only as docs. No session-start goal screen.
   - evidence: game/entities/hero.py:123,455-460; game/systems/quest_chain.py:789-821,1748; docs/scenarios.md; docs/content_backlog.md P0

**Recommendations:**
1. **Outcome layer: real defeat, scenario victory goals, end-of-run Chronicle** [impact=high effort=M owner=03]
   - what: Add a GameOutcome (running/defeat/victory) latched once. Castle hp<=0 pauses and shows an end card. Add presets (Frontier Hold survive N min, Lairbreaker, slay Ashwing). The end card lists heroes lost, bosses slain, titles, gold.
   - why: Gives every session a goal and a dramatic ending, and makes losing real.
   - files: game/sim_engine.py, game/systems/combat.py, game/ui/hud.py, docs/scenarios.md
   - risk: Digest: outcome checks are read-only and the digest scenario has castle hp>0, no scenario, no timer; default scenario=None keeps it inert. Keep timers on sim time, not wall clock.
2. **Fallen-hero feed, gravestones, and global level-up toasts** [impact=high effort=M owner=08]
   - what: Add HERO_DIED event (killer, location). Emit a toast for any hero death and level-up, with minimal throttling. Spawn a persistent gravestone marker at the death tile, reusing the poi_gravestone art. Append to Chronicle. Offer an auto-pin of the killer.
   - why: Players feel the cost of losses and get attached to non-pinned heroes.
   - files: game/events.py, game/sim_engine.py, game/ui/hud_toasts.py, game/graphics/renderers
   - risk: Digest: event is emitted only in the death path and the digest scenario has no enemies. Gravestone creation must be deterministic (no RNG). Perf: cap markers at ~20.
3. **Hero level milestones with class perks** [impact=high effort=M owner=05]
   - what: At levels 3/5/8/10 grant a class perk and a short title (Veteran, Champion). Examples: warrior cleave, ranger multishot, cleric group heal, rogue crit. Show the perk in the hero panel and on level-up. Cap scaling after level 10.
   - why: Growth becomes legible, and veteran heroes become the stars of a long session.
   - files: game/entities/hero.py, game/systems/combat.py, game/ui/hero_panel.py
   - risk: Digest: ranger Brina gains XP from fog exploration (hero.py:566), so she may reach L3 in the digest. Make perk effects trigger only in combat or with wounded allies (inert with no enemies) and verify the digest before and after.
4. **Nemesis system: generalize revenge to any hero-killer** [impact=high effort=L owner=05]
   - what: When any non-trash enemy kills a hero, the killer gets a name, +stat promotion and a 'Slayer of X' tag. Offer a generic revenge chain on the Herald's Post, reusing BLACKBANNER_REVENGE plumbing and bosses.py memory_tags.
   - why: Every death seeds a story hook; revenge wins pay off with titles and loot.
   - files: game/systems/quest_chain.py, game/content/quest_chains.py, game/entities/enemy.py, ai/
   - risk: Digest: only triggers on hero death by enemy (none in the scenario). RNG for names must use get_rng('nemesis'). Perf: cap active nemeses at 3.
5. **Kingdom tiers: Castle to Keep to Citadel, with visuals and unlocks** [impact=high effort=L owner=05]
   - what: Port the Palace upgrade onto the Castle as a player-paid command. Tier gates guild caps, build catalog entries (wizard tower, high temples) and a late-game tier. Swap the castle prefab per tier and add a banner or flag VFX.
   - why: The kingdom visibly grows, with a spending goal and unlocks to chase between minutes 10-60.
   - files: game/entities/buildings/castle.py, game/entities/buildings/special.py, game/ui/building_renderers/special_panel.py, assets/prefabs
   - risk: Digest: tier 1 is default and upgrade is an explicit player command, so the baseline is identical. Perf: one prefab swap, negligible.
6. **Chaptered late-game arc (omens, named bosses per cycle)** [impact=high effort=M owner=05]
   - what: At minutes ~25, 40 and 55 fire telegraphed chapter events: a dragon omen toast, a boss wave with an elite affix, and a rival warband that raids a building. Replace the pure 'x1.5 counts' cycle with new compositions and a named boss each cycle. Pay a prestige reward.
   - why: Gives players a reason to survive past minute 30, with dramatic peaks instead of a flat ramp.
   - files: game/systems/wave_events.py, game/systems/boss_encounter.py, game/content/bosses.py
   - risk: Digest: gate on elapsed >= 25 min. The scenario is 300 ticks with no enemies, so the table never fires. Use get_rng streams only. Perf: stay within the existing MAX_ALIVE_ENEMIES wave cap and the 80-swarm stress profile.
7. **Restart/New Game now, then replay-based Save/Load** [impact=high effort=L owner=03]
   - what: Phase 1 (S): add a Restart/New Game button to the pause menu, using the WK151 1C production reset contract. Phase 2 (L): save = SIM_SEED + ordered player command log, replayed headlessly at load, with a hash check against the stored state digest.
   - why: Lets players retry or resume long runs and keep hero stories.
   - files: game/ui/pause_menu.py, game/engine_facades/lifecycle.py, game/game_commands.py
   - risk: Digest: the command log depends on determinism being intact. Replaying a 60-min session may be slow, so add periodic snapshots. Any non-deterministic leak breaks saves. Phase 1 has no sim risk.
8. **Titles/renown surfaced: nameplates, Hall of Heroes, prestige currency** [impact=medium effort=M owner=08]
   - what: Mint titles from milestones (boss kills, level thresholds, rescues). Show them on nameplates and in the hero panel. Add a Hall of Heroes list in Chronicle. Award renown that unlocks tier upgrades or scenario modifiers.
   - why: Rewards long-term play and turns individual heroes into the kingdom's bragging rights.
   - files: game/entities/hero.py, game/ui/hero_panel.py, game/graphics/instanced_unit_labels.py, game/sim/hero_profile.py
   - risk: Digest: titles are metadata-only and not read by AI decision code in the digest path. Check hero_profile caching (WK123 perf) when adding fields.

**Quick wins:**
- Latch CASTLE_DESTROYED to fire once and set engine.paused=True, so the existing toast becomes an actual defeat beat (combat.py:365-368, sim_engine.py:1545).
- Add a global (non-pinned) toast for hero level-ups at milestone levels (5/10) and for any hero death (reuse hud_messages path).
- Add a Restart/New Game entry to the pause menu (pause_menu.py:114-127).
- Correct docs/scenarios.md, which claims the game pauses on castle loss; that is not implemented.
- Render hero.current_title in the hero panel header and in the quest tracker 'victory title' line, if not already shown.

**Open questions:**
- Can Blackbanner or Ashwing chains be launched again after completion? _live_player_quest_chain_of_type only blocks live duplicates, so repeatability is unverified.
- Do earned_titles/current_title render anywhere on nameplates or the hero panel? I only verified quest_view_panel; not confirmed elsewhere.
- Does ranger Brina level during the 300-tick digest via explore XP? This decides how safely level-gated perks can ship.
- Is the castle realistically threatened at Normal difficulty during stress play? Defeat value depends on it, and I could not simulate it headless.
- Does the CASTLE_DESTROYED emit repeat every tick (toast spam)? The combat.py:365 loop has no latch visible; confirm with a runtime test.


## [play:quests]

**Current state:** Two layers. (1) WK126 one-shot quests: 4 types (raid_lair, slay_enemy_type, find_poi, explore_far), player escrows 60/140/280g at a Herald's Post (game/systems/quest.py); hero accepts via 15%-roll walk-up plus LLM/mock accept/decline (ai/behaviors/quest_offer.py). (2) WK138-143 chains (game/content/quest_chains.py, game/systems/quest_chain.py): 5 defs, Relic (3 phases, 180g), Blackbanner's Toll (5, 260g), Ashwing's Hoard (4, 520g + dragonscale_armor + 'Ashwing-Bane' title), plus Rescue/Revenge that spawn only off a Blackbanner capture. Only Relic/Blackbanner/Ashwing are launchable, via free 'Story Chains' buttons in the Herald's Post modal (quest_create_panel.py:408). UI: ledger lives inside that modal (quest_view_panel.py); top-right text-only tracker (quest_tracker_overlay.py). Other event content: 8 scripted waves (wave_events.py), 15+ POI types. LLM only picks accept/continue/retreat; it never authors quests. Digest rails are solid (early-return when empty).

**Strengths (do not break):**
- Digest rails are disciplined: QuestSystem and QuestChainSystem early-return when empty, draw no RNG, and read time only via sim timebase.
- Declarative QuestChainDef registry makes new chains data plus a few facts.
- Capture/Rescue/Revenge is a genuinely strong narrative loop (captured, not dead, heroes with named captor and location) with ledger copy 'Captive/Rescued/Avenged'.
- Ashwing chain has real stakes: telegraphed boss abilities, dragon sfx, reward item plus title.
- LLM is non-authoritative (picks among allowed actions), has a loud mock fallback and output validators, so there is no safety exposure from LLM-invented quests.
- Dedup and re-arm rules (one live chain per type, giver re-armable) prevent quest spam.

**Issues:**
1. [HIGH] **Story Chain button launches an unassigned chain that fails on tick 1** — Panel calls launch(giver_id, chain_type) with no hero_id; auto_accept=True so accept_chain stores assigned_hero_id=None. Next update() runs _find_hero(heroes, None) -> None -> fail_chain('hero_lost'), silently. Tests/captures all pass hero_id or never tick, so it is masked. Wk146 'playtest launcher' probably does not work live.
   - evidence: game/ui/quest_create_panel.py:408; game/sim_engine.py:~898-905 (hero_id None passthrough); game/systems/quest_chain.py:930-934, 2148-2151; tests/test_wk146_quest_chain_launcher.py:47-49 (asserts active with no hero, never ticks); docs/screenshots/wk143_dragon_hunt_ui/dragon_hunt_showcase_ledger.png ('Hero: Unassigned')
2. [HIGH] **Quest and chain lifecycle is silent: no toast, sfx, or vfx** — quest_chain.py never emits HUD_MESSAGE; no subscriber maps QUEST_CHAIN_* / QUEST_STARTED / QUEST_FAILED to UI, audio or VFX. Audio map has no quest keys; vfx.py handles only boss events. Offered, accepted, phase advance, boss reveal, hero captured, rescued, completed all happen with no feedback. Only one-shot complete/fail give a 3s small-text toast.
   - evidence: game/audio/contract.py:10-47 (no quest entries); game/graphics/vfx.py:219-220; game/systems/quest_chain.py (zero HUD_MESSAGE); game/ui/hud_messages.py:31-38 (3s, cap 5); assets/audio/sfx/ (bounty_claimed, lair_cleared, ui_confirm unused for quests)
3. [HIGH] **Completed/failed chains vanish; ledger has no history** — complete_chain/fail_chain call _archive_chain, removing the chain from self.chains. get_active_chain_snapshots reads only self.chains, and completed_chains/failed_chains are read by nothing outside the system. The 'DONE' ledger card shown in wk143 screenshots is synthetic staging; in live play the card disappears the instant the quest ends. The design doc's own anti-pattern 'Silent failure' is violated.
   - evidence: game/systems/quest_chain.py:1007-1010, 2017-2025; grep completed_chains/failed_chains has no consumers; .cursor/plans/Dynamic_Quests.md anti-patterns
4. [HIGH] **Best drama is gated behind a manual button; nothing is organic** — create_quest_chain is the only launcher (UI/tests). Capture/Rescue/Revenge require an active Blackbanner chain (capture_blackbanner_hero returns None otherwise). So the capture, rescue and revenge hooks cannot occur in a normal run unless the player opens a modal and starts it. No world trigger (fortress discovered, dragon cave found) offers a chain.
   - evidence: game/sim_engine.py:920-930; game/systems/quest_chain.py:318-352 (active_chain None -> return None); game/systems/quest_chain.py:1296-1330
5. [MEDIUM] **Failure is opaque and punitive** — One-shot fail text is the generic 'A quest failed — the reward is forfeit.' with no hero, quest or reason, and escrow is burned even for no-fault causes (giver destroyed, lair cleared by someone else). Chain failure (hero_lost, target_missing, hero_captured) emits an event only; the fixed assigned hero dying kills the chain with no re-offer to another hero.
   - evidence: game/systems/quest.py:423-444, 307-327; game/systems/quest_chain.py:717-751, 878-934; game/systems/quest.py:24-26 (PM decision: no refund)
6. [MEDIUM] **Payoffs are thin; titles and boss kills are invisible** — Only Ashwing sets reward_title/reward_item; Relic and Blackbanner pay gold only. Title is stored on the hero but no UI or nameplate renders current_title outside the ledger. BOSS_DEFEATED has no toast; sfx covers only dragon start/phase/ability (no defeat/victory sting) and non-dragon bosses are silent. Rescue yields only gold.
   - evidence: game/systems/quest_chain.py:1746-1748 (only reward_title); grep current_title in game/ui, game/graphics -> only quest_view_panel; game/audio/audio_system.py:196-202; game/graphics/vfx.py:220
7. [MEDIUM] **Ledger and tracker are hard to read and hard to find** — Adventure Ledger renders only inside the Create Quest modal, in ~7px text (blackbanner capture is illegible). The tracker shows one chain, text only; no world marker, no reward/hero line. The tracker is absent in both wk146 live world captures despite an active chain. Story Chain buttons show no description, reward, or prerequisite.
   - evidence: docs/screenshots/wk146_quest_chain_live_blackbanner/quest_chain_live_blackbanner_ledger.png; .../quest_chain_live_blackbanner_world.png (only 'Elite Forces'); game/ui/quest_tracker_overlay.py:211-262; docs/screenshots/wk146_quest_chain_launcher_ui/quest_chain_launcher_ui.png
8. [MEDIUM] **Chain progress rides on LLM/mock decision moments with no deterministic driver** — Phase pursuit happens only when a QUEST_CHAIN decision moment (8s cooldown) yields continue_phase. Mock provider picks randomly among continue_phase/prepare_supplies/retreat_to_heal (and decline_chain). Chains can stall or dither with no key or under LLM latency. Relic phases 1 and 2 share the same target, so 'Recover the Relic' is a second walk with no item visible.
   - evidence: ai/decision_moments.py:299-330; ai/providers/mock/autonomous.py:78-150; game/content/quest_chains.py:70-81

**Recommendations:**
1. **Fix chain launch assignment (offer or auto-pick hero)** [impact=high effort=S owner=03]
   - what: In create_quest_chain, when hero_id is None and auto_accept: pick the nearest healthy living non-captured hero; if none exist, create status 'offered' (auto_accept=False) and keep giver.is_open. Add a test that ticks QuestChainSystem.update one step and asserts the chain is still live.
   - why: The headline story quests actually run when the player clicks them, instead of dying silently.
   - files: game/sim_engine.py, game/ui/quest_create_panel.py, tests/test_wk146_quest_chain_launcher.py
   - risk: low: player-action path only, no RNG; WK67 digest has no givers/chains so it stays byte-identical
2. **Story banners + sfx for the full quest lifecycle** [impact=high effort=M owner=08]
   - what: Subscribe a presentation hook to QUEST_CHAIN_OFFERED/ACCEPTED/PHASE_COMPLETED/COMPLETED/FAILED, QUEST_STARTED, QUEST_FAILED and BOSS_DEFEATED. Reuse the wave-toast banner (hud_toasts.on_wave_incoming) for large 4-6s banners ('Ashwing the Red has awakened', 'Astra slew Rusk Blackbanner!'). Map events to existing sfx (bounty_claimed, lair_cleared, ui_confirm, ui_error) via AUDIO_EVENT_MAP.
   - why: Every milestone becomes a visible, audible beat; the player finally feels the story advance.
   - files: game/ui/hud_toasts.py, game/engine.py, game/audio/contract.py, game/audio/EVENT_CONTRACT.md
   - risk: low: UI/audio only; events already emitted; no sim state touched
3. **Chronicle: persistent quest history and victory/failure cards** [impact=high effort=M owner=03]
   - what: Expose completed_chains/failed_chains (last ~10) as snapshot history with hero, reward, title, reason. Render a 'Chronicle' list in the ledger and keep a finished card pinned in the tracker for ~20s. Move the ledger out of the modal into a hotkey panel with readable font sizes.
   - why: Players see what happened, who earned it, and why quests failed; heroes' deeds become a visible record.
   - files: game/sim/contracts.py, game/sim/snapshot.py, game/ui/quest_view_panel.py, game/ui/quest_tracker_overlay.py
   - risk: snapshot contract change (render-only fields); no digest exposure
4. **Organic chain offers from world discovery** [impact=high effort=M owner=05]
   - what: When a Herald's Post giver exists and the player has discovered poi_bandit_fortress / poi_dragon_cave / poi_ancient_ruins, auto-offer the matching chain (status 'offered', giver '!' marker, once per chain type) and route heroes via the existing QUEST_CHAIN accept moment. Gate everything on view.quest_givers non-empty and discovered-POI state, with no RNG, so it is inert in the 300-tick digest (no givers).
   - why: Quests emerge from exploration instead of a debug-feeling button, which lights up capture/rescue/revenge in normal runs.
   - files: game/systems/quest_chain.py, game/sim_engine.py, game/systems/poi_placement.py
   - risk: digest: must early-return when no givers (precedent WK126); no RNG; test with a subprocess SIM_SEED matrix
5. **Generalize Revenge to any named-boss or elite hero kill** [impact=high effort=M owner=05]
   - what: Reuse BLACKBANNER_REVENGE machinery so a hero killed by Ashwing, the Goblin Warchief, a wave boss, or an elite spawns an 'Avenge <hero>' chain offered to the dead hero's friends, tied to the existing memorial/hero-memory records. Gate on a named-boss/elite killer, which is impossible in the no-enemy digest scenario.
   - why: Hero deaths turn into personal story hooks and a reason to fight the boss, the highest drama per code reuse.
   - files: game/systems/quest_chain.py, game/content/quest_chains.py, game/ui/memorial_card.py
   - risk: digest inert (needs a named-boss kill); verify capture/rescue tests still pass
6. **Payoff pass: titles, rewards, and visible honors** [impact=medium effort=S owner=05]
   - what: Add reward_title and reward_item for Blackbanner ('Bane of Blackbanner') and Relic (shrine blessing buff); give rescued heroes a short morale/atk buff and a 'Rescued' memory line. Render current_title under the hero nameplate and in the hero panel; add a victory sting when a boss or chain completes.
   - why: Completed quests visibly change heroes, so the player gets bragging rights and attachment.
   - files: game/systems/quest_chain.py, game/ui/hero_panel.py, game/graphics/ursina_unit_overlays.py, game/audio/contract.py
   - risk: low: reward facts only; items/buffs apply after completion, never in the digest path
7. **Legible failure and a fair second chance** [impact=medium effort=S owner=05]
   - what: Replace the generic fail toast with a reason-specific one naming hero and quest ('Astra fell; the Relic quest lapses'). On chain hero_lost, re-offer the chain to the next-best hero within ~60 sim-s. Propose to the Sovereign a partial escrow refund (50%) for no-fault failures (giver destroyed, lair cleared elsewhere); this changes a PM decision of record, so it needs approval.
   - why: Failures read as story beats and not as lost gold, which keeps players willing to fund quests.
   - files: game/systems/quest.py, game/systems/quest_chain.py, game/economy.py
   - risk: low: quest paths early-return when empty; the refund is a balance change needing Sovereign sign-off
8. **Deterministic chain-pursuit fallback for the assigned hero** [impact=medium effort=M owner=06]
   - what: In ai/, if a hero owns an active chain, is healthy, and has no pending decision or a mock/LLM answer after N seconds, issue continue_phase deterministically toward the phase target (reuse _quest_chain_move_to_phase). Gate on assigned-chain-active so it is inert in the digest. Also remove mock decline/prepare randomness for chain heroes.
   - why: Quests progress reliably without an API key or under LLM lag, so playtests do not stall.
   - files: ai/behaviors/llm_bridge.py, ai/decision_moments.py, ai/providers/mock/autonomous.py
   - risk: digest inert (no chains); uses the existing ai._ai_rng discipline, so draw no RNG before the gate

**Quick wins:**
- Replace 'A quest failed — the reward is forfeit.' (game/systems/quest.py:441) with a message naming the quest type, target and reason (reason is already passed in).
- Map quest_completed->bounty_claimed, quest_chain_completed->lair_cleared, quest_failed->ui_error, quest_chain_phase_completed->ui_confirm in AUDIO_EVENT_MAP; the sfx files already exist.
- Emit HUD_MESSAGE for QUEST_CHAIN_ACCEPTED/PHASE_COMPLETED/COMPLETED/FAILED from quest_chain._emit (one helper, 5 call sites already centralised).
- Add one-line description, reward, and prerequisite under each Story Chain button, as the wk146 plan specified (quest_create_panel.py STORY_CHAIN_CHOICES).
- Show 'Quest completed (+Ng)' using the post-tax amount actually received by the hero, and add a 'Hero:' line to the top-right tracker.


## [play:threat]

**Current state:** Five threat sources, none time-scaled in stats. (1) Lairs: 5 lairs (one per type) placed at start, never respawn; spawn from ~t=5-8s at ~113 enemies/min combined (lairs.py, lair.py 150-300) and freeze at MAX_ALIVE_ENEMIES=80 (sim_engine.py:1263-1273). (2) Trickle: archer at 5.0s, then 12s interval that the floor bug flips to 15s (spawner.py:222). (3) Scripted Warband at 30s: 11 goblins + Warchief, clustered 29 tiles from the castle. (4) Wave table, ignoring the dead table minutes: Raid 2.0, Wolf 3.75, Skel 5.5, Spider 7.25, Bandit 9.0, Horde 10.75, Boss Wave (2 BanditLords) 12.5, Demon Siege 14.25, then a x1.5 cycle at 16.0-28.25 and x2.0 from 30.0. Waves are 7-30 units. (5) POI bosses (Dragon, Overlord, Fortress). Enemies have no leash and chase the nearest target anywhere. Hit scale is 1.4x: a goblin hit is ~20 against 60 hero HP. Castle HP is 500, and a destroyed castle is an instant loss. Peak pressure is minutes 0-8, then it decays as lairs are cleared.

**Strengths (do not break):**
- Initial Warband design: clustered_near placement, a 10s warning, a boss named in the log, and a balance matrix with documented bands
- Integer-exact damage scaling at a single final boundary (scale_monster_damage); Easy/Normal/Hard compose cleanly
- Deterministic RNG streams per system and the WK128 spawn stagger
- Boss and elite runtime has real telegraph and phase scaffolding (Ashwing fire breath cone, 1.4s telegraph) and memory and revenge hooks
- Cap overflow factor 1.5 lets waves land even at 80 alive

**Issues:**
1. [HIGH] **Threat curve is front-loaded and decays; late game has no ramp** — Lairs spawn ~113/min from t~6s and are never replaced. Enemy stats are static, with no time scaling anywhere. Once lairs are cleared, the only pressure is waves of ~6/min plus trickle, against levelled heroes. This is the likely mid/late lull.
   - evidence: lairs.py:69-114 (initial only); difficulty.py:97-115 (fixed multipliers only); lair.py:100-250 rates; wave_events.py:62-71
2. [MEDIUM] **Trickle spawner escalation is inverted** — The initial interval is 3500*2+5000 = 12000 ms, but the 'escalation' step is max(15000, interval-500). After the 10th spawn the trickle slows from 12s to 15s and never speeds up. The pool tier also uses spawner.elapsed_ms, which freezes while the cap is full.
   - evidence: spawner.py:85-87, 217-222, 159-165; config.py:120-123
3. [HIGH] **Table waves arrive as a drizzle, not a raid** — random_edge and all_edges draw an independent position along a 250-tile edge per enemy. WK137 diagnosed this exact strung-out trickle for the initial wave and fixed it only there. Raid, Wolf Pack and the rest still scatter, and a 125-tile march staggers arrivals further.
   - evidence: wave_events.py:417-434 vs 377-416; wave_events.py:78-92; wk137 config note config.py:81-86
4. [HIGH] **H=6 'hard matched' band: the Warchief rally fires once** — The balance matrix runs the wave isolated: lairs cleared and spawner off. Deaths scale together across hero counts, so 6 heroes win 100%. The Warchief rally declares cooldown_ms=6000 but resolves once, because telegraph_started_at_ms stays set and begin_rally never re-arms. The fight never lengthens for small rosters, which is the missing convex lever.
   - evidence: boss_encounter.py:266-269, 874-913; bosses.py:50-59; wk137_balance_probe.py:190-200; test_wk137_initial_wave_balance.py docstring
5. [MEDIUM] **Generic BanditLords are renamed 'Rusk Blackbanner' and trigger revenge chains** — BOSS_DEFS is keyed by enemy_type, so every bandit_lord (Boss Wave x2-3, Fortress POI) is registered with Rusk's def. _prepare_boss_object overwrites its name, and _is_blackbanner_revenge_boss matches name == 'Rusk Blackbanner'. Duplicate unique bosses dilute the WK141 epic, and any wave lord that kills a hero can prime Blackbanner revenge state.
   - evidence: bosses.py:148-160,176-179; boss_encounter.py:444-449, 710, 532-536
6. [MEDIUM] **Boss moments are sparse and mostly untelegraphed** — There is no boss content between the 0:30 Warchief and the 12:30 Boss Wave. Elites (WK139) are only produced by the Blackbanner quest chain. DemonOverlord (500 HP, hit ~42) has no BossDef, so no phases or telegraph, and two hits kill a hero. Audio and telegraph cues are dragon-only; non-dragon bosses are silent.
   - evidence: quest_chains.py:224 (sole spawn_elite_enemy caller); bosses.py:BOSS_DEFS; audio/contract.py:26-30; enemy.py:152-161
7. [MEDIUM] **Wave and town alerts are weak** — The wave_incoming toast has a name only: no edge or direction and no audio. Its countdown uses wall-clock pygame ticks while the warning is in sim seconds, so at FAST 2x it reads 10s but spawns in 5 real seconds. There is no town or castle under-attack alert (only the interior-view panel), yet the castle has 500 HP and a loss is instant. CASTLE_DESTROYED re-emits every tick.
   - evidence: hud_toasts.py:28-37; wave_events.py:227-233; combat.py:362-368; audio/contract.py (no wave_*)
8. [MEDIUM] **Cap handling hard-freezes sources and wave overflow trims oldest enemies silently** — At 80 alive, trickle and lair timers stop and resume as a burst when kills open slots. Waves may take 120, and _reserve_wave_spawn_slots deletes the oldest alive enemies from the list, which could include a Warchief or boss, with no VFX or event. The next table wave also waits for _active_wave_def to clear, so one straggler stalls the schedule and then releases a backlog.
   - evidence: sim_engine.py:1263-1273; wave_events.py:236, 332-348, 438-444

**Recommendations:**
1. **Reshape the opening: set piece first, lairs wake after, then ramp** [impact=high effort=S owner=05]
   - what: Lair spawn_timer starts at -45s so lairs are dormant until ~t=75s, after the 30s Warband resolves. Apply a lair rate scalar of 0.5 at 1:15 rising linearly to 1.0 at 6:00 (implemented as effective_dt scale in LairSystem.spawn_enemies). Target curve: 0-0:30 calm with the archer at 5s; 0:30 Warband spike; 1:15 lairs wake; 2:00 Raid; 6:00 full pressure.
   - why: A readable spike-breath-climb opening instead of a continuous flood where the Warband is lost in lair traffic.
   - files: game/systems/lairs.py, game/entities/lair.py, config.py
   - risk: Digest: lairs only produce enemies after t>=5s and the digest has no enemies, so the delay is strictly inert. Re-run lairs-on soak at 2x with the 80 swarm. Perf-neutral or better.
2. **Late-game escalation: time stat ramp plus lair regrowth** [impact=high effort=M owner=05]
   - what: In DifficultySystem.apply_to_enemy add a sim-minute ramp from min 10: HP x(1+0.04*(min-10)), cap x1.6; damage unchanged because it is already 1.4x. Add lair regrowth: when live lairs < 3, queue a new lair >=40 tiles from the castle every 240 sim-s via get_rng('lair_system'), announced by a toast and a bounty hook, with a cap of 5.
   - why: Gives the endgame teeth without more units, so the 80-unit readability and perf ceiling is untouched, and creates fresh lair-clear targets for heroes and bounties.
   - files: game/systems/difficulty.py, game/systems/lairs.py, config.py
   - risk: Digest: no enemies in the scenario and the ramp is gated on minute>=10, so inert. Determinism: use sim timebase only. Perf: neutral since counts are unchanged; lair placement is a one-off draw.
3. **Cluster table waves so they arrive as a pack** [impact=high effort=S owner=05]
   - what: Route random_edge to the existing clustered_edge placement (jitter 3 tiles) and all_edges to 4 clusters. Optionally spawn at ~45 tiles from the castle along the chosen bearing, as the initial wave does, when the wave is announced. Update the tests that pin table-wave RNG order or positions.
   - why: Raids look and play like raids: a visible column, a focus-fire fight, and a wave_cleared payoff.
   - files: game/systems/wave_events.py, tests/test_wk61_r11_wolf_pack_spawn.py
   - risk: Digest-safe because the first table wave is at 2:00. RNG draw order changes only for table waves. Perf: concentrated spawns raise separation and AI load, so soak at FAST 2x, zoomed out, 80 swarm; WK128 stagger cap 4 already helps.
4. **H=6 lever: make the Warchief rally repeat** [impact=high effort=M owner=05]
   - what: Honor the declared cooldown_ms=6000 for hp_below rally: re-arm after resolve, max_uses=3, nearby_limit 4->6, spawn_cap 3. Keep the 1.2s telegraph. Re-run the 10-seed subprocess matrix (SIM_SEED env before import) for H=10/8/6. If H=10 exceeds 1.5 deaths, lower goblin_count 11->10 as the counter-lever. Also add a lairs-on realistic variant of the H=6 band.
   - why: Fight length becomes convex in roster size: small rosters face more reinforcements per kill, which the isolated wave could not do. This fixes the unreachable band without a Sovereign leveling cap.
   - files: game/systems/boss_encounter.py, game/content/bosses.py, tests/test_wk137_initial_wave_balance.py
   - risk: Digest: the Warchief exists only after 30s, outside the no-enemy scenario. Needs QA matrix re-baseline (tests/test_wk137_initial_wave_balance.py). Perf: +9 goblins max.
5. **Fix boss identity and give Demon Overlord a telegraphed attack** [impact=medium effort=M owner=05]
   - what: Stop keying BOSS_DEFS by enemy_type alone: attach Rusk's BossDef explicitly (boss_def attr) only in the Blackbanner chain, and give wave and POI BanditLords a generic 'Bandit Warlord' def. Add a Demon Overlord BossDef reusing the cooldown-cone code: ground slam, cooldown 10s, telegraph 1.4s, damage 30. Map the telegraph audio generically instead of dragon-only.
   - why: Named bosses stay unique, and the 42-damage Overlord stops one-shotting heroes without warning. This also gives fair boss telegraphs outside the dragon.
   - files: game/content/bosses.py, game/systems/boss_encounter.py, game/audio/contract.py
   - risk: Low. No digest exposure (no enemies). Update the WK142/WK143 boss tests.
6. **Seed elite raiders into table waves to fill the boss gap** [impact=medium effort=S owner=05]
   - what: Use the existing spawn_elite_enemy with a deterministic spawn_key (f'wave:{idx}:elite'). 1 elite in Skeleton Patrol (5.5), Bandit Ambush (9.0) and every second wave afterward, max 2 affixes, drawn from the existing banner_bearer, frenzy and other affixes with tell and counterplay metadata.
   - why: A recognisable mini-boss every ~3.5 min between the Warchief and the 12:30 Boss Wave, and it exercises the WK139 elite UI that currently only appears in one quest chain.
   - files: game/systems/wave_events.py, game/content/elite_affixes.py
   - risk: Digest: waves are after 2:00, inert. Elite aura loop is O(n) at spawn only. Perf low.
7. **Alert pack: wave direction, sim-time countdown, horn SFX, castle-under-attack** [impact=high effort=M owner=08]
   - what: Add edge, eta_sec and position to the wave_incoming payload by choosing the edge at warning time. HUD toast reads 'from the NORTH' with a minimap arrow. Drive the countdown from sim seconds scaled by game speed. Add 'wave_incoming' horn and castle-HP<40% alarm to the audio contract, and a red vignette or edge flash. Emit CASTLE_DESTROYED once.
   - why: The player can read and react to the threat, and the 10s warning stays true at 2x speed.
   - files: game/ui/hud_toasts.py, game/systems/wave_events.py, game/audio/contract.py, game/ui/hud_radar.py
   - risk: Choosing the edge at warning time moves the RNG draw earlier, but only for table waves (after 1:50), so digest-safe. UI cost negligible.
8. **Soft cap and non-destructive overflow** [impact=medium effort=M owner=03]
   - what: Replace the hard freeze with a soft cap: lair and trickle timers tick at 0.5x from 60 alive and 0x at 80. In _reserve_wave_spawn_slots trim only non-boss, non-elite, non-wave enemies, farthest from the castle first, and emit an event. Let a wave queue behind a straggler for at most 20s before force-clearing _active_wave_def.
   - why: Late swarms ramp smoothly instead of freezing then bursting, bosses never vanish, and the schedule does not stall on one stuck unit.
   - files: game/sim_engine.py, game/systems/wave_events.py
   - risk: Digest-safe (no enemies). Perf: reduces burst spawn spikes. Check the 2x/80-swarm soak and the FPS slowlog.

**Quick wins:**
- Fix the trickle floor: spawner.py:222 max(15000,...) -> max(8000,...) so the interval actually shortens from 12s
- Add 'wave_incoming' (horn) and generic boss_ability_telegraphed SFX to game/audio/contract.py; non-dragon bosses are silent today
- Delete or mark the dead minute values in _WAVE_TABLE (3.0..25.0); real times are 2.0+1.75*i. The docs and table mislead tuning
- Emit CASTLE_DESTROYED once instead of every tick (combat.py:365-368)
- Apply the unapplied WK147 wave-table bumps (Raid 8->12, Wolf Pack 6+4->8+6) now that damage is 1.4x, or record that they were declined

**Open questions:**
- Is the 5-lair, ~113/min lair flood actually reaching the cap in real play, or do hero kill rates and bounties hold it down? Needs the telemetry from a soak: alive-enemy count per minute, lairs alive per minute
- Does any other system respawn or replace cleared lairs (nest growth, POI combat)? grep found none, but a runtime check is needed
- Are Easy and Hard intended to inherit the ramp? DEV_MODE defaults to Easy
- How legible are 80+ billboards in the instanced renderer at FAST zoomed-out? That needs live capture by Jaimie, not a headless read
- Is the Boss Wave BanditLord renaming to 'Rusk Blackbanner' visible in play today (name labels, ledger entries)?


## [play:uiux]

**Current state:** Pygame HUD composited to a 1920x1080 surface and uploaded as a texture (Ursina). Top bar (top_bar.py:258-297) shows Gold/Heroes alive/Enemies/Wave plus a small boss text panel. Left column holds hero/building/enemy panels, the pinned watch card and a 246x180 minimap (hud_radar.py, dots only, not clickable). Bottom bar has Recall/Memorial plus Build/Hire/Bounty/Go-To buttons with hotkey chips and tooltips (command_bar.py). The speed bar floats bottom-right (hud_layout.py:112). Messages are a 5-slot, 3s, 18px stack at top-left (hud_messages.py). Wave and POI toasts are top-center (hud_toasts.py). Boss and elite info is a 360px text panel at top-right. Modals are the Create Quest/Adventure Ledger modal, build catalog and pause menu. Fonts are pygame default Font(None, 16/20/28) with no UI scale (theme.py:43-48). main.py launches straight into gameplay, so there is no main menu. The sim emits no hero-death or building-under-attack event.

**Issues:**
1. [HIGH] **Crises are unannounced: no hero-fell, building-under-attack or minimap alert** — Low-health alerts fire only for the PINNED hero, once per 30s. No message appears when an unpinned hero dies. A non-interior building under attack is shown only as 'UNDER ATTACK' text inside its selected panel. GameEventType has no HERO_DIED or building-attacked event, so the player cannot answer 'where am I in danger' without scanning the map.
   - evidence: game/ui/pin_alert_watcher.py:40-57; game/events.py:11-58; game/ui/building_renderers/__init__.py:127; game/entities/buildings/base.py:264; game/engine.py:830-841 (rumble only when the interior view is open)
2. [HIGH] **Per-kill spam drowns the rare critical messages** — Every kill emits a yellow 'X slew a Y (+g,+xp)' (same color as lair-clear and bounty). The log is a 5-slot FIFO with 3s lifetime and 18px text. In an 80-monster swarm, 'House destroyed' and 'Castle' warnings scroll out within seconds. There is no priority, coalescing or sticky tier.
   - evidence: game/sim_engine.py:1503-1509; game/ui/hud_messages.py:33-37,299-301; docs/screenshots/wk142_rescue_revenge_ui/ui_panels_sidebar_split.png (3 kill lines bury 'House destroyed')
3. [HIGH] **Missing-glyph tofu boxes in alerts and the Recall button** — Alert strings use the glyphs warning-sign, star, beer mug and check mark, but messages render with default pygame Font(None), which has no glyph for them. The capture shows a tofu box before 'Gareth is low health!', and the Recall button reads '[] Gareth'. pause_menu.py:124 already documents this pitfall. The pin icon works only because it uses a SysFont emoji font.
   - evidence: game/ui/pin_alert_watcher.py:57,64,74,81; game/ui/hud_panel_buttons.py:130-131 (working emoji font); screenshot ui_panels_sidebar_split.png (message at y=135 and Recall button at bottom-left)
4. [HIGH] **Speed-pause shows no PAUSED overlay, so the game looks frozen** — The big PAUSED dim overlay renders only when engine.paused is true (modal or menu pause). The speed-bar pause (multiplier 0.0) freezes the sim with only a 14px 'Paused' caption under the bar and a dark active button. The sim stops ticking while the camera still pans, which reads as a hang.
   - evidence: game/engine_facades/render_coordinator.py:169; game/engine_facades/lifecycle.py:79; game/ui/speed_control.py:409-461
5. [MEDIUM] **Top bar cannot answer 'is money trending up' or 'are heroes OK'** — The bar shows a raw Gold integer, 'Heroes: N alive' and 'Enemies: N', with no income delta, spend and income trend, no hero health summary, and no wave countdown outside the transient toast. 'Heroes: 0' with 'Enemies: 80' gives no sense of urgency (flat red 20px text). Enemy red on tan is low contrast.
   - evidence: game/ui/top_bar.py:262-292; screenshots ui_panels_sidebar_split.png and wk143 dragon_hunt_showcase_world.png (top bar)
6. [MEDIUM] **No at-a-glance hero roster; the minimap is passive** — Hero HP is visible only by selecting or pinning one hero. The bottom bar is about 55% empty (screenshots, x=980 to 1920). The minimap has no camera-viewport rectangle, no click or drag to jump, and only 2px enemy and hero dots with no HP tint or alert pulse. Nothing in the code handles minimap clicks.
   - evidence: game/ui/hud_radar.py:188-364 (dots only); grep finds no minimap click handler in game/input or ursina_app_input; docs/screenshots/wk143_dragon_hunt_ui/dragon_hunt_showcase_world.png (empty bottom bar)
7. [MEDIUM] **Boss encounter UI is a tiny text panel with no HP bar** — Dragon and boss state is a 360px top-right text panel ('Phase | HP: 45% | Tell: Fire Breath') in 16px type. It has no bar, no phase pips and no urgency flash, so a dragon fight lacks drama. The world-space telegraph is the only dramatic cue.
   - evidence: game/ui/top_bar.py:173-229,122-171; screenshot wk143_dragon_hunt_ui/dragon_hunt_showcase_world.png (top right)
8. [MEDIUM] **Small fixed fonts, no UI scale, low-contrast modal text, stray panel ornaments** — Body and small fonts are 20/16px with no scale setting, so quest-modal text is about 11px at 1920x1080 and unreadable at 4K. The quest modal shows green '$60' price text on tan, and 'Choose a quest type above.' in grey on tan. The 9-slice texture shows stray tan bars behind hero-panel text ('Vitals', 'Out |') and top-bar stripes. The build catalog has no per-building description or tooltip. The help overlay omits the N Go-To key. There is no main menu or title screen.
   - evidence: game/ui/theme.py:43-48; docs/screenshots/wk142_rescue_revenge_ui/wk142_blackbanner_rescue_modal_active_1920x1080.png; ui_panels_hero.png (x=65-80, 152-167 bars); game/ui/build_catalog_panel.py:211-251; game/ui/hud.py:689-706 vs pause_menu.py:136 (N key); main.py:56-90

**Recommendations:**
1. **HUD threat-alert watcher with minimap pings** [impact=high effort=M owner=08]
   - what: Add a presentation-only watcher in game/ui, modeled on PinAlertWatcher, polling game_state each frame. It edge-detects heroes going dead, buildings with is_under_attack (3s window only, never is_damaged) and low castle HP. It fires a debounced sticky red alert ('Marketplace under attack', 'Brina has fallen') and a pulsing minimap ring. Clicking the alert or ring centers the camera.
   - why: Player instantly knows where and what is in danger, which is the core Majesty indirect-control loop.
   - files: game/ui/pin_alert_watcher.py, game/ui/hud.py, game/ui/hud_radar.py, game/ui/hud_messages.py
   - risk: low: read-only of sim state, no sim edit, digest untouched. Use sim_now_ms for debounce.
2. **Message priority tiers and kill coalescing** [impact=high effort=S owner=08]
   - what: Give add_message a priority (info, loot, crisis). Coalesce consecutive kills per hero within about 4s ('Aldous slew 5 wolves, +40g'). Dim routine tiers. Keep crisis messages 8s with a left color bar. Raise the cap from 5 to 7 and use a 20px font. Do the aggregation in the HUD, not in sim emit, so the sim event stream stays unchanged.
   - why: Crisis lines stay readable in a swarm while routine rewards still feel satisfying.
   - files: game/ui/hud_messages.py, game/engine.py
   - risk: low: UI-only. Do not change _emit_hud_message in sim_engine.
3. **Fix tofu glyphs in alerts and the Recall button** [impact=high effort=S owner=08]
   - what: Replace the warning, star, beer-mug and check-mark glyphs with ASCII tags or small drawn icons ('!' badge, 'LV' chip), or route alert text through the SysFont emoji-capable font already used for the pin. Fix the Recall button label the same way.
   - why: Removes the obvious broken-box artifact on the most important red alerts.
   - files: game/ui/pin_alert_watcher.py, game/ui/hud_panel_buttons.py
   - risk: low
4. **Show PAUSED overlay and Space/P hotkey on speed-pause** [impact=high effort=S owner=08]
   - what: In render_coordinator, show the PAUSED dim and banner when engine.paused OR get_time_multiplier()==0. Add a sim-time-independent pulsing 'PAUSED - press Space' tag, and draw the active speed button with an accent frame instead of dark and light inversion.
   - why: The player never mistakes a deliberate pause for a hang, and the current speed is readable at a glance.
   - files: game/engine_facades/render_coordinator.py, game/ui/speed_control.py
   - risk: low: pure render. Verify the Ursina HUD texture upload dirties when pause toggles.
5. **Top bar: income trend, hero health, wave countdown** [impact=high effort=S owner=08]
   - what: Add a rolling 60s sim-time gold delta ('+34/min' green, '-12' red) sampled in the HUD from game_state gold, not in sim. Show 'Heroes 7/10' with a worst-HP tint. Pulse the Enemies count when above the swarm threshold. Show a next-wave countdown chip. Raise text to a 24px title font.
   - why: Answers 'is money trending up' and 'are heroes OK' without opening any panel.
   - files: game/ui/top_bar.py, game/ui/hud.py
   - risk: low: HUD-local state. Use sim_now_ms, not wall clock.
6. **Bottom-bar hero roster strip** [impact=high effort=M owner=08]
   - what: Fill the empty bottom-bar area with a clickable strip of hero chips: class color, 3px HP bar, state icon (fighting, resting, questing, dead) and click-to-select-and-center. Cap at about 12 chips with overflow '+N'. Use red-flash chips for a hero below 25% HP.
   - why: One glance shows who is wounded, who is out questing, who is idle, and makes it one click to follow them.
   - files: game/ui/hud.py, game/ui/hud_layout.py, game/ui/hud_summaries.py
   - risk: low: reads hero profiles already in game_state. Mind HUD texture upload cost (see the fps guardrails rule), so throttle recompose to about 4Hz.
7. **Interactive minimap** [impact=medium effort=M owner=08]
   - what: Draw the camera viewport rectangle. Make the minimap click-to-center and drag-to-pan. Enlarge enemy dots to 3px, tint hero dots by HP, and add pulsing rings for under-attack buildings and boss telegraph. Show a swarm blob when more than 10 enemies cluster.
   - why: Fast navigation to crises and an at-a-glance view of where the swarm is coming from.
   - files: game/ui/hud_radar.py, game/graphics/ursina_app_input.py, game/ui/hud.py
   - risk: low: input routing in ursina_app_input needs Agent 03 consult. Keep the radar throttle (KINGDOM_RADAR_HZ).
8. **Dedicated boss bar** [impact=medium effort=S owner=08]
   - what: Render a top-center wide HP bar (about 600x18) with the boss name, phase pips, a telegraph name flashing in red during the tell window, and a short 'ENRAGED' state banner. Reuse the existing boss snapshot getters. Keep the elites line below it.
   - why: Dragon and boss fights get a Majesty-grade focal point and readable counterplay.
   - files: game/ui/top_bar.py
   - risk: low: reads existing snapshots only.

**Quick wins:**
- Replace the tofu alert glyphs in pin_alert_watcher.py:57,64,74,81 with ASCII ('[!]', '[LV]', '[INN]', '[+]').
- Show the PAUSED overlay when get_time_multiplier()==0 (render_coordinator.py:169 condition).
- Add N Go-To Flag to the HUD help overlay (hud.py:689-706) and the Build catalog hint, matching pause_menu.py.
- Lift reward-price text contrast in quest_create_panel (replace green $ on tan with dark green or gold on a dark chip) and bump 'Choose a quest type above.' to a readable grey.
- Move the speed bar next to the bottom bar's left edge of the empty area and make 'Paused' and 'Fast' labels 20px accent-colored.



# ============ TRACK: CONTEXT ============


## [ctx:backlog]

**Current state:** Mined 12 docs. SHIPPED (never re-propose): v1.6.0 waves/difficulty/guild cap/starting kingdom/guardhouse arrows/3D bounty flags/Mythos perf+instancing (CHANGELOG 45-108); v1.6.1 items, 17 POIs, Herald quests (CHANGELOG 3-43); WK138-143 chains/bosses/elites/rescue-revenge/Dragon; WK140-149 hero AI; GPT-audit Rounds 0-D (DTOs, god-file splits, BUILDING_DEFS) except Move 12; Oct-24 eval fixes (chat input, prices, label priority, bounty placement mode, F12, truthful intent; evaluation_implementation_results). PARTIAL: zone atmosphere (fog tint only, ursina_app_camera.py:19-24); WK151 decrees (planned, paused); QA isolation. REJECTED/DEAD: GeoMipTerrain, underground vertical stacking, tree cuts. OPEN: clipping FIX (WK150 was evidence-only), occlusion readability, session arc/save, audio/music, combat juice, relationships/party, logging.

**Strengths (do not break):**
- Shipped, do not re-propose: Mythos instancing/perf stack, wave events, difficulty, guardhouse arrows, 3D bounty flags, items, POIs, Herald quests, chains, bosses, elites, rescue/revenge, Dragon Hunt.
- Shipped Oct-24 polish: chat input focus and draft rendering, authoritative prices, bounded selected/threat label priority, duplicate status hidden, bounty click-then-place, F12 PNG, truthful Intent wording.
- Rejected/dead, do not revisit: GeoMipTerrain LOD, underground vertical stacking (render disabled), any tree/grass density cut.
- WK150 capture harness (400-shot, hashed, deterministic) is a ready acceptance gate; zone fog tints exist for Darkwood/Mountains/Canyon.
- Quest/content hold until Jaimie playtest is explicit: no new quest templates, so propose only non-quest depth.

**Issues:**
1. [HIGH] **Hero-in-building penetration diagnosed but never fixed** — WK150 confirmed 13 S1/S2 P-class shots (12 on temple_fervus, anchors 1.08-1.5 tiles inside footprint); re-audit lists hundreds more frames. No production fix shipped. Likely mechanisms: entity separation pushes ignore footprints; hero direct-steer fallbacks skip A*.
   - evidence: game/sim/separation.py:60-87 (no walkable/footprint check, only is_inside_building at :44); game/entities/hero.py:702-705,742-748 direct move_towards; .cursor/plans/wk150_unit_building_clipping_findings.md:3-8,120-190
2. [HIGH] **No occlusion/depth treatment for billboard units vs 3D buildings** — Outside units are depth-tested, depth-write off, in 'transparent' bin with no foot-anchor lift or depth bias, so sprite quads slice into building meshes and vanish behind castle/temple/farms. WK150 explicitly deferred fade/outline as a separate readability feature; nothing built.
   - evidence: game/graphics/instanced_unit_renderer.py:386-388 (outside geom) vs :399-416 (inside/HP bars use fixed bins); game/graphics/instanced_unit_shader.py:51 (plain MVP, no bias); wk150_unit_building_clipping_audit.plan.md:57-60; wk150_unit_building_clipping_reaudit.md:1-140
3. [HIGH] **No kingdom-level session arc: game over is a toast, no win, no save** — Castle destruction only emits a HUD message; no summary, restart flow, or win condition. Oct-24 eval found no player-facing save/load and no proven onboarding-to-replay path; Early Access targets 30-45 min arcs. Save/load explicitly excluded from WK151.
   - evidence: game/sim_engine.py:1545-1546; game_evaluation_20261024.md:49-51; wk151_royal_decrees_readiness_mvp.plan.md out-of-scope list; grep save_game/victory in game/ finds none
4. [MEDIUM] **Audio feedback thin: music muted by default, no hero death/level-up/quest cues** — Music volume defaults to 0.0 and only one ambient loop exists. SFX folder has monster/dragon/UI sounds but no hero_death, level_up, quest_complete or boss_defeated stinger even though events exist. Emotional beats (loss, glory) land silent.
   - evidence: game/audio/audio_system.py:42; assets/audio/ambient/ambient_loop.wav (only file); assets/audio/sfx listing (32 files, no hero_*); game/events.py:22,49; game/audio/contract.py (no HERO_/LEVEL matches)
5. [MEDIUM] **3D combat lacks impact feedback** — Ursina path has projectile billboards and HP bars but grep finds no hit-flash, damage numbers, death fade or level-up effect hooks in the instanced renderer/shader; vfx.py draw is pygame-side. Fights read as sprites sliding and bars shrinking, weakening drama at the 80-monster swarm.
   - evidence: game/graphics/instanced_unit_renderer.py, instanced_unit_shader.py (no flash/tint/death matches); game/graphics/ursina_misc_props_sync.py:116-135 (projectiles only); game/graphics/vfx.py:220
6. [MEDIUM] **Small hero billboards vs detailed 3D set; class silhouettes unresolved** — Oct-24 eval: heroes compete with detailed ground/large building silhouettes; mixed pixel/textured/angular style inconsistent in scale and contrast. Label-pileup was fixed (VIS-07) but silhouette/contrast and front/behind clarity were not addressed.
   - evidence: game_evaluation_20261024.md:39; current_build_evaluation_20261024.md:68; evaluation_implementation_results_20261024.md:65 (only labels/brackets verified)
7. [MEDIUM] **Hero relationships/parties never started** — Idea #5 (relationship scores, companions, revenge on bonded death, party for bosses) is the only item of the six-step hero roadmap unshipped; heroes remain isolated agents despite WK142 rescue/revenge and boss chains that need group answers. Dynamic_Quests stretch also stops at two-hero rescue.
   - evidence: future_hero_development_ideas.md:103-123; Dynamic_Quests.md:59,106-109; future_hero_quest_boss_deepening.plan.md:6-24 (quest-content hold until playtest)
8. [LOW] **Silent-failure sprawl hides render/UI bugs** — Audit flagged 423 broad excepts and zero logging; now ~465 'except Exception' in game/ and logging imported in 1 file. Headless agents cannot see GPU path, so swallowed errors in graphics make regressions invisible.
   - evidence: GPT 5.5 Codebase Improvements Recommendations.md:391-394; grep 'except Exception' game/ ~465; 'import logging' in 1 file

**Recommendations:**
1. **Footprint-aware movement guard (fix penetration at source)** [impact=high effort=M owner=03]
   - what: In apply_entity_separation reject/slide any push whose destination tile is building-occupied (reuse navigation blocked cache). Add in-footprint eviction for heroes found inside non-interior footprints, and clamp hero direct-steer end positions to walkable tiles. Re-diagnose temple_fervus 3x3 footprint vs prefab first.
   - why: Heroes stop appearing inside temples/farms; removes the most visible polish defect.
   - files: game/sim/separation.py, game/entities/hero.py, game/systems/navigation.py
   - risk: Digest: separation/steer change sim positions; WK67 scenario (3 heroes, no enemies) must stay byte-identical, so only act when a push targets a blocked tile and prove with tools/determinism_guard + b73961 digest. Perf: reuse cached blocked set, no per-entity A*.
2. **Unit occlusion readability pass (silhouette + foot-anchor depth bias)** [impact=high effort=M owner=09]
   - what: Render heroes (not 80 enemies) a second time behind buildings as a tinted outline/ghost using the existing fixed-bin inside-building pattern; add small foot-anchored depth bias/lean in the unit vertex shader so quads do not slice façades.
   - why: Followed heroes stay visible behind castle/temple; no more half-sunk sprites at any orbit angle.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/instanced_unit_shader.py
   - risk: Perf: extra heroes-only instanced draw; verify at FAST + zoomed out + 80-monster swarm per rule 11. Cannot be headless-verified; defer live capture to Jaimie/main session. No digest exposure.
3. **Make WK150 audit the clipping regression gate and widen it** [impact=medium effort=M owner=11]
   - what: Reuse tools/capture_clipping_audit.py full run as before/after acceptance for fixes (target: zero confirmed P-class). Extend fixture to enemies, workers, guards, lairs/POIs and nature props, which WK150 excluded.
   - why: Proves clipping is fixed across the whole cast, not just heroes near temples.
   - files: tools/capture_clipping_audit.py, tools/clipping_audit_scenario.py, tests/test_wk150_clipping_audit.py
   - risk: Tooling only; keep multi-seed runs subprocess-based with SIM_SEED set before config import (small seed, large seeds crash noise).
4. **Run-end summary and win condition from existing chains** [impact=high effort=M owner=08]
   - what: Replace the GAME OVER toast with a modal: time survived, named heroes fallen, bosses slain, gold earned, Restart/Quit. Add a read-only win state (e.g. Ashwing slain plus Blackbanner complete) surfaced via snapshot. Defer save/load as separate L ticket.
   - why: Gives the 30-45 min playtest a satisfying ending and a reason to replay.
   - files: game/sim_engine.py, game/ui/hud.py, game/events.py
   - risk: Digest: win/lose checks must be inert in the 300-tick no-enemy scenario; read existing ledger/boss facts, no new RNG. Save/load is a snapshot-purity project (WK151 prerequisites first).
5. **Audio beats: music bed and event stingers** [impact=medium effort=M owner=14]
   - what: Add permissive-licensed music loops (calm town, threat/wave, boss) with crossfade and set a non-zero default after Jaimie approves; add stingers for hero death, level up, quest/chain complete, boss defeated mapped through contract.py.
   - why: Losses and triumphs finally have emotional weight.
   - files: game/audio/contract.py, game/audio/audio_system.py, assets/audio/
   - risk: Audio is non-authoritative (wall clock allowed per WK129); no digest exposure. Run validate_assets; track attribution.
6. **Instanced combat juice (hit flash, death fade, level-up ring)** [impact=medium effort=M owner=09]
   - what: Add per-instance flash/fade channel to the instanced unit buffer driven by existing events (hit, death, HERO_LEVEL_UP); pooled ring/burst for level-up and boss-phase changes.
   - why: Swarm fights read as dramatic and legible instead of sliding sprites.
   - files: game/graphics/instanced_unit_renderer.py, game/graphics/instanced_unit_shader.py, game/graphics/ursina_misc_props_sync.py
   - risk: Perf: shader-side only, no per-unit entities; validate with mythos_fps_soak at fast/zoom-out/80 enemies (baseline 44-49 FPS). No sim state mutation.
7. **Relationships MVP: tracking plus LLM/UI awareness, no party mechanics** [impact=medium effort=M owner=06]
   - what: Pair scores from shared combat/rescue; surface 'Companion of X' in hero panel and LLM context; bonded death triggers existing revenge hook. Gate accrual on combat/enemy presence.
   - why: Heroes feel like a fellowship; deaths hurt and fuel revenge stories.
   - files: game/entities/hero.py, game/sim/hero_profile.py, ai/context_builder.py
   - risk: Digest: WK67 scenario has no enemies, so accrual must be combat-gated and kept out of hashed fields; no AI RNG draws on empty path. Not quest content, so allowed under playtest hold.
8. **Logging facility and rate-limited error surfacing in graphics** [impact=low effort=M owner=03]
   - what: Add stdlib logging config; convert silent except-pass in ursina_* and vfx paths to rate-limited warnings (once per N seconds per site).
   - why: Live-only render failures become diagnosable from logs Jaimie can paste.
   - files: game/graphics/ursina_app.py, game/graphics/ursina_terrain_fog_collab.py, game/graphics/instanced_nature_renderer.py
   - risk: Perf: logging in per-frame paths must be rate-limited and off hot loops; no sim/determinism exposure.

**Quick wins:**
- Re-run python tools/capture_clipping_audit.py --full on the new machine now to bank a clean before-fix baseline (13 S1/S2 shots).
- Verify temple_fervus footprint: BUILDING_DEFS size (3,3) at game/content/buildings.py:158 vs prefab footprint_tiles, since 12 of 13 confirmed clips are this one building.
- Map HERO_LEVEL_UP and BOSS_DEFEATED in game/audio/contract.py to existing CC0 ui_confirm/dragon_phase sfx as placeholders.
- Turn the CASTLE_DESTROYED toast (sim_engine.py:1546) into a pause-and-summary modal with Restart/Quit.
- Add reference screenshots for ordinary-play label density post VIS-07 (only a 2.5-minute Mythos run verified it).

**Open questions:**
- Did WK58 zone atmosphere ship beyond fog color (ground tint, vegetation biases per zone)? Only ursina_app_camera.py:19-24 fog colors evidenced.
- Is the Fervus penetration cluster pathing (separation/direct-steer) or compositing of a billboard-mode building? WK150 deferred diagnosis; needs a 20-line telemetry probe.
- Do enemies, workers, guards, lairs and POIs clip like heroes? WK150 fixture excluded them.
- Does any hit-flash/death effect exist outside grep-visible files (shader uniforms, ursina_entity_render_collab)? Not found, unconfirmed.
- Is Move 12 (propose() TaskRouter) worth un-deferring? Memory says it moves the WK67 digest; requires Sovereign go-ahead.


## [ctx:gates]

**Current state:** GATE MAP (rules 04/06/11; AGENTS.md). ALL code: `python tools/qa_smoke.py --quick` = determinism_guard -> full pytest (tests/, ~252 files) -> 14 observe_sync --qa profiles. +`validate_assets.py --report` if assets/manifest touched. SIM (game/sim*, engine*, entities, systems, ai): + `pytest tests/test_wk67_ai_boundary.py` (keystone digest b73961..., 300 ticks dt=1/60, seed 3, subprocess, 3 heroes Aldous/Brina/Cora, NO enemies; hashes id,x,y,state,intent,target-type,gold + econ log len/spent/wave_number) + tests/test_wk65_engine_sim_hero_characterization.py (600-tick digest WITH enemies; worldgen-sensitive, re-baselined WK132) + test_mythos_sim_tick parity; tick-path change -> `tools/mythos_tick_bench.py` (baseline mean 2.3ms/p99 9). GRAPHICS ursina_*: headless = DTO/UV/interp/dirty-gate tests (test_wk128, mythos_*, offscreen tests that skip if no GL) + verbatim diff; LIVE-ONLY (Jaimie/main session GPU) = visuals, FPS (mythos_fps_soak 20.5min, KINGDOM_FPS_SLOWLOG, Fast+zoom-out+80 swarm), `run_ursina_capture_once.py --scenario`. UI: capture_screenshots.py (pygame path; HUD code shared with Ursina overlay) + pytest; Ursina overlay mapping live-only. AUDIO: pytest only; audibility live-only. ASSETS: validate_assets (filesystem-only) + live capture for look. TOOLS: qa_smoke + test_wk65_tooling.

**Strengths (do not break):**
- Digest-gating recipe (WK124-proven): gate new behavior on hero_class not in {warrior,ranger,cleric}, on wounded/state==FIGHTING (cleric), on local-frontier-exhausted (ranger), on enemy presence, or on timers >5 sim-sec; new per-hero fields are safe because the hash reads only id,x,y,state,intent,target-type,gold,econ log len,total_spent,wave_number. Verify with `python -m pytest tests/test_wk67_ai_boundary.py -q` (never edit _AI_DECISION_DIGEST at tests/test_wk67_ai_boundary.py:181; never trust `python -m tests.test_wk67...` printout).
- Keystone digest runs in a fresh subprocess with SIM_SEED/DETERMINISTIC_SIM pinned (tests/test_wk67_ai_boundary.py:284-325), immune to suite order; the multi-seed rule is already encoded there.
- Mythos tooling: mythos_tick_bench (headless, flag-A/B env hatches) + mythos_fps_soak (CSV, 100-shot burst, minute 15-20 verdict) + KINGDOM_FPS_SLOWLOG stage attribution is a real perf-claim standard.
- WK150 capture tool has manifest + SHA-256 integrity + fixed 50ms ticks with camera staging that never advances sim; reusable fixture (tools/clipping_audit_scenario.py).
- Ursina capture-patch mechanism (monkeypatched UrsinaApp.__init__ + env framing knobs) allows PM iteration without code edits; 250+ test files incl. parity pins (test_wk128 UV flip, test_mythos_sim_tick).
- WK151 plan already schedules --presubmit (30-90s), new-game isolation, snapshot purity and WK131 hermetic fix; do not duplicate.

**Issues:**
1. [HIGH] **qa_smoke --quick is not seed-reproducible** — --seed 3 only reaches Python global random; SimEngine seeds from env SIM_SEED (default 1) and AI RNG reseed is gated on DETERMINISTIC_SIM (default 0). Profiles run unpinned, so a red profile may not reproduce and green says little about a given seed.
   - evidence: tools/qa_smoke.py:41-52 (env only SDL_*); tools/observe_sync.py:372 random.seed(args.seed); config.py:166-168; game/sim_engine.py:107,253-271
2. [HIGH] **No regression gate for unit-in-building clipping despite sim-detectable root cause** — WK150: 12/13 confirmed clips are temple_fervus ground-anchor inside occupied footprint; telemetry flagged overlap in 393/400 shots. The metric is pure sim math but only runs inside the GPU capture tool; tests only validate the fixture, not 'zero overlaps'. Fixes can regress silently.
   - evidence: tools/clipping_audit_scenario.py:388-441 candidate_rows; .cursor/plans/wk150_unit_building_clipping_findings.md (Result, Candidate-metric limitation); tests/test_wk150_clipping_audit.py (10 tests, none assert overlap count)
3. [HIGH] **No general movement-smoothness / teleport probe** — Teleport (>1.25 tile/tick) and oscillation checks exist for ONE ranger in ONE scenario that qa_smoke --quick does not even run. Renderer interp keeps a single [prev,curr] window shifted per RENDER frame (tick_id change), so multi-tick frames at Fast/low FPS widen the lerp span; no test pins this.
   - evidence: tools/observe_sync.py:589-660 (rest_teleport_violations), qa_smoke.py:98-150 (profile list lacks ranger_guild_rest_stability); game/graphics/instanced_unit_renderer.py:558-596; game/engine_facades/lifecycle.py:191-199; memory: hero skip/teleport in frozen build
4. [MEDIUM] **Visual proof loop targets the wrong renderer and has no baseline** — SOP Phase 4b mandates capture_screenshots.py (pygame world) but the shipped game is Ursina. Only 8 Ursina scenarios exist (tax, melee, guardhouse, wizard, cleric, POI, quest giver, quest launcher); none for 80-swarm zoom-out, construction stages, boss/dragon, crowds at buildings. Manifest stores sha256 but nothing diffs against an accepted baseline.
   - evidence: .cursor/rules/06-workflow-sop.mdc:56-68; tools/screenshot_scenarios.py:1593-1745, 2220, 2522 (boss/dragon pygame-only); tools/capture_screenshots.py manifest sha256 only
5. [MEDIUM] **capture_screenshots swallows failures and exits 0** — engine.update and Shot.apply exceptions are caught and ignored, so a broken scenario yields confident-looking PNGs of the wrong state. Scenario dispatch is a hand-maintained if-chain with no registry test.
   - evidence: tools/capture_screenshots.py:145-150,178-183 (except Exception: pass); tools/screenshot_scenarios.py:3548-3610
6. [MEDIUM] **Perf gates are informational, not enforcing** — Soak verdict never changes rc and uses fps_ema>30 while accepted baseline is 44-49 (a 25% regression passes). Tick bench prints stats with no thresholds. Soak is 20.5 min and GPU-only, so it is rarely run per change.
   - evidence: tools/mythos_fps_soak.py:44,88 (FPS_GATE=30),740-748; tools/mythos_tick_bench.py:127-139; 11-fps-performance-guardrails.mdc Mythos addendum
7. [MEDIUM] **Keystone digests cannot see gated-inert behavior** — WK67 covers 5 sim-sec with no enemies; WK65 covers 10 sim-sec. The prescribed recipe (gate new behavior inert in that scenario) guarantees the digest cannot test the new behavior; only ad-hoc per-feature soaks (WK124/126/131) do, with no shared harness or metric baseline.
   - evidence: tests/test_wk67_ai_boundary.py:181-278; tests/test_wk65_engine_sim_hero_characterization.py:47-48,163-195; .claude memory project_wk67_digest_scenario_composition
8. [MEDIUM] **Static checkers have narrow reach** — determinism_guard scans only game/entities, game/systems, ai; skips game/sim, sim_engine.py, engine*.py, world*.py, worldgen.py; ignores random.choices/sample/gauss/Random(), perf_counter, uuid4, np.random. validate_assets is filesystem-only: no prefab visual-bounds vs footprint_tiles check, which is the clipping class WK150 found.
   - evidence: tools/determinism_guard.py:32-63; tools/validate_assets.py:1-20 (no mesh decoding), 330-440 (existence/key checks only)

**Recommendations:**
1. **Headless clipping ratchet test** [impact=high effort=M owner=11]
   - what: Add slow pytest that builds the WK150 fixture, runs N fixed ticks (e.g. 3-5 sim-min, seed 3 subprocess), and counts non-inside heroes with ground_anchor_inside_footprint per building type. Pin current counts as a ratchet (may only drop), explicit 0 target for temple_fervus once fixed. Exclude from presubmit.
   - why: Hero-through-roof clipping (worst visible defect in WK150) gets a fast, GPU-free regression net so the fix sprint can prove itself and not regress.
   - files: tests/test_wk152_clipping_ratchet.py (new), tools/clipping_audit_scenario.py, tools/capture_clipping_audit.py
   - risk: low (read-only on sim; no digest effect; marker-gated so --quick time rises only if included)
2. **Movement-smoothness probe (sim + interp)** [impact=high effort=M owner=11]
   - what: (a) Generalize observe_sync teleport/oscillation check to all heroes/enemies/peasants in the wk123 heavy scenario; exempt building entry/exit; add as a qa_smoke --quick profile incl. ranger_guild_rest_stability. (b) Unit-test InstancedUnitRenderer._interp_visual_position with scripted ticks-per-frame schedules (0,1,2,4) asserting bounded per-frame displacement variance and no snap misfires.
   - why: Skipping/teleporting heroes are the most recurring feel bug; this catches both sim snaps and render-interp stepping before Jaimie sees them.
   - files: tools/observe_sync.py, tools/qa_smoke.py, tests/test_wk152_interp_smoothness.py (new), game/graphics/instanced_unit_renderer.py (read)
   - risk: low (observational); if interp is later changed to accumulate per tick, that is a render change needing live GPU check
3. **Make --quick reproducible** [impact=medium effort=S owner=12]
   - what: In qa_smoke._run_profile set DETERMINISTIC_SIM=1 and SIM_SEED=<seed> in the child env before config import; have observe_sync print effective config.SIM_SEED and fail if it differs from --seed. Keep WK151 --presubmit separate.
   - why: A failing gate must reproduce on the next run; otherwise agents learn to re-run until green.
   - files: tools/qa_smoke.py, tools/observe_sync.py
   - risk: low for digests (test_wk67 pins its own env); profiles may expose previously masked flaky assertions
4. **Enforcing perf budgets with a short smoke** [impact=medium effort=M owner=10]
   - what: Add --budget to mythos_tick_bench (JSON out, fail if mean/p99 exceed baseline x1.25, compared against a same-session baseline run to absorb machine noise). Make mythos_fps_soak verdict set rc, raise gate to a window p10 > 40, and add a 3-min 'smoke' preset at Fast+zoom-out+80 swarm.
   - why: Perf regressions get caught the sprint they land instead of resurfacing as 'jittery again'; stays inside the Mythos 44-49 baseline.
   - files: tools/mythos_tick_bench.py, tools/mythos_fps_soak.py
   - risk: perf-measurement only; timings are non-deterministic and must never enter sim state or digests
5. **Ursina batch capture + pixel-diff regression** [impact=high effort=L owner=12]
   - what: New runner executes every URSINA_CAPTURE_SCENARIOS entry sequentially on the GPU box, writes PNG+sha manifest, and PIL/numpy-diffs against last accepted set with dynamic-region masks. Add scenarios: 80-swarm zoom-out Fast, construction stages, boss and dragon Ursina patches, crowd-at-building (reuse WK150 fixture).
   - why: Gives the main session one command to see every visual path (per feedback_thorough_screenshot_review) and flags unintended look changes.
   - files: tools/screenshot_scenarios.py, tools/run_ursina_capture_once.py, tools/*_capture_patch.py (new)
   - risk: none to sim; GPU-only so cannot run in headless subagents; capture must not advance sim beyond fixed ticks
6. **Fail-loud capture_screenshots + registry** [impact=medium effort=S owner=12]
   - what: Collect exceptions from engine.update and Shot.apply into the manifest and exit non-zero by default (--lenient to opt out). Replace the get_scenario if-chain with a dict registry plus a test that every name resolves. PM to update SOP 4b: pygame capture valid for HUD/panels, Ursina scenario required for world visuals.
   - why: A green capture must mean the scenario really reached the intended state; ends false-positive visual sign-off.
   - files: tools/capture_screenshots.py, tools/screenshot_scenarios.py, .cursor/rules/06-workflow-sop.mdc (PM)
   - risk: low; may surface scenarios that have been silently broken
7. **Shared behavior-delta probe for gated features** [impact=medium effort=M owner=11]
   - what: Generalize WK151 wk151_decree_probe into tools/behavior_delta_probe.py: subprocess per seed (SIM_SEED set pre-import), enemies+gold, 15-35 sim-min, emits idle share, deaths, gold, explored tiles, state-toggle rates; compare to stored baseline JSON with tolerance bands. Required evidence for any gated-inert AI/gameplay change.
   - why: Gated-inert changes escape both digests; this makes real-play behavior drift visible and reviewable without touching the keystone.
   - files: tools/behavior_delta_probe.py (new), tools/wk151_decree_probe.py (planned)
   - risk: low; must keep wall-clock metadata out of any digest
8. **Prefab bounds-vs-footprint validation** [impact=medium effort=M owner=15]
   - what: Extend validate_assets prefab check: read glTF accessor min/max (JSON only, no mesh decode) per piece, apply pos/rot/scale, and warn/error when the union bounds exceed footprint_tiles + tolerance or ground_anchor_y is inconsistent. Seed the allowlist from WK150 temple_fervus findings.
   - why: Catches oversized/misaligned building visuals at authoring time, before heroes appear to walk through roofs.
   - files: tools/validate_assets.py, assets/prefabs/buildings/*.json
   - risk: low; warn-first so Gate 2 stays green; no sim effect

**Quick wins:**
- Add `--scenario ranger_guild_rest_stability` (already has --qa teleport/oscillation assertions) to the qa_smoke --quick profile list.
- Widen determinism_guard DEFAULT_SCAN_DIRS to game/sim_engine.py, game/world*.py, game/worldgen.py, game/building_factory.py, game/engine_facades (allowlist perf_counter) and add choices/sample/gauss/Random/uuid4/np.random to the forbidden sets.
- Run pytest with -rs inside qa_smoke and print the skipped count so silent offscreen-Ursina skips (test_mythos_*, test_wk123_*, test_terrain_perf) are visible.
- Make mythos_fps_soak return nonzero when its own verdict fails and print the accepted 44-49 FPS baseline next to the window result.
- Document in 06-workflow-sop.mdc Phase 4b that capture_screenshots.py is the pygame renderer (valid for HUD/panels only) and point world-visual work at run_ursina_capture_once.py --scenario on the GPU box.

**Open questions:**
- Does the full pytest suite currently pass cleanly? WK150 notes two qa_smoke --quick runs failed on the order-dependent WK131 item-sale soak (WK151 step 1A to repair), so --quick green is presently unreliable.
- Does Panda3D 'window-type offscreen' initialize on Jaimie's machine (offscreen tests skip when it cannot)? If so, headless Ursina framebuffer capture inside pytest may be feasible; unmeasured.
- Actual wall-clock of qa_smoke --quick on the current tree is not recorded; WK151 targets presubmit 30-90s, but the broad gate cost is unknown.
- Is KINGDOM_FAST_DT_SCALING still default-off pending a balance soak? If enabled later, the interp smoothness probe must cover the larger 100ms step.
