"""Shared by the beasts (wolf, spider): lofted trunks you can plant fur on, fur tufts, claws and planted-foot paths."""
from math import cos, pi, radians, sin

from mathutils import Vector

from kit import spline
from rig import Clip, keys


class Trunk:
    """A body lofted along a path that remembers its own surface, so fur and spikes can be rooted on it.

    rows: (position, side radius, up radius, down radius), from tail to nose.
    Angles are degrees around the path: 0 = top, 90 = its left (+X), 180 = underneath.
    """

    def __init__(self, rows, per=3):
        self.rows = spline([(*p, a, b, c) for p, a, b, c in rows], per)
        self.last = len(self.rows) - 1

    def frame(self, t):
        """Centre, tangent, left, up and the three radii at t (0 = first row, 1 = last)."""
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
        p = left * (x * side) + up * (y * high)
        n = (left * (x / side) + up * (y / high)).normalized()
        return c + p * (1 - sink), n, tangent

    def mesh(self, s, colors, bone, paint, *, sides=20, shape=None, **kw):
        """paint(angle, t) -> index into colors, angle from -180 to 180."""
        verts, faces, fc = [], [], []
        n = self.last + 1
        for i in range(n):
            c = self.frame(i / self.last)[0]
            for k in range(sides):
                p = self.on(i / self.last, 360 * k / sides)[0]
                g = shape(360 * k / sides, i / self.last) if shape else 1
                verts.append(c + (p - c) * g)
        for i in range(n - 1):
            for k in range(sides):
                j = (k + 1) % sides
                faces.append((i * sides + k, i * sides + j, (i + 1) * sides + j, (i + 1) * sides + k))
                a = 360 * (k + .5) / sides
                fc.append(paint(a - 360 if a > 180 else a, (i + .5) / (n - 1)))
        for row in (0, n - 1):
            faces.append(tuple(range(row * sides, (row + 1) * sides)))
            fc.append(fc[0] if row == 0 else fc[-1])
        s.solid(verts, faces, colors, bone, face_colors=fc, **{"crease": 60, **kw})


def tuft(s, base, along, out, length, width, color, bone, *, tip=None, thick=.4, curl=0.0, crease=24, **kw):
    """One lock of fur: a ridged wedge lying along ``along`` with its ridge towards ``out``.

    It follows the joint weights at its root, so it swings as one piece. curl lifts (+) or drops (-) the point.
    """
    base, along = Vector(base), Vector(along).normalized()
    out = Vector(out)
    out = (out - along * out.dot(along)).normalized()
    side = along.cross(out)
    verts = []
    for t, w, h in ((0, .50, .16), (.40, 1.0, 1.0)):
        c = base + along * (length * t) + out * (curl * length * t * t)
        verts += [c - side * (w * width / 2), c + out * (h * thick * width), c + side * (w * width / 2)]
    verts.append(base + along * length + out * (curl * length))
    faces = [(0, 1, 2), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5), (3, 4, 6), (4, 5, 6), (5, 3, 6)]
    if callable(bone):
        fixed = bone(tuple(base))
        bone = lambda p: fixed                                              # noqa: E731
    s.solid(verts, faces, [color, tip or color], bone, face_colors=[0, 0, 0, 0, 1, 1, 1], crease=crease, **kw)


def coat(s, trunk, bone, rows, *, rng, lift=.35, droop=.15, jitter=.18, sink=.12, curl=-.12, flow=-1):
    """Rows of overlapping locks on a trunk, like shingles.

    rows: (t, [angles], length, width, colour, tip colour). flow: -1 lies towards the tail, +1 towards the nose.
    """
    for t, angles, length, width, color, tip in rows:
        for a in angles:
            j = lambda k=jitter: 1 + rng.uniform(-k, k)                      # noqa: E731
            p, n, tangent = trunk.on(t + rng.uniform(-.008, .008), a + rng.uniform(-3, 3), sink)
            d = tangent * flow + n * lift * j() + Vector((0, -droop, 0)) + n.cross(tangent) * rng.uniform(-.12, .12)
            tuft(s, p, d, n, length * j(), width * j(.10), color, bone, tip=tip, curl=curl)


def spread(first, last, count):
    return [first + (last - first) * i / max(1, count - 1) for i in range(count)]


def both(*angles):
    """Mirror angles to both sides of the spine."""
    return [k * a for a in angles for k in ((1, -1) if a % 180 else (1,))]


def claw(s, base, tip, radius, color, bone, *, bend=(0, 0, 0), sides=5, **kw):
    """A curved point: claws, fangs, teeth, spikes."""
    a, b = Vector(base), Vector(tip)
    mid = (a + b) / 2 + Vector(bend)
    s.limb([(a, radius), (mid, radius * .68), (b, radius * .06)], color, bone, sides=sides, **{"crease": 50, **kw})


def spike(s, base, tip, radius, color, bone, *, sides=3, **kw):
    """The cheapest point there is (a plain cone): bristles that come in dozens."""
    a, b = Vector(base), Vector(tip)
    d = (b - a).normalized()
    x = d.orthogonal().normalized()
    y = d.cross(x)
    ring = [a + (x * cos(2 * pi * k / sides) + y * sin(2 * pi * k / sides)) * radius for k in range(sides)]
    s.solid([*ring, b], [tuple(range(sides)), *((k, (k + 1) % sides, sides) for k in range(sides))], color, bone, **{"crease": 80, **kw})


def decal(s, trunk, rows, columns, colors, bone, *, proud=.012, **kw):
    """A marking laid on a trunk, with its own thickness.

    rows: (t, middle angle, half width in degrees) along the marking. columns: a colour index per strip across it.
    """
    wide = len(columns)
    top = [[trunk.on(t, mid + (2 * i / wide - 1) * half, -proud / .25)[0] for i in range(wide + 1)] for t, mid, half in rows]
    verts = [p for row in top for p in row]
    faces, fc = [], []
    for j in range(len(rows) - 1):
        for i in range(wide):
            a = j * (wide + 1) + i
            faces.append((a, a + 1, a + wide + 2, a + wide + 1))
            fc.append(columns[i])
    last = (len(rows) - 1) * (wide + 1)
    rim = [*range(wide + 1), *(j * (wide + 1) + wide for j in range(1, len(rows))), *(last + i for i in range(wide - 1, -1, -1)),
           *(j * (wide + 1) for j in range(len(rows) - 2, 0, -1))]
    base = len(verts)
    for v in rim:                                       # the same outline, pushed inside the trunk
        j, i = divmod(v, wide + 1)
        t, mid, half = rows[j]
        verts.append(trunk.on(t, mid + (2 * i / wide - 1) * half, .05)[0])
    for k, v in enumerate(rim):
        n = (k + 1) % len(rim)
        faces.append((v, rim[n], base + n, base + k))
        fc.append(columns[0])
    faces.append(tuple(range(base, base + len(rim))))
    fc.append(columns[0])
    s.solid(verts, faces, colors, bone, face_colors=fc, **{"crease": 70, "ao": .4, **kw})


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


def posed(solve, rig, seconds, frames, *, base, impact=0.0, extra=None):
    """One-shot clip from key poses (see rig.keys) for a rig with its own solver."""
    lanes = keys(seconds, frames, base=base, impact=impact)
    return Clip(seconds, lambda t: solve(rig, {**lanes.pose(t), **(extra(t, lanes.pose(t)) if extra else {})}), False, impact)
