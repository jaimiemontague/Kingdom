"""Tax collector: a heavy, hard-faced crown officer. Greasy wine-red coat over a straining waistcoat, chain of office gone dull,
low dented hat, iron spectacles, stuffed ledger, coin satchel, keys and a cudgel."""
from math import cos, exp, pi, radians, sin

from mathutils import Matrix, Vector
import numpy as np

from roster._townsfolk import after, bead, coin, fist, hold, jiggle, place, pulse
from body import ARM, HEAD, LEG, along, head, head_point, head_space, neck
from kit import M, Sculpt, mix, ragged, rough, smoothstep, spline, tint, turn
from rig import Clip, Humanoid, chain, hurt, idle, keys, run, skirt, solve

WINE, DEEP_WINE, LINING = M.cloth("#7a2c2a"), M.cloth("#451c1b"), M.cloth("#2c1814")
BRASS, IRON, COIN = M.metal("#8a6a36"), M.metal("#55585a"), M.metal("#a5823e")
BUFF, LINEN, STOCKING, BREECHES, FELT = M.cloth("#a08c60"), M.cloth("#b8ad94"), M.cloth("#aaa08c"), M.cloth("#3a3029"), M.cloth("#2a2623")
LEATHER, DARK_LEATHER, SOLE, BOOK, PAPER = M.leather("#6b4527"), M.leather("#3a2517"), M.leather("#1f150e"), M.leather("#54361f"), M.cloth("#c2b48d")
SKIN, HAIR, DARK = M.skin("#c4917a"), M.fur("#8b857a"), M.plain("#120d0a")
COINS = 5
# How heavy he is: height above the hips joint, half width, reach of the belly in front, back. The belly hangs over the belt.
GIRTH = [(-.120, .160, .135, .150), (-.055, .218, .184, .180), (-.020, .238, .235, .186), (.030, .254, .286, .188), (.085, .260, .306, .186), (.150, .256, .298, .182),
         (.215, .245, .268, .177), (.285, .231, .228, .173), (.350, .219, .194, .167), (.420, .196, .160, .152), (.480, .148, .120, .122), (.530, .092, .090, .092)]


def build():
    rig = r = Humanoid(leg=.98, torso=1.04, shoulders=1.16, hips=1.15)
    s = Sculpt(rig, dirt=1.1)
    h = r["hips"].y
    rig.add("belly", "spine", (0, h + .10, .06))
    trunk = _paunch(rig)
    _waistcoat(s, trunk)
    _coat(s, trunk)
    _legs(s)
    neck(s, SKIN, .074)
    since = len(s.parts)
    fist(s, SKIN, size=1.02)
    with s.side("LR"):
        bead(s, tuple(r["hand.L"]), .043, SKIN, "hand.L", sides=8)
    for part in s.parts[since:]:        # ink on the fingers of his writing hand
        part["cols"] = np.array([mix(tuple(c), "#15161c", .85 * smoothstep(-.2, .4, rough(p, .030)) if p[0] < 0 else 0)
                                 for p, c in zip(part["pos"][part["corners"]], part["cols"])], float)
    _neckcloth(s)
    _chain_of_office(s, trunk)
    _head(s)
    _belt(s)
    _satchel(s, trunk)
    _ledger(s)
    # A grey rag in the breast pocket; the resting clip takes it out and mops his brow with it.
    spot = _skin(h, h + .300, 53, .030)
    hanky = rig.add("hanky", "chest", spot)

    def rag(u, v):
        """Gathered where the pocket holds it: one end tucked down inside, the other lolling over the edge."""
        a, y = (u - .5) * 2, -.130 + .215 * v
        loose, over = smoothstep(.0, .09, abs(y)), max(0, y - .012)
        return (a * (.016 + .044 * loose) + .10 * over, y - 1.9 * over - .022 * ragged(u, 5, 2) * smoothstep(.7, 1, v), .008 * loose * cos(6 * a + 8 * v) + .022 * smoothstep(0, .020, over))
    with s.at(tuple(spot), rot=(4, 50, 0)):
        s.sheet(rag, 5, 8, .007, LINEN, hanky, crease=70, ao=.25, dirt=1.6)
    # Loose change, kept out of sight inside him until a clip wants it.
    for i in range(COINS):
        name = rig.add(f"coin.{i}", "hips", (0, h + .04 * i, 0))
        coin(s, tuple(rig[name]), name, size=.026, color=COIN, ao=0, dirt=.4)
    return dict(sculpt=s, height=rig.height, stride=2.4, clips=_clips(rig))


def _skin(h, y, degrees, out=0.0):
    """A point on (or ``out`` metres above) his round body at height y. 0 degrees is the front, 90 his left."""
    rows = np.array(GIRTH)
    w, f, b = (float(np.interp(y - h, rows[:, 0], rows[:, k])) for k in (1, 2, 3))
    a = radians(degrees)
    return Vector((sin(a) * (w + out), y, cos(a) * ((f if cos(a) >= 0 else b) + out)))


def _paunch(rig):
    """Trunk weights with a soft belly that hangs on its own joint."""
    trunk = chain("hips", "spine", "chest", soft=.06)
    mid = rig["belly"].y

    def weights(p):
        a, b, w = trunk(p)
        far = (p[0] / .27) ** 2 + ((p[1] - mid) / .235) ** 2
        soft = (1 - smoothstep(.10, 1.0, far)) * smoothstep(-.02, .13, p[2])
        return (b if w > .5 else a, "belly", soft * .95) if soft > .03 else (a, b, w)
    return weights


def _waistcoat(s, trunk):
    """This is the body itself: breeches, a strip of shirt where the waistcoat rides up, then stained buff cloth dragged tight at each button."""
    h = s.rig["hips"].y
    rows = [(h + y, w, (f, b)) for y, w, f, b in spline(GIRTH, 2)]
    first, pitch = h + .045, .062

    def strain(a, t):
        y = rows[round(t * (len(rows) - 1))][0]
        side = (a + pi) % (2 * pi) - pi
        pull = .020 * cos(2 * pi * (y - first) / pitch) * exp(-(side / .55) ** 2) * smoothstep(.06, .22, abs(side)) * smoothstep(first - .06, first, y) * smoothstep(h + .40, h + .30, y)
        return 1 + pull + .008 * cos(7 * a + 30 * y)

    def supper(p, c):
        x, y, z = p
        if y < h + .02 or z < 0:
            return c
        spill = max(0, rough(p, .055, 2) - .15) + .9 * exp(-((x + .045) / .035) ** 2 - ((y - h - .16) / .060) ** 2) + .7 * exp(-((x - .07) / .022) ** 2 - ((y - h - .10) / .045) ** 2)
        return mix(c, "#3d2a18", min(.75, spill * .62))
    s.body(rows, [BREECHES] * 4 + [LINEN] + [BUFF], trunk, sides=22, crease=60, shape=strain, paint=supper, fade=(.80, 1.06), dirt=1.2)
    s.sheet(lambda u, v: tuple(_skin(h, h + .008 + (.012 * ragged(u, 7, 4) if v < .5 else .020), -58 + 116 * u, .004)), 16, 1, .010, tint(BUFF, .72), trunk)   # its bottom edge
    for i in range(6):
        y = first + pitch * i
        if i != 4:
            bead(s, tuple(_skin(h, y, 1, .006)), (.0125, .0125, .008), BRASS, trunk, sides=8, rows=4)
        else:       # popped off: a bit of thread is left
            s.limb([(tuple(_skin(h, y, 1, .002)), .0025), (tuple(_skin(h, y - .012, 2, .010)), .0022), (tuple(_skin(h, y - .030, 1, .008)), .001)], DARK_LEATHER, trunk, sides=4)
        if i < 5:       # shirt showing between the buttons
            gap = .010 if i == 3 or i == 4 else .006
            s.limb([(tuple(_skin(h, y + pitch * k, 1, .002)), (gap * w, .004)) for k, w in ((.16, .2), (.35, .9), (.65, .9), (.84, .2))], tint(LINEN, .80), trunk, sides=4)


def _coat(s, trunk):
    """Knee-length wool coat that no longer meets over the belly: broad collar, turned-back fronts, deep greasy cuffs, a mended tail."""
    r = s.rig
    h, n = r["hips"].y, r["neck"].y
    top, waist, hem = h + .485, h + .020, r["shin.L"].y - .055
    narrow = lambda u: .5 + (u - .5) * (1.30 - 1.20 * (u - .5) ** 2)      # noqa: E731  finer cells along the edges
    gap = lambda v: 14 + 30 * smoothstep(0, .60, v) - 3 * smoothstep(.75, 1, v)      # noqa: E731

    def upper(u, v, out=.020):
        a = gap(v) + (360 - 2 * gap(v)) * narrow(u)
        return tuple(_skin(h, top + (waist - top) * v, a, out + .005 * sin(v * 17 + a * .05) * smoothstep(.2, .6, v)))

    def lower(u, v, out=.020):
        g = 41 + 13 * v + 2 * sin(5 * v)
        a = g + (360 - 2 * g) * narrow(u)
        p = _skin(h, waist - .03 * v, a, out)
        vent = 1 - .16 * max(0, cos(radians(a - 180))) ** 60 * v
        fold = .050 * cos(radians(a * 9)) + .030 * cos(radians(a * 5 + 40))
        flare = (1 + (.20 + fold * smoothstep(.05, .8, v)) * v ** .8) * vent
        tear = .085 * ragged(u, 19, 3.0) * smoothstep(.78, 1, v)
        return (p.x * flare, waist + .012 + (hem - waist) * v + tear, (p.z + .010 * v) * flare)

    def grease(p, c):
        """Years of hands and gravy: dark along the edges and the seat, faded across the shoulders."""
        front = smoothstep(.10, .20, p[2])
        c = mix(c, "#1d100e", min(.70, .50 * max(0, rough(p, .09, 1)) + .22 * front))
        return tint(c, 1 + .22 * smoothstep(h + .30, h + .48, p[1]) * (.6 + .4 * rough(p, .05)))
    wool = dict(crease=55, dent=(.007, .085), paint=grease)
    s.sheet(lambda u, v: upper(u, v * 1.05, .020 + .008 * v), 20, 8, .016, WINE, trunk, **wool)
    s.sheet(lower, 33, 8, .014, [WINE, DEEP_WINE], skirt(), colors=lambda u, v: int(u < .035 or u > .965), fade=(.74, 1.04), dirt=1.4, **{**wool, "dent": (.006, .10)})
    for k in (-1, 1):
        # Fronts folded back on themselves, buttons down the edge. One is long gone.
        def front(u, v, k=k):
            v = v * .80
            wide = 3 + 25 * (1 - v / .80) ** .8
            y = top - .012 + (waist - top) * v
            return tuple(_skin(h, y, k * (gap(v) - 2.5 + wide * u), .036 + .010 * sin(pi * u) - .008 * u))
        s.sheet(front, 3, 8, .012, DEEP_WINE, trunk, crease=55, dent=(.004, .06), paint=grease)
        for i in range(5):
            v = .30 + .155 * i
            at = tuple(_skin(h, top + (waist - top) * v, k * (gap(v) + 9), .051 if v < .65 else .036))
            if (k, i) == (-1, 2):
                s.limb([(at, .003), ((at[0], at[1] - .022, at[2] + .008), .001)], LINING, trunk, sides=4)
            else:
                bead(s, at, (.018, .018, .009), BRASS, trunk, rot=(-8, k * (gap(v) + 9), 0), sides=8, rows=3)
        # Pocket flaps on the tails; the left one is half torn off.
        at = Vector(lower(.5 - .25 * k, .30, .032))
        with s.at(tuple(at), rot=(-6, 78 * k, 9 if k > 0 else 0)):
            s.plate([(-.068, .028), (.068, .028), (.072, -.022), (.030, -.036), (-.030, -.034), (-.070, -.022)], .012, DEEP_WINE, skirt(), bevel=.003, dent=(.004, .04), dirt=1.5)
            for x in (-.044, 0, .044) if k < 0 else (-.044,):
                bead(s, (x, -.018, .010), (.011, .011, .007), BRASS, skirt(), sides=6, rows=4)
    # A half belt behind, and a patch somebody sewed on with thick thread.
    s.sheet(lambda u, v: tuple(_skin(h, h + .046 - .052 * v + .004 * sin(9 * u), 128 + 104 * u, .036)), 8, 1, .012, DEEP_WINE, "hips", dent=(.003, .05))
    for a in (134, 226):
        bead(s, tuple(_skin(h, h + .020, a, .046)), (.016, .016, .009), BRASS, "hips", rot=(0, a, 0), sides=7, rows=4)
    patch = lambda u, v: lower(.555 + .085 * u + .006 * sin(9 * v), .46 + .24 * v + .010 * sin(8 * u), .031)      # noqa: E731
    s.sheet(patch, 3, 3, .006, M.cloth("#4d3227"), skirt(), crease=55, dirt=1.4)
    for i in range(12):
        side, f = i % 4, (i // 4 + .5) / 3
        a, b = [((f, k), (k, f), (f, 1 - k), (1 - k, f))[side] for k in (-.05, .09)]
        s.limb([((Vector(patch(*a)) * 1.008), .0026), ((Vector(patch(*b)) * 1.012), .0026)], M.cloth("#857555"), skirt(), sides=3, ao=.4)
    # Broad collar, turned down over the shoulders.
    stand = spline([(.098, .092, -.012), (.112, .110, .030), (.140, .132, .020), (.205, .160, -.045), (.236, .176, -.088)], 2)

    def collar(u, v):
        a = radians(20 + 320 * u)
        x, z, y = (float(np.interp(v * (len(stand) - 1), range(len(stand)), stand[:, k])) for k in range(3))
        limp = 1 + .035 * cos(5 * a + 1) * v
        return (x * sin(a) * limp, n + y - .030 * max(0, cos(a)) * v - .016 * ragged(u, 12, 6) * smoothstep(.8, 1, v), (z * limp + (.034 if cos(a) > 0 else 0) * v) * cos(a))
    s.sheet(collar, 20, 5, .014, DEEP_WINE, "chest", crease=60, dent=(.005, .07), paint=grease)

    elbow = (r["forearm.L"] - r["arm.L"]).length
    wrist = elbow + (r["hand.L"] - r["forearm.L"]).length
    with s.arm_space("arm.L"):
        rows = [(.052, .036, .050, -.034, 0), (.030, .062, .076, -.020, 0), (-.020, .073, .086, -.008, 0), (-.075, .075, .083), (-.125, .071, .077), (-.165, .076, .079), (-elbow + .052, .069, .073),
                (-elbow + .024, .078, .080), (-elbow - .004, .068, .070), (-elbow - .030, .076, .077), (-elbow - .062, .066, .068), (-elbow - .095, .070, .071), (-wrist + .06, .063, .065)]
        s.body(rows, WINE, chain(*ARM, soft=.05), sides=12, crease=60, dent=(.009, .055), fade=(.80, 1.10),
               shape=lambda a, t: 1 + .035 * cos(4 * a + 14 * t), paint=lambda p, c: mix(c, "#1d100e", min(.7, .5 * max(0, rough(p, .06, 4)) + .55 * smoothstep(-elbow - .05, -wrist, p[1]))))
        s.body([(-wrist + .118, .066, .068), (-wrist + .112, .084, .087), (-wrist + .030, .094, .098), (-wrist + .018, .092, .096)], [DEEP_WINE], "forearm.L", sides=16, crease=45,
               dent=(.005, .05), cap_color=LINING, dirt=1.6, lift=lambda a, t: .010 * cos(2 * a + 1) * (1 - t), paint=lambda p, c: mix(c, "#150c0b", .55 * smoothstep(-wrist + .07, -wrist + .02, p[1])))
        for i in range(3):
            bead(s, (.092 - .004 * abs(i - 1), -wrist + .068, -.034 + .034 * i), (.007, .012, .012), BRASS, "forearm.L", sides=6, rows=4)
        s.body([(-wrist + .040, .052, .054), (-wrist + .012, .053, .056), (-wrist - .002, .046, .048)], LINEN, "forearm.L", sides=12, crease=60, dent=(.004, .03), dirt=1.5,
               shape=lambda a, t: 1 + .08 * cos(6 * a), lift=lambda a, t: .016 * ragged(a / (2 * pi), 8, 2) * smoothstep(.6, 1, t))


def _legs(s):
    r = s.rig
    with s.side("LR"):
        x = r["thigh.L"].x
        s.limb([((x - .02, r["hips"].y - .02, 0), (.115, .130)), (along(r, LEG, .28), (.116, .126)), (along(r, LEG, .62), (.104, .114)), (along(r, LEG, .86), (.092, .100)), (along(r, LEG, .98), (.092, .098)),
                (along(r, LEG, 1.07), (.074, .080))], BREECHES, chain("hips", "thigh.L", "shin.L", soft=.05), sides=14, crease=60, dent=(.008, .07), fade=(.86, 1.05), dirt=1.3)
        knee = along(r, LEG, 1.09)
        s.ring(tuple(knee), (.072, .077), .007, DARK_LEATHER, "shin.L", height=.026, sides=14, tube=4)
        s.box((knee.x + .076, knee.y, knee.z + .020), (.010, .034, .030), IRON, "shin.L", bevel=.003)
        # Low square-toed shoes, stacked heels, an iron buckle over the tongue.
        x, z = r["foot.L"].x, r["foot.L"].z
        s.limb([((x, .062, z - .078), (.040, .034)), ((x, .066, z - .050), (.052, .046)), ((x, .078, z + .010), (.054, .056)), ((x, .064, z + .075), (.058, .040)), ((x, .052, z + .130), (.058, .028)),
                ((x, .046, z + .172), (.050, .020)), ((x, .042, z + .186), (.036, .012))], DARK_LEATHER, "foot.L", sides=12, square=2.6, front=(0, 1, 0), crease=60, dent=(.004, .05))
        s.plate([(x + (.064 if t > 0 else .056) * a, z + t) for a, t in ((-.75, -.085), (.75, -.085), (.9, -.02), (1, .08), (.95, .15), (.6, .196), (-.6, .196), (-.95, .15), (-1, .08), (-.9, -.02))],
                .018, SOLE, "foot.L", at=(0, .026, 0), rot=(90, 0, 0), bevel=.004)
        s.box((x, .014, z - .046), (.086, .028, .078), SOLE, "foot.L", bevel=.005)
        s.limb([((x, .098, z + .080), (.040, .006)), ((x, .128, z + .058), (.044, .008)), ((x, .168, z + .066), (.036, .005))], DARK_LEATHER, "foot.L", sides=6, crease=40)
        s.limb([((x + dx, y, z + dz), (.006, .018)) for dx, y, dz in ((.058, .070, .030), (.044, .112, .052), (0, .128, .066), (-.044, .112, .052), (-.058, .070, .030))],
               DARK_LEATHER, "foot.L", sides=6, front=(0, .5, 1))
        s.box((x, .131, z + .072), (.056, .046, .008), IRON, "foot.L", bevel=.003, rot=(-58, 0, 0))
        s.box((x, .134, z + .074), (.032, .026, .008), DARK_LEATHER, "foot.L", bevel=.002, rot=(-58, 0, 0))
    # Stockings that will not stay up: slack rolls at the left ankle, half way up the shin on the right.
    for side, slump in (("L", 1.66), ("R", 1.36)):
        rows = [(.98, .068), (1.14, .069), (slump - .08, .064)] + [(slump + (1.93 - slump) * i / 7, .062 - .014 * i / 7 + (.007 if i % 2 else -.002)) for i in range(8)]
        with s.side(side):
            s.limb([(along(r, LEG, t), w) for t, w in rows], STOCKING, chain(*LEG, soft=.055), sides=12, crease=80, edge=.2, dirt=.7,
                   shape=lambda a, t: 1 + .05 * smoothstep(.2, .5, t) * cos(a + 9 * t))


def _neckcloth(s):
    """Limp linen wound round a thick neck and knotted once."""
    n = s.rig["neck"].y
    s.body([(n - .030, .108, .104), (n + .000, .100, (.112, .092)), (n + .018, .094, (.106, .086)), (n + .034, .098, (.110, .088)), (n + .052, .086, (.094, .080))], LINEN, "neck", sides=18, crease=70,
           dent=(.007, .040), dirt=1.7, shape=lambda a, t: 1 + .03 * cos(3 * a + 9 * t), lift=lambda a, t: -.022 * t * max(0, cos(a)))
    s.ball((.012, n - .004, .118), (.030, .024, .020), LINEN, "neck", sides=8, rows=6, dent=(.005, .03), dirt=1.6)
    for x0, x1, drop, z in ((.004, -.030, .150, .128), (.020, .044, .115, .122)):
        s.sheet(lambda u, v: (x0 + (x1 - x0) * v + (u - .5) * (.026 + .050 * v), n - .012 - drop * v + .030 * ragged(u, 4, x1 * 40) * v,
                              z + .052 * smoothstep(0, .8, v) + .008 * cos(u * 9) * v), 5, 4, .007, LINEN, "chest", crease=70, dirt=1.7)


def _chain_of_office(s, trunk):
    """Heavy links over the collar, blackened in the hollows, and the crown's badge on his chest."""
    n = s.rig["neck"].y
    path = spline([(0, n + .004, -.168), (.105, n + .004, -.128), (.172, n + .004, -.020), (.158, n - .040, .112), (.112, n - .110, .196), (.055, n - .160, .240), (0, n - .184, .254)], 6)
    marks = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    count = 12
    for k in (-1, 1):
        for i in range(count):
            at = [float(np.interp(marks[-1] * (i + .5) / count, marks, path[:, j])) for j in range(3)]
            to = Vector([float(np.interp(marks[-1] * (i + 1.0) / count, marks, path[:, j])) for j in range(3)]) - Vector(at)
            out = Vector((at[0], .10 if at[2] < .1 else .04, at[2])).normalized()
            side = to.cross(out).normalized()
            lie = Matrix((side, to.normalized(), side.cross(to.normalized()))).transposed().to_4x4()
            with s.side("L" if k > 0 else "R"), s.at(at, matrix=lie):
                if i % 2:
                    s.plate([(-.017, -.010), (-.009, -.017), (.009, -.017), (.017, -.010), (.017, .010), (.009, .017), (-.009, .017), (-.017, .010)], .010, BRASS, trunk, bevel=0)
                else:
                    s.ring((0, 0, 0), (.010, .017), .0048, BRASS, trunk, rot=(90, 0, 0), sides=8, tube=3)
    with s.at((0, n - .232, .272), rot=(-14, 0, 3)):
        s.lathe([(.001, -.008), (.050, -.008), (.054, .0), (.049, .008), (.043, .005), (.001, .007)], BRASS, trunk, rot=(90, 0, 0), sides=16, crease=35, dent=(.002, .03))
        s.plate([(-.026, -.020), (.026, -.020), (.030, .018), (.015, .002), (0, .026), (-.015, .002), (-.030, .018)], .007, tint(BRASS, .62), trunk, at=(0, 0, .009), bevel=.0015)


def _head(s):
    r = s.rig
    face = len(s.parts)
    head(s, SKIN, brow="#6f685c", eyes="#39424a", wide=1.10, jaw=1.06, nose=1.25, lips="#93624f", age=1.0, stubble=.50, gaunt=0, frown=1.0, weather=1.35, eye_size=.92)
    _heavy(s, s.parts[face])
    with head_space(s):
        s.limb([((-.100, .020, -.005), (.018, .034)), ((-.074, -.040, .040), (.026, .034)), ((-.040, -.068, .074), (.030, .032)), ((0, -.076, .086), (.032, .032)), ((.040, -.068, .074), (.030, .032)),
                ((.074, -.040, .040), (.026, .034)), ((.100, .020, -.005), (.018, .034))], tint(SKIN, .86), "head", sides=8, crease=80, dirt=.8)      # second chin
        for k in (-1, 1):
            # Side whiskers: wiry tufts from the temple down over the jaw, broadest at the bottom.
            for i in range(6):
                for j in range(2 if i < 2 else 3):
                    y, z = .205 - .036 * i + .010 * j, .020 + (.024 + .003 * i) * j + .004 * i
                    x = .151 - .0035 * max(0, i - 2) - .055 * max(0, z - .035) ** .9 * (1 + .1 * i)
                    ln = .052 + .014 * ((i * 5 + j * 3) % 4) / 3
                    s.limb([(((x - .010) * k, y + .012, z - .008), (.006, .012)), (((x + .008) * k, y - ln * .45, z + .003), (.009, .017)), (((x + .012) * k, y - ln, z + .016 + .006 * j), (.002, .004))],
                           tint(HAIR, .74 + .13 * ((i * 3 + j * 5) % 4)), "head", sides=4, front=(0, 0, 1), crease=70, grain="y", ao=.7)
            # Iron spectacles, one arm bound with thread.
            s.ring((.052 * k, .150, .146), .033, .0036, IRON, "head", rot=(82, 9 * k, 0), sides=16, tube=4, ao=.3, dirt=.5)
            s.limb([((.084 * k, .152, .139), .0036), ((.146 * k, .158, .060), .0036), ((.152 * k, .156, -.020), .0036)], IRON, "head", sides=4, ao=.3, dirt=.5)
        s.limb([((-.020, .154, .152), .0036), ((0, .163, .160), .0042), ((.020, .154, .152), .0036)], IRON, "head", sides=4, ao=.3, dirt=.5)
        s.limb([((.108, .155, .108), .0065), ((.122, .156, .090), .0065)], LINEN, "head", sides=6)
        # Greasy grey hair round the back of a bald pate, hacked off at the nape.
        s.body([(.040, .120, (-.030, .142)), (.090, .147, (-.020, .172)), (.190, .154, (-.020, .178)), (.250, .140, (-.050, .166))], tint(HAIR, .55), "head", sides=16, crease=60)
        for i in range(24):
            a = pi * (.60 + .80 * ((i * 11) % 24) / 23)
            lay, low = i % 3, .034 * ((i * 7) % 5) / 4
            x, z = (.150 + .006 * lay) * sin(a), (.172 + .006 * lay) * cos(a)
            s.limb([((x * .90, .262 - .05 * lay, z * .90), (.012, .006)), ((x * 1.03, .175 - .04 * lay, z * 1.03), (.021, .011)), ((x * 1.02, .085 - .01 * lay, z * 1.03), (.017, .010)),
                    ((x * 1.05, .010 + low, z * 1.06), (.004, .003))],
                   tint(HAIR, .66 + .13 * ((i * 5) % 4)), "head", sides=4, front=(x, 0, z), crease=70, grain="y", ao=.7)
        for i in range(5):      # a few strands dragged across the top
            x = -.070 + .034 * i
            s.limb([((x, .322 - .1 * abs(x), .092 - .02 * (i % 2)), (.004, .002)), ((x * 1.05, .350 - .18 * abs(x), .0), (.009, .003)), ((x * 1.1, .318 - .1 * abs(x), -.114), (.006, .004))],
                   tint(HAIR, .8), "head", sides=4, front=(0, 1, 0), grain="z")
    _hat(s)


def _heavy(s, part):
    """Put flesh on the finished face: jowls hanging past the jaw, full cheeks, pouches under the eyes, a mouth turned down, broken veins."""
    q = (part["pos"] - np.array(s.rig["head"])) / HEAD
    a, y, z = abs(q[:, 0]), q[:, 1], q[:, 2]
    for at, size, move in (((.090, .020, .062), (.040, .032, .055), (.016, -.016, .010)), ((.084, .070, .100), (.040, .034, .040), (.010, -.006, .008)),
                           ((.052, .127, .120), (.024, .0085, .030), (0, -.003, .008)), ((0, -.040, .085), (.050, .024, .050), (0, -.010, .006)),
                           ((.033, .046, .130), (.012, .012, .040), (0, -.007, -.002))):
        k = np.exp(-((a - at[0]) / size[0]) ** 2 - ((y - at[1]) / size[1]) ** 2 - ((z - at[2]) / size[2]) ** 2)[:, None]
        q = q + k * np.stack([np.sign(q[:, 0]) * move[0], np.full(len(q), move[1]), np.full(len(q), move[2])], 1)
    part["pos"] = pos = q * HEAD + np.array(s.rig["head"])
    corners = part["corners"].reshape(-1, 3)
    flat = np.cross(pos[corners[:, 1]] - pos[corners[:, 0]], pos[corners[:, 2]] - pos[corners[:, 0]])
    smooth = np.zeros_like(pos)
    for j in range(3):
        np.add.at(smooth, corners[:, j], flat)
    smooth /= np.linalg.norm(smooth, axis=1, keepdims=True) + 1e-12
    part["normals"] = smooth[part["corners"]]
    web = [smoothstep(.82, .98, 1 - abs(rough(p, .018, 6))) * exp(-((abs(x) - .062) / .046) ** 2 - ((y - .108) / .034) ** 2) * (z > .05) for p, (x, y, z) in zip(pos, q)]
    part["cols"] = np.array([mix(tuple(c), "#6d1a1e", .60 * web[i]) for i, c in zip(part["corners"], part["cols"])], float)


def _hat(s):
    """Low, broad and sat on. On its own joint, so it can come off."""
    r = s.rig
    base = (0, .246, -.008)
    hat = r.add("hat", "head", head_point(s, base))
    brim = [(.004, .150, 0), (-.012, .215, .5), (-.010, .272, 1), (.000, .276, 1), (.008, .215, .5), (.018, .166, 0)]
    warp = lambda a: .034 * cos(2 * a) * -1 + .016 * cos(3 * a + 1.2) + .012 * rough((sin(a), cos(a), 0), .5)      # noqa: E731  sides curl up, front droops
    with head_space(s), s.at(base, rot=(0, 0, 5)):
        s.body([(y, x, x * 1.05) for y, x, _ in brim], FELT, hat, sides=32, crease=50, cap=(True, False), cap_color=DARK, dent=(.004, .06), dirt=1.3,
               lift=lambda a, t: brim[round(t * 5)][2] * warp(a), shape=lambda a, t: 1 - .10 * brim[round(t * 5)][2] * exp(-((a - 4.1) / .13) ** 2))
        s.body([(.010, .160, .172), (.055, .158, .170), (.080, .156, .167, .002, 0), (.105, .150, .160, .006, -.002), (.124, .136, .146, .008, -.004), (.131, .110, .118, .010, -.006),
                (.122, .076, .086, .012, -.006), (.117, .030, .040, .012, -.006), (.116, .004, .004, .012, -.006)], FELT, hat, sides=22, crease=70, dent=(.010, .080), dirt=1.3,
               shape=lambda a, t: 1 - .16 * smoothstep(.2, .7, t) * exp(-((a - .75) / .45) ** 2) - .08 * exp(-((a - 3.6) / .4) ** 2) * t)
        s.body([(.012, .173, .185), (.050, .171, .183)], DARK_LEATHER, hat, sides=20, crease=40, dirt=1.3)
        s.box((-.050, .034, .180), (.050, .050, .012), BRASS, hat, rot=(-3, -16, 6), bevel=.004)
        s.box((-.050, .034, .185), (.028, .026, .010), DARK_LEATHER, hat, rot=(-3, -16, 6), bevel=.002)
    # A chewed goose feather.
    pts = [head_point(s, p) for p in ((.158, .300, .050), (.196, .372, .000), (.216, .420, -.085), (.226, .425, -.180))]
    bones = r.dangle("plume", hat, pts, stiff=.80, drag=.4, limit=(-20, 40))
    vane, quill = M.fur("#8f8673"), spline([tuple(p) for p in pts], 7)
    s.limb([(tuple(p), .0045 * (1 - .75 * i / len(quill))) for i, p in enumerate(quill)], M.bone("#a99b7c"), chain(hat, *bones, soft=.04), sides=5)
    for i in range(2, len(quill) - 1):
        p, d = Vector(quill[i]), Vector(quill[i + 1] - quill[i - 1]).normalized()
        out = d.cross(Vector((1, .25, 0))).normalized()
        for k in (-1, 1):
            if (i * 5 + k * 2) % 7 == 0:
                continue        # moth
            w = (.030 if k > 0 else .022) * (1 - .4 * abs(i / len(quill) - .5)) * (.75 + .5 * ((i * 13 + k) % 5) / 4)
            s.limb([(tuple(p), (.0025, .008)), (tuple(p + out * k * w * .6 + d * .014), (.002, .010)), (tuple(p + out * k * w + d * .036 - Vector((0, .006, 0))), (.001, .002))],
                   tint(vane, .72 + .16 * ((i * 3 + k) % 4)), chain(hat, *bones, soft=.04), sides=3, front=tuple(d), grain="z", ao=.5)


def _belt(s):
    """Under the belly: a wide belt, the keys to other people's doors, and a cudgel for those who keep theirs shut."""
    h = s.rig["hips"].y
    s.ring((0, h - .060, .004), (.212, .190), .010, DARK_LEATHER, "hips", sides=20, tube=4, height=.050)
    s.box((.012, h - .060, .204), (.070, .062, .012), BRASS, "hips", bevel=.005)
    s.box((.012, h - .060, .210), (.042, .034, .010), DARK_LEATHER, "hips", bevel=.002)
    ringed = lambda p: ("skirt.F", "skirt.R", .35)      # noqa: E731
    with s.at((-.098, h - .125, .196), rot=(-6, -24, 0)):
        s.limb([((0, .070, -.012), (.012, .004)), ((0, .030, .002), (.012, .004))], DARK_LEATHER, ringed, sides=6)
        s.ring((0, 0, 0), .034, .0042, IRON, ringed, rot=(84, 0, 0), sides=14, tube=4)
        for i, (roll, ln) in enumerate(((-26, .105), (-8, .130), (10, .110), (27, .090))):
            with s.at((.034 * sin(radians(roll)) , -.034 * cos(radians(roll)), .006 * (i % 2)), rot=(0, 12 * (i - 1.5), roll)):
                s.ring((0, -.014, 0), (.013, .016), .0036, IRON if i % 2 else tint(BRASS, .8), ringed, rot=(90, 0, 0), sides=8, tube=4)
                s.limb([((0, -.028, 0), .0048), ((0, -ln, 0), .0042)], IRON if i % 2 else tint(BRASS, .8), ringed, sides=6)
                s.box((.013, -ln + .014, 0), (.024, .022, .006), IRON if i % 2 else tint(BRASS, .8), ringed, bevel=.0015)
    clubbed = lambda p: ("skirt.F", "skirt.L", .40)      # noqa: E731
    with s.at((.112, h - .070, .190), rot=(4, 30, -7)):
        s.limb([((-.004, .030, -.010), (.014, .004)), ((0, -.030, .014), (.016, .005)), ((0, -.060, .000), (.014, .004))], DARK_LEATHER, clubbed, sides=6)
        s.limb([((0, .085, .012), .015), ((0, .075, .012), .019), ((.002, -.040, .012), .016), ((-.003, -.130, .014), .020), ((.003, -.210, .012), .025), ((.0, -.262, .012), .027), ((0, -.280, .012), .018)],
               M.wood("#5b4128"), clubbed, sides=9, crease=50, dent=(.005, .035), grain="y")
        s.limb([((0, .070, .012), .021), ((.002, -.010, .012), .0195)], tint(DARK_LEATHER, .8), clubbed, sides=8, dent=(.002, .015))
        for y in (-.200, -.250):
            s.ring((0, y, .012), .027, .0035, IRON, clubbed, height=.014, sides=10, tube=4)


def _satchel(s, trunk):
    """A heavy bag of other people's money on a strap over his left shoulder. A second heap of coins lies inside and rises when the bag is full."""
    r = s.rig
    h, n = r["hips"].y, r["neck"].y
    # Strap: down across the belly to the right hip and back up behind him.
    path = [Vector((.136, n + .032, -.010)), Vector((.142, n - .026, .125))]
    path += [_skin(h, h + .430 - .400 * t, 34 - 118 * t, out) for t, out in ((.10, .052), (.28, .020), (.46, .024), (.64, .060), (.82, .058), (1.0, .064))]
    path += [_skin(h, h + .040 + .400 * t, 264 - 108 * t, .044 + .026 * t ** 3) for t in (.10, .32, .55, .78, 1.0)]
    path += [Vector((.146, n - .006, -.142)), Vector((.136, n + .032, -.010))]
    out = lambda i: path[i] - Vector((0, path[i].y, 0)) if 1 < i < len(path) - 2 else Vector((.2, 1, .5 * (i == 1) - .5 * (i == len(path) - 2)))      # noqa: E731
    s.limb([(tuple(p), (.027, .006)) for p in path], LEATHER, trunk, sides=6, square=3, crease=40, cap=(False, False), front=out, edge=.3, dirt=1.3)
    with s.at(tuple(path[4] + out(4).normalized() * .008), rot=(4, 2, 38)):
        s.box((0, 0, 0), (.058, .070, .010), IRON, trunk, bevel=.004)
        s.box((0, 0, .005), (.036, .044, .010), LEATHER, trunk, bevel=.002)

    x, y, z = -.386, h - .085, .030
    bag = r.dangle("satchel", "hips", [(x + .055, h + .055, z), (x, y - .10, z)], stiff=.42, drag=.35, limit=(-40, 40))[0]
    loot = r.add("loot", bag, (x, y, z))
    with s.at((x, y, z), rot=(0, -90, 0), scale=1.16):          # +Z faces out from his side
        s.body([(-.128, .070, .030), (-.118, .112, .056), (-.095, .126, .068), (-.065, .131, .076), (-.030, .129, .077), (.005, .124, .072), (.040, .117, .065), (.075, .112, .059), (.104, .116, .062)],
               LEATHER, bag, sides=18, square=3.0, crease=60, fade=(.74, 1.08), dent=(.010, .060), dirt=1.3)
        s.ring((0, .102, 0), (.110, .056), .009, DARK_LEATHER, bag, sides=18, tube=5, height=.022, dent=(.003, .04))
        s.body([(.080, .100, .048), (.108, .086, .042), (.122, .050, .026), (.128, .01, .01)], tint(COIN, .55), bag, sides=12, square=2.6, crease=40)
        for i in range(10):
            cx, cz = -.082 + .0180 * i, .026 * sin(i * 2.4)
            coin(s, (cx, .124 - .55 * abs(cx) ** 1.4 - .25 * abs(cz), cz), bag, size=.024, rot=((i * 47) % 80 - 40 + (50 if i % 3 == 0 else 0), (i * 61) % 180, 0),
                 color=tint(COIN, .72 + .14 * (i % 4)), dirt=.7)
        # Rolled writs, buckled straps with iron ends, the crown's stamp, a padlock hanging open.
        for i, (cx, lean, ln) in enumerate(((-.090, -14, .20), (-.068, -4, .17))):
            s.limb([((cx, .02, -.012 - .016 * i), .015), ((cx - ln * sin(radians(-lean)), .02 + ln, -.020 - .016 * i), .014)], tint(PAPER, 1 - .15 * i), bag, sides=7, crease=50, cap_color=tint(PAPER, .4))
        for k in (-1, 1):
            s.limb([((.066 * k, .114, .040), (.015, .005)), ((.067 * k, .106, .076), (.015, .005)), ((.070 * k, .030, .082), (.015, .005)), ((.072 * k, -.040, .090), (.014, .005)), ((.074 * k, -.098, .084), (.010, .004))],
                   tint(DARK_LEATHER, .75), bag, sides=6, square=3, dirt=.6)
            s.box((.070 * k, .006, .090), (.036, .034, .008), IRON, bag, bevel=.003)
            s.box((.070 * k, .006, .094), (.020, .020, .008), DARK_LEATHER, bag, bevel=.002)
            s.limb([((.118 * k, .100, 0), (.020, .006)), ((.130 * k, .020, 0), (.020, .006)), ((.130 * k, -.080, 0), (.020, .006))], DARK_LEATHER, bag, sides=6, front=(1, 0, 0))
            for y2 in (.085, .030, -.060):
                bead(s, (.134 * k, y2, 0), (.006, .008, .008), IRON, bag, sides=5, rows=3)
        s.lathe([(.001, -.006), (.030, -.006), (.031, .003), (.026, .006), (.023, .002), (.001, .003)], tint(BRASS, .85), bag, center=(0, -.030, .086), rot=(90, 0, 0), sides=14, crease=30)
        s.box((0, .058, .082), (.034, .040, .018), IRON, bag, bevel=.004)
        s.tube([(-.011, .074, .082), (-.011, .098, .080), (.011, .098, .080), (.011, .084, .082)], .0036, IRON, bag, per=3, sides=5)
        # The hidden heap.
        s.body([(-.040, .092, .040), (.030, .090, .042), (.058, .060, .030), (.070, .012, .010)], tint(COIN, .6), loot, sides=10, crease=40, ao=.15)
        for i, (cx, cy, cz, p, q) in enumerate(((-.060, .044, .016, 55, 0), (-.008, .068, .010, 25, 30), (.036, .060, -.006, 70, -30), (.066, .036, .012, 45, 40), (.010, .050, .034, 85, 10))):
            coin(s, (cx, cy, cz), loot, size=.025, rot=(p, q, 0), color=tint(COIN, .8 + .12 * (i % 3)), ao=.15, dirt=.6)


def _ledger(s):
    """Held by its lower edge with the cover against his ribs: warped boards, a cord round the lot, papers falling out of it."""
    with s.held("L"), s.at((-.062, .104, 0)):
        s.box((0, 0, .004), (.052, .282, .212), tint(PAPER, .80), "hand.L", bevel=.004, dirt=1.3)
        for x, tilt in ((-.034, -3), (.034, 2)):
            s.box((x, 0, 0), (.011, .306, .238), BOOK, "hand.L", bevel=.004, rot=(0, tilt, 0), cuts=1, dent=(.005, .07), dirt=1.2)
        s.box((0, 0, -.116), (.074, .306, .016), tint(BOOK, .7), "hand.L", bevel=.006)
        for y in (-.136, .136):
            for z in (.103, -.100):
                s.box((0, y, z), (.086, .036, .036), IRON, "hand.L", bevel=.004, dent=(.003, .03))
        for i, (x, y, z, a, c) in enumerate(((-.018, .040, .030, 9, 1.0), (-.006, -.030, .040, -13, .82), (.008, .060, .022, 17, 1.05), (.018, -.010, .034, -6, .9), (.002, .030, .050, 28, .74))):
            s.box((x, y, z), (.0045, .270 - .03 * (i % 3), .200), tint(PAPER, c), "hand.L", bevel=0, rot=(a, 3 * (i - 2), 0), dirt=1.2)
        s.ring((0, .045, 0), (.044, .126), .0035, LINEN, "hand.L", rot=(3, 0, 0), sides=12, tube=4)
        s.lathe([(.001, -.003), (.018, -.003), (.016, .004), (.001, .005)], M.leather("#6a1f1c"), "hand.L", center=(-.044, .02, .03), rot=(0, 0, 90), sides=9)      # wax seal
        s.limb([((-.044, .012, .030), (.009, .001)), ((-.046, -.050, .036), (.009, .001))], M.cloth("#6a1f1c"), "hand.L", sides=4, front=(1, 0, 0))


# -------------------------------------------------------------------------- clips
def _clips(rig):
    h = rig["hips"].y
    tucked = lambda q, point=(.392, h + .157, .165): hold(rig, q, "L", point, aim=(-.04, 1, .12), edge=(-.10, -.10, 1), elbow=(.9, -.1, -1))     # noqa: E731
    ready = dict(hips=(0, -.012, .0), hips_r=(-5, 0, 0), spine=(-3, 0, 0), chest=(-3, 0, 0), head=(6, 0, 0), foot_L=(.035, 0, .03), foot_R=(.035, 0, -.01), splay_L=26, splay_R=28)
    on_bag = dict(aim=(.45, .10, .9), edge=(.1, -.9, .2), elbow=(1, .1, -.7))
    rig.stance = ready = hold(rig, tucked(ready), "R", (-.368, h + .110, .125), **on_bag)

    # Idle: shifts his weight, weighs the takings with a slow hand, looks the street up and down over his spectacles.
    breath = idle(rig, seconds=3.6, look=0, sway=.6, breath=1.3)

    def fuss(t):
        q = breath.pose(t)
        rock = .6 * pulse(t, .02, .14, .20, .32) * sin(2 * pi * (t - .02) / .30)
        pat = pulse(t, .36, .42, .56, .62) * abs(sin(2 * pi * (t - .36) / .13))
        look = 30 * pulse(t, .62, .70, .76, .84) - 26 * pulse(t, .30, .38, .58, .66)
        q["hips"] = (q["hips"][0], q["hips"][1] + .014 * max(0, rock), q["hips"][2] + .012 * rock)
        q["toe_L"] = q["toe_R"] = 11 * max(0, rock)
        q["head"] = (6 + 9 * pulse(t, .30, .38, .58, .66), look, -.16 * look)
        q = tucked(q)
        return hold(rig, q, "R", (-.368, h + .110 + .050 * pat, .125 + .02 * pat), **on_bag)

    def gait(tilt, roll, tip, **kw):
        """A heavy man's jog: the weight rolls from foot to foot."""
        jog = run(rig, dict(hips_r=(0, 0, 0), spine=(-2, 0, 0), chest=(-2, 0, 0), head=(4, 0, 0), foot_L=(.015, 0, 0), foot_R=(.015, 0, 0)), stride=2.4, stance_part=.31, swing_L=0, **kw)

        def pose(t):
            q = jog.pose(t)
            side = sin(2 * pi * t)
            q["hips_r"] = (q["hips_r"][0] + tilt, q["hips_r"][1], q["hips_r"][2] + roll * side)
            q["chest"] = (q["chest"][0] + tilt * .5, q["chest"][1], q["chest"][2] - roll * .8 * side + tip)
            q["head"] = (q["head"][0] - tilt * 1.2, q["head"][1], q["head"][2] - tip * .7)
            q["splay_L"] = q["splay_R"] = 14
            q["skirt.R"] = (0, 0, 7)                # keep the coat tail behind the bag
            return q
        return Clip(jog.seconds, pose, True, travel=2.4)
    jog = gait(-1, 5, 0, seconds=.44, bob=.050, lean=5, lift=.24, twist=9, arms=.34, swing_R=1.0, carry_L=ready["arm_L"], carry_R=(.36, -.52, .22))
    keep = lambda q: {**q, "elbow_L": (.9, -.1, -1), "aim_L": (-.04, 1, .12), "edge_L": (-.1, -.1, 1)}     # noqa: E731
    haul = gait(-19, 4, -9, seconds=.44, bob=.060, lean=1, lift=.17, twist=5, arms=.05, swing_R=.2, carry_L=ready["arm_L"], carry_R=(.40, -.62, .24))

    def laden(t):
        q = keep(haul.pose(t))
        q["head"] = (q["head"][0] - 4, q["head"][1] - 6, q["head"][2])
        q["elbow_R"], q["aim_R"], q["edge_R"] = (1, -.1, -.6), (.55, -.2, .8), (.7, .1, -.4)
        return q

    def overfull(p, t):
        """The heap stands above the rim and the topmost coins hop at every step."""
        p.move("loot", (0, .098, 0))
        for i in range(3):
            hop = abs(sin(2 * pi * (t + .17 * i)))
            place(p, f"coin.{i}", p.world_pos("satchel", (-.075 + .02 * i, .035 + .045 * hop, -.07 + .07 * i)), turn(120 * hop, 70 * i, 0).to_quaternion())

    clips = {"idle": Clip(3.6, fuss), "walk": Clip(.44, lambda t: keep(jog.pose(t)), True, travel=2.4), "return": after(rig, Clip(.44, laden, True, travel=2.4), overfull),
             "collect": _collect(rig, ready), "rest": _rest(rig, ready), "hurt": hurt(rig, power=1.25), "dead": _topple(rig, ready, tucked)}
    clips["attack"] = _one_shot(rig, clips["collect"], ready)
    return {name: jiggle(rig, clip, "belly", gain=.55, limit=.036) for name, clip in clips.items()}


def _collect(rig, ready):
    """Ledger out, hand out; takes the money, swings it over the bag and lets it rain in."""
    h = rig["hips"].y
    lean = dict(hips=(0, -.02, .02), hips_r=(3, 6, 0), spine=(4, 2, 0), chest=(4, 4, 0), head=(6, 10, 3), foot_L=(.035, 0, .05), foot_R=(.035, 0, -.03))
    show = lambda q, y=0.0: hold(rig, q, "L", (.245, h + .262 + y, .420), aim=(1, .10, -.10), edge=(-.25, .06, 1), elbow=(.8, -.6, -.4))     # noqa: E731
    ask = hold(rig, show(lean), "R", (-.160, h + .300, .475), aim=(-.6, .5, .5), edge=(.2, .2, 1), elbow=(1, -.5, -.3))
    snatch = hold(rig, show({**lean, "hips_r": (0, 0, 0), "head": (6, -4, 0)}, .02), "R", (-.225, h + .380, .345), aim=(.2, .7, .6), edge=(.1, .3, 1), elbow=(1, -.3, -.4))
    over = {**lean, "hips": (-.015, -.02, 0), "hips_r": (-2, -8, 2), "chest": (0, -10, 3), "head": (17, -34, -3)}
    drop = hold(rig, show(over, .01), "R", (-.366, h + .300, .080), aim=(.55, .1, .8), edge=(0, -1, .1), elbow=(1, .3, -.3))
    shake = hold(rig, show(over, .0), "R", (-.366, h + .340, .080), aim=(.55, .1, .8), edge=(0, -1, .1), elbow=(1, .3, -.3))
    clip = keys(1.0, [(0, ask, "stop"), (.12, ask), (.26, snatch), (.42, shake, "stop"), (.50, drop, "hit"), (.60, shake), (.70, drop, "stop"), (.80, shake), (1.0, ask, "stop")],
                base=ready, loop=True)

    def money(p, t):
        fist_at = p.world_pos("hand.R", rig.grip("R") - rig["hand.R"])
        for i in range(COINS):
            leave = .44 + .055 * i
            fall = t - leave
            if .10 < t <= leave:
                spread = Vector((.022 * cos(i * 2.2), .040, .022 * sin(i * 2.2)))
                place(p, f"coin.{i}", fist_at + spread * (1 if t < .40 else -.6), turn(60 * i, 40 * i, 0).to_quaternion())
            elif 0 < fall < .24:
                start = Vector((-.366, h + .270, .080))
                spread = Vector((.030 * cos(i * 2.2), 0, .040 * sin(i * 2.2)))
                place(p, f"coin.{i}", start + spread * (fall / .2) + Vector((0, -4.6 * fall ** 2 - .10 * fall, 0)), turn(900 * fall + 50 * i, 70 * i, 0).to_quaternion())
    return after(rig, clip, money)


def _one_shot(rig, clip, ready):
    """The collecting gesture as a single action that starts and ends at ease."""
    still = solve(rig, ready)

    def pose(t):
        p = clip.pose(min(.999, t))
        k = smoothstep(0, .18, t) * (1 - smoothstep(.80, 1, t))
        for j in rig.names:
            if not j.startswith("coin"):
                p.local[j] = still.local[j].slerp(p.local[j], k)
                p.shift[j] = still.shift[j].lerp(p.shift[j], k)
        return p
    return Clip(.95, pose, False, impact=.50)


def _rest(rig, ready):
    """Blown: sagging at the knees, hat pushed back, ledger dangling, mopping his brow with the pocket handkerchief."""
    def pose(t):
        puff = sin(2 * pi * t * 2)
        q = dict(ready, hips=(.012, -.062 + .008 * puff, .02), hips_r=(-3, 6, 2), spine=(-3 - 3 * puff, 0, 0), chest=(-2 - 4 * puff, 0, 3), head=(-9 + 4 * puff, 6 * cos(2 * pi * t), 8),
                 foot_L=(.08, 0, .06), foot_R=(.08, 0, -.02), shrug_L=5 * puff - 2, shrug_R=6 * puff + 4)
        q = hold(rig, q, "L", (.420, rig["hips"].y - .030 + .012 * puff, .060), aim=(-.02, .10, 1), edge=(.12, -1, .06), elbow=(.9, .1, -1))
        wipe = cos(2 * pi * t)
        brow = solve(rig, q).world_pos("head", (-.078 - .042 * wipe, .190 + .004 * wipe, .168 - .045 * max(0, wipe)))
        return hold(rig, q, "R", brow, aim=(.80, .55, .25), edge=(.15, .75, -.35), elbow=(1, -.8, .1))

    def dab(p, t):
        fist_at = p.world_pos("hand.R", rig.grip("R") - rig["hand.R"])
        facing = p.world_rot("head")
        place(p, "hanky", fist_at + facing @ Vector((.030, .006, -.020)), facing @ turn(0, 14, 80 + 12 * cos(2 * pi * t)).to_quaternion())
        p.rotate("hat", pitch=-20)
        p.move("hat", (0, .026, -.030))
    return after(rig, Clip(1.6, pose), dab)


def _topple(rig, ready, tucked):
    """His legs go from under him and he comes down flat on his back like a felled ox. The hat rolls off and the money goes everywhere."""
    leg_len = rig.leg_len
    slip = dict(hips=(0, -.05, .03), hips_r=(-12, 0, 0), spine=(-10, 0, 0), chest=(-10, 0, 0), head=(10, 0, 0), arm_L=(.62, -.10, .50), arm_R=(.62, -.05, .45), aim_L=(.2, .9, .3), edge_L=(1, 0, .4),
                foot_L=(.05, .10, .22), foot_R=(.05, 0, .02), toe_L=-24)
    lie = dict(root=(0, .190, -leg_len * .62), root_r=(-86, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-2, 0, 0), chest=(0, 0, 0), head=(16, 20, 0), free=1.0,
               foot_L=(.10, .03, -.04), foot_R=(.12, .02, -.05), toe_L=16, toe_R=22, splay_L=38, splay_R=42, **{"skirt.F": (10, 0, 0), "skirt.L": (0, 0, 20), "skirt.R": (0, 0, -20)})
    lie = hold(rig, lie, "R", (-.52, .10, -.84), aim=(-.3, .1, -.9), edge=(-.9, -.2, -.2), elbow=(.6, -.2, -.6))
    lie = hold(rig, lie, "L", (.50, .11, -.96), aim=(.75, .1, -.55), edge=(.55, 0, .75), elbow=(.6, -.2, -.6))
    thud = {**lie, "foot_L": (.10, .24, .22), "foot_R": (.12, .16, .16), "toe_L": -6, "toe_R": 4, "root": (0, .215, -leg_len * .62), "skirt.F": (0, 0, 0)}
    fall = keys(1.3, [(0, {}), (.18, slip), (.44, thud, "hit"), (.54, {**thud, "foot_L": (.10, .20, .18), "root": (0, .235, -leg_len * .62)}),
                      (.64, {**thud, "foot_L": (.10, .14, .12), "foot_R": (.12, .10, .10)}), (.80, lie, "hit"), (.88, {**lie, "root": (0, .205, -leg_len * .62)}), (1, lie, "stop")], base=ready)
    bag = Vector((-.35, rig["hips"].y, .03))

    def scatter(p, t):
        k = min(1.0, max(0.0, (t - .14) / .50))
        if k > 0:
            start, end = p.world_pos("hat"), Vector((-.50, .046, -1.48))
            hop = start.lerp(end, smoothstep(0, 1, k)) if k < 1 else end
            hop.y = max(end.y, start.y * (1 - k) + end.y * k + .34 * sin(pi * k)) if k < 1 else end.y
            tumble = turn(-250 * (1 - k) * min(1, k * 4), -140 * k, 5 * k).to_quaternion()
            place(p, "hat", hop, p.world_rot("head").slerp(tumble, min(1, k * 3)))
        for i in range(COINS):
            u = (t - .20 - .03 * i) / .36
            if u <= 0:
                continue
            a = -2.5 + .62 * i
            end = Vector((-.42 + .30 * sin(a), .012, -.30 + .42 * cos(a)))
            at = bag.lerp(end, min(1, u))
            at.y = end.y if u >= 1 else bag.y * (1 - u) + (.50 + .1 * (i % 3)) * sin(pi * u) + end.y
            place(p, f"coin.{i}", at, turn(0 if u >= 1 else 720 * u, 40 * i, 0).to_quaternion())
    return after(rig, fall, scatter)
