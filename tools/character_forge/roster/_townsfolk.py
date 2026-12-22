"""Shapes and posing helpers shared by the townsfolk: guard, herald and tax collector."""
from math import asin, cos, exp, pi, sin

from mathutils import Matrix, Vector
import numpy as np

from kit import M, Sculpt, ragged, rough, smoothstep, spline, tint
from rig import BASE, FPS, Clip, Poser, chain, skirt, solve


# ------------------------------------------------------------------------ shapes
def disc(s: Sculpt, radii, bulge, pick, palette, bone, *, sides=24, thick=.022, **kw):
    """A round dished shield in the XY plane facing +Z. pick(degrees, ring) colours the front, palette[0] is the back."""
    verts, faces, chosen = [], [], []
    for side in (1, -1):
        for r in radii:
            z = bulge * (1 - (r / radii[-1]) ** 2) + side * thick / 2
            verts += [(r * sin(2 * pi * k / sides), r * cos(2 * pi * k / sides), z) for k in range(sides)]
    n = len(radii)
    for layer in (0, n):
        for i in range(n - 1):
            for k in range(sides):
                j = (k + 1) % sides
                a, b = (layer + i) * sides, (layer + i + 1) * sides
                faces.append((a + k, a + j, b + j, b + k))
                chosen.append(0 if layer else pick(360 * (k + .5) / sides, i))
        faces.append(tuple(range(layer * sides, (layer + 1) * sides)))
        chosen.append(0 if layer else pick(0, 0))
    for k in range(sides):
        j = (k + 1) % sides
        faces.append(((n - 1) * sides + k, (n - 1) * sides + j, (2 * n - 1) * sides + j, (2 * n - 1) * sides + k))
        chosen.append(0)
    s.solid(verts, faces, palette, bone, face_colors=chosen, **kw)


def tabard(s: Sculpt, outline, palette, pick, caps, *, waist, torn=.17, notches=8, seed=4.0, nu=20, nv=17, rumple=.075):
    """Two torn cloths, front and back, open down the sides, and a cap of the same cloth lying over each shoulder.

    outline: [(height, side, front, back), ...] from the hem to the neck. pick(u, y): index into palette, u from his right to his left.
    caps: (left colour, right colour, how far down the arm). Returns (place, bone): place(x, y, out, z=1) is the point
    ``out`` metres proud of the front cloth (z=-1: the back one), so badges and patches can lie on it.
    """
    trunk, hanging = chain("hips", "spine", "chest", soft=.06), skirt()
    ys, *radii = zip(*outline)
    hem, top = ys[0], ys[-1]

    def bone(p):
        return trunk(p) if p[1] > waist else hanging(p)

    def spot(ang, y, z, out=0.0):
        rx, front, back = (float(np.interp(y, ys, r)) + out for r in radii)
        low, pinch = smoothstep(waist, hem, y), exp(-((y - waist) / .07) ** 2)      # the belt gathers it
        fold = 1 + (.060 * low + .012) * cos(5.2 * ang + 1.7 * z) + .040 * low * rough((ang, y, z), .16) + .022 * pinch * cos(17 * ang + z) \
            + rumple * rough((ang * .19, y * .8 + .14 * ang, z), .10) * smoothstep(top, top - .12, y) * (1 - .9 * pinch) * (1 - .5 * low)
        return Vector((rx * sin(ang) * fold, y, z * (front if z > 0 else back) * cos(ang) * fold))

    for z in (1, -1):
        def cloth(u, v, z=z):
            a, y = (u - .5) * 2, top + (hem - top) * v
            low = smoothstep(waist, hem, y)
            p = spot(a * (1.16 + .12 * low + .05 * z * rough((y, z, 1), .2)), y, z)
            p.y += torn * ragged(u, notches, seed + z) * smoothstep(.74, 1, v) + .012 * abs(a) * low
            return tuple(p)
        s.sheet(cloth, nu, nv, .009, palette, bone, colors=lambda u, v: pick(u, top + (hem - top) * v), fade=(.80, 1.05), dirt=1.4, dent=(.005, .15), ao=.65, edge=.35)
        cull(s, len(s.parts) - 1, lambda p, n: p[1] > hem + .16 and p[0] * n[0] + p[2] * n[2] < 0)

    o, down = s.rig["arm.L"], s.rig.arm_dir
    out = Vector((-down.y, down.x, 0))
    ways = [((o.x * .40, o.y - .028, 0), (0, 1, 0), .086), ((o.x * .775, o.y - .028, 0), (.22, .97, 0), .082), (o + Vector((.002, -.007, 0)), (.78, .62, 0), .072),
            (o + down * caps[2] * .54, out, .079), (o + down * caps[2], out, .087)]
    for which, tone, k in (("L", caps[0], 1.0), ("R", caps[1], 1.7)):
        def cap(u, v, k=k):
            a = (u - .5) * 2.7
            t = v * 4 * (1 - .26 * ragged(u, 4, k) * smoothstep(.6, 1, v))
            i = min(3, int(t))
            middle, up = (Vector(ways[i][j]).lerp(Vector(ways[i + 1][j]), t - i) for j in (0, 1))
            wide = (ways[i][2] + (ways[i + 1][2] - ways[i][2]) * (t - i)) * (1 + .05 * v * cos(6 * a))
            return tuple(middle + up.normalized() * wide * cos(a) + Vector((0, 0, wide * 1.06 * sin(a))))
        with s.side(which):
            s.sheet(cap, 8, 7, .009, tone, chain("chest", "arm.L", soft=.07), fade=(.85, 1.05), dirt=1.3, dent=(.004, .06))
    return (lambda x, y, out=0.0, z=1: spot(asin(max(-1, min(1, x / float(np.interp(y, ys, radii[0]))))), y, z, out)), bone


def stitches(s: Sculpt, points, color, bone, *, gap=.022, length=.013, thick=.0022, cross=False):
    """Coarse thread along a seam. cross: laid across the seam instead of along it."""
    path = [Vector(p) for p in points]
    total = sum((b - a).length for a, b in zip(path, path[1:]))
    mid = sum(path, Vector()) / len(path)
    for i in range(max(1, int(total / gap))):
        left = (i + .5) * gap
        for a, b in zip(path, path[1:]):
            if left <= (b - a).length:
                break
            left -= (b - a).length
        way = (b - a).normalized()
        if cross:
            way = way.cross(Vector((mid.x, 0, mid.z)) if mid.length else Vector((0, 0, 1))).normalized()
        at = a.lerp(b, min(1, left / max(1e-6, (b - a).length)))
        s.limb([(at - way * length / 2, thick), (at + way * length / 2, thick)], color, bone, sides=4, ao=.4)


def feather(s: Sculpt, points, width, color, bone, *, bars=None, top=(0, 1, 0), rows=16, seed=1.0, thick=.0022, quill="#a8946c"):
    """One real flight feather along ``points``: narrow, barred, with splits where the barbs have parted."""
    path = spline(points, 5)
    pos = [Vector(p) for p in path]

    def spot(v):
        f = v * (len(pos) - 1)
        i = min(int(f), len(pos) - 2)
        return pos[i].lerp(pos[i + 1], f - i), (pos[min(i + 2, len(pos) - 1)] - pos[max(i - 1, 0)]).normalized()

    def vane(u, v):
        a = (u - .5) * 2
        p, way = spot(.08 + .92 * v)
        side = Vector(top).cross(way).normalized()
        split = ragged(v * (1 if a > 0 else 1.3), 9, seed + (a > 0), 3.0)
        w = width * min(1, 3.4 * v + .15) * (1 - .82 * v ** 3) * (1 - .55 * split * (abs(a) > .9))
        return p + side * a * w + way * abs(a) * w * .9 - Vector(top) * abs(a) ** 1.5 * w * .45
    tones = [color, bars or tint(color, .55)]
    s.sheet(vane, 4, rows, thick, tones, bone, colors=lambda u, v: int((v * rows) % 3 < 1), crease=70, ao=.5, grain="y")
    s.limb([(spot(i / 5)[0] + Vector(top) * .0025, .0042 * (1 - .75 * i / 5)) for i in range(6)], M.bone(quill), bone, sides=4, ao=.4)


def cull(s: Sculpt, since, hidden):
    """Drop triangles nobody can see: a skull under a hat, the lining of a coif. hidden(middle, normal) of each, in the sculpt."""
    for part in s.parts[since:]:
        middle = part["pos"][part["corners"]].reshape(-1, 3, 3).mean(1)
        normal = part["normals"].reshape(-1, 3, 3).mean(1)
        ok = np.array([not hidden(m, n) for m, n in zip(middle, normal)]).repeat(3)
        for key in ("corners", "normals", "cols", "worn"):
            part[key] = part[key][ok]
        part["mats"] = [m for m, k in zip(part["mats"], ok) if k]


def warp(s: Sculpt, since, move):
    """Push finished points about: a broken nose, a crooked jaw. move(x, y, z) -> offset, in the sculpt."""
    for part in s.parts[since:]:
        part["pos"] = part["pos"] + np.array([move(*p) for p in part["pos"]])


def bead(s: Sculpt, center, size, color, bone, *, rot=(0, 0, 0), sides=6, rows=4, **kw):
    """``Sculpt.ball`` with real points at the poles, a third cheaper: buttons, rivets, links, knobs."""
    rx, ry, rz = (size,) * 3 if isinstance(size, (int, float)) else size
    verts = [(0, -ry, 0), (0, ry, 0)]
    for i in range(1, rows):
        a = pi * i / rows
        verts += [(rx * sin(a) * sin(2 * pi * k / sides), -ry * cos(a), rz * sin(a) * cos(2 * pi * k / sides)) for k in range(sides)]
    faces, last = [], 2 + (rows - 2) * sides
    for k in range(sides):
        j = (k + 1) % sides
        faces += [(0, 2 + j, 2 + k), (1, last + k, last + j)]
        faces += [(b + k, b + j, b + sides + j, b + sides + k) for b in range(2, last, sides)]
    with s.at(center, rot):
        s.solid(verts, faces, color, bone, **{"crease": 80, **kw})


def fist(s: Sculpt, color, which="LR", *, size=1.0):
    """``body.hand`` with half the triangles: a closed hand round the grip axis."""
    with s.held(which), s.at(scale=size):
        s.box((.018, .012, -.002), (.044, .080, .088), color, "hand.L", bevel=.016, crease=60)
        for i in range(4):
            z = -.034 + .0225 * i
            s.limb([((.034, .006, z), .0145), ((.030, -.034, z), .0170), ((-.012, -.044, z), .0155), ((-.037, -.010, z), .0125)], color, "hand.L", sides=5, crease=70)
        s.limb([((.016, .034, .034), .018), ((-.018, .028, .056), .0165), ((-.044, -.006, .046), .011)], color, "hand.L", sides=6, crease=70)


def soften(s: Sculpt, since, k):
    """Weaken the baked contact shading of every part added since ``since = len(s.parts)``. Keeps faces under hats from going muddy."""
    for part in s.parts[since:]:
        part["ao"] *= k


def coin(s: Sculpt, pos, bone, *, size=.024, rot=(0, 0, 0), color="#f0c24a", **kw):
    s.lathe([(size, -size * .17), (size, size * .17)], color, bone, center=pos, rot=rot, sides=8, crease=30, **kw)


class Drape:
    """Cloth hung along a pole (a trumpet's banner, a scroll on its roller). Build it in the sculpt with ``point`` and ``weights``.

    One joint per strip, each pivoting on the pole, so the cloth can shear and stay plumb whatever way the pole points.
    start, pole, down: where the top edge begins, which way it runs, and which way the cloth is sculpted to hang.
    """

    def __init__(self, rig, prefix, bone, start, pole, down, width, drop, strips=3):
        self.start, self.pole, self.down = Vector(start), Vector(pole).normalized(), Vector(down).normalized()
        self.width, self.drop, self.bone = width, drop, bone
        self.normal = self.pole.cross(self.down).normalized()
        self.names = [rig.add(f"{prefix}.{i}", bone, self.start + self.pole * (width * i / (strips - 1))) for i in range(strips)]
        self.into = Matrix((self.pole, self.down, self.normal)).transposed().inverted()

    def point(self, u, v, lift=0.0):
        return self.start + self.pole * self.width * u + self.down * self.drop * v + self.normal * lift

    def weights(self, p):
        x = (self.into @ (Vector(p) - self.start)).x / self.width * (len(self.names) - 1)
        i = max(0, min(len(self.names) - 2, int(x)))
        return self.names[i], self.names[i + 1], min(1.0, max(0.0, x - i))


def hang(rig, clip, drapes, *, damp=.975, floor=.014, wind=1.6, settle=True):
    """The same clip with its drapes swinging on real gravity and coming to rest on the ground.

    settle: a one-shot has its cloth hanging still again by its last frame, ready for the idle to take over.
    """
    n = max(2, round(clip.seconds * FPS))
    frames = [clip.pose((i / n) % 1.0 if clip.loop else i / n) for i in range(n + 1)]
    frames = [p if isinstance(p, Poser) else solve(rig, p) for p in frames]
    steps = 6
    dt = clip.seconds / n / steps
    pull = Vector((0, -9.8, -wind * clip.travel / clip.seconds))
    order = list(range(n)) * 4 + [n] if clip.loop else [0] * 12 + list(range(n + 1))
    for d in drapes:
        pivots = [[p.world_pos(name) for name in d.names] for p in frames]
        tips = [v + Vector((0, -d.drop, 0)) for v in pivots[0]]
        old = [v.copy() for v in tips]
        for a, b in zip(order, order[1:]):
            for k in range(1, steps + 1):
                heads = [u.lerp(v, k / steps) for u, v in zip(pivots[a], pivots[b])]
                for i, head in enumerate(heads):
                    tips[i], old[i] = tips[i] + (tips[i] - old[i]) * damp + pull * dt * dt, tips[i].copy()
                    tips[i] = head + (tips[i] - head).normalized() * d.drop
                mean = sum((t - h for t, h in zip(tips, heads)), Vector()) / len(tips)
                for i, head in enumerate(heads):        # the weave keeps neighbouring strips together
                    way = (tips[i] - head).lerp(mean, .25)
                    if settle and not clip.loop:
                        way = way.lerp(Vector((0, -d.drop, 0)), .25 * smoothstep(.72, .97, (a + k / steps) / n))
                    tips[i] = head + way.normalized() * d.drop
                    if tips[i].y < floor:
                        flat = Vector((way.x, 0, way.z))
                        flat = flat.normalized() if flat.length > 1e-4 else Vector((0, 0, 1))
                        down = min(d.drop, max(0.0, head.y - floor))
                        tips[i] = head + flat * (d.drop ** 2 - down ** 2) ** .5 - Vector((0, down, 0))
                        old[i] = old[i].lerp(tips[i], .5)
            body = frames[b].world_rot(d.bone)
            for name, tip, head in zip(d.names, tips, pivots[b]):
                frames[b].set_world_rot(name, (body @ d.down).rotation_difference((tip - head).normalized()) @ body)
        if clip.loop:
            for name in d.names:
                frames[n].local[name] = frames[0].local[name].copy()
    return Clip(clip.seconds, lambda t: frames[min(n, round(t * n))], clip.loop, clip.impact, clip.travel)


# ------------------------------------------------------------------------ posing
def hold(rig, pose, side, point=None, *, aim=None, edge=None, elbow=None):
    """Pose keys that put a closed fist on a WORLD point, the held thing pointing along a WORLD direction.

    Returns the full pose with arm_, aim_ and edge_ of that side filled in. No point: only turns the hand.
    """
    q = {**BASE, **rig.stance, **pose}
    k = 1 if side == "L" else -1
    if elbow is not None:
        q["elbow_" + side] = elbow
    before = solve(rig, q)
    chest = before.world_rot("chest").inverted()

    def local(v):
        v = chest @ Vector(v)
        return (v.x * k, v.y, v.z)
    if aim is not None:
        q["aim_" + side] = local(aim)
    if edge is not None:
        q["edge_" + side] = local(edge)
    if point is None:
        return q
    fist = rig.grip(side) - rig["hand." + side]
    want = Vector(point)
    for _ in range(7):
        off = want - solve(rig, q).world_pos("hand." + side, fist)
        if off.length < .001:
            break
        q["arm_" + side] = tuple(a + b / rig.arm_len for a, b in zip(q["arm_" + side], local(off)))
    return q


def after(rig, clip, change):
    """The same clip with change(poser, t) applied to every solved frame: slide a prop, open a mouth."""
    def pose(t):
        p = clip.pose(t)
        p = p if isinstance(p, Poser) else solve(rig, p)
        change(p, t)
        return p
    return Clip(clip.seconds, pose, clip.loop, clip.impact, clip.travel)


def place(p, joint, point, turned=None):
    """Put a joint at a WORLD point, optionally with a WORLD rotation, wherever its parent happens to be."""
    if turned is not None:
        p.set_world_rot(joint, turned)
    parent = p.rig.parent[joint]
    p.move(joint, p.world_rot(parent).inverted() @ (Vector(point) - p.world_pos(joint)))


def jiggle(rig, clip, joint, *, pace=3.4, damp=.22, gain=1.0, limit=.04):
    """The same clip with a soft joint (a belly) sprung on its parent: it lags, overshoots and settles."""
    n = max(2, round(clip.seconds * FPS))
    frames = [clip.pose((i / n) % 1.0 if clip.loop else i / n) for i in range(n + 1)]
    frames = [p if isinstance(p, Poser) else solve(rig, p) for p in frames]
    spots = [p.world_pos(joint) for p in frames]
    dt, w = clip.seconds / n, 2 * pi * pace
    off, speed = Vector(), Vector()
    for lap in range(5 if clip.loop else 1):
        for f in range(n if clip.loop else n + 1):
            a, b, c = (spots[(f + k) % n] for k in (-1, 0, 1)) if clip.loop else (spots[min(n, max(0, f + k))] for k in (-1, 0, 1))
            push = (a - b * 2 + c) / dt ** 2 * -gain
            for _ in range(6):
                speed += (push - off * w * w - speed * 2 * damp * w) * dt / 6
                off += speed * dt / 6
            if off.length > limit:
                off = off.normalized() * limit
            if lap or not clip.loop:
                frames[f].shift[joint] = frames[f].world_rot(rig.parent[joint]).inverted() @ off
    if clip.loop:
        frames[n].shift[joint] = frames[0].shift[joint].copy()
    return Clip(clip.seconds, lambda t: frames[min(n, round(t * n))], clip.loop, clip.impact, clip.travel)


def down_in(rig, joint, pose=None):
    """Which way is DOWN in a joint's own sculpt space when the character stands in ``pose``. For cloth that must hang plumb."""
    return solve(rig, {**rig.stance, **(pose or {})}).world_rot(joint).inverted() @ Vector((0, -1, 0))


def pulse(t, a, b, c, d):
    """0 before a, rises to 1 at b, holds until c, back to 0 at d. For loops with one event in them."""
    def ease(x):
        x = min(1.0, max(0.0, x))
        return x * x * (3 - 2 * x)
    return ease((t - a) / (b - a)) * (1 - ease((t - c) / (d - c)))
