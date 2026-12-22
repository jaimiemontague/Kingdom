"""Shared by the townsfolk and the brigands: clothes that follow the body, rope, rags, fur, edged tools, two-handed grips."""
from math import atan2, cos, degrees, pi, radians, sin

import numpy as np
from mathutils import Matrix, Vector

from body import ARM, LEG, along, head_space
from kit import mix, smoothstep, spline, tint
from rig import BASE, Clip, Poser, chain, keys, solve


def noise(i, seed=0):
    """Repeatable scatter from 0 to 1."""
    x = sin(i * 127.1 + seed * 311.7) * 43758.5453
    return x - int(x) if x >= 0 else 1 + x - int(x)


# --------------------------------------------------------------- clothes that follow the body
class Surface:
    """The skin of a ``body`` shape: ``at(angle, y, lift)`` is the point there, 0 degrees in front, 90 on its left."""

    def __init__(self, rings, square=2.0):
        self.rings, self.square = sorted(rings), square

    def at(self, angle, y, lift=0.0):
        rows = self.rings
        i = max(0, min(len(rows) - 2, sum(r[0] <= y for r in rows) - 1))
        a, b = rows[i], rows[i + 1]
        t = min(1, max(0, (y - a[0]) / max(1e-6, b[0] - a[0])))
        x, z = sin(radians(angle)), cos(radians(angle))

        def radii(r):
            f, k = r[2] if isinstance(r[2], (tuple, list)) else (r[2], r[2])
            return r[1], f if z >= 0 else k
        (rx0, rz0), (rx1, rz1) = radii(a), radii(b)
        g = (abs(x) ** self.square + abs(z) ** self.square) ** (-1 / self.square)
        return Vector((x * g * (rx0 + (rx1 - rx0) * t + lift), y, z * g * (rz0 + (rz1 - rz0) * t + lift)))


def trunk(s, color, *, chest=.175, waist=.140, hips=.155, depth=.120, belly=0.0, neck=.062, square=2.35, colors=None, **kw):
    """Hips to neck like ``body.torso``, but it returns the Surface so straps and patches can lie on it."""
    r = s.rig
    h, c, n, sh = r["hips"].y, r["chest"].y, r["neck"].y, r["shoulder.L"].y
    rings = [(h - .10, hips * .72, depth * .80), (h - .03, hips, (depth * .92 + belly * .4, depth * 1.02)),
             (h + .05, (hips + waist) / 2, (depth * .88 + belly * .9, depth * .92)),
             (r["spine"].y + .02, waist, (depth * .86 + belly, depth * .84)),
             (c, chest * .93, (depth * .98 + belly * .5, depth * .95)), (c + (sh - c) * .55, chest, (depth * 1.06, depth * 1.03)),
             (sh, chest * .93, (depth * .92, depth * .98)), (sh + (n - sh) * .55, chest * .58, depth * .70),
             (n + .005, neck * 1.15, neck * 1.15)]
    s.body(rings, colors or color, chain("hips", "spine", "chest", soft=.06), sides=18, square=square, **{"fade": (.86, 1.06), **kw})
    return Surface(rings, square)


def over_shoulder(rig, k, x=.115, front=.112, back=.112, lift=0.0):
    """Strap waypoints that climb over the top of a shoulder, front to back. k: 1 left, -1 right."""
    y = rig["shoulder.L"].y
    return [Vector((x * k, y + .022 + lift, front)), Vector((x * k, y + .066 + lift, .050)), Vector((x * k, y + .076 + lift, -.010)),
            Vector((x * k, y + .058 + lift, -.070)), Vector((x * k, y + .004 + lift, -back))]


def strap(s, surface, color, path, *, width=.034, thick=.010, lift=.008, bone=None, steps=2, buckle=None, studs=None):
    """A belt laid over the body. path mixes (angle, y) or (angle, y, extra lift) on the surface with free Vectors
    (see ``over_shoulder``). buckle: a colour, or (colour, how far along)."""
    bone = bone or chain("hips", "spine", "chest", soft=.06)
    heart = Vector((0, s.rig["chest"].y + .06, 0))

    def at(p):
        if isinstance(p, Vector):
            return p, Vector((p.x * .6, p.y - heart.y, p.z * 1.4)).normalized()
        a = radians(p[0])
        return surface.at(p[0], p[1], lift + (p[2] if len(p) > 2 else 0)), Vector((sin(a), .12, cos(a))).normalized()

    def on(u):
        k = min(len(path) - 2, max(0, int(u * (len(path) - 1) + 1e-6)))
        f = u * (len(path) - 1) - k
        a, b = path[k], path[k + 1]
        if not isinstance(a, Vector) and not isinstance(b, Vector):
            a, b = (*a, 0)[:3], (*b, 0)[:3]
            return at(tuple(a[i] + (b[i] - a[i]) * f for i in range(3)))
        (p, n), (q, m) = at(a), at(b)
        return p.lerp(q, f), n.lerp(m, f).normalized()

    def frame(u):
        p, out = on(u)
        t = (on(min(1, u + .03))[0] - on(max(0, u - .03))[0]).normalized()
        return p, t, (out - t * out.dot(t)).normalized()

    def cloth(u, v):
        p, t, out = frame(u)
        return p + t.cross(out) * (v - .5) * width
    s.sheet(cloth, steps * (len(path) - 1), 1, thick, color, bone, crease=40)
    if buckle:
        col, u = buckle if isinstance(buckle, tuple) else (buckle, .5)
        p, t, out = frame(u)
        with s.at(p + out * thick * .6, matrix=Matrix((t, out.cross(t), out)).transposed().to_4x4()):
            s.box((0, 0, 0), (width * .95, width * 1.45, .012), col, bone, bevel=.004)
            s.box((0, 0, .006), (width * .45, width * .85, .008), tint(color, .5), bone, bevel=.002)
    for i in range(studs[1] if studs else 0):
        p, t, out = frame((i + .5) / studs[1])
        stud(s, p + out * thick * .5, out, width * .20, studs[0], bone)


def patch(s, surface, color, angle, y, *, wide=26, high=.07, lift=.007, lean=0.0, bone=None, thread=None):
    """A sewn-on patch with big stitches. wide in degrees, lean shifts the top sideways (degrees)."""
    bone = bone or chain("hips", "spine", "chest", soft=.06)
    fn = lambda u, v: surface.at(angle + (u - .5) * wide + lean * (v - .5), y + (v - .5) * high, lift)     # noqa: E731
    s.sheet(fn, 3, 2, .008, color, bone)
    for u, v, flat in ((.2, 0, 0), (.5, 0, 0), (.8, 0, 0), (.2, 1, 0), (.5, 1, 0), (.8, 1, 0), (0, .5, 1), (1, .5, 1)) if thread else ():
        p = fn(u, v)
        a = degrees_of(p)
        s.box(p + Vector((sin(radians(a)), 0, cos(radians(a)))) * .003, (.022, .006, .010) if flat else (.006, .022, .010), thread, bone, bevel=0, rot=(0, a, 0), ao=.3)


def degrees_of(p):
    return degrees(atan2(p[0], p[2]))


# --------------------------------------------------------------- rope, rags, fur
def rope(s, points, radius, color, bone, *, closed=False, twist=50, sides=4, **kw):
    """Twisted cord. The square section turns as it goes, which reads as strands."""
    pts = [Vector(p) for p in points]
    if closed:
        pts = pts + pts[:2]

    def front(i):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        side = t.orthogonal().normalized() if abs(t.y) > .9 else t.cross(Vector((0, 1, 0))).normalized()
        a = radians(twist * i)
        return side * cos(a) + t.cross(side) * sin(a)
    s.limb([(p, radius) for p in pts], color, bone, sides=sides, front=front, **{"crease": 20, **kw})


def loop_points(center, size, n=28, wobble=0.0):
    """Points of a level ring, for rope belts and chains."""
    rx, rz = size
    return [(center[0] + rx * sin(2 * pi * i / n), center[1] + wobble * cos(4 * pi * i / n), center[2] + rz * cos(2 * pi * i / n)) for i in range(n)]


def ragged(u, n, depth, seed=0):
    """How much of the hem is torn away at sheet column u (n columns)."""
    i = round(u * n)
    return depth * ((.55 if i % 2 else 0) + .45 * noise(i, seed))


def two_faced(s, fn, nu, nv, thickness, outer, inner, bone, *, rim=None, rim_at=None, loop=False, flip=None, **kw):
    """Cloth with a lining of another colour. fn(u, v) as in ``Sculpt.sheet``; rim_at(u, v) -> True paints the trim.

    loop joins the last column to the first without a seam: collars, shawls, sleeves. fn(0, v) and fn(1, v) must agree.
    flip swaps the two faces; loops running front, left, back need it, so it is on for them.
    """
    if loop if flip is None else flip:
        outer, inner = inner, outer
        painted_side = 1
    else:
        painted_side = 0
    p = np.array([[fn(i / nu, j / nv) for i in range(nu + 1)] for j in range(nv + 1)], float)
    du = np.gradient(p, axis=1)
    if loop:
        du[:, 0] = du[:, -1] = (p[:, 1] - p[:, -2]) / 2
    n = np.cross(du, np.gradient(p, axis=0))
    n /= np.maximum(1e-9, np.linalg.norm(n, axis=2, keepdims=True))
    w, o = nu + 1, (nu + 1) * (nv + 1)
    v = np.concatenate([(p + n * thickness / 2).reshape(-1, 3), (p - n * thickness / 2).reshape(-1, 3)])
    f, fc = [], []
    for j in range(nv):
        for i in range(nu):
            a, b, c, d = j * w + i, j * w + i + 1, (j + 1) * w + i + 1, (j + 1) * w + i
            painted = rim_at is not None and rim_at((i + .5) / nu, (j + .5) / nv)
            f += [(a, b, c, d), (o + d, o + c, o + b, o + a)]
            fc += [2 if painted and painted_side == side else side for side in (0, 1)]
    down, up = [j * w for j in range(nv + 1)], [j * w + nu for j in range(nv, -1, -1)]
    head_row, foot_row = list(range(nu, -1, -1)), [nv * w + i for i in range(nu + 1)]
    for row in (head_row, foot_row) if loop else (head_row, down, foot_row, up):
        for a, b in zip(row, row[1:]):
            f.append((a, b, o + b, o + a))
            fc.append(2 if rim else 0)
    s.solid(v, f, [outer, inner, rim or outer], bone, face_colors=fc, **{"crease": 60, **kw})


def deep_hood(s, color, *, trim, lining, scale=1.0, slouch=0.0, wide=1.0, thickness=.018):
    """Hood with a shadowed, pointed opening that is closed at the nape and droops to a point behind. slouch: how far.

    Returns fn(u, v) -> point in head space (u .5 is the middle of the back, v 0 the brow) for patches and stitches.
    """
    k = slouch
    rim = [(0, .272, .190), (.066, .252, .196), (.114, .206, .190), (.138, .145, .180), (.142, .080, .170), (.130, .020, .160), (.112, -.030, .150), (.095, -.066, .142)]
    side = [(0, .272, .190), (.080, .335, .120), (.142, .326, .050), (.180, .262, .015), (.192, .175, .000), (.188, .085, -.004), (.178, .005, -.006), (.168, -.060, -.006)]
    back = [(0, .272, .190), (0, .372, .130), (0, .420, .030), (0, .398, -.080 - .015 * k), (0, .322 - .018 * k, -.205 - .062 * k), (0, .185, -.222 - .004 * k), (0, .060, -.198), (0, -.050, -.176)]
    round_off = (.74, .74, .74, .70, .62 - .10 * k, .72, .74, .74)
    middle = [(.76 * a[0], .42 * a[1] + .58 * b[1], a[2] + q * (b[2] - a[2])) for a, b, q in zip(side, back, round_off)]
    left = [rim, side, middle, back]
    columns = [np.array(c) * (wide, 1, 1) for c in left] + [np.array(c) * (-wide, 1, 1) for c in (middle, side, rim)]
    nu, nv = 18, 9
    rows = [spline([spline(c, 9)[round(63 * j / nv)] for c in columns], 3) for j in range(nv + 1)]

    def shell(u, v):
        x, y, z = rows[round(v * nv)][round(u * nu)]
        crease = .010 * sin(11 * v + 9 * abs(u - .5)) * sin(pi * v) * sin(pi * u)
        return Vector((x * (1 + crease * 3), y + crease, z - crease))
    with head_space(s, scale):
        two_faced(s, shell, nu, nv, thickness, color, lining, "head", flip=True, rim=trim, rim_at=lambda u, v: u < .06 or u > .94, crease=65, fade=(.85, 1.08))

    def between(u, v):
        i, j = min(int(u * nu), nu - 1), min(int(v * nv), nv - 1)
        near, far = (shell(i / nu, q / nv).lerp(shell((i + 1) / nu, q / nv), u * nu - i) for q in (j, j + 1))
        return near.lerp(far, v * nv - j)
    return between


def torn_cape(s, color, lining, *, trim=None, top=None, hem=.30, width=(.18, .30), back=(.13, .22), columns=14, tear=.12, folds=5, depth=.028, thickness=.016,
              joints=4, stiff=.35, drag=1.0, limit=(-6, 60), prefix="cape", bone="chest", seed=0, rows=9):
    """Cloak with a shredded hem on its own swinging joints."""
    r = s.rig
    top = r["shoulder.L"].y + .045 if top is None else top
    z = lambda t: -(back[0] + (back[1] - back[0]) * t)              # noqa: E731
    pts = [(0, top + (hem - top) * i / joints, z(i / joints)) for i in range(joints + 1)]
    names = r.dangle(prefix, bone, pts, stiff=stiff, drag=drag, limit=limit)

    def cloth(u, v):
        a = (u - .5) * 2
        w = width[0] + (width[1] - width[0]) * smoothstep(0, 1, v * .75 + .12)
        wrap = .080 * (1 - v * .7) * abs(a) ** 2.4 * (1.7 - v)
        fold = depth * smoothstep(0, .5, v) * cos(a * pi * folds / 2)
        torn = ragged(u, columns, tear, seed) * smoothstep(.55, 1, v)
        return a * w, top + (hem - top) * v - .02 * a * a * (1 - v) + torn, z(v) + wrap + fold
    two_faced(s, cloth, columns, rows, thickness, color, lining, chain(bone, *names, soft=.05), rim=trim, fade=(.80, 1.06), ao=.5,
              rim_at=(lambda u, v: v > .89) if trim else None)
    return names


def shag(s, fn, clumps, color, tip, bone, *, depth=.022, jag=.34, seed=0, shadow=.42):
    """One tier of thick fur all the way round: wedge-shaped clumps with uneven tips. Stack several, top tier last out.

    fn(u, v) -> point: u once round (0 is the front), v from the roots (0) to the hem (1, tips run a little past it).
    """
    n = 2 * clumps
    verts, faces, fc = [], [], []
    for c in range(n):
        a = 2 * pi * (c + .7 * (noise(c, seed) - .5)) / n
        out = Vector((sin(a), 0, cos(a)))
        u = (a / (2 * pi)) % 1
        long = c % 2 == 0
        end = 1 + jag * (noise(c, seed + 1) - .25) if long else .62 + .15 * noise(c, seed + 1)
        push = depth * (.75 + .5 * noise(c, seed + 2)) if long else -depth * .55
        verts += [Vector(fn(u, 0)), Vector(fn(u, end * .52)) + out * push, Vector(fn(u, end)) + out * push * (.55 if long else 1), Vector(fn(u, .40)) - out * depth * 1.8]
    for c in range(n):
        d = (c + 1) % n
        for k in range(4):
            j = (k + 1) % 4
            faces.append((4 * c + k, 4 * d + k, 4 * d + j, 4 * c + j))
            fc.append((0, 1, 2, 2)[k])
    s.solid(verts, faces, [tint(color, .92), tip, tint(color, shadow)], bone, face_colors=fc, crease=34, ao=.7, edge=1.2)


def profile(rows):
    """Turn [(v, radius, height), ...] into fn(u, v) for ``shag``: fur round a limb or a shoulder."""
    v, r, y = (np.array(c, float) for c in zip(*rows))
    return lambda u, q: (np.interp(q, v, r) * sin(2 * pi * u), np.interp(q, v, y), np.interp(q, v, r) * cos(2 * pi * u))


def stud(s, p, out, size, color, bone):
    """Cheap domed nail head."""
    p, out = Vector(p), Vector(out).normalized()
    s.limb([(p - out * size * .4, size), (p + out * size * .35, size * .85), (p + out * size * .75, size * .3)], color, bone, sides=5, front=out.orthogonal(), crease=20, ao=.5)


def nape_hair(s, color, *, low=.010, high=.205, spread=1.0, thick=.022):
    """Hair on the back and sides of the head, for anyone whose hat stops at the ears."""
    with head_space(s):
        def shell(u, v):
            a = radians(86 + 188 * u)
            k = spread * (1 + .035 * v * cos(12 * pi * u))
            y = high + (low - high) * v + .5 * ragged(u, 12, .070, 9) * v ** 3
            return (.150 + .012 * sin(pi * v)) * k * sin(a), y, -.004 + (.168 - .036 * v * v) * k * cos(a)
        s.sheet(shell, 12, 4, thick, color, "head", crease=70, fade=(.8, 1.1), ao=.6)


# --------------------------------------------------------------- tools and weapons
def edged(s, rows, thick, color, edge, bone, *, bright=.70, flip=1):
    """Axe bits and cleavers. rows = [(z, back, edge) or (z, back, edge, thickness), ...] along the haft;
    back and edge are distances towards the knuckles (flip=-1 for the other side)."""
    v, f, fc = [], [], []
    for row in rows:
        z, a, e = row[:3]
        t = (row[3] if len(row) > 3 else thick) / 2
        m = a + (e - a) * bright
        v += [(t, -a * flip, z), (t * .62, -m * flip, z), (0, -e * flip, z), (-t * .62, -m * flip, z), (-t, -a * flip, z)]
    for i in range(len(rows) - 1):
        for k in range(5):
            j = (k + 1) % 5
            f.append((5 * i + k, 5 * i + j, 5 * i + 5 + j, 5 * i + 5 + k))
            fc.append(1 if k in (1, 2) else 0)
    f += [tuple(range(5)), tuple(range(5 * len(rows) - 5, 5 * len(rows)))]
    s.solid(v, f, [color, edge], bone, face_colors=fc + [0, 0], crease=14, edge=.5)


def slab(s, points, color, bone, **kw):
    """Tapering bar with flat faces. point = (pos, (half thickness, half height))."""
    s.limb(points, color, bone, sides=8, square=14, **{"front": (0, 0, 1), "crease": 30, **kw})


# --------------------------------------------------------------- arms, legs, faces
def sleeve(s, color, *, radius=.054, start=0.0, end=1.05, which="LR", bulk=1.0, wrist=.036, shape=None, **kw):
    """Arm or sleeve whose shoulder starts inside the chest, so lifting it never opens a gap.

    start, end: 0 shoulder, 1 elbow, 2 wrist.
    """
    r = s.rig
    rows = [(.10, 1.14), (.34, 1.10), (.62, .98), (.88, .92), (1.0, .93), (1.18, 1.0), (1.45, .94), (1.8, .78), (2.0, .73)]
    a, sh = r["arm.L"], r["shoulder.L"]
    pts = [(sh.lerp(a, .42) + Vector((0, -.010, 0)), radius * 1.02 * bulk), (sh.lerp(a, .86) + Vector((0, .002, 0)), radius * 1.16 * bulk)]
    if start:
        pts = []
    ts = [q for q in rows if start <= q[0] < end - .02]
    if end < 2:
        k = next(q for q in rows if q[0] >= end - .02)[1]
        ts.append((end, k))
    pts += [(along(r, ARM, q), max(wrist if q > 1.6 else 0, radius * k * (bulk if q < 1.75 else 1))) for q, k in ts]
    with s.side(which):
        s.limb(pts, color, chain("shoulder.L", *ARM, soft=.05), sides=12, shape=shape, **kw)


def eyelids(s, color, *, y=.177, drop=0.0, scale=1.0, wide=1.0):
    """Upper lids that take the stare out of ``body.head``. drop > 0 lowers the inner corners: a scowl."""
    with head_space(s, scale):
        for k in (-1, 1):
            s.limb([((.026 * k * wide, y - .003 - drop, .137), .006), ((.053 * k * wide, y + .003 - drop * .3, .143), .0105), ((.082 * k * wide, y - .006 + drop * .3, .127), .007)], color, "head", sides=6)


def shin_wraps(s, color, *, start=1.18, end=1.86, radius=.060, turns=5, which="LR"):
    """Cloth strips wound round the shin, each turn overlapping the next."""
    r = s.rig
    rows, cols = [], []
    for i in range(turns):
        t0, step = start + (end - start) * i / turns, (end - start) / turns
        k = radius * (1 - .20 * i / turns)
        rows += [(along(r, LEG, t0), k * .93), (along(r, LEG, t0 + step * .14), k * 1.06), (along(r, LEG, t0 + step * .96), k * 1.0)]
        shade = mix(color, "#6a5237", .22 * (i % 2))
        cols += [tint(shade, .6), shade, tint(shade, .6)]
    with s.side(which):
        s.limb(rows, cols[:-1], "shin.L", sides=11, crease=30)


def hem(prefix="skirt"):
    """Like ``rig.skirt`` but the front and back panels are wide, so a running thigh never pokes through a short tunic."""
    def weights(p):
        a = degrees_of(p) % 360
        names = [f"{prefix}.F", f"{prefix}.L", f"{prefix}.B", f"{prefix}.R"]
        k = int(a // 90)
        f = (a % 90) / 90
        return names[k], names[(k + 1) % 4], smoothstep(.55, 1, f) if k % 2 == 0 else smoothstep(0, .45, f)
    return weights


def swing_free(s, first):
    """Give the tunic the wide front and back panels of ``hem``."""
    w = hem()
    for part in s.parts[first:]:
        part["skin"] = [w(tuple(p)) for p in part["pos"]]


def calm(s, first, ao=.4):
    """Soften the contact shading on every part made since index ``first``; keeps a face bright under a brim."""
    for part in s.parts[first:]:
        part["ao"] *= ao


def beard(s, color, *, length=.10, tip=None, locks=11, spread=1.0, seed=0, moustache=None, scale=1.0, droop=.05, shell=(14, 5)):
    """Full beard: a solid shell over the jaw, then separate locks, longest at the chin. moustache: its colour."""
    tip = tip or color
    with head_space(s, scale):
        def jaw(u, v):
            a = radians(-104 + 208 * u)
            top = .050 + .115 * smoothstep(22, 82, abs(degrees(a)))
            y = top + (-.030 - length * .45 * max(0, cos(a)) - top) * v
            k = (1.075 + .05 * sin(v * pi) - .28 * v ** 3) * spread
            return (.130 * k * sin(a), y, -.004 + .148 * k * cos(a))
        s.sheet(jaw, *shell, .020, color, "head", crease=60, fade=(.75, 1.1), ao=.6)
        for row in (0, 1):
            for i in range(locks - row):
                a = radians(-90 + 180 * (i + .5 * row) / (locks - 1) + 8 * (noise(i, seed + row) - .5))
                front = max(0, cos(a)) ** 1.5
                y = .066 - .040 * row + .085 * (1 - front) * (1 - row * .5)
                out = Vector((sin(a), 0, cos(a)))
                p = Vector((.130 * spread * sin(a), y, .145 * cos(a)))
                ln = length * (.45 + .75 * front) * (.85 + .3 * noise(i, seed + 3)) * (1 if row else .75) + .03
                pull = Vector((-.22 * p.x * front, 0, 0))
                shade = .85 + .35 * noise(i, seed + 4)
                s.limb([(p, (.026, .008)), (p + out * .014 + Vector((0, -ln * .30, 0)), (.029, .016)), (p + out * .018 + pull * .5 + Vector((0, -ln * .65, 0)), (.021, .014)), (p + out * .010 + pull + Vector((0, -ln, 0)), .004)],
                       [tint(color, shade), tint(color, shade), tint(tip, shade)], "head", sides=5, front=out, ao=.5, crease=75)
        if moustache:
            for k in (-1, 1):
                s.limb([((.002 * k, .083, .158), (.013, .014)), ((.038 * k, .074, .160), (.021, .017)), ((.076 * k, .048, .140), (.018, .014)), ((.098 * k, .048 - droop, .118), .003)],
                       moustache, "head", sides=7, front=(0, 0, 1), ao=.4)


# --------------------------------------------------------------- motion
def after(clip, fix):
    """Run fix(poser, t) on every solved frame: grips, dropped weapons, a hat that rolls away."""
    def pose(t):
        p = clip.pose(t)
        p = p if isinstance(p, Poser) else solve(after.rig, p)
        fix(p, t)
        return p
    return Clip(clip.seconds, pose, clip.loop, clip.impact, clip.travel)


def both_hands(rig, clip, gap, hold=1.0, lead="R"):
    """Close the other fist round the haft, ``gap`` metres up it (towards the point) from the lead hand.

    hold: 0..1 or a function of clip time; 0 leaves the arm where the pose put it.
    """
    after.rig = rig
    other = "L" if lead == "R" else "R"
    k = 1 if other == "L" else -1
    knuckles = Vector((rig.arm_dir.x * k, rig.arm_dir.y, 0))
    a, b, c = (n + other for n in ("arm.", "forearm.", "hand."))

    def fix(p, t):
        w = hold(t) if callable(hold) else hold
        if w <= 0:
            return
        q = p.world_rot("hand." + lead)
        haft = (q @ Vector((0, 0, 1))).normalized()
        spot = p.world_pos("hand." + lead, rig.grip(lead) - rig["hand." + lead]) + haft * (gap(t) if callable(gap) else gap)
        free_wrist, free_rot = p.world_pos(c), p.world_rot(c)
        elbow = p.world_pos(b)
        pole = elbow - (p.world_pos(a) + free_wrist) / 2
        if pole.length < .02:
            pole = Vector((k * .5, -1, -.3))
        wrist = spot
        for _ in range(3):
            reach = wrist - p.world_pos(b)
            flat = reach - haft * reach.dot(haft)
            flat = flat.normalized() if flat.length > 1e-4 else haft.orthogonal()
            wrist = spot - flat * .068
            p.ik(a, b, c, free_wrist.lerp(wrist, w), pole, (0, 0, 1))
        p.aim(c, (0, 0, 1), knuckles, haft, flat)
        p.set_world_rot(c, free_rot.slerp(p.world_rot(c), w))
    return after(clip, fix)


def fall_back(rig, seconds=1.0, height=.14, *, buckle=None, bounce=.03, **lie):
    """Like ``rig.dead``, but the resting pose can be adjusted: arms, legs, or panels of cloth that should drape."""
    st = {**BASE, **rig.stance}
    leg = rig.leg_len
    end = {**dict(root=(0, height, .25), root_r=(-87, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-2, 4, 0), chest=(-3, 6, 0), head=(6, 26, 0),
                  arm_L=(.86, -.25, .02), arm_R=(.80, -.42, .02), elbow_L=(.2, 1, -.1), elbow_R=(.2, -1, -.1), aim_L=(.3, .9, .1), aim_R=(.5, .8, .1), edge_L=None, edge_R=None,
                  free=1.0, foot_L=(.13, .03, .0), foot_R=(.05, .16, .12), toe_L=20, toe_R=30, splay_L=35, splay_R=25), **lie}
    knees = {**dict(hips=(0, -leg * .32, -.05), hips_r=(-8, 0, 0), spine=(-10, 0, 4), chest=(-10, 8, 0), head=(-14, 6, 0),
                    arm_L=(.6, -.35, .35), arm_R=(.7, -.35, .15), foot_L=(.06, 0, .06), foot_R=(.05, 0, -.05)), **(buckle or {})}
    x, y, z = end["root"]
    up = {**end, "root": (x, y + bounce, z)}
    return keys(seconds, [(0, {}), (.30, knees), (.66, end, "hit"), (.76, up), (.88, end, "stop"), (1, end, "stop")], base=st)


def fall_front(rig, seconds=1.0, height=.15, *, bounce=.03, **lie):
    """Drops to the knees, then flat on the face: for anyone with a load on the back."""
    st = {**BASE, **rig.stance}
    leg = rig.leg_len
    end = {**dict(root=(0, height, -.70), root_r=(86, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-3, 3, 0), chest=(-4, 4, 0), head=(-22, 52, 0),
                  arm_L=(.62, .62, .02), arm_R=(.95, -.10, .04), elbow_L=(1, .1, -.1), elbow_R=(.3, -1, -.1), aim_L=(.2, .9, .1), aim_R=(.3, .9, .1), edge_L=None, edge_R=None,
                  free=1.0, foot_L=(.10, .03, -.02), foot_R=(.04, .10, -.03), toe_L=62, toe_R=62, splay_L=20, splay_R=20), **lie}
    knees = dict(hips=(0, -leg * .46, .06), hips_r=(6, 0, 0), spine=(10, 0, 3), chest=(10, 6, 0), head=(12, 6, 0), arm_L=(.45, -.60, .45), arm_R=(.6, -.6, .30),
                 foot_L=(.05, 0, -.20), foot_R=(.05, 0, -.26), toe_L=50, toe_R=50)
    x, y, z = end["root"]
    up = {**end, "root": (x, y + bounce, z)}
    return keys(seconds, [(0, {}), (.34, knees), (.68, end, "hit"), (.78, up), (.90, end, "stop"), (1, end, "stop")], base=st)


def place(p, joint, pos, rot, w):
    """Slide a joint from wherever it is to a world position and rotation (a dropped tool, a lost hat)."""
    if w <= 0:
        return
    here, turned = p.world_pos(joint), p.world_rot(joint)
    parent = p.rig.parent[joint]
    want = here.lerp(Vector(pos), w)
    p.shift[joint] = p.world_rot(parent).inverted() @ (want - p.world_pos(parent)) - (p.rig[joint] - p.rig[parent])
    p.set_world_rot(joint, turned.slerp(rot, w))


def keep_above(p, joint, points, floor=.012, rest=False):
    """Lift a loose joint until none of ``points`` (sculpt offsets from it) is under the ground. rest: lower it to the ground too."""
    low = min(p.world_pos(joint, q).y for q in points)
    if low < floor or rest:
        parent = p.rig.parent[joint]
        p.shift[joint] = p.shift[joint] + p.world_rot(parent).inverted() @ Vector((0, floor - low, 0))


def ramp(a, b):
    """0 before a, 1 after b, smooth between. ``ramp(.0, .2)`` or falling with a > b."""
    return (lambda t: smoothstep(a, b, t)) if a < b else (lambda t: 1 - smoothstep(b, a, t))
