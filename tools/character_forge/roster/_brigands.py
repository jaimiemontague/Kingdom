"""Shared by the bandit and his lord: fur and hair in single locks, wrapped rags, hacked blades, hidden faces thrown away."""
from math import cos, sin

from mathutils import Vector
import numpy as np

from body import HEAD
from kit import M, mix, ragged, rough, tint
from roster._commonfolk import edged, noise


def scatter(i, seed=0):
    """Repeatable, -1 to 1."""
    return 2 * noise(i, seed) - 1


def lock(s, path, width, color, bone, *, flat=.55, out=(0, 0, 1), sides=4, tip=.06, grain="y", **kw):
    """One flattened wisp of hair or fur along path, thick near the root and drawn out to a point."""
    n = len(path) - 1
    fat = [.16, *(1.0 - .42 * ((i - 1) / max(1, n - 1)) ** 1.5 for i in range(1, n)), tip]
    s.limb([(p, (width * k, width * k * flat)) for p, k in zip(path, fat)], color, bone, sides=sides, front=out, cap=(False, True),
           **{"crease": 75, "grain": grain, "ao": .8, **kw})


def fur(s, skin, tiers, color, bone, *, width=.022, lay=.020, stray=.35, seed=0, tone=(.62, 1.25), tip=None, span=(0, 1), ends=.45, **kw):
    """Overlapping locks over a surface. skin(u, v) -> point, u round (0 to 1), v from the roots down; tiers = [(locks, v from, v to), ...]."""
    e = .01
    for k, (count, v0, v1) in enumerate(tiers):
        for i in range(count):
            r = [scatter(i, seed + 10 * k + j) for j in range(5)]
            u = span[0] + (span[1] - span[0]) * (i + .5 + .45 * r[0]) / count
            drift = stray * r[1] / count * (span[1] - span[0])
            a, long = max(0, v0 + .10 * r[2] * (v1 - v0)), (v1 - v0) * (1 + ends * r[3])
            path = []
            for f, h in ((0, 0), (.32, 1), (.70, .85), (1, .15 + .5 * abs(r[4]))):
                p = Vector(skin(u + drift * f * f, a + long * f))
                du, dv = Vector(skin(u + drift * f * f + e, a + long * f)) - p, Vector(skin(u + drift * f * f, a + long * f + e)) - p
                path.append((p + du.cross(dv).normalized() * lay * h * (1 + .4 * r[2]), du.cross(dv)))
            shade = tint(color, tone[0] + (tone[1] - tone[0]) * noise(i, seed + 10 * k + 7))
            if tip and noise(i, seed + 10 * k + 8) > .55:
                shade = mix(shade, tip, .55)
            lock(s, [p for p, _ in path], width * (1 + .30 * r[4]), shade, bone, out=path[1][1], **kw)


def bindings(s, path, radius, color, bone, *, turns=5, tilt=.010, seed=0, sides=11, stain="#4a2a1c", **kw):
    """Rag wound round a limb, each turn overlapping the last. path(t) and radius(t), t from 0 to 1."""
    rows = []
    for i in range(turns):
        for f, k in ((0, .97), (.12, 1.10), (.92, 1.03)):
            t = (i + f) / turns
            rows.append((path(t), radius(t) * k * (1 + .05 * scatter(i, seed))))
    color = M.default("cloth", color)

    def soiled(p, c):
        return mix(c, stain, .75 * max(0, min(1, 2.2 * rough(p, .07, seed + 3) - .35)))
    s.limb(rows, [tint(color, .55 if i % 3 == 0 else .88 + .16 * noise(i, seed)) for i in range(len(rows) - 1)], bone, sides=sides, crease=32, paint=soiled,
           lift=lambda a, t: tilt * cos(a + seed + 2.1 * int(t * turns * .999)), **kw)


def rag_end(s, start, end, width, color, bone, *, out=(0, 0, 1), curl=.012, seed=0):
    """A loose strip hanging from a knot, frayed at the tip."""
    a, b = Vector(start), Vector(end)
    side = (b - a).cross(Vector(out)).normalized()
    s.sheet(lambda u, v: a.lerp(b, v * (1 - .16 * ragged(u, 3, seed))) + side * ((u - .5) * width * (.7 + .5 * v)) + Vector(out) * curl * sin(5 * v + 2 * u + seed) * v,
            3, 4, .005, M.default("cloth", color), bone, dirt=1.3)


def hacked(s, rows, thick, color, edge, bone, *, steps=26, bite=.010, big=(), seed=0, **kw):
    """``_commonfolk.edged`` for steel that has met other steel: rows resampled, the edge nicked all along.

    big: [(z, depth), ...] for the bites somebody would remember.
    """
    table = np.array([(*r[:3], r[3] if len(r) > 3 else thick) for r in rows], float)
    zs = sorted({*np.linspace(table[0, 0], table[-1, 0], steps), *(z + d for z, deep in big for d in (-.55 * deep, 0, .55 * deep))})
    out = []
    for i, z in enumerate(zs):
        back, far, t = (float(np.interp(z, table[:, 0], table[:, k])) for k in (1, 2, 3))
        nick = bite * max(0, scatter(i, seed)) ** 1.5 * (0 < i < len(zs) - 1)
        nick += sum(deep * max(0, 1 - abs(z - at) / (.5 * deep)) for at, deep in big)
        out.append((z, back, max(back + .006, far - nick), t))
    edged(s, out, thick, M.default("metal", color), M.default("metal", edge), bone, **kw)


def cull(s, first, hidden):
    """Throw away triangles nobody can see, in every part made since ``first``. hidden(middle, normal) in sculpt metres."""
    for part in s.parts[first:]:
        tri = part["pos"][part["corners"]].reshape(-1, 3, 3)
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        keep = np.repeat([not hidden(m, q) for m, q in zip(tri.mean(1), n)], 3)
        part["mats"] = [m for m, k in zip(part["mats"], keep) if k]
        for name in ("corners", "normals", "cols", "worn"):
            part[name] = part[name][keep]
    s.parts[first:] = [p for p in s.parts[first:] if len(p["corners"])]


def cull_head(s, first, hidden, scale=1.0):
    """``cull`` for things built in ``head_space``: hidden(x, y, z) in its units."""
    joint, k = np.array(s.rig["head"]), np.array(HEAD) * scale
    cull(s, first, lambda m, n: hidden(*((m - joint) / k)))


def lined(s, first, axis=(0, 0)):
    """Drop the inside faces of cloth lying on the body: those that look at the upright line through (x, z)."""
    cull(s, first, lambda m, n: n[0] * (m[0] - axis[0]) + n[2] * (m[2] - axis[1]) < 0 and abs(n[1]) < 3 * np.hypot(n[0], n[2]))
