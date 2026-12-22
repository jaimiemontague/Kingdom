"""Wizard guild: an old leaning tower, shored up and patched, under a crooked slate hat; a stargazer's deck on its stump of a neighbour."""
from math import cos, degrees, pi, sin

import numpy as np

from kit import DARK_STONE, IRON, M, OLD_TIMBER, STONE, TIMBER, Build
from roster import model

TOWER, LEAN = (-.16, -.38), (-1.0, 0, 3.4)          # foot of the tower, and how it leans (degrees: back, turn, left)
SHAFT, DRUM, EAVES = 2.30, 1.06, 3.80               # height of the shaft; radius of the room on top; height of its eaves
STUMP, DECK = (1.24, -.42), 2.36                    # the smaller round tower and the deck on it
PORCH = 1.70                                        # front of the entrance

OLD_STONE = DARK_STONE + [M.stone(c) for c in ("#6a6870", "#77736c", "#625f60")]
HAT = [M.slate(c) for c in ("#494c58", "#40434d", "#54545f", "#4a5056", "#5a5860", "#3b3e46")]
FRAME = [M.stone(c) for c in ("#857f78", "#77737a", "#8f887c")]
INDIGO = [M.wood("#45426a"), M.wood("#4e4a72"), M.wood("#3b385c")]
VIOLET = M.glass("#7a5eea")
RUNE = M.glass("#8f7af2")
CRYSTAL = [M.slate(c) for c in ("#6d6592", "#7c749f", "#5c5680", "#8a82a6")]
OLD_BRASS = [M.metal("#8f7440"), M.metal("#7a6a42"), M.metal("#66705a")]

# Strokes on a unit square, cut with a chisel: straight lines only.
RUNES = [
    [(.2, 0, .2, 1), (.2, .95, .75, .7), (.2, .6, .75, .35)],
    [(.5, 0, .5, 1), (.5, .95, .1, .6), (.5, .95, .9, .6)],
    [(.75, 1, .2, .7), (.2, .7, .8, .35), (.8, .35, .25, 0)],
    [(.1, 0, .75, .65), (.75, .65, .45, 1), (.45, 1, .15, .65), (.15, .65, .8, 0)],
    [(.5, 0, .5, 1), (.15, .30, .85, .70)],
    [(.75, 1, .2, .5), (.2, .5, .75, 0)],
    [(.5, 0, .1, .5), (.1, .5, .5, 1), (.5, 1, .9, .5), (.9, .5, .5, 0)],
]


def rune(b, at, size, which, yaw=0):
    """A carved letter on a wall facing +Z: a dark groove with something still burning in it."""
    with b.at(at, rot=(0, yaw, b.vary(5))), b.at((-size * .35, -size / 2, 0)):
        for wide, z, paint in ((.12, .014, M.stone("#2c2a30")), (.055, .022, RUNE)):
            verts, faces = [], []
            for x0, y0, x1, y1 in RUNES[which % len(RUNES)]:
                px, py, qx, qy = x0 * size * .7, y0 * size, x1 * size * .7, y1 * size
                k = wide * size / ((qx - px) ** 2 + (qy - py) ** 2) ** .5
                ux, uy, n = (qx - px) * k, (qy - py) * k, len(verts)
                verts += [(x, y, d) for d in (-.05, z) for x, y in ((px - ux - uy, py - uy + ux), (px - ux + uy, py - uy - ux), (qx + ux + uy, qy + uy - ux), (qx + ux - uy, qy + uy + ux))]
                faces += [tuple(n + i for i in f) for f in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))]
            b.solid(verts, faces, paint, ao=.4)


def lancet(b, at, width, height, yaw=0):
    """A tall pointed window in a surround of dressed stone, standing off a round wall."""
    w, h, spring = width / 2, height / 2, height / 2 - width * .85
    with b.at(at, rot=(0, yaw, 0)):
        def edge(out):      # one side of the point, from the springing up
            return [((w + out) * cos(t) ** .8, spring + (h - spring + out * 1.3) * sin(t) ** .9) for t in (0, .5, 1.0)] + [(0, h + out * 1.3)]
        right = edge(0)
        b.plate([(-w, -h), (w, -h)] + right + [(-x, y) for x, y in right[-2::-1]], .04, VIOLET, at=(0, 0, .01), bevel=0, ao=.3)
        lead = M.metal("#33363a")
        b.box((0, -.02, .035), (.020, height * .94, .02), lead, bevel=0)
        for i in range(1, 5):
            b.box((0, -h + (spring + h) * i / 4 + b.vary(.01), .035), (width, .018, .02), lead, bevel=0)
        out = .115
        for s in (-1, 1):
            y = -h
            for i, part in enumerate((.36, .30, .34)):
                tall = part * (spring + h)
                deep = b.rng.uniform(.17, .20)
                b.box((s * (w + out / 2 + .02 * (i % 2)), y + tall / 2, .02), (out + .04 * (i % 2), tall - .010, deep), b.pick(FRAME), rot=(0, 0, b.vary(1.2)), bevel=.014)
                y += tall
            b.plate([(s * x, y) for x, y in edge(out)] + [(s * x, y) for x, y in right[::-1]], .20, b.pick(FRAME), at=(0, 0, .02), bevel=.012)
        b.box((0, -h - .05, .05), (width + .34, .10, .26), b.pick(FRAME), rot=(6, 0, b.vary(2)), bevel=.02)


def crystal(b, at, way, length, r, color):
    """A six-sided shard growing along ``way``."""
    x, y, z = at
    d = sum(k * k for k in way) ** .5
    on = [(x + k / d * length * t, y + j / d * length * t, z + i / d * length * t) for t in (0, .74, 1) for k, j, i in [way]]
    b.limb([(on[0], r * .80), (on[1], r), (on[2], r * .06)], color, sides=6, shape=lambda a, t: 1 + .14 * sin(2 * a + length * 9), crease=12, dirt=.5, fade=(.60, 1.35))


def shards(b, at, size, count=8):
    """A clump of crystal that has broken out of the ground."""
    x, y, z = at
    for i in range(count):
        a = 2 * pi * i / count + b.vary(.5)
        out = .16 + .75 * (i > 1) * b.rng.uniform(.5, 1)
        ln = size * (1 if i == 0 else b.rng.uniform(.35, .75))
        crystal(b, (x + .16 * size * sin(a) * (i > 0), y - .08, z + .16 * size * cos(a) * (i > 0)), (out * sin(a), 1, out * cos(a)), ln, ln * b.rng.uniform(.11, .16),
                VIOLET if i % 3 == 1 else b.pick(CRYSTAL, .18))
    for i in range(5):          # earth heaved up round it
        a = 2 * pi * i / 5 + b.vary(.3)
        b.boulder((x + .30 * size * sin(a), 0, z + .30 * size * cos(a)), size * b.rng.uniform(.18, .30), [M.rock("#5d5a5c"), M.rock("#4d4b50")], faces=6, detail=0)


def scorch(b, at, reach, dark=.75):
    """Burn everything built so far round a point in the model."""
    for p in b.parts:
        far = np.linalg.norm(p["pos"][p["corners"]] - np.array(at), axis=1)
        p["cols"] = p["cols"] * (1 - dark * np.exp(-(far / reach) ** 2))[:, None]


def tower(b):
    """Everything here is built upright, then leans together."""
    with b.at((TOWER[0], 0, TOWER[1]), rot=LEAN):
        b.courses(b.circle(1.23, 16), -.30, .34, OLD_STONE, course=.32, length=.56, proud=.09)       # plinth
        b.courses(b.circle(1.11, 16), .32, SHAFT - .50, OLD_STONE + STONE[:1], course=.25, length=.46, proud=.055, batter=.055)
        b.courses(b.circle(1.04, 16), SHAFT - .51, SHAFT - .07, STONE[:4], course=.44, length=.62, proud=.015)      # a belt of dressed stone, lettered
        for k, yaw in enumerate((-66, -42, -18, 14, 38)):
            a = yaw * pi / 180
            rune(b, (1.055 * sin(a), SHAFT - .30 + b.vary(.02), 1.055 * cos(a)), .31, k, yaw)
        for k in range(13):         # corbels carry the wider room above
            a = 2 * pi * (k + b.vary(.12)) / 13
            with b.at((0, SHAFT - .04, 0), rot=(0, degrees(a), 0)):
                b.box((0, .02, 1.02), (.17, .22, .26), b.pick(OLD_STONE), rot=(-14, 0, b.vary(4)), bevel=.02)
        b.courses(b.circle(DRUM + .05, 16), SHAFT + .08, SHAFT + .27, STONE[:4] + OLD_STONE[-3:], course=.19, length=.50, proud=.03)
        b.courses(b.circle(DRUM - .02, 16), SHAFT + .26, EAVES + .05, OLD_STONE, course=.24, length=.44, proud=.045)
        for yaw in (4, 58):
            a = yaw * pi / 180
            lancet(b, ((DRUM + .02) * sin(a), SHAFT + .82, (DRUM + .02) * cos(a)), .34, .92, yaw)

        tip = (.62, .12)
        b.cone((0, EAVES - .02, 0), 1.21, 2.02, HAT, flare=.17, lean=tip, size=(.22, .36), missing=.045, slip=.08, tip=.07)
        b.parts.pop()       # the kit's boarding is straight and would show through so bent a roof: this one bends with it
        b.body([(EAVES + 2.0 * v, *(1.17 * (1 - v) + .03 + .17 * max(0, 1 - 3.2 * v) ** 2,) * 2, tip[0] * v * v, tip[1] * v * v) for v in (0, .15, .3, .5, .7, .85, 1)],
               M.wood("#2b221a"), sides=14)
        x, y, z = tip[0], EAVES + 1.96, tip[1]
        with b.at((x, y, z), rot=(4, 0, -27)):
            b.lathe([(.13, -.14), (.105, .02), (.05, .07), (.03, .10)], M.metal("#5f6a62"), sides=9)
            b.tube([(0, 0, 0), (-.03, .26, 0)], .018, IRON, sides=5)
            b.ring((-.03, .24, 0), .075, .014, OLD_BRASS[0], rot=(90, 20, 0), sides=10, tube=4)
        for a, up, tall in ((.62, .60, 3), (-.75, 1.05, 2)):      # boards over the worst holes in the hat
            v = up / 2.02
            with b.at(((1.21 * (1 - v) + .05) * sin(a) + tip[0] * v * v, EAVES + up, (1.21 * (1 - v) + .05) * cos(a) + tip[1] * v * v), rot=(0, degrees(a), 0)), b.at(rot=(-31, 0, 7)):
                for i in range(tall):
                    b.box((b.vary(.03), .15 * i - .2, .045 + .012 * (i % 2)), (.50 + b.vary(.08), .135, .03), b.pick(OLD_TIMBER), rot=(0, 0, b.vary(5)), bevel=.004)


def closet(b):
    """A plank closet hung off the leaning side, and the timbers that hold up both."""
    x0, x1, z0, z1, y0, y1 = -1.80, -1.16, -.66, .12, 2.44, 3.20
    for foot, head in (((-1.74, .86), (-1.62, y0, z1 - .06)), ((-1.84, -.40), (-1.66, y0, z0 + .10))):
        b.beam((foot[0], -.15, foot[1]), head, OLD_TIMBER, size=(.16, .16), bow=.014)
        b.box((foot[0], .0, foot[1]), (.34, .12, .32), b.pick(DARK_STONE), rot=(b.vary(3), b.vary(20), b.vary(3)), bevel=.03)
    b.beam((-1.78, .62, .62), (-1.77, 1.30, -.34), OLD_TIMBER, size=(.10, .08))
    for z in (z0 + .08, z1 - .08):
        b.beam((x0 - .06, y0, z), (x1 + .2, y0, z), OLD_TIMBER, size=(.11, .12))
    with b.at((x0, y0 + .04, (z0 + z1) / 2), rot=(0, -90, 0)):
        b.planks(z1 - z0, .70, OLD_TIMBER, board=.15)
    with b.at(((x0 + x1) / 2, y0 + .04, z1)):
        b.planks(x1 - x0, .76, OLD_TIMBER, board=.15, holes=[(-.18, .30, .02, .62)])
        b.box((-.08, .46, .0), (.20, .32, .02), VIOLET, bevel=0, ao=.3)
        b.box((-.08, .46, .035), (.018, .32, .02), IRON, bevel=0)
        b.beam((-.24, .27, .06), (.08, .28, .06), TIMBER, size=(.05, .06))
    with b.at(((x0 + x1) / 2, y0 + .04, z0), rot=(0, 180, 0)):
        b.planks(x1 - x0, .80, OLD_TIMBER, board=.18)
    b.slope((x0 - .12, y1 - .10, z0 - .12), (x0 - .12, y1 - .08, z1 + .14), (x1 + .06, y1 + .34, z1 + .12), (x1 + .06, y1 + .32, z0 - .12), OLD_TIMBER, kind="plank", size=(.19, 9), sag=.02, missing=0)


def porch(b):
    """A steep little stone entrance built against its foot."""
    half, eave, top, back = .74, 1.40, 2.28, .55
    fall = (top - eave) / half

    def wall(p, q, **kw):
        b.courses([p, q], -.25, kw.pop("high"), OLD_STONE + STONE[:2], closed=False, core=None, course=.23, length=.38, proud=.05, **kw)
    wall((-half, PORCH), (half, PORCH), high=top - .06, holes=[(half - .46, -.3, half + .46, 1.50)], skip=lambda x, y, z: y > top - .20 - abs(x) * fall)
    wall((half, PORCH), (half, back), high=eave - .12)
    wall((-half, back), (-half, PORCH), high=eave - .12)
    b.plate([(-half, -.2), (half, -.2), (half, eave), (0, top - .08), (-half, eave)], .12, M.earth("#5d574e"), at=(0, 0, PORCH - .09), bevel=0)
    for x in (-half, half):
        b.box((x * .93, eave / 2, (PORCH + back) / 2), (.10, eave, PORCH - back), M.earth("#5d574e"), bevel=0)
    b.door((0, .02, PORCH - .02), .82, 1.44, INDIGO, frame=FRAME, arch=.26, step=None, boards=5)
    b.slab((0, -.10, PORCH + .18), (1.25, .20, .38))
    b.slab((.03, .02, PORCH + .13), (1.0, .13, .24))
    rune(b, (0, 1.80, PORCH + .06), .30, 6)
    out, foot = half + .16, eave - .16 * fall
    for s in (-1, 1):
        ends = [(s * out, foot, back), (s * out, foot, PORCH + .13), (0, top, PORCH + .13), (0, top, back - .1)]
        first = len(b.parts)
        b.slope(*(ends if s < 0 else [ends[1], ends[0], ends[3], ends[2]]), HAT, kind="slate", size=(.19, .30), sag=.03, missing=.025, slip=.05, seed=s)
        for p in b.parts[first:]:       # steeper than 45 degrees: the boards' grain runs up
            p["mats"] = [m & 15 for m in p["mats"]]
        b.beam((s * (out + .02), foot - .05, PORCH + .14), (-s * .02, top - .03, PORCH + .15), TIMBER, size=(.12, .06), bow=.01)
    b.ridge((0, top + .01, back), (0, top + .01, PORCH + .16), HAT, kind="slate", size=.12, sag=.03)


def stovepipe(b):
    """Out through the porch roof, round a bad joint, and on up."""
    iron = [M.metal("#6b5a4e"), M.metal("#75655a"), M.metal("#5d5450")]
    path = [(-.40, 1.72, 1.10), (-.38, 2.26, 1.10), (-.70, 2.50, 1.14), (-.72, 3.08, 1.14)]
    for k, (p, q) in enumerate(zip(path, path[1:])):
        way = [j - i for i, j in zip(p, q)]
        far = [i + w * 1.06 for i, w in zip(p, way)]
        b.limb([(p, .098 - .004 * k), (far, .098 - .004 * k)], iron[k], sides=10, dent=(.010, .15), cap_color=M.plain("#0f0d0c"), dirt=1.6)
        b.limb([([i - .02 * w for i, w in zip(p, way)], .118), ([i + .07 * w for i, w in zip(p, way)], .118)], iron[(k + 1) % 3], sides=10, dirt=1.6)
    x, y, z = path[-1]
    for a in (0, 2.1, 4.2):
        b.beam((x + .08 * sin(a), y - .02, z + .08 * cos(a)), (x + .09 * sin(a), y + .13, z + .09 * cos(a)), IRON, size=(.016, .016), bow=0)
    b.lathe([(.19, .11), (.185, .13), (.02, .25)], iron[1], center=(x, y, z), rot=(4, 0, 9), sides=10, dirt=1.6)
    b.tube([(-.72, 2.84, 1.14), (-.70, 2.86, .50)], .014, IRON, sides=4)


def observatory(b):
    """The stump: round tower, plank deck on brackets, and the instruments that live out in the rain."""
    x, z = STUMP
    with b.at((x, 0, z), rot=(0, 0, -1.2)):
        b.courses(b.circle(.92, 13), -.30, .26, OLD_STONE, course=.28, length=.48, proud=.07)
        b.courses(b.circle(.80, 13), .24, DECK - .14, OLD_STONE + STONE[:2], course=.235, length=.40, proud=.05, batter=.02)
        lancet(b, (.10, 1.40, .81), .28, .78, 7)
        reach = .97
        for k in range(9):          # brackets
            a = 2 * pi * k / 9 + .2
            b.beam((.74 * sin(a), DECK - .55, .74 * cos(a)), (reach * .94 * sin(a), DECK - .10, reach * .94 * cos(a)), OLD_TIMBER, size=(.09, .09), bow=0)
            b.beam((.3 * sin(a), DECK - .09, .3 * cos(a)), (reach * sin(a), DECK - .09, reach * cos(a)), OLD_TIMBER, size=(.10, .10), bow=0)
        n = 9
        for i in range(n):          # deck boards, cut roughly round
            u = -reach + (i + .5) * 2 * reach / n
            half = (reach ** 2 - u * u) ** .5 + .03
            b.box((u, DECK + b.vary(.008), b.vary(.02)), (2 * reach / n - .014, .055, 2 * half + b.vary(.05)), b.pick(OLD_TIMBER, .16), rot=(0, b.vary(.8), 0), bevel=.006, grain="z")
        posts = [(reach * .93 * sin(a), reach * .93 * cos(a)) for a in (2 * pi * k / 10 + .15 for k in range(10))]
        for k, (px, pz) in enumerate(posts):
            if px < -.62:           # open where it meets the tower
                continue
            b.beam((px, DECK - .16, pz), (px * 1.03 + b.vary(.03), DECK + .50, pz * 1.03 + b.vary(.03)), OLD_TIMBER, size=(.065, .065))
            qx, qz = posts[(k + 1) % 10]
            if qx < -.62:
                continue
            for y in (.24, .47):
                drop = -.20 if (k, y) == (9, .24) else 0
                b.beam((px, DECK + y, pz), (qx, DECK + y + drop + b.vary(.02), qz), OLD_TIMBER, size=(.055, .045))
        armillary(b, (.10, DECK + .03, -.12), .50)
        telescope(b, (.52, DECK + .03, .52))
        for i, (px, pz) in enumerate(((-.42, .58), (-.36, .52), (-.44, .50))):       # star charts, left out
            with b.at((px, DECK + .06 + .04 * i, pz), rot=(0, 30 + 50 * i, 0)):
                b.limb([((-.20, 0, 0), .035), ((.20, 0, 0), .038)], M.cloth("#a3987d"), sides=7, cap_color=M.cloth("#6b6250"))


def armillary(b, at, r):
    """Rings of the heavens in brass gone green, on an iron-shod post."""
    with b.at(at):
        for k in range(3):
            a = 2 * pi * k / 3 + .5
            b.beam((.30 * sin(a), 0, .30 * cos(a)), (.04 * sin(a), .30, .04 * cos(a)), TIMBER, size=(.07, .07), bow=0)
        b.lathe([(.06, .22), (.075, .28), (.04, .36), (.055, .44)], OLD_BRASS[1], sides=9)
        with b.at((0, .44 + r, 0), rot=(12, 0, -24)):
            for k, (rot, size) in enumerate((((90, 0, 0), 1.0), ((90, 78, 0), .96), ((0, 0, 0), .985), ((28, 0, 6), .90))):
                b.ring((0, 0, 0), r * size, .017, OLD_BRASS[k % 3], rot=rot, height=.062, sides=26, tube=4)
            b.tube([(0, -r * 1.10, 0), (0, r * 1.18, 0)], .016, IRON, sides=5)
            b.ball((0, 0, 0), .105, OLD_BRASS[0], sides=10, rows=7)
            b.ball((r * .62, .04, .12), .045, M.metal("#6a6d70"), sides=7, rows=5)
            b.ball((-r * .35, .10, -r * .42), .036, M.metal("#7a5138"), sides=7, rows=5)


def telescope(b, at):
    with b.at(at):
        for k in range(3):
            a = 2 * pi * k / 3
            b.beam((.20 * sin(a), 0, .20 * cos(a)), (0, .52, 0), TIMBER, size=(.040, .040), bow=0)
        with b.at((0, .56, 0), rot=(38, 32, 0)):        # its +Y looks out over the rail at the sky
            b.lathe([(.040, -.40), (.050, -.36), (.050, -.10), (.066, -.09), (.066, .22), (.080, .23), (.084, .44), (.096, .45), (.096, .50)], OLD_BRASS, sides=10,
                    cap_color=M.plain("#1a1c22"))


def bottle(b, at, r, color, tall=1.0):
    b.lathe([(r * .7, 0), (r, r * .35), (r * .95, r * .95), (r * .32, r * 1.6), (r * .27, r * 2.3 * tall), (r * .38, r * 2.4 * tall)], color, center=at, rot=(b.vary(3), 0, b.vary(3)), sides=9,
            cap_color=M.wood("#7b6242"), dirt=.6)


def books(b, at, count, yaw=0):
    """A pile that somebody meant to take back inside."""
    x, y, z = at
    for i in range(count):
        w, d, h = b.rng.uniform(.30, .40), b.rng.uniform(.22, .29), b.rng.uniform(.055, .095)
        with b.at((x + b.vary(.03), y, z + b.vary(.03)), rot=(0, yaw + b.vary(24), b.vary(2))):
            cover = M.leather(b.rng.choice(("#3e314a", "#4a3028", "#3a4657", "#4b4a35", "#6a5638")))
            b.box((0, h / 2, 0), (w * .94, h * .74, d * .92), M.cloth("#a89c80"), bevel=0)
            for s in (0, 1):
                b.box((0, h * (.07 + .86 * s), .005), (w, h * .14, d), cover, bevel=0)
            b.box((-w / 2, h / 2, .005), (.022, h, d), cover, bevel=0)
        y += h


def by_the_door(b):
    """A trestle of glassware one side, books on a crate the other."""
    with b.at((1.16, 0, 1.32), rot=(0, -8, 0)):
        b.beam((-.38, .60, 0), (.38, .62, 0), OLD_TIMBER, size=(.36, .055), face=(0, 1, 0))
        for x in (-.28, .28):
            for z in (-1, 1):
                b.beam((x, -.1, z * .17), (x, .59, z * .06), OLD_TIMBER, size=(.055, .055), bow=0)
        bottle(b, (-.24, .645, .04), .105, M.glass("#6fae8d"))
        bottle(b, (.02, .65, -.05), .080, M.glass("#b98a4a"), 1.2)
        bottle(b, (.22, .655, .05), .115, M.glass("#8a78d8"), .9)
        books(b, (.02, 0, .30), 2, 20)
    b.crate((-1.05, 0, 1.38), (.46, .36, .40), rot=(0, 14, 0))
    books(b, (-1.05, .37, 1.38), 5, 10)


def standing_stone(b, at, height, yaw=0):
    with b.at(at, rot=(-5, yaw, 6)):
        b.body([(-.25, .20, .13), (.10, .22, .14), (height * .55, .19, .12), (height * .86, .15, .10), (height, .06, .06)], M.rock("#66626a"), sides=9, square=3, dent=(.045, .30), crease=30)
        for i in range(3):
            rune(b, (.0, height * (.24 + .23 * i), .15 - .012 * i), .20, (3, 1, 2)[i])


@model("buildings/wizard_guild.glb", lamp_reach=.42)
def wizard_guild():
    b = Build(77)
    tower(b)
    observatory(b)
    porch(b)
    stovepipe(b)
    closet(b)
    scorch(b, (.16, 3.66, 1.05), .58, .92)          # something went off in the work room
    scorch(b, (-.42, 2.05, 1.05), .30, .65)        # and the stove has never drawn well
    scorch(b, (1.10, 0, 1.15), .42, .55)
    shards(b, (-1.38, 0, .98), .95, 9)
    shards(b, (2.02, 0, .42), .58, 6)
    by_the_door(b)
    standing_stone(b, (1.72, 0, 1.18), .95, -14)
    b.ivy((TOWER[0] - 1.02, .1, TOWER[1] + .55), .9, 1.7, yaw=-62, thick=.6)
    b.tufts([(-1.6, .6), (-1.5, -1.4), (0, -1.9), (1.4, -1.5), (2.2, -.4)], 18, .32)
    b.tufts([(-.8, 1.8), (-1.5, 1.4)], 5, .26)
    b.tufts([(.8, 1.8), (1.9, 1.3)], 5, .26)
    return b
