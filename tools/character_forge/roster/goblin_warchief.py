"""Goblin Warchief: a huge old goblin, one eye gone, scarred like a chopping block, under a bull's skull, in plate hammered out of loot, with a rotten war banner and a slab of a cleaver."""
from math import cos, pi, radians, sin

import numpy as np
from mathutils import Vector

from body import LEG, along, hand, head_point, head_space
from kit import M, Sculpt, mix, ragged, rough, smoothstep, spline, tint
from rig import Humanoid, chain, keys, run, wave
from roster._goblins import (ARM_LUMPS, BONE, HOLLOW, LEG_LUMPS, OLD_BONE, SHOULDER_ARM, chopper, ear, flesh, foot, fur_ring, goblin_head, grounded, hide_paint, hill, lashing,
                             layer, lie_down, line, lock, loft, orb, pose, pulse, rag, scrap_plate, shoulder_pads, skull, spike, strap, tie, tuft, wrist)

SKIN, DARK, PALE = M.skin("#828159"), "#3e4130", "#aca283"
EAR, SCAR, OCHRE = M.skin("#775f42"), "#b99a86", "#782a1e"
CLAW, HORN = M.bone("#3d3428"), M.bone("#6f5d44")
IRON, DARK_IRON, EDGE = M.metal("#77746f"), M.metal("#57524d"), M.metal("#aeaca3")
SCALE = M.bone("#4d4a46")                # black iron straight from the forge: pitted, no shine
LEATHER, STRAP, CORD = M.leather("#4a3324"), M.leather("#33241a"), M.cloth("#7a694b")
PELT, HAIR = M.fur("#6a5c4b"), M.fur("#2c2825")
RED, DEEP_RED, ASH = M.cloth("#763128"), M.cloth("#47201c"), M.cloth("#a89d82")
POLE = M.wood("#5e452f")
HEAD = (1.10, 1.05, 1.10)
STRIDE = 2.6


def build():
    rig = Humanoid(leg=.80, torso=.98, arm=1.14, shoulders=1.50, hips=1.32, neck=.35)
    rig.rest["head"] += Vector((0, .020, .060))         # no neck to speak of: the head juts out between the shoulders
    s = Sculpt(rig, dirt=1.15)
    shoulder_pads(rig)
    sculpt_head(s)
    sculpt_body(s)
    sculpt_limbs(s)
    pauldrons(s)
    belt_and_trophies(s)
    banner(s)
    with s.held("R"):
        great_cleaver(s)
    return dict(sculpt=s, height=1.60, stride=STRIDE, clips=clips(rig, s))


# ------------------------------------------------------------------------ head
def sculpt_head(s):
    r = s.rig
    n, top = r["neck"], r["head"]
    s.limb([(n + Vector((0, -.09, -.030)), .150), (n + Vector((0, -.03, -.010)), .118), (n.lerp(top, .6), .108), (top + Vector((0, .05, -.020)), .100), (top + Vector((0, .11, -.030)), .090)],
           SKIN, chain("chest", "neck", "head", soft=.04), sides=16, crease=75, paint=hide_paint(DARK, PALE, 2),
           shape=lambda a, t: 1 + .12 * sum(hill((a,), (x,), (.25,)) for x in (.6, 5.68, 2.5, 3.8)))

    def warpaint(x, y, z, c):
        """Three fingers of ochre dragged down over the good eye, half of it sweated off."""
        rub = smoothstep(-.75, .10, rough((x, y, z), .030, 5)) * (z > .02)
        for i in range(3):
            c = mix(c, OCHRE, .88 * rub * line((x, y), (-.022 - .033 * i, .250 - .010 * i), (-.030 - .034 * i, .070 + .018 * i), .0115))
        return mix(c, OCHRE, .8 * rub * line((x, y), (.004, .026), (-.002, -.050), .016))
    goblin_head(s, SKIN, dark=DARK, pale=PALE, scale=HEAD, wide=1.06, jaw=1.50, brow=1.50, nose=.92, age=1.0, tusks=(.088, .050), eyes=(None, "#b07818"), tooth="#8f7746", mark=warpaint, seed=4, sides=30,
                scars=(((.026, .250), (.048, .196), .0085), ((.066, .146), (.098, .072), .0090)),
                warts=((-.030, .122, .0090), (.100, .060, .0095), (-.108, .150, .0080), (.022, .020, .0075), (-.066, .008, .0085), (.118, .112, .0070)))
    ear(s, "L", SKIN, EAR, [(.128, .160, -.030), (.270, .160, -.085), (.400, .100, -.150)], scale=1.08, chord=.140, seed=5, stiff=.66, bites=((1, .30, .05, .6), (-1, .62, .05, .7), (1, .86, .2, .8)))
    ear(s, "R", SKIN, EAR, [(.128, .160, -.030), (.262, .150, -.080), (.365, .085, -.140)], scale=1.08, chord=.140, seed=11, stiff=.66, bites=((-1, .38, .06, .75), (1, .66, .04, .5)))
    for t, y in ((.30, .062), (.62, .060)):
        p = r["ear.L"].lerp(r["tip.L"], t)
        s.ring((p.x, p.y - y, p.z + .014), .020, .0045, IRON, "ear.L", rot=(90, 25, 10), sides=9, tube=4)
    with head_space(s, HEAD):
        bull_skull(s)
        # A few grey hairs on his chin, one of them through a finger bone.
        for i, (x, ln) in enumerate(((-.032, .080), (-.012, .125), (.010, .100), (.032, .065))):
            lock(s, [(x, -.030, .128), (x * 1.2, -.062, .146), (x * 1.3 + .006 * sin(i * 2), -.050 - ln * .7, .142), (x * 1.2, -.050 - ln, .130)], .010, tint(M.fur("#5b564d"), .8 + .2 * (i % 3)), "jaw", sides=4)
        s.lathe([(.006, -.016), (.012, -.012), (.009, .0), (.012, .012), (.006, .016)], BONE, "jaw", center=(-.016, -.112, .145), sides=7)
    mane(s)


def bull_skull(s):
    """The skull of a real bull, split once and pegged together with iron, strapped on over a leather cap so its muzzle shades his eyes."""
    s.body([(.205, .148, (.116, .172)), (.235, .144, (.106, .172)), (.265, .124, (.070, .158)), (.292, .080, (.030, .120)), (.304, .030, (.000, .060))], M.leather("#33251b"), "head", sides=16, crease=60, dent=(.005, .05))
    spine = spline([(0, .262, -.195, .054, .034), (0, .318, -.145, .114, .052), (0, .344, -.060, .144, .066), (0, .350, .030, .148, .074), (0, .337, .098, .130, .078), (0, .308, .165, .086, .064),
                    (0, .274, .222, .068, .049), (0, .243, .270, .061, .035), (0, .227, .297, .030, .014)], 3)
    lumps = [(66, .50, 22, .060, -.42), (294, .50, 22, .060, -.42), (48, .43, 26, .045, .14), (312, .43, 26, .045, .14), (72, .60, 24, .05, .16), (288, .60, 24, .05, .16),      # sockets and their rims
             (0, .88, 34, .075, -.55), (0, .36, 40, .10, -.10), (0, .70, 22, .16, .10), (90, .30, 30, .07, -.12), (270, .30, 30, .07, -.12)]

    def shape(a, t):
        g = 1 + .02 * sin(a * 5 + t * 30)
        for angle, place, wide, long, much in lumps:
            g += much * pow(2.718, -(((np.degrees(a) - angle + 180) % 360 - 180) / wide) ** 2 - ((t - place) / long) ** 2)
        return g

    def weathered(p, c):
        x, y, z = p
        crack = max(line((x, z), (.012, -.16), (-.010, .02), .0050), line((x, z), (-.010, .02), (-.052, .13), .0045), line((x, z), (.030, .20), (.012, .30), .0045))
        c = mix(c, "#5d4c33", .55 * smoothstep(-.1, .6, rough(p, .07, 3)) + .35 * smoothstep(.31, .24, y))
        hole = max(hill((abs(x), y, z), (.118, .364, .075), (.030, .030, .030)), hill((x, y, z), (0, .292, .252), (.026, .040, .034)))
        return mix(tint(c, 1 - .75 * crack), HOLLOW, min(1, 1.3 * hole))
    s.limb([(q[:3], (q[3], q[4])) for q in spine], BONE, "head", sides=14, front=(0, 1, 0), shape=shape, crease=70, paint=weathered, dirt=1.5)
    for k in (-1, 1):
        orb(s, (.110 * k, .356, .080), (.022, .026, .030), HOLLOW, "head", rot=(0, 0, -24 * k), sides=7, rows=4, ao=0, dirt=0)
        for i in range(5):
            if (i, k) != (2, 1):
                s.box(((.086 - .0075 * i) * k, .281 - .0135 * i, .110 + .024 * i), (.018, .050 - .003 * i, .021), tint(OLD_BONE, .9), "head", rot=(28, 0, 8 * k), bevel=0, taper=(1.1, 1.1))
        # Iron pegs either side of the split, a strap down to the jaw.
        s.limb([((.050 * k, .394, -.020 + .05 * k), (.011, .006)), ((.0, .414, -.020 + .05 * k), (.012, .007)), ((-.050 * k, .394, -.020 + .05 * k), (.011, .006))], DARK_IRON, "head", sides=5, front=(0, 1, 0), dirt=1.7)
        s.limb([((.144 * k, .270, .004), (.013, .005)), ((.153 * k, .200, .006), (.013, .005)), ((.151 * k, .110, .012), (.012, .005)), ((.124 * k, .030, .022), (.011, .005))], STRAP, "head", sides=4, front=(k, 0, 0))
    # Horns, ridged at the root. The right one broke on somebody's gate.
    for k, path, end in ((1, [(.120, .345, -.070), (.215, .348, -.085), (.325, .368, -.060), (.405, .452, -.005), (.425, .575, .050)], 1.0), (-1, [(-.120, .345, -.070), (-.215, .345, -.085), (-.322, .360, -.055), (-.392, .433, .0), (-.410, .528, .040)], .74)):
        pts = spline(path, 4)
        n = int((len(pts) - 1) * end) + 1
        s.limb([(p, (.060 * (1 - .92 * (i / (len(pts) - 1)) ** 1.25)) * (1 + .055 * cos(i * pi) * (i < 8)) + (.004 * sin(i * 3)) * (i < n - 1)) for i, p in enumerate(pts[:n])], HORN, "head", sides=7, front=(0, 1, 0), crease=55, grain="x",
               paint=lambda p, c: mix(mix(c, "#a4916c", .55 * hill((abs(p[0]),), (.27,), (.10,))), "#231c15", smoothstep(.34, .48, p[1] - .10 * (p[0] < 0))), dirt=1.2)
        for j, x in enumerate((.152, .180)):
            s.ring((x * k, .347, -.076 - .002 * j), .060 - .002 * j, .0095, CORD, "head", rot=(0, 8 * k, 90 + 9 * sin(j * 3)), sides=9, tube=3)


def mane(s):
    """What is left of his hair, grey and matted, with a few strips of red rag tied in."""
    root = head_point(s, (0, .235, -.165), HEAD)
    s.rig.dangle("crest", "head", [root, root + Vector((0, -.110, -.060)), root + Vector((0, -.250, -.075))], stiff=.55, drag=.6, limit=(-12, 40))
    bone = chain("head", "crest.0", "crest.1", soft=.04)
    for i in range(11):
        a = radians(-74 + 148 * i / 10)
        x, z = .128 * sin(a), .030 - .060 * cos(a)
        ln = .24 + .07 * sin(i * 2.3)
        rag_ = i in (2, 7, 9)
        lock(s, [root + Vector(q) for q in ((x * .92, .012, z), (x * 1.15, -.055, z - .034), (x * 1.30 + .012 * sin(i * 1.9), -.55 * ln, z - .060), (x * 1.38 + .02 * sin(i * 2.9), -ln, z - .052 + .01 * cos(i * 4)))],
             .024 if not rag_ else .017, RED if rag_ else tint(mix(HAIR, "#6d675c", .35 * (i % 3 == 1)), .85 + .3 * (i % 2)), bone, sides=4)


# ------------------------------------------------------------------------ body
def sculpt_body(s):
    h = s.rig["hips"].y
    spine = chain("hips", "spine", "chest", soft=.07)
    scars = [((-.165, .225), (.100, .072), .0120, 1), ((.150, .440), (.050, .335), .009, 1), ((.110, .200), (.165, .110), .008, 1), ((-.17, .40), (.05, .20), .010, -1), ((.02, .43), (.16, .26), .008, -1)]

    def slabs(p, out):
        """Chest and gut like sacks of wet sand in front; a back like a plough ox behind."""
        x, y, z = p[0], p[1] - h, p[2]
        a, fore = abs(x), out[1]
        q = (a, y)
        d = .0055 * rough(p, .09, 3)
        if fore > 0:
            d += .040 * hill(q, (.105, .372), (.080, .050)) - .026 * hill(q, (0, .375), (.020, .070)) - .020 * hill(q, (.105, .296), (.090, .016))
            d -= .012 * hill(q, (0, .215), (.150, .010)) + .012 * hill(q, (0, .105), (.016, .016)) + .008 * hill(q, (0, .25), (.012, .05))      # folds of the gut, navel
            d += .016 * hill(q, (0, .130), (.130, .060)) + .012 * hill(q, (.110, .470), (.080, .010))
        else:
            d += .034 * hill(q, (.120, .395), (.060, .080)) + .026 * hill(q, (.055, .490), (.060, .040)) + .018 * hill(q, (.060, .160), (.040, .110))
            d -= .024 * hill(q, (0, .30), (.018, .20))
            d -= .006 * cos(2 * pi * y / .055) * hill(q, (0, .30), (.016, .16))
        for (x0, y0), (x1, y1), wide, way in scars:
            if way * fore > 0:
                d += .0065 * line((x, y), (x0, y0), (x1, y1), wide)
        return (x + out[0] * d, p[1], z + out[1] * d)
    blotched = hide_paint(DARK, PALE, 9, back=.65, blotch=.55, spots="#5b3a2b")

    def paint(p, c):
        x, y, z = p[0], p[1] - h, p[2]
        c = blotched(p, c)
        c = mix(c, PALE, .40 * hill((x, y), (0, .12), (.13, .12)) * (z > 0))
        rub = smoothstep(-.80, .10, rough(p, .045, 8))
        if z > 0:                       # four claws of ochre raked across the chest
            for i in range(4):
                c = mix(c, OCHRE, .9 * rub * line((x, y), (-.185 + .014 * i, .462 - .043 * i), (.150 - .018 * i, .400 - .043 * i), .0125))
        for (x0, y0), (x1, y1), wide, way in scars:
            if way * z > 0:
                c = mix(c, SCAR, .95 * line((x, y), (x0, y0), (x1, y1), wide))
        return c
    rows = [-.13, -.08, -.03, .015, .055, .085, .105, .125, .15, .18, .204, .222, .246, .268, .286, .302, .320, .338, .356, .374, .392, .410, .430, .450, .470, .492, .515, .545, .575]
    skin = loft(s, [(h - .13, .130, .115, .120), (h - .06, .188, .165, .160), (h + .02, .208, .210, .170), (h + .10, .213, .226, .170), (h + .19, .218, .208, .178), (h + .28, .250, .200, .195),
                    (h + .37, .276, .198, .205), (h + .45, .262, .165, .198), (h + .505, .200, .118, .170), (h + .545, .135, .098, .130), (h + .575, .095, .088, .105)],
                [h + y for y in rows], SKIN, spine, slabs, sides=28, square=2.3, face=.26, paint=paint, fade=(.84, 1.06))
    # The long one was sewn up with bootlace.
    for i in range(6):
        x, y = -.140 + .042 * i, .211 - .0243 * i
        deg = np.degrees(np.arctan2(x, .20))
        strap(s, skin, [(deg - 2.2, h + y - .013), (deg + 2.2, h + y + .013)], (.0026, .0026), STRAP, spine, per=1)

    # Crossed straps off a dead man's saddle, meeting at an iron ring.
    for k in (-1, 1):
        strap(s, skin, [(-78 * k, h + .520), (-56 * k, h + .480), (-34 * k, h + .410), (0, h + .268), (36 * k, h + .160), (66 * k, h + .080)], (.021, .0065), LEATHER if k > 0 else STRAP, spine, sides=4, per=2)
        x, y, z = skin(30 * k, h + .180, .014)
        s.box((x, y, z), (.052, .040, .012), DARK_IRON, spine, rot=(0, 30 * k, 40 * k), bevel=.004, dirt=1.7)
    ring = skin(0, h + .272, .018)
    s.ring(tuple(ring), .034, .0085, IRON, "chest", rot=(94, 0, 0), sides=14, tube=5, dirt=1.7)

    # Bearskin: a collar of matted tufts, and the rest of the beast hanging down his back.
    fur_ring(s, h + .490, (.232, .165), [PELT, tint(PELT, .7), tint(PELT, 1.35)], "chest", count=17, arc=(76, 284), length=.165, radius=.027, z=-.020)
    fur_ring(s, h + .535, (.185, .140), [tint(PELT, 1.3), PELT, tint(PELT, .75)], "chest", count=17, arc=(52, 308), length=.140, radius=.024, drop=-.75, z=-.018, seed=3)
    pelt(s, h)


def pelt(s, h):
    names = s.rig.dangle("pelt", "chest", [(0, h + .46, -.215), (0, h + .20, -.262), (0, h - .10, -.290)], stiff=.55, drag=.8, limit=(-4, 45))
    bone = chain("chest", *names, soft=.06)

    def skin(u, v):
        a = (u - .5) * 2
        eaten = .16 * ragged(u, 6, 3.3) * smoothstep(.5, 1, v)
        return (a * (.205 - .035 * v + .018 * sin(v * 9 + (a > 0))), h + .49 - (.70 - eaten) * v, -.222 - .085 * v + .075 * abs(a) ** 2.5 - .012 * cos(a * 5) * v)
    s.sheet(skin, 9, 5, .014, tint(PELT, .62), bone, grain="y", dirt=1.4, crease=40)
    for row in range(4):
        for i in range(6):
            u, v = (i + .5 + .5 * (row % 2) - .25) / 6, .10 + .21 * row + .02 * sin(i * 3.1 + row)
            tuft(s, Vector(skin(u, v)) + Vector((0, .02, -.004)), (.20 * sin(i * 1.7 + row), -1, -.10), .180 + .040 * sin(i * 2.3 + row * 1.7), .025, tint(PELT, (.8, 1.0, 1.3, .9)[(i * 3 + row) % 4]), bone, lift=.06, dirt=1.3)


def sculpt_limbs(s):
    skin = hide_paint(DARK, PALE, 13, back=.45, blotch=.55, spots="#5b3a2b")

    def inked(p, c):
        """Ochre rings round the upper arms, sweated half away, and pale old cuts."""
        c = skin(p, c)
        rub = smoothstep(-.45, .3, rough(p, .04, 6))
        out = Vector((abs(p[0]), p[1], 0)) - s.rig["arm.L"]
        t = out.dot(s.rig.arm_dir)
        for at in (.150, .185):
            c = mix(c, OCHRE, .8 * rub * hill((t,), (at,), (.016,)))
        return mix(c, SCAR, .7 * max(hill((t + p[2] * .8,), (.36,), (.008,)), hill((t - p[2] * .6,), (.42,), (.007,))) * (p[2] > 0))
    with s.side("LR"):
        flesh(s, SHOULDER_ARM, [(.35, .080), (.70, .098), (1.0, .104), (1.2, .100), (1.5, .088), (1.82, .068), (2.0, .068), (2.2, .078), (2.5, .070), (2.8, .054), (3.06, .054)], SKIN,
              chain(*SHOULDER_ARM, soft=.055), ARM_LUMPS, n=18, sides=11, paint=inked)
        flesh(s, LEG, [(-.18, .100), (.0, .122), (.25, .124), (.6, .103), (.9, .082), (1.0, .080), (1.3, .082), (1.6, .070), (1.85, .055), (2.02, .058)], SKIN,
              chain("hips", *LEG, soft=.055), LEG_LUMPS, n=14, sides=11, paint=skin)
    hand(s, SKIN, size=1.42, claws=CLAW)
    wrist(s, SKIN, .056)
    foot(s, SKIN, CLAW, length=.30, width=.072, toes=4, ankle=.056)
    # Sword arm: a stolen vambrace that will not close. Off hand: rag, wound till it held.
    lashing(s, SHOULDER_ARM, 2.40, 2.88, (.080, .064), CORD, turns=3, width=.026, thick=.006, which="L", loose=.09)
    ln = (s.rig["hand.L"] - s.rig["forearm.L"]).length
    with s.arm_space("forearm.L", "R"):
        def shell(u, v):
            a, r = radians(-128 + 256 * u), (.094 - .026 * v) * (1 + .05 * sin(v * 5))
            return (r * cos(a), -ln * (.24 + .64 * v) + .018 * ragged(u, 5, 2 + round(v)) * (1 - 2 * v), r * 1.04 * sin(a))
        s.sheet(shell, 10, 4, .010, [IRON, DARK_IRON], "forearm.L", colors=lambda u, v: int(v < .2 or v > .8), dent=(.003, .05), dirt=1.6, crease=40)
        for v in (.22, .74):
            r = .094 - .026 * v
            s.ring((0, -ln * (.24 + .64 * v), 0), r + .013, .006, STRAP, "forearm.L", height=.024, sides=11, tube=3)
        for u in (.30, .5, .70):
            x, y, z = shell(u, .48)
            spike(s, (x * .95, y, z * .95), (x * 1.42, y + .012, z * 1.42), .013, DARK_IRON, "forearm.L", sides=4, blunt=.6 * (u == .7))
    # Greaves over rough fur. One knee is a shield boss, the other makes do.
    k = s.rig["shin.L"]
    with s.side("LR"):
        s.limb([(along(s.rig, LEG, 1.20), .092), (along(s.rig, LEG, 1.26), .101), (along(s.rig, LEG, 1.50), .100), (along(s.rig, LEG, 1.74), .084)], [DARK_IRON, IRON, IRON], "shin.L", sides=14, square=2.3, crease=40,
               cap_color=HOLLOW, dent=(.007, .06), dirt=1.6, shape=lambda a, t: 1 + .07 * max(0, cos(a)) ** 6)
        for t in (1.32, 1.62):
            p = along(s.rig, LEG, t)
            s.ring(tuple(p), .103 - .012 * (t > 1.5), .007, STRAP, "shin.L", height=.026, sides=10, tube=3)
        for i in range(5):
            a = 2 * pi * i / 5
            tuft(s, along(s.rig, LEG, 1.74) + Vector((.074 * sin(a), 0, .074 * cos(a))), (.16 * sin(a), -1, .16 * cos(a)), .088 + .015 * sin(i * 2), .027, tint(PELT, .75 + .3 * (i % 3 == 1)), "shin.L", lift=.05)
    s.lathe([(.001, .040), (.028, .036), (.036, .018), (.074, .008), (.086, -.010), (.080, -.018)], IRON, "shin.L", center=(k.x, k.y + .004, k.z + .072), rot=(84, 0, 0), sides=14, dent=(.005, .05), dirt=1.7, crease=35)
    with s.side("R"):
        s.ball((k.x, k.y + .006, k.z + .036), (.080, .076, .068), DARK_IRON, "shin.L", sides=10, rows=6, dent=(.007, .05), dirt=1.7)
        spike(s, (k.x, k.y + .014, k.z + .092), (k.x + .008, k.y + .052, k.z + .170), .018, DARK_IRON, "shin.L", sides=4, blunt=.25)


def pauldrons(s):
    """Left: a slab of some knight's shield, his cross still on it. Right: three layers of whatever would bend, and roofing nails."""
    def heraldry(p, c):
        rub = smoothstep(-.55, .15, rough(p, .05, 2))
        cross = max(smoothstep(.026, .018, abs(p[2] + .012)), smoothstep(.024, .016, abs(p[0] - .030)))
        return mix(mix(c, "#5a4430", .55 * (1 - rub)), "#b3a586", .85 * cross * rub)
    with s.side("L"), s.at(s.rig["pad.L"], rot=(4, 0, -34)), s.at((-.004, .012, 0)):
        under = scrap_plate(s, "pad.L", DARK_IRON, reach=(.000, .205), size=.150, spread=84, drop=.150, seed=8, torn=.10, rivets=((.2, .86), (.5, .84), (.8, .87)), thick=.012, nu=9, nv=4, ao=.6)
        scrap_plate(s, "pad.L", M.wood("#74302a"), reach=(-.130, .125), size=.170, spread=88, drop=.080, seed=2, torn=.20, nu=13, nv=8, thick=.018, paint=heraldry, grain="x", dent=(.004, .06))
        rim = scrap_rim(s, "pad.L")
        tie(s, under, .45, .009, CORD, "pad.L", under=-.130)
        for u in (.18, .40, .62, .84):
            x, y, z = rim(u)
            orb(s, (x, y + .008, z), (.013, .010, .013), DARK_IRON, "pad.L", sides=6, rows=3)
    with s.side("R"), s.at(s.rig["pad.L"], rot=(4, 0, -34)), s.at((-.004, .012, 0)):
        scrap_plate(s, "pad.L", DARK_IRON, reach=(.055, .235), size=.140, spread=80, drop=.170, seed=14, torn=.14, rivets=((.25, .84), (.75, .86)), thick=.012, nu=9, nv=4, ao=.6)
        scrap_plate(s, "pad.L", M.metal("#7a6250"), reach=(-.020, .185), size=.156, spread=86, drop=.125, seed=9, torn=.10, rivets=((.3, .86), (.7, .84)), thick=.012, nu=9, nv=4, ao=.6)
        top = scrap_plate(s, "pad.L", IRON, reach=(-.125, .105), size=.172, spread=92, drop=.060, seed=5, torn=.12, nu=12, nv=6, rivets=((.12, .8), (.32, .84), (.68, .82), (.88, .8)), thick=.013, dent=(.006, .09), ao=.45)
        for u, v, ln, bent in ((.50, .42, .150, 0), (.34, .60, .110, .02), (.66, .56, .125, -.03), (.50, .84, .085, .01)):
            p = Vector(top(u, v))
            n = Vector((.55, .8, p.z * 5)).normalized()
            spike(s, p - n * .02, p + n * ln + Vector((bent, 0, 0)), .020, DARK_IRON, "pad.L", sides=4, bend=(bent * .8, 0, 0), blunt=.35 * (v > .8), dirt=1.6)


def scrap_rim(s, bone):
    """The shield's iron edge, along the top of the left pauldron."""
    def at(u):
        a = radians(-86 + 172 * u)
        return Vector((-.126 + .006 * sin(u * 9), .030 + .172 * cos(a), .192 * sin(a)))
    s.limb([(at(i / 12), (.014, .008)) for i in range(13)], IRON, bone, sides=5, front=lambda i: (0, cos(radians(-86 + 172 * i / 12)), sin(radians(-86 + 172 * i / 12))), dent=(.004, .04), dirt=1.6, crease=40)
    return at


def belt_and_trophies(s):
    h = s.rig["hips"].y
    size = (.226, .222)
    hide = M.fur("#4a4035")
    for angle, width, length, color, seed in ((84, 62, .30, hide, .4), (276, 66, .33, hide, 2.0), (182, 74, .44, DEEP_RED, 1.2), (0, 58, .46, RED, 2.7)):
        rag(s, angle=angle, width=width, size=size, top=h + .035, length=length, color=color, seed=seed, torn=.15, notches=5, flare=.075, nu=8 if color is not hide else 6, nv=5 if color is not hide else 4, thick=.012, sway=.016)
    for i, deg in enumerate((40, 98, 292, 328)):       # plates on straps, no two from the same suit
        a = radians(deg)
        with s.at((size[0] * 1.05 * sin(a), h + .010, size[1] * 1.05 * cos(a)), rot=(-7, deg, 5 * sin(i * 3))):
            w, tall = .050 + .010 * (i % 2), .115 + .035 * sin(i * 2.1)
            s.sheet(lambda u, v, w=w, tall=tall, i=i: ((u - .5) * 2 * w * (1 - .15 * v), -.012 - (tall - .035 * ragged(u, 3, i)) * v, .016 - .55 * (u - .5) ** 2 * w), 4, 3, .010, (IRON, DARK_IRON, M.metal("#7a6250"))[i % 3], "hips",
                    dent=(.006, .05), dirt=1.7, crease=40)
            s.box((0, .004, .018), (.026, .050, .008), STRAP, "hips", bevel=0)
            orb(s, (0, -.022, .026), .008, EDGE, "hips", sides=5, rows=3)
    s.ring((0, h + .035, .004), size, .013, LEATHER, "hips", height=.078, sides=18, tube=4, rot=(3, 0, 2), dent=(.004, .06))
    s.limb([((.225 * sin(radians(a)), h + .066 + .004 * sin(a), .004 + .222 * cos(radians(a))), (.007, .017)) for a in range(-150, 151, 25)], STRAP, "hips", sides=4, front=(0, 1, 0))
    # A man's skull where the buckle should be, and two smaller ones that rattle.
    with s.at((-.012, h + .018, .268), rot=(-8, 6, 5), scale=.062):
        skull(s, "hips", rows=12, sides=14)
    for x, y, z, k, yaw in ((-.142, -.078, .218, .040, -30), (.160, -.105, .205, .036, 38)):
        s.limb([((x * .96, h + .040, z - .006), .005), ((x, h + y + .03, z), .005)], CORD, "skirt.F", sides=4)
        with s.at((x, h + y, z + .012), rot=(10, yaw, 9), scale=k):
            skull(s, "skirt.F", color=OLD_BONE, sides=10, rows=8)


# ---------------------------------------------------------------------- banner
def banner(s):
    """A rotten war banner and a stake of heads strapped across his back: you see him coming over the rooftops."""
    c = s.rig["chest"].y
    s.rig.add("pole", "chest", (0, c + .10, -.240))
    foot_, top = Vector((.015, c - .16, -.240)), Vector((.120, c + 1.36, -.415))
    knots = [foot_.lerp(top, t) + Vector((.012 * sin(t * 9), 0, .010 * cos(t * 7))) for t in np.linspace(0, 1, 9)]
    s.tube(knots, [.021 * (1 + .16 * sin(i * 2.4)) for i in range(9)], POLE, "pole", per=1, sides=7, grain="y")
    s.limb([(top - Vector((0, .03, 0)), (.020, .016)), (top + Vector((.0, .035, -.004)), (.034, .009)), (top + Vector((.012, .110, -.012)), (.022, .007)), (top + Vector((.026, .205, -.020)), .001)], DARK_IRON, "pole", sides=6, crease=25,
           dent=(.003, .04), dirt=1.6)      # a spearhead, bent
    bar = foot_.lerp(top, .955)
    s.tube([bar + Vector((-.285, -.022, .004)), bar + Vector((-.10, .006, 0)), bar + Vector((.09, .010, 0)), bar + Vector((.275, -.006, -.004))], [.013, .017, .016, .011], POLE, "pole", per=2, sides=6, grain="x")
    for i in range(3):
        s.ring(tuple(bar + Vector((.004 * i, -.012 + .012 * i, .002))), (.026, .028), .006, CORD, "pole", rot=(38 - 38 * i, 0, 30 - 26 * i), sides=8, tube=4)
    for y, w in ((.02, .10), (.20, .12)):
        s.limb([((foot_.x + .007 * i + k, c + y + .012 * sin(k * 20), -.262), (.016, .006)) for i, k in enumerate((-w, -.03, .03, w))], STRAP, "chest", sides=5, front=(0, 0, -1))

    drop, z = .70, bar.z - .022
    names = s.rig.dangle("flag", "pole", [(bar.x, bar.y - drop * k, z) for k in (0, .34, .68, 1)], stiff=.26, drag=.9, limit=(-14, 60), damp=.84)

    def flag(u, v):
        a = (u - .5) * 2
        edge_ = 1 - .11 * ragged(v, 5, 4 + (a > 0)) * smoothstep(.55, 1, abs(a))
        eaten = .30 * ragged(u, 7, 6.2) * smoothstep(.45, 1, v) + .05 * abs(a) * v
        return (bar.x + a * edge_ * (.250 - .035 * v + .010 * sin(v * 9)), bar.y - .010 + .014 * abs(cos(a * 7)) * (v < .05) - .012 * (1 - abs(cos(a * 7))) * (1 - v) - (drop - eaten) * v,
                z + (.010 * cos(a * 2.6) + .007 * a * a * sin(a * 9 + v * 5)) * smoothstep(0, .4, v))

    cloth = chain("pole", *names, soft=.05)
    s.sheet(flag, 16, 13, .007, RED, cloth, fade=(.80, 1.05), ao=.5, dirt=1.4, paint=lambda p, c: mix(c, "#2a1512", .6 * smoothstep(.1, .8, rough(p, .14, 7))))

    def daub(path, color, thick=.0085):
        """A finger stroke of ash and fat, soaked right through the cloth. path: (x, y down from the bar, half width)."""
        s.limb([(Vector(flag(.5 + x / .50, y / drop)), (w, thick)) for x, y, w in path], color, cloth, sides=8, square=5, ao=.3, dirt=1.3,
               paint=lambda p, c: mix(c, RED, .85 * smoothstep(-.05, .65, rough(p, .055, 3))))
    # The clan's mark: a horned skull. Half of it has washed off.
    daub([(.002, .170, .030), (.0, .188, .066), (-.002, .225, .086), (.0, .262, .080), (.002, .292, .056), (.0, .318, .042), (-.002, .362, .038), (.0, .392, .030)], ASH, .0125)
    for k in (-1, 1):
        daub([(.070 * k, .222, .014), (.120 * k, .226, .028), (.168 * k, .200, .024), (.196 * k, .150, .015), (.196 * k + .006, .098, .004)], ASH)
        daub([(.016 * k, .262, .005), (.038 * k, .250, .017), (.062 * k, .232, .009)], M.cloth("#301714"), .0140)
        daub([(.013 * k, .345, .004), (.014 * k, .398, .005)], M.cloth("#301714"), .0140)

    # The other stake: two who said no to him.
    foot_, top = Vector((-.030, c - .10, -.240)), Vector((-.375, c + .90, -.340))
    s.tube([foot_, foot_.lerp(top, .35) + Vector((.012, 0, .006)), foot_.lerp(top, .7) - Vector((.010, 0, 0)), top], [.018, .015, .016, .012], POLE, "pole", per=2, sides=6, grain="y")
    spike(s, top, top + Vector((-.036, .105, -.010)), .013, POLE, "pole", sides=5, grain="y")
    for t, size, yaw, color in ((.80, .070, -24, OLD_BONE), (.975, .078, 14, BONE)):
        with s.at(foot_.lerp(top, t) + Vector((0, .010, .012)), rot=(8, yaw, 12), scale=size):
            skull(s, "pole", color=color, jaw=t > .9, sides=11, rows=10)
    p = foot_.lerp(top, .90)
    for i in range(4):                          # a scalp
        lock(s, [p + Vector((-.01, -.02, -.05)), p + Vector((-.035 + .012 * i, -.10, -.065)), p + Vector((-.055 + .024 * i, -.24 - .03 * (i % 2), -.06))], .014, tint(M.fur("#5c3a22"), .8 + .15 * i), "pole", sides=4)


# --------------------------------------------------------------------- weapons
def great_cleaver(s):
    """A gate hinge's worth of black iron with a bite taken out of it. ``held`` space, edge towards -Y."""
    s.limb([((0, 0, -.225), .021), ((0, 0, -.10), .026), ((0, 0, .02), .023), ((0, 0, .215), .029)], M.wood("#3f2d20"), "hand.L", sides=8, front=(0, 1, 0), grain="z")
    s.lathe([(.001, -.036), (.030, -.030), (.036, -.004), (.030, .020), (.022, .026)], DARK_IRON, "hand.L", center=(0, 0, -.230), rot=(90, 0, 0), sides=8, dent=(.004, .04), dirt=1.7)
    for i in range(2):
        s.ring((0, 0, (-.160, .140)[i]), .027, .010, CORD if i % 2 else STRAP, "hand.L", rot=(90 + 9 * sin(i * 2), 0, 0), sides=8, tube=4)
    s.box((0, -.032, .205), (.060, .170, .052), DARK_IRON, "hand.L", bevel=.008, dirt=1.7)

    chopper(s, [(.180, .055, .085), (.205, .058, .165), (.300, .060, .225), (.385, .068, .248), (.405, .070, .205), (.450, .066, .218), (.470, .062, .262), (.640, .092, .284), (.655, .058, .284), (.700, .055, .248), (.725, .085, .292),
                (.850, .088, .306), (.940, .062, .262), (.990, .020, .195), (1.010, -.030, .120)], .036, SCALE, EDGE, nicks=.024, step=.055, dent=(.0016, .12), seed=4, bevel=.30)
    orb(s, (0, .010, .905), (.0195, .022, .022), HOLLOW, "hand.L", sides=9, rows=4, dirt=0)
    for i in range(5):                          # one scratch for every hero
        z = .330 + .034 * i
        s.limb([((-.0185, .034, z), (.0022, .0014)), ((-.0185, -.054 - .012 * sin(i * 2), z + .008), (.0030, .0014))], EDGE, "hand.L", sides=4, front=(-1, 0, 0), ao=.3)


# ------------------------------------------------------------------- animation
SOLE = [(.11, .0, -.075), (.20, .0, -.075), (.07, .0, .11), (.23, .0, .10), (.095, .0, .25), (.16, .0, .25), (.225, .0, .21)]      # heel, ball and claws


def clips(rig, s):
    ready = pose({}, hips=(0, -.060, 0), hips_r=(6, -12, 0), spine=(5, 0, 0), chest=(4, 6, 0), look=(-6, 4, 0),
                 hand_R=(.62, -.44, .34), bend_R=(1, -.1, -.5), point_R=(.34, .74, .58), knuckle_R=(.1, -.6, .8),
                 hand_L=(.60, -.54, .30), bend_L=(1, 0, -.5), foot_L=(.075, 0, .10), foot_R=(.075, 0, -.10), splay_L=22, splay_R=34)
    rig.stance = ready
    made = {"idle": idle(ready), "walk": stomp(rig, ready), "attack": slam(ready), "attack2": sweep(ready), "hurt": snarl(ready)}
    made = {name: grounded(rig, clip, SOLE) for name, clip in made.items()}
    return {**made, "dead": lie_down(s, die(rig, ready), .62, skip=("ear", "tip", "crest", "skirt", "pelt", "flag", "hand", "forearm"))}


def idle(ready):
    """Heaves with breath, looks the town over, then rears back and roars at it."""
    survey = pose(ready, look=(-4, 30, 0), chest=(4, 14, 0), hips=(.015, -.055, 0))
    inhale = pose(ready, hips=(0, -.045, -.04), hips_r=(-4, -8, 0), spine=(-8, 0, 0), chest=(-10, 0, 0), look=(6, 0, 0),
                  hand_R=(.70, -.42, .16), hand_L=(.72, -.46, .10), shrug_L=14, shrug_R=14)
    roar = pose(ready, hips=(0, -.105, .07), hips_r=(14, 0, 0), spine=(8, 0, 0), chest=(4, 0, 0), look=(-22, 0, 0), hand_R=(.92, -.06, .22), point_R=(.72, .70, .20),
                hand_L=(.92, -.10, .28), bend_L=(.6, -.6, -.6), shrug_L=6, shrug_R=6, jaw=(34, 0, 0))
    base = keys(4.6, [(0, {}), (.10, {}), (.18, survey, "stop"), (.36, survey, "stop"), (.46, {}), (.54, inhale, "stop"), (.61, roar, "stop"), (.80, roar, "stop"),
                      (1, {})], base=ready, loop=True)

    def life(t):
        b = wave(t, 4)
        shake = pulse(t, .59, .82) * wave(t, 34)
        return dict(hips=(0, .008 * b, 0), chest=(-2.4 * b, 0, 0), shrug_L=4 * b, shrug_R=4 * b, head=(1.5 * b, 4 * shake, 3 * shake), jaw=(4 + 2 * b + 3 * shake, 0, 0),
                    arm_L=(.02 * b, .02 * b + .02 * shake, 0), arm_R=(.02 * b, .02 * b + .02 * shake, 0), lids=(130 * (pulse(t, .12, .15) + pulse(t, .38, .41)), 0, 0))
    return layer(base, life)


def stomp(rig, ready):
    """A heavy, rolling charge: shoulders swing, the cleaver trails behind, and the ground feels it."""
    stance = pose(ready, hips=(0, -.060, 0), hips_r=(0, 0, 0), spine=(4, 0, 0), chest=(4, 0, 0), head=(-10, 0, 0), foot_L=(.03, 0, 0), foot_R=(.03, 0, 0),
                  point_R=(.30, .60, -.72), knuckle_R=(.5, .4, .6), jaw=(12, 0, 0))
    base = run(rig, stance, stride=STRIDE, seconds=.62, bob=.055, lean=15, arms=.40, twist=17, lift=.27, stance_part=.24, width=.0, swing_L=1.0, swing_R=.55,
               carry_L=(.48, -.50, .26), carry_R=(.62, -.40, .16))
    return layer(base, lambda t: dict(hips_r=(0, 0, 4 * wave(t, 1)), chest=(0, 0, -3 * wave(t, 1)), jaw=(6 * wave(t, 2), 0, 0)))


def slam(ready):
    """Rears up on one leg with the cleaver behind his head, picks his spot with the other fist, then brings the roof down."""
    lift = pose(ready, hips=(0, -.080, -.03), hips_r=(6, -26, 0), chest=(2, -12, 0), look=(-4, 6, 0), hand_R=(.80, .05, .10), point_R=(.45, .85, -.25), knuckle_R=(.1, .3, .9),
                hand_L=(.20, -.20, .70))
    high = pose(ready, hips=(0, -.005, -.10), hips_r=(-8, -30, 0), spine=(-10, -8, 0), chest=(-10, -10, 0), look=(-8, 4, 0), jaw=(32, 0, 0),
                hand_R=(.50, .78, -.06), bend_R=(1, .1, .2), point_R=(-.10, .52, -.85), knuckle_R=(0, .85, .5), hand_L=(.16, .10, .92), bend_L=(1, -.4, 0),
                foot_L=(.075, .12, .28), toe_L=-16, foot_R=(.085, 0, -.16), shrug_R=10)
    down = pose(ready, hips=(0, -.190, .16), hips_r=(26, 16, 0), spine=(12, 8, 0), chest=(8, 8, 0), look=(0, 0, 0), jaw=(36, 0, 0),
                hand_R=(-.06, -.30, .88), bend_R=(1, .3, -.2), point_R=(-.10, -.29, .95), knuckle_R=(0, -.95, -.29), hand_L=(.84, -.08, -.38), bend_L=(1, .3, -.4),
                foot_L=(.085, 0, .32), foot_R=(.085, 0, -.20), toe_R=22)
    hold = pose(down, hips=(0, -.185, .13), look=(-10, 0, 0), jaw=(16, 0, 0))
    return keys(.95, [(0, {}), (.16, lift), (.40, high, "stop"), (.55, down, "hit"), (.72, hold, "stop"), (1, {}, "stop")], base=ready, impact=.55)


def sweep(ready):
    """Winds right round, then clears everything in front of him with one flat swing."""
    wind = pose(ready, hips=(-.05, -.090, -.05), hips_r=(6, -48, 0), spine=(4, -20, 0), chest=(2, -22, 0), look=(-2, -10, 0), jaw=(10, 0, 0),
                hand_R=(.84, .02, -.34), bend_R=(.4, .4, -1), point_R=(.45, .50, -.75), knuckle_R=(.8, -.2, .5), hand_L=(.05, -.10, .80), foot_L=(.075, 0, .18),
                foot_R=(.10, 0, -.18))
    cut = pose(ready, hips=(.04, -.130, .12), hips_r=(16, 26, 0), spine=(8, 14, 0), chest=(6, 16, 0), look=(0, 4, 0), jaw=(36, 0, 0),
               hand_R=(.12, -.20, .94), bend_R=(1, .4, .1), point_R=(-.30, -.10, .95), knuckle_R=(-.95, -.1, -.3), hand_L=(.88, -.16, -.30), foot_L=(.085, 0, .28),
               foot_R=(.085, 0, -.20), toe_R=24)
    past = pose(cut, hips_r=(14, 48, 0), chest=(6, 26, 0), look=(0, 12, 0), hand_R=(-.48, -.12, .62), point_R=(-.92, .10, -.30), knuckle_R=(-.3, 0, -.95), jaw=(18, 0, 0))
    return keys(.92, [(0, {}), (.36, wind, "stop"), (.54, cut, "hit"), (.68, past, "stop"), (1, {}, "stop")], base=ready, impact=.54)


def snarl(ready):
    """It takes more than that: his head snaps aside, and comes back with teeth in it."""
    hit = pose(ready, hips=(0, -.075, -.06), hips_r=(-2, 6, 0), spine=(-6, 6, 0), chest=(-4, 8, 4), look=(2, -34, 12), jaw=(8, 0, 0), hand_L=(.52, -.16, .58),
               hand_R=(.74, -.34, .22), foot_R=(.09, 0, -.17), shrug_L=12)
    back = pose(ready, look=(-10, 8, -4), jaw=(26, 0, 0))
    return keys(.42, [(0, {}), (.26, hit, "stop"), (.66, back, "stop"), (1, {}, "stop")], base=ready)


def die(rig, ready):
    """Staggers, drops to his knees, and goes over on his face with the banner standing over him."""
    leg = rig.leg_len
    reel = pose(ready, hips=(0, -.05, -.10), hips_r=(-10, 10, 0), spine=(-10, 0, 0), chest=(-10, 0, 0), look=(-30, 0, 10), jaw=(36, 0, 0), hand_R=(.90, -.10, .10),
                hand_L=(.86, .0, .20), foot_R=(.08, 0, -.20))
    kneel = pose(ready, hips=(0, -leg * .56, .02), hips_r=(6, 0, 0), spine=(12, 0, 0), chest=(10, 0, 0), look=(24, 0, -6), jaw=(20, 0, 0), hand_R=(.62, -.72, .20),
                 point_R=(.5, .1, .85), hand_L=(.60, -.76, .22), foot_L=(.06, .02, -leg * .62), foot_R=(.06, .02, -leg * .70), toe_L=62, toe_R=62, splay_L=8, splay_R=8)
    lie = dict(kneel, root=(0, .1, .10), root_r=(93, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-2, 0, 0), chest=(-2, 0, 0), head=(2, 34, 0), jaw=(16, 0, 0),
               lids=(130, 0, 0), pole=(-44, 0, 0), arm_R=(.84, .34, .36), arm_L=(.78, .26, .38), aim_R=(.35, .93, .05), edge_R=(.93, -.35, 0), free=1.0, foot_L=(.10, .02, .28),
               foot_R=(.16, .08, .27), toe_L=70, toe_R=70, splay_L=20, splay_R=30)
    return keys(1.35, [(0, {}), (.18, reel, "stop"), (.40, kneel, "hit"), (.52, kneel, "stop"), (.74, lie, "hit"), (.80, dict(lie, head=(-8, 34, 0))), (.88, lie, "stop"),
                       (1, lie, "stop")], base=ready)
