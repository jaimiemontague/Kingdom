"""Thieves' Guild: a crooked, tarred, boarded-up tenement whose top storeys lean out over its door.

One long roof runs from the ridge almost to the ground on the left; a lookout's box rides the ridge, a hatch
stands open with a rope out of it, and everything on the right went missing from somewhere else."""
from math import pi, sin

from kit import DARK_STONE, IRON, M, OLD_TIMBER, ROPE, SLATE, Build, Matrix, Vector, ragged, rough
from roster import model

TAR = [M.wood(c) for c in ("#3f3732", "#352e2b", "#494039", "#3b3530")]          # tarred boards
BEAMS = [M.wood(c) for c in ("#4b3b2e", "#40332a", "#544335")]
DAUB = M.plaster("#8b806c")
DARK_SHINGLE = [M.wood(c) for c in ("#4a4039", "#3d3633", "#554a40", "#433d3c", "#5f5144", "#383231")]
STOLEN_TILES = [M.clay(c) for c in ("#5f4034", "#6b4a3c", "#543a31", "#735243")]
INDIGO = M.cloth("#46436a")
INDIGO_WOOD = [M.wood(c) for c in ("#3b3a5c", "#33324f", "#444266")]
LIGHT = M.glass("#c07f35")
BRONZE = M.metal("#957a45")

FRONT, BACK = 1.28, -1.75               # ground floor
FLOOR = 1.62                            # the upper storey starts here and leans out
RIDGE = (.16, 3.98)                     # x, y of the ridge
RIGHT, LEFT = (1.46, 2.52), (-1.98, 1.36)       # x, y of the two eaves
OUT, REAR = 1.74, -1.98                 # roof, front and back
SAG = .20


def on_roof(side, u, v, lift=0.0):
    """A point on the shingles. u: 0 front to 1 back, v: 0 eave to 1 ridge. side: 1 right, -1 left."""
    x, y = RIGHT if side > 0 else LEFT
    normal = Vector((side * (RIDGE[1] - y), abs(RIDGE[0] - x), 0)).normalized()
    dip = SAG * sin(pi * u) * (.35 + .65 * v)
    return Vector((x + (RIDGE[0] - x) * v, y + (RIDGE[1] - y) * v - dip, OUT + (REAR - OUT) * u)) + normal * lift


def under(x):
    """Height under the roof above a point of the front or back wall."""
    ex, ey = RIGHT if x > RIDGE[0] else LEFT
    return ey + (RIDGE[1] - ey) * (x - ex) / (RIDGE[0] - ex) - .05


def reach(y):
    """Where the roof cuts a wall at height ``y``: (left, right)."""
    return tuple(ex + (RIDGE[0] - ex) * max(0.0, y + .09 - ey) / (RIDGE[1] - ey) for ex, ey in (LEFT, RIGHT))


def patch(b, side, u0, u1, v0, v1, colors, kind, lift=.055, **kw):
    """Another man's roof, laid over a hole in this one."""
    corners = [on_roof(side, u, v, lift + dv) for u, v, dv in ((u0, v0, .02), (u1, v0, .02), (u1, v1, 0), (u0, v1, 0))]
    if side < 0:
        corners = [corners[i] for i in (1, 0, 3, 2)]
    b.slope(*corners, colors, kind=kind, sag=.01, bed=False, **kw)


def back_boards(b, y, top, left, right, z, spare=0.0):
    """Lapped boards across the back, sawn off where the roof comes down."""
    while y < top:
        wide = b.rng.uniform(.21, .29)
        a, c = reach(y + wide + spare)
        a, c = max(left, a), min(right, c)
        b.box(((a + c) / 2, y + wide / 2, z - b.rng.random() * .02), (c - a, wide + .02, .05), b.pick(TAR, .15), rot=(4, 0, b.vary(.8)), bevel=.006)
        y += wide


def boarded(b, at, wide, tall, boards=3, yaw=0):
    """A window nailed shut; the light still gets out between the boards."""
    with b.at(at, rot=(0, yaw, 0)):
        b.box((0, 0, 0), (wide, tall, .04), LIGHT, bevel=0, ao=.2)
        for s in (-1, 1):
            b.beam((s * (wide / 2 + .04), -tall / 2 - .05, .04), (s * (wide / 2 + .04), tall / 2 + .05, .04), BEAMS, size=(.10, .11))
            b.beam((-wide / 2 - .12, s * (tall / 2 + .04), .05), (wide / 2 + .12, s * (tall / 2 + .04) + b.vary(.02), .05), BEAMS, size=(.10, .13))
        for i in range(boards):
            y = tall * ((i + .5) / boards - .5)
            b.box((b.vary(.03), y, .085 + .012 * (i % 2)), (wide + .16, tall / boards * b.rng.uniform(.70, .86), .035), b.pick(OLD_TIMBER + TAR, .15), rot=(0, 0, b.vary(9)), bevel=.006)


def ground_floor(b):
    b.courses(b.rect(2.16, FRONT - BACK, (.10, (FRONT + BACK) / 2)), -.24, .42, DARK_STONE, course=.24, length=.42, proud=.06,
              holes=[(.98 - .46, -.3, .98 + .46, .5)])
    with b.at((.10, .40, FRONT - .02)):
        b.plaster(2.12, FLOOR - .40, DAUB, holes=[(-.56, -.1, .36, 1.2)], fallen=.16)
    with b.at((1.16, .40, (FRONT + BACK) / 2), rot=(0, 90, 0)):
        b.planks(FRONT - BACK, FLOOR - .40, TAR, board=.22, across=True, uneven=.02)
    with b.at((.10, .40, BACK + .02), rot=(0, 180, 0)):
        b.planks(2.12, FLOOR - .24, TAR, board=.26, across=True)
    for x in (-.94, 1.14):
        b.beam((x, .38, FRONT), (x + b.vary(.03), FLOOR + .04, FRONT), BEAMS, size=(.18, .18))
    b.beam((-1.0, .44, FRONT + .01), (-.52, .43, FRONT + .01), BEAMS, size=(.13, .14))
    b.beam((.52, .44, FRONT + .01), (1.2, .46, FRONT + .01), BEAMS, size=(.13, .14))
    b.door((0, .06, FRONT), .84, 1.42, INDIGO_WOOD, frame=BEAMS, arch=.10, boards=5, step=None)
    b.box((-.02, .92, FRONT + .075), (.26, .12, .03), M.plain("#14110f"), bevel=.01)          # the spy hole
    b.box((-.02, .92, FRONT + .083), (.20, .045, .03), LIGHT, bevel=0)
    # Notices nobody took down, one held by a knife.
    for x, y, a in ((-.74, 1.06, 6), (-.70, .78, -9), (.78, .84, 4)):
        b.box((x, y, FRONT + .035), (.20, .25, .012), M.cloth("#a5987a"), rot=(-4, 0, a), bevel=0)
    b.limb([((-.17, .60, FRONT + .04), (.018, .006)), ((-.19, .64, FRONT + .15), (.024, .007))], M.metal("#9aa0a2"), sides=4)
    b.limb([((-.19, .64, FRONT + .15), .022), ((-.21, .68, FRONT + .27), .018)], M.leather("#3a2a20"), sides=5)
    b.box((-.15, .55, FRONT + .075), (.18, .23, .012), M.cloth("#b0a282"), rot=(0, 0, -7), bevel=0)
    b.slab((.02, -.08, FRONT + .28), (1.20, .17, .56), DARK_STONE[1])
    b.box((.05, -.06, FRONT + .50), (.95, .14, .30), DARK_STONE[3], rot=(2, -4, 1), bevel=.03, dent=(.03, .3))


def upper_floor(b):
    """The jetty: joists sticking out, tarred boards, two shuttered eyes and a boarded loft."""
    for x in (-1.04, -.66, -.32, .30, .72, 1.18):
        b.beam((x, FLOOR + .06, FRONT - .3), (x + b.vary(.02), FLOOR + .04, FRONT + .36), BEAMS, size=(.13, .14), bow=0)
    f = FRONT + .28
    b.beam((-1.28, FLOOR + .18, f), (1.40, FLOOR + .22, f), BEAMS, size=(.17, .19), bow=.01)
    for x in (-.92, 1.10):      # brackets under the overhang
        b.beam((x, FLOOR - .36, FRONT + .04), (x, FLOOR + .06, f - .06), BEAMS, size=(.12, .12), bow=.05)
    top = RIDGE[1] - .12

    # Upright boards cut to the crooked gable.
    b.solid([(-1.22, FLOOR + .2, f - .06), (1.36, FLOOR + .2, f - .06), (1.36, under(1.36) - .05, f - .06), (RIDGE[0], top - .05, f - .06), (-1.22, under(-1.22) - .05, f - .06)],
            [(0, 1, 2, 3, 4)], M.wood("#1d1815"))
    x = -1.24
    while x < 1.34:
        wide = min(b.rng.uniform(.14, .24), 1.38 - x)
        low = FLOOR + .16 - b.rng.random() ** 2 * .10
        z = f - .03 + b.rng.random() * .02
        b.plate([(x + .006, low), (x + wide - .006, low + b.vary(.02)), (x + wide - .006, under(x + wide)), (x + .006, under(x))], .05, b.pick(TAR, .16), at=(0, 0, z), bevel=.006, grain="y")
        x += wide
    b.beam((reach(2.72)[0] + .06, 2.66, f + .03), (1.36, 2.70, f + .03), BEAMS, size=(.15, .12))
    for x in (-1.22, 1.36):
        b.beam((x, FLOOR + .2, f), (x + b.vary(.02), under(x) - .02, f), BEAMS, size=(.16, .16))
    boarded(b, (-.62, 2.26, f + .02), .50, .46, 3)
    b.window((.68, 2.28, f + .01), .46, .50, frame=BEAMS, panes=(2, 2), shutters=INDIGO_WOOD, glass=LIGHT)
    key_sign(b, (.12, 2.98, f + .08))
    # Sides and back.
    with b.at((1.38, FLOOR + .12, (f + BACK) / 2), rot=(0, 90, 0)):
        b.planks(f - BACK + .1, RIGHT[1] - FLOOR - .26, TAR, board=.19, across=True, uneven=.02, holes=[(.72, -.1, 1.28, 1.2)])
    back_boards(b, FLOOR + .1, top - .2, -1.26, 1.36, BACK - .06)


def left_wing(b):
    """The low end under the long roof: a boarded store with one lit crack."""
    b.courses([(-1.86, BACK), (-1.86, .96), (-.98, .96)], -.24, .40, DARK_STONE, closed=False, course=.24, length=.44, proud=.06)
    with b.at((-1.40, .38, .95)):
        b.planks(.90, .94, TAR, board=.17, uneven=.02, missing=.08)
    with b.at((-1.85, .38, (BACK + .96) / 2), rot=(0, -90, 0)):
        b.planks(.96 - BACK, .88, TAR, board=.22, across=True)
    back_boards(b, .34, 2.0, -1.86, -.90, BACK, spare=.15)
    for x, h in ((-1.82, 1.28), (-1.0, 2.2)):
        b.beam((x, .36, .96), (x, h, .96), BEAMS, size=(.15, .15))
    # Its gable, up to the roof.
    b.solid([(-1.84, 1.36, .93), (-.98, 1.36, .93), (-.98, 2.34, .93), (-1.84, 1.34, .93)], [(0, 1, 2, 3)], b.pick(TAR))
    boarded(b, (-1.42, .98, 1.0), .42, .36, 2)


def roof(b):
    for side, (x, y), seed in ((1, RIGHT, 4), (-1, LEFT, 9)):
        ends = (OUT, REAR) if side > 0 else (REAR, OUT)
        b.slope(*((x, y, z) for z in ends), *((*RIDGE, z) for z in ends[::-1]), DARK_SHINGLE, sag=SAG, seed=seed, missing=.04, slip=.07, size=(.21, .40))
    b.ridge((*RIDGE, REAR - .02), (*RIDGE, OUT + .02), DARK_SHINGLE, sag=SAG)
    patch(b, -1, .52, .80, .16, .46, SLATE, "slate")
    patch(b, -1, .05, .24, .52, .76, OLD_TIMBER, "plank", size=(.16, 9))
    patch(b, 1, .28, .50, .25, .66, STOLEN_TILES, "clay")
    for z in (OUT, REAR):
        for x, y in (RIGHT, LEFT):
            b.beam((x + (.03 if x > 0 else -.03), y - .12, z), (RIDGE[0], RIDGE[1] - .06, z + .02), BEAMS, size=(.06, .19), face=(0, 1, 0), bow=.012)
    hatch(b)


def roof_space(b, side, u, v, lift=0.0):
    """A space lying on the roof: +Y up the slope, +Z out of it."""
    at = on_roof(side, u, v, lift)
    up = (on_roof(side, u, min(1, v + .1)) - on_roof(side, u, v)).normalized()
    out = Vector((0, 0, -side)).cross(up).normalized()
    if out.y < 0:
        out = -out
    return b.at(at, matrix=Matrix((up.cross(out), up, out)).transposed().to_4x4())


def hatch(b):
    """Stands open for whoever is late; a knotted rope hangs out of it to the ground."""
    with roof_space(b, -1, .36, .50, .03):
        b.box((0, 0, .02), (.56, .60, .06), M.plain("#100d0b"), bevel=0)
        b.box((0, .10, .045), (.40, .16, .03), LIGHT, bevel=0, ao=.2)
        for s in (-1, 1):
            b.beam((s * .31, -.36, .06), (s * .31, .36, .06), BEAMS, size=(.10, .14))
            b.beam((-.36, s * .33, .06), (.36, s * .33, .06), BEAMS, size=(.10, .14))
        with b.at((0, .34, .10), rot=(62, 0, 3)), b.at((0, -.66, 0)):
            b.planks(.62, .66, INDIGO_WOOD, board=.15, thick=.04, back=False)
            for y in (.14, .52):
                b.box((0, y, -.02), (.56, .08, .035), b.pick(BEAMS), bevel=.005)
        b.beam((.26, -.26, .06), (.24, .02, .50), OLD_TIMBER, size=(.035, .035), bow=0)
    path = [on_roof(-1, .37, v, .09) for v in (.42, .30, .16, .02)]
    x, y, z = path[-1]
    path += [Vector((x - .10, y - .16, z + .02)), Vector((x - .12, .50, z + .05)), Vector((x - .09, .03, z + .02))]
    b.tube([tuple(p) for p in path], .026, ROPE, sides=5, per=2)
    for p in path[1::2]:
        b.ball(tuple(p), .05, ROPE, sides=6, rows=4)


def lookout(b, z):
    """The crow's nest: a box on stilts astride the ridge, its own little roof on crooked."""
    x, y = RIDGE
    with b.at((x - .02, y - .56, z), rot=(2, 9, -5)):
        for sx in (-.34, .34):
            for sz in (-.32, .32):
                b.beam((sx, -.25, sz), (sx * .92, 1.02, sz * .92), BEAMS, size=(.09, .09))
        b.box((0, .40, 0), (.78, .06, .74), b.pick(BEAMS), bevel=.01)
        for a in (0, 90, 180, 270):
            with b.at((0, .36, 0), rot=(0, a, 0)), b.at((0, 0, .34)):
                b.planks(.76, .30 if a else .34, TAR, board=.15, back=False, uneven=.03, missing=.05)
        b.box((0, .82, -.02), (.60, .34, .52), M.plain("#14110f"), bevel=0)
        for s in (-1, 1):
            ends = (.50, -.50) if s > 0 else (-.50, .50)
            b.slope(*((s * .52, .88, q) for q in ends), *((-.06, 1.26, q) for q in ends[::-1]), DARK_SHINGLE, size=(.17, .32), sag=.03)
        b.ridge((-.06, 1.27, -.52), (-.06, 1.27, .52), DARK_SHINGLE, size=.09, sag=.03)

        b.lantern((.44, .62, .46), .20, hang=.14)

        def rag(u, v):          # a cloth over the rail
            return -.30 + .52 * u, .70 - v * .52 * (1 - .4 * ragged(u, 4, 2)), .42 + .03 * sin(8 * u) + .04 * v
        b.sheet(rag, 7, 5, .012, INDIGO, dirt=1.4)


def key_sign(b, at):
    """The guild's sign, hanging by one nail: a big bronze key on a dark board. Locksmiths, if anybody asks."""
    with b.at(at, rot=(-4, 0, -11)):
        b.plate([(-.44, -.25), (-.10, -.30), (.42, -.24), (.47, .03), (.40, .27), (.02, .31), (-.43, .25), (-.48, 0)], .06, INDIGO_WOOD[0], bevel=.012, grain="x")
        for s in (-1, 1):
            b.box((s * .31, 0, .035), (.05, .50, .02), IRON, rot=(0, 0, b.vary(3)), bevel=0)
        with b.at((0, 0, .06), rot=(0, 0, 3)):
            b.ring((-.24, .01, 0), .125, .038, BRONZE, rot=(90, 0, 0), sides=12, tube=5)
            b.box((.13, .01, 0), (.50, .07, .055), BRONZE, bevel=.008)
            for x, h in ((.34, .19), (.22, .14)):
                b.box((x, -h / 2, 0), (.075, h, .055), BRONZE, bevel=.006)


def stair(b):
    """Back stair up the right side to a door nobody mentions."""
    n, x = 7, 1.72
    foot, head = Vector((x, 0, 1.06)), Vector((x, FLOOR + .12, -.62))
    for s in (-.22, .22):
        b.beam(foot + Vector((s, -.1, 0)), head + Vector((s, -.06, 0)), BEAMS, size=(.07, .18), face=(0, 1, 0))
    for i in range(1, n + 1):
        p = foot + (head - foot) * (i / n)
        if i == 3:
            continue        # that one creaked
        b.box((p.x, p.y, p.z), (.54, .05, .25), b.pick(OLD_TIMBER), rot=(b.vary(3), b.vary(3), b.vary(4)), bevel=.008)
    b.box((x, FLOOR + .13, -1.0), (.60, .07, .80), b.pick(OLD_TIMBER), rot=(0, 0, -2), bevel=.01)
    for z in (-.66, -1.36):
        b.beam((1.96, -.2, z), (1.97, FLOOR + .72, z), BEAMS, size=(.10, .10))
        b.beam((1.96, FLOOR - .4, z), (1.44, FLOOR + .06, z), BEAMS, size=(.08, .08))
    b.beam((1.97, FLOOR + .66, -1.42), (1.97, FLOOR + .64, -.60), OLD_TIMBER, size=(.07, .06))
    b.beam((1.97, .72, 1.02), (1.97, FLOOR + .66, -.62), OLD_TIMBER, size=(.07, .06), bow=.03)
    b.beam((1.96, -.2, 1.02), (1.97, .80, 1.02), BEAMS, size=(.09, .09))
    with b.at((1.41, FLOOR + .16, -1.0), rot=(0, 90, 0)):
        b.door((0, 0, 0), .52, .92, INDIGO_WOOD, frame=BEAMS, boards=4, straps=2, step=None)


def back_dormer(b):
    """The stair's door is taller than the eave, so somebody cut the roof and boarded in the gap."""
    z0, z1 = -.62, -1.38
    b.slope((1.70, 2.80, z0), (1.70, 2.80, z1), (.98, 3.14, z1), (.98, 3.14, z0), OLD_TIMBER, kind="plank", size=(.17, 9), sag=.02)
    for z in (z0 - .07, z1 + .07):
        b.solid([(x, y, z + d) for d in (-.02, .02) for x, y in ((1.42, 2.45), (1.42, 2.88), (.98, 3.09))], [(0, 1, 2), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)], b.pick(TAR))


def loot(b):
    """Under the sheet: a chest, a crate, somebody's candlestick."""
    b.crate((1.42, 0, 1.64), (.46, .40, .42), rot=(0, 12, 0))
    b.barrel((-1.66, 0, 1.36), .23, .60)
    b.barrel((-1.20, .21, 1.52), .20, .50, rot=(90, 62, 0))
    b.sack((1.02, 0, 1.70), .34, "#776a55", rot=(0, 20, 6))
    seed = 3.1

    def tarp(u, v):
        x, z = 1.08 + .98 * u, .90 + .70 * v
        heap = .74 * sin(pi * min(1, max(0, u * 1.05))) ** .45 * sin(pi * min(1, .12 + v * .92)) ** .5
        fold = .05 * rough((x * 2, z * 2, seed), .5)
        return x + fold * .6, max(.015, heap + fold - .10 * ragged(u + v, 5, 4)), z + fold * .6
    b.sheet(tarp, 11, 10, .014, [M.cloth("#4f4c68"), M.cloth("#6d6455")], colors=lambda u, v: int(.55 < u < .82 and .3 < v < .6), dirt=1.6)
    b.tube([(x, y + .02, z) for x, y, z in (tarp(i / 9, .30 + .03 * i) for i in range(10))], .022, ROPE, sides=5, per=1)


@model("buildings/rogue_guild.glb")
def rogue_guild():
    b = Build(17)
    ground_floor(b)
    left_wing(b)
    # Everything above the door leans to the left and has twisted a little on its posts.
    with b.at((0, FLOOR, 0), rot=(1.2, 2.0, 3.0)), b.at((0, -FLOOR, 0)):
        upper_floor(b)
        roof(b)
        lookout(b, -.72)
        back_dormer(b)
        b.chimney((.80, 2.65, -1.62), .36, .36, 1.05, DARK_STONE, lean=5)
        b.banner((1.12, 2.02, FRONT + .42), .38, 1.05, INDIGO, torn=.35, blow=.06)
    stair(b)
    loot(b)
    b.lantern((.60, 1.28, FRONT + .34), .26, hang=.16)
    b.ivy((-1.90, 0, -.9), 1.2, 1.1, yaw=-90)
    b.tufts([(-1.95, .9), (-1.95, -1.7)], 9, .32)
    b.tufts([(-1.8, BACK - .1), (1.2, BACK - .1)], 10, .32)
    b.tufts([(-.9, FRONT + .1), (-.6, FRONT + .15)], 3, .26)
    return b
