"""Dragon: a centuries-old predator. Oxblood hide gone to soot along the spine, scarred ochre belly, tattered leather wings, one blind eye, one snapped horn."""
from math import cos, exp, pi, radians, sin
from random import Random

import numpy as np
from mathutils import Vector

from kit import M, Sculpt, mix, ragged, rgb, rough, smoothstep, spline, tint, turn
from rig import Clip, wave
from roster._dragon import (AT, BASE, FINGERS, EYE, EYE_YAW, FLARE, HALF, JAW_REST, KNUCKLE, OPEN, RIBS, SPUR, STATIONS, TAIL, DragonRig, bend, blend, clip,
                            curve, fan, lookup, on_back, rib_lean, ribs, solve, spur_dir, station, surface, wings)

OXBLOOD, RUST, SOOT, UMBER, OCHRE = M.hide("#86281f"), M.hide("#97482f"), M.hide("#291915"), M.hide("#6e3c2c"), M.hide("#bb8a5a")
SCAR = M.hide("#98604e")
SHELL, PLATE = M.bone("#2c1d18"), M.bone("#613829")         # horny back armour, dark and worn
HORN_ROOT, HORN, HORN_TIP, TOOTH = M.bone("#35261b"), M.bone("#8d7152"), M.bone("#c2a878"), M.bone("#b89f6c")
CORE = M.bone("#9c8765")           # inside a broken horn
WEB_ARM, WEB, WEB_PALE = M.leather("#5a2b20"), M.leather("#bd6a42"), M.leather("#dba872")
MOUTH, TONGUE, EMBER, DARK = M.skin("#4a1f1d"), M.skin("#5c302e"), "#f58a26", "#140c0b"
HEAD = 1.12


# ----------------------------------------------------------------------- helpers
def hull(s, rings, colors, bone, *, pick=None, **kw):
    """Closed skin over rings of points, all rings the same length. pick(ring, gap) -> which colour."""
    n = len(rings[0])
    cells = [(i, k) for i in range(len(rings) - 1) for k in range(n)]
    faces = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i, k in cells]
    faces += [tuple(range(n)), tuple(range((len(rings) - 1) * n, len(rings) * n))]
    fc = [pick(i, k) if pick else 0 for i, k in cells] + [0, 0]
    s.solid([p for ring in rings for p in ring], faces, colors, bone, face_colors=fc, **{"crease": 75, **kw})


class Cage:
    """A head sculpted from a few half profiles: rows of (z, [(x, y), ... top middle round to bottom middle]). Mirrored."""

    def __init__(self, rows, push=None):
        self.z = [z for z, _ in rows]
        self.table = np.array([[(x, y, z) for x, y in prof] for z, prof in rows], float)
        self.push = push

    def point(self, u, v, side=1):
        half = curve(self.table.reshape(len(self.z), -1), u).reshape(-1, 3)
        flip = np.array((-1, 1, 1))
        p = curve(np.vstack([half[1] * flip, half, half[-2] * flip]), 1 + v) * (side, 1, 1)
        return Vector(self.push(p, v) if self.push else p)

    def rings(self, per, across):
        steps = [i / per for i in range((len(self.z) - 1) * per + 1)]
        return [[self.point(u, v) for v in across] + [self.point(u, v, -1) for v in across[-2:0:-1]] for u in steps]

    def on(self, z, v, side=1):
        """Point and outward normal at ``z``, ``v`` profile points round from the top."""
        u = float(np.interp(z, self.z, range(len(self.z))))
        p = self.point(u, v, side)
        n = (self.point(u + .1, v, side) - self.point(u - .1, v, side)).cross(self.point(u, v + .1, side) - self.point(u, v - .1, side))
        return p, n.normalized() * side


def spike(s, base, tip, r, color, bone, sides=5, up=(0, 1, 0), **kw):
    """Small tooth or thorn, dark at the root. r: radius or (across, along up)."""
    base, tip = Vector(base), Vector(tip)
    d = (tip - base).normalized()
    u = Vector(up) - d * Vector(up).dot(d)
    u = u.normalized() if u.length > 1e-3 else d.orthogonal().normalized()
    x = u.cross(d)
    rx, ru = (r, r) if isinstance(r, (int, float)) else r
    v = [base + x * (sin(2 * pi * k / sides) * rx) + u * (cos(2 * pi * k / sides) * ru) for k in range(sides)] + [tip]
    s.solid(v, [(k, (k + 1) % sides, sides) for k in range(sides)] + [tuple(range(sides))], color, bone,
            paint=lambda p, c: tint(c, .45) if (Vector(p) - tip).length > (base - tip).length * .8 else c, **{"crease": 60, **kw})


def horn(s, points, radii, bone, *, tones=(HORN_ROOT, HORN, HORN_TIP), per=3, sides=7, growth=0.0, snapped=0.0, seed=0, **kw):
    """Horn, claw, fang or spine. growth: depth of the rings it grew in. snapped: the share of its length that is gone."""
    path = spline([(*p, *(r if isinstance(r, tuple) else (r, r))) for p, r in zip(points, radii)], per)
    if snapped:
        path = path[:max(2, round(len(path) * (1 - snapped)))]
        d, thick = path[-1][:3] - path[-2][:3], path[-1][3]
        lean = Vector(d).orthogonal().normalized() * thick * .45
        path = np.vstack([path, [*(path[-1][:3] + d / np.linalg.norm(d) * thick * .9 + lean), thick * .30, thick * .42]])
    n, line = len(path) - 1, path[:, :3]

    def color(p, c):
        if c == CORE:
            return c
        t = int(np.argmin(((line - p) ** 2).sum(1))) / n * (1 - snapped)
        c = mix(tones[0], tones[1], smoothstep(.05, .55, t + .10 * rough(p, .06, seed)))
        return mix(c, tones[2], smoothstep(.55, 1, t))

    def shape(a, t):
        i = round(t * n)
        ring = growth * (.5 if i % 2 else -.5) * (1 - .6 * t) * (1 + .5 * sin(i * 2.7 + seed))
        return 1 + ring + .10 * rough((sin(a), cos(a), i * .5), 1.1, seed)
    s.limb([(tuple(q[:3]), (max(.0015, q[3]), max(.0015, q[4]))) for q in path], [tones[0]] * (n - 1) + [CORE if snapped else tones[0]], bone, sides=sides, shape=shape, paint=color,
           **{"crease": 50, **kw})


def scute(s, rng, pos, normal, lie, wide, long, color, bone, *, lift=.26, keel=.5, fine=True, round=.2):
    """One armoured plate, never the same twice: uneven outline, raised, keeled, sunk into the hide.

    lie: which way it points. round: radius of the body part it is wrapped over."""
    n = Vector(normal).normalized()
    d = Vector(lie) - n * Vector(lie).dot(n)
    d.normalize()
    x, p, h = n.cross(d), Vector(pos), wide * lift
    k = 7 if fine else 6
    turned = [2 * pi * (i + rng.uniform(-.28, .28)) / k for i in range(k)]
    rim = [(x * sin(a) * wide * (.52 - .10 * cos(a)) + d * cos(a) * long * (.70 if cos(a) > 0 else .44)) * rng.uniform(.86, 1.10) for a in turned]
    hug = [n * (r.dot(x) ** 2 / (2 * round) + r.dot(d) ** 2 / (8 * round)) for r in rim]
    v = [p + r - n * h * .55 - g for r, g in zip(rim, hug)]
    ridge = [p - d * long * .24 + x * wide * rng.uniform(-.06, .06) + n * h * .95, p + d * long * .40 + x * wide * rng.uniform(-.06, .06) + n * h * (1 + keel)]
    f = []
    if fine:
        v += [p + r * .80 + n * h * rng.uniform(.50, .80) - g * .6 for r, g in zip(rim, hug)]
        f = [(i, (i + 1) % k, k + (i + 1) % k, k + i) for i in range(k)]
    top, r0 = len(v) - k, len(v)
    near = [r0 + (cos(a) > 0) for a in turned]
    for i in range(k):
        j = (i + 1) % k
        f.append((top + i, top + j, near[i]))
        if near[i] != near[j]:
            f.append((top + j, near[j], near[i]))
    foot, crest = v[:k], [Vector(q) for q in ridge]

    def worn(q, c):
        """Black where it grows out of the hide, rubbed pale along the keel."""
        q = Vector(q)
        return tint(c, .35) if min((q - e).length for e in foot) < 1e-3 else mix(c, HORN, .40) if min((q - e).length for e in crest) < 1e-3 else c
    s.solid(v + ridge, f, color, bone, crease=38, edge=.8, ao=.8, paint=worn)


def scar(s, points, width, bone, color=SCAR, **kw):
    """A long healed cut: a raised, pale, crooked seam through ``points`` on the skin."""
    n = len(points) - 1
    s.limb([(p, (max(.0015, width * sin(pi * (.06 + .88 * i / n)) * (1 + .4 * sin(i * 2.9))), max(.0015, width * .45 * sin(pi * (.06 + .88 * i / n))))) for i, p in enumerate(points)],
           color, bone, sides=4, **{"crease": 90, "ao": .5, **kw})


def stub(s, rng, pos, out, length, r, bone):
    """What is left of somebody's spear or arrow: a weathered shaft, snapped to splinters, in a knot of old scar."""
    p, d = Vector(pos), Vector(out).normalized()
    x = d.orthogonal().normalized()
    s.limb([(p - d * r, r * 3.4), (p + d * r * .7, r * 2.6), (p + d * r * 1.6, r * 1.3)], mix(SCAR, SOOT, .7), bone, sides=7, crease=80)
    s.limb([(p - d * r * 2, r), (p + d * length * .5 + x * r * .5, r * 1.02), (p + d * length, r * .95)], M.wood("#6b563f"), bone, sides=6)
    for i in range(3):
        a = 2.1 * i + rng.random()
        q = p + d * length * .97 + (x * cos(a) + d.cross(x) * sin(a)) * r * .45
        s.limb([(q, (r * .5, r * .42)), (q + d * r * rng.uniform(1.6, 4.5) + x * r * .3, .001)], M.wood("#97805c"), bone, sides=4, dirt=.4)


def on_limb(path, shape, q, angle):
    """Point, outward normal and downward direction on a limb given as [(pos, (side, front)), ...]. angle 0 = front, 90 = outside."""
    i = min(int(q), len(path) - 2)
    a, b = path[i], path[i + 1]
    along = (b[0] - a[0]).normalized()
    front = (Vector((0, 0, 1)) - along * along.z).normalized()
    out = front.cross(along)
    n = radians(angle)
    rx, rz = ((a[1][j] + (b[1][j] - a[1][j]) * (q - i)) * shape(n, q / (len(path) - 1)) for j in (0, 1))
    return a[0].lerp(b[0], q - i) + out * (sin(n) * rx) + front * (cos(n) * rz), out * (sin(n) / rx) + front * (cos(n) / rz), along


def muscles(*bundles):
    """Radius of a limb with muscles, tendons and hollows: (how far down 0..1, angle, length, width in degrees, how much)."""
    def shape(a, t):
        g = 1.0
        for at, angle, long, wide, much in bundles:
            off = abs((np.degrees(a) - angle + 180) % 360 - 180)
            g += much * exp(-((t - at) / long) ** 2 - (off / wide) ** 2)
        return g
    return shape


def red(p, seed=0):
    """Old oxblood hide: rusty patches, scorched patches, no two hands' breadths alike."""
    c = mix(OXBLOOD, RUST, .55 * smoothstep(.0, .8, rough(p, .17, seed + 5)))
    return tint(mix(c, SOOT, .62 * smoothstep(.05, .75, rough(p, .36, seed + 9))), 1 + .18 * rough(p, .09, seed + 8))


# ------------------------------------------------------------------------- body
def hide(u, a, p):
    """Colour of the trunk: soot down the spine, oxblood flanks, umber below, a dusty ochre belly, no clean borders."""
    c = tint(red(p), 1 + .28 * ribs(u, a))
    a = a + 15 * rough(p, .32, 1) + 7 * rough(p, .07, 3)
    c = mix(c, UMBER, .75 * smoothstep(100, 130, a))
    c = mix(c, OCHRE, smoothstep(120, 150, a) * smoothstep(1, 4, u) * (1 - .55 * smoothstep(13.6, 15.5, u)))
    return mix(c, SOOT, max(smoothstep(64, 20, a), .85 * smoothstep(4.0, .4, u), .75 * smoothstep(15.2, 16.8, u + .5 * rough(p, .12, 2))))


def trunk(s, rng):
    """Tail, body and neck in one skin over ribs and muscle; belly plates, back armour and the crest of spines on top."""
    steps = [*np.arange(0, 7.8, .7), 8.1, 8.5, 8.85, *np.arange(9.2, 12, .5 / RIBS), 12.15, 12.4, 12.7, *np.arange(13, 17.05, .2)]
    rings, pts, skins, tones = [], [], [], []
    for u in steps:
        ring = []
        for k in range(22):
            a = 360 * k / 22
            half = min(a, 360 - a)
            at = min(17, u + rib_lean(u, half))
            p, _ = surface(at, a)
            ring.append(p)
            pts.append(p)
            skins.append(on_back(at))
            tones.append(hide(at, half, p))
        rings.append(ring)
    hull(s, rings, OXBLOOD, lookup(pts, skins), paint=lambda p, c, near=lookup(pts, tones): near(p))

    # Belly plates like a crocodile's: each laps over the next, none of them straight.
    first, stop, n = AT["tail.4"], AT["neck.3"] - .4, 22
    for k in range(n):
        belly_plate(s, rng, first + (stop - first) * k / n, first + (stop - first) * (k + 1) / n, k)

    # Back armour: two or three uneven rows either side of the spine, heaviest over the shoulders. Some have been torn off.
    u = 16.6
    while u > 1.2:
        w = station(u)[3][0]
        for row, angle in enumerate((19, 40, 63)):
            for k in (-1, 1):
                size = min(.165, .036 + .40 * w) * (.95, .90, .75)[row] * rng.uniform(.74, 1.22)
                if rng.random() < (.08, .18, .40)[row] or (row == 2 and not 8.4 < u < 13.4) or (row == 1 and u < 3):
                    continue
                at = u + rng.uniform(-.09, .09)
                p, normal = surface(at, (angle + rng.uniform(-5, 5)) * k, lift=-.004)
                scute(s, rng, p, normal, -station(u)[1], size, size * rng.uniform(1.2, 1.7), tint(mix(SHELL, PLATE, .25 + .38 * row), rng.uniform(.8, 1.3)),
                      lambda q, skin=on_back(at): skin, lift=rng.uniform(.10, .19), keel=rng.uniform(.7, 1.5), fine=size > .115, round=w)
        u -= (min(.150, .034 + .36 * w) * 1.18) / metres_per_station(u)

    # Spines from the skull to the tail, tallest over the shoulders; age has blunted, split and broken them.
    u, i = 16.7, 0
    while u > .75:
        _, along, up, size = station(u)
        h = (.050 + .50 * size[1] * (.72 if u > AT["neck.1"] else 1)) * rng.uniform(.62, 1.18)
        p = surface(u, rng.uniform(-3, 3), lift=-.025)[0]
        lean = Vector((rng.uniform(-.14, .14), 0, 0)) * h
        horn(s, [p + along * h * .16, p + up * h * .52 - along * h * .14 + lean * .4, p + up * h - along * h * rng.uniform(.5, .8) + lean],
             [(.012 + .10 * h, .20 * h), (.009 + .065 * h, .15 * h), (.002, .004)], lambda q, skin=on_back(u): skin, per=2 if i % 6 == 4 else 1, sides=5, front=tuple(along),
             tones=(SOOT, HORN_ROOT, HORN), snapped=.45 if i % 6 == 4 else 0, seed=i, ao=.6)
        u -= max(.085, h * rng.uniform(.70, 1.10)) / metres_per_station(u)
        i += 1
    tail_blade(s, rng)

    # Three claw marks across the left ribs, one long cut on the right, old bites on the neck.
    def cut(width, *path):
        line = spline(path, 2)
        scar(s, [surface(q[0], q[1], lift=.002)[0] for q in line], width, lambda p, near=lookup([surface(*q)[0] for q in line], [on_back(q[0]) for q in line]): near(p))
    for j in range(3):
        cut(.011 - .002 * j, (10.75 - .16 * j, 62 + 6 * j), (10.45 - .17 * j, 84), (10.25 - .18 * j, 112 - 5 * j))
    cut(.013, (11.9, -78), (12.4, -96), (12.75, -122))
    cut(.009, (14.0, 70), (14.35, 92), (14.5, 118))
    cut(.009, (9.3, -66), (8.9, -84), (8.3, -92))
    # Weapons nobody came back for.
    for u, a, tilt, ln, r in ((11.55, -34, (-.3, .9, -.7), .34, .017), (8.6, 48, (.4, .8, -.5), .20, .010), (13.5, 64, (.9, .5, -.3), .15, .009)):
        p, normal = surface(u, a)
        stub(s, rng, p, normal + Vector(tilt) * .5, ln, r, lambda q, skin=on_back(u): skin)


def metres_per_station(u):
    return (station(min(len(STATIONS) - 1, u + .05))[0] - station(u - .05)[0]).length / .1


def belly_plate(s, rng, u0, u1, k):
    """Curved plate across the belly between two stations, its worn rear edge lifted over the next one."""
    w = station((u0 + u1) / 2)[3][0]
    wide, skew = (56 if w > .2 else 60) * rng.uniform(.92, 1.06), rng.uniform(-.10, .10)
    narrow = 1 - .45 * smoothstep(13.2, 14.8, u0)
    pts, skins = [], []

    def plate(a, b):
        x = (a - .5) * 2
        u = u1 + (u0 - u1) * (b * 1.12 + (skew * x + .16 * ragged(a, 3, k * .7) * b) * (1 - .5 * b) - .22 * x * x * (1 - b))
        pts.append(surface(u, 180 + x * wide * (1 - .10 * b) * narrow, lift=(.006 + (.012 + .026 * w) * b) * (1 - x ** 4) - .010 * x ** 4)[0])
        skins.append(on_back(u))
        return pts[-1]
    shade = rng.uniform(.80, 1.12)

    def dusty(p, c):
        side = smoothstep(.55, 1.0, abs(p[0]) / (w * .85))
        c = mix(tint(c, shade * (1 + .22 * rough(p, .10, k))), UMBER, .75 * side)
        return mix(c, SOOT, .65 * smoothstep(13.2, 14.8, (u0 + u1) / 2))
    s.sheet(plate, 5, 1, .013, OCHRE, lookup(pts, skins), crease=35, ao=.8, edge=.3, paint=dusty)


def tail_blade(s, rng):
    """A blade of horn at the tip of the tail, flat to the sky: notched, one barb long, one snapped off."""
    c, along, up, _ = station(.05)
    back, bone = -along, "tail.7"
    edge = [(-.10, .030), (0, .052), (.05, .135), (.11, .165), (.17, .118), (.23, .125), (.31, .078), (.38, .066), (.50, .004)]
    s.limb([(c + back * z + Vector((.014 * sin(z * 17), 0, 0)), (w, .034 * (1 - z * 1.4) + .003)) for z, w in edge], HORN_ROOT, bone, sides=8, front=tuple(up), crease=24,
           shape=lambda a, t: 1 + .22 * rough((sin(a), t * 9, 0), .8, 4) * abs(sin(a)),
           paint=lambda p, c: mix(SOOT, HORN, smoothstep(.02, .16, abs(p[0])) * .7 + .4 * smoothstep(-3.05, -3.3, p[2])))
    for k, gone in ((1, 0), (-1, .5)):
        horn(s, [c + back * .09 + Vector((.10 * k, 0, 0)), c + back * .06 + Vector((.20 * k, .01, 0)), c - back * .06 + Vector((.31 * k, .02, 0))],
             [(.042, .024), (.032, .018), .002], bone, per=2, sides=6, snapped=gone, seed=k, front=tuple(up))
    horn(s, [c + back * .02 + up * .01, c + back * .11 + up * .10, c + back * .27 + up * .15], [(.020, .046), (.014, .028), .002], bone, per=2, sides=5, front=tuple(back))


# ------------------------------------------------------------------------- head
# Half profiles, back to snout: top middle, crown edge, brow, cheek, lip, inside of the lip, palate.
SKULL = [
    (-.165, [(0, .070), (.045, .062), (.078, .035), (.092, -.005), (.080, -.050), (.045, -.070), (0, -.075)]),
    (-.100, [(0, .112), (.058, .108), (.104, .070), (.130, .010), (.122, -.055), (.075, -.085), (0, -.088)]),
    (-.020, [(0, .122), (.062, .126), (.116, .090), (.150, .018), (.142, -.052), (.095, -.074), (0, -.072)]),
    (.070, [(0, .106), (.060, .124), (.126, .108), (.143, .028), (.140, -.040), (.112, -.052), (0, -.030)]),
    (.150, [(0, .090), (.054, .110), (.124, .104), (.122, .038), (.124, -.030), (.104, -.050), (0, -.022)]),
    (.225, [(0, .076), (.040, .086), (.082, .068), (.104, .020), (.108, -.030), (.092, -.050), (0, -.020)]),
    (.330, [(0, .066), (.026, .066), (.054, .044), (.080, .006), (.089, -.040), (.076, -.062), (0, -.022)]),
    (.450, [(0, .066), (.026, .062), (.050, .042), (.068, .008), (.077, -.026), (.064, -.044), (0, -.020)]),
    (.560, [(0, .058), (.028, .070), (.060, .054), (.073, .008), (.076, -.044), (.060, -.068), (0, -.024)]),
    (.635, [(0, .036), (.022, .044), (.045, .028), (.055, -.010), (.056, -.054), (.044, -.074), (0, -.030)]),
    (.682, [(0, .000), (.014, .002), (.026, -.008), (.032, -.030), (.031, -.060), (.022, -.072), (0, -.044)]),
    (.696, [(0, -.030), (.006, -.030), (.011, -.034), (.013, -.042), (.011, -.056), (.007, -.060), (0, -.052)])]
# The jaw: floor of the mouth, gum, lip, side, underside, chin line.
MANDIBLE = [
    (-.100, [(0, .020), (.060, .024), (.108, .016), (.118, -.020), (.085, -.058), (0, -.066)]),
    (.000, [(0, -.004), (.090, .012), (.128, .008), (.136, -.026), (.100, -.070), (0, -.080)]),
    (.100, [(0, -.022), (.092, .002), (.116, .000), (.124, -.030), (.088, -.070), (0, -.078)]),
    (.200, [(0, -.022), (.078, -.002), (.096, -.002), (.102, -.028), (.066, -.056), (0, -.062)]),
    (.320, [(0, -.018), (.060, .000), (.074, -.004), (.078, -.024), (.046, -.046), (0, -.050)]),
    (.430, [(0, -.016), (.050, .005), (.063, .000), (.066, -.022), (.040, -.042), (0, -.046)]),
    (.540, [(0, -.012), (.047, .008), (.059, .002), (.062, -.024), (.038, -.050), (0, -.056)]),
    (.610, [(0, -.010), (.032, .006), (.042, .000), (.044, -.024), (.028, -.046), (0, -.050)]),
    (.645, [(0, -.014), (.010, -.010), (.016, -.014), (.017, -.024), (.010, -.034), (0, -.036)])]
SOCKET = np.array(EYE) / HEAD


def _near(p, at, size):
    return exp(-sum(((a - b) / c) ** 2 for a, b, c in zip((abs(p[0]), p[1], p[2]), at, size)))


def carve_skull(p, v):
    """Eye sockets, cheekbones, hollow temples, swollen nostrils and wrinkles, on top of the plain profiles."""
    if v >= 5:
        return p
    out = np.array((np.sign(p[0]) * min(1, abs(p[0]) / .06), .35 if p[1] > .03 else -.1, 0))
    d = -.024 * _near(p, SOCKET + (.02, 0, 0), (.06, .024, .036)) + .012 * _near(p, (.140, .008, .095), (.06, .022, .050))
    d += -.016 * _near(p, (.130, .070, .010), (.06, .030, .040)) + .013 * _near(p, (.045, .052, .590), (.026, .026, .034))
    d += -.007 * _near(p, (.085, .018, .400), (.05, .018, .110)) + .012 * _near(p, (.14, -.03, -.04), (.05, .04, .05))
    d += .0045 * rough(p, .055, 2) + .004 * sin(p[2] * 105) * smoothstep(.20, .28, p[2]) * smoothstep(.54, .46, p[2]) * (v < 3)
    return p + out * d


def head_hide(p, c, lip=-.045):
    """Soot over the crown and round the mouth, oxblood cheeks, a paler scarred muzzle."""
    x, y, z = p
    top = smoothstep(.030, .105, y + .020 * rough(p, .07, 4) + .035 * smoothstep(.2, .5, z))
    c = mix(red(Vector(p) * 1.6, 2), UMBER, .5 * smoothstep(-.02, -.06, y))
    c = mix(c, SOOT, max(.92 * top, .85 * smoothstep(-.09, -.15, z + .03 * rough(p, .06, 3))))
    burnt = smoothstep(.068, .014, abs(y - lip) + .016 * rough(p, .05, 9)) * smoothstep(.02, .22, z)
    c = mix(c, M.hide("#1b1311"), max(.92 * burnt, .85 * smoothstep(.50, .66, z + .06 * rough(p, .08, 3))))
    return tint(c, (1 + .12 * rough(p, .04, 7)) * (1 - .55 * _near(p, SOCKET, (.05, .030, .044))))


def skull(s, rng):
    """Long ridged skull with a hinged jaw. Local space: skull joint at the origin, snout towards +Z."""
    r = s.rig
    cage = Cage(SKULL, carve_skull)
    across = [0, .5, 1, 1.5, 2, 2.35, 2.7, 3, 3.5, 4, 4.5, 5, 6]
    inside = lambda i, k: int((k if k < 12 else 23 - k) == 11 and i > 5)                                # noqa: E731
    with s.at(r["head"], scale=HEAD):
        hull(s, cage.rings(2, across), [OXBLOOD, MOUTH], "head", pick=inside, dirt=.7, paint=lambda p, c: head_hide(p, c) if c.mat == "hide" else c)
        s.ball((0, -.045, .045), (.078, .045, .050), EMBER, "head", sides=10, rows=6, glow=1, ao=0, paint=lambda p, c: mix("#3a0d08", c, smoothstep(.060, .097, p[2]) * smoothstep(.055, .0, abs(p[0]))))
        for k in (-1, 1):
            blind = k < 0
            # Nostril: a slit in the swelling.
            p, n = cage.on(.590, 2.05, k)
            s.ball(p - n * .004, (.006, .009, .013), DARK, "head", rot=(-6, 18 * k, 30 * k), sides=6, rows=4, ao=0)
            # Eye: small, sunk under the brow, slit pupil. The right one was put out long ago.
            with s.at((SOCKET[0] * k, SOCKET[1], SOCKET[2]), rot=(0, EYE_YAW * k, 0)):
                s.ball((0, 0, 0), .0215, "#8f8c7c" if blind else "#d08a1e", "head", sides=8, rows=6, glow=.05 if blind else .40, ao=0, dirt=0)
                if not blind:
                    s.ball((0, 0, .0135), (.0120, .0120, .0105), "#e0a636", "head", sides=8, rows=6, glow=.7, ao=0, dirt=0)
                    s.ball((0, 0, .0212), (.0028, .0125, .0042), DARK, "head", sides=6, rows=4, ao=0, dirt=0)
                s.body([(-.003, .0265, .0265), (.012, .0245, .0245), (.022, .0150, .0150), (.0265, .003, .003)], tint(PLATE, .8), "lid.L" if k > 0 else "lid.R", sides=10, ao=.3, dirt=.5)
                s.tube([(-.034 * k, -.004, .006), (-.014 * k, -.021, .020), (.012 * k, -.022, .020), (.032 * k, -.006, .004)], [.004, .0075, .0075, .004], tint(PLATE, .9), "head", per=2, sides=5)
            # Brow: knuckles of horn that grow into thorns behind the eye.
            for z, v, w, up in ((.235, 1.7, .040, .4), (.200, 1.85, .050, .6), (.158, 1.9, .058, .8), (.112, 1.85, .064, 1.0), (.062, 1.75, .066, 1.3), (.010, 1.7, .060, 1.0)):
                p, n = cage.on(z, v, k)
                scute(s, rng, p - n * .004, n + Vector((0, .5, 0)), (.18 * k, .10, -1), w, w * 1.35, tint(mix(SHELL, PLATE, rng.uniform(.3, .9)), rng.uniform(.9, 1.3)), "head", lift=.30, keel=up)
            # Armoured cheek and muzzle, thinning out towards the nose.
            for z, v, w in ((-.075, 2.2, .066), (-.060, 3.0, .058), (-.095, 3.6, .054), (.010, 2.7, .050), (.020, 3.5, .052), (-.030, 3.9, .044),
                            (.090, 3.35, .036), (.225, 2.5, .036), (.275, 2.0, .034), (.315, 2.6, .030), (.375, 1.9, .030), (.440, 2.3, .026)):
                if rng.random() < .16:
                    continue
                p, n = cage.on(z, v + rng.uniform(-.15, .15), k)
                w *= rng.uniform(.8, 1.25)
                scute(s, rng, p, n, (0, .15, -1), w, w * 1.3, tint(mix(PLATE, OXBLOOD, rng.uniform(.0, .6)), rng.uniform(.9, 1.25)), "head", lift=.16, keel=.35, fine=w > .045)
            # Horns: two great ones swept back (the right one lost its end in some old fight), a second pair, thorns behind the jaw.
            horn(s, [(.076 * k, .098, -.010), (.130 * k, .148, -.110), (.205 * k, .176, -.245), (.268 * k, .240, -.375), (.292 * k, .360, -.480), (.268 * k, .480, -.530)],
                 [.056, .055, .046, .034, .020, .003], "head", per=4, sides=8, growth=.17, snapped=.30 if blind else 0, seed=k, crease=40)
            horn(s, [(.128 * k, .052, -.060), (.190 * k, .074, -.150), (.238 * k, .130, -.250)], [.032, .024, .002], "head", per=3, sides=6, growth=.10, snapped=0 if blind else .35, seed=3 * k)
            for y, z, ln in ((-.020, -.060, .125), (-.058, -.070, .085), (-.075, -.020, .055)):
                ln *= rng.uniform(.7, 1.15)
                horn(s, [(.126 * k, y, z), ((.135 + ln * .45) * k, y - .012, z - ln * .5), ((.135 + ln * .62) * k, y - .006, z - ln * 1.1)], [.021, .015, .002], "head", per=2, sides=5)
            # Upper teeth: crowded, crooked, stained, some gone; the lip hangs over their roots.
            for i in range(12):
                z = .120 + .0455 * i + rng.uniform(-.008, .008)
                ln = (.030, .036, .030, .042, .058, .036, .030, .034, .046, .074, .050, .036)[i] * rng.uniform(.75, 1.15)
                if rng.random() < .13:
                    continue
                p = cage.on(z, 4.75, k)[0]
                p.y += .012
                tip = p + Vector((rng.uniform(-.004, .006) * k, -.014 - ln, -.10 * ln + rng.uniform(-.006, .006)))
                spike(s, p, tip, .0095 if ln < .045 else .0135, tint(TOOTH, rng.uniform(.62, 1.05)), "head", ao=.4, dirt=.5)
            frill(s, k, rng)
            cheek(s, k)
        # Nape plates over the seam between skull and neck.
        for z, v, w in ((-.115, .5, .070), (-.120, 1.9, .064), (-.150, .2, .066), (-.150, 1.6, .060), (-.155, 3.0, .056), (-.150, 4.0, .050)):
            for k in (-1, 1):
                p, n = cage.on(z + rng.uniform(-.012, .012), v, k)
                scute(s, rng, p, n + Vector((0, 0, -.35)), (.10 * k, -.75, -1), w * rng.uniform(.85, 1.2), w * 1.5, tint(mix(SHELL, PLATE, .4), rng.uniform(.8, 1.2)), "head", lift=.16, keel=.8, fine=False, round=.10)
        # Worn knobs down the middle, a stump of a nose horn.
        horn(s, [(0, .055, .500), (0, .100, .490), (0, .150, .455)], [(.022, .034), (.016, .024), .003], "head", per=3, sides=7, growth=.14, snapped=.4, front=(0, 0, 1))
        for z, h in ((.42, .018), (.36, .024), (.29, .022), (.215, .030), (.13, .028), (.04, .050), (-.045, .070), (-.12, .080)):
            p, n = cage.on(z, 0)
            h *= rng.uniform(.75, 1.2)
            horn(s, [p - n * .010 + Vector((0, 0, h * .4)), p + Vector((rng.uniform(-.004, .004), h * .6, -h * .1)), p + Vector((0, h, -h * .8))], [(.013, .022), (.010, .014), .002], "head",
                 per=1, sides=5, tones=(SOOT, HORN_ROOT, HORN), front=(0, 0, 1))
        # The blow that took the eye: brow to lip on the right; a shorter one over the muzzle.
        for w, path in ((.0070, [(.178, 1.75), (.182, 2.2), (.196, 2.9), (.222, 3.4), (.250, 3.9)]), (.0055, [(.345, -.6), (.372, .5), (.392, 1.6), (.402, 2.6), (.42, 3.3)])):
            line = [cage.on(z, abs(v), 1 if v < 0 else -1) for z, v in path]
            scar(s, [p + n * .002 for p, n in line], w, "head", dirt=.4)

    # The jaw is sculpted hanging open, so its inside is lit like a real mouth.
    jaw = Cage(MANDIBLE, lambda p, v: p + np.array((np.sign(p[0]) * .004, 0, 0)) * rough(p, .05, 3) * (v > 2))
    across = [0, 1, 1.5, 2, 2.5, 3, 3.5, 4, 5]
    with s.at(r["jaw"], rot=(JAW_REST, 0, 0), scale=HEAD):
        def tone(p, c):
            if c.mat != "hide":
                return mix(tint(c, 1 - .5 * smoothstep(.10, .0, p[2])), SOOT, .9 * smoothstep(.42, .56, p[2]))
            return mix(head_hide((p[0], min(.02, p[1]), p[2]), c, lip=.005), OCHRE, .55 * smoothstep(-.036, -.062, p[1] + .012 * rough(p, .06, 5)) * smoothstep(.60, .35, p[2]))
        hull(s, jaw.rings(2, across), [OXBLOOD, MOUTH], "jaw", pick=lambda i, k: int((k if k < 8 else 15 - k) == 0), dirt=.7, paint=tone)
        s.limb([((0, -.004, .03), (.046, .016)), ((.004, .008, .15), (.050, .016)), ((0, .006, .28), (.038, .012)), ((-.006, .012, .40), (.024, .008)), ((-.010, .020, .47), (.004, .003))],
               TONGUE, "jaw", sides=7, front=(0, 1, 0), ao=.6, dirt=0, dent=(.003, .04))
        for k in (-1, 1):
            for i in range(11):
                z = .115 + .0465 * i + rng.uniform(-.008, .008)
                ln = (.026, .030, .036, .028, .040, .030, .026, .034, .060, .046, .030)[i] * rng.uniform(.75, 1.15)
                if rng.random() < .13:
                    continue
                p = jaw.on(z, 1.2, k)[0]
                p.y -= .010
                spike(s, p, p + Vector((rng.uniform(.000, .008) * k, .014 + ln, -.12 * ln + rng.uniform(-.006, .006))), .0090 if ln < .042 else .0125, tint(TOOTH, rng.uniform(.62, 1.0)), "jaw", ao=.4, dirt=.5)
            for z, ln in ((.03, .085), (.105, .055), (.19, .040), (.30, .030), (.44, .035)):
                p, n = jaw.on(z, 3.7, k)
                ln *= rng.uniform(.6, 1.2)
                horn(s, [p - n * .010, p + n * ln * .45 + Vector((0, -.1, -.35)) * ln, p + n * ln * .6 + Vector((0, -.2, -1.0)) * ln], [.013, .009, .0015], "jaw", per=1, sides=5, tones=(SOOT, HORN_ROOT, HORN))


def cheek(s, k):
    """Skin and sinew stretched from lip to jaw at the corner of the mouth."""
    r = s.rig
    tilt = turn(JAW_REST)

    def down(y, z):
        """A point of the jaw's own space, seen from the skull's."""
        return (r["jaw"] - r["head"]) / HEAD + tilt @ Vector((0, y, z))

    def skin(u, v):
        top = Vector((.128 * k, -.044, -.030 + .150 * u))
        low = down(.002, -.020 + .125 * u)
        low.x = .118 * k
        p = top.lerp(low, v)
        p.x -= .022 * k * sin(pi * v) * (.4 + .6 * u)
        p.z -= .040 * sin(pi * v) * u
        return p
    y0, y1 = (r["head"] + skin(.5, v) * HEAD for v in (0, 1))
    s.sheet(skin, 2, 4, .008, mix(MOUTH, SOOT, .35), lambda p: ("head", "jaw", min(1.0, max(0.0, (y0.y - p[1]) / (y0.y - y1.y)))), ao=.6)


def frill(s, k, rng):
    """Four bony rays behind the cheek with rags of skin between them, on their own hinge so they can flare."""
    bone = "frill.L" if k > 0 else "frill.R"
    root = [Vector((.112 * k, .066 - .040 * i, -.055)) for i in range(4)]
    tips = [root[i] + Vector((a * k, b, c)) * rng.uniform(.78, 1.05)
            for i, (a, b, c) in enumerate(((.085, .110, -.200), (.140, .050, -.250), (.150, -.030, -.235), (.110, -.105, -.165)))]
    for i, (a, b) in enumerate(zip(root, tips)):
        horn(s, [a, a.lerp(b, .5) + Vector((.012 * k, .006, 0)), b], [.015, .010, .002], bone, per=1, sides=5, tones=(SOOT, PLATE, HORN), seed=i)

    def web(u, v):
        i = min(2, int(u * 3))
        f = u * 3 - i
        return root[i].lerp(root[i + 1], f).lerp(tips[i].lerp(tips[i + 1], f), (.90 - .26 * sin(pi * f) - .34 * ragged(u, 7, 2 + k)) * v)
    s.sheet(web, 9, 2, .005, WEB, bone, ao=.6, paint=lambda p, c: mix(WEB_ARM, WEB, smoothstep(.10, .24, abs(p[0]) - .3 * p[2] - .02) * .8))


# ------------------------------------------------------------------------- limbs
def claws(s, rng, at, bone, *, reach=.20, wide=.115, floor=.135, toes=(-36, -10, 16, 44), spur=True):
    """A heavy paw: palm, thick knuckled toes on worn pads, dark claws blunted by stone. at: ankle; the ground is ``floor`` below it."""
    with s.at(at):
        s.limb([((0, -floor + .058, -.078), (wide * .42, .034)), ((0, -floor + .084, -.020), (wide * .92, .076)), ((0, -floor + .066, .070), (wide * 1.02, .060)),
                ((0, -floor + .048, .125), (wide * .78, .038))], SOOT, bone, sides=8, front=(0, 1, 0), crease=75, dent=(.006, .05), dirt=.8)
        for i, turned in enumerate(toes):
            ln = reach * (1.0, 1.10, 1.06, .86)[i] * rng.uniform(.95, 1.05)
            fat = rng.uniform(.92, 1.08)
            with s.at((wide * .72 * turned / 40, -floor, .020), rot=(0, turned, 0)):
                s.limb([((0, .054, 0), (.040, .046)), ((0, .066, ln * .34), (.044 * fat, .054)), ((0, .056, ln * .56), (.034, .040)), ((0, .058, ln * .80), (.042 * fat, .047)),
                        ((0, .042, ln * 1.02), (.030, .033))], tint(mix(SOOT, OXBLOOD, .18), rng.uniform(.9, 1.3)), bone, sides=6, front=(0, 1, 0), crease=65, dent=(.004, .03), dirt=.8)
                horn(s, [(0, .052, ln * .94), (0, .066, ln * 1.22), (0, .044, ln * 1.46), (0, .008, ln * 1.60)], [(.022, .028), (.020, .024), (.013, .017), .004], bone, per=1, sides=5,
                     front=(0, 1, 0), tones=(HORN_ROOT, M.bone("#4d3f33"), HORN), snapped=.25 if rng.random() < .18 else 0, seed=i, ao=.5, dirt=.7)
        if spur:
            horn(s, [(-.045, -floor + .080, -.070), (-.062, -floor + .062, -.130), (-.060, -floor + .018, -.180)], [.026, .020, .003], bone, per=1, sides=5, dirt=.7)


def leg_hide(p, c):
    """Oxblood at the shoulder, burnt to soot by the ankle; dustier inside."""
    x, y, z = p
    c = mix(red(p, 3), UMBER, .6 * smoothstep(.36, .26, x))
    return mix(c, SOOT, max(smoothstep(.74, .26, y + .16 * rough(p, .18, 2)), .75 * smoothstep(1.00, 1.24, y + .08 * rough(p, .1, 4))))


def legs(s, rng):
    r = s.rig
    # Front leg: shoulder blade, deltoid and triceps, a bony elbow, corded forearm, tendons at the wrist.
    a, f, w = r["arm.L"], r["fore.L"], r["paw.L"]
    front = [(a + Vector((-.10, .25, -.06)), (.070, .120)), (a + Vector((-.01, .12, -.03)), (.120, .200)), (a.lerp(f, .28), (.128, .176)),
             (a.lerp(f, .62), (.098, .126)), (a.lerp(f, .94), (.074, .092)), (f.lerp(w, .16), (.086, .106)), (f.lerp(w, .40), (.080, .092)),
             (f.lerp(w, .72), (.054, .058)), (w, (.060, .064)), (w + Vector((0, -.06, .035)), (.044, .040))]
    fore = muscles((.14, 75, .10, 40, .16), (.27, 165, .09, 42, .32), (.24, 112, .11, 15, -.15), (.12, 15, .09, 30, .16), (.43, 180, .045, 28, .50), (.445, 0, .045, 40, -.14),
                   (.55, 55, .07, 40, .22), (.55, 100, .09, 14, -.10), (.59, 175, .09, 30, .14), (.76, 0, .09, 15, .20), (.76, 178, .08, 17, .38), (.76, 90, .08, 30, -.10))
    # Hind leg: a great haunch, a knee, calf and a heel string standing clear of the bone.
    t, k, h, o = r["thigh.L"], r["shin.L"], r["hock.L"], r["foot.L"]
    hind = [(t + Vector((-.10, .23, -.05)), (.075, .130)), (t + Vector((-.01, .11, -.03)), (.132, .230)), (t.lerp(k, .35), (.142, .222)),
            (t.lerp(k, .70), (.110, .160)), (k + Vector((0, 0, .02)), (.084, .104)), (k.lerp(h, .22), (.086, .116)), (k.lerp(h, .52), (.062, .082)),
            (k.lerp(h, .88), (.044, .052)), (h + Vector((0, 0, -.01)), (.050, .062)), (h.lerp(o, .5), (.046, .050)), (o, (.064, .056))]
    rear = muscles((.26, 15, .10, 38, .14), (.28, 168, .10, 36, .18), (.26, 95, .12, 16, -.13), (.24, 60, .09, 24, .08), (.41, 0, .05, 34, .26), (.52, 175, .07, 40, .28), (.52, 85, .10, 15, -.12),
                   (.71, 180, .08, 16, .62), (.70, 130, .08, 18, -.20), (.80, 180, .035, 30, .30), (.91, 0, .07, 16, .22), (.91, 180, .07, 18, .20))
    for which in "LR":
        with s.side(which):
            for points, shape, bones, size in ((front, fore, ("arm.L", "fore.L", "paw.L"), {}),
                                               (hind, rear, ("thigh.L", "shin.L", "hock.L", "foot.L"), dict(toes=(-28, 2, 32), reach=.215, wide=.112, floor=.105, spur=False))):
                path = [(Vector(q[:3]), (q[3], q[4])) for q in spline([(*p, *rr) for p, rr in points], 2)]
                s.limb(path, OXBLOOD, bend(r, bones), sides=12, shape=shape, crease=75, dent=(.007, .07), paint=leg_hide)
                # Armour over the muscle: a few big uneven plates, more on the shoulder than below.
                for q, angle, wide in ((2.0, 88, .125), (1.9, 54, .150), (1.7, 112, .120), (1.6, 24, .115), (1.3, 76, .160), (1.0, 48, .130)):
                    if rng.random() < .14:
                        continue
                    p, normal, down = on_limb(path, shape, q + rng.uniform(-.2, .2), angle + rng.uniform(-9, 9))
                    wide *= rng.uniform(.75, 1.2)
                    scute(s, rng, p, normal + Vector((0, .1, 0)), down, wide, wide * 1.15, tint(mix(SHELL, PLATE, .6), rng.uniform(.85, 1.25)), bones[0],
                          lift=.10, keel=1.3, round=.13)
                claws(s, rng, r[bones[-1]], bones[-1], **size)
            horn(s, [f + Vector((.01, .00, -.09)), f + Vector((.03, .03, -.17)), f + Vector((.04, .10, -.26))], [.030, .021, .002], "fore.L", per=2, sides=6, growth=.12, snapped=0 if which == "L" else .4)
            horn(s, [h + Vector((0, .02, -.05)), h + Vector((.005, .035, -.12)), h + Vector((.01, .08, -.19))], [.022, .016, .002], "hock.L", per=2, sides=5, growth=.1, snapped=0 if which == "R" else .4)
            # Loose skin at the elbow, from armpit to forearm.
            top, low = a.lerp(f, .35) + Vector((-.02, 0, -.13)), f.lerp(w, .20) + Vector((-.01, 0, -.07))
            s.sheet(lambda u, v: top.lerp(low, u) + Vector((-.012 * sin(9 * u), 0, -.085 * sin(pi * u) * v + .03 * (1 - v))), 5, 1, .012, UMBER, bend(r, ("arm.L", "fore.L", "paw.L")), paint=leg_hide)
    # Long rakes down the left shoulder, a spear head's worth of shaft left in the right haunch.
    path = [(Vector(q[:3]), (q[3], q[4])) for q in spline([(*p, *rr) for p, rr in front], 2)]
    for j in range(2):
        scar(s, [on_limb(path, fore, 2.2 + .55 * i, 30 + 16 * j + 12 * i)[0] * 1.004 for i in range(6)], .009, "arm.L")
    path = [(Vector(q[:3]), (q[3], q[4])) for q in spline([(*p, *rr) for p, rr in hind], 2)]
    p, normal, _ = on_limb(path, rear, 2.6, 100)
    with s.side("R"):
        stub(s, rng, p, normal + Vector((.1, .5, -.5)), .26, .014, "thigh.L")


# ------------------------------------------------------------------------- wings
def wing(s, rng, tears, holes, sewn):
    """Left wing, sculpted wide open: arm, four jointed fingers, an elbow spur and old leather between them.

    tears: {panel: [(where across, how deep)]}. holes: {panel: [(column, row, size)]}. sewn: panels crossed by a healed rip."""
    r = s.rig
    rest = fan(OPEN["lead"], OPEN["trail"], OPEN["fan"])
    a, e, w = r["wing.L"], r["ulna.L"], r["finger0.L"]
    up = Vector((0, 1, 0))

    def root(p, soft=bend(r, ("wing.L", "ulna.L", "finger0.L"), .05)):
        """The shoulder end of the arm grows out of the back."""
        d = (Vector(p) - a).dot((e - a).normalized())
        return ("chest", "wing.L", smoothstep(-.12, .12, d)) if d < .12 else soft(p)

    def arm_hide(p, c):
        return mix(SOOT, red(p, 6), smoothstep(1.20, .20, (Vector(p) - a).length + .25 * rough(p, .2, 3)))
    arm = [(a + Vector((-.15, -.10, .02)), (.12, .15)), (a + Vector((-.04, -.03, 0)), (.115, .135)), (a.lerp(e, .16), (.094, .112)), (a.lerp(e, .45), (.076, .090)), (a.lerp(e, .85), (.046, .050)),
           (e, (.052, .056)), (e.lerp(w, .15), (.060, .066)), (e.lerp(w, .42), (.050, .056)), (e.lerp(w, .75), (.032, .034)), (e.lerp(w, .95), (.034, .034)), (w, (.040, .038))]
    s.limb([(tuple(q[:3]), (q[3], q[4])) for q in spline([(*p, *rr) for p, rr in arm], 2)], OXBLOOD, root, sides=8, crease=75, dent=(.006, .06), paint=arm_hide,
           shape=muscles((.24, 0, .10, 40, .16), (.26, 180, .12, 40, .18), (.25, 80, .12, 18, -.10), (.60, 30, .08, 40, .16), (.60, 90, .10, 16, -.12), (.82, 180, .10, 20, .35), (.52, 90, .04, 40, .16)))
    # Thumb claw at the wrist, thorn at the elbow, plates along the arm.
    horn(s, [w + Vector((0, .01, .02)), w + Vector((.03, .055, .11)), w + Vector((.09, .035, .19)), w + Vector((.13, -.02, .23))], [.026, .020, .012, .002], "ulna.L", per=2, sides=6)
    horn(s, [e + Vector((-.01, .02, .01)), e + Vector((-.03, .09, .04)), e + Vector((-.08, .15, .05))], [.024, .016, .002], "ulna.L", per=2, sides=5, snapped=0 if sewn == (1,) else .4)
    for i in range(6):
        q, size = .10 + .15 * i + rng.uniform(-.03, .03), rng.uniform(.75, 1.2)
        scute(s, rng, a.lerp(e, q) + up * (.092 - .040 * q), up, e - a, .095 * size, .125 * size, mix(SHELL, PLATE, .4), "wing.L", lift=.14, fine=False)
        if i % 2 or size > .9:
            scute(s, rng, e.lerp(w, q) + up * (.058 - .024 * q), up, w - e, .066 * size, .090 * size, mix(SHELL, PLATE, .3), "ulna.L", lift=.14, fine=False)

    def finger(i, v):
        """Point on finger i (4 is the elbow spur) at fraction v of its length; fingers bow a little."""
        if i == 4:
            return e + spur_dir(rest[3][0]) * SPUR * v
        d, back = rest[i]
        return w + d * FINGERS[i] * v + back * (.055 * FINGERS[i] * (sin(pi * v) - .2 * v))
    for i in range(4):
        steps = [v / 40 for v in range(41)]
        bone = lookup([finger(i, v) for v in steps], [(f"finger{i}.L", f"tip{i}.L", smoothstep(KNUCKLE - .05, KNUCKLE + .05, v)) for v in steps])
        thick = 1.15 if i == 0 else rng.uniform(.88, 1.05)
        s.limb([(finger(i, v), t * thick) for v, t in ((0, .032), (.10, .024), (.30, .017), (KNUCKLE - .06, .019), (KNUCKLE, .026), (KNUCKLE + .07, .016), (.90, .010))],
               mix(SHELL, PLATE, .5), bone, sides=6, crease=70, dent=(.003, .04))
        horn(s, [finger(i, .87), finger(i, .94), finger(i, 1.0) + rest[i][1] * .025], [.012, .009, .002], f"tip{i}.L", per=1, sides=5, snapped=.3 if rng.random() < .2 else 0)
    horn(s, [finger(4, v) for v in (0, .5, 1)], [.026, .016, .002], "spur.L", per=2, sides=6, tones=(SOOT, PLATE, HORN))

    # The inmost panel is sewn to the dragon's side.
    flank = [a + Vector((-.04, -.02, -.02)), surface(10.0, 62, lift=-.03)[0], surface(8.9, 58, lift=-.03)[0]]

    def side(v):
        return flank[0].lerp(flank[1], v * 2) if v < .5 else flank[1].lerp(flank[2], v * 2 - 1)
    for i in range(5):
        webbing(s, rng, i, lambda v, i=i: finger(i, v), (lambda v, i=i: finger(i + 1, v)) if i < 4 else side, tears.get(i, ()), holes.get(i, ()), i in sewn)

    # The small sail in front of the elbow.
    pts, skins = [], []

    def sail(u, v):
        bone = a.lerp(e, u * 2) if u < .5 else e.lerp(w, u * 2 - 1)
        pts.append(bone.lerp(a.lerp(w, u) + Vector((0, 0, .035 + .02 * sin(pi * u))), v * (1 - .30 * ragged(u, 5, FINGERS[0] + len(sewn)))))
        skins.append(("wing.L", "ulna.L", smoothstep(.3, .7, u)))
        return pts[-1]
    s.sheet(sail, 8, 1, .007, WEB_ARM, lookup(pts, skins), ao=.5, paint=lambda p, c: mix(WEB_ARM, WEB, .45 + .3 * rough(p, .1)))


def webbing(s, rng, i, left, right, tears, holes, sewn):
    """Panel i, stretched between two edges, its hem in rags. Every point knows its two bones, so it folds like a fan."""
    n, rows, sag, seed = (8, 7, .20, i + 2.3) if i < 3 else (7, 7, .24, i + 5.1)
    cols = sorted({*(k / n for k in range(n + 1)), *(min(.96, max(.04, u + d)) for u, _ in tears for d in (-.035, 0, .035))})
    pts, skins, tones = [], [], []

    def reach(u):
        torn = max([0.0, *(deep * max(0.0, 1 - abs(u - at) / .06) for at, deep in tears)])
        return sag * sin(pi * u) ** .8 + .16 * ragged(u, 5, seed, 1.2) * min(1, 8 * u, 8 * (1 - u)) + torn

    def panel(u, v):
        """Where the leather is, and how far down the fingers that lies."""
        f = v * .97 * (1 - min(.52, reach(u)) * v)
        return left(f).lerp(right(f), u) - Vector((0, .075 * sin(pi * u) * sin(pi * min(1, .25 + v * .7)), 0)), f
    grid = [[(u, j / rows) for u in cols] for j in range(rows + 1)]
    w, gone, rim = len(cols), set(), {(j, k) for j in range(rows + 1) for k in range(len(cols)) if j in (0, rows) or k in (0, len(cols) - 1)}
    for ck, cj, size in holes:                              # a hole is four cells wide, its edge pulled into a ragged ring
        u0, v0 = grid[cj][ck]
        for dk, dj in ((-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0)):
            far = size * rng.uniform(.65, 1.25) / (1.41 if dk and dj else 1)
            grid[cj + dj][ck + dk] = (u0 + dk * far, v0 + dj * far * .85)
            rim.add((cj + dj, ck + dk))
        gone |= {(cj + dj, ck + dk) for dk in (-1, 0) for dj in (-1, 0)}
    top = np.array([[panel(u, v)[0] for u, v in row] for row in grid], float)
    normal = np.cross(np.gradient(top, axis=1), np.gradient(top, axis=0))
    normal /= np.maximum(1e-9, np.linalg.norm(normal, axis=2, keepdims=True))
    for row in grid:
        for u, v in row:
            p, f = panel(u, v)
            pts.append(p)
            skins.append(web_skin(i, u, f))
            tones.append(web_tone(u, v, p, seed))
    # Two skins that meet at every edge.
    size, verts, faces = w * (rows + 1), [], []
    for lift in (.003, -.003):
        verts += [Vector(top[j, k] + normal[j, k] * lift * ((j, k) not in rim)) for j in range(rows + 1) for k in range(w)]
    for j in range(rows):
        for k in range(w - 1):
            if (j, k) not in gone:
                q = [j * w + k, j * w + k + 1, (j + 1) * w + k + 1, (j + 1) * w + k]
                faces += [q, [size + x for x in q[::-1]]]
    faces = [[x - size if x >= size and divmod(x - size, w) in rim else x for x in q] for q in faces]
    s.solid(verts, faces, WEB, lookup(pts, skins), crease=55, ao=.40, edge=0, dirt=.45, paint=lambda p, c, near=lookup(pts, tones): near(p))

    def seam(path, radii, color):
        line, spots, known = spline(path, 2), [], []
        for u, v in line:
            p, f = panel(u, v)
            spots.append(p)
            known.append(web_skin(i, u, f))
        s.limb([(p, t) for p, t in zip(spots, np.interp(np.linspace(0, 1, len(spots)), np.linspace(0, 1, len(radii)), radii))], color, lookup(spots, known), sides=3, crease=90, ao=.3, edge=0)
    # Veins: a trunk that forks and forks again.
    lean = rng.uniform(-.08, .08)
    vein = mix(WEB_ARM, WEB, .25)
    seam([(.04, .16), (.30, .34), (.46 + lean, .60), (.44 + lean * 2, .90)], (.009, .007, .005, .002), vein)
    seam([(.30, .34), (.20, .58), (.22 - lean, .84)], (.006, .004, .002), vein)
    seam([(.46 + lean, .56), (.68, .70), (.78 + lean, .88)], (.005, .004, .002), vein)
    seam([(.96, .20), (.78, .40), (.70, .56)], (.007, .005, .002), vein)
    if sewn:
        seam([(.16, .52), (.36, .46), (.58, .52), (.84, .43)], (.004, .010, .009, .003), M.leather("#8a5c42"))


def web_tone(u, v, p, seed):
    """Dark hide by the arm and along the bones, thinning to dusty tan with the light behind it; stained, never even."""
    bone = 1 - sin(pi * u) ** .5
    t = smoothstep(.02, .80, v + .16 * rough(p, .22, seed)) * (1 - .35 * bone)
    c = mix(WEB_ARM, WEB, min(1, t * 1.7)) if t < .59 else mix(WEB, WEB_PALE, (t - .59) / .41)
    c = mix(c, WEB_ARM, max(.25 * smoothstep(.2, .9, rough(p, .13, seed + 4)), .5 * smoothstep(.93, 1.0, v)))
    return tint(c, 1 + .14 * rough(p, .06, seed))


def web_skin(panel, u, v):
    part = "finger" if v <= KNUCKLE else "tip"
    if panel < 3:
        return f"{part}{panel}.L", f"{part}{panel + 1}.L", u
    if v < .02:                                         # along the arm itself
        return ("ulna.L", "ulna.L", 0.0) if panel == 3 else ("wing.L", "wing.L", 0.0)
    if panel == 3:
        return f"{part}3.L", "spur.L", u
    return "spur.L", "chest" if v < .75 else "spine", u


def fire(s):
    """Tongues of flame, kept inside the ribs until the dragon breathes."""
    size = [(.060, .36), (.085, .46), (.110, .54), (.105, .54), (.100, .54), (.145, .62), (.140, .60), (.165, .66), (.155, .64), (.200, .70)]
    for i, (r, ln) in enumerate(size):
        with s.at(s.rig[f"fire.{i}"]):
            s.limb([((0, 0, 0), .25 * r), ((.10 * r, 0, .15 * ln), .78 * r), ((0, .08 * r, .36 * ln), r), ((-.20 * r, .10 * r, .60 * ln), .70 * r),
                    ((-.05 * r, .30 * r, .82 * ln), .30 * r), ((.25 * r, .55 * r, ln), .02 * r)], (1, 1, 1), f"fire.{i}", sides=6,
                   shape=lambda a, t: 1 + .40 * cos(3 * a + 7 * t), glow=1, ao=0, edge=0, paint=burn(i * .20, ln))


def burn(start, length):
    """Flame colour along a tongue: white hot, gold, orange, red. start: how far down that road its root is."""
    hot = [rgb(c) for c in ("#fff1b8", "#ffc436", "#f57a18", "#b52c0a")]

    def color(p, _):
        t = min(2.999, max(0.0, start + 1.8 * p[2] / length))
        return mix(hot[int(t)], hot[int(t) + 1], t - int(t))
    return color


def build():
    rig = DragonRig()
    s = Sculpt(rig)
    rng = Random(12)
    trunk(s, rng)
    skull(s, rng)
    legs(s, rng)
    with s.side("L"):
        wing(s, rng, {0: [(.38, .22)], 1: [(.62, .30)], 3: [(.45, .26)]}, {1: [(3, 5, .075)], 2: [(6, 4, .060)], 4: [(3, 4, .080)]}, (0, 3))
    with s.side("R"):
        wing(s, rng, {0: [(.60, .26)], 2: [(.40, .34), (.74, .18)], 4: [(.55, .24)]}, {0: [(4, 5, .065)], 1: [(6, 3, .055), (3, 6, .070)], 3: [(4, 4, .080)]}, (1,))
    fire(s)
    return dict(sculpt=s, height=2.0, stride=STRIDE, clips={
        "idle": Clip(3.5, lambda t: solve(rig, idle(t)), True),
        "walk": Clip(.98, lambda t: solve(rig, walk(t)), True, travel=STRIDE),
        "attack": clip(rig, .95, breath(), READY, impact=.55),
        "attack2": clip(rig, .95, swipe(), READY, impact=.52),
        "hurt": clip(rig, .50, recoil(), READY),
        "dead": clip(rig, 1.5, collapse(), READY),
    })


# --------------------------------------------------------------------------- poses
STRIDE, STANCE = 2.2, .54
READY = {**BASE, "tail_y": (3, 6, 9, 11, 11, 8, 2, -8), "tail_p": (0, 0, 0, 0, 0, 0, 0, 4), "head": (8, 0, 0), "jaw": 4, "lid": -20}


def add(a, *more):
    return tuple(sum(v) for v in zip(a, *more))


def bump(t, start, end):
    """0..1..0 over part of a loop."""
    return sin(pi * min(1, max(0, (t - start) / (end - start)))) ** 2


def idle(t):
    """Slow bellows of breath, a wary look round, the wings shrugged and settled, a flick of the tail tip."""
    q = dict(READY)
    b = wave(t)
    look = wave(t, 1, .08) + .35 * wave(t, 2, .2)
    q["body"] = (.018 * wave(t, 1, .3), -.010 + .014 * b, .008 * wave(t, 1, .1))
    q["chest_r"] = (-1.8 * b, 0, 1.0 * wave(t, 1, .3))
    q["neck_p"] = (1.5 * b, 2.0 * b, -1.0 * b, -2.0 * wave(t, 1, -.08), -2.0 * wave(t, 1, -.12))
    q["neck_y"] = [k * look for k in (2, 4, 6, 6, 5)]
    q["head"] = add(READY["head"], (3 * wave(t, 1, -.15) + 2 * wave(t, 2, .1), 34 * wave(t, 1, .05) + 9 * wave(t, 2, .17), 5 * wave(t, 1, .2)))
    q["jaw"] = READY["jaw"] + 3 * b + 13 * bump(t, .52, .78)
    q["frill"] = 7 * bump(t, .50, .80)
    q["lid"] = READY["lid"] + 118 * (bump(t, .235, .295) + bump(t, .855, .915)) - 12 * bump(t, .5, .8)
    flick = bump(t, .30, .44) - .7 * bump(t, .38, .52)
    q["tail_y"] = add(READY["tail_y"], [2.6 * wave(t, 1, -.075 * i) * (.5 + .18 * i) for i in range(TAIL)],
                      (0, 0, 0, 0, 2 * flick, 8 * flick, 18 * flick, 26 * flick))
    q["tail_p"] = add(READY["tail_p"], [.7 * wave(t, 1, -.075 * (i + 2)) for i in range(TAIL)], [abs(flick) * k for k in (0, 0, 0, 0, 0, 2, 5, 8)])
    for s, k in (("L", 1), ("R", -1)):
        w = blend(HALF, FLARE, .05 + .04 * b + .24 * bump(t, .60, .92))
        w["fan"] += 4 * wave(t, 1, .1 * k)
        q.update(wings(w, s))
    return q


def step(t, reach, lift, toe_off, toe_on):
    """(up, forward), toe pitch for one paw. t = 0 is touchdown."""
    t %= 1.0
    if t < STANCE:
        u = t / STANCE
        return 0.0, reach * (1 - 2 * u), toe_off * smoothstep(.66, 1, u)
    u = (t - STANCE) / (1 - STANCE)
    return (lift * sin(pi * u ** .85) ** 1.2, -reach + 2 * reach * smoothstep(0, 1, u),
            toe_off * (1 - smoothstep(0, .55, u)) + toe_on * sin(pi * min(1, max(0, (u - .35) / .65))))


def walk(t):
    """A stalking prowl: four heavy beats, shoulders rolling, the neck reaching low and swinging against the tail."""
    q = dict(READY)
    reach = STRIDE * STANCE / 2
    for leg, s, phase, lift, off, on, ahead in (("hind", "L", 0, .17, 46, -8, .02), ("front", "L", -.24, .20, 28, 30, .04),
                                                ("hind", "R", -.5, .17, 46, -8, .02), ("front", "R", -.74, .20, 28, 30, .04)):
        y, z, toe = step(t + phase, reach, lift, off, on)
        q[f"{leg}_{s}"] = (-.05 if leg == "front" else -.03, y, z + ahead)
        q[f"{leg}_toe_{s}"] = toe
    beat, sway = wave(t, 2, .08), wave(t, 1, -.10)
    q["body"] = (.030 * wave(t, 1, .12), -.105 + .020 * beat, 0)
    q["body_r"] = (1.0 + 1.4 * wave(t, 2, .2), 5 * wave(t, 1, .25), 3.0 * wave(t, 1, .02))
    q["spine_r"] = (0, -3 * wave(t, 1, .25), 0)
    q["chest_r"] = (1.5 * wave(t, 2, .45), -9 * wave(t, 1, .02), -4.5 * wave(t, 1, .1))
    q["neck_p"] = (16 + 1.5 * beat, 12, 2 - 2 * beat, -10, -14)
    q["neck_y"] = [k * sway for k in (5, 4, 1, -3, -4)]
    q["head"] = (12 + 2.5 * wave(t, 2, -.1), 5 * sway, 3 * sway)
    q["jaw"] = 9 + 2 * wave(t, 2, .3)
    q["tail_y"] = [(3.0 + 1.1 * i) * wave(t, 1, .42 - .085 * i) for i in range(TAIL)]
    q["tail_p"] = add((2, 1, 0, 0, 0, 0, 1, 4), [1.2 * wave(t, 2, -.1 * i) for i in range(TAIL)])
    for s, k in (("L", 1), ("R", -1)):
        w = blend(HALF, FLARE, .04 + .05 * wave(t, 2, -.12) + .05 * k * wave(t, 1, .1))
        w["fan"] = 48 + 4 * wave(t, 2, -.2)
        q.update(wings(w, s))
    return q


def breath():
    """Rear back with the wings flung open, then lunge low with the jaws wide and pour out fire."""
    wind = dict(body=(0, -.02, -.17), body_r=(-17, 0, 0), spine_r=(-7, 0, 0), chest_r=(-8, 0, 0), neck_p=(-14, -14, -8, 18, 26), head=(-2, 0, 0), jaw=16, lid=-30,
                frill=18, tail_p=(10, 7, 4, 1, 0, 0, 3, 8), tail_y=(1, 2, 3, 4, 4, 2, 0, -4), front_L=(.00, .42, .06), front_R=(.02, .30, -.02),
                front_toe_L=34, front_toe_R=28,
                **wings(FLARE, hum=(.62, .78, -.10), lead=(.70, .72, -.02)))
    pour = dict(body=(0, -.12, .20), body_r=(8, 0, 0), spine_r=(3, 0, 0), chest_r=(6, 0, 0), neck_p=(26, 20, 4, -18, -24), head=(13, -5, 0), jaw=46, frill=30, lid=-10,
                tail_p=(-3, -2, 0, 2, 4, 6, 8, 10), tail_y=(-1, -2, -3, -3, -2, 0, 3, 6), front_L=(.09, 0, .16), front_R=(.09, 0, .10), fire=.9,
                **wings(FLARE, hum=(.80, .48, -.36), ulna=(.80, .52, .30), lead=(.93, .36, -.06), trail=(.10, -.45, -.9)))
    sweep = dict(pour, head=(15, 7, 0), neck_y=(0, 2, 3, 2, 2), jaw=43, fire=1.5)
    ebb = dict(pour, head=(12, 0, 0), jaw=34, fire=2.0, body=(0, -.10, .17))
    shut = dict(ebb, fire=2.4, jaw=22, body=(0, -.06, .10), neck_p=(16, 13, 3, -11, -14), body_r=(4, 0, 0))
    return [(0, {}), (.30, wind, "stop"), (.40, dict(wind, jaw=26, head=(-8, 0, 0), body=(0, -.01, -.19))),
            (.50, dict(pour, fire=.05, jaw=42, body=(0, -.09, .15))), (.58, pour), (.70, sweep), (.80, ebb), (.87, shut), (1, dict(fire=3), "stop")]


def swipe():
    """Weight onto the left paw, the right one hooked high, then a raking claw across the front."""
    wind = dict(body=(.07, .02, -.10), body_r=(-8, -10, 5), spine_r=(-4, -6, 2), chest_r=(-8, -12, 8), neck_p=(-8, -8, -4, 8, 12), neck_y=(4, 6, 6, 5, 4),
                head=(10, 14, -8), jaw=26, frill=22, front_R=(.52, 1.22, .22), front_toe_R=-50, lid=-20, front_L=(.05, 0, .04), tail_y=(-6, -9, -11, -12, -10, -7, -4, 0),
                **wings(FLARE, "R", hum=(.52, .84, -.10)), **wings(blend(HALF, FLARE, .8), "L"))
    rake = dict(body=(-.03, -.10, .17), body_r=(7, 16, -5), spine_r=(3, 8, -2), chest_r=(6, 14, -8), neck_p=(6, 6, 2, -5, -8), neck_y=(-5, -7, -7, -4, -3),
                head=(20, -8, 10), jaw=36, frill=28, front_R=(.00, .74, .95), front_toe_R=-14, lid=-10, front_L=(.10, 0, .10), tail_y=(9, 13, 16, 17, 16, 12, 6, -6),
                **wings(blend(HALF, FLARE, .75), "R"), **wings(FLARE, "L", hum=(.62, .74, -.22)))
    through = dict(rake, front_R=(-.52, .16, .62), front_toe_R=24, neck_p=(12, 10, 3, -8, -11), chest_r=(8, 18, -9), body_r=(8, 18, -5),
                   tail_y=(11, 16, 20, 22, 20, 15, 8, -4))
    return [(0, {}), (.34, wind, "stop"), (.52, rake, "hit"), (.66, through, "stop"), (.86, dict(front_R=(0, .06, .05), jaw=12)), (1, {}, "stop")]


def recoil():
    """Head whipped up and aside in a roar, wings jerked open."""
    hit = dict(body=(.03, -.05, -.13), body_r=(-6, 5, 4), chest_r=(-6, 5, 3), neck_p=(-14, -10, -4, 6, 6), neck_y=(6, 9, 9, 6, 4), head=(-24, 30, -14), jaw=42, lid=45,
               frill=30, front_L=(.02, .05, -.03), tail_y=(-4, -6, -6, -4, 0, 6, 12, 16), tail_p=(3, 4, 3, 1, 0, 0, 2, 6), **wings(blend(HALF, FLARE, .72)))
    return [(0, {}), (.30, hit, "stop"), (.52, dict(hit, head=(-18, 22, -10), jaw=34)), (1, {}, "stop")]


def collapse():
    """A last roar at the sky, the legs give way, and the whole beast crashes down with neck and wings flung out."""
    roar = dict(body=(0, -.03, -.10), body_r=(-9, 0, 3), chest_r=(-8, 0, 3), neck_p=(-14, -12, -6, 4, 6), neck_y=(-3, -4, -3, 0, 0), head=(-42, -10, 8), jaw=46, lid=-25,
                frill=30, **wings(FLARE, hum=(.62, .78, -.12)))
    sag = dict(body=(.05, -.30, .02), body_r=(5, 0, -8), chest_r=(6, 0, -5), neck_p=(4, 2, 0, 2, 6), neck_y=(4, 4, 2, 0, -4), head=(4, 10, -20), jaw=30,
               frill=16, sprawl=.55, front_L=(.20, 0, .22), front_R=(.10, 0, .06), hind_L=(.16, 0, -.10), hind_R=(.16, 0, .06), lay=.20, lid=40,
               **wings(blend(HALF, FLARE, .9)))
    down = dict(body=(.06, -.535, .06), body_r=(1, 0, -13), chest_r=(2, 0, -4), head=(3, -34, -22), jaw=8, frill=4, sprawl=1, lay=1, level=1, lid=104,
                front_L=(.34, 0, .60), front_R=(.58, 0, .12), hind_L=(.26, 0, -.52), hind_R=(.36, 0, -.62), hind_toe_L=40, hind_toe_R=45,
                **wings(dict(hum=(.80, .38, -.46), ulna=(.76, -.58, .30), lead=(.95, -.22, -.20), trail=(-.12, -.16, -1), fan=84, cup=3), "L"),
                **wings(dict(hum=(.74, .44, -.50), ulna=(.72, -.64, .28), lead=(.74, -.32, -.58), trail=(-.40, -.14, -.90), fan=54, cup=3), "R"))
    thud = dict(down, body=(.06, -.50, .06), body_r=(1, 0, -10), head=(-2, -34, -14), jaw=22)
    return [(0, {}), (.20, roar, "stop"), (.30, dict(roar, head=(-36, -4, 6))), (.50, sag), (.66, down, "hit"), (.74, thud), (.84, down, "stop"),
            (1, down, "stop")]
