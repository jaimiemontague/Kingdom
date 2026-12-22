# World Forge

Sculpts everything in the world that is not alive: buildings, building sites, lairs, places, town walls,
flags, trees, plants and rocks. No downloaded art. Characters have their own forge next door.

```powershell
# build (Blender, a few seconds per model)
& "$env:LOCALAPPDATA\Programs\blender-5.3.1-windows-x64\blender.exe" --background --factory-startup --python tools/world_forge/forge.py -- house inn
# look at it, drawn by the game's own shader, sun and shadows
.venv\Scripts\python.exe tools\world_forge\preview.py house
# look at it in the real game
.venv\Scripts\python.exe tools\capture_world_3d.py --help
# after changing a building the player can place, renew its picture in the build menu
.venv\Scripts\python.exe tools\world_forge\preview.py inn --view icon
```

| File | What it holds |
|---|---|
| `kit.py` | Shapes, placement (`at`), paints (`M.stone("#8a8475")`), stonework, planks, roofs, doors, windows, leaf cards. Bakes shelter, wear and dirt. |
| `roster/*.py` | The models. A function marked `@model("buildings/house.glb")` returns a finished `Build`. |
| `surfaces.py`, `foliage.py`, `ground.py` | Paint the tiles in `assets/textures/world/`. |
| `export.py` | Writes the `.glb`. The game reads it with `game/graphics/world_model_asset.py` and draws it with `world_model_shader.py`. |

## Conventions

- Y up, +Z is the front, +X is the viewer's right. Buildings are in metres and their prefab scales them
  (about .333, since a tile is 3 m). Nature, walls and flags are in tiles.
- Keep a building inside its footprint. Changing a footprint is a gameplay decision.
- Anything below y = -.12 m in `buildings/` is a footing: the game draws it 3 m lower, so walls reach the
  ground on a slope. Bury the rim of any sheet of earth (see `earth()` in `roster/worksites.py`).
- `M.glass` lights up at night. Bake lamplight on what stands near it.
- A new file needs a line in `assets/ATTRIBUTION.md`.

## The look

The same as the characters': rugged and believable, never a cartoon. The shader adds grain, cracks, rain
marks, moss, rust and mud. The sculpting is the bigger roughness: nothing straight, nothing evenly spaced,
no two pieces alike, things missing, mended and leaning. Dull, weathered colours: the game's
shaders lighten them and thin out the dirt ("A fair day" in `game/graphics/env_grade.py`), so judge colours in
a preview, not by their hex code. No clean boxes, balls or cones where a player can see them.
