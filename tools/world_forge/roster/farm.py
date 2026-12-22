"""The farm: a swaybacked thatched barn, a wattle granary on staddle stones, a hayrick, and a field half reaped."""
from math import cos, pi, sin

from kit import DARK_STONE, IRON, M, OLD_TIMBER, ROPE, STONE, THATCH, TIMBER, Build, mix, ragged, rough, tint
from mathutils import Vector
from roster import model

BARN_X, W, FRONT, BACK = -1.58, 2.52, 1.40, -1.84       # the barn stands at the left, its gable to the front
FOOT, EAVE, TOP, SAG = .34, 1.66, 3.06, .24
DOOR_W, DOOR_H = 1.48, 1.62
BARN_RED = [M.wood(c) for c in ("#6b3c2e", "#5d3529", "#744634", "#644031")]
LIMEWASH = [M.wood(c) for c in ("#9c927c", "#8d836e", "#a69b84")]
BOARDS = [M.wood(c) for c in ("#6a5845", "#5b4a39", "#776551", "#51443a", "#806f5b")]
HAY = [M.straw(c) for c in ("#94814f", "#857344", "#a08d5c")]
WHEAT = ["#777b8a", "#6a6d79", "#83858e", "#6f6e70"]      # cool greys: the painted ears are bright gold
SOIL = "#54422f"


def wisps(b, count, spot, size=.34, colors=HAY):
    """Loose straw on a surface. spot() -> (point, way it lies, way the surface faces)."""
    for _ in range(count):
        at, way, out = spot()
        s = size * b.rng.uniform(.7, 1.3)
        stalks = b.rng.random() < .3
        b.card("hay" if stalks else "moss", at, way, s, s * b.rng.uniform(.8, 1.1), "#837b72" if stalks else mix(tint(b.pick(colors, .14), 1.3), "#8f7460", .5),
               face=out, normal=Vector(out) + Vector((0, .5, 0)), sway=.15, reach=0)


def heap(b, at, r, h, colors=HAY, *, count=40, sharp=1.0, size=.36):
    """A mound of hay: a lumpy core under loose straw. sharp: above 1 it is a peaked stack, below 1 a low pile."""
    seed = b.rng.random() * 9
    x, y, z = at

    def wide(t):        # radius at height t, 0..1: a stack bulges above its foot
        return r * (1 - t ** (1.7 * sharp)) ** .62 * (1 + .10 * sin(pi * min(1, t * 1.6)))
    rows = [(y - .10, r * .96, r * .96, x, z)] + [(y + h * t, wide(t), wide(t), x, z) for t in (.0, .22, .45, .68, .88, .99)]
    b.body(rows, b.pick(colors), sides=12, crease=80, shape=lambda a, t: 1 + .09 * sin(2 * a + seed) + .06 * sin(5 * a + 2 * seed + 3 * t), dent=(.05 * r, .5 * r))

    def spot():
        a, t = b.rng.random() * 2 * pi, b.rng.random() ** 1.3 * .97
        out = Vector((sin(a), .25 + .9 * t, cos(a)))
        p = Vector((x + sin(a) * wide(t) * .88, y + h * t + .07, z + cos(a) * wide(t) * .88))        # rooted inside the heap
        return p, Vector((sin(a) * (.7 + .5 * t), -.8, cos(a) * (.7 + .5 * t))) + Vector((b.vary(.4), b.vary(.2), b.vary(.4))), out
    wisps(b, count, spot, size, colors)


def on_roof(side, u, v, lift=0.0):
    """A point on the barn's thatch: u from front to back, v from eave to ridge."""
    x0, y0, z0, z1 = W / 2 + .20, EAVE - .18, FRONT + .24, BACK - .16
    out = Vector((TOP - y0, x0, 0)).normalized()
    p = Vector((x0 * (1 - v), y0 + (TOP - y0) * v - SAG * sin(pi * u) * (.35 + .65 * v), z0 + (z1 - z0) * u)) + out * lift
    return Vector((p.x * side, p.y, p.z))


def leaf(b, side, swing, droop):
    """Half of the great door, hung from its outer edge and reaching towards ``side``."""
    w, h = DOOR_W / 2 - .02, DOOR_H - .05
    with b.at(rot=(0, -side * swing, side * droop)), b.at((side * w / 2, .05, 0)):
        b.planks(w, h, BARN_RED, board=.15, thick=.04, uneven=.05, gap=.016, back=False)
        for y in (.09, h - .12):
            b.beam((-w / 2, y, .06), (w / 2, y + b.vary(.015), .06), LIMEWASH, size=(.12, .04))
        for x in (-1, 1):
            b.beam((x * (w / 2 - .05), .02, .062), (x * (w / 2 - .05), h - .03, .062), LIMEWASH, size=(.10, .045))
        b.beam((-w / 2 + .09, .14, .06), (w / 2 - .09, h - .17, .06), LIMEWASH, size=(.10, .035))
        b.beam((w / 2 - .09, .14, .066), (-w / 2 + .09, h - .17, .066), LIMEWASH, size=(.10, .035))
        for y in (.26, h - .30):
            b.box((-side * w * .22, y, .088), (w * .52, .055, .014), IRON, rot=(0, 0, b.vary(2)), bevel=0)
        b.ring((side * w * .36, h * .50, .10), .05, .010, IRON, rot=(90, 0, 0), sides=9, tube=4)


def barn(b):
    stone = STONE + DARK_STONE
    b.courses(b.rect(W + .10, FRONT - BACK + .10, (0, (FRONT + BACK) / 2)), -.22, FOOT, stone, course=.20, length=.40, proud=.05, core=None,
              holes=[(W / 2 + .05 - DOOR_W / 2, -.3, W / 2 + .05 + DOOR_W / 2, FOOT + .1)])
    b.box((0, .9, FRONT - .62), (W - .2, 2.2, .04), M.wood("#1d1712"), bevel=0)        # darkness inside
    heap(b, (.30, 0, FRONT - .36), .38, .62, count=14)

    # Weatherboards: upright below, laid across in the gable, a few replaced or lost.
    door = (-DOOR_W / 2, -.4, DOOR_W / 2, DOOR_H - FOOT + .02)
    with b.at((0, FOOT - .02, FRONT - .03)):
        b.planks(W, EAVE - FOOT + .14, BOARDS, board=.17, holes=[door], uneven=0)
    loft = (.34, 2.08, 2.62)            # half width, sill, head of the hayloft
    y = EAVE + .10
    while y < TOP - .22:
        h = b.rng.uniform(.13, .19)
        half = (W / 2 + .06) * (TOP - y - h * .5) / (TOP - EAVE)
        cuts = [(-half, -loft[0]), (loft[0], half)] if loft[1] - .05 < y + h / 2 < loft[2] + .05 else [(-half, b.vary(.5)), (None, half)]
        for x0, x1 in cuts:
            x0 = cuts[0][1] if x0 is None else x0
            if x1 - x0 > .06:
                b.box(((x0 + x1) / 2, y + h / 2, FRONT + b.rng.random() * .02), (x1 - x0 - .012, h + .02, .04), b.pick(BOARDS, .16), rot=(-5, 0, b.vary(1.2)), bevel=0)
        y += h
    b.box((0, (loft[1] + loft[2]) / 2, FRONT - .05), (.9, .8, .02), M.wood("#1a1510"), bevel=0)
    for side in (1, -1):
        with b.at((side * (W / 2 - .02), FOOT - .02, (FRONT + BACK) / 2), rot=(0, 90 * side, 0)):
            b.planks(FRONT - BACK, EAVE - FOOT + .12, BOARDS, board=.24, uneven=0, missing=.03)
            for x, tilt in ((-.72, 5), (.66, -4)):         # boards nailed over rot
                b.box((x, .62, .075), (.74, .17, .03), b.pick(OLD_TIMBER), rot=(0, 0, tilt), bevel=.004)
    with b.at((0, 0, BACK), rot=(0, 180, 0)):
        b.planks(W, EAVE + .1, BOARDS, board=.26, uneven=0)
        b.plate([(-W / 2, EAVE), (W / 2, EAVE), (0, TOP - .1)], .05, BOARDS[1], bevel=0)

    # Crucks: two bent oaks, split and set against each other, carry the ridge.
    for s in (1, -1):
        for z, d in ((FRONT + .05, .17), (BACK - .02, .12)):
            path = [(s * 1.20, -.15), (s * 1.17, .85), (s * 1.03, 1.62), (s * .58, 2.36), (s * .02, TOP - .10)]
            b.limb([((x, y, z), (.115 * (1 + b.vary(.08)) - .012 * i, d / 2)) for i, (x, y) in enumerate(path)], b.pick(TIMBER), sides=7, square=3.2, crease=45, grain="y")
    b.beam((-1.20, 1.76, FRONT + .10), (1.22, 1.79, FRONT + .10), TIMBER, size=(.17, .13), bow=.03)
    b.beam((-.64, 2.70, FRONT + .09), (.64, 2.68, FRONT + .09), TIMBER, size=(.12, .10))
    for x in (-1, 1):
        b.box((x * (DOOR_W / 2 + .14), .95, FRONT - .02), (.30, 1.7, .05), b.pick(BOARDS), bevel=.005, grain="y")
        b.beam((x * (DOOR_W / 2 + .05), -.1, FRONT + .03), (x * (DOOR_W / 2 + .05) + b.vary(.02), 1.72, FRONT + .03), TIMBER, size=(.13, .13))

    for s, swing, droop in ((1, 3, .6), (-1, 27, 1.8)):
        with b.at((-s * DOOR_W / 2, 0, FRONT + .08)):
            leaf(b, s, swing, droop)
    b.slab((.05, -.09, FRONT + .10), (1.35, .13, .36), DARK_STONE[1])

    # Hayloft: hay spilling over the sill, a hoist above.
    b.beam((-.46, loft[1] - .03, FRONT + .07), (.46, loft[1] - .01, FRONT + .07), OLD_TIMBER, size=(.09, .14))
    for x in (-.40, .40):
        b.beam((x, loft[1], FRONT + .03), (x, loft[2] + .04, FRONT + .03), OLD_TIMBER, size=(.09, .09))
    b.body([(loft[1] - .02, .30, .16, 0, FRONT + .02), (loft[1] + .14, .32, .20, 0, FRONT + .03), (loft[1] + .30, .20, .12, .03, FRONT)], HAY[0], sides=9, dent=(.04, .2), crease=80)

    def spill():
        x = b.vary(.30)
        return (x, loft[1] + b.rng.uniform(.02, .36), FRONT + b.rng.uniform(.04, .12)), (b.vary(.6), -.8, b.rng.uniform(.5, 1.1)), (b.vary(.3), .6, 1)
    wisps(b, 30, spill, .34)
    b.beam((0, TOP - .28, FRONT - .3), (0, TOP - .24, FRONT + .54), TIMBER, size=(.12, .13))
    b.ring((0, TOP - .36, FRONT + .46), .055, .018, IRON, rot=(90, 0, 90), sides=9, tube=4)
    b.tube([(0, TOP - .36, FRONT + .50), (.02, 1.95, FRONT + .48), (-.02, 1.62, FRONT + .49)], .013, ROPE, sides=4, per=2)
    b.tube([(-.02, 1.62, FRONT + .49), (-.02, 1.53, FRONT + .53), (.03, 1.51, FRONT + .49), (.03, 1.56, FRONT + .46)], .012, IRON, sides=4, per=2)

    # Thatch, held down in the wind by ropes and stones, and boarded over where it rotted through.
    x0, y0, z0, z1 = W / 2 + .20, EAVE - .18, FRONT + .24, BACK - .16
    b.slope((x0, y0, z0), (x0, y0, z1), (0, TOP, z1), (0, TOP, z0), THATCH, kind="thatch", sag=SAG, seed=5)
    b.slope((-x0, y0, z1), (-x0, y0, z0), (0, TOP, z0), (0, TOP, z1), THATCH, kind="thatch", sag=SAG, seed=9)
    with b.at(rot=(0, 90, 0)):      # the kit's ridge pinches in the middle unless it runs along its own X
        b.ridge((-z0 - .03, TOP + .02, 0), (-z1, TOP - .03, 0), THATCH, kind="thatch", sag=SAG)
    for s in (1, -1):
        b.beam((s * (x0 - .02), y0 - .06, z0 - .07), (s * .02, TOP - .04, z0 - .07), TIMBER, size=(.06, .16), face=(0, 1, 0))
        for u in (.13, .37, .62, .88):
            b.tube([on_roof(s, u + b.vary(.02), v, lift) for v, lift in ((1.0, .37), (.72, .30), (.42, .30), (.10, .30), (-.02, .22))], .016, ROPE, sides=4, per=1)
            end = on_roof(s, u, -.02, .20)
            b.tube([end, end - Vector((0, .20, 0))], .014, ROPE, sides=4, per=1)
            b.boulder(end - Vector((0, .36, 0)), (.16, .20, .15), DARK_STONE, sink=0, detail=0, faces=6)
    with b.at(on_roof(1, .46, .22, .31), rot=(0, 90, 0)), b.at(rot=(-47, 0, 0)):
        for i in range(5):
            b.box((-.36 + .18 * i, .02 + b.vary(.05), b.rng.random() * .02), (.165, .82 + b.vary(.10), .03), b.pick(OLD_TIMBER, .15), rot=(0, 0, b.vary(2.5)), bevel=.004)
        for y in (-.24, .30):
            b.beam((-.50, y, .04), (.50, y + b.vary(.04), .04), OLD_TIMBER, size=(.08, .035))

    for _ in range(9):          # weeds have rooted along the top
        t = b.rng.random()
        b.tuft((b.vary(.16), TOP + .32 - SAG * sin(pi * t), z0 + (z1 - z0) * t), b.rng.uniform(.14, .26), "#6d7040", n=2, reach=0)
    b.lantern((-DOOR_W / 2 - .17, 1.36, FRONT + .24), .22)
    b.tube([(-DOOR_W / 2 - .17, 1.56, FRONT + .24), (-DOOR_W / 2 - .17, 1.60, FRONT + .20), (-DOOR_W / 2 - .17, 1.58, FRONT)], .014, IRON, sides=4, per=2)
    churn(b, (1.02, 0, FRONT + .26), .15, .50)
    churn(b, (1.27, 0, FRONT + .16), .12, .40)
    heap(b, (-1.22, 0, FRONT + .20), .30, .30, [M.earth(c) for c in ("#40342a", "#4a3b2b")], count=9, size=.22)      # muck, and the fork that shifts it
    fork(b, (-1.20, .10, FRONT + .24), (-1.33, 1.34, FRONT + .10))


def churn(b, at, r, h):
    """A coopered milk churn: wide foot, narrow neck, lid with a handle."""
    b.lathe([(r, 0), (r * .97, h * .1), (r * .76, h * .74), (r * .74, h * .8), (r * .86, h * .92), (r * .86, h * .95), (r * .3, h * .98), (r * .22, h * 1.10), (r * .1, h * 1.12)],
            b.pick(OLD_TIMBER), center=at, sides=10, rot=(0, b.rng.random() * 90, b.vary(2)), crease=35, grain="y")
    for t, k in ((.08, .98), (.40, .88), (.70, .79)):
        b.ring((at[0], at[1] + h * t, at[2]), r * k, .008, IRON, height=.035, sides=10, tube=4)


def fork(b, foot, top):
    """A pitchfork stuck in at ``foot``: an ash pole and three bent tines."""
    foot, top = Vector(foot), Vector(top)
    way = (top - foot).normalized()
    side = way.cross(Vector((0, 0, 1))).normalized()
    neck = foot + way * .30
    b.tube([neck, (neck + top) / 2 + side * .015, top], .020, M.wood("#7b6850"), sides=5, per=1)
    for k in (-1, 0, 1):
        b.tube([neck, neck - way * .05 + side * k * .09, foot + side * k * .10], [.013, .012, .006], IRON, sides=4, per=2)


def granary(b, at, r=.56):
    """Round and wattled, off the ground on staddle stones so the rats stay out."""
    floor, daub, top = .42, 1.02, 1.92
    with b.at(at, rot=(1.5, 0, -2.0)):
        for k in range(5):
            a = 2 * pi * k / 5 + .6
            b.lathe([(.13, -.25), (.10, .12), (.075, .24), (.17, .26), (.16, .32), (.08, .36)], b.pick(STONE), center=(sin(a) * r * .72, 0, cos(a) * r * .72), sides=7, dent=(.015, .15), crease=40)
        b.lathe([(r + .06, floor - .06), (r + .08, floor + .02)], b.pick(OLD_TIMBER), sides=16, crease=30)
        b.lathe([(r - .05, floor), (r - .05, top)], M.wood("#2a2018"), sides=12)
        stakes = 11
        for k in range(stakes):
            a = 2 * pi * k / stakes
            b.tube([(sin(a) * r, floor - .04, cos(a) * r), (sin(a) * r, daub + .15, cos(a) * r)], .022, b.pick(OLD_TIMBER), sides=5, per=1)
        rods = [b.pick([M.bark("#6b5a45"), M.bark("#7a684f"), M.bark("#594a3a")]) for _ in range(9)]
        for i, c in enumerate(rods):            # each rod in front of one stake and behind the next
            y, n, q, v, f = floor + .05 + i * .064, 2 * stakes, 4, [], []
            for k in range(n):
                a, out = pi * k / stakes, r + .032 * cos(pi * (k / 2 + i))
                for j in range(q):
                    p = pi * (j + .5) / 2
                    v.append((sin(a) * (out + .024 * cos(p)), y + .036 * sin(p) + b.vary(.006), cos(a) * (out + .024 * cos(p))))
            f = [(k * q + j, (k + 1) % n * q + j, (k + 1) % n * q + (j + 1) % q, k * q + (j + 1) % q) for k in range(n) for j in range(q)]
            b.solid(v, f, c, crease=60, grain="x")
        seed = b.rng.random() * 9
        b.body([(daub, r + .01, r + .01), (daub + .05, r + .045, r + .045), (daub + .35, r + .05, r + .05), (top, r + .01, r + .01)], M.plaster("#a3957a"), sides=18, crease=70,
               shape=lambda a, t: 1 + .02 * sin(3 * a + seed) + .012 * sin(7 * a + 5 * t), lift=lambda a, t: (1 - t) * (.10 - .26 * ragged(a / 2 / pi, 7, seed)))
        with b.at((0, daub + .10, r + .05)):        # grain hatch
            b.planks(.34, .42, OLD_TIMBER, board=.11, thick=.03, back=False)
            b.beam((-.21, .44, .03), (.21, .45, .03), TIMBER, size=(.07, .07))
            b.box((-.02, .20, .045), (.30, .05, .02), IRON, bevel=0, rot=(0, 0, 3))
        cone_thatch(b, (0, top - .10, 0), r + .15, 1.08)
    b.ladder((at[0] + .10, -.05, at[2] + r + .42), (at[0] + .02, 1.18, at[2] + r + .08), .30, rungs=5)


def cone_thatch(b, at, r, h, coats=3):
    """A round straw roof laid in skirts, tied off at the top."""
    seed = b.rng.random() * 9
    x, y, z = at
    for k in range(coats):
        t0, t1 = k / coats, min(1.0, (k + 1.3) / coats)
        r0, r1 = r * (1 - t0) ** .92 + .05, max(.05, r * (1 - t1))
        rows = [(y + h * t0 + .03, r0 * .72, r0 * .72), (y + h * t0 - .04, r0 * .98, r0 * .98), (y + h * t0 + .06, r0 + .03, r0 + .03),
                (y + h * (t0 + t1) / 2 + .05, (r0 + r1) / 2 + .05, (r0 + r1) / 2 + .05), (y + h * t1 + .05, r1, r1)]
        b.body([(*q, x, z) for q in rows], b.pick(THATCH), sides=18, crease=70, dent=(.03, .25), shape=lambda a, t, k=k: 1 + .03 * sin(4 * a + seed + 2 * k),
               lift=lambda a, t, k=k: -.10 * ragged(a / 2 / pi, 9, seed + k) * (t < .4))
        for i in range(int(2 * pi * r0 / .13)):
            a = (i + b.rng.random()) * .13 / r0
            out = Vector((sin(a), .7, cos(a)))
            b.card("moss", (x + sin(a) * r0 * .97, y + h * t0 + .05, z + cos(a) * r0 * .97), (sin(a) * .7 + b.vary(.2), -1, cos(a) * .7 + b.vary(.2)), .30, b.rng.uniform(.16, .30),
                   mix(tint(b.pick(THATCH, .14), 1.35), "#8a8371", .3), face=out, normal=out + Vector((0, .5, 0)), sway=.12, reach=0)
    b.lathe([(.10, y + h - .12), (.075, y + h), (.06, y + h + .10), (.13, y + h + .24), (.02, y + h + .27)], b.pick(HAY), center=(x, 0, z), sides=8, dent=(.02, .1), crease=60)
    b.ring((x, y + h + .10, z), .065, .018, ROPE, sides=8, tube=4)


def hurdle(b, path, height=.50):
    """A wattle fence: stakes with rods woven through them. path: [(x, z), ...]."""
    for (x0, z0), (x1, z1) in zip(path, path[1:]):
        a, c = Vector((x0, 0, z0)), Vector((x1, 0, z1))
        n = max(2, round((c - a).length / .27))
        side = (c - a).cross(Vector((0, 1, 0))).normalized()
        posts = [a + (c - a) * i / n + side * b.vary(.02) for i in range(n + 1)]
        lean = side * b.vary(.09)
        for p in posts:
            h = height * b.rng.uniform(1.05, 1.42)
            b.tube([p - Vector((0, .15, 0)), p + lean * h / height + Vector((b.vary(.03), h, 0))], [.030, .022], b.pick(OLD_TIMBER), sides=5, per=1)
        y, row = .05, 0
        while y < height:
            ends = (0, n) if y < height * .7 else sorted((b.rng.choice((0, 0, 1, 2)), b.rng.choice((n, n, n - 1, n - 3))))     # the top has frayed
            pts = [posts[i] + side * .034 * (1 if (i + row) % 2 else -1) + lean * y / height + Vector((0, y + b.vary(.014), 0)) for i in range(ends[0], ends[1] + 1)]
            if len(pts) > 2:
                pts = [pts[0] - (pts[1] - pts[0]) * .28] + pts + [pts[-1] + (pts[-1] - pts[-2]) * .3]
                b.tube(pts, b.rng.uniform(.018, .027), b.pick([M.bark("#6b5a45"), M.bark("#7d6b52"), M.bark("#584939")]), sides=4, per=2)
            y += .062
            row += 1


def field(b):
    """Ridge and furrow. The left strip is reaped and ploughed again, the rest stands ripe, laid flat in one place."""
    x0, x1, z0, z1, rows = .34, 2.98, -.42, 1.60, 9
    pitch, per, nz = (x1 - x0) / rows, 4, 7

    def ground(x, z):
        return .075 + .070 * cos(2 * pi * (x - x0) / pitch + pi) + .03 * rough((x, z, 3), .3)
    nx = rows * per
    top = [(x0 + (x1 - x0) * i / nx, z0 + (z1 - z0) * j / nz) for j in range(nz + 1) for i in range(nx + 1)]
    v = [(x + b.vary(.012), ground(x, z), z + b.vary(.03)) for x, z in top]
    f = [(j * (nx + 1) + i, j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i) for j in range(nz) for i in range(nx)]
    w = nx + 1
    rim = list(range(nx)) + [j * w + nx for j in range(nz)] + [nz * w + i for i in range(nx, 0, -1)] + [j * w for j in range(nz, 0, -1)]
    low = len(v)
    v += [(v[i][0], -.2, v[i][2]) for i in rim]
    m = len(rim)
    f += [(rim[i], rim[(i + 1) % m], low + (i + 1) % m, low + i) for i in range(m)] + [tuple(range(low, low + m))]
    b.solid(v, f, M.earth(SOIL), crease=70)

    reaped = 3            # rows
    for r in range(rows):
        x = x0 + (r + .5) * pitch
        z = z0 + .08
        while z < z1 - .04:
            flat = max(0.0, 1 - ((x - 2.45) ** 2 / .30 + (z - 1.15) ** 2 / .12))
            at = (x + b.vary(.06), ground(x, z) - .03, z)
            if r < reaped:
                if b.rng.random() < .55 and z < .35:
                    b.tuft(at, .20, "#8c7c5e", spray="moss", n=2, lean=.2, wide=1.0)
            elif b.rng.random() > .04:
                tall = (.92 + .16 * rough((x, z, 8), .5)) * b.rng.uniform(.88, 1.12)
                for k in range(4):
                    a = pi * k / 4 + b.vary(.4)
                    face = Vector((sin(a), .25, cos(a)))
                    way = Vector((b.vary(.16) - 1.3 * flat, 1, b.vary(.16) - .6 * flat))
                    b.card("wheat", Vector(at) + Vector((b.vary(.08), 0, b.vary(.08))), way, tall * .62, tall * b.rng.uniform(.9, 1.1), tint(b.rng.choice(WHEAT), b.rng.uniform(.85, 1.15)),
                           face=face, normal=(b.vary(.3), 1, .25), sway=.7 * (1 - flat), curl=tall * b.rng.uniform(.02, .16), reach=0, shelter=.12)
                b.tuft(at, .52 * (1 - .5 * flat), "#8a7858", spray="moss", n=2, lean=.3 + flat, wide=.9, shelter=.35, reach=0)
            z += b.rng.uniform(.15, .20)

    for x, z, s in ((.58, .02, 1.0), (.92, .28, .9)):       # sheaves stood up to dry
        for k in range(3):
            a = 2 * pi * k / 3 + z
            c, d = sin(a), cos(a)
            b.limb([((x + c * .13, .05, z + d * .13), .085 * s), ((x + c * .05, .40 * s, z + d * .05), .045 * s), ((x + c * .06, .56 * s, z + d * .06), .085 * s)], b.pick(HAY), sides=6, crease=70, dent=(.012, .08))
            b.tuft((x + c * .05, .36 * s, z + d * .05), .46 * s, WHEAT[2], spray="wheat", n=2, lean=.35, wide=.9)
        b.ring((x, .38 * s, z), .115 * s, .014, ROPE, sides=8, tube=4)
    plough(b, (.72, .10, 1.06))
    scarecrow(b, (2.02, .30, .45))
    b.tufts([(1.3, z1 + .10), (x1, z1 + .10)], 9, .24)
    b.tufts([(x1 + .04, 0), (x1 + .04, z1)], 7, .26, "#76794a")
    hurdle(b, [(1.20, z1 + .05), (x1 + .02, z1 + .05), (x1 + .03, z0 + .02)])


def plough(b, at):
    """An ard left standing in its furrow: beam, sole, iron share, two handles worn pale."""
    with b.at(at, rot=(3, 14, 4)):
        b.beam((0, .06, -.44), (0, .10, .34), TIMBER, size=(.10, .11), face=(0, 1, 0))
        b.limb([((0, .10, -.30), .045), ((.01, .42, -.05), .045), ((.02, .46, .30), .040), ((.03, .38, .66), .032)], b.pick(TIMBER), sides=6, crease=50)
        b.beam((0, .08, .12), (.01, .46, .16), OLD_TIMBER, size=(.06, .07))
        b.solid([(0, .16, .20), (-.09, .02, .24), (.09, .02, .24), (0, -.05, .58), (0, .10, .22)], [(0, 1, 3), (0, 3, 2), (1, 2, 3), (0, 2, 4), (0, 4, 1), (4, 2, 1)], M.metal("#4b4946"), crease=20)
        for s in (-1, 1):
            b.tube([(0, .10, -.34), (s * .10, .45, -.52), (s * .19, .74, -.66), (s * .20, .76, -.80)], [.032, .026, .022, .020], M.wood("#80694c"), sides=5, per=2)
        b.beam((-.12, .48, -.53), (.12, .49, -.53), OLD_TIMBER, size=(.035, .035))


def scarecrow(b, at):
    """Rags on a cross: a sack for a head, a split hat, straw at the cuffs, and a crow that knows better."""
    cloth, coat = M.cloth("#5a5346"), M.cloth("#5d3a30")
    with b.at(at, rot=(-3, 6, 5)):
        b.tube([(0, -.5, 0), (0, 1.62, 0)], .030, b.pick(TIMBER), sides=6, per=1)
        b.beam((-.62, 1.28, 0), (.64, 1.34, 0), OLD_TIMBER, size=(.05, .05))
        seed = 3.3
        b.body([(.62, .25, .19), (.85, .21, .16), (1.08, .19, .13), (1.30, .20, .12), (1.38, .08, .07)], coat, sides=12, crease=70, dent=(.02, .12),
               shape=lambda a, t: 1 + .10 * (1 - t) * sin(5 * a + seed), lift=lambda a, t: -.24 * ragged(a / 2 / pi, 7, seed) * (t < .1))
        for s in (-1, 1):
            b.limb([((s * .12, 1.31, 0), .085), ((s * .34, 1.29, .01), .078), ((s * .52, 1.24 + s * .03, .01), .090)], [cloth, coat], sides=7, crease=70, dent=(.015, .08))

            def hang(u, v, s=s):
                return s * (.16 + .36 * u), 1.27 - v * (.20 + .14 * ragged(u, 4, s)), .03 + .03 * sin(7 * u + 3 * v)
            b.sheet(hang, 5, 3, .012, coat)
            for k in range(3):
                b.card("moss", (s * .50, 1.27 + s * .03, 0), (s, b.vary(.5), b.vary(.6)), .16, .24, "#a08f5c", sway=.3, reach=0)
        b.ball((.01, 1.53, .02), (.115, .145, .12), M.cloth("#94845f"), sides=9, rows=6, dent=(.015, .1), rot=(8, 0, 8))
        for x in (-.04, .05):
            b.ball((x, 1.56, .128), (.018, .022, .012), M.plain("#1b1713"), sides=5, rows=4)
        b.box((.01, 1.47, .125), (.08, .012, .01), M.plain("#1b1713"), rot=(0, 0, 9), bevel=0)
        b.ring((0, 1.40, .01), .075, .020, ROPE, sides=9, tube=4)
        with b.at((.02, 1.62, .01), rot=(-6, 0, 10)):
            b.lathe([(.27, -.03), (.26, 0), (.14, .025), (.12, .10), (.07, .20), (.01, .23)], M.straw("#83704a"), sides=11, crease=50, dent=(.02, .12),
                    shape=lambda a, t: 1 - (.22 * ragged(a / 2 / pi, 6, 1.7) if t < .25 else 0))
            b.ring((0, .045, 0), .135, .014, M.cloth("#6a3a30"), height=.04, sides=11, tube=4)
        with b.at((-.44, 1.32, 0), rot=(0, -50, 0)):        # the crow
            black = M.plain("#1f2024")
            b.limb([((0, .07, -.13), .018), ((0, .10, -.04), .055), ((0, .15, .05), .048), ((0, .20, .09), .038), ((0, .20, .13), .020), ((0, .185, .185), .005)], black, sides=7, crease=60)
            b.plate([(-.03, 0), (.03, 0), (.022, .13), (-.022, .13)], .012, black, at=(0, .085, -.10), rot=(-105, 0, 0), bevel=0)


@model("buildings/farm.glb")
def farm():
    b = Build(17)
    with b.at((BARN_X, 0, 0)):
        barn(b)
    granary(b, (.74, 0, -1.16))
    heap(b, (2.24, 0, -1.26), .66, 1.55, count=90, sharp=.85)         # the rick, built round a pole
    b.tube([(2.24, 1.3, -1.26), (2.28, 1.92, -1.28)], [.035, .025], b.pick(OLD_TIMBER), sides=5, per=1)
    b.tube([(2.40, 1.52, -1.13), (2.29, 1.60, -1.12), (2.12, 1.54, -1.16)], .014, ROPE, sides=4)
    heap(b, (.02, 0, .62), .36, .50, count=34, sharp=.9)
    fork(b, (.05, .30, .70), (-.10, 1.55, .52))
    b.tufts([(BARN_X - W / 2 - .05, FRONT), (BARN_X - W / 2 - .05, BACK), (.9, -1.75)], 16, .30)
    field(b)
    return b
