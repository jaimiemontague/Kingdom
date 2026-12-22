"""Shared tailoring for the hooded heroes (ranger and rogue): shaped hoods, shadowed faces, scarves, cloaks and straps."""
from math import cos, pi, radians, sin

import numpy as np
from mathutils import Vector

from body import ARM, along, head_space
from kit import mix, smoothstep, spline, tint, turn
from rig import chain, solve

SPINE = ("hips", "spine", "chest")


# ------------------------------------------------------------------------ cloth
def cloth(s, fn, nu, nv, thickness, colors, bone, *, pick=None, lining=None, inside=(0, 0, 0), closed=False, **kw):
    """Like ``Sculpt.sheet`` with a lining colour on the inner face, and ``closed`` to join u=1 back to u=0.

    inside: any point on the inner side, so the lining ends up on the right face.
    """
    colors = colors if isinstance(colors, list) else [colors]
    pick = pick or (lambda u, v: 0)
    w = nu if closed else nu + 1
    p = np.array([[tuple(fn(i / nu, j / nv)) for i in range(w)] for j in range(nv + 1)], float)
    du = np.roll(p, -1, 1) - np.roll(p, 1, 1) if closed else np.gradient(p, axis=1)
    n = np.cross(du, np.gradient(p, axis=0))
    n /= np.maximum(1e-9, np.linalg.norm(n, axis=2, keepdims=True))
    if np.sum(n * (p - np.array(inside, float))) < 0:
        n = -n
    v = np.concatenate([(p + n * thickness / 2).reshape(-1, 3), (p - n * thickness / 2).reshape(-1, 3)])
    o, back = w * (nv + 1), len(colors)
    f, fc = [], []
    for j in range(nv):
        for i in range(nu):
            k = (i + 1) % w
            a, b, c, d = j * w + i, j * w + k, (j + 1) * w + k, (j + 1) * w + i
            tone = pick((i + .5) / nu, (j + .5) / nv)
            f += [(a, b, c, d), (o + d, o + c, o + b, o + a)]
            fc += [tone, back if lining else tone]
    for row in (0, nv):
        for i in range(nu):
            a, b = row * w + i, row * w + (i + 1) % w
            f.append((a, b, o + b, o + a))
            fc.append(pick((i + .5) / nu, .001 if row == 0 else .999))
    for col in () if closed else (0, nu):
        for j in range(nv):
            a, b = j * w + col, (j + 1) * w + col
            f.append((a, b, o + b, o + a))
            fc.append(pick(.001 if col == 0 else .999, (j + .5) / nv))
    s.solid(v, f, colors + ([lining] if lining else []), bone, face_colors=fc, **{"crease": 42, **kw})


def cord(s, points, radius, color, bone, *, sides=6, closed=False, **kw):
    """A rolled hem, seam or lace through points. radius: r or (width, thickness)."""
    pts = [Vector(p) for p in points]
    if closed:
        pts = pts + pts[:2]
    s.limb([(p, radius) for p in pts], color, bone, sides=sides, **kw)


def cross_stitch(s, fn, spots, color, bone, *, size=(.024, .016), thick=.0045):
    """X stitches. fn(u, v) -> surface point; spots: [(u, v, du, dv, outward normal), ...]."""
    for u, v, du, dv, out in spots:
        n = Vector(out).normalized() * thick
        for k in (-1, 1):
            a, b = Vector(fn(u - du, v - dv * k)) + n, Vector(fn(u + du, v + dv * k)) + n
            s.limb([(a, thick), ((a + b) / 2 + n * 1.2, thick * 1.2), (b, thick)], color, bone, sides=4)


# ------------------------------------------------------------------- hood and face
def hood_surface(rows, *, narrow=.80, peak=.03, fold=.030, folds=2.4, per=2):
    """fn(u, v) for ``cloth``: arches from the face opening (v=0) to the back tip (v=1).

    row = (crown_y, crown_z, chin_y, chin_z, half_width, cheeks): cheeks pushes the sides back (-) or forward (+).
    fold and folds: depth and number of the creases that sweep from the crown down to the throat.
    """
    grid = spline(rows, per)

    def surface(u, v):
        x = v * (len(grid) - 1)
        i = min(int(x), len(grid) - 2)
        cy, cz, by, bz, w, cheek = grid[i] + (grid[i + 1] - grid[i]) * (x - i)
        t = (u - .5) * 2
        close = narrow + (1 - narrow) * smoothstep(.40, .70, v)       # the two halves join down the back
        a = pi * close * abs(t)
        g = (1 - cos(a)) / (1 - cos(pi * close))
        wave = sin(2 * pi * (folds * v - .55 * abs(t) + (.12 if t < 0 else 0)))
        crease = 1 + fold * smoothstep(.0, .16, v) * (1 - smoothstep(.75, 1, v)) * smoothstep(.10, .55, abs(t)) * (wave - .4 * abs(wave))
        lift = peak * max(0.0, 1 - abs(t) / .30) ** 1.6 * (1 - .6 * v)
        return (w * sin(a) * crease * (1 if t >= 0 else -1), cy + (by - cy) * g * crease + lift, cz + (bz - cz) * g + cheek * sin(pi * g))
    return surface


def hood(s, rows, color, *, trim=None, lining="#1b1410", rim=.011, scale=1.0, nu=18, nv=13, thickness=.018, pick=None, band=.0, **shape):
    """A tailored cloth hood with a rolled rim. Returns its surface so stitches can follow it."""
    fn = hood_surface(rows, **shape)
    with head_space(s, scale):
        cloth(s, fn, nu, nv, thickness, [color, trim or color, mix(color, "#000000", .22)], "head", lining=lining, inside=(0, .14, 0), crease=30,
              fade=(.80, 1.08), pick=pick or (lambda u, v: 1 if v < band else 0))
        cord(s, [fn(i / 20, 0) for i in range(21)], (rim, rim * 1.5), trim or color, "head", sides=6, crease=70)
    return fn


def creases(s, fn, paths, color, bone, *, width=.022, height=.020, per=2):
    """Raised cloth folds lying on a surface. path = [(u, v), ...], thickest in the middle, melting in at both ends."""
    for path in paths:
        pts = [Vector(fn(u, v)) for u, v in spline(path, per)]
        n = len(pts) - 1
        out = [Vector(fn(u + .01, v)) - Vector(fn(u - .01, v)) for u, v in spline(path, per)]
        rise = [o.cross(Vector(fn(u, v + .01)) - Vector(fn(u, v - .01))).normalized() for o, (u, v) in zip(out, spline(path, per))]
        s.limb([(p, (width * sin(pi * (i + .4) / (n + .8)) ** .7, height * sin(pi * (i + .4) / (n + .8)) ** .7)) for i, p in enumerate(pts)],
               color, bone, sides=5, front=lambda i: rise[i], crease=75)


def hood_creases(s, fn, color):
    """Three folds down each side of a hood, from the crown towards the throat."""
    folds = [(.16, .62), (.26, .46), (.36, .30), (.45, .20)], [(.19, .35), (.29, .25), (.38, .17)], [(.24, .74), (.34, .60), (.44, .42)]
    creases(s, fn, [[(.5 + k * u, v) for u, v in path] for k in (-1, 1) for path in folds], color, "head")


def back_seam(s, points, color):
    """The flat gathered seam that closes a hood below its point (head space)."""
    wide = [.006, *[.020] * (len(points) - 2), .010]
    s.limb([(p, (w, .011 if w > .01 else .004)) for p, w in zip(points, wide)], color, "head", sides=6, front=(0, .3, -1), crease=70)


def shaded_face(s, skin, mask, *, eyes="#f0a03a", brow="#120d0a", scale=1.0, mask_folds=4, slant=.004):
    """A face lost in the shadow of a hood: dark skin tones, narrow lit eyes, and a wrapped cloth mask."""
    with head_space(s, scale):
        s.body([(-.03, .060, .060), (.03, .098, (.108, .10)), (.09, .116, (.122, .12)), (.15, .122, (.124, .13)), (.20, .124, (.120, .13)),
                (.26, .112, (.100, .12)), (.32, .060, .070)], skin, "head", sides=14, ao=.8)
        s.limb([((0, .186, .112), (.012, .010)), ((0, .150, .126), (.016, .014)), ((0, .118, .136), (.020, .016))], tint(skin, 1.15), "head", sides=6)
        for k in (-1, 1):
            s.limb([((.020 * k, .190, .123), (.007, .008)), ((.052 * k, .198 + slant, .120), (.009, .010)), ((.092 * k, .194 + slant, .097), (.005, .006))],
                   brow, "head", sides=6)
            s.limb([((.028 * k, .164, .119), (.003, .004)), ((.047 * k, .167 + slant * .4, .121), (.0085, .006)), ((.070 * k, .170 + slant, .109), (.003, .004))],
                   eyes, "head", sides=6, glow=.75, ao=0)
        # Mask: a cloth pulled over the nose, with creases running to the ears.
        s.body([(-.045, .066, (.070, .07)), (.00, .104, (.122, .10)), (.05, .124, (.146, .12)), (.095, .130, (.158, .12)), (.130, .131, (.150, .12)),
                (.144, .126, (.134, .11))],
               mask, "head", sides=16, shape=lambda a, t: 1 + .022 * cos(a * mask_folds * 2) * sin(pi * t) + .05 * max(0, cos(a)) ** 12, crease=30)


def scarf(s, color, wraps, *, bone=None, sides=8, steps=18):
    """Soft rolls of cloth around the neck.

    wrap = (rx, front_z, back_z, y_front, y_back, height, thickness, swirl) ; swirl slides the thick part around.
    """
    bone = bone or "chest"
    for i, (rx, front, back, yf, yb, high, thick, swirl) in enumerate(wraps):
        pts = []
        for k in range(steps):
            a = 2 * pi * k / steps
            z = cos(a) * (front if cos(a) > 0 else back)
            y = yb + (yf - yb) * (.5 + .5 * cos(a)) ** 1.6
            g = 1 + .20 * cos(a + swirl) + .10 * cos(3 * a + swirl * 2)
            pts.append(((rx * sin(a), y, z), (high * g, thick * (1 + .12 * cos(5 * a + i)))))
        pts += pts[:2]
        s.limb(pts, color if not isinstance(color, list) else color[i % len(color)], bone, sides=sides,
               front=lambda n: (sin(2 * pi * (n % steps) / steps), .15, cos(2 * pi * (n % steps) / steps)), crease=50)


def shoulder_bone(inner=.12, outer=.25, most=.80):
    """Weights for cloth lying over the shoulders: chest in the middle, following each upper arm further out."""
    def weights(p):
        return "chest", "arm.L" if p[0] >= 0 else "arm.R", most * smoothstep(inner, outer, abs(p[0]))
    return weights


def shawl(s, color, *, hem, radius, top=1.375, neck=(.10, .10), trim=None, folds=9, depth=.045, nu=32, nv=6, thickness=.014, ragged=0.0,
          band=.86, lining=None, bone=None, pick=None, bulge=.62):
    """Cloth lying over the shoulders. top, hem and radius may follow the angle a: radians, 0 front, +pi/2 its left."""
    def fn(u, v):
        a = 2 * pi * u
        y1, r1 = hem(a), radius(a)
        r0 = 1 / ((sin(a) / neck[0]) ** 2 + (cos(a) / neck[1]) ** 2) ** .5
        y0 = top(a) if callable(top) else top
        t = v ** .92
        r = r0 + (r1 - r0) * (1 - (1 - t) ** 1.9) + .0
        g = 1 + depth * smoothstep(.25, 1, v) * cos(folds * a)
        y = y0 + (y1 - y0) * (t ** (1 / bulge)) + (ragged * abs(((u * nu / 2) % 1) * 2 - 1) if v > .99 else 0)
        return (sin(a) * r * g, y, cos(a) * r * g)
    cloth(s, fn, nu, nv, thickness, [color, trim or color], bone or shoulder_bone(), closed=True, inside=(0, 1.1, 0), lining=lining,
          pick=pick or (lambda u, v: 1 if trim and v > band else 0), fade=(.84, 1.05))
    return fn


def cloak(s, color, *, top, hem, pin, width, back, lining=None, trim=None, folds=5, depth=.032, wrap=.10, joints=4, stiff=.32, drag=1.0,
          prefix="cape", nu=20, nv=10, thickness=.013, band=.055, ragged=None, tone=None, limit=(-5, 62)):
    """A cloak held to the back down to ``pin`` (a height), swinging freely below it.

    width / back: half width and depth behind the spine as (top, hem). ragged(u) lifts the hem in metres.
    """
    r = s.rig
    depth_at = lambda y: -(back[0] + (back[1] - back[0]) * (top - y) / (top - hem))      # noqa: E731
    pts = [(0, pin + (hem - pin) * i / joints, depth_at(pin + (hem - pin) * i / joints)) for i in range(joints + 1)]
    names = r.dangle(prefix, "chest", pts, stiff=stiff, drag=drag, limit=limit)

    def fn(u, v):
        a = (u - .5) * 2
        low = hem + (ragged(u) if ragged else .012 * cos(folds * pi * a))
        y = top + (low - top) * v
        w = width[0] + (width[1] - width[0]) * smoothstep(-.1, 1, v)
        f = smoothstep(.02, .55, v)
        z = depth_at(y) + wrap * abs(a) ** 2.6 * (.55 + .45 * smoothstep(0, .3, v)) * (1.15 - .65 * v)
        z += depth * f * (cos(folds * pi * a) + .35 * cos(2.3 * folds * a + 1))
        return (a * w + .010 * f * sin(folds * pi * a), y, z)
    pal = [color, trim or color, tone or color]

    def pick(u, v):
        if trim and (v > 1 - band or abs(u - .5) > .5 - band * .55):
            return 1
        return 2 if tone and cos(folds * pi * (u - .5) * 2) > .35 and v > .18 else 0
    cloth(s, fn, nu, nv, thickness, pal, chain("chest", *names, soft=.06), pick=pick, lining=lining, inside=(0, 1, 9), fade=(.78, 1.06), ao=.5)
    return fn, names


# ------------------------------------------------------------- fitted leather and straps
class Shell:
    """A torso described by rings (y, half_width, front, back), so straps, laces and studs can sit exactly on it."""

    def __init__(self, rings, square=2.3):
        self.rings, self.square = [tuple(map(float, r)) for r in rings], square

    def at(self, y, deg, lift=0.0):
        """Surface point at height y; deg 0 is the front, 90 its left."""
        rows = self.rings
        k = 0
        while k < len(rows) - 2 and y > rows[k + 1][0]:
            k += 1
        a, b = rows[k], rows[k + 1]
        t = min(1.0, max(0.0, (y - a[0]) / (b[0] - a[0])))
        rx, front, back = (a[i] + (b[i] - a[i]) * t for i in (1, 2, 3))
        x, z = sin(radians(deg)), cos(radians(deg))
        r = (abs(x) ** self.square + abs(z) ** self.square) ** (-1 / self.square)
        return Vector((x * r * (rx + lift), y, z * r * ((front if z >= 0 else back) + lift)))

    def normal(self, y, deg):
        e = self.at(y, deg + 2) - self.at(y, deg - 2)
        return Vector((e.z, 0, -e.x)).normalized() * -1

    def build(self, s, color, bone=None, **kw):
        s.body([(y, w, (f, b)) for y, w, f, b in self.rings], color, bone or chain(*SPINE, soft=.06), square=self.square,
               **{"sides": 16, "fade": (.86, 1.06), **kw})


def strap(s, shell, path, color, *, width=.024, thick=.008, bone=None, per=2, edge=None):
    """A leather strap lying on a Shell. path = [(y, degrees), ...]."""
    row = spline(path, per)
    pts = [shell.at(y, d, thick * .6) for y, d in row]
    out = [shell.normal(y, d) for y, d in row]
    bone = bone or chain(*SPINE, soft=.06)
    s.limb([(p, (width, thick)) for p in pts], color, bone, sides=8, square=6, front=lambda i: out[i], crease=35)
    if edge:
        for k in (-1, 1):
            side = [(pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized().cross(out[i]) * width * .70 * k for i in range(len(pts))]
            s.limb([(p + q + n * thick, .0035) for p, q, n in zip(pts, side, out)], edge, bone, sides=4)
    return pts, out


def on_ring(center, size, deg, roll, lift=.012):
    """Point, normal and running direction on a belt made with ``Sculpt.ring(center, size, rot=(0, 0, roll))``."""
    a, m = radians(deg), turn(0, 0, roll)
    return (Vector(center) + m @ Vector(((size[0] + lift) * sin(a), 0, (size[1] + lift) * cos(a))),
            m @ Vector((sin(a) / size[0], 0, cos(a) / size[1])), m @ Vector((size[0] * cos(a), 0, -size[1] * sin(a))))


def buckle(s, center, normal, along_dir, color, bone, *, size=(.062, .056), bar=.009, tongue="#3a2417"):
    """A square frame buckle. along_dir: the way the strap runs."""
    n, d = Vector(normal).normalized(), Vector(along_dir).normalized()
    side = d.cross(n)
    c = Vector(center) + n * .010
    a, b = d * size[0] / 2, side * size[1] / 2
    corners = [c + a + b, c - a + b, c - a - b, c + a - b]
    for p, q in zip(corners, corners[1:] + corners[:1]):
        e = (q - p).normalized() * bar * .8
        s.limb([(p - e, (bar, bar)), (q + e, (bar, bar))], color, bone, sides=4, front=lambda i: n, crease=20)
    s.limb([(c - a, bar * .8), (c + n * .006, bar * .7), (c + a, bar * .6)], tongue if tongue else color, bone, sides=6)


def fist(s, color, *, which="LR", size=1.1, cuff=None):
    """A gloved hand closed around the grip axis; lighter than ``body.hand``."""
    with s.held(which):
        s.ball((0, .068, 0), (.040, .046, .040), color, "hand.L", sides=8, rows=5)      # keeps the wrist closed however far the hand turns
    with s.held(which), s.at(scale=size):
        s.box((.018, .012, -.002), (.046, .082, .090), color, "hand.L", bevel=.016, crease=60)
        for i in range(4):
            z = -.034 + .0225 * i
            s.limb([((.036, .000, z), .0150), ((.022, -.040, z), .0170), ((-.026, -.034, z), .0155), ((-.036, .006, z), .0115)],
                   color, "hand.L", sides=5, front=(0, 0, 1), crease=60)
        s.limb([((.016, .034, .036), .019), ((-.022, .028, .058), .0175), ((-.044, -.008, .042), .011)], color, "hand.L", sides=6, crease=60)
        if cuff:
            s.limb([((.004, .034, 0), (.040, .040)), ((.002, .066, 0), (.047, .047))], cuff, "hand.L", sides=10, front=(0, 0, 1), cap_color=tint(cuff, .3))


def laced_bracer(s, color, *, lace, trim, start=.30, end=.98, radius=.054, which="LR", studs=None):
    """A flared leather bracer with criss-cross laces (or rows of studs) on its outer face."""
    ln = (s.rig["hand.L"] - s.rig["forearm.L"]).length
    with s.arm_space("forearm.L", which):
        a, b = -ln * start, -ln * end
        rows = [(a, 1.22), (a - .016, 1.24), (a - .018, 1.12), ((a + b) / 2, .98), (b + .018, .88), (b + .016, 1.0), (b, 1.02)]
        s.body([(y, radius * k, radius * k) for y, k in rows], [trim, trim, color, color, trim, trim], "forearm.L", sides=14, crease=32,
               cap_color=tint(color, .3))
        at = lambda t, deg: (sin(radians(deg)) * radius * (1.14 - .24 * t), a + (b - a) * t, cos(radians(deg)) * radius * (1.14 - .24 * t))  # noqa: E731
        for i in range(3):
            t0, t1 = .18 + .21 * i, .18 + .21 * (i + 1)
            for lo, hi in ((36, 84), (84, 36)) if not studs else ():
                p, q = Vector(at(t0, lo)), Vector(at(t1, hi))
                mid = (p + q) / 2
                s.limb([(p, .0050), (mid + Vector((mid.x, 0, mid.z)).normalized() * .007, .0055), (q, .0050)], lace, "forearm.L", sides=4)
            for deg in (35, 85) if studs else ():
                s.ball(at(t0 + .04, deg), .0115, studs, "forearm.L", sides=5, rows=4)


def sleeve(s, color, *, start, end, radius, flare, trim=None, folds=5, depth=.05, which="LR", inside="#1a130f"):
    """A loose sleeve from t=start to t=end along the arm (0 shoulder, 1 elbow, 2 wrist), open at the end."""
    n = 5
    pts = []
    for i in range(n + 1):
        k = i / n
        pts.append((along(s.rig, ARM, start + (end - start) * k), radius + (flare - radius) * k ** 1.5))
    pts.append((along(s.rig, ARM, end + .035), flare * 1.0))
    with s.side(which):
        s.limb(pts, [color] * (n - 1) + [trim or color] * 2, chain(*ARM, soft=.05), sides=14, cap_color=inside, crease=45,
               shape=lambda a, t: 1 + depth * smoothstep(.2, 1, t) * cos(folds * a))


# ----------------------------------------------------------------------------- props
def place(p, joint, where, way, q=None):
    """Put a prop joint at a world position, turned by a world rotation."""
    parent = p.rig.parent[joint]
    base = p.world_rot(parent)
    p.shift[joint] = base.inverted() @ (Vector(where) - p.world_pos(parent)) - (p.rig[joint] - p.rig[parent])
    p.local[joint] = base.inverted() @ way


def toward(rig, pose, **world):
    """Fill in arm and aim keys from directions given in the world (out, up, fwd) instead of the leaning chest's space."""
    turned = solve(rig, pose).world_rot("chest").inverted()
    done = {}
    for key, v in world.items():
        k = -1 if key.endswith("_R") else 1
        c = turned @ Vector((v[0] * k, v[1], v[2]))
        done[key] = (c.x * k, c.y, c.z)
    return {**pose, **done}
