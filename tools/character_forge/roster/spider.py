"""Giant dungeon spider: glossy black and deep purple, flame-marked abdomen, eight red eyes, ivory fangs, banded high-kneed legs."""
from math import cos, pi, radians, sin
from random import Random

from mathutils import Vector

from kit import Sculpt, mix, smoothstep
from rig import Clip, Poser, Rig, use, wave
from roster._beasts import Trunk, both, claw, decal, planted, posed, spike, spread

BLACK, INKY, DEEP, PURPLE, VIOLET, SHEEN = "#201829", "#0e0a12", "#34204a", "#55307a", "#8a58b8", "#9f84cc"
FLAME, HOT, EMBER, RED, IVORY = "#ee4a17", "#ff9d2a", "#b8390f", "#ff2418", "#efe2c4"
LEGS = [f"{s}{i}" for i in (1, 2, 3, 4) for s in "LR"]
# Per leg, front to back: direction in degrees (0 ahead, 90 to its side), foot distance, knee height.
FAN = {1: (33, 1.00, .82), 2: (68, .95, .85), 3: (106, .94, .84), 4: (147, 1.04, .80)}

# Pose keys. Feet (L1 .. R4) are (out, up, fwd) from where they stand at rest.
# free: 1 = feet move with the body instead of standing on the ground. curl: 1 = legs fold in over the belly.
REST = dict(body=(0, 0, 0), body_r=(0, 0, 0), abdomen=(0, 0, 0), chel=(0, 0, 0), fang=0.0, palp=(0, 0, 0), palp_L=0.0, palp_R=0.0,
            free=0.0, curl=0.0, **{n: (0, 0, 0) for n in LEGS})


def skeleton():
    j = {"root": (None, (0, 0, 0)), "body": ("root", (0, .45, 0)), "abdomen": ("body", (0, .50, -.17))}
    for s, k in ((".L", 1), (".R", -1)):
        j["chel" + s] = ("body", (.056 * k, .45, .245))
        j["fang" + s] = ("chel" + s, (.066 * k, .285, .365))
        j["palp" + s] = ("body", (.125 * k, .425, .215))
        j["palp2" + s] = ("palp" + s, (.200 * k, .505, .385))
        for i, (angle, far, high) in FAN.items():
            x, z = sin(radians(angle)), cos(radians(angle))
            for name, parent, r, y in (("femur", "body", .155, .425), ("tibia", "femur", .50, high - .035), ("tarsus", "tibia", far - .13, .345)):
                j[f"{name}{i}{s}"] = (parent if parent == "body" else f"{parent}{i}{s}", (x * r * k, y, z * r + .03))
    rig = use(Rig(j))
    rig.feet = {f"{s}{i}": Vector((sin(radians(a)) * far * k, 0, cos(radians(a)) * far + .03)) for i, (a, far, _) in FAN.items() for s, k in (("L", 1), ("R", -1))}
    return rig


def solve(rig, pose):
    q = {**REST, **pose}
    p = Poser(rig)
    p.move("body", q["body"])
    p.rotate("body", *q["body_r"])
    p.rotate("abdomen", *q["abdomen"])
    frame = p.world_rot("body")
    for s, k in (("L", 1), ("R", -1)):
        pitch, yaw, roll = q["chel"]
        p.rotate("chel." + s, pitch, yaw * k, roll * k)
        p.rotate("fang." + s, pitch=q["fang"])
        pitch, yaw, roll = q["palp"]
        p.rotate("palp." + s, pitch + q["palp_" + s], yaw * k, roll * k)
        p.rotate("palp2." + s, pitch=-q["palp_" + s] * .8)
        for i in FAN:
            out, up, fwd = q[f"{s}{i}"]
            rest = rig.feet[f"{s}{i}"]
            local = rest + Vector((out * k, max(0, up), fwd))
            free, curl = q["free"], q["curl"]
            foot = p.world_pos("root", local).lerp(p.world_pos("body", local - rig["body"]), free)
            names = [f"{n}{i}.{s}" for n in ("femur", "tibia", "tarsus")]
            hip = p.world_pos(names[0])
            up_way = Vector((0, 1, 0)).lerp(frame @ Vector((0, 1, 0)), free).normalized()
            away = foot - hip
            flat = (away - up_way * away.dot(up_way))
            flat = flat.normalized() if flat.length > .05 else frame @ Vector((rest.x, 0, rest.z)).normalized()
            # The last segment stands nearly upright under a planted foot, follows the leg when it is raised, and folds in when curled.
            stand = (up_way * .94 - flat * .34).normalized()
            stand = stand.lerp(-away.normalized(), smoothstep(.25, .85, up) * (1 - free))
            spread_out = frame @ Vector((rest.x, 0, rest.z)).normalized()
            stand = stand.lerp((spread_out * .85 + up_way * .35).normalized(), curl).normalized()
            length = (rest - rig[names[2]]).length
            ankle = foot + stand * length
            pole = up_way.lerp(spread_out, curl * 1.3)
            p.ik(*names, ankle, pole, (0, -1, 0))
            p.aim(names[2], rest - rig[names[2]], (rest.x, 0, rest.z), foot - ankle, flat.lerp(spread_out, curl))
    return p


# ------------------------------------------------------------------------ sculpt
def abdomen(s, rng):
    bone = "abdomen"
    trunk = Trunk([((0, .545, -.905), .020, .020, .020), ((0, .555, -.880), .085, .080, .075), ((0, .575, -.800), .185, .165, .150),
                   ((0, .590, -.670), .255, .225, .200), ((0, .590, -.520), .278, .245, .215), ((0, .570, -.375), .245, .215, .190),
                   ((0, .535, -.250), .160, .145, .130), ((0, .505, -.165), .070, .065, .065)], per=2)

    def paint(a, t):
        a = abs(a)
        return 0 if a > 118 else 1 if a > 82 or a < 38 else 2
    trunk.mesh(s, [BLACK, DEEP, mix(DEEP, PURPLE, .55)], bone, paint, sides=22, crease=80)
    # The mark: a barbed spear of flame down the back with slashes sweeping off it, all edged in black.
    barbs = [(.885, 0, 5), (.83, 0, 15), (.785, 0, 19), (.775, 0, 12), (.715, 0, 17), (.655, 0, 28), (.645, 0, 15), (.575, 0, 20), (.505, 0, 33), (.495, 0, 16),
             (.43, 0, 20), (.365, 0, 31), (.355, 0, 13), (.30, 0, 16), (.245, 0, 24), (.235, 0, 8), (.12, 0, 2)]
    decal(s, trunk, barbs, [0, 1, 2, 2, 1, 0], [INKY, FLAME, HOT], bone, proud=.014, glow=.45)
    for t0, a0, a1, w in ((.70, 40, 80, 10), (.52, 46, 96, 11), (.345, 44, 88, 10)):
        for k in (-1, 1):
            rows = [(t0 - .15 * v ** 1.5, k * (a0 + (a1 - a0) * v), w * f) for v, f in ((0, .12), (.18, .80), (.42, 1), (.70, .78), (1, .10))]
            decal(s, trunk, rows, [0, 1, 1, 0], [INKY, FLAME], bone, proud=.012, glow=.40)
    decal(s, trunk, [(.72, 180, 17), (.585, 180, 4), (.45, 180, 18)], [0, 0, 0, 0], [RED], bone, proud=.012, glow=.40)      # hourglass on the belly
    # Two streaks of light on the crown make it look wet.
    for k in (-1, 1):
        decal(s, trunk, [(.850, 38 * k, 1), (.80, 43 * k, 6), (.70, 48 * k, 5.5), (.64, 51 * k, 1)], [0, 0], [SHEEN], bone, proud=.004, glow=.3, ao=0)
        decal(s, trunk, [(.600, 52 * k, 1), (.575, 53 * k, 3), (.545, 54 * k, 1)], [0, 0], [SHEEN], bone, proud=.004, glow=.3, ao=0)
    # Stiff hairs in rows, longer towards the tail, and a pair of spinnerets.
    for i, t in enumerate(spread(.10, .80, 8)):
        for a in both(*((60, 100, 142) if i % 2 else (36, 80, 122)), *((12,) if i < 2 else ())):
            p, n, tangent = trunk.on(t, a + rng.uniform(-6, 6), .06)
            length = (.175 - .080 * t) * rng.uniform(.8, 1.2)
            spike(s, p, p + (n * .80 - tangent * .75).normalized() * length, .0135, VIOLET if i % 2 else PURPLE, bone, sides=4)
    for k in (-1, 1):
        claw(s, (.030 * k, .535, -.885), (.042 * k, .500, -.985), .024, PURPLE, bone, bend=(0, -.01, 0), sides=6)


def thorax(s, rng):
    bone = "body"
    trunk = Trunk([((0, .490, -.205), .045, .045, .045), ((0, .470, -.170), .110, .085, .070), ((0, .455, -.080), .180, .120, .085),
                   ((0, .450, .030), .198, .135, .090), ((0, .460, .130), .165, .135, .090), ((0, .475, .215), .125, .118, .090),
                   ((0, .478, .285), .092, .085, .075), ((0, .474, .315), .045, .040, .040)], per=2)
    trunk.mesh(s, [BLACK, DEEP, PURPLE], bone, lambda a, t: 0 if abs(a) > 100 else 2 if 22 < abs(a) < 64 and t < .72 else 1, sides=18, crease=80)
    # Flame chevrons on the carapace point at the eyes.
    for t0, w in ((.34, 40), (.52, 32)):
        for k in (-1, 1):
            decal(s, trunk, [(t0 + .11 - .16 * v, k * (3 + w * v), 7.5 - 6 * v) for v in (0, .35, .7, 1)], [0, 0], [FLAME], bone, proud=.010, glow=.40)
        decal(s, trunk, [(t0 + .15, 0, 1), (t0 + .10, 0, 6), (t0 + .035, 0, 1)], [0, 0], [HOT], bone, proud=.009, glow=.5)
    for i, t in enumerate(spread(.14, .70, 5)):
        for a in both(*((18, 72) if i % 2 else (50, 92))):
            p, n, tangent = trunk.on(t, a + rng.uniform(-5, 5), .06)
            spike(s, p, p + (n - tangent * .8).normalized() * .090 * rng.uniform(.8, 1.2), .011, VIOLET, bone)
    # Eyes: two great lamps, two above them, four small ones round the sides.
    for x, y, z, r, sides in ((.044, .497, .303, .043, 12), (.031, .562, .272, .029, 10), (.093, .537, .258, .026, 8), (.113, .490, .225, .020, 8)):
        for k in (-1, 1):
            c = Vector((x * k, y, z))
            d = (c - Vector((0, .47, .16))).normalized()
            s.ball(c - d * r * .62, r * 1.30, INKY, bone, sides=10, rows=6, ao=.4)
            s.ball(c, r, RED, bone, sides=sides, rows=sides // 2, glow=.8, ao=0, fade=(.45, 1.15))
            s.ball(c + d * r * .55 + Vector((0, r * .42, 0)), r * .34, "#ffd9b0", bone, sides=5, rows=3, glow=1, ao=0)


def jaws(s):
    r = s.rig
    with s.side("LR"):
        a, b = r["chel.L"], r["fang.L"]
        s.limb([(a + Vector((-.004, .040, -.030)), (.042, .040)), (a + Vector((0, -.010, .035)), (.058, .056)), (a.lerp(b, .55) + Vector((.004, 0, .018)), (.058, .058)),
                (b + Vector((0, .010, .006)), (.046, .048)), (b + Vector((0, -.018, .004)), (.024, .028))],
               [DEEP, PURPLE, PURPLE, BLACK], "chel.L", sides=11, crease=70)
        s.limb([(a + Vector((.006, .005, .080)), (.013, .008)), (a.lerp(b, .5) + Vector((.008, .012, .074)), (.019, .010)), (b + Vector((.004, .030, .048)), (.010, .008))],
               FLAME, "chel.L", sides=5, glow=.40)
        for dx, dy, dz in ((.046, -.01, .06), (.052, -.06, .07), (.050, -.10, .09), (.000, -.04, .085)):
            p = a + Vector((dx, dy, dz))
            spike(s, p - Vector((dx * .3, 0, .01)), p + Vector((dx * .7, -.02, .045)), .010, VIOLET, "chel.L")
        # Fangs: long, curved, dipped in venom.
        s.limb([(b + Vector((0, .012, .006)), .031), (b + Vector((.006, -.040, .030)), .028), (b + Vector((.004, -.100, .036)), .021),
                (b + Vector((-.004, -.155, .018)), .012), (b + Vector((-.012, -.200, -.012)), .001)],
               [IVORY, IVORY, IVORY, mix(IVORY, "#7ec850", .65)], "fang.L", sides=8, crease=70, fade=(1.10, .85), glow=.35)
        # Feelers.
        c, d = r["palp.L"], r["palp2.L"]
        s.limb([(c, .026), (c.lerp(d, .3), .036), (c.lerp(d, .75), .031), (d, .025)], [BLACK, DEEP, PURPLE], "palp.L", sides=7, crease=60)
        s.ball(d, .030, BLACK, "palp2.L", sides=7, rows=5)
        tip = d + Vector((-.030, -.190, .110))
        s.limb([(d, .027), (d.lerp(tip, .4) + Vector((0, .012, .012)), .028), (d.lerp(tip, .72), .034), (tip, .010)], [PURPLE, BLACK, FLAME], "palp2.L", sides=7, crease=60)


# (how far along, radius, colour up to the next ring) for the three segments of a leg.
FEMUR = ((-.04, .030, BLACK), (.08, .044, BLACK), (.14, .052, DEEP), (.34, .070, DEEP), (.58, .063, PURPLE), (.79, .050, INKY), (.795, .042, BLACK), (.93, .036, BLACK), (1.0, .034, BLACK))
TIBIA = ((-.02, .030, BLACK), (.055, .049, FLAME), (.165, .061, INKY), (.175, .049, BLACK), (.26, .052, DEEP), (.50, .046, PURPLE), (.66, .046, INKY), (.67, .036, BLACK), (.93, .028, BLACK), (1.0, .024, BLACK))
TARSUS = ((-.02, .022, BLACK), (.08, .032, EMBER), (.19, .041, INKY), (.20, .031, BLACK), (.55, .023, BLACK), (1.0, .002, BLACK))


def legs(s, rng):
    r = s.rig
    up = Vector((0, 1, 0))
    with s.side("LR"):
        for i in FAN:
            a, b, c, d = (*(r[f"{n}{i}.L"] for n in ("femur", "tibia", "tarsus")), r.feet[f"L{i}"])
            thick = {1: 1.12, 2: 1.0, 3: 1.0, 4: 1.06}[i]
            for name, p, q, bow, rings, hairs in (("femur", a, b, .034, FEMUR, (.34, .54, .74)), ("tibia", b, c, .020, TIBIA, (.12, .32, .48, .66, .82)),
                                                  ("tarsus", c, d, -.014, TARSUS, (.13, .34))):
                axis = (q - p).normalized()
                rise = (up - axis * up.dot(axis)).normalized()
                on = lambda t: p.lerp(q, t) + rise * bow * sin(pi * min(1, max(0, t)))                      # noqa: E731,B023
                s.limb([(on(t), w * thick) for t, w, _ in rings], [col for _, _, col in rings[:-1]], f"{name}{i}.L", sides=8, crease=50, front=rise)
                for t in hairs:                         # bristles along the top of each segment
                    w = girth(rings, t) * thick
                    out = (rise + axis.cross(rise) * rng.uniform(-.8, .8)).normalized()
                    size = (.085 if name != "tarsus" else .055) * rng.uniform(.85, 1.2)
                    spike(s, on(t) + out * w * .8, on(t) + out * w * .8 + (out + axis * .75).normalized() * size, .0110, VIOLET, f"{name}{i}.L")
            out = Vector((b.x, 0, b.z)).normalized()
            s.ball(b, (.050 * thick, .056 * thick, .050 * thick), BLACK, f"tibia{i}.L", sides=8, rows=5)
            claw(s, b + up * .02, b + up * .125 + out * .060, .034 * thick, DEEP, f"tibia{i}.L", bend=out * -.010, sides=5)          # knee spur
            s.ball(c, .034 * thick, BLACK, f"tarsus{i}.L", sides=7, rows=4)
            s.ball(a, .050 * thick, DEEP, "body", sides=7, rows=4)


def girth(rings, t):
    """Radius of a leg segment at t."""
    for (t0, r0, _), (t1, r1, _) in zip(rings, rings[1:]):
        if t0 <= t <= t1:
            return r0 + (r1 - r0) * (t - t0) / (t1 - t0)
    return rings[-1][1]


# ------------------------------------------------------------------------- motion
def scuttle(rig, stride=2.2):
    """Two sets of four feet take turns; each foot stays exactly where it lands."""
    duty = .35
    land = {1: .27, 2: .38, 3: .40, 4: .48}

    def pose(t):
        q = {}
        for n in LEGS:
            i = int(n[1])
            phase = (.5 if (i + (n[0] == "R")) % 2 else 0) + .035 * (4 - i)
            up, fwd = planted(t - phase, duty=duty, front=land[i], travel=stride, lift=.20, peak=.45, snap=.4)
            q[n] = (-.05 - .10 * up, up, fwd)
        beat = cos(4 * pi * (t - .12))
        q["body"] = (.016 * wave(t, 1, .1), -.045 + .016 * beat, .0)
        q["body_r"] = (4 + 1.8 * beat, 3.5 * wave(t, 1, .05), 3.0 * wave(t, 1, .3))
        q["abdomen"] = (5 + 3.5 * cos(4 * pi * (t - .24)), -6 * wave(t, 1, .0), 3 * wave(t, 1, .2))
        q["chel"], q["fang"] = (-8, 6, 0), -14 + 5 * wave(t, 2)
        q["palp_L"], q["palp_R"] = -8 + 10 * wave(t, 2), -8 + 10 * wave(t, 2, .5)
        return solve(rig, q)
    return Clip(.66, pose, True, travel=stride)


def lurk(rig, ready):
    """Waits with its abdomen pulsing; taps one leg, then another, and works its fangs."""
    bump = lambda t, a, b: sin(pi * min(1, max(0, (t - a) / (b - a)))) ** 2              # noqa: E731

    def pose(t):
        q = {**REST, **ready}
        add = lambda key, *v: q.__setitem__(key, tuple(a + b for a, b in zip(q[key], v)))      # noqa: E731
        breath = wave(t, 2)
        add("body", .010 * wave(t), .008 * breath, 0)
        add("body_r", 1.2 * breath, 3.0 * wave(t, 1, .15), 1.0 * wave(t, 1, .4))
        add("abdomen", 3.5 * wave(t, 3) + 1.5 * breath, -4 * wave(t, 1, .1), 0)
        for n, taps in (("L1", ((.06, .14), (.14, .22))), ("R1", ((.52, .60), (.60, .68), (.68, .76))), ("R2", ((.24, .36),)), ("L3", ((.38, .48),)), ("L4", ((.80, .92),)), ("R4", ((.10, .20),))):
            for a, b in taps:
                add(n, 0, .24 * bump(t, a, b), .07 * bump(t, a, b) * (1 if n[1] < "3" else -1))
        twitch = max(bump(t, .30, .36), bump(t, .37, .43), bump(t, .84, .92))
        q["chel"], q["fang"] = (-10 * twitch, 7 * twitch, 0), -4 - 30 * twitch
        q["palp_L"], q["palp_R"] = 9 * wave(t, 5) * (.4 + .6 * bump(t, .4, .9)), 9 * wave(t, 5, .35) * (.4 + .6 * bump(t, .0, .6))
        return solve(rig, q)
    return Clip(3.2, pose, True)


def build():
    rig = skeleton()
    rng = Random(11)
    s = Sculpt(rig)
    abdomen(s, rng)
    thorax(s, rng)
    jaws(s)
    legs(s, rng)

    ready = dict(body=(0, 0, 0), body_r=(-3, 0, 0), abdomen=(4, 0, 0), L1=(0, 0, .02), R1=(0, 0, -.03))
    base = {**REST, **ready}

    coil = dict(body=(0, -.05, -.14), body_r=(6, 0, 0), abdomen=(12, 0, 0), chel=(-10, 4, 0), fang=-14.0, L1=(-.06, .10, -.10), R1=(-.06, .10, -.12))
    rear = dict(body=(0, .16, -.10), body_r=(-44, 0, 0), abdomen=(26, 0, 0), chel=(-34, 14, 0), fang=-62.0, palp=(-30, 18, 0),
                L1=(.06, 1.62, -.34), R1=(.06, 1.50, -.28), L2=(.04, .66, .24), R2=(.04, .54, .24), L3=(.03, 0, .10), R3=(.03, 0, .10), L4=(.04, 0, .06), R4=(.04, 0, .06))
    strike = dict(body=(0, -.03, .38), body_r=(15, 0, 0), abdomen=(-14, 0, 0), chel=(-16, 2, 0), fang=16.0, palp=(10, 10, 0),
                  L1=(.10, 0, .34), R1=(.10, 0, .30), L2=(.04, 0, .30), R2=(.04, 0, .26), L3=(0, 0, .10), R3=(0, 0, .10), L4=(-.02, 0, .10), R4=(-.02, 0, .10))
    chew = dict(strike, body=(0, -.05, .32), body_r=(17, 0, 0), chel=(-4, 0, 0), fang=26.0)
    attack = posed(solve, rig, .80, [(0, {}), (.12, coil), (.36, rear, "stop"), (.52, strike, "hit"), (.66, chew, "stop"), (1, {}, "stop")], base=base, impact=.52)

    cock = dict(body=(0, .04, -.20), body_r=(-20, 0, 0), abdomen=(10, 0, 0), chel=(-18, 8, 0), fang=-34.0, L1=(-.14, 1.16, -.34), R1=(-.14, 1.04, -.38),
                L2=(0, 0, .04), R2=(0, 0, .04))
    first = dict(body=(-.03, -.02, .20), body_r=(2, -10, 0), abdomen=(-4, 8, 0), chel=(-14, 6, 0), fang=-20.0, L1=(-.36, .20, .52), R1=(-.12, 1.12, -.16))
    second = dict(body=(.03, -.05, .32), body_r=(6, 11, 0), abdomen=(-8, -9, 0), chel=(-20, 6, 0), fang=-30.0, L1=(-.10, .62, .10), R1=(-.36, .14, .62))
    attack2 = posed(solve, rig, .68, [(0, {}), (.26, cock, "stop"), (.40, first, "hit"), (.53, second, "hit"), (.68, dict(second, body=(.02, -.04, .20)), "stop"), (1, {}, "stop")],
                    base=base, impact=.53)

    pull = {n: (-.10, 0, 0) for n in LEGS}
    flinch = dict(pull, body=(.02, -.13, -.12), body_r=(-9, 7, -9), abdomen=(-14, 9, 0), chel=(-20, 10, 0), fang=-40.0, palp=(-24, 14, 0),
                  L1=(-.12, .34, -.18), R1=(-.10, .18, -.14), L2=(-.10, .10, 0))
    hurt = posed(solve, rig, .36, [(0, {}), (.28, flinch, "stop"), (1, {}, "stop")], base=base)

    # Dead: kicked into the air, over on its back, then the legs draw in one last time.
    fold = lambda k, y=0.0: {n: (-(FAN[int(n[1])][1] * abs(sin(radians(FAN[int(n[1])][0]))) - .10) * k, y,                       # noqa: E731
                                 -(FAN[int(n[1])][1] * cos(radians(FAN[int(n[1])][0])) * .82) * k) for n in LEGS}
    kick = dict(fold(.12, .16), body=(0, .27, 0), body_r=(-10, 0, 40), abdomen=(-8, 0, 0), fang=-50.0, chel=(-20, 10, 0), free=.65)
    over = dict(fold(.10, .05), body=(-.03, .30, 0), body_r=(-4, 10, 125), abdomen=(-4, 0, 0), fang=-50.0, chel=(-20, 10, 0), free=1.0, curl=.10)
    back = dict(fold(.30), body=(-.05, -.065, 0), body_r=(-3, 14, 180), abdomen=(3, 0, 0), fang=-36.0, chel=(-14, 8, 0), free=1.0, curl=.62)
    still = dict(fold(1.0), body=(-.05, -.075, 0), body_r=(-3, 16, 184), abdomen=(3, 0, 0), fang=10.0, chel=(-4, 4, 0), palp=(26, -10, 0), free=1.0, curl=1.0)
    dead = posed(solve, rig, 1.15, [(0, {}), (.16, kick), (.32, over), (.46, back, "hit"), (.56, dict(back, **fold(.12), body=(-.05, -.02, 0))), (.78, still, "stop"),
                                    (.84, dict(still, **fold(.84))), (.90, still, "stop"), (1, still, "stop")], base=base)
    return dict(sculpt=s, height=.85, stride=2.2, ao=dict(ao_reach=.20, ao_strength=.60), clips={
        "idle": lurk(rig, ready), "walk": scuttle(rig), "attack": attack, "attack2": attack2, "hurt": hurt, "dead": dead,
    })
