"""Lonely ruins: a border watch-house, a wizard's leaning tower and a wrecked windmill. Sculpted in metres, three to a tile."""
from math import cos, degrees, pi, sin

from mathutils import Vector

from kit import IRON, M, OLD_TIMBER, ROPE, SHINGLE, TIMBER, Build, ragged
from roster import model
from roster.bandits import beacon, block, broken, rubble, shield, skull, spear, wall

RUST = M.metal("#5f4637")
IVY = "#4a5230"
LIMESTONE = [M.stone(c) for c in ("#8f8873", "#7d7664", "#9a937f", "#6f6959", "#887e68")]
WATCH = [M.stone(c) for c in ("#7f7967", "#6f6a5c", "#8a836f", "#635f54", "#766f5d", "#6b6b62")]
GLOOM = [M.stone(c) for c in ("#5d5b5c", "#6a6765", "#514f53", "#645e58", "#747068")]
NIGHT_SLATE = [M.slate(c) for c in ("#3f404a", "#4c4a57", "#35373e", "#544d58", "#43494c")]
SILVERED = [M.wood(c) for c in ("#8a7e6c", "#786d5c", "#978b79", "#6c6254", "#7d6a55")]
VIOLET, PALE_FIRE = M.glass("#6a35c0"), M.glass("#5f4c9a")


@model("buildings/poi_ruined_outpost.glb")
def ruined_outpost():
    b = Build(41)
    # The corner that still stands: back wall with a window, left wall running down to nothing.
    hole = (2.55, 1.30, 3.45, 2.45)
    old = dict(colors=WATCH, course=.38, length=.70, jitter=.045, proud=.075)
    wall(b, (3.7, -3.75), (-4.15, -3.75), broken(b, [(0, .8), (1.1, 1.1), (1.7, 2.5), (2.5, 3.2), (4.0, 3.2), (5.2, 3.0), (6.4, 3.8), (7.9, 4.2)], .30), .75, holes=[hole], hidden="out", **old)
    wall(b, (-3.8, -3.4), (-3.8, 3.9), broken(b, [(0, 4.1), (1.1, 3.7), (2.3, 2.5), (3.4, 2.1), (4.2, .8), (5.5, .5), (7.3, .7)], .30), .75, hidden="out", **old)
    wall(b, (-3.45, 3.75), (-1.35, 3.75), broken(b, [(0, .6), (2.1, .35)], .15), .7, hidden="in", **old)
    wall(b, (.35, 3.75), (2.0, 3.75), broken(b, [(0, .75), (1.6, .15)], .15), .7, hidden="in", **old)
    wall(b, (3.75, 1.9), (3.75, -3.4), broken(b, [(0, .15), (1.6, .45), (3.4, .3), (5.3, .9)], .18), .7, hidden="out", **old)
    x = 3.7 - (hole[0] + hole[2]) / 2                           # window: lintel, sill and one bar left
    b.beam((x - .75, 2.56, -3.42), (x + .72, 2.50, -3.42), OLD_TIMBER, size=(.22, .20))
    b.beam((x - .70, 2.54, -3.85), (x + .72, 2.50, -3.85), OLD_TIMBER, size=(.22, .30))
    block(b, (x, 1.17, -3.72), (1.15, .16, .92), WATCH, tumble=1)
    b.beam((x + .12, 1.28, -3.75), (x + .10, 2.50, -3.75), RUST, size=(.05, .05))

    # The roof came down in one piece: rafters propped on the corner, a last patch of shingles on them.
    low, high = Vector((.55, .10, -.35)), Vector((-3.3, 3.25, -2.9))
    way = high - low
    across = Vector((way.z, 0, -way.x)).normalized()
    for k, (t0, t1) in enumerate(((0, 1), (.05, .97), (-.04, .70), (.12, 1.02))):
        off = across * (-1.3 + .85 * k)
        b.beam(low + off + way * t0 + Vector((0, b.vary(.10), 0)), low + off + way * t1 + Vector((0, b.vary(.10), 0)), OLD_TIMBER, size=(.16, .15), bow=.02)
    for t in (.18, .36, .55, .74):
        b.beam(low + across * -1.6 + way * t + Vector((0, .10, 0)), low + across * b.rng.uniform(.8, 1.6) + way * (t + b.vary(.04)) + Vector((0, .10, 0)), TIMBER, size=(.09, .05))
    up = Vector((0, .24, 0))
    b.slope(low + across * 1.35 + way * .30 + up, low - across * 1.45 + way * .22 + up, low - across * 1.35 + way * .80 + up, low + across * .60 + way * .78 + up,
            SHINGLE + OLD_TIMBER[:2], kind="shingle", bed=False, missing=.27, slip=.16, sag=.14, size=(.26, .46))
    for z, ln in ((-2.6, .9), (-1.5, 1.25), (-.5, .7)):         # joists of the upper floor, snapped off
        b.beam((-3.6, 2.28, z), (-3.45 + ln, 2.18 + b.vary(.1), z + b.vary(.1)), OLD_TIMBER, size=(.18, .18))
    b.beam((1.2, .12, 1.9), (3.1, .75, -.2), OLD_TIMBER, size=(.17, .17))
    b.beam((.3, .10, -2.6), (2.7, .28, -1.7), OLD_TIMBER, size=(.16, .16))

    rubble(b, (-2.6, .9), (.9, 1.3), 13, WATCH, size=.52, heap=.55)
    rubble(b, (1.9, -3.0), (1.4, .6), 12, WATCH, size=.52, heap=.5)
    rubble(b, (3.3, 2.9), (.8, .8), 7, WATCH, size=.48, heap=.15)
    rubble(b, (-.3, .4), (2.6, 2.2), 13, WATCH, size=.30)
    for x, z in ((-.55, 3.75), (-.45, 3.05), (.30, 2.6), (-1.1, 2.5), (-.35, 2.0), (.95, 2.0)):     # path and flags sinking into the turf
        block(b, (x, -.07, z), (b.rng.uniform(.6, .9), .14, b.rng.uniform(.5, .7)), WATCH, tumble=3, yaw=b.vary(14))

    # What the last watch left.
    with b.at((2.25, .32, .95), (72, 40, 0)):
        beacon(b, (0, -.35, 0), lit=False)
    with b.at((1.35, .92, 2.85), (100, 25, 0)):
        b.blade(1.05, .13, .035, RUST, chipped=.03)
        b.box((0, 0, -.02), (.05, .42, .06), RUST, bevel=.01)
        b.tube([(0, 0, -.04), (0, 0, -.30)], .035, M.leather("#3f3022"), sides=6, per=1)
        b.ball((0, 0, -.34), .055, RUST, sides=7, rows=5)
    shield(b, (1.95, .16, 2.75), .46, (-68, 20, 0), "#46505a")
    skull(b, (.85, .13, 2.35), .34, yaw=30, pitch=-20)
    b.lathe([(.22, -.02), (.225, .10), (.19, .22), (.08, .31), (.01, .34)], RUST, center=(1.0, .06, 3.25), rot=(24, 0, 30), sides=10)
    spear(b, (-1.9, .08, 1.9), (.35, .06, 1.35))
    spear(b, (2.9, 0, -2.75), (3.35, 2.45, -3.2))

    # The border post, its colours washed to nothing.
    b.beam((2.85, -.3, 3.3), (3.25, 3.7, 3.15), OLD_TIMBER, size=(.15, .15), bow=.012)
    seed = 3.7

    def flag(u, v):
        ln = 1.45 * (1 - .45 * ragged(v, 4, seed))
        return 3.26 + u * ln, 3.55 - v * .85 * (1 - .15 * u) - .42 * u * u, 3.15 + .16 * u * sin(4 * u + 2 * v) + .05 * sin(7 * v)
    b.sheet(flag, 9, 8, .014, [M.cloth("#4b5966"), M.cloth("#8b836d")], colors=lambda u, v: int(.36 < v < .64), dirt=1.3)

    # The land taking it back.
    b.ivy((-.75, 0, -3.36), 1.6, 2.5, color=IVY, thick=.8)
    b.ivy((-2.3, 0, -3.36), 1.5, 3.9, color=IVY, thick=.8)
    b.ivy((-3.40, 0, -.6), 1.8, 2.3, yaw=90, color=IVY, thick=.7)
    b.ivy((-2.6, 0, 4.12), 1.7, .8, color=IVY, thick=1.2)
    tips = b.bough((2.55, -.1, -1.6), (.15, 1, .1), 1.7, .06, "#8c8676", bend=.22, forks=3, depth=1, rise=.3)
    b.leaves(tips, "birch", .62, "#6b7238", per=5, colors=["#6b7238", "#5b6631", "#7a7a42"], center=(2.6, 1.3, -1.5), spread=.30)
    b.tufts([(-3.3, 3.2), (-3.2, -3.2), (3.2, -3.2), (3.3, 2.4)], 40, .46, spread=.30)
    b.tufts([(-4.3, 4.1), (-1.3, 4.2)], 9, .40)
    b.tufts([(.3, 4.2), (3.6, 3.6), (4.2, 1.5), (4.2, -3.8)], 24, .44)
    b.tufts([(-2.4, 2.4), (2.6, .2), (.4, -2.4)], 26, .40, spread=.9)
    b.tufts([(-1.8, 1.6), (2.4, -1.2)], 7, .44, "#56632f", spray="fern", spread=.6)
    return b


# ---- the wizard's tower ------------------------------------------------------------------------
def rune_stone(b, at, yaw, height, lean, strokes):
    """A standing stone with a rune cut in its face, faintly alight. strokes: [(x, y, length, angle)]."""
    x, z = at
    with b.at((x, 0, z), (lean[0], yaw, lean[1])):
        b.limb([((0, -.3, 0), (.38, .26)), ((.03, height * .45, 0), (.36, .24)), ((-.02, height * .82, 0), (.29, .19)), ((.08, height, 0), (.13, .10))],
               b.pick(GLOOM), sides=9, square=4, dent=(.05, .35), crease=26)
        for sx, sy, ln, turned in strokes:
            b.box((sx, height * .55 + sy, .235), (.042, ln, .05), PALE_FIRE, rot=(-5, 0, turned), bevel=0)


@model("buildings/poi_wizard_tower.glb", lamp_reach=.19)
def wizard_tower():
    b = Build(53)
    stones = dict(colors=GLOOM, course=.36, length=.56, jitter=.04, proud=.08)
    r0, r1, r2 = 1.22, .86, 1.12
    b.courses(b.circle(r0 + .24, 11), -.3, .40, course=.36, length=.75, jitter=.04, proud=.10, colors=GLOOM)

    with b.at((-.18, 0, 0), (1, 0, -5)):                         # it settled to the right, and they built on regardless
        b.courses(b.circle(r0, 12), .3, 3.3, batter=.085, **stones)
        stair(b, r0)
        with b.at((0, 3.2, 0), (0, 0, -3)):
            b.courses(b.circle(r1 + .14, 12), -.05, .20, course=.25, length=.5, colors=GLOOM, proud=.06)
            b.courses(b.circle(r1, 11), .15, 3.0, batter=.01, **stones)
            balcony(b, r1, 1.05, .85)
            with b.at((0, 0, 0), (0, -32, 0)):
                b.window((0, 1.55, r1 + .02), .20, .50, frame=GLOOM[:2], panes=(1, 2), lit=False)
            turret(b, r1)
            for k in range(11):                                  # corbels carry the wider room at the top
                with b.at((0, 2.66, 0), (0, 360 * k / 11, 0)):
                    block(b, (0, 0, r1 + .02), (.24, .42, .44), GLOOM, tumble=3)
            with b.at((-.05, 3.02, 0), (0, 0, 9)):
                b.courses(b.circle(r2, 12), 0, 1.70, **stones)
                with b.at((0, 0, 0), (0, -4, 0)):
                    b.window((0, .66, r2 + .06), .60, .88, frame=OLD_TIMBER, panes=(3, 4), arch=.22, glass=VIOLET, shutters=[M.wood("#4a4450"), M.wood("#544b52")])
                with b.at((0, 0, 0), (0, 74, 0)):
                    b.window((0, .76, r2 + .05), .32, .58, frame=OLD_TIMBER, panes=(1, 2), lit=False)
                for k in range(10):                              # rafter feet
                    a = 2 * pi * (k + .5) / 10
                    b.beam((r2 * .9 * sin(a), 1.74, r2 * .9 * cos(a)), ((r2 + .26) * sin(a), 1.56, (r2 + .26) * cos(a)), TIMBER, size=(.09, .11), bow=0)
                b.cone((0, 1.60, 0), r2 + .24, 2.55, NIGHT_SLATE, flare=.15, lean=(.80, -.12), size=(.25, .42), missing=.05, slip=.09)
                finial(b, (.80, 4.08, -.12))
    b.ivy((-.95, 0, 1.0), 1.3, 3.0, yaw=-42, color="#434b31", thick=.7)
    rune_stone(b, (-2.35, 2.25), 12, 1.65, (-4, 6), [(0, 0, .70, 0), (.11, .24, .30, 48), (.11, -.02, .30, 48)])
    rune_stone(b, (2.40, 2.15), -14, 1.35, (6, -8), [(-.12, 0, .60, 0), (.12, 0, .60, 0), (0, .02, .36, -52)])
    rune_stone(b, (-2.30, -2.30), 22, 1.95, (3, -5), [(0, 0, .74, 0), (0, .16, .36, 58), (0, -.08, .36, 58)])
    rune_stone(b, (2.35, -2.25), -20, 1.80, (-3, 4), [(0, 0, .70, 0), (.09, .16, .34, -42), (-.09, .16, .34, 42)])
    rubble(b, (1.0, 2.0), (.8, .45), 9, GLOOM, size=.40, heap=.15)
    rubble(b, (-1.9, -.2), (.4, .9), 6, GLOOM, size=.36)
    b.tufts([(-1.6, 1.3), (-1.7, -1.3), (1.6, -1.5), (1.8, .9), (.4, 1.9), (-1.5, 1.5)], 24, .42, "#5f6a3a")
    b.tufts([(-2.7, 2.4), (-2.0, 2.5)], 5, .36, "#5f6a3a")
    b.tufts([(2.1, 2.4), (2.8, 2.3)], 5, .36, "#5f6a3a")
    b.tufts([(-.9, 2.2), (.6, 2.0)], 4, .36, "#6f688c", spray="bluebell", spread=.25)
    return b


def turret(b, r):
    """A closet stuck on the outside of the shaft, sagging on its brackets."""
    with b.at((-r - .16, 1.35, .22), (0, 0, 5)):
        q = .40
        for z in (-.22, .22):
            b.beam((.30, -.85, z), (-.22, -.02, z), TIMBER, size=(.10, .10), face=(0, 0, 1))
        b.lathe([(.12, -.42), (q * .95, -.02), (q * .95, .04)], M.wood("#3d3128"), sides=9)
        for k in range(9):
            a = 2 * pi * (k + .5) / 9
            if k != 6:
                b.box((q * sin(a), .52, q * cos(a)), (.275, 1.04, .05), b.pick(OLD_TIMBER), rot=(b.vary(2), degrees(a), b.vary(2)), bevel=.008)
        b.lathe([(q * .9, 0), (q * .9, 1.0)], M.wood("#1c1713"), sides=9)
        b.cone((0, .96, 0), q + .16, 1.15, NIGHT_SLATE, flare=.08, lean=(-.16, .05), size=(.20, .34), missing=.05, slip=.06, tip=.04)
        b.lathe([(.07, 0), (.05, .10), (.012, .42)], IRON, center=(-.16, 2.06, .05), rot=(0, 0, 8), sides=6)


def stair(b, r):
    """Stone treads let into the wall, winding up from the front left; the middle ones have gone."""
    n = 17
    for k in range(n):
        a, y = -1.35 + k * .165, .20 + k * .228
        if k in (6, 7, 8, 12):
            continue
        with b.at((0, 0, 0), (0, degrees(a), 0)):
            out = r - .085 * y
            block(b, (0, y - .10, out + .26), (.46, .15, .85 * b.rng.uniform(.85, 1.05)), GLOOM, tumble=3 if k not in (5, 9) else 8)
            b.beam((0, y - .50, out - .05), (0, y - .10, out + .48), TIMBER, size=(.09, .09), face=(1, 0, 0), bow=0)
            if k in (0, 2, 4, 10, 14, 16):
                b.beam((0, y, out + .60), (b.vary(.05), y + .62, out + .62), TIMBER, size=(.06, .06))
    for ks in ((0, 2, 4), (10, 14, 16)):                         # rope for a handrail
        pts = []
        for k in ks:
            a, y = -1.35 + k * .165, .20 + k * .228 + .56
            q = r - .085 * y + .64
            pts.append((q * sin(a), y, q * cos(a)))
        b.tube(pts, .022, ROPE, sides=4, per=3)


def balcony(b, r, turned, y):
    """A rotten gallery on struts, with the door the stair was for."""
    with b.at((0, y, 0), (0, degrees(turned), 0)):
        b.door((0, .06, r), .52, 1.05, TIMBER, frame=OLD_TIMBER, step=None, boards=4)
        for x in (-.62, 0, .60):
            b.beam((x, -.02, r - .35), (x * 1.05, -.04, r + .82), OLD_TIMBER, size=(.11, .11))
            b.beam((x, -.72, r - .10), (x, -.08, r + .60), TIMBER, size=(.09, .09), face=(1, 0, 0))
        with b.at((0, .05, r + .90), (-90, 0, 0)):
            b.planks(1.60, .95, OLD_TIMBER, board=.19, across=True, back=False, uneven=.14, missing=.10)
        for x, top in ((-.72, .62), (-.10, .66), (.70, .40)):
            b.beam((x, 0, r + .80), (x + b.vary(.06), top, r + .84), TIMBER, size=(.07, .07))
        b.beam((-.80, .58, r + .82), (-.02, .61, r + .84), OLD_TIMBER, size=(.08, .06))
        b.beam((-.02, .61, r + .86), (.72, .05, r + .92), OLD_TIMBER, size=(.08, .06))        # hanging by one nail


def finial(b, at):
    """A tarnished crescent on an iron rod, bent by some old wind."""
    brass = M.metal("#7d6a3f")
    with b.at(at, (0, 0, -14)):
        b.lathe([(.12, -.12), (.10, .02), (.04, .08), (.025, .42)], M.metal("#4a4c4c"), sides=8)
        outer = [(.21 * sin(q), .62 + .21 * -cos(q)) for q in (i * pi / 7 * 1.55 - pi * .775 for i in range(8))]
        inner = [(.16 * sin(q), .68 + .16 * -cos(q)) for q in (i * pi / 7 * 1.55 - pi * .775 for i in range(8))]
        b.solid([(x, y, z) for z in (-.025, .025) for ring in (outer, inner) for x, y in ring],
                [(i, i + 1, 9 + i, 8 + i) for i in range(7)] + [(24 + i, 25 + i, 17 + i, 16 + i) for i in range(7)]
                + [(i, i + 1, 17 + i, 16 + i) for i in range(7)] + [(8 + i, 9 + i, 25 + i, 24 + i) for i in range(7)] + [(0, 8, 24, 16), (7, 15, 31, 23)], brass)


# ---- the mill ------------------------------------------------------------------------------------
def boarded(b, p, q, c, d, gone):
    """Upright boards nailed between two ring beams: p, q the lower corners, c, d the upper. Some have snapped, some are gone."""
    out = (q - p).cross(d - p).normalized()
    n = max(3, round((q - p).length / .20))
    b.solid([v - out * k for k in (.02, .06) for v in (p, q, c, d)], [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], M.wood("#1c1713"), grain="y")
    for i in range(n):
        if b.rng.random() < gone:
            continue
        u0, u1 = (i + .04) / n, (i + .96) / n
        lo, hi = (0, b.rng.uniform(.3, .7)) if b.rng.random() < .09 else (b.rng.uniform(.35, .6), 1) if b.rng.random() < .06 else (b.vary(.02), 1)
        lift, skew = b.rng.uniform(0, .025), b.vary(.012)
        v = [(p + (q - p) * u) * (1 - t) + (d + (c - d) * u) * t + out * (k + lift) + (q - p) * skew * t for k in (0, .045) for u, t in ((u0, lo), (u1, lo + b.vary(.03)), (u1, hi + b.vary(.03)), (u0, hi))]
        b.solid(v, [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], b.pick(SILVERED, .14), grain="y", edge=.5)


def sail(b, length, *, gone=.2, rags=1.0, seed=1.0):
    """One arm of a windmill along +Y: a stock, its lattice, and what the wind left of the cloth."""
    b.beam((0, -.1, 0), (0, length, 0), OLD_TIMBER, size=(.15, .13), bow=.012, taper=.6)
    y0, wide = .62, .84
    for x in (.40, wide):
        b.beam((x, y0 + b.vary(.08), .03), (x + b.vary(.04), length * b.rng.uniform(.86, .98), .03), OLD_TIMBER, size=(.055, .04))
    n = int((length - y0) / .23)
    for k in range(n + 1):
        y = y0 + (length - y0 - .08) * k / n
        if b.rng.random() > gone:
            b.box(((wide - .18) / 2 + b.vary(.03), y, .045), ((wide + .24) * b.rng.uniform(.75, 1.05), .05, .035), b.pick(OLD_TIMBER), rot=(0, 0, b.vary(5)), bevel=0)
    cloth = [M.cloth("#a69b7f"), M.cloth("#80755d")]
    for lo, hi in ((.95, .95 + .95 * rags), (length * .68, length * .68 + .55 * rags)):
        def rag(u, v, lo=lo, hi=hi):
            torn = (hi - lo) * (1 - .75 * ragged(u, 4, seed + lo))
            return .02 + u * (wide - .02), hi - v * torn, .09 + .07 * sin(5 * u + 3 * v + seed) + .10 * v
        b.sheet(rag, 7, 6, .014, cloth, colors=lambda u, v: int(u > .55 and v < .5), dirt=1.5)


@model("buildings/poi_windmill_ruin.glb")
def windmill_ruin():
    b = Build(67)
    r, sill, curb = 1.62, 2.15, 4.55
    b.courses(b.circle(r, 14), -.3, sill, LIMESTONE, course=.36, length=.60, batter=.09, jitter=.035, proud=.07)

    # Eight-sided timber body, boards sprung or stolen.
    def corner(k, y):
        t = (y - sill) / (curb - sill)
        q, a = 1.50 - .40 * t, pi / 4 * (k + .5)
        return Vector((q * sin(a) + .10 * t, y, q * cos(a)))
    for k in range(8):
        p, q = corner(k - 1, sill), corner(k, sill)
        c, d = corner(k, curb), corner(k - 1, curb)
        bare = k in (1, 6)
        boarded(b, p, q, c, d, gone=.45 if bare else .04)
        out = Vector((sin(pi / 4 * (k + .5)), 0, cos(pi / 4 * (k + .5)))) * .04
        b.beam(corner(k, sill - .05) + out, corner(k, curb + .05) + out, TIMBER, size=(.17, .15), face=out)
        if bare:
            b.beam(corner(k - 1, sill + .1) + out * .2, corner(k, curb - .15) + out * .2, TIMBER, size=(.12, .10), face=out)
        for y in (sill + .04, curb - .04) if not bare else (sill + .04, (sill + curb) / 2, curb - .04):
            b.beam(corner(k - 1, y) * 1.0 + out * .5, corner(k, y) + out * .5, TIMBER, size=(.15, .13), face=out)
    b.lathe([(1.05, curb - .5), (1.0, curb)], M.wood("#1c1713"), center=(.10, 0, 0), sides=8)

    b.door((-.12, 0, r + .02), .72, 1.28, OLD_TIMBER, frame=TIMBER, ajar=34, yaw=-4)
    with b.at((.05, 3.05, 1.24), (-9, 0, 0)):
        b.window((0, .15, .12), .38, .46, frame=TIMBER, panes=(2, 2), lit=False)

    # The cap has slid off square; its shaft still carries two sails out of four.
    with b.at((.12, curb + .02, 0), (3, -9, -8)):
        w, d, rise = 1.42, 1.42, 1.25
        b.lathe([(1.28, -.12), (1.30, .06)], b.pick(TIMBER), sides=12)
        for s, gone in ((1, .16), (-1, .07)):
            low = [(s * w, -.12, s * d), (s * w, -.12, -s * d)]
            b.slope(*low, (0, rise, -s * d * .86), (0, rise, s * d * .86), SHINGLE, kind="shingle", missing=gone, slip=.08, sag=.08, size=(.24, .42))
            for z in (-d * .86, d * .86):
                b.beam((s * w * .98, -.12, z * 1.14), (0, rise - .06, z), TIMBER, size=(.06, .14), face=(0, 1, 0))
        b.ridge((0, rise + .02, d * .88), (0, rise + .02, -d * .88), SHINGLE, sag=.06)
        for z, yaw in ((d * .90, 0), (-d * .90, 180)):
            with b.at((0, -.05, z), (-6, yaw, 0)):
                b.solid([(-w * .86, 0, -.03), (w * .86, 0, -.03), (0, rise * .92, -.03), (-w * .86, 0, .03), (w * .86, 0, .03), (0, rise * .92, .03)],
                        [(0, 1, 2), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)], M.wood("#2b221a"))
                for i in range(8):                              # gable boards, some missing
                    x = -w * .78 + i * w * 1.56 / 7
                    if i not in (2, 6):
                        b.box((x, rise * .43 * (1 - abs(x) / w) + .02, .05), (.26, rise * .90 * (1 - abs(x) / w), .035), b.pick(OLD_TIMBER), rot=(0, 0, b.vary(2)), bevel=0)
        hub = Vector((0, .62, 1.98))
        b.log((0, .42, -.6), hub + Vector((0, .03, .18)), .19, "#5a4b3c", cut="#6b5a43", sides=9, bow=0)
        b.lathe([(.22, -.13), (.23, .12)], M.metal("#4d423a"), center=tuple(hub), rot=(94, 0, 0), sides=9)
        with b.at(tuple(hub), (-13, 0, 0)):
            for turned, seed in ((34, 1.7), (-56, 4.4)):
                with b.at((0, 0, .03 if turned > 0 else -.10), (0, 0, turned)):
                    sail(b, 2.85, gone=.18, rags=1.0 if turned > 0 else .7, seed=seed)
            for turned, ln in ((124, .95), (214, .60)):         # snapped stocks
                with b.at((0, 0, .03 if turned > 180 else -.10), (0, 0, turned)):
                    b.beam((0, 0, 0), (.02, ln, 0), OLD_TIMBER, size=(.15, .13))
                    b.limb([((.02, ln - .05, 0), (.07, .06)), ((.05, ln + .24, .02), .008)], M.wood("#80684a"), sides=5)

    # One sail lies where it fell. Millstones, fence, gone-wild corn.
    with b.at((2.62, .16, -.55), (87, -16, 0)):
        sail(b, 2.65, gone=.28, rags=.8, seed=7.1)
    millstone(b, (-1.62, .50, 1.92), (-20, -28, 0))
    millstone(b, (-2.35, .10, 1.45), (-88, 10, 0), r=.50)
    b.fence([(-2.85, 2.75), (-2.9, .2), (-2.6, -2.4)], .85, broken=.30)
    b.fence([(.9, 2.85), (2.7, 2.8)], .80, broken=.45)
    b.wheel((1.62, .38, 1.35), .42, rot=(-16, 42, 0), broken=3)
    b.sack((-.85, 0, 1.98), .42, "#75684f", rot=(0, 30, 10))
    rubble(b, (1.0, 2.15), (.8, .4), 7, LIMESTONE, size=.34)
    b.ivy((1.05, 0, 1.22), 1.5, 2.1, yaw=41, color=IVY, thick=.7)
    b.ivy((-1.55, 0, .30), 1.3, 2.3, yaw=-79, color=IVY, thick=.7)
    b.tufts([(-1.5, 1.2), (-1.8, -.6), (0, -1.9), (1.8, -.6), (1.4, 1.4)], 26, .44)
    b.tufts([(-2.8, 2.7), (-2.8, -2.4)], 16, .44)
    b.tufts([(.8, 2.9), (2.8, 2.7), (2.8, -1.0)], 18, .42)
    b.tufts([(-2.4, 2.6), (-1.0, 2.7), (.4, 2.9)], 6, .50, "#6a6240", spray="wheat", spread=.22)
    return b


def millstone(b, at, rot, r=.56):
    """A worn runner stone with its furrows and eye, flat side to +Z."""
    with b.at(at, rot):
        n, eye = 14, .12
        rings = [(r, -.10), (r, .08), (r - .03, .11), (eye, .10), (eye, -.10)]
        v = [(q * (1 + b.vary(.02)) * sin(2 * pi * k / n), q * cos(2 * pi * k / n), z) for q, z in rings for k in range(n)]
        b.solid(v, [(n * i + k, n * i + (k + 1) % n, n * ((i + 1) % 5) + (k + 1) % n, n * ((i + 1) % 5) + k) for i in range(5) for k in range(n)], b.pick(LIMESTONE), crease=30)
        for k in range(8):
            with b.at((0, 0, .105), (0, 0, k * 45 + 10)):
                b.box((.05, r * .58, .004), (.035, r * .62, .012), M.stone("#4f4a40"), bevel=0)
