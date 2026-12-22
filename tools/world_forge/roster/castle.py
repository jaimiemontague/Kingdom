"""The king's castle: an old frontier stronghold, mended many times. Two fat gate towers, a gatehouse between them,
a keep with a timber fighting gallery behind, and two tall turrets at its back corners."""
from math import atan2, cos, degrees, pi, radians, sin

from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

from kit import BRASS, DARK_STONE, GLOW, IRON, M, MATERIALS, MORTAR, OLD_TIMBER, STONE, TIMBER, Build, ragged
from roster import model

ASHLAR = [M.stone(c) for c in ("#989080", "#8d8576", "#a39a87", "#867f72", "#938873")]
PATCH = [M.stone(c) for c in ("#887056", "#927c60", "#7d674e", "#8d775f")]        # brown stone from another quarry
CAPS = [M.stone(c) for c in ("#857d6e", "#786f62", "#8f8778")]
PAVING = [M.stone(c) for c in ("#7a7467", "#6c675c", "#857e70")]
OXBLOOD = [M.clay(c) for c in ("#63362b", "#553028", "#6e4031", "#4b2a24", "#5f4035")]
ROOF = [M.slate(c) for c in ("#51565a", "#474c50", "#5b5e5f", "#4c4f4a", "#5b5650", "#3f4448")]
LEAD = [M.metal("#53575a"), M.metal("#484c4f")]
RED, FADED, GOLD = M.cloth("#6e2320"), M.cloth("#7d3a30"), M.cloth("#8f7540")
SOOT = M.plain("#15120f")
WARD = 3.12                 # the paved yard on top of the gatehouse and behind it
TOWER_X, TOWER_Z = 2.22, 1.95
TURRET_X, TURRET_Z = 2.40, -2.05
KEEP = (-1.50, 1.50, -2.58, .42)        # left, right, back, front


# ---- masonry -----------------------------------------------------------------------------

def bearing(x, z):
    """Degrees round a tower: 0 is the front, 90 the viewer's right."""
    return degrees(atan2(x, z))


def drum(b, r, y0, y1, colors=STONE, *, batter=.02, hidden=None, patches=(), course=.30, length=.52, hollow=False, **kw):
    """A round wall of separate stones round a mortar core. hidden(bearing, y): leave those stones out.
    patches: [(bearing, half width, y0, y1)] mended in other stone. hollow: only a ring, open at the top."""
    def mended(x, y, z, lap=0.0):       # new stones lap over the old a little, so no hole gapes between them
        a = bearing(x, z)
        return any(abs((a - mid + 180) % 360 - 180) < half + 60 * lap and lo - lap < y < hi + lap for mid, half, lo, hi in patches)

    def out_of_sight(x, y, z):
        return bool(hidden) and hidden(bearing(x, z), y)
    ring = b.circle(r, 20)
    look = dict(course=course, length=length, batter=batter, core=None, **kw)
    b.courses(ring, y0, y1, colors, skip=lambda *p: out_of_sight(*p) or mended(*p), **look)
    if patches:
        b.courses(ring, y0, y1, PATCH, skip=lambda *p: out_of_sight(*p) or not mended(*p, lap=.06), **{**look, "course": course * .85, "length": length * .75})
    core = [(r - .035, y0), (r - .035 - batter * (y1 - y0), y1)]
    if hollow:
        b.lathe(core + [(r - .19, y1), (r - .19, y0)], M.masonry("#7b7466"), sides=20, cap=(False, False))
    else:
        b.lathe(core, MORTAR, sides=20)


def around(b, angle, r, y=0.0):
    """Space on the outside of a round wall, facing out."""
    a = radians(angle)
    return b.at((sin(a) * r, y, cos(a) * r), rot=(0, angle, 0))


def block(b, at, size, colors, *, rot=(0, 0, 0), bevel=.03, **kw):
    """One squared stone, knocked about."""
    b.box(at, size, b.pick(colors), rot=tuple(r + b.vary(1.5) for r in rot), bevel=bevel, **{"dent": (.018, .28), "crease": 40, **kw})


def merlon(b, wide, tall, thick, colors=STONE, *, broken=False):
    """One tooth of a battlement, standing at the origin and facing +Z."""
    cut, low = b.rng.uniform(-.12, .12) * wide, tall * b.rng.uniform(.40, .50)
    for x0, x1 in ((-wide / 2, cut), (cut, wide / 2)):
        block(b, ((x0 + x1) / 2, low / 2, b.vary(.012)), (x1 - x0 - .012, low, thick * b.rng.uniform(.92, 1.04)), colors)
    if broken:
        return
    top = tall * .86 - low
    block(b, (0, low + top / 2, b.vary(.01)), (wide * .97, top - .012, thick * .96), colors)
    block(b, (0, tall * .93, .01), (wide * 1.10, tall * .15, thick * 1.18), CAPS, rot=(b.vary(2), 0, b.vary(2)))


def slit(b, y, tall=.62, dark=SOOT):
    """An arrow slit in dressed stone, in a space facing out of the wall. dark: what shows through it."""
    b.box((0, y, .035), (.10, tall, .06), dark, bevel=0)
    b.box((0, y + .05, .035), (.24, .09, .06), dark, bevel=0)
    for s in (-1, 1):
        for i, h in enumerate((.30, .42, .28)):
            block(b, (s * (.13 + .02 * (i % 2)), y - tall / 2 + tall * (i + .5) / 3, .035), (.14, tall / 3 - .01, .11 + .03 * (i == 0)), ASHLAR, bevel=.018)
    block(b, (0, y + tall / 2 + .06, .04), (.44, .14, .14), ASHLAR, bevel=.02)
    block(b, (0, y - tall / 2 - .05, .05), (.48, .11, .17), ASHLAR, bevel=.02)


def prune(b):
    """Throw away faces that nobody above the ground can see: backs of stones, joints, timber ends inside walls.

    Mortar, dark backing and large timber stay, because they show through gaps and missing tiles."""
    offset = np.cumsum([0] + [len(p["pos"]) for p in b.parts])
    points = np.concatenate([p["pos"] for p in b.parts])
    tris = np.concatenate([p["corners"].reshape(-1, 3) + o for p, o in zip(b.parts, offset)])
    tree = BVHTree.FromPolygons(points.tolist(), tris.tolist())
    k = np.arange(48) + .5
    turn, up = pi * (1 + 5 ** .5) * k, .06 + .94 * k / 48
    sky = [Vector(v) for v in np.stack([np.cos(turn) * np.sqrt(1 - up * up), up, np.sin(turn) * np.sqrt(1 - up * up)], 1)]
    backing, wood = (MATERIALS.index("earth"), MATERIALS.index("plain")), MATERIALS.index("wood")

    def seen(q, material):
        across = Vector(np.cross(q[1] - q[0], q[2] - q[0]))
        if material in backing or material == wood and across.length > .10:
            return True
        n = across.normalized()
        mid = q.mean(0)
        spots = [mid] if np.ptp(q, axis=0).max() < .08 else [mid, *(mid + (c - mid) * .85 for c in q)]
        for d in sky:
            facing = d.dot(n)
            if abs(facing) > .03 and any(tree.ray_cast(Vector(s) + n * (.003 if facing > 0 else -.003), d)[0] is None for s in spots):
                return True
        return False
    for p in b.parts:
        c = p["corners"].reshape(-1, 3)
        kept = np.repeat([seen(p["pos"][t], p["mats"][3 * i] & 15) for i, t in enumerate(c)], 3)
        for name in ("corners", "normals", "cols", "worn", "mats"):
            p[name] = np.asarray(p[name])[kept]
    b.parts = [p for p in b.parts if len(p["corners"])]


def tie(b, y, size=.44):
    """An iron cross that holds a cracked wall to a rod through the tower, in a space facing out of the wall."""
    for turn_ in (42, -48):
        b.box((0, y, .10), (.07, size, .035), IRON, rot=(0, 0, turn_ + b.vary(4)), bevel=.008)
    b.box((0, y, .13), (.12, .12, .04), IRON, rot=(0, 0, b.vary(12)), bevel=.01)


def arched_light(b, wide, tall, arch=.17):
    """A leaded window in a surround of dressed stones, standing at the origin and facing +Z."""
    b.window((0, tall / 2, .0), wide, tall, panes=(2, 4), arch=arch, frame=OLD_TIMBER, sill=False)
    for s in (-1, 1):
        for i in range(3):
            block(b, (s * (wide / 2 + .10 + .025 * (i % 2)), (tall - arch) * (i + .5) / 3, .05), (.15 + .05 * (i % 2), (tall - arch) / 3 - .012, .17), ASHLAR, bevel=.02)
    r0, r1, c = wide / 2 + .035, wide / 2 + .20, tall - arch + .01
    for i in range(5):
        a0, a1, rise = pi * i / 5 + .03, pi * (i + 1) / 5 - .03, 1 + .22 * (i == 2)
        b.plate([(r * cos(a), c + r * sin(a)) for r, a in ((r0, a0), (r1 * rise, a0), (r1 * rise, a1), (r0, a1))], .19 + b.vary(.02), b.pick(ASHLAR), at=(0, 0, .05), bevel=.02)
    block(b, (0, -.05, .08), (wide + .46, .11, .26), ASHLAR, bevel=.02)


# ---- cloth and crowns --------------------------------------------------------------------

def crown(b, spot, paint):
    """The king's crown laid on a surface. spot(x, y, lift) -> point; x -0.55..0.55, y 0..0.8."""
    flat = [[(x, 0), (x + .25, 0), (x + .25, .22), (x, .22)] for x in (-.5, -.25, 0, .25)]
    flat += [[(-.5, .25), (-.2, .25), (-.56, .66)], [(-.25, .25), (0, .25), (0, .80)], [(0, .25), (.25, .25), (0, .80)], [(.2, .25), (.5, .25), (.56, .66)]]
    for shape in flat:
        n = len(shape)
        b.solid([spot(x, y, .004) for x, y in shape] + [spot(x, y, .020) for x, y in shape],
                [tuple(range(n)), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], paint)


def banner(b, width, length, seed):
    """A long red banner with the crown, rain-streaked, swallow-tailed and frayed, hanging from a pole at the origin."""
    def hang(u, v):
        hem = length * (1 - .20 * (1 - abs(2 * u - 1)) - .16 * ragged(u, 7, seed))
        return (u - .5) * width * (1 - .06 * v), -v * hem, .05 * v * sin(2.1 * pi * u + seed) + .035 * sin(5 * v + seed)

    def colour(u, v):
        return 2 if u < .10 or u > .90 else int(abs(u - .62 + .05 * sin(9 * v)) < .07 and v > .1)
    b.sheet(hang, 10, 9, .014, [RED, FADED, GOLD], colors=colour, dirt=1.5)

    def spot(x, y, lift):
        px, py, pz = hang(.5 + x * .60, .46 - y * .30)
        return px, py, pz + lift
    crown(b, spot, M.cloth("#a3854a"))
    b.beam((-width / 2 - .12, .02, 0), (width / 2 + .12, .03, 0), TIMBER, size=(.06, .06))
    for s in (-1, 1):
        b.ball((s * (width / 2 + .13), .025, 0), .045, BRASS, sides=7, rows=5)
        b.beam((s * width * .36, .05, 0), (s * width * .36, .12, -.17), IRON, size=(.03, .03), bow=0)


def pennant(b, foot, tall, length, wide, seed, lean=.03):
    """A flagpole with a brass ball and a torn red flag flying to the right."""
    x, y, z = foot
    top = (x + lean, y + tall, z)
    b.tube([foot, top], [.032, .020], b.pick(OLD_TIMBER), sides=6, per=1)
    b.ball((top[0], top[1] + .04, z), .060, BRASS, sides=8, rows=6)

    def fly(u, v):
        end = 1 - .30 * (1 - abs(2 * v - 1)) - .20 * ragged(v, 5, seed)
        w = u * end * length
        drop = wide * (.5 + (v - .5) * (1 - .35 * u)) + .16 * length * u * u
        return top[0] + .03 + w, top[1] - .05 - drop + .05 * sin(6 * u + seed), z + .11 * sin(5.5 * u + seed) * u + .16 * u
    b.sheet(fly, 9, 4, .012, [RED, FADED, GOLD], colors=lambda u, v: 2 if v > .8 and u < .75 else int(u > .7), dirt=1.3)


# ---- the parts of the castle ---------------------------------------------------------------

def gate_tower(b, side):
    """A fat round tower: battered foot, corbelled battlements. side: -1 left, 1 right."""
    def inside(a, y):       # behind the gatehouse, the yard and the side wall
        return y < WARD - .1 and 62 < -side * a < 178
    walk = 3.98             # height of its fighting deck
    drum(b, 1.13, -.25, .72, DARK_STONE + STONE[:2], batter=.13, hidden=inside, course=.34, length=.62, proud=.07)
    patches = [(38, 30, 1.55, 2.75), (-58, 24, .9, 1.7)] if side < 0 else [(-22, 24, .8, 1.75), (62, 26, 2.2, 3.3)]
    drum(b, .985, .70, 3.62, STONE, batter=.012, hidden=inside, patches=patches, proud=.055)
    for a in range(0, 360, 20):         # corbels carry the parapet out
        with around(b, a + 6, .95):
            block(b, (0, 3.70, .09), (.19, .17, .26), ASHLAR, bevel=.025)
            block(b, (0, 3.54, .05), (.17, .16, .17), ASHLAR, bevel=.025)
    drum(b, 1.13, 3.78, 4.16, STONE, batter=0, course=.38, length=.48, proud=.035, hollow=True)

    lost = {2, 3} if side > 0 else {9}
    n = 10
    for k in range(n):
        with around(b, 360 * (k + .5) / n, 1.03, 4.14):
            if side > 0 and k in lost:      # shot away, closed with stakes until somebody has the money
                for i in range(4):
                    x = (i - 1.5) * .17
                    b.beam((x, -.22, .02), (x + b.vary(.03), .42 + b.vary(.09), .03), OLD_TIMBER, size=(.15, .07), taper=.8)
                b.beam((-.36, .10, .09), (.36, .16, .09), TIMBER, size=(.09, .05))
            else:
                merlon(b, .40, .56, .25, broken=k in lost)

    with b.at((0, walk, 0)):       # the deck
        x = -.92
        while x < .90:
            w = b.rng.uniform(.14, .21)
            half = max(.09, .90 - max(abs(x), abs(x + w)) ** 2) ** .5       # sawn to the curve of the wall
            b.box((x + w / 2, b.vary(.008), 0), (w - .014, .05, 2 * half), b.pick(OLD_TIMBER, .15), rot=(0, 0, b.vary(1.2)), bevel=0, grain="z")
            x += w
    with around(b, 0, .985):
        slit(b, 1.28)
    for a in (-side * -62, side * 118):
        with around(b, a, .97):
            slit(b, 2.45)
    with around(b, -side * 4, 1.10, 3.46):
        banner(b, .90, 1.76, 2.3 + side)
    with around(b, 46, .985):
        tie(b, 3.02)


def gatehouse(b):
    face = 2.62
    arch, spring, door = .72, 1.36, 2.66            # the opening's radius, where its curve starts, where the leaves hang

    def top(x):
        return spring + max(0.0, arch * arch - x * x) ** .5
    with b.at((0, -.25, face)):
        b.stonework(2.70, WARD + .30, STONE, holes=[(1.35 - arch, 0, 1.35 + arch, 2.24)], course=.30, length=.50, proud=.05, core_depth=.5)
    b.plate([(-arch, 0), (arch, 0)] + [(arch * cos(a * pi / 10), spring + arch * sin(a * pi / 10)) for a in range(11)], .04, SOOT, at=(0, 0, door - .05), bevel=0)

    # Two leaves of thick boards, iron straps and studs.
    for s in (-1, 1):
        edge = .012
        for i in range(4):
            w = (arch - .012) / 4 * b.rng.uniform(.90, 1.08) if i < 3 else arch - edge
            x0, x1 = edge + .005, min(arch, edge + w) - .005
            shape = [(x0, .10 + b.rng.random() * .03), (x1, .10 + b.rng.random() * .03), (x1, top(x1)), ((x0 + x1) / 2, top((x0 + x1) / 2)), (x0, top(x0))]
            b.plate([(s * x, y) for x, y in shape], .07, b.pick([M.wood("#54301f"), M.wood("#4a2b1e"), M.wood("#5e3a27")], .12), at=(0, 0, door + b.rng.random() * .014), bevel=.008, grain="y")
            edge += w
        for y in (.38, .92, 1.44):
            b.box((s * .36, y, door + .055), (.62, .085, .022), IRON, rot=(0, 0, b.vary(1.2)), bevel=.005)
            for i in range(4):
                b.box((s * (.12 + .16 * i), y, door + .072), (.06, .06, .05), IRON, rot=(0, 0, 45), bevel=0)
        b.ring((s * .15, 1.12, door + .085), .085, .016, BRASS, rot=(84, 0, 0), sides=12, tube=5)
        b.ball((s * .15, 1.21, door + .07), .035, IRON, sides=6, rows=4)

    # The portcullis, drawn up: its teeth show under the arch.
    for i in range(7):
        x = (i - 3) * .205
        b.beam((x, top(x) + .05, 2.82), (x, 1.66 + b.vary(.012), 2.82), TIMBER, size=(.065, .065), bow=0)
        b.limb([((x, 1.70, 2.82), .046), ((x, 1.62, 2.82), .040), ((x, 1.51, 2.82), .006)], IRON, sides=4)
    for y in (1.76, 1.95):
        half = (max(.01, arch ** 2 - (y - spring) ** 2)) ** .5
        b.box((0, y, 2.85), (2 * half, .055, .03), IRON, bevel=0)

    # Jambs and arch of dressed stone, standing out from the wall.
    for s in (-1, 1):
        y = -.25
        for i, h in enumerate((.52, .36, .42, .33)):
            wide = .30 + .09 * (i % 2)
            block(b, (s * (arch + wide / 2), y + h / 2, 2.77), (wide, h - .014, .46 + b.vary(.02)), ASHLAR, bevel=.035)
            y += h
    n = 9
    for i in range(n):
        a0, a1 = pi * i / n + .012, pi * (i + 1) / n - .012
        key = i == n // 2
        r1 = 1.02 + .035 * (i % 2) + .10 * key
        b.plate([(arch * cos(a0), spring + arch * sin(a0)), (r1 * cos(a0), spring + r1 * sin(a0)), (r1 * cos(a1), spring + r1 * sin(a1)), (arch * cos(a1), spring + arch * sin(a1))],
                .46 + .08 * key + b.vary(.02), b.pick(ASHLAR), at=(0, 0, 2.77), bevel=.03, dent=(.014, .3), crease=40)

    # The king's arms over the gate.
    with b.at((0, 2.76, face + .22), rot=(-5, 0, 2)):
        shield = [(-.27, .26), (0, .31), (.27, .26), (.27, -.04), (.16, -.24), (0, -.35), (-.16, -.24), (-.27, -.04)]
        b.plate([(x * 1.18, y * 1.16) for x, y in shield], .07, BRASS, bevel=.015)
        b.plate(shield, .05, M.wood("#6a2622"), at=(0, 0, .035), bevel=.01, dome=.03, dirt=1.2)
        crown(b, lambda x, y, lift: (x * .38, y * .38 - .14, .075 + lift * 1.6), M.wood("#a98a4c"))

    # Corbels, then the parapet and its teeth.
    for x in (-1.15, -.86, -.57, .57, .86, 1.15):
        block(b, (x, 3.06, face + .16), (.17, .18, .34), ASHLAR, bevel=.025)
        block(b, (x, 2.90, face + .10), (.15, .16, .20), ASHLAR, bevel=.025)
    with b.at((0, 3.14, face + .30)):
        b.stonework(2.66, .40, STONE, course=.40, length=.46, proud=.035, core_depth=.28)
    b.box((0, 3.52, face + .15), (2.6, .05, .30), M.stone("#7c7567"), bevel=0)
    for i, x in enumerate((-.93, -.31, .31, .93)):
        with b.at((x, 3.53, face + .15)):
            merlon(b, .38, .52, .27, broken=i == 2)

    # Two worn steps.
    for z, y, wide, deep in ((2.92, .15, 1.62, .52), (3.20, .06, 2.02, .46)):
        def tread(u, v, w=wide, d=deep, h=y, at=z):
            hollow = .055 * sin(pi * min(1, max(0, 1.5 * u - .25))) ** 2 * (.4 + .6 * v)
            return (u - .5) * w + .02 * sin(7 * v + 9 * u), h - hollow - .02 * v, at + (v - .5) * d + .02 * sin(5 * u + h * 40)
        b.sheet(tread, 12, 3, .16, b.pick(ASHLAR), crease=50)


def ward(b):
    """The walls between the towers, and the paved yard they hold up."""
    for s in (-1, 1):
        with b.at((s * 2.66, -.25, .05), rot=(0, 90 * s, 0)):
            b.stonework(2.9, WARD + .25, STONE + DARK_STONE[:1], course=.33, length=.58, proud=.06, core_depth=.4)
        with b.at((s * 2.60, WARD, .05), rot=(0, 90 * s, 0)):
            b.stonework(2.6, .34, STONE, course=.34, length=.5, proud=.03, core_depth=.22)
            for i in range(3):
                with b.at((-.62 + i * .66, .34, -.10)):
                    merlon(b, .38, .50, .25, broken=(s, i) == (1, 1))
    with b.at((0, -.25, -2.66), rot=(0, 180, 0)):
        b.plaster(4.1, WARD + .4, M.masonry("#837c6d"), step=.5, lump=.05)
    b.box((0, WARD - .10, .10), (5.1, .10, 5.2), MORTAR, bevel=0)
    with b.at((0, WARD - .05, 2.62), rot=(-90, 0, 0)):        # flags
        b.stonework(4.9, 2.25, PAVING, course=.46, length=.60, proud=.018, depth=.04, core=None,
                    skip=lambda x, y, z: abs(x) > 1.5 and y < 1.6)


    for s in (-1, 1):
        with b.at((s * 2.05, WARD - .05, .42), rot=(-90, 0, 0)):
            b.stonework(1.1, 2.0, PAVING, course=.50, length=.55, proud=.018, depth=.04, core=None)


def keep(b):
    x0, x1, z0, z1 = KEEP
    wide, deep, cz = x1 - x0, z1 - z0, (z0 + z1) / 2
    head = 4.92                 # top of the stone, foot of the timber gallery
    lights = (-.94, 0, .94)
    front = b.rect(wide, deep, (0, cz))
    holes = [(wide / 2 + x - .19, 3.74, wide / 2 + x + .19, 4.66 + .14 * (x == 0)) for x in lights]
    b.courses(front, WARD - .1, head, ASHLAR + STONE[:3], holes=holes, course=.29, length=.54, proud=.04, skip=lambda x, y, z: z < z0 + .1 or y < WARD)
    for x in lights:
        tall = .84 + .14 * (x == 0)
        with b.at((x, 3.76, z1 + .02)):
            arched_light(b, .34, tall)
    for s in (-1, 1):
        for z in (cz + .75, cz - .35):
            with b.at((s * x1, 0, z), rot=(0, 90 * s, 0)):
                slit(b, 4.15, .60)
    with b.at((0, WARD, z0 - .02), rot=(0, 180, 0)):
        b.plaster(wide, head - WARD, M.masonry("#8d8575"), step=.5, lump=.03)

    # The gallery: a boarded storey carried out over the wall on struts, to drop stones from.
    jut, floor, top = .20, head + .02, 5.54
    hx, hz = wide / 2 + jut, deep / 2 + jut
    for s, half, reach, yaw in ((1, hx, hz, 0), (-1, hx, hz, 180), (1, hz, hx, 90), (-1, hz, hx, 270)):
        with b.at((0, floor, cz), rot=(0, yaw, 0)), b.at((0, 0, reach)):
            shots = [(x - .13, .22, x + .13, .46) for x in ((-1.25, -.62, .05, .66, 1.28) if yaw == 0 else (-1.0, -.2, .6))]
            b.planks(2 * half, top - floor, OLD_TIMBER, board=.20, holes=shots, uneven=.05, missing=.03)
            for i, (a, _, c, _) in enumerate(shots):     # flaps over the shooting holes, propped or hanging
                with b.at(((a + c) / 2, .48, .06), rot=(-b.rng.choice((8, 40, 55)), 0, b.vary(4))), b.at((0, -.27, 0)):
                    b.planks(.31, .27, TIMBER, board=.15, thick=.03, back=False)
            b.beam((-half - .06, .02, .04), (half + .06, .03, .04), TIMBER, size=(.16, .16))
            b.beam((-half - .04, .54, .05), (half + .04, .52, .05), TIMBER, size=(.11, .10))
            for x in (-1.40, -.47, .47, 1.40):
                b.beam((x, -.52, -jut + .02), (x + b.vary(.03), -.03, .02), TIMBER, size=(.10, .10))
    b.box((0, floor - .02, cz), (2 * hx - .1, .06, 2 * hz - .1), M.wood("#2b221a"), bevel=0)

    # A steep hipped roof of slate.
    eave, peak, ex, ez, r = 5.56, 7.66, hx + .20, hz + .20, .46
    corner = [(-ex, eave, cz + ez), (ex, eave, cz + ez), (ex, eave, cz - ez), (-ex, eave, cz - ez)]
    left, right = (-r, peak, cz), (r, peak, cz)
    b.slope(corner[0], corner[1], right, left, ROOF, kind="slate", sag=.09, missing=.03, seed=2)
    b.slope(corner[1], corner[2], right, right, ROOF, kind="slate", sag=.05, missing=.02, seed=5)
    b.slope(corner[2], corner[3], left, right, ROOF, kind="slate", sag=.05, seed=7, size=(.34, .5))
    b.slope(corner[3], corner[0], left, left, ROOF, kind="slate", sag=.05, missing=.02, seed=11)
    for c, end in zip(corner, (left, right, right, left)):
        b.ridge((c[0], c[1] + .06, c[2]), (end[0], end[1] + .06, end[2]), LEAD, kind="slate", size=.14, sag=.03)
    b.ridge((-r - .08, peak + .04, cz), (r + .08, peak + .04, cz), LEAD, kind="slate", size=.15, sag=.03)
    for s in (-1, 1):
        b.lathe([(.07, 0), (.05, .10), (.10, .17), (.04, .25), (.03, .42), (.004, .55)], BRASS, center=(s * (r + .04), peak + .02, cz), rot=(0, 0, s * 4), sides=8)
    pennant(b, (0, peak - .1, cz), 1.42, 1.05, .46, 3.1, lean=.05)

    # A hole boarded over in a hurry, and never slated again.
    with b.at((1.0, 5.98, cz + ez - .35), rot=(-42, 0, 4)):
        b.planks(.72, .56, OLD_TIMBER, board=.15, across=True, uneven=.09, back=False)
        for x in (-.24, .22):
            b.beam((x, -.03, .07), (x + .03, .60, .07), TIMBER, size=(.06, .03))

    # A dormer for the watch, its window always lit.
    with b.at((-.12, 6.02, .42)):
        b.planks(.62, .62, TIMBER, board=.16)
        b.window((0, .32, .05), .30, .38, panes=(2, 2))
        for s in (-1, 1):
            b.beam((s * .31, -.1, .02), (s * .31, .64, .02), TIMBER, size=(.09, .10))
            b.box((s * .30, .28, -.42), (.05, .74, .84), b.pick(OLD_TIMBER), bevel=0)
        b.beam((-.36, .62, .03), (.36, .62, .03), TIMBER, size=(.09, .10))
        b.plate([(-.36, .62), (.36, .62), (0, 1.0)], .05, b.pick(OLD_TIMBER), bevel=0)
        b.slope((-.50, .50, .16), (-.50, .50, -.86), (0, 1.06, -.98), (0, 1.06, .20), ROOF, kind="slate", sag=.02, size=(.18, .28))
        b.slope((.50, .50, -.86), (.50, .50, .16), (0, 1.06, .20), (0, 1.06, -.98), ROOF, kind="slate", sag=.02, size=(.18, .28))
        b.ridge((0, 1.08, .24), (0, 1.08, -.95), LEAD, kind="slate", size=.09, sag=.01)
    b.chimney((.64, 6.60, cz + .52), .40, .40, 1.18, STONE, lean=-2.5, pots=2)


def turret(b, side, head, roof):
    """A tall thin tower at the back corner with a pointed roof. head: height of its stone, roof: height of its cap."""
    def inside(a, y):
        return (y < WARD - .1 and 15 < -side * a < 175) or (y < head - .9 and 60 < -side * a < 120)
    drum(b, .80, -.25, .6, DARK_STONE, batter=.08, hidden=inside, course=.34, length=.55)
    drum(b, .72, .6, head - .58, STONE, batter=.006, hidden=inside, course=.31, length=.50,
         patches=[(-side * 20, 40, 3.5, 4.2)] if side < 0 else [(30, 34, 2.4, 3.4), (-30, 24, 4.4, 5.0)])
    for a in range(0, 360, 24):
        with around(b, a, .70):
            block(b, (0, head - .60, .06), (.15, .18, .22), ASHLAR, bevel=.02)
    drum(b, .83, head - .52, head, ASHLAR, batter=0, course=.26, length=.40, proud=.035)
    with around(b, side * -8, .72):
        slit(b, 4.55, .60, GLOW)
    with around(b, side * 72, .72):
        slit(b, 2.3, .60)
    lean = (side * .05, -.04)
    b.cone((0, head - .04, 0), .90, roof, OXBLOOD, kind="clay", flare=.10, lean=lean, missing=.025, slip=.05)
    if side > 0:        # a storm took these tiles
        for a, y, tall in ((-32, .60, .52), (-18, .66, .66), (-3, .58, .56)):
            with around(b, a, .68, head + y), b.at(rot=(-27, 0, b.vary(7))):
                b.box((0, 0, .02), (.17, tall, .035), b.pick(OLD_TIMBER), bevel=.006, taper=(.8, 1))
    b.lathe([(.10, -.10), (.075, .02), (.05, .10), (.09, .16), (.03, .24)], BRASS, center=(lean[0], head + roof - .06, lean[1]), sides=9)
    pennant(b, (lean[0], head + roof + .08, lean[1]), .72, .74, .30, 1.7 + side)


# ---- what stands about ---------------------------------------------------------------------

def brazier(b, at, tall=1.15):
    """A fire basket on three legs, heaped with coals."""
    with b.at(at):
        for k in range(3):
            a = 2 * pi * k / 3 + .4
            b.tube([(.26 * sin(a), 0, .26 * cos(a)), (.06 * sin(a), tall * .55, .06 * cos(a)), (.17 * sin(a), tall * .86, .17 * cos(a))], .020, IRON, sides=5, per=2)
        for y, r in ((tall * .74, .13), (tall, .235)):
            b.ring((0, y, 0), r, .016, IRON, sides=12, tube=4)
        for k in range(8):
            a = 2 * pi * k / 8
            b.beam((.12 * sin(a), tall * .72, .12 * cos(a)), (.25 * sin(a), tall + .07, .25 * cos(a)), IRON, size=(.030, .016), bow=0)
        b.ball((0, tall * .88, 0), (.17, .13, .17), M.rock("#1d1916"), sides=8, rows=5, dent=(.03, .1))
        for k in range(5):
            b.ball((b.vary(.10), tall * .96 + b.rng.random() * .03, b.vary(.10)), .05, b.rng.choice((M.glass("#b4561e"), M.rock("#28211c"))), sides=5, rows=4)
        b.fire((0, tall * .97, 0), "basket")


def ballista(b, at, yaw):
    """A bolt thrower on its stand, for whatever comes out of the woods."""
    with b.at(at, rot=(0, yaw, 0)):
        for s in (-1, 1):
            b.beam((s * .30, 0, -.30), (0, .42, 0), TIMBER, size=(.08, .08))
        b.beam((0, 0, .42), (0, .40, 0), TIMBER, size=(.08, .08))
        with b.at((0, .46, 0), rot=(-8, 0, 0)):
            b.beam((0, 0, -.62), (0, 0, .58), OLD_TIMBER, size=(.13, .11), face=(0, 1, 0))
            b.box((0, .02, .42), (.44, .20, .10), b.pick(TIMBER), bevel=.012)
            for s in (-1, 1):
                b.tube([(s * .14, .02, .44), (s * .48, .02, .40), (s * .76, .02, .20)], [.045, .038, .022], M.wood("#5d4630"), sides=5, per=2)
                b.tube([(s * .76, .02, .20), (0, .07, -.30)], .010, M.cloth("#a79a7c"), sides=3, per=1)
            b.beam((0, .09, -.30), (0, .09, .72), OLD_TIMBER, size=(.035, .035))
            b.limb([((0, .09, .70), .045), ((0, .09, .88), .004)], IRON, sides=4)
            b.wheel((.09, 0, -.50), .11, TIMBER, rot=(0, 90, 0), spokes=4)


def lean_to(b, side):
    """A sagging shed against the side wall: firewood and barrels kept dry."""
    with b.at((side * 2.70, 0, .02), rot=(0, 90 * side, 0)):
        for x, h in ((-.78, 1.32), (.80, 1.22)):
            b.beam((x, -.2, .56), (x + b.vary(.05), h, .54), OLD_TIMBER, size=(.13, .13))
        b.beam((-.95, 1.36, .54), (.97, 1.24, .54), OLD_TIMBER, size=(.12, .12), bow=.03)
        b.beam((-.95, 1.98, .06), (.95, 1.92, .06), OLD_TIMBER, size=(.12, .10))
        for x in (-.8, 0, .8):
            b.beam((x, 1.98, .04), (x, 1.24, .66), OLD_TIMBER, size=(.07, .08), face=(1, 0, 0))
        b.slope((-1.02, 1.30, .74), (1.04, 1.20, .74), (1.0, 2.02, .04), (-1.0, 2.08, .04), OLD_TIMBER, kind="plank", sag=.09, missing=.08, slip=.10)
        b.firewood((-.30, 0, .30), .95, .72, .40)
        b.barrel((.58, 0, .32), .21, .54)


@model("buildings/castle.glb")
def castle():
    b = Build(17)
    ward(b)
    gatehouse(b)
    keep(b)
    for side, head, roof in ((-1, 6.42, 1.92), (1, 6.12, 1.78)):
        with b.at((side * TURRET_X, 0, TURRET_Z)):
            turret(b, side, head, roof)
        with b.at((side * TOWER_X, 0, TOWER_Z)):
            gate_tower(b, side)

    # On the towers: a beacon to call the farms in, and a ballista.
    with b.at((-TOWER_X, 4.0, TOWER_Z)):
        b.courses(b.circle(.30, 9), 0, .26, DARK_STONE, course=.26, length=.24, depth=.08, cap=True)
        brazier(b, (0, .24, 0), .62)
        b.firewood((.05, 0, -.62), .56, .30, .34, rot=(0, 12, 0))
    ballista(b, (TOWER_X - .02, 4.0, TOWER_Z - .05), 14)
    for x, y, z in ((-.52, 0, -.44), (-.36, 0, -.58), (-.60, 0, -.24), (-.47, .16, -.42)):
        b.boulder((TOWER_X + x, 4.02 + y, TOWER_Z + z), .20, STONE, faces=4, detail=0)

    for s in (-1, 1):
        brazier(b, (s * 1.24, 0, 3.20))
    for x, z, w in ((-.34, 3.50, .62), (.36, 3.46, .70), (-1.02, 3.46, .44)):       # what is left of the paving
        b.slab((x, -.06, z), (w, .09, .34), PAVING)
    lean_to(b, -1)

    # Stores in the yard.
    b.barrel((-.98, WARD, .74), .20, .52, open_top=M.plain("#27333a"))
    b.ladder((-.80, WARD, 1.12), (-1.42, 4.36, 1.62), .34)
    b.crate((1.20, WARD, 1.30), (.46, .38, .44), rot=(0, 18, 0))
    b.crate((1.26, WARD + .38, 1.28), (.34, .28, .34), rot=(0, -9, 0))
    b.sack((.72, WARD, .82), .38, rot=(0, 30, 0))
    b.sack((1.62, WARD, .92), .40, rot=(0, 80, 0))

    # Green things, and stones that have come down.
    with b.at((TOWER_X, 0, TOWER_Z)):
        for a in (34, 58, 80):
            with around(b, a, 1.02):
                b.ivy((0, .2, 0), .75, 2.9 if a == 58 else 2.0, color="#46522b")
    with b.at((-TURRET_X, 0, TURRET_Z)), around(b, -40, .74):
        b.ivy((0, 0, 0), .9, 4.6, color="#46522b")
    with b.at((2.72, 0, -.35), rot=(0, 90, 0)):
        b.ivy((0, 0, 0), 1.2, 1.9, color="#46522b")
    for s in (-1, 1):
        ring = [(s * TOWER_X + 1.24 * sin(radians(a)), TOWER_Z + 1.24 * cos(radians(a))) for a in range(-120, 121, 20) if s * a > -58]
        b.tufts(ring, 16, .34)
        b.tufts([(s * 2.84, .8), (s * 2.84, -1.0)], 8, .34)
        for _ in range(5):
            b.boulder((s * b.rng.uniform(2.9, 3.25), 0, b.rng.uniform(-.9, .8)), b.rng.uniform(.14, .30), STONE, faces=6, detail=0)
    b.tufts([(-2.9, -2.8), (2.9, -2.8)], 14, .38)
    prune(b)
    return b
