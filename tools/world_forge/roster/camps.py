"""Camps nobody would envy: one its owners left in a hurry, and a hermit's hovel against a stone."""
from math import atan2, cos, hypot, pi, sin

from mathutils import Matrix, Vector

from kit import M, OLD_TIMBER, ROPE, Build, ragged, rough, tint
from roster import model
from roster.lairs_wild import MUD_ROCK, beast_skull, campfire, ground_patch, lash, pole, stitch



def bird_skull(b, at, rot=(0, 0, 0), size=.2):
    """A crow's skull, beak along +Z. size: its length."""
    def holes(p, c):
        return tint(c, .12) if abs(p[0]) > .10 and abs(p[2] + .16) < .12 and p[1] < .10 else c
    with b.at(at, rot, size):
        b.limb([((0, 0, -.42), (.06, .06)), ((0, .03, -.34), (.19, .18)), ((0, .04, -.18), (.24, .22)), ((0, .02, -.02), (.16, .16)), ((0, -.01, .10), (.085, .10)), ((0, -.04, .34), (.05, .06)), ((0, -.12, .58), (.008, .008))],
               M.bone("#a2967a"), sides=9, front=(0, 1, 0), paint=holes, crease=60)


def bedroll(b, at, yaw, color, *, length=1.15, rolled=.35):
    """A blanket on the ground with a lumpy pillow end, half thrown back."""
    seed = b.rng.random() * 9
    with b.at(at, (0, yaw, 0)):
        b.box((0, .05, 0), (.50, .09, length), M.cloth("#6d6450"), bevel=.03, cuts=2, dent=(.02, .2))

        def cover(u, v):
            x, z = (u - .5) * .62, length * (.5 - v * (1 - rolled))
            return x, .13 + .035 * rough((x, z, seed), .25) - .09 * abs(u - .5) ** 3 * 8 + .05 * max(0, v - .85) * 6, z
        b.sheet(cover, 7, 9, .022, [M.cloth(color), M.cloth("#8d8267")], colors=lambda u, v: int(.62 < v < .72), dirt=1.4)
        b.ball((.02, .13, -length * .40), (.20, .075, .12), M.cloth("#837963"), sides=9, rows=6, dent=(.015, .12))


def torn_cloth(b, surface, nu, nv, rents, colors):
    """Rotten canvas. surface(u, v) -> point; rents: [(u, v, half width, half height)] torn out of it with ragged edges."""
    def edge(cu, cv, w, h, u, v):
        """How far out from the middle of a rent (u, v) lies (1 = on its torn edge), and the matching point of that edge."""
        x, y = (u - cu) / w, (v - cv) / h
        reach, a = max(1e-6, hypot(x, y)), atan2(y, x)
        rim = 1 + .55 * rough((cos(a) * 1.5, sin(a) * 1.5, cu * 9 + cv), .55)
        return reach / rim, cu + x / reach * rim * w, cv + y / reach * rim * h
    gone = {(i, j) for i in range(nu) for j in range(nv) if any(edge(*e, (i + .5) / nu, (j + .5) / nv)[0] < 1 for e in rents)}

    def knot(i, j):
        u, v = i / nu, j / nv
        cells = [(i - x, j - y) for x in (0, 1) for y in (0, 1) if 0 <= i - x < nu and 0 <= j - y < nv]
        if any(c in gone for c in cells) and not all(c in gone for c in cells):
            _, x, y = min(edge(*e, u, v) for e in rents)
            u, v = (min(1, max(0, x)) if 0 < i < nu else u), (min(1, max(0, y)) if 0 < j < nv else v)
        return surface(u, v)
    w, half = nu + 1, (nu + 1) * (nv + 1)
    pts = [knot(i, j) for j in range(nv + 1) for i in range(nu + 1)]
    faces, tones = [], []
    for i in range(nu):
        for j in range(nv):
            if (i, j) in gone:
                continue
            a, c = j * w + i, (j + 1) * w + i
            new = [(a, a + 1, c + 1, c), (half + c, half + c + 1, half + a + 1, half + a)]
            new += [(p, half + p, half + q, q) for (di, dj), (p, q) in zip(((0, -1), (1, 0), (0, 1), (-1, 0)), ((a, a + 1), (a + 1, c + 1), (c + 1, c), (c, a)))
                    if (i + di, j + dj) in gone or not (0 <= i + di < nu and 0 <= j + dj < nv)]
            faces += new
            tones += [(i * 5 // nu) % len(colors)] * len(new)
    b.solid([p + Vector((0, .016, 0)) for p in pts] + pts, faces, colors, face_colors=tones, crease=60, dirt=1.3)


def arrow(b, tip, tail):
    """Somebody's arrow, still where it landed."""
    p, q = Vector(tip), Vector(tail)
    b.limb([(p, .014), (q, .014)], M.wood("#8a7656"), sides=4)
    with b.at(matrix=Matrix.Translation(q) @ (q - p).to_track_quat("Y", "Z").to_matrix().to_4x4()):
        for a in (0, 120, 240):
            b.plate([(0, -.20), (.045, -.18), (.050, -.05), (0, -.02)], .007, M.cloth("#9b9482"), rot=(0, a, 0), bevel=0)


@model("buildings/poi_abandoned_camp.glb")
def abandoned_camp():
    b = Build(4, dirt=1.3)
    sail = [M.cloth(c) for c in ("#a09471", "#8f8465", "#aea280", "#837a5e")]

    # The tent. Its back pole still stands; the front one snapped and took the ridge down with it.
    with b.at((-.75, 0, -.85), (0, 24, 0)):
        high, low, half, long = 2.15, .42, 1.25, 3.1

        def ridge(t):       # t from the standing end (0) to the fallen end (1)
            return Vector((.10 * sin(4 * t), high + (low - high) * t ** .85 - .20 * sin(pi * t), -long / 2 + long * t))

        def cloth(side):
            seed = 3.0 + side

            def surface(u, v):
                top, wide = ridge(u), half * (1 + .12 * sin(3 * u) + .20 * u)
                foot = Vector((side * wide, .02 + .16 * ragged(u, 5, seed) * (1 - u), top.z + .15 * side * u))
                p = top.lerp(foot, v)
                slump = sin(pi * v) * (.20 + .34 * u) + .10 * abs(sin(7.5 * u + 1.2 * side + .8 * v)) * sin(pi * min(1, v * 1.1))       # pulled into folds by its pegs
                p.y = max(.03 + .05 * abs(rough((u * 4, v * 3, seed), .5)), p.y - slump * min(1, p.y))
                return p + Vector((side * .06 * rough((u * 6, v * 2, seed), .7), .07 * rough((u * 9, v * 6, seed + 4), .8) * min(1, p.y * 2), 0))
            return surface
        torn_cloth(b, cloth(1), 22, 12, [(.30, .78, .15, .30), (.74, .34, .10, .17), (.97, .75, .07, .16)], sail)
        torn_cloth(b, cloth(-1), 22, 12, [(.62, .58, .14, .27), (.24, 1.0, .09, .20), (.95, .92, .08, .18), (.42, 1.0, .05, .12)], sail)
        for x in (-1, 1):       # standing end: crossed poles
            pole(b, (x * .92, -.2, -long / 2 - .02), (-x * .16, high + .32, -long / 2), .050, bend=.01)
        lash(b, ridge(0) + Vector((0, .03, 0)), .11)
        # The ridge pole, under the cloth until it broke: one jagged end has come up through it.
        under = Vector((0, -.055, 0))
        b.tube([ridge(0) + Vector((0, -.02, -.42)), ridge(0) + under, ridge(.25) + under, ridge(.42) + under, ridge(.50) + Vector((.02, .16, 0)), ridge(.56) + Vector((.04, .36, 0))],
               [.050, .055, .054, .052, .050, .044], M.wood("#6d6152"), sides=6, per=2, crease=60)
        for i in range(4):
            c = ridge(.555) + Vector((.04 + b.vary(.03), .35, b.vary(.03)))
            b.limb([(c, .024), (c + Vector((b.vary(.04), .10 + b.rng.random() * .14, .06)), .003)], M.wood("#9a8261"), sides=4)
        b.tube([ridge(.60) + Vector((.10, .02, 0)), ridge(.80) + Vector((.16, .05, 0)), ridge(1.12) + Vector((.34, -.26, 0))], [.030, .050, .046], M.wood("#776a59"), sides=6, per=2, crease=60)
        pole(b, (-.35, .05, long / 2 - .1), (1.05, .10, long / 2 + .55), .046, bend=.02)
        for u, side in ((.08, 1), (.45, 1), (.1, -1), (.5, -1)):        # guy ropes and pegs
            p = cloth(side)(u, 1)
            q = p + Vector((side * .38, -p.y, .05))
            stitch(b, p, q)
            b.beam(q - Vector((side * .03, .08, 0)), q + Vector((side * .06, .16, 0)), OLD_TIMBER, size=(.045, .045))
        for i in range(7):      # mended once, when somebody still cared
            u = .24 + .030 * i
            stitch(b, cloth(-1)(u, .30) + Vector((0, .03, 0)), cloth(-1)(u + .02, .38) + Vector((0, .03, 0)))
        patch = cloth(-1)
        b.sheet(lambda u, v: patch(.10 + .13 * u + .02 * v, .40 + .24 * v) + Vector((-.012, .028, 0)), 4, 4, .012, M.cloth("#7a5c42"), dirt=1.5)

    # Cold for months: ash, a spill of charred ends, grass coming up between the stones.
    ground_patch(b, (.95, 0, 1.05), .95, .85, M.earth("#453b2e"), .05)
    campfire(b, (.95, .03, 1.05), .46)
    b.lathe([(.36, 0), (.24, .10), (.02, .13)], M.plain("#625e56"), center=(.95, .05, 1.05), sides=9, dent=(.03, .2), dirt=.3)
    pole(b, (.42, -.1, 1.02), (.50, .95, 1.06), .040)
    pole(b, (1.55, .04, .72), (.62, .10, 1.72), .036, bend=.02)
    b.lathe([(.05, 0), (.17, .03), (.21, .14), (.19, .24), (.21, .27), (.18, .27), (.15, .16)], M.metal("#4a3f36"), center=(1.62, .17, 1.38), rot=(68, 30, 0), sides=11, cap_color=M.plain("#17130f"))
    b.log((-.35, .12, 1.95), (1.05, .13, 2.35), .155, sides=8)

    # What was not worth carrying, or could not be.
    bedroll(b, (-.72, 0, 1.45), -62, "#6b3a30")
    b.barrel((2.25, .27, -.30), .27, .74, rot=(88, 62, 0), open_top=M.plain("#17120d"))
    with b.at((1.45, 0, -1.55), (0, -24, 0)):
        split_crate(b)
    b.wheel((2.32, .42, 1.55), .56, rot=(-64, -28, 0), spokes=8, broken=3)
    b.beam((1.85, .05, 2.45), (2.62, .06, 2.20), OLD_TIMBER, size=(.06, .05))
    b.sack((.55, 0, -1.10), .44, "#786a50", rot=(0, 30, 68), tied=False)
    arrow(b, (.02, .10, .30), (.20, .78, .62))          # and a reason
    arrow(b, (-.02, .18, 2.02), (.14, .82, 2.26))
    arrow(b, (1.28, .02, -.72), (1.42, .60, -.36))
    for x, z in ((-2.45, 1.35), (2.4, -2.1), (-2.2, 2.2), (.1, 2.75), (2.75, .6), (-2.75, -.4)):
        b.boulder((x, 0, z), b.rng.uniform(.22, .48), b.pick(MUD_ROCK), faces=8, detail=0)
    for x, z in ((.92, 1.0), (.55, 1.35), (1.35, .85), (2.2, 1.55), (2.4, 1.4), (1.4, -1.4), (2.3, -.65), (-.9, 1.75), (-.3, .8), (.3, 2.05), (-1.9, .5), (.2, -.6), (1.9, -1.6)):
        b.tuft((x, -.02, z), b.rng.uniform(.34, .52), "#76803f", n=3)
    b.tufts([(-2.7, 2.4), (-2.7, -2.6), (2.6, -2.6), (2.7, 2.5), (-2.7, 2.4)], 44, .44, "#6f7a3c")
    b.tufts([(-2.3, .9), (-.6, 1.0), (.2, .4), (1.2, -.6), (2.4, .4)], 22, .46, "#7b7f45")
    b.tufts([(-2.4, -.9), (-1.2, .4), (.7, 2.5), (2.2, 2.0)], 12, .50, "#808080", spray="hay")
    # A birch seedling has found the hole in the roof.
    b.tube([(-1.32, -.05, .08), (-1.36, .6, .10), (-1.28, 1.25, .16), (-1.34, 1.85, .12)], [.040, .032, .022, .008], M.bark("#8d877a"), sides=5, per=2)
    tips = [Vector((-1.34, 1.85, .12))]
    for y, way in ((.85, (-.8, .7, .5)), (1.05, (.7, .8, .4)), (1.3, (-.5, .8, -.6)), (1.5, (.5, .9, .3))):
        tips += b.bough((-1.31, y, .13), way, .50, .016, "#8d877a", depth=0, sides=4)
    b.leaves(tips, "birch", .46, "#6b7439", per=2, spread=.10, colors=["#6b7439", "#7b7d3c", "#8a7c3a"])
    for x, z in ((-2.3, -2.3), (.7, -2.4), (2.5, .2), (-2.5, 1.9)):
        b.tuft((x, 0, z), .50, "#5b6a38", spray="fern")
    return b


def split_crate(b):
    """A crate somebody opened with an axe: one side off, the lid slid down, straw and a broken pot spilling out."""
    for x, z, turn_, wide in ((0, -.36, 180, .92), (-.45, 0, 270, .74), (.45, .02, 90, .74)):
        with b.at((x, .02, z), (0, turn_, 0)):
            b.planks(wide, .62, OLD_TIMBER, board=.20, thick=.035, across=True, back=False, missing=.12, uneven=.05)
            for s in (-1, 1):
                b.box((s * (wide / 2 - .05), .31, .05), (.08, .64, .03), b.pick(OLD_TIMBER), bevel=.005)
    with b.at((.12, .02, .86), (-86, 0, 12)):
        b.planks(.92, .62, OLD_TIMBER, board=.20, thick=.035, across=True, back=False, uneven=.06)
    with b.at((-.60, .05, .30), (58, -60, 8)):
        b.planks(.80, .70, OLD_TIMBER, board=.22, thick=.035, back=False, missing=.2, uneven=.06)
    b.ball((0, .12, .02), (.36, .16, .30), M.straw("#7d7050"), sides=9, rows=5, dent=(.04, .2))
    for i in range(7):
        b.card("hay", (b.vary(.3), .14, .10 + b.vary(.25)), (b.vary(1), .35, b.vary(.6) + .5), .34, .34, "#9a8a5c", sway=.1)
    b.lathe([(.10, 0), (.16, .08), (.14, .20), (.09, .25), (.11, .28), (.09, .28)], M.clay("#7a5240"), center=(.55, .13, .72), rot=(74, 40, 0), sides=10, cap_color=M.plain("#17120d"))


@model("buildings/poi_hermit_hut.glb")
def hermit_hut():
    b = Build(6, dirt=1.15)
    # The stone came first; everything else leans on it.
    b.boulder((-.80, -.2, -.45), (1.65, 3.05, 1.75), M.rock("#5d594e"), faces=15, detail=2, rot=(4, 35, 8), dent=(.07, .5))
    b.boulder((-1.28, -.1, .35), (.55, .70, .60), M.rock("#57534a"), faces=9)
    b.boulder((-.30, -.1, -1.15), (.8, .9, .6), M.rock("#57534a"), faces=9)

    # Turf over branches: from high on the stone down to the ground on the right.
    high, low = 2.18, .22

    def roof(u, v, lift=0.0):
        """u from front to back, v from the stone (0) to the ground (1)."""
        x = -.70 + 2.05 * v ** .92
        y = high + (low - high) * v ** 1.45 - .14 * sin(pi * u) * sin(pi * v) + .07 * rough((u * 3, v * 3, 2), .7)
        return Vector((x + .06 * rough((u * 4, v * 4, 6), .8), y + lift, .34 - 1.62 * u + (.16 * rough((v * 5, 1, 3), .5) + .12 * sin(pi * v)) * (1 - u)))
    b.sheet(lambda u, v: roof(u, v, .10 + .05 * rough((u * 6, v * 6, 9), .7)), 14, 18, .20, M.earth("#4d4a2e"), dirt=1.6, crease=75)
    for i in range(9):          # the branches it lies on, sticking out past the front
        v = .03 + .115 * i
        pole(b, roof(0, v, -.05) + Vector((b.vary(.05), b.vary(.04), .14 + b.rng.random() * .26)), roof(1, v, -.06) - Vector((0, 0, b.rng.random() * .15)), .042, bend=.01, sides=5)
    for u in (.06, .5, .97):
        path = [roof(u, v, -.13) for v in (0, .35, .7, 1)]
        b.tube([path[0] + Vector((-.10, .22, 0)), *path, path[-1] + Vector((.10, -.35, 0))], [.050, .055, .055, .050, .045, .04], M.bark("#5d4d3b"), sides=6, per=2)
    b.log((.80, -.2, .34), (.74, 1.36, .30), .065, cut="#6d5a42", sides=7)         # what holds the front up
    lash(b, (.74, 1.24, .31), .09)
    # Woven sticks and mud beside it, and all along the back; the rest is open.
    for k in range(9):
        y = .05 + .095 * k
        far = 1.24 - .28 * max(0, y - .35)
        b.tube([(.76, y, .36), (.90, y + b.vary(.02), .26 + .10 * (k % 2)), (1.04, y, .36 - .10 * (k % 2)), (far, y, .30)], .026, M.bark(b.rng.choice(("#5d4d3b", "#6b5a45"))), sides=4, per=2)
    b.sheet(lambda u, v: Vector((roof(.95, u).x, roof(.95, u, -.08).y * v - .2 * (1 - v), roof(.95, u).z + .03 * rough((u * 4, v * 3, 1), .5))), 9, 5, .10, M.plaster("#5e523f"), crease=70)
    b.ball((.25, .02, -.30), (.95, .08, .85), M.straw("#74684a"), sides=12, rows=5, dent=(.03, .2))
    bedroll(b, (.20, .06, .22), 6, "#5f4a3c", length=1.35)

    # On top it is simply a piece of hillside.
    for i in range(75):
        u, v = b.rng.random(), b.rng.random()
        b.tuft(roof(u, v, .14), b.rng.uniform(.20, .42), b.rng.choice(("#5f6a38", "#6e7340", "#525f33", "#7a7446")), n=2, lean=.6)
    for i in range(18):
        v = .04 + .052 * i
        b.card("moss", roof(.01, v, .12) + Vector((0, 0, .06)), (b.vary(.3), -1, .15), .34, b.rng.uniform(.18, .34), b.rng.choice(("#565c30", "#5f5a36")), face=(0, .2, 1), normal=(0, .6, 1), sway=.2)

    # Drying herbs, charms against whatever walks at night.
    for i in range(7):
        v = .17 + .083 * i
        p = roof(0, v, -.06) + Vector((0, 0, .22))
        q = p - Vector((0, .12 + .07 * (i % 2), 0))
        stitch(b, p, q, .011)
        if i in (1, 4):
            bird_skull(b, q - Vector((0, .08, 0)), (70, b.vary(25), 0), .30)
        else:
            for k in range(3):
                b.card(("fern", "bluebell", "hay")[i % 3], q + Vector((0, .05, 0)), (b.vary(.25), -1, b.vary(.2)), .26, .46, ("#6d6f42", "#808080", "#7a6d4a")[i % 3], face=(b.vary(.8), .3, 1), sway=.4)
            b.ring(tuple(q), .035, .014, ROPE, sides=6, tube=3)
    with b.at((-1.12, 0, 1.02), (0, 16, 5)):
        pole(b, (0, -.2, 0), (0, 1.95, 0), .042, bend=.02)
        b.tube([(-.34, 1.66, 0), (0, 1.74, .03), (.36, 1.62, 0)], [.022, .030, .018], M.bark("#6b5a45"), sides=5)
        lash(b, (0, 1.72, 0), .055)
        beast_skull(b, (0, 2.00, .06), (-4, 0, 0), .50, horns="stag")
        for x, ln in ((-.30, .30), (.32, .22), (.18, .42)):
            stitch(b, Vector((x, 1.66, .01)), Vector((x, 1.66 - ln, .02)), .010)
            bird_skull(b, (x, 1.58 - ln, .03), (60, b.vary(30), 0), .26)
        for k in range(3):
            b.card("fern", (.02, 1.60, .04), (b.vary(.5), -1, .2), .16, .40, "#6d5f48", face=(0, 0, 1), sway=.5)

    # Supper, fuel, a pot.
    at = (-.42, 0, 1.08)
    campfire(b, at, .26)
    b.fire((at[0], .10, at[2]), "campfire")
    b.firewood((1.02, 0, .92), .72, .62, .42, rot=(0, -12, 0))
    b.lathe([(.05, 0), (.11, .03), (.14, .11), (.12, .18), (.135, .20), (.11, .20)], M.metal("#403a35"), center=(-.06, 0, 1.30), sides=10, cap_color=M.plain("#3b3a22"))
    b.log((.52, .11, 1.34), (.98, .11, 1.46), .115, sides=8)
    b.log((1.28, .14, 1.38), (1.29, -.1, 1.38), .13, sides=8, bow=0)            # chopping block
    b.tufts([(-1.4, .9), (-1.4, -1.3), (1.4, -1.3), (1.4, .6)], 26, .30)
    for x, z in ((-.48, .50), (1.38, .1), (-1.35, .75)):
        b.tuft((x, 0, z), .36, "#56653a", spray="fern")
    return b
