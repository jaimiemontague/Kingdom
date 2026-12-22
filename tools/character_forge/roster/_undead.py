"""Shared by the undead: a planted scuttle, rattles, loose joints and falling to pieces."""
from math import floor, pi, radians, sin, tanh

from mathutils import Vector

from kit import smoothstep, turn
from rig import BASE, Clip, keys, solve


def noise(i, seed=0.0):
    """Repeatable 0..1 scatter for tears, chips and tufts."""
    v = sin(i * 12.9898 + seed * 78.233) * 43758.5453
    return v - floor(v)


def snap(x, hard=2.6):
    """A sine that hurries through the middle and waits at the ends: puppet timing."""
    return tanh(hard * x) / tanh(hard)


def shake(t, cycles, seed=0.0):
    """Rattle that still loops: whole ``cycles`` per clip, two frequencies beating together."""
    return .6 * sin(2 * pi * (cycles * t + seed)) + .4 * sin(2 * pi * ((cycles + 2) * t + seed * 1.7))


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def gait(rig, stance, body, *, stride, seconds, plant=(.38, .38), lift=(.20, .20), lead=-.03, crouch=.03, heel=(14, 14), push=(40, 40), drag=(0, 0), swing=(6, 6)):
    """Two planted steps per loop at any stride. The hips sink just enough for the standing leg to reach the ground.

    Pairs are (left, right). plant: share of the loop the foot stands still on the ground. body(t) -> pose keys on top
    of the stance. drag 0..1: the foot is hauled along the ground instead of lifted.
    """
    st = {**BASE, **rig.stance, **stance}

    def foot(t, k):
        t %= 1.0
        p, reach = plant[k], stride * plant[k] / 2
        if t < p:
            u = t / p
            toe = -heel[k] * (1 - smoothstep(0, .25, u)) + push[k] * smoothstep(.55, 1, u)
            return lead + reach - 2 * reach * u, 0.0, toe, True
        u = (t - p) / (1 - p)
        rise = lift[k] * sin(pi * u ** .8) ** 1.15 * (1 - drag[k])
        toe = push[k] + swing[k] * sin(pi * u) - (push[k] + heel[k]) * smoothstep(.45, 1, u) ** (1 + drag[k])
        return lead - reach + 2 * reach * smoothstep(0, 1, u), rise, toe, False

    def pose(t):
        q = {**st, **body(t)}
        feet = {}
        for k, side in enumerate("LR"):
            z, y, toe, down = foot(t + .5 * k, k)
            q["foot_" + side] = add(q["foot_" + side], (0, y, z))
            q["toe_" + side] = toe
            ankle = .09 + max(0, sin(radians(toe))) * .13 + max(0, sin(radians(-toe))) * .06
            feet[side] = (ankle, down)
        for _ in range(6):
            p = solve(rig, q)
            float_ = max([p.world_pos("foot." + n).y - a for n, (a, down) in feet.items() if down] or [0])
            if float_ < 5e-4:
                break
            q["hips"] = add(q["hips"], (0, -float_ * 1.4 - .001, 0))
        q["hips"] = add(q["hips"], (0, -crouch, 0))
        return q
    return Clip(seconds, pose, True, travel=stride)


def with_bones(rig, clip, fn):
    """Wrap a clip: fn(poser, t) nudges single joints after the body is solved (rattles, loose skulls, props)."""
    def pose(t):
        q = clip.pose(t)
        p = q if not isinstance(q, dict) else solve(rig, q)
        fn(p, t)
        return p
    return Clip(clip.seconds, pose, clip.loop, clip.impact, clip.travel)


def rattle(p, t, amount, cycles=5):
    """Loose joints knocking about."""
    for i, (joint, k) in enumerate((("head", 1.0), ("jaw", 1.6), ("chest", .5), ("forearm.L", .8), ("hand.R", .9), ("shin.L", 0), ("neck", .5))):
        if k and joint in p.local:
            p.rotate(joint, amount * k * shake(t, cycles, i * .37), amount * k * .6 * shake(t, cycles + 1, i * .61), amount * k * .8 * shake(t, cycles, i * .23 + .4))


def put(p, joint, pos, q):
    """Place a joint anywhere in the world, whatever its parent is doing. Do parents first."""
    parent = p.rig.parent[joint]
    q0, at = p.world_rot(parent), p.world_pos(parent)
    p.local[joint] = q0.inverted() @ q
    p.shift[joint] = q0.inverted() @ (Vector(pos) - at) - (p.rig[joint] - p.rig[parent])


class _Fixed(dict):
    """Joint rotations the cloth simulation may read but not overwrite."""

    def __setitem__(self, key, value):
        pass


def hold_cloth(p):
    p.local = _Fixed(p.local)
    return p


def lowest(s, joint, q):
    """Lowest point under a joint's origin when its rigid parts are turned by q."""
    o = s.rig[joint]
    low = 0.0
    for part in s.parts:
        for v, (a, b, w) in zip(part["pos"], part["skin"]):
            if a == joint and (b == joint or w < .5) or (b == joint and w >= .5):
                low = min(low, (q @ (Vector(v) - o)).y)
    return low


def collapse(rig, s, seats, *, seconds=1.25, jolt=None, cloth=None, release=.16, gravity=13.0):
    """Falls to pieces: every joint in ``seats`` drops to its own resting place and bounces.

    seats: [(joint, x, z, (pitch, yaw, roll), lift), ...], parents before children. Heights are measured from the
    sculpted parts, so each piece ends up lying on the ground, or ``lift`` metres above it if it lies on others.
    cloth: {joint: (pitch, yaw, roll)} final turn of hanging cloth against its parent.
    """
    st = {**BASE, **rig.stance}
    jolted = {**st, **(jolt or dict(hips=add(st["hips"], (0, .02, -.05)), spine=add(st["spine"], (-16, 6, 0)), head=add(st["head"], (-22, 14, 10)),
                                    arm_L=add(st["arm_L"], (.25, .35, .10)), arm_R=add(st["arm_R"], (.25, .30, .05)), jaw=(26, 0, 0)))}
    lead_in = keys(seconds, [(0, {}), (release * .75 / seconds, jolted, "stop"), (1, jolted, "stop")], base=st)
    start = solve(rig, jolted)
    ends = {}
    for joint, x, z, rot, lift in seats:
        q = turn(*rot).to_quaternion()
        ends[joint] = (Vector((x, lift - lowest(s, joint, q), z)), q)
    cloth = cloth or {}

    def pose(t):
        now = t * seconds
        p = solve(rig, lead_in.pose(t))
        for i, (joint, *_rest) in enumerate(seats):
            a, qa = start.world_pos(joint), start.world_rot(joint)
            b, qb = ends[joint]
            begin = release + .035 * noise(i, 3)
            if now <= begin:
                put(p, joint, a, qa) if now > release else None
                continue
            fall = max(.10, (2 * max(.01, a.y - b.y) / gravity) ** .5)
            u = (now - begin) / fall
            flat = min(1.0, u / 1.25)
            flat = 1 - (1 - flat) ** 1.6
            y = a.y + (b.y - a.y) * min(1, u) ** 2
            if u > 1:
                late, high = now - begin - fall, .10 * max(0, a.y - b.y)
                hop = 2 * (2 * high / gravity) ** .5
                if late < hop:
                    y += 4 * high * (late / hop) * (1 - late / hop)
                elif late < hop * 1.5:
                    v = (late - hop) / (hop * .5)
                    y += high * v * (1 - v)
            put(p, joint, (a.x + (b.x - a.x) * flat, y, a.z + (b.z - a.z) * flat), qa.slerp(qb, smoothstep(0, 1, flat)))
        settle = smoothstep(release, release + .42, now)
        for joint, rot in cloth.items():
            p.local[joint] = p.local[joint].slerp(turn(*rot).to_quaternion(), settle)
        return hold_cloth(p)
    return Clip(seconds, pose, False)


def lights_out(p, k, back=.05):
    """Sink the glowing eyes into the skull: k = 1 is dark."""
    p.move("eyes", (0, 0, -back * k))
