# Character Forge

Sculpts, animates and exports every 3D character in the game. One file per
character in `roster/`, one skinned `.glb` per character in
`assets/models/characters/`. No downloaded art: everything is made here.

```powershell
# build (Blender, about 10 s)
& "$env:LOCALAPPDATA\Programs\blender-5.3.1-windows-x64\blender.exe" --background --factory-startup --python tools/character_forge/forge.py -- warrior
# look at it, drawn by the game's own renderer and shader (about 6 s)
.venv\Scripts\python.exe tools\character_forge\preview.py warrior
.venv\Scripts\python.exe tools\character_forge\preview.py warrior --view clip --clip attack --yaw 60
```

Previews go to `docs/screenshots/forge/<name>_{turn,face,clips,game}.png`.

| File | What it holds |
|---|---|
| `kit.py` | Shapes: `body` (stacked rings), `limb` (rings along a path), `tube`, `ball`, `box`, `plate`, `lathe`, `ring`, `sheet` (cloth), `blade`. Placement: `at`, `side`, `arm_space`, `held`. Bakes contact shading and worn edges. |
| `body.py` | Ready-made anatomy, clothes, armour and weapons for humanoids. |
| `rig.py` | `Humanoid` skeleton, IK posing, pose keys, clip library (`idle`, `run`, `walk`, `hurt`, `dead`, `keys`), and `dangle` chains that swing by themselves. `Rig` + `Poser` for beasts. |
| `roster/warrior.py` | The worked example. Read it first. |

## Conventions

- Metres, Y up, the character faces +Z, its LEFT is +X. A person is about 1.8 tall.
- `build()` returns `dict(sculpt=, height=, stride=, clips={...})`.
  - `height`: nominal standing height without hats or horns. The game scales this
    to `WORLD_HEIGHT` in `game/graphics/unit_model_asset.py`.
  - `stride`: metres covered by one loop of the `walk` clip. The game plays the
    clip by distance travelled, so feet stay planted. Pass the same number to `run`/`walk`.
- Arms rest 30 degrees out. Build arm pieces with `arm_space`, held things with `held`.
- Write left-side pieces and names (`.L`) and use `side("LR")`/`side("R")` to place them.
- Clips: `idle` (loop), `walk` (loop, the travelling gait), `attack` (one-shot,
  `impact` = the fraction where the blow lands, the arrow leaves or the spell fires),
  `hurt`, `dead` (ends lying still). Optional: `attack2` (alternates with `attack`),
  `work`, `inside`, `collect`, `rest`, `return`. One-shots start and end in the idle stance.
- Attacks run .65 to .95 s with `impact` around .45 to .55.

## Quality bar

- It must hold up beside the Hearthwood buildings: layered clothing, trims, straps,
  buckles and wear, not smooth mannequin parts.
- It must read at 25 to 80 pixels tall: one bold silhouette idea, two or three big
  colour areas, value contrast between neighbours, slightly oversized weapon and hands.
- Look at all eight directions, from above, in every clip. Nothing floats, pokes
  through or splits; feet stay on the ground; the dead pose rests on the ground.
- 6,000 to 13,000 triangles. Crowds of 100 are normal.
