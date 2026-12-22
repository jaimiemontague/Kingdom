"""Skeleton archer: the same rattling bones under a torn grey-violet hood and mantle, with a crooked bow, a back quiver and cold eyes."""
from math import cos, pi, sin

from mathutils import Vector

from body import arrow
from kit import Sculpt, mix, smoothstep
from rig import Humanoid, chain, keys
from roster._undead import (BONE, add, ball, collapse, gait, lights_out, loincloth, noise, old_belt, put, rattle, skeleton_bones, snap, torn, turn, with_bones)

MAUVE, MAUVE_DARK, MAUVE_PALE = "#70648f", "#3c3354", "#a094bb"
LEATHER, BRASS, YEW, YEW_DARK = "#5e3d26", "#a8813f", "#8a5c36", "#4b3020"
COLD = "#58f0e0"
QUIVER_TOP, QUIVER_END = Vector((-.215, 1.330, -.205)), Vector((.070, .922, -.184))
ARROW = .56


def torn_hood(s, scale=1.22):
    """Deep hood with a ragged brow and a long limp point that swings behind."""
    rig = s.rig
    cut = torn(14, 11, .16)
    with s.at(rig["head"], scale=scale):
        def shell(u, v, grow=0.0):
            a = (u - .5) * 2 * (2.20 + .85 * smoothstep(.30, .85, v))         # open at the throat, closed at the nape
            k = max(.05, 1 - v ** 2.8) ** .5
            up = cos(a)
            w = (.186 - grow) * (.94 + .06 * k) * (.35 + .65 * k)
            y = .150 + ((.222 - grow) * k if up > 0 else (.190 - grow) * (.62 + .38 * k)) * up + .050 * max(0, up) ** 6 * (1 - .4 * v)
            z = .160 - .362 * v - .100 * (1 - up) * (1 - v) ** 1.5 * .5 - cut(u) * .22 * (1 - v) ** 3
            return ((w + .005 * cos(17 * v)) * sin(a), y, z)
        s.sheet(shell, 18, 8, .020, [MAUVE, MAUVE_PALE, mix(MAUVE, MAUVE_PALE, .3)], "head",
                colors=lambda u, v: 1 if v < .12 else 2 * int(noise(int(u * 18) + 30 * int(v * 8), 3) > .86), crease=70, fade=(.80, 1.08))
        s.sheet(lambda u, v: shell(u, .05 + v * .9, .020), 10, 5, .006, MAUVE_DARK, "head", crease=70)
        # The shell ends in a ring behind the skull: cap it, then hang a flap from inside it down to the collar.
        s.sheet(lambda u, v: Vector(shell(u, .97)).lerp(Vector((0, .110, -.212)), v), 12, 1, .008, MAUVE, "head", fade=(.80, 1.0), ao=.3)
        s.sheet(lambda u, v: ((.155 - .010 * v) * sin((u - .5) * 2.3), .120 - .185 * v, -.020 - (.165 - .030 * v) * cos((u - .5) * 2.3)), 8, 2, .014, MAUVE, "head",
                fade=(.70, .92))
    pts = [rig["head"] + Vector(p) * scale for p in ((0, .338, -.150), (.012, .300, -.250), (.022, .195, -.312), (.022, .060, -.318))]
    names = rig.dangle("hood", "head", pts, stiff=.30, drag=.6, limit=(-25, 45))
    s.tube([rig["head"] + Vector((0, .280, -.070)) * scale, *pts], [.070, .072, .054, .034, .006], MAUVE, chain("head", *names, soft=.05), sides=8, per=2,
           fade=(.75, 1.05))


def torn_mantle(s):
    """Shoulder cape: short in front so the ribs show, longer behind, all points and notches."""
    rig = s.rig
    top = rig["neck"].y + .005
    cut = torn(26, 5, .50)

    profile = ((0, .088, .078, .022), (.28, .232, .132, -.020), (.50, .262, .160, -.070), (1, .272, .176, 0))   # v, half width, half depth, height

    def cloth(u, v):
        a = 2 * pi * u
        back = .5 - .5 * cos(a)
        long = (.150 + .180 * back ** 2) * (1 - cut(u))
        i = 0 if v < .28 else 1 if v < .5 else 2
        (v0, x0, z0, y0), (v1, x1, z1, y1) = profile[i], profile[i + 1]
        t = (v - v0) / (v1 - v0)
        y1 = -.070 - long if i == 2 else y1
        fold = 1 + .045 * smoothstep(.2, .7, v) * cos(9 * a)
        over = abs(sin(a)) ** 6 * sin(pi * min(1, v / .75))                                                      # room for the shoulder bones
        return (((x0 + (x1 - x0) * t) * fold + .022 * over) * sin(a), top + y0 + (y1 - y0) * t + .036 * over, -.010 + (z0 + (z1 - z0) * t) * cos(a) * fold)

    def follow(p):
        """The outer cloth lifts with the arm underneath it."""
        return "chest", "arm.L" if p[0] > 0 else "arm.R", .62 * smoothstep(.10, .24, abs(p[0]))
    s.sheet(cloth, 26, 5, .014, [MAUVE, MAUVE_DARK, mix(MAUVE, MAUVE_PALE, .35)], follow, crease=55, fade=(.80, 1.08),
            colors=lambda u, v: 1 if v > .78 else 2 * int(noise(int(u * 26) + 40 * int(v * 5), 7) > .82))
    s.ring((0, top + .018, -.012), (.098, .090), .022, MAUVE_PALE, "chest", sides=14, tube=5, rot=(8, 0, 0))
    ball(s, (.020, top - .010, .098), (.026, .026, .014), BRASS, "chest", sides=8, rows=5)


def quiver(s):
    """Slung over the right shoulder. One of its arrows has its own joint: the one that gets shot."""
    rig = s.rig
    axis = (QUIVER_TOP - QUIVER_END).normalized()
    at = lambda t: QUIVER_END.lerp(QUIVER_TOP, t)                    # noqa: E731
    s.limb([(at(0), .040), (at(.06), .050), (at(.12), .052), (at(.55), .056), (at(.62), .057), (at(.90), .062), (at(1), .068)],
           [YEW_DARK, BRASS, LEATHER, YEW_DARK, LEATHER, BRASS], "chest", sides=9, crease=40, cap_color="#1a120c", front=(0, 0, 1))
    side = axis.cross(Vector((0, 0, 1))).normalized()
    other = side.cross(axis)
    for i, (x, z, up) in enumerate(((.030, .012, .10), (-.026, .020, .13), (.004, -.030, .08))):
        p = QUIVER_TOP + side * x + other * z
        s.limb([(p - axis * .04, .006), (p + axis * up, .006)], "#c9a368", "chest", sides=5)
        for q in (side, other):
            c = p + axis * (up - .035)
            s.solid([c - axis * .045 + q * .024, c - axis * .045 - q * .024, c + axis * .030 - q * .022, c + axis * .030 + q * .022,
                     *(c + other.cross(q) * .003 + side.cross(q) * .003 + d for d in (-axis * .045 + q * .024, -axis * .045 - q * .024, axis * .030 - q * .022,
                                                            axis * .030 + q * .022))],
                    [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], ("#d8cfe8", "#b9584e", "#d8cfe8")[i], "chest")
    s.tube([(-.190, 1.300, -.140), (-.150, 1.345, .010), (-.060, 1.275, .150), (.070, 1.130, .172), (.158, 1.020, .060), (.130, .985, -.110), (.055, 1.000, -.170)],
           (.013), LEATHER, "chest",
           sides=5, per=2)
    nock = QUIVER_TOP + axis * .150 + side * .004
    rig.add("arrow", "chest", nock)
    turned = Vector((0, 0, 1)).rotation_difference(-axis).to_matrix().to_4x4()
    with s.at(nock, matrix=turned):
        arrow(s, length=ARROW, feather="#d8cfe8", bone="arrow")


def crooked_bow(s):
    """Kinked, mismatched limbs bound with sinew. The string bends at its own joint."""
    rig = s.rig
    up, down = .62, -.58
    pts = [(.004, .098, down), (0, .040, -.53), (.006, -.012, -.40), (-.006, -.052, -.27), (0, -.010, -.07), (0, .006, .06), (.008, -.040, .20), (-.006, -.030, .33),
           (.004, -.056, .42), (0, .034, .54), (-.004, .098, up)]
    s.tube(pts, [.010, .015, .018, .021, .022, .021, .022, .017, .019, .014, .009], YEW, "hand.L", per=2, sides=6, crease=60, fade=(.85, 1.05))
    s.limb([((0, 0, -.055), .026), ((0, 0, .058), .026)], MAUVE_DARK, "hand.L", sides=7)
    for y, z in ((-.045, -.28), (-.042, .21), (-.050, .40)):
        s.limb([((0, y, z - .018), .025), ((0, y, z + .018), .025)], BONE, "hand.L", sides=6)
    for z, k in ((down, -1), (up, 1)):
        s.limb([((0, .080, z - .020 * k), .014), ((0, .112, z + .010 * k), .013), ((0, .100, z + .055 * k), .002)], BONE, "hand.L", sides=5)
    rig.add("string", "hand.L", rig.grip("L") + turn(0, 0, 30) @ Vector((0, .098, .050)))
    middle = rig["string"].z
    for z in (down, up):
        s.limb([((0, .098, z), .0042), ((0, .098, .050), .0042)], "#e9dfc8", lambda p: ("hand.L", "string", float(abs(p[2] - middle) < .02)), sides=4, ao=0)


def build():
    rig = Humanoid(shoulders=1.04, arm=1.06, hips=.96)
    s = Sculpt(rig)
    skeleton_bones(s, COLD, cracks=False)
    torn_hood(s)
    torn_mantle(s)
    quiver(s)
    h = rig["hips"].y
    old_belt(s, LEATHER, BRASS, y=h + .045)
    loincloth(s, MAUVE, dirt=MAUVE_DARK, length=.34, width=.20, seed=6, z=.124, top=h + .024)
    loincloth(s, MAUVE, dirt=MAUVE_DARK, front=False, length=.42, width=.24, seed=9, z=.118, top=h + .024)
    with s.held("L"):
        crooked_bow(s)

    ready = dict(hips=(0, -.050, 0), hips_r=(8, -26, 0), spine=(6, -6, -2), chest=(10, -4, 0), neck=(4, 6, 0), head=(-36, 30, -6), jaw=(6, 0, 0),
                 arm_L=(.40, -.44, .56), elbow_L=(1, -.1, -.5), aim_L=(-.22, .95, -.12), edge_L=(.42, 0, .9),
                 arm_R=(.40, -.62, .30), elbow_R=(.9, .1, -.9), aim_R=(-.2, .3, .9), foot_L=(.05, 0, .14),
                 foot_R=(.06, 0, -.12), splay_L=8, splay_R=42, shrug_L=6, shrug_R=8)
    rig.stance = ready
    return dict(sculpt=s, height=1.75, stride=2.2, clips={
        "idle": idle(rig), "walk": walk(rig), "attack": shoot(rig), "hurt": hurt(rig), "dead": dead(rig, s),
    })


def idle(rig):
    """Listens like a crow: small, sudden tilts of the hood and an itch in the drawing hand."""
    r = rig.stance
    look = lambda pitch, yaw, tip, **kw: dict(head=add(r["head"], (pitch, yaw, tip)), **kw)          # noqa: E731
    one, two, three = (look(4, -46, 16, chest=(9, -12, 2)), look(-4, -30, -20, chest=(9, -10, -2), arm_R=(.44, -.40, .46)),
                       look(6, 22, 10, chest=(12, 2, 0), arm_R=(.44, -.42, .44), hips=(.015, -.058, 0)))
    clip = keys(3.0, [(0, {}, "stop"), (.12, {}, "stop"), (.155, one, "stop"), (.36, one, "stop"), (.39, two, "stop"), (.56, two, "stop"), (.60, three, "stop"),
                      (.84, dict(three, spine=(8, -5, -3)), "stop"), (.89, {}, "stop"), (1, {}, "stop")], base=r)

    def loose(p, t):
        for at, width in ((.16, .05), (.40, .06), (.61, .06), (.90, .05)):
            rattle(p, t, 2.6 * max(0, 1 - abs(t - at) / width), 21)
        p.rotate("hand.R", 14 * max(0, 1 - abs(t - .47) / .07) * sin(pi * t * 40))
    clip = with_bones(rig, clip, loose)
    clip.loop = True
    return clip


def walk(rig):
    """Long, light, bounding strides, bent low with the bow held out in front."""
    stance = dict(foot_L=(.01, 0, 0), foot_R=(.01, 0, 0), splay_L=6, splay_R=6)

    def body(t):
        c = snap(cos(2 * pi * (t - .02)), 1.8)
        side = sin(2 * pi * t)
        hop = -cos(4 * pi * (t - .08))
        return dict(hips=(.012 * side, -.05 + .042 * hop, .03), hips_r=(16, -12 * c, 3 * side), spine=(12, 8 * c, -3 * side), chest=(10 + 3 * hop, 10 * c, 0),
                    neck=(6, 0, 0), head=(-52 - 5 * hop, -8 * c, 4 * side), jaw=(8 + 6 * hop, 0, 0),
                    arm_L=(.36, -.36 - .04 * hop, .64 - .08 * c), aim_L=(-.35, .90, .25), edge_L=(.20, -.2, .95), elbow_L=(1, -.1, -.4),
                    arm_R=(.44, -.40 + .08 * hop, .10 + .46 * c), elbow_R=(.8, .1, -1), aim_R=None, shrug_L=6, shrug_R=8 + 5 * hop)
    clip = gait(rig, stance, body, stride=2.2, seconds=.458, plant=(.32, .32), lift=(.30, .30), lead=-.02, crouch=.02, heel=(16, 16), push=(44, 44))
    return with_bones(rig, clip, lambda p, t: rattle(p, t, 1.8, 5))


def shoot(rig):
    """Snatches an arrow over its shoulder, draws to the teeth, looses, and the whole frame jolts."""
    r = rig.stance
    turned = dict(hips_r=(0, -34, 0), spine=(-2, -14, 0), chest=(0, -15, 0), neck=(0, 14, 0), head=(-10, 47, 0), hips=(0, -.07, 0), foot_L=(.06, 0, .20),
                  foot_R=(.08, 0, -.18), splay_R=70)
    fwd = (.89, .02, .45)
    reach = dict(turned, hips_r=(2, -22, 0), spine=(2, -4, 6), chest=(2, 6, 6), head=(-20, 30, 10), arm_R=(.30, .62, -.42), elbow_R=(1, .6, .3), aim_R=(.3, -.4, -.8),
                 arm_L=(.30, -.36, .66), aim_L=(-.2, .96, .1), edge_L=(.55, 0, .8), shrug_R=22, jaw=(4, 0, 0))
    nock = dict(turned, arm_L=(.06, -.10, .70), elbow_L=(1, -.4, 0), aim_L=(0, 1, 0), edge_L=fwd, arm_R=(-.58, -.10, .52), elbow_R=(.8, -.2, .6), aim_R=(0, 1, 0),
                edge_R=(-.89, 0, .45), shrug_R=0)
    drawn = dict(turned, arm_L=(.66, .10, .70), elbow_L=(.3, -1, .1), aim_L=(0, 1, 0), edge_L=fwd, arm_R=(-.24, .16, .16), elbow_R=(1, .35, -.7), aim_R=(0, 1, 0),
                 edge_R=(-.89, 0, .45),
                 chest=(-3, -18, -3), head=(-10, 50, 8), jaw=(3, 0, 0), shrug_R=12)
    loosed = dict(drawn, arm_R=(.62, .22, -.34), aim_R=(.3, .8, .4), edge_R=(.4, .3, .5), arm_L=(.72, .02, .66), aim_L=(-.1, .94, .34), chest=(-7, -24, -5),
                  head=(-18, 56, -8), jaw=(28, 0, 0),
                  hips=(0, -.08, -.04))
    clip = keys(.90, [(0, {}), (.15, reach, "stop"), (.30, nock, "stop"), (.46, drawn, "stop"), (.50, drawn, "stop"), (.57, loosed, "stop"),
                      (.74, dict(loosed, jaw=(10, 0, 0)), "stop"),
                      (1, {}, "stop")], base=r, impact=.50)
    axis = (QUIVER_END - QUIVER_TOP).normalized()

    def tackle(p, t):
        rattle(p, t, 4 * max(0, 1 - abs(t - .60) / .10), 9)
        rest_at = p.world_pos("string")
        hand = p.world_pos("hand.R", rig.grip("R") - rig["hand.R"])
        ledge = p.world_pos("hand.L", rig.grip("L") - rig["hand.L"] + turn(0, 0, 30) @ Vector((0, 0, .056)))
        if .27 < t <= .505:
            k = smoothstep(.27, .34, t)
            put(p, "string", rest_at.lerp(hand, k), p.world_rot("hand.L"))
        elif .505 < t < .66:
            p.move("string", turn(0, 0, 30) @ Vector((0, .030 * (1 - (t - .5) / .16) * cos((t - .505) * 150), 0)))
        if .14 < t <= .505:
            q0 = p.world_rot("chest")
            line = (ledge - hand).normalized()
            q1 = axis.rotation_difference(line)
            k = smoothstep(.16, .29, t)
            slot = p.world_pos("arrow")
            put(p, "arrow", slot.lerp(hand, smoothstep(.14, .19, t)), q0.slerp(q1, k))
    return with_bones(rig, clip, tackle)


def hurt(rig):
    """Flinches sideways; the skull lifts off its neck inside the hood."""
    r = rig.stance
    hit = dict(hips=(.02, -.09, -.10), hips_r=(-6, -10, 0), spine=(-12, 0, -8), chest=(-10, 4, -8), head=(-16, 20, -22), jaw=(30, 0, 0), arm_L=(.58, -.24, .50),
               arm_R=(.62, -.10, .30), foot_R=(.08, 0, -.22))
    clip = keys(.36, [(0, {}), (.26, hit, "stop"), (1, {}, "stop")], base=r)

    def apart(p, t):
        k = max(0, 1 - abs(t - .28) / .28)
        p.move("head", (0, .050 * k, -.02 * k))
        p.move("chest", (0, .028 * k, -.015 * k))
        for side, x in (("L", 1), ("R", -1)):
            p.move("arm." + side, (.030 * k * x, .02 * k, 0))
        rattle(p, t, 7 * (1 - t) * min(1, t * 6), 4)
    return with_bones(rig, clip, apart)


def dead(rig, s):
    seats = [("hips", -.03, -.22, (-60, -20, -8), 0), ("spine", -.02, -.10, (-80, -30, 0), .06), ("chest", .02, .0, (72, 160, 0), 0),
             ("head", -.06, .30, (-6, -14, 12), .02),
             ("arm.L", .24, .10, (0, 30, 64), 0), ("forearm.L", .34, -.14, (0, -30, 88), 0), ("hand.L", .36, .16, (0, 66, 96), 0),
             ("arm.R", -.26, .10, (0, -30, -66), 0), ("forearm.R", -.38, -.10, (10, 30, -62), 0), ("hand.R", -.34, .34, (20, 30, 40), 0),
             ("thigh.L", .20, -.24, (0, 30, 84), 0), ("shin.L", .14, .42, (0, 14, 80), 0), ("foot.L", .44, -.30, (0, 40, 70), 0),
             ("thigh.R", -.16, -.22, (0, -40, -84), 0), ("shin.R", -.22, -.36, (0, 20, -86), 0), ("foot.R", -.48, .06, (0, -60, 0), 0)]
    clip = collapse(rig, s, seats, cloth={"skirt.F": (-22, 0, 0), "skirt.B": (-34, 0, 0), "rag.F.0": (6, 0, 0), "rag.F.1": (22, 0, 0), "rag.B.0": (-2, 0, 0),
                                          "rag.B.1": (0, 0, 0),
                                          "jaw": (20, -6, 0), "hood.0": (10, 0, 0), "hood.1": (10, 0, 0), "hood.2": (10, 0, 0)})
    return with_bones(rig, clip, lambda p, t: lights_out(p, min(1, max(0, (t - .62) / .12))))
