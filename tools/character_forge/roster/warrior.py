"""Warrior: steel sallet with a gold trim and a big red plume, engraved plate over mail, red cape, broadsword and shield."""
from math import cos, pi, sin

from body import (along, arm, belt, bracer, boot, cape, hand, head_space, leg, neck, pauldron, robe, shield, sword, torso, LEG)
from kit import Sculpt, mix, tint
from rig import Humanoid, chain, dead, hurt, idle, keys, run, skirt

STEEL, DARK_STEEL, GOLD = "#b4bfca", "#6f7a86", "#d9a53d"
RED, DEEP_RED = "#b3262a", "#741a20"
MAIL, LEATHER, DARK = "#59616b", "#6b4128", "#15120f"


def build():
    rig = Humanoid(shoulders=1.10, arm=1.02)
    s = Sculpt(rig)
    r = rig

    # Mail under everything, then plate on top of it.
    torso(s, MAIL, chest=.178, waist=.146)
    leg(s, MAIL, radius=.076)
    arm(s, MAIL, radius=.055)
    neck(s, MAIL, .064)
    c = r["chest"].y
    s.body([(c - .10, .150, (.125, .115)), (c - .02, .172, (.150, .128)), (c + .08, .196, (.168, .140)), (c + .16, .190, (.150, .136)),
            (c + .215, .140, (.105, .110)), (c + .232, .100, .088)],
           [GOLD, STEEL, STEEL, STEEL, GOLD], "chest", sides=20, square=2.5, crease=45, fade=(.82, 1.08))
    s.limb([((0, c - .09, .124), (.010, .012)), ((0, c + .07, .170), (.013, .016)), ((0, c + .20, .118), (.008, .010))], tint(STEEL, 1.15),
           "chest", sides=4, crease=10)
    for k in (-1, 1):
        s.tube([(.03 * k, c + .02, .156), (.085 * k, c + .055, .150), (.105 * k, c + .11, .134), (.06 * k, c + .15, .142)], .0065, GOLD,
               "chest", sides=5)

    # Skirt: mail hem, then a red tabard front and back, then plate tassets.
    robe(s, MAIL, hem=.50, waist=(.156, .134), flare=(.205, .185), folds=10, depth=.035, trim=DARK_STEEL, trim_height=.03)
    h = r["hips"].y
    for z in (1, -1):
        s.sheet(lambda u, v, z=z: ((u - .5) * (.17 + .05 * v), h + .05 - .37 * v - .03 * (1 - abs(u - .5) * 2) * v,
                                   z * (.146 + .062 * v + .008 * cos(u * 3 * pi) * v)), 6, 7, .014, [RED, GOLD],
                skirt(), colors=lambda u, v: int(v > .86), fade=(.8, 1.05))
    belt(s, LEATHER, size=(.166, .146), height=.06)
    with s.side("LR"):
        with s.at((.150, h + .035, .035), rot=(0, 62, 0)):
            for i in range(3):
                s.box((0, -.045 - .058 * i, .020 + .010 * i), (.150 - .008 * i, .074, .018), STEEL if i < 2 else GOLD, skirt(), bevel=.007,
                      rot=(-9, 0, 0), taper=(1.05, 1))

    # Limbs.
    with s.side("LR"):
        for t0, t1, rad, bone in ((.38, .84, .083, "thigh.L"), (1.16, 1.80, .070, "shin.L")):
            s.limb([(along(r, LEG, t0), rad * 1.04), (along(r, LEG, t0 + .06), rad * 1.07), (along(r, LEG, (t0 + t1) / 2), rad), (along(r, LEG, t1), rad * .86)],
                   [GOLD, STEEL, STEEL], bone, sides=12, square=2.3, crease=40, cap_color=DARK)
        knee = r["shin.L"]
        s.ball((knee.x, knee.y, knee.z + .038), (.062, .066, .056), STEEL, "shin.L", sides=10, rows=6)
        s.limb([((knee.x, knee.y + .045, knee.z + .088), (.012, .006)), ((knee.x, knee.y, knee.z + .102), (.016, .010)), ((knee.x, knee.y - .05, knee.z + .086), (.008, .005))],
               GOLD, "shin.L", sides=6)
    boot(s, DARK_STEEL, top=.17, shaft=.066, width=.062, toe=1.05)
    pauldron(s, STEEL, size=.118, plates=3, trim=GOLD)
    bracer(s, STEEL, start=.20, end=.98, radius=.060, trim=GOLD)
    with s.arm_space("forearm.L"):
        s.ball((.030, .004, 0), (.040, .046, .050), STEEL, "forearm.L", sides=10, rows=6)
    hand(s, DARK_STEEL, size=1.12, knuckles=STEEL)

    # Helmet.
    with head_space(s, 1.04):
        s.body([(.02, .120, .110), (.05, .140, .146), (.20, .150, .162), (.23, .140, .150)], DARK, "head", sides=20)
        s.body([(-.040, .150, (.150, .185)), (.000, .160, (.168, .190)), (.085, .164, (.176, .180)), (.128, .165, (.180, .180))],
               [GOLD, STEEL, STEEL], "head", sides=24, square=2.2, crease=40)
        s.body([(.166, .172, (.188, .192)), (.190, .174, (.190, .196)), (.215, .170, (.184, .194)), (.275, .152, (.164, .176)), (.330, .110, (.118, .130)),
                (.366, .056, (.060, .070)), (.378, .010, .010)], [GOLD, STEEL], "head", sides=24, square=2.15, crease=40)
        # The sight slit only opens at the front.
        s.sheet(lambda u, v: (.170 * sin(pi * (.42 + 1.16 * u)), .118 + .058 * v, .004 + .184 * cos(pi * (.42 + 1.16 * u))), 14, 1, .012, STEEL, "head")
        s.limb([((0, .150, .186), (.013, .010)), ((0, .06, .188), (.017, .016)), ((0, -.03, .165), (.010, .010))], GOLD, "head", sides=6)
        s.limb([((0, .20, .192), (.011, .012)), ((0, .30, .150), (.013, .014)), ((0, .378, .0), (.015, .016)), ((0, .31, -.145), (.013, .014)), ((0, .20, -.195), (.011, .012))],
               GOLD, "head", sides=6, front=(0, 1, 0))
        for k in (-1, 1):
            for i in range(3):
                s.box((.070 * k + .026 * k * i, .055 - .004 * i, .171 - .017 * i), (.008, .046, .012), DARK, "head", bevel=.001, rot=(0, 22 * k + 8 * k * i, 0))
            s.ball((.168 * k, .150, .0), (.018, .030, .030), GOLD, "head", sides=10, rows=6)
        # Plume: one swinging chain, built from overlapping feather masses.
        top = r["head"]
        pts = [top + p for p in map(lambda q: type(top)(q), ((0, .385, -.02), (0, .52, -.10), (0, .50, -.25), (0, .33, -.37), (0, .13, -.42)))]
    plume = r.dangle("plume", "head", pts, stiff=.62, drag=.7, limit=(-30, 50))
    path = [tuple(p) for p in pts]
    s.lathe([(.020, -.03), (.030, 0), (.022, .05)], GOLD, "head", center=tuple(top + type(top)((0, .39, -.012))), sides=10)
    s.tube(path, [.030, .078, .088, .066, .012], RED, chain("head", *plume, soft=.05), sides=10, shape=lambda a, t: 1 + .16 * cos(5 * a), fade=(.72, 1.15))
    for k in (-1, 1):
        s.tube([(p[0] + .045 * k * (i > 0), p[1] - .010, p[2] + .02) for i, p in enumerate(path)], [.016, .046, .054, .040, .006], mix(RED, "#ff6a4a", .25),
               chain("head", *plume, soft=.05), sides=8)

    cape(s, RED, lining=DEEP_RED, trim=GOLD, hem=.17, width=(.185, .33), back=(.150, .235))
    for k in (-1, 1):
        s.lathe([(.001, -.012), (.036, -.010), (.040, .004), (.022, .014), (.001, .016)], GOLD, "chest", center=(.125 * k, r["neck"].y - .035, .112), rot=(72, 18 * k, 0), sides=14)
    with s.held("R"):
        sword(s, length=.70, width=.098, thick=.026, guard=GOLD, guard_width=.24)
    heater = [(-.80, .92), (0, 1.02), (.80, .92), (.84, .25), (.62, -.45), (0, -1.12), (-.62, -.45), (-.84, .25)]
    shield(s, outline=heater, size=.25, face=RED, rim=GOLD, boss=None)
    ln = (r["hand.L"] - r["forearm.L"]).length
    with s.arm_space("forearm.L", "L", offset=(.062, -ln * .55, 0)), s.at(rot=(0, 90, 0)):
        s.plate([(-.035, .15), (.035, .15), (.035, .04), (.12, .04), (.12, -.03), (.035, -.03), (.022, -.17), (-.022, -.17), (-.035, -.03), (-.12, -.03), (-.12, .04), (-.035, .04)],
                .014, GOLD, "forearm.L", at=(0, 0, .066), bevel=.004)

    ready = dict(hips=(0, -.035, 0), hips_r=(0, -14, 0), chest=(2, 6, 0), head=(0, 8, 0),
                 arm_R=(.40, -.62, .34), elbow_R=(.7, -.2, -1), aim_R=(.10, .62, .80), edge_R=(0, -.55, .8),
                 arm_L=(.30, -.52, .46), elbow_L=(1, -.35, -.5), foot_L=(.05, 0, .09), foot_R=(.05, 0, -.08), splay_R=26)
    rig.stance = ready
    wind = dict(hips=(-.02, -.05, -.05), hips_r=(-4, -34, 0), spine=(-6, -14, 0), chest=(-8, -20, 6), head=(6, 40, 0),
                arm_R=(.62, .62, -.34), elbow_R=(1, .2, -.3), aim_R=(.25, .60, -.75), edge_R=(.1, .8, .5),
                arm_L=(.20, -.30, .62), foot_L=(.05, 0, .16), foot_R=(.06, 0, -.12))
    cut = dict(hips=(.03, -.085, .13), hips_r=(10, 22, 0), spine=(12, 14, 0), chest=(12, 22, -4), head=(-12, -22, 0),
               arm_R=(.02, -.28, .92), elbow_R=(1, -.2, -.3), aim_R=(-.32, -.22, .92), edge_R=(-.35, -.9, .1),
               arm_L=(.56, -.52, .05), foot_L=(.05, 0, .30), foot_R=(.06, 0, -.16), toe_R=24)
    through = dict(cut, hips_r=(12, 32, 0), chest=(16, 30, -4), arm_R=(-.38, -.62, .62), aim_R=(-.85, -.42, .25), edge_R=(-.3, -.6, -.7))
    side_wind = dict(wind, chest=(0, 34, 0), spine=(0, 14, 0), hips_r=(0, 18, 0), head=(0, -34, 0), arm_R=(-.55, -.02, .58), aim_R=(-.75, .35, -.4), edge_R=(-.4, .1, .9),
                     elbow_R=(.6, .3, .6), arm_L=(.62, -.5, -.1))
    side_cut = dict(cut, chest=(6, -20, 0), spine=(6, -12, 0), hips_r=(6, -20, 0), head=(-6, 26, 0), arm_R=(.58, -.12, .74), aim_R=(.80, .02, .55), edge_R=(.8, -.1, -.5),
                    arm_L=(.40, -.40, .45))
    attack = keys(.72, [(0, {}), (.36, wind, "stop"), (.52, cut, "hit"), (.64, through, "stop"), (1, {}, "stop")], base=ready, impact=.52)
    attack2 = keys(.72, [(0, {}), (.34, side_wind, "stop"), (.52, side_cut, "hit"), (.66, dict(side_cut, arm_R=(.92, -.20, .10), aim_R=(.75, .1, -.6)), "stop"), (1, {}, "stop")],
                   base=ready, impact=.52)
    charge = dict(aim_R=(.16, .42, .90), edge_R=None, hips_r=(0, 0, 0), chest=(0, 0, 0), head=(0, 0, 0), foot_L=(.02, 0, 0), foot_R=(.02, 0, 0))
    return dict(sculpt=s, height=1.80, stride=2.9, clips={
        "idle": idle(rig), "walk": run(rig, charge, stride=2.9, swing_L=.3, swing_R=.7, carry_L=(.28, -.46, .48), carry_R=(.42, -.62, .12)),
        "attack": attack, "attack2": attack2, "hurt": hurt(rig), "dead": dead(rig),
    })
