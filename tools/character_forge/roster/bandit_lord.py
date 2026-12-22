"""Bandit lord: a mountain of a man in a crimson coat and wolf-fur mantle, horned half-helm (one horn snapped), scarred, braided beard, stolen gold and a two-handed greataxe."""
from math import cos, pi, radians, sin

from mathutils import Vector

from body import LEG, along, boot, bracer, hand, head, head_space, neck, pauldron, pouch
from kit import Sculpt, tint, turn
from rig import Clip, Humanoid, chain, hurt, idle, keys, run, solve
from roster._commonfolk import (Surface, after, beard, both_hands, calm, edged, eyelids, fall_back, hem, keep_above, nape_hair, place,
                                profile, ragged, ramp, rope, shag, slab, sleeve, stud, torn_cape, trunk, two_faced)

COAT, COAT_DARK, LINING, LEATHER, STRAPS = "#8e1c2c", "#54121d", "#341015", "#4c3528", "#2a1c15"
FUR, FUR_TIP, SKIN, BEARD, BEARD_TIP = "#857461", "#c2b196", "#cf8f66", "#2c211c", "#6a4027"
IRON, DARK_IRON, GOLD, BONE, BRAID = "#7d8084", "#3f4044", "#e3ae3c", "#e8dcbc", "#a97a2c"
STEEL, EDGE, WOOD, TROUSERS, BOOT = "#8d99a4", "#ffffff", "#7a4c2a", "#403a42", "#3b281c"


def greataxe(s, bone):
    """Two bearded crescents on a long bound haft; the edges have seen use."""
    s.limb([((0, 0, -.62), (.026, .030)), ((0, 0, -.56), (.020, .024)), ((0, 0, .10), (.019, .024)), ((0, 0, .86), (.020, .026))], WOOD, bone, sides=8, front=(0, 1, 0))
    s.lathe([(.001, -.07), (.026, -.045), (.034, -.01), (.030, .03), (.022, .05)], GOLD, bone, center=(0, 0, -.64), rot=(90, 0, 0), sides=9)
    for z in (-.40, -.32, -.03, .05):
        s.limb([((0, 0, z - .024), (.024, .029)), ((0, 0, z + .024), (.024, .029))], STRAPS, bone, sides=8, front=(0, 1, 0))
    slab(s, [((0, .070, .70), (.036, .074)), ((0, .030, .70), (.042, .086)), ((0, -.030, .70), (.042, .086)), ((0, -.070, .70), (.036, .074))], DARK_IRON, bone)
    for z in (.622, .778):
        s.ring((0, 0, z), (.034, .038), .012, GOLD, bone, rot=(90, 0, 0), sides=10, tube=5, height=.026)
    big = [(.400, .232, .262, .008), (.440, .176, .292, .022), (.500, .118, .318, .036), (.560, .074, .330, .048), (.600, .058, .334, .054), (.622, .054, .306, .054), (.645, .054, .336, .054),
           (.740, .054, .334, .054), (.800, .062, .326, .050), (.850, .096, .312, .038), (.895, .150, .290, .022), (.930, .210, .264, .008)]
    small = [(.470, .176, .206, .008), (.505, .126, .230, .022), (.560, .074, .250, .044), (.620, .054, .258, .054), (.700, .054, .260, .054), (.722, .054, .236, .054), (.745, .054, .258, .054),
             (.830, .076, .248, .040), (.880, .130, .226, .022), (.910, .172, .206, .008)]
    edged(s, big, .05, STEEL, EDGE, bone, bright=.70)
    edged(s, small, .05, STEEL, EDGE, bone, bright=.66, flip=-1)
    for y in (-.125, .120):
        s.ball((0, y, .70), (.034, .030, .030), GOLD, bone, sides=8, rows=5)
    s.limb([((0, 0, .85), .026), ((0, 0, .90), .028), ((0, 0, 1.04), .002)], DARK_IRON, bone, sides=6)


def horned_helm(s):
    """Iron cap with a gold brow band and nasal. The right horn is whole, the left one is snapped and capped."""
    with head_space(s), s.at(rot=(-4, 0, 0)):
        s.body([(.196, .160, (.166, .180)), (.236, .164, (.170, .184)), (.262, .158, (.160, .176)), (.318, .126, (.124, .142)), (.362, .072, (.070, .084)), (.378, .010, .010)],
               [GOLD, IRON, IRON, IRON, IRON], "head", sides=18, square=2.2, crease=35)
        for a in (0, 90, 180, 270):
            x, z = sin(radians(a)), cos(radians(a))
            s.limb([((.166 * x, .236, .176 * z), (.016, .008)), ((.140 * x, .306, .146 * z), (.015, .008)), ((.076 * x, .364, .080 * z), (.013, .008)), ((0, .386, 0), (.010, .008))], DARK_IRON, "head", sides=6, front=(x, .4, z))
        s.lathe([(.030, -.012), (.030, .006), (.012, .020), (.007, .075), (.001, .080)], GOLD, "head", center=(0, .378, 0), sides=9)
        s.limb([((0, .225, .176), (.030, .010)), ((0, .150, .190), (.020, .011)), ((0, .098, .196), (.026, .010))], GOLD, "head", sides=6)
        for i in range(9):
            a = radians(-100 + 25 * i)
            stud(s, (.164 * sin(a), .216, .172 * cos(a)), (sin(a), 0, cos(a)), .013, DARK_IRON, "head")
        for k in (-1, 1):
            s.limb([((.140 * k, .262, .005), .056), ((.176 * k, .272, .008), .054)], DARK_IRON, "head", sides=10)
            s.ring((.176 * k, .272, .008), .050, .010, GOLD, "head", rot=(0, 0, 90), sides=10, tube=5)
        whole = [((-.165, .270, .005), .050), ((-.245, .285, .020), .047), ((-.325, .345, .045), .039), ((-.355, .440, .065), .028), ((-.325, .530, .060), .015), ((-.292, .578, .045), .003)]
        s.tube([p for p, _ in whole], [q for _, q in whole], BONE, "head", per=2, sides=8, shape=lambda a, t: 1 + .06 * cos(20 * t), fade=(.72, 1.12))
        snapped = [((.165, .270, .005), .050), ((.245, .285, .020), .047), ((.310, .330, .040), .041)]
        s.tube([p for p, _ in snapped], [q for _, q in snapped], BONE, "head", per=2, sides=8, shape=lambda a, t: 1 + .05 * cos(12 * t), fade=(.72, 1.05))
        s.tube([(.296, .318, .036), (.330, .352, .048)], .046, GOLD, "head", per=2, sides=9)
        for i in range(4):
            a = i * 1.6 + .4
            s.limb([((.328 + .020 * cos(a), .350 + .010 * sin(a), .048 + .022 * sin(a)), .016), ((.352 + .034 * cos(a), .380 + .014 * (1, .2, .7, -.4)[i], .054 + .030 * sin(a)), .002)], BONE, "head", sides=4)


def build():
    rig = Humanoid(leg=1.02, torso=1.06, arm=1.12, shoulders=1.42, hips=1.30, neck=.5)
    r = rig
    tool = r.add("tool", "hand.R", r.grip("R"))
    s = Sculpt(rig)
    hips, chest, sh = r["hips"].y, r["chest"].y, r["shoulder.L"].y
    torso = chain("hips", "spine", "chest", soft=.06)

    with s.side("LR"):                                  # mostly under the coat, so kept simple
        s.limb([(along(r, LEG, t), k) for t, k in ((0, .118), (.3, .116), (.75, .092), (1.0, .086), (1.25, .088), (1.6, .076))], TROUSERS, chain("hips", *LEG, soft=.055), sides=8)
    skin = trunk(s, LEATHER, chest=.262, waist=.232, hips=.214, depth=.176, belly=.052, neck=.088, square=2.5)
    neck(s, SKIN, .084)
    for row in range(3):                                # studded jack showing between the coat fronts
        for x in (-14, 0, 14):
            a = x + 5 * (row % 2) - 2
            stud(s, skin.at(a, hips + .165 + .062 * row, .002), (sin(radians(a)), 0, cos(radians(a))), .014, IRON, torso)

    # Coat: two open fronts and a long skirt, gold braid on every edge.
    for k in (-1, 1):
        two_faced(s, lambda u, v, k=k: skin.at(k * (36 + 94 * u - 10 * v), hips + .03 + (sh + .01 - hips - .03) * v, .018), 9, 4, .020, COAT, LINING, torso, rim=BRAID, rim_at=lambda u, v: u < .1,
                  flip=k < 0, fade=(.86, 1.06))
    flare = Surface([(hips + .07, .244, .222), (.30, .345, .315)], 2.2)

    def coat_skirt(u, v):
        a = 32 + 296 * u
        fold = .016 * v * cos(radians(a) * 11)
        return flare.at(a, hips + .06 + (.30 - hips - .06) * v + .070 * ragged(u, 24, 1, 6) * v ** 4, .006 + fold)
    two_faced(s, coat_skirt, 24, 5, .018, COAT, LINING, hem(), rim=BRAID, rim_at=lambda u, v: u < .04 or u > .96 or .61 < v < .8, flip=True, fade=(.78, 1.06))
    for k in (-1, 1):                                   # leather tongue between the fronts
        s.sheet(lambda u, v, k=k: Surface([(hips + .07, .225, .205), (.42, .29, .265)]).at(k * (3 + 22 * u), hips + .05 - (.36 - .05 * k) * v + .05 * u * v, .004 * k), 2, 4, .016, [LEATHER, STRAPS], hem(),
                colors=lambda u, v: int(v > .8), fade=(.8, 1.05))

    # Belt with a skull for a buckle, and everything he has ever taken.
    y = hips + .070
    s.body([(y - .048, .264, (.258, .220)), (y - .032, .268, (.262, .224)), (y - .030, .260, (.254, .218)), (y + .030, .260, (.254, .218)), (y + .032, .268, (.262, .224)), (y + .048, .264, (.258, .220))],
           [GOLD, STRAPS, STRAPS, STRAPS, GOLD], "hips", sides=20, crease=30, cap_color=STRAPS)
    skull(s, (0, hips + .074, .292), 1.0, GOLD, "hips")
    with s.at((-.262, hips - .055, .110), rot=(0, -66, 0)):
        rope(s, [(0, .11, 0), (0, .04, .012)], .010, "#cbb07c", "hips")
        skull(s, (0, -.020, .012), 1.15, BONE, "hips")
    crown = Vector((.268, hips - .070, .085))           # somebody's crown, worn as a trinket
    with s.at(crown, rot=(8, 66, 14)):
        s.ring((0, 0, 0), (.062, .062), .009, GOLD, "hips", height=.036, sides=10, tube=4)
        for i in range(5):
            a = 2 * pi * i / 5
            s.limb([((.062 * sin(a), .010, .062 * cos(a)), (.020, .007)), ((.068 * sin(a), .062, .068 * cos(a)), (.004, .004))], GOLD, "hips", sides=4, front=(sin(a), 0, cos(a)))
            stud(s, (.070 * sin(a), 0, .070 * cos(a)), (sin(a), 0, cos(a)), .012, "#c3283a" if i % 2 else "#2f8fb8", "hips")
        rope(s, [(0, .13, -.02), (.0, .05, -.055)], .009, "#cbb07c", "hips")
    pouch(s, "#7c5128", (.236, hips - .040, -.105), size=(.105, .120, .075), rot=(0, 112, 0), button=GOLD)

    # Arms like gateposts, leather cuffs, gold rings.
    sleeve(s, SKIN, radius=.076, end=2.0, wrist=.056)
    with s.arm_space("arm.L"):
        s.ring((0, -.200, 0), .074, .012, GOLD, "arm.L", sides=10, tube=4, height=.030)
    bracer(s, STRAPS, start=.24, end=.95, radius=.076, trim=GOLD)
    with s.arm_space("forearm.L"):
        for i in range(3):
            for a in (55, 125):
                s.limb([((.070 * sin(radians(a)), -.100 - .050 * i, .070 * cos(radians(a))), .014), ((.106 * sin(radians(a)), -.095 - .050 * i, .106 * cos(radians(a))), .002)], IRON, "forearm.L", sides=5)
    hand(s, SKIN, size=1.36)
    with s.held("LR"):
        s.ring((-.006, -.052, -.046), (.028, .020), .008, GOLD, "hand.L", sides=8, tube=4, rot=(90, 0, 0))

    # Boots with fur tops and iron toes, one knee plate.
    boot(s, BOOT, top=.36, shaft=.086, width=.082, length=.30, toe=1.2)
    foot = r["foot.L"]
    with s.side("LR"):
        s.ball((foot.x, .058, foot.z + .175), (.080, .050, .058), DARK_IRON, "foot.L", sides=8, rows=5)
        c = r["shin.L"].lerp(foot, .30)
        with s.at(c):
            shag(s, profile([(0, .070, .060), (.4, .100, .030), (1, .108, -.040), (1.4, .104, -.080)]), 8, FUR, FUR_TIP, "shin.L", seed=8)
        knee = r["shin.L"]
        s.ball((knee.x, knee.y + .014, knee.z + .060), (.078, .084, .046), DARK_IRON, "shin.L", sides=8, rows=5)
        s.limb([((knee.x, knee.y + .014, knee.z + .100), .022), ((knee.x, knee.y + .020, knee.z + .155), .002)], GOLD, "shin.L", sides=6)

    # Spiked iron on the shield shoulder, then the mantle of wolf over everything.
    torn_cape(s, COAT_DARK, LINING, top=sh + .02, hem=.16, width=(.245, .400), back=(.250, .350), columns=12, rows=6, tear=.24, folds=7, depth=.034, stiff=.42, drag=.8, limit=(-6, 38), seed=5)
    pauldron(s, IRON, size=.172, plates=2, trim=GOLD, which="L")
    with s.arm_space("arm.L", "L"):
        for x, z, k in ((.105, .0, 1.2), (.078, .085, .9), (.078, -.085, .9)):
            s.limb([((x, .092, z), .030), ((x + .055 * k, .092 + .105 * k, z * 1.3), .002)], BONE, "arm.L", sides=7)
    ny = r["neck"].y

    def ruff(u, v):
        a = 2 * pi * u
        front, side = max(0, cos(a)), sin(a) ** 2
        out, deep = .095 + .325 * v ** .75, .098 + (.235 - .115 * front) * v ** .75
        return Vector((out * sin(a), ny + .050 - (.225 - .020 * side) * v ** (1.7 + 1.5 * side) - .080 * front ** 5, deep * cos(a)))
    for i, (a, b) in enumerate(((.55, 1.10), (.32, .86), (.12, .60), (0, .34))):
        lift = Vector((0, .012 + .008 * i, 0))
        shag(s, lambda u, v, a=a, b=b, lift=lift: ruff(u, a + (b - a) * v) + lift, 20 - 2 * i, FUR, FUR_TIP if i < 3 else tint(FUR, 1.25), "chest", depth=.032, jag=.26, seed=20 + i)

    # One heavy gold chain over the jack.
    for i in range(1, 10):
        u = i / 5 - 1
        p = skin.at(36 * u, sh - .035 - .235 * (1 - u * u), .034)
        s.ring(p, (.020, .033), .0078, GOLD, "chest", rot=(78 if i % 2 else 90, 60 * u, 90 if i % 2 else 0), sides=6, tube=3)
    medal = skin.at(0, sh - .312, .044)
    s.lathe([(.001, -.010), (.046, -.008), (.050, .004), (.036, .010), (.001, .014)], GOLD, "chest", center=medal, rot=(84, 0, 0), sides=10)
    s.ball(medal + Vector((0, 0, .014)), (.018, .018, .010), "#c3283a", "chest", sides=6, rows=4)

    # Face: weathered, one blind eye, a scar straight through it.
    first = len(s.parts)
    head(s, SKIN, eyes="#2a1309", brow=BEARD, wide=1.08, jaw=1.16, nose=1.35, lips="#6b3024", ears=1.1)
    eyelids(s, tint(SKIN, .78), wide=1.08, drop=.007)
    with head_space(s):
        s.ball((.057, .158, .141), (.016, .017, .008), "#d8dfe2", "head", sides=8, rows=5, ao=.2)
        s.limb([((.040, .232, .140), (.004, .005)), ((.052, .190, .154), (.008, .006)), ((.060, .150, .150), (.007, .005)), ((.074, .100, .140), (.008, .006)), ((.080, .072, .132), (.003, .004))], "#a3423a", "head", sides=5, ao=.2)
    beard(s, BEARD, length=.150, tip=BEARD_TIP, spread=1.13, locks=10, moustache="#3f2d22", droop=.055, shell=(12, 4))
    nape_hair(s, BEARD, low=-.050, high=.186, spread=1.05, thick=.030)
    calm(s, first, .45)
    base = r["head"]
    for name, x, ln in (("braid.a", -.056, .22), ("braid.b", .056, .22), ("braid.c", 0, .30)):
        pts = [base + Vector((x, -.050, .150)), base + Vector((x * 1.35, -.055 - ln * .5, .232)), base + Vector((x * 1.5, -.055 - ln, .272))]
        a, b = r.dangle(name, "head", pts, stiff=.62, drag=.5, limit=(-25, 30))
        path = [pts[0].lerp(pts[1], q) for q in (0, .34, .67, 1)]
        s.limb([(p, .026 * (1 + .22 * (-1) ** i) - .002 * i) for i, p in enumerate(path)], BEARD, a, sides=6)
        path = [pts[1].lerp(pts[2], q) for q in (0, .3, .6, 1)]
        s.limb([(p, .021 * (1 + .22 * (-1) ** i) - .004 * i) for i, p in enumerate(path)], [BEARD, BEARD, BEARD_TIP], b, sides=6)
        s.lathe([(.024, -.016), (.028, 0), (.024, .016)], GOLD, a, center=pts[1] + Vector((0, .012, 0)), sides=7)
        s.lathe([(.020, -.012), (.023, 0), (.020, .012)], GOLD, b, center=pts[1].lerp(pts[2], .68), sides=7)
    horned_helm(s)
    with s.held("R"):
        greataxe(s, tool)
    return dict(sculpt=s, height=1.85, stride=2.4, clips=motion(rig))


def skull(s, pos, size, color, bone):
    """Small death's head facing local +Z."""
    with s.at(pos, scale=size):
        s.ball((0, .012, 0), (.046, .046, .044), color, bone, sides=8, rows=6)
        s.box((0, -.034, .012), (.046, .034, .044), color, bone, bevel=.008, taper=(1.25, 1.2))
        for k in (-1, 1):
            s.ball((.018 * k, .008, .036), (.013, .014, .012), "#1c1210", bone, sides=7, rows=4)
            s.box((.008 * k, -.040, .035), (.003, .022, .004), "#1c1210", bone, bevel=0)
        s.box((0, -.010, .043), (.010, .014, .006), "#1c1210", bone, bevel=0, taper=(.3, 1))


PLANTED = -.42      # how far the axe slides down through the fist when its butt rests on the ground


def motion(rig):
    # Chest out, axe planted like a banner pole, the other fist on the belt.
    rig.stance = dict(hips=(.02, -.025, -.01), hips_r=(-4, 8, -2), spine=(-3, 0, 2), chest=(-5, -8, 0), head=(5, 10, 0),
                      arm_R=(.50, -.46, .46), elbow_R=(1, -.5, -.2), aim_R=(.05, 1, .10), edge_R=(.45, 0, .89),
                      arm_L=(-.06, -.66, .26), elbow_L=(1, .05, -.45), foot_L=(.09, 0, .05), foot_R=(.09, 0, -.03), splay_L=30, splay_R=26)
    after.rig = rig
    heave = dict(hips=(-.03, -.11, -.02), hips_r=(6, -20, 0), spine=(8, -10, 0), chest=(6, -10, 4), head=(-6, 26, 0), arm_R=(.42, -.62, .42), elbow_R=(1, .2, -.5), aim_R=(.45, .55, .55), edge_R=(.4, -.75, .4),
                 foot_L=(.09, 0, .14), foot_R=(.11, 0, -.12))
    high = dict(hips=(-.02, .01, -.10), hips_r=(-9, -22, 0), spine=(-11, -10, 0), chest=(-14, -10, 4), head=(18, 34, 0), arm_R=(.20, .76, .06), elbow_R=(1, .1, .3), aim_R=(.24, .10, -.96), edge_R=(0, .99, .1),
                foot_L=(.09, 0, .16), foot_R=(.11, 0, -.18), toe_L=-8)
    peak = dict(high, hips=(-.02, .02, -.12), chest=(-17, -10, 4), arm_R=(.20, .80, .0), aim_R=(.24, -.06, -.97))
    slam = dict(hips=(.01, -.17, .17), hips_r=(17, 10, 0), spine=(12, 6, 0), chest=(12, 8, 0), head=(-28, -14, 0), arm_R=(-.26, -.36, .84), elbow_R=(1, -.2, -.2), aim_R=(.26, .20, .95), edge_R=(0, -.98, .2),
                foot_L=(.09, 0, .40), foot_R=(.11, 0, -.24), toe_R=26, splay_L=14)
    stuck = dict(slam, hips=(.01, -.155, .15), chest=(9, 8, 0), arm_R=(-.25, -.34, .82), aim_R=(.26, .25, .94))
    coil = dict(hips=(-.05, -.09, -.06), hips_r=(2, -38, 0), spine=(2, -16, 0), chest=(-2, -22, 0), head=(-2, 72, 0), arm_R=(.74, -.10, .16), elbow_R=(1, -.2, -.5), aim_R=(.95, .16, .10), edge_R=(-.10, .05, .99),
                foot_L=(.09, 0, .16), foot_R=(.12, 0, -.16))
    sweep = dict(hips=(.03, -.13, .12), hips_r=(10, 14, 0), spine=(8, 8, 0), chest=(6, 10, 0), head=(-14, -28, 0), arm_R=(-.10, -.24, .88), elbow_R=(1, -.2, -.3), aim_R=(-.10, .20, .98), edge_R=(-1, -.10, -.10),
                 foot_L=(.09, 0, .32), foot_R=(.12, 0, -.20), toe_R=20)
    past = dict(sweep, hips_r=(8, 36, 0), spine=(6, 16, 0), chest=(4, 26, 0), head=(-10, -66, 0), arm_R=(-.62, -.22, .58), aim_R=(-.92, .16, .20), edge_R=(-.20, 0, -.98))
    attack = keys(.95, [(0, {}), (.15, heave), (.37, high, "stop"), (.44, peak, "stop"), (.58, slam, "hit"), (.70, stuck, "stop"), (.76, stuck), (1, {}, "stop")], base=rig.stance, impact=.58)
    attack2 = keys(.95, [(0, {}), (.18, heave), (.36, coil, "stop"), (.44, coil, "stop"), (.58, sweep), (.68, past, "stop"), (.74, past), (1, {}, "stop")], base=rig.stance, impact=.58)
    hold = lambda t: min(ramp(.05, .20)(t), ramp(.97, .80)(t))        # noqa: E731

    def heft(p, t):
        """The haft slides through his fists: long for the blow, short when it is planted."""
        w = min(ramp(.02, .30)(t), ramp(1, .78)(t))
        p.move("tool", (0, 0, PLANTED + (.08 - PLANTED) * w))
        keep_above(p, "tool", [(0, 0, -.72), (0, 0, .70)], .02)

    def plant(p, t):
        p.move("tool", (0, 0, PLANTED))
    ref = solve(rig, {})
    plant(ref, 0)
    spot, stood = ref.world_pos("tool"), ref.world_rot("tool")
    spot.y += .008 - ref.world_pos("tool", (0, 0, -.72)).y

    def banner(p, t):
        """Breathing must not lift the axe off the ground."""
        place(p, "tool", spot, stood, 1)

    def topple(p, t):
        p.move("tool", (0, 0, PLANTED))
        place(p, "tool", (-.98, .045, -.35), (turn(0, 14, 0) @ turn(0, 0, -60)).to_quaternion(), ramp(.16, .62)(t))
        keep_above(p, "tool", [(0, 0, 1.0), (0, 0, -.72)], .03)

    strut = dict(hips=(0, -.02, 0), hips_r=(-5, 0, 0), spine=(-3, 0, 0), chest=(-4, 0, 0), head=(4, 0, 0), aim_R=(.34, .52, -.78), edge_R=(0, .83, .55), foot_L=(.05, 0, 0), foot_R=(.05, 0, 0))
    gait = run(rig, strut, stride=2.4, seconds=.67, bob=.050, lean=7, arms=.50, twist=15, lift=.19, stance_part=.39, width=.03, swing_R=.06, carry_R=(.26, -.20, .54), carry_L=(.48, -.74, .10),
               extra=lambda t: dict(elbow_R=(.8, -.9, -.1), elbow_L=(.9, -.1, -.8)))

    def swagger(t):
        """Every step rolls the hips one way and the shoulders the other."""
        q, k = gait.pose(t), sin(2 * pi * t)
        q["hips"] = (q["hips"][0] + .038 * k, *q["hips"][1:])
        for joint, roll in (("hips_r", 4), ("chest", -8), ("head", 5)):
            q[joint] = (*q[joint][:2], q[joint][2] + roll * k)
        return q
    boast = idle(rig, seconds=3.4, breath=1.7, sway=1.0, look=20)

    def laugh(t):
        """Surveys the field, then throws his head back and laughs at it."""
        q, w = boast.pose(t), min(ramp(.50, .60)(t), ramp(.92, .80)(t))
        shake = w * sin(2 * pi * 17 * t)
        for joint, pitch in (("chest", -4 * w + 1.6 * shake), ("head", -15 * w + 2.2 * shake)):
            q[joint] = (q[joint][0] + pitch, *q[joint][1:])
        return q
    return {
        "idle": after(Clip(boast.seconds, laugh, True), banner),
        "walk": after(Clip(gait.seconds, swagger, True, travel=gait.travel), lambda p, t: p.move("tool", (0, 0, .20))),
        "attack": after(both_hands(rig, attack, -.42, hold=hold), heft),
        "attack2": after(both_hands(rig, attack2, -.40, hold=hold), heft),
        "hurt": after(hurt(rig, seconds=.40, power=.65), plant),
        "dead": after(fall_back(rig, seconds=1.25, height=.25, head=(10, 16, 0), foot_L=(.15, .02, -.13), foot_R=(.07, .12, .02), arm_L=(.90, .10, .02), arm_R=(.92, -.20, .02), **{"skirt.F": (16, 0, 0), "skirt.B": (-14, 0, 0)}), topple),
    }
