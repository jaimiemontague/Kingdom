"""Cleric: a calm forest priest. Brown stitched hood with antlers and oak leaves, leaf mantle, leather over teal, and a root staff cradling jade."""
from math import cos, pi, sin

from mathutils import Vector

from body import along, belt, boot, bracer, hand, head_space, robe, torso, ARM, LEG
from kit import Sculpt, mix, smoothstep, tint
from rig import Humanoid, chain, hurt, idle, keys, run, skirt, solve
from roster._mystics import cowl, drape, fist, flask, leaf, leaf_ring, motes, open_hand, reach, refine, settle, swirl, veil

HOOD, HOOD_TRIM, THREAD, VINE = "#a8662f", "#d8924a", "#f0d49a", "#e6a858"
TEAL, DEEP_TEAL, WEAVE = "#2fa59b", "#1a5a5a", "#a4dcb4"
LEATHER, LEATHER_EDGE, GLOVE = "#85502b", "#cd8743", "#9c6a42"
ANTLER, ANTLER_TIP, ROOT = "#c08a4e", "#ffdc8a", "#86592f"
SKIN, SHADOW = "#9a6440", "#1c120c"
JADE, JADE_LIGHT, DEEP_JADE, BRONZE = "#25b58a", "#8ce8c0", "#0f7a62", "#c98a45"
LEAVES = [("#b8cf44", "#8aa533"), ("#dcd658", "#b0ae40"), ("#9bba3e", "#74922e"), ("#efc552", "#c5993c"), ("#c9d64c", "#9cac39")]
SKIRT = dict(top=.91, hem=.185, waist=.140, flare=.252, margin=.034)          # the outermost skirt, for the cloth to clear the legs


def build():
    rig = Humanoid(shoulders=1.0, arm=1.03, torso=1.03, neck=1.05)
    rig.stance = dict(
        hips=(0, -.010, 0), hips_r=(0, 5, 0), spine=(1, 0, 0), chest=(0, 2, 0), head=(5, -4, 0),
        arm_R=(.42, -.38, .52), elbow_R=(.8, -.6, -.7), aim_R=(.04, 1, .02), edge_R=(-.2, -.1, 1),
        arm_L=(-.06, -.34, .47), elbow_L=(1, -.7, -.1), aim_L=(0, 1, .12), edge_L=(-1, .18, -.12),
        foot_L=(.01, 0, .02), foot_R=(.01, 0, -.02), splay_L=14, splay_R=18)
    s = Sculpt(rig)
    r = rig
    rig.add("eyes", "head", r["head"] + Vector((0, .15, .13)))

    torso(s, LEATHER, chest=.174, waist=.148, neck=.045, colors=[LEATHER] * 7 + [SHADOW])
    with s.side("LR"):
        s.limb([(along(r, LEG, t), .044) for t in (1.25, 1.6, 1.92)], DEEP_TEAL, "shin.L", sides=8)
    boot(s, LEATHER, top=.20, shaft=.056, width=.056)
    _robes(s, r)
    _mantle(s, r)
    _head(s)
    hand(s, GLOVE, "R", size=1.08)
    open_hand(s, GLOVE, "L", size=1.10, curl=.55, spread=.5)

    ready = solve(rig, {})
    grip = fist(ready)
    lean = Vector((-.04, 1, .02)).normalized()
    _staff(s, below=grip.y / lean.y)
    return dict(sculpt=s, height=1.82, stride=2.9, clips=_clips(rig, grip, lean))


def _robes(s, r):
    h = r["hips"].y
    robe(s, TEAL, hem=.185, waist=(.152, .132), flare=(.262, .246), folds=9, depth=.07, trim=WEAVE, trim_height=.03, sides=32, cap_color=SHADOW)
    # Woven chevrons down the front and back of the teal.
    for z in (1, -1):
        for i in range(6):
            y = h - .19 - .076 * i
            f = .137 + .108 * ((h + .06 - y) / .72) ** .82
            for k in (-1, 1):
                s.limb([((0, y - .034, z * (f + .012)), (.013, .006)), ((.052 * k, y + .012, z * (f + .004)), (.013, .006))], WEAVE, skirt(), sides=4, front=(0, 0, z), crease=20)

    # Leather jerkin flaps with bright edges: long and pointed on the right, shorter on the left, one behind.
    def flap(a0, a1, length, point, grow=0.0):
        def cloth(u, v):
            u, v = (0, .13, .5, .87, 1)[round(u * 4)], (0, .45, .86, 1)[round(v * 3)]           # narrow edges
            a = (a0 + (a1 - a0) * u) * pi / 180
            drop = length + point * (1 - abs(2 * u - 1)) if grow == 0 else length + point * (u if grow > 0 else 1 - u)
            k = min(1, (drop * v + .02) / .72) ** .82
            rx, rz = .166 + .112 * k, .146 + .116 * k
            return rx * sin(a), h + .045 - drop * v, rz * cos(a)
        s.sheet(cloth, 4, 3, .014, [LEATHER, LEATHER_EDGE], skirt(), colors=lambda u, v: int(v > .67 or u < .25 or u > .75), fade=(.86, 1.08))
    flap(-88, -14, .24, .17, grow=-1)
    flap(14, 62, .20, .12, grow=1)
    flap(58, 112, .28, .10)
    flap(146, 214, .28, .14)
    flap(-134, -84, .26, .10)

    s.ring((0, h + .080, .004), (.164, .144), .012, LEATHER_EDGE, "hips", height=.036, sides=18, tube=4)
    belt(s, "#5a3018", y=h + .035, size=(.170, .150), height=.056, buckle=BRONZE)
    flask(s, (.070, h - .105, .205), "#4aa82c", light="#a6d860", glass="#bfd8b4", metal=BRONZE, size=1.15)

    # Herb pouch, stuffed with fern and lavender.
    with s.at((-.118, h - .085, .170), rot=(-8, -34, 0), scale=1.28):
        s.body([(-.075, .020, .018), (-.062, .046, .036), (-.020, .056, .044), (.022, .044, .034), (.036, .030, .024), (.050, .040, .032)],
               [LEATHER_EDGE] * 4 + [HOOD_TRIM], skirt(), sides=10, cap_color=SHADOW)
        s.ring((0, .036, 0), (.032, .026), .006, THREAD, skirt(), sides=10, tube=4)
        for i, (x, z, top, lean) in enumerate(((-.018, 0, .150, -.040), (.004, .010, .175, -.004), (.022, -.004, .145, .042), (-.004, -.012, .160, .018))):
            stem = [(x, .03, z), (x + lean * .4, .09, z), (x + lean, top, z + .01)]
            s.limb([(p, .004) for p in stem], "#5f7d2e", skirt(), sides=4)
            if i % 2:
                for j in range(3):
                    s.ball((x + lean * (.7 + .15 * j), top - .032 + .020 * j, z + .008), (.011 - .002 * j, .013, .011 - .002 * j), "#b490dc", skirt(), sides=5, rows=3)
            else:
                for j in range(3):
                    for k in (-1, 1):
                        y = .085 + .024 * j
                        s.box((x + lean * (y / top) + .014 * k, y + .006, z + .004), (.026, .010, .004), "#86a83a", skirt(), bevel=0, rot=(0, 0, 32 * k))

    # Teal sleeves, bloused above long laced bracers.
    puff = [(.06, .050), (.25, .068), (.55, .068), (.85, .072), (1.02, .076), (1.12, .060), (1.3, .044), (1.95, .036)]
    with s.side("LR"):
        s.limb([(along(r, ARM, t), w) for t, w in puff], TEAL, chain(*ARM, soft=.045), sides=12, shape=lambda a, t: 1 + .05 * cos(5 * a + 9 * t))
    bracer(s, LEATHER, start=.16, end=1.0, radius=.056, trim=LEATHER_EDGE)
    ln = (r["hand.L"] - r["forearm.L"]).length
    with s.arm_space("forearm.L"):
        s.body([(-ln * .13, .072, .074), (-ln * .22, .068, .070), (-ln * .32, .057, .058)], [LEATHER_EDGE, LEATHER], "forearm.L", sides=12, cap_color="#5a3018")
        for x0, y0, x1, y1 in ((0, -.95, 0, -.36), (0, -.80, .022, -.68), (0, -.66, -.022, -.54), (0, -.52, .020, -.42)):
            s.limb([((.062 - abs(x0) * .4, ln * y0, x0), .005), ((.066 - abs(x1) * .4, ln * y1, x1), .004)], HOOD_TRIM, "forearm.L", sides=4)


def _mantle(s, r):
    """Overlapping oak leaves over the shoulders, longer behind, where they hang as a short swinging cape."""
    n = r["neck"].y

    def shoulders(p):
        side = "arm.L" if p[0] >= 0 else "arm.R"
        return "chest", side, .7 * smoothstep(.12, .28, abs(p[0]))
    back = r.dangle("leaves", "chest", [(0, n - .10, -.17), (0, n - .34, -.215), (0, n - .56, -.245), (0, n - .76, -.262)], stiff=.42, drag=.75, limit=(-6, 48))
    hang = chain("chest", *back, soft=.05)
    s.sheet(lambda u, v: ((u - .5) * (.46 + .08 * v), n - .06 - .62 * v + .05 * abs(2 * u - 1), -.150 - .085 * v + .13 * abs(2 * u - 1) ** 2.2), 6, 4, .012, "#56692a", hang)
    for j, (y, count, half) in enumerate(((n - .575, 5, .215), (n - .455, 6, .235), (n - .335, 5, .215), (n - .215, 6, .215))):
        for i in range(count):
            u = 2 * i / (count - 1) - 1
            light, dark = LEAVES[(i * 2 + j) % len(LEAVES)]
            with s.at((half * u, y + .04 * abs(u), -.250 + .024 * j + .12 * abs(u) ** 2.2), rot=(-11, 180 - 34 * u, 7 * sin(3 * i + j))):
                leaf(s, .225, light, dark, hang, wide=.95)

    leaf_ring(s, y=n - .150, radii=(.292, .180), count=15, size=.205, tilt=18, colors=LEAVES, bone=shoulders, sag=.03, side_lift=.055, side_tilt=10)
    leaf_ring(s, y=n - .075, radii=(.232, .152), count=13, size=.195, tilt=34, colors=LEAVES[1:] + LEAVES[:1], bone=shoulders, start=.5, sag=.035, side_lift=.060, side_tilt=16)
    leaf_ring(s, y=n - .010, radii=(.148, .122), count=10, size=.170, tilt=44, colors=LEAVES[2:] + LEAVES[:2], bone=shoulders, sag=.045, side_lift=.025, side_tilt=26)
    cowl(s, HOOD, tint(HOOD, .55), spread=(.178, .162), drop=.105, front=.055, back=.04, trim=HOOD_TRIM, trim_width=.014, folds=5, depth=.05,
         opening=(.122, .088, .175), dip=-.016, rise=.12, dark=tint(HOOD, .5), bone="chest", sides=20)

    # Jade clasp in a bronze bezel, with twigs growing out of it.
    at = Vector((0, n - .105, .196))
    for k in (-1, 1):
        s.tube([at + Vector(q) for q in ((0, .01, -.010), (.060 * k, .030, .004), (.110 * k, .022, -.004), (.165 * k, .045, -.030))], [.011, .009, .007, .003], HOOD_TRIM, shoulders, per=2, sides=5)
        s.tube([at + Vector(q) for q in ((.070 * k, .030, .002), (.095 * k, .062, .004), (.128 * k, .078, -.010))], [.007, .006, .002], HOOD_TRIM, shoulders, per=2, sides=5)
        with s.at(at + Vector((.150 * k, .040, -.020)), rot=(-20, 30 * k, 70 * k)):
            leaf(s, .080, *LEAVES[3], shoulders)
    with s.at(at, rot=(-8, 0, 0)):
        s.ball((0, 0, 0), (.046, .058, .018), BRONZE, "chest", sides=14, rows=6)
        s.body([(-.043, .003, .004), (-.026, .027, .024), (.008, .034, .031), (.030, .023, .022), (.043, .003, .004)],
               [DEEP_JADE, JADE, mix(JADE, JADE_LIGHT, .5), JADE_LIGHT], "chest", sides=9, crease=14, glow=.55, ao=.1)


def _head(s):
    shell = veil(s, HOOD, tint(HOOD, .40), trim=HOOD_TRIM, width=.184, height=.212, front=.168, back=-.215, peak=.045, over=.045, low=142, chin=1.12, tuck=.09, slack=.05,
                 nu=16, nv=8, thickness=.020)
    with head_space(s):
        # A quiet face, darker the deeper it sits in the hood.
        s.body([(-.045, .050, .048), (-.020, .080, (.104, .066)), (.022, .110, (.128, .100)), (.070, .127, (.134, .128)), (.118, .138, (.137, .146)),
                (.160, .139, (.123, .150)), (.200, .143, (.139, .150)), (.250, .137, (.130, .140)), (.300, .110, (.10, .10)), (.326, .02, .02)],
               SKIN, "head", sides=16, square=2.2, crease=70, fade=(1.15, .35))
        s.limb([((0, .186, .126), (.010, .009)), ((0, .138, .150), (.016, .015)), ((0, .108, .160), (.022, .018)), ((0, .092, .137), (.014, .010))], tint(SKIN, .85), "head", sides=8)
        s.limb([((-.036, .058, .122), .003), ((-.018, .051, .132), .006), ((.018, .051, .132), .006), ((.036, .058, .122), .003)], tint(SKIN, .42), "head", sides=5, ao=.3)
        for k in (-1, 1):
            with s.at((.053 * k, .148, .127), rot=(0, 12 * k, 9 * k)):
                s.ball((0, 0, 0), (.030, .0135, .012), "#62c886", "eyes", sides=8, rows=6, glow=1, ao=0)
                s.ball((0, -.001, .006), (.018, .0080, .008), "#a4e2b0", "eyes", sides=8, rows=4, glow=1, ao=0)
            s.limb([((.022 * k, .186, .136), .007), ((.054 * k, .190, .134), .010), ((.092 * k, .172, .112), .006)], tint(SKIN, .40), "head", sides=6)
        # Stitched seam over the crown, and an embroidered vine along the hood's edge.
        seam = [Vector(shell(.5, v)) + Vector((0, .010, 0)) for v in (.12, .27, .42, .57, .70, .81, .90, .96)]
        s.tube(seam, .006, tint(HOOD, .55), "head", per=2, sides=5)
        for a, b in zip(seam, seam[1:]):
            m, up = a.lerp(b, .5), (b - a).normalized().cross(Vector((-1, 0, 0))).normalized()
            up = up if up.y > 0 else -up
            s.limb([(m + Vector((-.036, 0, 0)) - up * .008, .005), (m + up * .004, .007), (m + Vector((.036, 0, 0)) - up * .008, .005)], THREAD, "head", sides=5, front=tuple(up))
        for k in (-1, 1):
            edge = [Vector(shell(.5 + k * u, .20)) for u in (.10, .19, .28, .37)]
            mid = Vector((0, .15, 0))
            edge = [q + Vector((q.x, q.y - mid.y, 0)).normalized() * .011 for q in edge]
            s.tube(edge, .0065, VINE, "head", per=2, sides=5)
            for i, q in enumerate(edge[:3]):
                n = Vector((q.x, q.y - mid.y, 0)).normalized()
                along_ = (edge[i + 1] - q).normalized()
                for z in (-1, 1):
                    tip = q.lerp(edge[i + 1], .5) + Vector((0, 0, .032 * z)) + n * .004 + along_ * .014
                    s.limb([(q.lerp(edge[i + 1], .5), .003), (q.lerp(edge[i + 1], .5).lerp(tip, .6) + n * .004, .010), (tip, .002)], VINE, "head", sides=4)

        for k in (-1, 1):
            _antler(s, k)


def _antler(s, k):
    p = lambda x, y, z: ((x + .25 * max(0, x - .17)) * k, y, z)            # noqa: E731
    beam = [p(.105, .285, .005), p(.170, .335, .000), p(.232, .415, -.020), p(.262, .520, -.030), p(.245, .625, -.005), p(.215, .700, .030)]
    wide = [.038, .034, .031, .026, .018, .004]
    s.tube(beam, wide, [ANTLER] * 6 + [mix(ANTLER, ANTLER_TIP, .5)] * 2 + [ANTLER_TIP] * 2, "head", per=2, sides=7)
    for path, w in (([p(.180, .342, .000), p(.190, .395, .060), p(.175, .465, .095)], (.025, .020, .003)),
                    ([p(.236, .425, -.020), p(.310, .470, -.025), p(.348, .555, -.015)], (.024, .020, .003)),
                    ([p(.262, .535, -.030), p(.325, .600, -.045), p(.340, .680, -.030)], (.022, .017, .003))):
        s.tube(path, w, [ANTLER, mix(ANTLER, ANTLER_TIP, .4), ANTLER_TIP, ANTLER_TIP], "head", per=2, sides=6)
    s.lathe([(.040, -.012), (.047, 0), (.038, .014)], tint(ANTLER, .75), "head", center=p(.112, .290, .005), rot=(0, 0, -50 * k), sides=9)
    # Oak leaves tucked in at the root of the antler.
    for i, (dx, dy, dz, pitch, yaw, roll) in enumerate(((.135, .315, .050, -30, 34, 118), (.150, .285, .010, -14, 90, 60), (.128, .330, -.040, -30, 150, 100), (.150, .275, .060, -20, 40, 40))):
        light, dark = LEAVES[(i + (k > 0)) % len(LEAVES)]
        with s.at(p(dx, dy, dz), rot=(pitch, yaw * k, roll * k)):
            leaf(s, .120, light, dark, "head", wide=1.1)


def _staff(s, below):
    top = .60
    with s.held("R"):
        pts = [(.014 * sin(i * 1.9), .012 * cos(i * 2.3), -below + (below + top) * i / 8) for i in range(9)]
        s.tube(pts, [.018, .021, .018, .023, .019, .023, .021, .026, .030], ROOT, "hand.L", per=2, sides=8)
        s.tube([(.024 * sin(1.1 * i), .024 * cos(1.1 * i), .13 + .058 * i) for i in range(9)], [.006] + [.009] * 7 + [.004], "#6f8a2c", "hand.L", per=2, sides=5)
        s.limb([((0, 0, -.07), .027), ((0, 0, .07), .027)], LEATHER, "hand.L", sides=8, front=(0, 1, 0))
        orb = Vector((0, -.012, top + .135))
        # Roots spread, wrap the stone and curl over it like a crook.
        for i, (a, reachy) in enumerate(((.3, .27), (1.75, .20), (3.1, .24), (4.4, .17), (5.4, .13))):
            rows = [(.014, -.03), (.052, .030), (.086, .095), (.082, .155), (.055, .205), (.016, .235), (-.026, .225)]
            rows = [q for q in rows if q[1] <= reachy][:7]
            s.tube([(orb.x + w * cos(a + .12 * j), orb.y * min(1, j / 2) + w * sin(a + .12 * j), top + z) for j, (w, z) in enumerate(rows)],
                   [.023 - .0032 * j for j in range(len(rows) - 1)] + [.004], ROOT, "hand.L", per=2, sides=5)
        with s.at(orb, rot=(90, 0, 0)):
            s.body([(-.062 * cos(pi * i / 8), max(.001, .062 * sin(pi * i / 8)), max(.001, .062 * sin(pi * i / 8))) for i in range(9)],
                   [DEEP_JADE, DEEP_JADE, JADE, JADE, JADE, mix(JADE, JADE_LIGHT, .4), mix(JADE, JADE_LIGHT, .8), JADE_LIGHT], "hand.L", sides=12, crease=20, glow=.9, ao=.1)
        for (x, y, z), rot in (((.030, 0, top - .05), (-50, 90, 90)), ((-.028, 0, top - .10), (-50, -90, -90)), ((0, -.026, top - .02), (120, 0, 0))):
            with s.at((x, y, z), rot=rot):
                leaf(s, .105, *LEAVES[1], "hand.L")
    motes(s, orb, "#74da90", count=5, size=.021, long=1.8)


def _clips(rig, grip, lean):
    cloth = lambda clip, fix=None: refine(rig, clip, lambda p, t: (fix and fix(p, t), drape(p, **SKIRT)))                 # noqa: E731

    def planted(p, t):
        reach(p, "R", grip, lean, (.2, -.1, 1), p.world_rot("chest") @ Vector((-.8, -.6, -.7)))
        if .44 < t < .50:
            p.move("eyes", (0, 0, -.045))

    def offer(t):
        """Once in every slow breath the hand leaves the heart and opens, palm up."""
        u = smoothstep(.14, .38, t) * (1 - smoothstep(.62, .90, t))
        blend = lambda a, b: tuple(x + (y - x) * u for x, y in zip(a, b))                 # noqa: E731
        st = rig.stance
        return dict(arm_L=blend(st["arm_L"], (.20, -.40, .74)), edge_L=blend(st["edge_L"], (.25, .15, 1)), aim_L=blend(st["aim_L"], (.75, .75, .05)),
                    head=blend(st["head"], (8, 9, 3)))
    standing = cloth(idle(rig, seconds=4.6, breath=1.0, sway=1.0, extra=offer), planted)

    # A long, upright, unhurried lope, staff carried level like a shepherd's.
    lope = run(rig, dict(hips_r=(0, 0, 0), chest=(0, 0, 0), head=(2, 0, 0), aim_R=(-.06, .82, .58), edge_R=None, aim_L=None, foot_L=(.02, 0, 0), foot_R=(.02, 0, 0)),
               stride=2.9, lean=7, bob=.035, lift=.12, width=-.035, twist=8, arms=.30, swing_L=.8, swing_R=.45, carry_L=(.26, -.62, .14), carry_R=(.62, -.42, .34))

    lift = dict(hips=(0, .012, -.02), hips_r=(-3, -8, 0), spine=(-5, -4, 0), chest=(-7, -4, 0), head=(-12, 10, 0),
                arm_R=(.16, .52, .42), elbow_R=(1, -.4, .1), aim_R=(-.06, 1, .06), edge_R=(0, .2, 1),
                arm_L=(.42, .22, .66), elbow_L=(.9, -.8, -.2), aim_L=(.2, .9, .2), edge_L=(-.15, .75, .75), foot_L=(.01, 0, .06), toe_L=0)
    strike = dict(hips=(0, -.085, .05), hips_r=(7, 6, 0), spine=(8, 2, 0), chest=(7, 6, 0), head=(-8, -6, 0),
                  arm_R=(.12, -.30, .74), elbow_R=(1, -.4, -.4), aim_R=(-.02, 1, .16), edge_R=(-.1, -.1, 1),
                  arm_L=(.50, .06, .80), elbow_L=(.8, -.9, -.2), aim_L=(-.92, .25, .2), edge_L=(.30, .55, .80), foot_L=(.02, 0, .20), foot_R=(.03, 0, -.10), toe_R=14)
    attack = keys(.95, [(0, {}), (.28, lift, "stop"), (.40, dict(lift, hips=(0, .018, -.03), chest=(-9, -4, 0)), "stop"), (.52, strike, "hit"), (.72, dict(strike, hips=(0, -.07, .045), arm_L=(.58, .10, .74)), "stop"), (1, {}, "stop")],
                  base=rig.stance, impact=.52)
    length = grip.y / lean.y

    def slam(p, t):
        """The staff comes down upright and its foot strikes the ground at the impact."""
        upright = Vector((-.03, 1, .10)).normalized()
        settle(p, "R", Vector((-.17, 0, .40)) + upright * length, upright, (-.1, -.1, 1), p.world_rot("chest") @ Vector((-1, -.6, -.4)),
               smoothstep(.42, .52, t) * (1 - smoothstep(.72, .97, t)))
        # Green sparks bloom out of the stone as it lands, circle once and settle back.
        bloom = smoothstep(.40, .60, t) * (1 - smoothstep(.66, .92, t))
        swirl(p, .30 * bloom, .9 * t, count=5, rise=.10 * bloom)
    return {"idle": standing, "walk": cloth(lope), "attack": cloth(attack, slam), "hurt": cloth(hurt(rig, seconds=.42, power=.85)), "dead": _sleep(rig)}


def _sleep(rig):
    """Sinks to the knees, bows, and lies back as if to sleep."""
    leg = rig.leg_len
    kneel = dict(hips=(0, -leg * .46, -.04), hips_r=(2, 0, 0), spine=(8, 0, 0), chest=(8, 0, 0), head=(18, 0, 0), arm_R=(.30, .10, .62), aim_R=(-.05, 1, .1),
                 arm_L=(-.10, -.30, .45), foot_L=(.02, 0, -.10), foot_R=(.02, 0, -.26), toe_R=50, toe_L=10)
    lie = dict(root=(0, .14, -leg * .55), root_r=(-86, -8, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(0, 0, 0), chest=(0, 0, 0), head=(4, -16, 0),
               arm_R=(.80, -.34, -.08), aim_R=(.1, 1, .1), edge_R=(1, 0, 0), arm_L=(-.06, -.34, .47), aim_L=(0, 1, .12), edge_L=(-1, .18, -.12),
               free=1.0, foot_L=(.03, .02, .02), foot_R=(.03, .02, .02), toe_L=26, toe_R=24, splay_L=26, splay_R=26)
    sink = dict(kneel, root=(0, .04, -.15), root_r=(-45, -5, 0), hips=(0, -leg * .44, 0), free=.6, foot_L=(.03, 0, .10), foot_R=(.03, 0, .04), toe_R=20, head=(12, -6, 0))
    fall = keys(1.35, [(0, {}), (.36, kneel), (.57, sink), (.76, lie, "hit"), (.83, dict(lie, root=(0, .155, -leg * .55)), "stop"), (.90, lie, "stop"), (1, lie, "stop")], base=rig.stance)

    def rest(p, t):
        flat = smoothstep(.48, .76, t)
        drape(p, **SKIRT)
        for name, pitch, roll in (("F", 11, 0), ("B", -13, 0), ("L", 0, 7), ("R", 0, -7)):
            p.rotate("skirt." + name, pitch=pitch * flat, roll=roll * flat)
        settle(p, "R", (-.62, .055, -1.18), (-.18, .06, -1), (0, -1, 0), (0, -.2, 1), smoothstep(.52, .76, t))
        p.move("eyes", (0, 0, -.045 * smoothstep(.78, .90, t)))
    return refine(rig, fall, rest)
