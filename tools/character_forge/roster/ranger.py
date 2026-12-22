"""Ranger: a hunter who sleeps outdoors. Rain-worn green hood and torn cloak, scuffed jerkin over linen, uneven arrows, and a yew bow that really bends."""
from math import cos, pi, radians, sin, tanh

from mathutils import Matrix, Vector
import numpy as np

from body import ARM, LEG, along, belt, boot, bracer, hand, head, head_space, neck, pouch
from kit import M, Sculpt, ragged, rough, smoothstep, tint
from rig import BASE, Clip, Humanoid, chain, hurt, idle, keys, run, skirt, solve
from roster._hooded import (Shell, bound_hand, brooch, buckle, cloak, cloth, cowl, creased, cuff_fur, drape, fringe, hood, patch, pelt, place, scar,
                            shoulder_bone, skirts, strap, toward, tuft, wraps)

GREEN, DEEP, OLIVE = M.cloth("#7d9064"), M.cloth("#33422f"), M.cloth("#5c5a3a")
LEATHER, DARK_LEATHER, STRAP = M.leather("#6b4a31"), M.leather("#3e2c1f"), M.leather("#4a3323")
LINEN, WOOL, WRAP, THREAD = M.cloth("#a89a7c"), M.cloth("#4b443a"), M.cloth("#85785f"), "#94866a"
SKIN, WELT, HAIR, PELT = M.skin("#bb8c69"), M.skin("#c9957e"), M.fur("#46331f"), M.fur("#7a6a55")
YEW, SAPWOOD, HORN, STRING = M.wood("#7d4e2c"), M.wood("#c2a273"), M.bone("#8f826a"), M.cloth("#c9bfa4")
IRON, BRASS = M.metal("#5f6163"), M.metal("#80663a")
VANES = [M.fur(c) for c in ("#b5ab98", "#8d7d66", "#a3998a", "#6c5a46")]

# The bow, in fist space: +z is the upper limb, +y is towards the archer.
TIP, HINGE, NOCK = (.150, .680), (.004, .100), .050
ARROW = .74
FIST = Matrix.Rotation(radians(30), 3, "Z")


def in_fist(rig, p):
    """A point of the left fist's own space, as a place in the sculpt."""
    return rig.grip("L") + FIST @ Vector(p)


def limb_bone(rig):
    """The bow stave: stiff at the fist, bending towards the tips."""
    def weights(p):
        z = p[2] - rig.grip("L").z
        return "hand.L", "bow.U" if z > 0 else "bow.D", smoothstep(.05, .24, abs(z))
    return weights


def longbow(s, rig):
    """One split yew stave: dark heartwood belly, pale sapwood back, pins and knots left proud."""
    for name, k in (("U", 1), ("D", -1)):
        rig.add("bow." + name, "hand.L", in_fist(rig, (0, HINGE[0], HINGE[1] * k)))
        rig.add("string." + name, "bow." + name, in_fist(rig, (0, TIP[0], TIP[1] * k)))
    bend = limb_bone(rig)
    with s.held("L"):
        for k in (-1, 1):
            zs = [0, .09, .18, .26, .34, .42, .50, .58, .65, .70]
            stave = [(.0035 * sin(z * 31 + k), .150 * (z / .68) ** 2.1 + .0035 * sin(z * 23 + 2 * k), z * k) for z in zs]
            size = [.0185 * (1 - .62 * (z / .70) ** 1.6) * (1 + .13 * max(0, rough((z * k, 0, 0), .05, 4))) for z in zs]
            s.limb([(p, (r * .92, r * 1.08)) for p, r in zip(stave, size)], YEW, bend, sides=8, front=(0, 1, 0), crease=60, grain="z")
            s.limb([((x, y - r * .52, z), (r * .80, r * .72)) for (x, y, z), r in zip(stave[1:], size[1:])], SAPWOOD, bend, sides=5, front=(0, 1, 0), grain="z")
            tip = Vector((0, .150 * (.69 / .68) ** 2.1, .690 * k))
            s.limb([(tip - Vector((0, .010, .022 * k)), .0100), (tip, .0105), (tip + Vector((0, .012, .026 * k)), .0060), (tip + Vector((0, .004, .046 * k)), .002)],
                   HORN, bend, sides=6)
            for z in (.165, .47) if k > 0 else (.31,):       # sinew bound over old cracks
                y = .150 * (z / .68) ** 2.1
                s.limb([((0, y - .002, (z - .017) * k), .0185 - .010 * z), ((0, y, z * k), .0200 - .010 * z), ((0, y + .002, (z + .017) * k), .0180 - .010 * z)],
                       WRAP, bend, sides=8, front=(0, 1, 0))
            s.limb([((0, TIP[0], TIP[1] * k), .0036), ((0, TIP[0], NOCK), .0036)], STRING, "string.U" if k > 0 else "string.D", sides=5, ao=0, dirt=.3)
        for i in range(7):                                   # leather grip, wound on
            z = -.082 + .0235 * i
            s.limb([((0, 0, z), (.0235, .0265)), ((0, 0, z + .0245), (.0215, .0245))], tint(DARK_LEATHER, .9 + .25 * (i % 2)), "hand.L", sides=9, front=(0, 1, 0), crease=30)


def one_arrow(s, bone, *, length=ARROW, head=True, vane=VANES[0], worn=0.0):
    """Along +z with the nock at the origin; three goose vanes, trimmed by eye."""
    s.limb([((0, 0, 0), .0066), ((0, 0, length * .5), .0074), ((0, 0, length - .07), .0066)], SAPWOOD, bone, sides=6, grain="z", dirt=.6)
    if head:
        s.limb([((0, 0, length - .100), .0095), ((0, 0, length - .062), .0080), ((0, 0, length - .056), (.0215, .0050)), ((0, 0, length), .001)], IRON, bone, sides=4, crease=15)
    s.limb([((0, 0, -.002), .0088), ((0, 0, .018), .0092)], WRAP, bone, sides=6)
    for i, a in enumerate((0, 120, 240)):
        cut = worn * (.5 + .5 * sin(i * 2.4 + worn * 40))
        side = [(.006, .145), (.022, .122 - .02 * cut), (.030, .080), (.018 + .014 * (1 - cut), .072), (.034, .060), (.038 - .012 * cut, .018), (.006, .012)]
        n = len(side)
        with s.at(rot=(0, 0, a + 9)):
            s.solid([(x, y, z) for x in (-.0016, .0016) for y, z in side],
                    [tuple(range(n)), tuple(range(n, 2 * n))] + [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)], tint(vane, 1 - .18 * i), bone, ao=.4, dirt=.6, grain="z")


def quiver(s, rig):
    """Slung across the back, mouth above his right shoulder. The nearest arrow is the one he shoots."""
    h, c = rig["hips"].y, rig["chest"].y
    foot, mouth = Vector((.030, h + .150, -.242)), Vector((-.222, c + .335, -.262))
    way = (mouth - foot).normalized()
    lie = Vector((0, 1, 0)).rotation_difference(way).to_matrix()
    ln = (mouth - foot).length
    with s.at(foot, matrix=lie.to_4x4()):
        s.lathe([(.024, -.014), (.046, -.006), (.053, .04), (.055, ln * .33), (.059, ln * .60), (.064, ln - .09), (.066, ln - .012), (.060, ln), (.052, ln - .02)],
                [DARK_LEATHER, DARK_LEATHER, LEATHER, LEATHER, LEATHER, LEATHER, DARK_LEATHER, M.plain("#14100c")], "chest", sides=16, square=2.3, crease=50,
                dent=(.004, .06), shape=lambda a, t: 1 + .05 * cos(2 * a + 5 * t))
        for y, r in ((.075, .0575), (ln * .56, .0625)):
            s.ring((0, y, 0), r, .004, STRAP, "chest", height=.024, sides=10, tube=4, rot=(3, 0, 4))
        for i in range(9):                                   # the seam down the side that faces out
            y = .05 + i * (ln - .12) / 9
            s.limb([((-.012, y, -.058 - .012 * y), .0032), ((0, y + .012, -.064 - .014 * y), .0040), ((.013, y + .020, -.058 - .012 * y), .0032)],
                   M.cloth(THREAD), "chest", sides=4)
        cuff_fur(s, (0, ln - .012, 0), .067, PELT, "chest", n=8, length=.065, seed=5)
        for i, (x, z, lean, tip, up) in enumerate(((-.032, .014, 6, -3, .175), (.030, .024, -7, 4, .235), (.004, -.036, 2, -6, .205), (.038, -.018, -11, -2, .130), (-.020, -.030, 9, 5, .255))):
            with s.at((x, ln + up, z), rot=(90 + tip, 0, lean)), s.at(rot=(0, 0, 37 * i)):
                one_arrow(s, "chest", length=up + .16, head=False, vane=VANES[i % 4], worn=.35 + .16 * i)
    # The live arrow: its joint sits at the nock.
    nock = foot + way * (ln + .225) + lie @ Vector((-.008, 0, .040))
    rig.add("arrow", "chest", nock)
    with s.at(nock, matrix=Vector((0, 0, 1)).rotation_difference(-way).to_matrix().to_4x4()):
        one_arrow(s, "arrow", worn=.2)
    rig.arrow_way = -way


def beard(s, scale):
    """Three weeks without a razor: short locks along the jaw and chin, a thin moustache, wet hair under the hood."""
    rng = np.random.default_rng(3)
    with head_space(s, scale):
        for y, rx, rz, n, ln in ((.062, .120, .112, 7, .034), (.032, .108, .121, 13, .042), (.004, .094, .121, 13, .046), (-.028, .068, .100, 9, .050)):
            for i in range(n):
                a = radians(-88 + 176 * (i + rng.uniform(.2, .8)) / n)
                if y > .04 and abs(a) < .75:
                    continue
                out, k = Vector((sin(a), 0, cos(a))), rng.uniform(.7, 1.35)
                p = Vector((rx * sin(a), y + .012 * abs(sin(a)), .004 + rz * cos(a) - .012))
                tuft(s, [p, p + out * .017 + Vector((0, -ln * .4 * k, 0)), p + out * .012 + Vector((rng.uniform(-.014, .014), -ln * k, .004))], .0115,
                     tint(HAIR, .8 + .5 * k), "head", dirt=.6)
        for k in (-1, 1):
            for i in range(5):
                x = .005 + .010 * i
                tuft(s, [(x * k, .078 - .001 * i, .132 - .002 * i), ((x + .014) * k, .064 - .003 * i, .143 - .005 * i), ((x + .024) * k, .040 - .006 * i, .134 - .008 * i)], .0090,
                     tint(HAIR, .85 + .10 * i), "head", dirt=.6)
        fringe(s, ((-.104, .160, -.004), (-.085, .100, -.020), (-.060, .075, .012), (-.030, .085, -.018), (.012, .055, .020), (.050, .095, .022),
                   (.082, .070, .010), (.100, .150, .008)), HAIR)


def build():
    rig = Humanoid(leg=1.05, shoulders=1.04, arm=1.03)
    s = Sculpt(rig, dirt=1.15)
    h, c, n = rig["hips"].y, rig["chest"].y, rig["neck"].y
    spine = chain("hips", "spine", "chest", soft=.06)

    # ---- legs: wool breeches, a mended knee, muddy boots bound with straps
    creased(s, LEG, [(.15, .082), (.5, .078), (1.0, .066), (1.25, .070), (1.45, .058)], WOOL, chain("hips", *LEG, soft=.055), rows=12, crumple=.08, turns=4)
    knee = lambda u, v: along(rig, LEG, .86 + .26 * v) + Vector((sin((u - .5) * 2.4) * .075, 0, cos((u - .5) * 2.4) * .078))      # noqa: E731
    with s.side("L"):
        patch(s, knee, (.12, .1, .9, .9), DARK_LEATHER, chain(*LEG, soft=.055), inside=tuple(rig["shin.L"]), lift=.006, thread="#6d5d48")
    boot(s, LEATHER, top=0, width=.052, length=.235, sole="#241a12", toe=.9)
    for side, top, seed in (("L", 1.24, 2), ("R", 1.34, 5)):
        creased(s, LEG, [(top + .02, .074), (1.55, .068), (1.80, .058), (2.02, .056)], LEATHER, chain(*LEG, soft=.04), which=side, rows=9, crumple=.07, turns=3, seed=seed)
        creased(s, LEG, [(top - .06, .080), (top + .02, .084), (top + .13, .079)], DARK_LEATHER, "shin.L", which=side, rows=4, crumple=.10, turns=1, seed=seed,
                lift=lambda a, t, seed=seed: .020 * sin(2 * a + seed) * t)
        with s.side(side):
            for t, r, lean in ((1.62, .068, 8), (1.84, .061, -10)):
                s.ring(along(rig, LEG, t), r, .0045, STRAP, "shin.L", height=.018, sides=8, tube=4, rot=(lean, 0, -lean))

    # ---- torn tunic, scuffed jerkin with its lacing half undone
    skirts(s, OLIVE, top=h + .05, hem=.50, waist=(.150, .130), flare=(.215, .190), lining=tint(OLIVE, .45), torn=.10, seed=2)
    body = Shell([(h - .005, .160, .138, .138), (h + .055, .148, .130, .126), (c - .055, .153, .134, .130), (c + .045, .172, .148, .138), (c + .125, .178, .142, .138),
                  (c + .19, .160, .120, .126), (c + .235, .108, .096, .098)])
    body.build(s, LEATHER)
    for i, (deg, wide, low) in enumerate(((29, 54, .225), (82, 54, .185), (138, 58, .230), (-166, 62, .215), (-112, 56, .195), (-58, 58, .240))):
        def panel(u, v, deg=deg, wide=wide, low=low, i=i):
            a = radians(deg + (u - .5) * (wide + 5 * v))
            r = 1 + .30 * v + .020 * cos((u - .5) * pi) + .012 * sin(7 * u + 5 * v + i)
            return Vector((sin(a) * .160 * r, h + .035 - low * v + .030 * ragged(u, 4, i * 1.7) * smoothstep(.7, 1, v), cos(a) * .141 * r))
        cloth(s, panel, 5, 4, .012, tint(LEATHER, (1.0, .84, 1.08)[i % 3]), skirt(), inside=(0, .8, 0), lining=DARK_LEATHER, fade=(.80, 1.06), dirt=1.3)
        if i == 5:
            patch(s, panel, (.15, .45, .7, .85), M.leather("#73573e"), skirt(), inside=(0, .8, 0), thread="#6d5d48")
    s.limb([(body.at(y, 0, .001), (w, .004)) for y, w in ((c - .06, .004), (c, .010), (c + .06, .017), (c + .13, .024))], LINEN, spine, sides=6)
    for i in range(3):
        y = c - .040 + .050 * i + .004 * sin(i * 2)
        for d in (1, -1):
            w = 7 + 3.0 * i
            s.limb([(body.at(y, -w * d, .002), .0042), (body.at(y + .018, 0, .010), .0046), (body.at(y + .036, w * d, .002), .0042)], STRAP, spine, sides=4)
            s.ball(body.at(y, w * d, .002), (.0065, .0065, .004), IRON, spine, sides=5, rows=3)
    belt(s, STRAP, y=h + .055, size=(.160, .142), height=.046, buckle=None)
    buckle(s, (.004, h + .055, .157), (0, 0, 1), (1, .05, 0), IRON, "hips", size=(.060, .062))
    s.limb([((-.040, h + .050, .164), (.015, .004)), ((-.075, h + .030, .164), (.015, .004)), ((-.088, h - .035, .180), (.014, .004)), ((-.084, h - .110, .196), (.011, .003))],
           STRAP, skirt(), sides=6, square=3)
    pts, out = strap(s, body, [(c + .20, -66), (c + .11, -52), (c + .01, -34), (c - .09, 0), (h + .075, 40), (h + .05, 85), (h + .06, 130)], STRAP, width=.021, thick=.010)
    buckle(s, pts[5], out[5], pts[6] - pts[4], IRON, spine, size=(.032, .046), bar=.0045)
    pouch(s, LEATHER, (-.170, h + .000, .072), size=(.090, .100, .056), rot=(4, -62, 5), flap=DARK_LEATHER, button=IRON, bone=skirt())
    for i in range(2):                                       # a coil of snare cord
        s.ring((-.196 - .008 * i, h - .030, -.052), (.052 + .007 * i, .044), .0068, WRAP, skirt(), rot=(12 * i, 14, 84 + 9 * i), sides=13, tube=4)
    with s.at((.172, h + .035, .082), rot=(16, 26, 13)):     # hunting knife, antler grip
        s.limb([((0, .010, 0), (.022, .012)), ((0, -.060, .002), (.021, .011)), ((0, -.150, .006), (.016, .009)), ((.004, -.190, .010), (.004, .004))], DARK_LEATHER, skirt(),
               sides=8, dent=(.002, .03))
        s.limb([((0, .012, 0), (.025, .015)), ((0, -.010, 0), (.025, .015))], STRAP, skirt(), sides=8)
        s.limb([((0, .012, 0), (.012, .010)), ((-.003, .050, .002), (.015, .012)), ((.002, .095, .006), (.013, .011)), ((.010, .122, .010), (.017, .014)), ((.012, .130, .010), (.010, .008))],
               M.bone("#9a8a6c"), skirt(), sides=8, dent=(.002, .02))

    # ---- arms: linen sleeves; a long bracer on the bow arm, rags on the other
    creased(s, ARM, [(0, .044), (.55, .048), (.90, .060), (1.1, .064), (1.45, .058), (1.95, .040)], LINEN, chain(*ARM, soft=.045), rows=14, crumple=.10, turns=5)
    bracer(s, LEATHER, start=.16, end=.97, radius=.057, trim=DARK_LEATHER, which="L", laces=WRAP, dent=(.004, .05))
    wraps(s, ARM, 1.36, 1.97, .056, .041, WRAP, "forearm.L", which="R", turns=6, tail=.10, seed=2)
    bracer(s, DARK_LEATHER, start=.50, end=.80, radius=.058, which="R", dent=(.003, .04))
    hand(s, DARK_LEATHER, "L", size=.98)
    hand(s, SKIN, "R", size=.98)
    bound_hand(s, SKIN, DARK_LEATHER, which="L", palm=0)
    bound_hand(s, SKIN, WRAP, which="R")

    # ---- the face, in the shade of a hood
    k = .96
    neck(s, SKIN)
    face = len(s.parts)
    head(s, SKIN, scale=k, ears=0, eyes="#3d4a3a", brow="#3a2a1a", age=.8, stubble=1.0, gaunt=.45, frown=1.0, eye_size=.82, nose=1.08)
    scar(s, s.parts[face], [(.074, .232), (.068, .214), (.066, .190)], WELT, scale=k)
    scar(s, s.parts[face], [(.066, .132), (.072, .112), (.066, .090), (.070, .074)], WELT, scale=k)
    beard(s, k)
    rows = [(.338, .186, -.060, .112, .152, -.034), (.374, .120, -.075, .090, .172, -.024), (.388, .020, -.080, .015, .181, -.006),
            (.374, -.080, -.075, -.070, .178, 0), (.328, -.172, -.060, -.140, .156, 0), (.254, -.236, -.035, -.185, .112, 0), (.176, -.272, .010, -.220, .056, 0),
            (.084, -.270, .084, -.270, .004, 0)]
    top = hood(s, rows, GREEN, lining=DEEP, scale=k, peak=.010, seed=2)
    with head_space(s, k):
        patch(s, top, (.60, .30, .76, .52), OLIVE, "head", inside=(0, .14, 0), thread=THREAD, size=.0040)
    cowl(s, tint(GREEN, .86), [(n - .100, .172, .156, .166), (n - .050, .182, .188, .180), (n + .000, .162, .174, .172), (n + .045, .138, .146, .160), (n + .078, .118, .114, .150)], seed=1)

    # ---- shoulder cape, fur scrap, cloak
    over = shoulder_bone(.16, .30, .97)
    cape_top = drape(s, GREEN, [(.110, n + .010), (.138, n - .025), (.164, n - .070), (.182, n - .125), (.192, n - .180)],
                     [(.095, n + .036), (.215, n + .004), (.290, n - .054), (.352, n - .140), (.388, n - .238)],
                     [(.105, n + .040), (.142, n + .000), (.166, n - .065), (.182, n - .150), (.192, n - .245)], lining=DEEP, torn=.085, depth=.075, pinch=.05, seed=8, bone=over,
                     long=lambda a: .045 * max(0, -sin(a)) + .040 * max(0, cos(a - .3)) ** 3)
    pelt(s, cape_top, (.135, .16, .335, .62), PELT, over, length=.34, r=.016, cols=8, rows=4, inside=(0, n - .3, 0))
    fn, hang = cloak(s, tint(GREEN, .90), top=n - .11, hem=.15, pin=c - .08, width=(.185, .335), back=(.170, .285), lining=DEEP, wrap=.13, torn=.24, notches=9, slant=.07, seed=3, limit=(-10, 62))
    patch(s, fn, (.60, .50, .80, .68), OLIVE, hang, inside=(0, 1, 9), thread=THREAD, size=.0042, columns=7)
    brooch(s, (.012, n - .112, .186), (80, 0, 12), BRASS, IRON)
    quiver(s, rig)
    longbow(s, rig)

    # ---- motion
    ready = dict(hips=(.012, -.03, 0), hips_r=(0, -16, 0), chest=(1, 2, 0), head=(-2, 14, 0),
                 arm_L=(.40, -.72, .34), elbow_L=(.8, -.2, -.6), aim_L=(.16, .90, .42), edge_L=(.45, -.35, .82),
                 arm_R=(.30, -.76, .22), elbow_R=(.8, -.1, -.8), aim_R=(.1, .5, .9),
                 foot_L=(.04, 0, .10), foot_R=(.05, 0, -.07), splay_R=30, splay_L=6)
    rig.stance = ready
    trot = dict(hips_r=(0, 0, 0), chest=(0, 0, 0), head=(0, 0, 0), foot_L=(.015, 0, 0), foot_R=(.015, 0, 0), aim_L=(.12, .10, .98), edge_L=(.30, -.95, .10))
    return dict(sculpt=s, height=rig.height + .03, stride=2.9, clips={
        "idle": idle(rig, sway=1.2, look=0, seconds=3.4, extra=watch),
        "walk": run(rig, trot, stride=2.9, bob=.062, lean=10, lift=.31, swing_L=.35, swing_R=1.1, carry_L=(.42, -.78, .06), carry_R=(.26, -.50, .18)),
        "attack": shoot(rig, ready), "hurt": hurt(rig, power=1.25), "dead": collapse(rig, ready),
    })


def watch(t):
    """Quick bird-like glances with long holds, the shoulders following a little late."""
    glance = lambda t: tanh(3.2 * sin(2 * pi * t)) + .25 * sin(4 * pi * t)              # noqa: E731
    return dict(head=(-2 + 2 * cos(4 * pi * t), 14 + 24 * glance(t), 3 * glance(t)), chest=(1 - 1.6 * sin(2 * pi * t), 2 + 5 * glance(t - .05), 0))


# ------------------------------------------------------------------------------ shooting
def bend_bow(p, nock, amount=1.0):
    """Bend both limbs until the string, whose length never changes, just reaches ``nock`` (world)."""
    rig = p.rig
    q = p.world_rot("hand.L")
    to_fist = FIST.inverted()
    target = to_fist @ (q.inverted() @ (Vector(nock) - p.world_pos("hand.L", rig.grip("L") - rig["hand.L"])))
    rest = Vector((0, TIP[0], NOCK))
    target = rest.lerp(target, amount)
    for name, k in (("U", 1), ("D", -1)):
        hinge, tip = Vector((0, HINGE[0], HINGE[1] * k)), Vector((0, TIP[0], TIP[1] * k))
        length = (rest - tip).length
        lo, hi = 0.0, radians(58)
        for _ in range(24):
            mid = (lo + hi) / 2
            at = hinge + Matrix.Rotation(-mid * k, 3, "X") @ (tip - hinge)
            lo, hi = (mid, hi) if (target - at).length > length else (lo, mid)
        turn = Matrix.Rotation(-lo * k, 3, "X")
        at = hinge + turn @ (tip - hinge)
        bow = (FIST @ turn @ to_fist).to_quaternion()
        line = (FIST @ (rest - tip)).rotation_difference(FIST @ (target - at))
        p.local["bow." + name] = bow
        p.local["string." + name] = bow.inverted() @ line


def shoot(rig, ready, seconds=22 / 24, impact=12 / 22):
    """Reach over the shoulder, nock, draw to the cheek, loose. The arrow is home in the quiver again the instant it flies."""
    side_on = dict(hips=(0, -.045, -.02), hips_r=(0, -38, 0), spine=(0, -18, 0), chest=(0, -26, 0), neck=(0, 34, 0), head=(0, 44, 0),
                   foot_L=(.02, 0, .20), foot_R=(.07, 0, -.17), splay_L=4, splay_R=62)
    side_on["skirt.B"], side_on["skirt.L"] = (-16, 0, 0), (0, 0, -18)       # coat tails stay under the cloak while he twists
    aim_L = dict(aim_L=(.02, 1, .02), edge_L=(1, 0, .02), elbow_L=(.2, -.9, -.5))
    reach = dict(side_on, hips_r=(0, -22, 0), spine=(-2, -8, 0), chest=(-4, -10, 0), neck=(0, 14, 0), head=(4, 22, 0),
                 arm_R=(.28, .66, -.42), elbow_R=(1, .7, .3), aim_R=(.2, .3, 1), edge_R=(.1, .9, -.4),
                 arm_L=(.66, -.34, .52), **aim_L)
    nocked = dict(side_on, arm_R=(-.30, .06, .70), elbow_R=(1, .1, .2), aim_R=(0, 1, 0), edge_R=(-1, 0, .1), arm_L=(.88, .06, .30), touch=1.0, **aim_L)
    drawn = dict(side_on, hips=(-.02, -.055, -.05), chest=(-3, -30, 0), arm_L=(.95, .10, .30), arm_R=(.10, .17, .35), elbow_R=(1, .22, -.5),
                 aim_R=(0, 1, 0), edge_R=(-1, 0, .05), touch=0.0, **aim_L)
    loose = dict(drawn, chest=(-5, -34, 0), hips=(-.02, -.05, -.07), arm_R=(.52, .20, -.10), edge_R=(-.7, .2, .6), arm_L=(.97, .06, .22), aim_L=(.30, .95, .05))
    base = keys(seconds, [(0, {}, "stop"), (.17, reach, "stop"), (.31, nocked), (.47, drawn, "stop"), (impact, dict(drawn, arm_R=(.12, .17, .34)), "stop"),
                          (impact + .07, loose, "stop"), (.76, dict(loose, arm_R=(.50, -.05, -.05))), (1, {}, "stop")],
                base={**ready, "touch": 0.0})

    def pose(t):
        q = base.pose(t)
        p = solve(rig, q)
        rest_nock = lambda p: p.world_pos("hand.L", in_fist(rig, (0, TIP[0], NOCK)) - rig["hand.L"])      # noqa: E731
        fist = lambda p: p.world_pos("hand.R", rig.grip("R") - rig["hand.R"])                             # noqa: E731
        if q["touch"] > .01:                # bring the fingers exactly to the string
            wrist = p.world_pos("hand.R") + (rest_nock(p) - fist(p))
            v = p.world_rot("chest").inverted() @ (wrist - p.world_pos("arm.R")) / rig.arm_len
            q["arm_R"] = tuple(a + (b - a) * q["touch"] for a, b in zip(q["arm_R"], (-v.x, v.y, v.z)))
            p = solve(rig, q)
        if .16 <= t <= impact + 1e-6:
            hold = fist(p)
            home = p.world_rot("chest") @ rig.arrow_way
            rest = p.world_pos("hand.L", in_fist(rig, (-.030, -.010, NOCK)) - rig["hand.L"])
            way = home.normalized().lerp(Vector((0, .3, 1)), smoothstep(.16, .25, t)).lerp((rest - hold).normalized(), smoothstep(.22, .30, t)).normalized()
            place(p, "arrow", hold, rig.arrow_way.rotation_difference(way))
            if t >= .30:
                bend_bow(p, hold)
        elif impact < t < impact + .12:    # the string shivers after the shot
            u = (t - impact) / .12
            shiver = p.world_rot("hand.L") @ (FIST @ Vector((0, 1, 0)))
            bend_bow(p, rest_nock(p) + shiver * .035 * (1 - u) * abs(cos(u * 9)))
        return p
    return Clip(seconds, pose, False, impact)


def collapse(rig, ready, seconds=1.05):
    """Spins half round, drops to the knees and pitches forward under the cloak, bow flung ahead."""
    leg_len = rig.leg_len
    hit = dict(hips=(-.02, -.06, -.06), chest=(-14, 14, 6), spine=(-8, 8, 0), head=(-12, 10, 0), arm_L=(.75, -.10, .30), arm_R=(.60, .10, .10))
    knees = dict(root=(0, -.02, .03), root_r=(10, 0, 0), hips=(0, -leg_len * .47, .02), hips_r=(10, 0, 0), spine=(14, 0, 0), chest=(10, 0, 0), head=(16, 0, 0),
                 arm_L=(.72, -.45, .35), arm_R=(.35, -.55, .45), foot_L=(.04, 0, -.18), foot_R=(.04, 0, -.26), toe_L=50, toe_R=55)
    lie = dict(ready, root=(0, .232, -leg_len * .62), root_r=(88, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-1, 0, 0), chest=(-2, 0, 0),
               neck=(-4, 20, 0), head=(-6, 40, 0), elbow_L=(1, -.3, -.2), elbow_R=(1, .4, -.1), free=1.0,
               foot_L=(.08, .02, .07), foot_R=(.10, .12, .06), toe_L=68, toe_R=62, splay_L=24, splay_R=30)
    lie["skirt.F"], lie["skirt.B"] = (20, 0, 0), (-14, 0, 0)
    lie = toward(rig, lie, arm_L=(.72, -.27, .60), aim_L=(-.45, .02, 1), edge_L=(1, 0, .45), arm_R=(.70, -.27, -.45), aim_R=(.8, 0, .5), edge_R=(.6, -.2, -.8))
    return keys(seconds, [(0, {}), (.18, hit), (.42, knees), (.70, lie, "hit"), (.79, {**lie, "root": (0, .25, -leg_len * .62), "root_r": (85, 0, 0)}),
                          (.90, lie, "stop"), (1, lie, "stop")], base={**BASE, **ready})
