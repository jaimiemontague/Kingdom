"""The inn: a sagging shingled hall with an open gallery, and a steep thatched wing built on at its left end."""
from math import cos, pi, sin

from mathutils import Matrix, Vector

from kit import CLAY, DARK_STONE, IRON, M, OLD_TIMBER, ROPE, STONE, THATCH, TIMBER, Build, mix, rough
from roster import model

LEFT, JOIN, RIGHT = -3.10, -.92, 3.05       # outside walls; the wing ends and the hall starts at JOIN
HALL, WING, JETTY, BACK = 1.64, 1.78, 2.00, -1.90       # fronts: hall wall, wing wall, wing's upper wall; back wall
FLOOR, TOP = 1.66, 2.74                     # upper floor, top of the upper walls
RIDGE, MID, PITCH, SAG = 4.30, -.13, .80, .36           # the hall's roof
WING_X, WING_RIDGE = (LEFT + JOIN) / 2, 4.50
DAUB = M.plaster("#cdb88f")              # limewashed once, ochre in the wash
SHUTTER = [M.wood(c) for c in ("#4b5d59", "#43524f", "#566660")]
LINEN = "#b5aa92"


def hall_y(z):
    return RIDGE - PITCH * abs(z - MID)


def roof_point(corners, u, v, seed):
    """Where ``Build.slope`` puts its tiles, dips and all."""
    a, b, c, d = (Vector(p) for p in corners)
    span, run = (b - a).length, ((d - a).length + (c - b).length) / 2
    dip = SAG * (sin(pi * u) * (.35 + .65 * v) + .35 * rough((u * span, v * run, seed), 1.1))
    return a.lerp(b, u).lerp(d.lerp(c, u), v) - Vector((0, dip, 0))


def patch_space(corners, u, v, seed, h=.08):
    """Lying on the roof at (u, v): x along the eave, y up the slope, z out of the roof."""
    x = (roof_point(corners, u + h, v, seed) - roof_point(corners, u - h, v, seed)).normalized()
    y = (roof_point(corners, u, v + h, seed) - roof_point(corners, u, v - h, seed)).normalized()
    z = x.cross(y).normalized()
    y, p = z.cross(x), roof_point(corners, u, v, seed)
    return Matrix(((x.x, y.x, z.x, p.x), (x.y, y.y, z.y, p.y), (x.z, y.z, z.z, p.z), (0, 0, 0, 1)))


def swayed(b, corners, seed, **kw):
    """A shingled slope with a deep sway. Its boarding follows every dip, so none of it shows through the shingles."""
    b.slope(*corners, sag=SAG, seed=seed, bed=False, **kw)
    b.sheet(lambda u, v: roof_point(corners, u, v, seed) - Vector((0, .09, 0)), 10, 4, .05, M.wood("#2b221a"))


def ground_floor(b):
    stone = STONE + DARK_STONE[:2]
    laid = dict(course=.29, length=.62, proud=.065)
    width = RIGHT - JOIN
    b.courses(b.rect(width, HALL - BACK, ((JOIN + RIGHT) / 2, (HALL + BACK) / 2)), -.24, FLOOR - .12, stone, **laid,
              holes=[(.96, -.3, 1.80, 1.36), (.10, .58, .60, 1.12), (2.12, .56, 2.72, 1.14), (3.12, .56, 3.72, 1.14)],
              skip=lambda x, y, z: x < JOIN + .05 or z < BACK + .05)
    b.courses(b.rect(JOIN - LEFT, WING - BACK, (WING_X, (WING + BACK) / 2)), -.24, FLOOR - .12, stone, **laid,
              holes=[(.42, .60, 1.00, 1.16), (1.22, .60, 1.80, 1.16)],
              skip=lambda x, y, z: x > JOIN - .05 and z < HALL or z < BACK + .05)
    for x in (WING_X - .38, WING_X + .42):
        b.window((x, .88, WING + .02), .56, .54, frame=OLD_TIMBER, panes=(3, 2))
    b.window((JOIN + .35, .86, HALL + .02), .48, .52, frame=OLD_TIMBER)
    for x in (1.50, 2.50):
        b.window((x, .85, HALL + .02), .58, .56, frame=OLD_TIMBER, panes=(3, 2))
    b.door((.46, 0, 1.68), .74, 1.30, [M.wood("#5d6f66"), M.wood("#53645c"), M.wood("#667a70")], frame=TIMBER, boards=4)


def frame(b, x0, x1, z, posts, braces=()):
    """Timbers on the front of an upper wall."""
    b.beam((x0, FLOOR + .07, z), (x1, FLOOR + .07 + b.vary(.02), z), TIMBER, size=(.17, .15))
    b.beam((x0, TOP - .05, z), (x1, TOP - .05 + b.vary(.02), z), TIMBER, size=(.14, .13))
    for x in posts:
        b.beam((x, FLOOR, z), (x + b.vary(.04), TOP, z), TIMBER, size=(.13, .13))
    for x, to in braces:
        b.beam((x, FLOOR + .14, z - .01), (to, TOP - .12, z - .01), TIMBER, size=(.11, .10), bow=.06)


def upper_floor(b):
    middle, width, tall = (JOIN + RIGHT) / 2, RIGHT - JOIN, TOP - FLOOR
    lights = (.42, 1.52, 2.50)
    with b.at((middle, FLOOR, HALL)):
        b.plaster(width, tall, DAUB, holes=[(x - middle - .27, .20, x - middle + .27, .78) for x in lights], fallen=.13, step=.36)
    frame(b, JOIN, RIGHT + .05, HALL + .02, (-.06, .92, 1.10, 2.02, RIGHT - .06), braces=((-.12, -.62),))
    for x in lights:
        b.window((x, FLOOR + .49, HALL + .02), .52, .56, frame=OLD_TIMBER, panes=(2, 2), shutters=SHUTTER)

    # The wing's upper floor leans out over the yard on its joist ends.
    middle, width = WING_X, JOIN - LEFT
    for i in range(6):
        x = LEFT + .12 + i * (width - .24) / 5 + b.vary(.03)
        b.box((x, FLOOR - .11, (WING + JETTY) / 2), (.12, .15, .34), b.pick(OLD_TIMBER), rot=(b.vary(2), b.vary(3), 0), bevel=0)
    b.box((middle, FLOOR - .01, (JETTY + BACK) / 2), (width - .08, .05, JETTY - BACK - .06), M.wood("#2b221a"), bevel=0)
    pair, attic = (-.50, .46), 1.46
    with b.at((middle, FLOOR, JETTY)):
        b.plaster(width, tall, DAUB, gable=WING_RIDGE - TOP - .10, fallen=.10, step=.32,
                  holes=[(x - .27, .24, x + .27, .84) for x in pair] + [(-.17, attic - .20, .17, attic + .20)])
    frame(b, LEFT - .04, JOIN + .04, JETTY + .02, (LEFT + .05, middle - .02, JOIN - .05))
    for s in (-1, 1):
        b.beam((middle + s * .86, TOP, JETTY + .02), (middle + s * .30, TOP + .98, JETTY + .02), TIMBER, size=(.11, .10), bow=.05)
    b.beam((middle - .52, TOP + .93, JETTY + .03), (middle + .52, TOP + .90, JETTY + .03), TIMBER, size=(.12, .11))
    for x in pair:
        b.window((middle + x, FLOOR + .54, JETTY + .02), .52, .58, frame=OLD_TIMBER, panes=(2, 3))
    b.window((middle, FLOOR + attic, JETTY + .02), .32, .38, frame=OLD_TIMBER, panes=(2, 2))

    # Dark rooms behind it all, for the places where daub has dropped off.
    for x0, x1, z in ((LEFT, JOIN, JETTY), (JOIN, RIGHT, HALL)):
        b.box(((x0 + x1) / 2, (FLOOR + TOP) / 2 - .10, (z + BACK) / 2), (x1 - x0 - .26, TOP - FLOOR - .2, z - BACK - .26), M.wood("#1d1712"), bevel=0)

    # Sides and back: seen less, built plainer.
    depth = HALL - BACK
    with b.at((RIGHT, FLOOR, (HALL + BACK) / 2), rot=(0, 90, 0)):
        b.plaster(depth, tall, DAUB, gable=RIDGE - TOP - .16, holes=[(-.28, .22, .28, .80)], fallen=.12, step=.60)
        for x in (-.92, .92):
            b.beam((x, 0, .02), (x + b.vary(.05), tall, .02), TIMBER, size=(.13, .12))
        b.beam((-depth / 2, .06, .02), (depth / 2, .08, .02), TIMBER, size=(.17, .14))
        b.beam((-depth / 2, tall, .02), (depth / 2, tall + .03, .02), TIMBER, size=(.15, .14))
        b.beam((0, tall, .02), (0, RIDGE - FLOOR - .2, .02), TIMBER, size=(.12, .12))
        b.window((0, .51, .02), .54, .56, frame=OLD_TIMBER, panes=(2, 2))
    depth = JETTY - BACK
    with b.at((LEFT, FLOOR, (JETTY + BACK) / 2), rot=(0, -90, 0)):
        b.plaster(depth, tall, DAUB, holes=[(-.28, .22, .28, .80)], fallen=.12, step=.60)
        for x in (-depth / 2 + .06, -.95, .95):
            b.beam((x, 0, .02), (x + b.vary(.05), tall, .02), TIMBER, size=(.13, .12))
        b.beam((-depth / 2, .06, .02), (depth / 2, .08, .02), TIMBER, size=(.17, .14))
        b.window((0, .51, .02), .54, .56, frame=OLD_TIMBER, panes=(2, 2))
    with b.at(((JOIN + RIGHT) / 2, .5, BACK), rot=(0, 180, 0)):
        b.plaster(RIGHT - JOIN, TOP - .5, DAUB, fallen=.12, step=.5)
    with b.at((WING_X, .5, BACK), rot=(0, 180, 0)):
        b.plaster(JOIN - LEFT, TOP - .5, DAUB, gable=WING_RIDGE - TOP - .10, fallen=.10, step=.5)


def dormer(b, x, wide, sill, tall, tilt):
    """A little gabled window that lets light into the roof."""
    front = MID + (RIDGE - SAG * .8 - sill) / PITCH + .10
    peak = tall + wide * .46
    with b.at((x, sill, front), rot=(0, 0, tilt)):
        b.plate([(-wide / 2, -.1), (wide / 2, -.1), (wide / 2, tall - .06), (0, peak - .12), (-wide / 2, tall - .06)], .05, DAUB, at=(0, 0, -.03), bevel=0)
        for s in (-1, 1):
            b.box((s * wide * .48, tall / 2, -.42), (.05, tall, .84), b.pick(OLD_TIMBER), bevel=0)
            b.box((s * wide * .48, tall / 2, .03), (.09, tall + .10, .09), b.pick(TIMBER), rot=(0, 0, b.vary(2)), bevel=0)
            b.beam((s * (wide / 2 + .14), tall - .08, .17), (0, peak + .04, .17), OLD_TIMBER, size=(.12, .045), bow=0)
        b.window((0, tall * .5 + .06, .02), wide * .56, tall * .66, frame=OLD_TIMBER, panes=(2, 2))
        out = wide / 2 + .15
        b.slope((out, tall - .07, .18), (out, tall - .07, -1.25), (0, peak, -1.25), (0, peak, .18), sag=.02, missing=.02, size=(.24, .42))
        b.slope((-out, tall - .07, -1.25), (-out, tall - .07, .18), (0, peak, .18), (0, peak, -1.25), sag=.02, missing=.02, size=(.24, .42))
        b.ridge((0, peak + .01, .20), (0, peak + .01, -1.2), size=.12, sag=.02)


def thatch_cap(b, fore, aft):
    """The straw saddle along the wing's ridge, pinned down with hazel rods."""
    def top(t):
        return WING_RIDGE + .20 - .08 * sin(pi * t) + b.vary(.012)
    spots = [((WING_X, top(i / 8), fore + (aft - fore) * i / 8), (.17 + b.vary(.02), .08)) for i in range(9)]
    b.limb(spots, b.pick(THATCH), front=(0, 1, 0), sides=8, dent=(.03, .3), crease=80)
    for s in (-1, 1):
        for i in range(17):
            z = fore + (aft - fore) * (i + .5) / 17
            if i % 2:
                b.box((WING_X + s * .24, WING_RIDGE + .06, z), (.42, .025, .025), b.pick(TIMBER), rot=(0, 12, -s * 57), bevel=0)
            for k in range(3):
                b.card("moss", (WING_X + s * (.02 + .07 * k), WING_RIDGE + .285 - .05 * k, z + b.vary(.1)), (s * .62, -.25 - .3 * k, b.vary(.2)), .30, .30, mix(b.pick(THATCH), "#a3977a", .35),
                       face=(s, .7, 0), normal=(s, 1.2, 0), sway=.1, reach=0)
    for _ in range(12):        # frayed over the gable
        b.card("moss", (WING_X + b.vary(.16), WING_RIDGE + .16 + b.vary(.08), fore - .05), (b.vary(.7), -.35, .8), .26, .28, b.pick(THATCH), face=(0, .7, 1), normal=(0, 1, .6), sway=.1, reach=0)


def roofs(b):
    front, back, end = HALL + .24, BACK - .16, RIGHT + .20
    sunny = ((JOIN + .18, hall_y(front), front), (end, hall_y(front), front), (end, RIDGE, MID), (WING_X + .2, RIDGE, MID))
    swayed(b, sunny, 4, missing=.02, slip=.06, size=(.21, .37))
    swayed(b, ((end, hall_y(back), back), (JOIN + .18, hall_y(back), back), (WING_X + .2, RIDGE, MID), (end, RIDGE, MID)), 9, missing=.02, size=(.34, .52))
    b.ridge((WING_X + .3, RIDGE + .02, MID), (end + .02, RIDGE + .02, MID), size=.17, sag=SAG)
    for z, foot in ((1, front), (-1, back)):
        b.beam((end - .03, hall_y(foot) - .10, foot), (end - .03, RIDGE - .08, MID + z * .03), TIMBER, size=(.05, .19), face=(0, 1, 0), bow=.02)
    for i in range(7):
        x = JOIN + .35 + i * (RIGHT - JOIN - .45) / 6
        b.box((x, hall_y(front) - .20 - SAG * .35 * sin(pi * (i + .5) / 7), front - .16), (.09, .11, .30), b.pick(OLD_TIMBER), rot=(38, 0, 0), bevel=0)
    # Mended with whatever was to hand: boards, then newer shingles that have not greyed yet.
    for u, v, w, h, turn_ in ((.475, .09, .86, .58, 4), (.915, .50, .50, .84, -5)):
        with b.at(matrix=patch_space(sunny, u, v, 4)), b.at((0, 0, .06), rot=(0, 0, turn_)):
            b.planks(w, h, OLD_TIMBER, board=.20, across=True, back=False, uneven=.09, warp=.02)
            for s in (-1, 1):
                b.box((s * w * .36, h / 2, .06), (.07, h + .06, .03), b.pick(OLD_TIMBER), rot=(0, 0, b.vary(3)), bevel=0)
    with b.at(matrix=patch_space(sunny, .86, .05, 4)), b.at((0, 0, .055), rot=(0, 0, -3)):
        b.slope((-.42, 0, 0), (.42, 0, 0), (.36, .78, 0), (-.40, .78, 0), [M.wood(c) for c in ("#8a7252", "#96805f", "#7d6749")], sag=0, bed=False, missing=0)
    dormer(b, .42, .84, 3.02, .56, 1.5)
    dormer(b, 1.86, .72, 3.12, .50, -3)

    # The wing: steep thatch, its front lifted a little over the gable.
    out, low, fore, aft = 1.09 + .13, TOP - .16, JETTY + .26, BACK - .14
    b.slope((WING_X - out, low, aft), (WING_X - out, low, fore), (WING_X, WING_RIDGE, fore), (WING_X, WING_RIDGE, aft), kind="thatch", thick=.22, sag=.08, seed=2)
    b.slope((WING_X + out, low, fore), (WING_X + out, low, aft), (WING_X, WING_RIDGE, aft), (WING_X, WING_RIDGE, fore), kind="thatch", thick=.22, sag=.08, seed=5)
    thatch_cap(b, fore + .06, aft - .04)
    for s in (-1, 1):
        b.beam((WING_X + s * (out + .02), low - .08, fore - .05), (WING_X, WING_RIDGE - .02, fore - .05), TIMBER, size=(.17, .06), bow=.02)

    b.chimney((2.66, 3.72, -.52), .66, .54, 1.15, STONE, lean=1.5, pots=2, course=.28)
    b.chimney((-.62, 3.76, -.62), .36, .36, .92, [mix(c, M.stone("#7d6a58"), .35) for c in CLAY], lean=-4, course=.17)


def gallery(b):
    """An open walk along the upper rooms, its posts rubbed pale where hands have caught them."""
    edge, deck = 2.20, FLOOR + .04

    def rubbed(p, c):
        return mix(c, M.wood("#94805f"), .7 * max(0.0, 1 - abs(p[1] - 1.02) / .34)) if p[1] < deck + .4 else mix(c, TIMBER[1], .7)
    with b.at(((JOIN + RIGHT) / 2 + .04, deck, edge + .06), rot=(-90, 0, 0)):
        b.planks(RIGHT - JOIN - .02, edge - HALL + .02, OLD_TIMBER, board=.24, missing=.05, uneven=.06)
    b.beam((JOIN, deck - .12, edge - .02), (RIGHT + .10, deck - .15, edge - .02), TIMBER, size=(.17, .14), bow=.012)
    posts = (-.06, 1.00, 1.98, RIGHT - .02)
    for i, x in enumerate(posts):
        tall = deck + (.52 if i < 2 else 1.02)
        b.beam((x, -.25, edge), (x + b.vary(.05), tall, edge), TIMBER, size=(.15, .15), bow=.015, paint=rubbed)
        b.boulder((x, -.06, edge), (.34, .16, .30), b.pick(STONE), faces=5, detail=0, rot=(0, 0, 0))
        for s in (-1, 1):
            if x + s * .4 < RIGHT:
                b.box((x + s * .20, deck - .33, edge), (.09, .52, .07), b.pick(OLD_TIMBER), rot=(0, 0, -s * (43 + b.vary(4))), bevel=0)
    rail = deck + .44
    for x0, x1 in zip((JOIN, *posts), posts):
        b.beam((x0, rail + b.vary(.02), edge + .01), (x1, rail + b.vary(.03), edge + .01), OLD_TIMBER, size=(.08, .10), bow=.02)
        n = int((x1 - x0) / .19)
        for k in range(1, n):
            if b.rng.random() > .12:
                x = x0 + (x1 - x0) * k / n
                b.box((x + b.vary(.02), deck + .22, edge + .01), (.045, .44, .04), b.pick(OLD_TIMBER), rot=(0, 0, b.vary(4)), bevel=0)

    # Washing on a line between the two tall posts.
    y = deck + .95
    b.tube([(1.98, y, edge), (2.5, y - .07, edge + .02), (3.03, y, edge)], .009, ROPE, sides=4)
    b.sheet(lambda u, v: (2.12 + .36 * u, y - .03 - .42 * v - .03 * u * v, edge + .03 + .05 * v * sin(7 * u + 2 * v)), 5, 3, .014, M.cloth(LINEN))
    shirt = [(-.10, 0), (.10, 0), (.25, -.06), (.22, -.17), (.11, -.12), (.12, -.38), (-.13, -.36), (-.11, -.12), (-.23, -.16), (-.25, -.05)]
    b.plate(shirt, .03, M.cloth("#6d7a80"), at=(2.72, y - .05, edge + .03), rot=(6, 8, 2), cuts=1, dent=(.02, .12), bevel=0)
    # A blanket airing over the rail.
    hang = [(-.22, -.05), (-.02, -.05), (.07, 0), (.03, .08), (-.16, .10), (-.36, .13), (-.44, .13)]
    b.sheet(lambda u, v: (1.20 + .54 * u, rail + hang[round(v * 6)][0] - .03 * u * v, edge + hang[round(v * 6)][1] + .02 * v * sin(9 * u)), 5, 6, .02,
            [M.cloth("#6f4438"), M.cloth("#8b7a5c")], colors=lambda u, v: int(.8 < v < .9), bevel=0)


def mug(b, at, size=.13):
    with b.at(at, rot=(0, b.vary(180), 0)):
        b.lathe([(size * .36, 0), (size * .32, size)], b.pick(OLD_TIMBER), sides=7, cap_color=M.plaster("#b9ac8c"))
        b.ring((size * .42, size * .5, 0), size * .24, size * .06, IRON, rot=(90, 0, 0), sides=7, tube=3)


def sign(b):
    """A tankard carved on a board, hung out from the corner of the wing."""
    y, z = 2.62, JETTY + .16
    b.beam((JOIN - .15, y, z), (.16, y + .05, z), TIMBER, size=(.10, .10))
    b.beam((JOIN + .02, y - .46, z - .02), (JOIN + .42, y - .02, z), TIMBER, size=(.08, .08), bow=.05)
    with b.at((-.24, y - .10, z + .02), rot=(-4, 0, -3)):
        for x in (-.22, .22):
            b.tube([(x, .10, 0), (x, -.02, 0)], .012, IRON, sides=4, per=1)
        with b.at((0, -.60, 0)):
            b.planks(.62, .58, [M.wood("#39473f"), M.wood("#323f39")], board=.2, thick=.05, back=False, uneven=.01)
            for x in (-.32, .32):
                b.box((x, .29, .03), (.055, .64, .08), b.pick(TIMBER), bevel=.008)
            for h in (.0, .58):
                b.box((0, h, .03), (.68, .055, .08), b.pick(TIMBER), bevel=.008)
            ale = M.wood("#8f6d3e")
            b.lathe([(.145, .09), (.13, .36)], ale, center=(-.04, 0, .05), sides=9, crease=30)
            for h in (.14, .31):
                b.ring((-.04, h, .05), .142, .012, IRON, height=.03, sides=10, tube=4)
            b.ring((.13, .23, .06), (.085, .085), .02, ale, rot=(90, 0, 0), sides=10, tube=4)
            froth = M.plaster("#aca28a")
            b.ball((-.04, .375, .06), (.155, .055, .14), froth, sides=9, rows=5, dent=(.03, .08))
            b.ball((-.10, .31, .185), (.03, .07, .02), froth, sides=6, rows=4)


def bench(b, at, long, yaw=0):
    with b.at(at, rot=(0, yaw, 0)):
        b.beam((-long / 2, .34, 0), (long / 2, .35, 0), OLD_TIMBER, size=(.06, .22), face=(0, 0, 1), bow=.01)
        for s in (-1, 1):
            b.box((s * long * .38, .16, 0), (.06, .34, .18), b.pick(TIMBER), rot=(0, 0, s * 6), bevel=0)


def yard(b):
    # Table and benches on the good side of the door.
    with b.at((1.98, 0, 2.36), rot=(0, 3, 0)):
        with b.at((0, .56, .19), rot=(-90, 0, 0)):
            b.planks(.92, .38, OLD_TIMBER, board=.13, thick=.05, across=True, back=False)
        for s in (-1, 1):
            b.beam((s * .34, -.05, -.14), (s * .34, .56, .12), TIMBER, size=(.07, .06), bow=0)
            b.beam((s * .34, -.05, .14), (s * .34, .56, -.12), TIMBER, size=(.07, .06), bow=0)
        for x, z in ((-.30, .05), (-.10, -.08), (.26, .03)):
            mug(b, (x, .61, z), .15)
        b.lathe([(.05, 0), (.085, .06), (.075, .13), (.04, .19), (.05, .22)], M.clay("#6a4936"), center=(.10, .61, .06), sides=8)
    bench(b, (1.98, 0, 1.98), 1.05)
    bench(b, (2.74, 0, 2.30), .56, 84)

    # Hitching rail, trough and the hay that horses pull about.
    z = 2.36
    for x in (-3.0, -1.25):
        b.beam((x, -.25, z), (x + b.vary(.05), .90, z), TIMBER, size=(.13, .13))
    b.log((-3.16, .76, z + .08), (-1.08, .72, z + .08), .05, "#6d5d48", sides=7, bow=.02)
    with b.at((-2.36, 0, 2.14), rot=(0, 2, 0)):
        for s in (-1, 1):
            b.box((0, .25, s * .15), (1.02, .30, .05), b.pick(OLD_TIMBER), rot=(s * 8, 0, 0), bevel=0)
            b.box((s * .49, .24, 0), (.06, .32, .32), b.pick(OLD_TIMBER), bevel=0)
            b.box((s * .34, .06, 0), (.12, .14, .40), b.pick(TIMBER), bevel=0)
        b.box((0, .30, 0), (.96, .03, .30), M.plain("#2c3a3b"), bevel=0)
    b.ball((-1.52, .08, 2.10), (.27, .20, .20), b.pick(THATCH), sides=9, rows=5, dent=(.05, .15))
    for _ in range(44):
        a, out = b.rng.uniform(0, 2 * pi), b.rng.uniform(.02, .24)
        x, z = -1.52 + out * 1.2 * sin(a), 2.10 + out * cos(a)
        b.card("moss", (x, .28 - out * .9, z), (sin(a), .1 - out * 2.4, cos(a)), .26, .26, mix(b.pick(THATCH, .2), "#a3977a", .4), face=(sin(a), 1, cos(a)), sway=.1, reach=0)

    b.barrel((-.62, 0, 2.02), .20, .56)
    with b.at((-.32, 0, 2.34), rot=(0, 20, 0)):     # slop bucket
        b.lathe([(.10, 0), (.135, .24)], b.pick(OLD_TIMBER), sides=9, cap_color=M.plain("#2c3a3b"))
        b.ring((0, .17, 0), .130, .008, IRON, height=.03, sides=9, tube=4)
        b.tube([(-.13, .23, 0), (-.06, .13, .13), (.06, .12, .13), (.13, .23, 0)], .010, IRON, sides=4, per=2)
    for x, y, z in ((1.04, 1.24, 2.34), (-.10, 1.24, 2.34)):
        b.box((x, y + .22, z - .06), (.02, .02, .20), IRON, bevel=0)
        b.lantern((x, y, z), .22)
    b.ivy((LEFT + .12, 0, WING + .06), .62, 2.4)
    b.tufts([(LEFT - .08, WING), (LEFT - .08, BACK - .08), (RIGHT + .08, BACK - .08), (RIGHT + .08, HALL)], 26, .32)
    b.tufts([(LEFT, WING + .10), (-1.2, WING + .10)], 6, .28)
    for x, z in ((RIGHT + .14, .9), (RIGHT + .16, -.4), (LEFT - .1, 1.2), (LEFT - .12, -.8)):
        b.boulder((x, 0, z), b.rng.uniform(.14, .26), faces=6, detail=0)


@model("buildings/inn.glb")
def inn():
    b = Build(11)
    ground_floor(b)
    upper_floor(b)
    roofs(b)
    gallery(b)
    sign(b)
    yard(b)
    return b
