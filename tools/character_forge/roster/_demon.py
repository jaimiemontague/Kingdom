"""Skeleton, poser and sculpting helpers for the Demon Overlord: hoofed backward-bent legs, jointed bat wings, cracks that hug the skin."""
from math import cos, pi, radians, sin
from random import Random

import numpy as np
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree

from kit import mix, smoothstep, spline, turn
from rig import BASE, Clip, Humanoid, solve

HEAD = 1.10             # head scale
HAND = 1.52             # fist scale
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
        middle = {"hips": (0, 1.12, 0), "spine": (0, 1.29, -.01), "chest": (0, 1.50, -.02), "neck": (0, 1.84, .03), "head": (0, 1.915, .075)}
        left["forearm.L"] = Vector(left["arm.L"]) + self.arm_dir * .37
        left["hand.L"] = Vector(left["arm.L"]) + self.arm_dir * .71
        skirt = {"skirt.F": (0, 1.17, .10), "skirt.B": (0, 1.17, -.12), "skirt.L": (.15, 1.17, 0), "skirt.R": (-.15, 1.17, 0)}
        for name, q in {**left, **middle, **skirt}.items():
            self.rest[name] = Vector(q)
            if name in left:
                self.rest[name[:-1] + "R"] = Vector((-q[0], q[1], q[2]))
        self.arm_len, self.leg_len, self.height = .71, .97, 2.30
        self.add("jaw", "head", self["head"] + Vector((0, .080, -.01)) * HEAD)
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

    def held_point(self, pos, side="R"):
        """A point in ``Sculpt.held`` space, in sculpt space."""
        p = turn(0, 0, 30) @ Vector(pos) + self.grip("L")
        return p if side == "L" else Vector((-p.x, p.y, p.z))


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


def solve_overlord(rig, pose, flicker=0.0):
    """rig.solve, then hoofed legs, wings, shoulder plates and flames on top. flicker: flame phase in turns."""
    q = {**BASE, **EXTRA, **rig.stance, **pose}
    p = solve(rig, q)
    root = p.world_rot("root")
    for s, k in (("L", 1), ("R", -1)):
        _leg(rig, p, q, s, k, root)
        _wing(p, q, s, k)
        p.local["pad." + s] = Quaternion().slerp(p.local["arm." + s], q["pad"])
    _skirt(rig, p)
    for i, name in enumerate(n for n in rig.names if n.startswith("flame")):
        a, b = 2 * pi * (flicker * (2 + i % 2) + i * .37), 2 * pi * (flicker * 3 + i * .61)
        p.rotate(name, pitch=16 * sin(a), roll=10 * sin(b))
        p.move(name, (0, 0, .035 * sin(b)))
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


def _skirt(rig, p):
    """Loincloth and hip plates give way to the thighs."""
    inv = p.world_rot("hips").inverted()
    pitch = {}
    for s in "LR":
        d = inv @ (p.world_rot("thigh." + s) @ Vector((0, -1, 0)))
        pitch[s] = np.degrees(np.arctan2(d.z, -d.y))
        p.local["skirt." + s] = turn(-pitch[s] * .6, 0, 0).to_quaternion()
    p.local["skirt.F"] = turn(-max(0, *pitch.values()) * .75, 0, 0).to_quaternion()
    p.local["skirt.B"] = turn(-min(0, *pitch.values()) * .75, 0, 0).to_quaternion()


def staged(rig, clip, flicker=4):
    """Run a clip through ``solve_overlord``. flicker: whole flame cycles per clip."""
    return Clip(clip.seconds, lambda t: solve_overlord(rig, clip.pose(t), t * flicker), clip.loop, clip.impact, clip.travel)


# --------------------------------------------------------------------- sculpting
class Web:
    """A wing membrane panel between two bones: a surface and its own joint weights."""

    def __init__(self, a, b, joint_a, joint_b, nu=4, nv=5, scallop=.17, billow=.05):
        self.joints = joint_a, joint_b
        self.nu, self.nv = nu, nv

        def point(u, v):
            v *= 1 - scallop * sin(pi * u) ** .8 * v
            return Vector(a(v)).lerp(Vector(b(v)), u) + Vector((0, 0, -billow * sin(pi * u) * sin(pi * min(1, v * .9 + .05))))
        self.point = point
        grid = [(i / nu, j / nv) for j in range(nv + 1) for i in range(nu + 1)]
        self.u = np.array([g[0] for g in grid])
        self.at = np.array([point(*g)[:] for g in grid])

    def __call__(self, p):
        k = int(np.argmin(np.sum((self.at - np.array(p)) ** 2, axis=1)))
        return (*self.joints, float(self.u[k]))


def orb(s, center, size, color, bone, *, rot=(0, 0, 0), sides=8, rows=5, **kw):
    """Ellipsoid whose poles are single points (``Sculpt.ball`` spends 2 x sides more triangles)."""
    rx, ry, rz = size
    with s.at(center, rot):
        s.body([(-ry * cos(pi * i / rows), rx * sin(pi * i / rows) + POINT, rz * sin(pi * i / rows) + POINT) for i in range(rows + 1)], color, bone,
               sides=sides, **{"crease": 80, **kw})


def shard(s, base, tip, r, bone, color, edge, *, sides=4, flat=1.0, belly=.42, front=(0, 0, 1), **kw):
    """Faceted crystal spike with a lighter point."""
    a, b = Vector(base), Vector(tip)
    s.limb([(a, (r * flat, r)), (a.lerp(b, belly), (r * .82 * flat, r * .82)), (b, POINT)], [color, edge], bone, sides=sides, front=front, crease=12, **kw)


def horn(s, points, radii, colors, bone, *, per=4, sides=8, ridge=.10):
    """Ringed horn along a curve, colours running base to tip."""
    path = spline([(*p, r) for p, r in zip(points, radii)], per)
    n = len(path)
    bands = []
    for i in range(n - 1):
        t = i / (n - 2) * (len(colors) - 1)
        j = min(int(t), len(colors) - 2)
        c = mix(colors[j], colors[j + 1], t - j)
        bands.append(tuple(x * (1.0 if i % 2 else .74) for x in c) if i < n * .72 else c)
    s.limb([(q[:3], (max(.004, q[3]) if i < n - 1 else POINT) * (1 + (ridge if i % 2 and i < n * .72 else 0))) for i, q in enumerate(path)], bands, bone,
           sides=sides, crease=30)


def crack(s, on, path, width, bone, *, center=(0, 0, 0), hot="#ff7a18", crust="#2a1a1c", seed=1, lift=.004, reach=1.2, split=2):
    """A glowing lava crack drawn on the parts in ``on``, inside a dark crust.

    path: [(degrees round the local Y axis, height), ...]. It runs jagged between
    the points and thins out at both ends.
    """
    rng = Random(seed)
    m = s._space[-1]
    back = m.inverted()
    verts, tris = [], []
    for part in on:
        tris += [tuple(int(i) + len(verts) for i in t) for t in part["corners"].reshape(-1, 3)]
        verts += [tuple(v) for v in part["pos"]]
    tree = BVHTree.FromPolygons(verts, tris)
    nodes = []
    for (a0, y0), (a1, y1) in zip(path, path[1:]):
        for i in range(split):
            t = i / split
            wob = 0 if not nodes else 1
            nodes.append((a0 + (a1 - a0) * t + wob * rng.uniform(-1, 1) * abs(y1 - y0) * 55 / split,
                          y0 + (y1 - y0) * t + wob * rng.uniform(-1, 1) * abs(a1 - a0) * .0022 / split * 3))
    nodes.append(path[-1])
    found = []
    for a, y in nodes:
        d = Vector((sin(radians(a)), 0, cos(radians(a))))
        o = Vector(center) + Vector((0, y, 0))
        hit, normal, *_ = tree.ray_cast(m @ (o + d * reach), m.to_3x3() @ -d)
        if hit is not None:
            found.append((back @ hit, (m.to_3x3().inverted() @ normal).normalized()))
    if len(found) < 2:
        return
    n = len(found)
    for grow, up, color, glow in ((1.75, 0.0, crust, 0.0), (1.0, lift, hot, 1.0)):
        pts = []
        for i, (p, nrm) in enumerate(found):
            k = max(.14, min(1.0, 4.2 * (i / (n - 1)) * (1 - i / (n - 1)) + .1)) * rng.uniform(.8, 1.15)
            pts.append((p + nrm * up, (width * k * grow * 1.15, .009)))
        s.limb(pts, color, bone, sides=3, front=lambda i: found[i][1], crease=20, glow=glow, ao=0 if glow else .5, edge=0)


def jagged(count, depth, phase=0.0):
    """Ring shape function: a saw-toothed rim that grows towards t = 0."""
    def shape(a, t):
        k = (a / (2 * pi) * count + phase) % 1.0
        return 1 + depth * (1 - smoothstep(0, .6, t)) * (1 - 2 * abs(k - .5) * 2)
    return shape
