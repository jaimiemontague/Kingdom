"""Shared by the undead: real bones, torn cloth, a planted scuttle, rattles, and falling to pieces."""
from math import cos, degrees, floor, pi, radians, sin, tanh

from mathutils import Vector

from kit import mix, smoothstep, spline, tint, turn
from rig import BASE, Clip, chain, keys, solve

BONE, AGED, STAIN, HOLLOW = "#efe2c0", "#cdb588", "#8a6238", "#24160e"
WITHIN = "#7d5c3a"          # the inner face of a rib, so the far side of the cage reads dark


# ------------------------------------------------------------------------- bones
def ball(s, center, size, color, joint, *, sides=8, rows=5, rot=(0, 0, 0), **kw):
    """An ellipsoid with real poles: about a third fewer triangles than ``Sculpt.ball``, and there are many here."""
    rx, ry, rz = (size,) * 3 if isinstance(size, (int, float)) else size
    verts = [(0, -ry, 0)]
    for i in range(1, rows):
        a = pi * i / rows
        verts += [(rx * sin(a) * sin(2 * pi * k / sides), -ry * cos(a), rz * sin(a) * cos(2 * pi * k / sides)) for k in range(sides)]
    verts.append((0, ry, 0))
    ring = lambda i, k: 1 + (i - 1) * sides + k % sides                                               # noqa: E731
    faces = [(0, ring(1, k), ring(1, k + 1)) for k in range(sides)] + [(len(verts) - 1, ring(rows - 1, k), ring(rows - 1, k + 1)) for k in range(sides)]
    faces += [(ring(i, k), ring(i, k + 1), ring(i + 1, k + 1), ring(i + 1, k)) for i in range(1, rows - 1) for k in range(sides)]
    with s.at(center, rot):
        s.solid(verts, faces, color, joint, **{"crease": 80, **kw})


def bone(s, a, b, r, joint, *, knob=1.6, bow=(0, 0, 0), sides=7, color=BONE, ends=STAIN, cleft=0.0):
    """A long bone from a to b: thin shaft, swollen ends. cleft > 0 gives the b end the two knuckles of a cartoon bone."""
    a, b, bow = Vector(a), Vector(b), Vector(bow)
    rows = ((0, .62), (.05, 1.0), (.11, .98), (.22, .66), (.5, .56), (.78, .66), (.89, .98), (.95, 1.0), (1, .62))
    aged = mix(color, AGED, .7)
    s.limb([(a.lerp(b, t) + bow * sin(pi * t), r * knob * k) for t, k in rows], [ends, aged, aged, color, color, aged, aged, ends], joint, sides=sides, crease=70)
    for k in (-1, 1) if cleft else ():
        ball(s, b + Vector((cleft * k, .004, .004)), r * knob * .88, aged, joint, sides=7, rows=5)


def rib(s, joint, y, size, *, start=172, stop=24, drop=.045, rise=.0, high=.013, thick=.010, z=0.0, color=BONE, per=9):
    """One flat curved rib, spine to breastbone, on the left side. Bright outside, dark inside."""
    rx, rz = size
    verts, faces, fc = [], [], []
    for i in range(per + 1):
        t = i / per
        a = radians(start + (stop - start) * t)
        out = Vector((sin(a), 0, cos(a)))
        c = Vector((rx * sin(a), y - drop * smoothstep(0, .75, t) + rise * smoothstep(.70, 1, t), z + rz * cos(a)))
        h = high * (.72 + .28 * sin(pi * min(1, t * 1.15)))
        for o, u in ((0, 1), (thick * .6, .1), (0, -1), (-thick * .6, -.6), (-thick * .6, .6)):
            verts.append(c + out * o + Vector((0, h * u, 0)))
    n = 5
    for i in range(per):
        for k in range(n):
            j = (k + 1) % n
            faces.append((i * n + k, i * n + j, (i + 1) * n + j, (i + 1) * n + k))
            fc.append((0, 0, 1, 2, 2)[k])
    faces += [tuple(range(n)), tuple(range(per * n, (per + 1) * n))]
    fc += [1, 1]
    s.solid(verts, faces, [color, mix(color, STAIN, .55), WITHIN], joint, face_colors=fc, crease=55, fade=(.9, 1.06))


def ribcage(s, *, pairs=5, joint="chest", color=BONE):
    """Ribs, breastbone, collar bones and shoulder blades. Everything rides on the chest joint."""
    c = s.rig["chest"].y
    top = s.rig["shoulder.L"].y
    sizes = ((.098, .092), (.140, .118), (.162, .132), (.166, .136), (.150, .128))
    with s.side("LR"):
        for i in range(pairs):
            y = top + .015 - .053 * i
            rib(s, joint, y, sizes[i], stop=9 if i < 4 else 50, drop=.040 + .010 * i, rise=.018 * (i > 1), high=.0175, thick=.015, color=color)
        sh = s.rig["arm.L"]
        s.tube([(.018, top + .012, .098), (.085, top + .040, .092), (.150, top + .038, .040), (sh.x - .012, sh.y + .022, .004)],
               [.019, .015, .015, .021], color, joint, sides=6, per=2, crease=70)
        s.plate([(-.004, .030), (.070, .040), (.092, .012), (.060, -.040), (.024, -.112), (.004, -.090)], .017, mix(color, AGED, .35), joint,
                at=(.052, top - .022, -.132), rot=(6, -30, 0), bevel=.005)
    s.limb([((0, top + .025, .098), (.030, .012)), ((0, top - .02, .124), (.022, .013)), ((0, top - .10, .140), (.025, .014)),
            ((0, top - .18, .140), (.018, .010)), ((0, top - .215, .134), (.008, .006))], color, joint, sides=6, crease=50)
    return c


def spine_bones(s, *, color=BONE):
    """Separate vertebrae from the pelvis to the skull, each fixed to the nearest joint."""
    r = s.rig
    h, sp, c, n, hd = (r[j].y for j in ("hips", "spine", "chest", "neck", "head"))
    path = spline([(h + .015, -.052), (sp, -.030), (c, -.058), (c + .13, -.098), (n - .02, -.068), (hd + .055, -.012)], 8)
    count = 12
    for i in range(count):
        k = i / (count - 1) * (len(path) - 1)
        a, b = path[int(k)], path[min(len(path) - 1, int(k) + 1)]
        y, z = a + (b - a) * (k - int(k))
        big = 1.30 - .46 * i / count
        joint = "hips" if y < (h + sp) / 2 else "spine" if y < (sp + c) / 2 else "chest" if y < n - .02 else "neck" if y < hd else "head"
        lean = degrees(float((b - a)[1]) / max(1e-4, float((b - a)[0]))) if k < len(path) - 1 else 25
        with s.at((0, y, z), rot=(lean, 0, 0)):
            s.body([(-.032, .023 * big, .021 * big), (-.021, .036 * big, .031 * big), (0, .030 * big, .026 * big), (.018, .037 * big, .032 * big),
                    (.023, .024 * big, .022 * big)], ["#5b3d26", mix(color, AGED, .5), color, STAIN], joint, sides=6, crease=60)
            s.limb([((0, .002, -.022 * big), (.011, .015)), ((0, -.012, -.062 * big), (.007, .011))], mix(color, AGED, .4), joint, sides=5, front=(0, 1, 0))
            if joint in ("hips", "spine"):
                for q in (-1, 1):
                    s.limb([((.024 * q, .002, -.006), .010), ((.064 * q, .006, -.016), .006)], mix(color, AGED, .5), joint, sides=5)


def pelvis(s, *, color=BONE):
    r = s.rig
    h = r["hips"].y
    hip = r["thigh.L"]
    with s.side("LR"):
        def wing(u, v):
            a = radians(168 - 134 * u)
            crest = Vector((.136 * sin(a), h + .062 + .042 * sin(pi * u), .092 * cos(a) - .012))
            low = Vector((hip.x * .80 + .010 * sin(a), h - .040, .030 * cos(a)))
            p = crest.lerp(low, v)
            return p - Vector((sin(a), 0, cos(a))) * .022 * sin(pi * v)
        s.sheet(wing, 6, 3, .021, color, "hips", crease=60)
        s.tube([wing(i / 5, 0) for i in range(6)], .0165, color, "hips", sides=6, per=1, crease=70)
        ball(s, (hip.x * .86, hip.y - .002, .004), (.034, .040, .040), mix(color, AGED, .6), "hips", sides=8, rows=6)
        s.tube([(hip.x * .78, hip.y - .01, .030), (.040, hip.y - .030, .062), (0, hip.y - .024, .070)], [.020, .017, .019], color, "hips", sides=6, per=2)
        s.tube([(hip.x * .80, hip.y - .02, -.018), (.062, hip.y - .088, -.012), (.022, hip.y - .036, .058)], [.020, .018, .015], color, "hips", sides=6, per=2)
    s.limb([((0, h + .055, -.066), (.050, .020)), ((0, h, -.082), (.038, .018)), ((0, h - .055, -.078), (.012, .010))], mix(color, AGED, .5), "hips", sides=7)


def limbs(s, *, arm=.0275, leg=.0335, color=BONE):
    """Arm and leg bones on both sides: single upper bones, paired lower ones with a gap between."""
    r = s.rig
    d = r.arm_dir
    with s.side("LR"):
        a, e, w = r["arm.L"], r["forearm.L"], r["hand.L"]
        ball(s, a, .045, mix(color, AGED, .3), "arm.L", sides=9, rows=6)
        bone(s, a - d * .005, e - d * .014, arm, "arm.L", cleft=.019, color=color, knob=1.5)
        bone(s, e + d * .012 + Vector((0, 0, -.024)), w - d * .004 + Vector((0, 0, -.016)), arm * .70, "forearm.L", bow=(0, 0, -.010), color=color, sides=5)
        bone(s, e + d * .018 + Vector((0, 0, .014)), w - d * .004 + Vector((0, 0, .018)), arm * .76, "forearm.L", bow=(.006, 0, .014), color=color, sides=5)
        h, k, f = r["thigh.L"], r["shin.L"], r["foot.L"]
        ball(s, h + Vector((.008, 0, 0)), .042, mix(color, AGED, .3), "thigh.L", sides=9, rows=6)
        s.limb([(h, .025), (h + Vector((.042, -.030, 0)), .030), (h + Vector((.036, -.070, 0)), .027)], color, "thigh.L", sides=7)
        bone(s, h + Vector((.026, -.022, 0)), k + Vector((0, .018, 0)), leg, "thigh.L", cleft=.024, bow=(.006, 0, .012), color=color, knob=1.5)
        ball(s, k + Vector((0, .002, .036)), (.031, .035, .020), color, "shin.L", sides=8, rows=6)
        bone(s, k + Vector((-.006, -.018, .004)), f + Vector((-.004, .012, .004)), leg * .86, "shin.L", bow=(0, 0, .012), color=color, knob=1.65)
        bone(s, k + Vector((.034, -.045, -.012)), f + Vector((.024, .014, -.006)), leg * .50, "shin.L", bow=(.006, 0, -.004), color=color, knob=1.7, sides=5)


def bony_hand(s, which="LR", *, size=1.12, color=BONE):
    """A bony fist closed round the grip axis."""
    aged = mix(color, AGED, .7)
    with s.held(which), s.at(scale=size):
        ball(s, (.004, .052, 0), (.024, .017, .036), aged, "hand.L", sides=8, rows=5)
        for i in range(4):
            z = -.036 + .0240 * i
            s.limb([((.010, .048, z * .72), .0105), ((.030, .012, z * .9), .0085), ((.038, -.022, z), .0125)], color, "hand.L", sides=5, crease=70)
            s.limb([((.038, -.024, z), .0140), ((.016, -.043, z), .0095), ((-.004, -.047, z), .0125), ((-.026, -.036, z), .0095), ((-.038, -.014, z), .0115),
                    ((-.036, .010, z), .005)], [aged, color, aged, color, aged], "hand.L", sides=5, crease=70)
        s.limb([((.012, .046, .028), .012), ((-.012, .036, .056), .010), ((-.030, .016, .060), .0125), ((-.044, -.008, .050), .006)], color, "hand.L", sides=5,
               crease=70)


def bony_foot(s, which="LR", *, color=BONE):
    f = s.rig["foot.L"]
    aged = mix(color, AGED, .7)
    with s.side(which):
        ball(s, (f.x, f.y - .004, f.z + .006), (.034, .028, .036), aged, "foot.L", sides=8, rows=6)
        ball(s, (f.x, .033, f.z - .046), (.030, .033, .040), aged, "foot.L", sides=8, rows=6)
        s.limb([((f.x, .062, f.z - .020), (.026, .024)), ((f.x, .062, f.z + .045), (.040, .020))], aged, "foot.L", sides=7, front=(0, 1, 0))
        for i in range(4):
            k = i - 1.5
            s.limb([((f.x + .014 * k, .062, f.z + .028), .0135), ((f.x + .021 * k, .042, f.z + .075), .0100), ((f.x + .0275 * k, .020, f.z + .118), .0155),
                    ((f.x + .031 * k, .018, f.z + .150 - .006 * abs(k)), .0105), ((f.x + .032 * k, .012, f.z + .178 - .010 * abs(k)), .0115),
                    ((f.x + .033 * k, .008, f.z + .200 - .012 * abs(k)), .004)], [color, color, color, color, aged], "foot.L", sides=5, crease=70)


SKULL = ((.060, .072, .094, .078), (.082, .090, .118, .104), (.106, .112, .127, .124), (.132, .125, .127, .144), (.150, .126, .125, .154),
         (.168, .128, .125, .160), (.184, .132, .128, .166), (.204, .141, .136, .172),
         (.232, .150, .144, .175), (.264, .150, .142, .170), (.296, .138, .126, .154), (.324, .110, .098, .122), (.344, .068, .060, .076), (.353, .006, .006, .006))


def skull_front(x, y):
    """Height of the face surface (z) above a point of the skull, in head space."""
    for a, b in zip(SKULL, SKULL[1:]):
        if a[0] <= y <= b[0]:
            t = (y - a[0]) / (b[0] - a[0])
            rx, rz = a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t
            return rz * max(0.0, 1 - (x / rx) ** 2) ** .5
    return 0.0


def skull(s, glow, *, scale=1.20, color=BONE, core=None, teeth=True, cracks=True):
    """Skull with sunken glowing sockets on its own ``eyes`` joint and a hinged ``jaw`` joint."""
    r = s.rig
    head = r["head"]
    r.add("jaw", "head", head + Vector((0, .098, -.004)) * scale)
    r.add("eyes", "head", head + Vector((0, .162, .100)) * scale)
    ex, ey, er, eh = .055, .163, .039, .037
    aged = mix(color, AGED, .7)
    with s.at(head, scale=scale):
        angles = [radians(-76 + 152 * i / 18) for i in range(19)] + [radians(76 + 208 * i / 10) for i in range(1, 10)]
        verts, faces, fc = [], [], []
        n = len(angles)

        def eye(x, y):
            return ((abs(x) - ex) / er) ** 2 + ((y - ey) / eh) ** 2
        for y, rx, front, back in SKULL:
            for a in angles:
                x, z = rx * sin(a), cos(a) * (front if cos(a) > 0 else back)
                if z > 0 and eye(x, y) < 1.15:
                    z -= .046 * (1 - .5 * eye(x, y))
                temple = max(0, 1 - ((y - .180) / .045) ** 2) * max(0, 1 - ((z - .035) / .06) ** 2)
                verts.append((x * (1 - .10 * temple), y, z))
        for i in range(len(SKULL) - 1):
            for k in range(n):
                j = (k + 1) % n
                f = (i * n + k, i * n + j, (i + 1) * n + j, (i + 1) * n + k)
                faces.append(f)
                cx, cy, cz = (sum(verts[q][m] for q in f) / 4 for m in range(3))
                fc.append(1 if cz > 0 and eye(cx, cy) < 1.02 else 0)
        faces += [tuple(range(n)), tuple(range((len(SKULL) - 1) * n, len(SKULL) * n))]
        fc += [2, 0]
        s.solid(verts, faces, [color, HOLLOW, STAIN], "head", face_colors=fc, crease=60, fade=(.88, 1.06), ao=.3)
        for k in (-1, 1):
            # A raised rim with a heavy, slanting brow hides the edge of the socket.
            loop = []
            for i in range(13):
                a = 2 * pi * i / 12
                x, y = ex * k + er * 1.08 * cos(a) * k, ey + eh * 1.08 * sin(a) + .010 * cos(a) * max(0, sin(a))
                brow = max(0, sin(a))
                loop.append(((x, y - .008 * brow - .010 * brow * max(0, -cos(a)), skull_front(x, y) + .003 + .012 * brow), .0110 + .0055 * brow))
            s.limb(loop, color, "head", sides=5, cap=(False, False), crease=75, ao=.6)
            ball(s, (ex * k, ey - .002, skull_front(ex, ey) - .016), (.0215, .0205, .015), glow, "eyes", sides=9, rows=5, glow=1.0, ao=0)
            ball(s, (ex * k, ey - .002, skull_front(ex, ey) - .006), (.0105, .0100, .009), core or mix(glow, "#ffffff", .65), "eyes", sides=6, rows=4, glow=1.0, ao=0)
            # Cheek bone from the socket back to the hinge.
            s.tube([(.030 * k, .118, .131), (.072 * k, .108, .118), (.114 * k, .112, .062), (.126 * k, .124, -.008)], [.011, .0165, .0135, .009], color, "head",
                   sides=6, per=2, crease=75, ao=.6)
            s.plate([(.0015 * k, .096), (.017 * k, .096), (.0145 * k, .114), (.0025 * k, .138)], .010, HOLLOW, "head", at=(0, 0, .1265), rot=(4, 0, 0), bevel=0, ao=.2)
        s.limb([((0, .176, .124), (.015, .010)), ((0, .150, .137), (.010, .010)), ((0, .136, .141), (.007, .006))], color, "head", sides=6)
        s.body([(.026, .044, .044, 0, .040), (.064, .062, .062, 0, .030)], HOLLOW, "head", sides=10)
        if teeth:
            for i in range(7):
                a = radians(-48 + 16 * i)
                if i == 4:
                    continue
                with s.at((.080 * sin(a), .057 - .003 * (i % 3), .112 * cos(a)), rot=(0, degrees(a), 0)):
                    s.box((0, 0, 0), (.0255, .036 + .006 * (i in (1, 5)), .015), aged if i % 2 else color, "head", bevel=.004, taper=(1.12, 1.1), ao=.5)
            for i in range(6):
                a = radians(-40 + 16 * i)
                if i == 1:
                    continue
                with s.at((.072 * sin(a), .020 + .003 * (i % 2), .008 + .096 * cos(a)), rot=(0, degrees(a), 0)):
                    s.box((0, 0, 0), (.0225, .031, .014), color if i % 2 else aged, "jaw", bevel=.004, taper=(.85, .85), ao=.5)
        half = [(.112, .104, -.006), (.106, .046, .008), (.093, .008, .040), (.066, -.008, .084), (.032, -.018, .112), (0, -.021, .119)]
        path = half + [(-x, y, z) for x, y, z in half[-2::-1]]
        rad = [.011, .016, .019, .0175, .0195, .0215]
        s.tube(path, rad + rad[-2::-1], color, "jaw", sides=6, per=2, crease=75, fade=(.82, 1.04))
        ball(s, (0, -.020, .126), (.027, .017, .015), color, "jaw", sides=7, rows=5)
        if cracks:
            for line in (((-.050, .300, .116), (-.034, .272, .138), (-.048, .250, .139), (-.026, .228, .144)), ((-.034, .272, .138), (-.012, .262, .144))):
                s.limb([(p, .0032) for p in line], STAIN, "head", sides=4, ao=0)


def skeleton_bones(s, glow, **skull_options):
    """The whole skeleton, bare."""
    ribcage(s)
    spine_bones(s)
    pelvis(s)
    limbs(s)
    bony_hand(s)
    bony_foot(s)
    skull(s, glow, **skull_options)


# ------------------------------------------------------------------------- cloth
def noise(i, seed=0.0):
    """Repeatable 0..1 scatter for tears, chips and tufts."""
    v = sin(i * 12.9898 + seed * 78.233) * 43758.5453
    return v - floor(v)


def torn(columns, seed, deep=.45):
    """Hem of a rag: returns how much of the length is missing at u, in points and notches."""
    cut = [deep * (.18 * noise(i, seed) if i % 2 else .45 + .55 * noise(i, seed)) for i in range(columns + 1)]

    def at(u):
        x = min(columns - 1e-6, max(0.0, u * columns))
        i = int(x)
        return cut[i] + (cut[i + 1] - cut[i]) * (x - i)
    return at


def old_belt(s, color, buckle, *, y, size=(.146, .112), height=.046):
    s.ring((0, y, .002), size, .012, color, "hips", height=height, sides=15, tube=5)
    s.box((0, y, size[1] + .020), (.060, height * 1.25, .016), buckle, "hips", bevel=.005)
    s.box((.045, y - .050, size[1] + .010), (.026, .085, .010), color, "hips", rot=(0, 14, 10), bevel=.003)


def loincloth(s, color, *, dirt=None, front=True, length=.36, width=.19, seed=1.0, columns=8, z=.112, top=None, spread=.12, stiff=.22, deep=.42):
    """A torn strip hanging from the belt on its own swinging joints; the thigh pushes it out of the way."""
    r = s.rig
    top = r["hips"].y + .035 if top is None else top
    k = 1 if front else -1
    name = "rag.F" if front else "rag.B"
    pts = [(0, top - length * t, k * (z + .035 * t)) for t in (0, .5, 1)]
    names = r.dangle(name, "skirt.F" if front else "skirt.B", pts, stiff=stiff, drag=.55, limit=(-40, 8) if front else (-8, 45))
    cut = torn(columns, seed, deep)
    s.sheet(lambda u, v: ((u - .5) * width * (1 + spread * v), top - length * v * (1 - cut(u)),
                          k * (z + .035 * v * (1 - cut(u)) - .020 * (abs(u - .5) * 2) ** 2 + .012 * cos(u * 4 * pi + seed) * smoothstep(0, .6, v))),
            columns, 5, .013, [color, dirt or tint(color, .62)], chain("skirt.F" if front else "skirt.B", *names, soft=.05),
            colors=lambda u, v: int(v > .78), fade=(.80, 1.08))
    return names


# ------------------------------------------------------------------------ motion
def snap(x, hard=2.6):
    """A sine that hurries through the middle and waits at the ends: puppet timing."""
    return tanh(hard * x) / tanh(hard)


def shake(t, cycles, seed=0.0):
    """Rattle that still loops: whole ``cycles`` per clip, two frequencies beating together."""
    return .6 * sin(2 * pi * (cycles * t + seed)) + .4 * sin(2 * pi * ((cycles + 2) * t + seed * 1.7))


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def gait(rig, stance, body, *, stride, seconds, plant=(.38, .38), lift=(.20, .20), lead=-.03, crouch=.03, heel=(14, 14), push=(40, 40), drag=(0, 0), swing=(6, 6)):
    """Two planted steps per loop at any stride. The hips sink just enough for the standing leg to reach the ground.

    Pairs are (left, right). plant: share of the loop the foot stands still on the ground. body(t) -> pose keys on top
    of the stance. drag 0..1: the foot is hauled along the ground instead of lifted.
    """
    st = {**BASE, **rig.stance, **stance}

    def foot(t, k):
        t %= 1.0
        p, reach = plant[k], stride * plant[k] / 2
        if t < p:
            u = t / p
            toe = -heel[k] * (1 - smoothstep(0, .25, u)) + push[k] * smoothstep(.55, 1, u)
            return lead + reach - 2 * reach * u, 0.0, toe, True
        u = (t - p) / (1 - p)
        rise = lift[k] * sin(pi * u ** .8) ** 1.15 * (1 - drag[k])
        toe = push[k] + swing[k] * sin(pi * u) - (push[k] + heel[k]) * smoothstep(.45, 1, u) ** (1 + drag[k])
        return lead - reach + 2 * reach * smoothstep(0, 1, u), rise, toe, False

    def pose(t):
        q = {**st, **body(t)}
        feet = {}
        for k, side in enumerate("LR"):
            z, y, toe, down = foot(t + .5 * k, k)
            q["foot_" + side] = add(q["foot_" + side], (0, y, z))
            q["toe_" + side] = toe
            ankle = .09 + max(0, sin(radians(toe))) * .13 + max(0, sin(radians(-toe))) * .06
            feet[side] = (ankle, down)
        for _ in range(6):
            p = solve(rig, q)
            float_ = max([p.world_pos("foot." + n).y - a for n, (a, down) in feet.items() if down] or [0])
            if float_ < 5e-4:
                break
            q["hips"] = add(q["hips"], (0, -float_ * 1.4 - .001, 0))
        q["hips"] = add(q["hips"], (0, -crouch, 0))
        return q
    return Clip(seconds, pose, True, travel=stride)


def with_bones(rig, clip, fn):
    """Wrap a clip: fn(poser, t) nudges single joints after the body is solved (rattles, loose skulls, props)."""
    def pose(t):
        q = clip.pose(t)
        p = q if not isinstance(q, dict) else solve(rig, q)
        fn(p, t)
        return p
    return Clip(clip.seconds, pose, clip.loop, clip.impact, clip.travel)


def rattle(p, t, amount, cycles=5):
    """Loose joints knocking about."""
    for i, (joint, k) in enumerate((("head", 1.0), ("jaw", 1.6), ("chest", .5), ("forearm.L", .8), ("hand.R", .9), ("shin.L", 0), ("neck", .5))):
        if k and joint in p.local:
            p.rotate(joint, amount * k * shake(t, cycles, i * .37), amount * k * .6 * shake(t, cycles + 1, i * .61), amount * k * .8 * shake(t, cycles, i * .23 + .4))


def put(p, joint, pos, q):
    """Place a joint anywhere in the world, whatever its parent is doing. Do parents first."""
    parent = p.rig.parent[joint]
    q0, at = p.world_rot(parent), p.world_pos(parent)
    p.local[joint] = q0.inverted() @ q
    p.shift[joint] = q0.inverted() @ (Vector(pos) - at) - (p.rig[joint] - p.rig[parent])


class _Fixed(dict):
    """Joint rotations the cloth simulation may read but not overwrite."""

    def __setitem__(self, key, value):
        pass


def hold_cloth(p):
    p.local = _Fixed(p.local)
    return p


def lowest(s, joint, q):
    """Lowest point under a joint's origin when its rigid parts are turned by q."""
    o = s.rig[joint]
    low = 0.0
    for part in s.parts:
        for v, (a, b, w) in zip(part["pos"], part["skin"]):
            if a == joint and (b == joint or w < .5) or (b == joint and w >= .5):
                low = min(low, (q @ (Vector(v) - o)).y)
    return low


def collapse(rig, s, seats, *, seconds=1.25, jolt=None, cloth=None, release=.16, gravity=13.0):
    """Falls to pieces: every joint in ``seats`` drops to its own resting place and bounces.

    seats: [(joint, x, z, (pitch, yaw, roll), lift), ...], parents before children. Heights are measured from the
    sculpted parts, so each piece ends up lying on the ground, or ``lift`` metres above it if it lies on others.
    cloth: {joint: (pitch, yaw, roll)} final turn of hanging cloth against its parent.
    """
    st = {**BASE, **rig.stance}
    jolted = {**st, **(jolt or dict(hips=add(st["hips"], (0, .02, -.05)), spine=add(st["spine"], (-16, 6, 0)), head=add(st["head"], (-22, 14, 10)),
                                    arm_L=add(st["arm_L"], (.25, .35, .10)), arm_R=add(st["arm_R"], (.25, .30, .05)), jaw=(26, 0, 0)))}
    lead_in = keys(seconds, [(0, {}), (release * .75 / seconds, jolted, "stop"), (1, jolted, "stop")], base=st)
    start = solve(rig, jolted)
    ends = {}
    for joint, x, z, rot, lift in seats:
        q = turn(*rot).to_quaternion()
        ends[joint] = (Vector((x, lift - lowest(s, joint, q), z)), q)
    cloth = cloth or {}

    def pose(t):
        now = t * seconds
        p = solve(rig, lead_in.pose(t))
        for i, (joint, *_rest) in enumerate(seats):
            a, qa = start.world_pos(joint), start.world_rot(joint)
            b, qb = ends[joint]
            begin = release + .035 * noise(i, 3)
            if now <= begin:
                put(p, joint, a, qa) if now > release else None
                continue
            fall = max(.10, (2 * max(.01, a.y - b.y) / gravity) ** .5)
            u = (now - begin) / fall
            flat = min(1.0, u / 1.25)
            flat = 1 - (1 - flat) ** 1.6
            y = a.y + (b.y - a.y) * min(1, u) ** 2
            if u > 1:
                late, high = now - begin - fall, .10 * max(0, a.y - b.y)
                hop = 2 * (2 * high / gravity) ** .5
                if late < hop:
                    y += 4 * high * (late / hop) * (1 - late / hop)
                elif late < hop * 1.5:
                    v = (late - hop) / (hop * .5)
                    y += high * v * (1 - v)
            put(p, joint, (a.x + (b.x - a.x) * flat, y, a.z + (b.z - a.z) * flat), qa.slerp(qb, smoothstep(0, 1, flat)))
        settle = smoothstep(release, release + .42, now)
        for joint, rot in cloth.items():
            p.local[joint] = p.local[joint].slerp(turn(*rot).to_quaternion(), settle)
        return hold_cloth(p)
    return Clip(seconds, pose, False)


def lights_out(p, k, back=.05):
    """Sink the glowing eyes into the skull: k = 1 is dark."""
    p.move("eyes", (0, 0, -back * k))

