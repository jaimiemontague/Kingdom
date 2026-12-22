"""The two skeletons share this: a real human skeleton that has lain in a barrow, and the rotten cloth, mail and iron on it.

Every piece is rigid to one joint, so the bones can jump apart and fall in a heap without stretching anything.
"""
from math import cos, degrees, pi, radians, sin

from mathutils import Vector
import numpy as np

from body import head_point, head_space
from kit import M, mix, ragged, rough, smoothstep, spline
from rig import chain
from roster._undead import noise

BONE, AGED, STAIN = M.bone("#f6dfac"), M.bone("#cfa468"), M.bone("#76502c")
SOIL, SINEW, ROOT = M.bone("#2a1d13"), M.leather("#5b3b28"), M.wood("#4d3c29")
IRON, RUST = M.metal("#77706a"), M.metal("#583c2c")


def old(p, c, dark=0.0):
    """Brown stains soaked into bone; ``dark`` 0..1 adds the soil packed round a joint."""
    c = mix(c, AGED, min(.9, max(0.0, .26 + .60 * rough(p, .05, 1))))
    return mix(c, STAIN, min(.9, dark + .60 * smoothstep(.1, .9, rough(p, .11, 4))))


DRY = dict(dirt=.45, ao=.55)     # bones stay paler than the dirt and grass behind them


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


def bone(s, a, b, r, joint, *, ends=(1.8, 1.8), bow=(0, 0, 0), sides=7):
    """A long bone from a to b: slim shaft, swollen dirty ends. ends: how much wider than the shaft."""
    a, b, bow = Vector(a), Vector(b), Vector(bow)
    e0, e1 = ends
    rows = ((0, e0 * .55), (.03, e0 * .95), (.075, e0 * .92), (.17, 1.18), (.38, .96), (.62, .98), (.83, 1.2), (.925, e1 * .92), (.97, e1 * .95), (1, e1 * .55))
    axis = b - a

    def paint(p, c):
        t = (Vector(p) - a).dot(axis) / axis.length_squared
        return old(p, c, .62 * smoothstep(.17, .02, min(t, 1 - t)))
    s.limb([(a.lerp(b, t) + bow * sin(pi * t), r * k) for t, k in rows], BONE, joint, sides=sides, crease=75, paint=paint, **DRY)


def knob(s, at, size, joint, dark=.30, sides=7, rows=4, **kw):
    """A knuckle, condyle or small lumpy bone."""
    ball(s, at, size, BONE, joint, sides=sides, rows=rows, dent=(.0025, .02), paint=lambda p, c: old(p, c, dark), **{**DRY, **kw})


def scrap(s, points, joint, r=.005, color=SINEW, sides=4):
    """Dried sinew, a root or a strap end: a thin crooked strand that peters out."""
    n = len(points) - 1
    s.tube(points, [r * (1 if i < n else .25) * (.75 + .5 * noise(i, r * 900)) for i in range(n + 1)], color, joint, sides=sides, per=2)


def rib(s, y, rx, rz, z, drop, *, start=168, stop=26, high=.0112, thick=.0066, per=9):
    """One flat rib, sloping down from the spine to the front, on the left. Dark inside, so the far side of the cage recedes."""
    verts, faces, fc = [], [], []
    for i in range(per + 1):
        t = i / per
        a = radians(start + (stop - start) * t)
        out = Vector((sin(a), 0, cos(a)))
        c = Vector((rx * sin(a), y + .008 * sin(pi * min(1, t * 4)) - drop * smoothstep(-.10, 1.05, t), z + rz * cos(a)))
        h = high * (.70 + .45 * t if i < per else .55)
        verts += [c + Vector((0, h, 0)), c + out * thick, c - Vector((0, h, 0)), c - out * thick * .6]
    for i in range(per):
        for k in range(4):
            faces.append((i * 4 + k, i * 4 + (k + 1) % 4, i * 4 + 4 + (k + 1) % 4, i * 4 + 4 + k))
            fc.append(int(k > 1))
    s.solid(verts, faces + [(0, 1, 2, 3), tuple(range(per * 4, per * 4 + 4))], [BONE, mix(AGED, STAIN, .35)], "chest", face_colors=fc + [1, 1], crease=80, paint=old, **DRY)
    return c


def ribcage(s, *, broken_l=(), broken_r=()):
    """Ten pairs of ribs, breastbone, collar bones and shoulder blades. broken: {rib number: angle where it snapped, None if it is gone}."""
    top = s.rig["shoulder.L"].y
    ribs = ((.026, .064, .056, .030), (.000, .094, .076, .046), (-.030, .114, .089, .060), (-.061, .128, .098, .070), (-.092, .137, .104, .076), (-.123, .141, .107, .080),
            (-.154, .140, .106, .082), (-.185, .133, .101, .080), (-.215, .122, .092, .068), (-.243, .104, .080, .046))
    for side, broken in (("L", dict(broken_l)), ("R", dict(broken_r))):
        with s.side(side):
            for i, (y, rx, rz, drop) in enumerate(ribs):
                stop = broken.get(i, (24, 22, 21, 21, 24, 28, 34, 46, 66, 92)[i])
                if stop is None:
                    continue
                back = float(np.interp(y, (-.26, -.19, -.09, .03), (-.052, -.062, -.088, -.070)))
                tip = rib(s, top + y, rx * (1 + .03 * noise(i, ord(side))), rz, back + rz, drop + .012 * noise(i, 4 + ord(side)), stop=stop, per=8 if stop < 60 else 5)
                if i < 7 and i not in broken and noise(i, ord(side) * .7) > .22:              # dried gristle to the breastbone
                    s.limb([(tip, (.007, .005)), (tip.lerp(Vector((.012, top - .018 - .023 * i, .100)), .55) - Vector((0, .008, 0)), (.0055, .004)),
                            ((.012, top - .018 - .023 * i, .090 + .004 * i), (.005, .004))], mix(AGED, STAIN, .55), "chest", sides=4, crease=80)
    s.limb([((.002, top + .012, .070), (.026, .009)), ((0, top - .010, .082), (.031, .011)), ((-.002, top - .040, .094), (.016, .008)), ((0, top - .085, .106), (.021, .008)),
            ((.002, top - .135, .114), (.023, .008)), ((0, top - .160, .114), (.011, .006)), ((.004, top - .188, .112), (.006, .004))], BONE, "chest", sides=7, crease=60,
            paint=old, **DRY)
    with s.side("LR"):
        x = s.rig["arm.L"].x
        s.tube([(.020, top + .008, .074), (.070, top + .022, .082), (.125, top + .036, .040), (x - .008, top + .036, .000)], [.0135, .0095, .0095, .0125], BONE, "chest", sides=6, per=2,
               crease=75, paint=old, **DRY)

        def blade(u, v):
            """Shoulder blade: a thin triangle with a hollow in it, from the inner edge (u 0) to the socket (u 1)."""
            wide = (1 - v) ** .8 * (.105 - .020 * v) + .016
            return (.074 + .012 * v + wide * u, top + .026 - .030 * u * (1 - v) - .162 * v, -.100 - .018 * sin(pi * v) + .070 * u ** 1.4 * (1 - .5 * v) - .008 * sin(pi * u))
        s.sheet(blade, 4, 5, .008, BONE, "chest", crease=70, paint=old, **DRY)
        s.limb([((.078, top - .010, -.114), (.005, .005)), ((.125, top + .010, -.098), (.006, .013)), ((.168, top + .032, -.062), (.007, .014)),
                ((x - .002, top + .040, -.018), (.010, .016))], BONE, "chest", sides=6, front=(0, 1, -.4), crease=75, paint=old, **DRY)
        knob(s, (x - .026, top + .002, -.018), (.013, .024, .018), "chest")


def spine_bones(s, count=17):
    """Separate vertebrae from the pelvis to the skull, each fixed to the nearest joint."""
    r = s.rig
    h, sp, c, n, hd = (r[j].y for j in ("hips", "spine", "chest", "neck", "head"))
    path = spline([(h + .050, -.052), (sp, -.036), (c - .02, -.050), (c + .12, -.092), (n - .02, -.070), (hd + .066, -.022)], 10)
    for i in range(count):
        k = i / (count - 1) * (len(path) - 1)
        a, b = path[int(k)], path[min(len(path) - 1, int(k) + 1)]
        y, z = a + (b - a) * (k - int(k))
        big = 1.18 - .50 * i / count
        joint = "hips" if y < (h + sp) / 2 else "spine" if y < (sp + c) / 2 else "chest" if y < n - .02 else "neck" if y < hd + .01 else "head"
        lean = degrees(float((b - a)[1]) / max(1e-4, float((b - a)[0]))) if k < len(path) - 1 else 25
        with s.at((0, y, z), rot=(lean + 5 * (noise(i, 2) - .5), 14 * (noise(i, 5) - .5), 8 * (noise(i, 9) - .5))):
            s.body([(-.023, .025 * big, .021 * big), (-.004, .021 * big, .017 * big), (.016, .026 * big, .022 * big)], [mix(AGED, STAIN, .5), BONE], joint, sides=7, crease=60,
                   paint=old, **DRY)
            s.limb([((0, .002, -.014 * big), (.007, .010)), ((0, -.010, -.040 * big), (.004, .009)), ((0, -.022, -.060 * big), (.004, .005))], BONE, joint, sides=5,
                   front=(0, 1, 0), paint=old, **DRY)
            if .85 < big:
                s.limb([((-.046 * big, .004, -.022), (.004, .005)), ((0, .002, -.012), (.008, .008)), ((.046 * big, .004, -.022), (.004, .005))], AGED, joint, sides=4, front=(0, 1, 0))


def pelvis(s):
    r = s.rig
    h, hip = r["hips"].y, r["thigh.L"]
    crest = spline([(.040, h + .052, -.088), (.090, h + .096, -.066), (.128, h + .102, -.014), (.134, h + .066, .046)], 4)
    foot = spline([(.050, h + .002, -.074), (.070, h - .022, -.040), (.090, h - .024, .004), (.104, h + .004, .036)], 4)

    def wing(u, v):
        i = u * (len(crest) - 1)
        a, b = (Vector([float(np.interp(i, range(len(p)), p[:, k])) for k in range(3)]) for p in (crest, foot))
        return a.lerp(b, v) - Vector((.022, 0, -.006)) * sin(pi * v)
    with s.side("LR"):
        s.sheet(wing, 7, 3, .010, BONE, "hips", crease=65, paint=old, **DRY)
        s.tube([wing(i / 5, -.02) for i in range(6)], [.008, .010, .0115, .0115, .010, .008], BONE, "hips", sides=5, per=1, crease=75, paint=old, **DRY)
        knob(s, (hip.x - .006, hip.y + .004, 0), (.032, .038, .036), "hips", sides=8, rows=6)
        s.tube([(hip.x - .016, hip.y - .002, .024), (.045, hip.y - .014, .052), (.004, hip.y - .024, .064)], [.014, .010, .014], BONE, "hips", sides=6, per=2, paint=old, **DRY)
        s.tube([(hip.x - .014, hip.y - .018, -.018), (.066, hip.y - .078, -.024), (.044, hip.y - .074, .014), (.008, hip.y - .040, .058)], [.018, .017, .010, .010], BONE, "hips",
               sides=6, per=2, paint=old, **DRY)
    s.limb([((0, h + .058, -.058), (.046, .017)), ((0, h + .030, -.076), (.044, .016)), ((.002, h - .012, -.090), (.030, .012)), ((0, h - .048, -.084), (.016, .009)),
            ((-.004, h - .076, -.062), (.007, .006))], BONE, "hips", sides=8, crease=70, paint=lambda p, c: old(p, c, .5 * (abs(abs(p[0]) - .022) < .006)), **DRY)


def limbs(s, *, arm=.0155, leg=.0205):
    """Arm and leg bones: single upper bones, paired lower ones with a gap between."""
    r = s.rig
    d = r.arm_dir
    side, z = Vector((-d.y, d.x, 0)), Vector((0, 0, 1))                       # along the elbow's hinge, outwards; the way it folds
    with s.side("LR"):
        a, e, w = r["arm.L"], r["forearm.L"], r["hand.L"]
        knob(s, a - side * .006 + d * .004, (.025, .026, .025), "arm.L", .15, sides=8, rows=6)
        knob(s, a + side * .012 + d * .016, (.013, .020, .017), "arm.L")
        bone(s, a + d * .008, e - d * .004, arm, "arm.L", ends=(1.65, 1.5), bow=side * .004 - z * .004)
        for k, q in ((-1, .0165), (1, .0145)):
            knob(s, e + side * .017 * k - d * .004, (q * .95, q, q), "arm.L")
        bone(s, e - side * .007 + d * .004 - z * .006, w - side * .012 - d * .006, arm * .70, "forearm.L", ends=(2.0, 1.35), bow=-side * .006 - z * .006, sides=6)       # ulna
        knob(s, e - side * .005 - d * .008 - z * .017, (.011, .016, .012), "forearm.L", rows=4)
        bone(s, e + side * .014 + d * .014 + z * .002, w + side * .008 - d * .004 + z * .004, arm * .76, "forearm.L", ends=(1.6, 2.1), bow=side * .009 + z * .006, sides=6)     # radius
        h, k, f = r["thigh.L"], r["shin.L"], r["foot.L"]
        knob(s, h, .024, "thigh.L", .1, sides=8, rows=6)
        s.limb([(h, .014), (h + Vector((.026, -.012, 0)), (.015, .017)), (h + Vector((.040, -.022, -.002)), .021), (h + Vector((.038, -.052, -.002)), .017)], BONE, "thigh.L",
               sides=7, crease=75, paint=old, **DRY)
        bone(s, h + Vector((.036, -.030, 0)), k + Vector((0, .016, -.002)), leg, "thigh.L", ends=(1.3, 1.6), bow=(.004, 0, .012))
        for x in (-.019, .019):
            knob(s, k + Vector((x, .012, -.004)), (.0165, .021, .025), "thigh.L")
        knob(s, k + Vector((0, .008, .034)), (.018, .021, .010), "shin.L", .1)
        bone(s, k + Vector((-.004, -.014, .002)), f + Vector((-.006, .012, .002)), leg * .92, "shin.L", ends=(2.05, 1.35), bow=(-.002, 0, .010))                    # tibia
        knob(s, f + Vector((-.024, .006, .004)), (.010, .016, .013), "shin.L", rows=4)
        bone(s, k + Vector((.028, -.036, -.012)), f + Vector((.024, -.002, -.004)), leg * .46, "shin.L", ends=(1.9, 2.1), bow=(.006, 0, -.006), sides=5)                         # fibula


def bony_hand(s, which="LR", *, size=1.0):
    """A bony fist closed round the grip axis."""
    with s.held(which), s.at(scale=size):
        for x, y, z, q in ((.000, .058, -.012, .015), (.010, .056, .014, .014), (.012, .046, .000, .013)):
            knob(s, (x, y, z), (q, q * .85, q), "hand.L", .5, sides=6, rows=4)
        for i in range(4):
            z = -.033 + .0220 * i
            k = (.92, 1.0, 1.04, .98)[i]
            s.limb([((.010, .050, z * .60), .0075), ((.024, .022, z * .85), .0052), ((.034, -.012, z), .0068), ((.037, -.024, z), .0092)], BONE, "hand.L", sides=5, crease=75,
                   paint=old, **DRY)
            s.limb([((.036, -.026, z), .0082), ((.018, -.040 * k, z), .0056), ((-.002, -.043 * k, z), .0085), ((-.022, -.034 * k, z + .001), .0054), ((-.033, -.014, z + .001), .0074),
                    ((-.033, .004, z + .002), .0050), ((-.028, .014, z + .002), .002)], [AGED, BONE, AGED, BONE, AGED, BONE], "hand.L", sides=5, crease=75, **DRY)
        s.limb([((.012, .048, .024), .009), ((-.008, .036, .046), .0062), ((-.024, .020, .052), .0088), ((-.038, .002, .046), .0056), ((-.042, -.012, .040), .002)], BONE, "hand.L",
               sides=5, crease=75, paint=old, **DRY)


def bony_foot(s, which="LR"):
    f = s.rig["foot.L"]
    x, z = f.x, f.z
    with s.side(which):
        knob(s, (x, f.y - .016, z + .008), (.022, .020, .030), "foot.L", .5, sides=8)
        s.limb([((x - .001, .052, z + .020), (.014, .014)), ((x, .044, z - .014), (.019, .021)), ((x + .002, .032, z - .044), (.018, .023)), ((x + .002, .028, z - .062), (.012, .017))],
               BONE, "foot.L", sides=7, front=(0, 1, 0), crease=75, paint=lambda p, c: old(p, c, .3), **DRY)
        s.limb([((x, .060, z + .022), (.020, .015)), ((x - .002, .052, z + .050), (.029, .014)), ((x - .002, .044, z + .068), (.031, .010))], AGED, "foot.L", sides=8,
               front=(0, 1, 0), crease=60, dent=(.004, .02), paint=lambda p, c: old(p, c, .3), **DRY)
        for i in range(5):
            k, long = i - 2, (1.0, 1.06, 1.0, .92, .82)[i]
            fat = 1.45 if i == 0 else 1.0
            at = lambda t, y, k=k, long=long: (x + (.0125 + .008 * t) * k, y, z + .058 + .120 * long * t)           # noqa: E731
            s.limb([(at(0, .044), .0078 * fat), (at(.28, .034), .0055 * fat), (at(.56, .020), .0085 * fat), (at(.63, .019), .0082 * fat), (at(.78, .020), .0052 * fat),
                    (at(.88, .015), .0068 * fat), (at(1.0, .007), .0030 * fat)], [BONE, BONE, AGED, BONE, BONE, AGED], "foot.L", sides=5, crease=75, **DRY)


# ------------------------------------------------------------------------- skull
# y, half width, front z, back z, in head_space units: the face hangs from the front of an egg, with nothing behind it but the jaw.
SKULL = np.array(spline([(.050, .049, .112, .010), (.066, .054, .117, -.010), (.084, .060, .112, -.040), (.100, .078, .106, -.085), (.118, .097, .102, -.118), (.140, .104, .098, -.140),
                         (.165, .107, .104, -.156), (.188, .112, .118, -.166), (.215, .120, .125, -.172), (.248, .126, .121, -.170), (.282, .121, .104, -.154),
                         (.312, .102, .074, -.122), (.334, .066, .036, -.080), (.344, .020, -.004, -.038)], 6))
EYE = (.0455, .157)


def _socket(x, y):
    """Under 1 inside an eye socket: a rounded square that droops at its outer corner."""
    a = abs(x) - EYE[0]
    return (abs(a / .0305) ** 3 + abs((y - EYE[1] + .20 * a) / .0275) ** 3) ** (1 / 3)


def _nose(x, y):
    """Under 1 inside the nasal hole: a pear, split at the foot by the little spine."""
    return max(abs(x) / (.0035 + .0135 * smoothstep(.143, .108, y)), abs(y - .1165) / .0235)


def skull(s, spark, *, scale=1.0, hole=(.040, .250), gaps=(4,), low_gaps=(2, 7), askew=5):
    """A long-dead skull on the head joint, its hinged ``jaw`` and a dim spark in each socket on the ``eyes`` joint.

    hole: where the forehead is stove in (x, y). gaps, low_gaps: missing teeth. askew: how crooked the jaw hangs, degrees.
    """
    s.rig.add("jaw", "head", head_point(s, (0, .122, -.006), scale))
    s.rig.add("eyes", "head", head_point(s, (0, EYE[1], .06), scale))
    bump = lambda x, y, at, size: pow(2.718, -((x - at[0]) / size[0]) ** 2 - ((y - at[1]) / size[1]) ** 2)                     # noqa: E731
    stove = lambda x, y: ((x - hole[0]) ** 2 + ((y - hole[1]) * .85) ** 2) ** .5 / (.0165 + .005 * rough((x, y, 0), .015, 3))   # noqa: E731
    angles = [radians(a) for a in (*np.linspace(-84, 84, 25), 104, 128, 154, 180, 206, 232, 256)]
    n = len(angles)

    def surface(a, y):
        rx, front, back = (float(np.interp(y, SKULL[:, 0], SKULL[:, k])) for k in (1, 2, 3))
        mid = .040 * smoothstep(.115, .080, y)
        e = 2.2 + .7 * pow(2.718, -((y - .150) / .045) ** 2)                                 # flat across the eyes and cheeks
        sx, cz = sin(a), cos(a)
        r = (abs(sx) ** e + abs(cz) ** e) ** (-1 / e)
        x, z = rx * sx * r, mid + cz * r * ((front - mid) if cz > 0 else (mid - back))
        w, q = abs(x), smoothstep(.0, .45, cz)
        temple = smoothstep(.112, .135, y) * smoothstep(.235, .190, y) * smoothstep(-.050, .010, z) * smoothstep(.092, .066, z)
        x *= 1 - .17 * temple
        eye, nose = _socket(x, y), _nose(x, y)
        z += q * (-.050 * smoothstep(1.10, .70, eye) + .007 * bump(eye, 0, (1.22, 0), (.17, 1)) * (1 + 1.1 * smoothstep(.160, .182, y))
                  + .007 * bump(w, y, (.034, .190), (.036, .010)) - .032 * smoothstep(1.18, .75, nose) + .016 * bump(w, y, (0, .150), (.010, .012)) * (nose > .9)
                  + .006 * bump(w, y, (0, .089), (.007, .007)) + .013 * bump(w, y, (.072, .114), (.022, .013)) - .013 * bump(w, y, (.047, .096), (.014, .013))
                  - .016 * smoothstep(1.1, .7, stove(x, y)))
        return x, y, z

    def paint(p, c):
        x, y, z = p
        c = old(p, c, .55 * smoothstep(.125, .075, y) * smoothstep(.06, .0, z))
        if z > .02:
            c = mix(c, SOIL, .96 * max(smoothstep(1.02, .80, _socket(x, y)), smoothstep(1.12, .86, _nose(x, y)), smoothstep(1.05, .75, stove(x, y))))
            c = mix(c, STAIN, .55 * max(bump(abs(x), y, (.047, .094), (.016, .010)), smoothstep(1.5, 1.05, _socket(x, y)) * .8))
        return c
    ys = [.050, .061, .073, .084, *np.arange(.0925, .196, .0072), .206, .219, .234, .248, .262, .282, .308, .331, .344]
    verts = [surface(a, float(y)) for y in ys for a in angles]
    faces = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(len(ys) - 1) for k in range(n)]
    with head_space(s, scale):
        s.solid(verts, [*faces, tuple(range(n)), tuple(range((len(ys) - 1) * n, len(ys) * n))], [BONE, SOIL], "head", face_colors=[0] * len(faces) + [1, 0], crease=75, paint=paint,
                dirt=.45, ao=.75)
        for line in (((0, 0), (-.012, .020), (-.006, .036), (-.020, .056)), ((.0, -.012), (.010, -.030), (.004, -.046), (.012, -.062)),
                     ((-.010, -.004), (-.032, -.010), (-.042, .004), (-.064, .002))):
            path = []
            for dx, dy in line:
                x, y = hole[0] + dx, min(.330, hole[1] + dy)
                path.append(min((Vector(surface(radians(a), y)) for a in range(-88, 89, 2)), key=lambda q: abs(q.x - x)))
            s.limb([(q + Vector((0, 0, .0004)), w) for q, w in zip(path, (.0042, .0030, .0026, .0008))], SOIL, "head", sides=4, ao=0)
        for k in (-1, 1):
            s.tube([(.066 * k, .113, .082), (.090 * k, .116, .056), (.101 * k, .123, .016), (.090 * k, .131, -.040)], [.010, .0095, .0060, .007], BONE, "head", sides=5, per=2,
                   crease=75, paint=old, **DRY)
            ball(s, (EYE[0] * k, EYE[1] - .003, .064), .0095, spark, "eyes", sides=10, rows=6, glow=1, ao=0, edge=0,
                 paint=lambda p, c: mix(c, "#1c0d07", smoothstep(.0, .008, (p[0] ** 2 + p[1] ** 2) ** .5) ** .5))       # bright only at its heart

        def tooth(i, count, low):
            a = radians((i / (count - 1) - .5) * 158)
            at = Vector((.0465 * sin(a), 0, .050 + .064 * cos(a))) * (.94 if low else 1)
            size = (.0128, .0145 + .005 * noise(i, 3 + low), .0085)
            at.y = .0165 + size[1] * .3 if low else .054 - size[1] * .32
            s.box(at, size, mix(M.bone("#d8bb82"), STAIN, .75 * noise(i, 8 + low) ** 2), "jaw" if low else "head", rot=(0, degrees(a), 9 * (noise(i, 6 + low) - .5)), bevel=0,
                  taper=(.90, .8) if low else (1.05, 1.3), **DRY)
        for i in range(13):
            if i not in gaps:
                tooth(i, 13, 0)
        with s.at((0, .122, -.006), rot=(0, askew * .5, askew)), s.at((.002, -.122, .006)):
            for i in range(12):
                if i not in low_gaps:
                    tooth(i, 12, 1)
            half = [((.090, .130, -.010), (.008, .008)), ((.087, .104, -.004), (.0060, .021)), ((.082, .066, .003), (.0065, .026)), ((.075, .026, .016), (.0090, .026)),
                    ((.062, .009, .046), (.0090, .021)), ((.044, -.003, .078), (.0100, .0190)), ((.024, -.009, .102), (.0115, .0190)), ((0, -.012, .110), (.0125, .0200))]
            path = half + [((-x, y, z), r) for (x, y, z), r in half[-2::-1]]
            up = ((0, 0, 1), (0, 0, 1), (0, .1, 1), (0, .8, .8), (0, 1, .2), (0, 1, 0), (0, 1, 0), (0, 1, 0))                # which way is "tall" along half the jaw
            s.limb(path, BONE, "jaw", sides=7, front=lambda i: up[min(i, 14 - i)], crease=75,
                   paint=lambda p, c: old(p, c, .5 * smoothstep(.004, .016, p[1]) * smoothstep(.03, .07, p[2])), **DRY)


def skeleton_bones(s, spark, *, broken_l=(), broken_r=(), **skull_options):
    """The whole skeleton, bare, with the last sinews still on it."""
    ribcage(s, broken_l=broken_l, broken_r=broken_r)
    spine_bones(s)
    pelvis(s)
    limbs(s)
    bony_hand(s)
    bony_foot(s)
    skull(s, spark, **skull_options)
    r = s.rig
    k, e = r["shin.L"], r["forearm.L"]
    for side, x, z in (("L", .022, 1), ("R", -.026, -1), ("L", -.030, -.5), ("R", .030, .6)):
        with s.side(side):
            scrap(s, [k + Vector(p) for p in ((x * .6, .060, .008 * z), (x * 1.3, .026, .016 * z), (x * 1.25, -.004, .020 * z), (x * .75, -.060, .016 * z))], "shin.L", .0055)
            scrap(s, [e + Vector(p) for p in ((-.010 * z, .040, .014), (.016, .004, .022 * z), (.026, -.050, .010))], "forearm.L", .0045)


# ------------------------------------------------------------------- things that rot
def rag(s, fn, nu, nv, thickness, color, joint, *, hole=None, lining=None, jitter=.30, seed=1.0, **kw):
    """``Sculpt.sheet`` with pieces missing. hole(u, v): True where the stuff is gone. jitter roughens the grid so nothing is square.
    lining: colour of the back."""
    w = nu + 1
    uv = [(min(1, max(0, (i + jitter * (noise(i + 31 * j, seed) - .5) * (0 < i < nu)) / nu)), min(1, max(0, (j + jitter * (noise(i + 31 * j, seed + 4) - .5) * (0 < j < nv)) / nv)))
          for j in range(nv + 1) for i in range(w)]
    p = np.array([tuple(fn(u, v)) for u, v in uv], float).reshape(nv + 1, w, 3)
    n = np.cross(np.gradient(p, axis=1), np.gradient(p, axis=0))
    n /= np.maximum(1e-9, np.linalg.norm(n, axis=2, keepdims=True))
    verts = np.concatenate([(p + n * thickness / 2).reshape(-1, 3), (p - n * thickness / 2).reshape(-1, 3)])
    gone = [bool(hole and hole(u, v)) for u, v in uv]
    o, faces, fc, edges = w * (nv + 1), [], [], {}
    for j in range(nv):
        for i in range(nu):
            f = [q for q in (j * w + i, j * w + i + 1, (j + 1) * w + i + 1, (j + 1) * w + i) if not gone[q]]
            if len(f) > 2:
                faces += [tuple(f), tuple(o + q for q in f[::-1])]
                fc += [0, 1]
                edges.update(dict.fromkeys(zip(f, f[1:] + f[:1])))
    walls = [(b, a, o + a, o + b) for a, b in edges if (b, a) not in edges]
    s.solid(verts, faces + walls, [color, lining or color], joint, face_colors=fc + [0] * len(walls), **{"crease": 60, **kw})


def moth(size=.16, amount=.42, seed=0.0, low=0.0):
    """Hole test for ``rag``: irregular bites, more of them towards the hem (v 1); none above v = low."""
    return lambda u, v: v > low and rough((u, v * .8, seed), size, seed) > 1.25 - amount * (.6 + .9 * v)


def draped(s, color, *, span=(0, 360), long=lambda a: .16, nu=30, nv=7, thickness=.010, seed=1.0, torn=.10, notches=12, lift=0.0, hole=None, follow=.6, **kw):
    """Rotten stuff lying over the bare shoulders. span: degrees round the neck, 0 front, 90 left. long(a): how far it hangs."""
    top, x = s.rig["shoulder.L"].y + lift, s.rig["arm.L"].x
    # v, x, z, y at the side, y in front
    prof = np.array(((0, .070, .066, .048, .048), (.22, .130, .100, .044, .020), (.42, x + .022, .124, .044, -.022), (.56, x + .046, .134, .008, -.060), (1, x + .062, .150, 0, 0)))

    def fn(u, v):
        a = radians(span[1] + (span[0] - span[1]) * u)                   # this way round the outside is out
        rx, rz, side, front = (float(np.interp(v, prof[:, 0], prof[:, k])) for k in range(1, 5))
        flank = sin(a) ** 2
        hang = -max(.02, long(degrees(a) % 360) - torn * ragged(u, notches, seed)) * smoothstep(.40, 1, v)
        fold = 1 + .050 * smoothstep(.35, .9, v) * cos(11 * a + seed)
        # room for the spine
        return rx * sin(a) * fold, top + front + (side - front) * flank + hang, -.012 + rz * cos(a) * fold * (1 + .16 * max(0, -cos(a)) * smoothstep(1.2, .5, v))

    def weights(p):
        return "chest", "arm.L" if p[0] > 0 else "arm.R", follow * smoothstep(.12, .25, abs(p[0]))
    rag(s, fn, nu, nv, thickness, color, weights, hole=hole, seed=seed, **kw)


def loin_rag(s, color, *, front=True, length=.36, width=.19, seed=1.0, z=.118, top=None, torn=.24, nu=8, nv=6):
    """What is left of a tunic: a rotten strip under the belt on its own swinging joints; the thigh pushes it out of the way."""
    r = s.rig
    top = r["hips"].y + .035 if top is None else top
    k, base = (1, "skirt.F") if front else (-1, "skirt.B")
    names = r.dangle("rag.F" if front else "rag.B", base, [(0, top - length * t, k * (z + .035 * t)) for t in (0, .5, 1)], stiff=.22, drag=.55, limit=(-40, 8) if front else (-8, 45))

    def fn(u, v):
        a = (u - .5) * 2
        d = v * (length - torn * ragged(u, 5, seed, 1.1) - .05 * a * (1 if front else -1))
        return a * width / 2 * (1 - .10 * v) + .010 * sin(9 * v + seed), top - d, k * (z + .10 * d - .026 * a * a + .013 * cos(u * 5 * pi + seed) * smoothstep(0, .6, v))
    rag(s, fn, nu, nv, .009, color, chain(base, *names, soft=.05), hole=moth(.17, .62, seed, .25), seed=seed, fade=(.72, 1.08), dirt=1.4)


def strap_belt(s, color, *, y, size=(.142, .112), tilt=5, buckle=RUST):
    """A cracked strap slung crooked on the hip bones, its end hanging."""
    with s.at((0, y, -.006), rot=(0, 0, tilt)):
        s.ring((0, 0, 0), size, .006, color, "hips", height=.034, sides=16, tube=4, dent=(.004, .05))
        s.ring((.030, 0, size[1] + .010), (.022, .020), .0045, buckle, "hips", rot=(90, 0, 8), sides=8, tube=4)
        s.limb([((.044, 0, size[1] + .006), (.015, .004)), ((.066, -.040, size[1] + .012), (.014, .004)), ((.068, -.105, size[1] + .020), (.012, .003)),
                ((.060, -.135, size[1] + .020), (.004, .002))], color, "hips", sides=4)
