"""Rogue: a cutthroat in charcoal and dusty plum. Frayed hood, cloth over the nose, oxblood sash, throwing knives, rag-bound hands and two notched daggers."""
from math import cos, pi, radians, sin

from mathutils import Matrix, Quaternion, Vector

from body import ARM, LEG, along, boot, hand, head, head_space, neck, pouch
from kit import M, Sculpt, ragged, rough, smoothstep, tint, turn
from rig import BASE, Clip, Humanoid, chain, hurt, idle, keys, run, skirt, solve
from roster._hooded import (Shell, bound_hand, brooch, buckle, cloak, cloth, cowl, creased, drape, fringe, hood, on_ring, patch, place, scar,
                            shoulder_bone, strap, toward, wraps)

PLUM, DEEP, DUSK = M.cloth("#7d4b57"), M.cloth("#32212a"), M.cloth("#573a45")
OXBLOOD, CHARCOAL, SOOT = M.cloth("#7a2a28"), M.cloth("#4a464a"), M.cloth("#45414a")
JERKIN, LEATHER, STRAP = M.leather("#3f3a3b"), M.leather("#4d3a2e"), M.leather("#5c4231")
RAG, THREAD = M.cloth("#746a5b"), "#8d8272"
SKIN, WELT, HAIR = M.skin("#b88d70"), M.skin("#c69580"), M.fur("#2e251f")
STEEL, IRON = M.metal("#868b8f"), M.metal("#5a5c5f")


def dagger(s, bone, *, length, width, point, belly=0.0, chipped=.009):
    """A plain fighting knife: straight iron guard, cord-bound grip, an edge that has met other edges."""
    for i in range(6):
        z = -.066 + .0225 * i
        s.limb([((0, 0, z), (.0150, .0175)), ((0, 0, z + .0235), (.0135, .0160))], tint(LEATHER, .85 + .25 * (i % 2)), bone, sides=7, front=(0, 1, 0), crease=30)
    s.lathe([(.001, -.014), (.017, -.011), (.021, -.002), (.016, .008), (.001, .010)], IRON, bone, center=(0, 0, -.078), rot=(90, 0, 0), sides=8)
    s.limb([((.002, .052, .079), (.0055, .0075)), ((0, .020, .074), (.008, .010)), ((0, -.022, .074), (.008, .010)), ((-.003, -.054, .083), (.0055, .0075))], IRON, bone,
           sides=6, front=(0, 0, 1))
    with s.at((0, 0, .078)):
        s.blade(length, width, .0125, STEEL, bone, point=point, belly=belly, chipped=chipped)


def throwing_knife(s, bone, sheath=False):
    """Hilt up, blade down, lying flat against whatever it is strapped to."""
    if sheath:
        s.limb([((0, .006, 0), (.017, .008)), ((0, -.050, 0), (.015, .007)), ((.002, -.092, 0), (.006, .004))], LEATHER, bone, sides=8, dent=(.002, .03))
    s.limb([((0, .012, .002), (.011, .0030)), ((0, -.050, .002), (.0095, .0025)), ((0, -.082, .001), (.001, .001))], STEEL, bone, sides=4, crease=15)
    s.limb([((0, .010, .002), (.0065, .0050)), ((0, .050, .003), (.0075, .0055)), ((0, .062, .003), (.0050, .0040))], IRON, bone, sides=6, dirt=1.3)


def _axes(y, z):
    """Matrix whose Y runs along ``y`` and whose Z faces ``z`` as nearly as it can."""
    y = y.normalized()
    x = y.cross(z).normalized()
    return Matrix((x, y, x.cross(y))).transposed().to_4x4()


def sash(s, rig):
    """A long strip of oxblood cloth wound twice round the waist and knotted on his left hip; its frayed ends stream behind him."""
    h = rig["hips"].y
    rows = [(h + .046, .150, .128), (h + .058, .156, .136), (h + .078, .155, .135), (h + .088, .147, .127), (h + .100, .152, .132), (h + .124, .148, .128), (h + .136, .138, .118)]
    s.body(rows, [tint(OXBLOOD, k) for k in (.8, 1.0, .85, .7, 1.05, .9)], chain("hips", "spine", "chest", soft=.06), sides=24, square=2.3, crease=60,
           shape=lambda a, t: 1 + .022 * sin(5 * a + 9 * t) + .02 * rough((sin(a), t, cos(a)), .4, 2), lift=lambda a, t: .012 * sin(a + .6) + .006 * sin(3 * a + 5 * t))
    knot = Vector((.150, h + .086, .066))
    s.ball(knot, (.024, .030, .030), OXBLOOD, "hips", sides=8, rows=6, rot=(0, 30, 20), dent=(.004, .03))
    s.limb([(knot, .012), (knot + Vector((.030, .034, .020)), (.020, .010)), (knot + Vector((.034, .006, .050)), (.017, .008)), (knot, .010)], tint(OXBLOOD, .85), "hips", sides=6)
    for i, (root, tip, wide) in enumerate((((.160, h + .070, .080), (.255, .33, .125), .090), ((.168, h + .070, .020), (.250, .43, -.045), .074))):
        a, b = Vector(root), Vector(tip)
        names = rig.dangle(f"sash{i}", "hips", [a.lerp(b, k / 3) for k in range(4)], stiff=.16, drag=1.35, limit=(-46, 66), damp=.86)
        out = Vector((.90, .20, .44 - .5 * i)).normalized()
        across = out.cross(b - a).normalized()

        def tail(u, v, a=a, b=b, out=out, across=across, wide=wide, i=i):
            w = wide * (.30 + .70 * smoothstep(0, .45, v)) * (1 - .25 * ragged(v, 5, i + u))
            fray = .11 * ragged(u, 4, 2.7 + i) * smoothstep(.75, 1, v)
            return a.lerp(b, v) - (b - a).normalized() * fray + across * (u - .5) * w + out * (.014 * sin(u * 2 * pi + 5 * v) + .010 * sin(9 * v + 3 * u))
        cloth(s, tail, 7, 9, .008, [OXBLOOD, tint(OXBLOOD, .62)], chain("hips", *names, soft=.05), inside=(0, .6, 0), lining=tint(OXBLOOD, .70), fade=(.85, 1.02), dirt=1.3,
              pick=lambda u, v: int(v > .80))


def kerchief(s, color, scale):
    """Cloth tied over the nose, its creases running back to the ears and its corner hanging on the chest."""
    def fn(u, v):
        a = (u - .5) * 2 * radians(118)
        c, q = max(0, cos(a)), abs(a)
        top = .126 + .014 * c ** 8 - .012 * sin(q * 1.6) + .004 * sin(5 * a)
        low = -.075 - .045 * c ** 3 + .020 * rough((a, 0, 0), .5, 3)
        y = top + (low - top) * v
        x = .139 * sin(a) * (1 - .22 * smoothstep(.45, 1, v))
        z = (.136 if c > 0 else .125) * cos(a) * (1 - .10 * smoothstep(.5, 1, v))
        nose = .046 * pow(2.718, -(a / .24) ** 2) * smoothstep(.62, .10, v)                 # tented over the nose
        sag = .006 * sin(2 * pi * (2.6 * v + .45 * q)) * smoothstep(.12, .7, q) + .005 * rough((a, v, 0), .35, 1)
        return (x * (1 + sag * 6), y, z + nose + sag)
    with head_space(s, scale):
        cloth(s, fn, 30, 11, .007, [color, tint(color, .75)], "head", inside=(0, .05, -.02), pick=lambda u, v: int(v < .09), fade=(.82, 1.08))
    return fn


def build():
    rig = Humanoid(leg=1.04, shoulders=.97, arm=1.02, hips=.97)
    s = Sculpt(rig, dirt=1.15)
    r, h, c, n = rig, rig["hips"].y, rig["chest"].y, rig["neck"].y
    spine = chain("hips", "spine", "chest", soft=.06)

    # ---- legs: charcoal breeches with patched knees, rag-wound shins, soft shoes
    creased(s, LEG, [(.0, .080), (.5, .071), (1.0, .060), (1.2, .062), (1.4, .054)], CHARCOAL, chain("hips", *LEG, soft=.055), rows=13, crumple=.09, turns=4.5)
    knee = lambda u, v: along(r, LEG, .84 + .30 * v) + Vector((sin((u - .5) * 2.5) * .068, 0, cos((u - .5) * 2.5) * .072))      # noqa: E731
    for side, tone in (("L", LEATHER), ("R", DUSK)):
        with s.side(side):
            patch(s, knee, (.10, .1, .92, .9), tone, chain(*LEG, soft=.055), inside=tuple(r["shin.L"]), lift=.006, thread=THREAD)
    boot(s, LEATHER, top=0, width=.047, length=.235, toe=.85, sole="#1f1712")
    creased(s, LEG, [(1.62, .061), (1.85, .055), (2.02, .054)], LEATHER, chain(*LEG, soft=.04), rows=6, crumple=.07, turns=2)
    for side, seed in (("L", 1), ("R", 4)):
        wraps(s, LEG, 1.22, 1.70, .063, .058, RAG if side == "R" else tint(RAG, .8), "shin.L", which=side, turns=5, tilt=.014, seed=seed, tail=.07 * (side == "R"))
    with s.side("R"):                                        # knives strapped to the right thigh
        mid = along(r, LEG, .50)
        for y in (.030, -.030):
            s.ring((mid.x, mid.y + y, mid.z), .078, .0045, STRAP, "thigh.L", height=.020, sides=12, tube=4, rot=(4, 0, 4))
        for deg, dy in ((62, 0), (98, .008)):
            with s.at((mid.x + sin(radians(deg)) * .080, mid.y + dy, mid.z + cos(radians(deg)) * .080), rot=(0, deg, 3)):
                throwing_knife(s, "thigh.L", sheath=True)

    # ---- scuffed jerkin, buckled off-centre, over a quilted plum coat
    body = Shell([(h - .02, .148, .126, .130), (h + .05, .134, .114, .114), (c - .06, .136, .116, .114), (c + .03, .157, .132, .126), (c + .12, .165, .132, .130),
                  (c + .19, .148, .112, .120), (c + .235, .100, .090, .094)])
    body.build(s, JERKIN)
    s.limb([(body.at(y, d, .002), (.005, .004)) for y, d in ((h + .06, 12), (c - .05, 15), (c + .04, 19), (c + .12, 25), (c + .19, 33))], M.plain("#141112"), spine, sides=4)
    for i, (y, tilt) in enumerate(((c - .045, 3), (c + .015, -2), (c + .080, 5))):
        pts, out = strap(s, body, [(y, -6), (y + .001 * tilt, 16), (y + .002 * tilt, 40)], STRAP, width=.011, thick=.005, bone=spine)
        buckle(s, pts[2], out[2], pts[3] - pts[1], IRON, spine, size=(.024, .030), bar=.0036)
    # Coat tails: leather over plum, longest behind, every hem torn differently.
    for i, (deg, wide, low, tone) in enumerate(((-84, 60, .235, DUSK), (84, 56, .215, DUSK), (-146, 66, .330, DUSK), (146, 66, .310, DUSK),
                                                (-32, 46, .205, JERKIN), (31, 42, .165, JERKIN), (-112, 48, .255, JERKIN), (112, 52, .275, JERKIN))):
        under = tone is DUSK

        def panel(u, v, deg=deg, wide=wide, low=low, i=i, under=under):
            a = radians(deg + (u - .5) * wide * (1 + .10 * v))
            g = 1 + (.33 if under else .36) * v + .025 * sin(pi * u) + .018 * sin(9 * u + 4 * v + i) - .05 * under
            return Vector((sin(a) * .150 * g, h + .055 - low * v + .055 * ragged(u, 4, i * 1.3) * smoothstep(.6, 1, v), cos(a) * .132 * g))
        cloth(s, panel, 6, 4, .010, tone, skirt(), inside=(0, .8, 0), lining=DEEP, fade=(.78, 1.08), dirt=1.3)
    sash(s, r)
    # One heavy belt, slung low on the right, with what he needs to hand.
    slung, ring = skirt(), ((0, h + .026, .002), (.170, .149))
    s.ring(*ring, .0075, STRAP, slung, height=.034, sides=22, tube=4, rot=(0, 0, 11))
    buckle(s, *on_ring(*ring, 24, 11, .006), IRON, slung, size=(.036, .044), bar=.005)
    pouch(s, LEATHER, (-.190, h - .020, .058), size=(.062, .078, .046), rot=(4, -68, 4), button=IRON, bone=slung)
    pouch(s, STRAP, (-.196, h - .012, -.030), size=(.052, .062, .040), rot=(4, -98, -6), button=None, bone=slung)
    # Bandolier over his left shoulder: three more knives, one loop empty.
    pts, out = strap(s, body, [(c + .15, 54), (c + .11, 45), (c + .02, 20), (c - .06, -12), (h + .10, -44), (h + .075, -84)], STRAP, width=.021, thick=.009)
    for k in (2, 3, 4, 5):
        way = (pts[k + 1] - pts[k - 1]).normalized()
        z = out[k]
        if k != 4:
            with s.at(pts[k] + z * .010, matrix=_axes(way * .25 + Vector((0, 1, 0)), z)):
                throwing_knife(s, spine)
        s.limb([(pts[k] - way * .009 + z * .010, (.017, .006)), (pts[k] + way * .009 + z * .010, (.017, .006))], LEATHER, spine, sides=6, front=lambda i, z=z: z)

    # ---- arms: plum sleeves, one leather bracer, one arm in rags
    creased(s, ARM, [(0, .046), (.4, .050), (.85, .054), (1.1, .056), (1.35, .050), (1.9, .036)], DUSK, chain(*ARM, soft=.045), rows=14, crumple=.10, turns=5)
    with s.arm_space("forearm.L", "L"):
        s.body([(-.040, .058, .060), (-.052, .059, .061), (-.130, .051, .052), (-.205, .042, .043), (-.222, .043, .044)], JERKIN, "forearm.L", sides=12, crease=40, cap_color=SOOT, dent=(.004, .05))
        for y, rad in ((-.075, .0575), (-.130, .0525), (-.185, .0455)):
            s.ring((0, y, 0), rad, .004, STRAP, "forearm.L", height=.014, sides=11, tube=4, rot=(5, 0, 6))
            s.box((.020, y, rad + .002), (.020, .020, .008), IRON, "forearm.L", bevel=.002, rot=(0, 18, 0))
    wraps(s, ARM, 1.18, 1.97, .056, .039, RAG, "forearm.L", which="R", turns=8, tail=.09, seed=3)
    hand(s, SKIN, size=.96)
    bound_hand(s, SKIN, RAG)
    for side in "LR":
        r.add("dagger." + side, "hand." + side, r.grip(side))
    with s.held("R"):
        dagger(s, "dagger.L", length=.345, width=.038, point=.30, belly=.04)
    with s.held("L"):
        dagger(s, "dagger.L", length=.285, width=.043, point=.16, chipped=.012)

    # ---- the face: tired eyes over a kerchief, deep in a frayed hood
    k = .95
    neck(s, SKIN, .052)
    face = len(s.parts)
    head(s, SKIN, scale=k, ears=0, eyes="#4a5a60", brow="#1f1815", age=.6, stubble=.3, gaunt=.7, frown=1.1, eye_size=.84, wide=.97, weather=.7)
    scar(s, s.parts[face], [(-.030, .236), (-.042, .214), (-.052, .194)], WELT, scale=k)
    kerchief(s, SOOT, k)
    with head_space(s, k):
        fringe(s, ((-.100, .150, .010), (-.086, .105, .012), (-.064, .130, .030), (-.030, .070, .034), (.062, .060, .016), (.084, .120, .006), (.100, .165, -.004)), HAIR)
    rows = [(.336, .206, -.050, .118, .146, -.040), (.372, .134, -.070, .092, .165, -.028), (.384, .030, -.075, .015, .174, -.008),
            (.364, -.080, -.070, -.070, .171, 0), (.308, -.166, -.055, -.138, .148, 0), (.226, -.222, -.030, -.180, .104, 0), (.146, -.250, .010, -.208, .050, 0),
            (.074, -.246, .074, -.246, .004, 0)]
    top = hood(s, rows, PLUM, lining=DEEP, scale=k, peak=.026, torn=.028, seed=5)
    with head_space(s, k):
        patch(s, top, (.24, .34, .40, .58), DUSK, "head", inside=(0, .14, 0), thread=THREAD, size=.0040)
    cowl(s, tint(PLUM, .82), [(n - .095, .145, .118, .135), (n - .050, .172, .172, .164), (n + .000, .154, .164, .162), (n + .045, .130, .136, .150), (n + .075, .112, .106, .142)],
         seed=3, depth=.10)

    # ---- a short crooked mantle, longer over his right arm, and the rag of a cape
    over = shoulder_bone(.09, .22, .94)
    drape(s, PLUM, [(.104, n + .006), (.130, n - .025), (.152, n - .070), (.164, n - .120), (.170, n - .165)],
          [(.090, n + .034), (.200, n + .002), (.274, n - .054), (.330, n - .135), (.360, n - .215)],
          [(.100, n + .038), (.134, n + .000), (.156, n - .065), (.170, n - .150), (.178, n - .230)], lining=DEEP, torn=.11, notches=13, depth=.07, seed=4, bone=over,
          long=lambda a: .075 * max(0, -sin(a)) - .035 * max(0, sin(a)))
    brooch(s, (.004, n - .084, .174), (70, 4, -20), IRON, STEEL, .021)
    fn, hang = cloak(s, tint(PLUM, .88), top=n - .10, hem=.45, pin=c + .02, width=(.165, .285), back=(.152, .220), lining=DEEP, folds=5, depth=.030, wrap=.11, joints=2,
                     stiff=.34, drag=1.15, torn=.26, notches=7, slant=.10, seed=6, limit=(6, 58), nv=10)
    patch(s, fn, (.56, .40, .76, .62), DUSK, hang, inside=(0, 1, 9), thread=THREAD, size=.0040, columns=7)

    # ---- motion
    ready = dict(hips=(0, -.095, 0), hips_r=(6, -24, 0), spine=(10, 2, 0), chest=(7, 4, 0), head=(-17, 20, 0),
                 arm_L=(.34, -.34, .62), elbow_L=(1, -.4, -.3), aim_L=(-.62, .42, .66), edge_L=(.1, -.5, .9),
                 arm_R=(.62, -.58, .02), elbow_R=(1, .1, -.6), aim_R=(.05, .22, 1), edge_R=(.1, -1, .1),
                 foot_L=(.07, 0, .17), foot_R=(.10, 0, -.15), splay_L=6, splay_R=42)
    rig.stance = ready
    return dict(sculpt=s, height=rig.height + .03, stride=2.9, clips={
        "idle": idle(rig, seconds=2.8, breath=1.3, sway=2.2, look=12, extra=lambda t: twirl(t, ready)),
        "walk": prowl(rig), "attack": lunge(rig, ready), "attack2": whirl(rig, ready), "hurt": hurt(rig, power=1.2), "dead": crumple(rig, ready),
    })


# ------------------------------------------------------------------------------ motion
def twirl(t, ready):
    """Once a loop the right-hand knife spins around his fingers."""
    k = smoothstep(.52, .70, t)
    lift = sin(pi * smoothstep(.44, .78, t))
    a = ready["arm_R"]
    return {"dagger.R": (360 * k if k < 1 else 0, 0, 0), "arm_R": (a[0] - .10 * lift, a[1] + .16 * lift, a[2] + .22 * lift)}


def prowl(rig):
    """Bent double, head up, both blades swept back."""
    low = dict(hips=(0, -.115, .02), hips_r=(8, 0, 0), spine=(8, 0, 0), chest=(10, 0, 0), neck=(-8, 0, 0), head=(-24, 0, 0), foot_L=(.02, 0, 0), foot_R=(.02, 0, 0),
               aim_L=(.30, -.70, -.64), aim_R=(.30, -.70, -.64), edge_L=(.6, -.5, .6), edge_R=(.6, -.5, .6))
    gait = run(rig, low, stride=2.9, lean=24, bob=.024, arms=.15, lift=.27, twist=13, carry_L=(.46, -.68, -.28), carry_R=(.46, -.68, -.28))

    def pose(t):                                # bent this low his thighs pass the level, which would fling the side tails over his belt
        p = solve(rig, gait.pose(t))
        for j in ("skirt.L", "skirt.R"):
            q = p.local[j]
            p.local[j] = Quaternion().slerp(q, min(1.0, radians(30) / max(1e-6, q.angle)))
        return p
    return Clip(gait.seconds, pose, True, travel=gait.travel)


def lunge(rig, ready):
    """Coil on the back foot, then the whole body goes out behind the point."""
    coil = dict(ready, hips=(.02, -.175, -.12), hips_r=(6, -44, 0), spine=(12, -10, 0), chest=(6, -16, 0), head=(-16, 62, 0), elbow_R=(.7, .5, -1),
                foot_L=(.06, 0, .20), foot_R=(.10, 0, -.24), splay_R=55)
    coil = toward(rig, coil, arm_R=(.30, -.42, -.42), aim_R=(-.05, .06, 1), edge_R=(.2, -1, 0), arm_L=(-.05, -.22, .84), aim_L=(-.9, .35, .30))
    stab = dict(ready, hips=(0, -.200, .30), hips_r=(16, 24, 0), spine=(8, 12, 0), chest=(2, 20, 0), head=(-14, -46, 0), elbow_R=(.8, -.6, 0), elbow_L=(.6, .4, -1),
                foot_L=(.06, 0, -.30), foot_R=(.02, 0, .52), toe_L=34, splay_L=20, splay_R=8)
    stab = toward(rig, stab, arm_R=(-.20, -.04, .98), aim_R=(-.04, .04, 1), edge_R=(.4, -1, 0), arm_L=(.55, .02, -.78), aim_L=(.45, .30, -.9), edge_L=(.3, -1, 0))
    step = dict(coil, hips=(.01, -.16, .08), hips_r=(12, -8, 0), chest=(8, 2, 0), head=(-20, 10, 0), foot_R=(.05, .10, .10),
                foot_L=(.06, 0, 0), arm_R=(.34, -.26, .24), toe_L=12)
    rip = toward(rig, dict(stab, hips=(0, -.19, .26)), arm_R=(.35, -.18, .85), aim_R=(.85, .10, .6), edge_R=(.8, -.3, -.8))
    back = dict(foot_R=(.10, .06, .10), hips=(0, -.12, .08))
    return keys(16 / 24, [(0, {}), (.26, coil, "stop"), (.40, step), (.50, stab, "hit"), (.64, rip, "stop"), (.82, back), (1, {}, "stop")], base=ready, impact=.5)


def whirl(rig, ready):
    """A spinning leap: the left blade opens the guard, the right one follows it round."""
    seconds, impact = 19 / 24, 10 / 19
    out = dict(hips_r=(6, 0, 0), spine=(4, 0, 0), chest=(2, 0, 0), foot_L=(.08, 0, .10), foot_R=(.08, 0, -.12), splay_L=16, splay_R=24)
    wound = dict(hips=(0, -.20, -.02), hips_r=(12, 26, 0), spine=(12, 14, 0), chest=(8, 22, 0), head=(-20, -46, 0),
                 arm_L=(.40, -.30, -.40), aim_L=(.2, .1, -1), arm_R=(-.34, -.20, .60), aim_R=(-.9, .2, .3), root=(0, 0, 0), root_r=(0, 0, 0))
    wide = dict(out, head=(-4, -14, 0), arm_L=(.95, .04, .22), elbow_L=(.2, -.6, -1), aim_L=(.62, .05, .85), edge_L=(-.4, -.1, 1),
                arm_R=(.95, -.10, -.08), elbow_R=(.2, -.6, -1), aim_R=(.75, .05, -.62), edge_R=(-.5, -.1, -1))
    land = dict(out, hips=(0, -.19, .04), hips_r=(14, -10, 0), chest=(10, -16, 0), head=(-20, 22, 0), root=(0, 0, 0), root_r=(0, -360, 0),
                arm_L=(.70, -.30, -.40), aim_L=(.6, .2, -.8), arm_R=(.92, -.16, .16), aim_R=(.9, .1, .1), foot_L=(.08, 0, .22), foot_R=(.10, 0, -.18))
    return keys(seconds, [(0, {}), (.22, wound, "stop"), (.34, dict(wide, root=(0, .10, .05), root_r=(0, -72, 0), hips=(0, -.06, 0), free=.55)),
                          (.44, dict(wide, root=(0, .15, .08), root_r=(0, -165, 0), hips=(0, -.03, 0), free=.75)),
                          (impact, dict(wide, root=(0, .06, .06), root_r=(0, -252, 0), hips=(0, -.10, 0), free=.3)),
                          (.66, land, "stop"), (.76, dict(land, hips=(0, -.17, .03)), "stop"), (1, dict(root_r=(0, -360, 0)), "stop")], base=ready, impact=impact)


def crumple(rig, ready, seconds=1.1):
    """Reels, folds up around the wound and pitches onto his front, one knee drawn up; one knife skitters away."""
    reel = dict(hips=(.03, -.08, -.08), hips_r=(-6, -10, 6), spine=(-14, -8, 4), chest=(-14, -12, 6), head=(-10, -10, 8),
                arm_L=(.80, .20, .30), arm_R=(.72, .05, .28), foot_R=(.10, 0, -.24))
    fold = dict(root=(0, 0, 0), root_r=(10, 0, -4), hips=(.02, -.38, 0), hips_r=(20, -10, 0), spine=(24, 0, 0), chest=(20, 0, 0), head=(14, 0, 4),
                arm_L=(-.10, -.55, .46), aim_L=(-.7, -.3, .5), arm_R=(.42, -.62, .30), foot_L=(.06, 0, .06), foot_R=(.10, 0, -.24), toe_R=46)
    side = dict(ready, root=(0, .205, -.44), root_r=(88, 0, 0), hips=(0, 0, 0), hips_r=(0, 20, 0), spine=(-2, 4, 0), chest=(-3, 4, 0),
                neck=(-4, 12, 6), head=(-6, 26, 10), elbow_L=(.2, -1, -.3), elbow_R=(1, -.2, -.2), free=1.0,
                foot_L=(.16, .30, .10), foot_R=(.02, .02, .08), toe_L=60, toe_R=70, splay_L=50, splay_R=14)
    side["skirt.F"], side["skirt.R"], side["skirt.B"] = (44, 0, 0), (0, 0, 8), (-20, 0, 0)       # coat front on the ground, tails under the cape
    side = toward(rig, side, arm_L=(.74, -.42, .46), aim_L=(-.20, .02, 1), edge_L=(1, 0, .2), arm_R=(.50, -.12, .80), aim_R=(-.9, 0, .5), edge_R=(.5, -.1, .9))
    base = keys(seconds, [(0, {}), (.16, reel, "stop"), (.42, fold), (.70, side, "hit"), (.79, {**side, "root": (0, .225, -.44), "root_r": (85, 0, 0)}),
                          (.90, side, "stop"), (1, side, "stop")], base={**BASE, **ready})
    landing = Vector((-.62, .030, .98))

    def pose(t):
        body = dict(base.pose(t))
        x, y, z = body.get("root", (0, 0, 0))
        body["root"] = (x, y + .065 * sin(pi * smoothstep(.24, .64, t)), z)      # the front foot would dig in as he tips over it
        p = solve(rig, body)
        if t > .30:                             # the dropped knife: slips, tumbles, lies flat
            k = smoothstep(.30, .66, t)
            grip = p.world_pos("dagger.R")
            spot = grip.lerp(landing, k) + Vector((0, .20 * sin(pi * k), 0))
            flat = turn(0, -150, 0).to_quaternion() @ turn(0, 0, 90 + 30).to_quaternion()
            spin = turn(0, 540 * (1 - k), 0).to_quaternion()
            place(p, "dagger.R", spot, p.world_rot("hand.R").slerp(spin @ flat, smoothstep(.0, .35, k)))
        return p
    return Clip(seconds, pose, False)
