"""Shapes and posing helpers shared by the townsfolk: guard, herald and tax collector."""
from math import cos, pi, sin

from mathutils import Matrix, Vector

from kit import Sculpt, mix, smoothstep, spline, tint
from rig import BASE, FPS, Clip, Poser, solve


# ------------------------------------------------------------------------ shapes
def painted(s: Sculpt, rings, pick, palette, bone, *, sides=16, square=2.0, shape=None, cap=(True, True), lining=None, **kw):
    """``Sculpt.body`` with a colour per face: pick(degrees, row) returns an index into palette (0 = front, 90 = its left).

    lining: colour of the flat ends, for skirts and sleeves that are really open.
    """
    if lining is not None:
        palette = [*palette, lining]
    verts, faces, chosen = [], [], []
    last = len(rings) - 1
    for i, r in enumerate(rings):
        front, back = r[2] if isinstance(r[2], (tuple, list)) else (r[2], r[2])
        ox, oz = (r[3], r[4]) if len(r) > 3 else (0, 0)
        for k in range(sides):
            a = 2 * pi * k / sides
            x, z = sin(a), cos(a)
            n = (abs(x) ** square + abs(z) ** square) ** (-1 / square)
            g = (shape(a, i / last) if shape else 1.0) * n
            verts.append((ox + x * r[1] * g, r[0], oz + z * (front if z >= 0 else back) * g))
    for i in range(last):
        for k in range(sides):
            j = (k + 1) % sides
            faces.append((i * sides + k, i * sides + j, (i + 1) * sides + j, (i + 1) * sides + k))
            chosen.append(pick(360 * (k + .5) / sides, i))
    for want, row in zip(cap, (0, last)):
        if want:
            faces.append(tuple(range(row * sides, (row + 1) * sides)))
            chosen.append(pick(0, max(0, row - 1)) if lining is None else len(palette) - 1)
    s.solid(verts, faces, palette, bone, face_colors=chosen, **kw)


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


def ruff(s: Sculpt, color, center, inner, outer, *, wave=.022, rise=.0, folds=15, thick=.010, bone="neck", rot=(0, 0, 0)):
    """Starched pleated collar: a ring whose edge ripples up and down."""
    sides = folds * 2
    verts, faces = [], []
    rows = [(inner, 0.0, 0.0), ((inner + outer) / 2, .75, rise * .5), (outer, 1.0, rise)]
    for side in (1, -1):
        for r, w, up in rows:
            for k in range(sides):
                a = 2 * pi * (k + .5) / sides
                verts.append((r * sin(a), up + wave * w * (1 if k % 2 else -1) + side * thick / 2, r * cos(a)))
    n = len(rows)
    for layer in (0, n):
        for i in range(n - 1):
            for k in range(sides):
                j = (k + 1) % sides
                a, b = (layer + i) * sides, (layer + i + 1) * sides
                faces.append((a + k, a + j, b + j, b + k))
    for row in (0, n - 1):
        for k in range(sides):
            j = (k + 1) % sides
            faces.append((row * sides + k, row * sides + j, (row + n) * sides + j, (row + n) * sides + k))
    with s.at(center, rot):
        s.solid(verts, faces, color, bone, crease=25, fade=(.86, 1.08))


def ostrich(s: Sculpt, points, width, color, bone, *, rows=16, top=(0, 1, 0), droop=.55, light=None, quill="#d8c08a"):
    """A curling ostrich plume: two soft notched vanes laid over each other on a bent quill.

    width: half width per point. top: which way the plume's upper face looks at its root.
    """
    wide = [width] * len(points) if isinstance(width, (int, float)) else width
    path = spline([(*p, w) for p, w in zip(points, wide)], 6)
    pos = [Vector(p[:3]) for p in path]
    alongs = [(pos[min(i + 1, len(pos) - 1)] - pos[max(i - 1, 0)]).normalized() for i in range(len(pos))]
    normals, n = [], Vector(top)
    for d in alongs:                    # carry the upper face along the bend so the plume never twists
        n = (n - d * n.dot(d)).normalized()
        normals.append(n)

    def vane(grow, lift, start):
        def at(u, v):
            f = (start + (1 - start) * v) * (len(pos) - 1)
            i = min(int(f), len(pos) - 2)
            g = f - i
            along, up = alongs[i].lerp(alongs[i + 1], g).normalized(), normals[i].lerp(normals[i + 1], g).normalized()
            w = (path[i][3] + (path[i + 1][3] - path[i][3]) * g) * grow * min(1, .35 + 3.2 * v)
            a = (u - .5) * 2
            barb = round(v * rows) % 2 * abs(a) ** 2
            return pos[i].lerp(pos[i + 1], g) + up.cross(along) * a * w * (.72 + .40 * barb) + along * w * (.62 * barb - .12) \
                + up * (lift - w * droop * abs(a) ** 1.8 * (1 + .3 * barb))
        return at
    light = light or tint(color, 1.14)
    s.sheet(vane(1.0, 0, 0), 6, rows, .012, [color, mix(color, light, .45)], bone, colors=lambda u, v: int(v * rows / 2) % 2, crease=50, fade=(.82, 1.06), ao=.6)
    s.sheet(vane(.60, .018, .05), 4, rows, .010, [light, mix(color, light, .4)], bone, colors=lambda u, v: int(v * rows / 2) % 2, crease=50, fade=(.90, 1.08), ao=.5)
    s.limb([(p + m * .024, max(.002, .007 * (1 - i / len(pos)))) for i, (p, m) in enumerate(zip(pos, normals)) if i % 2 == 0], quill, bone, sides=4)


def lids(s: Sculpt, skin, *, lower=0.0, tilt=0.0, wide=1.0):
    """Upper eyelids, so the eyes look at you instead of staring. lower: how far they close; tilt: inner end down (stern). In ``head_space``."""
    for k in (-1, 1):
        y = .1745 - lower
        s.limb([((.024 * k * wide, y - .006 - tilt, .137), (.008, .007)), ((.054 * k * wide, y + .002, .143), (.0125, .010)), ((.086 * k * wide, y - .006 + tilt, .127), (.008, .007))],
               skin, "head", sides=6, front=(0, 1, 0), crease=70, ao=.4)


def fleur(s: Sculpt, size, color, bone, *, at=(0, 0, 0), rot=(0, 0, 0), thick=.012, bevel=0.0):
    """Fleur-de-lis about ``size`` tall, facing local +Z."""
    k = size
    with s.at(at, rot):
        s.plate([(0, .52 * k), (.105 * k, .26 * k), (.075 * k, .02 * k), (.045 * k, -.12 * k), (-.045 * k, -.12 * k), (-.075 * k, .02 * k), (-.105 * k, .26 * k)],
                thick, color, bone, bevel=bevel)
        for m in (-1, 1):
            curl = [(.05, -.12), (.10, .06), (.20, .20), (.33, .24), (.41, .14), (.38, .01), (.30, .0), (.31, .09), (.25, .09), (.20, -.02), (.15, -.12)]
            s.plate([(x * k * m, y * k) for x, y in curl], thick, color, bone, bevel=bevel)
            s.plate([(.03 * k * m, -.20 * k), (.12 * k * m, -.20 * k), (.22 * k * m, -.36 * k), (.10 * k * m, -.33 * k)], thick, color, bone, bevel=bevel)
        s.plate([(-.055 * k, -.20 * k), (.055 * k, -.20 * k), (0, -.46 * k)], thick, color, bone, bevel=bevel)
        s.box((0, -.16 * k, .001), (.36 * k, .085 * k, thick * 1.25), color, bone, bevel=bevel)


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


def moustache(s: Sculpt, color, *, width=.085, thick=.020, drop=.020, curl=.0, y=.076, z=.150):
    """Two swept halves under the nose. Call inside ``head_space``."""
    for k in (-1, 1):
        s.limb([((.002 * k, y + .008, z + .006), (thick * .8, thick * .8)), ((width * .42 * k, y, z + .002), (thick, thick * .9)),
                ((width * .85 * k, y - drop, z - .018), (thick * .72, thick * .7)), ((width * 1.16 * k, y - drop + curl, z - .040), (thick * .14, thick * .14))],
               color, "head", sides=7, crease=60)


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
