"""Warrior: a campaigner in dented plate over mail, dull red surcoat and torn cape, horsehair crest, notched sword and chipped shield."""
from math import cos, pi, sin

from body import (LEG, along, arm, belt, boot, bracer, cape, hand, head_point, head_space, leg, neck, pauldron, pouch, robe, shield, sword,
                  torso)
from kit import M, Sculpt, mix, ragged, rough, smoothstep, tint
from rig import Humanoid, chain, dead, hurt, idle, keys, run, skirt

STEEL, DARK_STEEL, BRASS = M.metal("#959b9f"), M.metal("#666c71"), M.metal("#94703a")
RED, DEEP_RED, BONE = M.cloth("#8a2a26"), M.cloth("#4e1c1c"), M.wood("#b9a98a")
MAIL, LEATHER, DARK = M.mail("#7d838a"), M.leather("#573a26"), M.plain("#0f0d0b")
PELT = M.fur("#4a3b2e")
DENT = dict(cuts=1, dent=(.0045, .07))


def build():
    rig = Humanoid(leg=1.07, shoulders=1.13, arm=1.03)
    s = Sculpt(rig)
    r = rig
    c, h = r["chest"].y, r["hips"].y

    # Mail under everything, then a beaten breastplate on top of it.
    torso(s, MAIL, chest=.180, waist=.148)
    leg(s, M.cloth("#4a3f34"), radius=.076)
    arm(s, MAIL, radius=.056)
    neck(s, MAIL, .060)
    s.body([(c - .115, .150, (.126, .115)), (c - .100, .156, (.134, .120)), (c - .02, .174, (.154, .130)), (c + .08, .197, (.170, .142)),
            (c + .16, .190, (.150, .138)), (c + .212, .142, (.108, .112)), (c + .222, .132, (.098, .104))],
           [DARK_STEEL, STEEL, STEEL, STEEL, STEEL, DARK_STEEL], "chest", sides=22, square=2.45, crease=45, fade=(.80, 1.05), **DENT)
    s.limb([((0, c - .09, .126), (.007, .008)), ((0, c + .07, .171), (.009, .012)), ((0, c + .20, .118), (.006, .008))], STEEL, "chest", sides=4, crease=10)
    for k in (-1, 1):       # shoulder straps and their buckles, rivets down the sides
        s.limb([((.092 * k, c + .02, .152), (.017, .006)), ((.100 * k, c + .12, .144), (.017, .006)), ((.092 * k, c + .215, .086), (.017, .006)),
                ((.088 * k, c + .235, .0), (.017, .006)), ((.092 * k, c + .19, -.105), (.017, .006))], LEATHER, "chest", sides=6, square=3)
        s.box((.098 * k, c + .095, .154), (.046, .030, .012), BRASS, "chest", rot=(-10, 14 * k, 0), bevel=.004)
        for i in range(3):
            s.ball((.146 * k, c - .055 + .062 * i, .098 + .008 * i), .0085, DARK_STEEL, "chest", sides=6, rows=4)
    # A long gouge somebody left in it.
    s.limb([((-.105, c + .115, .150), (.002, .003)), ((-.060, c + .060, .167), (.006, .003)), ((-.012, c - .010, .163), (.002, .003))], M.metal("#33302d"), "chest", sides=4)

    # Mail skirt, a surcoat faded to brick over it, two plates on straps.
    robe(s, MAIL, hem=.47, waist=(.158, .136), flare=(.205, .185), folds=8, depth=.030, torn=.045, notches=17)
    for z, drop in ((1, .43), (-1, .47)):
        s.sheet(lambda u, v, z=z, drop=drop: ((u - .5) * (.18 + .05 * v) + .006 * sin(v * 6), h + .05 - (drop - .085 * ragged(u, 5, 3.0 + z)) * v,
                                              z * (.150 + .066 * v + .010 * cos(u * 3 * pi) * v)), 12, 9, .012, [RED, DEEP_RED],
                skirt(), colors=lambda u, v: int(v > .90 or abs(u - .5) > .44), fade=(.72, 1.05), dirt=1.3)
    belt(s, LEATHER, size=(.168, .148), height=.052, buckle=BRASS)
    s.limb([((-.03, h + .045, .168), (.016, .005)), ((-.045, h - .02, .180), (.016, .005)), ((-.050, h - .13, .196), (.014, .005))], LEATHER, skirt(), sides=6, square=3)
    pouch(s, LEATHER, (-.165, h + .005, .060), size=(.07, .08, .05), rot=(0, -66, 0), button=DARK_STEEL)
    with s.side("LR"), s.at((.156, h + .030, .020), rot=(0, 74, 0)):
        for i in range(3):
            s.box((0, -.048 - .056 * i, .020 + .010 * i), (.150 - .010 * i, .074, .014), STEEL, skirt(), bevel=.006, rot=(-9, 0, 0), taper=(1.05, 1), **DENT)
        for x in (-.045, .045):
            s.ball((x, -.045, .034), .008, BRASS, skirt(), sides=6, rows=4)

    # Legs: greaves strapped over boots, mail showing behind the knee.
    with s.side("LR"):
        s.limb([(along(r, LEG, .36), .086), (along(r, LEG, .42), .088), (along(r, LEG, .62), .082), (along(r, LEG, .82), .072)],
               [DARK_STEEL, STEEL, STEEL], "thigh.L", sides=12, square=2.3, crease=40, cap_color=DARK)
        s.limb([(along(r, LEG, 1.17), .068), (along(r, LEG, 1.22), .071), (along(r, LEG, 1.45), .069), (along(r, LEG, 1.80), .056)],
               [DARK_STEEL, STEEL, STEEL], "shin.L", sides=12, square=2.3, crease=40, cap_color=DARK, dent=(.004, .06))
        knee = r["shin.L"]
        s.ball((knee.x, knee.y, knee.z + .036), (.060, .062, .054), STEEL, "shin.L", sides=12, rows=8, dent=(.003, .05))
        s.limb([((knee.x + .045, knee.y, knee.z + .02), (.006, .036)), ((knee.x + .088, knee.y + .004, knee.z + .006), (.004, .026))], DARK_STEEL, "shin.L", sides=8)
        for t in (1.30, 1.62):
            at = along(r, LEG, t)
            s.ring((at.x, at.y, at.z), .071 if t < 1.5 else .066, .006, LEATHER, "shin.L", height=.022, sides=14)
    boot(s, LEATHER, top=.20, shaft=.064, width=.058, sole="#241811")

    # Arms: three lames on the left where blows land, two on the sword side.
    pauldron(s, STEEL, size=.120, plates=3, trim=DARK_STEEL, which="L", dent=(.0045, .07))
    pauldron(s, STEEL, size=.110, plates=2, trim=DARK_STEEL, which="R", dent=(.0045, .07))
    bracer(s, STEEL, start=.22, end=.94, radius=.060, trim=DARK_STEEL, dent=(.004, .05))
    with s.arm_space("forearm.L"):
        s.ball((.026, .004, 0), (.038, .044, .046), STEEL, "forearm.L", sides=12, rows=8, dent=(.003, .05))
        for y in (-.085, -.170):
            s.ring((0, y, 0), .060 if y > -.1 else .054, .005, LEATHER, "forearm.L", height=.018, sides=14)
    hand(s, LEATHER, size=1.0, knuckles=DARK_STEEL)

    # Bascinet: pointed skull, dog-eared visor with a slit, mail hanging to the shoulders.
    with head_space(s, .98):
        s.body([(-.03, .110, .105), (.05, .136, .142), (.20, .146, .158), (.23, .138, .148)], DARK, "head", sides=18)
        s.body([(.150, .158, (.166, .186)), (.170, .162, (.172, .190)), (.215, .160, (.168, .190)), (.275, .143, (.148, .172)), (.330, .108, (.110, .134)),
                (.375, .062, (.062, .084), 0, -.012), (.402, .022, (.020, .030), 0, -.022), (.410, .006, .006, 0, -.024)], [DARK_STEEL, STEEL], "head",
               sides=26, square=2.1, crease=45, cuts=1, dent=(.0050, .09))
        s.sheet(lambda u, v: ((.164 + .006 * (1 - v)) * sin(pi * (.40 + 1.2 * u)), -.040 + .210 * v, .002 + (.190 + .010 * (1 - v)) * cos(pi * (.40 + 1.2 * u))), 20, 3, .012,
                STEEL, "head", dent=(.003, .07))
        # The visor: a blunt wedge, hinged at the temples.
        def visor(u, v):
            a = (u - .5) * pi * 1.12
            beak = .050 * smoothstep(1.0, .35, v) * smoothstep(0, .30, v) * max(0, cos(a)) ** 5
            return (.166 * sin(a) * (.95 + .05 * v), -.050 + .185 * v, .010 + (.176 + beak) * cos(a) - .030 * (1 - v) ** 2 * cos(a))
        s.sheet(visor, 26, 9, .010, [STEEL, DARK_STEEL], "head", colors=lambda u, v: int(v < .10), crease=30, dent=(.0035, .06))
        s.limb([(tuple(p), (.006, .005)) for p in (visor(.10 + .08 * i, 1.0) for i in range(11))], DARK_STEEL, "head", sides=6)
        s.limb([((-.150, .176, .080), (.006, .005)), ((-.095, .180, .148), (.007, .006)), ((0, .182, .177), (.008, .007)), ((.095, .180, .148), (.007, .006)),
                ((.150, .176, .080), (.006, .005))], DARK_STEEL, "head", sides=6)
        for k in (-1, 1):
            for i in range(4):
                for j in range(2 if i < 3 else 1):
                    u = .5 + k * (.055 + .042 * i)
                    x, y, z = visor(u, .30 - .13 * j + .02 * i)
                    s.ball((x, y, z + .004), (.0062, .0062, .0045), DARK, "head", sides=6, rows=4, dirt=0)
            s.lathe([(.001, -.008), (.024, -.006), (.022, .006), (.010, .012), (.001, .013)], BRASS, "head", center=(.172 * k, .125, .006), rot=(0, 0, -90 * k), sides=10)
        # Mail curtain.
        s.body([(.100, .150, (.120, .172)), (.040, .150, (.110, .170)), (-.040, .150, (.108, .158)), (-.100, .205, (.165, .196)), (-.150, .262, (.222, .240)),
                (-.185, .285, (.246, .262))], MAIL, chain("chest", "neck", "head", soft=.05), sides=26, square=2.3, crease=60,
               shape=lambda a, t: 1 + .035 * smoothstep(.4, 1, t) * cos(9 * a), lift=lambda a, t: .040 * ragged(a / (2 * pi), 15, 5) * smoothstep(.8, 1, t), cap=(False, True))
    # Horsehair crest on its own swinging chain: many thin hanks, not one lump.
    pts = [head_point(s, p, .98) for p in ((0, .400, -.025), (0, .490, -.105), (0, .440, -.235), (0, .280, -.320), (0, .090, -.345))]
    plume = r.dangle("plume", "head", pts, stiff=.55, drag=.8, limit=(-30, 50))
    s.lathe([(.013, -.030), (.017, .0), (.012, .030)], BRASS, "head", center=tuple(head_point(s, (0, .408, -.022), .98)), sides=10)
    HAIR = M.fur("#7d2a24")
    for i in range(11):
        a, k = 2.4 * i, (i % 5) / 4
        out, cut = .007 + .020 * (i / 10) ** .5, .74 + .26 * k
        path = []
        for j, p in enumerate(pts):
            spread = (.25, 1.0, 1.35, 1.25, 1.5)[j]
            q = pts[max(0, j - 1)].lerp(p, 1 if j < 4 else cut * 1.0)
            path.append((q.x + out * spread * cos(a), q.y + out * spread * sin(a) * .7, q.z + out * .4 * sin(a * 1.7)))
        s.tube(path, [.008, .019, .020, .014, .002], tint(HAIR, .72 + .5 * k), chain("head", *plume, soft=.05), sides=6, grain="y")

    # Cape under a scrap of wolf pelt.
    cape(s, RED, lining=DEEP_RED, hem=.20, width=(.185, .31), back=(.155, .235), torn=.17, notches=8, columns=30, depth=.034, dirt=1.4, dent=(.006, .11))
    n = r["neck"].y
    for i in range(30):
        a = pi * (.42 + 1.16 * i / 29) + (.05 if i % 2 else -.05)
        lay = i % 3
        x, z = (.182 + .022 * lay) * sin(a), (.150 + .018 * lay) * cos(a) - .020
        y = n - .010 - .030 * lay - .030 * abs(sin(a))
        s.limb([((x * .72, y + .045, z * .72), .020), ((x, y + .012, z), .030), ((x * 1.20, y - .050, z * 1.22), .020), ((x * 1.24, y - .100 - .02 * (i % 2), z * 1.28), .002)],
               tint(PELT, .75 + .22 * lay), "chest", sides=6, crease=70, grain="y")
    for k in (-1, 1):
        s.lathe([(.001, -.010), (.027, -.008), (.030, .003), (.014, .010), (.001, .012)], BRASS, "chest", center=(.128 * k, n - .085, .150), rot=(74, 18 * k, 0), sides=12)

    with s.held("R"):
        sword(s, length=.74, width=.074, thick=.022, steel="#a9b0b6", guard=DARK_STEEL, pommel=DARK_STEEL, grip="#38261a", guard_width=.23, chipped=.011, fuller="#7b8187")
    heater = [(-.80, .92), (-.42, .98), (0, 1.02), (.42, .98), (.80, .92), (.85, .55), (.84, .20), (.76, -.16), (.60, -.50), (.34, -.84), (0, -1.12),
              (-.34, -.84), (-.60, -.50), (-.76, -.16), (-.84, .20), (-.85, .55)]
    shield(s, outline=heater, size=.255, face=M.wood("#83302a"), rim=DARK_STEEL, back="#4b3524")
    ln = (r["hand.L"] - r["forearm.L"]).length
    with s.arm_space("forearm.L", "L", offset=(.062, -ln * .55, 0)), s.at(rot=(0, 90, 0)):
        s.plate([(-.026, .185), (.026, .185), (.024, .062), (.150, .058), (.150, .012), (.024, .014), (.016, -.215), (-.016, -.215), (-.024, .014), (-.150, .012), (-.150, .058), (-.024, .062)],
                .010, BONE, "forearm.L", at=(0, 0, .046), dome=.024, bevel=.002)
        for x, y in ((-.165, .20), (.165, .20), (-.175, .02), (.175, .02), (-.095, -.17), (.095, -.17)):
            s.ball((x, y, .030), .011, DARK_STEEL, "forearm.L", sides=6, rows=4)
        for (x0, y0), (x1, y1) in (((-.12, .15), (-.02, .06)), ((.05, -.02), (.12, -.13)), ((.03, .16), (.10, .11))):    # sword cuts down to pale wood
            s.limb([((x0, y0, .040), (.002, .004)), (((x0 + x1) / 2, (y0 + y1) / 2, .053), (.006, .005)), ((x1, y1, .040), (.002, .004))], M.wood("#a98a62"), "forearm.L", sides=4, dirt=.3)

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
    return dict(sculpt=s, height=rig.height + .03, stride=2.9, clips={
        "idle": idle(rig), "walk": run(rig, charge, stride=2.9, swing_L=.3, swing_R=.7, carry_L=(.28, -.46, .48), carry_R=(.42, -.62, .12)),
        "attack": attack, "attack2": attack2, "hurt": hurt(rig), "dead": dead(rig),
    })
