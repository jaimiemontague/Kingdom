"""Skeleton archer: stained bones in a rotten grey-violet shroud and hood, with a cracked bow, an old back quiver and cold sparks for eyes."""
from math import cos, pi, radians, sin

from mathutils import Vector

from body import arrow, head_point, head_space
from kit import M, Sculpt, mix, ragged, rough, smoothstep, tint
from rig import Humanoid, chain, keys
from roster._bones import AGED, ROOT, RUST, SINEW, draped, loin_rag, moth, rag, scrap, skeleton_bones, strap_belt
from roster._undead import add, collapse, gait, lights_out, noise, put, rattle, snap, turn, with_bones

SHROUD, MOULD, LINING = M.cloth("#96869f"), M.cloth("#5c505c"), M.cloth("#39333d")
LEATHER, YEW, SPLIT = M.leather("#503726"), M.wood("#6d513a"), M.wood("#b59568")
COLD = "#49b7ae"
QUIVER_TOP, QUIVER_END = Vector((-.190, 1.375, -.222)), Vector((.070, .985, -.205))
ARROW = .56


def rotten(p, c):
    """Violet gone grey and black with damp."""
    return mix(c, MOULD, .9 * smoothstep(-.10, .75, rough(p, .13, 8)))


def torn_hood(s):
    """Hood with a ragged brow, moth holes and a long limp point that swings behind."""
    def shell(u, v):
        a = (u - .5) * 2 * (2.25 + .80 * smoothstep(.30, .85, v))                     # open at the throat, closed at the nape
        k, up = max(.05, 1 - v ** 2.8) ** .5, cos(a)
        w = .164 * (.94 + .06 * k) * (.42 + .58 * k) + .005 * sin(5 * a + 9 * v)
        y = .150 + ((.230 * k if up > 0 else .200 * (.62 + .38 * k)) + .014 * max(0, up) ** 6 * (1 - .4 * v)) * up
        z = .150 - .345 * v - .085 * (1 - up) * (1 - v) ** 1.5 * .5 - .085 * ragged(u, 8, 4) * (1 - v) ** 3
        return w * sin(a), y, z
    with head_space(s):
        rag(s, shell, 17, 7, .012, SHROUD, "head", lining=LINING, crease=65, fade=(.75, 1.08), paint=rotten, seed=2, jitter=.22, dirt=1.2,
            hole=lambda u, v: .1 < v < .8 and rough((u * 1.6, v, 0), .20, 12) > .74)
        rag(s, lambda u, v: ((.150 - .020 * v) * sin((u - .5) * (2.8 - .5 * ragged(v, 3, 2))), .150 - .245 * v + .10 * ragged(u, 6, 8) * v,
                    -.035 - (.150 + .010 * v) * cos((u - .5) * 2.8)), 10, 3, .010, SHROUD, "head", lining=LINING, paint=rotten, fade=(.65, .95), dirt=1.3)
    pts = [head_point(s, p) for p in ((0, .315, -.135), (.012, .285, -.235), (.024, .180, -.300), (.018, .040, -.322))]
    names = s.rig.dangle("hood", "head", pts, stiff=.30, drag=.6, limit=(-25, 45))
    s.limb([(head_point(s, (0, .270, -.070)), (.060, .058)), (pts[0], (.052, .044)), (pts[0].lerp(pts[1], .6), (.042, .030)), (pts[1], (.036, .022)),
            (pts[1].lerp(pts[2], .55), (.030, .013)), (pts[2], (.026, .009)), (pts[2].lerp(pts[3], .5), (.017, .007)), (pts[3], (.003, .003))],
           SHROUD, chain("head", *names, soft=.04), sides=7, dent=(.006, .05), paint=rotten, fade=(.75, 1.05), dirt=1.3)


def shroud(s):
    """Burial cloth: over the shoulders, short in front so the ribs show, hanging down the back in long strips."""
    r = s.rig
    draped(s, SHROUD, long=lambda a: .13 + .13 * (.5 - .5 * cos(radians(a))) ** 2, nu=26, nv=6, torn=.12, notches=15, lift=.010, seed=6, lining=LINING, paint=rotten,
           fade=(.78, 1.08), dirt=1.2, hole=lambda u, v: v > .30 and rough((3 * sin(2 * pi * u) * .3, v * .9, 3 * cos(2 * pi * u) * .3), .24, 9) > .62)
    top, hem = r["shoulder.L"].y - .010, r.ground + .36
    back = lambda v: -.112 - .085 * v ** .7                                         # noqa: E731  tucked under the shoulder cloth
    pts = [(0, top + (hem - top) * i / 4, back(i / 4)) for i in range(5)]
    names = r.dangle("shroud", "chest", pts, stiff=.30, drag=.8, limit=(-5, 55))

    def strips(u, v):
        a = (u - .5) * 2
        fall = v * (top - hem - .30 * ragged(u, 5, 7.7, 1.2) - .06 * a)
        return a * (.150 + .070 * v) + .012 * sin(7 * v + 3 * a), top - fall, back(v) + .050 * (1 - .6 * v) * abs(a) ** 2.4 + .016 * cos(4.5 * pi * a) * smoothstep(0, .4, v)
    rag(s, strips, 14, 8, .009, SHROUD, chain("chest", *names, soft=.05), lining=LINING, paint=rotten, fade=(.62, 1.02), dirt=1.5, seed=5, hole=moth(.15, .62, 3, .28))


def quiver(s):
    """Slung over the right shoulder. One of its arrows has its own joint: the one that gets shot. The rest are broken."""
    rig = s.rig
    axis = (QUIVER_TOP - QUIVER_END).normalized()
    at = lambda t: QUIVER_END.lerp(QUIVER_TOP, t)                    # noqa: E731
    side = axis.cross(Vector((0, 0, 1))).normalized()
    other = side.cross(axis)
    s.limb([(at(0), .026), (at(.03), .040), (at(.13), .044), (at(.15), .041), (at(.55), .043), (at(.88), .049), (at(.90), .054), (at(1), .056)],
           [RUST, RUST, LEATHER, LEATHER, LEATHER, mix(LEATHER, SINEW, .6), mix(LEATHER, SINEW, .6)], "chest", sides=10, crease=45, cap_color=M.plain("#140e0a"), front=(0, 0, 1),
           dent=(.006, .06), dirt=1.3)
    # snapped shafts, one with a scrap of feather
    for x, z, up, lean in ((.028, .012, .085, .012), (-.026, .016, .050, -.020), (.000, -.030, .115, -.006), (-.012, .030, .070, .014)):
        p = QUIVER_TOP + side * x + other * z
        s.limb([(p - axis * .04, .0055), (p + axis * up * .8 + side * lean, .0055), (p + axis * up + side * (lean + .004), .001)], SPLIT, "chest", sides=5)
    p = QUIVER_TOP + side * -.004 + other * -.030 + axis * .075
    s.limb([(p - axis * .035, (.002, .018)), (p, (.002, .022)), (p + axis * .028, (.002, .012))], M.fur("#8f8577"), "chest", sides=4, front=tuple(side))
    c = rig["chest"].y
    s.limb([(q, (.013, .004)) for q in ((-.165, c + .200, -.165), (-.150, c + .245, -.040), (-.100, c + .215, .080), (-.030, c + .120, .132), (.060, c + .010, .128),
                                        (.132, c - .070, .050), (.120, c - .100, -.080), (.070, c - .090, -.170))], LEATHER, "chest", sides=4, front=lambda i: (0, 1, .2))
    nock = QUIVER_TOP + axis * .150 + side * .004
    rig.add("arrow", "chest", nock)
    with s.at(nock, matrix=Vector((0, 0, 1)).rotation_difference(-axis).to_matrix().to_4x4()):
        arrow(s, length=ARROW, shaft=SPLIT, head=RUST, feather="#8f8577", bone="arrow")


def cracked_bow(s):
    """Kinked, mismatched limbs, split along the grain and bound with sinew. The string bends at its own joint."""
    rig = s.rig
    up, down = .62, -.58
    pts = [(.004, .098, down), (0, .040, -.53), (.006, -.012, -.40), (-.006, -.052, -.27), (0, -.010, -.07), (0, .006, .06), (.008, -.040, .20), (-.006, -.030, .33),
           (.004, -.056, .42), (0, .034, .54), (-.004, .098, up)]
    s.tube(pts, [.006, .010, .013, .015, .017, .017, .016, .013, .015, .010, .006], YEW, "hand.L", per=2, sides=5, crease=60, dent=(.003, .03), grain="z")
    # pale wood in the crack
    s.limb([((.010, -.028, .165), .002), ((.017, -.040, .235), (.004, .009)), ((.008, -.030, .315), .002)], SPLIT, "hand.L", sides=4)
    for a, b in (((.004, -.050, .415), (.018, -.092, .470)), ((-.004, -.046, -.262), (-.020, -.088, -.330)), ((.004, -.030, .215), (.022, -.062, .282))):                 # splinters
        s.limb([(a, (.007, .005)), (Vector(a).lerp(Vector(b), .5), (.005, .003)), (b, .0008)], YEW, "hand.L", sides=4, grain="z")
    for y, z, wide in ((-.045, -.285, .036), (-.039, .200, .026), (-.034, .305, .030), (-.050, .405, .022)):
        s.limb([((0, y, z - wide / 2), .0185), ((0, y - .001, z), .0205), ((0, y, z + wide / 2), .0180)], SINEW, "hand.L", sides=6, dent=(.003, .012))
    s.limb([((0, 0, -.060), .019), ((0, 0, -.02), .022), ((0, 0, .03), .020), ((0, 0, .058), .022)], LEATHER, "hand.L", sides=7, dent=(.003, .02))
    for x, y, z, k in ((.010, -.016, -.050, -1), (-.012, -.012, -.055, -1), (.004, -.020, .052, 1)):                                               # its wrapping comes undone
        scrap(s, [(x, y, z), (x * 1.8, y * 1.5, z + .035 * k), (x * 2.2, y * 1.4 - .010, z + .075 * k), (x * 1.6, y * 1.8 - .014, z + (.10 + .03 * noise(x * 99)) * k)], "hand.L",
              .0045, LEATHER)
    for z, k in ((down, -1), (up, 1)):
        s.limb([((0, .080, z - .020 * k), .009), ((0, .106, z + .010 * k), .009), ((0, .100, z + .045 * k), .002)], AGED, "hand.L", sides=5)
    rig.add("string", "hand.L", rig.grip("L") + turn(0, 0, 30) @ Vector((0, .098, .050)))
    middle = rig["string"].z
    for z in (down, up):
        s.limb([((0, .098, z), .0032), ((0, .098, .050), .0032)], M.cloth("#b9ad94"), lambda p: ("hand.L", "string", float(abs(p[2] - middle) < .02)), sides=4, ao=0)


def bracer(s):
    """A cracked leather guard laced round the bow arm."""
    def wrap(u, v):
        a = 2 * pi * (.04 + .92 * u)
        k = .037 - .006 * v + .003 * sin(3 * a + 5 * v)
        return k * sin(a) * .95, -.050 - .150 * v + .022 * ragged(u, 6, 3 + (v > .5)) * (1 - 2 * v), -k * cos(a) * 1.05
    with s.arm_space("forearm.L", "L"):
        rag(s, wrap, 10, 4, .007, LEATHER, "forearm.L", lining=tint(LEATHER, .4), hole=lambda u, v: rough((u * 2, v, 0), .22, 21) > .95, dent=(.003, .03))
        for y in (-.075, -.115, -.160):
            s.ring((0, y, 0), (.0375, .0405), .0035, SINEW, "forearm.L", rot=(8 * sin(y * 90), 0, 6), sides=8, tube=3)
        scrap(s, [(.010, -.160, -.040), (.018, -.185, -.052), (.010, -.215, -.050), (.022, -.240, -.046)], "forearm.L", .0045)


def build():
    rig = Humanoid(leg=1.07, shoulders=.98, arm=1.09, hips=.92)
    s = Sculpt(rig, dirt=1.1)
    skeleton_bones(s, COLD, hole=(-.034, .238), gaps=(8, 9), low_gaps=(3,), askew=-6, broken_l={4: 70, 7: None}, broken_r={2: 80, 5: 58, 8: 110})
    torn_hood(s)
    shroud(s)
    quiver(s)
    bracer(s)
    h = rig["hips"].y
    strap_belt(s, LEATHER, y=h + .050, tilt=-6)
    loin_rag(s, SHROUD, length=.40, width=.19, seed=6)
    k = rig["shin.L"]
    scrap(s, [k + Vector(p) for p in ((-.022, .030, .026), (.036, -.020, .026), (.010, -.090, -.032), (-.026, -.140, .012), (.014, -.210, .028))], "shin.L", .006, ROOT)
    with s.held("L"):
        cracked_bow(s)

    ready = dict(hips=(0, -.050, 0), hips_r=(8, -26, 0), spine=(6, -6, -2), chest=(10, -4, 0), neck=(4, 6, 0), head=(-36, 30, -6), jaw=(6, 0, 0),
                 arm_L=(.40, -.44, .56), elbow_L=(1, -.1, -.5), aim_L=(-.22, .95, -.12), edge_L=(.42, 0, .9),
                 arm_R=(.40, -.62, .30), elbow_R=(.9, .1, -.9), aim_R=(-.2, .3, .9), foot_L=(.05, 0, .14),
                 foot_R=(.06, 0, -.12), splay_L=8, splay_R=42, shrug_L=6, shrug_R=8)
    rig.stance = ready
    return dict(sculpt=s, height=rig.height, stride=2.2, clips={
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
    clip = collapse(rig, s, seats, cloth={"skirt.F": (-22, 0, 0), "skirt.B": (-34, 0, 0), "rag.F.0": (6, 0, 0), "rag.F.1": (22, 0, 0), "jaw": (20, -6, 0),
                                          "hood.0": (10, 0, 0), "hood.1": (10, 0, 0), "hood.2": (10, 0, 0)})
    return with_bones(rig, clip, lambda p, t: lights_out(p, min(1, max(0, (t - .62) / .12))))
