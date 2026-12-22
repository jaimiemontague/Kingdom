"""Shared goblin parts: dense sculpted flesh, the face with its hinged jaw, torn ears, claws, lashings, chopped iron, old skulls, and posing in the
character's own frame."""
from math import atan2, cos, degrees, exp, hypot, pi, radians, sin

import numpy as np
from mathutils import Vector

from body import ARM, HEAD, along, head_space
from kit import M, mix, ragged, rough, smoothstep, spline, tint, turn
from rig import BASE, Clip, chain, skirt, solve

BONE, OLD_BONE, HOLLOW = M.bone("#a89878"), M.bone("#80704f"), M.plain("#15100c")
GULLET = M.plain("#1d0a08")


# ------------------------------------------------------------------- sculpting
def hill(p, at, size):
    """1 at ``at``, fading to 0 over ``size`` in each direction. The brush every muscle, socket and scar is made with."""
    return exp(-sum(((a - b) / c) ** 2 for a, b, c in zip(p, at, size)))


def line(p, a, b, width):
    """1 on the line from a to b, fading out ``width`` to either side: scars, cracks and finger-painted stripes."""
    t = max(0.0, min(1.0, sum((x - u) * (v - u) for x, u, v in zip(p, a, b)) / sum((v - u) ** 2 for u, v in zip(a, b))))
    return exp(-sum((x - u - t * (v - u)) ** 2 for x, u, v in zip(p, a, b)) / width ** 2)


def loft(s, rings, ys, color, bone, relief=None, *, sides=24, square=2.2, face=0.0, **kw):
    """Stacked rings like ``Sculpt.body``, smoothed and packed densely enough to sculpt.

    rings: (y, half width, front, back). ys: how many rows, or the height of each one. face 0..0.6 crowds points to the front.
    relief(p, out) -> the point moved: p on the smooth surface, out the (x, z) direction away from it.
    Returns skin(degrees, y, off=0): the point ``off`` metres above the finished surface, for straps, warts and scars.
    """
    curve = np.array(spline(rings, 6))
    ys = np.linspace(rings[0][0], rings[-1][0], ys) if isinstance(ys, int) else ys

    def skin(deg, y, off=0.0):
        rx, front, back = (float(np.interp(y, curve[:, 0], curve[:, i])) for i in (1, 2, 3))
        x, z = sin(radians(deg)), cos(radians(deg))
        f = (abs(x) ** square + abs(z) ** square) ** (-1 / square)
        rz = front if z >= 0 else back
        n = hypot(x / rx, z / rz)
        out = (x / rx / n, z / rz / n)
        p = (x * f * rx, y, z * f * rz)
        p = relief(p, out) if relief else p
        return Vector((p[0] + out[0] * off, p[1], p[2] + out[1] * off))
    around = [degrees(a - face * sin(a)) for a in (2 * pi * k / sides for k in range(sides))]
    verts, faces = [skin(a, y) for y in ys for a in around], []
    for i in range(len(ys) - 1):
        faces += [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k) for k in range(sides)]
    faces += [tuple(range(sides)), tuple(range(len(verts) - sides, len(verts)))]
    s.solid(verts, faces, color, bone, **{"crease": 75, **kw})
    return skin


def strap(s, skin, path, size, color, bone, *, per=3, sides=4, **kw):
    """A belt, cord or scar that lies on a ``loft``. path: [(degrees round the body, height), ...]; size: (half width, half thickness)."""
    path = spline(path, per)
    s.limb([(skin(a, y, size[1] * .7), size) for a, y in path], color, bone, sides=sides, front=lambda i: (sin(radians(path[i][0])), 0, cos(radians(path[i][0]))),
           **{"crease": 40, "ao": .8, **kw})


def flesh(s, joints, rows, color, bone, lumps=(), *, n=17, sides=10, **kw):
    """A bare limb with muscles. rows: (place on the joint chain, radius).

    lumps: (angle, place, degrees wide, places long, how much); angle 0 is the front, 90 the outside, 180 the back.
    """
    curve = np.array(spline(rows, 6))
    ts = np.linspace(rows[0][0], rows[-1][0], n)

    def shape(a, u):
        t, g = rows[0][0] + (rows[-1][0] - rows[0][0]) * u, 1.0
        for angle, place, wide, long, much in lumps:
            off = (degrees(a) - angle + 180) % 360 - 180
            g += much * exp(-(off / wide) ** 2 - ((t - place) / long) ** 2)
        return g
    s.limb([(along(s.rig, joints, t), float(np.interp(t, curve[:, 0], curve[:, 1]))) for t in ts], color, bone, sides=sides, shape=shape, **{"crease": 75, **kw})


def hide_paint(dark, pale, seed=0.0, *, back=.55, blotch=.45, spots=None):
    """Paint for bare skin: dark along the back, blotched all over, paler where nothing rubs. spots: colour of old scabs."""
    def paint(p, c):
        big, small = rough(p, .11, seed), rough(p, .028, seed + 4)
        c = mix(c, dark, min(.9, max(0, back * smoothstep(.03, -.10, p[2]) + blotch * (.55 * big + .45 * small))))
        c = mix(c, pale, min(.8, max(0, -blotch * (.9 * big + .4 * small))))
        return mix(c, spots, .8 * smoothstep(.62, .95, rough(p, .040, seed + 9))) if spots else c
    return paint


def orb(s, center, size, color, bone, *, rot=(0, 0, 0), sides=8, rows=5, **kw):
    """``Sculpt.ball`` with single points at the poles: a third fewer triangles, which adds up on nails and eyes."""
    rx, ry, rz = (size,) * 3 if isinstance(size, (int, float)) else size
    with s.at(center, rot):
        a = [pi * i / rows for i in range(rows + 1)]
        s.body([(-ry * cos(t), max(1e-6, rx * sin(t)), max(1e-6, rz * sin(t))) for t in a], color, bone, sides=sides, **{"crease": 80, **kw})


def spike(s, root, tip, radius, color, bone, *, bend=(0, 0, 0), sides=5, blunt=0.0, **kw):
    """A claw, tooth, nail or tuft of hair from root to tip. blunt 0..1: how much of the end has snapped off."""
    a, b = Vector(root), Vector(tip)
    mid = a.lerp(b, .5) + Vector(bend)
    s.limb([(a, radius), (mid, radius * .72), (b, max(1e-6, radius * .6 * blunt))], color, bone, sides=sides, **{"crease": 50, **kw})


def lock(s, path, radius, color, bone, *, sides=5, per=2, **kw):
    """One greasy strand: swells, then thins to nothing."""
    n = len(path)
    s.tube(path, [radius * (.55, 1.0, .85, .6, .4)[min(4, 4 * i // max(1, n - 1))] if i < n - 1 else .001 for i in range(n)], color, bone, per=per, sides=sides,
           **{"grain": "y", "crease": 100, **kw})


def tuft(s, root, way, length, radius, color, bone, *, lift=.12, **kw):
    """Matted fur: dark at the root, thin and pale at the tip."""
    p, d = Vector(root), Vector(way).normalized()
    up = Vector((d.x, .4, d.z)) * length * lift
    s.limb([(p - d * radius * 1.5, radius * .7), (p + d * length * .35 + up, radius), (p + d * length * .75 + up * .4, radius * .55), (p + d * length, .001)], color, bone, sides=4,
           paint=lambda q, c: tint(c, .62 + .75 * min(1, (Vector(q) - p).length / length)), **{"crease": 100, "grain": "y", **kw})


def fur_ring(s, y, size, colors, bone, *, count=18, drop=-1.0, arc=(0, 360), z=0.0, length=.09, radius=.02, out=.8, seed=0):
    """A row of tufts round the body. arc: degrees, 0 is the front and 90 its left."""
    for i in range(count):
        a = radians(arc[0] + (arc[1] - arc[0]) * (i + .5 + .3 * sin(i * 5.3 + seed)) / count)
        tuft(s, (size[0] * sin(a), y + .012 * sin(i * 3.1 + seed), z + size[1] * cos(a)), (out * sin(a) + .25 * sin(i * 2.2 + seed), drop, out * cos(a)),
             length * (1 + .30 * sin(i * 2.4 + seed) + .15 * sin(i * 5.1)), radius, colors[i % len(colors)], bone)


def rag(s, *, angle, width, size, top, length, color, trim=None, thick=.008, torn=.08, notches=4, bone=None, flare=.05, nu=10, nv=6, seed=0.0, sway=.010, **kw):
    """Rotten cloth or hide hanging at ``angle`` round the hips. size: (rx, rz) of the waist it hangs from."""
    a0 = radians(angle)

    def cloth(u, v):
        a = a0 + radians(width) * (u - .5) * (1 - .22 * v)
        grow = 1 + (flare * v + sway * sin(u * 11 + seed) * v) / size[1]
        return (size[0] * grow * sin(a), top - (length - torn * ragged(u, notches, seed) * smoothstep(.3, 1, v)) * v, size[1] * grow * cos(a))
    s.sheet(cloth, nu, nv, thick, [color, trim or tint(color, .62)], bone or skirt(), colors=lambda u, v: int(v > .84), **{"fade": (.78, 1.08), "dirt": 1.4, **kw})


def lashing(s, joints, start, end, radius, color, *, turns=4, width=.011, thick=.004, which="LR", soft=.045, sag=.004, loose=0.0):
    """A strip wound round a limb, never quite evenly. radius: at (start, end). loose: length of the end that has come undone."""
    n = turns * 7
    a, b = along(s.rig, joints, start), along(s.rig, joints, end)
    down = (b - a).normalized()
    side = Vector((0, 0, 1)).cross(down).normalized()
    pts, outs = [], []
    for i in range(n + 1):
        t, w = i / n, 2 * pi * i / 7
        out = side * sin(w) + down.cross(side) * -cos(w)
        r = radius[0] + (radius[1] - radius[0]) * t + sag * sin(i * 1.9)
        pts.append((along(s.rig, joints, start + (end - start) * t) + out * r + down * .006 * sin(i * .83), (width, thick)))
        outs.append(out)
    if loose:
        p = pts[-1][0]
        pts += [(p + Vector((.012, -loose * .5, .010)), (width * .8, thick)), (p + Vector((.006, -loose, .016)), (width * .3, thick * .5))]
        outs += [outs[-1]] * 2
    with s.side(which):
        s.limb(pts, color, chain(*joints, soft=soft), sides=4, front=lambda i: outs[i], crease=30, ao=.8, dirt=1.4)


# ------------------------------------------------------------------------ head
SKULL = [(-.054, .018, .078, .020), (-.044, .042, .112, .034), (-.022, .062, .134, .048), (.005, .086, .138, .064), (.030, .104, .140, .082), (.052, .115, .138, .094),
         (.075, .122, .134, .108), (.100, .132, .130, .124), (.130, .143, .126, .142), (.160, .142, .124, .154), (.195, .134, .124, .162), (.220, .126, .106, .166),
         (.245, .114, .078, .162), (.270, .096, .046, .148), (.292, .070, .012, .122), (.306, .026, -.030, .080)]
ROWS = [-.054, -.044, -.030, -.014, .002, .016, .028, .0370, .0430, .0465, .0535, .0570, .0630, .071, .081, .091, .100, .109, .119, .130, .141, .152, .162, .172,
        .182, .192, .202, .212, .226, .242, .262, .282, .297, .306]
MOUTH = .050            # height of the line between the lips, before it sags at the corners


def goblin_head(s, skin, *, dark, pale, scale=1.0, wide=1.0, jaw=1.0, brow=1.0, nose=1.0, age=.4, tusks=(.050, .038), eyes=("#b87f1e", "#b87f1e"), tooth="#9c8450",
                warts=(), scars=(), mark=None, sides=32, seed=0.0, grime=1.0):
    """The whole face in one skin, with a jaw that opens: heavy brow, sunken eyes, broken hooked nose, a wide mouth full of bad teeth.

    tusks: length of the lower canine on its (left, right). eyes: (left, right), None for a blind one. warts: (x, y, radius).
    scars: ((x, y), (x, y), width) on the front of the face. mark(x, y, z, colour): war paint, in head_space units. Pose ``jaw`` to open the mouth and lids=(120, 0, 0) to shut the eyes.
    """
    w, ex, ey, corner = wide, .054 * wide, .170, .084 * wide
    curve = np.array(spline(SKULL, 6))
    size = [h * k for h, k in zip(HEAD, scale if isinstance(scale, tuple) else (scale,) * 3)]
    home = s.rig["head"]
    s.rig.add("jaw", "head", home + Vector((0, .085 * size[1], -.030 * size[2])))
    sag = lambda x: -.018 * min(1.6, abs(x) / .08) ** 2 + .007 * hill((abs(x),), (.046,), (.014,))       # noqa: E731

    def relief(p, out):
        x, y, z = p
        a, k = abs(x), smoothstep(-.1, .5, out[1])
        q = (a, y)
        d = .0028 * rough((x, y * 1.3, z), .035, seed)
        d += .034 * brow * hill((a, y - .22 * a), (.044 * w, .193), (.038, .0155)) + .014 * brow * hill(q, (0, .192), (.014, .013))       # scowling down to the nose
        d -= .034 * hill(q, (ex, ey), (.027, .016))
        d += .020 * hill(q, (.098 * w, .138), (.030, .015)) - .030 * hill(q, (.092 * w, .092), (.024, .022))         # cheekbone and the hollow under it
        d -= .006 * hill(q, (0, .178), (.020, .0035)) + .005 * hill(q, (.022, .160), (.006, .010))                   # snarl lines across the nose
        d += .012 * hill(q, (0, .070), (.060, .024)) - .009 * hill(q, (.046, .108), (.007, .024))                    # muzzle, and the fold beside the nose
        d += .026 * jaw * hill(q, (0, -.022), (.034, .020)) + .022 * (jaw - 1) * hill(q, (.080, .0), (.030, .040))
        d += .007 * hill(q, (0, .064), (corner, .006)) + .008 * hill(q, (0, .035), (corner * .8, .007))                # lips
        d -= .014 * hill(q, (.116, .222), (.026, .026))                                                                # temples
        d -= .0065 * age * sum(hill(q, (0, .222 + .017 * i), (.075, .0050)) for i in range(3))
        d -= .008 * age * (hill(q, (ex, ey - .034), (.026, .005)) + hill(q, (.070, .070), (.007, .030)))
        d -= .070 * (1 - smoothstep(corner * .80, corner, a)) * (abs(y - MOUTH) < .005) * k
        # The nose: a hump where it was broken, a kink to one side, a tip that droops over the lip.
        ridge = np.interp(y, (.080, .090, .100, .112, .130, .148, .164, .180, .196, .212), (0, .036, .074, .078, .055, .042, .049, .030, .008, 0)) * nose
        bent = x + .004 - .011 * hill((y,), (.150,), (.020,))
        n = float(ridge) * exp(-(bent / (.0125 + .009 * smoothstep(.145, .105, y))) ** 2) + .020 * nose * hill(q, (.025, .102), (.010, .010))
        n -= .012 * hill(q, (.017, .092), (.006, .005))
        return (x + out[0] * d * k, y + sag(x) * exp(-((y - MOUTH) / .05) ** 2) * k - .42 * n * k * smoothstep(.150, .100, y), z + out[1] * d * k + n * k)

    def on(x, y, back=0.0):
        """Where the skin is at x, y on the front of the face, and ``back`` metres behind that."""
        rx, front = (float(np.interp(y, curve[:, 0], curve[:, i])) for i in (1, 2))
        z = front * max(0.0, 1 - (abs(x) / (rx * w)) ** 2.2) ** (1 / 2.2)
        n = hypot(x / (rx * w) ** 2, z / front ** 2)
        o = (x / (rx * w) ** 2 / n, z / front ** 2 / n)
        px, py, pz = relief((x, y, z), o)
        return Vector((px - o[0] * back, py, pz - o[1] * back))

    def hinge(p):
        x, y, z = ((a - b) / c for a, b, c in zip(p, home, size))
        soft = .002 + .055 * smoothstep(corner * .90, corner * 1.6, abs(x))
        m = MOUTH + sag(x)
        return "head", "jaw", (1 - smoothstep(m - soft, m + soft, y)) * smoothstep(-.08, -.01, z)
    blotched = hide_paint(dark, pale, seed, back=.75, blotch=.5, spots="#5a3a2a")

    def paint(p, c):
        x, y, z = p
        a = abs(x)
        c = blotched((x * .8, y * .8, z * .8 - .02), c)
        if z < -.02:
            return c
        y -= sag(x) * exp(-((y - MOUTH) / .05) ** 2)
        q = (a, y)
        c = mix(c, dark, .75 * smoothstep(.215, .285, y))
        c = tint(c, 1 - .62 * hill(q, (ex, ey), (.034, .021)) - .30 * age * hill(q, (ex, ey - .034), (.028, .007)) - .35 * hill(q, (.046, .108), (.008, .026)))
        c = mix(c, "#7d4a34", .55 * hill(q, (0, .094), (.034, .022)) * smoothstep(.115, .150, z) + .22 * hill(q, (.096 * w, .134), (.026, .018)))
        c = mix(c, "#3a2620", .85 * hill(q, (0, MOUTH), (corner * 1.05, .013)) ** .8 * smoothstep(corner * 1.25, corner * .9, a))
        c = tint(c, 1 - .35 * grime * hill(q, (0, .012), (.060, .024)) * (.6 + .5 * rough(p, .03, seed)))                    # drool and old dinners
        for cut in scars:
            c = mix(c, "#b99a86", .9 * line((x, p[1]), *cut))
        if a < corner * .97 and abs(y - MOUTH) < .0062:
            c = GULLET
        return mark(x, p[1], z, c) if mark else c
    with head_space(s, scale):
        loft(s, [(y, rx * w, f, b) for y, rx, f, b in SKULL], ROWS, skin, hinge, relief, sides=sides, face=.50, paint=paint, dirt=.7, edge=.7, crease=130)
        # Teeth: none straight, none the same, some missing.
        for i, x in enumerate((-.070, -.054, -.041, -.026, -.012, .003, .017, .031, .046, .060, .072)):
            if i in (3, 9):
                continue
            ln = (.018, .030, .024, 0, .021, .025, .017, .023, .034, 0, .017)[i]
            a = on(x * w, .0625, .013)
            spike(s, a + Vector((0, .006, 0)), a + Vector((.004 * sin(i * 2.7), -.008 - ln, .003 + .003 * cos(i * 4.1))), .0085 + .0015 * sin(i * 3.3), tint(M.bone(tooth), .80 + .25 * sin(i * 1.7) ** 2),
                  "head", sides=5, blunt=.8 if i in (4, 6) else .12, ao=.5, dirt=.8)
        for i, x in enumerate((-.062, -.036, -.022, -.007, .008, .024, .038, .063)):
            if i == 4:
                continue
            tusk = {0: tusks[1], 7: tusks[0]}.get(i, 0)
            ln = tusk or (.016, .019, .014, .021, 0, .016, .020)[i]
            a = on(x * w, .0375, .013 if not tusk else .007)
            spike(s, a - Vector((0, .008, 0)), a + Vector((.10 * tusk * (1 if x > 0 else -1) + .003 * sin(i * 2.1), .006 + ln, .004 + .15 * tusk)), .0078 + .10 * tusk, tint(M.bone(tooth), .85 + .2 * sin(i * 2.9) ** 2),
                  "jaw", sides=7 if tusk else 5, blunt=.55 if tusk and tusk == min(tusks) else .15, bend=((.05 if x > 0 else -.05) * tusk, 0, .12 * tusk), ao=.5, dirt=.8)
        orb(s, (0, .038, .070), (.050, .010, .050), M.skin("#5c2c2a"), "jaw", rows=4)
        # Eyes: small, deep under the brow, a slit for a pupil.
        r = .0165
        s.rig.add("lids", "head", home + Vector((0, ey * size[1], (on(ex, ey).z + .004) * size[2])))
        for k, eye in zip((1, -1), eyes):
            c = Vector((ex * k, ey, on(ex * k, ey).z + .004))
            orb(s, c, r, M.plain(eye or "#8f8f84"), "head", sides=8, rows=5, glow=.35 if eye else 0, ao=.25, dirt=0)
            if eye:
                orb(s, c + Vector((-.001 * k, -.001, r * .82)), (.0030, .0100, .0046), HOLLOW, "head", sides=6, rows=4, ao=0, dirt=0)
            inner, outer = ex * k - .026 * k, ex * k + .027 * k
            s.limb([((inner, ey - .003, c.z + .012), .005), ((ex * k - .010 * k, ey + .004, c.z + .0165), .0080), ((ex * k + .010 * k, ey + .011, c.z + .0140), .0080), ((outer, ey + .011, c.z - .002), .005)],
                   tint(dark, .62), "head", sides=6, dirt=.4)
            s.limb([((inner, ey - .008, c.z + .012), .004), ((ex * k, ey - .0125, c.z + .0145), .0064), ((outer, ey + .002, c.z - .002), .004)], tint(skin, .50), "head", sides=6, dirt=.4)
            with s.at(c, rot=(-120, 0, 0)), s.at(rot=(90, 0, 0)):
                s.body([((r + .003) * sin(a), (r + .003) * cos(a), (r + .003) * cos(a)) for a in (0, .5, 1.0, 1.5)], tint(dark, .8), "lids", sides=8, crease=70, ao=.3)
        for (x0, y0), (x1, y1), wide in scars:      # the seam it healed with
            s.limb([(on(x0 + (x1 - x0) * k + .003 * sin(k * 9), y0 + (y1 - y0) * k, .0006), (wide * w, .0042)) for k, w in ((0, .25), (.25, .8), (.5, .6), (.75, .85), (1, .2))],
                   M.skin("#a98a78"), hinge, sides=4, ao=.5, dirt=.6)
        for i, (x, y, size_) in enumerate(warts):
            orb(s, on(x, y), size_, mix(skin, (dark, "#6b4030")[i % 2], .55), "head", sides=5, rows=3, dirt=.6)


def ear(s, which, skin, inner, points, *, scale=1.0, chord=.13, cup=.040, stiff=.55, bites=(), seed=0.0):
    """One long leathery ear that swings. points: root, middle and tip of a LEFT ear in head_space units.
    Make the left ear first: the right one borrows its joints for the weights. bites: (+1 upper or -1 lower edge, how far along 0..1, how long, how deep 0..1), torn out in old fights."""
    rig, k = s.rig, 1 if which == "L" else -1
    size = Vector(HEAD) * scale
    w = [rig["head"] + Vector((p[0] * k * size[0], p[1] * size[1], p[2] * size[2])) for p in points]
    rig.dangle("ear." + which, "head", w[:2], stiff=stiff, drag=.35, limit=(-40, 40), damp=.80)
    rig.dangle("tip." + which, "ear." + which, w[1:], stiff=stiff * .75, drag=.45, limit=(-55, 55), damp=.84)
    path = spline(points, 10)

    def shell(u, v, grow=1.0, ahead=0.0):
        c = [float(np.interp(v * (len(path) - 1), range(len(path)), path[:, i])) for i in range(3)]
        h = float(np.interp(v, (0, .10, .28, .55, .80, 1), (.46, .80, 1.0, .72, .36, .04))) * chord * grow
        e = (u - .5) * 2
        reach = 1 - .22 * ragged(v, 6, seed + (e > 0)) * smoothstep(.5, 1, abs(e))
        for edge, at, long, deep in bites:
            if e * edge > 0:
                reach *= 1 - deep * exp(-((v - at) / long) ** 4)
        return (c[0], c[1] + h * (.55 * e * reach - .05), c[2] + cup * (h / chord) * (abs(e * reach) ** 1.7 - .35) + ahead + .006 * rough((e, v * 4, seed), .7))
    bones = chain("head", "ear.L", "tip.L", soft=.035)
    with s.side(which), head_space(s, scale):
        s.sheet(shell, 5, 12, .011, skin, bones, crease=75, ao=.6, paint=lambda p, c: tint(mix(c, inner, .25), .95 + .25 * rough(p, .05, seed)))
        s.sheet(lambda u, v: shell(u, .04 + .84 * v, .74, .008), 4, 7, .004, inner, bones, crease=75, ao=.6, paint=lambda p, c: tint(c, .85 + .35 * rough(p, .04, seed + 2)))
        for u0, u1, v0, v1 in ((.50, .50, .06, .86), (.52, .74, .18, .60), (.48, .27, .22, .66)):        # gristle and veins
            s.limb([(shell(u0 + (u1 - u0) * t + .03 * sin(t * 7 + seed), v0 + (v1 - v0) * t, .80, .0115), .0062 * (1 - .75 * t)) for t in (0, .25, .5, .75, 1)], tint(inner, .60), bones, sides=4,
                   crease=70, ao=.4)


# ----------------------------------------------------------------------- limbs
SHOULDER_ARM = ("shoulder.L", *ARM)      # places on it: 1 the shoulder, 2 the elbow, 3 the wrist
ARM_LUMPS = [(80, 1.12, 75, .17, .30), (10, 1.48, 42, .20, .32), (185, 1.40, 45, .22, .24), (182, 2.0, 38, .06, .42), (0, 1.98, 40, .09, -.14), (70, 2.20, 50, .20, .32), (300, 2.25, 45, .22, .20),
             (18, 2.72, 16, .22, .22), (342, 2.72, 16, .22, .22), (90, 2.93, 40, .05, .25)]      # deltoid, biceps, triceps, elbow, forearm, cords of the wrist
LEG_LUMPS = [(25, .42, 55, .26, .22), (335, .60, 40, .22, .16), (180, .45, 60, .28, .14), (0, 1.0, 42, .075, .36), (180, 1.0, 50, .10, -.16), (195, 1.27, 45, .17, .46), (160, 1.36, 35, .18, .24),
             (352, 1.45, 16, .30, .18), (180, 1.80, 18, .16, .30)]       # thigh, hamstring, kneecap, calf, shin bone, tendon


def wrist(s, color, radius):
    """Joins the arm to ``body.hand``: turns with the fist, about the end of the forearm."""
    a, b = s.rig["hand.L"], s.rig.grip("L")
    with s.side("LR"):
        s.limb([(a - s.rig.arm_dir * radius * .5, radius * .96), (a.lerp(b, .35), radius * 1.04), (a.lerp(b, .85), radius * .95)], color, "hand.L", sides=6, crease=100)


def foot(s, skin, claw, *, length=.23, width=.050, toes=4, ankle=.034, **kw):
    """A long bare foot: heel, high instep, knuckled toes that grip the ground, cracked claws."""
    f, g = s.rig["foot.L"], s.rig.ground
    with s.side("LR"):
        s.limb([((f.x, g + .030, f.z - .062), (width * .52, .024)), ((f.x, g + .042, f.z - .042), (width * .74, .040)), ((f.x, g + .058, f.z - .006), (width * .78, .052)),
                ((f.x + .002, g + .050, f.z + length * .22), (width * .84, .040)), ((f.x + .005, g + .032, f.z + length * .42), (width * 1.06, .028)),
                ((f.x + .006, g + .024, f.z + length * .54), (width * .98, .020))], skin, "foot.L", sides=10, square=2.3, front=(0, 1, 0), crease=70, **kw)
        for x in (-1, 1):
            orb(s, (f.x + ankle * .85 * x, g + .088, f.z - .004), (.013, .015, .016), skin, "foot.L", sides=6, rows=4)
        for i in range(toes):
            e = (i / (toes - 1) - .5) * 2
            big = 1.25 if i == 0 else 1.0 - .08 * i
            x, z = f.x + .006 + e * width * .82, f.z + length * (.50 - .04 * e * e - .03 * e)
            tip = Vector((x + e * .018, g + .014, z + length * .30 * big ** .5))
            s.limb([((x - e * .004, g + .034, z - .020), .014 * big), ((x + e * .006, g + .037, z + length * .11), .0155 * big), ((x + e * .014, g + .025, z + length * .21), .0155 * big), (tip, .0105 * big)],
                   skin, "foot.L", sides=5, crease=70, **kw)
            spike(s, tip + Vector((0, .006, -.008)), tip + Vector((e * .008, -.010, .030 * big)), .0085 * big, claw, "foot.L", bend=(0, .008, 0), sides=4, blunt=.5 * (i == 2))


# ------------------------------------------------------------------------ gear
def chopper(s, rows, thick, iron, edge, *, bevel=.34, nicks=.012, step=.020, dent=(.0016, .05), paint=None, seed=0.0):
    """A slab of beaten iron in ``held`` space with one ground edge. rows: (distance from the fist, back, edge) in metres; put two rows
    close together for a step. nicks: metres bitten out of the edge."""
    zs = sorted({r[0] for r in rows} | set(np.arange(rows[0][0], rows[-1][0], step)))
    t, back, edge_ = np.array(rows).T
    verts, faces, which = [], [], []
    for z in zs:
        b, e = float(np.interp(z, t, back)), float(np.interp(z, t, edge_))
        wide = b + e
        e -= nicks * max(0.0, rough((z * 26, seed, 1.7), 1.0) - .05) * 1.6
        b -= nicks * .35 * max(0.0, rough((z * 17, seed + 5, .4), 1.0))
        h = thick / 2
        for x, y in ((h * .7, b), (h, b - .10 * wide), (h, b - .42 * wide), (h * .92, -e + bevel * wide * .6), (0, -e), (-h * .92, -e + bevel * wide * .6), (-h, b - .42 * wide), (-h, b - .10 * wide), (-h * .7, b)):
            verts.append((x, y, z))
    n = 9
    for i in range(len(zs) - 1):
        for k in range(n):
            faces.append((n * i + k, n * i + (k + 1) % n, n * i + n + (k + 1) % n, n * i + n + k))
            which.append(int(k in (3, 4)))
    faces += [tuple(range(n)), tuple(range(len(verts) - n, len(verts)))]
    s.solid(verts, faces, [iron, edge], "hand.L", face_colors=which + [0, 0], crease=20, dent=dent, paint=paint, edge=.8)


def scrap_plate(s, bone, color, *, reach=(-.075, .110), size=.074, spread=98, drop=.060, torn=.16, seed=4, nu=11, nv=6, thick=.008, rivets=(), studs="#8d8880", **kw):
    """Somebody else's armour bent over a shoulder, in ``pad`` space: x runs out along the shoulder, y up. Returns its surface fn(u, v)."""
    def plate(u, v):
        a = radians(spread * (2 * u - 1))
        v = .06 * ragged(u, 5, seed) + v * (1 - .06 * ragged(u, 5, seed) - torn * ragged(u, 6, seed + 5))
        r = size * (1 + .16 * sin(v * 3.0) - .13 * v)
        return (reach[0] + (reach[1] - reach[0]) * v, size * .16 + r * cos(a) * 1.02 - drop * v ** 2.2, r * 1.12 * sin(a))
    s.sheet(plate, nu, nv, thick, color, bone, **{"dent": (min(.0068, .09 * size), .055), "dirt": 1.7, "crease": 40, **kw})
    for u, v in rivets:
        x, y, z = plate(u, v)
        k = size / .074
        orb(s, (x * 1.01, y + .004 * k, z * 1.04), (.007 * k, .006 * k, .007 * k), M.metal(studs), bone, sides=5, rows=3)
    return plate


def tie(s, plate, v, radius, color, bone, *, under=-.074):
    """Cord over a ``scrap_plate`` and back through the armpit."""
    loop = [Vector(plate(u, v)) * 1.04 + Vector((.004 * sin(u * 9), .003, 0)) for u in (.0, .15, .3, .45, .6, .75, .9, 1.0)]
    s.tube(loop + [Vector((loop[0].x * .8, under, -under * .27)), Vector((loop[0].x * .8, under, under * .27))], radius, color, bone, per=1, sides=5)


def skull(s, bone, *, color=BONE, jaw=False, sides=14, rows=13):
    """An old skull, about 2 tall and facing +Z: shrink it with ``s.at(scale=...)``."""
    def relief(p, out):
        x, y, z = p
        a, k = abs(x), smoothstep(-.1, .5, out[1])
        d = .10 * hill((a, y), (.30, .42), (.26, .10)) - .34 * hill((a, y), (.27, .16), (.17, .16)) + .12 * hill((a, y), (.46, -.10), (.16, .10))
        d += .05 * hill((a, y), (0, -.40), (.4, .14)) - .22 * hill((a, y), (0, -.12), (.09, .14)) - .16 * hill((a, y), (.52, -.40), (.16, .18))
        d = d * k + .03 * rough(p, .5)
        return (x + out[0] * d, y, z + out[1] * d)

    def paint(p, c):
        q = (abs(p[0]), p[1])
        dark = max(hill(q, (.27, .16), (.15, .14)), hill(q, (0, -.14), (.085, .13))) * (p[2] > .1)
        return mix(tint(c, .92 + .18 * rough(p, .35)), HOLLOW, min(1, 1.35 * dark))
    loft(s, [(-.62, .30, .56, .02), (-.40, .36, .62, .18), (-.15, .50, .62, .52), (.12, .60, .60, .76), (.42, .64, .62, .84), (.70, .54, .50, .72), (.90, .30, .26, .44), (.98, .04, .03, .06)],
         rows, color, bone, relief, sides=sides, face=.35, paint=paint, dirt=1.2)
    for i in range(7 if rows > 9 else 0):
        a = radians(-54 + 18 * i)
        if i != 4:
            s.box((.34 * sin(a), -.68 - .02 * (i % 2), .56 * cos(a) - .02), (.088, .15, .07), tint(color, .85), bone, rot=(0, degrees(a), 0), bevel=0, taper=(1.1, 1))
    if jaw:
        s.limb([((-.44, -.35, .02), (.05, .10)), ((-.42, -.82, .16), (.05, .11)), ((-.22, -1.0, .50), (.05, .10)), ((0, -1.02, .60), (.05, .10)), ((.22, -1.0, .50), (.05, .10)), ((.42, -.82, .16), (.05, .11)),
                ((.44, -.35, .02), (.05, .10))], tint(color, .9), bone, sides=6, front=(0, 1, 0))


# ---------------------------------------------------------------------- posing
def shoulder_pads(rig):
    """Joints for shoulder armour that rides on the body and only half follows the arm (see ``pose``)."""
    for side in "LR":
        rig.add("pad." + side, "chest", rig["arm." + side])

def pose(base, **kw):
    """Key pose written in the character's own frame (x out, y up, z ahead) however far the back is bent.

    hand_L/R, point_L/R, knuckle_L/R, bend_L/R stand in for arm, aim, edge and elbow; look=(pitch, yaw, roll)
    turns the face. Everything else is an ordinary pose key. Returns a complete pose.
    """
    names = {"hand_": "arm_", "point_": "aim_", "knuckle_": "edge_", "bend_": "elbow_"}
    q = {**BASE, **base, **{k: v for k, v in kw.items() if k != "look" and k[:-1] not in names}}
    back = turn(*q["hips_r"]) @ turn(*q["spine"]) @ turn(*q["chest"])
    for key, v in kw.items():
        if key[:-1] in names:
            k = 1 if key[-1] == "L" else -1
            p = back.transposed() @ Vector((v[0] * k, v[1], v[2]))
            q[names[key[:-1]] + key[-1]] = (p.x * k, p.y, p.z)
    if "look" in kw:
        e = ((back @ turn(*q["neck"])).transposed() @ turn(*kw["look"])).to_euler("ZXY")
        q["head"] = tuple(degrees(v) for v in e)
    for side, k in (("L", 1), ("R", -1)):
        out, up, ahead = q["arm_" + side]
        lift = max(0.0, degrees(atan2(up, hypot(out, ahead))) + 45)
        q["pad." + side] = (-22 * ahead, 0, k * .42 * lift)
    q["pole"] = (-.55 * max(0.0, q["hips_r"][0] + q["spine"][0] + q["chest"][0] - 15), 0, 0)     # a banner on the back stays off the head
    if "pole" in kw:
        q["pole"] = kw["pole"]
    return q


def grounded(rig, clip, sole):
    """Lift each foot just enough that no point of ``sole`` (left foot, sculpt space) goes under the grass."""
    def posed(t):
        q = dict(clip.pose(t))
        p = solve(rig, q)
        for side, k in (("L", 1), ("R", -1)):
            home = rig["foot." + side]
            low = min(p.world_pos("foot." + side, Vector((x * k, y, z)) - home).y for x, y, z in sole)
            if low < 0:
                f = q["foot_" + side]
                q["foot_" + side] = (f[0], f[1] - low, f[2])
        return q
    return Clip(clip.seconds, posed, clip.loop, clip.impact, clip.travel)


def lie_down(s, clip, start, *, skip=()):
    """From ``start`` on, keep the fallen body resting on the grass. skip: joints that may sink a little (ears, cloth)."""
    rig = s.rig
    pos = np.concatenate([p["pos"] for p in s.parts])
    skin = [w for p in s.parts for w in p["skin"]]
    names = [a if w < .5 else b for a, b, w in skin]
    groups = {n: pos[[i for i, m in enumerate(names) if m == n]] for n in set(names) if not n.startswith(tuple(skip) or ("-",))}

    def posed(t):
        q = dict(clip.pose(t))
        p = solve(rig, q)
        low = 9.0
        for n, pts in groups.items():
            m = np.array(p.world_rot(n).to_matrix())
            low = min(low, float((pts - np.array(rig[n])).dot(m[1]).min()) + p.world_pos(n).y)
        k = smoothstep(start - .15, start, t)
        x, y, z = q["root"]
        q["root"] = (x, y - low * k + max(0.0, -low) * (1 - k), z)
        return q
    return Clip(clip.seconds, posed, clip.loop, clip.impact, clip.travel)


def layer(clip, extra):
    """Add small motion on top of a clip. extra(t) -> {pose key: offset}."""
    def posed(t):
        q = dict(clip.pose(t))
        for k, v in extra(t).items():
            old = q.get(k, 0.0 if isinstance(v, (int, float)) else (0, 0, 0))
            q[k] = old + v if isinstance(v, (int, float)) else tuple(a + b for a, b in zip(old, v))
        return q
    return Clip(clip.seconds, posed, clip.loop, clip.impact, clip.travel)


def pulse(t, start, end):
    """0 outside the window, a smooth 0-1-0 hill inside it."""
    return sin(pi * (t - start) / (end - start)) ** 2 if start < t < end else 0.0
