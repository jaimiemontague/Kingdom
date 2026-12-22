"""Herald: the town crier. Red beret with a cream ostrich plume, parti-coloured blue and gold tabard, long bannered trumpet, quest scroll."""
from math import cos, pi, sin

from mathutils import Vector

from roster._townsfolk import Drape, after, bead, down_in, fist, fleur, hang, hold, lids, ostrich, painted, ruff, soften
from body import ARM, LEG, along, boot, head, head_space, leg, neck
from kit import Sculpt, mix, smoothstep, tint
from rig import Humanoid, chain, hurt, keys, solve, walk

BLUE, GOLD, NAVY = "#2450a4", "#dfa62c", "#1a3170"
RED, DEEP_RED, CREAM, LINEN = "#b9262e", "#7c1a22", "#f1e2bd", "#eee9dd"
SKIN, HAIR, BRASS, PARCHMENT = "#efb891", "#a35a26", "#d9a035", "#ecdcb0"
LEATHER = "#6d3f25"
GILT = "#f2bd3f"
HIP, PERCH = (-.41, 1.0, .25), (-.70, .64, .34)      # where he rests the trumpet, and where its bell points


def build():
    rig = r = Humanoid(leg=.96, torso=.97, shoulders=.94, arm=.98, hips=.98)
    s = Sculpt(rig)
    c, h = r["chest"].y, r["hips"].y
    rig.stance = _stance(rig)

    # Doublet, paned trunk hose and one leg of each colour.
    s.body([(h - .06, .128, .100), (h + .06, .136, .106), (c, .148, .110), (c + .10, .158, .118), (c + .18, .146, .108), (c + .22, .095, .080)], NAVY,
           chain("hips", "spine", "chest", soft=.06), sides=14, square=2.35)
    neck(s, SKIN, .052)
    for which, tone in (("L", GOLD), ("R", BLUE)):
        leg(s, tone, radius=.066, ankle=.042, which=which)
    with s.side("LR"):
        x, z = r["thigh.L"].x, 0
        painted(s, [(h - .235, .062, .064, x + .006, z), (h - .220, .084, .090, x + .006, z), (h - .165, .104, .116, x + .004, z), (h - .090, .106, .120, x, z),
                    (h - .020, .090, .108, x - .006, z), (h + .040, .070, .090, x - .016, z)],
                lambda a, row: int((a + 11) / 22.5) % 2, [BLUE, GOLD], chain("hips", "thigh.L", soft=.07), sides=16, crease=25,
                shape=lambda a, t: 1 + .045 * cos(16 * a) * sin(pi * t), fade=(.78, 1.05))
        s.ring((x + .006, h - .236, z), (.066, .070), .012, GOLD, "thigh.L", height=.026, sides=14, tube=4)
        knee = along(r, LEG, 1.06)
        s.ring(tuple(knee), (.060, .064), .009, RED, "shin.L", height=.026, sides=12, tube=4)
        s.box((knee.x + .066, knee.y - .012, knee.z), (.012, .050, .036), RED, "shin.L", bevel=.004, rot=(0, 0, 8))
    boot(s, RED, top=0, width=.052, length=.25, toe=.92, sole=LEATHER)
    with s.side("LR"):
        f = r["foot.L"]
        s.limb([((f.x, .085, f.z - .058), (.046, .030)), ((f.x, .098, f.z - .01), (.050, .052)), ((f.x, .090, f.z + .055), (.046, .024))], RED, "foot.L", sides=10, front=(0, 0, 1))
        s.box((f.x, .092, f.z + .070), (.044, .026, .020), GOLD, "foot.L", bevel=.005, rot=(38, 0, 0))

    _tabard(s)
    _sleeves(s)
    fist(s, SKIN, size=1.04)
    with s.side("LR"):
        bead(s, tuple(r["hand.L"]), .037, SKIN, "hand.L", sides=8)
    n = r["neck"]
    ruff(s, LINEN, (0, n.y + .018, .006), .060, .158, wave=.024, rise=.018, folds=13, rot=(5, 0, 0))
    s.body([(n.y - .020, .112, .100), (n.y + .004, .118, .110), (n.y + .012, .080, .078)], tint(LINEN, .90), "neck", sides=14)
    _head(s)
    _satchel(s)
    banner, scroll = _trumpet(s), _scroll(s)
    clips = {name: hang(rig, clip, (banner, scroll), settle=name != "dead") for name, clip in _clips(rig).items()}
    return dict(sculpt=s, height=1.70, stride=1.25, clips=clips, ao=dict(ao_strength=.60))


def _stance(rig):
    """At ease: trumpet propped on his right hip with the bell in the air, scroll held out on his left."""
    q = dict(hips=(.028, -.018, 0), hips_r=(0, -4, 4), spine=(-1, 2, -4), chest=(-4, 4, -2), head=(2, 2, 4),
             foot_L=(.02, 0, -.02), foot_R=(.075, 0, .085), splay_L=14, splay_R=34)
    q = hold(rig, q, "R", HIP, aim=PERCH, edge=(-.5, -.75, .4), elbow=(1, -.1, -.7))
    return hold(rig, q, "L", (.36, .98, .25), aim=(.74, .05, .66), edge=(.3, -.6, .4), elbow=(.8, -.5, -.7))


def _tabard(s):
    """Stiff front and back cloths, halved blue and gold, with a gold flower on a blue shield."""
    r = s.rig
    h, c, top = r["hips"].y, r["chest"].y, r["shoulder.L"].y + .035
    hem = h - .27
    trunk = chain("hips", "spine", "chest", soft=.06)

    for z, flap in ((1, "skirt.F"), (-1, "skirt.B")):
        def bone(p, flap=flap):
            return trunk(p) if p[1] > h + .06 else ("hips", flap, smoothstep(h + .06, h - .06, p[1]))

        def cloth(u, v, z=z):
            a = (u - .5) * 2
            a, v = a * (1.24 - .24 * a * a), v * (1.45 - .45 * v)       # finer cells along the trim
            y = top + (hem - top) * v
            up = smoothstep(c - .02, top, y)
            wide = .150 - .048 * up + .030 * smoothstep(h + .1, hem, y)
            out = (.146 if z > 0 else .132) - .062 * up ** 2 + .045 * smoothstep(h + .12, hem, y) + .012 * cos(pi * a * 2.5) * smoothstep(h + .05, hem, y)
            return (a * wide, y + .012 * abs(a) * up, z * (out - .040 * abs(a) ** 2.2))
        edge = lambda u, v: abs(u - .5) > .4 or v > .88       # noqa: E731
        s.sheet(cloth, 8, 9, .016, [BLUE, GOLD], bone, colors=lambda u, v: int((u > .5) == edge(u, v)), crease=50, fade=(.84, 1.06))
        # Fringe along the hem, in the other colour.
        for i in range(9):
            a = cloth((i + .5) / 9, 1.0)
            s.box((a[0], a[1] - .012, a[2]), (.020, .032, .012), RED, flap, bevel=0, taper=(1.1, 1))
        with s.at((0, c + .045, z * (.158 if z > 0 else .144)), rot=(-3 * z, 0 if z > 0 else 180, 0)):
            s.plate([(-.092, .085), (0, .098), (.092, .085), (.094, -.015), (.060, -.080), (0, -.125), (-.060, -.080), (-.094, -.015)], .014, GOLD, "chest", bevel=.005)
            s.plate([(-.078, .073), (0, .084), (.078, .073), (.080, -.012), (.050, -.069), (0, -.107), (-.050, -.069), (-.080, -.012)], .014, NAVY, "chest", at=(0, 0, .006), bevel=.003)
            fleur(s, .150, GILT, "chest", at=(0, -.004, .017), thick=.014)
    # A yoke joins the two cloths over the shoulders; a gold cord ties them at the waist.
    painted(s, [(top - .085, .160, (.140, .128)), (top - .070, .164, (.142, .130)), (top - .020, .140, (.118, .116)), (top + .022, .098, .092), (top + .040, .070, .070)],
            lambda a, row: int((a > 180) == (row > 0)), [BLUE, GOLD], "chest", sides=18, square=2.3, fade=(.88, 1.06))
    s.ring((0, h + .055, .004), (.166, .160), .012, GILT, "hips", sides=18, tube=5, crease=40)
    for x, drop in ((.030, .13), (.052, .10)):
        s.tube([(x, h + .055, .176), (x + .006, h + .0, .186), (x + .008, h + .055 - drop, .200)], .008, GILT, "skirt.F", per=2, sides=5)
        s.lathe([(.006, .012), (.016, -.002), (.013, -.020), (.019, -.052)], GILT, "skirt.F", center=(x + .008, h + .05 - drop, .202), sides=7)
    # Chain of office.
    loop = [(.128, top - .015, .078), (.108, top - .060, .128), (.056, top - .092, .152), (0, top - .104, .160)]
    for i in range(11):
        t = i / 10 * 2
        k = 1 if t <= 1 else -1
        u = (t if t <= 1 else 2 - t) * 3
        j = min(int(u), 2)
        p = Vector(loop[j]).lerp(Vector(loop[j + 1]), u - j)
        bead(s, (p.x * k, p.y, p.z), (.018, .014, .012), GILT, "chest", sides=5, rows=3)


def _sleeves(s):
    """Paned puffs over tight blue sleeves with a linen frill at the wrist."""
    r = s.rig
    elbow = (r["forearm.L"] - r["arm.L"]).length
    wrist = elbow + (r["hand.L"] - r["forearm.L"]).length
    with s.arm_space("arm.L"):
        s.body([(.02, .046, .046), (-.10, .050, .052), (-elbow, .044, .046), (-elbow - .06, .046, .048), (-wrist + .02, .036, .037), (-wrist - .006, .038, .039)], NAVY,
               chain(*ARM, soft=.045), sides=12, fade=(.86, 1.05))
        painted(s, [(-.215, .050, .052), (-.200, .074, .080), (-.150, .096, .104), (-.085, .104, .113), (-.020, .096, .104), (.035, .070, .078, -.010, 0), (.065, .036, .044, -.022, 0)],
                lambda a, row: int((a + 11) / 22.5) % 2, [BLUE, GOLD], "arm.L", sides=16, crease=25,
                shape=lambda a, t: 1 + .05 * cos(16 * a) * sin(pi * t), fade=(.80, 1.08))
        s.ring((0, -.212, 0), (.053, .055), .011, RED, "arm.L", height=.024, sides=12, tube=4)
        for i in range(3):
            bead(s, (.046 - .002 * i, -elbow - .050 - .042 * i, .010), .010, GILT, "forearm.L", sides=5, rows=3)
        ruff(s, LINEN, (0, -wrist + .008, 0), .034, .064, wave=.010, folds=6, thick=.008, bone="forearm.L")


def _head(s):
    r = s.rig
    start = len(s.parts)
    head(s, SKIN, brow=tint(HAIR, .75), eyes="#2f6a6a", lips=SKIN, nose=.80, jaw=.98)
    soften(s, start, .35)
    mouth = r.add("mouth", "head", r["head"] + Vector((0, .055, .13)))
    with head_space(s):
        lids(s, tint(SKIN, .95), lower=-.001, tilt=-.003)
        # A big open laugh; it can slide shut (see _talk).
        s.plate([(-.054, .018), (0, .011), (.054, .018), (.046, -.012), (.024, -.034), (-.024, -.034), (-.046, -.012)], .016, "#5b1a1c", mouth, at=(0, .056, .138), bevel=.003, ao=.2)
        s.plate([(-.046, .015), (0, .009), (.046, .015), (.040, .000), (0, -.004), (-.040, .000)], .010, "#fbf6ea", mouth, at=(0, .056, .144), bevel=.002, ao=.1)
        bead(s, (0, .030, .140), (.022, .008, .010), "#c65a52", mouth, sides=8, rows=4, ao=.2)
        s.tube([(-.052, .060, .132), (0, .046, .141), (.052, .060, .132)], .0065, mix(SKIN, "#7c2420", .85), "head", per=2, sides=5, ao=.3)
        # A cap of hair with loose locks that curl up at their ends.
        s.body([(.02, .122, (.030, .150)), (.10, .152, (.060, .172)), (.20, .158, (.085, .176)), (.29, .142, (.120, .156)), (.335, .080, .090)], tint(HAIR, .80), "head", sides=16, crease=70)
        for i in range(17):
            low = i % 2
            a = pi * (.24 + 1.52 * i / 16)
            x, z, sway = sin(a), cos(a), .10 * sin(i * 2.3)
            y = (.215, .150)[low]
            ring = lambda out, dy, turn=0.0: ((.150 + out) * sin(a + turn), y + dy, (.162 + out) * cos(a + turn))       # noqa: E731
            s.limb([(ring(0, .035 + .035 * (x < 0)), (.030, .016)), (ring(.020, -.020, sway * .4), (.040, .026)), (ring(.012, -.080, sway), (.036, .025)), (ring(.030, -.122, sway * 1.3), (.027, .020)),
                    (ring(.058, -.146, sway * 1.7), (.007, .006))], (HAIR, mix(HAIR, "#e09a4a", .30), tint(HAIR, .88))[i % 3], "head", sides=5, front=(x, 0, z), crease=70)
        for x, y, z, lean in ((-.142, .290, .070, -.012), (-.100, .262, .120, -.030), (-.050, .272, .146, -.026), (.030, .268, .150, .030), (.085, .250, .134, .034)):
            s.limb([((x, y, z), (.028, .014)), ((x + lean * .6, y - .030, z + .012), (.028, .016)), ((x + lean * 1.5, y - .050, z + .004), (.016, .012)), ((x + lean * 1.7, y - .036, z + .012), (.005, .005))],
                   HAIR, "head", sides=6, crease=60)
        # Beret: a fat rolled brim under a soft crown, tipped over his left ear.
        with s.at((.010, .262, -.012), rot=(-7, 0, -13)):
            s.ring((0, .0, 0), (.166, .178), .036, RED, "head", sides=22, tube=6, crease=70)
            s.body([(.0, .165, .175), (.045, .212, .222, .012, -.008), (.082, .218, .228, .020, -.014), (.118, .180, .190, .024, -.018), (.140, .100, .108, .024, -.020), (.146, .012, .012, .024, -.020)],
                   [RED, mix(RED, "#ff6a4a", .12)], "head", sides=20, shape=lambda a, t: 1 + .035 * cos(7 * a + 1) * (1 - t), crease=60, fade=(.74, 1.12))
    root = r["head"] + Vector((-.142, .318, .118))
    pts = [root, root + Vector((-.050, .125, -.055)), root + Vector((-.070, .175, -.210)), root + Vector((-.072, .095, -.370)), root + Vector((-.078, -.060, -.450))]
    bones = r.dangle("plume", "head", pts, stiff=.72, drag=.6, limit=(-25, 45))
    ostrich(s, [tuple(p) for p in pts], [.050, .098, .118, .104, .055], CREAM, chain("head", *bones, soft=.05), rows=14, top=(-.35, .25, 1), light="#fff6dc", droop=.45)
    s.lathe([(.001, -.012), (.030, -.010), (.034, .004), (.018, .014), (.001, .018)], GILT, "head", center=tuple(root + Vector((.006, -.014, .020))), rot=(74, -40, 0), sides=10)
    bead(s, tuple(root + Vector((-.002, -.010, .032))), .012, "#2f8f96", "head", sides=6, rows=4)


def _satchel(s):
    """Quest scrolls waiting for takers, in a bag behind his left hip."""
    h = s.rig["hips"].y
    x, y, z = .165, h - .035, -.115
    with s.at((x, y, z), rot=(0, 128, 0)):
        s.box((0, 0, 0), (.150, .150, .070), LEATHER, "hips", bevel=.016, taper=(1.05, 1.1))
        s.box((0, .048, .030), (.156, .060, .024), tint(LEATHER, .78), "hips", bevel=.008)
        bead(s, (0, .030, .044), .013, GILT, "hips", sides=6, rows=4)
        for i, (px, lean) in enumerate(((-.045, 9), (.004, -3), (.046, -12))):
            with s.at((px, .06, -.004), rot=(5 * (i - 1), 0, lean)):
                s.limb([((0, 0, 0), .023), ((0, .130 + .022 * (i % 2), 0), .023)], PARCHMENT, "hips", sides=9, crease=40, cap_color=tint(PARCHMENT, .62))
                s.limb([((0, .070, 0), .0255), ((0, .092, 0), .0255)], RED, "hips", sides=9, crease=40)


def _trumpet(s):
    """Points along +Z from his right fist: mouthpiece behind, bell in front, banner hanging between."""
    r = s.rig
    with s.held("R"):
        s.limb([((0, 0, -.315), .017), ((0, 0, -.300), .019), ((0, 0, -.275), .010), ((0, 0, -.20), .012), ((0, 0, .56), .0145)], BRASS, "hand.L", sides=9, crease=50)
        bell = [(.54, .0145), (.62, .021), (.69, .036), (.735, .062), (.762, .098), (.768, .111), (.782, .111), (.782, .100), (.755, .066), (.710, .036), (.64, .014)]
        s.lathe([(k, z) for z, k in bell], [BRASS, BRASS, BRASS, BRASS, GILT, GILT, GILT, BRASS, tint(BRASS, .55), tint(BRASS, .25)], "hand.L", rot=(90, 0, 0), sides=16, crease=45)
        for z, k in ((-.16, .022), (.10, .024), (.56, .026)):
            bead(s, (0, 0, z), (k, k, k * .8), "#f6c955", "hand.L", sides=7, rows=4)
    grip = r.grip("R")
    d = Drape(r, "banner", "hand.R", grip + Vector((0, 0, .135)), (0, 0, 1), down_in(r, "hand.R"), .39, .43)

    def cloth(u, v, lift=0.0):
        u, v = .5 + (u - .5) * (1.22 - .88 * (u - .5) ** 2), v * (1.4 - .4 * v)      # narrow cells along the border
        tail = .17 * smoothstep(.55, 1, v) * abs(cos(pi * u)) ** .8 - .02
        return tuple(d.point(u, .035 + (v * (1 + tail)) * .86, lift + .016 * sin(u * 7 + v * 5) * v))
    s.sheet(cloth, 8, 9, .012, [RED, GILT], d.weights, colors=lambda u, v: int(abs(u - .5) > .4 or v > .88 or v < .12), crease=55, fade=(.88, 1.05), ao=.5)
    # The badge follows the cloth, so build it out of the cloth's own space.
    for side in (-1, 1):
        for outline in FLEUR:
            pts = [d.point(.5 + x * .62, .42 - y * .50, side * .016 + .016 * sin((.5 + x * .62) * 7 + (.42 - y * .5) * 5) * .4) for x, y in outline]
            mid = sum(pts, Vector()) / len(pts)
            n = len(pts)
            s.solid([*pts, mid + d.normal * .006 * side], [(i, (i + 1) % n, n) for i in range(n)] + [tuple(range(n))], GILT, d.weights, ao=.3)
    for i in range(4):
        a = Vector(d.point((i + .5) / 4, 0))
        s.ring(tuple(a), .020, .006, "#f6c955", "hand.R", rot=(90, 0, 0), sides=7, tube=3)
    return d


FLEUR = [
    [(0, .52), (.12, .24), (.06, -.10), (-.06, -.10), (-.12, .24)],
    [(.08, -.10), (.13, .08), (.24, .22), (.38, .16), (.38, .0), (.29, .04), (.24, .06), (.17, -.10)],
    [(-.08, -.10), (-.13, .08), (-.24, .22), (-.38, .16), (-.38, .0), (-.29, .04), (-.24, .06), (-.17, -.10)],
    [(-.20, -.12), (.20, -.12), (.20, -.20), (-.20, -.20)],
    [(-.07, -.21), (.07, -.21), (.12, -.34), (0, -.48), (-.12, -.34)],
]


def _scroll(s):
    """A proclamation on two rollers; the left fist holds the end of the top one."""
    r = s.rig
    with s.held("L"):
        s.limb([((0, 0, -.060), .014), ((0, 0, .40), .014)], LEATHER, "hand.L", sides=8)
        for z in (-.070, .410):
            bead(s, (0, 0, z), .022, GILT, "hand.L", sides=7, rows=4)
        s.limb([((0, 0, .062), .024), ((0, 0, .378), .024)], tint(PARCHMENT, .92), "hand.L", sides=9, crease=40)
    d = Drape(r, "scroll", "hand.L", r.grip("L") + Vector((0, 0, .072)), (0, 0, 1), down_in(r, "hand.L"), .296, .42, strips=2)
    curve = lambda v: .022 * sin(pi * v)         # noqa: E731
    s.sheet(lambda u, v: tuple(d.point(u, .02 + v * .90, curve(v))), 5, 7, .008, [PARCHMENT, tint(PARCHMENT, .84)], d.weights,
            colors=lambda u, v: int(abs(u - .5) > .4), crease=70, fade=(.90, 1.05), ao=.4)
    for side in (-1, 1):
        for i in range(7):
            v = .14 + .085 * i
            a, b = (.16, .84 - .16 * (i % 3 == 2)) if i else (.30, .70)
            tall = .030 if i else .045
            ink = [d.point(u, .02 + w * .90, curve(w) + side * .0065) for u, w in ((a, v), (b, v), (b, v + tall), (a, v + tall))]
            ink.append(d.point(.5, .02 + (v + tall / 2) * .90, curve(v)))
            s.solid(ink, [(0, 1, 2, 3), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], "#6b4a33" if i else DEEP_RED, d.weights, ao=0)
        seal = d.point(.72, .80, curve(.86) + side * .012)
        ring = [seal + d.pole * .030 * cos(k * pi / 4) + d.down * .030 * sin(k * pi / 4) for k in range(8)]
        s.solid([*ring, seal + d.normal * side * .010], [(k, (k + 1) % 8, 8) for k in range(8)] + [tuple(range(8))], RED, d.weights, ao=.3)
    ends = [d.point(u, .93, 0) for u in (-.05, 1.05)]
    s.limb([(ends[0], .021), (ends[1], .021)], tint(PARCHMENT, .92), d.weights, sides=9, crease=40)
    for u in (-.10, 1.10):
        bead(s, tuple(d.point(u, .93, 0)), .020, GILT, d.weights, sides=7, rows=4)
    return d


# -------------------------------------------------------------------------- clips
def _talk(rig, clip, shut):
    """Slide the open mouth back into the head. shut(t): 0 laughing, 1 closed."""
    return after(rig, clip, lambda p, t: p.move("mouth", (0, 0, -.030 * shut(t))))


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
    chatter = lambda t: .40 - .40 * cos(2 * pi * t * 14) if .24 < t < .74 else 0.0     # noqa: E731

    def lips(q):
        """Where the mouthpiece must be for this pose of the head."""
        return solve(rig, q).world_pos("head", (0, .060, .172))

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
            "attack": _talk(rig, fanfare, lambda t: smoothstep(.15, .34, t) * (1 - smoothstep(.76, .9, t))),
            "hurt": _talk(rig, hurt(rig, power=1.15), lambda t: 0), "dead": _swoon(rig, ready)}


def _swoon(rig, ready):
    """Goes down like an actor: hand to the brow, a turn on one heel, flat on his back."""
    leg_len = rig.leg_len
    reel = dict(hips=(.05, -.03, -.04), hips_r=(-4, 16, 6), spine=(-10, 6, 6), chest=(-12, 8, 6), head=(-18, 14, 8), foot_L=(.03, 0, -.04), foot_R=(.10, 0, .10), toe_L=12)
    reel = hold(rig, hold(rig, reel, "L", (.12, 1.62, .20), aim=(-.8, .5, .3), edge=(0, .4, 1), elbow=(1, .2, .2)), "R", (-.58, 1.10, .10), aim=(-.7, .5, .3), edge=(-.5, -.7, .3))
    fold = dict(hips=(.04, -leg_len * .30, -.08), hips_r=(-10, 10, 0), spine=(-12, 0, 4), chest=(-10, 4, 0), head=(-20, 10, 4), arm_L=(.55, .10, .35), arm_R=(.75, -.05, .15), foot_R=(.09, 0, .10))
    lie = dict(root=(0, .125, -leg_len * .55), root_r=(-87, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-3, 0, 0), chest=(-3, 0, 0), head=(28, 30, 0), free=1.0,
               foot_L=(.04, .16, .20), foot_R=(.10, .0, .02), toe_L=0, toe_R=22, splay_L=12, splay_R=34, **{"skirt.F": (24, 0, 0)})
    lie = hold(rig, lie, "R", (-.56, .13, -1.02), aim=(-.62, .0, -.40), edge=(-.5, .2, .4), elbow=(.4, -.4, -.4))
    lie = hold(rig, lie, "L", (.52, .14, -.80), aim=(.80, .0, .50), edge=(.6, 0, .4), elbow=(.4, -.4, -.4))
    kick = {**lie, "foot_L": (.04, .34, .30), "root": (0, .150, -leg_len * .55)}
    return keys(1.25, [(0, {}), (.26, reel, "stop"), (.44, fold), (.66, kick, "hit"), (.76, {**kick, "foot_L": (.04, .30, .27)}), (.90, lie, "stop"), (1, lie, "stop")], base=ready)
