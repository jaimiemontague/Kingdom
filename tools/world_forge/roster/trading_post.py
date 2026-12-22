"""The trading post: a plank storehouse with a hoist under the prow of its roof, a striped awning and a loaded cart."""
from math import cos, pi, sin

import numpy as np
from mathutils import Matrix, Vector

from kit import DARK_STONE, IRON, M, OLD_TIMBER, ROPE, STONE, TIMBER, Build, mix, ragged, rough, tint
from roster import model

PX, W, FRONT, BACK = -.61, 2.30, 1.34, -1.76        # the storehouse: middle, width, front and back walls
SILL, EAVE, TOP = .34, 2.42, 3.82                   # top of the stone base, of the side walls, of the ridge
GREY = [M.wood(c) for c in ("#625849", "#574e41", "#6c6252", "#4d4439", "#746a5a", "#5f513f")]
BOARDS = [M.wood(c) for c in ("#6a553f", "#5d4a37", "#755f47", "#66563f", "#50402f")]
BLUE, CREAM, OCHRE, MADDER = "#445c69", "#95896d", "#8f7340", "#6e3f30"
FURS = ("#40301f", "#5e452e", "#7d6b52", "#332921", "#6b5e4e")


def roof_y(x):
    """Underside of the roof above a point ``x`` across the storehouse."""
    return EAVE + (TOP - EAVE) * (1 - abs(x - PX) / (W / 2)) - .05


def boarding(b, width, low, top, colors, *, holes=(), board=.21, battens=.5):
    """Upright boards on z = 0 from ``low`` to ``top(x)``, some shorter, split or newer than the rest, with a few battens."""
    n = round(width / board)
    marks = np.cumsum([0] + [b.rng.uniform(.75, 1.25) for _ in range(n)])
    marks = marks / marks[-1] * width - width / 2
    for x0, x1 in zip(marks, marks[1:]):
        spans = [(low - b.rng.random() * .04, None)]
        for h0, y0, h1, y1 in holes:
            if (x0 + x1) / 2 > h0 and (x0 + x1) / 2 < h1:
                spans = [p for s, e in spans for p in ((s, y0), (y1, e)) if p[1] is None or p[1] - p[0] > .05]
        lean, z, paint = b.vary(.008), b.rng.random() * .022, b.pick(colors, .16)
        for s, e in spans:
            t0, t1 = (top(x0), top(x1)) if e is None else (e, e)
            if min(t0, t1) - s < .05:
                continue
            v = [(x0 + .006, s), (x1 - .006, s + b.vary(.02)), (x1 - .006 + lean, t1), (x0 + .006 + lean, t0)]
            b.plate(v, .045, paint, at=(0, 0, z), bevel=0, grain="y")
            if e is None and b.rng.random() < battens:
                b.box((x1, (s + t1) / 2 - .03, .045), (.05, t1 - s - .10, .03), b.pick(colors, .16), bevel=0, grain="y", rot=(0, 0, b.vary(.6)))


def storehouse(b):
    stone, mid, deep = STONE + DARK_STONE[:3], (FRONT + BACK) / 2, FRONT - BACK
    left, right = PX - W / 2, PX + W / 2
    b.courses(b.rect(W + .08, deep + .08, (PX, mid)), -.25, SILL, stone, course=.24, length=.42, proud=.06)
    b.box((PX, 1.3, mid), (W - .16, 2.1, deep - .16), M.wood("#1d1712"), bevel=0)       # dark inside, seen through the cracks
    with b.at((PX, 0, FRONT)):
        boarding(b, W, SILL, lambda x: 1.90, BOARDS, holes=[(-.45, 0, .45, 1.66)])
        boarding(b, W, 1.92, lambda x: roof_y(PX + x), GREY, holes=[(-.36, 2.02, .36, 2.86)], board=.18, battens=.25)
        b.plate([(-W / 2 + .1, 1.9), (W / 2 - .1, 1.9), (W / 2 - .1, 2.36), (0, TOP - .2), (-W / 2 + .1, 2.36)], .03, M.wood("#15110d"), at=(0, 0, -.06), bevel=0)
    with b.at((PX, 0, BACK), rot=(0, 180, 0)):
        boarding(b, W, SILL, lambda x: roof_y(PX + x), GREY, board=.27, battens=0)
    for side in (1, -1):
        with b.at((PX + side * W / 2, 0, mid), rot=(0, 90 * side, 0)):
            boarding(b, deep, SILL, lambda x: EAVE - .06, BOARDS + GREY[:2], board=.25, battens=.3)
            b.beam((-deep / 2, 1.42, .05), (deep / 2, 1.38, .05), GREY, size=(.12, .07))
    f = FRONT + .05
    for x in (left + .05, right - .05):
        b.beam((x, SILL - .05, f - .03), (x + b.vary(.03), EAVE - .06, f - .03), TIMBER, size=(.18, .18))
        b.beam((x, SILL - .05, BACK), (x, EAVE - .06, BACK), TIMBER, size=(.18, .18))
    b.beam((left - .10, 1.88, f + .02), (right + .10, 1.92, f + .02), TIMBER, size=(.19, .17))
    b.beam((left - .02, SILL + .03, f), (PX - .60, SILL + .02, f), TIMBER, size=(.13, .13))
    b.beam((PX + .60, SILL + .03, f), (right + .02, SILL + .02, f), TIMBER, size=(.13, .13))

    # A boardwalk before the door, one board stove in.
    with b.at((PX + .02, .13, FRONT + .42), rot=(-90, 0, 0)):
        b.planks(1.86, .40, GREY, board=.13, thick=.05, across=True, back=False, uneven=.05)
    b.beam((-1.52, .02, FRONT + .40), (.30, .04, FRONT + .40), TIMBER, size=(.16, .10))
    b.door((PX, .14, FRONT + .04), .82, 1.46, [M.wood("#4b4a42"), M.wood("#54503f"), M.wood("#434640")], frame=TIMBER, step=None)
    b.window((-1.43, 1.22, FRONT + .05), .36, .44, frame=TIMBER, panes=(2, 2), shutters=[M.wood("#4a5656"), M.wood("#424c4c")])
    b.lantern((PX + .66, 1.62, FRONT + .24), .20, hang=.04)
    b.beam((PX + .66, 1.85, FRONT + .05), (PX + .66, 1.86, FRONT + .30), IRON, size=(.035, .035))


def roof(b):
    """Two lengths of split boards a side, held down with poles and stones. The ridge runs out over the hoist like a prow."""
    over, back, front, prow = .27, BACK - .18, FRONT + .18, FRONT + .54
    slope = (TOP - EAVE) / (W / 2)
    for s in (1, -1):
        ex, ey = PX + s * (W / 2 + over), EAVE - over * slope
        corner = [(ex, ey, front), (ex, ey, back), (PX, TOP, back), (PX, TOP, prow)]
        if s < 0:
            corner = [corner[1], corner[0], corner[3], corner[2]]
        a, c, d, e = (Vector(p) for p in corner)
        lift = Vector((s * slope, 1, 0)).normalized() * .055
        b.slope(a, c, c + (d - c) * .56, a + (e - a) * .56, GREY, kind="plank", size=(.22, 9), sag=.07, missing=.0, seed=3 + s)
        b.slope(a + (e - a) * .47 + lift, c + (d - c) * .47 + lift, d + lift, e + lift, GREY, kind="plank", size=(.20, 9), sag=.07, missing=.03, seed=7 + s, bed=False)
        for v, lo, hi in ((.27, .02, .97), (.76, .04, .95)):          # weight poles
            p, q = (a + (e - a) * v), (c + (d - c) * v)
            n = Vector((s * slope, 1, 0)).normalized() * (.10 if v < .5 else .13)
            b.log(p + (q - p) * lo + n, p + (q - p) * hi + n + Vector((0, b.rng.random() * .04, 0)), .055, "#655a4a", sides=6, bow=0)
            for t in (.10, .22, .55, .86) if (v < .5) == (s > 0) else (.30, .64, .73):      # flat stones lodged behind them
                at = p + (q - p) * (t + b.vary(.04)) + n * .75 + (e - a).normalized() * b.rng.uniform(.12, .16)
                with b.at(at, rot=(0, b.vary(25), -s * 50)):
                    flat_stone(b, (b.rng.uniform(.18, .27), b.rng.uniform(.07, .12), b.rng.uniform(.22, .36)))
        for z0, z1 in ((front - .03, prow - .04), (back + .03, back + .03)):        # barge boards
            b.beam((ex, ey - .10, z0), (PX + s * .03, TOP - .09, z1), TIMBER, size=(.055, .19), face=(0, 1, 0), bow=.015)
        for i in range(7):
            z = BACK + .15 + i * (FRONT - BACK - .3) / 6
            b.beam((PX + s * (W / 2 - .1), EAVE - .08, z), (ex - s * .06, ey - .15, z), TIMBER, size=(.08, .10))
        for _ in range(3):          # grass has seeded along the eaves
            t = b.rng.random()
            b.tuft(a + (c - a) * t + (e - a) * .10 + Vector((0, .02, 0)), .20, "#6b7038", n=2, spray="moss" if t < .5 else "grass")
    b.ridge((PX, TOP + .08, prow + .02), (PX, TOP + .08, back - .02), GREY[1:4], kind="plank", size=.17, sag=.07)
    # A hide lashed over the leak nobody has mended.
    m = Matrix(((0, -.63, .77), (0, .77, .63), (-1, 0, 0))).to_4x4()
    with b.at((PX + .74, 3.10, .30), matrix=m):
        pelt(b, .74, .92, "#5a4632", hang=.0)


def flat_stone(b, size):
    """A field stone lying flat in its space, its corners knocked about."""
    x, y, z = (v / 2 for v in size)
    ring = [(x * b.rng.uniform(.75, 1.1) * cos(a), z * b.rng.uniform(.75, 1.1) * sin(a)) for a in np.linspace(0, 2 * pi, 8)[:-1]]
    v = [(px * k, h + b.vary(.012), pz * k) for h, k in ((-y, .85), (y * .3, 1.05), (y, .74)) for px, pz in ring]
    n = len(ring)
    b.solid(v, [(n * r + i, n * r + (i + 1) % n, n * r + n + (i + 1) % n, n * r + n + i) for r in (0, 1) for i in range(n)] + [tuple(range(n)), tuple(range(2 * n, 3 * n))],
            b.pick([M.stone(c) for c in ("#6b665b", "#5b5850", "#77705f")]), crease=28)


def pelt(b, width, length, color, hang=.05, hair=0):
    """A dried hide in the XY plane, neck up, legs splayed: hung on a wall or thrown over something."""
    seed = b.rng.random() * 9

    def skin(u, v):
        half = np.interp(v, (0, .10, .20, .34, .70, .84, .93, 1), (.13, .20, .50, .36, .40, .50, .32, .05))
        x = (u - .5) * 2 * half * width * (1 + .12 * rough((v, seed, 0), .2))
        return x, (.5 - v) * length + .05 * length * abs(u - .5) * sin(9 * v), .03 + hang * sin(3 * u + seed) * v + .012 * rough((u, v, seed), .3)
    b.sheet(skin, 6, 10, .024, [M.leather(color), M.leather(tint(color, .60))], colors=lambda u, v: int(abs(u - .5) < .17), dirt=1.3)
    for i in range(hair):           # long hair lying towards the tail
        u, v = b.rng.uniform(.06, .94), .04 + .86 * i / hair
        x, y, z = skin(u, v)
        b.card("grass", (x, y, z + .01), (b.vary(.35) + (u - .5) * .8, -1, .16), .17, .19, tint(mix(color, "#5a2e24", .45), b.rng.uniform(.55, .95)), face=(0, 0, 1), normal=(0, .2, 1), sway=0, reach=0)


def hoist(b):
    """A beam out of the loft, a wheel, and a bale on its way up."""
    y, tip = 3.12, FRONT + .62
    b.beam((PX, y, .8), (PX, y + .02, tip), TIMBER, size=(.15, .17), bow=0)
    b.beam((PX, 2.92, FRONT + .04), (PX, y - .05, FRONT + .36), TIMBER, size=(.09, .10), bow=0)
    wheel = Vector((PX, y - .20, tip - .13))
    for s in (-1, 1):
        b.box((PX + s * .05, y - .15, wheel.z), (.018, .24, .08), IRON, bevel=0)
    b.lathe([(.11, -.03), (.085, 0), (.11, .03)], M.wood("#6b5238"), center=wheel, rot=(0, 0, 90), sides=10)
    x, z = PX + .02, wheel.z + .09
    b.tube([(x, wheel.y + .03, z), (x, 2.72, z)], .018, ROPE, sides=5, per=1)
    b.tube([(PX, wheel.y, wheel.z - .10), (PX + .10, 2.3, FRONT + .20), (PX + .40, 1.95, FRONT + .16)], .016, ROPE, sides=5, per=3)
    with b.at((x, 2.20, z), rot=(4, 24, 5)):
        bale(b, (.46, .36, .36), "#8b7c5e")
        for dx in (-.2, .2):
            b.tube([(dx, .35, 0), (0, .53, 0)], .014, ROPE, sides=4, per=1)

    # Loft doors: one shut, one thrown back against the wall.
    with b.at((PX - .18, 2.03, FRONT + .03)):
        b.planks(.35, .82, BOARDS, board=.12, back=False)
        b.box((0, .62, .06), (.32, .06, .02), IRON, bevel=0)
    with b.at((PX + .37, 2.03, FRONT + .07), rot=(0, -22, -2)), b.at((.18, 0, 0)):
        b.planks(.35, .82, BOARDS, board=.12, back=False)
        for yy in (.18, .62):
            b.box((0, yy, .06), (.33, .07, .025), b.pick(BOARDS), bevel=0)
    b.beam((PX - .46, 2.0, FRONT + .08), (PX + .46, 2.0, FRONT + .08), TIMBER, size=(.09, .14))
    b.sack((PX + .16, 2.04, FRONT - .02), .36, "#8a7c60")
    with b.at((PX - .78, 2.36, FRONT + .05), rot=(0, 0, 4)):        # a hide pegged out to dry
        pelt(b, .62, .62, "#6b563f", hang=.02)


def bale(b, size, color, ropes=2):
    """Goods sewn into sacking and corded, standing on y = 0."""
    x, y, z = size
    b.box((0, y / 2, 0), size, M.cloth(color), bevel=.04, cuts=2, dent=(.020, .20), crease=60, dirt=1.4)
    for i in range(ropes):
        at = x * ((i + .5) / ropes - .5) * 1.1 + b.vary(.02)
        h, d = y + .016, z / 2 + .016
        b.tube([(at, h, 0), (at, h - .02, d - .03), (at, y / 2, d + .012), (at, .01, d - .03)], .014, ROPE, sides=4, per=2)
    b.tube([(-x / 2, y + .010, .02), (0, y + .024, .0), (x / 2, y + .010, -.02)], .014, ROPE, sides=4, per=2)


def rope_coil(b, r=.15, turns=4, thick=.026):
    """A coil lying flat on y = 0, its end trailing."""
    pts = [((r - .012 * k / 9 + b.vary(.008)) * cos(2 * pi * k / 9), thick * (.6 + 1.45 * k / 9), (r - .012 * k / 9 + b.vary(.008)) * sin(2 * pi * k / 9)) for k in range(9 * turns)]
    b.tube(pts + [(r * 1.5, thick, .06), (r * 1.9, -.02, .16)], thick, ROPE, sides=5, per=1)


def eastern_cloth(b, fn, nu=14, nv=16):
    """Faded blue cloth from far away: ochre border, a row of diamonds."""
    def pattern(u, v):
        edge = min(u, 1 - u, v, 1 - v)
        i, j = int(u * nu), int(v * nv)
        if edge < .07:
            return 1
        if i in (2, nu - 3):
            return 2
        return 1 + (i + j) % 2 if (abs(i - (nu - 1) / 2) + abs((j % 6) - 2.5)) < 2.1 else 0
    b.sheet(fn, nu, nv, .012, [M.cloth("#4b6b80"), M.cloth(OCHRE), M.cloth(MADDER)], colors=pattern, dirt=1.2)


def awning(b):
    z0, z1, high, low = .84, -1.38, (.64, 2.07), (1.99, 1.50)
    b.canvas((low[0], low[1], z0), (low[0], low[1], z1), (high[0], high[1], z1), (high[0], high[1], z0), CREAM, stripes=BLUE, sag=.11, scallop=.17, torn=.03, nv=8)
    for z, lean in ((z0 - .07, .03), (z1 + .07, -.04)):
        b.beam((low[0] - .06 + lean, -.25, z), (low[0] - .05, low[1] - .05, z + lean), OLD_TIMBER, size=(.10, .10))
        b.beam((high[0], high[1] - .10, z), (low[0] - .02, low[1] - .07, z), OLD_TIMBER, size=(.06, .08), bow=0)
    b.beam((low[0] - .05, low[1] - .13, z0 + .03), (low[0] - .05, low[1] - .14, z1 - .03), OLD_TIMBER, size=(.08, .08))
    # A square of sailcloth sewn over a tear.
    way = Vector((low[0] - high[0], low[1] - high[1], 0)).normalized()
    m = Matrix(((0, -way.x, -way.y), (0, -way.y, way.x), (-1, 0, 0))).to_4x4()
    with b.at((1.50, 1.635, -.05), matrix=m):
        b.sheet(lambda u, v: ((u - .5) * (.34 + .05 * v), (v - .5) * .36 + .03 * u, .02 + .006 * sin(5 * u + 3 * v)), 3, 3, .012, M.cloth("#6f6049"), dirt=1.5)

    # Under it: goods stacked to the light.
    b.crate((.92, 0, .30), (.52, .44, .50), BOARDS, rot=(0, 5, 0))
    b.crate((.90, .45, .26), (.46, .36, .42), GREY, rot=(0, -9, 0))
    with b.at((.92, .82, .27), rot=(0, 80, 0)):
        for i, color in enumerate((BLUE, OCHRE, "#5d4438")):          # bolts of cloth
            b.lathe([(.062, -.27), (.068, 0), (.060, .27)], M.cloth(color), center=(.0, .065 + .115 * (i == 2), (-.07, .07, 0)[i]), rot=(0, b.vary(5), 90), sides=8)
    b.barrel((1.50, 0, .36), .23, .60)
    b.barrel((1.48, 0, -.20), .23, .60)
    b.sack((1.50, .56, .34), .34, "#8b7d61", rot=(0, 20, 4))
    with b.at((.98, 0, -.45)):
        bale(b, (.60, .42, .46), "#7f7258")


def cart(b):
    """A two-wheeled cart, shafts down on a stone, loaded past sense."""
    with b.at((1.26, 0, 1.27), rot=(0, -15, 0)):
        for z in (.44, -.44):
            b.wheel((0, .41, z), .39, OLD_TIMBER, rot=(0, 0, b.rng.random() * 40))
        b.beam((0, .41, -.50), (0, .41, .53), TIMBER, size=(.09, .09), face=(1, 0, 0), bow=0)
        with b.at((0, .46, 0), rot=(0, 0, -6)):
            with b.at((0, .0, .35), rot=(-90, 0, 0)):
                b.planks(1.26, .70, OLD_TIMBER, board=.14, thick=.04, across=True, back=False)
            for s in (-1, 1):
                b.beam((-.66, -.03, s * .29), (.88, -.05, s * .23), TIMBER, size=(.075, .075))       # sides run on as shafts
                with b.at((-.02, .06, s * .35), rot=(-7 * s, 0, 0)):
                    b.planks(1.22, .22, OLD_TIMBER, board=.11, thick=.03, across=True, back=False, uneven=.05)
                for x in (-.55, .0, .52):
                    b.beam((x, -.02, s * .385), (x + b.vary(.02), .34, s * .43), OLD_TIMBER, size=(.05, .05))
            with b.at((-.62, .05, 0), rot=(0, -90, 0)):
                b.planks(.70, .26, OLD_TIMBER, board=.13, thick=.03, across=True, back=False)

            # The load.
            with b.at((-.33, .05, .0), rot=(0, 90, 2)):
                bale(b, (.62, .40, .46), "#877757")
            b.crate((.22, .05, .10), (.52, .38, .44), BOARDS, rot=(0, -4, 0))
            b.barrel((.52, .27, -.24), .16, .44, rot=(-90, 16, 0))
            with b.at((-.30, .45, -.02), rot=(0, 78, -4)):
                bale(b, (.50, .28, .38), "#766a52")
            for i, (x, z, a) in enumerate(((.22, .10, 80), (.20, .07, 100), (.25, .10, 88))):         # furs in a heap
                with b.at((x, .44 + .055 * i, z), rot=(-90 + b.vary(5), a, 0)):
                    pelt(b, .52, .68, FURS[(0, 4, 1)[i]], hang=.03, hair=(0, 24, 54)[i])

            def thrown(u, v):       # cloth pulled over the bales and hanging down the near side
                x = -.33 + (u - .5) * .44 + .02 * sin(6 * v)
                bend = (0, .06, .46, .55, .70, .80, 1)
                y = np.interp(v, bend, (.72, .775, .775, .73, .52, .46, .20))
                z = np.interp(v, bend, (-.26, -.22, .24, .30, .345, .385, .41)) + .018 * sin(8 * u + 3) * v
                return x, y + .010 * sin(11 * u + 4 * v), z
            eastern_cloth(b, thrown)
            b.tube([(-.05, .08, .42), (-.06, .50, .30), (-.05, .78, .0), (-.04, .46, -.28), (-.05, .06, -.42)], .016, ROPE, sides=5, per=3)
        b.beam((.80, -.06, -.34), (.80, .30, .34), TIMBER, size=(.07, .08))         # crossed sticks hold the shafts off the mud
        b.beam((.84, -.06, .34), (.76, .30, -.34), TIMBER, size=(.07, .08))
        b.box((-.16, .05, .47), (.16, .12, .20), b.pick(TIMBER), rot=(0, 10, 0), bevel=.02)        # chock


def tally(b):
    """The day's account in chalk on a tarred board."""
    with b.at((.24, .84, FRONT + .10), rot=(-3, 0, -3)):
        b.planks(.44, .66, [M.wood("#2b2926"), M.wood("#32302b")], board=.15, thick=.03, back=False, uneven=.01)
        for x, y, w, h in ((0, .67, .52, .05), (0, .0, .50, .05), (-.23, .33, .045, .70), (.23, .33, .045, .70)):
            b.box((x, y, .035), (w, h, .04), b.pick(OLD_TIMBER), rot=(0, 0, b.vary(2)), bevel=0)
        chalk = M.plain("#b8b3a4")
        for row in range(4):
            n = b.rng.choice((3, 5, 4))
            for i in range(n):
                slash = i == 4
                b.box((-.15 + (.10 if slash else .055 * i), .56 - row * .135, .048), (.014, .11 if slash else .085, .006), chalk, rot=(0, 0, 62 if slash else b.vary(9)), bevel=0)
            b.box((.13, .56 - row * .135, .048), (b.rng.uniform(.05, .10), .014, .006), chalk, rot=(0, 0, b.vary(12)), bevel=0)


def crow_vane(b):
    """A crow of black iron on the prow, wings half lifted, looking for weather."""
    black, sheen = M.metal("#232527"), M.metal("#34383b")
    with b.at((PX, TOP + .06, FRONT + .02), rot=(3, 0, -4)):
        b.tube([(0, -.10, 0), (0, .42, 0)], .022, IRON, sides=6, per=1)
        b.ball((0, .10, 0), .05, IRON, sides=7, rows=5)
        with b.at((0, .24, 0), rot=(0, 24, 0)):
            b.box((0, 0, 0), (.74, .026, .026), IRON, bevel=0)
            b.plate([(-.50, 0), (-.35, .08), (-.35, -.08)], .022, IRON, bevel=0, rot=(-50, 0, 0))
            b.plate([(.30, 0), (.37, .08), (.48, .08), (.41, 0), (.48, -.08), (.37, -.08)], .022, IRON, bevel=0, rot=(-50, 0, 0))
            with b.at((0, .20, 0), rot=(0, 0, -8)):
                b.limb([((-.24, .13, 0), .012), ((-.20, .14, 0), .062), ((-.14, .13, 0), .074), ((-.06, .06, 0), .094), ((.06, .01, 0), .112), ((.18, -.01, 0), .080), ((.27, -.02, 0), .045)],
                       black, sides=8, crease=35)
                b.limb([((-.22, .135, 0), (.030, .036)), ((-.30, .12, 0), (.018, .022)), ((-.37, .09, 0), .004)], sheen, sides=5, front=(0, 1, 0), crease=20)
                b.plate([(.20, -.05), (.46, -.12), (.50, -.03), (.49, .05), (.45, .12), (.20, .05)], .022, black, at=(0, -.02, 0), rot=(-90, 0, 0), bevel=0)
                for s in (-1, 1):       # each wing a fan of cut feathers
                    with b.at((0, .06, s * .07), rot=(-s * 58, 0, 0)):
                        b.plate([(-.09, 0), (-.05, s * .20), (.04, s * .40), (.12, s * .37), (.13, s * .30), (.20, s * .30), (.20, s * .22), (.27, s * .20), (.24, s * .10), (.19, 0)],
                                .020, sheen, rot=(90, 0, 0), bevel=0)
                    b.box((.02, -.14, s * .035), (.018, .14, .018), IRON, bevel=0)


def pennant(b):
    foot = Vector((PX + .02, TOP - .1, BACK + .55))
    top = foot + Vector((.05, 1.04, -.02))
    b.beam(foot, top, OLD_TIMBER, size=(.05, .05), bow=.01, taper=.7)

    def cloth(u, v):        # swallow-tailed, frayed, streaming to the right
        long = .98 * (1 - .34 * (1 - abs(2 * v - 1)) * u ** 3) * (1 - .06 * ragged(v, 5, 3))
        wide = .40 * (1 - .45 * u)
        return top.x + u * long, top.y - .05 - (.5 * (.40 - wide)) - v * wide - .16 * u ** 1.5 + .035 * sin(7 * u + 1), top.z + .10 * sin(6.5 * u) * u ** .5 + .22 * u
    b.sheet(cloth, 12, 6, .012, [M.cloth(BLUE), M.cloth(CREAM)], colors=lambda u, v: int(.34 < v < .66), dirt=1.2)


def trade_goods(b):
    """By the door: pelts on a bench, a roped barrel, rope."""
    b.beam((-1.80, .36, FRONT + .26), (-1.12, .37, FRONT + .26), OLD_TIMBER, size=(.06, .28), face=(0, 0, 1))
    for x in (-1.72, -1.20):
        b.beam((x, -.1, FRONT + .26), (x, .34, FRONT + .26), OLD_TIMBER, size=(.07, .22))
    for i in range(6):
        with b.at((-1.45 + b.vary(.03), .39 + .042 * i, FRONT + .26), rot=(-90 + b.vary(3), 90 + b.vary(14), 0)):
            pelt(b, .40, .60, FURS[i % 5], hang=.02, hair=(0, 0, 10, 10, 14, 44)[i])
    b.barrel((-1.86, -.03, 1.12), .22, .60, OLD_TIMBER)
    with b.at((-1.86, .56, 1.12)):
        rope_coil(b)
    with b.at((.42, .0, FRONT + .20)):
        b.crate((-.14, .0, .06), (.40, .32, .34), BOARDS, rot=(0, 12, 0))
        with b.at((-.14, .32, .06)):
            rope_coil(b, .13, 3)
    b.tufts([(PX - W / 2 - .06, FRONT - .3), (PX - W / 2 - .06, BACK - .06), (PX + W / 2, BACK - .06), (1.9, -1.3)], 22, .30)
    b.tufts([(1.95, -1.2), (1.98, .6)], 6, .26)
    for _ in range(4):
        b.boulder((PX - W / 2 - .12, 0, b.rng.uniform(BACK, .6)), b.rng.uniform(.12, .22), faces=6, detail=-1)


@model("buildings/trading_post.glb")
def trading_post():
    b = Build(27)
    storehouse(b)
    roof(b)
    hoist(b)
    awning(b)
    cart(b)
    tally(b)
    crow_vane(b)
    pennant(b)
    trade_goods(b)
    return b
