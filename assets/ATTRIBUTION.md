## Attribution (Third-Party Assets)

This file tracks all CC0 / open-license assets included in `assets/` (sprites, UI, etc.).
If `assets/third_party/<pack_name>/` exists, this file must exist and be kept up to date.

---

## Credits / Attribution format (required fields)

For each pack:
- **Pack name**:
- **Author / publisher**:
- **License**: (exact license name, e.g., CC0-1.0 / CC-BY-4.0)
- **Source**: (URL)
- **Retrieved**: (YYYY-MM-DD)
- **Modifications**: (e.g., resized to 32×32, palette adjustment, re-exported frames)
- **Used for**: (heroes / enemies / buildings / UI)
- **File locations**:
  - `assets/sprites/...` (list directories)
  - `assets/ui/...` (list directories, if any)

### Pack: <pack_name>
- **Author / publisher**:
- **License**:
- **Source**:
- **Retrieved**:
- **Modifications**:
- **Used for**:
- **File locations**:

### Pack: Kenney (curated subset, CC0)
- **Author / publisher**: Kenney (`https://kenney.nl/`)
- **License**: CC0 1.0 Universal (see `assets/third_party/kenney_cc0/LICENSE_CC0-1.0.txt`)
- **Source**: `https://kenney.nl/assets`
- **Retrieved**: 2025-12-21
- **Modifications**:
  - curated subset only (avoid repo bloat)
  - normalized to 32×32 alignment; nearest-neighbor only
  - where needed for validator coverage, a single `frame_000.png` may be duplicated across required action/state folders as an initial placeholder
- **Used for**: heroes, enemies, buildings
- **File locations**:
  - `assets/sprites/heroes/<warrior|ranger|rogue|wizard>/{idle,walk,attack,hurt,inside}/frame_###.png`
  - `assets/sprites/enemies/<goblin|wolf|skeleton>/{idle,walk,attack,hurt,dead}/frame_###.png`
  - `assets/sprites/buildings/<building_type>/{built,construction,damaged}/frame_###.png`

### Pack: Kingdom original CC0 placeholder sprites (spider)
- **Author / publisher**: Kingdom Sim project
- **License**: CC0, as declared by the original generator
- **Source**: `tools/generate_cc0_placeholders.py::_enemy_frames`
- **Modifications**: W1 regenerated only four spider hurt frames and one dead frame to preserve the original transparent silhouette during tinting. Existing RGB pixels, opaque artwork and death-line detail are unchanged.
- **Used for**: spider enemy hurt/death feedback
- **File locations**:
  - `assets/sprites/enemies/spider/{hurt,dead}/frame_###.png`

---

## Steam patch notes “Credits / Attribution” bullets (copy/paste)

Use this exact bullet structure (one bullet per pack):
- `<Pack Name>` by `<Author>` — License: `<License>` — Source: `<URL>` — Used for: `<heroes/enemies/buildings/ui>`

---

### Pack: Kenney Retro Fantasy Kit (3D models, CC0)
- **Author / publisher**: Kenney (`https://kenney.nl/`)
- **License**: CC0 1.0 Universal (see `assets/models/Models/Kenny raw downloads (for exact paths)/kenney_retro-fantasy-kit/License.txt`)
- **Source**: `https://kenney.nl/assets/retro-fantasy-kit`
- **Retrieved**: 2026-04-16
- **Modifications**: none (GLB pieces referenced by path from building prefabs)
- **Used for**: 3D building prefabs (walls, roofs, floors, doors) kitbashed via `tools/model_assembler_kenney.py`
- **File locations**:
  - `assets/models/Models/GLB format/*.glb` (merged pass-through tree; the piece picker reads from here)
  - `assets/models/Models/Kenny raw downloads (for exact paths)/kenney_retro-fantasy-kit/Models/GLB format/*.glb` (raw)
  - Referenced by `assets/prefabs/buildings/*.json` via `pieces[].model` (prefab attribution: `kenney_retro-fantasy-kit`)

---

### Pack: Kenney Fantasy Town Kit 2.0 (3D models, CC0)
- **Author / publisher**: Kenney (`https://kenney.nl/`)
- **License**: CC0 1.0 Universal (see `assets/models/Models/Kenny raw downloads (for exact paths)/kenney_fantasy-town-kit_2.0/License.txt`)
- **Source**: `https://kenney.nl/assets/fantasy-town-kit`
- **Retrieved**: 2026-04-18
- **Modifications**: All 167 `.glb` + 167 `.obj` + 167 `.mtl` files renamed with the `-fantasy-town` suffix (e.g. `cart.glb` → `cart-fantasy-town.glb`). The shared atlas `Textures/colormap.png` was renamed to `Textures/colormap-fantasy-town.png`, and every GLB's internal `images[].uri` + every OBJ `mtllib` + every MTL `map_Kd` was rewritten to match. Rationale: remove the `Textures/colormap.png` filename collision with Survival Kit + Graveyard Kit in the merged tree, and embed the pack id into each filename for easier identification in the model viewer / assembler. See `.cursor/plans/kenney_assets_models_mapping.plan.md` §3.
- **Used for**: 3D civic / village building prefabs — walls, roofs, stairs, chimneys, banners, carts, fountains, hedges, fences, stalls, road / paving tiles, windmill / watermill, trees, rocks. Planned use: economy buildings (inn, farm, food stand, marketplace) in WK31 Part B.
- **File locations**:
  - `assets/models/Models/GLB format/*-fantasy-town.glb` (canonical merged path for prefab `model` fields)
  - `assets/models/Models/GLB format/Textures/colormap-fantasy-town.png` (shared atlas)
  - `assets/models/Models/OBJ format/*-fantasy-town.{obj,mtl}` (parallel legacy tree, kept in sync)
  - `assets/models/Models/Kenny raw downloads (for exact paths)/kenney_fantasy-town-kit_2.0/Models/{GLB,OBJ} format/*` (raw source of truth, identical byte-for-byte to the merged copies)
  - Referenced by `assets/prefabs/buildings/*.json` via `pieces[].model` (prefab attribution: `kenney_fantasy-town-kit_2.0`)

---

### Pack: Kenney Graveyard Kit 5.0 (3D models, CC0)
- **Author / publisher**: Kenney (`https://kenney.nl/`)
- **License**: CC0 1.0 Universal (see `assets/models/Models/Kenny raw downloads (for exact paths)/kenney_graveyard-kit_5.0/License.txt`)
- **Source**: `https://kenney.nl/assets/graveyard-kit`
- **Retrieved**: 2026-04-18
- **Modifications**: All 91 `.glb` + 91 `.obj` + 91 `.mtl` files renamed with the `-graveyard` suffix (e.g. `altar-stone.glb` → `altar-stone-graveyard.glb`). The shared atlas `Textures/colormap.png` was renamed to `Textures/colormap-graveyard.png`, and every GLB's internal `images[].uri` + every OBJ `mtllib` + every MTL `map_Kd` was rewritten to match. Rationale: same as Fantasy Town — remove the `Textures/colormap.png` filename collision and embed the pack id into each filename. See `.cursor/plans/kenney_assets_models_mapping.plan.md` §3. **WK33:** `assets/models/environment/lair.glb` is a byte copy of `crypt-large-graveyard.glb` (single static mesh for all lair sim types; Ursina `_environment_model_path("lair")`).
- **Used for**: 3D gothic / cemetery props (altars, crypts, coffins, gravestones, iron fences, lanterns, pumpkins, pines) plus **5 animated-ready characters** (`character-ghost-graveyard`, `character-keeper-graveyard`, `character-skeleton-graveyard`, `character-vampire-graveyard`, `character-zombie-graveyard`) usable as enemy placeholders. Planned use: enemy lairs (skeleton_crypt, bandit_camp, etc.) and atmospheric prop dressing.
- **File locations**:
  - `assets/models/environment/lair.glb` (lair building mesh; WK33 copy of `Models/GLB format/crypt-large-graveyard.glb`)
  - `assets/models/Models/GLB format/*-graveyard.glb` (canonical merged path for prefab `model` fields)
  - `assets/models/Models/GLB format/Textures/colormap-graveyard.png` (shared atlas)
  - `assets/models/Models/OBJ format/*-graveyard.{obj,mtl}` (parallel legacy tree, kept in sync)
  - `assets/models/Models/Kenny raw downloads (for exact paths)/kenney_graveyard-kit_5.0/Models/{GLB,OBJ} format/*` (raw source of truth, identical byte-for-byte to the merged copies)
  - Referenced by `assets/prefabs/buildings/*.json` via `pieces[].model` (prefab attribution: `kenney_graveyard-kit_5.0`)

---

### Pack: Kenney Nature Kit 2.1 (3D models, CC0)
- **Author / publisher**: Kenney (`https://kenney.nl/`)
- **License**: CC0 1.0 Universal (see `assets/models/Models/Kenny raw downloads (for exact paths)/kenney_nature-kit/License.txt`)
- **Source**: `https://kenney.nl/assets/nature-kit`
- **Retrieved**: 2026-04-18
- **Modifications**: Selected `.glb` meshes copied into `assets/models/environment/` under stable names (e.g. `grass_tuft_a.glb` ← `Models/GLTF format/grass.glb`) for WK32 grass variety + nature doodad scatter sourcing; originals remain under `Models/GLTF format/`.
- **Used for**: Terrain scatter (grass tufts, flowers, rocks, bushes, logs, stumps, mushrooms) alongside existing `environment/grass.obj` path; building prefab accents (logs, rocks) where referenced from prefab JSON.
- **File locations**:
  - `assets/models/Models/GLTF format/*.glb` (merged Nature Kit — factor-only shader path in tools/game)
  - `assets/models/environment/grass_tuft_a.glb`, `grass_tuft_b.glb`, `grass_flower_red.glb`, `grass_flower_yellow.glb` (Nature Kit GLB copies; names match `ursina_renderer._environment_grass_and_doodad_model_lists` tokens)
  - `assets/models/environment/bush_small.glb`, `bush_large.glb`, `rock_small_a.glb`, `rock_small_b.glb`, `rock_small_c.glb`, `log_wide.glb`, `stump_round.glb`, `mushroom_tan.glb` (scanner prefixes: `bush` / `rock` / `log` / `stump` / `mushroom`)
  - `assets/models/environment/rock_gy_cluster.obj`, `rock_gy_tall.obj` (promoted from Kenney Graveyard Kit OBJ exports + `rocks-graveyard.mtl` / `rocks-tall-graveyard.mtl` in the same folder)
  - `assets/models/environment/log_survival.obj`, `log_small.obj` (promoted from Kenney Survival Kit `tree-log.obj` / `tree-log-small.obj` + `tree-log.mtl` sidecars)
  - `assets/models/environment/tree_meadow_tall.obj`, `tree_meadow_small.obj`, `tree_meadow_thin.obj` (promoted from Kenney Nature Kit OBJ: `tree_tall` / `tree_small` / `tree_thin` + sidecar `.mtl`; `mtllib` rewrites only). Replace scatter-only `tree_pine.obj` and remove legacy `tree_pine.glb` (cross-billboard pine read wrong after the WK32 env tint pass — WK32-R2-BUG-002).
  - `assets/models/environment/rock_meadow_flat.obj`, `rock_meadow_spire.obj`, `rock_meadow_chunk.obj` (promoted from Kenney Nature Kit `rock_largeC`, `rock_tallA`, `rock_smallG` OBJ + `.mtl`; `mtllib` rewrites) for additional doodad variety (WK32 r2).
  - Referenced by `assets/prefabs/buildings/*.json` via `pieces[].model` where applicable (prefab attribution: `kenney_nature-kit`)

---

### Pack: Kenney Survival Kit (3D models, CC0)
- **Author / publisher**: Kenney (`https://kenney.nl/`)
- **License**: CC0 1.0 Universal (see `assets/models/Models/Kenny raw downloads (for exact paths)/kenney_survival-kit/License.txt`)
- **Source**: `https://kenney.nl/assets/survival-kit`
- **Retrieved**: 2026-04-18
- **Modifications**: Survival-only basenames live unsuffixed in the merged `Models/GLB format/` tree; the Retro–Survival filename collisions (`fence.glb` → Retro copy, `floor.glb` / `structure.glb` → Survival copies) are resolved per `.cursor/plans/kenney_assets_models_mapping.plan.md` §3.3 and `game/graphics/kenney_material.py` (`_MERGED_COLLISION_PACK`). Runtime applies a 1.14 pack extent multiplier vs Retro calibration.
- **Used for**: Camp / wilderness prop dressing in building prefabs — tents and canvas lean-tos, campfires, fortified spike fences, tools, crates/boxes/barrels, signposts, resource piles. WK158: goblin/bandit lair camps, rogue guild den markers, herald post stage ladder; earlier: ranger guild outpost (WK34), herald post (WK133). Big-surface pieces carry `texture_override` retro skins per `.cursor/plans/prefab_texture_override_standard.md`; small detailed props keep source materials.
- **File locations**:
  - `assets/models/Models/GLB format/*.glb` (merged tree — Survival-only basenames, e.g. `tent.glb`, `campfire-pit.glb`, `fence-fortified.glb`, `box.glb`, `signpost-single.glb`, `barrel.glb`)
  - `assets/models/Models/Kenny raw downloads (for exact paths)/kenney_survival-kit/Models/*` (raw source of truth)
  - `assets/models/environment/log_survival.obj`, `log_small.obj` (promoted OBJ copies, listed under the Nature Kit entry above)
  - Referenced by `assets/prefabs/buildings/*.json` via `pieces[].model` (prefab attribution: `kenney_survival-kit`)

---

### Pack: kingdomsim_cc0_placeholders
- **Author / publisher**: Kingdom Sim (Jaimie Montague + AI-assisted tooling)
- **License**: CC0-1.0
- **Source**: Generated in-repo (see `assets/third_party/kingdomsim_cc0_placeholders/README.txt`)
- **Retrieved**: 2025-12-21
- **Modifications**: N/A (generated directly as 32x32, pixel-aligned)
- **Used for**: heroes / enemies / buildings (initial placeholder PNG coverage to replace procedural shapes/letters)
- **File locations**:
  - `assets/sprites/heroes/*/*/frame_000.png`
  - `assets/sprites/enemies/*/*/frame_000.png`
  - `assets/sprites/buildings/*/*/frame_000.png`

---

### Pack: Tiny RPG Character Asset Pack v1.03
- **Author / publisher**: Zerie
- **License**: Custom itch.io asset license — personal/commercial use and editing allowed; resale/redistribution of the asset pack prohibited.
- **Source**: `https://zerie.itch.io/tiny-rpg-character-asset-pack`
- **Retrieved**: 2026-04-30
- **Modifications**:
  - sliced 100×100 animation strips into per-action `frame_###.png` files
  - cropped visible content and centered native pixels inside 48×48 transparent runtime canvases
  - recolored Archer-derived rogue frames toward steel/purple accents
- **Used for**: hero and enemy unit sprites
- **File locations**:
  - `assets/sprites/vendor/tiny_rpg_pack_v1_03/`
  - `assets/sprites/heroes/<warrior|ranger|rogue|wizard|cleric>/{idle,walk,attack,hurt,inside,dead}/frame_###.png`
  - W1 death clips: Knight, Archer (ranger/rogue), Wizard and Priest death strips; exported with the existing native48px canvas and rogue recolor, preserving all existing actions.
  - `assets/sprites/enemies/<bandit|goblin|skeleton|skeleton_archer>/{idle,walk,attack,hurt,dead}/frame_###.png`

---

### Pack: kingdomsim_ui_cc0
- **Author / publisher**: Kingdom Sim (Jaimie Montague + AI-assisted tooling)
- **License**: CC0-1.0 (see `assets/third_party/kingdomsim_ui_cc0/LICENSE_CC0-1.0.txt`)
- **Source**: Generated in-repo (see `assets/third_party/kingdomsim_ui_cc0/README.txt`)
- **Retrieved**: 2026-01-18
- **Modifications**: N/A (generated directly as pixel-aligned UI textures/icons)
- **Used for**: UI panels, buttons, and icons
- **File locations**:
  - `assets/ui/kingdomsim_ui_cc0/panels/*.png`
  - `assets/ui/kingdomsim_ui_cc0/buttons/*.png`
  - `assets/ui/kingdomsim_ui_cc0/icons/*.png`

---

### Pack: kingdomsim_generated_building_textures
- **Author / publisher**: Kingdom Sim (Jaimie Montague + AI-assisted tooling)
- **License**: CC0-1.0
- **Source**: Generated in-repo by generator scripts (see below); online low-poly fantasy references used for style only, with no third-party pixels copied.
- **Retrieved**: 2026-04-25 (Inn), 2026-04-26 (Food Stand)
- **Modifications**: N/A (generated directly as 64x64 / 128x128 PNG texture overrides and small OBJ door/window overlays)
- **Used for**: Inn and Food Stand building texture polish (wood planks, stone blocks, roof shingles, door/window/dormer detail, UV window decals, canvas awning)
- **File locations**:
  - `assets/textures/buildings/inn/inn_wood_planks.png`
  - `assets/textures/buildings/inn/inn_stone_blocks.png`
  - `assets/textures/buildings/inn/inn_roof_shingles.png`
  - `assets/textures/buildings/inn/inn_window_panel.png`
  - `assets/textures/buildings/inn/inn_*_detail.png`
  - `assets/models/buildings/inn_door_panel.obj`
  - `assets/models/buildings/inn_door_panel.mtl`
  - `assets/models/buildings/inn_window_panel.obj`
  - `assets/models/buildings/inn_window_panel.mtl`
  - `assets/textures/buildings/food_stand/food_stand_wood_stall.png`
  - `assets/textures/buildings/food_stand/food_stand_canvas_awning.png`
- **Generator scripts**:
  - `tools/generate_inn_texture_overrides.py` — Inn textures
  - `tools/generate_food_stand_texture_overrides.py` — Food Stand textures

---

## Audio Assets

### Pack: Kenney Game Assets: Audio
- **Author / publisher**: Kenney (`https://kenney.nl/`)
- **License**: CC0 1.0 Universal (see `assets/audio/third_party/kenney_audio_cc0/LICENSE_CC0-1.0.txt`)
- **Source**: `https://kenney.nl/assets/audio-pack`
- **Retrieved**: 2026-01-27
- **Modifications**: Curated subset (UI clicks, building placement sounds); normalized volume levels
- **Used for**: UI clicks, UI confirm/error, building placement sounds
- **File locations**:
  - `assets/audio/sfx/ui_click.ogg`
  - `assets/audio/sfx/ui_confirm.ogg`
  - `assets/audio/sfx/ui_error.ogg`
  - `assets/audio/sfx/building_place.ogg`

### Pack: OpenGameArt CC0 Collections
- **Author / publisher**: rubberduck (opengameart.org) + other CC0 contributors
- **License**: CC0 1.0 Universal
- **Source**: `https://opengameart.org/content/100-cc0-sfx` (and related RPG Sound Pack collections)
- **Retrieved**: 2026-01-27
- **Modifications**: Curated subset (ranged weapon sounds, building destruction, bounty placement, combat sounds, celebration sounds, enemy-type-specific sounds, dragon boss cues); normalized volume levels
- **Used for**: Ranged weapon attack sounds (bow release), building destruction, bounty placement/claim, combat sounds (melee hit, enemy death), celebration sounds (lair cleared), hero hire/purchase confirmations, enemy-type-specific attack/death/ambient sounds (WK61), dragon boss cues for Ashwing's Hoard (WK143)
- **File locations**:
  - `assets/audio/sfx/bow_release.ogg`
  - `assets/audio/sfx/building_destroy.ogg`
  - `assets/audio/sfx/bounty_place.ogg`
  - `assets/audio/sfx/bounty_claimed.ogg`
  - `assets/audio/sfx/hero_hired.ogg`
  - `assets/audio/sfx/melee_hit.ogg`
  - `assets/audio/sfx/enemy_death.ogg`
  - `assets/audio/sfx/lair_cleared.ogg`
  - `assets/audio/sfx/dragon_roar.ogg` (WK143: from `weird_04.ogg`)
  - `assets/audio/sfx/dragon_phase.ogg` (WK143: from `gong_02.ogg`)
  - `assets/audio/sfx/dragon_fire_telegraph.ogg` (WK143: from `machine_03.ogg`)
  - `assets/audio/sfx/dragon_fire_impact.ogg` (WK143: from `explosion.ogg`)
  - `assets/audio/sfx/purchase.ogg` (WK152: from `key_open_02.ogg`, trimmed to 0.33s, faded and gain-scaled; distinct from lair celebration)
  - `assets/audio/sfx/poi_discovered.ogg` (WK152: from `bell_03.ogg`, trimmed to 1.2s, faded and gain-scaled)
  - `assets/audio/sfx/building_under_attack_rumble.ogg` (WK152: from `slam_03.ogg`, trimmed to 0.55s, low-pass filtered, faded and gain-scaled)
  - `assets/audio/sfx/goblin_attack.ogg` (WK61: from hit_03.ogg)
  - `assets/audio/sfx/goblin_death.ogg` (WK61: from other_01.ogg)
  - `assets/audio/sfx/goblin_ambient.ogg` (WK61: from noise_02.ogg)
  - `assets/audio/sfx/wolf_attack.ogg` (WK61: from hit_02.ogg)
  - `assets/audio/sfx/wolf_death.ogg` (WK61: from other_02.ogg)
  - `assets/audio/sfx/wolf_ambient.ogg` (WK61: from noise_01.ogg)
  - `assets/audio/sfx/skeleton_attack.ogg` (WK61: from metal_01.ogg)
  - `assets/audio/sfx/skeleton_death.ogg` (WK61: from wooden_01.ogg)
  - `assets/audio/sfx/skeleton_ambient.ogg` (WK61: from metal_02.ogg)
  - `assets/audio/sfx/spider_attack.ogg` (WK61: from spring_01.ogg)
  - `assets/audio/sfx/spider_death.ogg` (WK61: from plop_02.ogg)
  - `assets/audio/sfx/spider_ambient.ogg` (WK61: from spring_02.ogg)
  - `assets/audio/sfx/bandit_attack.ogg` (WK61: from hit_04.ogg)
  - `assets/audio/sfx/bandit_death.ogg` (WK61: from other_03.ogg)
  - `assets/audio/sfx/bandit_ambient.ogg` (WK61: from other_04.ogg)

### Pack: Kingdom Sim WK153 original combat cues
- **Author / publisher**: Original procedural audio authored for Kingdom Sim by the Codex Agent14 session, 2026-10-31.
- **License**: CC0 1.0 Universal (see `assets/audio/third_party/kingdom_wk153/LICENSE_CC0-1.0.txt`).
- **Source**: Complete retained synthesis recipe `assets/audio/third_party/kingdom_wk153/generate.py`; no third-party samples, recordings, melodies or soundfonts.
- **Modifications**: Original harmonic horns, bell envelopes and deterministic local-noise transients, normalized to 0.65 PCM peak, encoded from signed 16-bit 44.1kHz stereo PCM as Vorbis quality 4. The game ships only the OGG playback path; ffmpeg is an authoring tool, not a new runtime dependency.
- **Used for / file locations**: `assets/audio/sfx/wave_horn.ogg`, `wave_cleared.ogg`, `boss_defeated.ogg`, `castle_destroyed.ogg`, `hero_heal.ogg`, `hero_hit.ogg`, `critical_hit.ogg`, `boss_intro.ogg`, `boss_phase.ogg`, `boss_telegraph.ogg`, `boss_impact.ogg` (all in the same SFX directory).

### Pack: Kingdom Sim WK178 hero death knell
- **Author / publisher**: Original procedural audio authored for Kingdom Sim by a Claude Code session, 2026-12-19.
- **License**: CC0 1.0 Universal (see `assets/audio/third_party/kingdom_wk178/LICENSE_CC0-1.0.txt`).
- **Source**: Complete retained synthesis recipe `assets/audio/third_party/kingdom_wk178/generate.py`; no third-party samples, recordings, melodies or soundfonts.
- **Modifications**: Additive inharmonic church-bell partials (hum, prime, minor-third tierce, quint, nominal, superquint, octave nominal) struck twice, normalized to 0.8 PCM peak, encoded from signed 16-bit 44.1kHz stereo PCM as Vorbis quality 4.
- **Used for / file locations**: `assets/audio/sfx/hero_death.ogg` (the `hero_died` event).

### Pack: Freesound.org CC0 Ambient Loops
- **Author / publisher**: neartheatmoshphere (Freesound.org user)
- **License**: CC0 1.0 Universal
- **Source**: `https://freesound.org/people/neartheatmoshphere/sounds/676787/` ("Blinking Forest Acoustic")
- **Retrieved**: 2026-01-27
- **Modifications**: WK152 runtime copy re-encoded as stereo 44.1kHz Vorbis OGG (quality 4), with 16-bit PCM input conversion; source recording retained under `.cursor/human_provided/game_ambient_loop/`. SDL mixes to signed 16-bit PCM. Track duration preserved (69.818s); per-track gain remains 0.4.
- **Used for**: Background ambient atmosphere (single neutral loop for Build A)
- **File locations**:
  - `assets/audio/ambient/ambient_loop.ogg`

### Pack: Legacy Vania NPC v7 (Itch.io — purchased license)
- **Author / publisher**: Adrien Combecau (DidiGameboy) — `https://didigameboy.itch.io`
- **License**: Itch.io Asset Licence Agreement (see `assets/sprites/vendor/legacy-vania-npc-v7/Game Pack Licence.txt`; single Media Product use; credit “additional art assets”)
- **Source**: Legacy Vania / NPC pack (vendor folder `legacy-vania-npc-v7`)
- **Retrieved**: 2026-04-30
- **Modifications**: Horizontal strips split to per-frame PNGs; black background keyed to alpha; **nearest-neighbor** letterbox into `UNIT_SPRITE_PIXELS` (default `--content-scale` 1.0 preserves vendor sharpness). Builder variant: straw-hat pixels only recolored to green via `tools/legacy_vania_export_worker_frames.py`. Peasant walk: if `npc-villager1-fisherman_walk.png` is a tiny stub (~600 bytes), exporter uses `npc-villager10-anim-walk_strip6.png`. Tax collector uses **npc-cape2** strips without knife walk/attack (idle stance, walk + walk-stance, jab for collect, hurt/fall/recover, waiting crouch); run `python tools/legacy_vania_export_worker_frames.py --execute`. Ursina on-screen worker height uses `URSINA_WORKER_BILLBOARD_BASE`, `URSINA_WORKER_BILLBOARD_Y_SCALE_MUL`, and env overrides (`KINGDOM_URSINA_WORKER_SCALE`, `KINGDOM_URSINA_WORKER_Y_MUL`) in `config.py` — not by downsampling these PNGs.
- **Used for**: Worker sprites — peasants (fisherman walk with fallback), tax collector (npc-cape2 only), builder peasant (green-hat variant)
- **File locations**:
  - `assets/sprites/vendor/legacy-vania-npc-v7/spritesheets/*.png` (source strips)
  - `assets/sprites/workers/peasant/{idle,walk,work}/frame_*.png`
  - `assets/sprites/workers/peasant_builder/{idle,walk,work}/frame_*.png`
  - `assets/sprites/workers/tax_collector/{idle,walk,collect,return,hurt,dead,rest}/frame_*.png`

### Building interiors

Original HUD art generated for Kingdom Sim with OpenAI image generation, December 2026.
The game renders the following atlases from `assets/ui/interiors/`.

- `shops.png` contains the smithy and market.
- `halls.png` contains the inn and throne hall.
- `guilds.png` contains the warrior, ranger, rogue and wizard guilds.
- `town.png` contains the temple, guardhouse, cottage and trading post.
- `commons.png` contains the herald's study, food stall, barn and crypt.
- `wilds.png` contains the fortress, cave, mine and portal.
- `items.png` contains the shop goods, tankard, bed and coins.
- `portraits.png` contains the five hero classes and a worker.
- `visitors.png` contains transparent illustrations of visiting heroes.
- `hosts.png` contains sixteen original portraits of the people who run the rooms.

### wk14: Interior ambient and building-under-attack (optional)

Per-building interior loops remain optional; entering an interior pauses the cached outdoor channel and exiting resumes it. WK152 supplies the building-under-attack rumble from the existing OpenGameArt CC0 pack (see mapping above). Required filenames and gain/cooldown behavior are in `game/audio/EVENT_CONTRACT.md`.


## Kingdom character miniatures

Original geometry, vertex colours, rigs and animation by the Kingdom project. Generated by `tools/build_character_models.py` without external assets.

- `assets/models/heroes/warrior.glb`
- `assets/models/heroes/ranger.glb`
- `assets/models/heroes/rogue.glb`
- `assets/models/heroes/wizard.glb`
- `assets/models/heroes/cleric.glb`
- `assets/models/workers/guard.glb`
- `assets/models/workers/peasant.glb`
- `assets/models/workers/peasant_builder.glb`
- `assets/models/workers/tax_collector.glb`
- `assets/models/workers/herald.glb`
- `assets/models/enemies/goblin.glb`
- `assets/models/enemies/goblin_warchief.glb`
- `assets/models/enemies/skeleton.glb`
- `assets/models/enemies/skeleton_archer.glb`
- `assets/models/enemies/bandit.glb`
- `assets/models/enemies/bandit_lord.glb`
- `assets/models/enemies/zombie.glb`
- `assets/models/enemies/demon_overlord.glb`
- `assets/models/enemies/wolf.glb`
- `assets/models/enemies/spider.glb`
- `assets/models/enemies/dragon.glb`

## Kingdom 3D characters

Original sculpts, rigs, vertex colours, surface textures and animation by the Kingdom project, built in Blender by the scripts in `tools/character_forge/`. No third-party meshes, textures or motion.

- `assets/models/characters/bandit.glb`
- `assets/models/characters/bandit_lord.glb`
- `assets/models/characters/cleric.glb`
- `assets/models/characters/demon_overlord.glb`
- `assets/models/characters/dragon.glb`
- `assets/models/characters/goblin.glb`
- `assets/models/characters/goblin_warchief.glb`
- `assets/models/characters/guard.glb`
- `assets/models/characters/herald.glb`
- `assets/models/characters/peasant.glb`
- `assets/models/characters/peasant_builder.glb`
- `assets/models/characters/ranger.glb`
- `assets/models/characters/rogue.glb`
- `assets/models/characters/skeleton.glb`
- `assets/models/characters/skeleton_archer.glb`
- `assets/models/characters/spider.glb`
- `assets/models/characters/surfaces.png` (material tiles, painted by `tools/character_forge/surfaces.py`)
- `assets/models/characters/tax_collector.glb`
- `assets/models/characters/warrior.glb`
- `assets/models/characters/wizard.glb`
- `assets/models/characters/wolf.glb`
- `assets/models/characters/zombie.glb`

## Kingdom Hearthwood

Original work for Kingdom, no third-party sources. Buildings, building sites, lairs, places, town walls, flags,
trees, plants and rocks are sculpted in Blender by `tools/world_forge` (`roster/`). The textures under
`assets/textures/world/` are painted by `tools/world_forge/surfaces.py`, `foliage.py` and `ground.py`. The build menu
pictures under `assets/ui/buildings/` are photographs of the models (`tools/world_forge/preview.py --view icon`).

- `assets/models/buildings/blacksmith.glb`
- `assets/models/buildings/castle.glb`
- `assets/models/buildings/farm.glb`
- `assets/models/buildings/food_stand.glb`
- `assets/models/buildings/guardhouse.glb`
- `assets/models/buildings/herald_post.glb`
- `assets/models/buildings/house.glb`
- `assets/models/buildings/house_b.glb`
- `assets/models/buildings/house_c.glb`
- `assets/models/buildings/inn.glb`
- `assets/models/buildings/lair_bandit_camp.glb`
- `assets/models/buildings/lair_goblin_camp.glb`
- `assets/models/buildings/lair_graveyard.glb`
- `assets/models/buildings/lair_skeleton_crypt.glb`
- `assets/models/buildings/lair_spider_nest.glb`
- `assets/models/buildings/lair_wolf_den.glb`
- `assets/models/buildings/marketplace.glb`
- `assets/models/buildings/plot_1x1.glb`
- `assets/models/buildings/plot_2x2.glb`
- `assets/models/buildings/plot_3x2.glb`
- `assets/models/buildings/plot_3x3.glb`
- `assets/models/buildings/plot_3x4.glb`
- `assets/models/buildings/poi_abandoned_camp.glb`
- `assets/models/buildings/poi_ancient_ruins.glb`
- `assets/models/buildings/poi_bandit_fortress.glb`
- `assets/models/buildings/poi_cave_entrance.glb`
- `assets/models/buildings/poi_demon_portal.glb`
- `assets/models/buildings/poi_dragon_cave.glb`
- `assets/models/buildings/poi_druid_grove.glb`
- `assets/models/buildings/poi_gravestone.glb`
- `assets/models/buildings/poi_graveyard.glb`
- `assets/models/buildings/poi_hermit_hut.glb`
- `assets/models/buildings/poi_mine_entrance.glb`
- `assets/models/buildings/poi_mysterious_well.glb`
- `assets/models/buildings/poi_ruined_outpost.glb`
- `assets/models/buildings/poi_shrine.glb`
- `assets/models/buildings/poi_treasure_cache.glb`
- `assets/models/buildings/poi_windmill_ruin.glb`
- `assets/models/buildings/poi_wizard_tower.glb`
- `assets/models/buildings/ranger_guild.glb`
- `assets/models/buildings/rogue_guild.glb`
- `assets/models/buildings/temple.glb`
- `assets/models/buildings/trading_post.glb`
- `assets/models/buildings/warrior_guild.glb`
- `assets/models/buildings/wizard_guild.glb`
- `assets/models/buildings/worksite_hall_20.glb`
- `assets/models/buildings/worksite_hall_50.glb`
- `assets/models/buildings/worksite_long_20.glb`
- `assets/models/buildings/worksite_long_50.glb`
- `assets/models/buildings/worksite_post_20.glb`
- `assets/models/buildings/worksite_post_50.glb`
- `assets/models/buildings/worksite_small_20.glb`
- `assets/models/buildings/worksite_small_50.glb`
- `assets/models/buildings/worksite_stall_20.glb`
- `assets/models/buildings/worksite_stall_50.glb`
- `assets/models/buildings/worksite_stone_20.glb`
- `assets/models/buildings/worksite_stone_50.glb`
- `assets/models/environment/bounty_flag_hearthwood.glb`
- `assets/models/environment/bush_bloom_hearthwood.glb`
- `assets/models/environment/bush_fern_hearthwood.glb`
- `assets/models/environment/bush_rock_hearthwood.glb`
- `assets/models/environment/campfire_hearthwood.glb`
- `assets/models/environment/fire_basket_hearthwood.glb`
- `assets/models/environment/flower_patch_0_hearthwood.glb`
- `assets/models/environment/flower_patch_1_hearthwood.glb`
- `assets/models/environment/flower_wild_hearthwood.glb`
- `assets/models/environment/goto_flag_hearthwood.glb`
- `assets/models/environment/grass_tuft_0_hearthwood.glb`
- `assets/models/environment/grass_tuft_1_hearthwood.glb`
- `assets/models/environment/grass_tuft_2_hearthwood.glb`
- `assets/models/environment/grass_tuft_3_hearthwood.glb`
- `assets/models/environment/log_moss_hearthwood.glb`
- `assets/models/environment/log_stack_hearthwood.glb`
- `assets/models/environment/mushroom_hearthwood.glb`
- `assets/models/environment/path_stone_hearthwood.glb`
- `assets/models/environment/rock_hearthwood.glb`
- `assets/models/environment/rock_small_hearthwood.glb`
- `assets/models/environment/rock_tall_hearthwood.glb`
- `assets/models/environment/rubble_0_hearthwood.glb`
- `assets/models/environment/rubble_1_hearthwood.glb`
- `assets/models/environment/rubble_2_hearthwood.glb`
- `assets/models/environment/rubble_3_hearthwood.glb`
- `assets/models/environment/rubble_4_hearthwood.glb`
- `assets/models/environment/rubble_5_hearthwood.glb`
- `assets/models/environment/stone_small_hearthwood.glb`
- `assets/models/environment/tree_default_hearthwood.glb`
- `assets/models/environment/tree_meadow_hearthwood.glb`
- `assets/models/environment/tree_oak_hearthwood.glb`
- `assets/models/environment/tree_pineround_hearthwood.glb`
- `assets/models/environment/tree_pinesmall_hearthwood.glb`
- `assets/models/environment/tree_pinetall_hearthwood.glb`
- `assets/models/environment/tree_simple_hearthwood.glb`
- `assets/models/walls/gate.glb`
- `assets/models/walls/gate_banners_locked.glb`
- `assets/models/walls/gate_banners_open.glb`
- `assets/models/walls/gate_portcullis.glb`
- `assets/models/walls/gate_ruin.glb`
- `assets/models/walls/gate_stakes.glb`
- `assets/models/walls/quarry.glb`
- `assets/models/walls/wall_a.glb`
- `assets/models/walls/wall_b.glb`
- `assets/models/walls/wall_broken_a.glb`
- `assets/models/walls/wall_broken_b.glb`
- `assets/models/walls/wall_c.glb`
- `assets/models/walls/wall_corner.glb`
- `assets/models/walls/wall_corner_broken.glb`
- `assets/models/walls/wall_pier.glb`
- `assets/models/walls/wall_ruin_a.glb`
- `assets/models/walls/wall_ruin_b.glb`
- `assets/models/walls/wall_stakes.glb`
- `assets/models/walls/wall_stakes_corner.glb`
- `assets/textures/world/foliage.png`
- `assets/textures/world/ground.png`
- `assets/textures/world/surfaces.png`
- `assets/ui/buildings/blacksmith.png`
- `assets/ui/buildings/guardhouse.png`
- `assets/ui/buildings/herald_post.png`
- `assets/ui/buildings/inn.png`
- `assets/ui/buildings/marketplace.png`
- `assets/ui/buildings/ranger_guild.png`
- `assets/ui/buildings/rogue_guild.png`
- `assets/ui/buildings/temple.png`
- `assets/ui/buildings/trading_post.png`
- `assets/ui/buildings/warrior_guild.png`
- `assets/ui/buildings/wizard_guild.png`
