"""Skeleton: a barrow warrior's stained bones under a rusted-through helmet, shreds of mail and a dark red rag, with a notched sword and half a shield."""
from math import cos, pi, radians, sin

from mathutils import Vector

from body import head_point, head_space
from kit import M, Sculpt, mix, rough, smoothstep, tint
from rig import Humanoid, keys
from roster._bones import IRON, ROOT, RUST, draped, loin_rag, moth, rag, scrap, skeleton_bones, strap_belt
from roster._undead import add, collapse, gait, lights_out, noise, rattle, snap, with_bones

RAG, LEATHER, MAIL = M.cloth("#702c28"), M.leather("#4c3423"), M.mail("#5f564e")
OAK, PAINT, EMBER = M.wood("#83694a"), M.wood("#74302a"), "#c9551f"


def eaten(p, c):
    """Iron with rust all through it."""
    return mix(c, RUST, .95 * smoothstep(-.25, .45, rough(p, .045, 2)))


def ruined_helmet(s):
    """A pointed helmet rusted into holes, a bent nose guard, one end of a broken chin strap. On its own joint, so it can fall off."""
    s.rig.add("helmet", "head", head_point(s, (0, .28, -.02)))

    def shell(a, v, grow=0.0):
        """a: degrees round the head, 0 front, 90 left. v: 0 at the rim, 1 at the point."""
        a, k = radians(a), (1 - v ** 2.3) ** .62
        return Vector(((.139 + grow) * k * sin(a), .206 + .196 * v + .014 * cos(2 * a) * (1 - v), -.022 + (.160 + grow) * k * cos(a)))
    with head_space(s), s.at((0, .22, 0), rot=(-9, 6, 8)), s.at((0, -.22, 0)):
        rag(s, lambda u, v: shell(360 * u + 180, v * .97), 20, 6, .009, IRON, "helmet", crease=40, dent=(.005, .06), paint=eaten, dirt=1.4, seed=4,
            hole=lambda u, v: .10 < v < .95 and rough((sin(2 * pi * u) * .5, v * .55, cos(2 * pi * u) * .5), .26, 5) + max(0, 1.5 - abs((360 * u + 180) % 360 - 62) / 42) > .36)
        s.limb([(shell(a, .02, .004), (.0065, .017 + .003 * noise(a, 2))) for a in range(0, 380, 20)], RUST, "helmet", sides=5, front=(0, 1, 0), crease=45, dent=(.003, .04))
        for side in (0, 90, 180, 270):
            arc = [shell(side, v, .005) for v in (.04, .30, .58, .82, .97)]
            s.limb([(p, (.013 - .001 * i, .0045)) for i, p in enumerate(arc)], RUST, "helmet", sides=5, crease=40, dent=(.002, .04),
                   front=lambda i, arc=arc: arc[i] - Vector((0, .2, -.02)))
        s.lathe([(.024, -.006), (.018, .008), (.007, .018), (.001, .046)], RUST, "helmet", center=(0, .398, -.022), sides=7)
        s.limb([((-.002, .222, .142), (.014, .005)), ((-.004, .180, .153), (.011, .005)), ((-.012, .140, .160), (.013, .005)), ((-.020, .116, .154), (.010, .004))], RUST, "helmet",
               sides=6, crease=45)
        s.tube([(-.136, .200, .010), (-.146, .150, .016), (-.142, .090, .030), (-.150, .030, .024), (-.140, -.016, .040)], [.011, .012, .010, .012, .004], LEATHER, "helmet",
               sides=5, per=2)
        s.tube([(.136, .196, .004), (.142, .160, .010), (.134, .130, .022)], [.011, .012, .004], LEATHER, "helmet", sides=5, per=2)


def notched_sword(s):
    """A pitted, rust-eaten blade with a great notch in it; the edge points at -Y in the fist."""
    s.limb([((0, 0, -.080), .013), ((.001, 0, -.03), .016), ((0, 0, .03), .014), ((0, 0, .075), .016)], LEATHER, "hand.L", sides=7, front=(0, 1, 0), dent=(.002, .02))
    s.lathe([(.012, -.014), (.028, -.006), (.026, .008), (.010, .014)], RUST, "hand.L", center=(0, 0, -.098), rot=(90, 0, 0), sides=8, dent=(.003, .03))
    s.limb([((.006, -.108, .104), (.008, .011)), ((0, -.05, .084), (.010, .013)), ((0, .05, .084), (.010, .013)), ((-.012, .088, .072), (.009, .008))], RUST, "hand.L", sides=6,
           front=(0, 0, 1))
    n, bites = 24, ({4: .005, 11: .009, 12: .004, 17: .012, 18: .003}, {6: .009, 7: .021, 8: .006, 14: .007, 20: .010, 21: .003})      # back and edge
    verts = []
    for i in range(n + 1):
        t = i / n
        wide = .038 * (1 - .22 * t) * (1 if t < .86 else max(.03, (1 - t) / .14) ** .7)
        nick = [.003 * noise(i, k + 3) * min(1, 6 * (1 - t)) + bites[k].get(i, 0) for k in (0, 1)]
        z, y, h = .085 + .74 * t, -.006 + .010 * sin(3 * t), .0085 * (1 - .5 * t)
        verts += [(h, y, z), (0, y + wide - nick[0], z), (-h, y, z), (0, y - wide + nick[1], z)]
    faces = [(4 * i + k, 4 * i + (k + 1) % 4, 4 * i + 4 + (k + 1) % 4, 4 * i + 4 + k) for i in range(n) for k in range(4)]
    s.solid(verts, [*faces, (0, 1, 2, 3), tuple(range(4 * n, 4 * n + 4))], tint(IRON, 1.8), "hand.L", crease=15, edge=.5, dirt=1.3,
            paint=lambda p, c: mix(c, RUST, .85 * smoothstep(.1, .8, rough(p, .07, 6) + .5 * smoothstep(.30, .08, p[2]))))


def split_shield(s):
    """Round plank shield: one board knocked out, two broken off, half its rim, an iron boss."""
    rig = s.rig
    size, ln = .245, (rig["hand.L"] - rig["forearm.L"]).length
    boards = ((-.86, -.50, (-1, 1)), (-.49, -.13, (-1, .62)), (-.12, .24, (-1, 1)), (.25, .60, (-.30, .10)), (.61, .90, (-1, .18)))      # from, to, (bottom, top): 1 is the rim
    with s.arm_space("forearm.L", "L", offset=(.062, -ln * .55, 0)), s.at(rot=(0, 90, 0)):
        for i, (a, b, (low, high)) in enumerate(boards):
            def plank(u, v, a=a, b=b, low=low, high=high, i=i):
                x = a + (b - a) * u
                rim = (1 - min(.97, abs(x)) ** 2) ** .5
                ends = [rim * q if abs(q) == 1 else q + .16 * (noise(int(u * 3 + .5), i + q) - .5) for q in (low, high)]
                y = ends[0] + (ends[1] - ends[0]) * v
                return x * size, y * size, .040 * (1 - x * x - y * y) + .006 * (noise(i, 3) - .5)
            rag(s, plank, 3, 6, .017, OAK, "forearm.L", crease=40, dirt=1.3, jitter=.15, seed=i,
                paint=lambda p, c: mix(c, PAINT, .92 * smoothstep(-.20, .10, rough(p, .055, 3))))
        s.limb([(Vector((size * cos(a), size * sin(a), .003 + .010 * sin(4 * a))), (.008, .013)) for a in (radians(q) for q in range(112, 300, 17))], RUST, "forearm.L", sides=5,
               front=(0, 0, 1), crease=50, dent=(.004, .05))
        s.limb([(Vector((size * cos(radians(q)), size * sin(radians(q)), .003)) + Vector((.030, .012, .02)) * smoothstep(-20, 25, q), (.008, .013)) for q in range(-38, 26, 15)],
               RUST, "forearm.L", sides=5, front=(0, 0, 1), crease=50)
        s.lathe([(.078, -.004), (.074, .006), (.050, .010), (.046, .028), (.026, .044), (.001, .048)], IRON, "forearm.L", center=(-.005, 0, .036), rot=(90, 0, 0), sides=12,
                dent=(.005, .04), paint=eaten)
        s.box((.0, -.105, -.004), (.42, .034, .014), OAK, "forearm.L", rot=(0, 0, 3), bevel=0)
        s.box((-.02, .095, -.004), (.34, .030, .014), OAK, "forearm.L", rot=(0, 0, -5), bevel=0)
        s.limb([((-.090, .100, .024), .006), ((-.102, .112, .090), .0055), ((-.098, .122, .150), .002)], M.wood("#a08a66"), "forearm.L", sides=5)            # a snapped arrow


def build():
    rig = Humanoid(leg=1.05, shoulders=1.0, arm=1.08, hips=.92)
    s = Sculpt(rig, dirt=1.1)
    skeleton_bones(s, EMBER, broken_l={5: 62, 8: 100}, broken_r={3: 96, 6: None, 7: 70})
    ruined_helmet(s)
    c, h = rig["chest"].y, rig["hips"].y
    # Mail rotted down to one shoulder, held by a strap across the ribs.
    draped(s, MAIL, span=(196, 330), long=lambda a: .15 + .13 * smoothstep(300, 215, a), nu=16, nv=7, thickness=.010, torn=.12, notches=7, lift=.004, seed=3, dirt=1.5,
           hole=moth(.22, .52, 2, .2))
    s.limb([(p, (.016, .004)) for p in ((-.120, c + .222, .070), (-.070, c + .160, .108), (.010, c + .085, .126), (.090, c - .015, .108), (.135, c - .075, .030),
                                        (.100, c - .070, -.070), (.0, c + .010, -.115), (-.090, c + .130, -.120))], LEATHER, "chest", sides=4, front=lambda i: (0, 1, .2))
    strap_belt(s, LEATHER, y=h + .052)
    loin_rag(s, RAG, length=.44, width=.21, seed=3)
    loin_rag(s, RAG, front=False, length=.40, width=.24, seed=8)
    # A root still wound through the ribs, another trailing from a knee.
    scrap(s, [(.030, c - .13, .045), (.090, c - .06, .085), (.128, c + .02, .070), (.105, c + .09, .102), (.040, c + .12, .112), (.055, c + .17, .085)], "chest", .008, ROOT, 5)
    scrap(s, [(.085, c - .02, .098), (.130, c - .055, .085), (.150, c - .12, .070)], "chest", .005, ROOT)
    k = rig["shin.R"]
    scrap(s, [k + Vector(p) for p in ((.020, .010, .030), (-.034, -.030, .024), (-.012, -.080, -.030), (.028, -.130, .012), (-.010, -.190, .030))], "shin.R", .006, ROOT, 5)
    with s.held("R"):
        notched_sword(s)
    split_shield(s)

    ready = dict(hips=(0, -.055, -.02), hips_r=(10, -12, 0), spine=(8, 0, 2), chest=(10, 6, 0), neck=(4, 0, 0), head=(-38, 6, 6), jaw=(6, 0, 0),
                 arm_R=(.46, -.60, .30), elbow_R=(.9, .1, -.8), aim_R=(.16, .72, .66), edge_R=(0, -.55, .8),
                 arm_L=(.34, -.50, .50), elbow_L=(1, .1, -.4), foot_L=(.05, 0, .10), foot_R=(.06, 0, -.10), splay_L=18, splay_R=28, shrug_L=6, shrug_R=8)
    rig.stance = ready
    return dict(sculpt=s, height=rig.height, stride=1.9, clips={
        "idle": idle(rig), "walk": walk(rig), "attack": chop(rig), "attack2": whirl(rig), "hurt": hurt(rig), "dead": dead(rig, s),
    })


def idle(rig):
    """Dead still, then a twitch: the skull snaps round, the jaw chatters, the sword hand jerks."""
    r = rig.stance
    look = lambda yaw, tip, jaw=8: dict(head=(r["head"][0] + 2, r["head"][1] + yaw, r["head"][2] + tip), jaw=(jaw, 0, 0))      # noqa: E731
    left = dict(look(34, -10), chest=(10, 10, 2), spine=(8, 3, 4), hips=(.018, -.062, -.02))
    right = dict(look(-38, 14), chest=(12, -2, -2), spine=(9, -2, -2), hips=(-.020, -.050, -.02), arm_R=(.50, -.52, .34), shrug_R=14)
    clip = keys(3.2, [(0, {}, "stop"), (.16, {}, "stop"), (.20, left, "stop"), (.44, dict(left, spine=(9, 4, 4)), "stop"), (.485, right, "stop"),
                      (.78, dict(right, spine=(10, -3, -3)), "stop"), (.84, {}, "stop"), (1, {}, "stop")], base=r)

    def loose(p, t):
        for at, width in ((.205, .07), (.50, .10), (.85, .06)):
            k = max(0, 1 - abs(t - at) / width)
            rattle(p, t, 3.2 * k, 21)
        p.rotate("jaw", 7 * max(0, 1 - abs(t - .62) / .08) * abs(sin(pi * t * 26)))
    clip = with_bones(rig, clip, loose)
    clip.loop = True
    return clip


def walk(rig):
    """A stiff, high-kneed scuttle; the ribcage snaps from side to side and everything knocks together."""
    stance = dict(hips=(0, -.03, 0), hips_r=(8, 0, 0), foot_L=(.015, 0, 0), foot_R=(.015, 0, 0), splay_L=8, splay_R=8)

    def body(t):
        c = snap(cos(2 * pi * (t - .02)))
        side = snap(sin(2 * pi * t))
        hop = -cos(4 * pi * (t - .06))
        return dict(hips=(.016 * side, -.03 + .030 * hop, .02), hips_r=(12, -11 * c, 5 * side), spine=(9, 8 * c, -5 * side), chest=(8 + 3 * hop, 15 * c, -3 * side),
                    neck=(6, 0, 0), head=(-42 - 4 * hop, -14 * c, 7 * side), jaw=(12 + 8 * hop, 0, 0),
                    arm_R=(.52, -.34 + .10 * hop, .30 + .34 * c), aim_R=(.22, .80, .42 + .25 * c), elbow_R=(1, .2, -.7),
                    arm_L=(.40, -.34 - .05 * hop, .56 - .16 * c), elbow_L=(1, .2, -.4), shrug_L=8 + 6 * hop, shrug_R=8 + 6 * hop)
    clip = gait(rig, stance, body, stride=1.9, seconds=.475, plant=(.36, .36), lift=(.27, .27), lead=-.03, crouch=.02, heel=(20, 20), push=(38, 38))
    return with_bones(rig, clip, lambda p, t: rattle(p, t, 2.4, 5))


def chop(rig):
    """Rears back with its jaw wide open, then folds in half over the blow."""
    r = rig.stance
    wind = dict(hips=(-.02, -.03, -.10), hips_r=(-10, -30, 0), spine=(-12, -10, 0), chest=(-14, -18, 8), head=(10, 44, -8), jaw=(34, 0, 0),
                arm_R=(.46, .84, -.22), elbow_R=(1, .3, .1), aim_R=(.15, .35, -.92), edge_R=(.1, .9, .3), arm_L=(.40, -.52, .26),
                elbow_L=(1, .7, -.2), shrug_R=22, foot_L=(.05, .05, .20), toe_L=-16)
    cut = dict(hips=(.03, -.14, .16), hips_r=(16, 20, 0), spine=(14, 12, 0), chest=(12, 16, -4), neck=(-4, 0, 0), head=(-44, -40, 0), jaw=(2, 0, 0),
               arm_R=(.02, .16, .97), elbow_R=(1, 0, -.2), aim_R=(-.16, .30, .95), edge_R=(-.1, -.95, .3), arm_L=(.62, -.40, -.05), shrug_R=0,
               foot_L=(.05, 0, .36), foot_R=(.06, 0, -.16), toe_R=30)
    low = dict(cut, hips=(.03, -.18, .14), hips_r=(22, 24, 0), spine=(20, 14, 0), head=(-52, -46, 0), arm_R=(-.16, -.30, .86), aim_R=(-.40, .02, .90), jaw=(18, 0, 0))
    clip = keys(.78, [(0, {}), (.30, wind, "stop"), (.38, dict(wind, chest=(-18, -20, 9)), "stop"), (.52, cut, "hit"), (.66, low, "stop"), (1, {}, "stop")], base=r,
                impact=.52)
    return with_bones(rig, clip, lambda p, t: rattle(p, t, 5 * max(0, 1 - abs(t - .60) / .12) + 2 * max(0, 1 - abs(t - .34) / .06), 8))


def whirl(rig):
    """What only a skeleton can do: the ribcage spins a full turn on its spine while the skull keeps staring at you."""
    r = rig.stance
    out = dict(arm_R=(.98, -.02, .16), elbow_R=(.2, .4, -1), aim_R=(.98, .05, .15), edge_R=(.0, .15, 1), arm_L=(.86, -.10, .22), elbow_L=(.2, .3, -1))
    turn = lambda yaw, **kw: dict(dict(out, chest=(6, yaw * .7, 0), spine=(4, yaw * .3, 0), hips_r=(6, 0, 0), head=(-26, -yaw, 0), hips=(0, -.12, .04),      # noqa: E731
                                       foot_L=(.10, 0, .14), foot_R=(.12, 0, -.12)), **kw)
    clip = keys(.86, [(0, {}), (.26, turn(-74, jaw=(4, 0, 0), arm_R=(.80, .10, -.30), aim_R=(.75, .3, -.6)), "stop"), (.52, turn(82, jaw=(30, 0, 0))),
                      (.72, turn(330, jaw=(22, 0, 0)), ""), (.84, dict(turn(372), head=(-28, -372, 0)), "stop"),
                      (1, dict(chest=add(r["chest"], (0, 252, 0)), spine=add(r["spine"], (0, 108, 0)), head=add(r["head"], (0, -360, 0))), "stop")], base=r, impact=.52)
    return with_bones(rig, clip, lambda p, t: rattle(p, t, 4 * max(0, 1 - abs(t - .84) / .12), 9))


def hurt(rig):
    """Bones jump apart for a moment and clack back together."""
    r = rig.stance
    hit = dict(hips=(0, -.08, -.10), hips_r=(-6, 8, 0), spine=(-12, 8, 6), chest=(-10, 12, 6), head=(6, -22, 14), jaw=(30, 0, 0), arm_L=(.62, -.20, .36),
               arm_R=(.66, -.30, .20), foot_R=(.08, 0, -.20))
    clip = keys(.38, [(0, {}), (.26, hit, "stop"), (1, {}, "stop")], base=r)

    def apart(p, t):
        k = max(0, 1 - abs(t - .28) / .28)
        p.move("head", (.012 * k, .060 * k, -.02 * k))
        p.move("helmet", (0, .045 * k, 0))
        p.move("chest", (0, .030 * k, -.015 * k))
        for side, x in (("L", 1), ("R", -1)):
            p.move("arm." + side, (.035 * k * x, .02 * k, 0))
            p.move("forearm." + side, (.022 * k * x, -.02 * k, 0))
        rattle(p, t, 7 * (1 - t) * min(1, t * 6), 4)
    return with_bones(rig, clip, apart)


def dead(rig, s):
    seats = [("hips", .02, -.20, (-62, 24, 10), 0), ("spine", .05, -.10, (-80, 30, 0), .06), ("chest", -.03, .02, (-68, -14, 6), 0),
             ("head", .05, .26, (-14, 12, -10), .045), ("helmet", .40, .12, (24, 30, -14), 0),
             ("arm.L", .22, -.02, (0, 40, 62), .0), ("forearm.L", .38, -.22, (0, -20, 88), 0), ("hand.L", .52, .20, (30, 60, 60), 0),
             ("arm.R", -.26, .16, (0, -36, -66), 0), ("forearm.R", -.36, -.10, (10, 30, -62), 0), ("hand.R", -.34, .30, (4, 38, 88), 0),
             ("thigh.L", .18, .20, (0, 62, 84), 0), ("shin.L", .10, .44, (0, 10, 80), 0), ("foot.L", .30, .42, (0, 40, 70), 0),
             ("thigh.R", -.14, -.18, (0, -50, -84), 0), ("shin.R", -.22, -.32, (0, 20, -86), 0), ("foot.R", -.46, .02, (0, -60, 0), 0)]
    clip = collapse(rig, s, seats, cloth={"skirt.F": (-22, 0, 0), "skirt.B": (-34, 0, 0), "rag.F.0": (6, 0, 0), "rag.F.1": (22, 0, 0), "rag.B.0": (-2, 0, 0),
                                          "rag.B.1": (0, 0, 0), "jaw": (10, 7, 0)})
    return with_bones(rig, clip, lambda p, t: lights_out(p, min(1, max(0, (t - .62) / .12))))
