"""Skeletons, inverse kinematics and the shared animation library.

Joints have a rest POSITION only; every rest axis is the world axis. A pose is
therefore "how far has this joint turned from the way it was sculpted".

Humanoids are posed by where their hands and feet are (``HUMANOID POSE KEYS``
below); elbows, knees and shoulders are solved. Beasts use ``Poser`` directly.
"""
from __future__ import annotations

from math import cos, pi, radians, sin

import numpy as np
from mathutils import Matrix, Quaternion, Vector

from kit import smoothstep, turn

FPS = 24


class Rig:
    """names, parents and rest positions. ``rig["hand.L"]`` is a rest position."""

    ground = 0.0

    def __init__(self, joints):
        """joints: {name: (parent or None, (x, y, z))}, parents first."""
        self.names = list(joints)
        self.parent = {n: p for n, (p, _) in joints.items()}
        self.rest = {n: Vector(q) for n, (_, q) in joints.items()}
        self.dangles = []

    def __getitem__(self, name):
        return self.rest[name]

    def add(self, name, parent, pos):
        """Extra joint: jaw, ear, cape, prop..."""
        self.names.append(name)
        self.parent[name] = parent
        self.rest[name] = Vector(pos)
        return name

    def dangle(self, prefix, parent, points, *, stiff=.5, drag=1.0, limit=(-20, 70), damp=.82):
        """A chain that swings by itself: capes, braids, tails, tabards, hanging ears.

        points: root to tip; one joint per point except the last. limit: how far
        (degrees) it may swing towards the body and away from it. Returns joint names.
        stiff 0..1 holds the sculpted shape, drag is how hard walking blows it back.
        """
        names = []
        for i, p in enumerate(points[:-1]):
            names.append(self.add(f"{prefix}.{i}" if len(points) > 2 else prefix, names[-1] if names else parent, p))
        self.dangles.append(dict(names=names, points=[Vector(p) for p in points], stiff=stiff, drag=drag,
                                 limit=limit, damp=damp))
        return names


class Poser:
    """One frame. Set parents before children: IK reads where the parents ended up."""

    def __init__(self, rig):
        self.rig = rig
        self.local = {n: Quaternion() for n in rig.names}
        self.shift = {n: Vector() for n in rig.names}

    def rotate(self, joint, pitch=0, yaw=0, roll=0):
        """Degrees on top of whatever it already has. See kit.turn for directions."""
        self.local[joint] = self.local[joint] @ turn(pitch, yaw, roll).to_quaternion()

    def move(self, joint, offset):
        self.shift[joint] = self.shift[joint] + Vector(offset)

    def world_rot(self, joint):
        q = Quaternion()
        while joint is not None:
            q = self.local[joint] @ q
            joint = self.rig.parent[joint]
        return q

    def world_pos(self, joint, offset=(0, 0, 0)):
        """Where a joint (or a point ``offset`` metres from it, in the sculpt) is now."""
        p = Vector(offset)
        while joint is not None:
            parent = self.rig.parent[joint]
            p = self.local[joint] @ p + self.rig[joint] - (self.rig[parent] if parent else Vector()) + self.shift[joint]
            joint = parent
        return p

    def set_world_rot(self, joint, q):
        parent = self.rig.parent[joint]
        self.local[joint] = (self.world_rot(parent).inverted() if parent else Quaternion()) @ q

    def aim(self, joint, rest_dir, rest_side, to_dir, to_side):
        """Turn a joint so rest_dir points along to_dir, with rest_side as near to to_side as possible."""
        self.set_world_rot(joint, (_frame(to_dir, to_side) @ _frame(rest_dir, rest_side).transposed()).to_quaternion())

    def ik(self, a, b, c, target, pole, bend):
        """Two bones a-b-c reach for ``target`` with the middle joint pushed towards ``pole``.

        pole: a world direction. bend: the direction the lower bone folds in the
        sculpt, e.g. (0, 0, 1) for elbows, (0, 0, -1) for knees.
        """
        A = self.world_pos(a)
        u, v = self.rig[b] - self.rig[a], self.rig[c] - self.rig[b]
        l1, l2 = u.length, v.length
        to = Vector(target) - A
        d = min(max(to.length, abs(l1 - l2) + 1e-3, .15 * (l1 + l2)), (l1 + l2) * .9995)
        to = to.normalized() if to.length > 1e-6 else Vector((0, -1, 0))
        pole = Vector(pole) - to * Vector(pole).dot(to)
        pole = pole.normalized() if pole.length > 1e-5 else to.orthogonal().normalized()
        x = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
        h = max(0.0, l1 * l1 - x * x) ** .5
        elbow = A + to * x + pole * h
        end = A + to * d
        self.aim(a, u, bend, elbow - A, -pole)
        self.aim(b, v, bend, end - elbow, -pole)


def _frame(d, s):
    x = Vector(d).normalized()
    y = Vector(s) - x * Vector(s).dot(x)
    y = y.normalized() if y.length > 1e-5 else x.orthogonal().normalized()
    return Matrix((x, y, x.cross(y))).transposed()


# --------------------------------------------------------------------------- skin
def chain(*joints, soft=.05, rig=None):
    """Smooth bend along joints. ``soft``: half length of the blend at each joint, metres."""
    def weights(p, rig):
        pts = [rig[j] for j in joints]
        p = Vector(p)
        best = 0
        for i in range(1, len(joints)):
            axis = pts[i] - pts[i - 1]
            if i + 1 < len(joints):
                axis = axis.normalized() + (pts[i + 1] - pts[i]).normalized()
            t = (p - pts[i]).dot(axis.normalized())
            if t >= -soft:
                best = i
                if t < soft:
                    return joints[i - 1], joints[i], smoothstep(-soft, soft, t)
        return joints[best], joints[best], 0.0
    weights.needs_rig = True
    return _Bound(weights, rig)


class _Bound:
    """A weight function that gets its rig from the active humanoid when it is first used."""
    current = None

    def __init__(self, fn, rig=None):
        self.fn, self.rig = fn, rig

    def __call__(self, p):
        return self.fn(p, self.rig or _Bound.current)


def use(rig):
    _Bound.current = rig
    return rig


def skirt(prefix="skirt"):
    """Weights for anything hanging around the hips on the four skirt joints (F, B, L, R)."""
    def weights(p):
        a = np.degrees(np.arctan2(p[0], p[2])) % 360      # 0 front, 90 its left, 180 back
        names = [f"{prefix}.F", f"{prefix}.L", f"{prefix}.B", f"{prefix}.R"]
        k = int(a // 90) % 4                              # a hair under 0 rounds up to 360
        return names[k], names[(k + 1) % 4], smoothstep(0, 1, (a % 90) / 90)
    return weights


# ---------------------------------------------------------------------- humanoids
class Humanoid(Rig):
    """The shared two-legged skeleton. Arms rest 30 degrees out from straight down.

    A closed fist grips along +Z in the sculpt, so model a held weapon pointing
    at +Z with its handle at ``rig.grip("R")``.
    """

    def __init__(self, leg=1.0, torso=1.0, arm=1.0, shoulders=1.0, hips=1.0, neck=1.0):
        hip = .10 + .70 * leg
        up = lambda y: hip + (y - .80) * torso                      # noqa: E731
        sx, hx = .205 * shoulders, .098 * hips
        d = Vector((sin(radians(30)), -cos(radians(30)), 0))
        sho = Vector((sx, up(1.29), 0))
        elb, wri = sho + d * .265 * arm, sho + d * (.265 + .235) * arm
        j = {"root": (None, (0, 0, 0)), "hips": ("root", (0, hip + .04, 0)), "spine": ("hips", (0, up(.94), 0)),
             "chest": ("spine", (0, up(1.10), 0)), "neck": ("chest", (0, up(1.355), 0)),
             "head": ("neck", (0, up(1.355) + .06 * neck, .01))}
        for s, k in ((".L", 1), (".R", -1)):
            m = lambda v: (v[0] * k, v[1], v[2])                    # noqa: E731,B023
            j["shoulder" + s] = ("chest", m((.05, up(1.28), 0)))
            j["arm" + s] = ("shoulder" + s, m(sho))
            j["forearm" + s] = ("arm" + s, m(elb))
            j["hand" + s] = ("forearm" + s, m(wri))
            j["thigh" + s] = ("hips", m((hx, hip, 0)))
            j["shin" + s] = ("thigh" + s, m((hx * 1.08, .09 + (hip - .09) * .5, .012)))
            j["foot" + s] = ("shin" + s, m((hx * 1.16, .09, -.012)))
        super().__init__(j)
        for name, x, z in (("F", 0, .06), ("B", 0, -.06), ("L", .08, 0), ("R", -.08, 0)):
            self.add("skirt." + name, "hips", (x, hip + .10, z))
        self.arm_dir = d
        self.leg_len = hip - .09
        self.arm_len = .5 * arm
        self.height = up(1.355) + .06 * neck + .275         # crown of the bare head
        self.stance = {}
        use(self)

    def grip(self, side="R"):
        """Centre of the closed fist."""
        k = 1 if side == "L" else -1
        return self["hand." + side] + Vector((self.arm_dir.x * k, self.arm_dir.y, 0)) * .068


# HUMANOID POSE KEYS (everything optional; missing keys come from the clip's base pose)
#   hips=(left, up, fwd)          metres, body offset
#   hips_r, spine, chest, neck, head = (pitch, yaw, roll) degrees; +pitch bows forward,
#                                 +yaw turns to its left, +roll leans to its right
#   arm_L, arm_R=(out, up, fwd)   hand target from the shoulder, in ARM LENGTHS, in chest space
#   elbow_L, elbow_R=(out, up, fwd)  which way the elbow points
#   aim_L, aim_R=(out, up, fwd)   where the held weapon points (None: hand simply follows the arm)
#   edge_L, edge_R=(out, up, fwd) where the knuckles point (a sword's cutting edge)
#   foot_L, foot_R=(out, up, fwd) metres from the rest stance, on the ground plane
#   toe_L, toe_R                  foot pitch in degrees, + is toes down
#   splay_L, splay_R              foot turned out, degrees
#   shrug_L, shrug_R              shoulder raise, degrees
#   root_r=(pitch, yaw, roll), root=(left, up, fwd)   the whole figure (falling over)
#   free=0..1                     1 = feet keep their place relative to the hips (falls, leaps)
#   any other joint name=(pitch, yaw, roll)  e.g. jaw=(12, 0, 0)
BASE = dict(
    hips=(0, -.015, 0), hips_r=(0, 0, 0), spine=(2, 0, 0), chest=(0, 0, 0), neck=(0, 0, 0), head=(0, 0, 0),
    arm_L=(.42, -.82, .10), arm_R=(.42, -.82, .10), elbow_L=(.45, -.1, -1), elbow_R=(.45, -.1, -1),
    aim_L=None, aim_R=None, edge_L=None, edge_R=None,
    foot_L=(.02, 0, 0), foot_R=(.02, 0, 0), toe_L=0, toe_R=0, splay_L=10, splay_R=10, shrug_L=0, shrug_R=0,
    root=(0, 0, 0), root_r=(0, 0, 0), free=0.0,
)


def solve(rig: Humanoid, pose: dict) -> Poser:
    q = {**BASE, **rig.stance, **pose}
    p = Poser(rig)
    p.move("root", q["root"])
    p.rotate("root", *q["root_r"])
    p.move("hips", q["hips"])
    p.rotate("hips", *q["hips_r"])
    for j in ("spine", "chest", "neck", "head"):
        p.rotate(j, *q[j])
    chest = p.world_rot("chest")
    root = p.world_rot("root")
    for s, k in (("L", 1), ("R", -1)):
        side = lambda v: Vector((v[0] * k, v[1], v[2]))             # noqa: E731,B023
        p.rotate("shoulder." + s, roll=q["shrug_" + s] * k)
        a = "arm." + s
        target = p.world_pos(a) + chest @ side(q["arm_" + s]) * rig.arm_len
        p.ik(a, "forearm." + s, "hand." + s, target, chest @ side(q["elbow_" + s]), (0, 0, 1))
        aim, edge = q["aim_" + s], q["edge_" + s]
        if aim is not None:
            fore = p.world_rot("forearm." + s) @ side(rig.arm_dir)
            knuckles = chest @ side(edge) if edge is not None else fore
            p.aim("hand." + s, (0, 0, 1), side(rig.arm_dir), chest @ side(aim), knuckles)
        f = side(q["foot_" + s])
        ground = p.world_pos("root", rig["foot." + s] + f)
        loose = p.world_pos("hips", rig["foot." + s] + f - rig["hips"])
        turned = root @ turn(0, q["splay_" + s] * k, 0).to_quaternion()
        knee = turned @ Vector((0, 0, 1))
        toe = q["toe_" + s]
        # Rolling onto the toe or heel lifts the ankle, or the foot would sink.
        ground += root @ Vector((0, max(0, sin(radians(toe))) * .13 + max(0, sin(radians(-toe))) * .06, 0))
        p.ik("thigh." + s, "shin." + s, "foot." + s, ground.lerp(loose, q["free"]), knee, (0, 0, -1))
        p.set_world_rot("foot." + s, turned @ turn(toe, 0, 0).to_quaternion())
    hips_inv = p.world_rot("hips").inverted()
    swing = {s: hips_inv @ (p.world_rot("thigh." + s) @ Vector((0, -1, 0))) for s in "LR"}
    pitch = {s: np.degrees(np.arctan2(swing[s].z, -swing[s].y)) for s in "LR"}
    out = {s: np.degrees(np.arctan2(swing[s].x * (1 if s == "L" else -1), -swing[s].y)) for s in "LR"}
    if "skirt.F" in rig.names:
        front, back = max(pitch.values()), min(pitch.values())
        p.rotate("skirt.F", pitch=-max(0, front) * .82)
        p.rotate("skirt.B", pitch=-min(0, back) * .82)
        p.rotate("skirt.L", pitch=-pitch["L"] * .35, roll=max(0, out["L"]) * .8)
        p.rotate("skirt.R", pitch=-pitch["R"] * .35, roll=-max(0, out["R"]) * .8)
    for j in rig.names:
        if j in q and j not in BASE:
            p.rotate(j, *q[j])
    return p


# --------------------------------------------------------------------------- clips
class Clip:
    """pose(t) -> pose dict (or a solved Poser), t from 0 to 1.

    impact: when an attack connects. travel: metres walked per loop (drives cloth drag).
    """

    def __init__(self, seconds, pose, loop=True, impact=0.0, travel=0.0):
        self.seconds, self.pose, self.loop, self.impact, self.travel = seconds, pose, loop, impact, travel


def keys(seconds, frames, *, base=None, loop=False, impact=0.0):
    """A clip from key poses: [(time 0..1, {pose keys}), ...].

    Motion flows through the keys. End a key with "stop" to settle there (the top
    of a wind-up), or "hit" to arrive at full speed and stop dead (a landed blow).
    Each key only lists what changes from ``base``.
    """
    base = {**BASE, **(base or {})}
    full = [(f[0], {**base, **f[1]}, f[2] if len(f) > 2 else "") for f in frames]
    if loop and full[-1][0] < 1:
        full.append((1.0, full[0][1], full[0][2]))
    times = [f[0] for f in full]
    names = sorted({k for f in full for k in f[1]})
    lanes = {}
    for n in names:
        vals = [f[1].get(n, base.get(n, (0, 0, 0))) for f in full]
        if all(v is None for v in vals):
            continue
        some = next(v for v in vals if v is not None)
        lanes[n] = np.array([np.atleast_1d(some if v is None else v) for v in vals], float)

    def pose(t):
        i = max(0, min(len(times) - 2, int(np.searchsorted(times, t, side="right")) - 1))
        h = max(1e-6, times[i + 1] - times[i])
        u = min(1.0, max(0.0, (t - times[i]) / h))
        out = {}
        for n, v in lanes.items():
            def slope(k):
                if full[k][2] in ("stop", "hit"):
                    return 0 * v[0]
                if 0 < k < len(times) - 1:
                    return (v[k + 1] - v[k - 1]) / (times[k + 1] - times[k - 1])
                return (v[1] - v[-2]) / (times[1] + 1 - times[-2]) if loop else 0 * v[0]
            m0, m1 = slope(i) * h, slope(i + 1) * h
            if full[i + 1][2] == "hit":
                m1 = (v[i + 1] - v[i]) * 1.8
            x = ((2 * u**3 - 3 * u**2 + 1) * v[i] + (u**3 - 2 * u**2 + u) * m0
                 + (3 * u**2 - 2 * u**3) * v[i + 1] + (u**3 - u**2) * m1)
            out[n] = tuple(x) if len(x) > 1 else float(x[0])
        return out
    return Clip(seconds, pose, loop, impact)


def wave(t, cycles=1, shift=0.0):
    return sin(2 * pi * (t * cycles + shift))


def idle(rig, stance=None, seconds=2.6, breath=1.0, sway=1.0, look=8.0, extra=None):
    """Breathing, a weight shift and a glance. stance: this character's standing pose."""
    st = {**BASE, **rig.stance, **(stance or {})}

    def pose(t):
        b = wave(t, 1)
        w = wave(t, 1, .2)
        q = dict(st)
        q["hips"] = _add(st["hips"], (.010 * sway * w, .006 * breath * b - .004, 0))
        q["chest"] = _add(st["chest"], (-1.6 * breath * b, 1.5 * sway * w, 0))
        q["spine"] = _add(st["spine"], (0, 0, 1.2 * sway * w))
        q["head"] = _add(st["head"], (1.2 * breath * wave(t, 1, -.1), look * wave(t, 1, .35), 0))
        for s in "LR":
            q["arm_" + s] = _add(st["arm_" + s], (.012 * breath * b, .018 * breath * b, .008 * w))
            q["shrug_" + s] = st["shrug_" + s] + 2.0 * breath * b
        return {**q, **(extra(t) if extra else {})}
    return Clip(seconds, pose, True)


def walk(rig, stance=None, stride=1.0, seconds=.8, bob=.026, lean=5.0, sway=.018, arms=.36, twist=8.0, lift=.13,
         width=0.0, swing_L=1.0, swing_R=1.0, limp=0.0, extra=None):
    """Two planted steps per loop; feet never slide. stride: metres covered per loop.

    arms: how far hands swing. swing_L/R=0 keeps an arm in its stance (shield, staff, bow).
    limp 0..1 drags the right leg.
    """
    st = {**BASE, **rig.stance, **(stance or {})}
    stance_part = .58

    def foot(t, drag):
        t %= 1.0
        reach = stride * stance_part / 2
        if t < stance_part:
            u = t / stance_part
            z = reach - 2 * reach * u
            toe = -18 * (1 - smoothstep(0, .18, u)) + 34 * smoothstep(.68, 1, u)
            return (0, 0, z), toe * (1 - drag * .6)
        u = (t - stance_part) / (1 - stance_part)
        z = -reach + 2 * reach * smoothstep(0, 1, u)
        return (0, lift * sin(pi * u) ** 1.2 * (1 - .75 * drag), z), (34 * (1 - u) ** 1.5 - 18 * u ** 2) * (1 - drag * .6)

    def pose(t):
        q = dict(st)
        fl, tl = foot(t, 0)
        fr, tr = foot(t + .5, limp)
        q["foot_L"], q["toe_L"] = _add(st["foot_L"], (width, fl[1], fl[2])), tl
        q["foot_R"], q["toe_R"] = _add(st["foot_R"], (width, fr[1], fr[2])), tr
        c = cos(2 * pi * (t - .02))                      # +1: left foot forward
        up = -cos(4 * pi * (t - .04))                    # lowest just after each contact
        q["hips"] = _add(st["hips"], (sway * sin(2 * pi * (t - .02)), bob * up - bob * 1.1, 0))
        q["hips_r"] = _add(st["hips_r"], (lean * .4, -twist * .7 * c, 2.2 * sin(2 * pi * t) + 7 * limp * wave(t, 1, .1)))
        q["spine"] = _add(st["spine"], (lean * .6, twist * .5 * c, -1.5 * sin(2 * pi * t)))
        q["chest"] = _add(st["chest"], (1.2 * up, twist * .9 * c, 0))
        q["head"] = _add(st["head"], (-lean * .6 - 1.0 * up, -twist * .7 * c, 0))
        for s, k, keep in (("L", -1, swing_L), ("R", 1, swing_R)):
            fwd = arms * k * c * keep
            q["arm_" + s] = _add(st["arm_" + s], (-.05 * keep, .10 * abs(fwd) + .02 * up, fwd))
        return {**q, **(extra(t) if extra else {})}
    return Clip(seconds, pose, True, travel=stride)


def run(rig, stance=None, stride=2.9, seconds=.44, bob=.045, lean=13.0, arms=.40, twist=11.0, lift=.30, stance_part=.32,
        width=-.02, swing_L=1.0, swing_R=1.0, carry_L=None, carry_R=None, extra=None):
    """The travelling gait for anyone quick: a real run with a moment off the ground.

    carry_L / carry_R: hand position (out, up, fwd) while running; default is a bent, pumping arm.
    swing_L / swing_R: how much that arm pumps (0 for a shield, staff or bow arm).
    """
    st = {**BASE, **rig.stance, **(stance or {})}
    leg = rig.leg_len / .71

    def foot(t):
        t %= 1.0
        reach = min(stride * stance_part / 2, .46 * leg)
        if t < stance_part:
            u = t / stance_part
            return (0, 0, .05 + reach - 2 * reach * u), -14 * (1 - smoothstep(0, .25, u)) + 42 * smoothstep(.5, 1, u)
        u = (t - stance_part) / (1 - stance_part)
        z = .05 - reach + 2 * reach * smoothstep(.10, .95, u) - .10 * sin(pi * min(1, u * 2.2))
        return (0, lift * leg * sin(pi * u ** .72) ** 1.1, z), 42 + 26 * sin(pi * min(1, u * 1.6)) - 56 * smoothstep(.35, 1, u)

    def pose(t):
        q = dict(st)
        fl, tl = foot(t)
        fr, tr = foot(t + .5)
        q["foot_L"], q["toe_L"] = _add(st["foot_L"], (width, fl[1], fl[2])), tl
        q["foot_R"], q["toe_R"] = _add(st["foot_R"], (width, fr[1], fr[2])), tr
        q["splay_L"] = q["splay_R"] = 4
        c = cos(2 * pi * (t - .04))
        up = -cos(4 * pi * (t - stance_part / 2))
        q["hips"] = _add(st["hips"], (.010 * sin(2 * pi * t), bob * up - bob * .8, .02))
        q["hips_r"] = _add(st["hips_r"], (lean * .55, -twist * .8 * c, 3 * sin(2 * pi * t)))
        q["spine"] = _add(st["spine"], (lean * .45, twist * .7 * c, -2 * sin(2 * pi * t)))
        q["chest"] = _add(st["chest"], (2.0 * up, twist * 1.0 * c, 0))
        q["head"] = _add(st["head"], (-lean * .75 - 1.5 * up, -twist * .9 * c, 0))
        for s, k, keep, carry in (("L", -1, swing_L, carry_L), ("R", 1, swing_R, carry_R)):
            fwd = k * c * keep
            q["arm_" + s] = _add(carry or (.24, -.52, .16), (-.10 * max(0, fwd), .20 * max(0, fwd) + .10 * max(0, -fwd), arms * fwd))
            q["elbow_" + s] = (.35, -.25, -1)
        return {**q, **(extra(t) if extra else {})}
    return Clip(seconds, pose, True, travel=stride)


def hurt(rig, stance=None, seconds=.36, power=1.0):
    st = {**BASE, **rig.stance, **(stance or {})}
    k = power
    hit = dict(hips=_add(st["hips"], (0, -.03 * k, -.07 * k)), spine=_add(st["spine"], (-13 * k, 8 * k, 0)),
               chest=_add(st["chest"], (-9 * k, 8 * k, 4)), head=_add(st["head"], (15 * k, -10 * k, 0)),
               arm_L=_add(st["arm_L"], (.14, .14, .12)), arm_R=_add(st["arm_R"], (.14, .08, .02)),
               foot_R=_add(st["foot_R"], (.02, 0, -.10 * k)))
    return keys(seconds, [(0, {}), (.28, hit, "stop"), (1, {}, "stop")], base=st)


def dead(rig, stance=None, seconds=1.0, twist=0.0):
    """Knees give way, then it falls on its back and stays there."""
    st = {**BASE, **rig.stance, **(stance or {})}
    leg = rig.leg_len
    lie = dict(root=(0, .13, -leg * .55), root_r=(-86, twist, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-3, 4, 0),
               chest=(-4, 6, 0), head=(8, 28, 0), arm_L=(.86, -.25, -.12), arm_R=(.80, -.42, -.10),
               aim_L=(.3, .9, .1), aim_R=(.5, .8, .1), free=1.0, foot_L=(.13, .03, .03), foot_R=(.05, .16, .16),
               toe_L=20, toe_R=30, splay_L=35, splay_R=25)
    buckle = dict(hips=(0, -leg * .32, -.05), hips_r=(-8, 0, 0), spine=(-10, 0, 4), chest=(-10, 8, 0), head=(-14, 6, 0),
                  arm_L=(.6, -.35, .35), arm_R=(.7, -.35, .15), foot_L=(.06, 0, .06), foot_R=(.05, 0, -.05))
    return keys(seconds, [(0, {}), (.30, buckle), (.66, lie, "hit"), (.76, {**lie, "root": (0, .16, -leg * .55), "head": (0, 24, 0)}),
                          (.88, lie, "stop"), (1, lie, "stop")], base=st)


def _add(a, b):
    return tuple(x + y for x, y in zip(a, b))


# ------------------------------------------------------------------------- baking
def bake(rig, clip: Clip):
    """Sample a clip, run the dangles, and return (rotations [f, j, 4 xyzw], positions [f, j, 3])."""
    n = max(2, round(clip.seconds * FPS))
    count = n + 1
    steps = [i / n for i in range(count)]
    solved = []
    for t in steps:
        pose = clip.pose(t % 1.0 if clip.loop else t)
        solved.append(pose if isinstance(pose, Poser) else solve(rig, pose))
    for d in rig.dangles:
        _swing(rig, clip, solved, d)
    rot = np.zeros((count, len(rig.names), 4))
    pos = np.zeros((count, len(rig.names), 3))
    for f, p in enumerate(solved):
        for j, name in enumerate(rig.names):
            q = p.local[name]
            rot[f, j] = (q.x, q.y, q.z, q.w)
            parent = rig.parent[name]
            pos[f, j] = rig[name] - (rig[parent] if parent else Vector()) + p.shift[name]
    for f in range(1, count):       # keep neighbouring quaternions on the same side
        back = np.sum(rot[f] * rot[f - 1], axis=1) < 0
        rot[f, back] *= -1
    return rot, pos


def _swing(rig, clip, solved, d):
    """Verlet chain in world space, pinned to its parent and pulled to its sculpted shape."""
    names, pts = d["names"], d["points"]
    parent = rig.parent[names[0]]
    n = len(solved) - 1
    dt = clip.seconds / n
    wind = Vector((0, 0, -1)) * (clip.travel / max(.01, clip.seconds)) * 2.2 * d["drag"]
    gravity = Vector((0, -7.0, 0))
    offs = [b - a for a, b in zip(pts, pts[1:])]

    def pinned(p):
        q = p.world_rot(parent)
        base = p.world_pos(parent, pts[0] - rig[parent])
        out = [base]
        for o in offs:
            out.append(out[-1] + q @ o)
        return out, q
    cur, _ = pinned(solved[0])
    old = [v.copy() for v in cur]
    laps = 4 if clip.loop else 1
    for lap in range(laps):
        for f in range(n if clip.loop else n + 1):
            goal, q = pinned(solved[f])
            for _ in range(2):
                for i in range(1, len(cur)):
                    v = (cur[i] - old[i]) * d["damp"]
                    old[i] = cur[i].copy()
                    cur[i] = cur[i] + v + (gravity + wind) * (dt / 2) ** 2
                    cur[i] = cur[i].lerp(goal[i], 1 - (1 - d["stiff"]) ** (dt * 12))
                cur[0] = goal[0].copy()
                back = q @ Vector((0, 0, -1))
                for i in range(1, len(cur)):
                    want = (goal[i] - goal[i - 1]).normalized()
                    dirn = (cur[i] - cur[i - 1]).normalized()
                    away = np.degrees(np.arcsin(max(-1, min(1, dirn.dot(back) - want.dot(back) * 0))))
                    rest = np.degrees(np.arcsin(max(-1, min(1, want.dot(back)))))
                    lo, hi = rest + d["limit"][0], rest + d["limit"][1]
                    if not lo <= away <= hi:
                        flat = (dirn - back * dirn.dot(back)).normalized()
                        a = radians(min(hi, max(lo, away)))
                        dirn = flat * cos(a) + back * sin(a)
                    cur[i] = cur[i - 1] + dirn * offs[i - 1].length
            if lap == laps - 1:
                qp = q
                for i, name in enumerate(names):
                    dirn = (cur[i + 1] - cur[i]).normalized()
                    rest_world = qp @ offs[i].normalized()
                    delta = rest_world.rotation_difference(dirn)
                    w = delta @ qp
                    solved[f].local[name] = qp.inverted() @ w
                    qp = w
    if clip.loop:
        for name in names:
            solved[n].local[name] = solved[0].local[name].copy()
