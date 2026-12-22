"""The herald's post: a slated gate-roof on carved posts over a board thick with proclamations, a cracked bell on its ridge."""
from math import cos, pi, sin

from kit import DARK_STONE, IRON, M, OLD_TIMBER, ROPE, STONE, TIMBER, Build, mix, ragged, rough, tint
from mathutils import Vector
from roster import model

DECK, POST_X, Z = .34, 1.40, -.42           # platform height; the two posts and the board stand on the line z = Z
EAVE, TOP, DEEP, WIDE = 2.46, 3.14, .70, 1.80
ROYAL, GOLD = M.cloth("#7c2b27"), M.cloth("#98793f")
BRONZE = M.metal("#7d6739")
PAPER = [M.plaster(c) for c in ("#cbbb98", "#bdaa84", "#d6c8a6", "#ae996f", "#c4b18c")]
SLATES = [M.slate(c) for c in ("#474d52", "#3f4549", "#51555a", "#4b4a4a", "#45494a")]
PLANKS = [M.wood(c) for c in ("#5c4c3b", "#665542", "#514334", "#6d5c49")]
INK = M.plain("#2e251d")


def platform(b):
    """Field stone packed round a plank deck, and steps hollowed by a hundred years of boots."""
    w, z0, z1 = 3.46, -1.28, .66
    b.courses(b.rect(w, z1 - z0, (0, (z0 + z1) / 2)), -.24, DECK - .05, STONE + DARK_STONE[:2], course=.24, length=.46, proud=.07)
    with b.at((0, DECK - .055, z1 + .02), rot=(-90, 0, 0)):
        b.planks(w + .06, z1 - z0 + .04, PLANKS, board=.21, across=True, thick=.055, uneven=.07, missing=0, gap=.018)
    for z, top, wide, cut in ((.86, .24, 1.75, .42), (1.17, .13, 1.95, -.34), (1.46, .035, 1.80, .16)):
        for x0, x1 in ((-wide / 2, cut), (cut, wide / 2)):
            b.slab(((x0 + x1) / 2, top - .17 + b.vary(.01), z), (x1 - x0 + .03, .17, .40), rot=(b.vary(2), b.vary(3), b.vary(2)))

    def carpet(u, v):       # laid for a king who came once
        z = Z + .16 + (z1 - Z - .12) * min(1, v / .88)
        fray = .03 * ragged(v, 5, 3 if u < .5 else 6) * (1 if u in (0, 1) else 0)
        return (u - .5) * (.86 - fray) + .03 * sin(4 * v), DECK + .022 + .012 * rough((u, v * 1.6, 1), .3) - max(0, v - .88) / .12 * (.20 - .09 * ragged(u, 6, 2)), z + .05 * min(1, max(0, v - .86) / .04)
    b.sheet(carpet, 8, 12, .014, [ROYAL, GOLD], colors=lambda u, v: int(u < .12 or u > .88), dirt=1.5,
            paint=lambda p, c: mix(c, "#54452f", min(.80, max(0.0, .42 + .55 * rough(p, .28, 5) - .5 * abs(p[0])))))


def post(b, x):
    """An oak post on a stone foot: square, chamfered, notched in bands, with a carved head under the plate."""
    b.courses(b.rect(.46, .46, (x, Z)), DECK - .06, DECK + .30, STONE, course=.18, length=.30, proud=.04, cap=True)
    y, rows = DECK + .28, []
    for h, r in ((0, .125), (.10, .125), (.14, .095), (.20, .095), (.24, .115), (.62, .108), (.66, .085), (.71, .115), (.76, .085), (.81, .115), (.86, .085),
                 (.90, .105), (1.28, .102), (1.34, .130), (1.42, .140), (1.50, .115), (EAVE - y + .08, .115)):
        rows.append((y + h, r * (1 + b.vary(.03)), r * (1 + b.vary(.03)), x + b.vary(.006), Z + b.vary(.006)))
    b.body(rows, TIMBER[0], sides=12, square=5, crease=32, grain="y", dent=(.008, .2))
    for s in (1, -1):       # knees reaching out to the plates
        b.limb([((x, 1.72, Z + s * .08), .055), ((x, 2.02, Z + s * .20), .062), ((x, 2.24, Z + s * .40), .058), ((x, EAVE - .12, Z + s * .50), .045)], b.pick(TIMBER), sides=6, square=3, crease=50)
    inner = -1 if x > 0 else 1
    b.limb([((x + inner * .06, 1.92, Z), .05), ((x + inner * .22, 2.18, Z), .055), ((x + inner * .46, EAVE - .02, Z), .05)], b.pick(TIMBER), sides=6, square=3, crease=50)


def roof(b):
    for z in (Z + .54, Z - .54, Z):
        b.beam((-WIDE + .02, EAVE - .10, z), (WIDE - .02, EAVE - .10 + b.vary(.02), z), TIMBER, size=(.13, .13), bow=.012)
    for x in (-POST_X, 0, POST_X):
        b.beam((x, EAVE - .02, Z - .54), (x, EAVE - .02, Z + .54), TIMBER, size=(.12, .11), face=(0, 1, 0))
    for i in range(8):
        x = -WIDE + .16 + i * (2 * WIDE - .32) / 7
        b.beam((x, EAVE + .10, Z + .42), (x, EAVE - .15, Z + DEEP), OLD_TIMBER, size=(.065, .08), bow=0)
    b.slope((-WIDE, EAVE - .04, Z + DEEP), (WIDE, EAVE - .04, Z + DEEP), (WIDE, TOP, Z), (-WIDE, TOP, Z), SLATES, kind="slate", sag=.12, seed=2, missing=.03, slip=.05)
    b.slope((WIDE, EAVE - .04, Z - DEEP), (-WIDE, EAVE - .04, Z - DEEP), (-WIDE, TOP, Z), (WIDE, TOP, Z), SLATES, kind="slate", sag=.12, seed=6, missing=.04)
    b.ridge((-WIDE - .02, TOP + .03, Z), (WIDE + .02, TOP + .03, Z), SLATES, kind="slate", size=.13, sag=.12)
    for s in (1, -1):
        b.plate([(-DEEP + .12, 0), (DEEP - .12, 0), (0, TOP - EAVE - .12)], .05, OLD_TIMBER[1], at=(s * (WIDE - .14), EAVE + .04, Z), rot=(0, 90 * s, 0), bevel=0)
        for z in (1, -1):       # barge boards run on past the ridge and cross, their tips carved
            foot, head = Vector((s * (WIDE + .01), EAVE - .13, Z + z * (DEEP + .05))), Vector((s * (WIDE + .01), TOP + .24, Z - z * .22))
            b.beam(foot, head, TIMBER, size=(.045, .15), face=(0, 1, 0), bow=.01)
            b.limb([(head, .055), (head + Vector((0, .07, -z * .02)), .06), (head + Vector((0, .13, z * .04)), .012)], b.pick(TIMBER), sides=5, crease=40)


def bell(b):
    """The bell-cote astride the ridge. The bell has been cracked since the old king's funeral."""
    y = TOP - .16
    for x in (-.27, .27):
        b.beam((x, y - .12, Z), (x + b.vary(.01), y + .70, Z), TIMBER, size=(.09, .10))
        b.beam((x, y + .02, Z + .20), (x, y + .40, Z + .02), TIMBER, size=(.06, .06))
    b.beam((-.36, y + .68, Z), (.36, y + .69, Z), TIMBER, size=(.10, .11))
    a, r, h = .43, .28, .24
    for s in (1, -1):
        b.slope((-s * a, y + .66, Z + s * r), (s * a, y + .66, Z + s * r), (s * a, y + .66 + h, Z), (-s * a, y + .66 + h, Z), SLATES, kind="slate", size=(.15, .20), sag=.015, seed=8 + s)
    b.ridge((-a, y + .675 + h, Z), (a, y + .675 + h, Z), SLATES, kind="slate", size=.07, sag=.01)
    with b.at((0, y + .60, Z), rot=(8, 0, 5)):
        def patina(p, c):
            return mix(c, "#5d7467", min(.75, max(0.0, .35 + .8 * rough(p, .16, 3))))
        b.lathe([(.02, 0), (.09, -.02), (.125, -.07), (.135, -.18), (.16, -.29), (.215, -.38), (.205, -.40), (.16, -.36)], BRONZE, sides=16, crease=40, paint=patina, cap_color=M.plain("#15120f"))
        b.ring((0, -.31, 0), .172, .008, BRONZE, height=.02, sides=16, tube=4)
        crack = [(.03, -.395, .205), (.045, -.33, .178), (.012, -.27, .158), (.035, -.20, .140), (.052, -.27, .158), (.066, -.33, .175), (.054, -.395, .200)]
        b.solid([(x, yy, z + .006) for x, yy, z in crack] + [(x, yy, z - .02) for x, yy, z in crack],
                [tuple(range(7)), tuple(range(7, 14))] + [(i, (i + 1) % 7, 7 + (i + 1) % 7, 7 + i) for i in range(7)], M.plain("#120e0a"), ao=0)
        b.ball((.03, -.42, .02), .045, IRON, sides=7, rows=5)
        b.beam((0, .07, -.02), (0, -.02, 0), IRON, size=(.05, .05))
    # Its rope runs over the slates and down where the herald can reach it.
    b.tube([(.20, y + .52, Z + .04), (.36, y + .30, Z + .20), (.50, EAVE + .24, Z + .50), (.55, EAVE + .03, Z + .76), (.55, 2.0, Z + .78), (.57, 1.42, Z + .77)], .013, ROPE, sides=5, per=3)
    b.ball((.57, 1.40, Z + .77), (.026, .045, .026), ROPE, sides=6, rows=5)


def parchment(b, x, y, w, h, *, tone=None, z=.06, tilt=0, curl=.06, lines=4, seal=False, picture=False, pin=IRON):
    """One sheet nailed up by its top edge at (x, y) on the board, its foot curling away from the wood."""
    corner = b.rng.choice((-1, 1))
    tear = b.rng.random() * 9

    def on(u, v):
        q = max(0.0, v - .45) / .55
        side = max(0.0, (u - .5) * 2 * corner)
        lift = curl * q ** 2 + curl * 1.6 * (side * v) ** 4
        return (u - .5) * w, -v * h + .45 * lift + .07 * h * ragged(u, 5, tear) * (v > .99), lift + .006 * sin(5 * u + tear)
    with b.at((x, y, z), rot=(0, 0, tilt)):
        b.sheet(on, 4, 5, .005, tone or b.pick(PAPER, .10), dirt=1.1, paint=lambda p, c: mix(c, "#5f4a2c", min(.5, max(0.0, .5 * rough(p, .22, tear)))))
        top = .12
        if picture:         # somebody wanted: a hood, two eyes, a price
            b.plate([(-.16 * w, -.55 * h), (.17 * w, -.55 * h), (.19 * w, -.34 * h), (.10 * w, -.20 * h), (-.02 * w, -.15 * h), (-.13 * w, -.22 * h), (-.18 * w, -.36 * h)], .004, INK, at=(0, 0, .010), bevel=0)
            for s in (-1, 1):
                b.box((s * .055 * w, -.34 * h, .014), (.05 * w, .022 * h, .004), PAPER[0], bevel=0)
            top, lines = .66, 1
        for i in range(lines):
            v = top + i * (.62 - .10) / max(1, lines)
            a, c = .14 + b.rng.random() * .05, .86 - b.rng.random() * (.30 if i == lines - 1 else .10)
            p, q = Vector(on(a, v)), Vector(on(c, v))
            b.box((p + q) / 2 + Vector((0, 0, .008)), (q.x - p.x, h * (.055 if i == 0 else .028), .004), INK, bevel=0)
        for u in (.08, .92):
            b.ball(Vector(on(u, .04)) + Vector((0, 0, .008)), .013, pin, sides=5, rows=3)
        if seal:
            s = Vector(on(.66, .84)) + Vector((0, 0, .024))
            b.box(s + Vector((.004, -.055, .0)), (.030, .12, .006), M.cloth("#7a2a26"), rot=(8, 0, 9), bevel=0)
            b.lathe([(.052, 0), (.050, .012), (.034, .013), (.03, .008), (.01, .010)], M.plain("#76211c"), center=s, rot=(90, 0, 0), sides=9, crease=40, shape=lambda a, t: 1 + .09 * sin(4 * a + tear))


def board(b):
    """Planks between the posts, silver with age, papered over year upon year."""
    w, low, high = 2 * POST_X - .30, .58, 2.00
    with b.at((0, low, Z + .02), rot=(-3, 0, 0)):
        b.planks(w, high - low, PLANKS, board=.20, across=True, thick=.05, uneven=.0, gap=.016)
        for y in (-.03, high - low + .02):
            b.beam((-w / 2 - .10, y, .05), (w / 2 + .10, y + b.vary(.02), .05), TIMBER, size=(.12, .14))
        for x in (-.42, .47):
            b.beam((x, 0, -.06), (x, high - low, -.06), TIMBER, size=(.10, .06))
        with b.at((0, high - low + .07, .10), rot=(24, 0, 0)):      # drip board
            b.box((0, 0, .08), (w + .10, .035, .26), OLD_TIMBER[1], bevel=.006)
        for x, y, ww, h, tilt in ((-1.12, .90, .22, .30, 9), (-.60, 1.26, .28, .30, -8), (.60, 1.28, .30, .26, 6), (1.10, .58, .22, .34, -11), (-.80, .40, .26, .30, 14),
                                  (.36, .36, .28, .28, -9), (1.02, 1.27, .26, .30, 4), (-.28, .34, .24, .27, 8), (-1.10, 1.28, .24, .24, -3)):
            parchment(b, x, y, ww, h, tone=tint(b.rng.choice(PAPER[1:4]), .62), tilt=tilt, z=.054, curl=.016, lines=3)      # last year's, brown and torn
        parchment(b, -.02, 1.28, .62, .88, tone=PAPER[2], z=.075, tilt=-1.5, curl=.11, lines=7, seal=True)      # the king's word
        parchment(b, -.58, 1.12, .36, .46, z=.078, tilt=5, seal=True)
        parchment(b, -1.02, 1.21, .34, .46, z=.072, tilt=-4, picture=True)
        parchment(b, -1.00, .66, .38, .46, z=.076, tilt=3, lines=5)
        parchment(b, -.58, .57, .31, .42, z=.080, tilt=-7, lines=4, curl=.10)
        parchment(b, .55, 1.10, .38, .50, z=.076, tilt=-4, lines=5, seal=True)
        parchment(b, 1.00, 1.05, .36, .48, z=.078, tilt=5, picture=True)
        parchment(b, .60, .53, .42, .38, z=.080, tilt=2, lines=4, curl=.10)
        parchment(b, 1.05, .47, .27, .36, z=.074, tilt=-6, lines=3, seal=True)
        parchment(b, .10, .37, .34, .27, z=.074, tilt=5, lines=3, curl=.08)
        with b.at((-.58, 1.08, .10), rot=(20, 0, 14)):      # one was put up with a knife
            b.limb([((0, 0, -.05), (.018, .005)), ((0, 0, .06), (.020, .006))], M.metal("#8a8d8c"), sides=4, crease=20)
            b.box((0, 0, .065), (.085, .018, .016), IRON, bevel=0)
            b.tube([(0, 0, .07), (0, .004, .17)], .014, M.leather("#4c3424"), sides=6, per=1)


def royal_banner(b, at, w, length, seed):
    """Royal red, faded to brick, hanging from an iron bar: gold hems and a crown."""
    def hang(u, v):
        hem = length * (1 - .22 * ragged(u, 6, seed)) - .10 * length * abs(2 * u - 1)
        return (u - .5) * w * (1 - .06 * v), -v * hem, .10 * v * sin(5.5 * u + seed) * .6 + .05 * v * sin(4 * v + seed)

    def faded(p, c):
        return mix(c, "#6a5444", min(.55, max(0.0, .22 + .5 * rough(p, .3, seed))))
    with b.at(at):
        b.sheet(hang, 10, 9, .012, [ROYAL, GOLD], colors=lambda u, v: int(u < .1 or u > .9), dirt=1.4, paint=faded)
        crown = [(.24, .52), (.76, .52), (.83, .30), (.65, .40), (.50, .24), (.35, .40), (.17, .30)]
        pts = [Vector(hang(u, v)) for u, v in crown]
        n = len(pts)
        b.solid([p + Vector((0, 0, .022)) for p in pts] + [p + Vector((0, 0, .004)) for p in pts],
                [tuple(range(n)), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], GOLD, cuts=1, paint=faded)
        b.tube([(-w / 2 - .07, .012, 0), (w / 2 + .07, .012, 0)], .016, IRON, sides=5, per=1)
        for x in (-w / 2 + .03, w / 2 - .03):
            b.tube([(x, .01, 0), (x, .06, -.05), (x, .07, -.16)], .010, IRON, sides=4, per=1)


def pennant(b, x, seed):
    """A long torn flag on a pole at the end of the ridge, blown to the right."""
    z, base, top = Z, TOP - .10, 3.84
    b.limb([((x, base, z), .030), ((x + .02, top, z), .020)], b.pick(TIMBER), sides=6)
    b.lathe([(.02, 0), (.045, .03), (.03, .07), (.004, .13)], BRONZE, center=(x + .02, top - .01, z), sides=7)

    def fly(u, v):
        tail = .30 * (1 - .74 * u)
        ln = .62 * (1 - .22 * ragged(v, 3, seed) * (u > .9))
        return x + .03 + ln * u, top - .10 - .15 - .20 * u * u + (.5 - v) * tail - .02 * sin(9 * u), z + .07 * sin(6.5 * u + seed) * u + .03 * v * u
    b.sheet(fly, 8, 3, .010, [ROYAL, GOLD], colors=lambda u, v: int(u < .12), dirt=1.3, paint=lambda p, c: mix(c, "#6a5444", min(.5, max(0.0, .2 + .5 * rough(p, .25, seed)))))


def lectern(b, at):
    """Where he reads: a slanted desk, a cloth over it, a scroll run off its end."""
    with b.at(at, rot=(0, 16, 0)):
        b.box((0, .04, 0), (.40, .08, .34), b.pick(TIMBER), bevel=.012)
        b.body([(.06, .10, .10), (.14, .06, .06), (.30, .075, .075), (.36, .05, .05), (.42, .075, .075), (.84, .06, .06)], TIMBER[2], sides=8, square=3.2, crease=35, grain="y")
        with b.at((0, .92, 0), rot=(24, 0, 0)):
            b.box((0, 0, 0), (.54, .05, .42), b.pick(TIMBER), bevel=.008)
            b.box((0, .04, .20), (.54, .05, .03), b.pick(TIMBER), bevel=.004)

            def cloth(u, v):
                x = (u - .5) * .36
                if v < .5:
                    return x, .032, -.20 + .42 * v / .5
                t = (v - .5) / .5
                return x * (1 + .06 * t), .02 - t * (.40 - .12 * ragged(u, 4, 5.1)), .235 + .02 * t + .02 * sin(9 * u) * t - .16 * t
            b.sheet(cloth, 7, 8, .010, [ROYAL, GOLD], colors=lambda u, v: int(v > .88), dirt=1.3)

            def scroll(u, v):
                return (v - .5) * .46, .045 + .10 * max(0, abs(v - .5) - .38) / .12, (u - .5) * .26 - .02
            b.sheet(scroll, 2, 8, .006, PAPER[3])
            for s in (-1, 1):
                b.tube([(s * .245, .068, -.17), (s * .245, .068, .13)], .026, PAPER[1], sides=7, per=1)
            for k in range(5):
                b.box((.0, .054, -.11 + .045 * k), (.28 - .05 * (k == 4), .003, .010), INK, bevel=0)


@model("buildings/herald_post.glb")
def herald_post():
    b = Build(11)
    platform(b)
    for x in (-POST_X, POST_X):
        post(b, x)
    roof(b)
    bell(b)
    board(b)
    for x, seed in ((-POST_X, 1.3), (POST_X, 4.6)):
        royal_banner(b, (x, 2.16, Z + .33), .40, 1.18, seed)
        b.lantern((x * 1.20, 1.98, Z + .54), .24, hang=.18)
    b.lantern((.74, DECK + .12, Z + .36), .22)
    for x, seed in ((-WIDE + .22, .7), (WIDE - .34, 2.9)):
        pennant(b, x, seed)
    lectern(b, (-.92, DECK, .32))

    # Rolled orders waiting in a basket, a drum to call a crowd, and what the wind has torn off the board.
    with b.at((1.08, DECK, .22)):
        b.lathe([(.12, 0), (.14, .10), (.135, .12), (.155, .24), (.15, .26)], M.straw("#7d6846"), sides=11, crease=60, cap_color=M.plain("#201911"))
        for k in range(6):
            a, r = 2 * pi * k / 6, .07
            b.tube([(sin(a) * r * .5, .05, cos(a) * r * .5), (sin(a) * r * 1.6, .44 + b.vary(.05), cos(a) * r * 1.6)], .026, b.pick(PAPER), sides=7, per=1, cap_color=M.plaster("#6f5f44"))
    with b.at((1.45, DECK, .34), rot=(4, 0, -3)):
        b.lathe([(.165, 0), (.165, .27)], M.wood("#6a3a2e"), sides=14, crease=40, cap_color=M.plain("#8f8168"))
        for y in (.02, .25):
            b.ring((0, y, 0), .168, .012, b.pick(OLD_TIMBER), height=.045, sides=14, tube=4)
        zig = [(sin(pi * k / 7) * .176, .05 + .18 * (k % 2), cos(pi * k / 7) * .176) for k in range(15)]
        b.tube(zig, .008, ROPE, sides=4, per=1)
    for x, z, yaw in ((.62, .30, 30), (-.46, .52, -65)):
        with b.at((x, DECK + .012, z), rot=(-90, 0, 0)), b.at(rot=(0, 0, yaw)):
            parchment(b, 0, .15, .24, .32, z=.0, lines=3, curl=.045)
    b.tufts([(-1.80, .60), (-1.80, -1.25)], 9, .28)
    b.tufts([(1.80, -1.25), (1.80, .60)], 8, .28)
    b.tufts([(-1.7, .78), (-1.0, .80)], 6, .26)
    b.tufts([(1.0, .80), (1.7, .78)], 5, .26)
    for _ in range(6):
        b.boulder((b.rng.choice((-1, 1)) * b.rng.uniform(1.15, 1.75), 0, b.rng.uniform(.78, .95)), b.rng.uniform(.12, .22), faces=6, detail=0)
    return b
