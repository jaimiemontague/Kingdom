"""Guard: a watchman at the end of a long night. Dented kettle hat, rusty mail coif, quilted jack under a quartered tabard of faded blue and ochre, spear, round shield, lantern."""
from math import cos, exp, pi, sin

from mathutils import Vector
import numpy as np

from roster._townsfolk import bead, cull, disc, feather, fist, hold, pulse, soften, stitches, tabard, warp
from body import ARM, LEG, along, arm, belt, boot, head, head_point, head_space, leg, neck, robe
from kit import M, Sculpt, mix, ragged, rough, smoothstep, tint
from rig import Clip, Humanoid, chain, hurt, idle, keys, run, skirt

BLUE, OCHRE, JACK = M.cloth("#56677c"), M.cloth("#ab8a4c"), M.cloth("#84745a")
STEEL, IRON, MAIL, BRASS = M.metal("#8d9398"), M.metal("#5d6266"), M.mail("#74797d"), M.metal("#8a6a38")
SKIN, HAIR, THREAD = M.skin("#c79a78"), M.fur("#5e5146"), M.cloth("#8f8468")
LEATHER, DARK_LEATHER, WOOD, BARE_WOOD = M.leather("#5f4129"), M.leather("#35261b"), M.wood("#6f5236"), M.wood("#8f7552")
RUST, SHADE, WRAP = "#69401f", M.plain("#14110e"), M.cloth("#6d6350")
WAIST = .055            # belt above the hip joint


def build():
    rig = r = Humanoid(shoulders=1.04)
    s = Sculpt(rig, dirt=1.15)
    c, h = r["chest"].y, r["hips"].y
    trunk = chain("hips", "spine", "chest", soft=.06)
    channels = lambda n, d=.05: lambda a, t: 1 - d * abs(cos(n * a / 2)) ** 6       # quilting: every other point is a seam  # noqa: E731

    # A quilted jack with mail sleeves over it, rag-stuffed at the wrists.
    neck(s, MAIL, .058)
    leg(s, M.cloth("#4b4033"), radius=.074)
    s.body([(h - .02, .172, (.140, .136)), (h + .08, .164, (.146, .130)), (c, .184, (.156, .138)), (c + .10, .194, (.154, .142)), (c + .19, .172, (.126, .126)), (c + .235, .100, .090)],
           JACK, trunk, sides=28, square=2.3, shape=channels(14))
    cull(s, len(s.parts) - 1, lambda p, n: abs(p[2]) > .080)
    robe(s, JACK, hem=.475, waist=(.168, .144), flare=(.226, .206), folds=17, sides=34, depth=.024, torn=.055, notches=13, dirt=1.4, cap_color=tint(JACK, .3))
    arm(s, MAIL, radius=.060, end=1.18, dirt=1.5)
    with s.arm_space("forearm.L"):
        s.body([(-.02, .050, .052), (-.06, .055, .057), (-.13, .050, .052), (-.205, .042, .044), (-.232, .045, .047)], JACK, "forearm.L", sides=16, shape=channels(8, .09), cap_color=SHADE, dirt=1.3)
    with s.arm_space("forearm.L", "R"):         # a scuffed bracer on the spear arm only
        s.body([(-.075, .061, .063), (-.090, .062, .064), (-.195, .050, .052), (-.208, .052, .054)], [DARK_LEATHER, LEATHER, DARK_LEATHER], "forearm.L", sides=12, crease=30, cap_color=SHADE, dent=(.003, .04))
        s.ring((0, -.140, 0), .057, .004, DARK_LEATHER, "forearm.L", height=.016, sides=10, tube=4, rot=(4, 0, 3))
    with s.side("LR"):
        s.limb([(along(r, ARM, 1.80), .031), (r["hand.L"], .034), (r["hand.L"].lerp(r.grip("L"), .6), .034)], DARK_LEATHER, chain("forearm.L", "hand.L", soft=.03), sides=7)
    fist(s, DARK_LEATHER, size=1.0)

    _tabard(s)
    belt(s, LEATHER, size=(.180, .158), height=.046, thick=.010, buckle=BRASS)
    s.limb([((.035, h + WAIST - .005, .172), (.015, .005)), ((.055, h - .03, .188), (.014, .005)), ((.050, h - .13, .206), (.012, .004))], LEATHER, skirt(), sides=6, square=3)

    # Legs: strips of old blanket wound to the knee over ankle boots; an iron cop on one knee, a leather patch on the other.
    boot(s, LEATHER, top=.15, shaft=.056, width=.056, sole="#1f1610")
    knee = r["shin.L"]
    with s.side("L"):
        bead(s, (knee.x, knee.y + .010, knee.z + .034), (.056, .060, .050), IRON, "shin.L", sides=12, rows=7, dent=(.004, .05), dirt=1.6)
    with s.side("R"):
        s.box((knee.x, knee.y + .012, knee.z + .060), (.070, .088, .016), LEATHER, "shin.L", bevel=.007, rot=(4, 0, 7))
    for which, lean, start in (("L", 1, 1.13), ("R", -1, 1.06)):
        with s.side(which):
            turns = 7
            rows = []
            for i in range(turns):
                t = start + (1.74 - start) * i / turns
                k = .0660 - .019 * max(0, t - 1.35) - .012 * max(0, 1.2 - t)
                rows += [(along(r, LEG, t), k + .001), (along(r, LEG, t + .085 * .9), k + .0065)]
            s.limb(rows, WRAP, "shin.L", sides=11, crease=28, dent=(.003, .04), dirt=1.3, lift=lambda a, t, k=lean: .009 * k * sin(a + 1) + .004 * sin(17 * t + 2 * a))
            at = along(r, LEG, start + .02)
            s.ring((at.x, at.y, at.z), .062, .005, DARK_LEATHER, "shin.L", height=.014, sides=11, tube=4, rot=(4, 0, 6 * lean))

    _horn(s)
    _head(s)
    _lantern(s)
    _spear(s)
    _shield(s)
    return dict(sculpt=s, height=rig.height, stride=2.9, clips=_clips(rig))


def _tabard(s):
    """Quartered blue and ochre, counterchanged at the belt, with a darn on the breast and a leather patch by the hem."""
    r = s.rig
    c, h, waist = r["chest"].y, r["hips"].y, r["hips"].y + WAIST
    #           height     side   front  back
    outline = [(.500, .238, .232, .222), (h - .18, .226, .212, .200), (h - .05, .200, .178, .166), (waist, .180, .158, .143), (h + .13, .186, .164, .146), (c + .02, .200, .172, .153),
               (c + .11, .204, .166, .155), (c + .18, .178, .138, .140), (c + .215, .140, .114, .116), (r["neck"].y - .020, .096, .088, .094)]
    place, bone = tabard(s, outline, [BLUE, OCHRE], lambda u, y: int((u > .5) == (y < waist)), (OCHRE, BLUE, .137), waist=waist)
    for x, y, wide, tall, colour in ((-.090, c - .055, .080, .090, mix(OCHRE, BLUE, .75)), (.088, h - .125, .082, .080, LEATHER)):
        s.sheet(lambda u, v: tuple(place(x + wide * (u - .5 + .06 * sin(v * 5)), y - tall * (v - .5), .015)), 4, 4, .006, colour, bone, dirt=1.3)
        rim = [(-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)]
        stitches(s, [place(x + wide * .56 * a, y + tall * .56 * b, .016) for a, b in rim], THREAD, bone, gap=.032, length=.013, cross=True)


def _head(s):
    r = s.rig
    start = len(s.parts)
    head(s, SKIN, brow=HAIR, eyes="#39412f", age=.95, stubble=1.0, gaunt=.35, frown=1.35, jaw=1.06, nose=1.25, ears=0, weather=1.35, eye_size=.84, white="#b5a68c", scar=((.060, .215), (.082, .115), .010))
    o = r["head"]
    # The nose was broken and set by a friend; one side of the mouth never came back up.
    warp(s, start, lambda x, y, z: (.0085 * exp(-((y - o.y - .098) / .020) ** 2) * exp(-(x / .020) ** 2) * (z > .09) - .0040 * exp(-((y - o.y - .074) / .012) ** 2) * exp(-(x / .020) ** 2) * (z > .09),
                                    -.0045 * exp(-((x + .024) / .014) ** 2 - ((y - o.y - .037) / .012) ** 2), 0))
    cull(s, start, lambda p, n: p[1] > o.y + .195 or p[2] - o.z < .030 or p[1] < o.y - .036)
    soften(s, start, .6)
    with head_space(s):
        # A ragged moustache, grey coming in, and brows like thatch.
        for k in (-1, 1):
            for i in range(7):
                x = .001 + .0075 * i
                fall = .020 + .006 * i + .008 * (i % 3) / 2
                s.limb([((x * k, .080 - .001 * i, .140 - .0010 * i), .0050), (((x + .010) * k, .070 - .002 * i, .1475 - .0016 * i), .0072), (((x + .013 + .002 * i) * k, .078 - fall - .010, .137 - .0032 * i), .0012)],
                       tint(HAIR, (.85, 1.25, 1.05)[i % 3]), "head", sides=5, crease=70, grain="y")
            for i in range(5):
                x = .016 + .0135 * i
                s.limb([((x * k, .180 + .003 * i - .0012 * i * i, .150 - .004 * i), .0048), (((x + .010) * k, .187 + .002 * i - .0018 * i * i, .153 - .007 * i), .0050), (((x + .020) * k, .184 - .0022 * i * i, .147 - .010 * i), .001)],
                       tint(HAIR, (.8, 1.1)[i % 2]), "head", sides=5, crease=70, grain="x")

        # Mail coif over a padded cap, open only from brow to chin.
        def edge(v):
            return .30 * pi * (1 - smoothstep(.62, 1.0, v) * .94)

        def coif(u, v):
            a = edge(v) + (2 * pi - 2 * edge(v)) * u
            low = smoothstep(.55, 1, v)
            return ((.150 - .020 * low) * sin(a), .245 - .305 * v, -.002 + (.148 if cos(a) > 0 else .170 - .030 * low) * cos(a))
        s.sheet(coif, 22, 9, .012, MAIL, "head", crease=60, dirt=1.6)
        cull(s, len(s.parts) - 1, lambda p, n: p[2] < o.z + .02 and p[0] * n[0] + (p[2] - o.z) * n[2] < 0)
        for u in (0, 1):
            s.limb([(tuple(Vector(coif(u, v / 9)) + Vector((0, 0, .002))), (.0060, .0085)) for v in range(10)], M.leather("#4b3626"), "head", sides=5)
        s.body([(-.020, .118, (.112, .140)), (-.060, .140, (.140, .160)), (-.100, .190, (.172, .188)), (-.150, .262, (.215, .232)), (-.185, .292, (.238, .250))], MAIL, chain("chest", "neck", "head", soft=.05),
               sides=26, square=2.3, crease=60, shape=lambda a, t: 1 + .035 * smoothstep(.4, 1, t) * cos(7 * a), lift=lambda a, t: .075 * ragged(a / (2 * pi), 13, 2) * smoothstep(.8, 1, t), cap=(False, True), dirt=1.7)

        # Kettle hat: a riveted bowl whose brim has met a wall, a door and at least one club.
        def bent(a, t):
            return smoothstep(.62, .30, t) * (.012 * cos(2 * a + .5) - .024 * exp(-((a - 5.35) / .30) ** 2) + .016 * exp(-((a - 1.3) / .25) ** 2) - .012 * exp(-((a - 3.6) / .4) ** 2))

        def rusty(p, col):
            x, y, z = p
            a = np.arctan2(x, z)
            run = smoothstep(.0, .55, rough((a * 1.3, y * .5, 2.0), .16) + .25 * smoothstep(.30, .20, y))
            return mix(col, RUST, .75 * run * smoothstep(.36, .24, y))
        with s.at((.004, .000, -.002), rot=(2, 0, 5)):
            bowl = [(.250, .170, .184), (.282, .167, .182), (.290, .161, .176), (.320, .155, .169), (.350, .139, .152), (.378, .110, .122), (.398, .070, .079), (.408, .030, .034), (.410, .004, .004)]
            s.body([(.232, .150, .160), (.216, .205, .215), (.206, .254, .266), (.206, .262, .274), (.213, .263, .275), (.222, .244, .256), (.234, .208, .221), (.245, .179, .193), *bowl],
                   [SHADE, IRON, IRON, IRON, IRON, STEEL, STEEL, IRON, IRON, IRON, STEEL], "head", sides=32, crease=40, cap=(True, False), dent=(.0055, .075), lift=bent, paint=rusty, dirt=1.6)
            strap = [(0, y + .003, k * (z + .004)) for k, rows in ((1, bowl[:-1]), (-1, bowl[-2::-1])) for y, x, z in rows]     # the band that holds its two halves together
            s.limb([(p, (.012, .0045)) for p in strap], IRON, "head", sides=4, front=lambda i: (0, strap[i][1] - .25, strap[i][2]), square=3, crease=40, dirt=1.6)
            for i in range(9):
                a = 2 * pi * (i + .5) / 10
                bead(s, (.168 * sin(a), .266, .183 * cos(a)), .0085, IRON, "head", sides=5, rows=3)
    # One moulted goose feather stuck in the hatband.
    feather(s, [head_point(s, p) for p in ((.150, .275, -.085), (.190, .335, -.170), (.235, .365, -.280))], .020, M.fur("#8d8778"), "head", top=(.75, .65, .1), rows=11, seed=2)


def _horn(s):
    """The alarm horn on its strap, slung across his back."""
    c = s.rig["chest"].y
    strap = [(.105, c + .200, .092), (.045, c + .11, .184), (-.055, c - .02, .180), (-.150, c - .12, .104), (-.172, c - .15, -.03), (-.09, c - .09, -.168),
             (.02, c + .04, -.182), (.070, c + .11, -.178), (.110, c + .17, -.150), (.118, c + .224, -.03), (.105, c + .200, .092)]
    middle = Vector((0, c, 0))
    s.limb([(p, (.018, .005)) for p in strap], LEATHER, chain("hips", "spine", "chest", soft=.06), sides=6, crease=40, cap=(False, False),
           front=lambda i: Vector(strap[i]) - middle)
    bend = [(-.115, c - .165, -.165), (-.070, c - .075, -.215), (.005, c + .010, -.225), (.075, c + .065, -.198), (.105, c + .090, -.165)]
    s.tube(bend, [.044, .036, .027, .018, .010], M.bone("#8f7f62"), "chest", sides=9, per=3, cap_color=SHADE, dent=(.003, .04),
           paint=lambda p, col: mix(col, "#2f2720", .85 * smoothstep(c - .02, c + .08, p[1])))
    for i, k in ((0, .047), (2, .030)):
        a, b = Vector(bend[i]), Vector(bend[i + 1])
        s.limb([(a, k), (a.lerp(b, .20), k * .95)], BRASS, "chest", sides=9, crease=30, cap_color=SHADE)


def _lantern(s):
    """Swings from the belt at his right hip."""
    x, y, z = -.212, s.rig["hips"].y + .035, .085
    lamp = s.rig.dangle("lantern", "hips", [(x, y, z), (x - .02, y - .20, z)], stiff=.35, drag=.4, limit=(-60, 60))[0]
    s.tube([(x, y + .015, z), (x - .022, y - .03, z), (x - .02, y - .055, z)], .005, IRON, lamp, per=2, sides=5)
    with s.at((x - .024, y - .125, z), rot=(0, 0, 3)):
        s.lathe([(.006, .078), (.015, .070), (.042, .044), (.044, .036)], IRON, lamp, sides=8, crease=25, dent=(.003, .03), dirt=1.7)
        s.lathe([(.030, .036), (.033, 0), (.030, -.036)], "#d99a45", lamp, sides=8, crease=25, glow=.85, ao=0, dirt=0)
        s.lathe([(.043, -.036), (.044, -.048), (.034, -.054)], IRON, lamp, sides=8, crease=25, dent=(.002, .03), dirt=1.7)
        for i in range(4):
            a = pi / 4 + i * pi / 2
            s.box((.037 * sin(a), 0, .037 * cos(a)), (.008, .078, .008), IRON, lamp, bevel=0, rot=(0, 0, 3 * (-1) ** i))


def _spear(s):
    with s.held("R"):
        s.tube([(.002, 0, -.93), (-.002, .001, -.62), (.002, -.002, -.30), (0, 0, 0), (-.001, .003, .32), (.003, -.001, .64), (0, 0, .97)], [.0150, .0168, .0166, .0172, .0168, .0164, .0150], WOOD, "hand.L",
               per=2, sides=7, crease=60)
        s.limb([((0, 0, -1.0), .007), ((0, 0, -.96), .019), ((0, 0, -.90), .019)], IRON, "hand.L", sides=7)
        for z, ln in ((-.10, .05), (.12, .035), (.30, .02)):       # grip wrapped in old thong, one turn slipped
            s.limb([((0, 0, z - ln), .0200), ((0, 0, z), .0218), ((0, 0, z + ln), .0200)], DARK_LEATHER, "hand.L", sides=7, dent=(.002, .02))
        s.limb([((0, 0, .88), .020), ((0, 0, .92), .022), ((0, 0, 1.05), .013)], IRON, "hand.L", sides=7)
        # Leaf blade with bites out of both edges and the tip bent.
        wide = [(0, .014), (.03, .034), (.07, .047), (.11, .049), (.15, .043), (.19, .034), (.23, .023), (.265, .012), (.285, .002)]
        verts, faces, n = [], [], 19
        for i in range(n):
            z = .285 * i / (n - 1)
            w = float(np.interp(z, *zip(*wide)))
            bite = [w * (.30 * smoothstep(.15, .45, rough((k * 2.7, z * 11, 1), .33))) for k in (1, 2)]
            lean, t = .014 * smoothstep(.17, .285, z), .0105 * max(.12, w / .049)
            verts += [(lean + t, 0, z), (lean, w - bite[0], z), (lean - t, 0, z), (lean, -w + bite[1], z)]
        for i in range(n - 1):
            faces += [(4 * i + k, 4 * i + (k + 1) % 4, 4 * i + 4 + (k + 1) % 4, 4 * i + 4 + k) for k in range(4)]
        with s.at((0, 0, 1.02)):
            s.solid(verts, [*faces, (0, 1, 2, 3), tuple(range(4 * n - 4, 4 * n))], STEEL, "hand.L", crease=15, edge=.6, dirt=1.3)
        # What is left of the watch's ribbon, knotted under the head.
        s.limb([((0, 0, .845), .0205), ((0, 0, .875), .0205)], BLUE, "hand.L", sides=7, dent=(.003, .02))
        for i, (tone, a, ln) in enumerate(((BLUE, 200, .19), (OCHRE, 330, .14))):
            with s.at((0, 0, .86), rot=(0, 0, a)):
                s.sheet(lambda u, v: ((u - .5) * .034 * (1 + .3 * v), .018 + .030 * sin(v * 2.2) + .004 * sin(v * 9 + i), -(ln - .05 * ragged(u, 3, i)) * v), 3, 5, .003, tone, "hand.L", dirt=1.4)


def _shield(s):
    """Lime planks painted in quarters once, with an iron rim that has sprung loose where a club took a bite."""
    ln = (s.rig["hand.L"] - s.rig["forearm.L"]).length
    blue, ochre = M.wood("#40526a"), M.wood("#8f7340")

    def chipped(p, col):
        x, y, z = p
        far = (x * x + y * y) ** .5
        hole = smoothstep(.20, .42, rough((x, y * .55, 0), .075, 3) + .55 * smoothstep(.16, .225, far) - .12)
        return mix(tint(col, .88 + .2 * rough(p, .05)), BARE_WOOD, .85 * hole)
    with s.arm_space("forearm.L", "L", offset=(.060, -ln * .55, 0)), s.at(rot=(0, 90, 0)):
        disc(s, [.06, .11, .150, .182, .208, .228], .050, lambda a, ring: 1 + (int(a // 90) % 2), [M.wood("#4f3a26"), blue, ochre], "forearm.L", sides=30, crease=40, thick=.020,
             paint=chipped, dent=(.004, .06))
        s.limb([((.231 * sin(a), .231 * cos(a), -.003), (.013, .011)) for a in np.linspace(.95, .53 + 2 * pi, 27)], IRON, "forearm.L", sides=6, front=(0, 0, 1), dent=(.0045, .05), dirt=1.7)
        s.limb([((-.215, .02, .026), (.011, .004)), ((-.11, .012, .050), (.013, .004)), ((0, .004, .062), (.013, .004)), ((.11, -.006, .050), (.013, .004)), ((.215, -.016, .026), (.011, .004))], IRON, "forearm.L", sides=4, crease=40, dirt=1.6)
        s.lathe([(.074, 0), (.073, .010), (.054, .018), (.047, .038), (.026, .054), (.001, .058)], STEEL, "forearm.L", center=(0, 0, .050), rot=(90, 0, 0), sides=16, crease=35, dent=(.004, .04), dirt=1.6)
        for i in range(8):
            a = pi * (i + .5) / 4
            if i != 1:
                bead(s, (.205 * sin(a), .205 * cos(a), .024), .0085, IRON, "forearm.L", sides=5, rows=3)
        for (x0, y0), (x1, y1) in (((-.13, .17), (-.03, .10)), ((.09, -.05), (.17, -.13)), ((-.14, -.09), (-.09, -.17))):       # cuts down to the wood
            deep = lambda x, y: .062 - .050 * (x * x + y * y) / .052        # noqa: E731
            s.limb([((x0, y0, deep(x0, y0)), (.0015, .003)), (((x0 + x1) / 2, (y0 + y1) / 2, deep((x0 + x1) / 2, (y0 + y1) / 2) + .001), (.005, .003)), ((x1, y1, deep(x1, y1)), (.0015, .003))],
                   BARE_WOOD, "forearm.L", sides=4, dirt=.3)
        s.box((0, .02, -.034), (.13, .035, .012), DARK_LEATHER, "forearm.L", bevel=.004)


def _clips(rig):
    post = Vector((-.43, .985, .16))        # where the fist holds the planted spear
    ready = dict(hips=(0, -.012, 0), hips_r=(0, -4, 0), chest=(-3, 3, 0), head=(1, 2, 0), arm_L=(.32, -.70, .26), elbow_L=(1, -.3, -.6),
                 foot_L=(.045, 0, .03), foot_R=(.045, 0, -.02), splay_L=14, splay_R=20)
    planted = lambda q: hold(rig, q, "R", post, aim=(-.03, 1, .02), edge=(-.35, .1, 1), elbow=(.8, -.6, -.6))     # noqa: E731
    level = lambda q, aim, edge=(0, -1, .1): hold(rig, q, "R", aim=aim, edge=edge)     # noqa: E731
    rig.stance = ready = planted(ready)

    # Idle: eyes on the street. He scans left, scans right and settles his grip.
    breath = idle(rig, seconds=4.2, sway=.7, look=0, breath=.9)

    def watch(t):
        q = breath.pose(t)
        left, right = pulse(t, .08, .20, .36, .46), pulse(t, .52, .64, .82, .94)
        look = 34 * left - 38 * right
        q["head"] = (1 - 2 * left, 2 + look, 3 * left - 3 * right)
        q["chest"] = tuple(a + b for a, b in zip(q["chest"], (0, look * .16, 0)))
        q["arm_L"] = tuple(a + b * right for a, b in zip(q["arm_L"], (.05, .10, .12)))
        return planted(q)

    # First blow: the spear drops level, draws back, and the whole man goes in behind it.
    drop = level(dict(hips=(0, -.03, -.03), hips_r=(0, -16, 0), head=(0, 18, 0), arm_R=(.50, -.36, .06), elbow_R=(.6, .1, -1)), (-.05, .75, .66))
    wind = level(dict(hips=(-.02, -.06, -.09), hips_r=(-2, -32, 0), spine=(-2, -10, 0), chest=(-2, -14, 0), head=(2, 50, 0), arm_R=(.40, -.22, -.40),
                      elbow_R=(.6, .2, -1), arm_L=(.22, -.22, .62), elbow_L=(1, -.35, -.3), foot_L=(.05, 0, .14), foot_R=(.06, 0, -.16), splay_R=40), (.03, .06, 1))
    lunge = level(dict(hips=(.02, -.13, .17), hips_r=(8, 16, 0), spine=(8, 10, 0), chest=(6, 14, 0), head=(-14, -34, 0), arm_R=(.10, -.04, .98), elbow_R=(.5, -.3, -1),
                       arm_L=(.62, -.42, -.10), elbow_L=(1, -.2, -.6), foot_L=(.04, 0, .42), foot_R=(.06, 0, -.22), toe_R=30, splay_R=24), (.06, -.02, 1))
    recover = level(dict(hips=(0, -.03, .02), arm_R=(.46, -.40, .20), elbow_R=(.7, -.2, -1), foot_L=(.05, 0, .12), foot_R=(.05, 0, -.05)), (-.05, .8, .6))
    thrust = keys(.76, [(0, {}), (.17, drop), (.37, wind, "stop"), (.52, lunge, "hit"), (.64, dict(lunge, arm_R=(.14, -.08, .88)), "stop"), (.84, recover),
                        (1, {}, "stop")], base=ready, impact=.52)
    # Second blow: he puts his shield and all his weight into it.
    coil = dict(hips=(.02, -.09, -.07), hips_r=(6, 30, 0), spine=(8, 10, 0), chest=(6, 18, 0), head=(-6, -50, 0), arm_L=(.42, -.18, .22), elbow_L=(1, -.1, -.5),
                arm_R=(.46, -.30, .28), foot_L=(.05, 0, .02), foot_R=(.05, 0, -.14))
    coil = hold(rig, coil, "R", aim=(-.05, 1, -.18), edge=(-.5, 0, 1))
    bash = dict(hips=(-.02, -.10, .18), hips_r=(10, -30, 0), spine=(8, -14, 0), chest=(4, -26, 0), head=(-10, 58, 0), arm_L=(-.02, .06, .86), elbow_L=(1, .1, -.2),
                arm_R=(.62, -.34, -.18), foot_L=(.03, 0, .40), foot_R=(.06, 0, -.20), toe_R=30)
    bash = hold(rig, bash, "R", aim=(.24, 1, -.26), edge=(-.8, 0, .4))
    shove = keys(.72, [(0, {}), (.34, coil, "stop"), (.50, bash, "hit"), (.64, dict(bash, arm_L=(0, .04, .80)), "stop"), (1, {}, "stop")], base=ready, impact=.50)

    march = dict(aim_R=(.15, .76, .62), edge_R=(.1, -.62, .78), hips_r=(0, 0, 0), chest=(0, 0, 0), head=(0, 0, 0), foot_L=(.02, 0, 0), foot_R=(.02, 0, 0))
    return {"idle": Clip(4.2, watch), "walk": run(rig, march, stride=2.9, swing_L=.40, swing_R=.30, carry_L=(.36, -.38, .42), carry_R=(.40, -.58, .20), lean=12),
            "attack": thrust, "attack2": shove, "hurt": hurt(rig, power=1.1), "dead": _fall(rig, ready)}


def _fall(rig, ready):
    """He hangs on to the spear, sinks to his knees, then goes over backwards with the shield on his chest."""
    leg = rig.leg_len
    sag = hold(rig, dict(hips=(-.03, -leg * .20, -.02), hips_r=(6, 6, 4), spine=(12, 0, 4), chest=(12, 0, 0), head=(22, 0, 8), arm_L=(.30, -.86, .16), foot_L=(.06, 0, .08),
                         foot_R=(.05, 0, -.10)), "R", (-.50, .90, .28), aim=(.30, 1, .34), edge=(-.35, .1, 1))
    tip = dict(hips=(0, -leg * .34, -.10), hips_r=(-14, 0, 0), spine=(-10, 0, 0), chest=(-10, 6, 0), head=(-16, 0, 0), arm_L=(.45, -.40, .40), arm_R=(.80, -.10, .10),
               aim_R=(.5, .8, .3), foot_L=(.06, 0, .10), foot_R=(.05, 0, -.04))
    lie = dict(root=(0, .165, -leg * .55), root_r=(-87, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-3, 0, 0), chest=(-2, 0, 0), head=(20, 16, 0),
               arm_L=(-.02, -.56, .46), elbow_L=(1, -.2, .1), arm_R=(.84, -.20, -.12), elbow_R=(.3, -.4, -.4), aim_R=(.42, .90, .03), edge_R=(.9, -.4, 0), free=1.0,
               foot_L=(.10, .02, .02), foot_R=(.05, .09, .10), toe_L=20, toe_R=30, splay_L=35, splay_R=28, **{"skirt.F": (4, 0, 0), "skirt.L": (0, 0, -8), "skirt.R": (-14, 0, -6)})
    bounce = {**lie, "root": (0, .19, -leg * .55), "head": (14, 10, 0)}
    return keys(1.15, [(0, {}), (.26, sag, "stop"), (.44, tip), (.70, lie, "hit"), (.79, bounce), (.90, lie, "stop"), (1, lie, "stop")], base=ready)
