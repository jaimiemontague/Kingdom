"""Bandit: a crouching cutthroat in a torn rust-red hood and black mask, one iron shoulder plate, a fur scrap, a notched falchion and a hidden dagger."""
from math import cos, pi, radians, sin

from mathutils import Vector

from body import belt, boot, bracer, hand, head, head_space, leg, neck, pauldron, pouch
from kit import Sculpt, mix, tint, turn
from rig import Humanoid, hurt, idle, keys, run
from roster._commonfolk import (Surface, after, calm, deep_hood, edged, eyelids, fall_back, hem, keep_above, noise, over_shoulder, place, profile, ragged, ramp,
                                shag, shin_wraps, sleeve, strap, stud, torn_cape, trunk, two_faced)

RED, DEEP_RED, LINING, MASK = "#7e2a1b", "#471510", "#34100e", "#332e38"
LEATHER, HIDE, STRAPS, SHIRT = "#5e3c26", "#94683c", "#2f2018", "#9a8a6c"
FUR, FUR_TIP, IRON, RUST, GOLD = "#8f7a5e", "#b9a27c", "#7f8993", "#8a5a3c", "#d9a53d"
STEEL, EDGE, SKIN, TROUSERS, BOOT = "#97a2ac", "#f4f8fb", "#c98a60", "#49444c", "#3c281a"


def falchion(s, bone):
    """Heavy chopping sword, wide near the point, with bites out of the edge."""
    s.limb([((0, 0, -.090), (.017, .020)), ((0, 0, .075), (.016, .019))], STRAPS, bone, sides=8, front=(0, 1, 0))
    for z in (-.055, -.015, .025):
        s.ring((0, 0, z), .018, .005, HIDE, bone, rot=(90, 0, 0), sides=8, tube=4)
    s.ball((0, .004, -.108), (.024, .030, .022), RUST, bone, sides=8, rows=5)
    s.limb([((0, -.105, .104), .012), ((0, -.050, .084), .016), ((0, .050, .084), .016), ((0, .090, .066), .012)], RUST, bone, sides=7, front=(0, 0, 1))
    edged(s, [(.085, -.026, .032), (.24, -.025, .044), (.262, -.025, .030), (.285, -.025, .050), (.42, -.026, .064), (.445, -.027, .046), (.468, -.028, .070), (.58, -.034, .088),
              (.606, -.035, .066), (.632, -.034, .092), (.70, -.024, .088), (.76, .002, .076), (.815, .052, .058)], .030, STEEL, EDGE, bone, bright=.62)


def dagger(s, bone, length=.27):
    s.limb([((0, 0, -.065), .015), ((0, 0, .050), .014)], STRAPS, bone, sides=7)
    s.ball((0, 0, -.076), .019, GOLD, bone, sides=7, rows=5)
    s.limb([((0, -.052, .060), .010), ((0, .052, .060), .010)], GOLD, bone, sides=6, front=(0, 0, 1))
    s.blade(length, .046, .018, STEEL, bone, point=.45)


def build():
    rig = Humanoid(leg=1.0, torso=.98, arm=1.05, shoulders=1.04)
    r = rig
    tool = r.add("tool", "hand.R", r.grip("R"))
    s = Sculpt(rig)
    hips, chest, sh = r["hips"].y, r["chest"].y, r["shoulder.L"].y

    # Jerkin stitched together from two hides.
    leg(s, TROUSERS, radius=.080, ankle=.048)
    skin = trunk(s, LEATHER, chest=.176, waist=.146, hips=.156, depth=.120, neck=.060)
    s.sheet(lambda u, v: skin.at(8 + 96 * u, hips + .06 + (sh - .02 - hips) * v, .006), 6, 7, .012, HIDE, _torso(), fade=(.85, 1.05))
    for i in range(6):
        y = hips + .13 + .048 * i
        p = skin.at(5, y, .012)
        s.box(p, (.052, .008, .010), STRAPS, _torso(), bevel=0, rot=(0, 5, 24 * (-1) ** i), ao=.3)

    # Kilt of odd strips: hide, leather and rag, no two the same length.
    apron = Surface([(hips + .05, .156, .134), (hips - .30, .214, .200)])
    for i in range(11):
        a, k = 360 * i / 11 + 12, noise(i, 3)
        cols = [LEATHER, DEEP_RED, HIDE, STRAPS, LEATHER, HIDE][i % 6]
        ln, lift = .20 + .13 * k, .004 + .008 * (i % 2)
        s.sheet(lambda u, v, a=a, ln=ln, lift=lift: apron.at(a + (u - .5) * (38 - 8 * v), hips + .05 - ln * v + .05 * ragged(u, 2, 1, i) * v ** 3, lift + .006 * v), 2, 3, .013, cols, hem(), fade=(.78, 1.05))
    belt(s, STRAPS, y=hips + .058, size=(.160, .136), height=.055, buckle=IRON)
    s.ring((0, hips + .010, .004), (.176, .152), .012, LEATHER, "hips", height=.040, rot=(0, 0, -13))
    s.box((.030, hips - .002, .172), (.050, .052, .014), GOLD, "hips", bevel=.005, rot=(0, 8, -13))
    pouch(s, "#a07a44", (-.168, hips - .030, .070), size=(.090, .100, .065), rot=(0, -62, 0), button=GOLD)
    for i, (x, y) in enumerate(((-.150, .024), (-.185, .032), (-.172, .040))):        # stolen coins spilling out
        s.lathe([(.018, -.004), (.020, 0), (.018, .004)], GOLD, "hips", center=(x, hips + y, .078 - .018 * i), rot=(60 + 25 * i, 20 * i, 30), sides=9)
    with s.at((.178, hips - .060, -.045), rot=(24, 0, 8)):                             # spare hatchet through the belt
        s.limb([((0, .16, 0), (.012, .015)), ((0, -.20, 0), (.013, .017))], RUST, "hips", sides=7)
        with s.at((.004, .125, 0), rot=(90, 0, 0)):
            edged(s, [(-.045, .010, .085, .006), (-.020, .008, .094, .022), (.020, .008, .094, .022), (.050, .012, .090, .006)], .02, IRON, EDGE, "hips")

    # Bandolier with throwing knives.
    strap(s, skin, STRAPS, [(152, hips + .10), (96, hips + .12), (40, chest - .03), (-8, chest + .08), *over_shoulder(r, -1, x=.125)], width=.046, lift=.016, buckle=(IRON, .36))
    strap(s, skin, STRAPS, [(-155, sh - .03), (178, chest + .02), (150, hips + .10)], width=.046, lift=.012)
    for i in range(3):
        p = skin.at(34 - 21 * i, chest - .005 + .050 * i, .032)
        with s.at(p, rot=(0, 26 - 20 * i, -34)):
            s.box((0, 0, 0), (.026, .075, .018), LEATHER, _torso(), bevel=.005)
            s.limb([((0, .034, .002), .009), ((0, .085, .002), .010)], RED, _torso(), sides=6)
            s.ball((0, .092, .002), .013, IRON, _torso(), sides=6, rows=4)

    # Arms: one torn sleeve and a bandage, one bare arm in a studded bracer.
    sleeve(s, SHIRT, radius=.054, end=1.16, which="L")
    sleeve(s, SKIN, radius=.048, start=.84, end=2.0, which="L")
    sleeve(s, SHIRT, radius=.055, end=.50, which="R")
    sleeve(s, SKIN, radius=.049, start=.30, end=2.0, which="R")
    with s.arm_space("forearm.L", "L"):
        for i in range(6):
            s.body([(-.078 - .026 * i, .047 - .002 * i, .047 - .002 * i), (-.100 - .026 * i, .049 - .002 * i, .049 - .002 * i)], tint(mix(SHIRT, "#ffffff", .25), 1 - .16 * (i % 2)), "forearm.L", sides=10,
                   shape=lambda a, t: 1 + .05 * cos(a))
    bracer(s, LEATHER, start=.24, end=.94, radius=.056, trim=STRAPS, which="R")
    with s.arm_space("forearm.L", "R"):
        for i in range(3):
            for a in (30, 90, 150):
                s.limb([((.050 * sin(radians(a)), -.095 - .045 * i, .050 * cos(radians(a))), .010), ((.074 * sin(radians(a)), -.095 - .045 * i, .074 * cos(radians(a))), .002)], IRON, "forearm.L", sides=5)
    hand(s, SKIN, "L", size=1.08)
    hand(s, STRAPS, "R", size=1.12, knuckles=IRON)

    # Legs: rope-bound rags on one, a tall boot and knee iron on the other.
    knee = r["shin.L"]
    with s.side("L"):
        s.ball((knee.x, knee.y + .010, knee.z + .046), (.058, .066, .040), RUST, "shin.L", sides=9, rows=6)
        s.limb([((knee.x, knee.y + .012, knee.z + .080), .016), ((knee.x, knee.y + .016, knee.z + .118), .002)], IRON, "shin.L", sides=6)
    shin_wraps(s, SHIRT, start=1.22, end=1.86, radius=.076, turns=5, which="R")
    boot(s, BOOT, top=.34, shaft=.064, width=.060, which="L", cuff=HIDE)
    boot(s, LEATHER, top=.13, shaft=.056, width=.058, which="R")

    # Hood, mask and the narrow strip of face between them.
    neck(s, SKIN, .056)
    first = len(s.parts)
    head(s, tint(SKIN, .88), eyes="#3a0d06", brow="#1f1511", white="#ffe9a8", glow=.35, nose=.72, ears=0)
    eyelids(s, tint(SKIN, .55), y=.182, drop=.010)
    calm(s, first, .55)
    with head_space(s):
        def mask(u, v):
            a = radians(-112 + 224 * u)
            top_y = .124 + .030 * cos(a) + .020 * (1 - cos(a))
            low = -.060 - .045 * max(0, cos(a)) ** 3
            k = 1 + .10 * sin(pi * v) + .04 * v
            nose = .034 * max(0, cos(a)) ** 14 * (1 - v) ** 1.5
            return .142 * k * sin(a), top_y + (low - top_y) * v, .004 + (.148 * k + nose) * cos(a)
        s.sheet(mask, 16, 6, .012, [MASK, tint(MASK, 1.9)], "head", colors=lambda u, v: int(v < .15), crease=45, fade=(.8, 1.1))
        for i in range(5):                              # crude teeth daubed on the mask
            a = radians(-28 + 14 * i)
            s.limb([((.168 * sin(a), .050, .010 + .172 * cos(a)), (.010, .004)), ((.170 * sin(a), .010 + .010 * (i % 2), .010 + .174 * cos(a)), (.002, .003))], "#d8ccb0", "head", sides=4, front=(sin(a), 0, cos(a)), ao=.3)
    hood = deep_hood(s, RED, trim=DEEP_RED, lining=LINING, slouch=1.0)
    out = Vector((-.35, .70, -.10))
    with head_space(s):                                 # a long rip over the crown, badly sewn, and a patch behind it
        s.limb([(hood(.605, .13 + .09 * i) + out * .012, (.003 + .006 * (0 < i < 4), .010)) for i in range(5)], DEEP_RED, "head", sides=4, front=(0, 1, 0), ao=.2)
        for i in range(4):
            v = .185 + .080 * i
            s.limb([(hood(.605 + k * .040, v + .012 * k) + out * .020, (.0055, .007)) for k in (-1, 0, 1)], "#d8c290", "head", sides=4, front=(0, 1, 0), ao=.2)
        s.sheet(lambda u, v: hood(.24 + .13 * u + .02 * v, .40 + .24 * v) + Vector((.010, .002, -.006)), 3, 3, .010, RUST, "head", crease=50, fade=(.9, 1.1), ao=.3)
    n = 30

    def shawl(u, v):
        a = 2 * pi * u
        out, deep = .078 + .198 * v ** .6, .072 + .145 * v ** .6
        fold = 1 + .055 * v * cos(8 * a + .7)
        fall = .215 * v ** 1.6 * (1 + .30 * max(0, cos(a - .5)) + .22 * max(0, -cos(a)))
        return out * sin(a) * fold, r["neck"].y + .040 - fall + ragged(u % 1, n, .075, 4) * v ** 4, deep * cos(a) * fold + .006
    two_faced(s, shawl, n, 5, .015, RED, LINING, "chest", rim=DEEP_RED, rim_at=lambda u, v: v > .82, loop=True, fade=(.80, 1.1))
    s.ring((0, r["neck"].y + .035, .006), (.100, .098), .030, tint(RED, .86), "chest", sides=16, tube=6, rot=(10, 0, 0))
    torn_cape(s, RED, LINING, trim=DEEP_RED, top=sh + .02, hem=.40, width=(.150, .215), back=(.165, .225), columns=12, tear=.20, folds=5, joints=3, stiff=.30, seed=2, limit=(-6, 42))

    # One iron plate, one scrap of wolf.
    pauldron(s, IRON, size=.128, plates=2, trim=RUST, which="L")
    with s.arm_space("arm.L", "L"):
        for x, z, k in ((.074, 0, 1), (.052, .068, .7), (.052, -.068, .7)):
            s.limb([((x, .076, z), .023), ((x + .030 * k, .076 + .085 * k, z * 1.25), .002)], tint(IRON, 1.25), "arm.L", sides=6)
        for a in (20, 60, 120, 160):
            stud(s, (.014 + .130 * sin(radians(a)), -.030, .138 * cos(radians(a))), (sin(radians(a)), 0, cos(radians(a))), .015, GOLD, "arm.L")

    with s.arm_space("arm.L", "R"), s.at((.014, 0, 0)):
        pelt = [(0, .020, .100), (.25, .070, .082), (.5, .104, .040), (.75, .122, -.020), (1, .120, -.085), (1.4, .108, -.160)]
        for i, (a, b) in enumerate(((.42, 1.12), (.18, .78), (0, .46))):
            fn = profile(pelt)
            shag(s, lambda u, v, a=a, b=b: fn(u, a + (b - a) * v), 13, FUR, FUR_TIP, "arm.L", depth=.016 + .004 * i, seed=i + 1)

    with s.held("R"):
        falchion(s, tool)
    with s.held("L"):
        dagger(s, "hand.L")
    return dict(sculpt=s, height=1.80, stride=2.7, clips=motion(rig))


def _torso():
    from rig import chain
    return chain("hips", "spine", "chest", soft=.06)


def motion(rig):
    # Low and side-on, dagger hidden behind the wrist, falchion loose and ready.
    rig.stance = dict(hips=(-.01, -.115, -.02), hips_r=(12, -26, 0), spine=(12, -4, 3), chest=(8, 2, 0), head=(-24, 30, -4),
                      arm_R=(.62, -.52, .20), elbow_R=(.8, .1, -1), aim_R=(.30, .42, .86), edge_R=(.25, -.85, .45),
                      arm_L=(.18, -.34, .66), elbow_L=(1, -.5, 0), aim_L=(.80, -.30, -.10), edge_L=(.2, .2, 1), foot_L=(.07, 0, .20), foot_R=(.10, 0, -.17), splay_L=8, splay_R=42, toe_R=6)

    def prowl(t):
        """Weight rolls from foot to foot while the blade tip circles."""
        a = 2 * pi * t
        return dict(hips=(.022 * sin(a), -.115 + .014 * cos(2 * a), -.02), aim_R=(.30 + .22 * sin(2 * a), .42 + .18 * cos(2 * a), .86), arm_R=(.62, -.52 + .03 * sin(2 * a), .20 + .03 * cos(2 * a)))
    coil = dict(hips=(-.03, -.13, -.07), hips_r=(4, -44, 0), spine=(2, -18, 0), chest=(-4, -20, 8), head=(-4, 74, 0), arm_R=(.72, .56, -.30), elbow_R=(1, .2, -.4), aim_R=(.20, .72, -.66), edge_R=(.3, .6, .75),
                arm_L=(.10, -.25, .74), foot_L=(.07, 0, .22), foot_R=(.10, 0, -.20))
    slash = dict(hips=(.03, -.17, .19), hips_r=(20, 24, 0), spine=(14, 16, 0), chest=(12, 22, -6), head=(-28, -38, 0), arm_R=(.02, -.38, .90), elbow_R=(1, 0, -.4), aim_R=(-.30, -.10, .95), edge_R=(-.55, -.80, 0),
                 arm_L=(.72, -.30, -.42), elbow_L=(.5, .4, -1), foot_L=(.07, 0, .42), foot_R=(.10, 0, -.24), toe_R=34, splay_R=26)
    past = dict(slash, hips_r=(18, 34, 0), chest=(14, 34, -6), head=(-26, -58, 0), arm_R=(-.44, -.60, .56), aim_R=(-.90, -.30, .10), edge_R=(-.2, -.6, -.8))
    raise_knife = dict(hips=(.03, -.09, -.05), hips_r=(6, 26, 0), spine=(-2, 16, 0), chest=(-8, 18, -6), head=(-2, -52, 0), arm_L=(.48, .66, -.08), elbow_L=(1, .3, 0), aim_L=(.10, -.35, -.90), edge_L=(0, .9, -.4),
                       arm_R=(.55, -.40, .45), foot_L=(.07, 0, .10), foot_R=(.10, 0, .02), splay_R=20)
    plunge = dict(hips=(-.03, -.18, .18), hips_r=(20, -30, 0), spine=(16, -16, 0), chest=(14, -20, 6), head=(-30, 52, 0), arm_L=(-.10, -.22, .92), elbow_L=(1, .3, 0), aim_L=(-.05, -.95, .35), edge_L=(0, .35, .95),
                  arm_R=(.80, -.20, -.40), aim_R=(.6, .3, -.7), foot_L=(.07, 0, .06), foot_R=(.10, 0, .44), toe_L=30, splay_R=8)
    slink = dict(hips=(0, -.075, 0), hips_r=(4, 0, 0), spine=(5, 0, 0), chest=(4, 0, 0), head=(-6, 0, 0), aim_R=(.30, .05, -.95), edge_R=(.2, -1, 0), aim_L=(.80, -.30, -.10), edge_L=(.2, .2, 1), foot_L=(.02, 0, 0), foot_R=(.02, 0, 0))
    after.rig = rig

    def spill(p, t):
        place(p, "tool", (-.95, .020, -.62), (turn(0, -64, 0) @ turn(0, 0, -60)).to_quaternion(), ramp(.30, .64)(t))
        keep_above(p, "tool", [(0, 0, .82), (0, 0, -.12)])
    return {
        "idle": idle(rig, seconds=2.2, breath=1.2, sway=0, look=24, extra=prowl),
        "walk": run(rig, slink, stride=2.7, bob=.035, lean=24, arms=.30, twist=13, lift=.32, swing_R=.45, swing_L=.8, carry_R=(.62, -.52, -.20), carry_L=(.10, -.42, .52),
                    extra=lambda t: dict(elbow_R=(.9, .3, -.6))),
        "attack": keys(.66, [(0, {}), (.34, coil, "stop"), (.50, slash, "hit"), (.64, past, "stop"), (1, {}, "stop")], base=rig.stance, impact=.50),
        "attack2": keys(.70, [(0, {}), (.36, raise_knife, "stop"), (.52, plunge, "hit"), (.66, dict(plunge, hips=(-.03, -.165, .15)), "stop"), (1, {}, "stop")], base=rig.stance, impact=.52),
        "hurt": hurt(rig, power=1.15),
        "dead": after(fall_back(rig, height=.15, head=(4, -40, 0), arm_L=(.95, .30, .04), arm_R=(.92, -.30, .02), **{"skirt.F": (14, 0, 0), "skirt.B": (-10, 0, 0)}), spill),
    }
