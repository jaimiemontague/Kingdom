"""Zombie: a bloated grey-green villager in a burst red waistcoat, one eye lit, jaw hanging, one shoe on, arms out in front."""
from math import cos, degrees, pi, radians, sin

from mathutils import Vector

from body import along, boot, ARM, LEG
from kit import Sculpt, mix, smoothstep, tint
from rig import Clip, Humanoid, chain, keys, skirt
from roster._undead import AGED, BONE, HOLLOW, add, ball, gait, lights_out, noise, rib, torn, with_bones

SKIN, SKIN_DARK, SKIN_PALE, SORE = "#a3b697", "#6d8266", "#c6cfae", "#80616f"
RED, RED_DARK, SHIRT, SHIRT_DARK = "#9a3b34", "#5f2523", "#b09a72", "#77633f"
BREECHES, BREECHES_DARK, LEATHER, HAIR = "#5c4a3a", "#3a2e25", "#4a2f1e", "#3b2f2a"
SICKLY = "#d8ff4a"


def zombie_head(s, scale=1.12):
    """Heavy brow, sunken cheeks, a hinged jaw that hangs off to one side, one lamp of an eye and one dead one."""
    rig = s.rig
    head = rig["head"]
    rig.add("jaw", "head", head + Vector((0, .085, .000)) * scale)
    rig.add("eyes", "head", head + Vector((0, .165, .110)) * scale)
    dull = mix(SKIN, SKIN_DARK, .45)
    with s.at(head, scale=scale):
        def lumps(a, t):
            return 1 + .025 * sin(3 * a + 1) * sin(pi * t) - .05 * max(0, 1 - ((t - .32) / .12) ** 2) * abs(sin(a)) ** 3
        s.body([(.050, .086, (.104, .100)), (.072, .112, (.128, .128)), (.100, .128, (.136, .146)), (.130, .133, (.130, .156)), (.160, .138, (.120, .164)),
                (.192, .146, (.140, .168)), (.222, .150, (.146, .170)), (.262, .145, (.138, .164)), (.302, .122, (.112, .140)),
                (.334, .074, (.066, .086)), (.348, .012, .012)],
               [SKIN_DARK, SKIN], "head", sides=20, square=2.2, shape=lumps, crease=70)
        s.limb([((-.122, .194, .080), (.010, .012)), ((-.066, .204, .130), (.020, .021)), ((0, .186, .144), (.016, .017)), ((.066, .210, .130), (.020, .022)),
                ((.124, .206, .078), (.010, .012))],
               SKIN, "head", sides=7, front=(0, 1, 0), crease=70)
        s.limb([((0, .180, .138), (.014, .010)), ((.004, .142, .158), (.021, .020)), ((.006, .112, .164), (.028, .022)), ((.004, .096, .146), (.018, .010))],
               mix(SKIN, SORE, .30), "head", sides=8)
        # Eyes: his left is a glowing lamp in a dark pit, his right a small dead bead under a drooping lid.
        ball(s, (.061, .162, .114), (.044, .040, .023), HOLLOW, "head", sides=12, rows=6, ao=.2)
        ball(s, (.061, .162, .129), (.034, .032, .017), SICKLY, "eyes", sides=10, rows=6, glow=1.0, ao=0)
        ball(s, (.062, .161, .142), (.0100, .0135, .008), "#fbffe0", "eyes", sides=7, rows=4, glow=1.0, ao=0)
        ball(s, (-.058, .154, .118), (.031, .026, .020), HOLLOW, "head", sides=10, rows=6, ao=.2)
        ball(s, (-.058, .151, .127), (.021, .017, .014), "#d9d6b8", "head", sides=8, rows=5, ao=.4)
        ball(s, (-.055, .147, .139), (.006, .007, .005), HOLLOW, "head", sides=6, rows=4, ao=0)
        s.limb([((-.092, .162, .116), .008), ((-.058, .170, .136), .013), ((-.024, .160, .134), .008)], dull, "head", sides=6)
        for k in (-1, 1):
            s.limb([((.036 * k, .112, .126), .010), ((.080 * k, .114, .106), .018), ((.120 * k, .126, .040), .010)], SKIN, "head", sides=6, crease=75)
            # Slack cheek: one end on the skull, the other on the jaw.
            s.limb([((.110 * k, .124, .030), (.016, .046)), ((.106 * k, .072, .034), (.012, .044)), ((.098 * k, .010, .040), (.018, .046))], SKIN,
                   lambda p: ("jaw", "head", smoothstep(-.02, .10, p[1] - head.y)), sides=8, crease=75)
            with s.at((.140 * k, .146, -.012), rot=(0, 26 * k, -12 * k)):
                ball(s, (0, 0, 0), (.016, .042, .029), mix(SKIN, SORE, .25), "head", sides=8, rows=5)
        # Open mouth: a dark throat, a few pegs of teeth above, the jaw below.
        s.body([(.012, .058, .056, 0, .046), (.064, .078, .074, 0, .048)], "#3a1a1e", "head", sides=12, ao=.4)
        for i, x in enumerate((-.052, -.022, .012, .050)):
            s.box((x, .044 - .003 * (i % 2), .118 - abs(x) * .5), (.024, .032 + .008 * (i % 2), .014), (BONE, AGED)[i % 2], "head", bevel=.004, taper=(1.15, 1),
                  rot=(0, 500 * x, 0), ao=.4)
        jaw = [(.104, .088, -.004), (.106, .040, .008), (.096, .002, .040), (.066, -.016, .088), (0, -.022, .118)]
        path = jaw + [(-x, y, z) for x, y, z in jaw[-2::-1]]
        s.tube(path, [.014, .024, .029, .030, .033, .030, .029, .024, .014], SKIN, "jaw", sides=8, per=2, crease=75, fade=(.82, 1.04))
        s.body([(-.030, .058, .072, 0, .034), (-.006, .082, .092, 0, .028)], mix(SKIN, SORE, .5), "jaw", sides=10)
        s.limb([((0, .004, .030), (.030, .010)), ((.004, .012, .078), (.030, .012)), ((.010, .000, .112), (.020, .008))], "#9a5560", "jaw", sides=6, front=(0, 1, 0))
        for i, x in enumerate((-.058, -.028, .036, .062)):
            s.box((x, .018, .114 - abs(x) * .62), (.022, .036 + .008 * (i == 2), .014), (AGED, BONE)[i % 2], "jaw", bevel=.004, taper=(.8, .8), rot=(0, 500 * x, 0),
                  ao=.4)
        hair(s)
        # Stitches over the old wound.
        s.limb([((-.100, .262, .098), .0045), ((-.060, .286, .108), .0045), ((-.020, .300, .100), .0045)], SORE, "head", sides=4, ao=0)
        for i in range(4):
            c = Vector((-.092 + .022 * i, .268 + .010 * i, .103))
            s.limb([(c + Vector((-.004, .013, 0)), .0032), (c + Vector((.004, -.013, .004)), .0032)], HOLLOW, "head", sides=4, ao=0)


def hair(s):
    """What is left: lank strands round the back and sides, wisps on top and a hopeless comb-over."""
    def lock(points, width, i):
        r = [(width, width * .55), (width * 1.15, width * .6), (width * .7, width * .4), .002]
        s.limb(list(zip(points, r)), (HAIR, tint(HAIR, 1.7), mix(HAIR, SKIN_DARK, .2))[i % 3], "head", sides=5, crease=55,
               front=lambda i: Vector((points[1].x, 0, points[1].z)))
    for i in range(12):
        a = radians(82 + 17.8 * i + 7 * (noise(i, 4) - .5))
        out = Vector((sin(a), 0, cos(a)))
        flare, long = .030 + .045 * noise(i, 5), .115 + .085 * noise(i, 9)
        root = out * .138 + Vector((0, .262 + .018 * noise(i, 2), -.014))
        lock([root, root + out * .034 + Vector((0, -.030, 0)), root + out * flare + Vector((0, -long * .62, 0)),
              root + out * (flare + .035) + Vector((.02 * (noise(i, 1) - .5), -long, 0))], .029, i)
    for i, (a, up, reach) in enumerate(((118, .070, .09), (165, .100, .08), (208, .062, .12), (250, .085, .09), (186, .034, .15))):
        out = Vector((sin(radians(a)), 0, cos(radians(a))))
        root = out * .085 + Vector((0, .318, -.012))
        lock([root, root + out * reach * .3 + Vector((0, up * .5, 0)), root + out * reach * .8 + Vector((0, up * .95, 0)),
              root + out * reach * 1.7 + Vector((0, up * .92, 0))], .021, i)
    for i, z in enumerate((-.030, .010, .045)):
        lock([Vector((-.128, .270, z)), Vector((-.075, .334 - .10 * abs(z), z)), Vector((.030, .350 - .12 * abs(z), z + .012)), Vector((.110, .318, z + .030))], .017,
             i)


def grabbing_hand(s):
    """Open hand, long hooked fingers, black nails. Fingers run on from the arm; the thumb is on the +Z side."""
    with s.arm_space("hand.L"):
        s.limb([((0, .012, 0), (.030, .034)), ((.002, -.030, .002), (.024, .046)), ((-.002, -.078, .002), (.022, .050))], SKIN, "hand.L", sides=9, square=2.5,
               crease=65)
        for i in range(4):
            z = -.039 + .026 * i
            long = (.86, 1.0, 1.06, .92)[i]
            root = Vector((-.002, -.076, z))
            a, b, c = root + Vector((.006, -.042 * long, .10 * z)), root + Vector((-.010, -.080 * long, .22 * z)), root + Vector((-.036, -.102 * long, .26 * z))
            s.limb([(root, .0165), (a, .0170), (b, .0145), (c, .0115)], [SKIN, SKIN, mix(SKIN, SKIN_DARK, .5)], "hand.L", sides=6, crease=70)
            s.limb([(b.lerp(c, .8), .0105), (c + Vector((-.020, -.006, 0)), .008), (c + Vector((-.034, .002, 0)), .001)], HOLLOW, "hand.L", sides=5)
        s.limb([((0, -.020, .038), .020), ((-.008, -.052, .066), .0175), ((-.024, -.076, .074), .013)], SKIN, "hand.L", sides=6, crease=70)
        s.limb([((-.022, -.072, .073), .011), ((-.040, -.088, .076), .001)], HOLLOW, "hand.L", sides=5)


def bare_foot(s):
    f = s.rig["foot.R"]
    with s.at((f.x, 0, f.z)):
        s.limb([((0, .092, -.004), (.042, .040)), ((0, .056, -.040), (.042, .046)), ((0, .046, .020), (.046, .044)), ((-.002, .034, .085), (.056, .032)),
                ((-.004, .024, .118), (.056, .022))],
               SKIN, "foot.R", sides=10, front=lambda i: (0, .3, 1) if i == 0 else (0, 1, 0), crease=70)
        for i, x in enumerate((.040, .014, -.010, -.031, -.050)):
            r = (.021, .016, .015, .014, .012)[i]
            s.limb([((x, r, .104), r), ((x * 1.04, r, .138 - .010 * i), r * 1.05), ((x * 1.05, r * .8, .156 - .012 * i), r * .5)], SKIN, "foot.R", sides=6)
            ball(s, (x * 1.05, r * 1.7, .150 - .012 * i), (r * .62, .004, .009), HOLLOW, "foot.R", sides=6, rows=3)


def body_shell(rig):
    """Rings of the bloated trunk: (y, half width, front, back)."""
    h, c, n = rig["hips"].y, rig["chest"].y, rig["neck"].y
    return [(h - .10, .118, .100, .110), (h - .035, .172, .160, .138), (h + .035, .200, .246, .142), (h + .11, .206, .272, .140), (h + .20, .196, .232, .140),
            (c + .02, .184, .176, .142),
            (c + .10, .184, .150, .148), (c + .17, .172, .128, .146), (c + .225, .120, .092, .115), (n + .005, .070, .070, .072)]


def on_body(rig, a, y, grow=0.0):
    """Point on the trunk at angle a (radians, 0 front, + its left) and height y."""
    rows = body_shell(rig)
    y0 = min(max(y, rows[0][0]), rows[-1][0])
    for p, q in zip(rows, rows[1:]):
        if y0 <= q[0]:
            t = (y0 - p[0]) / (q[0] - p[0])
            w, f, b = (p[i] + (q[i] - p[i]) * t for i in (1, 2, 3))
            x, z = sin(a), cos(a)
            e = 2.25
            r = (abs(x) ** e + abs(z) ** e) ** (-1 / e)
            return Vector(((w + grow) * x * r, y, ((f if z > 0 else b) + grow) * z * r))


def trunk(s):
    """Belly and chest, with the left side of the ribs laid open."""
    rig = s.rig
    c = rig["chest"].y
    spine = chain("hips", "spine", "chest", soft=.06)
    rows = body_shell(rig)

    def sunk(a, y):
        """How far the wound eats into the body: the left flank under the arm."""
        return max(0, 1 - ((degrees(a) - 62) / 38) ** 2) * max(0, 1 - ((y - c - .045) / .105) ** 2)
    ys = sorted({r[0] for r in rows} | {c - .04, c - .015, c + .06})
    sides = 24
    verts, faces, fc = [], [], []
    for y in ys:
        for k in range(sides):
            a = 2 * pi * k / sides
            a = a - 2 * pi if a > pi else a
            p = on_body(rig, a, y)
            w = sunk(a, y)
            verts.append(Vector((p.x * (1 - .36 * w ** .6), p.y, p.z * (1 - .20 * w ** .6))))
    for i in range(len(ys) - 1):
        for k in range(sides):
            j = (k + 1) % sides
            faces.append((i * sides + k, i * sides + j, (i + 1) * sides + j, (i + 1) * sides + k))
            a = 2 * pi * (k + .5) / sides
            y = (ys[i] + ys[i + 1]) / 2
            fc.append(2 if sunk(a, y) > .22 else 3 if y < rig["hips"].y - .02 else 0 if y > c + .02 or cos(a) < .10 else 1 if cos(a) > .45 else 4)
    faces += [tuple(range(sides)), tuple(range((len(ys) - 1) * sides, len(ys) * sides))]
    fc += [3, 0]
    s.solid(verts, faces, [SKIN, SKIN_PALE, "#4a1f24", BREECHES, mix(SKIN, SKIN_PALE, .5)], spine, face_colors=fc, crease=65, fade=(.88, 1.06))
    ball(s, (.006, rig["hips"].y + .092, .270), (.013, .016, .008), SKIN_DARK, spine, sides=8, rows=4, ao=.3)
    for i in range(4):
        rib(s, "chest", c + .130 - .046 * i, (.186 - .002 * i, .152 + .006 * i), start=128, stop=16 + 6 * i, drop=.030, rise=.010, high=.0150, thick=.015, per=7)


def clothes(s):
    """Burst shirt, faded waistcoat with one half torn away, breeches in rags, a rope belt."""
    rig = s.rig
    h, c, n = rig["hips"].y, rig["chest"].y, rig["neck"].y
    spine = chain("hips", "spine", "chest", soft=.06)

    def panel(a0, a1, low, seed, grow, columns, deep=.10, top=n - .030):
        """A piece of cloth wrapped round the trunk from angle a0 to a1 (degrees), with a torn hem."""
        cut = torn(columns, seed, deep)

        def fn(u, v):
            a = radians(a0 + (a1 - a0) * u)
            y = top + (low + cut(u) - top) * v
            return on_body(rig, a, y, grow + .012 * v + .006 * cos(5 * a) * v)
        return fn
    # Waistcoat: his right half and the back survive; the left front is a rag on the shoulder.
    s.sheet(panel(-172, -24, h + .045, 3, .020, 12), 12, 7, .016, [RED, RED_DARK, mix(RED, "#c98a5a", .25)], spine,
            colors=lambda u, v: 1 if v > .90 or u > .93 else 2 * int(noise(int(u * 12) + 20 * int(v * 7), 6) > .85), fade=(.80, 1.08))
    s.sheet(panel(110, 190, h + .030, 8, .020, 6, .16), 6, 6, .016, [RED, RED_DARK], spine, colors=lambda u, v: int(v > .86), fade=(.80, 1.08))
    s.sheet(panel(14, 112, c + .095, 5, .019, 8, .10), 8, 3, .016, [RED, RED_DARK], "chest", colors=lambda u, v: int(v > .66), fade=(.9, 1.08))
    # Shirt: shows down the front edge and as a tail under the waistcoat.
    s.sheet(panel(-30, 14, h + .125, 4, .010, 6, .16), 6, 6, .010, [SHIRT, SHIRT_DARK], spine, colors=lambda u, v: int(v > .84))
    s.ring((0, n - .018, -.004), (.088, .086), .020, SHIRT, "chest", sides=16, tube=5, rot=(6, 0, 4))
    for i in range(3):
        p = on_body(rig, radians(-31), c + .115 - .085 * i, .034)
        ball(s, p, (.013, .013, .009), "#b58a3e", spine, sides=7, rows=4)
    # A patch on the back and one on the waistcoat's flank.
    for a, y, size, tone in ((-150, c + .02, (.085, .075), SHIRT_DARK), (-78, h + .11, (.070, .085), BREECHES)):
        p = on_body(rig, radians(a), y, .034)
        s.box(p, (*size, .012), tone, spine, rot=(0, a, 6), bevel=.004)
    s.ring((0, h - .014, .030), (.196, .186), .018, "#b0945f", "hips", sides=18, tube=5, rot=(11, 0, 0))
    s.tube([(-.055, h - .040, .222), (-.066, h - .105, .230), (-.052, h - .180, .226)], [.013, .012, .010], "#b0945f", skirt(), sides=6, per=2)
    ball(s, (-.050, h - .036, .222), (.026, .024, .020), "#b0945f", "hips", sides=7, rows=5)


def mushrooms(s):
    """He has been in the ground a while."""
    rig = s.rig
    at = rig["shoulder.R"].lerp(rig["arm.R"], .62) + Vector((0, .064, -.030))
    for x, z, high, wide in ((0, 0, .066, .036), (-.040, -.014, .044, .026), (.030, .034, .036, .021)):
        p = at + Vector((x, -.012 - .25 * abs(x), z))
        s.limb([(p, .011), (p + Vector((-.006, high * .6, 0)), .009), (p + Vector((-.010, high, 0)), .012)], "#d9cfae", "chest", sides=6)
        s.lathe([(wide * .5, -.004), (wide, .000), (wide * .86, wide * .42), (wide * .45, wide * .72), (.001, wide * .80)],
                ["#cdbf9a", "#b4583a", "#c26a44", "#c26a44"], "chest",
                center=tuple(p + Vector((-.010, high, 0))), rot=(6, 0, 8), sides=9)


def rag_tube(s, joints, t0, t1, radius, color, dark, seed, side, *, points=7, deep=.30, flare=1.12):
    """Sleeve or trouser leg with a torn end. t runs along the joint chain."""
    rig = s.rig
    cut = torn(points * 2, seed, deep)
    def fn(u, v):
        t = max(0, t0 + (t1 - cut(u) - t0) * v)
        c = along(rig, joints, t)
        axis = (along(rig, joints, min(1.99, t + .03)) - along(rig, joints, max(0, t - .02))).normalized()
        f = Vector((0, 0, 1)) - axis * axis.z
        f.normalize()
        g = f.cross(axis)
        r = radius(t) * (1 + (flare - 1) * v + .035 * cos(5 * 2 * pi * u) * v + .028 * sin(v * 15 + 4 * pi * u))
        return c + g * r * sin(2 * pi * u) + f * r * cos(2 * pi * u)
    with s.side(side):
        s.sheet(fn, points * 2, 6, .013, [color, dark, mix(color, dark, .3)], chain(*((("hips",) + joints) if joints is LEG else joints), soft=.05),
                colors=lambda u, v: 1 if v > .82 else 2 * int(noise(int(u * points * 2) + 31 * int(v * 6), seed) > .80), crease=60, fade=(.80, 1.06))


def build():
    rig = Humanoid(leg=.95, torso=1.0, arm=1.16, shoulders=1.10, hips=1.12, neck=.8)
    s = Sculpt(rig)
    trunk(s)
    s.limb([(rig["neck"] - Vector((0, .05, -.01)), .062), (rig["neck"] + Vector((0, .02, .004)), .066), (rig["head"] + Vector((0, .070, .010)), .066)],
           mix(SKIN, SKIN_DARK, .3), chain("neck", "head", soft=.03), sides=10)
    zombie_head(s)
    clothes(s)
    # Arms: long and thin with knobbly elbows.
    rows = [(0.0, .060), (.16, .068), (.5, .054), (.88, .044), (1.0, .049), (1.14, .050), (1.4, .046), (1.8, .034), (2.0, .034)]
    with s.side("LR"):
        s.limb([(along(rig, ARM, t), r) for t, r in rows], SKIN, chain(*ARM, soft=.045), sides=10, crease=70)
        ball(s, rig["forearm.L"] + Vector((0, 0, -.022)), (.034, .036, .032), mix(SKIN, SKIN_DARK, .3), "forearm.L", sides=8, rows=5)
    grabbing_hand(s)
    sleeve = lambda t: .078 if t < .5 else .070                                                        # noqa: E731
    rag_tube(s, ARM, .02, 1.30, sleeve, SHIRT, SHIRT_DARK, 4, "R", deep=.34)
    rag_tube(s, ARM, .02, .52, sleeve, SHIRT, SHIRT_DARK, 12, "L", deep=.26)
    with s.side("LR"):
        ball(s, rig["arm.L"] + Vector((-.012, -.004, 0)), (.090, .082, .086), SHIRT, chain("shoulder.L", "arm.L", soft=.05), sides=12, rows=7)
    mushrooms(s)
    # Legs: breeches in rags, the left with a boot, the right bare.
    with s.side("LR"):
        s.limb([(along(rig, LEG, t), r) for t, r in ((.55, .074), (.85, .062), (1.0, .062), (1.15, .062), (1.4, .064), (1.75, .046), (1.94, .044))], SKIN,
               chain(*LEG, soft=.05), sides=10)
        ball(s, rig["thigh.L"] + Vector((-.004, .006, .004)), (.104, .098, .112), BREECHES, chain("hips", "thigh.L", soft=.05), sides=12, rows=7)
    rag_tube(s, LEG, .02, 1.42, lambda t: .104 - .016 * t, BREECHES, BREECHES_DARK, 7, "L", deep=.26)
    rag_tube(s, LEG, .02, 1.12, lambda t: .104 - .014 * t, BREECHES, BREECHES_DARK, 15, "R", deep=.34)
    ball(s, along(rig, LEG, .62) + Vector((.010, 0, .098)), (.036, .042, .010), SHIRT_DARK, chain(*LEG, soft=.05), sides=8, rows=4)
    boot(s, LEATHER, top=.215, cuff=tint(LEATHER, 1.35), which="L", width=.062, shaft=.060)
    bare_foot(s)

    ready = dict(hips=(.01, -.060, -.02), hips_r=(6, 8, -4), spine=(10, 0, 5), chest=(14, -6, 4), neck=(8, 0, 0), head=(-43, 4, -14), jaw=(24, 8, 6),
                 arm_L=(-.02, .40, .84), elbow_L=(.9, -.6, 0), aim_L=(-.95, .20, .05), edge_L=(-.1, -.10, 1),
                 arm_R=(.08, .06, .84), elbow_R=(.9, -.6, -.1), aim_R=(-.95, .10, .10), edge_R=(-.1, -.35, .95),
                 foot_L=(.05, 0, .06), foot_R=(.06, 0, -.10), splay_L=14, splay_R=38, shrug_L=16, shrug_R=4)
    rig.stance = ready
    return dict(sculpt=s, height=1.73, stride=1.7, clips={
        "idle": idle(rig), "walk": walk(rig), "attack": grab(rig), "attack2": bite(rig), "hurt": hurt(rig), "dead": dead(rig),
    })


def loose_jaw(rig, clip, swing=5.0, cycles=2):
    """The jaw is only just attached: it lags behind and swings."""
    def fn(p, t):
        p.rotate("jaw", swing * sin(2 * pi * (cycles * t + .1)), swing * .9 * sin(2 * pi * (cycles * .5 * t if cycles > 1 else t)),
                 swing * .5 * sin(2 * pi * (cycles * t + .35)))
    return with_bones(rig, clip, fn)


def idle(rig):
    """Sways like a hung coat; the hands knead the air and the head rolls slowly from shoulder to shoulder."""
    r = rig.stance

    def pose(t):
        a, b = sin(2 * pi * t), sin(2 * pi * (t + .22))
        twitch = max(0, 1 - abs(t - .70) / .05)
        return {**r, "hips": add(r["hips"], (.040 * a, -.008 * b, .012 * b)), "hips_r": add(r["hips_r"], (0, 3 * a, -4 * a)),
                "spine": add(r["spine"], (2 * b, 0, 6 * a)),
                "chest": add(r["chest"], (2 * b, 4 * b, 4 * b)), "head": add(r["head"], (5 * b + 8 * twitch, 10 * a, 15 * sin(2 * pi * (t + .40)))),
                "arm_L": add(r["arm_L"], (.04 * b, .07 * a, .03 * b)), "arm_R": add(r["arm_R"], (.05 * a, .07 * b + .22 * twitch, .02 * a)),
                "edge_L": (-.1, -.10 + .40 * sin(4 * pi * t), 1), "edge_R": (-.1, -.35 + .35 * sin(4 * pi * (t + .2)) + .7 * twitch, .95)}
    return loose_jaw(rig, Clip(3.6, pose, True), 5, 2)


def walk(rig):
    """Lurches onto the booted left foot, then hauls the bare right one after it."""
    stance = dict(foot_L=(.03, 0, 0), foot_R=(.05, 0, 0), splay_L=10, splay_R=34, hips=(.02, -.03, 0))

    def body(t):
        w = 2 * pi * t
        fall = smoothstep(.72, 1.0, t) - smoothstep(0, .34, t) + (1 if t < .5 else 0)            # 1 as the good foot lands
        c = cos(w)
        return dict(hips=(.020 + .050 * sin(w), -.030 - .035 * fall, .030 * c), hips_r=(12 + 6 * fall, -12 * c, -7 * sin(w) - 3),
                    spine=(10 + 5 * fall, 7 * c, 9 * sin(w)),
                    chest=(12 + 6 * sin(w - .6), 10 * c, 7 * sin(w)), neck=(8, 0, 0), head=(-48 - 9 * sin(w - 1.0), -6 * c, -10 - 14 * sin(w - .5)),
                    arm_L=(-.02 + .06 * sin(w), .46 + .16 * sin(w - .9), .80), arm_R=(.06, .26 + .24 * sin(w + 1.6), .82 - .06 * c),
                    edge_L=(-.1, .05 - .50 * sin(w - 1.4), 1), edge_R=(-.1, -.10 - .50 * sin(w + 1.1), 1), shrug_L=16, shrug_R=10)
    clip = gait(rig, stance, body, stride=1.7, seconds=.486, plant=(.44, .36), lift=(.15, .15), lead=-.03, crouch=.015, heel=(10, -10), push=(30, 46), drag=(0, .82),
                swing=(6, 12))
    return loose_jaw(rig, clip, 9, 2)


def grab(rig):
    """Both arms go up and back, the chest follows, and he falls on you with all ten nails."""
    r = rig.stance
    wind = dict(hips=(0, -.02, -.12), hips_r=(-10, 0, 0), spine=(-14, 0, -4), chest=(-14, 0, 0), neck=(-4, 0, 0), head=(2, 0, 10), jaw=(40, 6, 4),
                arm_L=(.42, .82, .10), arm_R=(.46, .74, .02),
                elbow_L=(1, .2, .2), elbow_R=(1, .2, .2), aim_L=(-.8, .1, -.6), aim_R=(-.8, .1, -.6), edge_L=(.1, .8, -.3),
                edge_R=(.1, .8, -.3), shrug_L=30, shrug_R=30,
                foot_L=(.05, .03, .16), toe_L=-14)
    claw = dict(hips=(.02, -.15, .18), hips_r=(16, 6, 0), spine=(16, 0, 0), chest=(16, 0, 0), neck=(0, 0, 0), head=(-54, 0, -4), jaw=(30, 0, 0),
                arm_L=(-.16, .62, .76), arm_R=(-.12, .54, .80),
                elbow_L=(1, .1, 0), elbow_R=(1, .1, 0), aim_L=(-.95, .1, .3), aim_R=(-.95, .1, .3), edge_L=(-.30, .10, .95),
                edge_R=(-.30, .05, .95), shrug_L=0, shrug_R=0,
                foot_L=(.05, 0, .36), foot_R=(.06, 0, -.16), toe_R=34)
    haul = dict(claw, hips=(.02, -.13, .04), arm_L=(-.20, .02, .62), arm_R=(-.18, -.10, .60), edge_L=(-.4, -.70, .6), edge_R=(-.4, -.70, .6), spine=(10, 0, 6),
                head=(-44, 0, -20), jaw=(10, 0, 0))
    clip = keys(.86, [(0, {}), (.32, wind, "stop"), (.40, dict(wind, chest=(-17, 0, 0)), "stop"), (.54, claw, "hit"), (.74, haul, "stop"), (1, {}, "stop")], base=r,
                impact=.54)
    return loose_jaw(rig, clip, 4, 2)


def bite(rig):
    """Head first: the neck shoots out, the jaw drops to the chest and snaps shut."""
    r = rig.stance
    rear = dict(hips=(0, -.05, -.12), hips_r=(-8, -10, 0), spine=(-10, -8, 8), chest=(-6, -10, 8), neck=(-14, 0, 0), head=(-20, 14, 26), jaw=(46, 0, 0),
                arm_L=(.40, -.20, .56), arm_R=(.52, -.30, .44), shrug_L=24, shrug_R=24)
    lunge = dict(hips=(0, -.16, .24), hips_r=(24, 8, 0), spine=(22, 4, 0), chest=(20, 0, 0), neck=(16, 0, 0), head=(-66, 0, -10), jaw=(50, 0, 0),
                 arm_L=(.56, -.36, .30), arm_R=(.62, -.44, .10),
                 foot_L=(.05, 0, .38), foot_R=(.06, 0, -.18), toe_R=36, shrug_L=20, shrug_R=20)
    snap_shut = dict(lunge, jaw=(-4, 0, 0), head=(-54, 0, 6))
    worry = dict(lunge, jaw=(2, 0, 0), hips=(0, -.15, .16), head=(-50, 0, -30), chest=(16, 12, 0))
    clip = keys(.84, [(0, {}), (.32, rear, "stop"), (.46, lunge), (.52, snap_shut, "hit"), (.64, worry, "stop"),
                      (.74, dict(worry, head=(-50, 0, 14), chest=(16, -8, 0)), "stop"), (1, {}, "stop")], base=r, impact=.52)
    return clip


def hurt(rig):
    """Barely notices: the blow travels through him late, belly first, head last."""
    r = rig.stance
    push = dict(hips=(.02, -.07, -.12), hips_r=(-4, 14, 0), spine=(-6, 8, 8), chest=(4, 6, 0), head=(-20, 4, -16), arm_L=(.10, .24, .86), arm_R=(.26, .10, .80),
                jaw=(40, -10, 0), foot_R=(.08, 0, -.24))
    whip = dict(push, hips=(.02, -.07, -.10), chest=(-12, 10, 8), head=(-2, -14, 30), arm_L=(.20, .24, .80), arm_R=(.34, .10, .72), jaw=(12, 16, 0))
    return keys(.44, [(0, {}), (.24, push, "stop"), (.46, whip, "stop"), (1, {}, "stop")], base=r)


def dead(rig):
    """Topples backwards like a plank with his arms still reaching, bounces on his back, then the arms drop one by one."""
    r = rig.stance
    leg = rig.leg_len
    stiff = dict(hips=(0, -.02, -.03), hips_r=(0, 0, 0), spine=(-4, 0, 0), chest=(-4, 0, 0), neck=(0, 0, 0), head=(-6, 0, 8), jaw=(44, 0, 0), arm_L=(.02, .10, .96),
                 arm_R=(.10, .02, .94))
    flat = dict(root=(0, .128, -leg * .55), root_r=(-86, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-2, 0, 2), chest=(-2, 0, 0), neck=(12, 0, 0),
                head=(10, 10, 0), jaw=(30, 6, 0), free=1.0,
                foot_L=(.08, .02, .02), foot_R=(.08, .03, .10), toe_L=8, toe_R=16, splay_L=30, splay_R=48, arm_L=(.04, .06, .96),
                arm_R=(.12, -.02, .94), shrug_L=0, shrug_R=0)
    one = dict(flat, arm_R=(.86, .28, .02), aim_R=(-.2, .9, .3), edge_R=(.9, .3, .2), head=(4, 26, 10))
    both = dict(one, arm_L=(.80, -.50, .02), aim_L=(.1, .8, .5), edge_L=(.8, -.5, .1), jaw=(36, 14, 0), head=(2, 34, 12))
    clip = keys(1.35, [(0, {}), (.14, stiff, "stop"), (.22, dict(stiff, root_r=(-8, 0, 0), root=(0, 0, 0)), ""), (.46, flat, "hit"),
                       (.53, dict(flat, root=(0, .195, -leg * .55), root_r=(-83, 0, 0), head=(-10, 10, 0)), ""),
                       (.60, flat, "hit"), (.68, flat, "stop"), (.77, one, "hit"), (.82, one, "stop"), (.92, both, "hit"), (1, both, "stop")], base=r)
    return with_bones(rig, clip, lambda p, t: lights_out(p, smoothstep(.88, .96, t), .06))
