"""The smithy: a slated stone house with an open forge under a scorched lean-to and one great chimney."""
from math import cos, pi, sin

import numpy as np
from mathutils import Matrix, Vector

from kit import DARK_STONE, GLASS, IRON, M, OLD_TIMBER, STONE, TIMBER, Build, mix, rough
from roster import model

HX, HW, FRONT, BACK = 1.22, 2.24, 1.52, -1.70       # the house: middle, width, front and back walls
FLOOR, EAVE, TOP = 1.90, 2.56, 3.92                 # top of the stone storey, of the side walls, of the roof
FIRE = Vector((-1.42, .90, .20))
BLACK_STONE = [M.stone(c) for c in ("#4a4742", "#3f3d3a", "#56524b", "#454240")]
SOOTY_SLATE = [M.slate(c) for c in ("#4d4c49", "#43433f", "#59564f", "#5f5b52", "#3e3f3f", "#54504a")]
COAL = [M.plain(c) for c in ("#1b1918", "#262322", "#312e2b")]
RUST = [M.metal(c) for c in ("#57443a", "#4c423d", "#614635", "#4a4846")]
CHARRED = [M.wood(c) for c in ("#3f342b", "#4a3c30", "#372e27")]


def soot(b, at, reach, amount):
    """Blacken everything already built near ``at``, thickest close by."""
    for p in b.parts:
        far = np.linalg.norm(p["pos"][p["corners"]] - np.array(at), axis=1)
        dark = 1 - amount * np.exp(-(far / reach) ** 2)
        dark[np.array(p["mats"]) & GLASS != 0] = 1
        p["cols"] = p["cols"] * dark[:, None]


def on_roof(corners, u, v, *, sag=.0, lift=.06, spin=0.0):
    """Placement for something lying on a roof slope: x along the eave, y up the slope, z out of it."""
    a, b, c, d = (Vector(p) for p in corners)
    low, high = a + (b - a) * u, d + (c - d) * u
    x = (b - a).normalized()
    z = x.cross((high - low).normalized())
    y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4() @ Matrix.Rotation(spin * pi / 180, 4, "Z")
    dip = sag * sin(pi * u) * (.35 + .65 * v)
    return dict(pos=low + (high - low) * v + z * lift - Vector((0, dip, 0)), matrix=m)


def iron_sheet(b, width, height):
    """A hammered sheet nailed over a hole, one corner lifting."""
    seed, lift = b.rng.random() * 9, [b.rng.uniform(0, .02) for _ in range(3)] + [b.rng.uniform(.04, .10)]
    b.rng.shuffle(lift)

    def beaten(u, v):
        x, y = (u - .5) * width, (v - .5) * height
        curl = lift[0] * (1 - u) * (1 - v) + lift[1] * u * (1 - v) + lift[2] * u * v + lift[3] * (1 - u) * v
        return x + .03 * rough((v, seed, 0), .5), y + .03 * rough((u, seed, 5), .5), curl + .010 * rough((x, y, seed), .16)
    b.sheet(beaten, 4, 4, .014, b.pick(RUST), crease=25, dirt=1.6, ao=.5)
    for x in (-1, 1):
        for y in (-1, 1):
            b.box((x * (width / 2 - .05), y * (height / 2 - .05), .018), (.035, .035, .03), IRON, rot=(0, 0, 45), bevel=0)


def block(b, at, size, color, *, rot=(0, 0, 0)):
    """One rough-squared stone, cheap enough to use by the dozen. ``at`` is its middle."""
    x, y, z = (v / 2 for v in size)
    v = [(sx * x * b.rng.uniform(.88, 1.04), sy * y * b.rng.uniform(.86, 1.04), sz * z * b.rng.uniform(.88, 1.04))
         for sy in (-1, 1) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    with b.at(at, (rot[0] + b.vary(2), rot[1] + b.vary(3), rot[2] + b.vary(2))):
        b.solid(v, [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], b.pick(color), bevel=min(size) * .16, crease=30)


def house(b):
    stone, mid, deep = STONE[1:4] + DARK_STONE, (FRONT + BACK) / 2, FRONT - BACK
    left = HX - HW / 2
    door = (1.20 - left - .46, -.25, 1.20 - left + .46, 1.56)
    right = left + HW
    b.courses([(left, FRONT), (right, FRONT)], -.25, FLOOR, stone, closed=False, course=.26, length=.44, proud=.06, holes=[door])
    b.courses([(right, FRONT), (right, BACK)], -.25, FLOOR, stone, closed=False, course=.31, length=.58, proud=.06)
    b.courses([(right, BACK), (left, BACK)], -.25, FLOOR, stone, closed=False, course=.38, length=.75, proud=.05)
    b.box((left + .08, FLOOR / 2, mid), (.16, FLOOR, deep), M.masonry("#57534c"), bevel=0)
    for x, z in ((left + .12, FRONT - .10), (right - .12, FRONT - .10), (right - .12, BACK + .10), (left + .12, BACK + .10)):      # great corner stones
        for i in range(6):
            wide = (i + (x > HX)) % 2
            block(b, (x, -.06 + i * .345, z), ((.44, .27)[wide], .33, (.30, .46)[wide]), stone)

    # The upper storey: smoked daub between dark timbers.
    daub = M.plaster("#8f836d")
    with b.at((HX, FLOOR, FRONT)):
        b.plaster(HW, EAVE - FLOOR, daub, gable=TOP - EAVE - .06, holes=[(-.27, .16, .27, .60)], fallen=.18)
    with b.at((HX, FLOOR, BACK), rot=(0, 180, 0)):
        b.plaster(HW, EAVE - FLOOR, daub, gable=TOP - EAVE - .06, fallen=.10, step=.36)
    with b.at((right, FLOOR, mid), rot=(0, 90, 0)):
        b.plaster(deep, EAVE - FLOOR, daub, fallen=.12, step=.33)
        b.beam((-deep / 2, .05, .03), (deep / 2, .05, .03), CHARRED, size=(.16, .14))
        for x in (-.9, .0, .9):
            b.beam((x, .1, .02), (x + b.vary(.05), EAVE - FLOOR - .16, .02), TIMBER, size=(.13, .12))
    f, w = FRONT + .02, HW / 2
    b.beam((HX - w - .10, FLOOR + .05, f + .03), (HX + w + .10, FLOOR + .03, f + .03), CHARRED, size=(.21, .22))
    b.beam((HX - w + .02, EAVE + .01, f), (HX + w - .02, EAVE - .02, f), TIMBER, size=(.17, .16))
    for x in (-w + .06, -.38, .38, w - .06):
        b.beam((HX + x, FLOOR + .1, f), (HX + x + b.vary(.02), EAVE, f), TIMBER, size=(.15, .15))
    for s in (-1, 1):
        b.beam((HX + s * (w - .16), FLOOR + .16, f - .01), (HX + s * .46, EAVE - .04, f - .01), TIMBER, size=(.11, .11), bow=.04)
        b.beam((HX + s * .72, EAVE + .10, f - .01), (HX + s * .10, EAVE + .82, f - .01), TIMBER, size=(.12, .11), bow=.03)
        for y in (.13, .98):       # corner irons
            b.box((HX + s * (w - .06), FLOOR + y * .62 + .02, f + .085), (.20, .06, .02), IRON, bevel=.004, rot=(0, 0, b.vary(3)))
    b.beam((HX, EAVE + .1, f), (HX, TOP - .16, f), TIMBER, size=(.15, .14))
    b.window((HX, FLOOR + .38, FRONT + .01), .46, .40, frame=TIMBER, panes=(3, 2))
    b.door((1.20, 0, FRONT + .03), .84, 1.50, [M.wood("#4d3b2d"), M.wood("#43352a"), M.wood("#574434")], frame=CHARRED, step=None)
    b.slab((1.18, -.05, FRONT + .28), (1.14, .17, .44))


def roofs(b):
    """Slate on the house, patched with iron; scorched boards and more iron over the forge. A louvre lets the smoke out."""
    front, back, w = FRONT + .30, BACK - .20, HW / 2 + .20
    low = EAVE - .20 * (TOP - EAVE) / (HW / 2)
    right = ((HX + w, low, front), (HX + w, low, back), (HX, TOP, back), (HX, TOP, front))
    left = ((HX - w, low, back), (HX - w, low, front), (HX, TOP, front), (HX, TOP, back))
    b.slope(*right, SOOTY_SLATE, kind="slate", size=(.27, .40), sag=.12, missing=.04, slip=.10, seed=2)
    b.slope(*left, SOOTY_SLATE, kind="slate", size=(.27, .40), sag=.12, missing=.04, slip=.10, seed=6)
    b.ridge((HX, TOP + .02, front + .02), (HX, TOP + .02, back - .02), [SOOTY_SLATE[0], RUST[1], SOOTY_SLATE[2]], kind="slate", size=.18, sag=.12)
    for corners, spots in ((right, ((.20, .28, .62, .50, 4), (.62, .62, .52, .62, -5), (.43, .20, .44, .40, 9))),
                           (left, ((.80, .55, .60, .56, -6), (.90, .22, .42, .46, 5), (.34, .40, .60, .50, 3)))):
        for u, v, wide, high, spin in spots:
            with b.at(**on_roof(corners, u, v, sag=.12, lift=.05, spin=spin)):
                iron_sheet(b, wide, high)
    for z in (front - .03, back + .03):             # barge boards, rafters behind them
        for s in (-1, 1):
            b.beam((HX + s * (w + .01), low - .10, z), (HX + s * .03, TOP - .08, z), CHARRED, size=(.06, .20), face=(0, 1, 0), bow=.015)
    for i in range(7):
        z = BACK + .2 + i * (FRONT - BACK - .4) / 6
        b.beam((HX + HW / 2 - .1, EAVE - .10, z), (HX + w - .05, low - .17, z), TIMBER, size=(.09, .10))

    # Smoke louvre astride the ridge: slats between four posts under its own little roof.
    z0, z1, y0, y1 = -.62, .26, TOP - .32, TOP + .30
    b.box((HX, (y0 + y1) / 2, (z0 + z1) / 2), (.34, y1 - y0, z1 - z0 - .06), M.wood("#17120e"), bevel=0)
    for x in (-.22, .22):
        for z in (z0, z1):
            b.beam((HX + x, y0, z), (HX + x + b.vary(.02), y1 + .05, z), CHARRED, size=(.09, .09))
        for i in range(4):
            y = y0 + .20 + i * .13
            if (x, i) != (.22, 2):
                b.box((HX + x * 1.08, y, (z0 + z1) / 2), (.13, .022, z1 - z0 - .04), b.pick(OLD_TIMBER), rot=(b.vary(2), 0, -38 if x > 0 else 38), bevel=0)
    for z, s in ((z1, 1), (z0, -1)):
        for i in range(4):
            b.box((HX, y0 + .24 + i * .12, z + s * .02), (.36, .022, .12), b.pick(OLD_TIMBER), rot=(38 * s, 0, b.vary(4)), bevel=0)
    top = [(HX + .42, y1 - .06, z1 + .16), (HX + .42, y1 - .06, z0 - .16), (HX, y1 + .28, z0 - .16), (HX, y1 + .28, z1 + .16)]
    b.slope(*top, CHARRED + OLD_TIMBER[:2], kind="shingle", size=(.17, .26), sag=.03)
    b.slope(*[(2 * HX - x, y, z) for x, y, z in (top[1], top[0], top[3], top[2])], CHARRED + OLD_TIMBER[:2], kind="shingle", size=(.17, .26), sag=.03)
    b.ridge((HX, y1 + .30, z1 + .18), (HX, y1 + .30, z0 - .18), RUST, kind="plank", size=.11, sag=.02)

    # The lean-to falls away from the house wall.
    lean = ((-2.46, 1.80, -1.80), (-2.46, 1.76, .74), (.13, 2.44, .74), (.13, 2.44, -1.80))
    b.slope(*lean, CHARRED + OLD_TIMBER, kind="plank", size=(.23, 9), sag=.10, missing=.0, seed=4)
    for u, v, wide, high, spin in ((.83, .22, .62, .74, 3), (.90, .72, .44, .66, -4), (.60, .88, .60, .50, 6), (.63, .39, .30, 1.24, 0)):
        with b.at(**on_roof(lean, u, v, sag=.10, lift=.085, spin=spin)):
            iron_sheet(b, wide, high)
    b.beam((-2.40, 1.62, .62), (.10, 2.26, .62), CHARRED, size=(.18, .16), bow=.02)
    b.beam((-2.28, 1.66, -1.62), (-2.28, 1.64, .66), CHARRED, size=(.15, .15))
    for i in range(6):
        x = -2.30 + i * .45
        b.beam((x, 1.82 + (x + 2.46) * .25 - .12, .30), (x + b.vary(.03), 1.80 + (x + 2.46) * .25 - .10, .79), CHARRED, size=(.09, .10))
    for x, z, h in ((-2.24, .60, 1.66), (-2.24, -1.60, 1.70), (.0, .60, 2.20)):
        b.beam((x, -.25, z), (x + b.vary(.04), h, z), CHARRED, size=(.20, .20))
        block(b, (x, .0, z), (.38, .22, .36), BLACK_STONE)
    b.beam((-2.22, 1.10, .60), (-1.78, 1.76, .60), CHARRED, size=(.11, .11), bow=.05)
    b.beam((-.02, 1.62, .60), (-.44, 2.12, .60), CHARRED, size=(.11, .11), bow=.05)


def forge(b):
    """The hearth, breast high and waist deep in ash, under its hood and stack."""
    fx, fz = FIRE.x, FIRE.z
    b.courses(b.rect(1.30, 1.08, (fx, fz)), -.25, .78, BLACK_STONE + DARK_STONE[:1], course=.22, length=.36, proud=.06)
    for x, z, w, d in ((-.54, -.28, .30, .52), (-.53, .28, .32, .56), (.53, -.18, .30, .72), (.54, .38, .30, .36), (-.19, .43, .42, .28), (.22, .44, .36, .26), (0, -.42, .76, .26)):
        block(b, (fx + x, .84, fz + z), (w, .19, d), BLACK_STONE)       # kerb round the pit
    b.box((fx, .80, fz), (.80, .06, .62), M.earth("#2b2622"), bevel=0)

    def heat(p, c):
        t = min(1.0, max(0.0, .5 + .75 * rough(p, .13, 3)))
        return mix("#7e2410", "#f06f20", t)        # stay redder than this: the shader keeps only true embers alight by day
    with b.at((fx, 0, fz)):
        b.body([(.80, .38, .29), (.88, .34, .26), (.955, .20, .16), (.985, .04, .03)], M.glass("#d9581e"), sides=20, dent=(.05, .11), paint=heat, crease=80)
        for i in range(36):         # coals, thicker towards the rim
            a, r = b.rng.random() * 2 * pi, b.rng.uniform(.03, 1) ** .55
            b.boulder((.37 * r * cos(a), .965 - .13 * r * r, .28 * r * sin(a)), b.rng.uniform(.055, .10), b.pick(COAL), faces=4, detail=-1, sink=.4)
    b.fire((fx, .99, fz), "basket")
    for a, ln in ((25, .85), (62, .70)):            # work left in the fire
        with b.at((fx + .05, .95, fz + .06), rot=(8, a, 0)):
            b.box((0, 0, ln * .60), (.040, .032, ln * .8), IRON, bevel=0)
            b.box((0, 0, ln * .12), (.045, .036, ln * .24), M.glass("#e86c22"), bevel=0)

    with b.at((fx, 0, -.72), rot=(0, 0, -1.2)):     # the stack: a broad breast, two shoulders, then up
        b.box((0, .85, 0), (1.22, 2.2, .76), M.masonry("#45423e"), bevel=0)
        b.courses(b.rect(1.26, .80), 1.82, 2.56, BLACK_STONE, course=.24, length=.42, proud=.05)
        b.courses(b.rect(1.10, .78), 2.54, 2.80, BLACK_STONE + DARK_STONE, course=.24, length=.36, proud=.05)
        b.courses(b.rect(.92, .74), 2.78, 4.46, DARK_STONE + BLACK_STONE[:2] + STONE[1:3], course=.24, length=.40, proud=.06, batter=.035)
        for s in (-1, 1):           # weathering stones on the shoulders
            for z in (-.20, .21):
                block(b, (s * .57, 2.62, z), (.22, .13, .44), DARK_STONE, rot=(0, 0, -s * 24))
                block(b, (s * .48, 2.86, z), (.22, .13, .42), DARK_STONE, rot=(0, 0, -s * 26))
        b.courses(b.rect(1.02, .86), 4.42, 4.60, DARK_STONE + STONE[1:2], course=.18, length=.34, proud=.04)
        b.box((0, 4.60, 0), (.62, .03, .46), M.plain("#100e0c"), bevel=0)
        for x, z, w, d in ((-.40, .19, .22, .42), (-.41, -.22, .22, .40), (.02, .34, .56, .20), (-.03, -.35, .56, .20), (.40, -.24, .22, .34)):
            block(b, (x, 4.64, z), (w, .14, d), BLACK_STONE)       # rim, one stone gone
        for y in (3.28, 4.02):      # iron straps hold the cracked stack together
            for z in (-1, 1):
                b.box((0, y, z * .415), (.94, .07, .022), b.pick(RUST), rot=(0, 0, b.vary(1.5)), bevel=0)
            for x in (-1, 1):
                b.box((x * .505, y, 0), (.022, .07, .84), b.pick(RUST), bevel=0)
    # Iron hood reaching over the back of the fire.
    y0, y1, z0, z1 = 1.42, 2.06, -.34, .06
    v = [(fx - .58, y0, z0), (fx + .58, y0, z0), (fx + .58, y0, z1), (fx - .58, y0, z1), (fx - .34, y1, z0), (fx + .34, y1, z0), (fx + .34, y1, z0 + .1), (fx - .34, y1, z0 + .1)]
    b.solid(v, [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], M.metal("#3e3b39"), cuts=2, dent=(.02, .2))
    b.box((fx, y0 + .02, z1 + .01), (1.20, .09, .03), RUST[1], bevel=.006)

    # A low wall on the weather side, boards at the back.
    b.courses([(-2.24, -1.6), (-2.24, .46)], -.25, .92, BLACK_STONE + DARK_STONE, closed=False, course=.29, length=.50)
    for i in range(5):
        block(b, (-2.19, .94, -1.42 + i * .40), (.36, .15, .42), DARK_STONE)
    with b.at((-1.10, 0, -1.68), rot=(0, 180, 0)):
        b.planks(2.3, 1.85, CHARRED, board=.24, missing=.06)


def bellows(b):
    """Great leather bellows on a trestle: nose in the fire, pole overhead."""
    n = 14

    def outline(grow):
        """Pear shape: nose at z 0, broad butt at z 1."""
        pts = []
        for k in range(n):
            a = 2 * pi * k / n
            t = .5 - .5 * cos(a)
            pts.append((sin(a) * (.10 + .24 * t ** .8) * grow, .10 + t * .92 * (.5 + .5 * grow)))
        return pts
    with b.at((-.74, .82, .30), rot=(0, 34, 0)):
        def height(z, k):           # k: 0 bottom board .. 1 top board, hinged at the nose
            return .02 + k * (.06 + .42 * z)
        folds = 8
        verts, faces = [], []
        for k in range(folds + 1):
            verts += [(x, height(z, k / folds), z) for x, z in outline(.98 if k % 2 == 0 else .80)]
        for k in range(folds):
            faces += [(k * n + j, k * n + (j + 1) % n, k * n + n + (j + 1) % n, k * n + n + j) for j in range(n)]
        faces += [tuple(range(n)), tuple(range(folds * n, folds * n + n))]
        b.solid(verts, faces, M.leather("#6b4630"), crease=30, dent=(.012, .2))
        for k, paint in ((0, OLD_TIMBER[1]), (1, M.wood("#75583c"))):
            pts = outline(1.06)
            v = [(x, height(z, k) + dy, z) for dy in (0, .045) for x, z in pts]
            b.solid(v, [(j, (j + 1) % n, n + (j + 1) % n, n + j) for j in range(n)] + [tuple(range(n)), tuple(range(n, 2 * n))], paint, grain="z")
        for z in (.35, .72):
            b.beam((-.30, height(z, 1) + .07, z), (.30, height(z, 1) + .07, z), TIMBER, size=(.07, .06), face=(0, 1, 0))
        b.tube([(0, .05, .12), (0, .04, -.10), (0, .07, -.30)], [.055, .045, .032], IRON, sides=7, per=2)
        for x in (-.26, .26):       # trestle
            b.beam((x * 1.1, -.92, .80), (x, .0, .74), TIMBER, size=(.10, .10))
        b.beam((-.10, -.92, .22), (0, .0, .26), TIMBER, size=(.10, .10))
        b.beam((-.34, -.04, .74), (.34, -.04, .74), TIMBER, size=(.10, .10))
        b.tube([(0, height(.95, 1) + .04, .95), (.01, .95, .97)], .012, IRON, sides=4, per=1)


def anvil(b):
    """Horn to the left, heel to the right, on an oak stump bound with iron."""
    steel, face = M.metal("#4c5054"), M.metal("#8a8f92")
    b.log((0, -.10, 0), (.01, .46, .01), .27, "#54453a", cut="#8d7252", sides=11)
    b.ring((0, .34, 0), .285, .014, IRON, height=.06, sides=14, tube=4)
    with b.at((0, .46, 0)):
        b.box((0, .045, 0), (.50, .09, .32), steel, bevel=.02, taper=(.86, .84))
        b.box((0, .15, 0), (.34, .14, .21), steel, bevel=.02, taper=(.86, .9))
        b.box((.05, .27, 0), (.56, .13, .23), steel, bevel=.018, taper=(1.04, 1.0))
        b.box((.05, .345, 0), (.58, .025, .235), face, bevel=.006)
        b.limb([((-.20, .285, 0), (.105, .062)), ((-.34, .295, 0), (.088, .050)), ((-.47, .315, 0), (.055, .034)), ((-.58, .345, 0), (.012, .010))], face, sides=10, front=(0, 1, 0))
        b.box((.28, .362, .04), (.035, .012, .035), M.plain("#141210"), bevel=0)
        # The smith put the hammer down across a glowing bar.
        with b.at((.02, .385, .02), rot=(0, 62, 0)):
            b.tube([(0, .02, -.02), (.0, .025, .50)], .021, M.wood("#7a5c3e"), sides=6, per=1)
            b.box((0, .035, 0), (.22, .085, .085), M.metal("#5b5e60"), bevel=.012)
    for s in (-1, 1):
        b.box((s * .19, .47, .13), (.06, .05, .05), IRON, bevel=.008)


def wheel_rim(b):
    """A cartwheel being tyred: felloes and hub, half its spokes."""
    b.wheel((0, .47, 0), .45, [M.wood("#8a6d4c"), M.wood("#7c6044")], spokes=10, broken=4)
    for k in range(6):              # joints between the felloes
        a = 2 * pi * k / 6 + .2
        b.box((.45 * cos(a), .47 + .45 * sin(a), .038), (.10, .020, .02), IRON, rot=(0, 0, a * 180 / pi), bevel=0)


def horseshoe(b, at, r=.085, spin=0.0):
    with b.at(at, rot=(0, 0, spin)):
        pts = [((r * sin(a) * (1 if abs(a) < 2 else .9), -r * 1.15 * cos(a), 0), (.022 if abs(a) < 1.9 else .017, .010)) for a in np.linspace(-2.55, 2.55, 9)]
        b.limb(pts, b.pick([IRON, RUST[1], RUST[3]]), sides=4, crease=60)


def tongs(b, at, length=.62, lean=0.0):
    with b.at(at, rot=(0, 0, lean)):
        for s in (-1, 1):
            b.tube([(s * .055, 0, 0), (s * .035, -length * .4, 0), (-s * .012, -length * .72, .008 * s), (-s * .05, -length * .84, .008 * s), (-s * .015, -length, 0)], .014, IRON, sides=5, per=2)


def coal(b, x, z, r):
    """A heap of coal with the shovel left standing in it."""
    with b.at((x, 0, z)):
        b.body([(-.10, r * 1.05, r * .85), (.03, r, r * .82), (.20, r * .62, r * .52), (.33, r * .24, r * .2), (.36, .03, .03)], COAL[0], sides=12, cuts=1, dent=(.07, .16), crease=25)
        for _ in range(22):
            a, k = b.rng.random() * 2 * pi, b.rng.random() ** .7
            b.boulder((r * k * 1.12 * cos(a), max(0, .32 * (1 - k * 1.05)), r * .92 * k * sin(a)), b.rng.uniform(.08, .15), b.pick(COAL), faces=6, detail=-1, sink=.3)
        with b.at((.10, .22, .02), rot=(-16, 20, 14)):
            b.tube([(0, 0, 0), (.01, .45, 0), (0, .88, 0)], .022, M.wood("#7d6245"), sides=6, per=2)
            b.box((0, .90, 0), (.17, .035, .035), M.wood("#7d6245"), bevel=.008)
            b.plate([(-.10, -.18), (.10, -.18), (.11, .06), (-.11, .06)], .016, IRON, bevel=0, cuts=1, dent=(.012, .1))


def yard(b):
    with b.at((-.72, 0, 1.36), rot=(0, 14, 0)):
        anvil(b)
    coal(b, -1.93, 1.30, .41)
    b.barrel((-1.38, -.04, 1.24), .27, .52, open_top=M.plain("#1b2528"))           # quench tub, tongs in it
    with b.at((-1.30, .50, 1.20), rot=(10, 30, 192)):
        tongs(b, (0, .22, 0), .66)
    with b.at((.31, -.02, FRONT + .24), rot=(-11, 6, 3)):
        wheel_rim(b)
    # Tools on the wall between forge and door.
    b.box((.38, 1.44, FRONT + .07), (.52, .09, .05), b.pick(OLD_TIMBER), rot=(0, 0, 2), bevel=.01)
    for x, y, spin in ((.20, 1.36, 4), (.38, 1.33, -8), (.55, 1.37, 10), (.30, 1.62, 5), (.49, 1.64, -4)):
        horseshoe(b, (x, y, FRONT + .115), .075, spin)
    # Iron along the lean-to's beam: shoes for luck and for sale, tongs, a chain.
    for x, spin in ((-1.62, 5), (-1.36, -12), (-1.12, 6)):
        horseshoe(b, (x, 1.80 + (x + 2.24) * .25, .72), .085, spin)
    for x, ln in ((-.80, .60), (-.56, .52)):
        tongs(b, (x, 1.94 + (x + 2.24) * .25 - .10, .735), ln, b.vary(5))
    # Bar stock stood in a broken barrel under the sign.
    b.barrel((2.10, -.03, FRONT + .22), .20, .56, open_top=M.plain("#120f0d"))
    for i in range(9):
        a = i * 2.4
        x, z = 2.10 + .11 * cos(a), FRONT + .22 + .10 * sin(a)
        b.box((x + .05 * cos(a), .68 + .07 * (i % 4), z + .02 * sin(a)), (.034, 1.05 + .10 * (i % 3), .034), b.pick(RUST + [IRON]), rot=(b.vary(5), a * 57, -5 * cos(a)), bevel=0)
    # The sign: a hammer of black iron on a board, hung from an arm.
    y, z = 2.02, FRONT + .36
    b.beam((2.06, y + .02, FRONT), (2.06, y + .05, z + .10), CHARRED, size=(.10, .10))
    b.beam((2.06, y - .30, FRONT + .04), (2.06, y - .02, z - .08), CHARRED, size=(.07, .07))
    with b.at((2.06, y - .06, z), rot=(0, -4, 3)):
        for s in (-1, 1):
            b.tube([(s * .20, 0, 0), (s * .20, -.12, 0)], .012, IRON, sides=4, per=1)
        b.box((0, .0, 0), (.48, .035, .035), IRON, bevel=.004)
        with b.at((0, -.68, 0)):
            b.planks(.62, .56, [M.wood("#8d7650"), M.wood("#7e6846")], board=.19, across=True, back=False, uneven=.01)
            for s in (-1, 1):
                b.box((s * .29, .28, .045), (.045, .60, .03), IRON, bevel=.004)
            with b.at((.03, .27, .075), rot=(0, 0, 24)):
                b.box((0, -.07, 0), (.075, .40, .05), M.wood("#4a3626"), bevel=.01)
                b.box((.01, .13, .01), (.32, .15, .08), M.metal("#33363a"), bevel=.018)
                b.box((-.16, .13, .01), (.05, .17, .09), M.metal("#7b8084"), bevel=.01)
    b.lantern((.62, 1.86, FRONT + .30), .20, hang=.05)
    b.beam((.62, 2.10, FRONT), (.62, 2.13, FRONT + .36), IRON, size=(.04, .04))
    # Scale, clinker and weeds.
    for _ in range(9):
        b.boulder((b.rng.uniform(-2.2, .4), 0, b.rng.uniform(.95, 1.80)), b.rng.uniform(.05, .11), b.pick(COAL), faces=5, detail=-1)
    b.tufts([(HX + HW / 2 + .08, FRONT), (HX + HW / 2 + .08, BACK), (-2.3, BACK - .04), (-2.44, .3)], 20, .30)
    for i in range(4):
        b.boulder((HX + HW / 2 + .10, 0, b.rng.uniform(BACK, FRONT)), b.rng.uniform(.12, .24), faces=6, detail=-1)


@model("buildings/blacksmith.glb")
def blacksmith():
    b = Build(14)
    house(b)
    roofs(b)
    forge(b)
    bellows(b)
    soot(b, FIRE + Vector((0, .5, -.2)), 1.15, .50)
    soot(b, (FIRE.x, 4.72, -.72), .95, .72)
    soot(b, (FIRE.x + .1, 2.3, -.5), .95, .45)
    soot(b, (.1, 2.3, .8), .8, .35)
    soot(b, (HX, TOP + .1, -.18), .75, .45)
    yard(b)
    return b
