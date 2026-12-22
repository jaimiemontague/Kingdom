"""Sculpting kit for the 3D characters. Runs inside Blender (bmesh does the bevels).

Space: metres, Y up, the character FACES +Z, and its LEFT side is +X.
Every shape is a closed solid with a flat paint per face. Shading detail
(creases, worn edges, vertical fade) is baked into vertex colours by ``finish``.

A paint is a colour plus what it is made of: ``M.cloth("#7a2a26")``. The game's
shader gives each material its own weave, grain, scratches and shine, then lays
mud, stains and wear over it. ``mix`` and ``tint`` keep the material of their
first colour. ``dirt`` on any shape says how filthy it is (0 clean, 1 normal, 2 caked).

``bone`` on every shape is one of
    "hand.R"                             rigid to one joint
    chain("arm.L", "forearm.L", ...)     bends smoothly from joint to joint
    skirt("skirt")                       hangs from the four skirt joints
    any function(pos) -> (joint_a, joint_b, weight_of_b)
"""
from __future__ import annotations

from contextlib import contextmanager
from math import cos, pi, radians, sin

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.noise import fractal, noise_vector, seed_set

seed_set(5)         # Blender seeds noise from the clock; every build must tear the same holes

# Same order as the tiles in surfaces.py.
MATERIALS = ("plain", "cloth", "leather", "metal", "skin", "fur", "wood", "bone", "hide", "mail")
_GRAINED = {"fur", "wood"}      # these run along the part; see _grain


class Paint(tuple):
    """Linear (r, g, b) that remembers its material (None: not said)."""

    mat = None

    def __new__(cls, rgb_, mat=None):
        self = super().__new__(cls, rgb_)
        self.mat = mat
        return self


def rgb(c) -> Paint:
    """'#aabbcc' (what you see on screen) to linear light."""
    if isinstance(c, Paint):
        return c
    if isinstance(c, str):
        c = c.lstrip("#")
        return Paint((int(c[i:i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4))
    return Paint(c)


class M:
    """Materials: ``M.metal("#8b9096")``. Each takes any colour and returns a paint."""

    @staticmethod
    def of(material, c):
        return Paint(rgb(c), material)

    @staticmethod
    def default(material, c):
        """``c`` as it is if it already has a material, else made of ``material``. Lists too."""
        if isinstance(c, list):
            return [M.default(material, x) for x in c]
        return None if c is None else c if rgb(c).mat else M.of(material, c)


for _name in MATERIALS:
    setattr(M, _name, staticmethod(lambda c, _name=_name: M.of(_name, c)))


def mix(a, b, t):
    """Blend two colours; handy for a lighter or dirtier version of a palette entry."""
    a = rgb(a)
    return Paint((x + (y - x) * t for x, y in zip(a, rgb(b))), a.mat)


def tint(c, k):
    c = rgb(c)
    return Paint((min(1.0, x * k) for x in c), c.mat)


def rough(p, size, seed=0.0):
    """Smooth noise, about -1 to 1, with lumps about ``size`` metres across. Same place, same value."""
    return 1.6 * fractal(Vector(p) / size + Vector((seed * 7.3, seed * 3.1, seed * 5.7)), 1.0, 2.0, 3)


def ragged(u, notches=9, seed=0.0, sharp=1.6):
    """0 to 1 along a hem (u from 0 to 1): mostly near 0, with torn bites of uneven depth."""
    x = u * notches + seed * 13.7
    i = int(x // 1)
    f = x - i
    deep = [abs(noise_vector(Vector((k * 1.73 + .37, seed * 2.9 + .11, .5))).x) * 1.9 for k in (i, i + 1)]
    v = max(deep[0] * (1 - f) ** sharp, deep[1] * f ** sharp) + .18 * abs(fractal(Vector((x * 2.3, seed, 1.7)), 1.0, 2.0, 2))
    return min(1.0, v)


def smoothstep(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a))) if a != b else float(x >= a)
    return t * t * (3 - 2 * t)


def swap_side(name: str) -> str:
    return name[:-2] + {".L": ".R", ".R": ".L"}[name[-2:]] if name[-2:] in (".L", ".R") else name


def spline(points, per=4):
    """Catmull-Rom through points (any width), ``per`` samples per span."""
    p = np.array(points, float)
    q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(q) - 2):
        a, b, c, d = q[i - 1:i + 3]
        for t in np.arange(per) / per:
            out.append(.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    out.append(p[-1])
    return np.array(out)


def turn(pitch=0, yaw=0, roll=0) -> Matrix:
    """Degrees. +pitch tips the top forward (+Z), +yaw turns to its left (+X), +roll tips the top to its right (-X)."""
    return Euler((radians(pitch), radians(yaw), radians(roll)), "ZXY").to_matrix()


class Sculpt:
    def __init__(self, rig, dirt=1.0):
        """dirt: how filthy the whole character is, multiplied by each shape's own ``dirt``."""
        self.rig = rig
        self.dirt = dirt
        self.parts = []
        self._space = [Matrix.Identity(4)]
        self._flips = (False,)

    # ---- placement -------------------------------------------------------
    @contextmanager
    def at(self, pos=(0, 0, 0), rot=(0, 0, 0), scale=1.0, matrix=None):
        """Build in a local space: ``with s.at(rig['hand.R'], rot=(0, 20, 0)): ...``"""
        m = matrix if matrix is not None else turn(*rot).to_4x4()
        s = (scale,) * 3 if isinstance(scale, (int, float)) else scale
        self._space.append(self._space[-1] @ Matrix.Translation(Vector(pos)) @ m @ Matrix.Diagonal((*s, 1)))
        try:
            yield
        finally:
            self._space.pop()

    @contextmanager
    def side(self, which):
        """Build with LEFT-side names and coordinates; put it on "L", "R" or "LR" (both)."""
        old, self._flips = self._flips, {"L": (False,), "R": (True,), "LR": (False, True)}[which]
        try:
            yield
        finally:
            self._flips = old

    @contextmanager
    def arm_space(self, joint, which="LR", offset=(0, 0, 0)):
        """Local space of a left arm joint where the arm hangs straight down (-Y), outside is +X.

        joint: "arm.L", "forearm.L", "hand.L". Good for pauldrons, bracers, cuffs.
        """
        with self.side(which), self.at(self.rig[joint], rot=(0, 0, 30)), self.at(offset):
            yield

    @contextmanager
    def held(self, which="R"):
        """Local space of the closed fist: weapon points at +Z, handle through the origin,
        knuckles (cutting edge) towards -Y, forearm towards +Y. Give parts bone="hand.L"."""
        with self.side(which), self.at(self.rig.grip("L"), rot=(0, 0, 30)):
            yield

    # ---- the one place geometry enters -------------------------------------
    def solid(self, verts, faces, color, bone, *, face_colors=None, bevel=0.0, bevel_segments=1, subdiv=0, cuts=0,
              dent=None, paint=None, crease=38.0, fade=None, glow=0.0, ao=1.0, edge=1.0, dirt=1.0, grain=None):
        """Any closed mesh. ``face_colors`` indexes ``color`` when that is a list.

        crease: edges sharper than this many degrees stay sharp in the shading.
        fade: (bottom, top) brightness across the part's height, e.g. (.75, 1.1).
        cuts: extra edge splits, so ``dent`` and ``paint`` have points to work with.
        dent: (depth, size) metres. Beats the surface out of true: (.004, .06) for old plate,
              (.008, .05) for lumpy hide, (.012, .10) for slumped cloth.
        paint: fn((x, y, z), colour) -> colour or None, per point in the local space you build in.
               Blends smoothly between points: stubble, scars, soot, a sunburnt nose.
        dirt: 0 clean, 1 as filthy as the rest of the character, 2 caked.
        grain: "x", "y" or "z": which way hair or wood grain runs (default: the part's long side).
        """
        colors = [rgb(c) for c in color] if isinstance(color, (list, tuple)) and not isinstance(color[0], (int, float)) \
            else [rgb(color)]
        made_in = self._space[-1].inverted_safe()
        for flip in self._flips:
            m = self._space[-1]
            b = bone
            if flip:
                m = Matrix.Diagonal((-1, 1, 1, 1)) @ m
                b = swap_side(bone) if isinstance(bone, str) else _mirror_bone(bone)
            bm = bmesh.new()
            vs = [bm.verts.new(m @ Vector(v)) for v in verts]
            for i, f in enumerate(faces):
                try:
                    face = bm.faces.new([vs[j] for j in f])
                except ValueError:
                    continue
                face.material_index = 0 if face_colors is None else int(face_colors[i])
            bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
            bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=1e-6)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            # Blender guesses wrong on thin wavy shells (hat brims) and turns them inside out.
            if all(len(e.link_faces) == 2 for e in bm.edges) and bm.calc_volume(signed=True) < 0:
                bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
            if bevel:
                sharp = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > radians(28)]
                bmesh.ops.bevel(bm, geom=sharp, offset=bevel, segments=bevel_segments, profile=.6,
                                affect="EDGES", clamp_overlap=True, material=-1)
            if subdiv:
                bm = _subdivide(bm, subdiv)
            if cuts:
                bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)
            if dent:
                bm.normal_update()
                moved = [(v, v.normal * rough(v.co, dent[1], len(self.parts) * .37) * dent[0]) for v in bm.verts]
                for v, by in moved:
                    v.co += by
                bm.normal_update()
            bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="BEAUTY", ngon_method="BEAUTY")
            local = made_in @ Matrix.Diagonal((-1, 1, 1, 1)) if flip else made_in
            self._store(bm, colors, b, crease, fade, glow, ao, edge, dirt, grain, paint and (lambda q, c, m=local: paint(tuple(m @ Vector(q)), c)))
            bm.free()

    def _store(self, bm, colors, bone, crease, fade, glow, ao, edge, dirt, grain, paint):
        bm.verts.index_update()
        bm.faces.index_update()
        pos = np.array([v.co[:] for v in bm.verts], float)
        if not len(bm.faces):
            return
        limit = cos(radians(crease))
        corners, normals, cols, mats = [], [], [], []
        ids = [_grain(c.mat, pos, grain) for c in colors]
        for f in bm.faces:
            which = min(f.material_index, len(colors) - 1)
            for v in f.verts:
                n = Vector()
                for g in v.link_faces:
                    if f.normal.dot(g.normal) >= limit:
                        n += g.normal * g.calc_area()
                corners.append(v.index)
                normals.append((n.normalized() if n.length > 1e-12 else f.normal)[:])
                base = colors[which]
                cols.append((paint(pos[v.index], base) or base) if paint else base)
                mats.append(ids[which])
        # How far each vertex stands proud of its neighbours: + on worn edges, - in folds.
        proud = np.zeros(len(pos))
        for v in bm.verts:
            if v.link_edges:
                proud[v.index] = np.mean([v.normal.dot((v.co - e.other_vert(v).co).normalized()) for e in v.link_edges])
        cols = np.array([tuple(c) for c in cols], float)
        if fade:
            y = pos[corners, 1]
            t = (y - y.min()) / max(1e-6, y.max() - y.min())
            cols = cols * (fade[0] + (fade[1] - fade[0]) * t)[:, None]
        worn = np.clip(proud[corners] * edge, -.5, .5)
        cols = cols * (1 + worn * .55)[:, None]
        if isinstance(bone, str):
            bone = (lambda name: lambda p: (name, name, 0.0))(bone)
        skin = [bone(tuple(p)) for p in pos]
        self.parts.append(dict(pos=pos, corners=np.array(corners), normals=np.array(normals), cols=cols,
                               skin=skin, glow=glow, ao=ao, mats=mats, worn=worn, dirt=dirt * self.dirt))

    # ---- shapes ------------------------------------------------------------
    def _loft(self, frames, radii, color, bone, sides, square, shape, cap, cap_color=None, lift=None, **kw):
        verts, faces, fc = [], [], []
        n = len(frames)
        for i, ((c, sx, sz), (rx, rz)) in enumerate(zip(frames, radii)):
            front, back = rz if isinstance(rz, (tuple, list)) else (rz, rz)
            for k in range(sides):
                a = 2 * pi * k / sides
                x, z = sin(a), cos(a)
                e = square[i] if isinstance(square, (list, tuple)) else square
                if e != 2:
                    r = (abs(x) ** e + abs(z) ** e) ** (-1 / e)
                    x, z = x * r, z * r
                g = shape(a, i / max(1, n - 1)) if shape else 1.0
                p = c + sx * (x * rx * g) + sz * (z * (front if z >= 0 else back) * g)
                if lift:
                    p = p + Vector((0, lift(a, i / max(1, n - 1)), 0))
                verts.append(p)
        many = isinstance(color, list)
        if cap_color is not None:
            color = [*(color if many else [color] * (n - 1)), *([color[-1]] * max(0, n - 1 - len(color)) if many else []), cap_color]
            many = True
        for i in range(n - 1):
            for k in range(sides):
                j = (k + 1) % sides
                faces.append((i * sides + k, i * sides + j, (i + 1) * sides + j, (i + 1) * sides + k))
                fc.append(min(i, len(color) - 1) if many else 0)
        for end, row, ring in ((cap[0], 0, 0), (cap[1], n - 1, n - 2)):
            if end:
                faces.append(tuple(range(row * sides, (row + 1) * sides)))
                fc.append(len(color) - 1 if cap_color is not None else min(ring, len(color) - 1) if many else 0)
        self.solid(verts, faces, color, bone, face_colors=fc, **kw)

    def body(self, rings, color, bone, *, sides=16, square=2.0, shape=None, cap=(True, True), **kw):
        """Stacked HORIZONTAL rings: torsos, heads, robes, helmets, skirts.

        ring = (y, rx, rz) or (y, rx, (front, back)) or (y, rx, rz, x, z) with a centre offset.
        color may be a list with one entry per gap between rings (use it for trim bands).
        shape(angle, t): radius multiplier, angle 0 = front, for folds and scallops.
        lift(angle, t): raises that point by so many metres, for torn or uneven hems.
        cap_color: colour of the flat ends (use a dark one where a cuff or plate is really open).
        """
        fr = [(Vector((r[3] if len(r) > 3 else 0, r[0], r[4] if len(r) > 4 else 0)), Vector((1, 0, 0)), Vector((0, 0, 1)))
              for r in rings]
        self._loft(fr, [(r[1], r[2]) for r in rings], color, bone, sides, square, shape, cap, **kw)

    def limb(self, points, color, bone, *, sides=10, square=2.0, shape=None, cap=(True, True), front=(0, 0, 1), **kw):
        """Rings that follow a path: arms, legs, tails, horns, straps, hafts.

        point = (pos, r) or (pos, (r_side, r_front)). ``front`` says which way r_front points.
        """
        pos = [Vector(p[0]) for p in points]
        fr = []
        for i, p in enumerate(pos):
            t = (pos[min(i + 1, len(pos) - 1)] - pos[max(i - 1, 0)]).normalized()
            f = Vector(front) if not callable(front) else Vector(front(i))
            f = f - t * f.dot(t)
            if f.length < 1e-3:
                f = Vector((0, 1, 0)) - t * t.y
            f.normalize()
            fr.append((p, f.cross(t), f))
        rad = [(p[1], p[1]) if isinstance(p[1], (int, float)) else p[1] for p in points]
        self._loft(fr, rad, color, bone, sides, square, shape, cap, **kw)

    def tube(self, points, radius, color, bone, *, per=4, sides=7, **kw):
        """A smooth round cord through points. radius: one number, or one per point."""
        r = [radius] * len(points) if isinstance(radius, (int, float)) else radius
        path = spline([(*p, q) for p, q in zip(points, r)], per)
        self.limb([(p[:3], max(.001, p[3])) for p in path], color, bone, sides=sides, **kw)

    def ball(self, center, size, color, bone, *, rot=(0, 0, 0), sides=12, rows=8, square=2.0, **kw):
        """Ellipsoid. size: radius or (rx, ry, rz)."""
        rx, ry, rz = (size,) * 3 if isinstance(size, (int, float)) else size
        with self.at(center, rot):
            a = [pi * i / rows for i in range(rows + 1)]
            self.body([(-ry * cos(t), max(1e-4, rx * sin(t)), max(1e-4, rz * sin(t))) for t in a], color, bone,
                      sides=sides, square=square, **{"crease": 80, **kw})

    def box(self, center, size, color, bone, *, rot=(0, 0, 0), bevel=.012, taper=(1, 1), **kw):
        """Bevelled box. taper scales the top face in (x, z)."""
        x, y, z = (v / 2 for v in size)
        tx, tz = taper
        v = [(-x, -y, -z), (x, -y, -z), (x, -y, z), (-x, -y, z),
             (-x * tx, y, -z * tz), (x * tx, y, -z * tz), (x * tx, y, z * tz), (-x * tx, y, z * tz)]
        f = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        with self.at(center, rot):
            self.solid(v, f, color, bone, bevel=bevel, **kw)

    def plate(self, outline, thickness, color, bone, *, at=(0, 0, 0), rot=(0, 0, 0), bevel=.006, dome=0.0, **kw):
        """A flat cut-out: (x, y) outline, thickness along Z. dome pushes the middle forward (shields, leaves)."""
        n = len(outline)
        cx, cy = np.mean(outline, axis=0)
        h = thickness / 2
        v = [(x, y, -h) for x, y in outline] + [(x, y, h) for x, y in outline]
        f = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        if dome:
            v += [(cx, cy, -h + dome), (cx, cy, h + dome)]
            f += [(i, (i + 1) % n, 2 * n) for i in range(n)] + [(n + i, n + (i + 1) % n, 2 * n + 1) for i in range(n)]
        else:
            f += [tuple(range(n)), tuple(range(n, 2 * n))]
        with self.at(at, rot):
            self.solid(v, f, color, bone, bevel=bevel, **kw)

    def lathe(self, profile, color, bone, *, center=(0, 0, 0), rot=(0, 0, 0), sides=16, **kw):
        """Turned shape about a local Y axis. profile = [(radius, y), ...]."""
        with self.at(center, rot):
            self.body([(y, max(1e-4, r), max(1e-4, r)) for r, y in profile], color, bone, sides=sides, **kw)

    def ring(self, center, size, thick, color, bone, *, rot=(0, 0, 0), sides=20, tube=6, height=None, **kw):
        """Closed band (belt, collar, hoop) in the local XZ plane. size (rx, rz); height for a flat strap."""
        rx, rz = (size, size) if isinstance(size, (int, float)) else size
        h = height / 2 if height else thick
        v, f = [], []
        for k in range(sides):
            a = 2 * pi * k / sides
            for j in range(tube):
                b = 2 * pi * (j + .5) / tube
                v.append(((rx + thick * cos(b)) * sin(a), h * sin(b) * (1.15 if height else 1), (rz + thick * cos(b)) * cos(a)))
        for k in range(sides):
            for j in range(tube):
                f.append((k * tube + j, ((k + 1) % sides) * tube + j, ((k + 1) % sides) * tube + (j + 1) % tube, k * tube + (j + 1) % tube))
        with self.at(center, rot):
            self.solid(v, f, color, bone, **{"crease": 50, **kw})

    def sheet(self, fn, nu, nv, thickness, color, bone, *, colors=None, **kw):
        """Cloth. fn(u, v) -> point, u and v from 0 to 1. colors(u, v) -> index into a colour list."""
        p = np.array([[fn(i / nu, j / nv) for i in range(nu + 1)] for j in range(nv + 1)], float)
        du = np.gradient(p, axis=1)
        dv = np.gradient(p, axis=0)
        n = np.cross(du, dv)
        n /= np.maximum(1e-9, np.linalg.norm(n, axis=2, keepdims=True))
        w = nu + 1
        v = np.concatenate([(p + n * thickness / 2).reshape(-1, 3), (p - n * thickness / 2).reshape(-1, 3)])
        o = w * (nv + 1)
        f, fc = [], []
        for j in range(nv):
            for i in range(nu):
                a, b, c, d = j * w + i, j * w + i + 1, (j + 1) * w + i + 1, (j + 1) * w + i
                f += [(a, b, c, d), (o + d, o + c, o + b, o + a)]
                fc += [colors((i + .5) / nu, (j + .5) / nv) if colors else 0] * 2
        rim = [j * w for j in range(nv + 1)] + [nv * w + i for i in range(1, nu + 1)] \
            + [j * w + nu for j in range(nv - 1, -1, -1)] + [i for i in range(nu - 1, 0, -1)]
        for a, b in zip(rim, rim[1:] + rim[:1]):
            f.append((a, b, o + b, o + a))
            j, i = divmod(min(a, b), w)
            fc.append(colors(min(1, (i + .5) / nu), min(1, (j + .5) / nv)) if colors else 0)
        self.solid(v, f, color, bone, face_colors=fc, **{"crease": 60, **kw})

    def blade(self, length, width, thick, color, bone, *, point=.25, base=1.0, belly=0.0, curve=0.0, chipped=0.0, **kw):
        """Double-edged blade along local +Z from the origin, edges at +-Y. curve bends it towards +Y.
        chipped: metres of nicks bitten out of both edges."""
        rows = [0, .35, .7, 1 - point, 1 - point * .45, 1]
        wide = [base, 1 + belly * .5, 1 + belly, 1, .62, .02]
        color = M.default("metal", color)
        if not chipped:
            self.limb([((0, curve * t * t, length * t), (thick / 2 * max(.25, w), width / 2 * w)) for t, w in zip(rows, wide)],
                      color, bone, sides=4, front=(0, 1, 0), **{"crease": 15, "edge": .5, **kw})
            return
        n = max(12, int(length / .022))
        verts, faces = [], []
        for i in range(n + 1):
            t = i / n
            w, z, y = float(np.interp(t, rows, wide)), length * t, curve * t * t
            bite = [chipped * max(0.0, rough((side * 3.3, i * .41, length), .5) - .15) * min(1, 6 * t) * w for side in (1, 2)]
            h = thick / 2 * max(.25, w)
            verts += [(h, y, z), (0, y + width / 2 * w - bite[0], z), (-h, y, z), (0, y - width / 2 * w + bite[1], z)]
        for i in range(n):
            faces += [(4 * i + k, 4 * i + (k + 1) % 4, 4 * i + 4 + (k + 1) % 4, 4 * i + 4 + k) for k in range(4)]
        faces += [(0, 1, 2, 3), tuple(range(4 * n, 4 * n + 4))]
        self.solid(verts, faces, color, bone, **{"crease": 15, "edge": .5, **kw})

    # ---- baking --------------------------------------------------------------
    def finish(self, ao_rays=48, ao_reach=.32, ao_strength=.72):
        """Merge every part and bake contact shading. Returns the export arrays."""
        verts = np.concatenate([p["pos"] for p in self.parts])
        tris, base = [], 0
        for p in self.parts:
            tris.append(p["corners"].reshape(-1, 3) + base)
            base += len(p["pos"])
        tree = BVHTree.FromPolygons([tuple(v) for v in verts], [tuple(map(int, t)) for t in np.concatenate(tris)])
        i = np.arange(ao_rays) + .5
        phi, r = pi * (1 + 5 ** .5) * i, np.sqrt(i / ao_rays)
        hemi = np.stack([r * np.cos(phi), r * np.sin(phi), np.sqrt(1 - r * r)], 1)
        index_of = {name: k for k, name in enumerate(self.rig.names)}
        out, rows, order = {}, [], []
        floor = self.rig.ground
        for p in self.parts:
            seen = {}
            for c, n, col, mat, worn in zip(p["corners"], p["normals"], p["cols"], p["mats"], p["worn"]):
                key = (int(c), tuple(np.round(n, 3)))
                if key not in seen:
                    nv = Vector(n)
                    side = nv.orthogonal().normalized()
                    up = nv.cross(side)
                    o = Vector(p["pos"][c]) + nv * .004
                    hit = 0.0
                    for d in hemi:
                        ray = side * d[0] + up * d[1] + nv * d[2]
                        found = tree.ray_cast(o, ray, ao_reach)
                        if found[0] is not None:
                            hit += (1 - found[3] / ao_reach) ** .6
                    seen[key] = 1 - ao_strength * p["ao"] * hit / ao_rays
                shade = seen[key]
                a, b, w = p["skin"][c]
                # Occluded areas go warm-dark, not grey, like the painted buildings.
                tinted = np.clip(col * shade ** np.array((1.15, 1.35, 1.3)), 0, 1)
                v = (*np.round(p["pos"][c] - (0, floor, 0), 5), *np.round(n, 3), *np.round(tinted, 4),
                     index_of[a], index_of[b], round(float(w), 2), float(p["glow"]),
                     mat, round(1 - shade, 2), round(.5 + float(worn), 2), round(min(1.0, p["dirt"] / 2), 2))
                if v not in out:
                    out[v] = len(rows)
                    rows.append(v)
                order.append(out[v])
        a = np.array(rows, float)
        return dict(pos=a[:, :3], normal=a[:, 3:6], color=a[:, 6:9], joints=a[:, 9:11].astype(int), weight=a[:, 11],
                    glow=a[:, 12], surface=a[:, 13:17], indices=np.array(order))


def _grain(material, pos, axis):
    """Material number, plus 16 or 32 when hair or wood grain runs along Z or X instead of up."""
    k = MATERIALS.index(material or "plain")
    if material in _GRAINED:
        if axis is None:
            size = np.ptp(pos, axis=0)
            axis = "xyz"[int(np.argmax(size * (1, 1.25, 1)))]
        k += {"y": 0, "z": 16, "x": 32}[axis]
    return k


def _subdivide(bm, levels):
    mesh = bpy.data.meshes.new("part")
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new("part", mesh)
    bpy.context.scene.collection.objects.link(ob)
    mod = ob.modifiers.new("smooth", "SUBSURF")
    mod.levels = mod.render_levels = levels
    done = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    out = bmesh.new()
    out.from_mesh(done.to_mesh())
    bpy.data.objects.remove(ob)
    bpy.data.meshes.remove(mesh)
    out.normal_update()
    return out


def _mirror_bone(fn):
    def mirrored(p):
        a, b, w = fn((-p[0], p[1], p[2]))
        return swap_side(a), swap_side(b), w
    return mirrored
