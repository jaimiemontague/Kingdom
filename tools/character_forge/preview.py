"""Contact sheet of a forged character, drawn by the game's own unit renderer and shader.

    .venv\\Scripts\\python.exe tools/character_forge/preview.py warrior                 # everything
    .venv\\Scripts\\python.exe tools/character_forge/preview.py warrior --view turn     # one view
    .venv\\Scripts\\python.exe tools/character_forge/preview.py warrior --view clip --clip attack --yaw 60

Views: turn (8 angles, large), face (upper body), head (the face itself, very close), clips (every clip as a strip),
clip (one clip, large frames), game (true in-game size and angle beside a house).
Writes PNGs to docs/screenshots/forge/<name>_<view>.png.
"""
import argparse
from math import cos, radians, sin
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from panda3d.core import loadPrcFileData  # noqa: E402

loadPrcFileData("", "window-type offscreen\ncoordinate-system y-up-left\naudio-library-name null\n"
                    "framebuffer-multisample 1\nmultisamples 8\nsync-video false\nnotify-level-display error")

import numpy as np  # noqa: E402
from direct.showbase.ShowBase import ShowBase  # noqa: E402
from panda3d.core import AntialiasAttrib, CardMaker, LVecBase3f, PerspectiveLens, PNMImage, StringStream  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from game.graphics.unit_model_asset import load_model  # noqa: E402
from game.graphics.unit_model_batch import UnitModelBatch  # noqa: E402

GRASS = (.36, .47, .25, 1)


class Studio:
    def __init__(self, w, h):
        loadPrcFileData("", f"win-size {w} {h}")
        self.base = ShowBase()
        self.base.disableMouse()
        self.base.setBackgroundColor(*GRASS)
        self.render = self.base.render
        self.render.setAntialias(AntialiasAttrib.MMultisample)
        self.size = (w, h)
        self.lens = PerspectiveLens()
        self.base.camNode.setLens(self.lens)
        self.batch = UnitModelBatch(parent=self.render)
        floor = CardMaker("floor")
        floor.setFrame(-60, 60, -60, 60)
        self.floor = self.render.attachNewNode(floor.generate())
        self.floor.setHpr(0, -90, 0)
        self.floor.setTwoSided(True)
        self.floor.setColor(*GRASS)

    def look(self, target, distance, pitch, yaw=0.0, fov=20.0):
        self.lens.setFov(fov)
        self.lens.setAspectRatio(self.size[0] / self.size[1])
        self.lens.setNearFar(.05, 400)
        p, y = radians(pitch), radians(yaw)
        x, h, z = target
        self.base.camera.setPos(x + distance * cos(p) * sin(y), h + distance * sin(p), z - distance * cos(p) * cos(y))
        self.base.camera.lookAt(x, h, z)

    def shot(self):
        self.batch.flush()
        self.base.graphicsEngine.renderFrame()
        self.base.graphicsEngine.renderFrame()
        img = PNMImage()
        self.base.win.getScreenshot(img)
        a = np.empty((img.getYSize(), img.getXSize(), 3), np.uint8)
        stream = StringStream()
        img.write(stream, "x.ppm")
        raw = stream.getData()
        a[:] = np.frombuffer(raw[-a.size:], np.uint8).reshape(a.shape)
        return Image.fromarray(a)


def put(studio, model, clip, t, x=0.0, z=0.0, yaw=0.0, scale=1.0, y=0.0, **kw):
    a, b, m = model.clip(clip).rows(t)
    r = radians(yaw)
    studio.batch.add(model.name, x, y, z, scale, cos(r), sin(r), a, b, m, **kw)


def head_centre(model, yaw):
    """Where the middle of the head really is in the first idle frame (stooped men and beasts carry it forward)."""
    bones = model.bones[model.clips["idle"].first * len(model.joints):]
    j = model.joints.index("head" if "head" in model.joints else "body")
    mine = model.vertices["vertex"][(model.vertices["skin"][:, 0] == j) & (model.vertices["skin"][:, 2] < .5)]
    x, y, z = bones[j] @ np.append(np.median(mine, axis=0), 1.0)
    r = radians(yaw)
    return x * cos(r) - z * sin(r), y, x * sin(r) + z * cos(r)


def label(img, lines):
    d = ImageDraw.Draw(img)
    for x, y, text in lines:
        d.text((x + 1, y + 1), text, fill=(0, 0, 0))
        d.text((x, y), text, fill=(255, 255, 255))
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="+")
    ap.add_argument("--view", default="all", choices=("all", "turn", "face", "head", "clips", "clip", "game", "lineup"))
    ap.add_argument("--clip", default="attack")
    ap.add_argument("--yaw", type=float, default=35.0)
    ap.add_argument("--frames", type=int, default=8)
    ap.add_argument("--out", default=str(ROOT / "docs" / "screenshots" / "forge"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    s = Studio(1600, 1000)

    def save(img, name):
        path = out / f"{name}.png"
        img.save(path)
        print("wrote", path)

    if args.view == "lineup":
        s.batch.begin()
        cols = 7
        for i, name in enumerate(args.names):
            m = load_model(name)
            put(s, m, "idle", .1, (i % cols - (cols - 1) / 2) * 1.5, -(i // cols) * 1.9, 25, m.world_scale)
        rows = (len(args.names) - 1) // cols
        s.look((0, .4, -rows * .95), 24, 34, fov=26)
        save(s.shot(), "lineup")
        return
    for name in args.names:
        m = load_model(name)
        if m is None:
            raise SystemExit(f"no usable model for {name}: run forge.py first")
        h, w = m.height, max(.62, m.radius * 2.1)
        views = ("turn", "face", "clips", "game") if args.view == "all" else (args.view,)
        if "turn" in views:
            s.batch.begin()
            step = max(w * 1.15, h * 1.04)
            for i in range(8):
                put(s, m, "idle", 0, (i % 4 - 1.5) * step, yaw=i * 45, y=-(i // 4) * step * 1.27)
            s.floor.hide()
            s.look((0, h * .53 - step * .635, 0), 24, 12, fov=np.degrees(2 * np.arctan(step * 2 / 24)))
            save(label(s.shot(), [(8 + 400 * (i % 4), 8 + 500 * (i // 4), f"yaw {i * 45}") for i in range(8)]), f"{name}_turn")
            s.floor.show()
        if "face" in views or "head" in views:
            near = .20 if "head" in views else .42
            s.floor.hide()
            sheet = Image.new("RGB", (1120, 1120))
            for i, yaw in enumerate((0, 40, 90, 180)):
                s.batch.begin()
                put(s, m, "idle", 0, yaw=yaw)
                x, y, z = head_centre(m, yaw)
                s.look((x, y - h * (.11 if near > .3 else 0), z), 8, 10, fov=np.degrees(2 * np.arctan(h * near / 8)))
                sheet.paste(s.shot().crop((300, 0, 1300, 1000)).resize((560, 560), Image.LANCZOS), ((i % 2) * 560, (i // 2) * 560))
            save(sheet, f"{name}_{'face' if near > .3 else 'head'}")
            s.floor.show()
        if "clips" in views or "clip" in views:
            one = "clip" in views
            names = [args.clip] if one else list(m.clips)
            n = args.frames
            cell = (1600 // (n if not one else (n + 1) // 2), 230 if not one else 480)
            sheet = Image.new("RGB", (1600, cell[1] * (len(names) if not one else 2)))
            notes = []
            for r, clip in enumerate(names):
                c = m.clips[clip]
                for i in range(n):
                    t = i / n if c.loop else i / (n - 1)
                    s.batch.begin()
                    put(s, m, clip, t, yaw=args.yaw)
                    down = clip == "dead"
                    face = radians(args.yaw)
                    s.look((-sin(face) * h * .3, h * .34, h * .3 * cos(face)) if down else (0, h * .52, 0), 14, 22,
                           fov=np.degrees(2 * np.arctan(max(h, w) * (1.15 if down else .92) / 14)))
                    im = s.shot()
                    want = cell[0] / cell[1]
                    cw = int(im.height * want)
                    im = im.crop(((im.width - cw) // 2, 0, (im.width + cw) // 2, im.height)).resize(cell, Image.LANCZOS)
                    x, y = (i * cell[0], r * cell[1]) if not one else ((i % ((n + 1) // 2)) * cell[0], (i // ((n + 1) // 2)) * cell[1])
                    sheet.paste(im, (x, y))
                    tag = f"{clip} {t:.2f}" + (f" ({c.seconds:.2f}s, impact {c.impact:.2f})" if i == 0 else "")
                    notes.append((x + 4, y + 4, tag))
            save(label(sheet, notes), f"{name}_{'clips' if not one else args.clip}")
        if "game" in views:
            s.batch.begin()
            k = m.world_scale
            for i, (clip, t) in enumerate((("idle", 0), ("walk", .1), ("walk", .6), ("attack", .3), ("attack", .55))):
                put(s, m, clip if clip in m.clips else "idle", t, (i - 2) * 1.2, -1.0, (20, 90, 200, 300, 0)[i], k)
            put(s, m, "idle", 0, -1.3, .6, 135, k)
            house = _building(s)
            s.look((0, .35, 0), 26, 39, fov=17)
            im = s.shot()
            sheet = Image.new("RGB", (1300, 860))
            sheet.paste(im.crop((150, 220, 1450, 760)), (0, 0))
            # The same scene at the pixel sizes the player gets at 1080p: zoomed in, normal, far.
            x = 0
            for width in (520, 420, 260):
                sheet.paste(im.resize((width, width * 5 // 8), Image.LANCZOS), (x, 548))
                x += width - 10
            house.removeNode()
            save(sheet, f"{name}_game")


def _building(s):
    """A real house with the real building shader, for scale and lighting."""
    from game.graphics import env_grade
    from game.graphics.world_model_node import prepare_world, world_model_node
    prepare_world(s.render)
    s.render.setShaderInput("u_horizonColor", LVecBase3f(*env_grade.display_horizon_rgb(*env_grade.LEGACY_SKY_RGB)))
    house = world_model_node("assets/models/buildings/house.glb", shadow=False)
    house.reparentTo(s.render)
    house.setScale(.316)
    house.setPos(.9, .07, .6)
    return house


if __name__ == "__main__":
    main()
