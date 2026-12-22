"""The marketplace: a boarded trader's hall, its front open behind a striped awning and sagging counters of produce,
with a goods hoist sticking out of a lopsided clay-tile roof."""
from math import cos, pi, sin

from kit import CLAY, DARK_STONE, GLOW, IRON, M, MOSS_GREEN, OLD_TIMBER, ROPE, STONE, THATCH, TIMBER, Build, mix, tint
from roster import model

SIDE, FRONT, BACK = 2.0, 1.02, -1.80        # outside of the walls
STALL = .36                                 # the open stall is left of this post, the door bay right of it
TOP, MID, PITCH = 1.82, -.39, .92           # wall top; the roof's middle line and steepness
PEAK_L, PEAK_R = (-1.02, 3.24, MID), (SIDE + .16, 3.40, MID)       # hipped on the left, gabled on the right
HOIST = 1.44
BOARDS = [M.wood(c) for c in ("#71675a", "#665b4d", "#7b7060", "#5d5347")]
RED, CREAM = "#7f3d33", "#a3977a"


def eave(z):
    return 3.32 - PITCH * abs(z - MID)


def hall(b):
    b.courses(b.rect(2 * SIDE, FRONT - BACK, (0, (FRONT + BACK) / 2)), -.24, .30, STONE + DARK_STONE[:2], course=.26, length=.48, proud=.06,
              holes=[(2.44, -.3, 3.30, .4)], skip=lambda x, y, z: z < BACK + .05)
    b.box((0, .02, (FRONT + BACK) / 2), (2 * SIDE - .2, .10, FRONT - BACK - .2), M.earth("#5a5042"), bevel=0)
    # The door bay, boarded; the stall beside it stays open to a dark store.
    middle, wide = (STALL + SIDE) / 2, SIDE - STALL
    with b.at((middle, .26, FRONT)):
        b.planks(wide, TOP - .26, BOARDS, board=.17, holes=[(.87 - middle - .36, -.1, .87 - middle + .36, 1.02), (1.66 - middle - .19, .46, 1.66 - middle + .19, .92)], uneven=.02)
    b.box(((STALL - SIDE) / 2, 1.0, -.35), (STALL + SIDE - .1, 1.9, 1.7), M.wood("#1d1712"), bevel=0)
    for s in (-1, 1):
        with b.at((s * SIDE, .26, (FRONT + BACK) / 2), rot=(0, s * 90, 0)):
            for half in (-1, 1):        # two bays: a wall wider than it is high would get its grain lying down
                with b.at((half * (FRONT - BACK) / 4, 0, 0)):
                    b.planks((FRONT - BACK) / 2, TOP - .26, BOARDS, board=.21, missing=.04, uneven=.03)
            b.beam((-1.36, .80, .06), (1.36, .84 + b.vary(.04), .06), OLD_TIMBER, size=(.12, .07))
    with b.at((0, .0, BACK), rot=(0, 180, 0)):
        b.planks(2 * SIDE, TOP, BOARDS, board=.30, uneven=.03)
    # Boards up into the right-hand gable.
    for i in range(11):
        z = BACK + (i + .5) * (FRONT - BACK) / 11
        h = eave(z) + .02 - TOP
        if h > .1:
            b.box((SIDE + .01, TOP + h / 2 - .04, z), (.05, h, .24), b.pick(BOARDS), rot=(b.vary(1.5), 0, 0), bevel=0)
    # Its frame.
    for x, lean in ((-SIDE + .06, .03), (-.82, -.02), (STALL, .02), (SIDE - .04, -.03)):
        b.beam((x, -.25 if x < STALL else .2, FRONT + .03), (x + lean, TOP + .04, FRONT + .03), TIMBER, size=(.17, .17), bow=.02)
    b.beam((-SIDE - .08, TOP - .06, FRONT + .04), (SIDE + .08, TOP - .02, FRONT + .04), TIMBER, size=(.17, .15), bow=.012)
    for x, s in ((-SIDE + .1, 1), (STALL - .04, -1)):
        b.beam((x, TOP - .55, FRONT + .02), (x + s * .46, TOP - .10, FRONT + .02), OLD_TIMBER, size=(.10, .10), bow=.04)
    for s in (-1, 1):
        b.beam((s * (SIDE - .04), -.2, BACK + .04), (s * (SIDE - .04), TOP, BACK + .04), TIMBER, size=(.17, .17))
    b.beam((SIDE + .05, TOP, BACK), (SIDE + .05, TOP + .03, FRONT), TIMBER, size=(.15, .12))
    b.beam((SIDE + .06, TOP, MID), (SIDE + .06, 3.2, MID), TIMBER, size=(.12, .10))

    b.door((.87, 0, FRONT + .04), .66, 1.22, [M.wood("#52675f"), M.wood("#495c55"), M.wood("#5b7067")], frame=TIMBER, boards=4)
    b.window((1.66, .95, FRONT + .04), .34, .42, frame=OLD_TIMBER, panes=(2, 2))


def roof(b):
    front, back = FRONT + .24, BACK - .17
    low = eave(front) - .02
    fl, fr, bl, br = (-SIDE - .20, low, front), (SIDE + .16, low + .02, front), (-SIDE - .20, low + .03, back), (SIDE + .16, low + .02, back)
    b.slope(fl, fr, PEAK_R, PEAK_L, kind="clay", sag=.13, missing=.025, slip=.09, size=(.22, .42), seed=3)
    b.slope(bl, fl, PEAK_L, PEAK_L, kind="clay", sag=.06, missing=.012, slip=.05, size=(.23, .44), seed=6)
    b.slope(br, bl, PEAK_L, PEAK_R, kind="clay", sag=.13, missing=.02, size=(.38, .62), seed=8)
    b.ridge((PEAK_L[0] - .04, PEAK_L[1] + .03, MID), (PEAK_R[0] + .03, PEAK_R[1] + .03, MID), kind="clay", size=.12, sag=.13)
    for corner in (fl, bl):
        b.ridge((corner[0], corner[1] + .04, corner[2]), (PEAK_L[0], PEAK_L[1] + .04, MID), kind="clay", size=.11, sag=.03)
    for z, foot in ((1, front), (-1, back)):
        b.beam((SIDE + .14, low - .08, foot), (SIDE + .14, 3.30, MID + z * .03), TIMBER, size=(.05, .18), face=(0, 1, 0), bow=.02)
    for x in (.55, 1.02, 1.90):
        b.box((x, low - .07, front - .14), (.09, .10, .30), b.pick(OLD_TIMBER), rot=(42, 0, 0), bevel=0)
    # A hole boarded over, one board already sliding.
    with b.at((-.72, low + .58, front - .60), rot=(-47, 0, 5)):
        b.planks(.74, .56, OLD_TIMBER, board=.19, across=True, back=False, uneven=.10, warp=.02)
        for s in (-1, 1):
            b.box((s * .24, .28, .06), (.06, .62, .03), b.pick(OLD_TIMBER), rot=(0, 0, b.vary(4)), bevel=0)
    # Odd tiles from somebody else's roof.
    with b.at((.42, low + .335, front - .37), rot=(-47, 0, -2)):
        b.slope((-.36, 0, 0), (.40, 0, 0), (.34, .84, 0), (-.40, .84, 0), [M.clay(c) for c in ("#6b5546", "#5e4a3e", "#77604c")], kind="clay", size=(.20, .40), sag=0, bed=False, missing=0)
    for (x, y, z), lean, color in ((PEAK_L, 5, RED), ((PEAK_R[0] - .12, PEAK_R[1], MID), -4, RED)):
        with b.at((x, y, z), rot=(0, 0, lean)):
            b.beam((0, -.2, 0), (0, .57, 0), TIMBER, size=(.045, .045))
            seed = b.rng.random() * 6
            b.sheet(lambda u, v: (.03 + .46 * u, .53 - .04 * u - (v - .5) * .24 * (1.04 - u) - .12 * u * u, .05 * sin(5 * u + seed) * u), 5, 2, .012, M.cloth(color))


def hoist(b):
    """A boarded box out of the roof with a beam and pulley, to swing goods up to the loft."""
    wide, sill, tall, face = .84, 2.02, .72, FRONT + .30
    peak = tall + .42
    with b.at((HOIST, sill, face), rot=(0, 0, -1.5)):
        b.planks(wide, tall, BOARDS, board=.14, holes=[(-.22, .10, .22, .62)], uneven=.03)
        b.plate([(-wide / 2, tall - .02), (wide / 2, tall - .02), (0, peak - .06)], .05, b.pick(BOARDS), bevel=0)
        b.box((0, tall / 2, -.62), (wide - .06, tall, 1.18), b.pick(OLD_TIMBER), bevel=0)
        b.box((0, .36, -.022), (.46, .54, .01), M.wood("#120e0b"), bevel=0)
        for s in (-1, 1):
            b.beam((s * wide * .47, -.10, .05), (s * wide * .47, tall + .04, .05), TIMBER, size=(.10, .10))
            b.beam((s * wide * .44, -.62, -.26), (s * wide * .44, -.02, .02), TIMBER, size=(.09, .09), bow=.03)
            with b.at((s * .24, .10, .06), rot=(0, s * 62, s * 2)), b.at((s * .11, 0, 0)):       # hatch leaves
                b.planks(.21, .52, [M.wood("#52675f"), M.wood("#495c55")], board=.11, thick=.03, back=False, uneven=.02)
        b.beam((-wide / 2 - .03, .04, .06), (wide / 2 + .03, .05, .06), TIMBER, size=(.12, .12))
        out = wide / 2 + .14
        b.slope((out, tall - .10, .20), (out, tall - .10, -1.60), (0, peak, -1.60), (0, peak, .20), kind="plank", size=(.20, 9), sag=.02)
        b.slope((-out, tall - .10, -1.60), (-out, tall - .10, .20), (0, peak, .20), (0, peak, -1.60), kind="plank", size=(.20, 9), sag=.02)
        b.ridge((0, peak + .02, .22), (0, peak + .02, -1.55), kind="plank", size=.11, sag=.03)
        # Beam, wheel, rope and the sack that has been hanging there since morning.
        end = .62
        b.beam((0, tall + .06, -.3), (0, tall + .10, end), TIMBER, size=(.12, .13), bow=.01)
        b.ring((0, tall - .05, end - .08), .075, .02, TIMBER, rot=(0, 0, 90), sides=10, tube=4)
        b.box((0, tall - .01, end - .08), (.05, .14, .03), IRON, bevel=0)
        b.tube([(0, tall - .05, end), (.01, .56, end + .01), (0, .40, end)], .013, ROPE, sides=4, per=1)
        b.tube([(0, tall - .05, end - .15), (.05, .30, end - .26), (-.10, -.55, end - .30)], .010, ROPE, sides=4, per=2)
        b.sack((0, .0, end), .36, "#8a7b5e", rot=(0, 20, 3))
    b.lantern((HOIST, sill + .36, face - .04), .20)


def awning(b):
    left, right, high, low, sag = -2.10, STALL - .02, (TOP - .06, FRONT + .10), (1.33, 1.75), .15
    corners = ((left, low[0], low[1]), (right, low[0] - .06, low[1]), (right - .02, *high), (left + .03, *high))
    b.canvas(*corners, RED, stripes=CREAM, sag=sag, torn=.11, scallop=.13, nv=7)

    def cloth(u, k):        # the canvas's own shape, a finger's breadth above it
        return (left + (right - left) * u, high[0] + (low[0] - high[0]) * k - sag * sin(pi * u) ** .8 * sin(pi * k * .8) + .028, high[1] + (low[1] - high[1]) * k + .012)
    for u0, k0, wide, tall, slant, color in ((.13, .52, .13, .40, .10, "#8b8064"), (.655, .28, .10, .34, -.12, "#6f5a44"), (.40, .10, .08, .26, .16, "#80503f")):
        b.sheet(lambda u, v: cloth(u0 + wide * u + slant * .2 * v, k0 + tall * v + slant * u), 2, 2, .012, M.cloth(color))
    for x0, x1, y0, y1 in ((left - .06, -.86, -.05, -.13), (-.90, right + .06, -.13, -.11)):       # the front pole, cracked in the middle
        b.beam((x0, low[0] + y0, low[1] - .04), (x1, low[0] + y1, low[1] - .04), OLD_TIMBER, size=(.07, .07), bow=.01)
    for x, y in ((left + .04, low[0]), (right - .02, low[0] - .05)):
        b.beam((x + b.vary(.05), -.25, low[1] - .02), (x, y, low[1] - .05), OLD_TIMBER, size=(.10, .10), bow=.03)
    # Fish by the tail, herbs by the stalk.
    for i in range(3):
        fish(b, (left + .16 + i * .11, low[0] - .16, low[1] + .03), .32 + b.vary(.03))
    for i in range(4):
        herbs(b, (right - .50 + i * .13, low[0] - .14, low[1]))
    for x in (-1.40, -.62):
        b.lantern((x, low[0] - .33, low[1] - .02), .20)


def fish(b, at, long):
    with b.at(at, rot=(b.vary(6), 70 + b.vary(25), b.vary(6))):
        b.limb([((0, -long * t, 0), (r * 1.5, r * .7)) for t, r in ((0, .030), (.12, .008), (.35, .026), (.62, .034), (.86, .024), (1, .006))],
               M.metal("#a2a69c"), sides=6, front=(0, 0, 1), crease=70)
        b.box((0, .02, 0), (.008, .08, .008), ROPE, bevel=0)


def herbs(b, at, colors=("#7f8a52", "#94905e", "#6e7a48", "#9a876a")):
    color = b.rng.choice(colors)
    for i in range(3):
        b.card("fern", at, (b.vary(.35), -1, b.vary(.3)), .16, .30, tint(M.plain(color), 1 + b.vary(.15)), face=(b.vary(.8), .2, 1), sway=.2, reach=.2)


def cabbage(b, at, r):
    with b.at(at, rot=(b.vary(25), b.vary(180), b.vary(25))):
        green = M.plain(mix("#8a9668", "#6f8052", b.rng.random()))
        b.ball((0, r * .8, 0), (r * .82, r * .78, r * .82), tint(green, 1.25), sides=8, rows=5, dent=(r * .12, r * .8))
        for k in range(4):
            a0 = k * pi / 2 + b.vary(.3)

            def leaf(u, v, a0=a0):
                a, open_ = a0 + (u - .5) * 1.9, r * (.45 + .62 * v ** .6 + .10 * v * v * sin(9 * u + a0))
                return open_ * sin(a), r * (.05 + 1.15 * v * (1 - .4 * (2 * u - 1) ** 2)), open_ * cos(a)
            b.sheet(leaf, 3, 2, .010, tint(green, .80 + b.vary(.12)))


def heap(b, at, rx, rz, r, colors, layers=2, squash=.9, tops=None):
    """Round things piled up: apples, turnips, onions."""
    for k in range(layers):
        y, step = at[1] + r * (.7 + 1.5 * k), r * 1.95
        nx, nz = int((rx - r * k) / step), int((rz - r * k) / step)
        for i in range(-nx, nx + 1):
            for j in range(-nz, nz + 1):
                x, z = (i + .5 * (j % 2)) * step, j * step * .92
                if (x / rx) ** 2 + (z / rz) ** 2 > 1.25 - .5 * k or b.rng.random() < .05 + .15 * k:
                    continue
                p = (at[0] + x + b.vary(r * .2), y + b.vary(r * .2), at[2] + z + b.vary(r * .2))
                b.ball(p, (r, r * squash, r), b.pick(colors, .16), rot=(b.vary(30), 0, b.vary(30)), sides=8, rows=4)
                if tops and b.rng.random() < .6:
                    b.card("grass", (p[0], p[1] + r * .4, p[2]), (b.vary(1), .7, b.vary(1)), r * 2.6, r * 3.2, tops, sway=.1, reach=.2)


def basket(b, at, r, h):
    with b.at(at, rot=(0, b.vary(180), b.vary(2))):
        b.lathe([(r * .74, 0), (r * .92, h * .5), (r, h), (r * .90, h), (r * .84, h * .72)], [b.pick(THATCH), b.pick(OLD_TIMBER), b.pick(THATCH), b.pick(THATCH)], sides=11, dent=(.012, .08),
                cap_color=M.wood("#2a2119"))
        for y in (.32, .66, 1.0):
            b.ring((0, h * y, 0), r * (.76 + .25 * y), .014, b.pick(OLD_TIMBER), sides=11, tube=4)


def cheese(b, at, r, h, color, cut=0.0, rot=(0, 0, 0)):
    """A wheel of cheese, or one with a wedge sold out of it."""
    n = 15
    turns = [cut / 2 + (2 * pi - cut) * i / n for i in range(n + (cut > 0))]
    rim = [(r * sin(a), r * cos(a)) for a in turns] + ([(0, 0)] if cut else [])
    with b.at(at, rot), b.at((0, h / 2, 0), rot=(-90, 0, 0)):
        b.plate(rim, h, color, bevel=0, crease=30, edge=.2)


def counters(b):
    """Sloping boards on trestles, sagging in the middle, a different thing heaped in each bay."""
    left, right, low, z = -1.96, STALL - .14, .60, 1.86
    wide, bays = right - left, 4
    with b.at(((left + right) / 2, 0, z - .06)):
        b.planks(wide, low - .02, OLD_TIMBER, board=.17, across=True, uneven=.03, missing=.0)
    for x in (left, (left + right) / 2, right):
        b.beam((x, -.2, z - .04), (x + b.vary(.02), low + .02, z - .04), TIMBER, size=(.10, .10), bow=0)
    with b.at(((left + right) / 2, low, z), rot=(-67, 0, 1.2)):
        b.planks(wide + .06, .74, OLD_TIMBER, board=.18, thick=.04, across=True, uneven=.03)
        b.beam((-wide / 2 - .06, .0, .07), (wide / 2 + .06, .01, .07), OLD_TIMBER, size=(.05, .13), face=(0, 0, 1), bow=.012)
        for i in range(bays + 1):
            b.box((-wide / 2 + wide * i / bays, .36, .08), (.035, .74, .11), b.pick(TIMBER), rot=(0, 0, b.vary(1.5)), bevel=0)
    bay = [left + wide * (i + .5) / bays for i in range(bays)]
    slope = .40

    def lie(x, up, lift=.05):
        """A spot on the counter, ``up`` metres back from its front edge."""
        return x, low + slope * up + lift, z - up
    for x, up in ((-.14, .13), (.10, .11), (-.03, .32), (.17, .33), (-.17, .50), (.06, .53)):
        cabbage(b, lie(bay[0] + x, up, .03), .115 + b.vary(.015))
    with b.at(lie(bay[1], .29, .02), rot=(22, 0, 0)):
        heap(b, (0, .02, 0), .22, .30, .058, [M.plain(c) for c in ("#74382b", "#653027", "#7c4d30", "#786b3a")], layers=2)
    with b.at(lie(bay[2], .29, .02), rot=(22, 0, 0)):
        heap(b, (0, .02, 0), .22, .30, .062, [M.plain(c) for c in ("#a79b8c", "#9a7f88", "#b0a48e", "#8a6474")], layers=2, squash=.82, tops="#6f7d42")
    rind = [M.plain(c) for c in ("#a08656", "#ab9869", "#83694a")]
    cheese(b, lie(bay[3] - .10, .17), .125, .10, rind[0], cut=1.0, rot=(22, 30, 0))
    cheese(b, lie(bay[3] + .13, .30), .105, .09, rind[1], rot=(22, 0, 0))
    cheese(b, lie(bay[3] - .10, .46), .13, .10, rind[2], rot=(22, 0, 0))
    cheese(b, lie(bay[3] - .09, .48, .155), .11, .09, rind[1], rot=(18, 0, 3))
    for x, up in ((.10, .52), (.19, .56)):
        b.ball(lie(bay[3] + x, up, .10), (.06, .05, .10), M.leather("#8a6238"), rot=(20, b.vary(30), 0), sides=8, rows=5)


def scales(b, at):
    """A beam scale on an upturned barrel, one pan heavier than the other."""
    b.barrel(at, .23, .58)
    x, y, z = at
    with b.at((x, y + .56, z), rot=(0, 8, 0)):
        b.box((0, .02, 0), (.24, .05, .16), b.pick(TIMBER), bevel=0)
        b.beam((0, .03, 0), (0, .66, 0), IRON, size=(.035, .035), bow=0)
        b.ring((0, .70, 0), .035, .010, M.metal("#8a733f"), rot=(90, 0, 0), sides=8, tube=4)
        with b.at((0, .62, .03), rot=(0, 0, 7)):
            b.beam((-.34, 0, 0), (.34, 0, 0), M.metal("#8a733f"), size=(.035, .03), bow=.015)
        for s, drop in ((-1, .24), (1, .32)):
            px, py = s * .335, .62 + s * .042
            for q in range(3):
                dx, dz = .10 * sin(q * 2.1), .10 * cos(q * 2.1)
                b.beam((px, py, .03), (px + dx, py - drop, .03 + dz), ROPE, size=(.008, .008), bow=0)
            b.lathe([(.05, 0), (.10, .012), (.125, .035), (.11, .03)], M.metal("#8a733f"), center=(px, py - drop - .02, .03), sides=10)
        b.sack((.335, .33, .03), .13, "#7a6a4c")
        b.lathe([(.04, 0), (.045, .06), (.02, .07), (.025, .09)], IRON, center=(-.335, .345, .03), sides=7)


def goods(b):
    scales(b, (1.50, 0, 1.52))
    b.crate((2.02, 0, 1.36), (.46, .38, .42), rot=(0, -9, 0))
    b.crate((2.26, 0, .66), (.38, .42, .46), rot=(0, 6, 0))
    basket(b, (2.02, .39, 1.36), .17, .20)
    heap(b, (2.02, .52, 1.36), .13, .13, .048, [M.plain(c) for c in ("#8c6842", "#7b5638", "#96794f")], layers=2)
    # Sacks and baskets set down in front of the counters; one sack is open, with grain showing.
    basket(b, (-1.32, 0, 2.02), .17, .22)
    heap(b, (-1.32, .14, 2.02), .13, .13, .054, [M.plain(c) for c in ("#80713a", "#71743f", "#86502f")], layers=2)
    b.sack((-.82, 0, 2.03), .38, "#8a7b5e", rot=(-3, 10, 4))
    with b.at((-.40, 0, 2.05), rot=(0, 0, -3)):
        b.body([(0, .13, .12), (.06, .19, .16), (.20, .19, .16), (.30, .16, .14), (.34, .19, .165), (.31, .165, .14)], M.cloth("#7d6d4f"), sides=11, dent=(.02, .12), crease=75,
               cap=(True, False))
        b.ball((0, .29, 0), (.165, .06, .14), M.plain("#8f7b4c"), sides=10, rows=5, dent=(.01, .06))
    b.sack((.10, 0, 2.00), .32, "#756850", rot=(4, 50, -6))
    # Garlic and onions on strings by the door.
    for x in (1.33, 1.96):
        for k in range(4):
            b.ball((x + b.vary(.03), 1.62 - .065 * k, FRONT + .11), (.038, .036, .038), b.pick([M.plain("#a89b84"), M.plain("#94683c")], .15), sides=6, rows=4)
    b.tufts([(-SIDE - .08, FRONT), (-SIDE - .08, BACK - .06), (SIDE + .08, BACK - .06), (SIDE + .08, .2)], 20, .30)
    b.tufts([(-SIDE - .1, 1.86), (.2, 1.86)], 6, .20)
    for x, z in ((-SIDE - .14, .5), (-SIDE - .12, -1.1), (SIDE + .14, -.5)):
        b.boulder((x, 0, z), b.rng.uniform(.12, .22), faces=6, detail=0)


@model("buildings/marketplace.glb")
def marketplace():
    b = Build(5)
    hall(b)
    roof(b)
    hoist(b)
    counters(b)
    awning(b)
    goods(b)
    return b
