"""Peasant: a sunburnt young farmhand, wide straw hat, burlap hood worn down, ochre tunic, patched slate trousers, felling axe on the shoulder."""
from math import cos, pi, radians, sin

from mathutils import Vector

from body import arm, hand, head, head_space, leg, neck, robe, boot
from kit import Sculpt, mix, tint, turn
from rig import Humanoid, hurt, idle, keys, run
from roster._commonfolk import (Surface, after, both_hands, calm, edged, eyelids, fall_back, hem, loop_points, noise, patch, place, ragged, ramp, rope,
                                shin_wraps, slab, sleeve, strap, swing_free, trunk, two_faced)

SKIN, HAIR, STRAW, STRAW_DARK, BAND = "#f0b184", "#6d3f1c", "#f2cd68", "#cf9c3c", "#a13b25"
OCHRE, OCHRE_DARK, BURLAP, LINEN = "#e0902a", "#a9601a", "#875632", "#f0e4c8"
TROUSERS, PATCH, ROPE, LEATHER = "#566378", "#8d9bb0", "#e3c68c", "#6f4322"
IRON, EDGE, WOOD = "#6f7c88", "#ffffff", "#b57a3e"


def straw_hat(s, center, tilt, bone, *, size=.315):
    """Woven in rings of two straws, a wavy brim, a frayed edge and a wheat ear in the band."""
    with s.at(center, rot=tilt):
        wave = lambda a, t: 1 + .035 * sin(3 * a + .6) + .014 * cos(7 * a)      # noqa: E731
        s.body([(.012, .150, .165), (-.012, size * .72, size * .75), (-.046, size * .98, size), (-.034, size, size * 1.02), (-.002, size * .80, size * .83),
                (.014, size * .64, size * .68), (.030, .172, .186)],
               [STRAW_DARK, STRAW_DARK, STRAW, mix(STRAW, STRAW_DARK, .55), STRAW, mix(STRAW, STRAW_DARK, .55)], bone, sides=26, shape=wave, crease=24, edge=.7)
        s.body([(.018, .172, .186), (.032, .173, .187), (.074, .168, .182), (.118, .160, .172), (.148, .138, .148), (.166, .086, .092), (.170, .006, .006)],
               [BAND, BAND, STRAW, mix(STRAW, STRAW_DARK, .55), STRAW, mix(STRAW, STRAW_DARK, .4)], bone, sides=18, crease=24)
        for i in range(20):
            a = 2 * pi * (i + noise(i)) / 20
            r = size * (.96 + .02 * noise(i, 3)) * wave(a, 1)
            p = Vector((r * sin(a), -.040, r * cos(a)))
            d = Vector((sin(a + (noise(i, 1) - .5)), -.10 - .22 * noise(i, 2), cos(a + (noise(i, 1) - .5))))
            s.limb([(p, .006), (p + d * (.026 + .030 * noise(i, 4)), .0025)], STRAW, bone, sides=3, ao=.3)
        for k in range(2):                                  # wheat tucked under the band
            root = Vector((-.165, .05, .055 + .035 * k))
            tip = root + Vector((-.050 - .03 * k, .165 - .03 * k, -.045 + .02 * k))
            s.limb([(root, .005), (tip, .004)], STRAW_DARK, bone, sides=4)
            for i in range(5):
                p = root.lerp(tip, .55 + .13 * i)
                s.ball(p + Vector((.009 * (-1) ** i, 0, .004)), (.013, .021, .012), "#f6d981", bone, sides=5, rows=3, rot=(0, 0, 20))


def felling_axe(s, bone):
    s.limb([((0, .018, -.33), (.019, .030)), ((0, .004, -.28), (.015, .021)), ((0, -.004, -.12), (.015, .020)), ((0, .004, .15), (.015, .020)),
            ((0, 0, .48), (.015, .023))], WOOD, bone, sides=8, front=(0, 1, 0))
    slab(s, [((0, .070, .415), (.024, .030)), ((0, .020, .415), (.029, .036)), ((0, -.022, .415), (.026, .032))], IRON, bone)
    edged(s, [(.272, .168, .206, .010), (.300, .112, .224, .022), (.345, .052, .234, .036), (.385, .016, .236, .046), (.440, .016, .230, .046), (.466, .050, .222, .030),
              (.486, .130, .208, .012)], .04, IRON, EDGE, bone, bright=.76)
    s.box((0, 0, .484), (.018, .022, .016), "#e9c684", bone, bevel=.003)


def shaggy_hair(s):
    """Unruly brown hair: a cap round the back of the skull and loose locks poking out under the hat."""
    with head_space(s):
        def shell(u, v):
            a = radians(74 + 212 * u)
            low = .020 + .095 * abs(cos(pi * u)) ** 3
            y = .250 + (low - .250) * v
            k = 1 + .05 * sin(v * pi) - .10 * max(0, v - .7)
            return (.160 * k * sin(a), y, -.004 + .176 * k * cos(a))
        s.sheet(shell, 12, 4, .020, HAIR, "head", crease=70, fade=(.8, 1.1), ao=.6)
        s.body([(.236, .153, (.140, .166)), (.285, .142, (.128, .158)), (.325, .104, (.094, .118)), (.354, .040, (.040, .048))], HAIR, "head", sides=14, square=2.2,
               shape=lambda a, t: 1 + .03 * cos(7 * a), crease=40)
        for i in range(17):
            a = radians(-160 + 20 * i + 9 * (noise(i) - .5))
            x, z, front = .150 * sin(a), .162 * cos(a), cos(a) > .3
            drop = (.018 + .034 * noise(i, 2) if front else .150 + .060 * noise(i, 2)) + (.05 if .1 < cos(a) < .45 else 0)
            out = Vector((sin(a), 0, cos(a)))
            p = Vector((x, .236, z))
            s.limb([(p, (.030, .014)), (p + out * .020 + Vector((0, -drop * .6, 0)), (.026, .013)), (p + out * (.012 if front else .034) + Vector((.014 * (noise(i, 8) - .3), -drop, 0)), .002)],
                   tint(HAIR, .85 + .45 * noise(i, 5)), "head", sides=5, front=out, ao=.5)


def build():
    rig = Humanoid(leg=1.0, torso=.97, arm=1.03, shoulders=.97)
    r = rig
    hat = r.add("hat", "head", r["head"] + Vector((0, .225, -.01)))
    tool = r.add("tool", "hand.R", r.grip("R"))
    s = Sculpt(rig)

    # Tunic: ochre wool to mid thigh, darker hem, open at the throat over a linen shirt.
    leg(s, TROUSERS, radius=.070, ankle=.046)
    skin = trunk(s, OCHRE, chest=.166, waist=.142, hips=.152, depth=.114, neck=.058)
    hips = r["hips"].y
    first = len(s.parts)
    robe(s, OCHRE, hem=.575, waist=(.158, .128), flare=(.214, .188), folds=7, depth=.055, trim=OCHRE_DARK, trim_height=.040, sides=32)
    swing_free(s, first)
    skirts = Surface([(hips + .06, .158, .128), (.575, .214, .188)])
    c = r["chest"].y
    patch(s, skirts, "#c9a86a", -34, .665, wide=30, high=.085, lift=.016, lean=6, bone=hem(), thread=LEATHER)

    # Rope belt with a knot and two swinging ends.
    y = hips + .058
    for k in (0, 1):
        rope(s, loop_points((0, y + .020 * k, .002), (.158, .134), 24, wobble=.006 * (1 - 2 * k)), .0135, ROPE, "hips", closed=True, twist=45)
    s.ball((.028, y + .008, .146), (.026, .024, .020), ROPE, "hips", sides=7, rows=5)
    for k, ln in ((0, .19), (1, .14)):
        x = .020 + .026 * k
        rope(s, [(x, y, .150), (x + .008, y - ln * .35, .166), (x + .012 * k, y - ln * .75, .180), (x + .010, y - ln, .184)], .0095, ROPE, hem(), twist=45)
        s.ball((x + .010, y - ln, .184), .015, ROPE, hem(), sides=6, rows=4)

    # Satchel with the lunch still in it.
    strap(s, skin, LEATHER, [(-24, c + .15), (16, c + .02), (62, hips + .10), (106, hips + .02)], width=.030)
    strap(s, skin, LEATHER, [(-156, c + .15), (-176, c + .06), (152, hips + .14), (122, hips + .02)], width=.030)
    with s.at((.180, hips - .060, -.075), rot=(0, 118, 0)):
        s.box((0, 0, 0), (.150, .135, .070), BURLAP, "hips", bevel=.020, bevel_segments=2, taper=(.88, .80))
        s.box((0, .036, .012), (.158, .075, .066), tint(BURLAP, 1.25), "hips", bevel=.012)
        s.box((0, .006, .050), (.020, .034, .010), LEATHER, "hips", bevel=.003)
        for i, x in enumerate((-.045, -.012)):
            s.limb([((x, .04, -.004), .015), ((x - .008, .100, -.008), .017)], "#e5742a", "hips", sides=6)
            for j in range(3):
                a = -.5 + .5 * j
                s.limb([((x - .008, .10, -.008), .006), ((x - .008 + .035 * a, .165 - .01 * abs(j - 1), -.012 + .02 * (j - 1)), .010), ((x + .06 * a, .195 - .02 * i, -.02 + .03 * (j - 1)), .002)],
                       "#6fa23c", "hips", sides=4)

    # Rolled linen sleeves, bare working arms.
    sleeve(s, LINEN, radius=.055, end=1.05)
    arm(s, SKIN, radius=.047, start=.80, wrist=.034)
    with s.arm_space("forearm.L"):
        for y0, rad in ((.018, .062), (-.012, .060)):
            s.ring((0, y0, 0), rad - .008, .016, LINEN, "forearm.L", sides=12, tube=6, rot=(5, 0, 4))
    hand(s, SKIN, size=1.08)

    # Trouser patch, wraps and turnshoes.
    knee = r["shin.L"]
    with s.side("L"):
        s.box((knee.x + .004, knee.y + .030, knee.z + .058), (.082, .092, .016), PATCH, "thigh.L", bevel=.004, rot=(-4, 4, 5))
        for i in range(3):
            for k in (-1, 1):
                s.box((knee.x + .004 + .041 * k, knee.y + .004 + .026 * i, knee.z + .064), (.020, .006, .008), LINEN, "thigh.L", bevel=0, rot=(0, 0, 5), ao=.2)
    with s.side("R"):
        s.box((knee.x, knee.y - .065, knee.z + .052), (.070, .070, .014), "#a9743f", "shin.L", bevel=.004, rot=(4, 0, -7))
    shin_wraps(s, "#cdb68a", start=1.34, end=1.88, radius=.066, turns=4)
    boot(s, LEATHER, top=.135, shaft=.054, width=.056, length=.235, toe=1.0, cuff=tint(LEATHER, 1.35))

    # Burlap hood and its torn shoulder cape, tied with a rope bow.
    neck(s, SKIN, .052)
    top = r["neck"].y + .030
    n = 30

    def cowl(u, v):
        a = 2 * pi * u
        out = .070 + .182 * v ** .62
        deep = .062 + .135 * v ** .62
        fold = 1 + .05 * v * cos(9 * a)
        fall = .185 * v ** 1.6 * (1 + .18 * cos(a) ** 2)
        tear = ragged(u % 1, n, .042, 2) * v ** 4
        return (out * sin(a) * fold, top + .012 * (1 - v) - fall + tear, deep * cos(a) * fold + .004)
    two_faced(s, cowl, n, 5, .014, BURLAP, tint(BURLAP, .6), "chest", rim=tint(BURLAP, 1.22), rim_at=lambda u, v: v > .82, loop=True, fade=(.85, 1.1))
    # The hood is down: a thick roll round the neck and an empty bag of cloth behind it.
    s.ring((0, top + .004, -.004), (.098, .096), .032, tint(BURLAP, 1.12), "chest", sides=16, tube=7, rot=(-10, 0, 0))
    s.body([(top - .150, .020, .014, 0, -.196), (top - .110, .070, .040, 0, -.180), (top - .040, .118, .066, 0, -.142), (top + .020, .128, .070, 0, -.108), (top + .046, .104, .050, 0, -.104),
            (top + .030, .070, .026, 0, -.104)], [BURLAP, BURLAP, BURLAP, tint(BURLAP, 1.3), tint(BURLAP, .45)], "chest", sides=14, shape=lambda a, t: 1 + .06 * cos(5 * a), crease=45)
    bow = Vector((0, r["neck"].y - .012, .152))
    s.ball(bow, (.018, .018, .015), ROPE, "chest", sides=7, rows=5)
    for k in (-1, 1):
        rope(s, [bow, bow + Vector((.040 * k, .026, .010)), bow + Vector((.066 * k, .004, .008)), bow + Vector((.040 * k, -.016, .012)), bow], .0085, ROPE, "chest", twist=45)
        rope(s, [bow, bow + Vector((.020 * k, -.050, .016)), bow + Vector((.026 * k, -.100 - .015 * k, .012))], .0080, ROPE, "chest", twist=45)

    first = len(s.parts)
    head(s, SKIN, eyes="#3a2413", brow=HAIR, jaw=.95, nose=.92, lips=tint(SKIN, .93), ears=1.1)
    with head_space(s):
        s.tube([(-.042, .062, .127), (-.018, .050, .138), (.018, .049, .138), (.046, .067, .126)], .0058, "#8c3b26", "head", per=2, sides=5)
    eyelids(s, tint(SKIN, .86))
    calm(s, first)
    shaggy_hair(s)
    straw_hat(s, r["hat"], (-9, 0, 5), hat)
    with s.held("R"):
        felling_axe(s, tool)

    return dict(sculpt=s, height=1.75, stride=2.6, clips=motion(rig))


def motion(rig):
    rig.stance = dict(hips=(-.015, -.018, 0), hips_r=(0, -8, 2), spine=(-2, 0, -2), chest=(-3, 4, 0), head=(2, 6, 0),
                      arm_R=(.30, -.20, .52), elbow_R=(.6, -.9, -.2), aim_R=(.42, .50, -.76), edge_R=(.1, .85, .55),
                      arm_L=(.06, -.70, .13), elbow_L=(1, .1, -.7), foot_L=(.045, 0, .07), foot_R=(.03, 0, -.03), splay_L=24, splay_R=14)
    wind = dict(hips=(-.03, -.03, -.05), hips_r=(-5, -26, 0), spine=(-7, -12, 0), chest=(-9, -14, 4), head=(9, 34, 0),
                arm_R=(.34, .52, -.10), elbow_R=(1, .3, .2), aim_R=(.30, .50, -.80), edge_R=(0, .8, .6), foot_L=(.05, 0, .17), foot_R=(.07, 0, -.12))
    chop = dict(hips=(.01, -.11, .09), hips_r=(12, 10, 0), spine=(12, 8, 0), chest=(11, 8, -2), head=(-20, -14, 0),
                arm_R=(-.24, -.34, .78), elbow_R=(1, -.3, -.2), aim_R=(-.10, -.12, .99), edge_R=(0, -.99, -.1), foot_L=(.06, 0, .27), foot_R=(.07, 0, -.17), toe_R=20)
    rock = dict(chop, hips=(.01, -.095, .07), spine=(9, 6, 0), chest=(8, 6, -2), arm_R=(-.22, -.28, .76), aim_R=(-.08, .06, .99))
    ready = dict(hips=(0, -.05, .02), hips_r=(4, -8, 0), spine=(4, 0, 0), chest=(3, 0, 0), head=(-4, 8, 0), arm_R=(.10, -.32, .62), elbow_R=(1, -.4, -.2),
                 aim_R=(.05, .55, .72), edge_R=(0, -.5, .8), foot_L=(.05, 0, .17), foot_R=(.06, 0, -.12))
    work = keys(.95, [(0, ready), (.34, wind, "stop"), (.52, chop, "hit"), (.64, rock), (.70, rock), (1, ready)], base=ready, loop=True, impact=.52)
    swing = keys(.76, [(0, {}), (.36, wind, "stop"), (.53, chop, "hit"), (.66, rock, "stop"), (1, {}, "stop")], base=rig.stance, impact=.53)
    grip = lambda t: min(ramp(.04, .22)(t), ramp(.98, .78)(t))        # noqa: E731
    scurry = dict(hips_r=(0, 0, 0), spine=(0, 0, 0), chest=(0, 0, 0), head=(0, 0, 0), foot_L=(.01, 0, 0), foot_R=(.01, 0, 0))
    fall = fall_back(rig, **{"skirt.F": (15, 0, 0), "skirt.B": (-9, 0, 0)})
    after.rig = rig

    def scatter(p, t):
        """The hat rolls off and the axe lands beside the open hand."""
        place(p, "hat", (.66, .055, -1.22), (turn(0, 30, 0) @ turn(8, 0, -6)).to_quaternion(), ramp(.42, .72)(t))
        place(p, "tool", (-.62, .025, -.12), (turn(0, 24, 0) @ turn(0, 0, -60)).to_quaternion(), ramp(.36, .66)(t))
    return {
        "idle": idle(rig, seconds=3.4, sway=1.6, look=16, extra=lambda t: dict(toe_L=0, aim_R=(.42, .50 + .05 * sin(4 * pi * t), -.76))),
        "walk": run(rig, scurry, stride=2.6, bob=.05, lean=15, arms=.46, swing_R=.12, carry_R=(.28, -.22, .50), extra=lambda t: dict(elbow_R=(.6, -.9, -.2))),
        "work": both_hands(rig, work, -.21), "attack": both_hands(rig, swing, -.21, hold=grip),
        "hurt": hurt(rig), "dead": after(fall, scatter),
    }
