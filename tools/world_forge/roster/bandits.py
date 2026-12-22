"""Where outlaws live: a palisaded camp, and an old stone fort patched with timber. Sculpted in metres, three to a tile.

The ruin kit at the top (block, rubble, broken, wall, drum) is shared with ``towers.py``."""
from math import atan2, cos, degrees, pi, sin

import numpy as np
from mathutils import Vector

from kit import DARK_STONE, IRON, M, OLD_TIMBER, ROPE, STONE, TIMBER, Build, mix, ragged, rough, smoothstep
from roster import model

BARK = [M.bark(c) for c in ("#5b4a39", "#665543", "#4e4033", "#6d5d4b", "#574a3e")]
CHAR = M.plain("#1f1a16")
BONE = M.bone("#857b62")
FORT = [M.stone(c) for c in ("#7d7565", "#6b6457", "#8a8170", "#5e584d", "#756a58", "#6a685d")]
BLOCKS = dict(colors=FORT, course=.46, length=.88, jitter=.05, proud=.085)          # the fort's big rough stones
BLOOD, SOOT = "#5f2723", "#282321"


# ---- broken stonework ------------------------------------------------------------------------
def block(b, at, size, colors=STONE, *, tumble=4, yaw=0):
    """One squared stone, chipped and out of true. at: the middle of its underside."""
    x, y, z = (s / 2 for s in size)
    v = [(sx * x * (1 + b.vary(.16)), y + sy * y * (1 + b.vary(.18)), sz * z * (1 + b.vary(.16)))
         for sx, sy, sz in ((-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1), (-1, 1, -1), (1, 1, -1), (1, 1, 1), (-1, 1, 1))]
    with b.at(at, (b.vary(tumble), yaw + b.vary(tumble), b.vary(tumble))):
        b.solid(v, [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], b.pick(colors, .14), bevel=min(size) * .19, crease=32)


def rubble(b, at, spread, count, colors=STONE, *, size=.42, heap=0.0):
    """Stones that came down: big ones in the middle, heaped ``heap`` metres high, small ones rolled away."""
    x, z = at
    rx, rz = spread if isinstance(spread, tuple) else (spread, spread)
    for i in range(count):
        d, a = b.rng.random() ** .7, b.rng.random() * 2 * pi
        s = size * b.rng.uniform(.5, 1.15) * (1.15 - .55 * d)
        block(b, (x + d * rx * sin(a), heap * (1 - d) * b.rng.uniform(.55, 1) - s * .12, z + d * rz * cos(a)),
              (s * 1.25, s * .75, s), colors, tumble=26, yaw=b.rng.random() * 180)


def broken(b, marks, bite=.28):
    """The ragged top of a ruined wall: its height at distance s, through marks [(s, height), ...]."""
    xs, ys = zip(*marks)
    seed = b.rng.random() * 50
    return lambda s: float(np.interp(s, xs, ys)) + bite * rough((s, seed, 0), .9)


def wall(b, p, q, top, thick=.7, *, colors=STONE, holes=(), course=.34, length=.62, hidden="", **kw):
    """A thick stone wall from p to q [x, z], its outside on the right-hand side. top(s): how high it still stands.

    holes: [(s0, y0, s1, y1)]. hidden: "in" or "out", the face nobody sees: it gets fewer, larger stones."""
    a, c = Vector((p[0], 0, p[1])), Vector((q[0], 0, q[1]))
    ln = (c - a).length
    way = (c - a) / ln
    out = Vector((-way.z, 0, way.x)) * thick / 2
    peak = max(top(ln * i / 40) for i in range(41)) + .1
    for s, coarse in ((1, hidden == "out"), (-1, hidden == "in")):
        ends = [a + out * s, c + out * s][::s]
        cut = [h if s > 0 else (ln - h[2], h[1], ln - h[0], h[3]) for h in holes]
        k = 1.9 if coarse else 1
        b.courses([(e.x, e.z) for e in ends], -.25, peak, colors, closed=False, course=course * k, length=length * k, holes=cut, core=None, **kw,
                  ruin=(lambda d: top(d)) if s > 0 else (lambda d: top(ln - d)))
    with b.at(tuple(a), (0, degrees(atan2(-way.z, way.x)), 0)):         # s runs along x, outside is +z
        n = max(1, round(ln / .48))
        edges = sorted({ln * i / n for i in range(n + 1)} | {h[k] for h in holes for k in (0, 2)})
        for x0, x1 in zip(edges, edges[1:]):
            mid, spans = (x0 + x1) / 2, [(-.25, top((x0 + x1) / 2) - .16)]
            for h in holes:
                if h[0] < mid < h[2]:
                    spans = [(-.25, h[1]), (h[3], spans[0][1])]
            for y0, y1 in spans:
                if y1 - y0 > .04 and x1 - x0 > .01:
                    b.box((mid, (y0 + y1) / 2, 0), (x1 - x0 + .01, y1 - y0, thick - .16), b.pick(colors[1:3]), bevel=0)
        x = 0.0
        while x < ln - .1:                                              # the head: loose stones bedded across both faces
            w = length * b.rng.uniform(.6, 1.2)
            mid = min(x + w / 2, ln)
            y, h = top(mid), b.rng.uniform(.22, .38)
            if not any(q[0] < mid < q[2] and q[3] > y - .1 for q in holes):
                split = b.rng.uniform(.35, .65) if b.rng.random() < .45 else 1
                for z0, z1 in ((0, split), (split, 1))[:1 + (split < 1)]:
                    block(b, (mid, y - h * .55 + b.vary(.05), thick * ((z0 + z1) / 2 - .5)), (w * .98, h, thick * (z1 - z0) * 1.04), colors)
            x += w


def drum(b, r, top, *, colors=STONE, thick=.42, sides=14, batter=.02, course=.34, length=.60, floor=0.0, holes=(), **kw):
    """A round tower about the origin. top(a): how high it still stands in direction a (radians, 0 = front, pi / 2 = +x).

    floor: height of the floor, or of what has fallen inside. holes: [(a0, y0, a1, y1)] in radians."""
    peak = max(top(2 * pi * i / 40) for i in range(40)) + .1
    half = 2 * pi / sides * (sides // 2)
    for start, k in ((-half / 2, 1), (half / 2, 1.8)):                  # the back half gets fewer, larger stones
        arc = [(r * sin(start + 2 * pi * i / sides), r * cos(start + 2 * pi * i / sides)) for i in range(sides // 2 + 1)]
        per = 2 * r * sin(pi / sides) * sides / 2 / pi                    # metres of wall to a radian
        b.courses(arc, -.25, peak, colors, closed=False, course=course * k, length=length * k, batter=batter, core=None, **kw,
                  ruin=lambda s, start=start: top((start + s / per) % (2 * pi)),
                  holes=[((h[0] - start) * per, h[1], (h[2] - start) * per, h[3]) for h in holes])
    r2 = r - thick - batter * peak
    b.courses(b.circle(r2, sides)[::-1], floor - .1, peak, colors, course=course * 1.35, length=length * 1.35, core=None, **kw,
              ruin=lambda s: top(2 * pi * ((sides - 1) / sides - s / (2 * sides * r2 * sin(pi / sides))) % (2 * pi)))
    n = 22
    for k in range(n):
        a = 2 * pi * k / n
        if not any(h[0] < a < h[2] for h in holes):
            y = top(a) - .16
            with b.at((0, 0, 0), (0, degrees(a), 0)):
                b.box((0, (y - .25) / 2, (r + r2) / 2 - .03), (2 * pi * r / n, y + .25, r - r2 - .20), b.pick(colors[1:3]), bevel=0)
    b.lathe([(r2 + .08, floor - .3), (r2 + .08, floor)], M.earth("#5a5042"), sides=sides)
    a = 0.0
    while a < 2 * pi - .1:
        w = length * b.rng.uniform(.6, 1.1)
        y, h = top(a), b.rng.uniform(.22, .36)
        with b.at((0, 0, 0), (0, degrees(a), 0)):
            block(b, (0, y - h * .55, (r + r2) / 2 - batter * y / 2), (w, h, (r - r2) * 1.06), colors)
        a += w / r


def merlon(b, at, width=.62, height=.62, thick=.42, colors=STONE, yaw=0):
    """One tooth of a battlement: two courses, or one where the top has gone."""
    with b.at(at, (0, yaw, 0)):
        k = b.rng.uniform(.4, .6)
        block(b, (-width * (1 - k) / 2, 0, 0), (width * k, height * .5, thick), colors, tumble=2)
        block(b, (width * k / 2, 0, 0), (width * (1 - k), height * .5, thick), colors, tumble=2)
        if b.rng.random() < .8:
            block(b, (0, height * .47, 0), (width * 1.04, height * .5, thick * 1.06), colors, tumble=3)


# ---- timber and cloth ------------------------------------------------------------------------
def stake(b, foot, top, r=.17):
    """A log with its bark on, hacked to a point."""
    a, c = Vector(foot), Vector(top)
    ln = (c - a).length
    sharp = 1 - r * b.rng.uniform(2.0, 3.4) / ln
    bow = Vector((b.vary(.05), 0, b.vary(.05)))
    bark = b.pick(BARK, .15)
    b.limb([(tuple(a), r * 1.06), (tuple(a.lerp(c, .5) + bow), r), (tuple(a.lerp(c, sharp)), r * .94), (tuple(c), r * .10)],
           [bark, bark, b.pick(M.wood("#8a7351"), .2)], sides=7, crease=42)


def palisade(b, path, low=2.2, high=2.8, r=.17, *, lean=0.0, gone=.03, rails=(.8, 1.7)):
    """Sharpened logs side by side along [(x, z), ...], outside on the right-hand side, lashed to rails within. lean: outward, metres."""
    for p, q in zip(path, path[1:]):
        a, c = Vector((p[0], 0, p[1])), Vector((q[0], 0, q[1]))
        ln = (c - a).length
        way = (c - a) / ln
        out = Vector((-way.z, 0, way.x))
        s = r
        while s < ln:
            k = r * b.rng.uniform(.82, 1.18)
            if b.rng.random() > gone:
                foot = a + way * s + out * b.vary(.05)
                h = b.rng.uniform(low, high) * (.6 if b.rng.random() < .05 else 1)
                stake(b, foot - Vector((0, .25, 0)), foot + way * b.vary(.13) + out * (lean + b.vary(.12)) + Vector((0, h, 0)), k)
            s += k * 2.02
        for y in rails:
            back = -out * (r + .06) + out * lean * y / high
            b.beam(a - way * .1 + back + Vector((0, y + b.vary(.12), 0)), c + way * .1 + back + Vector((0, y + b.vary(.12), 0)), OLD_TIMBER, size=(.13, .09), face=out)


def lashing(b, at, r=.13, rot=(0, 0, 0)):
    """Rope wound round a joint."""
    for k in (-1, 1):
        b.ring((at[0], at[1] + k * .035, at[2]), r + b.vary(.008), .036, ROPE, rot=(rot[0] + b.vary(9), rot[1], rot[2] + b.vary(9)), sides=7, tube=3)


def tent(b, at, yaw, width, length, height, colors, *, stripes=None, sag=.18, seed=1.0):
    """A ridge tent on two crossed pairs of poles, mouth to its own +Z. colors: [cloth, patch, patch, ...]. stripes: a second cloth."""
    w, d = width / 2, length / 2
    paints = [M.cloth(c) for c in (stripes or colors[0], *colors)]

    def cloth(u, v):
        side, k = (-1 if v < .5 else 1), abs(v - .5) * 2                # k: 0 at the ridge, 1 at the hem
        ridge = height - sag * sin(pi * u) - .05 * sin(6 * u + seed)
        hem = .03 + .24 * ragged(u + (side > 0) * .37, 5, seed) if k > .98 else 0
        belly = .13 * sin(pi * k) * (1 + .5 * sin(3.2 * pi * u + seed))
        return (side * w * (k - .5 * belly), ridge * (1 - k) - belly * .6 + hem + .04 * rough((u * 5, v * 6, seed), .8), (u - .5) * length * (1 + .06 * k) + .03 * sin(9 * v + seed))

    def patch(u, v):
        for i, (pu, pv, su, sv) in enumerate(((.24, .72, .10, .08), (.68, .82, .12, .07), (.66, .26, .13, .08), (.22, .14, .10, .07), (.40, .36, .06, .05), (.86, .64, .08, .05))):
            if abs(u - pu) < su and abs(v - pv) < sv:
                return 2 + i % (len(colors) - 1)
        return int(u * 6.99) % 2

    def soiled(p, c):       # smoke at the ridge, rain and mud down the cloth
        stain = max(0.0, rough((p[0] * .6, p[1] * .25, p[2]), .55, seed)) * .55 + .45 * max(0.0, 1 - p[1] / (.35 * height))
        return mix(c, "#3d3426", min(.75, stain))
    with b.at(at, (0, yaw, 0)):
        b.sheet(cloth, 14, 12, .022, paints, colors=patch, dirt=1.4, paint=soiled)
        b.sheet(lambda u, v: ((u - .5) * width * .94 * (1 - v), .04 + (height - .14) * v, -d + .05 + .07 * sin(5 * u + 3 * v)), 6, 6, .02, paints[1], dirt=1.4)
        for s in (-1, 1):       # flaps, one tied back
            fold = .62 if s < 0 else .34
            b.sheet(lambda u, v, s=s, fold=fold: (s * w * .95 * (1 - v) * (1 - u * fold), .05 + (height - .16) * v, d - .02 + .30 * u * (1 - v) + .05 * sin(9 * u)), 5, 6, .02, paints[1], dirt=1.4)
        for z in (-d - .04, d + .06):
            for s in (-1, 1):
                b.beam((s * (w + .06), -.2, z), (-s * .20, height + .34, z + b.vary(.08)), TIMBER, size=(.09, .09), bow=.02)
            lashing(b, (0, height + .02, z), .10)
        b.beam((0, height - .02, -d - .15), (b.vary(.04), height - .04, d + .22), TIMBER, size=(.08, .08), bow=.02)
        for s in (-1, 1):
            for z in (-d * .6, d * .55):
                b.tube([(s * w * .60, height * .40, z), (s * (w + .46), .04, z + b.vary(.12))], .014, ROPE, sides=4, per=1)
                b.beam((s * (w + .40), -.1, z), (s * (w + .54), .20, z), TIMBER, size=(.05, .05))


def boards_flat(b, at, width, depth, colors=OLD_TIMBER, **kw):
    """Boards laid as a floor. at: the middle of its front edge."""
    with b.at(at, (-90, 0, 0)):
        b.planks(width, depth, colors, back=False, **{"board": .24, "uneven": .10, **kw})


def lookout(b, deck, *, foot=1.0, top=.82, roof=1.5, rail=.72, ladder=True):
    """A crooked timber lookout: four splayed poles, a deck at height ``deck``, hurdled sides, a roof of stolen boards."""
    eave = deck + roof

    def pole(sx, sz, y):
        k = foot + (top - foot) * y / eave
        return Vector((sx * k, y, sz * k))
    for sx in (-1, 1):
        for sz in (-1, 1):
            b.log(pole(sx, sz, -.25), pole(sx, sz, eave + .1) + Vector((b.vary(.05), 0, b.vary(.05))), .10, b.rng.choice(("#5b4a39", "#6a5946", "#4f4236")), sides=7, bow=.012)
            lashing(b, pole(sx, sz, deck), .13)
    for (ax, az), (cx, cz) in (((-1, 1), (1, 1)), ((1, 1), (1, -1)), ((-1, 1), (-1, -1)), ((-1, -1), (1, -1))):
        low, mid = .35, deck * .52
        if deck > 1.5:
            b.beam(pole(ax, az, low), pole(cx, cz, mid), TIMBER, size=(.09, .07), bow=.02)
            b.beam(pole(cx, cz, mid), pole(ax, az, deck - .25), TIMBER, size=(.09, .07), bow=.02)
            b.beam(pole(ax, az, mid) * 1.02, pole(cx, cz, mid + b.vary(.1)) * 1.02, OLD_TIMBER, size=(.11, .08))
        b.beam(pole(ax, az, deck) * 1.05, pole(cx, cz, deck + b.vary(.05)) * 1.05, OLD_TIMBER, size=(.15, .12))
        b.beam(pole(ax, az, deck + rail) * 1.03, pole(cx, cz, deck + rail + b.vary(.08)) * 1.03, OLD_TIMBER, size=(.10, .09))
    k = foot + (top - foot) * deck / eave
    boards_flat(b, (0, deck + .07, k + .20), 2 * k + .36, 2 * k + .40)
    for yaw in (0, 90, 180, 270):                   # sides of odd boards; the ladder side has a gap
        with b.at((0, 0, 0), (0, yaw, 0)), b.at((0, deck + .10, k * .97)):
            b.planks(2 * k - .1, rail - .02, TIMBER + OLD_TIMBER, board=.22, uneven=.16, missing=.12, back=False, holes=[(-.3, 0, .3, 2)] if yaw == 90 and ladder else ())
    if ladder:
        b.ladder((k + .95, -.1, .10), (k + .14, deck + .55, 0), .46)
    return eave, top


def gable_of_boards(b, y, half, depth, rise, *, colors=OLD_TIMBER, over=.34, missing=.05):
    """A little crooked plank roof, ridge along x."""
    w, d = half + over, depth + over
    tilt = b.vary(.10)
    b.slope((-w, y, d), (w, y + tilt, d), (w, y + rise + tilt, 0), (-w, y + rise, 0), colors, kind="plank", sag=.06, missing=missing, size=(.21, 9.0))
    b.slope((w, y + tilt, -d), (-w, y, -d), (-w, y + rise, 0), (w, y + rise + tilt, 0), colors, kind="plank", sag=.06, missing=missing, size=(.21, 9.0))
    b.beam((-w - .12, y + rise + .04, 0), (w + .10, y + rise + tilt + .04, 0), TIMBER, size=(.12, .12))
    for s in (-1, 1):
        for z in (-1, 1):
            b.beam((s * (w - .05), y - .10, z * (d + .04)), (s * (w - .05), y + rise - .05, z * .02), TIMBER, size=(.07, .12), face=(0, 1, 0))


# ---- what they keep ----------------------------------------------------------------------------
def skull(b, at, size=.30, yaw=0, pitch=0, horns=False):
    """An old skull, brown with weather; with horns, an ox."""
    dark = M.plain("#15110d")
    with b.at(at, (pitch, yaw, b.vary(8)), size):
        b.ball((0, .10, -.10), (.38, .40, .50), BONE, sides=9, rows=6, dent=(.03, .4))
        if horns:
            b.box((0, -.42, .22), (.24, 1.05, .30), BONE, bevel=.06, taper=(2.1, 1.3))      # all muzzle
        else:
            b.box((0, -.08, .22), (.50, .36, .36), BONE, bevel=.06, taper=(1.25, 1.05))
            b.box((0, -.38, .22), (.34, .30, .28), BONE, bevel=.05, taper=(1.15, 1.1))
        for x in (-1, 1):
            b.ball((x * .155, -.02, .395 if not horns else .36), (.095, .085, .025), dark, sides=7, rows=4)
            if horns:
                b.tube([(x * .26, .20, 0), (x * .95, .30, 0), (x * 1.35, .85, .1)], [.13, .10, .02], M.bone("#5d543f"), sides=6, per=2)
        b.box((0, -.20 if not horns else -.78, .405 if not horns else .375), (.09, .11, .03), dark, bevel=0)


def shield(b, at, r=.42, rot=(0, 0, 0), color=BLOOD):
    """A round board shield, front to +Z, its paint half gone."""
    with b.at(at, rot), b.at((0, 0, 0), (90, 0, 0)):
        b.lathe([(r, -.03), (r, .02), (r * .62, .05), (r * .24, .06)], [IRON, M.wood(mix(color, "#54463a", .5)), M.wood("#4b3d2f")], sides=12, crease=30)
        b.lathe([(r * .26, .05), (r * .20, .11), (r * .07, .14)], M.metal("#6a5a4e"), sides=9)


def campfire(b, at, r=.62, pot=True):
    x, z = at
    with b.at((x, 0, z)):
        for k in range(10):
            a = 2 * pi * k / 10 + b.vary(.12)
            b.boulder((r * sin(a), 0, r * cos(a)), b.rng.uniform(.18, .30), b.pick(DARK_STONE), faces=6, detail=0)
        b.lathe([(r * .9, -.05), (r * .7, .05), (.02, .09)], M.earth("#2a2520"), sides=10)
        for k in range(6):
            a = 2 * pi * k / 6 + b.vary(.3)
            b.log((r * .85 * sin(a), .09, r * .85 * cos(a)), (.05 * sin(a), .30 + b.vary(.05), .05 * cos(a)), .07, CHAR, cut=CHAR, sides=6)
        for k in range(5):
            a = k * 1.3
            b.ball((.22 * sin(a), .12, .22 * cos(a)), (.10, .06, .09), M.glass("#a8481c"), sides=5, rows=4)
        if pot:
            for k in range(3):
                a = 2 * pi * k / 3 + .5
                b.beam((r * 1.45 * sin(a), -.1, r * 1.45 * cos(a)), (-.12 * sin(a), 1.75, -.12 * cos(a)), TIMBER, size=(.07, .07))
            lashing(b, (0, 1.62, 0), .10)
            b.tube([(0, 1.6, 0), (0, 1.02, 0)], .012, IRON, sides=4, per=1)
            b.lathe([(.05, .52), (.22, .57), (.29, .72), (.24, .90), (.27, .94)], M.metal("#2f3031"), sides=10, cap_color=M.plain("#3a2c1b"))
        b.fire((0, .16, 0), "campfire")


def tarp(b, at, yaw, size, bumps, color):
    """Canvas thrown over a heap. bumps: [(x, z, radius, height)] of what lies under it."""
    w, d = size
    seed = b.rng.random() * 9

    def drape(u, v):
        x, z = (u - .5) * w * (1 + .06 * sin(7 * v + seed)), (v - .5) * d * (1 + .07 * sin(8 * u + seed))
        y = max(h * (1 - smoothstep(.40, 1.75, ((x - bx) ** 4 + (z - bz) ** 4) ** .25 / r)) for bx, bz, r, h in bumps)
        return x, .03 + y + .03 * rough((x, z, seed), .4), z
    with b.at(at, (0, yaw, 0)):
        b.sheet(drape, 13, 11, .065, M.cloth(color), dirt=1.5, paint=lambda p, c: mix(c, "#4a4233", min(.7, max(0.0, .6 * rough(p, .5, seed) + .5 - p[1]))))
        for v in (.36, .66):            # roped down
            b.tube([tuple(Vector(drape(u, v + .05 * sin(5 * u))) + Vector((0, .05, 0))) for u in np.linspace(.02, .98, 12)], .022, ROPE, sides=4, per=1)


def chest(b, at, yaw=0):
    """A strongbox with its lid forced, coin inside."""
    with b.at(at, (0, yaw, 0)):
        b.box((0, .20, 0), (.72, .40, .44), b.pick(TIMBER), bevel=.02)
        b.box((0, .40, 0), (.62, .06, .34), M.metal("#9c7f3e"), bevel=.02, cuts=2, dent=(.05, .10))
        with b.at((0, .40, -.21), (-62, 0, 4)):
            b.limb([((-.37, 0, .20), (.22, .16)), ((.37, 0, .20), (.22, .16))], b.pick(TIMBER), sides=8, front=(0, 1, 0))
        for x in (-.24, .24):
            b.box((x, .21, 0), (.06, .42, .47), IRON, bevel=.005)


def spear(b, foot, top, head=.42):
    a, c = Vector(foot), Vector(top)
    way = (c - a).normalized()
    b.tube([tuple(a), tuple(c)], .028, TIMBER[0], sides=5, per=2)
    b.limb([(tuple(c - way * .06), .035), (tuple(c + way * head * .3), (.08, .02)), (tuple(c + way * head), .004)], M.metal("#6a5548"), sides=4)


def war_banner(b, at, width, length, yaw=0):
    """Their colours: a black field, a stripe of old red, half of it in rags."""
    seed = b.rng.random() * 9
    paints = [M.cloth(SOOT), M.cloth(BLOOD)]
    with b.at(at, (0, yaw, 0)):
        def hang(u, v):
            hem = length * (1 - .42 * ragged(u, 5, seed))
            return (u - .5) * width * (1 - .10 * v), -v * hem, .10 * v * sin(2.4 * pi * u + seed) + .07 * v * sin(4 * v + seed)
        b.sheet(hang, 10, 8, .016, paints, colors=lambda u, v: int(abs(u - .5) < .19 or v < .12), dirt=1.2)
        b.beam((-width / 2 - .16, .02, 0), (width / 2 + .16, .02 + b.vary(.04), 0), TIMBER, size=(.07, .07))


def gibbet(b, at, yaw=0, height=4.5):
    """A gallows post with an empty iron cage, its door hanging open."""
    with b.at(at, (0, yaw, 0)):
        b.beam((0, -.25, 0), (.10, height, 0), OLD_TIMBER, size=(.22, .22), bow=.012)
        b.beam((-.35, height - .20, 0), (1.35, height - .10, 0), OLD_TIMBER, size=(.18, .18))
        b.beam((.06, height - 1.05, 0), (.85, height - .22, 0), TIMBER, size=(.12, .12))
        for s in (-1, 1):
            b.beam((s * .62, -.1, 0), (.02, .75, 0), TIMBER, size=(.12, .12))
        rust = M.metal("#5d4436")
        with b.at((1.18, height - .22, 0), (3, 20, 4)):
            for k in range(4):
                b.ring((0, -.08 - .10 * k, 0), (.045, .06), .014, rust, rot=(90, 90 * (k % 2), 0), sides=7, tube=4)
            b.ring((0, -.52, 0), .07, .02, rust, sides=8, tube=4)
            for y, r in ((-.80, .36), (-1.35, .42), (-1.95, .36)):
                b.ring((0, y, 0), r, .016, rust, height=.075, sides=14, tube=4)
            for k in range(9):
                a = 2 * pi * k / 9
                if k == 1:
                    continue
                r = [(.05, -.52), (.36, -.80), (.42, -1.35), (.36, -1.95), (.10, -2.12)]
                b.tube([(q * sin(a), y, q * cos(a)) for q, y in r], .018, rust, sides=4, per=2)
            b.lathe([(.35, -1.99), (.35, -1.94)], rust, sides=10)


# ---- the models ----------------------------------------------------------------------------------
@model("buildings/lair_bandit_camp.glb", lamp_reach=.24)
def bandit_camp():
    b = Build(17)
    # Ring of sharpened logs, open at the gate; the front stands lower and leans out.
    palisade(b, [(1.15, 4.05), (3.35, 3.75), (4.15, 2.3)], 1.9, 2.5, lean=.18)
    palisade(b, [(4.15, 2.3), (4.25, -1.2), (3.9, -3.7), (1.6, -4.2), (-1.8, -4.25), (-3.9, -3.6), (-4.25, -.6), (-4.1, 2.5)], 2.3, 3.0, r=.18)
    palisade(b, [(-4.1, 2.5), (-3.3, 3.8), (-1.15, 4.0)], 1.9, 2.5, lean=.18)
    for x, z, dx, dz in ((1.75, 4.25, .25, .9), (2.5, 4.15, .4, .8), (3.3, 3.95, .7, .7), (-1.8, 4.2, -.2, .9), (-2.6, 4.1, -.4, .85), (-3.45, 3.85, -.7, .6)):
        for k in range(2):      # stakes set to spit a horse
            stake(b, (x + k * .26 - .1, -.2, z - .15), (x + k * .26 + dx * .85 + b.vary(.1), 1.05 + b.vary(.15), z + dz * .85), .10)

    # Gate: two trunks, a crooked lintel, skulls, and the leaf dragged open.
    for s in (-1, 1):
        b.log((s * 1.05, -.25, 4.0), (s * 1.0 + b.vary(.12), 3.75, 3.95), .19, "#54463a", sides=8)
        lashing(b, (s * 1.02, 3.28, 3.97), .23)
        skull(b, (s * 1.02, 3.92, 3.98), .40, yaw=s * -14)
    b.log((-1.65, 3.20, 4.02), (1.60, 3.42, 4.0), .13, "#5f5040", sides=8)
    skull(b, (-.02, 3.22, 4.22), .50, pitch=-14, horns=True)
    with b.at((-1.0, .05, 3.8), (0, 62, 3)):
        for k in range(5):
            stake(b, (.18 + k * .30, -.05, 0), (.18 + k * .30 + b.vary(.05), 1.9 + b.vary(.2), 0), .13)
        for y in (.5, 1.35):
            b.beam((0, y, .16), (1.6, y + b.vary(.1), .16), OLD_TIMBER, size=(.13, .07))

    # Lookout, back right, settling into the mud.
    with b.at((2.55, 0, -2.45), (1.5, -8, 4)):
        eave, half = lookout(b, 3.55, foot=1.12, top=.86, roof=1.45)
        gable_of_boards(b, eave, half, half, .95, missing=.11)
        b.canvas((-1.12, eave + .02, 1.24), (-.18, eave + .02, 1.27), (-.22, eave + 1.02, .02), (-1.02, eave + .98, .02), "#6a5b45", sag=-.03, torn=.35, nu=8, nv=6)     # a hide over the leak
        war_banner(b, (.05, 3.5, 1.18), 1.15, 2.2)
        b.beam((0, eave + .85, 0), (.10, eave + 1.85, 0), TIMBER, size=(.06, .06))
        b.sheet(lambda u, v: (.10 + .95 * u * (1 - .4 * ragged(v, 3, 2.6)), eave + 1.80 - (.50 - .22 * u) * v - .22 * u * u, .13 * sin(5 * u + v)), 8, 5, .014, M.cloth(SOOT))

    tent(b, (-1.75, 0, -1.85), 24, 2.9, 3.0, 2.35, ["#978a6c", "#5b5a44", "#6f5438", "#b0a27f"], stripes="#7c352b", seed=2.3)
    tent(b, (2.75, 0, .95), -58, 1.9, 2.1, 1.55, ["#6f6a52", "#8d7f63", "#5c4033"], seed=5.1)
    campfire(b, (.35, .95))
    for a, c in (((-.85, .16, 1.5), (-.55, .16, .35)), ((.1, .16, 2.2), (1.25, .16, 2.05))):
        b.log(a, c, .17, "#5d4d3d", sides=8)

    # The takings, under canvas, left of the gate.
    tarp(b, (-2.75, 0, 1.45), 12, (2.2, 2.3), [(-.35, -.35, .52, 1.10), (.35, .1, .45, .80), (-.2, .55, .40, .55)], "#7d7054")
    b.crate((-1.85, 0, 2.30), (.62, .50, .55), rot=(0, 28, 0))
    b.sack((-2.05, 0, 2.95), .52, "#85765a", rot=(0, 30, 6))
    b.crate((.45, 0, -2.35), (.72, .56, .62), rot=(0, -18, 0))
    b.crate((.50, .55, -2.38), (.52, .40, .46), rot=(0, 24, 0))
    b.barrel((1.15, 0, -2.05), .30, .78)
    b.sack((.25, 0, -1.70), .54, "#85765a", rot=(0, 20, 8))
    b.sack((.72, 0, -1.55), .46, "#76684e", rot=(-14, 80, -8))
    chest(b, (1.15, 0, -1.05), -25)
    gibbet(b, (1.75, 0, 2.95), -25)
    for x in (3.35, 3.55, 3.7):
        spear(b, (x, 0, 2.55), (x + .25, 2.55, 2.85))
    for k in range(6):          # firewood dumped at the back
        b.log((.1 + b.vary(.3), .10 + .09 * (k % 3), -3.3 - .13 * k), (1.35 + b.vary(.3), .10 + .09 * (k % 3), -3.3 - .13 * k + b.vary(.2)), .10, cut="#7d6748", sides=7)
    shield(b, (2.55, 3.95, -1.28), .44, (-6, -8, 4))
    shield(b, (-3.1, .42, 3.45), .42, (-20, 170, 0))
    skull(b, (3.02, 2.55, 3.98), .32, yaw=20)
    b.tufts([(-4.5, 2.6), (-4.6, -.6), (-4.2, -3.9), (-1.8, -4.6), (1.6, -4.55), (4.2, -4.0), (4.6, -1.2), (4.5, 2.3), (3.6, 4.0)], 40, .42)
    b.tufts([(-3.5, 4.0), (-1.4, 4.2)], 9, .38)
    return b


@model("buildings/poi_bandit_fortress.glb", lamp_reach=.24)
def bandit_fortress():
    b = Build(29)
    far, line, r = 5.65, 5.75, 1.72         # tower centres, wall line, tower radius

    # Four towers: a beacon, a lookout, a stump and a landslide.
    with b.at((-far, 0, far)):
        gap = 5.75                          # a bite out of the front left, boarded over
        drum(b, r, lambda a: 4.25 - 1.7 * max(0, 1 - (abs(a - gap) / .42) ** 1.5) + .08 * sin(5 * a), floor=3.3, holes=[(.30, 2.1, .52, 3.0)], **BLOCKS)
        with b.at(((r + .06) * sin(gap), 2.35, (r + .06) * cos(gap)), (-1, degrees(gap), 0)):
            b.planks(1.75, 1.75, OLD_TIMBER, board=.26, across=True, uneven=.22, missing=.12, back=False)
            for x in (-.6, .55):
                b.beam((x, -.2, .10), (x + .1, 1.95, .09), TIMBER, size=(.13, .09))
        for k in range(9):
            a = 2 * pi * (k + .5) / 9
            if k != 8:
                merlon(b, ((r - .22) * sin(a), 4.28, (r - .22) * cos(a)), .70, .74, .38, FORT, degrees(a))
        beacon(b, (.1, 3.3, 0))
        b.ivy((1.08, 0, 1.36), 1.4, 3.3, yaw=38, color="#4a5230", thick=.6)
    with b.at((far, 0, -far)):
        drum(b, r, broken(b, [(0, 4.1), (7, 4.1)], .22), floor=3.7, **BLOCKS)
        with b.at((0, 3.55, 0), (1, 6, 3)):
            eave, half = lookout(b, 1.15, foot=1.02, top=.95, roof=1.25, ladder=False)
            hipped(b, eave, half + .42, 1.35)
            shield(b, (.30, 1.45, 1.05), .42, (-4, 5, 0))
    lean = b.rng.random() * 9
    with b.at((-far, 0, -far)):
        drum(b, r, lambda a: 3.7 - 1.45 * cos(a - .75) + .30 * rough((sin(a) * 2, cos(a) * 2, lean), .9), floor=1.6, **BLOCKS)
        with b.at((0, 1.6, 0)):
            rubble(b, (0, 0), 1.0, 6, FORT, size=.5, heap=.5)
        b.beam((-.9, 2.0, -.7), (.75, 3.1, .5), TIMBER, size=(.18, .18))
    with b.at((far, 0, far)):
        drum(b, r, lambda a: 1.9 - 1.25 * cos(a - .55) + .28 * rough((sin(a) * 2, cos(a) * 2, lean), .8), floor=.7, **BLOCKS)
        rubble(b, (.35, .45), (1.3, 1.3), 14, FORT, size=.60, heap=1.0)
        b.beam((-.7, 2.5, -.6), (.8, .55, 1.35), TIMBER, size=(.17, .17))
        b.beam((.3, 1.9, -.9), (1.25, .55, .75), TIMBER, size=(.14, .14))

    # Curtain walls. Where they fell, a row of logs closes the gap.
    wall(b, (-4.15, line), (-2.2, line), lambda s: 3.25, .85, hidden="in", **BLOCKS)
    for x in (-3.65, -2.7):
        merlon(b, (x, 3.3, line + .20), .60, .66, .40, FORT)
    wall(b, (2.2, line), (4.3, line), broken(b, [(0, 3.1), (.5, 2.6), (1.0, 1.2), (2.1, 1.0)]), .85, hidden="in", **BLOCKS)
    palisade(b, [(2.6, line - .64), (4.3, line - .62)], 2.7, 3.4, .18, gone=0)
    wall(b, (-line, -4.1), (-line, 4.1), lambda s: 2.95 + .1 * sin(3 * s), .95, hidden="out", **BLOCKS)
    for z in (-3.0, -1.95, .2, 1.25, 2.3, 3.3):
        merlon(b, (-line - .27, 2.95, z), .60, .64, .38, FORT, -90)
    wall(b, (line, 4.1), (line, -4.1), broken(b, [(0, 1.5), (1.4, 2.7), (3.2, 3.2), (4.2, 2.8), (5.0, 1.0), (6.3, .9), (6.9, 2.4), (8.2, 3.2)]), .85, hidden="out", **BLOCKS)
    palisade(b, [(line + .64, -.4), (line + .62, -2.9)], 2.7, 3.5, .18, gone=0)
    wall(b, (4.1, -line), (-4.1, -line), broken(b, [(0, 3.5), (3.4, 3.3), (4.3, 1.4), (5.6, 1.1), (6.4, 2.6), (8.2, 3.4)]), .85, hidden="out", **BLOCKS)
    palisade(b, [(.3, -line - .62), (-2.3, -line - .64)], 2.7, 3.5, .18, gone=0)
    rubble(b, (-.9, -4.9), (1.2, .6), 7, FORT, size=.5, heap=.4)
    rubble(b, (4.9, -1.7), (.6, 1.1), 7, FORT, size=.5, heap=.4)
    rubble(b, (3.4, 6.45), (1.0, .4), 6, FORT, size=.45, heap=.2)

    for x, z, w, h in ((-3.1, line + .46, 1.6, 2.6), (-3.6, -line + .47, 1.3, 2.9), (4.2, -line + .47, .9, 2.4)):
        b.ivy((x, 0, z), w, h, color="#4a5230", thick=.7)

    gatehouse(b, line + .1)
    for x, z in ((-2.75, 6.75), (2.7, 6.85)):       # a warning
        b.beam((x, -.25, z), (x + b.vary(.1), 2.2, z), OLD_TIMBER, size=(.10, .10), taper=.6)
        skull(b, (x, 2.28, z + .02), .40, yaw=-8 * x)

    # Steps to the wall walk.
    for k in range(9):
        h = 2.9 * (k + 1) / 9
        b.box((-4.85, h / 2 - .1, 1.6 - .42 * k), (.90, h, .44), b.pick(FORT), bevel=0)
        block(b, (-4.83, h - .16, 1.62 - .42 * k), (1.0, .20, .48), FORT, tumble=2)

    # A shed against the back wall, roofed with doors, floorboards and a cart side.
    for x in (.35, 2.05, 3.75):
        b.log((x, -.25, -3.35), (x + b.vary(.06), 2.05, -3.35), .11, sides=7)
    b.beam((.1, 1.94, -3.35), (4.0, 1.90, -3.35), TIMBER, size=(.16, .16))
    b.slope((0, 1.98, -2.95), (4.1, 1.90, -2.95), (4.1, 3.02, -5.3), (0, 3.10, -5.3), OLD_TIMBER + TIMBER[:1], kind="plank", sag=.06, missing=.05, size=(.24, 9))
    b.barrel((.80, 0, -3.95), .30, .78)
    for x, z, a in ((1.45, -4.1, 20), (1.95, -3.75, 70), (1.65, -3.65, -40)):
        b.sack((x, 0, z), .56, "#85765a", rot=(b.vary(6), a, b.vary(9)))
    b.tufts([(2.5, -4.2), (3.6, -3.7)], 14, .50, "#6b6040", spray="hay", spread=.35)

    tent(b, (-2.35, 0, -2.0), 28, 2.9, 3.2, 2.45, ["#978a6c", "#5b5a44", "#6f5438", "#b0a27f"], stripes="#7c352b", seed=7.7)
    tent(b, (3.0, 0, .85), -62, 1.9, 2.2, 1.6, ["#6f6a52", "#8d7f63", "#5c4033"], seed=3.1)
    campfire(b, (.75, -.55))
    for a, c in (((-.45, .17, .55), (-.55, .17, -.75)), ((.15, .17, .85), (1.45, .17, .75))):
        b.log(a, c, .17, "#5d4d3d", sides=8)
    tarp(b, (3.5, 0, 3.4), -15, (2.0, 2.0), [(-.3, -.3, .5, 1.0), (.35, .15, .42, .75)], "#7d7054")
    b.crate((-3.6, 0, 3.75), (.70, .56, .62), rot=(0, 15, 0))
    b.barrel((-2.75, 0, 3.95), .29, .76)
    b.sack((-2.85, 0, 3.2), .52, "#85765a", rot=(0, 30, 6))
    chest(b, (-3.75, 0, 2.75), 60)
    b.beam((-.9, 1.25, -4.1), (.05, 1.25, -4.0), OLD_TIMBER, size=(.09, .09))          # arms leaning on a rail
    for s in (-.85, 0):
        b.beam((s, -.2, -4.05), (s, 1.4, -4.05), OLD_TIMBER, size=(.11, .11))
    for k in range(4):
        spear(b, (-.8 + .2 * k, 0, -3.65), (-.78 + .22 * k + b.vary(.08), 2.35, -4.3))
    shield(b, (-.45, .50, -3.78), .44, (-24, 0, 0))
    b.tufts([(-7.4, -5), (-6.4, 4), (-7.3, 5.5), (-5.7, 7.4), (-2.4, 6.5)], 26, .42)
    b.tufts([(2.3, 6.5), (5, 7.3), (7.4, 5.5), (6.4, 3), (6.4, -4), (7.3, -5.6)], 30, .42)
    b.tufts([(-5.1, 4), (-4.2, 5.1), (5.1, 4), (5.1, -3.5), (3.5, -5.2), (-3.6, -5.1)], 26, .34)
    return b


def hipped(b, y, half, rise):
    """A square shingled cap, its four sides meeting at a crooked point."""
    tip = Vector((.10, y + rise, -.05))
    ring = [Vector((-half, y, half)), Vector((half, y + .06, half)), Vector((half, y, -half)), Vector((-half, y + .05, -half))]
    for k in range(4):
        p, q = ring[k], ring[(k + 1) % 4]
        b.slope(p, q, tip.lerp(q, .03), tip.lerp(p, .03), kind="shingle", sag=.05, missing=.05, size=(.32, .60))
        b.beam(p + (p - q) * .02 + Vector((0, .05, 0)), tip + Vector((0, .05, 0)), TIMBER, size=(.09, .06), face=(0, 1, 0))
    b.beam(tip - Vector((0, .1, 0)), tip + Vector((.05, .75, 0)), TIMBER, size=(.08, .08), taper=.6)


def beacon(b, at, lit=True):
    """An iron fire basket on a stand."""
    rust = M.metal("#5d4436")
    with b.at(at):
        for k in range(3):
            a = 2 * pi * k / 3
            b.tube([(.36 * sin(a), 0, .36 * cos(a)), (.10 * sin(a), .55, .10 * cos(a)), (.24 * sin(a), .95, .24 * cos(a))], .025, rust, sides=5, per=2)
        for y, q in ((.72, .20), (.98, .32), (1.20, .38)):
            b.ring((0, y, 0), q, .014, rust, height=.05, sides=12, tube=4)
        for k in range(8):
            a = 2 * pi * k / 8
            b.tube([(.12 * sin(a), .68, .12 * cos(a)), (.32 * sin(a), .98, .32 * cos(a)), (.40 * sin(a), 1.34, .40 * cos(a))], .014, rust, sides=4, per=1)
            b.log((.22 * sin(a + .3), .82, .22 * cos(a + .3)), (-.10 * sin(a), 1.12, -.10 * cos(a)), .055, CHAR, cut=CHAR, sides=5)
        if lit:
            b.fire((0, 1.05, 0), "basket")


def arch(b, z, span, spring, deep, colors=FORT, rise=.95):
    """A worn arch of wedge stones across x = -span..span, and what is left of the wall it carried."""
    n = 9
    for k in range(n):
        a0, a1 = pi * k / n + .015, pi * (k + 1) / n - .015
        out, front = .46 + b.vary(.07), deep / 2 + b.vary(.06)
        ring = [(-cos(a) * q, spring + sin(a) * q * rise) for a, q in ((a0, span + b.vary(.03)), (a1, span + b.vary(.03)), (a1, span + out), (a0, span + out))]
        b.solid([(x, y, z + dz) for dz in (-front, front) for x, y in ring],
                [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], b.pick(colors, .14), bevel=.045, crease=32)
    crown = spring + (span + .42) * rise
    b.box((0, crown - .06, z), (2 * span + .1, .42, deep - .25), b.pick(colors), bevel=0)
    x = -span
    for w in (.62, .80, .52, .46):
        block(b, (x + w / 2, crown - .06 - .14 * (abs(x + w / 2) > .5), z), (w * .97, .42, deep * .94), colors, tumble=3)
        x += w


def gatehouse(b, z):
    """Two stone piers and an arch; behind it a spiked grille hauled up on a timber hoist."""
    for s, tall in ((-1, 4.35), (1, 3.75)):
        b.courses(b.rect(1.15, 1.6, center=(s * 1.76, z)), -.25, tall, FORT, course=.44, length=.78, batter=.01, jitter=.04, proud=.07)
        for x in (-.28, .28):
            for dz in (.55, -.5):
                if (s, x, dz) != (1, .28, .55):
                    merlon(b, (s * 1.76 + x * 1.05, tall, z + dz), .46, .62, .42, FORT)
        war_banner(b, (s * 1.76, tall - .25, z + .92), .86, 2.3 if s < 0 else 1.9)
    arch(b, z + .15, 1.20, 2.35, 1.0)
    back = z - .62
    for s in (-1, 1):
        b.beam((s * 1.30, -.25, back), (s * 1.22, 5.75, back), OLD_TIMBER, size=(.24, .24))
        b.beam((s * 1.25, 5.0, back), (s * .75, 5.6, back), TIMBER, size=(.12, .12))
        b.beam((s * 1.26, 4.6, back - .05), (s * 1.3, .1, back - 1.3), TIMBER, size=(.15, .15))
    b.log((-1.75, 5.72, back), (1.75, 5.62, back), .16, "#54463a", sides=8)
    rust = M.metal("#5a4336")
    for k in range(7):
        x = -1.02 + .34 * k
        low = 2.30 + b.vary(.05)
        b.beam((x, low, back), (x + b.vary(.03), 5.05 + b.vary(.08), back), TIMBER, size=(.12, .10), bow=.004)
        b.limb([((x, low + .10, back), .075), ((x, low - .04, back), .06), ((x, low - .42, back), .006)], rust, sides=4)
    for k in range(5):
        y = 2.62 + .55 * k
        b.beam((-1.16, y, back + .07), (1.16, y + b.vary(.04), back + .07), OLD_TIMBER, size=(.12, .06), bow=.004)
    for x in (-.55, .50):
        b.tube([(x, 5.0, back + .05), (x + .02, 5.80, back + .18)], .03, ROPE, sides=5, per=1)
        lashing(b, (x, 5.68, back), .19, rot=(0, 0, 90))
