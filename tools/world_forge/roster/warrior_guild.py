"""Warriors' Guild: a scarred drill hall. A tall tiled gable between two stubby towers, its yard full of hacked things."""
from contextlib import contextmanager
from math import cos, pi, radians, sin

from kit import DARK_STONE, GLOW, IRON, M, OLD_TIMBER, PLASTER, ROPE, SHINGLE, STONE, TIMBER, Build, Matrix, Vector, ragged
from roster import model

W, BACK, FRONT = 2.60, -1.80, 1.22      # the hall, outside of its walls
EAVE, TOP = 1.95, 4.02
OVER, LOW = 1.48, 1.80                  # where the roof ends: half width and height
TOWER_X, TOWER_Z, R = 1.62, .40, .55

RED = M.cloth("#7e2b24")
RED_WOOD = [M.wood(c) for c in ("#6e2f27", "#61291f", "#7a382c")]
BONE_CLOTH = M.cloth("#a3977c")
STEEL = M.metal("#8d9395")
RUST = M.metal("#6b4a38")
STRAW = M.straw("#94814f")
WALL = STONE + DARK_STONE[:3]
TILES = [M.clay(c) for c in ("#6f4334", "#7b4d3b", "#5f3b30", "#84573f", "#6a4a3c", "#543a32")]


@contextmanager
def laid(b, at, way, flat):
    """A space for a weapon: its length (+Z) runs along ``way``, its flat side looks along ``flat``."""
    z = Vector(way).normalized()
    x = Vector(flat)
    x = (x - z * x.dot(z)).normalized()
    y = z.cross(x)
    with b.at(at, matrix=Matrix((x, y, z)).transposed().to_4x4()):
        yield


def rod(b, start, end, r, color):
    b.limb([(tuple(start), r), (tuple(end), r)], color, sides=4, crease=30)


def sword(b, at, way, flat=(0, 0, 1), length=1.1, k=1.0):
    """``at``: middle of the grip. k: how much too big for a man it is."""
    with laid(b, at, way, flat), b.at(scale=k):
        b.limb([((0, 0, -.13), .022), ((0, 0, .10), .024)], M.leather("#3f2c20"), sides=6)
        b.ball((0, 0, -.16), .038, IRON, sides=6, rows=4)
        b.box((0, 0, .12), (.045, .30, .045), IRON, bevel=.008)
        with b.at((0, 0, .13)):
            b.blade(length / k, .10, .022, STEEL, point=.12, chipped=.018)


def spear(b, foot, way, length=1.9):
    foot, way = Vector(foot), Vector(way).normalized()
    b.beam(foot, foot + way * length, OLD_TIMBER, size=(.045, .045), bow=.008)
    with laid(b, foot + way * (length - .04), way, (.3, 0, 1)):
        b.lathe([(.030, 0), (.022, .10)], IRON, rot=(90, 0, 0), sides=6)
        b.blade(.30, .10, .02, STEEL, point=.6)


def axe(b, at, way, flat=(0, 0, 1), length=.95, k=1.0):
    """``at``: the butt of the haft. The edge is on its left, seen from ``flat``."""
    with laid(b, at, way, flat):
        b.beam((0, 0, 0), (0, 0, length), TIMBER, size=(.05, .045), bow=.01)
        with b.at((0, 0, length - .13), rot=(0, 90, 90), scale=k):
            b.plate([(.03, -.07), (.03, .07), (-.12, .10), (-.27, .19), (-.30, .03), (-.27, -.15), (-.12, -.06)], .03, STEEL, bevel=.012)


def round_shield(b, at, r, colors, rot=(0, 0, 0)):
    """Boards, a dented boss and a rim that somebody has been hitting."""
    bites = {b.rng.randrange(14): b.rng.uniform(.72, .88) for _ in range(3)}
    rim = [(r * bites.get(k, 1) * sin(2 * pi * k / 14), r * bites.get(k, 1) * cos(2 * pi * k / 14)) for k in range(14)]
    with b.at(at, rot):
        b.plate(rim, .035, b.pick(colors), dome=.05, bevel=0)
        for x in (-.36, .02, .40):      # gaps between the boards
            b.box((x * r, 0, .036), (.014, 1.6 * r * (1 - abs(x) * .5), .012), M.wood("#241a14"), bevel=0)
        b.ring((0, 0, .012), r * .97, .016, RUST, rot=(90, 0, 0), sides=14, tube=4, dent=(.02, .12))
        b.ball((0, 0, .06), (r * .24, r * .24, .07), STEEL, sides=8, rows=5, dent=(.012, .08))


def heater(b, at, wide, tall, rot=(0, 0, 0)):
    """The guild's shield: red, a pale cross, an iron rim; hacked and mended."""
    half = [(0, -.55), (.20, -.38), (.37, -.12), (.46, .16), (.48, .43), (.24, .47)]
    edge = [(x * wide, y * tall) for x, y in half + [(0, .43)] + [(-x, y) for x, y in half[:0:-1]]]
    edge[4] = (edge[4][0] * .86, edge[4][1] * .88)      # a corner is gone
    cross = [(-.05, -.40), (.05, -.40), (.045, .02), (.33, -.02), (.36, .16), (.045, .13), (.07, .40), (-.07, .40), (-.045, .13), (-.36, .18), (-.33, 0), (-.045, .02)]
    with b.at(at, rot):
        b.plate([(x * 1.09, y * 1.07) for x, y in edge], .05, RUST, at=(0, 0, -.03), dome=.08, bevel=.012)
        b.plate(edge, .05, RED_WOOD[0], dome=.11, bevel=.01)
        b.plate([(x * wide, y * tall) for x, y in cross], .02, M.wood("#a5977b"), at=(0, 0, .055), rot=(0, 0, 2), dome=.10, bevel=0)
        b.ball((0, .05 * tall, .12), (.085, .085, .06), STEEL, sides=9, rows=5, dent=(.014, .08))
        for x, y, a in ((.25, .27, 40), (-.19, -.17, -35)):         # sword cuts
            b.box((x * wide, y * tall, .075), (.17, .014, .03), M.wood("#2c1713"), rot=(0, 0, a), bevel=0)


def arrow(b, at, way):
    at, way = Vector(at), Vector(way).normalized()
    rod(b, at, at + way * .46, .013, M.wood("#8a7350"))
    for turn in ((1, 0, .2), (0, 1, .2)):
        side = way.cross(Vector(turn)).normalized() * .045
        a, c = at + way * .33, at + way * .48
        b.solid([a, a + side, c + side, c, c - side, a - side], [(0, 1, 2, 3), (0, 3, 4, 5)], M.cloth("#9b8f78"))


def war_banner(b, at, wide, long, yaw=0):
    """Faded red with the guild's pale cross, the hem in rags."""
    seed = b.rng.random() * 9

    def hang(u, v):
        return (u - .5) * wide * (1 - .06 * v), -v * long * (1 - .30 * ragged(u, 5, seed)), .10 * v * sin(5.5 * u + seed) * .5 + .05 * v

    def dye(u, v):
        return int(.40 < u < .60 and .2 < v < .8 or .20 < u < .80 and .33 < v < .45)
    with b.at(at, rot=(0, yaw, 0)):
        b.sheet(hang, 10, 7, .012, [RED, BONE_CLOTH], colors=dye, dirt=1.4)
        b.beam((-wide / 2 - .10, .02, 0), (wide / 2 + .10, .04, 0), TIMBER, size=(.07, .07))


def merlon(b, wide, tall, thick):
    """Three or four rough blocks; the top one has worn or fallen."""
    y = 0
    for hh, split in ((tall * .52, b.rng.uniform(-.12, .12)), (tall * .48, None)):
        ends = (-wide / 2, wide * split, wide / 2) if split is not None else (-wide / 2, wide / 2)
        for x0, x1 in zip(ends, ends[1:]):
            b.box(((x0 + x1) / 2, y + hh / 2, b.vary(.015)), (x1 - x0 - .012, hh - .012, thick * b.rng.uniform(.9, 1.06)), b.pick(WALL), rot=(b.vary(2), b.vary(3), b.vary(3)),
                  bevel=.028, dent=(.02, .2))
        y += hh


def tower(b, side, height, merlons):
    """A squat drum on a splayed foot. merlons: degrees round from the front where one still stands."""
    x, z = side * TOWER_X, TOWER_Z

    def inside(sx, sy, _):
        return abs(sx) < W / 2 - .02 and sy < 2.2
    b.courses(b.circle(R + .07, 12, (x, z)), -.24, .34, DARK_STONE, course=.29, length=.46, batter=.04, proud=.07, skip=inside)
    b.courses(b.circle(R, 12, (x, z)), .32, height, WALL, course=.29, length=.46, proud=.06, skip=inside)
    b.courses(b.circle(R + .09, 12, (x, z)), height, height + .18, WALL, course=.18, length=.30, proud=.04)
    for i in range(6):          # the fighting floor, boards on joists
        d = -.40 + i * .16
        half = (.52 ** 2 - d * d) ** .5
        b.beam((x + d, height + .20, z - half), (x + d + b.vary(.02), height + .20, z + half), OLD_TIMBER, size=(.15, .05), face=(0, 1, 0), bow=.01)
    for a in merlons:
        q = radians(a * side)
        with b.at((x + sin(q) * (R - .03), height + .17, z + cos(q) * (R - .03)), rot=(0, a * side, 0)):
            merlon(b, .34, b.rng.uniform(.34, .44), .24)


def slit(b, at, yaw):
    """An arrow loop with a light behind it."""
    with b.at(at, rot=(0, yaw, 0)):
        b.box((0, 0, .02), (.20, .62, .10), M.plain("#15120f"), bevel=0)
        b.box((0, 0, .055), (.085, .46, .06), GLOW, bevel=0)
        for s in (-1, 1):
            b.box((s * .115, 0, .06), (.10, .62, .12), b.pick(STONE), rot=(0, 0, b.vary(3)), bevel=.02)
        b.box((0, .36, .06), (.40, .13, .14), b.pick(STONE), rot=(0, 0, b.vary(4)), bevel=.02)
        b.box((0, -.36, .07), (.38, .10, .16), b.pick(STONE), rot=(0, 0, b.vary(4)), bevel=.02)


def doorway(b):
    """Double doors, red once, under an arch of rough wedges."""
    wide, high, arch = 1.10, 1.66, .34
    with b.at((0, .10, FRONT + .02)):
        def top(x):
            return high - arch * abs(x / wide * 2) ** 2.2
        b.box((0, high / 2 - .1, -.07), (wide + .5, high + .3, .04), M.wood("#15110d"), bevel=0)
        for s in (-1, 1):
            b.beam((s * (wide / 2 + .07), -.05, .02), (s * (wide / 2 + .06), high - arch + .05, .02), TIMBER, size=(.13, .15))
        for i in range(8):
            x0, x1 = (i - 4) * wide / 8 + .006, (i - 3) * wide / 8 - .006
            low = .02 + b.rng.random() ** 3 * .10
            b.plate([(x0, low), (x1, low + b.vary(.015)), (x1, top(x1)), (x0, top(x0))], .06, b.pick(RED_WOOD, .16), at=(0, 0, b.rng.random() * .014), bevel=.006, grain="y")
        b.box((.01, high * .47, .045), (.06, high * .94, .05), b.pick(TIMBER), bevel=.008)
        for s in (-1, 1):
            for y in (.34, 1.12):
                b.box((s * .30, y, .05), (.46, .085, .03), IRON, rot=(0, 0, b.vary(2)), bevel=.006)
                for i in range(2):
                    b.box((s * (.16 + .26 * i), y, .068), (.045, .045, .03), IRON, rot=(0, 0, 45), bevel=0)
            b.ring((s * .13, .74, .075), .07, .014, IRON, rot=(90, 0, 0), sides=9, tube=4)
        b.box((-.28, .60, .06), (.50, .13, .035), b.pick(OLD_TIMBER), rot=(0, 0, 24), bevel=.006)       # mended after a kick
        # Jambs and wedges.
        w = wide / 2 + .13
        for s in (-1, 1):
            y = -.12
            for i, h in enumerate((.36, .30, .38, .30)):
                b.box((s * (w + .12 + .03 * (i % 2)), y + h / 2, .03), (.24 + .07 * (i % 2), h - .015, .24), b.pick(STONE), rot=(0, b.vary(3), b.vary(2)), bevel=.03, dent=(.02, .2))
                y += h
        n = 9
        for i in range(n):
            a = pi * (i + .5) / n
            rise = .60 if i != n // 2 else .66
            b.box((cos(a) * (w + .10), 1.22 + sin(a) * rise, .04), (.24, .30 if i != n // 2 else .36, .24 if i != n // 2 else .30), b.pick(STONE), rot=(0, 0, a * 180 / pi - 90 + b.vary(3)),
                  taper=(1.25, 1), bevel=.028, dent=(.02, .2))
    b.slab((0, -.06, FRONT + .30), (1.62, .17, .60), STONE[0])
    b.box((.05, -.05, FRONT + .52), (1.30, .16, .34), STONE[3], rot=(2, 3, 0), bevel=.03, dent=(.03, .3))


def half_at(y):
    """Half the width under the roof at height ``y``."""
    return OVER * (TOP - y) / (TOP - LOW)


def gable(b, z, face):
    """Daub and heavy timber over the stone. face: 1 front, -1 back."""
    with b.at((0, EAVE + .06, z), rot=(0, 0 if face > 0 else 180, 0)):
        b.plaster(2 * half_at(EAVE + .2) - .12, .14, PLASTER, gable=TOP - EAVE - .38, fallen=.13, step=.17 if face > 0 else .34)
    f = z + face * .03

    def stick(x0, y0, x1, y1, size=.15, out=0.0):
        b.beam((x0, y0, f + face * out), (x1, y1, f + face * out), TIMBER, size=(size, .13), bow=.03)
    stick(-1.40, EAVE + .02, 1.40, EAVE + .05, .22, .05)
    stick(0, EAVE + .1, .03, TOP - .2)
    stick(-half_at(3.02) + .02, 3.02, half_at(3.02) - .02, 3.0)
    for s in (-1, 1):
        stick(s * 1.12, EAVE + .1, s * .34, 2.95, .13)
        if face > 0:
            stick(s * .62, EAVE + .1, s * .72, 2.55, .12)


SAG = .12


def on_roof(side, u, v, lift=0.0):
    """A point on the tiles. u: 0 at the front to 1 at the back, v: 0 at the eave to 1 at the ridge."""
    z0, z1 = FRONT + .30, BACK - .22
    normal = Vector((side * (TOP - LOW), OVER, 0)).normalized()
    return Vector((side * OVER * (1 - v), LOW + (TOP - LOW) * v - SAG * sin(pi * u) * (.35 + .65 * v), z0 + (z1 - z0) * u)) + normal * lift


def patch(b, side, u0, u1, v0, v1, colors, kind, lift=.06, **kw):
    """A mended place: whatever was to hand, laid over the tiles."""
    corners = [on_roof(side, u, v, lift + dv) for u, v, dv in ((u0, v0, .02), (u1, v0, .02), (u1, v1, 0), (u0, v1, 0))]
    if side < 0:
        corners = [corners[i] for i in (1, 0, 3, 2)]
    b.slope(*corners, colors, kind=kind, sag=.01, bed=False, **kw)


def roof(b):
    front, back = FRONT + .30, BACK - .22
    for side, seed in ((1, 2), (-1, 6)):
        ends = (front, back) if side > 0 else (back, front)
        b.slope(*((side * OVER, LOW, z) for z in ends), *((0, TOP, z) for z in ends[::-1]), TILES, kind="clay", size=(.29, .57), sag=SAG, seed=seed, missing=.035, slip=.06)
    b.ridge((0, TOP + .03, back - .02), (0, TOP + .03, front + .02), TILES, kind="clay", sag=SAG, size=.16)
    patch(b, 1, .20, .43, .40, .74, OLD_TIMBER, "plank", size=(.17, 9))
    patch(b, -1, .34, .62, .46, .80, SHINGLE, "shingle", size=(.20, .34))
    patch(b, -1, .06, .20, .12, .42, OLD_TIMBER, "plank", size=(.15, 9))
    for side, u, v, way in ((1, .10, .62, (.5, .8, .5)), (1, .52, .55, (.8, .9, .3)), (1, .60, .33, (.7, .7, .6)), (-1, .22, .70, (-.4, .8, .5)), (-1, .28, .55, (-.7, .9, .2))):
        arrow(b, on_roof(side, u, v), way)
    # Barge boards run on past the ridge and cross like the swords below them.
    for z in (front, back):
        for s in (-1, 1):
            zz = z + s * .035
            b.beam((s * (OVER + .03), LOW - .13, zz), (-s * .08, TOP + .10, zz), TIMBER, size=(.06, .22), face=(0, 1, 0), bow=.01)
            b.limb([((s * .06, TOP - .12, zz), (.035, .11)), ((-s * .20, TOP + .26, zz), (.035, .09)), ((-s * .30, TOP + .44, zz), (.03, .06)), ((-s * .30, TOP + .56, zz), (.02, .015))],
                   TIMBER[1], sides=4, front=(0, 1, 0), crease=30)
    for s in (-1, 1):           # purlin ends
        b.beam((s * .82, 2.72, FRONT - .1), (s * .82, 2.70, front + .10), TIMBER, size=(.13, .13), bow=0)


def louvre(b, z):
    """Where the smoke of the hall's fire gets out: a slatted box astride the ridge."""
    with b.at((0, TOP - .30, z), rot=(0, 3, 2)):
        for x in (-.20, .20):
            for q in (-.26, .26):
                b.beam((x, 0, q), (x, .50, q), TIMBER, size=(.07, .07), bow=0)
        b.box((0, .28, 0), (.32, .40, .46), M.plain("#17130f"), bevel=0)
        for s in (-1, 1):
            for i in range(3):
                b.box((s * .20, .20 + i * .12, 0), (.03, .11, .56), b.pick(OLD_TIMBER), rot=(0, 0, s * 24), bevel=0)
                b.box((0, .20 + i * .12, s * .26), (.42, .11, .03), b.pick(OLD_TIMBER), rot=(-s * 24, 0, 0), bevel=0)
            ends = (.42, -.42) if s > 0 else (-.42, .42)
            b.slope(*((s * .36, .44, q) for q in ends), *((0, .74, q) for q in ends[::-1]), SHINGLE, kind="plank", size=(.14, 9), sag=.02)


def brazier(b, at):
    """A fire basket on three legs."""
    with b.at(at):
        for k in range(3):
            a = 2 * pi * k / 3 + .4
            rod(b, (.20 * sin(a), 0, .20 * cos(a)), (.10 * sin(a), .30, .10 * cos(a)), .024, RUST)
        for k in range(6):
            a = 2 * pi * k / 6
            rod(b, (.10 * sin(a), .27, .10 * cos(a)), (.20 * sin(a), .54, .20 * cos(a)), .018, RUST)
        b.ring((0, .28, 0), .11, .016, RUST, sides=8, tube=4)
        b.ring((0, .50, 0), .19, .018, RUST, sides=8, tube=4)
        for k in range(4):
            b.boulder((b.vary(.08), .32 + .03 * k, b.vary(.08)), .13, M.glass("#8a3a18") if k % 2 else M.plain("#231c18"), faces=6, detail=0)
        for k in range(3):
            b.log((b.vary(.05), .34, b.vary(.05)), (b.vary(.14), .66, b.vary(.14)), .035, "#3a2c22", sides=5)
        b.fire((0, .46, 0), "basket")


def pell(b, at):
    """The training post: a man of straw and sacking on a stake, much killed."""
    with b.at(at, rot=(3, 14, -4)):
        b.beam((0, -.25, 0), (0, 1.62, 0), OLD_TIMBER, size=(.13, .13))
        b.beam((-.52, 1.18, .02), (.50, 1.24, .02), OLD_TIMBER, size=(.09, .09))
        for x, z in ((.34, 0), (-.34, 0), (0, .32)):
            b.beam((x, 0, z), (x * .12, .42, z * .12), OLD_TIMBER, size=(.07, .07))
        b.body([(.50, .13, .13), (.62, .20, .19), (.85, .24, .21), (1.10, .26, .20), (1.28, .17, .16), (1.33, .09, .09)], STRAW, sides=11, dent=(.05, .16), crease=70)
        b.sheet(lambda u, v: ((u - .5) * .50, 1.27 - v * (.52 - .22 * ragged(u, 4, 3)), .24 - .10 * (2 * u - 1) ** 2 + .02 * sin(9 * u)), 7, 5, .015, M.cloth("#7b6a4c"), dirt=1.5)
        for y, r in ((.66, .22), (1.02, .27)):
            b.ring((0, y, 0), (r, r * .88), .022, ROPE, rot=(b.vary(6), 0, b.vary(6)), sides=11, tube=4)
        b.ball((.02, 1.50, .02), (.14, .17, .15), M.cloth("#8a7a5b"), sides=8, rows=6, dent=(.03, .12))
        with b.at((.02, 1.52, .02), rot=(-6, 0, 9)):
            b.lathe([(.19, 0), (.185, .10), (.14, .20), (.03, .27)], STEEL, sides=10, dent=(.012, .12))
            b.ring((0, .01, 0), .19, .018, RUST, sides=9, tube=4)
        for _ in range(26):
            a, y = b.rng.random() * 6.3, b.rng.choice((.50, .55, .80, 1.05, 1.31))
            out = Vector((sin(a), -.5 if y < .7 else .2, cos(a)))
            b.card("hay", Vector((.16 * sin(a), y, .15 * cos(a))), out, .16, .26, "#8a7b56", face=(cos(a), .6, -sin(a)), normal=out + Vector((0, .6, 0)), sway=.1, reach=0)
        for s in (-1, 1):       # straw hands
            for _ in range(5):
                b.card("hay", (s * .44, 1.21, .02), (s, b.vary(.6), b.vary(.6)), .14, .24, "#8a7b56", normal=(0, 1, .4), sway=.1, reach=0)
        round_shield(b, (.44, 1.12, .12), .27, RED_WOOD, (0, 12, 0))
        axe(b, (-.60, 1.28, .52), (.68, -.28, -.28), (.2, .9, .3), .72, .8)


def grindstone(b, at, yaw):
    with b.at(at, rot=(0, yaw, 0)):
        for x in (-.16, .16):
            for z in (-.30, .30):
                b.beam((x, -.1, z), (x, .56, z * .25), TIMBER, size=(.085, .085))
            b.beam((x, .50, -.34), (x, .50, .34), TIMBER, size=(.08, .08))
        b.lathe([(.05, -.055), (.29, -.055), (.31, -.03), (.30, .03), (.29, .055), (.05, .055)], M.stone("#8d8271"), center=(0, .54, 0), rot=(0, 0, 90), sides=15, dent=(.012, .15))
        rod(b, (-.26, .54, 0), (.32, .54, 0), .028, RUST)
        rod(b, (.32, .54, 0), (.32, .36, .05), .024, RUST)
        rod(b, (.30, .36, .05), (.44, .36, .05), .03, OLD_TIMBER[2])
        b.box((0, .20, 0), (.24, .14, .46), OLD_TIMBER[1], bevel=.02)
        b.box((0, .265, 0), (.18, .02, .38), M.plain("#27333a"), bevel=0)


def weapon_rack(b, at, yaw):
    with b.at(at, rot=(0, yaw, 0)):
        for x in (-.56, .56):
            b.beam((x, -.2, 0), (x + b.vary(.04), 1.10, -.05), TIMBER, size=(.10, .10))
            b.beam((x, 0, .26), (x, .42, 0), TIMBER, size=(.07, .07))
        b.beam((-.68, .98, 0), (.68, 1.02, 0), TIMBER, size=(.10, .09))
        b.beam((-.66, .30, .05), (.66, .27, .05), TIMBER, size=(.09, .09))
        for x, lean in ((-.42, -.06), (-.24, .02), (.40, .10)):
            spear(b, (x, .02, .22), (lean, 1, -.17), b.rng.uniform(1.65, 1.95))
        sword(b, (-.04, 1.12, .10), (.02, -1, .05), length=.72)
        axe(b, (.20, .06, .18), (.03, 1, -.10), length=1.02)


def aisles(b):
    """Low lean-tos down both sides: a stone store on the left, an open shed on the right."""
    b.courses([(-1.25, BACK + .10), (-2.0, BACK + .10), (-2.0, -.10)], -.22, 1.12, WALL, closed=False, course=.30, length=.52)
    b.slope((-2.20, 1.04, BACK - .06), (-2.20, 1.04, .10), (-1.26, 1.76, .10), (-1.26, 1.76, BACK - .06), OLD_TIMBER, kind="plank", sag=.03)
    for z in (-.35, -1.02, -1.72):
        b.beam((2.02, -.25, z), (2.02 + b.vary(.05), 1.14, z), OLD_TIMBER, size=(.13, .13))
    b.beam((2.02, 1.12, .05), (2.02, 1.10, BACK), OLD_TIMBER, size=(.13, .12))
    b.slope((2.20, 1.06, .10), (2.20, 1.06, BACK - .06), (1.26, 1.76, BACK - .06), (1.26, 1.76, .10), OLD_TIMBER, kind="plank", sag=.05)
    b.firewood((1.66, 0, -1.40), .62, .36, .5, rot=(0, 90, 0))


def pennant(b, foot, height):
    """A torn red streamer on a crooked pole, blowing away to the left."""
    x, y, z = foot
    b.beam(foot, (x - .05, y + height, z), OLD_TIMBER, size=(.06, .06))

    def fly(u, v):
        wide = .36 * (1 - .55 * u) * (1 - .3 * ragged(v, 3, 5) * u)
        return x - .05 - .78 * u * (1 - .22 * ragged(v, 3, 2)), y + height - .06 - .10 * u * u - v * wide, z + .10 * u * sin(6 * u + 1.5 * v)
    b.sheet(fly, 8, 4, .012, RED, dirt=1.4)


@model("buildings/warrior_guild.glb")
def warrior_guild():
    b = Build(11)

    def hidden(x, y, z):        # behind the towers and the left-hand store
        return abs(x) > W / 2 - .05 and (-.12 < z < .92 or x < 0 and y < 1.1 and z < .1)
    b.courses(b.rect(W, FRONT - BACK, (0, (FRONT + BACK) / 2)), -.24, EAVE, WALL, course=.32, length=.60, proud=.06,
              holes=[(W / 2 - .74, -.3, W / 2 + .74, 1.70)], skip=hidden)
    doorway(b)
    gable(b, FRONT + .10, 1)
    gable(b, BACK - .02, -1)
    roof(b)
    louvre(b, -.95)
    aisles(b)

    tower(b, -1, 2.42, (-52, 0, 52, 104, 156))
    tower(b, 1, 2.08, (0, 52, 156))
    slit(b, (-TOWER_X - .40, 1.55, TOWER_Z + .37), -48)
    slit(b, (TOWER_X + .40, 1.35, TOWER_Z + .37), 48)
    for a, h in ((84, .52), (100, .62), (116, .48), (132, .58)):        # stakes where the wall was knocked down
        q = radians(a)
        x, z = TOWER_X + sin(q) * (R + .02), TOWER_Z + cos(q) * (R + .02)
        b.log((x, 1.98, z), (x + b.vary(.03), 2.24 + h, z + b.vary(.03)), .065, "#6a5843", cut="#7d684c", sides=6)
    brazier(b, (TOWER_X, 2.30, TOWER_Z))
    pennant(b, (-TOWER_X - .10, 2.5, TOWER_Z - .1), 1.65)
    war_banner(b, (-TOWER_X - .10, 2.20, TOWER_Z + R + .12), .64, 1.35, -7)
    war_banner(b, (TOWER_X + .10, 1.96, TOWER_Z + R + .12), .64, 1.20, 7)

    # The crest over the door, and the shields of men who no longer need them.
    for s in (-1, 1):
        sword(b, (-s * .78, 2.04, FRONT + .24 + .03 * s), (s * 1.0, 1, 0), length=1.35, k=2.0)
    heater(b, (0, 2.36, FRONT + .32), .74, .82, rot=(-8, 0, -3))
    for side, a, y, colors in ((-1, 27, 2.52, RED_WOOD), (-1, -26, 2.48, OLD_TIMBER), (1, -26, 2.16, OLD_TIMBER)):
        q = radians(a)
        round_shield(b, (side * TOWER_X + sin(q) * (R + .17), y, TOWER_Z + cos(q) * (R + .17)), .22, colors, (-8, a, b.vary(40)))
    round_shield(b, (-2.07, .70, -.62), .24, RED_WOOD, (0, -90, 30))
    for s in (-1, 1):
        b.lantern((s * .84, 1.50, FRONT + .24), .26)
        rod(b, (s * .84, 1.75, FRONT), (s * .84, 1.77, FRONT + .32), .02, IRON)

    pell(b, (-1.54, 0, 1.47))
    weapon_rack(b, (1.44, 0, 1.22), 4)
    grindstone(b, (1.84, 0, 1.52), 62)
    b.tufts([(-1.30, BACK - .08), (1.30, BACK - .08)], 10, .30)
    b.tufts([(-2.05, BACK), (-2.10, -.10)], 9, .30)
    b.tufts([(-2.10, 1.0), (-1.9, 1.15)], 3, .26)
    b.tufts([(2.10, .75), (2.15, -.1)], 5, .28)
    return b
