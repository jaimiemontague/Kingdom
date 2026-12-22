# Changelog

## Prototype v2.1.0 - Game Studio Graphics Update

**December 22, 2026** · Changes since v2.0.0 (WK203–WK206)

The whole world has been remodelled. Flat character sprites are gone, and everything from the castle to the last goblin now looks worn, weathered and lived in.

### Characters in 3D

- Every hero, townsperson, monster and boss is now a 3D character, 21 kinds in all, lit by the same sun as the buildings. They have real faces and proportions, dented armor, torn and patched cloth, mud, rust, scars and matted fur.
- Characters walk with their feet on the ground, turn to face their target and land blows when the damage lands. The dead fall and fade.
- A selected hero shows through whatever is hiding them. Health bars, names and damage numbers sit clear of tall bosses.

### A rugged world

- Remodelled every building, along with the castle, town walls, monster lairs and the landmarks heroes discover. Expect worn stone, split timber, patched roofs, moss and mud. Building sites and ruins match.
- Replaced the trees, bushes, flowers, rocks and logs. The forests are as dense as before and the grass is thicker.
- Repainted the grass, dirt, cobbled roads, cliffs and water with rough, realistic surfaces.
- The sun now casts real shadows. Fires, torches, flags, arrows and spells match the new look.
- Buildings on slopes stand on proper footings instead of floating.

### Interface

- Selecting a building draws a bright rectangle around it on the ground. Closing the building's panel clears the selection.
- The build menu shows pictures of the new buildings.

### Performance and settings

- The game runs faster than before the world was remodelled. With 80 monsters at 2× speed, the test PC averages about 75–78 frames per second, up from about 47.
- Edges are smoothed by default. Set `KINGDOM_MSAA=0` to turn smoothing off or `KINGDOM_SUN_SHADOWS=0` to turn sun shadows off. `KINGDOM_UNIT_MODELS=0` brings back the old character sprites.
- The new art adds roughly 50 MB to the download.
- Building interiors keep their painted 2D art. Game rules and balance are unchanged.

## Prototype v2.0.0 - A Kingdom Reforged

**December 21, 2026** · Changes since v1.6.1 (WK137–WK202)

The first alarm sounds while your town is still taking shape. You can call defenders home, put a price on the lair sending the raiders, or trust the masons to finish the gate in time. The heroes on the far side of that gate now have their own plans, companions and reasons to come back.

### Hearthwood in 3D

- Rebuilt the castle, guilds, temple, shops, farms and cottages with timber frames, clay roofs and stonework. Construction stages show the town taking shape. Occupied buildings light their windows and lanterns as visitors arrive.
- Restored rolling terrain on Windows machines where the native noise library could fail. Added greener forests, worn roads, shorelines, rippling water, distance haze and distinctive landmarks for monster lairs.
- Redrew all five hero classes with leaner silhouettes, equipment and class-specific attacks. The earth cleric carries a jade root staff and wears a mantle of leaves. Portraits help match a hero to the figure in the field.
- Furnished building interiors now show the people actually inside. Inspect the blacksmith's weapons and armor to see their upgrade tiers. In a guild or inn, select a portrait to chat without leaving the room or resuming time.
- Meet 16 illustrated hosts, ask for news and win seals in tabletop games. At the inn, challenge Bram to a round of dice or sample one of his five brews. Recruit heroes, start research, upgrade buildings and issue castle orders while the visit stays paused.

### Walls, gates and the first siege

- Use **Fortify Town** at the castle to order a priced wall ring. Edit its outline in a paused overhead view, watch masons build it, then expand to a second ring. Gates can open for friendly traffic or be locked.
- Enemies have to reach the edge of a building to strike it. Guards respond to attacks on the walls, crews repair damage and raiders route through usable breaches. A collapsed corner no longer traps the attackers on the rubble.
- Lairs send small, staggered parties from **0:12 on Normal** and **0:08 on Hard**. These are departure times. Travel, interception and destroyed lairs determine when a threat reaches town. Party size and the number of active raiders build toward full strength at 15 minutes.
- Easy keeps its longer grace period for lair parties. Scheduled waves follow their own clock. Use **F6** and **F7** to adjust raid intensity during play.
- Wave warnings give a direction and a countdown. Castle alarms, boss health bars and better attack cues make it easier to decide when to intervene. New lairs can emerge beyond town as a game progresses.
- Death notices name the fallen. Graveyards can bring undead back into play. The defeat screen records survival time, lost heroes, bosses, tax receipts and quest history. Restart clears the previous world's exploration.

### Heroes and their stories

- Heroes pursue personal goals, remember events they witnessed and build trust with companions. They can propose expeditions, invite another hero, ask for an audience and report what they found. The simulation checks destinations and outcomes against the current map.
- Rangers and warriors hunt lairs on their own. Wounded heroes prioritize retreat and shelter. Shopping, rest and social visits take place inside the destination building.
- Displaced heroes claim vacancies at matching guilds. If none are available, they can lodge at an inn or roam until a replacement is placed. A guild under construction can reserve a place for them.
- Added an optional storyteller and an opt-in enemy commander for live providers. The commander can choose among valid rally points and eligible replacement lairs. Local play still supports hero plans, relationships and quest chains without an API key.

### Adventures beyond the gates

- Discoveries can unlock **Relic of the Old Shrine**, **Blackbanner's Toll** and **Ashwing's Hoard** at the Herald's Post. Captures and losses can lead to rescue and revenge missions.
- Open the **Quest Journal** with **J** to see offers, assigned heroes, objectives, time limits, reasons for delays and a chronicle of recent deeds. Click through to a hero or abandon a quest with confirmation.
- Heroes pursue their own assignments. Quest notices now explain successes, failures and stalled objectives. Some failures outside the hero's control return half the launch cost. Successful chains can award titles, blessings and gratitude.

### Ruling the town

- A paused welcome screen offers Easy, Normal and Hard. Royal Objectives guide a first game from recruitment through the first Herald's Post quest.
- Start with **6,300 gold** and two guilds. Heroes cost **300 gold**. Warrior, ranger and rogue guilds house six heroes each. Temples and wizard guilds house four each.
- Upgrade the castle to expand the workforce and unlock more guild and temple capacity. Set a tax stance and follow income, pending taxes and deliveries. One collector starts on duty, with another for each additional group of six living heroes.
- Fund exploration, an attack on a discovered lair or the defense of a threatened building. Reward choices and placement feedback show the cost before you commit. Place a **Go-To** flag near town or open **Royal Decrees** with **C** to call defenders home.

### Camera, controls and performance

- Pan across slopes, zoom toward the cursor, then rotate or tilt around the terrain in view. Space returns to the castle. Double-click to follow a hero or pin one for a live 3D Hero Watch view.
- Improved selection of moving heroes in crowds. Enemy health bars stay red as they shrink, and names and gold appear on hover or selection. Fixed health bars disappearing behind buildings.
- Corrected the simulation clock at 0.2×, 0.5×, 1× and 2×. Kept the performance overlay behind **F2**. Reduced rendering overhead with shared geometry and texture uploads that skip unchanged HUD rows.
- The launcher, 3D window, 2D window and Windows build metadata now agree on the version. See the [README](README.md) for setup, controls and offline play.

## Prototype v1.6.1 — Items, Inventory, & Quests

Everything from WK130 through WK136: heroes now find, carry, equip, and sell **items** (with a real inventory window), a player-placed **Herald's Post** hands out **quests** heroes accept or decline with their own LLM minds, five new **points of interest** round out the map (including a Dragon Cave with a real Dragon boss), the left sidebar and chat got a usability overhaul, and the LLM connection got a verification-and-fix pass — headlined by the chat-hang fix and gpt-5-family support.

### Items & Inventory (WK131, WK135)
- **22-item registry:** tiered weapons and armor (subsuming the old hardcoded shop lists), accessories, and consumables, each with rarity (common / uncommon / rare / legendary), stat mods, prices, and flavor text.
- **New accessory equip slot + 5-slot backpack**, with auto-equip-if-better — heroes upgrade themselves as they loot.
- **Loot drops:** bosses always drop rare-or-better, regular enemies have a small drop chance, and POI caches roll items on top of gold — all seeded and deterministic (same seed, same drops).
- **Heroes sell spare loot** they can't use while shopping, and the 25% sales tax flows to your treasury naturally.
- **A real inventory window:** rarity-colored equipment slot boxes (Weapon / Armor / Accessory with stats), a 5-slot backpack grid, and a potions row — opened from the new **Inventory button** on the hero panel, the **`I` hotkey**, or the watch-card bag button; ESC / X / click-outside closes.
- Hero panel Gear block and watch-card gear line for at-a-glance equipment.

### Quests (WK133)
- **Herald's Post** — a new player-placed building (hotkey **9**) with a Quest-Giver NPC who wanders out front wearing a classic yellow **"!"** when a quest is on offer.
- **Four quest types:** raid a lair, slay a number of an enemy type, find a point of interest, and explore far afield. Rewards are gold, **escrowed from your treasury when you post the quest** and paid to the hero on completion.
- **Heroes accept or decline via the LLM**, in character — a declined quest goes back on offer after a 15-minute cooldown for that hero.
- **Quest-create dialog and an active quest board** so you can see what's posted, who took it, and how it's going.

### Points of Interest (WK132)
- **5 new POI types:** Mysterious Well (random outcome — gold, item, monster, or map reveal), Ruined Outpost (clear it for permanent vision), Windmill Ruin, Ancient Ruins (knowledge + loot + cascade reveal), and the **Dragon Cave** — a boss arena with a brand-new **Dragon** boss guarding legendary loot.
- **Heroes' LLM context now includes nearby POIs** (in both autonomous decisions and player chat), so heroes can reason about — and talk about — what's out there.
- Per-POI item loot tables on the new loot system, and rock scatter now varies by mountain zone.

### UI & Chat (WK130, WK135)
- **Left sidebar ~10% wider** (224 → 246px) — hero cards, minimap, and panels all breathe better.
- **The chat window is finally big enough to chat in:** larger hero-menu chat and pinned watch-card chat bands, with comfortable input.
- **Panel resizing standardized:** the drag handles between sidebar segments use a consistent 8px grab band, hit-testing matches the rendered geometry exactly, panels can never overlap at any drag position, and the stale-height pop when pinning heroes is gone.
- **Modal cleanup:** stray tan artifact pixels in the shared modal panel texture were fixed at the source — cleaning up the inventory window, quest dialog, build catalog, and pause menu in one shot.

### LLM Connection (WK134, WK136)
- **The chat hang is fixed:** hero replies now deliver while the game is paused (which is exactly when you chat). Responses used to queue forever because reply polling only ran inside sim ticks.
- **gpt-5-family support:** proper token budgets and reasoning-effort controls so models like gpt-5-nano return real in-character responses instead of the canned fallback (measured ~2.5s round-trips while paused).
- **30-second conversation timeout** (autonomous decisions stay snappy at 5s) plus a "*<Hero> is thinking...*" indicator while you wait.
- **`accept_bounty` wired for real** — the LLM action existed but was silently a no-op; heroes who accept a bounty now actually commit to it.
- **Provider hardening:** failures fall back to mock *loudly* (HUD toast), a watchdog guarantees a hung provider can never freeze heroes, and the Claude provider got an `ANTHROPIC_MODEL` override off the deprecated pin.
- **New `docs/llm_connection.md`** — how to configure each provider and what heroes will (and won't) obey.

### Technical Notes
- Test suite grew from ~1,604 to **1,833 passing** (~230 new tests), including a deterministic items soak, a four-quest-type completion soak, prompt-snapshot tests, and a 28-test chat-command E2E matrix.
- The WK67 AI-decision determinism digest stayed **byte-identical** across all seven sprints — items, POIs, and quests are structurally unreachable in the digest scenario.
- Font-cache use-after-free fixed (generation-guarded across pygame re-inits — was an SDL_ttf access violation in test runs).

## Prototype v1.6.0 — The Fun Gameplay Update

Everything from WK60 through WK129 in one release: the "Make It Fun" gameplay program (waves, difficulty, hunger/food economy, taxes), a major hero-kit expansion (wizard spells, cleric heals, ranger roaming), a long UI/HUD polish arc, a ~60-sprint architecture cleanup, and the headline **Mythos performance overhaul** — 13–15 → 44–49 FPS at the 80-enemy swarm under the player's real conditions (fast speed, zoomed out), and time-flat over 20-minute soaks.

### Waves, Difficulty & Defense (WK60–61, WK122)
- **Wave events:** scheduled enemy waves with HUD warning toasts and wave-cleared notifications; compositions tuned up from the original 3–8 enemy trickles after playtesting, with wolf-pack spawn fixes so the toast always matches a real visible pack.
- **Difficulty selector:** Easy / Normal / Hard in the pause menu, with a Lock button + confirmation. Difficulty scaling is applied through a single `DifficultySystem.apply_to_enemy` path (spawner, lairs, and wave events all consistent).
- **Starting kingdom:** new games begin with a Warriors Guild, Rangers Guild, Marketplace, Guardhouse, and a starter Food Stand pre-built — straight into the action.
- **Guardhouse arrows:** the guardhouse fires at nearby enemies — now a true **two-arrow volley from two distinct points** on the building (the second arrow was silently dropped before WK122).
- **Guild hero cap (8 per guild)** with UI feedback, and hero hire cost set to 100 gold.
- **Bounty flags render in 3D** (pole, pennant, `$reward` text) — they were invisible in the Ursina renderer before.
- **Dev mode:** `$env:KINGDOM_DEV_MODE=1` gives free heroes, infinite gold, and no guild cap for sandboxing.

### Economy: Hunger, Food & Taxes (WK61)
- **Hero hunger:** heroes get hungry and buy meals at Food Stands (~10 gold), including while busy adventuring — hunger no longer silently skips fighting or broke heroes.
- **Marketplace tax flow that actually flows:** passive taxable gold accrual (100–400g every ~2 minutes) plus tax on real hero potion purchases (potions now researched/buyable in normal play). The tax collector picks it up and carries it home.
- **Hold-`G` tax overlay:** world-space `$N` labels float just above each building's roof and **draw on top of all world geometry** (fixed twice — WK122 height/layering, WK124 final on-top pass). Shows `$0` correctly while held.

### Hero Kit Expansion (WK124)
- **Wizards cast spells:** visible cast pose + purple magic-orb projectile, with kiting behavior — no more melee-poking wizards.
- **Clerics heal:** clerics move to support wounded allied heroes and heal them with a visible green heal orb.
- **Rangers roam in the late game:** once nearby fog is exhausted, rangers head out to the frontier instead of going idle near the castle (~10-minute seize-up fixed).
- All new class behaviors are gated to be inert in the deterministic AI-decision scenario — the WK67 digest stayed byte-identical (no behavioral re-baseline).

### Hero AI Reliability (WK125, WK127, WK129)
- **Pause-frozen monotonic sim clock (WK125):** all gameplay timing now runs on a sim clock that freezes while paused and scales with game speed — fixes heroes freezing after long pauses / wall-clock jumps.
- **Midgame idle-defend fix (WK127):** heroes no longer get permanently pinned "defending" their guild after ~15 minutes. The defend-home hijack fired on `is_damaged` (true forever once repairs stall); it is now threat-gated (`is_under_attack` 3s window or a live enemy within range). Also fixed the same-disease rest bug and a zero-purchase shopping loop. Verified with a 35-sim-minute realistic soak with per-minute movement telemetry.
- **Audio timing (WK129):** sound cooldowns are back on the wall clock (audio is non-authoritative presentation) — fixes every sound playing once then muting forever after any pause, and doubled cooldowns at Normal speed.

### Quests, POIs & Exploration
- **Points of interest** across the map (wizard tower and friends) with discovery toasts, hero POI interactions, and the underground/dungeon interaction path.
- **Quest/travelogue panel and building-interior micro-views** in the right panel (Enter Building, interior occupant views), polished across the UI sprints.

### UI & HUD Polish (WK61, WK93–103 follow-ups, WK115, WK121, WK122, WK124)
- **Readable hero chat:** the cramped chat popup became an in-column split layout — hero sheet shrinks/scrolls on top, chat gets a readable band below, at both 1024x576 and 1920x1080.
- **Resizable left sidebar:** draggable split handles between left-column segments (works with the Ursina pointer), with WK115 polish — no floating orphan drag bar, hero cards no longer cramped, pinned watch-card chat grows properly.
- **Watch card fixes (WK121):** clicking the pinned hero watch-card header no longer maximizes it over the entire left sidebar.
- **Guard & tax-collector selection (WK122):** clicking a guard or the tax collector opens their info panel instead of crashing — the panels existed since WK49 but the selection wiring was broken.
- **Building panels:** Guild / Inn / Marketplace menus show building HP like the guardhouse; defensive-building panels show HP, guard stats, and Demolish.
- **Enemy sounds** wired for all enemy types; horn SFX on wave warnings.

### Architecture & Stability Program (WK62–WK122, ~60 sprints — summarized)
- **Hard sim / render / AI boundaries:** the renderer consumes frozen render DTOs and can no longer mutate sim state; the AI works through a read-only `AiGameView`; presentation state split out of the sim snapshot.
- **God-file decomposition:** `sim_engine.py`, `engine.py` (actions/selection/lifecycle facades), `hero.py` (mixins), `input_handler.py`, `audio_system.py`, `ursina_renderer.py` (6 slices), the terrain/fog collab (1783 → 170 LOC), `ursina_app.py` (camera/input/overlay/frame-loop), and `hud.py` (11 slices) — all behind delegating wrappers, verbatim-diff gated.
- **Dedup & dead-code:** single-source `BUILDING_DEFS` registry, `ENEMY_STATS` table, shared AI movement/engage helpers, AI vocab consolidation, the 8 WK34 zombie building types purged, dead SystemRunner wiring deleted.
- **Determinism as the safety net:** the WK67 300-tick AI-decision digest (`b73961…`) stayed **byte-identical across the entire program** — every refactor provably behavior-preserving. The test suite grew from ~339 to **1,537+ passing tests**.
- Correctness wins along the way: double sim-time advance fixed, pause time-leak fixed, pathfinding got a deterministic per-frame budget (with defer-not-wipe so heroes never lose a valid path), entity IDs everywhere.

### Performance: The Mythos Overhaul (WK123 + Mythos + WK129) — the headline
- **FPS time-degradation fixed (WK123):** two slow leaks (a unit-overlay leak and dead-hero accumulation) made FPS decay after 10+ minutes; both fixed and pinned by a leak regression test + a 20-minute soak harness. Long sessions are now **time-flat**.
- **GPU unit instancing default-on** with full overlay parity (HP bars, name labels, gold labels — the gap that kept it opt-in before), plus the upside-down-sprite fix and unit blob shadows off.
- **Sim-tick stack + engine config pass:** vsync handling, HUD zero-copy texture upload, spawn-hitch elimination (building-prefab prewarm + multi-enemy wave spawns staggered across ticks — `KINGDOM_SPAWN_STAGGER`, default on). Hero spawning no longer micro-lags.
- **Result at the gate scenario** (≥20 heroes + ≥20 buildings + ≥75 enemies, fastest speed, zoomed out, sustained 20+ minutes): **15.4 → 48.6 FPS windowed, 13.1 → 44.4 FPS maximized**, with 149/150 soak samples above 30 FPS in minutes 15–20. Sovereign playtest accepted.
- **WK129 polish:** heroes entering buildings are pinned at the building anchor in the instanced renderer — no more sprites rubberbanding across the facade on enter/exit.
- Forest density untouched throughout — all gains came from rendering/sim optimization, never from cutting trees or grass.

### Performance Summary
| Metric | v1.5.8 | v1.6.0 |
|---|---|---|
| FPS @ 80-enemy swarm, fast speed, zoomed out (windowed) | 15.4 | **48.6** |
| FPS @ 80-enemy swarm, fast speed, zoomed out (maximized) | 13.1 | **44.4** |
| FPS after 15–20 min of play | degrades (leaks) | **time-flat** (149/150 soak rows >30) |
| Hero/wave spawn micro-hitches | frequent | **eliminated** (prewarm + staggered spawns) |
| Test suite | ~339 tests | **1,537+ tests** |

## Prototype v1.5.8 — Major FPS Leap with Tree Instancing, Terrain Fog Shading, and Batching

### Performance Summary
| Metric | v1.5.7 | v1.5.8 |
|---|---|---|
| `after_avg` FPS post-`/revealmap` | 13.5 | **28.4** (+14.9, 2.1×) |
| `visible_chunks` at default cam | 225 / 256 (88%) | **48 / 256 (~19%)** |
| `tracked_props` | 10,504 | **1,017** |
| `enabled_outside_visible_chunks` | 931 | **0** |

Note: the 13.5 FPS figure is the pre-WK58 baseline measured at the start of this sprint — it is the post-`/revealmap` `after_avg` carried into WK58, not the headline v1.5.7 metric (v1.5.7 focused on HUD/UI texture upload and pre-reveal frame time). For this sprint the meaningful comparison is post-reveal `after_avg`: 13.5 → 28.4 FPS.

### Tree Instancing (Phase 4)
- **New renderer:** `game/graphics/instanced_nature_renderer.py` — custom GLSL buffer-texture shader replaces ~2,083 individual tree entities with ~16 instanced GeomNodes (one per Kenney tree model).
- **Per-tree data in a buffer texture:** Each tree's `(world_x, world_y, world_z, scale)` is packed into a buffer texture; per-instance world transform is applied in the vertex shader via `gl_InstanceID`.
- **`OmniBoundingVolume()` on each instanced model** so Panda3D's view-frustum cull doesn't drop the entire instanced draw. Without this, Panda3D sees a model-local bounding sphere far from any actual world-space instance and culls everything.
- **Per-Geom material colors baked into vertex colors** at load time (`_bake_per_geom_material_to_vertex_colors`) so the custom shader can render trunk + foliage + crown tints correctly without relying on Panda3D's `p3d_Material` auto-bind (which only works for the auto-shader generator, not custom shaders).
- **Env flag:** `KINGDOM_URSINA_INSTANCED_TREES` (default `"1"` = ON). Tree density unchanged at the 1,000-sapling cap — forest density preserved.

### Terrain Fog Shading Fix (the big single-win)
- WK53's heightmap migration broke `ensure_fog_overlay`'s early-out gate. The original check was:
  ```python
  if int(fog_revision) == my_rev and _fog_entity is not None:
      return
  ```
  but WK53 replaced the legacy fog-entity quad with a shader-uniform path that leaves `_fog_entity = None` forever — so the early-out never fired and the 62,500-tile fog loop + GPU texture upload was running every frame even when fog hadn't changed.
- **Fix:** heightmap-aware early-out (`or _terrain_ground_entity is not None`).
- **Result:** `ensure_fog_overlay` p50 dropped from **19.0ms to 0.001ms** — the single biggest FPS win of the sprint (+11.5 FPS in isolation).

### Static Terrain Batching (Phase 3)
- `_batch_static_terrain_for_chunks` merges grass / doodads / path stones / water tiles / sparse rocks into 8×8 fog batches via Panda3D `flatten_strong()` (with `flatten_medium` / no-flatten fallback for material safety).
- **Trees excluded** from batching — they have dynamic growth scaling and stay individual (then get instanced — see Tree Instancing above).
- **Env flag for tuning:** `KINGDOM_URSINA_STATIC_BATCH_SIZE` (default `"8"`). Lower = more batches, finer fog edges; higher = fewer batches, coarser fog edges.

### Culling + Frustum Fixes (Phase 1 + Phase 2)
- **Visibility composition:** `_ks_fog_visible` AND `_ks_chunk_visible` bits so chunk-cull correctly re-applies after fog changes. Previously the camera-delta short-circuit left ~931 fog-enabled entities sitting outside the visible rect.
- **Panda3D `base.camLens` extrusion** replaces the old `cam_y * 1.8` heuristic for `_get_visible_tile_rect` (with a heuristic fallback for headless tests and a 6-tile margin). Visible chunks at default cam dropped from **225 / 256 (88%) to 48 / 256 (~19%)**.
- **Path stones (+997 entities) registered in visibility tracking for the first time** — previously they bypassed culling entirely and were always rendered.

### Cave-Entrance Shader DCE Guard (small win)
- WK57 disabled the cave-hole feature CPU-side, but the GLSL fragment shader was still computing 8× `distance()` + `min()` calls per fragment over 1.6M screen fragments. Wrapped in `if (cave_hole_radius > 0.0) { ... }` for GPU dead-code elimination.

### Building & Unit Dirty Checks (small wins)
- Position and color writes on **buildings** now skip when values haven't changed.
- HP-bar updates on **heroes / enemies / peasants / guards** now skip when values haven't changed.
- `_ks_last_position`, `_ks_last_color` patterns mirror the existing `_ks_last_scale` from prior sprints.

### Music Muted by Default
- `_music_volume` default changed from `1.0` to `0.0` in `game/audio/audio_system.py`. Master and SFX sliders unchanged. Players can re-enable music from the audio settings.

### Test Tooling
- **New:** `tools/perf_render_benchmark.py` — FPS A/B around `/revealmap`, with `--csv`, `--warmup`, `--measure` flags.
- **New:** `tests/test_terrain_perf.py` — 7 tests (path tracking, culling reapply, visible rect bounds, static batch reduction, fog overlay early-out, instanced tree visibility, terrain height invariance).
- **Updated:** `tools/run_ursina_capture_once.py` gained a `--reveal-map` flag.

### Available but OFF — GeoMipTerrain LOD (Wave 8 / Wave 5 candidate 4.C)
- `game/graphics/terrain_geomipterrain.py` implements a Panda3D `GeoMipTerrain`-based ground mesh with distance-based LOD. Behind env flag `KINGDOM_URSINA_GEOMIPTERRAIN` (default `"0"` = OFF).
- Tried during this sprint to close the remaining zoom-out FPS gap; Jaimie playtest on 2026-05-19 found **no measurable zoom-out FPS improvement plus a visible elevation regression** caused by the 250-tile → 513×513 heightfield resample (GeoMipTerrain requires a 2^n+1 grid).
- Code stays in the repo for future research but is **dormant by default**. To re-enable for experimentation:
  ```powershell
  $env:KINGDOM_URSINA_GEOMIPTERRAIN = "1"
  python main.py
  ```
  Expect elevation distortion at distance.
- `get_terrain_height(world_x, world_z)` invariant across env modes is asserted by `TestTerrainHeightInvariance` so props / units / buildings never drift if it's toggled on.

### Docs
- Master plan: `.cursor/plans/Ursina Entities Overload Solution.md`
- Wave 5 deep-profile findings: `.cursor/plans/wk58_round5_profile_findings.md`

## Prototype v1.5.7 — HUD/UI Pygame to Ursina Issues Fixed for Better FPS

### HUD Texture Pipeline Optimization (Phase 1 + Phase 3)
- **PIL bypass:** Eliminated the `PIL.Image.frombytes()` / `transpose()` / `tobytes()` pipeline from the HUD texture upload path. Raw pygame bytes go directly to the GPU.
- **GPU-side Y-inversion:** Replaced the Python-side 8MB byte-flip (`_flip_surface_bytes_vertical`) with free GPU texture coordinate inversion (`texture_scale=(1,-1)`). Zero CPU cost.
- **Dirty-region upload:** Row-level diff tracking detects which rows of the HUD changed between frames. Only the changed sub-region is uploaded via Panda3D's `load_sub_image()` instead of the full 1920x1080 surface. Typical HUD updates now upload ~200-400KB instead of 8MB.
- **Result:** `hud_texture_upload` P90 dropped from **49ms to 12.7ms** (74% reduction). Average dropped from 17ms to 4.1ms.

### World-Space UI as Native Ursina Entities (Phase 2)
- **Building labels:** All 27 building types display white billboard text labels above their 3D models (CASTLE, WARRIORS, RANGERS, SMITH, INN, etc.). Labels are native Ursina Text entities — not pygame HUD drawings.
- **Building HP bars:** Damaged buildings show a colored health bar (green > 50% HP, red below). Hidden at full health.
- **Building gold displays:** Buildings with gold stash (markets, tax-collecting buildings) show a gold-yellow `$amount` indicator.
- **Hero name labels:** Each hero displays their name below their sprite as a billboard Text entity.
- **Hero gold display:** Heroes carrying gold show `$X` (or `$X(+Y)` with taxed gold) below their name.
- **Hero rest indicator:** Heroes resting at an Inn display a light-blue "Zzz" above their sprite.
- **Tax collector gold:** Tax collectors show their carried gold amount while collecting.
- **Health bars for all units:** Heroes, enemies, peasants, and guards display native Ursina health bar quads when damaged. Two quads per entity (dark background + colored foreground), billboard-mode, left-aligned.
- **Performance:** `ursina_renderer` P90 increased from 7.6ms to 8.7ms (within 12ms budget) — world-space UI adds minimal overhead since Text/Entity nodes are GPU-rendered.

### Performance Summary
| Metric | Before | After |
|---|---|---|
| `hud_texture_upload` avg | 17ms | **4.1ms** |
| `hud_texture_upload` P90 | 49ms | **12.7ms** |
| `ursina_renderer` P90 | 7.6ms | 8.7ms |
| Average FPS (20 heroes) | ~25 | **29.1** |

### Smoothness Monitor & Interpolation (Round 4 — included)
- **Linear position interpolation:** Replaced the broken exponential lerp (alpha=0.82) with proper linear interpolation using `sim_blend_fraction` from the sim accumulator. Entities move uniformly between 20Hz sim ticks instead of lurching.
- **Sim tick window advancement:** Interpolation window (prev/curr positions) advances on every sim tick boundary via monotonic `sim_tick_id`, not on position change — fixes jitter for stationary entities.
- **Smoothness monitor:** F2 overlay now shows frame-time bar graph, P50/P95/P99 percentiles, 1% Low FPS, jitter, and per-stage EMA timings.

## Prototype v1.5.6 — Elevation, Sky, New Fog of War, and Centered Interiors

### WK53 — World Beauty & Terrain Elevation
- **Blue sky:** Background changed from near-black void to sky blue (`0.53, 0.72, 0.88`). Off-map areas and the horizon now show sky instead of darkness.
- **Atmospheric distance fog:** Exponential Panda3D fog (density 0.008) fades distant objects into the sky color, creating natural atmospheric perspective. Avoids the horizontal banding that forced `scene.clearFog()` in prior sprints.
- **Misty fog of war:** Unexplored areas render as dark charcoal mist instead of pure black. Explored-but-not-visible areas show a lighter tint. Bilinear texture filtering smooths tile edges into soft gradients — no more hard pixelated fog boundaries.
- **Terrain elevation:** Perlin noise heightmap (3 octaves: hills, ridges, detail) with `pow(noise, 2.5)` flatness bias generates mostly flat terrain with distinct hill and mountain features. Castle area is flattened with cosine falloff. Custom Ursina Mesh with per-vertex normals replaces the old flat ground plane.
- **Shader-based fog on terrain:** Custom GLSL fragment shader renders the fog-of-war texture directly on the terrain mesh surface — fog conforms perfectly to hills and valleys at all camera angles.
- **Entity Y-placement:** All buildings, trees, heroes, enemies, peasants, props, and projectiles use `get_terrain_height(world_x, world_z)` for correct elevation. New `game/graphics/terrain_height.py` module provides bilinear-interpolated height queries as the single source of truth.
- **Camera ground clamp:** Camera cannot clip below the terrain surface — clamped to `terrain_height + 1.0` every frame.
- **Click selection fix:** Iterative terrain height refinement in `ursina_pick.py` fixes hero click-to-select broken by non-flat terrain (old y=0 plane intersection produced parallax offset). Hero click radius increased to 1.5×. Building hit-test rects inflated by 0.5 tiles for easier selection.
- **Config:** New terrain constants — `TERRAIN_HEIGHT_SCALE` (5.0), `TERRAIN_FLATNESS_EXPONENT` (2.5), `TERRAIN_HILL_FREQUENCY`, `TERRAIN_MOUNTAIN_FREQUENCY`, `TERRAIN_DETAIL_FREQUENCY`, `TERRAIN_CLIFF_THRESHOLD`, `TERRAIN_WATER_LEVEL`, `TERRAIN_CASTLE_FLAT_RADIUS`.
- **Dependency:** `noise>=1.2.2` added to `requirements.txt` for Perlin noise generation.
- **Docs:** Sprint plan at `.cursor/plans/wk53_world_beauty_terrain.plan.md`; architecture contract at `.cursor/plans/wk53_terrain_architecture_contract.md`; gameplay elevation advisory at `.cursor/plans/wk53_gameplay_elevation_advisory.md`.

### Post-v1.5.5 Fixes
- **Building interior overlay polish:** Hero panel renders on top of interior overlay scrim; deselect building panel when clicking hero in interior overlay; fix hero clicks in building interior overlay.
- **Sound effects:** Fixed sound effects playback.

### WK25 — Packaging Spike (PyInstaller Proof of Concept)

- **Standalone .exe:** Kingdom Sim can now be frozen into a distributable `KingdomSim.exe` (449 MB, 14k files) via PyInstaller `--onedir`. The game boots, renders the full 3D Ursina viewport, and runs the simulation on a machine without Python installed.
- **Centralized path resolution:** New `game/paths.py` module with `sys._MEIPASS` support replaces 7 scattered `Path(__file__).parents[N]` call sites that broke inside frozen bundles.
- **Panda3D DLL bundling:** Display module DLLs (`libpandagl.dll`, `libp3windisplay.dll`, etc.) and `Config.prc` files are explicitly bundled — PyInstaller's static analysis misses them because Panda3D loads them dynamically.
- **Ursina resource bundling:** Fonts (`OpenSans-Regular.ttf`), built-in models (quad, cube), textures, and shaders from the Ursina package are included in the spec.
- **Build automation:** `python tools/build_executable.py --clean --test` produces a complete build + smoke test in ~72s. Dedicated Python 3.11 venv at `C:\KingdomBuild\` (outside OneDrive to avoid sync conflicts).
- **Smoke test:** `tools/test_frozen_exe.py` — 5 automated test cases (exe exists, boots without crash, no Python import errors, Panda3D display pipeline initializes, clean exit).
- **Dependencies:** `ursina`, `panda3d`, and `pyinstaller` added to `requirements.txt` (were missing).
- **Known issue:** Hero rendering exhibits frame skipping in the frozen build — pre-existing instanced unit renderer bottleneck, not a packaging defect. Needs Agent 10 profiling sprint.
- **Docs:** Full packaging guide at `.cursor/plans/packaging_guide_pyinstaller.md`; master plan at `.cursor/plans/wk25_packaging_spike.plan.md`.

## Prototype v1.5.5 — Hero UI Basics

- **Pin & Recall (WK51):** Pin a hero to track them — Recall button pans to their location and restores hero selection UI; works in both pygame and Ursina renderers.
- **Watch card:** Compact bottom-left card floats above the minimap showing a zoomed hero map view, HP/XP bars, level, and a placeholder mana row. Expand/minimize toggle with dynamic left-panel height so panels never overlap.
- **Radar minimap:** Live overhead radar in the bottom bar — proportional colored dots for heroes (gold glow for pinned), enemies, lairs, buildings, and castle (white hollow square). Only fog-revealed entities shown.
- **Pin alerts:** HUD toasts + Recall button 3× red flash on pinned-hero events: low HP (≤25%, 30s cooldown), level up, entering an inn, claiming a bounty.
- **Memorial card:** When the pinned hero falls, a Memorial button appears; clicking it pauses the game and shows a full-screen overlay with name, class, level, career stats, and a generated epitaph.
- **Building interior overlay:** "Enter Building" opens a centered modal overlay showing heroes inside (name, class, level, HP) with game pause/unpause — replaces the removed right-panel interior view.
- **Hero card chat:** Chat band starts collapsed by default on pin/select; card height is dynamic (no blank gap when chat is closed); chat/card close actions are independent of building and hero menus.
- **Polish (R11–R13):** Building menu alignment and overlap fixes, scroll wheel routing in Ursina mode, input handler LMB fall-through fix for card/menu independence.

## Prototype v1.5.4 — Basic LLM Direct Commands

- **WK50 — Hero LLM context & direct prompts:** Heroes consult the LLM at **named decision moments** (low health in combat, post-combat recovery, rested-and-ready, optional shopping window) using **bounded profile + tactical context** from `HeroProfileSnapshot`; outputs are **validated** before any physical action.
- **Player chat → direct commands:** Plain-English requests (e.g. go home, buy potions, explore a direction, status, seek healing, rest) map to **safe core intents**; the game **validates** JSON from the model, resolves targets **deterministically**, and applies movement/shopping/explore through a **short-lived committed action** so routine AI does not instantly overwrite an accepted command. **Attack lair / attack enemy** remain **out of MVP** and are refused or deferred in-character.
- **UX:** Chat panel shows whether a command was **applied**, **refused**, **redirected**, or **chat-only** (no false “accepted” when nothing commits).
- **Quality:** Broad **pytest** coverage including end-to-end direct-prompt integration tests; **`python tools/qa_smoke.py --quick`** gate. Playable without API keys: **`python main.py --provider mock`** or **`python main.py --no-llm`**.

## Prototype v1.5.3 — Major Unit Art Update

- **Tiny RPG Character Asset Pack** (see `assets/ATTRIBUTION.md`): class hero sprites under `assets/sprites/heroes/` and **guardhouse guards** with idle / walk / attack (plus hurt/dead) wired through **pygame**, **Ursina billboards**, and the optional **instanced unit atlas** path.
- **Legacy Vania NPC pack** (vendor spritesheets): animated **peasants**, **tax collector** (idle, walk, collect/return/rest, hurt, dead), and **peasant_builder** (green-hat variant for construction workers); hurts/dead fall back to procedural art where strips are absent.
- **Pipeline:** `tools/legacy_vania_export_worker_frames.py` splits vendor strips, optional letterbox to `UNIT_SPRITE_PIXELS`, and emits `assets/sprites/workers/<type>/<action>/frame_*.png`.
- **Readability:** Ursina worker billboard default scale raised (~**1.5×** vs the prior pass) so peasants and collectors read better next to heroes; tune with `KINGDOM_URSINA_WORKER_SCALE` / `KINGDOM_URSINA_WORKER_Y_MUL` if needed.

## Prototype v1.5.2 — Lumberjacks and Town Building

- Buildings no longer “pop in”: **Builder Peasants** must gather **local wood** by chopping visible/explored trees (5s chop + 5s harvest) before they can finish **Houses, Food Stands, and Farms**.
- Wood is **per-peasant only** (not a player resource) and shown when selecting a peasant; yields scale with tree growth (50%/75%/100% trees give **5/7/10** wood).
- **Resilience fix**: if a builder dies mid-construction, the castle spawns a **replacement builder** to finish the partially built plot (no double-paying wood).
- **Town growth unblocked**: neutral construction can run multiple plots/builders concurrently and mixes building types so food/farms don’t get stuck behind an endless house queue.
- Visuals: chopped trees spawn a temporary **log stack** pile in 3D (`log_stackLarge`) during harvesting, scaled by the tree’s growth stage.

## Prototype v1.5.1 — 3D Native with major Refactor

Post–v1.5.0 **architecture refactor** (Stages 0–5, see `.cursor/plans/master_plan_architecture_refactor.md`): **`SimEngine`** simulation core in `game/sim_engine.py`, read-only **`SimStateSnapshot`** for renderers, **`GameCommands`** for input (no raw `GameEngine` in `InputHandler`), **`PygameRenderer`** for the pygame world pass, **Ursina** as the default renderer (`python main.py` / `main.py --renderer ursina`), root script archive under `tools/archive/`, updated **`.cursor/rules/02-project-layout.mdc`**, and **BuildingPanel** Ursina HUD re-upload via **`on_request_ursina_hud_upload`** (no `panel.engine` reference). `python main.py --renderer pygame` remains for 2D. Gates: `python tools/qa_smoke.py --quick`, `python tools/validate_assets.py --report`.

### WK41 — Mechanical module split (readability; no gameplay change)

Internal/code organization follow-up after the refactor (plan: `.cursor/plans/wk41_mechanical_module_split_a9c6adf1.plan.md`). Player-facing experience should be unchanged; this keeps the codebase easier to navigate and safer for future work.

- **Under the hood:** Large **`ursina_renderer`** logic is split into focused **`game/graphics/ursina_*.py`** helpers (coordinates, environment/scatter, prefabs, unit animation) plus **terrain/fog** and **entity rendering** collaborator modules—same 3D presentation, clearer files for contributors.
- **Presentation shell:** **`GameEngine`** camera, display, zoom, and render/minimap/perf paths delegate to **`game/engine_facades/`** (`EngineCameraDisplay`, `EngineRenderCoordinator`) so the main engine file stays an orchestrator, not a wall of code.
- **Docs:** Refactor inventory (`docs/refactor/engine_access_inventory.md`) lists the new modules for anyone tracing **snapshot → renderer → Ursina**.
- **Reminder:** You can still run without API keys: **`python main.py --no-llm`** or **`python main.py --provider mock`**.

### WK42 — Ursina renderer dedupe & collaborator wiring (readability; no gameplay change)

Finish WK41 mechanical split by **removing duplicated module-level code** from `game/graphics/ursina_renderer.py` and **routing** terrain/fog/grid through **`UrsinaTerrainFogCollab`** and units/buildings/prefabs through **`UrsinaEntityRenderCollab`** (plan: `.cursor/plans/wk42_renderer_dedupe_wire_collabs.plan.md`). Presentation should match pre-WK42 behavior.

- **Under the hood:** Duplicate helpers (~lines 119–819) deleted from the renderer in favor of imports from **`ursina_environment`**, **`ursina_prefabs`**, **`ursina_coords`**, **`ursina_units_anim`**; **`ursina_renderer.py`** reduced to an orchestrator scale (~700 lines vs ~2k).
- **Collaborators:** **`self._terrain_fog`** and **`self._entity_render`** own the former inlined static methods; **`update()`** delegates to them (restored after a brief regression where **`update`** was accidentally removed—fixed before ship).
- **Quality:** Automated gates (**`python tools/qa_smoke.py --quick`**, **`python tools/validate_assets.py --report`**) plus human playtest on **Ursina** and **pygame** renderers PASS.

## Prototype v1.5.0 — The Game Goes 3D

This update completes the **Phase 1–2** transition to a cohesive **static 3D** Ursina presentation (environment + kitbash buildings + tooling). Animated 3D units remain a possible **1.5.x** follow-up. Roadmap: `.cursor/plans/master_plan_3d_graphics_v1_5.md`.

### Vision (target v1.5)
- **Phase 1–2:** Static environments, fog, camera, Kenney **prefab JSON** buildings, **lair** meshes, economy building coverage, manifest/validation, and perf to a **playable** bar in `python main.py --renderer ursina`.
- **Phase 3 (optional / later):** Rigged 3D unit animation — may be a **1.5.x** patch or later; **not** required to call the 3D transition “done” for v1.5 per current master plan.

### WK25 & WK26 — Asset tooling & base terrain
- **Asset conventions:** `tools/assets_manifest.json` and `tools/validate_assets.py` ingest **standalone 3D meshes** (`.glb`, `.gltf`, `.obj`) instead of only 2D PNG frame trees.
- **True 3D base terrain:** Retired the 2D pygame-canvas terrain draw; low-poly `.glb` primitives (path, rock, pine, etc.) map into Ursina world generation.
- **Meadow floor:** Organic grass **clumps** on a full-map environment plane (`y≈-0.05`) as the cohesive ground layer (later extended with **textured** ground; see WK33).
- **Foundational lighting:** `AmbientLight` + shadow-casting `DirectionalLight` for flat-shaded kit geometry.

### WK28 — Assembler spike (tool + schema; Agent 15)
- **New role:** **Agent 15 (ModelAssembler / Kitbash)** with onboarding in `.cursor/rules/agent-15-modelassembler-onboarding.mdc` and log under `.cursor/plans/agent_logs/`.
- **`tools/model_assembler_kenney.py` (v0.1):** Kenney **`.glb`** piece picker, **grid placement**, rotate / nudge / delete, **save & load** prefab JSON, **two-path** shader classification (textured vs factor-only) so the tool matches in-game rules.
- **Contract:** [assets/prefabs/schema.md](assets/prefabs/schema.md) for prefab JSON (`footprint_tiles`, `ground_anchor_y`, `pieces[]`, `attribution`).
- **Scope:** Tooling and docs **only** (no `game/` renderer integration this sprint) — end-to-end in-game use starts in **WK29**. Plan: `.cursor/plans/wk28_assembler_spike_41c2daeb.plan.md`.

### WK29 — First house + gated Ursina loader
- **Prefab:** `assets/prefabs/buildings/peasant_house_small_v1.json` — first real **kitbash → JSON** handoff from the assembler (`house`, **1×1** footprint, mixed textured / factor pieces).
- **Ursina:** `_load_prefab_instance` (and related helpers) in `game/graphics/ursina_renderer.py` — instantiates each piece with the same **shading classifier** as the tool ([kenney_gltf_ursina_integration_guide.md](.cursor/plans/kenney_gltf_ursina_integration_guide.md) §5).
- **Feature gate:** **`KINGDOM_URSINA_PREFAB_TEST=1`** + building type **`house`** → render from prefab; **off** = legacy path so the pipeline could be validated safely.
- Replaced the old “drop a single `building.glb` per type” idea from deprecated **WK27**; plan: `.cursor/plans/wk29_first_house_playtest.plan.md`.

### WK30 — Buildings pipeline scale-up (default-on prefabs, “military district”)
- **Loader generalization:** Prefabs **default-on** when `assets/prefabs/buildings/<type>_v1.json` exists; central **building_type → file** resolution in `ursina_renderer.py`. **`KINGDOM_URSINA_PREFAB_TEST=0`** forces **legacy** billboard/primitive path for A/B or rollback. Caching of prefab roots per building id; shared classifier with `tools/model_viewer_kenney.py` / assembler imports kept in sync.
- **New prefabs (Agent 15 + Jaimie):** **`castle_v1`**, **`warrior_guild_v1`**, **`ranger_guild_v1`**, **`rogue_guild_v1`** (optional stretch: **`wizard_guild_v1`** if shipped in that sprint) plus tightening **`peasant_house_small_v1`** as needed — footprints audited against **`config.py`** (Agent 05 consult).
- **Validation:** `tools/assets_manifest.json` **`prefabs.buildings`** + `tools/validate_assets.py` checks for required prefab files, parse, keys, piece model paths, and non-empty `attribution`.
- **After WK30:** 3D buildings are no longer a one-off env-var demo — **castle + house + core guilds** use the **kitbash JSON** path by default. Economy-focused buildings (Inn, farm, etc.) were queued for **later** tranches and landed in **WK32+** in practice. Plan: `.cursor/plans/wk30_buildings_pipeline.plan.md`.

### WK32 — Camera, fog, nature, construction, performance
- **In-game camera:** Editor-style **Ursina** camera controls (pan/zoom/orbit-style behavior as implemented) for comfortable map navigation.
- **3D fog of war:** Fog quads aligned to the terrain grid; **explored** vs **unseen** behavior tuned so **static terrain props** stay visible in explored fog and hide only in **unexplored** fog (see renderer for `Visibility` / prop tint rules).
- **Grass & scatter:** Grass clumps and nature props **not** locked to an obvious square grid; density/stride knobs for preview vs screenshot (env vars documented in renderer/config).
- **Nature variety:** Expanded Kenney **Nature** (and related) mesh promotion under `assets/models/environment/` with renderer classification (grass vs doodad vs trees, dedupe, stride).
- **Tree / kit styling:** Non-Retro pack **tint** and **vertex-color** / shader path for readable trees and props without blowing contrast.
- **Construction & plots:** **Inn** and plot workstreams — non-square construction staging where applicable, **3×2 Inn** plot/stage prefabs and renderer fallbacks; **auto-spawn spacing** follow-up for world generation.
- **Hero-spawn FPS:** Major **Ursina** performance pass so hiring one or more heroes does not collapse frame time (renderer/HUD/entity-sync side; sim cost already sub-ms in profiling).
- **Misc. Ursina UX (overlapping WK24):** Pause/display, HUD, hire hotkey, shopping pacing — see v1.4.9 notes where not repeated here.

### WK33 — Terrain polish, Graveyard lair, economy prefabs (Phase 2.5 tranche)
- **Tiled grass albedo:** Full-map **base terrain** uses repeatable **`floor_ground_grass.png`** (tiled UVs) instead of a flat solid green quad; tuning via config/env where applicable.
- **Scatter & FOW readability:** ~**20%** lift on environment scatter tints; **`SEEN`** (explored) fog balance vs ground (config knobs such as `URSINA_FOG_SEEN_ALPHA`, `URSINA_SEEN_PROP_FOG_MULT`, `URSINA_ENV_SCATTER_BRIGHTNESS` / env overrides).
- **Lair art:** Shared **lair** mesh from **Kenney Graveyard** (`assets/models/environment/lair.glb`, crypt-style read) for all lair building types unless superseded.
- **Economy kitbash:** Prefabs **`marketplace_v1`**, **`blacksmith_v1`**, **`trading_post_v1`** plus **construction-stage** JSON variants (`*_build_20_v1`, `*_build_50_v1`); **`prefab_texture_override_standard.md`** applied for flat kit pieces; `assets/ATTRIBUTION.md` updated.
- **Loader:** `game/graphics/ursina_renderer.py` wires building types to prefab files and lair environment resolution; gameplay **footprint** audit (**2×2**) vs `config.py` (no sim size changes).

### WK33 midsprint — Kenney model assembler
- **Per-piece scale nudge:** With a **selected** placed piece, **`-`** / **`=`** shrink/grow (multiplicative), **Shift** = finer step; status line shows scale; logical `scale` in JSON remains separate from pack **extent multiplier** at runtime (`tools/model_assembler_kenney.py`).

### WK34 — Final 3D model pass (Phase 2.6)
- **Nature readability:** Nature scatter props scaled up ~**4×** so trees/rocks/grass read at gameplay camera distance.
- **Construction stages:** Added 20%/50% build-stage prefabs for **Ranger/Rogue/Wizard Guilds**, plus full prefab sets for **Guardhouse** and the new **Temple**.
- **Temple + Clerics:** Added a canonical buildable **Temple** that can recruit **Clerics**.
- **Fog of war:** **All constructed player buildings** reveal a small radius of fog for better moment-to-moment readability.
- **Pacing polish:** Farms spawn at **half rate**; the first food stands try to spawn **near the Marketplace**; shopping durations reduced to curb Marketplace loitering.
- **Build roster cleanup:** Deprecated buildings removed from the buildable roster (kept as legacy-safe code paths).

### Standards & tooling (cross-cutting)
- **Prefab texture overrides:** [prefab_texture_override_standard.md](.cursor/plans/prefab_texture_override_standard.md) — mandatory workflow for weak **Fantasy Town / Graveyard / Survival** materials: per-piece `texture_override` + `game/graphics/prefab_texture_overrides.py` (no Kenney GLB edits). PM + **Agent 15** onboarding updated.
- **Kit screenshot review (first):** Before kitbashing, review pack sheet PNGs under `assets/models/` (Fantasy Town, Graveyard, Survival, Nature parts, Retro, Blocky Characters, etc.) so piece picks match silhouette goals.
- **`model_viewer_kenney.py`:** Ongoing **focus-prefab**, material debug, and **screenshot** hooks for assembler ↔ game parity checks.
- **`lair_v1` / schema:** Prefab schema and neutral lair prefab work aligned with construction and viewer smokes where added.


## Prototype v1.4.9 — Most Ursina Major Bugs Fixed

### WK24 Sprint: UI & Renderer Polish
- **Ursina visibility & units:** Enemies no longer draw on tiles that are not fully visible in fog; peasant billboards are larger for readability; tax collectors render as billboards; heroes using the “inside” presentation layer correctly composite over building façades.
- **Ursina + pause / display:** Graphics mode changes from the ESC menu drive the real Ursina window (borderless desktop-sized “fullscreen”, borderless, or windowed) without relying on a dummy SDL surface; raycast routing treats pause/menu as HUD-only so clicks and hover stay reliable.
- **HUD & panels:** End Conversation and close actions clear hero focus, chat, and selection consistently; chat works when input events lack raw pygame events (Ursina path); mouse wheel zoom is suppressed while chatting; pause menu sliders respect mouse button state, controls text wraps, and layout stays aligned on resize.
- **Hire hotkey:** **H** can hire from a constructed guild even when no guild was pre-selected (auto-picks a valid guild like the command bar).
- **Shopping pacing:** Shorter visit durations for marketplace and blacksmith interactions; potion runs use a dedicated shorter band so heroes do not idle excessively in shops.

## Prototype v1.4.8 — The Stable Ursina Update

### WK23 Sprint: Final Bug Hunt & Polish
- **Projectiles & Animations:** Added missing projectile rendering loop and ensured combat animations trigger correctly.
- **Worker Sprites:** Added `is_alive` check to peasants and guards to prevent persistent dead duplicates.
- **Camera Controls:** Inverted W/S pan keys to match North/South world navigation intuitively.
- **Fog of War:** Corrected Fog quad coordinate alignments to flawlessly overlap the terrain mesh without offsets.

## Prototype v1.4.7 — 3D Visual Polish

### WK21 Sprint: 3D Aesthetic Parity
- **Terrain Textures:** Ground tiles now map accurately to the underlying Pygame simulation grid, allowing existing asset rendering as 3D floor quads. Forced Nearest-Neighbor filtering resolves noisy downscaling.
- **Textured Prisms:** Buildings and lairs are explicitly textured 3D prisms using UV tile mapping.
- **Unit Billboards:** Camera-facing sprites for dynamic units (heroes, workers, enemies) with correctly resolved alpha-transparency channels.
- **Screenshot Tool:** Added F12 debug capture tool for visual QA in Ursina.

## Prototype v1.4.6 — Ursina Input Bridge

### WK20 Sprint: Input Routing and Playability
- **Pygame UI Input Routing**: Mapped Ursina's center-origin cursor coords directly into our virtual 1080p Pygame screen space, allowing interactive elements (buttons, ESC menu, panels) to work directly inside the true 3D viewer.
- **3D Floor Raycasting**: Clicking the transparent "world" now accurately raycasts from the 3D perspective camera down to the `y=0` floor plane, yielding stable tile selections for simulating placing/selecting entities.
- **Camera Initialization**: Modified default 3D camera to frame the Castle and surrounding map, getting rid of the initial "zoomed-in single cube" issue.
- **Telemetry / Debug UI**: Implemented specific input debugging behind `KINGDOM_URSINA_DEBUG_INPUT=1` env arg to help verify Ursina raycast and input translations.

## Prototype v1.4.5 — Ursina 3D Viewer (Phase 2.1v2)

### Engine Decoupling (Phase 1)
- **InputManager abstraction**: Created a generic `InputManager` interface (`game/input_manager.py`) and `PygameInputManager` implementation, removing all direct `pygame.event` / `pygame.key` / `pygame.mouse` calls from the core engine.
- **Simulation/render split**: `GameEngine.run()` decomposed into `tick_simulation(dt)` and `render_pygame()`, allowing external loops (Ursina, headless) to drive the simulation independently.
- **Headless mode**: `GameEngine(headless=True)` skips all Pygame display, UI, audio, VFX, and sprite initialization while keeping the full simulation core (world, economy, combat, spawner, buildings, heroes).
- **`get_game_state()` API**: New method returns a snapshot dict of all simulation entities for external renderers.
- **`_NullStub` pattern**: Headless UI stubs silently absorb all method calls and attribute access, eliminating ~20 potential `AttributeError` crashes in the simulation path.

### Ursina 3D Viewer MVP (Phase 2)
- **`--renderer ursina` flag**: `main.py` now accepts `--renderer ursina` to launch the Ursina 3D viewer instead of the Pygame renderer.
- **Ursina MVP viewer**: View-only 3D diorama showing the simulation as colored primitives — castle (gold), lairs (brown), enemies (red), heroes (blue circles), peasants (orange), guards (yellow).
- **Tile-unit coordinate system**: Game pixel coordinates divided by `TILE_SIZE` (32) for proper Ursina orthographic scaling.
- **Panda3D background**: Green map background via native `setBackgroundColor()` API.
- **Camera controls**: WASD to pan, Q/E to zoom in/out.
- **Status overlay**: Real-time HUD showing Gold, Heroes, Enemies, and Buildings count.

### Tech Debt Fixed
- **16 eager `getattr` fallbacks**: Replaced all `getattr(self, "window_width", self.screen.get_width())` patterns with `self.window_width` — Python evaluates defaults eagerly, causing crashes when `self.screen` is `None`.
- **`RendererRegistry` guarded**: Set to `None` in headless mode to prevent sprite loading (`pygame.image.load().convert_alpha()`) without a display.

### New Files
- `game/input_manager.py` — Abstract InputManager interface + InputEvent dataclass
- `game/pygame_input_manager.py` — Pygame implementation of InputManager
- `game/ursina_input_manager.py` — Ursina implementation of InputManager
- `game/graphics/ursina_renderer.py` — Simulation-to-Ursina entity translator
- `game/graphics/ursina_app.py` — Ursina application wrapper
- `tools/run_headless_sim.py` — Headless simulation test harness

---

## Prototype v1.4.4 — Playtest Fixes & Hero Agency

### Hero Interaction & Chat
- **Hero Focus Mode**: Clicking any hero now opens a split right panel with a hero-centric minimap (top half) and the chat panel (bottom half), regardless of whether the hero is in a building or in the wild.
- **Chat History Persistence**: Conversation history is now stored per-hero. Clicking away and reselecting a hero picks up the chat where you left off.
- **LLM Physical Agency**: Heroes now respond to chat commands with JSON containing both a `spoken_response` and a `tool_action`. When the LLM says they'll leave a building or move somewhere, they actually do it.

### UI & UX Fixes
- **Activity text overlap fix**: HUD messages in the top-left no longer render behind the hero detail panel; they dynamically offset when the left panel is visible.
- **ESC key fix**: Pressing ESC now correctly exits Hero Focus mode first, then opens the pause menu on the next press (previously got trapped).
- **Minimap performance**: Cached the Surface allocation in `_render_hero_minimap` to eliminate per-frame memory churn that caused random lag spikes.
- **UI rendering restored**: Fixed a regression where the entire HUD disappeared due to a missing `if` guard in the render loop.

### AI & Shopping
- **Blacksmith AI fix**: Refactored `find_blacksmith_with_upgrades` → `find_blacksmith` so heroes can target any constructed blacksmith for base item purchases, not just those with researched upgrades.

---

## Prototype v1.4.3 — The LLM-AI Merger Update

### WK18 Sprint: LLM-AI Merger, Physicality, & Dev Tools
- **Hero Context Injection**: Heroes are now explicitly self-aware of their physical reality (HP, Gold, Potions, Stats, Location) through the new `hero_stat_block` injected directly into their conversational prompt.
- **Physical Soft-Collisions**: Heroes physically push each other apart (`_apply_hero_separation`) rather than clumping synchronously onto the exact same pixel coordinates.
- **The Inn Economy**: Heroes now pay a fractional loiter fee (0.5 gold/sec) to rest at the Inn and are forcefully ejected when their wallet reaches 0, returning them to the work pool.
- **Dynamic F4 Dev Tools**: Toggle the `F4` developer overlay to view real-time AI/LLM requests, responses, and errors in a fully resizable, scrolling, word-wrapped matrix log window.
- **Dev Tools Performance**: Cached the text-wrapping array in the F4 DevOverlay, completely eliminating game thread stutter when the AI makes an API request.
- **Lair Pixel Art**: Generated fully textured and distinct CC0 placeholder pixel art for the 5 hostile lairs (Goblin Camp, Wolf Den, Skeleton Crypt, Spider Nest, and Bandit Camp).

## Prototype v1.4.2 — Playability Quality Reached

### WK17 Sprint: Quality, Logic, & Immersion
- **Hero Conviction System**: Added hysteresis to hero AI behavior to prevent immediate task churning and ensure commitment to intents like shopping or errands.
- **Clickable Peasants**: Peasants can now be selected, revealing a UI info panel detailing their current action and HP.
- **Dynamic Fog of War**: Auto-spawned player structures (farms, houses, etc.) and active guards now inherently push back the fog of war, ensuring visibility over your domain.
- **Performance & Stability**: Fixed a memory leak by caching UI overlay fonts and instituting a bounded FIFO cache for the A* pathfinding system.

## Prototype v1.4.1 — UI UX Improvements and NPC Upgrades

### UI & Menu Polish

- **Pause menu button alignment:** Resume and Quit buttons now use a transparent icon placeholder when `icon_play.png`/`icon_quit.png` are missing, ensuring all 5 menu buttons align perfectly.
- **Slimmer left panel:** Hero detail panel reduced from 320px to 224px (30% slimmer) for more map visibility.
- **Right panel auto-hide:** Right panel now fully disappears when no building or entity is selected.
- **Animated research progress bar:** Marketplace, Blacksmith, and Library research shows a filling progress bar instead of a static grey bar; backed by `sim_now_ms()` for deterministic rendering.

### NPC & Interaction Upgrades

- **Tax collector clickability:** Tax collectors are now selectable on the map; clicking one opens a dedicated left panel showing Status, Carried Gold, and Total Collected.
- **Guard panel:** Clicking a guard now opens a left panel with Post, State, HP bar, and ATK stats.
- **Global hero selection:** Clicking a hero inside a building interior or clicking a hero's name/portrait in the chat panel opens their detail panel on the left.

### Economy & Pacing

- **Monster gold +50%:** Spider gold 5→8, Bandit gold 12→18 for faster mid-game income.
- **Tax rate:** Normalized to 25%.
- **Starting gold +40%:** Increased from 1500 to 2100.
- **Monster density:** Lair count 2→4, goblin spawn interval 5000→3500ms, max alive enemies 20→32.

### AI & Defense

- **Castle urgent defense:** Heroes pop out of buildings and abandon tasks to defend the castle when it's under attack.
- **Economic building defense:** Warriors now prioritize defending farms and food stands under attack.
- **Timed research system:** Research at Marketplace, Blacksmith, and Library takes real sim-time (30s for potions, scaled by cost for others) instead of instant unlock.

---

## Prototype v1.4 — Hero Chat, Graphics & UX Polish

### Bug Fixes

- **Chat input freeze:** Chat panel rate-limiting now uses real-time `pygame.time.get_ticks()` instead of the sim clock, so the panel no longer gets stuck on "Thinking..." after the first message.
- **OpenAI API parameter fallback:** Exception matching in `ai/providers/openai_provider.py` updated for newer OpenAI library error formats; cleanly falls back to `max_tokens` when `max_completion_tokens` is rejected.
- **Default LLM model:** Placeholder `gpt-5-nano` replaced with `gpt-4o-mini` in config and `.env` references.
- **Peasant overshoot & void walking:** Peasant `move_towards` in `game/entities/peasant.py` now clamps movement so large dt no longer causes overshoot, vibration, or drifting off-screen.
- **Skeleton 12-tile pathing loop:** Enemy `_long_distance_mode` in `game/entities/enemy.py` uses a hysteresis buffer (enter A* at 12 tiles, revert only at 10 tiles) so grid snapping no longer causes infinite pathing stutter.
- **Initial camera start position:** Edge-scroll is disabled until the window has mouse focus (`pygame.mouse.get_focused()`), preventing the camera from rapidly scrolling into fog on startup.
- **Spacebar centering after hero chats:** Background click-to-exit in INTERIOR/QUEST views now correctly notifies ChatPanel to end the conversation, releasing the keyboard hook so spacebar camera-center works again.
- **WASD while chatting:** Camera panning is skipped when the hero ChatPanel is active, so typing W/A/S/D no longer moves the view.

### Quality of Life & UI

- **Dedicated hero left panel:** HUD now has a permanent 320px left column (`_panel_left`) for hero details; right panel is strictly for Building Summaries, Building Interiors, and Player–Hero Chat.
- **Message feed offset:** System notification feed shifts horizontally when the left panel is visible so messages aren’t hidden behind hero stats.

### Graphics & Engine (4× detail pass)

- **Procedural map textures:** `game/graphics/tile_sprites.py` — Grass (24 variants): 3D grass tufts, macro clumps, pebble clusters, flower props. Paths (12): cobblestone borders, cart-rut tracks. Trees (8): 3-tier crowns, drop shadows, bark texture, root splits. Water (6): animated wave crest strokes.
- **Entity animation generation:** `tools/generate_cc0_placeholders.py` refactored to multi-frame sequences (6–8 frame walk with articulated strides, class/type weapon arcs); baked idle, walk, attack, hurt, dead for heroes, enemies, workers.
- **Building procedural detail:** Building frames upgraded with material texturing (wood slats, stone blocks), sloped roof shingle grids, and dynamic layered windows with lit/unlit states; determinism preserved via coordinate hashing.

---

## Prototype v1.3.7 — Hero Chat with Broken LLMs

- UX: **Hero chat** — click a hero in a building interior to open a chat panel; type messages and press Enter; hero responds via LLM (when provider is available).
- UX: **Chat panel** — word-wrapped messages, auto-scroll, "Thinking..." indicator, End Conversation button; LLM provider default now reads from `.env` (e.g. `LLM_PROVIDER=openai`).
- Fix: OpenAI provider updated for `gpt-5-nano` (max_completion_tokens, no custom temperature); conversation worker returns fallback text on errors.
- Fix: Chat keystrokes no longer leak to game hotkeys; chat input handled before pause/menu checks.
- **Known issue:** LLM conversation calls can still fail or stop responding after a few attempts. Once these are stable, we'll be ready to officially bump to v1.4.

## Prototype v1.3.6 — Interiors Update

- UX: **Enter Building** — select any enterable building (Inn, guilds, Marketplace, Blacksmith, temples) and click "Enter Building" to view its interior in the right panel.
- UX: **Building interiors** — procedural interior scenes for Inn (bar, tables, fireplace), Marketplace (shelves, counter), and Warrior Guild (training dummies, sparring ring); other enterable buildings use a generic interior.
- UX: **Interior panel** — right panel shows background, furniture, NPC (bartender/merchant/guildmaster), and hero occupants in real time; Exit button, ESC, or clicking the map returns to overview.
- UX: **Auto-slow on enter** — game slows to 0.25x when entering a building; speed restores on exit.
- Fix: Right panel now opens automatically when entering a building (no need to click a hero first).
- Fix: Building panel scrolls when content is tall (e.g. Warrior Guild) so "Enter Building" is always visible.
- Fix: Inn "get a drink" gold no longer crashes (gold_earned_from_drinks property setter added).

## Prototype v1.3.5 — Time and Speed Update

- UX: **5-tier speed control** — Pause, Super Slow, Slow, Normal, and Fast (bottom-right bar). Game starts at Normal (0.5x); Fast matches previous speed.
- UX: **Hotkeys** — `[` / `]` step speed slower/faster; backtick (`` ` ``) toggles pause.
- Buildings: **Universal occupancy** — all buildings track heroes inside; building panels show "Heroes inside: N/max" for guilds, Inn, Marketplace, Blacksmith.
- Foundation: EventBus events when heroes enter or exit buildings (for future interior view and LLM chat).

## Prototype v1.3.4 — Refactor Bug Fixes Update

- Fix: **ESC** no longer crashes when opening the pause menu (missing button texture).
- UX: **Command bar** Build, Hire, and Bounty buttons are now clickable (same behavior as hotkeys).
- UX: **Fullscreen/borderless** — click near the top of the screen to switch to windowed mode.
- AI: Heroes **prefer fighting nearby monsters** over going to the Inn; rest/drink only when no enemies nearby or when critically low HP.

## Prototype v1.3.3 — The Inn & AI Behavior Update

- Combat: Heroes inside buildings are now **fully untargetable** by enemies — covers resting, shopping, and all future inside-building states.
- Combat: Enemies no longer **prioritize buildings with heroes inside**, preventing the flush-and-kill pattern.
- Buildings: Heroes now **spend realistic time inside** buildings — buying potions takes 8-12 seconds, armor 16-22 seconds, with randomized durations per task.
- Buildings: Purchases happen **when the hero exits**, not on entry — creating a natural in-and-out feel.
- Inn: Heroes can now **rest at Inns** with faster healing (1 HP/sec vs guild 1 HP/2sec) and will choose a closer Inn over their home guild.
- Inn: Heroes occasionally **"get a drink"** at the Inn when idle, full health, and have spare gold — flavor behavior that makes the world feel alive.
- Inn: Panel now shows **heroes inside**, recovery rate, and gold earned from drinks.
- LLM: OpenAI model is now **configurable** via `OPENAI_MODEL` env var (default: `gpt-5-nano`); added `.env.example` for setup.

## Prototype v1.3.2 — The AI Refactor Update

- AI: **Hero AI decomposed** into 7 focused behavior modules — bounty pursuit, defense, journey, stuck recovery, exploration, shopping, and LLM bridge.
- AI: `basic_ai.py` slimmed from **1,580 to 363 lines** as a coordinator; behavior logic lives in `ai/behaviors/`.
- Quality: **20 new AI behavior tests** (bounty scoring, defense triggers, shopping, stuck recovery, exploration) — total test suite now at **68 tests**.
- Fix: **Marketplace panel** now correctly displays potion research and purchase options.

## Prototype v1.3.1 — The Refactor Update

- Architecture: **Engine decomposed** — InputHandler, DisplayManager, BuildingFactory, CleanupManager extracted from the monolithic engine.
- Architecture: **EventBus** centralizes all event routing (combat, audio, VFX) — replaces manual try/except routing blocks.
- Architecture: **GameSystem Protocol** formalizes system interfaces — all 6 core systems conform.
- Entities: **Building package** — 25+ building classes split into domain modules (guilds, temples, defensive, economic, special) with `HiringBuilding` mixin eliminating duplicate code.
- Entities: **Sim/render separation** — all entity rendering moved to dedicated renderer classes; entity files are now pure simulation logic with no pygame dependency.
- UI: **HUD decomposed** into focused sub-components (hero panel, command bar, top bar) with reusable **Button**, **HPBar**, and **TextLabel** widgets.
- UI: **Building panel** decomposed into per-domain panel renderers via registry pattern.
- Config: All tuning constants grouped into **frozen dataclasses** with backward-compatible aliases.
- Types: **BuildingType**, **HeroClass**, **EnemyType**, **BountyType** enums replace bare strings (backward-compatible via `str` inheritance).
- Quality: **pytest unit test suite** (29 tests) covering combat, economy, bounty, buffs, and spawner systems.

## Prototype v1.3.0 — The Basics Are In Update

- AI: Heroes **buy potions more often** and **use potions before fleeing** (less early retreat).
- UI: ESC menu buttons have **consistent label alignment**.
- Audio: Separate volume controls: **Master**, **Music (ambient)**, and **SFX** (3 sliders).
- Pause: World camera/zoom **does not scroll** while paused / ESC menu open.
- Blacksmith: **Research weapon/armor upgrades**, then heroes can **purchase upgrades** (counts as a purchase for Journey triggers).
- UX: Demolish is **player-owned buildings only** (not monster lairs).

## Prototype v1.2.9 — UI-v2 Update

- UI: Full-screen **(exclusive)**, **borderless fullscreen-windowed**, and **windowed** modes (Graphics menu) with safer resizing behavior.
- UI: ESC now opens a centered **pause/settings** menu (Graphics/Audio/Controls).
- UI: Castle → **Build buildings** opens a centered build catalog with icons/tiles and click-to-place.
- UI: Major visual uplift — cohesive CC0 UI skin (9-slice panels/buttons/icons), tighter spacing, and Tab-toggleable right panel.

## Prototype v1.2.8 — The Audio Update (Hotfix)

- Fix: Bounty flags now render **on top of black fog** (UNSEEN), so they’re visible even in solid-black fog-of-war.

## Prototype v1.2.7 — The Audio Update

- Audio: Added **ambient loop** + expanded SFX coverage (building place/destroy, bounty place/claim, melee hit, enemy death, lair cleared).
- Audio rule (feel): **You can only hear world sounds for actions that are visible on screen** (inside camera viewport **and** `Visibility.VISIBLE`).
- Build UX: Clicking **Build** now opens a **clickable building list** (click-to-select behaves like hotkeys and enables mouse placement).
- Fog-of-war: Bounties can appear in **black fog**, and Rangers will pursue those bounties even if far away/unrevealed.
- Rangers: Baseline AI is more prone to **exploring black fog**, and Rangers earn a small amount of **XP for revealing new tiles**.

## Prototype v1.2.6 — The Ranged Update

- Combat readability: **visible ranged projectiles** for ranged attackers (heroes/enemies/towers), tuned for readability (slower + larger pixels).
- Rangers: **attack from range** (no more running into melee range first) and **bow-shot cue** in attack frames.
- Buildings: **auto-demolish at 0 HP** (except castle = game over) + **player demolish button** (instant, no refund).
- Destruction: demolished/destroyed buildings leave **rubble/debris** behind (visual-only, deterministic).
- Workers: **Peasants and Tax Collectors render as pixel sprites** (no glyphs).
- Tooling: Visual Snapshot System scenarios updated/added (including `ranged_projectiles` and `building_debris`) and strict asset validation stays green.

## Prototype v1.2.5

- New enemy: **Skeleton Archer** (`skeleton_archer`) — ranged-only instant-hit attacks with kiting behavior.
- Spawns from **Skeleton Crypt** (deterministic 80/20 mix) and is now **guaranteed in Wave 1** near the castle for easy testing.
- Pipeline: strict asset validation and Visual Snapshot System enemy catalog cover the new enemy type.

## Prototype v1.2.4

- WK3 UI polish + UX manageability: 1080p borderless default, Quit button, and closeable panels (X).
- Visual Snapshot System: deterministic screenshot capture + comparison gallery to drive look/feel iteration.
- Pixel-art pass: improved CC0 placeholder sprites for buildings/enemies (native tile-multiple sizes for buildings) while keeping fallbacks safe.
- Perf/determinism guardrails: tooling gates remain green (`qa_smoke --quick`, strict asset + attribution validator).

## Prototype v1.2.3

- Hero AI polish: reduced rapid target/goal oscillation (“spaz loops”) via commitment windows/hysteresis.
- Combat correctness: heroes **cannot apply damage while inside buildings** (hard-gated).
- Stuck recovery: deterministic detection + recovery attempts (repath/nudge/reset) to reduce “frozen in the wild” cases.
- QA gate: `python tools/qa_smoke.py --quick` includes deterministic `hero_stuck_repro` and passes (determinism guard first).
- Debuggability: debug UI exposes stuck snapshot + attack-block reason (debug-only, cache-friendly).

## Prototype v1.2.1

- Hero UI: show **Intent** and **Last decision** (action + short reason + age) in **mock** and **--no-llm** modes.
- Bounty UI: show **responders count** and deterministic **attractiveness** tier (low/med/high).
- Early-session clarity: improved bounty placement discoverability (help + tip).
- Determinism guardrails: `qa_smoke --quick` includes a determinism guard and passes (no wall-clock time in sim logic; no global RNG in sim).

## Prototype v1.2.0

- Pixel-art render pipeline improvements: nearest-neighbor scaling + reduced camera shimmer.
- Procedural pixel sprites for tiles, enemies, and buildings (with fallbacks when no assets exist).
- Combat VFX particles for hits/kills to improve readability.
- Fog-of-war visibility system and overlay rendering.
- Added neutral building system (auto-spawned map structures) and supporting systems.

## Prototype v1.1.0

- Heroes have unique stable IDs (prevents synchronized/clumped behavior from name collisions).
- Enemies retarget attackers when hit while attacking buildings.
- Added Peasants that spawn from the castle, build newly placed buildings, and repair structures (castle repair is top priority).
- Newly placed buildings deploy at 1 HP and are non-targetable until construction begins; unusable until fully built.
- Hero UI panels display potion counts; heroes can buy and carry potions when researched.
- Wave pacing tuned (warmup before first wave + larger, less frequent waves).






