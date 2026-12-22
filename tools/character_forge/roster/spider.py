"""Giant hunting spider: umber and grey-black, dusty chevrons down a lumpy abdomen, banded bristling legs, one of them grown back short."""
from math import asin, cos, degrees, pi, radians, sin
from random import Random

from mathutils import Vector

from kit import M, Sculpt, mix, rough, smoothstep, tint
from rig import Clip, Poser, Rig, use, wave
from roster._beasts import Trunk, bristle, claw, flesh, lock, planted, posed, spread

UMBER, SOOT, DUST, HAIR = M.fur("#4a3525"), M.fur("#1b1512"), M.fur("#d2b588"), M.fur("#a68b66")
SHELL, SHELL_DARK, SHELL_PALE = M.leather("#4b382a"), M.leather("#1d1613"), M.leather("#a58f6f")
CRACK, FANG, EYE, WEB = M.leather("#0d0a08"), M.plain("#1a100d"), M.plain("#060606"), M.plain("#c4c0b2")
LEGS = [f"{s}{i}" for i in (1, 2, 3, 4) for s in "LR"]
# Per leg, front to back: direction in degrees (0 ahead, 90 to its side), foot distance, knee height.
FAN = {1: (33, 1.00, .74), 2: (68, .95, .76), 3: (106, .94, .75), 4: (147, 1.04, .73)}
STUNTED = "R2"          # lost once and grown back: shorter and thinner than the others

# Pose keys. Feet (L1 .. R4) are (out, up, fwd) from where they stand at rest.
# free: 1 = feet move with the body instead of standing on the ground. curl: 1 = legs fold in over the belly.
REST = dict(body=(0, 0, 0), body_r=(0, 0, 0), abdomen=(0, 0, 0), chel=(0, 0, 0), fang=0.0, palp=(0, 0, 0), palp_L=0.0, palp_R=0.0,
            free=0.0, curl=0.0, **{n: (0, 0, 0) for n in LEGS})


def skeleton():
    j = {"root": (None, (0, 0, 0)), "body": ("root", (0, .45, 0)), "abdomen": ("body", (0, .50, -.17))}
    feet = {}
    for s, k in ((".L", 1), (".R", -1)):
        j["chel" + s] = ("body", (.052 * k, .45, .245))
        j["fang" + s] = ("chel" + s, (.060 * k, .300, .355))
        j["palp" + s] = ("body", (.125 * k, .425, .215))
        j["palp2" + s] = ("palp" + s, (.190 * k, .480, .385))
        for i, (angle, far, high) in FAN.items():
            if s[1] + str(i) == STUNTED:
                far, high = far * .86, high * .92
            x, z = sin(radians(angle)), cos(radians(angle))
            for name, parent, r, y in (("femur", "body", .155, .425), ("tibia", "femur", far * .50, high - .035), ("tarsus", "tibia", far - .15, .300)):
                j[f"{name}{i}{s}"] = (parent if parent == "body" else f"{parent}{i}{s}", (x * r * k, y, z * r + .03))
            feet[s[1] + str(i)] = Vector((x * far * k, 0, z * far + .03))
    rig = use(Rig(j))
    rig.feet = feet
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
def strand(s, a, b, sag, bone):
    """A thread of old web hanging between two points, with a loose end under it."""
    a, b, mid = Vector(a), Vector(b), (Vector(a) + Vector(b)) / 2 - Vector((0, sag, 0))
    s.tube([a, a.lerp(mid, .6) - Vector((0, sag * .12, 0)), mid, b.lerp(mid, .6) - Vector((0, sag * .12, 0)), b], .0024, WEB, bone, sides=3, per=2, dirt=.6)
    s.tube([mid, mid + Vector((.006, -sag * .4, .008)), mid + Vector((-.004, -sag * .9, .002))], [.0026, .0045, .0010], WEB, bone, sides=3, per=2, dirt=.6)


def hairs(s, trunk, spots, bone, rng, *, color=HAIR, length=.07, radius=.0034, lean=.8, back=-1):
    """Single stiff hairs. spots: (z, angle)."""
    for z, a in spots:
        p, n, tangent = trunk.on(trunk.t(z), a + rng.uniform(-9, 9), .04)
        bristle(s, p, n * lean + tangent * back + n.cross(tangent) * rng.uniform(-.3, .3), n, length * rng.uniform(.6, 1.35), radius,
                tint(color, rng.uniform(.55, 1.15)), bone)


def abdomen(s, rng):
    bone = "abdomen"
    trunk = Trunk([((0, .520, -.905), .018, .018, .018), ((0, .535, -.875), .080, .070, .065), ((0, .560, -.800), .165, .150, .140),
                   ((0, .585, -.680), .235, .215, .200), ((0, .595, -.540), .262, .240, .220), ((0, .575, -.395), .232, .218, .190),
                   ((0, .540, -.270), .160, .152, .130), ((0, .505, -.165), .070, .065, .065)], per=4)

    def pit(p):
        """Four pairs of dimples where the muscles pull on the hide."""
        return max(smoothstep(.030, .008, (Vector((abs(p[0]), 0, p[2])) - Vector((x, 0, z))).length) for x, z in ((.060, -.40), (.072, -.49), (.066, -.59), (.052, -.69))) * (p[1] > .6)

    def marks(p, c=None):
        """A dark heart stripe edged in dust, then broken chevrons to the tail; speckled flanks, sooty belly."""
        z, a = trunk.where(p)
        n = rough(p, .07, 3.0)
        a = abs(a) + 9 * n
        c = mix(mix(UMBER, SOOT, .55 + .35 * n), SOOT, smoothstep(105, 140, a))
        ring = ((-z - .47 + .0014 * a) / .112) % 1
        rows = smoothstep(.34, .18, abs(ring - .5)) * smoothstep(-.46, -.50, z) * smoothstep(66, 46, a)
        heart = .8 * smoothstep(13, 4, abs(a - 24)) * smoothstep(-.52, -.47, z)
        fleck = .50 * smoothstep(.45, .75, rough(p, .030, 8.0)) * smoothstep(55, 70, a) * smoothstep(120, 100, a)
        return tint(mix(c, DUST, .90 * max(rows, heart, fleck) * (.80 + .20 * n)), 1 - .75 * pit(p))
    trunk.mesh(s, UMBER, bone, sides=32, paint=marks, grain="z", dirt=1.2,
               shape=lambda p, a: 1 + .075 * rough(p, .16, 6.0) - .06 * pit(p) - .05 * smoothstep(.05, .0, abs(p.z + .60 - .02 * sin(a / 20))) * smoothstep(70, 100, abs(a)))
    for z in spread(-.86, -.24, 14):
        hairs(s, trunk, [(z, 360 / 15 * (k + .5 * (int(z * 100) % 2))) for k in range(15)], bone, rng, length=.105 - .05 * (z + .86), color=HAIR)
    # An old split in the hide, healed into a pale ridge.
    flesh(s, [(*(trunk.on(trunk.t(z), a, -.012)[0]), r, r) for z, a, r in ((-.70, -34, .001), (-.65, -44, .008), (-.58, -50, .011), (-.51, -60, .008), (-.46, -64, .001))], SHELL_PALE, bone, sides=5)
    for k in (-1, 1):                       # spinnerets
        flesh(s, [(.022 * k, .515, -.870, .020, .020), (.030 * k, .492, -.925, .016, .016), (.036 * k, .484, -.965, .006, .006)], UMBER, bone, sides=6)
        flesh(s, [(.010 * k, .500, -.870, .014, .014), (.012 * k, .474, -.905, .010, .010), (.013 * k, .462, -.925, .004, .004)], SOOT, bone, sides=5)
    # Old web clinging to it, loose ends trailing.
    for path in (((-.80, 60), (-.70, 25), (-.58, -12), (-.44, -40), (-.33, -85)), ((-.84, -70), (-.72, -30), (-.55, 14), (-.40, 58), (-.36, 100)), ((-.62, -95), (-.60, -50), (-.66, 0), (-.63, 50), (-.55, 100))):
        s.tube([trunk.on(trunk.t(z), a, -.045 if i % 2 else -.015)[0] for i, (z, a) in enumerate(path)], .0028, WEB, bone, sides=3, per=3, dirt=.6)
    for (z0, a0), (z1, a1), sag in (((-.72, 95), (-.48, 105), .10), ((-.66, 100), (-.56, 110), .14), ((-.60, -100), (-.36, -95), .09), ((-.80, -90), (-.62, -105), .12)):
        strand(s, trunk.on(trunk.t(z0), a0)[0], trunk.on(trunk.t(z1), a1)[0], sag, bone)


def thorax(s, rng):
    bone = "body"
    trunk = Trunk([((0, .478, -.205), .035, .028, .035), ((0, .466, -.175), .095, .055, .060), ((0, .455, -.100), .152, .088, .075),
                   ((0, .450, .000), .176, .104, .080), ((0, .452, .090), .158, .112, .080), ((0, .462, .170), .122, .116, .085),
                   ((0, .470, .235), .104, .112, .085), ((0, .474, .285), .086, .092, .075), ((0, .472, .312), .052, .050, .050)], per=3)

    def shield(p, c=None):
        n = rough(p, .05, 2.0)
        x = abs(p[0])
        c = mix(SHELL, SHELL_DARK, .35 + .35 * n)
        c = mix(c, SHELL_PALE, .75 * smoothstep(.034, .016, x + .008 * n) * smoothstep(.47, .50, p[1]))       # pale stripe down the middle
        c = mix(c, SHELL_PALE, .55 * smoothstep(.022, .006, abs(x - .135 + .4 * abs(p[2]) ** 1.5)) * smoothstep(.45, .47, p[1]))
        return mix(c, SHELL_DARK, smoothstep(.45, .42, p[1]))
    trunk.mesh(s, SHELL, bone, sides=24, paint=shield, shape=lambda p, a: 1 + .035 * rough(p, .06, 4.0))
    # The pit in the middle of the shield and the furrows that run out from it.
    middle = -.045
    s.ball(trunk.on(trunk.t(middle), 0)[0], (.007, .005, .022), CRACK, bone, sides=6, rows=4)
    for a in (28, 60, 92, 124, 155):
        for k in (-1, 1):
            path = []
            for f, w in ((.10, .002), (.35, .0055), (.65, .0060), (.88, .0045), (1, .001)):
                x, z = .150 * f * sin(radians(a)), middle + .150 * f * cos(radians(a)) * (1.25 if a < 90 else .85)
                side, top = trunk.frame(trunk.t(z))[4][:2]
                p = trunk.on(trunk.t(z), degrees(asin(min(.97, x / side))) * k, .022)[0]
                path.append((*p, w * 1.3, w))
            flesh(s, path, CRACK, bone, sides=4, per=1, front=(0, 1, 0), dirt=0)
    hairs(s, trunk, [(z, a) for z in spread(-.16, .25, 9) for a in (-100, -80, -58, -34, 34, 58, 80, 100)], bone, rng, length=.055, back=-.8)
    hairs(s, trunk, [(z, a) for z in (.19, .23, .27) for a in (-20, 0, 20, 100, -100)], bone, rng, length=.06, back=.7, color=DUST)
    # Eyes the way a wolf spider has them: two big ones ahead, two on the crown, four small in a row beneath.
    for z, a, r, big in ((.287, 24, .0230, True), (.220, 30, .0165, False), (.300, 62, .0100, False), (.312, 128, .0090, False)):
        for k in (-1, 1):
            p, n, _ = trunk.on(trunk.t(z), a * k)
            n = (n + Vector((0, 0, .9))).normalized()
            s.ball(p - n * r * .55, r * 1.22, SHELL_DARK, bone, sides=9, rows=5)
            s.ball(p, r, EYE, bone, sides=10 if big else 7, rows=6 if big else 4, dirt=0, ao=.3)
            s.ball(p + n * r * .80 + Vector((.12 * r, .42 * r, 0)), r * .16, M.plain("#9aa0a0"), bone, sides=6, rows=4, glow=.6, ao=0, dirt=0)
    # Coxae: the stubby first joints that carry the legs.
    for n in LEGS:
        a = s.rig[f"femur{n[1]}.{n[0]}"]
        d = Vector((a.x, 0, a.z - .03)).normalized()
        flesh(s, [(*(a - d * .085 - Vector((0, .010, 0))), .040, .040), (*(a - d * .030), .049, .046), (*(a + d * .012), .044, .040)], SHELL, bone, sides=7, per=1,
              paint=lambda p, c: mix(c, SHELL_DARK, .5 + .3 * rough(p, .04)))


def jaws(s, rng):
    r = s.rig
    for side, k in ((".L", 1), (".R", -1)):
        a, b = r["chel" + side], r["fang" + side]
        rows = [(a + Vector((-.004 * k, .045, -.035)), .040, .042), (a + Vector((0, .005, .038)), .053, .056), (a.lerp(b, .45) + Vector((.004 * k, .004, .030)), .056, .060),
                (a.lerp(b, .80) + Vector((.002 * k, .0, .014)), .050, .054), (b + Vector((0, -.004, .004)), .034, .038), (b + Vector((0, -.018, .0)), .018, .020)]
        flesh(s, [(*p, u, v) for p, u, v in rows], UMBER, "chel" + side, sides=11, grain="y",
              paint=lambda p, c: mix(mix(c, SOOT, .35 + .4 * rough(p, .04, 5.0)), DUST, .55 * smoothstep(.012, .0, abs(abs(p[0]) - .062)) * smoothstep(.32, .38, p[1])))
        for i in range(34):                 # shaggy, longest where the fangs hinge
            f, g = (i + .5) / 34, 2.4 * i
            q = rows[0][0].lerp(rows[4][0], .12 + .86 * f) + Vector((0, 0, .030 * sin(pi * f)))
            n = Vector((cos(g) * .9, .1, max(-.3, sin(g)))).normalized()
            lock(s, q + n * (.050 - .012 * f * f), Vector((n.x * .5, -1, n.z * .5 + .15)), n, rng.uniform(.045, .075) * (.8 + .5 * f), .011, mix(UMBER, DUST, rng.uniform(0, .6)), "chel" + side, tip=SOOT)
        flesh(s, [(*(b + Vector((x * k, y, z))), w, w) for x, y, z, w in ((0, .010, .006, .023), (.004, -.040, .028, .0215), (.002, -.090, .032, .0165), (-.006, -.132, .016, .0105), (-.016, -.162, -.012, .001))],
              FANG, "fang" + side, sides=8, dirt=0, paint=lambda p, c, b=b: mix(c, M.plain("#4a2416"), .8 * smoothstep(-.05, .0, p[1] - b.y)))
        # Feelers: short legs that never stand on the ground.
        c, d = r["palp" + side], r["palp2" + side]
        tip = d + Vector((-.026 * k, -.165, .120))
        limb(s, "palp" + side, c, d, .018, ((0, .022), (.15, .029), (.6, .028), (.9, .023), (1, .022)), rng, 10, .040)
        limb(s, "palp2" + side, d, tip, .016, ((-.03, .018), (.1, .025), (.4, .022), (.62, .026), (.88, .022), (1, .006)), rng, 14, .045)


def limb(s, bone, p, q, bow, rings, rng, count, length, *, bands=(0, 1), thick=1.0):
    """One segment of a leg from p to q, arched upwards by bow, pale at the joints in ``bands``, bristling all round."""
    axis = (q - p).normalized()
    rise = (Vector((0, 1, 0)) - axis * axis.y).normalized()
    side = axis.cross(rise)
    on = lambda t: p.lerp(q, t) + rise * bow * sin(pi * min(1, max(0, t)))                      # noqa: E731

    def girth(t):
        for (t0, r0), (t1, r1) in zip(rings, rings[1:]):
            if t <= t1:
                return (r0 + (r1 - r0) * (t - t0) / (t1 - t0)) * thick
        return rings[-1][1] * thick

    def paint(v, c):
        t = (Vector(v) - p).dot(axis) / (q - p).length
        n = rough(v, .05, 7.0)
        pale = max([smoothstep(.17, .08, abs(t - b) + .03 * n) for b in bands] + [0])
        return mix(mix(UMBER, SOOT, .55 + .35 * n), DUST, .85 * pale)
    s.limb([(on(t), girth(t)) for t, _ in rings], UMBER, bone, sides=8, crease=80, front=rise, paint=paint, grain="xyz"[max(range(3), key=lambda i: abs(axis[i]))], ao=.8)
    for i in range(count):
        t, a = (i + rng.uniform(.2, .8)) / count * .96, 2.4 * i
        n = rise * cos(a) + side * sin(a)
        bristle(s, on(t) + n * girth(t) * .85, n * .75 + axis * .8, n, length * rng.uniform(.55, 1.3) * (1.25 if cos(a) > .3 else 1), .0034 * thick,
                tint(HAIR, rng.uniform(.5, 1.15)), bone)


# (how far along, radius) for the three jointed segments of a leg. The knee is the first part of the second, the foot the end of the third.
FEMUR = ((-.04, .030), (.05, .043), (.16, .053), (.40, .057), (.70, .049), (.90, .038), (1.0, .036))
TIBIA = ((-.05, .016), (.03, .040), (.08, .043), (.16, .042), (.24, .034), (.36, .039), (.60, .036), (.86, .028), (1.0, .025))
TARSUS = ((-.05, .012), (.03, .025), (.08, .027), (.30, .022), (.56, .017), (.64, .019), (.86, .014), (.97, .008))


def legs(s, rng):
    r = s.rig
    for n in LEGS:
        name = f"{n[1]}.{n[0]}"
        a, b, c, d = r["femur" + name], r["tibia" + name], r["tarsus" + name], r.feet[n]
        thick = .80 if n == STUNTED else {1: 1.10, 2: 1.0, 3: .98, 4: 1.06}[int(n[1])] * rng.uniform(.96, 1.04)
        limb(s, "femur" + name, a, b, .034, FEMUR, rng, 28, .080, bands=(1.0,), thick=thick)
        limb(s, "tibia" + name, b, c, .020, TIBIA, rng, 36, .070, bands=(.0, .27, 1.0), thick=thick)
        limb(s, "tarsus" + name, c, d, -.014, TARSUS, rng, 24, .045, bands=(.0, .62), thick=thick)
        out = Vector((d.x, 0, d.z)).normalized()
        for k in (-1, 1):                   # two hooks to hold on with
            claw(s, d + Vector((0, .016, 0)), d + out * .030 + out.cross(Vector((0, 1, 0))) * .010 * k + Vector((0, .001, 0)), .006, FANG, "tarsus" + name, bend=(0, .010, 0), sides=4)
    # A rag of old web dragging from one hind leg.
    p, q = r["tibia4.L"], r["tarsus4.L"]
    for f, g, sag in ((.10, .55, .10), (.25, .45, .07), (.40, .85, .09)):
        strand(s, p.lerp(q, f), p.lerp(q, g), sag, "tibia4.L")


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
    jaws(s, rng)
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
    fold = lambda k, y=0.0: {n: (-(abs(f.x) - .10) * k, y, -(f.z - .03) * .82 * k) for n, f in rig.feet.items()}                # noqa: E731
    kick = dict(fold(.12, .16), body=(0, .27, 0), body_r=(-10, 0, 40), abdomen=(-8, 0, 0), fang=-50.0, chel=(-20, 10, 0), free=.65)
    over = dict(fold(.10, .05), body=(-.03, .30, 0), body_r=(-4, 10, 125), abdomen=(-4, 0, 0), fang=-50.0, chel=(-20, 10, 0), free=1.0, curl=.10)
    back = dict(fold(.30), body=(-.05, -.040, 0), body_r=(-3, 14, 180), abdomen=(-7, 0, 0), fang=-36.0, chel=(-14, 8, 0), free=1.0, curl=.62)
    still = dict(fold(1.0), body=(-.05, -.050, 0), body_r=(-3, 16, 184), abdomen=(-7, 0, 0), fang=10.0, chel=(-4, 4, 0), palp=(26, -10, 0), free=1.0, curl=1.0)
    dead = posed(solve, rig, 1.15, [(0, {}), (.16, kick), (.32, over), (.46, back, "hit"), (.56, dict(back, **fold(.12), body=(-.05, .0, 0))), (.78, still, "stop"),
                                    (.84, dict(still, **fold(.84))), (.90, still, "stop"), (1, still, "stop")], base=base)
    return dict(sculpt=s, height=.85, stride=2.2, ao=dict(ao_reach=.20, ao_strength=.60), clips={
        "idle": lurk(rig, ready), "walk": scuttle(rig), "attack": attack, "attack2": attack2, "hurt": hurt, "dead": dead,
    })
