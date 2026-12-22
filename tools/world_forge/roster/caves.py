"""Ways into the dark: a mossy cave, an old mine and a dragon's lair. Sculpted in metres, shown at a third of that."""
from math import cos, pi, sin

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from kit import IRON, M, OLD_TIMBER, ROPE, TIMBER, Build, mix, ragged, smoothstep, tint
from roster import model

ROCK = [M.rock(c) for c in ("#7d786b", "#716d61", "#87816f", "#68655a")]
BLACK = M.plain("#040303")
BONE = M.bone("#a3967a")
FERN = "#5b6e33"


# ---- shared with sites.py ---------------------------------------------------------------
def crag(b, at, size, colors=ROCK, *, layers=5, corners=7, narrow=.6, tilt=(0, 0, 0), lean=(0, 0), paint=None, **kw):
    """Layered bedrock: cleft sides, broken ledges. size = (x, height, z) of its foot; narrow = how much of that is left at the top.
    tilt: how its beds dip. lean: how far the top wanders (x, z). paint works in the model's own space."""
    w, h, d = size
    spin = b.rng.random() * 6
    turns = [spin + 2 * pi * (k + b.vary(.30)) / corners for k in range(corners)]
    reach = [b.rng.uniform(.84, 1.12) for _ in turns]
    marks = [0.0]
    for _ in range(layers):
        marks.append(marks[-1] + b.rng.uniform(.55, 1.45))
    marks = [m / marks[-1] * h for m in marks]
    warp = [[b.vary(.05) * h / layers * (0 < i) for _ in turns] for i in range(layers + 1)]
    rings = []
    for i, (lo, hi) in enumerate(zip(marks, marks[1:])):
        keep = 1 - (1 - narrow) * (lo / h) ** 1.2
        r = [q * keep * (1 + b.vary(.09)) for q in reach]
        if i and b.rng.random() < .6:
            r[b.rng.randrange(corners)] *= .74      # a corner that broke away
        chip = min(.09, (hi - lo) * .28)
        rings += [(lo, warp[i], r, .97), (hi - chip, warp[i + 1], r, 1.0), (hi, warp[i + 1], r, 1 - 2.2 * chip / min(w, d) / max(.3, keep))]
    rings.append((h + .02 * w, warp[-1], rings[-1][2], .45))
    verts, n = [], 3 * corners
    for y, wob, r, k in rings:
        spots = [Vector((sin(a) * q * k * w / 2, y + dy, cos(a) * q * k * d / 2)) for a, q, dy in zip(turns, r, wob)]
        off = Vector((lean[0], 0, lean[1])) * (y / h) ** 1.5
        for p, q in zip(spots, spots[1:] + spots[:1]):
            for t in (0, .36, .70):
                verts.append(p + (q - p) * t + off + (p + q).normalized() * b.vary(.012) * w * (t > 0))
    faces = [(n * i + j, n * i + (j + 1) % n, n * i + n + (j + 1) % n, n * i + n + j) for i in range(len(rings) - 1) for j in range(n)]
    tones = [min(layers - 1, i // 3) for i in range(len(rings) - 1) for _ in range(n)]
    faces += [tuple(range(n)), tuple(range(n * len(rings) - n, n * len(rings)))]
    with b.at(at, tilt):
        m = b._space[-1].copy()
        b.solid(verts, faces, [b.pick(colors, .10) for _ in range(layers)], face_colors=tones + [0, layers - 1],
                paint=paint and (lambda p, c: paint(m @ Vector(p), c)), **{"crease": 26, "dent": (.035, .45), "dirt": 1.25, **kw})


def surface(b, face=False):
    """fn(x, z) -> (point, normal) on top of everything sculpted so far: where grass, moss and rubble come to lie.
    face: look from the front instead; then fn(x, y), or fn(x, y, z) to start from z."""
    pts, tris = [], []
    for p in b.parts:
        tris += (p["corners"].reshape(-1, 3) + len(pts)).tolist()
        pts += p["pos"].tolist()
    tree = BVHTree.FromPolygons(pts, tris)

    def front(x, y, z=30):
        at, normal, *_ = tree.ray_cast(Vector((x, y, z)), Vector((0, 0, -1)))
        return at, normal

    def top(x, z):
        at, normal, *_ = tree.ray_cast(Vector((x, 30, z)), Vector((0, -1, 0)))
        return (at, normal if normal.y > 0 else -normal) if at and at.y > 0 else (Vector((x, 0, z)), Vector((0, 1, 0)))
    return front if face else top


def sod(b, top, at, reach, color="#4c4a2a", *, thick=.13, n=16):
    """Earth and turf lying over the rock like a hide: it follows ``top`` and stops where the rock breaks off."""
    x0, z0 = at
    seed, rows = b.rng.random() * 9, 5
    verts = [top(x0, z0)[0] + Vector((0, thick, 0))]
    arms = []
    for k in range(n):
        a, arm = 2 * pi * k / n, []
        r, last = 0.0, verts[0].y - thick
        for j in range(1, rows + 1):
            step = reach / rows * (1 + .35 * sin(2 * a + seed) + b.vary(.15))
            p = top(x0 + sin(a) * (r + step), z0 + cos(a) * (r + step))[0]
            if last - p.y > .32:        # the edge: hang over it a little
                p = Vector((x0 + sin(a) * (r + .04), last - .06, z0 + cos(a) * (r + .04)))
            else:
                r, last = r + step, p.y
            arm.append(p + Vector((0, thick * (1 - (j / rows) ** 3) - .03, 0)))
        arms.append(arm)
    verts += [arms[k][j] for j in range(rows) for k in range(n)]
    faces = [(0, 1 + k, 1 + (k + 1) % n) for k in range(n)]
    faces += [(1 + j * n + k, 1 + j * n + n + k, 1 + j * n + n + (k + 1) % n, 1 + j * n + (k + 1) % n) for j in range(rows - 1) for k in range(n)]
    b.solid(verts, faces, M.earth(color), crease=75, dent=(.03, .3), dirt=1.3)
    for k in range(n):
        for j in (2, 4):
            if b.rng.random() < .75:
                b.tuft(arms[k][j], .30 * b.rng.uniform(.7, 1.2), b.rng.choice(("#66733a", "#75763f", "#58662f")), spray=b.rng.choice(("grass", "moss")), n=2, wide=1.5)


def fern(b, at, size=.7, n=7, color=FERN):
    """Fronds arching out of one crown."""
    spin = b.rng.random() * 6
    for k in range(n):
        a = spin + 2 * pi * k / n + b.vary(.3)
        out = Vector((sin(a), 0, cos(a)))
        s = size * b.rng.uniform(.75, 1.15)
        b.card("fern", Vector(at) + out * .03, out * b.rng.uniform(.45, .9) + Vector((0, 1, 0)), s * .52, s, tint(M.plain(color), b.rng.uniform(.8, 1.2)),
               face=Vector((0, .9, 0)) - out * .5, normal=out * .5 + Vector((0, 1, 0)), curl=s * .30, sway=.5, reach=.3)


def overgrow(b, count, area, *, where=lambda p, n: n.y > .75 and p.y > .3, size=.34, sprays=("moss", "grass"), color="#66733a"):
    """Tufts rooted wherever the rock is level enough. area = (x0, z0, x1, z1)."""
    top = surface(b)
    for _ in range(count * 12):
        p, n = top(b.rng.uniform(area[0], area[2]), b.rng.uniform(area[1], area[3]))
        if where(p, n):
            b.tuft(p - n * .03, size * b.rng.uniform(.6, 1.3), color, spray=b.rng.choice(sprays), n=2, wide=1.4)
            count -= 1
            if not count:
                return


def skull(b, at, size=.24, *, rot=(0, 0, 0), color=BONE):
    """An old human skull, looking to its +Z. size: half its height."""
    dark = M.plain("#15100b")
    with b.at(at, rot, size):
        b.ball((0, .25, -.18), (.72, .74, .88), color, sides=11, rows=7, dent=(.05, .6))
        b.box((0, -.42, .42), (.78, .62, .60), color, bevel=.14, taper=(1.25, 1.2))
        b.box((0, -.80, .50), (.62, .22, .44), tint(color, .8), bevel=.08)
        for s in (-1, 1):
            b.ball((s * .30, .06, .58), (.21, .20, .20), dark, sides=7, rows=5, ao=0, dirt=0)
            b.ball((s * .56, -.12, .34), (.16, .13, .26), color, sides=6, rows=4)
        b.box((0, -.22, .70), (.15, .24, .12), dark, bevel=.02, taper=(.4, 1), dirt=0)


def maw(b, outline, z, *, thick=.10):
    """The black inside a hole: nothing to be seen in there."""
    b.plate(outline, thick, BLACK, at=(0, 0, z - thick / 2), bevel=0, dirt=0, ao=0, edge=0)


def apron(b, reach, back, color="#5c4f3d", *, lift=.09, dark=.75, rim="#574733"):
    """Trodden or burnt ground in front of a hole at z = ``back``: ragged at its rim, black where it runs in.
    reach: (x, z) metres. dark: how far out the blackness comes."""
    n, rows, seed = 30, 5, b.rng.random() * 9
    verts = [(0, lift, back)]
    for j in range(1, rows + 1):
        for k in range(n):
            a = 2 * pi * k / n
            r = j / rows * (1 - .22 * ragged(k / n, 11, seed)) * (1 + .10 * sin(3 * a + seed))
            out = max(0.0, cos(a)) * reach[1] + max(0.0, -cos(a)) * .35
            verts.append((sin(a) * r * reach[0], lift * (1 - (j / rows) ** 2.2) + b.vary(.012) - .035 * (j == rows), back + r * out))
    faces = [(0, 1 + k, 1 + (k + 1) % n) for k in range(n)]
    faces += [(1 + j * n + k, 1 + j * n + n + k, 1 + j * n + n + (k + 1) % n, 1 + j * n + (k + 1) % n) for j in range(rows - 1) for k in range(n)]
    faces.append(tuple(range(1 + (rows - 1) * n, 1 + rows * n)))

    def shade(p, c):
        c = mix(c, rim, smoothstep(.55, 1.0, ((p[0] / reach[0]) ** 2 + ((p[2] - back) / reach[1]) ** 2) ** .5))
        return mix(c, BLACK, smoothstep(dark, .08, p[2] - back))
    b.solid(verts, faces, M.earth(color), crease=80, dirt=.4, paint=shade)


def heap(b, at, r, h, color="#5a4c3a", *, stones=(), count=0, size=.2, squash=1.0):
    """Tipped earth or spoil with loose stones on it. stones: a palette, or several to choose from."""
    lump = b.rng.random() * 9
    with b.at(at):
        b.body([(y * h, k * r, k * r * squash) for y, k in ((-.25, 1.06), (.05, .98), (.32, .76), (.62, .46), (.86, .22), (1.0, .06))], M.earth(color), sides=15,
               shape=lambda a, t: 1 + .10 * sin(2 * a + lump) + .08 * sin(5 * a + 2 * lump), dent=(.07 * r, .45 * r), crease=70)
        for _ in range(count):
            a, q = b.rng.random() * 2 * pi, b.rng.random() ** .6 * 1.05
            b.boulder((sin(a) * q * r, h * max(0, 1 - q) ** 1.15 - .02, cos(a) * q * r * squash), size * b.rng.uniform(.5, 1.3), b.pick(b.rng.choice(stones) if stones else ROCK), faces=6, detail=0)


def pickaxe(b, foot, head, size=.34, *, way=(1, 0, 0)):
    """A pick from the end of its handle to its head. way: where its long point looks."""
    foot, head, way = Vector(foot), Vector(head), Vector(way).normalized()
    b.beam(foot, head + (head - foot).normalized() * .06, OLD_TIMBER, size=(.075, .06), bow=.02)
    down = (foot - head).normalized()
    b.tube([head + way * size * 1.35 + down * size * .42, head + way * size * .7 + down * .06, head, head - way * size * .6 + down * .05, head - way * size * 1.05 + down * size * .22],
           [.012, .045, .062, .048, .030], IRON, sides=5, per=2, crease=30)


# ---- the cave ---------------------------------------------------------------------------
@model("buildings/poi_cave_entrance.glb")
def cave_entrance():
    b = Build(4)

    def gloom(p, c):        # rock darkens towards the hole
        return mix(c, BLACK, smoothstep(1.25, .45, p.z) * smoothstep(1.75, 1.15, abs(p.x)) * smoothstep(3.0, 2.3, p.y))
    beds = (6, 0, -8)       # every bed in this hill dips the same way
    crag(b, (-.1, -.4, -1.6), (5.4, 3.1, 2.7), layers=4, corners=9, narrow=.50, tilt=beds)
    crag(b, (-2.0, -.4, .0), (2.1, 3.2, 2.5), layers=4, corners=6, narrow=.42, tilt=beds, lean=(.35, -.5), paint=gloom)
    crag(b, (2.05, -.4, -.1), (2.0, 2.5, 2.6), layers=3, corners=6, narrow=.50, tilt=beds, lean=(-.3, -.4), paint=gloom)
    crag(b, (.05, 1.95, .05), (3.5, 1.15, 2.1), layers=2, corners=7, narrow=.55, tilt=(13, 0, -9), lean=(-.2, -.4), paint=gloom)
    crag(b, (-1.1, 2.3, -1.1), (2.3, 1.2, 1.9), layers=2, corners=6, narrow=.45, tilt=beds)
    maw(b, [(-1.35, -.2), (1.1, -.2), (1.4, 1.6), (.8, 2.5), (-.6, 2.6), (-1.4, 1.9)], .45)
    apron(b, (1.5, 2.0), .42)
    # Fallen blocks at the hill's foot.
    for x, z, s in ((-2.30, 1.25, 1.05), (-1.45, 1.60, .60), (1.70, 1.35, .95), (2.55, 1.0, 1.0), (1.22, .85, .50), (1.35, 2.05, .34), (-2.1, 2.2, .36), (2.5, -.7, 1.0), (-2.5, -1.0, 1.0), (-.95, 2.35, .22), (2.2, 2.3, .26)):
        b.boulder((x, -.03, z), (s * 1.25, s * b.rng.uniform(.75, 1.05), s), b.pick(ROCK), faces=12, detail=2 if s > .9 else 1, dirt=1.3)
    b.boulder((1.42, 1.35, .55), (.75, .95, .8), b.pick(ROCK), faces=11, dirt=1.3)
    # Sod on the hill, and the thorn tree that holds it together.
    top = surface(b)
    for x, z, s in ((.65, -.45, 1.0), (-1.05, -1.1, .95), (1.5, -1.6, 1.0), (-.2, -2.1, .9), (2.0, .1, .7), (-2.0, .1, .6)):
        sod(b, top, (x, z), s)
    top = surface(b)
    foot = top(.70, -.35)[0]
    bark = "#5d5040"
    b.trunk([(foot - Vector((0, .15, 0)), .17), (foot + Vector((-.10, .28, .05)), .13), (foot + Vector((-.30, .55, .0)), .10)], bark, roots=4, sides=8)
    tips = []
    for way, ln in (((-1, .15, .3), .75), ((-.5, .35, -.5), .6), ((.7, .35, .3), .6), ((-.2, .2, .9), .5)):
        tips += b.bough(foot + Vector((-.27, .48, 0)), way, ln, .060, bark, depth=1, forks=2, bend=.45, rise=.05, sides=5)
    b.leaves(tips, "ash", .50, "#6b7640", per=3, colors=["#6b7640", "#7d7f48", "#5b6836"], spread=.16, deep=.3)
    for x, hang, thick in ((-.75, .75, .07), (-.30, .5, .05), (.12, 1.15, .085), (.55, .6, .055), (1.02, 1.4, .09)):
        pts = []                # each root creeps to the lip of the rock, then hangs down over the hole
        for t in np.linspace(.05, 1, 14):
            p = top(foot.x + (x - foot.x) * t ** .7 + .07 * sin(9 * t + 20 * x), foot.z + 2.2 * t)[0]
            if p.y < 1.9:
                break
            pts.append(p + Vector((0, thick * .45, 0)))
        lip = pts[-1] + Vector((b.vary(.05), -.16, .10))
        pts = pts[::3] + [lip, lip + Vector((b.vary(.16), -hang * .5, b.vary(.05))), lip + Vector((b.vary(.30), -hang, b.vary(.08)))]
        b.tube(pts, np.interp(np.linspace(0, 1, len(pts)), (0, .6, 1), (thick, thick * .6, .008)).tolist(), M.bark("#6b5d4b"), sides=5, per=3, crease=75)
    overgrow(b, 90, (-2.6, -2.6, 2.6, 1.0), size=.30, where=lambda p, n: n.y > .7 and p.y > 1.2)
    overgrow(b, 14, (-2.8, -1.0, 2.8, 2.0), where=lambda p, n: n.y > .7 and .3 < p.y < 1.6)
    for x, z, s in ((-1.35, 1.35, .75), (1.55, 1.0, .70), (-2.75, .5, .7), (2.75, .3, .6), (-2.2, 1.75, .55), (.9, 1.6, .42)):
        fern(b, (x, .0, z), s)
    for x, z in ((-1.4, -.2), (1.9, -.3), (-.4, -.9)):
        fern(b, top(x, z)[0], .55, n=6)
    # Somebody went in: their lantern and rope are still here. So is somebody who came before them.
    p = (-1.10, .24, 1.72)
    b.slab((p[0], -.03, p[2]), (.62, .24, .50), b.pick(ROCK))
    b.lantern((p[0], .24 + .19, p[2]), .36)
    b.beam((.62, -.2, 2.30), (.70, .62, 2.36), OLD_TIMBER, size=(.11, .11))
    b.ring((.67, .34, 2.34), .075, .028, ROPE, sides=9, tube=5)
    b.tube([(.62, .34, 2.30), (.42, .07, 2.02), (.22, .10, 1.75), (.30, .12, 1.4), (.12, .13, 1.0), (.10, .13, .6)], .028, ROPE, sides=5)
    skull(b, (1.02, .19, 1.82), .20, rot=(-12, -28, 14))
    b.tube([(.72, .05, 2.02), (.98, .05, 2.15), (1.22, .06, 2.12)], [.045, .028, .045], BONE, sides=5)
    b.tufts([(-2.7, 1.9), (-.9, 2.6)], 7, .34)
    b.tufts([(1.0, 2.5), (2.8, 1.7)], 7, .34)
    return b


# ---- the mine ---------------------------------------------------------------------------
BROWN_ROCK = [M.rock(c) for c in ("#7d6c57", "#6e5f4e", "#877660", "#64574a")]
ORE = [M.metal(c) for c in ("#c39544", "#a9803a")]


def rails(b, path, gauge=.62):
    """Cart track along [(x, z), ...]: worn iron on sleepers half sunk in the mud."""
    pts = [Vector((x, 0, z)) for x, z in path]
    fine = [p + (q - p) * t for p, q in zip(pts, pts[1:]) for t in (0, .5)] + [pts[-1]]
    track = []
    for k, p in enumerate(fine):
        way = (fine[min(k + 1, len(fine) - 1)] - fine[max(k - 1, 0)]).normalized()
        side = Vector((way.z, 0, -way.x))
        w = gauge * b.rng.uniform(.74, .92)
        b.beam(p - side * w + Vector((0, .035, 0)), p + side * w + way * b.vary(.07) + Vector((0, .035, 0)), OLD_TIMBER, size=(.15, .10), face=(0, 1, 0))
        track.append((p, side))
    for s in (-1, 1):
        for (p, a), (q, c) in zip(track, track[1:]):
            b.beam(p + a * s * gauge / 2 + Vector((0, .115, 0)), q + c * s * gauge / 2 + Vector((0, .115, 0)), IRON, size=(.055, .065), face=(0, 1, 0), bow=0, wear=.004)


def ore_cart(b, at, yaw, tip=0):
    """An iron-bound tub on four wheels, heaped with ore."""
    with b.at(at, (0, yaw, tip)):
        b.box((0, .30, 0), (.58, .12, 1.20), b.pick(TIMBER), cuts=1, dent=(.01, .2))
        for s in (-1, 1):
            for z in (-.38, .38):
                b.lathe([(.05, -.05), (.19, -.045), (.205, -.02), (.165, .0), (.165, .035), (.05, .05)], IRON, center=(s * .34, .19, z), rot=(0, 0, -90 * s), sides=12)
        for yaw_, wide, out, flare in ((0, .86, .60, 8), (180, .86, .60, 8), (90, 1.22, .40, 10), (270, 1.22, .40, 10)):
            with b.at((0, .38, 0), (0, yaw_, 0)), b.at((0, 0, out), (flare, 0, 0)):
                b.planks(wide, .66, TIMBER, board=.20, thick=.05, across=True, uneven=.015)
                b.box((0, .645, .04), (wide + .08, .07, .10), IRON, bevel=.01, cuts=1, dent=(.012, .2))
                for x in (-1, 1):
                    b.box((x * (wide / 2 - .02), .32, .055), (.10, .66, .035), IRON, bevel=.008)
        b.box((0, .72, 0), (.80, .30, 1.16), M.earth("#40362c"), bevel=.05)
        for _ in range(20):
            x, z = b.vary(.30), b.vary(.46)
            b.boulder((x, .84 + .14 * (1 - abs(x) * 2) * (1 - abs(z)), z), b.rng.uniform(.17, .34), b.pick(BROWN_ROCK), faces=7, detail=0)
        for _ in range(9):
            x, z = b.vary(.30), b.vary(.45)
            b.boulder((x, 1.0 + .12 * (1 - abs(x) * 2), z), b.rng.uniform(.07, .13), b.pick(ORE), faces=6, detail=0, dirt=.2)


@model("buildings/poi_mine_entrance.glb")
def mine_entrance():
    b = Build(9)

    def gloom(p, c):
        return mix(c, BLACK, smoothstep(1.10, .55, p.z) * smoothstep(1.45, 1.05, abs(p.x)) * smoothstep(3.1, 2.7, p.y))
    beds = (4, 0, 9)
    crag(b, (.1, -.4, -1.6), (5.6, 3.6, 2.7), BROWN_ROCK, layers=5, corners=9, narrow=.58, tilt=beds, dirt=.9)
    crag(b, (-2.0, -.4, -.1), (2.1, 3.3, 2.5), BROWN_ROCK, layers=4, corners=6, narrow=.45, tilt=beds, lean=(.35, -.5), dirt=.9)
    crag(b, (2.0, -.4, -.15), (2.1, 3.7, 2.4), BROWN_ROCK, layers=4, corners=6, narrow=.45, tilt=beds, lean=(-.25, -.6), dirt=.9)
    crag(b, (.8, 2.4, -1.5), (3.0, 1.2, 2.0), BROWN_ROCK, layers=2, corners=6, narrow=.50, tilt=beds, dirt=.9)
    crag(b, (-1.1, 2.2, -1.1), (2.0, 1.1, 1.8), BROWN_ROCK, layers=2, corners=5, narrow=.50, tilt=beds, dirt=.9)
    for x, y, z, s in ((-1.75, 1.6, .75, .95), (-1.9, .6, .95, 1.1), (1.8, .5, .95, 1.1), (1.75, 1.6, .70, 1.0), (-1.55, 2.5, .3, .8), (1.6, 2.6, .2, .9)):
        b.boulder((x, y - s * .4, z), (s, s * b.rng.uniform(.8, 1.0), s), b.pick(BROWN_ROCK), faces=12, detail=1)      # packed round the timbers
    maw(b, [(-1.12, -.2), (1.12, -.2), (1.05, 2.75), (-1.05, 2.75)], .55)
    apron(b, (1.5, 2.3), .52, "#54473a")

    # The portal: two sets of heavy timber with boards driven behind them, and a plank hood over all.
    for z, t in ((1.25, .42), (.62, .34)):
        for s in (-1, 1):
            b.beam((s * 1.34, -.25, z + .04), (s * 1.16 + b.vary(.03), 2.76, z), TIMBER if z > 1 else [mix(c, "#000000", .55) for c in TIMBER], size=(t, t), wear=.03, bow=.012)
        b.beam((-1.78, 2.92, z), (1.74, 2.98 + b.vary(.05), z + .02), TIMBER, size=(t, t * 1.02), wear=.03, bow=.015)
    for s in (-1, 1):
        b.beam((s * 1.20, 2.05, 1.27), (s * .62, 2.76, 1.27), OLD_TIMBER, size=(.17, .15))
        with b.at((s * 1.40, 0, .92), (0, 90 * s, 0)):
            b.planks(.62, 2.75, OLD_TIMBER, board=.21, thick=.07, uneven=.10)
        b.beam((s * 2.30, -.2, 1.55), (s * 1.42, 1.95, 1.30), OLD_TIMBER, size=(.19, .19), bow=.03)
    ridge, eave, front, back = 4.12, 3.12, 1.85, .05
    b.slope((-1.62, eave, back), (-1.62, eave - .04, front), (0, ridge, front - .05), (0, ridge + .05, back), kind="plank", size=(.27, 9), sag=.10, missing=.10)
    b.slope((1.62, eave - .02, front), (1.62, eave, back), (0, ridge + .05, back), (0, ridge, front - .05), kind="plank", size=(.27, 9), sag=.10, missing=.0)
    b.ridge((0, ridge + .06, front + .02), (0, ridge + .09, back), kind="plank", size=.20)
    for s in (-1, 1):
        b.beam((s * 1.72, eave - .14, front - .10), (s * -.10, ridge + .06, front - .10), TIMBER, size=(.16, .22), face=(0, 0, 1))
    b.beam((0, 2.98, 1.62), (0, ridge - .05, 1.66), TIMBER, size=(.19, .19))
    b.beam((-1.0, 3.42, 1.70), (1.0, 3.46, 1.70), OLD_TIMBER, size=(.15, .12))
    # The mark of the mine: crossed picks on a board that has lost a chain.
    with b.at((.02, 2.60, 1.62), (0, 0, -7)):
        b.planks(.98, .52, [M.wood("#77634a"), M.wood("#6b5842")], board=.18, thick=.05, across=True, uneven=.02)
        for s in (-1, 1):
            b.beam((-.30 * s, .08, .09), (.22 * s, .42, .09), IRON, size=(.05, .035), bow=0)
            b.tube([(.06 * s, .44, .10), (.22 * s, .42, .11), (.33 * s, .28, .10)], [.012, .034, .012], IRON, sides=5, per=2)
        b.tube([(-.42, .50, .03), (-.40, .84, .02)], .016, IRON, sides=4, per=1)

    rails(b, [(0, .55), (0, 1.35), (.10, 1.9), (.48, 2.42), (1.15, 2.78)])
    ore_cart(b, (.72, .12, 2.42), 58, 0)
    # Spoil, with something in it worth digging for.
    heap(b, (-1.98, 0, 1.75), 1.02, .92, "#5b4d3c", stones=[BROWN_ROCK], count=42, size=.27)
    top = surface(b)
    for _ in range(26):
        p, n = top(-2.05 + b.vary(.75), 2.05 + b.vary(.65))
        if p.y < 1.2:           # not on the hood
            b.boulder(p - n * .02, b.rng.uniform(.06, .14), b.pick(ORE), faces=6, detail=0, dirt=.2)
    p = top(-1.80, 1.85)[0]
    pickaxe(b, p + Vector((.62, .95, .55)), p + Vector((.02, .10, 0)), .40, way=(.8, -.7, .1))
    for x, y, z, r in ((-1.52, 2.44, 1.52, .34), (1.62, 1.62, 1.58, .34)):
        b.beam((x, y + .36, z - .30), (x, y + .37, z + .06), IRON, size=(.04, .04), bow=0)
        b.lantern((x, y, z), r, hang=.06)
    # Broken boards, a barrel, blocks that came down.
    b.barrel((2.28, 0, 1.75), .27, .72)
    b.crate((2.45, 0, 1.12), (.5, .42, .5), rot=(0, 24, 0))
    for a, c in (((-1.05, .03, 2.65), (.10, .08, 2.92)), ((-.95, .10, 2.90), (-.05, .05, 2.45)), ((1.75, .02, 1.95), (1.60, 1.35, 1.36)), ((2.0, .02, 2.45), (2.75, .09, 2.15))):
        b.beam(a, c, OLD_TIMBER, size=(.22, .05), face=(0, 1, .4), bow=.03)
    for x, z, s in ((-2.7, .9, .6), (2.8, .75, .6), (-1.45, 2.65, .3), (1.55, 2.9, .22), (2.75, -1.0, .8), (-2.75, -.8, .7), (-.55, 2.1, .17), (.75, 1.6, .2)):
        b.boulder((x, -.03, z), (s * 1.2, s * .85, s), b.pick(BROWN_ROCK), faces=10, detail=1 if s > .5 else 0)
    top = surface(b)
    for x, z, s in ((.9, -1.7, 1.0), (-1.0, -1.5, .8), (2.1, -.5, .6), (-2.1, -.6, .6)):
        sod(b, top, (x, z), s, "#54492f")
    overgrow(b, 30, (-2.7, -2.6, 2.7, .0), color="#75753f")
    b.tufts([(-2.9, 2.0), (-2.6, 2.7), (-1.3, 2.95)], 7, .32)
    b.tufts([(1.9, 2.8), (2.9, 2.2)], 6, .32)
    return b


# ---- the dragon -------------------------------------------------------------------------
BURNT = [M.rock(c) for c in ("#47413c", "#3a3532", "#524a43", "#2f2b29")]
FANG = [M.bone(c) for c in ("#9c8e72", "#897a60", "#a6997d")]
GOLD = [M.metal(c) for c in ("#d3a03c", "#c08b2e", "#e0b454")]
EMBER = M.glass("#c9481c")        # red glass never goes out


def fang(b, root, tip, r, colors=FANG, *, curve=(0, 0, 0), **kw):
    """A tooth of stone: cleft, tapering, a little crooked."""
    root, tip = Vector(root), Vector(tip)
    spin = b.rng.random() * 6
    pts = [(tuple(root + (tip - root) * t + Vector(curve) * sin(pi * t)), r * k) for t, k in ((0, 1), (.3, .82), (.62, .50), (.86, .22), (1, .02))]
    b.limb(pts, b.pick(colors), sides=7, crease=28, shape=lambda a, t: 1 + .13 * sin(3 * a + spin) + b.vary(.05),
           **{"dirt": .7, "dent": (.05 * r, r), "fade": (.62, 1.1) if tip.y > root.y else (1.1, .62), **kw})


def gold_heap(b, at, r, h, coins):
    """Coins past counting, with better things sticking out."""
    with b.at(at):
        def on(a, q):
            return Vector((sin(a) * q * r * (1 + .16 * sin(2 * a + 1)), h * max(0.0, 1 - q) ** 1.1 * (1 + .16 * sin(3 * a)), cos(a) * q * r))
        verts = [on(2 * pi * k / 16, q) + Vector((b.vary(.03), b.vary(.035), b.vary(.03))) for q in (1.08, .85, .6, .35, .12) for k in range(16)]
        b.solid(verts, [(16 * j + k, 16 * j + (k + 1) % 16, 16 * j + 16 + (k + 1) % 16, 16 * j + 16 + k) for j in range(4) for k in range(16)] + [tuple(range(64, 80))], M.metal("#8a6223"), crease=20, dirt=.5)
        for _ in range(coins):
            a, q = b.rng.random() * 2 * pi, b.rng.random() ** .45 * 1.25
            b.lathe([(.075, 0), (.075, .024)], b.pick(GOLD, .22), center=on(a, q) + Vector((0, .015, 0)), rot=(b.vary(38), b.vary(40), b.vary(38)), sides=6, dirt=.15)
        # A cup, a crown, a sword and the corner of a chest.
        b.lathe([(.10, 0), (.10, .02), (.025, .05), (.025, .14), (.09, .20), (.11, .32), (.095, .32), (.07, .22)], GOLD[2], center=on(.5, .55), rot=(18, 0, 24), sides=9, dirt=.15)
        b.ring(on(-.7, .42) + Vector((0, .10, 0)), .15, .016, GOLD[0], rot=(24, 0, -16), sides=12, tube=4, height=.10, dirt=.1)
        with b.at(on(2.2, .15) - Vector((0, .1, 0)), (-14, 30, 22)):
            b.beam((0, 0, 0), (0, .62, 0), M.metal("#9aa0a2"), size=(.085, .022), bow=0)
            b.beam((-.17, .62, 0), (.17, .62, 0), GOLD[0], size=(.05, .05), bow=0)
            b.beam((0, .62, 0), (0, .86, 0), M.leather("#4b3323"), size=(.045, .045), bow=0)
        with b.at(on(-1.3, .62), (12, 35, 14)):
            b.box((0, .12, 0), (.52, .34, .36), b.pick(TIMBER), bevel=.02)
            for x in (-.17, .17):
                b.box((x, .12, 0), (.06, .36, .38), IRON, bevel=.006)


def fire_basket(b, at, h=1.25):
    """An iron cresset on three legs, full of burning wood."""
    with b.at(at, (b.vary(3), b.rng.random() * 120, b.vary(3))):
        for k in range(3):
            a = 2 * pi * k / 3
            b.beam((.42 * sin(a), -.1, .42 * cos(a)), (-.05 * sin(a), h * .80, -.05 * cos(a)), IRON, size=(.055, .055), bow=0, wear=.006)
        b.ring((0, h * .42, 0), .19, .018, IRON, sides=10, tube=4)
        for y, r in ((h * .78, .20), (h * .92, .29), (h * 1.06, .34)):
            b.ring((0, y, 0), r, .022, IRON, sides=12, tube=4, height=.05)
        for k in range(8):
            a = 2 * pi * k / 8
            b.tube([(.16 * sin(a), h * .74, .16 * cos(a)), (.29 * sin(a), h * .92, .29 * cos(a)), (.36 * sin(a), h * 1.13, .36 * cos(a))], .020, IRON, sides=4, per=1)
        b.lathe([(.12, h * .76), (.22, h * .84), (.27, h * .94), (.10, h * 1.0)], EMBER, sides=8, ao=.3)
        for k in range(9):
            a = b.rng.random() * 6
            b.log((.22 * sin(a), h * .92, .22 * cos(a)), (-.16 * sin(a + .5), h * 1.12 + b.vary(.05), -.16 * cos(a + .5)), .05, "#1d1815", cut="#2a1b12", sides=5)
        b.fire((0, h * 1.02, 0), "basket")


def knight_errant(b, at):
    """What is left of the last one who came: a scorched shield, a helmet and a bent sword."""
    steel, red = M.metal("#6d6f70"), M.wood("#5b2720")
    with b.at(at, (0, 20, 0)):
        with b.at((-.45, .16, .05), (-58, 25, 0)):
            b.plate([(-.34, .36), (0, .42), (.34, .36), (.33, .0), (.20, -.28), (0, -.46), (-.20, -.28), (-.33, .0)], .05, red, bevel=.01, dome=.03, dent=(.02, .2))
            b.box((0, -.02, .055), (.07, .78, .03), M.wood("#8a8172"), bevel=.004)
            b.box((0, .12, .055), (.60, .07, .03), M.wood("#8a8172"), bevel=.004)
        b.lathe([(.18, 0), (.20, .12), (.19, .24), (.12, .36), (.02, .42)], steel, center=(.30, .03, .10), rot=(38, 0, -58), sides=11, dent=(.015, .1), cap_color=BLACK)
        b.tube([(.05, .05, -.35), (.45, .05, -.32), (.80, .07, -.42), (.98, .10, -.62)], [.045, .042, .034, .006], steel, sides=4, per=2, crease=20)
        b.beam((.02, .06, -.52), (.06, .06, -.17), steel, size=(.05, .05), bow=0)


def great_skull(b, at, size, *, rot=(0, 0, 0)):
    """The skull of some horned giant the dragon ate. Looks to its +Z; size: half its length."""
    c, dark = M.bone("#a89c82"), M.plain("#0e0b08")
    with b.at(at, rot, size):
        b.limb([((0, .42, -.82), (.30, .26)), ((0, .52, -.58), (.46, .40)), ((0, .54, -.22), (.52, .40)), ((0, .44, .12), (.40, .30)), ((0, .32, .50), (.29, .22)), ((0, .25, .84), (.24, .17)), ((0, .20, .98), (.13, .10))],
               c, sides=12, square=2.6, front=(0, 1, 0), dent=(.05, .35), crease=40)
        for s in (-1, 1):
            b.limb([((s * .40, .66, .16), .07), ((s * .47, .72, -.10), .12), ((s * .48, .60, -.40), .10), ((s * .42, .45, -.60), .05)], c, sides=6, dent=(.02, .2))
            b.ball((s * .40, .52, -.04), (.15, .15, .20), dark, sides=8, rows=5, dirt=0, ao=0)
            b.ball((s * .13, .38, .84), (.055, .08, .12), dark, sides=6, rows=4, dirt=0, ao=0)
            b.tube([(s * .38, .74, -.42), (s * .74, .98, -.55), (s * 1.02, .98, -.22), (s * 1.06, .80, .18)], [.15, .125, .085, .012], M.bone("#5c5041"), sides=8, per=3, dent=(.012, .09))
            for i in range(6):
                z = .80 - i * .16
                b.limb([((s * (.19 + .035 * i), .20, z), .042), ((s * (.20 + .035 * i), .0 + .02 * i, z + .02), .008)], tint(c, .92), sides=5)
            b.limb([((s * .36, .20, -.52), .10), ((s * .33, .05, .0), .085), ((s * .16, .03, .80), .06)], tint(c, .8), sides=6, dent=(.02, .2))


def ribcage(b, path, ribs, height, spread, color="#a39578"):
    """Ribs standing out of the ground along a buried spine, [(x, y, z), ...]."""
    spine = [Vector(p) for p in path]
    for i in range(ribs):
        t = i / (ribs - 1) * (len(spine) - 1)
        k = min(int(t), len(spine) - 2)
        p, way = spine[k].lerp(spine[k + 1], t - k), (spine[k + 1] - spine[k]).normalized()
        side = Vector((way.z, 0, -way.x))
        big = .60 + .40 * sin(pi * (i + .6) / ribs)
        b.ball(p, (.17, .15, .13), M.bone(color), sides=7, rows=5, dent=(.02, .1))
        for s in (-1, 1):
            broken = .55 if b.rng.random() < .22 else 1.0
            pts = [p, p + side * s * spread * .62 * big + Vector((0, height * .26 * big, 0)), p + side * s * spread * big + Vector((0, height * .62 * big, 0)),
                   p + side * s * spread * .80 * big + Vector((0, height * .92 * big, 0)), p + side * s * spread * .30 * big + Vector((0, height * 1.04 * big, 0))]
            pts = [q + way * b.vary(.05) for q in pts[:5 if broken == 1 else 3]]
            b.tube(pts, [.085, .10, .09, .07, .03][:len(pts)], b.pick(M.bone(color)), sides=6, per=3)


@model("buildings/poi_dragon_cave.glb", ao_reach=1.1)
def dragon_cave():
    b = Build(16)

    def scorch(p, c):       # black in the hole, sooty round it, ashen on the heights
        p = Vector(p)
        c = mix(c, "#6a635b", .45 * smoothstep(2.5, 6.0, p.y))
        c = mix(c, "#15110f", .8 * smoothstep(3.4, 1.9, abs(p.x)) * smoothstep(5.0, 3.6, p.y) * smoothstep(.2, 1.2, p.z))
        return mix(c, BLACK, smoothstep(1.7, .9, p.z) * smoothstep(-.8, .2, p.z) * smoothstep(2.6, 1.9, abs(p.x)) * smoothstep(4.4, 3.6, p.y))
    old = dict(dirt=.35, paint=scorch)
    beds = (7, 0, 5)
    crag(b, (0, -.4, -2.1), (8.2, 4.9, 4.2), BURNT, layers=6, corners=11, narrow=.50, tilt=beds, **old)
    crag(b, (-3.0, -.4, .1), (2.7, 4.5, 3.7), BURNT, layers=6, narrow=.40, tilt=beds, lean=(.5, -.8), **old)
    crag(b, (3.05, -.4, .0), (2.6, 4.0, 3.8), BURNT, layers=5, narrow=.42, tilt=beds, lean=(-.4, -.8), **old)
    crag(b, (.05, 3.35, .35), (5.4, 1.6, 3.2), BURNT, layers=3, corners=9, narrow=.55, tilt=(13, 0, 4), **old)
    # Splintered spires, sweeping back like horns.
    for x, y, z, r, h, lx, lz in ((-2.2, 2.6, -.9, .85, 4.3, -.9, -.8), (2.2, 2.4, -1.0, .80, 3.7, .9, -.7), (-1.1, 3.4, -1.6, .55, 2.4, -.3, -.6), (.75, 3.4, -1.4, .60, 2.9, .3, -.7), (0, 3.6, -.6, .40, 1.6, .1, -.5),
                                  (-3.75, -.3, 1.2, .50, 2.7, -.45, -.2), (3.8, -.3, 1.1, .50, 2.3, .4, -.2), (-3.9, -.3, .1, .55, 3.7, -.35, -.4), (4.0, -.3, -.2, .55, 3.3, .3, -.5), (-3.2, -.3, 1.9, .34, 1.3, -.2, .1), (3.3, -.3, 1.8, .36, 1.5, .2, .1)):
        fang(b, (x, y, z), (x + lx, y + h, z + lz), r, BURNT, curve=(-lx * .30, 0, -lz * .30), **old)
    maw(b, [(-1.9, -.2), (1.9, -.2), (2.2, 2.3), (1.4, 3.8), (-1.4, 3.9), (-2.3, 2.5)], .95)
    # Ground burnt black, still hot in its cracks.
    apron(b, (4.0, 3.5), .92, "#26211e", lift=.10, rim="#3b3027", dark=.9)
    for path in (((-.2, 1.9), (-.55, 2.4), (-.35, 2.9), (-.8, 3.5), (-.7, 3.9)), ((-.55, 2.4), (-1.15, 2.6), (-1.5, 3.05)), ((-.35, 2.9), (.25, 3.15), (.45, 3.6)), ((1.5, 2.3), (1.2, 2.75), (1.55, 3.2), (1.35, 3.6)), ((1.2, 2.75), (.75, 2.7))):
        n = len(path)
        b.tube([(x + b.vary(.05), .085 - .045 * (z - 1.9) / 2, z) for x, z in path], [.045 * (1 - .75 * i / n) for i in range(n)], EMBER, sides=4, per=3)

    # Fangs.
    for x, ln, r in ((-1.65, 1.05, .24), (-1.05, 1.75, .33), (-.42, .85, .20), (.25, 1.0, .22), (.92, 1.85, .34), (1.60, 1.15, .25)):
        z = 1.62 - .10 * abs(x)
        fang(b, (x, 3.55, z - .45), (x * .93 + b.vary(.08), 3.10 - ln, z + .10), r * b.rng.uniform(.95, 1.2), curve=(0, 0, .16))
    for x, z, ln, r in ((-1.80, 1.75, 1.15, .28), (-1.25, 2.0, .65, .20), (1.35, 1.95, .75, .21), (1.85, 1.70, 1.25, .30)):
        fang(b, (x, -.1, z), (x * .86, ln, z + .10), r)

    gold_heap(b, (.30, .02, 1.45), 1.05, .62, 230)
    for x, z, s in ((-2.15, 1.65, .8), (2.3, 1.6, .7), (-1.55, 1.25, .5), (1.75, 1.2, .45), (-2.7, 2.4, .5), (3.3, 2.3, .45), (.1, 3.6, .2), (-1.2, 3.4, .24)):
        b.boulder((x, -.03, z), (s * 1.2, s * .8, s), b.pick(BURNT), faces=11, detail=1 if s > .4 else 0, dirt=.3)

    # What it has eaten, and who came for the gold.
    great_skull(b, (2.75, -.04, 3.25), .98, rot=(0, -28, 5))
    ribcage(b, [(-3.9, .12, 1.9), (-3.35, .16, 2.6), (-2.6, .15, 3.25), (-1.75, .10, 3.75)], 6, 1.65, .80)
    fire_basket(b, (-1.80, 0, 2.65))
    fire_basket(b, (1.85, 0, 2.40))
    knight_errant(b, (-.95, .06, 3.75))
    face = surface(b, face=True)
    for k in range(4):          # claw marks down the left cheek
        pts = []
        for t in np.linspace(0, 1, 9):
            p, n = face(-3.55 + k * .27 + .42 * t, 3.05 + .10 * (k % 2) - 1.75 * t)
            if p and (not pts or abs(p.z - pts[-1].z) < .35):
                pts.append(p + Vector((0, 0, .015)))
        near = [max(q.z for q in pts[max(0, i - 1):i + 2]) for i in range(len(pts))]
        cut = [((p.x, p.y, z), sin(pi * (i + .4) / len(pts))) for i, (p, z) in enumerate(zip(pts, near))]
        if len(pts) > 3:        # a pale torn lip with the dark cut inside it
            b.limb([(p, (.015 + .085 * w, .03)) for p, w in cut], M.rock("#5c544d"), sides=6, ao=0, dirt=0, dent=(.02, .1))
            b.limb([((x + .01, y, z + .022), (.008 + .055 * w, .03)) for (x, y, z), w in cut], BLACK, sides=6, ao=0, dirt=0)
    return b
