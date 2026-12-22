"""Building sites: a pegged-out plot, then footings and first timbers (_20), then a frame inside its scaffold (_50).

Every building in the game goes up through these. Fresh-cut timber is pale and yellow, scaffold poles are round and lashed
with rope, and the soil is a real surface with trenches and spoil heaps. Props are sculpted in true metres and placed with
a scale, because the people here are taller than life beside their houses."""
from contextlib import contextmanager
from math import atan2, cos, exp, hypot, pi, sin

from mathutils import Vector

from kit import (DARK_STONE, IRON, M, OLD_TIMBER, ROPE, SHINGLE, STONE, TIMBER, Build, mix, rough, smoothstep, tint)
from roster import model

RAW = [M.wood(c) for c in ("#b0935f", "#a38451", "#bba06e", "#98794a")]
POLE = [M.wood(c) for c in ("#8b7049", "#7c6341", "#977c53", "#6d5638")]
FIELD = STONE + DARK_STONE[:3]
CUT = [M.stone(c) for c in ("#a09a89", "#958f7f", "#aaa492", "#8d8879")]
SOIL, SPOIL, WET = M.earth("#5d4a36"), M.earth("#7f6446"), M.earth("#392c20")
LIME, SAND = M.plaster("#b9b4a6"), M.earth("#957b52")
SOD = M.earth("#595c37")


@contextmanager
def fresh(b, dirt=.25):
    """Newly worked wood and stone: no silvering, no moss, hardly any mud."""
    old, b.dirt = b.dirt, dirt
    yield
    b.dirt = old


# ---- small pieces ------------------------------------------------------------------------------
def stick(b, a, c, w, t, color, *, face=(0, 1, 0), sag=0.0, joints=1):
    """A sawn board or batten from ``a`` to ``c``, ``w`` wide across ``face`` and ``t`` thick along it."""
    a, c = Vector(a), Vector(c)
    way = (c - a).normalized()
    front = Vector(face) - way * way.dot(Vector(face))
    front.normalize()
    side = front.cross(way)
    verts = []
    for i in range(joints + 1):
        p = a + (c - a) * i / joints - Vector((0, sag * sin(pi * i / joints), 0))
        verts += [p + side * (s * w / 2 * (1 + b.vary(.08))) + front * (f * t / 2 + b.vary(.004)) for s, f in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    faces = [(4 * i + k, 4 * i + (k + 1) % 4, 4 * i + 4 + (k + 1) % 4, 4 * i + 4 + k) for i in range(joints) for k in range(4)]
    b.solid(verts, faces + [(0, 1, 2, 3), tuple(range(4 * joints, 4 * joints + 4))], b.pick(color, .13), crease=30)


def pole(b, a, c, r=.045, color=None, *, bend=.02):
    """A round spar, thinner at its top end ``c``."""
    a, c = Vector(a), Vector(c)
    ln = (c - a).length
    mid = (a + c) / 2 + Vector((b.vary(bend), b.vary(bend) * .5, b.vary(bend))) * ln
    b.limb([(a, r * 1.08), (mid, r), (c, r * .82)], b.pick(color or POLE, .12), sides=6, crease=50, cap_color=M.wood("#8f744c"))


def lash(b, at, r=.075, *, yaw=0.0, tail=True, turns=2):
    """Rope wound round the crossing of two poles, with its loose end hanging."""
    x, y, z = at
    for tilt in (40, -40):
        for i in range(turns):
            step = (i - (turns - 1) / 2) * r * .62
            b.ring((x, y + step, z), r * (1 + b.vary(.05)), r * .20, b.pick(ROPE), rot=(b.vary(7), yaw, tilt + b.vary(9)), sides=7, tube=3)
    if tail:
        b.tube([(x + r * .6, y, z + r), (x + r * .9 + b.vary(.02), y - r * 1.5, z + r * 1.3), (x + r * .7, y - r * (2.6 + b.rng.random() * 2), z + r)], .013, ROPE, sides=3, per=1)


def rope(b, pts, r=.016):
    b.tube(pts, r, ROPE, sides=4, per=2)


def ladder(b, a, c, width=.40):
    """Two poles and rungs, leaning from ``a`` to ``c``."""
    a, c = Vector(a), Vector(c)
    side = (c - a).cross(Vector((0, 1, 0))).normalized() * width / 2
    for s in (-1, 1):
        pole(b, a + side * s, c + side * s * .85, .030, RAW, bend=.01)
    n = max(3, round((c - a).length / .27))
    for i in range(n):
        p = a + (c - a) * (i + .7) / (n + .2)
        stick(b, p - side * 1.18, p + side * 1.18 + Vector((0, b.vary(.03), 0)), .045, .035, RAW)


def rubble(b, spots, colors=FIELD, *, dressed=False):
    """Stones in one go: [((x, y, z) of the underside, (sx, sy, sz), yaw), ...]. dressed: squared by a mason, not as found."""
    rings, jitter, tilt = (((0, .95), (.85, 1.0), (1, .88)), .045, .02) if dressed else (((0, .84), (.55, 1.0), (1, .66)), .17, .22)
    verts, faces, tones = [], [], []
    for (x, y, z), (sx, sy, sz), yaw in spots:
        k, c, s, tx, tz = len(verts), cos(yaw), sin(yaw), b.vary(tilt), b.vary(tilt)
        for h, g in rings:
            for u, v in ((-1, 1), (1, 1), (1, -1), (-1, -1)):
                px, pz = u * sx / 2 * g * (1 + b.vary(jitter)), v * sz / 2 * g * (1 + b.vary(jitter))
                verts.append((x + px * c + pz * s, y + sy * h * (1 + b.vary(jitter * .5)) + px * tx + pz * tz, z - px * s + pz * c))
        faces += [(k + 4 * r + j, k + 4 * r + (j + 1) % 4, k + 4 * r + 4 + (j + 1) % 4, k + 4 * r + 4 + j) for r in (0, 1) for j in range(4)]
        faces += [(k, k + 1, k + 2, k + 3), (k + 8, k + 9, k + 10, k + 11)]
        tones += [b.rng.randrange(8)] * 10
    b.solid(verts, faces, [b.pick(colors, .14) for _ in range(8)], face_colors=tones, crease=26)


# ---- the ground ----------------------------------------------------------------------------------
def earth(b, w, d, *, trench=(), half=.16, humps=(), step=.15, bank=.19):
    """Stripped and trampled soil, dug and heaped. trench: open ditches [[(x, z), ...], ...], each with its banks.

    humps: spoil heaps [(x, z, radius, height)]. The rim runs well under the turf because the land is never level."""
    seed = b.rng.random() * 40
    legs = [(Vector((*p, 0)), Vector((*q, 0))) for path in trench for p, q in zip(path, path[1:])]

    def ditch(x, z):
        p = Vector((x, z, 0))
        return min(((p - (s + (e - s) * min(1, max(0, (p - s).dot(e - s) / (e - s).length_squared)))).length for s, e in legs), default=9.0)

    def look(x, z):
        """Height, how freshly dug (0..1) and how wet (0..1)."""
        rim = min(w / 2 - abs(x), d / 2 - abs(z)) + .10 * rough((x, z, seed), .5) + .05 * rough((x, z, seed + 3), .2)
        t = ditch(x, z) + .03 * rough((x, z, seed + 5), .25)
        y = .09 * smoothstep(.0, .22, rim) + .030 * rough((x, z, seed + 7), .32) + .014 * rough((x, z, seed + 8), .13)
        dug = 0.0
        for hx, hz, r, h in humps:
            up = max(0.0, 1 - hypot(x - hx, z - hz) / r * (1 + .22 * rough((x, z, seed + 11), .4)))
            y += h * up ** .85 * (1 + .25 * rough((x, z, seed + 13), .2))
            dug = max(dug, min(1, up * 2.5))
        side = exp(-((t - half - .11) / .11) ** 2) * (.75 + .6 * rough((x, z, seed + 17), .5)) * smoothstep(.03, .26, rim)
        y += bank * side
        deep = smoothstep(half + .05, half - .05, t)
        y += (.012 - y) * deep
        if rim < 0:
            y = -.40 * smoothstep(0, -.07, rim) + y * smoothstep(-.07, 0, rim)
        return y, max(dug, min(1, side * 1.2)) * (1 - deep), deep
    nx, nz = max(3, round((w + .1) / step)), max(3, round((d + .1) / step))
    verts, info = [], {}
    for j in range(nz + 1):
        for i in range(nx + 1):
            inner = 0 < i < nx and 0 < j < nz
            x = (i / nx - .5) * (w + .1) + (b.vary(step * .22) if inner else 0)
            z = (j / nz - .5) * (d + .1) + (b.vary(step * .22) if inner else 0)
            y, dug, wet = look(x, z)
            verts.append((x, y if inner else -.40, z))      # its edge is always buried: the game draws it further down on a slope
            info[round(x, 3), round(z, 3)] = dug, wet
    cells = [(j * (nx + 1) + i, j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i) for j in range(nz) for i in range(nx)]
    faces = [f for f in cells if max(verts[k][1] for k in f) > -.25]
    # One point far below closes the shell, whatever shape the rim has.
    seen = {}
    for f in faces:
        for e in zip(f, f[1:] + f[:1]):
            seen[tuple(sorted(e))] = seen.get(tuple(sorted(e)), 0) + 1
    faces += [(*e, len(verts)) for e, n in seen.items() if n == 1]

    def soil(p, c):
        dug, wet = info.get((round(p[0], 3), round(p[2], 3)), (0, 0))
        dug = min(1, max(0, dug + .30 * rough(p, .35, seed + 2)))
        return mix(mix(tint(c, 1 + .16 * rough(p, .6, seed)), SPOIL, dug), WET, wet * .85)
    b.solid([*verts, (0, -.6, 0)], faces, SOIL, paint=soil, crease=70, dirt=.4, ao=.7)


def puddle(b, x, z, rx, rz, y=.10):
    """Standing water in the mud: it mirrors the sky."""
    seed = b.rng.random() * 9
    ring = [(x + rx * cos(a) * (1 + .22 * sin(3 * a + seed)), z + rz * sin(a) * (1 + .22 * sin(2 * a + seed))) for a in (2 * pi * k / 11 for k in range(11))]
    b.solid([(p, y, q) for p, q in ring] + [(x, y - .09, z)], [tuple(range(11))] + [(k, (k + 1) % 11, 11) for k in range(11)], M.metal("#85877f"), dirt=0, ao=.5)


def sods(b, at, rows=4, *, yaw=0.0):
    """Turf cut from the plot, stacked grass side up."""
    with b.at(at, rot=(0, yaw, 0)):
        for r in range(rows):
            for i in range(2 if r < rows - 1 else 1):
                x, z = (i - .5) * .44 + b.vary(.04), b.vary(.05)
                spin = (b.vary(4), b.vary(12), b.vary(4))
                b.box((x, .05 + r * .10, z), (.42, .065, .40), M.earth("#4a3827"), bevel=0, rot=spin)
                b.box((x, .09 + r * .10, z), (.44, .030, .42), b.pick(SOD, .15), bevel=0, rot=spin, cuts=int(r > rows - 3), dent=(.03, .2))
        for _ in range(7):
            b.tuft((b.vary(.38), rows * .10 - .10, b.vary(.2)), .20, "#66733a", n=2)


def stakes(b, corners, h=.62):
    """Pegs at the corners with a mason's line round them."""
    tops = []
    for x, z in corners:
        lean = (b.vary(.06), b.vary(.06))
        with fresh(b):
            b.beam((x, -.25, z), (x + lean[0], h * b.rng.uniform(.92, 1.1), z + lean[1]), RAW, size=(.085, .085), taper=.85)
        tops.append((x + lean[0] * .8, h * .80, z + lean[1] * .8))
        b.ring(tops[-1], .058, .014, ROPE, sides=6, tube=3, height=.05)
    for p, q in zip(tops, tops[1:] + tops[:1]):
        b.tube([p, ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2 - .05, (p[2] + q[2]) / 2), q], .012, M.cloth("#b5a27c"), sides=3, per=2)


# ---- what the carts brought ------------------------------------------------------------------------
def cairn(b, at, r=.5, h=.34, n=16, colors=FIELD, size=.24):
    """A tipped heap of field stones."""
    spots = []
    for i in range(n):
        q = (i / n) ** .6 if i else 0
        a, s = i * 2.4 + b.vary(.4), size * b.rng.uniform(.6, 1.3)
        spots.append(((at[0] + sin(a) * r * q, at[1] + max(-.03, h * (1 - q) * .75 - .02), at[2] + cos(a) * r * q), (s * b.rng.uniform(1.0, 1.5), s * .72, s), b.rng.random() * 6))
    rubble(b, spots, colors)


def ashlar(b, at, nx=3, ny=2, nz=2, size=(.42, .24, .30), *, yaw=0.0):
    """Dressed blocks stacked on two bearers, the top course already half used."""
    sx, sy, sz = size
    with b.at(at, rot=(0, yaw, 0)), fresh(b, .5):
        for s in (-1, 1):
            stick(b, (s * nx * sx * .32, .04, -nz * sz / 2 - .06), (s * nx * sx * .32, .04, nz * sz / 2 + .06), .10, .08, TIMBER)
        rubble(b, [(((i - (nx - 1) / 2) * (sx + .02) + b.vary(.02), .08 + j * (sy + .005), (k - (nz - 1) / 2) * (sz + .02) + b.vary(.02)), (sx, sy, sz), b.vary(.06))
                   for j in range(ny) for i in range(nx) for k in range(nz) if j < ny - 1 or b.rng.random() < .55], CUT, dressed=True)


def timbers(b, at, length=1.8, rows=(3, 2), size=.15, *, yaw=0.0, color=None):
    """Hewn beams on bearers, waiting for the carpenters."""
    with b.at(at, rot=(0, yaw, 0)), fresh(b, .35):
        for s in (-1, 1):
            stick(b, (s * length * .32, .04, -rows[0] * size * .62), (s * length * .32, .04, rows[0] * size * .62), .09, .08, OLD_TIMBER)
        for r, n in enumerate(rows):
            for i in range(n):
                z, y, x = (i - (n - 1) / 2) * size * 1.12, .09 + size * (r + .5), b.vary(.12)
                b.beam((x - length / 2, y, z), (x + length / 2 * b.rng.uniform(.85, 1.05), y + b.vary(.01), z + b.vary(.03)), color or RAW, size=(size, size * .95), bow=.01)


def shingles(b, at, layers=9, *, yaw=0.0):
    """Split shingles stacked crosswise to dry."""
    with b.at(at, rot=(0, yaw, 0)), fresh(b, .5):
        for r in range(layers):
            for s in (-1, 1):
                p, q = ((s * .13, -.22), (s * .13, .22)) if r % 2 else ((-.22, s * .13), (.22, s * .13))
                stick(b, (p[0] + b.vary(.02), .03 + r * .045, p[1] + b.vary(.02)), (q[0] + b.vary(.02), .03 + r * .045, q[1]), .22, .038, RAW + SHINGLE[:2])


def heap(b, at, r, h, color):
    """Sand, lime: anything tipped out of a barrow."""
    with b.at(at, rot=(0, b.rng.random() * 360, 0)):
        b.body([(-.12, r * 1.15, r * 1.05), (h * .30, r * .80, r * .72), (h * .75, r * .36, r * .34), (h, r * .08, r * .08)], color, sides=10, dent=(.05, .25), crease=70)


# ---- workshop ------------------------------------------------------------------------------------
def shavings(b, x, z, r, n=22, y=.10):
    """Chips and curls under the saw: pale flecks on the mud."""
    for _ in range(n):
        a, q = b.rng.random() * 6.3, r * b.rng.random() ** .6
        s = b.rng.uniform(.05, .12)
        p = Vector((x + sin(a) * q, y + .01, z + cos(a) * q))
        way = Vector((b.vary(1), 0, b.vary(1))).normalized() * s
        stick(b, p, p + way + Vector((0, b.rng.random() * .03, 0)), .05, .012, RAW)
    for _ in range(n // 3):
        a, q = b.rng.random() * 6.3, r * b.rng.random() ** .6
        b.card("hay", (x + sin(a) * q, y + .02, z + cos(a) * q), (b.vary(1), .12, b.vary(1)), .20, .18, "#a3967c", face=(0, 1, 0), normal=(0, 1, 0), sway=0, reach=0)


def trestle(b, at, yaw=0.0, *, k=1.0, saw=True):
    """Two sawhorses with a board half cut through and the saw left in it."""
    with b.at(at, rot=(0, yaw, 0), scale=k), fresh(b, .4):
        for x in (-.42, .40):
            b.beam((x, .60, -.34), (x + b.vary(.03), .60, .34), OLD_TIMBER, size=(.09, .09))
            for z in (-.26, .26):
                for s in (-1, 1):
                    stick(b, (x + s * .20, -.12, z * 1.15), (x + s * .02, .60, z), .07, .05, OLD_TIMBER, face=(0, 0, 1))
        with fresh(b, .1):
            stick(b, (-.95, .68, -.08), (.12, .67, -.02), .24, .06, RAW)
            stick(b, (.13, .67, -.02), (.92, .60, .06), .24, .06, RAW)          # sawn nearly through: it droops
            stick(b, (-.80, .68, .20), (.80, .68, .16), .14, .05, RAW)
        if saw:
            b.plate([(-.40, 0), (.36, .02), (.36, .13), (-.40, .09)], .012, M.metal("#8b8d8a"), at=(.125, .60, .02), rot=(-14, 88, 0), bevel=0)
            b.box((.125, .80, .42), (.05, .16, .06), TIMBER, rot=(-14, 0, 0), bevel=.01)


def trough(b, at, yaw=0.0, *, k=1.0):
    """Mortar half mixed in a plank trough, with the hoe standing in it."""
    with b.at(at, rot=(0, yaw, 0), scale=k):
        b.box((0, .06, 0), (1.0, .10, .56), TIMBER[0], bevel=0)
        b.box((-.05, .15, 0), (.90, .12, .48), M.plaster("#a39d8f"), bevel=0, cuts=2, dent=(.05, .22))
        for s in (-1, 1):
            stick(b, (-.56, .16, s * .29), (.56, .16, s * .29), .28, .05, OLD_TIMBER, face=(0, 0, 1))
            stick(b, (s * .52, .16, -.30), (s * .52, .16, .30), .26, .05, OLD_TIMBER, face=(1, 0, 0))
        pole(b, (.10, .18, .04), (.62, 1.05, -.22), .020, RAW)
        b.box((.08, .19, .05), (.20, .02, .16), IRON, rot=(20, -25, 30), bevel=0)


def bucket(b, at, k=1.0, fill=None):
    with b.at(at, rot=(b.vary(5), b.rng.random() * 90, b.vary(5)), scale=k):
        b.lathe([(.12, 0), (.155, .27)], b.pick(OLD_TIMBER), sides=9, crease=20, cap_color=fill or M.plaster("#9a9486"))
        b.ring((0, .20, 0), .150, .010, IRON, sides=9, tube=3, height=.03)
        b.ring((0, .27, 0), .145, .010, ROPE, rot=(68, 0, 0), sides=8, tube=3)


def mallet(b, at, yaw=0.0, k=1.0):
    with b.at(at, rot=(0, yaw, 0), scale=k), fresh(b):
        b.box((0, .05, 0), (.10, .10, .17), OLD_TIMBER[1], bevel=.015)
        stick(b, (.04, .05, 0), (.36, .04, 0), .035, .035, RAW)


def shovel(b, foot, top):
    """A spade left standing in the spoil."""
    a, c = Vector(foot) - Vector((0, .12, 0)), Vector(top)
    way = (c - a).normalized()
    pole(b, a + way * .22, c, .020, RAW)
    stick(b, c - Vector((.09, 0, 0)), c + Vector((.09, 0, 0)), .04, .035, POLE)
    stick(b, a - way * .08, a + way * .26, .21, .022, M.metal("#6d6c68"), face=(.2, 0, 1))


def axe_block(b, at, k=1.0):
    """A chopping block with the axe left in it."""
    with b.at(at, rot=(0, b.rng.random() * 360, 0), scale=k):
        b.log((0, -.1, 0), (0, .38, 0), .19, sides=8, cut="#86694a")
        pole(b, (.03, .42, .02), (.62, .72, .10), .022, RAW)
        b.plate([(-.05, -.12), (.05, -.10), (.04, .06), (-.03, .06)], .04, M.metal("#7a7b78"), at=(.04, .44, .02), rot=(0, 8, 12), bevel=.008)


def hoist(b, h=2.2, *, spread=.62, load="stone", k=1.0):
    """Three poles lashed at the head, a pulley, and something heavy on the rope."""
    top = Vector((0, h, 0))
    for a in (.5, 2.6, 4.7):
        foot = Vector((sin(a) * spread, -.2, cos(a) * spread))
        pole(b, foot, top + (top - foot).normalized() * .22 + Vector((b.vary(.04), 0, b.vary(.04))), .050 * k)
    lash(b, (0, h - .05, 0), .115 * k, turns=3)
    b.lathe([(.085 * k, -.03), (.06 * k, 0), (.085 * k, .03)], TIMBER[1], center=(0, h - .36, 0), rot=(90, 40, 0), sides=9)
    rope(b, [(0, h - .10, 0), (0, h - .30, 0)])
    hang = h * .36
    rope(b, [(.05, h - .36, .04), (.03, h * .6, .02), (0, hang + .30, 0)])
    rope(b, [(-.06, h - .36, -.04), (-.26, h * .5, .12), (sin(.5) * spread * .75, h * .22, cos(.5) * spread * .75)])
    if load == "stone":
        with fresh(b, .5):
            rubble(b, [((0, hang - .12, 0), (.40, .26, .30), .4)], CUT, dressed=True)
        for s in (-1, 1):
            rope(b, [(0, hang + .30, 0), (s * .18, hang + .13, s * .07), (s * .15, hang - .13, s * .06)], .013)
    else:
        with fresh(b):
            b.beam((-.62, hang - .02, .1), (.60, hang + .16, -.1), RAW, size=(.14, .14))
        for s in (-1, 1):
            rope(b, [(0, hang + .34, 0), (s * .24, hang + .10 + s * .03, -s * .04)], .013)


# ---- walls and frames ----------------------------------------------------------------------------
def scaffold(b, length, out, lifts, top, *, n=3, walk=.40, k=1.0, brace=True):
    """Standards, ledgers and putlogs along a wall that faces +Z on z = 0, with planks to stand on.

    lifts: heights of the walks. walk: how deep they are."""
    xs = [(-.5 + i / (n - 1)) * length for i in range(n)]
    r = .045 * k
    for x in xs:
        pole(b, (x, -.25, out + b.vary(.02)), (x + b.vary(.08), top + b.vary(.18), out + b.vary(.05)), r)
    for y in lifts:
        dip = b.vary(.03)
        pole(b, (-length / 2 - .22, y - dip, out + r * 1.8), (length / 2 + .24, y + dip, out + r * 1.8), r * .92)
        for x in xs:
            lash(b, (x, y, out + r * .9), r * 1.95, tail=b.rng.random() < .7)
        m = n + 1
        for i in range(m):
            x = (-.5 + (i + .5) / m) * length + b.vary(.06)
            pole(b, (x, y + r * 1.7, -.10), (x + b.vary(.05), y + r * 1.8, out + .16 + b.rng.random() * .12), r * .8)
        with fresh(b, .6):
            boards = max(2, round(walk / .17))
            for i in range(boards):
                z = out - .04 - (i + .5) * walk / boards
                x0, x1 = -length / 2 - .16 + b.vary(.12), length / 2 + .16 + b.vary(.12)
                cut = b.vary(length * .2)
                for p, q, up in ((x0, cut + .10, 0), (cut - .10, x1, .035)):        # short boards lapped in the middle
                    stick(b, (p, y + r * 2.6 + up, z + b.vary(.02)), (q, y + r * 2.6, z + b.vary(.02)), walk / boards * .90, .035, RAW + OLD_TIMBER[:1], sag=.015, joints=2)
    if brace:
        pole(b, (xs[0] - .05, .05, out - r * 1.6), (xs[1] + .10, max(lifts) + .30, out - r * 1.6), r * .85)


def wattle(b, w, h):
    """Woven rods between two posts, on z = 0 from y = 0, waiting for daub."""
    n = max(3, round(w / .19))
    xs = [(-.5 + i / n) * w for i in range(n + 1)]
    for x in xs[1:-1]:
        stick(b, (x, 0, 0), (x + b.vary(.02), h + b.rng.uniform(.02, .20), 0), .045, .035, POLE, face=(0, 0, 1))
    r = 0
    y = .035
    while y < h:
        rod, end = b.pick([M.bark("#75603f"), M.bark("#867049"), M.bark("#6a5539")], .15), n if y < h - .10 or b.rng.random() < .5 else b.rng.randrange(2, n + 1)
        b.limb([((x, y + b.vary(.010), (.030 if (i + r) % 2 else -.030)), .023) for i, x in enumerate(xs[:end + 1])], rod, sides=3, crease=70)
        y += .056
        r += 1


def footing(b, w, d, cz, h, *, ruin=None, y0=-.14):
    """Field stones laid in the trench. ruin(s): height reached at distance s round from the front left corner."""
    b.courses(b.rect(w, d, (0, cz)), y0, h, FIELD, course=.19, length=.36, proud=.055, ruin=ruin or (lambda s: h + .1))
    with b.at((0, y0 + .10, cz - d / 2 + .24)):
        b.stonework(w - .3, h - y0 - .14, FIELD, course=.19, length=.40, core=None, ruin=ruin and (lambda s: ruin(w + d + w - s) - y0 - .10))


def box_frame(b, xs, front, back, foot, eave, top, *, t=.16, commons=(), jib=.20):
    """A carpenter's box frame, gables to the sides. xs: where its cross frames stand.

    commons: x of the ordinary rafters already up, as (x, front?, back?). jib: how far the ridge sticks out on the right."""
    mid, k = (front + back) / 2, t / .16
    w0, w1 = xs[0], xs[-1]
    for z in (front, back):
        b.beam((w0 - .10 * k, foot + .07 * k, z), (w1 + .10 * k, foot + .07 * k + b.vary(.015), z), RAW, size=(.15 * k, t * 1.15))
        b.beam((w0 - .16 * k, eave, z), (w1 + .18 * k, eave + b.vary(.02), z), RAW, size=(.15 * k, t))
        for x in xs:
            b.beam((x, foot + .10 * k, z), (x + b.vary(.025), eave, z), RAW, size=(t, t))
        for x, s in ((w0, 1), (w1, -1)):
            b.beam((x + s * .05, eave - .52 * k, z), (x + s * .50 * k, eave - .04, z), RAW, size=(.10 * k, .09 * k), bow=.05)
    for x in xs:
        b.beam((x, eave + .10 * k, front + .14 * k), (x, eave + .10 * k + b.vary(.015), back - .14 * k), RAW, size=(.15 * k, .14 * k), face=(0, 1, 0))
        b.beam((x, eave + .15 * k, mid), (x, top - .10 * k, mid), RAW, size=(.12 * k, .12 * k))
        for z in (front, back):
            rafter(b, x, z, mid, eave, top, .13 * k)
    for x in (w0, w1):
        b.beam((x, foot + .07 * k, front), (x, foot + .07 * k, back), RAW, size=(.15 * k, t))
        b.beam((x, foot + .10 * k, mid), (x + b.vary(.02), eave + .05, mid), RAW, size=(.12 * k, .12 * k))
        for s in (-1, 1):
            b.beam((x, foot + .18 * k, mid + s * (front - mid) * .92), (x, eave - .10 * k, mid + s * .14 * k), RAW, size=(.10 * k, .09 * k), face=(1, 0, 0), bow=.04)
    b.beam((w0 - .22 * k, top - .08 * k, mid), (w1 + jib, top - .08 * k + b.vary(.02), mid), RAW, size=(.09 * k, .15 * k), bow=.01)
    for x, near, far in commons:
        for z, up in ((front, near), (back, far)):
            if up:
                rafter(b, x, z, mid, eave, top, .085 * k)


def floor(b, x0, x1, front, back, y, color=None, *, board=.21, missing=0.0):
    """Floor boards laid front to back on the joists, some still to come."""
    n = round((x1 - x0) / board)
    for i in range(n):
        if b.rng.random() >= missing:
            x = x0 + (i + .5) * (x1 - x0) / n
            stick(b, (x + b.vary(.012), y + b.vary(.006), front + b.vary(.07)), (x + b.vary(.02), y + b.vary(.006), back + b.vary(.07)), (x1 - x0) / n * .94, .035, color or RAW, joints=2, sag=b.vary(.008))


def tiled(b, x0, x1, t0, t1, z, mid, eave, top, *, lift=.115):
    """A stretch of roof already shingled, from t0 to t1 of the way up the rafters."""
    s = 1 if z > mid else -1

    def on(x, t):
        return x, eave + .10 + (top - eave - .10) * t + lift, z + (mid - z) * t + s * .04
    b.slope(on(x0, t0), on(x1, t0), on(x1, t1), on(x0, t1), RAW[:2] + [M.wood("#8d7452"), M.wood("#7f6748"), M.wood("#99805a")], sag=.01, bed=False, missing=.0)


def rafter(b, x, z, mid, eave, top, t):
    s = 1 if z > mid else -1
    drop = (top - eave) / abs(z - mid) * .22
    b.beam((x + b.vary(.02), eave + .10 - drop, z + s * .22), (x + b.vary(.02), top, mid - s * .03), RAW, size=(t, t), face=(0, 1, 0), bow=.012)


def battens(b, x0, x1, z, mid, eave, top, rows, *, lift=.09):
    """Laths across the rafters for the tiles to hang on; the last ones are still short."""
    s = 1 if z > mid else -1
    for i in range(rows):
        t = -.12 + i * .125
        y, q = eave + .10 + (top - eave - .10) * t + lift, z + (mid - z) * t + s * .02
        stick(b, (x0 + b.vary(.10), y, q), (x1 - (b.rng.random() * .5 if i > rows - 3 else 0) + b.vary(.10), y + b.vary(.015), q), .055, .028, RAW, face=(0, 1, s * .8))


# ---- hall: smithy, guard house, market, guilds ------------------------------------------------------
HALL_X, HALL_F, HALL_B = (-1.45, 0.0, 1.45), .98, -1.42


@model("buildings/worksite_hall_20.glb")
def hall_20():
    b = Build(41, .65)
    w, d, cz = 3.10, 2.60, (HALL_F + HALL_B) / 2
    f, k, x = HALL_F + .10, HALL_B - .10, w / 2
    # The left half has its footings; right and back are still ditch.
    earth(b, 4.05, 3.55, trench=[[(.55, f), (x, f), (x, k), (-.6, k)]], humps=[(1.05, -.25, .72, .42), (-1.72, -1.45, .42, .26)], step=.135)
    footing(b, w, d, cz, .44, ruin=lambda s: .44 if s < 1.3 else .24 if s < 1.9 else .44 if s > w + d + w - .4 else .22 if s > w + d + 2.3 else -9)
    with fresh(b):
        b.beam((-x - .02, .50, f - .12), (-x - .02, .52, k + .08), RAW, size=(.16, .17))
        b.beam((-x - .10, .50, f - .10), (.02, .50, f - .10), RAW, size=(.16, .17))
        b.beam((-x, .55, f - .12), (-x + .03, 1.42, f - .12), RAW, size=(.16, .16))        # the first posts, held by props
        b.beam((-x, .55, k + .12), (-x - .04, 1.38, k + .12), RAW, size=(.16, .16))
        stick(b, (-x + .80, .56, f - .10), (-x + .04, 1.18, f - .10), .09, .05, RAW, face=(0, 0, 1))
        stick(b, (-x + .02, .56, k + .85), (-x, 1.18, k + .16), .09, .05, RAW, face=(1, 0, 0))
    stakes(b, [(-1.92, 1.66), (1.92, 1.64), (1.94, -1.68), (-1.93, -1.66)], .52)
    trestle(b, (-.46, .08, .22), 7, k=1.05)
    shavings(b, -.50, .22, .62, 20)
    cairn(b, (1.45, .06, 1.42), .40, .30, 13)
    trough(b, (.42, .08, 1.50), 8, k=.72)
    heap(b, (-.30, .06, 1.48), .26, .22, LIME)
    bucket(b, (-.82, .10, 1.52), 1.0)
    timbers(b, (-.10, .06, -1.02), 1.5, (3, 2), .13, yaw=4)
    rubble(b, [((x, .02 + b.vary(.01), .12 - i * .33), (.26, .17, .30), b.vary(.2)) for i in range(3)], FIELD)      # first stones in the ditch
    axe_block(b, (1.02, .08, -1.02), .9)
    shovel(b, (1.02, .30, -.16), (1.18, 1.16, .02))
    puddle(b, -1.05, -.45, .22, .15)
    for z in (.62, .80):
        stick(b, (.42, .15, z), (1.95, .28, z + .04), .16, .04, OLD_TIMBER, joints=2, sag=-.03)      # the barrow walk
    b.tufts([(-2.0, 1.75), (2.0, 1.75), (2.0, -1.75), (-2.0, -1.75), (-2.0, 1.75)], 26, .22)
    return b


@model("buildings/worksite_hall_50.glb")
def hall_50():
    b = Build(42, .65)
    front, back, mid = HALL_F, HALL_B, (HALL_F + HALL_B) / 2
    foot, eave, top = .40, 1.86, 3.02
    earth(b, 4.05, 3.55, humps=[(-1.70, -1.45, .40, .20)], step=.24)
    footing(b, 3.14, 2.62, mid, foot)
    b.box((0, .06, mid), (2.7, .30, 2.2), SOIL, bevel=0, cuts=5, dent=(.05, .4))
    with fresh(b):
        box_frame(b, HALL_X, front, back, foot, eave, top, commons=[(-1.08, 1, 1), (-.72, 1, 1), (-.36, 1, 1), (.36, 1, 1), (.72, 0, 1), (1.08, 0, 1)], jib=.62)
        battens(b, -1.62, .42, front, mid, eave, top, 7)
        for z in (front - .01, back + .01):         # girding beams carry the upper floor
            b.beam((-1.45, 1.16, z), (1.45, 1.17, z), RAW, size=(.13, .13))
        for x in (-1.12, -.75, -.37, .37, .75, 1.12):
            b.beam((x, 1.24, front + .10), (x, 1.24, back - .02), RAW, size=(.09, .11), face=(0, 1, 0))
        floor(b, -1.36, -.30, mid + .1, back + .10, 1.33)
        floor(b, -1.36, .66, front - .08, back + .10, .47, missing=.12)
        tiled(b, -1.68, .16, -.20, .14, front, mid, eave, top)
        tiled(b, -1.68, -.62, .12, .38, front, mid, eave, top)
    # Walls: daub going on at the left, woven rods beside it, the right bay hardly begun.
    with b.at((-.73, foot + .14, front - .02)):
        b.plaster(1.28, .64, M.plaster("#93805f"), fallen=.22, lath=False, thick=.09)
    with b.at((-.73, 1.22, front - .03)):
        wattle(b, 1.28, .56)
    with b.at((.72, foot + .14, front - .03)):
        wattle(b, 1.28, .36)
    for z0, h in ((mid + .60, .60), (mid - .60, .42)):
        with b.at((HALL_X[2], foot + .14, z0), rot=(0, 90, 0)):
            wattle(b, 1.04, h)
    with b.at((.72, foot + .14, back + .02)):
        wattle(b, 1.28, .60)
    with b.at((.66, 0, front + .10)):
        scaffold(b, 2.10, .52, (1.14,), 2.35, n=3)
    ladder(b, (-.72, .02, front + .86), (-.40, 1.52, front + .58), .36)
    bucket(b, (.45, 1.26, front + .42), .9)
    mallet(b, (1.05, 1.27, front + .38), 40)
    # A pulley on the ridge brings up the shingles.
    px = HALL_X[2] + .52
    b.lathe([(.085, -.03), (.055, 0), (.085, .03)], TIMBER[1], center=(px, top - .30, mid), rot=(90, 0, 0), sides=9)
    lash(b, (px, top - .10, mid), .10, yaw=90, tail=False)
    rope(b, [(px + .07, top - .30, mid), (px + .06, 1.9, mid + .02), (px, 1.28, mid)])
    rope(b, [(px - .07, top - .30, mid), (px - .02, 1.5, mid + .25), (px - .04, .20, mid + .50)])
    shingles(b, (px, .92, mid), 7, yaw=8)
    for s in (-1, 1):
        rope(b, [(px, 1.62, mid), (px + s * .20, 1.27, mid + s * .06), (px + s * .20, .93, mid + s * .06)], .013)
    shingles(b, (1.80, .06, -.95), 10, yaw=8)
    shingles(b, (1.78, .06, .34), 6, yaw=-14)
    trestle(b, (-1.24, .08, 1.45), -6, k=.80)
    shavings(b, -1.2, 1.42, .50)
    cairn(b, (-1.85, .02, -.3), .22, .22, 8, size=.20)
    b.tufts([(-2.0, 1.75), (2.0, 1.75), (2.0, -1.75), (-2.0, -1.75), (-2.0, 1.75)], 22, .22)
    return b


# ---- long house: inn and farm, on crucks -------------------------------------------------------------
LONG_F, LONG_B, LONG_M = 1.08, -1.42, -.17


def cruck(b, x, half, foot, top, eave, *, spurs=True, grain="y"):
    """A pair of curved blades cut from one bent oak, tied like a letter A, in the plane x."""
    for s in (-1, 1):
        pts = []
        for i in range(7):
            t = i / 6
            pts.append(((x + b.vary(.012), foot + (top - foot) * t ** .90, s * (half * (1 - t ** 1.75) + .05)), (.085, .115 - .02 * t)))
        b.limb(pts, b.pick(RAW), sides=8, square=4, crease=50, grain=grain, front=(0, .3, s))
    tie = half + .22 if spurs else half * .85
    b.beam((x + .10, eave, -tie), (x + .10, eave + b.vary(.02), tie), RAW, size=(.13, .10), face=(1, 0, 0))
    b.beam((x + .10, foot + (top - foot) * .74, -half * .62), (x + .10, foot + (top - foot) * .74, half * .62), RAW, size=(.11, .08), face=(1, 0, 0))


def sheaf(b, at, ln=.72, r=.13, *, rot=(0, 0, 0)):
    """A tied bundle of reed for the roof."""
    with b.at(at, rot), fresh(b, .4):
        c = b.pick([M.straw("#a18c5c"), M.straw("#93804f"), M.straw("#ac9868")])
        b.limb([((-ln / 2, 0, 0), r * 1.1), ((-ln * .15, 0, 0), r * .86), ((ln * .15, .01, 0), r * .86), ((ln / 2, 0, 0), r * 1.2)], c, sides=8, dent=(.02, .12), crease=70, grain="x")
        b.ring((-.02, 0, 0), r * .90, .012, ROPE, rot=(0, 0, 90), sides=8, tube=3, height=.04)
        for s in (-1, 1):
            b.card("hay", (s * ln * .42, 0, 0), (s, .1, 0), .30, .24, mix(c, "#8a8371", .55), face=(0, 1, 0), normal=(0, 1, .2), sway=.05, reach=0)


def sheaves(b, at, n=5, *, yaw=0.0, ln=.72):
    with b.at(at, rot=(0, yaw, 0)):
        for i in range(n):
            row = 0 if i < (n + 1) // 2 else 1
            j = i - row * ((n + 1) // 2)
            sheaf(b, (b.vary(.05), .13 + row * .20, (j - ((n + 1) // 2 - 1 - row) / 2) * .27), ln, rot=(0, b.vary(5), b.vary(3)))


@model("buildings/worksite_long_20.glb")
def long_20():
    b = Build(51, .65)
    w, d, x, f, k = 5.10, 2.70, 2.55, LONG_F + .10, LONG_B - .10
    earth(b, 6.05, 3.55, trench=[[(.9, f), (x, f), (x, k), (1.2, k)]], humps=[(2.05, -.15, .55, .42), (-2.75, -1.35, .36, .22), (1.3, .35, .4, .14)], step=.155)
    footing(b, w, d, LONG_M, .40, ruin=lambda s: .40 if s < 2.6 else .20 if s < 3.4 else .40 if s > w + d + 1.7 else .20 if s > w + d + 1.2 else -9)
    with fresh(b):
        b.beam((-x - .10, .46, k + .10), (1.10, .46, k + .10), RAW, size=(.15, .17))
        b.beam((-x, .46, k), (-x, .47, f - .06), RAW, size=(.15, .17))
        b.beam((-x, .52, k + .10), (-x - .03, 1.36, k + .10), RAW, size=(.15, .15))
        b.beam((-.72, .52, k + .10), (-.70, 1.33, k + .10), RAW, size=(.15, .15))
        for px in (-x + .75, -1.35):
            stick(b, (px, .52, k + .12), (px + (-.70 if px < -1.5 else .60), 1.12, k + .12), .09, .05, RAW, face=(0, 0, 1))
        # The first pair of crucks, pinned together flat on bearers, waits to be reared.
        for px in (-1.9, -.45):
            b.beam((px, .22, -.95), (px, .22, .72), OLD_TIMBER, size=(.12, .12))
        with b.at((-2.35, .34, -.14), rot=(0, 0, -90)):
            cruck(b, 0, .86, .05, 2.45, 1.25, spurs=False, grain="x")
    trestle(b, (1.05, .08, .28), 5, k=.95, saw=False)
    shavings(b, 1.0, .25, .55, 16)
    shavings(b, -1.2, .1, .8, 14, .14)
    stakes(b, [(-2.90, 1.66), (2.90, 1.64), (2.92, -1.68), (-2.92, -1.66)], .52)
    cairn(b, (2.35, .06, 1.44), .42, .32, 13)
    cairn(b, (-2.50, .06, 1.44), .30, .22, 8)
    trough(b, (.55, .08, 1.48), -5, k=.75)
    heap(b, (1.42, .06, 1.46), .34, .26, SAND)
    bucket(b, (-.10, .10, 1.46), 1.0)
    timbers(b, (-1.35, .06, 1.50), 1.5, (2, 1), .13, yaw=-3)
    shovel(b, (2.00, .30, -.05), (2.18, 1.12, .12))
    for z in (-1.02, -.84):
        stick(b, (1.35, .14, z), (2.92, .28, z + .05), .16, .04, OLD_TIMBER, joints=2, sag=-.03)
    puddle(b, 1.45, -.70, .26, .13)
    b.tufts([(-3.0, 1.75), (3.0, 1.75), (3.0, -1.75), (-3.0, -1.75), (-3.0, 1.75)], 30, .22)
    return b


@model("buildings/worksite_long_50.glb")
def long_50():
    b = Build(52, .65)
    front, back, mid, foot, eave, top = LONG_F, LONG_B, LONG_M, .34, 1.66, 3.16
    xs = (-2.42, -.88, .66)
    earth(b, 6.05, 3.55, humps=[(2.72, -1.3, .32, .26)], step=.25)
    footing(b, 5.14, 2.72, mid, foot)
    b.box((0, .04, mid), (4.7, .30, 2.3), SOIL, bevel=0, cuts=5, dent=(.05, .4))
    with fresh(b):
        for x in xs:
            cruck(b, x, 1.10, foot, top, eave)
        for z in (front, back):
            b.beam((-2.60, foot + .07, z), (2.52, foot + .07, z), RAW, size=(.14, .17))
            b.beam((-2.62, eave, z), (.98 if z > 0 else 2.50, eave + .02, z), RAW, size=(.13, .15))
            for x in (*xs, -1.65, -.12, *((2.42,) if z < 0 else ())):
                b.beam((x, foot + .10, z), (x + b.vary(.03), eave, z), RAW, size=(.13, .13))
        b.beam((2.42, foot + .07, front), (2.42, foot + .07, back), RAW, size=(.14, .17))
        b.beam((-2.42, foot + .07, front), (-2.42, foot + .07, back), RAW, size=(.14, .17))
        b.beam((2.42, foot + .12, front), (2.45, 1.30, front), RAW, size=(.13, .13))
        # Purlins and ridge tie the standing crucks together; one ridge pole still pokes out into the air.
        b.beam((-2.68, top - .04, mid), (1.02, top - .02, mid), RAW, size=(.11, .13), bow=.008)
        for s in (-1, 1):
            b.beam((-2.62, 2.36, mid + s * .80), (.96, 2.38, mid + s * .80), RAW, size=(.10, .11), bow=.008)
        for x in (-2.05, -1.70, -1.33, -.50, -.14, .25):
            for z in (front, back):
                if z < 0 or x < -.1:
                    rafter(b, x, z, mid, eave - .05, top + .06, .075)
        battens(b, -2.62, -.05, front, mid, eave - .05, top + .06, 7, lift=.075)
        # The last pair on its way up: ropes haul from the right, a forked pole pushes from below.
        with b.at((2.36, foot + .08, mid), rot=(0, 0, 47)):
            cruck(b, 0, 1.02, 0, 2.66, 1.24, spurs=False)
        floor(b, -2.30, -.98, front - .1, back + .1, .43, missing=.08)
    tip = Vector((2.36 - 2.62 * sin(.82), foot + .08 + 2.62 * cos(.82), mid))
    lash(b, tip + Vector((.05, -.05, 0)), .13, yaw=90, tail=False)
    for z in (-1.15, .55):
        rope(b, [tip, (tip + Vector((2.95, .1, z))) / 2 - Vector((0, .02, 0)), (2.92, .16, z)], .018)
        b.beam((2.86, -.25, z), (2.98, .34, z), RAW, size=(.09, .09))
    for z in (mid - .42, mid + .42):
        pole(b, (.05, .16, z), (1.12, 1.52, z * .9), .045)
    b.slope((-2.74, eave - .22, front + .34), (-1.05, eave - .22, front + .34), (-1.05, 2.36, mid + .92), (-2.74, 2.36, mid + .92),
            [M.straw(c) for c in ("#a08c5e", "#93804f", "#aa9767", "#85734a")], kind="thatch", thick=.17, sag=.02, seed=4)
    # Walls between the posts.
    for i, (x, h, daub) in enumerate(((-2.03, 1.02, True), (-1.26, 1.02, False), (-.50, .52, False), (.27, .24, False))):
        with b.at((x, foot + .14, front - .02)):
            if daub:
                b.plaster(.64, h, M.plaster("#93805f"), fallen=.10, lath=False, thick=.09)
            else:
                wattle(b, .62, h)
    with b.at((-1.26, foot + .14, back + .02)):
        wattle(b, .64, 1.0)
    with b.at((-.24, 0, front + .10)):
        scaffold(b, 1.80, .50, (1.08,), 2.15, n=3)
    ladder(b, (1.22, .02, front + .76), (.78, 1.46, front + .52), .36)
    bucket(b, (-.70, 1.21, front + .38), .9)
    sheaf(b, (.18, 1.33, front + .36), .60, rot=(0, 8, 0))
    sheaves(b, (-2.45, .08, 1.46), 5, yaw=-4)
    sheaves(b, (-1.60, .08, 1.50), 3, yaw=6)
    timbers(b, (2.16, .06, 1.48), 1.4, (3, 1), .13, yaw=3)
    mallet(b, (1.55, .24, .30), 30)
    cairn(b, (2.78, .04, .0), .22, .20, 7, size=.20)
    b.tufts([(-3.0, 1.75), (3.0, 1.75), (3.0, -1.75), (-3.0, -1.75), (-3.0, 1.75)], 24, .22)
    return b


# ---- post: the herald's tower -----------------------------------------------------------------------------
POST_X, POST_Z, POST_W, POST_D = -.62, -.18, 1.90, 1.60


@model("buildings/worksite_post_20.glb")
def post_20():
    b = Build(61, .65)
    cx, cz, w, d = POST_X, POST_Z, POST_W + .20, POST_D + .20
    x0, x1, f, k = cx - w / 2, cx + w / 2, cz + d / 2, cz - d / 2
    earth(b, 3.6, 2.55, trench=[[(cx + .25, f), (x1, f), (x1, k), (cx, k)]], humps=[(1.02, -.62, .55, .42), (-1.60, 1.0, .25, .12)], step=.125)
    with b.at((cx, 0, 0)):
        footing(b, w, d, cz, .42, ruin=lambda s: .42 if s < .9 or s > 2 * w + d - .3 else .22 if s < 1.3 or s > w + d + 1.1 else -9)
    with fresh(b):
        b.beam((x0 + .10, .48, f + .02), (x0 + .10, .48, k - .02), RAW, size=(.15, .17))
        b.beam((x0 - .04, .48, k + .10), (cx + .05, .48, k + .10), RAW, size=(.15, .17))
        for z, h in ((f - .10, 1.40), (k + .10, 1.34)):       # two heavy corner posts, plumbed with raking props
            b.beam((x0 + .10, .54, z), (x0 + .12, h, z), RAW, size=(.19, .19))
        b.beam((x0 + .10, 1.12, f - .10), (x0 + .10, 1.12, k + .10), RAW, size=(.12, .10))
        b.beam((x0 + .10, .58, f - .24), (x0 + .10, 1.06, cz + .05), RAW, size=(.10, .08), face=(1, 0, 0))
    pole(b, (cx + .15, .02, f - .30), (x0 + .16, 1.22, f - .14), .040)
    lash(b, (x0 + .16, 1.17, f - .10), .12, yaw=20)
    timbers(b, (.62, .06, .98), 1.7, (3, 2), .15, yaw=-4)
    trestle(b, (-.28, .08, -.28), 6, k=.82)
    shavings(b, -.3, -.2, .5, 16)
    axe_block(b, (1.42, .06, .28), 1.0)
    shovel(b, (1.00, .32, -.48), (1.20, 1.14, -.34))
    cairn(b, (-1.02, .06, 1.02), .32, .24, 9)
    bucket(b, (-.46, .10, 1.02), .9)
    stakes(b, [(-1.72, 1.17), (1.70, 1.16), (1.70, -1.18), (-1.71, -1.17)], .50)
    puddle(b, .62, .22, .22, .13)
    b.tufts([(-1.8, 1.25), (1.8, 1.25), (1.8, -1.25), (-1.8, -1.25), (-1.8, 1.25)], 22, .22)
    return b


@model("buildings/worksite_post_50.glb")
def post_50():
    b = Build(62, .65)
    cx, cz, w, d, foot, deck, top = POST_X, POST_Z, POST_W, POST_D, .40, 1.98, 3.02
    earth(b, 3.6, 2.55, humps=[(1.60, -1.0, .30, .20)], step=.22)
    with b.at((cx, 0, 0)):
        footing(b, w + .24, d + .24, cz, foot)
    b.box((cx, .06, cz), (w - .1, .30, d - .1), SOIL, bevel=0, cuts=4, dent=(.05, .4))
    corner = lambda sx, sz, t: Vector((cx + sx * w / 2 * (1 - .09 * t), foot + .1 + (deck - foot - .1) * t, cz + sz * d / 2 * (1 - .09 * t)))   # the tower narrows upwards
    with fresh(b):
        for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            b.beam(corner(sx, sz, 0), corner(sx, sz, 1), RAW, size=(.19, .19))
        for (ax, az), (ex, ez) in (((-1, 1), (1, 1)), ((1, 1), (1, -1)), ((1, -1), (-1, -1)), ((-1, -1), (-1, 1))):
            out = Vector((ax + ex, 0, az + ez)) * .03
            for t, z in ((-.03, .17), (.50, .13), (.96, .15)):
                b.beam(corner(ax, az, t), corner(ex, ez, t), RAW, size=(.14, z))
            for lo, hi in ((.03, .47), (.54, .92)):         # saltire braces, storey by storey
                b.beam(corner(ax, az, lo) + out, corner(ex, ez, hi) + out, RAW, size=(.10, .07), face=out)
                if (ax, lo) != (-1, .54) or az < 0:
                    b.beam(corner(ex, ez, lo) + out * 2, corner(ax, az, hi) + out * 2, RAW, size=(.10, .07), face=out)
        # The look-out floor juts past the tower on its joists; half of it is boarded.
        for i in range(6):
            x = cx - .88 + i * .35
            b.beam((x, deck + .10, cz + d / 2 + .20), (x, deck + .10, cz - d / 2 - .16), RAW, size=(.09, .12), face=(0, 1, 0))
        n = 9
        for i in range(n):
            z = cz - d / 2 - .08 + (i + .5) * (d + .20) / n
            x1 = cx + w / 2 + .12 if i < 5 else cx + b.vary(.18)
            stick(b, (cx - w / 2 - .12 + b.vary(.04), deck + .18, z), (x1, deck + .18, z), .19, .035, RAW, joints=2, sag=b.vary(.006))
        # Roof: king post and four hips, no covering yet.
        peak = Vector((cx, top, cz))
        b.beam((cx, deck + .16, cz), peak, RAW, size=(.13, .13))
        for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            p = Vector((cx + sx * w * .43, deck + .20, cz + sz * d * .43))
            if (sx, sz) != (1, 1):
                b.beam(p, p + Vector((0, .42, 0)), RAW, size=(.11, .11))
                b.beam(p + Vector((sx * .10, .36, sz * .10)), peak + Vector((0, -.04, 0)), RAW, size=(.09, .10), face=(0, 1, 0))
        for a, c in (((-1, -1), (1, -1)), ((-1, -1), (-1, 1))):
            b.beam((cx + a[0] * w * .46, deck + .64, cz + a[1] * d * .46), (cx + c[0] * w * .46, deck + .64, cz + c[1] * d * .46), RAW, size=(.10, .10))
        # Weatherboards have reached halfway up the front.
        with b.at((cx, foot + .10, cz + d / 2 + .07)):
            b.planks(w - .06, .76, RAW, board=.17, thick=.035, across=True, back=False, holes=[(-.02, -1, .60, 2)], uneven=.05)
        with b.at((cx + w / 2 + .06, foot + .10, cz), rot=(0, 90, 0)):
            b.planks(d - .06, .55, RAW, board=.17, thick=.035, across=True, back=False, uneven=.05)
    # Lashed poles on the left and a gin over the timber yard.
    with b.at((cx - w / 2 + .04, 0, cz), rot=(0, -90, 0)):
        scaffold(b, 1.75, .32, (1.12,), 2.55, n=2, walk=.28, k=.95)
    ladder(b, (cx + .36, .02, 1.12), (cx + .28, deck + .42, cz + d / 2 + .10), .38)
    with b.at((1.12, 0, .02)):
        hoist(b, 2.30, spread=.62, load="beam")
    timbers(b, (1.08, .06, .02), 1.2, (3, 1), .14, yaw=5)
    trestle(b, (-1.02, .06, 1.02), -3, k=.72)
    shavings(b, -1.0, .98, .45, 16)
    bucket(b, (cx - .40, deck + .21, cz + .45), .85)
    mallet(b, (cx + .10, deck + .21, cz - .20), 60)
    shingles(b, (1.55, .06, .98), 8, yaw=6)
    b.tufts([(-1.8, 1.25), (1.8, 1.25), (1.8, -1.25), (-1.8, -1.25), (-1.8, 1.25)], 20, .22)
    return b


# ---- small: a peasant's cottage -------------------------------------------------------------------------------
SMALL_F, SMALL_B, SMALL_M = .62, -.86, -.12


@model("buildings/worksite_small_20.glb")
def small_20():
    b = Build(71, .65)
    w, d, x, f, k = 1.70, 1.62, .85, SMALL_F + .07, SMALL_B - .07
    earth(b, 2.12, 2.07, trench=[[(.15, f), (x, f), (x, k), (.1, k)]], half=.11, bank=.13, humps=[(.32, -.10, .36, .30)], step=.092)
    footing(b, w, d, SMALL_M, .27, y0=-.10, ruin=lambda s: .27 if s < .7 or s > w + d + 1.2 else .12 if s < 1.0 or s > w + d + .9 else -9)
    with fresh(b):
        b.beam((-x + .06, .32, f - .02), (-x + .06, .32, k), RAW, size=(.11, .13))
        b.beam((-x, .32, k + .06), (-.05, .32, k + .06), RAW, size=(.11, .13))
        b.beam((-x + .06, .36, f - .10), (-x + .04, 1.06, f - .10), RAW, size=(.12, .12))
        b.beam((-x + .06, .36, k + .08), (-x + .07, 1.10, k + .08), RAW, size=(.12, .12))
        b.beam((-x + .06, .92, f - .06), (-x + .06, .93, k + .04), RAW, size=(.09, .08))
        stick(b, (-.22, .36, k + .06), (-x + .10, .90, k + .06), .07, .045, RAW, face=(0, 0, 1))
    with b.at((-x + .06, .36, SMALL_M), rot=(0, -90, 0)):
        wattle(b, 1.25, .22)
    trestle(b, (-.18, .05, .02), 4, k=.62)
    shavings(b, -.2, .1, .36, 14, .08)
    timbers(b, (.42, .04, .86), 1.0, (3, 1), .10, yaw=-4)
    cairn(b, (-.38, .04, .86), .22, .18, 9, size=.17)
    bucket(b, (-.78, .06, .84), .80)
    shovel(b, (.36, .24, -.04), (.50, .90, .08))
    stakes(b, [(-.98, .97), (.98, .96), (.98, -.98), (-.98, -.97)], .40)
    b.tufts([(-1.05, 1.0), (1.05, 1.0), (1.05, -1.0), (-1.05, -1.0), (-1.05, 1.0)], 18, .20)
    return b


@model("buildings/worksite_small_50.glb")
def small_50():
    b = Build(72, .65)
    front, back, mid, foot, eave, top = SMALL_F, SMALL_B, SMALL_M, .26, 1.18, 2.08
    earth(b, 2.12, 2.07, humps=[(-.92, -.9, .24, .14)], step=.15)
    footing(b, 1.72, 1.64, mid, foot, y0=-.10)
    b.box((0, .04, mid), (1.45, .22, 1.35), SOIL, bevel=0, cuts=4, dent=(.04, .3))
    with fresh(b):
        box_frame(b, (-.76, .76), front, back, foot, eave, top, t=.12, commons=[(-.46, 1, 1), (-.15, 1, 1), (.16, 1, 1), (.46, 0, 1)])
        battens(b, -.90, .30, front, mid, eave, top, 7, lift=.07)
        for x in (-.30, .28):       # the doorway
            b.beam((x, foot + .08, front), (x, eave, front), RAW, size=(.10, .11))
        b.slope((-.95, eave - .10, front + .20), (.02, eave - .10, front + .20), (.02, 1.58, mid + .44), (-.95, 1.58, mid + .44),
                [M.straw(c) for c in ("#a08c5e", "#93804f", "#aa9767", "#85734a")], kind="thatch", thick=.13, sag=.02, seed=2)
    with b.at((-.53, foot + .11, front - .01)):
        b.plaster(.38, .74, M.plaster("#93805f"), fallen=.08, lath=False, thick=.08, step=.12)
    with b.at((.52, foot + .11, front - .02)):
        wattle(b, .40, .52)
    for z in (mid + .37, mid - .37):
        with b.at((.76, foot + .11, z), rot=(0, 90, 0)):
            wattle(b, .60, .58 if z > mid else .34)
    with b.at((0, foot + .11, back + .02)):
        wattle(b, 1.36, .66)
    with b.at((.40, 0, front + .06)):
        scaffold(b, .95, .34, (.78,), 1.62, n=2, walk=.28, k=.78, brace=False)
    ladder(b, (-.42, .02, .98), (-.30, 1.26, front + .20), .32)
    bucket(b, (.56, .88, front + .26), .72)
    sheaves(b, (-.80, .03, .86), 3, yaw=4, ln=.46)
    sheaf(b, (.12, .13, .93), .42, .10, rot=(0, 10, 0))
    timbers(b, (.94, .04, -.25), .9, (1,), .10, yaw=90)
    mallet(b, (.24, .90, front + .22), 25, .8)
    b.tufts([(-1.05, 1.0), (1.05, 1.0), (1.05, -1.0), (-1.05, -1.0), (-1.05, 1.0)], 16, .20)
    return b


# ---- stall: posts in the ground and a lean-to roof ------------------------------------------------------------------
def awning_roll(b, at, ln=1.1, yaw=0.0):
    """The stall's striped cloth, still rolled on its pole."""
    with b.at(at, rot=(0, yaw, 0)):
        pole(b, (-ln / 2 - .14, 0, 0), (ln / 2 + .16, .01, 0), .025)
        n = 7
        for i in range(n):
            x0, x1 = (-.5 + i / n) * ln, (-.5 + (i + 1) / n) * ln
            b.limb([((x0, -.01, 0), .085 + b.vary(.006)), ((x1, -.01, 0), .085 + b.vary(.006))], M.cloth("#8a4a3b") if i % 2 else M.cloth("#a89b7e"), sides=7, crease=70)
        for x in (-ln * .3, ln * .3):
            b.ring((x, -.01, 0), .092, .010, ROPE, rot=(0, 0, 90), sides=7, tube=3, height=.035)


def packed(b, x, z, r=.17):
    """Stones rammed round the foot of a post."""
    rubble(b, [((x + sin(a) * r, .03, z + cos(a) * r), (.17, .12, .13), a) for a in (b.vary(.3) + i * 1.05 for i in range(6))], FIELD)


@model("buildings/worksite_stall_20.glb")
def stall_20():
    b = Build(81, .65)
    earth(b, 2.02, 1.70, trench=[[(.72, .46), (.73, .47)], [(.70, -.60), (.71, -.61)]], half=.13, bank=.17, humps=[(-.02, -.55, .28, .20)], step=.085)
    with fresh(b):
        for z, h in ((-.60, 1.38), (.46, 1.22)):
            b.beam((-.76, -.2, z), (-.75, h, z), RAW, size=(.12, .12))
        b.beam((.72, .30, -.42), (-.30, .16, -.36), RAW, size=(.12, .12))       # a post still lying by its hole
        b.beam((-.76, .62, -.62), (-.76, .62, .48), RAW, size=(.09, .08))
    for z in (-.60, .46):
        packed(b, -.76, z)
        pole(b, (-.18, .02, z + (.12 if z < 0 else -.10)), (-.72, .98, z), .030)
        lash(b, (-.735, .95, z), .078, yaw=10)
    trestle(b, (.12, .05, .16), 5, k=.62)
    shavings(b, .1, .2, .38, 16, .08)
    awning_roll(b, (-.20, .16, .72), .95, 4)
    cairn(b, (.76, .04, .72), .17, .15, 7, size=.15)
    shovel(b, (.02, .16, -.55), (.18, .86, -.42))
    bucket(b, (-.90, .05, .02), .70)
    stakes(b, [(-.93, .78), (.93, .78), (.93, -.79), (-.93, -.79)], .36)
    b.tufts([(-1.0, .83), (1.0, .83), (1.0, -.83), (-1.0, -.83), (-1.0, .83)], 16, .20)
    return b


@model("buildings/worksite_stall_50.glb")
def stall_50():
    b = Build(82, .65)
    front, back, x, hf, hb = .44, -.62, .78, 1.50, 1.92
    earth(b, 2.02, 1.70, step=.15)

    def slant(z):
        return hf + (hb - hf) * (front - z) / (front - back)
    with fresh(b):
        for sx in (-1, 1):
            for z, h in ((front, hf), (back, hb)):
                b.beam((sx * x, -.2, z), (sx * x + b.vary(.03), h, z), RAW, size=(.12, .12))
                packed(b, sx * x, z, .14)
            b.beam((sx * x, hf - .22, front + .02), (sx * x, hf - .20, back - .02), RAW, size=(.09, .08))
            b.beam((sx * x, .80, front), (sx * (x - .02), hf - .24, front - .42), RAW, size=(.07, .07))
        for z, h in ((front, hf), (back, hb)):
            b.beam((-x - .14, h + .04, z), (x + .15, h + .04 + b.vary(.02), z), RAW, size=(.11, .12))
        for rx in (-.72, -.36, 0, .36, .72):
            b.beam((rx, slant(front + .24) + .12, front + .24), (rx + b.vary(.02), slant(back - .14) + .12, back - .14), RAW, size=(.07, .08), face=(0, 1, 0))
        for i in range(8):          # roof boards from the back down; the rest are on their way
            z = back - .10 + i * .155
            stick(b, (-x - .20 + b.vary(.04), slant(z) + .18 + i % 2 * .02, z), ((x + .16, .30, -.12)[(i > 2) + (i > 5)] + b.vary(.06), slant(z) + .18, z), .17, .03, RAW, face=(0, 1, .4), joints=2, sag=b.vary(.008))
        # Counter: a frame and the first two boards.
        b.beam((-x, .72, front + .02), (x, .72, front + .02), RAW, size=(.09, .09))
        for bx in (-.26, .28):
            b.beam((bx, -.15, front + .02), (bx, .70, front + .02), RAW, size=(.08, .08))
        for i in range(2):
            stick(b, (-x - .10, .785, front - .10 + i * .19), (.52 + i * .2, .785, front - .10 + i * .19), .18, .035, RAW, joints=2)
        with b.at((-.52, .06, front + .06)):
            b.planks(.46, .62, RAW, board=.12, thick=.03, back=False, uneven=.05)
    # A lashed pole trestle at the right end, with the ladder on it.
    with b.at((x + .02, 0, -.10), rot=(0, 90, 0)):
        scaffold(b, .92, .17, (.92,), 1.78, n=2, walk=.17, k=.70, brace=True)
    ladder(b, (.18, .02, .80), (.24, slant(front) + .32, front + .20), .30)
    awning_roll(b, (-.42, .90, front - .02), .72, 3)
    trestle(b, (-.12, .04, -.18), 3, k=.58)
    shavings(b, -.1, -.05, .40, 14, .08)
    b.crate((-.66, .06, .70), (.30, .24, .26), rot=(0, 9, 0))
    timbers(b, (.62, .04, .73), .62, (2, 1), .09, yaw=-3)
    bucket(b, (-.32, .06, .76), .68)
    b.tufts([(-1.0, .83), (1.0, .83), (1.0, -.83), (-1.0, -.83), (-1.0, .83)], 16, .20)
    return b


# ---- stone: castle and temple -------------------------------------------------------------------------------
TOWER, TX, TZ = .82, 2.28, 2.20


def masonry_core(b, spans, r_in, r_out, top, *, place):
    """Rubble and mortar inside a wall, a little lower than its faces. spans: distances along it; place(s, r) -> (x, z)."""
    for i, (s0, s1) in enumerate(zip(spans, spans[1:])):
        h = top((s0 + s1) / 2) + .01
        if h < .05:
            continue
        ring = [place(s0, r_out), place(s1, r_out), place(s1, r_in), place(s0, r_in)]
        b.solid([(x, y, z) for y in (-.15, h) for x, z in ring], [(0, 1, 2, 3), (4, 5, 6, 7), *((i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4))],
                [M.masonry("#8f8878"), M.plaster("#8d8574")], face_colors=[0, 1, 0, 0, 0, 0], crease=20)
        x, z = place(b.rng.uniform(s0, s1), (r_in + r_out) / 2)
        if i % 3 < 2:
            rubble(b, [((x + b.vary(.04), h - .06, z + b.vary(.04)), (.26, .13, .22), b.rng.random() * 6)], FIELD)


def drum(b, x, z, top, *, r=TOWER, thick=.36):
    """A round tower as far as it has got. top(s): its height at distance s round from the front, anticlockwise."""
    b.courses(b.circle(r, 14, (x, z)), -.15, 2.6, CUT + STONE[:2], course=.28, length=.50, proud=.035, ruin=top, core=None)
    n = 14
    masonry_core(b, [2 * pi * r * i / n for i in range(n + 1)], r - thick, r - .09, top,
                 place=lambda s, q: (x + q * sin(s / r), z + q * cos(s / r)))


def curtain(b, length, top, *, thick=.46):
    """A straight wall along x on z = 0, faced on both sides. top(x): how high the masons are there."""
    for face in (0, 180):
        with b.at(rot=(0, face, 0)), b.at((0, 0, thick / 2)):
            s = 1 if face == 0 else -1
            b.courses([(-length / 2, 0), (length / 2, 0)], -.15, 2.4, CUT + STONE[:2], closed=False, course=.28, length=.52, proud=.03, core=None,
                      ruin=lambda q, s=s: top(s * (q - length / 2)))
    n = max(2, round(length / .42))
    masonry_core(b, [length * i / n for i in range(n + 1)], -thick / 2 + .08, thick / 2 - .08, lambda q: top(q - length / 2), place=lambda q, r: (q - length / 2, r))


def steps(*marks):
    """Heights that change in steps, as walls do when they are raked back: (up to here, height), ..."""
    return lambda s: next((h for end, h in marks if s < end), marks[-1][1])


def centring(b, r, spring, depth, *, done=0.0):
    """The carpenters' half drum of timber that an arch is laid over, and the arch stones already on it.

    done: how far (degrees) the stones have climbed from each side."""
    with fresh(b):
        for z in (depth / 2 - .05, -depth / 2 + .05):
            arc = [Vector((r * .93 * cos(a), spring + r * .93 * sin(a), z)) for a in (pi * i / 6 for i in range(7))]
            for p, q in zip(arc, arc[1:]):
                stick(b, p, q, .13, .05, RAW, face=(0, 0, 1))
            stick(b, arc[0], arc[-1], .13, .05, RAW, face=(0, 0, 1))
            for i in (2, 3, 4):
                stick(b, (0, spring, z), arc[i], .09, .045, RAW, face=(0, 0, 1))
            for s in (-1, 1):
                b.beam((s * r * .84, -.2, z), (s * r * .86, spring - .04, z), RAW, size=(.12, .10))
        for i in range(11):         # lagging
            a = pi * (i + .5) / 11
            x, y = r * .985 * cos(a), spring + r * .985 * sin(a)
            stick(b, (x, y, -depth / 2 - b.rng.random() * .05), (x, y, depth / 2 + .02 + b.rng.random() * .07), .13, .035, RAW, face=(cos(a), sin(a), 0))
    n = round(done / 15)
    for side in (0, 1):
        for i in range(n - side):
            a0, a1 = pi * (i * 15 + .7) / 180, pi * (i * 15 + 14.3) / 180
            o, up = r + .02 + b.vary(.008), .27 + b.vary(.025)
            v = [((o + k * up) * cos(a) * (-1 if side else 1), spring + (o + k * up) * sin(a), z * (depth / 2 + .02 + b.vary(.015))) for z in (-1, 1) for a, k in ((a0, 0), (a0, 1), (a1, 1), (a1, 0))]
            b.solid(v, [(0, 1, 2, 3), (4, 5, 6, 7), *((j, (j + 1) % 4, 4 + (j + 1) % 4, 4 + j) for j in range(4))], b.pick(CUT), bevel=.015, crease=25)


def treadwheel(b, r=.62, wide=.36):
    """The wheel two men walk in to wind the crane. Its axle lies along x."""
    with fresh(b, .4):
        for x in (-wide / 2, wide / 2):
            b.ring((x, 0, 0), r, .045, b.pick(RAW), rot=(0, 0, 90), sides=14, tube=4, height=.06)
            for k in range(3):
                a = pi * k / 3 + .2
                b.beam((x, r * cos(a), r * sin(a)), (x, -r * cos(a), -r * sin(a)), RAW, size=(.075, .05), bow=0)
        for k in range(18):
            a = 2 * pi * k / 18
            stick(b, (-wide / 2 - .03, r * .97 * cos(a), r * .97 * sin(a)), (wide / 2 + .03, r * .97 * cos(a), r * .97 * sin(a)), .13, .03, RAW, face=(0, cos(a), sin(a)))
        pole(b, (-wide / 2 - .62, 0, 0), (wide / 2 + .20, 0, 0), .055, TIMBER, bend=0)
        for i in range(5):
            b.ring((-wide / 2 - .34 - i * .035, 0, 0), .070, .018, b.pick(ROPE), rot=(0, 0, 90), sides=8, tube=3)


def crane(b, tip, *, h=2.05):
    """A mast on crossed sills with a long jib, its rope wound by a treadwheel. tip: where the jib ends (local)."""
    tip = Vector(tip)
    with fresh(b, .4):
        b.beam((-.75, .14, 0), (.75, .14, 0), RAW, size=(.17, .16))
        b.beam((0, .13, -.70), (0, .13, .70), RAW, size=(.17, .16))
        b.beam((0, .10, 0), (0, h, 0), RAW, size=(.20, .20))
        for x, z in ((.62, 0), (-.62, 0), (0, .58), (0, -.58)):
            b.beam((x, .20, z), (x * .10, .98, z * .10), RAW, size=(.10, .09), face=(z, 0, x))
        back = -Vector((tip.x, 0, tip.z)).normalized() * .55
        b.beam((back.x, h - .22, back.z), tip, RAW, size=(.14, .15), taper=.7, face=(0, 1, 0))
        b.beam((0, h * .56, 0), tip * .52 + Vector((0, h * .43, 0)), RAW, size=(.10, .10))
    lash(b, (0, h - .02, 0), .16, turns=2)
    yaw = -57.3 * atan2(tip.z, tip.x)
    b.lathe([(.10, -.035), (.07, 0), (.10, .035)], TIMBER[1], center=tip - Vector((0, .14, 0)), rot=(90, 0, 0), sides=9)
    b.ring(tip - Vector((0, .05, 0)), .09, .014, ROPE, rot=(90, yaw, 0), sides=7, tube=3)


def block_on_rope(b, at, up, *, size=(.44, .27, .32)):
    """A dressed stone in its sling, ``up`` metres below the pulley."""
    x, y, z = at
    rope(b, [(x, y + up, z), (x + .02, y + up * .6, z), (x, y + size[1] + .26, z)], .018)
    with fresh(b, .5):
        rubble(b, [((x, y, z), size, .2)], CUT, dressed=True)
    for s in (-1, 1):
        rope(b, [(x, y + size[1] + .26, z), (x + s * size[0] * .42, y + size[1], z + .02), (x + s * size[0] * .42, y + .02, z + .02)], .014)


def banker(b, at, yaw=0.0, *, k=1.0):
    """A mason's bench: a half-cut capital, mallet, chisel and a litter of chips."""
    with b.at(at, rot=(0, yaw, 0), scale=k):
        b.log((-.22, -.1, 0), (-.22, .42, 0), .17, sides=7, cut="#86694a")
        b.log((.24, -.1, 0), (.24, .40, 0), .16, sides=7, cut="#86694a")
        stick(b, (-.50, .45, 0), (.52, .44, 0), .46, .07, OLD_TIMBER)
        with fresh(b, .4):
            b.body([(.48, .15, .15), (.60, .13, .13), (.70, .20, .20), (.80, .21, .21)], CUT[2], sides=8, square=(2, 2, 6, 6), crease=30)
            rubble(b, [((b.vary(.6), -.02, b.vary(.42)), (.09, .05, .07), b.rng.random() * 6) for _ in range(12)], CUT)
        b.box((.34, .51, .10), (.09, .09, .15), OLD_TIMBER[0], bevel=.01, rot=(0, 30, 0))
        stick(b, (.20, .50, -.10), (.40, .50, -.16), .025, .025, IRON)


def barrow(b, at, yaw=0.0, *, k=1.0, load=FIELD):
    """A one-wheeled barrow standing on its legs."""
    with b.at(at, rot=(0, yaw, 0), scale=k):
        for s in (-1, 1):
            stick(b, (-.78, .40, s * .26), (.62, .22, s * .10), .06, .05, OLD_TIMBER)
            stick(b, (-.34, -.05, s * .23), (-.30, .36, s * .22), .06, .05, OLD_TIMBER)
            stick(b, (-.40, .47, s * .25), (.30, .40, s * .21), .20, .03, OLD_TIMBER, face=(0, 0, 1))
        stick(b, (-.42, .38, 0), (.34, .30, 0), .44, .035, OLD_TIMBER)
        stick(b, (.31, .40, -.22), (.31, .40, .22), .20, .03, OLD_TIMBER, face=(1, 0, 0))
        b.lathe([(.19, -.028), (.20, 0), (.19, .028)], b.pick(TIMBER), center=(.60, .19, 0), rot=(90, 0, 0), sides=10, crease=30)
        b.ring((.60, .19, 0), .20, .012, IRON, rot=(90, 0, 0), sides=10, tube=3, height=.06)
        if load:
            rubble(b, [((-.24 + i * .16, .39 + b.rng.random() * .06, b.vary(.09)), (.22, .16, .20), b.rng.random() * 6) for i in range(4)], load)


@model("buildings/worksite_stone_20.glb")
def stone_20():
    b = Build(91, .65)
    earth(b, 6.30, 6.15, half=.22, bank=.20, step=.265, trench=[[(2.36, 1.30), (2.36, -1.30)], [(.90, 2.36), (1.45, 2.36)], [(.4, -2.36), (1.40, -2.36)]],
          humps=[(1.18, .70, .70, .55), (1.25, -1.35, .52, .36)])
    drum(b, -TX, TZ, steps((1.2, .60), (2.6, .36), (4.2, .85), (9, .60)))
    drum(b, -TX, -TZ, steps((1.5, 1.10), (2.6, .85), (4.0, 1.10), (9, .60)))
    with b.at((-2.36, 0, 0), rot=(0, -90, 0)):
        curtain(b, 2.9, steps((-.6, .85), (.7, .60), (9, .36)))
    with b.at((-.62, 0, -2.36)):
        curtain(b, 1.9, steps((-.3, .85), (.4, .60), (9, .12)))
    with b.at((-1.18, 0, 2.36)):
        curtain(b, .72, steps((0, .36), (9, .60)))
    b.courses(b.circle(TOWER, 14, (TX, TZ)), -.12, .20, CUT + STONE[:2], course=.25, length=.50, proud=.035, ruin=steps((1.6, .3), (3.9, 0), (9, .3)), core=None)     # its first stones
    setting_out(b, TX, -TZ, TOWER)
    drum_floor = M.earth("#4b3a2a")
    for z in (TZ, -TZ):
        b.lathe([(TOWER - .30, -.1), (TOWER - .30, .10)], drum_floor, center=(-TX, 0, z), sides=12)
    # The arch frame lies ready behind the gate; the first piers are pegged out in front of it.
    with b.at((-.05, .16, 1.42), rot=(-90, 0, 0)):
        centring(b, .64, 0, .40)
    # A slaking pit, white as milk.
    b.box((-.70, .10, -.55), (1.05, .12, .75), M.plaster("#c2beb2"), bevel=0, cuts=3, dent=(.03, .3), dirt=.3)
    for s in (-1, 1):
        stick(b, (-1.32, .16, -.55 + s * .42), (-.08, .16, -.55 + s * .42), .24, .05, OLD_TIMBER, face=(0, 0, 1))
        stick(b, (-.70 + s * .56, .16, -1.02), (-.70 + s * .56, .16, -.08), .24, .05, OLD_TIMBER, face=(1, 0, 0))
    pole(b, (-.62, .10, -.40), (-.02, 1.25, -.85), .025, RAW)
    with b.at((.42, 0, -1.55)):
        hoist(b, 1.75, spread=.55, load="stone")
    ashlar(b, (-1.30, .06, .62), 3, 3, 2, yaw=86)
    ashlar(b, (.34, .06, 2.74), 2, 2, 2, (.42, .24, .26), yaw=-3)
    banker(b, (.42, .08, .25), -14, k=1.15)
    barrow(b, (2.28, .10, .15), 84, k=1.05)
    for x in (.0, .20):
        stick(b, (x + .75, .20, 1.60), (x + .62, .16, -.55), .19, .045, OLD_TIMBER, joints=2)
    cairn(b, (1.05, .06, 2.78), .32, .28, 11)
    shovel(b, (1.12, .50, .62), (1.30, 1.40, .80))
    stakes(b, [(-3.02, 2.96), (3.02, 2.95), (3.03, -2.97), (-3.02, -2.96)], .60)
    puddle(b, 2.20, 2.20, .24, .18)
    b.tufts([(-3.1, 3.05), (3.1, 3.05), (3.1, -3.05), (-3.1, -3.05), (-3.1, 3.05)], 34, .26)
    return b


@model("buildings/worksite_stone_50.glb")
def stone_50():
    b = Build(92, .65)
    earth(b, 6.30, 6.15, humps=[(2.85, .1, .3, .2)], step=.33)
    drum(b, -TX, TZ, steps((1.0, 1.35), (2.5, 1.10), (4.3, 1.60), (9, 1.35)))
    drum(b, TX, TZ, steps((1.4, .85), (3.4, .60), (4.4, 1.10), (9, .85)))
    drum(b, -TX, -TZ, steps((1.3, 1.60), (2.4, 1.85), (4.2, 2.20), (9, 1.85)))
    drum(b, TX, -TZ, steps((1.2, 1.35), (2.6, 1.10), (4.4, 1.35), (9, 1.60)))
    for x in (-TX, TX):
        for z in (TZ, -TZ):
            b.lathe([(TOWER - .30, -.1), (TOWER - .30, .10)], M.earth("#4b3a2a"), center=(x, 0, z), sides=10)
    with b.at((-2.36, 0, 0), rot=(0, -90, 0)):
        curtain(b, 2.9, steps((-.8, 1.35), (.5, 1.10), (9, .85)))
    with b.at((2.36, 0, 0), rot=(0, 90, 0)):
        curtain(b, 2.9, steps((-.5, .60), (.6, .85), (9, 1.10)))
    with b.at((0, 0, -2.36)):
        curtain(b, 3.0, steps((-.7, 1.60), (.3, 1.35), (9, 1.10)))
    # The gate: two piers and an arch climbing over its timber centring.
    for s in (-1, 1):
        with b.at((s * 1.14, 0, 2.36)):
            curtain(b, .82, steps((.0, 1.10 if s > 0 else .85), (9, .85 if s > 0 else 1.10)), thick=.56)
    with b.at((0, 0, 2.36)):
        centring(b, .70, .86, .52, done=60)
    # Crane in the court, a block on its rope swinging towards the gate.
    cx, cz, tip = .72, -.15, (-1.12, 2.52, .95)
    with b.at((cx, .02, cz)):
        crane(b, tip)
        with b.at((.72, .80, -.42)):
            treadwheel(b)
        with fresh(b, .4):
            for x in (.40, 1.04):
                b.beam((x, -.1, -.42), (x, .82, -.42), RAW, size=(.11, .11))
                b.beam((x, .06, -.05), (x, .72, -.40), RAW, size=(.08, .07), face=(1, 0, 0))
        rope(b, [(.28, .84, -.36), (.02, 2.12, .02), (tip[0], tip[1] - .03, tip[2])], .018)
    block_on_rope(b, (cx + tip[0] - .10, 1.36, cz + tip[2]), .98)
    # Scaffolds: inside the back wall where the camera sees it, and round the left gate tower.
    with b.at((-.10, 0, -2.10)):
        scaffold(b, 2.3, .56, (1.02,), 2.20, n=3, k=1.1)
    ladder(b, (-1.05, .05, -.95), (-.80, 1.42, -1.62), .40)
    with b.at((-TX, 0, TZ + TOWER - .12)):
        scaffold(b, 1.5, .16, (.95,), 1.95, n=2, walk=.26, k=1.05, brace=False)
    bucket(b, (-.35, 1.17, -1.72), 1.05)
    rubble(b, [((.25 + i * .34, 1.16, -1.75), (.30, .19, .24), b.vary(.3)) for i in range(2)], CUT, dressed=True)
    # The masons' yard.
    ashlar(b, (-1.25, .06, .55), 3, 3, 2, yaw=86)
    banker(b, (-.58, .06, 1.10), 10, k=1.0)
    # A canvas lodge against the right wall keeps the rain off the carvers.
    for z in (.28, 1.38):
        pole(b, (1.24, -.2, z), (1.22, .98, z), .045)
        pole(b, (1.18, .96, z), (2.20, 1.32, z), .035)
    b.canvas((1.06, 1.02, .16), (1.08, 1.04, 1.50), (2.20, 1.47, 1.46), (2.20, 1.45, .20), "#94866a", sag=.09, torn=.07, nu=8, nv=6)
    ashlar(b, (1.70, .06, .80), 2, 2, 2, (.38, .22, .28), yaw=88)
    trough(b, (-1.35, .06, -.52), 84, k=.95)
    heap(b, (-1.66, .04, -1.15), .36, .28, LIME)
    heap(b, (1.62, .04, -1.38), .40, .30, SAND)
    barrow(b, (.42, .10, 1.42), 92, k=.95)
    for x in (.05, .26):
        stick(b, (x + .02, .10, 3.02), (x + .12, .13, .75), .19, .045, OLD_TIMBER, joints=2)
    cairn(b, (1.34, .04, 2.86), .30, .24, 9)
    b.tufts([(-3.1, 3.05), (3.1, 3.05), (3.1, -3.05), (-3.1, -3.05), (-3.1, 3.05)], 30, .26)
    return b


# ---- plots: pegged out, the turf stripped, the first carts unloaded -----------------------------------------------
def lime_line(b, path):
    """The plan of the walls strewn on the soil in lime: a wavering trail that thins out and stops."""
    for (x0, z0), (x1, z1) in zip(path, path[1:]):
        ln = hypot(x1 - x0, z1 - z0)
        n, (ux, uz) = max(1, round(ln / .34)), ((x1 - x0) / ln, (z1 - z0) / ln)
        verts = []
        for i in range(n + 1):
            wide = b.rng.uniform(.025, .085) * (.2 if b.rng.random() < .12 else 1)
            off, t = b.vary(.025), ln * i / n
            x, z = x0 + ux * t - uz * off, z0 + uz * t + ux * off
            verts += [(x - uz * wide, .085, z + ux * wide), (x, .122 + b.vary(.012), z), (x + uz * wide, .085, z - ux * wide)]
        faces = [(3 * i + j, 3 * i + (j + 1) % 3, 3 * i + 3 + (j + 1) % 3, 3 * i + 3 + j) for i in range(n) for j in range(3)]
        b.solid(verts, faces + [(0, 1, 2), (3 * n, 3 * n + 1, 3 * n + 2)], M.plaster("#a19a88"), crease=80)


def setting_out(b, x, z, r):
    """A tower's circle: a peg in the middle, a cord, and the lime ring it drew."""
    lime_line(b, [(x + r * sin(a), z + r * cos(a)) for a in (2 * pi * i / 12 for i in range(13))])
    with fresh(b):
        b.beam((x, -.2, z), (x + .03, .46, z), RAW, size=(.07, .07))
    b.tube([(x + .03, .36, z), (x + r * .5, .20, z + r * .35), (x + r * .82, .13, z + r * .57)], .013, ROPE, sides=3, per=1)


def marker(b, x, z, h=2.3):
    """A tall pole with a rag, so that the carters find the place."""
    with fresh(b):
        pole(b, (x, -.3, z), (x + .08, h, z - .05), .045)
    seed = b.rng.random() * 9
    b.sheet(lambda u, v: (x + .10 + u * .62, h - .10 - v * .34 * (1 - .35 * u) - .16 * u * u, z - .03 + .07 * sin(5 * u + seed) + .03 * v), 5, 2, .012, M.cloth("#8d4636"), dirt=1.3)


def plot(seed, w, d, *, trench=(), humps=(), step=.17):
    """Bare ground inside the pegs, a strip of turf still standing round it."""
    b = Build(seed, .8)
    earth(b, w - .34, d - .34, trench=trench, humps=humps, half=.17, step=step)
    x, z = w / 2 - .13, d / 2 - .13
    stakes(b, [(-x, z), (x, z), (x, -z), (-x, -z)], .85)
    x, z = w / 2 - .16, d / 2 - .16
    b.tufts([(-x, z), (x, z), (x, -z), (-x, -z), (-x, z)], round((w + d) * 3.4), .30, "#66733a")
    return b


@model("buildings/plot_1x1.glb")
def plot_1x1():
    b = plot(101, 3, 3, humps=[(.72, -.62, .46, .30)], trench=[[(.25, .62), (.95, .62), (.95, .05)]], step=.13)
    lime_line(b, [(-.95, .62), (.2, .62)])
    lime_line(b, [(-.95, .55), (-.95, -.95), (.2, -.95)])
    sods(b, (-.78, .06, -.62), 3, yaw=12)
    timbers(b, (-.42, .06, .98), 1.35, (3, 1), .15, yaw=-4)
    cairn(b, (.86, .06, 1.0), .30, .28, 10)
    shovel(b, (.70, .26, -.55), (.88, 1.28, -.38))
    mallet(b, (-.35, .12, -.05), 30, 1.4)
    return b


@model("buildings/plot_2x2.glb")
def plot_2x2():
    b = plot(102, 6, 6, humps=[(1.75, -1.2, .80, .52)], trench=[[(.4, 1.9), (2.2, 1.9), (2.2, .2)]], step=.24)
    lime_line(b, [(-2.2, 1.9), (.2, 1.9)])
    lime_line(b, [(2.2, .0), (2.2, -2.2), (-2.2, -2.2), (-2.2, 1.9)])
    sods(b, (-1.65, .06, -1.55), 5, yaw=8)
    sods(b, (-.70, .06, -1.68), 3, yaw=-14)
    timbers(b, (-1.15, .06, .95), 2.4, (4, 3, 1), .19, yaw=3)
    cairn(b, (1.05, .06, 1.02), .52, .46, 18, size=.30)
    barrow(b, (.55, .10, -.35), 14, k=1.6)
    shovel(b, (1.70, .50, -1.08), (1.92, 1.62, -.86))
    axe_block(b, (-2.35, .08, 2.42), 1.35)
    marker(b, 2.52, -2.50)
    puddle(b, -.6, -.55, .36, .20)
    return b


@model("buildings/plot_3x2.glb")
def plot_3x2():
    b = plot(103, 9, 6, humps=[(2.95, -.9, .85, .55), (-3.6, -2.0, .5, .3)], trench=[[(.8, 1.9), (3.7, 1.9), (3.7, .3)]], step=.30)
    lime_line(b, [(-3.7, 1.9), (.6, 1.9)])
    lime_line(b, [(3.7, .1), (3.7, -2.2), (-3.7, -2.2), (-3.7, 1.9)])
    lime_line(b, [(-.6, 1.8), (-.6, -2.1)])
    sods(b, (-2.7, .06, -1.55), 5, yaw=6)
    timbers(b, (-2.15, .06, .90), 2.6, (4, 3, 2), .19, yaw=-3)
    shingles(b, (-.05, .06, -1.55), 9, yaw=6)
    cairn(b, (2.05, .06, .85), .58, .48, 18, size=.30)
    barrow(b, (.85, .10, -.35), 10, k=1.6)
    shovel(b, (2.90, .55, -.78), (3.12, 1.66, -.56))
    axe_block(b, (-3.85, .08, 2.42), 1.35)
    marker(b, 4.02, -2.50)
    puddle(b, .4, .75, .40, .20)
    return b


@model("buildings/plot_3x3.glb")
def plot_3x3():
    b = plot(104, 9, 9, humps=[(2.0, 1.75, .95, .62)], trench=[[(.7, 3.2), (2.4, 3.2)], [(3.2, 2.4), (3.2, .9)]], step=.40)
    lime_line(b, [(-2.4, 3.2), (-.8, 3.2)])
    lime_line(b, [(3.2, .7), (3.2, -2.5)])
    lime_line(b, [(2.5, -3.2), (-2.5, -3.2)])
    lime_line(b, [(-3.2, -2.5), (-3.2, 2.5)])
    for x, z in ((-3.2, 3.2), (-3.2, -3.2), (3.2, -3.2), (3.2, 3.2)):
        setting_out(b, x, z, .66)
    ashlar(b, (-1.35, .06, .95), 4, 2, 2, (.56, .32, .38), yaw=4)
    ashlar(b, (-1.55, .06, -.55), 3, 2, 2, (.56, .32, .38), yaw=-5)
    sods(b, (-1.7, .06, -2.1), 5, yaw=9)
    timbers(b, (1.25, .06, -1.85), 2.7, (4, 2), .20, yaw=-3)
    cairn(b, (.95, .06, -.35), .58, .46, 16, size=.32)
    barrow(b, (.25, .10, 2.05), 96, k=1.6)
    shovel(b, (1.95, .60, 1.85), (2.18, 1.72, 2.05))
    heap(b, (2.3, .05, -.55), .55, .42, LIME)
    for z in (-.95, -1.22):
        stick(b, (-.1, .14, z + .7), (2.0, .13, z + .5), .25, .05, OLD_TIMBER, joints=2)
    marker(b, 4.02, -4.0)
    return b


@model("buildings/plot_3x4.glb")
def plot_3x4():
    b = plot(105, 9, 12, humps=[(2.8, 1.6, .95, .60)], trench=[[(.9, 4.6), (3.5, 4.6), (3.5, 2.4)]], step=.50)
    lime_line(b, [(-3.5, 4.6), (.6, 4.6)])
    lime_line(b, [(3.5, 2.2), (3.5, -4.8), (-3.5, -4.8), (-3.5, 4.6)])
    lime_line(b, [(-3.4, -.6), (3.4, -.6)])
    timbers(b, (-1.75, .06, 3.2), 2.8, (4, 3), .20, yaw=3)
    timbers(b, (-1.65, .06, -2.6), 2.6, (3, 2), .20, yaw=-4)
    ashlar(b, (1.1, .06, -2.3), 3, 2, 2, (.56, .32, .38), yaw=4)
    cairn(b, (1.45, .06, 3.35), .55, .46, 13, size=.32)
    sods(b, (-2.4, .06, .55), 5, yaw=8)
    barrow(b, (.35, .10, .75), 12, k=1.6)
    shovel(b, (2.75, .60, 1.72), (2.98, 1.70, 1.92))
    shingles(b, (-.6, .06, -3.9), 6, yaw=5)
    for x in (.05, .36):
        stick(b, (x, .14, 5.3), (x + .1, .13, 2.0), .27, .05, OLD_TIMBER, joints=2)
    puddle(b, 1.7, -.2, .5, .28)
    marker(b, 4.02, -5.5)
    return b
