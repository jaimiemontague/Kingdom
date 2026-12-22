"""Wizard: huge bent purple hat with a glowing gem, a face lost in shadow, gold-embroidered robes with bell sleeves, and a clawed crystal staff."""
from math import cos, pi, sin

from mathutils import Vector

from body import along, arm, belt, boot, hand, head, head_space, robe, torso, LEG
from kit import Sculpt, mix, smoothstep, spline, tint, turn
from rig import Humanoid, chain, hurt, idle, keys, run, skirt, solve
from roster._mystics import around, banner, bell_sleeve, coat, cowl, drape, fist, flask, hoops, motes, open_hand, place, reach, refine, settle, studs, swirl, veil

INDIGO, ROYAL, VIOLET, PLUM, NIGHT = "#6448cc", "#6036a8", "#963ec0", "#4a2078", "#160c22"
GOLD, DEEP_GOLD, LEATHER = "#e8a93e", "#a86a24", "#7a4a2a"
SKIRT = dict(top=.90, hem=.185, waist=.142, flare=.280, margin=.022)          # the coat, for the cloth to clear the legs
GLOVE, WOOD, PAGE = "#694857", "#8a5f3e", "#efe0ba"
MAGIC, HOT, DEEP_MAGIC = "#a040e6", "#cf96f2", "#6420b4"


def build():
    rig = Humanoid(shoulders=.98, arm=1.04)
    rig.stance = dict(
        hips=(0, -.03, -.01), hips_r=(3, -8, 0), spine=(7, -2, 0), chest=(8, -4, 0), neck=(4, 0, 0), head=(-13, 10, 0),
        arm_R=(.52, -.50, .52), elbow_R=(.9, -.4, -.7), aim_R=(.10, 1, .16), edge_R=(-.2, -.2, 1),
        arm_L=(.34, -.34, .62), elbow_L=(.9, -.7, -.3), aim_L=(-.55, .25, .75), edge_L=(.15, .55, .85),
        foot_L=(.03, 0, .07), foot_R=(.04, 0, -.06), splay_R=22)
    s = Sculpt(rig)
    r = rig
    rig.add("hat", "head", r["head"] + Vector((0, .235, -.02)))
    rig.add("eyes", "head", r["head"] + Vector((0, .15, .13)))

    # Under everything: shadow for a face, dark legs, soft pointed shoes.
    head(s, NIGHT, face=False, scale=.97)
    with s.side("LR"):
        s.limb([(along(r, LEG, t), .044) for t in (1.25, 1.6, 1.92)], PLUM, "shin.L", sides=8)
    boot(s, LEATHER, top=.20, shaft=.056, width=.054, length=.27)
    torso(s, ROYAL, chest=.176, waist=.152, depth=.124, neck=.045, colors=[ROYAL] * 7 + [NIGHT])
    arm(s, VIOLET, radius=.056, wrist=.040)

    _robes(s, r)
    _hat(s, r)
    hand(s, GLOVE, "R", size=1.10)
    open_hand(s, GLOVE, "L", size=1.12)

    # The staff reaches exactly from the fist to the ground in the ready pose.
    ready = solve(rig, {})
    grip = fist(ready)
    lean = Vector((-.10, 1, .16)).normalized()
    _staff(s, below=grip.y / lean.y)

    return dict(sculpt=s, height=1.80, stride=2.9, clips=_clips(rig, grip, lean))


def _robes(s, r):
    h, c = r["hips"].y, r["chest"].y
    robe(s, VIOLET, hem=.155, waist=(.152, .130), flare=(.248, .232), folds=11, depth=.05, trim=GOLD, trim_height=.032, cap_color=NIGHT)
    coat(s, ROYAL, GOLD, hem=.185, waist=(.164, .142), flare=(.300, .278), folds=9, gap=30, motifs=14)

    # Front panel and collar bands, bordered and embroidered in gold.
    panel = lambda u, v: ((u - .5) * (.105 + .060 * v), h + .035 - .66 * v, .149 + .096 * v ** .82 + .010 * cos((u - .5) * pi))          # noqa: E731
    banner(s, panel, [PLUM, GOLD], skirt(), rows=9, fade=(.9, 1.05))
    studs(s, panel, [q for i in range(5) for q in ((.5, .24 + .155 * i, .12, .060), (.27, .318 + .155 * i, .07, .024), (.73, .318 + .155 * i, .07, .024))][:-2], GOLD, skirt(), lift=.014)
    s.sheet(lambda u, v: ((u - .5) * (.19 - .06 * v), c + .13 - .27 * v, .142 + .012 * cos((u - .5) * pi) - .010 * v), 4, 4, .010, VIOLET, chain("spine", "chest", soft=.06))
    for k in (-1, 1):
        banner(s, lambda u, v, k=k: (k * (.052 + .030 * (1 - v) + (u - .5) * .046), c + .12 - .27 * v, .158 - .012 * v), [PLUM, GOLD], chain("spine", "chest", soft=.06), columns=3, rows=4)

    belt(s, LEATHER, size=(.168, .148), height=.062, buckle=GOLD)
    s.ring((0, h + .012, .004), (.176, .156), .012, tint(LEATHER, .8), "hips", height=.030, sides=18, tube=4)
    s.limb([((.045, h + .03, .172), (.018, .006)), ((.075, h - .06, .188), (.017, .006)), ((.098, h - .15, .204), (.014, .005)), ((.106, h - .19, .211), (.004, .003))],
           LEATHER, skirt(), sides=6, crease=30)
    flask(s, (-.092, h - .115, .212), MAGIC, light=HOT, glass="#b7a3dc", size=1.18)

    # A little spellbook slapping against the left hip.
    with s.at((.182, h - .075, .105), rot=(-10, 60, -6)):
        s.box((0, 0, 0), (.108, .140, .044), PAGE, skirt(), bevel=.004)
        for z in (-1, 1):
            s.box((0, 0, .025 * z), (.122, .154, .011), "#8c2f52", skirt(), bevel=.004)
        s.box((-.060, 0, 0), (.012, .154, .054), "#6d2342", skirt(), bevel=.005)
        s.ball((.006, 0, .032), (.026, .034, .010), GOLD, skirt(), sides=6, rows=4, crease=20)
        s.ball((.006, 0, .040), (.013, .018, .008), MAGIC, skirt(), sides=6, rows=4, glow=1, ao=0)
        for x in (-1, 1):
            for y in (-1, 1):
                s.box((.050 * x, .066 * y, .029), (.024, .024, .010), GOLD, skirt(), bevel=.003)
        s.box((0, .098, 0), (.026, .070, .014), LEATHER, skirt(), bevel=.003)

    # Bell sleeves with an embroidered cuff, a short over-sleeve, and the hooded cape on top.
    bell_sleeve(s, INDIGO, VIOLET, GOLD, motifs=5)
    with s.arm_space("arm.L"):
        rows = [(.055, .062, .068, .000), (.010, .088, .094, .004), (-.080, .100, .108, .014), (-.182, .116, .126, .026), (-.210, .120, .130, .029), (-.205, .108, .118, .029), (-.10, .084, .090, .012)]
        s.body([(y, x, z, dx, 0) for y, x, z, dx in rows], [INDIGO, INDIGO, INDIGO, GOLD, PLUM, PLUM], "arm.L", sides=14, shape=lambda a, t: 1 + .035 * t * cos(5 * a))
    cowl(s, INDIGO, VIOLET, trim=GOLD, trim_width=.026, spread=(.262, .198), drop=.215, front=.10, back=.17, dark=NIGHT, motifs=16)
    tail = Vector((0, r["neck"].y + .03 - .215 - .17, -.205))
    s.ball(tail, (.020, .020, .014), GOLD, "chest", sides=8, rows=5)
    s.lathe([(.006, 0), (.014, -.018), (.020, -.062), (.015, -.070)], GOLD, "chest", center=tail, sides=8)


def _hat(s, r):
    veil(s, INDIGO, VIOLET, width=.170, height=.135, front=.134, back=-.185, low=142, chin=1.5, tuck=.085)
    with head_space(s):          # the crown of the hood, seen only when the hat comes off
        s.body([(.225, .160, (.135, .172)), (.290, .146, (.125, .160)), (.345, .105, (.090, .120)), (.375, .02, .02)], INDIGO, "head", sides=14, crease=70)
    with head_space(s):
        for k in (-1, 1):
            with s.at((.053 * k, .146, .139), rot=(0, 10 * k, -20 * k)):
                s.ball((0, 0, 0), (.037, .0160, .012), MAGIC, "eyes", sides=8, rows=6, glow=1, ao=0)
                s.ball((-.002 * k, 0, .007), (.022, .0080, .008), HOT, "eyes", sides=8, rows=5, glow=1, ao=0)

    with s.at(r["hat"], rot=(-8, 0, 3)):
        # Brim: lifts in front to show the eyes, droops at the sides and back, ripples a little.
        def brim(v, dy=0.0, grow=0.0):
            def at(a):
                c, d = cos(a), sin(a)
                rx, rz = .150 + (.262 + grow) * v, .160 + ((.205 if c > 0 else .262) + grow) * v
                y = v ** 1.5 * (.052 * c - .062 * d * d + .016 * sin(3 * a + .8) + .010 * sin(5 * a)) + dy
                return rx * d, y, rz * c
            return around(30, at)
        rows = [brim(0, .012), brim(.30, .010), brim(.62, .009), brim(.90, .009), brim(1, .010), brim(1.0, -.008), brim(.90, -.007), brim(.5, -.007), brim(0, -.008)]
        s_colors = [INDIGO, INDIGO, INDIGO, GOLD, GOLD, GOLD, PLUM, PLUM]
        hoops(s, rows, s_colors, "hat", crease=40)

        path = [(0, -.012, 0), (0, .045, -.002), (.002, .115, -.012), (.006, .190, -.030), (.012, .270, -.062), (.022, .345, -.118),
                (.036, .385, -.205), (.054, .368, -.290), (.072, .300, -.345), (.086, .215, -.362), (.094, .150, -.350)]
        wide = [.186, .180, .160, .138, .118, .099, .078, .060, .042, .024, .005]
        base = r["hat"]
        with_tilt = lambda p: base + turn(-8, 0, 3) @ Vector(p)                         # noqa: E731
        bend = r.dangle("hat_tip", "hat", [with_tilt(path[i]) for i in (3, 5, 7, 10)], stiff=.72, drag=.35, limit=(-16, 34))
        # Every second ring is pinched, harder on one side, so the felt buckles where it bends.
        crown = [(p[:3], max(.004, p[3])) for p in spline([(*p, w) for p, w in zip(path, wide)], 2)]
        pinch = lambda i: .13 * smoothstep(3, 7, i) * (1 - smoothstep(13, 18, i)) if i % 2 else -.025                 # noqa: E731
        n = len(crown) - 1
        s.limb([(p, (w * .97, w * 1.03)) for p, w in crown], INDIGO, chain("hat", *bend, soft=.05), sides=15, crease=26,
               shape=lambda a, t: 1 + .03 * cos(3 * a + 9 * t) - pinch(round(t * n)) * (.55 + .45 * cos(a - 1.3 * round(t * n) - .6)))

        # Leather band, gold edges, and the great gem.
        s.ring((0, .042, 0), (.180, .188), .010, LEATHER, "hat", height=.056, sides=22, tube=4)
        for y in (.012, .072):
            s.ring((0, y, -.001), (.186 - .1 * (y - .012), .194 - .1 * (y - .012)), .0065, GOLD, "hat", sides=22, tube=4)
        with s.at((0, .082, .188), rot=(-16, 0, 0), scale=1.25):
            s.ball((0, 0, 0), (.052, .064, .020), GOLD, "hat", sides=14, rows=6)
            s.ball((0, 0, .008), (.044, .056, .019), DEEP_GOLD, "hat", sides=14, rows=6)
            s.body([(-.047, .002, .002), (-.028, .029, .026), (.006, .038, .035), (.030, .026, .024), (.047, .002, .002)],
                   [DEEP_MAGIC, MAGIC, mix(MAGIC, HOT, .35), HOT], "hat", sides=8, crease=10, glow=1, ao=0)


def _staff(s, below):
    head_at = .66
    with s.held("R"):
        pts = [(.010 * sin(i * 2.3), .010 * cos(i * 1.9), -below + (below + head_at) * i / 8) for i in range(9)]
        s.tube(pts, [.020, .018, .022, .019, .022, .020, .025, .023, .034], WOOD, "hand.L", per=2, sides=8)
        s.lathe([(.012, 0), (.021, .004), (.022, .05), (.018, .058)], DEEP_GOLD, "hand.L", center=(pts[0][0], pts[0][1], -below), rot=(90, 0, 0), sides=8)
        for z, w in ((-.075, .024), (.080, .024), (head_at - .055, .029), (head_at - .005, .036)):
            s.lathe([(w * .9, -.010), (w * 1.08, 0), (w * .9, .010)], GOLD, "hand.L", center=(0, 0, z), rot=(90, 0, 0), sides=9)
        # Four root claws close around the crystal.
        for i in range(4):
            a = pi / 2 * i + .5
            reachy = [(.016, -.01), (.062, .055), (.078, .125), (.052, .195), (.020 + .012 * (i % 2), .245 + .02 * (i % 2))]
            twist = [0, .15, .35, .6, .8]
            s.tube([(q * cos(a + t), q * sin(a + t), head_at + z) for (q, z), t in zip(reachy, twist)], [.023, .020, .017, .013, .003], WOOD, "hand.L", per=2, sides=6)
        with s.at((0, 0, head_at + .115), rot=(90, 0, 0)):
            s.body([(-.088, .003, .003), (-.040, .036, .036), (.030, .042, .042), (.105, .003, .003)], [DEEP_MAGIC, MAGIC, HOT], "hand.L", sides=6, crease=10, glow=1, ao=0)
    motes(s, (0, 0, head_at + .115), HOT)


def _clips(rig, grip, lean):
    def planted(p, t):
        """The staff stays put while the body breathes around it."""
        reach(p, "R", grip, lean, (.2, -.2, 1), p.world_rot("chest") @ Vector((-.9, -.4, -.7)))
        if .60 < t < .67:
            p.move("eyes", (0, 0, -.05))        # a blink: the glow sinks into the shadow
        drape(p, **SKIRT)

    def fidget(t):
        # The free hand draws a small restless circle; the head keeps glancing about.
        a = 4 * pi * t
        return dict(arm_L=(.34 + .05 * cos(a), -.32 + .05 * sin(a), .62), edge_L=(.15 + .22 * cos(a + 1), .55 + .15 * sin(a), .85),
                    head=(-13 + 3 * sin(2 * pi * t), 10 + 16 * sin(2 * pi * t) * abs(sin(2 * pi * t)), 4 * sin(4 * pi * t)))
    standing = refine(rig, idle(rig, seconds=2.4, breath=1.2, sway=1.0, extra=fidget), planted)

    def clutch(p, t):
        """Running with one hand clamped on the hat."""
        hat = p.world_rot("hat")
        rim = p.world_pos("hat", (.300, .055, .115))
        reach(p, "L", rim, hat @ Vector((-.75, .1, .65)), hat @ Vector((-.25, 1, .2)), p.world_rot("chest") @ Vector((1, -.6, .1)))
        drape(p, **SKIRT)
    dash = run(rig, dict(hips_r=(2, 0, 0), spine=(4, 0, 0), chest=(4, 0, 0), head=(-6, 0, 0), aim_R=(.10, .50, .86), edge_R=None, foot_L=(.02, 0, 0), foot_R=(.02, 0, 0)),
               stride=2.9, lean=15, bob=.05, lift=.13, width=-.035, swing_L=0, swing_R=.45, carry_R=(.42, -.52, .30))
    dash = refine(rig, dash, clutch)

    gather = dict(hips=(-.02, -.07, -.09), hips_r=(-4, -30, 0), spine=(-4, -12, 0), chest=(-8, -16, 4), head=(0, 44, 0),
                  arm_R=(.50, .34, -.10), elbow_R=(1, -.3, -.5), aim_R=(-.05, .92, -.35), edge_R=(0, .3, 1),
                  arm_L=(-.10, .10, .62), elbow_L=(1, -.4, 0), aim_L=(-.4, .8, .2), edge_L=(-.6, .5, .5), foot_L=(.03, 0, .13), foot_R=(.05, 0, -.12))
    release = dict(hips=(.02, -.09, .14), hips_r=(8, 16, 0), spine=(10, 8, 0), chest=(10, 14, 0), head=(-16, -26, 0),
                   arm_R=(.50, .30, .74), elbow_R=(1, -.6, -.5), aim_R=(.50, .56, .66), edge_R=(.2, -1, .5),
                   arm_L=(.78, -.12, -.42), elbow_L=(.4, -.5, -1), aim_L=(.2, .7, .6), edge_L=(.8, .1, -.5), foot_L=(.04, 0, .30), foot_R=(.05, 0, -.18), toe_R=26)
    kick = dict(release, hips=(.01, -.07, .07), spine=(2, 6, 0), chest=(0, 12, 0), arm_R=(.46, .36, .62), aim_R=(.40, .85, .45))
    attack = keys(.82, [(0, {}), (.32, gather, "stop"), (.40, dict(gather, hips=(-.02, -.085, -.10)), "stop"), (.52, release, "hit"), (.66, kick, "stop"), (1, {}, "stop")],
                  base=rig.stance, impact=.52)
    # Second spell: the bare hand does the work, palm out.
    coil = dict(hips=(.02, -.07, -.07), hips_r=(0, 26, 0), spine=(2, 12, 0), chest=(2, 18, -4), head=(-4, -40, 0),
                arm_L=(.42, -.10, -.18), elbow_L=(.8, -.2, -1), aim_L=(-.9, .3, .2), edge_L=(0, .9, .4),
                arm_R=(.55, -.35, .50), aim_R=(.35, 1, .25), foot_L=(.04, 0, -.04), foot_R=(.05, 0, .06))
    push = dict(hips=(-.02, -.09, .13), hips_r=(8, -22, 0), spine=(8, -10, 0), chest=(8, -18, 0), head=(-14, 34, 0),
                arm_L=(.64, .40, .58), elbow_L=(1, -.7, -.4), aim_L=(-.64, .05, .77), edge_L=(-.25, 1, -.25),
                arm_R=(.75, -.30, -.10), aim_R=(.40, .95, -.25), foot_L=(.04, 0, .26), foot_R=(.05, 0, -.16), toe_R=20)
    attack2 = keys(.82, [(0, {}), (.36, coil, "stop"), (.52, push, "hit"), (.68, dict(push, hips=(-.02, -.075, .10), arm_L=(.58, .46, .52)), "stop"), (1, {}, "stop")],
                   base=rig.stance, impact=.52)

    # He reels, throws his arms up and goes over backwards; the hat comes down after him.
    leg = rig.leg_len
    reel = dict(hips=(.03, -.06, -.10), hips_r=(-8, 10, 4), spine=(-12, 6, 6), chest=(-14, 10, 6), head=(-10, 14, 8), arm_R=(.70, .30, .30), aim_R=(.35, .9, .1),
                arm_L=(.70, .55, .35), elbow_L=(.8, -.6, -.4), aim_L=(-.6, .6, .5), edge_L=(.5, .9, .1), foot_L=(.05, 0, .10), foot_R=(.06, 0, -.16))
    lie = dict(root=(0, .13, -leg * .55), root_r=(-86, 6, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-2, 3, 0), chest=(-3, 4, 0), neck=(0, 0, 0), head=(10, -30, 0),
               arm_L=(.80, .35, -.10), elbow_L=(.3, -1, -.3), aim_L=(-.4, .2, 1), edge_L=(.8, .6, 0), arm_R=(.85, -.30, -.10), aim_R=(.1, 1, .1), edge_R=(1, 0, 0),
               free=1.0, foot_L=(.10, .02, .02), foot_R=(.05, .03, .05), toe_L=26, toe_R=22, splay_L=34, splay_R=30)
    fall = keys(1.15, [(0, {}), (.26, reel), (.62, lie, "hit"), (.72, dict(lie, root=(0, .16, -leg * .55), head=(2, -24, 0))), (.84, lie, "stop"), (1, lie, "stop")],
                base=rig.stance)

    def hat_off(p, t):
        flat = smoothstep(.35, .64, t)
        drape(p, **SKIRT)
        for name, pitch, roll in (("F", 13, 0), ("B", -14, 0), ("L", 0, 8), ("R", 0, -8)):
            p.rotate("skirt." + name, pitch=pitch * flat, roll=roll * flat)
        settle(p, "R", (-.66, .055, -1.16), (-.25, .05, -1), (0, -1, 0), (0, -.2, 1), smoothstep(.45, .66, t))
        p.move("eyes", (0, 0, -.05 * smoothstep(.70, .82, t)))
        u = smoothstep(.24, .86, t)
        if u > 0:
            spot = Vector((.74, .085 + 1.9 * u * (1 - u), -1.95))
            place(p, "hat", spot, (turn(0, 50 - 200 * (1 - u), 0) @ turn(-3, 0, 4)).to_quaternion(), u)
    cloth = lambda clip, fix=None: refine(rig, clip, lambda p, t: (drape(p, **SKIRT), fix and fix(p, t)))                 # noqa: E731

    def charge(p, t):
        """Sparks leave the crystal, wheel round it ever faster, and are swallowed again as the spell goes off."""
        u = min(1, t / .51)
        swirl(p, .165 * sin(pi * u ** .8), 2.6 * u * u, rise=.05 * sin(pi * u))
    return {"idle": standing, "walk": dash, "attack": cloth(attack, charge), "attack2": cloth(attack2, charge), "hurt": cloth(hurt(rig, power=1.15)),
            "dead": refine(rig, fall, hat_off)}
