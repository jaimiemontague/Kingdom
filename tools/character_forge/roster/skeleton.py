"""Skeleton: rattling ivory bones in a the ruins of a helmet, one rusty pauldron and a crimson rag, with a chipped sword and split shield."""
from math import cos, pi, radians, sin

from mathutils import Vector

from kit import Sculpt, mix, tint
from rig import Humanoid, keys
from roster._undead import (add, ball, collapse, gait, lights_out, loincloth, noise, old_belt, rattle, skeleton_bones, snap, with_bones)

IRON, RUST, OLD_STEEL, WORN = "#77736f", "#9c5530", "#a79d8f", "#94877a"
RAG, RAG_DIRT, LEATHER = "#8e2f2c", "#5a2322", "#54331f"
OAK, OAK_PALE, EMBER = "#7c5231", "#a3794a", "#ff5a1e"


def ruined_helmet(s, scale=1.20):
    """What is left of a helmet: a bent brow band, its crossed straps and one plate, crooked on its own joint so it can fall off."""
    rig = s.rig
    rig.add("helmet", "head", rig["head"] + Vector((0, .28, 0)) * scale)

    def dome(a, phi, grow=0.0):
        """a: degrees round the head, 0 front, 90 left. phi: degrees down from the crown."""
        a, phi = radians(a), radians(phi)
        z, wide = cos(a), sin(phi) ** .72                          # squarer than a ball, like the skull inside it
        return Vector(((.158 + grow) * wide * sin(a), .190 + (.178 + grow) * cos(phi), -.012 + ((.160 if z > 0 else .176) + grow) * wide * z))
    with s.at(rig["head"], scale=scale), s.at((0, .20, 0), rot=(-13, 0, 9)), s.at((0, -.20, 0)):
        s.sheet(lambda u, v: dome(188 + 84 * u, 82 - 72 * v, .002), 7, 5, .012, [IRON, RUST], "helmet", crease=42,
                colors=lambda u, v: int(noise(int(u * 7) * 7 + int(v * 5), 2) > .80), fade=(.82, 1.1))
        band = [dome(a, 84 + 3 * sin(radians(2 * a)), .006) for a in range(0, 360, 18)]
        s.limb([(p, (.009, .021)) for p in band + band[:2]], RUST, "helmet", sides=6, front=(0, 1, 0), crease=45)
        for a, to in ((0, 180), (90, 270)):
            arc = [dome(a, p, .006) for p in (80, 58, 34, 10)] + [dome(to, p, .006) for p in (10, 34, 58, 80)]
            if a == 90:
                arc = arc[3:] + [dome(to, 86, .006)]
            s.limb([(p, (.018, .008)) for p in arc], IRON, "helmet", sides=5, crease=40, front=lambda i, arc=arc: arc[i] - Vector((0, .190, -.012)))
        for a in (20, 70, 130, 190, 250, 320):
            ball(s, dome(a, 84 + 3 * sin(radians(2 * a)), .016), .0095, tint(IRON, 1.3), "helmet", sides=6, rows=4)
        s.lathe([(.034, -.004), (.030, .012), (.011, .020), (.007, .044), (.001, .050)], RUST, "helmet", center=(0, .368, -.012), sides=9)


def rusty_pauldron(s):
    """Two loose, hollow shoulder plates, holed and bent, on the right upper arm."""
    def shell(size, drop, bent):
        def at(u, v):
            a, v = 2 * pi * u, v ** 1.7                   # a thin first row for the rim
            phi = radians(100 * (1 - v) + 3 * v)
            k = size * (1 + .05 * sin(3 * a + bent) * (1 - v))
            return (.012 + k * sin(phi) * sin(a), drop + size * .92 * cos(phi) - .010 * (1 - v) * noise(int(u * 12), bent), k * 1.08 * sin(phi) * cos(a))
        return at
    with s.arm_space("arm.L", "R"):
        for size, drop, seed in ((.100, -.040, 5), (.116, .004, 2)):
            s.sheet(shell(size, drop, seed), 12, 5, .012, [IRON, RUST], "arm.L", crease=45, fade=(.78, 1.1),
                    colors=lambda u, v, seed=seed: int(v < .2 or noise(int(u * 12) * 5 + int(v * 5), seed) > .86))
        for a in (20, 90, 160):
            ball(s, (.012 + .118 * sin(radians(a)), -.002, .126 * cos(radians(a))), .010, tint(IRON, 1.3), "arm.L", sides=6, rows=4)


def chipped_sword(s):
    """Notched, rust-eaten blade; the edge points at -Y in the fist."""
    s.limb([((0, 0, -.085), .017), ((0, 0, .07), .016)], LEATHER, "hand.L", sides=8, front=(0, 1, 0))
    ball(s, (0, 0, -.105), .028, RUST, "hand.L", sides=8, rows=6)
    s.limb([((.004, -.115, .098), .013), ((0, -.06, .080), .016), ((0, .06, .080), .016), ((-.010, .100, .062), .012)], RUST, "hand.L", sides=7, front=(0, 0, 1))
    rows = [(0, -.040, .040), (.10, -.046, .043), (.16, -.049, .046), (.185, -.026, .046), (.21, -.050, .047), (.33, -.052, .047), (.38, -.050, .024),
            (.42, -.052, .046),
            (.52, -.052, .046), (.555, -.034, .043), (.59, -.049, .040), (.66, -.036, .030), (.74, -.004, .002)]
    colors = [OLD_STEEL, WORN, WORN, OLD_STEEL, OLD_STEEL, WORN, OLD_STEEL, OLD_STEEL, RUST, WORN, OLD_STEEL, OLD_STEEL]
    s.limb([((0, (a + b) / 2, .085 + z), (.0135 if z < .7 else .003, (b - a) / 2)) for z, a, b in rows], colors, "hand.L", sides=4, front=(0, 1, 0), crease=12, edge=.6)


def split_shield(s):
    """Round plank shield with a wedge knocked out, a bent rim and two arrows still in it."""
    rig = s.rig
    size, ln = .235, (rig["hand.L"] - rig["forearm.L"]).length
    planks = ((-.80, 0), (-.40, .02), (0, 0), (.40, -.02), (.80, .01))
    with s.arm_space("forearm.L", "L", offset=(.070, -ln * .55, 0)), s.at(rot=(0, 90, 0)):
        for i, (x, dz) in enumerate(planks):
            a, b = (x - .195) * size, (x + .195) * size
            top = [size * max(.05, 1 - (q / size) ** 2) ** .5 for q in (a, b)]
            hi = list(top)
            if i == 3:
                hi = [.30 * size, .62 * size]
            elif i == 4:
                hi = [.10 * size, .02 * size]
            outline = [(a, -top[0]), (b, -top[1]), (b, hi[1]), ((a + b) / 2, (hi[0] + hi[1]) / 2 + (.02 if i < 3 else -.035)), (a, hi[0])]
            s.plate(outline, .026, [OAK, mix(OAK, RAG, .75), OAK_PALE, mix(OAK_PALE, RAG, .70), OAK][i], "forearm.L", at=(0, 0, .010 - .030 * abs(x) + dz * .3),
                    bevel=.005, fade=(.85, 1.05))
        arc = [radians(a) for a in range(92, 392, 20)]
        s.limb([(Vector((size * 1.02 * cos(a), size * 1.02 * sin(a), -.010 + .004 * sin(3 * a))), .0165) for a in arc], RUST, "forearm.L", sides=5, crease=50)
        for a in (120, 180, 240, 300):
            ball(s, (size * .93 * cos(radians(a)), size * .93 * sin(radians(a)), .010), .011, IRON, "forearm.L", sides=6, rows=4)
        s.lathe([(.082, -.004), (.080, .010), (.056, .016), (.050, .034), (.026, .050), (.001, .054)], [RUST, RUST, IRON, IRON, IRON], "forearm.L", center=(0, 0, .018),
                rot=(90, 0, 0), sides=12)
        s.box((0, 0, -.016), (.05, size * 1.5, .016), LEATHER, "forearm.L", bevel=.004)
        for x, y, tilt in ((-.105, .085, (62, -22, 0)), (.060, -.125, (108, 16, 0))):
            with s.at((x, y, .010), rot=tilt):
                s.limb([((0, 0, 0), .0065), ((0, .135, 0), .0065)], OAK_PALE, "forearm.L", sides=5)
                for q in (0, 120, 240):
                    with s.at((0, .11, 0), rot=(0, q, 0)):
                        s.box((.013, 0, 0), (.022, .055, .003), "#c9b89a", "forearm.L", bevel=0, taper=(.6, 1))


def build():
    rig = Humanoid(shoulders=1.06, arm=1.05, hips=.98)
    s = Sculpt(rig)
    skeleton_bones(s, EMBER)
    ruined_helmet(s)
    rusty_pauldron(s)
    h = rig["hips"].y
    old_belt(s, LEATHER, RUST, y=h + .045)
    loincloth(s, RAG, dirt=RAG_DIRT, length=.40, width=.20, seed=3, z=.124, top=h + .024)
    loincloth(s, RAG, dirt=RAG_DIRT, front=False, length=.36, width=.23, seed=8, z=.118, top=h + .024)
    with s.held("R"):
        chipped_sword(s)
    split_shield(s)

    ready = dict(hips=(0, -.055, -.02), hips_r=(10, -12, 0), spine=(8, 0, 2), chest=(10, 6, 0), neck=(4, 0, 0), head=(-38, 6, 6), jaw=(9, 0, 0),
                 arm_R=(.46, -.60, .30), elbow_R=(.9, .1, -.8), aim_R=(.16, .72, .66), edge_R=(0, -.55, .8),
                 arm_L=(.34, -.50, .50), elbow_L=(1, .1, -.4), foot_L=(.05, 0, .10), foot_R=(.06, 0, -.10), splay_L=18, splay_R=28, shrug_L=6, shrug_R=8)
    rig.stance = ready
    return dict(sculpt=s, height=1.75, stride=1.9, clips={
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
