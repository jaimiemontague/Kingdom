"""Demon Overlord: a horned, bat-winged crimson giant split by lava cracks, in jagged obsidian, with a burning greatsword."""
from math import cos, pi, sin

from mathutils import Vector

from body import ARM, LEG, along, head_space
from kit import Sculpt, mix, spline
from rig import Clip, _add, chain, keys, skirt, wave
from roster._demon import (EXTRA, FINGERS, HAND, HEAD, POINT, Overlord, Web, crack, horn, jagged, orb, shard, staged, wing_line,
                           wing_point)

SKIN, SKIN_LIGHT, SKIN_DARK = "#ad2722", "#cc3d2b", "#741a20"
HIDE, HIDE_LIGHT = "#57454f", "#84707a"
OBSIDIAN, EDGE = "#4b4662", "#a39bbd"
HOT, HOTTER, CORE = "#ff6a14", "#ffae2a", "#ffe98a"
HORN = ("#54382e", "#a07850", "#e6cd9c", "#fff0cf")
GOLD, BONE, CLOTH, CLOTH_DARK = "#dd9f36", "#eadbb6", "#5d3488", "#38205a"
WEB = ("#38121f", "#541722", "#7a1f24", "#b0391f", "#ee7a26")
BLACK = "#1c1214"
STRIDE = 2.1            # metres per walk loop
HIT = 13 / 23           # both blows land exactly on a baked frame


def build():
    rig = Overlord()
    s = Sculpt(rig)
    flesh(s)
    head(s)
    legs(s)
    armour(s)
    shackle(s)
    wings(s)
    tail(s)
    with s.held("R"):
        greatsword(s)
    return dict(sculpt=s, height=rig.height, stride=STRIDE, clips=clips(rig))


# ------------------------------------------------------------------------- body
def flesh(s):
    spine = chain("hips", "spine", "chest", soft=.08)
    start = len(s.parts)
    s.body([(.98, .16, .13), (1.05, .215, (.165, .175)), (1.15, .230, (.170, .180)), (1.27, .215, (.160, .165), 0, -.005), (1.39, .255, (.185, .190), 0, -.01),
            (1.51, .325, (.225, .230), 0, -.02), (1.63, .372, (.235, .250), 0, -.02), (1.73, .355, (.205, .250), 0, -.02), (1.81, .250, (.160, .205), 0, -.01),
            (1.89, .120, .120, 0, .03)],
           [SKIN_DARK, SKIN_DARK, SKIN_DARK, SKIN], spine, sides=18, square=2.3, crease=60, fade=(.78, 1.12))
    with s.side("LR"):
        orb(s, (.168, 1.625, .135), (.172, .112, .102), SKIN_LIGHT, "chest", rot=(-14, 16, 10), sides=12, rows=7)
        s.limb([((.05, 1.90, .00), (.075, .10)), ((.20, 1.835, -.02), (.080, .115)), ((.36, 1.775, -.02), (.06, .10))], SKIN, "chest", sides=8, crease=60)
        orb(s, (.27, 1.50, -.02), (.085, .20, .15), SKIN, "chest", rot=(0, 0, -16))
    torso = s.parts[start:]
    # Belly: cooled crust plates with the fire showing between them.
    orb(s, (0, 1.325, .080), (.150, .225, .118), HOT, spine, sides=10, rows=7, glow=1, ao=0)
    for i, (y, w, h) in enumerate(((1.463, .085, .050), (1.355, .078, .050), (1.253, .070, .047), (1.166, .060, .034))):
        with s.side("LR"):
            orb(s, (w * 1.06, y, .150 - .005 * i), (w, h, .066), mix(SKIN_DARK, HIDE, .6), spine, rot=(-8 + 6 * i, 26, 4), sides=8, rows=5, square=2.8)
    paths = [[(9, 1.60), (24, 1.67), (34, 1.62), (58, 1.68)], [(24, 1.67), (31, 1.75)], [(-10, 1.61), (-22, 1.56), (-44, 1.61), (-60, 1.55)],
             [(-22, 1.57), (-27, 1.68), (-38, 1.74)], [(62, 1.46), (80, 1.38), (74, 1.28)], [(-66, 1.42), (-84, 1.34), (-78, 1.24)],
             [(151, 1.70), (164, 1.58), (150, 1.46), (161, 1.34)], [(-148, 1.68), (-163, 1.56), (-150, 1.42)]]
    for i, path in enumerate(paths):
        crack(s, torso, path, .019, "chest" if path[0][1] > 1.5 else spine, seed=i + 3)
    # Molten heart: a cut gem in an obsidian claw setting.
    gem = Vector((0, 1.625, .215))
    orb(s, gem, (.080, .100, .030), OBSIDIAN, "chest", sides=6, rows=4, crease=15)
    orb(s, gem + Vector((0, 0, .022)), (.052, .072, .040), HOTTER, "chest", sides=6, rows=4, crease=15, glow=.75, ao=0)
    orb(s, gem + Vector((0, .006, .046)), (.026, .038, .024), CORE, "chest", sides=6, rows=4, crease=15, glow=1, ao=0)
    for a, ln in ((0, .16), (62, .11), (118, .10), (180, .18), (-118, .10), (-62, .11)):
        d = Vector((sin(a * pi / 180), cos(a * pi / 180), 0))
        shard(s, gem + d * .055 + Vector((0, 0, .012)), gem + d * ln + Vector((0, 0, .030)), .026, "chest", OBSIDIAN, EDGE)
    # Spine shards between the wings.
    for i, (y, z, r) in enumerate(((1.90, -.085, .10), (1.80, -.20, .16), (1.67, -.27, .18), (1.53, -.255, .16), (1.39, -.20, .12), (1.26, -.165, .09))):
        shard(s, (0, y - .03, z + .05), (0, y + r * .75, z - r), .052 - .003 * i, spine if y < 1.6 else "chest", OBSIDIAN, EDGE, flat=.7)

    with s.side("LR"):
        start = len(s.parts)
        burnt = mix(SKIN_DARK, HIDE, .5)
        rows = ((0, .125), (.16, .140), (.45, .122), (.80, .088), (1.0, .082), (1.2, .104), (1.45, .098), (2.0, .062))
        s.limb([(along(s.rig, ARM, t), r) for t, r in rows], [SKIN, SKIN, SKIN, SKIN_DARK, burnt, HIDE], chain(*ARM, soft=.07), sides=10, crease=60)
    upper = s.parts[start:]
    with s.arm_space("arm.L"):
        orb(s, (-.010, -.20, .050), (.080, .115, .075), SKIN_LIGHT, "arm.L")
        orb(s, (.030, -.19, -.045), (.075, .130, .075), SKIN, "arm.L")
        crack(s, upper, [(30, -.14), (52, -.21), (24, -.27), (38, -.33)], .017, "arm.L", seed=21)
        crack(s, upper, [(140, -.16), (165, -.24), (140, -.31)], .016, "arm.L", seed=22)
    talons(s, "R", [((.034, .004), .0155), ((.032, -.030), .0170), ((-.004, -.046), .0160), ((-.037, -.022), .0140)], [(-.036, .004), (-.040, .032)], 0,
           [((.016, .036, .034), .019), ((-.016, .032, .058), .0170), ((-.042, .008, .050), .0140)], (-.044, -.022, .036))
    talons(s, "L", [((.012, -.026), .0165), ((.022, -.062), .0155), ((.006, -.094), .0135), ((-.022, -.108), .0105)], [(-.044, -.116), (-.066, -.106)], .9,
           [((.006, .026, .040), .019), ((-.012, .012, .074), .0165), ((-.034, -.008, .088), .0125)], (-.064, -.046, .084))
    with s.held("L"), s.at(scale=HAND):
        orb(s, (-.012, .010, .002), (.012, .028, .030), HOT, "hand.L", sides=6, rows=4, glow=1, ao=0)


def talons(s, side, finger, nail, fan, thumb, thumb_nail):
    """A clawed hand. finger: ((x, y), radius) root to tip; fan spreads the four of them; the palm faces -X."""
    with s.held(side), s.at(scale=HAND):
        s.box((.012, .010, 0), (.040, .090, .096), HIDE, "hand.L", bevel=.013, crease=60)
        for i in range(4):
            z = -.039 + .026 * i
            at = lambda q, t: (q[0], q[1], z + z * fan * t)         # noqa: E731,B023
            s.limb([(at(q, k / 3), r) for k, (q, r) in enumerate(finger)], HIDE, "hand.L", sides=6, crease=60)
            s.limb([(at(finger[-1][0], 1), .0105), (at(nail[0], 1.05), .008), (at(nail[1], 1.1), POINT)], BONE, "hand.L", sides=5)
            q, r = finger[1]
            s.box((q[0] + .008, q[1], z * (1 + fan / 3)), (.022, .026, .022), OBSIDIAN, "hand.L", bevel=0, taper=(.6, .7))
        s.limb(thumb, HIDE, "hand.L", sides=6, crease=60)
        s.limb([(thumb[-1][0], .0115), (thumb_nail, POINT)], BONE, "hand.L", sides=5)


def head(s):
    s.limb([((0, 1.80, .01), (.125, .125)), ((0, 1.90, .05), (.108, .108)), (s.rig["head"] + Vector((0, .06, .0)), (.105, .11))], SKIN,
           chain("chest", "neck", "head", soft=.05), sides=10)
    start = len(s.parts)
    with head_space(s, HEAD):
        s.body([(.050, .092, (.128, .100)), (.080, .122, (.150, .125)), (.115, .146, (.146, .145)), (.155, .150, (.124, .158)), (.215, .160, (.156, .165)),
                (.265, .150, (.148, .162)), (.315, .110, (.102, .128)), (.348, POINT, POINT)], [SKIN_DARK, SKIN], "head", sides=16, square=2.25, crease=60)
        # Flat snout, brow and cheekbones, all pulled into a scowl.
        s.limb([((0, .212, .148), (.018, .018)), ((0, .165, .164), (.022, .026)), ((0, .120, .180), (.040, .030)), ((0, .088, .166), (.030, .014))], SKIN_LIGHT, "head", sides=6, crease=35)
        with s.side("LR"):
            s.limb([((.012, .108, .204), (.004, .006)), ((.022, .118, .200), (.007, .006)), ((.034, .128, .184), (.003, .005))], BLACK, "head", sides=4)
            s.limb([((.004, .186, .172), (.018, .022)), ((.060, .206, .170), (.028, .030)), ((.115, .242, .132), (.026, .028)), ((.164, .285, .060), POINT)],
                   HIDE, "head", sides=6, front=(0, 1, 0), crease=30)
            orb(s, (.062, .160, .118), (.046, .031, .030), BLACK, "head", rot=(0, 18, -18), rows=4)
            orb(s, (.062, .162, .134), (.041, .0225, .018), HOT, "head", rot=(0, 20, -22), rows=4, glow=1, ao=0)
            orb(s, (.064, .162, .142), (.029, .0140, .016), CORE, "head", rot=(0, 20, -22), rows=4, glow=1, ao=0)
            s.limb([((.046, .116, .154), (.016, .014)), ((.100, .122, .120), (.027, .024)), ((.146, .146, .030), POINT)], SKIN_LIGHT, "head", sides=6, crease=40)
            # Bat ears.
            s.limb([((.140, .150, -.02), (.018, .042)), ((.205, .175, -.055), (.014, .046)), ((.290, .218, -.120), POINT)], SKIN, "head", sides=6, crease=30)
            s.limb([((.156, .154, -.010), (.010, .022)), ((.206, .176, -.040), (.010, .024)), ((.250, .198, -.080), POINT)], SKIN_DARK, "head", sides=4, crease=30)
            for x, z, ln in ((.022, .158, .026), (.056, .148, .054), (.082, .122, .028)):
                s.limb([((x, .068, z), .0125), ((x * 1.03, .068 - ln * .55, z + .003), .008), ((x, .068 - ln, z - .004), POINT)], BONE, "head", sides=4)
        orb(s, (0, .035, .050), (.088, .050, .085), HOT, "head", glow=1, ao=0)
        # Hinged jaw with tusks and a beard of spikes.
        s.body([(-.068, .034, .022, 0, .100), (-.050, .060, (.050, .050), 0, .080), (-.018, .092, (.080, .080), 0, .062), (.016, .112, (.088, .100), 0, .052),
                (.030, .108, (.078, .100), 0, .050)], [SKIN_DARK, SKIN, SKIN, SKIN_DARK], "jaw", sides=14, square=2.3, crease=60, cap_color=HOTTER)
        with s.side("LR"):
            s.limb([((.076, .010, .112), .018), ((.094, .046, .134), .0155), ((.092, .092, .142), .010), ((.080, .126, .136), POINT)], BONE, "jaw", sides=5)
            s.limb([((.032, .022, .134), .011), ((.034, .060, .139), POINT)], BONE, "jaw", sides=4)
            shard(s, (.050, -.045, .096), (.062, -.130, .122), .022, "jaw", HIDE, HIDE_LIGHT)
            shard(s, (.086, -.010, .050), (.128, -.090, .062), .022, "jaw", HIDE, HIDE_LIGHT)
        shard(s, (0, -.050, .100), (0, -.180, .150), .028, "jaw", HIDE, HIDE_LIGHT)
        # Crown of obsidian shards set in gold around one molten gem.
        with s.at((0, .278, -.006), rot=(-9, 0, 0)):
            s.ring((0, 0, 0), (.146, .158), .015, GOLD, "head", height=.044, sides=14, tube=4)
            for a, ln, r in ((0, .20, .036), (32, .125, .028), (-32, .125, .028), (66, .080, .024), (-66, .080, .024), (138, .10, .028), (180, .13, .030), (-138, .10, .028)):
                x, z = sin(a * pi / 180), cos(a * pi / 180)
                shard(s, (.150 * x, -.005, .162 * z), (.172 * x, ln, .186 * z), r, "head", OBSIDIAN, EDGE, flat=.75, front=(x, 0, z))
            orb(s, (0, .030, .188), (.026, .040, .022), HOTTER, "head", sides=6, rows=4, glow=.8, ao=0, crease=15)
        with s.side("LR"):
            horn(s, [(.105, .265, -.010), (.215, .335, -.050), (.330, .350, -.085), (.420, .430, -.060), (.445, .560, .000), (.400, .680, .050), (.325, .745, .075)],
                 [.066, .068, .062, .054, .042, .026, .003], HORN, "head")
            horn(s, [(.135, .185, -.040), (.215, .165, -.090), (.262, .085, -.075), (.252, .015, .000), (.208, .000, .075), (.180, .040, .118)],
                 [.036, .037, .032, .025, .016, .002], HORN[:3], "head", per=3, sides=6)


def shackle(s):
    """The broken chain it was once bound with, still swinging from the left wrist."""
    r = s.rig
    pts = [r["hand.L"].lerp(r["forearm.L"], .10) + Vector((0, -.095 - .085 * i, -.02)) for i in range(5)]
    names = r.dangle("chain", "forearm.L", pts, stiff=.10, drag=.6, limit=(-85, 85), damp=.90)
    for i, name in enumerate(names):
        with s.at(pts[i].lerp(pts[i + 1], .5), rot=(0, 25 + 90 * (i % 2), 0)), s.at(rot=(90, 0, 0)):
            s.ring((0, 0, 0), (.030, .052), .011, EDGE if i % 2 else GOLD, name, sides=8, tube=3)
    shard(s, pts[-1] + Vector((0, .01, 0)), pts[-1] + Vector((.02, -.10, 0)), .024, names[-1], OBSIDIAN, EDGE)


def legs(s):
    r = s.rig
    joints = (*LEG, "hoof.L")
    back = Vector((0, 0, -.025))
    with s.side("LR"):
        start = len(s.parts)
        rows = [((.135, 1.13, -.01), .140), ((.170, 1.05, 0), (.160, .175)), (along(r, joints, .30), (.162, .175)), (along(r, joints, .65), (.138, .150)),
                (along(r, joints, .95), (.105, .108)), (along(r, joints, 1.18) + back, (.106, .122)), (along(r, joints, 1.42) + back, (.094, .104)),
                (along(r, joints, 1.78), (.068, .074)), (along(r, joints, 2.0), (.068, .078)), (along(r, joints, 2.35), (.058, .062)), (along(r, joints, 3.0), (.074, .076))]
        s.limb(rows, [SKIN_DARK, SKIN, SKIN, SKIN_DARK, mix(SKIN_DARK, HIDE, .5), HIDE], chain("hips", *joints, soft=.06), sides=10, crease=60)
        limb = s.parts[start:start + 1]
        with s.at(r["thigh.L"], rot=(-18, 0, 10)):
            crack(s, limb, [(38, -.06), (62, -.14), (40, -.21), (58, -.29)], .018, "thigh.L", seed=31)
            crack(s, limb, [(150, -.08), (125, -.17), (145, -.26)], .017, "thigh.L", seed=32)
        with s.at(r["shin.L"], rot=(40, 0, 5)):
            crack(s, limb, [(70, -.10), (98, -.20), (72, -.31)], .015, "shin.L", center=(0, 0, -.02), reach=.3, seed=33)
            crack(s, limb, [(180, -.08), (155, -.17), (178, -.27)], .015, "shin.L", center=(0, 0, -.02), reach=.3, seed=34)
        h = r["hoof.L"]
        # Cloven hoof with an ember in the cleft, and a ruff of shards over it.
        for k in (-1, 1):
            s.body([(.002, .053, .116, h.x + .040 * k, h.z + .038), (.046, .049, .098, h.x + .037 * k, h.z + .028), (.110, .040, .064, h.x + .028 * k, h.z)],
                   [EDGE, OBSIDIAN], "hoof.L", sides=8, square=2.4, crease=35, cap_color=BLACK)
        s.box((h.x, .050, h.z + .060), (.018, .078, .130), HOT, "hoof.L", bevel=0, glow=1, ao=0)
        for a in (180, 120, 60, 0, -60, -120):
            x, z = sin(a * pi / 180), cos(a * pi / 180)
            shard(s, (h.x + .056 * x, .170, h.z + .056 * z), (h.x + .118 * x, .060, h.z + .120 * z), .034, "foot.L", HIDE, HIDE_LIGHT, front=(x, 0, z))


def armour(s):
    r = s.rig
    # Belt with a horned skull, loincloth and hip plates.
    s.ring((0, 1.145, 0), (.240, .190), .018, BLACK, "hips", height=.080, sides=16, tube=4)
    for y in (1.106, 1.184):
        s.ring((0, y, 0), (.248, .198), .013, GOLD, "hips", sides=16, tube=4)
    orb(s, (0, 1.160, .222), (.066, .060, .044), BONE, "hips", sides=10, rows=6)
    s.box((0, 1.106, .234), (.062, .042, .040), BONE, "hips", bevel=.010, taper=(1.25, 1.1))
    s.box((0, 1.114, .2555), (.007, .024, .004), BLACK, "hips", bevel=0)
    with s.side("LR"):
        orb(s, (.026, 1.160, .254), (.018, .016, .014), HOT, "hips", rot=(0, 0, -18), sides=6, rows=4, glow=1, ao=0)
        s.limb([((.050, 1.182, .212), .018), ((.110, 1.196, .206), .016), ((.146, 1.234, .206), .011), ((.150, 1.284, .212), POINT)], HORN[1], "hips", sides=5)
        s.box((.016, 1.110, .2555), (.007, .022, .004), BLACK, "hips", bevel=0)
    for z, w, drop, front in ((1, .125, .62, .190), (-1, .140, .58, .184)):
        def cloth(u, v, z=z, w=w, drop=drop, front=front):
            a = (u - .5) * 2
            rag = .085 * v * abs(sin(3.2 * a + .6 * z)) + .10 * v * abs(a)
            return (a * w * (1 + .22 * v), 1.125 - drop * v + rag, z * (front + .080 * v ** .8 - .035 * a * a + .016 * v * cos(a * 4.6)))
        s.sheet(cloth, 8, 5, .014, [CLOTH, CLOTH_DARK], skirt(), colors=lambda u, v: int(v > .80 or abs(u - .5) > .40), fade=(.75, 1.1), ao=.6)
        s.limb([(cloth(i / 8, 1.0), .010) for i in range(9)], HOT, skirt(), sides=3, glow=1, ao=0)
    with s.at((0, .86, .262), rot=(5, 0, 0)):
        for k in (-1, 1):
            s.plate([(0, .080), (.018 * k, .02), (.064 * k, .060), (.054 * k, -.010), (.020 * k, -.040), (0, -.090)], .012, GOLD, skirt(), bevel=0)
    with s.side("LR"):
        for i, (yaw, ln, y) in enumerate(((52, .30, 1.115), (92, .36, 1.110), (134, .28, 1.115))):
            with s.at((0, y, 0), rot=(0, yaw, 0)), s.at((0, 0, .226 + .014 * (i == 1)), rot=(-16, 0, 0)):
                s.plate([(-.078, .03), (.078, .03), (.086, -.10), (0, -ln), (-.086, -.10)], .028, OBSIDIAN, skirt(), bevel=.010, crease=20)
                s.plate([(-.014, 0), (.014, 0), (0, -ln * .72)], .010, GOLD, skirt(), at=(0, 0, .018), bevel=0)

    # Shoulder plates, their spikes and the ember line under the rim.
    with s.arm_space("arm.L"):
        for i in range(3):
            k, y = 1 - .10 * i, .015 - .085 * i
            rows = [(-.070, 1.06), (-.048, 1.02), (.060, .90), (.130, .52), (.155, .06)][:5 if i == 0 else 3]
            s.body([(y + a, .178 * k * b, .186 * k * b, .022, 0) for a, b in rows], [EDGE, OBSIDIAN], "pad.L", sides=14, crease=18, shape=jagged(7, .11, .13 * i), cap_color=BLACK)
            if i < 2:
                s.ring((.022, y - .078, 0), (.150 * k, .156 * k), .013, HOT, "pad.L", sides=12, tube=3, glow=1, ao=0)
        for base, tip, thick in (((.085, .105, .0), (.260, .350, -.02), .066), ((.060, .115, .085), (.155, .285, .150), .048), ((.060, .115, -.085), (.155, .290, -.155), .048),
                                 ((.165, .035, .045), (.335, .130, .085), .048), ((.165, .035, -.055), (.330, .125, -.115), .044)):
            shard(s, base, tip, thick, "pad.L", OBSIDIAN, EDGE, sides=5)
    # Vambrace: bladed fins and a glowing seam.
    ln = (r["hand.L"] - r["forearm.L"]).length
    with s.arm_space("forearm.L"):
        s.body([(-.040, .122, .122), (-.062, .124, .124), (-ln * .50, .110, .110), (-ln * .88, .088, .088), (-ln * .97, .096, .096)], [EDGE, OBSIDIAN, OBSIDIAN, GOLD], "forearm.L",
               sides=10, crease=18, cap_color=BLACK)
        for y, reach in ((-.080, .150), (-.165, .130), (-.245, .095)):
            shard(s, (.085, y - .02, -.02), (.085 + reach, y + .115, -.080), .046, "forearm.L", OBSIDIAN, EDGE, flat=.55)
        s.limb([((.040, -.075, .114), (.007, .010)), ((.056, -.150, .100), (.016, .012)), ((.036, -.215, .096), (.014, .012)), ((.044, -.285, .080), POINT)], HOT, "forearm.L", sides=4, glow=1, ao=0)
    # Knee spikes and shin guards.
    knee, hock = r["shin.L"], r["foot.L"]
    down, out = (hock - knee).normalized(), Vector((0, .42, .91))
    with s.side("LR"):
        for t, w, d in ((.02, .112, .060), (.20, .100, .056), (.38, .086, .048)):
            q = knee + down * .43 * t
            s.limb([(q + out * (.040 + d) + Vector((0, .085, 0)), (.022, .010)), (q + out * (.058 + d), (w, .040)), (q + down * .10 + out * (.046 + d), (w * .92, .036)),
                    (q + down * .20 + out * (.030 + d), (.012, .010))], [EDGE, OBSIDIAN, OBSIDIAN], "shin.L", sides=6, front=tuple(out), crease=18, cap_color=OBSIDIAN)
        shard(s, knee + out * .095, knee + out * .23 + Vector((.015, .12, 0)), .052, "shin.L", OBSIDIAN, EDGE, sides=5)
        shard(s, hock + Vector((0, .01, -.04)), hock + Vector((.005, .11, -.20)), .044, "foot.L", OBSIDIAN, EDGE)


def wings(s):
    """Five membrane panels per wing hung on an arm, four fingers and an elbow rib."""
    line = lambda name: lambda v: wing_point(wing_line(name, v))        # noqa: E731
    flank = lambda v: Vector((.10 - .02 * v, 1.70 - .55 * v, -.215 + .045 * v))   # noqa: E731
    panels = [(line(a), line(b), f"wing_{a}.L", f"wing_{b}.L", .17) for a, b in zip(FINGERS, FINGERS[1:])]
    panels += [(line("f4"), line("rib"), "wing_f4.L", "wing_rib.L", .13), (line("rib"), flank, "wing_rib.L", "chest", .10)]
    out = Vector((0, 0, .012))
    with s.side("LR"):
        for a, b, ja, jb, scallop in panels:
            web = Web(a, b, ja, jb, scallop=scallop)
            s.sheet(web.point, web.nu, web.nv, .012, list(WEB), web, colors=lambda u, v: min(4, int(v * 5)), ao=.5)
            if jb != "chest":
                s.limb([(web.point(i / 4, 1.0), .011) for i in range(5)], HOT, web, sides=3, glow=.9, ao=0)
        elbow, wrist = wing_point(wing_line("up", 1)) + out, wing_point(wing_line("fore", 1)) + out
        orb(s, wing_point((-.01, .01)) + Vector((0, 0, .035)), (.110, .125, .095), SKIN, "wing.L", rot=(0, 0, -34), sides=8, rows=6)
        s.tube([wing_point(wing_line("up", v)) + out for v in (-.15, .12, .45, .75, 1)], [.030, .072, .058, .046, .052], SKIN, "wing.L", per=1, sides=8, crease=70)
        s.tube([wing_point(wing_line("fore", v)) + out for v in (0, .35, .75, 1)], [.050, .054, .038, .046], SKIN, "wing_fore.L", per=1, sides=8, crease=70)
        orb(s, elbow, (.060, .060, .055), SKIN_LIGHT, "wing_fore.L", sides=8, rows=5)
        orb(s, wrist, (.056, .056, .052), SKIN_LIGHT, "wing_fore.L", sides=8, rows=5)
        for name, thick in (("f1", .033), ("f2", .029), ("f3", .026), ("f4", .024), ("rib", .022)):
            pts = [wing_point(wing_line(name, v)) + out for v in (0, .2, .42, .64, .84, 1.0)]
            tip = pts[-1] + (pts[-1] - pts[-2]).normalized() * .10
            s.limb([(q, thick * k) for q, k in zip(pts, (1, .80, .86, .60, .46, .40))] + [(tip, POINT)], [SKIN_DARK] * 5 + [BONE], f"wing_{name}.L", sides=5, crease=60)
        s.limb([(wrist + Vector((-.01, .02, .01)), .036), (wrist + Vector((-.02, .13, .05)), .030), (wrist + Vector((0, .21, .12)), .017), (wrist + Vector((.03, .25, .20)), POINT)],
               BONE, "wing_fore.L", sides=6)
        s.limb([(wrist + Vector((.02, .01, .01)), .022), (wrist + Vector((.07, .08, .04)), .016), (wrist + Vector((.11, .11, .10)), POINT)], BONE, "wing_fore.L", sides=5)


def tail(s):
    pts = [(0, 1.03, -.16), (0, .90, -.40), (0, .70, -.62), (0, .50, -.86), (0, .40, -1.12), (0, .44, -1.38), (0, .58, -1.60)]
    names = s.rig.dangle("tail", "tail", pts, stiff=.80, drag=.35, limit=(-45, 45), damp=.86)
    bend = chain("hips", *names, soft=.09)
    burnt = mix(SKIN_DARK, HIDE, .5)
    s.tube([(0, 1.08, -.06), *pts], [.135, .120, .096, .078, .062, .049, .038, .030], [SKIN] * 8 + [SKIN_DARK] * 2 + [burnt] * 2 + [HIDE], bend, per=2, sides=8, crease=60)
    path = spline(pts, 2)
    for i in range(1, len(path) - 2):
        p, d = Vector(path[i]), (Vector(path[i + 1]) - Vector(path[i - 1])).normalized()
        up = Vector((0, 1, 0)) - d * d.y
        k = 1 - i / len(path) * .55
        shard(s, p + up * .05 * k, p + up * (.07 + .17 * k) - d * .06 * k, .052 * k, bend, OBSIDIAN, EDGE, flat=.6)
    end, d = Vector(pts[-1]), (Vector(pts[-1]) - Vector(pts[-2])).normalized()
    up = Vector((1, 0, 0)).cross(d)
    for k in (-1, 1):
        shard(s, end - d * .03, end + Vector((.17 * k, 0, 0)) - d * .07, .036, names[-1], OBSIDIAN, EDGE)
    shard(s, end - d * .02, end + d * .30, .072, names[-1], OBSIDIAN, EDGE, flat=1.3, front=tuple(up))
    orb(s, end + d * .02, (.050, .056, .050), HOT, names[-1], sides=6, rows=4, glow=1, ao=0)


def greatsword(s):
    """Obsidian slab wrapped in fire. Built in held space: blade along +Z, cutting edge towards -Y."""
    b, start, ln = "hand.L", .175, 1.24
    s.limb([((0, 0, -.20), .024), ((0, 0, .13), .023)], BLACK, b, sides=6, front=(0, 1, 0))
    for z in (-.165, .085):
        s.limb([((0, 0, z - .012), .030), ((0, 0, z + .012), .030)], GOLD, b, sides=6, front=(0, 1, 0))
    shard(s, (0, 0, -.195), (0, 0, -.330), .044, b, OBSIDIAN, EDGE, sides=5, front=(0, 1, 0))
    for k in (-1, 1):
        s.limb([((0, .0, .145), (.042, .050)), ((0, .11 * k, .135), (.036, .040)), ((0, .20 * k, .165), (.026, .028)), ((0, .275 * k, .255), POINT)], [OBSIDIAN, OBSIDIAN, EDGE], b, sides=6,
               front=(0, 0, 1), crease=15)
        shard(s, (0, .10 * k, .13), (0, .16 * k, .03), .028, b, OBSIDIAN, EDGE)
        orb(s, (.036 * k, 0, .145), (.020, .036, .036), CORE, b, sides=6, rows=4, glow=.9, ao=0, crease=15)

    def outline(half, grow, tip):
        up, down = [], []
        for i in range(8):
            t = i / 8.6
            wavy = half * (1 + .10 * t + grow * (1 if i % 2 else -1)) * (1 if t < .72 else 1 - (t - .72) * 2.6)
            up.append((start + ln * t, wavy))
            down.append((start + ln * t + .03, -wavy))
        return up + [(start + ln * tip, 0)] + down[::-1]
    with s.at(rot=(0, -90, 0)):
        s.plate(outline(.118, .14, 1.12), .018, HOT, b, bevel=0, glow=1, ao=0)
        s.plate(outline(.094, .12, 1.05), .030, HOTTER, b, bevel=0, glow=1, ao=0)
        s.plate(outline(.068, .10, .98), .056, OBSIDIAN, b, bevel=.012, crease=18)
        for i in range(4):
            x = start + .14 + .20 * i
            s.plate([(x, -.030), (x + .055, .004), (x + .11, -.022), (x + .062, .030)], .066, HOT, b, bevel=0, glow=1, ao=0)
    # Tongues of flame, each on its own joint so the fire never holds still.
    for i, (z, side, size) in enumerate(((.34, 1, .8), (.56, -1, .8), (.74, 1, 1.0), (.96, -1, .9), (1.12, 1, 1.0), (1.32, 0, 1.1))):
        name = s.rig.add(f"flame{i}.R", "hand.R", s.rig.held_point((0, .09 * side, z)))
        for grow, thick, color in ((1.0, .016, [HOT, HOT, "#ff4a10"]), (.58, .024, [CORE, HOTTER, HOTTER])):
            pts = [(0, .07 * side, z - .06), (0, (.11 + .05 * size * grow) * side, z + .03), (0, (.11 + .085 * size * grow) * side, z + .13 * size),
                   (0, (.09 + .080 * size * grow) * side, z + (.13 + .15 * grow) * size)]
            s.limb([(q, (w * size * grow + POINT, thick * (w > 0) + POINT)) for q, w in zip(pts, (.030, .058, .040, 0))], color, name[:-1] + "L", sides=5, front=(1, 0, 0),
                   glow=1, ao=0, crease=60)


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
    return {"idle": staged(rig, Clip(3.2, breathe), 6), "walk": staged(rig, stomp(ready), 2), "attack": staged(rig, cleave(ready), 2), "attack2": staged(rig, slam(ready), 2),
            "hurt": staged(rig, recoil(ready), 1), "dead": staged(rig, collapse(ready), 3)}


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
