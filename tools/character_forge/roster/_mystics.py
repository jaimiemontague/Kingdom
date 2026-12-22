"""Shared pieces for the two robed spellcasters: cowls, bell sleeves, open coats, leaves, open hands, and exact hand placement."""
from math import atan2, cos, degrees, pi, radians, sin

from mathutils import Vector

from body import head_space
from kit import smoothstep, tint, turn
from rig import Clip, _frame, skirt, solve


# ---------------------------------------------------------------------- shapes
def hoops(s, rings, color, bone, *, colors=None, cap=(False, False), **kw):
    """Loft through closed loops of points (lists of equal length). colors(row, column) -> index into the colour list."""
    n = len(rings[0])
    verts = [p for ring in rings for p in ring]
    faces, picks = [], []
    for j in range(len(rings) - 1):
        for k in range(n):
            faces.append((j * n + k, j * n + (k + 1) % n, (j + 1) * n + (k + 1) % n, (j + 1) * n + k))
            picks.append(colors(j, k) if colors else min(j, len(color) - 1) if isinstance(color, list) else 0)
    for end, row in ((cap[0], 0), (cap[1], len(rings) - 1)):
        if end:
            faces.append(tuple(range(row * n, (row + 1) * n)))
            picks.append(len(color) - 1 if isinstance(color, list) else 0)
    s.solid(verts, faces, color, bone, face_colors=picks, **{"crease": 55, **kw})


def around(n, fn):
    """n points of a loop: fn(angle) with angle 0 at the front, growing towards the left."""
    return [fn(2 * pi * k / n) for k in range(n)]


def shoulder_cloth(start=.11, end=.29, most=.55):
    """Weights for a mantle: the middle follows the chest, the sides ride up with the arms."""
    def weights(p):
        side = "arm.L" if p[0] >= 0 else "arm.R"
        return "chest", side, most * smoothstep(start, end, abs(p[0]))
    return weights


def cowl(s, color, lining, *, spread=(.250, .185), drop=.20, front=.08, back=.06, trim=None, trim_width=.022, folds=7, depth=.035,
         opening=(.140, .112, .165), dip=.030, rise=.15, bone=None, sides=32, dark="#120b18", motifs=0):
    """Gathered cloth from the hood opening, over the shoulders, to a point in front and behind.

    dip: how far the opening falls in front of the neck. front / back: extra length of the two points.
    """
    r = s.rig
    y0 = r["neck"].y + .03

    def loop(t, shrink=0.0, lift=0.0):
        return around(sides, lambda a: cloth(a, t, shrink, lift))

    def cloth(a, t, shrink=0.0, lift=0.0):
        c = cos(a)
        top = y0 - dip * max(0, c) + rise * (1 - c) / 2
        low = y0 - drop - front * max(0, c) ** 5 - back * max(0, -c) ** 3
        k = smoothstep(0, 1, t) * .55 + t ** .6 * .45
        fold = 1 + depth * smoothstep(.15, .9, t) * cos(folds * a) + depth * .8 * sin(pi * min(1, t * 2.2)) * cos(2 * a + 9 * t)
        rx = (opening[0] + (spread[0] - opening[0]) * k) * fold - shrink
        start = opening[1] if c > 0 else opening[1] + (opening[2] - opening[1]) * c * c
        rz = (start + (spread[1] - start) * k) * fold - shrink
        # Hang close to the chest once past the shoulder line.
        y = top + (low - top) * (t ** 1.35) + lift
        return rx * sin(a), y, rz * c + .012
    ts = [0, .10, .24, .42, .62, .82, 1 - trim_width / (drop + .001), 1]
    rings = [[(x * .74, y - .055, (z - .012) * .74 + .012) for x, y, z in loop(0)], [(x * .92, y - .010, z * .92) for x, y, z in loop(0)]]
    rings += [loop(t) for t in ts] + [loop(.985, .014, .002), loop(.62, .016, -.004)]
    pal = [color, lining, trim or color, dark]
    last = len(ts) + 1

    def pick(j, k):
        return 1 if j <= 0 or j > last - 1 else 2 if j == last - 1 else 0
    hoops(s, rings, pal, bone or shoulder_cloth(), colors=pick, cap=(True, False), **{"fade": (.86, 1.08)})
    if motifs:
        spots = [q for i in range(motifs) for q in (((i + .25) / motifs, .80, .006, .065), ((i + .25) / motifs, .68, .003, .020))]
        studs(s, lambda u, v: cloth(2 * pi * u, v), spots, trim or color, bone or shoulder_cloth())


def coat(s, color, trim, *, gap=26, top=None, hem=.10, waist=(.162, .140), flare=(.285, .265), folds=9, depth=.05, edge=.03,
         columns=30, rows=6, thickness=.014, motifs=0):
    """Long coat skirt, open in front. gap: half the opening in degrees at the hem."""
    r = s.rig
    top = r["hips"].y + .062 if top is None else top
    low = hem + r.ground

    def cloth(u, v):
        g = gap * pi / 180 * (.35 + .65 * v)
        a = g + (2 * pi - 2 * g) * u
        k = v ** .82
        fold = 1 + depth * smoothstep(.08, .8, v) * cos(folds * a)
        rx = (waist[0] + (flare[0] - waist[0]) * k) * fold
        rz = (waist[1] + (flare[1] - waist[1]) * k) * fold
        curl = .02 * smoothstep(.3, 1, v) * max(0, cos(a)) ** 6
        return rx * sin(a), top + (low - top) * v, rz * cos(a) + curl

    def pick(u, v):
        i, j = int(u * columns), int(v * rows)
        return int(j == rows - 1 or i in (0, columns - 1))

    def warp(u, v):
        # Narrow border columns and a narrow last row, so trims stay fine.
        uu = 0 if u == 0 else 1 if u == 1 else edge + (1 - 2 * edge) * (u * columns - 1) / (columns - 2)
        return cloth(uu, v if v == 1 else v * .945 * rows / (rows - 1))
    s.sheet(warp, columns, rows, thickness, [color, trim], skirt(), colors=pick, fade=(.82, 1.08), ao=.8)
    if motifs:
        studs(s, cloth, fleur(motifs, .855, .0060, .040, (edge, 1 - edge), .25), trim, skirt(), lift=.017)


def fleur(count, v, w, h, span=(0, 1), shift=.5):
    """Spots for a repeating border: one tall lozenge between two small ones, with a dot above."""
    out = []
    for i in range(count):
        u = span[0] + (span[1] - span[0]) * (i + shift) / count
        out += [(u, v - h * .55, w, h * .95), (u - w * 1.75, v - h * .05, w * .75, h * .42), (u + w * 1.75, v - h * .05, w * .75, h * .42), (u, v - h * 1.85, w * .5, h * .25)]
    return out


def studs(s, fn, spots, color, bone, *, lift=.012, **kw):
    """Raised lozenges sewn onto a surface fn(u, v) -> point. spots: (u, v, half width in u, half height in v)."""
    for u, v, w, h in spots:
        a, b, c, d = (Vector(fn(*q)) for q in ((u - w, v), (u, v - h), (u + w, v), (u, v + h)))
        mid = Vector(fn(u, v))
        n = (c - a).cross(d - b).normalized()
        n = n if n.x * mid.x + n.z * mid.z > 0 else -n
        verts = [p - n * lift * .3 for p in (a, b, c, d)] + [mid + n * lift]
        s.solid(verts, [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], color, bone, crease=10, **{"ao": .4, **kw})


def banner(s, fn, colors, bone, *, columns=5, rows=16, thickness=.012, motif=None, **kw):
    """Embroidered strip: gold borders and a repeating motif. fn(u, v) -> point. motif(column, row) -> colour index."""
    def warp(u, v):
        i = round(u * columns)
        edge = .13
        uu = 0 if i == 0 else 1 if i == columns else edge + (1 - 2 * edge) * (i - 1) / (columns - 2)
        return fn(uu, v)

    def pick(u, v):
        i, j = min(columns - 1, int(u * columns)), min(rows - 1, int(v * rows))
        if i in (0, columns - 1) or j == rows - 1:
            return 1
        return motif(i, j) if motif else 0
    s.sheet(warp, columns, rows, thickness, colors, bone, colors=pick, **kw)


def open_hand(s, color, which="L", *, size=1.0, curl=.35, spread=1.0):
    """An open, slightly curled hand. Fingers follow the arm, the palm faces the body, the thumb is in front."""
    with s.held(which), s.at(scale=size):
        s.box((.004, .010, .002), (.036, .084, .082), color, "hand.L", bevel=.013, bevel_segments=2, crease=60)
        for i in range(4):
            z = -.034 + .0225 * i
            out = (i - 1.5) * .010 * spread
            ln = (.86, 1.0, 1.06, .96)[i]
            pts = [((.006, -.026, z), .0155), ((.004 - .010 * curl, -.026 - .034 * ln, z + out), .0145),
                   ((-.004 - .036 * curl, -.026 - .066 * ln, z + out * 2.1), .0125), ((-.012 - .070 * curl, -.026 - .092 * ln, z + out * 2.8), .0075)]
            s.limb(pts, color, "hand.L", sides=7, front=(0, 0, 1), crease=60)
        s.limb([((.002, .022, .036), .018), ((-.012, .000, .068), .0165), ((-.024, -.024, .088), .0140), ((-.032, -.050, .096), .008)],
               color, "hand.L", sides=7, crease=60)


def motes(s, center, color, *, count=4, size=.019, long=1.5):
    """Sparks of magic hidden inside the stone of the staff in the right hand, until ``swirl`` calls them out."""
    r = s.rig
    with s.held("R"):
        m = s._space[-1]
        at = m @ Vector(center)
        for i in range(count):
            r.add(f"mote{i}.R", "hand.R", (-at.x, at.y, at.z))
            with s.at(center):
                s.solid([(size, 0, 0), (0, size, 0), (-size, 0, 0), (0, -size, 0), (0, 0, size * long), (0, 0, -size * long)],
                        [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (1, 0, 5), (2, 1, 5), (3, 2, 5), (0, 3, 5)], color, f"mote{i}.L", crease=10, glow=1, ao=0)


# ---------------------------------------------------------------------- posing
def swirl(p, radius, turns, *, count=4, rise=0.0):
    """Circle the motes around the staff head at ``radius``; at 0 they are back inside the stone."""
    for i in range(count):
        a = 2 * pi * (turns + i / count)
        p.move(f"mote{i}.R", (radius * cos(a), radius * sin(a), rise * (1 if i % 2 else -1)))


def refine(rig, clip, fix):
    """The same clip with a last word: fix(poser, t) runs on every solved frame."""
    def pose(t):
        p = solve(rig, clip.pose(t))
        fix(p, t)
        return p
    return Clip(clip.seconds, pose, clip.loop, clip.impact, clip.travel)


def drape(p, *, top, hem, waist, flare, wide=1.07, margin=.03):
    """Lay a robe against the legs: each of the four skirt joints opens just far enough to clear knees, shins and shoes.

    waist and flare are the front-to-back radii of the outermost skirt; wide is its width over its depth.
    """
    rig = p.rig
    inv, origin = p.world_rot("hips").inverted(), p.world_pos("hips")
    pivot = rig["skirt.F"].y
    need = dict.fromkeys(("F", "B", "L", "R", "FL", "FR", "BL", "BR"), 0.0)
    for leg in "LR":
        for joint, off in (("shin.", (0, 0, .07)), ("shin.", (0, 0, -.07)), ("shin.", (0, -.17, .06)), ("shin.", (0, -.17, -.06)), ("foot.", (0, .10, -.06)),
                           ("foot.", (0, -.06, -.09)), ("foot.", (0, .02, .10)), ("foot.", (0, -.05, .17)), ("foot.", (.05, -.04, .02)), ("foot.", (-.05, -.04, .02))):
            v = inv @ (p.world_pos(joint + leg, off) - origin) + rig["hips"]
            fall = pivot - v.y
            if fall < .15:
                continue
            rz = waist + (flare - waist) * min(1.0, max(0.0, (top - v.y) / (top - hem))) ** .82
            out = ((v.x / rz / wide) ** 2 + (v.z / rz) ** 2) ** .5 * rz - rz + margin
            if out <= 0:
                continue
            a = atan2(abs(v.x) / wide, abs(v.z))
            flank = smoothstep(0, pi / 2, a)
            out *= smoothstep(hem - .04, hem + .09, v.y) / (flank * sin(a) ** 2 + (1 - flank) * cos(a) ** 2)
            face, side = "F" if v.z > 0 else "B", "L" if v.x > 0 else "R"
            along, across = degrees(atan2(out * cos(a), fall)), degrees(atan2(out * sin(a), fall))
            need[face], need[side], need[face + leg] = max(need[face], along), max(need[side], across), max(need[face + leg], along)
    for name, pitch, roll in (("F", -need["F"], 0), ("B", need["B"], 0), ("L", .45 * (need["BL"] - need["FL"]), need["L"]), ("R", .45 * (need["BR"] - need["FR"]), -need["R"])):
        p.local["skirt." + name] = turn(pitch, 0, roll).to_quaternion()


def fist(p, side="R"):
    """Where the middle of that fist is now."""
    return p.world_pos("hand." + side, p.rig.grip(side) - p.rig["hand." + side])


def reach(p, side, target, aim, knuckles, elbow):
    """Put a fist exactly at a world position with the held thing along ``aim``."""
    k = 1 if side == "L" else -1
    d = Vector((p.rig.arm_dir.x * k, p.rig.arm_dir.y, 0))
    q = (_frame(aim, knuckles) @ _frame((0, 0, 1), d).transposed()).to_quaternion()
    p.ik("arm." + side, "forearm." + side, "hand." + side, Vector(target) - q @ (d * .068), elbow, (0, 0, 1))
    p.aim("hand." + side, (0, 0, 1), d, aim, knuckles)


def settle(p, side, target, aim, knuckles, elbow, t):
    """Blend a held thing from wherever the pose has it to a world position and direction (t = 1)."""
    if t <= 0:
        return
    now = p.world_rot("hand." + side) @ Vector((0, 0, 1))
    reach(p, side, fist(p, side).lerp(Vector(target), t), now.lerp(Vector(aim).normalized(), t), knuckles, elbow)


def place(p, joint, pos, q, t=1.0):
    """Blend a joint from where its parent carries it to a world position and rotation (t = 1)."""
    parent = p.rig.parent[joint]
    here, turned = p.world_pos(joint), p.world_rot(joint)
    want = here.lerp(Vector(pos), t)
    p.set_world_rot(joint, turned.slerp(q, t))
    p.shift[joint] = p.shift[joint] + p.world_rot(parent).inverted() @ (want - here)
