"""Shared goblin parts: sculpted lofts, ears that swing, fur, claws, rags, and posing in the character's own frame."""
from contextlib import contextmanager
from math import atan2, cos, degrees, exp, hypot, pi, radians, sin

import numpy as np
from mathutils import Matrix, Vector

from body import LEG, along, head_space
from kit import mix, smoothstep, spline, tint, turn
from rig import BASE, Clip, chain, skirt, solve

BONE, DARK_BONE = "#eadfc0", "#c9b88e"


# ------------------------------------------------------------------- sculpting
def bump(p, center, size, push):
    """Move p by ``push``, fading away from ``center`` over ``size`` metres. Mirrored for both sides of the body."""
    k = 1 if p[0] >= 0 else -1
    d2 = sum(((a - b) / size) ** 2 for a, b in zip((abs(p[0]), p[1], p[2]), center))
    g = exp(-d2)
    return (p[0] + k * push[0] * g, p[1] + push[1] * g, p[2] + push[2] * g)


def loft(s, rings, color, bone, *, sides=20, square=2.2, warp=None, paint=None, **kw):
    """``Sculpt.body`` with two extras: warp(p) pushes points about, paint(p) picks a colour index
    per face from where it was before the warp."""
    raw, faces, picks = [], [], []
    for r in rings:
        y, rx, rz = r[:3]
        ox, oz = (r[3], r[4]) if len(r) > 3 else (0, 0)
        front, back = rz if isinstance(rz, tuple) else (rz, rz)
        for k in range(sides):
            a = 2 * pi * k / sides
            x, z = sin(a), cos(a)
            f = (abs(x) ** square + abs(z) ** square) ** (-1 / square)
            raw.append((ox + x * f * rx, y, oz + z * f * (front if z >= 0 else back)))
    verts = [warp(p) for p in raw] if warp else raw
    for i in range(len(rings) - 1):
        for k in range(sides):
            j = (k + 1) % sides
            faces.append((i * sides + k, i * sides + j, (i + 1) * sides + j, (i + 1) * sides + k))
    faces += [tuple(range(sides)), tuple(range(len(raw) - sides, len(raw)))]
    if paint:
        picks = [paint(tuple(np.mean([raw[j] for j in f], axis=0))) for f in faces]
    s.solid(verts, faces, color, bone, face_colors=picks or None, **{"crease": 60, **kw})


def orb(s, center, size, color, bone, *, rot=(0, 0, 0), sides=8, rows=5, **kw):
    """``Sculpt.ball`` with single points at the poles: a third fewer triangles, which adds up on studs and eyes."""
    rx, ry, rz = (size,) * 3 if isinstance(size, (int, float)) else size
    with s.at(center, rot):
        a = [pi * i / rows for i in range(rows + 1)]
        s.body([(-ry * cos(t), max(1e-6, rx * sin(t)), max(1e-6, rz * sin(t))) for t in a], color, bone, sides=sides, **{"crease": 80, **kw})


def spike(s, root, tip, radius, color, bone, *, bend=(0, 0, 0), sides=5, **kw):
    """A horn, claw, tooth or tuft of fur from root to tip."""
    a, b = Vector(root), Vector(tip)
    mid = a.lerp(b, .5) + Vector(bend)
    s.limb([(a, radius), (mid, radius * .66), (b, 1e-6)], color, bone, sides=sides, **{"crease": 50, **kw})


def fur(s, points, colors, bone, *, length=.09, radius=.026, sides=4):
    """Overlapping tufts. points: [(root, direction), ...]; lengths vary so the edge looks ragged."""
    for i, (p, d) in enumerate(points):
        p, d = Vector(p), Vector(d).normalized()
        ln = length * (1 + .28 * sin(i * 2.4) + .12 * sin(i * 5.1))
        spike(s, p - d * radius, p + d * ln, radius, colors[i % len(colors)], bone, bend=(0, ln * .10, 0), sides=sides, crease=30)


def fur_ring(s, y, size, colors, bone, *, count=18, drop=-.5, out=1.0, arc=(0, 360), z=0.0, sag=0.0, **kw):
    """A row of tufts round the body. arc: degrees, 0 is the front and 90 its left. sag lowers the front."""
    rx, rz = size
    pts = []
    for i in range(count):
        a = radians(arc[0] + (arc[1] - arc[0]) * (i + .5) / count)
        pts.append(((rx * sin(a), y - sag * max(0, cos(a)), z + rz * cos(a)), (out * sin(a), drop + .18 * sin(i * 3.7), out * cos(a))))
    fur(s, pts, colors, bone, **kw)


def rag(s, *, angle, width, size, top, length, color, trim=None, thick=.012, teeth=3, jag=.05, bone=None, flare=.05, nu=8, nv=5, seed=0.0):
    """Torn hanging cloth or hide at ``angle`` round the hips. size: (rx, rz) of the waist it hangs from."""
    a0 = radians(angle)

    def cloth(u, v):
        a = a0 + radians(width) * (u - .5) * (1 - .18 * v)
        tear = jag * (.5 + .5 * cos(2 * pi * teeth * u + seed)) + jag * .7 * abs(sin(3.1 * u + seed))
        grow = 1 + (flare * v + .010 * sin(u * 9 + seed) * v) / size[1]
        return (size[0] * grow * sin(a), top - (length - tear) * v, size[1] * grow * cos(a))
    s.sheet(cloth, nu, nv, thick, [color, trim or color], bone or skirt(), colors=lambda u, v: int(v > .80), fade=(.78, 1.08))


@contextmanager
def flat(s, offset=(0, 0, 0)):
    """Inside ``held``: draw a blade as a plate with x towards the cutting edge and y towards the tip."""
    m = Matrix(((0, 0, -1), (-1, 0, 0), (0, 1, 0))).to_4x4()
    with s.at(offset, matrix=m):
        yield


def ears(s, skin, inner, points, *, scale=1.0, chord=.15, cup=.045, stiff=.55, notch=True):
    """Two enormous ears that flap. points: left root, middle and tip in head space."""
    rig = s.rig
    for side, k in (("L", 1), ("R", -1)):
        w = [rig["head"] + Vector((p[0] * k, p[1], p[2])) * scale for p in points]
        rig.dangle("ear." + side, "head", w[:2], stiff=stiff, drag=.35, limit=(-40, 40), damp=.80)
        rig.dangle("tip." + side, "ear." + side, w[1:], stiff=stiff * .75, drag=.45, limit=(-55, 55), damp=.84)
    path = spline(points, 8)

    def shell(u, v, grow=1.0, ahead=0.0):
        c = path[min(len(path) - 1, round(v * (len(path) - 1)))]
        h = float(np.interp(v, (0, .12, .32, .60, .84, 1), (.50, .84, 1.0, .74, .36, .03))) * chord * grow
        e = (u - .5) * 2
        if notch and e < -.6 and .50 < v < .66:
            h *= .55
        return (c[0], c[1] + h * (.52 * e - .06), c[2] + cup * (h / chord) * (abs(e) ** 1.7 - .35) + ahead)
    bones = chain("head", "ear.L", "tip.L", soft=.05)
    with s.side("LR"), head_space(s, scale):
        s.sheet(shell, 5, 8, .016, skin, bones, crease=75, ao=.6)
        s.sheet(lambda u, v: shell(u, .06 + .80 * v, .66, .010), 4, 5, .008, inner, bones, crease=75, ao=.6)


def grin(x):
    """Height of the mouth line: it curls up towards the ears."""
    return .052 * min(1.2, abs(x) / .150) ** 2


def goblin_head(s, *, skin, pale, nose, blush, eye, scale, jaw=1.0, tusks=1.0, stripe=None, brow=1.0, lids=130):
    """Skull, hinged jaw full of teeth, glowing eyes with lids, and a long hooked nose.

    stripe: war paint on the cheeks. lids: how far the eyelids are drawn back; pose lids=(that, 0, 0) to shut them.
    """
    s.rig.add("jaw", "head", s.rig["head"] + Vector((0, .095, -.02)) * scale)

    def skull(p):
        low = 1 - smoothstep(.078, .17, p[1])
        p = (p[0], p[1] + (grin(p[0]) - .085 * smoothstep(.03, -.05, p[2])) * low, p[2])     # the nape closes over the jaw hinge
        p = bump(p, (.076, .190, .165), .045, (0, 0, -.030))            # eye sockets
        p = bump(p, (.080, .248, .150), .050, (.004, 0, .020 * brow))   # brow
        return bump(p, (.130, .130, .110), .050, (.020, .004, .014))    # cheekbones

    def chin(p):
        return (p[0] * (1 + (jaw - 1) * .8), p[1] * jaw + grin(p[0]) * smoothstep(-.02, .05, p[1]) - .046 * (jaw - 1),
                p[2] * (1 + (jaw - 1) * .5) + .012 * smoothstep(.02, -.03, p[1]))

    def face(p):
        if stripe and abs(p[0]) > .085 and p[2] > -.02 and .10 < p[1] < .18:
            return 2
        return int(p[1] < .145 and p[2] > .05)
    with head_space(s, scale):
        loft(s, [(.076, .134, (.146, .100)), (.092, .150, (.156, .118)), (.125, .172, (.160, .140)), (.160, .180, (.156, .155)), (.195, .184, (.154, .164)),
                 (.235, .186, (.158, .168)), (.280, .174, (.146, .164)), (.325, .140, (.116, .138)), (.355, .090, (.074, .090)), (.370, .015, .015)],
             [skin, pale, stripe or pale], "head", sides=20, warp=skull, paint=face, fade=(.92, 1.06))
        loft(s, [(-.045, .040, (.100, .010)), (-.030, .076, (.136, .040)), (.000, .108, (.150, .066)), (.030, .124, (.150, .080)), (.046, .120, (.142, .080))],
             pale, "jaw", sides=16, warp=chin, fade=(.90, 1.04))
        # Mouth: dark gullet, tongue, and a crooked fence of teeth.
        loft(s, [(.010, .098, (.128, .05)), (.050, .112, (.134, .06)), (.092, .118, (.134, .06))], "#3a1010", "head", sides=12,
             warp=lambda p: (p[0], p[1] + grin(p[0]), p[2]), edge=0)
        orb(s, (0, .040, .092), (.052, .016, .046), "#c2453a", "jaw", rows=4)
        for i, deg in enumerate((-66, -48, -32, -17, -3, 12, 27, 43, 60)):
            a = radians(deg)
            x, z = .136 * sin(a), .150 * cos(a)
            ln = (.026, .036, .030, .040, .028, .038, .026, .040, .028)[i]
            spike(s, (x, .086 + grin(x), z), (x * 1.01, .082 - ln + grin(x), z * 1.01), .0145, BONE, "head", sides=4, ao=.4)
        for i, deg in enumerate((-54, -38, -22, -9, 5, 20, 36, 53)):
            a = radians(deg)
            big = i in (1, 6)
            x, z = .120 * sin(a) * jaw, .144 * cos(a) * (1 + (jaw - 1) * .5)
            ln = (.024, .066 * tusks, .022, .026, .020, .026, .058 * tusks, .022)[i]
            spike(s, (x, .038 + grin(x), z), (x * (1.05 + .10 * big * (tusks - 1)), .042 + ln + grin(x), z * 1.04), .0135 + .0045 * big * tusks, BONE, "jaw",
                  sides=6 if big else 4, bend=((.012 if x > 0 else -.012) * big * (tusks - 1), 0, .006 * big), ao=.4)
        for k in (-1, 1):
            # Dark rims make the glow read at any size.
            orb(s, (.078 * k, .192, .128), (.060, .054, .030), "#38451a", "head", rot=(-6, 18 * k, 0), sides=11, rows=5)
            orb(s, (.079 * k, .192, .141), (.049, .044, .028), eye, "head", rot=(-6, 18 * k, 0), sides=12, rows=6, glow=.75, ao=.15)
            orb(s, (.074 * k, .188, .168), (.0125, .022, .008), "#1b1206", "head", rot=(-6, 14 * k, 0), ao=0)
            s.limb([((.014 * k, .212, .166), .013 * brow), ((.060 * k, .236, .176), .021 * brow), ((.115 * k, .258, .146), .018 * brow), ((.158 * k, .262, .090), .006)],
                   tint(skin, .86), "head", sides=6)
            orb(s, (.024 * k, .128, .196), (.021, .017, .024), nose, "head", sides=7, rows=4)
        s.tube([(0, .222, .145), (0, .186, .190), (0, .150, .252), (0, .112, .306), (.004, .076, .318)], [.018, .031, .033, .026, .010],
               [nose] * 3 + [mix(nose, blush, k) for k in (.15, .35, .6, .85)] + [blush], "head", per=2, sides=8)
        orb(s, (.028, .176, .232), .014, blush, "head", sides=6, rows=4)
    eyelids(s, tint(skin, .80), (.079, .192, .139), (.056, .050, .036), scale=scale, tilt=18, back=lids)


def eyelids(s, color, centre, size, *, scale=1.0, tilt=0, back=130):
    """Both upper lids on one joint, sculpted ``back`` degrees open."""
    rig = s.rig
    rig.add("lids", "head", rig["head"] + Vector((0, centre[1], centre[2])) * scale)
    rx, ry, rz = size
    with head_space(s, scale):
        for k in (-1, 1):
            with s.at((centre[0] * k, centre[1], centre[2]), rot=(-back, 0, 0)), s.at(rot=(0, tilt * k, 0)), s.at(rot=(90, 0, 0)):
                rows = [(rz * sin(a), rx * cos(a), ry * cos(a)) for a in (0, .5, 1.0, 1.5)]
                s.body(rows, color, "lids", sides=8, crease=70, ao=.3)


def big_foot(s, skin, claw, *, length=.23, width=.062, toes=3):
    """A wide bare foot with splayed, clawed toes."""
    f, g = s.rig["foot.L"], s.rig.ground
    with s.side("LR"):
        s.limb([((f.x, g + .046, f.z - .062), (width * .55, .034)), ((f.x, g + .050, f.z - .030), (width * .80, .048)),
                ((f.x, g + .046, f.z + .035), (width * .92, .044)), ((f.x + .004, g + .030, f.z + length * .50), (width * 1.12, .029)),
                ((f.x + .006, g + .024, f.z + length * .62), (width * .95, .020))],
               skin, "foot.L", sides=9, square=2.4, front=(0, 1, 0), crease=70)
        for i in range(toes):
            e = (i / (toes - 1) - .5) * 2
            x, z = f.x + .006 + e * width * .84, f.z + length * (.58 - .05 * abs(e))
            tip = (x + e * .026, g + .020, z + length * .30)
            s.limb([((x, g + .026, z - .02), .025), ((x + e * .014, g + .029, z + length * .16), .026), (tip, .019)], skin, "foot.L", sides=5, crease=70)
            spike(s, (tip[0], g + .024, tip[2] - .006), (tip[0] + e * .010, g + .006, tip[2] + .044), .014, claw, "foot.L", bend=(0, .008, 0))


def wraps(s, color, joints, start, end, radius, *, turns=4, which="LR", soft=.04, lead=None):
    """Bandage strips wound round a limb between two places on a joint chain."""
    pts = []
    for i in range(turns * 2 + 1):
        t = i / (turns * 2)
        r = radius[0] + (radius[1] - radius[0]) * t
        pts.append((along(s.rig, joints, start + (end - start) * t), r * (1.10 if i % 2 else .93)))
    with s.side(which):
        s.limb(pts, color, chain(*([lead] if lead else []), *joints, soft=soft), sides=9, crease=30)


def bare_leg(s, skin, *, radius=.06, ankle=.036, calf=1.0, end=2.0):
    """A bandy, muscled leg. end: stop early under a boot or greave."""
    rows = [(-.02, 1.15), (.30, 1.22), (.70, .96), (.95, .90), (1.08, .92), (1.35, .98 * calf), (1.65, .74 * calf), (1.95, .60)]
    with s.side("LR"):
        s.limb([(s.rig["thigh.L"] + Vector((-.01, .05, 0)), radius * .9)] + [(along(s.rig, LEG, t), max(ankle, radius * k)) for t, k in rows if t < end],
               skin, chain("hips", *LEG, soft=.045), sides=10)


def paw(s, skin, claw, *, size=1.0, which="LR"):
    """A big closed fist: three fat clawed fingers and a thumb."""
    with s.side("LR" if which == "LR" else which), s.at(s.rig.grip("L"), rot=(0, 0, 30)), s.at(scale=size):
        s.box((.018, .012, 0), (.050, .084, .094), skin, "hand.L", bevel=.018, crease=70)
        for i in range(3):
            z = -.034 + .033 * i
            s.limb([((.036, .010, z), .019), ((.034, -.032, z), .0215), ((-.008, -.050, z), .020), ((-.040, -.018, z), .016)], skin, "hand.L", sides=6,
                   front=(0, 0, 1), crease=70)
            spike(s, (-.040, -.022, z), (-.048, .036, z + .004), .014, claw, "hand.L", bend=(-.012, 0, 0), sides=4)
        s.limb([((.016, .036, .038), .021), ((-.020, .030, .060), .020), ((-.046, .004, .054), .016)], skin, "hand.L", sides=6, crease=70)
        spike(s, (-.044, .008, .054), (-.056, -.030, .048), .013, claw, "hand.L", sides=4)


def shoulder_pads(rig):
    """Joints for shoulder armour that rides on the body and only half follows the arm (see ``pose``)."""
    for side in "LR":
        rig.add("pad." + side, "chest", rig["arm." + side])


# ---------------------------------------------------------------------- posing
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


def front(p, degrees_):
    """True for the part of a body facing forward, within so many degrees either side: gives a clean edge to a pale belly."""
    return abs(degrees(atan2(p[0], p[2]))) < degrees_


def pulse(t, start, end):
    """0 outside the window, a smooth 0-1-0 hill inside it."""
    return sin(pi * (t - start) / (end - start)) ** 2 if start < t < end else 0.0
