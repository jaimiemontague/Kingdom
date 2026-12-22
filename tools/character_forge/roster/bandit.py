"""Bandit: a starving deserter turned robber. Patched rust-brown hood, a rag over his face, whatever armour the dead no longer needed, a hacked-up short blade and a crude knife."""
from math import atan2, cos, pi, radians, sin

from mathutils import Vector

from body import ARM, LEG, along, boot, cape, hand, head, head_space, leg, neck, pauldron
from kit import M, Sculpt, mix, ragged, rough, smoothstep, tint, turn
from rig import Humanoid, chain, hurt, idle, keys, run
from roster._brigands import bindings, cull, cull_head, fur, hacked, lined, lock, rag_end, scatter
from roster._commonfolk import Surface, after, fall_back, hem, keep_above, place, ramp, rope, sleeve, two_faced

RUST_CLOTH, OLD_RUST, RAG = M.cloth("#7d412a"), M.cloth("#4a281b"), M.cloth("#77745f")
QUILT, LINEN, TROUSERS, PATCH = M.cloth("#94835f"), M.cloth("#ab9e7e"), M.cloth("#584d3f"), M.cloth("#6f6545")
LEATHER, TAN, STRAP = M.leather("#4a3323"), M.leather("#755436"), M.leather("#2e2017")
IRON, STEEL, EDGE, BRASS, MAIL = M.metal("#66645f"), M.metal("#83888b"), M.metal("#b4b8b8"), M.metal("#7d6034"), M.mail("#74777a")
PELT, SKIN, CORD, STUFFING = M.fur("#5d4e3b"), M.skin("#a87a5a"), M.cloth("#8b7648"), M.fur("#b3a88c")
TORSO = chain("hips", "spine", "chest", soft=.06)


def short_blade(s, bone):
    """A falchion broken and reground too often, its grip bound with cord."""
    s.limb([((0, 0, -.090), (.015, .019)), ((0, .003, -.01), (.017, .020)), ((0, 0, .075), (.015, .018))], STRAP, bone, sides=8, front=(0, 1, 0))
    for i in range(4):
        s.ring((0, .002, -.060 + .030 * i), (.017, .021), .0045, CORD, bone, rot=(90 + 9 * scatter(i, 2), 0, 0), sides=8, tube=3)
    s.ball((0, .004, -.104), (.020, .026, .018), IRON, bone, sides=7, rows=5, dent=(.004, .03))
    s.limb([((0, -.088, .100), .009), ((0, -.045, .084), .013), ((0, .050, .082), .013), ((0, .078, .066), .010)], IRON, bone, sides=6, front=(0, 0, 1), dent=(.003, .03))
    hacked(s, [(.080, -.024, .030, .022), (.30, -.024, .036, .020), (.50, -.027, .052, .016), (.60, -.026, .062, .014), (.655, -.010, .056, .012), (.705, .026, .036, .006)], .02, STEEL, EDGE, bone,
           big=((.255, .022), (.43, .030), (.565, .018)), bite=.012, seed=4, bright=.55)


def crude_knife(s, bone):
    """A bar of iron, ground to a point, with rag for a handle."""
    s.limb([((0, 0, -.070), .013), ((0, 0, .0), .017), ((0, 0, .055), .015)], tint(RAG, .7), bone, sides=7, shape=lambda a, t: 1 + .10 * cos(26 * t + a))
    s.blade(.255, .040, .012, tint(IRON, .9), bone, point=.40, curve=.012, chipped=.010)


def build():
    rig = Humanoid(leg=1.0, torso=.98, arm=1.05, shoulders=1.0, hips=.96)
    r = rig
    tool = r.add("tool", "hand.R", r.grip("R"))
    s = Sculpt(rig, dirt=1.2)
    hips, chest, sh, nape = r["hips"].y, r["chest"].y, r["shoulder.L"].y, r["neck"].y

    # Quilted jack: channels of stuffing, slumped, cut open twice.
    leg(s, TROUSERS, radius=.068, ankle=.044, end=1.32, dent=(.006, .07))
    rings = [(hips - .02, .148, (.112, .118)), (hips + .06, .142, (.108, .110)), (hips + .13, .134, (.104, .106)), (chest - .02, .148, (.112, .116)), (chest + .08, .162, (.120, .122)),
             (sh, .150, (.106, .114)), (nape - .02, .080, .078)]
    skin = Surface(rings, 2.3)
    quilt = lambda a, t: 1 - .055 * (round(a * 48 / (2 * pi)) % 3 == 0)          # noqa: E731
    s.body(rings[:-1], QUILT, TORSO, sides=48, square=2.3, shape=quilt, paint=stitched, crease=50, dent=(.004, .09), cap=(True, False), cap_color=tint(TROUSERS, .6), fade=(.85, 1.05))
    flare = Surface([(hips - .28, .186, .172), (hips + .06, .146, .116)], 2.2)
    for a, wide, ln, lift, col in ((78, 118, .27, .004, QUILT), (182, 104, .30, .000, QUILT), (-74, 100, .17, .002, QUILT), (-22, 30, .25, .008, TAN), (8, 26, .20, .012, LINEN), (-112, 34, .29, .010, LEATHER)):
        n = max(3, round(wide / 11))                                             # the skirts of it: slit, cut down, eked out with scraps
        s.sheet(lambda u, v, a=a, w=wide, ln=ln, lift=lift: flare.at(a + (u - .5) * w * (1 - .10 * v), hips + .055 - ln * v + .13 * ragged(u, max(2, w / 26), a) * v ** 4, lift + .010 * v * sin(7 * u + a)),
                n, 4, .012, col, hem(), paint=lambda p, c, q=col is QUILT: stitched(p, c) if q else grimy(p, c), dent=(.005, .08), dirt=1.3, fade=(.78, 1.04))
    a, y = 50, chest - .070                                                      # a cut over the ribs, the wadding coming out
    s.limb([(skin.at(a - 9, y + .055, .001), .003), (skin.at(a, y, .004), .011), (skin.at(a + 8, y - .055, .001), .003)], tint(QUILT, .28), TORSO, sides=5, front=(sin(radians(a)), 0, cos(radians(a))), ao=.4)
    for i in range(3):
        f = (i + .6) / 3.4 - .5
        s.ball(skin.at(a + 17 * f, y - .11 * f, .006), (.014, .010, .009), tint(STUFFING, .85 + .1 * (i % 2)), TORSO, sides=5, rows=3, rot=(20 * i, 40 * i, 60 * i), dent=(.004, .015), dirt=.5)

    # Half a mail shirt: only the sword side of it is left, hanging by its shoulder.
    first = len(s.parts)

    def mail(u, v):
        a = 22 - 172 * u + 26 * v * (1 - u) - 16 * v * u
        low = hips - .10 + .17 * ragged(u, 6, 4.2)
        y = sh + .005 + (low - sh) * v
        return (flare if y < hips + .06 else skin).at(a, y, .013 + .004 * sin(9 * u + 5 * v))
    s.sheet(mail, 16, 11, .008, MAIL, lambda p: TORSO(p) if p[1] > hips + .02 else hem()(p), crease=70, dirt=1.4)
    lined(s, first)
    cull(s, first, lambda m, n: m[1] > chest + .125)

    # Belts: a cord, a stolen sword belt that hangs crooked, and what he has lifted this week.
    rope(s, [(.158 * sin(2 * pi * i / 18), hips + .075 + .004 * cos(5 * i), .124 * cos(2 * pi * i / 18) + .002) for i in range(18)], .010, CORD, "hips", closed=True)
    for x, ln in ((.034, .150), (.052, .110)):
        rope(s, [(x, hips + .072, .132), (x + .004, hips - .01, .152), (x + .012, hips + .07 - ln, .168)], .007, CORD, hem())
    s.ring((0, hips + .012, .004), (.168, .140), .010, STRAP, "hips", height=.040, rot=(2, 0, -11), sides=22, tube=4)
    s.box((-.035, hips + .008, .152), (.046, .050, .012), BRASS, "hips", bevel=.004, rot=(0, -8, -14))
    s.box((-.035, hips + .008, .158), (.024, .028, .010), STRAP, "hips", bevel=.002, rot=(0, -8, -14))
    s.ball((-.182, hips - .070, .082), (.044, .052, .036), TAN, "hips", sides=10, rows=7, dent=(.008, .04), rot=(0, -60, 6))      # a purse, not his
    s.limb([((-.176, hips - .026, .082), .020), ((-.172, hips - .012, .080), .013), ((-.168, hips + .008, .078), .024)], tint(TAN, .85), "hips", sides=8, dent=(.003, .02))
    with s.at((.186, hips - .068, .072), rot=(168, 20, 12)):                    # church silver, tied on by its foot
        s.lathe([(.030, -.062), (.026, -.054), (.008, -.044), (.008, -.018), (.030, -.004), (.038, .030), (.036, .046), (.030, .044)], tint(STEEL, 1.05), "hips", sides=10, dent=(.004, .04))
    rope(s, [(.158, hips + .018, .070), (.180, hips - .016, .074)], .006, CORD, "hips")
    with s.at((.030, hips - .010, -.150), rot=(10, 0, 62)):                      # hatchet through the back of the belt
        s.limb([((0, .15, 0), (.010, .013)), ((0, -.17, 0), (.011, .015))], M.wood("#5b4028"), "hips", sides=6)
        with s.at((.004, .120, 0), rot=(90, 90, 0)):
            hacked(s, [(-.045, .010, .080, .006), (-.020, .008, .088, .020), (.020, .008, .090, .020), (.050, .012, .082, .006)], .02, IRON, EDGE, "hips", steps=7, seed=8)

    # Arms: a rotten linen sleeve and a bandaged forearm on the left; torn mail, a rag and a strap on the right.
    fray = lambda seed, deep: lambda a, t: deep * ragged(a / (2 * pi), 5, seed) * smoothstep(.8, 1, t)       # noqa: E731
    sleeve(s, LINEN, radius=.050, end=1.24, which="L", dent=(.008, .06), lift=fray(1.7, .07), dirt=1.3)
    sleeve(s, SKIN, radius=.040, start=.84, end=2.0, which="L", wrist=.030)
    sleeve(s, MAIL, radius=.054, end=.66, which="R", dent=(.004, .06), lift=fray(5.1, .06))
    sleeve(s, SKIN, radius=.043, start=.34, end=2.0, which="R", wrist=.031, paint=grimy)
    for which, t0, t1, seed in (("L", 1.30, 1.98, 1), ("R", 1.16, 1.52, 5)):
        with s.side(which):
            bindings(s, lambda t, t0=t0, t1=t1: along(r, ARM, t0 + (t1 - t0) * t), lambda t, t0=t0: (.048 if t0 < 1.2 else .046) - .012 * t, LINEN, "forearm.L", turns=5 if which == "L" else 3, seed=seed)
            p = along(r, ARM, (t0 + t1) / 2)
            rag_end(s, p + Vector((.020, .0, -.038)), p + Vector((.030, -.120, -.050)), .017, LINEN, "forearm.L", out=(.3, 0, -1), seed=seed)
    with s.arm_space("forearm.L", "R"):
        s.body([(-.150, .042, .042), (-.158, .045, .045), (-.215, .040, .040), (-.226, .040, .040)], STRAP, "forearm.L", sides=11, crease=40, dent=(.003, .04))
        for y in (-.170, -.205):
            s.ring((0, y, 0), .0435, .004, TAN, "forearm.L", height=.010, sides=11, tube=4)
    with s.side("LR"):                                                           # wrists, so a bent hand never comes off
        s.limb([(along(r, ARM, 1.86), .031), (r["hand.L"], .030), (r["hand.L"] + r.arm_dir * .050, .027)], SKIN, chain("forearm.L", "hand.L", soft=.03), sides=8)
    hand(s, SKIN, "L", size=.94)
    hand(s, STRAP, "R", size=.98)

    # Legs: a dead rider's boot on the left, a split shoe and rags on the right.
    boot(s, LEATHER, top=.37, shaft=.058, width=.054, which="L", cuff=TAN)
    boot(s, TAN, top=0, width=.052, length=.235, which="R")
    with s.side("R"):
        bindings(s, lambda t: along(r, LEG, 1.24 + .68 * t), lambda t: .064 - .014 * t, LINEN, "shin.L", turns=6, tilt=.014, seed=9, dirt=.55)
        p = along(r, LEG, 1.30)
        rag_end(s, p + Vector((.058, 0, .02)), p + Vector((.085, -.13, .02)), .030, LINEN, "shin.L", out=(1, 0, 0), seed=3)
        f = r["foot.L"]
        bindings(s, lambda t: Vector((f.x, r.ground + .062 - .010 * t, f.z - .010 + .125 * t)), lambda t: .060, LINEN, "foot.L", turns=3, tilt=.004, seed=12, front=(0, 1, 0), dirt=.6)
    with s.side("L"):                                                            # somebody else's trousers, patched
        p = r["shin.L"]
        s.sheet(lambda u, v: Vector((p.x + .050 * sin(1.7 * (u - .5) * 2), p.y + .115 - .10 * v + .010 * u, p.z + .010 + .058 * cos(1.3 * (u - .5) * 2))), 4, 3, .008, PATCH, "thigh.L", dent=(.003, .03))

    # The face: hollow, unshaven, sleepless. Only the strip between hood and rag is kept.
    neck(s, SKIN, .046)
    first = len(s.parts)
    head(s, SKIN, eyes="#241a12", brow="#2a1d15", white="#c9a794", ears=0, age=.8, gaunt=.9, stubble=.7, frown=.9, weather=1.4, nose=1.0, scar=((-.026, .246), (-.070, .108), .014), dirt=1.2)
    del s.parts[first + 5]                                                       # one brow grew back in two halves
    with head_space(s):
        for path in (((-.014, .176), (-.026, .182), (-.037, .186)), ((-.054, .185), (-.068, .183), (-.084, .174))):
            s.limb([((x, y, .152 - 3.6 * max(0, -x - .040) ** 1.6), (q, .0045)) for (x, y), q in zip(path, (.0055, .0070, .0040))], M.fur("#2a1d15"), "head", sides=5, grain="x")
        s.limb([((-.030, .238, .130), (.002, .002)), ((-.038, .212, .1385), (.0042, .0022)), ((-.045, .188, .1475), (.0050, .0024)), ((-.050, .174, .1400), (.003, .002))], mix(SKIN, "#e0b4a0", .5), "head", sides=5, dirt=0)
        for k in (-1, 1):                                                        # raw lower lids
            s.limb([((.028 * k, .153, .112), .0020), ((.050 * k, .1475, .1180), .0028), ((.072 * k, .153, .106), .0020)], M.skin("#7c4034"), "head", sides=5, dirt=0)
    cull_head(s, first, lambda x, y, z: z < .02 or y < .098 or y > .315)
    with head_space(s):
        for i, x in enumerate((-.085, -.060, -.036, .018, .058, .080)):          # greasy hair stuck to his forehead
            ln = .055 + .035 * abs(scatter(i, 4))
            lock(s, [(x, .306, .118), (x * 1.04, .282, .136), (x * 1.06 + .008 * scatter(i, 1), .280 - .5 * ln, .141), (x * 1.02 + .016 * scatter(i, 1), .280 - ln, .142)], .011, M.fur("#2a1d15"), "head", flat=.4)

    first = len(s.parts)
    with head_space(s):
        def rag(u, v):
            """Pulled tight over the nose and tied behind; it bunches towards the ears and hangs in a point below the chin."""
            a = radians(-100 + 200 * u)
            side = abs(sin(a))
            top = .121 - .016 * sin(2 * abs(a)) + .012 * side ** 4
            low = -.030 - .090 * max(0, cos(a + .25)) ** 4 + .045 * ragged(u, 8, 6.1)
            y = top + (low - top) * v
            pull = .010 * sin(2 * pi * (2.6 * v * (1 - .45 * side) + .55 * side) + .8 * (a > 0)) * (.35 + .65 * side) * smoothstep(0, .25, v)
            ridge = .046 * pow(2.718, -(a / .34) ** 2) * (1 - smoothstep(.12, .60, v))
            wide = (.134 - .022 * v) * (1 + 4 * pull)
            return (wide * sin(a), y, -.004 + (.141 - .012 * v + pull + ridge) * cos(a))
        s.sheet(rag, 22, 10, .009, [RAG, tint(RAG, .8)], "head", colors=lambda u, v: int(v < .10), crease=60, dent=(.0035, .04), paint=grimy, dirt=1.3)
    lined(s, first)

    # Hood: two halves of old blanket sewn down the middle by a man who cannot sew.
    fold = hood(s)
    with head_space(s):
        s.limb([(fold(.5, .02 + .098 * i) + Vector((0, .004, 0)), (.0035, .006)) for i in range(10)], OLD_RUST, "head", sides=4, front=(0, 1, 0), ao=.3)
        for i in range(8):
            v, w = .07 + .105 * i + .02 * scatter(i, 3), .030 + .010 * scatter(i, 5)
            s.limb([(fold(.5 + k * w, v + .022 * k * scatter(i, 7)) + Vector((0, .008, -.004)), .0040) for k in (-1, 0, 1)], CORD, "head", sides=4, ao=.3)
        patch = lambda u, v: fold(.60 + .13 * u + .02 * v, .34 + .26 * v + .03 * u) * 1.03 + Vector((0, -.003, -.002))      # noqa: E731
        s.sheet(patch, 4, 4, .010, PATCH, "head", crease=60, ao=.4)
        for i in range(9):
            u, v = ((i / 3, 0), (1, (i - 3) / 3), ((9 - i) / 3, 1))[i // 3]
            p, q = patch(u, v), patch(.5 + (u - .5) * .72, .5 + (v - .5) * .72)
            s.limb([(p + (p - q) * .4 + p * .015, .003), (p.lerp(q, .5) + p * .035, .004), (q + p * .02, .003)], CORD, "head", sides=3, ao=.3)
        for i in range(9):                                                       # threads off the raw brim
            p = fold(.10 + .10 * i + .03 * scatter(i, 1), 0)
            s.limb([(p, .0030), (p + Vector((.012 * scatter(i, 2), -.020, .012)), .0024), (p + Vector((.030 * scatter(i, 2), -.045 - .02 * scatter(i, 4), .010)), .001)], tint(RUST_CLOTH, 1.2), "head", sides=3, ao=.3)

    def cowl(u, v):
        """Bunched round the neck, then over the shoulders to a hem the moths have had."""
        a = 2 * pi * u + pi
        out, deep = .078 + .184 * v ** .55, .074 + .136 * v ** .55
        rolls = .018 * sin(14 * v + 2.6 * sin(a + .6) + 1.2 * sin(3 * a)) * (1 - v) ** .7 + .085 * out * v * sin(6 * a + 1.8 * sin(2 * a) + .7)
        fall = .170 * v ** 1.6 * (1 + .30 * max(0, cos(a - .7)) + .30 * max(0, -cos(a)))
        return ((out + rolls) * sin(a), nape + .056 - fall - .050 * v * sin(a) ** 2 + .110 * ragged(u % 1, 12, 3.3) * v ** 4 * smoothstep(0, .06, min(u, 1 - u)), (deep + rolls) * cos(a) + .010)
    first = len(s.parts)
    two_faced(s, cowl, 34, 9, .012, RUST_CLOTH, OLD_RUST, "chest", loop=True, crease=60, dent=(.006, .07), paint=grimy, fade=(.82, 1.06))
    cull(s, first, lambda m, n: m[1] > nape - .045 and n[0] * m[0] + n[2] * m[2] < 0)
    cape(s, tint(RUST_CLOTH, .86), top=sh + .015, hem=.40, width=(.140, .205), back=(.150, .215), joints=3, stiff=.30, torn=.34, notches=7, columns=18, folds=5, depth=.030, thickness=.010, dent=(.007, .10), dirt=1.4)

    # One beaten plate, tied on with cord, and a scrap of pelt over the mail.
    pauldron(s, IRON, size=.108, plates=2, trim=tint(IRON, .7), which="L", dent=(.012, .07), dirt=1.7, paint=rusty)
    with s.arm_space("arm.L", "L"):
        rope(s, [((.014 + .082 * sin(a)), -.074 + .010 * cos(2 * a), .084 * cos(a)) for a in (2 * pi * i / 14 for i in range(14))], .007, CORD, "arm.L", closed=True)
    rope(s, [(.150, sh + .070, .052), (.108, sh + .020, .130), *(skin.at(28 - 21 * i, chest + .085 - .026 * i, .026) for i in range(8))], .0085, CORD, TORSO)
    with s.arm_space("arm.L", "R"):
        rows = [(0, .018, .082), (.25, .066, .070), (.5, .090, .030), (.75, .094, -.030), (1, .090, -.090), (1.4, .084, -.160)]

        def shoulder(u, v):
            i = max(0, min(4, sum(v >= q[0] for q in rows) - 1))
            f = (v - rows[i][0]) / (rows[i + 1][0] - rows[i][0])
            w, y = (rows[i][k] + (rows[i + 1][k] - rows[i][k]) * f for k in (1, 2))
            return .012 + w * sin(2 * pi * u), y, w * cos(2 * pi * u)
        first = len(s.parts)
        s.sheet(lambda u, v: shoulder(-u, v * (.98 + .10 * sin(9 * 2 * pi * u))), 18, 5, .008, tint(PELT, .7), "arm.L", dent=(.006, .04), crease=70)
        lined(s, first, r["arm.L"].xz)
        fur(s, shoulder, [(18, .66, 1.04), (15, .40, .78), (11, .14, .52)], PELT, "arm.L", width=.015, lay=.007, seed=40, tip="#8f7d61", grain=None, stray=1.3, ends=.35, sides=3, flat=.7, dirt=1.2)

    with s.held("R"):
        short_blade(s, tool)
    with s.held("L"):
        crude_knife(s, "hand.L")
    return dict(sculpt=s, height=rig.height + .02, stride=2.7, clips=motion(rig))


def grimy(p, c):
    """Years of hands, smoke and sleeping in ditches."""
    return tint(c, 1 - .42 * max(0, min(1, 1.6 * rough(p, .09, 4) + .1)))


def rusty(p, c):
    """Iron left out in the rain for a winter."""
    return mix(c, "#5b3320", max(0, min(.85, 2.2 * rough(p, .06, 9) + .10)))


def stitched(p, c):
    """The grooves of a quilted jack hold the dirt: one line of stitches to every three points round the body."""
    k = round(atan2(p[0], p[2] * 1.28) * 48 / (2 * pi)) % 3
    return grimy(p, tint(c, .55) if k == 0 else c)


def hood(s):
    """A sack of a hood that hangs in folds and droops to a point behind. Returns fn(u, v): u over the head from one jaw to the other, v from brim to back seam."""
    def fold(u, v):
        k, q = (1 if u > .5 else -1), abs(2 * u - 1)
        up = sin(pi / 2 * min(1, q / .52))                                       # how far down the side: 0 crown, 1 widest
        wide = .162 * up if q < .52 else .162 - .030 * smoothstep(.52, 1, q)
        top = .292 + .075 * sin(pi * min(1, v * 1.25) ** .8) - .085 * smoothstep(.62, 1, v)
        y = .165 + (top - .165) * cos(pi / 2 * min(1, q / .52)) if q < .52 else .165 - .250 * (q - .52) / .48
        front, rear = .178 - .030 * smoothstep(.45, 1, q) - .014 * (1 - up), -.196 + .034 * smoothstep(.5, 1, q)
        z = front + (rear - front) * v
        x = k * wide * (1 - v ** 3.2) ** .5 * (1 + .045 * sin(pi * v) + .05 * smoothstep(.12, 0, v))
        droop = pow(2.718, -(q / .34) ** 2 - ((v - .92) / .24) ** 2)
        y, z = y - .035 * droop, z - .075 * droop
        sag = .0085 * sin(16 * v + 3.0 * q + 1.5 * k) * smoothstep(.02, .25, v) * smoothstep(1, .7, v) + .007 * sin(11 * q - 7 * v + k) * smoothstep(1, .85, v)
        x, y = x + k * sag, y - sag * (1 - up)
        return Vector((x, y, z - .042 * ragged(u, 11, 2.2) * (1 - smoothstep(0, .12, v))))
    first = len(s.parts)
    with head_space(s):
        s.sheet(fold, 24, 14, .013, RUST_CLOTH, "head", crease=60, dent=(.004, .07), paint=grimy, fade=(.86, 1.06))
    top = s.rig["head"]
    cull(s, first, lambda m, n: m[2] < top.z - .065 and m[1] > top.y + .050 and n[2] > 0)      # the lining, where nobody sees it
    return fold


def motion(rig):
    # Low and side-on, dagger hidden behind the wrist, falchion loose and ready.
    rig.stance = dict(hips=(-.01, -.115, -.02), hips_r=(12, -26, 0), spine=(12, -4, 3), chest=(8, 2, 0), head=(-34, 30, -4),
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
    slink = dict(hips=(0, -.075, 0), hips_r=(4, 0, 0), spine=(5, 0, 0), chest=(4, 0, 0), head=(-16, 0, 0), aim_R=(.30, .05, -.95), edge_R=(.2, -1, 0), aim_L=(.80, -.30, -.10), edge_L=(.2, .2, 1), foot_L=(.02, 0, 0), foot_R=(.02, 0, 0))
    after.rig = rig

    def spill(p, t):
        place(p, "tool", (-.95, .020, -.62), (turn(0, -64, 0) @ turn(0, 0, -60)).to_quaternion(), ramp(.30, .64)(t))
        keep_above(p, "tool", [(0, 0, .70), (0, 0, -.12)])
    return {
        "idle": idle(rig, seconds=2.2, breath=1.2, sway=0, look=24, extra=prowl),
        "walk": run(rig, slink, stride=2.7, bob=.035, lean=24, arms=.30, twist=13, lift=.32, swing_R=.45, swing_L=.8, carry_R=(.62, -.52, -.20), carry_L=(.10, -.42, .52),
                    extra=lambda t: dict(elbow_R=(.9, .3, -.6))),
        "attack": keys(.66, [(0, {}), (.34, coil, "stop"), (.50, slash, "hit"), (.64, past, "stop"), (1, {}, "stop")], base=rig.stance, impact=.50),
        "attack2": keys(.70, [(0, {}), (.36, raise_knife, "stop"), (.52, plunge, "hit"), (.66, dict(plunge, hips=(-.03, -.165, .15)), "stop"), (1, {}, "stop")], base=rig.stance, impact=.52),
        "hurt": hurt(rig, power=1.15),
        "dead": after(fall_back(rig, height=.15, head=(4, -40, 0), arm_L=(.95, .30, .04), arm_R=(.92, -.30, .02), **{"skirt.F": (14, 0, 0), "skirt.B": (-10, 0, 0)}), spill),
    }
