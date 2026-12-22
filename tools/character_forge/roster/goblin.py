"""Goblin: a gleeful, hunched, big-headed scrapper with flapping ears, an orange topknot, looted shoulder plate, rusty cleaver and a plank shield."""
from math import cos, pi, radians, sin

import numpy as np
from mathutils import Vector

from body import ARM, arm, head_space, neck, pouch
from kit import Sculpt, mix, smoothstep
from rig import Clip, Humanoid, chain, keys, wave
from roster._goblins import (BONE, bare_leg, big_foot, bump, ears, flat, front, fur_ring, goblin_head, grounded, layer, lie_down, loft, orb, paw, pose, pulse, rag,
                             shoulder_pads, spike, wraps)

SKIN, PALE, SHADE = "#c3db58", "#e6ec9c", "#8db23e"
EAR, NOSE, BLUSH = "#e0925c", "#d9cf6a", "#e26f3c"
LEATHER, DARK_LEATHER, STRAP = "#a5653a", "#6e4127", "#452918"
ORANGE, FLAME, RED = "#fb7d1c", "#ffb22e", "#cf3a1c"
FUR, FUR_LIGHT, CLOTH = "#d3a871", "#f3dcae", "#e2cca0"
IRON, RUST, EDGE = "#b3b0ad", "#b05c2c", "#ebe6da"
WOOD, WOOD_DARK = "#a46c3b", "#7d4b28"
HEAD = 1.12
STRIDE = 2.0


def build():
    rig = Humanoid(leg=.52, torso=.62, arm=.98, shoulders=.92, hips=1.0, neck=.6)
    s = Sculpt(rig)
    shoulder_pads(rig)
    sculpt_head(s)
    sculpt_body(s)
    sculpt_limbs(s)
    with s.held("R"):
        cleaver(s)
    plank_shield(s)
    return dict(sculpt=s, height=1.35, stride=STRIDE, clips=clips(rig, s))


# ------------------------------------------------------------------------ head
def sculpt_head(s):
    neck(s, SHADE, .052)
    goblin_head(s, skin=SKIN, pale=PALE, nose=NOSE, blush=BLUSH, eye="#ffd62e", scale=HEAD, lids=155)
    with head_space(s, HEAD):
        cap(s)
    ears(s, SKIN, EAR, [(.160, .195, -.005), (.318, .268, -.080), (.500, .296, -.205)], scale=HEAD, chord=.175)
    # A gold hoop stolen from somebody's grandmother.
    hoop = s.rig["ear.L"].lerp(s.rig["tip.L"], .82)
    s.ring((hoop.x, hoop.y - .100, hoop.z + .02), .030, .007, "#f0b93c", "tip.L", rot=(90, 20, 0), sides=12, tube=5)


def cap(s):
    """Patched leather skullcap worn crooked, with a shock of orange hair bursting out of the top."""
    dome = [(.232, .200, .178, .200), (.250, .204, .183, .206), (.262, .195, .173, .198), (.300, .180, .158, .190), (.345, .134, .113, .150), (.376, .062, .062, .070),
            (.383, .02, .02, .02)]

    def on(deg, y, grow=.004):
        w, f, b = (float(np.interp(y, [d[0] for d in dome], [d[i] for d in dome])) + grow for i in (1, 2, 3))
        a = radians(deg)
        return (w * sin(a), y, (f if cos(a) > 0 else b) * cos(a))
    with s.at((0, .286, -.004), rot=(-11, 0, 5)), s.at((0, -.280, 0)):
        s.body([(y, w, (f, b)) for y, w, f, b in dome], [DARK_LEATHER, DARK_LEATHER, LEATHER], "head", sides=20, square=2.1, crease=40, fade=(.88, 1.06))
        for deg in (0, 62, 124, 180, 236, 298):         # seams
            s.tube([on(deg, y) for y in (.258, .300, .345, .372)], .0075, DARK_LEATHER, "head", per=2, sides=4)
        for deg in (31, -31, 90, -90, 152, -152):       # studs
            orb(s, on(deg, .246, .006), .014, IRON, "head", sides=6, rows=4)
        # A paler patch, stitched on in a hurry.
        s.sheet(lambda u, v: on(-150 + 46 * u + 5 * v, .272 + .062 * v, .007), 3, 2, .008, "#d29a5e", "head")
        for u, v in ((0, .5), (1, .5), (.3, 0), (.7, 0), (.3, 1), (.7, 1)):
            x, y, z = on(-150 + 46 * u + 5 * v, .272 + .062 * v, .012)
            s.box((x, y, z), (.008, .026, .008) if v == .5 else (.008, .022, .008), BONE, "head", rot=(0, -127, 90 * (v == .5)), bevel=0)
    crown = (0, .372, -.040)
    root = s.rig["head"] + Vector(crown) * HEAD
    s.rig.dangle("tuft", "head", [root, root + Vector((0, .12, -.15))], stiff=.5, drag=.5, limit=(-35, 40))
    s.lathe([(.044, -.02), (.050, .006), (.034, .022)], RED, "head", center=crown, rot=(-24, 0, 0), sides=9)
    bone = chain("head", "tuft", soft=.03)
    for i, (x, y, z, r) in enumerate(((0, .27, .03, .034), (.085, .21, .00, .032), (-.090, .22, -.01, .032), (.130, .12, -.09, .028), (-.130, .11, -.10, .028),
                                      (.050, .22, -.13, .036), (-.050, .20, -.15, .036), (0, .14, -.24, .034), (.075, .08, -.22, .028), (-.080, .07, -.21, .028))):
        x0, y0, z0 = crown
        s.limb([((x0 + x * .12, y0 - .005, z0 + z * .1), r * .75), ((x0 + x * .45, y0 + y * .42, z0 + z * .25), r), ((x0 + x * .85, y0 + y * .85, z0 + z * .65), r * .62),
                ((x0 + x * 1.3, y0 + y * .98, z0 + z * 1.25), .002)], ORANGE if i % 3 else FLAME, bone, sides=5, crease=80, fade=(.80, 1.12))


# ------------------------------------------------------------------------ body
BODY = [(-.10, .100, .086, .090), (-.05, .132, .116, .116), (.02, .146, .150, .122), (.08, .148, .164, .122), (.15, .146, .140, .126),
        (.22, .150, .116, .128), (.27, .128, .092, .110), (.31, .066, .062, .066)]    # height over the hips, half width, front, back


def girth(y):
    return [float(np.interp(y, [b[0] for b in BODY], [b[i] for b in BODY])) for i in (1, 2, 3)]


def sculpt_body(s):
    h = s.rig["hips"].y
    spine = chain("hips", "spine", "chest", soft=.05)
    loft(s, [(h + y, w, (f, b)) for y, w, f, b in BODY], [SKIN, PALE], spine, sides=18, square=2.2, fade=(.88, 1.05),
         paint=lambda p: int(front(p, 40)), warp=lambda p: bump(p, (0, h + .055, .16), .03, (0, 0, -.018)))

    # Leather jerkin, open over the belly, with a ragged hem and a stitched edge.
    def jerkin(u, v):
        a = radians(30 + 300 * u)
        y = .275 - (.255 + .022 * cos(u * 22)) * v
        w, f, b = girth(y)
        return ((w * 1.05 + .013) * sin(a), h + y, ((f if cos(a) > 0 else b) * 1.05 + .013) * cos(a))
    s.sheet(jerkin, 17, 5, .016, [LEATHER, DARK_LEATHER], spine, colors=lambda u, v: int(v > .86 or abs(u - .5) > .455), fade=(.82, 1.05))
    for k in (-1, 1):
        for y in (.06, .12, .18):
            w, f, b = girth(y)
            s.box((.098 * k, h + y, f * .93 + .020), (.036, .010, .012), CLOTH, spine, rot=(0, 34 * k, 20 * k), bevel=0)
    # Strap over the shoulder with looted trinkets on it.
    w = [(-.128, .265, .055), (-.085, .20, .125), (0, .125, .172), (.085, .06, .160), (.140, .015, .075)]
    s.tube([(x, h + y, z + .012) for x, y, z in w], .017, STRAP, spine, per=3, sides=6)
    for x, y, z, rot in ((-.040, .150, .172, 20), (.040, .085, .188, -10)):
        spike(s, (x, h + y + .012, z), (x + .01, h + y - .058, z + .016), .015, BONE, spine, bend=(0, 0, .008))
    # Seam and patches down the back.
    for i in range(6):
        y = .245 - .036 * i
        w, f, b = girth(y)
        s.box((0, h + y, -b * 1.05 - .023), (.046 - .012 * (i % 2), .011, .010), CLOTH, spine, rot=(0, 0, 14 * (-1) ** i), bevel=0)
    for x0, y0, wide, tall in ((.046, .200, .058, .075), (-.108, .120, .062, .070)):
        def patch(u, v, x0=x0, y0=y0, wide=wide, tall=tall):
            y = y0 - tall * v
            w, f, b = girth(y)
            x = x0 + wide * u + .006 * v
            return (x, h + y, -(b * 1.05 + .021) * max(0.0, 1 - (abs(x) / (w * 1.05 + .021)) ** 2.2) ** (1 / 2.2))
        s.sheet(patch, 3, 2, .010, "#c98e55" if x0 > 0 else DARK_LEATHER, spine, crease=40)
    fur_ring(s, h + .288, (.160, .138), [FUR, FUR_LIGHT, FUR], "chest", count=17, drop=-.62, length=.110, radius=.044, sag=.03)
    fur_ring(s, h + .322, (.112, .096), [FUR_LIGHT, FUR], "chest", count=12, drop=.05, length=.070, radius=.038, sag=.02)

    # Rags: a bright loincloth in front and behind, scraps of hide at the hips.
    for angle, width, length, color, trim, seed in ((82, 74, .150, DARK_LEATHER, None, .4), (278, 74, .165, DARK_LEATHER, None, 2.0),
                                                    (180, 88, .215, RED, ORANGE, 1.2), (0, 72, .225, ORANGE, RED, 2.7)):
        rag(s, angle=angle, width=width, size=(.158, .150), top=h + .045, length=length, color=color, trim=trim, seed=seed, flare=.055, nu=6, nv=4)
    s.ring((0, h + .040, .004), (.158, .152), .015, STRAP, "hips", height=.048, sides=16, tube=4)
    # Little skull for a buckle.
    orb(s, (0, h + .050, .176), (.036, .032, .026), BONE, "hips", sides=10, rows=6)
    s.box((0, h + .022, .180), (.034, .022, .024), BONE, "hips", bevel=.005)
    for k in (-1, 1):
        orb(s, (.014 * k, h + .049, .196), (.009, .010, .008), STRAP, "hips", sides=6, rows=4)
    pouch(s, FUR, (-.150, h + .010, .075), size=(.080, .080, .055), rot=(0, -62, 0), flap=LEATHER, button=BONE)


def sculpt_limbs(s):
    bare_leg(s, SKIN, radius=.054, ankle=.034, calf=1.05)
    wraps(s, CLOTH, ("thigh.L", "shin.L", "foot.L"), 1.36, 1.86, (.052, .040), turns=3)
    big_foot(s, SKIN, BONE, length=.225, width=.064)
    with s.side("LR"):
        orb(s, s.rig["thigh.L"] + Vector((0, -.03, 0)), (.070, .085, .078), DARK_LEATHER, chain("hips", "thigh.L", soft=.05), sides=8, rows=5)
    arm(s, SKIN, radius=.043, wrist=.031)
    with s.arm_space("forearm.L"):
        orb(s, (0, 0, -.012), (.041, .044, .042), SKIN, "forearm.L", sides=7, rows=5)
    wraps(s, CLOTH, ARM, 1.30, 1.90, (.047, .040), turns=4)
    paw(s, SKIN, BONE, size=1.18)
    # The other shoulder: a scrap of hide with a bone toggle.
    with s.arm_space("arm.L", "L"):
        s.body([(-.075, .070, .072), (-.02, .078, .082), (.035, .062, .066), (.062, .02, .02)], [DARK_LEATHER, LEATHER, LEATHER], "arm.L", sides=10,
               shape=lambda a, t: 1 + .08 * cos(5 * a) * (1 - t), crease=45)
    # A knight's shoulder plate, far too big for it.
    with s.side("R"), s.at(s.rig["pad.L"], rot=(4, 0, -34)), s.at((.004, .010, 0)):
        for size, y in ((.122, -.062), (.142, -.012)):
            s.body([(y - .034, size * 1.05, size * 1.10), (y - .016, size * 1.06, size * 1.11), (y + .035, size * .97, size), (y + .070, size * .72, size * .74),
                    (y + .098, size * .36, size * .38), (y + .107, 1e-6, 1e-6)], [RUST, IRON], "pad.L", sides=16, crease=42,
                   fade=(.84, 1.10))
        s.tube([(.02, .100, .02), (.085, .060, .03), (.135, -.005, .035)], .010, RUST, "pad.L", per=2, sides=5)
        for deg in (20, 90, 160):
            a = radians(deg)
            orb(s, (.150 * sin(a), -.030, .156 * cos(a)), .014, FLAME, "pad.L", sides=6, rows=4)
        spike(s, (.030, .080, -.02), (.075, .235, -.04), .038, BONE, "pad.L", sides=8, bend=(.024, -.012, 0))
        spike(s, (.080, .055, .055), (.165, .150, .095), .027, BONE, "pad.L", sides=7, bend=(.014, -.010, 0))
        spike(s, (.080, .050, -.080), (.165, .140, -.125), .027, BONE, "pad.L", sides=7, bend=(.014, -.010, 0))


# --------------------------------------------------------------------- weapons
def cleaver(s):
    """Butcher's cleaver, notched and rusty, with a rag round the grip."""
    s.limb([((0, 0, -.10), .020), ((0, 0, -.02), .018), ((0, 0, .12), .021)], DARK_LEATHER, "hand.L", sides=8, front=(0, 1, 0))
    orb(s, (0, 0, -.115), (.028, .028, .024), BONE, "hand.L", sides=8, rows=5)
    for z in (-.055, .070, .095):
        s.ring((0, 0, z), .021, .007, CLOTH, "hand.L", rot=(90, 0, 0), sides=8, tube=4)
    with flat(s):
        blade = [(-.034, .105), (.050, .118), (.128, .160), (.140, .235), (.112, .262), (.144, .290), (.150, .400), (.126, .425), (.150, .452), (.146, .560),
                 (.060, .580), (-.050, .545), (-.046, .300)]
        s.plate(blade, .030, mix(IRON, RUST, .10), "hand.L", bevel=.007)
        s.plate([(.104, .165), (.158, .172), (.166, .234), (.134, .262), (.168, .292), (.174, .400), (.146, .425), (.174, .454), (.168, .566), (.112, .572),
                 (.098, .400)], .015, EDGE, "hand.L", bevel=.005, edge=.4)
        for x, y, a, b in ((.030, .200, .040, .046), (.075, .480, .046, .038), (-.005, .400, .030, .060)):
            s.plate([(x - a, y), (x - a * .2, y + b), (x + a, y + b * .4), (x + a * .6, y - b * .7), (x - a * .4, y - b)], .036, RUST, "hand.L", bevel=.003)
        s.lathe([(.001, -.022), (.020, -.021), (.020, .021), (.001, .022)], "#2a1c16", "hand.L", center=(.016, .515, 0), rot=(90, 0, 0), sides=8)


def plank_shield(s):
    """Four mismatched planks nailed together, with a rude face daubed on in whitewash."""
    ln = (s.rig["hand.L"] - s.rig["forearm.L"]).length
    bone, paint = "forearm.L", "#f2e6c6"
    with s.arm_space("forearm.L", "L", offset=(.058, -ln * .50, 0)), s.at(rot=(0, 90, 0)):
        for x, w, lo, hi, slant, color in ((-.146, .092, -.150, .180, .022, WOOD_DARK), (-.049, .096, -.225, .215, -.028, WOOD),
                                           (.049, .094, -.200, .250, .030, mix(WOOD, WOOD_DARK, .55)), (.145, .092, -.160, .160, -.024, WOOD)):
            a, b = x - w / 2, x + w / 2
            s.plate([(a, lo), (x, lo - .024), (b, lo + .012), (b, hi + slant), (x + .012, hi + .012), (a, hi - slant)], .028, color, bone,
                    at=(0, 0, .010 - .06 * abs(x)), rot=(0, 10 * x / .15, 0), bevel=.007)
        for y in (-.118, .138):
            s.tube([(-.194, y, .010), (-.09, y + .006, .026), (.01, y, .030), (.10, y - .006, .026), (.194, y + .004, .010)], .017, RUST, bone, per=1, sides=5)
            for x in (-.146, -.049, .049, .145):
                orb(s, (x, y, .044 - .07 * abs(x)), .012, IRON, bone, sides=5, rows=3)
        for k in (-1, 1):
            s.plate([(.030 * k, .030), (.080 * k, .066), (.142 * k, .108), (.146 * k, .040), (.094 * k, .012), (.050 * k, .010)], .014, paint, bone, at=(0, 0, .021),
                    rot=(0, 5 * k, 0), bevel=0)
        s.plate([(-.150, -.018), (-.104, -.050), (-.070, -.030), (-.030, -.056), (.010, -.034), (.046, -.056), (.080, -.030), (.112, -.050), (.150, -.018), (.128, -.072),
                 (.080, -.092), (.046, -.078), (.010, -.100), (-.030, -.080), (-.075, -.094), (-.124, -.072)], .014, paint, bone, at=(0, 0, .022), bevel=0)
        s.lathe([(.040, -.004), (.043, .010), (.028, .026), (.013, .036), (.011, .042), (.001, .084)], IRON, bone, center=(0, .004, .024), rot=(90, 0, 0), sides=9)


# ------------------------------------------------------------------- animation
SOLE = [(.10, .0, -.08), (.16, .0, .06), (.04, .0, .06), (.12, .0, .19), (.17, .0, .17), (.07, .0, .17)]      # heel, ball and claws


def clips(rig, s):
    ready = pose({}, hips=(0, -.055, -.02), hips_r=(16, -12, 0), spine=(14, 0, 0), chest=(8, 4, 0), look=(-10, 4, 0),
                 hand_R=(.52, -.42, .46), bend_R=(1, -.2, -.6), point_R=(.05, .62, .78), knuckle_R=(-.1, -.6, .8),
                 hand_L=(.42, -.46, .50), bend_L=(1, .05, -.35), foot_L=(.055, 0, .07), foot_R=(.055, 0, -.07), splay_L=24, splay_R=34)
    rig.stance = ready
    made = {"idle": idle(ready), "walk": scamper(ready), "attack": chop(ready), "attack2": hack(ready), "hurt": flinch(ready)}
    made = {name: grounded(rig, clip, SOLE) for name, clip in made.items()}
    return {**made, "dead": lie_down(s, die(rig, ready), .55, skip=("ear", "tip", "tuft", "skirt", "forearm.L", "hand.R"))}


def idle(ready):
    """Never still: sniffs about, then cackles with its shoulders going up and down."""
    left = pose(ready, look=(-4, 40, -10), hips=(.018, -.050, -.02), hand_R=(.50, -.36, .50))
    right = pose(ready, look=(-10, -38, 12), hips=(-.020, -.062, -.01), chest=(8, -6, 0))
    cackle = pose(ready, hips=(0, -.040, -.03), hips_r=(10, -8, 0), spine=(4, 0, 0), look=(-26, 6, 8), hand_R=(.56, -.20, .52), point_R=(.10, .95, .30),
                  hand_L=(.46, -.34, .46))
    base = keys(3.2, [(0, {}), (.10, {}, "stop"), (.16, left, "stop"), (.30, left, "stop"), (.37, right, "stop"), (.50, right, "stop"), (.60, cackle, "stop"),
                      (.86, cackle, "stop"), (1, {})], base=ready, loop=True)

    def life(t):
        laugh = pulse(t, .56, .90)
        ha = laugh * wave(t, 16)
        twitch = pulse(t, .20, .25) - pulse(t, .42, .46)
        return dict(hips=(0, .006 * wave(t, 3) + .012 * ha, 0), chest=(-2.0 * wave(t, 3) - 3 * ha, 0, 0), head=(4 * ha + 5 * twitch, 0, 9 * twitch),
                    shrug_L=3 * wave(t, 3) + 11 * ha, shrug_R=3 * wave(t, 3) + 11 * ha, jaw=(24 * laugh + 6 * ha + 3 + 3 * wave(t, 3), 0, 0),
                    arm_R=(0, .02 * wave(t, 6) + .03 * ha, 0), arm_L=(0, .03 * ha, 0),
                    lids=(155 * (pulse(t, .02, .07) + pulse(t, .325, .375)) + 45 * laugh, 0, 0))
    return layer(base, life)


def scamper(ready):
    """A lolloping gallop: both feet slap down one after the other, then a bound with the cleaver waved overhead."""
    stance, lead = .20, .17
    reach = STRIDE * stance / 2

    def foot(t):
        t %= 1.0
        if t < stance:
            u = t / stance
            return (0, 0, .02 + reach - 2 * reach * u), -16 * (1 - smoothstep(0, .3, u)) + 40 * smoothstep(.45, 1, u)
        u = (t - stance) / (1 - stance)
        z = .02 - reach + 2 * reach * smoothstep(.20, .92, u) - .12 * sin(pi * min(1, u * 2))
        return (0, .20 * sin(pi * u ** .8) ** 1.1, z), 40 + 30 * sin(pi * min(1, u * 1.7)) - 56 * smoothstep(.4, 1, u)

    def posed(t):
        (fl, tl), (fr, tr) = foot(t), foot(t - lead)
        up = -cos(2 * pi * (t - .19))           # one bound per loop, lowest between the two footfalls
        rock = cos(2 * pi * (t - .04))          # nose down on landing, up at take-off
        shake = wave(t, 2, .1)
        return pose(ready, hips=(0, -.050 + .070 * up, .02), hips_r=(26 + 9 * rock, -12 + 6 * wave(t, 1, .1), 4 * wave(t, 1, .2)),
                    spine=(12 + 5 * rock, 4, 0), chest=(6 + 3 * rock, 6, 0), look=(-14 + 6 * wave(t, 1, -.1), -3, 5 * wave(t, 1, .3)), jaw=(16 + 8 * up, 0, 0),
                    hand_R=(.56 + .05 * shake, .74 + .10 * up, .30 + .08 * rock), bend_R=(1, -.4, .1), point_R=(.16 + .18 * shake, .92, -.10 + .30 * rock),
                    knuckle_R=(0, .3, 1), hand_L=(.52, -.48 - .12 * up, .50 - .22 * rock), bend_L=(1, .35, -.45),
                    foot_L=(.02 + fl[0], fl[1], fl[2]), toe_L=tl, foot_R=(.02 + fr[0], fr[1], fr[2]), toe_R=tr, splay_L=12, splay_R=12,
                    shrug_L=6 * up, shrug_R=10)
    return Clip(.41, posed, True, travel=STRIDE)


def chop(ready):
    """Leaps up with the cleaver behind its head and comes down on the target with everything it has."""
    crouch = pose(ready, hips=(0, -.12, -.05), hips_r=(20, -20, 0), chest=(8, -14, 0), look=(-6, 6, 0), hand_R=(.62, .10, -.10), point_R=(.3, .8, -.5),
                  knuckle_R=(0, .5, .8), hand_L=(.40, -.30, .62), jaw=(6, 0, 0))
    leap = pose(ready, root=(0, .15, .02), hips=(0, -.02, 0), hips_r=(-4, -26, 0), spine=(-10, -6, 0), chest=(-10, -12, 0), look=(4, 4, -6), jaw=(32, 0, 0),
                hand_R=(.34, .82, .02), bend_R=(1, .2, .2), point_R=(.05, .30, -.95), knuckle_R=(0, .95, .3), hand_L=(.80, .10, .40),
                foot_L=(.06, .07, .10), foot_R=(.06, .11, -.14), toe_L=20, toe_R=45)
    land = pose(ready, hips=(0, -.13, .12), hips_r=(38, 14, 0), spine=(20, 6, 0), chest=(14, 10, 0), look=(4, -4, 8), jaw=(26, 0, 0),
                hand_R=(.10, -.16, .90), bend_R=(1, .3, -.2), point_R=(-.12, -.10, .98), knuckle_R=(0, -1, -.1), hand_L=(.80, .0, -.30),
                foot_L=(.07, 0, .24), foot_R=(.07, 0, -.10), toe_R=26)
    stuck = pose(land, hips=(0, -.14, .11), look=(-4, -4, -6), jaw=(10, 0, 0))
    return keys(.74, [(0, {}), (.18, crouch, "stop"), (.38, leap, "stop"), (.54, land, "hit"), (.70, stuck, "stop"), (1, {}, "stop")], base=ready, impact=.54)


def hack(ready):
    """A flat, two-footed side swipe with the whole body thrown round after the blade."""
    wind = pose(ready, hips=(-.03, -.10, -.03), hips_r=(12, -46, 0), spine=(8, -20, 0), chest=(4, -22, 0), look=(4, -8, -10), jaw=(8, 0, 0),
                hand_R=(.86, -.06, -.40), bend_R=(.3, .4, -1), point_R=(.55, .45, -.70), knuckle_R=(.8, 0, .5), hand_L=(.10, -.34, .74),
                foot_L=(.05, 0, .12), foot_R=(.08, 0, -.12))
    swipe = pose(ready, hips=(.03, -.11, .10), hips_r=(20, 30, 0), spine=(10, 14, 0), chest=(6, 16, 0), look=(4, 6, 10), jaw=(32, 0, 0),
                 hand_R=(-.02, -.26, .92), bend_R=(1, .4, .1), point_R=(-.45, -.10, .88), knuckle_R=(-.9, -.1, -.4), hand_L=(.86, -.20, -.36),
                 foot_L=(.07, 0, .22), foot_R=(.07, 0, -.13), toe_R=24)
    past = pose(swipe, hips_r=(18, 54, 0), chest=(6, 24, 0), look=(6, 14, 14), hand_R=(-.62, -.24, .52), point_R=(-.92, .05, -.35), knuckle_R=(-.3, 0, -.9),
                jaw=(18, 0, 0))
    return keys(.68, [(0, {}), (.32, wind, "stop"), (.52, swipe, "hit"), (.66, past, "stop"), (1, {}, "stop")], base=ready, impact=.52)


def flinch(ready):
    """Yelps, ducks behind the shield and hops back on one foot."""
    ouch = pose(ready, root=(0, .05, -.06), hips=(0, -.04, -.06), hips_r=(-12, 18, 6), spine=(-8, 8, 0), chest=(-4, 10, 0), look=(-24, -18, 16), jaw=(34, 0, 0),
                hand_L=(.30, .02, .60), hand_R=(.92, .06, .10), point_R=(.7, .7, .1), foot_L=(.08, .10, .18), toe_L=-20, shrug_L=16, shrug_R=16)
    return keys(.36, [(0, {}), (.30, ouch, "stop"), (1, {}, "stop")], base=ready)


def die(rig, ready):
    """Spins round, topples backwards with its feet in the air, kicks once and is still."""
    leg = rig.leg_len
    reel = pose(ready, root=(0, .06, -.04), root_r=(-10, 40, 0), hips_r=(-14, 0, 8), spine=(-10, 0, 0), chest=(-8, 0, 0), look=(-30, 0, 14), jaw=(34, 0, 0),
                hand_R=(.90, .40, .10), hand_L=(.90, .30, .20), foot_L=(.08, .08, .10), foot_R=(.05, .02, 0))
    lie = dict(root=(0, .11, -leg * .7), root_r=(-84, 26, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(4, 0, 0), chest=(4, 4, 0), head=(6, 30, 0),
               jaw=(26, 0, 0), lids=(155, 0, 0),
               arm_R=(.90, .36, -.36), arm_L=(.72, -.40, .10), aim_R=(.60, .80, .02), edge_R=(.8, -.6, 0), free=1.0, foot_L=(.15, .03, -.04), foot_R=(.12, .12, .02),
               toe_L=10, toe_R=25, splay_L=40, splay_R=40)
    kick = dict(lie, lids=(0, 0, 0), foot_L=(.14, .24, .34), foot_R=(.12, .20, .40), root_r=(-92, 26, 0), head=(20, 20, 0))
    return keys(1.05, [(0, {}), (.24, reel), (.52, kick, "hit"), (.64, dict(kick, foot_L=(.14, .16, .22)), "stop"), (.74, dict(kick, foot_R=(.12, .14, .22))),
                       (.90, lie, "stop"), (1, lie, "stop")], base=ready)
