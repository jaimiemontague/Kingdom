"""Timber wolf: lean, long-legged and scarred, black-grizzled saddle over grey-brown flanks, tan legs, pale throat, a torn ear."""
from math import cos, pi, sin
from random import Random

from mathutils import Vector

from kit import M, Sculpt, mix, rough, smoothstep, tint, turn
from rig import Clip, Poser, Rig, chain, use, wave
from roster._beasts import Trunk, claw, flesh, lock, planted, posed, spread

SADDLE, FLANK, TAN, PALE = M.fur("#342a23"), M.fur("#b59d7c"), M.fur("#c09a68"), M.fur("#efe1c4")
INK, GREY = M.fur("#1b1613"), M.fur("#bcad95")
SCAR, GUM, LIP = M.skin("#c2a084"), M.skin("#7a4a46"), M.skin("#1b1513")
TOOTH, NAIL, WET, NOSE, AMBER = M.bone("#cbb88a"), M.bone("#2a231d"), M.plain("#0e0c0c"), M.leather("#1c1716"), M.plain("#b9782a")
PAWS = ("FL", "FR", "HL", "HR")
HEAD = (1.18, 1.16, 1.02)       # size of the head against the measurements in head()

# Pose keys. Body parts are (pitch, yaw, roll); paws are (out, up, fwd) from where they stand at rest.
# toe_*: paw pitch, + is heel up. cuff_*: pitch of the pastern / hock above it. lids: 1 = eyes shut.
REST = dict(root=(0, 0, 0), root_r=(0, 0, 0), body=(0, 0, 0), body_r=(0, 0, 0), loin=(0, 0, 0), chest=(0, 0, 0), neck=(0, 0, 0),
            head=(0, 0, 0), jaw=8.0, lids=0.0, ears=(0, 0, 0), ear_L=0.0, ear_R=0.0, tail=(0, 0, 0),
            **{p: (0, 0, 0) for p in PAWS}, **{"toe_" + p: 0.0 for p in PAWS}, **{"cuff_" + p: 0.0 for p in PAWS})


def skeleton():
    j = {"root": (None, (0, 0, 0)), "body": ("root", (0, .76, 0)), "loin": ("body", (0, .78, -.13)), "pelvis": ("loin", (0, .78, -.34)),
         "chest": ("body", (0, .77, .12)), "neck": ("chest", (0, .84, .36)), "head": ("neck", (0, .905, .55)), "jaw": ("head", (0, .870, .600)),
         "lids": ("head", (0, .95, .67)), "tail": ("pelvis", (0, .80, -.56))}
    for s, k in ((".L", 1), (".R", -1)):
        for name, parent, (x, y, z) in (
                ("ear", "head", (.070, .990, .530)),
                ("blade", "chest", (.080, .86, .22)), ("arm", "blade", (.108, .62, .36)), ("fore", "arm", (.112, .47, .20)),
                ("wrist", "fore", (.108, .180, .235)), ("fpaw", "wrist", (.110, .055, .265)),
                ("thigh", "pelvis", (.075, .72, -.42)), ("shin", "thigh", (.108, .50, -.30)), ("hock", "shin", (.104, .29, -.55)),
                ("hpaw", "hock", (.108, .055, -.485))):
            j[name + s] = (parent if parent in ("head", "chest", "pelvis") else parent + s, (x * k, y, z))
    return use(Rig(j))


def solve(rig, pose):
    q = {**REST, **pose}
    p = Poser(rig)
    p.move("root", q["root"])
    p.rotate("root", *q["root_r"])
    p.move("body", q["body"])
    p.rotate("body", *q["body_r"])
    for j in ("loin", "chest", "neck", "head", "tail"):
        p.rotate(j, *q[j])
    p.rotate("jaw", q["jaw"])
    p.move("lids", Vector((0, .004, -.022)) * (1 - min(1, max(0, q["lids"]))))
    root = p.world_rot("root")
    for s, k in (("L", 1), ("R", -1)):
        pitch, yaw, roll = q["ears"]
        p.rotate("ear." + s, pitch, yaw * k, roll * k + q["ear_" + s] * k)
        for paw, high, a, b, c, foot, pole, bend in (
                ("F" + s, "blade.", "arm.", "fore.", "wrist.", "fpaw.", (.12 * k, 0, -1), (0, 0, 1)),
                ("H" + s, None, "thigh.", "shin.", "hock.", "hpaw.", (.22 * k, .1, 1), (0, 0, -1))):
            out, up, fwd = q[paw][0], max(0, q[paw][1]), q[paw][2]
            toe, cuff = q["toe_" + paw], q["cuff_" + paw]
            rise = max(0, sin(toe * pi / 180)) * .085 + max(0, -sin(toe * pi / 180)) * .035
            ankle = p.world_pos("root", rig[foot + s] + Vector((out * k, up + rise, fwd)))
            tilt = root @ turn(cuff, 0, 0).to_quaternion()
            target = ankle + tilt @ (rig[c + s] - rig[foot + s])
            if high:                                    # the shoulder blade follows the reach
                reach = root.inverted() @ (target - p.world_pos(high + s))
                rest = rig[c + s] - rig[high + s]
                p.rotate(high + s, pitch=max(-26, min(26, -(reach.z - rest.z) * 62)))
            p.ik(a + s, b + s, c + s, target, p.world_rot("body") @ Vector(pole), bend)
            p.set_world_rot(c + s, tilt)
            p.set_world_rot(foot + s, root @ turn(toe, 0, 0).to_quaternion())
    return p


# ------------------------------------------------------------------------ sculpt
def pelt(p, c=None):
    """The coat's colour at any point of the body, so skin, legs and locks all agree on the pattern."""
    x, y, z = p
    n = rough((x, y, z), .13, 2.0)
    neck = max(0, z - .30)
    legs = smoothstep(.60, .46, y + .03 * n)
    c = mix(FLANK, GREY, .5 + .5 * rough((x, y, z), .07, 5.0))
    c = mix(c, PALE, max(smoothstep(.70, .60, y - .55 * neck + .035 * n) * (1 - legs), .55 * smoothstep(.17, .24, z) * smoothstep(.40, .30, z) * (1 - legs)))
    c = mix(c, TAN, legs)
    c = mix(c, PALE, .75 * smoothstep(.24, .06, y))
    c = mix(c, SADDLE, smoothstep(.805, .850, y - .42 * neck + .040 * n))
    return tint(c, 1 + .13 * (1 - .8 * legs) * rough((x, y, z), .035, 9.0))


# Old wounds: where, how far the fur stays off.
SCARS = [((.12, .82, -.09), (.14, .67, .05)), ((.12, .78, -.13), (.14, .64, -.005)), ((.12, .81, -.03), (.14, .70, .075))]


def bald(p):
    p = Vector(p)
    for a, b in SCARS:
        a, b = Vector(a), Vector(b)
        t = max(0, min(1, (p - a).dot(b - a) / (b - a).length_squared))
        if (p - a.lerp(b, t)).length < .026:
            return True
    return False


def coat(s, trunk, bone, rows, rng, *, paint=pelt, lift=.22, droop=.10, flow=-1, curl=-.10, sink=.06, **kw):
    """Rows of thin overlapping locks. rows: (t, [angles], length, width). They clump and thin out in patches."""
    for t, angles, length, width in rows:
        for a in angles:
            p, n, tangent = trunk.on(t + rng.uniform(-.012, .012), a + rng.uniform(-7, 7), sink)
            if bald(p - tangent * length * .4 * -flow) or bald(p):
                continue
            size = 1 + .45 * rough(p, .10, 4.0) + rng.uniform(-.15, .15)
            clump = n.cross(tangent) * (.32 * rough(p, .09, 7.0) + rng.uniform(-.12, .12))
            c = tint(paint(p), rng.uniform(.80, 1.18))
            roll = rng.random()                                             # grizzled: black, frosted and plain tips
            tip = mix(c, INK, .6) if roll < .4 else mix(c, GREY, .22) if roll < .65 else tint(c, 1.3)
            lock(s, p, tangent * flow + n * lift + clump + Vector((0, -droop, 0)), n, length * max(.5, size), width * rng.uniform(.8, 1.2), c, bone,
                 tip=tip, curl=curl, **{"ao": .7, **kw})


def torso(s, rng):
    ahead, behind = chain("body", "chest", "neck", "head", soft=.09), chain("body", "loin", "pelvis", soft=.09)
    bone = lambda p: ahead(p) if p[2] > 0 else behind(p)                    # noqa: E731
    trunk = Trunk([((0, .800, -.625), .030, .035, .045), ((0, .800, -.575), .076, .070, .095), ((0, .800, -.470), .108, .092, .140),
                   ((0, .808, -.340), .100, .088, .140), ((0, .802, -.200), .096, .084, .145), ((0, .790, -.060), .120, .092, .195),
                   ((0, .780, .080), .138, .108, .245), ((0, .775, .200), .140, .134, .272), ((0, .800, .320), .124, .146, .235),
                   ((0, .845, .420), .108, .132, .172), ((0, .885, .500), .094, .112, .136), ((0, .912, .575), .084, .092, .106), ((0, .925, .640), .05, .05, .05)])

    def rib(p):
        """-1 between the ribs, +1 on them, 0 away from the rib cage."""
        side = smoothstep(.845, .800, p[1]) * smoothstep(.60, .66, p[1]) * smoothstep(-.18, -.12, p[2]) * smoothstep(.17, .10, p[2])
        return side * cos(2 * pi * (p[2] + .40 * (p[1] - .75)) / .056)
    trunk.mesh(s, FLANK, bone, sides=18, paint=lambda p, c: tint(pelt(p), 1 + .60 * rib(p)), grain="z",      # ribs, a hollow flank, hip bones
               shape=lambda p, a: 1 + .060 * rib(p) - .07 * smoothstep(.09, .0, abs(p.z + .23)) * smoothstep(40, 75, abs(a)) * smoothstep(155, 120, abs(a))
               + .07 * smoothstep(.05, .0, abs(p.z + .42)) * smoothstep(20, 40, abs(a)) * smoothstep(75, 50, abs(a)))

    for i, z in enumerate(spread(-.58, .30, 21)):                           # body: longest along the spine, close on the ribs
        off, t = 9 * (i % 2), trunk.t(z)
        coat(s, trunk, bone, [(t, [k * a for a in (6 + off, 24 + off) for k in (1, -1)], .115, .031)], rng, lift=.24)
        coat(s, trunk, bone, [(t, [k * a for a in ((44 + off, 124 + off) if -.17 < z < .14 else (46 + off, 68 + off, 92 + off, 116 + off)) for k in (1, -1)], .085, .032)], rng, lift=.10, curl=-.16)
        if -.36 < z:
            coat(s, trunk, bone, [(t, (180 - 2 * off, 160 - off, 140, -140, off - 160), .085, .030)], rng, lift=.20, droop=.55)
    for i, z in enumerate(spread(.20, .565, 8)):                            # the ruff: long, layered, hanging
        off, t = 10 * (i % 2), trunk.t(z)
        coat(s, trunk, bone, [(t, [k * a for a in (5 + off, 25 + off) for k in (1, -1)], .165, .040)], rng, lift=.46, bends=2, curl=-.10)
        coat(s, trunk, bone, [(t, [k * a for a in (46 + off, 68 + off, 90 + off, 112 + off, 134 + off) for k in (1, -1)], .160, .040)], rng,
             lift=.34, droop=.30, bends=2, curl=-.22)
        coat(s, trunk, bone, [(t, (180 - 2 * off, 156 - off, off - 156), .135, .036)], rng, lift=.35, droop=.75, bends=2)
    # Something raked its ribs, years ago.
    for i, (a, b) in enumerate(SCARS):
        path = []
        for f, r in ((0, .001), (.2, .008), (.5, .011), (.8, .007), (1, .001)):
            p = Vector(a).lerp(Vector(b), f)
            p, n, _ = trunk.on(trunk.t(p.z), trunk.where(p)[1], .015)
            path.append((*(p + Vector((0, .006 * sin(f * 9 + i), 0))), r * .6, r))
        flesh(s, path, SCAR, bone, sides=5, front=(0, 1, 0))


def head(s, rng):
    with s.at(s.rig["head"], scale=HEAD):
        skull = Trunk([((0, .006, -.105), .052, .050, .060), ((0, .014, -.055), .084, .074, .080), ((0, .018, .005), .096, .078, .084),
                       ((0, .016, .055), .090, .070, .074), ((0, .006, .095), .070, .054, .058), ((0, -.004, .130), .051, .042, .044),
                       ((0, -.012, .180), .043, .036, .034), ((0, -.018, .235), .040, .033, .030), ((0, -.021, .280), .037, .031, .028), ((0, -.022, .306), .026, .024, .022)])

        def mask(p, c=None):
            x, y, z = p
            n = rough(p, .05, 3.0)
            c = mix(mix(GREY, TAN, .45), SADDLE, .85 * smoothstep(.030, .066, y + .012 * n) * smoothstep(.135, .07, z))
            c = mix(c, SADDLE, .70 * smoothstep(.022, .010, abs(x)) * smoothstep(.06, .12, z) * smoothstep(-.01, .02, y))       # dark bridge
            c = mix(c, PALE, .9 * smoothstep(.012, -.016, y + .010 * n) * smoothstep(-.04, .05, z))                             # cheeks and lips
            c = mix(c, PALE, .8 * smoothstep(.022, .010, (Vector((abs(x), y, z)) - Vector((.040, .072, .078))).length))         # spots over the eyes
            c = mix(c, INK, .85 * smoothstep(.030, .014, (Vector((abs(x) * 1.0, y * 1.3, z)) - Vector((.056, .042 * 1.3, .098))).length))
            return tint(c, 1 + .16 * n)
        skull.mesh(s, FLANK, "head", sides=18, paint=mask, grain="z",
                   shape=lambda p, a: 1 + .10 * smoothstep(60, 88, abs(a)) * smoothstep(125, 95, abs(a)) * smoothstep(.05, .0, abs(p.z - .03)))
        # Nose: wet leather, wide nostrils.
        s.ball((0, -.006, .297), (.0190, .0150, .0165), NOSE, "head", rot=(-14, 0, 0), sides=10, rows=6, dirt=0, square=2.4, dent=(.0015, .015))
        for k in (-1, 1):
            s.ball((.0105 * k, -.007, .311), (.0050, .0036, .0040), M.plain("#030303"), "head", rot=(0, 0, 25 * k), sides=6, rows=4, dirt=0)
            # Lips drawn back off the teeth, the snarl wrinkling the muzzle above them.
            s.tube([(.056 * k, -.056, .072), (.0520 * k, -.053, .125), (.0435 * k, -.043, .185), (.040 * k, -.046, .245), (.030 * k, -.044, .286), (.006 * k, -.036, .300)],
                   [.001, .0045, .0045, .0050, .0045, .0040],
                   LIP, "head", sides=5, per=2, dirt=0)
            for z in (.200, .226, .252):
                flesh(s, [(.036 * k, -.032, z + .014, .003, .004), (.0385 * k, -.014, z, .0045, .0065), (.026 * k, .005, z - .014, .003, .004)], FLANK, "head", sides=6, paint=mask, grain="z")
            # Heavy brow, sunk eye.
            flesh(s, [(.014 * k, .032, .126, .003, .003), (.040 * k, .047, .110, .015, .011), (.064 * k, .050, .084, .016, .011), (.088 * k, .036, .030, .003, .003)],
                  FLANK, "head", sides=7, paint=mask, grain="z")
            turned = (-6, 42 * k, 20 * k)
            s.ball((.0535 * k, .0375, .0985), (.0205, .0100, .0130), LIP, "head", rot=turned, sides=8, rows=5, dirt=0)
            s.ball((.0560 * k, .0380, .1025), (.0120, .0068, .0110), AMBER, "head", rot=turned, sides=8, rows=5, glow=.25, ao=.5, dirt=0)
            s.ball((.0610 * k, .0385, .1108), (.0040, .0050, .0035), WET, "head", rot=turned, sides=6, rows=4, ao=0, dirt=0)
            s.ball((.0555 * k, .0378, .1015), (.0160, .0098, .0132), SADDLE, "lids", rot=turned, sides=8, rows=5, ao=0)
            # Yellowed teeth, one of them broken.
            long = .046 if k > 0 else .026
            claw(s, (.031 * k, -.040, .268), (.034 * k, -.042 - long, .272), .0088, TOOTH, "head", bend=(0, 0, .004), dirt=.6)
            for z, d in ((.236, .015), (.214, .018), (.190, .020), (.164, .017)):
                claw(s, (.038 * k, -.040, z), (.0385 * k, -.040 - d, z - .003), .0070, TOOTH, "head", sides=4, dirt=1.4)
            for x in (.007, .018):
                claw(s, (x * k, -.040, .292), (x * k, -.054, .294), .0045, TOOTH, "head", sides=4, dirt=.8)
            ear(s, k, rng)
        # Cheek ruffs, crown and nape.
        for i, (z, angles, length) in enumerate(((.050, (74, 92, 112, 132), .080), (.020, (62, 80, 100, 120, 140), .100), (-.015, (70, 90, 110, 130, 150), .115), (-.055, (60, 82, 104, 126, 148), .120))):
            coat(s, skull, "head", [(skull.t(z), [k * a for a in angles for k in (1, -1)], length, .030)], rng, paint=mask, lift=.34 + .06 * i, droop=.22, bends=1 + (i > 1), curl=-.20)
        for z in (.034, .0, -.035, -.070):
            coat(s, skull, "head", [(skull.t(z), (0, 22, -22, 44, -44), .050 if z > 0 else .085, .020)], rng, paint=mask, lift=.06 if z > 0 else .24, droop=0, sink=.03)
        coat(s, skull, "head", [(skull.t(.088), (82, -82, 100, -100, 118, -118), .050, .020), (skull.t(.120), (100, -100, 120, -120), .045, .016)], rng, paint=mask, lift=.08, sink=.03)
        # A blade once went from the brow down across the muzzle.
        flesh(s, [(-.052, .078, .070, .001, .001), (-.050, .072, .100, .0045, .003), (-.036, .050, .122, .005, .003), (-.018, .034, .152, .004, .003), (.004, .026, .185, .001, .001)], SCAR, "head", sides=5)

        # Lower jaw, tongue and teeth.
        flesh(s, [(0, -.046, .010, .062, .026), (0, -.056, .060, .054, .026), (0, -.060, .130, .039, .021), (0, -.059, .200, .032, .017), (0, -.056, .250, .027, .014), (0, -.053, .272, .015, .009)],
              PALE, "jaw", sides=10, square=2.3, front=(0, 1, 0), grain="z", paint=lambda p, c: tint(mix(c, FLANK, .35 + .4 * rough(p, .04, 1.0)), .95))
        s.limb([((0, -.040, .050), (.040, .005)), ((0, -.042, .150), (.034, .005)), ((0, -.042, .240), (.025, .005)), ((0, -.043, .262), (.012, .004))], LIP, "jaw", sides=8, front=(0, 1, 0), dirt=0)
        flesh(s, [(0, -.034, .050, .021, .006), (0, -.033, .130, .022, .007), (0, -.032, .195, .019, .006), (0, -.034, .222, .008, .003)], GUM, "jaw", sides=8, front=(0, 1, 0), dirt=.3)
        for k in (-1, 1):
            claw(s, (.024 * k, -.046, .250), (.027 * k, -.008, .258), .0080, TOOTH, "jaw", bend=(0, 0, .004), dirt=.6)
            for z in (.222, .198, .172, .146):
                claw(s, (.030 * k, -.045, z), (.031 * k, -.027, z), .0065, TOOTH, "jaw", sides=4, dirt=1.4)
        for i in range(12):                 # beard under the chin
            x, z = rng.uniform(-.035, .035), .02 + .013 * i
            lock(s, (x, -.066, z), (x * 4, -.55, -1), (x * 6, -1, 0), .060, .022, tint(PALE, rng.uniform(.75, 1.05)), "jaw", tip=FLANK)


def ear(s, k, rng):
    """A cupped triangle. The left one was torn in a fight, the right one lost its tip."""
    name = "ear.L" if k > 0 else "ear.R"
    high = .095 if k > 0 else .084

    def shell(u, v):
        a = (u - .5) * 2
        w = .040 * (1 - v ** 1.8) ** .9 + .002
        if k > 0 and a > 0:
            w *= 1 - .60 * smoothstep(.13, .0, abs(v - .58))
        top = high - (.016 * abs(sin(u * 11)) if k < 0 else 0) * smoothstep(.8, 1, v)
        return (a * w, -.016 + (top + .016) * v, -.020 * (1 - .5 * v) + .026 * a * a * (1 - v) - .010 * v * v)
    with s.at((.062 * k, .070, -.016), rot=(-12, 26 * k, -15 * k)):
        s.sheet(shell, 6, 7, .007, TAN, name, grain="y", paint=lambda p, c: mix(c, INK, .9 * smoothstep(.035, .075, p[1] + abs(p[0]) * .9)))
        s.limb([((0, -.006, -.010), (.028, .004)), ((0, .030, -.011), (.026, .004)), ((0, .062, -.014), (.012, .003)), ((0, .078, -.017), (.002, .002))], M.skin("#5b433b"), name, sides=6, crease=80)
        for i in range(9):
            x = -.026 + .0065 * i
            lock(s, (x, -.010, .006 - .010 * (i % 2)), (-x * 5 + rng.uniform(-.1, .1), 1, -.10), (0, 0, 1), .052 + .014 * (i % 3), .013, mix(PALE, FLANK, .3 + .2 * (i % 2)), name)


def legs(s, rng):
    r = s.rig
    front, hind = chain("chest", "blade.L", "arm.L", "fore.L", "wrist.L", soft=.05), chain("pelvis", "thigh.L", "shin.L", "hock.L", soft=.055)
    F = [(.062, .950, .165, .016, .034), (.084, .875, .205, .036, .084), (.100, .760, .275, .046, .108), (.106, .640, .310, .050, .096), (.110, .550, .250, .044, .074),
         (.112, .470, .205, .037, .053), (.111, .380, .212, .034, .043), (.109, .270, .226, .027, .032), (.108, .180, .236, .031, .034), (.108, .115, .250, .025, .027), (.110, .060, .262, .030, .032)]
    H = [(.056, .850, -.420, .026, .066), (.080, .750, -.415, .046, .112), (.096, .630, -.385, .051, .118), (.106, .525, -.340, .045, .086), (.107, .440, -.385, .033, .060),
         (.105, .355, -.470, .024, .038), (.104, .300, -.545, .024, .034), (.104, .230, -.545, .022, .027), (.106, .140, -.515, .021, .025), (.108, .060, -.488, .028, .030)]

    def shin(p, c=None):
        """Tan legs with the dark streak wolves carry down the front of the foreleg."""
        c = pelt(p)
        return mix(c, SADDLE, .75 * smoothstep(.025, .045, p[2] - .215 - .10 * max(0, .20 - p[1])) * smoothstep(.12, .20, p[1]) * smoothstep(.52, .42, p[1])) if p[2] > 0 else c

    def haunch(p, c=None):
        """A shade darker than the flank, or the thigh flashes white when it swings up in a gallop."""
        return mix(tint(pelt(p), .72), TAN, .30 * smoothstep(.74, .60, p[1])) if p[1] > .45 else pelt(p)
    with s.side("LR"):
        flesh(s, F, TAN, front, sides=10, paint=shin, grain="y")
        flesh(s, H, TAN, hind, sides=10, paint=haunch, grain="y")
        flesh(s, [(.112, .445, .175, .012, .014), (.112, .490, .150, .018, .020), (.110, .540, .165, .012, .014)], TAN, front, sides=6, paint=shin, grain="y")        # elbow
        flesh(s, [(.104, .262, -.556, .008, .008), (.104, .305, -.566, .014, .015), (.104, .345, -.530, .006, .008)], TAN, hind, sides=6, paint=pelt, grain="y")        # point of the hock
        for paw, size in (("fpaw", 1.12), ("hpaw", 1.02)):
            at = r[paw + ".L"]
            with s.at((at.x, 0, at.z), scale=size):
                flesh(s, [(0, .040, -.040, .022, .024), (0, .040, .000, .036, .034), (0, .036, .035, .045, .030), (0, .030, .060, .040, .022)], mix(TAN, PALE, .5), paw + ".L", sides=10, front=(0, 1, 0), grain="z")
                s.ball((0, .012, .002), (.032, .014, .036), NAIL, paw + ".L", sides=8, rows=4)
                for x, z in ((-.034, .040), (-.012, .058), (.012, .058), (.034, .040)):
                    flesh(s, [(x * .85, .030, z - .010, .012, .014), (x, .034, z + .016, .0135, .017), (x * 1.08, .017, z + .036, .012, .014), (x * 1.10, .012, z + .046, .006, .008)],
                          tint(mix(TAN, PALE, .6), rng.uniform(.85, 1.1)), paw + ".L", per=1, sides=6, front=(0, 1, 0), grain="z")
                    claw(s, (x * 1.08, .017, z + .040), (x * 1.18, .002, z + .066), .0060, NAIL, paw + ".L", bend=(0, .005, 0), sides=4)

        def tufts(path, bone, spots, paint):
            """spots: (where along the path 0-1, angle: 0 outside, 90 behind, 180 inside, length, width)."""
            for f, a, length, width in spots:
                x = f * (len(path) - 1)
                i = min(int(x), len(path) - 2)
                q = [u + (v - u) * (x - i) for u, v in zip(path[i], path[i + 1])]
                down = (Vector(path[i + 1][:3]) - Vector(path[i][:3])).normalized()
                a = (a + rng.uniform(-12, 12)) * pi / 180
                out = Vector((cos(a) / q[3], 0, -sin(a) / q[4])).normalized()
                p = Vector(q[:3]) + Vector((cos(a) * q[3], 0, -sin(a) * q[4])) * .94
                c = tint(paint(p), rng.uniform(.80, 1.15))
                down = down.lerp(Vector((0, -.2, -1)), .85 * smoothstep(.36, .10, f))         # the hair turns from the back's direction to the leg's
                lock(s, p, down + out * .22 + Vector((rng.uniform(-.1, .1), -.10, rng.uniform(-.25, .05))), out.lerp(Vector((0, 1, 0)), smoothstep(.10, .0, f)), length * rng.uniform(.75, 1.25), width, c, bone,
                     tip=tint(c, 1.35) if rng.random() < .6 else mix(c, INK, .5), curl=-.10)
        tufts(F, front, [(f, a, .090, .030) for f in (.01, .04, .08, .12, .17, .22, .27, .32) for a in (-90, -60, -30, 0, 30, 60)] + [(f, a, .080, .024) for f in (.38, .43, .48, .53, .58, .64) for a in (65, 90, 115)], shin)
        tufts(H, hind, [(f, a, .095, .030) for f in (.02, .08, .14, .20, .26, .32) for a in (-72, -42, -10, 24, 58)] + [(f, a, .105, .030) for f in (.14, .20, .26, .32, .38, .44) for a in (75, 95, 120)]
              + [(f, a, .055, .020) for f in (.50, .57, .66, .72) for a in (75, 105)], haunch)


def tail(s, rng):
    pts = [Vector(p) for p in ((0, .80, -.57), (0, .755, -.70), (0, .670, -.82), (0, .575, -.91), (0, .480, -.98))]
    names = s.rig.dangle("brush", "tail", pts, stiff=.55, drag=.35, limit=(-55, 80), damp=.86)
    bone = chain("tail", *names, soft=.06)
    brush = Trunk([((0, .81, -.52), .038, .036, .038), *((tuple(p), r, r, r * 1.05) for p, r in zip(pts, (.034, .042, .050, .044, .014)))][::-1], per=2)

    def paint(p, c=None):
        z, a = brush.where(p)
        c = mix(mix(FLANK, TAN, .4), SADDLE, .8 * smoothstep(75, 40, abs(a) + 14 * rough(p, .06, 1.0)))
        return mix(c, INK, .92 * smoothstep(-.83, -.89, z))
    brush.mesh(s, FLANK, bone, sides=10, paint=paint, grain="z")
    for i, z in enumerate(spread(-.55, -.965, 12)):
        size = .100 + .050 * sin(pi * i / 11)
        coat(s, brush, bone, [(brush.t(z), [a + 22 * (i % 2) for a in range(0, 360, 45)], size, .034)], rng, paint=paint, lift=.34, droop=.12)


# ------------------------------------------------------------------------- motion
def gallop(rig, stride=2.8):
    """Rotary gallop: hind pair, stretched flight, front pair, gathered flight."""
    duty = .24

    def pose(t):
        q = {}
        for paw, phase, front, lift in (("HL", .00, .44, .12), ("HR", .11, .48, .12), ("FR", .44, .46, .24), ("FL", .55, .46, .24)):
            u = (t - phase) % 1
            up, fwd = planted(u, duty=duty, front=front, travel=stride, lift=lift, peak=.36)
            q[paw] = (-.045, up, fwd)
            on, air = min(1, u / duty), max(0, (u - duty) / (1 - duty))
            fold = sin(pi * min(1, air / .90) ** .85)
            off = 1 - smoothstep(0, .9, air)
            if paw[0] == "F":
                q["cuff_" + paw] = 34 * smoothstep(.45, 1, on) * off + 78 * fold - 16 * (smoothstep(.7, 1, air) if air else 1 - smoothstep(0, .3, on))
                q["toe_" + paw] = 40 * smoothstep(.55, 1, on) * off + 86 * fold - 14 * smoothstep(.8, 1, air)
            else:
                q["cuff_" + paw] = -14 + 62 * smoothstep(.25, 1, on) * (1 - smoothstep(.1, .7, air)) + 14 * fold
                q["toe_" + paw] = 44 * smoothstep(.55, 1, on) * off + 48 * fold - 10 * smoothstep(.8, 1, air)
        flex = cos(2 * pi * (t - .92))                   # +1 gathered, -1 stretched
        tip = -cos(2 * pi * (t - .20))                   # +1 nose down over the front feet
        q["body"] = (0, -.025 + .062 * cos(4 * pi * (t - .37)), -.02 * flex)
        q["body_r"] = (8.5 * tip, 0, 1.5 * wave(t))
        q["loin"] = (-18 * flex - 3, 0, 0)
        q["chest"] = (10 * flex + 1, 0, 0)
        q["neck"] = (15 - 5 * tip - 8 * flex, 0, 0)
        q["head"] = (-14 - 3.5 * tip - 3 * flex, 0, 0)
        q["jaw"] = 15 + 6 * tip
        q["ears"] = (-28 - 6 * cos(4 * pi * t), 0, -8)
        q["tail"] = (12 + 16 * flex - 6 * tip, 6 * wave(t), 0)
        return solve(rig, q)
    return Clip(.66, pose, True, travel=stride * 1.2)


def prowl_idle(rig, ready):
    """Breathes, lifts its nose to sniff twice, flicks an ear, blinks, then drops its head into a low growl."""
    bump = lambda t, a, b: sin(pi * min(1, max(0, (t - a) / (b - a)))) ** 2              # noqa: E731

    def pose(t):
        q = {**REST, **ready}
        breath, sway = wave(t, 2), wave(t, 1, .1)
        sniff, growl = bump(t, .10, .48), bump(t, .55, .97)
        nose = sniff * wave(t, 14) * 2.2
        shake = growl * wave(t, 26) * .8
        add = lambda key, *v: q.__setitem__(key, tuple(a + b for a, b in zip(q[key], v)))      # noqa: E731
        add("body", .010 * sway, .006 * breath - .020 * growl, .012 * sway - .02 * growl)
        add("body_r", -.8 * breath + 1.5 * growl, 0, 1.0 * sway)
        add("chest", -1.6 * breath + 2 * growl, 2 * sway, 0)
        add("loin", 1.2 * breath, -2 * sway, 0)
        add("neck", -12 * sniff + 11 * growl, 13 * sniff, 0)
        add("head", -7 * sniff - 5 * growl + nose, 12 * sniff + shake, 5 * sniff)
        add("ears", 4 * sniff - 26 * growl, 0, -10 * growl)
        q["jaw"] = 7 - 5 * sniff + 11 * growl + shake
        q["lids"] = max(bump(t, .03, .085), bump(t, .49, .54), .30 * growl)
        q["ear_L"], q["ear_R"] = 26 * bump(t, .20, .26) - 20 * bump(t, .265, .31), 24 * bump(t, .40, .45)
        add("tail", 8 * growl, 16 * wave(t, 1, .3) * (1 - .6 * growl), 0)
        return solve(rig, q)
    return Clip(3.6, pose, True)


def build():
    rig = skeleton()
    rng = Random(7)
    s = Sculpt(rig, dirt=.6)
    torso(s, rng)
    head(s, rng)
    legs(s, rng)
    tail(s, rng)

    ready = dict(body=(0, -.035, 0), body_r=(3, 0, 0), chest=(2, 0, 0), neck=(9, 0, 0), head=(-12, 0, 0), ears=(-4, 0, 0), tail=(-13, 0, 0),
                 FL=(.015, 0, .07), FR=(.015, 0, -.03), HL=(.015, 0, -.06), HR=(.015, 0, .04))
    base = {**REST, **ready}
    crouch = dict(body=(0, -.19, -.20), body_r=(8, 0, 0), chest=(-6, 0, 0), loin=(-8, 0, 0), neck=(14, 0, 0), head=(-14, 0, 0), jaw=10.0,
                  ears=(-40, 0, -14), tail=(20, 0, 0), FL=(.03, 0, .12), FR=(.03, 0, .02))
    leap = dict(body=(0, .06, .26), body_r=(-15, 0, 0), chest=(-4, 0, 0), loin=(10, 0, 0), neck=(2, 0, 0), head=(4, 0, 0), jaw=56.0,
                ears=(-46, 0, -14), tail=(-14, 0, 0), FL=(.0, .22, .46), FR=(.0, .14, .36), cuff_FL=40.0, cuff_FR=52.0, toe_FL=45.0, toe_FR=55.0,
                toe_HL=36.0, toe_HR=30.0, cuff_HL=36.0, cuff_HR=30.0)
    snap = dict(body=(0, -.05, .50), body_r=(3, 0, 0), chest=(2, 0, 0), loin=(12, 0, 0), neck=(16, 0, 0), head=(-10, 0, 0), jaw=0.0,
                ears=(-48, 0, -14), tail=(-20, 0, 0), FL=(.02, 0, .66), FR=(.02, 0, .48), toe_HL=52.0, toe_HR=46.0, cuff_HL=52.0, cuff_HR=46.0,
                HL=(.015, .0, -.02), HR=(.015, .0, .06), lids=.35)
    tear = lambda k: dict(snap, body=(0, -.08, .44), neck=(18, 14 * k, 0), head=(-8, 12 * k, 24 * k), chest=(4, 6 * k, 0), jaw=2.0)      # noqa: E731
    attack = posed(solve, rig, .78, [(0, {}), (.27, crouch, "stop"), (.41, leap), (.52, snap, "hit"), (.62, tear(1)), (.72, tear(-1)), (1, {}, "stop")],
                   base=base, impact=.52)

    rear = dict(body=(0, .17, -.12), body_r=(-52, 0, 0), chest=(-6, 0, 0), loin=(-12, 0, 0), neck=(24, 0, 0), head=(16, 0, 0), jaw=46.0,
                ears=(-40, 0, -12), tail=(26, 0, 0), FL=(.12, 1.22, .50), FR=(.12, 1.06, .48), cuff_FL=-24.0, cuff_FR=-10.0, toe_FL=-30.0, toe_FR=-14.0,
                HL=(.05, 0, -.02), HR=(.05, 0, .06), cuff_HL=6.0, cuff_HR=6.0)
    maul = dict(body=(0, -.12, .30), body_r=(11, 0, 0), chest=(8, 0, 0), loin=(8, 0, 0), neck=(4, 0, 0), head=(-14, 0, 0), jaw=30.0,
                ears=(-44, 0, -12), tail=(-24, 0, 0), FL=(-.05, 0, .58), FR=(-.05, 0, .52), HL=(.03, 0, .0), HR=(.03, 0, .08),
                toe_HL=40.0, toe_HR=34.0, cuff_HL=44.0, cuff_HR=38.0)
    rake = dict(maul, body=(0, -.14, .22), FL=(-.03, 0, .40), FR=(-.03, 0, .34), jaw=36.0)
    attack2 = posed(solve, rig, .84, [(0, {}), (.14, dict(crouch, body=(0, -.12, -.08))), (.37, rear, "stop"), (.52, maul, "hit"), (.68, rake, "stop"), (1, {}, "stop")],
                    base=base, impact=.52)

    flinch = dict(body=(-.03, -.07, -.13), body_r=(-4, -6, 9), chest=(-4, -8, 0), loin=(-10, 8, 0), neck=(-10, -16, 0), head=(6, -14, 12), jaw=30.0, lids=.9,
                  ears=(-46, 0, -16), tail=(28, 0, 0), FL=(.04, .10, .02), cuff_FL=46.0, toe_FL=50.0, FR=(.05, 0, -.02))
    hurt = posed(solve, rig, .38, [(0, {}), (.28, flinch, "stop"), (1, {}, "stop")], base=base)

    stagger = dict(body=(-.05, -.20, .04), body_r=(12, -4, 14), neck=(22, 0, 0), head=(4, 0, 10), jaw=26.0, ears=(-40, 0, -16), tail=(20, 0, 0),
                   FL=(.10, 0, .16), FR=(.0, 0, .02), cuff_FR=30.0, toe_FR=20.0, lids=.5)
    lie = dict(root=(.42, .205, 0), root_r=(0, 6, 90), body=(0, 0, 0), body_r=(0, 0, 0), chest=(4, 0, 0), loin=(-6, 0, 0), neck=(12, -13, 0), head=(-2, -11, 0),
               jaw=22.0, lids=1.0, ears=(-20, 0, 10), tail=(6, -14, 0), FL=(-.10, .10, .20), FR=(.0, .05, .05), HL=(-.10, .09, -.06), HR=(.0, .05, -.16),
               cuff_FL=34.0, cuff_FR=20.0, toe_FL=52.0, toe_FR=40.0, cuff_HL=24.0, cuff_HR=30.0, toe_HL=44.0, toe_HR=50.0)
    fall = dict(lie, root=(.24, .10, 0), root_r=(0, 3, 48), body=(0, -.10, 0), neck=(-6, 8, 0), head=(-6, 10, 0), FL=(.0, .16, .22), HL=(.0, .14, -.02), lids=.7)
    dead = posed(solve, rig, 1.05, [(0, {}), (.26, stagger), (.46, fall), (.62, lie, "hit"), (.72, dict(lie, FL=(-.03, .13, .24), HL=(-.03, .12, -.03), neck=(10, -3, 0))),
                                    (.84, lie, "stop"), (1, lie, "stop")], base=base)
    return dict(sculpt=s, height=1.0, stride=2.8, ao=dict(ao_reach=.22, ao_strength=.62), clips={
        "idle": prowl_idle(rig, ready), "walk": gallop(rig), "attack": attack, "attack2": attack2, "hurt": hurt, "dead": dead,
    })
