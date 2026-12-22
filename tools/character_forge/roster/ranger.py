"""Ranger: stitched green hood and long cloak over a laced leather jerkin, white-fletched quiver, and a longbow that really bends."""
from math import cos, pi, radians, sin, tanh

from mathutils import Matrix, Vector

from body import arm, belt, boot, leg, pouch, robe
from kit import Sculpt, smoothstep, tint
from rig import BASE, Clip, Humanoid, chain, hurt, idle, keys, run, skirt, solve
from roster._hooded import (Shell, back_seam, buckle, cloak, cloth, cord, cross_stitch, fist, hood, hood_creases, laced_bracer, place, scarf,
                            shaded_face, shawl, sleeve, strap, toward)

GREEN, DEEP, MOSS, TUNIC = "#30602c", "#1a3a20", "#b5a046", "#3a4a22"
LEATHER, DARK_LEATHER, STRAP = "#7d4a28", "#4a2c1b", "#5b3420"
LINEN, STITCH, BRASS = "#cfb98c", "#e2b45c", "#d6a344"
WOOD, HORN, STRING, FEATHER = "#b06e33", "#ead9ae", "#f2ead2", "#f4efe2"
TROUSERS, STEEL = "#4d4430", "#aab5bd"

# The bow, in fist space: +z is the upper limb, +y is towards the archer.
TIP, HINGE, NOCK = (.150, .680), (.004, .100), .050
ARROW = .74


def in_fist(rig, p):
    """A point of the left fist's own space, as a place in the sculpt."""
    return rig.grip("L") + FIST @ Vector(p)


FIST = Matrix.Rotation(radians(30), 3, "Z")


def limb_bone(rig):
    """The bow stave: stiff at the fist, bending towards the tips."""
    def weights(p):
        z = p[2] - rig.grip("L").z
        return "hand.L", "bow.U" if z > 0 else "bow.D", smoothstep(.05, .24, abs(z))
    return weights


def longbow(s, rig):
    for name, k in (("U", 1), ("D", -1)):
        rig.add("bow." + name, "hand.L", in_fist(rig, (0, HINGE[0], HINGE[1] * k)))
        rig.add("string." + name, "bow." + name, in_fist(rig, (0, TIP[0], TIP[1] * k)))
    bend = limb_bone(rig)
    with s.held("L"):
        for k in (-1, 1):
            stave = [(0, 0, 0), (0, 0, .09), (0, .010, .24), (0, .045, .42), (0, .105, .58), (0, .150, .68), (0, .150, .735), (0, .122, .775)]
            size = [(.017, .022), (.018, .024), (.019, .022), (.017, .019), (.014, .016), (.012, .014), (.010, .012), (.005, .006)]
            s.limb([((x, y, z * k), r) for (x, y, z), r in zip(stave, size)], [WOOD] * 5 + [HORN] * 2, bend, sides=8, front=(0, 1, 0), crease=50)
            for z, y, w in ((.115, .0, .028), (.40, .040, .024), (.63, .128, .019)):
                s.limb([((0, y - .002, (z - .012) * k), (w * .86, w)), ((0, y + .004, (z + .012) * k), (w * .86, w))], BRASS if z < .2 else DARK_LEATHER, bend,
                       sides=8, front=(0, 1, 0))
            name = "string.U" if k > 0 else "string.D"
            s.limb([((0, TIP[0], TIP[1] * k), .0050), ((0, TIP[0], NOCK), .0050)], STRING, name, sides=5, ao=0)
        s.limb([((0, 0, -.095), (.023, .028)), ((0, 0, -.05), (.026, .031)), ((0, 0, .05), (.026, .031)), ((0, 0, .095), (.023, .028))], DARK_LEATHER, "hand.L",
               sides=8, front=(0, 1, 0))


def one_arrow(s, bone, *, start=0.0, length=ARROW, head=True):
    """Along +z with the nock at the origin; three white vanes."""
    s.limb([((0, 0, start), .0085), ((0, 0, length - .07), .0085)], "#c08a4e", bone, sides=5)
    if head:
        s.limb([((0, 0, length - .085), .008), ((0, 0, length - .065), (.022, .010)), ((0, 0, length), .001)], STEEL, bone, sides=4, crease=15)
    s.limb([((0, 0, -.012), .009), ((0, 0, .012), .012)], DARK_LEATHER, bone, sides=5)
    for a in (0, 120, 240):
        with s.at(rot=(0, 0, a)):
            s.solid([(-.003, .006, .020), (.003, .006, .020), (.003, .006, .145), (-.003, .006, .145), (-.002, .036, .012), (.002, .036, .012),
                     (.002, .030, .105), (-.002, .030, .105)],
                    [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], FEATHER, bone, ao=.4)


def leaf_clasp(s):
    """A brass oak leaf pinning the shawl at the throat."""
    half = [(0, .058), (.014, .040), (.030, .040), (.022, .022), (.038, .012), (.026, -.004), (.034, -.020), (.014, -.026), (.006, -.040)]
    outline = half + [(-x, y) for x, y in reversed(half) if x]
    with s.at((0, 1.262, .218), rot=(-24, 0, 14)):
        s.plate(outline, .012, BRASS, "chest", bevel=0, dome=.010, crease=12)
        s.limb([((0, -.060, .004), .004), ((0, .048, .014), .003)], "#8a6424", "chest", sides=4)


def quiver(s, rig):
    """Slung across the back, mouth above his right shoulder. The nearest arrow is the one he shoots."""
    foot, mouth = Vector((.030, .99, -.262)), Vector((-.222, 1.44, -.284))
    along = (mouth - foot).normalized()
    turn = Vector((0, 1, 0)).rotation_difference(along).to_matrix()
    ln = (mouth - foot).length
    with s.at(foot, matrix=turn.to_4x4()):
        s.lathe([(.030, -.012), (.052, .0), (.056, .05), (.055, .052), (.062, ln * .55), (.068, ln - .075), (.076, ln - .070),
                 (.078, ln - .004), (.070, ln), (.060, ln - .02)],
                [DARK_LEATHER, DARK_LEATHER, STRAP, LEATHER, LEATHER, STRAP, DARK_LEATHER, DARK_LEATHER, "#1c120c"], "chest", sides=12, square=2.4, crease=35)
        for y in (.13, .30):
            s.ring((0, y, 0), .062 + .012 * y, .005, STRAP, "chest", height=.030, sides=10, tube=4)
            s.ball((0, y, -.068 - .012 * y), .011, BRASS, "chest", sides=6, rows=4)
        for deg in (95, 180, 265):
            s.ball((sin(radians(deg)) * .078, ln - .037, cos(radians(deg)) * .078), .010, BRASS, "chest", sides=5, rows=4)
        for x, z, lean, up in ((-.034, .012, 5, .225), (.030, .022, -5, .200), (.004, -.036, 1, .250), (.036, -.022, -8, .170)):
            with s.at((x, ln + up, z), rot=(90 + 4 * (z < 0), 0, lean)):
                one_arrow(s, "chest", length=up + .15, head=False)
    # The live arrow: its joint sits at the nock.
    nock = foot + along * (ln + .235) + turn @ Vector((-.012, 0, .040))
    rig.add("arrow", "chest", nock)
    down = Vector((0, 0, 1)).rotation_difference(-along)
    with s.at(nock, matrix=down.to_matrix().to_4x4()):
        one_arrow(s, "arrow")
    rig.arrow_way = -along


def build():
    rig = Humanoid(shoulders=1.0, arm=1.03)
    s = Sculpt(rig)
    h = rig["hips"].y

    # ---- legs, tunic, jerkin
    leg(s, TROUSERS, radius=.070)
    boot(s, LEATHER, cuff=DARK_LEATHER, top=.33, shaft=.060, width=.056)
    with s.side("LR"):
        f, k = rig["foot.L"], rig["shin.L"]
        x, y = f.x + (k.x - f.x) * .3, .19
        s.ring((x, y, f.z + .004), .066, .005, STRAP, "shin.L", height=.026, sides=9, tube=4)
        s.box((x + .066, y, f.z), (.012, .032, .030), BRASS, "shin.L", bevel=.003)
    robe(s, TUNIC, hem=.54, sides=32, waist=(.150, .130), flare=(.212, .185), folds=8, depth=.055, trim=MOSS, trim_height=.030, open_front=.05, cap_color="#161a10")
    body = Shell([(.875, .156, .134, .134), (.955, .142, .126, .122), (1.05, .152, .134, .128), (1.15, .172, .146, .136), (1.225, .176, .140, .136),
                  (1.29, .160, .118, .124), (1.335, .095, .088, .092)])
    body.build(s, LEATHER)
    # Jerkin skirts: overlapping leather panels with a pale stitched edge.
    for i, deg in enumerate((27, 82, 139, -165, -114, -60)):
        def panel(u, v, deg=deg):
            a = radians(deg + (u - .5) * (50 + 5 * v))
            r = 1 + .30 * v + .012 * cos((u - .5) * pi)
            return Vector((sin(a) * .160 * r, h + .035 - (.215 + .020 * sin(pi * u)) * v, cos(a) * .141 * r))
        cloth(s, panel, 4, 4, .014, tint(LEATHER, 1.0 - .10 * (i % 2)), skirt(), inside=(0, .8, 0), lining=DARK_LEATHER, fade=(.82, 1.06))
        hem = [(.10, .1), (.09, .6), (.11, .90), (.35, .91), (.65, .91), (.89, .90), (.91, .6), (.90, .1)]
        cord(s, [panel(u, v) + Vector((sin(radians(deg)), 0, cos(radians(deg)))) * .009 for u, v in hem], (.0045, .003), STITCH, skirt(), sides=4)
    # Front lacing, above the strap.
    cord(s, [body.at(y, 0, .002) for y in (1.03, 1.09, 1.15, 1.22)], (.010, .005), "#20130c", _spine(), sides=6)
    for i in range(3):
        y0 = 1.065 + .050 * i
        for d in (1, -1):
            p, m, q = body.at(y0, -13 * d, .004), body.at(y0 + .022, 0, .013), body.at(y0 + .044, 13 * d, .004)
            s.limb([(p, .0062), (m, .0070), (q, .0062)], STITCH, _spine(), sides=5)
    belt(s, STRAP, y=h + .055, size=(.158, .140), height=.056, buckle=None)
    front = Vector((0, h + .055, .156))
    buckle(s, front, (0, 0, 1), (1, 0, 0), BRASS, "hips", size=(.078, .074), bar=.012)
    pts, out = strap(s, body, [(1.31, -66), (1.21, -52), (1.11, -34), (1.01, 0), (.945, 40), (.905, 85), (.91, 130)], STRAP, width=.030, thick=.010, edge=STITCH)
    buckle(s, pts[4], out[4], pts[5] - pts[3], BRASS, _spine(), size=(.070, .072), bar=.011)
    pouch(s, LEATHER, (-.172, h + .002, .066), size=(.100, .105, .062), rot=(4, -64, 0), flap=DARK_LEATHER, button=BRASS)

    # ---- arms
    arm(s, LINEN, radius=.054, start=.0, end=1.45, shape=lambda a, t: 1 + .05 * cos(6 * a))
    sleeve(s, GREEN, start=.16, end=.90, radius=.062, flare=.088, trim=MOSS, folds=6, depth=.04)
    laced_bracer(s, LEATHER, lace=STITCH, trim=DARK_LEATHER, start=.30, end=.99, radius=.054)
    fist(s, DARK_LEATHER, size=1.12)

    # ---- hood, scarf, shawl, cloak
    shaded_face(s, "#4a2f20", "#3c2719")
    rows = [(.328, .214, -.020, .142, .132, -.052), (.366, .136, -.045, .105, .165, -.034), (.382, .030, -.055, .020, .181, -.010),
            (.366, -.080, -.055, -.070, .180, 0), (.318, -.180, -.045, -.140, .156, 0), (.246, -.250, -.025, -.185, .112, 0), (.180, -.296, .02, -.220, .054, 0),
            (.136, -.318, .08, -.250, .006, 0)]
    top = hood(s, rows, GREEN, trim=MOSS, lining="#17251a", rim=.012, band=.0, peak=.012)
    with s.at(rig["head"]):
        hood_creases(s, top, tint(GREEN, .96))
        back_seam(s, [(0, .165, -.308), (0, .120, -.302), (0, .070, -.262), (0, .010, -.212), (0, -.040, -.172)], GREEN)
        cord(s, [Vector(top(.5, v)) + Vector((0, .004, 0)) for v in (.02, .15, .3, .45, .6, .72)], (.006, .004), DEEP, "head", front=(0, 1, 0))
        cross_stitch(s, top, [(.5, .07 + .12 * i, .032, .030, (0, 1, z)) for i, z in enumerate((.5, .25, 0, -.25, -.6, -1))],
                     STITCH, "head", thick=.0060)
    leaf_clasp(s)
    scarf(s, [tint(GREEN, .80), tint(GREEN, .68)], [(.172, .164, .166, 1.312, 1.368, .046, .034, .8), (.138, .146, .155, 1.362, 1.402, .038, .032, 3.4)], steps=16)

    def shawl_hem(a):
        side = abs(sin(a)) ** 1.5
        return 1.222 - .125 * side - (.05 if cos(a) < 0 else 0) * (1 - side) - .025 * max(0, -sin(a)) + .010 * cos(7 * a)

    def shawl_reach(a):
        return .166 + .196 * abs(sin(a)) ** 1.6 + (.014 if cos(a) < 0 else 0)
    shawl(s, GREEN, top=lambda a: 1.366 - .050 * (.5 + .5 * cos(a)) ** 1.6, neck=(.150, .140), hem=shawl_hem, radius=shawl_reach, trim=MOSS,
          folds=8, depth=.050, lining=DEEP, band=.88, bulge=.60)
    cloak(s, tint(GREEN, .92), top=1.285, hem=.17, pin=1.02, width=(.175, .335), back=(.164, .280), lining=DEEP, trim=MOSS,
          tone=tint(GREEN, .80), wrap=.13, limit=(-10, 62))
    quiver(s, rig)
    longbow(s, rig)

    # ---- motion
    ready = dict(hips=(.012, -.03, 0), hips_r=(0, -16, 0), chest=(1, 2, 0), head=(-2, 14, 0),
                 arm_L=(.40, -.72, .34), elbow_L=(.8, -.2, -.6), aim_L=(.16, .90, .42), edge_L=(.45, -.35, .82),
                 arm_R=(.30, -.76, .22), elbow_R=(.8, -.1, -.8), aim_R=(.1, .5, .9),
                 foot_L=(.04, 0, .10), foot_R=(.05, 0, -.07), splay_R=30, splay_L=6)
    rig.stance = ready
    trot = dict(hips_r=(0, 0, 0), chest=(0, 0, 0), head=(0, 0, 0), foot_L=(.015, 0, 0), foot_R=(.015, 0, 0), aim_L=(.12, .10, .98), edge_L=(.30, -.95, .10))
    return dict(sculpt=s, height=1.80, stride=2.9, clips={
        "idle": idle(rig, sway=1.2, look=0, seconds=3.4, extra=watch),
        "walk": run(rig, trot, stride=2.9, bob=.062, lean=10, lift=.31, swing_L=.35, swing_R=1.1, carry_L=(.42, -.78, .06), carry_R=(.26, -.50, .18)),
        "attack": shoot(rig, ready), "hurt": hurt(rig, power=1.25), "dead": collapse(rig, ready),
    })


def watch(t):
    """Quick bird-like glances with long holds, the shoulders following a little late."""
    glance = lambda t: tanh(3.2 * sin(2 * pi * t)) + .25 * sin(4 * pi * t)              # noqa: E731
    return dict(head=(-2 + 2 * cos(4 * pi * t), 14 + 24 * glance(t), 3 * glance(t)), chest=(1 - 1.6 * sin(2 * pi * t), 2 + 5 * glance(t - .05), 0))


def _spine():
    return chain("hips", "spine", "chest", soft=.06)


# ------------------------------------------------------------------------------ shooting
def bend_bow(p, nock, amount=1.0):
    """Bend both limbs until the string, whose length never changes, just reaches ``nock`` (world)."""
    rig = p.rig
    q = p.world_rot("hand.L")
    to_fist = FIST.inverted()
    target = to_fist @ (q.inverted() @ (Vector(nock) - p.world_pos("hand.L", rig.grip("L") - rig["hand.L"])))
    rest = Vector((0, TIP[0], NOCK))
    target = rest.lerp(target, amount)
    for name, k in (("U", 1), ("D", -1)):
        hinge, tip = Vector((0, HINGE[0], HINGE[1] * k)), Vector((0, TIP[0], TIP[1] * k))
        length = (rest - tip).length
        lo, hi = 0.0, radians(58)
        for _ in range(24):
            mid = (lo + hi) / 2
            at = hinge + Matrix.Rotation(-mid * k, 3, "X") @ (tip - hinge)
            lo, hi = (mid, hi) if (target - at).length > length else (lo, mid)
        turn = Matrix.Rotation(-lo * k, 3, "X")
        at = hinge + turn @ (tip - hinge)
        bow = (FIST @ turn @ to_fist).to_quaternion()
        line = (FIST @ (rest - tip)).rotation_difference(FIST @ (target - at))
        p.local["bow." + name] = bow
        p.local["string." + name] = bow.inverted() @ line


def shoot(rig, ready, seconds=22 / 24, impact=12 / 22):
    """Reach over the shoulder, nock, draw to the cheek, loose. The arrow is home in the quiver again the instant it flies."""
    side_on = dict(hips=(0, -.045, -.02), hips_r=(0, -38, 0), spine=(0, -18, 0), chest=(0, -26, 0), neck=(0, 34, 0), head=(0, 44, 0),
                   foot_L=(.02, 0, .20), foot_R=(.07, 0, -.17), splay_L=4, splay_R=62)
    side_on["skirt.B"], side_on["skirt.L"] = (-16, 0, 0), (0, 0, -18)       # coat tails stay under the cloak while he twists
    aim_L = dict(aim_L=(.02, 1, .02), edge_L=(1, 0, .02), elbow_L=(.2, -.9, -.5))
    reach = dict(side_on, hips_r=(0, -22, 0), spine=(-2, -8, 0), chest=(-4, -10, 0), neck=(0, 14, 0), head=(4, 22, 0),
                 arm_R=(.28, .66, -.42), elbow_R=(1, .7, .3), aim_R=(.2, .3, 1), edge_R=(.1, .9, -.4),
                 arm_L=(.66, -.34, .52), **aim_L)
    nocked = dict(side_on, arm_R=(-.30, .06, .70), elbow_R=(1, .1, .2), aim_R=(0, 1, 0), edge_R=(-1, 0, .1), arm_L=(.88, .06, .30), touch=1.0, **aim_L)
    drawn = dict(side_on, hips=(-.02, -.055, -.05), chest=(-3, -30, 0), arm_L=(.95, .10, .30), arm_R=(.10, .17, .35), elbow_R=(1, .22, -.5),
                 aim_R=(0, 1, 0), edge_R=(-1, 0, .05), touch=0.0, **aim_L)
    loose = dict(drawn, chest=(-5, -34, 0), hips=(-.02, -.05, -.07), arm_R=(.52, .20, -.10), edge_R=(-.7, .2, .6), arm_L=(.97, .06, .22), aim_L=(.30, .95, .05))
    base = keys(seconds, [(0, {}, "stop"), (.17, reach, "stop"), (.31, nocked), (.47, drawn, "stop"), (impact, dict(drawn, arm_R=(.12, .17, .34)), "stop"),
                          (impact + .07, loose, "stop"), (.76, dict(loose, arm_R=(.50, -.05, -.05))), (1, {}, "stop")],
                base={**ready, "touch": 0.0})

    def pose(t):
        q = base.pose(t)
        p = solve(rig, q)
        rest_nock = lambda p: p.world_pos("hand.L", in_fist(rig, (0, TIP[0], NOCK)) - rig["hand.L"])      # noqa: E731
        fist = lambda p: p.world_pos("hand.R", rig.grip("R") - rig["hand.R"])                             # noqa: E731
        if q["touch"] > .01:                # bring the fingers exactly to the string
            wrist = p.world_pos("hand.R") + (rest_nock(p) - fist(p))
            v = p.world_rot("chest").inverted() @ (wrist - p.world_pos("arm.R")) / rig.arm_len
            q["arm_R"] = tuple(a + (b - a) * q["touch"] for a, b in zip(q["arm_R"], (-v.x, v.y, v.z)))
            p = solve(rig, q)
        if .16 <= t <= impact + 1e-6:
            hold = fist(p)
            home = p.world_rot("chest") @ rig.arrow_way
            rest = p.world_pos("hand.L", in_fist(rig, (-.030, -.010, NOCK)) - rig["hand.L"])
            way = home.normalized().lerp(Vector((0, .3, 1)), smoothstep(.16, .25, t)).lerp((rest - hold).normalized(), smoothstep(.22, .30, t)).normalized()
            place(p, "arrow", hold, rig.arrow_way.rotation_difference(way))
            if t >= .30:
                bend_bow(p, hold)
        elif impact < t < impact + .12:    # the string shivers after the shot
            u = (t - impact) / .12
            shiver = p.world_rot("hand.L") @ (FIST @ Vector((0, 1, 0)))
            bend_bow(p, rest_nock(p) + shiver * .035 * (1 - u) * abs(cos(u * 9)))
        return p
    return Clip(seconds, pose, False, impact)


def collapse(rig, ready, seconds=1.05):
    """Spins half round, drops to the knees and pitches forward under the cloak, bow flung ahead."""
    leg_len = rig.leg_len
    hit = dict(hips=(-.02, -.06, -.06), chest=(-14, 14, 6), spine=(-8, 8, 0), head=(-12, 10, 0), arm_L=(.75, -.10, .30), arm_R=(.60, .10, .10))
    knees = dict(root=(0, -.02, .03), root_r=(10, 0, 0), hips=(0, -leg_len * .47, .02), hips_r=(10, 0, 0), spine=(14, 0, 0), chest=(10, 0, 0), head=(16, 0, 0),
                 arm_L=(.72, -.45, .35), arm_R=(.35, -.55, .45), foot_L=(.04, 0, -.18), foot_R=(.04, 0, -.26), toe_L=50, toe_R=55)
    lie = dict(ready, root=(0, .200, -leg_len * .62), root_r=(88, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-1, 0, 0), chest=(-2, 0, 0),
               neck=(-4, 20, 0), head=(-6, 40, 0), elbow_L=(1, -.3, -.2), elbow_R=(1, .4, -.1), free=1.0,
               foot_L=(.08, .02, .07), foot_R=(.10, .12, .06), toe_L=68, toe_R=62, splay_L=24, splay_R=30)
    lie["skirt.F"], lie["skirt.B"] = (20, 0, 0), (-14, 0, 0)
    lie = toward(rig, lie, arm_L=(.72, -.27, .60), aim_L=(-.45, .02, 1), edge_L=(1, 0, .45), arm_R=(.70, -.27, -.45), aim_R=(.8, 0, .5), edge_R=(.6, -.2, -.8))
    return keys(seconds, [(0, {}), (.18, hit), (.42, knees), (.70, lie, "hit"), (.79, {**lie, "root": (0, .22, -leg_len * .62), "root_r": (85, 0, 0)}),
                          (.90, lie, "stop"), (1, lie, "stop")], base={**BASE, **ready})
