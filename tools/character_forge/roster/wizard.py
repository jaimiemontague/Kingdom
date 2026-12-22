"""Wizard: a gaunt old scholar worn thin by the road. Slumped felt hat, long grey beard, faded violet wool in rags, and a root staff grown round a crystal."""
from math import cos, pi, sin

from mathutils import Vector
import numpy as np

from body import LEG, along, arm, belt, boot, head, head_point, head_space, neck, pouch, robe, torso
from kit import M, Sculpt, mix, ragged, rough, smoothstep, spline, tint, turn
from rig import Humanoid, chain, hurt, idle, keys, run, skirt, solve
from roster._mystics import around, drape, fist, hoops, motes, place, reach, refine, settle, shoulder_cloth, swirl

WOOL, MANTLE, FELT = M.cloth("#7b6896"), M.cloth("#77698f"), M.skin("#51465f")          # skin: fine creases and no weave, like old felt
BLEACHED, LINING, LINEN = M.cloth("#9a8fa8"), M.cloth("#2e2737"), M.cloth("#6f6353")
LEATHER, OLD_LEATHER, ROPE = M.leather("#4b3323"), M.leather("#6a4c33"), M.cloth("#85735a")
SKIN, INK, GREY = M.skin("#c8a489"), M.skin("#23202e"), M.fur("#b4aea2")
ROOT, BONE, PAGE, IRON = M.wood("#5d4937"), M.bone("#b5a88c"), M.bone("#a8987a"), M.metal("#5b5a58")
PALE, GLIMMER, DEEP = M.plain("#c9b8ea"), M.plain("#8f79bf"), M.plain("#54427f")
SKIRT = dict(top=.90, hem=.17, waist=.134, flare=.230, margin=.022)          # the coat, for the cloth to clear the legs


def build():
    rig = Humanoid(shoulders=.95, arm=1.04)
    rig.stance = dict(
        hips=(0, -.03, -.01), hips_r=(3, -8, 0), spine=(8, -2, 0), chest=(9, -4, 0), neck=(9, 0, 0), head=(-19, 10, 0),
        arm_R=(.52, -.50, .52), elbow_R=(.9, -.4, -.7), aim_R=(.10, 1, .16), edge_R=(-.2, -.2, 1),
        arm_L=(.34, -.34, .62), elbow_L=(.9, -.7, -.3), aim_L=(-.55, .25, .75), edge_L=(.15, .55, .85),
        foot_L=(.03, 0, .07), foot_R=(.04, 0, -.06), splay_R=22)
    s = Sculpt(rig)
    r = rig

    with s.side("LR"):
        s.limb([(along(r, LEG, t), .046) for t in (1.0, 1.4, 1.8)], M.cloth("#3a332d"), "shin.L", sides=8)
    boot(s, LEATHER, top=.25, shaft=.053, width=.052, length=.25)
    torso(s, WOOL, chest=.160, waist=.140, depth=.120, neck=.050)
    neck(s, SKIN, .046)
    arm(s, LINEN, radius=.040, wrist=.031, start=1.18)

    _head(s, r)
    _hat(s, r)
    _robes(s, r)
    _belongings(s, r)
    _hands(s)

    # The staff reaches exactly from the fist to the ground in the ready pose.
    grip = fist(solve(rig, {}))
    lean = Vector((-.10, 1, .16)).normalized()
    _staff(s, r, below=grip.y / lean.y)
    return dict(sculpt=s, height=rig.height, stride=2.9, clips=_clips(rig, grip, lean))


# ------------------------------------------------------------------------ pieces
def lock(s, path, width, color, bone, *, out=(0, 0, 1), flat=1.5, per=2, dirt=.6):
    """One lock of hair: thin at the root, thickest a third of the way down, nothing at the tip. ``out``: away from the skin."""
    n = len(path) - 1
    rows = spline([(*p, width * (.35 if i == 0 else .05 if i == n else 1 - .5 * (i / n) ** 2)) for i, p in enumerate(path)], per)
    s.limb([(q[:3], (max(.001, q[3] * flat), max(.001, q[3] * .8))) for q in rows], color, bone, front=out, sides=4, grain="y", dirt=dirt, crease=100)


def rope(s, points, radius, bone, *, twist=9, per=2, front=(.3, .2, 1)):
    s.tube(points, radius, ROPE, bone, per=per, sides=5, shape=lambda a, t: 1 + .25 * cos(2 * a - 2 * pi * twist * t), front=front)


def patch(s, fn, at, size, color, bone, seed=0):
    """A square of other cloth sewn on a surface fn(u, v) with big uneven stitches."""
    def on(a, b, lift):
        u, v = at[0] + size[0] * a, at[1] + size[1] * b
        p, du, dv = Vector(fn(u, v)), Vector(fn(u + .004, v)), Vector(fn(u, v + .004))
        n = (du - p).cross(dv - p).normalized()
        return p + n * (lift if n.x * p.x + n.z * p.z > 0 else -lift)
    s.sheet(lambda i, j: on((2 * i - 1) * (1 + .13 * sin(5 * j + seed)), (2 * j - 1) * (1 + .13 * sin(4 * i + 2 * seed)), .010), 4, 3, .006, color, bone)
    for i in range(8):
        t = (-.45, .50)[i // 4] + .12 * sin(i * 2.7 + seed)
        a, b = ((t, 1), (1, t), (t, -1), (-1, t))[i % 4]
        near, far = .74, 1.20 + .1 * sin(i * 1.9)
        ends = [(a, b * k) if i % 2 == 0 else (a * k, b) for k in (near, far)]
        s.limb([(on(*ends[0], .015), .0026), (on(*ends[1], .010), .0022)], ROPE, bone, sides=4)


def folds(a, seed=0.0):
    """Uneven folds round a hanging cloth, about -1 to 1."""
    return .45 * cos(7 * a + .4 + seed) + .32 * cos(11 * a + 2 + 2 * seed) + .30 * cos(4 * a + 1 + 3 * seed)


# -------------------------------------------------------------------------- head
def _head(s, r):
    head(s, SKIN, age=1, gaunt=1, stubble=.30, frown=.85, weather=.7, brow="#8a847a", eyes="#5c6670", nose=1.18, ears=1.15, jaw=.90, wide=.95, lips="#7c5347",
         scar=((.028, .222), (.066, .112), .010))
    falls, juts = (.03, .12, .30, .52), (.106, .172, .222, .228)            # how the beard hangs: down, and forward
    beard = r.dangle("beard", "head", [head_point(s, (0, -y, z)) for y, z in zip(falls, juts)], stiff=.6, drag=.5, limit=(-30, 7))
    grows = chain("head", *beard, soft=.04)

    def loose(p):       # long hair lies on the shoulders and follows them a little
        return "head", "chest", .65 * smoothstep(r["neck"].y + .06, r["neck"].y - .14, p[1])
    with head_space(s):
        # Beard: broad locks from ear to ear underneath, thin stray ones over them, longest at the chin.
        for layer, (count, wide, span, ln0) in enumerate(((11, .022, 1.0, .17), (8, .022, .80, .24), (12, .012, .95, .20))):
            for i in range(count):
                w = sin(i * 12.9 + layer * 4.7), sin(i * 7.3 + layer * 2.1), sin(i * 4.1 + layer * 9.2)
                a = span * 1.62 * (2 * (i + .5) / count - 1) + .08 * w[0]
                q, c = sin(a), max(0, cos(a))
                y0, z0 = (-.020, -.036, -.016)[layer] + .120 * abs(a / 1.62) ** 1.8, (.106, .098, .112)[layer] * cos(a) + .004
                ln = ln0 + .26 * c ** 1.4 + .06 * w[1]
                path = [(.100 * q, y0 + .010, z0 - .010 * c)]
                for t in (.22, .58, 1):
                    y = y0 - ln * t
                    half = float(np.interp(-y, (0, .10, .25, .40, .56), (.118, .104, .080, .052, .020)))
                    front = float(np.interp(-y, falls, juts)) - (.012, .030, 0)[layer]
                    path.append((q * half + .016 * t * sin(5 * t + 3 * w[0]), y, front - .105 * q * q * (1 - .4 * t) + .010 * w[2] * t))
                lock(s, path, wide * (1 + .22 * w[2]), tint(GREY, (.80, .70, 1.0)[layer] + .16 * w[1]), grows, out=(q, .2, c + .2))
        for k in (-1, 1):
            # Moustache, yellowed under the nose.
            for i in range(4):
                w = sin(i * 5.1 + k)
                lock(s, [((.006 + .008 * i) * k, .078 - .002 * i, .144 - .001 * i), ((.034 + .008 * i) * k, .062 + .003 * w, .147 - .003 * i), ((.056 + .007 * i) * k, .006 - .008 * i, .130 - .005 * i),
                         ((.050 + .012 * i) * k, -.085 - .040 * i + .02 * w, .146 - .004 * i)], .0095, mix(tint(GREY, 1.0 + .12 * w), "#8a6a3e", .22), grows, out=(.4 * k, 0, 1))
            # Brows like old thatch.
            for i in range(6):
                x, w = .012 + .012 * i, sin(i * 2.2 + k)
                at = lambda x, y, up: (x * k, y, .147 + up - 5.5 * x * x)                      # noqa: E731
                lock(s, [at(x, .181 + .0016 * i, -.004), at(x + .012, .190 + .001 * i, .010), at(x + .028, .185 + .006 * w - .002 * i, .008)],
                     .0060, tint(GREY, .84 + .10 * w), "head", dirt=.3, flat=1.0)
        # What hair is left hangs from a fringe round the back, ear to ear.
        for i in range(18):
            w = sin(i * 12.9), sin(i * 7.7), sin(i * 3.3)
            a = 1.28 + (2 * pi - 2.56) * (i + .5) / 18 + .06 * w[0]
            row, c, d = i % 2, cos(a), sin(a)
            far = -.22 - .06 * w[2] - .04 * (row == 0) - .06 * max(0, c + .3)
            path = [(.122 * d, .130 + .060 * row + .012 * w[1], .142 * c - .006), ((.148 + .008 * row) * d, .070 + .045 * row, .166 * c - .004), ((.158 + .014 * w[1]) * d, -.05, .178 * c + .012),
                    ((.172 + .02 * w[0]) * d, far, .180 * c + .04 * abs(d) + .015)]
            lock(s, path, .019 + .005 * w[1], tint(GREY, .80 + .15 * w[2] + .05 * row), loose, out=(d, 0, c))


def _hat(s, r):
    with head_space(s):          # a greasy linen coif, seen only when the hat comes off
        s.body([(.232, .137, (.133, .162)), (.270, .134, (.126, .156)), (.312, .106, (.096, .125)), (.352, .030, .036)], LINEN, "head",
               sides=14, crease=70, dent=(.004, .05), shape=lambda a, t: 1 + .02 * (1 - t) * cos(5 * a))
    r.add("hat", "head", head_point(s, (0, .222, -.016)))
    tilt = turn(-6, 0, 4)
    with s.at(r["hat"], matrix=tilt.to_4x4()):
        def worn(p, c, sun):
            """Bleached where the sun gets at it, patched with road dust."""
            return mix(mix(c, BLEACHED, sun * smoothstep(-.6, .7, rough(p, .09, 2))), "#5a4a3c", .60 * smoothstep(-.2, .6, rough(p, .07, 8)))

        # Brim: battered up off the brow so he can see, sagging everywhere else, chewed along the edge.
        def brim(v, dy):
            def at(a):
                front = max(0, cos(a - .22)) ** 1.4
                far = (.210 - .095 * front + .010 * sin(3 * a + 1)) * v - .050 * smoothstep(.6, 1, v) * ragged(a / (2 * pi), 14, 4.0)
                y = v ** 1.3 * (.078 * front - .070 * (1 - front) * (.75 + .35 * sin(2 * a + .9))) + v * v * (.012 * sin(5 * a + .5) + .010 * sin(8 * a)) + dy
                return (.108 + far) * sin(a), y, (.127 + far) * cos(a)
            return around(40, at)
        # It thins to a single edge: with a blunt one the kit can take it for inside out.
        rows = [brim(v, .005) for v in (0, .25, .50, .74, .95)] + [brim(1, 0)] + [brim(v, -.005) for v in (.95, .50, 0)]
        hoops(s, rows + rows[:1], [FELT] * 5 + [tint(FELT, .7)] * 4, "hat", crease=48, dirt=2,
              paint=lambda p, c: worn(p, c, .55 * smoothstep(.12, .26, (p[0] ** 2 + p[2] ** 2) ** .5)))

        # Crown: tall once, now buckled halfway up, with the point broken over and hanging behind.
        path = [(0, -.006, 0), (0, .055, .003), (-.004, .110, .008), (-.010, .155, .004), (-.004, .185, -.012), (.010, .228, -.028), (.026, .276, -.062), (.044, .296, -.122),
                (.064, .268, -.178), (.080, .208, -.204), (.092, .140, -.210)]
        wide = [.110, .109, .097, .087, .068, .069, .058, .045, .032, .019, .004]
        bend = r.dangle("hat_tip", "hat", [r["hat"] + tilt @ Vector(path[i]) for i in (4, 6, 8, 10)], stiff=.72, drag=.35, limit=(-16, 34))
        crown = [(p[:3], max(.004, p[3])) for p in spline([(*p, w) for p, w in zip(path, wide)], 2)]
        creases = (2.1, .09, 1.0), (4.0, .14, 3.2), (5.6, .13, 4.4), (6.6, .16, .6), (7.7, .15, 2.4)          # how far up, how deep, which side

        def crushed(a, t):
            i = t * 10
            dents = sum(d * pow(2.718, -((i - at - .5 * sin(a + b)) / .38) ** 2) for at, d, b in creases)
            return 1 - dents + smoothstep(.10, .25, t) * (.06 * sin(2 * a + 4 * t) + .05 * rough((sin(a), i * .7, cos(a)), .8, 6))
        s.limb([(p, (w * .97, w * 1.16)) for p, w in crown], FELT, chain("hat", *bend, soft=.05), sides=20, crease=60, dirt=2, shape=crushed,
               paint=lambda p, c: worn(p, tint(c, 1 - .35 * smoothstep(.085, .03, p[1])), .42 * smoothstep(.12, .30, p[1])))
        patch(s, lambda a, y: ((.108 - .15 * y) * sin(a) - .004, y, (.119 - .16 * y) * cos(a) + .004), (.85, .100), (.24, .030), M.cloth("#6b5a4a"), "hat", 1)

        # Sweat-stained band with whatever got stuck in it.
        s.ring((0, .024, .002), (.107, .127), .009, OLD_LEATHER, "hat", height=.030, sides=24, tube=4, dent=(.002, .05),
               paint=lambda p, c: mix(tint(c, .55), PAGE, .40 * smoothstep(.3, .75, rough(p, .05, 9))))
        s.limb([((-.060, .010, .100), .003), ((-.105, .050, .070), .0045), ((-.128, .076, .050), .006)], BONE, "hat", sides=5)
        for k, (ln, out) in enumerate(((.17, -.02), (.12, .03))):
            s.limb([((-.100, .012, .022 - .03 * k), (.002, .004)), ((-.124, .012 + ln * .45, .010 - .04 * k), (.003, .015)), ((-.140 + out, .012 + ln * .85, -.018 - .05 * k), (.003, .013)),
                    ((-.142 + out, .012 + ln, -.034 - .05 * k), .001)], M.fur("#2c2a30"), "hat", sides=5, grain="y")


# ------------------------------------------------------------------------ clothes
def _robes(s, r):
    h, c, n = r["hips"].y, r["chest"].y, r["neck"].y
    robe(s, LINEN, hem=.10, waist=(.142, .122), flare=(.212, .202), folds=8, depth=.05, torn=.07, notches=13, sides=24, cap_color=LINING, dirt=1.3)

    def coat(u, v):
        gap = .16 + .34 * v
        a = gap + .05 + (2 * pi - 2 * gap) * u
        k, f = v ** .85, 1 + .105 * smoothstep(.08, .7, v) * folds(a)
        y = h + .070 + (.150 - h - .070) * v + (.17 * ragged(u, 11, 2.0) + .012 * sin(3 * a)) * smoothstep(.72, 1, v)
        return (.156 + .086 * k) * f * sin(a), y, (.130 + .096 * k) * f * cos(a) + .012 * v * max(0, cos(a)) ** 4
    s.sheet(coat, 42, 8, .012, [WOOL, tint(WOOL, .72)], skirt(), colors=lambda u, v: int(min(u, 1 - u) < .02), dirt=1.3, ao=.85, fade=(.86, 1.05),
            paint=lambda p, c: mix(c, BLEACHED, .22 * smoothstep(0, .9, rough(p, .16, 3))))
    patch(s, coat, (.80, .52), (.030, .085), M.cloth("#5d5145"), skirt(), 2)
    patch(s, coat, (.12, .60), (.022, .070), M.cloth("#7b6a72"), skirt(), 3)
    for k, z in ((-1, .008), (1, .016)):                           # it wraps over at the chest
        s.limb([((-.075 * k, c + .17, .100 + z), (.020, .006)), ((-.030 * k, c + .06, .124 + z), (.024, .006)), ((.040 * k, c - .07, .126 + z), (.024, .006)), ((.085 * k, c - .19, .112 + z), (.020, .006))],
               tint(WOOL, .78), chain("spine", "chest", soft=.06), sides=6, square=3)

    s.limb([((-.120, c + .16, .095), (.019, .005)), ((-.050, c + .04, .134), (.019, .005)), ((.040, c - .09, .138), (.019, .005)), ((.125, c - .20, .098), (.019, .005)), ((.150, c - .22, .0), (.019, .005)),
            ((.105, c - .16, -.105), (.019, .005)), ((.0, c - .02, -.128), (.019, .005)), ((-.110, c + .14, -.108), (.019, .005))], OLD_LEATHER, chain("hips", "spine", "chest", soft=.06), sides=4, square=3,
           front=lambda i: ((0, 0, 1), (0, 0, 1), (0, 0, 1), (.7, 0, .7), (1, 0, 0), (.6, 0, -.8), (0, 0, -1), (0, 0, -1))[i])

    # Sleeves: rumpled down to the elbow, then a wide torn mouth whose lower edge swings.
    up, ln = (r["forearm.L"] - r["arm.L"]).length, (r["hand.L"] - r["forearm.L"]).length
    for side in (".L", ".R"):
        r.dangle("sleeve" + side, "forearm" + side, [r["forearm" + side].lerp(r["hand" + side], u) + Vector((0, 0, z)) for u, z in ((.25, -.03), (1.2, -.17))], stiff=.35, drag=.5, limit=(-25, 48))
    bend = chain("arm.L", "forearm.L", soft=.045)

    def hang(p):
        d = Vector(p) - r["forearm.L"]
        t = d.dot(r.arm_dir) / ln
        return bend(p) if t < .20 else ("forearm.L", "sleeve.L", smoothstep(.20, 1.0, t) * smoothstep(-.03, .10, -d.z))
    for seed, which in ((1.0, "L"), (6.0, "R")):
        def sleeve(a, t, shrink=0.0):
            """t from -1 (shoulder) through 0 (elbow) to 1 (the mouth)."""
            b, g = (1 - cos(a)) / 2, max(0, t) ** 1.6
            f = 1 + .08 * g * folds(a, seed) + .07 * (1 - g) * sin(9 * t + 2 * cos(a + seed)) * smoothstep(-1, -.7, t)
            rx, rz = ((k + w * g) * f - shrink for k, w in ((.058, .036), (.058, .008 + .098 * b)))
            y = -t * up if t < 0 else -ln * .94 * t - .075 * g * b + .060 * ragged(a / (2 * pi), 9, seed) * smoothstep(.75, 1, t)
            return rx * sin(a), y, rz * cos(a)
        rows = [(t, 0) for t in (-1.05, -.78, -.55, -.35, -.17, .02, .20, .38, .62, .82, 1)] + [(.99, .008), (.70, .010), (.35, .012)]
        with s.arm_space("forearm.L", which):
            hoops(s, [around(18, lambda a: sleeve(a, t, i)) for t, i in rows], [WOOL] * 9 + [tint(WOOL, .85)] + [LINING] * 4, hang, cap=(True, True), dirt=1.2)
    with s.arm_space("forearm.L"):                              # rag wraps round the wrists
        s.body([(-ln * (.62 + .055 * i), .033 + .005 * (i % 2), .033 + .005 * (i % 2)) for i in range(7)], [tint(LINEN, 1.25), tint(LINEN, 1.0)] * 3, "forearm.L", sides=9, crease=30)

    # Mantle over the shoulders, bleached by the sun, eaten along the hem.
    def mantle(a, t, shrink=0.0):
        rx, front, back, fall = (float(np.interp(t, (0, .14, .28, .42, .56, .70, .85, 1), q)) for q in (
            (.078, .128, .186, .232, .254, .262, .266, .266), (.068, .080, .096, .114, .130, .144, .152, .158), (.076, .098, .122, .142, .154, .162, .168, .172), (0, .03, .07, .15, .29, .48, .73, 1)))
        rz = back + (front - back) * smoothstep(-.3, .7, cos(a))
        f = 1 + .055 * smoothstep(.3, 1, t) * folds(a, 2.0)
        low = n - .215 - .035 * cos(a - .5) - .055 * max(0, -cos(a)) ** 3
        y = n + .030 + (low - n - .030) * fall + .080 * ragged(a / (2 * pi), 14, 8.0) * smoothstep(.80, 1, t)
        return (rx * f - shrink) * sin(a), y, (rz * f - shrink) * cos(a) + .004
    rides = shoulder_cloth(.12, .25, .75)
    hoops(s, [around(37, lambda a: mantle(a, t, i)) for t, i in ((0, 0), (.14, 0), (.28, 0), (.42, 0), (.56, 0), (.70, 0), (.86, 0), (1, 0), (.99, .010), (.66, .012))],
          [MANTLE] * 7 + [LINING] * 2, rides, cap=(True, True), dent=(.006, .07),
          paint=lambda p, c: mix(c, BLEACHED, .75 * smoothstep(n - .17, n - .03, p[1]) * smoothstep(-.9, .5, rough(p, .08, 4))))
    patch(s, mantle, (4.45, .66), (.20, .13), M.cloth("#584a63"), rides, 4)

    # Its hood lies thrown back: a crumpled roll at the neck and an empty bag behind.
    def hood(a, v):
        b = (1 - cos(a)) / 2
        o, y = (float(np.interp(v, (0, .16, .36, .58, .80, 1), q)) for q in ((0, .02, .45, 1.0, 1.22, .75), (-.9, .75, 1.35, .75, -.6, -1.4)))
        bump = 1 + .30 * rough((sin(a) * 2, v * 1.2, cos(a) * 2), .6, 3)
        rad = .074 + .012 * b + (.020 + .046 * b) * o * bump
        return rad * 1.10 * sin(a), n + .030 + .018 * b + (.018 + .020 * b) * y * bump - .150 * b ** 4 * smoothstep(.5, 1, v), rad * cos(a) + .004
    hoops(s, [around(28, lambda a: hood(a, v)) for v in (0, .12, .26, .42, .60, .80, 1, 0)], [LINING, LINING, tint(MANTLE, .8)] + [MANTLE] * 3, "chest", crease=60,
          paint=lambda p, c: mix(c, BLEACHED, .40 * smoothstep(n - .03, n + .07, p[1])))


def _belongings(s, r):
    h = r["hips"].y
    hang = skirt()
    belt(s, LEATHER, size=(.166, .141), height=.050, buckle=None)
    with s.at((.030, h + .055, .160), rot=(0, 10, 4)):
        s.box((0, 0, 0), (.050, .056, .012), IRON, "hips", bevel=.005)
        s.box((0, 0, .006), (.028, .032, .010), tint(LEATHER, .5), "hips", bevel=.002)
    s.limb([((.060, h + .05, .165), (.015, .005)), ((.085, h - .02, .166), (.014, .005)), ((.088, h - .12, .180), (.012, .004)), ((.080, h - .15, .184), (.003, .003))], LEATHER, hang, sides=6, square=3)
    rope(s, [(.177 * sin(a), h + .022 - .016 * sin(a + .5) + .006 * sin(3 * a), .160 * cos(a)) for a in (2 * pi * i / 13 for i in range(14))], .0115, "hips", twist=22, front=(0, 1, 0))
    s.ball((-.045, h + .014, .162), (.022, .018, .014), ROPE, "hips", sides=7, rows=5, dent=(.004, .02))
    for x, ln, z in ((-.067, .30, .204), (-.022, .22, .207)):           # its two frayed ends
        rope(s, [(-.045, h + .01, .166), ((x - .045) / 2, h - ln * .5, .188), (x, h - ln, z)], .0075, hang)
        for i in range(4):
            s.limb([((x, h - ln + .006, z), .005), ((x + .012 * sin(2.4 * i), h - ln - .045 - .01 * (i % 2), z + .010 * cos(2.4 * i)), .001)], ROPE, hang, sides=4)

    # A chained book on the left hip: boards warped, pages swollen, corners shod with iron.
    with s.at((.184, h - .100, .085), rot=(-8, 64, -9)):
        s.box((.004, 0, 0), (.112, .146, .038), PAGE, hang, bevel=.004, dirt=1.4)
        for z in (-1, 1):
            s.box((0, 0, .024 * z), (.128, .164, .010), M.leather("#4a2c2a"), hang, bevel=.004, dent=(.004, .06))
        s.limb([((-.062, -.082, 0), (.030, .010)), ((-.064, 0, 0), (.032, .012)), ((-.062, .082, 0), (.030, .010))], M.leather("#3b2422"), hang, sides=8, front=(1, 0, 0))
        for x, y in ((-1, 1), (1, 1), (1, -1)):
            s.box((.050 * x, .068 * y, .029), (.030, .030, .007), IRON, hang, bevel=.003, rot=(0, 0, 6 * x))
        s.box((.020, 0, .031), (.100, .020, .006), LEATHER, hang, bevel=.002)
        s.lathe([(.001, -.006), (.016, -.004), (.014, .004), (.001, .008)], IRON, hang, center=(-.004, .004, .034), rot=(90, 0, 0), sides=7)
        for i in range(5):
            s.ring((-.030 + .010 * sin(i * 1.3), .096 + .023 * i, .006), (.0095, .0145), .0034, IRON, hang, rot=(90, 0, 0) if i % 2 else (90, 0, 90), sides=6, tube=3)

    def scroll_case(at, rot, ln, open_top=False, thick=.027):
        with s.at(at, rot):
            s.lathe([(thick, -ln / 2), (thick * 1.04, -ln / 4), (thick * .97, 0), (thick * 1.03, ln / 4), (thick, ln / 2)], OLD_LEATHER, hang, sides=9, dent=(.003, .05), dirt=1.2)
            for k in (-1,) if open_top else (-1, 1):
                s.lathe([(thick * 1.12, ln / 2 - .020), (thick * 1.16, ln / 2 + .006), (thick * .8, ln / 2 + .018), (.004, ln / 2 + .022)], LEATHER, hang, rot=(0, 0, 0) if k > 0 else (180, 0, 0), sides=10)
            for y in (-ln * .22, ln * .24):
                s.ring((0, y, 0), thick * 1.06, .004, LEATHER, hang, height=.014, sides=9, tube=3)
            for i in range(3 if open_top else 0):               # parchments stick out of it
                s.lathe([(.011, 0), (.0115, ln * .30 + .022 * i), (.004, ln * .30 + .020 * i)], tint(PAGE, 1.15 - .1 * i), hang, center=(.011 * sin(2.1 * i), ln * .36, .011 * cos(2.1 * i)),
                        rot=(4 * i - 4, 0, 6 - 5 * i), sides=6, dirt=1.3)
    scroll_case((.150, h - .070, -.135), (-16, 0, -14), .24, open_top=True)
    scroll_case((-.030, h - .010, -.196), (0, 0, 80), .26)

    # Right side: a stuffed satchel, vials in loops, bones and dried herbs on cords.
    pouch(s, OLD_LEATHER, (-.180, h - .050, .030), size=(.105, .115, .060), rot=(0, -80, 6), flap=LEATHER, button=IRON)
    pouch(s, LEATHER, (.125, h + .005, .135), size=(.056, .064, .042), rot=(0, 40, 0), button=IRON)
    for i, (glass, x, z) in enumerate((("#4e5a48", -.090, .146), ("#6a5232", -.116, .132), ("#574a68", -.138, .115))):
        with s.at((x, h - .012 - .006 * (i % 2), z), rot=(-5, -40, 5 * i - 4)):
            s.lathe([(.004, -.048), (.0115, -.045), (.0120, -.010), (.0115, .014), (.006, .024), (.0068, .034)], M.plain(glass), hang, sides=7, dirt=1.6)
            s.lathe([(.0058, .030), (.0070, .046), (.004, .048)], M.wood("#7d6243"), hang, sides=6)
            s.ring((0, -.006, 0), .0125, .0035, LEATHER, hang, height=.012, sides=7, tube=3)
    for i, (x, z, ln) in enumerate(((-.128, .150, .15), (-.158, .118, .10), (-.176, -.050, .17), (.060, .172, .20))):
        s.limb([((x, h + .03, z), .0028), ((x * 1.10, h - ln, z * 1.13), .0028)], ROPE, hang, sides=4)
        with s.at((x * 1.10, h - ln, z * 1.13), rot=(-6, float(np.degrees(np.arctan2(x, z))), 8 * sin(i * 2))):
            if i == 0:       # a crow's skull
                s.ball((0, -.018, 0), (.018, .017, .019), BONE, hang, sides=8, rows=6)
                s.limb([((0, -.024, .010), (.010, .008)), ((0, -.040, .030), (.006, .005)), ((0, -.062, .038), .001)], tint(BONE, .7), hang, sides=6)
                for k in (-1, 1):
                    s.ball((.012 * k, -.016, .011), .0065, M.plain("#1b1613"), hang, sides=6, rows=4)
            elif i == 1:     # finger bones
                for k in range(3):
                    s.limb([((.010 * k - .010, 0, 0), .005), ((.012 * k - .012, -.022, .002), .0030), ((.014 * k - .014, -.046 - .008 * (k % 2), .003), .0055)], tint(BONE, 1 - .12 * k), hang, sides=5)
            else:            # herbs, tied and hung head down
                for k in range(7):
                    a, out = 2.4 * k, .022 + .006 * (k % 3)
                    s.limb([((0, .012, 0), .003), ((.010 * cos(a), -.030, .008 * sin(a)), .0055), ((out * cos(a), -.075 - .018 * (k % 3), .016 * sin(a)), .001)],
                           M.fur(("#5a5a38", "#6e6240", "#4a4a34", "#6a5264")[(k + i) % 4]), hang, sides=4)
                s.ring((0, -.006, 0), .008, .003, ROPE, hang, sides=5, tube=3, height=.010)


def _hands(s):
    """Skin over bone, ink worked into the fingers. The right grips the staff, the left is open."""
    skin = tint(SKIN, .82)
    tips = [skin, skin, tint(skin, .9), mix(skin, INK, .35), mix(skin, INK, .72), mix(skin, INK, .88)]
    look = dict(bone="hand.L", crease=60, dirt=1.6)
    palm = dict(bevel_segments=2, paint=lambda p, c: mix(c, INK, .80 * smoothstep(.25, .75, rough(p, .030, 7))), **look)
    with s.held("R"):
        s.box((.016, .014, -.002), (.032, .078, .080), skin, bevel=.013, **palm)
        for i in range(4):
            z = -.034 + .0225 * i
            s.limb([((.029, .010, z), .0100), ((.034, -.004, z), .0128), ((.034, -.022, z), .0092), ((.024, -.038, z), .0125), ((-.004, -.043, z), .0088), ((-.031, -.026, z), .0108), ((-.033, .000, z), .0070)],
                   tips, sides=6, **look)
            s.limb([((.031, .000, z), .0050), ((.032, .024, z * .82), .0036), ((.028, .050, z * .55), .0020)], tint(skin, 1.05), sides=5, **look)
        s.limb([((.014, .034, .032), .014), ((-.012, .032, .052), .0115), ((-.030, .016, .052), .0128), ((-.042, -.004, .042), .0095), ((-.043, -.018, .034), .006)], tips[1:], sides=6, **look)
    with s.held("L"):
        s.box((.004, .012, .002), (.026, .082, .076), skin, bevel=.011, **palm)
        for i in range(4):
            z, out, ln = -.034 + .0225 * i, (i - 1.5) * .012, (.88, 1.04, 1.12, 1.0)[i]
            bend = ((.006, .012, 0, .0100), (.007, 0, 0, .0126), (.005, -.024, .6, .0088), (-.004, -.044, 1, .0112), (-.012, -.062, 1.4, .0080), (-.022, -.078, 1.7, .0092), (-.036, -.098, 2, .0040))
            s.limb([((x, -.030 + y * ln, z + out * k), w) for x, y, k, w in bend], tips, sides=6, **look)
            s.limb([((.018, -.022, z), .0046), ((.019, .008, z * .8), .0034), ((.015, .044, z * .5), .0020)], tint(skin, 1.05), sides=5, **look)
        s.limb([((.002, .024, .032), .014), ((-.008, .006, .058), .0112), ((-.018, -.014, .076), .0125), ((-.028, -.034, .088), .0092), ((-.036, -.052, .094), .0042)], tips[1:], sides=6, **look)


def _staff(s, r, below):
    head_at = .62
    up = dict(front=(0, 1, 0))
    with s.held("R"):
        # A root, never straight, with a second one wound up it.
        kink = lambda z: (.016 * sin(z * 9 + 1) * abs(z) ** .5, .014 * cos(z * 7.3) * abs(z) ** .5 - .003)              # noqa: E731
        s.tube([(*kink(z), z) for z in np.linspace(-below, head_at, 15)], [.0150 + .0060 * abs(sin(i * 1.9)) + .010 * smoothstep(11, 14, i) for i in range(15)], ROOT, "hand.L",
               per=2, sides=8, dent=(.004, .035), **up)
        s.lathe([(.012, 0), (.022, .006), (.021, .05), (.016, .056)], IRON, "hand.L", center=(*kink(-below), -below), rot=(90, 0, 0), sides=8, dent=(.002, .03))
        s.tube([(kink(z)[0] + .021 * cos(7 * z + .6), kink(z)[1] + .021 * sin(7 * z + .6), z) for z in np.linspace(.10, head_at + .01, 9)],
               [.003, .007, .009, .008, .011, .009, .012, .012, .014], tint(ROOT, .82), "hand.L", per=2, sides=6, **up)
        for z, a, ln in ((-.34, 1.0, .040), (-.18, 4.0, .028), (.22, 2.6, .050), (.40, 5.2, .036)):       # snapped-off side roots
            x, y = kink(z)
            s.limb([((x + ln * k * cos(a), y + ln * k * sin(a), z + ln * j), w) for k, j, w in ((0, 0, .012), (.6, .5, .008), (1, 1, .0055))], tint(ROOT, .9), "hand.L", sides=6)
        s.tube([(*kink(z), z) for z in np.linspace(.055, .165, 8)], [.026, .0225] * 4, LEATHER, "hand.L", per=1, sides=8, crease=30, **up)          # grip, wound with a strip
        # It splits at the top and its fingers close round the stone, each its own way.
        core = Vector((*kink(head_at), head_at + .100))
        for i, (a, out, tall, swing, w) in enumerate(((.3, .058, .215, 1.5, .0165), (1.7, .050, .155, -.8, .013), (2.8, .062, .190, 1.1, .015), (4.1, .052, .240, .9, .014), (5.3, .064, .120, -.5, .012))):
            path = []
            for t, q in ((0, .35), (.25, .80), (.50, 1.0), (.75, .80), (1, .42 + .15 * (i % 2))):
                b = a + swing * t + .12 * sin(9 * t + i)
                path.append((core.x + out * q * cos(b), core.y + out * q * sin(b), head_at - .020 + tall * t))
            s.tube(path, [w * 1.15, w * 1.05, w * .85, w * .60, .002], tint(ROOT, .80 + .09 * i), "hand.L", per=2, sides=5, dent=(.003, .03), **up)
        for i in range(7):                            # hair roots
            a, z = 2.4 * i, head_at - .03 - .012 * i
            s.limb([((core.x + q * cos(b), core.y + q * sin(b), z - d), w) for q, b, d, w in ((.020, a, 0, .0035), (.045, a, .018, .0022), (.055, a + .4, .055, .0008))], tint(ROOT, 1.1), "hand.L", sides=4)
        for at, size, rot in (((0, 0, 0), .92, (96, 0, 8)), ((.016, .010, -.045), .55, (120, 0, 25)), ((-.018, -.006, -.038), .48, (56, 0, -20))):
            with s.at(core + Vector(at), rot=rot, scale=size):
                s.body([(-.070, .010, .010), (-.030, .028, .025), (.022, .031, .027, .003, 0), (.052, .019, .021, .005, .003), (.078, .003, .003, .001, .004)], [DEEP, GLIMMER, GLIMMER, PALE], "hand.L",
                       sides=6, crease=8, glow=1, ao=0, edge=0, shape=lambda a, t: 1 + .14 * sin(a * 5 + 7 * t), paint=lambda p, c: tint(c, 1 + .45 * rough(p, .025, 3)))

        # Tied to it: a rag of his old robe and a bone on a cord, both swinging.
        def swinging(name, x, ln):
            tie = Vector((core.x + x, core.y, head_at - .035))
            pts = [s._space[-1] @ (tie + Vector((.18 * x, 0, -ln * t))) for t in (0, .5, 1)]
            weights = chain("hand.R", *r.dangle(name, "hand.R", [(-p.x, p.y, p.z) for p in pts], stiff=.12, drag=.35, limit=(-55, 90)), soft=.03)
            return tie, lambda p: tuple("hand.L" if j == "hand.R" else j for j in weights((-p[0], p[1], p[2])))       # the kit mirrors names back
        tie, bone = swinging("rag", .022, .20)
        s.sheet(lambda u, v: (tie.x + (u - .5) * .040 * (1 + .3 * v), tie.y + .010 * sin(5 * v + 2 * u), tie.z - (.20 - .06 * ragged(u, 3, 2)) * v), 5, 7, .005, WOOL, bone)
        tie, bone = swinging("token", -.020, .15)
        s.limb([(tie, .0028), (tie - Vector((0, 0, .095)), .0028)], ROPE, bone, sides=4, **up)
        s.limb([(tie - Vector((0, 0, z)), w) for z, w in ((.087, .008), (.112, .0045), (.165, .009))], BONE, bone, sides=6, **up)
        s.ring(core + Vector((0, 0, -.137)), .032, .005, ROPE, "hand.L", rot=(90, 0, 0), sides=10, tube=5)
    motes(s, tuple(core), PALE, size=.015)


def _clips(rig, grip, lean):
    def planted(p, t):
        """The staff stays put while the body breathes around it."""
        reach(p, "R", grip, lean, (.2, -.2, 1), p.world_rot("chest") @ Vector((-.9, -.4, -.7)))
        drape(p, **SKIRT)

    def fidget(t):
        # The free hand draws a small restless circle; the head keeps glancing about.
        a = 4 * pi * t
        return dict(arm_L=(.34 + .05 * cos(a), -.32 + .05 * sin(a), .62), edge_L=(.15 + .22 * cos(a + 1), .55 + .15 * sin(a), .85),
                    head=(-13 + 3 * sin(2 * pi * t), 10 + 16 * sin(2 * pi * t) * abs(sin(2 * pi * t)), 4 * sin(4 * pi * t)))
    standing = refine(rig, idle(rig, seconds=2.4, breath=1.2, sway=1.0, extra=fidget), planted)

    def clutch(p, t):
        """Running with one hand clamped on the hat."""
        hat = p.world_rot("hat")
        rim = p.world_pos("hat", (.255, .044, .125))
        reach(p, "L", rim, hat @ Vector((.43, 0, -.9)), hat @ Vector((-.9, .1, -.43)), p.world_rot("chest") @ Vector((1, -.6, .4)))
        drape(p, **SKIRT)
    dash = run(rig, dict(hips_r=(2, 0, 0), spine=(4, 0, 0), chest=(4, 0, 0), head=(-6, 0, 0), aim_R=(.10, .50, .86), edge_R=None, foot_L=(.02, 0, 0), foot_R=(.02, 0, 0)),
               stride=2.9, lean=15, bob=.05, lift=.13, width=-.035, swing_L=0, swing_R=.45, carry_R=(.42, -.52, .30))
    dash = refine(rig, dash, clutch)

    gather = dict(hips=(-.02, -.07, -.09), hips_r=(-4, -30, 0), spine=(-4, -12, 0), chest=(-8, -16, 4), head=(0, 44, 0),
                  arm_R=(.50, .34, -.10), elbow_R=(1, -.3, -.5), aim_R=(-.05, .92, -.35), edge_R=(0, .3, 1),
                  arm_L=(-.10, -.14, .62), elbow_L=(1, -.4, 0), aim_L=(-.4, .8, .2), edge_L=(-.6, .5, .5), foot_L=(.03, 0, .13), foot_R=(.05, 0, -.12))
    release = dict(hips=(.02, -.09, .14), hips_r=(8, 16, 0), spine=(10, 8, 0), chest=(10, 14, 0), head=(-16, -26, 0),
                   arm_R=(.50, .30, .74), elbow_R=(1, -.6, -.5), aim_R=(.50, .56, .66), edge_R=(.2, -1, .5),
                   arm_L=(.78, -.12, -.42), elbow_L=(.4, -.5, -1), aim_L=(.2, .7, .6), edge_L=(.8, .1, -.5), foot_L=(.04, 0, .30), foot_R=(.05, 0, -.18), toe_R=26)
    kick = dict(release, hips=(.01, -.07, .07), spine=(2, 6, 0), chest=(0, 12, 0), arm_R=(.46, .36, .62), aim_R=(.40, .85, .45))
    attack = keys(.82, [(0, {}), (.32, gather, "stop"), (.40, dict(gather, hips=(-.02, -.085, -.10)), "stop"), (.52, release, "hit"), (.66, kick, "stop"), (1, {}, "stop")],
                  base=rig.stance, impact=.52)
    # Second spell: the bare hand does the work, palm out.
    coil = dict(hips=(.02, -.07, -.07), hips_r=(0, 26, 0), spine=(2, 12, 0), chest=(2, 18, -4), head=(-4, -40, 0),
                arm_L=(.42, -.10, -.18), elbow_L=(.8, -.2, -1), aim_L=(-.9, .3, .2), edge_L=(0, .9, .4),
                arm_R=(.55, -.35, .50), aim_R=(.35, 1, .25), foot_L=(.04, 0, -.04), foot_R=(.05, 0, .06))
    push = dict(hips=(-.02, -.09, .13), hips_r=(8, -22, 0), spine=(8, -10, 0), chest=(8, -18, 0), head=(-14, 34, 0),
                arm_L=(.64, .40, .58), elbow_L=(1, -.7, -.4), aim_L=(-.64, .05, .77), edge_L=(-.25, 1, -.25),
                arm_R=(.75, -.30, -.10), aim_R=(.40, .95, -.25), foot_L=(.04, 0, .26), foot_R=(.05, 0, -.16), toe_R=20)
    attack2 = keys(.82, [(0, {}), (.36, coil, "stop"), (.52, push, "hit"), (.68, dict(push, hips=(-.02, -.075, .10), arm_L=(.58, .46, .52)), "stop"), (1, {}, "stop")],
                   base=rig.stance, impact=.52)

    # He reels, throws his arms up and goes over backwards; the hat comes down after him.
    leg = rig.leg_len
    reel = dict(hips=(.03, -.06, -.10), hips_r=(-8, 10, 4), spine=(-12, 6, 6), chest=(-14, 10, 6), head=(-10, 14, 8), arm_R=(.70, .30, .30), aim_R=(.35, .9, .1),
                arm_L=(.70, .55, .35), elbow_L=(.8, -.6, -.4), aim_L=(-.6, .6, .5), edge_L=(.5, .9, .1), foot_L=(.05, 0, .10), foot_R=(.06, 0, -.16))
    lie = dict(root=(0, .13, -leg * .55), root_r=(-86, 6, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-2, 3, 0), chest=(-3, 4, 0), neck=(0, 0, 0), head=(-6, -30, 0),
               arm_L=(.80, .35, -.10), elbow_L=(.3, -1, -.3), aim_L=(-.4, .2, 1), edge_L=(.8, .6, 0), arm_R=(.85, -.30, -.10), aim_R=(.1, 1, .1), edge_R=(1, 0, 0),
               free=1.0, foot_L=(.10, .02, .02), foot_R=(.05, .03, .05), toe_L=26, toe_R=22, splay_L=34, splay_R=30)
    fall = keys(1.15, [(0, {}), (.26, reel), (.62, lie, "hit"), (.72, dict(lie, root=(0, .16, -leg * .55), head=(-12, -24, 0))), (.84, lie, "stop"), (1, lie, "stop")],
                base=rig.stance)

    def hat_off(p, t):
        flat = smoothstep(.35, .64, t)
        drape(p, **SKIRT)
        for name, pitch, roll in (("F", 13, 0), ("B", -14, 0), ("L", 0, 8), ("R", 0, -8)):
            p.rotate("skirt." + name, pitch=pitch * flat, roll=roll * flat)
        settle(p, "R", (-.66, .055, -1.16), (-.25, .05, -1), (0, -1, 0), (0, -.2, 1), smoothstep(.45, .66, t))
        u = smoothstep(.24, .86, t)
        if u > 0:
            spot = Vector((.74, .085 + 1.9 * u * (1 - u), -1.95))
            place(p, "hat", spot, (turn(0, 50 - 200 * (1 - u), 0) @ turn(-3, 0, 4)).to_quaternion(), u)
    cloth = lambda clip, fix=None: refine(rig, clip, lambda p, t: (drape(p, **SKIRT), fix and fix(p, t)))                 # noqa: E731

    def charge(p, t):
        """Sparks leave the crystal, wheel round it ever faster, and are swallowed again as the spell goes off."""
        u = min(1, t / .51)
        swirl(p, .165 * sin(pi * u ** .8), 2.6 * u * u, rise=.05 * sin(pi * u))
    return {"idle": standing, "walk": dash, "attack": cloth(attack, charge), "attack2": cloth(attack2, charge), "hurt": cloth(hurt(rig, power=1.15)),
            "dead": refine(rig, fall, hat_off)}
