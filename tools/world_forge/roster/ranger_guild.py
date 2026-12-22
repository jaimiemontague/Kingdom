"""Ranger guild: a log hunting lodge under turf and shakes, a stag's antlers over its green door, a straw target out front."""
from math import cos, pi, sin

from kit import DARK_STONE, M, OLD_TIMBER, ROPE, STONE, TIMBER, Build, mix, ragged, rgb, rough, tint
from roster import model

LEFT, RIGHT, FRONT, BACK = -.95, 1.35, 1.50, -1.50          # middle lines of the log walls
MID, RIDGE, FALL = .20, 3.20, 1.20                          # ridge above x = MID; the roof drops FALL per metre out
REACH = 1.36                                                # how far the eaves stand out from the ridge
LOG, COURSE = .102, .212
FIRE = (-1.45, 1.54)

LOGS = [M.wood(c) for c in ("#7a624a", "#87705a", "#6d563f", "#806a50", "#63503d")]
SHAKES = [M.wood(c) for c in ("#5f4f3e", "#6d5b48", "#524436", "#77644e", "#473c31")]
GREEN = [M.wood("#4a6444"), M.wood("#556e4d"), M.wood("#41583d")]
GREEN_CLOTH = "#4a6340"
BONE = M.bone("#b8a888")
HIDE = "#94795a"
TURF = [M.earth("#565a2f"), M.earth("#665f38"), M.earth("#474a27")]
CHAR = M.wood("#1d1916")


def on_roof(side, u, v, lift=0.0):
    """A point on the roof. side: -1 left, 1 right; u: 0 back .. 1 front; v: 0 eave .. 1 ridge; lift: metres off the shakes."""
    z = (-1.74 - .06 * v) * (1 - u) + (1.80 + .26 * v) * u          # the ridge leans out over the door like a prow
    y = RIDGE - FALL * REACH * (1 - v) - .09 * sin(pi * min(1, max(0, u))) * (.35 + .65 * v)
    steep = (1 + FALL ** 2) ** .5
    return MID + side * (REACH * (1 - v) + lift * FALL / steep), y + lift / steep, z


def course(b, a, c, y, holes=()):
    """One log of a wall from ``a`` to ``c`` (x, z), its ends run out past the notches; sawn through at ``holes`` (x0, x1)."""
    cuts = [(0.0, 1.0)]
    long = abs(c[0] - a[0]) or 1
    for x0, x1 in holes:
        s, e = (x0 - a[0]) / long, (x1 - a[0]) / long
        cuts = [p for u, v in cuts for p in ((u, min(v, s)), (max(u, e), v)) if p[1] - p[0] > .03]
    for u, v in cuts:
        p, q = ((a[0] + (c[0] - a[0]) * t, y + b.vary(.012), a[1] + (c[1] - a[1]) * t) for t in (u, v))
        b.log(p, q, LOG * b.rng.uniform(.93, 1.10), b.pick(LOGS), sides=9, bow=.005, crease=62)


def walls(b):
    b.courses(b.rect(RIGHT - LEFT + .20, FRONT - BACK + .16, (MID, 0)), -.25, .18, STONE + DARK_STONE, course=.22, length=.40, proud=.05)
    clay = M.earth("#a19276")
    for z in (FRONT, BACK):     # clay packed between the logs
        b.plate([(LEFT, .1), (RIGHT, .1), (RIGHT, 1.60), (MID, RIDGE - .22), (LEFT, 1.60)], .10, clay, at=(0, 0, z * .985), bevel=0)
    for x in (LEFT, RIGHT):
        b.box((x, .85, 0), (.10, 1.5, FRONT - BACK), clay, bevel=0)
    y = .27
    while y < RIDGE - .35:
        room = min(RIGHT - MID, (RIDGE - y) / FALL - .22)
        for z in (FRONT, BACK):
            over = b.rng.uniform(.17, .27) if y < 1.55 else 0
            holes = []
            if z > 0 and y < 1.6:
                holes = [(-.50, .50)] + [(.66, 1.12)] * (.75 < y < 1.25)
            course(b, (MID - room - over, z), (MID + room + over, z), y, holes)
        y += COURSE
    for i in range(6):
        for x in (LEFT, RIGHT):
            course(b, (x, BACK - b.rng.uniform(.17, .27)), (x, FRONT + b.rng.uniform(.17, .27)), .37 + i * COURSE)


def roof(b):
    def quad(s):
        ends = [on_roof(s, u, v) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
        return ends if s < 0 else [ends[1], ends[0], ends[3], ends[2]]
    for s in (-1, 1):
        first = len(b.parts)
        b.slope(*quad(s), SHAKES, size=(.21, .46), thick=.034, sag=.09, missing=.02, slip=.05, seed=s)
        for p in b.parts[first:]:       # this roof is steeper than 45 degrees: its grain runs up, not across
            p["mats"] = [m & 15 for m in p["mats"]]
        # Barge boards, crossed above the ridge and cut to horns.
        for z, foot in ((2.10, 1.84), (-1.83, -1.77)):
            b.beam((MID + s * (REACH + .03), RIDGE - FALL * (REACH + .03) - .05, foot), (MID - s * .37, RIDGE + FALL * .37 - .04, z + s * .04), TIMBER,
                   size=(.21, .08), bow=.012, taper=.66)
        for v in (.04, .52):    # purlins
            x, y, _ = on_roof(s, .5, v, -.17)
            for z0, z1 in ((FRONT - .1, 1.90 + .14 * v), (BACK + .1, -1.80)):
                b.log((x, y + .05, z0), (x, y + .05, z1), .075, sides=7)
    b.log((MID, RIDGE - .20, 1.3), (MID, RIDGE - .16, 2.22), .095, sides=8)
    b.ridge((MID, RIDGE + .01, -1.82), (MID, RIDGE + .01, 2.05), SHAKES, sag=.09, size=.15)


def turf(b):
    """Sods laid over the left slope and lapping across the ridge, held at the eave by a pegged log."""
    seed = 3.0

    def sod(u, v):
        edge = .11 * ragged(v * .9, 5, seed) if u > .5 else .05 * ragged(v, 5, seed + 2)
        u = .015 + (.93 - edge) * u + .02 * rough((u * 4, v * 3, 1), .8)
        x, y, z = on_roof(-1, u, .035 + v * (.93 - .10 * ragged(u, 7, seed + 5)), .085 + .035 * rough((u * 3.6, v * 2, seed), .5))
        return x, y, z

    def lap(u, v):
        u = .10 + .52 * u + .05 * (v - .5) * rough((u * 3, 2, seed), .5)
        return on_roof(1, u, 1.02 - v * (.20 + .24 * ragged(u, 5, seed + 8)), .07 + .03 * rough((u * 3.6, v, seed + 3), .4))

    def patchy(p, c):
        t = rough(p, .7, 2)
        return mix(TURF[0], TURF[1], min(1, .3 + .6 * t)) if t > 0 else mix(TURF[0], TURF[2], min(1, -t * 1.2))
    for fn, nu, nv in ((sod, 18, 11), (lap, 11, 4)):
        b.sheet(fn, nu, nv, .11, TURF[0], paint=patchy, crease=70, dirt=1.2)
    greens = ["#6d7439", "#7d7a45", "#5b6932", "#8a8153"]
    for i in range(170):
        u, v = b.rng.random(), b.rng.random()
        at = sod(u, v) if i < 138 else lap(u, v)
        b.tuft(at, b.rng.uniform(.17, .36), b.rng.choice(greens), n=2, lean=.5, wide=1.3)
    for u, v in ((.22, .5), (.7, .3), (.55, .75)):
        b.tuft(sod(u, v), .3, "#d6cfb4", spray="daisy", n=2)
    x, y, _ = on_roof(-1, .5, .0, .10)
    b.log((x + .02, y + .02, -1.78), (x + .02, y + .05, 1.86), .055, "#6b5a47", sides=7, bow=.008)
    for i in range(6):
        z = -1.5 + i * .62 + b.vary(.08)
        b.beam((x + .10, y - .16, z), (x - .06, y + .15, z + b.vary(.04)), OLD_TIMBER, size=(.045, .05))


def chimney(b):
    b.chimney((.98, 1.85, -.80), .50, .50, 1.25, STONE + DARK_STONE[:2], lean=1.5, pots=0)
    for x, z in ((.80, -.80), (1.12, -.80)):
        b.box((x, 3.33, z), (.12, .20, .36), b.pick(DARK_STONE), bevel=.02, cuts=1, dent=(.015, .2))
    b.slab((.96, 3.42, -.80), (.62, .08, .56), rot=(2, 8, 3))


def antlers(b, at, size):
    """A stag's skull with a full head of antlers, facing +Z."""
    with b.at(at, scale=size):
        b.limb([((0, .20, -.02), (.09, .07)), ((0, .10, .05), (.13, .10)), ((0, -.04, .10), (.11, .09)), ((0, -.22, .13), (.06, .06)), ((0, -.40, .15), (.05, .035))], BONE, sides=8, dent=(.010, .12))
        for s in (-1, 1):
            b.ball((s * .083, .055, .128), (.034, .040, .022), M.plain("#241d17"), rot=(0, s * 38, s * 20), sides=7, rows=4)
            b.limb([((s * .035, .115, .125), .022), ((s * .12, .095, .095), .020), ((s * .135, .02, .07), .014)], BONE, sides=5)       # brow
            b.ball((s * .018, -.33, .168), (.010, .050, .010), M.plain("#241d17"), sides=5, rows=4)
            b.tube([(s * .06, .16, 0), (s * .30, .24, -.02), (s * .58, .46, .05), (s * .70, .80, .14), (s * .56, 1.10, .20)], [.056, .050, .045, .036, .012], BONE, sides=6, per=3)
            for p, q, r in (((.17, .20, 0), (.20, .48, .20), .034), ((.42, .33, 0), (.38, .70, .12), .036), ((.62, .56, .08), (.90, .84, .14), .034), ((.70, .82, .14), (.92, 1.12, .20), .026)):
                m = [(i + j) / 2 for i, j in zip(p, q)]
                b.tube([(s * p[0], p[1], p[2]), (s * (m[0] + .03), m[1] - .02, m[2] + .02), (s * q[0], q[1], q[2])], [r, r * .8, .008], BONE, sides=5, per=2)


def front(b):
    b.door((0, .06, 1.555), .86, 1.42, GREEN, frame=TIMBER, step=None, straps=2, boards=5)
    b.slab((0, -.06, 1.92), (1.15, .17, .46))
    b.log((-.62, .13, 1.72), (.62, .14, 1.71), .085, sides=8)
    b.window((.89, .99, 1.55), .36, .42, frame=TIMBER, panes=(2, 2), shutters=None, depth=.08)
    b.beam((.60, 1.27, 1.62), (1.20, 1.28, 1.63), OLD_TIMBER, size=(.10, .12))
    b.beam((MID - .78, 2.27, 2.03), (MID + .78, 2.30, 2.03), TIMBER, size=(.15, .11))       # a tie across the prow carries the trophy
    antlers(b, (MID, 2.32, 2.12), .92)
    b.banner((-.72, 1.62, 1.70), .38, .98, GREEN_CLOTH, trim="#7a7048", torn=.30, blow=.06)
    with b.at((-.72, 1.20, 1.735)):       # an arrow stitched on it
        pale = M.cloth("#a39a78")
        b.plate([(-.018, -.24), (.018, -.24), (.018, .10), (.075, .10), (0, .25), (-.075, .10), (-.018, .10)], .012, pale, at=(0, 0, .02), bevel=0)
    b.lantern((.60, 1.42, 1.80), .24, hang=.12)
    b.beam((.60, 1.76, 1.55), (.60, 1.77, 1.86), TIMBER, size=(.05, .05))


def arrow(b, tip, way, length=.72, fletch="#a9a08a"):
    """An arrow stuck in at ``tip``; its shaft and feathers stand out along ``way``."""
    x, y, z = tip
    d = sum(k * k for k in way) ** .5
    end = [p + k / d * length for p, k in zip(tip, way)]
    b.beam(tip, end, M.wood("#8b7350"), size=(.026, .026), bow=.004)
    low = [p + k / d * length * .70 for p, k in zip(tip, way)]
    for face in ((1, .2, 0), (-.2, 1, 0)):
        b.beam(low, [e - k / d * .03 for e, k in zip(end, way)], M.cloth(fletch), size=(.010, .105), bow=0, face=face)


def target(b):
    """Coiled straw on an easel, shot to pieces."""
    with b.at((1.45, -.08, 1.95), rot=(-17, -10, 0)), b.at(scale=.94):
        for s in (-1, 1):
            b.beam((s * .52, -.12, .10), (s * .16, 1.52, -.10), OLD_TIMBER, size=(.09, .09))
        b.beam((-.52, .32, .02), (.52, .36, .02), OLD_TIMBER, size=(.09, .08))
        b.beam((0, 1.40, -.12), (.05, .02, -.62), OLD_TIMBER, size=(.08, .08))
        straw, red, pale = M.straw("#9a8557"), M.cloth("#7c382b"), M.cloth("#a89c80")
        with b.at((0, .84, .10), rot=(90, 0, 0)):
            b.body([(-.10, .45, .45), (-.09, .52, .52), (.05, .54, .54), (.10, .50, .50)], straw, sides=22, dent=(.018, .16), crease=50)
            rings = [(.47, pale), (.36, red), (.25, pale), (.135, red), (.001, red)]
            for (r0, paint), (r1, _) in zip(rings, rings[1:]):
                n = 22
                v = [(r * k * sin(2 * pi * i / n), .105 + h + .008 * rough((r, i * .5, 1), .4), r * k * cos(2 * pi * i / n))
                     for h in (0, -.03) for r in (r0, r1) for i in range(n) for k in [1 + .02 * rough((sin(i), cos(i), r0), .5)]]
                f = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [(2 * n + i, 2 * n + (i + 1) % n, 3 * n + (i + 1) % n, 3 * n + i) for i in range(n)]
                f += [(i, (i + 1) % n, 2 * n + (i + 1) % n, 2 * n + i) for i in range(n)] + [(n + i, n + (i + 1) % n, 3 * n + (i + 1) % n, 3 * n + i) for i in range(n)]
                b.solid(v, f, paint, dirt=1.4)
        for a in range(12):       # straw working loose round the rim
            q = a * pi / 6 + b.vary(.2)
            b.card("hay", (.48 * sin(q), .84 + .48 * cos(q), .10), (sin(q), cos(q), .3), .26, .22, "#9c8a5e", face=(0, 0, 1), sway=.2)
        for x, y, tilt in ((.03, .87, -.2), (-.05, .80, .1), (.09, .78, .25), (-.20, .98, -.3), (.27, .66, .3), (-.33, .62, -.1), (.16, 1.14, .15)):
            arrow(b, (x, y, .16), (tilt, .22 + b.vary(.15), 1), .50, b.rng.choice(("#b5ab92", "#6f7f52", "#8f4a38")))


def quiver(b, at, rot=(0, 0, 0), size=1.0):
    with b.at(at, rot, scale=size):
        leather = M.leather("#5d4330")
        b.limb([((0, 0, 0), .075), ((0, .06, 0), .090), ((0, .52, 0), .115)], leather, sides=9, cap_color=M.plain("#17120e"), dent=(.008, .2))
        for y in (.10, .48):
            b.ring((0, y, 0), .10 + .03 * y, .012, M.leather("#3b2a1f"), height=.05, sides=10, tube=4)
        for i in range(6):
            a = i * 1.05
            arrow(b, (.05 * sin(a), .30, .05 * cos(a)), (.16 * sin(a) + b.vary(.05), 1, .16 * cos(a)), .56 + b.vary(.06), b.rng.choice(("#b5ab92", "#6f7f52", "#8f4a38")))


def bow(b, at, rot, long=1.65):
    with b.at(at, rot):
        b.tube([(.13, 0, 0), (.02, .18 * long, 0), (-.04, .5 * long, 0), (.02, .82 * long, 0), (.13, long, 0)], [.014, .026, .034, .026, .014], M.wood("#7a5836"), sides=6, per=3)
        b.tube([(.125, .02, 0), (.125, long - .02, 0)], .009, ROPE, sides=4, per=1)
        b.tube([(-.040, .43 * long, 0), (-.040, .57 * long, 0)], .042, M.leather("#3f2d20"), sides=6, per=1)


def bow_rack(b):
    """Against the right-hand wall: three bows, a quiver, spare shafts."""
    with b.at((1.79, 0, .30), rot=(0, 14, 0)):
        for x in (-.24, .24):
            b.beam((x, -.15, 0), (x + b.vary(.02), 1.12, -.06), OLD_TIMBER, size=(.075, .075))
        b.beam((-.33, .98, .02), (.33, 1.02, .02), OLD_TIMBER, size=(.075, .09))
        b.beam((-.32, .16, .06), (.32, .15, .06), OLD_TIMBER, size=(.10, .14))
        for x, lean in ((-.17, 3), (.02, -2), (.17, -4)):
            bow(b, (x, .20, .10), (-7, b.vary(14), lean), 1.55 + b.vary(.12))
        quiver(b, (.02, .02, .27), (-10, 0, 8), 1.05)


def hung(b, at, color, *, ears=True):
    """Game hung up by the feet: a hare, or a pheasant when it has no ears."""
    fur = M.cloth(color)
    with b.at(at, rot=(b.vary(5), b.vary(40), b.vary(5))):
        for s in (-1, 1):
            b.tube([(0, 0, 0), (s * .035, -.16, .01), (s * .045, -.27, 0)], [.014, .018, .034], fur, sides=5, per=2)
        b.limb([((0, -.22, 0), .045), ((0, -.32, .01), .088), ((0, -.46, .015), .080), ((0, -.58, .01), .052), ((0, -.63, .02), .058), ((0, -.72, .04), .040), ((0, -.76, .05), .012)],
               fur, sides=8, dent=(.012, .09), crease=70)
        if ears:
            b.ball((0, -.34, .060), (.055, .13, .040), M.cloth("#a3957c"), sides=7, rows=5)
            for s in (-1, 1):
                b.tube([(s * .05, -.52, .05), (s * .055, -.64, .09), (s * .04, -.72, .09)], [.024, .018, .012], fur, sides=4, per=2)
            for s in (-1, 1):
                b.tube([(s * .025, -.68, 0), (s * .045, -.80, -.02), (s * .035, -.90, -.02)], [.012, .024, .006], fur, sides=4, per=2)
        else:
            for x in (-.03, 0, .03):
                b.beam((x * .5, -.10, -.03), (x * 2.2, .22, -.05), M.cloth(tint(rgb(color), .8)), size=(.035, .010))


def camp(b):
    """The fire in the crook of the lodge, supper on its spit."""
    x, z = FIRE
    with b.at((x, 0, z)):
        b.lathe([(.27, -.04), (.25, .035), (.10, .06)], M.earth("#4a4541"), sides=12, dent=(.015, .1))
        for k in range(9):
            a = 2 * pi * k / 9 + b.vary(.12)
            b.boulder((.31 * sin(a), 0, .31 * cos(a)), b.rng.uniform(.15, .21), [M.rock("#5f5a53"), M.rock("#4a4642"), M.rock("#6e685f")], faces=6, detail=0)
        for k in range(5):
            a = 2 * pi * k / 5 + .4
            b.log((.25 * sin(a), .05, .25 * cos(a)), (-.03 * sin(a), .20 + .02 * k, -.03 * cos(a)), .042, CHAR, cut="#3a2b20", sides=6)
        for k in range(7):          # coals
            b.ball((b.vary(.15), .065, b.vary(.15)), b.rng.uniform(.03, .05), M.plain("#96381a"), sides=5, rows=3, ao=.2)
        for s in (-1, 1):
            b.beam((s * .40, -.12, 0), (s * .39, .64, .02), OLD_TIMBER, size=(.055, .055), taper=.8)
            for lean in (-1, 1):
                b.beam((s * .39, .60, .02), (s * .39 + b.vary(.02), .74, .02 + lean * .07), OLD_TIMBER, size=(.035, .035))
        b.beam((-.50, .665, .02), (.50, .675, .02), M.wood("#4b3a2a"), size=(.034, .034))
        b.limb([((-.20, .67, .02), .035), ((-.12, .66, .02), .095), ((.04, .66, .02), .115), ((.16, .67, .02), .070), ((.22, .67, .02), .030)], M.leather("#3c2417"), sides=8, dent=(.014, .08), crease=70)
        b.tube([(.18, .67, .02), (.33, .70, .05)], .020, BONE, sides=5)
        b.fire((0, .13, 0), "campfire")
    b.log((-1.88, .11, 2.02), (-1.40, .12, 2.12), .115, sides=8)       # a seat


def hide(b, half, color, thick=.045):
    """A pelt as it came off: neck up, four leg flaps. half: right-hand outline from neck to tail."""
    outline = half + [(-x, y) for x, y in half[::-1]]

    def spine(p, c):
        return mix(tint(c, .72), tint(c, 1.18), min(1.0, abs(p[0]) * 3.4 + .25 * rough(p, .15)))
    b.plate(outline, thick, M.leather(color), bevel=0, cuts=2, dent=(.017, .24), paint=spine, crease=70)


PELT = [(.09, 1.30), (.13, 1.14), (.36, 1.24), (.40, 1.12), (.27, .95), (.25, .62), (.40, .36), (.36, .26), (.20, .40), (.05, .26)]


def lean_to(b):
    """A plank shed on the left for wood and hides, one pelt pegged on its roof and one laced in a frame before it."""
    for x, z in ((-1.80, .20), (-1.80, -1.48), (-1.05, .22)):
        b.beam((x, -.2, z), (x + b.vary(.03), 1.0 + (.42 if x > -1.5 else 0), z), OLD_TIMBER, size=(.13, .13))
    with b.at((-1.84, -.1, -.64), rot=(0, -90, 0)):
        b.planks(1.74, 1.06, OLD_TIMBER, board=.21)
    with b.at((-1.42, -.1, -1.52), rot=(0, 180, 0)):
        b.planks(.86, 1.14, OLD_TIMBER, board=.21)
    b.beam((-1.95, .98, .22), (-.95, 1.44, .22), OLD_TIMBER, size=(.12, .10))
    b.slope((-1.98, .97, -1.66), (-1.98, .99, .38), (-.98, 1.50, .38), (-.98, 1.48, -1.66), OLD_TIMBER, kind="plank", size=(.25, 9), sag=.05, missing=0)
    with b.at((-1.62, 1.225, -.95), rot=(0, -90, 0)), b.at(rot=(-62, 0, 0)), b.at((0, -.46, .085)):
        hide(b, [(x * .95, y * .72) for x, y in PELT], "#6f5a45")
    for s in (-.30, .30):       # stones to hold it down
        b.boulder((-1.80, 1.16, -.95 + s), .13, faces=5, detail=0)
    b.firewood((-1.42, 0, -.02), .66, .72, .5)

    with b.at((-1.50, 0, .80), rot=(-15, 8, 0)):
        for s in (-1, 1):
            b.log((s * .44, -.10, 0), (s * .42, 1.52, 0), .036, "#6f5d48", sides=6)
        for y in (.13, 1.40):
            b.log((-.54, y, .03), (.54, y + b.vary(.03), .03), .034, "#6f5d48", sides=6)
            for s in (-1, 1):
                b.ring((s * .43, y, .015), .055, .014, ROPE, rot=(90, 0, 45), sides=7, tube=4)
        with b.at((0, 0, .03)):
            hide(b, PELT, HIDE)
        for x, y in PELT[:1] + PELT[2:8] + PELT[-1:]:
            for s in (-1, 1):
                end = (s * .43, y + b.vary(.05)) if .2 < x else (s * x * 1.3, 1.40 if y > 1 else .13)
                b.tube([(s * x * .97, y, .04), (*end, .045)], .009, ROPE, sides=4, per=1)


def growing(b):
    for i in range(13):         # a fern at the back corner
        a = 2 * pi * i / 13 + b.vary(.2)
        out = (sin(a), 0, cos(a))
        s = b.rng.uniform(.45, .68)
        b.card("fern", (1.62 + .05 * out[0], 0, -1.40 + .05 * out[2]), (out[0], b.rng.uniform(.6, 1.3), out[2]), s * .62, s, b.rng.choice(("#5b6e34", "#687739", "#4d602e")),
               face=(-out[0], 1, -out[2]), normal=(out[0] * .5, 1, out[2] * .5), curl=s * .30, sway=.7)
    b.boulder((1.72, 0, -.72), (.36, .26, .30), faces=8, detail=0)
    b.ivy((RIGHT + .13, .1, -1.0), .8, 1.1, yaw=90, thick=.7)
    b.tufts([(LEFT - .1, BACK - .2), (RIGHT + .2, BACK - .2), (RIGHT + .22, .2)], 14, .34)
    b.tufts([(-1.95, .5), (-1.92, -1.5)], 8, .32)
    b.tufts([(.55, 1.72), (1.25, 1.72)], 6, .28)
    b.tufts([(-.95, 1.72), (-.55, 1.72)], 3, .26, spray="fern")


@model("buildings/ranger_guild.glb")
def ranger_guild():
    b = Build(41)
    walls(b)
    roof(b)
    turf(b)
    chimney(b)
    front(b)
    target(b)
    bow_rack(b)
    camp(b)
    lean_to(b)
    for x, y, z, color, ears in ((-1.12, 1.42, 1.90, "#6a5238", True), (-.98, 1.50, 1.94, "#5a3d28", False)):
        hung(b, (x, y, z), color, ears=ears)
    growing(b)
    return b
