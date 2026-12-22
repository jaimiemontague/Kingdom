"""Lairs of the wild: a goblin camp, a wolf den and a spider nest. Monsters pour out of these, so each has one ugly shape
that carries across the map: crooked poles and stakes, a fallen root plate over a black hole, a pale funnel of web."""
from math import cos, exp, pi, sin

from mathutils import Vector

from kit import IRON, M, OLD_TIMBER, ROPE, TIMBER, Build, mix, ragged, rough, spline, tint
from roster import model

BONES = [M.bone(c) for c in ("#a2967a", "#8f8265", "#b0a58a", "#7d7155")]
HOLLOW = M.plain("#16110d")
HIDES = [M.leather(c) for c in ("#7d6248", "#8f765a", "#675039", "#9a8468", "#584433")]
MUD_ROCK = [M.rock(c) for c in ("#5f574a", "#6a6153", "#544d42")]
WAR_RED, RUST_RAG = M.cloth("#7c3324"), [M.cloth(c) for c in ("#8a4a2a", "#76402a", "#6d4b35")]


# ------------------------------------------------------------------------ parts
def hill(p, at, size):
    """1 at ``at``, fading to 0 about ``size`` away: the thumb that presses eye sockets."""
    return exp(-sum(((a - b) / size) ** 2 for a, b in zip(p, at)))


def bone(b, start, end, r=.035, color=None, *, sides=5):
    """A gnawed long bone with knuckled ends."""
    p, q = Vector(start), Vector(end)
    rows = ((0, .9), (.05, 1.55), (.16, 1.0), (.5, .72), (.84, .95), (.95, 1.6), (1, .9))
    b.limb([(p.lerp(q, t), (r * k * (1.25 if k > 1.3 else 1), r * k)) for t, k in rows], color or b.pick(BONES), sides=sides, crease=70)


def ribs(b, at, rot=(0, 0, 0), size=1.0, pairs=5, broken=.2):
    """What is left of something big: a spine along Z with ribs curling over from both sides."""
    c = b.pick(BONES)
    with b.at(at, rot, size):
        long = .17 * (pairs - 1)
        b.tube([(0, .42, -long / 2 - .22), (.02, .50, -long / 6), (0, .50, long / 4), (-.02, .40, long / 2 + .25)], [.030, .045, .045, .028], c, sides=5, per=3)
        for i in range(pairs):
            z, k = -long / 2 + .17 * i, 1 - .10 * abs(i - pairs * .4)
            for s in (-1, 1):
                end = 2 if b.rng.random() < broken else 4
                path = [(.03 * s, .49, z), (.24 * s * k, .46, z + .02), (.34 * s * k, .24, z + .05), (.26 * s * k, .02, z + .10)][:end]
                b.tube(path, [.026, .024, .020, .012][:end], tint(c, 1 + b.vary(.12)), sides=4, per=2)


def man_skull(b, at, rot=(0, 0, 0), size=.4, *, jaw=True):
    """A man's skull, or a goblin's, looking along +Z. size: its height."""
    sides, verts, faces = 16, [], []
    ups = (-1, -.86, -.68, -.50, -.34, -.18, -.02, .14, .34, .60, .86, 1)
    for y in ups:
        for k in range(sides):
            a = 2 * pi * k / sides
            a -= .30 * sin(a)               # more points on the face than on the back
            q = (1 - y * y) ** .5
            x, z = q * sin(a), q * cos(a)
            front = max(0, z)
            p = [x * (.36 - .10 * front * max(0, .2 - y) + .05 * exp(-((y + .22) / .16) ** 2) * front), y * .44 - .10 * front * max(0, -y), z * (.54 if z < 0 else .42)]
            for s in (-1, 1):
                p[2] -= .17 * hill(p, (s * .155, -.04, .36), .125)
            p[2] += .05 * exp(-((y - .13) / .10) ** 2) * front - .10 * hill(p, (0, -.19, .42), .065)
            verts.append(p)
    for i in range(len(ups) - 1):
        faces += [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k) for k in range(sides)]

    def holes(p, c):
        dark = max(hill(p, (s * .155, -.045, .27), .135) for s in (-1, 1))
        return mix(c, HOLLOW, min(1, 1.7 * max(dark, .8 * hill(p, (0, -.20, .34), .075))))
    with b.at(at, rot, size):
        b.solid(verts, faces, b.pick(BONES), crease=60, paint=holes)
        c = b.pick(BONES)
        b.box((0, -.35, .23), (.33, .22, .30), c, bevel=.05, taper=(1.15, .85))
        for i in range(6):
            b.box(((i - 2.5) * .050, -.475, .34 - .010 * (i - 2.5) ** 2), (.040, .08, .05), b.pick(BONES), bevel=0)
        if jaw:
            b.box((0, -.60, .19), (.36, .12, .34), c, rot=(10, 0, 0), bevel=.04, taper=(1.05, 1))
            b.box((0, -.52, .19), (.30, .06, .26), HOLLOW, bevel=0)


def beast_skull(b, at, rot=(0, 0, 0), size=.6, *, horns=None, tusks=False, spread=1.0):
    """A long skull looking along +Z, its brow up. horns: "bull", "stag" or None. size: its length."""
    rows = [(-.42, .13, .12, -.02), (-.32, .23, .20, 0), (-.12, .27, .22, .02), (.02, .26, .20, .01), (.16, .19, .15, -.02), (.34, .14, .12, -.05), (.50, .125, .10, -.08), (.58, .07, .05, -.10)]
    sides, verts, faces = 12, [], []
    for z, w, h, y in rows:
        for k in range(sides):
            a = 2 * pi * k / sides
            x, up = sin(a), cos(a)
            verts.append((x * w * (1 - .25 * max(0, -up)), y + h * up * (.75 if up > 0 else 1), z))
    n = len(rows)
    for i in range(n - 1):
        faces += [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k) for k in range(sides)]
    faces += [tuple(range(sides)), tuple(range((n - 1) * sides, n * sides))]

    def holes(p, c):
        dark = max(max(hill(p, (s * .24, .06, .02), .115), hill(p, (s * .055, .0, .53), .065)) for s in (-1, 1))
        return mix(c, HOLLOW, min(1, 1.5 * dark))
    c = b.pick(BONES)
    with b.at(at, rot, size):
        b.solid(verts, faces, c, crease=48, paint=holes, cuts=1)
        horn = [M.bone(k) for k in ("#4b3f31", "#5b4d3b", "#74654e", "#948468")]
        for s in (-1, 1):
            if horns == "bull":
                b.tube([(s * .20, .10, -.24), (s * .52 * spread, .16, -.26), (s * .80 * spread, .36, -.16), (s * .86 * spread, .66, -.02)], [.090, .080, .055, .012], [horn[0]] * 2 + [horn[1]] * 3 + [horn[2]] * 2 + [horn[3]] * 2, sides=6, per=3)
            elif horns == "stag":
                b.tube([(s * .10, .16, -.26), (s * .30, .48, -.42), (s * .58, .80, -.34), (s * .62, 1.15, -.10)], [.045, .038, .030, .008], c, sides=5, per=3)
                for t, way in ((.30, (.10, .22, .30)), (.62, (.30, .18, .16)), (.80, (-.12, .34, -.10))):
                    p = Vector((s * .10, .16, -.26)).lerp(Vector((s * .62, 1.05, -.16)), t) + Vector((s * .06, .04, -.10))
                    b.tube([p, p + Vector((s * way[0] * .5, way[1] * .45, way[2] * .6)), p + Vector((s * way[0], way[1], way[2]))], [.030, .024, .006], c, sides=4, per=2)
            if tusks:
                b.tube([(s * .10, -.12, .40), (s * .17, -.12, .50), (s * .19, .02, .56)], [.028, .022, .005], b.pick(BONES), sides=4, per=2)


def stake(b, foot, top, r=.08, color=None, *, tip=("#8b7354", "#9a8261")):
    """A sapling hacked to a point: bark below, pale cut wood at the tip (or war paint)."""
    p, q = Vector(foot), Vector(top)
    bark, long = b.pick(color or OLD_TIMBER), (q - p).length
    off = Vector((b.vary(1), 0, b.vary(1))) * .05 * long
    cut = min(.75, .34 / long)
    b.limb([(p, r * 1.05), (p.lerp(q, .5) + off, r), (p.lerp(q, 1 - cut) + off * .4, r * .92), (p.lerp(q, 1 - cut * .5) + off * .2, r * .60), (q, .008)],
           [bark, tint(bark, .9), *(M.wood(c) for c in tip)], sides=6, crease=40, grain="y")


def pole(b, foot, top, r=.06, color=None, *, bend=.06, thin=.6, sides=6):
    """A crooked peeled pole."""
    p, q = Vector(foot), Vector(top)
    long, n = (q - p).length, 4
    side = Vector((b.vary(1), b.vary(.3), b.vary(1))) * bend * long
    b.limb([(p.lerp(q, i / n) + side * sin(pi * i / n) + Vector((b.vary(.02), 0, b.vary(.02))) * (0 < i < n), r * (1 - (1 - thin) * i / n) * (1 + b.vary(.10))) for i in range(n + 1)],
           b.pick(color or TIMBER), sides=sides, crease=60)


def lash(b, at, r, rot=(0, 0, 0), turns=2):
    """Cord wound round a joint."""
    for i in range(turns):
        with b.at(at, (rot[0] + b.vary(10), rot[1], rot[2] + b.vary(10))):
            b.ring((0, (i - (turns - 1) / 2) * .055, 0), r, .022, ROPE, sides=7, tube=4)


def rag(b, at, width, length, color, *, yaw=0, torn=.5, blow=.10, nu=4, nv=4):
    """A torn strip tied up by its top edge."""
    seed = b.rng.random() * 9
    with b.at(at, (0, yaw, 0)):
        b.sheet(lambda u, v: ((u - .5) * width * (1 - .3 * v), -v * length * (1 - torn * ragged(u, 3, seed)), blow * v * sin(3 * v + 4 * u + seed)), nu, nv, .012, color, dirt=1.4)


def round_shield(b, at, rot, r, colors, *, bite=None):
    """A looted shield: boards, an iron rim and boss. bite: direction (radians) an axe took a piece from."""
    ring = []
    for k in range(14):
        a = 2 * pi * k / 14
        dent = 1 - (.42 * exp(-((a - bite + pi) % (2 * pi) - pi) ** 2 / .10) if bite is not None else 0)
        ring.append((r * dent * cos(a), r * dent * sin(a)))
    with b.at(at, rot):
        for x0, x1 in ((-1.01, -.34), (-.34, .34), (.34, 1.01)):
            cut = [(max(x0 * r, min(x1 * r - .008, x)), y) for x, y in ring]
            b.plate(cut, .045, b.pick(colors), at=(0, 0, b.vary(.006)), bevel=0, grain="y")
        if bite is None:
            b.ring((0, 0, .01), r, .018, IRON, rot=(90, 0, 0), sides=16, tube=4, height=.05)
        b.ball((0, 0, .03), (r * .24, r * .24, r * .16), IRON, sides=8, rows=5)
        b.box((0, 0, .032), (.05, r * 1.7, .015), IRON, bevel=0)


def knight_shield(b, at, rot, h, field, cross):
    """A heater shield that belonged to somebody better fed."""
    side = [(.36, .50), (.37, .10), (.30, -.18), (.16, -.40), (0, -.52)]
    out = [(x * h, y * h) for x, y in side] + [(-x * h, y * h) for x, y in side[-2::-1]]
    with b.at(at, rot):
        b.plate([(x * 1.07, y * 1.05) for x, y in out], .035, IRON, dome=.03, bevel=0)
        b.plate(out, .035, field, at=(0, 0, .016), dome=.035, bevel=0)
        b.box((0, .02 * h, .050), (.09 * h, .80 * h, .02), cross, bevel=0)
        b.box((0, .16 * h, .050), (.62 * h, .09 * h, .02), cross, bevel=0)


def stitch(b, p, q, r=.018):
    b.limb([(p, r), (q, r)], ROPE, sides=3)


def smear(b, surface, stroke, across, down, width=.12, color=WAR_RED, lift=.03):
    """War paint dragged over a skin with a hand. surface(u, v, off) -> point; stroke: [(u, v), ...];
    across, down: how many metres one unit of u and v covers."""
    path, seed = spline([(*p, 0) for p in stroke], 5), b.rng.random() * 9

    def paint(s, t):
        x = s * (len(path) - 1)
        k = min(len(path) - 2, int(x))
        u, v = (path[k] + (path[k + 1] - path[k]) * (x - k))[:2]
        du, dv = (path[k + 1] - path[k])[:2] * (across, down)
        run = max(1e-6, (du * du + dv * dv) ** .5)
        wide = width * (.45 + .55 * sin(pi * min(1, s * 1.2 + .15))) * (1 + .45 * rough((s * 7, t * 3, seed), .7)) * (t - .5)
        return surface(min(.999, max(.001, u - dv / run * wide / across)), min(1, v + du / run * wide / down), lift)
    b.sheet(paint, 12, 2, .008, color, dirt=1.6)


def hide_tent(b, at, r, h, *, yaw=0, gap=38, poles=7, lean=(0, 0), hides=HIDES, spare=.7, marks=()):
    """Stitched skins over crooked poles that stick far out of the top. The mouth looks along +Z.

    gap: half the mouth, in degrees. lean: how far the top has wandered. spare: how far the poles stick out.
    marks: strokes of war paint, with u across the skins and v from the top (0) to the hem (1)."""
    seed = b.rng.random() * 9
    turns = [gap + (360 - 2 * gap) * (i + (b.vary(.22) if 0 < i < poles - 1 else 0)) / (poles - 1) for i in range(poles)]
    reach = [r * b.rng.uniform(.90, 1.10) for _ in turns]
    feet = [Vector((sin(a / 57.3) * q, 0, cos(a / 57.3) * q)) for a, q in zip(turns, reach)]
    tip = Vector((lean[0], h, lean[1]))

    def skin(u, v, off=0.0):
        k = min(poles - 2, int(u * (poles - 1)))
        f = u * (poles - 1) - k
        low = feet[k].lerp(feet[k + 1], f)
        way = low.normalized()
        neck = tip + way * r * .10
        p = neck.lerp(low, v)
        slack = sin(pi * f) * sin(pi * min(1, v * .95)) * .11 * r
        flare = .16 * r * max(0, v - .25) * (exp(-(u / .05) ** 2) + exp(-((1 - u) / .05) ** 2))      # the mouth is pulled open
        lift = (.10 + .30 * ragged(u, poles * 1.7, seed)) * v ** 8 * r * .55
        return p - way * (slack - flare - off + .02 * r * rough((u * 9, v * 4, seed), .8)) + Vector((0, lift + .03 * r * sin(pi * f) * v - .05 * h * sin(pi * v), 0))
    with b.at(at, (0, yaw, 0)):
        rows = [b.rng.uniform(.38, .62) for _ in range(poles)]
        tone = [[b.rng.randrange(len(hides)) for _ in range(2)] for _ in range(poles)]
        b.sheet(lambda u, v: skin(u, v), (poles - 1) * 4, 9, .030, [b.pick(c) for c in hides],
                colors=lambda u, v: tone[int(u * (poles - 1))][int(v > rows[int(u * (poles - 1))])], crease=50, dirt=1.35)
        b.body([(-.02, r * .80, r * .80), (h * .62, r * .26, r * .26, lean[0] * .6, lean[1] * .6)], HOLLOW, sides=8)        # dark inside
        for i, foot in enumerate(feet):
            top = tip + (tip - foot).normalized() * spare * b.rng.uniform(.55, 1.25)
            pole(b, foot * .97 - Vector((0, .2, 0)), top + Vector((b.vary(.12), 0, b.vary(.12))), .055, bend=.012, thin=.55, sides=5)
            if 0 < i < poles - 1:           # the seam, laced with thong
                u = i / (poles - 1)
                for j in range(7):
                    v = .16 + .115 * j + b.vary(.02)
                    p, q = skin(u - .013, v - .02, .035), skin(u + .013, v + .02, .035)
                    stitch(b, p, q)
        lash(b, tip + Vector((0, .05, 0)), r * .13, turns=3)
        for stroke in marks:
            smear(b, skin, stroke, 5.2 * r, h, .19, lift=.055)
        for a in range(int(gap) + 14, 360 - int(gap), 34):          # stones hold the hem down
            b.boulder((sin(a / 57.3) * r * 1.06, 0, cos(a / 57.3) * r * 1.06), b.rng.uniform(.20, .32), b.pick(MUD_ROCK), faces=6, detail=0)


# ----------------------------------------------------------------- goblin camp
# The tribe's mark: three claws dragged down a hide, in a unit square with v downwards.
CLAWS = ([(.20, .14), (.31, .50), (.24, .92)], [(.47, .02), (.57, .48), (.50, 1.0)], [(.74, .10), (.84, .50), (.76, .84)])


def lookout(b, x, z, w, floor, top):
    """A platform a goblin built: four bent trunks, whatever boards were stolen, a scrap of hide for a roof."""
    c = [(x + sx * w / 2, z + sz * w / 2) for sx, sz in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
    foot = [(x + (cx - x) * 1.32, z + (cz - z) * 1.32) for cx, cz in c]
    high = [(cx + (cx - x) * .34 + b.vary(.08), top + y, cz + (cz - z) * .34) for (cx, cz), y in zip(c, (-.25, .05, .30, .10))]
    for (cx, cz), (fx, fz), p in zip(c, foot, high):
        b.log((fx, -.25, fz), (cx, floor + .08, cz), .085, sides=6, bow=.05)
        pole(b, (cx, floor - .35, cz), Vector(p) + (Vector(p) - Vector((cx, floor - .35, cz))).normalized() * b.rng.uniform(.10, .30), .055, bend=.02)
        lash(b, p, .075)
        lash(b, (cx, floor - .06, cz), .115)
    for i in range(4):
        (x0, z0), (x1, z1) = c[i], c[(i + 1) % 4]
        out = Vector((x1 - x0, 0, z1 - z0)).normalized() * .22
        b.beam(Vector((x0, floor - .02 + b.vary(.04), z0)) - out, Vector((x1, floor - .02 + b.vary(.04), z1)) + out, OLD_TIMBER, size=(.10, .10), bow=.03)
        rail = floor + .52 + b.vary(.07)
        b.beam(Vector((x0, rail, z0)) - out * .7, Vector((x1, rail + b.vary(.12), z1)) + out * .7, OLD_TIMBER, size=(.07, .06), bow=.05)
        (a0, a1), (d0, d1) = foot[i], foot[(i + 1) % 4]
        if i != 0:
            b.beam((a0, .35, a1), (x1 + (d0 - x1) * .3, floor * .72, z1 + (d1 - z1) * .3), OLD_TIMBER, size=(.06, .05), bow=.05)
    with b.at((x, floor + .04, z + w * .58), (-90, 0, 4)):
        b.planks(w * 1.18, w * 1.16, OLD_TIMBER, board=.21, thick=.05, across=False, uneven=.16, missing=.08, back=False)
    # Boards nailed round it at chest height, all angles.
    for i in range(5):
        px = x - w * .5 + w * i / 4
        b.beam((px + b.vary(.05), floor + .02, z + w / 2 + .07), (px + b.vary(.10), floor + .55 + b.rng.random() * .28, z + w / 2 + .08), OLD_TIMBER, size=(.17, .035), bow=.01)
    for i in range(3):
        pz = z - w * .3 + w * .3 * i
        b.beam((x + w / 2 + .07, floor + .02, pz), (x + w / 2 + .09, floor + .55 + b.rng.random() * .25, pz + b.vary(.08)), OLD_TIMBER, size=(.17, .035), face=(1, 0, 0), bow=.01)
    A, B, C, D = (Vector(p) for p in high)

    def roof(u, v, off=0.0):
        p = (D + (C - D) * u) * (1 - v) + (A + (B - A) * u) * v
        edge = max(abs(u - .5), abs(v - .5)) * 2
        out = Vector((p.x - x, 0, p.z - z)).normalized()
        tail = .34 * edge ** 5 * (.35 + ragged(u + v * .7, 4, 3.0)) * (1 - .8 * (abs(u - .5) * 2 * abs(v - .5) * 2) ** 4)
        return p + out * tail + Vector((0, off - .26 * sin(pi * u) * sin(pi * v) - tail * .7 + .03 * rough((u * 3, v * 3, 1), .5), 0))
    b.sheet(roof, 14, 12, .030, [b.pick(c) for c in (HIDES[3], HIDES[0], HIDES[4])], colors=lambda u, v: int(u + .3 * v > .72) + 2 * int(v < .34 and u < .5), dirt=1.3)
    for i in range(8):
        v = .06 + .11 * i
        u = .72 - .3 * v
        stitch(b, roof(u - .04, v, .03), roof(u + .04, v + .02, .03))
    for stroke in CLAWS:
        smear(b, roof, [(.12 + .62 * u, .32 + .66 * v) for u, v in stroke], w * 1.3, w * 1.3, .20)


def cart(b, color):
    """A farmer's cart: bed on XZ, shafts towards +X, one wheel still on. The space's Y is up for an upright cart."""
    with b.at((0, .50, .43), (-90, 0, 0)):
        b.planks(1.55, .86, color, board=.17, thick=.05, across=True, back=False, missing=.12)
    for s in (-1, 1):
        for k in range(2):
            b.beam((-.80, .62 + .17 * k, s * .45), (.80, .62 + .17 * k + b.vary(.03), s * (.47 + .03 * k)), color, size=(.15, .04))
        for x in (-.62, 0, .62):
            b.beam((x, .42, s * .49), (x + b.vary(.03), .92, s * .54), color, size=(.07, .06))
        b.beam((-.75, .44, s * .32), (1.95, .40 + b.vary(.06), s * .30), color, size=(.08, .08), bow=.02)
    b.beam((-.80, .66, -.44), (-.80, .66, .44), color, size=(.34, .04), face=(1, 0, 0))
    b.beam((-.05, .40, -.66), (-.05, .40, .66), color, size=(.10, .10))
    b.wheel((-.05, .40, -.62), .46, color, spokes=8, broken=1)


@model("buildings/lair_goblin_camp.glb", lamp_reach=.2)
def goblin_camp():
    b = Build(5, dirt=1.25)
    hide_tent(b, (-1.22, 0, -1.10), 1.52, 2.75, yaw=22, gap=34, poles=8, lean=(.10, -.05), spare=1.0,
              marks=[[(.70 + .17 * u, .36 + .46 * v) for u, v in stroke] for stroke in CLAWS])
    hide_tent(b, (1.95, 0, .50), .92, 1.75, yaw=-58, gap=42, poles=6, lean=(-.10, .05), hides=HIDES[::-1][:4], spare=.75)
    for x, y, z, turn_ in ((-1.55, 3.35, -.95, 20), (-.72, 3.42, -1.0, -35), (1.98, 2.25, .62, 10)):        # rags on the pole tops
        rag(b, (x, y, z), .22, .75, b.rng.choice(RUST_RAG[:2]), yaw=turn_, torn=.7, blow=.35, nu=3, nv=6)
    lookout(b, 1.45, -1.75, 1.25, 2.25, 3.65)
    b.ladder((.45, 0, -.75), (.86, 2.45, -1.45), .42, OLD_TIMBER, rungs=7)

    # The ring of stakes: thick and slanting outwards in front, thinner round the back, open at the gate.
    for i in range(54):
        a = 2 * pi * (i + b.vary(.25)) / 54
        c, s = cos(a), sin(a)
        k = (abs(s) ** 5 + abs(c) ** 5) ** -.2 * 2.72
        x, z = s * k, c * k
        if z > 0 and abs(x) < 1.0:
            continue
        tall = b.rng.uniform(1.05, 1.75) + (.25 if z < -1 else 0) - (.25 if z > 1.5 else 0)
        out = b.rng.uniform(.02, .20)
        stake(b, (x + b.vary(.05), -.25, z + b.vary(.05)), (x + s * out + b.vary(.12), tall, z + c * out + b.vary(.12)), b.rng.uniform(.070, .105),
              **({"tip": ("#74402d", "#7f3b29")} if b.rng.random() < .4 else {}))
    for side in (-1, 1):
        b.beam((side * .95, .62, 2.62), (side * 2.80, .72, 2.55), OLD_TIMBER, size=(.09, .07), bow=.04)
        b.beam((side * 2.62, .62, 2.6), (side * 2.66, .75, -2.4), OLD_TIMBER, size=(.09, .07), face=(1, 0, 0), bow=.03)
        for i in range(5):          # a second row aimed at your chest
            x = side * (1.15 + .38 * i)
            stake(b, (x, -.15, 2.45), (x + side * b.rng.uniform(0, .18), b.rng.uniform(.62, .90), 3.12 + b.vary(.08)), .062)

    # The gate: two bent trunks, a bar, the skull of something bigger than a goblin, bones that clack in the wind.
    stake(b, (-.98, -.25, 2.50), (-.84, 3.15, 2.42), .115, TIMBER, tip=("#74402d", "#7f3b29"))
    stake(b, (1.00, -.25, 2.50), (.92, 2.90, 2.44), .105, TIMBER)
    b.log((-1.45, 2.48, 2.46), (1.50, 2.36, 2.48), .085, sides=6, bow=.03)
    for x, y in ((-.88, 2.47), (.92, 2.40)):
        lash(b, (x, y, 2.46), .15, turns=3)
    beast_skull(b, (.02, 2.50, 2.62), (20, 0, 5), .92, horns="bull", tusks=True, spread=1.2)
    for x in (-1.32, -.64, -.46, .50, .68, 1.32):
        ln = b.rng.uniform(.18, .42)
        b.tube([(x, 2.42, 2.50), (x + b.vary(.02), 2.40 - ln, 2.52)], .011, ROPE, sides=3, per=1)
        bone(b, (x, 2.40 - ln, 2.52), (x + b.vary(.08), 2.05 - ln - b.rng.random() * .12, 2.52 + b.vary(.04)), .030)
    rag(b, (-1.02, 2.40, 2.60), .30, .85, RUST_RAG[0])
    rag(b, (1.05, 2.32, 2.60), .26, .70, RUST_RAG[1])

    # Skull totem.
    with b.at((-.55, 0, 1.15), (0, 10, -4)):
        pole(b, (0, -.25, 0), (0, 4.0, 0), .075, bend=.01, thin=.75)
        b.beam((-.42, 3.22, 0), (.44, 3.10, 0), TIMBER, size=(.07, .06))
        man_skull(b, (0, 3.90, .05), (-32, 6, 5), .54)
        man_skull(b, (-.40, 3.42, .05), (-28, -18, -8), .40, jaw=False)
        man_skull(b, (.42, 3.30, .05), (-26, 22, 10), .40)
        rag(b, (-.02, 3.12, .09), .50, 1.25, RUST_RAG[0], torn=.6, nu=6, nv=6)
        for x in (-.38, .36):
            bone(b, (x, 3.08, .02), (x + b.vary(.06), 2.66, .04), .030)

    # Supper.
    fire_at = (.30, .02, 1.50)
    campfire(b, fire_at, .42)
    b.fire((fire_at[0], .12, fire_at[2]), "campfire")
    peak = Vector((fire_at[0] + .03, 1.55, fire_at[2]))
    for a in (.4, 2.4, 4.5):
        pole(b, (fire_at[0] + .72 * sin(a), -.05, fire_at[2] + .72 * cos(a)), peak + Vector((-.14 * sin(a), .16, -.14 * cos(a))), .040, bend=.02, sides=5)
    lash(b, peak, .085)
    b.tube([peak, peak - Vector((0, .62, 0))], .013, IRON, sides=4, per=1)
    b.lathe([(.04, 0), (.20, .03), (.28, .15), (.27, .29), (.22, .36), (.255, .40), (.225, .41), (.20, .35)], M.metal("#393633"), center=(peak.x, .52, peak.z), sides=12, cap_color=M.plain("#4a4a26"), rot=(0, 0, 4))
    bone(b, (peak.x - .05, .80, peak.z), (peak.x + .20, 1.12, peak.z + .06), .032)

    # The cart that did not get past, on its side as part of the wall.
    with b.at((-2.05, .42, 1.25), (0, 62, 0)), b.at(rot=(62, 0, 0)), b.at((0, -.5, 0)):
        cart(b, OLD_TIMBER)
    knight_shield(b, (-1.62, .62, 2.86), (-14, -6, 9), .78, M.wood("#7a2f26"), M.wood("#9d927b"))
    round_shield(b, (1.72, .74, 2.86), (-12, 8, 0), .36, [M.wood("#4d5a5e"), M.wood("#59655f")])
    round_shield(b, (2.45, .60, 2.84), (-16, 14, 30), .30, [M.wood("#7d6535")], bite=.9)
    b.sack((-1.10, 0, .62), .42, "#7d6d52", rot=(0, 20, 0))
    b.sack((-1.42, 0, .92), .36, "#6d5f49", rot=(0, 80, 60), tied=False)
    for i in range(9):              # picked clean
        x, z = b.rng.uniform(-.6, 1.4), b.rng.uniform(.3, 2.3)
        a = b.rng.random() * 6
        bone(b, (x, .03, z), (x + .26 * sin(a), .04, z + .26 * cos(a)), .024)
    war_drum(b, (1.02, 0, -.12), .38, .56)
    b.tufts([(-2.8, 2.8), (-2.8, -2.8), (2.8, -2.8), (2.8, 2.8)], 26, .34)
    return b


def war_drum(b, at, r, h):
    """Half a stolen barrel with a hide stretched over it, tipped so the beater can see who is coming."""
    with b.at(at, (14, 0, -5)):
        b.barrel((0, -.06, 0), r, h, TIMBER)
        b.lathe([(r * .92, h * .72), (r * .95, h * .86), (r * .90, h * .93), (.01, h * .95)], b.pick(HIDES[3]), sides=12)
        for k in range(9):
            a = 2 * pi * k / 9
            stitch(b, Vector((r * .97 * sin(a), h * .80, r * .97 * cos(a))), Vector((r * 1.02 * sin(a + .3), h * .36, r * 1.02 * cos(a + .3))))
        for stroke in CLAWS:
            smear(b, lambda u, v, off: Vector(((u - .5) * r * 1.5, h * .945 + off, (v - .5) * r * 1.5)), stroke, r * 1.5, r * 1.5, .11)
        bone(b, (-.10, h * 1.0, .05), (.28, h * 1.02, .22), .026)


def campfire(b, at, r):
    """A ring of stones with charred logs."""
    with b.at(at):
        for k in range(8):
            a = 2 * pi * (k + b.vary(.2)) / 8
            b.boulder((r * sin(a), 0, r * cos(a)), b.rng.uniform(.17, .25), b.pick(MUD_ROCK), faces=6, detail=0, dirt=.4)
        b.lathe([(r * .9, 0), (r * .7, .05), (.02, .07)], M.plain("#2b2724"), sides=9, dirt=.2)
        for k in range(5):
            a = 2 * pi * k / 5 + b.vary(.3)
            b.log((r * .85 * sin(a), .05, r * .85 * cos(a)), (.06 * sin(a + 2), .24 + b.vary(.04), .06 * cos(a + 2)), .045, "#2c241d", cut="#1d1815", sides=5, dirt=.2)


# ------------------------------------------------------------------- wolf den
def ground_patch(b, at, rx, rz, color, height=.10, dirt=1.0):
    """Trodden or dug-over earth that swells out of the turf and sinks back into it."""
    seed, n, rows = b.rng.random() * 9, 20 + int(9 * rx), 5
    verts = [(0, height, 0)]
    for i in range(1, rows + 1):
        t = i / rows
        for k in range(n):
            a = 2 * pi * k / n
            q = t * (1 + .17 * rough((sin(a) * 2, cos(a) * 2, seed), 1.0) + .06 * rough((sin(a) * 2, cos(a) * 2, seed + 5), .35))
            x, z = rx * q * sin(a), rz * q * cos(a)
            verts.append((x, height * (1 - t ** 1.6) * (1 + .5 * rough((x, z, seed), .5)) - .03 * t ** 6, z))
    faces = [(0, 1 + k, 1 + (k + 1) % n) for k in range(n)]
    faces += [(1 + (i - 1) * n + k, 1 + (i - 1) * n + (k + 1) % n, 1 + i * n + (k + 1) % n, 1 + i * n + k) for i in range(1, rows) for k in range(n)]
    with b.at(at):
        b.solid(verts, faces, color, crease=80, dirt=dirt)


def claw_marks(b, at, way, length, *, rot=(0, 0, 0), color="#30271e", gap=.11, wide=.024):
    """Four gouges side by side, deepest where the claws went in. ``way``: degrees on the ground."""
    with b.at(at, rot), b.at(rot=(0, way, 0)):
        for i in range(4):
            x, ln, off = (i - 1.5) * gap, length * b.rng.uniform(.65, 1.05), b.vary(.05)
            b.limb([((x + .10 * (t - .5) * (i - 1.5) * gap * 6 + .03 * sin(3 * t + i), 0, off + (t - .5) * ln), (wide * k, .007)) for t, k in ((0, .4), (.10, 1.2), (.45, .9), (1, .10))],
                   M.earth(color), sides=4, front=(0, 1, 0), dirt=.3)


def fur(b, at, way, size=.28, color="#4d4740"):
    """A hank of shed winter coat."""
    for k in range(3):
        b.card("moss", at, Vector(way) + Vector((b.vary(.5), b.vary(.3), b.vary(.5))), size * 1.2, size * b.rng.uniform(.8, 1.2), tint(M.plain(color), b.rng.uniform(.75, 1.35)), sway=.5, normal=(0, 1, .4))


def bramble(b, at, reach, height, count, *, color="#4b3a30"):
    """Arching canes with thorns, and what leaves are left on them."""
    x, y, z = at
    for i in range(count):
        a = 2 * pi * (i + b.vary(.3)) / count
        r, h = reach * b.rng.uniform(.6, 1.1), height * b.rng.uniform(.6, 1.1)
        path = [Vector((x + r * k * sin(a + .5 * k), y + h * up, z + r * k * cos(a + .5 * k))) for k, up in ((0, -.05), (.25, .75), (.6, 1.0), (.9, .55), (1.1, .05))]
        b.tube(path, [.026, .024, .020, .014, .006], M.bark(color), sides=4, per=2)
        for k in range(5):
            p = path[1 + k % 3].lerp(path[2 + k % 3], b.rng.random())
            b.limb([(p, .012), (p + Vector((b.vary(.09), .05, b.vary(.09))), .001)], M.bark("#7b6450"), sides=3)
            b.card("ivy", p, (b.vary(1), .3, b.vary(1)), .22, .22, tint(M.plain(b.rng.choice(("#4b5230", "#5c4a2e", "#3f4a2b"))), 1 + b.vary(.15)), sway=.4)


def root_plate(b, r):
    """The underside of a fallen tree, facing +Z: torn earth, stones, and roots clawing out of it and hanging down."""
    bark = [M.bark(c) for c in ("#7a6750", "#6a5844", "#877460")]
    b.ball((0, .02, -.14), (r * .76, r * .70, .42), M.earth("#3a2d22"), sides=18, rows=10, dent=(.16, .30))
    for i in range(20):
        a = 2 * pi * (i + b.vary(.4)) / 20
        k = b.rng.uniform(.65, 1.25)
        snapped = b.rng.random() < .2
        ln = r * (b.rng.uniform(.30, .50) if snapped else b.rng.uniform(.65, 1.10) * (1.2 if cos(a) < -.3 else 1))
        start = r * b.rng.uniform(.18, .42)
        q, path = Vector((sin(a) * start, cos(a) * start, .05)), []
        d = Vector((sin(a), cos(a), b.rng.uniform(.15, .55))).normalized()
        for j in range(6):
            path.append(q.copy())
            q += d * ln / 5
            d = (d + Vector((b.vary(.36), b.vary(.30) - .06 - .05 * j, b.vary(.40) - .05))).normalized()
        b.tube(path, [.13 * k, .125 * k, .095 * k, .066 * k, .040 * k, .010] if not snapped else [.13 * k, .125 * k, .11 * k, .10 * k, .09 * k, .06 * k], b.pick(bark), sides=6, per=2, crease=85)
        for j in (2, 3, 3, 4):
            way = Vector((sin(a) + b.vary(.9), cos(a) + b.vary(.7) - .35, b.vary(.8) + .15)) * b.rng.uniform(.16, .38)
            b.tube([path[j], path[j] + way * .55 + Vector((0, .02, 0)), path[j] + way - Vector((0, .10, 0))], [.040 * k, .026 * k, .005], b.pick(bark), sides=4, per=2, crease=85)
    for i in range(20):         # hair roots
        a, q = b.rng.random() * 2 * pi, r * .60
        c = Vector((q * sin(a), q * cos(a) * .8 - .05, .12))
        b.tube([c, c + Vector((b.vary(.12), -.16, .12)), c + Vector((b.vary(.22), -.34 - b.rng.random() * .30, .10))], [.016, .012, .003], bark[0], sides=3, per=2)
    for i in range(9):          # stones it tore up with it
        a = b.rng.random() * 2 * pi
        q = r * .52 * b.rng.random() ** .5
        b.boulder((q * sin(a), q * cos(a) - .08, .20), b.rng.uniform(.16, .34), b.pick(MUD_ROCK), faces=6, detail=0)


@model("buildings/lair_wolf_den.glb", lamp_reach=.12, ao_reach=1.1)
def wolf_den():
    b = Build(9, dirt=1.1)
    rock = [M.rock(c) for c in ("#59554a", "#4d4a41", "#625c4e", "#474640", "#565040")]
    ground_patch(b, (0, 0, 1.75), 1.75, 1.35, M.earth("#4f4531"), .10)
    b.ball((0, .10, -.75), (2.25, 2.05, 1.75), M.earth("#4b4233"), sides=16, rows=10, dent=(.18, .7))
    b.ball((0, .55, 1.02), (1.42, 1.38, .42), M.plain("#0c0a08"), sides=14, rows=8, dirt=0)

    # Boulders that slid down on each other: two jambs, a lintel, the heap behind.
    for at, size, rot in (((-1.78, -.2, 1.25), (1.45, 2.35, 1.55), (4, 20, -9)), ((1.72, -.2, 1.15), (1.35, 2.15, 1.60), (6, 70, 10)), ((.22, 1.62, .92), (3.0, 1.0, 1.45), (12, 4, -7)),
                          ((-2.25, -.2, -.05), (1.45, 1.70, 1.7), (0, 40, 0)), ((2.22, -.2, -.05), (1.45, 1.45, 1.7), (0, 10, 5)), ((-1.72, 1.35, .25), (1.65, 1.25, 1.5), (0, 130, 8)),
                          ((1.72, 1.20, .15), (1.55, 1.25, 1.5), (5, 220, -10)), ((-.55, 1.75, -.45), (1.9, 1.10, 1.7), (0, 80, 4)), ((-1.65, -.2, -1.70), (2.0, 2.1, 2.0), (0, 15, 0)),
                          ((1.75, -.2, -1.62), (1.9, 1.9, 1.9), (0, 250, 0)), ((.05, .4, -1.95), (2.2, 1.7, 1.6), (0, 100, 0)), ((-1.1, 1.3, -1.15), (1.4, 1.1, 1.4), (0, 10, 0)), ((.95, 1.25, -.75), (1.5, 1.2, 1.4), (0, 60, 0))):
        b.boulder(at, size, b.pick(rock), faces=17, detail=2, rot=rot, dent=(.07, .55))
    for at, size in (((-2.45, 0, 1.35), .75), ((2.40, 0, 1.25), .85), ((-.78, 0, 2.02), .42), ((1.02, 0, 1.98), .55), ((2.05, 0, 2.00), .50), ((-2.2, 0, 2.05), .46),
                     ((.95, 1.95, 1.15), .52), ((-1.15, 1.85, 1.00), .60), ((2.62, 0, -.95), .70), ((-2.62, 0, -.90), .60), ((-1.55, 0, 2.55), .28), ((1.6, 0, 2.6), .26), ((-1.0, 0, 1.92), .5), ((1.42, 0, 2.05), .34),
                     ((-2.05, 1.35, .95), .62), ((2.10, 1.10, .85), .66), ((1.15, 2.25, .35), .60), ((-1.35, 2.35, -.40), .55), ((2.25, 1.0, -.85), .7), ((-2.2, 1.35, -.95), .6), ((.35, 2.2, -1.2), .7)):
        b.boulder(at, size, b.pick(rock), faces=8)

    # The tree that came down and opened the hill: its roots over the mouth, its trunk back across the stones.
    root, crown = Vector((-.42, 3.02, .95)), Vector((1.75, 3.10, -2.30))
    with b.at(root, (-24, -24, 6)):
        root_plate(b, 1.45)
    b.trunk([(tuple(root.lerp(crown, t) + Vector((.10 * sin(4 * t), -.12 * sin(pi * t), 0))), q) for t, q in ((0, .50), (.12, .40), (.45, .35), (.8, .30), (1, .27))], "#5b4c3b",
            roots=0, flare=1.15, sides=11, cut=M.wood("#7d6748"), grain="z")
    along = (crown - root).normalized()
    for k in range(8):          # it snapped off up there
        p = crown + Vector((sin(k * .785) * .17, cos(k * .785) * .18, 0)) - along * .05
        b.limb([(p, .075), (p + along * b.rng.uniform(.15, .50) + Vector((0, b.vary(.04), 0)), .006)], M.wood("#7d6748"), sides=4)
    for t, way, ln, q in ((.42, (-.75, .9, -.35), 1.15, .12), (.58, (.75, .85, .15), 1.20, .11), (.78, (-.7, .75, -.3), .95, .09), (.90, (.6, .7, -.2), .80, .08)):
        b.bough(tuple(root.lerp(crown, t) + Vector((0, .12, 0))), way, ln, q, "#64543f", depth=1, forks=2, bend=.4, rise=0)

    # Something in there is looking out.
    for s in (-1, 1):
        b.ball((.30 + s * .10, .74, 1.45), (.034, .021, .014), M.glass("#c9a03c"), rot=(0, 0, s * 14), sides=6, rows=4, dirt=0)

    # Leavings.
    ribs(b, (-1.02, .04, 2.42), (0, 62, -10), .95, pairs=6)
    beast_skull(b, (1.18, .22, 2.45), (-16, 24, 9), .66, horns="stag")
    man_skull(b, (.38, .16, 2.72), (-34, -24, 20), .36, jaw=False)
    for i in range(16):
        a, q = b.rng.uniform(-1.3, 1.3), b.rng.uniform(.5, 1.55)
        x, z, t = q * sin(a) * 1.35, 1.35 + q * cos(a), b.rng.random() * 6
        bone(b, (x, .13, z), (x + .30 * sin(t), .13 + b.vary(.03), z + .30 * cos(t)), b.rng.uniform(.024, .038))
    claw_marks(b, (-.10, .135, 2.02), 8, .80)
    claw_marks(b, (.55, .12, 2.28), -24, .62)
    claw_marks(b, (-.62, .12, 1.80), 30, .55)
    for at, rot in (((-1.28, 1.02, 1.98), (84, -14, 14)), ((1.30, .92, 1.86), (80, 14, -10))):
        claw_marks(b, at, 0, .55, rot=rot, color="#8b8474", gap=.085, wide=.014)
    bramble(b, (-2.35, 0, 1.75), .80, .85, 7)
    bramble(b, (2.42, 0, 1.70), .70, .75, 6)
    bramble(b, (-1.9, 1.75, -.35), .75, .60, 5)
    for at, way in (((-1.95, .72, 2.05), (0, -1, .5)), ((2.2, .62, 2.0), (.3, -1, .4)), ((-1.05, 1.55, 1.75), (0, -1, .5)), ((1.05, 1.45, 1.70), (.2, -1, .4)), ((.2, .16, 1.95), (1, .4, .2)), ((-.4, .15, 2.55), (-1, .5, .3))):
        fur(b, at, way)
    for i in range(16):         # ferns and grass wherever there is earth between the stones
        a = b.rng.uniform(.6, 5.7)
        q = b.rng.uniform(1.6, 2.6)
        b.tuft((q * sin(a), 0, q * cos(a) - .2), .52, "#55653a", spray="fern", n=3, lean=.6)
    for x, y, z in ((-.95, 2.45, .35), (1.0, 2.45, .55), (-1.7, 2.3, .2), (1.6, 2.15, .15), (.7, 2.0, -.9), (-.8, 2.4, -.7), (-2.2, 1.4, .35), (2.2, 1.15, .3)):
        b.tuft((x, y, z), .40, "#5f6b3a", n=3, lean=.5)
        b.card("moss", (x, y - .02, z + .35), (b.vary(.3), -1, .6), .5, .42, "#4f5a2c", face=(0, .6, 1), normal=(0, 1, .5), sway=.15)
    b.tufts([(-2.8, 2.7), (-2.9, -2.7), (2.9, -2.7), (2.8, 2.7)], 22, .36)
    return b


# ---------------------------------------------------------------- spider nest
SILK = [M.straw(c) for c in ("#a9a79a", "#b8b6a9", "#989687")]


def web(b, surface, nu, nv, gone, *, color=None, thick=.016, tear=.45, **kw):
    """A sheet of old web: surface(u, v) -> point; gone(u, v) -> True where it has rotted through.
    tear: how far (in cells) the threads round a hole have pulled out of line."""
    keep = {(i, j) for i in range(nu) for j in range(nv) if not gone((i + .5) / nu, (j + .5) / nv)}

    def knot(i, j):
        if not (0 < i < nu and 0 < j < nv) or all(c in keep for c in ((i, j), (i - 1, j), (i, j - 1), (i - 1, j - 1))):
            return Vector(surface(i / nu, j / nv))
        return Vector(surface((i + b.vary(tear)) / nu, (j + b.vary(tear)) / nv))
    pts = [[knot(i, j) for i in range(nu + 1)] for j in range(nv + 1)]
    w, half = nu + 1, (nu + 1) * (nv + 1)
    verts = [None] * (2 * half)
    for j in range(nv + 1):
        for i in range(nu + 1):
            n = (pts[j][min(nu, i + 1)] - pts[j][max(0, i - 1)]).cross(pts[min(nv, j + 1)][i] - pts[max(0, j - 1)][i])
            n = n.normalized() * thick / 2 if n.length > 1e-9 else Vector((0, thick / 2, 0))
            verts[j * w + i], verts[half + j * w + i] = pts[j][i] + n, pts[j][i] - n
    faces = []
    for i, j in keep:
        a, c = j * w + i, (j + 1) * w + i
        faces += [(a, a + 1, c + 1, c), (half + c, half + c + 1, half + a + 1, half + a)]
        for (di, dj), (p, q) in zip(((0, -1), (1, 0), (0, 1), (-1, 0)), ((a, a + 1), (a + 1, c + 1), (c + 1, c), (c, a))):
            if (i + di, j + dj) not in keep:
                faces.append((p, half + p, half + q, q))
    used = {k: n for n, k in enumerate(sorted({v for f in faces for v in f}))}
    b.solid([verts[k] for k in used], [tuple(used[v] for v in f) for f in faces], color or b.pick(SILK), **{"crease": 70, "ao": .7, "dirt": .35, **kw})


def strand(b, p, q, r=.016, sag=.06, n=4):
    """One rope of silk."""
    p, q = Vector(p), Vector(q)
    b.limb([(p.lerp(q, i / n) - Vector((0, sag * (q - p).length * sin(pi * i / n), 0)), r * (1.5 if i in (0, n) else 1)) for i in range(n + 1)], b.pick(SILK), sides=3, crease=90, ao=.6, dirt=.35)


def veil(b, a, c, d, e, *, sag=.12, holes=.5, seed=0.0, nu=12, nv=10):
    """Web hung between four points (low left, low right, high right, high left): edges pulled in between them, holes torn in it."""
    A, C, D, E = (Vector(p) for p in (a, c, d, e))

    def surface(u, v):
        x = .5 + (u - .5) * (1 - .34 * sin(pi * v))
        y = .5 + (v - .5) * (1 - .34 * sin(pi * u))
        p = (A.lerp(C, x)).lerp(E.lerp(D, x), y)
        n = (C - A).cross(E - A).normalized()
        return p + n * (sag * sin(pi * u) * sin(pi * v) + .05 * rough((u * 3, v * 3, seed), .8)) - Vector((0, sag * .6 * sin(pi * u) * sin(pi * v), 0))
    web(b, surface, nu, nv, lambda u, v: rough((u * 5, v * 5, seed), 1.0) + .35 * rough((u * 5, v * 5, seed + 3), .35) > 1.0 - holes and .06 < u < .94)
    for u in (0, .28, .62, 1):
        b.limb([(surface(u, i / 5), .018) for i in range(6)], b.pick(SILK), sides=3, crease=90, ao=.6, dirt=.35)
    for v in (0, .35, .7, 1):
        b.limb([(surface(i / 5, v), .018) for i in range(6)], b.pick(SILK), sides=3, crease=90, ao=.6, dirt=.35)


def egg(b, at, r):
    """A silk egg sac, lumpy with what is inside."""
    b.ball(at, (r * b.rng.uniform(.85, 1), r * b.rng.uniform(1.0, 1.2), r * b.rng.uniform(.85, 1)), M.plaster(b.rng.choice(("#b5aa80", "#c0b590", "#a69b72"))), rot=(b.vary(20), 0, b.vary(20)), sides=9, rows=7,
           dent=(.05 * r, .5 * r), dirt=.8)


def cocoon(b, top, length, r, *, hang=.4, lean=(0, 0, 0), boots=False):
    """Somebody wrapped up for later, hanging from ``top``."""
    with b.at(top, lean):
        if hang:
            for k in range(3):
                strand(b, (.05 * sin(k * 2.1), 0, .05 * cos(k * 2.1)), (.10 * sin(k * 2.1), -hang - .08, .10 * cos(k * 2.1)), .018, 0, 2)
        with b.at((0, -hang - length, 0)):
            rows = [(0, .30, .26), (.08, .48, .40), (.28, .62, .55), (.50, .86, .72), (.70, 1.0, .82), (.82, .72, .66), (.90, .66, .64), (.97, .42, .42), (1, .12, .12)]
            b.body([(y * length, x * r, z * r) for y, x, z in rows], b.pick(SILK), sides=11, dent=(.05 * r, .4 * r), crease=70, dirt=.4)
            for k in range(8):          # windings
                y = length * (.08 + .105 * k)
                w = max(.02, float(sum(x * max(0, 1 - abs(y / length - yy) / .16) for yy, x, _ in rows) / sum(max(0, 1 - abs(y / length - yy) / .16) for yy, _, _ in rows)))
                b.ring((0, y, 0), (w * r * 1.03, w * r * .88), .018, b.pick(SILK), rot=(b.vary(16), 0, b.vary(18)), sides=9, tube=3, dirt=.3)
            if boots:
                for s in (-1, 1):
                    b.box((s * .08, -.03, .02), (.12, .26, .13), M.leather("#3f3024"), rot=(8, 0, s * 5), bevel=.03)
                    b.box((s * .09, -.14, .08), (.12, .09, .25), M.leather("#3a2c21"), rot=(18, 0, s * 5), bevel=.03)


def shelf_fungus(b, at, yaw, size, count=3):
    """Pale brackets growing up a dead trunk."""
    with b.at(at, (0, yaw, 0)):
        for k in range(count):
            r = size * b.rng.uniform(.6, 1.1)
            b.ball((b.vary(size * .6), k * size * .62, 0), (r, r * .24, r * .8), b.pick([M.bone("#a69a7c"), M.bone("#8f8468")]), sides=9, rows=5)


@model("buildings/lair_spider_nest.glb", ao_reach=1.1)
def spider_nest():
    b = Build(14, dirt=1.0)
    bark = "#35302c"
    ground_patch(b, (0, 0, .1), 2.75, 2.65, M.earth("#4a4033"), .16)
    for k in range(14):         # what was dug out of the hole
        a = 2 * pi * k / 14
        b.boulder((1.35 * sin(a) + b.vary(.1), 0, .45 + 1.25 * cos(a)), (.8, b.rng.uniform(.5, .7) - .2 * cos(a), .7), M.earth("#443c31"), faces=7, detail=0)

    # Dead trees leaning in over the hole. Each: foot, top, thickness.
    trees = (((-2.05, -1.95), (-1.15, 4.7, -1.55), .32), ((2.10, -1.85), (1.35, 5.2, -1.60), .34), ((-2.45, .45), (-1.75, 3.7, .10), .24), ((2.45, .55), (1.85, 3.3, .15), .23), ((.35, -2.6), (.10, 4.0, -2.3), .22))
    tips = []
    for i, ((x, z), (tx, ty, tz), r) in enumerate(trees):
        bow = Vector((b.vary(.25), 0, b.vary(.25)))
        path = [Vector((x, -.2, z)).lerp(Vector((tx, ty, tz)), t) + bow * sin(pi * t) for t in (0, .3, .65, 1)]
        path.append(path[3] + (path[3] - path[2]) * .30 + Vector((b.vary(.25), .1, b.vary(.2))))
        b.trunk([(tuple(p), r * k) for p, k in zip(path, (1, .74, .52, .24, .03))], bark, roots=5, flare=1.7, sides=8)
        for k in range(4 if i < 4 else 2):
            t = .45 + .16 * k + b.vary(.05)
            at = path[1].lerp(path[3], (t - .3) / .7)
            way = Vector((-x * .35 + b.vary(1.2), b.rng.uniform(.5, 1.1), -z * .35 + b.vary(1.2))) if k % 2 else Vector((x * .35 + b.vary(.6), b.rng.uniform(.8, 1.4), z * .3 + b.vary(.8)))
            tips += b.bough(tuple(at), way, b.rng.uniform(.9, 1.35), r * .34, bark, depth=1, forks=2, bend=.45, rise=.02, sides=5)

    # The funnel: silk drawn up from a black hole and stretched to nine points, tipped towards whoever comes.
    points = 9
    with b.at((0, .92, .50), (24, 0, 0)):
        reach = [b.rng.uniform(1.65, 2.05) for _ in range(points)]

        def funnel(u, v):
            k = int(u * points) % points
            f = u * points - int(u * points)
            rim = reach[k] + (reach[(k + 1) % points] - reach[k]) * f
            rim *= 1 - .30 * sin(pi * f) * v ** 2
            r = .50 + (rim - .50) * v ** 1.15
            a = 2 * pi * u
            return Vector((r * sin(a), -.62 + 1.05 * (1 - (1 - v) ** 2.6) + .28 * v * v - .07 * sin(pi * f) * v + .02 * rough((r * sin(a), r * cos(a), 3), .4), r * cos(a)))
        web(b, funnel, points * 5, 9, lambda u, v: v > .35 and rough((u * 21, v * 3.4, 5), .9) > .66, tear=.35, thick=.02)
        b.lathe([(.515, -.56), (.42, -.75), (.36, -1.3)], M.plain("#060504"), sides=14, dirt=0)
        m = b._space[-1].copy()
        for k in range(points):
            b.limb([(funnel(k / points + 1e-6, v) + Vector((0, .012, 0)), .022) for v in (.06, .3, .55, .8, 1)], b.pick(SILK), sides=3, crease=90, ao=.6, dirt=.35)
        for v in (.30, .52, .74, .93):
            b.limb([(funnel(k / 36 % 1, v) + Vector((0, .012, 0)), .014) for k in range(37)], b.pick(SILK), sides=3, crease=90, ao=.6, dirt=.35)
    anchors = [m @ funnel(k / points + 1e-6, 1) for k in range(points)]
    hold = [(0, -.05, 2.75), (1.75, -.05, 2.5), (2.42, .9, .55), (2.0, 1.9, -1.5), (1.5, 2.9, -1.6), (-1.4, 2.7, -1.6), (-1.95, 1.8, -1.6), (-2.35, 1.0, .40), (-1.6, -.05, 2.5)]
    for p, q in zip(anchors, hold):
        strand(b, p, q, .026, .04)
        strand(b, p, Vector(q) + Vector((b.vary(.3), .35 if q[1] > 0 else 0, b.vary(.3))), .014, .05)

    # Veils between the trees.
    veil(b, (-1.72, 1.9, -1.80), (1.85, 1.6, -1.75), (1.55, 4.3, -1.65), (-1.35, 4.0, -1.60), sag=.35, holes=.35, seed=2, nu=18, nv=12)
    veil(b, (-2.30, .9, .50), (-2.05, 1.0, -1.80), (-1.50, 3.6, -1.65), (-1.90, 3.0, .20), sag=-.25, holes=.45, seed=5)
    veil(b, (2.10, .9, -1.75), (2.42, .8, .60), (2.05, 2.7, .30), (1.65, 3.7, -1.65), sag=-.25, holes=.45, seed=8)
    for i in range(16):
        p, q = b.rng.sample(tips, 2)
        if (p - q).length < 2.6:
            strand(b, p, q, .014, .10)

    # The larder and the nursery. Each bundle has its bough.
    for path, k in ((((1.93, 2.75, .20), (1.82, 3.08, .42), (1.58, 3.10, .68), (1.22, 3.28, .90)), 1.0), (((-1.88, 2.9, .18), (-1.72, 3.10, .40), (-1.42, 3.14, .68), (-1.10, 3.05, 1.02), (-.95, 3.22, 1.2)), .85),
                    (((-1.25, 3.7, -1.62), (-.85, 3.86, -1.42), (-.35, 3.80, -1.18), (.05, 3.98, -.95)), .85)):
        b.tube(path, [.085 * k, .070 * k, .052 * k, .030 * k, .012][:len(path) - 1] + [.010], M.bark(bark), sides=6, per=3, crease=80)
    cocoon(b, (1.60, 3.09, .66), 1.20, .27, hang=.55, lean=(0, 20, 4), boots=True)
    cocoon(b, (-1.42, 3.12, .68), .85, .20, hang=.75, lean=(0, -30, -5))
    cocoon(b, (-.35, 3.78, -1.18), .70, .17, hang=.55)
    cocoon(b, (2.05, .30, 1.62), 1.25, .27, hang=0, lean=(-74, 40, 0), boots=False)
    for x, z, r in ((-1.55, 1.35, .36), (-1.95, 1.05, .30), (-1.25, 1.72, .27), (-1.80, 1.62, .22), (-1.52, 1.98, .19), (-2.12, 1.42, .19), (1.30, -.05, .30), (1.62, .22, .24), (-.95, -.75, .28), (-.62, -1.0, .22)):
        egg(b, (x, .10 + r * .75 + (.45 if z < .5 else 0), z), r)
    for at, r in (((-1.30, .62, 1.50), .20), ((-1.72, .62, 1.30), .22)):
        egg(b, at, r)
    for i in range(8):          # tied down where they lie
        a, off = (.5, 2.0)[i % 2] + b.vary(.3), (i // 2 - 1.5) * .24
        c, out = Vector((-1.62 + off * cos(a), 0, 1.52 - off * sin(a))), Vector((sin(a), 0, cos(a)))
        path = [c + out * k + Vector((0, y * (1 - abs(off) * .5), 0)) for k, y in ((-.80, .02), (-.52, .56), (0, .90), (.52, .60), (.85, .02))]
        b.tube(path, .017, b.pick(SILK), sides=3, per=3, crease=90, dirt=.35)

    for (x, z), yaw, y in (((-1.86, -1.62), 20, .9), ((1.92, -1.52), -20, .7), ((-2.18, .62), 30, .6), ((2.20, .72), -30, .5)):
        shelf_fungus(b, (x, y, z), yaw, .17, 4)
    for i in range(9):          # toadstools as pale as everything else here
        x, z = 1.0 + b.vary(.45), 2.0 + b.vary(.30)
        h = b.rng.uniform(.14, .30)
        b.limb([((x, 0, z), .030), ((x + .02, h, z), .020)], M.bone("#9d937a"), sides=5)
        b.ball((x + .02, h, z), (.075 + h * .15, .05, .075 + h * .15), M.bone("#b1a68b"), sides=8, rows=5)
    man_skull(b, (.42, .20, 2.15), (-30, -14, 10), .38, jaw=False)
    ribs(b, (-.45, .12, 2.35), (0, 80, 6), .62, pairs=5)
    for i in range(9):
        a, q = b.rng.uniform(-1.1, 1.1), b.rng.uniform(1.7, 2.5)
        x, z, t = q * sin(a), q * cos(a), b.rng.random() * 6
        bone(b, (x, .10, z), (x + .26 * sin(t), .11, z + .26 * cos(t)), .026)
    b.tufts([(-2.8, 2.7), (-2.9, -2.7), (2.9, -2.7), (2.8, 2.7)], 16, .34, "#77744f")
    return b
