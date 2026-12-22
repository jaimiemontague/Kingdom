"""Cleric: a weathered forest healer, half hermit. Antlers lashed to a hide cowl, a mantle of moss, dead leaves and pelt
scraps, a sage-teal wool robe with a stained linen apron, remedies on the belt, and a living branch that cradles a rough green stone."""
from math import cos, degrees, pi, radians, sin
from random import Random

from mathutils import Matrix, Vector
import numpy as np

from body import ARM, LEG, along, belt, boot, hand, head, head_space, neck, pouch, torso
from kit import M, Sculpt, mix, ragged, rough, smoothstep, tint
from rig import Humanoid, chain, hurt, idle, keys, run, skirt, solve
from roster._mystics import around, drape, fist, hoops, motes, open_hand, reach, refine, settle, shoulder_cloth, swirl

WOOL, DEEP_WOOL, LINEN, THREAD = M.cloth("#9cc3a7"), M.cloth("#5f7d6b"), M.cloth("#d8c8a2"), M.cloth("#5a3324")
HIDE, STRAP, CORD, DARK = M.leather("#7d5a3c"), M.leather("#3f2b1e"), M.cloth("#a08a62"), M.plain("#15100c")
SKIN, SOIL, CLAY = M.skin("#b88a68"), "#33251a", "#f4deaa"
ANTLER, TIP, WOODEN, BARK = M.bone("#a08059"), M.bone("#f0e2c0"), M.wood("#6d4a2f"), M.wood("#6a563f")
JADE, JADE_LIGHT, DEEP_JADE, POT = "#57b083", "#b2ebc0", "#2a6e50", M.bone("#8a5a40")
MOSS, LICHEN = [M.fur(c) for c in ("#7f7b50", "#948c60", "#686a42")], [M.bone(c) for c in ("#a3a07c", "#b3ab88")]
LEAVES = [M.leather(c) for c in ("#9c7645", "#b89358", "#7d5c3c", "#948552", "#9a6440")]
PELT = [M.fur(c) for c in ("#8a7051", "#a99069", "#6b563f")]
HEM = .12
SKIRT = dict(top=.90, hem=HEM, waist=.140, flare=.250, margin=.034)          # the outermost skirt, for the cloth to clear the legs


def build():
    rig = Humanoid(shoulders=.98, arm=1.03, torso=1.03, neck=1.05)
    rig.stance = dict(
        hips=(0, -.010, 0), hips_r=(0, 5, 0), spine=(1, 0, 0), chest=(0, 2, 0), head=(0, -4, 0),
        arm_R=(.42, -.38, .52), elbow_R=(.8, -.6, -.7), aim_R=(.04, 1, .02), edge_R=(-.2, -.1, 1),
        arm_L=(-.06, -.34, .47), elbow_L=(1, -.7, -.1), aim_L=(0, 1, .12), edge_L=(-1, .18, -.12),
        foot_L=(.01, 0, .02), foot_R=(.01, 0, -.02), splay_L=14, splay_R=18)
    s = Sculpt(rig)
    r = rig
    r.add("lids", "head", r["head"] + Vector((0, .125, .07)))

    torso(s, WOOL, chest=.172, waist=.146, depth=.118)
    neck(s, SKIN, .050)
    with s.side("LR"):
        s.limb([(along(r, LEG, t), .050) for t in (1.2, 1.5, 1.9)], M.cloth("#6a5c48"), "shin.L", sides=8)
    boot(s, HIDE, top=.21, shaft=.058, width=.054)
    _robe(s, r)
    _arms(s, r)
    _belt(s, r)
    _mantle(s, r)
    _head(s, r)

    ready = solve(rig, {})
    grip = fist(ready)
    lean = Vector((-.04, 1, .02)).normalized()
    _staff(s, below=grip.y / lean.y)
    return dict(sculpt=s, height=rig.height + .03, stride=2.9, clips=_clips(rig, grip, lean))


# ------------------------------------------------------------------------- cloth
def _skirt(r, a, t, out=0.0):
    """A point on the robe below the belt: ``a`` round from the front, ``t`` from waist (0) to hem (1)."""
    k, top = t ** .82, r["hips"].y + .06
    fold = 1 + smoothstep(.06, .8, t) * (.050 * cos(7 * a + .6) + .030 * cos(12 * a + 2) + .020 * cos(3 * a))
    return Vector((((.150 + .108 * k) * fold + out) * sin(a) + 1e-5, top + (HEM - top) * t, ((.130 + .118 * k) * fold + out) * cos(a)))


def _stitch(s, p, q, color, bone, w=.0036):
    s.limb([(p, w), (q, w * .8)], color, bone, sides=3, ao=.4)


def _robe(s, r):
    n, h = r["neck"].y, r["hips"].y

    def loop(t, out=0.0):
        torn = lambda a: .115 * ragged(a / (2 * pi) + .5, 19, 1.3) * smoothstep(.70, 1, t)           # noqa: E731
        return around(40, lambda a: _skirt(r, a, t, out) + Vector((0, torn(a), 0)))
    ts = [0, .06, .15, .26, .38, .50, .62, .73, .83, .92, 1]
    rings = [loop(t) for t in ts] + [loop(.985, -.012), loop(.72, -.014), loop(.40, -.014)]

    def worn(p, c):
        c = mix(c, DEEP_WOOL, .50 * smoothstep(.50, .10, p[1] + .10 * rough(p, .14)))
        return mix(c, "#8a8458", .28 * smoothstep(.15, .7, rough(p, .16, 2)))
    hoops(s, rings, [WOOL, DEEP_WOOL, DARK], skirt(), colors=lambda j, k: 0 if j < len(ts) - 1 else 1, cap=(True, True), paint=worn, dent=(.005, .09), fade=(.90, 1.06), dirt=.8)

    # Mends: odd cloth sewn over the worst holes, with big plain stitches.
    for a0, a1, t0, t1, c in ((.95, 1.45, .50, .70, M.cloth("#8a7650")), (-1.62, -1.28, .66, .84, M.cloth("#6f7f86")), (2.6, 3.0, .74, .90, M.cloth("#8a7650"))):
        spot = lambda u, v, o=.008: _skirt(r, a0 + (a1 - a0) * u + .05 * v, t0 + (t1 - t0) * v + .03 * u, o)              # noqa: E731,B023
        s.sheet(spot, 3, 3, .006, c, skirt())
        for i in range(4):
            u = (i + .5) / 4
            for a, b in (((u, -.07), (u + .04, .10)), ((u, .90), (u - .03, 1.08)), ((-.08, u), (.12, u + .04)), ((.88, u), (1.08, u))):
                _stitch(s, spot(*a, .011), spot(*b, .013), THREAD, skirt())

    # A healer's apron: a bib under the mantle, then a long panel over the skirt, wiped with herbs and soil.
    def stained(p, c):
        c = mix(c, "#7a7444", .42 * smoothstep(.05, .75, rough(p, .07, 3)))
        c = mix(c, "#7a5534", .40 * smoothstep(.20, .85, rough(p, .05, 5)))
        return tint(c, .92 + .12 * rough(p, .03))
    s.sheet(lambda u, v: ((u - .5) * (.17 + .02 * v), n - .10 + (h + .06 - n + .10) * v, .146 - .018 * v - .9 * (u - .5) ** 2 * .10 + .004 * sin(9 * u + 5 * v)),
            6, 4, .010, LINEN, chain("hips", "spine", "chest", soft=.06), paint=stained)

    def panel(u, v, out=.014):
        t = .02 + v * (.80 - .12 * ragged(u, 5, 4.2) * smoothstep(.8, 1, v))
        return _skirt(r, (u - .5) * (.215 + .02 * v) / (.130 + .118 * t ** .82), t, out + .004 * sin(11 * u + 3) * v)
    s.sheet(panel, 11, 11, .010, LINEN, skirt(), paint=stained, dirt=.9)
    marks = [((.50, .93), (.50, .84)), ((.505, .81), (.495, .72)), ((.495, .69), (.505, .60)), ((.505, .57), (.50, .48)), ((.50, .45), (.50, .37))]     # a tree, root to crown
    for k in (-1, 1):
        marks += [((.5 + k * a, b), (.5 + k * c, d)) for a, b, c, d in ((.05, .90, .15, .96), (.19, .965, .29, .955), (.04, .70, .14, .64), (.17, .62, .25, .55), (.27, .52, .29, .45),
                                                                       (.04, .55, .13, .48), (.155, .46, .20, .39), (.03, .41, .10, .33))]
        marks += [((.5 + k * .43, .10 + .11 * i), (.5 + k * .43, .155 + .11 * i + .008 * (i % 3))) for i in range(8)]
    for a, b in marks:
        _stitch(s, panel(*a, .021), panel(*b, .021), THREAD, skirt(), .0042)


def _arms(s, r):
    """Wide wool sleeves shoved up to the elbow, linen wound round the forearms, soil-dark hands."""
    cuff = [(.02, .056), (.18, .070), (.40, .069), (.62, .067), (.82, .073), (.98, .079), (1.10, .080), (1.20, .076), (1.27, .071)]
    with s.side("LR"):
        s.limb([(along(r, ARM, t), w) for t, w in cuff], WOOL, chain(*ARM, soft=.045), sides=14, shape=lambda a, t: 1 + .06 * cos(5 * a + 9 * t) + .035 * cos(9 * a - 14 * t),
               dent=(.007, .06), cap_color=DARK)
        s.limb([(along(r, ARM, t), w) for t, w in ((1.20, .068), (1.21, .080), (1.27, .083), (1.32, .076), (1.325, .053))], tint(WOOL, .86), "forearm.L", sides=14,
               shape=lambda a, t: 1 + .05 * cos(4 * a + 1), dent=(.004, .03), cap_color=DARK)
        turns, rows = 5, 15
        s.limb([(along(r, ARM, 1.28 + .70 * i / rows), .046 - .010 * i / rows) for i in range(rows + 1)], LINEN, chain("forearm.L", "hand.L", soft=.02), sides=10, crease=30,
               shape=lambda a, t: 1.10 - .16 * ((a / (2 * pi) + t * turns) % 1), paint=lambda p, c: mix(c, "#5b4630", .55 * smoothstep(-.1, .7, rough(p, .04))), dirt=1.3)
    for which, a, b in (("L", 1.60, .050), ("R", 1.78, .046)):        # loose ends
        with s.side(which):
            q = along(r, ARM, a)
            s.limb([(q + Vector((b * .75, .01, .02)), (.011, .003)), (q + Vector((b * 1.15, -.035, .03)), (.012, .003)), (q + Vector((b * .95, -.085, .022)), (.009, .002))], LINEN, "forearm.L", sides=4)
    first = len(s.parts)
    hand(s, SKIN, "R", size=.98)
    open_hand(s, SKIN, "L", size=1.0, curl=.55, spread=.5)
    out = lambda p: (Vector((abs(p[0]), p[1], p[2])) - r["hand.L"]).dot(r.arm_dir)                      # noqa: E731
    _repaint(s.parts[first:], lambda p, c: mix(c, SOIL, .40 * smoothstep(.06, .16, out(p)) + .40 * smoothstep(0, .7, rough(p, .04))))


def _repaint(parts, fn):
    """fn(point, colour) -> colour over ready-made parts whose makers take no ``paint``."""
    for part in parts:
        part["cols"] = np.array([tuple(fn(part["pos"][v], tuple(c))) for v, c in zip(part["corners"], part["cols"])])


def _belt(s, r):
    h, bone = r["hips"].y, skirt()

    def hung(deg, y, out=.0):
        a = radians(deg)
        return dict(pos=_skirt(r, a, (h + .06 - y) / (h + .06 - HEM), out), rot=(0, deg, 0))
    belt(s, STRAP, y=h + .035, size=(.166, .150), height=.050, buckle="#7d6238")
    for i, dy in enumerate((.004, -.016)):
        s.ring((0, h + .036 + dy, .004), (.180, .164), .0065, CORD, "hips", rot=(1.5 - 3 * i, 0, 2 - 3 * i), sides=18, tube=4)
    for x, ln in ((-.030, .15), (-.046, .19)):
        s.tube([(x, h + .03, .176), (x - .008, h - .03, .186), (x - .004, h + .02 - ln, .190), (x - .012, h + .03 - ln - .04, .198)], [.006, .006, .006, .008], CORD, bone, per=2, sides=4)

    # Remedies: stoppered clay bottles in cord slings.
    def bottle(at, size, color):
        with s.at(**at, scale=size):
            s.lathe([(.020, -.062), (.040, -.054), (.052, -.020), (.050, .010), (.030, .034), (.019, .044), (.020, .056), (.025, .062)], color, bone, sides=10, dent=(.003, .04), dirt=1.3)
            s.lathe([(.015, .058), (.017, .074), (.012, .080)], M.wood("#8f7146"), bone, sides=7)
            s.ring((0, .040, 0), .026, .0055, CORD, bone, sides=8, tube=3)
            for a in (.3, 1.9, 5.2):
                s.limb([((.026 * sin(a), .040, .026 * cos(a)), .004), ((.056 * sin(a + .3), -.008, .056 * cos(a + .3)), .004), ((.030 * sin(a + .5), -.062, .030 * cos(a + .5)), .004)], CORD, bone, sides=3)
            s.limb([((0, .040, .022), .005), ((0, .130, -.008), .005)], CORD, bone, sides=4)
    bottle(hung(54, h - .095, .050), 1.05, POT)
    bottle(hung(33, h - .070, .042), .72, M.bone("#85806a"))

    # Bunches of drying herbs, hung heads down.
    rng = Random(4)
    for deg, y, bloom, green in ((-58, h + .005, M.fur("#84789a"), M.fur("#6f6d42")), (-78, h + .010, M.fur("#b59a52"), M.fur("#7c6f42"))):
        with s.at(**hung(deg, y, .030)):
            s.ring((0, -.045, .004), (.017, .015), .006, CORD, bone, sides=8, tube=4)
            for i in range(6):
                a, w, ln = i * 2.4, .010 + .030 * (i / 6) ** .5, rng.uniform(.17, .23)
                x, z = sin(a), cos(a) * .7 + .25
                s.limb([((x * w * .7, .0, z * w * .6), .0030), ((x * .010, -.045, z * .010), .0030), ((x * w * 1.1, -ln * .72, z * w), .0032)], green, bone, sides=3)
                s.limb([((x * w * 1.0, -ln * .62, z * w), .004), ((x * w * 1.25, -ln * .80, z * w * 1.1), .0105), ((x * w * 1.4, -ln, z * w * 1.1), .002)], bloom, bone, sides=5, dent=(.003, .01))

    # Prayer beads, bone and wood by turns, with a carved drop at the end.
    a0, a1 = -20, -44
    for i in range(15):
        u = i / 14
        fall = .205 * (1 - (2 * u - 1) ** 2) ** .8
        q = hung(a0 + (a1 - a0) * u, h + .012 - fall, .026)["pos"]
        s.ball(q, .0105 if i % 3 else .0135, (WOODEN, M.bone("#c9b68e"))[i % 3 == 0], bone, sides=6, rows=3)
        if i == 7:
            s.limb([(q - Vector((0, .010, 0)), .005), (q - Vector((0, .034, -.002)), (.013, .006)), (q - Vector((0, .066, -.004)), .002)], M.bone("#c9b68e"), bone, sides=5)

    # Satchel with bandage rolls strapped on top, and a mortar behind the staff hip.
    with s.at(**hung(92, h - .080, .040)):
        pouch(s, HIDE, (0, 0, 0), size=(.150, .125, .062), bone=bone, flap=tint(HIDE, .78), button=M.bone("#c9b68e"))
        for i, (x, w) in enumerate(((-.050, .027), (.006, .031), (.056, .025))):
            with s.at((x, .088, .004), rot=(90, 0, 6 * i - 6)):
                s.body([(-.034, w, w), (.034, w * .96, w)], tint(LINEN, 1.12 - .1 * i), bone, sides=9, crease=40, dent=(.002, .02))
                s.tube([(w * k * sin(9 * k), .036, w * k * cos(9 * k)) for k in (.95, .75, .50, .25)], .0035, tint(LINEN, .62), bone, per=2, sides=3)
        s.limb([((-.030, .120, .010), (.008, .003)), ((-.028, .060, .040), (.008, .003)), ((-.026, -.02, .044), (.008, .003))], STRAP, bone, sides=4)
    with s.at(**hung(-104, h - .075, .046)):
        s.lathe([(.022, -.046), (.030, -.040), (.026, -.030), (.044, -.004), (.050, .030), (.044, .032), (.030, .006), (.002, .000)], M.bone("#77746a"), bone, sides=11, dent=(.003, .03))
        s.limb([((.004, .006, .0), .013), ((.022, .060, .010), .009), ((.030, .086, .014), .012)], WOODEN, bone, sides=7)
        s.ring((0, .020, 0), .050, .005, CORD, bone, sides=10, tube=4)


# ------------------------------------------------------------------------ mantle
def _lay(p, out, down, spin=0.0):
    """Placement for a scrap on a surface: stem at p, hanging along ``down``, face along ``out``."""
    z = Vector(out).normalized()
    d = Vector(down)
    d = (d - z * d.dot(z)).normalized()
    d = d * cos(spin) + z.cross(d) * sin(spin)
    return dict(pos=p, matrix=Matrix((z.cross(d), -d, z)).transposed().to_4x4())


def _scrap(s, kind, size, bone, rng):
    """One bit of forest floor, stem at the origin, tip along -Y, standing a little proud."""
    if kind == "leaf":
        w, w2, curl, rib, x = rng.uniform(.24, .40), rng.uniform(.12, .34), rng.uniform(-.05, .50), rng.uniform(.10, .20), rng.uniform(-.2, .2)
        v = [(0, 0, 0), (w, -.34, .0), (w2, -.70, curl * .4), (x, -1, curl), (-w2 * .8, -.64, curl * .35), (-w * .9, -.28, 0), (0, -.34, rib + curl * .2), (x * .5, -.70, rib + curl * .55)]
        c = tint(rng.choice(LEAVES), rng.uniform(.75, 1.2))
        s.solid([[q * size for q in p] for p in v], [(0, 1, 6), (0, 6, 5), (1, 2, 7, 6), (6, 7, 4, 5), (2, 3, 7), (7, 3, 4), (0, 5, 4, 3, 2, 1)], [c, tint(c, .78)], bone,
                face_colors=[0, 1, 0, 1, 0, 1, 1], crease=25)
    elif kind == "lichen":
        c = tint(rng.choice(LICHEN), rng.uniform(.8, 1.05))
        rim = [(size * rng.uniform(.30, .60) * sin(a), size * (rng.uniform(.30, .60) * cos(a) - .4), size * rng.uniform(0, .30)) for a in (2 * pi * i / 7 for i in range(7))]
        s.solid(rim + [(0, -.4 * size, .10 * size)], [(i, (i + 1) % 7, 7) for i in range(7)] + [tuple(range(7))], c, bone, crease=25)
    else:
        c, lay = rng.choice(MOSS if kind == "moss" else PELT), rng.uniform(-.3, .3)
        for k in (1, .72) if kind == "moss" else (1,):
            w, x, c = size * rng.uniform(.13, .22), lay * (2 * k - 1), tint(c, rng.uniform(.8, 1.2))
            s.limb([((0, .08 * size, -.05 * size), (w * .6, w * .3)), ((x * .3 * size, -.30 * size * k, .10 * size), (w, w * .42)), ((x * .7 * size, -.68 * size * k, .12 * size), (w * .66, w * .3)),
                    ((x * size, -size * k, .02 * size), .002)], c, bone, sides=4, crease=70, grain="y")


def _scatter(s, surface, rows, bone, rng, size):
    """Cover surface(u, v) with overlapping scraps, lowest row first. Kinds gather in drifts, as they would on a forest floor."""
    for v, count in rows:
        for i in range(count):
            u, w = (i + rng.uniform(.15, .85)) / count, v + rng.uniform(-.035, .035)
            p, e = Vector(surface(u, w)), .01
            du, dv = Vector(surface(u + e, w)) - p, Vector(surface(u, w + e)) - p
            drift, luck = rough(p, .15, 1), rng.random()
            kind = "lichen" if luck < .09 else "leaf" if luck < .28 or -.22 < drift < .22 else "moss" if drift > 0 else "pelt"
            with s.at(**_lay(p, du.cross(dv) * -1, dv, rng.uniform(-.55, .55))):
                _scrap(s, kind, size * rng.uniform(.75, 1.3) * (.55 if kind == "lichen" else 1), bone, rng)


def _mantle(s, r):
    """Pelts and turf over the shoulders, longer behind, where they hang as a short swinging cape."""
    n, rng = r["neck"].y, Random(11)
    bone = shoulder_cloth(.11, .28, .68)
    rows = [(0, .092, .086), (.10, .125, .108), (.35, .220, .150), (.70, .300, .182), (1, .325, .196)]

    def over(u, v):
        a, v = 2 * pi * u, max(0, min(1, v))
        i = next(i for i in range(4) if v <= rows[i + 1][0])
        k = (v - rows[i][0]) / (rows[i + 1][0] - rows[i][0])
        rx, rz = (rows[i][j] + (rows[i + 1][j] - rows[i][j]) * k for j in (1, 2))
        y = n + .015 - .045 * max(0, cos(a)) - .20 * v ** 1.25 + .066 * sin(a) ** 2 * sin(pi * min(1, v * .95)) - .03 * max(0, cos(a)) * v
        return rx * sin(a), y, rz * cos(a)
    under = lambda a, v: Vector(over(a / (2 * pi), v)) * .985 + Vector((0, .010, 0))                 # noqa: E731
    hoops(s, [around(26, lambda a: under(a, v)) for v in (0, .12, .30, .50, .72, 1)] + [around(26, lambda a: under(a, .85) * .97)], PELT[2], bone,
          cap=(True, True), dent=(.006, .06), grain="y")
    back = r.dangle("leaves", "chest", [(0, n - .10, -.17), (0, n - .32, -.205), (0, n - .52, -.232), (0, n - .72, -.250)], stiff=.42, drag=.75, limit=(-6, 48))
    hang = chain("chest", *back, soft=.05)

    def cape(u, v, torn=0.0):
        e = abs(2 * u - 1)
        return (u - .5) * (.46 + .06 * v), n - .06 - (.55 - torn * ragged(u, 6, 2.2) * smoothstep(.7, 1, v)) * v + .06 * e, -.155 - .085 * v + .13 * e ** 2.2 + .008 * cos(17 * u) * v
    s.sheet(lambda u, v: cape(u, v, .16), 16, 7, .014, tint(PELT[2], .9), hang, dent=(.006, .07), grain="y")
    _scatter(s, lambda u, v: cape(1 - u, v), [(.85, 7), (.71, 8), (.57, 8), (.43, 8), (.29, 8), (.15, 7)], hang, rng, .125)
    _scatter(s, lambda u, v: over(-u, v), [(.90, 25), (.69, 22), (.47, 18), (.29, 14)], bone, rng, .104)
    for u, v, ln in ((.17, .5, .12), (.36, .7, .10), (.80, .55, .13), (.66, .8, .11), (.93, .75, .10)):       # caught twigs
        p = Vector(over(u, v))
        d = Vector((rng.uniform(-1, 1), rng.uniform(-.2, .5), rng.uniform(-.4, .4))).normalized() * ln
        s.limb([(p + Vector((0, .02, 0)), .005), (p + d * .5 + Vector((0, .034, 0)), .004), (p + d + Vector((0, .022, 0)), .002)], BARK, bone, sides=4)
    # Toggle and cord that hold it shut.
    at = Vector((0, n - .105, .172))
    s.limb([(at + Vector((-.045, .012, .006)), .009), (at + Vector((0, .0, .014)), .013), (at + Vector((.048, -.008, .004)), .007)], M.bone("#c9b68e"), "chest", sides=7, dent=(.002, .02))
    for k in (-1, 1):
        s.tube([at + Vector(q) for q in ((.004 * k, .0, .026), (.050 * k, .018, .012), (.110 * k, .030, -.022))], .0055, CORD, "chest", per=3, sides=5)
        s.tube([at + Vector(q) for q in ((.004 * k, -.004, .026), (.012 * k, -.050, .016), (.018 * k + .006, -.105 - .02 * k, .010))], .0050, CORD, "chest", per=2, sides=5)


# -------------------------------------------------------------------------- head
def _face(s):
    """The kit's face, plus what this one has rubbed on it: ash down the brow, three fingers of clay on a cheek, a bar on the chin."""
    first = len(s.parts)
    head(s, SKIN, eyes="#46594f", brow="#6f6353", age=.85, gaunt=.55, stubble=.38, frown=.30, eye_size=.88, weather=.8, dirt=.5, ears=0)
    marks = [((0, .290), (0, .188), .014), ((0, .012), (0, -.022), .010)] + [((.046 + .005 * i, .124 - .027 * i), (.104 - .008 * i, .117 - .027 * i), .0062) for i in range(3)]
    with head_space(s):
        local = s._space[-1].inverted()

    def clay(p, c):
        x, y, z = local @ Vector(p)
        smear = 0.0
        for (x0, y0), (x1, y1), w in marks:
            t = max(0, min(1, ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / ((x1 - x0) ** 2 + (y1 - y0) ** 2)))
            smear = max(smear, pow(2.718, -((x - x0 - t * (x1 - x0)) ** 2 + (y - y0 - t * (y1 - y0)) ** 2) / w ** 2) * (1 - .35 * t))
        return mix(c, CLAY, min(1, .92 * smear * (.85 + .4 * rough((x, y, z), .02)))) if z > 0 else c
    skin = s.parts[first]
    _repaint([skin], clay)
    # The back of the skull is never seen: leave it out.
    seen = np.repeat((skin["pos"][skin["corners"]].reshape(-1, 3, 3)[:, :, 2] > local.inverted().translation.z + .016).any(1), 3)
    skin.update({key: np.asarray(skin[key])[seen] for key in ("corners", "normals", "cols", "mats", "worn")})
    for part in s.parts[first:]:
        part["ao"] *= .45                                    # keep the face readable under the hood
    with head_space(s):
        for k in (-1, 1):                                    # eyelids, waiting inside the sockets
            s.ball((.050 * k, .160, .074), (.0245, .0215, .024), tint(SKIN, .62), "lids", sides=8, rows=5, ao=.5, dirt=0)


def _head(s, r):
    _face(s)
    # The cowl: thick old hide, sagging, open far enough back to show the face.
    def shell(u, v, out=0.0):
        a = radians(142 + 38 * smoothstep(.12, .62, v)) * (u - .5) * 2
        k, up = max(0.0, 1 - v ** 2.6) ** .5, cos(a)
        low = smoothstep(.2, -.8, up)                                    # down here it hangs instead of hugging the skull
        w = (.180 + out) * (.94 + .06 * k) * k ** (.8 - .3 * low) * (1 + .06 * sin(15 * v + 3 * up) * smoothstep(.7, -.4, up) * smoothstep(.1, .3, v)) + .030 * low * k
        y = .150 + ((.212 + out) * k * (.93 + .07 * smoothstep(0, .3, v)) if up > 0 else .245) * up + .030 * max(0, up) ** 6 * smoothstep(0, .25, v) * k
        z = .112 - (.330 + out) * v - .070 * (1 - up) * (1 - v) * .5 + .036 * max(0, up) ** 3 * (1 - v) + (.05 * low + .012 * sin(48 * y + 2 * a) * smoothstep(.25, .05, y)) * v
        return Vector((w * sin(a), y, z + .022 * (ragged(u, 11, 6) - .2) * -(1 - min(1, 6 * v))))
    with head_space(s):
        s.sheet(lambda u, v: shell(u, v * .86 + .14 * v ** .5), 24, 11, .020, [HIDE, M.leather("#94754f")], "head", colors=lambda u, v: int(.33 < v < .80 and abs(u - .5) > .17), crease=60, dent=(.007, .05), dirt=.8,
                paint=lambda p, c: mix(c, "#a98a60", .50 * smoothstep(0, .7, rough(p, .07, 4))))
        # Seams where a panel was let in on each side.
        for path in ([(.31, .10), (.30, .22), (.27, .34), (.24, .46), (.20, .56)], [(.76, .78), (.73, .62), (.74, .46), (.78, .32), (.84, .22)]):
            s.tube([shell(u, v, .014) for u, v in path], .0055, STRAP, "head", per=2, sides=5)
            for (u, v), (u2, v2) in zip(path, path[1:]):
                m = [((u + u2) / 2 + k * .024, (v + v2) / 2 + .012 * k) for k in (-1, 0, 1)]
                s.limb([(shell(*m[0], .008), .0045), (shell(*m[1], .020), .0055), (shell(*m[2], .008), .0045)], CORD, "head", sides=3)
        # The strap that takes the weight, from under the jaw over the crown.
        line = [shell(.03 + .94 * i / 18, .36 + .012 * sin(i), .017 + .006 * smoothstep(.2, .45, abs(i / 18 - .5))) for i in range(19)]
        s.limb([(p, (.0135, .0060)) for p in line], STRAP, "head", sides=6, square=3, front=lambda i: line[i] - Vector((0, .15, -.02)))
        for k in (-1, 1):
            _antler(s, k)
        # The beast the antlers came from: its mane, matted, from the brow over the crown to the nape.
        rng, core = Random(3), Vector((0, .13, -.04))
        nape = lambda x, y, o=.0: Vector((x, y, -.206 - o + .050 * smoothstep(.2, -.8, (y - .15) / .245) + 2.2 * x * x))              # noqa: E731
        mane = [(nape(x, y, .008), nape(x * 1.15, y - ln, .014)) for y, ln in ((.02, .15), (.11, .16), (.20, .16), (.27, .16)) for x in (-.044, .002, .040)]
        mane += [(shell(.5 + .021 * j, v, .008), shell(.5 + .023 * j, v + .30, .016)) for v in (.72, .56, .40, .24) for j in (-3.4, -1.2, 1.2, 3.4)]
        strip = [shell(.5, v, .004) for v in (.20, .34, .48, .62, .74, .84)] + [nape(0, y, .010) for y in (.20, .10, .0, -.10)]
        s.limb([(p, (.052 + .012 * (i % 2), .012)) for i, p in enumerate(strip)], PELT[2], "head", sides=8, front=lambda i: strip[i] - core, grain="y", dent=(.004, .03))
        for i, (p, q) in enumerate(mane):
            q = q + Vector((rng.uniform(-.020, .020), rng.uniform(-.02, .02), 0))
            out = (p - core).normalized()
            s.limb([(p, (.007, .005)), (p.lerp(q, .40) + out * .016, (.018, .009)), (q + out * .004, .002)], tint(PELT[i % 3], rng.uniform(.9, 1.3)), "head", sides=4, crease=70, grain="y" if i < 12 else "z", front=tuple(out))
        # Unwashed hair escaping down both sides.
        for i in range(12):
            k, j = (-1, 1)[i % 2], i // 2
            x, z, ln = .104 + .007 * (j % 4), .100 - .016 * j, (.25, .30, .22, .33, .24, .28)[j]
            s.tube([((.012 + .012 * j) * k, .335, .104 - .010 * j), ((x - .012) * k, .245, z + .016), ((x + .014) * k, .130, z + .006), ((x + .002) * k, .010, z + .012), ((x + .010 * sin(j * 2 + k)) * k, .150 - ln, z + .034)],
                   [.010, .013, .013, .011, .002], tint(M.fur("#a8967c"), .70 + .13 * (j % 4)), "head", per=2, sides=4, grain="y")
    # Its skirts, slumped in folds over the mantle, with a chewed edge.
    n = r["neck"].y
    s.body([(n - .062, .188, .172), (n - .030, .178, .165), (n + .010, .152, .150), (n + .045, .132, .134), (n + .052, .108, .110), (n + .005, .084, .080)], [HIDE, HIDE, HIDE, HIDE, tint(HIDE, .5)],
           chain("chest", "neck", "head", soft=.06), sides=26, crease=60, shape=lambda a, t: 1 + .055 * cos(5 * a + 7 * t) + .03 * cos(11 * a - 9 * t), dent=(.005, .05),
           lift=lambda a, t: .026 * sin(a) ** 2 * smoothstep(.7, 0, t) - .055 * max(0, cos(a)) * smoothstep(.1, .6, t) + .040 * ragged(a / (2 * pi) + .5, 13, 8) * smoothstep(.2, 0, t))


def _antler(s, k):
    """Old and hard-used: the left has lost its crown and a tine, the right only its polish."""
    p = lambda x, y, z: (x * k, y, z)                                      # noqa: E731
    whole = k < 0
    beam = [((.096, .318, -.020), .031), ((.150, .376, -.045), .028), ((.235, .440, -.085), .025), ((.315, .540, -.085), .022), ((.345, .660, -.040), .019)]
    beam += [((.320, .775, .020), .014), ((.285, .850, .070), .005)] if whole else [((.342, .722, -.012), .017)]
    tines = [[((.125, .345, -.030), .023), ((.150, .385, .050), .018), ((.160, .455, .110), .012), ((.150, .505, .125), .005)]]
    tines += [[((.342, .640, -.050), .017), ((.400, .710, -.080), .013), ((.418, .800, -.072), .004)]]
    tines += [[((.290, .495, -.088), .018), ((.345, .535, -.020), .014), ((.365, .612, .040), .005)], [((.330, .745, .005), .013), ((.272, .800, -.020), .010), ((.245, .872, -.030), .004)]] if whole else \
        [[((.290, .495, -.088), .018), ((.325, .520, -.040), .015)]]
    age = lambda q, c: mix(mix(ANTLER, TIP, smoothstep(.36, .78, q[1] + .10 * max(0, q[2]) + .03 * rough(q, .04))), "#3d2c1e", .5 * smoothstep(.1, .8, rough(q, .05, 2)))       # noqa: E731
    for path in [beam] + tines:
        s.tube([p(*q) for q, _ in path], [w for _, w in path], ANTLER, "head", per=3, sides=6, paint=age, dent=(.0035, .022), cap_color=TIP)
    root, up = Vector(p(.100, .322, -.022)), Vector(p(.62, .66, -.28)).normalized()
    s.limb([(root - up * .006, .036), (root + up * .006, .047), (root + up * .020, .040)], tint(ANTLER, .8), "head", sides=10, dent=(.006, .012))
    for i in range(3):
        q = root + up * (.030 + .013 * i)
        s.limb([(q + (up.orthogonal().normalized() * cos(a) + up.cross(up.orthogonal().normalized()) * sin(a)) * (.034 - .001 * i) + up * .010 * sin(a + i), .0066) for a in (2 * pi * j / 7 for j in range(8))],
               CORD, "head", sides=3)
    for q in ((.045, .345, .045), (.150, .230, .040), (.060, .340, -.115), (.155, .225, -.070)):
        s.limb([(root + up * .045, .0052), (Vector(p(*q)), .0052)], CORD, "head", sides=4)


# ------------------------------------------------------------------------- staff
def _staff(s, below):
    """A limb cut from a living tree: bark, knots, a few leaves still green, and a stone it has grown round."""
    top, rng = .52, Random(8)
    orb = Vector((.004, -.010, top + .125))
    glow = lambda q, c: mix(c, JADE, .40 * pow(2.718, -((Vector(q) - orb).length / .085) ** 2))           # noqa: E731
    with s.held("R"):
        pts = [(rng.uniform(-.016, .016) * (0 < i < 12) * (i != 7), rng.uniform(-.014, .014) * (0 < i < 12) * (i != 7), -below + (below + top) * i / 12) for i in range(13)]
        s.tube(pts, [.012, .019, .017, .022, .018, .021, .019, .020, .020, .025, .022, .026, .031], BARK, "hand.L", per=2, sides=8, dent=(.0045, .030), paint=glow, grain="y")
        for (x, y, z), d, w in (((0, 0, -.42), (.040, .012, .035), .013), ((0, 0, .30), (-.030, .025, .060), .013), ((0, 0, .17), (.030, -.030, .030), .012)):       # snapped side shoots
            s.limb([((x, y, z), w * 1.3), (Vector((x, y, z)) + Vector(d) * .6, w), (Vector((x, y, z)) + Vector(d), w * .8)], BARK, "hand.L", sides=7, dent=(.002, .02), cap_color=M.wood("#b59a70"))
        # The fork: a long arm that hooks over the stone, a shorter one, and thin roots gripping it.
        for path, wide in (([(.010, 0, -.05), (.050, -.004, .030), (.082, -.010, .105), (.070, -.012, .190), (.022, -.010, .235), (-.034, -.004, .222)], [.024, .021, .018, .015, .011, .004]),
                           ([(-.006, 0, -.05), (-.046, .010, .030), (-.070, .010, .100), (-.092, .012, .165), (-.080, .016, .225)], [.023, .018, .015, .011, .004]),
                           ([(-.070, .010, .100), (-.052, .018, .150), (-.060, .030, .190)], [.011, .008, .003]),
                           ([(0, -.012, -.04), (.012, -.052, .030), (-.004, -.066, .100), (-.014, -.052, .155)], [.018, .012, .009, .003]),
                           ([(0, .010, -.04), (-.014, .046, .040), (.010, .056, .110), (.024, .040, .165)], [.017, .012, .009, .003])):
            s.tube([(x, y, top + z) for x, y, z in path], wide, BARK, "hand.L", per=2, sides=6, dent=(.003, .025), paint=glow, grain="y")
        # Split from a boulder, never cut: every face its own shade, lit from within.
        rows, sides = 6, 7
        lump = [orb + Vector((sin(b) * cos(a), sin(b) * sin(a), 1.25 * cos(b))) * .049 * rng.uniform(.78, 1.12)
                for b in (pi * (i + .35) / (rows + .7 - 1) for i in range(rows)) for a in (2 * pi * (j + .5 * (rng.random() - .5)) / sides + b for j in range(sides))]
        faces = [(i * sides + j, i * sides + (j + 1) % sides, (i + 1) * sides + (j + k) % sides) if k else (i * sides + j, (i + 1) * sides + (j + 1) % sides, (i + 1) * sides + j)
                 for i in range(rows - 1) for j in range(sides) for k in (0, 1)] + [tuple(range(sides)), tuple(range((rows - 1) * sides, rows * sides))]
        s.solid(lump, faces, [JADE, mix(JADE, DEEP_JADE, .3), mix(JADE, DEEP_JADE, .6), mix(JADE, JADE_LIGHT, .5)], "hand.L", face_colors=[rng.randrange(4) for _ in faces],
                crease=5, glow=.72, ao=.1, dirt=0)
        # Leather grip, cord whipping, a sprig that is still alive.
        s.limb([((0, 0, -.075 + .021 * i), .0265 + .002 * (i % 2)) for i in range(8)], STRAP, "hand.L", sides=8, front=(0, 1, 0), crease=30)
        for z in (.408, .424, .440, -.33):
            s.ring((0, 0, z), .026, .0065, CORD, "hand.L", rot=(90 + 8 * sin(z * 90), 0, 0), sides=8, tube=4)
        green = [M.leather(c) for c in ("#6f8a3e", "#8aa04c", "#7a7a38")]
        for i, (x, y, z, a) in enumerate(((-.030, .025, .360, 0), (-.034, .030, .350, 2.0), (-.080, .016, .745, .6), (-.092, .012, .690, 3.4), (.030, -.030, .200, 5.0), (.060, -.010, .720, 1.5))):
            with s.at((x, y, z), rot=(60 + 40 * sin(a * 2), degrees(a), 30 * cos(a))):
                w = .24 + .05 * (i % 3)
                v = [(0, 0, 0), (w, -.4, 0), (0, -1, .15), (-w, -.4, 0), (0, -.45, .14)]
                s.solid([[q * .062 for q in p] for p in v], [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (0, 3, 2, 1)], green[i % 3], "hand.L", crease=20)
    motes(s, orb, "#7fd49c", count=5, size=.015, long=1.7)


def _clips(rig, grip, lean):
    cloth = lambda clip, fix=None: refine(rig, clip, lambda p, t: (fix and fix(p, t), drape(p, **SKIRT)))                 # noqa: E731

    def planted(p, t):
        reach(p, "R", grip, lean, (.2, -.1, 1), p.world_rot("chest") @ Vector((-.8, -.6, -.7)))
        if .44 < t < .50:
            p.move("lids", (0, 0, .023))

    def offer(t):
        """Once in every slow breath the hand leaves the heart and opens, palm up."""
        u = smoothstep(.14, .38, t) * (1 - smoothstep(.62, .90, t))
        blend = lambda a, b: tuple(x + (y - x) * u for x, y in zip(a, b))                 # noqa: E731
        st = rig.stance
        return dict(arm_L=blend(st["arm_L"], (.20, -.40, .74)), edge_L=blend(st["edge_L"], (.25, .15, 1)), aim_L=blend(st["aim_L"], (.75, .75, .05)),
                    head=blend(st["head"], (8, 9, 3)))
    standing = cloth(idle(rig, seconds=4.6, breath=1.0, sway=1.0, extra=offer), planted)

    # A long, upright, unhurried lope, staff carried level like a shepherd's.
    lope = run(rig, dict(hips_r=(0, 0, 0), chest=(0, 0, 0), head=(2, 0, 0), aim_R=(-.06, .82, .58), edge_R=None, aim_L=None, foot_L=(.02, 0, 0), foot_R=(.02, 0, 0)),
               stride=2.9, lean=7, bob=.035, lift=.12, width=-.035, twist=8, arms=.30, swing_L=.8, swing_R=.45, carry_L=(.26, -.62, .14), carry_R=(.62, -.42, .34))

    lift = dict(hips=(0, .012, -.02), hips_r=(-3, -8, 0), spine=(-5, -4, 0), chest=(-7, -4, 0), head=(-12, 10, 0),
                arm_R=(.16, .52, .42), elbow_R=(1, -.4, .1), aim_R=(-.06, 1, .06), edge_R=(0, .2, 1),
                arm_L=(.42, .22, .66), elbow_L=(.9, -.8, -.2), aim_L=(.2, .9, .2), edge_L=(-.15, .75, .75), foot_L=(.01, 0, .06), toe_L=0)
    strike = dict(hips=(0, -.085, .05), hips_r=(7, 6, 0), spine=(8, 2, 0), chest=(7, 6, 0), head=(-8, -6, 0),
                  arm_R=(.12, -.30, .74), elbow_R=(1, -.4, -.4), aim_R=(-.02, 1, .16), edge_R=(-.1, -.1, 1),
                  arm_L=(.50, .06, .80), elbow_L=(.8, -.9, -.2), aim_L=(-.92, .25, .2), edge_L=(.30, .55, .80), foot_L=(.02, 0, .20), foot_R=(.03, 0, -.10), toe_R=14)
    attack = keys(.95, [(0, {}), (.28, lift, "stop"), (.40, dict(lift, hips=(0, .018, -.03), chest=(-9, -4, 0)), "stop"), (.52, strike, "hit"), (.72, dict(strike, hips=(0, -.07, .045), arm_L=(.58, .10, .74)), "stop"), (1, {}, "stop")],
                  base=rig.stance, impact=.52)
    length = grip.y / lean.y

    def slam(p, t):
        """The staff comes down upright and its foot strikes the ground at the impact."""
        upright = Vector((-.03, 1, .10)).normalized()
        settle(p, "R", Vector((-.21, 0, .47)) + upright * length, upright, (-.1, -.1, 1), p.world_rot("chest") @ Vector((-1, -.6, -.4)),
               smoothstep(.42, .52, t) * (1 - smoothstep(.72, .97, t)))
        # Green sparks bloom out of the stone as it lands, circle once and settle back.
        bloom = smoothstep(.40, .60, t) * (1 - smoothstep(.66, .92, t))
        swirl(p, .30 * bloom, .9 * t, count=5, rise=.10 * bloom)
    return {"idle": standing, "walk": cloth(lope), "attack": cloth(attack, slam), "hurt": cloth(hurt(rig, seconds=.42, power=.85)), "dead": _sleep(rig)}


def _sleep(rig):
    """Sinks to the knees, bows, and lies back as if to sleep."""
    leg = rig.leg_len
    kneel = dict(hips=(0, -leg * .46, -.04), hips_r=(2, 0, 0), spine=(8, 0, 0), chest=(8, 0, 0), head=(18, 0, 0), arm_R=(.30, .10, .62), aim_R=(-.05, 1, .1),
                 arm_L=(-.10, -.30, .45), foot_L=(.02, 0, -.10), foot_R=(.02, 0, -.26), toe_R=50, toe_L=10)
    lie = dict(root=(0, .165, -leg * .55), root_r=(-86, -8, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(0, 0, 0), chest=(0, 0, 0), head=(4, -16, 0),
               arm_R=(.80, -.34, -.08), aim_R=(.1, 1, .1), edge_R=(1, 0, 0), arm_L=(-.06, -.34, .47), aim_L=(0, 1, .12), edge_L=(-1, .18, -.12),
               free=1.0, foot_L=(.03, .02, .02), foot_R=(.03, .02, .02), toe_L=26, toe_R=24, splay_L=26, splay_R=26)
    sink = dict(kneel, root=(0, .04, -.15), root_r=(-45, -5, 0), hips=(0, -leg * .44, 0), free=.6, foot_L=(.03, 0, .10), foot_R=(.03, 0, .04), toe_R=20, head=(12, -6, 0))
    fall = keys(1.35, [(0, {}), (.36, kneel), (.57, sink), (.76, lie, "hit"), (.83, dict(lie, root=(0, .18, -leg * .55)), "stop"), (.90, lie, "stop"), (1, lie, "stop")], base=rig.stance)

    def rest(p, t):
        flat = smoothstep(.48, .76, t)
        drape(p, **SKIRT)
        for name, pitch, roll in (("F", 11, 0), ("B", -13, 0), ("L", 0, 7), ("R", 0, -7)):
            p.rotate("skirt." + name, pitch=pitch * flat, roll=roll * flat)
        settle(p, "R", (-.62, .055, -1.18), (-.18, .06, -1), (0, -1, 0), (0, -.2, 1), smoothstep(.52, .76, t))
        p.move("lids", (0, 0, .023 * smoothstep(.78, .90, t)))
    return refine(rig, fall, rest)
