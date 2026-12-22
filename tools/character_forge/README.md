# Character Forge

Sculpts, animates and exports every 3D character in the game. One file per
character in `roster/`, one skinned `.glb` per character in
`assets/models/characters/`. No downloaded art: everything is made here.

```powershell
# build (Blender, about 10 s)
& "$env:LOCALAPPDATA\Programs\blender-5.3.1-windows-x64\blender.exe" --background --factory-startup --python tools/character_forge/forge.py -- warrior
# look at it, drawn by the game's own renderer and shader (about 6 s)
.venv\Scripts\python.exe tools\character_forge\preview.py warrior
.venv\Scripts\python.exe tools\character_forge\preview.py warrior --view head
.venv\Scripts\python.exe tools\character_forge\preview.py warrior --view clip --clip attack --yaw 60
```

Previews go to `docs/screenshots/forge/<name>_{turn,face,head,clips,game}.png`.

| File | What it holds |
|---|---|
| `kit.py` | Shapes: `body` (stacked rings), `limb` (rings along a path), `tube`, `ball`, `box`, `plate`, `lathe`, `ring`, `sheet` (cloth), `blade`. Placement: `at`, `side`, `arm_space`, `held`. Bakes contact shading and worn edges. |
| `surfaces.py` | Paints the shared material tiles (weave, grain, scratches, grime) into `assets/models/characters/surfaces.png`. |
| `body.py` | Ready-made anatomy, clothes, armour and weapons for humanoids. |
| `rig.py` | `Humanoid` skeleton, IK posing, pose keys, clip library (`idle`, `run`, `walk`, `hurt`, `dead`, `keys`), and `dangle` chains that swing by themselves. `Rig` + `Poser` for beasts. |
| `roster/warrior.py` | The worked example. Read it first. |

## Conventions

- Metres, Y up, the character faces +Z, its LEFT is +X. A person is about 1.8 tall.
- `build()` returns `dict(sculpt=, height=, stride=, clips={...})`.
  - `height`: crown of the bare head, standing (`rig.height`), without hats or horns. The game scales this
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

## The look

Rugged and believable, never a cartoon. Think of people and beasts who live outdoors
and fight for a living, seen on a sunny day (the shader lightens every paint: "A fair day" in `game/graphics/env_grade.py`). `roster/warrior.py` is the bar.

- **Proportions of real bodies.** A person is 6 to 6.5 heads tall; `head_space` shrinks
  heads for you. Fists `size=1.0` or less. Monsters may be exaggerated, but like an
  animal, not like a mascot: small deep-set eyes, heavy brows, real jaws and teeth.
- **Everything is made of something.** Every paint names its material:
  `M.cloth M.leather M.metal M.mail M.skin M.fur M.wood M.bone M.hide`. The shader then
  adds weave, grain, scratches, rings, shine, mud, stains and rust by itself. Bare hex
  (`M.plain`) is only for eyes, gems, glow and dark openings.
- **Dull colours.** Dyes are faded, steel is grey, brass is brown, leather is dark. One
  muted signature colour per character still has to read from afar (warrior red, ranger
  green...). Nothing neon, no bright gold trim on every edge, no thick outlines of trim.
- **Worn and repaired.** Torn hems (`torn=`, `ragged`), beaten plate (`dent=`, `cuts=`),
  notched blades (`chipped=`), patches, stitches, wraps, frayed ends, missing bits, scars.
  Left and right are not mirror copies.
- **No primitive shapes on show.** No clean balls, cones, tubes or boxes where a player can
  recognise them. Hair, fur and feathers are many thin overlapping locks, not one lump.
- **Dirt** comes free: about .30 m of mud at the feet, stains in the folds. Use `dirt=` on a
  part (0 clean face, 1.4 cape hem, 2 caked) or `Sculpt(rig, dirt=1.3)` for a filthy one.
- `paint=fn(point, colour)` blends colour between points: soot, blood on a blade, a belly
  paler than the back, sunburn. Points must be close enough together to hold it.

## Quality bar

- It must hold up in `--view head`, `face` and `turn`, and read at 25 to 80 pixels tall
  (`--view game`): one bold silhouette idea, two or three big colour areas, value contrast
  between neighbours. Check it does not turn into one dark smudge at that size.
- Look at all eight directions, from above, in every clip. Nothing floats, pokes
  through or splits; feet stay on the ground; the dead pose rests on the ground.
- Triangles: up to 16,000 for units that come in crowds, 24,000 for heroes and bosses.
  `cuts=1` makes a part four times heavier; use it on the big plates only.
