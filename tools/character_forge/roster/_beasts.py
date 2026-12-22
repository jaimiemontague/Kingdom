"""Shared by the beasts (wolf, spider): lofted trunks you can plant hair on, locks, bristles, claws and planted-foot paths."""
from math import atan2, cos, degrees, pi, radians, sin

import numpy as np
from mathutils import Vector

from kit import mix, spline
from rig import Clip, keys


class Trunk:
    """A body lofted along a path that remembers its own surface, so hair, eyes and scars can be rooted on it.

    rows: (position, side radius, up radius, down radius), from tail to nose, always gaining z.
    Angles are degrees around the path: 0 = top, 90 = its left (+X), -90 = its right, 180 = underneath.
    """

    def __init__(self, rows, per=3):
        self.rows = spline([(*p, a, b, c) for p, a, b, c in rows], per)
        self.last = len(self.rows) - 1

    def t(self, z):
        """The t (0 = first row, 1 = last) at that z."""
        return float(np.interp(z, self.rows[:, 2], np.arange(self.last + 1) / self.last))

    def frame(self, t):
        """Centre, tangent, left, up and the three radii at t."""
        x = min(max(t, 0), 1) * self.last
        i = min(int(x), self.last - 1)
        q = self.rows[i] + (self.rows[i + 1] - self.rows[i]) * (x - i)
        a, b = self.rows[max(0, i - 1)], self.rows[min(self.last, i + 2)]
        tangent = Vector(b[:3] - a[:3]).normalized()
        up = Vector((0, 1, 0))
        if abs(tangent.y) > .95:
            up = Vector((0, 0, 1))
        up = (up - tangent * up.dot(tangent)).normalized()
        return Vector(q[:3]), tangent, up.cross(tangent), up, q[3:]

    def on(self, t, angle, sink=0.0):
        """Surface point, outward direction and tangent. sink: fraction of the radius to go inside."""
        c, tangent, left, up, (side, top, low) = self.frame(t)
        x, y = sin(radians(angle)), cos(radians(angle))
        high = top if y >= 0 else low
        n = (left * (x / side) + up * (y / high)).normalized()
        return c + (left * (x * side) + up * (y * high)) * (1 - sink), n, tangent

    def where(self, p):
        """(z, angle) of a point on or near the surface: what a paint function needs to draw a marking."""
        c, _, left, up, (side, top, low) = self.frame(self.t(p[2]))
        d = Vector(p) - c
        y = d.dot(up)
        return p[2], degrees(atan2(d.dot(left) / side, y / (top if y >= 0 else low)))

    def mesh(self, s, color, bone, *, sides=20, shape=None, **kw):
        """shape(point, angle) -> radius multiplier: ribs, grooves, lumps."""
        verts, faces = [], []
        n = self.last + 1
        for i in range(n):
            c = self.frame(i / self.last)[0]
            for k in range(sides):
                p = self.on(i / self.last, 360 * k / sides)[0]
                verts.append(c + (p - c) * (shape(p, (360 * k / sides + 180) % 360 - 180) if shape else 1))
        for i in range(n - 1):
            for k in range(sides):
                j = (k + 1) % sides
                faces.append((i * sides + k, i * sides + j, (i + 1) * sides + j, (i + 1) * sides + k))
        faces += [tuple(range(sides)), tuple(range((n - 1) * sides, n * sides))]
        s.solid(verts, faces, color, bone, **{"crease": 80, **kw})


def flesh(s, points, color, bone, *, per=2, **kw):
    """A limb smoothed through (x, y, z, side radius, front radius) points."""
    s.limb([(q[:3], (q[3], q[4])) for q in spline(points, per)], color, bone, **{"crease": 80, **kw})


def soften(s, out, k):
    """Light what was just built like the skin it grows from (facing ``out``), so hair reads as a coat and not as shards."""
    n = (s._space[-1].to_3x3() @ Vector(out)).normalized()
    for part, flip in zip(s.parts[-len(s._flips):], s._flips):
        soft = part["normals"] * (1 - k) + np.array((-n.x if flip else n.x, n.y, n.z)) * k
        part["normals"] = soft / np.maximum(1e-6, np.linalg.norm(soft, axis=1, keepdims=True))


def lock(s, base, along, out, length, width, color, bone, *, tip=None, thick=.38, curl=0.0, bends=1, soft=.85, **kw):
    """One pointed lock of hair lying along ``along`` with its ridge towards ``out``. 6 triangles, 12 with bends=2.

    It takes the joint weights at its root, so it swings as one piece. curl lifts (+) or drops (-) the point.
    """
    base, along, out = Vector(base), Vector(along).normalized(), Vector(out)
    out = (out - along * out.dot(along)).normalized()
    side = along.cross(out)
    spine = lambda t: base + along * (length * t) + out * (curl * length * t * t)       # noqa: E731
    verts, faces = [base], []
    rings = ((.38, 1.0),) if bends == 1 else ((.26, .92), (.64, .84))
    for t, w in rings:
        c, w = spine(t), w * width / 2
        verts += [c - side * w, c + out * (2 * w * thick), c + side * w]
    verts.append(spine(1))
    for i in range(3):
        j = (i + 1) % 3
        faces += [(0, 1 + i, 1 + j), (len(verts) - 1, len(verts) - 4 + i, len(verts) - 4 + j)]
        if bends > 1:
            faces.append((1 + i, 1 + j, 4 + j, 4 + i))
    if callable(bone):
        fixed = bone(tuple(base))
        bone = lambda p: fixed                                              # noqa: E731
    fade = tip and (lambda p, c: mix(c, tip, max(0, min(1, (Vector(p) - base).dot(along) / length)) ** 1.4))
    s.solid(verts, faces, color, bone, paint=fade, **{"crease": 180, "edge": .3, **kw})
    soften(s, out, soft)


def bristle(s, base, along, out, length, radius, color, bone, *, soft=.7, **kw):
    """The cheapest hair there is (4 triangles), for bristles that come in hundreds."""
    base, d = Vector(base), Vector(along).normalized()
    x = d.orthogonal().normalized()
    y = d.cross(x)
    ring = [base + (x * cos(a) + y * sin(a)) * radius for a in (0, 2 * pi / 3, 4 * pi / 3)]
    s.solid([*ring, base + d * length], [(0, 1, 2), (0, 1, 3), (1, 2, 3), (2, 0, 3)], color, bone, **{"crease": 180, "edge": 0, **kw})
    soften(s, out, soft)


def spread(first, last, count):
    return [first + (last - first) * i / max(1, count - 1) for i in range(count)]


def claw(s, base, tip, radius, color, bone, *, bend=(0, 0, 0), sides=5, **kw):
    """A curved point: claws, teeth."""
    a, b = Vector(base), Vector(tip)
    s.limb([(a, radius), ((a + b) / 2 + Vector(bend), radius * .68), (b, radius * .06)], color, bone, sides=sides, **{"crease": 50, **kw})


def planted(t, *, duty, front, travel, lift, peak=.45, snap=.55):
    """(up, fwd) of a foot in a gait loop. It slides back at exactly ground speed while down (t < duty).

    front: forward offset where it lands. travel: metres per loop. peak: when in the swing it is highest.
    snap: how much ground speed it keeps when leaving and landing (0 = stops dead, 1 = perfectly matched).
    """
    t %= 1.0
    back = front - travel * duty
    if t < duty:
        return 0.0, front - travel * t
    u = (t - duty) / (1 - duty)
    m = -travel * (1 - duty) * snap
    z = (2*u**3 - 3*u**2 + 1) * back + (u**3 - 2*u**2 + u) * m + (3*u**2 - 2*u**3) * front + (u**3 - u**2) * m
    v = .5 * u / peak if u < peak else .5 + .5 * (u - peak) / (1 - peak)
    return lift * sin(pi * v) ** 1.25, z


def posed(solve, rig, seconds, frames, *, base, impact=0.0):
    """One-shot clip from key poses (see rig.keys) for a rig with its own solver."""
    lanes = keys(seconds, frames, base=base, impact=impact)
    return Clip(seconds, lambda t: solve(rig, lanes.pose(t)), False, impact)
