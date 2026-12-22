"""Dire wolf: lean and shaggy, silver ruff over a dark back stripe, cream muzzle and belly, amber eyes and a snarl."""
from math import cos, pi, sin
from random import Random

from mathutils import Vector

from kit import Sculpt, mix, smoothstep, tint, turn
from rig import Clip, Poser, Rig, chain, use, wave
from roster._beasts import Trunk, both, claw, coat, planted, posed, spread, tuft

COAT, PALE, DARK, STRIPE = "#868e9a", "#bcc3c9", "#525a68", "#2d313b"
CREAM, WHITE, SILVER, INK = "#dcd4c2", "#f3ead6", "#dfe4e8", "#15151b"
AMBER, PINK, TONGUE = "#f47f06", "#8d5a58", "#c4505a"
PAWS = ("FL", "FR", "HL", "HR")

# Pose keys. Body parts are (pitch, yaw, roll); paws are (out, up, fwd) from where they stand at rest.
# toe_*: paw pitch, + is heel up. cuff_*: pitch of the pastern / hock above it. lids: 1 = eyes shut.
REST = dict(root=(0, 0, 0), root_r=(0, 0, 0), body=(0, 0, 0), body_r=(0, 0, 0), loin=(0, 0, 0), chest=(0, 0, 0), neck=(0, 0, 0),
            head=(0, 0, 0), jaw=8.0, lids=0.0, ears=(0, 0, 0), ear_L=0.0, ear_R=0.0, tail=(0, 0, 0),
            **{p: (0, 0, 0) for p in PAWS}, **{"toe_" + p: 0.0 for p in PAWS}, **{"cuff_" + p: 0.0 for p in PAWS})


def skeleton():
    j = {"root": (None, (0, 0, 0)), "body": ("root", (0, .76, 0)), "loin": ("body", (0, .77, -.13)), "pelvis": ("loin", (0, .77, -.34)),
         "chest": ("body", (0, .77, .12)), "neck": ("chest", (0, .84, .36)), "head": ("neck", (0, .905, .55)), "jaw": ("head", (0, .855, .615)),
         "lids": ("head", (0, .98, .68)), "tail": ("pelvis", (0, .80, -.56))}
    for s, k in ((".L", 1), (".R", -1)):
        for name, parent, (x, y, z) in (
                ("ear", "head", (.088, 1.02, .535)),
                ("blade", "chest", (.105, .86, .24)), ("arm", "blade", (.135, .62, .37)), ("fore", "arm", (.142, .45, .20)),
                ("wrist", "fore", (.142, .165, .235)), ("fpaw", "wrist", (.146, .055, .265)),
                ("thigh", "pelvis", (.095, .70, -.42)), ("shin", "thigh", (.140, .46, -.29)), ("hock", "shin", (.136, .28, -.54)),
                ("hpaw", "hock", (.142, .055, -.475))):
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
    p.move("lids", Vector((0, -.012, -.050)) * (1 - min(1, max(0, q["lids"]))))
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
def spine(front=("body", "chest", "neck", "head"), soft=.09):
    """Skin weights along the whole back: forward joints ahead of the middle, loin and pelvis behind it."""
    ahead, behind = chain(*front, soft=soft), chain("body", "loin", "pelvis", soft=soft)
    return lambda p: ahead(p) if p[2] > 0 else behind(p)


def torso(s, rng):
    trunk = Trunk([((0, .755, -.63), .045, .05, .05), ((0, .755, -.58), .105, .100, .115), ((0, .755, -.44), .146, .130, .165),
                   ((0, .755, -.27), .132, .118, .150), ((0, .755, -.12), .130, .120, .160), ((0, .750, .06), .152, .145, .225),
                   ((0, .755, .22), .176, .172, .255), ((0, .790, .36), .165, .170, .215), ((0, .845, .47), .135, .152, .165),
                   ((0, .895, .56), .110, .125, .125), ((0, .920, .64), .07, .08, .08)])
    bone = spine()

    def paint(a, t):
        a = abs(a)
        return 0 if a < 20 else 1 if a < 55 else 2 if a < 125 else 3
    trunk.mesh(s, [STRIPE, DARK, COAT, tint(CREAM, .9)], bone, paint, sides=20)

    # Fur, from the rump forward so each row overlaps the one behind it.
    rows = []
    for i, t in enumerate(spread(.10, .62, 10)):
        odd = i % 2
        hackle = 1 + .35 * smoothstep(.35, .62, t)
        rows.append((t, both(11) if odd else both(0), .140 * hackle, .078 * hackle, STRIPE, tint(STRIPE, 1.25)))
        rows.append((t, both(33 + 6 * odd), .130, .074, DARK if odd else STRIPE, DARK))
        rows.append((t, both(60 + 9 * odd, 88 + 10 * odd), .128, .074, COAT, tint(COAT, 1.22)))
        rows.append((t, both(118 + 8 * odd), .125, .070, mix(COAT, CREAM, .45), CREAM))
        if 1 < i:
            rows.append((t, both(150 + 10 * odd), .115, .064, tint(CREAM, .92), WHITE))
    coat(s, trunk, bone, rows, rng=rng, lift=.34, sink=.03, curl=-.16)
    # The ruff: big layered wedges standing out round the neck and shoulders, silver tipped.
    for i, (t, length) in enumerate(((.60, .25), (.675, .28), (.755, .27), (.83, .23))):
        off = 13 * (i % 2)
        tone = mix(COAT, PALE, (.35, .60, .80, .95)[i])
        coat(s, trunk, bone, [(t, both(0) if i % 2 else both(13), length * 1.12, .125, STRIPE, tint(STRIPE, 1.4))], rng=rng, lift=.62, curl=.02, droop=0)
        coat(s, trunk, bone, [(t, both(30 + off, 56 + off, 82 + off), length, .108, tone, mix(tone, SILVER, .65)),
                              (t, both(110 + off), length * .95, .104, mix(tone, CREAM, .4), SILVER)], rng=rng, lift=.44, curl=-.22)
    for i, t in enumerate((.70, .77, .84)):             # shaggy bib under the throat
        coat(s, trunk, bone, [(t, both(180, 150) if i % 2 else both(165, 137), .20, .105, tint(CREAM, .92), WHITE)], rng=rng, lift=.42, droop=.55)


def head(s):
    with s.at(s.rig["head"], scale=1.24):
        skull = Trunk([((0, .010, -.10), .070, .065, .075), ((0, .022, -.04), .112, .088, .096), ((0, .026, .035), .126, .090, .090),
                       ((0, .018, .090), .108, .078, .074), ((0, .000, .130), .078, .060, .054), ((0, -.010, .180), .064, .047, .040),
                       ((0, -.015, .240), .059, .041, .036), ((0, -.016, .288), .052, .036, .034), ((0, -.015, .312), .030, .024, .022)])
        skull.mesh(s, [STRIPE, DARK, COAT, CREAM], "head",
                   lambda a, t: 0 if abs(a) < 20 and t < .45 else 1 if abs(a) < 40 else 2 if abs(a) < 80 else 3, sides=18)
        s.ball((0, .008, .306), (.031, .023, .021), INK, "head", sides=10, rows=6)
        s.ball((0, .018, .312), (.014, .007, .012), "#4a4c58", "head", sides=6, rows=4)
        for k in (-1, 1):
            s.tube([(.060 * k, -.036, .135), (.062 * k, -.047, .195), (.053 * k, -.043, .250), (.020 * k, -.034, .306)], .0085, INK, "head", sides=5, per=2)
            s.limb([((.018 * k, .048, .136), (.013, .010)), ((.056 * k, .067, .124), (.022, .015)), ((.099 * k, .079, .070), (.018, .012)), ((.110 * k, .074, .026), (.006, .006))],
                   STRIPE, "head", sides=6, crease=30)
            # Eyes: dark almond socket, burning amber iris, small pupil. The lids slide out of the skull to blink.
            turned = (-10, 36 * k, 18 * k)
            s.ball((.069 * k, .054, .104), (.038, .027, .022), INK, "head", rot=turned, sides=10, rows=6)
            s.ball((.073 * k, .054, .113), (.0275, .0185, .0185), AMBER, "head", rot=turned, sides=10, rows=6, glow=1.0, ao=0)
            s.ball((.0760 * k, .054, .1290), (.0062, .0070, .005), INK, "head", rot=turned, sides=6, rows=4, ao=0)
            s.ball((.0735 * k, .054, .114), (.0325, .023, .0210), DARK, "lids", rot=turned, sides=10, rows=6, ao=0)
            # Upper teeth: one long fang and three small ones a side.
            claw(s, (.036 * k, -.036, .272), (.039 * k, -.094, .280), .0130, WHITE, "head", bend=(0, 0, .005))
            for z, d in ((.232, .027), (.200, .024), (.170, .020)):
                claw(s, (.050 * k, -.040, z), (.051 * k, -.040 - d, z), .0095, WHITE, "head", sides=4)
            claw(s, (.013 * k, -.036, .296), (.013 * k, -.058, .298), .0075, WHITE, "head", sides=4)
            # Ears: a hollow shell, dark behind, tufted inside.
            ear = "ear.L" if k > 0 else "ear.R"
            with s.at((.076 * k, .085, -.018), rot=(-8, 26 * k, -17 * k)):
                s.limb([((0, -.02, 0), (.052, .030)), ((0, .045, -.002), (.049, .024)), ((.002 * k, .100, -.004), (.030, .015)), ((.004 * k, .155, -.012), (.002, .002))],
                       [DARK, DARK, STRIPE], ear, sides=8, square=1.5, crease=30)
                s.limb([((0, .000, .020), (.032, .010)), ((0, .045, .019), (.031, .008)), ((.002 * k, .088, .012), (.018, .006)), ((.004 * k, .122, .004), (.002, .002))],
                       PINK, ear, sides=6, square=1.4, crease=30, fade=(.75, 1.2))
                for x, lean in ((-.022, .10), (.002, .04), (.026, -.06)):
                    tuft(s, (x, -.006, .022), (lean, 1, -.06), (0, 0, 1), .074, .030, CREAM, ear, thick=.25)
            # Cheek ruff sweeping back from the jaw.
            for x, y, z, length, dx, dy, tone in ((.096, .056, .020, .150, .70, .42, DARK), (.104, .026, .062, .165, .75, .10, COAT), (.108, -.012, .064, .180, .72, -.28, PALE),
                                                  (.094, -.050, .062, .175, .50, -.62, CREAM), (.060, -.078, .055, .160, .22, -.90, CREAM),
                                                  (.108, .005, .000, .185, .80, -.10, COAT), (.092, -.045, .000, .185, .55, -.55, PALE)):
                tuft(s, (x * k, y, z), (dx * k, dy, -1), (k, .15, .35), length, .092, tone, "head", tip=mix(tone, WHITE, .45), curl=-.10)
        for z, w, y in ((.095, .046, .082), (.060, .058, .096), (.020, .070, .102), (-.030, .078, .098)):       # crest between the ears
            tuft(s, (0, y, z), (0, .34, -1), (0, 1, .3), .130, w, STRIPE, "head", tip=DARK)
        # Lower jaw, tongue and teeth.
        s.limb([((0, -.052, .020), (.070, .032)), ((0, -.064, .080), (.062, .029)), ((0, -.068, .160), (.052, .024)), ((0, -.063, .238), (.043, .020)), ((0, -.057, .268), (.024, .011))],
               [COAT, CREAM, CREAM], "jaw", sides=10, square=2.4, front=(0, 1, 0), crease=50)
        s.limb([((0, -.042, .060), (.044, .006)), ((0, -.045, .160), (.041, .006)), ((0, -.042, .236), (.032, .006))], INK, "jaw", sides=6, front=(0, 1, 0))
        s.limb([((0, -.035, .060), (.026, .008)), ((0, -.035, .150), (.028, .010)), ((0, -.031, .222), (.022, .008)), ((0, -.032, .242), (.008, .004))],
               TONGUE, "jaw", sides=8, front=(0, 1, 0))
        for k in (-1, 1):
            claw(s, (.031 * k, -.048, .248), (.033 * k, .006, .256), .0110, WHITE, "jaw", bend=(0, 0, .005))
            for z in (.212, .182, .154):
                claw(s, (.041 * k, -.050, z), (.042 * k, -.024, z), .0090, WHITE, "jaw", sides=4)
        for x, z in ((0, .15), (-.030, .10), (.030, .10), (0, .06)):    # chin beard
            tuft(s, (x, -.078, z), (x * 2, -.62, -1), (0, -1, 0), .100, .060, CREAM, "jaw", tip=WHITE)


def legs(s, rng):
    r = s.rig
    sock = [mix(PALE, CREAM, f) for f in (.1, .35, .6, .85)]
    with s.side("LR"):
        P = lambda name, dx=0, dy=0, dz=0: r[name + ".L"] + Vector((dx, dy, dz))        # noqa: E731
        # Front: heavy shoulder, straight forearm, slim wrist.
        front = chain("chest", "blade.L", "arm.L", "fore.L", "wrist.L", soft=.05)
        s.limb([(P("blade", -.030, .02, -.02), (.050, .085)), (P("blade", .000, -.08, .02), (.076, .130)), (P("arm", -.012, .06, -.045), (.082, .130)),
                (P("fore", -.012, .070, .055), (.074, .102)), (P("fore", 0, 0, 0), (.056, .068)), (P("fore", 0, -.10, .018), (.048, .054)),
                (P("wrist", 0, .06, -.004), (.037, .040)), (P("wrist"), (.040, .043)), (P("wrist", .001, -.05, .015), (.036, .036)), (P("fpaw", 0, .0, 0), (.038, .040))],
               [COAT, COAT, COAT, COAT, mix(COAT, PALE, .5), *sock], front, sides=12, crease=60)
        # Hind: big haunch, narrow second thigh, long hock.
        hind = chain("pelvis", "thigh.L", "shin.L", "hock.L", soft=.055)
        s.limb([(P("thigh", -.020, .085, .02), (.052, .090)), (P("thigh", .006, .01, .015), (.076, .142)), (P("thigh", .014, -.10, .045), (.076, .132)),
                (P("shin", -.004, .05, -.030), (.064, .098)), (P("shin", 0, -.02, -.020), (.054, .072)), (P("shin", 0, -.095, -.125), (.043, .053)),
                (P("hock", 0, .035, .030), (.032, .038)), (P("hock", 0, -.01, -.004), (.035, .040)), (P("hock", 0, -.09, .022), (.030, .032)), (P("hpaw", 0, .01, -.005), (.036, .038))],
               [COAT, COAT, COAT, COAT, mix(COAT, PALE, .5), *sock], hind, sides=12, crease=60)
        for paw, size in (("fpaw", 1.08), ("hpaw", 1.0)):
            with s.at(P(paw, 0, -.055, 0), scale=size):
                s.limb([((0, .034, -.050), (.032, .024)), ((0, .034, .005), (.050, .032)), ((0, .030, .060), (.052, .028)), ((0, .024, .085), (.036, .022))],
                       CREAM, paw + ".L", sides=10, front=(0, 1, 0), square=2.3)
                s.box((0, .006, .012), (.066, .012, .080), INK, paw + ".L", bevel=.004)
                for x, z, w in ((-.037, .072, .020), (-.013, .090, .022), (.013, .090, .022), (.037, .072, .020)):
                    s.ball((x, .022, z), (w, .021, .030), WHITE, paw + ".L", sides=8, rows=5)
                    claw(s, (x, .024, z + .020), (x * 1.08, .004, z + .058), .0090, INK, paw + ".L", bend=(0, .008, 0), sides=4)
        # Feathering: shoulders, elbows, backs of the forearms, haunches, hocks. Laid top to bottom like shingles.
        out, rear = (1, .25, -.15), (.25, .15, -1)
        for joint, dx, dy, dz, d, face, length, width, tone, tip, bone in (
                ("blade", .046, .02, -.04, (.25, -.9, -.6), out, .19, .120, DARK, COAT, front), ("blade", .056, .00, .06, (.22, -1, -.35), out, .19, .120, DARK, COAT, front),
                ("blade", .070, -.08, .11, (.20, -1, -.30), out, .18, .115, COAT, PALE, front), ("blade", .074, -.10, .00, (.22, -.95, -.55), out, .19, .120, COAT, SILVER, front),
                ("blade", .060, -.12, -.09, (.22, -.8, -.8), out, .17, .105, COAT, PALE, front), ("arm", .066, .03, .03, (.10, -1, -.45), out, .17, .105, COAT, PALE, front),
                ("arm", .066, .00, -.07, (.12, -.9, -.7), out, .17, .105, COAT, PALE, front), ("arm", .052, -.10, -.08, (.04, -1, -.55), out, .15, .085, COAT, PALE, front),
                ("fore", .010, .02, -.050, (.05, -.75, -.7), rear, .135, .080, COAT, PALE, front), ("fore", .004, -.06, -.034, (.0, -1, -.45), rear, .12, .064, PALE, CREAM, front),
                ("fore", .004, -.14, -.014, (0, -1, -.40), rear, .10, .054, PALE, CREAM, front),
                ("thigh", .046, .09, .06, (.22, -.85, -.6), out, .19, .120, DARK, COAT, hind), ("thigh", .046, .08, -.04, (.22, -.75, -.8), out, .19, .120, DARK, COAT, hind),
                ("thigh", .072, .00, .11, (.18, -.95, -.55), out, .19, .120, COAT, PALE, hind), ("thigh", .078, -.01, .02, (.18, -.95, -.65), out, .20, .125, COAT, SILVER, hind),
                ("thigh", .060, -.01, -.07, (.18, -.85, -.8), out, .18, .110, COAT, PALE, hind), ("thigh", .078, -.11, .12, (.06, -1, -.50), out, .17, .105, COAT, PALE, hind),
                ("thigh", .076, -.12, .03, (.06, -1, -.65), out, .18, .110, COAT, PALE, hind), ("thigh", .040, -.10, -.075, (.08, -.8, -.9), rear, .18, .110, COAT, PALE, hind),
                ("shin", .046, -.01, -.02, (.02, -.9, -.8), out, .15, .085, COAT, PALE, hind), ("shin", .018, -.03, -.095, (.05, -.75, -.9), rear, .14, .085, PALE, CREAM, hind),
                ("shin", .010, -.10, -.175, (.03, -.8, -.7), rear, .11, .060, PALE, CREAM, hind), ("hock", .000, -.03, -.034, (0, -1, -.35), rear, .11, .052, PALE, CREAM, hind)):
            tuft(s, P(joint, dx, dy, dz), d, face, length * rng.uniform(.92, 1.08), width, tone, bone, tip=tip, curl=-.12)


def tail(s, rng):
    pts = [Vector(p) for p in ((0, .80, -.57), (0, .775, -.72), (0, .705, -.87), (0, .625, -1.00), (0, .570, -1.14))]
    names = s.rig.dangle("brush", "tail", pts, stiff=.55, drag=.35, limit=(-55, 80), damp=.86)
    bone = chain("tail", *names, soft=.06)
    radii = (.036, .060, .086, .074, .012)
    brush = Trunk([((0, .80, -.52), .040, .040, .040), *((tuple(p), r, r, r * 1.05) for p, r in zip(pts, radii))][::-1], per=3)
    brush.mesh(s, [STRIPE, COAT, PALE], bone, lambda a, t: 0 if t < .20 or abs(a) < 45 else 1 if abs(a) < 120 else 2, sides=10)
    for i, t in enumerate(spread(.92, .16, 8)):
        size, off, low = .12 + .06 * sin(pi * min(1, i / 6)), 22 * (i % 2), t < .30
        coat(s, brush, bone, [(t, both(0 + off), size, .080, STRIPE, tint(STRIPE, 1.3)),
                              (t, both(58 + off, 104 + off * .5), size, .080, STRIPE if low else COAT, STRIPE if low else tint(COAT, 1.25)),
                              (t, both(180 - off), size, .080, STRIPE if low else PALE, STRIPE if low else CREAM)], rng=rng, lift=.42, droop=.05)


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
    s = Sculpt(rig)
    torso(s, rng)
    head(s)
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
    return dict(sculpt=s, height=1.05, stride=2.8, ao=dict(ao_reach=.22, ao_strength=.62), clips={
        "idle": prowl_idle(rig, ready), "walk": gallop(rig), "attack": attack, "attack2": attack2, "hurt": hurt, "dead": dead,
    })
