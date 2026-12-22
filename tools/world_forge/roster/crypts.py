"""The skeletons' crypt, sunk in its own barrow, and the demons' portal."""
from math import atan2, cos, degrees, exp, hypot, pi, sin

from kit import DARK_STONE, M, Build, Vector, mix, np, rough, smoothstep, spline, tint
from roster import model
from roster.graves import (BONE, GREY, RUST, SOIL, bone, brazier, candles, flag, headstone, interlace, railings, ribs, skull, stones_along)

GHOST = M.glass("#7fae5a")
GHOST_LIGHT = M.plain("#8fbf5c")
BASALT = [M.rock(c) for c in ("#35302e", "#2c2827", "#3e3734", "#312b2b")]
HELL = [M.glass(c) for c in ("#f0601c", "#ee5417", "#e64312", "#d8300e", "#c01c0a")]      # hot to cooling; red glass burns by day too


# ---- shared -------------------------------------------------------------------------
def terrain(b, half, n, height, color, *, paint=None, dirt=1.0):
    """A square of ground, ``half`` metres each way from the middle, raised to height(x, z)."""
    at = [-half + 2 * half * i / n for i in range(n + 1)]
    v = [(x, height(x, z), z) for z in at for x in at]
    w = n + 1
    f = [(j * w + i, (j + 1) * w + i, (j + 1) * w + i + 1, j * w + i + 1) for j in range(n) for i in range(n)]
    rim = [*range(w), *(j * w + n for j in range(1, w)), *(n * w + i for i in range(n - 1, -1, -1)), *(j * w for j in range(n - 1, 0, -1))]
    v += [(v[k][0], -.5, v[k][2]) for k in rim]        # closed below, so Blender knows which side is up
    m = len(rim)
    f += [(rim[k], rim[(k + 1) % m], w * w + (k + 1) % m, w * w + k) for k in range(m)] + [tuple(range(w * w, w * w + m))]
    b.solid(v, f, color, crease=65, paint=paint, dirt=dirt)


def vein(b, pts, width, color=HELL, *, out=(0, 1, 0)):
    """A glowing crack: a jagged ridge through ``pts``, thinning to its end. out: away from the surface it lies on."""
    out = Vector(out).normalized()
    pts = [Vector(p) for p in pts]
    v = []
    for i, p in enumerate(pts):
        way = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        side = way.cross(out) * width / 2 * (1 - .8 * i / (len(pts) - 1)) * b.rng.uniform(.7, 1.2)
        v += [p - side, p + out * width * .22, p + side]
    f = [(3 * i + k, 3 * i + (k + 1) % 3, 3 * i + 3 + (k + 1) % 3, 3 * i + 3 + k) for i in range(len(pts) - 1) for k in range(3)] + [(0, 1, 2), (len(v) - 3, len(v) - 2, len(v) - 1)]
    hot = [min(len(color) - 1, i * len(color) // (len(pts) - 1)) for i in range(len(pts) - 1) for _ in range(3)] + [0, len(color) - 1] if isinstance(color, list) else None
    b.solid(v, f, color, face_colors=hot, ao=0, dirt=0)


# ---- the skeleton crypt --------------------------------------------------------------
def great_skull(b, at, size, stone):
    """A skull carved from one block, taller than a man's chest, its eyes alight. It has no lower jaw: the doorway is its mouth."""
    ys = [.10, .18, .25, .31, .36, .41, .46, .51, .56, .61, .67, .75, .85, .93, .985]
    rx = np.interp(ys, (.10, .26, .36, .47, .58, .74, .90, .985), (.18, .21, .31, .315, .33, .325, .22, .06))
    front = np.interp(ys, (.10, .26, .36, .47, .58, .74, .90, .985), (.33, .37, .38, .37, .40, .36, .22, .06))

    def pits(a, y):
        """How deep the eye sockets and the nose are cut at this angle and height."""
        q = abs((a + pi) % (2 * pi) - pi)
        return exp(-((q - .46) / .25) ** 4 - ((y - .49 + .05 * (q - .46)) / .095) ** 4), exp(-(q / .15) ** 2 - ((y - .315) / .065) ** 2)

    def cut(a, t):
        y = ys[round(t * (len(ys) - 1))]
        eye, nose = pits(a, y)
        q = abs((a + pi) % (2 * pi) - pi)
        return 1 - .36 * eye - .20 * nose + .10 * exp(-((q - .85) / .25) ** 2 - ((y - .36) / .05) ** 2) + .09 * exp(-(q / .85) ** 2 - ((y - .615) / .035) ** 2)

    def shade(p, c):
        a = atan2(p[0], p[2])
        eye, nose = pits(a, p[1])
        return mix(c, "#141210", min(1, max(eye, nose) * 1.25)) if p[2] > 0 else c
    with b.at(at, rot=(-12, 0, 2), scale=size):
        b.body([(y, x, (z, .30)) for y, x, z in zip(ys, rx, front)], stone, sides=26, square=2.2, shape=cut, paint=shade, crease=55, dent=(.012, .16))
        for i in range(7):
            x = -.165 + .055 * i
            b.box((x, .085 + .010 * abs(i - 3), .315 - 1.6 * x * x), (.050, .17 * b.rng.uniform(.8, 1.0), .07), tint(stone, b.rng.uniform(.72, .92)), rot=(b.vary(5), x * 70, b.vary(4)), bevel=.008)
        for s in (-1, 1):
            b.ball((s * .148, .485, .255), (.075, .070, .04), GHOST, sides=9, rows=6, ao=0)
            b.ball((s * .146, .480, .288), (.038, .036, .02), GHOST_LIGHT, sides=7, rows=4, ao=0, dirt=0)
        vein(b, [(.10, .93, .22), (.13, .84, .325), (.08, .76, .375), (.12, .68, .39), (.09, .62, .405)], .030, M.plain("#1a1714"), out=(.1, .2, 1))


def column(b, at, h, *, r=.27, broken=False):
    """A drum column on a square foot. broken: snapped off at ``h``."""
    x, y, z = at
    b.box((x, y + .09, z), (r * 2.7, .20, r * 2.7), b.pick(GREY), bevel=.03)
    n = max(1, round(h / .62))
    for i in range(n):
        lo, hi = y + .17 + (h - .17) * i / n, y + .17 + (h - .17) * (i + 1) / n
        last = broken and i == n - 1
        b.lathe([(r * 1.02, 0), (r, .04), (r * .98, hi - lo - .05), (r * .93, hi - lo - .01)], b.pick(GREY, .13), center=(x + b.vary(.02), lo, z + b.vary(.02)), rot=(0, b.vary(40), 0),
                sides=11, dent=(.022, .25), crease=36, lift=(lambda a, t: .24 * sin(a + 1) * (t > .5)) if last else None)
    if not broken:
        b.box((x, y + h + .10, z), (r * 2.8, .20, r * 2.8), b.pick(GREY), bevel=.035)


@model("buildings/lair_skeleton_crypt.glb")
def skeleton_crypt():
    """A lord's mausoleum sunk to its shoulders in a barrow. Steps go down to a door somebody has opened from inside."""
    b = Build(23, dirt=1.2)
    top = .85                                   # the barrow's flat top
    w, back, front, eave, peak = 4.9, -3.45, 1.35, 3.25, 4.95
    pit, pit_front = 1.12, 3.30                 # half width of the stair, and where it starts
    stone = DARK_STONE + GREY[:3]

    def barrow(x, z):
        edge = max(abs(x), abs(z)) * .72 + hypot(x, z) * .28 + .30 * rough((x, 0, z), 1.6, 3)
        h = top * smoothstep(4.62, 3.70, edge) + .07 * rough((x, 1, z), .8, 5) - .16 * smoothstep(4.0, 4.5, edge)
        return -.1 if (abs(x) < pit + .05 and front - .5 < z < pit_front - .05) or (abs(x) < w / 2 - .25 and back + .25 < z < front) else h
    turf = lambda p, c: mix(c, "#57603a", .75 * smoothstep(-.25, .45, rough(p, 1.3, 2)) * smoothstep(1.6, 3.4, hypot(p[0], p[2] - 1.5)))
    terrain(b, 4.5, 26, barrow, SOIL, paint=turf)

    # Steps down, walled in, lit from the bottom.
    for i in range(6):
        t = i / 5
        z = pit_front - .16 - i * .345
        green = [mix(c, "#7f9c55", .75 * t * t) for c in GREY]
        stones_along(b, (-pit, top - .10 - i * .145, z), (pit, top - .10 - i * .145 + b.vary(.02), z), (.20, .40), green, each=.75)
    for s in (-1, 1):
        with b.at((s * pit, 0, (front + pit_front) / 2), rot=(0, -90 * s, 0)):
            b.stonework(pit_front - front, top + .02, [mix(c, "#7f9c55", .16) for c in stone], course=.28, length=.5, core_depth=.3)
        stones_along(b, (s * (pit + .20), top + .07, front + .12), (s * (pit + .20), top + .07, pit_front + .1), (.24, .46), each=.7, askew=.03)
    for z, y, half in ((4.18, .22, 1.35), (3.82, .52, 1.25)):       # two worn steps up on to the barrow
        stones_along(b, (-half, y, z), (half, y - .02, z), (.34, .46), each=.9, askew=.03)

    # Walls. The back is plain.
    c = (front + back) / 2
    door = (w / 2 - .78, .0, w / 2 + .78, 2.30)
    b.courses([(-w / 2, back), (-w / 2, front), (w / 2, front), (w / 2, back)], .3, eave, stone, closed=False, course=.40, length=.85, depth=.14, proud=.06, core_depth=.3,
              holes=[(door[0] + front - back, 0, door[2] + front - back, 2.30)])
    with b.at((0, .4, back), rot=(0, 180, 0)):
        b.plate([(-w / 2, 0), (w / 2, 0), (w / 2, eave - .4), (0, peak - .5), (-w / 2, eave - .4)], .3, M.masonry("#625f57"), bevel=0)
    # The way in: black, with something green further down, and somebody standing in it.
    dark, sick = M.plain("#070806"), M.plain("#86b257")
    b.box((0, 1.15, front - 1.55), (2.0, 2.3, .06), dark, bevel=0, cuts=5, paint=lambda p, _: mix(dark, sick, .50 * smoothstep(.9, -.1, p[1] + 1.15 + .5 * abs(p[0]))), dirt=0, ao=0)
    b.box((0, .07, front - .72), (2.0, .06, 1.7), dark, bevel=0, cuts=6, paint=lambda p, _: mix(dark, sick, .62 * smoothstep(1.0, .1, hypot(p[0], p[2] + .25))), dirt=0, ao=0)
    for s in (-1, 1):
        b.box((s * .98, 1.15, front - .75), (.06, 2.3, 1.6), dark, bevel=0, dirt=0)
    for x, y, zz, s in ((-.30, 1.02, -.50, .52), (.36, .78, -.62, .50)):
        with b.at((x, y, front + zz), rot=(-10, -20 * x, 8 * x), scale=s):
            skull(b, (0, 0, 0), 1, color=M.bone("#6b7349"))
            ribs(b, (0, -1.05, -.10), 1.5, rot=(90, 0, 0), color=M.bone("#4d5535"))
            for e in (-1, 1):
                bone(b, (e * .10, -.24, 0), (e * .66, -.32, .02), .07, M.bone("#565e3b"))
                bone(b, (e * .70, -.36, .02), (e * .80, -1.25, .18), .07, M.bone("#4d5535"))
            for e in (-1, 1):
                b.ball((e * .150, .455, .35), (.055, .05, .03), GHOST_LIGHT, sides=6, rows=4, ao=0, dirt=0)
    for s in (-1, 1):
        stones_along(b, (s * .93, .0, front + .06), (s * .93, 2.30, front + .06), (.34, .34), [mix(g, "#7f9c55", .20) for g in GREY], each=.75)
    b.box((0, 2.48, front + .10), (2.55, .40, .42), b.pick(GREY), bevel=.045, cuts=2, dent=(.03, .4), rot=(0, 0, -1.2))

    # A porch front: four columns (one down), a frieze of skulls, and a pediment split open round the great skull.
    z = front + .30
    for x, h in ((-2.18, 1.98), (-1.42, 1.98), (1.42, 1.98), (2.18, .95)):
        column(b, (x, top, z), h, broken=h < 1)
    stones_along(b, (-w / 2 - .10, 3.14, z - .04), (w / 2 + .02, 3.12, z - .04), (.32, .66), each=1.0, askew=.02)
    for i, x in enumerate((-2.06, -1.68, 1.44, 1.84, 2.2)):
        skull(b, (x, 3.30, z + .10), .46, rot=(6, b.vary(16), b.vary(6)), jaw=i % 2 == 0)
    rise = peak - eave - .1
    with b.at((0, 3.28, z - .28)):
        b.stonework(w, rise, stone, course=.34, length=.7, proud=.05, core=None, skip=lambda x, y, _: abs(x) > w / 2 * (1 - (y + .34) / rise) or (x > .7 and y > .62))
        b.plate([(-w / 2, 0), (w / 2, 0), (.95, .92), (.62, 1.02), (.45, 1.25), (0, rise - .15)], .16, M.masonry("#625f57"), at=(0, 0, -.12), bevel=0)
    slope = rise / (w / 2 + .2)
    for s, reach in ((-1, .80), (1, .52)):
        x0 = s * (w / 2 + .26)
        stones_along(b, (x0, 3.36, z - .02), (x0 * (1 - reach), 3.36 + slope * abs(x0) * reach, z - .02), (.26, .62), each=.75, askew=.03, face=(0, 0, 1))
    great_skull(b, (.02, 3.22, z - .10), 1.72, M.stone("#8a8578"))

    # Roof of great slabs, a hole knocked through it with the same green light below.
    ox, ey = w / 2 + .22, eave - .10
    hole = (-.35, -2.05)
    rf = front + .12
    b.slope((-ox, ey, back - .15), (-ox, ey, rf), (0, peak, rf), (0, peak, back - .15), kind="slate", size=(.62, .74), thick=.075, sag=.10, missing=.03, seed=3)
    for z0, z1 in ((rf, hole[0]), (hole[1], back - .15)):
        b.slope((ox, ey, z0), (ox, ey, z1), (0, peak, z1), (0, peak, z0), kind="slate", size=(.62, .74), thick=.075, sag=.04, missing=.03, seed=5)
    low = .42           # below the hole the roof still holds
    b.slope((ox, ey, hole[0] + .1), (ox, ey, hole[1] - .1), (ox * (1 - low), ey + (peak - ey) * low, hole[1] - .1), (ox * (1 - low), ey + (peak - ey) * low, hole[0] + .1),
            kind="slate", size=(.62, .74), thick=.075, sag=.02, missing=.10, seed=8)
    b.box((ox * .40, eave - .25, sum(hole) / 2), (ox * 1.05, .06, 2.6), dark, bevel=0, cuts=6, paint=lambda p, _: mix(dark, sick, .85 * smoothstep(1.15, .2, hypot(p[0], p[2]))), ao=0, dirt=0)
    candles(b, (ox * .36, eave - .24, sum(hole) / 2 + .2), 4, 1.5, .30, flame=GHOST_LIGHT, glow=GHOST)
    for k in range(9):
        q = 2 * pi * k / 9
        t, z1 = .68 + .30 * sin(q), sum(hole) / 2 + .92 * cos(q)
        with b.at((ox * (1 - t), ey + (peak - ey) * t + .03, z1), rot=(0, 0, -degrees(atan2(peak - ey, ox)))), b.at(rot=(b.vary(12), b.vary(50), b.vary(12))):
            b.box((0, 0, 0), (b.rng.uniform(.35, .65), .08, b.rng.uniform(.30, .55)), b.pick([M.slate(h) for h in ("#555b61", "#4a5056", "#5c5a5e")]), bevel=.012)
    stones_along(b, (0, peak + .06, rf - .5), (0, peak + .02, hole[0] + .1), (.22, .40), each=.6, askew=.03, face=(1, 0, 0))
    stones_along(b, (0, peak + .02, hole[1] - .1), (0, peak + .06, back - .1), (.22, .40), each=.6, askew=.03, face=(1, 0, 0))

    # The door slab, dragged out and leant on the stump of the fallen column.
    with b.at((2.30, top - .06, 2.62), rot=(-24, 14, 5)):
        slab = b.pick(GREY)
        b.plate([(-.78, 0), (.78, 0), (.80, 1.50), (.52, 1.98), (.30, 1.90), (.10, 2.14), (-.76, 2.12)], .24, slab, bevel=.04, dent=(.02, .4), crease=34)
        interlace(b, (0, .22), (0, 1.80), .34, .15, tint(slab, .88), waves=2.5, r=.038)
        interlace(b, (-.62, 1.30), (.62, 1.30), .30, .15, tint(slab, .88), waves=2, r=.038)
    for x, zz, tilt, r in ((3.15, 1.55, 78, .26), (3.45, 3.0, 84, .25)):        # its drums, where they rolled
        b.lathe([(r, 0), (r * .98, .30), (r * .95, .62)], b.pick(GREY), center=(x, top + r - .08, zz), rot=(tilt, b.vary(60), 0), sides=11, dent=(.022, .25), crease=36)

    # Paving broken by roots, bones everywhere, railings pushed outwards.
    for x, zz in ((-1.75, 2.45), (-2.55, 2.75), (-1.95, 3.25), (-2.8, 3.55), (-3.3, 2.2), (1.75, 3.45), (2.65, 3.5), (3.45, 2.3), (-3.35, 1.1), (3.3, .6), (0, 3.52), (-.8, 3.5), (.8, 3.5)):
        flag(b, (x, barrow(x, zz) - .03 if zz < 3.5 else .72, zz), .82, .70, thick=.13, tilt=7)
    with b.at((-2.35, top + .03, 2.35)):        # what the door let out, heaped to one side
        for x, y, zz, s in ((0, 0, 0, .46), (.42, -.02, .18, .44), (-.38, 0, .14, .42), (.02, .0, .46, .43), (.20, .30, .20, .42), (-.18, .28, .16, .40)):
            skull(b, (x, y, zz), s, rot=(b.vary(16), b.vary(38), b.vary(22)), jaw=False)
    ribs(b, (1.72, top + .06, 3.75), .80, rot=(4, 62, 0))
    skull(b, (.55, .60, 4.05), .42, rot=(-8, -22, 14))
    for x, zz, q in ((-1.1, 3.75, .3), (-3.2, 3.0, 1.2), (2.9, 3.75, 2.2), (-2.6, 1.95, .2), (3.6, 1.2, 1.4), (-.5, 2.95, 2.7), (.45, 2.3, .5)):
        y = barrow(x, zz) + .08 if abs(x) > 1.05 else top - .02 - max(0, 3.3 - zz) * .42
        bone(b, (x - .32 * cos(q), y, zz - .32 * sin(q)), (x + .32 * cos(q), y + .03, zz + .32 * sin(q)), .058)
    with b.at((0, top - .28, 0)):
        railings(b, [(-1.75, 3.85), (-3.95, 3.80), (-4.05, -3.95)], 1.50, states={0: "bent", 2: "bent", 3: "gone", 5: "bent"}, bent=.09)
        railings(b, [(4.05, -3.95), (3.95, 3.80), (1.95, 3.90)], 1.50, states={1: "bent", 3: "bent", 4: "gone"}, bent=.09)
    headstone(b, (-3.40, barrow(-3.4, -.1) - .05, -.1), "pointed", .85, 1.45, lean=13, tip=-6, yaw=18, sign="cross")
    headstone(b, (3.40, barrow(3.4, -.9) - .12, -.9), "round", .85, 1.15, lean=-14, tip=6, yaw=-20)
    for x, zz in ((-1.36, 3.12), (1.38, 2.2), (-1.36, 1.75)):
        candles(b, (x, top + .19, zz), 3, 1.05, .15, flame=GHOST_LIGHT, glow=GHOST)
    for x in (-.70, .72):
        candles(b, (x, .10, front - .35), 3, 1.1, .16, flame=GHOST_LIGHT, glow=GHOST)
    b.ivy((-2.05, .8, front + .12), 1.0, 2.0, color="#55552e")
    b.ivy((-w / 2 - .12, .7, -1.2), 3.0, 2.4, yaw=-90, color="#4e5230")
    b.tufts([(-3.9, 3.9), (-4.0, -3.8), (4.0, -3.8), (3.9, 3.9)], 26, .50, "#666a3a")
    return b


# ---- the portal --------------------------------------------------------------------
def chain(b, p, q, sag, *, link=.24, size=1.0):
    """Iron links hanging from ``p`` to ``q``."""
    p, q = Vector(p), Vector(q)
    n = max(4, round((q - p).length * 1.05 / (link * .74)))
    pts = [p + (q - p) * i / n - Vector((0, sag * sin(pi * i / n), 0)) for i in range(n + 1)]
    for i, (a, c) in enumerate(zip(pts, pts[1:])):
        way = (c - a).normalized()
        side = way.cross(Vector((0, 1, 0))).normalized()
        flat = side if i % 2 else side.cross(way)
        ring = [(a + c) / 2 + way * link * .5 * cos(t) + flat * link * .30 * sin(t) for t in np.linspace(0, 2 * pi, 7)[:-1]]
        other = way.cross(flat)
        r, v, m = .030 * size, [], 3
        for t, o in zip(np.linspace(0, 2 * pi, 7)[:-1], ring):
            out = (way * cos(t) + flat * sin(t))
            v += [o + out * r * cos(u) + other * r * sin(u) for u in (0, 2.1, 4.2)]
        b.solid(v, [(m * k + j, m * ((k + 1) % 6) + j, m * ((k + 1) % 6) + (j + 1) % m, m * k + (j + 1) % m) for k in range(6) for j in range(m)], b.pick(RUST), crease=60)


@model("buildings/poi_demon_portal.glb", ao_reach=.7)
def demon_portal():
    """A horned ring of black stone, split by the heat behind it, with a red skin stretched across."""
    b = Build(31, dirt=.5)
    cy, rx, ry, zc = 2.05, 1.22, 1.50, -.75         # middle and inner radii of the ring
    lean = -9

    # Burnt ground, split by glowing cracks.
    def burnt(x, z):
        far = hypot(x, z + .3) * (1 + .14 * rough((x, 2, z), 1.1, 4))
        return .20 * smoothstep(3.0, 1.2, far) + .05 * rough((x, 0, z), .6, 1) - .22 * smoothstep(2.3, 2.95, far)
    terrain(b, 2.95, 20, burnt, M.earth("#231d19"), paint=lambda p, c: mix("#1b1614", "#4a3a2b", smoothstep(1.6, 2.7, hypot(p[0], p[2] + .3)) * .9), dirt=.4)
    for a, ln in ((.25, 1.7), (1.05, 1.5), (-.55, 1.75), (-1.25, 1.35), (.65, 2.0), (2.1, 1.1), (-2.2, 1.0)):
        q, pts = a, []
        r = .75
        for i in range(7):
            x, z = sin(q) * r, zc + .35 + cos(q) * r
            pts.append((x, burnt(x, z) + .015, z))
            r += ln / 6
            q += b.vary(.22)
        vein(b, pts, .15)
        if a in (.25, -.55, .65):
            x, _, z = pts[3]
            vein(b, [pts[3], (x + .2 * cos(a), burnt(x + .2, z) + .02, z + .24), (x + .42 * cos(a), burnt(x + .4, z) + .02, z + .30)], .09)

    # Two rings of broken paving round its foot, the same fire between the stones.
    b.lathe([(1.98, .02), (1.94, .17), (1.24, .20), (1.20, .33), (.1, .33)], HELL[2:4], center=(0, 0, zc), sides=24, ao=0, dirt=0,
            shape=lambda a, t: 1 if min(a, 2 * pi - a) < 1.9 else .30)       # none behind, where there is no paving
    for r0, r1, high, n in ((1.28, 2.06, .27, 9), (.42, 1.24, .46, 6)):
        marks = np.cumsum([b.rng.uniform(.7, 1.3) for _ in range(n)])
        for u0, u1 in zip([0, *(marks / marks[-1])], marks / marks[-1]):
            a0, a1 = (-1.95 + 3.9 * u + e / r1 for u, e in ((u0, .035), (u1, -.035)))
            h = high + b.vary(.05)
            v = [(sin(a) * r * b.rng.uniform(.96, 1.03), y + b.vary(.03) * (y > 0), zc + cos(a) * r * b.rng.uniform(.96, 1.03))
                 for y in (-.05, h) for a, r in ((a0, r0), (a0, r1), ((a0 + a1) / 2, r1 * 1.03), (a1, r1), (a1, r0))]
            b.solid(v, [(0, 1, 2, 3, 4), (5, 6, 7, 8, 9)] + [(k, (k + 1) % 5, 5 + (k + 1) % 5, 5 + k) for k in range(5)], b.pick(BASALT, .2), bevel=.035, cuts=1, dent=(.03, .3), crease=28)

    with b.at((0, 0, zc), rot=(lean, 0, 0)):
        # The heat itself is a ring; the black blocks round it have shrunk and cracked apart.
        mid = 1.24
        b.ring((0, cy, 0), (rx * mid, ry * mid), .17, HELL[2], rot=(90, 0, 0), sides=30, tube=6, ao=0, dirt=0)
        b.ring((0, cy, 0), (rx * 1.02, ry * 1.02), .055, HELL[1], rot=(90, 0, 0), sides=30, tube=5, ao=0)
        n = 17
        marks = np.cumsum([b.rng.uniform(.75, 1.3) for _ in range(n)])
        marks = [0, *(marks / marks[-1])]
        for u0, u1 in zip(marks, marks[1:]):
            a0, a1 = 2 * pi * u0 + .035, 2 * pi * u1 - .035
            deep, grown = b.rng.uniform(.30, .44), b.rng.uniform(1.44, 1.66)
            v = []
            for d in (-deep, deep):
                for a, k in ((a0, 1.0), (a1, 1.0), (a1, grown + b.vary(.10)), (a0, grown + b.vary(.10))):
                    v.append((sin(a) * rx * k + b.vary(.03), cy + cos(a) * ry * k + b.vary(.03), d * (1 if k == 1 else .72) + b.vary(.05)))
            b.solid(v, [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], b.pick(BASALT, .15), bevel=.05, cuts=1, dent=(.05, .30), crease=26)
            if b.rng.random() < .75:        # a crack working out through the block
                a, k0 = (a0 + a1) / 2 + b.vary(.05), 1.04
                pts = [(sin(a + b.vary(.05)) * rx * (k0 + .11 * i), cy + cos(a + b.vary(.05)) * ry * (k0 + .11 * i), deep * (1 - .10 * i) + .035) for i in range(5)]
                vein(b, pts, .10, out=(0, 0, 1))
        # The skin: a slow whirlpool, dark in its folds, with threads of fire drawn into the middle.
        def whirl(x, y):
            far = hypot(x / rx, y / ry)
            return .5 + .5 * sin(3 * atan2(x, y) + 7.5 * far + 1.3 * rough((x, y, 0), .7, 2)), far

        def skin(p, _):
            fold, far = whirl(p[0], p[1] - cy)
            return mix(mix("#26060a", "#c22a12", fold ** 1.3), "#ff8a3c", .75 * smoothstep(.62, .0, far) + .35 * smoothstep(.75, 1.05, far) * fold)

        def film(x, y):
            fold, far = whirl(x, y)
            return -.20 * (1 - far * far) + .06 * fold * min(1, far * 2)
        b.sheet(lambda u, v: (sin(2 * pi * u) * rx * 1.04 * v, cy + cos(2 * pi * u) * ry * 1.04 * v, film(sin(2 * pi * u) * rx * v, cos(2 * pi * u) * ry * v)), 44, 9, .03, M.plain("#c22a12"),
                paint=skin, ao=.3, dirt=0, crease=80)
        for k in range(6):
            pts = []
            for i in range(15):
                far = .98 - .062 * i
                a = 2 * pi * k / 6 + .3 - 2.4 * far + .07 * sin(1.7 * i + k)
                x, y = sin(a) * rx * far, cos(a) * ry * far
                pts.append((x, cy + y, film(x, y) + .03))
            vein(b, pts, .08 if k % 2 else .13, HELL[::-1], out=(0, 0, 1))
        # Horns.
        for s in (-1, 1):
            path = [((s * 1.18, cy + 1.62, 0), .40), ((s * 1.75, cy + 2.05, .05), .35), ((s * 2.12, cy + 2.55, .18), .26), ((s * 2.02, cy + 3.02, .40), .15), ((s * 1.66, cy + 3.26, .62), .025)]
            pts = [(tuple(map(float, q[:3])), float(q[3])) for q in spline([(*p, r) for p, r in path], 5)]
            b.limb([(p, r * (1.10 if i % 2 else .93)) for i, (p, r) in enumerate(pts)], [mix(M.bone("#2e2724"), "#8a7a63", min(1, (i / len(pts)) ** 2.2)) for i in range(len(pts))], sides=10, crease=40)

    # Splinters of the same stone thrust out of the ground round its foot.
    for x, z, h, tilt in ((-1.95, -1.35, 1.75, 16), (-2.35, -.55, 1.05, 24), (2.0, -1.30, 1.45, -18), (2.40, -.45, 1.15, -26), (-1.45, .15, .75, 14), (1.50, .10, .85, -15), (.9, -1.9, 1.2, -8), (-.7, -2.0, 1.3, 9)):
        with b.at((x, -.1, z), rot=(b.vary(9), b.vary(40), 0)), b.at(rot=(0, 0, tilt)):
            r = h * .19 + .06
            b.body([(-.1, r, r * .85), (h * .5, r * .86, r * .72, b.vary(.05), b.vary(.05)), (h * .8, r * .55, r * .45, b.vary(.06), 0), (h, .02, .02, b.vary(.10), 0)], b.pick(BASALT), sides=6, dent=(.04, .3), crease=20)

    # Chained down, for what good it does.
    for s in (-1, 1):
        for (x0, y0, z0), (x1, z1), sag in (((1.72, 3.05, -.72), (2.55, 1.15), .28), ((1.86, 1.95, -.70), (2.62, -1.75), .16)):
            y1 = .55
            b.limb([((s * x1, -.2, z1), .085), ((s * (x1 + .05), y1 + .12, z1 + .02), .070)], b.pick(RUST), sides=6)
            b.ring((s * x1, y1, z1), .11, .035, b.pick(RUST), rot=(90, 30, 0), sides=9, tube=4)
            b.ring((s * x0, y0, z0 + .30), .13, .035, b.pick(RUST), rot=(70, 0, 0), sides=9, tube=4)
            chain(b, (s * x0, y0 - .08, z0 + .34), (s * x1, y1 + .02, z1), sag)

    # Whoever opened it left their lights burning, and stayed.
    for x, z in ((-1.15, 1.35), (1.10, 1.45), (0, 2.15)):
        candles(b, (x, burnt(x, z), z), 3, 1.0, .17)
    brazier(b, (-1.95, 0, 1.75), h=1.15)
    brazier(b, (1.95, 0, 1.75), h=1.15, lean=4)
    skull(b, (-.52, burnt(-.5, 1.75), 1.80), .42, rot=(-10, 24, 9))
    skull(b, (.62, .16, 1.95), .40, rot=(-6, -30, -14), jaw=False)
    for x, z, q in ((-.1, 1.35, .5), (1.45, .95, 1.8), (-1.6, .85, 2.6), (.85, 2.35, .1)):
        bone(b, (x - .3 * cos(q), .16, z - .3 * sin(q)), (x + .3 * cos(q), .19, z + .3 * sin(q)), .055, tint(BONE[1], .75))
    return b
