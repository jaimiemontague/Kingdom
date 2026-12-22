"""Look at forged models, drawn by the game's own shader, sunlight, shadows and ground.

    .venv\\Scripts\\python.exe tools/world_forge/preview.py house                  # everything
    .venv\\Scripts\\python.exe tools/world_forge/preview.py house --view turn      # one view
    .venv\\Scripts\\python.exe tools/world_forge/preview.py house --view close --yaw 40 --at 0,.6,0 --span 1.2
    .venv\\Scripts\\python.exe tools/world_forge/preview.py house inn blacksmith --view lineup

Views: turn (four sides, large), close (one spot; --at x,y,z and --span in the model's own units: metres for buildings, tiles for nature), game (true in-game angle
and size, beside characters; below it the sizes a player sees at 1080p, then at night with the windows lit),
lineup (all the named models side by side), icon (the build menu's 48 pixel picture, into assets/ui/buildings). --lit lights the windows. --battered 1 shows heavy damage.
Writes PNGs to docs/screenshots/forge/<name>_<view>.png.
"""
import argparse
import json
from math import cos, radians, sin
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "character_forge")]
MODELS = ROOT / "assets" / "models"

import numpy as np  # noqa: E402
from panda3d.core import CardMaker, LVecBase3f, Shader  # noqa: E402
from PIL import Image  # noqa: E402

import preview as characters  # noqa: E402  (the characters' studio)
from game.graphics import env_grade  # noqa: E402
from game.graphics.sun_shadow import SUNLIT_GLSL, SunMap, shadows_changed  # noqa: E402
from game.graphics.terrain_fog_shader import SHADE  # noqa: E402
from game.graphics.unit_model_asset import load_model  # noqa: E402
from game.graphics.world_model_asset import TEXTURE_DIR  # noqa: E402
from game.graphics.world_model_node import prepare_world, tile_array, world_model, world_model_node  # noqa: E402

_FLOOR = [f"""#version 330
uniform mat4 p3d_ModelViewProjectionMatrix, p3d_ModelMatrix;
in vec4 p3d_Vertex;
out vec3 at;
void main() {{ gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex; at = (p3d_ModelMatrix * p3d_Vertex).xyz; }}
""", f"""#version 330
uniform sampler2DArray ground;
uniform float worn;                 // radius of trodden earth round the model
in vec3 at;
out vec4 fragColor;
{SUNLIT_GLSL}{env_grade.SUNNY_GLSL}
void main() {{
    vec4 turf = texture(ground, vec3(at.x, at.z, 0.0) * vec3(0.25, 0.25, 1.0));
    vec4 earth = texture(ground, vec3(at.x * 0.25, at.z * 0.25, 2.0));
    float t = smoothstep(worn + 0.5, worn - 0.3, length(at.xz) + (turf.a - 0.5) * 0.8);
    vec3 col = mix(turf.rgb, earth.rgb, t);
    fragColor = vec4(ease(sunny(col * vec3(1.16, 1.20, 1.04)) * mix(SKYLIGHT * {SHADE:.3f}, vec3(1.0), sunlit(at, 1.0))), 1.0);
}}
"""]


def find(name):
    hits = [p for p in MODELS.rglob(f"{name}.glb") if "characters" not in p.parts]
    if not hits:
        raise SystemExit(f"no model called {name}: run forge.py first")
    return hits[0]


def in_game_scale(path):
    """How big the game draws this model: what its prefab says, or the usual size for scattered nature."""
    rel = path.relative_to(MODELS).as_posix()
    for prefab in sorted((ROOT / "assets" / "prefabs" / "buildings").glob("*.json")):
        for piece in json.loads(prefab.read_text(encoding="utf-8")).get("pieces", ()):
            if piece.get("model") == rel:
                return float(piece["scale"][0])
    return 1.0 if rel.startswith("environment/") else .42


class Studio(characters.Studio):
    def __init__(self, w=1600, h=1000):
        super().__init__(w, h)
        prepare_world(self.render)
        self.render.set_shader_input("u_horizonColor", LVecBase3f(*env_grade.display_horizon_rgb(*env_grade.LEGACY_SKY_RGB)))
        self.floor.remove_node()
        card = CardMaker("floor")
        card.set_frame(-60, 60, -60, 60)
        self.floor = self.render.attach_new_node(card.generate())
        self.floor.set_hpr(0, -90, 0)
        self.floor.set_two_sided(True)
        self.floor.set_shader(Shader.make(Shader.SL_GLSL, *_FLOOR))
        self.floor.set_shader_input("ground", tile_array(TEXTURE_DIR / "ground.png", "ground"))
        self.floor.set_shader_input("worn", 0.0)
        self.sun = SunMap(self.base, self.render)
        self.stage = []

    def clear(self):
        for n in self.stage:
            n.remove_node()
        self.stage = []
        self.batch.begin()

    def add(self, path, x=0.0, z=0.0, yaw=0.0, scale=None, lit=0.0, battered=0.0):
        n = world_model_node(path)
        n.reparent_to(self.render)
        n.set_pos(x, 0, z)
        n.set_hpr(-yaw, 0, 0)
        n.set_scale(scale or in_game_scale(path))
        n.set_shader_input("lampLevel", float(lit))
        n.set_shader_input("battered", float(battered))
        self.stage.append(n)
        return n

    def shot(self, x=0.0, z=0.0, radius=8.0):
        shadows_changed()
        self.sun.view(x, 0, z, radius)
        return super().shot()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="+")
    ap.add_argument("--view", default="all", choices=("all", "turn", "close", "game", "lineup", "icon"))
    ap.add_argument("--yaw", type=float, default=30.0, help="turn the model; 30 shows its front and right side")
    ap.add_argument("--pitch", type=float, default=24.0)
    ap.add_argument("--at", default="", help="x,y,z in the model's own units")
    ap.add_argument("--span", type=float, default=0.0)
    ap.add_argument("--scale", type=float, default=0.0)
    ap.add_argument("--lit", action="store_true")
    ap.add_argument("--battered", type=float, default=0.0)
    ap.add_argument("--worn", type=float, default=0.0, help="radius of bare earth round the model, in tiles")
    ap.add_argument("--out", default=str(ROOT / "docs" / "screenshots" / "forge"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    s = Studio()
    s.floor.set_shader_input("worn", args.worn)

    def save(img, name):
        path = out / f"{name}.png"
        img.save(path)
        print("wrote", path)

    if args.view == "lineup":
        x, spots = 0.0, []
        for name in args.names:
            path = find(name)
            k = args.scale or in_game_scale(path)
            v = world_model(path).vertices["vertex"] * k
            half = max(-v[:, 0].min(), v[:, 0].max())
            x += half + .12
            spots.append((path, x, k))
            x += half + .12
        for path, at, k in spots:
            s.add(path, at - x / 2, 0, args.yaw, k, args.lit, args.battered)
        s.look((0, x * .10, 0), 30, 30, fov=np.degrees(2 * np.arctan(x * .54 / 30)))
        save(s.shot(radius=x * .6), "lineup")
        return
    for name in args.names:
        path = find(name)
        k = args.scale or in_game_scale(path)
        v = world_model(path).vertices["vertex"] * k
        solid = world_model(path).vertices["surface"][:, 0] < 64
        low, high = v[solid].min(0) if solid.any() else v.min(0), v.max(0)
        tall = high[1]
        wide = max(high[1] * 1.25, 2.1 * np.abs(v[:, [0, 2]]).max())
        views = ("turn", "close", "game") if args.view == "all" else (args.view,)
        print(f"{name}: {len(world_model(path).indices) // 3} triangles, {high[0] - low[0]:.2f} x {tall:.2f} x {high[2] - low[2]:.2f} tiles, scale {k}")
        if "icon" in views:
            s.clear()
            s.add(path, yaw=22, scale=k)
            s.look((0, tall * .46, 0), 24, 27, fov=np.degrees(2 * np.arctan(max(wide * .74, tall * .66) / 24)))
            icons = ROOT / "assets" / "ui" / "buildings"
            icons.mkdir(parents=True, exist_ok=True)
            s.shot().crop((300, 0, 1300, 1000)).resize((48, 48), Image.LANCZOS).point(lambda v: min(255, int(v * 1.12))).save(icons / f"{name}.png", optimize=True)
        if "turn" in views:
            sheet = Image.new("RGB", (1600, 1500))
            for i in range(4):
                s.clear()
                s.add(path, yaw=i * 90 + 25, scale=k, lit=args.lit, battered=args.battered)
                s.look((0, tall * .44, 0), 24, 26, fov=np.degrees(2 * np.arctan(wide * .66 / 24)))
                sheet.paste(s.shot().crop((133, 0, 1467, 1000)).resize((800, 600), Image.LANCZOS).resize((800, 600)), ((i % 2) * 800, (i // 2) * 600))
            save(sheet.crop((0, 0, 1600, 1200)), f"{name}_turn")
        if "close" in views:
            s.clear()
            s.add(path, yaw=args.yaw, scale=k, lit=args.lit, battered=args.battered)
            x, y, z = (float(c) * k for c in args.at.split(",")) if args.at else (0, tall * .36, 0)
            r = radians(args.yaw)
            span = args.span * k if args.span else wide * .62
            s.look((x * cos(r) - z * sin(r), y, -(x * sin(r) + z * cos(r))), 14, args.pitch, fov=np.degrees(2 * np.arctan(span / 2 / 14)))
            save(s.shot(), f"{name}_close")
        if "game" in views:
            s.clear()
            s.add(path, yaw=0, scale=k, battered=args.battered)
            front = -high[2] - .35
            for i, who in enumerate(("warrior", "peasant", "goblin", "wizard")):
                m = load_model(who)
                characters.put(s, m, "idle", .1 * i, (i - 1.5) * .8, front - .25 * (i % 2), (20, 340, 60, 300)[i], m.world_scale)
            span = max(3.4, wide * 1.25)
            s.look((0, tall * .33, front * .30), 26, 39, fov=np.degrees(2 * np.arctan(span / 2 / 26)))
            im = s.shot()
            s.stage[0].set_shader_input("lampLevel", 1.0)
            lit = s.shot()
            sheet = Image.new("RGB", (1600, 1000 + 330))
            sheet.paste(im, (0, 0))
            x, px = 0, 1920 / 44 * span            # the usual view is about 44 tiles across
            for width, img in ((px * 1.7, im), (px, im), (px * .55, im), (px * 1.7, lit)):
                width = int(min(width, 520))
                sheet.paste(img.resize((width, width * 5 // 8), Image.LANCZOS), (x, 1003))
                x += width + 6
            save(sheet, f"{name}_game")


if __name__ == "__main__":
    main()
