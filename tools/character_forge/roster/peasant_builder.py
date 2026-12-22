"""Builder: a broad, grizzled mason-carpenter with a broken nose. Stained headcloth, faded grey-blue shirt with torn sleeves,
scorched and plastered leather apron, belt of tools, rough timbers on the back and a chipped iron sledge."""
from math import cos, exp, pi, radians, sin

from mathutils import Vector
import numpy as np

from body import ARM, HEAD, LEG, along, arm, belt, boot, hand, head, head_point, head_space, leg, neck, pouch, robe
from kit import M, Sculpt, mix, ragged, rough, smoothstep, tint, turn
from rig import Humanoid, chain, hurt, idle, keys, run
from roster._commonfolk import (SKULL, Surface, after, both_hands, cut_away, fall_front, hem, keep_above, lining, noise, over_shoulder, place, ramp, rope,
                                sleeve, strap, swing_free, trunk, wisps)

SKIN, BEARD, GREY = M.skin("#cb966e"), M.fur("#5a4a3c"), M.fur("#a59b8c")
CLOTH, SHIRT, LINEN, TROUSERS = M.cloth("#dccba6"), M.cloth("#99a2a6"), M.cloth("#b8ab90"), M.cloth("#7c6e5b")
APRON, STRAP, BOOT = M.leather("#b98a58"), M.leather("#513822"), M.leather("#775e42")
IRON, STEEL, BRASS, LEAD = M.metal("#55595b"), M.metal("#8b9195"), M.metal("#8d6d3a"), M.metal("#4f5458")
WOOD, TIMBER, BARK, CORD = M.wood("#8b6a45"), M.wood("#b08a5a"), M.hide("#5b4835"), M.cloth("#a58f62")
SPINE = chain("hips", "spine", "chest", soft=.06)


def sledge(s, bone):
    """A mason's hammer: iron block with mushroomed, chipped faces on a sweat-dark ash haft."""
    s.limb([((0, 0, -.20), (.020, .024)), ((0, 0, -.15), (.016, .019)), ((0, .003, .05), (.0155, .019)), ((0, -.003, .30), (.016, .019)), ((0, .002, .55), (.0165, .020)), ((0, 0, .795), (.017, .022))],
           WOOD, bone, sides=8, front=(0, 1, 0), dent=(.002, .05), paint=lambda p, c: tint(c, .66 + .42 * smoothstep(.10, .38, abs(p[2]))))
    for i in range(3):
        s.ring((0, 0, .615 + .012 * i), (.019, .023), .005, STRAP, bone, rot=(90 + 5 * (i % 2), 0, 0), sides=8, tube=3)
    faces = [(-.150, .046), (-.143, .062), (-.118, .066), (-.092, .056), (-.045, .054), (0, .057), (.045, .054), (.092, .056), (.120, .067), (.145, .063), (.152, .046)]
    s.limb([((0, y, .72), (k, k * 1.04)) for y, k in faces], IRON, bone, sides=16, square=7, front=(0, 0, 1), crease=26, dent=(.0034, .030), edge=1.3,
           paint=lambda p, c: mix(c, STEEL, smoothstep(.135, .152, abs(p[1])) * .6))
    s.box((.004, .002, .793), (.024, .034, .018), tint(WOOD, 1.3), bone, bevel=.003, rot=(0, 0, 14))


def headcloth(s, rig):
    """A square of old linen pulled over the skull and knotted at the nape, brown with sweat along the brow."""
    with head_space(s), s.at((0, .205, 0), rot=(-13, 0, 0)):
        def cloth(a, t):
            pull = max(0, -cos(a))                          # everything gathers towards the knot
            return 1 + .030 * pull * cos(13 * a) * (1 - .6 * t) + .018 * cos(3 * a + 7 * t) + .012 * sin(8 * a + 4 * t) * (1 - t)
        rows = [(-.034, .147, (.146, .168)), (-.026, .158, (.158, .180)), (.006, .162, (.162, .184)), (.016, .153, (.152, .174)), (.052, .152, (.150, .172)), (.086, .140, (.138, .160)),
                (.118, .112, (.110, .132)), (.140, .072, (.070, .086)), (.149, .010, .010)]
        s.body(rows, CLOTH, "head", sides=30, square=2.2, shape=cloth, crease=50, dent=(.005, .05), dirt=.6,
               paint=lambda p, c: mix(tint(c, 1 + .16 * rough(p, .05)), "#5e4a30", .75 * smoothstep(.055, -.02, p[1] + .02 * rough(p, .04, 2))), lift=lambda a, t: -.022 * max(0, -cos(a)) ** 2 * (1 - t) ** 3)
        s.limb([((-.026, -.040, -.176), (.022, .018)), ((0, -.034, -.196), (.034, .027)), ((.030, -.044, -.180), (.020, .017))], CLOTH, "head", sides=8, dent=(.006, .025), dirt=1.3)
    root = head_point(s, (0, .140, -.215))
    for name, k, ln in (("tail.a", -1, .17), ("tail.b", 1, .11)):
        pts = [root + Vector((.008 * k, 0, 0)), root + Vector((.026 * k, -ln * .5, -.020)), root + Vector((.040 * k, -ln, -.026))]
        a, b = rig.dangle(name, "head", pts, stiff=.45, drag=.8, limit=(-10, 70))
        s.sheet(lambda u, v, pts=pts, k=k: pts[0].lerp(pts[2], v) + Vector(((u - .5) * (.022 + .048 * v), .022 * ragged(u, 5, k) * v, .010 * cos(u * 5) * v)), 5, 4, .005, CLOTH,
                chain(a, b, soft=.03), dent=(.003, .03), dirt=1.3)


def whiskers(s):
    """Coarse beard, brown going grey towards the chin and full of stone dust: overlapping rows of locks and a moustache over the lip."""
    def edge(a):
        return .052 + .105 * smoothstep(18, 88, abs(a))
    with head_space(s):
        s.sheet(lambda u, v: SKULL.at(-98 + 196 * u, (edge(-98 + 196 * u) - .012) * (1 - v) - .045 * v, .001 + .015 * v), 14, 3, .010, tint(BEARD, .8), "head", crease=70, ao=.5, grain="y")
        cut_away(s.parts[-1:], lining())
        for row in range(3):
            n = 19 - 4 * row
            for grey in (0, 1):
                strands = []
                for i in range(grey, n, 2):
                    a = (2 * (i + .5) / n - 1) * (104 - 16 * row) + 5 * (noise(i, row) - .5)
                    jaw = max(0, cos(radians(a))) ** 2
                    y = edge(a) + .010 * noise(i, row + 9) - .036 * row
                    strands.append((a, y, y - (.050 + .046 * jaw + .035 * noise(i, row + 5)), .008 + .016 * jaw))
                wisps(s, strands, mix(BEARD, GREY, .55 * grey + .15 * row), width=.025, seed=row * 7 + grey, vary=.5)
        for k in (-1, 1):
            for i in range(5):
                x, y = .003 + .0095 * i, .081 - .0022 * i
                s.limb([((x * k, y, .149 - .0015 * i), (.006, .008)), (((x + .012) * k, y - .014, .151 - .004 * i), (.0095, .009)), (((x + .021 + .003 * i) * k, y - .030 - .007 * i, .143 - .008 * i), (.002, .002))],
                       mix(BEARD, GREY, .25 + .5 * noise(i, k)), "head", sides=4, grain="y", crease=75, ao=.4)


def broken_nose(part, rig):
    """Push the bridge of the nose sideways and the tip back the other way."""
    x, y, z = ((part["pos"] - np.array(rig["head"])) / np.array(HEAD)).T
    part["pos"][:, 0] += HEAD[0] * (z > .11) * np.exp(-(x / .026) ** 2) * (.0125 * np.exp(-((y - .134) / .017) ** 2) - .0060 * np.exp(-((y - .104) / .013) ** 2))


def timbers(s, bone):
    """A squared beam, a sawn plank and a pole with the bark still on, roped together. Upright here, tilted by the pose, so the grain runs true."""
    def pale(p, c):
        return mix(tint(c, 1 + .14 * rough((p[0] * 6, p[1], p[2] * 6), .08)), "#4b3a28", .45 * smoothstep(.10, .5, rough(p, .13, 4)))
    s.limb([((-.072, -.50, 0), (.043, .036)), ((-.074, -.18, .003), (.046, .038)), ((-.070, .16, -.002), (.044, .036)), ((-.072, .42, 0), (.046, .038)), ((-.070, .56, 0), (.042, .034))], TIMBER, bone,
           sides=12, square=7, crease=30, cuts=0, dent=(.0050, .07), paint=pale, cap_color=M.wood("#b3946a"), dirt=.7)
    n = 7

    def plank(u, v):
        end = .020 * ragged(u, 6, 2) * (v > .9) - .045 * (u > .7) * (v < .05)
        return .018 + .105 * (u - .5) + .042, -.43 + .90 * v - end, -.014 + .006 * sin(5 * v)
    s.sheet(plank, n, 5, .026, tint(TIMBER, .84), bone, paint=pale, dent=(.003, .06), dirt=.8, crease=40)
    s.limb([((.020, -.34, -.052), .024), ((.014, -.05, -.056), .027), ((.022, .22, -.054), .025), ((.014, .50, -.050), .021)], BARK, bone, sides=8, dent=(.006, .04), cap_color=M.wood("#b3946a"), crease=50)
    for y, lean in ((-.20, .012), (.24, -.014)):
        for k in (0, 1):
            loop = [(-.004 + .126 * sin(a), y + .014 * k + lean * sin(a), -.018 + (.066 if cos(a) < 0 else .062) * cos(a)) for a in (2 * pi * (i + .5) / 10 for i in range(10))]
            rope(s, loop, .0075, CORD, bone, closed=True, twist=45)


def build():
    rig = Humanoid(leg=.93, torso=1.02, arm=1.0, shoulders=1.12, hips=1.10, neck=.8)
    r = rig
    tool = r.add("tool", "hand.R", r.grip("R"))
    load = r.add("load", "chest", (0, r["chest"].y + .060, -.205))
    s = Sculpt(rig)
    hips, c, n = r["hips"].y, r["chest"].y, r["neck"].y

    # Shirt to the thigh, faded nearly grey, open at the neck.
    leg(s, TROUSERS, radius=.078, ankle=.052)
    skin = trunk(s, SHIRT, chest=.194, waist=.180, hips=.172, depth=.134, belly=.040, neck=.070, dent=(.004, .07))
    first = len(s.parts)
    robe(s, SHIRT, hem=.55, waist=(.180, .156), flare=(.222, .202), folds=9, depth=.060, torn=.070, notches=15, sides=32, dent=(.005, .09))
    swing_free(s, first)
    neck(s, SKIN, .064)
    s.sheet(lambda u, v: skin.at((u - .5) * (8 + 58 * v), c + .115 + (n + .002 - c - .115) * v, .004), 5, 3, .006, SKIN, "chest")
    for k in (-1, 1):
        s.sheet(lambda u, v, k=k: skin.at(k * (3 + 29 * v + (13 + 14 * v) * u), c + .115 + (n - .006 - c - .115) * v - .026 * u, .013 + .010 * sin(pi * u)), 3, 4, .009, tint(SHIRT, 1.1), "chest",
                dent=(.004, .04))

    # Apron of one hide: burnt at the bottom, splashed with plaster, cut by slipped chisels, a corner gone.
    def used(p, col):
        col = tint(col, 1 + .20 * rough(p, .07))
        col = mix(col, "#cfc6b4", .80 * smoothstep(.20, .55, rough(p, .055, 2) - .4 * abs(p[0] - .05)))
        return mix(col, "#17110c", .92 * smoothstep(.53 + .05 * rough(p, .05, 5), .41, p[1] - .30 * max(0, -p[0])))

    def bib(u, v):
        half = 47 - 17 * smoothstep(.35, 1, v)
        return skin.at((u - .5) * 2 * half, hips + .045 + (c + .108 - .012 * sin(pi * u) - hips - .045) * v, .014 + .003 * sin(9 * u + 4 * v))
    s.sheet(bib, 12, 7, .012, APRON, SPINE, paint=used, dent=(.003, .06), fade=(.95, 1.05))
    cut_away(s.parts[-1:], lining())
    front = Surface([(hips + .08, .184, .174), (.40, .222, .226)])

    def lap(u, v):
        a = (u - .5) * 2 * (62 + 6 * v)
        torn = (.030 * ragged(u, 7, 3) + .085 * smoothstep(.80, 1, u)) * smoothstep(.6, 1, v)
        return front.at(a, hips + .07 + (.385 - hips - .07) * v + torn, .012 + .016 * v * cos(radians(a) * 5 + .6))
    s.sheet(lap, 18, 9, .012, APRON, hem(), paint=used, dent=(.004, .07), fade=(.88, 1.05))
    for u0, v0, u1, v1 in ((.24, .30, .33, .58), (.60, .52, .69, .40), (.74, .55, .79, .84)):        # slashes from a slipped edge
        s.limb([(lap(u, v) + Vector((sin(u * 2 - 1), 0, cos(u * 2 - 1))) * .006, (w, .003)) for u, v, w in ((u0, v0, .001), ((u0 + u1) / 2, (v0 + v1) / 2, .005), (u1, v1, .001))],
               M.leather("#3a2618"), hem(), sides=4)
    s.sheet(lambda u, v: front.at(-26 + u * 44, .690 - .120 * v - .012 * sin(pi * u) * (1 - v), .028 + .012 * sin(pi * v)), 6, 3, .010, tint(APRON, .82), hem(), paint=used, dent=(.003, .05))
    s.limb([((-.045, .640, .232), (.010, .007)), ((-.040, .745, .238), (.012, .008)), ((-.041, .752, .238), (.003, .003))], WOOD, hem(), sides=6)       # a chisel and a folded rule in the pocket
    s.box((.020, .700, .240), (.026, .090, .009), M.wood("#a88a55"), hem(), bevel=.002, rot=(0, 0, 7))
    for k in (-1, 1):
        strap(s, skin, STRAP, [(28 * k, c + .085), *over_shoulder(r, k, x=.112, front=.126, back=.130), (180, c + .02), (180 + 70 * k, hips + .09)], width=.030, thick=.008, lift=.012)
        s.ball(skin.at(29 * k, c + .083, .024), .0105, BRASS, "chest", sides=6, rows=4)

    # Tool belt: three chisels on the right, nail pouch, plumb line and hatchet loop on the left.
    belt(s, STRAP, y=hips + .056, size=(.196, .196), height=.050, thick=.010, buckle=BRASS)
    pouch(s, "#6b4526", (.200, hips - .012, .080), size=(.095, .105, .055), rot=(4, 66, 5), button=None)
    for i in range(7):
        x, z = .205 + .020 * noise(i), .060 + .045 * noise(i, 1)
        s.limb([((x, hips + .030, z), .0028), ((x + .020 * (noise(i, 2) - .3), hips + .060 + .016 * noise(i, 3), z + .03 * (noise(i, 4) - .5)), .0028), ((x + .021 * (noise(i, 2) - .3), hips + .063 + .016 * noise(i, 3), z + .03 * (noise(i, 4) - .5)), .0065)],
               IRON, "hips", sides=5)
    line = [Vector((.212, hips + .050, -.045)), Vector((.222, hips - .085, -.050)), Vector((.224, hips - .165, -.052))]
    plumb = r.dangle("plumb", "hips", [line[0], line[2]], stiff=.25, drag=.4, limit=(-15, 50))[0]
    s.limb([(p, .0032) for p in line], CORD, plumb, sides=4)
    s.lathe([(.004, 0), (.014, -.008), (.0165, -.030), (.012, -.050), (.001, -.082)], LEAD, plumb, center=tuple(line[2]), sides=8, dent=(.0015, .02))
    s.ring((.214, hips + .022, -.045), (.012, .020), .006, CORD, "hips", rot=(0, 0, 90), sides=10, tube=4)
    for i, (z, wide, long) in enumerate(((.085, .013, .115), (.038, .019, .090), (-.014, .009, .130))):
        x = -.208 - .004 * i
        s.box((x, hips + .040, z), (.022, .046, .040), tint(STRAP, 1.3), "hips", bevel=.004, rot=(0, 8 * i - 8, 0))
        s.limb([((x - .004, hips + .128 - .010 * i, z), .010), ((x - .004, hips + .118 - .010 * i, z), .0145), ((x - .004, hips + .080, z), .012), ((x - .004, hips + .045, z), .010)], tint(WOOD, 1 - .12 * i), "hips", sides=7,
               dent=(.0015, .02))
        s.limb([((x - .005, hips + .040, z), (.005, .008)), ((x - .010, hips + .035 - long, z + .003), (.0025, wide))], STEEL, "hips", sides=4, square=4)

    # Arms like fence posts: the left sleeve rolled, the right one ripped off below the shoulder seam.
    burly = lambda a, t: 1 + .055 * cos(2 * a + .5) * sin(pi * t) + .035 * cos(5 * a + 1)         # noqa: E731
    hairy = lambda p, col: mix(tint(col, 1 + .08 * rough(p, .04)), "#9a5a40", .25)                # noqa: E731
    for which, start in (("L", .8), ("R", .40)):
        arm(s, SKIN, radius=.060, start=start, wrist=.044, shape=burly, paint=hairy, which=which)
    sleeve(s, SHIRT, radius=.066, end=1.04, which="L", dent=(.004, .06), crease=70)
    sleeve(s, SHIRT, radius=.069, end=.62, which="R", dent=(.004, .06), crease=70, lift=lambda a, t: -(.030 * (sin(3 * a) > 0) + .055 * ragged(a / (2 * pi), 6, 3)) * smoothstep(.93, 1, t))
    a, b = along(r, ARM, .92), along(r, ARM, 1.10)
    s.limb([(a, .064), (a.lerp(b, .12), .073), (a.lerp(b, .5), .076), (a.lerp(b, .88), .072), (b, .060)], tint(SHIRT, .92), "arm.L", sides=14, dent=(.006, .035), cap_color=tint(SHIRT, .4))
    with s.arm_space("forearm.L", "R"):
        s.ring((0, -.205, 0), .044, .008, STRAP, "forearm.L", sides=12, tube=5, height=.046, dent=(.002, .03))
    hand(s, SKIN, size=1.0)
    with s.side("R"):
        s.ball(r["hand.L"], .042, SKIN, "hand.L", sides=10, rows=6)
    with s.arm_space("forearm.L", "L"):                     # a rag wound over a smashed thumb, up past the wrist
        s.sheet(lambda u, v: ((.044 + .004 * v + .003 * sin(20 * u)) * sin(8 * pi * u), -.150 - .085 * u - .030 * v, (.046 + .004 * v) * cos(8 * pi * u)), 36, 1, .005, LINEN, "forearm.L", dent=(.002, .03), dirt=1.3)
    with s.held("L"):
        s.sheet(lambda u, v: (.004 + (.050 + .003 * v) * sin(6 * pi * u + 1), .044 - .050 * u - .026 * v, .004 + (.059 + .003 * v) * cos(6 * pi * u + 1)), 26, 1, .005, LINEN, "hand.L", dent=(.002, .03), dirt=1.3)

    boot(s, BOOT, top=.24, shaft=.063, width=.062, length=.25, toe=1.0, sole="#2c1f15")
    with s.side("LR"):
        for t, k in ((1.62, .073), (1.88, .061)):
            q = along(r, LEG, t)
            s.ring((q.x, q.y, q.z), k, .005, STRAP, "shin.L", height=.020, sides=12, tube=4, rot=(4, 0, 5))
    with s.at(r[load], rot=(-3, 0, 0)):
        timbers(s, load)
    strap(s, skin, STRAP, [*reversed(over_shoulder(r, -1, x=.140, front=.126, back=.150)), (-6, c + .02), (40, hips + .15), (84, hips + .11), (140, hips + .13)], width=.036, lift=.030, buckle=(BRASS, .60))

    face = len(s.parts)
    head(s, tint(SKIN, 1.14), eyes="#2b2016", brow=mix(BEARD, GREY, .35), wide=1.04, jaw=1.06, nose=1.32, ears=1.15, eye_size=.84, age=1.1, gaunt=.25, stubble=.9, frown=.55, weather=1.3, dirt=.4,
         scar=((-.040, .150), (.034, .122), .010))
    broken_nose(s.parts[face], r)
    top, nape = head_point(s, (0, .272, 0)).y, head_point(s, (0, .170, 0)).y
    cut_away(s.parts[face:face + 1], lambda p, _: p[1] > top or p[2] < -.02 and p[1] > nape)
    for part in s.parts[face:]:
        part["ao"] *= .5
    with head_space(s):
        wisps(s, [(a, .215, .055 - .045 * noise(a, 1), .006) for a in range(98, 266, 12)], mix(BEARD, GREY, .25), width=.026, vary=.8, seed=3)
    whiskers(s)
    headcloth(s, rig)
    with s.held("R"):
        sledge(s, tool)
    return dict(sculpt=s, height=rig.height, stride=2.6, clips=motion(rig))


def motion(rig):
    # Leaning on the hammer, both fists on the end of the haft, admiring the work.
    rig.stance = dict(hips=(0, -.020, -.02), hips_r=(-3, 0, 0), spine=(3, 0, 0), chest=(4, 0, 0), head=(-3, 0, 0),
                      arm_R=(-.36, -.80, .58), elbow_R=(1, -.1, -.3), aim_R=(0, -.99, .04), edge_R=(.25, .1, 1),
                      arm_L=(-.30, -.50, .66), elbow_L=(1, -.3, -.3), foot_L=(.07, 0, .03), foot_R=(.07, 0, -.02), splay_L=24, splay_R=24, shrug_L=-9, shrug_R=-9, load=(0, 0, 27))
    front = dict(hips=(0, -.085, .06), hips_r=(10, 6, 0), spine=(10, 4, 0), chest=(9, 6, 0), head=(-14, -8, 0), arm_R=(-.24, -.24, .82), elbow_R=(1, -.4, -.1),
                 aim_R=(-.06, .14, .99), edge_R=(0, -1, 0), foot_L=(.07, 0, .22), foot_R=(.08, 0, -.17), toe_R=14)
    bounce = dict(front, hips=(0, -.070, .04), spine=(7, 2, 0), chest=(5, 4, 0), arm_R=(-.22, -.22, .78), aim_R=(-.04, .32, .95))
    low = dict(hips=(-.03, -.060, -.02), hips_r=(6, -20, 0), spine=(8, -10, 0), chest=(6, -16, 0), head=(-8, 34, 0), arm_R=(.26, -.90, .12), elbow_R=(1, .1, -.6),
               aim_R=(.16, -.72, -.62), edge_R=(0, .62, -.78), foot_L=(.07, 0, .20), foot_R=(.08, 0, -.16))
    back = dict(hips=(-.04, -.015, -.07), hips_r=(-7, -26, 0), spine=(-8, -12, 0), chest=(-10, -16, 5), head=(10, 38, 0), arm_R=(.56, .16, -.46), elbow_R=(1, .1, -.3),
                aim_R=(.35, .55, -.75), edge_R=(0, .75, .6), foot_L=(.07, 0, .20), foot_R=(.08, 0, -.16))
    high = dict(hips=(-.01, .015, -.02), hips_r=(-6, -10, 0), spine=(-9, -4, 0), chest=(-12, -6, 0), head=(14, 12, 0), arm_R=(.02, .74, .16), elbow_R=(1, .1, .3),
                aim_R=(.05, .55, -.83), edge_R=(0, .83, .55), foot_L=(.07, 0, .20), foot_R=(.08, 0, -.16), toe_R=16, toe_L=6)
    # The hammer swings right round: down past the leg, up behind, over the top.
    work = keys(.95, [(0, bounce), (.14, low), (.29, back), (.42, high), (.56, front, "hit"), (.70, bounce, "stop"), (.80, bounce)], base=rig.stance, loop=True, impact=.56)
    regrip = lambda t: 1 - ramp(.02, .10)(t) * ramp(.42, .32)(t)         # noqa: E731
    lift = dict(low, arm_R=(.05, -.45, .55), aim_R=(.35, -.35, .86), edge_R=(-.3, -.9, 0), hips_r=(2, -14, 0), chest=(2, -8, 0), head=(-2, 20, 0))
    slam = keys(.84, [(0, {}), (.16, lift), (.38, high, "stop"), (.55, front, "hit"), (.68, bounce, "stop"), (1, {}, "stop")], base=rig.stance, impact=.55)
    trot = dict(hips=(0, -.02, 0), hips_r=(0, 0, 0), spine=(0, 0, 0), chest=(0, 0, 0), head=(0, 0, 0), aim_R=(.12, .16, .98), edge_R=(0, -1, .1), foot_L=(.035, 0, 0), foot_R=(.035, 0, 0))
    after.rig = rig

    def choke_up(p, t):
        p.move("tool", (0, 0, -.40))                    # carried by the neck of the haft, head just ahead of the fist

    def drop(p, t):
        place(p, "tool", (-.55, .064, .35), (turn(0, -28, 0) @ turn(0, 0, -60)).to_quaternion(), ramp(.02, .46)(t))
        keep_above(p, "tool", [(0, 0, .80), (0, 0, -.20)], .06)
    return {
        "idle": after(both_hands(rig, idle(rig, seconds=3.2, breath=.8, sway=.6, look=22), -.105), lambda p, t: keep_above(p, "tool", [(0, 0, .80)], .004, rest=True)),
        "walk": after(run(rig, trot, stride=2.6, seconds=.46, bob=.055, lean=14, arms=.30, twist=13, lift=.26, width=.0, swing_R=.42, carry_L=(.28, -.76, .12), carry_R=(.26, -.84, .14)), choke_up),
        "work": both_hands(rig, work, -.15, hold=regrip),
        "attack": both_hands(rig, slam, -.12),
        "hurt": both_hands(rig, hurt(rig, power=.8), -.105),
        "dead": after(fall_front(rig, height=.185, **{"skirt.F": (26, 0, 0)}), drop),
    }
