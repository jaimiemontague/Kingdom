"""Peasant: a lean, sunburnt field hand late in the day. Broken straw hat, sweat-stained ochre jerkin over a coarse smock,
wrapped shins, a sack on a cord and an old felling axe on the shoulder."""
from math import cos, exp, pi, radians, sin

from mathutils import Vector

from body import ARM, LEG, along, arm, boot, hand, head, head_point, head_space, leg, neck, robe
from kit import M, Sculpt, mix, ragged, rough, smoothstep, tint, turn
from rig import Humanoid, chain, hurt, idle, keys, run
from roster._commonfolk import (SKULL, Surface, after, both_hands, cut_away, edged, fall_back, hem, lining, loop_points, noise, over_shoulder, patch, place, ramp, rope, slab,
                                sleeve, strap, swing_free, trunk, wisps)

SKIN, HAIR, STRAW, RAG = M.skin("#d3a078"), M.fur("#54402c"), M.fur("#cfb074"), M.cloth("#7c4a38")
OCHRE, SMOCK, TROUSERS = M.cloth("#bb8738"), M.cloth("#d2bf96"), M.cloth("#746b5c")
BURLAP, ROPE, WRAP, LEATHER = M.cloth("#8f7750"), M.cloth("#a58f62"), M.cloth("#a39272"), M.leather("#5d422c")
IRON, EDGE, WOOD = M.metal("#5f6467"), M.metal("#8d9294"), M.wood("#8b6a45")


def woven(s, fn, nu, nv, thick, bone, *, seed=0, holes=(), soil=lambda j: 1.0):
    """Coiled straw plait: fn(u, j) -> point, u once round, j the row. ``holes``: missing (column, row) cells."""
    top = [Vector(fn(i / nu, j)) for j in range(nv + 1) for i in range(nu)]
    o, shades = len(top), [tint(STRAW, k) for k in (.62, .80, .96, 1.10, 1.26)]
    at = lambda i, j: j * nu + i % nu                       # noqa: E731
    for grain, across in (("x", True), ("z", False)):       # the strands run round the head, so front and back, then the two sides
        here = lambda i, j: 0 <= j < nv and (i % nu, j) not in holes and (abs(cos(2 * pi * (i + .5) / nu)) > .707) == across      # noqa: E731,B023
        faces, fc = [], []
        for j in range(nv):
            for i in filter(lambda i: here(i, j), range(nu)):                       # noqa: B023
                a, b, c, d = at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)
                shade = max(0, min(4, round((2 + (.8 if (i + j) % 2 else -.7) + 1.6 * (noise(i * 3 + j * 71, seed) - .5)) * soil(j))))
                faces += [(a, b, c, d), (o + d, o + c, o + b, o + a)]
                fc += [shade, max(0, shade - 1)]
                for p, q, m, n in ((a, b, i, j - 1), (c, d, i, j + 1), (d, a, i - 1, j), (b, c, i + 1, j)):
                    if not here(m, n):
                        faces.append((p, q, o + q, o + p))
                        fc.append(1)
        s.solid(top + [p - Vector((0, thick, 0)) for p in top], faces, shades, bone, face_colors=fc, crease=24, edge=.6, ao=.6, grain=grain)


def straw_hat(s, bone):
    """Sags all round, hangs in a flap where the brim broke, has holes, a chewed edge and a crown somebody sat on."""
    n, broken = 34, radians(58)
    near = lambda a, b, w: exp(-(((a - b + pi) % (2 * pi) - pi) / w) ** 2)         # noqa: E731

    def brim(u, j):
        a, lap = 2 * pi * u, (j + 1) // 2 / 4
        out = lap * (1 - .17 * ragged(u, 11, 2) * lap - .22 * near(a, radians(205), .16))
        droop = (.020 + .016 * cos(2 * a + .9) + .010 * sin(3 * a)) * (1 - .7 * near(a, 0, .6)) + .068 * near(a, broken, .36) * smoothstep(.35, 1, out)
        lift = (.0040 if j % 2 else 0) + .004 * rough((3 * sin(a), 3 * cos(a), lap * 2), 1.0, 4)
        return (.106 + .122 * out) * sin(a), -droop * 1.7 * out ** 1.4 + lift, (.122 + .124 * out) * cos(a)

    def crown(u, j):
        a, r = 2 * pi * u, (1.0, 1.03, 1.01, .97, .86, .60, .28, .02)[j]
        y = (0, .026, .054, .080, .101, .109, .104, .100)[j] - .036 * near(a, radians(-50), .8) * smoothstep(2, 5, j) * min(1, 1.6 * r)
        return .107 * r * sin(a) - .0016 * j, y + .004 * r * sin(5 * a + j), .123 * r * cos(a) - .002 * j
    holes = {(int(n * d / 360) + k, j) for d, w, rows in ((118, 2, (4, 5)), (52, 2, (4,)), (205, 3, (6, 7))) for k in range(w) for j in rows}
    woven(s, brim, n, 8, .005, bone, holes=holes, soil=lambda j: (.70, .82, .95, 1, 1, 1, .95, .85)[j])
    woven(s, crown, 22, 7, .005, bone, seed=5, holes={(14, 3), (15, 3), (4, 4)}, soil=lambda j: .72 if j < 2 else 1.0)
    # Broken straws: a fringe round the edge, longer where the brim gave way, a few sprung from the crown.
    for i in range(44):
        u, wild = (i % 36 + noise(i)) / 36, i >= 36
        a = 2 * pi * u
        p = Vector(crown(u, 2 + i % 4) if wild else brim(u, 8))
        d = Vector((sin(a + 2.2 * (noise(i, 1) - .5)), .15 if wild else -.10 - .5 * noise(i, 2), cos(a + 2.2 * (noise(i, 1) - .5))))
        long = .014 + .032 * noise(i, 4) ** 2 + .026 * near(a, broken, .4) + .030 * near(a, radians(205), .2)
        s.limb([(p - d * .02, .0030), (p + d * long, .0014)], tint(STRAW, .8 + .6 * noise(i, 6)), bone, sides=3, ao=.3)
    rag = [(.112 + .003 * sin(5 * a), .014 + .005 * sin(a * 2), a) for a in (2 * pi * i / 18 for i in range(19))]
    s.limb([((r * sin(a), y, (r + .016) * cos(a)), (.004, .012 + .003 * sin(a * 7))) for r, y, a in rag], RAG, bone, sides=5, front=(0, 1, 0), dirt=1.4)
    for k in (0, 1):
        s.limb([((-.106, .012, -.050), (.004, .010)), ((-.135, -.004 - .01 * k, -.066 + .02 * k), (.003, .011)), ((-.165, -.030 - .02 * k, -.074 + .03 * k), (.002, .008))],
               RAG, bone, sides=5, front=(0, 1, 0))


def felling_axe(s, bone):
    """Older than its owner: dished haft, cord where it split, a bit ground hollow and full of nicks."""
    s.limb([((0, .020, -.33), (.017, .027)), ((0, .008, -.29), (.014, .020)), ((0, -.003, -.15), (.0135, .019)), ((0, -.002, 0), (.0135, .018)), ((0, .005, .16), (.014, .019)),
            ((0, .003, .32), (.0145, .021)), ((0, 0, .492), (.014, .021))], WOOD, bone, sides=8, front=(0, 1, 0), dent=(.0022, .05),
           paint=lambda p, c: tint(c, .72 + .38 * smoothstep(.08, .30, abs(p[2] + .04))))         # dark with sweat where the hands go
    for i in range(3):
        s.ring((0, .004, .300 + .011 * i), (.0165, .0235), .0045, ROPE, bone, rot=(90 + 6 * (i % 2), 0, 0), sides=8, tube=3)
    slab(s, [((0, .066, .415), (.020, .027)), ((0, .056, .415), (.024, .032)), ((0, .020, .415), (.025, .033)), ((0, -.024, .415), (.022, .030))], IRON, bone, dent=(.003, .03))
    rows = [(.310, .150, .176, .006), (.328, .104, .190, .014), (.346, .066, .197, .022), (.364, .036, .194, .030), (.384, .016, .201, .038), (.402, .012, .203, .042),
            (.420, .012, .196, .042), (.436, .014, .202, .038), (.452, .040, .199, .026), (.468, .092, .192, .014), (.480, .142, .180, .006)]
    edged(s, rows, .04, IRON, EDGE, bone, bright=.84)


def lank_hair(s):
    """Greasy, thinning and stuck to the neck: a cap for when the hat rolls off, and loose locks over it."""
    def hem_at(a):
        return .040 + .215 * smoothstep(.10, .75, cos(radians(a))) + .020 * sin(radians(a * 7))
    with head_space(s):
        s.sheet(lambda u, v: SKULL.at(360 * u, .341 + (hem_at(360 * u) - .341) * v, .004 + .004 * sin(pi * v)), 22, 4, .008, tint(HAIR, .8), "head", crease=70, ao=.6, grain="y")
        cap = s.parts[-1]
        ring = [(a, .20 + .05 * noise(a, 1), hem_at(a) - .055 * noise(a, 2) ** 2 + .02 * (noise(a, 3) - .5), .010 * noise(a, 4)) for a in range(40, 326, 13)]
        part = [(a, .325, .235 - .035 * noise(a, 5), .004) for a in range(4, 364, 36)]
        wisps(s, ring + part, HAIR, width=.021, vary=.8)
    return cap


def build():
    rig = Humanoid(leg=1.0, torso=.98, arm=1.04, shoulders=.94, hips=.95)
    r = rig
    hat = r.add("hat", "head", r["head"])
    r.rest[hat] = head_point(Sculpt(rig), (0, .262, -.012))
    tool = r.add("tool", "hand.R", r.grip("R"))
    s = Sculpt(rig, dirt=1.15)
    hips, c, n = r["hips"].y, r["chest"].y, r["neck"].y

    # Smock of undyed hemp: open at the throat, eaten away at the hem.
    leg(s, TROUSERS, radius=.066, ankle=.042, dirt=1.2)
    skin = trunk(s, SMOCK, chest=.156, waist=.134, hips=.146, depth=.108, neck=.056)
    cut_away(s.parts[-1:], lambda p, _: p[2] < .02 and p[1] < n - .05)
    first = len(s.parts)
    robe(s, SMOCK, hem=.545, waist=(.150, .124), flare=(.200, .182), folds=9, depth=.075, torn=.085, notches=17, sides=36, dent=(.005, .09), dirt=.75)
    swing_free(s, first)
    skirts = Surface([(hips + .06, .150, .124), (.545, .200, .182)])
    burnt = lambda p, col: mix(col, "#a4452f", .42 * smoothstep(c + .06, n - .02, p[1]))             # noqa: E731
    s.sheet(lambda u, v: skin.at((u - .5) * (6 + 62 * v), c + .055 + (n + .004 - c - .055) * v, .004), 6, 5, .006, SKIN, "chest", paint=burnt, dirt=.8)
    for k in (-1, 1):
        s.sheet(lambda u, v, k=k: skin.at(k * (3 + 31 * v + (11 + 12 * v) * u), c + .055 + (n - .004 - c - .055) * v - .020 * u, .012 + .010 * sin(pi * u)), 3, 5, .008,
                tint(SMOCK, 1.08), "chest", dent=(.003, .04))

    # Jerkin: sleeveless, laced over the belly, black with sweat at the neck, the spine and under the arms.
    def sweat(p, col):
        wet = max(smoothstep(n - .13, n - .02, p[1]), smoothstep(.10, .15, abs(p[0])) * smoothstep(c - .10, c + .06, p[1]),
                  .9 * exp(-(p[0] / .045) ** 2) * (p[2] < 0) * smoothstep(c - .16, c, p[1]))
        return mix(tint(col, 1 + .16 * rough(p, .07)), "#4a3117", min(.72, wet * (.60 + .25 * rough(p, .04, 3))))
    spine = chain("hips", "spine", "chest", soft=.06)

    def vest(u, v):
        gap = 9 + 6 * sin(v * 5) + 40 * smoothstep(.45, 1, v)
        return skin.at(gap + (360 - 2 * gap) * u, hips + .045 + (n - .028 - hips - .045) * v, .013 + .004 * sin(9 * u + 5 * v))
    s.sheet(vest, 24, 6, .012, OCHRE, spine, paint=sweat, dent=(.004, .07), fade=(.92, 1.06))
    cut_away(s.parts[-1:], lining())

    def peplum(u, v):
        a = 7 + 346 * u
        y = hips + .070 - (.170 - .085 * ragged(u, 12, 4)) * v
        return skirts.at(a, y, .012 + v * (.012 + .010 * cos(radians(a) * 7)))
    s.sheet(peplum, 32, 3, .012, OCHRE, hem(), paint=lambda p, col: tint(col, 1 + .20 * rough(p, .06)), fade=(.80, 1.05), dirt=1.2)
    cut_away(s.parts[-1:], lining())
    with s.arm_space("arm.L"):                              # ragged stumps where the sleeves were cut off
        s.body([(.060, .016, .024), (.046, .044, .052), (.014, .061, .065), (-.034, .0655, .068)], OCHRE, "arm.L", sides=16, crease=50,
               lift=lambda a, t: .036 * ragged(a / (2 * pi), 8, 6) * smoothstep(.7, 1, t), dent=(.003, .05), paint=sweat)
    for i in range(4):
        y = c - .125 + .050 * i
        for k in (-1, 1):
            s.limb([(skin.at(-13 * k, y, .021), .0036), (skin.at(0, y + .022, .025), .0036), (skin.at(13 * k, y + .044, .021), .0036)], LEATHER, spine, sides=4)
    for surface, colour, a, y, wide, high, lift, lean, bone in (
            (skin, M.cloth("#84704a"), 47, c + .035, 34, .085, .023, 6, "chest"), (skin, M.cloth("#6d5231"), 205, c - .030, 40, .10, .023, -7, spine),
            (skirts, RAG, -36, .655, 28, .080, .018, 7, hem())):
        patch(s, surface, colour, a, y, wide=wide, high=high, lift=lift, lean=lean, bone=bone)
        for i in range(12):                                 # big clumsy stitches over the edge
            u, v = ((i % 3 + .5) / 3 - .5, .5 * (-1) ** (i // 3)) if i < 6 else (.5 * (-1) ** (i // 3), (i % 3 + .5) / 3 - .5)
            ends = [surface.at(a + u * k * wide + lean * v, y + v * m * high, lift + .006) for k, m in (((1, .84), (1, 1.18)) if i < 6 else ((.88, 1), (1.14, 1)))]
            s.limb([(q, .0026) for q in ends], tint(SMOCK, .72), bone, sides=3)

    # Rope belt, twice round, with frayed ends.
    y = hips + .056
    for k in (0, 1):
        rope(s, loop_points((0, y + .019 * k, .002), (.163, .137), 19, wobble=.007 * (1 - 2 * k)), .0115, ROPE, "hips", closed=True, twist=45)
    s.limb([((-.018, y - .010, .146), .014), ((.004, y + .008, .158), .021), ((.028, y + .026, .146), .013)], ROPE, "hips", sides=6, dent=(.004, .02))
    for k, ln in ((0, .20), (1, .13)):
        x = -.012 + .026 * k
        end = Vector((x + .012, y - ln, .196))
        rope(s, [(x, y, .152), (x + .008, y - ln * .35, .172), (x + .012 * k, y - ln * .75, .190), end], .0085, ROPE, hem(), twist=45)
        for i in range(5):
            s.limb([(end + Vector((0, .008, 0)), .004), (end + Vector((.012 * sin(i * 1.3), -.030 - .010 * noise(i), .010 * cos(i * 1.3))), .001)], ROPE, hem(), sides=3)

    # Sack of seed on a cord over the other shoulder, swinging against the hip.
    neck_at, foot_at = Vector((.150, hips + .045, -.135)), Vector((.165, hips - .200, -.165))
    sack = r.dangle("sack", "hips", [neck_at, foot_at], stiff=.55, drag=.4, limit=(-8, 35))[0]
    strap(s, skin, LEATHER, [(130, hips + .06), (152, hips + .16), (180, c + .03), (198, c + .10), (210, c + .15, .008), *reversed(over_shoulder(r, -1, x=.100, front=.104, back=.106)), (-20, c + .06), (16, c - .06), (52, hips + .10),
                             (92, hips + .06), (130, hips + .06)], width=.022, thick=.008, lift=.024)
    with s.at(neck_at, rot=(6, 20, -5)):
        s.body([(-.245, .022, .018), (-.238, .066, .050), (-.205, .094, .072), (-.150, .101, .080), (-.095, .088, .070), (-.045, .056, .046), (-.012, .024, .021), (.004, .022, .020),
                (.026, .040, .034), (.046, .050, .042)], BURLAP, sack, sides=16, shape=lambda a, t: 1 + .09 * smoothstep(.35, .7, t) * cos(6 * a), crease=60, dent=(.011, .075),
               lift=lambda a, t: .018 * ragged(a / (2 * pi), 7, 8) * (t > .95), cap_color=M.plain("#20180e"), dirt=1.4)
        s.ring((0, -.004, 0), (.024, .022), .0065, ROPE, sack, sides=8, tube=4)
        s.box((-.012, -.140, -.081), (.066, .058, .008), M.cloth("#6f5d3f"), sack, bevel=.002, rot=(4, 6, 9))

    # Sleeves pushed up, one higher than the other, over burnt and stringy forearms.
    sinew = lambda a, t: 1 + .055 * cos(3 * a + .7) * sin(pi * min(1, t * 1.1)) + .03 * cos(5 * a)         # noqa: E731
    arm(s, SKIN, radius=.0455, start=.62, wrist=.030, shape=sinew, paint=lambda p, col: mix(col, "#a24a32", .34 * smoothstep(1.13, .95, p[1]) * (1 + .5 * rough(p, .05))))
    for which, end in (("L", 1.0), ("R", .74)):
        sleeve(s, [OCHRE, OCHRE, SMOCK], radius=.053, end=end, which=which, dent=(.004, .06), dirt=.8)
        with s.side(which):
            a, b = along(r, ARM, end - .10), along(r, ARM, end + .07)
            s.limb([(a, .052), (a.lerp(b, .15), .061), (a.lerp(b, .55), .063), (a.lerp(b, .85), .060), (b, .050)], tint(SMOCK, .94), "arm.L", sides=14, dent=(.0055, .035), cap_color=tint(SMOCK, .4),
                   lift=lambda a, t: .010 * sin(a + 1))
    hand(s, SKIN, size=.96)
    with s.side("LR"):
        s.ball(r["hand.L"], .0305, SKIN, "hand.L", sides=10, rows=6)

    # A knee patch, strips of rag wound up the shins, split turnshoes tied on with cord.
    with s.side("L"):
        at = lambda u, v: along(r, LEG, .98 - .20 * v) + Vector((.066 * sin(1.5 * (u - .4)), .004 * sin(9 * u), .068 * cos(1.5 * (u - .4))))     # noqa: E731
        s.sheet(at, 5, 3, .008, M.cloth("#7b6a4c"), chain(*LEG, soft=.055), dirt=1.6)
    turns = 5.4

    def strip(u, v):
        t, a = 1.20 + .60 * u + .150 * (v - .5), 2 * pi * turns * u
        r0 = (.0575 - .021 * u) * (1 + .13 * (1 - v)) + .0025 * rough((a, u * 9, 0), 1.2)
        return along(r, LEG, t) + Vector((r0 * sin(a), 0, r0 * cos(a)))
    with s.side("LR"):
        s.sheet(strip, 40, 1, .006, WRAP, chain("shin.L", "foot.L", soft=.035), dirt=.8, crease=45)
        cut_away(s.parts[-2:], lining(r["foot.L"].x))
        s.limb([(strip(.985, 0), (.012, .003)), (strip(1, .5) + Vector((.024, -.012, -.012)), (.011, .003)), (strip(1, 1) + Vector((.040, -.045, -.020)), (.007, .002))], WRAP, "shin.L", sides=5)
    boot(s, LEATHER, top=.105, shaft=.047, width=.049, length=.225, toe=.86, sole="#33261a")
    foot = r["foot.L"]
    for which, z in (("L", .085), ("R", .035), ("R", .110)):
        with s.side(which):
            s.ring((foot.x, .052, foot.z + z), (.050, .044), .006, ROPE if which == "R" else WRAP, "foot.L", height=None if which == "R" else .050, sides=10, tube=4, rot=(80, 0, 0), dirt=1.5)

    neck(s, SKIN, .050)
    s.limb([(Vector((.079 * sin(a), n + .004 - .026 * max(0, cos(a)) + .006 * sin(3 * a), .004 + .080 * cos(a))), .0135 + .003 * sin(4 * a + 1)) for a in (2 * pi * i / 16 + .5 for i in range(17))],
           RAG, "chest", sides=7, dent=(.004, .03))
    for k in (0, 1):
        s.limb([((.036, n - .022, .082), (.013, .009)), ((.048 + .022 * k, n - .060, .106), (.021, .005)), ((.044 + .046 * k, n - .112 + .02 * k, .116), (.013, .003))], RAG, "chest", sides=5, dent=(.003, .03))
    face = len(s.parts)
    head(s, tint(SKIN, 1.18), eyes="#33291d", brow="#64503c", jaw=.93, wide=.96, nose=1.15, ears=1.05, eye_size=.80, age=1.1, gaunt=1.0, stubble=.90, frown=.45, weather=1.5, dirt=.35)
    for part in s.parts[face:]:
        part["ao"] *= .3                                    # the brim would black the face out
    top, nape = head_point(s, (0, .280, 0)).y, head_point(s, (0, .085, 0)).y
    cut_away(s.parts[face:face + 1], lambda c, n: c[1] > top or c[2] < -.005 and c[1] > nape)
    cut_away([lank_hair(s)], lining())
    with s.at(r[hat], rot=(-8, 0, 4)):
        straw_hat(s, hat)
    with s.held("R"):
        felling_axe(s, tool)
    return dict(sculpt=s, height=rig.height, stride=2.6, clips=motion(rig))


def motion(rig):
    # Weight on one leg, back bent by the day, the axe laid on the shoulder and the other arm hanging.
    rig.stance = dict(hips=(-.022, -.022, 0), hips_r=(2, -8, 3), spine=(5, 0, -3), chest=(6, 4, -1), head=(-5, 6, 1),
                      arm_R=(.30, -.24, .52), elbow_R=(.6, -.9, -.2), aim_R=(.42, .50, -.76), edge_R=(.1, .85, .55),
                      arm_L=(.20, -.90, .16), elbow_L=(.7, -.1, -.8), foot_L=(.050, 0, .08), foot_R=(.02, 0, -.03), splay_L=26, splay_R=12, shrug_L=-7, shrug_R=-4)
    wind = dict(hips=(-.03, -.03, -.05), hips_r=(-5, -26, 0), spine=(-7, -12, 0), chest=(-9, -14, 4), head=(9, 34, 0),
                arm_R=(.02, .46, .40), elbow_R=(1, .1, .2), arm_L=(-.10, .30, .62), elbow_L=(1, -.3, .3), aim_R=(.30, .50, -.80), edge_R=(0, .8, .6), foot_L=(.05, 0, .17), foot_R=(.07, 0, -.12))
    chop = dict(hips=(.01, -.11, .09), hips_r=(12, 10, 0), spine=(12, 8, 0), chest=(11, 8, -2), head=(-20, -14, 0),
                arm_R=(-.24, -.34, .78), elbow_R=(1, -.3, -.2), arm_L=(-.16, -.40, .62), elbow_L=(1, -.4, .1), aim_R=(-.10, -.12, .99), edge_R=(0, -.99, -.1), foot_L=(.06, 0, .27), foot_R=(.07, 0, -.17), toe_R=20)
    rock = dict(chop, hips=(.01, -.095, .07), spine=(9, 6, 0), chest=(8, 6, -2), arm_R=(-.22, -.28, .76), aim_R=(-.08, .06, .99))
    ready = dict(hips=(0, -.05, .02), hips_r=(4, -8, 0), spine=(4, 0, 0), chest=(3, 0, 0), head=(-4, 8, 0), arm_R=(-.06, -.34, .66), elbow_R=(1, -.4, -.2), arm_L=(-.10, -.45, .55), elbow_L=(1, -.4, .1),
                 aim_R=(.05, .55, .72), edge_R=(0, -.5, .8), foot_L=(.05, 0, .17), foot_R=(.06, 0, -.12))
    work = keys(.95, [(0, ready), (.34, wind, "stop"), (.52, chop, "hit"), (.64, rock), (.70, rock), (1, ready)], base=ready, loop=True, impact=.52)
    swing = keys(.76, [(0, {}), (.36, wind, "stop"), (.53, chop, "hit"), (.66, rock, "stop"), (1, {}, "stop")], base=rig.stance, impact=.53)
    grip = lambda t: min(ramp(.04, .22)(t), ramp(.98, .78)(t))        # noqa: E731
    scurry = dict(hips_r=(0, 0, 0), spine=(0, 0, 0), chest=(0, 0, 0), head=(0, 0, 0), foot_L=(.01, 0, 0), foot_R=(.01, 0, 0))
    fall = fall_back(rig, **{"skirt.F": (15, 0, 0), "skirt.B": (-9, 0, 0)})
    after.rig = rig

    def scatter(p, t):
        """The hat rolls off and the axe lands beside the open hand."""
        place(p, "hat", (.22, .085, -1.66), (turn(0, 30, 0) @ turn(8, 0, -6)).to_quaternion(), ramp(.42, .72)(t))
        place(p, "tool", (-.62, .025, -.12), (turn(0, 24, 0) @ turn(0, 0, -60)).to_quaternion(), ramp(.36, .66)(t))
    return {
        "idle": idle(rig, seconds=3.4, breath=1.3, sway=1.6, look=16, extra=lambda t: dict(toe_L=0, aim_R=(.42, .50 + .05 * sin(4 * pi * t), -.76))),
        "walk": run(rig, scurry, stride=2.6, bob=.05, lean=15, arms=.46, swing_R=.12, carry_L=(.26, -.68, .14), carry_R=(.28, -.22, .50), extra=lambda t: dict(elbow_R=(.6, -.9, -.2))),
        "work": both_hands(rig, work, -.21), "attack": both_hands(rig, swing, -.21, hold=grip),
        "hurt": hurt(rig), "dead": after(fall, scatter),
    }
