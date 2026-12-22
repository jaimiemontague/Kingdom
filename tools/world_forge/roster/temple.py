"""The temple of the sun: a frontier church older than the town, patched by every generation since.

One piece: platform, steps, forecourt and the two menhirs it was built beside. A person is about 3 of these metres tall.
"""
from math import atan, ceil, cos, degrees, pi, sin

from kit import BRASS, DARK_STONE, IRON, M, OLD_TIMBER, Build, Vector, rough, tint
from roster import model

ASHLAR = [M.stone(c) for c in ("#9c927b", "#8f8570", "#a79c83", "#857c69", "#94876c", "#7d776a", "#a2937a", "#6f6b62")]
PALE = [M.stone(c) for c in ("#a0957d", "#948973", "#a99d83", "#8c8370")]
CORE = M.masonry("#7b7361")
FLAGS = [M.stone(c) for c in ("#777061", "#6b6557", "#837b6a", "#625d51", "#756a57", "#6d6d63")]
LEAD = [M.slate(c) for c in ("#68716a", "#5d6860", "#73796e", "#555d58", "#60735f", "#706c61", "#4f5f54")]
ROOF = [M.slate(c) for c in ("#55554f", "#4a4c49", "#605e56", "#4f5347", "#5d554b", "#575f4e")]
GILT = M.metal("#c39a48")
GLASS = [M.glass(c) for c in ("#ffbe55", "#ffa53c", "#ffd486")]
RED, GOLD = "#6e2822", "#94763a"
WAX = M.bone("#cbbf9c")

P = .40                                     # top of the platform
FZ, BZ, HALF = 1.40, -4.85, 1.70            # the nave: front, back, half its width
CZ = -2.20                                  # the crossing, under the drum
EAVE, RIDGE, PITCH = 2.95, 5.20, 1.216      # the nave roof; PITCH is metres down per metre out


# ---- pieces ---------------------------------------------------------------------------------------
def block(b, at, size, color=None, *, rot=(0, 0, 0), bevel=.03, wear=.05, taper=(1, 1)):
    """One hewn stone, no corner quite where the mason meant it. ``at``: middle of its underside."""
    x, y, z = size[0] / 2, size[1], size[2] / 2
    v = []
    for up in (0, 1):
        for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            kx, kz = taper if up else (1, 1)
            v.append((sx * x * kx * (1 - b.rng.random() * wear), up * y * (1 - b.rng.random() * wear), sz * z * kz * (1 - b.rng.random() * wear)))
    with b.at(at, rot):
        b.solid(v, [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], b.pick(color or ASHLAR), bevel=bevel, crease=36)


def paving(b, x0, x1, z0, z1, y, *, size=.66, keep=None):
    """Uneven flagstones over a rectangle; ``keep(x, z)`` False leaves one out."""
    verts, faces, tones, paints = [], [], [], [b.pick(FLAGS, .14) for _ in range(9)]
    z = z0
    while z < z1 - .15:
        zz = min(z1, z + size * b.rng.uniform(.70, 1.15))
        zz = z1 if z1 - zz < .22 else zz
        x = x0 - b.rng.random() * size * .5
        while x < x1 - .10:
            xx = x + size * b.rng.uniform(.70, 1.60)
            xx = x1 + b.vary(.05) if x1 - xx < .28 else xx
            if (keep is None or keep((x + xx) / 2, (z + zz) / 2)) and b.rng.random() > .03:
                k, lift, lean = len(verts), b.vary(.018), (b.vary(.02), b.vary(.02))
                edge = [(u + b.vary(.03), w + b.vary(.03)) for u, w in ((x + .02, z + .02), (xx - .02, z + .02), (xx - .02, zz - .02), (x + .02, zz - .02))]
                mx, mz = (x + xx) / 2, (z + zz) / 2
                for inset, h in ((0, -.12), (0, -.025), (.10, 0)):
                    for (u, w), (sx, sz) in zip(edge, ((-1, -1), (1, -1), (1, 1), (-1, 1))):
                        verts.append((u + (mx - u) * inset, y + h + lift + lean[0] * sx + lean[1] * sz, w + (mz - w) * inset))
                faces.append((k + 8, k + 9, k + 10, k + 11))
                faces += [(k + 4 * r + j, k + 4 * r + (j + 1) % 4, k + 4 * r + 4 + (j + 1) % 4, k + 4 * r + 4 + j) for r in (0, 1) for j in range(4)]
                tones += [b.rng.randrange(9)] * 9
            x = xx
        z = zz
    b.solid(verts, faces, paints, face_colors=tones, crease=30, dirt=1.15)


def voussoirs(b, pts, deep, thick, z, colors=PALE):
    """Wedge stones standing on a curve [(x, y), ...], ``deep`` metres outwards (to the left of the way it runs)."""
    out = []
    for i, p in enumerate(pts):
        q, r = Vector((*pts[max(0, i - 1)], 0)), Vector((*pts[min(len(pts) - 1, i + 1)], 0))
        way = (r - q).normalized()
        out.append((Vector((*p, 0)), Vector((-way.y, way.x, 0))))
    for (p, n), (q, m) in zip(out, out[1:]):
        d = deep * b.rng.uniform(.88, 1.12)
        g = (q - p) * .025
        b.plate([v[:2] for v in (p + g, p + g + n * d, q - g + m * d, q - g)], thick * b.rng.uniform(.9, 1.08), b.pick(colors), at=(0, 0, z), bevel=.022, crease=36)


def drum(b, y, r, h, *, broken=0.0, top=None):
    """One stone of a column. broken: how jagged its top is (metres)."""
    seed, shift = b.rng.random() * 9, (b.vary(.018), b.vary(.018))
    b.body([(y, r * .95, r * .95, *shift), (y + .04, r, r, *shift), (y + h - .04, (top or r), (top or r), *shift), (y + h, (top or r) * .95, (top or r) * .95, *shift)],
           b.pick(PALE, .08), sides=12, shape=lambda a, t: 1 - .05 * max(0.0, rough((cos(a), 2 * t + y, sin(a)), .7, seed)) - .02 * (sin(6 * a) > .6),
           lift=(lambda a, t: broken * (rough((cos(a) * .3, 0, sin(a) * .3), .3, seed) - .3) * (t > .6)) if broken else None, crease=34)


def column(b, at, stones, r=.19, *, capital=True, broken=0.0, lean=(0, 0, 0)):
    """A column of separate drums on a square foot. stones: their heights."""
    with b.at(at, lean):
        block(b, (0, 0, 0), (r * 2.7, .16, r * 2.7), PALE)
        b.lathe([(r * 1.10, .15), (r * 1.28, .19), (r * 1.28, .23), (r * 1.02, .27)], b.pick(PALE), sides=12)
        y = .25
        for i, h in enumerate(stones):
            drum(b, y, r * (1 - .03 * i), h, broken=broken if i == len(stones) - 1 else 0, top=r * (.97 - .03 * i))
            y += h
        if capital:
            b.body([(y - .02, r * .92, r * .92), (y + .05, r * 1.05, r * 1.05), (y + .20, r * 1.5, r * 1.5)], b.pick(PALE), sides=8, square=2.6, crease=30)
            block(b, (0, y + .19, 0), (r * 3.3, .13, r * 3.3), PALE)
    return at[1] + y


def buttress(b, at, yaw, height, *, wide=.42, deep=.46):
    """Stacked stones propping a wall, stepping back once, each step shedding rain."""
    with b.at(at, rot=(0, yaw, 0)):
        y, stage = -.02, 0
        while y < height - .1:
            h = b.rng.uniform(.30, .46)
            if stage == 0 and y > height * .55:
                stage = 1
                block(b, (0, y - .03, deep * .42), (wide * 1.05, .13, deep * .62), PALE, rot=(24, 0, 0))
            d = deep * (1 if stage == 0 else .62)
            block(b, (b.vary(.015), y, d / 2 - .08), (wide * b.rng.uniform(.9, 1.06), h, d * b.rng.uniform(.94, 1.06) + .16))
            y += h
        block(b, (0, y - .06, deep * .20), (wide * 1.1, .14, deep * .74), PALE, rot=(28, 0, 0))


def lancet(b, at, wide, high, *, yaw=0):
    """A narrow pointed window with a heavy stone surround. ``at``: middle of its sill, on the wall's face."""
    w, spring = wide / 2, high - wide * .85
    arch = [(-w, spring), (-w * .62, spring + wide * .52), (0, high), (w * .62, spring + wide * .52), (w, spring)]
    with b.at(at, rot=(0, yaw, 0)):
        b.plate([(-w, 0), (w, 0), *arch[::-1]], .04, b.pick(GLASS), at=(0, 0, .02), bevel=0, ao=.25)
        b.box((0, high * .46, .05), (.03, high * .92, .02), IRON, bevel=0)
        for y in (.30, .62):
            b.box((0, high * y, .05), (wide, .03, .02), IRON, bevel=0)
        for s in (-1, 1):
            block(b, (s * (w + .07), 0, .05), (.15, spring + .01, .18), PALE, bevel=.02)
        voussoirs(b, [arch[0], arch[1], arch[2]], .15, .20, .06)
        voussoirs(b, [arch[2], arch[3], arch[4]], .15, .20, .06)
        block(b, (0, -.13, .07), (wide + .40, .14, .26), PALE, bevel=.02)


def gable(b, half, top, pitch, *, holes=(), course=.33, length=.60):
    """A stone gable on z = 0 facing +Z that stands above the roof behind it, its slopes capped with coping stones."""
    def rake(x):
        return top - pitch * abs(x)
    b.plate([(-half, 0), (half, 0), (half, rake(half)), (0, top), (-half, rake(half))], .30, CORE, at=(0, 0, -.165), bevel=0)
    b.courses([(-half, 0), (half, 0)], P - .05, top, ASHLAR, closed=False, core=None, course=course, length=length, proud=.06,
              holes=[(x0 + half, y0, x1 + half, y1) for x0, y0, x1, y1 in holes], ruin=lambda s: rake(s - half) - .02)
    angle, run = degrees(atan(pitch)), half * (1 + pitch * pitch) ** .5
    n = ceil(run / .52)
    for s in (-1, 1):
        for i in range(n):
            if i == 1 and s > 0 and half > 1:       # one has slid off
                continue
            t = (i + .5) / n
            block(b, (s * half * t, rake(half * t) - .06, -.15), (run / n * .98, .16 + b.rng.random() * .03, .42 + b.vary(.02)), PALE, rot=(0, 0, -s * angle + b.vary(1.5)))
        block(b, (s * (half - .02), rake(half) - .26, -.13), (.36, .34, .46), PALE)


def sun_window(b, r):
    """The sun over the door: a round window of gold glass in a stone ring, gilded rays, and the red ground they were once painted on.
    Built on z = 0, centred on the origin."""
    seed = b.rng.random() * 9
    ground = [(k * sin(a), k * cos(a)) for a, k in ((2 * pi * i / 30, r * 1.98 - .34 * max(0.0, rough((sin(i * .21) * 2, cos(i * .21) * 2, 0), .8, seed)) - .05 * b.rng.random()) for i in range(30))]
    b.plate(ground, .05, M.plaster("#74332a"), at=(0, 0, .03), bevel=0, dirt=1.3)
    n = 8
    for i in range(n):          # petals of glass, no two at the same tilt
        a0, a1 = 2 * pi * i / n, 2 * pi * (i + 1) / n
        v = [(r * k * sin(a), r * k * cos(a), .085 + b.vary(.008)) for k, a in ((.26, a0), (.97, a0), (1.0, (a0 + a1) / 2), (.97, a1), (.26, a1))]
        v += [(x, y, z - .03) for x, y, z in v]
        b.solid(v, [(0, 1, 2, 3, 4), (9, 8, 7, 6, 5)] + [(j, (j + 1) % 5, 5 + (j + 1) % 5, 5 + j) for j in range(5)], b.pick(GLASS), ao=.25)
        b.box((r * .64 * sin(a0), r * .64 * cos(a0), .10), (.042, r * .80, .06), b.pick(DARK_STONE), rot=(0, 0, -degrees(a0)), bevel=0)
    b.lathe([(r * .24, .05), (r * .24, .12)], GLASS[2], rot=(90, 0, 0), sides=12, ao=.25)
    b.ring((0, 0, .11), r * .27, .030, b.pick(DARK_STONE), rot=(90, 0, 0), sides=12, tube=4)
    for i in range(9):          # the gilded ring is beaten plate, in pieces that no longer meet
        a0, a1 = 2 * pi * i / 9 + .02, 2 * pi * (i + 1) / 9 - .02
        arc = [a0 + (a1 - a0) * k / 3 for k in range(4)]
        with b.at((b.vary(.008), b.vary(.008), .10 + b.vary(.008))):
            b.plate([(r * sin(a), r * cos(a)) for a in arc] + [((r + .13) * sin(a), (r + .13) * cos(a)) for a in arc[::-1]], .07, b.pick(GILT, .14), bevel=.012, crease=30)
    for i in range(16):         # rays: long, short, one bent, one gone
        if i == 11:
            continue
        a, tip = 2 * pi * i / 16, r + (.50 if i % 2 == 0 else .33) * b.rng.uniform(.92, 1.05)
        with b.at((0, 0, .075), rot=(0, 0, -degrees(a) + (9 if i == 6 else b.vary(2)))):
            w, r0 = .105 if i % 2 == 0 else .080, r + .10
            b.solid([(-w, r0, 0), (w, r0, 0), (b.vary(.02), tip, .02 + b.rng.random() * .04), (0, r0, .08)], [(0, 1, 3), (1, 2, 3), (2, 0, 3), (0, 2, 1)], b.pick(GILT, .12), crease=10)


def sun(b, r, rays=12):
    """A flat gilded sun, seen from both sides."""
    pts = [(k * sin(pi * i / rays), k * cos(pi * i / rays)) for i in range(2 * rays) for k in ((r * b.rng.uniform(.88, 1.05) if i % 2 == 0 else r * .60),)]
    b.plate(pts, .035, GILT, bevel=0, crease=20)
    b.ball((0, 0, 0), (r * .46, r * .46, .075), tint(GILT, 1.1), sides=12, rows=6)


def candle(b, at, h, r=.032):
    b.lathe([(r * 1.5, 0), (r, .03), (r * .9, h)], b.pick(WAX, .1), center=at, sides=5, crease=60)
    b.ball((at[0], at[1] + h + .05, at[2]), (.024, .055, .024), GLASS[1], sides=4, rows=3)


def menhir(b, at, height, wide, deep, *, yaw=0, lean=0, snapped=False):
    """A standing stone, older than the temple: its foot goes far down, its sun disc has nearly weathered away."""
    seed = b.rng.random() * 9
    rows = [(-2.0, 1.12), (0, 1.10), (.16, 1.04), (.36, .98), (.56, .93), (.76, .82), (.90, .66), (1.0, .36)] if not snapped else \
        [(-2.0, 1.12), (0, 1.12), (.20, 1.06), (.44, .98), (.68, .92), (.88, .86), (1.0, .66)]
    with b.at(at, rot=(0, yaw, lean)):
        b.body([(y if y < 0 else y * height, wide / 2 * k, deep / 2 * k, .05 * sin(5 * y + seed), 0) for y, k in rows], M.rock("#77756c"), sides=10, square=3.0,
               shape=lambda a, t: 1 + .11 * rough((sin(a), 3.2 * t, cos(a)), .8, seed), crease=22, dirt=1.25,
               lift=lambda a, t: (.26 * sin(a + .6) if snapped else .10 * sin(2 * a)) * height * .4 * (t > .95))
        with b.at((.02, height * .66, deep * .47), rot=(-3, 0, b.vary(4))):        # carved long before the priests came
            b.ring((0, 0, 0), .17, .026, M.rock("#9a9482"), rot=(90, 0, 0), sides=12, tube=4)
            for i in range(8):
                a = 2 * pi * i / 8
                b.box((.27 * sin(a), .27 * cos(a), -.005), (.035, .10, .04), M.rock("#9a9482"), rot=(0, 0, -degrees(a)), bevel=0)
        for y, tone in ((.40, RED), (.45, GOLD)):       # votive rags tied round it
            b.ring((.02, y * height, 0), (wide * .53, deep * .56), .022, M.cloth(tone), sides=10, tube=4, height=.07, rot=(b.vary(5), 0, b.vary(5)))
        for x in (-.16, -.05, .10):
            hang, k = b.rng.uniform(.22, .42), b.rng.random()
            b.sheet(lambda u, v: (x + (u - .5) * .08 + .03 * sin(5 * v + 7 * k), height * .42 - v * hang, deep * .58 + .03 * sin(4 * v + 6 * k)), 1, 3, .010, M.cloth(b.rng.choice((RED, GOLD, "#8d8570"))), dirt=1.4)


# ---- the building --------------------------------------------------------------------------------
def platform(b):
    """Footings of great rough stones going deep, dressed stone above, worn steps, a broken forecourt."""
    for path, top in ((b.rect(7.70, 7.85, center=(0, -1.175)), P - .03), (b.rect(3.7, 2.45, center=(0, 3.85)), .05)):
        b.courses(path, -2.0, -.12, DARK_STONE + ASHLAR[-2:], course=.94, length=1.6, proud=.10, core=None, jitter=.05)
        b.courses(path, -.12, top, ASHLAR, course=.26, length=1.0, proud=.06, core=M.earth("#5c5341"), jitter=.03)
    paving(b, -3.75, 3.75, 1.20, 2.70, P + .03)
    for s in (-1, 1):
        paving(b, min(s * 2.55, s * 3.75), max(s * 2.55, s * 3.75), -1.1, 1.20, P + .03)
        paving(b, min(s * 1.9, s * 3.75), max(s * 1.9, s * 3.75), -5.0, -3.4, P + .03, size=.9)
    paving(b, -1.95, 1.95, 3.35, 5.15, .11, keep=lambda x, z: abs(x) + z < 6.25)
    for y, z, half in ((.0, 3.12, 1.42), (.14, 2.88, 1.22)):       # each step is several stones, sunk where feet fall
        x = -half
        while x < half - .1:
            w = min(half - x, b.rng.uniform(.55, .95))
            w = half - x if half - x - w < .3 else w
            block(b, (x + w / 2, y - .10, z + b.vary(.02)), (w - .015, .245 - .035 * (abs(x + w / 2) < .7), .46), FLAGS, rot=(b.vary(1.2), b.vary(1.2), b.vary(1.5)), bevel=.04)
            x += w


def roof_pair(b, half, eave, ridge, z0, z1, seed, coarse=None, **kw):
    """The two slopes of a slate roof whose ridge runs along Z from z0 (front) to z1 (back). coarse: +X, -X, both (0) or neither
    side gets big slates, where no player looks."""
    fine, big = (.31, .50), (.46, .84)
    b.slope((half, eave, z0), (half, eave, z1), (0, ridge, z1), (0, ridge, z0), ROOF, kind="slate", size=big if coarse in (0, 1) else fine, thick=.030, sag=.05, seed=seed, **kw)
    b.slope((-half, eave, z1), (-half, eave, z0), (0, ridge, z0), (0, ridge, z1), ROOF, kind="slate", size=big if coarse in (0, -1) else fine, thick=.030, sag=.05, seed=seed + 2, **kw)
    b.ridge((0, ridge + .02, z0), (0, ridge + .02, z1), LEAD, kind="slate", size=.15, sag=.05)


def nave(b):
    body = [(-HALF + .05, 0), (HALF - .05, 0), (HALF - .05, EAVE + .05), (0, RIDGE - .16), (-HALF + .05, EAVE + .05)]
    b.plate(body, FZ - BZ - .2, CORE, at=(0, 0, (FZ + BZ) / 2 - .1), bevel=0)
    with b.at((0, 0, FZ)):
        gable(b, HALF, RIDGE + .16, PITCH, holes=[(-.64, 0, .64, 2.35)])
        front(b)
    for s in (-1, 1):       # side walls: only the stretch between turret and transept is seen
        ends = [(s * HALF, .3), (s * HALF, -1.25)]
        b.courses(ends if s > 0 else ends[::-1], P - .05, EAVE, ASHLAR, closed=False, core=None, course=.36, length=.72, proud=.06)
        b.box((s * (HALF + .02), EAVE - .10, -.4), (.16, .16, 1.9), b.pick(PALE), bevel=.03)
    roof_pair(b, HALF + .17, EAVE - .02, RIDGE, FZ - .34, -1.75, 3, missing=.03)
    roof_pair(b, HALF + .17, EAVE - .02, RIDGE, -2.65, BZ - .12, 9, coarse=0)


def front(b):
    """Door, sun and bell on the gable wall (z = 0 is the wall's face)."""
    b.door((0, P - .06, .07), 1.16, 2.02, [M.wood(c) for c in ("#5e2b22", "#542820", "#69352a", "#4c2a22")], frame=DARK_STONE, arch=.52, boards=7, straps=2, step=None)
    b.beam((0, P, .125), (0, P + 1.93, .125), OLD_TIMBER, size=(.075, .05), bow=.004)
    b.ring((-.09, P + .92, .135), .055, .011, BRASS, rot=(90, 0, 0), sides=10, tube=5)
    w, spring, crown = .72, P + 1.50, P + 2.16
    voussoirs(b, [(x, crown - (crown - spring) * abs(x / w) ** 2.2) for x in (-w, -.66, -.52, -.34, -.12, .12, .34, .52, .66, w)], .27, .30, .10)
    for s in (-1, 1):       # shafts carrying the arch; one has lost its middle
        x = s * (w + .10)
        block(b, (x, P - .02, .14), (.34, .22, .36), PALE)
        for y, h in ((.20, .62), (.82, .55)):
            if not (s > 0 and y > .8):
                b.lathe([(.105, 0), (.115, .03), (.105, h)], b.pick(PALE), center=(x + b.vary(.01), P + y, .17), sides=9)
        block(b, (x, P + 1.36, .14), (.32, .18, .36), PALE, taper=(1.15, 1.1))
        block(b, (x, P + .2, .02), (.24, 1.18, .16))
    with b.at((0, 3.84, .06)):
        sun_window(b, .47)
    # The bell hangs in a stone cote on the point of the gable.
    with b.at((0, RIDGE - .12, -.15)):
        block(b, (0, 0, 0), (1.10, .24, .50), PALE)
        for s in (-1, 1):
            block(b, (s * .40, .23, 0), (.25, .36, .42))
            block(b, (s * .40, .58, 0), (.23, .26, .40), PALE)
        voussoirs(b, [(-.29 * cos(pi * i / 5), .82 + .26 * sin(pi * i / 5)) for i in range(6)], .22, .40, 0)
        for s in (-1, 1):
            block(b, (s * .27, 1.17, 0), (.66, .11, .54), PALE, rot=(0, 0, -s * 33))
        block(b, (0, 1.33, 0), (.16, .22, .16), PALE, taper=(.5, .5))
        b.beam((-.34, .90, .02), (.34, .90, .02), OLD_TIMBER, size=(.09, .09))
        b.lathe([(.235, .30), (.205, .33), (.165, .42), (.145, .58), (.12, .66), (.03, .69), (.03, .74)], M.metal("#94773a"), center=(.02, .14, .06), rot=(5, 0, 3), sides=14)
        b.ball((.02, .42, .08), .05, IRON, sides=7, rows=5)


def transept(b, s):
    """One arm of the cross, s = 1 the viewer's right."""
    half, out, top = .95, 3.42, 4.42
    with b.at((0, 0, CZ), rot=(0, 90 * s, 0)):          # local +Z runs outwards
        b.plate([(-half + .05, 0), (half - .05, 0), (half - .05, 3.0), (0, 4.12), (-half + .05, 3.0)], out - .8, CORE, at=(0, 0, (out + .7) / 2), bevel=0)
        with b.at((0, 0, out)):
            gable(b, half, top, 1.22, course=.36, length=.66)
            lancet(b, (0, 1.35, .05), .42, 1.45)
        buttress(b, (-s * half * .98, P, out - .24), 0, 2.35, wide=.44, deep=.62)
        b.box((s * half * .96, P + 1.1, out + .05), (.42, 2.3, .5), CORE, bevel=.03)
        roof_pair(b, half + .14, EAVE, 4.24, out - .32, .75, 14 + 3 * s, coarse=s, missing=.02)
    face = [(s * HALF, CZ + half), (s * out, CZ + half)]
    b.courses(face if s > 0 else face[::-1], P - .05, EAVE + .02, ASHLAR, closed=False, core=None, course=.36, length=.66, proud=.06)
    lancet(b, (s * 2.66, 1.45, CZ + half + .05), .34, 1.25)


def turret(b, s, top, cap):
    x, z, r = s * 2.08, .84, .74
    b.lathe([(r - .07, 0), (r - .07, top)], CORE, center=(x, 0, z), sides=14)
    b.courses(b.circle(r + .07, 14, (x, z)), P - .05, P + .26, PALE, course=.31, length=.55, proud=.03, core=None)
    b.courses(b.circle(r, 14, (x, z)), P + .26, top - .20, ASHLAR, course=.34, length=.56, proud=.055, core=None,
              skip=lambda px, py, pz: abs(px) < HALF and pz < FZ - .2)
    b.courses(b.circle(r + .10, 14, (x, z)), top - .20, top + .03, PALE, course=.23, length=.42, proud=.03, core=None)
    b.cone((x, top, z), r + .24, cap, ROOF, kind="slate", size=(.29, .46), flare=.13, lean=(b.vary(.05), b.vary(.05)), missing=.03, tip=.07)
    b.lathe([(.12, -.16), (.10, .02), (.05, .08), (.035, .30), (.08, .36), (.08, .42), (.02, .50), (.008, .72)], GILT, center=(x, top + cap, z), rot=(b.vary(4), 0, b.vary(6)), sides=8)
    a = 14 * s * pi / 180
    lancet(b, (x + (r + .03) * sin(a), top - 1.02, z + (r + .03) * cos(a)), .19, .66, yaw=14 * s)


def dome(b):
    """The drum over the crossing under a low dome of beaten lead gone green."""
    y0, y1, r = 3.7, 5.62, 1.50
    b.lathe([(r - .07, y0 - .5), (r - .07, y1)], CORE, center=(0, 0, CZ), sides=18)
    turns = (-38, 38, -78, 78)
    around = 2 * pi * r
    b.courses(b.circle(r, 18, (0, CZ)), y0, y1 - .22, ASHLAR, course=.33, length=.58, proud=.055, core=None, skip=lambda x, y, z: z < CZ - .9,
              holes=[((t % 360) / 360 * around - .20, 4.35, (t % 360) / 360 * around + .20, 5.25) for t in turns])
    b.courses(b.circle(r + .10, 18, (0, CZ)), y1 - .24, y1, PALE, course=.24, length=.52, proud=.04, core=None)
    for t in turns:
        lancet(b, ((r + .03) * sin(t * pi / 180), 4.38, CZ + (r + .03) * cos(t * pi / 180)), .34, .88, yaw=t)
    wide, rise = r + .30, 1.02

    def on(u, v, lift=0.0):
        a, q = 2 * pi * u, min(1.0, v) * pi / 2 * .97
        k = wide * cos(q) * (1 + .012 * sin(4 * a + 1)) + lift * cos(q)
        return Vector((k * sin(a), y1 - .02 + rise * sin(q) + lift * (.35 + sin(q)), CZ + k * cos(a)))
    b.lathe([(wide * cos(q) - .03, y1 - .04 + rise * sin(q)) for q in (0, .4, .8, 1.15, 1.45)], M.slate("#4e5852"), center=(0, 0, CZ), sides=18, crease=60)
    b._tiles(on, 2.3, lambda v: 2 * pi * wide * cos(min(1, v) * 1.5), LEAD, "slate", .58, .92, .032, .012, .05, "y")
    for i in range(10):         # rolled seams
        u = (i + .5) / 10
        b.tube([tuple(on(u + b.vary(.002), v, .05)) for v in (.0, .3, .6, .88)], [.045, .04, .038, .03], b.pick(LEAD, .16), sides=4, per=2, crease=70)
    b.ring((0, y1 - .02, CZ), wide + .02, .045, GILT, sides=24, tube=5, dirt=1.5)
    b.lathe([(.34, 0), (.36, .10), (.24, .16), (.17, .32), (.21, .38), (.10, .44), (.04, .48), (.03, .62)], b.pick(LEAD), center=(0, y1 + rise - .06, CZ), sides=10)
    with b.at((0, y1 + rise + .60, CZ), rot=(-14, 6, 4)):
        sun(b, .34)


def offerings(b):
    """What people bring, and what is left of the older colonnade along the platform's edge."""
    z = 2.36
    column(b, (-1.42, P, z), (.62, .58, .66), lean=(0, 0, 1.2))
    y = column(b, (1.42, P, z), (.62, .52), capital=False, broken=.10)
    column(b, (3.36, P, z - .05), (.66, .56, .60), capital=False, broken=.5, lean=(-1, 0, -2.0))
    column(b, (-3.34, P, z - .02), (.46,), capital=False, broken=.18)
    with b.at((-2.75, .17, 3.22), rot=(88, 0, 62)):         # the rest of that one
        drum(b, -.3, .185, .60)
    # The holy fire burns in an iron bowl on the broken column.
    with b.at((1.42, y - .06, z)):
        b.lathe([(.07, 0), (.10, .06), (.24, .20), (.27, .26), (.24, .26), (.10, .12)], IRON, sides=10)
        for i in range(4):
            a = i * 1.6
            b.log((.17 * sin(a), .20, .17 * cos(a)), (-.05 * sin(a), .36, -.05 * cos(a)), .035, "#2c241e", cut="#3b2c20", sides=5)
        b.fire((0, .26, 0), "basket")
    # A rack of candles, others stuck in their own wax along the steps.
    with b.at((-2.45, P + .03, 2.30), rot=(0, 4, 0)):
        for s in (-1, 1):
            b.beam((s * .40, 0, 0), (s * .40, .80, 0), IRON, size=(.035, .035))
            b.beam((s * .40, .02, -.16), (s * .40, .02, .16), IRON, size=(.035, .035))
        for h, zz, n in ((.46, .10, 6), (.76, -.02, 5)):
            b.box((0, h, zz), (.88, .03, .12), IRON, bevel=0)
            for i in range(n):
                if b.rng.random() > .12:
                    candle(b, (-.36 + .72 * i / (n - 1) + b.vary(.02), h + .015, zz), b.rng.uniform(.06, .24))
    for x, y, zz in ((-1.12, .14, 3.18), (-1.00, .14, 3.27), (-1.25, .14, 3.22), (1.10, .27, 2.93), (1.0, .27, 2.86), (1.22, .14, 3.2), (-1.08, .27, 2.92), (-.95, .43, 2.62),
                     (1.04, .43, 2.6), (-2.36, .10, 4.72), (-2.52, .06, 4.76), (2.42, .06, 4.74)):
        candle(b, (x, y, zz), b.rng.uniform(.08, .26))
    clay = [M.clay("#7a4f3c"), M.clay("#8a6147")]
    for x, y, zz, what in ((1.34, .13, 3.14, "#9a7a3e"), (-1.45, .12, 3.52, "#7a3a2a"), (1.60, .10, 3.66, "#a08a52"), (-3.0, P + .02, 2.42, "#8c5a34")):
        b.lathe([(.09, 0), (.17, .09), (.18, .12), (.15, .12)], b.pick(clay), center=(x, y, zz), sides=9)
        for i in range(3):
            b.ball((x + b.vary(.07), y + .12 + b.rng.random() * .03, zz + b.vary(.07)), .06, M.plain(tint(what, b.rng.uniform(.8, 1.2))), sides=5, rows=3)
    b.sack((2.05, P + .02, 2.46), .40, rot=(0, 30, 0))
    for x, y, zz, spray in ((-1.72, .10, 3.75, "poppy"), (1.72, .10, 4.02, "daisy"), (-2.25, .0, 4.66, "poppy"), (2.75, .0, 4.62, "daisy"), (1.62, .10, 3.35, "wheat"),
                            (-1.6, .12, 3.3, "wheat")):
        for _ in range(2):
            b.card(spray, (x, y + .04, zz), (b.vary(.8), .35, .8), .34, .46, "#8d8a72", face=(0, 1, .4), normal=(0, 1, .2), sway=.1)


def climb(b, x, z, r, y, heights, turns, thick=1.3):
    """Ivy wrapped round something round: a strip to each of ``turns`` (degrees from the front), up to each height."""
    for h, t in zip(heights, turns):
        a = t * pi / 180
        b.ivy((x + r * sin(a), y, z + r * cos(a)), .55 * min(1.0, r / .4 + .3), h, yaw=t, thick=thick)


def growth(b):
    climb(b, 2.08, .84, .80, P, (.7, 1.9, 1.1, 2.7, 1.5, 2.2), (34, 50, 66, 80, 100, 120), 1.1)
    climb(b, 3.36, 2.31, .20, P, (.7, 1.5, 1.2), (-40, 30, 120), 2.2)
    b.ivy((3.62, P - .3, CZ + .3), 1.1, 2.2, yaw=90, thick=.7)
    b.ivy((-3.5, -.1, 2.80), 1.3, .7, thick=1.1)
    b.ivy((2.7, -.1, 2.80), 1.2, .55, thick=.9)
    for path, n in (([(-3.95, 2.85), (-1.9, 2.90)], 9), ([(1.9, 2.90), (3.95, 2.85), (3.95, -5.1)], 16), ([(-3.95, 2.8), (-3.95, -5.1)], 12),
                    ([(-1.98, 3.3), (-1.98, 5.1), (1.98, 5.1), (1.98, 3.3)], 16)):
        b.tufts(path, n, .46)
    for x, zz in ((-2.6, 4.2), (2.6, 4.2)):
        b.tufts([(x - .5, zz + .35), (x + .5, zz + .35)], 5, .46)
        for _ in range(3):
            b.boulder((x + b.vary(.55), 0, zz + b.rng.choice((-1, 1)) * b.rng.uniform(.3, .42)), b.rng.uniform(.18, .34), faces=6, detail=0)
    for x, zz in ((-3.0, 1.9), (3.1, 1.1), (-1.0, 4.3), (.7, 4.9), (-1.7, 4.9), (3.4, -.2), (-3.3, .2)):        # weeds in the joints
        b.tuft((x, .05 if zz > 2.8 else P, zz), .30, n=2)


@model("buildings/temple.glb")
def temple():
    b = Build(41)
    platform(b)
    nave(b)
    for s in (-1, 1):
        transept(b, s)
    turret(b, -1, 3.95, 1.55)
    turret(b, 1, 3.60, 1.40)
    dome(b)
    for s, y, long in ((-1, 2.74, 1.55), (1, 2.38, 1.35)):
        b.banner((s * 2.09, y, 1.74), .68, long, RED, yaw=5 * s, trim=GOLD, blow=.05, torn=.22)
        with b.at((s * 2.09, y - .50, 1.82), rot=(-2, 5 * s, 0)):
            sun(b, .20, 8)
    menhir(b, (-2.62, 0, 4.18), 2.45, .84, .52, yaw=8, lean=3)
    menhir(b, (2.62, 0, 4.18), 1.95, .92, .56, yaw=-10, lean=-5, snapped=True)
    offerings(b)
    growth(b)
    return b
