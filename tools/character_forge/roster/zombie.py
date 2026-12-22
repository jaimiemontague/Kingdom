"""Zombie: a drowned farmhand weeks in the ground. Jaw hanging crooked, shirt in strips, one sleeve, one boot, rope still on his wrist, arms out."""
from math import cos, pi, radians, sin

from mathutils import Vector
from mathutils.kdtree import KDTree
from mathutils.noise import seed_set
import numpy as np

from body import ARM, HEAD, LEG, along, boot, head_point, head_space
from kit import M, Sculpt, mix, ragged, rough, smoothstep, spline, tint, turn
from rig import Clip, Humanoid, chain, keys
from roster._undead import add, gait, noise, with_bones

SKIN, PALLID, BRUISE, DRY = M.skin("#a9b087"), M.skin("#c5c7a1"), M.skin("#6a4b4a"), M.skin("#2a1b18")
VEST, VEST_DARK, SHIRT, SHIRT_DARK = M.cloth("#7d3a2f"), M.cloth("#4b2520"), M.cloth("#8d7a55"), M.cloth("#594a31")
BREECHES, BREECHES_DARK, LEATHER, ROPE = M.cloth("#6b6250"), M.cloth("#41392d"), M.leather("#42301f"), M.cloth("#8c7a56")
HAIR, TOOTH, NAIL, BONE = M.fur("#2f2923"), M.bone("#85775a"), M.bone("#33271e"), M.bone("#a08e69")
MOSS, SOIL, ROOT, HOLLOW = M.fur("#525a2c"), M.bone("#43321f"), M.wood("#5c4732"), M.plain("#150d0b")
TRUNK = chain("hips", "spine", "chest", soft=.06)
HINGE, OPEN = Vector((0, .100, -.010)), (19, 5, 7)       # the jaw is sculpted this far open, slewed to one side


def bump(p, at, size):
    return pow(2.718, -sum(((a - b) / c) ** 2 for a, b, c in zip(p, at, size)))


def rot(p, c, deep=0.0):
    """Dead skin: pallid patches, purple-brown blotches, darker still the larger ``deep`` is."""
    c = mix(c, PALLID, .55 * max(0, rough(p, .13, 3)))
    return mix(c, BRUISE, min(.95, max(0, deep + 1.1 * max(0, rough(p, .075, 8) - .20))))


# ------------------------------------------------------------------------- head
SKULL = np.array(spline([(-.050, .036, .066, .042), (-.040, .056, .092, .054), (-.020, .074, .106, .070), (.012, .090, .114, .090), (.050, .101, .119, .114),
                         (.095, .114, .125, .136), (.125, .126, .126, .147), (.160, .124, .127, .154), (.195, .121, .132, .158), (.228, .128, .134, .160),
                         (.265, .128, .125, .152), (.300, .111, .103, .132), (.328, .076, .066, .094), (.343, .028, .030, .036)], 6))


def on_skull(a, y, grow=0.0):
    """Point on the skull at angle a (radians, 0 front, + his left) and height y, in ``head_space`` units."""
    rx, front, back = (float(np.interp(y, SKULL[:, 0], SKULL[:, k])) + grow for k in (1, 2, 3))
    x, z = sin(a), cos(a)
    r = (abs(x) ** 2.2 + abs(z) ** 2.2) ** (-1 / 2.2)
    return Vector((rx * x * r, y, (front if z > 0 else back) * z * r))


def carve(x, y):
    """Relief of a face with nothing left under the skin."""
    q = (abs(x), y)
    d = .021 * bump(q, (.044, .197), (.040, .013)) - .046 * bump(q, (.049, .159), (.031, .025)) + .015 * bump(q, (.080, .124), (.026, .018))
    d -= .034 * bump(q, (.080, .060), (.032, .040)) + .009 * bump(q, (.036, .104), (.012, .024))
    d += (.010 + .029 * smoothstep(.190, .108, y)) * smoothstep(.206, .176, y) * smoothstep(.078, .098, y) \
        * pow(2.718, -(x / (.0105 + .007 * smoothstep(.150, .100, y))) ** 2)
    d += .009 * bump(q, (.018, .098), (.008, .009)) - .030 * bump((x, y), (-.012, .100), (.011, .013))      # one side of the nose is gone
    d += .006 * bump(q, (0, .067), (.034, .005)) + .007 * bump(q, (0, .026), (.030, .006))                  # what is left of the lips
    d += .017 * bump(q, (0, -.012), (.026, .018)) - .008 * bump(q, (0, .010), (.030, .007))
    return d - .004 * sum(bump(q, (0, .232 + .019 * i), (.070, .0035)) for i in range(3))


def face_colour(p, x, y, inside):
    q = (abs(x), y)
    c = rot(p, SKIN, .30 * bump(q, (.080, .060), (.034, .040)) + .15 * smoothstep(.05, -.04, y))
    c = tint(c, 1 - .42 * bump(q, (.080, .062), (.026, .034)))
    c = mix(c, DRY, .95 * min(1, 1.6 * bump(q, (.049, .158), (.038, .033))))
    c = mix(c, DRY, .95 * bump((x, y), (-.012, .101), (.011, .013)) + .5 * bump(q, (.014, .093), (.006, .005)))
    c = mix(c, DRY, .85 * smoothstep(.080, .052, abs(x)) * smoothstep(.030, .036, y) * smoothstep(.062, .056, y))
    c = mix(c, DRY, .75 * smoothstep(.054, .036, abs(x)) * max(bump((y,), (.060,), (.006,)), bump((y,), (.033,), (.006,))))
    c = mix(c, BRUISE, .85 * bump((x, y), (-.070, .245), (.034, .024)))                                     # the blow that did it
    c = mix(c, DRY, .95 * bump((x, y), (-.070, .247), (.020, .010)))
    hairline = smoothstep(.235, .290, y + .10 * smoothstep(.04, -.06, p[2]) + .018 * rough(p, .05, 2))
    return mix(mix(c, HAIR, .55 * hairline), HOLLOW, inside)


def head(s):
    """Cranium, slack cheeks and hanging jaw in one skin, open at the mouth; teeth, eyes and what the worms left of the ears."""
    s.rig.add("jaw", "head", head_point(s, HINGE))
    slack = turn(*OPEN)
    rows = [(y, 0) for y in np.arange(-.050, .030, .0110)] + [(.033, 0), (.0335, 1), (.046, 1), (.0595, 1), (.060, 0)] \
        + [(y, 0) for y in np.arange(.066, .214, .0092)] + [(y, 0) for y in np.linspace(.224, .343, 7)]
    sides, verts, faces, share, paints = 34, [], [], [], []
    for y, inside in rows:
        for k in range(sides):
            u = 2 * pi * k / sides
            p = on_skull(u - .50 * sin(u), y)
            x, front = p.x, smoothstep(0, .06, p.z)
            deep = inside * front * smoothstep(.047, .031, abs(x))
            p.z += carve(x, y) * front - .052 * deep
            p.x *= 1 - .085 * bump((p.y, p.z), (.196, .055), (.030, .050))                                  # temples
            soft = .004 + .070 * smoothstep(.030, .085, abs(x))
            w = smoothstep(.047 + soft, .047 - soft, y) * smoothstep(-.060, .030, p.z)
            verts.append(p.lerp(HINGE + slack @ (p - HINGE), w))
            share.append(w)
            paints.append(face_colour(p, x, y, deep))
    n = len(rows)
    for i in range(n - 1):
        faces += [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k) for k in range(sides)]
    faces += [tuple(range(sides)), tuple(range((n - 1) * sides, n * sides))]
    tree = KDTree(len(verts))
    for i, v in enumerate(verts):
        tree.insert(v, i)
    tree.balance()
    at = s.rig["head"]
    weights = lambda p: ("head", "jaw", share[tree.find([(a - b) / k for a, b, k in zip(p, at, HEAD)])[1]])     # noqa: E731
    with head_space(s):
        s.solid(verts, faces, SKIN, weights, crease=70, paint=lambda p, c: paints[tree.find(p)[1]], edge=.7, dirt=.8)
        for k in (-1, 1):
            s.ball((.048 * k, .156, .0760), (.0185, .0180, .0165), M.plain("#a6aa96"), "head", sides=8, rows=5, glow=.22, ao=.35, dirt=0)
            s.ball((.0465 * k, .155, .0890), (.0080, .0085, .0050), M.plain("#8f988f"), "head", sides=6, rows=4, glow=.15, ao=.3, dirt=0)
            sag, lid = .005 if k > 0 else 0, tint(mix(SKIN, BRUISE, .65), .55)
            s.limb([((.018 * k, .164, .084), .0060), ((.037 * k, .1735 - sag, .0905), .0095), ((.059 * k, .1735 - sag * 1.6, .0880), .0095), ((.080 * k, .160, .072), .0060)],
                   lid, "head", sides=6, dirt=0)
            s.limb([((.020 * k, .150, .084), .0050), ((.048 * k, .1385, .0880), .0075), ((.078 * k, .150, .073), .0050)], lid, "head", sides=6, dirt=0)
        teeth(s)
        ear = [(0, -.042), (.013, -.036), (.017, -.016), (.027, .004), (.030, .024), (.020, .041), (.002, .046), (-.013, .036), (-.012, .010), (-.010, -.034)]
        bitten = [(0, -.040), (.012, -.034), (.015, -.018), (.022, -.006), (.012, .002), (.017, .013), (.004, .012), (-.003, .026), (-.013, .030), (-.012, .008), (-.010, -.032)]
        for k, outline in ((1, bitten), (-1, ear)):
            with s.at((.122 * k, .138, -.018), rot=(0, 24 * k, -10 * k)):
                s.plate([(-y, x) for y, x in outline], .013, mix(SKIN, BRUISE, .35), "head", rot=(0, 90, 0), bevel=.004)
                s.ball((.006 * k, -.004, -.004), (.005, .020, .010), DRY, "head", sides=6, rows=3, dirt=0)
    hair(s)


def teeth(s):
    """Long brown pegs in shrunken gums, uneven, several missing."""
    def row(bone, y, angles, reach, long, gone):
        s.limb([(reach(a) + Vector((0, y, -.004)), (.008, .009)) for a in np.radians(range(-60, 61, 20))], mix(BRUISE, DRY, .55), bone, sides=5, front=(0, 1, 0), dirt=0)
        for i, d in enumerate(angles):
            if i in gone:
                continue
            a, n = radians(d + 4 * (noise(i, y) - .5)), noise(i, 5 + y)
            root = reach(a) + Vector((0, y, 0))
            tip = root + Vector((.005 * (n - .5), long * (.75 + .5 * n), -.003 + .006 * noise(i, 9)))
            s.limb([(root, (.0080, .0060)), (root.lerp(tip, .55), (.0078, .0060)), (tip, (.0052, .0035))], tint(TOOTH, .60 + .55 * noise(i, 2)), bone, sides=4, crease=50, ao=.6, dirt=.6)
    row("head", .063, range(-56, 57, 14), lambda a: Vector((.046 * sin(a), 0, .052 + .062 * cos(a))), -.021, (6,))
    with s.at(HINGE, rot=OPEN), s.at(-HINGE):
        row("jaw", .026, range(-52, 53, 13), lambda a: Vector((.042 * sin(a), 0, .050 + .058 * cos(a))), .021, (1, 5))


def hair(s):
    """Thin wet strands: plastered to the skull, hanging in rat's tails round the back, a few across the brow."""
    r = s.rig
    for name, p in (("lock.L", (.128, .13, -.03)), ("lock.B", (0, .11, -.155)), ("lock.R", (-.128, .13, -.03))):
        a = head_point(s, p)
        r.dangle(name, "head", [a, a + Vector((0, -.16, 0))], stiff=.55, drag=.12, limit=(-16, 20))
    with head_space(s):
        for i in range(34):
            d = 62 + 236 * ((i * .618) % 1)                                                                 # over his left ear, round the back, to the right one
            a, high = radians(d), .336 - .100 * noise(i, 2) ** 1.5
            loose = smoothstep(62, 110, d) * smoothstep(298, 250, d)
            low = .150 - (.05 + .16 * noise(i, 7)) * (.35 + .65 * loose)
            lock = "lock.L" if d < 125 else "lock.R" if d > 235 else "lock.B"
            path = []
            for j in range(6):
                t = j / 5
                y = high + (low - high) * t
                b = a + .10 * sin(3 * t + i) * t + (.35 * (1 - t) ** 2 if i % 3 else 0) * (1 if d < 180 else -1)
                p = on_skull(b, max(y, .135), .0035 + .003 * (i % 3))
                path.append((Vector((p.x * (1 + .10 * max(0, .135 - y) * 6), y, p.z)), (.0095 - .0015 * (i % 3)) * min(1, .25 + 4 * t) * (1 - .82 * t ** 1.6)))
            s.limb(path, tint(HAIR, .65 + .8 * noise(i, 4)), chain("head", lock, soft=.03), sides=3, crease=70, grain="y", dirt=.6,
                   front=lambda j, a=a: (sin(a), 0, cos(a)))
        for i, (x0, x1, low) in enumerate(((.030, .066, .175), (.010, .030, .205), (-.020, -.052, .120), (.052, .092, .140), (-.050, -.088, .185), (-.004, -.024, .222))):
            path = []
            for j in range(6):
                t = j / 5
                x, y = x0 + (x1 - x0) * t + .004 * sin(7 * t + i), .332 + (low - .332) * t
                path.append((Vector((x, y, on_skull(np.arcsin(min(.95, abs(x) / .13)), y).z + max(0, carve(x, y)) + .005)), .0066 * min(1, .3 + 4 * t) * (1 - .8 * t)))
            s.limb(path, tint(HAIR, .8 + .1 * i), "head", sides=3, crease=70, grain="y", dirt=.6)


# ------------------------------------------------------------------------- trunk
def shell(rig):
    """The starved trunk: rows of (y, half width, front, back)."""
    h, c, n = rig["hips"].y, rig["chest"].y, rig["neck"].y
    return np.array(spline([(h - .110, .100, .085, .090), (h - .040, .146, .104, .118), (h + .030, .143, .094, .114), (h + .100, .122, .078, .100), (c - .080, .125, .084, .100),
                            (c - .020, .143, .103, .108), (c + .050, .158, .120, .118), (c + .120, .164, .124, .127), (c + .175, .158, .108, .126), (c + .210, .128, .082, .106),
                            (n - .018, .076, .058, .076), (n + .004, .048, .046, .052)], 5))


def on_body(rig, a, y, grow=0.0):
    """Point on the trunk at angle a (radians, 0 front, + his left) and height y."""
    w, f, b = (float(np.interp(y, rig.shell[:, 0], rig.shell[:, k])) + grow for k in (1, 2, 3))
    x, z = sin(a), cos(a)
    r = (abs(x) ** 2.3 + abs(z) ** 2.3) ** (-1 / 2.3)
    return Vector((w * x * r, y, (f if z > 0 else b) * z * r))


def trunk(s):
    """Skin shrunk on to ribs, blades and backbone, with a dry hole under the left arm where two ribs show."""
    rig = s.rig
    c, sh = rig["chest"].y, rig["shoulder.L"].y
    hole = lambda a, y: bump((a, y), (.98, c + .010), (.32, .046))                                          # noqa: E731

    def relief(a, y):
        b = abs(a)
        margin = c - .075 + .070 * pow(2.718, -(a / .62) ** 2)
        cage = smoothstep(margin - .012, margin + .020, y) * smoothstep(c + .190, c + .135, y) * smoothstep(.08, .28, b) * smoothstep(2.9, 2.5, b)
        d = .0095 * cage * cos(2 * pi * (y + .030 * (1 + cos(a))) / .046)
        d -= .022 * max(0, cos(a)) * bump((y,), (c - .105,), (.055,)) + .005 * bump((a, y), (0, c + .09), (.10, .08))
        d += .009 * bump((b,), (pi,), (.10,)) * (.5 + .5 * cos(2 * pi * y / .040)) + .014 * bump((b, y), (2.45, c + .11), (.30, .06))
        line = sh + .018 + .012 * min(1, b / .75)                                                          # the pits either side of the collarbones
        d += -.015 * smoothstep(1.2, .8, b) * (bump((y,), (line + .026,), (.014,)) + .6 * bump((y,), (line - .024,), (.014,)))
        return d - .038 * hole(a, y)
    ys = np.concatenate([[rig.shell[0, 0]], np.linspace(c - .30, c - .11, 5), np.arange(c - .095, c + .225, .0128), [c + .245, rig.shell[-1, 0]]])
    angles = np.radians([*range(-33, 150, 11), *range(153, 320, 27)])
    n, verts, faces = len(angles), [], []
    for y in ys:
        verts += [on_body(rig, a, y, relief(a if a < pi else a - 2 * pi, y)) for a in angles]
    for i in range(len(ys) - 1):
        faces += [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for k in range(n)]
    faces += [tuple(range(n)), tuple(range((len(ys) - 1) * n, len(ys) * n))]

    def paint(p, col):
        a = np.arctan2(p[0], p[2])
        col = tint(rot(p, col, .25 * bump((p[1],), (c - .10,), (.05,))), 1 + 28 * min(0, relief(a, p[1]) + .001))
        w = hole(a, p[1])
        return mix(mix(col, BRUISE, .9 * smoothstep(.10, .45, w)), DRY, .95 * smoothstep(.40, .75, w))
    s.solid(verts, faces, SKIN, TRUNK, crease=65, paint=paint, dirt=.9)
    for y in (c + .028, c - .012):
        s.tube([on_body(rig, a, y - .030 * (a - 1), -.012 - .010 * abs(a - 1)) for a in (.55, .85, 1.15, 1.45)], [.006, .0085, .0080, .006], BONE, "chest", sides=6, per=2)
    with s.side("LR"):
        s.tube([on_body(rig, .05, sh + .008, -.012), on_body(rig, .22, sh + .020, -.002), on_body(rig, .55, sh + .027, -.001), on_body(rig, 1.00, sh + .030, .000), rig["arm.L"] + Vector((-.014, .024, .002))],
               [.0100, .0110, .0095, .0095, .0120], SKIN, "chest", sides=6, per=2, crease=80, paint=rot)
    cords = lambda a, t: 1 + .11 * max(0, cos(2 * (abs(a if a < pi else a - 2 * pi) - .62))) ** 6 - .10 * max(0, cos(a)) ** 8   # noqa: E731
    s.limb([(rig["neck"] - Vector((0, .055, 0)), .056), (rig["neck"] + Vector((0, -.006, .003)), (.047, .050)), (rig["head"] - Vector((0, .025, 0)), (.040, .046)),
            (rig["head"] + Vector((0, .050, -.010)), .045)], tint(SKIN, .9), chain("neck", "head", soft=.03), sides=16, crease=80, shape=cords, paint=lambda p, c: rot(p, c, .15))


# ------------------------------------------------------------------------- rags
def panel(rig, a0, a1, top, low, seed, *, grow=.013, tear=.10, notches=6, flare=.012, fold=.005, rip=None):
    """Cloth wrapped round the trunk from angle a0 to a1 (degrees), its hem eaten away by up to ``tear`` metres. rip: where (u) it is torn right up."""
    def fn(u, v):
        a = radians(a0 + (a1 - a0) * u)
        up = tear * ragged(u, notches, seed) + (.19 * bump((u,), (rip,), (.022,)) if rip else 0)
        y = top + (low + up - top) * v
        return on_body(rig, a, y, grow + flare * v * v + fold * (cos(7 * a + seed) * v + rough((a * .15, y, seed), .06)))
    return fn


def strip(s, angle, width, top, low, seed):
    """One long rag, narrowing and curling to a frayed end."""
    def fn(u, v):
        a = radians(angle + (u - .5) * width * (1 - .40 * v) + 5 * sin(4 * v + seed) * v)
        y = top + (low + .05 * ragged(u, 2.5, seed) - top) * v
        return on_body(s.rig, a, y, .013 + .016 * v * sin(5 * v + 2 * seed) + .010 * v * cos(2.6 * (u - .5) * pi))
    s.sheet(fn, 3, 6, .007, [SHIRT, SHIRT_DARK], TRUNK, colors=lambda u, v: int(v > .84), fade=(.72, 1.05), dirt=1.4)


def rag_tube(s, joints, inner, t0, t1, radius, colors, seed, side, *, notches=7, tear=.35, columns=16, rows=7, split=0.0, seam=0.0):
    """Sleeve or trouser leg with a torn end. t runs along the joint chain; below 0 it carries on into the body along ``inner``.
    split 0..1: how far the seam at angle ``seam`` (degrees, 0 front) has burst open at the end."""
    rig = s.rig
    path = lambda t: along(rig, joints, t) if t >= 0 else rig[joints[0]] - Vector(inner) * t                # noqa: E731

    def fn(u, v):
        t = t0 + (t1 - tear * ragged(u, notches, seed) - t0) * v
        axis = (path(t + .05) - path(t - .05)).normalized()
        f = (Vector((0, 0, 1)) - axis * axis.z).normalized()
        a, c = radians(seam) + pi + 2 * pi * (u - .5) * (1 - split * smoothstep(.15, .9, v)), path(t)
        r = radius(t) * (1 + .06 * v + .05 * cos(4 * a + seed) * v + .10 * rough((cos(a), sin(a), t * 2.2 + seed), .9))
        return c + f.cross(axis) * r * sin(a) + f * r * cos(a)
    with s.side(side):
        s.sheet(fn, columns, rows, .008, colors, chain("shoulder.L" if joints is ARM else "hips", *joints, soft=.05), colors=lambda u, v: int(v > .90 or split and abs(u - .5) > .47 and v > .3),
                fade=(.76, 1.05), dirt=1.3)


def ribbons(s, strips, top, bone, *, grow=.012):
    """A shirt front rotted into strips: [(middle, half width in degrees, lowest y, y where the gap after it starts), ...], his right to his left."""
    knots = []
    for i, (mid, half, low, gap) in enumerate(strips):
        knots += [(mid - half - 1.5, strips[i - 1][3], i), (mid - half, low + .035 * noise(i, 1), i), (mid + .4 * half * (noise(i, 3) - .5), low, i), (mid + half, low + .045 * noise(i, 2), i),
                  (mid + half + 1.5, gap, i)]
    last = len(knots) - 1

    def fn(u, v):
        d, low, i = knots[round(u * last)]
        a, y = radians(d), top(radians(d)) - .030 * ragged(u, 7, 2.2)
        y += (low - y) * v
        drop = max(0, strips[i][3] - y)
        return on_body(s.rig, a + .5 * drop * sin(9 * drop + 2 * i), y, grow + .004 * rough((a * .15, y, 4), .06) + .16 * drop * (.5 + .5 * sin(12 * drop + 1.7 * i)))
    s.sheet(fn, last, 8, .007, [SHIRT, SHIRT_DARK], bone, colors=lambda u, v: int(v > .88), fade=(.70, 1.06), dirt=1.3)


def clothes(s):
    """What is left of his Sunday best: a waistcoat with one front gone, over a shirt rotted to ribbons."""
    rig = s.rig
    h, c, n = rig["hips"].y, rig["chest"].y, rig["neck"].y
    rag = rig.dangle("rag", "chest", [(0, c + .050, .135), (0, h + .120, .118), (0, h - .030, .125)], stiff=.30, drag=.30, limit=(-22, 6))
    ribbons(s, [(-32, 13, h - .030, c + .075), (-6, 6, h + .090, c + .130), (17, 8, h - .080, c + .100), (56, 8, c - .050, c + .150)],
            lambda a: n - .030 - .070 * pow(2.718, -((a - .15) / .50) ** 2), chain("chest", *rag, soft=.05))
    for a, w, top, low, seed in ((112, 24, c + .13, h + .010, 5), (138, 20, h + .20, h - .075, 7), (176, 26, h + .16, h - .105, 8), (214, 22, h + .16, h - .045, 9)):
        strip(s, a, w, top, low, seed)
    # Waistcoat: his right front, round the back, stopping short of the left arm; a scrap still hangs from the left shoulder.
    s.sheet(panel(rig, -36, -222, n - .020, h + .020, 3, grow=.021, tear=.17, notches=8, flare=.016, fold=.007, rip=.62), 26, 8, .010, [VEST, VEST_DARK], TRUNK,
            colors=lambda u, v: int(v > .92 or u < .04 or u > .96), fade=(.74, 1.06), dirt=1.3)
    s.sheet(panel(rig, 42, 90, n - .022, c + .070, 6, grow=.022, tear=.11, notches=4), 7, 4, .009, [VEST, VEST_DARK], "chest", colors=lambda u, v: int(v > .8), fade=(.8, 1.05), dirt=1.3)
    s.sheet(panel(rig, -58, -86, h + .19, h + .09, 2, grow=.036, tear=.02, notches=3), 3, 3, .006, SHIRT_DARK, TRUNK)
    for i in (0, 1, 3):
        s.lathe([(.010, -.003), (.009, .004)], tint(BONE, .6), TRUNK, center=on_body(rig, radians(-42), c + .13 - .072 * i, .036), rot=(90, -42, 0), sides=7)


def legs(s):
    rig = s.rig
    h = rig["hips"].y
    s.sheet(panel(rig, -180, 180, h + .046, h - .105, 9, grow=.010, tear=0, flare=0), 14, 2, .012, BREECHES, chain("hips", "spine", soft=.05), dirt=1.2)
    s.body([(h - .115, .110, .100), (h - .07, .135, .112)], BREECHES_DARK, "hips", sides=14)
    skin = [(along(rig, LEG, t), k) for t, k in ((.05, .062), (.45, .058), (.86, .049), (.98, (.050, .053)), (1.10, .045), (1.32, (.046, .052)), (1.60, .038), (1.92, .031), (1.9999, .034))]
    skin.append((rig["foot.L"] + Vector((0, -.040, .004)), .026))
    for side, rows in (("L", skin[1:-2]), ("R", skin)):
        with s.side(side):
            s.limb(rows, SKIN, chain(*LEG, soft=.05), sides=10, paint=lambda p, c: rot(p, c, .15 + .75 * smoothstep(.42, .12, p[1])), dirt=1.3)
    with s.side("R"):
        s.ball(rig["shin.L"] + Vector((0, .004, .040)), (.032, .038, .018), SKIN, "shin.L", sides=8, rows=5, dent=(.003, .03), paint=lambda p, c: rot(p, c, .35))
    cloth = [BREECHES, BREECHES_DARK]
    rag_tube(s, LEG, (-.02, .25, 0), -.22, 1.62, lambda t: .088 - .013 * max(0, t), cloth, 7, "L", tear=.34, columns=14, split=.10, seam=70)
    rag_tube(s, LEG, (-.02, .25, 0), -.22, 1.22, lambda t: .088 - .013 * max(0, t), cloth, 15, "R", tear=.50, notches=5, columns=14, rows=6, split=.30, seam=20)
    boot(s, LEATHER, top=.225, cuff=tint(LEATHER, .8), which="L", width=.055, shaft=.056, sole="#1f1711")
    bare_foot(s)
    # Rope for a belt, knotted, one end hanging.
    s.tube([on_body(rig, a, h + .034 + .010 * sin(a + 1), .018) for a in np.linspace(.15, 2 * pi + .10, 13)], .0095, ROPE, "hips", sides=5, per=2, dent=(.002, .012))
    s.ball(on_body(rig, .13, h + .036, .032), (.020, .017, .015), ROPE, "hips", sides=8, rows=6, dent=(.005, .015))
    for a, drop, seed in ((.10, .17, 0), (.20, .09, 2)):
        s.tube([on_body(rig, a, h + .030, .034), on_body(rig, a + .03, h - drop * .5, .042), on_body(rig, a - .02 + .03 * seed, h - drop, .040)], [.009, .008, .010], ROPE, "skirt.F", sides=5, per=2)


def bare_foot(s):
    f = s.rig["foot.R"]
    dark = lambda p, c: rot(p, c, .55 + .35 * smoothstep(.06, .17, p[2]))                                    # noqa: E731
    with s.at((f.x, 0, f.z)):
        s.limb([((0, .036, -.074), (.018, .020)), ((0, .044, -.052), (.030, .038)), ((0, .052, -.010), (.032, .044)), ((-.001, .044, .040), (.036, .034)), ((-.003, .030, .084), (.043, .023)),
                ((-.004, .021, .110), (.043, .016)), ((-.004, .017, .122), (.036, .009))],
               SKIN, "foot.R", sides=10, front=(0, 1, 0), crease=80, paint=dark, dent=(.003, .03), dirt=1.3)
        for i, x in enumerate((.032, .012, -.007, -.024)):                                                  # the little toe is gone
            r = (.0165, .0125, .0120, .0110)[i]
            s.limb([((x, r + .004, .102), r), ((x * 1.04, r + .004, .126 - .006 * i), r * .82), ((x * 1.05, r, .144 - .008 * i), r * .98), ((x * 1.05, r * .7, .157 - .009 * i), r * .5)],
                   SKIN, "foot.R", sides=6, paint=dark, dirt=1.3)
            s.limb([((x * 1.05, r * 1.7, .143 - .008 * i), (r * .6, .003)), ((x * 1.05, r * 1.2, .164 - .009 * i), (r * .5, .002))], NAIL, "foot.R", sides=5, front=(0, 1, 0))


# ------------------------------------------------------------------------- arms
def arms(s):
    rig = s.rig
    ln = [(rig[b] - rig[a]).length for a, b in zip(ARM, ARM[1:])]

    def paint(p, c):
        t = (Vector(p) - rig["arm.L"]).dot(rig.arm_dir) / sum(ln)
        c = rot(p, c, .04 + .62 * smoothstep(.55, 1.05, t))
        w = bump(p, along(rig, ARM, 1.45) + Vector((.012, 0, .034)), (.026, .034, .026))                     # an old bite, dried black
        return mix(mix(c, BRUISE, .9 * smoothstep(.08, .4, w)), DRY, .95 * smoothstep(.45, .75, w))
    rows = [(rig["arm.L"] + Vector((-.110, -.024, 0)), .026), (rig["arm.L"] + Vector((-.070, .000, 0)), .040), (rig["arm.L"] + Vector((-.030, .008, 0)), .046)] \
        + [(along(rig, ARM, t), r) for t, r in ((.06, .045), (.20, .041), (.45, .033), (.70, .031), (.90, .032), (1.0, (.031, .038)), (1.10, .034), (1.25, .037), (1.42, .033),
                                                (1.62, .027), (1.82, .0235), (1.97, (.022, .018)))]
    wasted = lambda a, t: 1 - .13 * max(0, cos(a - 2.0)) ** 4 - .13 * max(0, cos(a - 4.6)) ** 4             # noqa: E731
    with s.side("LR"):
        s.limb(rows, SKIN, chain("shoulder.L", *ARM, soft=.065), sides=10, crease=85, shape=wasted, paint=paint, dent=(.0035, .035))
    hand(s, "L")
    hand(s, "R", lost=2)
    rag_tube(s, ARM, (-.30, .10, 0), -.36, 1.72, lambda t: .059 - .008 * max(0, t) + .07 * min(0, t + .10), [SHIRT, SHIRT_DARK], 4, "R", tear=.85, notches=5, columns=14, rows=8, split=.38, seam=75)
    # The rope they tied him with.
    with s.arm_space("forearm.L", "L"):
        for i, (y, tilt) in enumerate(((-.192, 6), (-.212, -5))):
            s.ring((0, y * 1.1, 0), .031, .0075, ROPE, "forearm.L", rot=(tilt, 0, tilt), sides=11, tube=4, dent=(.0015, .012))
        s.ball((-.028, -.222, -.020), (.014, .013, .012), ROPE, "forearm.L", sides=7, rows=5, dent=(.004, .012))
    down = Vector((-.72, -.415, -.55))                                                                     # what points at the ground once he reaches out
    wrist = rig["forearm.L"].lerp(rig["hand.L"], .87)
    pts = [wrist + down * .032, wrist + down * .14, wrist + down * .26 + Vector((.012, 0, .006))]
    tail = rig.dangle("rope", "forearm.L", pts, stiff=.10, drag=.15, limit=(-170, 170))
    s.tube(pts, [.0080, .0075, .0078], ROPE, chain("forearm.L", *tail, soft=.03), sides=6, per=4)
    for i in range(4):
        s.limb([(pts[2] - down * .008, .004), (pts[2] + down * (.035 + .012 * (i % 2)) + Vector((.012 * cos(1.7 * i), .012 * sin(1.7 * i), .008 * (i % 3) - .008)), .0010)], ROPE, tail[-1], sides=3)


def hand(s, which, lost=None):
    """Open and hooked: long bony fingers, swollen knuckles, black nails. Fingers run on from the arm; the thumb is on the +Z side."""
    dark = lambda p, c: rot(p, c, .45 + .45 * smoothstep(-.06, -.17, p[1]))                                  # noqa: E731
    bone = "hand.L"
    with s.arm_space(bone, which):
        s.limb([((0, .012, 0), (.022, .026)), ((.002, -.026, .002), (.017, .036)), ((0, -.072, .002), (.016, .042))], SKIN, bone, sides=9, square=2.4, crease=65, paint=dark)
        for i in range(4):
            z, long = -.034 + .0225 * i, (.86, 1.0, 1.06, .94)[i]
            root = Vector((0, -.070, z))
            s.limb([((.013, -.005, z * .45), .004), ((.016, -.040, z * .8), .0055), ((.012, -.072, z), .0060)], SKIN, bone, sides=4, crease=75, paint=dark)
            path = [root + Vector((x, y * long, z * k)) for x, y, k in ((0, 0, 0), (.008, -.026, .10), (.007, -.044, .16), (-.006, -.066, .22), (-.014, -.080, .25), (-.034, -.096, .28))]
            sizes = (.0125, .0088, .0112, .0078, .0094, .0065)
            if i == lost:
                path, sizes = path[:3], (.0125, .0095, .0075)
            s.limb(list(zip(path, sizes)), SKIN, bone, sides=5, crease=70, paint=dark)
            if i != lost:
                s.limb([(path[5] + Vector((.006, .001, 0)), (.0060, .0040)), (path[5] + Vector((-.012, -.006, 0)), (.0055, .0030)), (path[5] + Vector((-.026, -.001, .002)), .001)], NAIL, bone, sides=5)
        s.limb([((0, -.012, .024), .016), ((-.006, -.040, .050), .0125), ((-.010, -.052, .058), .0130), ((-.024, -.074, .066), .0090)], SKIN, bone, sides=6, crease=70, paint=dark)
        s.limb([((-.020, -.070, .065), .0065), ((-.040, -.088, .068), .001)], NAIL, bone, sides=5)


# ------------------------------------------------------------------------- the grave
def grave(s):
    """Weeks underground: soil caked across the shoulders, moss on it, roots that came up with him."""
    rig = s.rig
    c = rig["chest"].y

    def earth(p, c):
        return mix(tint(c, 1 + .5 * rough(p, .03, 1)), MOSS, smoothstep(-.10, .35, rough(p, .055, 6) + 3.0 * (p[1] - c0)))
    c0 = c + .150

    def crust(a, y, wide, tall, high, seed, n):
        def fn(u, v):
            x, z = 2 * u - 1, 2 * v - 1
            up = high * (1.1 - 1.5 * (x * x + z * z) + .9 * rough((x, z, seed), .8))
            return on_body(rig, radians(a) + x * wide / .15, y + z * tall, .026 + max(-.014, up))
        s.sheet(fn, n, n, .005, SOIL, "chest", dirt=1.2, dent=(.005, .020), paint=earth)
    crust(-150, c + .150, .110, .080, .018, 1, 8)
    crust(150, c + .135, .085, .095, .016, 2, 8)
    for i in range(26):
        a, y = radians((-118, -165, 160, 128)[i % 4] + 26 * (noise(i, 1) - .5)), c + .185 - .06 * noise(i, 2)
        p = on_body(rig, a, y, .032)
        s.limb([(p, .0065), (p + (on_body(rig, a, y, .062) - p) * (.5 + .6 * noise(i, 3)) + Vector((.016 * (noise(i, 5) - .5), .010 - .024 * noise(i, 4), 0)), .0010)],
               tint(MOSS, .7 + .7 * noise(i, 6)), "chest", sides=3)
    for path, r in (([(-60, .150), (-95, .185), (-135, .150), (-160, .060), (-150, -.060)], .0085), ([(-140, .170), (-170, .120), (-195, .020), (-190, -.090)], .0070),
                    ([(-168, .100), (-150, .030), (-158, -.050)], .0045), ([(130, .190), (160, .150), (186, .080), (176, -.010)], .0075)):
        pts = [on_body(rig, radians(a), c + y, .036 + .006 * sin(3 * i)) for i, (a, y) in enumerate(path)]
        s.tube(pts, [r * (1 - .75 * i / (len(pts) - 1)) for i in range(len(pts))], tint(ROOT, .75 + 30 * r), "chest" if path[-1][1] > -.055 else TRUNK, sides=5, per=2, dent=(.002, .02))


def build():
    seed_set(5)                 # Blender seeds noise_vector (``ragged``) from the clock: without this every build tears the hems differently
    rig = Humanoid(leg=1.0, torso=1.02, arm=1.12, shoulders=1.04, hips=1.0, neck=1.05)
    rig.shell = shell(rig)
    s = Sculpt(rig, dirt=1.15)
    trunk(s)
    head(s)
    arms(s)
    legs(s)
    clothes(s)
    grave(s)

    ready = dict(hips=(.01, -.060, -.02), hips_r=(6, 8, -6), spine=(12, 0, 8), chest=(16, -8, 7), neck=(8, 0, 0), head=(-44, 6, -21), jaw=(5, 4, 3),
                 arm_L=(-.02, .40, .84), elbow_L=(.9, -.6, 0), aim_L=(-.95, .20, .05), edge_L=(-.1, -.10, 1),
                 arm_R=(.08, .06, .84), elbow_R=(.9, -.6, -.1), aim_R=(-.95, .10, .10), edge_R=(-.1, -.35, .95),
                 foot_L=(.05, 0, .06), foot_R=(.06, 0, -.10), splay_L=14, splay_R=38, shrug_L=20, shrug_R=0)
    rig.stance = ready
    return dict(sculpt=s, height=rig.height, stride=1.7, clips={
        "idle": idle(rig), "walk": walk(rig), "attack": grab(rig), "attack2": bite(rig), "hurt": hurt(rig), "dead": dead(rig),
    })


def loose_jaw(rig, clip, swing=5.0, cycles=2):
    """The jaw is only just attached: it lags behind and swings."""
    def fn(p, t):
        p.rotate("jaw", swing * sin(2 * pi * (cycles * t + .1)), swing * .9 * sin(2 * pi * (cycles * .5 * t if cycles > 1 else t)),
                 swing * .5 * sin(2 * pi * (cycles * t + .35)))
    return with_bones(rig, clip, fn)


def idle(rig):
    """Sways like a hung coat; the hands knead the air and the head rolls slowly from shoulder to shoulder."""
    r = rig.stance

    def pose(t):
        a, b = sin(2 * pi * t), sin(2 * pi * (t + .22))
        twitch = max(0, 1 - abs(t - .70) / .05)
        return {**r, "hips": add(r["hips"], (.040 * a, -.008 * b, .012 * b)), "hips_r": add(r["hips_r"], (0, 3 * a, -4 * a)),
                "spine": add(r["spine"], (2 * b, 0, 6 * a)),
                "chest": add(r["chest"], (2 * b, 4 * b, 4 * b)), "head": add(r["head"], (5 * b + 8 * twitch, 10 * a, 15 * sin(2 * pi * (t + .40)))),
                "arm_L": add(r["arm_L"], (.04 * b, .07 * a, .03 * b)), "arm_R": add(r["arm_R"], (.05 * a, .07 * b + .22 * twitch, .02 * a)),
                "edge_L": (-.1, -.10 + .40 * sin(4 * pi * t), 1), "edge_R": (-.1, -.35 + .35 * sin(4 * pi * (t + .2)) + .7 * twitch, .95)}
    return loose_jaw(rig, Clip(3.6, pose, True), 5, 2)


def walk(rig):
    """Lurches onto the booted left foot, then hauls the bare right one after it."""
    stance = dict(foot_L=(.03, 0, 0), foot_R=(.05, 0, 0), splay_L=10, splay_R=34, hips=(.02, -.03, 0))

    def body(t):
        w = 2 * pi * t
        fall = smoothstep(.72, 1.0, t) - smoothstep(0, .34, t) + (1 if t < .5 else 0)            # 1 as the good foot lands
        c = cos(w)
        return dict(hips=(.020 + .050 * sin(w), -.030 - .035 * fall, .030 * c), hips_r=(12 + 6 * fall, -12 * c, -7 * sin(w) - 3),
                    spine=(10 + 5 * fall, 7 * c, 9 * sin(w)),
                    chest=(12 + 6 * sin(w - .6), 10 * c, 7 * sin(w)), neck=(8, 0, 0), head=(-48 - 9 * sin(w - 1.0), -6 * c, -10 - 14 * sin(w - .5)),
                    arm_L=(-.02 + .06 * sin(w), .46 + .16 * sin(w - .9), .80), arm_R=(.06, .26 + .24 * sin(w + 1.6), .82 - .06 * c),
                    edge_L=(-.1, .05 - .50 * sin(w - 1.4), 1), edge_R=(-.1, -.10 - .50 * sin(w + 1.1), 1), shrug_L=16, shrug_R=10)
    clip = gait(rig, stance, body, stride=1.7, seconds=.486, plant=(.44, .36), lift=(.15, .15), lead=-.03, crouch=.015, heel=(10, -10), push=(30, 46), drag=(0, .82),
                swing=(6, 12))
    return loose_jaw(rig, clip, 9, 2)


def grab(rig):
    """Both arms go up and back, the chest follows, and he falls on you with all ten nails."""
    r = rig.stance
    wind = dict(hips=(0, -.02, -.12), hips_r=(-10, 0, 0), spine=(-14, 0, -4), chest=(-14, 0, 0), neck=(-4, 0, 0), head=(2, 0, 10), jaw=(21, 6, 4),
                arm_L=(.42, .82, .10), arm_R=(.46, .74, .02),
                elbow_L=(1, .2, .2), elbow_R=(1, .2, .2), aim_L=(-.8, .1, -.6), aim_R=(-.8, .1, -.6), edge_L=(.1, .8, -.3),
                edge_R=(.1, .8, -.3), shrug_L=30, shrug_R=30,
                foot_L=(.05, .03, .16), toe_L=-14)
    claw = dict(hips=(.02, -.15, .18), hips_r=(16, 6, 0), spine=(16, 0, 0), chest=(16, 0, 0), neck=(0, 0, 0), head=(-54, 0, -4), jaw=(11, 0, 0),
                arm_L=(-.16, .62, .76), arm_R=(-.12, .54, .80),
                elbow_L=(1, .1, 0), elbow_R=(1, .1, 0), aim_L=(-.95, .1, .3), aim_R=(-.95, .1, .3), edge_L=(-.30, .10, .95),
                edge_R=(-.30, .05, .95), shrug_L=0, shrug_R=0,
                foot_L=(.05, 0, .36), foot_R=(.06, 0, -.16), toe_R=34)
    haul = dict(claw, hips=(.02, -.13, .04), arm_L=(-.20, .02, .62), arm_R=(-.18, -.10, .60), edge_L=(-.4, -.70, .6), edge_R=(-.4, -.70, .6), spine=(10, 0, 6),
                head=(-44, 0, -20), jaw=(-9, 0, 0))
    clip = keys(.86, [(0, {}), (.32, wind, "stop"), (.40, dict(wind, chest=(-17, 0, 0)), "stop"), (.54, claw, "hit"), (.74, haul, "stop"), (1, {}, "stop")], base=r,
                impact=.54)
    return loose_jaw(rig, clip, 4, 2)


def bite(rig):
    """Head first: the neck shoots out, the jaw drops to the chest and snaps shut."""
    r = rig.stance
    rear = dict(hips=(0, -.05, -.12), hips_r=(-8, -10, 0), spine=(-10, -8, 8), chest=(-6, -10, 8), neck=(-14, 0, 0), head=(-20, 14, 26), jaw=(27, 0, 0),
                arm_L=(.40, -.20, .56), arm_R=(.52, -.30, .44), shrug_L=24, shrug_R=24)
    lunge = dict(hips=(0, -.16, .24), hips_r=(24, 8, 0), spine=(22, 4, 0), chest=(20, 0, 0), neck=(16, 0, 0), head=(-66, 0, -10), jaw=(31, 0, 0),
                 arm_L=(.56, -.36, .30), arm_R=(.62, -.44, .10),
                 foot_L=(.05, 0, .38), foot_R=(.06, 0, -.18), toe_R=36, shrug_L=20, shrug_R=20)
    snap_shut = dict(lunge, jaw=(-23, 0, 0), head=(-54, 0, 6))
    worry = dict(lunge, jaw=(-17, 0, 0), hips=(0, -.15, .16), head=(-50, 0, -30), chest=(16, 12, 0))
    clip = keys(.84, [(0, {}), (.32, rear, "stop"), (.46, lunge), (.52, snap_shut, "hit"), (.64, worry, "stop"),
                      (.74, dict(worry, head=(-50, 0, 14), chest=(16, -8, 0)), "stop"), (1, {}, "stop")], base=r, impact=.52)
    return clip


def hurt(rig):
    """Barely notices: the blow travels through him late, belly first, head last."""
    r = rig.stance
    push = dict(hips=(.02, -.07, -.12), hips_r=(-4, 14, 0), spine=(-6, 8, 8), chest=(4, 6, 0), head=(-20, 4, -16), arm_L=(.10, .24, .86), arm_R=(.26, .10, .80),
                jaw=(21, -10, 0), foot_R=(.08, 0, -.24))
    whip = dict(push, hips=(.02, -.07, -.10), chest=(-12, 10, 8), head=(-2, -14, 30), arm_L=(.20, .24, .80), arm_R=(.34, .10, .72), jaw=(-7, 16, 0))
    return keys(.44, [(0, {}), (.24, push, "stop"), (.46, whip, "stop"), (1, {}, "stop")], base=r)


def dead(rig):
    """Topples backwards like a plank with his arms still reaching, bounces on his back, then the arms drop one by one."""
    r = rig.stance
    leg = rig.leg_len
    stiff = dict(hips=(0, -.02, -.03), hips_r=(0, 0, 0), spine=(-4, 0, 0), chest=(-4, 0, 0), neck=(0, 0, 0), head=(-6, 0, 8), jaw=(25, 0, 0), arm_L=(.02, .10, .96),
                 arm_R=(.10, .02, .94))
    flat = dict(root=(0, .128, -leg * .55), root_r=(-86, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-2, 0, 2), chest=(-2, 0, 0), neck=(12, 0, 0),
                head=(10, 10, 0), jaw=(11, 6, 0), free=1.0,
                foot_L=(.08, .02, .02), foot_R=(.08, .03, .10), toe_L=8, toe_R=16, splay_L=30, splay_R=48, arm_L=(.04, .06, .96),
                arm_R=(.12, -.02, .94), shrug_L=0, shrug_R=0)
    one = dict(flat, arm_R=(.86, .28, .02), aim_R=(-.2, .9, .3), edge_R=(.9, .3, .2), head=(4, 26, 10))
    both = dict(one, arm_L=(.80, -.50, .02), aim_L=(.1, .8, .5), edge_L=(.8, -.5, .1), jaw=(17, 14, 0), head=(2, 34, 12))
    return keys(1.35, [(0, {}), (.14, stiff, "stop"), (.22, dict(stiff, root_r=(-8, 0, 0), root=(0, 0, 0)), ""), (.46, flat, "hit"),
                       (.53, dict(flat, root=(0, .195, -leg * .55), root_r=(-83, 0, 0), head=(-10, 10, 0)), ""),
                       (.60, flat, "hit"), (.68, flat, "stop"), (.77, one, "hit"), (.82, one, "stop"), (.92, both, "hit"), (1, both, "stop")], base=r)
