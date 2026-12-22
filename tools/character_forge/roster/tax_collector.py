"""Tax collector: a portly, pompous official. Plum coat with gold buttons over a striped waistcoat, ruff, tall feathered hat, spectacles, ledger, coin satchel."""
from math import cos, pi, radians, sin

from mathutils import Vector
import numpy as np

from roster._townsfolk import after, bead, coin, fist, hold, jiggle, lids, ostrich, painted, place, pulse, ruff, soften
from body import ARM, LEG, along, boot, head, head_space, leg, neck
from kit import Sculpt, mix, smoothstep, tint, turn
from rig import Clip, Humanoid, chain, hurt, idle, keys, run, skirt, solve

PLUM, DEEP_PLUM, HAT = "#84275a", "#4d1737", "#3a1a33"
GILT, IVORY, STRIPE, LINEN = "#f0b93c", "#eadcb6", "#cf9a3a", "#f3efe4"
SKIN, HAIR, BREECHES, BLACK = "#eeb08e", "#cfc8ba", "#4a3140", "#2a2126"
TAN, DARK_TAN, LEDGER, COIN = "#b06f35", "#6d3f20", "#2d6650", "#f5c542"
COINS = 5
# How round he is: height above the hips joint, half width, reach of the belly in front, back.
GIRTH = [(-.10, .150, .135, .140), (-.03, .206, .212, .166), (.05, .232, .262, .172), (.13, .238, .284, .170), (.21, .228, .264, .162), (.27, .210, .222, .152),
         (.35, .197, .172, .142), (.43, .176, .130, .128), (.48, .134, .104, .106), (.51, .088, .086, .086)]


def build():
    rig = r = Humanoid(leg=.84, shoulders=1.04, hips=1.12, arm=.92)
    s = Sculpt(rig)
    h = r["hips"].y
    rig.add("belly", "spine", (0, h + .13, .06))

    # Waistcoat: this is the body, belly and all.
    trunk = _paunch(rig)
    painted(s, [(h + y, w, (f, b)) for y, w, f, b in GIRTH], lambda a, row: int((a + 7.5) / 15) % 2 if row else 2, [IVORY, STRIPE, BREECHES], trunk, sides=24, crease=60, fade=(.82, 1.06))
    for i in range(6):
        y = h + .02 + .062 * i
        bead(s, tuple(_skin(h, y, 0, .006)), .013, DEEP_PLUM, trunk, sides=6, rows=4)
    s.ring((0, h - .035, .018), (.210, .196), .012, BLACK, "hips", sides=22, tube=4, height=.046)
    s.box((0, h - .035, .224), (.070, .058, .016), GILT, "hips", bevel=.006)
    s.box((0, h - .035, .231), (.036, .028, .010), BLACK, "hips", bevel=.003)
    neck(s, SKIN, .062)

    _coat(s, trunk)
    _legs(s)
    fist(s, SKIN, size=1.06)
    with s.side("LR"):
        bead(s, tuple(r["hand.L"]), .040, SKIN, "hand.L", sides=8)
    n = r["neck"].y
    ruff(s, LINEN, (0, n + .022, .006), .066, .196, wave=.028, rise=.010, folds=15, thick=.012, rot=(4, 0, 0))
    s.body([(n - .020, .120, .112), (n + .006, .134, .128), (n + .014, .085, .085)], tint(LINEN, .88), "neck", sides=14)
    _head(s)
    _satchel(s, trunk)
    _ledger(s)
    # Pocket handkerchief; the resting clip takes it out and mops his brow with it.
    spot = _skin(h, h + .345, 36, .034)
    hanky = rig.add("hanky", "chest", spot)

    def kerchief(u, v):
        """Gathered where the pocket holds it; most of its length is tucked down inside."""
        a, y = (u - .5) * 2, -.150 + .225 * v
        loose = smoothstep(.0, .11, abs(y + .008))
        return (a * (.020 + .042 * loose), y + .016 * loose * cos(4.5 * a) * (1 if y > 0 else -1), .016 * loose * cos(7 * a + 6 * v))
    with s.at(tuple(spot), rot=(26, 34, -6)):
        s.sheet(kerchief, 6, 6, .010, LINEN, hanky, crease=70, ao=.25)
    # Loose change, kept out of sight inside him until a clip wants it.
    for i in range(COINS):
        name = rig.add(f"coin.{i}", "hips", (0, h + .04 * i, 0))
        coin(s, tuple(rig[name]), name, size=.030, color=COIN, ao=0)
    return dict(sculpt=s, height=1.66, stride=2.4, clips=_clips(rig), ao=dict(ao_strength=.62))


def _skin(h, y, degrees, out=0.0):
    """A point on (or ``out`` metres above) his round body at height y. 0 degrees is the front, 90 his left."""
    rows = np.array(GIRTH)
    w, f, b = (float(np.interp(y - h, rows[:, 0], rows[:, k])) for k in (1, 2, 3))
    a = radians(degrees)
    return Vector((sin(a) * (w + out), y, cos(a) * ((f if cos(a) >= 0 else b) + out)))


def _paunch(rig):
    """Trunk weights with a soft belly that hangs on its own joint."""
    trunk = chain("hips", "spine", "chest", soft=.06)
    mid = rig["belly"].y

    def weights(p):
        a, b, w = trunk(p)
        far = (p[0] / .27) ** 2 + ((p[1] - mid) / .235) ** 2
        soft = (1 - smoothstep(.10, 1.0, far)) * smoothstep(-.02, .13, p[2])
        return (b if w > .5 else a, "belly", soft * .95) if soft > .03 else (a, b, w)
    return weights


def _coat(s, trunk):
    """Knee-length coat, open over the belly, with gold edging, buttons and deep cuffs."""
    r = s.rig
    h = r["hips"].y
    top, waist, hem = h + .465, h + .02, r["shin.L"].y + .02
    trims = lambda u, v: int(u < .07 or u > .93)      # noqa: E731
    narrow = lambda u: .5 + (u - .5) * (1.30 - 1.20 * (u - .5) ** 2)      # noqa: E731  finer cells along the edges

    def upper(u, v):
        u, y = narrow(u), top + (waist - top) * v
        gap = 12 + 26 * smoothstep(0, .55, v) - 4 * smoothstep(.7, 1, v)
        return tuple(_skin(h, y, gap + (360 - 2 * gap) * u, .020))

    def lower(u, v):
        u = narrow(u)
        gap = 34 + 16 * v
        a = gap + (360 - 2 * gap) * u
        p = _skin(h, waist - .03 * v, a, .020)
        vent = 1 - .10 * max(0, cos(radians(a - 180))) ** 40 * v
        flare = 1 + (.24 + .045 * cos(radians(a * 9)) * smoothstep(.1, .8, v)) * v ** .8
        return (p.x * flare * vent, waist + .012 + (hem - waist) * v, (p.z + .010 * v) * flare * vent)
    s.sheet(upper, 18, 7, .016, [PLUM, GILT], trunk, colors=trims, crease=55, fade=(.84, 1.08))
    s.sheet(lower, 18, 4, .016, [PLUM, GILT], skirt(), colors=trims, crease=55, fade=(.76, 1.04))
    s.sheet(lambda u, v: tuple(Vector(lower(u, .90 + .115 * v)) * 1.012), 18, 1, .020, GILT, skirt(), crease=55)
    for k in (-1, 1):
        for i in range(5):
            v = .16 + .19 * i
            y = top + (waist - top) * v
            gap = 12 + 26 * smoothstep(0, .55, v) - 4 * smoothstep(.7, 1, v)
            bead(s, tuple(_skin(h, y, k * (gap + 9.5), .036)), (.0165, .0165, .0165), GILT, trunk, sides=6, rows=4)
        # Pocket flaps on the tails.
        p = Vector(lower(.5 - .24 * k, .34))
        with s.at((p.x * 1.02, p.y, p.z * 1.02), rot=(0, 66 * k, 0)):
            s.box((0, 0, 0), (.120, .046, .020), DEEP_PLUM, skirt(), bevel=.006)
            for x in (-.036, .036):
                bead(s, (x, -.006, .013), .010, GILT, skirt(), sides=5, rows=3)
    # Turned-down collar behind the ruff.
    s.body([(h + .400, .192, (.150, .148)), (h + .425, .186, (.142, .142)), (h + .480, .140, (.108, .112)), (h + .505, .100, .092)], [GILT, DEEP_PLUM], "chest", sides=20, crease=50)

    elbow = (r["forearm.L"] - r["arm.L"]).length
    wrist = elbow + (r["hand.L"] - r["forearm.L"]).length
    with s.arm_space("arm.L"):
        s.body([(.055, .036, .044, -.020, 0), (.030, .064, .074, -.008, 0), (-.03, .083, .090), (-.10, .084, .088), (-.19, .070, .072), (-elbow, .064, .068), (-elbow - .07, .064, .066),
                (-wrist + .05, .056, .058)], PLUM, chain(*ARM, soft=.05), sides=14, crease=60, shape=lambda a, t: 1 + .03 * cos(5 * a) * (1 - t), fade=(.82, 1.08))
        s.body([(-wrist + .098, .064, .066), (-wrist + .092, .076, .078), (-wrist + .020, .085, .088), (-wrist + .008, .084, .087)], [GILT, DEEP_PLUM, GILT], "forearm.L",
               sides=14, crease=35, cap_color=tint(DEEP_PLUM, .5))
        for i in range(3):
            bead(s, (.084 - .003 * i, -wrist + .054, -.030 + .030 * i), .011, GILT, "forearm.L", sides=5, rows=3)
        ruff(s, LINEN, (0, -wrist + .004, 0), .036, .068, wave=.011, folds=7, thick=.009, bone="forearm.L")


def _legs(s):
    r = s.rig
    leg(s, LINEN, radius=.074, ankle=.046)
    with s.side("LR"):
        x = r["thigh.L"].x
        s.limb([((x - .02, r["hips"].y - .02, 0), (.112, .128)), (along(r, LEG, .30), (.112, .122)), (along(r, LEG, .66), (.100, .108)), (along(r, LEG, .92), (.082, .088)), (along(r, LEG, 1.0), (.074, .080))],
               BREECHES, chain("hips", "thigh.L", "shin.L", soft=.05), sides=12, crease=60, fade=(.86, 1.05))
        knee = along(r, LEG, 1.05)
        s.ring(tuple(knee), (.066, .070), .010, GILT, "shin.L", height=.030, sides=12, tube=4)
        for k in (-1, 1):       # garter bow
            bead(s, (knee.x + .066, knee.y + .010 * k, knee.z + .026 * k), (.012, .018, .024), PLUM, "shin.L", sides=6, rows=4)
        f = r["foot.L"]
        s.limb([((f.x, .100, f.z + .026), (.050, .010)), ((f.x, .138, f.z + .052), (.042, .010)), ((f.x, .152, f.z + .060), (.026, .008))], BLACK, "foot.L", sides=6, crease=40)
        s.box((f.x, .106, f.z + .066), (.062, .040, .016), GILT, "foot.L", bevel=.005, rot=(-40, 0, 0))
        s.box((f.x, .111, f.z + .072), (.032, .018, .012), BLACK, "foot.L", bevel=.002, rot=(-40, 0, 0))
    boot(s, BLACK, top=0, width=.060, length=.24, toe=1.0, sole="#8e2f2c")


def _head(s):
    r = s.rig
    start = len(s.parts)
    head(s, SKIN, brow=HAIR, eyes="#33405a", wide=1.06, jaw=1.14, nose=1.22, lips="#a5564a", eye_size=.95)
    with head_space(s):
        lids(s, tint(SKIN, .94), lower=.004, tilt=-.004, wide=1.04)
        # Jowls, chins and a ruddy nose.
        s.body([(-.066, .060, (.070, .050)), (-.048, .108, (.124, .070)), (-.012, .128, (.140, .086)), (.026, .130, (.134, .090)), (.052, .100, (.110, .070))], tint(SKIN, .96), "head", sides=16, crease=75)
        bead(s, (0, .108, .182), (.027, .022, .020), mix(SKIN, "#c8443a", .42), "head", sides=8, rows=5)
        soften(s, start, .40)
        # Walrus moustache and side whiskers.
        for k in (-1, 1):
            s.limb([((.000, .080, .162), (.020, .024)), ((.040 * k, .070, .160), (.022, .028)), ((.078 * k, .046, .138), (.019, .024)), ((.104 * k, .040, .114), (.012, .014)), ((.120 * k, .062, .100), (.004, .004))],
                   HAIR, "head", sides=7, crease=60, ao=.5)
            for x, z, tall, wide in ((.150, .030, .0, .030), (.138, .062, -.014, .024)):       # mutton chops
                s.limb([((x * k, .225 + tall, z - .010), (.014, wide * .8)), ((x * k * 1.03, .150 + tall, z), (.020, wide)), ((x * k, .070 + tall, z + .010), (.022, wide * 1.05)), ((x * k * .95, .012, z + .030), (.008, .010))],
                       HAIR, "head", sides=6, crease=70, ao=.6)
        # A fringe of white hair round the back of a bald head.
        s.body([(.055, .128, (-.030, .150)), (.10, .148, (-.020, .172)), (.19, .152, (-.020, .176)), (.235, .138, (-.050, .166))], tint(HAIR, .84), "head", sides=16, crease=60)
        for i in range(9):
            a = pi * (.62 + .76 * i / 8)
            x, z = .146 * sin(a), .166 * cos(a)
            s.limb([((x * .96, .225, z * .96), (.030, .016)), ((x * 1.05, .170, z * 1.05), (.036, .022)), ((x * 1.06, .100, z * 1.06), (.034, .022)), ((x * 1.16, .052, z * 1.14), (.010, .008))],
                   HAIR if i % 2 else tint(HAIR, .92), "head", sides=5, front=(x, 0, z), crease=70)
        # Spectacles low on the nose.
        for k in (-1, 1):
            s.ring((.056 * k, .146, .160), .034, .0052, GILT, "head", rot=(80, 10 * k, 0), sides=12, tube=4, ao=.2)
            s.limb([((.088 * k, .150, .152), .005), ((.150 * k, .158, .060), .005), ((.156 * k, .158, -.020), .005)], GILT, "head", sides=4, ao=.2)
        s.limb([((-.022, .150, .170), .005), ((0, .156, .176), .0055), ((.022, .150, .170), .005)], GILT, "head", sides=4, ao=.2)
    # Tall hat on its own joint, so it can come off.
    hat = r.add("hat", "head", r["head"] + Vector((0, .250, -.008)))
    base = r["hat"]
    with s.at(tuple(base), rot=(-5, 0, 4)):
        s.body([(-.004, .150, .160), (-.022, .238, .250), (-.012, .250, .262), (.002, .246, .258), (.020, .172, .182), (.026, .162, .172), (.072, .154, .164), (.080, .152, .162),
                (.160, .136, .146), (.240, .134, .143), (.262, .124, .132), (.268, .001, .001)], [tint(HAT, .55), GILT, HAT, HAT, HAT, GILT, GILT, HAT], hat, sides=22, crease=40,
               cap=(True, False), cap_color=tint(HAT, .4), fade=(.86, 1.12))
        s.box((0, .049, .176), (.072, .066, .018), GILT, hat, bevel=.006)
        s.box((0, .049, .184), (.040, .034, .012), HAT, hat, bevel=.003)
    root = base + Vector((.158, .050, .062))
    pts = [root, root + Vector((.036, .150, -.030)), root + Vector((.046, .220, -.170)), root + Vector((.050, .150, -.330)), root + Vector((.056, .010, -.420))]
    bones = r.dangle("plume", hat, pts, stiff=.70, drag=.55, limit=(-25, 45))
    ostrich(s, [tuple(p) for p in pts], [.044, .084, .102, .090, .046], LINEN, chain(hat, *bones, soft=.05), rows=14, top=(.35, .25, 1), light="#ffffff", droop=.45)
    bead(s, tuple(root + Vector((.010, .004, .010))), (.020, .020, .020), "#b92d3a", hat, sides=8, rows=5)


def _satchel(s, trunk):
    """A bulging bag of taxes on a strap over his left shoulder. A second heap of coins lies inside and rises when the bag is full."""
    r = s.rig
    h = r["hips"].y
    # Strap: down across the belly to the right hip and back up behind him.
    path = [Vector((.108, h + .492, .030))]
    path += [_skin(h, h + .440 - .400 * t, 34 - 118 * t, .046 if t < .9 else .060) for t in (0, .18, .36, .54, .72, .90, 1.0)]
    path += [_skin(h, h + .040 + .400 * t, 264 - 108 * t, .034) for t in (.10, .32, .55, .78, 1.0)]
    path += [Vector((.112, h + .486, -.060)), Vector((.108, h + .492, .030))]
    heart = Vector((0, h + .2, 0))
    s.limb([(tuple(p), (.026, .008)) for p in path], TAN, trunk, sides=6, crease=40, cap=(False, False), front=lambda i: path[i] - Vector((0, path[i].y, 0)) if 0 < i < len(path) - 2 else path[i] - heart)
    s.box(tuple(path[3] + (path[3] - Vector((0, path[3].y, 0))).normalized() * .008), (.062, .056, .018), GILT, trunk, bevel=.005, rot=(0, 5, 40))

    x, y, z = -.372, h - .090, .030
    bag = r.dangle("satchel", "hips", [(x + .055, h + .055, z), (x, y - .10, z)], stiff=.42, drag=.35, limit=(-40, 40))[0]
    loot = r.add("loot", bag, (x, y, z))
    with s.at((x, y, z), rot=(0, -90, 0), scale=1.16):          # +Z faces out from his side
        s.body([(-.112, .080, .036), (-.098, .112, .056), (-.030, .128, .070), (.050, .120, .066), (.092, .112, .058), (.104, .114, .060)], [TAN, TAN, TAN, TAN, DARK_TAN], bag, sides=14, square=3.0, crease=50, fade=(.74, 1.08),
               cap_color=DARK_TAN)
        s.body([(.094, .106, .052), (.116, .092, .044), (.132, .054, .026), (.136, .01, .01)], tint(COIN, .82), bag, sides=12, square=2.6, crease=40)
        for i, (cx, cy, cz, p, q) in enumerate(((-.070, .124, .014, 50, 10), (-.028, .134, .020, 74, -20), (.018, .138, -.004, 20, 30), (.058, .130, .016, 62, 24), (.084, .118, -.010, 35, -40),
                                               (-.046, .136, -.020, 30, 0), (.036, .134, .030, 80, 12))):
            coin(s, (cx, cy, cz), bag, size=.030, rot=(p, q, 0), color=COIN if i % 2 else tint(COIN, 1.15))
        # Half flap, straps and a big embossed coin.
        s.sheet(lambda u, v: ((u - .5) * (.236 - .05 * v ** 2), .108 - .108 * v, .062 + .016 * sin(pi * min(1, v * 1.2)) - .004 * v), 6, 4, .014, [DARK_TAN, GILT], bag, colors=lambda u, v: int(v > .75), crease=50)
        s.lathe([(.001, -.010), (.040, -.008), (.042, .004), (.034, .008), (.030, .004), (.001, .008)], GILT, bag, center=(0, -.030, .080), rot=(90, 0, 0), sides=12, crease=30)
        for k in (-1, 1):
            s.box((.084 * k, -.020, .068), (.024, .150, .012), DARK_TAN, bag, bevel=.003, rot=(-4, 0, 0))
            s.box((.120 * k, .072, 0), (.016, .100, .052), DARK_TAN, bag, bevel=.004)
        # The hidden heap.
        s.body([(-.040, .092, .040), (.030, .090, .042), (.058, .060, .030), (.070, .012, .010)], tint(COIN, .9), loot, sides=10, crease=40, ao=.15)
        for cx, cy, cz, p, q in ((-.055, .046, .016, 55, 0), (-.012, .068, .010, 25, 30), (.036, .062, -.006, 70, -30), (.066, .036, .012, 45, 40), (.010, .050, .034, 85, 10)):
            coin(s, (cx, cy, cz), loot, size=.031, rot=(p, q, 0), color=COIN, ao=.15)


def _ledger(s):
    """Held by its lower edge with the cover against his ribs."""
    with s.held("L"), s.at((-.062, .104, 0)):
        s.box((0, 0, .004), (.052, .284, .214), "#e6d8b2", "hand.L", bevel=.004)
        for x in (-.032, .032):
            s.box((x, 0, 0), (.013, .306, .240), LEDGER, "hand.L", bevel=.005)
        s.box((0, 0, -.116), (.074, .306, .018), tint(LEDGER, .75), "hand.L", bevel=.007)
        for y in (-.139, .139):
            for z in (.105, -.100):
                s.box((0, y, z), (.082, .036, .038), GILT, "hand.L", bevel=.005)
        for x in (-.040, .040):
            s.lathe([(.001, -.004), (.044, -.004), (.044, .003), (.034, .006), (.001, .004)], GILT, "hand.L", center=(x, .01, 0), rot=(0, 0, 90 if x < 0 else -90), sides=10, crease=30)
        s.box((0, .01, .114), (.080, .040, .014), DARK_TAN, "hand.L", bevel=.004)
        s.box((-.012, -.168, .050), (.004, .070, .022), "#b92d3a", "hand.L", bevel=0)


# -------------------------------------------------------------------------- clips
def _clips(rig):
    r = rig
    tucked = lambda q, point=(.362, .885, .165): hold(rig, q, "L", point, aim=(-.04, 1, .12), edge=(-.10, -.10, 1), elbow=(.9, -.1, -1))     # noqa: E731
    ready = dict(hips=(0, -.012, .0), hips_r=(-5, 0, 0), spine=(-3, 0, 0), chest=(-3, 0, 0), head=(6, 0, 0), foot_L=(.035, 0, .03), foot_R=(.035, 0, -.01), splay_L=26, splay_R=28)
    on_bag = dict(aim=(.45, .10, .9), edge=(.1, -.9, .2), elbow=(1, .1, -.7))
    rig.stance = ready = hold(rig, tucked(ready), "R", (-.345, .895, .150), **on_bag)

    # Idle: rocks on his heels, pats the takings twice, inspects the street over his spectacles.
    breath = idle(rig, seconds=3.6, look=0, sway=.6, breath=1.3)

    def fuss(t):
        q = breath.pose(t)
        rock = pulse(t, .02, .12, .20, .32) * sin(2 * pi * (t - .02) / .15)
        pat = pulse(t, .36, .42, .56, .62) * abs(sin(2 * pi * (t - .36) / .13))
        look = 30 * pulse(t, .62, .70, .76, .84) - 26 * pulse(t, .30, .38, .58, .66)
        q["hips"] = (q["hips"][0], q["hips"][1] + .014 * max(0, rock), q["hips"][2] + .012 * rock)
        q["toe_L"] = q["toe_R"] = 11 * max(0, rock)
        q["head"] = (6 + 9 * pulse(t, .30, .38, .58, .66), look, -.16 * look)
        q = tucked(q)
        return hold(rig, q, "R", (-.345, .895 + .070 * pat, .150 + .02 * pat), **on_bag)

    def gait(tilt, roll, tip, **kw):
        """A short-legged jog with a waddle on top."""
        jog = run(rig, dict(hips_r=(0, 0, 0), spine=(-2, 0, 0), chest=(-2, 0, 0), head=(4, 0, 0), foot_L=(.015, 0, 0), foot_R=(.015, 0, 0)), stride=2.4, stance_part=.31, swing_L=0, **kw)

        def pose(t):
            q = jog.pose(t)
            side = sin(2 * pi * t)
            q["hips_r"] = (q["hips_r"][0] + tilt, q["hips_r"][1], q["hips_r"][2] + roll * side)
            q["chest"] = (q["chest"][0] + tilt * .5, q["chest"][1], q["chest"][2] - roll * .8 * side + tip)
            q["head"] = (q["head"][0] - tilt * 1.2, q["head"][1], q["head"][2] - tip * .7)
            q["splay_L"] = q["splay_R"] = 14
            q["skirt.R"] = (0, 0, 7)                # keep the coat tail behind the bag
            return q
        return Clip(jog.seconds, pose, True, travel=2.4)
    jog = gait(-1, 5, 0, seconds=.44, bob=.050, lean=5, lift=.24, twist=9, arms=.34, swing_R=1.0, carry_L=ready["arm_L"], carry_R=(.36, -.52, .22))
    keep = lambda q: {**q, "elbow_L": (.9, -.1, -1), "aim_L": (-.04, 1, .12), "edge_L": (-.1, -.1, 1)}     # noqa: E731
    haul = gait(-19, 4, -9, seconds=.44, bob=.060, lean=1, lift=.17, twist=5, arms=.05, swing_R=.2, carry_L=ready["arm_L"], carry_R=(.40, -.62, .24))

    def laden(t):
        q = keep(haul.pose(t))
        q["head"] = (q["head"][0] - 4, q["head"][1] - 6, q["head"][2])
        q["elbow_R"], q["aim_R"], q["edge_R"] = (1, -.1, -.6), (.55, -.2, .8), (.7, .1, -.4)
        return q

    def overfull(p, t):
        """The heap stands above the rim and the topmost coins hop at every step."""
        p.move("loot", (0, .098, 0))
        for i in range(3):
            hop = abs(sin(2 * pi * (t + .17 * i)))
            place(p, f"coin.{i}", p.world_pos("satchel", (-.075 + .02 * i, .035 + .075 * hop, -.07 + .07 * i)), turn(200 * hop, 70 * i, 0).to_quaternion())

    clips = {"idle": Clip(3.6, fuss), "walk": Clip(.44, lambda t: keep(jog.pose(t)), True, travel=2.4), "return": after(rig, Clip(.44, laden, True, travel=2.4), overfull),
             "collect": _collect(rig, ready), "rest": _rest(rig, ready), "hurt": hurt(rig, power=1.25), "dead": _topple(rig, ready, tucked)}
    clips["attack"] = _one_shot(rig, clips["collect"], ready)
    return {name: jiggle(rig, clip, "belly", gain=.55, limit=.036) for name, clip in clips.items()}


def _collect(rig, ready):
    """Ledger out, hand out; takes the money, swings it over the bag and lets it rain in."""
    lean = dict(hips=(0, -.02, .02), hips_r=(3, 6, 0), spine=(4, 2, 0), chest=(4, 4, 0), head=(6, 10, 3), foot_L=(.035, 0, .05), foot_R=(.035, 0, -.03))
    show = lambda q, y=0.0: hold(rig, q, "L", (.235, .985 + y, .400), aim=(1, .10, -.10), edge=(-.25, .06, 1), elbow=(.8, -.6, -.4))     # noqa: E731
    ask = hold(rig, show(lean), "R", (-.150, 1.02, .455), aim=(-.6, .5, .5), edge=(.2, .2, 1), elbow=(1, -.5, -.3))
    snatch = hold(rig, show({**lean, "hips_r": (0, 0, 0), "head": (6, -4, 0)}, .02), "R", (-.215, 1.10, .330), aim=(.2, .7, .6), edge=(.1, .3, 1), elbow=(1, -.3, -.4))
    over = {**lean, "hips": (-.015, -.02, 0), "hips_r": (-2, -8, 2), "chest": (0, -10, 3), "head": (17, -34, -3)}
    drop = hold(rig, show(over, .01), "R", (-.350, 1.015, .080), aim=(.55, .1, .8), edge=(0, -1, .1), elbow=(1, .3, -.3))
    shake = hold(rig, show(over, .0), "R", (-.350, 1.055, .080), aim=(.55, .1, .8), edge=(0, -1, .1), elbow=(1, .3, -.3))
    clip = keys(1.0, [(0, ask, "stop"), (.12, ask), (.26, snatch), (.42, shake, "stop"), (.50, drop, "hit"), (.60, shake), (.70, drop, "stop"), (.80, shake), (1.0, ask, "stop")],
                base=ready, loop=True)

    def money(p, t):
        fist_at = p.world_pos("hand.R", rig.grip("R") - rig["hand.R"])
        for i in range(COINS):
            leave = .44 + .055 * i
            fall = t - leave
            if .10 < t <= leave:
                spread = Vector((.022 * cos(i * 2.2), .040, .022 * sin(i * 2.2)))
                place(p, f"coin.{i}", fist_at + spread * (1 if t < .40 else -.6), turn(60 * i, 40 * i, 0).to_quaternion())
            elif 0 < fall < .24:
                start = Vector((-.350, .990, .080))
                spread = Vector((.030 * cos(i * 2.2), 0, .040 * sin(i * 2.2)))
                place(p, f"coin.{i}", start + spread * (fall / .2) + Vector((0, -4.6 * fall ** 2 - .10 * fall, 0)), turn(900 * fall + 50 * i, 70 * i, 0).to_quaternion())
    return after(rig, clip, money)


def _one_shot(rig, clip, ready):
    """The collecting gesture as a single action that starts and ends at ease."""
    still = solve(rig, ready)

    def pose(t):
        p = clip.pose(min(.999, t))
        k = smoothstep(0, .18, t) * (1 - smoothstep(.80, 1, t))
        for j in rig.names:
            if not j.startswith("coin"):
                p.local[j] = still.local[j].slerp(p.local[j], k)
                p.shift[j] = still.shift[j].lerp(p.shift[j], k)
        return p
    return Clip(.95, pose, False, impact=.50)


def _rest(rig, ready):
    """Blown: sagging at the knees, hat pushed back, ledger dangling, mopping his brow with the pocket handkerchief."""
    def pose(t):
        puff = sin(2 * pi * t * 2)
        q = dict(ready, hips=(.012, -.062 + .008 * puff, .02), hips_r=(-3, 6, 2), spine=(-3 - 3 * puff, 0, 0), chest=(-2 - 4 * puff, 0, 3), head=(-9 + 4 * puff, 6 * cos(2 * pi * t), 8),
                 foot_L=(.08, 0, .06), foot_R=(.08, 0, -.02), shrug_L=5 * puff - 2, shrug_R=6 * puff + 4)
        q = hold(rig, q, "L", (.400, .700 + .012 * puff, .060), aim=(-.02, .10, 1), edge=(.12, -1, .06), elbow=(.9, .1, -1))
        wipe = cos(2 * pi * t)
        brow = solve(rig, q).world_pos("head", (-.080 - .095 * wipe, .182 + .010 * wipe, .245 - .075 * max(0, wipe)))
        return hold(rig, q, "R", brow, aim=(.80, .55, .25), edge=(.15, .75, -.35), elbow=(1, -.8, .1))

    def dab(p, t):
        fist_at = p.world_pos("hand.R", rig.grip("R") - rig["hand.R"])
        facing = p.world_rot("head")
        place(p, "hanky", fist_at + facing @ Vector((.030, .010, -.026)), facing @ turn(-16, -20 - 25 * cos(2 * pi * t), 150).to_quaternion())
        p.rotate("hat", pitch=-20)
        p.move("hat", (0, .026, -.030))
    return after(rig, Clip(1.6, pose), dab)


def _topple(rig, ready, tucked):
    """Feet fly up, down he goes on his back like a beetle. The hat rolls off and the money goes everywhere."""
    leg_len = rig.leg_len
    slip = dict(hips=(0, -.05, .03), hips_r=(-12, 0, 0), spine=(-10, 0, 0), chest=(-10, 0, 0), head=(10, 0, 0), arm_L=(.75, .25, .45), arm_R=(.80, .30, .35), aim_L=(.2, .9, .3), edge_L=(1, 0, .4),
                foot_L=(.05, .10, .22), foot_R=(.05, 0, .02), toe_L=-24)
    lie = dict(root=(0, .165, -leg_len * .62), root_r=(-86, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-2, 0, 0), chest=(0, 0, 0), head=(16, 20, 0), free=1.0,
               foot_L=(.10, .03, .05), foot_R=(.12, .02, .02), toe_L=16, toe_R=22, splay_L=38, splay_R=42, **{"skirt.F": (10, 0, 0), "skirt.L": (0, 0, 20), "skirt.R": (0, 0, -20)})
    lie = hold(rig, lie, "R", (-.52, .10, -.84), aim=(-.3, .1, -.9), edge=(-.9, -.2, -.2), elbow=(.6, -.2, -.6))
    lie = hold(rig, lie, "L", (.50, .11, -.96), aim=(.75, .1, -.55), edge=(.55, 0, .75), elbow=(.6, -.2, -.6))
    beetle = {**lie, "foot_L": (.10, .40, .34), "foot_R": (.12, .34, .30), "toe_L": -10, "toe_R": -10, "root": (0, .20, -leg_len * .62), "skirt.F": (0, 0, 0)}
    fall = keys(1.3, [(0, {}), (.18, slip), (.44, beetle, "hit"), (.54, {**beetle, "foot_L": (.10, .46, .30), "root": (0, .235, -leg_len * .62)}),
                      (.64, {**beetle, "foot_R": (.12, .44, .28)}), (.80, lie, "hit"), (.88, {**lie, "root": (0, .185, -leg_len * .62)}), (1, lie, "stop")], base=ready)
    bag = Vector((-.34, .74, .03))

    def scatter(p, t):
        k = min(1.0, max(0.0, (t - .14) / .50))
        if k > 0:
            start, end = p.world_pos("hat"), Vector((-.50, .046, -1.48))
            hop = start.lerp(end, smoothstep(0, 1, k)) if k < 1 else end
            hop.y = max(end.y, start.y * (1 - k) + end.y * k + .34 * sin(pi * k)) if k < 1 else end.y
            tumble = turn(-250 * (1 - k) * min(1, k * 4), -140 * k, 5 * k).to_quaternion()
            place(p, "hat", hop, p.world_rot("head").slerp(tumble, min(1, k * 3)))
        for i in range(COINS):
            u = (t - .20 - .03 * i) / .36
            if u <= 0:
                continue
            a = -2.5 + .62 * i
            end = Vector((-.42 + .30 * sin(a), .012, -.30 + .42 * cos(a)))
            at = bag.lerp(end, min(1, u))
            at.y = end.y if u >= 1 else bag.y * (1 - u) + (.50 + .1 * (i % 3)) * sin(pi * u) + end.y
            place(p, f"coin.{i}", at, turn(0 if u >= 1 else 720 * u, 40 * i, 0).to_quaternion())
    return after(rig, fall, scatter)
