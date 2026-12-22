"""Trees. Sculpted in metres, exported at a third of that: a tile is about three metres.

A broadleaf crown is a handful of separate lobes, each at the end of its own limb, with sky and dark
between them. The game turns every tree its own way and looks down on it, so all sides matter
equally, tops most and undersides hardly at all.
"""
from math import cos, pi, sin, sqrt

from mathutils import Vector

from kit import M, Build, mix, rough, smoothstep, tint
from roster import model

SCALE = .333
GOLDEN = pi * (3 - sqrt(5))


# ---- wood ---------------------------------------------------------------------------
def stem(b, points, bark, *, roots=5, flare=1.7, spread=2.8, sides=9, per=3, lump=.09, upper=None):
    """A trunk through [((x, y, z), radius), ...]: fluted low down, each flute running out into a root.

    upper: (colour, height where it starts, height where it has taken over) for bark that changes on the way up."""
    spin = b.rng.random() * 6
    bark = M.bark(bark)

    def weathered(p, c):
        return mix(c, upper[0], smoothstep(upper[1], upper[2], p[1] + .3 * rough(p, .4)))

    def fluted(a, t):
        low = max(0.0, 1 - t * 4) ** 1.5
        return 1 + lump * sin(3 * a + spin + 5 * t) + lump * .6 * sin(5 * a - 7 * t) + low * (flare - 1) * (.5 + .5 * cos(roots * (a - spin)))
    n = len(points)
    path = []
    for i, (p, r) in enumerate(points):
        path.append((Vector(p), r))
        if i < n - 1:
            q, s = Vector(points[i + 1][0]), points[i + 1][1]
            path += [(Vector(p).lerp(q, k / per) + Vector((b.vary(r * .16), 0, b.vary(r * .16))), r + (s - r) * k / per) for k in range(1, per)]
    b.limb([(tuple(p), r) for p, r in path], bark, sides=sides, shape=fluted, dent=(points[0][1] * .10, points[0][1] * 1.3), crease=62, grain="y",
           cap=(False, True), paint=weathered if upper else None)
    (x, y, z), r = points[0]
    for k in range(roots):
        a = spin + 2 * pi * k / roots
        c, s, out = -sin(a), cos(a), r * spread * b.rng.uniform(.75, 1.2)
        side = b.vary(.5) * r
        b.tube([(x + c * r * .5, y + r * 1.5, z + s * r * .5), (x + c * r * 1.55, y + r * .62, z + s * r * 1.55), (x + c * out + s * side, y - r * .1, z + s * out - c * side)],
               [r * .34, r * .30, r * .12], bark, sides=5, per=1, crease=75, cap=(False, False), grain="y")


def limb(b, start, end, r, bark, *, thin=.45, crook=.16, steps=3, sides=5):
    """One crooked bough. Returns the points it passes through."""
    a, z = Vector(start), Vector(end)
    ln = (z - a).length
    pts = [a.lerp(z, k / steps) + (Vector((b.vary(crook), b.vary(crook) * .6, b.vary(crook))) * ln if 0 < k < steps else Vector())
           for k in range(steps + 1)]
    b.limb([(tuple(p), r * (1 - (1 - thin) * k / steps)) for k, p in enumerate(pts)], M.bark(bark), sides=sides, crease=80, cap=(False, True))
    return pts


def dead(b, start, end, r, bark="#8b8272", twigs=3):
    """A limb the leaves have left: silvered, snapped off, with a few claws."""
    pts = limb(b, start, end, r, bark, thin=.40, crook=.13, steps=4)
    way = (pts[-1] - pts[0]).normalized()
    for k in range(twigs):
        at = pts[1 + k % 3 + (k > 2)]
        limb(b, at, at + (way * .5 + Vector((b.vary(.8), b.rng.uniform(.2, .8), b.vary(.8)))) * (pts[-1] - pts[0]).length * .42, r * .42, bark, thin=.25, steps=2, sides=3)


def arms(b, fork, lobes, r, bark, twigs=2):
    """A bough into the heart of every lobe, from the nearest of the ``fork`` points, with twigs reaching for the lobe's skin."""
    for i, (c, size) in enumerate(lobes):
        c = Vector(c)
        start = min((Vector(f) for f in fork), key=lambda f: (f - c).length + max(0.0, f.y - c.y + .3) * 3)
        pts = limb(b, start, c, r * b.rng.uniform(.8, 1.15) * (1 if i < 5 else .8), bark, crook=.14)
        for _ in range(twigs):
            limb(b, pts[2], c + Vector((b.vary(1) * size[0], b.rng.uniform(.1, .9) * size[1], b.vary(1) * size[2])) * .85, r * .38, bark, thin=.3, steps=2, sides=3)


# ---- leaves -----------------------------------------------------------------------------
def clothe(b, lobes, spray, size, greens, *, thick=3.0, hang=.30, under=.35, bent=.4, wide=1.0, sway=1.0):
    """Leaves for a crown of lobes [((x, y, z), (rx, ry, rz)), ...].

    Sprays lie on each lobe like shingles, growing outward and hanging more towards its foot. Those buried in
    a neighbour are left out; those beneath one are dark. Two bigger, darker sprays inside make holes read as depth.
    thick: how many deep the sprays lie. under: how far below its middle a lobe is covered. bent: share with a drooping tip."""
    cs, rs = [Vector(c) for c, _ in lobes], [Vector(r) for _, r in lobes]
    mid = sum(cs, Vector()) / len(cs) - Vector((0, .4, 0))
    for me, (c, r) in enumerate(zip(cs, rs)):
        green = tint(greens[me % len(greens)], b.rng.uniform(.88, 1.12))
        spin = b.rng.random() * 6
        n = round(thick * 2 * pi * r.x * (r.y + r.z) / 2 * (1 + under) / size ** 2)
        for i in range(n):
            y = 1 - (1 + under) * (i + .3) / n
            a = spin + i * GOLDEN + b.vary(.3)
            flat = sqrt(max(0.0, 1 - y * y))
            d = Vector((flat * sin(a), y, flat * cos(a)))
            p = c + Vector((d.x * r.x, d.y * r.y, d.z * r.z)) * (1 + b.vary(.14))
            shade = .75 * max(0.0, .20 - y)
            for you in range(len(cs)):
                if you != me:
                    gap = cs[you] - p
                    near = Vector((gap.x / rs[you].x, gap.y / rs[you].y, gap.z / rs[you].z)).length
                    if near < .80:
                        break
                    shade += max(0.0, gap.normalized().dot((d * .5 + Vector((0, .9, 0))).normalized())) * .75 / near ** 2
            else:
                away = Vector((sin(a), 0, cos(a)))
                up = away + Vector((b.vary(.5), .35 * max(0.0, y) - hang * (1.3 - y) + b.vary(.25), b.vary(.5)))
                s = size * b.rng.uniform(.72, 1.22)
                light = d * .75 + (p - mid).normalized() * .45 + Vector((0, .3, 0))
                b.card(spray, p - up.normalized() * s * .58, up, s * wide, s, tint(mix(green, b.rng.choice(greens), .4), b.rng.uniform(.84, 1.16)),
                       face=d * .7 + Vector((b.vary(.35), .75, b.vary(.35))), normal=light, sway=sway, shelter=min(.85, shade), reach=.3,
                       curl=s * .22 if b.rng.random() < bent else 0)
        for a, y, spread, dark in ((spin, -.25, 1.9, .62), (spin + 2.2, .55, 1.4, .85)):
            up = Vector((sin(a), 0, cos(a)))
            s = max(r.x, r.z) * spread
            b.card(spray, c - up * s * .55 + Vector((0, r.y * y, 0)), up, s, s, tint(green, dark), face=(b.vary(.2), 1, b.vary(.2)), normal=(0, 1, 0), sway=.5,
                   shelter=1.35 - dark, reach=0)


def bare_twigs(b, lobes, count, length, bark):
    """Leafless twigs poking out of a thin crown."""
    for i in range(count):
        c, r = lobes[i % len(lobes)]
        a = b.rng.random() * 2 * pi
        out = Vector((sin(a), b.rng.uniform(.1, .8), cos(a)))
        at = Vector(c) + Vector((out.x * r[0], out.y * r[1], out.z * r[2])) * .6
        limb(b, at, at + out * length * b.rng.uniform(.7, 1.2), .020, bark, thin=.25, crook=.2, steps=2, sides=3)


def boughs(b, foot, top, reach, count, greens, *, droop=.45, width=.68, power=.85, gap=None, lean=(0, 0)):
    """A conifer's branches, laid in an uneven spiral from the ground up; each hangs over those below.

    reach: length of the lowest. gap(angle, t) -> 0..1.2 scales a branch: 0 leaves a hole in the outline."""
    for i in range(count):
        t = ((i + b.rng.random()) / count) ** 1.12
        y = foot + (top - foot) * t
        a = i * GOLDEN + b.vary(.35)
        full = reach * (1 - t) ** power + .17
        ln = full * b.rng.choice((.62, .80, .95, 1.0, 1.12)) * b.rng.uniform(.92, 1.08) * (gap(a, t) if gap else 1)
        if ln < .16:
            continue
        out = Vector((sin(a), 0, cos(a)))
        up = out + Vector((0, -droop * (1.05 - t * 1.25) + b.vary(.14), 0))
        short = 1 - min(1.0, ln / full)
        at = out * .03 + Vector((lean[0] * t, y, lean[1] * t))
        b.card("spruce", at, up, ln * width * b.rng.uniform(.85, 1.15), ln * 1.06, tint(b.rng.choice(greens), b.rng.uniform(.86, 1.14)),
               face=out * .35 + Vector((b.vary(.3), 1, b.vary(.3))), normal=out * .85 + Vector((0, .75, 0)), sway=.7, shelter=min(.7, .06 + short * 1.1), reach=0,
               curl=ln * .16 if ln > .60 else 0)


def leader(b, top, size, color, lean=(0, 0)):
    """The conifer's topmost shoot: two crossed sprays."""
    for face in ((1, .2, 0), (0, .2, 1)):
        b.card("spruce", (lean[0], top - size, lean[1]), (b.vary(.08), 1, b.vary(.08)), size * .75, size, color, face=face, normal=(.2, 1, .2), sway=.6, reach=0)


def snags(b, count, y0, y1, length, bark="#7d7263"):
    """Dead branch stubs low on a conifer's trunk."""
    for i in range(count):
        a, y = i * GOLDEN + b.vary(.5), b.rng.uniform(y0, y1)
        ln = length * b.rng.uniform(.5, 1.2)
        limb(b, (0, y, 0), (ln * sin(a), y - ln * .35, ln * cos(a)), .022, bark, thin=.3, steps=2, sides=3)


# ---- the trees -----------------------------------------------------------------------------
@model("environment/tree_oak_hearthwood.glb", scale=SCALE, ao_reach=1.2)
def oak():
    """An old field oak: short, thick, spreading, with a dead antler of a limb above the leaves."""
    b = Build(12)
    bark = "#64584a"
    stem(b, [((0, -.2, 0), .36), ((.07, .55, .03), .27), ((-.05, 1.15, .06), .26), ((.03, 1.75, 0), .13)], bark, roots=6, flare=1.75, lump=.13)
    lobes = [((1.10, 2.45, .28), (.60, .46, .58)), ((.30, 2.28, 1.10), (.62, .44, .56)), ((-.82, 2.66, .80), (.56, .46, .54)), ((-1.14, 2.32, -.32), (.54, .42, .58)),
             ((-.22, 2.72, -1.08), (.66, .46, .54)), ((.90, 3.02, -.74), (.52, .44, .52)), ((.28, 3.62, .15), (.68, .48, .62)), ((-.58, 3.32, -.30), (.50, .42, .48))]
    arms(b, [(-.03, 1.20, .04), (0, 1.45, .02)], lobes, .155, bark)
    dead(b, (-.1, 1.5, .1), (-1.30, 3.85, .55), .085)
    clothe(b, lobes, "oak", .70, ["#586538", "#4e5b33", "#626b3a", "#485432"], thick=4.8)
    b.tufts([(-.5, .2), (.5, .3), (.3, -.5)], 5, .40, "#66733a")
    return b


@model("environment/tree_default_hearthwood.glb", scale=SCALE, ao_reach=1.2)
def ash():
    """A forked ash: one tall mass, one lower to the side, a small third, and sky between them."""
    b = Build(7)
    bark = "#6f6757"
    stem(b, [((0, -.2, 0), .25), ((.03, .7, 0), .185), ((-.02, 1.45, .03), .165), ((-.12, 2.0, 0), .09)], bark, roots=5, flare=1.6)
    tall = limb(b, (-.02, 1.30, .03), (-.38, 3.3, -.15), .15, bark, steps=4, crook=.06, sides=6)
    low = limb(b, (-.03, 1.25, .02), (.78, 2.5, .30), .13, bark, steps=3, crook=.09, sides=6)
    lobes = [((-.30, 4.02, -.10), (.58, .46, .56)), ((-.86, 3.38, .18), (.54, .46, .54)), ((-.20, 3.25, -.72), (.56, .44, .50)), ((-.10, 3.30, .50), (.46, .40, .44)),
             ((1.02, 2.72, .42), (.56, .44, .56)), ((.92, 2.95, -.30), (.44, .38, .46)), ((-.55, 2.15, .85), (.44, .34, .42))]
    arms(b, [tall[2], tall[3], tall[4], low[2], low[3], (0, 1.5, 0)], lobes, .075, bark)
    clothe(b, lobes, "ash", .68, ["#5f6b44", "#55613c", "#687047", "#4d593b"], thick=5.0, wide=1.1)
    b.tufts([(-.4, .2), (.4, .2), (.2, -.4)], 5, .38, "#66733a")
    return b


@model("environment/tree_meadow_hearthwood.glb", scale=SCALE, ao_reach=1.0)
def birch():
    """A birch: white bark split with black, a slim stem and thin hanging whips."""
    b = Build(23)
    white, black = "#c3bdac", "#2e2a26"
    path = [((0, -.2, 0), .150), ((.05, .9, .02), .098), ((-.03, 2.0, .04), .080), ((.06, 3.2, 0), .052), ((.02, 4.3, 0), .020)]
    stem(b, path, "#4b453d", upper=(white, .15, .75), roots=4, flare=1.6, spread=2.4, sides=8, lump=.04)
    for k in range(20):                     # scars and peeling bands
        y = .30 + k * .115 + b.vary(.04)
        i = min(3, max(0, [y > p[1] for p, _ in path].count(True) - 1))
        (p, r), (q, s) = path[i], path[i + 1]
        t = (y - p[1]) / (q[1] - p[1])
        a, w, h = b.rng.random() * 2 * pi, b.rng.uniform(.4, .95), b.rng.uniform(.018, .050)
        c, rad = Vector(p).lerp(Vector(q), t), (r + (s - r) * t) * 1.07
        ring = [(c.x + rad * sin(a + u * w), y + v * h, c.z + rad * cos(a + u * w)) for u, v in ((-1, 0), (0, -1), (1, .2), (.1, 1))]
        b.solid(ring, [(0, 1, 2, 3)], M.plain(black if k % 4 else "#8d8069"), ao=0)
    lobes = [((.05, 4.25, 0), (.28, .36, .28)), ((.45, 3.62, .20), (.34, .38, .32)), ((-.42, 3.40, .25), (.34, .40, .34)), ((-.05, 3.45, -.50), (.34, .38, .32)),
             ((.58, 2.65, -.22), (.32, .36, .34)), ((-.52, 2.42, -.18), (.30, .34, .32)), ((.12, 2.62, .60), (.34, .34, .32))]
    arms(b, [p for p, _ in path[2:]] + [(.0, 2.6, .02), (.05, 3.6, 0)], lobes, .032, "#8f8878", twigs=1)
    clothe(b, lobes, "birch", .52, ["#747e48", "#687440", "#7e824a", "#606c3f"], thick=7.0, hang=1.2, under=.75, bent=.2, wide=1.15, sway=1.4)
    b.tufts([(-.3, .15), (.3, .2)], 4, .38, "#6d7a40")
    return b


@model("environment/tree_simple_hearthwood.glb", scale=SCALE, ao_reach=1.0)
def thorn():
    """A hawthorn on a windy rise: twisted trunk, everything combed to one side, half of it bare."""
    b = Build(41)
    bark = "#655a4d"
    stem(b, [((-.35, -.2, 0), .20), ((-.30, .45, .06), .15), ((-.02, .95, -.04), .135), ((.18, 1.35, .05), .11)], bark, roots=5, flare=1.6, spread=2.6, sides=8, lump=.16)
    lobes = [((.80, 2.15, .10), (.48, .30, .44)), ((.30, 2.62, -.30), (.50, .32, .44)), ((.20, 2.35, .55), (.44, .28, .40)), ((-.42, 2.72, .08), (.40, .28, .38)),
             ((.92, 1.70, -.45), (.34, .24, .34))]
    arms(b, [(.02, 1.0, 0), (.16, 1.3, .04)], lobes, .070, bark)
    dead(b, (-.1, .85, 0), (-.84, 1.80, .25), .045, twigs=4)
    clothe(b, lobes, "oak", .50, ["#626842", "#58603c", "#6c6c46", "#4e5638"], thick=3.6, hang=.25)
    bare_twigs(b, lobes, 14, .55, bark)
    b.tufts([(-.7, .15), (.1, .25)], 5, .36, "#6f7540")
    return b


@model("environment/tree_pinetall_hearthwood.glb", scale=SCALE, ao_reach=1.2)
def spruce():
    """A tall ragged spruce: hanging boughs, holes in its outline, dead stubs low down."""
    b = Build(31)
    top = 6.3
    stem(b, [((0, -.2, 0), .19), ((.03, 1.4, 0), .135), ((-.03, 3.6, .02), .080), ((0, top - .3, 0), .015)], "#5f5143", roots=5, flare=1.6, sides=7, per=2, lump=.05)
    snags(b, 8, .45, 1.35, .60)

    def gap(a, t):
        return min(1.1, .92 + .75 * (1 - t * t) * rough((2 * sin(a), t * 7, 2 * cos(a)), 1.0, 3))
    boughs(b, .95, top - .25, 1.04, 412, ["#4b5535", "#424c30", "#545d39", "#3b452d"], gap=gap, droop=.55, width=.54)
    leader(b, top + .05, .55, "#586240")
    b.tufts([(-.4, .2), (.4, .2)], 3, .36, "#59683a", spray="fern")
    return b


@model("environment/tree_pineround_hearthwood.glb", scale=SCALE, ao_reach=1.2)
def scots_pine():
    """A Scots pine: a long bare trunk, red higher up, and a few heavy limbs holding flat dark clouds of needles."""
    b = Build(17)
    red = "#83593f"
    stem(b, [((0, -.2, 0), .22), ((.05, 1.3, .03), .155), ((-.08, 2.7, -.03), .125), ((.06, 3.9, .03), .095), ((.18, 4.75, 0), .045)],
         "#5f5347", upper=(red, .8, 2.9), roots=5, flare=1.6, sides=8, lump=.06)
    lobes = [((.15, 5.05, .0), (.62, .22, .58)), ((.80, 4.45, .25), (.52, .20, .50)), ((-.62, 4.60, .30), (.54, .20, .50)), ((-.15, 4.30, -.72), (.54, .20, .46)),
             ((.15, 4.00, .82), (.46, .18, .42)), ((-.78, 3.55, -.25), (.44, .17, .42))]
    arms(b, [(-.08, 2.75, 0), (-.02, 3.3, 0), (.06, 3.9, .03), (.12, 4.4, 0)], lobes, .062, red)
    dead(b, (-.05, 2.45, 0), (.72, 2.62, .30), .035, "#8a7d6b", twigs=2)
    clothe(b, lobes, "pine", .56, ["#56613f", "#4b5637", "#60683f", "#455035"], thick=5.0, hang=.05, under=.2, bent=.2, sway=.7)
    b.tufts([(-.4, .2), (.4, .2)], 4, .36, "#6b7340")
    return b


@model("environment/tree_pinesmall_hearthwood.glb", scale=SCALE, ao_reach=1.0)
def young_fir():
    """A young fir, clothed to the ground, thinner on the side that grew in shade."""
    b = Build(53)
    top, lean = 4.15, (.10, .04)
    stem(b, [((0, -.2, 0), .11), ((.03, 1.6, 0), .075), ((lean[0], top - .2, lean[1]), .015)], "#5b5144", roots=4, flare=1.5, sides=6, per=2, lump=.04)

    def gap(a, t):
        return min(1.1, .98 + .22 * sin(a) + .55 * rough((2 * sin(a), t * 6, 2 * cos(a)), 1.0, 8))
    boughs(b, .36, top - .2, .73, 430, ["#5b6844", "#515e3e", "#646f47", "#4a563a"], gap=gap, droop=.34, width=.60, power=.62, lean=lean)
    leader(b, top + .05, .42, "#66744a", lean)
    b.tufts([(-.5, .3), (.5, .3)], 3, .32, "#66733a")
    return b
