"""Sculpting kit for buildings, landmarks, trees and rocks. Runs inside Blender.

Built on the characters' kit (``tools/character_forge/kit.py``): the same shapes (box, limb, tube, ball,
lathe, plate, ring, sheet, solid), the same paints and the same ``at(...)`` spaces, minus the bones.

Space: metres, Y up. +Z is the FRONT (towards the player's camera), +X is the viewer's right.
Anything flat (wall, door, window, stonework, planks) is built facing +Z in its own space:

    with b.at((2.1, 0, 0), rot=(0, 90, 0)):      # now facing +X, the right-hand side wall
        b.planks(3.2, 2.1, TIMBER)

A paint is a colour plus what it is made of: ``M.stone("#8a8475")``. The game's shader adds the grain,
cracks, rain marks, moss, rust and mud. Your job is the big and middle-sized roughness:
nothing straight, nothing evenly spaced, no two pieces alike, things missing, mended and leaning.
"""
from __future__ import annotations

import importlib.util
from math import atan2, ceil, cos, pi, sin
from pathlib import Path
import random

import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

_spec = importlib.util.spec_from_file_location("character_kit", Path(__file__).resolve().parents[1] / "character_forge" / "kit.py")
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)
Paint, rgb, mix, tint, rough, ragged, smoothstep, spline, turn, M = (
    base.Paint, base.rgb, base.mix, base.tint, base.rough, base.ragged, base.smoothstep, base.spline, base.turn, base.M)

# Same order as LAYERS in surfaces.py.
MATERIALS = ("plain", "cloth", "leather", "metal", "plaster", "straw", "wood", "bone", "stone", "clay", "slate", "rock",
             "bark", "earth", "masonry")
SPRAYS = ("ash", "oak", "birch", "pine", "spruce", "fern", "ivy", "grass", "hay", "reed", "wheat", "daisy", "poppy",
          "bluebell", "twigs", "moss")      # same order as foliage.py
LEAF, GLASS = 64, 128
for _gone in ("skin", "fur", "hide", "mail"):
    delattr(M, _gone)
for _name in (*MATERIALS, "glass"):
    setattr(M, _name, staticmethod(lambda c, _name=_name: M.of(_name, c)))
base.MATERIALS = MATERIALS

# Muted, weathered starting points. Mix your own; never pure or bright.
STONE = [M.stone(c) for c in ("#8b8576", "#7d786b", "#97907f", "#716c61", "#887d6b", "#7a7a72")]
DARK_STONE = [M.stone(c) for c in ("#5f5d57", "#6b6860", "#54534f", "#676055", "#5a5c5b")]
MORTAR = M.earth("#6f675a")
TIMBER = [M.wood(c) for c in ("#5a4330", "#4e3a2a", "#654c36", "#574535")]
OLD_TIMBER = [M.wood(c) for c in ("#6d6152", "#625647", "#776a59", "#5b5043")]
PLASTER = M.plaster("#b3a58a")
SHINGLE = [M.wood(c) for c in ("#5f4d3c", "#6b5744", "#54443a", "#745f4a", "#4c4036")]
CLAY = [M.clay(c) for c in ("#7d4c39", "#6f4334", "#875642", "#613c30", "#7b5444")]
SLATE = [M.slate(c) for c in ("#555b61", "#4a5056", "#61666a", "#50534f", "#5c5a5e")]
THATCH = [M.straw(c) for c in ("#7f7150", "#706446", "#8b7c57", "#5f563f")]
IRON = M.metal("#55585a")
BRASS = M.metal("#a08144")
ROPE = M.cloth("#8f7a55")
GLOW = M.glass("#c98f3c")
MOSS_GREEN = "#5d6a30"
GRASS_GREEN = "#596338"
IVY_GREEN = "#4e5f2b"


def _grain(material, pos, axis):
    """Material number plus which way its grain runs: up, along Z (16), along X (32), or down a slope facing X (48)."""
    if material == "glass":
        return GLASS
    k = MATERIALS.index(material or "plain")
    if material in ("wood", "straw", "bark"):
        if axis is None:
            size = np.ptp(pos, axis=0)
            axis = "xyz"[int(np.argmax(size * (1, 1.25, 1)))]
        k += {"y": 0, "z": 16, "x": 32, "s": 48}[axis]
    return k


base._grain = _grain


class _NoRig:
    names = ("root",)
    ground = 0.0


def _rootless(name):
    made = getattr(base.Sculpt, name)

    def shape(self, *args, **kw):
        return made(self, *args, **kw) if args[-1:] == ("root",) else made(self, *args, "root", **kw)
    shape.__doc__, shape.__name__ = made.__doc__, name
    return shape


class Build(base.Sculpt):
    def __init__(self, seed=1, dirt=1.0):
        super().__init__(_NoRig(), dirt)
        self.rng = random.Random(seed)
        self.cards = []
        self.fires = []

    for _shape in ("solid", "body", "limb", "tube", "ball", "box", "plate", "lathe", "ring", "sheet", "blade"):
        locals()[_shape] = _rootless(_shape)
    del _shape

    # ---- chance -------------------------------------------------------------------
    def vary(self, amount):
        return self.rng.uniform(-amount, amount)

    def pick(self, colors, vary=.10):
        """One colour from a palette, a little lighter or darker than its neighbours."""
        c = self.rng.choice(colors) if isinstance(colors, list) else colors
        return tint(c, 1 + self.vary(vary))

    # ---- timber ---------------------------------------------------------------------
    def beam(self, a, b, color, *, size=(.18, .18), bow=.02, wear=.012, face=(0, 0, 1), taper=1.0, **kw):
        """A hewn timber from ``a`` to ``b``: chamfered, bowed, never quite square. size = (across, along ``face``)."""
        a, b = Vector(a), Vector(b)
        way = b - a
        length = way.length
        way.normalize()
        front = Vector(face)
        front = front - way * front.dot(way)
        if front.length < 1e-3:
            front = Vector((1, 0, 0)) - way * way.x
        front.normalize()
        side = front.cross(way)
        n = max(2, min(7, 1 + ceil(length / .8)))
        off = [Vector((0, 0, 0)) for _ in range(n + 1)]
        swing = side * self.vary(bow) + front * self.vary(bow) * .6
        verts, faces = [], []
        for i in range(n + 1):
            t = i / n
            c = a + (b - a) * t + swing * sin(pi * t) * length + off[i]
            k = 1 + (taper - 1) * t
            w, d = (s / 2 * k * (1 + self.vary(.05)) for s in size)
            e = min(w, d) * self.rng.uniform(.16, .34)
            for x, z in ((w, d - e), (w - e, d), (-w + e, d), (-w, d - e), (-w, -d + e), (-w + e, -d), (w - e, -d), (w, -d + e)):
                verts.append(c + side * (x + self.vary(wear * .5)) + front * (z + self.vary(wear * .5)))
        for i in range(n):
            faces += [(8 * i + j, 8 * i + (j + 1) % 8, 8 * i + 8 + (j + 1) % 8, 8 * i + 8 + j) for j in range(8)]
        faces += [tuple(range(8)), tuple(range(8 * n, 8 * n + 8))]
        paints = [self.pick(color), M.wood("#80684a") if rgb(color[0] if isinstance(color, list) else color).mat == "wood" else self.pick(color)]
        self.solid(verts, faces, paints, face_colors=[0] * (len(faces) - 2) + [1, 1], **{"crease": 50, **kw})

    def log(self, a, b, r, color="#5b4a39", *, cut="#a08360", sides=9, bow=.03, **kw):
        """A round log with its bark on and pale sawn ends."""
        a, b = Vector(a), Vector(b)
        swing = Vector((self.vary(1), self.vary(1), self.vary(1))) * bow * (b - a).length
        n = max(2, ceil((b - a).length / .6))
        pts = [(tuple(a + (b - a) * i / n + swing * sin(pi * i / n)), r * (1 + self.vary(.07))) for i in range(n + 1)]
        lump = self.rng.random() * 6
        self.limb(pts, M.default("bark", rgb(color)), sides=sides, cap_color=M.wood(cut),
                  shape=lambda q, t: 1 + .07 * sin(3 * q + lump) + .05 * sin(5 * q + 2 * lump), **{"crease": 50, **kw})

    def planks(self, width, height, color, *, board=.19, thick=.045, gap=.012, across=False, uneven=.03, missing=0.0,
               holes=(), back=True, warp=.012):
        """Boards nailed up on the plane z = 0, from y = 0 up, centred on x = 0. ``across`` lays them sideways.
        holes: [(x0, y0, x1, y1)] left open. back: a dark board behind so gaps read as gaps."""
        long, wide = (width, height) if across else (height, width)
        n = max(1, round(wide / board))
        edge = [0.0]
        for _ in range(n):
            edge.append(edge[-1] + self.rng.uniform(.75, 1.25))
        edge = [e / edge[-1] * wide for e in edge]
        verts, faces, tones, paints = [], [], [], [self.pick(color, .13) for _ in range(7)]
        for i in range(n):
            if self.rng.random() < missing:
                continue
            lo, hi = edge[i] + gap / 2, edge[i + 1] - gap / 2
            spans = [(-self.rng.random() * uneven, long + self.vary(uneven))]
            for x0, y0, x1, y1 in holes:
                (h0, h1), (s0, s1) = (((x0 + width / 2, x1 + width / 2), (y0, y1)) if across else ((y0, y1), (x0 + width / 2, x1 + width / 2)))
                if hi > s0 + .01 and lo < s1 - .01:
                    spans = [p for s, e in spans for p in ((s, min(e, h0)), (max(s, h1), e)) if p[1] - p[0] > .03]
            tone, lift, skew = self.rng.randrange(7), self.rng.random() * .012, self.vary(.010)
            for s, e in spans:
                k = len(verts)
                for z in (-.004, thick):
                    for u, v in ((lo, s), (hi, s), (hi, e), (lo, e)):
                        v2 = v + self.vary(.012) * (z > 0)
                        x, y = (v2, u + skew * (v > long / 2)) if across else (u + skew * (v > long / 2), v2)
                        verts.append((x - width / 2, y, z + (lift + self.rng.random() * warp if z > 0 else 0)))
                faces += [tuple(k + j for j in f) for f in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))]
                tones += [tone] * 6
        if faces:
            self.solid(verts, faces, paints, face_colors=tones, grain=None if self._turned() else ("x" if across else "y"), edge=.35)
        if back:
            self._panel(width, height, holes, -.02, M.wood("#231b14"))

    def _turned(self):
        """True when the current space is turned far enough that 'x' and 'y' no longer mean the world's."""
        m = self._space[-1].to_3x3()
        return abs(m[0][0]) < .9 * m.col[0].length or abs(m[1][1]) < .9 * m.col[1].length

    def _panel(self, width, height, holes, z, color, cuts=0, dent=None, thick=.03, **kw):
        """A flat wall from y = 0 up with rectangular openings."""
        xs = sorted({-width / 2, width / 2, *(min(width / 2, max(-width / 2, v)) for h in holes for v in (h[0], h[2]))})
        ys = sorted({0.0, height, *(min(height, max(0.0, v)) for h in holes for v in (h[1], h[3]))})
        for x0, x1 in zip(xs, xs[1:]):
            for y0, y1 in zip(ys, ys[1:]):
                mx, my = (x0 + x1) / 2, (y0 + y1) / 2
                if x1 - x0 < 1e-4 or y1 - y0 < 1e-4 or any(h[0] < mx < h[2] and h[1] < my < h[3] for h in holes):
                    continue
                self.box((mx, my, z - thick / 2), (x1 - x0, y1 - y0, thick), color, bevel=0, cuts=cuts, dent=dent, **kw)

    # ---- walls ------------------------------------------------------------------------
    def plaster(self, width, height, color=PLASTER, *, holes=(), lump=.022, gable=0.0, fallen=0.0, lath=True, thick=.10, step=.17):
        """A daubed wall on z = 0, from y = 0 up: lumpy, bulging, never flat.

        gable: height of a triangular top above ``height``. holes: [(x0, y0, x1, y1)].
        fallen: 0..1, how much has dropped off to show the laths behind."""
        seed = self.rng.random() * 50
        top = height + gable
        nx, ny = max(2, round(width / step)), max(2, round(top / step))
        xs = np.unique(np.round(np.concatenate([np.linspace(-width / 2, width / 2, nx + 1), *[np.clip([h[0], h[2]], -width / 2, width / 2) for h in holes]]), 4))
        ys = np.unique(np.round(np.concatenate([np.linspace(0, top, ny + 1), [height], *[np.clip([h[1], h[3]], 0, top) for h in holes]]), 4))

        def roof(x):
            return height + gable * (1 - abs(x) / (width / 2)) if gable else height

        def face(x, y):
            return lump * (rough((x, y, seed), .85) + .45 * rough((x, y, seed + 9), .24))
        index, verts, faces = {}, [], []

        fixed_x, fixed_y = {-width / 2, width / 2, *(h[k] for h in holes for k in (0, 2))}, {0.0, *(h[k] for h in holes for k in (1, 3))}

        def vert(x, y, back):
            y = min(y, roof(x))
            key = (round(x, 4), round(y, 4), back)
            if key not in index:
                index[key] = len(verts)
                # Broken edges wander; the wall's own edges and openings stay put.
                dx = 0 if min(abs(x - f) for f in fixed_x) < .01 or gable and y > height - .01 else rough((x, y, seed + 40), .15) * step * .30
                dy = 0 if min(abs(y - f) for f in fixed_y) < .01 or y > height - .01 else rough((x, y, seed + 60), .15) * step * .30
                verts.append((x + dx, y + dy, -thick if back else face(x, y)))
            return index[key]
        gone = set()
        cells = [(i, j) for i in range(len(xs) - 1) for j in range(len(ys) - 1)]
        for i, j in cells:
            mx, my = (xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2
            if any(h[0] < mx < h[2] and h[1] < my < h[3] for h in holes) or ys[j] >= max(roof(xs[i]), roof(xs[i + 1])) - 1e-4:
                gone.add((i, j))
            elif fallen and rough((mx, my, seed + 21), .75) + .35 * rough((mx, my, seed + 5), .2) > 1.25 - 1.6 * fallen:
                gone.add((i, j))
        solid_cells = set(cells) - gone
        for i, j in solid_cells:
            ring = [(xs[i], ys[j]), (xs[i + 1], ys[j]), (xs[i + 1], ys[j + 1]), (xs[i], ys[j + 1])]
            for back in (False, True):
                f = list(dict.fromkeys(vert(x, y, back) for x, y in ring))
                if len(f) > 2:
                    faces.append(f if not back else f[::-1])
            for (di, dj), (p, q) in zip(((0, -1), (1, 0), (0, 1), (-1, 0)), ((0, 1), (1, 2), (2, 3), (3, 0))):
                if (i + di, j + dj) not in solid_cells:
                    f = list(dict.fromkeys([vert(*ring[p], False), vert(*ring[q], False), vert(*ring[q], True), vert(*ring[p], True)]))
                    if len(f) > 2:
                        faces.append(f)
        self.solid(verts, faces, color, crease=60)
        if fallen and lath:
            for k in range(int(top / .075)):
                y = .04 + k * .075
                half = width / 2 if y < height or not gable else width / 2 * (1 - (y - height) / gable)
                if half > .1:
                    self.box((0, y, -thick * .65), (2 * half - .06, .035, .02), self.pick(TIMBER), rot=(0, 0, self.vary(.8)), bevel=0)

    def stonework(self, width, height, colors=STONE, **kw):
        """A face of separate stones on z = 0, from y = 0 up, centred on x = 0. See ``courses`` for the rest."""
        self.courses([(-width / 2, 0), (width / 2, 0)], 0, height, colors, closed=False, **kw)

    def courses(self, path, y0, y1, colors=STONE, *, closed=True, course=.24, length=.42, depth=.10, proud=.045, gap=.02,
                batter=0.0, holes=(), skip=None, core=MORTAR, core_depth=.12, ruin=None, cap=False, jitter=.02):
        """Rough stones laid in courses along ``path`` [(x, z), ...], outside on the right-hand side when walking it
        (so counter-clockwise seen from above for a closed tower, left to right for a front wall).

        batter: how far the wall leans in per metre of height. holes: [(s0, y0, s1, y1)], s = distance along the path.
        skip(x, y, z) -> True leaves that stone out. ruin(s) -> height the wall still stands to at distance s.
        cap: put a flat lid on top (wells, plinths, broken stumps)."""
        pts = [Vector((x, 0, z)) for x, z in path]
        if closed:
            pts.append(pts[0])
        legs = [(p, q, (q - p).length) for p, q in zip(pts, pts[1:])]
        total = sum(leg[2] for leg in legs)
        mid = sum(pts[:-1], Vector()) / len(pts[:-1]) if closed else None

        def spot(s, y, out):
            s = s % total if closed else min(max(s, 0), total)
            for i, (p, q, ln) in enumerate(legs):
                if s <= ln + 1e-9 or i == len(legs) - 1:
                    way = (q - p).normalized()
                    normal = Vector((-way.z, 0, way.x))
                    c = p + way * min(s, ln)
                    if closed:      # corners: push out along the mitre so both legs meet
                        for corner, other in (((p, legs[i - 1])), (q, legs[(i + 1) % len(legs)])):
                            near = 1 - min(1.0, (c - corner).length / max(1e-6, abs(out) + 1e-6))
                            if near > 0:
                                w2 = (other[1] - other[0]).normalized()
                                n2 = Vector((-w2.z, 0, w2.x))
                                normal = (normal + (n2 - normal) * near * .5)
                                normal = normal / max(.35, normal.dot(Vector((-way.z, 0, way.x))))
                    c = c + normal * (out - batter * (y - y0))
                    return Vector((c.x, y, c.z))
                s -= ln
        corners = [0.0]
        for leg in legs:
            corners.append(corners[-1] + leg[2])
        verts, faces, tones = [], [], []
        paints = [self.pick(colors, .12) for _ in range(12)]
        rows = max(1, round((y1 - y0) / course))
        marks = [y0]
        for _ in range(rows):
            marks.append(marks[-1] + self.rng.uniform(.72, 1.28))
        marks = [y0 + (m - y0) / (marks[-1] - y0) * (y1 - y0) for m in marks]
        sharp = closed and len(path) <= 6
        for r, (lo, hi) in enumerate(zip(marks, marks[1:])):
            legs_now = list(zip(corners, corners[1:])) if len(path) <= 6 else [(0.0, total)]
            for a, b in legs_now:
                shift = (r % 2) * .5 * length
                cuts = [a]
                s = a + length * self.rng.uniform(.55, 1.0) + (shift if b - a > 1.5 * length else 0) * .6
                while s < b - length * .42:
                    cuts.append(s)
                    s += length * self.rng.uniform(.62, 1.45)
                cuts.append(b)
                for s0, s1 in zip(cuts, cuts[1:]):
                    parts = [(s0, s1)]
                    for h0, g0, h1, g1 in holes:
                        if hi > g0 + .03 and lo < g1 - .03:
                            parts = [p for u, v in parts for p in ((u, min(v, h0)), (max(u, h1), v)) if p[1] - p[0] > .05]
                    for u, v in parts:
                        c = spot((u + v) / 2, (lo + hi) / 2, 0)
                        if skip and skip(*c):
                            continue
                        if ruin and (lo + hi) / 2 > ruin((u + v) / 2) + self.vary(.10):
                            continue
                        out = self.rng.uniform(.15, 1.0) * proud
                        g = gap / 2
                        turned_a, turned_b = sharp and u == a, sharp and v == b
                        k = len(verts)
                        inset = min(.05, (hi - lo) * .22, (v - u) * .22)
                        for ring in range(3):
                            grow = (0, 0, inset)[ring]
                            o = (-depth, out * .35, out + .010)[ring]
                            for e, f in ((u, lo), (v, lo), (v, hi), (u, hi)):
                                left, low = e == u, f == lo
                                corner = (left and turned_a) or (not left and turned_b)
                                ee = e + (0 if corner else (g + grow) * (1 if left else -1))
                                if corner and ring == 2:
                                    ee = e
                                ff = f + (g * .8 + grow) * (1 if low else -1)
                                w = jitter * (.5 if ring == 2 else 1) * (0 if ring == 0 else 1)
                                verts.append(spot(ee + (0 if corner else self.vary(w)), ff + self.vary(w * .8), o + self.vary(w * .5)))
                        q = [(k + 8, k + 9, k + 10, k + 11)]
                        for ring in (0, 1):
                            q += [(k + 4 * ring + j, k + 4 * ring + (j + 1) % 4, k + 4 * ring + 4 + (j + 1) % 4, k + 4 * ring + 4 + j) for j in range(4)]
                        q.append((k + 3, k + 2, k + 1, k))
                        faces += q
                        tones += [self.rng.randrange(12)] * len(q)
        if faces:
            self.solid(verts, faces, paints, face_colors=tones, crease=32, edge=.8)
        if core is not None:
            n = len(path)
            if closed and not ruin:
                ring = [Vector((x, 0, z)) for x, z in path]
                if not holes and not skip:
                    v = []
                    for y in (y0, y1):
                        k = 1 - (batter * (y - y0) + .02) / max(.05, max((p - mid).length for p in ring))
                        v += [(mid.x + (p.x - mid.x) * k, y, mid.z + (p.z - mid.z) * k) for p in ring]
                    f = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [tuple(range(n)), tuple(range(n, 2 * n))]
                    self.solid(v, f, core)
                    return
            step = .30
            for start, (p, q, ln) in zip(corners, legs):
                way = (q - p).normalized()
                normal = Vector((-way.z, 0, way.x))
                m = Matrix.Translation(p) @ Matrix(((way.x, 0, normal.x, 0), (0, 1, 0, 0), (way.z, 0, normal.z, 0), (0, 0, 0, 1)))
                inside = [(h[0] - start - ln / 2, h[1] - y0, h[2] - start - ln / 2, h[3] - y0) for h in holes]
                with self.at(matrix=m), self.at((ln / 2, y0, -core_depth / 2 - .012)):
                    if ruin:
                        for i in range(max(1, ceil(ln / step))):
                            a, b = i * step, min(ln, (i + 1) * step)
                            top = min(y1, ruin(start + (a + b) / 2)) - y0 - .06
                            if top > .05:
                                self.box(((a + b) / 2 - ln / 2, top / 2, 0), (b - a + .01, top, core_depth), core, bevel=0, cuts=1, dent=(.02, .3))
                    else:
                        self._panel(ln, y1 - y0, inside, core_depth / 2, core, thick=core_depth)
        if cap:
            ring = [spot(c, y1, -.03) for c in corners[:-1]]
            self.solid([(p.x, y1 - .06, p.z) for p in ring] + [(p.x, y1 - .015, p.z) for p in ring],
                       [(i, (i + 1) % len(ring), len(ring) + (i + 1) % len(ring), len(ring) + i) for i in range(len(ring))]
                       + [tuple(range(len(ring))), tuple(range(len(ring), 2 * len(ring)))], core or MORTAR)

    @staticmethod
    def circle(radius, sides=16, center=(0, 0), start=0.0, squash=1.0):
        """A round path for ``courses``."""
        return [(center[0] + radius * sin(start + 2 * pi * k / sides), center[1] + radius * squash * cos(start + 2 * pi * k / sides)) for k in range(sides)]

    @staticmethod
    def rect(width, depth, center=(0, 0)):
        """A rectangular path for ``courses``, starting at the front left corner: front, right, back, left."""
        x, z, (cx, cz) = width / 2, depth / 2, center
        return [(cx - x, cz + z), (cx + x, cz + z), (cx + x, cz - z), (cx - x, cz - z)]

    def boulder(self, at, size, color=None, *, faces=9, seed=None, rot=None, sink=.12, detail=1, **kw):
        """A broken rock: a lump with flat cleft planes knocked off it. size: metres, or (x, y, z)."""
        rng = random.Random(self.rng.random() if seed is None else seed)
        color = self.pick(color or [M.rock(c) for c in ("#77736a", "#6b675e", "#827c70", "#605e58")])
        sx, sy, sz = (size,) * 3 if isinstance(size, (int, float)) else size
        cuts = []
        for _ in range(faces):
            d = Vector((rng.gauss(0, 1), rng.gauss(.15, .8), rng.gauss(0, 1))).normalized()
            cuts.append((d, rng.uniform(.52, .88)))
        rows, sides = 5 + 2 * detail, 8 + 3 * detail
        verts = [Vector((0, -1, 0))]
        for i in range(1, rows):
            t = pi * i / rows
            verts += [Vector((sin(t) * sin(a), -cos(t), sin(t) * cos(a))) for a in (2 * pi * (k + .5 * (i % 2)) / sides for k in range(sides))]
        verts.append(Vector((0, 1, 0)))
        for v in verts:
            for d, reach in cuts:
                over = v.dot(d) - reach
                if over > 0:
                    v -= d * over
        shape = [(v.x * sx / 1.5, v.y * sy / 1.5, v.z * sz / 1.5) for v in verts]
        low = min(p[1] for p in shape)
        f = [(0, 1 + (k + 1) % sides, 1 + k) for k in range(sides)]
        for i in range(rows - 2):
            a = 1 + i * sides
            f += [(a + k, a + (k + 1) % sides, a + sides + (k + 1) % sides, a + sides + k) for k in range(sides)]
        last = 1 + (rows - 2) * sides
        f += [(last + k, last + (k + 1) % sides, len(verts) - 1) for k in range(sides)]
        with self.at(at, rot or (rng.uniform(-8, 8), rng.uniform(0, 360), rng.uniform(-8, 8))):
            self.solid([(x, y - low - sink * sy, z) for x, y, z in shape], f, color,
                       **{"crease": 24, "dent": (.03 * min(sx, sy, sz), .35 * max(sx, sy, sz)), **kw})

    def slab(self, at, size, color=None, *, rot=None):
        """A worn flat stone: doorsteps, paving, lids, altar tops. ``at`` is the middle of its underside."""
        x, y, z = size
        n = 9
        outline = []
        for k in range(n):
            a = 2 * pi * k / n
            r = (abs(cos(a)) ** 5 + abs(sin(a)) ** 5) ** (-1 / 5) * self.rng.uniform(.88, 1.03)
            outline.append((x / 2 * r * cos(a), z / 2 * r * sin(a)))
        with self.at(at, rot or (self.vary(1.5), self.vary(5), self.vary(1.5))), self.at((0, y / 2, 0), rot=(-90, 0, 0)):
            self.plate(outline, y, color or self.pick(STONE), bevel=min(.03, y * .3), cuts=1, dent=(min(.014, y * .12), .3), crease=40)

    # ---- roofs ----------------------------------------------------------------------------
    def slope(self, a, b, c, d, colors=None, *, kind="shingle", size=None, thick=None, sag=.05, missing=.012, slip=.03, bed=True, seed=0.0):
        """One side of a roof, tile by tile. Seen from outside: a = eave left, b = eave right, c = ridge right, d = ridge left.

        kind: "shingle", "slate", "clay" (curved tiles), "plank" (long boards) or "thatch".
        sag: metres the middle hangs. missing: share of tiles gone. size: (width, length) of one tile."""
        if kind == "thatch":
            return self._thatch(a, b, c, d, colors or THATCH, sag, thick or .26, seed)
        colors = colors or {"shingle": SHINGLE, "slate": SLATE, "clay": CLAY, "plank": OLD_TIMBER}[kind]
        wide, long = size or {"shingle": (.19, .36), "slate": (.24, .36), "clay": (.20, .40), "plank": (.24, 9.0)}[kind]
        thick = thick or {"shingle": .028, "slate": .020, "clay": .026, "plank": .040}[kind]
        A, B, C, D = (Vector(p) for p in (a, b, c, d))
        normal = ((B - A).cross(D - A)).normalized()
        if normal.y < 0:
            normal = -normal
        run = ((D - A).length + (C - B).length) / 2
        span = (B - A).length

        def on(u, v, lift=0.0):
            low, high = A + (B - A) * u, D + (C - D) * u
            p = low + (high - low) * v
            dip = sag * (sin(pi * min(1, max(0, u))) * (.35 + .65 * v)) + sag * .35 * rough((u * span, v * run, seed), 1.1)
            return p - Vector((0, 1, 0)) * dip + normal * lift
        def width_at(v):
            return ((A + (D - A) * v) - (B + (C - B) * v)).length
        grain = "s" if abs(normal.x) > abs(normal.z) else "y"
        self._tiles(on, run, width_at, colors, kind, wide, long, thick, missing, slip, grain)
        if bed:     # rafters' boarding, seen through the gaps
            pts = [on(u, v, -.035) for v in (0, .5, 1) for u in (0, .33, .67, 1)]
            pts += [p - normal * .05 for p in pts]
            f = []
            for j in range(2):
                for i in range(3):
                    q = 4 * j + i
                    f += [(q, q + 1, q + 5, q + 4), (q + 16, q + 17, q + 13, q + 12)]
            rim = [0, 1, 2, 3, 7, 11, 10, 9, 8, 4]
            f += [(p, q, q + 12, p + 12) for p, q in zip(rim, rim[1:] + rim[:1])]
            self.solid(pts, f, M.wood("#2b221a"), grain=grain)

    def _tiles(self, on, run, width_at, colors, kind, wide, long, thick, missing, slip, grain):
        """Overlapping tiles over a surface ``on(u, v, lift)``: u along the eave, v from eave to top."""
        rows = 1 if kind == "plank" else max(2, round(run / (long * .50)))
        verts, faces, tones = [], [], []
        paints = [self.pick(colors, .14) for _ in range(12)]
        for r in range(rows):
            v0 = r / rows
            if kind == "plank":
                v0, v1 = 0.0, 1.0
            else:
                v1 = min(1.0, v0 + long / run)
            row_width = width_at(v0)
            n = max(1, round(row_width / wide))
            marks = [0.0]
            for _ in range(n + r % 2):
                marks.append(marks[-1] + self.rng.uniform(.74, 1.26))
            early = self.rng.uniform(.3, .7) * (r % 2)      # every other row starts with a cut tile
            marks = [(m - early) / (marks[-1] - (r % 2)) for m in marks]
            for u0, u1 in zip(marks, marks[1:]):
                u0, u1 = max(0.0, u0), min(1.0, u1)
                if (u1 - u0) * row_width < .04 or self.rng.random() < missing:
                    continue
                drop = (self.rng.random() ** 3) * slip + (.10 if self.rng.random() < .018 else 0)
                over = (-.05 - self.rng.random() * .03) if r == 0 else -.0
                lo = v0 + (over - drop + self.vary(.012)) / run
                skew = self.vary(.05) * (u1 - u0)
                g = .004 / max(row_width, .1)
                rise = thick * (1.9 if kind != "clay" else 1.4) + self.rng.random() * .008
                tone = self.rng.randrange(12)
                k = len(verts)
                if kind == "clay":
                    m, arch = 4, .30 * wide
                    for v, lift in ((lo, rise), (v1, .004)):
                        for j in range(m + 1):
                            q = j / m
                            bow = sin(pi * q) * arch * (1.0 if v == lo else .8)
                            verts.append(on(u0 + (u1 - u0) * (q + (.02 if v == lo else 0)), v, lift * .5 + bow))
                    for j in range(m + 1):
                        q = j / m
                        verts.append(on(u0 + (u1 - u0) * q, lo, rise * .5 + sin(pi * q) * arch - thick))
                    w = m + 1
                    faces += [(k + j, k + j + 1, k + w + j + 1, k + w + j) for j in range(m)]
                    faces += [(k + 2 * w + j, k + 2 * w + j + 1, k + j + 1, k + j) for j in range(m)]
                    tones += [tone] * (2 * m)
                    continue
                chip = self.vary(.012) / run
                for u, v, lift in ((u0 + g, lo, rise), (u1 - g, lo + chip, rise), (u1 - g + skew, v1, .006), (u0 + g + skew, v1, .006),
                                   (u0 + g, lo, rise - thick), (u1 - g, lo + chip, rise - thick), (u1 - g + skew, v1, -.02), (u0 + g + skew, v1, -.02)):
                    verts.append(on(u, v, lift))
                if kind == "plank":     # boards bend with the roof: a joint in the middle
                    for u, lift in ((u1 - g, rise), (u0 + g, rise)):
                        verts.append(on(u, .5, lift))
                    faces += [(k, k + 1, k + 8, k + 9), (k + 9, k + 8, k + 2, k + 3)]
                    tones += [tone] * 2
                else:
                    faces.append((k, k + 1, k + 2, k + 3))
                    tones.append(tone)
                faces += [(k + 4, k + 5, k + 1, k), (k + 1, k + 5, k + 6, k + 2), (k + 4, k, k + 3, k + 7)]
                tones += [tone] * 3
        self.solid(verts, faces, paints, face_colors=tones, grain=grain, edge=.4, crease=48 if kind == "clay" else 30)

    def cone(self, center, radius, height, colors=None, *, kind="slate", flare=.14, lean=(0, 0), size=None, missing=.012, slip=.03, tip=.06):
        """A round pointed roof. center: middle of its eaves. flare: how far the foot kicks out. lean: where the tip
        has wandered to (x, z metres). tip: radius left open at the top: cover it with a cap, spike or finial."""
        colors = colors or {"shingle": SHINGLE, "slate": SLATE, "clay": CLAY}[kind]
        wide, long = size or {"shingle": (.17, .34), "slate": (.20, .33), "clay": (.18, .36)}[kind]
        c = Vector(center)
        run = (radius ** 2 + height ** 2) ** .5

        def reach(v):
            return max(tip, radius * (1 - v) + tip * v + flare * max(0.0, 1 - 3.2 * v) ** 2)
        slant = Vector((height, radius, 0)).normalized()

        def on(u, v, lift=0.0):
            q = 2 * pi * u
            r = reach(v) * (1 + .012 * sin(5 * q + 2)) + lift * slant.x
            return c + Vector((sin(q) * r + lean[0] * v * v, height * v + lift * slant.y, cos(q) * r + lean[1] * v * v))
        self._tiles(on, run, lambda v: 2 * pi * reach(v), colors, kind, wide, long, .024, missing, slip, "y")
        n = 16
        pts = [on(i / n, v, -.035) for v in (0, .3, 1) for i in range(n)]
        faces = [(n * j + i, n * j + (i + 1) % n, n * j + n + (i + 1) % n, n * j + n + i) for j in range(2) for i in range(n)]
        self.solid(pts + [c], faces + [(3 * n, (i + 1) % n, i) for i in range(n)], M.wood("#2b221a"))

    def canvas(self, a, b, c, d, color="#9a8b6c", *, sag=.14, stripes=None, torn=.05, scallop=0.0, nu=10, nv=8, patch=True):
        """Tent or awning cloth between four corners (a = low left, b = low right, c = high right, d = high left, seen from outside).

        stripes: a second colour. torn: how ragged the low hem is (metres). scallop: depth of a cut hem hanging down."""
        A, B, C, D = (Vector(p) for p in (a, b, c, d))
        seed, span = self.rng.random() * 9, (B - A).length
        normal = ((B - A).cross(D - A)).normalized()
        n = max(3, round(span / .28))

        def at(u, v):
            k = v / .86 if scallop else v
            p = (D + (C - D) * u) * (1 - min(1, k)) + (A + (B - A) * u) * min(1, k)
            p = p - Vector((0, sag * sin(pi * u) ** .8 * sin(pi * min(1, k) * .8), 0)) + normal * .02 * sin(9 * u + 5 * v + seed)
            if k > 1:
                p = p + Vector((0, -(k - 1) / (.14 / .86) * scallop * (.45 + .55 * abs(sin(pi * n * u))), 0))
            return p + (A - D).normalized() * (-torn * ragged(u, 7, seed) * min(1, k) ** 6)
        paints = [M.default("cloth", rgb(color)), M.default("cloth", rgb(stripes)) if stripes else M.default("cloth", tint(rgb(color), .86))]
        old = {(self.rng.randrange(nu), self.rng.randrange(nv)) for _ in range(3)} if patch and not stripes else ()
        self.sheet(at, max(nu, 2 * n) if scallop else nu, nv, .014, paints,
                   colors=lambda u, v: int(u * n) % 2 if stripes else int((int(u * nu), int(v * nv)) in old), dirt=1.3)

    def crenels(self, path, y, *, height=.46, width=.52, gap=.40, thick=.30, colors=STONE, closed=False, broken=.12):
        """Battlements standing on a wall top at height ``y`` along ``path`` [(x, z), ...] (the middle of the parapet)."""
        pts = [Vector((x, 0, z)) for x, z in path] + ([Vector((path[0][0], 0, path[0][1]))] if closed else [])
        for p, q in zip(pts, pts[1:]):
            ln = (q - p).length
            n = max(1, round((ln + (0 if closed else gap)) / (width + gap)))
            pitch = (ln + (0 if closed else gap)) / n
            wide = pitch - gap * pitch / (width + gap)
            yaw = atan2(-(q - p).z, (q - p).x) * 180 / pi
            for i in range(n):
                c = p + (q - p).normalized() * (i * pitch + (pitch if closed else wide) / 2)
                with self.at((c.x, y, c.z), rot=(0, yaw + self.vary(1.5), 0)):
                    h, rows = 0.0, 2
                    for r in range(rows):
                        if r and self.rng.random() < broken:
                            break
                        hh = height * .84 / rows
                        cut = wide * self.rng.uniform(.38, .62)
                        for x0, x1 in ((0, cut), (cut, wide)) if r % 2 == 0 else ((0, wide),):
                            self.box((x0 + (x1 - x0) / 2 - wide / 2, h + hh / 2, self.vary(.012)), (x1 - x0 - .012, hh - .010, thick * self.rng.uniform(.94, 1.04)), self.pick(colors),
                                     bevel=.022, cuts=1, dent=(.014, .3), crease=38)
                        h += hh
                    else:
                        self.slab((0, h, 0), (wide * 1.08, height * .17, thick * 1.16), self.pick(colors))

    def _thatch(self, a, b, c, d, colors, sag, thick, seed):
        A, B, C, D = (Vector(p) for p in (a, b, c, d))
        normal = ((B - A).cross(D - A)).normalized()
        if normal.y < 0:
            normal = -normal
        run, span = ((D - A).length + (C - B).length) / 2, (B - A).length
        coats = max(2, round(run / .75))
        per = 4
        nu = max(4, round(span / .30))
        down = ((A - D) + (B - C)).normalized()

        def on(u, v, lift):
            low, high = A + (B - A) * u, D + (C - D) * u
            p = low + (high - low) * v
            dip = sag * sin(pi * min(1, max(0, u))) * (.35 + .65 * v)
            lift += .055 * rough((u * span, v * run, seed), .55) + .03 * rough((u * span, v * run, seed + 4), .20)
            return p - Vector((0, 1, 0)) * dip + normal * lift
        verts, faces = [], []
        paints = [self.pick(colors, .06) for _ in range(4)]
        for k in range(coats):
            v0, v1 = k / coats, min(1.0, (k + 1.35) / coats)
            prof = [(v0 + .035 / run, thick * .35), (v0 - .05 / run, thick * .75), (v0 + .05 / run, thick * 1.04)] \
                + [(v0 + (v1 - v0) * j / per, thick * (1.04 - .42 * j / per)) for j in range(1, per + 1)]
            base_ = len(verts)
            for j, (v, lift) in enumerate(prof):
                for i in range(nu + 1):
                    u = i / nu
                    bite = (.09 * ragged(u + k * .37, max(3, int(span * 1.3)), seed + k) / run) if j < 3 else 0
                    verts.append(on(u, v + bite, lift))
            w = nu + 1
            for j in range(len(prof) - 1):
                for i in range(nu):
                    faces.append((base_ + j * w + i, base_ + j * w + i + 1, base_ + (j + 1) * w + i + 1, base_ + (j + 1) * w + i))
            for i in (0, nu):      # verge ends
                faces.append([base_ + j * w + i for j in range(len(prof))])
            face = down * .75 + normal * .5
            for i in range(int(span / .16)):
                u = (i + self.rng.random()) / (span / .16)
                at = on(min(1, max(0, u)), v0 + .02, thick * self.rng.uniform(.55, .92))
                self.card("moss", at, down + normal * self.rng.uniform(-.1, .35) + (B - A).normalized() * self.vary(.25),
                          self.rng.uniform(.26, .42), self.rng.uniform(.16, .34), mix(tint(self.pick(colors, .14), 1.35), "#8a8371", .3), face=normal, normal=face + normal, sway=.12, reach=0)
        x_facing = abs(normal.x) > abs(normal.z)

        def weathered(p, c):        # new straw here, rotten there, darker towards each lip
            t = min(1.0, max(0.0, .5 + .7 * rough(p, .8, seed)))
            return mix(mix(paints[0], paints[1], t), paints[2], min(1.0, max(0.0, .6 * rough(p, .35, seed + 7))))
        self.solid(verts, faces, paints[0], paint=weathered, grain="s" if x_facing else "y", crease=70)
        under = [on(u, v, -.02) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
        self.solid(under + [p - normal * .05 for p in under], [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)],
                   M.wood("#2b221a"), grain="s" if x_facing else "y")

    def ridge(self, a, b, colors=None, *, kind="shingle", size=.17, sag=.05):
        """The capping along the top of a roof from ``a`` to ``b``."""
        A, B = Vector(a), Vector(b)
        way = (B - A).normalized()
        side = way.cross(Vector((0, 1, 0))).normalized()
        length = (B - A).length

        def at(t, lift=0.0, out=0.0):
            return A + (B - A) * t - Vector((0, sag * sin(pi * t), 0)) + Vector((0, lift, 0)) + side * out
        if kind == "thatch":
            colors = colors or THATCH
            pts = [(tuple(at(i / 8, .10)), size * 1.5 * (1 + self.vary(.10))) for i in range(9)]
            self.limb(pts, self.pick(colors), sides=9, dent=(.03, .3), crease=80)
            for i in range(int(length / .45)):
                t = (i + .5) / int(length / .45)
                for s in (1, -1):
                    self.beam(at(t, .33, 0), at(t + s * .02, -.10, s * .42), TIMBER, size=(.03, .03))
            for i in range(int(length / .12)):
                s = self.rng.choice((-1, 1))
                self.card("moss", at(self.rng.random(), .14, s * .16), side * s + Vector((0, -.8, 0)), .3, .24, mix(tint(self.pick(colors), 1.35), "#8a8371", .3),
                          face=side * s + Vector((0, 1, 0)), normal=side * s + Vector((0, 1.4, 0)), sway=.1, reach=0)
            return
        colors = colors or {"shingle": SHINGLE, "slate": SLATE, "clay": CLAY, "plank": OLD_TIMBER}[kind]
        n = max(2, round(length / (.34 if kind != "plank" else 1.4)))
        for i in range(n):
            t0, t1 = i / n - .012, (i + 1) / n + .05 / length
            r = size * (1 + self.vary(.08))
            lift = .02 + self.rng.random() * .015
            if kind == "clay":
                ring = [(cos(q) * r, sin(q) * r * .8) for q in np.linspace(-.15, pi + .15, 7)]
            else:
                ring = [(r, -r * .75), (r * .10, r * .12), (-r * .10, r * .12), (-r, -r * .75)]
            m = len(ring)
            v = []
            for t, k in ((t0, 1.0), (t1, .90)):
                v += [at(t, y * k + lift, x * k) for x, y in ring] + [at(t, y * k + lift - .035, x * k * .86) for x, y in ring]
            f = [(j, j + 1, 2 * m + j + 1, 2 * m + j) for j in range(m - 1)] + [(m + j + 1, m + j, 3 * m + j, 3 * m + j + 1) for j in range(m - 1)]
            for q in (0, 2 * m):
                f += [(q + j, q + m + j, q + m + j + 1, q + j + 1) for j in range(m - 1)]
            f += [(0, 2 * m, 3 * m, m), (m - 1, 2 * m - 1, 4 * m - 1, 3 * m - 1)]
            self.solid(v, f, self.pick(colors, .14), crease=45)

    # ---- openings -------------------------------------------------------------------------
    def door(self, at, width, height, color=None, *, yaw=0, frame=None, iron=IRON, arch=0.0, step=STONE, ajar=0.0, straps=2, boards=5):
        """A plank door standing on the ground at ``at``, its face just proud of a wall on z = 0. arch: rise of the curved top."""
        color, frame = color or TIMBER, frame or OLD_TIMBER
        w, h = width / 2, height

        def top(x):
            return h - arch * (abs(x) / w) ** 2.2 if arch else h
        with self.at(at, rot=(0, yaw, 0)):
            self.plate([(-w, 0), (w, 0)] + [(x, top(x)) for x in np.linspace(w, -w, 9)], .05, M.wood("#15110d"), at=(0, 0, -.01), bevel=0)
            with self.at((-w, 0, .045), rot=(0, -ajar, 0)), self.at((w, 0, 0)):
                marks = [-w + 2 * w * i / boards for i in range(boards + 1)]
                marks = [m + (self.vary(.018) if 0 < i < boards else 0) for i, m in enumerate(marks)]
                for x0, x1 in zip(marks, marks[1:]):
                    self.plate([(x0 + .005, .02 + self.rng.random() * .02), (x1 - .005, .02 + self.rng.random() * .02), (x1 - .005, top(x1) - .02), (x0 + .005, top(x0) - .02)],
                               .05, self.pick(color, .13), at=(0, 0, self.rng.random() * .010), bevel=.005, grain="y" if not self._turned() else None)
                for i in range(straps):
                    y = h * (.22 + .52 * i / max(1, straps - 1))
                    self.box((-.05 * width, y, .036), (width * .84, .055, .016), iron, rot=(0, 0, self.vary(1.5)), bevel=.004)
                    for j in range(4):
                        self.ball((-w * .82 + j * width * .24, y, .046), .017, iron, sides=6, rows=4)
                self.ring((w * .66, h * .47, .055), .045, .009, iron, rot=(90, 0, 0), sides=10, tube=5)
            post = .13
            if arch:
                pts = [(x, top(x)) for x in np.linspace(-w, w, 9)]
                for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                    self.beam((x0, y0 + .05, .04), (x1, y1 + .05, .04), frame, size=(.13, .14), bow=0)
            else:
                self.beam((-w - .20, h + .07, .045), (w + .20, h + .07 + self.vary(.02), .045), frame, size=(.17, .16))
            for s in (-1, 1):
                self.beam((s * (w + post / 2), 0, .04), (s * (w + post / 2) + self.vary(.012), top(w) + .03, .04), frame, size=(post, .15))
            if step:
                self.slab((0, 0, .27), (width * 1.4, .12, .46), self.pick(step))

    def window(self, at, width, height, *, yaw=0, frame=None, panes=(2, 3), shutters=None, sill=True, lit=True, arch=0.0, glass=None, depth=.05):
        """A leaded window centred on ``at`` in a wall on z = 0. lit windows glow when somebody is home.
        shutters: a palette; one of them usually hangs crooked."""
        frame = frame or OLD_TIMBER
        w, h = width / 2, height / 2
        glass = glass or (GLOW if lit else M.plain("#20262a"))

        def top(x):
            return h - arch * (abs(x) / w) ** 2.2 if arch else h
        with self.at(at, rot=(0, yaw, 0)):
            self.plate([(-w, -h), (w, -h)] + [(x, top(x)) for x in np.linspace(w, -w, 9 if arch else 2)], .03, M.wood("#15110d"), at=(0, 0, -.022), bevel=0)
            nx, ny = panes
            for i in range(nx):
                for j in range(ny):
                    x0, x1 = -w + width * i / nx, -w + width * (i + 1) / nx
                    y0, y1 = -h + height * j / ny, -h + height * (j + 1) / ny
                    yy = [min(y1, top(x)) for x in (x1, x0)]
                    if min(yy) - y0 < .02:
                        continue
                    tilt = [self.vary(.006) for _ in range(4)]
                    v = [(x0, y0, .016 + tilt[0]), (x1, y0, .016 + tilt[1]), (x1, yy[0], .016 + tilt[2]), (x0, yy[1], .016 + tilt[3])]
                    v += [(x, y, z - .02) for x, y, z in v]
                    self.solid(v, [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], glass, ao=.25)
            lead = M.metal("#3f4244")
            for i in range(1, nx):
                x = -w + width * i / nx
                self.box((x, (top(x) - h) / 2, .026), (.018, h + top(x), .018), lead, bevel=0)
            for j in range(1, ny):
                self.box((0, -h + height * j / ny, .026), (width, .018, .018), lead, bevel=0)
            t = max(.055, min(.11, width * .13))
            if arch:
                pts = [(x, top(x)) for x in np.linspace(-w, w, 7)]
                for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                    self.beam((x0, y0 + t * .3, depth), (x1, y1 + t * .3, depth), frame, size=(t, .10), bow=0)
            else:
                self.beam((-w - t, h + t / 2, depth), (w + t, h + t / 2 + self.vary(.012), depth), frame, size=(t, .11))
            for s in (-1, 1):
                self.beam((s * (w + t / 2), -h, depth), (s * (w + t / 2), top(w) + t * .2, depth), frame, size=(t, .10))
            self.beam((-w - t * 1.4, -h - t / 2, depth + .02), (w + t * 1.4, -h - t / 2 + self.vary(.01), depth + .02), frame, size=(t, .15 if sill else .10))
            if shutters:
                bad = self.rng.choice((-1, 1, 0))
                for s in (-1, 1):
                    swing = self.rng.uniform(4, 24)
                    with self.at((s * (w + t), -h, depth + .02), rot=(0, -s * swing, (s * self.rng.uniform(3, 7)) if s == bad else 0)), self.at((s * w * .52, 0, 0)):
                        self.planks(w * 1.02, height + .02, shutters, board=.10, thick=.03, back=False, uneven=.02)
                        for y in (.2, .8):
                            self.box((0, height * y, .042), (w * .96, .055, .022), self.pick(shutters), bevel=.004)

    def lantern(self, at, size=.22, *, hang=.0, iron=IRON):
        """An iron lantern whose light is on when somebody is home. hang: length of chain above it."""
        with self.at(at, scale=size / .22):
            self.box((0, 0, 0), (.11, .15, .11), GLOW, bevel=.01, ao=.2)
            for x in (-1, 1):
                for z in (-1, 1):
                    self.box((x * .062, 0, z * .062), (.016, .18, .016), iron, bevel=0)
            self.box((0, -.095, 0), (.16, .022, .16), iron, bevel=.004)
            self.body([(.088, .095, .095), (.12, .06, .06), (.155, .012, .012)], iron, sides=4)
            self.ring((0, .185, 0), .028, .006, iron, rot=(90, 0, 0), sides=8, tube=4)
            if hang:
                self.tube([(0, .20, 0), (0, .20 + hang, 0)], .008, iron, sides=4, per=1)

    def chimney(self, at, width, depth, height, colors=STONE, *, lean=0.0, pots=1, course=.17):
        """A stack of rough stone, wider at its cap, with clay pots."""
        with self.at(at, rot=(0, 0, lean)):
            self.courses(self.rect(width, depth), 0, height, colors, course=course, length=.27, proud=.035, batter=.02)
            self.courses(self.rect(width + .14, depth + .14), height - .02, height + .13, colors, course=.15, length=.30, proud=.02)
            self.box((0, height + .13, 0), (width * .8, .03, depth * .8), M.plain("#17140f"), bevel=0)
            for i in range(pots):
                x = (i - (pots - 1) / 2) * .24
                self.lathe([(.085, 0), (.095, .05), (.075, .10), (.08, .26), (.10, .29), (.085, .30)], self.pick(CLAY), center=(x, height + .13, self.vary(.03)),
                           rot=(self.vary(4), 0, self.vary(4)), sides=9, cap_color=M.plain("#14110d"))

    # ---- things lying about ----------------------------------------------------------------
    def barrel(self, at, r=.24, h=.62, color=None, *, rot=(0, 0, 0), open_top=None):
        """Staves and hoops. open_top: paint of what is inside (water, apples, ale)."""
        color = color or OLD_TIMBER
        with self.at(at, rot):
            n = 11
            paints = [self.pick(color, .12) for _ in range(4)]
            verts, faces, tones = [], [], []
            rows = [(0, .82), (.25, .97), (.5, 1.0), (.75, .97), (1, .82)]
            for k in range(n):
                a0, a1 = 2 * pi * (k + .03) / n, 2 * pi * (k + .97) / n
                b0, out = len(verts), 1 + self.vary(.02)
                for y, f in rows:
                    for a in (a0, a1):
                        verts.append((r * f * out * sin(a), h * y + (self.vary(.008) if y in (0, 1) else 0), r * f * out * cos(a)))
                    for a in (a1, a0):
                        verts.append((r * f * .88 * sin(a), h * y, r * f * .88 * cos(a)))
                for j in range(len(rows) - 1):
                    faces += [(b0 + 4 * j + q, b0 + 4 * j + (q + 1) % 4, b0 + 4 * j + 4 + (q + 1) % 4, b0 + 4 * j + 4 + q) for q in range(4)]
                faces += [(b0, b0 + 1, b0 + 2, b0 + 3), tuple(b0 + 4 * len(rows) - 4 + q for q in range(4))]
                tones += [k % 4] * (4 * (len(rows) - 1) + 2)
            self.solid(verts, faces, paints, face_colors=tones, crease=30)
            for y, f in ((.10, .905), (.30, .99), (.72, .985), (.90, .895)):
                self.ring((0, h * y, 0), r * f, .010, IRON, height=.045, sides=14, tube=4)
            lid = open_top or self.pick(color)
            self.lathe([(r * .80, h * .86), (r * .80, h * (.90 if open_top else .94))], lid, sides=11)
            self.lathe([(r * .80, h * .02), (r * .80, h * .06)], self.pick(color), sides=11)

    def crate(self, at, size=(.5, .42, .5), color=None, *, rot=(0, 0, 0)):
        color = color or OLD_TIMBER
        x, y, z = size
        with self.at(at, rot):
            self.box((0, y / 2, 0), (x * .94, y * .94, z * .94), M.wood("#2a2119"), bevel=0)
            for w, d, a in ((x, z, 0), (z, x, 90), (x, z, 180), (z, x, 270)):
                with self.at(rot=(0, a, 0)), self.at((0, .01, d / 2 - .02)):
                    self.planks(w - .02, y - .02, color, board=y / 3, thick=.02, across=True, back=False, uneven=.006)
                    for s in (-1, 1):
                        self.box((s * (w / 2 - .035), y / 2, .03), (.06, y, .022), self.pick(color), bevel=.004)
            with self.at((0, y - .01, z / 2), rot=(-90, 0, 0)):
                self.planks(x, z, color, board=z / 4, thick=.02, across=True, back=False, uneven=.008)

    def sack(self, at, size=.42, color="#85765a", *, rot=(0, 0, 0), tied=True):
        """A full sack that slumps on the ground."""
        s = size
        with self.at(at, rot):
            self.body([(0, .30 * s, .24 * s), (.10 * s, .46 * s, .36 * s), (.40 * s, .47 * s, .36 * s), (.72 * s, .36 * s, .27 * s), (.90 * s, .13 * s, .11 * s),
                       (1.0 * s, .09 * s, .08 * s), (1.12 * s, .17 * s, .13 * s)], M.default("cloth", rgb(color)), sides=11, dent=(.035 * s, .30 * s), crease=75,
                      shape=lambda a, t: 1 + .05 * sin(4 * a + 3 * t))
            if tied:
                self.ring((0, .98 * s, 0), (.10 * s, .09 * s), .018 * s, ROPE, sides=9, tube=4)

    def ladder(self, a, b, width=.42, color=None, rungs=None):
        """Leans from ``a`` (foot) to ``b`` (top)."""
        A, B = Vector(a), Vector(b)
        side = (B - A).cross(Vector((0, 1, 0)))
        side = side.normalized() if side.length > 1e-3 else Vector((1, 0, 0))
        color = color or OLD_TIMBER
        for s in (-1, 1):
            self.beam(A + side * s * width / 2, B + side * s * width / 2 * .9, color, size=(.055, .055))
        n = rungs or max(3, int((B - A).length / .30))
        for i in range(n):
            c = A + (B - A) * (i + .6) / n
            self.beam(c - side * (width / 2 + .04), c + side * (width / 2 + .04) + Vector((0, self.vary(.025), 0)), color, size=(.04, .04))

    def wheel(self, at, r=.42, color=None, *, rot=(0, 0, 0), spokes=8, broken=0):
        """A cart wheel standing in the XY plane of its space."""
        color = color or OLD_TIMBER
        with self.at(at, rot):
            self.ring((0, 0, 0), r, .035, self.pick(color), rot=(90, 0, 0), sides=18, tube=4, height=.07)
            self.ring((0, 0, 0), r + .03, .008, IRON, rot=(90, 0, 0), sides=18, tube=4, height=.075)
            self.lathe([(.05, -.08), (.075, -.03), (.075, .05), (.045, .10)], self.pick(color), rot=(90, 0, 0), sides=9)
            for k in range(broken, spokes):
                a = 2 * pi * k / spokes + self.vary(.05)
                self.beam((.05 * cos(a), .05 * sin(a), 0), (r * cos(a), r * sin(a), 0), color, size=(.045, .035), bow=0)

    def firewood(self, at, width=1.2, height=.7, length=.45, *, rot=(0, 0, 0)):
        """A stack of split logs, ends to the front."""
        with self.at(at, rot):
            y, r = .07, .075
            row = 0
            while y < height:
                n = int(width / (2 * r)) - row % 2
                for i in range(n):
                    if y > height - .16 and self.rng.random() < .35:
                        continue
                    x = (i - (n - 1) / 2) * 2 * r + self.vary(.012)
                    q = r * self.rng.uniform(.80, 1.08)
                    self.log((x, y + self.vary(.01), -length / 2 + self.vary(.04)), (x, y, length / 2 + self.vary(.05)), q, self.rng.choice(("#5b4a39", "#665442", "#50422f")), sides=6, bow=0)
                y += r * 1.75
                row += 1

    def fence(self, path, height=.85, color=None, *, rails=2, every=1.1, broken=.08):
        """Posts and split rails along [(x, z), ...]."""
        color = color or OLD_TIMBER
        for (x0, z0), (x1, z1) in zip(path, path[1:]):
            a, b = Vector((x0, 0, z0)), Vector((x1, 0, z1))
            n = max(1, round((b - a).length / every))
            posts = [a + (b - a) * i / n for i in range(n + 1)]
            for p in posts:
                self.beam(p - Vector((0, .1, 0)), p + Vector((self.vary(.06), height * self.rng.uniform(.92, 1.12), self.vary(.06))), color, size=(.10, .10))
            for p, q in zip(posts, posts[1:]):
                for r in range(rails):
                    y = height * (.42 + .42 * r / max(1, rails - 1))
                    if self.rng.random() < broken:
                        q2, y2 = p + (q - p) * .75, .06
                    else:
                        q2, y2 = q, y + self.vary(.05)
                    way = (q2 - p).normalized() * .10
                    self.beam(p - way + Vector((0, y + self.vary(.04), 0)), q2 + way + Vector((0, y2, 0)), color, size=(.085, .05))

    def banner(self, at, width, length, color, *, yaw=0, trim=None, torn=.25, blow=.10, pole=True):
        """Weathered cloth hanging from a short cross pole at ``at``."""
        color = M.default("cloth", rgb(color))
        seed = self.rng.random() * 9
        with self.at(at, rot=(0, yaw, 0)):
            def hang(u, v):
                hem = length * (1 - torn * ragged(u, 6, seed))
                x = (u - .5) * width * (1 - .05 * v)
                return x, -v * hem, blow * v * sin(2.2 * pi * u + seed) * .5 + .05 * v * sin(5 * v + seed)
            self.sheet(hang, 8, 7, .012, [color, M.default("cloth", rgb(trim)) if trim else color], colors=lambda u, v: int(bool(trim) and (u < .13 or u > .87)), dirt=1.3)
            if pole:
                self.beam((-width / 2 - .10, .015, 0), (width / 2 + .10, .015 + self.vary(.02), 0), TIMBER, size=(.05, .05))

    # ---- things that grow -----------------------------------------------------------------
    def card(self, spray, at, up, width, height, color, *, face=None, normal=None, sway=1.0, shelter=0.0, curl=0.0, reach=.45, dirt=1.0):
        """One painted spray, growing from ``at`` along ``up``. face: the way its flat side looks (default: any).

        normal: the direction its light comes from; for a tree crown give the direction out of the crown.
        curl: how far the tip bends over (metres). shelter: 0 open sky .. 1 deep inside."""
        at, up = Vector(at), Vector(up).normalized()
        face = Vector(face) if face is not None else Vector((self.vary(1), self.vary(.4), self.vary(1)))
        side = up.cross(face)
        if side.length < 1e-3:
            side = up.cross(Vector((1, 0, .3)))
        side.normalize()
        face = side.cross(up).normalized()
        k = SPRAYS.index(spray)
        col, row = k % 4, k // 4
        m = self._space[-1]
        rows = 3 if curl else 2
        pos, uv, swing = [], [], []
        for j in range(rows):
            t = j / (rows - 1)
            for s in (-1, 1):
                p = at + up * height * t + side * s * width / 2 - face * curl * t * t - Vector((0, abs(curl) * .5 * t * t, 0))
                pos.append((m @ p)[:])
                uv.append(((col + .5 + s * .494) / 4, 1 - (row + 1 - (.004 + .990 * t)) / 4))
                swing.append(sway * t)
        n = (m.to_3x3() @ (Vector(normal) if normal is not None else (up * .8 + Vector((0, .6, 0)) + face * .2))).normalized()
        self.cards.append(dict(pos=pos, uv=uv, sway=swing, normal=n[:], color=rgb(color), shelter=shelter, reach=reach, dirt=dirt,
                               tris=[q for j in range(rows - 1) for q in ((2 * j, 2 * j + 1, 2 * j + 3), (2 * j, 2 * j + 3, 2 * j + 2))]))

    def tuft(self, at, size=.4, color=GRASS_GREEN, *, spray="grass", n=3, lean=.25, wide=1.1, **kw):
        """A clump of grass, reed or flowers: a few crossed cards."""
        spin = self.rng.random() * pi
        for i in range(n):
            a = spin + pi * i / n + self.vary(.2)
            face = Vector((cos(a), 0, sin(a)))
            tip = Vector((self.vary(lean), 1, self.vary(lean)))
            s = size * self.rng.uniform(.8, 1.2)
            self.card(spray, Vector(at) + face * self.vary(.06 * size), tip, s * wide, s, tint(rgb(color), 1 + self.vary(.12)), face=face,
                      normal=Vector((0, 1, 0)) + face * .25, **{"sway": .6, **kw})

    def tufts(self, path, count, size=.32, color=GRASS_GREEN, *, spread=.12, spray="grass"):
        """Grass growing up against something, along [(x, z), ...]."""
        legs = [(Vector((*p, 0)), Vector((*q, 0))) for p, q in zip(path, path[1:])]
        for _ in range(count):
            p, q = self.rng.choices(legs, [(b - a).length for a, b in legs])[0]
            c = p + (q - p) * self.rng.random()
            self.tuft((c.x + self.vary(spread), -.02, c.y + self.vary(spread)), size * self.rng.uniform(.6, 1.25), color, spray=spray, n=2)

    def ivy(self, at, width, height, *, yaw=0, color=IVY_GREEN, thick=1.0):
        """Ivy climbing a wall on z = 0 from ``at``: dense at the foot, reaching fingers above."""
        with self.at(at, rot=(0, yaw, 0)):
            for _ in range(int(26 * width * height * thick)):
                t = self.rng.random() ** 1.5
                x = self.vary(width / 2) * (1 - .55 * t)
                s = self.rng.uniform(.34, .60) * (1 - .3 * t)
                self.card("ivy", (x, t * height - s * .3, self.rng.uniform(.03, .10)), (self.vary(.6), 1, self.rng.uniform(0, .2)), s, s, tint(rgb(color), self.rng.uniform(.75, 1.2)),
                          face=(self.vary(.3), .15, 1), normal=(self.vary(.4), .45, 1), sway=.15, shelter=.15)

    def trunk(self, points, color="#5d4c3a", *, roots=5, flare=1.5, sides=11, cut=None, **kw):
        """A tree trunk through [((x, y, z), radius), ...] with roots gripping the ground. Returns nothing; see ``bough``."""
        color = M.default("bark", rgb(color))
        path = [(*p, r) for p, r in points]
        spin = self.rng.random() * 6
        (x, y, z), r0 = points[0]

        def fluted(a, t):
            low = max(0.0, 1 - t * 4.5)
            return 1 + .10 * sin(3 * a + spin) + .06 * sin(5 * a + 2 * spin + 4 * t) + low ** 1.6 * (flare - 1) * (.55 + .45 * cos(roots * a + spin))
        self.limb([(tuple(p[:3]), float(max(.01, p[3]))) for p in spline(path, 4)], color, sides=sides, shape=fluted, dent=(r0 * .10, r0 * 1.4),
                  cap_color=cut, **{"crease": 60, "grain": "y", **kw})
        for k in range(roots):
            a = (2 * pi * k - spin) / roots + self.vary(.15)
            out = r0 * self.rng.uniform(2.0, 3.4)
            c, s = sin(a), cos(a)
            self.tube([(x + c * r0 * .7, y + r0 * .9, z + s * r0 * .7), (x + c * r0 * 1.35, y + r0 * .28, z + s * r0 * 1.35), (x + c * out, y - r0 * .25, z + s * out)],
                      [r0 * .34, r0 * .30, r0 * .10], color, sides=6, per=2, crease=70)

    def bough(self, start, way, length, r, color="#5d4c3a", *, bend=.35, forks=2, depth=2, rise=.12, tips=None, sides=6):
        """A crooked branch that forks ``depth`` times. Returns the points where its twigs end: hang leaves there."""
        tips = [] if tips is None else tips
        p, d = Vector(start), Vector(way).normalized()
        n, pts = 4, [(*start, r)]
        stops = []
        for i in range(n):
            d = (d + Vector((self.vary(bend), self.vary(bend) * .7 + rise, self.vary(bend)))).normalized()
            p = p + d * length / n
            pts.append((*p, r * (1 - .62 * (i + 1) / n)))
            stops.append((p.copy(), d.copy(), pts[-1][3]))
        self.limb([(tuple(q[:3]), float(max(.006, q[3]))) for q in spline(pts, 2)], M.default("bark", rgb(color)), sides=sides, crease=80)
        if depth <= 0:
            tips += [stops[-1][0], stops[-3][0]]
            return tips
        tips.append(stops[-1][0])
        for k in range(forks):
            at, along, thick = stops[min(n - 1, 1 + k + (forks < 3))]
            turned = (along + Vector((self.vary(1), self.vary(.5) + .15, self.vary(1)))).normalized()
            self.bough(at, turned, length * self.rng.uniform(.55, .78), thick * .8, color, bend=bend, forks=forks, depth=depth - 1, rise=rise, tips=tips, sides=max(4, sides - 1))
        return tips

    def leaves(self, tips, spray, size, color, per=3, *, center=None, colors=None, spread=.35, droop=0.0, sway=1.0, deep=.55):
        """Sprays of leaves at the ends of branches (``bough`` gives you the ends), lit from outside the crown."""
        pts = [Vector(t) for t in tips]
        mid = Vector(center) if center is not None else sum(pts, Vector()) / len(pts)
        reach = max((p - mid).length for p in pts) or 1.0
        for p in pts:
            for _ in range(per):
                out = p - mid
                d = (out.normalized() if out.length > 1e-3 else Vector((0, 1, 0)))
                at = p + Vector((self.vary(spread), self.vary(spread) * .8, self.vary(spread)))
                up = d * .5 + Vector((self.vary(1), self.vary(.7) + .25 - droop, self.vary(1)))
                s = size * self.rng.uniform(.70, 1.25)
                inside = 1 - min(1.0, (at - mid).length / reach)
                paint = self.rng.choice(colors) if colors else color
                self.card(spray, at - up.normalized() * s * .35, up, s, s, tint(rgb(paint), self.rng.uniform(.80, 1.20)), normal=d + Vector((0, .35, 0)),
                          face=self._outward(d),
                          shelter=min(.85, deep * inside * 1.3 + .30 * max(0.0, -d.y)), sway=sway, curl=s * .12 if self.rng.random() < .3 else 0)

    def _outward(self, d):
        """Turn a spray's flat side out of the crown and towards the sky, where players look from: few are seen edge-on."""
        return d * .8 + Vector((self.vary(.45), .75 + self.vary(.3), self.vary(.45) + .25))

    def crown(self, center, radii, spray, size, color, count, *, limbs=(), hollow=.45, droop=0.0, flat=1.0, colors=None, sway=1.0):
        """A mass of leaf sprays filling an ellipsoid: lit on its skin, dark within.

        limbs: points that sprays grow away from (the ends of your branches); without any they grow from the middle."""
        c, r = Vector(center), Vector(radii)
        for i in range(count):
            d = Vector((self.rng.gauss(0, 1), self.rng.gauss(0, 1) * flat, self.rng.gauss(0, 1))).normalized()
            depth = hollow + (1 - hollow) * self.rng.random() ** .6
            p = c + Vector((d.x * r.x, d.y * r.y, d.z * r.z)) * depth
            root = min((Vector(q) for q in limbs), key=lambda q: (q - p).length) if limbs else c
            out = (p - root).normalized() if (p - root).length > 1e-3 else d
            up = out + d * .6 + Vector((self.vary(.5), self.vary(.4) - droop, self.vary(.5)))
            s = size * self.rng.uniform(.75, 1.25)
            normal = Vector((d.x / r.x, d.y / r.y, d.z / r.z)).normalized() + Vector((0, .25, 0))
            paint = self.rng.choice(colors) if colors else color
            self.card(spray, p - up.normalized() * s * .45, up, s, s, tint(rgb(paint), self.rng.uniform(.80, 1.18)), normal=normal, face=self._outward(d),
                      shelter=.75 * (1 - depth) / (1 - hollow + 1e-6) + .25 * max(0.0, -d.y), sway=sway)

    def fire(self, at, kind="campfire"):
        """Where the game should light a live flame. kind: "campfire" or "basket"."""
        self.fires.append(((self._space[-1] @ Vector(at))[:], kind))

    # ---- baking ----------------------------------------------------------------------------
    def finish(self, scale=1.0, ao_rays=28, ao_reach=.85, ao_strength=.72, ground=True, lamp_reach=.62):
        """Merge every part, bake contact shade and the glow round lit windows. Returns the export arrays.

        scale: sculpt in metres, export in tiles (nature: .33); buildings keep 1 and are scaled by their prefab."""
        chunks, tris, start = [], [], 0
        for p in self.parts:
            chunks.append(p["pos"])
            tris.append(p["corners"].reshape(-1, 3) + start)
            start += len(p["pos"])
        if not chunks:
            chunks, tris = [np.zeros((0, 3))], [np.zeros((0, 3), int)]
        points, faces = [tuple(v) for v in np.concatenate(chunks)], [tuple(map(int, t)) for t in np.concatenate(tris)]
        if ground:
            k = len(points)
            points += [(-60, -.01, -60), (60, -.01, -60), (60, -.01, 60), (-60, -.01, 60)]
            faces += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
        tree = BVHTree.FromPolygons(points, faces) if faces else None
        i = np.arange(ao_rays) + .5
        phi, r = pi * (1 + 5 ** .5) * i, np.sqrt(i / ao_rays)
        hemi = np.stack([r * np.cos(phi), r * np.sin(phi), np.sqrt(1 - r * r)], 1).tolist()

        def open_sky(at, normal, reach):
            if tree is None:
                return 1.0
            nv = Vector(normal)
            side = nv.orthogonal().normalized()
            up = nv.cross(side)
            o = Vector(at) + nv * .006
            hit = 0.0
            for x, y, z in hemi:
                found = tree.ray_cast(o, side * x + up * y + nv * z, reach)[3]
                if found is not None:
                    hit += (1 - found / reach) ** .6
            return 1 - hit / ao_rays
        lamps = []
        for p in self.parts:
            glass = np.array(p["mats"]) & GLASS != 0
            if glass.any():
                lamps.append(p["pos"][np.unique(p["corners"][glass])].mean(0))
        lamps = np.array(lamps).reshape(-1, 3)
        out, rows, order = {}, [], []
        for p in self.parts:
            seen = {}
            pos, normals = np.round(p["pos"], 4), np.round(p["normals"], 2)
            for c, n, col, mat, worn in zip(p["corners"].tolist(), normals.tolist(), p["cols"], p["mats"], p["worn"]):
                key = (c, *n)
                if key not in seen:
                    raw = 1 - open_sky(p["pos"][c], n, ao_reach)
                    shade = 1 - ao_strength * p["ao"] * raw
                    glow = 1.0 if mat & GLASS else 0.0
                    if not glow and len(lamps):
                        gap = lamps - p["pos"][c]
                        far = np.linalg.norm(gap, axis=1)
                        glow = float(min(.95, (np.exp(-(far / lamp_reach) ** 2) * np.clip(.55 + (gap / np.maximum(far[:, None], 1e-6)) @ np.array(n) * 1.2, .1, 1)).sum()))
                    seen[key] = (shade, glow)
                shade, glow = seen[key]
                paint = np.clip(col * shade ** np.array((1.05, 1.18, 1.18)), 0, 1)
                v = (*pos[c], *n, *np.round(paint, 3), 0.0, 0.0, mat, round(1 - shade, 2), round(.5 + float(worn), 2),
                     round(min(1.0, p["dirt"] / 2), 2), round(glow, 2))
                k = out.get(v)
                if k is None:
                    k = out[v] = len(rows)
                    rows.append(v)
                order.append(k)
        for card in self.cards:
            shade = open_sky(card["pos"][0], card["normal"], card["reach"]) if card["reach"] else 1.0
            first = len(rows)
            for pos, uv, sway in zip(card["pos"], card["uv"], card["sway"]):
                shelter = min(1.0, card["shelter"] + .7 * (1 - shade) * (1 - .6 * min(1.0, sway)))
                rows.append((*np.round(pos, 4), *np.round(card["normal"], 2), *np.round(card["color"], 3), *uv, LEAF, shelter, min(1.0, sway),
                             min(1.0, card["dirt"] / 2), 0.0))
            order += [first + t for tri in card["tris"] for t in tri]
        a = np.array(rows, float)
        return dict(pos=a[:, :3] * scale, normal=a[:, 3:6], color=a[:, 6:9], uv=a[:, 9:11], surface=a[:, 11:15], lamp=a[:, 15], indices=np.array(order),
                    fires=[(tuple(v * scale for v in at), kind) for at, kind in self.fires])
