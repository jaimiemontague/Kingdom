"""Skeleton, poser and sculpting helpers for the Demon Overlord: hoofed backward-bent legs, jointed bat wings, hide that cracks over a fire."""
from math import cos, exp, pi, radians, sin
from random import Random

import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from mathutils.noise import cell, noise_vector, voronoi

from body import HEAD as LIFE
from kit import Sculpt, _mirror_bone, mix, ragged, rough, smoothstep, spline, swap_side, tint, turn
from rig import BASE, Clip, Humanoid, solve

HEAD = 1.25             # head scale
HAND = 1.38             # fist scale
POINT = 1e-6            # radius that welds a ring into one sharp vertex
SOLE = .115             # fetlock joint above the ground
TOE, HEEL = Vector((0, -SOLE, .165)), Vector((0, -SOLE, -.085))

# Wing angles in the wing's own plane, degrees up from straight out: upper arm, forearm, four fingers, elbow rib.
WING_ROOT = Vector((.125, 1.72, -.235))
WING_LENGTH = dict(up=.48, fore=.68, f1=1.46, f2=1.42, f3=1.24, f4=1.02, rib=.66)
WING_BEND = dict(up=0, fore=0, f1=-26, f2=-20, f3=-12, f4=-4, rib=4)
SCULPT = dict(up=34, fore=70, f1=0, f2=-30, f3=-62, f4=-92, rib=-98)
FOLDED = dict(up=14, fore=103, f1=-62, f2=-76, f3=-90, f4=-103, rib=-100)
SPREAD = dict(up=40, fore=64, f1=14, f2=-22, f3=-58, f4=-92, rib=-98)
FINGERS = ("f1", "f2", "f3", "f4")


def wing_line(name, v, angles=SCULPT):
    """Point on a wing bone in the wing plane, v from 0 at its base to 1 at its tip."""
    if name in ("up", "rib", "fore"):
        base = Vector((0, 0)) if name == "up" else wing_line("up", 1, angles)
    else:
        base = wing_line("fore", 1, angles)
    n = 8
    for i in range(n):
        a = radians(angles[name] + WING_BEND[name] * (i + .5) / n * max(v, 1e-6))
        base = base + Vector((cos(a), sin(a))) * WING_LENGTH[name] * v / n
    return base


def wing_point(xy, out=0.0):
    """Wing plane to sculpt space (left wing). out: metres off the plane, towards the back."""
    return Vector((WING_ROOT.x + xy[0], WING_ROOT.y + xy[1], WING_ROOT.z - out))


class Overlord(Humanoid):
    """2.3 m to the crown. Leg chain: thigh, shin, foot (hock and cannon bone), hoof."""

    def __init__(self):
        super().__init__()
        left = {"shoulder.L": (.10, 1.72, -.01), "arm.L": (.395, 1.725, -.01), "thigh.L": (.165, 1.06, 0), "shin.L": (.235, .665, .13),
                "foot.L": (.262, .335, -.145)}
        middle = {"hips": (0, 1.12, 0), "spine": (0, 1.29, -.01), "chest": (0, 1.50, -.02), "neck": (0, 1.83, .055), "head": (0, 1.885, .135)}
        left["forearm.L"] = Vector(left["arm.L"]) + self.arm_dir * .37
        left["hand.L"] = Vector(left["arm.L"]) + self.arm_dir * .71
        skirt = {"skirt.F": (0, 1.17, .10), "skirt.B": (0, 1.17, -.12), "skirt.L": (.15, 1.17, 0), "skirt.R": (-.15, 1.17, 0)}
        for name, q in {**left, **middle, **skirt}.items():
            self.rest[name] = Vector(q)
            if name in left:
                self.rest[name[:-1] + "R"] = Vector((-q[0], q[1], q[2]))
        self.arm_len, self.leg_len, self.height = .71, .97, 2.30
        self.add("jaw", "head", self["head"] + Vector((0, .085 * LIFE[1], -.02 * LIFE[2])) * HEAD)
        self.add("tail", "hips", (0, 1.03, -.16))
        for s, k in ((".L", 1), (".R", -1)):
            m = lambda v: Vector((v[0] * k, v[1], v[2]))            # noqa: E731,B023
            self.add("hoof" + s, "foot" + s, m((.262, SOLE, -.03)))
            self.add("pad" + s, "shoulder" + s, self["arm" + s])
            self.add("wing" + s, "chest", m(wing_point((0, 0))))
            self.add("wing_fore" + s, "wing" + s, m(wing_point(wing_line("up", 1))))
            self.add("wing_rib" + s, "wing" + s, m(wing_point(wing_line("up", 1))))
            for f in FINGERS:
                self.add(f"wing_{f}{s}", "wing_fore" + s, m(wing_point(wing_line("fore", 1))))

    def grip(self, side="R"):
        k = 1 if side == "L" else -1
        return self["hand." + side] + Vector((self.arm_dir.x * k, self.arm_dir.y, 0)) * .068 * HAND


# ------------------------------------------------------------------------ posing
# Extra pose keys:
#   wings=(spread 0..1, lift, sweep, curl)   lift raises the wing, sweep turns it back, curl trails the fingers (degrees)
#   wing_L, wing_R                           the same, added on one side
#   upright                                  how much the wings stay standing when the body bows, 0..1
#   hoof_L, hoof_R                           hoof pitch, + is toe down (toe_L and toe_R stay 0)
#   hock_L, hock_R                           extra forward tip of the cannon bone
#   pad                                      how far the shoulder plates follow the arm, 0..1
EXTRA = dict(wings=(.12, 0, 0, 0), wing_L=(0, 0, 0, 0), wing_R=(0, 0, 0, 0), hoof_L=0, hoof_R=0, upright=.8, hock_L=0, hock_R=0, pad=.45,
             jaw=(6, 0, 0), tail=(0, 0, 0))


def solve_overlord(rig, pose):
    """rig.solve, then hoofed legs, wings and shoulder plates on top."""
    q = {**BASE, **EXTRA, **rig.stance, **pose}
    p = solve(rig, q)
    root = p.world_rot("root")
    for s, k in (("L", 1), ("R", -1)):
        _leg(rig, p, q, s, k, root)
        _wing(p, q, s, k)
        p.local["pad." + s] = Quaternion().slerp(p.local["arm." + s], q["pad"])
    _skirt(rig, p, 1 - q["free"])
    return p


def _leg(rig, p, q, s, k, root):
    side = lambda v: Vector((v[0] * k, v[1], v[2]))                 # noqa: E731
    f = side(q["foot_" + s])
    joint = rig["hoof." + s] + f
    ground, loose = p.world_pos("root", joint), p.world_pos("hips", joint - rig["hips"])
    turned = root @ turn(0, q["splay_" + s] * k, 0).to_quaternion()
    pitch = q["hoof_" + s]
    tip = turn(pitch, 0, 0)
    pivot = TOE if pitch > 0 else HEEL
    ground += turned @ (pivot - tip @ pivot)
    fetlock = ground.lerp(loose, q["free"])
    bone = rig["foot." + s] - rig["hoof." + s]
    hip = p.world_pos("thigh." + s)
    reach = ((rig["shin.L"] - rig["thigh.L"]).length + (rig["foot.L"] - rig["shin.L"]).length) * .985
    lean = q["hock_" + s] + pitch * .75
    hock = lambda a: fetlock + turned @ (turn(a, 0, 0) @ bone)      # noqa: E731
    # Straighten the cannon bone towards the hip only as far as the leg needs.
    options = sorted(range(-70, 100, 2), key=abs)
    extra = next((a for a in options if (hock(lean + a) - hip).length <= reach), 0)
    p.ik("thigh." + s, "shin." + s, "foot." + s, hock(lean + extra), turned @ Vector((0, .15, 1)), (0, 0, -1))
    p.set_world_rot("foot." + s, turned @ turn(lean + extra, 0, 0).to_quaternion())
    p.set_world_rot("hoof." + s, turned @ tip.to_quaternion())


def _wing(p, q, s, k):
    spread, lift, sweep, curl = (a + b for a, b in zip(q["wings"], q["wing_" + s]))
    turned = {n: FOLDED[n] + (SPREAD[n] - FOLDED[n]) * spread - SCULPT[n] + lift for n in SCULPT}
    p.rotate("wing." + s, pitch=-q["upright"] * (q["hips_r"][0] + q["spine"][0] + q["chest"][0]))
    p.rotate("wing." + s, yaw=k * (34 - 24 * spread + sweep), roll=k * turned["up"])
    p.rotate("wing_fore." + s, yaw=k * curl * .5, roll=k * (turned["fore"] - turned["up"]))
    p.rotate("wing_rib." + s, yaw=k * curl, roll=k * (turned["rib"] - turned["up"]))
    for i, f in enumerate(FINGERS):
        p.rotate(f"wing_{f}.{s}", yaw=k * (curl * (.5 + .1 * i) + 3 * i * (1 - min(1, spread))), roll=k * (turned[f] - turned["fore"]))


def _skirt(rig, p, standing):
    """Loincloth and hip plates give way to the thighs."""
    inv = p.world_rot("hips").inverted()
    pitch = {}
    for s in "LR":
        d = inv @ (p.world_rot("thigh." + s) @ Vector((0, -1, 0)))
        pitch[s] = np.degrees(np.arctan2(d.z, -d.y)) * standing
        p.local["skirt." + s] = turn(-pitch[s] * .6, 0, 0).to_quaternion()
    p.local["skirt.F"] = turn(-max(0, *pitch.values()) * .75, 0, 0).to_quaternion()
    p.local["skirt.B"] = turn(-min(0, *pitch.values()) * .75, 0, 0).to_quaternion()


def staged(rig, clip):
    """Run a clip through ``solve_overlord``."""
    return Clip(clip.seconds, lambda t: solve_overlord(rig, clip.pose(t)), clip.loop, clip.impact, clip.travel)


# --------------------------------------------------------------------- sculpting
CHAR, ASH = "#1a1211", "#92877d"
FIRE = ((0, "#1c0806"), (.12, "#4a1008"), (.32, "#9a280a"), (.60, "#dd560e"), (1, "#ff9c34"))
FURNACE = Vector((0, 1.63, .17))


def fire(heat):
    """The colour of the furnace at ``heat`` 0 to 1: dead coal, ember, flame."""
    for (a, c), (b, d) in zip(FIRE, FIRE[1:]):
        if heat <= b:
            return mix(c, d, (heat - a) / (b - a))
    return mix(d, d, 0)


def furnace(p):
    """How hot the body is here: 1 at the breastbone and throat, dead in the limbs."""
    d = Vector(p) - FURNACE
    return min(1.0, exp(-(d.x / .34) ** 2 - (d.y / (.40 if d.y < 0 else .34)) ** 2 - (d.z / .42) ** 2) * (1.12 + .45 * rough(p, .22, 3)))


class Slag(Sculpt):
    """A sculpt whose shapes take ``cracked=(plate size, depth[, heat])``: the skin breaks into cooled plates of uneven
    height, some of the seams split open, and where ``heat(point)`` is high the fire shows at the bottom of them."""

    def solid(self, verts, faces, color, bone, *, cracked=None, **kw):
        if not cracked:
            return super().solid(verts, faces, color, bone, **kw)
        for flip in self._flips:
            m = Matrix.Diagonal((-1, 1, 1, 1)) @ self._space[-1] if flip else self._space[-1]
            b = bone if not flip else swap_side(bone) if isinstance(bone, str) else _mirror_bone(bone)
            with self.side("L"):
                self._space.append(Matrix.Identity(4))
                self._plates([m @ Vector(v) for v in verts], faces, color, b, *cracked, **kw)
                self._space.pop()

    def _plates(self, verts, faces, color, bone, size, deep, heat=furnace, **kw):
        normal, span, near = [Vector() for _ in verts], [0.0] * len(verts), [0] * len(verts)
        for f in faces:
            if len(f) > 4:
                continue
            up = (verts[f[2]] - verts[f[0]]).cross(verts[f[-1]] - verts[f[1]])
            for i, j in zip(f, (*f[1:], f[0])):
                normal[i] += up
                for k in (i, j):
                    span[k] += (verts[i] - verts[j]).length
                    near[k] += 1
        out = 1 if sum(n.dot(v) for n, v in zip(normal, verts)) - sum(normal, Vector()).dot(verts[0]) > 0 else -1
        normal = [n.normalized() * out for n in normal]
        cells, seams = [], {}
        for i, (v, n) in enumerate(zip(verts, normal)):
            q = v / size + noise_vector(v / size * 1.4) * .30
            _, (a, b, *_) = voronoi(q)
            wall = (b - a).normalized()
            flat = wall - n * wall.dot(n)
            step = ((a + b) / 2 - q).dot(wall) * size / max(.05, flat.length)
            span[i] /= max(1, near[i])
            cells.append(cell(a * 31.7))
            if step < .60 * span[i]:
                seams[i] = step, flat.normalized(), cell((a + b) * 53.1) * .5 + .5
        for f in faces:                     # a seam is a line: never more than two points of any one square
            on = sorted((i for i in f if i in seams), key=lambda i: seams[i][0]) if len(f) == 4 else ()
            for i in on[2:]:
                del seams[i]
        warmth = [max(0.0, heat(v)) for v in verts]
        gape = {i: min(.52, (.10 + .92 * warmth[i] - luck) * (.030 + .036 * warmth[i] + .026 * rough(verts[i], .06, 7)) * size / .13 / span[i]) for i, (_, _, luck) in seams.items()}
        # A lone open point would show as a neat glowing triangle: only lines of them count.
        joined = {i for f in faces if len(f) == 4 for i in f if gape.get(i, 0) > .1 and sum(gape.get(j, 0) > .1 for j in f) > 1}
        crust, core, tree = [], [], KDTree(len(verts))
        for i, (v, n) in enumerate(zip(verts, normal)):
            up = .15 + .35 * cells[i]
            if i in seams:                  # pull the point onto the seam, so seams run clean along the mesh, and sink it
                v = v + seams[i][1] * seams[i][0]
                up = .15 - .75 / (1 - gape[i]) if i in joined else -.45
                warmth[i] *= i in joined
            crust.append(v + n * deep * up)
            core.append(v - n * deep * .60)
            tree.insert(crust[-1], i)
        tree.balance()
        given, fc, tris, shades = kw.pop("paint", None), kw.pop("face_colors", None), [], []
        for k, f in enumerate(faces):
            if len(f) == 4:
                a, b, c, d = f
                along = (a in seams and c in seams) - (b in seams and d in seams) or (crust[a] - crust[c]).length < (crust[b] - crust[d]).length
                new = [(a, b, c), (a, c, d)] if along > 0 else [(a, b, d), (b, c, d)]
            else:
                new = [f]
            tris += new
            shades += [fc[k] if fc else 0] * len(new)

        def paint(p, c):
            c = given(p, c) or c if given else c
            i = tree.find(p)[1]
            c = tint(mix(c, CHAR, min(.88, max(0, .17 + .85 * rough(p, .26, 1) + .40 * cells[i]))), 1 + .28 * cells[i])
            if i in seams:
                return mix(mix(c, CHAR, .80), "#7a1c08", min(.9, 1.3 * warmth[i]))
            return mix(c, ASH, max(0, .10 + .24 * normal[i].y + .40 * rough(p, .09, 2)) * (1 - .5 * warmth[i]))
        super().solid(crust, tris, color, bone, face_colors=shades, **{"paint": paint, "crease": 34, **kw})
        glowing = [f for f in tris if len(f) == 3 and any(i in seams and warmth[i] > .03 for i in f)]
        if glowing:
            corners = np.array(glowing if out > 0 else [f[::-1] for f in glowing]).ravel()
            weights = bone if callable(bone) else lambda p: (bone, bone, 0.0)
            n = len(corners)
            self.parts.append(dict(pos=np.array(core), corners=corners, normals=np.array([normal[i] for i in corners]),
                                   cols=np.array([fire(warmth[i] * (1 if i in joined else .16)) for i in corners]), skin=[weights(tuple(p)) for p in core],
                                   glow=1.0, ao=0.0, mats=[0] * n, worn=np.zeros(n), dirt=0.0))


def skin_tube(fn, rows, sides):
    """Closed surface from fn(angle, row) -> point: angle 0 is the front. Returns verts and faces for ``Sculpt.solid``."""
    verts = [fn(2 * pi * k / sides, i) for i in range(rows) for k in range(sides)]
    faces = [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k) for i in range(rows - 1) for k in range(sides)]
    return verts, faces + [tuple(range(sides)), tuple(range((rows - 1) * sides, rows * sides))]


def wrapped(part, path, lift, per=2):
    """Points of a strap or chain laid on a finished part: path = [(degrees round the body, height), ...]."""
    tree = BVHTree.FromPolygons([tuple(v) for v in part["pos"]], [tuple(map(int, t)) for t in part["corners"].reshape(-1, 3)])
    out = []
    for a, y in spline(path, per):
        d = Vector((sin(radians(a)), 0, cos(radians(a))))
        out.append(tree.ray_cast(Vector((0, y, 0)) + d, -d)[0] + d * lift)
    return out


def bump(p, at, size):
    return exp(-sum(((a - b) / c) ** 2 for a, b, c in zip(p, at, size)))


def spike(s, points, radii, color, bone, *, sides=5, seed=0, tip=None, broken=False, per=2, **kw):
    """A crooked tapering thing: thorn of slag, claw, tooth, nail. broken: snapped off instead of pointed."""
    rng = Random(seed)
    path = spline([(*p, r) for p, r in zip(points, radii)], per)
    n = len(path)
    rings = [(Vector(q[:3]) + Vector([rng.uniform(-.12, .12) * q[3] for _ in range(3)]), max(POINT, q[3] * rng.uniform(.90, 1.10)) if i < n - 1 or broken else POINT)
             for i, q in enumerate(path)]
    if broken:                      # a slanted break, not a sawn end
        (a, _), (b, r) = rings[-2:]
        rings.append((b + (b - a).normalized() * r * rng.uniform(.5, 1.2) + (b - a).orthogonal().normalized() * r * .55, r * .22))
        n += 1
    s.limb(rings, [mix(color, tip or color, (i / max(1, n - 2)) ** 1.5) for i in range(n - 1)], bone, sides=sides, **{"crease": 40, "cap": (False, True), **kw})


class Web:
    """A wing membrane panel between two bones: a torn surface and its own joint weights."""

    def __init__(self, a, b, joint_a, joint_b, nu=5, nv=7, scallop=.17, billow=.05, torn=.12, seed=0):
        self.joints = joint_a, joint_b
        self.nu, self.nv = nu, nv

        def point(u, v):
            v *= 1 - scallop * sin(pi * u) ** .8 * v - torn * ragged(u, 3, seed) * smoothstep(.72, 1, v) * sin(pi * min(1, max(0, u))) ** .5
            sag = -billow * sin(pi * u) * sin(pi * min(1, v * .9 + .05)) + .010 * rough((u * 2, v * 2, seed), .6)
            return Vector(a(v)).lerp(Vector(b(v)), u) + Vector((0, 0, sag))
        self.point = point
        grid = [(i / nu, j / nv) for j in range(nv + 1) for i in range(nu + 1)]
        self.uv = np.array(grid)
        self.at = np.array([point(*g)[:] for g in grid])

    def find(self, p):
        """(u, v) of the nearest grid point."""
        return self.uv[int(np.argmin(np.sum((self.at - np.array(p)) ** 2, axis=1)))]

    def __call__(self, p):
        return (*self.joints, float(self.find(p)[0]))


def membrane(s, web, thickness, color, holes, seed=0, **kw):
    """The skin of a ``Web``. holes: grid points (i, j) that have rotted through."""
    rng = Random(seed)
    nu, nv = web.nu, web.nv
    uv = {(i, j): (i / nu, j / nv) for j in range(nv + 1) for i in range(nu + 1)}
    for i, j in holes:
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                k = rng.uniform(.35, .85) * (.8 if di and dj else 1)
                if 0 < i + di < nu and 0 < j + dj < nv:
                    uv[i + di, j + dj] = (i + di * k) / nu, (j + dj * k) / nv
    cells = [((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)) for j in range(nv) for i in range(nu)]
    cells = [c for c in cells if not any(h in c for h in holes)]
    index = {k: n for n, k in enumerate(uv)}
    p = [web.point(*q) for q in uv.values()]
    up = Vector((0, 0, thickness / 2))
    n = len(p)
    faces, rim = [], {}
    for c in cells:
        f = [index[k] for k in c]
        faces += [tuple(f), tuple(n + i for i in f[::-1])]
        for e in zip(f, f[1:] + f[:1]):
            rim.pop(e[::-1], None) if e[::-1] in rim else rim.setdefault(e)
    faces += [(b, a, n + a, n + b) for a, b in rim]
    s.solid([q + up for q in p] + [q - up for q in p], faces, color, web, **{"crease": 60, "ao": .5, **kw})


def slab(s, fn, bone, color, *, nu=9, nv=4, thick=.026, seed=0, chip=.10, rivets=(), rivet=.013, center=(0, 0, 0), dent=(.009, .055)):
    """A hand-beaten iron plate: fn(u, v) -> point, with bitten edges and rivets at the given (u, v)."""
    def eaten(u, v):
        a, b = chip * ragged(u, 5, seed), chip * ragged(v, 3, seed + 5)
        return fn(.5 + (u - .5) * (1 - b), .5 + (v - .5) * (1 - a * (1 if v > .5 else .5)))
    s.sheet(eaten, nu, nv, thick, color, bone, crease=40, dent=dent, paint=soot)
    for u, v in rivets:
        p, du, dv = Vector(fn(u, v)), Vector(fn(u + .02, v)), Vector(fn(u, v + .02))
        n = (du - p).cross(dv - p).normalized()
        n = n if n.dot(p - Vector(center)) > 0 else -n
        s.limb([(p + n * thick * .4, rivet), (p + n * (thick * .5 + .012), rivet * .55)], tint(color, 1.3), bone, sides=5, crease=50, cap=(False, True))


def soot(p, c):
    """Old iron: scorched black in clouds, rust eating in from places."""
    c = mix(c, "#4c2818", max(0, min(.75, .10 + 1.1 * rough(p, .07, 11))))
    return mix(c, "#141010", max(0, min(.8, .22 + .9 * rough(p, .16, 4))))


def links(s, points, bone, color, *, size=(.026, .042), thick=.010, start=0):
    """Chain links along points; bone: one for all, or a list with one per link."""
    for i, (a, b) in enumerate(zip(points, points[1:])):
        d = (Vector(b) - Vector(a)).normalized()
        m = d.rotation_difference(Vector((0, 0, 1))).inverted().to_matrix() @ turn(0, 0, 90 * ((i + start) % 2) + 20)
        with s.at(Vector(a).lerp(Vector(b), .5), matrix=m.to_4x4()):
            s.ring((0, 0, 0), size, thick, color, bone[i] if isinstance(bone, list) else bone, sides=6, tube=3, dent=(.002, .02))
