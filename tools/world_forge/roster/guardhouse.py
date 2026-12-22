"""The guardhouse: a squat stone garrison post, a round watchtower with a fire on top, a crenellated door bay, a faded red roof.

A person is about 2.05 of these metres tall.
"""
from math import atan2, cos, pi, sin

from kit import BRASS, DARK_STONE, GLOW, IRON, M, OLD_TIMBER, ROPE, STONE, TIMBER, Build, Vector
from roster import model
from roster.temple import block, voussoirs

WALL = STONE + DARK_STONE[:3]
CORE = M.masonry("#67625a")
RED_ROOF = [M.wood(c) for c in ("#5f3024", "#552b21", "#6a3a2a", "#4e352a", "#5d4434", "#5e3026")]
RED = "#75291f"
STEEL = M.metal("#8b9092")

LEFT, RIGHT, FRONT, BACK = -1.15, 1.38, 1.24, -1.75     # the house's walls
EAVE, TOP, MID = 1.62, 2.98, -.28                       # roof: eave height, ridge height, where the ridge runs
BAY = 1.50                                              # face of the door bay
TX, TZ, TR = -1.27, .66, .60                            # the tower
DECK = 2.42


def merlons(b, path, y, *, height=.38, width=.30, gap=.20, thick=.18, gone=()):
    """Battlements of two or three stones each on a wall top along [(x, z), ...]; the ones in ``gone`` have lost their upper stones."""
    k = 0
    for (x0, z0), (x1, z1) in zip(path, path[1:]):
        run = Vector((x1 - x0, 0, z1 - z0))
        n = max(1, round((run.length + gap) / (width + gap)))
        yaw = atan2(-run.z, run.x) * 180 / pi
        for i in range(n):
            c = Vector((x0, y, z0)) + run * ((i + .5) / n)
            with b.at(tuple(c), rot=(0, yaw + b.vary(3), 0)):
                cut = width * b.rng.uniform(.40, .60)
                for a, e in ((0, cut), (cut, width)):
                    block(b, ((a + e - width) / 2, 0, 0), (e - a - .008, height * .48, thick), WALL, bevel=.016)
                if k not in gone:
                    block(b, (0, height * .47, 0), (width * .98, height * .38, thick * .96), WALL, bevel=.018, wear=.09)
                    block(b, (0, height * .83, 0), (width * 1.14, height * .20, thick * 1.24), WALL, bevel=.022, wear=.20, rot=(b.vary(4), b.vary(5), b.vary(5)))
            k += 1


def house(b):
    path = [(LEFT, FRONT), (RIGHT, FRONT), (RIGHT, BACK), (LEFT, BACK)]
    b.courses(path, -.25, EAVE, WALL, course=.27, length=.50, proud=.06, batter=.025, core=CORE,
              skip=lambda x, y, z: (z > FRONT - .1 and -.5 < x < .5) or (x < LEFT + .1 and z > 0))
    # Right gable: old boards over the stonework.
    for side, x in ((1, RIGHT - .06), (-1, LEFT + .06)):
        with b.at((x, 0, MID), rot=(0, 90 * side, 0)):
            half = FRONT - MID
            b.plate([(-half, EAVE), (half, EAVE), (.02, TOP - .08), (-.02, TOP - .08)], .10, M.wood("#2b221a"), bevel=0)
            n = 9
            for i in range(n):
                x0, x1 = -half + 2 * half * i / n, -half + 2 * half * (i + 1) / n
                tall = (TOP - EAVE) * (1 - abs(x0 + x1) / 2 / half) - .10
                if tall > .1 and not (side > 0 and i == 6):
                    b.box(((x0 + x1) / 2, EAVE + tall / 2 - .03, .075), (x1 - x0 - .012, tall + b.vary(.05), .035), b.pick(OLD_TIMBER), rot=(0, 0, b.vary(1.2)), bevel=0, grain="y")
            b.beam((-half + .14, EAVE - .06, .09), (half - .14, EAVE - .04, .09), TIMBER, size=(.15, .12))
    # Roof: shingles once stained red, mended with whatever boards there were.
    lo, hi, zf, zb = LEFT - .10, RIGHT + .17, FRONT + .11, BACK - .15
    fall = (TOP - EAVE + .12) / (FRONT + .11 - MID)
    b.slope((lo, EAVE - .12, zf), (hi, EAVE - .12, zf), (hi, TOP, MID), (lo, TOP, MID), RED_ROOF, size=(.18, .34), sag=.09, missing=.035, slip=.05, seed=4)
    b.slope((hi, EAVE - .10, zb), (lo, EAVE - .10, zb), (lo, TOP, MID), (hi, TOP, MID), RED_ROOF, size=(.30, .56), sag=.09, seed=8)
    b.ridge((lo - .02, TOP + .02, MID), (hi + .02, TOP + .02, MID), RED_ROOF, size=.15, sag=.09)
    for z in (zf, zb):
        b.beam((hi - .02, EAVE - .20, z), (hi - .02, TOP - .06, MID), TIMBER, size=(.05, .16), face=(0, 1, 0), bow=.012)
    for i in range(3):          # three odd boards nailed over a hole
        x, z = .72 + i * .17, .52 + b.vary(.05)
        y = TOP - (z - MID) * fall + .035
        b.beam((x, y - .24 * fall, z + .24), (x + b.vary(.03), y + .30 * fall, z - .30), OLD_TIMBER, size=(.155, .05), face=(0, 1, 1), bow=.004)
    for i in range(4):          # rafter feet
        x = .74 + i * .20
        b.beam((x, EAVE - .08, FRONT - .1), (x, EAVE - .22, zf - .03), TIMBER, size=(.065, .08))
    b.chimney((.88, 2.05, -.92), .36, .36, .98, DARK_STONE, lean=-2.5)


def door_bay(b):
    x0, x1, z0 = -.62, .66, .86
    path = [(x0, BAY), (x1, BAY), (x1, z0), (x0, z0)]
    b.courses(path, -.25, 2.12, WALL, course=.27, length=.44, proud=.055, core=CORE, holes=[(.20, -.3, 1.04, 1.40)], skip=lambda x, y, z: z < z0 + .1 or (x < x0 + .1 and z < BAY - .1))
    b.courses([(x0 - .05, BAY + .05), (x1 + .05, BAY + .05), (x1 + .05, z0), (x0 - .05, z0)], 2.10, 2.24, STONE, course=.14, length=.36, proud=.03, skip=lambda x, y, z: z < z0 + .1)
    b.box((.02, 2.16, 1.14), (1.16, .05, .52), M.wood("#4a3d30"), bevel=0)
    merlons(b, [(x0 - .02, BAY - .05), (x1 + .02, BAY - .05)], 2.23, gone=(0,))
    merlons(b, [(x1 - .03, BAY - .26), (x1 - .03, z0 - .02)], 2.23, width=.27, thick=.17)
    b.ladder((-.36, 2.18, 1.22), (-.66, 2.92, .92), .24)
    b.sack((.42, 2.19, 1.04), .22)
    with b.at((0, 0, BAY)):
        b.door((0, 0, .03), .80, 1.34, [M.wood(c) for c in ("#4d3828", "#443022", "#584030")], frame=TIMBER, arch=.24, boards=5, straps=3, step=None)
        for y in (.62, .92):        # studs
            for x in (-.26, -.09, .09, .26):
                b.box((x, y, .085), (.035, .035, .02), IRON, rot=(0, 0, 45), bevel=0)
        w, spring, crown = .50, 1.10, 1.44
        voussoirs(b, [(x, crown - (crown - spring) * abs(x / w) ** 2.2) for x in (-w, -.42, -.28, -.10, .10, .28, .42, w)], .19, .22, .06, STONE)
        for s in (-1, 1):
            for y, h in ((-.2, .50), (.31, .36), (.68, .42)):
                block(b, (s * (w + .06), y, .03), (.20 * b.rng.uniform(.9, 1.25), h - .015, .24), STONE, bevel=.02)
        with b.at((0, 1.86, .09), rot=(-5, 0, 3)):
            shield(b)
        # The lantern by the door hangs from an iron arm.
        b.tube([(.60, 1.42, .03), (.60, 1.46, .16), (.60, 1.42, .27)], .014, IRON, sides=5, per=2)
        b.lantern((.60, 1.20, .27), .19, hang=.05)
    b.slab((0, -.04, BAY + .24), (1.10, .13, .40), b.pick(STONE))


def shield(b):
    """The king's shield over the door: painted boards, iron rim, a stuck arrow. Built facing +Z."""
    edge = [(-.27, .27), (0, .30), (.27, .27), (.27, .02), (.20, -.17), (0, -.35), (-.20, -.17), (-.27, .02)]
    b.plate(edge, .05, M.wood(RED), dome=.05, bevel=0, crease=30, dirt=1.2)
    gold = M.wood("#a58a4e")
    b.box((0, -.01, .055), (.075, .50, .03), gold, bevel=0, rot=(0, 0, 1))
    b.box((0, .07, .055), (.44, .075, .03), gold, bevel=0, rot=(0, 0, -1))
    for (ax, ay), (bx, by) in zip(edge, edge[1:] + edge[:1]):
        b.beam((ax, ay, .015), (bx, by, .015), IRON, size=(.035, .075), bow=0)
    b.ball((0, .07, .075), (.055, .055, .035), BRASS, sides=8, rows=5)
    arrow(b, (.13, -.12, .05), (.75, .55, .45))


def spearhead(b, length):
    """Leaf blade pointing up +Y from the origin."""
    b.solid([(-.022, 0, 0), (0, 0, .014), (.022, 0, 0), (0, 0, -.014), (-.045, length * .35, 0), (0, length * .35, .016), (.045, length * .35, 0), (0, length * .35, -.016), (0, length, 0)],
            [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 8), (5, 6, 8), (6, 7, 8), (7, 4, 8), (0, 1, 2, 3)], b.pick(STEEL), crease=12)


def arrow(b, at, way, length=.42):
    """An arrow stuck in something, its flight pointing along ``way``."""
    a, d = Vector(at), Vector(way).normalized()
    b.tube([a - d * .04, a + d * length], .010, M.wood("#8a7350"), sides=4, per=1)
    side = d.orthogonal().normalized()
    for k in (side, d.cross(side)):
        p, q = a + d * (length - .13), a + d * length
        v = [p + k * .035, p - k * .035, q - k * .04, q + k * .04]
        thin = d.cross(k) * .004
        b.solid([x + thin for x in v] + [x - thin for x in v], [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)], M.cloth("#8f8671"))


def tower(b):
    b.lathe([(TR - .05, -.25), (TR - .07, DECK)], CORE, center=(TX, 0, TZ), sides=14)
    b.courses(b.circle(TR + .06, 14, (TX, TZ)), -.25, .24, DARK_STONE, course=.25, length=.50, proud=.05, core=None)
    b.courses(b.circle(TR, 14, (TX, TZ)), .24, DECK - .24, WALL, course=.26, length=.40, proud=.055, batter=.012, core=None,
              skip=lambda x, y, z: x > TX + .45 and z < FRONT - .3 and y < 2.0)
    for i in range(12):         # corbels under the parapet
        a = 2 * pi * (i + .5) / 12
        with b.at((TX + TR * .97 * sin(a), DECK - .27, TZ + TR * .97 * cos(a)), rot=(0, a * 180 / pi, 0)):
            block(b, (0, 0, .03), (.13, .20, .17), STONE, bevel=.015, taper=(1.0, 1.35))
    b.courses(b.circle(TR + .10, 14, (TX, TZ)), DECK - .09, DECK + .16, WALL, course=.24, length=.36, proud=.03, core=None)
    b.lathe([(TR + .04, DECK - .08), (TR + .04, DECK + .02)], M.wood("#4b3f33"), center=(TX, 0, TZ), sides=14)
    ring = b.circle(TR + .02, 8, (TX, TZ), start=pi / 8)
    merlons(b, ring + ring[:1], DECK + .14, height=.42, gone=(6,))
    for turn_, y in ((-58, 1.45), (30, 1.0)):       # arrow slits
        a = turn_ * pi / 180
        with b.at((TX + (TR + .02) * sin(a), y, TZ + (TR + .02) * cos(a)), rot=(0, turn_, 0)):
            b.box((0, 0, .03), (.055, .42, .04), M.plain("#14110e"), bevel=0)
            for s in (-1, 1):
                block(b, (s * .10, -.25, .02), (.13, .50, .10), STONE, bevel=.015)
            block(b, (0, .23, .02), (.36, .11, .13), STONE, bevel=.015)
    # The watch fire: an iron cage on a post, stuffed with split logs.
    with b.at((TX + .04, DECK, TZ + .06)):
        b.beam((0, 0, 0), (0, .34, 0), OLD_TIMBER, size=(.10, .10))
        b.lathe([(.06, .32), (.15, .36), (.17, .40), (.13, .40)], IRON, sides=9)
        for i in range(8):
            a = 2 * pi * i / 8
            b.beam((.15 * sin(a), .36, .15 * cos(a)), (.24 * sin(a), .66 + b.vary(.02), .24 * cos(a)), IRON, size=(.028, .018), bow=0, face=(sin(a), 0, cos(a)))
        b.ring((0, .55, 0), .213, .012, IRON, sides=12, tube=4, height=.035)
        for i in range(6):
            a = i * 1.05
            b.log((.12 * sin(a), .40, .12 * cos(a)), (-.05 * sin(a) + b.vary(.04), .72 + b.vary(.05), -.05 * cos(a)), .038, "#2a221c", cut="#4a3524", sides=5)
        b.fire((0, .58, 0), "basket")
    # The pennant streams from a lashed spar.
    x, z = TX - .25, TZ - .29
    b.beam((x, DECK - .1, z), (x + .05, 3.92, z), OLD_TIMBER, size=(.05, .05), taper=.6)
    b.ball((x + .05, 3.94, z), .035, BRASS, sides=7, rows=5)

    def stream(u, v):
        half = .17 * (1 - .75 * u) + .012 * sin(9 * u)
        return x + .07 + .92 * u, 3.68 - .12 * u + (v - .5) * -2 * half - .05 * sin(5 * u), z + .07 * sin(7 * u + .6) * (.3 + u)
    b.sheet(stream, 9, 3, .010, [M.cloth(RED), M.cloth("#9c8248")], colors=lambda u, v: int(.33 < v < .67), dirt=1.3)
    b.banner((TX + .02, 2.02, TZ + TR + .09), .42, .86, RED, trim="#8a7040", blow=.05, torn=.3)


def skull(b, at):
    """Something that came too close, long ago."""
    bone = M.bone("#a99c7b")
    with b.at(tuple(at), rot=(14, 10, -8)):
        b.ball((0, .02, 0), (.085, .078, .095), bone, sides=10, rows=7, dent=(.008, .08))
        b.box((0, -.055, .055), (.09, .06, .07), bone, bevel=.012, taper=(1.25, 1.1))
        for s in (-1, 1):
            b.ball((s * .034, .008, .078), (.022, .018, .022), M.plain("#1b1712"), sides=7, rows=5)
            b.limb([((s * .08, .0, .0), .018), ((s * .15, .035, -.02), .004)], bone, sides=5)


def kit_outside(b):
    """What the watch keeps by the door."""
    # Barred window, thick lintel.
    wx = 1.03
    with b.at((wx, 0, FRONT + .03)):
        b.box((0, 1.05, .015), (.36, .44, .03), GLOW, bevel=0, ao=.3)
        for x in (-.12, -.04, .04, .12):
            b.beam((x, .82, .065), (x + b.vary(.012), 1.28, .065), IRON, size=(.026, .026), bow=.02)
        b.beam((-.19, 1.06, .075), (.19, 1.05, .075), IRON, size=(.03, .02))
        for s in (-1, 1):
            block(b, (s * .235, .80, .03), (.13, .50, .16), STONE, bevel=.02)
        block(b, (0, 1.28, .03), (.66, .15, .20), STONE, bevel=.02)
        block(b, (0, .69, .05), (.66, .13, .24), STONE, bevel=.02)
    # Spears and a halberd in their rack against the tower.
    z = TZ + TR + .17
    for x in (-1.72, -.82):
        b.beam((x, -.1, z), (x + b.vary(.02), 1.02, z - .04), TIMBER, size=(.075, .075))
    for y, zz in ((.34, z + .03), (.92, z + .02)):
        b.beam((-1.80, y, zz), (-.75, y + b.vary(.03), zz), OLD_TIMBER, size=(.07, .055))
    for i, x in enumerate((-1.62, -1.45, -1.27, -1.12, -.94)):
        lean, tall = b.vary(.05), b.rng.uniform(1.42, 1.60)
        b.beam((x + b.vary(.02), .0, z + .13), (x + lean, tall, z + .02), TIMBER, size=(.032, .032), bow=.008)
        with b.at((x + lean, tall - .01, z + .02), rot=(-4, 0, -lean * 30)):
            spearhead(b, .24)
            if i == 3:
                b.plate([(.01, -.05), (.16, -.12), (.19, .0), (.15, .10), (.01, .04)], .014, STEEL, bevel=.004)
                b.plate([(-.01, -.03), (-.13, -.02), (-.01, .03)], .014, STEEL, bevel=0)
    # A barrel for a table, dice thrown on it, a stool pulled up.
    b.barrel((.93, 0, 1.64), .18, .50)
    for x, zz, spin in ((.89, 1.68, 20), (.98, 1.61, 50)):
        b.box((x, .50, zz), (.045, .045, .045), M.bone("#d8ccaa"), rot=(0, spin, 0), bevel=.006)
    b.lathe([(.045, 0), (.05, .09), (.04, .09), (.035, .02)], M.metal("#7c7a70"), center=(1.03, .475, 1.72), sides=8)
    with b.at((1.28, 0, 1.76), rot=(0, 20, 0)):
        b.lathe([(.15, .28), (.16, .30), (.15, .33)], b.pick(OLD_TIMBER), sides=9)
        for i in range(3):
            a = 2 * pi * i / 3
            b.beam((.15 * sin(a), 0, .15 * cos(a)), (.08 * sin(a), .29, .08 * cos(a)), TIMBER, size=(.04, .04))
    # A round shield somebody has leaned by the door.
    with b.at((-.68, .22, BAY + .13), rot=(-16, -8, 10)):
        b.lathe([(.235, -.02), (.235, .01), (.12, .035), (.0, .045)], [M.wood("#6b5038"), M.wood(RED), M.wood(RED)], rot=(90, 0, 0), sides=14, crease=50)
        b.ring((0, 0, 0), .235, .018, IRON, rot=(90, 0, 0), sides=14, tube=4)
        b.ball((0, 0, .04), (.06, .06, .045), IRON, sides=8, rows=5)
    # Sharpened stakes guard the open side.
    foot = [(1.30, 1.52)] + [(1.55, 1.28 - .29 * i) for i in range(8)]
    for x, zz in foot:
        a = b.vary(.05)
        out = Vector((.20 + b.vary(.03), b.rng.uniform(.78, .98), (.16 if zz > 1.4 else 0) + a))
        p = Vector((x, -.12, zz + b.vary(.03)))
        tip = p + out
        b.log(p, tip, .062, b.rng.choice(("#5a4a39", "#665541", "#4d3f31")), sides=6, bow=.02)
        b.limb([(tuple(tip - out * .02), .060), (tuple(tip + out.normalized() * .20), .006)], M.wood("#94795a"), sides=6, crease=24)
        if zz > 1.4:
            skull(b, tip + Vector((.02, .15, .03)))
    b.log((1.66, .42, 1.42), (1.65, .46, -.90), .045, "#5f4f3d", sides=6)
    for i in range(8):
        b.ring((1.65, .44, 1.28 - .29 * i), (.085, .075), .014, ROPE, rot=(0, 0, 35), sides=7, tube=4)
    arrow(b, (.62, 2.30, .30), (-.75, .75, .1), .40)
    arrow(b, (-1.58, 2.0, TZ + .52), (-.45, .10, .9), .34)
    b.crate((-1.02, 0, BACK - .02), (.5, .4, .3), rot=(0, 8, 0))


def growth(b):
    b.tufts([(TX - TR - .04, TZ), (TX - TR * .6, TZ + TR * .9)], 5, .30)
    b.tufts([(LEFT - .05, 0), (LEFT - .05, BACK - .05), (RIGHT + .1, BACK - .05), (RIGHT + .30, .2)], 16, .30)
    b.tufts([(.62, BAY + .05), (RIGHT + .1, FRONT + .12)], 5, .24)
    b.ivy((LEFT - .06, -.05, -.75), 1.0, 1.4, yaw=-90, thick=.7)
    for i in range(8):
        a = b.rng.uniform(2.6, 5.6)
        b.boulder((TX + (TR + .13) * sin(a), 0, TZ + (TR + .13) * cos(a)), b.rng.uniform(.10, .20), faces=6, detail=0)


@model("buildings/guardhouse.glb")
def guardhouse():
    b = Build(17)
    house(b)
    door_bay(b)
    tower(b)
    kit_outside(b)
    growth(b)
    return b
