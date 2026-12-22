"""Ready-made anatomy, clothing and weapons for humanoids. Everything here is a
starting point: pass different numbers, or build your own piece with the kit.

All measurements are metres on the default ``Humanoid`` and follow its joints.
"""
from __future__ import annotations

from math import cos, pi, radians, sin

from mathutils import Vector

from kit import mix, smoothstep, tint
from rig import chain, skirt

ARM = ("arm.L", "forearm.L", "hand.L")
LEG = ("thigh.L", "shin.L", "foot.L")


def along(rig, joints, t):
    """Point on a joint chain: 0 = first joint, 1 = second, 1.5 = halfway to the third."""
    i = min(int(t), len(joints) - 2)
    return rig[joints[i]].lerp(rig[joints[i + 1]], t - i)


# ------------------------------------------------------------------------- body
def torso(s, color, *, chest=.175, waist=.140, hips=.155, depth=.120, belly=0.0, neck=.062, top=None, colors=None, **kw):
    """Hips to neck. depth: front-to-back radius of the chest. belly pushes the middle forward."""
    r = s.rig
    h, c, n = r["hips"].y, r["chest"].y, r["neck"].y
    sh = r["shoulder.L"].y
    rings = [(h - .10, hips * .72, depth * .80), (h - .03, hips, (depth * .92, depth * 1.02)),
             (h + .05, (hips + waist) / 2, (depth * .88 + belly * .7, depth * .92)),
             (r["spine"].y + .02, waist, (depth * .86 + belly, depth * .84)),
             (c, chest * .93, (depth * .98 + belly * .5, depth * .95)), (c + (sh - c) * .55, chest, (depth * 1.06, depth * 1.03)),
             (sh, chest * .93, (depth * .92, depth * .98)), (sh + (n - sh) * .55, chest * .58, depth * .70),
             (n + .005, neck * 1.15, neck * 1.15)]
    s.body(rings, colors or color, chain("hips", "spine", "chest", soft=.06), sides=18, square=2.35, **{"fade": (.86, 1.06), **kw})


def neck(s, skin, radius=.056):
    r = s.rig
    s.limb([(r["neck"] - Vector((0, .05, 0)), radius * 1.2), (r["neck"] + Vector((0, .02, 0)), radius),
            (r["head"] + Vector((0, .04, .0)), radius)], skin, chain("neck", "head", soft=.03), sides=12)


def head(s, skin, *, eyes="#2a2018", brow="#3b2a1c", scale=1.0, wide=1.0, jaw=1.0, nose=1.0, ears=1.0, pointed=0.0,
         white="#e9e0d0", glow=0.0, lips=None, eye_size=1.0, face=True):
    """Skull, jaw, nose, eyes, brows, mouth, ears; about .36 tall. Works in ``head_space``."""
    with head_space(s, scale):
        w = wide
        s.body([(-.045, .052, .050), (-.022, .080 * jaw, (.108 * jaw, .066)), (.022, .112 * jaw * w, (.134, .100)),
                (.070, .130 * w, (.140, .128)), (.118, .143 * w, (.143, .148)), (.160, .145 * w, (.131, .158)),
                (.200, .149 * w, (.147, .162)), (.250, .143 * w, (.139, .160)), (.300, .117 * w, (.110, .134)),
                (.334, .070 * w, (.066, .082)), (.346, .012, .012)], skin, "head", sides=20, square=2.25, crease=70)
        if not face:
            return
        s.limb([((0, .178, .134), (.012, .010)), ((0, .140, .150 + .012 * nose), (.018 * nose, .016)),
                ((0, .108, .152 + .022 * nose), (.025 * nose, .020 * nose)), ((0, .090, .140), (.016 * nose, .010))],
               mix(skin, "#b04a34", .12), "head", sides=8)
        for k in (-1, 1):
            e = eye_size
            s.ball((.054 * k * w, .160, .122), (.027 * e, .023 * e, .020), white, "head", sides=10, rows=6, glow=glow, ao=.4)
            s.ball((.052 * k * w, .158, .139), (.0135 * e, .0165 * e, .008), eyes, "head", sides=8, rows=5, glow=glow, ao=.2)
            s.limb([((.022 * k, .186, .143), .008), ((.055 * k * w, .197, .143), .011), ((.090 * k * w, .186, .122), .006)],
                   brow, "head", sides=6)
        for k in (-1, 1) if ears else ():
            with s.at((.142 * k * w, .140, -.012), rot=(0, 24 * k, -10 * k)):
                s.ball((0, 0, 0), (.016, .040 * ears, .026 * ears), tint(skin, .94), "head", sides=8, rows=6)
                if pointed:
                    s.limb([((0, .01, 0), (.012, .026)), ((.045 * k * pointed, .045 * pointed, -.03 * pointed), (.009, .017)),
                            ((.105 * k * pointed, .085 * pointed, -.07 * pointed), .002)], tint(skin, .96), "head", sides=6)
        s.box((0, .052, .134), (.056, .008, .012), lips or tint(mix(skin, "#6b2a20", .5), .7), "head", bevel=.002, ao=.3)


def head_space(s, scale=1.0):
    """Local space of the head: origin at the head joint, chin about y -.02, eyes .16, crown .346."""
    return s.at(s.rig["head"], scale=scale)


def hand(s, color, which="LR", *, size=1.0, claws=None, knuckles=None):
    """A closed fist around the grip axis."""
    with s.held(which), s.at(scale=size):
        s.box((.018, .012, -.002), (.044, .080, .088), color, "hand.L", bevel=.014, bevel_segments=2, crease=60)
        for i in range(4):
            z = -.034 + .0225 * i
            pts = [((.034, .004, z), .0150), ((.032, -.030, z), .0165), ((-.004, -.044, z), .0155), ((-.036, -.022, z), .0140),
                   ((-.034, .008, z), .0115)]
            s.limb(pts, color, "hand.L", sides=7, front=(0, 0, 1), crease=60)
            if claws:
                s.limb([((-.036, .000, z), .009), ((-.046, .020, z + .004), .006), ((-.040, .042, z + .006), .001)], claws, "hand.L", sides=5)
            if knuckles:
                s.box((.040, -.022, z), (.016, .024, .019), knuckles, "hand.L", bevel=.004)
        s.limb([((.016, .034, .034), .018), ((-.016, .030, .056), .0165), ((-.040, .008, .050), .0145), ((-.044, -.012, .038), .010)],
               color, "hand.L", sides=7, crease=60)


def arm(s, color, *, radius=.050, wrist=.036, bulk=1.0, which="LR", colors=None, start=0.0, end=2.0, shape=None, **kw):
    """Sleeve or bare arm from shoulder (0) through elbow (1) to wrist (2)."""
    rows = [(0.0, .92), (.16, 1.12), (.45, 1.08), (.80, .90), (1.0, .88), (1.18, 1.0), (1.45, .94), (1.8, .76), (2.0, .72)]
    pts = []
    for t, k in rows:
        if start - 1e-6 <= t <= end + 1e-6:
            pts.append((along(s.rig, ARM, t), radius * k * bulk if t < 1.75 else max(wrist, radius * k * .98)))
    with s.side(which):
        s.limb(pts, colors or color, chain(*ARM, soft=.045), sides=12, shape=shape, **kw)


def leg(s, color, *, radius=.074, ankle=.046, which="LR", end=1.92, **kw):
    """Trouser leg from the hip to just above the ankle."""
    rows = [(-.0, 1.10), (.25, 1.12), (.6, .96), (.9, .84), (1.0, .82), (1.2, .84), (1.45, .80), (1.75, .68), (1.92, .64)]
    pts = [(along(s.rig, LEG, t), max(ankle, radius * k)) for t, k in rows if t <= end + 1e-6]
    pts.insert(0, (s.rig["thigh.L"] + Vector((-.012, .055, 0)), radius * .85))
    with s.side(which):
        s.limb(pts, color, chain("hips", *LEG, soft=.055), sides=12, **kw)


def boot(s, color, *, sole="#2b1d14", cuff=None, top=.30, width=.058, length=.25, which="LR", shaft=.062, toe=1.0):
    """Boot with a turned-over cuff. top: height of the shaft (0 for a shoe)."""
    f = s.rig["foot.L"]
    g = s.rig.ground
    with s.side(which):
        x, z = f.x, f.z
        s.limb([((x, g + .052, z - .072), (width * .74, .040)), ((x, g + .058, z - .045), (width * .92, .054)),
                ((x, g + .064, z + .02), (width * .94, .062)), ((x, g + .054, z + .085), (width * 1.06, .050 * toe)),
                ((x, g + .046, z + length * .58), (width * 1.0, .040 * toe)), ((x, g + .038, z + length * .70), (width * .60, .024 * toe))],
               color, "foot.L", sides=12, square=2.5, front=(0, 1, 0), crease=60)
        n = 10
        outline = [(x + width * 1.12 * sin(a) * (1.0 if cos(a) > 0 else .86), z + length * .22 + length * .53 * cos(a))
                   for a in (2 * pi * i / n for i in range(n))]
        with s.at((0, g + .013, 0), rot=(90, 0, 0)):
            s.plate([(px, pz) for px, pz in outline], .024, sole, "foot.L", bevel=.005)
        if top:
            up = lambda y: along(s.rig, LEG, 2 - (y - f.y) / max(.01, s.rig["shin.L"].y - f.y))   # noqa: E731
            hi = g + top
            s.limb([(up(f.y - .02), shaft * .92), (up(f.y + .04), shaft * .90), (up((f.y + hi) / 2 + .02), shaft * 1.06), (up(hi), shaft * 1.16)],
                   color, chain("shin.L", "foot.L", soft=.035), sides=12, square=2.2)
            if cuff:
                s.limb([(up(hi - .055), shaft * 1.24), (up(hi - .01), shaft * 1.36), (up(hi + .012), shaft * 1.30)], cuff, "shin.L", sides=12, cap_color=tint(cuff, .4))


# ---------------------------------------------------------------------- clothing
def belt(s, color, *, y=None, size=(.158, .132), height=.055, thick=.014, buckle="#c79a3c", bone="hips"):
    y = s.rig["hips"].y + .055 if y is None else y
    s.ring((0, y, .004), size, thick, color, bone, height=height)
    if buckle:
        s.box((0, y, size[1] + thick + .008), (.062, height * 1.18, .016), buckle, bone, bevel=.006)
        s.box((0, y, size[1] + thick + .015), (.034, height * .62, .010), tint(color, .55), bone, bevel=.003)


def pouch(s, color, pos, *, size=(.075, .085, .05), bone="hips", rot=(0, 0, 0), flap=None, button="#c79a3c"):
    with s.at(pos, rot):
        s.box((0, 0, 0), size, color, bone, bevel=.014, bevel_segments=2, taper=(.86, .8))
        s.box((0, size[1] * .24, size[2] * .16), (size[0] * 1.06, size[1] * .55, size[2] * .92), flap or tint(color, .8), bone, bevel=.010)
        if button:
            s.ball((0, size[1] * .04, size[2] * .62), .010, button, bone, sides=8, rows=5)


def robe(s, color, *, top=None, hem=.07, waist=(.150, .125), flare=(.255, .235), folds=9, depth=.055, trim=None, trim_height=.05,
         sides=36, open_front=0.0, colors=None, **kw):
    """Long skirt from the waist that parts around the legs by itself. hem: height of its edge off the ground."""
    r = s.rig
    top = r["hips"].y + .06 if top is None else top
    hem += r.ground
    ts = [0, .10, .28, .50, .72, .90, 1.0]
    if trim:
        ts = [0, .10, .28, .50, .72, 1 - trim_height / (top - hem), 1.0]
    rings = []
    for t in ts:
        k = t ** .82
        rings.append((top + (hem - top) * t, waist[0] + (flare[0] - waist[0]) * k, waist[1] + (flare[1] - waist[1]) * k))

    def shape(a, t):
        g = 1 + depth * smoothstep(.08, .8, t) * cos(folds * a) * (.75 + .25 * cos(2 * a + 1))
        if open_front:
            g -= open_front * smoothstep(.1, 1, t) * max(0, cos(a)) ** 24
        return g
    s.body(rings, colors or ([color] * (len(ts) - 2) + [trim or color]), skirt(), sides=sides, shape=shape,
           **{"crease": 50, "fade": (.80, 1.05), **kw})


def cape(s, color, *, lining=None, trim=None, top=None, hem=.22, width=(.17, .30), back=(.115, .20), folds=5, depth=.028,
         thickness=.014, joints=4, stiff=.35, drag=1.0, prefix="cape", bone="chest", scallop=0.0):
    """Cloak hanging from the shoulders on its own swinging joints. width: half width at (top, hem)."""
    r = s.rig
    top = r["shoulder.L"].y + .045 if top is None else top
    hem += r.ground
    z = lambda t: -(back[0] + (back[1] - back[0]) * t)              # noqa: E731
    pts = [(0, top + (hem - top) * i / joints, z(i / joints)) for i in range(joints + 1)]
    names = r.dangle(prefix, bone, pts, stiff=stiff, drag=drag, limit=(-6, 60))

    def cloth(u, v):
        a = (u - .5) * 2
        w = width[0] + (width[1] - width[0]) * smoothstep(0, 1, v * .75 + .12)
        wrap = .075 * (1 - v * .7) * abs(a) ** 2.4 * (1.7 - v)
        fold = depth * smoothstep(0, .5, v) * cos(a * pi * folds / 2)
        return (a * w, top + (hem - top) * v - .02 * abs(a) ** 2 * (1 - v) + scallop * v * abs(sin(a * pi * 3)), z(v) + wrap + fold)
    pal = [color, trim or color]
    s.sheet(cloth, 18, 12, thickness, pal, chain(bone, *names, soft=.05),
            colors=lambda u, v: 1 if (v > .92 or abs(u - .5) > .46) and trim else 0, fade=(.80, 1.06), ao=.45)
    if lining:
        s.sheet(lambda u, v: (lambda p: (p[0] * .94, p[1], p[2] + thickness * .9))(cloth(u, v * .97)), 18, 10, thickness * .5, lining,
                chain(bone, *names, soft=.05))
    return names


def hood(s, color, *, trim=None, lining="#1a1512", width=.185, height=.215, front=.150, back=-.205, peak=.05, low=128, scale=1.0,
         thickness=.020):
    """Cloth hood, open at the front. peak lifts and points the crown; low: how far the sides come down (degrees)."""
    with head_space(s, scale):
        def shell(u, v, grow=0.0):
            a = radians(low) * (u - .5) * 2
            k = max(.05, 1 - v ** 2.6) ** .5                    # the back closes like the back of a skull
            up = cos(a)
            w = (width - grow) * (.94 + .06 * k) * (.35 + .65 * k)
            y = .150 + ((height - grow) * k if up > 0 else (height * .92) * (.55 + .45 * k)) * up
            y += peak * max(0, up) ** 6 * (1 - .5 * v)
            z = front + (back - front) * v - .045 * (1 - up) * (1 - v) * .5
            return (w * sin(a), y, z)
        pal = [color, trim or color]
        s.sheet(shell, 18, 9, thickness, pal, "head", colors=lambda u, v: 1 if v < .10 and trim else 0, crease=70)
        if lining:
            s.sheet(lambda u, v: shell(u, .06 + v * .9, .020), 14, 7, .006, lining, "head", crease=70)


def mantle(s, color, *, top=None, drop=.16, spread=(.205, .165), inner=(.085, .080), folds=8, depth=.05, trim=None, colors=None, **kw):
    """Short shoulder cape or collar that sits over the shoulders."""
    r = s.rig
    top = r["neck"].y + .025 if top is None else top
    rings = [(top, *inner), (top - drop * .22, inner[0] * 1.5, inner[1] * 1.35), (top - drop * .5, spread[0] * .92, spread[1] * .86),
             (top - drop * .82, spread[0] * 1.02, spread[1]), (top - drop, spread[0] * 1.04, spread[1] * 1.02)]
    s.body(rings, colors or [color, color, color, trim or color], "chest", sides=32,
           shape=lambda a, t: 1 + depth * smoothstep(.3, 1, t) * cos(folds * a), **{"crease": 55, **kw})


def pauldron(s, color, *, size=.105, plates=2, trim=None, which="LR", spike=None):
    """Layered shoulder armour on the upper arm."""
    with s.arm_space("arm.L", which):
        for i in range(plates):
            k = 1 - .13 * i
            y = -.055 * i
            rows = [(-.40, 1.02), (-.30, 1.04), (.10, .97), (.55, .74), (.85, .42), (.98, .05)]
            s.body([(y + size * .82 * a, size * k * b, size * k * b * 1.06, .014, 0) for a, b in rows],
                   [trim or color, color], "arm.L", sides=16, crease=45, cap_color=tint(color, .3))
        if spike:
            s.limb([((.05, size * .5, 0), .030), ((.10, size * 1.1, 0), .016), ((.13, size * 1.7, 0), .001)], spike, "arm.L", sides=8)


def bracer(s, color, *, start=.32, end=.96, radius=.050, trim=None, which="LR", laces=None):
    """Forearm guard. start and end run from elbow (0) to wrist (1)."""
    n = s.rig["hand.L"] - s.rig["forearm.L"]
    ln = n.length
    with s.arm_space("forearm.L", which):
        a, b = -ln * start, -ln * end
        s.body([(a, radius * 1.10, radius * 1.10), (a - .014, radius * 1.13, radius * 1.13), (b + .014, radius * .86, radius * .86), (b, radius * .88, radius * .88)],
               [trim or color, color, trim or color], "forearm.L", sides=12, crease=30, cap_color=tint(color, .35))
        for i in range(4 if laces else 0):
            y = a + (b - a) * (.2 + .2 * i)
            s.box((radius * (1.05 - .06 * i), y, 0), (.008, .008, radius * .9), laces, "forearm.L", bevel=.002, rot=(18, 0, 0))


# ----------------------------------------------------------------------- weapons
# Call these inside ``with s.held("R"):``. They point along +Z from the fist.
def sword(s, *, length=.62, width=.075, thick=.022, steel="#c9d2da", guard="#b98a35", grip="#4a2c1b", pommel=None, fuller="#8f9aa6",
          curve=0.0, belly=0.0, guard_width=.20, bone="hand.L"):
    s.limb([((0, 0, -.085), .017), ((0, 0, .07), .016)], grip, bone, sides=8, front=(0, 1, 0))
    s.ball((0, 0, -.105), .027, pommel or guard, bone, sides=8, rows=6)
    s.limb([((0, -guard_width / 2, .098), .013), ((0, -guard_width * .28, .080), .015), ((0, guard_width * .28, .080), .015),
            ((0, guard_width / 2, .098), .013)], guard, bone, sides=8, front=(0, 0, 1))
    with s.at((0, 0, .085)):
        s.blade(length, width, thick, steel, bone, curve=curve, belly=belly)
        if fuller:
            s.box((0, curve * .1, length * .34), (thick * 1.04, width * .17, length * .62), fuller, bone, bevel=.002)


def bow(s, *, size=.52, wood="#6d4527", tip="#d8c9a4", string="#e6dcc2", bone="hand.L", thick=.017):
    """Held upright: limbs run along local Z, string on the forearm side (+Y)."""
    pts = [(0, .100, -size), (0, .055, -size * .90), (0, -.030, -size * .52), (0, 0, -.06), (0, 0, .06), (0, -.030, size * .52),
           (0, .055, size * .90), (0, .100, size)]
    s.tube(pts, [thick * .45, thick * .7, thick * 1.05, thick * 1.1, thick * 1.1, thick * 1.05, thick * .7, thick * .45], wood, bone,
           per=3, sides=8)
    s.limb([((0, 0, -.055), thick * 1.45), ((0, 0, .055), thick * 1.45)], tint(wood, .6), bone, sides=8)
    for k in (-1, 1):
        s.ball((0, .100, size * k), .012, tip, bone, sides=6, rows=4)
    s.limb([((0, .100, -size), .0032), ((0, .100, size), .0032)], string, bone, sides=4, ao=0)


def arrow(s, *, length=.62, shaft="#c9a368", head="#9aa4ad", feather="#efe9da", bone="hand.L"):
    """Points along +Z with the nock at the origin."""
    s.limb([((0, 0, 0), .006), ((0, 0, length), .006)], shaft, bone, sides=5)
    s.limb([((0, 0, length - .01), .017), ((0, 0, length + .06), .001)], head, bone, sides=4)
    for a in (0, 120, 240):
        with s.at((0, 0, .02), rot=(0, 0, a)):
            s.box((0, .017, .04), (.004, .028, .085), feather, bone, bevel=0, taper=(1, .5))


def staff(s, *, below=.62, above=.72, wood="#6a4326", thick=.018, bone="hand.L", knots=5):
    pts = [(.006 * sin(i * 2.1), .006 * cos(i * 1.7), -below + (below + above) * i / knots) for i in range(knots + 1)]
    s.tube(pts, [thick * (1 + .16 * cos(i * 2.6)) for i in range(knots + 1)], wood, bone, per=3, sides=8)


def shield(s, *, outline=None, size=.24, face="#8d2f2a", rim="#c79a3c", back="#5a3a22", dome=.05, boss=None, thick=.024, which="L"):
    """Strapped to the forearm, facing outwards. outline: (x, y) points in units of size, y up the arm."""
    if outline is None:
        outline = [(sin(2 * pi * i / 18), cos(2 * pi * i / 18)) for i in range(18)]
    pts = [(x * size, y * size) for x, y in outline]
    ln = (s.rig["hand.L"] - s.rig["forearm.L"]).length
    with s.arm_space("forearm.L", which, offset=(.062, -ln * .55, 0)), s.at(rot=(0, 90, 0)):
        s.plate(pts, thick, back, "forearm.L", at=(0, 0, -.004), dome=dome)
        s.plate([(x * .90, y * .90) for x, y in pts], thick, face, "forearm.L", at=(0, 0, .009), dome=dome, bevel=.004)
        loop = [Vector((x, y, 0)) for x, y in pts]
        s.limb([(p, .015) for p in loop + loop[:2]], rim, "forearm.L", sides=6)
        if boss:
            s.ball((0, 0, dome + .018), (.055, .055, .035), boss, "forearm.L", sides=12, rows=6)
