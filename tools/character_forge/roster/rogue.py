"""Rogue: crimson-trimmed plum hood and mask, fitted dark leathers, crossed belts, swinging sash tails and two hooked daggers."""
from math import cos, pi, radians, sin

from mathutils import Vector

from body import LEG, along, arm, boot, leg, pouch
from kit import Sculpt, smoothstep, spline, tint, turn
from rig import BASE, Clip, Humanoid, chain, hurt, idle, keys, run, skirt, solve
from roster._hooded import (Shell, back_seam, buckle, cloak, cloth, cord, fist, hood, hood_creases, laced_bracer, on_ring, place, scarf,
                            shaded_face, shawl, shoulder_bone, strap, toward)

PLUM, DEEP = "#4f3768", "#2e2040"
CRIMSON, WINE = "#b3203a", "#6a1424"
LEATHER, DARK, EDGE = "#41334c", "#241c2c", "#6b5679"
BELT, BRONZE, TROUSERS = "#7a4826", "#c98d3f", "#2b2634"
STEEL, BRIGHT = "#8f9bab", "#e3eaf2"


def dagger(s, bone):
    """A forward-curved fighting knife with a hook on its spine. Edge towards the knuckles (-y)."""
    rows = [(.080, .020, -.018), (.130, .021, -.027), (.165, .023, -.032), (.185, .046, -.036), (.200, .019, -.038), (.290, .013, -.046), (.370, .000, -.043),
            (.440, -.020, -.036), (.490, -.040, -.041)]
    v, f, tone = [], [], []
    for i, (z, spine, edge) in enumerate(rows):
        ridge = spine + (edge - spine) * .45
        t = .0125 * (1 - (i / (len(rows) - .6)) ** 3)
        v += [(0, spine, z), (t, ridge, z), (0, edge, z), (-t, ridge, z)]
    for i in range(len(rows) - 1):
        for k in range(4):
            f.append((i * 4 + k, i * 4 + (k + 1) % 4, i * 4 + 4 + (k + 1) % 4, i * 4 + 4 + k))
            tone.append(int(k in (1, 2)))
    f += [(0, 1, 2, 3), tuple(range(len(v) - 4, len(v)))]
    s.solid(v, f, [STEEL, BRIGHT], bone, face_colors=tone + [0, 0], crease=12, edge=.3, ao=.5)
    s.limb([((0, .060, .094), .006), ((0, .036, .076), .012), ((0, 0, .070), .016), ((0, -.038, .076), .012), ((0, -.066, .104), .006)], BRONZE, bone,
           sides=6, front=(0, 0, 1))
    s.limb([((0, 0, -.070), .017), ((0, 0, .070), .015)], CRIMSON, bone, sides=7, front=(0, 1, 0))
    s.ball((0, 0, -.082), (.022, .022, .018), BRONZE, bone, sides=7, rows=4)


def sash(s, rig):
    """A crimson waist wrap knotted on his left hip, with two tails that stream behind him."""
    h = rig["hips"].y
    s.ring((0, h + .112, .002), (.137, .116), .013, CRIMSON, "spine", height=.062, sides=18, tube=5, rot=(0, 0, 4))
    s.ring((0, h + .098, .002), (.143, .122), .011, tint(CRIMSON, .74), "spine", height=.030, sides=18, tube=4, rot=(0, 0, -5))
    knot = Vector((.150, h + .088, .058))
    s.ball(knot, (.030, .036, .036), CRIMSON, "hips", sides=8, rows=5, rot=(0, 30, 0))
    for i, (root, tip, wide) in enumerate((((.160, h + .070, .080), (.255, .30, .125), .098), ((.168, h + .070, .020), (.250, .40, -.045), .084))):
        a, b = Vector(root), Vector(tip)
        names = rig.dangle(f"sash{i}", "hips", [a.lerp(b, k / 3) for k in range(4)], stiff=.16, drag=1.35, limit=(-46, 66), damp=.86)
        out = Vector((.90, .20, .44 - .5 * i)).normalized()
        across = out.cross(b - a).normalized()

        def tail(u, v, a=a, b=b, out=out, across=across, wide=wide):
            w = wide * (.34 + .66 * smoothstep(0, .55, v))
            cut = .085 * abs(((u * 2) % 1) * 2 - 1) * (v > .99)             # swallow-tailed end
            return a.lerp(b, v) - (b - a).normalized() * cut + across * (u - .5) * w + out * .014 * sin(u * 2 * pi + 5 * v)
        cloth(s, tail, 4, 8, .011, [CRIMSON, WINE], chain("hips", *names, soft=.05), inside=(0, .6, 0), lining=tint(CRIMSON, .70), crease=45, fade=(.95, 1.02),
              pick=lambda u, v: int(.80 < v < .87))


def build():
    rig = Humanoid(shoulders=.96, arm=1.02, hips=.98)
    s = Sculpt(rig)
    r, h = rig, rig["hips"].y
    spine = chain("hips", "spine", "chest", soft=.06)

    # ---- legs
    leg(s, TROUSERS, radius=.066)
    boot(s, "#43302f", sole="#17110f", top=.31, shaft=.056, width=.052, length=.25, toe=.92)
    with s.side("LR"):
        knee, foot = r["shin.L"], r["foot.L"]
        s.ball((knee.x, knee.y + .005, knee.z + .030), (.050, .062, .044), LEATHER, "shin.L", sides=8, rows=5)
        for y, grow in ((.315, .010), (.215, .0)):
            k = (y - foot.y) / (knee.y - foot.y)
            s.ring((foot.x + (knee.x - foot.x) * k, y, foot.z + (knee.z - foot.z) * k), .062 + grow, .006, CRIMSON if grow else BELT, "shin.L", height=.030 + grow,
                   sides=10, tube=4, rot=(0, 0, 4))
    # Three throwing knives strapped to the right thigh.
    with s.side("R"):
        mid = along(r, LEG, .50)
        s.ring((mid.x, mid.y, mid.z), .072, .006, BELT, "thigh.L", height=.034, sides=12, tube=4)
        for i, deg in enumerate((58, 92, 126)):
            a = radians(deg)
            with s.at((mid.x + sin(a) * .080, mid.y - .02, mid.z + cos(a) * .080), rot=(0, deg, 0)):
                s.plate([(-.013, .035), (.013, .035), (.013, -.045), (0, -.080), (-.013, -.045)], .010, STEEL, "thigh.L", bevel=0)
                s.box((0, .058, 0), (.012, .050, .014), DARK, "thigh.L", bevel=0)
                s.box((0, .088, 0), (.020, .014, .018), BRONZE, "thigh.L", bevel=0)

    # ---- fitted leathers
    body = Shell([(.86, .146, .124, .128), (.93, .134, .114, .114), (1.02, .136, .116, .114), (1.12, .158, .132, .126), (1.21, .166, .132, .130),
                  (1.29, .150, .112, .120), (1.335, .090, .084, .090)])
    body.build(s, LEATHER)
    # Overlapping front panel with a pale piped edge and quilted seams.
    for rows, tone in (([(1.27, 34), (1.20, 26), (1.10, 20), (.985, 14)], EDGE), ([(1.27, 48), (1.20, 44), (1.10, 40), (.985, 38)], DARK),
                       ([(1.27, -46), (1.20, -34), (1.10, -30), (1.00, -34)], DARK)):
        cord(s, [body.at(y, d, .002) for y, d in spline(rows, 2)], (.0065, .006), tone, spine, sides=5)
    for i in range(4):
        y = 1.02 + .058 * i
        s.ball(body.at(y, 21 + 2 * i, .010), .0095, BRONZE, spine, sides=6, rows=4)
    # Split coat: pointed leather tails, longest behind.
    for i, (deg, wide, low) in enumerate(((-34, 44, .55), (30, 40, .58), (-84, 50, .50), (82, 46, .52), (-142, 56, .44), (142, 56, .44))):
        def panel(u, v, deg=deg, wide=wide, low=low):
            a = radians(deg + (u - .5) * wide * (1 + .12 * v))
            g = 1 + .34 * v + .03 * sin(pi * u)
            y = h + .055 + (low - h - .055) * v * (1 - .20 * abs(2 * u - 1) ** 1.4)
            return Vector((sin(a) * .147 * g, y, cos(a) * .129 * g))
        cloth(s, panel, 4, 4, .013, [tint(LEATHER, 1.12 if i % 2 else .94)], skirt(), inside=(0, .8, 0), lining=WINE, fade=(.80, 1.08))
        away = Vector((sin(radians(deg)), 0, cos(radians(deg)))) * .008
        rim = (.07, .1), (.07, .6), (.08, .95), (.28, .965), (.5, .97), (.72, .965), (.92, .95), (.93, .6), (.93, .1)
        cord(s, [panel(u, v) + away for u, v in rim], (.0050, .0035), EDGE, skirt(), sides=4)
    sash(s, r)
    # Crossed belts riding on the coat (so they sway with it), a buckle on each, and small pouches.
    slung = skirt()
    for roll, y, size, deg in ((11, h + .036, (.171, .150), 52), (-12, h + .034, (.181, .160), -16)):
        s.ring((0, y, .002), size, .010, BELT, slung, height=.042, sides=20, tube=4, rot=(0, 0, roll))
        buckle(s, *on_ring((0, y, .002), size, deg, roll, .008), BRONZE, slung, size=(.058, .066), bar=.011)
    for x, dy, z, deg, size, tone in ((-.186, -.006, .064, -66, (.066, .078, .048), BELT), (-.192, .002, -.026, -98, (.060, .070, .046), "#5c3720"),
                                      (.158, -.030, -.096, 128, (.066, .076, .048), BELT)):
        pouch(s, tone, (x, h + dy, z), size=size, rot=(4, deg, 0), button=BRONZE, bone=slung)
    pts, out = strap(s, body, [(1.31, 60), (1.21, 46), (1.11, 22), (1.03, -8), (.98, -40), (.955, -80)], BELT, width=.024, thick=.009)
    buckle(s, pts[4], out[4], pts[5] - pts[3], BRONZE, spine, size=(.052, .056), bar=.009)

    # ---- arms
    arm(s, DEEP, radius=.050, wrist=.038, start=.16, shape=lambda a, t: 1 + .03 * cos(5 * a + 8 * t))
    laced_bracer(s, "#4a3329", lace=None, trim=DARK, start=.26, end=.99, radius=.052, studs=BRONZE)
    fist(s, "#2a2029", size=1.10)
    for side in "LR":
        rig.add("dagger." + side, "hand." + side, rig.grip(side))
    with s.held("LR"):
        dagger(s, "dagger.L")

    # ---- hood, mask, wrap, half cape
    shaded_face(s, "#3d2820", "#4a3a58", eyes="#ff9a3c", slant=.008)
    rows = [(.318, .236, -.020, .138, .126, -.060), (.362, .140, -.045, .100, .158, -.036), (.374, .030, -.055, .020, .170, -.010),
            (.352, -.080, -.055, -.070, .168, 0), (.296, -.170, -.045, -.140, .144, 0), (.214, -.226, -.025, -.180, .100, 0), (.140, -.250, .01, -.205, .046, 0),
            (.100, -.256, .05, -.225, .006, 0)]
    top = hood(s, rows, PLUM, trim=CRIMSON, lining="#140d18", rim=.011, band=.13, peak=.036)
    with s.at(r["head"]):
        back_seam(s, [(0, .125, -.248), (0, .080, -.240), (0, .030, -.212), (0, -.035, -.170)], PLUM)
        hood_creases(s, top, tint(PLUM, .95))
    scarf(s, [tint(PLUM, .80), tint(PLUM, .64)], [(.162, .156, .158, 1.306, 1.364, .044, .033, .8), (.130, .140, .148, 1.356, 1.398, .038, .031, 3.4)], steps=16)

    def hem(a):                                 # longer over his right shoulder, torn all round
        side = abs(sin(a)) ** 1.5
        return 1.225 - .115 * side - .040 * (cos(a) < 0) - .045 * max(0, -sin(a)) - .022 * (round(a * 16 / pi) % 2)

    def reach(a):
        return .156 + .178 * abs(sin(a)) ** 1.6 + (.014 if cos(a) < 0 else 0)
    over = shoulder_bone(.09, .22, .94)
    drape = shawl(s, PLUM, top=lambda a: 1.360 - .050 * (.5 + .5 * cos(a)) ** 1.6, neck=(.140, .132), hem=hem, radius=reach, trim=CRIMSON,
                  folds=8, depth=.050, lining=WINE, band=.86, bulge=.60, bone=over)
    # The lining turned out in a crimson swathe, from the clasp over his left shoulder.
    way = [(.02, .74), (.09, .52), (.17, .40), (.26, .34), (.36, .38), (.46, .66), (.52, .93)]
    pts = [Vector(drape(u, v)) for u, v in spline(way, 2)]
    n = len(pts) - 1
    s.limb([(p + Vector((p.x * .8, .5, p.z)).normalized() * .010, (.016 + .042 * sin(pi * (.08 + .84 * i / n)) ** .8, .016)) for i, p in enumerate(pts)],
           CRIMSON, over, sides=8, front=lambda i: (pts[i].x * .8, .8 * (1 - i / n) + .1, pts[i].z),
           shape=lambda a, t: 1 + .16 * cos(4 * a), crease=40)
    s.lathe([(.001, -.012), (.040, -.010), (.046, .000), (.040, .010), (.030, .008), (.026, .013), (.001, .018)], [BRONZE] * 4 + ["#7a4f22", BRONZE], "chest",
            center=(.012, 1.262, .200), rot=(66, 0, 0), sides=14, crease=30)

    def torn(u):
        return .11 * (1 - u) + .075 * abs(((u * 5) % 1) * 2 - 1) + .03 * sin(u * 23)
    cloak(s, PLUM, top=1.275, hem=.50, pin=1.12, width=(.165, .285), back=(.150, .215), lining=WINE, tone=tint(PLUM, .76), folds=5,
          depth=.030, wrap=.11, joints=2, stiff=.34, drag=1.15, ragged=torn, limit=(6, 58), nv=8)

    # ---- motion
    ready = dict(hips=(0, -.095, 0), hips_r=(6, -24, 0), spine=(9, 2, 0), chest=(5, 4, 0), head=(-15, 20, 0),
                 arm_L=(.34, -.34, .62), elbow_L=(1, -.4, -.3), aim_L=(-.62, .42, .66), edge_L=(.1, -.5, .9),
                 arm_R=(.62, -.58, .02), elbow_R=(1, .1, -.6), aim_R=(.05, .22, 1), edge_R=(.1, -1, .1),
                 foot_L=(.07, 0, .17), foot_R=(.10, 0, -.15), splay_L=6, splay_R=42)
    rig.stance = ready
    return dict(sculpt=s, height=1.80, stride=2.9, clips={
        "idle": idle(rig, seconds=2.8, breath=1.3, sway=2.2, look=12, extra=lambda t: twirl(t, ready)),
        "walk": prowl(rig), "attack": lunge(rig, ready), "attack2": whirl(rig, ready), "hurt": hurt(rig, power=1.2), "dead": crumple(rig, ready),
    })


# ------------------------------------------------------------------------------ motion
def twirl(t, ready):
    """Once a loop the right-hand knife spins around his fingers."""
    k = smoothstep(.52, .70, t)
    lift = sin(pi * smoothstep(.44, .78, t))
    a = ready["arm_R"]
    return {"dagger.R": (360 * k if k < 1 else 0, 0, 0), "arm_R": (a[0] - .10 * lift, a[1] + .16 * lift, a[2] + .22 * lift)}


def prowl(rig):
    """Bent double, head up, both blades swept back."""
    low = dict(hips=(0, -.115, .02), hips_r=(8, 0, 0), spine=(8, 0, 0), chest=(10, 0, 0), neck=(-8, 0, 0), head=(-24, 0, 0), foot_L=(.02, 0, 0), foot_R=(.02, 0, 0),
               aim_L=(.30, -.70, -.64), aim_R=(.30, -.70, -.64), edge_L=(.6, -.5, .6), edge_R=(.6, -.5, .6))
    return run(rig, low, stride=2.9, lean=24, bob=.024, arms=.15, lift=.27, twist=13, carry_L=(.46, -.68, -.28), carry_R=(.46, -.68, -.28))


def lunge(rig, ready):
    """Coil on the back foot, then the whole body goes out behind the point."""
    coil = dict(ready, hips=(.02, -.175, -.12), hips_r=(6, -44, 0), spine=(12, -10, 0), chest=(6, -16, 0), head=(-16, 62, 0), elbow_R=(.7, .5, -1),
                foot_L=(.06, 0, .20), foot_R=(.10, 0, -.24), splay_R=55)
    coil = toward(rig, coil, arm_R=(.30, -.42, -.42), aim_R=(-.05, .06, 1), edge_R=(.2, -1, 0), arm_L=(-.05, -.22, .84), aim_L=(-.9, .35, .30))
    stab = dict(ready, hips=(0, -.200, .30), hips_r=(16, 24, 0), spine=(8, 12, 0), chest=(2, 20, 0), head=(-14, -46, 0), elbow_R=(.8, -.6, 0), elbow_L=(.6, .4, -1),
                foot_L=(.06, 0, -.30), foot_R=(.02, 0, .52), toe_L=34, splay_L=20, splay_R=8)
    stab = toward(rig, stab, arm_R=(-.20, -.04, .98), aim_R=(-.04, .04, 1), edge_R=(.4, -1, 0), arm_L=(.55, .02, -.78), aim_L=(.45, .30, -.9), edge_L=(.3, -1, 0))
    step = dict(coil, hips=(.01, -.16, .08), hips_r=(12, -8, 0), chest=(8, 2, 0), head=(-20, 10, 0), foot_R=(.05, .10, .10),
                foot_L=(.06, 0, 0), arm_R=(.34, -.26, .24), toe_L=12)
    rip = toward(rig, dict(stab, hips=(0, -.19, .26)), arm_R=(.35, -.18, .85), aim_R=(.85, .10, .6), edge_R=(.8, -.3, -.8))
    back = dict(foot_R=(.10, .06, .10), hips=(0, -.12, .08))
    return keys(16 / 24, [(0, {}), (.26, coil, "stop"), (.40, step), (.50, stab, "hit"), (.64, rip, "stop"), (.82, back), (1, {}, "stop")], base=ready, impact=.5)


def whirl(rig, ready):
    """A spinning leap: the left blade opens the guard, the right one follows it round."""
    seconds, impact = 19 / 24, 10 / 19
    out = dict(hips_r=(6, 0, 0), spine=(4, 0, 0), chest=(2, 0, 0), foot_L=(.08, 0, .10), foot_R=(.08, 0, -.12), splay_L=16, splay_R=24)
    wound = dict(hips=(0, -.20, -.02), hips_r=(12, 26, 0), spine=(12, 14, 0), chest=(8, 22, 0), head=(-20, -46, 0),
                 arm_L=(.40, -.30, -.40), aim_L=(.2, .1, -1), arm_R=(-.34, -.20, .60), aim_R=(-.9, .2, .3), root=(0, 0, 0), root_r=(0, 0, 0))
    wide = dict(out, head=(-4, -14, 0), arm_L=(.95, .04, .22), elbow_L=(.2, -.6, -1), aim_L=(.62, .05, .85), edge_L=(-.4, -.1, 1),
                arm_R=(.95, -.10, -.08), elbow_R=(.2, -.6, -1), aim_R=(.75, .05, -.62), edge_R=(-.5, -.1, -1))
    land = dict(out, hips=(0, -.19, .04), hips_r=(14, -10, 0), chest=(10, -16, 0), head=(-20, 22, 0), root=(0, 0, 0), root_r=(0, -360, 0),
                arm_L=(.70, -.30, -.40), aim_L=(.6, .2, -.8), arm_R=(.92, -.16, .16), aim_R=(.9, .1, .1), foot_L=(.08, 0, .22), foot_R=(.10, 0, -.18))
    return keys(seconds, [(0, {}), (.22, wound, "stop"), (.34, dict(wide, root=(0, .10, .05), root_r=(0, -72, 0), hips=(0, -.06, 0), free=.55)),
                          (.44, dict(wide, root=(0, .15, .08), root_r=(0, -165, 0), hips=(0, -.03, 0), free=.75)),
                          (impact, dict(wide, root=(0, .06, .06), root_r=(0, -252, 0), hips=(0, -.10, 0), free=.3)),
                          (.66, land, "stop"), (.76, dict(land, hips=(0, -.17, .03)), "stop"), (1, dict(root_r=(0, -360, 0)), "stop")], base=ready, impact=impact)


def crumple(rig, ready, seconds=1.1):
    """Reels, folds up around the wound and pitches onto his front, one knee drawn up; one knife skitters away."""
    reel = dict(hips=(.03, -.08, -.08), hips_r=(-6, -10, 6), spine=(-14, -8, 4), chest=(-14, -12, 6), head=(-10, -10, 8),
                arm_L=(.80, .20, .30), arm_R=(.72, .05, .28), foot_R=(.10, 0, -.24))
    fold = dict(root=(0, 0, 0), root_r=(10, 0, -4), hips=(.02, -.38, 0), hips_r=(20, -10, 0), spine=(24, 0, 0), chest=(20, 0, 0), head=(14, 0, 4),
                arm_L=(-.10, -.55, .46), aim_L=(-.7, -.3, .5), arm_R=(.42, -.62, .30), foot_L=(.06, 0, .06), foot_R=(.10, 0, -.24), toe_R=46)
    side = dict(ready, root=(0, .205, -.44), root_r=(88, 0, 0), hips=(0, 0, 0), hips_r=(0, 20, 0), spine=(-2, 4, 0), chest=(-3, 4, 0),
                neck=(-4, 12, 6), head=(-6, 26, 10), elbow_L=(.2, -1, -.3), elbow_R=(1, -.2, -.2), free=1.0,
                foot_L=(.16, .30, .10), foot_R=(.02, .02, .08), toe_L=60, toe_R=70, splay_L=50, splay_R=14)
    side["skirt.F"], side["skirt.R"], side["skirt.B"] = (44, 0, 0), (0, 0, 8), (-20, 0, 0)       # coat front on the ground, tails under the cape
    side = toward(rig, side, arm_L=(.74, -.42, .46), aim_L=(-.20, .02, 1), edge_L=(1, 0, .2), arm_R=(.50, -.12, .80), aim_R=(-.9, 0, .5), edge_R=(.5, -.1, .9))
    base = keys(seconds, [(0, {}), (.16, reel, "stop"), (.42, fold), (.70, side, "hit"), (.79, {**side, "root": (0, .225, -.44), "root_r": (85, 0, 0)}),
                          (.90, side, "stop"), (1, side, "stop")], base={**BASE, **ready})
    landing = Vector((-.62, .030, .98))

    def pose(t):
        body = dict(base.pose(t))
        x, y, z = body.get("root", (0, 0, 0))
        body["root"] = (x, y + .065 * sin(pi * smoothstep(.24, .64, t)), z)      # the front foot would dig in as he tips over it
        p = solve(rig, body)
        if t > .30:                             # the dropped knife: slips, tumbles, lies flat
            k = smoothstep(.30, .66, t)
            grip = p.world_pos("dagger.R")
            spot = grip.lerp(landing, k) + Vector((0, .20 * sin(pi * k), 0))
            flat = turn(0, -150, 0).to_quaternion() @ turn(0, 0, 90 + 30).to_quaternion()
            spin = turn(0, 540 * (1 - k), 0).to_quaternion()
            place(p, "dagger.R", spot, p.world_rot("hand.R").slerp(spin @ flat, smoothstep(.0, .35, k)))
        return p
    return Clip(seconds, pose, False)
