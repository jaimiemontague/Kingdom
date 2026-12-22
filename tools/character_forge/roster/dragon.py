"""Dragon: the great fire boss. Deep red scales, gold belly plates, bone spines and horns, ember-orange wings."""
from math import cos, pi, radians, sin
from random import Random

import numpy as np
from mathutils import Vector

from kit import Sculpt, mix, rgb, smoothstep, tint
from rig import Clip, wave
from roster._dragon import (AT, BASE, FINGERS, EYE, EYE_YAW, FLARE, HALF, JAW_REST, KNUCKLE, OPEN, SPUR, STATIONS, TAIL, DragonRig, bend, blend, clip, fan,
                            lookup, on_back, solve, spur_dir, station, surface, wings)

BACK, RED, FLANK = "#521019", "#b5231f", "#dd4a2c"
GOLD, GOLD_DARK = "#ecb047", "#b07a2e"
BONE, HORN_ROOT, CLAW = "#f7e2ac", "#6a4630", "#f0d79c"
WEB_DEEP, WEB, WEB_PALE = "#c04a22", "#ee8632", "#f7b04e"
MOUTH, TONGUE, EMBER, DARK = "#7a1a1c", "#c4453a", "#ffb43a", "#170c0c"
COAL, IRIS = "#ff9a1a", "#ffe04a"
PAW = mix(RED, BACK, .55)
HEAD = 1.12


# ----------------------------------------------------------------------- helpers
def loft(s, rings, colors, pick, bone, sides=16, back=90, **kw):
    """Tube coloured AROUND as well as along. ring = (centre, up, (half width, above, below)); pick(i, angle) -> colour.

    back: the first end is coloured like this angle."""
    verts, faces, fc = [], [], []
    for c, up, (w, above, below) in rings:
        for k in range(sides):
            a = 2 * pi * k / sides
            verts.append(Vector(c) + Vector((sin(a) * w, 0, 0)) + Vector(up) * (cos(a) * (above if cos(a) >= 0 else below)))
    for i in range(len(rings) - 1):
        for k in range(sides):
            j = (k + 1) % sides
            faces.append((i * sides + k, i * sides + j, (i + 1) * sides + j, (i + 1) * sides + k))
            a = 360 * (k + .5) / sides
            fc.append(pick(i, min(a, 360 - a)))
    faces += [tuple(range(sides)), tuple(range((len(rings) - 1) * sides, len(rings) * sides))]
    s.solid(verts, faces, colors, bone, face_colors=fc + [pick(0, back), pick(len(rings) - 2, 90)], **{"crease": 60, **kw})


def spike(s, base, tip, r, color, bone, sides=5, up=(0, 1, 0), **kw):
    """Tooth, claw or thorn. r: radius or (across, along up)."""
    base, tip = Vector(base), Vector(tip)
    d = (tip - base).normalized()
    u = Vector(up) - d * Vector(up).dot(d)
    u = u.normalized() if u.length > 1e-3 else d.orthogonal().normalized()
    x = u.cross(d)
    rx, ru = (r, r) if isinstance(r, (int, float)) else r
    v = [base + x * (sin(2 * pi * k / sides) * rx) + u * (cos(2 * pi * k / sides) * ru) for k in range(sides)] + [tip]
    s.solid(v, [(k, (k + 1) % sides, sides) for k in range(sides)] + [tuple(range(sides))], color, bone, **{"crease": 40, **kw})


def scale(s, pos, normal, lie, size, color, bone, lift=.35):
    """One raised keeled scale; six triangles. lie: which way its point lies."""
    n = Vector(normal).normalized()
    d = Vector(lie) - n * Vector(lie).dot(n)
    d.normalize()
    x = n.cross(d)
    w, ln = size if isinstance(size, tuple) else (size, size * 1.35)
    p = Vector(pos)
    h = w * lift
    v = [p - d * ln * .5 - n * h * .5, p + x * w * .5 - n * h * .1, p + d * ln * .62 + n * h * .55, p - x * w * .5 - n * h * .1, p + d * ln * .05 + n * h]
    s.solid(v, [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (0, 3, 2, 1)], color, bone, crease=18, edge=.7, ao=.8)


def paint(s, count, factor):
    """Recolour the last ``count`` stored parts corner by corner: smooth gradients that flat faces cannot give.

    factor(position on the LEFT side) -> brightness or (r, g, b) multiplier."""
    for part in s.parts[-count:]:
        k = [np.broadcast_to(factor((abs(p[0]), p[1], p[2])), 3) for p in part["pos"]]
        part["cols"] = part["cols"] * np.array(k)[part["corners"]]


def on_limb(points, q, angle):
    """Point, outward normal and downward direction on a limb given as [(pos, (side, front)), ...]. angle 0 = front, 90 = outside."""
    i = min(int(q), len(points) - 2)
    a, b = points[i], points[i + 1]
    along = (b[0] - a[0]).normalized()
    front = (Vector((0, 0, 1)) - along * along.z).normalized()
    out = front.cross(along)
    rx, rz = (a[1][j] + (b[1][j] - a[1][j]) * (q - i) for j in (0, 1))
    n = radians(angle)
    return (a[0].lerp(b[0], q - i) + out * (sin(n) * rx) + front * (cos(n) * rz), out * (sin(n) / rx) + front * (cos(n) / rz), along)


def metres_per_station(u):
    return (station(min(len(STATIONS) - 1, u + .05))[0] - station(u - .05)[0]).length / .1


# ------------------------------------------------------------------------- pieces
def trunk(s, rng):
    """Tail, body and neck in one skin, with belly plates, scale rows and the crest of spines."""
    last = len(STATIONS) - 1
    rings, pts, skins = [], [], []
    for i in range(3 * last + 1):
        c, _, up, size = station(i / 3)
        rings.append((c, up, size))
        for a in range(0, 360, 20):
            pts.append(surface(i / 3, a)[0])
            skins.append(on_back(i / 3))
    hide = [BACK, mix(BACK, RED, .55), RED, FLANK, GOLD_DARK]
    loft(s, rings, hide, lambda i, a: int(a > 30) + int(a > 52) + int(a > 100) + int(a > 136), lookup(pts, skins), sides=18)

    # Belly plates: each one laps over the next towards the tail.
    first, stop, n = AT["tail.4"], AT["head"] - .25, 30
    for k in range(n):
        belly_plate(s, first + (stop - first) * k / n, first + (stop - first) * (k + 1) / n, mix(GOLD, BONE, .04 + .22 * (k % 2)))

    # Rows of scales, small on the tail and throat, big across the shoulders.
    u, row = .9, 0
    while u < last - .35:
        size = station(u)[3]
        wide = min(.135, .050 + .24 * size[0])
        for a in ((21, 57, 93, 122) if row % 2 else (39, 75, 108)):
            if size[0] < .09 and a in (21, 93, 122):
                continue
            tone = [BACK, mix(BACK, RED, .4), RED, mix(RED, FLANK, .7)][min(3, a // 32)]
            for k in (-1, 1):
                p, normal = surface(u, a * k, lift=-.002)
                scale(s, p, normal, -station(u)[1], (wide, wide * 1.3), tint(tone, rng.uniform(.86, 1.30)), lambda q, skin=on_back(u): skin)
        u += wide * .74 / metres_per_station(u)
        row += 1

    # Spines from the skull to the tail, tallest over the shoulders.
    u = last - .30
    while u > .75:
        _, along, up, size = station(u)
        h = .055 + .52 * size[1] * (.72 if u > AT["neck.1"] else 1) + .03 * smoothstep(3, 1, u)
        p = surface(u, 0, lift=-.02)[0]
        s.limb([(p + along * h * .30, (.016 + .10 * h, .20 * h)), (p + up * h * .50 - along * h * .12, (.010 + .055 * h, .22 * h)),
                (p + up * h - along * h * .62, (.002, .004))],
               [mix(HORN_ROOT, RED, .35), BONE], lambda q, skin=on_back(u): skin, sides=5, front=tuple(along), crease=30, ao=.6)
        u -= max(.085, h * .80) / metres_per_station(u)

    # Spade: flat to the sky so it reads from above.
    c, along, up, _ = station(.05)
    back, bone = -along, "tail.7"
    s.limb([(c + along * .10, (.034, .034)), (c + back * .01, (.085, .042)), (c + back * .07, (.215, .036)), (c + back * .19, (.150, .030)),
            (c + back * .33, (.070, .022)), (c + back * .49, (.002, .004))],
           [BACK, BACK, mix(BACK, RED, .45), mix(BACK, RED, .7), BONE], bone, sides=6, front=tuple(up), crease=20)
    for k in (-1, 1):
        spike(s, c + back * .08 + Vector((.16 * k, 0, 0)), c - back * .09 + Vector((.33 * k, .01, 0)), (.045, .024), BONE, bone, up=tuple(up))
    spike(s, c + back * .02 + up * .02, c + back * .24 + up * .15, (.020, .050), BONE, bone, up=tuple(up))


def belly_plate(s, u0, u1, color):
    """Curved plate across the belly between two stations, its rear edge lifted over the next one."""
    w = station((u0 + u1) / 2)[3][0]
    wide = 58 if w > .2 else 62
    pts, skins = [], []

    def plate(a, b):
        u = u1 + (u0 - u1) * b * 1.12
        pts.append(surface(u, 180 + (a - .5) * 2 * wide * (1 - .10 * b), lift=.010 + (.020 + .035 * w) * b)[0])
        skins.append(on_back(u))
        return pts[-1]
    s.sheet(plate, 6, 1, .016, [color, tint(GOLD, .8)], lookup(pts, skins), colors=lambda a, b: int(abs(a - .5) > .42), crease=35, ao=.7)


# Skull rings, back to snout: z, y, half width, above, below.
SKULL = [(-.13, .000, .115, .115, .100), (-.05, .020, .165, .135, .100), (.06, .030, .190, .140, .088), (.15, .028, .176, .122, .076),
         (.24, .018, .138, .096, .064), (.36, .008, .118, .086, .056), (.47, .004, .116, .088, .052), (.545, -.004, .100, .074, .046),
         (.595, -.012, .066, .046, .034), (.615, -.018, .030, .016, .016)]
MANDIBLE = [(-.075, .000, .110, .040, .050), (.03, -.005, .150, .022, .062), (.14, -.012, .138, .018, .058), (.27, -.014, .104, .016, .046),
            (.40, -.010, .088, .018, .040), (.48, -.004, .066, .020, .034), (.515, .004, .030, .014, .016)]


def brow_height(z):
    """Top of the skull at ``z``."""
    return float(np.interp(z, [r[0] for r in SKULL], [r[1] + r[3] for r in SKULL]))


def skull(s, rng):
    """Horned, frilled head with a hinged jaw. Local space: skull joint at the origin, snout towards +Z."""
    r = s.rig
    with s.at(r["head"], scale=HEAD):
        loft(s, [((0, y, z), (0, 1, 0), (w, a, b)) for z, y, w, a, b in SKULL], [RED, BACK, FLANK, MOUTH],
             lambda i, a: 3 if a > 128 else 2 if a > 80 else int(a <= 34), "head", sides=14, back=0, crease=34)
        s.ball((0, -.045, .035), (.105, .050, .075), EMBER, "head", sides=10, rows=6, glow=1, ao=0)
        for k in (-1, 1):
            # Lip ridge, brow, muzzle.
            s.tube([(.166 * k, -.040, .02), (.150 * k, -.044, .16), (.112 * k, -.046, .33), (.102 * k, -.040, .47), (.050 * k, -.030, .580)],
                   [.020, .022, .019, .021, .014], mix(BACK, RED, .45), "head", per=2, sides=5, crease=50)
            s.tube([(.050 * k, .098, .315), (.116 * k, .126, .225), (.170 * k, .136, .110), (.180 * k, .142, -.01), (.200 * k, .185, -.155)],
                   [.012, .038, .046, .038, .004], BACK, "head", per=3, sides=6, crease=45)
            # Nostril: a raised ridge over a slanting slit.
            s.tube([(.050 * k, .070, .390), (.068 * k, .080, .475), (.062 * k, .058, .550), (.040 * k, .030, .590)], [.010, .026, .025, .008], mix(BACK, RED, .6),
                   "head", per=2, sides=6)
            s.ball((.090 * k, .046, .520), (.010, .013, .030), DARK, "head", rot=(-28, 14 * k, 0), sides=6, rows=4, ao=0)
            # Eye: amber coals sunk under the brow, with a slit pupil.
            with s.at((EYE.x / HEAD * k, EYE.y / HEAD, EYE.z / HEAD), rot=(0, EYE_YAW * k, 0)):
                s.ball((0, 0, 0), (.034, .034, .050), COAL, "head", sides=10, rows=6, glow=1, ao=0)
                s.ball((.012 * k, .000, .012), (.027, .025, .036), IRIS, "head", sides=8, rows=6, glow=1, ao=0)
                s.ball((.0275 * k, .000, .033), (.0060, .023, .008), DARK, "head", rot=(0, 34 * k, 0), sides=6, rows=4, ao=0)
                s.body([(-.004, .053, .068), (.027, .048, .060), (.050, .030, .037), (.059, .004, .006)], mix(BACK, RED, .35),
                       "lid.L" if k > 0 else "lid.R", sides=10, ao=.3)
            s.tube([(.158 * k, .052, .205), (.186 * k, .038, .120), (.186 * k, .056, .030)], [.010, .016, .010], BACK, "head", per=2, sides=5)
            # Armoured cheeks.
            for z, a, w in ((-.085, 62, .075), (-.080, 98, .080), (-.010, 78, .080), (-.005, 112, .080), (.225, 66, .052), (.290, 74, .050),
                            (.355, 66, .046), (.225, 100, .055), (.300, 102, .048)):
                i = int(np.searchsorted([r[0] for r in SKULL], z)) - 1
                lo, hi = SKULL[i], SKULL[i + 1]
                y, w0, up, low = (lo[j] + (hi[j] - lo[j]) * (z - lo[0]) / (hi[0] - lo[0]) for j in (1, 2, 3, 4))
                n = radians(a)
                tall = up if a < 90 else low
                scale(s, (sin(n) * w0 * k, y + cos(n) * tall, z), (sin(n) / w0 * k, cos(n) / tall, 0), (0, .15, -1), w,
                      tint(mix(RED, FLANK if a > 90 else BACK, .35), rng.uniform(.95, 1.3)), "head", lift=.28)
            # Horns: two great ones swept back, two short ones under them, thorns on the cheeks.
            s.tube([(.086 * k, .108, .000), (.165 * k, .190, -.095), (.262 * k, .240, -.225), (.325 * k, .335, -.350), (.305 * k, .490, -.430)],
                   [.062, .054, .042, .026, .002], [mix(HORN_ROOT, BONE, min(1, .20 + .13 * j)) for j in range(12)],
                   "head", per=3, sides=8, shape=lambda a, t: 1 + .07 * cos(t * 40), crease=30)
            s.tube([(.146 * k, .060, -.040), (.215 * k, .085, -.150), (.262 * k, .150, -.270)], [.036, .026, .002], [mix(HORN_ROOT, BONE, .4), BONE], "head",
                   per=2, sides=6)
            for y, z, ln in ((-.030, .040, .11), (-.060, -.030, .10)):
                spike(s, (.150 * k, y, z), ((.150 + ln * .75) * k, y - .035, z - ln), (.026, .024), BONE, "head")
            # Upper teeth, two of them fangs.
            for i, ln in enumerate((.036, .044, .050, .082, .046, .050, .070)):
                px, z = (.146 - .066 * smoothstep(0, 1, i / 6 * 1.15)) * k, .150 + .0625 * i
                spike(s, (px, -.036, z), (px * .97, -.050 - ln, z + .006), .0155 if ln < .06 else .021, BONE, "head", sides=4, ao=.3)
            frill(s, k)
        # Nose horn and the small spikes running up to the crest.
        spike(s, (0, .058, .470), (0, .185, .455), (.024, .040), BONE, "head", up=(0, 0, 1))
        for z, h in ((.355, .055), (.255, .065), (.14, .075), (.02, .095), (-.075, .115)):
            y = brow_height(z)
            spike(s, (0, y - .012, z + .02), (0, y + h, z - h * .75), (.018, .036), BONE if z < .1 else mix(HORN_ROOT, BONE, .5), "head", up=(0, 0, 1))
        for i in range(7):
            for k in (-1, 1):
                z = .30 - .055 * i
                scale(s, (.052 * k, brow_height(z) - .012, z), (.4 * k, 1, 0), (0, 0, -1), .062, tint(mix(BACK, RED, .3), rng.uniform(.9, 1.4)), "head")

    # The jaw is sculpted hanging open, so its inside is lit like a real mouth.
    with s.at(r["jaw"], rot=(JAW_REST, 0, 0), scale=HEAD):
        loft(s, [((0, y, z), (0, 1, 0), (w, a, b)) for z, y, w, a, b in MANDIBLE], [MOUTH, RED, GOLD],
             lambda i, a: int(a > 62) + int(a > 122), "jaw", sides=14, crease=40)
        s.limb([((0, .012, .02), (.055, .020)), ((0, .028, .16), (.058, .018)), ((0, .024, .28), (.045, .014)), ((0, .040, .38), (.010, .005))],
               TONGUE, "jaw", sides=7, front=(0, 1, 0), ao=.4)
        for k in (-1, 1):
            for i, ln in enumerate((.036, .042, .048, .050, .076, .052)):
                px, z = (.124 - .074 * (i / 5) ** 1.4) * k, .135 + .069 * i
                spike(s, (px, .000, z), (px * 1.04, .012 + ln, z + .005), .0145 if ln < .06 else .019, BONE, "jaw", sides=4, ao=.3)
            spike(s, (.128 * k, -.030, -.010), (.205 * k, -.060, -.130), .028, BONE, "jaw")
        for z, h in ((.44, .10), (.33, .075), (.22, .06)):
            spike(s, (0, -.040, z), (0, -.045 - h, z - h * .7), (.016, .028), BONE, "jaw", up=(0, 0, 1))


def frill(s, k):
    """Four bony rays with webbing behind the cheek, on their own hinge so they can flare."""
    bone = "frill.L" if k > 0 else "frill.R"
    root = [Vector((.118 * k, .070 - .042 * i, -.015)) for i in range(4)]
    tips = [root[i] + Vector((a * k, b, c)) * 1.1
            for i, (a, b, c) in enumerate(((.10, .125, -.215), (.170, .055, -.265), (.185, -.035, -.255), (.145, -.120, -.190)))]
    for a, b in zip(root, tips):
        s.limb([(a, .017), (a.lerp(b, .5) + Vector((.012 * k, .006, 0)), .012), (b, .002)], mix(BACK, RED, .5), bone, sides=5)

    def web(u, v):
        i = min(2, int(u * 3))
        f = u * 3 - i
        return root[i].lerp(root[i + 1], f).lerp(tips[i].lerp(tips[i + 1], f), (.93 - .20 * sin(pi * f)) * v)
    s.sheet(web, 9, 2, .007, [WEB_DEEP, WEB], bone, colors=lambda u, v: int(v > .5), ao=.5)


def claws(s, at, bone, *, reach=.20, wide=.115, floor=.135, spur=True):
    """A heavy paw: palm, thick knuckled toes and hooked claws. at: ankle joint; the ground is ``floor`` below it."""
    with s.at(at):
        s.limb([((0, -floor + .070, -.085), (wide * .66, .050)), ((0, -floor + .080, -.020), (wide * .98, .072)),
                ((0, -floor + .066, .070), (wide * 1.05, .062)), ((0, -floor + .050, .120), (wide * .80, .040))],
               PAW, bone, sides=10, front=(0, 1, 0))
        for turned in (-30, 0, 30):
            with s.at((wide * .62 * turned / 30, -floor, .015), rot=(0, turned, 0)):
                s.limb([((0, .060, reach * .10), .046), ((0, .072, reach * .50), .052), ((0, .056, reach * .80), .046), ((0, .040, reach * 1.06), .034)],
                       [PAW, mix(PAW, RED, .4), mix(PAW, RED, .7)], bone, sides=7, front=(0, 1, 0))
                s.limb([((0, .052, reach * .94), (.028, .032)), ((0, .066, reach * 1.32), (.021, .026)), ((0, .008, reach * 1.74), .002)],
                       [mix(HORN_ROOT, CLAW, .55), CLAW], bone, sides=5, front=(0, 1, 0), ao=.5)
                scale(s, (0, .118, reach * .50), (0, 1, .1), (0, 0, 1), .062, tint(BACK, 1.5), bone)
                scale(s, (0, .122, reach * .16), (0, 1, .1), (0, 0, 1), .070, tint(BACK, 1.2), bone)
        if spur:
            spike(s, (0, -floor + .070, -.075), (0, -floor + .022, -.190), .026, CLAW, bone)


def legs(s, rng):
    r = s.rig
    deep, sock = mix(RED, BACK, .35), mix(PAW, RED, .35)
    with s.side("LR"):
        # Front leg: shoulder muscle, elbow with a thorn, plated forearm.
        a, f, w = r["arm.L"], r["fore.L"], r["paw.L"]
        front = [(a + Vector((-.10, .24, -.04)), (.080, .120)), (a + Vector((-.02, .11, -.02)), (.140, .210)), (a.lerp(f, .28), (.152, .200)),
                 (a.lerp(f, .62), (.124, .156)), (a.lerp(f, .94), (.098, .114)), (f.lerp(w, .16), (.100, .118)), (f.lerp(w, .40), (.092, .102)),
                 (f.lerp(w, .72), (.074, .078)), (w, (.076, .074))]
        s.limb(front, [deep, RED, RED, RED, RED, RED, sock, PAW], bend(r, ("arm.L", "fore.L", "paw.L")), sides=12)
        spike(s, f + Vector((.02, .02, -.06)), f + Vector((.05, .07, -.28)), .038, BONE, "fore.L")
        # Hind leg: a great haunch, a knee, a long hock.
        t, k, h, o = r["thigh.L"], r["shin.L"], r["hock.L"], r["foot.L"]
        hind = [(t + Vector((-.10, .23, -.05)), (.090, .140)), (t + Vector((-.01, .11, -.03)), (.155, .245)), (t.lerp(k, .35), (.170, .245)),
                (t.lerp(k, .70), (.140, .190)), (k + Vector((0, 0, .02)), (.110, .128)), (k.lerp(h, .22), (.104, .126)), (k.lerp(h, .52), (.086, .102)),
                (k.lerp(h, .88), (.062, .068)), (h + Vector((0, 0, -.01)), (.062, .066)), (h.lerp(o, .5), (.062, .064)), (o, (.072, .064))]
        s.limb(hind, [deep, RED, RED, RED, RED, RED, RED, sock, PAW, PAW], bend(r, ("thigh.L", "shin.L", "hock.L", "foot.L")), sides=12)
        spike(s, k + Vector((.01, .03, .07)), k + Vector((.03, .12, .24)), .040, BONE, "shin.L")
        spike(s, h + Vector((0, .01, -.03)), h + Vector((.01, .06, -.20)), .032, BONE, "hock.L")
        claws(s, w, "paw.L")
        claws(s, o, "foot.L", reach=.21, wide=.120, floor=.105, spur=False)
        # Scales over the muscles, in overlapping rows that point down the leg: dark on top, bright below.
        for path, bone in ((front, "arm.L"), (hind, "thigh.L")):
            for i in range(8):
                q = .22 + .47 * i
                n = 5 - (i % 2) - (i > 5)
                for j in range(n):
                    p, normal, along = on_limb(path, q, 90 + (j - (n - 1) / 2) * (150 / n))
                    scale(s, p, normal + Vector((0, .1, 0)), along, .118 if i < 6 else .095, tint(mix(BACK, RED, min(1, .15 + .22 * i)), rng.uniform(.88, 1.28)), bone)
        # Gold guards down the front of the lower legs.
        for path, first, stop, n, bones in ((front, 5.1, 7.8, 6, ["fore.L"] * 6), (hind, 5.2, 9.6, 8, ["shin.L"] * 5 + ["hock.L"] * 3)):
            for i in range(n):
                p, normal, along = on_limb(path, first + (stop - first) * i / (n - 1), 14)
                scale(s, p, normal, along, (.135 - .006 * i, .125), tint(GOLD, .92 + .10 * (i % 2)), bones[i], lift=.24)


def wing(s):
    """Left wing, sculpted wide open: arm, four jointed fingers, an elbow spur and the webbing between them."""
    r = s.rig
    rest = fan(OPEN["lead"], OPEN["trail"], OPEN["fan"])
    a, e, w = r["wing.L"], r["ulna.L"], r["finger0.L"]
    up, dusk = Vector((0, 1, 0)), mix(BACK, RED, .45)
    s.limb([(a + Vector((-.10, -.05, .02)), (.09, .10)), (a.lerp(e, .12), (.088, .098)), (a.lerp(e, .45), (.074, .082)), (a.lerp(e, .85), (.052, .056)),
            (e, (.056, .058)), (e.lerp(w, .15), (.060, .064)), (e.lerp(w, .50), (.048, .052)), (e.lerp(w, .90), (.036, .038)), (w, .042)],
           [dusk, RED, RED, RED, RED, RED, RED, dusk], bend(r, ("wing.L", "ulna.L", "finger0.L"), .05), sides=9)
    s.ball(w, (.050, .044, .050), dusk, "ulna.L", sides=8, rows=6)
    # Thumb claw at the wrist, thorn at the elbow, scales along the arm.
    s.limb([(w + Vector((0, .01, .03)), .028), (w + Vector((.03, .05, .13)), .020), (w + Vector((.09, .02, .22)), .002)], [mix(HORN_ROOT, BONE, .5), BONE], "ulna.L",
           sides=6)
    spike(s, e + Vector((-.01, .02, .02)), e + Vector((-.06, .13, .09)), .026, BONE, "ulna.L")
    for i in range(5):
        q = .12 + .19 * i
        scale(s, a.lerp(e, q) + up * (.090 - .032 * q), up, e - a, .088, tint(mix(BACK, RED, .25), 1 + .2 * (i % 2)), "wing.L")
        scale(s, e.lerp(w, q) + up * (.062 - .020 * q), up, w - e, .070, tint(mix(BACK, RED, .25), 1 + .2 * (i % 2)), "ulna.L")

    def finger(i, v):
        """Point on finger i (4 is the elbow spur) at fraction v of its length; fingers bow a little."""
        if i == 4:
            return e + spur_dir(rest[3][0]) * SPUR * v
        d, back = rest[i]
        return w + d * FINGERS[i] * v + back * (.055 * FINGERS[i] * (sin(pi * v) - .2 * v))
    for i in range(4):
        steps = [v / 40 for v in range(41)]
        bone = lookup([finger(i, v) for v in steps], [(f"finger{i}.L", f"tip{i}.L", smoothstep(KNUCKLE - .05, KNUCKLE + .05, v)) for v in steps])
        s.limb([(finger(i, v), t * (1.15 if i == 0 else 1)) for v, t in ((0, .034), (.16, .026), (.34, .022), (KNUCKLE, .026), (.62, .018), (.80, .014), (1, .003))],
               [dusk, dusk, dusk, dusk, mix(BACK, RED, .7), BONE], bone, sides=6)
    s.limb([(finger(4, v), t) for v, t in ((0, .030), (.5, .020), (1, .002))], [dusk, BONE], "spur.L", sides=6)

    # The inmost panel of webbing is sewn to the dragon's side.
    flank = [a + Vector((-.04, -.02, -.02)), Vector((.31, 1.13, -.16)), Vector((.29, 1.05, -.62))]

    def side(v):
        return flank[0].lerp(flank[1], v * 2) if v < .5 else flank[1].lerp(flank[2], v * 2 - 1)
    for i in range(5):
        webbing(s, i, lambda v, i=i: finger(i, v), (lambda v, i=i: finger(i + 1, v)) if i < 4 else side)

    # The small sail in front of the elbow.
    pts, skins = [], []

    def sail(u, v):
        bone = a.lerp(e, u * 2) if u < .5 else e.lerp(w, u * 2 - 1)
        pts.append(bone.lerp(a.lerp(w, u) + Vector((0, 0, .035 + .02 * sin(pi * u))), v))
        skins.append(("wing.L", "ulna.L", smoothstep(.3, .7, u)))
        return pts[-1]
    s.sheet(sail, 8, 2, .010, [WEB_DEEP, WEB], lookup(pts, skins), colors=lambda u, v: int(v > .5), ao=.35)


def webbing(s, i, left, right):
    """Panel i, stretched between two edges with a scalloped hem. Every point knows its two bones, so it folds like a fan."""
    pts, skins, glow = [], [], []

    def panel(u, v):
        f = v * .985 * (1 - (.20 if i < 3 else .24) * sin(pi * u) ** .8 * v)
        pts.append(left(f).lerp(right(f), u) - Vector((0, .075 * sin(pi * u) * sin(pi * min(1, .25 + v * .7)), 0)))
        skins.append(web_skin(i, u, f))
        glow.append(web_tone(u, v))
        return pts[-1]
    s.sheet(panel, 5 if i < 3 else 6, 6 if i < 3 else 5, .010, WEB, lookup(pts, skins), crease=50, ao=.35, edge=.4)
    paint(s, 2, lookup(pts, glow))


def web_tone(u, v):
    """Webbing is deep ember by the bones and thins to pale gold at the edge, as if lit from behind."""
    t = min(1.0, max(0.0, .10 + .95 * v * (.70 + .30 * sin(pi * u)) - .10 * (1 - sin(pi * u))))
    c = np.array(mix(WEB_DEEP, WEB, t * 1.7) if t < .59 else mix(WEB, WEB_PALE, (t - .59) / .41))
    return c / np.array(rgb(WEB))


def web_skin(panel, u, v):
    part = "finger" if v <= KNUCKLE else "tip"
    if panel < 3:
        return f"{part}{panel}.L", f"{part}{panel + 1}.L", u
    if v < .02:                                         # along the arm itself
        return ("ulna.L", "ulna.L", 0.0) if panel == 3 else ("wing.L", "wing.L", 0.0)
    if panel == 3:
        return f"{part}3.L", "spur.L", u
    return "spur.L", "chest" if v < .75 else "spine", u


def fire(s):
    """Tongues of flame, kept inside the ribs until the dragon breathes."""
    size = [(.060, .36), (.085, .46), (.110, .54), (.105, .54), (.100, .54), (.145, .62), (.140, .60), (.165, .66), (.155, .64), (.200, .70)]
    for i, (r, ln) in enumerate(size):
        with s.at(s.rig[f"fire.{i}"]):
            s.limb([((0, 0, 0), .25 * r), ((.10 * r, 0, .15 * ln), .78 * r), ((0, .08 * r, .36 * ln), r), ((-.20 * r, .10 * r, .60 * ln), .70 * r),
                    ((-.05 * r, .30 * r, .82 * ln), .30 * r), ((.25 * r, .55 * r, ln), .02 * r)], (1, 1, 1), f"fire.{i}", sides=7,
                   shape=lambda a, t: 1 + .24 * cos(3 * a + 5 * t), glow=1, ao=0, edge=0)
        paint(s, 1, burn(i * .20, s.rig[f"fire.{i}"].z, ln))


def burn(start, z, length):
    """Flame colour along a tongue: white hot, gold, orange, red. start: how far down that road its root is."""
    hot = [np.array(rgb(c)) for c in ("#fff7c0", "#ffd23c", "#ff8f1c", "#ea3c0a")]

    def color(p):
        t = min(2.999, start + 1.8 * (p[2] - z) / length)
        return hot[int(t)] + (hot[int(t) + 1] - hot[int(t)]) * (t - int(t))
    return color


def build():
    rig = DragonRig()
    s = Sculpt(rig)
    rng = Random(12)
    trunk(s, rng)
    skull(s, rng)
    legs(s, rng)
    with s.side("LR"):
        wing(s)
    fire(s)
    return dict(sculpt=s, height=2.0, stride=STRIDE, clips={
        "idle": Clip(3.5, lambda t: solve(rig, idle(t)), True),
        "walk": Clip(.98, lambda t: solve(rig, walk(t)), True, travel=STRIDE),
        "attack": clip(rig, .95, breath(), READY, impact=.55),
        "attack2": clip(rig, .95, swipe(), READY, impact=.52),
        "hurt": clip(rig, .50, recoil(), READY),
        "dead": clip(rig, 1.5, collapse(), READY),
    })


# --------------------------------------------------------------------------- poses
STRIDE, STANCE = 2.2, .54
READY = {**BASE, "tail_y": (3, 6, 9, 11, 11, 8, 2, -8), "tail_p": (0, 0, 0, 0, 0, 0, 0, 4), "head": (8, 0, 0), "jaw": 4, "lid": -20}


def add(a, *more):
    return tuple(sum(v) for v in zip(a, *more))


def bump(t, start, end):
    """0..1..0 over part of a loop."""
    return sin(pi * min(1, max(0, (t - start) / (end - start)))) ** 2


def idle(t):
    """Slow bellows of breath, a wary look round, the wings shrugged and settled, a flick of the tail tip."""
    q = dict(READY)
    b = wave(t)
    look = wave(t, 1, .08) + .35 * wave(t, 2, .2)
    q["body"] = (.018 * wave(t, 1, .3), -.010 + .014 * b, .008 * wave(t, 1, .1))
    q["chest_r"] = (-1.8 * b, 0, 1.0 * wave(t, 1, .3))
    q["neck_p"] = (1.5 * b, 2.0 * b, -1.0 * b, -2.0 * wave(t, 1, -.08), -2.0 * wave(t, 1, -.12))
    q["neck_y"] = [k * look for k in (2, 4, 6, 6, 5)]
    q["head"] = add(READY["head"], (3 * wave(t, 1, -.15) + 2 * wave(t, 2, .1), 34 * wave(t, 1, .05) + 9 * wave(t, 2, .17), 5 * wave(t, 1, .2)))
    q["jaw"] = READY["jaw"] + 3 * b + 13 * bump(t, .52, .78)
    q["frill"] = 7 * bump(t, .50, .80)
    q["lid"] = READY["lid"] + 118 * (bump(t, .235, .295) + bump(t, .855, .915)) - 12 * bump(t, .5, .8)
    flick = bump(t, .30, .44) - .7 * bump(t, .38, .52)
    q["tail_y"] = add(READY["tail_y"], [2.6 * wave(t, 1, -.075 * i) * (.5 + .18 * i) for i in range(TAIL)],
                      (0, 0, 0, 0, 2 * flick, 8 * flick, 18 * flick, 26 * flick))
    q["tail_p"] = add(READY["tail_p"], [.7 * wave(t, 1, -.075 * (i + 2)) for i in range(TAIL)], [abs(flick) * k for k in (0, 0, 0, 0, 0, 2, 5, 8)])
    for s, k in (("L", 1), ("R", -1)):
        w = blend(HALF, FLARE, .05 + .04 * b + .24 * bump(t, .60, .92))
        w["fan"] += 4 * wave(t, 1, .1 * k)
        q.update(wings(w, s))
    return q


def step(t, reach, lift, toe_off, toe_on):
    """(up, forward), toe pitch for one paw. t = 0 is touchdown."""
    t %= 1.0
    if t < STANCE:
        u = t / STANCE
        return 0.0, reach * (1 - 2 * u), toe_off * smoothstep(.66, 1, u)
    u = (t - STANCE) / (1 - STANCE)
    return (lift * sin(pi * u ** .85) ** 1.2, -reach + 2 * reach * smoothstep(0, 1, u),
            toe_off * (1 - smoothstep(0, .55, u)) + toe_on * sin(pi * min(1, max(0, (u - .35) / .65))))


def walk(t):
    """A stalking prowl: four heavy beats, shoulders rolling, the neck reaching low and swinging against the tail."""
    q = dict(READY)
    reach = STRIDE * STANCE / 2
    for leg, s, phase, lift, off, on, ahead in (("hind", "L", 0, .17, 46, -8, .02), ("front", "L", -.24, .20, 28, 30, .04),
                                                ("hind", "R", -.5, .17, 46, -8, .02), ("front", "R", -.74, .20, 28, 30, .04)):
        y, z, toe = step(t + phase, reach, lift, off, on)
        q[f"{leg}_{s}"] = (-.05 if leg == "front" else -.03, y, z + ahead)
        q[f"{leg}_toe_{s}"] = toe
    beat, sway = wave(t, 2, .08), wave(t, 1, -.10)
    q["body"] = (.030 * wave(t, 1, .12), -.105 + .020 * beat, 0)
    q["body_r"] = (1.0 + 1.4 * wave(t, 2, .2), 5 * wave(t, 1, .25), 3.0 * wave(t, 1, .02))
    q["spine_r"] = (0, -3 * wave(t, 1, .25), 0)
    q["chest_r"] = (1.5 * wave(t, 2, .45), -9 * wave(t, 1, .02), -4.5 * wave(t, 1, .1))
    q["neck_p"] = (16 + 1.5 * beat, 12, 2 - 2 * beat, -10, -14)
    q["neck_y"] = [k * sway for k in (5, 4, 1, -3, -4)]
    q["head"] = (12 + 2.5 * wave(t, 2, -.1), 5 * sway, 3 * sway)
    q["jaw"] = 9 + 2 * wave(t, 2, .3)
    q["tail_y"] = [(3.0 + 1.1 * i) * wave(t, 1, .42 - .085 * i) for i in range(TAIL)]
    q["tail_p"] = add((2, 1, 0, 0, 0, 0, 1, 4), [1.2 * wave(t, 2, -.1 * i) for i in range(TAIL)])
    for s, k in (("L", 1), ("R", -1)):
        w = blend(HALF, FLARE, .04 + .05 * wave(t, 2, -.12) + .05 * k * wave(t, 1, .1))
        w["fan"] = 48 + 4 * wave(t, 2, -.2)
        q.update(wings(w, s))
    return q


def breath():
    """Rear back with the wings flung open, then lunge low with the jaws wide and pour out fire."""
    wind = dict(body=(0, -.02, -.17), body_r=(-17, 0, 0), spine_r=(-7, 0, 0), chest_r=(-8, 0, 0), neck_p=(-14, -14, -8, 18, 26), head=(-2, 0, 0), jaw=16, lid=-30,
                frill=18, tail_p=(10, 7, 4, 1, 0, 0, 3, 8), tail_y=(1, 2, 3, 4, 4, 2, 0, -4), front_L=(.00, .42, .06), front_R=(.02, .30, -.02),
                front_toe_L=34, front_toe_R=28,
                **wings(FLARE, hum=(.62, .78, -.10), lead=(.70, .72, -.02)))
    pour = dict(body=(0, -.12, .20), body_r=(8, 0, 0), spine_r=(3, 0, 0), chest_r=(6, 0, 0), neck_p=(26, 20, 4, -18, -24), head=(13, -5, 0), jaw=46, frill=30, lid=-10,
                tail_p=(-3, -2, 0, 2, 4, 6, 8, 10), tail_y=(-1, -2, -3, -3, -2, 0, 3, 6), front_L=(.09, 0, .16), front_R=(.09, 0, .10), fire=.9,
                **wings(FLARE, hum=(.80, .48, -.36), ulna=(.80, .52, .30), lead=(.93, .36, -.06), trail=(.10, -.45, -.9)))
    sweep = dict(pour, head=(15, 7, 0), neck_y=(0, 2, 3, 2, 2), jaw=43, fire=1.5)
    ebb = dict(pour, head=(12, 0, 0), jaw=34, fire=2.0, body=(0, -.10, .17))
    shut = dict(ebb, fire=2.4, jaw=22, body=(0, -.06, .10), neck_p=(16, 13, 3, -11, -14), body_r=(4, 0, 0))
    return [(0, {}), (.30, wind, "stop"), (.40, dict(wind, jaw=26, head=(-8, 0, 0), body=(0, -.01, -.19))),
            (.50, dict(pour, fire=.05, jaw=42, body=(0, -.09, .15))), (.58, pour), (.70, sweep), (.80, ebb), (.87, shut), (1, dict(fire=3), "stop")]


def swipe():
    """Weight onto the left paw, the right one hooked high, then a raking claw across the front."""
    wind = dict(body=(.07, .02, -.10), body_r=(-8, -10, 5), spine_r=(-4, -6, 2), chest_r=(-8, -12, 8), neck_p=(-8, -8, -4, 8, 12), neck_y=(4, 6, 6, 5, 4),
                head=(10, 14, -8), jaw=26, frill=22, front_R=(.52, 1.22, .22), front_toe_R=-50, lid=-20, front_L=(.05, 0, .04), tail_y=(-6, -9, -11, -12, -10, -7, -4, 0),
                **wings(FLARE, "R", hum=(.52, .84, -.10)), **wings(blend(HALF, FLARE, .8), "L"))
    rake = dict(body=(-.03, -.10, .17), body_r=(7, 16, -5), spine_r=(3, 8, -2), chest_r=(6, 14, -8), neck_p=(6, 6, 2, -5, -8), neck_y=(-5, -7, -7, -4, -3),
                head=(20, -8, 10), jaw=36, frill=28, front_R=(.00, .74, .95), front_toe_R=-14, lid=-10, front_L=(.10, 0, .10), tail_y=(9, 13, 16, 17, 16, 12, 6, -6),
                **wings(blend(HALF, FLARE, .75), "R"), **wings(FLARE, "L", hum=(.62, .74, -.22)))
    through = dict(rake, front_R=(-.52, .16, .62), front_toe_R=24, neck_p=(12, 10, 3, -8, -11), chest_r=(8, 18, -9), body_r=(8, 18, -5),
                   tail_y=(11, 16, 20, 22, 20, 15, 8, -4))
    return [(0, {}), (.34, wind, "stop"), (.52, rake, "hit"), (.66, through, "stop"), (.86, dict(front_R=(0, .06, .05), jaw=12)), (1, {}, "stop")]


def recoil():
    """Head whipped up and aside in a roar, wings jerked open."""
    hit = dict(body=(.03, -.05, -.13), body_r=(-6, 5, 4), chest_r=(-6, 5, 3), neck_p=(-14, -10, -4, 6, 6), neck_y=(6, 9, 9, 6, 4), head=(-24, 30, -14), jaw=42, lid=45,
               frill=30, front_L=(.02, .05, -.03), tail_y=(-4, -6, -6, -4, 0, 6, 12, 16), tail_p=(3, 4, 3, 1, 0, 0, 2, 6), **wings(blend(HALF, FLARE, .72)))
    return [(0, {}), (.30, hit, "stop"), (.52, dict(hit, head=(-18, 22, -10), jaw=34)), (1, {}, "stop")]


def collapse():
    """A last roar at the sky, the legs give way, and the whole beast crashes down with neck and wings flung out."""
    roar = dict(body=(0, -.03, -.10), body_r=(-9, 0, 3), chest_r=(-8, 0, 3), neck_p=(-14, -12, -6, 4, 6), neck_y=(-3, -4, -3, 0, 0), head=(-42, -10, 8), jaw=46, lid=-25,
                frill=30, **wings(FLARE, hum=(.62, .78, -.12)))
    sag = dict(body=(.05, -.30, .02), body_r=(5, 0, -8), chest_r=(6, 0, -5), neck_p=(4, 2, 0, 2, 6), neck_y=(4, 4, 2, 0, -4), head=(4, 10, -20), jaw=30,
               frill=16, sprawl=.55, front_L=(.20, 0, .22), front_R=(.10, 0, .06), hind_L=(.16, 0, -.10), hind_R=(.16, 0, .06), lay=.20, lid=40,
               **wings(blend(HALF, FLARE, .9)))
    down = dict(body=(.06, -.535, .06), body_r=(1, 0, -13), chest_r=(2, 0, -4), head=(4, -34, -22), jaw=13, frill=4, sprawl=1, lay=1, level=1, lid=104,
                front_L=(.34, 0, .60), front_R=(.58, 0, .12), hind_L=(.26, 0, -.52), hind_R=(.36, 0, -.62), hind_toe_L=40, hind_toe_R=45,
                **wings(dict(hum=(.80, .38, -.46), ulna=(.76, -.58, .30), lead=(.95, -.22, -.20), trail=(-.12, -.16, -1), fan=84, cup=3), "L"),
                **wings(dict(hum=(.74, .44, -.50), ulna=(.72, -.64, .28), lead=(.74, -.32, -.58), trail=(-.40, -.14, -.90), fan=54, cup=3), "R"))
    thud = dict(down, body=(.06, -.50, .06), body_r=(1, 0, -10), head=(-2, -34, -14), jaw=22)
    return [(0, {}), (.20, roar, "stop"), (.30, dict(roar, head=(-36, -4, 6))), (.50, sag), (.66, down, "hit"), (.74, thud), (.84, down, "stop"),
            (1, down, "stop")]
