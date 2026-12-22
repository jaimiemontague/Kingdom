"""The dragon's skeleton, skin weights and pose solver: four legs, two wings, a long neck and tail."""
from __future__ import annotations

from math import cos, exp, pi, radians, sin

import numpy as np
from mathutils import Quaternion, Vector

from kit import rough, smoothstep, turn
from rig import Clip, Poser, Rig, keys

NECK, TAIL, FIRE = 5, 8, 10

# Stations along the back, tail tip to skull: (joint, y, z, half width, height above, depth below).
# Everything on the body reads this one table. Deep chest, tucked belly, lean neck, long whip of a tail.
STATIONS = [
    ("tip", .40, -2.84, .016, .018, .016), ("tail.7", .32, -2.60, .036, .040, .036), ("tail.6", .31, -2.36, .058, .062, .056),
    ("tail.5", .36, -2.11, .080, .086, .078), ("tail.4", .45, -1.86, .106, .114, .104), ("tail.3", .57, -1.61, .136, .144, .134),
    ("tail.2", .71, -1.36, .170, .178, .166), ("tail.1", .85, -1.11, .206, .212, .200), ("tail.0", .96, -.84, .246, .252, .236),
    ("pelvis", 1.00, -.50, .300, .296, .272), ("spine", 1.01, -.10, .312, .300, .345), ("chest", 1.03, .28, .372, .350, .450),
    ("neck.0", 1.15, .60, .292, .292, .345), ("neck.1", 1.29, .83, .212, .222, .245), ("neck.2", 1.45, .97, .162, .184, .188),
    ("neck.3", 1.61, 1.03, .134, .154, .152), ("neck.4", 1.75, 1.03, .122, .140, .140), ("head", 1.865, 1.09, .122, .130, .128),
]
AT = {row[0]: i for i, row in enumerate(STATIONS)}

# Wing poses, left side: directions are (out, up, fwd) in chest space.
#   hum, ulna   upper and lower arm     lead   the first finger     trail   where the fan opens to
#   fan         degrees from first to last finger     cup   how far the finger ends curl under, degrees
OPEN = dict(hum=(.78, .46, -.42), ulna=(.80, .34, .50), lead=(.98, .14, .10), trail=(0, -.10, -1), fan=94, cup=0)
HALF = dict(hum=(.46, .62, -.63), ulna=(.30, .74, .60), lead=(.40, .30, -.87), trail=(.16, -1, -.42), fan=56, cup=-14)
FLARE = dict(hum=(.66, .70, -.26), ulna=(.64, .70, .32), lead=(.80, .60, -.06), trail=(.18, -.62, -.76), fan=104, cup=10)
HUM, ULNA, SPUR = .52, .66, .70
FINGERS = (1.28, 1.34, 1.18, 1.00)     # lengths
KNUCKLE = .48                          # where each finger bends, as a fraction of its length

BASE = dict(
    root=(0, 0, 0), root_r=(0, 0, 0), body=(0, 0, 0), body_r=(0, 0, 0), spine_r=(0, 0, 0), chest_r=(0, 0, 0),
    neck_p=(0,) * NECK, neck_y=(0,) * NECK, head=(6, 0, 0), jaw=3, frill=0, lid=0,
    tail_p=(0,) * TAIL, tail_y=(0,) * TAIL, fire=0, lay=0, sprawl=0, level=0,
    **{f"{leg}_{s}": (0, 0, 0) for leg in ("front", "hind") for s in "LR"},
    **{f"{leg}_toe_{s}": 0 for leg in ("front", "hind") for s in "LR"},
)


def wings(state, sides="LR", **change):
    """Pose keys for one or both wings from a named wing pose."""
    return {f"{k}_{s}": v for s in sides for k, v in {**state, **change}.items()}


def blend(a, b, t):
    """Between two wing poses."""
    return {k: tuple(np.array(a[k]) + (np.array(b[k]) - np.array(a[k])) * t) if isinstance(a[k], tuple) else a[k] + (b[k] - a[k]) * t
            for k in a}


BASE.update(wings(HALF))
EYE, EYE_YAW = Vector((.112, .073, .170)), 56.0       # from the skull joint; eyes look mostly sideways
JAW_REST = 26.0         # the mouth is sculpted this far open, so its inside gets honest shading


# --------------------------------------------------------------------- the back
def curve(table, x):
    """Smooth (Catmull-Rom) row number ``x`` of a table of numbers."""
    t = np.asarray(table, float)
    x = min(max(x, 0.0), len(t) - 1.0)
    i = min(int(x), len(t) - 2)
    f, b, c = x - i, t[i], t[i + 1]
    a = t[i - 1] if i else 2 * b - c
    d = t[i + 2] if i + 2 < len(t) else 2 * c - b
    return .5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f * f + (3 * b - a - 3 * c + d) * f ** 3)


_TABLE = np.array([row[1:] for row in STATIONS], float)


def station(u):
    """Smooth point on the back at station index ``u``: centre, along, up (dorsal), (half width, above, below)."""
    p, q0, q1 = (curve(_TABLE, x) for x in (u, u - .02, u + .02))
    along = Vector((0, q1[0] - q0[0], q1[1] - q0[1])).normalized()
    return Vector((0, p[0], p[1])), along, Vector((0, along.z, -along.y)), tuple(max(.004, v) for v in p[2:])


RIBS = 3.4              # per station


def rib_lean(u, a):
    """Ribs sweep back as they go down: how far (in stations) ring ``u`` leans at angle ``a``. Zero away from the ribcage."""
    return .17 * smoothstep(9.2, 9.9, u) * smoothstep(12.2, 11.5, u) * (90 - min(160, max(20, a))) / 70


def ribs(u, a):
    """1 on a rib, -1 between two, fading out towards spine, belly, neck and loins."""
    return smoothstep(9.2, 9.7, u) * smoothstep(12.0, 11.5, u) * exp(-((a - 88) / 40) ** 2) * cos(2 * pi * RIBS * (u - rib_lean(u, a) - 9.2))


def flesh(u, a, p):
    """What lies under the hide: how far it stands out from the smooth barrel, metres. a: 0 top of the back, 180 belly."""
    def bump(at, wide, x=a):
        return exp(-((x - at) / wide) ** 2)
    size = min(1.0, _TABLE[int(min(u + .5, len(_TABLE) - 1)), 2] / .30)
    d = size * (.022 * bump(0, 9) - .012 * bump(20, 10) + .014 * bump(42, 15))                             # backbone between two cords of muscle
    d += .017 * ribs(u, a)
    d += .040 * bump(50, 15) * bump(9.15, .40, u) - .040 * bump(92, 30) * bump(9.62, .32, u)               # hip bone, hollow flank
    d += .040 * bump(46, 17) * bump(11.05, .50, u)                                                       # shoulder blade
    neck = smoothstep(12.4, 13.4, u)
    d += neck * size * (.020 * bump(58, 16) - .022 * bump(86, 11) + .018 * bump(112, 13))                  # neck cords
    d += neck * .012 * cos(2 * pi * 2.5 * u) * (.12 + .88 * smoothstep(90, 140, a)) * (.6 + .9 * rough(p, .25, 7))                       # loose skin, folded
    d += .045 * bump(180, 26) * bump(15.6, 1.0, u)                                                       # dewlap
    return d + .035 * size * (.25 + .75 * size) * rough(p, .22) * .4 + .004 * rough(p, .07, 2)


def surface(u, angle, lift=0.0):
    """Point and outward normal on the body. angle: 0 = top of the back, 90 = its left, 180 = belly."""
    c, _, up, (w, above, below) = station(u)
    a = radians(angle)
    h = above if cos(a) >= 0 else below
    n = (Vector((1, 0, 0)) * (sin(a) / w) + up * (cos(a) / h)).normalized()
    p = c + Vector((sin(a) * w, 0, 0)) + up * (cos(a) * h)
    return p + n * (lift + flesh(u, abs((angle + 180) % 360 - 180), p)), n


def _bone_after(i):
    """The joint that moves the stretch between stations i and i + 1."""
    i = min(max(i, 0), len(STATIONS) - 1)
    return STATIONS[i][0] if i >= AT["pelvis"] else STATIONS[i + 1][0]


def on_back(u):
    """Skin weights at station ``u``: every joint blends into the next over their whole length."""
    i = min(int(u), len(STATIONS) - 1)
    f = u - i
    if f < .5:
        return _bone_after(i - 1), _bone_after(i), .5 + f
    return _bone_after(i), _bone_after(i + 1), f - .5


def lookup(points, skins):
    """Weights by nearest known point, for surfaces that know their own layout. The lists may still be filling."""
    table = []

    def weights(p):
        if len(table) != len(points):
            table[:] = [tuple(q) for q in points]
            weights.grid = np.array(table, float)
        return skins[int(np.argmin(((weights.grid - np.array(p)) ** 2).sum(1)))]
    return weights


def bend(rig, joints, soft=.07):
    """Weights along a limb: nearest stretch of the joint line, blended around each joint."""
    pts = [rig[j] for j in joints]

    def weights(p):
        p = Vector(p)
        best = None
        for i in range(len(pts) - 1):
            d = pts[i + 1] - pts[i]
            t = min(1.0, max(0.0, (p - pts[i]).dot(d) / d.length_squared))
            away = (p - pts[i] - d * t).length
            if best is None or away < best[0] - 1e-6:
                best = (away, i, t * d.length, d.length)
        _, i, s, ln = best
        if s < soft and i > 0:
            return joints[i - 1], joints[i], smoothstep(-soft, soft, s)
        if ln - s < soft:
            return joints[i], joints[i + 1], smoothstep(-soft, soft, s - ln)
        return joints[i], joints[i], 0.0
    return weights


# ------------------------------------------------------------------------ wings
def fan(lead, trail, spread):
    """[(direction, trailing side)] of the four fingers."""
    lead = Vector(lead).normalized()
    trail = Vector(trail)
    trail = (trail - lead * trail.dot(lead)).normalized()
    out = []
    for i in range(4):
        a = radians(spread * i / 3)
        out.append((lead * cos(a) + trail * sin(a), trail * cos(a) - lead * sin(a)))
    return out


def spur_dir(last_finger):
    return (Vector(last_finger) * .55 + Vector((-.05, -.10, -.62))).normalized()


class DragonRig(Rig):
    def __init__(self):
        y = {name: Vector((0, a, b)) for name, a, b, *_ in STATIONS}
        j = {"root": (None, (0, 0, 0)), "pelvis": ("root", y["pelvis"]), "spine": ("pelvis", y["spine"]), "chest": ("spine", y["chest"])}
        for i in range(NECK):
            j[f"neck.{i}"] = (f"neck.{i - 1}" if i else "chest", y[f"neck.{i}"])
        j["head"] = (f"neck.{NECK - 1}", y["head"])
        j["jaw"] = ("head", y["head"] + Vector((0, -.055, .02)))
        for i in range(TAIL):
            j[f"tail.{i}"] = (f"tail.{i - 1}" if i else "pelvis", y[f"tail.{i}"])
        dirs = fan(OPEN["lead"], OPEN["trail"], OPEN["fan"])
        for s, k in ((".L", 1), (".R", -1)):
            m = lambda v: (v[0] * k, v[1], v[2])                                      # noqa: E731,B023
            j["lid" + s] = ("head", m(y["head"] + EYE))
            j["frill" + s] = ("head", m(y["head"] + Vector((.12, .02, -.02))))
            for name, parent, pos in (
                    ("arm", "chest", (.300, 1.00, .42)), ("fore", "arm", (.420, .62, .22)), ("paw", "fore", (.410, .135, .44)),
                    ("thigh", "pelvis", (.270, 1.00, -.46)), ("shin", "thigh", (.440, .66, -.22)), ("hock", "shin", (.430, .37, -.66)),
                    ("foot", "hock", (.430, .105, -.54))):
                j[name + s] = (parent if parent in ("chest", "pelvis") else parent + s, m(pos))
            shoulder = Vector((.235, 1.255, .20))
            elbow = shoulder + Vector(OPEN["hum"]).normalized() * HUM
            wrist = elbow + Vector(OPEN["ulna"]).normalized() * ULNA
            j["wing" + s] = ("chest", m(shoulder))
            j["ulna" + s] = ("wing" + s, m(elbow))
            j["spur" + s] = ("ulna" + s, m(elbow))
            for i, (d, _) in enumerate(dirs):
                j[f"finger{i}{s}"] = ("ulna" + s, m(wrist))
                j[f"tip{i}{s}"] = (f"finger{i}{s}", m(wrist + d * FINGERS[i] * KNUCKLE))
        for i in range(FIRE):
            j[f"fire.{i}"] = ("spine", (0, 1.0, -.42))
        super().__init__(j)


# ----------------------------------------------------------------------- posing
def solve(rig, pose):
    q = {**BASE, **pose}
    p = Poser(rig)
    p.move("root", q["root"])
    p.rotate("root", *q["root_r"])
    p.move("pelvis", q["body"])
    p.rotate("pelvis", *q["body_r"])
    p.rotate("spine", *q["spine_r"])
    p.rotate("chest", *q["chest_r"])
    root = p.world_rot("root")
    for i in range(TAIL):
        p.rotate(f"tail.{i}", q["tail_p"][i], q["tail_y"][i])
    for i in range(NECK):
        p.rotate(f"neck.{i}", q["neck_p"][i], q["neck_y"][i])
    lay = min(1.0, max(0.0, q["lay"]))
    if lay > .001:
        _lay(p, rig, [f"neck.{i}" for i in range(NECK)] + ["head"], (0, 0, 1), LAY_NECK, lay)
        _lay(p, rig, [f"tail.{i}" for i in range(TAIL)], (0, 0, -1), LAY_TAIL, lay)
    p.set_world_rot("head", root @ turn(*q["head"]).to_quaternion())
    p.rotate("jaw", q["jaw"] - JAW_REST)
    for s, k in (("L", 1), ("R", -1)):
        p.rotate("frill." + s, yaw=q["frill"] * k)
        p.local["lid." + s] = Quaternion(turn(0, EYE_YAW * k, 0) @ Vector((1, 0, 0)), radians(q["lid"]))
        _legs(p, rig, q, s, k, root)
        _wing(p, rig, q, s, k, root)
    _fire(p, rig, q["fire"])
    return p


def _legs(p, rig, q, s, k, root):
    side = lambda v: Vector((v[0] * k, v[1], v[2]))                                    # noqa: E731
    sprawl = q["sprawl"]
    # Front: the paw rolls over its ball or heel, so the claws never sink.
    toe = q["front_toe_" + s]
    r = root @ turn(toe, 8 * k + 25 * k * sprawl, 0).to_quaternion()
    hinge = Vector((0, -.135, .33 if toe > 0 else -.06))
    rest = rig["paw." + s] + hinge
    ground = p.world_pos("root", rest + side(q["front_" + s]))
    p.ik("arm." + s, "fore." + s, "paw." + s, ground - r @ hinge, root @ side((.35 + 1.2 * sprawl, .1 + .2 * sprawl, -1 + sprawl * .4)), (0, 0, 1))
    p.set_world_rot("paw." + s, r)
    # Hind: toes stay flat while the long foot bone rocks over them.
    toe = q["hind_toe_" + s]
    move = side(q["hind_" + s])
    foot = p.world_pos("root", rig["foot." + s] + move)
    flat = root @ turn(max(0, toe - 45), 12 * k + 25 * k * sprawl, 0).to_quaternion()
    rock = root @ turn(toe, 0, 0).to_quaternion()
    p.ik("thigh." + s, "shin." + s, "hock." + s, foot - rock @ (rig["foot." + s] - rig["hock." + s]),
         root @ side((.30 + 1.1 * sprawl, .1 + .25 * sprawl, 1 - .5 * sprawl)), (0, 0, -1))
    p.set_world_rot("hock." + s, rock)
    p.set_world_rot("foot." + s, flat)


def _wing(p, rig, q, s, k, root):
    side = lambda v: Vector((v[0] * k, v[1], v[2]))                                    # noqa: E731
    space = p.world_rot("chest").slerp(root, min(1.0, max(0.0, q["level"])))
    to = lambda v: space @ side(v)                                                     # noqa: E731
    back = Vector((0, 0, -1))
    p.aim("wing." + s, rig["ulna." + s] - rig["wing." + s], back, to(q["hum_" + s]), to(q["trail_" + s]))
    p.aim("ulna." + s, rig["finger0." + s] - rig["ulna." + s], back, to(q["ulna_" + s]), to(q["trail_" + s]))
    rest = fan(OPEN["lead"], OPEN["trail"], OPEN["fan"])
    now = fan(q["lead_" + s], q["trail_" + s], q["fan_" + s])
    for i in range(4):
        p.aim(f"finger{i}.{s}", side(rest[i][0]), side(rest[i][1]), to(now[i][0]), to(now[i][1]))
        # Curl the outer half towards the hollow of the wing.
        under = -side(rest[i][0].cross(rest[i][1]))
        axis = side(rest[i][0]).cross(under)
        p.local[f"tip{i}.{s}"] = Quaternion(axis, radians(q["cup_" + s] * (1 + .15 * i)))
    p.aim("spur." + s, side(spur_dir(rest[3][0])), side(rest[3][0].cross(rest[3][1])), to(spur_dir(now[3][0])), to(now[3][0].cross(now[3][1])))


# Lying on the ground: compass heading of each bone in degrees (0 = the way that chain points at rest).
LAY_NECK = (4, -14, -38, -52, -36)
LAY_TAIL = (8, 20, 34, 42, 36, 20, -4, -30)
LAY_HEAD = .31          # chin on the ground


def _lay(p, rig, chain, forward, headings, amount):
    """Drape a chain of joints along the ground, each held up by its own thickness."""
    names = chain if chain[-1] != "head" else chain[:-1]
    ends = [rig[n] for n in names[1:]] + [Vector((0, *STATIONS[AT["tip"]][1:3])) if chain[-1] != "head" else rig["head"]]
    for i, name in enumerate(names):
        at = p.world_pos(name)
        bone = ends[i] - rig[name]
        end_station = chain[i + 1] if i + 1 < len(chain) else "tip"
        row = STATIONS[AT[end_station]]
        want = LAY_HEAD if end_station == "head" else row[5] + .045
        drop = max(-.86, min(.5, (want - at.y) / bone.length))
        a = radians(headings[i])
        flat = Vector((sin(a), 0, cos(a) * forward[2])) * (1 - drop * drop) ** .5
        free = p.local[name].copy()
        up = station(AT[name])[2]
        p.aim(name, bone, up, flat + Vector((0, drop, 0)), (0, 1, 0))
        p.local[name] = free.slerp(p.local[name], amount) if free.dot(p.local[name]) >= 0 else free.slerp(-p.local[name], amount)


# Fire: (distance from the mouth, sideways, up, delay) of each tongue. Pale and thin near the teeth, wide and red far out.
FLAMES = [(-.04, 0, 0, .00), (.18, .02, .01, .03), (.38, -.03, .02, .08), (.36, .09, -.02, .10), (.42, -.10, -.01, .12),
          (.68, .06, .06, .20), (.74, -.09, -.04, .24), (.94, .15, .00, .32), (.98, -.14, .05, .36), (1.14, .01, .02, .46)]


def _fire(p, rig, f):
    """f: 0 = hidden inside the ribs, 1 = the whole stream is out, 1 to 2 = it burns, past 2 it rolls away along the ground and sinks."""
    if f <= 0:
        return
    face = p.world_rot("head") @ turn(3).to_quaternion()
    mouth = p.world_pos("head", (0, -.06, .52))
    ribs, ribs_at = p.world_rot("spine").inverted(), p.world_pos("spine")
    spent = max(0.0, f - 2)
    for i, (far, x, y, wait) in enumerate(FLAMES):
        grown = .12 + .88 * min(1.0, max(0.0, (f - wait) / .50))
        name, beat = f"fire.{i}", sin(f * 41 + i * 2.3)
        aim = face @ turn(-70 * y + 4 * beat, 55 * x + 5 * sin(f * 33 + i * 4.1)).to_quaternion()
        spot = mouth + face @ Vector((x * grown, y * grown, far * grown * (1 + .06 * beat) + .8 * min(1, spent)))
        spot.y -= 4.0 * spent ** 1.5
        p.local[name] = ribs @ aim @ turn(0, 0, 50 * f + 40 * i).to_quaternion()
        p.shift[name] = ribs @ (spot - ribs_at) - (rig[name] - rig["spine"])


def clip(rig, seconds, frames, base, impact=0.0):
    """One-shot from key poses (see rig.keys)."""
    lanes = keys(seconds, frames, base={**BASE, **base}, impact=impact)
    return Clip(seconds, lambda t: solve(rig, {k: v for k, v in lanes.pose(t).items() if k in BASE}), False, impact)

