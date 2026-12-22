"""Old and holy places: temple ruins, a druids' grove, a wayside shrine, a strange well and a buried chest.
Sculpted in metres, shown at a third of that: a person is about 3 m tall here."""
from math import cos, pi, radians, sin

import numpy as np
from mathutils import Vector

from kit import (BRASS, CLAY, GLOW, IRON, M, OLD_TIMBER, ROPE, SHINGLE, STONE, TIMBER, Build, mix, ragged, rough,
                 smoothstep, tint)
from roster import model
from roster.caves import BLACK, BONE, GOLD, apron, fern, heap, skull, sod, surface

MARBLE = [M.stone(c) for c in ("#a39b88", "#968e7c", "#b0a793", "#8b8475")]


def flag(b, at, size, colors=MARBLE, *, yaw=0, thick=.16, chip=.12):
    """A cheap paving stone whose top is at ``at``: uneven outline, sunk and tipped a little, corners broken."""
    w, d = size[0] / 2, size[1] / 2
    ring = []
    for x, z in ((-w, -d), (0, -d), (w, -d), (w, 0), (w, d), (0, d), (-w, d), (-w, 0)):
        k = 1 - chip * b.rng.random() * (1.6 if x and z else .5)
        ring.append((x * k, z * k))
    verts = [(x, -thick, z) for x, z in ring] + [(x, -.03, z) for x, z in ring] + [(x * .93, b.vary(.008), z * .93) for x, z in ring]
    faces = [(8 * j + k, 8 * j + (k + 1) % 8, 8 * j + 8 + (k + 1) % 8, 8 * j + 8 + k) for j in (0, 1) for k in range(8)] + [tuple(range(8)), tuple(range(16, 24))]
    with b.at(at, (b.vary(1.6), yaw + b.vary(3), b.vary(1.6))):
        b.solid(verts, faces, b.pick(colors), crease=35)


# ---- the ruins --------------------------------------------------------------------------
def drum(b, r, h, color, *, flutes=14, broken=0.0, foot=1.0):
    """One stone of a fluted column, standing on y = 0. broken: metres its top is sheared off."""
    n, lean, seed = 2 * flutes, b.rng.random() * 6, b.rng.random() * 9

    def shape(a, t):
        return (1.0 if round(a / pi * flutes) % 2 else .91) * (1 - .05 * max(0.0, rough((sin(a) * 2, t * 2, cos(a) * 2 + seed), .8)))

    def lift(a, t):
        return -broken * (.5 + .5 * sin(a + lean) + .35 * sin(4 * a + seed)) if t == 1 else 0
    b.body([(0, r * .97 * foot, r * .97 * foot), (.05, r * foot, r * foot), (h - .06, r, r), (h, r * .95, r * .95)], b.pick(color, .07), sides=n, shape=shape, lift=lift, crease=24, edge=1.2)


def column(b, at, height, r=.52, *, whole=False, broken=.5):
    """A fluted column of stacked drums, none quite true, on a square base. whole: it still has its capital."""
    x, y, z = at
    with b.at(at, (b.vary(1.2), b.rng.random() * 90 if not whole else 0, b.vary(1.2))):
        flag(b, (0, .20, 0), (r * 2.9, r * 2.9), thick=.45)
        b.lathe([(r * 1.32, .18), (r * 1.38, .26), (r * 1.18, .33), (r * 1.22, .40), (r * 1.02, .46)], b.pick(MARBLE), sides=18, dent=(.02, .3), crease=30)
        top, base = .45, .45
        while top < height - .05:
            h = min(height - top, b.rng.uniform(.85, 1.2))
            if height - top - h < .4:
                h = height - top
            last = top + h >= height - .05
            with b.at((b.vary(.035), top, b.vary(.035)), (0, b.rng.random() * 25, 0)):
                drum(b, r * (1 - .035 * (top - base)), h, MARBLE, broken=0 if whole or not last else min(broken, h * .7))
            top += h
        if whole:
            q = r * (1 - .035 * (top - base))
            b.lathe([(q * .98, height - .02), (q * 1.06, height + .05), (q * 1.45, height + .22), (q * 1.50, height + .27)], b.pick(MARBLE), sides=18, dent=(.02, .3), crease=35)
            b.box((0, height + .36, 0), (r * 3.0, .20, r * 3.0), b.pick(MARBLE), bevel=.03, cuts=1, dent=(.03, .4), crease=35)


def fallen_drum(b, at, yaw, r=.5, h=1.0, *, sunk=.10):
    with b.at((at[0], r - sunk, at[1]), (0, yaw, 0)), b.at((0, 0, -h / 2), (90, 0, b.rng.random() * 90)):
        drum(b, r, h, MARBLE, broken=.18)


def headless_saint(b, at, height=3.1):
    """A robed stone figure on a plinth; its head lies in the grass."""
    s = height / 3.1
    stone = [M.stone(c) for c in ("#a59d8b", "#999180")]
    with b.at(at, scale=s):
        b.courses(b.rect(1.35, 1.25), -.2, .95, MARBLE, course=.38, length=.62, proud=.03)
        flag(b, (0, 1.07, 0), (1.65, 1.5), thick=.16)

        def folds(a, t):
            return 1 + (.10 * sin(7 * a + 1.5 * t) + .05 * sin(12 * a)) * max(0.0, 1 - 1.25 * t)
        b.body([(1.05, .50, .42), (1.35, .43, .36), (1.95, .36, .29), (2.45, .39, .27), (2.80, .44, .27, 0, .01), (3.02, .32, .21, 0, .02), (3.10, .15, .14, .01, .03), (3.17, .11, .11, .02, .04)],
               stone[0], sides=26, shape=folds, lift=lambda a, t: .06 * sin(2 * a) if t == 1 else 0, dent=(.02, .3), crease=45)
        # One arm holds a book to the breast, the other broke off below the shoulder.
        b.limb([((-.40, 2.82, .02), .15), ((-.52, 2.35, .10), .14), ((-.30, 2.12, .36), .12), ((.02, 2.22, .42), .08)], stone[1], sides=9, dent=(.02, .2))
        b.box((.06, 2.30, .44), (.34, .42, .11), stone[0], rot=(-12, 0, 8), bevel=.02)
        b.limb([((.40, 2.82, .02), .15), ((.53, 2.50, .06), .14), ((.56, 2.38, .07), .10)], stone[1], sides=9, dent=(.02, .2))
        b.sheet(lambda u, v: ((u - .5) * (1.0 + .15 * v), 2.92 - 1.75 * v, -.30 - .12 * v - .04 * sin(9 * u)), 9, 5, .05, stone[1])


def broken_wall(b, width, ruin, *, thick=.62, top=4.4):
    """Big squared blocks round a rubble core, on z = 0, standing to ruin(x) metres at x."""
    for turned in (0, 180):
        with b.at(rot=(0, turned, 0)), b.at((0, 0, thick / 2)):
            b.stonework(width, top, MARBLE, course=.44, length=.86, depth=.16, proud=.04, core_depth=thick - .1 if not turned else .05,
                        ruin=(lambda q: ruin(q - width / 2)) if not turned else (lambda q: ruin(width / 2 - q)))
    for _ in range(int(width * 2)):
        x = b.vary(width / 2 - .3)
        b.boulder((x, ruin(x) - .12, b.vary(.12)), b.rng.uniform(.20, .40), b.pick(MARBLE), faces=8, detail=0)


@model("buildings/poi_ancient_ruins.glb")
def ancient_ruins():
    b = Build(23)
    pave = [M.stone(c) for c in ("#857d6d", "#777061", "#918977", "#6b6558")]
    # The temple floor. Roots, frost and thieves have had half of it.
    gaps = []
    z = -6.35
    while z < 6.2:
        deep = b.rng.uniform(.95, 1.40)
        x = -5.35 - b.rng.random() * .4
        while x < 5.0:
            wide = b.rng.uniform(.90, 1.75)
            mid = (x + wide / 2, z + deep / 2)
            edge = max(abs(mid[0]) / 5.6, abs(mid[1]) / 6.6)
            if rough((*mid, 4), 2.6) + .5 * rough((*mid, 9), .9) + .55 * max(0, edge - .72) / .28 > .52:
                gaps.append(mid)
            elif b.rng.random() < .22:       # cracked across
                cut = wide * b.rng.uniform(.35, .65)
                flag(b, (x + cut / 2, .20 + b.vary(.04), mid[1]), (cut * .97, deep * .95), pave, yaw=b.vary(4), thick=.35, chip=.16)
                flag(b, (x + (wide + cut) / 2, .17 + b.vary(.04), mid[1]), ((wide - cut) * .95, deep * .95), pave, yaw=b.vary(5), thick=.35, chip=.16)
            else:
                flag(b, (mid[0], .20 + b.vary(.035), mid[1]), (wide * .97, deep * .96), pave, thick=.35, chip=.10)
            x += wide
        z += deep
    b.sheet(lambda u, v: ((u - .5) * 11.6 * (1 - .10 * abs(sin(7 * v))), .07 + .04 * sin(20 * u) * sin(17 * v) - .14 * (max(abs(u - .5), abs(v - .5)) > .49), (v - .5) * 13.4 * (1 - .06 * abs(sin(9 * u)))),
            12, 12, .04, M.earth("#4b452f"), dirt=1.3, crease=70)

    # The colonnade: three columns are whole, and two of them still carry their beam.
    for x, z, h, whole in ((-3.65, 4.2, 2.5, 0), (3.65, 4.2, 1.35, 0), (-3.65, 1.3, 4.05, 1), (3.65, 1.3, 3.1, 0), (-3.65, -1.6, 4.05, 1), (3.65, -1.6, .95, 0), (-3.65, -4.5, 3.3, 0), (3.65, -4.5, 4.05, 1)):
        column(b, (x, .18, z), h, whole=bool(whole))
    for k, (z0, z1, tip) in enumerate(((-2.35, -.20, 0), (-.12, 2.05, 1.5))):
        b.box((-3.65, 4.92 + .03 * k, (z0 + z1) / 2), (.98, .56, z1 - z0), b.pick(MARBLE), rot=(tip, 0, b.vary(2)), bevel=.035, cuts=2, dent=(.05, .5), crease=35)
        b.box((-3.65, 5.24 + .03 * k, (z0 + z1) / 2 + .05), (1.22, .13, (z1 - z0) * .92), b.pick(MARBLE), rot=(tip, 0, b.vary(2)), bevel=.025, cuts=2, dent=(.04, .4), crease=35)
    # The fallen ones, as they rolled.
    for x, z, yaw, h in ((4.9, 3.1, 78, 1.05), (6.05, 3.5, 64, .95), (6.45, 4.95, 20, 1.0), (2.35, -2.35, -66, 1.1), (1.55, 5.55, 82, 1.05), (.25, 5.95, 101, 1.0), (-5.75, -3.1, 12, 1.05), (-6.5, 1.9, 150, .8)):
        fallen_drum(b, (x, z), yaw, r=.49, h=h, sunk=.02 if abs(x) > 5.6 or abs(z) > 6.4 else -.16)
    with b.at((-1.15, .55, 5.75), (62, 25, 14)):        # a capital, upside down
        b.lathe([(.50, 0), (.55, .06), (.76, .22), (.78, .28)], b.pick(MARBLE), sides=16, dent=(.03, .3), crease=35)
        b.box((0, .38, 0), (1.5, .20, 1.5), b.pick(MARBLE), bevel=.03, cuts=1, dent=(.03, .4), crease=35)

    # Back wall and a stretch of the side.
    with b.at((0, 0, -6.55)):
        broken_wall(b, 11.4, lambda x: max(.5, 1.5 + 1.0 * sin(1.1 * x + 2.2) + 2.3 * smoothstep(2.6, 5.2, x) - .7 * smoothstep(-1, -5, x)))
    b.courses(b.rect(.80, .80, (5.62, -6.52)), 0, 4.35, MARBLE, course=.44, length=.80, proud=.04, cap=True)
    with b.at((5.65, 0, -4.35), (0, 90, 0)):
        broken_wall(b, 4.0, lambda x: max(.45, 2.5 + 1.75 * x * .8))

    headless_saint(b, (0, .18, -4.75), 3.5)
    pale = M.stone("#a59d8b")         # the saint's head, face up in the weeds
    with b.at((1.25, .42, -3.55), (-62, 35, 30)):
        b.ball((0, 0, 0), (.24, .31, .27), pale, sides=12, rows=9, dent=(.02, .12))
        b.box((0, -.03, .26), (.07, .15, .10), pale, bevel=.02, taper=(.5, .5))
        b.ball((0, .10, -.05), (.27, .26, .27), tint(pale, .85), sides=12, rows=7, dent=(.03, .08))
        for q in (-1, 1):
            b.ball((q * .095, .03, .225), (.045, .03, .03), M.stone("#5a5447"), sides=6, rows=4)

    # The altar. Something in it is still awake.
    def warm(p, c):
        return mix(c, "#d99a38", .75 * smoothstep(.75, .15, (p[0] ** 2 + p[2] ** 2) ** .5) * smoothstep(1.0, 1.35, p[1]))
    flag(b, (0, .36, -.6), (3.5, 2.7), thick=.4, chip=.07)
    flag(b, (0, .54, -.6), (2.7, 1.95), thick=.3, chip=.07)
    with b.at((0, .52, -.6), (0, 3, .8)):
        b.box((0, .42, 0), (1.75, .86, 1.0), b.pick(MARBLE), bevel=.04, cuts=3, dent=(.035, .35), crease=35)
        b.box((0, .93, 0), (2.10, .19, 1.32), b.pick(MARBLE), bevel=.035, cuts=4, dent=(.03, .3), crease=35, paint=warm)
        b.lathe([(.30, 1.00), (.42, 1.10), (.45, 1.17), (.41, 1.17), (.36, 1.11)], M.metal("#a07c3a"), sides=16, dirt=.9, dent=(.012, .15))
        b.body([(1.05, .36, .36), (1.12, .37, .37), (1.135, .22, .22), (1.14, .07, .07)], M.plain("#a8792c"), sides=16, dirt=0, ao=.4,
               paint=lambda p, c: mix("#ffdc86", c, smoothstep(.02, .34, (p[0] ** 2 + p[2] ** 2) ** .5)))
        for x, marks in ((-.52, ((0, .16, 0, .60), (0, .60, .13, .44), (0, .40, .11, .28))), (0, ((-.12, .22, .12, .22), (-.12, .22, 0, .60), (.12, .22, 0, .60), (0, .10, 0, .44))), (.52, ((0, .16, 0, .60), (-.12, .48, .12, .30), (.12, .48, -.12, .30)))):
            for x0, y0, x1, y1 in marks:
                b.beam((x + x0, y0, .52), (x + x1, y1, .52), GLOW, size=(.040, .022), bow=0, wear=.004)
                b.beam((x + x0, y0, .528), (x + x1, y1, .528), M.plain("#d29a3c"), size=(.022, .016), bow=0, wear=.003, dirt=0)
        for x, h in ((-.78, .26), (-.66, .15), (.74, .20)):
            candle(b, (x, 1.02, .30 + b.vary(.08)), h, .05)

    # Urns for the dead; one is broken.
    for x, z, tip in ((-4.9, 5.5, 0), (4.75, -5.6, 0), (-2.2, -5.55, 78)):
        b.lathe([(.16, 0), (.20, .05), (.15, .10), (.34, .45), (.38, .68), (.26, .92), (.20, 1.0), (.27, 1.08), (.20, 1.08), (.15, .95)], b.pick(CLAY), center=(x, .2 + (.32 if tip else 0), z), rot=(0, 40, tip), sides=13, dent=(.02, .3))

    # The field takes it back.
    top = surface(b)
    for x, z in gaps:
        for _ in range(2):
            q = top(x + b.vary(.45), z + b.vary(.4))[0]
            if q.y < .4:
                b.tuft(q, b.rng.uniform(.30, .62), b.rng.choice(("#66733a", "#77783f", "#5a6a34")), spray=b.rng.choice(("grass", "grass", "moss", "fern", "daisy")), n=3)
    b.tufts([(-6.1, -6.6), (-6.2, 6.6), (6.2, 6.7), (6.2, -6.4)], 60, .44)
    for x, z in ((-3.65, 4.2), (3.65, 4.2), (3.65, 1.3), (-3.65, -4.5), (3.65, -1.6), (0, -4.0), (0, .75), (4.9, 3.1), (1.5, 5.6), (6.3, 4.8)):
        for _ in range(4):
            a = b.rng.random() * 6
            b.tuft((x + sin(a) * .85, .12, z + cos(a) * .85), b.rng.uniform(.3, .55), n=2)
    for x, z, yaw, h in ((-3.65, 1.3, 20, 2.9), (-3.65, 1.3, 100, 2.0), (3.65, -4.5, -20, 3.2), (3.65, -4.5, 60, 2.2), (-3.65, -4.5, 10, 2.4)):
        r = radians(yaw)
        b.ivy((x + .50 * sin(r), .2, z + .50 * cos(r)), .72, h, yaw=yaw, thick=.9)
    b.ivy((4.3, .1, -6.2), 2.4, 3.4, thick=.55)
    b.ivy((-3.6, .1, -6.2), 1.6, 1.3, thick=.7)
    for x, z, s_ in ((-2.2, 2.7, .6), (2.3, 2.4, .5), (-5.0, -5.5, .7), (5.2, -.9, .8), (-1.6, -2.4, .5), (6.6, 2.2, .5), (-6.3, 4.4, .7), (2.8, 6.6, .45), (-6.4, -5.2, .55)):
        b.boulder((x, .10 if abs(x) < 5.6 else -.05, z), (s_ * 1.2, s_ * .8, s_), b.pick(MARBLE), faces=9, detail=1)
    return b


# ---- the grove --------------------------------------------------------------------------
def candle(b, at, h, r=.04, *, wax="#c2b490"):
    """A lit candle that has wept down its side."""
    x, y, z = at
    b.lathe([(r * 1.9, 0), (r * 1.3, h * .12), (r * 1.05, h * .5), (r, h * .97), (r * .5, h)], M.bone(wax), center=at, sides=7, dent=(r * .2, r * 2), dirt=.4)
    b.lathe([(.004, 0), (r * .52, r * .8), (r * .36, r * 1.8), (.003, r * 3.4)], M.plain("#f4b04a"), center=(x, y + h, z), sides=6, dirt=0, ao=0)
    b.ball((x, y + h - r * .3, z), (r * .95, r * .5, r * .95), GLOW, sides=6, rows=4)


def menhir(b, at, h, w, *, yaw=0, lean=(0, 0), color=None):
    """A standing stone, older than the trees. Returns nothing; carve it with ``carving``."""
    seed = b.rng.random() * 9
    with b.at(at, (lean[0], yaw, lean[1])):
        b.body([(-.35, w * .50, w * .30), (.10, w * .52, w * .31), (h * .32, w * .50, w * .28), (h * .62, w * .44, w * .25, b.vary(.05), 0), (h * .88, w * .38, w * .21, b.vary(.07), 0), (h, w * .26, w * .15, b.vary(.09), 0)],
               b.pick(color or [M.stone(c) for c in ("#7b776a", "#6d6a5f", "#868172")]), sides=16, square=2.9, crease=28, dent=(.07, .40), dirt=1.9,
               shape=lambda a, t: 1 + .09 * sin(3 * a + seed) + .05 * sin(7 * a + 5 * t + seed), lift=lambda a, t: h * .06 * sin(a + seed) if t > .8 else 0)


def carving(b, face, z, lines, r=.034, glow="#86b87c"):
    """Grooves cut into the side of a stone that faces the player. lines: [[(x, y), ...], ...]; z: a place in front of the stone.
    A thread of light lies at the bottom of the longest."""
    longest = max(lines, key=len)
    for line in lines:
        if len(line) < 9:       # straight strokes follow the bulge of the stone too
            line = [tuple(Vector(p).lerp(Vector(q), t)) for p, q in zip(line, line[1:]) for t in (0, .25, .5, .75)] + [line[-1]]
        pts = [face(x, y, z)[0] for x, y in line]
        if all(p is not None for p in pts) and max(p.z for p in pts) - min(p.z for p in pts) < .6:
            b.tube([p + Vector((0, 0, .002)) for p in pts], r, M.plain("#211e18"), sides=4, per=1, ao=.3, dirt=0)
            if line is longest:
                b.tube([p + Vector((0, 0, .002 + r * .55)) for p in pts], r * .5, M.glass(glow), sides=3, per=1)


def spiral(x, y, size, turns_=2.2, spin=1):
    return [(x + spin * size * t * cos(t * turns_ * 2 * pi), y + size * t * sin(t * turns_ * 2 * pi)) for t in np.linspace(.08, 1, 17)]


def mushroom(b, at, s, color="#7d4433"):
    with b.at(at, (b.vary(9), 0, b.vary(9)), s):
        b.lathe([(.20, -.1), (.16, .25), (.13, .62)], M.bone("#b3a88c"), sides=6)
        b.lathe([(.12, .52), (.50, .56), (.44, .74), (.26, .90), (.02, .97)], M.clay(color), sides=9, crease=60, dirt=.5)


def charm(b, at, kind, drop=.5):
    """Something on a string: a hoop with feathers, a bone, or a twist of cloth."""
    x, y, z = at
    b.tube([(x, y, z), (x + b.vary(.02), y - drop, z)], .010, ROPE, sides=3, per=1)
    y -= drop
    if kind == "hoop":
        b.ring((x, y - .17, z), .17, .018, M.wood("#5e4a35"), rot=(90, b.vary(30), 0), sides=11, tube=4)
        for a in (.5, 2.6, 4.7):
            b.beam((x + .17 * sin(a), y - .17 + .17 * cos(a), z), (x - .17 * sin(a + .5), y - .17 - .17 * cos(a + .5), z), ROPE, size=(.010, .010), bow=0)
        for q, ln in ((-.09, .30), (.02, .40), (.11, .27)):
            b.plate([(-.035, 0), (.035, 0), (.045, -ln * .6), (0, -ln), (-.045, -ln * .6)], .008, M.cloth(b.rng.choice(("#8d8571", "#5a5146", "#9c927b"))), at=(x + q, y - .33, z), rot=(b.vary(14), b.vary(40), b.vary(12)), bevel=0)
    elif kind == "bone":
        b.tube([(x - .03, y, z), (x, y - .14, z), (x + .03, y - .30, z)], [.036, .020, .036], BONE, sides=5, per=2)
    else:
        b.sheet(lambda u, v: (x + (u - .5) * .12 * (1 - .4 * v) + .05 * sin(5 * v), y - v * .52, z + .04 * sin(4 * v + 6 * u)), 2, 5, .008, M.cloth(kind))


def old_tree(b, foot, points, boughs, leaf, *, bark="#5b4d3e", size=.80, per=4, spray="oak", roots=6, r=.40):
    """A gnarled tree. points: where its trunk bends, from ``foot``; boughs: [(way, length, share of the trunk's height)]."""
    foot = Vector(foot)
    path = [foot + Vector((0, -.2, 0))] + [foot + Vector(p) for p in points]
    n = len(path) - 1
    b.trunk([(tuple(p), r * (1 - .52 * i / n)) for i, p in enumerate(path)], bark, roots=roots, flare=1.8, sides=11, cut=M.wood("#4a3c2d"))
    tips = []
    for way, length, share in boughs:
        i = min(int(share * n), n - 1)
        at = path[i].lerp(path[i + 1], share * n - i)
        tips += b.bough(at, way, length, r * .34, bark, depth=1, forks=3, bend=.55, rise=.05, sides=6)
    if leaf:
        b.leaves(tips, spray, size, leaf[0], per=per, colors=leaf, spread=.34, deep=.45)
    return tips


@model("buildings/poi_druid_grove.glb", ao_reach=1.0)
def druid_grove():
    b = Build(31)
    top = lambda x, z: (Vector((x, 0, z)), Vector((0, 1, 0)))
    sod(b, top, (0, .1), 3.5, "#444a28", thick=.10, n=30)
    # The ring.
    stones = []
    for k, (h, w, lean) in enumerate(((2.85, .95, (6, -5)), (2.35, 1.0, (-4, 11)), (1.9, .9, (8, 15)), (2.2, .85, (10, -9)), (1.45, 1.0, (-9, 7)), (1.75, .85, (8, -16)), (2.3, .95, (-3, -10)), (2.6, .9, (5, 8)))):
        a = pi + 2 * pi * (k + .02) / 8 + b.vary(.08)
        x, z = 2.75 * sin(a), 2.60 * cos(a) + .1
        menhir(b, (x, 0, z), h, w * 1.12, yaw=(sin(a) * 28 if cos(a) < 0 else -sin(a) * 28) + b.vary(8), lean=lean)
        stones.append((x, z, h))
    face = surface(b, face=True)
    for k, (x, z, h) in enumerate(stones):
        y = h * .62
        carving(b, face, z + 1.1, [spiral(x, y, .25, spin=(-1) ** k), [(x - .22, y - .42), (x, y - .52), (x + .22, y - .42)], [(x - .18, y - .58), (x, y - .68), (x + .18, y - .58)]] if k % 2 == 0 else
                [[(x - .16, y + .28), (x - .16, y - .40)], [(x + .02, y + .32), (x + .02, y - .44)], [(x - .16, y + .1), (x + .20, y + .3)], [(x - .16, y - .22), (x + .22, y - .02)], spiral(x + .02, y - .62, .14, 1.4)])

    # Four old trees, leaning away from it.
    greens = ["#66713a", "#787a42", "#566431", "#837e4a"]
    old_tree(b, (-3.15, 0, -3.1), [(.14, .8, .05), (-.16, 1.8, .10), (.18, 2.9, .0), (-.05, 3.8, .05)], [((-1, .5, .3), 1.05, .58), ((.9, .45, .5), 1.55, .72), ((-.3, .8, -1), 1.0, .84), ((.5, .9, .3), 1.4, 1), ((-.6, .9, .5), 1.1, .95)], greens, size=.88, per=5)
    old_tree(b, (3.0, 0, -3.0), [(-.18, .8, .0), (.15, 1.7, .08), (-.12, 2.6, .10), (.12, 3.5, .0)], [((.7, .7, .5), .8, .58), ((-.9, .5, .4), 1.55, .74), ((.2, .7, -1), 1.0, .86), ((-.4, .9, .2), 1.4, 1), ((.6, .9, .4), 1.05, .95)], greens[::-1], size=.88, per=5)
    old_tree(b, (3.35, 0, 2.9), [(.12, .6, .05), (-.08, 1.2, .0), (.15, 1.85, .05)], [((.7, .6, .4), .75, .70), ((.2, .9, -.7), .85, .95), ((-.4, 1, .5), .8, 1)], greens, size=.62, per=4, r=.36)
    dead = old_tree(b, (-3.3, 0, 2.95), [(-.10, .7, .0), (.12, 1.5, .0), (-.04, 2.3, -.05)], [((1, .55, -.35), 1.75, .92), ((-.7, .9, .2), 1.1, 1), ((.2, .9, -.9), 1.1, .8)], None, bark="#75695a", r=.38)
    for i, p in enumerate(sorted(dead, key=lambda q: -q.x)[:6]):
        charm(b, p, ("hoop", "bone", "#7a3f33", "hoop", "#6c6f4c", "bone")[i], .22 + .1 * (i % 3))
    # Cords from stone to stone, hung with bones and rags.
    for (x0, z0, h0), (x1, z1, h1) in ((stones[7], stones[0]), (stones[0], stones[1])):
        p, q = Vector((x0, h0 * .90, z0 + .22)), Vector((x1, h1 * .90, z1 + .22))
        line = [p.lerp(q, t) - Vector((0, .42 * sin(pi * t), 0)) for t in np.linspace(0, 1, 9)]
        b.tube(line, .022, ROPE, sides=4, per=1)
        for i, kind in zip((2, 3, 4, 5, 6), ("bone", "#7a3f33", "hoop", "bone", "#84795f")):
            charm(b, line[i], kind, .10)

    # The altar, and what was brought to it today.
    for x in (-.62, .60):
        b.boulder((x, -.05, .1), (.60, .72, .95), b.pick(STONE), faces=8, dirt=1.7)
    b.slab((0, .50, .1), (2.35, .28, 1.30), b.pick(STONE), rot=(1.5, 4, -1.5))
    y = .79
    with b.at((.02, y + .10, -.12), (-10, 0, 0), .37):        # a stag's skull, antlers and all
        b.limb([((0, .55, -.55), (.40, .34)), ((0, .58, -.10), (.44, .36)), ((0, .38, .45), (.27, .24)), ((0, .16, 1.05), (.17, .15)), ((0, .08, 1.25), (.10, .08))], BONE, sides=10, front=(0, 1, 0), dent=(.03, .3))
        for q in (-1, 1):
            b.ball((q * .36, .55, .16), (.13, .15, .17), M.plain("#15100b"), sides=7, rows=5, dirt=0)
            horn = M.bone("#66543c")
            b.tube([(q * .26, .85, -.30), (q * .85, 1.75, -.75), (q * 1.55, 2.7, -.70), (q * 1.45, 3.75, -.35)], [.13, .11, .09, .02], horn, sides=6, per=3)
            for root, tip in (((.55, 1.30, -.55), (.75, 1.75, .35)), ((1.20, 2.25, -.74), (1.05, 3.05, .05)), ((1.52, 2.85, -.66), (2.25, 3.55, -.45))):
                b.tube([(q * root[0], root[1], root[2]), (q * (root[0] + tip[0]) / 2 * 1.02, (root[1] + tip[1]) / 2 - .06, (root[2] + tip[2]) / 2), (q * tip[0], tip[1], tip[2])], [.085, .065, .012], horn, sides=5, per=2)
    b.lathe([(.08, 0), (.17, .07), (.20, .14), (.17, .135), (.05, .08)], M.wood("#5b4632"), center=(-.62, y + .01, .34), sides=10)
    for _ in range(7):
        b.ball((-.62 + b.vary(.10), y + .13, .34 + b.vary(.10)), .042, M.clay("#7c3a2c"), sides=6, rows=4)
    for x, z, h in ((.52, .42, .24), (.70, .20, .34), (.86, .40, .16), (-.90, .02, .28)):
        candle(b, (x, y, z), h, .045)
    for x in (.12, .30, .22):
        b.card("daisy" if x < .25 else "bluebell", (x, y + .02, .52), (.4 + b.vary(.3), .25, .5), .36, .42, "#9a9682", face=(0, 1, .3), sway=.1)

    for k in range(15):         # a fairy ring
        a = 2 * pi * k / 15 + b.vary(.1)
        mushroom(b, (1.72 * sin(a), .06, .15 + 1.55 * cos(a)), b.rng.uniform(.16, .32), b.rng.choice(("#6b3d2c", "#74503a", "#8b7a5c")))
    for x, z, s_ in ((-2.9, 1.7, .8), (3.0, 1.5, .8), (-1.2, -3.3, .8), (1.4, -3.4, .75), (-4.0, 1.0, .7), (4.0, .4, .7), (-2.3, 3.6, .6), (2.4, 3.8, .55), (-4.1, -1.2, .7), (4.0, -1.4, .7)):
        fern(b, (x, 0, z), s_)
    for _ in range(46):
        a, q = b.rng.random() * 2 * pi, b.rng.uniform(1.9, 3.9)
        b.tuft((q * sin(a), .02, q * cos(a)), b.rng.uniform(.25, .45), b.rng.choice(("#66733a", "#5a6a34", "#77783f")), spray=b.rng.choice(("moss", "grass", "bluebell", "moss")), n=2, wide=1.4)
    return b


# ---- the shrine -------------------------------------------------------------------------
def ribbon(b, at, length, color, *, wide=.10, blow=.12):
    x, y, z = at
    seed = b.rng.random() * 6
    b.sheet(lambda u, v: (x + (u - .5) * wide + .05 * sin(4 * v + seed) * v, y - v * length * (1 - .12 * (u - .5)), z + blow * v * sin(3 * v + seed) + .02 * sin(8 * v)), 2, 6, .008, M.cloth(color), dirt=1.2)


@model("buildings/poi_shrine.glb", lamp_reach=.45)
def shrine():
    b = Build(6)
    stone = STONE[:4]
    flag(b, (0, .12, .30), (2.05, 1.95), stone, thick=.4, chip=.10)
    b.courses(b.rect(1.42, 1.10, (0, -.18)), -.1, .92, stone, course=.25, length=.44, proud=.05)
    b.box((0, .98, -.12), (1.66, .16, 1.34), b.pick(stone), bevel=.03, cuts=3, dent=(.03, .3), crease=35)
    # The niche: three slabs on edge and a gabled roof of thin stones.
    for q in (-1, 1):
        b.box((q * .60, 1.52, -.16), (.22, .98, .92), b.pick(stone), rot=(0, q * 3, b.vary(1.5)), bevel=.03, cuts=2, dent=(.03, .3), crease=35)
    b.box((0, 1.55, -.52), (1.1, 1.05, .16), M.stone("#4b473e"), bevel=0, cuts=1, dent=(.02, .3))
    b.plate([(-.80, 2.02), (.80, 2.02), (.05, 2.72), (-.05, 2.72)], .16, b.pick(stone), at=(0, 0, .22), bevel=.02, cuts=2, dent=(.02, .3), crease=35)
    b.plate([(-.74, 2.02), (.74, 2.02), (0, 2.68)], .12, b.pick(stone), at=(0, 0, -.52), bevel=.01)
    slates = [M.slate(c) for c in ("#5b5b56", "#4d4e4c", "#676459", "#55524a")]
    b.slope((-1.02, 1.93, -.70), (-1.02, 1.93, .42), (0, 2.80, .40), (0, 2.80, -.68), slates, kind="slate", size=(.27, .42), thick=.035, sag=.03, missing=.05)
    b.slope((1.02, 1.93, .42), (1.02, 1.93, -.70), (0, 2.80, -.68), (0, 2.80, .40), slates, kind="slate", size=(.27, .42), thick=.035, sag=.03, missing=.02)
    b.ridge((0, 2.83, .45), (0, 2.83, -.72), [M.stone("#77725f")], kind="slate", size=.15, sag=.02)
    b.beam((0, 2.78, .36), (0, 3.18, .36), IRON, size=(.05, .05), bow=0)       # a small iron sun
    b.ring((0, 3.10, .36), .12, .018, IRON, rot=(90, 0, 0), sides=11, tube=4)
    for k in range(4):
        a = pi * k / 4 + .2
        b.beam((-.19 * cos(a), 3.10 - .19 * sin(a), .36), (.19 * cos(a), 3.10 + .19 * sin(a), .36), IRON, size=(.022, .022), bow=0)
    # The saint, worn smooth by hands.
    pale = M.stone("#b3aa94")
    with b.at((0, 1.05, .13), (0, 4, -2), .94):
        b.body([(0, .23, .19), (.10, .21, .17), (.36, .17, .13), (.55, .19, .13), (.66, .15, .11), (.70, .07, .07)], pale, sides=16, shape=lambda a, t: 1 + .07 * sin(6 * a) * (1 - t), dent=(.012, .12), crease=50)
        b.ball((0, .80, .02), (.095, .12, .105), pale, sides=10, rows=7, dent=(.01, .08))
        b.ball((0, .82, -.03), (.125, .15, .115), tint(pale, .82), sides=10, rows=6)
        for q in (-1, 1):
            b.limb([((q * .11, .63, .0), .04), ((q * .165, .57, .02), .065), ((q * .175, .43, .08), .06), ((q * .10, .43, .16), .05), ((q * .02, .49, .19), .035)], pale, sides=7, crease=60)
        b.ring((0, .84, -.10), .19, .014, BRASS, rot=(90, 0, 0), sides=14, tube=4, dirt=.6)
    # Candles, coins, dried flowers; ribbons for the ones people pray for.
    for x, y, z, h in ((-.40, 1.06, .34, .22), (-.29, 1.06, .44, .12), (.36, 1.06, .38, .28), (.47, 1.06, .26, .16), (.27, 1.06, .48, .10), (-.62, .12, .92, .26), (-.76, .12, .80, .16), (.70, .12, .88, .20)):
        candle(b, (x, y, z), h, .042)
    b.lathe([(.10, 0), (.21, .05), (.24, .11), (.20, .10), (.06, .05)], b.pick(CLAY), center=(.12, .12, .98), sides=11)
    for _ in range(16):
        a, q = b.rng.random() * 6.3, b.rng.random() ** .5 * (.18 if b.rng.random() < .6 else .42)
        b.lathe([(.034, 0), (.034, .012)], b.pick(GOLD), center=(.12 + q * sin(a), .20 if q < .19 else .135, .98 + q * cos(a)), rot=(b.vary(20), 0, b.vary(20)), sides=6, dirt=.3)
    for x, z, up, kind in ((-.25, .92, (-.5, .25, .6), "poppy"), (-.18, .86, (.2, .3, .8), "daisy"), (.50, 1.06, (.6, .3, .4), "wheat"), (-.05, .52, (-.3, .6, .5), "hay")):
        b.card(kind, (x, .14 if z > .6 else 1.06, z), up, .34, .46, "#8d8468", face=(0, 1, .4), sway=.1)
    b.beam((-1.02, -.2, .02), (-1.12, 2.25, .10), OLD_TIMBER, size=(.09, .09), bow=.02)
    b.beam((-1.40, 1.98, .10), (-.78, 2.04, .10), OLD_TIMBER, size=(.06, .06))
    for x, y, ln, c in ((-1.34, 1.98, .85, "#7b3a32"), (-1.20, 2.0, .60, "#8f8258"), (-1.02, 2.0, 1.05, "#4f5f6c"), (-.88, 2.03, .55, "#8a6a4a"), (-1.27, 1.98, .45, "#6a6f4b")):
        ribbon(b, (x, y, .17), ln, c)
    for x, z, ln, c in ((.98, .40, .62, "#7b3a32"), (.90, .44, .42, "#83775a"), (1.0, .10, .75, "#5a6266")):
        ribbon(b, (x, 1.93, z), ln, c, wide=.08, blow=.06)
    b.ivy((.52, .1, .40), .40, .75, thick=1.1, color="#47532b")
    b.ivy((.74, .1, -.2), .8, 1.6, yaw=90, thick=.9, color="#47532b")
    b.tufts([(-1.1, 1.1), (-1.2, -.8), (1.2, -.8), (1.15, 1.1)], 22, .32)
    for x, z, s_ in ((-1.05, .75, .30), (1.12, .60, .34), (.95, 1.10, .20), (-1.15, -.6, .35)):
        b.boulder((x, -.03, z), s_, b.pick(stone), faces=8, detail=0)
    return b


# ---- the well ---------------------------------------------------------------------------
DEEP = "#1f5a54"


@model("buildings/poi_mysterious_well.glb")
def mysterious_well():
    b = Build(14)
    stone = [M.stone(c) for c in ("#6f6c60", "#625f55", "#7b7769", "#585750")]
    R, H = 1.02, .92

    def lit(p, c):          # the light comes up from below
        inside = smoothstep(R + .02, R - .16, (p[0] ** 2 + p[2] ** 2) ** .5)
        return mix(c, DEEP, inside * smoothstep(H + .25, .30, p[1]) * .9)
    b.courses(b.circle(R, 18), -.25, H, stone, course=.29, length=.48, depth=.12, proud=.06, core=None)
    b.body([(-.2, R - .06, R - .06), (H, R - .06, R - .06)], M.earth("#4a463b"), sides=20, cap=(False, False), dirt=.6)
    b.body([(.1 + q * (H - .1) / 4, R - .17, R - .17) for q in range(5)], M.stone("#5b5f55"), sides=20, cap=(False, False), paint=lit, dirt=.4)
    b.lathe([(R - .06, H - .05), (R + .06, H + .10), (R - .16, H + .12)], M.earth("#4a463b"), sides=20, cap=(False, False))
    b.body([(.26, R - .16, R - .16), (.34, R - .16, R - .16), (.345, R * .55, R * .55), (.35, R * .25, R * .25)], M.plain("#0f2b2b"), sides=20, dirt=0, ao=.5,
           paint=lambda p, c: mix("#2c7a70", c, smoothstep(.02, .55, (p[0] ** 2 + p[2] ** 2) ** .5)))
    b.ball((0, .16, 0), (.09, .04, .09), M.glass("#4fb8a6"), sides=6, rows=4)       # what shines up from the deep
    # A rim of big worn blocks, cut with signs nobody reads any more.
    n = 9
    for k in range(n):
        a0, a1 = 2 * pi * (k + .03) / n, 2 * pi * (k + .97) / n
        rise = b.vary(.025)
        ring = [(q, a, y) for y in (H - .02, H + .20 + rise) for q, a in [(R + .13, a0 + (a1 - a0) * t) for t in (0, .33, .67, 1)] + [(R - .20, a1 - (a1 - a0) * t) for t in (0, .33, .67, 1)]]
        v = [(q * sin(a), y, q * cos(a)) for q, a, y in ring]
        b.solid(v, [tuple(range(8)), tuple(range(8, 16))] + [(i, (i + 1) % 8, 8 + (i + 1) % 8, 8 + i) for i in range(8)], b.pick(stone), bevel=.035, dent=(.02, .25), crease=35, paint=lit)
        mid = (a0 + a1) / 2
        with b.at((R * .965 * sin(mid), H + .205 + rise, R * .965 * cos(mid)), (0, mid * 180 / pi, 0)):      # runes on its top
            for x0, z0, x1, z1 in (((-.06, -.09, -.06, .10), (-.06, -.09, .07, .0)), ((0, -.10, 0, .10), (-.08, .03, .08, -.05)), ((-.07, .09, 0, -.09), (0, -.09, .07, .09), (-.04, .03, .04, .03)))[k % 3]:
                b.beam((x0, -.004, z0), (x1, -.004, z1), M.plain("#3d8f82"), size=(.026, .018), face=(0, 1, 0), bow=0, wear=.003, dirt=0, ao=.2)
    # Windlass and its little roof.
    for q in (-1, 1):
        b.beam((q * 1.06, -.25, -.05), (q * 1.02 + b.vary(.03), 2.16, -.05), OLD_TIMBER, size=(.17, .17), wear=.02)
        b.beam((q * 1.04, 1.78, -.05), (q * .70, 2.10, -.05), OLD_TIMBER, size=(.09, .09))
        b.beam((q * 1.03, 2.08, -.56), (q * 1.03, 2.08, .46), OLD_TIMBER, size=(.12, .11))
        for z in (-1, 1):
            b.beam((q * 1.10, 2.02, -.05 + z * .54), (q * 1.10, 2.62, -.05), TIMBER, size=(.09, .10), face=(1, 0, 0))
    b.log((-1.22, 1.60, -.05), (1.24, 1.62, -.05), .095, "#5e4e3c", sides=8, bow=0)
    b.ring((.18, 1.61, -.05), .115, .028, ROPE, rot=(0, 0, 90), sides=10, tube=5, height=.40)
    b.beam((1.27, 1.62, -.05), (1.29, 1.20, .16), IRON, size=(.045, .045), bow=0)
    b.beam((1.28, 1.20, .16), (1.50, 1.21, .17), OLD_TIMBER, size=(.06, .06), bow=0)
    b.tube([(.10, 1.52, .05), (.12, 1.3, .06), (.14, 1.16, .07)], .022, ROPE, sides=5, per=1)
    b.barrel((.14, .82, .07), .16, .30, open_top=M.plain("#2c5f58"))
    b.ring((.14, 1.12, .07), .15, .010, IRON, rot=(90, 20, 0), sides=10, tube=4)
    b.slope((-1.34, 1.98, .56), (1.34, 1.98, .56), (1.34, 2.66, -.05), (-1.34, 2.66, -.05), SHINGLE, size=(.22, .36), sag=.09, missing=.10, slip=.05)
    b.slope((1.34, 1.98, -.66), (-1.34, 1.98, -.66), (-1.34, 2.66, -.05), (1.34, 2.66, -.05), SHINGLE, size=(.22, .36), sag=.09, missing=.04)
    b.ridge((-1.38, 2.69, -.05), (1.38, 2.69, -.05), SHINGLE, size=.13, sag=.09)
    b.ivy((-.55, 0, .98), .9, .95, yaw=-28, thick=1.0, color="#47532b")
    b.ivy((-1.15, 0, .05), .35, 1.9, thick=1.2, color="#47532b")
    for x, z, s_ in ((1.25, .75, .40), (-1.30, .70, .34), (.60, 1.32, .24), (-1.20, -.85, .45), (1.25, -.8, .35)):
        b.boulder((x, -.03, z), s_, b.pick(stone), faces=8, detail=0, dirt=1.6)
    for x, z, s_ in ((1.05, 1.0, .5), (-1.2, .9, .5), (1.3, -.2, .5)):
        fern(b, (x, 0, z), s_, n=6)
    for a in np.linspace(0, 2 * pi, 22):
        b.tuft((1.22 * sin(a) + b.vary(.08), 0, 1.22 * cos(a) + b.vary(.08)), .30, b.rng.choice(("#66733a", "#5a6a34")), spray=b.rng.choice(("moss", "grass")), n=2)
    return b


# ---- the cache --------------------------------------------------------------------------
@model("buildings/poi_treasure_cache.glb")
def treasure_cache():
    b = Build(8)
    wood = [M.wood(c) for c in ("#5c4029", "#4d3523", "#694a30")]
    apron(b, (1.35, 1.25), -.25, "#3f3324", lift=.03, dark=.62, rim="#4e402e")
    # Earth thrown up round the hole.
    for x, z, r, h, n, squash in ((-1.0, -.62, .74, .66, 4, 1), (.35, -1.02, .80, .42, 2, .6), (1.12, -.12, .44, .34, 2, 1.2), (-.92, .42, .46, .26, 3, 1), (.86, .52, .40, .20, 2, .8), (.05, .60, .50, .12, 2, .5)):
        heap(b, (x, 0, z), r, h, b.rng.choice(("#5a4933", "#54442f")), stones=[STONE], count=n, size=.15, squash=squash)
    W, D, H = 1.46, .94, .66
    with b.at((.06, -.27, -.14), (-11, -14, 8)):
        b.box((0, H / 2 - .08, 0), (W - .06, H - .16, D - .06), M.wood("#1c130c"), bevel=0)
        for yaw, w, out in ((0, W, D / 2), (180, W, D / 2), (90, D, W / 2), (270, D, W / 2)):
            with b.at(rot=(0, yaw, 0)), b.at((0, 0, out - .05)):
                b.planks(w, H, wood, board=.20, thick=.05, across=True, back=False, uneven=.008)
                b.box((0, H - .02, .06), (w + .05, .07, .035), IRON, bevel=.008, cuts=1, dent=(.008, .15))
                b.box((0, .05, .06), (w + .05, .07, .035), IRON, bevel=.008)
                for x in (-1, 1):
                    b.box((x * (w / 2 - .03), H / 2, .062), (.10, H + .03, .035), IRON, bevel=.008)
                    for y in (.34, .52):
                        b.ball((x * (w / 2 - .03), y, .082), .018, IRON, sides=5, rows=3)
        gold_top(b, W - .14, D - .14, H)
        b.box((0, H - .14, D / 2 + .055), (.22, .24, .05), BRASS, bevel=.012)
        b.box((0, H - .15, D / 2 + .085), (.045, .09, .012), BLACK, bevel=0, dirt=0)
        # The lid, thrown back on its hinges.
        with b.at((0, H + .01, -D / 2 + .02), (-52, 0, 0)), b.at((0, 0, D / 2 - .02)):
            n = 5
            arc = [(D / 2 * cos(pi * k / n), .34 * sin(pi * k / n)) for k in range(n + 1)]
            for (z0, y0), (z1, y1) in zip(arc, arc[1:]):
                b.beam((-W / 2, (y0 + y1) / 2, (z0 + z1) / 2), (W / 2, (y0 + y1) / 2 + b.vary(.008), (z0 + z1) / 2), wood, size=(.05, ((z1 - z0) ** 2 + (y1 - y0) ** 2) ** .5 + .02), face=(0, y1 - y0, z1 - z0), bow=0, wear=.006)
            for x in (-W / 2 + .05, 0, W / 2 - .05):
                b.tube([(x, y * 1.10, z * 1.06) for z, y in arc], .026, IRON, sides=4, per=1, crease=30)
            for x in (-W / 2 + .02, W / 2 - .02):
                b.plate([(z, y) for z, y in arc], .04, b.pick(wood), at=(x, 0, 0), rot=(0, -90, 0), bevel=0)
    # Its owner never let go of it.
    bone = BONE
    b.tube([(-.98, .02, .98), (-.72, .10, .74), (-.52, .30, .50)], [.045, .032, .042], bone, sides=5)
    b.tube([(-.90, .02, 1.04), (-.66, .06, .80), (-.47, .27, .55)], [.035, .025, .034], bone, sides=5)
    b.ball((-.46, .34, .46), (.075, .04, .075), bone, sides=7, rows=4)
    for k, (dx, dz) in enumerate(((-.10, -.12), (-.02, -.17), (.06, -.16), (.13, -.11), (.13, .0))):
        b.tube([(-.46 + dx * .4, .36, .46 + dz * .4), (-.46 + dx, .44 - .02 * (k == 4), .46 + dz), (-.46 + dx * 1.45, .36, .46 + dz * 1.55)], [.022, .018, .012], bone, sides=4, per=2)
    skull(b, (-1.02, .17, 1.08), .19, rot=(-20, 60, 24))
    # Spade left standing, map left lying.
    b.beam((-1.08, .40, -.55), (-1.20, 1.52, -.72), OLD_TIMBER, size=(.075, .065), bow=.015)
    b.beam((-1.36, 1.52, -.70), (-1.04, 1.54, -.74), OLD_TIMBER, size=(.07, .06), bow=0)
    with b.at((-1.075, .46, -.54), (-8, 8, 6)):
        b.plate([(-.17, .12), (.17, .12), (.17, -.18), (.08, -.36), (0, -.42), (-.08, -.36), (-.17, -.18)], .025, IRON, bevel=.004, dent=(.01, .12))
    with b.at((.78, .045, .98), (0, 24, 0)):
        paper = [M.cloth("#a8976b"), M.cloth("#8d7b53")]
        b.sheet(lambda u, v: ((u - .5) * .74 * (1 - .10 * ragged(v, 5, 3)), .015 + .06 * (abs(u - .5) * 2) ** 3 + .02 * sin(7 * v), (v - .5) * .54 * (1 - .14 * ragged(u, 6, 8))), 7, 5, .010, paper[0], dirt=1.4)
        for a, c in (((-.24, -.12), (-.10, -.04)), ((-.06, -.02), (.06, .06)), ((.10, .04), (.18, -.06))):
            b.beam((a[0], .045, a[1]), (c[0], .045, c[1]), M.cloth("#4a3626"), size=(.022, .012), face=(0, 1, 0), bow=0)
        for q in (-1, 1):
            b.beam((.17, .05, -.12 - q * .05), (.27, .055, -.12 + q * .05), M.cloth("#7e2f25"), size=(.026, .014), face=(0, 1, 0), bow=0)
    for x, z in ((.02, .72), (.22, .82), (-.12, .92), (.44, .62), (.30, 1.05), (.58, .74), (-.30, .74)):
        b.lathe([(.05, 0), (.05, .016)], b.pick(GOLD), center=(x, .06, z), rot=(b.vary(24), 0, b.vary(24)), sides=7, dirt=.15)
    b.tufts([(-1.3, .9), (-.5, 1.35), (1.2, 1.2), (1.35, -.6), (.2, -1.35), (-1.35, -1.0)], 20, .30)
    return b


def gold_top(b, w, d, h):
    """The chest is full to the brim."""
    b.sheet(lambda u, v: ((u - .5) * w, h - .10 + .13 * sin(pi * u) * sin(pi * v) + b.vary(.02), (v - .5) * d), 7, 5, .03, M.metal("#94692a"), dirt=.3, crease=25)
    for _ in range(44):
        u, v = b.rng.random(), b.rng.random()
        b.lathe([(.055, 0), (.055, .018)], b.pick(GOLD, .22), center=((u - .5) * w * .94, h - .07 + .13 * sin(pi * u) * sin(pi * v), (v - .5) * d * .92), rot=(b.vary(40), 0, b.vary(40)), sides=6, dirt=.15)
    b.lathe([(.09, 0), (.09, .02), (.022, .05), (.022, .13), (.08, .18), (.10, .30), (.08, .30), (.06, .20)], GOLD[2], center=(.30, h - .02, .02), rot=(20, 0, -26), sides=9, dirt=.15)
    for x, z, c in ((-.25, .10, "#6b3330"), (.05, -.12, "#2f5c54"), (-.42, -.08, "#3c4c74")):
        b.ball((x, h + .03, z), (.055, .045, .055), M.plain(c), sides=5, rows=3, dirt=.2)
