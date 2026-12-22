"""Guard: the town watch. Kettle hat with a small red plume, mail under a quartered blue and gold tabard, ash spear, round shield, lantern."""
from math import cos, pi, sin

from mathutils import Vector

from roster._townsfolk import bead, disc, fist, hold, lids, moustache, ostrich, painted, pulse
from body import LEG, along, belt, boot, bracer, head, head_space, leg, neck
from kit import Sculpt, mix, smoothstep, tint
from rig import Clip, Humanoid, chain, hurt, idle, keys, run, skirt

BLUE, GOLD = "#24519f", "#d9a22f"
STEEL, IRON, MAIL, MAIL_DARK = "#a3adb6", "#6d7780", "#78818a", "#626b74"
SKIN, HAIR, RED = "#d29a72", "#33261d", "#b8282b"
LEATHER, DARK_LEATHER, WOOD, BRASS = "#7a4a2a", "#3f2a1d", "#8d5f35", "#c2923a"
SHADE = "#2a211b"
ARM = ("arm.L", "forearm.L", "hand.L")


def quarter(top_left):
    """Colour picker for one row of the quartered cloth: 0 blue, 1 gold."""
    return lambda a: top_left if a < 180 else 1 - top_left


def links(a, row, sides):
    """Two greys in a checker read as mail without modelling a ring."""
    return (int(a / 360 * sides) + row) % 2


def build():
    rig = r = Humanoid(shoulders=1.04)
    s = Sculpt(rig)
    c, h = r["chest"].y, r["hips"].y

    # The watch's tabard over a skirt of mail.
    neck(s, SKIN, .058)
    leg(s, "#5d4a3a", radius=.076)
    pick = quarter(0)
    rows = [(h + .03, .166, (.138, .130)), (h + .09, .162, (.136, .126)), (c, .184, (.150, .140)), (c + .10, .196, (.156, .146)),
            (c + .165, .186, (.136, .138)), (c + .205, .150, (.112, .118)), (c + .225, .118, .098)]
    painted(s, rows, lambda a, row: 1 - pick(a) if row == 5 else pick(a), [BLUE, GOLD], chain("hips", "spine", "chest", soft=.06),
            sides=20, square=2.35, fade=(.84, 1.06))
    painted(s, [(h - .18, .150, .130), (h - .31, .222, .200), (h - .31, .230, .208), (h - .27, .222, .200), (h - .16, .200, .180), (h - .02, .172, .152)],
            lambda a, row: 2 if row == 0 else links(a, row, 40), [MAIL, MAIL_DARK], skirt(), sides=40, lining=SHADE, shape=lambda a, t: 1 + .03 * t * cos(8 * a), fade=(.8, 1.05))
    low = quarter(1)
    painted(s, [(h + .06, .170, .146), (h - .02, .182, .160), (h - .12, .208, .186), (h - .205, .226, .206), (h - .245, .234, .214)],
            lambda a, row: 1 - low(a) if row == 3 else low(a), [BLUE, GOLD], skirt(), sides=36, lining=SHADE,
            shape=lambda a, t: 1 + .05 * smoothstep(.1, .8, t) * cos(9 * a), fade=(.82, 1.05))
    belt(s, LEATHER, size=(.172, .150), height=.055, buckle=BRASS)
    # The badge of the watch.
    with s.at((-.082, c + .105, .146), rot=(-6, -18, 0)):
        s.plate([(-.042, .045), (.042, .045), (.045, -.005), (0, -.062), (-.045, -.005)], .016, STEEL, "chest", bevel=.005)
        s.box((0, -.004, .009), (.016, .066, .010), RED, "chest", bevel=.002)
        s.box((0, .010, .009), (.056, .016, .010), RED, "chest", bevel=.002)

    # Gorget: two plain lames and rivets.
    n = r["neck"].y
    s.body([(n - .090, .170, (.146, .136)), (n - .045, .132, (.124, .114)), (n - .008, .092, .090), (n + .035, .086, .088), (n + .045, .092, .094)],
           [IRON, STEEL, STEEL, IRON], "chest", sides=20, crease=35, cap_color=MAIL_DARK)
    for i in range(6):
        a = pi * (i + .5) / 3
        bead(s, (.146 * sin(a), n - .052, .130 * cos(a)), .009, BRASS, "chest", sides=6, rows=4)

    # Arms: mail sleeve, a short tabard sleeve in the opposite colour, leather bracers and gloves.
    elbow = (r["forearm.L"] - r["arm.L"]).length
    wrist = elbow + (r["hand.L"] - r["forearm.L"]).length
    with s.arm_space("arm.L"):
        painted(s, [(.035, .040, .042), (.0, .058, .062), (-.06, .062, .066), (-.13, .056, .058), (-.20, .050, .052), (-elbow, .048, .052), (-.34, .052, .054), (-wrist + .03, .042, .044)],
                lambda a, row: links(a, row, 14), [MAIL, MAIL_DARK], chain(*ARM, soft=.045), sides=14)
    for which, tone, trim in (("L", GOLD, BLUE), ("R", BLUE, GOLD)):
        with s.arm_space("arm.L", which):
            s.body([(-.105, .080, .086), (-.085, .078, .084), (-.030, .074, .080), (.030, .060, .066, -.004, 0), (.062, .034, .040, -.012, 0)],
                   [trim, tone], "arm.L", sides=14, cap_color=MAIL_DARK, shape=lambda a, t: 1 + .035 * (1 - t) * cos(5 * a), fade=(.86, 1.08))
    bracer(s, LEATHER, start=.36, end=.98, radius=.052, trim=DARK_LEATHER, laces="#c9a77a")
    fist(s, DARK_LEATHER, size=1.12)

    # Legs: knee cops and sturdy turned boots.
    boot(s, DARK_LEATHER, cuff=LEATHER, top=.33, shaft=.066, width=.063, toe=1.08)
    with s.side("LR"):
        knee = r["shin.L"]
        bead(s, (knee.x, knee.y + .010, knee.z + .034), (.058, .058, .050), IRON, "shin.L", sides=10, rows=6)
        ankle = along(r, LEG, 1.78)
        with s.at((ankle.x, ankle.y, ankle.z), rot=(4, 0, 0)):
            s.ring((0, 0, 0), .064, .008, LEATHER, "shin.L", height=.026, sides=12, tube=4)
            s.box((.066, 0, .010), (.012, .030, .026), BRASS, "shin.L", bevel=.003)

    _horn(s)
    _head(s)
    _lantern(s)
    _spear(s)
    _shield(s)
    return dict(sculpt=s, height=1.80, stride=2.9, clips=_clips(rig))


def _head(s):
    r = s.rig
    head(s, SKIN, brow=HAIR, eyes="#2c2a22", jaw=1.04, nose=1.15, ears=0, eye_size=.92)
    with head_space(s):
        lids(s, tint(SKIN, .92), lower=.004, tilt=.003)
        # Close beard and a proud moustache.
        s.body([(-.052, .040, (.066, .030)), (-.036, .076, (.112, .040)), (.012, .112, (.143, .050)), (.046, .126, (.143, .050)), (.070, .131, (.132, .050))],
               HAIR, "head", sides=18, square=2.25, crease=70, fade=(.9, 1.05))
        s.box((0, .036, .146), (.050, .012, .010), "#a4604a", "head", bevel=.004, ao=.3)
        moustache(s, HAIR, width=.064, thick=.019, drop=.020, curl=.012, y=.070, z=.150)

        def coif(u, v):
            a = pi * (.30 + 1.40 * u)
            flare = 1 + .30 * smoothstep(.55, 1, v)
            return (.160 * sin(a) * flare, .235 - .300 * v, -.004 + .172 * cos(a) * flare)
        s.sheet(coif, 22, 6, .016, [MAIL, MAIL_DARK], "head", colors=lambda u, v: (int(u * 22) + int(v * 6)) % 2, crease=50)
        # Kettle hat: brim, riveted band, dome and comb.
        with s.at((0, .030, -.006), rot=(-4, 0, 0)):
            s.body([(.232, .150, .160), (.196, .244, .256), (.191, .256, .268), (.202, .259, .271), (.213, .248, .260), (.244, .178, .192),
                    (.250, .172, .186), (.288, .170, .184), (.296, .163, .177), (.342, .146, .160), (.384, .104, .116), (.408, .050, .058), (.414, .004, .004)],
                   [tint(IRON, .45), IRON, IRON, IRON, STEEL, STEEL, IRON, IRON, STEEL], "head", sides=24, crease=34, cap=(True, False), cap_color=SHADE)
            s.limb([((0, .294, .182), (.012, .008)), ((0, .352, .148), (.014, .016)), ((0, .414, .060), (.014, .022)), ((0, .424, -.030), (.014, .022)),
                    ((0, .372, -.128), (.014, .016)), ((0, .294, -.182), (.012, .008))], STEEL, "head", sides=6, front=(0, 1, 0), crease=30)
            for i in range(10):
                a = 2 * pi * (i + .5) / 10
                bead(s, (.171 * sin(a), .269, .185 * cos(a)), .0095, BRASS, "head", sides=6, rows=4)
        s.tube([(.132, .085, .084), (.118, .020, .100), (.070, -.038, .108), (0, -.056, .104), (-.070, -.038, .108), (-.118, .020, .100), (-.132, .085, .084)], .008,
               DARK_LEATHER, "head", per=3, sides=5)
    top = r["head"]
    pts = [top + Vector(p) for p in ((-.095, .360, -.130), (-.125, .500, -.175), (-.150, .530, -.300), (-.155, .400, -.405))]
    bones = r.dangle("plume", "head", pts, stiff=.7, drag=.5, limit=(-25, 40))
    s.lathe([(.013, -.03), (.021, 0), (.015, .045)], BRASS, "head", center=tuple(pts[0]), rot=(-18, 0, 12), sides=8)
    ostrich(s, [tuple(p) for p in pts], [.045, .078, .086, .050], RED, chain("head", *bones, soft=.04), rows=16, top=(-.2, .2, 1), light=mix(RED, "#ff6a4a", .30), quill="#7a1c1f")


def _horn(s):
    """The alarm horn on its strap, slung across his back."""
    c = s.rig["chest"].y
    strap = [(.105, c + .205, .075), (.045, c + .11, .168), (-.055, c - .02, .164), (-.150, c - .12, .085), (-.165, c - .15, -.03), (-.09, c - .09, -.150),
             (.02, c + .04, -.156), (.105, c + .17, -.118), (.118, c + .222, -.03), (.105, c + .205, .075)]
    middle = Vector((0, c, 0))
    s.limb([(p, (.021, .007)) for p in strap], LEATHER, chain("hips", "spine", "chest", soft=.06), sides=6, crease=40, cap=(False, False),
           front=lambda i: Vector(strap[i]) - middle)
    bend = [(-.115, c - .165, -.150), (-.070, c - .075, -.205), (.005, c + .010, -.215), (.075, c + .065, -.185), (.105, c + .090, -.150)]
    s.tube(bend, [.050, .040, .029, .019, .011], "#d8c39a", "chest", sides=10, per=3, cap_color=SHADE)
    for i, k in ((0, .053), (2, .032)):
        a, b = Vector(bend[i]), Vector(bend[i + 1])
        s.limb([(a, k), (a.lerp(b, .22), k * .96)], BRASS, "chest", sides=10, crease=30, cap_color=SHADE)


def _lantern(s):
    """Swings from the belt at his right hip."""
    x, y, z = -.205, s.rig["hips"].y + .035, .085
    lamp = s.rig.dangle("lantern", "hips", [(x, y, z), (x - .02, y - .20, z)], stiff=.35, drag=.4, limit=(-60, 60))[0]
    s.tube([(x, y + .015, z), (x - .022, y - .03, z), (x - .02, y - .055, z)], .006, IRON, lamp, per=2, sides=5)
    with s.at((x - .024, y - .125, z)):
        s.lathe([(.006, .078), (.016, .070), (.044, .046), (.046, .036)], IRON, lamp, sides=6, crease=25)
        s.lathe([(.032, .036), (.036, 0), (.032, -.036)], "#ffd27a", lamp, sides=6, crease=25, glow=.9, ao=0)
        s.lathe([(.046, -.036), (.046, -.048), (.036, -.054)], IRON, lamp, sides=6, crease=25)
        for i in range(3):
            a = pi / 6 + i * 2 * pi / 3
            s.box((.040 * sin(a), 0, .040 * cos(a)), (.009, .078, .009), IRON, lamp, bevel=0)


def _spear(s):
    with s.held("R"):
        s.limb([((0, 0, -.93), .0165), ((0, 0, -.40), .0185), ((0, 0, .30), .0185), ((0, 0, .98), .0155)], WOOD, "hand.L", sides=8, crease=60)
        s.limb([((0, 0, -1.0), .008), ((0, 0, -.96), .021), ((0, 0, -.90), .021)], IRON, "hand.L", sides=8)
        for z in (-.13, .13):
            s.limb([((0, 0, z - .035), .0225), ((0, 0, z + .035), .0225)], DARK_LEATHER, "hand.L", sides=8)
        s.limb([((0, 0, .90), .022), ((0, 0, .93), .024), ((0, 0, 1.06), .015)], IRON, "hand.L", sides=8)
        with s.at((0, 0, 1.03)):
            s.limb([((0, 0, 0), (.012, .014)), ((0, 0, .055), (.015, .054)), ((0, 0, .12), (.014, .052)), ((0, 0, .30), (.002, .003))], "#cbd3da", "hand.L",
                   sides=4, front=(0, 1, 0), crease=12, edge=.5)
        s.limb([((0, 0, .855), .030), ((0, 0, .895), .030)], BRASS, "hand.L", sides=8)
        for i in range(6):
            a = 2 * pi * i / 6
            s.limb([((.018 * cos(a), .018 * sin(a), .875), .012), ((.040 * cos(a), .040 * sin(a), .835), .019), ((.036 * cos(a), .036 * sin(a), .755), .004)],
                   RED if i % 2 else tint(RED, .75), "hand.L", sides=5)


def _shield(s):
    ln = (s.rig["hand.L"] - s.rig["forearm.L"]).length
    with s.arm_space("forearm.L", "L", offset=(.060, -ln * .55, 0)), s.at(rot=(0, 90, 0)):
        disc(s, [.03, .11, .215, .235], .055, lambda a, ring: 3 if ring == 2 else 1 + (int(a // 90) % 2), [tint(WOOD, .7), BLUE, GOLD, IRON], "forearm.L", sides=24, crease=40)
        s.ring((0, 0, -.004), .238, .013, STEEL, "forearm.L", rot=(90, 0, 0), sides=24, tube=6)
        for a in (0, 90):
            with s.at(rot=(0, 0, a)):
                s.limb([((-.225, 0, .022), (.010, .006)), ((-.11, 0, .058), (.013, .006)), ((0, 0, .070), (.014, .006)), ((.11, 0, .058), (.013, .006)), ((.225, 0, .022), (.010, .006))],
                       IRON, "forearm.L", sides=6, crease=40)
        s.lathe([(.078, 0), (.076, .012), (.055, .022), (.046, .046), (.022, .064), (.001, .068)], STEEL, "forearm.L", center=(0, 0, .058), rot=(90, 0, 0), sides=14, crease=35)
        for i in range(8):
            a = pi * (i + .5) / 4
            bead(s, (.196 * sin(a), .196 * cos(a), .034), .010, STEEL, "forearm.L", sides=6, rows=4)
        s.box((0, .02, -.038), (.13, .035, .012), LEATHER, "forearm.L", bevel=.004)


def _clips(rig):
    post = Vector((-.43, .985, .16))        # where the fist holds the planted spear
    ready = dict(hips=(0, -.012, 0), hips_r=(0, -4, 0), chest=(-3, 3, 0), head=(1, 2, 0), arm_L=(.32, -.70, .26), elbow_L=(1, -.3, -.6),
                 foot_L=(.045, 0, .03), foot_R=(.045, 0, -.02), splay_L=14, splay_R=20)
    planted = lambda q: hold(rig, q, "R", post, aim=(-.03, 1, .02), edge=(-.35, .1, 1), elbow=(.8, -.6, -.6))     # noqa: E731
    level = lambda q, aim, edge=(0, -1, .1): hold(rig, q, "R", aim=aim, edge=edge)     # noqa: E731
    rig.stance = ready = planted(ready)

    # Idle: eyes on the street. He scans left, scans right and settles his grip.
    breath = idle(rig, seconds=4.2, sway=.7, look=0, breath=.9)

    def watch(t):
        q = breath.pose(t)
        left, right = pulse(t, .08, .20, .36, .46), pulse(t, .52, .64, .82, .94)
        look = 34 * left - 38 * right
        q["head"] = (1 - 2 * left, 2 + look, 3 * left - 3 * right)
        q["chest"] = tuple(a + b for a, b in zip(q["chest"], (0, look * .16, 0)))
        q["arm_L"] = tuple(a + b * right for a, b in zip(q["arm_L"], (.05, .10, .12)))
        return planted(q)

    # First blow: the spear drops level, draws back, and the whole man goes in behind it.
    drop = level(dict(hips=(0, -.03, -.03), hips_r=(0, -16, 0), head=(0, 18, 0), arm_R=(.50, -.36, .06), elbow_R=(.6, .1, -1)), (-.05, .75, .66))
    wind = level(dict(hips=(-.02, -.06, -.09), hips_r=(-2, -32, 0), spine=(-2, -10, 0), chest=(-2, -14, 0), head=(2, 50, 0), arm_R=(.40, -.22, -.40),
                      elbow_R=(.6, .2, -1), arm_L=(.22, -.22, .62), elbow_L=(1, -.35, -.3), foot_L=(.05, 0, .14), foot_R=(.06, 0, -.16), splay_R=40), (.03, .06, 1))
    lunge = level(dict(hips=(.02, -.13, .17), hips_r=(8, 16, 0), spine=(8, 10, 0), chest=(6, 14, 0), head=(-14, -34, 0), arm_R=(.10, -.04, .98), elbow_R=(.5, -.3, -1),
                       arm_L=(.62, -.42, -.10), elbow_L=(1, -.2, -.6), foot_L=(.04, 0, .42), foot_R=(.06, 0, -.22), toe_R=30, splay_R=24), (.06, -.02, 1))
    recover = level(dict(hips=(0, -.03, .02), arm_R=(.46, -.40, .20), elbow_R=(.7, -.2, -1), foot_L=(.05, 0, .12), foot_R=(.05, 0, -.05)), (-.05, .8, .6))
    thrust = keys(.76, [(0, {}), (.17, drop), (.37, wind, "stop"), (.52, lunge, "hit"), (.64, dict(lunge, arm_R=(.14, -.08, .88)), "stop"), (.84, recover),
                        (1, {}, "stop")], base=ready, impact=.52)
    # Second blow: he puts his shield and all his weight into it.
    coil = dict(hips=(.02, -.09, -.07), hips_r=(6, 30, 0), spine=(8, 10, 0), chest=(6, 18, 0), head=(-6, -50, 0), arm_L=(.42, -.18, .22), elbow_L=(1, -.1, -.5),
                arm_R=(.46, -.30, .28), foot_L=(.05, 0, .02), foot_R=(.05, 0, -.14))
    coil = hold(rig, coil, "R", aim=(-.05, 1, -.18), edge=(-.5, 0, 1))
    bash = dict(hips=(-.02, -.10, .18), hips_r=(10, -30, 0), spine=(8, -14, 0), chest=(4, -26, 0), head=(-10, 58, 0), arm_L=(-.02, .06, .86), elbow_L=(1, .1, -.2),
                arm_R=(.62, -.34, -.18), foot_L=(.03, 0, .40), foot_R=(.06, 0, -.20), toe_R=30)
    bash = hold(rig, bash, "R", aim=(.24, 1, -.26), edge=(-.8, 0, .4))
    shove = keys(.72, [(0, {}), (.34, coil, "stop"), (.50, bash, "hit"), (.64, dict(bash, arm_L=(0, .04, .80)), "stop"), (1, {}, "stop")], base=ready, impact=.50)

    march = dict(aim_R=(.15, .76, .62), edge_R=(.1, -.62, .78), hips_r=(0, 0, 0), chest=(0, 0, 0), head=(0, 0, 0), foot_L=(.02, 0, 0), foot_R=(.02, 0, 0))
    return {"idle": Clip(4.2, watch), "walk": run(rig, march, stride=2.9, swing_L=.40, swing_R=.30, carry_L=(.36, -.38, .42), carry_R=(.40, -.58, .20), lean=12),
            "attack": thrust, "attack2": shove, "hurt": hurt(rig, power=1.1), "dead": _fall(rig, ready)}


def _fall(rig, ready):
    """He hangs on to the spear, sinks to his knees, then goes over backwards with the shield on his chest."""
    leg = rig.leg_len
    sag = hold(rig, dict(hips=(-.03, -leg * .20, -.02), hips_r=(6, 6, 4), spine=(12, 0, 4), chest=(12, 0, 0), head=(22, 0, 8), arm_L=(.30, -.86, .16), foot_L=(.06, 0, .08),
                         foot_R=(.05, 0, -.10)), "R", (-.50, .90, .28), aim=(.30, 1, .34), edge=(-.35, .1, 1))
    tip = dict(hips=(0, -leg * .34, -.10), hips_r=(-14, 0, 0), spine=(-10, 0, 0), chest=(-10, 6, 0), head=(-16, 0, 0), arm_L=(.45, -.40, .40), arm_R=(.80, -.10, .10),
               aim_R=(.5, .8, .3), foot_L=(.06, 0, .10), foot_R=(.05, 0, -.04))
    lie = dict(root=(0, .165, -leg * .55), root_r=(-87, 0, 0), hips=(0, 0, 0), hips_r=(0, 0, 0), spine=(-3, 0, 0), chest=(-2, 0, 0), head=(20, 16, 0),
               arm_L=(-.02, -.56, .46), elbow_L=(1, -.2, .1), arm_R=(.84, -.20, -.12), elbow_R=(.3, -.4, -.4), aim_R=(.42, .90, .03), edge_R=(.9, -.4, 0), free=1.0,
               foot_L=(.10, .02, .02), foot_R=(.06, .14, .15), toe_L=20, toe_R=30, splay_L=35, splay_R=28, **{"skirt.F": (27, 0, 0), "skirt.L": (0, 0, -17), "skirt.R": (0, 0, 17)})
    bounce = {**lie, "root": (0, .19, -leg * .55), "head": (14, 10, 0)}
    return keys(1.15, [(0, {}), (.26, sag, "stop"), (.44, tip), (.70, lie, "hit"), (.79, bounce), (.90, lie, "stop"), (1, lie, "stop")], base=ready)
