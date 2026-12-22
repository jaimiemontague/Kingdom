"""Herald: a royal crier who rode through the rain to read this. Crumpled felt cap with one sorry pheasant feather, faded blue and ochre tabard, dented bannered trumpet, stained proclamation."""
from math import cos, exp, pi, sin

from mathutils import Vector
import numpy as np

from roster._townsfolk import Drape, after, cull, down_in, feather, hang, hold, soften, stitches, tabard, warp
from body import ARM, LEG, along, belt, boot, hand, head, head_point, head_space, leg, neck, robe
from kit import M, Sculpt, mix, ragged, rough, smoothstep, tint
from rig import Humanoid, chain, hurt, keys, solve, walk

BLUE, OCHRE, NAVY, MADDER = M.cloth("#56677c"), M.cloth("#ab8a4c"), M.cloth("#2f3c52"), M.cloth("#7c3a32")
WOOL, HOSE, FELT, THREAD = M.cloth("#6a5f50"), M.cloth("#4d463c"), M.cloth("#40362e"), M.cloth("#8f8468")
SKIN, HAIR, BEARD = M.skin("#d3a383"), M.fur("#4a3222"), M.fur("#5a3d28")
LEATHER, DARK_LEATHER, STICK = M.leather("#5f4129"), M.leather("#35261b"), M.wood("#5a412c")
BRASS, IRON, VERDIGRIS = M.metal("#93743c"), M.metal("#5d6266"), "#4c6a58"
PARCHMENT, INK, WAX, SHADE = M.skin("#c9b588"), M.plain("#3a2a1d"), M.plain("#6a211c"), M.plain("#14110e")
HIP, PERCH = (-.41, 1.0, .25), (-.70, .64, .34)      # where he rests the trumpet, and where its bell points


def build():
    rig = r = Humanoid(leg=.96, torso=.97, shoulders=.94, arm=.98, hips=.98)
    s = Sculpt(rig, dirt=1.15)
    c, h = r["chest"].y, r["hips"].y
    rig.stance = _stance(rig)

    # A plain wool coat and hose, wet to the thigh, and riding boots.
    s.body([(h - .02, .150, (.120, .120)), (h + .08, .142, (.122, .112)), (c, .160, (.132, .120)), (c + .10, .170, (.134, .124)), (c + .18, .150, (.112, .112)), (c + .22, .095, .080)], WOOL,
           chain("hips", "spine", "chest", soft=.06), sides=16, square=2.35)
    neck(s, SKIN, .052)
    leg(s, HOSE, radius=.068, ankle=.042)
    robe(s, WOOL, hem=.43, waist=(.150, .128), flare=(.205, .190), folds=8, depth=.055, torn=.06, notches=14, dirt=1.6, dent=(.006, .08), cap_color=tint(WOOL, .3))
    start = len(s.parts)
    boot(s, LEATHER, top=.365, width=.053, length=.25, shaft=.055, cuff=DARK_LEATHER, sole="#1f1610")
    warp(s, start, lambda x, y, z: (.010 * rough((x, y, z), .05) * (y > .06), 0, .010 * rough((z, y, x), .05) * (y > .06)))      # slack leather
    with s.side("LR"):
        for t, k in ((1.44, .064), (1.80, .058)):
            at = along(r, LEG, t)
            s.ring((at.x, at.y, at.z), k, .006, DARK_LEATHER, "shin.L", height=.018, sides=12, tube=4, rot=(5, 0, -4))
            s.box((at.x + k, at.y, at.z + .016), (.010, .026, .022), IRON, "shin.L", bevel=.003)
        f = r["foot.L"]                 # spurs
        s.limb([((f.x + .058, .088, f.z - .005), .006), ((f.x, .092, f.z - .086), .007), ((f.x - .058, .088, f.z - .005), .006)], IRON, "foot.L", sides=5)
        s.limb([((f.x, .092, f.z - .080), .007), ((f.x, .100, f.z - .130), .005)], IRON, "foot.L", sides=5)

    # Sleeves rucked at the elbow, the shirt's cuff showing.
    with s.side("LR"):
        rows = 15
        s.limb([(along(r, ARM, 1.93 * i / rows), (.057 - .017 * (i / rows)) * (1 + .07 * (i % 2) * (.4 + max(0, sin(i * .85))))) for i in range(rows + 1)], WOOL, chain(*ARM, soft=.05),
               sides=11, dent=(.005, .05), dirt=1.2, shape=lambda a, t: 1 + .04 * cos(3 * a + 30 * t))
    with s.arm_space("forearm.L"):
        n = (r["hand.L"] - r["forearm.L"]).length
        s.body([(-n + .042, .042, .044), (-n + .026, .045, .047), (-n + .006, .041, .043)], M.cloth("#a39678"), "forearm.L", sides=14, cap_color=SHADE,
               shape=lambda a, t: 1 + .05 * cos(7 * a), lift=lambda a, t: .016 * t * ragged(a / (2 * pi), 7, 3))
    with s.side("LR"):
        s.limb([(along(r, ARM, 1.75), .031), (along(r, ARM, 1.93), .030), (r["hand.L"], .031), (r["hand.L"].lerp(r.grip("L"), .7), .032)], SKIN, chain("forearm.L", "hand.L", soft=.03), sides=9)
    hand(s, SKIN, size=.96)

    _tabard(s)
    _cowl(s)
    _head(s)
    _satchel(s)
    banner, scroll = _trumpet(s), _scroll(s)
    clips = {name: hang(rig, clip, (banner, scroll), settle=name != "dead") for name, clip in _clips(rig).items()}
    return dict(sculpt=s, height=rig.height, stride=1.25, clips=clips)


def _stance(rig):
    """At ease: trumpet propped on his right hip with the bell in the air, scroll held out on his left."""
    q = dict(hips=(.028, -.018, 0), hips_r=(0, -4, 4), spine=(-1, 2, -4), chest=(-4, 4, -2), head=(2, 2, 4),
             foot_L=(.02, 0, -.02), foot_R=(.075, 0, .085), splay_L=14, splay_R=34)
    q = hold(rig, q, "R", HIP, aim=PERCH, edge=(-.5, -.75, .4), elbow=(1, -.1, -.7))
    return hold(rig, q, "L", (.36, .98, .25), aim=(.74, .05, .66), edge=(.3, -.6, .4), elbow=(.8, -.5, -.7))


def _tabard(s):
    """Halved blue and ochre, with the royal flower on a stitched shield, half worn away."""
    r = s.rig
    c, h, waist, n = r["chest"].y, r["hips"].y, r["hips"].y + .055, r["neck"].y
    outline = [(.470, .222, .218, .208), (h - .17, .210, .200, .188), (h - .05, .186, .168, .156), (waist, .168, .148, .134), (h + .13, .172, .150, .134), (c + .02, .184, .156, .140),
               (c + .11, .186, .152, .142), (c + .17, .164, .128, .130), (c + .205, .130, .106, .106), (n - .020, .090, .082, .086)]
    place, bone = tabard(s, outline, [BLUE, OCHRE], lambda u, y: int(u > .5), (OCHRE, BLUE, .165), waist=waist, seed=7.0, torn=.15, notches=9)
    belt(s, LEATHER, y=waist, size=(.168, .150), height=.032, thick=.009, buckle=BRASS)

    def worn(p, col):                       # the gold thread went first, from the bottom up
        gone = smoothstep(-.10, .25, rough((p[0], p[1], 3), .035) + 2.2 * (c + .052 - p[1]) / .10)
        return mix(col, tint(NAVY, 1.15), gone * .95)

    def patch(points, out, colour, **kw):   # one cut-out of cloth, following the folds under it
        ring = [(x0 + (x1 - x0) * k / 3, y0 + (y1 - y0) * k / 3) for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]) for k in range(3)]
        m = len(ring)
        s.solid([place(x, c + .040 + y, o) for o in (out, out - .007) for x, y in ring], [tuple(range(m)), tuple(range(m, 2 * m))] + [(k, (k + 1) % m, m + (k + 1) % m, m + k) for k in range(m)], colour, bone, crease=50, **kw)
    shield = [(-.088, .090), (-.030, .096), (.030, .093), (.088, .086), (.090, .010), (.066, -.060), (.0, -.118), (-.066, -.060), (-.090, .010)]
    patch(shield, .016, NAVY, dirt=1.4)
    for outline_ in FLEUR:
        patch([(x * .170, y * .180 + .006) for x, y in outline_], .021, OCHRE, dirt=1.2, paint=worn, ao=.4)
    stitches(s, [place(x * .93, c + .040 + y * .93, .019) for x, y in [*shield, shield[0]]], THREAD, bone, gap=.021, length=.009, thick=.0016)


def _cowl(s):
    """A wool hood pushed back and bunched about his neck: soft wet rolls, not a ruff."""
    n = s.rig["neck"].y
    rolls = lambda k: lambda a, t: 1 + .09 * rough((sin(a) * 2, cos(a) * 2, k + t), .9) + .03 * cos(5 * a + k)      # noqa: E731
    s.body([(n - .078, .176, (.142, .138)), (n - .060, .180, (.148, .146)), (n - .030, .158, (.136, .136)), (n - .012, .124, (.112, .116))], MADDER, "chest", sides=26, shape=rolls(1),
           lift=lambda a, t: .040 * ragged(a / (2 * pi), 9, 6) * smoothstep(.4, 0, t), dent=(.006, .05), dirt=1.3, crease=60)
    for y, rx, rz, thick, k in ((-.012, .112, .106, .026, 2.0), (.018, .094, .092, .022, 4.0)):
        s.limb([((rx * (1 + .10 * rough((sin(a), cos(a), k), .8)) * sin(a), n + y + .014 * rough((cos(a), k, sin(a)), .7) - .012 * cos(a), .006 + rz * cos(a)), thick * (1 + .35 * rough((sin(a) * 2, k, cos(a) * 2), .9)))
                for a in (2 * pi * i / 20 for i in range(21))], tint(MADDER, 1.05), chain("chest", "neck", soft=.05), sides=8, front=(0, 1, 0), dent=(.005, .035), crease=70)
    # The hood itself, a limp bag down the back.
    s.body([(n - .175, .012, .010, .012, -.176), (n - .150, .046, .022, .010, -.172), (n - .100, .082, .034, .004, -.158), (n - .040, .100, .044, 0, -.128), (n + .010, .086, .040, 0, -.098)], MADDER, "chest", sides=14,
           shape=rolls(3), dent=(.008, .06), dirt=1.3, crease=70)


def _head(s):
    r = s.rig
    o = r["head"]
    start = len(s.parts)
    head(s, SKIN, brow=BEARD, eyes="#39444a", age=.9, stubble=.75, gaunt=.65, frown=1.05, weather=1.7, nose=1.05, ears=0, jaw=.98, eye_size=.88, white="#b3a48d")
    warp(s, start, lambda x, y, z: (0, -.0035 * smoothstep(.02, .045, abs(x)) * (z > .06) * (abs(y - o.y - .130) < .012), 0))        # tired eyes sag at their outer ends
    cull(s, start, lambda p, n: p[1] > o.y + .195 or p[2] < o.z + (.02 if p[1] > o.y + .03 else -.06))
    soften(s, start, .55)
    # An opening that slides out through his closed lips when he calls (see _talk).
    mouth = r.add("mouth", "head", head_point(s, (0, .045, .10)))
    with head_space(s):
        s.ball((0, .043, .102), (.026, .0135, .014), M.plain("#1c0d0a"), mouth, sides=12, rows=6, ao=0, dirt=0)
        s.box((0, .0515, .108), (.032, .006, .008), M.bone("#9a8b69"), mouth, bevel=.002, ao=0, dirt=0)

        # Short beard: many small tufts lying along the jaw and chin, thin on the cheeks.
        jaw = [(-.050, .040, .066), (-.040, .060, .094), (-.020, .082, .114), (.012, .101, .126), (.050, .114, .126), (.095, .127, .128)]

        def face(a, y, out):
            rx, rz = (float(np.interp(y, [q[0] for q in jaw], [q[k] for q in jaw])) for k in (1, 2))
            k = (abs(sin(a)) ** 2.25 + abs(cos(a)) ** 2.25) ** (-1 / 2.25)
            return ((rx * k + out) * sin(a), y, (rz * k + out + .014 * exp(-(a / .25) ** 2 - ((y + .006) / .02) ** 2)) * cos(a))
        for i in range(74):
            a = ((i * .618) % 1 - .5) * 2.6
            y = -.006 + .062 * (abs(a) / 1.3) ** 1.5 + .017 * ((i % 5) / 2 - 1)
            ln, lean = .017 + .010 * ((i * 7) % 5) / 4, .05 * sin(i * 2.1)
            s.limb([(face(a, y + .008, -.003), .0052), (face(a + lean * .5, y - ln * .4, .0035), .0062), (face(a + lean, y - ln, .0030), .0010)], tint(BEARD, .7 + .5 * ((i * 5) % 7) / 6), "head", sides=4, crease=75, grain="y")
        for k in (-1, 1):
            for i in range(5):
                x = .003 + .0085 * i
                s.limb([((x * k, .077 - .001 * i, .136 - .001 * i), .0040), (((x + .009) * k, .068 - .0015 * i, .1425 - .0016 * i), .0056), (((x + .014) * k, .056 - .004 * i, .137 - .003 * i), .0010)],
                       tint(BEARD, (.85, 1.2, 1.0)[i % 3]), "head", sides=4, crease=75, grain="y")

        # Hair: plastered to the skull, then thin wet tails of it.
        s.body([(.010, .108, (.030, .140)), (.060, .130, (.090, .160)), (.110, .138, (.112, .168)), (.180, .143, (.118, .172)), (.250, .143, (.120, .166)), (.290, .120, .140)], tint(HAIR, .7), "head", sides=18, crease=75, grain="y")
        for i in range(44):
            k = i / 43
            a = pi * (.30 + 1.40 * k) + .05 * sin(i * 2.7)
            low = (-.030, .010, -.058, -.012)[i % 4] - .030 * max(0, -cos(a)) + .030 * (abs(cos(a)) < .5)
            side = lambda y, out, turn=0.0: ((.138 + out - .018 * smoothstep(.08, -.05, y)) * sin(a + turn), y, (.150 if cos(a) > 0 else .168 + out - .030 * smoothstep(.08, -.05, y)) * cos(a + turn))     # noqa: E731
            bend = .10 * sin(i * 1.9)
            s.limb([(side(.268, -.004), (.012, .005)), (side(.150, .012, bend * .3), (.0125, .0075)), (side(.070, .010 + .006 * (i % 2), bend), (.0095, .0070)), (side(low, .008 + .010 * (i % 3), bend * 1.6), (.0015, .0015))],
                   tint(HAIR, .75 + .65 * ((i * 5) % 7) / 6), "head", sides=5, front=lambda j, a=a: (sin(a), 0, cos(a)), crease=75, grain="y")
        for x, drop, lean in ((-.066, .052, .012), (-.040, .034, -.010), (.052, .044, .016), (.078, .066, .006)):      # wisps stuck to his forehead
            s.limb([((x, .236, .138), (.0065, .004)), ((x + lean * .5, .236 - drop * .6, .150), (.0055, .004)), ((x + lean, .236 - drop * 1.25, .148), .001)], tint(HAIR, 1.05), "head", sides=4, crease=75, grain="y")
        _cap(s)
    pts = [head_point(s, p) for p in ((.150, .240, .070), (.200, .330, .010), (.238, .372, -.110), (.262, .335, -.250), (.268, .232, -.350))]
    feather(s, pts, .028, M.fur("#8a6b45"), "head", bars="#33251a", top=(.88, .45, .15), rows=26, seed=3)


def _cap(s):
    """Felt that has been rained on, slept on and sat on. Inside ``head_space``."""
    crown = [(.225, .162, .176), (.262, .161, .175), (.296, .151, .164), (.326, .134, .146), (.352, .112, .122), (.371, .083, .090), (.381, .048, .052), (.383, .004, .004)]
    with s.at((.004, -.004, -.008), rot=(-3, 0, -6)):
        s.body([(y, rx, rz, .022 * smoothstep(.29, .38, y), -.030 * smoothstep(.29, .38, y)) for y, rx, rz in crown], FELT, "head", sides=26, dent=(.014, .070), cuts=1, crease=75, fade=(.8, 1.05),
               shape=lambda a, t: 1 + .035 * cos(4 * a + 1.2) * smoothstep(.1, .5, t) - .22 * smoothstep(.3, .75, t) * max(0, cos(a - 5.9)) ** 5)

        def brim(u, v):                 # turned up all round, but it has given way over one eye
            a = 2 * pi * u
            down = max(0, cos(a - .50)) ** 5
            y = .222 + (.066 + .016 * sin(3 * a + 1)) * v * (1 - 1.15 * down) + .010 * rough((sin(a), cos(a), v), .5)
            r = 1 + (.17 + .14 * down) * v ** .7 + .025 * sin(5 * a) * v
            return (.155 * r * sin(a), y - .020 * ragged(u, 11, 2) * v, .170 * r * cos(a))
        s.sheet(brim, 34, 4, .010, tint(FELT, 1.25), "head", dent=(.004, .05), crease=70, dirt=1.4)


def _satchel(s):
    """Commissions waiting for takers, in a bag hung from his belt behind the left hip."""
    h = s.rig["hips"].y
    for x, z in ((.182, -.050), (.128, -.128)):
        s.limb([((x * .92, h + .078, z * .92), (.011, .004)), ((x * 1.04, h + .055, z * 1.04), (.011, .004)), ((x * 1.05, h + .015, z * 1.05), (.011, .004))], LEATHER, "hips", sides=4, front=(x, 0, z))
    with s.at((.170, h - .045, -.105), rot=(0, 122, 4)):
        s.box((0, 0, 0), (.160, .150, .066), LEATHER, "hips", bevel=.016, taper=(.94, .8), cuts=1, dent=(.007, .06), dirt=1.4)
        s.sheet(lambda u, v: ((u - .5) * (.172 - .02 * v), .078 - .105 * v - .018 * ragged(u, 4, 2) * v, .020 + .030 * sin(pi * min(1, v * .9 + .1)) + .004 * sin(u * 9)), 6, 5, .007, DARK_LEATHER, "hips", dirt=1.3)
        s.limb([((.020, .030, .053), (.010, .003)), ((.022, -.045, .046), (.009, .003))], LEATHER, "hips", sides=4)
        s.box((.021, -.012, .052), (.028, .022, .008), BRASS, "hips", bevel=.003)
        for px, tall, lean in ((-.045, .13, 11), (.002, .155, -3), (.040, .115, -14)):
            with s.at((px, .050, -.004), rot=(4, 0, lean)):
                s.limb([((0, 0, 0), .019), ((.002, tall * .5, 0), (.018, .021)), ((0, tall, .002), .020)], PARCHMENT, "hips", sides=9, crease=40, cap_color=tint(PARCHMENT, .35), dent=(.003, .03), dirt=1.8)
                s.limb([((0, tall * .55, 0), .0215), ((0, tall * .62, 0), .0215)], MADDER, "hips", sides=9, crease=40)


def _trumpet(s):
    """Points along +Z from his right fist: mouthpiece behind, bell in front, banner hanging between."""
    r = s.rig

    def tarnish(p, col):
        return mix(tint(col, .85 + .3 * rough(p, .09)), VERDIGRIS, .75 * smoothstep(.22, .55, rough((p[0], p[1], p[2] * .6), .045, 2)))
    with s.held("R"):
        s.lathe([(.016, -.315), (.018, -.300), (.009, -.275), (.011, -.20), (.0125, 0), (.0118, .14), (.0135, .30), (.0130, .42), (.0145, .56)], BRASS, "hand.L", rot=(90, 0, 0), sides=9, crease=50, paint=tarnish, dent=(.0015, .06))
        bell = [(.54, .0145), (.59, .018), (.64, .024), (.69, .036), (.72, .050), (.742, .068), (.760, .092), (.768, .106), (.778, .107), (.778, .098), (.755, .066), (.710, .036), (.64, .014)]
        s.lathe([(k, z) for z, k in bell], [BRASS] * 9 + [tint(BRASS, .55), tint(BRASS, .22)], "hand.L", rot=(90, 0, 0), sides=26, crease=45, paint=tarnish,
                shape=lambda a, t: 1 - .26 * max(0, cos(a - .9)) ** 9 * smoothstep(.35, .6, t) + .025 * cos(3 * a), dent=(.004, .05))
        for z, k in ((-.16, .018), (.10, .019), (.56, .022)):
            s.lathe([(k * .7, -.014), (k, -.006), (k * .95, .008), (k * .7, .014)], tint(BRASS, .8), "hand.L", center=(0, 0, z), rot=(90, 0, 0), sides=9, crease=50)
        s.limb([((0, 0, -.06), .0165), ((0, 0, .055), .0175)], DARK_LEATHER, "hand.L", sides=8, dent=(.002, .02))
    grip = r.grip("R")
    d = Drape(r, "banner", "hand.R", grip + Vector((0, 0, .135)), (0, 0, 1), down_in(r, "hand.R"), .39, .43)

    def cloth(u, v, lift=0.0):
        sag = .020 * sin(pi * ((u * 4) % 1)) * (1 - v) ** 2          # slack between its ties
        fork = .15 * smoothstep(.55, 1, v) * abs(cos(pi * u)) ** .8 - .02
        torn = .15 * ragged(u, 9, 5) * smoothstep(.70, 1, v)
        return d.point(u, .035 + sag + v * (1 + fork - torn) * .86, lift + (.016 * sin(u * 7 + v * 5) + .010 * sin(u * 17 + 2)) * (.2 + v))
    border = lambda u, v: int(abs(u - .5) > .43 or v < .08)          # noqa: E731
    s.sheet(lambda u, v: tuple(cloth(u, v)), 18, 12, .007, [MADDER, tint(MADDER, .62)], d.weights, colors=border, crease=65, fade=(.72, 1.05), ao=.5, dirt=1.3, dent=(.003, .05))
    for side in (-1, 1):                # the royal flower again, what is left of the paint
        def worn(p, col, side=side):
            return mix(col, tint(MADDER, .95), .95 * smoothstep(.0, .30, rough(p, .04, side)))
        for outline in FLEUR:
            m = len(outline)
            pts = [cloth(.5 + x * .66, .47 - y * .55, side * out) for out in (.007, .001) for x, y in outline]
            s.solid(pts, [tuple(range(m)), tuple(range(m, 2 * m))] + [(k, (k + 1) % m, m + (k + 1) % m, m + k) for k in range(m)], OCHRE, d.weights, ao=.3, paint=worn, crease=50)
    for i in range(4):                  # tied on with thong
        s.ring(tuple(d.point(i / 4 + .125 * (i > 0) + .02, .012)), (.018, .022), .0045, DARK_LEATHER, "hand.R", rot=(90, 0, 14 * (i - 1.5)), sides=8, tube=4)
    return d


FLEUR = [       # the royal flower in five cut-outs, about 1 tall
    [(0, .52), (.07, .36), (.125, .20), (.09, .02), (.05, -.10), (-.05, -.10), (-.09, .02), (-.125, .20), (-.07, .36)],
    [(.07, -.10), (.12, .06), (.20, .20), (.31, .27), (.42, .20), (.41, .05), (.33, -.02), (.29, .05), (.33, .11), (.26, .13), (.20, .02), (.17, -.10)],
    [(-.17, -.10), (-.20, .02), (-.26, .13), (-.33, .11), (-.29, .05), (-.33, -.02), (-.41, .05), (-.42, .20), (-.31, .27), (-.20, .20), (-.12, .06), (-.07, -.10)],
    [(-.20, -.12), (.20, -.12), (.20, -.20), (-.20, -.20)],
    [(-.07, -.22), (.07, -.22), (.17, -.38), (.06, -.35), (0, -.48), (-.06, -.35), (-.17, -.38)],
]


def _scroll(s):
    """A proclamation on one plain stick; its foot curls up by itself. He reads the -normal face, the ink shows through on the other."""
    r = s.rig
    with s.held("L"):
        s.limb([((0, .002, -.070), .010), ((0, 0, .15), .012), ((.002, 0, .415), .010)], STICK, "hand.L", sides=7)
        s.limb([((0, 0, .066), (.021, .019)), ((0, 0, .22), .022), ((0, 0, .376), (.019, .022))], tint(PARCHMENT, .9), "hand.L", sides=10, crease=40, dent=(.003, .04), cap_color=tint(PARCHMENT, .4), dirt=1.6)
    d = Drape(r, "scroll", "hand.L", r.grip("L") + Vector((0, 0, .072)), (0, 0, 1), down_in(r, "hand.L"), .296, .42, strips=2)

    def page(u, v, out=0.0):
        """v 0 to 1 is the flat of the page, 1 to 1.4 the curl at its foot."""
        a = max(0.0, v - 1) * 15
        k = .030 - .010 * max(0, v - 1)
        lean = .014 * sin(pi * min(1, v)) + .012 * (u - .5) ** 2 * 4 * min(1, v * 2) + .005 * rough((u * 2, v * 2, 0), .8)
        return d.point(u, .02 + .84 * min(1, v) + k * sin(a) / d.drop, -(lean + k * (1 - cos(a))) - out)

    def edge(u, v):
        a = (u - .5) * 2
        return .5 + a * .5 * (1 - .05 * ragged(v, 10, 2 + (a > 0)) * abs(a) ** 6)

    def stained(p, col):
        q = d.into @ (Vector(p) - d.start)
        u, v = q.x / d.width, q.y / d.drop
        burnt = smoothstep(.40, .52, abs(u - .5) + .04 * rough((u, v, 0), .15))
        rain = smoothstep(.10, .45, rough((u * 1.2, v * 1.6, 3), .42))
        return mix(tint(col, 1 - .10 * rain), "#6b4a2a", .55 * burnt + .30 * rain * smoothstep(-.1, .3, rough((u, v, 9), .16)))
    s.sheet(lambda u, v: tuple(page(edge(u, v), 1.4 * v)), 10, 24, .0045, PARCHMENT, d.weights, crease=75, ao=.45, paint=stained, dirt=.9)
    # A big initial and a clerk's uneven hand; two lines have run in the wet.
    for side, tone in ((1, INK), (-1, mix(PARCHMENT, INK, .55))):
        for line in range(9):
            v, u, i = .15 + .083 * line, .12 if line > 2 else .30, 0
            while u < (.88 if line % 4 < 3 else .60):
                wide = .055 + .10 * abs(sin(line * 5.1 + i * 2.3))
                end = min(.90, u + wide)
                tall = .011 + .006 * abs(sin(i * 3.7 + line)) + .010 * (line in (4, 5) and i > 1)
                wob = .004 * sin(i * 2 + line)
                ink = [page(a, b, side * (.0036 if side > 0 else .0052)) for a, b in ((u, v + wob), (end, v + wob * .3), (end, v + tall + wob * .3), (u, v + tall + wob))]
                ink.append(page((u + end) / 2, v + tall / 2, side * .0010))
                s.solid(ink, [(0, 1, 2, 3), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], mix(tone, PARCHMENT, .45) if line in (4, 5) and i > 1 else tone, d.weights, ao=0, dirt=0)
                u, i = end + .022, i + 1
        big = [page(a, b, side * .004) for a, b in ((.12, .14), (.17, .13), (.25, .15), (.24, .24), (.25, .36), (.13, .35), (.15, .25))]
        s.solid([*big, page(.19, .25, side * .001)], [tuple(range(7))] + [(i, (i + 1) % 7, 7) for i in range(7)], WAX if side > 0 else mix(PARCHMENT, WAX, .4), d.weights, ao=0, dirt=0)
    # The seal, cracked, on a tag.
    at = page(.70, .93, .010)
    s.limb([(page(.70, .86, .005), (.010, .002)), (page(.71, 1.0, .010), (.010, .002)), (at + d.down * .062 - d.normal * .012, (.010, .002))], tint(MADDER, .8), d.weights, sides=4, front=tuple(d.normal))
    ring = [at + d.pole * (.030 + .004 * sin(k * 2.2)) * cos(k * pi / 5) + d.down * (.030 + .004 * cos(k * 1.7)) * sin(k * pi / 5) for k in range(10)]
    s.solid([*ring, at - d.normal * .012, at + d.normal * .006], [(k, (k + 1) % 10, 10) for k in range(10)] + [(k, (k + 1) % 10, 11) for k in range(10)], WAX, d.weights, ao=.3)
    return d


# -------------------------------------------------------------------------- clips
def _talk(rig, clip, gape):
    """Part his lips. gape(t): 0 closed, 1 calling."""
    return after(rig, clip, lambda p, t: p.move("mouth", (0, 0, .0215 * gape(t))))


def _clips(rig):
    ready = rig.stance
    # Idle: unroll the news, read it out, sell it to the crowd with a flourish of the trumpet.
    look = dict(hips=(-.026, -.016, 0), hips_r=(0, 5, -4), spine=(1, -2, 4), chest=(-3, -4, 2), head=(0, -26, -4), foot_L=(.02, 0, -.02), foot_R=(.075, 0, .085))
    look = hold(rig, hold(rig, look, "R", (-.43, 1.01, .24), aim=(-.74, .62, .30), edge=(-.5, -.75, .4)), "L", (.36, 1.01, .28), aim=(.66, .10, .72), edge=(.3, -.6, .4))
    read = dict(hips=(.02, -.024, .01), hips_r=(2, 6, 3), spine=(3, 2, -2), chest=(2, 4, 0), head=(17, 4, 3))
    read = hold(rig, hold(rig, read, "R", (-.41, .99, .24), aim=(-.72, .64, .32), edge=(-.5, -.75, .4)), "L", (.215, 1.21, .44), aim=(-.93, .04, .28), edge=(.1, -.5, .9), elbow=(.9, -.5, -.3))
    nod = {**read, "head": (9, -14, 3), "chest": (0, 0, 0), "hips": (.026, -.016, 0)}
    call = dict(hips=(-.02, .004, .02), hips_r=(-2, -10, -3), spine=(-5, -4, 2), chest=(-9, -6, 5), head=(-10, -8, -4), toe_L=10, foot_L=(.02, 0, -.03), foot_R=(.075, 0, .085), shrug_R=14)
    call = hold(rig, hold(rig, call, "R", (-.44, 1.60, .20), aim=(-.62, .78, .20), edge=(-.6, -.3, .7), elbow=(1, -.2, -.2)), "L", (.52, 1.16, .24), aim=(.62, .20, .70), edge=(.5, -.5, .5))
    shake = {**call, "hips": (-.02, -.022, .02), "toe_L": 0, "chest": (-6, -2, 4), "head": (-8, 12, -4)}
    news = keys(4.6, [(0, {}), (.10, look), (.24, read, "stop"), (.33, nod), (.42, read), (.50, nod), (.60, call, "stop"), (.67, shake), (.74, call, "stop"), (.90, {})], base=ready, loop=True)
    chatter = lambda t: .5 - .5 * cos(2 * pi * (t - .24) * 14) if .24 < t < .74 else 0.0     # noqa: E731

    def lips(q):
        """Where the mouthpiece must be for this pose of the head."""
        return solve(rig, q).world_pos("head", (0, .037, .120))

    def blow(q, aim):
        aim = Vector(aim).normalized()
        q = hold(rig, q, "L", (.36, 1.06, .16), aim=(.62, .1, .75), edge=(.3, -.6, .4))
        return hold(rig, q, "R", lips(q) + aim * .312, aim=aim, edge=(-.35, -.9, .1), elbow=(1, -.4, -.2))
    breathe = blow(dict(hips=(0, -.02, -.03), hips_r=(-3, 0, 0), spine=(-7, 0, 0), chest=(-10, 0, 0), head=(4, 0, 0), foot_L=(.03, 0, .02), foot_R=(.05, 0, -.05)), (0, .10, 1))
    blast = blow(dict(hips=(0, -.035, .04), hips_r=(2, 0, 0), spine=(-5, 0, 0), chest=(-6, 0, 0), head=(-16, 0, 0), foot_L=(.03, 0, .10), foot_R=(.05, 0, -.05), shrug_L=6, shrug_R=10), (0, .42, 1))
    fanfare = keys(.95, [(0, {}), (.36, breathe, "stop"), (.50, blast, "hit"), (.62, blow({**blast, "head": (-13, 0, 0)}, (0, .36, 1))), (.74, blast, "stop"), (1, {}, "stop")],
                   base=ready, impact=.50)
    strut = dict(hips=(0, -.012, 0), hips_r=(0, 0, 0), spine=(-2, 0, 0), chest=(-3, 0, 0), head=(2, 0, 0), foot_L=(.0, 0, 0), foot_R=(.0, 0, 0), splay_L=16, splay_R=16)
    return {"idle": _talk(rig, news, chatter),
            "walk": walk(rig, strut, stride=1.25, bob=.034, lean=-1, lift=.17, arms=.20, twist=9, sway=.028, swing_L=.7, swing_R=.25),
            "attack": fanfare, "hurt": hurt(rig, power=1.15), "dead": _swoon(rig, ready)}


def _swoon(rig, ready):
    """Goes down like an actor: hand to the brow, a turn on one heel, flat on his back."""
    leg_len = rig.leg_len
    reel = dict(hips=(.05, -.03, -.04), hips_r=(-4, 16, 6), spine=(-10, 6, 6), chest=(-12, 8, 6), head=(-18, 14, 8), foot_L=(.03, 0, -.04), foot_R=(.10, 0, .10), toe_L=12)
    reel = hold(rig, hold(rig, reel, "L", (.12, 1.53, .19), aim=(-.8, .5, .3), edge=(0, .4, 1), elbow=(1, .2, .2)), "R", (-.58, 1.10, .10), aim=(-.7, .5, .3), edge=(-.5, -.7, .3))
    fold = dict(hips=(.04, -leg_len * .30, -.08), hips_r=(-10, 10, 0), spine=(-12, 0, 4), chest=(-10, 4, 0), head=(-20, 10, 4), arm_L=(.55, .10, .35), arm_R=(.75, -.05, .15), foot_R=(.09, 0, .10))
    lie = dict(root=(0, .125, -leg_len * .55), root_r=(-87, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-3, 0, 0), chest=(-3, 0, 0), head=(28, 30, 0), free=1.0,
               foot_L=(.04, .16, .20), foot_R=(.10, .0, .02), toe_L=0, toe_R=22, splay_L=12, splay_R=34, **{"skirt.F": (24, 0, 0)})
    lie = hold(rig, lie, "R", (-.56, .13, -1.02), aim=(-.62, .0, -.40), edge=(-.5, .2, .4), elbow=(.4, -.4, -.4))
    lie = hold(rig, lie, "L", (.52, .14, -.80), aim=(.80, .0, .50), edge=(.6, 0, .4), elbow=(.4, -.4, -.4))
    kick = {**lie, "foot_L": (.04, .34, .30), "root": (0, .150, -leg_len * .55)}
    return keys(1.25, [(0, {}), (.26, reel, "stop"), (.44, fold), (.66, kick, "hit"), (.76, {**kick, "foot_L": (.04, .30, .27)}), (.90, lie, "stop"), (1, lie, "stop")], base=ready)
