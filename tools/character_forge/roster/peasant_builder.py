"""Builder: a broad, black-bearded master mason with a cream headscarf, teal shirt, leather apron, tool belt, planks on the back and a sledgehammer."""
from math import cos, pi, radians, sin

from mathutils import Vector

from body import belt, boot, hand, head, head_space, leg, neck, robe, pouch
from kit import Sculpt, mix, smoothstep, tint, turn
from rig import Humanoid, hurt, idle, keys, run
from roster._commonfolk import (Surface, after, beard, both_hands, calm, eyelids, fall_front, hem, keep_above, nape_hair, over_shoulder, place, ramp, rope, slab, sleeve,
                                strap, swing_free, trunk)

SKIN, BEARD, SCARF, SCARF_DARK, SCARF_STRIPE = "#c08052", "#33271f", "#f6ebd0", "#d8bf90", "#e0aa3c"
TEAL, TEAL_DARK, APRON, APRON_TRIM = "#1f8f86", "#14605c", "#c08243", "#7a4a22"
TROUSERS, BOOT, BELT = "#75624f", "#4b2f1c", "#4a2c18"
STEEL, IRON, WOOD, PLANK, PAPER = "#a7b2bc", "#59646e", "#b57a3e", "#dba75f", "#f6ecd2"


def sledge(s, bone):
    """Sledgehammer on a long ash haft, head big enough to read from the sky."""
    s.limb([((0, 0, -.20), (.021, .024)), ((0, 0, -.16), (.017, .019)), ((0, 0, .30), (.016, .019)), ((0, 0, .795), (.017, .022))], WOOD, bone, sides=8, front=(0, 1, 0))
    for z in (-.02, .015, .05):
        s.ring((0, 0, z), .017, .005, BELT, bone, rot=(90, 0, 0), sides=8, tube=4)
    slab(s, [((0, .150, .72), (.050, .050)), ((0, .132, .72), (.064, .064)), ((0, .060, .72), (.064, .064)), ((0, .046, .72), (.052, .052)), ((0, -.046, .72), (.052, .052)),
             ((0, -.060, .72), (.064, .064)), ((0, -.132, .72), (.064, .064)), ((0, -.150, .72), (.050, .050))], [STEEL, STEEL, STEEL, IRON, STEEL, STEEL, STEEL], bone, edge=1.4)
    s.box((0, 0, .790), (.030, .040, .020), "#e9c684", bone, bevel=.004)


def headscarf(s, rig):
    """Cloth wound round the skull, low on the neck, with two tails that swing behind."""
    with head_space(s), s.at((0, .205, 0), rot=(-15, 0, 0)):
        gather = lambda a, t: 1 + .022 * (1 - t) * max(0, -cos(a)) * cos(17 * a) + .010 * cos(5 * a + 9 * t)       # noqa: E731
        s.body([(-.030, .152, (.150, .170)), (.000, .160, (.160, .178)), (.040, .160, (.158, .178)), (.080, .150, (.146, .168)), (.120, .122, (.118, .138)), (.146, .076, (.074, .088)), (.158, .010, .010)],
               [SCARF_DARK, SCARF, mix(SCARF, SCARF_DARK, .35), SCARF, mix(SCARF, SCARF_DARK, .25), SCARF], "head", sides=34, square=2.2, shape=gather, crease=22)
        rope(s, [(.162 * sin(2 * pi * i / 22), -.012, .166 * cos(2 * pi * i / 22) - .006) for i in range(22)], .023, SCARF_STRIPE, "head", closed=True, twist=33, crease=30)
        s.ball((0, -.014, -.196), (.040, .032, .030), SCARF, "head", sides=8, rows=6)
    base = rig["head"] + Vector((0, .140, -.200))
    for name, k, ln in (("tail.a", -1, .19), ("tail.b", 1, .15)):
        pts = [base + Vector((.012 * k, 0, 0)), base + Vector((.034 * k, -ln * .5, -.035)), base + Vector((.050 * k, -ln, -.050))]
        a, b = rig.dangle(name, "head", pts, stiff=.45, drag=.8, limit=(-10, 70))
        s.limb([(pts[0], (.012, .008)), (pts[1].lerp(pts[0], .3), (.030, .008)), (pts[1], (.034, .007))], SCARF, a, sides=6, front=(0, 0, 1))
        s.limb([(pts[1] + Vector((0, .012, 0)), (.034, .007)), (pts[2], (.026, .006))], SCARF_STRIPE, b, sides=6, front=(0, 0, 1))


def build():
    rig = Humanoid(leg=.93, torso=1.02, arm=1.0, shoulders=1.13, hips=1.12, neck=.8)
    r = rig
    tool = r.add("tool", "hand.R", r.grip("R"))
    s = Sculpt(rig)
    hips, chest = r["hips"].y, r["chest"].y

    leg(s, TROUSERS, radius=.080, ankle=.052)
    skin = trunk(s, TEAL, chest=.200, waist=.182, hips=.176, depth=.138, belly=.040, neck=.070)
    first = len(s.parts)
    robe(s, TEAL, hem=.565, waist=(.182, .158), flare=(.226, .205), folds=8, depth=.045, trim=TEAL_DARK, trim_height=.035, sides=28)
    swing_free(s, first)
    neck(s, SKIN, .066)
    s.ring((0, r["neck"].y - .004, .004), (.084, .084), .020, TEAL_DARK, "chest", sides=14, tube=6, rot=(12, 0, 0))

    # Apron: bib over the belly, straps crossed behind, long front panel with a pocket.
    def bib(u, v):
        half = 50 - 16 * smoothstep(.35, 1, v)
        return skin.at((u - .5) * 2 * half, hips + .045 + (chest + .105 - hips - .045) * v, .014)
    s.sheet(bib, 8, 7, .014, [APRON, APRON_TRIM], None or _torso(), colors=lambda u, v: int(v > .88 or abs(u - .5) > .44), fade=(.92, 1.05))
    front = Surface([(hips + .08, .184, .172), (.40, .220, .222)])

    def lap(u, v):
        a = (u - .5) * 2 * (62 + 6 * v)
        return front.at(a, hips + .07 + (.385 + .02 * cos(radians(a) * 3) - hips - .07) * v, .010 + .008 * v * cos(radians(a) * 6))
    s.sheet(lap, 10, 6, .014, [APRON, APRON_TRIM], hem(), colors=lambda u, v: int(v > .86 or abs(u - .5) > .44), fade=(.82, 1.05))
    s.sheet(lambda u, v: front.at((u - .5) * 46, .660 - .115 * v, .026 + .012 * v * (1 - v) * 4), 4, 3, .012, [tint(APRON, .86), APRON_TRIM], hem(), colors=lambda u, v: int(v < .3))
    for x, col, w in ((-.050, STEEL, .010), (.018, "#e8c04a", .014)):
        s.box((x, .690, .238), (w * 2, .110, .010), col, hem(), bevel=.003, rot=(0, 0, 4))
    for k in (-1, 1):
        strap(s, skin, APRON_TRIM, [(30 * k, chest + .080), *over_shoulder(r, k, front=.128, back=.132), (180, chest + .02), (180 + 70 * k, hips + .09)], width=.036, lift=.010)
        s.ball(skin.at(31 * k, chest + .078, .026), .014, "#e2b24a", "chest", sides=8, rows=5)

    # Tool belt: chisels and a mallet loop on the right, nail pouch and plumb line on the left.
    belt(s, BELT, y=hips + .060, size=(.194, .194), height=.060, buckle="#e2b24a")
    pouch(s, "#8a5227", (.196, hips - .010, .085), size=(.095, .100, .060), rot=(0, 66, 0), button="#e2b24a")
    pouch(s, "#a5682f", (.206, hips - .005, -.050), size=(.075, .080, .050), rot=(0, 100, 0), button="#e2b24a")
    for i, (z, col) in enumerate(((.080, "#d8562f"), (.030, WOOD), (-.022, "#d8562f"))):
        x = -.206 + .010 * abs(i - 1)
        s.box((x - .004, hips + .045, z), (.022, .050, .040), tint(BELT, 1.4), "hips", bevel=.005)
        s.limb([((x - .008, hips + .125, z), .016), ((x - .008, hips + .050, z), .012)], col, "hips", sides=7)
        s.limb([((x - .010, hips + .040, z), (.006, .012)), ((x - .016, hips - .085, z + .004), (.004, .017))], STEEL, "hips", sides=6)

    # Rolled sleeves over thick forearms.
    sleeve(s, TEAL, radius=.066, end=1.04)
    sleeve(s, SKIN, radius=.060, end=2.0, wrist=.044, start=.86)
    with s.arm_space("forearm.L"):
        for y0, rad in ((.022, .072), (-.012, .069)):
            s.ring((0, y0, 0), rad - .010, .018, TEAL_DARK if y0 < 0 else TEAL, "forearm.L", sides=12, tube=6, rot=(6, 0, 4))
        s.ring((0, -.205, 0), .042, .012, BELT, "forearm.L", sides=10, tube=5, height=.040)
    hand(s, SKIN, size=1.18)
    boot(s, BOOT, top=.25, shaft=.066, width=.066, length=.26, toe=1.15, cuff=tint(BOOT, 1.5))

    # The load: planks and rolled plans slung across the back.
    with s.at((0, chest + .035, -.200), rot=(-4, 0, 33)):
        for i, (x, ln, col) in enumerate(((-.062, 1.10, PLANK), (.058, .98, tint(PLANK, .84)))):
            s.box((x, .03 + .05 * i, -.010 * i), (.108, ln, .030), col, "chest", bevel=.006)
            for y in (-.30, .02, .29):
                s.box((x + .018 * (-1) ** i, y + .05 * i, -.017 - .010 * i), (.012, .150, .004), tint(col, .74), "chest", bevel=0, ao=.2)
            s.box((x, .03 + .05 * i + ln / 2 + .002, -.010 * i), (.100, .006, .024), tint(PLANK, 1.25), "chest", bevel=.001)
        for y in (-.17, .21):
            s.box((0, y, -.004), (.236, .030, .054), "#e3c68c", "chest", bevel=.006, rot=(0, 0, 3))
    with s.at((.045, chest + .075, -.258), rot=(-4, 0, -38)):
        for x, ln, rad in ((0, .50, .034), (.056, .42, .028)):
            s.limb([((x, -ln / 2, 0), rad), ((x, ln / 2, 0), rad)], PAPER, "chest", sides=10, cap_color="#b99f6b", crease=40)
            s.ring((x, .02, 0), rad, .006, "#c2452d", "chest", sides=10, tube=4, height=.022)
    strap(s, skin, BELT, [*reversed(over_shoulder(r, -1, x=.150, front=.128, back=.150)), (-6, chest + .02), (40, hips + .15), (84, hips + .11), (140, hips + .13)], width=.040, lift=.032,
          buckle=("#e2b24a", .60))

    first = len(s.parts)
    head(s, SKIN, eyes="#2a1a10", brow=BEARD, wide=1.05, jaw=1.08, nose=1.22, lips="#7a3d2c", ears=1.15)
    eyelids(s, tint(SKIN, .84), wide=1.05)
    beard(s, BEARD, length=.085, tip="#5a4636", spread=1.06, moustache="#463729", droop=.02)
    nape_hair(s, BEARD, high=.182)
    calm(s, first)
    with head_space(s):                                 # a carpenter's pencil behind the ear
        s.limb([((.160, .148, .118), .003), ((.163, .150, .098), .010), ((.170, .158, -.075), .010)], ["#f0d9a4", "#d8562f"], "head", sides=6)
    headscarf(s, rig)
    with s.held("R"):
        sledge(s, tool)
    return dict(sculpt=s, height=1.75, stride=2.6, clips=motion(rig))


def _torso():
    from rig import chain
    return chain("hips", "spine", "chest", soft=.06)


def motion(rig):
    # Leaning on the hammer, both fists on the end of the haft, admiring the work.
    rig.stance = dict(hips=(0, -.020, -.02), hips_r=(-3, 0, 0), spine=(3, 0, 0), chest=(4, 0, 0), head=(-3, 0, 0),
                      arm_R=(-.36, -.80, .58), elbow_R=(1, -.1, -.3), aim_R=(0, -.99, .04), edge_R=(.25, .1, 1),
                      arm_L=(-.30, -.50, .66), elbow_L=(1, -.3, -.3), foot_L=(.07, 0, .03), foot_R=(.07, 0, -.02), splay_L=24, splay_R=24)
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
        "walk": after(run(rig, trot, stride=2.6, seconds=.46, bob=.055, lean=14, arms=.42, twist=13, lift=.26, width=.0, swing_R=.42, carry_R=(.26, -.84, .14)), choke_up),
        "work": both_hands(rig, work, -.15, hold=regrip),
        "attack": both_hands(rig, slam, -.12),
        "hurt": both_hands(rig, hurt(rig, power=.8), -.105),
        "dead": after(fall_front(rig, height=.185, **{"skirt.F": (26, 0, 0)}), drop),
    }
