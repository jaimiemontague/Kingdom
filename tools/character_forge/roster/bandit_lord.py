"""Bandit lord: a warlord who earned it. Thick neck, broken nose, one dead eye; a battered spectacle-helm with one horn snapped short, a filthy wolfskin over lamellar and mail, other men's treasures on his belt, a notched bearded axe."""
from math import cos, pi, radians, sin

from mathutils import Vector
import numpy as np

from body import ARM, HEAD, LEG, along, boot, cape, hand, head, head_point, head_space, neck, pauldron, robe
from kit import M, Sculpt, mix, ragged, rough, smoothstep, tint, turn
from rig import Clip, Humanoid, chain, hurt, idle, keys, run, solve
from roster._brigands import bindings, cull_head, fur, hacked, lined, lock, rag_end, scatter
from roster._commonfolk import Surface, after, both_hands, fall_back, hem, keep_above, noise, place, ramp, rope, slab, sleeve, stud

RED, LIVERY, TROUSERS = M.cloth("#6e211f"), M.cloth("#3a4856"), M.cloth("#3b352f")
PELT, HAIR, GREY, SKIN, HORN = M.fur("#675a49"), M.fur("#241b15"), "#8b857a", M.skin("#966850"), M.bone("#8d7c62")
IRON, DARK_IRON, MAIL, TARNISH, STEEL, EDGE = M.metal("#6f7173"), M.metal("#494a4b"), M.mail("#6d7073"), M.metal("#64502e"), M.metal("#6a6e71"), M.metal("#aeb3b4")
LEATHER, STRAP, WOOD, CORD, TOOTH, DARK = M.leather("#4a3222"), M.leather("#2a1d15"), M.wood("#58402a"), M.cloth("#85724a"), M.bone("#a89878"), M.plain("#100c0a")
TORSO, BIG = chain("hips", "spine", "chest", soft=.06), 1.06


def bearded_axe(s, bone):
    """One long-bearded blade, chewed along the edge, on a haft bound in old leather."""
    s.limb([((.004 * scatter(i, 3), .005 * scatter(i, 4), -.62 + 1.51 * i / 9), (.021 + .002 * scatter(i, 5), .026)) for i in range(10)], WOOD, bone, sides=8, front=(0, 1, 0), grain="z")
    s.limb([((0, 0, -.665), .012), ((0, 0, -.65), .030), ((0, 0, -.60), .032), ((0, 0, -.585), .026)], DARK_IRON, bone, sides=8, dent=(.003, .04))
    for a, b, n in ((-.52, -.24, 5), (-.07, .14, 4)):
        bindings(s, lambda t, a=a, b=b: Vector((0, 0, a + (b - a) * t)), lambda t: .028, LEATHER, bone, turns=n, tilt=0, sides=7, seed=n, front=(0, 1, 0), stain="#1c130e")
    slab(s, [((0, .125, .735), (.030, .050)), ((0, .085, .735), (.026, .044)), ((0, .045, .735), (.036, .072)), ((0, -.045, .735), (.036, .080)), ((0, -.070, .735), (.020, .080))], DARK_IRON, bone, dent=(.004, .05))
    hacked(s, [(.425, .272, .290, .004), (.455, .222, .316, .008), (.51, .165, .332, .014), (.57, .108, .340, .022), (.625, .066, .344, .034), (.66, .040, .345, .046), (.80, .040, .338, .044), (.835, .070, .330, .026),
               (.855, .160, .322, .012), (.868, .240, .312, .005), (.874, .285, .304, .003)], .04, STEEL, EDGE, bone, steps=27, bite=.016, big=((.50, .024), (.605, .040), (.765, .026)), seed=11, bright=.72)
    for k in (-1, 1):                                                            # langets, nailed on
        s.box((.024 * k, 0, .56), (.006, .024, .22), DARK_IRON, bone, bevel=0)
        for z in (.48, .60):
            stud(s, (.027 * k, 0, z), (k, 0, 0), .009, IRON, bone)
    for i, (z, ln) in enumerate(((.42, .20), (.41, .15))):
        s.limb([((0, 0, z - .012), (.028, .032)), ((0, 0, z + .012), (.028, .032))], tint(RED, .9), bone, sides=7, front=(0, 1, 0))
        rag_end(s, (.018 - .036 * i, .026, z), (.030 - .060 * i, .060, z - ln), .034, RED, bone, out=(1 - 2 * i, 0, 0), seed=i + 2)


def helm(s):
    """Spectacle-helm of riveted bands. The left horn went the way of the man who swung at it."""
    with head_space(s, BIG), s.at(rot=(-3, 0, 0)):
        rings = [(.196, .160, (.164, .182)), (.206, .163, (.167, .185)), (.240, .163, (.166, .185)), (.262, .157, (.159, .178)), (.300, .140, (.140, .159)), (.338, .108, (.108, .124)), (.368, .062, (.062, .074)), (.380, .012, .012)]
        s.body(rings, [DARK_IRON, DARK_IRON, IRON, IRON, IRON, IRON, IRON], "head", sides=26, square=2.15, crease=40, dent=(.0075, .075), paint=rusty, dirt=1.5, cap_color=DARK)
        for a in (0, 90, 180, 270):
            x, z = sin(radians(a)), cos(radians(a))
            s.limb([((.164 * x, .238, (.168 if z > 0 else .186) * z), (.017, .006)), ((.144 * x, .302, .146 * z), (.015, .006)), ((.074 * x, .366, .078 * z), (.013, .006)), ((0, .386, 0), (.012, .006))], DARK_IRON, "head", sides=6, front=(x, .4, z), dent=(.002, .04))
        s.lathe([(.024, -.008), (.020, .010), (.008, .018), (.001, .020)], DARK_IRON, "head", center=(0, .380, 0), sides=8)
        for i in range(10):
            a = radians(-108 + 24 * i)
            if i != 3:                                                           # one rivet lost
                stud(s, (.165 * sin(a), .222, .168 * cos(a)), (sin(a), 0, cos(a)), .0095, IRON, "head")
        # The guard: iron plates round the eyes and a bar down the broken nose, bent where a blow landed.
        for k in (-1, 1):
            verts, m = [], 16
            for i in range(m):
                c, d = cos(2 * pi * i / m), sin(2 * pi * i / m)
                hole = (.053 + .032 * c, .159 + (.019 + .006 * c) * d + .003 * c)          # slanted like a scowl
                c, d = (abs(q) ** .62 * (1 if q > 0 else -1) for q in (c, d))
                rim = (.058 + .056 * c, .161 + (.052 if d > 0 else .044 + .012 * c - .006 * (k > 0)) * d)
                for (x, y), back in ((hole, 0), (rim, 0), (hole, .012), (rim, .012)):
                    verts.append((k * x, y, .026 + .146 * max(0, 1 - (x / .158) ** 2.25) ** .444 - .10 * max(0, .140 - y) - back))
            quads = [(4 * i + p, 4 * i + q, 4 * ((i + 1) % m) + q, 4 * ((i + 1) % m) + p) for i in range(m) for p, q in ((0, 1), (1, 3), (3, 2), (2, 0))]
            s.solid(verts, quads, DARK_IRON, "head", crease=35, paint=lambda p, c: mix(c, rusty(p, c), .5), dent=(.002, .03), edge=1.6)
        s.limb([((0, .214, .172), (.018, .006)), ((.001, .172, .176), (.013, .008)), ((.004, .130, .188), (.014, .007)), ((.008, .100, .193), (.018, .006)), ((.009, .090, .190), (.011, .005))], DARK_IRON, "head", sides=6, edge=1.6)

        def horn(p, c):
            """Dark tip, dirty ridges at the root."""
            far = smoothstep(.17, .40, (p[0] ** 2 + (p[1] - .27) ** 2) ** .5)
            return mix(tint(c, .80 + .30 * abs(sin(70 * abs(p[0]))) * (1 - far)), "#1d1712", .92 * far)
        whole = [(-.140, .258, .000, .048), (-.205, .270, .010, .045), (-.275, .305, .038, .038), (-.330, .370, .078, .029), (-.352, .450, .118, .018), (-.345, .520, .150, .004)]
        s.tube([p[:3] for p in whole], [p[3] for p in whole], HORN, "head", per=3, sides=8, shape=lambda a, t: 1 + .07 * sin(75 * t) * (1 - t) + .03 * sin(2 * a), paint=horn, dent=(.002, .03))
        stump = [((.140, .258, 0), .048), ((.180, .264, .006), .047), ((.215, .274, .014), .045), ((.240, .285, .022), .043), ((.236, .296, .024), .030), ((.274, .322, .036), .005)]
        s.limb(stump, HORN, "head", sides=9, crease=40, paint=lambda p, c: tint(c, .72 + .30 * abs(sin(75 * p[0]))), dent=(.007, .02))
        for k, w in ((-1, 1), (1, 1)):
            s.limb([((.128 * k, .255, 0), .058), ((.158 * k, .260, .002), .056), ((.166 * k, .262, .003), .051)], DARK_IRON, "head", sides=11, dent=(.004, .05), paint=rusty)


def rusty(p, c):
    return mix(c, "#4d2e1e", max(0, min(.8, 2.0 * rough(p, .07, 5) + .08)))


def build():
    rig = Humanoid(leg=1.02, torso=1.06, arm=1.12, shoulders=1.42, hips=1.30, neck=.5)
    r = rig
    tool = r.add("tool", "hand.R", r.grip("R"))
    s = Sculpt(rig, dirt=1.2)
    hips, chest, sh, ny = r["hips"].y, r["chest"].y, r["shoulder.L"].y, r["neck"].y

    # Lamellar over the gut: rows of iron scales laced to leather, each lying over the row below, a few gone.
    with s.side("LR"):
        s.limb([(along(r, LEG, t), k) for t, k in ((0, .118), (.3, .116), (.75, .094), (1.0, .086), (1.25, .088))], TROUSERS, chain("hips", *LEG, soft=.055), sides=9)
    rows = [(hips - .06, .222, (.196, .180)), (hips + .06, .236, (.210, .176)), (hips + .15, .242, (.216, .172)), (chest, .252, (.206, .176)), (chest + .10, .264, (.192, .184)), (sh + .01, .246, (.164, .172)), (ny, .110, (.104, .104))]
    skin = Surface(rows, 2.45)
    s.body(rows, STRAP, TORSO, sides=18, square=2.45)
    for row in range(6):
        verts, quads, look = [], [], []
        y, tall = hips + .076 + .070 * row, .086
        for i in range(25):
            j = i + 40 * row
            if noise(j, 6) > .955:
                continue
            a, half, slip = -122 + 10.0 * (i + .5 * (row % 2)), 4.6, .006 * scatter(j, 1)
            for up, out in ((0, .020 + .005 * scatter(j, 2)), (tall, .005)):
                for q in (-half, half):
                    verts += [skin.at(a + q + 14 * slip * (up > 0), y + up + slip, out + .004 * scatter(j, 3) * q / half), skin.at(a + q, y + up + slip, -.004)]
            v = len(verts) - 8
            quads += [(v, v + 2, v + 6, v + 4), (v, v + 2, v + 3, v + 1), (v, v + 4, v + 5, v + 1), (v + 2, v + 6, v + 7, v + 3)]
            look += [int(4 * noise(j, 4))] * 4
        s.solid(verts, quads, [tint(IRON, k) for k in (.50, .64, .78, .95)], TORSO, face_colors=look, paint=rusty, crease=30, dirt=1.5, edge=.4)
    neck(s, SKIN, .096)

    # Below the belt: torn mail over a tunic that was crimson once.
    robe(s, RED, top=hips + .05, hem=.30, waist=(.206, .182), flare=(.286, .262), folds=9, depth=.050, torn=.20, notches=17, sides=40, dent=(.008, .10), dirt=1.4)
    robe(s, MAIL, top=hips + .06, hem=.50, waist=(.234, .206), flare=(.285, .258), folds=7, depth=.040, torn=.16, notches=13, sides=36, dirt=1.4)
    flare = Surface([(hips + .06, .240, .212), (.44, .310, .285)], 2.2)
    for a, w, ln, col in ((4, 30, .40, RED), (-24, 13, .30, LIVERY), (46, 17, .26, LEATHER), (63, 15, .22, LEATHER), (-52, 16, .25, LEATHER), (-70, 16, .20, LEATHER)):
        s.sheet(lambda u, v, a=a, w=w, ln=ln: flare.at(a + (u - .5) * w * (1 + .10 * v), hips + .055 - ln * v + .09 * ragged(u, 3, a) * v ** 4, .010 + .012 * v + .005 * sin(6 * u + 5 * v + a)),
                4, 5, .012, col, hem(), dent=(.004, .06), dirt=1.3, fade=(.8, 1.05))

    # A war belt a hand wide, cut about, with other men's metal nailed to it.
    y = hips + .070
    s.body([(y - .062, .262, (.236, .214)), (y - .050, .268, (.242, .220)), (y + .050, .264, (.240, .214)), (y + .060, .256, (.232, .208))], [STRAP, LEATHER, STRAP], "hips", sides=28, square=2.35, crease=40, dent=(.005, .07), cap_color=STRAP, dirt=1.3)
    girth = Surface([(y - .06, .268, (.242, .220)), (y + .06, .264, (.240, .214))], 2.35)
    s.ring(girth.at(4, y, .012), (.048, .054), .010, DARK_IRON, "hips", rot=(88, 4, 0), sides=14, tube=5, dent=(.003, .03))
    s.box(girth.at(6, y, .016), (.110, .014, .012), IRON, "hips", rot=(0, 5, -6), bevel=.003)
    for i, (a, size, col) in enumerate(((-24, .036, TARNISH), (-44, .030, IRON), (-63, .034, DARK_IRON), (32, .032, IRON), (52, .036, TARNISH), (74, .030, DARK_IRON))):
        s.lathe([(size, -.004), (size * .96, .003), (size * .45, .013), (.001, .017)], col, "hips", center=girth.at(a, y + .008 * scatter(i, 2), .003), rot=(90 - 6 * scatter(i, 3), a, 0), sides=7, dent=(.003, .025))
    for a, b, low in ((-14, -34, .030), (22, 42, -.020), (-54, -72, .010)):       # knife scars in the leather
        s.limb([(girth.at(a + (b - a) * t, y + .040 - low * 2 * t - .03 * t, .002), (.004 * sin(pi * t) + .001, .003)) for t in (0, .5, 1)], M.leather("#7d5f45"), "hips", sides=4)
    trophies(s, r, hips)

    # Arms like gateposts: ragged mail to the elbow, old scars, one bracer of iron splints and one of rags and hide.
    sleeve(s, MAIL, radius=.082, end=.80, dent=(.005, .07), lift=lambda a, t: .07 * ragged(a / (2 * pi), 7, 3.1) * smoothstep(.8, 1, t))
    sleeve(s, SKIN, radius=.074, start=.34, end=2.0, wrist=.052, paint=scarred)
    with s.side("LR"):
        s.limb([(r["hand.L"] + r.arm_dir * d, k) for d, k in ((-.046, .026), (-.026, .046), (0, .053), (.055, .046))], SKIN, "hand.L", sides=8)
    fore = (r["hand.L"] - r["forearm.L"]).length
    with s.arm_space("forearm.L", "L"):
        s.body([(-.050, .080, .080), (-.062, .083, .083), (-.215, .064, .064), (-.228, .066, .066)], LEATHER, "forearm.L", sides=12, crease=40, dent=(.004, .05), cap_color=STRAP)
        for a in range(-30, 215, 35):
            q = radians(a)
            s.limb([((.082 * sin(q), -.066 - .008 * (a % 3), .082 * cos(q)), (.016, .004)), ((.078 * sin(q), -.140, .078 * cos(q)), (.017, .005)), ((.069 * sin(q), -.206 - .006 * (a % 4), .069 * cos(q)), (.014, .004))], DARK_IRON, "forearm.L", sides=5, front=(sin(q), 0, cos(q)), paint=rusty)
            for y, k in ((-.088, .086), (-.186, .077)):
                stud(s, (k * sin(q), y, k * cos(q)), (sin(q), 0, cos(q)), .0075, TARNISH, "forearm.L")
    with s.side("R"):
        bindings(s, lambda t: along(r, ARM, 1.20 + .74 * t), lambda t: .080 - .020 * t, LEATHER, "forearm.L", turns=6, tilt=.012, sides=12, seed=4, stain="#1c130e")
    with s.arm_space("arm.L", "R"):
        s.ring((0, -.225, 0), .078, .009, TARNISH, "arm.L", sides=12, tube=4, height=.024, dent=(.003, .04), rot=(4, 0, 5))
    hand(s, SKIN, "L", size=1.18)
    hand(s, SKIN, "R", size=1.18)

    # Boots bound in hide and cord.
    boot(s, STRAP, top=.26, shaft=.082, width=.078, length=.285, toe=1.15, sole="#1c140e")
    for side, seed in (("L", 60), ("R", 80)):
        with s.side(side):
            top, low = along(r, LEG, 1.16), along(r, LEG, 1.74)

            def shin(u, v):
                p = top.lerp(low, v)
                k = .100 - .012 * v
                return Vector((p.x + k * sin(2 * pi * u), p.y, p.z + k * 1.05 * cos(2 * pi * u)))
            first = len(s.parts)
            s.sheet(lambda u, v: shin(-u, v * (1 + .08 * sin(8 * pi * u))), 12, 3, .008, tint(PELT, .6), "shin.L", crease=70, grain="y")
            lined(s, first, r["shin.L"].xz)
            fur(s, shin, [(11, .60, 1.12), (9, .12, .74)], tint(PELT, .9), "shin.L", width=.024, lay=.014, seed=seed, sides=3, flat=.7, stray=.8)
            for v0, v1, twist in ((.18, .52, .4), (.52, .86, 2.2)):
                rope(s, [shin(i / 10, v0 + (v1 - v0) * (.5 + .5 * cos(2 * pi * i / 10 + twist))) * 1 + (shin(i / 10, .5) - top.lerp(low, .5)).normalized() * .010 for i in range(10)], .007, STRAP, "shin.L", closed=True)


    # Cloak, one dented plate, and the wolf over all of it.
    cape(s, RED, top=sh + .02, hem=.16, width=(.235, .395), back=(.235, .345), folds=7, depth=.040, stiff=.42, drag=.8, torn=.44, notches=7, columns=30, thickness=.014, dent=(.009, .12), dirt=1.4)
    pauldron(s, IRON, size=.158, plates=2, trim=DARK_IRON, which="L", dent=(.013, .09), paint=rusty, dirt=1.5)
    wolfskin(s, sh, chest, ny)

    face(s)
    beard(s, r)
    helm(s)
    with s.held("R"):
        bearded_axe(s, tool)
    return dict(sculpt=s, height=rig.height + .04, stride=2.4, clips=motion(rig))


def scarred(p, c):
    """Pale seams across sunburnt skin."""
    for (x, y, z), (dx, dy, dz) in (((-.42, 1.08, .06), (.05, .10, 0)), ((.40, 1.12, .06), (-.03, .09, .02)), ((-.36, 1.17, .07), (.08, .03, 0))):
        d = Vector((p[0] - x, p[1] - y, p[2] - z))
        a = Vector((dx, dy, dz))
        t = max(-.5, min(.5, d.dot(a) / a.length_squared))
        c = mix(c, "#cf9c84", .8 * pow(2.718, -((d - a * t).length / .009) ** 2))
    return tint(c, 1 - .35 * max(0, min(1, 1.6 * rough(p, .11, 3))))


def trophies(s, r, hips):
    """Taken from people who no longer need them."""
    # A knight's helm, stove in on one side, hung by its strap.
    steel = M.metal("#6f7579")
    with s.at((-.285, hips - .120, .130), rot=(16, -52, 14)):
        rope(s, [(.045, .02, .0), (.030, .13, -.03), (.005, .17, -.045)], .007, STRAP, "hips")
        rope(s, [(-.045, .02, .0), (-.020, .12, -.03), (.005, .17, -.045)], .007, STRAP, "hips")
        s.body([(-.115, .064, (.074, .066)), (-.060, .070, (.086, .072)), (.004, .071, (.080, .076)), (.010, .076, (.084, .080)), (.026, .074, (.082, .078)), (.075, .052, (.054, .060)), (.108, .012, (.012, .016))],
               steel, "hips", sides=14, square=2.2, crease=35, dent=(.011, .06), cap_color=DARK)
        s.limb([((.078 * sin(q), .008, .084 * cos(q)), (.002, .006)) for q in (-.95, -.5, 0, .5, .95)], DARK, "hips", sides=4, front=(0, 1, 0), dirt=0)
        for i in range(6):
            s.box((-.030 + .022 * (i % 3), -.040 - .022 * (i // 3), .078), (.007, .007, .010), DARK, "hips", bevel=0)
    # A crown, sat on and tied to the belt.
    with s.at((.262, hips - .080, .100), rot=(14, 62, 20), scale=(1.12, 1, .74)):
        s.ring((0, 0, 0), .062, .005, TARNISH, "hips", height=.028, sides=15, tube=4, dent=(.006, .04))
        for i in (0, 1, 2, 4):
            a = 2 * pi * i / 5
            s.limb([((.062 * sin(a), .008, .062 * cos(a)), (.017, .004)), (((.066 + .008 * scatter(i, 1)) * sin(a), .050 - .010 * (i == 2), .066 * cos(a)), (.005, .003))], TARNISH, "hips", sides=4, front=(sin(a), 0, cos(a)))
        rope(s, [(0, .13, -.03), (0, .05, -.055), (0, -.010, -.062)], .007, CORD, "hips")
    # Broken blades on a thong, a purse, and teeth and signet rings round his neck.
    for i in range(3):
        with s.at((-.240 + .012 * i, hips - .045 - .012 * i, -.060 - .040 * i), rot=(168 + 6 * i, 90, 8 * scatter(i, 2))):
            s.limb([((0, -.03, 0), .010), ((0, .012, 0), .011)], STRAP, "hips", sides=6)
            s.box((0, .016, 0), (.050, .010, .014), TARNISH if i == 1 else DARK_IRON, "hips", bevel=.003)
            s.limb([((0, .02, 0), (.014, .003)), ((.002, .10 + .02 * i, 0), (.012, .003)), ((.010, .135 + .02 * i, 0), (.002, .002))], IRON, "hips", sides=4, front=(0, 0, 1), crease=20)
    at = lambda t: Vector((.150 * sin(pi * (t - .5)), r["shoulder.L"].y - .010 - .190 * cos(pi * (t - .5)) ** .8, .205 + .042 * cos(pi * (t - .5))))       # noqa: E731
    rope(s, [at(i / 12) for i in range(13)], .006, STRAP, "chest")
    for i in range(9):
        p = at((i + 2.5) / 13)
        if i in (2, 6):
            s.ring(p - Vector((0, .018, -.004)), .013, .0045, TARNISH, "chest", rot=(80, 25 * scatter(i, 1), 0), sides=9, tube=4)
        elif i == 4:
            s.lathe([(.032, -.003), (.033, .002), (.020, .006), (.001, .007)], TARNISH, "chest", center=p - Vector((0, .034, -.006)), rot=(84, 0, 0), sides=10, dent=(.003, .02))
        else:
            q = .010 * scatter(i, 4)
            s.limb([(p, .008), (p + Vector((q, -.026, .008)), .0085), (p + Vector((q * 2.4, -.058 - .4 * abs(q), .002)), .001)], TOOTH, "chest", sides=5)


def wolfskin(s, sh, chest, ny):
    """Hide first, then hair over it in tiers. It is open down the front, the forepaws knotted across his chest."""
    def back(u, v, drop=0.0):
        a = radians(30 + 300 * u)
        front, side = max(0, cos(a)), sin(a) ** 2
        short = 1 - .20 * max(0, sin(a))                                         # hitched up off the iron shoulder
        v *= short
        out, deep = .100 + .330 * v ** .75, .100 + (.232 - .050 * front) * v ** .75
        out, deep = out + drop, deep + drop
        return Vector((out * sin(a), ny + .052 + drop - (.235 - .020 * side) * v ** (1.7 + 1.5 * side) - .012 * front + .030 * side * v, deep * cos(a) + .012 * sin(5 * a) * v))
    first = len(s.parts)
    s.sheet(lambda u, v: back(1 - u, v * (.98 + .06 * sin(31 * u)), -.014), 26, 6, .010, tint(PELT, .5), "chest", crease=70, dent=(.004, .07), grain="y")
    lined(s, first)
    fur(s, back, [(34, .74, 1.12), (31, .50, .94), (25, .28, .74), (18, .08, .52)], PELT, "chest", width=.031, lay=.022, seed=20, tip="#93846c", sides=3, flat=.7, stray=1.2, ends=.35, dirt=1.4)
    for k in (-1, 1):
        path = [Vector((.168 * k, sh + .030, .150)), Vector((.140 * k, sh - .060, .212)), Vector((.105 * k, chest + .070, .232)), Vector((.062 * k, chest + .012 - .02 * k, .240))]
        s.limb([(p, (w, w * .62)) for p, w in zip(path, (.050, .042, .034, .036))], tint(PELT, .8), TORSO, sides=8, dent=(.006, .04), grain="y")
        leg = lambda u, v, k=k, path=path: path[min(2, int(v * 3))].lerp(path[min(2, int(v * 3)) + 1], v * 3 - min(2, int(v * 3))) + Vector((.040 * sin(2 * pi * u), 0, .026 * cos(2 * pi * u))) * (1 - .25 * v)      # noqa: E731
        fur(s, leg, [(6, .55, .96), (6, .22, .68), (5, .0, .36)], PELT, TORSO, width=.019, lay=.009, seed=90 + k, tip="#93846c", sides=3, flat=.7, grain="y", stray=.6, span=(-.32, .32))
        for i in range(4):
            q = path[3] + Vector((-.026 + .017 * i, -.018, .016))
            s.limb([(q, .008), (q + Vector((0, -.018, .012)), .007), (q + Vector((0, -.036, .004)), .001)], M.bone("#3a3128"), TORSO, sides=4)
    rope(s, [(-.084, chest + .058, .262), (-.040, chest + .036, .272), (-.004, chest + .024, .276), (.040, chest + .034, .272), (.084, chest + .052, .262)], .009, CORD, TORSO)
    s.ball((-.004, chest + .024, .278), (.017, .015, .013), CORD, TORSO, sides=7, rows=5, dent=(.003, .02))
    for x in (-.018, .014):
        rope(s, [(-.004, chest + .020, .282), (x, chest - .020, .284), (x * 1.6, chest - .066, .276)], .006, CORD, TORSO)


def face(s):
    first = len(s.parts)
    head(s, SKIN, eyes="#2a1c12", brow="#241b15", scale=BIG, wide=1.08, jaw=1.18, nose=1.30, ears=0, age=1.0, stubble=.8, gaunt=.45, frown=1.0, weather=.9, white="#c4b098", scar=((.030, .235), (.074, .070), .013), dirt=1.1)
    del s.parts[first + 10], s.parts[first + 5]                                  # brows: the helm's iron ones will do
    # The nose has been broken twice, once each way.
    part, joint, k = s.parts[first], np.array(s.rig["head"]), np.array(HEAD) * BIG
    x, y, z = ((part["pos"] - joint) / k).T
    part["pos"][:, 0] += k[0] * np.exp(-(x / .026) ** 2) * np.clip((z - .126) / .02, 0, 1) * (.013 * np.exp(-((y - .142) / .018) ** 2) - .008 * np.exp(-((y - .098) / .016) ** 2))
    with head_space(s, BIG):
        s.ball((.0535, .160, .1145), (.0150, .0150, .0080), "#a3a8a2", "head", sides=9, rows=6, dirt=0, ao=.5)       # the dead eye
        s.limb([((.057, .146, .118), (.003, .002)), ((.063, .122, .1355), (.005, .003)), ((.071, .088, .126), (.003, .002))], mix(SKIN, "#d9a792", .35), "head", sides=5, dirt=0)
    cull_head(s, first, lambda x, y, z: y > .230 or z < -.02 or y < .030, BIG)


def beard(s, r):
    """Hair by the lock: black gone grey in streaks, matted, hanging to the breastbone on its own swing."""
    p = lambda *q: head_point(s, q, BIG)                                         # noqa: E731
    drop = r.dangle("beard", "head", [p(0, -.010, .120), Vector((0, r["neck"].y - .070, .190)), Vector((0, r["chest"].y + .085, .245))], stiff=.62, drag=.5, limit=(-22, 26))
    swing = chain("head", *drop, soft=.045)
    shade = lambda i, seed: mix(tint(HAIR, .75 + .8 * noise(i, seed)), GREY, .75 if noise(i, seed + 1) > .74 else .10)       # noqa: E731
    first = len(s.parts)
    with head_space(s, BIG):                                                     # dark mats behind the locks
        s.sheet(lambda u, v: (.139 * (1 - .10 * v) * sin(radians(285 - 210 * u)), .215 - (.27 + .03 * sin(23 * u)) * v, -.004 + .158 * (1 - .12 * v) * cos(radians(285 - 210 * u))),
                14, 4, .010, tint(HAIR, .7), "head", crease=70, dent=(.004, .05), grain="y")
        s.sheet(lambda u, v: (.134 * (1.05 - .25 * v * v) * sin(radians(100 - 200 * u)), .070 + .075 * abs(2 * u - 1) ** 2 - (.125 + .06 * (1 - abs(2 * u - 1))) * v, .142 * (1.02 - .22 * v * v) * cos(radians(100 - 200 * u))),
                14, 4, .012, tint(HAIR, .7), "head", crease=70, dent=(.004, .04), grain="y")
    lined(s, first)
    for row, (count, high, reach) in enumerate(((15, -.020, 1.0), (17, .022, .82), (15, .056, .56))):
        for i in range(count):
            j = i + 20 * row
            a = radians(-94 + 188 * (i + .5) / count + 5 * scatter(j, 1))
            front = max(0, cos(a)) ** 1.3
            root = p(.124 * sin(a), high + .085 * (1 - front) ** 1.4, .134 * cos(a) + .012 * front)
            ln = (.075 + .230 * front) * reach * (1 + .32 * scatter(j, 2))
            sway, curl = .018 * scatter(j, 3), .012 * scatter(j, 4)
            lock(s, [root, root + Vector((.018 * sin(a) + curl, -.24 * ln, .026 * front + .008)), root + Vector((.008 * sin(a) - curl + sway * .5, -.62 * ln, .050 * front + .006)),
                     root + Vector((-.10 * root.x * front + sway + curl, -ln, .060 * front + .002))], .0115 + .004 * noise(j, 5), shade(j, 6), swing, out=(sin(a), 0, cos(a)), flat=.6)
    for k in (-1, 1):                                                            # moustache, and hair from under the helm
        for i in range(4):
            q = .010 + .011 * i
            lock(s, [p(q * k, .078, .172 - .3 * q), p((q + .022) * k, .066 - .004 * i, .174 - .5 * q), p((.066 + .009 * i) * k, .030, .150), p((.078 + .010 * i) * k, -.030 - .022 * (i % 3), .134)], .0100, shade(i + 5 * k, 30), "head", flat=.7)
        for i in range(12):
            a = radians(72 + 9.8 * i + 5 * scatter(i, 40 + k)) * k
            ln, w = .170 + .055 * scatter(i, 42 + k), .014 * scatter(i, 44 + k)
            root = p(.142 * sin(a), .200, .160 * cos(a) - .004)
            out = Vector((sin(a), 0, cos(a)))
            lock(s, [root, root + out * .016 + Vector((w, -.30 * ln, 0)), root + out * .014 + Vector((-w, -.66 * ln, 0)), root + out * (.026 + .010 * scatter(i, 46)) + Vector((w, -ln, 0))], .022, shade(i, 50 + k), "head", out=out, flat=.45)
    for x, ln, seed in ((-.052, .20, 3), (.040, .235, 7)):                       # two braids, closed with iron rings
        root = p(x, -.030, .140)
        path = [root + Vector((x * .55 * t + .006 * sin(9 * t + seed), -ln * t, .094 * t ** .7)) for t in (i / 9 for i in range(10))]
        s.limb([(q, .0125 * (1 + .26 * (-1) ** i) - .0006 * i) for i, q in enumerate(path)], mix(HAIR, GREY, .35), swing, sides=6, grain="y")
        lock(s, [path[8], path[9], path[9] + Vector((.004, -.022, 0)), path[9] + Vector((-.006, -.045, -.004))], .013, mix(HAIR, GREY, .5), swing)
        for i in (4, 8):
            s.lathe([(.0135, -.010), (.0160, -.006), (.0160, .006), (.0135, .010)], IRON if i == 4 else TARNISH, swing, center=path[i], rot=(18, 0, -8), sides=8)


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
