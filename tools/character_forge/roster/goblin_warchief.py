"""Goblin Warchief: a huge, scarred goblin under a horned beast skull with a blood-red crest, fur mantle, spiked plates, war banner and a slab of a cleaver."""
from math import cos, pi, radians, sin

import numpy as np
from mathutils import Vector

from body import ARM, LEG, along, head_space, neck
from kit import Sculpt, mix, smoothstep
from rig import Humanoid, chain, keys, run, wave
from roster._goblins import (BONE, DARK_BONE, bare_leg, big_foot, bump, ears, flat, front, fur, fur_ring, goblin_head, grounded, layer, lie_down, loft, orb, paw, pose,
                             pulse, rag, shoulder_pads, spike)

SKIN, PALE = "#8db83a", "#b9d060"
EAR, NOSE, BLUSH = "#c9774a", "#a8c04c", "#d3653a"
PAINT, WHITEWASH = "#c8251d", "#f4ead0"
IRON, DARK_IRON, EDGE, BRASS = "#7b8089", "#4d5058", "#dfe3e6", "#d99a35"
LEATHER, STRAP = "#7a4a2c", "#3c2519"
PELT, PELT_TIP, PELT_DARK = "#8a5a38", "#d9b07a", "#5c3a26"
RED, DEEP_RED, FLAME = "#c9241f", "#8d1a1c", "#ff7a24"
POLE = "#6d4527"
HEAD = 1.13
STRIDE = 2.6


def build():
    rig = Humanoid(leg=.74, torso=.98, arm=1.16, shoulders=1.50, hips=1.32, neck=.45)
    s = Sculpt(rig)
    shoulder_pads(rig)
    sculpt_head(s)
    sculpt_body(s)
    sculpt_limbs(s)
    banner(s)
    with s.held("R"):
        great_cleaver(s)
    return dict(sculpt=s, height=1.65, stride=STRIDE, clips=clips(rig, s))


# ------------------------------------------------------------------------ head
def sculpt_head(s):
    neck(s, SKIN, .098)
    goblin_head(s, skin=SKIN, pale=PALE, nose=NOSE, blush=BLUSH, eye="#ffb01f", scale=HEAD, jaw=1.24, tusks=1.9, stripe=PAINT, brow=1.2)
    ears(s, SKIN, EAR, [(.160, .180, -.010), (.300, .205, -.075), (.440, .190, -.175)], scale=HEAD, chord=.155, stiff=.62)
    with s.side("LR"):
        p = s.rig["ear.L"].lerp(s.rig["tip.L"], .6)
        s.ring((p.x, p.y - .088, p.z + .016), .030, .008, BRASS, "ear.L", rot=(90, 25, 0), sides=8, tube=3)
    with head_space(s, HEAD):
        beast_skull(s)


def beast_skull(s):
    """A great beast's skull worn as a helmet: its fangs hang over the brow, its horns sweep up, a red crest runs down the middle."""
    def crag(p):
        p = bump(p, (.062, .330, .165), .034, (0, 0, -.040))        # empty eye sockets
        return bump(p, (.080, .372, .130), .040, (.006, .016, .012))
    loft(s, [(.262, .176, (.168, .186)), (.272, .200, (.196, .202)), (.300, .203, (.212, .204)), (.335, .194, (.196, .196)), (.372, .172, (.160, .180)),
             (.405, .126, (.112, .136)), (.425, .066, .072), (.430, .010, .010)], [DARK_BONE, BONE], "head", sides=20, warp=crag,
         paint=lambda p: int(p[1] > .275), fade=(.80, 1.06))
    # Snout ridge with nostrils and a row of fangs over the eyes.
    s.limb([((0, .405, .110), (.040, .020)), ((0, .352, .190), (.046, .030)), ((0, .305, .240), (.052, .030)), ((0, .278, .258), (.040, .016))], BONE, "head",
           sides=8, crease=50)
    for k in (-1, 1):
        orb(s, (.063 * k, .330, .178), (.037, .030, .022), "#2b1712", "head", rot=(0, 20 * k, -14 * k), sides=8, rows=4, ao=.3)
        orb(s, (.018 * k, .300, .262), (.010, .014, .010), "#2b1712", "head", sides=6, rows=4, ao=.3)
        for deg, ln in ((16, .062), (36, .052), (56, .072), (78, .046)):
            a = radians(deg * k)
            spike(s, (.200 * sin(a), .276, .204 * cos(a)), (.206 * sin(a), .276 - ln, .214 * cos(a)), .018, BONE, "head", sides=4)
        # Horns: out, up and in again.
        path = [(.165 * k, .335, -.010), (.285 * k, .350, -.018), (.380 * k, .430, -.010), (.405 * k, .555, .020), (.365 * k, .665, .055)]
        s.tube(path, [.062, .056, .045, .028, .004], [DARK_BONE] * 2 + [BONE] * 4 + ["#8a6a45"] * 2, "head", per=2, sides=8, crease=70)
        for t, r in ((.30, .064), (.95, .061)):
            x = path[0][0] + (path[1][0] - path[0][0]) * t
            s.limb([((x - .014 * k, .343, -.014), r), ((x + .014 * k, .345, -.015), r)], DARK_IRON if t < .5 else BRASS, "head", sides=10, front=(0, 1, 0))
    # Crest: a fan of stiff red hair from brow to nape, on one springy joint.
    root = s.rig["head"] + Vector((0, .405, -.02)) * HEAD
    s.rig.dangle("crest", "head", [root, root + Vector((0, .22, -.10))], stiff=.72, drag=.5, limit=(-20, 28))
    bone = chain("head", "crest", soft=.05)
    for i in range(9):
        a = radians(-34 + 21 * i)               # fan angle from straight up towards the back
        z0, y0 = .070 - .235 * smoothstep(0, 1, i / 8) * 1.05, .418 - .150 * max(0, i / 8 - .45) ** 1.3
        ln = (.18, .26, .32, .36, .36, .34, .30, .24, .17)[i]
        wob = .018 * (-1) ** i
        tip = (wob * 1.6, y0 + ln * cos(a), z0 - ln * sin(a))
        s.limb([((0, y0 - .02, z0), (.026, .042)), ((wob * .5, y0 + ln * .45 * cos(a), z0 - ln * .45 * sin(a)), (.026, .042)),
                ((wob, y0 + ln * .78 * cos(a + .10), z0 - ln * .78 * sin(a + .10)), (.017, .028)), (tip, .003)],
               RED if i % 2 else mix(RED, FLAME, .45), bone, sides=5, front=(0, .2, 1), crease=70, fade=(.72, 1.15))


# ------------------------------------------------------------------------ body
BODY = [(-.13, .150, .120, .125), (-.05, .198, .168, .170), (.03, .206, .196, .172), (.12, .206, .200, .172), (.22, .226, .196, .184), (.32, .268, .206, .200),
        (.42, .292, .198, .200), (.49, .262, .160, .180), (.54, .190, .122, .145), (.57, .120, .100, .110)]     # height over the hips, half width, front, back


def girth(y):
    return [float(np.interp(y, [b[0] for b in BODY], [b[i] for b in BODY])) for i in (1, 2, 3)]


def sculpt_body(s):
    h = s.rig["hips"].y
    spine = chain("hips", "spine", "chest", soft=.07)

    def muscle(p):
        x, y, z = p[0], p[1] - h, p[2]
        if z > 0:
            p = bump(p, (.100, h + .385, .200), .085, (0, -.006, .034))         # chest
            p = bump(p, (0, h + .385, .200), .028, (0, 0, -.022))
            p = bump(p, (.050, h + .235, .200), .040, (0, 0, .014))             # stomach
            p = bump(p, (.052, h + .150, .200), .038, (0, 0, .014))
            p = bump(p, (0, h + .110, .200), .022, (0, 0, -.022))
        return p

    rings = [(h + y, girth(y)) for y in (-.13, *np.linspace(-.05, .49, 11), .54, .57)]      # evenly spaced, so the muscles have points to move
    loft(s, [(y, w, (f, b)) for y, (w, f, b) in rings], [SKIN, PALE], spine, sides=22, square=2.3, warp=muscle, paint=lambda p: int(front(p, 40)), fade=(.84, 1.06), crease=70)

    # War paint: four claw marks raked across the chest.
    def rake(u, v, i=0):
        x = -.165 + .33 * u
        y = .415 - .046 * i - .10 * u + (.013 - .026 * v) * (1 - (2 * u - 1) ** 2)
        w, f, _ = girth(y)
        z = f * (1 - (abs(x) / w) ** 2.3) ** (1 / 2.3)
        p = muscle((x, h + y, z))
        return (p[0], p[1], p[2] + .005)
    for i in range(4):
        s.sheet(lambda u, v, i=i: rake(.06 * (i % 2) + (.94 - .05 * i) * u, v, i), 8, 1, .008, PAINT, spine, crease=60, ao=.6)

    # Crossed straps with a brass ring.
    for k in (-1, 1):
        pts = [(-.215 * k, .47, .080), (-.130 * k, .40, .222), (0, .285, .216), (.120 * k, .165, .196), (.200 * k, .060, .080)]
        s.limb([((x, h + y, z + .010), (.028, .010)) for x, y, z in pts], LEATHER if k > 0 else STRAP, spine, sides=6, crease=30)
    s.ring((0, h + .285, .228), .040, .012, BRASS, "chest", rot=(90, 0, 0), sides=12, tube=4)
    orb(s, (0, h + .285, .224), (.030, .030, .014), DARK_IRON, "chest")

    # Fur mantle: thick rows at the back and under the chin, left open where the shoulder plates sit.
    fur_ring(s, h + .500, (.262, .176), [PELT, PELT_TIP, PELT_DARK, PELT], "chest", count=8, drop=-.62, length=.170, radius=.062, arc=(118, 242), z=-.015)
    fur_ring(s, h + .540, (.205, .150), [PELT_TIP, PELT, PELT], "chest", count=8, drop=-.40, length=.150, radius=.058, arc=(108, 252), z=-.012)
    fur_ring(s, h + .540, (.205, .150), [PELT, PELT_TIP, PELT], "chest", count=7, drop=-.55, length=.140, radius=.056, arc=(-54, 54), z=-.012, sag=.045)
    fur_ring(s, h + .580, (.135, .112), [PELT_DARK, PELT_TIP], "chest", count=12, drop=.10, length=.095, radius=.050, arc=(80, 280), z=-.015)
    pelt(s, h)

    belt_and_rags(s, h)


def pelt(s, h):
    """The rest of the beast hanging down his back: three ragged layers, pale at the tips."""
    names = s.rig.dangle("pelt", "chest", [(0, h + .46, -.200), (0, h + .20, -.255), (0, h - .10, -.290)], stiff=.55, drag=.8, limit=(-4, 45))
    bone = chain("chest", *names, soft=.06)
    for layer_, (length, wide, color, seed) in enumerate(((.66, .43, PELT_DARK, 0), (.47, .47, PELT, 1), (.29, .49, mix(PELT, PELT_TIP, .22), 0))):
        def hide(u, v, length=length, wide=wide, seed=seed, out=layer_):
            a = (u - .5) * 2
            jag = .110 * ((round(u * 12) + seed) % 2) + .030 * sin(u * 23 + seed)
            z = -.196 - .15 * length * v - .024 * out + .075 * abs(a) ** 2.5 - .014 * cos(a * 5 + seed) * v
            return (a * wide / 2 * (1 - .20 * v), h + .48 - (length - .110 + jag * v ** 2) * v, z)
        s.sheet(hide, 12, 3, .022, [color, mix(color, PELT_TIP, .55)], bone, colors=lambda u, v: int(v > .67), fade=(.95, 1.0), crease=30)


def belt_and_rags(s, h):
    size = (.222, .205)
    for angle, width, length, color, trim, seed in ((90, 66, .27, PELT_DARK, PELT_TIP, .4), (270, 66, .29, PELT_DARK, PELT_TIP, 2.0),
                                                    (180, 66, .40, DEEP_RED, RED, 1.2), (0, 54, .42, RED, FLAME, 2.7)):
        rag(s, angle=angle, width=width, size=size, top=h + .045, length=length, color=color, trim=trim, seed=seed, flare=.075, jag=.075, nu=6, nv=4, thick=.016)
    # Iron scales over the hips.
    with s.side("LR"):
        for i, deg in enumerate((44, 114)):
            a = radians(deg)
            with s.at((size[0] * 1.10 * sin(a), h + .010, size[1] * 1.10 * cos(a)), rot=(0, deg, 0)):
                s.plate([(-.056, .050), (.056, .050), (.060, -.070), (0, -.125 - .02 * (i == 1)), (-.060, -.070)], .020, IRON, "hips", at=(0, 0, .016), rot=(-10, 0, 0),
                        bevel=0, dome=.018)
                orb(s, (0, .012, .040), .014, BRASS, "hips", sides=5, rows=3)
    s.ring((0, h + .045, .004), size, .022, STRAP, "hips", height=.085, sides=16, tube=4)
    s.ring((0, h + .080, .004), (size[0] + .012, size[1] + .012), .011, BRASS, "hips", sides=16, tube=3)
    # A trophy skull for a buckle.
    with s.at((0, h + .050, .258)):
        orb(s, (0, .018, 0), (.068, .060, .044), BONE, "hips", sides=10, rows=6)
        s.box((0, -.038, .008), (.062, .040, .046), BONE, "hips", bevel=.008, taper=(1.15, 1))
        for k in (-1, 1):
            orb(s, (.026 * k, .012, .036), (.017, .018, .012), "#2b1712", "hips", sides=7, rows=4)
            s.box((.011 * k, -.046, .031), (.010, .022, .006), "#2b1712", "hips", bevel=0)
    # Smaller trophies swing from the belt.
    for x, z, y in ((-.165, .165, -.060), (.178, .150, -.075)):
        s.limb([((x, h + .02, z), .006), ((x, h + y + .03, z + .035), .006)], STRAP, "skirt.F", sides=4)
        orb(s, (x, h + y, z + .040), (.034, .031, .032), DARK_BONE, "skirt.F", sides=8, rows=5)
        s.box((x, h + y - .030, z + .050), (.032, .022, .028), DARK_BONE, "skirt.F", bevel=0)
        for k in (-1, 1):
            orb(s, (x + .013 * k, h + y - .002, z + .068), (.009, .010, .006), "#2b1712", "skirt.F", sides=5, rows=3)


def sculpt_limbs(s):
    bare_leg(s, SKIN, radius=.098, ankle=.060, calf=.92, end=1.5)
    big_foot(s, SKIN, BONE, length=.31, width=.092)
    with s.side("LR"):
        # Greaves with a spiked knee, over fur.
        s.limb([(along(s.rig, LEG, 1.16), .099), (along(s.rig, LEG, 1.23), .107), (along(s.rig, LEG, 1.55), .101), (along(s.rig, LEG, 1.88), .080)],
               [BRASS, IRON, DARK_IRON], "shin.L", sides=12, square=2.4, crease=40, cap_color=STRAP)
        k = s.rig["shin.L"]
        orb(s, (k.x, k.y, k.z + .040), (.078, .080, .066), IRON, "shin.L", sides=9, rows=5)
        spike(s, (k.x, k.y + .008, k.z + .085), (k.x, k.y + .050, k.z + .190), .032, BONE, "shin.L", sides=7)
        low = along(s.rig, LEG, 1.84)
        ring = [(sin(2 * pi * i / 8), cos(2 * pi * i / 8)) for i in range(8)]
        fur(s, [((low.x + .070 * x, low.y + .012, low.z + .070 * z), (x, -.75, z)) for x, z in ring], [PELT, PELT_TIP], "shin.L", length=.075, radius=.036)
    # Arms like a blacksmith's: shoulder, biceps, elbow, forearm.
    rows = [(0, .092), (.18, .106), (.42, .112), (.68, .098), (.92, .076), (1.05, .078), (1.28, .094), (1.55, .084), (1.85, .062), (2.0, .056)]
    with s.side("LR"):
        s.limb([(along(s.rig, ARM, t), r) for t, r in rows], [SKIN, SKIN, SKIN, PAINT, SKIN], chain(*ARM, soft=.055), sides=9, crease=70)
    ln = (s.rig["hand.L"] - s.rig["forearm.L"]).length
    with s.arm_space("forearm.L"):
        s.body([(-ln * t, r, r) for t, r in ((.34, .100), (.38, .108), (.62, .096), (.90, .080), (.95, .084))], [BRASS, IRON, DARK_IRON, BRASS], "forearm.L",
               sides=12, crease=35, cap_color=STRAP)
        for y, r in ((-.48, .092), (-.74, .080)):
            spike(s, (r, ln * y, 0), (r + .085, ln * y + .030, 0), .024, BONE, "forearm.L", sides=6)
    paw(s, SKIN, BONE, size=1.62)
    pauldrons(s)


def pauldrons(s):
    """Overlapping spiked plates, hammered out of something that lost."""
    with s.side("LR"), s.at(s.rig["pad.L"], rot=(2, 0, -38)), s.at((-.010, .030, 0)):
        for size, y, trim in ((.158, -.090, DARK_IRON), (.182, -.030, BRASS)):
            s.body([(y - .042, size * 1.05, size * 1.12), (y - .018, size * 1.07, size * 1.14), (y + .040, size * .98, size * 1.03), (y + .090, size * .74, size * .78),
                    (y + .126, size * .32, size * .34), (y + .134, 1e-6, 1e-6)], [trim, IRON], "pad.L", sides=13, crease=42, fade=(.80, 1.10))
        for (x, y, z), (tx, ty, tz), r in (((.030, .085, 0), (.085, .300, -.010), .046), ((.110, .045, .095), (.225, .185, .165), .036),
                                          ((.110, .045, -.095), (.225, .185, -.165), .036)):
            spike(s, (x, y, z), (tx, ty, tz), r, BONE, "pad.L", sides=7, bend=(.022, -.014, 0))
        for deg in (20, 90, 160):
            a = radians(deg)
            orb(s, (.192 * sin(a), -.058, .205 * cos(a)), .017, BRASS, "pad.L", sides=5, rows=3)


# ---------------------------------------------------------------------- banner
def banner(s):
    """War banner and a stake of trophies strapped across his back: you see him coming over the rooftops."""
    c = s.rig["chest"].y
    s.rig.add("pole", "chest", (0, c + .10, -.225))
    foot, top = Vector((.015, c - .16, -.225)), Vector((.120, c + 1.36, -.400))
    s.tube([foot, foot.lerp(top, .5) + Vector((.012, 0, 0)), top], .021, POLE, "pole", per=3, sides=7)
    spike(s, top - Vector((0, .02, 0)), top + Vector((.012, .200, -.020)), .040, IRON, "pole", sides=6)
    orb(s, top, (.038, .032, .038), BRASS, "pole", sides=8, rows=5)
    bar = foot.lerp(top, .955)
    s.tube([bar + Vector((-.270, -.010, 0)), bar + Vector((0, .012, 0)), bar + Vector((.270, -.022, 0))], .016, POLE, "pole", per=2, sides=6)
    for k in (-1, 1):
        orb(s, bar + Vector((.270 * k, -.015, 0)), .026, BONE, "pole", sides=6, rows=4)
        s.limb([(bar + Vector((.20 * k, -.01, .012)), .005), (top + Vector((0, -.012, .012)), .005)], STRAP, "pole", sides=3)
    s.box((foot.x, c + .02, -.222), (.16, .055, .050), STRAP, "chest", bevel=.010)
    s.box((foot.x + .012, c + .20, -.238), (.16, .055, .050), STRAP, "chest", bevel=.010)

    drop, z = .66, bar.z - .026
    names = s.rig.dangle("flag", "pole", [(bar.x, bar.y, z), (bar.x, bar.y - drop * .34, z), (bar.x, bar.y - drop * .68, z), (bar.x, bar.y - drop, z)],
                         stiff=.26, drag=.9, limit=(-14, 60), damp=.84)
    cloth = chain("pole", *names, soft=.05)

    def flag(u, v):
        a = (u - .5) * 2
        tear = (.10 * abs(sin(u * pi * 2.5 + .4)) + .05 * cos(u * 17)) * smoothstep(.55, 1, v)
        return (bar.x + a * (.235 - .030 * v + .012 * sin(v * 9)), bar.y - .012 + .010 * cos(a * 6) - (drop - tear) * v,
                z + .013 * cos(a * 4.2) * smoothstep(0, .4, v))
    s.sheet(flag, 7, 6, .012, [RED, DEEP_RED], cloth, colors=lambda u, v: int(v < .07 or abs(u - .5) > .44 or v > .92), fade=(.86, 1.05), ao=.5)
    # The clan's mark: a horned goblin skull in whitewash, on both faces of the cloth.
    horn = [(.080, .070), (.135, .085), (.165, .150), (.185, .075), (.150, .030), (.090, .030)]
    eye = [(.018, .010), (.070, .042), (.064, .004), (.040, -.010)]
    face = [(-.095, .060), (-.060, .095), (.060, .095), (.095, .060), (.088, -.005), (.050, -.040), (.046, -.090), (-.046, -.090), (-.050, -.040), (-.088, -.005)]
    marks = [face, horn, [(-x, y) for x, y in horn]]
    eyes = [eye, [(-x, y) for x, y in eye]]
    for side in (-1, 1):
        with s.at((bar.x, bar.y - drop * .43, z + side * .021)):
            for m in marks:
                s.plate(m, .008, WHITEWASH, cloth, bevel=0, ao=.2)
            for m in eyes:
                s.plate(m, .008, DEEP_RED, cloth, at=(0, 0, .005 * side), bevel=0, ao=.2)
            for x in (-.024, 0, .024):
                s.box((x, -.068, .005 * side), (.008, .045, .008), DEEP_RED, cloth, bevel=0, ao=.2)

    # Trophy stake on the other side: two skulls and a flame-coloured braid.
    foot, top = Vector((-.030, c - .10, -.225)), Vector((-.390, c + .93, -.330))
    s.tube([foot, top], .018, POLE, "pole", per=2, sides=6)
    spike(s, top, top + Vector((-.040, .125, -.012)), .022, IRON, "pole", sides=5)
    for t, size, color in ((.80, .066, BONE), (.97, .078, BONE)):
        p = foot.lerp(top, t)
        orb(s, p + Vector((0, .012, .012)), (size, size * .92, size * .98), color, "pole", sides=9, rows=5)
        s.box(p + Vector((0, -size * .82, size * .32)), (size * .95, size * .62, size), color, "pole", bevel=.008, taper=(1.15, 1))
        for k in (-1, 1):
            orb(s, p + Vector((size * .38 * k, 0, size * .86)), (size * .25, size * .27, size * .20), "#2b1712", "pole", sides=6, rows=3)
    p = foot.lerp(top, .97)
    s.limb([(p + Vector((0, -.09, -.05)), .007), (p + Vector((-.05, -.24, -.06)), .012), (p + Vector((-.055, -.34, -.05)), .003)], FLAME, "pole", sides=5)


# --------------------------------------------------------------------- weapons
def great_cleaver(s):
    """A slab of black iron with a bite taken out of it. ``held`` space, edge towards -Y."""
    s.limb([((0, 0, -.210), .027), ((0, 0, -.04), .025), ((0, 0, .200), .030)], STRAP, "hand.L", sides=8, front=(0, 1, 0))
    for z in (-.130, .130):
        s.ring((0, 0, z), .029, .012, RED, "hand.L", rot=(90, 0, 0), sides=7, tube=4, height=.055)
    spike(s, (0, 0, -.200), (0, 0, -.310), .036, BONE, "hand.L", sides=7)
    s.box((0, -.030, .195), (.062, .190, .046), BRASS, "hand.L", bevel=.010)
    with flat(s):
        s.plate([(-.055, .190), (.090, .200), (.165, .270), (.215, .380), (.178, .420), (.226, .470), (.240, .610), (.202, .650), (.246, .700), (.262, .860),
                 (.150, .985), (.030, 1.010), (-.075, .930), (-.030, .860), (-.090, .800), (-.040, .720), (-.100, .640), (-.045, .560), (-.070, .380)],
                .046, DARK_IRON, "hand.L", bevel=.010)
        s.plate([(.140, .235), (.200, .262), (.258, .378), (.216, .420), (.268, .468), (.284, .612), (.240, .650), (.290, .700), (.310, .872), (.178, 1.015), (.140, .960),
                 (.205, .850), (.190, .700), (.180, .500), (.160, .360)], .020, EDGE, "hand.L", bevel=.007, edge=.4)
        s.plate([(-.018, .270), (.050, .280), (.095, .400), (.100, .620), (.120, .800), (.060, .880), (.000, .800), (.010, .560)], .052, IRON, "hand.L", bevel=.004)
        s.plate([(-.050, .455), (.206, .500), (.214, .545), (-.052, .505)], .056, PAINT, "hand.L", bevel=.002)       # one red stripe per kill
        s.plate([(-.050, .545), (.216, .590), (.222, .620), (-.046, .582)], .056, PAINT, "hand.L", bevel=.002)
        s.lathe([(.001, -.033), (.030, -.032), (.030, .032), (.001, .033)], "#1d1512", "hand.L", center=(.070, .925, 0), rot=(90, 0, 0), sides=9)


# ------------------------------------------------------------------- animation
SOLE = [(.145, .0, -.10), (.23, .0, .07), (.06, .0, .07), (.17, .0, .27), (.24, .0, .24), (.09, .0, .24)]      # heel, ball and claws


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
    lie = dict(kneel, root=(0, .1, .10), root_r=(84, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-2, 0, 0), chest=(-2, 0, 0), head=(-12, 34, 0), jaw=(16, 0, 0),
               lids=(130, 0, 0), pole=(-44, 0, 0), arm_R=(.86, .42, .20), arm_L=(.80, .34, .20), aim_R=(.35, .93, .05), edge_R=(.93, -.35, 0), free=1.0, foot_L=(.10, .02, .19),
               foot_R=(.16, .08, .19), toe_L=70, toe_R=70, splay_L=20, splay_R=30)
    return keys(1.35, [(0, {}), (.18, reel, "stop"), (.40, kneel, "hit"), (.52, kneel, "stop"), (.74, lie, "hit"), (.80, dict(lie, head=(-20, 34, 0))), (.88, lie, "stop"),
                       (1, lie, "stop")], base=ready)
