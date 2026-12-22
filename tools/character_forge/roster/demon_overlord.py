"""Demon Overlord: an ancient thing that crawled out of a furnace. Hide of cracked slag with the fire still showing at the chest, one
great horn and one broken, rotted wings, iron hammered on in slabs, and a chipped iron greatsword that never cooled."""
from math import cos, pi, radians, sin

import numpy as np
from mathutils import Vector

from body import ARM, LEG, along, head_space
from kit import M, mix, ragged, rough, smoothstep, spline, tint
from rig import Clip, _add, chain, keys, skirt, wave
from roster._demon import (EXTRA, FINGERS, HAND, HEAD, POINT, Overlord, Slag, Web, bump, fire, links, membrane, skin_tube, slab, soot, spike,
                           staged,
                           wing_line, wing_point, wrapped)

HIDE, HIDE_DARK, SINEW = M.hide("#9e3728"), M.hide("#682d23"), M.skin("#7d291c")
ROCK, ROCK_TIP = M.hide("#3a2b28"), M.hide("#a0958b")
IRON, IRON_DARK, STRAP = M.metal("#5e5650"), M.metal("#3b3430"), M.leather("#2b1c15")
HORN, HORN_MID, HORN_TIP = M.bone("#3b2e26"), M.bone("#7c6549"), M.bone("#bba681")
CLAW, CLAW_TIP, TOOTH, GUM = M.bone("#3a2e26"), M.bone("#978362"), M.bone("#b49d69"), M.bone("#553619")
WEB, WEB_THIN, SCORCH = M.leather("#5a201d"), M.leather("#a5523a"), M.leather("#1c1211")
CLOTH, BURNT = M.cloth("#54385c"), M.cloth("#1b1512")
SINGED = M.fur("#241a17")
BLACK = "#0d0808"
STRIDE = 2.1            # metres per walk loop
HIT = 13 / 23           # both blows land exactly on a baked frame


def build():
    rig = Overlord()
    s = Slag(rig, dirt=.8)
    torso = flesh(s)
    head(s)
    legs(s)
    armour(s, torso)
    chains(s, torso)
    wings(s)
    tail(s)
    with s.held("R"):
        greatsword(s)
    return dict(sculpt=s, height=rig.height, stride=STRIDE, clips=clips(rig))


# ------------------------------------------------------------------------- body
def flesh(s):
    spine = chain("hips", "spine", "chest", soft=.08)
    fine = np.array(spline([(.97, .165, .135, .135, 0), (1.06, .215, .165, .175, 0), (1.16, .222, .165, .175, 0), (1.28, .222, .165, .170, -.005), (1.40, .270, .190, .195, -.01),
                             (1.52, .345, .220, .230, -.02), (1.64, .390, .228, .260, -.02), (1.74, .375, .200, .280, -.03), (1.82, .285, .150, .250, -.02), (1.89, .165, .115, .180, .02),
                             (1.94, .115, .09, .12, .06)], 6))
    ys = np.concatenate([np.arange(.97, 1.36, .045), np.arange(1.36, 1.84, .034), np.linspace(1.84, 1.94, 4)])       # closest together where the fire is
    rings = [(y, *(np.interp(y, fine[:, 0], fine[:, k]) for k in (1, 2, 3, 4))) for y in ys]

    def torso(a, i):
        y, rx, front, back, z = rings[i]
        a -= .38 * sin(a)
        x, c = sin(a), cos(a)
        r = (abs(x) ** 2.3 + abs(c) ** 2.3) ** (-1 / 2.3)
        t = abs(a - 2 * pi if a > pi else a)                                         # 0 breastbone, pi spine
        q = (t, y)
        d = .046 * bump(q, (.50, 1.655), (.40, .085)) - .030 * bump(q, (.50, 1.535), (.50, .030))     # breast muscles
        d -= .030 * bump(q, (0, 1.63), (.12, .16)) + .018 * bump(q, (0, 1.32), (.09, .16))
        d += .017 * sum(bump(q, (.27, h), (.17, .038)) for h in (1.455, 1.355, 1.255))                # belly
        d += .016 * sum(bump((t + 2.2 * (y - 1.45), y), (1.10, h), (.30, .022)) for h in (1.36, 1.43, 1.50))   # ribs
        d += .030 * bump(q, (1.80, 1.56), (.35, .13)) + .034 * bump(q, (2.50, 1.67), (.32, .10))      # flanks, shoulder blades
        d += .034 * bump(q, (2.55, 1.84), (.45, .06)) - .034 * bump(q, (pi, 1.45), (.16, .40))        # neck muscle, spine
        return Vector(((rx + d) * x * r, y, ((front if c > 0 else back) + d) * c * r + z))
    s.solid(*skin_tube(torso, len(rings), 42), HIDE, spine, cracked=(.150, .026), fade=(.80, 1.06))
    crust = s.parts[0]
    s.limb([((0, 1.79, .00), (.150, .150)), ((0, 1.85, .05), (.128, .132)), ((0, 1.91, .10), (.112, .116)), ((0, 1.97, .13), (.105, .100))], HIDE, chain("chest", "neck", "head", soft=.05),
           sides=18, cracked=(.080, .020))
    with s.side("LR"):              # cords of the neck
        s.limb([((.055, 1.79, .185), .020), ((.075, 1.86, .165), .023), ((.090, 1.95, .110), .020)], SINEW, chain("chest", "neck", "head", soft=.05), sides=6)
    # Spurs of cooled slag down the back, some of them snapped.
    for i, (x, y, z, r) in enumerate(((.02, 1.90, -.10, .10), (-.03, 1.80, -.23, .16), (.035, 1.68, -.28, .22), (-.03, 1.57, -.275, .11), (.02, 1.46, -.24, .16), (-.01, 1.31, -.18, .10))):
        spike(s, [(x, y - .02, z + .05), (x * 1.6, y + r * .10, z - r * .55), (x * 2.2, y + r * .62, z - r * 1.15)], [.046, .034, .004 if i in (0, 2, 4) else .018], ROCK, spine if y < 1.6 else "chest", tip=ROCK_TIP,
              seed=i, broken=i in (1, 3, 5))

    with s.side("LR"):
        rows = spline([(*along(s.rig, ARM, t), a, b) for t, a, b in ((-.05, .115, .125), (.14, .142, .150), (.42, .122, .138), (.70, .100, .108), (.98, .086, .090), (1.20, .106, .102),
                                                                     (1.45, .096, .092), (1.75, .070, .066), (2.02, .062, .058))], 2)
        s.limb([(q[:3], (q[3], q[4])) for q in rows], [HIDE] * 9 + [HIDE_DARK] * 7, chain(*ARM, soft=.07), sides=13, cracked=(.120, .021),
               shape=lambda a, t: 1 + .07 * cos(3 * a + 1.2) * smoothstep(0, .12, t) * smoothstep(.62, .40, t))
    talons(s, "R", [((.034, .004), .0155), ((.032, -.030), .0170), ((-.004, -.046), .0160), ((-.037, -.022), .0140)], [(-.036, .004), (-.040, .032)], 0,
           [((.016, .036, .034), .019), ((-.016, .032, .058), .0170), ((-.042, .008, .050), .0140)], (-.044, -.022, .036))
    talons(s, "L", [((.012, -.026), .0165), ((.022, -.062), .0155), ((.006, -.094), .0135), ((-.022, -.108), .0105)], [(-.044, -.116), (-.070, -.104)], .9,
           [((.006, .026, .040), .019), ((-.012, .012, .074), .0165), ((-.034, -.008, .088), .0125)], (-.066, -.046, .084))
    return crust


def talons(s, side, finger, nail, fan, thumb, thumb_nail):
    """A clawed hand. finger: ((x, y), radius) root to tip; fan spreads the four of them; the palm faces -X."""
    with s.held(side), s.at(scale=HAND):
        s.box((.012, .010, 0), (.042, .092, .096), HIDE_DARK, "hand.L", bevel=.015, crease=60, dent=(.003, .03))
        for i in range(4):
            z = -.039 + .026 * i
            at = lambda q, t: (q[0], q[1], z + z * fan * t)         # noqa: E731,B023
            joints = [(at(q, k / 3), r * (1.12 if k == 1 else .96)) for k, (q, r) in enumerate(finger)]
            s.limb(joints, HIDE_DARK, "hand.L", sides=6, crease=50)
            spike(s, [at(finger[-1][0], 1), at(nail[0], 1.05), at(nail[1], 1.1)], [.0115, .0090, .002], CLAW, "hand.L", tip=CLAW_TIP, per=1, seed=i, broken=i == 1 and side == "L")
        s.limb(thumb, HIDE_DARK, "hand.L", sides=6, crease=50)
        spike(s, [thumb[-1][0], thumb_nail], [.0125, .002], CLAW, "hand.L", tip=CLAW_TIP, per=1)


def head(s):
    skull = np.array(spline([(y, *r) for y, *r in ((.052, .074, .150, .10), (.080, .090, .158, .12), (.112, .112, .150, .14), (.150, .126, .134, .155), (.190, .138, .142, .162),
                                                   (.232, .143, .140, .165), (.272, .134, .126, .158), (.312, .104, .096, .130), (.340, .040, .040, .050))], 3))

    def bone(a, i):
        y, rx, front, back = skull[i]
        u = a - .50 * sin(a)                                    # more points on the face
        x, c = sin(u), cos(u)
        r = (abs(x) ** 2.2 + abs(c) ** 2.2) ** (-1 / 2.2)
        px, pz = rx * x * r, (front if c > 0 else back) * c * r
        h = abs(px)
        q, lean = (h, y), y - .34 * h                           # brows and cheeks slant down to the nose
        d = .052 * bump((h, lean), (.062, .186), (.050, .015)) + .020 * bump(q, (0, .192), (.020, .016))         # brow
        d -= .060 * bump(q, (.056, .163 + .006), (.030, .019))                                                   # sockets
        d += .030 * bump(q, (0, .152), (.013, .020)) - .046 * bump(q, (.013, .114), (.011, .017))                # nose bone and hole
        d += .034 * bump((h, y - .25 * h), (.098, .112), (.036, .014)) - .040 * bump(q, (.098, .086), (.034, .017))   # cheekbones and the hollow under them
        d += .014 * bump(q, (.030, .076), (.030, .014)) + .012 * bump(q, (0, .245), (.016, .040)) - .012 * bump(q, (.070, .245), (.028, .020))
        out = Vector((x * .35, 0, 1)).normalized()
        k = smoothstep(-.05, .45, c)
        side = .020 * bump((pz, y), (.04, .128), (.07, .013)) - .016 * bump((pz, y), (.05, .210), (.05, .025))   # cheek arch, temple
        return Vector((px + (d * k * out.x + side * (1 - k * .6)) * (1 if px > 0 else -1), y, pz + d * k * out.z))

    def burn(p, c):
        x, y, z = p
        q = (abs(x), y)
        c = mix(c, "#241512", max(0, min(.85, .44 + .8 * rough(p, .09, 6) + 1.2 * max(0, y - .24) * 3)))
        c = mix(c, "#a39382", max(0, min(.55, .9 * bump((abs(x), y - .34 * abs(x)), (.060, .196), (.060, .010)) * (z > 0) + .7 * bump(q, (0, .150), (.012, .020)) + .4 * rough(p, .05, 8))))
        dark = max(bump(q, (.056, .166), (.030, .017)), bump(q, (.013, .112), (.010, .017))) if z > .05 else 0
        return mix(c, "#120505", min(1, 1.25 * dark))
    hinge = s.rig["jaw"].y
    chew = lambda p: ("jaw", "head", smoothstep(hinge - .07, hinge + .04, p[1]))         # noqa: E731
    with head_space(s, HEAD):
        s.solid(*skin_tube(bone, len(skull), 35), HIDE, "head", crease=50, paint=burn, dent=(.0035, .035))
        s.ball((0, .055, .035), (.070, .040, .075), fire(.38), "head", sides=10, rows=6, glow=.9, ao=0)          # the fire far down the throat
        with s.side("LR"):
            s.limb([((.036, .155, .100), .002), ((.048, .157, .106), (.0085, .008)), ((.062, .162, .102), (.0080, .008)), ((.075, .168, .088), .002)],
                   [fire(.45), fire(.85), fire(.45)], "head", sides=6, glow=1, ao=0, edge=0)          # a slit of ember deep in the socket
            for i in range(3):          # jaw muscle, laid bare
                x, z = .098 - .003 * i, .070 - .032 * i
                s.limb([((x, .128, z), (.010, .012)), ((x + .004, .080, z * .86), (.018, .019)), ((x - .002, .030, z * .72), (.017, .017)), ((x - .010, -.020, z * .60), (.006, .009))],
                       tint(SINEW, .85 + .25 * (i % 2)), chew, sides=5, crease=60)
        # Jaw: a heavy trough of bone, tusked, with a beard of broken spurs.
        s.body([(-.078, .030, (.022, .020), 0, .118), (-.058, .066, (.044, .060), 0, .090), (-.028, .096, (.070, .090), 0, .064), (.004, .108, (.086, .105), 0, .052),
                (.026, .106, (.088, .105), 0, .048)], HIDE_DARK, "jaw", sides=22, square=2.5, crease=50, cuts=0, dent=(.005, .035), cap_color=BLACK,
               paint=lambda p, c: mix(c, "#1c1210", max(0, min(.8, .35 + .8 * rough(p, .07, 9)))))
        rng = np.random.default_rng(4)
        for row, y, half, front, joint in ((1, .066, .080, .142, "head"), (-1, .018, .086, .130, "jaw")):
            for i in range(11):
                a = (i - 5) / 5 * 1.25
                x, z = half * sin(a), .020 + (front - .012) * cos(a) ** .8
                ln = (.036 if row > 0 else .026) * rng.uniform(.65, 1.2) * (1.75 if row > 0 and abs(i - 5) == 2 else 1)
                if (row, i) in ((1, 6), (-1, 3), (-1, 8)):
                    ln *= .35                               # snapped off
                w = rng.uniform(.0085, .0115)
                spike(s, [(x, y + .010 * row, z), (x * 1.04, y - ln * .5 * row, z + .004), (x * 1.0 + rng.uniform(-.005, .005), y - ln * row, z - .002)], [w, w * .85, .002], GUM, joint,
                      tip=TOOTH, sides=4, per=1, seed=i, crease=60, broken=ln < .014)
        with s.side("L"):
            spike(s, [(.080, .004, .110), (.104, .052, .134), (.100, .112, .140)], [.020, .017, .003], CLAW, "jaw", tip=TOOTH, seed=2)
        with s.side("R"):
            spike(s, [(.080, .004, .110), (.102, .044, .132), (.106, .068, .136)], [.020, .017, .012], CLAW, "jaw", tip=TOOTH, seed=3, broken=True)
        for i, (x, y, z, ln) in enumerate(((0, -.060, .126, .115), (.045, -.048, .112, .070), (-.050, -.050, .108, .090), (.084, -.018, .070, .060), (-.086, -.020, .064, .045))):
            spike(s, [(x, y + .02, z - .01), (x * 1.25, y - ln * .5, z + .012), (x * 1.2, y - ln, z + .030)], [.020, .014, .003], ROCK, "jaw", tip=ROCK_TIP, seed=i + 20, broken=i == 4)

        # Horns: one whole, one snapped off and clamped in iron so it splits no further.
        great = [(.095, .262, -.010), (.205, .325, -.050), (.330, .330, -.095), (.445, .395, -.090), (.500, .530, -.030), (.480, .670, .050), (.405, .770, .110)]
        thick = [.074, .078, .070, .060, .047, .030, .004]
        with s.side("L"):
            horn(s, great, thick, seed=1)
            horn(s, [(.130, .190, -.050), (.215, .165, -.105), (.270, .085, -.090), (.262, .000, -.010), (.220, -.020, .070), (.196, .020, .118)], [.036, .038, .032, .025, .016, .002],
                 seed=2, sides=7)
        with s.side("R"):
            horn(s, great[:4], thick[:4], seed=3, snapped=True)
            horn(s, [(.130, .190, -.050), (.215, .165, -.105), (.270, .085, -.090), (.262, .010, -.020)], [.036, .038, .032, .022], seed=4, sides=7, snapped=True)
            s.limb([((.232, .327, -.060), (.086, .086)), ((.275, .328, -.075), (.083, .083))], IRON_DARK, "head", sides=10, dent=(.005, .04), paint=soot)
        # The crown: a hoop of iron beaten straight onto the bone.
        with s.at((0, .272, -.020), rot=(-8, 0, 0)):
            s.ring((0, 0, 0), (.146, .154), .011, IRON, "head", height=.040, sides=16, tube=4, dent=(.006, .05), paint=soot)
            for i, (a, ln, r) in enumerate(((3, .165, .026), (30, .070, .024), (-29, .125, .025), (62, .110, .022), (-60, .040, .024), (125, .075, .024), (180, .10, .026), (-130, .055, .022))):
                x, z = sin(radians(a)), cos(radians(a))
                bend = .016 * (1 if i % 2 else -1)
                spike(s, [(.150 * x, -.016, .158 * z), (.158 * x + bend * z, ln * .55, .166 * z), (.152 * x - bend * z, ln, .164 * z)], [r, r * .72, r * .5 if i in (1, 4, 7) else .003],
                      IRON_DARK, "head", tip=IRON, sides=4, seed=i + 40, broken=i in (1, 4, 7), front=(x, 0, z))


def horn(s, points, radii, *, seed=0, sides=8, snapped=False):
    """An old ridged horn; every growth ring a different size. snapped: ends in splinters."""
    path = spline([(*p, r) for p, r in zip(points, radii)], 4 if sides > 7 else 3)
    n = len(path)
    rings = []
    for i, q in enumerate(path):
        t = i / (n - 1)
        swell = (.075 * (1 if i % 2 else -1) + .10 * rough((i * .37, seed, 0), .5)) * (1 - t if not snapped else 1)
        rings.append((q[:3], max(POINT, q[3] * (1 + swell))))
    long = 1 if not snapped else .45
    colors = [mix(HORN, HORN_MID, min(1, 2 * long * i / n)) if long * i / n < .5 else mix(HORN_MID, HORN_TIP, 2 * long * i / n - 1) for i in range(n - 1)]
    s.limb(rings, [tint(c, 1.06 if i % 2 else .80) for i, c in enumerate(colors)], "head", sides=sides, crease=62, dent=(.008, .05), cap_color=HORN,
           shape=lambda a, t: 1 + .08 * cos(3 * a + seed))
    if snapped:
        end, d = Vector(points[-1]), (Vector(points[-1]) - Vector(points[-2])).normalized()
        side = d.orthogonal().normalized()
        splinters = (.10, .035, .075, .13, .02, .055) if sides > 7 else (.05, .02, .03)
        for k, long in enumerate(splinters):
            a = 2 * pi * k / len(splinters) + seed
            o = (side * cos(a) + d.cross(side) * sin(a)) * radii[-1]
            s.limb([(end + o * .62 - d * .04, radii[-1] * .52), (end + o * .60 + d * long * .3, radii[-1] * .42), (end + o * .80 + d * long * (radii[-1] / .055), .002)], [HORN_MID, HORN_TIP], "head",
                   sides=5, crease=30)


def legs(s):
    r = s.rig
    joints = (*LEG, "hoof.L")
    back = Vector((0, 0, -.025))
    with s.side("LR"):
        rows = [((.120, 1.14, -.01), .120, .130), ((.166, 1.06, 0), .150, .168), (along(r, joints, .30), .150, .172), (along(r, joints, .65), .126, .146), (along(r, joints, .95), .100, .106),
                (along(r, joints, 1.18) + back, .100, .122), (along(r, joints, 1.45) + back, .084, .100), (along(r, joints, 1.78), .060, .068), (along(r, joints, 2.0), .062, .074),
                (along(r, joints, 2.35), .050, .056), (along(r, joints, 3.0), .068, .072)]
        path = spline([(*p, a, b) for p, a, b in rows], 2)
        s.limb([(q[:3], (q[3], q[4])) for q in path], [HIDE] * 7 + [mix(HIDE, HIDE_DARK, .6)] * 3 + [HIDE_DARK] * 10, chain("hips", *joints, soft=.06), sides=12, cracked=(.125, .022))
        h = r["hoof.L"]
        # Split hoof under a ruff of singed hair.
        for k in (-1, 1):
            s.body([(.002, .048, .118, h.x + .046 * k, h.z + .048), (.028, .049, .114, h.x + .044 * k, h.z + .042), (.080, .045, .092, h.x + .036 * k, h.z + .022), (.120, .038, .066, h.x + .028 * k, h.z)],
                   [HORN_MID, HORN, HORN], "hoof.L", sides=10, square=2.4, crease=40, dent=(.007, .04), lift=lambda a, t, k=k: .016 * ragged(a / 6.28, 7, k) * (t == 0))
        for i in range(9):
            a = 2 * pi * i / 9 + .2 * sin(i * 5)
            x, z, low = sin(a), cos(a), .100 + .035 * abs(sin(i * 2.3)) - .05 * (cos(a) < 0)
            s.limb([((h.x + .046 * x, .235 + .02 * sin(i * 3), h.z + .046 * z), .015), ((h.x + .074 * x, .175, h.z + .076 * z), .020), ((h.x + .086 * x, low, h.z + .096 * z), .002)],
                   tint(SINGED, .8 + .5 * abs(sin(i * 1.7))), "foot.L", sides=4, crease=70, grain="y")


def armour(s, torso):
    r = s.rig
    # Belt of iron slabs on leather, war cloth, a skull it took from somebody.
    s.ring((0, 1.145, 0), (.236, .186), .014, STRAP, "hips", height=.095, sides=20, tube=4, dent=(.006, .06))
    for i, a in enumerate((0, 52, 112, 172, 232, 305)):
        with s.at((0, 1.145 + .008 * sin(i * 2.7), 0), rot=(0, a, 4 * sin(i * 4.1))):
            deep = .186 + .050 * abs(sin(radians(a)))
            w, tall = (.090, .078) if i == 0 else (.070 + .016 * (i % 2), .048 + .010 * (i % 3))
            slab(s, lambda u, v, w=w, tall=tall, deep=deep: ((u - .5) * 2 * w, (.5 - v) * 2 * tall, deep + .022 - .9 * ((u - .5) * 2 * w) ** 2 / deep), "hips", IRON if i % 3 else IRON_DARK, nu=4, nv=2,
                 thick=.020, seed=i, rivets=((.18, .5), (.82, .5)), rivet=.010)
    for z, w, drop, front, seed in ((1, .135, .66, .200, 3), (-1, .15, .62, .196, 5)):
        def cloth(u, v, z=z, w=w, drop=drop, front=front, seed=seed):
            a = (u - .5) * 2
            v2 = v * (1 - .42 * ragged(u, 5, seed) * smoothstep(.45, 1, v))
            side = a * (1 - .10 * ragged(v, 4, seed + (a > 0)))
            return (side * w * (1 + .18 * v), 1.125 - drop * v2, z * (front + .085 * v2 ** .8 - .035 * a * a + .018 * v * cos(a * 5 + seed)))
        s.sheet(cloth, 11, 8, .011, CLOTH, skirt(), fade=(.80, 1.05), ao=.6, dirt=1.5,
                paint=lambda p, c: mix(c, BURNT, max(0, min(1, smoothstep(.92, .58, p[1] + .12 * rough(p, .12, 2)) + .5 * rough(p, .10, 7)))))
    with s.side("L"):
        for i, (yaw, ln) in enumerate(((58, .27), (98, .34), (138, .24))):
            tasset(s, yaw, ln, i)
    with s.side("R"):
        tasset(s, 84, .30, 7)

    # Left shoulder: three slabs, spiked. Right shoulder: one cracked slab hanging on.
    def cap(u, v, size=.186, reach=112):
        a, b = radians(reach) * (u - .5) * 2, radians(14 + 82 * v)
        return (size * sin(b) * cos(a) + .012, .020 + size * .96 * cos(b), size * 1.06 * sin(b) * sin(a))

    def lame(i):
        def at(u, v):
            a, k = radians(100 - 8 * i) * (u - .5) * 2, 1 - .07 * i
            size = (.184 + .020 * v) * k
            return (size * cos(a) + .010, .005 - .075 * i - .095 * v, size * 1.05 * sin(a))
        return at
    nails = ((.12, .80), (.32, .85), (.52, .82), (.72, .86), (.90, .78))
    with s.arm_space("arm.L", "L"):
        slab(s, cap, "pad.L", IRON, nu=10, nv=3, thick=.026, seed=1, rivets=nails)
        slab(s, lame(1), "pad.L", IRON_DARK, nu=10, nv=2, seed=2, rivets=nails[1::2])
        slab(s, lame(2), "pad.L", IRON, nu=9, nv=2, seed=3, rivets=nails[0::2])
        for i, (base, mid, tip) in enumerate((((.080, .130, .01), (.150, .240, -.01), (.205, .375, .00)), ((.070, .120, .100), (.115, .215, .155), (.130, .290, .175)),
                                              ((.070, .120, -.100), (.130, .215, -.150), (.175, .320, -.200)), ((.165, .040, .060), (.255, .085, .085), (.330, .150, .100)),
                                              ((.165, .040, -.060), (.235, .070, -.085), (.270, .090, -.095)))):
            spike(s, [base, mid, tip], [.042, .028, .003 if i not in (1, 4) else .018], IRON_DARK, "pad.L", tip=IRON, sides=5, seed=i + 60, broken=i in (1, 4))
    with s.arm_space("arm.L", "R"):
        slab(s, lambda u, v: cap(u, v, .180, 84), "pad.L", IRON_DARK, nu=8, nv=3, thick=.028, seed=11, chip=.20, rivets=nails[1:4])
        for i, (base, mid, tip) in enumerate((((.060, .150, -.02), (.130, .245, -.05), (.160, .345, -.04)), ((.110, .110, .080), (.185, .170, .120), (.225, .245, .125)))):
            spike(s, [base, mid, tip], [.050, .034, .003], ROCK, "pad.L", tip=ROCK_TIP, seed=i + 70)
    for strap in (((62, 1.80), (30, 1.68), (0, 1.54), (-32, 1.38), (-66, 1.18)), ((118, 1.80), (150, 1.68), (180, 1.54), (212, 1.38), (246, 1.18))):
        path = wrapped(torso, strap, .006, 3)
        s.limb([(q, (.027, .010)) for q in path], STRAP, chain("hips", "spine", "chest", soft=.08), sides=6, square=3, front=lambda i: (path[i].x, 0, path[i].z), dent=(.004, .05))    # noqa: B023

    ln = (r["hand.L"] - r["forearm.L"]).length
    # Sword arm: a gutter of iron strapped on. Other wrist: the shackle.
    with s.arm_space("forearm.L", "R"):
        slab(s, lambda u, v: ((.128 - .030 * v) * cos(radians(118) * (u - .5) * 2), -.035 - (ln * .80) * v, (.128 - .030 * v) * sin(radians(118) * (u - .5) * 2)), "forearm.L", IRON, nu=8, nv=4, seed=21,
             rivets=((.12, .15), (.88, .15), (.14, .85), (.86, .85), (.5, .12), (.5, .9)))
        for y, size in ((-.095, .112), (-.215, .095)):
            s.ring((0, y, 0), size, .007, STRAP, "forearm.L", height=.026, sides=12, tube=4)
        for i, (y, reach) in enumerate(((-.070, .150), (-.150, .120), (-.225, .080))):
            spike(s, [(.095, y - .02, -.02), (.100 + reach * .5, y + .035, -.045), (.095 + reach, y + .110, -.080)], [.036, .024, .003 if i != 1 else .015], IRON_DARK, "forearm.L", tip=IRON, sides=4,
                  seed=i + 80, broken=i == 1)
    shackle(s, "forearm.L", ln * .86, .082, "L")
    # Iron on the shins: a beaten greave on the right, a shackle over the left hoof.
    knee, hock = r["shin.L"], r["foot.L"]
    down = (hock - knee).normalized()
    out = Vector((0, .42, .91))
    across = Vector((1, 0, 0))
    with s.side("R"):
        def greave(u, v):
            a = radians(105) * (u - .5) * 2
            size = .128 - .040 * v
            return knee + down * (.40 * v - .02) + out * (size * 1.02 * cos(a) - .006) + across * size * sin(a)
        slab(s, greave, "shin.L", IRON, nu=7, nv=4, seed=31, center=knee + down * .2, rivets=((.15, .2), (.85, .2), (.2, .8), (.8, .8)))
        spike(s, [knee + out * .10, knee + out * .17 + Vector((.01, .05, 0)), knee + out * .22 + Vector((.02, .14, 0))], [.044, .030, .003], IRON_DARK, "shin.L", tip=IRON, sides=5, seed=90)
    with s.side("L"):
        spike(s, [knee + out * .07, knee + out * .15 + Vector((.01, .05, 0)), knee + out * .17 + Vector((.02, .11, 0))], [.050, .036, .020], ROCK, "shin.L", tip=ROCK_TIP, seed=91, broken=True)
        h = hock.lerp(r["hoof.L"], .45)
        with s.at(h, matrix=(r["hoof.L"] - hock).normalized().rotation_difference(Vector((0, -1, 0))).inverted().to_matrix().to_4x4()):
            s.ring((0, 0, 0), (.070, .074), .016, IRON_DARK, "foot.L", height=.062, sides=12, tube=4, dent=(.005, .04))
            s.ring((.095, -.01, 0), (.026, .036), .010, IRON, "foot.L", rot=(90, 0, 20), sides=8, tube=3)
    with s.side("LR"):
        spike(s, [hock + Vector((0, .01, -.04)), hock + Vector((.005, .06, -.11)), hock + Vector((.005, .13, -.17))], [.040, .026, .003], ROCK, "foot.L", tip=ROCK_TIP, seed=92)


def tasset(s, yaw, ln, seed):
    """A hip plate hung on the belt."""
    with s.at((0, 1.110, 0), rot=(0, yaw, 0)), s.at((0, 0, .222), rot=(-16, 0, 0)):
        slab(s, lambda u, v: ((u - .5) * (.150 + .030 * sin(pi * v) - .055 * v * v), .035 - ln * v, .020 - 1.4 * ((u - .5) * .16) ** 2), skirt(), IRON if seed % 2 else IRON_DARK, nu=4, nv=4, thick=.022,
             seed=seed + 40, chip=.14, rivets=((.22, .14), (.78, .14)))


def shackle(s, joint, drop, size, which):
    with s.arm_space(joint, which, offset=(0, -drop, 0)):
        s.ring((0, 0, 0), size, .017, IRON, joint, height=.070, sides=14, tube=4, dent=(.005, .04))
        for y in (-.030, .030):
            s.ring((0, y, 0), size + .008, .010, IRON_DARK, joint, sides=14, tube=4, dent=(.004, .04))
        s.box((size + .016, 0, 0), (.034, .080, .046), IRON_DARK, joint, bevel=.006, dent=(.003, .03))


def chains(s, torso):
    """What it was once bound with, still swinging: from the left wrist, the shoulders and the belt."""
    r = s.rig
    wrist = r["hand.L"].lerp(r["forearm.L"], .12)
    pts = [wrist + Vector((.02, -.085 - .072 * i, -.02)) for i in range(6)]
    links(s, pts, r.dangle("chain", "forearm.L", pts, stiff=.10, drag=.6, limit=(-85, 85), damp=.90), IRON)
    pts = [Vector((-.165 - .012 * i, 1.10 - .066 * i, .228 + .010 * i)) for i in range(4)]
    links(s, pts, skirt(), IRON)
    with s.at(pts[-1] + Vector((0, -.060, .010)), rot=(8, -24, 10), scale=.92):              # the skull on the belt chain
        s.body([(-.062, .030, (.040, .02)), (-.030, .038, (.050, .05)), (.000, .052, (.052, .066)), (.030, .060, (.056, .074)), (.058, .046, (.044, .058)), (.075, .012, .014)], M.bone("#7f6e52"),
               skirt(), sides=12, crease=60, dent=(.004, .03), paint=lambda p, c: mix(c, BLACK, min(1, 1.3 * bump((abs(p[0]), p[1]), (.024, .006), (.014, .013)) * (p[2] > 0))))
        for k in (-1, 1):
            s.ball((.024 * k, .006, .047), (.013, .012, .010), BLACK, skirt(), sides=6, rows=4, ao=0)
    links(s, wrapped(torso, ((56, 1.80), (34, 1.71), (8, 1.64), (-20, 1.66), (-42, 1.74), (-58, 1.81)), .022, 2), "chest", IRON_DARK, size=(.027, .046), thick=.011)


def wings(s):
    """Five membrane panels per wing hung on an arm, four fingers and an elbow rib; each side torn its own way."""
    line = lambda name: lambda v: wing_point(wing_line(name, v))        # noqa: E731
    flank = lambda v: Vector((.10 - .02 * v, 1.70 - .55 * v, -.215 + .045 * v))   # noqa: E731
    panels = [(line(a), line(b), f"wing_{a}.L", f"wing_{b}.L", .17) for a, b in zip(FINGERS, FINGERS[1:])]
    panels += [(line("f4"), line("rib"), "wing_f4.L", "wing_rib.L", .13), (line("rib"), flank, "wing_rib.L", "chest", .10)]
    out = Vector((0, 0, .012))
    holes = {"L": (((2, 4),), ((3, 3), (2, 5)), ((3, 5),), ((2, 3),), ()), "R": (((3, 5),), ((2, 4),), ((3, 3), (2, 5)), (), ((2, 4),))}
    for which in "LR":
        with s.side(which):
            for i, (a, b, ja, jb, scallop) in enumerate(panels):
                seed = i + 9 * (which == "R")
                web = Web(a, b, ja, jb, scallop=scallop, torn=.24 if i < 4 else .12, seed=seed)

                def hide(p, c, web=web, seed=seed):
                    u, v = web.find(p)
                    c = mix(c, WEB_THIN, max(0, min(.9, sin(pi * u) * smoothstep(.10, .55, v) * (.75 + .5 * rough(p, .15, seed)))))
                    return mix(c, SCORCH, max(0, min(.95, smoothstep(.66, 1.0, v + .16 * rough(p, .12, 3)) + .35 * rough(p, .20, 5))))
                membrane(s, web, .008, WEB, holes[which][i], seed, paint=hide)
                for k, (u0, u1, v0, v1) in enumerate(((0, .62, .22, .60), (1, .42, .36, .78), (.62, .30, .60, .88))[:3 if i in (0, 2) else 2]):
                    path = [web.point(u0 + (u1 - u0) * t, v0 + (v1 - v0) * t ** 1.4 + .02 * sin(9 * t + seed)) for t in (0, .35, .7, 1)]
                    s.limb([(q, w) for q, w in zip(path, (.012, .0105, .0085, .003))], tint(WEB, .75), web, sides=3, crease=80)
                if i in (1, 3):         # an old rip, sewn and scarred over
                    path = [web.point(.30 + .30 * t + .04 * sin(8 * t), .12 + .22 * t) for t in (0, .3, .6, 1)]
                    s.limb([(q, (.010, .0075)) for q in path], M.skin("#96604f"), web, sides=4, crease=80)
            elbow, wrist = wing_point(wing_line("up", 1)) + out, wing_point(wing_line("fore", 1)) + out
            s.ball(wing_point((-.01, .01)) + Vector((0, 0, .035)), (.110, .125, .095), HIDE, "wing.L", rot=(0, 0, -34), sides=9, rows=6, dent=(.012, .08))
            for name, joint, radii in (("up", "wing.L", (.050, .076, .060, .047, .056)), ("fore", "wing_fore.L", (.054, .060, .050, .038, .050, .026))):
                s.tube([wing_point(wing_line(name, v)) + out for v in ((-.15, .12, .45, .75, 1) if name == "up" else (0, .15, .45, .75, 1, 1.07))], radii, HIDE, joint, per=2, sides=7, crease=75, dent=(.010, .06),
                       paint=lambda p, c: mix(c, "#1c1211", max(0, min(.85, .35 + .8 * rough(p, .13, 2)))))
            s.ball(elbow, .064, HIDE_DARK, "wing_fore.L", sides=7, rows=4, dent=(.010, .05))
            for i, (name, thick) in enumerate((("f1", .034), ("f2", .029), ("f3", .026), ("f4", .024), ("rib", .022))):
                stub = which == "R" and name == "f2"
                pts = [wing_point(wing_line(name, v)) + out for v in (0, .10, .28, .46, .64, .82, 1.0)]
                tip = pts[-1] + (pts[-1] - pts[-2]).normalized() * .12
                s.limb([(q, thick * k) for q, k in zip(pts, (1, .72, .62, .92, .55, .62, .40))], mix(HIDE_DARK, HIDE, .4), f"wing_{name}.L", sides=6, crease=80, dent=(.006, .05))
                if not stub:
                    spike(s, [pts[-1].lerp(pts[-2], .08), pts[-1].lerp(tip, .5) + Vector((.01, 0, .01)), tip], [.013, .010, .002], CLAW, f"wing_{name}.L", tip=CLAW_TIP, seed=i, per=1)
            spike(s, [wrist + Vector(q) for q in ((0, -.05, .0), (-.02, .11, .04), (0, .20, .11), (.03, .25, .20))], [.044, .031, .019, .003 if which == "L" else .014], CLAW, "wing_fore.L", tip=CLAW_TIP,
                  sides=7, seed=5, broken=which == "R")
            spike(s, [wrist + Vector(q) for q in ((-.01, -.03, .0), (.06, .07, .03), (.11, .11, .10))], [.022, .016, .002], CLAW, "wing_fore.L", tip=CLAW_TIP, seed=6)


def tail(s):
    pts = [(0, 1.03, -.16), (0, .90, -.40), (0, .70, -.62), (0, .50, -.86), (0, .40, -1.12), (0, .44, -1.38), (0, .58, -1.60)]
    names = s.rig.dangle("tail", "tail", pts, stiff=.80, drag=.35, limit=(-45, 45), damp=.86)
    bend = chain("hips", *names, soft=.09)
    s.tube([(0, 1.08, -.06), *pts], [.135, .122, .098, .076, .060, .046, .036, .026], [HIDE] * 12 + [HIDE_DARK] * 9, bend, per=3, sides=10, cracked=(.10, .015))
    path = spline(pts, 2)
    for i in range(1, len(path) - 1):
        p, d = Vector(path[i]), (Vector(path[i + 1]) - Vector(path[i - 1])).normalized()
        up = Vector((.18 * sin(i * 2.6), 1, 0)) - d * d.y
        k = (1 - i / len(path) * .55) * (.7 + .5 * abs(sin(i * 1.9)))
        spike(s, [p + up * .04 * k, p + up * .13 * k - d * .02, p + up * .22 * k - d * .08 * k], [.040 * k, .026 * k, .003 if i % 3 else .012], ROCK, bend, tip=ROCK_TIP, seed=i, per=1, broken=i % 3 == 0)
    end, d = Vector(pts[-1]), (Vector(pts[-1]) - Vector(pts[-2])).normalized()
    for i, (x, y, ln) in enumerate(((0, .02, .27), (.09, -.01, .17), (-.10, .01, .12), (.03, .08, .13), (-.03, -.07, .10))):
        side = Vector((x, y, 0))
        spike(s, [end - d * .05 + side * .1, end + side * .8 + d * ln * .5, end + side * .9 + d * ln], [.030, .024, .003 if i != 2 else .012], CLAW, names[-1], tip=CLAW_TIP, seed=i + 7, broken=i == 2)


def greatsword(s):
    """A slab of pitted iron that never cooled. Built in held space: blade along +Z, cutting edge towards -Y."""
    b, start, ln = "hand.L", .165, 1.30
    s.limb([((0, 0, -.21), .024), ((0, 0, .13), .025)], STRAP, b, sides=7, front=(0, 1, 0), dent=(.003, .03))
    for i in range(7):
        z = -.185 + .046 * i
        s.limb([((-.004, .027, z), (.008, .006)), ((.027, 0, z + .010), (.008, .006)), ((.004, -.027, z + .018), (.008, .006)), ((-.027, 0, z + .026), (.008, .006)), ((-.004, .027, z + .036), (.008, .006))],
               tint(STRAP, .7 + .5 * (i % 2)), b, sides=4, front=(0, 0, 1))
    s.ball((0, 0, -.235), (.038, .040, .034), IRON_DARK, b, sides=8, rows=6, dent=(.006, .03))
    s.ring((0, 0, -.285), (.030, .034), .010, IRON, b, rot=(0, 0, 90), sides=9, tube=4)
    for k, arm in ((1, ((.0, .150), (.10, .140), (.19, .160), (.265, .225))), (-1, ((.0, .150), (.10, .145), (.20, .130)))):
        s.limb([((0, k * y, z), (r, r * 1.1)) for (y, z), r in zip(arm, (.044, .036, .032, .012 if k > 0 else .026))], IRON_DARK, b, sides=7, front=(0, 0, 1), crease=35, dent=(.006, .04))

    def half(t, k):
        """Half width of the blade on one side, t from hilt to point; k: +1 the back, -1 the cutting edge."""
        w = .098 + .030 * smoothstep(0, .75, t) - .020 * smoothstep(.12, .0, t)
        point = smoothstep(1.0, .84, t) if k < 0 else smoothstep(1.02, .66, t) ** .8
        return max(.004, w * point)
    rows = 32
    across = ((0, 1), (.7, .74), (1, .32), (1, -.10), (.9, -.50), (.55, -.80), (0, -1), (-.55, -.80), (-.9, -.50), (-1, -.10), (-1, .32), (-.7, .74))
    verts = []
    for i in range(rows):
        t = i / (rows - 1)
        for x, y in across:
            bite = 1 - (.30 * max(0, ragged(t, 11, 2 if y < 0 else 6) - .25) * (abs(y) > .9)) * min(1, 8 * t)
            verts.append((.026 * x * (1 - .55 * t), half(t, 1 if y > 0 else -1) * y * bite, start + ln * t))
    n = len(across)
    faces = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(rows - 1) for k in range(n)] + [tuple(range(n)), tuple(range((rows - 1) * n, rows * n))]
    grip = s.rig.grip("R")

    def heat(p):
        far = (Vector(p) - grip).length
        return .95 * smoothstep(.10, .50, far) * (.82 + .45 * rough(p, .18, 12))
    s.solid(verts, faces, M.metal("#3d3836"), b, cracked=(.17, .017, heat), dirt=.6)
    # Both edges still glow: a thin line that dies towards the hilt and shows wider where the iron is bitten away.
    for k, low, m in ((-1, .06, 22), (1, .50, 9)):
        edge = [low + (.985 - low) * i / m for i in range(m + 1)]
        s.limb([((0, half(q, k) * .84 * k, start + ln * q), (half(q, k) * .165 * (1 + .25 * rough((q * 3, k, 0), .2)) + .002, .0075)) for q in edge], fire(1), b, sides=4, front=(1, 0, 0), glow=1, ao=0, edge=0,
               dirt=0, paint=lambda p, c, k=k: fire(max(.04, min(.82, (.95 if k < 0 else .55) * smoothstep(.05, .8, p[2] - .35 * (k > 0)) * (.62 + 1.1 * rough(p, .15, 5))))))


# ------------------------------------------------------------------------- clips
def clips(rig):
    ready = dict(EXTRA, hips=(0, -.055, 0), hips_r=(6, -10, 0), spine=(6, 4, 0), chest=(4, 6, 0), neck=(-4, 0, 0), head=(-8, 4, 0),
                 arm_R=(.50, -.60, .42), elbow_R=(.9, -.2, -.8), aim_R=(.72, 1.05, .16), edge_R=(.72, -.50, .55),
                 arm_L=(.56, -.62, .42), elbow_L=(1, -.2, -.6), aim_L=(-.25, .85, .35), edge_L=(.05, -.25, .95),
                 foot_L=(.075, 0, .13), foot_R=(.085, 0, -.12), splay_L=16, splay_R=26, wings=(.20, 0, 0, 0), jaw=(7, 0, 0))
    rig.stance = ready

    def breathe(t):
        b, late = wave(t), wave(t, 1, -.12)
        q = dict(ready)
        q["hips"] = _add(ready["hips"], (.022 * wave(t, 1, .2), .014 * b - .006, 0))
        q["hips_r"] = _add(ready["hips_r"], (0, 0, 1.4 * wave(t, 1, .2)))
        q["spine"] = _add(ready["spine"], (-1.5 * b, 0, -1.5 * wave(t, 1, .2)))
        q["chest"] = _add(ready["chest"], (-4.5 * b, 2.0 * wave(t, 1, .2), 0))
        q["head"] = _add(ready["head"], (4.0 * late, 9 * wave(t, 1, .4), 0))
        for side in "LR":
            q["shrug_" + side] = 5 * b
            q["arm_" + side] = _add(ready["arm_" + side], (.03 * b, .030 * b, .02 * late))
        q["wings"] = (.20 + .07 * late, 3.5 * late, -4 * late, 5 * wave(t, 1, -.3))
        q["wing_L"] = (.05 * max(0, wave(t, 2, .1)), 0, 0, 0)
        q["jaw"] = (9 - 6 * b, 0, 0)
        q["tail"] = (3 * wave(t, 2, .1), 17 * wave(t, 1, .1), 0)
        return q
    return {"idle": staged(rig, Clip(3.2, breathe)), "walk": staged(rig, stomp(ready)), "attack": staged(rig, cleave(ready)), "attack2": staged(rig, slam(ready)),
            "hurt": staged(rig, recoil(ready)), "dead": staged(rig, collapse(ready))}


def stomp(ready, stride=STRIDE, seconds=.75, planted=.54):
    """Each hoof is driven into the ground; the body drops on it and the wings bounce after."""
    def foot(t):
        t %= 1.0
        reach = stride * planted / 2
        if t < planted:
            u = t / planted
            return 0, reach - 2 * reach * u, -10 * max(0, 1 - u / .14) + 40 * max(0, (u - .62) / .38) ** 1.3
        u = (t - planted) / (1 - planted)
        ease = u * u * (3 - 2 * u)
        return .24 * sin(pi * u) ** 1.1, -reach + 2 * reach * ease, 40 + 26 * sin(pi * min(1, u * 1.7)) - 50 * ease

    def pose(t):
        q = dict(ready)
        c, sway = cos(2 * pi * (t - .02)), sin(2 * pi * (t - .02))
        drop = -cos(4 * pi * (t - .07))                 # lowest just after each hoof lands
        late = -cos(4 * pi * (t - .17))
        for side, shift in (("L", 0), ("R", .5)):
            up, fwd, pitch = foot(t + shift)
            q["foot_" + side], q["hoof_" + side], q["splay_" + side] = (-.03, up, fwd + .02), pitch, 9
        q["hips"] = (.045 * sway, -.085 + .042 * drop, 0)
        q["hips_r"] = (9, -9 * c, 4.5 * sway)
        q["spine"] = (8, 7 * c, -4 * sway)
        q["chest"] = (4 + 2.5 * drop, 11 * c, -2 * sway)
        q["head"] = (-15 - 2.5 * late, -9 * c, 1.5 * sway)
        q["arm_L"], q["elbow_L"] = (.58, -.66 + .05 * abs(c), .20 - .46 * c), (1, -.2, -.7)
        q["arm_R"], q["elbow_R"] = (.60, -.70 + .03 * drop, .14 + .22 * c), (1, -.1, -.8)
        q["aim_R"], q["edge_R"] = (.74, 1.15, .02 + .08 * late), (.75, -.50, .50)
        q["aim_L"], q["edge_L"] = (-.10, .55, .75), (.05, -.85, .5)
        q["shrug_L"] = q["shrug_R"] = -4 * late
        q["wings"] = (.24 - .07 * late, -5 * late, 2, 7 * late)
        q["tail"] = (-6 + 4 * late, -15 * c, 0)
        q["jaw"] = (6 - 4 * drop, 0, 0)
        return q
    return Clip(seconds, pose, True, travel=stride)


def cleave(ready):
    """The sword goes up and back with the wings, then everything comes down."""
    wind = dict(hips=(-.04, -.02, -.12), hips_r=(-8, -22, 0), spine=(-10, -10, 0), chest=(-14, -16, 6), neck=(0, 6, 0), head=(4, 28, 0), upright=.2,
                arm_R=(.46, .80, -.22), elbow_R=(1, .3, .1), aim_R=(.25, .62, -.74), edge_R=(.0, .78, .62),
                arm_L=(.58, .10, .74), elbow_L=(1, -.3, .2), aim_L=(-.2, 1, .1), edge_L=(.2, .3, .95),
                foot_L=(.08, 0, .26), foot_R=(.10, 0, -.18), wings=(1.0, 14, -4, -12), shrug_R=14, jaw=(26, 0, 0), tail=(14, -20, 0))
    top = dict(wind, hips=(-.04, -.01, -.13), chest=(-18, -18, 6), wings=(1.12, 20, 0, -16), jaw=(32, 0, 0), arm_R=(.44, .84, -.28), aim_R=(.25, .52, -.82))
    cut = dict(hips=(.02, -.15, .24), hips_r=(15, 10, 0), spine=(14, 7, 0), chest=(16, 14, -4), neck=(-8, 0, 0), head=(-24, -20, 0),
               arm_R=(.02, -.30, .92), elbow_R=(1, 0, -.2), aim_R=(-.10, .28, .96), edge_R=(-.1, -1, .3),
               arm_L=(.86, -.30, -.26), elbow_L=(.6, .2, -1), aim_L=(.2, .6, .6), edge_L=(.5, -.6, .3),
               foot_L=(.08, 0, .46), foot_R=(.10, 0, -.26), hoof_R=22, wings=(1.0, 4, 22, 14), jaw=(20, 0, 0), tail=(-20, 14, 0), shrug_L=6)
    through = dict(cut, hips=(.03, -.18, .24), chest=(20, 20, -4), arm_R=(-.16, -.50, .80), aim_R=(-.34, .30, .90), edge_R=(-.3, -.9, .2), wings=(.86, -6, 12, 4), jaw=(12, 0, 0))
    return keys(.95, [(0, {}), (.34, wind), (.43, top, "stop"), (HIT, cut, "hit"), (.70, through, "stop"), (1, {}, "stop")], base=ready, impact=HIT)


def slam(ready):
    """Rears up with a roar, wings high, and drives its burning palm into the earth."""
    rear = dict(upright=.2, hips=(0, .03, -.10), hips_r=(-10, 16, 0), spine=(-12, 8, 0), chest=(-16, 14, -4), neck=(-6, 0, 0), head=(-14, -20, 0),
                arm_L=(.34, .94, .06), elbow_L=(1, .2, .3), aim_L=(-.6, .1, .8), edge_L=(.0, .9, .4),
                arm_R=(.86, -.10, -.20), elbow_R=(.4, -.6, -.7), aim_R=(.75, .55, .1), edge_R=(.4, -.8, .2),
                foot_L=(.09, 0, .10), foot_R=(.10, 0, -.10), wings=(1.05, 26, 4, -14), jaw=(34, 0, 0), tail=(16, 12, 0), shrug_L=14)
    hit = dict(hips=(.02, -.555, .14), hips_r=(26, -8, -7), spine=(16, -8, 0), chest=(14, -14, 6), neck=(-14, 0, 0), head=(-28, 16, 0),
               arm_L=(.02, -.30, .95), elbow_L=(1, .5, .2), aim_L=(-1, 0, .1), edge_L=(.15, .62, .78),
               arm_R=(.94, .10, -.16), elbow_R=(.3, .3, -1), aim_R=(.55, .40, -.70), edge_R=(.2, -.6, -.6),
               foot_L=(.16, 0, -.36), foot_R=(.16, 0, .36), hoof_L=40, wings=(1.05, 22, 26, 14), jaw=(26, 0, 0), tail=(2, -12, 0))
    hold = dict(hit, hips=(.02, -.565, .14), wings=(.92, 12, 14, -2), jaw=(30, 0, 0), tail=(0, -6, 0))
    return keys(.95, [(0, {}), (.36, rear), (.42, dict(rear, wings=(1.1, 30, 4, -16)), "stop"), (HIT, hit, "hit"), (.72, hold, "stop"), (1, {}, "stop")], base=ready, impact=HIT)


def recoil(ready):
    hit = dict(hips=(-.02, -.06, -.12), hips_r=(-8, 8, 0), spine=(-10, 12, 0), chest=(-10, 14, 6), head=(16, -26, 8), arm_L=(.80, -.30, .30), arm_R=(.74, -.52, .10),
               foot_R=(.09, 0, -.22), wings=(.62, 10, 8, -12), jaw=(24, 0, 0), tail=(8, 24, 0), shrug_L=10, shrug_R=8)
    return keys(.42, [(0, {}), (.28, hit, "stop"), (1, {}, "stop")], base=ready)


def collapse(ready):
    """Down on both knees with a last bellow, then face first under its own wings."""
    kneel = dict(hips=(0, -.555, -.04), hips_r=(-4, 0, 0), spine=(-8, 0, 3), chest=(-12, 6, 0), neck=(-6, 0, 0), head=(-18, 0, 6),
                 foot_L=(.04, 0, -.83), foot_R=(.06, 0, -.87), hoof_L=84, hoof_R=84, hock_L=40, hock_R=40, splay_L=10, splay_R=14, wings=(.80, 16, 4, -8), jaw=(34, 0, 0),
                 arm_L=(.72, -.40, .30), arm_R=(.72, -.45, .25), tail=(22, 0, 0), upright=.3)
    sag = dict(kneel, spine=(12, 0, 5), chest=(14, 4, 4), head=(18, 0, 10), wings=(.50, -10, -4, 6), jaw=(16, 0, 0), arm_L=(.50, -.80, .30), arm_R=(.56, -.72, .30))
    lie = dict(root=(0, .335, -.85), root_r=(86, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 4), spine=(-2, 0, 5), chest=(2, 0, 4), neck=(-10, 0, 0), head=(-10, 30, 0), free=1.0, upright=0,
               foot_L=(.08, .0, .26), foot_R=(.16, .16, .16), hoof_L=64, hoof_R=58, hock_L=0, hock_R=0, splay_L=24, splay_R=38,
               arm_L=(.62, .70, .30), arm_R=(.58, .80, .32), elbow_L=(1, -.2, 0), elbow_R=(1, -.4, 0), aim_L=(-.9, .4, 0), edge_L=(.2, 1, .1), aim_R=(.80, .60, .02), edge_R=(.6, -.80, 0),
               wings=(.80, -14, -22, -4), wing_L=(-.30, 0, -18, 2), wing_R=(.10, -8, -4, 0), jaw=(10, 0, 0), tail=(-76, 16, 0))
    bounce = dict(lie, root=(0, .365, -.85), wings=(.90, -6, -13, -12), head=(-14, 26, 0))
    return keys(1.5, [(0, {}), (.24, kneel), (.36, dict(kneel, hips=(0, -.575, -.04)), "stop"), (.52, sag), (.72, lie, "hit"), (.80, bounce), (.92, lie, "stop"), (1, lie, "stop")], base=ready)
