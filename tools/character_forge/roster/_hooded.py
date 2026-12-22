"""Shared tailoring for the hooded heroes (ranger and rogue): worn hoods, cowls, torn cloaks, wraps, mends, fur and straps."""
from math import cos, pi, radians, sin

import numpy as np
from mathutils import Vector

from body import head_point, head_space
from kit import M, ragged, rough, smoothstep, spline, tint, turn
from rig import chain, skirt, solve

SPINE = ("hips", "spine", "chest")


# ------------------------------------------------------------------------ cloth
def cloth(s, fn, nu, nv, thickness, colors, bone, *, pick=None, lining=None, inside=(0, 0, 0), closed=False, **kw):
    """Like ``Sculpt.sheet`` with a lining colour on the inner face, and ``closed`` to join u=1 back to u=0.

    inside: any point on the inner side, so the lining ends up on the right face.
    """
    colors = colors if isinstance(colors, list) else [colors]
    pick = pick or (lambda u, v: 0)
    w = nu if closed else nu + 1
    p = np.array([[tuple(fn(i / nu, j / nv)) for i in range(w)] for j in range(nv + 1)], float)
    du = np.roll(p, -1, 1) - np.roll(p, 1, 1) if closed else np.gradient(p, axis=1)
    n = np.cross(du, np.gradient(p, axis=0))
    n /= np.maximum(1e-9, np.linalg.norm(n, axis=2, keepdims=True))
    if np.sum(n * (p - np.array(inside, float))) < 0:
        n = -n
    v = np.concatenate([(p + n * thickness / 2).reshape(-1, 3), (p - n * thickness / 2).reshape(-1, 3)])
    o, back = w * (nv + 1), len(colors)
    f, fc = [], []
    for j in range(nv):
        for i in range(nu):
            k = (i + 1) % w
            a, b, c, d = j * w + i, j * w + k, (j + 1) * w + k, (j + 1) * w + i
            tone = pick((i + .5) / nu, (j + .5) / nv)
            f += [(a, b, c, d), (o + d, o + c, o + b, o + a)]
            fc += [tone, back if lining else tone]
    for row in (0, nv):
        for i in range(nu):
            a, b = row * w + i, row * w + (i + 1) % w
            f.append((a, b, o + b, o + a))
            fc.append(pick((i + .5) / nu, .001 if row == 0 else .999))
    for col in () if closed else (0, nu):
        for j in range(nv):
            a, b = j * w + col, (j + 1) * w + col
            f.append((a, b, o + b, o + a))
            fc.append(pick(.001 if col == 0 else .999, (j + .5) / nv))
    s.solid(v, f, colors + ([lining] if lining else []), bone, face_colors=fc, **{"crease": 55, **kw})


def sample(rows, v):
    """Row at v (0 to 1) of a table, blended between neighbours."""
    x = min(1.0, max(0.0, v)) * (len(rows) - 1)
    i = min(int(x), len(rows) - 2)
    return rows[i] + (rows[i + 1] - rows[i]) * (x - i)


def on(fn, u, v, lift, inside):
    """Point ``lift`` metres outside a surface fn(u, v)."""
    p = Vector(fn(u, v))
    n = (Vector(fn(u + .01, v)) - Vector(fn(u - .01, v))).cross(Vector(fn(u, v + .01)) - Vector(fn(u, v - .01))).normalized()
    return p + n * (lift if n.dot(p - Vector(inside)) > 0 else -lift)


def skirts(s, color, *, top, hem, waist, flare, lining, folds=7, depth=.07, torn=.08, notches=15, nu=32, nv=5, seed=0, **kw):
    """The tail of a tunic: open cloth from the waist that parts round the legs, lined so it can be seen from below."""
    def fn(u, v):
        a, k = 2 * pi * u, v ** .82
        g = 1 + depth * smoothstep(.08, .8, v) * (cos(folds * a + sin(2 * a + seed)) + .5 * rough((sin(a), cos(a), v * .5), .5, seed))
        y = top + (hem - top) * v + torn * ragged(u, notches, seed) * smoothstep(.65, 1, v)
        return (sin(a) * (waist[0] + (flare[0] - waist[0]) * k) * g, y, cos(a) * (waist[1] + (flare[1] - waist[1]) * k) * g)
    cloth(s, fn, nu, nv, .010, color, skirt(), closed=True, inside=(0, top, 0), lining=lining, **{"fade": (.78, 1.05), "dirt": 1.4, **kw})


def patch(s, fn, box, color, bone, *, inside=(0, 1.1, 0), lift=.011, thread="#94866a", stitches=3, size=.0032, columns=4):
    """A mend sewn over a surface with big uneven stitches. box = (u0, v0, u1, v1) on that surface; more columns follow deeper folds."""
    u0, v0, u1, v1 = box
    at = lambda a, b, up=lift: on(fn, u0 + (u1 - u0) * (a + .10 * sin(5 * b + u0 * 40)), v0 + (v1 - v0) * (b + .10 * sin(4 * a + v0 * 30)), up, inside)  # noqa: E731
    cloth(s, at, columns, 4, .007, color, bone, inside=inside)
    for i in range(stitches):
        t = (i + .5) / stitches
        for a0, b0, a1, b1 in ((t, .10, t + .05, -.12), (t, .90, t - .04, 1.12), (.10, t, -.12, t + .05), (.90, t, 1.12, t - .05)):
            s.limb([(at(a0, b0, lift + .006), size), (at(a1, b1, .005), size)], M.cloth(thread), bone, sides=4)


def tuft(s, points, r, color, bone, **kw):
    """One lock of hair or fur through points, thick near the root and drawn out to a tip."""
    n = len(points) - 1
    s.limb([(p, r * (.75 if i == 0 else 1 - .98 * (i / n) ** 1.8)) for i, p in enumerate(points)], color, bone, sides=4, **{"crease": 95, "grain": "y", **kw})


def fringe(s, locks, color):
    """Unwashed hair hanging out from under a hood (head space). lock = (x, length, sway)."""
    for x, ln, sway in locks:
        z = .143 - 4.2 * x * x
        tuft(s, [(x, .320, z - .034), (x + sway * .2, .311 - ln * .25, z + .008), (x + sway * .9, .311 - ln * .65, z + .010), (x + sway, .311 - ln, z + .003)],
             .0138, tint(color, .9 + 2 * abs(x)), "head", dirt=.6)


def pelt(s, fn, box, color, bone, *, cols=7, rows=4, length=.16, r=.017, inside=(0, 1.1, 0), seed=1):
    """A scrap of fur lying on a surface: rows of locks combed towards +v."""
    rng = np.random.default_rng(seed)
    u0, v0, u1, v1 = box
    for j in range(rows):
        for i in range(cols):
            a, b, c, k = rng.uniform(-.5, .5, 4)
            u, v = u0 + (u1 - u0) * (i + .5 + .5 * (j % 2) + .5 * a) / cols, v0 + (v1 - v0) * (j + .4 * b) / rows
            ln = length * (1 + .5 * k)
            tuft(s, [on(fn, u, v, .004, inside), on(fn, u + .014 * c, v + ln * .5, .024 + .010 * a, inside), on(fn, u + .040 * c, min(1.1, v + ln), .014, inside)],
                 r * (1 + .4 * a), tint(color, .62 + .42 * (b + .5) + .20 * j / rows), bone)


def cuff_fur(s, center, radius, color, bone, *, n=16, length=.06, up=False, seed=1):
    """Fur turned out over an edge: a ring of locks hanging down, or standing up."""
    rng = np.random.default_rng(seed)
    c, y = Vector(center), 1 if up else -1
    for i in range(n * 2):
        a, k, b = 2 * pi * (i + rng.uniform(-.3, .3)) / n, rng.uniform(.6, 1.3), rng.uniform(-.2, .2)
        way, side = Vector((sin(a), 0, cos(a))), Vector((cos(a), 0, -sin(a)))
        root = c + way * radius * .90 + Vector((0, -y * .012 * (i >= n), 0))
        tuft(s, [root, root + way * .022 + Vector((0, y * length * .35 * k, 0)), root + way * .012 + side * .02 * b + Vector((0, y * length * k, 0))],
             .013, tint(color, .62 + .30 * k + .15 * (i >= n)), bone)


def scar(s, face, path, color, *, scale=1.0, width=.0030):
    """An old welt lying on the face. face: the part ``body.head`` made for the skin; path: (x, y) points in head space."""
    skin = face["pos"][face["pos"][:, 2] > s.rig["head"].z + .02]
    pts = []
    for x, y in spline(path, 3):
        p = head_point(s, (x, y, 0), scale)
        d = np.hypot(skin[:, 0] - p.x, skin[:, 1] - p.y)
        near = np.argsort(d)[:4]
        w = 1 / (d[near] + 1e-4)
        pts.append((p.x, p.y, float((skin[near, 2] * w).sum() / w.sum())))
    n = len(pts) - 1
    s.limb([(p, (width * (.35 + sin(pi * i / n)), .0019)) for i, p in enumerate(pts)], color, "head", sides=6, crease=80, ao=.5, dirt=0)


# ------------------------------------------------------------------- hood and cowl
def hood_surface(rows, *, narrow=.80, peak=.03, fold=.065, folds=2.7, slump=.010, torn=.014, seed=0, per=3):
    """fn(u, v) for ``cloth``: arches from the face opening (v=0) to the back tip (v=1).

    row = (crown_y, crown_z, chin_y, chin_z, half_width, cheeks): cheeks pushes the sides back (-) or forward (+).
    fold and folds: depth and number of the creases that sweep from the crown down to the throat.
    slump: metres the old cloth sags out of shape. torn: metres frayed off the front edge.
    """
    grid = spline(rows, per)

    def surface(u, v):
        cy, cz, by, bz, w, cheek = sample(grid, v)
        t = (u - .5) * 2
        close = narrow + (1 - narrow) * smoothstep(.40, .70, v)       # the two halves join down the back
        a = pi * close * abs(t)
        g = (1 - cos(a)) / (1 - cos(pi * close))
        wave = sin(2 * pi * (folds * v - .60 * abs(t) + (.17 if t < 0 else 0)))
        crease = 1 + fold * smoothstep(.0, .16, v) * (1 - smoothstep(.75, 1, v)) * smoothstep(.10, .55, abs(t)) * (wave - .5 * abs(wave))
        lift = peak * max(0.0, 1 - abs(t) / .30) ** 1.6 * (1 - .6 * v)
        p = Vector((w * sin(a) * crease * (1 if t >= 0 else -1), cy + (by - cy) * g * crease + lift, cz + (bz - cz) * g + cheek * sin(pi * g)))
        sag = slump * rough(p, .10, seed) * (1 - smoothstep(.8, 1, v))
        p += Vector((p.x, p.y - .15, p.z)).normalized() * sag
        p.z -= torn * ragged(u, 13, seed) * (1 - smoothstep(0, .10, v))
        return p
    return surface


def hood(s, rows, color, *, lining, scale=1.0, nu=28, nv=16, thickness=.016, **shape):
    """A cloth hood with a frayed, sun-bleached front edge. Returns its surface (head space) so mends can follow it."""
    fn = hood_surface(rows, **shape)
    with head_space(s, scale):
        cloth(s, fn, nu, nv, thickness, [color, tint(color, 1.18)], "head", lining=lining, inside=(0, .14, 0), fade=(.84, 1.08),
              pick=lambda u, v: int(v < .05))
        seam = [on(fn, .5, .05 + .95 * i / 12, .007, (0, .14, 0)) for i in range(13)]
        s.limb([(p, (.007, .004)) for p in seam], tint(color, .62), "head", sides=4, front=lambda i: seam[i] - Vector((0, .12, 0)))
    return fn


def cowl(s, color, rings, *, dip=.045, rise=.03, folds=2.6, depth=.085, seed=0, sides=26, rows=13, **kw):
    """Cloth bunched round the neck in soft slanting folds. rings = (y, half width, front, back); dip and rise tilt its upper edge."""
    path = [(r[0], r[1], (r[2], r[3])) for r in spline(rings, max(2, rows // (len(rings) - 1)))]

    def shape(a, t):
        wave = sin(2 * pi * (folds * t + .30 * sin(a + .7 + seed) + .10 * sin(3 * a)))
        return 1 + depth * (wave - .45 * abs(wave)) * smoothstep(0, .12, t) + .05 * rough((sin(a), t * 1.5, cos(a)), .7, seed)
    s.body(path, color, chain("chest", "neck", "head", soft=.05), sides=sides, shape=shape,
           lift=lambda a, t: t * (rise * max(0, -cos(a)) - dip * max(0, cos(a))) + .012 * sin(2 * a + seed) * t,
           **{"crease": 62, "cap": (False, True), "cap_color": tint(color, .25), **kw})


# ------------------------------------------------------------------- cloaks
def shoulder_bone(inner=.10, outer=.24, most=.92):
    """Weights for cloth lying over the shoulders: chest in the middle, following each upper arm further out."""
    def weights(p):
        return "chest", "arm.L" if p[0] >= 0 else "arm.R", most * smoothstep(inner, outer, abs(p[0]))
    return weights


def drape(s, color, front, side, back, *, lining=None, folds=9, depth=.05, torn=.05, notches=15, long=None, bone=None, pinch=.13, seed=0, nu=38, nv=8, thickness=.012,
          **kw):
    """A shoulder cape that lies on the body. front, side and back are profiles [(distance from the spine, y), ...] from neck to hem.

    pinch: how far it falls in against the body in front of and behind each arm.
    long(a): extra metres of drop at angle a (0 front, +pi/2 its left), for a crooked hem.
    """
    front, side, back = (spline(p, 4) for p in (front, side, back))

    def fn(u, v):
        a = 2 * pi * u
        x, z = sin(a), cos(a)
        (rf, yf), (rs, ys) = sample(front if z >= 0 else back, v), sample(side, v)
        k = (abs(x) ** 2.35 + abs(z) ** 2.35) ** (-1 / 2.35)
        way = folds * a + .9 * sin(2 * a + seed)
        g = 1 - pinch * v * sin(2 * a) ** 2 + smoothstep(.20, 1, v) * depth * (cos(way) + .7 * rough((x, z, .3 * v), .55, seed))
        y = yf + (ys - yf) * abs(x) ** 1.6 + torn * ragged(u, notches, seed) * smoothstep(.72, 1, v)
        return (x * k * rs * g, y - (long(a) if long else 0) * v ** 2, z * k * rf * g)
    cloth(s, fn, nu, nv, thickness, color, bone or shoulder_bone(), closed=True, inside=(0, front[0][1] - .3, 0), lining=lining, **{"fade": (.80, 1.06), "dirt": 1.2, **kw})
    return fn


def cloak(s, color, *, top, hem, pin, width, back, lining=None, folds=5, depth=.034, wrap=.10, joints=4, stiff=.32, drag=1.0,
          prefix="cape", nu=28, nv=11, thickness=.011, torn=.15, notches=8, slant=0.0, seed=0, limit=(-5, 62)):
    """A torn cloak held to the back down to ``pin`` (a height), swinging freely below it.

    width / back: half width and depth behind the spine as (top, hem). torn: metres eaten out of its hem.
    slant: metres the hem is higher on its right than on its left.
    """
    depth_at = lambda y: -(back[0] + (back[1] - back[0]) * (top - y) / (top - hem))      # noqa: E731
    pts = [(0, pin + (hem - pin) * i / joints, depth_at(pin + (hem - pin) * i / joints)) for i in range(joints + 1)]
    names = s.rig.dangle(prefix, "chest", pts, stiff=stiff, drag=drag, limit=limit)

    def fn(u, v):
        a = (u - .5) * 2
        low = hem + slant * (1 - u)
        y = top + (low - top) * v + torn * ragged(u, notches, seed) * smoothstep(.55, 1, v)
        w = (width[0] + (width[1] - width[0]) * smoothstep(-.1, 1, v)) * (1 - .10 * ragged(v, 7, seed + (a > 0)) * smoothstep(.2, .6, v))
        f = smoothstep(.02, .55, v)
        z = depth_at(y) + wrap * abs(a) ** 2.6 * (.55 + .45 * smoothstep(0, .3, v)) * (1.15 - .65 * v)
        way = folds * pi * a + .9 * sin(2.1 * a + seed)
        z += depth * f * (cos(way) + .35 * cos(2.3 * folds * a + 1) + .8 * rough((a * .3, y * .35, seed), .16, seed))
        return (a * w + .012 * f * sin(way), y, z)
    cloth(s, fn, nu, nv, thickness, color, chain("chest", *names, soft=.06), lining=lining, inside=(0, 1, 9), fade=(.80, 1.06), ao=.5, dirt=1.4)
    return fn, chain("chest", *names, soft=.06)


# ------------------------------------------------------------- sleeves, trousers and wraps
def path_at(rig, joints, t):
    i = min(int(t), len(joints) - 2)
    return rig[joints[i]].lerp(rig[joints[i + 1]], t - i)


def creased(s, joints, radii, color, bone, *, which="LR", rows=12, sides=12, crumple=.075, turns=4.0, seed=0, **kw):
    """A loose sleeve or trouser leg with slanting wrinkles. radii = [(t, radius), ...], t counts joints: 0, 1, 2."""
    t0, t1 = radii[0][0], radii[-1][0]
    ts = [t0 + (t1 - t0) * i / (rows - 1) for i in range(rows)]

    def shape(a, k):
        wave = sin(2 * pi * (turns * k + .33 * sin(a + seed) + .1 * seed))
        return 1 + crumple * (.75 * (wave - .4 * abs(wave)) + .8 * rough((sin(a) * .5, cos(a) * .5, k * 2.2), .5, seed + .5)) * min(1, 6 * min(k, 1 - k))
    with s.side(which):
        s.limb([(path_at(s.rig, joints, t), float(np.interp(t, *zip(*radii)))) for t in ts], color, bone, sides=sides, shape=shape, **{"crease": 62, **kw})


def wraps(s, joints, t0, t1, r0, r1, color, bone, *, which="LR", turns=7, tilt=.018, sides=12, tail=0.0, seed=0, **kw):
    """Strips of cloth wound round a limb from t0 to t1, each lapping over the last. tail: metres of loose end."""
    pts, tones = [], []
    for i in range(turns):
        for k, lip in ((0, 1.05), (.86, .98)):
            t = (i + k) / turns
            pts.append((path_at(s.rig, joints, t0 + (t1 - t0) * t), (r0 + (r1 - r0) * t) * (lip + .035 * sin(i * 2.3 + seed + 2 * k))))
        tones += [tint(color, .88 + .22 * abs(sin(i * 1.7 + seed)))] * 2
    with s.side(which):
        s.limb(pts, tones[:-1], bone, sides=sides, crease=28, lift=lambda a, t: tilt * sin(a + seed + t * 2), **kw)
        if tail:
            p = path_at(s.rig, joints, t1 + (t0 - t1) * .12)
            s.limb([(p + Vector((r1 * .95, 0, .01)), (.013, .004)), (p + Vector((r1 * 1.25, -tail * .45, .014)), (.014, .003)),
                    (p + Vector((r1 * 1.15, -tail, .022)), (.006, .002))], tint(color, .95), bone, sides=5, front=(1, 0, 0))


def bound_hand(s, skin, wrap, *, which="LR", size=.98, palm=3):
    """Extra pieces for ``body.hand``: a wrist that stays closed however far the hand turns, and strips wound round the palm."""
    with s.held(which), s.at(scale=size):
        s.ball((.002, .066, 0), (.033, .044, .034), wrap if palm else skin, "hand.L", sides=10, rows=6)
        for i in range(palm):
            y = .004 + .021 * i
            s.body([(y, .0275, .0500, .019, -.002), (y + .019, .0255, .0475, .019, -.002)], tint(wrap, .9 + .12 * (i % 2)), "hand.L", sides=12, square=3.2, crease=30,
                   lift=lambda a, t, i=i: .009 * sin(a + i))


# ------------------------------------------------------------- fitted leather and straps
class Shell:
    """A torso described by rings (y, half_width, front, back), so straps, laces and studs can sit exactly on it."""

    def __init__(self, rings, square=2.3):
        self.rings, self.square = [tuple(map(float, r)) for r in spline(rings, 2)], square

    def at(self, y, deg, lift=0.0):
        """Surface point at height y; deg 0 is the front, 90 its left."""
        rows = self.rings
        k = 0
        while k < len(rows) - 2 and y > rows[k + 1][0]:
            k += 1
        a, b = rows[k], rows[k + 1]
        t = min(1.0, max(0.0, (y - a[0]) / (b[0] - a[0])))
        rx, front, back = (a[i] + (b[i] - a[i]) * t for i in (1, 2, 3))
        x, z = sin(radians(deg)), cos(radians(deg))
        r = (abs(x) ** self.square + abs(z) ** self.square) ** (-1 / self.square)
        return Vector((x * r * (rx + lift), y, z * r * ((front if z >= 0 else back) + lift)))

    def normal(self, y, deg):
        e = self.at(y, deg + 2) - self.at(y, deg - 2)
        return Vector((e.z, 0, -e.x)).normalized() * -1

    def build(self, s, color, bone=None, **kw):
        s.body([(y, w, (f, b)) for y, w, f, b in self.rings], color, bone or chain(*SPINE, soft=.06), square=self.square,
               **{"sides": 18, "fade": (.86, 1.06), "dent": (.004, .06), "crease": 50, **kw})


def strap(s, shell, path, color, *, width=.024, thick=.008, bone=None, per=2):
    """A leather strap lying on a Shell. path = [(y, degrees), ...]. Returns its points and normals."""
    row = spline(path, per)
    pts, out = [shell.at(y, d, thick * .8) for y, d in row], [shell.normal(y, d) for y, d in row]
    s.limb([(p, (width * (1 + .06 * sin(i * 1.9)), thick)) for i, p in enumerate(pts)], color, bone or chain(*SPINE, soft=.06), sides=8, square=5,
           front=lambda i: out[i], crease=35)
    return pts, out


def on_ring(center, size, deg, roll, lift=.012):
    """Point, normal and running direction on a belt made with ``Sculpt.ring(center, size, rot=(0, 0, roll))``."""
    a, m = radians(deg), turn(0, 0, roll)
    return (Vector(center) + m @ Vector(((size[0] + lift) * sin(a), 0, (size[1] + lift) * cos(a))),
            m @ Vector((sin(a) / size[0], 0, cos(a) / size[1])), m @ Vector((size[0] * cos(a), 0, -size[1] * sin(a))))


def buckle(s, center, normal, along_dir, color, bone, *, size=(.050, .050), bar=.0065, tongue="#3a2a1e"):
    """A plain square frame buckle, a little bent. along_dir: the way the strap runs."""
    n, d = Vector(normal).normalized(), Vector(along_dir).normalized()
    side, c = d.cross(n), Vector(center) + n * .009
    a, b = d * size[0] / 2, side * size[1] / 2
    corners = [c + a + b * .94, c - a + b, c - a * .96 - b, c + a - b]
    for p, q in zip(corners, corners[1:] + corners[:1]):
        e = (q - p).normalized() * bar * .8
        s.limb([(p - e, bar), (q + e, bar)], color, bone, sides=6, front=lambda i: n)
    s.limb([(c - a, bar * .7), (c + n * .005, bar * .7), (c + a, bar * .5)], M.leather(tongue) if isinstance(tongue, str) else tongue, bone, sides=5)


def brooch(s, pos, rot, color, pin, size=.026):
    """A ring brooch and its pin, holding the cloth together at the throat."""
    with s.at(pos, rot):
        s.ring((0, 0, 0), size, .0046, color, "chest", sides=13, tube=5)
        s.limb([((-size * 1.5, .004, .008), .0030), ((0, .010, .002), .0034), ((size * 1.3, .002, -.006), .002)], pin, "chest", sides=5)


# ----------------------------------------------------------------------------- props
def place(p, joint, where, way):
    """Put a prop joint at a world position, turned by a world rotation."""
    parent = p.rig.parent[joint]
    base = p.world_rot(parent)
    p.shift[joint] = base.inverted() @ (Vector(where) - p.world_pos(parent)) - (p.rig[joint] - p.rig[parent])
    p.local[joint] = base.inverted() @ way


def toward(rig, pose, **world):
    """Fill in arm and aim keys from directions given in the world (out, up, fwd) instead of the leaning chest's space."""
    turned = solve(rig, pose).world_rot("chest").inverted()
    done = {}
    for key, v in world.items():
        k = -1 if key.endswith("_R") else 1
        c = turned @ Vector((v[0] * k, v[1], v[2]))
        done[key] = (c.x * k, c.y, c.z)
    return {**pose, **done}
