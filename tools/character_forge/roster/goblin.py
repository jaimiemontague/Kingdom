"""Goblin: a wiry, half-starved scavenger with torn ears and a greasy topknot, a rusty plate tied on with cord, a notched iron cleaver and a splintered plank shield."""
from math import cos, exp, pi, radians, sin

from mathutils import Vector

from body import ARM, LEG, hand, head_point, head_space
from kit import M, Sculpt, mix, ragged, rough, smoothstep, tint
from rig import Clip, Humanoid, chain, keys, wave
from roster._goblins import (ARM_LUMPS, BONE, LEG_LUMPS, OLD_BONE, SHOULDER_ARM, chopper, ear, flesh, foot, fur_ring, goblin_head, grounded, hide_paint, hill, lashing, layer, lie_down,
                             lock, loft, orb, pose, pulse, rag, scrap_plate, shoulder_pads, skull, spike, strap, tie, wrist)

SKIN, DARK, PALE = M.skin("#9c9b68"), "#53563a", "#bdb28a"
EAR = M.skin("#8f7650")
CLAW = M.bone("#4a3f30")
HAIR, HIDE = M.fur("#1d1916"), M.fur("#4d4031")
RAG, CORD, WRAP = M.cloth("#864a26"), M.cloth("#7d6b4c"), M.cloth("#9c8f72")
LEATHER, STRAP = M.leather("#4d3624"), M.leather("#33241a")
IRON, RUST, EDGE = M.metal("#8d8880"), M.metal("#80654f"), M.metal("#bdbab0")
PLANKS = [M.wood(c) for c in ("#6b5238", "#7d6446", "#5c4631", "#74593a", "#665039")]
HEAD = .99
STRIDE = 1.75


def build():
    rig = Humanoid(leg=.66, torso=.72, arm=1.0, shoulders=.92, hips=.95, neck=.9)
    s = Sculpt(rig, dirt=1.15)
    shoulder_pads(rig)
    sculpt_head(s)
    skin = sculpt_body(s)
    sculpt_limbs(s)
    sculpt_gear(s, skin)
    with s.held("R"):
        cleaver(s)
    plank_shield(s)
    return dict(sculpt=s, height=1.17, stride=STRIDE, clips=clips(rig, s))


# ------------------------------------------------------------------------ head
def sculpt_head(s):
    r = s.rig
    n, top = r["neck"], r["head"]
    # A scrawny neck, all cords.
    s.limb([(n + Vector((0, -.075, -.006)), .062), (n + Vector((0, -.02, -.002)), .047), (n + Vector((0, .02, .0)), .040), (top + Vector((0, .03, -.004)), .042), (top + Vector((0, .07, -.008)), .046)],
           SKIN, chain("chest", "neck", "head", soft=.03), sides=16, crease=75, paint=hide_paint(DARK, PALE, 2),
           shape=lambda a, t: 1 + .16 * sum(hill((a,), (x,), (.22,)) for x in (.55, 5.73, 2.6, 3.7)) + .10 * hill((a, t), (0, .55), (.3, .15)) + .10 * hill((a, t), (2 * pi, .55), (.3, .15)))
    goblin_head(s, SKIN, dark=DARK, pale=PALE, scale=HEAD, tusks=(.050, .036), nose=1.05, age=.5, seed=1,
                warts=((.098, .196, .0075), (.030, .118, .0065), (-.072, .118, .0085), (-.052, .020, .0070), (-.020, .236, .0065), (.066, .012, .0055), (-.098, .232, .0070)))
    ear(s, "L", SKIN, EAR, [(.118, .185, -.030), (.262, .222, -.085), (.420, .205, -.190)], scale=HEAD, seed=3, bites=((-1, .46, .055, .70), (1, .72, .035, .45)))
    ear(s, "R", SKIN, EAR, [(.118, .185, -.030), (.255, .212, -.080), (.390, .176, -.180)], scale=HEAD, seed=8, bites=((1, .40, .045, .60), (-1, .70, .05, .55), (1, .93, .12, .6)))
    # An iron ring torn half out of the lobe.
    p = r["ear.L"].lerp(r["tip.L"], .62)
    s.ring((p.x, p.y - .046, p.z + .010), .017, .0034, IRON, "ear.L", rot=(90, 30, 12), sides=10, tube=4)
    topknot(s)


def topknot(s):
    """What hair it has, scraped back over a scabby scalp and tied up with cord."""
    crown = Vector((0, .306, -.080))
    with head_space(s, HEAD):
        for i in range(8):
            a = radians(-150 + 43 * i)
            x, z = .108 * sin(a), -.030 + .118 * cos(a) * (.62 if cos(a) > 0 else 1.05)
            y = .250 + .012 * sin(i * 2.7) - .020 * (cos(a) < -.3)
            path = [(x, y, z), (x * .72, y + .038, z * .70 - .022), crown + Vector((x * .16, .006, .012 * cos(a)))]
            s.tube(path, [.004, .022, .010], tint(HAIR, .8 + .5 * (i % 3)), "head", per=2, sides=4, crease=80, grain="z")
        for y in (.000, .013):
            s.ring(tuple(crown + Vector((0, .010 + y, -.004 - y * .4))), .019 - y * .2, .0065, CORD, "head", rot=(-20 + 300 * y, 0, 6), sides=9, tube=4)
    root = head_point(s, crown, HEAD)
    s.rig.dangle("tuft", "head", [root, root + Vector((0, .055, -.095)), root + Vector((0, -.03, -.185))], stiff=.42, drag=.6, limit=(-35, 45))
    bone = chain("head", "tuft.0", "tuft.1", soft=.03)
    for i in range(9):
        a = 2.4 * i
        out, ln = .20 + .80 * (i / 8) ** .5, (1.0, .72, .9, .62, .84)[i % 5]
        x, y = sin(a) * out, cos(a) * out
        lock(s, [root + Vector(q) for q in ((x * .006, .004, y * .006), (x * .030, .062 + .014 * y, -.022 + .010 * y), (x * .052, .070 + .030 * y, -.080 * ln),
                                            (x * .062 + .008 * sin(i), .020 + .034 * y, -.150 * ln), (x * .068 + .014 * sin(i * 1.7), -.060 * ln + .030 * y, -.205 * ln))],
             .0145, tint(HAIR, .8 + .7 * (i % 4 == 1)), bone, sides=4)


# ------------------------------------------------------------------------ body
def sculpt_body(s):
    h = s.rig["hips"].y
    spine = chain("hips", "spine", "chest", soft=.05)

    def ribs(x, y, fore):
        """-1 between two ribs to 1 on one, 0 off the cage. They run down towards the front."""
        a, arch = abs(x), .10 * max(0, fore) * (1 - abs(x) / .14)
        cage = smoothstep(.105 + arch, .140 + arch, y) * smoothstep(.310, .275, y) * smoothstep(.012, .045, a)
        return cage * cos(2 * pi * (y + .040 * fore + .25 * max(0, a - .03) * (fore > 0)) / .043)

    def bones(p, out):
        """Ribs, breastbone, collarbones, hollow belly in front; shoulder blades and a row of knuckly vertebrae behind."""
        x, y, z = p[0], p[1] - h, p[2]
        a, fore = abs(x), out[1]
        d = .0022 * rough(p, .05, 3) + .0068 * ribs(x, y, fore)
        if fore > 0:
            q = (a, y)
            d -= .016 * hill(q, (0, .135), (.050, .035)) * fore                         # under the ribs
            d -= .007 * hill(q, (0, .230), (.010, .055)) - .010 * hill(q, (.062, .262), (.040, .022))
            d += .011 * exp(-((y - .318 - .12 * a) / .0085) ** 2) * smoothstep(.13, .10, a) - .010 * hill(q, (0, .335), (.016, .016))
            d -= .010 * hill(q, (0, .052), (.009, .010)) - .008 * hill(q, (0, .030), (.060, .030))
        else:
            q = (a, y)
            d += (.0090 + .0060 * cos(2 * pi * y / .040)) * exp(-(x / .013) ** 2) - .008 * exp(-((a - .030) / .014) ** 2)
            d += .017 * hill(q, (.072, .255), (.026, .046)) + .008 * hill(q, (.052, .262), (.010, .050))
        return (x + out[0] * d, p[1], z + out[1] * d)
    blotched = hide_paint(DARK, PALE, 5, back=.75, spots="#5a3a2a")

    def paint(p, c):
        fore = p[2] / (abs(p[0]) * .75 + abs(p[2]) + 1e-6)
        c = tint(blotched(p, c), 1 + .34 * min(.25, ribs(p[0], p[1] - h, fore)))          # grime sits between the ribs
        return mix(c, PALE, .35 * hill((p[0], p[1] - h), (0, .08), (.07, .09)) * (p[2] > 0))
    skin = loft(s, [(h - .10, .066, .058, .064), (h - .05, .102, .078, .088), (h + .01, .104, .082, .086), (h + .06, .093, .085, .074), (h + .11, .097, .082, .080), (h + .17, .121, .097, .099),
             (h + .23, .138, .103, .112), (h + .285, .138, .090, .112), (h + .325, .114, .071, .096), (h + .362, .062, .054, .064), (h + .380, .046, .044, .050)],
         [h + y for y in (-.100, -.075, -.045, -.010, .025, .055, .080, .100, *(.115 + .0113 * i for i in range(18)), .325, .345, .365, .380)], SKIN, spine, bones, sides=26, face=.15, paint=paint, fade=(.84, 1.06))
    # Sores and warts.
    for deg, y, size in ((38, .200, .008), (-26, .075, .007), (218, .265, .010), (155, .180, .008), (200, .120, .007)):
        orb(s, skin(deg, h + y, .001), size, mix(SKIN, "#5f3b2c", .6), spine, sides=5, rows=3)

    # Rags round the hips: a rust-orange loincloth, scraps of hide, all held by one knotted strap.
    waist = (.111, .097)
    for angle, width, length, color, seed in ((78, 70, .150, HIDE, .4), (284, 74, .170, LEATHER, 2.0), (182, 92, .250, RAG, 1.2), (2, 74, .285, RAG, 2.7)):
        rag(s, angle=angle, width=width, size=waist, top=h + .020, length=length, color=color, seed=seed, torn=.10, notches=4, flare=.055, nu=8 if color is RAG else 5, nv=5 if color is RAG else 3)
    s.ring((0, h + .016, .002), (waist[0] + .002, waist[1] + .003), .009, STRAP, "hips", height=.032, sides=20, tube=4, rot=(2, 0, -4))
    s.box((.030, h + .012, .101), (.032, .036, .022), STRAP, "hips", rot=(0, 14, 24), bevel=.008)
    for k, ln in ((-1, .075), (1, .105)):
        s.limb([((.030, h + .006, .108), (.009, .004)), ((.030 + .012 * k, h - ln * .5, .120), (.009, .004)), ((.030 + .016 * k, h - ln, .124), (.004, .003))], STRAP, "skirt.F", sides=4)
    s.body([(h - .088, .010, .010, -.110, .030), (h - .080, .030, .024, -.112, .032), (h - .050, .036, .030, -.112, .032), (h - .020, .020, .017, -.108, .030), (h - .008, .010, .009, -.106, .029), (h + .010, .022, .016, -.108, .030)],
           LEATHER, "hips", sides=8, crease=60, dent=(.004, .03), dirt=1.5)        # a sack of other people's things
    with s.at((.088, h - .055, .072), rot=(6, 38, 10), scale=.026):        # somebody's cat
        skull(s, "skirt.F", color=OLD_BONE, sides=11, rows=10)
    s.limb([((.082, h + .010, .066), .0035), ((.088, h - .035, .072), .0035)], CORD, "skirt.F", sides=4)
    return skin


def sculpt_limbs(s):
    skin = hide_paint(DARK, PALE, 7, back=.45, blotch=.5, spots="#5a3a2a")
    with s.side("LR"):
        flesh(s, SHOULDER_ARM, [(.20, .036), (.60, .044), (.95, .048), (1.12, .047), (1.45, .039), (1.80, .032), (2.0, .034), (2.2, .037), (2.5, .031), (2.8, .024), (3.06, .025)], SKIN,
              chain(*SHOULDER_ARM, soft=.04), ARM_LUMPS, n=19, sides=9, paint=skin)
        flesh(s, LEG, [(-.16, .054), (.0, .066), (.25, .065), (.6, .053), (.9, .041), (1.0, .041), (1.3, .040), (1.6, .032), (1.85, .026), (2.02, .028)], SKIN,
              chain("hips", *LEG, soft=.045), LEG_LUMPS, n=17, sides=9, paint=skin)
    hand(s, SKIN, "R", size=.90, claws=CLAW)
    hand(s, SKIN, "L", size=.90)
    wrist(s, SKIN, .026)
    foot(s, SKIN, CLAW, length=.225, width=.043, toes=4, ankle=.032)
    # Filthy bandages, one coming undone.
    lashing(s, LEG, 1.42, 1.86, (.038, .034), WRAP, turns=3, width=.018, which="L", loose=.05)
    lashing(s, LEG, 1.55, 1.90, (.037, .034), WRAP, turns=3, width=.014, which="R")
    lashing(s, ARM, 1.45, 1.92, (.036, .031), WRAP, turns=4, width=.015, which="R", loose=.06)


def sculpt_gear(s, skin):
    h, r = s.rig["hips"].y, s.rig
    spine = chain("hips", "spine", "chest", soft=.05)
    # Half a knight's breastplate, bent round the shoulder and tied down with cord.
    with s.side("R"), s.at(r["pad.L"], rot=(6, 4, -30)):
        plate = scrap_plate(s, "pad.L", [RUST, tint(RUST, .7)], rivets=((.22, .16), (.50, .12), (.78, .17), (.34, .84), (.70, .80)), colors=lambda u, v: int(v < .14))
        tie(s, plate, .30, .006, CORD, "pad.L")
        tie(s, plate, .62, .005, CORD, "pad.L")
    strap(s, skin, [(-58, h + .300), (-25, h + .262), (20, h + .200), (62, h + .160), (105, h + .150), (145, h + .200), (185, h + .275), (218, h + .312)], (.0065, .0065), CORD, spine, sides=5)
    # Trophy string: teeth and finger bones.
    strap(s, skin, [(-82, h + .345), (-42, h + .305), (-13, h + .268), (13, h + .264), (42, h + .300), (82, h + .345)], (.0035, .0035), STRAP, "chest")
    for i, (deg, y) in enumerate(((-36, .296), (-20, .274), (-3, .264), (15, .264), (34, .288))):
        a = skin(deg, h + y, .007)
        spike(s, a, a + Vector((.004, -.036 - .012 * (i % 2), .010)), .0065, (BONE, OLD_BONE)[i % 2], "chest", sides=5, blunt=.3 * (i % 2))
    # Mangy pelt over the other shoulder.
    fur_ring(s, h + .350, (.070, .070), [HIDE, tint(HIDE, .7), tint(HIDE, 1.35)], "chest", count=7, arc=(60, 215), length=.095, radius=.019, drop=-.55, z=-.012)
    fur_ring(s, h + .325, (.104, .090), [tint(HIDE, .7), HIDE], "chest", count=7, arc=(70, 205), length=.090, radius=.019, drop=-.8, z=-.012, seed=2)
    # A saucepan lid for a knee guard.
    k = r["shin.L"]
    s.lathe([(.002, .012), (.022, .009), (.040, .0), (.046, -.008), (.043, -.012)], RUST, "shin.L", center=(k.x, k.y + .004, k.z + .046), rot=(82, 0, 8), sides=12, dent=(.004, .03), dirt=1.7, crease=35)
    lashing(s, LEG, 1.03, 1.10, (.044, .042), CORD, turns=2, width=.005, which="L")


# --------------------------------------------------------------------- weapons
def cleaver(s):
    """Pot iron beaten flat, ground on one side, chewed up by other people's armour."""
    s.limb([((0, .004, -.105), .013), ((0, 0, -.05), .016), ((0, 0, .04), .014), ((0, 0, .125), .016)], M.wood("#4a3726"), "hand.L", sides=7, front=(0, 1, 0), grain="z")
    for z in (.066, .092):
        s.ring((0, 0, z), .0165, .0068, CORD, "hand.L", rot=(90 + 9 * sin(z * 90), 0, 0), sides=7, tube=4)
    s.tube([(0, .010, -.095), (.012, .034, -.110), (.006, .060, -.080), (.0, .075, -.040)], .0035, CORD, "hand.L", per=2, sides=4)

    def stained(p, c):
        k = smoothstep(.06, .30, rough(p, .09, 6)) * smoothstep(.02, -.07, p[1])
        return mix(c, "#4a2a1c", .6 * k)
    chopper(s, [(.095, .014, .014), (.128, .020, .030), (.150, .030, .078), (.205, .034, .104), (.222, .034, .078), (.250, .035, .094), (.345, .040, .112), (.372, .040, .088), (.400, .042, .116),
                (.455, .044, .110), (.492, .024, .092), (.512, -.012, .060)], .016, IRON, EDGE, nicks=.016, paint=stained, seed=2, step=.024)
    orb(s, (0, .010, .455), (.0095, .012, .012), M.plain("#0f0c0a"), "hand.L", sides=8, rows=4, dirt=0)


def plank_shield(s):
    """Five boards off a farm gate, split and tied and nailed, with a face smeared on in ash."""
    ln = (s.rig["hand.L"] - s.rig["forearm.L"]).length
    bone, ash = "forearm.L", M.cloth("#93886c")
    bow = lambda x: .012 - .9 * x * x                   # noqa: E731
    with s.arm_space("forearm.L", "L", offset=(.050, -ln * .50, 0)), s.at(rot=(0, 90, 0)):
        for i, (x, w, lo, hi, lean) in enumerate(((-.128, .058, -.115, .140, 4), (-.068, .062, -.200, .175, -2), (-.004, .064, -.170, .225, 1.5), (.062, .064, -.215, .120, -1), (.124, .056, -.120, .165, -5))):
            def board(u, v, x=x, w=w, lo=lo, hi=hi, i=i):
                split = (.050 * ragged(u, 3, i + .3) * smoothstep(.75, 1, v) - .060 * ragged(u, 3, i + 5.1) * smoothstep(.25, 0, v))
                return ((u - .5) * w + .003 * sin(v * 7 + i), lo + (hi - lo) * v - split, .004 * rough((i, v * 2, u), 1.0))
            with s.at((x, 0, bow(x)), rot=(0, 95 * x, lean)):
                s.sheet(board, 5, 6, .017, PLANKS[i], bone, grain="y", crease=30, dent=(.002, .03))
        for y, tilt, color in ((-.085, 3, PLANKS[2]), (.092, -4, RUST)):
            s.limb([((x, y + x * tilt * .02, bow(x) + .015), (.015, .007)) for x in (-.158, -.10, -.03, .04, .10, .156)], color, bone, sides=5, front=(0, 0, 1), dent=(.003, .04), dirt=1.6)
            for x in (-.124, .0, .124):
                orb(s, (x + .004 * sin(x * 90), y + .003, bow(x) + .024), (.0065, .0065, .005), IRON, bone, sides=5, rows=3, dirt=1.8)
        # Ash and spit: two slanted eyes and a row of teeth, dragged on with the fingers.
        for stroke in ([(-.100, .062), (-.066, .040), (-.026, .022)], [(-.096, .036), (-.060, .020), (-.030, .016)], [(.108, .066), (.070, .044), (.030, .020)], [(.100, .040), (.066, .022), (.036, .012)],
                       [(-.112, -.022), (-.060, -.042), (.0, -.046), (.062, -.040), (.116, -.018)], [(-.070, -.018), (-.064, -.066)], [(-.026, -.022), (-.030, -.072)], [(.018, -.022), (.022, -.070)], [(.064, -.016), (.058, -.064)]):
            n = len(stroke)
            s.limb([((x, y, bow(x) + .0105), (.0085 * (1 + .5 * sin(i * 2.3 + x * 60)) * (.45 if i == n - 1 else 1), .0030)) for i, (x, y) in enumerate(stroke)], ash, bone, sides=4, front=(0, 0, 1), ao=.3)
        # A snapped arrow nobody bothered to pull out.
        s.limb([((-.040, .145, .0), .0042), ((-.052, .162, .075), .0042)], M.wood("#a08a62"), bone, sides=5, grain="z")


# ------------------------------------------------------------------- animation
SOLE = [(.08, .0, -.075), (.14, .0, -.075), (.055, .0, .08), (.16, .0, .07), (.065, .0, .195), (.12, .0, .195), (.165, .0, .165)]      # heel, ball and claws


def clips(rig, s):
    ready = pose({}, hips=(0, -.055, -.02), hips_r=(16, -12, 0), spine=(14, 0, 0), chest=(8, 4, 0), look=(-10, 4, 0),
                 hand_R=(.52, -.42, .46), bend_R=(1, -.2, -.6), point_R=(.05, .62, .78), knuckle_R=(-.1, -.6, .8),
                 hand_L=(.42, -.46, .50), bend_L=(1, .05, -.35), foot_L=(.055, 0, .07), foot_R=(.055, 0, -.07), splay_L=24, splay_R=34)
    rig.stance = ready
    made = {"idle": idle(ready), "walk": scamper(ready), "attack": chop(ready), "attack2": hack(ready), "hurt": flinch(ready)}
    made = {name: grounded(rig, clip, SOLE) for name, clip in made.items()}
    return {**made, "dead": lie_down(s, die(rig, ready), .55, skip=("ear", "tip", "tuft", "skirt", "forearm.L", "hand.R"))}


def idle(ready):
    """Never still: sniffs about, then cackles with its shoulders going up and down."""
    left = pose(ready, look=(-4, 40, -10), hips=(.018, -.050, -.02), hand_R=(.50, -.36, .50))
    right = pose(ready, look=(-10, -38, 12), hips=(-.020, -.062, -.01), chest=(8, -6, 0))
    cackle = pose(ready, hips=(0, -.040, -.03), hips_r=(10, -8, 0), spine=(4, 0, 0), look=(-26, 6, 8), hand_R=(.56, -.20, .52), point_R=(.10, .95, .30),
                  hand_L=(.46, -.34, .46))
    base = keys(3.2, [(0, {}), (.10, {}, "stop"), (.16, left, "stop"), (.30, left, "stop"), (.37, right, "stop"), (.50, right, "stop"), (.60, cackle, "stop"),
                      (.86, cackle, "stop"), (1, {})], base=ready, loop=True)

    def life(t):
        laugh = pulse(t, .56, .90)
        ha = laugh * wave(t, 16)
        twitch = pulse(t, .20, .25) - pulse(t, .42, .46)
        return dict(hips=(0, .006 * wave(t, 3) + .012 * ha, 0), chest=(-2.0 * wave(t, 3) - 3 * ha, 0, 0), head=(4 * ha + 5 * twitch, 0, 9 * twitch),
                    shrug_L=3 * wave(t, 3) + 11 * ha, shrug_R=3 * wave(t, 3) + 11 * ha, jaw=(24 * laugh + 6 * ha + 3 + 3 * wave(t, 3), 0, 0),
                    arm_R=(0, .02 * wave(t, 6) + .03 * ha, 0), arm_L=(0, .03 * ha, 0),
                    lids=(155 * (pulse(t, .02, .07) + pulse(t, .325, .375)) + 45 * laugh, 0, 0))
    return layer(base, life)


def scamper(ready):
    """A lolloping gallop: both feet slap down one after the other, then a bound with the cleaver waved overhead."""
    stance, lead = .20, .17
    reach = STRIDE * stance / 2

    def foot(t):
        t %= 1.0
        if t < stance:
            u = t / stance
            return (0, 0, .02 + reach - 2 * reach * u), -16 * (1 - smoothstep(0, .3, u)) + 40 * smoothstep(.45, 1, u)
        u = (t - stance) / (1 - stance)
        z = .02 - reach + 2 * reach * smoothstep(.20, .92, u) - .12 * sin(pi * min(1, u * 2))
        return (0, .20 * sin(pi * u ** .8) ** 1.1, z), 40 + 30 * sin(pi * min(1, u * 1.7)) - 56 * smoothstep(.4, 1, u)

    def posed(t):
        (fl, tl), (fr, tr) = foot(t), foot(t - lead)
        up = -cos(2 * pi * (t - .19))           # one bound per loop, lowest between the two footfalls
        rock = cos(2 * pi * (t - .04))          # nose down on landing, up at take-off
        shake = wave(t, 2, .1)
        return pose(ready, hips=(0, -.050 + .070 * up, .02), hips_r=(26 + 9 * rock, -12 + 6 * wave(t, 1, .1), 4 * wave(t, 1, .2)),
                    spine=(12 + 5 * rock, 4, 0), chest=(6 + 3 * rock, 6, 0), look=(-14 + 6 * wave(t, 1, -.1), -3, 5 * wave(t, 1, .3)), jaw=(16 + 8 * up, 0, 0),
                    hand_R=(.56 + .05 * shake, .74 + .10 * up, .30 + .08 * rock), bend_R=(1, -.4, .1), point_R=(.16 + .18 * shake, .92, -.10 + .30 * rock),
                    knuckle_R=(0, .3, 1), hand_L=(.52, -.48 - .12 * up, .50 - .22 * rock), bend_L=(1, .35, -.45),
                    foot_L=(.02 + fl[0], fl[1], fl[2]), toe_L=tl, foot_R=(.02 + fr[0], fr[1], fr[2]), toe_R=tr, splay_L=12, splay_R=12,
                    shrug_L=6 * up, shrug_R=10)
    return Clip(.41, posed, True, travel=STRIDE)


def chop(ready):
    """Leaps up with the cleaver behind its head and comes down on the target with everything it has."""
    crouch = pose(ready, hips=(0, -.12, -.05), hips_r=(20, -20, 0), chest=(8, -14, 0), look=(-6, 6, 0), hand_R=(.62, .10, -.10), point_R=(.3, .8, -.5),
                  knuckle_R=(0, .5, .8), hand_L=(.40, -.30, .62), jaw=(6, 0, 0))
    leap = pose(ready, root=(0, .15, .02), hips=(0, -.02, 0), hips_r=(-4, -26, 0), spine=(-10, -6, 0), chest=(-10, -12, 0), look=(4, 4, -6), jaw=(32, 0, 0),
                hand_R=(.34, .82, .02), bend_R=(1, .2, .2), point_R=(.05, .30, -.95), knuckle_R=(0, .95, .3), hand_L=(.80, .10, .40),
                foot_L=(.06, .07, .10), foot_R=(.06, .11, -.14), toe_L=20, toe_R=45)
    land = pose(ready, hips=(0, -.13, .12), hips_r=(38, 14, 0), spine=(20, 6, 0), chest=(14, 10, 0), look=(4, -4, 8), jaw=(26, 0, 0),
                hand_R=(.10, -.16, .90), bend_R=(1, .3, -.2), point_R=(-.12, -.10, .98), knuckle_R=(0, -1, -.1), hand_L=(.80, .0, -.30),
                foot_L=(.07, 0, .24), foot_R=(.07, 0, -.10), toe_R=26)
    stuck = pose(land, hips=(0, -.14, .11), look=(-4, -4, -6), jaw=(10, 0, 0))
    return keys(.74, [(0, {}), (.18, crouch, "stop"), (.38, leap, "stop"), (.54, land, "hit"), (.70, stuck, "stop"), (1, {}, "stop")], base=ready, impact=.54)


def hack(ready):
    """A flat, two-footed side swipe with the whole body thrown round after the blade."""
    wind = pose(ready, hips=(-.03, -.10, -.03), hips_r=(12, -46, 0), spine=(8, -20, 0), chest=(4, -22, 0), look=(4, -8, -10), jaw=(8, 0, 0),
                hand_R=(.86, -.06, -.40), bend_R=(.3, .4, -1), point_R=(.55, .45, -.70), knuckle_R=(.8, 0, .5), hand_L=(.10, -.34, .74),
                foot_L=(.05, 0, .12), foot_R=(.08, 0, -.12))
    swipe = pose(ready, hips=(.03, -.11, .10), hips_r=(20, 30, 0), spine=(10, 14, 0), chest=(6, 16, 0), look=(4, 6, 10), jaw=(32, 0, 0),
                 hand_R=(-.02, -.26, .92), bend_R=(1, .4, .1), point_R=(-.45, -.10, .88), knuckle_R=(-.9, -.1, -.4), hand_L=(.86, -.20, -.36),
                 foot_L=(.07, 0, .22), foot_R=(.07, 0, -.13), toe_R=24)
    past = pose(swipe, hips_r=(18, 54, 0), chest=(6, 24, 0), look=(6, 14, 14), hand_R=(-.62, -.24, .52), point_R=(-.92, .05, -.35), knuckle_R=(-.3, 0, -.9),
                jaw=(18, 0, 0))
    return keys(.68, [(0, {}), (.32, wind, "stop"), (.52, swipe, "hit"), (.66, past, "stop"), (1, {}, "stop")], base=ready, impact=.52)


def flinch(ready):
    """Yelps, ducks behind the shield and hops back on one foot."""
    ouch = pose(ready, root=(0, .05, -.06), hips=(0, -.04, -.06), hips_r=(-12, 18, 6), spine=(-8, 8, 0), chest=(-4, 10, 0), look=(-24, -18, 16), jaw=(34, 0, 0),
                hand_L=(.30, .02, .60), hand_R=(.92, .06, .10), point_R=(.7, .7, .1), foot_L=(.08, .10, .18), toe_L=-20, shrug_L=16, shrug_R=16)
    return keys(.36, [(0, {}), (.30, ouch, "stop"), (1, {}, "stop")], base=ready)


def die(rig, ready):
    """Spins round, topples backwards with its feet in the air, kicks once and is still."""
    leg = rig.leg_len
    reel = pose(ready, root=(0, .06, -.04), root_r=(-10, 40, 0), hips_r=(-14, 0, 8), spine=(-10, 0, 0), chest=(-8, 0, 0), look=(-30, 0, 14), jaw=(34, 0, 0),
                hand_R=(.90, .40, .10), hand_L=(.90, .30, .20), foot_L=(.08, .08, .10), foot_R=(.05, .02, 0))
    lie = dict(root=(0, .11, -leg * .7), root_r=(-84, 26, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(4, 0, 0), chest=(4, 4, 0), head=(-12, 30, 0),
               jaw=(26, 0, 0), lids=(155, 0, 0),
               arm_R=(.86, .32, -.50), arm_L=(.72, -.40, .10), aim_R=(.60, .80, .02), edge_R=(.8, -.6, 0), free=1.0, foot_L=(.15, .03, -.04), foot_R=(.12, .12, .02),
               toe_L=10, toe_R=25, splay_L=40, splay_R=40)
    kick = dict(lie, lids=(0, 0, 0), foot_L=(.14, .24, .34), foot_R=(.12, .20, .40), root_r=(-92, 26, 0), head=(20, 20, 0))
    return keys(1.05, [(0, {}), (.24, reel), (.52, kick, "hit"), (.64, dict(kick, foot_L=(.14, .16, .22)), "stop"), (.74, dict(kick, foot_R=(.12, .14, .22))),
                       (.90, lie, "stop"), (1, lie, "stop")], base=ready)
