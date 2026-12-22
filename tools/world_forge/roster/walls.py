"""The town wall, one piece per tile: curtain, piers, round corner towers, their ruins, the gatehouse and the quarry.

A straight piece fills x = -1.5..1.5 (one tile). +Z is the outside, with the battlements; -Z is the town side, with the
open walk and its kerb. Every piece has the same courses at both ends, and in every other course the last stone is cut
flat by the joint and painted alike on all pieces: the two halves read as one stone, so no joint shows.
"""
from math import cos, degrees, pi, sin, sqrt

import numpy as np
from mathutils import Vector

from kit import GLOW, IRON, OLD_TIMBER, ROPE, STONE, TIMBER, M, Build, rough, tint
from roster import model

HALF, WALK = 1.5, 2.1
STONES = [tint(c, k) for k in (.90, 1.0, 1.12) for c in STONE[:5]]      # numbered: a joint picks by number
PALE = [M.stone(c) for c in ("#a09a89", "#98907e", "#a69d8a")]
HEART = M.masonry("#756c5c")
RUBBLE = M.earth("#635847")
DARK = M.plain("#14110d")
COURSES = (-.42, .28, .62, .90, 1.26, 1.55, 1.96, 2.10)
PROUD = (.07, .03, .03, .03, .03, .03, .12)


def piece(name, **ao):
    return model(f"walls/{name}.glb", scale=.333, ground=False, **ao)


# ---- stones ---------------------------------------------------------------------------------
def lay(b, place, rows, start, end, *, length=.55, out=.03, proud=.035, deep=.05, gap=.018, ends="meet", skip=None, cracks=(),
        paints=STONES, tall=.12, chip=.4, wave=.03, edge=.035, **kw):
    """Rough stones in courses over any surface: place(s, y, out) -> point, s running along the course.

    rows: heights of the course lines. ends: "meet" (the next piece carries on), "stop" or "ring" (closes on itself).
    out: how far the faces stand out, one number or one per course. cracks: (s(y), half its width) of splits and
    arrow slits running up through the courses; s(y) is None where there is none."""
    rng, span, ring = b.rng, end - start, ends == "ring"
    phase = [rng.random() * 6.3 for _ in rows]
    verts, faces, tones = [], [], []

    def level(r, s):
        u = (s - start) / span
        ease = 0 if r in (0, len(rows) - 1) else 1 if ring else max(0, min(1, 5 * u, 5 * (1 - u)))
        return rows[r] + wave * ease * (sin(4 * pi * u + phase[r]) + .5 * sin(10 * pi * u + 2 * phase[r]))

    def stone(r, top, left, right, cut):
        lo, hi = rows[r], rows[top]
        mid = (left[0] + right[0]) / 2
        if skip and skip(mid, (lo + hi) / 2):
            return
        g, base = gap / 2, out[r] if isinstance(out, (list, tuple)) else out
        pts = [(left[0] + left[2], level(r, left[0]) + g, 0), (right[0] - right[2], level(r, right[0]) + g, 1),
               (right[1] - right[2], level(top, right[1]) - g, 1), (left[1] + left[2], level(top, left[1]) - g, 0)]
        pts = [(s, y, side) if cut[side] else (s + b.vary(.016), y + b.vary(.014), side) for s, y, side in pts]
        if rng.random() < chip and min(hi - lo, right[0] - left[0]) > .16:      # a corner knocked off
            k = rng.choice([i for i in range(4) if not cut[pts[i][2]]] or [0])
            if not cut[pts[k][2]]:
                (s, y, side), (s0, y0, _), (s1, y1, _) = pts[k], pts[k - 1], pts[(k + 1) % 4]
                p, q = rng.uniform(.12, .34), rng.uniform(.12, .34)
                pts[k:k + 1] = [(s + (s0 - s) * p, y + (y0 - y) * p, side), (s + (s1 - s) * q, y + (y1 - y) * q, side)]
        n, k = len(pts), len(verts)
        cs, cy = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
        lift = base + rng.random() * proud
        e = min(edge, .2 * (hi - lo), .2 * (right[0] - left[0]))
        verts.extend(place(s, y, -deep) for s, y, _ in pts)
        for s, y, side in pts:
            flat = cut[side]
            verts.append(place(s if flat else s + e * (1 if cs > s else -1), y + e * (1 if cy > y else -1), base + proud * .5 if flat else lift + b.vary(.010)))
        proudest = (Vector(place(cs, cy, 1)) - Vector(place(cs, cy, 0))) * rng.uniform(0, .014)
        verts.append(tuple(sum((Vector(v) for v in verts[k + n:]), Vector()) / n + proudest))
        tone = (4 * r + 2) % len(paints) if any(cut) else rng.randrange(len(paints))
        f = [(k + n + j, k + n + (j + 1) % n, k + 2 * n) for j in range(n)] + [(k + j, k + (j + 1) % n, k + n + (j + 1) % n, k + n + j) for j in range(n)]
        f.append(tuple(range(k + n - 1, k - 1, -1)))
        faces.extend(f)
        tones.extend([tone] * len(f))

    over, before = [], []       # stones that reach up from the course below; that course's joints
    for r in range(len(rows) - 1):
        lo, hi = rows[r], rows[r + 1]
        cut = ends == "meet" and r % 2 == 0
        first = (over[0][0][0] if over else start + rng.random() * length) if ring else start
        edge_gap = 0 if cut else gap / 2
        over = [(p, q) if p[0] >= first else tuple((s + span, t + span, g) for s, t, g in (p, q)) for p, q in over]
        fixed = [(first, first, edge_gap), (first + span, first + span, edge_gap)] + [j for pair in over for j in pair]
        for at, wide in cracks:
            if at(lo) is not None and at(hi) is not None:
                turn = span if ring and at(lo) < first else 0
                fixed.append((at(lo) + turn, at(hi) + turn, wide))
        fixed.sort()
        up, joints = [], []
        for p, q in zip(fixed, fixed[1:]):
            if (p, q) in over or q[0] - p[0] < .06:
                continue
            n = max(1, round((q[0] - p[0]) / (length * rng.uniform(.85, 1.2))))
            marks = np.cumsum([rng.uniform(.6, 1.45) for _ in range(n)])
            line = [p]
            for m in marks[:-1]:
                s = p[0] + (q[0] - p[0]) * m / marks[-1]
                if any(abs(s - o) < .07 for o in before):
                    s += .11 if s + .2 < q[0] else -.11
                lean = b.vary(.035)
                line.append((s - lean, s + lean, gap / 2))
            line.append(q)
            for left, right in zip(line, line[1:]):
                sides = (cut and left is fixed[0], cut and right is fixed[-1])
                inner = left is not fixed[0] and right is not fixed[-1] or ring
                high = inner and r + 2 < len(rows) - 1 and rng.random() < tall and right[0] - left[0] < length * 1.2 and (not up or left[0] > up[-1][1][0])
                high = high and all(at(y) is None or not left[0] - .1 < at(y) + k < right[0] + .1 for at, _ in cracks for y in rows[r + 1:r + 3] for k in (0, span))
                stone(r, r + 1 + bool(high), left, right, sides)
                if high:
                    up.append(((left[1], left[1], gap / 2), (right[1], right[1], gap / 2)))
            joints += [j[1] for j in line]
        over, before = up, joints
    b.solid(verts, faces, paints, face_colors=tones, **{"crease": 34, "edge": .8, **kw})


def block(b, lo, hi, color=None, *, cut=(False, False), e=.032, vary=.012, peak=.012, warp=None):
    """A squared stone from corner ``lo`` to ``hi``, its upper edges worn. cut: ends sawn flat, for joints between pieces.
    peak: how much higher its top is along the middle. warp(x, y, z) -> point bends it."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    e = min(e, (x1 - x0) / 4, (y1 - y0) / 3)
    ends = ([(x0, 0)] if cut[0] else [(x0, e), (x0 + e, 0)]) + ([(x1, 0)] if cut[1] else [(x1 - e, 0), (x1, e)])
    verts = []
    for x, i in ends:
        loose = 0 if x in (x0, x1) and not i else vary
        for z, y in ((z0 + i, y0), (z0 + i, y1 - e - i * .5), (z0 + e + i, y1 - i * .5), ((z0 + z1) / 2, y1 + peak - i * .5), (z1 - e - i, y1 - i * .5), (z1 - i, y1 - e - i * .5), (z1 - i, y0)):
            verts.append((x + b.vary(loose), y + b.vary(loose) * (y > y0), z + b.vary(loose)))
    if warp:
        verts = [warp(*v) for v in verts]
    faces = [(7 * i + j, 7 * i + (j + 1) % 7, 7 * i + 7 + (j + 1) % 7, 7 * i + 7 + j) for i in range(len(ends) - 1) for j in range(7)]
    faces += [tuple(range(7)), tuple(range(7 * len(ends) - 7, 7 * len(ends)))]
    b.solid(verts, faces, color or b.pick(STONES), crease=30, edge=.7)


def shard(b, at, size, color=None, *, rot=None):
    """A broken lump, cheap: for heaps."""
    x, y, z = (s / 2 for s in ((size,) * 3 if isinstance(size, (int, float)) else size))
    v = [(i * x * b.rng.uniform(.55, 1.1), j * y * b.rng.uniform(.6, 1.1), k * z * b.rng.uniform(.55, 1.1)) for j in (-1, 1) for i, k in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    with b.at(at, rot or (b.vary(25), b.rng.uniform(0, 360), b.vary(25))):
        b.solid(v, [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], color or b.pick(STONES), crease=22, edge=.6)


def tumbled(b, at, size, color=None, *, rot=None):
    """A dressed stone that has fallen and lies as it landed. ``at`` is its middle."""
    x, y, z = size
    with b.at(at, rot or (b.vary(22), b.rng.uniform(0, 360), b.vary(22))):
        block(b, (-x / 2, -y / 2, -z / 2), (x / 2, y / 2, z / 2), color, vary=.02)


# ---- the straight wall ----------------------------------------------------------------------
def half(y):
    """Half the wall's thickness at height ``y``: it leans in as it rises."""
    return .65 - .035 * y


def face(side):
    return lambda s, y, out: (s, y, side * (half(y) + out))


def row(b, y0, y1, z0, z1, length, *, x0=-HALF, x1=HALF, meet=True, paints=STONES, tone=6):
    """One course of squared stones along the wall; with ``meet`` the end ones carry on in the next piece."""
    n = max(2, round((x1 - x0) / length))
    marks = np.cumsum([0] + [b.rng.uniform(.75, 1.3) for _ in range(n)])
    marks = [x0 + (x1 - x0) * m / marks[-1] for m in marks]
    for i, (p, q) in enumerate(zip(marks, marks[1:])):
        cut = (meet and i == 0, meet and i == n - 1)
        lift = 0 if any(cut) else b.vary(.012)
        block(b, (p + (0 if cut[0] else .008), y0, z0), (q - (0 if cut[1] else .008), y1 + lift, z1), paints[tone % len(paints)] if any(cut) else b.pick(paints), cut=cut)


def merlon(b, x, width, *, y=2.33, top=2.85, z=(.22, .66), paints=STONES, warp=None):
    """A tooth of the battlements: squared stones under a coping that sheds the rain."""
    w, mid = width / 2, x + b.vary(width * .12)
    y2 = top - .14
    if y2 - y > .3:
        y1 = y + (y2 - y) * .5 + b.vary(.02)
        block(b, (x - w, y, z[0]), (mid - .006, y1, z[1]), b.pick(paints), warp=warp)
        block(b, (mid + .006, y, z[0]), (x + w, y1, z[1]), b.pick(paints), warp=warp)
        block(b, (x - w + .015, y1, z[0] + .01), (x + w - .015, y2, z[1] - .01), b.pick(paints), warp=warp)
    else:
        block(b, (x - w, y, z[0]), (x + w, y2, z[1]), b.pick(paints), warp=warp)
    block(b, (x - w - .025, y2 - .005, z[0] - .025), (x + w + .025, top - .055 + b.vary(.02), z[1] + .025), b.pick(paints), vary=.018, peak=.065, warp=warp)


def curtain(b, *, merlons=((-.76, .80), (.75, .84)), skip=(None, None), length=.55):
    """The sound wall: rubble heart, two faces of stone, a paved walk, a kerb to the town and a breastwork to the outside."""
    for y0, y1 in ((-.90, -.02), (-.02, WALK - .06)):
        b.box((0, (y0 + y1) / 2, 0), (2 * HALF, y1 - y0, 2 * half(y0) - .02), HEART, taper=(1, half(y1) / half(y0)), bevel=0)
    for side, gone in zip((1, -1), skip):
        lay(b, face(side), COURSES, -HALF, HALF, out=PROUD, skip=gone, length=length, fade=(.74, 1.05))
    lay(b, lambda s, z, out: (s, WALK - .03 + out, z), (-.40, -.10, .26), -HALF, HALF, length=.5, out=.0, proud=.03, wave=.02, tall=0)
    row(b, 2.06, 2.22, -.64, -.38, .62, tone=3)
    row(b, 2.06, 2.36, .22, .66, .66, tone=8)
    for x, width in merlons:
        merlon(b, x, width)


def verge(b, n=14):
    """Grass along both feet of the wall."""
    for z in (.80, -.80):
        b.tufts([(-1.4, z), (1.4, z)], n // 2, .34)


def creeper(b, x, way, high):
    """One stem of ivy feeling its way up the outside, leafy in clumps."""
    stem, y = [(x, -.05, .74)], 0.0
    while y < high:
        x, y = max(-1.25, min(1.25, x + b.vary(.16) + way * .22)), y + .22
        stem.append((x, y, half(min(y, 2)) + (.08 if y < 1.9 else .12)))
        t = y / high
        for _ in range(2 if b.rng.random() < .75 else 0):
            size = b.rng.uniform(.30, .50) * (1 - .45 * t)
            b.card("ivy", (x + b.vary(.13), y - size * .5, stem[-1][2] + b.rng.uniform(0, .05)), (b.vary(.9), 1, .1), size, size, b.pick([M.plain(c) for c in ("#4b5530", "#565c34", "#424d2c", "#5a5a34")], .2),
                   face=(b.vary(.4), .2, 1), normal=(b.vary(.5), .5, 1), sway=.12, shelter=.12)
    b.tube(stem, .016, M.bark("#51432f"), sides=3, per=1)


@piece("wall_a")
def wall_a():
    b = Build(5)
    curtain(b)
    verge(b)
    return b


@piece("wall_b")
def wall_b():
    """Breached once and mended: brick outside, boards nailed over the crack inside, and one merlon of new stone."""
    b = Build(6)

    def lost(s, y):
        return ((s - .1) / .66) ** 2 + ((y - 1.22) / .44) ** 2 < 1
    curtain(b, merlons=((-.72, .72),), skip=(lost, None))
    merlon(b, .80, .78, paints=PALE)
    bricks = [M.clay(c) for c in ("#7d5a48", "#70503f", "#876653", "#79604f")]
    lay(b, face(1), [.74 + .118 * i for i in range(9)], -.72, .92, length=.27, out=.005, proud=.016, gap=.022, ends="stop", tall=0, chip=0, wave=.012, edge=.012, paints=bricks,
        skip=lambda s, y: ((s - .1) / .80) ** 2 + ((y - 1.22) / .54) ** 2 > 1)
    with b.at((-.35, 0, -.70), rot=(0, 0, 4)):
        for y in (.72, 1.12, 1.50):
            b.beam((-.52 + b.vary(.08), y, 0), (.50 + b.vary(.08), y + b.vary(.06), 0), OLD_TIMBER, size=(.20, .05))
        b.beam((-.02, .52, -.045), (.04, 1.74, -.03), OLD_TIMBER, size=(.16, .05))
    verge(b)
    return b


@piece("wall_c")
def wall_c():
    """Bulging: two raking shores hold it up from the town side, and ivy has the outside."""
    b = Build(7)
    curtain(b, merlons=((-.80, .86), (.70, .74)))
    b.beam((-1.05, 1.52, -.72), (.75, 1.56, -.72), OLD_TIMBER, size=(.20, .12))
    for x in (-.72, .44):
        b.beam((x + b.vary(.05), -.15, -1.30), (x, 1.62, -.80), OLD_TIMBER, size=(.17, .17))
        b.beam((x - .02, -.25, -1.42), (x + b.vary(.04), .26, -1.36), TIMBER, size=(.10, .10))
    for x, way, high in ((-.85, .15, 1.1), (-.40, -.40, 1.9), (-.20, .22, 2.7), (.35, -.20, 1.5), (.60, .35, 1.0)):
        creeper(b, x, way, high)
    verge(b, 12)
    return b


@piece("wall_pier")
def wall_pier():
    """Every fifth tile: a buttress of big dressed stone on both faces, standing up through the battlements."""
    b = Build(9)
    def behind(s, y):
        return abs(s) < .52
    curtain(b, merlons=((-1.14, .56), (1.14, .56)), skip=(behind, behind))
    big = [tint(c, 1.06) for c in STONES]
    marks = (-.42, .32, .70, 1.04, 1.40, 1.74, 2.08)
    for side in (1, -1):
        def out(x, y, z):       # the top course slopes back to the wall
            return x, y - max(0, z - .62) * 1.1 * (y > 2), side * z
        for i, (y0, y1) in enumerate(zip(marks, marks[1:])):
            front, w = half(y0) + .30 - .035 * i, .66 - .012 * i
            mid = b.vary(.10) + (.18 if i % 2 else -.18)
            split = [(-w, -.045), (.045, w)] if i in (3, 4) else [(-w, mid - .006), (mid + .006, w)]
            for x0, x1 in split:
                block(b, (x0, y0, .45), (x1, y1 - .008, front), b.pick(big), e=.045, warp=out)
        b.box((0, 1.39, side * (half(1.4) + .10)), (.14, .70, .12), DARK, bevel=0)
    for y0, y1, w in ((2.06, 2.40, .62), (2.40, 2.72, .60)):
        x, z = b.vary(.1), b.vary(.08)
        if y0 < 2.1:
            cells = [((-w, -.66), (x, .74)), ((x + .01, -.66), (w, .74))]
        else:
            cells = [((-w, -.65), (w, z)), ((-w, z + .01), (w, .73))]
        for (x0, z0), (x1, z1) in cells:
            block(b, (x0, y0, z0), (x1, y1 - .006, z1), b.pick(big), e=.04)
    block(b, (-.70, 2.72, -.74), (.70, 2.86, .82), b.pick(big), e=.045, vary=.02)
    block(b, (-.40, 2.85, -.36), (.40, 3.12, .44), b.pick(big), e=.05, peak=.16, vary=.02)
    verge(b, 10)
    return b


# ---- round towers ---------------------------------------------------------------------------
def drum_rows(b, top, course=.335):
    n = round((top - .44) / course)
    marks = np.cumsum([b.rng.uniform(.82, 1.2) for _ in range(n)])
    return [-.42, .28] + [float(.28 + (top - .44) * m / marks[-1]) for m in marks] + [top]


def round_face(r):
    """``lay`` places for a tower of radius r: s runs round it from the front."""
    def place(s, y, out):
        q = r - .045 - .010 * y + out
        return q * sin(s / r), y, q * cos(s / r)
    return place


def drum(b, r, top, *, teeth=8, height=.55, course=.335, length=.66, slits=(), hidden=None):
    """A round tower: ``top`` is its walk, ``height`` that of the battlements. slits: (angle, y). hidden(angle, y): no stones there."""
    turn = 2 * pi * r
    b.body([(-.90, r - .06, r - .06), (0, r - .10, r - .10), (top - .05, r - .11 - .01 * top, r - .11 - .01 * top)], HEART, sides=20)
    rows = drum_rows(b, top, course)
    holes = []
    for a, y in slits:
        i = min(range(2, len(rows) - 3), key=lambda k: abs(rows[k] - y))
        lo, hi = rows[i], rows[i + 2]
        holes.append((lambda h, s=(a % (2 * pi)) * r, lo=lo, hi=hi: s if lo - .01 < h < hi + .01 else None, .05))
        with b.at(rot=(0, degrees(a), 0)):
            b.box((0, (lo + hi) / 2, r - .09 - .01 * lo), (.16, hi - lo, .06), DARK, bevel=0)
    lay(b, round_face(r), rows, 0, turn, ends="ring", length=length, deep=.11, out=[.09] + [.03] * (len(rows) - 3) + [.15], cracks=holes, fade=(.76, 1.05),
        skip=hidden and (lambda s, y: hidden(s / r, y)))

    def bend(x, y, z):
        return z * sin(x / r), y, z * cos(x / r)
    n = round(turn / .9)
    for i in range(n):
        block(b, (turn * i / n + .008, top - .04, r - .36), (turn * (i + 1) / n - .008, top + .20 + b.vary(.012), r + .07), warp=bend)
    for i in range(teeth):
        merlon(b, turn * (i + .5) / teeth + b.vary(.05), turn / teeth * .56, y=top + .18, top=top + height, z=(r - .34, r + .06), warp=bend)
    inside, z = r - .34, -(r - .34)
    while z < inside - .1:      # flagstones
        z1 = min(inside, z + b.rng.uniform(.36, .50))
        reach = sqrt(max(.01, inside ** 2 - min(abs(z), abs(z1)) ** 2)) if z * z1 > 0 else inside
        lay(b, lambda s, q, out: (s, top - .03 + out, q), (z, z1), -reach, reach, length=.55, out=0, proud=.025, ends="stop", tall=0)
        z = z1


@piece("wall_corner")
def wall_corner():
    b = Build(11)
    drum(b, 1.65, 3.05, slits=[(pi / 4 + pi / 2 * k, 1.7) for k in range(4)])
    with b.at((.25, 3.07, -.30), rot=(-90, 24, 0)), b.at((0, -.36, 0)):      # the hatch down
        b.planks(.70, .72, OLD_TIMBER, board=.18, thick=.05, back=False)
        for y in (.15, .56):
            b.box((0, y, .07), (.66, .09, .04), b.pick(TIMBER), bevel=0)
    b.tufts([(1.75 * sin(a), 1.75 * cos(a)) for a in np.linspace(0, 2 * pi, 13)], 14, .36)
    return b


# ---- damage ---------------------------------------------------------------------------------
def heart(b, top, hollow):
    """The rubble inside a broken wall. top(x): how high it still stands. hollow(x, y, side): depth of the holes knocked in it."""
    xs = np.linspace(-HALF, HALF, 13)
    ts = (0, .30, .42, .54, .66, .78, .90, 1)
    verts, faces, n = [], [], len(xs)

    def deep(p, c):
        x, y, z = p
        return tint(c, .40 if hollow(x, y, 1 if z > 0 else -1) > .1 else .9)
    for side in (1, -1):
        for t in ts:
            for x in xs:
                y = -.90 + (top(x) - .10 + .90) * t
                rim = 0 if abs(x) > HALF - .01 else 1
                verts.append((x, y, side * (half(y) - .01 - hollow(x, y, side) * rim)))
    m = len(verts) // 2
    for k in (0, m):
        faces += [(k + n * j + i, k + n * j + i + 1, k + n * j + n + i + 1, k + n * j + n + i) for j in range(len(ts) - 1) for i in range(n - 1)]
    crest = len(verts)
    verts += [(x, top(x) - .10 + .12 * rough((x, 2.2, 0), .3), b.vary(.12)) for x in xs]
    for i in range(n - 1):
        for k in (m - n, 2 * m - n):
            faces.append((k + i, k + i + 1, crest + i + 1, crest + i))
    flat = len(faces)
    for i in (0, n - 1):
        faces.append([n * j + i for j in range(len(ts))] + [crest + i] + [m + n * j + i for j in reversed(range(len(ts)))])
    faces.append([i for i in range(n)] + [m + i for i in reversed(range(n))])
    b.solid(verts, faces, [RUBBLE, HEART], face_colors=[int(k >= flat) for k in range(len(faces))], paint=deep, crease=30)


def fallen(b, n, *, x=1.2, z=(.80, 1.15), size=(.22, .46), sides=(1, -1)):
    """Stones lying at the foot of a wall."""
    for _ in range(n):
        s = b.rng.uniform(*size)
        at = (b.vary(x), s * .22, b.rng.choice(sides) * b.rng.uniform(*z))
        if s > .28:
            tumbled(b, at, (s * 1.25, s * .75, s * .9))
        else:
            shard(b, at, s * 1.1)


def broken(seed, top, holes, cracks):
    """A wall that still blocks the way, only just. holes: (x, y, rx, ry, side). cracks: ({y: x}, side)."""
    b = Build(seed)

    def height(x):
        return float(np.interp(x, *zip(*top))) + (.07 * rough((x, seed, 0), .3) if abs(x) < 1.45 else 0)

    def hollow(x, y, side):
        return max([0] + [.34 * (1 - ((x - hx) / rx) ** 2 - ((y - hy) / ry) ** 2) ** .5 for hx, hy, rx, ry, s in holes
                          if s == side and ((x - hx) / rx) ** 2 + ((y - hy) / ry) ** 2 < 1])
    heart(b, height, hollow)
    for side in (1, -1):
        mine = []
        for line, s in cracks:
            if s != side:
                continue
            ys, xs = zip(*sorted(line.items()))
            mine.append((lambda y, ys=ys, xs=xs: float(np.interp(y, ys, xs)) if ys[0] - .2 < y < ys[-1] + .2 else None, .035))
            for (y0, x0), (y1, x1) in zip(zip(ys, xs), zip(ys[1:], xs[1:])):
                y1 = min(y1, height(x1) - .2)
                b.solid([(x + d, y, side * (half(y) + o)) for o in (-.03, 0) for x, y, d in ((x0, y0, -.07), (x0, y0, .07), (x1, y1, .07), (x1, y1, -.07))],
                        [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], DARK)
        lay(b, face(side), COURSES, -HALF, HALF, out=PROUD, fade=(.70, 1.0), cracks=mine, tall=.06, chip=.6, proud=.05,
            skip=lambda s, y, side=side: y > height(s) + b.vary(.13) or hollow(s, y, side) > .06)
    for i in range(20):      # what is left loose on top
        x, z = -1.32 + 2.64 * (i + b.rng.random()) / 20, b.vary(.42)
        k = b.rng.uniform(.75, 1.2)
        (tumbled if i % 3 else shard)(b, (x, height(x) - .05 + b.vary(.04), z), (.42 * k, .22 * k, .32 * k), rot=(b.vary(16), b.vary(50), b.vary(16)))
    fallen(b, 11)
    b.tufts([(-1.4, .85), (1.4, .85)], 5, .34)
    b.tufts([(-1.4, -.85), (1.4, -.85)], 5, .34)
    return b


@piece("wall_broken_a")
def wall_broken_a():
    return broken(13, [(-1.5, 2.02), (-1.0, 1.95), (-.55, 1.50), (-.1, 1.12), (.35, 1.30), (.7, 1.80), (1.5, 2.02)],
                  [(-.85, .95, .34, .26, 1), (.62, .80, .40, .30, -1), (-.9, 1.3, .25, .22, -1)],
                  [({.10: .75, .62: .95, 1.1: .70, 1.6: .98, 2.1: .90}, 1), ({.2: -.35, .9: -.12, 1.3: -.30}, -1)])


@piece("wall_broken_b")
def wall_broken_b():
    return broken(17, [(-1.5, 2.02), (-1.15, 1.70), (-.7, 1.58), (-.2, 1.86), (.3, 1.75), (.65, 1.22), (.95, 1.36), (1.2, 1.85), (1.5, 2.0)],
                  [(.10, .92, .46, .36, 1), (-1.0, 1.05, .28, .24, 1), (-.35, 1.10, .42, .30, -1)],
                  [({.0: -.62, .6: -.80, 1.2: -.55, 1.7: -.70}, 1), ({.1: .62, .7: .85, 1.4: .70}, -1)])


def stump(b, r, top, *, length=.62, course=.335):
    """A round tower broken off. top(angle): how high its shell still stands; the inside is choked with rubble."""
    n, turn = 22, 2 * pi * r
    angles = [2 * pi * i / n for i in range(n)]
    ragged_top = [top(a) - .05 for a in angles]
    low = sum(ragged_top) / n
    verts = [((r - .11) * sin(a), -.90 + (h + .90) * t, (r - .11) * cos(a)) for t in (0, .4, 1) for a, h in zip(angles, ragged_top)]
    verts += [((r - .42) * sin(a), h - .10 + b.vary(.06), (r - .42) * cos(a)) for a, h in zip(angles, ragged_top)]
    verts += [(r * .5 * sin(a), low * .45 + h * .35 + b.vary(.12), r * .5 * cos(a)) for a, h in zip(angles, ragged_top)]
    faces = [(n * j + i, n * j + (i + 1) % n, n * j + n + (i + 1) % n, n * j + n + i) for j in range(4) for i in range(n)]
    faces += [(4 * n + i, 4 * n + (i + 1) % n, 5 * n) for i in range(n)] + [tuple(range(n))]
    b.solid(verts + [(0, low * .72, 0)], faces, [RUBBLE, tint(STONE[1], .8)], face_colors=[int(2 * n <= k < 3 * n) for k in range(len(faces))], crease=30)
    rows = drum_rows(b, max(ragged_top) + .1, course)
    lay(b, round_face(r), rows, 0, turn, ends="ring", length=length, out=[.09] + [.03] * (len(rows) - 2), proud=.05, deep=.11, chip=.6, fade=(.70, 1.0),
        skip=lambda s, y: y > top(s / r) + b.vary(.12))
    for _ in range(round(r * 10)):
        a, q = b.rng.random() * 2 * pi, b.rng.uniform(.1, 1) ** .7 * (r - .2)
        y = low * .75 + (top(a) - low * .75) * (q / r) ** 2
        s = b.rng.uniform(.26, .48)
        tumbled(b, (q * sin(a), y + .06, q * cos(a)), (s * 1.2, s * .7, s))


@piece("wall_corner_broken")
def wall_corner_broken():
    b = Build(19)

    def top(a):
        return 2.75 - 1.45 * max(0, cos(a - .75)) ** 1.5 - .45 * max(0, cos(a + 2.0)) ** 4 + .22 * rough((sin(a), cos(a), 3), .35)
    stump(b, 1.65, top)
    for _ in range(16):
        a, s = b.rng.random() * 2 * pi, b.rng.uniform(.22, .46)
        q = b.rng.uniform(1.72, 1.95)
        tumbled(b, (q * sin(a), s * .25, q * cos(a)), (s * 1.2, s * .7, s))
    b.beam((-.35, 1.3, .1), (.75, 2.6, .55), OLD_TIMBER, size=(.17, .17))
    b.beam((.5, 1.4, -.5), (-.55, 2.35, -.30), OLD_TIMBER, size=(.15, .15))
    b.tufts([(1.8 * sin(a), 1.8 * cos(a)) for a in np.linspace(0, 2 * pi, 13)], 12, .36)
    return b


def heap(b, height, x0, x1, *, nx=12, nz=9, depth=1.2):
    """A bank of broken stone and lime. height(x, z)."""
    xs, zs = np.linspace(x0, x1, nx + 1), np.linspace(-depth, depth, nz + 1)
    verts = [(x, height(x, z * (1 + .16 * rough((x, z > 0, 3), .5))) if 0 < j < nz else -.12, z) for j, z in enumerate(zs) for x in xs]
    w = nx + 1
    faces = [(w * j + i, w * j + i + 1, w * j + w + i + 1, w * j + w + i) for j in range(nz) for i in range(nx)]
    low = len(verts)
    verts += [(x0, -.5, -depth), (x1, -.5, -depth), (x1, -.5, depth), (x0, -.5, depth)]
    faces += [(low, low + 1, low + 2, low + 3), [low] + [w * j for j in range(nz + 1)] + [low + 3], [low + 1] + [w * j + nx for j in range(nz + 1)] + [low + 2],
              [low, *range(w), low + 1], [low + 3, *range(w * nz, w * nz + w), low + 2]]
    b.solid(verts, faces, RUBBLE, crease=40)


def ruin(seed, high):
    b = Build(seed)

    def height(x, z):
        ridge = .13 + (high + .11) * max(0, 1 - ((x - .1) / 1.3) ** 2) ** .5
        return max(-.12, ridge * (1 - (z / 1.0) ** 2) + .07 * rough((x, z, seed), .5) * min(1, 5 * (HALF - abs(x))))
    heap(b, height, -HALF, HALF)
    for side in (1, -1):        # a few footing stones never moved
        lay(b, face(side), (-.42, .30), -HALF, HALF, out=.07, length=.62, skip=lambda s, y: b.rng.random() < .55)
    for i in range(30):
        x, z = b.vary(1.28), max(-1.15, min(1.15, b.rng.gauss(0, .55)))
        s = b.rng.uniform(.18, .50)
        y = height(x, z) + s * .12
        if s > .30:
            tumbled(b, (x, y, z), (s * 1.2, s * .7, s * .9))
        else:
            shard(b, (x, y, z), s * 1.15)
    b.tufts([(-1.3, 1.0), (1.3, 1.0)], 4, .34)
    b.tufts([(-1.3, -1.0), (1.3, -1.0)], 4, .34)
    return b


@piece("wall_ruin_a")
def wall_ruin_a():
    return ruin(23, .13)


@piece("wall_ruin_b")
def wall_ruin_b():
    b = ruin(29, .12)
    b.beam((-1.1, .22, .55), (.75, .52, -.35), OLD_TIMBER, size=(.15, .15))
    return b


# ---- set out, not built ---------------------------------------------------------------------
def scrape(b, x0, x1, width=.70, n=10):
    """Turf cut away along the line, dark and damp in the middle, the spoil thrown to both sides."""
    across = ((-.5, -.06), (-.34, .10), (-.20, .035), (.18, .03), (.32, .11), (.5, -.06))
    verts = [(x, h + (b.vary(.022) if h > 0 else 0), z * width + (b.vary(.10) if x0 < x < x1 else 0)) for x in np.linspace(x0, x1, n + 1) for z, h in across]
    m = len(across)
    faces = [(m * i + j, m * i + j + 1, m * i + m + j + 1, m * i + m + j) for i in range(n) for j in range(m - 1)]
    faces += [(m * i, m * i + m, m * i + 2 * m - 1, m * i + m - 1) for i in range(n)] + [tuple(range(m)), tuple(range(m * n, m * n + m))]
    b.solid(verts, faces, M.earth("#4b3e2f"), crease=50, paint=lambda p, c: tint(c, .5) if abs(p[2]) < .2 * width else c)
    for _ in range(7):      # clods
        shard(b, (b.vary(x1 - .1), .07, b.rng.choice((-1, 1)) * width * b.rng.uniform(.36, .62)), b.rng.uniform(.09, .19), M.earth("#54452f"))


def peg(b, x, z=0.0, height=.62, size=.085):
    top = (x + b.vary(.05), height, z + b.vary(.05))
    b.beam((x, -.25, z), top, TIMBER, size=(size, size), bow=0)
    b.box((top[0], height, top[2]), (size * 1.35, .05, size * 1.35), M.wood("#75654f"), rot=(b.vary(8), 20, b.vary(8)), bevel=0)      # burred by the mallet
    return top


def cord(b, a, c, sag=.04):
    mid = ((a[0] + c[0]) / 2, (a[1] + c[1]) / 2 - sag, (a[2] + c[2]) / 2)
    b.tube([a, mid, c], .014, ROPE, sides=3, per=1)


@piece("wall_stakes")
def wall_stakes():
    b = Build(31)
    scrape(b, -HALF, HALF)
    ties = [(-HALF, .40, 0)]
    for x in (-.78, .74):
        top = peg(b, x)
        ties.append((top[0], .46, top[2] + .05))
    ties.append((HALF, .40, 0))
    for p, q in zip(ties, ties[1:]):
        cord(b, p, q, .02)
    return b


@piece("wall_stakes_corner")
def wall_stakes_corner():
    b = Build(32)
    x, y, z = peg(b, 0, height=.92, size=.15)
    for i in range(3):
        b.ring((x * .6, .52 + .035 * i, z * .6), .098, .016, ROPE, sides=8, tube=3)
    b.tube([(.08, .52, .06), (.30, .22, .20), (.52, .035, .12), (.80, .03, .30)], .014, ROPE, sides=3, per=2)
    b.tube([(-.05, .52, .08), (-.16, .20, .34), (-.10, .035, .58), (-.38, .03, .74)], .014, ROPE, sides=3, per=2)
    for a in range(6):
        shard(b, (.42 * sin(a), .03, .42 * cos(a)), b.rng.uniform(.10, .20), M.earth("#5b4a37"))
    return b


@piece("gate_stakes")
def gate_stakes():
    b = Build(33)
    red = M.cloth("#8c3a30")
    ends = []
    for x in (-2.55, 2.55):
        tops = [peg(b, x, z, .95, .11) for z in (-.62, .62)]
        for t in tops:
            ends.append((t[0], .74, t[2]))
        cord(b, ends[-2], ends[-1], .03)
        for (tx, ty, tz) in tops:
            seed = b.rng.random() * 9
            b.sheet(lambda u, v: (tx + .05 + .34 * u, ty - .10 - v * (.24 - .08 * u) - .10 * u * u, tz + .05 * sin(4 * u + seed) * u), 3, 2, .010, red)
    for a, c in ((0, 2), (1, 3)):
        cord(b, ends[a], ends[c], .10)
    return b


# ---- the gate -------------------------------------------------------------------------------
TOWER_X, TOWER_R, TOWER_TOP = 3.78, 1.28, 4.62
SPAN, SPRING, RISE = 2.30, 1.85, 1.55       # the arch: half its width, where it starts, how far it climbs
POLE_Y, POLE_Z = 3.92, 1.44                 # the banner poles, from the middle of each tower
TILES = [M.clay(c) for c in ("#6f4637", "#643f33", "#7a5040", "#573831", "#6c4a3f")]
CLOTHS = [(x, side) for x in (-TOWER_X, TOWER_X) for side in (1, -1)]


def arch(a, r=0.0):
    """A point of the arch: a from -1 (left springing) to 1, r metres out from the opening."""
    x, y = sin(a * pi / 2), cos(a * pi / 2)
    n = Vector((x / SPAN, y / RISE)).normalized()
    return SPAN * x + n.x * r, SPRING + RISE * y + n.y * r


def gate_arch(b):
    """Two skins of stone with a slot between them for the portcullis."""
    ring, top = .42, 3.86

    def inside(s, y):
        return y > SPRING - .1 and (s / (SPAN + ring - .06)) ** 2 + (max(0, y - SPRING) / (RISE + ring - .06)) ** 2 < 1
    steps = np.linspace(-1, 1, 15)
    for side in (1, -1):
        def flat(s, y, out):
            return s, y, side * (.62 + out)
        lay(b, flat, [SPRING, 2.2, 2.55, 2.9, 3.25, 3.55, top], -2.95, 2.95, length=.55, ends="stop", skip=inside)
        for x in (-1, 1):       # jambs, big stones
            y = -.42
            while y < SPRING - .05:
                y1 = min(SPRING, y + b.rng.uniform(.36, .52))
                y1 = SPRING if SPRING - y1 < .25 else y1
                w = .42 + b.rng.random() * .22
                x0, x1 = sorted((x * SPAN, x * (SPAN + w)))
                z0, z1 = sorted((side * .15, side * (.70 + b.vary(.02))))
                block(b, (x0, y, z0), (x1, y1 - .008, z1), e=.045)
                y = y1
        lay(b, lambda s, y, out: (*arch(s / 3.05, y), side * (.66 + out)), [0, ring], -3.05, 3.05, length=.38, gap=.012, out=.04, proud=.03, deep=.52,
            ends="stop", tall=0, chip=.15, wave=0, crease=26)
        with b.at((0, SPRING + RISE - .05, side * .45)):       # keystone
            block(b, (-.15, 0, -.31), (.15, .56, .31), b.pick(PALE), e=.04)
        verts = [(*p, side * z) for z in (.16, .60) for a in steps for p in (arch(a, .10), (arch(a, .10)[0] * 1.02, top - .02))]
        m = 2 * len(steps)
        faces = [f for i in range(0, m - 2, 2) for f in ((i, i + 1, i + 3, i + 2), (m + i, m + i + 1, m + i + 3, m + i + 2), (i, i + 2, m + i + 2, m + i), (i + 1, i + 3, m + i + 3, m + i + 1))]
        b.solid(verts, faces + [(0, 1, m + 1, m), (m - 2, m - 1, 2 * m - 1, 2 * m - 2)], HEART)


def lamp(b, at):
    """The kit's lantern with fewer parts: there are four."""
    with b.at(at):
        b.box((0, 0, 0), (.15, .20, .15), GLOW, bevel=0, ao=.2)
        for x in (-1, 1):
            for z in (-1, 1):
                b.box((x * .082, 0, z * .082), (.022, .24, .022), IRON, bevel=0)
        b.box((0, -.13, 0), (.21, .03, .21), IRON, bevel=0)
        b.body([(.12, .13, .13), (.20, .05, .05), (.32, .012, .012)], IRON, sides=4)


def hoarding(b):
    """A timber gallery over the arch under a tiled roof, carried on beams through the wall."""
    floor, eave, ridge, out = 3.72, 4.10, 4.72, .86
    for x in np.linspace(-2.15, 2.15, 5):
        b.beam((x, floor - .06, -out - .18), (x + b.vary(.03), floor - .06, out + .18), OLD_TIMBER, size=(.17, .19), face=(0, 1, 0))
    for side in (1, -1):
        for x in (-2.15, 0, 2.15):
            b.beam((x, floor - .62, side * .68), (x, floor - .14, side * out), OLD_TIMBER, size=(.13, .13), bow=0)
        with b.at((0, floor, side * out), rot=(0, 0 if side > 0 else 180, 0)):
            b.planks(5.3, .44, OLD_TIMBER, board=.33, thick=.05, uneven=.05, missing=.05, holes=[(-1.45, .12, -1.05, .5), (1.05, .12, 1.45, .5)])
        b.beam((-2.6, eave - .02, side * (out + .03)), (2.6, eave - .02, side * (out + .03)), TIMBER, size=(.13, .13), bow=.004)
        z = side * (out + .20)
        b.slope((-side * 2.66, eave - .06, z), (side * 2.66, eave - .06, z), (side * 2.60, ridge, 0), (-side * 2.60, ridge, 0), TILES, kind="clay", size=(.34, .50), sag=.07, missing=.03, slip=.05)
    b.ridge((-2.58, ridge + .02, 0), (2.58, ridge + .02, 0), TILES, kind="clay", size=.15, sag=.07)


def poles(b):
    """The empty banner poles, on both faces of both towers."""
    for x, side in CLOTHS:
        with b.at((x, POLE_Y, 0), rot=(0, 0 if side > 0 else 180, 0)):
            b.beam((-.66, 0, POLE_Z), (.66, b.vary(.02), POLE_Z), TIMBER, size=(.075, .075), bow=.01)
            for s in (-1, 1):
                b.beam((s * .42, -.02, 1.05), (s * .42, -.02, POLE_Z + .06), IRON, size=(.05, .05), bow=0, crease=30)
                b.ball((s * .69, 0, POLE_Z), .058, IRON, sides=6, rows=4)


@piece("gate")
def gate():
    b = Build(41)
    for x in (-TOWER_X, TOWER_X):
        way = 1 if x > 0 else -1

        def hidden(a, y):       # behind the arch, and where the town wall runs into the tower
            across = -sin(a) * way
            return across > .90 and 1.95 < y < 3.7 or across < -.92 and y < 1.9
        with b.at((x, 0, 0)):
            drum(b, TOWER_R, TOWER_TOP - (.06 if x > 0 else 0), teeth=7, course=.41, length=.76, hidden=hidden,
                 slits=[(a, y) for a in (-way * .95, pi + way * .95) for y in (1.5,)])
    gate_arch(b)
    hoarding(b)
    poles(b)
    for x in (-1, 1):
        for side in (1, -1):        # lanterns on the towers, either side of the way in
            at = Vector((x * 2.62, 2.75, side * 1.02))
            b.beam(at + Vector((x * .22, .32, -side * .10)), at + Vector((-x * .06, .32, side * .12)), IRON, size=(.04, .04), bow=0)
            lamp(b, at + Vector((-x * .04, 0, side * .10)))
    lay(b, lambda s, z, out: (s, .02 + out, z), np.linspace(-1.5, 1.5, 7), -2.35, 2.35, length=.68, out=.0, proud=.035, deep=.30, ends="stop", tall=0, wave=.04, edge=.05,
        paints=[tint(c, .85) for c in STONES], skip=lambda s, z: abs(z) > .8 and b.rng.random() < .30)
    b.tufts([(-5.0, .55), (-4.6, 1.15), (-3.8, 1.42), (-2.9, 1.15)], 6, .36)
    b.tufts([(5.0, .55), (4.6, 1.15), (3.8, 1.42), (2.9, 1.15)], 6, .36)
    b.tufts([(-4.6, -1.15), (-3.8, -1.42), (-2.9, -1.15)], 4, .36)
    b.tufts([(4.6, -1.15), (3.8, -1.42), (2.9, -1.15)], 4, .36)
    return b


def banners(color, tails):
    """The cloths for ``gate``'s poles. tails: a swallowtail hem, else a pointed one."""
    b = Build(43)
    cloth, gold = [M.cloth(color), tint(M.cloth(color), .72)], M.cloth("#a98c46")
    width, length = 1.02, 1.75
    for k, (x, side) in enumerate(CLOTHS):
        def drape(px, y):       # how far the cloth hangs out from its pole
            t = -y / length
            return .045 * sin(5.5 * px + k * 1.7) * (.25 + t) + .05 * t * sin(2.4 * t + k)

        def hang(u, v):
            point = abs(2 * u - 1)
            hem = length * (1 - .16 * ((1 - point) if tails else point) - .07 * abs(rough((u * 3, k, 1), .5)))
            px, y = (u - .5) * width * (1 - .06 * v), .02 - v * hem
            return px, y, drape(px, y)
        with b.at((x, POLE_Y, 0), rot=(0, 0 if side > 0 else 180, 0)), b.at((0, 0, POLE_Z + .05)):
            b.sheet(hang, 8, 7, .014, cloth, colors=lambda u, v: int(u < .125 or u > .875), dirt=1.3)
            # The king's crown: five points on a band.
            xs = np.linspace(-.29, .29, 9)
            tops = [-.42, -.66, -.46, -.66, -.36, -.66, -.46, -.66, -.42]
            verts = [(px * (1.12 if y == t and i % 2 == 0 else 1), y, drape(px, y) + z) for z in (.034, .0) for y_ in (0, 1) for i, (px, t) in enumerate(zip(xs, tops)) for y in ((t, -.90)[y_],)]
            faces = [(i, i + 1, 10 + i, 9 + i) for i in range(8)] + [(18 + i, 27 + i, 28 + i, 19 + i) for i in range(8)]
            faces += [(i, 18 + i, 19 + i, i + 1) for i in range(8)] + [(9 + i, 10 + i, 28 + i, 27 + i) for i in range(8)] + [(0, 9, 27, 18), (8, 26, 35, 17)]
            b.solid(verts, faces, gold, crease=50)
    return b


@piece("gate_banners_open")
def gate_banners_open():
    return banners("#3f5a78", False)


@piece("gate_banners_locked")
def gate_banners_locked():
    return banners("#86352b", True)


def grille(b, half_width=2.42, top=3.52, uprights=9):
    """Oak bars shod and strapped with iron, standing in the plane z = 0 on y = 0."""
    xs = np.linspace(-half_width + .10, half_width - .10, uprights)
    for x in xs:
        b.box((x, (.22 + top) / 2, 0), (.15 + b.vary(.015), top - .22, .13), b.pick(TIMBER), rot=(0, 0, b.vary(.5)), bevel=.02)
        b.solid([(x + i * .06, .26, j * .06) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))] + [(x, .01, 0)], [(0, 1, 2, 3)] + [(i, (i + 1) % 4, 4) for i in range(4)], IRON, crease=20)
        b.box((x, .30, 0), (.18, .13, .165), IRON, bevel=0)
    for i, y in enumerate((.62, 1.22, 1.84, 2.46, 3.10)):
        for z in (.085, -.085) if i % 2 == 0 else (.085,):
            b.box((0, y + b.vary(.02), z), (2 * half_width, .15, .055), b.pick(OLD_TIMBER), rot=(0, 0, b.vary(.3)), bevel=.012)
        for x in xs:
            b.box((x, y, 0), (.085, .085, .27), IRON, rot=(0, 0, 45), bevel=0)


@piece("gate_portcullis")
def gate_portcullis():
    b = Build(47)
    grille(b)
    return b


@piece("gate_ruin")
def gate_ruin():
    """One tower half standing, the other a stump, the arch and its roof in the road: low in the middle, where people pass."""
    b = Build(53)
    with b.at((-TOWER_X, 0, 0)):
        stump(b, TOWER_R, lambda a: 2.75 - 1.5 * max(0, cos(a - 1.7)) + .3 * rough((sin(a), cos(a), 1), .4), length=.80, course=.40)
    with b.at((TOWER_X, 0, 0)):
        stump(b, TOWER_R, lambda a: 1.25 + .55 * cos(a - 2.2) + .25 * rough((sin(a), cos(a), 7), .4), length=.80, course=.40)

    def height(x, z):
        return max(-.12, (.12 + .32 * (abs(x) / 2.6) ** 2) * (1 - (z / 1.4) ** 2) + .08 * rough((x, z, 5), .6))
    heap(b, height, -2.7, 2.7, nx=14, depth=1.5)
    for i in range(40):
        x = b.rng.choice((-1, 1)) * 2.75 * b.rng.random() ** .6
        z = max(-1.7, min(1.7, b.rng.gauss(0, .8)))
        s = b.rng.uniform(.2, .52) * (.6 + .4 * abs(x) / 2.7)
        (tumbled if s > .34 else shard)(b, (x, max(0, height(x, z)) + s * .15, z), (s * 1.2, s * .7, s * .9))
    for p, q in (((-2.7, .35, .7), (-.5, .22, 1.35)), ((2.9, 1.3, -.4), (.9, .20, -1.1)), ((-2.2, .9, -.6), (-1.0, .18, -1.5)), ((1.0, .30, .9), (2.6, .42, 1.5))):
        b.beam(p, q, OLD_TIMBER, size=(.18, .18))
    with b.at((1.75, .42, .55), rot=(-68, 24, 6), scale=.62), b.at((0, -1.0, 0)):       # what is left of the portcullis
        grille(b, 1.2, 2.2, 5)
    for i in range(16):         # roof tiles
        x, z = b.vary(2.4), b.vary(1.4)
        shard(b, (x, height(x, z) + .06, z), (.32, .06, .40), b.pick(TILES), rot=(b.vary(20), b.rng.uniform(0, 360), b.vary(20)))
    b.tufts([(-4.9, .9), (-3.8, 1.45), (-2.6, 1.2)], 7, .36)
    b.tufts([(4.9, .9), (3.8, 1.45), (2.6, 1.2)], 7, .36)
    return b


# ---- the quarry -----------------------------------------------------------------------------
@piece("quarry")
def quarry():
    """Dressed stone ready for the wall, the mason's block and tools, and a hand-cart to take it there."""
    b = Build(59)
    y = 0
    for n, deep, lift in ((3, 2, .34), (2, 2, .32), (1, 1, .34)):       # the stack
        for i in range(n):
            for j in range(deep):
                if n == 2 and i and j:
                    continue
                x, z = -.72 + (i - (n - 1) / 2) * .60, -.72 + (j - (deep - 1) / 2) * .46
                with b.at((x + b.vary(.03), y, z + b.vary(.03)), rot=(0, b.vary(4), 0)):
                    block(b, (-.28, -.12 if y == 0 else 0, -.21), (.28, lift - .01, .21), b.pick(PALE + STONES[5:]), e=.03)
        y += lift
    for x, z, s in ((.35, -1.05, .62), (.95, -.85, .48), (-1.22, .10, .40)):
        b.boulder((x, -.05, z), (s, s * .8, s * .85), [M.stone("#857d6d"), M.stone("#776f61")], detail=0)
    with b.at((-.62, 0, .82), rot=(0, 14, 0)):       # on the banker, half squared
        for s in (-1, 1):
            b.beam((s * .26, .10, -.30), (s * .26, .10, .30), OLD_TIMBER, size=(.15, .20))
        block(b, (-.40, .20, -.24), (.34, .56, .24), PALE[0], e=.03)
        shard(b, (.42, .34, .02), (.26, .30, .42), PALE[1], rot=(8, 10, 12))
        b.beam((.02, .60, .10), (.30, .62, .16), TIMBER, size=(.04, .04), bow=0)        # mallet
        b.box((.33, .62, .17), (.13, .12, .20), b.pick(TIMBER), rot=(0, 12, 0), bevel=.02)
        b.box((-.14, .585, .06), (.24, .03, .03), IRON, rot=(0, 35, 0), bevel=0)          # chisel
    b.beam((-1.30, .0, .52), (-1.08, .98, .22), OLD_TIMBER, size=(.05, .05), bow=0)      # a pick leaning on a stone
    b.tube([(-1.36, .86, .16), (-1.08, 1.0, .22), (-.80, .88, .28)], [.012, .032, .010], IRON, sides=4, per=2)
    with b.at((.82, 0, .42), rot=(0, -28, 0)):        # the cart, tipped on its handles' feet
        for s in (-1, 1):
            b.wheel((s * .44, .36, 0), .33, rot=(0, 90, 0), spokes=6)
            b.beam((s * .30, .38, -.62), (s * .32, .47, 1.02), OLD_TIMBER, size=(.075, .08), face=(0, 1, 0))
            b.beam((s * .31, .44, .56), (s * .31, -.05, .62), OLD_TIMBER, size=(.06, .06), bow=0)
        b.beam((-.48, .36, 0), (.48, .36, 0), IRON, size=(.05, .05), bow=0)
        with b.at((0, .43, .52), rot=(-87, 0, 0)):
            b.planks(.62, 1.12, OLD_TIMBER, board=.16, thick=.035, back=False)
        block(b, (-.26, .47, -.42), (.22, .74, -.02), PALE[2], e=.03)
        block(b, (-.18, .50, .06), (.24, .74, .42), b.pick(STONES), e=.03)
    for i in range(14):         # chips
        a, q = b.rng.random() * 6.3, b.rng.uniform(.5, .95)
        shard(b, (-.55 + q * sin(a), .02, .75 + q * .7 * cos(a)), b.rng.uniform(.06, .13), b.pick(PALE))
    b.tufts([(-1.3, -1.2), (1.2, -1.2), (1.3, -.3)], 7, .34)
    return b
