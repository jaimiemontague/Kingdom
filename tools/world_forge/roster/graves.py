"""Graves: the old village graveyard, its overrun twin, and a lone hero's grave. ``crypts.py`` borrows the parts."""
from math import atan2, cos, degrees, hypot, pi, sin

from kit import (DARK_STONE, GLOW, M, OLD_TIMBER, SHINGLE, SLATE, STONE, TIMBER, Build, Vector, mix, np, rough, tint)
from roster import model

GREY = [M.stone(c) for c in ("#85827a", "#77746b", "#8f8b80", "#6b6b67", "#7f7a6e", "#857a68", "#676a6b")]
RUST = [M.metal(c) for c in ("#5f5047", "#54483f", "#6a5849")]
BONE = [M.bone(c) for c in ("#b5a988", "#a59877", "#c0b494")]
SOIL, WET, PIT = M.earth("#54442f"), M.earth("#30261b"), M.earth("#0f0c09")
DARK = M.plain("#0b0a08")
WAX = M.bone("#c9bd9c")
FLAME = M.plain("#ffcf6e")


# ---- stone --------------------------------------------------------------------------
def stones_along(b, p, q, size, colors=GREY, *, each=.6, face=(0, 0, 1), gap=.02, askew=.012):
    """A line of cut stones from ``p`` to ``q``: kerbs, copings, steps. size = (across, along ``face``)."""
    p, q = Vector(p), Vector(q)
    n = max(1, round((q - p).length / each))
    marks = [0.0]
    for _ in range(n):
        marks.append(marks[-1] + b.rng.uniform(.75, 1.25))
    way = (q - p) / marks[-1]
    for s, e in zip(marks, marks[1:]):
        off = Vector((b.vary(askew), b.vary(askew), b.vary(askew)))
        b.beam(p + way * s + off, p + way * e - way.normalized() * gap + off, b.pick(colors, .13), size=(size[0] * (1 + b.vary(.05)), size[1] * (1 + b.vary(.05))),
               face=face, bow=0, wear=.02)


def flag(b, at, x, z, color=None, *, thick=.10, tilt=2.5):
    """A cracked paving stone, lighter than ``b.slab``."""
    n = b.rng.choice((5, 6, 7))
    turn_ = b.rng.random() * 6
    pts = []
    for k in range(n):
        a = turn_ + 2 * pi * k / n + b.vary(.15)
        r = (abs(cos(a)) ** 4 + abs(sin(a)) ** 4) ** -.25 * b.rng.uniform(.86, 1.04)
        pts.append((x / 2 * r * cos(a), z / 2 * r * sin(a)))
    with b.at(at, rot=(-90 + b.vary(tilt), b.vary(tilt), 0)):
        b.plate(pts, thick, color or b.pick(GREY, .13), bevel=.022)


def _outline(kind, w, h):
    x = w / 2
    foot = [(-x, 0), (x, 0)]
    if kind == "round":
        return foot + [(x * cos(a), h - x * .8 + x * .8 * sin(a)) for a in np.linspace(0, pi, 9)]
    if kind == "shouldered":
        r, y = .64 * x, h - .64 * x
        return foot + [(x, y - .06 * h), (x * .90, y + .02)] + [(r * cos(a), y + .03 + r * sin(a)) for a in np.linspace(0, pi, 7)] + [(-x * .90, y + .02), (-x, y - .06 * h)]
    if kind == "pointed":
        side = [(x * (1 - t ** 1.9), h - .62 * w * (1 - t)) for t in np.linspace(0, 1, 6)]
        return foot + side + [(-a, y) for a, y in side[-2::-1]]
    if kind == "gabled":
        y = h - .55 * x
        return foot + [(x, y - .08), (x * 1.16, y), (x * 1.10, y + .09), (0, h), (-x * 1.10, y + .09), (-x * 1.16, y), (-x, y - .08)]
    if kind == "cross":
        s, c = w * .15, h * .68
        right = [(s * 1.35, 0), (s, c - s), (x, c - s * 1.3), (x, c + s * 1.3), (s, c + s), (s * 1.3, h)]
        return [(-s * 1.35, 0)] + right + [(-a, y) for a, y in right[:0:-1]]
    return foot + [(x * .96, h * .62), (x * .70, h * .93), (x * .10, h), (-x * .55, h * .90), (-x * .98, h * .66)]      # "rough"


def _weathered(b, pts, wander, bites):
    """Edges that wander, and a few corners knocked off."""
    out = []
    for p, q in zip(pts, pts[1:] + pts[:1]):
        out.append(p)
        if hypot(q[0] - p[0], q[1] - p[1]) > .5 and (p[1] or q[1]):
            out.append(((p[0] + q[0]) / 2, (p[1] + q[1]) / 2))
    top = max(y for _, y in pts)
    out = [(x + b.vary(wander), y + b.vary(wander)) if y > 0 else (x, y) for x, y in out]
    for _ in range(bites):
        i = b.rng.choice([i for i, p in enumerate(out) if p[1] > top * .55])
        k = b.rng.uniform(.80, .90)
        out[i] = (out[i][0] * k, top * .5 + (out[i][1] - top * .5) * k)
    return out


def _snap(b, pts, y, slope):
    """Break an outline along a slanting, jagged line. Returns the standing part and the fallen part."""
    halves = []
    for sign in (1, -1):
        out = []
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            d0, d1 = sign * (y + slope * x0 - y0), sign * (y + slope * x1 - y1)
            if d0 >= 0:
                out.append((x0, y0))
            if d0 * d1 < 0:
                t = d0 / (d0 - d1)
                out.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
                if d0 > 0:      # going out through the break: walk along it in a zigzag
                    out += [(None, None)]
        k = out.index((None, None))
        p, q = out[k - 1], out[(k + 1) % len(out)]
        jag = [(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t + s * .055) for t, s in ((.28, 1), (.5, -.7), (.74, .8))]
        halves.append(out[:k] + jag + out[k + 1:])
    return halves


def headstone(b, at, kind, w, h, *, thick=.24, yaw=0, lean=0, tip=0, paint=None, lines=3, sign=None, snapped=None):
    """A gravestone facing +Z. lean: degrees sideways, tip: forward. lines of worn lettering, sign: "cross", "skull" or "ring".

    snapped: (height, slope) where it broke; its top lies in the grass in front."""
    stone = paint or b.pick(GREY, .14)
    cut = tint(stone, .40)
    pts = _weathered(b, _outline(kind, w, h), .022, 1)
    fallen = None
    if snapped:
        pts, fallen = _snap(b, pts, *snapped)
    pts = [(x, -.30 if y == 0 else y) for x, y in pts]
    with b.at(at, rot=(tip, yaw, lean)):
        b.plate(pts, thick, stone, bevel=.032, dent=(.016, .35), crease=34)
        z = thick / 2 + .016
        top = snapped[0] - .1 if snapped else h
        for i in range(lines):
            y = h * (.52 if sign else .66) - i * .15
            if y > top - .1:
                continue
            x = -w * .32
            while x < w * .26:
                ln = b.rng.uniform(.10, .24)
                b.box((x + ln / 2, y + b.vary(.008), z), (ln, .05, .02), cut, bevel=0, ao=0)
                x += ln + .05
        if sign == "cross" and not snapped:
            b.box((0, h * .76, z), (.065, .34, .02), cut, bevel=0, ao=0)
            b.box((0, h * .79, z), (.24, .065, .02), cut, bevel=0, ao=0)
        elif sign == "ring":
            b.ring((0, h * .74, z - .02), w * .22, .028, tint(stone, 1.12), rot=(90, 0, 0), sides=12, tube=4)
        elif sign == "skull":
            with b.at((0, h * .64, thick * .34)):
                skull(b, (0, 0, 0), .34, color=tint(stone, 1.12))
    if fallen:
        mid = sum(p[1] for p in fallen) / len(fallen)
        with b.at(at, rot=(0, yaw, 0)), b.at((w * .35, thick * .45, .75), rot=(-84, 0, 0)), b.at(rot=(0, 0, 38)):
            b.plate([(x, y - mid) for x, y in fallen], thick, tint(stone, .95), bevel=.032, dent=(.016, .35), crease=34)


def interlace(b, a, c, width, z, paint, *, waves=2.0, r=.028):
    """Two carved strands plaited from ``a`` to ``c`` (x, y) on a sunken panel."""
    (x0, y0), (x1, y1) = a, c
    ln = hypot(x1 - x0, y1 - y0)
    with b.at((x0, y0, z), rot=(0, 0, degrees(atan2(-(x1 - x0), y1 - y0)))):
        b.box((0, ln / 2, 0), (width * 1.35, ln, .02), tint(paint, .50), bevel=0, ao=0)
        n = round(9 * waves)
        for s in (-1, 1):
            b.limb([((s * width / 2 * sin(2 * pi * waves * i / n), ln * i / n, .012 + .010 * s * cos(2 * pi * waves * i / n)), r) for i in range(n + 1)],
                   tint(paint, 1.12), sides=4, crease=70)


def wheel_cross(b, at, w, h, *, thick=.26, yaw=0, lean=0, tip=0, paint=None, carved=False):
    """A ringed cross on a stepped foot. carved: plaited strands on its face."""
    grey = paint or b.pick(GREY, .12)
    with b.at(at, rot=(tip, yaw, lean)):
        b.box((0, .06, 0), (w * .92, .50, thick * 2.3), b.pick(GREY), bevel=.04, cuts=1, dent=(.02, .3))
        b.plate(_weathered(b, [(x, y if y else .2) for x, y in _outline("cross", w, h)], .016, 1), thick, grey, bevel=.03, dent=(.014, .3), crease=34)
        b.ring((0, h * .68, 0), w * .345, .068, tint(grey, .92), rot=(90, 0, 0), sides=16, tube=4, height=thick * .80, dent=(.01, .2))
        z = thick / 2 + .024
        b.ball((0, h * .68, thick / 2), (w * .095, w * .095, .07), tint(grey, 1.1), sides=9, rows=5)
        if carved:
            interlace(b, (0, h * .24), (0, h * .57), w * .16, z, grey, waves=2)
            interlace(b, (0, h * .79), (0, h * .94), w * .15, z, grey, waves=1)
            for s in (-1, 1):
                interlace(b, (s * w * .16, h * .68), (s * w * .43, h * .68), w * .15, z, grey, waves=1)
        else:
            for x, y in ((0, .86), (0, .48), (.31, .68), (-.31, .68)):
                for turned in (-45, 45):
                    b.box((x * w, y * h, z), (.05, .17, .02), tint(grey, .42), rot=(0, 0, turned), bevel=0, ao=0)


def obelisk(b, at, w, h, *, yaw=0, lean=0, tip=0):
    with b.at(at, rot=(tip, yaw, lean)):
        b.box((0, .05, 0), (w * 1.7, .56, w * 1.7), b.pick(GREY), bevel=.04, cuts=1, dent=(.02, .3))
        b.box((0, .42, 0), (w * 1.25, .20, w * 1.25), b.pick(GREY), bevel=.03)
        stone = b.pick(GREY)
        b.body([(.5, w * .66, w * .66), (h * .5, w * .58, w * .58), (h - w * .55, w * .50, w * .50), (h, .03, .03)], stone, sides=4, square=1.0, dent=(.02, .4), crease=30)


def chest_tomb(b, at, w=1.15, l=2.3, h=.80, *, yaw=0, shifted=8):
    """A table tomb whose lid has slid."""
    with b.at(at, rot=(0, yaw, 0)):
        b.courses(b.rect(w + .24, l + .24), -.2, .14, GREY, course=.3, length=.7, core_depth=.3)
        b.courses(b.rect(w, l), .1, h, GREY, course=.42, length=.75, proud=.03)
        b.box((0, h - .02, 0), (w - .16, .03, l - .16), DARK, bevel=0)
        with b.at((.05, h + .09, .03), rot=(0, shifted, 1.5)):
            b.box((0, 0, 0), (w + .26, .19, l + .24), b.pick(GREY), bevel=.045, cuts=2, dent=(.025, .5), crease=34)
            b.box((0, .10, .05), (.10, .035, l * .62), tint(b.pick(GREY), .8), bevel=.012)
            b.box((0, .10, -l * .12), (w * .56, .035, .10), tint(b.pick(GREY), .8), bevel=.012)


def wooden_cross(b, at, w, h, *, yaw=0, lean=0, tip=0, color=OLD_TIMBER):
    """A pauper's cross: two boards and some cord."""
    with b.at(at, rot=(tip, yaw, lean)):
        b.beam((0, -.25, 0), (0, h, 0), color, size=(.15, .09))
        slip = b.vary(9)
        with b.at((0, h * .70, .08), rot=(0, 0, slip)):
            b.beam((-w / 2, 0, 0), (w / 2, 0, 0), color, size=(.14, .07))
            for s in (-1, 1):
                b.box((0, 0, -.02), (.26, .05, .15), M.cloth("#6f6146"), rot=(0, 0, 45 * s), bevel=.01)


# ---- earth, bones ------------------------------------------------------------------
def mound(b, at, rx, rz, h, color=SOIL, *, yaw=0, lumpy=.10, sides=14):
    seed = b.rng.random() * 9
    with b.at(at, rot=(0, yaw, 0)):
        b.body([(-.20, rx * 1.08, rz * 1.08), (h * .10, rx, rz), (h * .55, rx * .80, rz * .84), (h * .90, rx * .46, rz * .58), (h, rx * .16, rz * .28)], color, sides=sides, square=2.4,
               shape=lambda a, t: 1 + 1.6 * lumpy * rough((sin(a), t, cos(a)), .8, seed), lift=lambda a, t: h * 1.2 * lumpy * rough((sin(a) * 2, t * 3, cos(a) * 2), .7, seed + 3) * (t > .1),
               dent=(.03, .30), crease=70, cap=(False, True))


def grassy_grave(b, at, *, yaw=0, rx=.56, rz=1.10, h=.20):
    """A settled mound the turf has grown over."""
    mound(b, at, rx, rz, h, M.earth("#4b4a2b"), yaw=yaw, sides=12)
    for _ in range(13):
        a, d = b.rng.random() * 2 * pi, b.rng.random() ** .5
        b.tuft((at[0] + sin(a) * d * rx, h * (1 - d * d) - .03, at[2] + cos(a) * d * rz), b.rng.uniform(.20, .36), "#66713a", n=2)


def open_grave(b, at, w=1.2, l=2.5, *, yaw=0, high=.42):
    """Broken open: thrown-up earth round a black hole. The ground cannot be cut, so the rim stands up and hides the floor."""
    seed = b.rng.random() * 9
    x, z = w / 2, l / 2
    kw = dict(sides=24, square=3.0, crease=60, dent=(.035, .28), shape=lambda a, t: 1 + .13 * rough((sin(a), 0, cos(a)), .55, seed))

    def crest(a):
        return .20 * high * (1.3 + 2.2 * rough((sin(a), 1, cos(a)), .5, seed + 5))
    with b.at(at, rot=(0, yaw, 0)):
        b.body([(-.20, x + .72, z + .66), (.10, x + .52, z + .48), (high * .82, x + .26, z + .24), (high, x + .10, z + .10), (high * .55, x - .02, z - .02)],
               [SOIL, SOIL, SOIL, WET], cap=(False, False), lift=lambda a, t: crest(a) * (.4 < t < .9), **kw)
        b.body([(high * .57, x - .01, z - .01), (.09, x - .10, z - .10)], PIT, cap_color=DARK, cap=(False, True), dirt=0, **kw)
        for _ in range(5):      # clods
            a = b.rng.random() * 2 * pi
            b.boulder((sin(a) * (x + .55), 0, cos(a) * (z + .50)), b.rng.uniform(.16, .30), SOIL, faces=6, detail=0)


def bone(b, p, q, r=.05, color=None):
    p, q = Vector(p), Vector(q)
    b.limb([(p, r * 1.7), (p + (q - p) * .16, r), (p + (q - p) * .84, r * .9), (q, r * 1.8)], color or b.pick(BONE), sides=5, crease=70)


def skull(b, at, size, *, rot=(0, 0, 0), color=None, jaw=True):
    """About ``size`` metres tall, looking to +Z, standing on its jaw."""
    color = color or b.pick(BONE)
    hole = M.plain("#100c08")
    with b.at(at, rot, size):
        b.body([(.13, .150, (.30, .06)), (.27, .185, (.355, .12)), (.36, .285, (.350, .30)), (.47, .300, (.345, .43)), (.58, .335, (.385, .50)), (.74, .340, (.350, .49)),
                (.90, .235, (.22, .36)), (.985, .06, (.06, .12))], color, sides=10, square=2.2, crease=60)
        if jaw:
            b.box((0, .045, .175), (.29, .13, .27), tint(color, .82), rot=(5, 0, 0), bevel=0, taper=(1.12, 1.1))
        for i in range(5):      # gaps between the teeth
            b.box((-.105 + .052 * i, .135, .318), (.016, .13 - .02 * abs(i - 2), .03), hole, bevel=0, dirt=0)
        for s in (-1, 1):
            b.plate([(.112 * cos(a), .092 * sin(a)) for a in np.linspace(.3, 5.54, 6)], .06, hole, at=(s * .150, .455, .325), rot=(-6, s * 24, -s * 14), bevel=0, dirt=0)
        b.plate([(-.048, 0), (.048, 0), (0, .115)], .04, hole, at=(0, .265, .350), bevel=0, dirt=0)


def ribs(b, at, size=1.0, *, rot=(0, 0, 0), pairs=5, color=None):
    """A rib cage and spine lying along Z, chest up."""
    with b.at(at, rot, size):
        color = color or b.pick(BONE)
        b.tube([(0, .05, -.55), (.02, .06, 0), (-.02, .04, .60)], .05, color, sides=5, per=2)
        for i in range(pairs):
            z = -.42 + i * .20
            w = .30 + .05 * sin(pi * i / pairs)
            for s in (-1, 1):
                if b.rng.random() < .15:
                    continue
                b.tube([(0, .07, z), (s * w, .13, z + .03), (s * w * .95, .36, z + .08), (s * .10, .45, z + .13)], [.030, .032, .028, .020], color, sides=4, per=2)


def hand(b, at, yaw=0, size=1.0, lean=0):
    """An arm clawing up out of the ground."""
    with b.at(at, rot=(lean, yaw, 0), scale=size):
        color = b.pick(BONE)
        bone(b, (-.05, -.15, 0), (-.04, .52, .02), .042, color)
        bone(b, (.06, -.15, .02), (.05, .52, .03), .034, color)
        b.box((0, .62, .03), (.20, .17, .07), color, bevel=.02)
        for i, x in enumerate((-.10, -.035, .035, .10)):
            up = .19 + .03 * (i in (1, 2))
            b.tube([(x, .68, .03), (x * 1.5, .68 + up, .07), (x * 1.7, .68 + up * 1.1, .22), (x * 1.6, .62 + up, .30)], [.026, .024, .021, .010], color, sides=4, per=1)
        b.tube([(.10, .58, .04), (.22, .66, .12), (.20, .72, .24)], [.026, .023, .010], color, sides=4, per=1)


# ---- iron, wood, light --------------------------------------------------------------
def grille(b, w, h, *, every=.40, bent=.05, gone=.06):
    """Spear-topped iron bars on two rails, from x = 0 to ``w``."""
    for y in (.20 * h, .80 * h):
        b.limb([((0, y, 0), .036), ((w * .5, y + b.vary(bent * .5), b.vary(bent)), .036), ((w, y, 0), .036)], b.pick(RUST), sides=4)
    n = max(1, round(w / every))
    for i in range(n):
        if b.rng.random() < gone:
            continue
        x, dx, dz = (i + .5) * w / n + b.vary(.03), b.vary(bent) * 1.5, b.vary(bent) * 1.5
        top = h * b.rng.uniform(.96, 1.05)
        b.limb([((x, .02, 0), .034), ((x + dx * .2, .55 * h, dz * .3), .034), ((x + dx, top, dz), .034), ((x + dx * 1.1, top + .07, dz * 1.1), .068), ((x + dx * 1.4, top + .30, dz * 1.4), .008)],
               b.pick(RUST), sides=4, crease=30)


def railings(b, path, h=1.45, *, span=1.9, states=None, bent=.05):
    """Iron railings along [(x, z), ...]. states: {span number: "gone", "down" (trodden flat, inwards) or "bent"}."""
    states, k = states or {}, 0
    for (x0, z0), (x1, z1) in zip(path, path[1:]):
        ln = hypot(x1 - x0, z1 - z0)
        n = max(1, round(ln / span))
        yaw = degrees(atan2(-(z1 - z0), x1 - x0))
        for i in range(n):
            x, z = x0 + (x1 - x0) * i / n, z0 + (z1 - z0) * i / n
            state = states.get(k)
            k += 1
            with b.at((x, 0, z), rot=(0, yaw, 0)):
                tall = h * (b.rng.uniform(.35, .6) if state == "gone" else 1.08)
                b.limb([((0, -.25, 0), .062), ((b.vary(.04), tall, b.vary(.05)), .055)], b.pick(RUST), sides=6)
                if state != "gone":
                    b.ball((0, tall + .05, 0), .095, b.pick(RUST), sides=6, rows=4)
                    lean = {"down": 78, "bent": b.rng.choice((-1, 1)) * b.rng.uniform(9, 17)}.get(state, b.vary(3))
                    with b.at((0, .06 if state == "down" else 0, 0), rot=(lean, b.vary(6) if state else 0, b.vary(2.5))):
                        grille(b, ln / n - .04, h, bent=.16 if state else bent, gone=.22 if state else .06)


def gate_pier(b, at, w=.62, h=1.9, *, lean=0, ball=True, colors=GREY):
    with b.at(at, rot=(b.vary(2), 0, lean)):
        b.courses(b.rect(w, w), -.25, h, colors, course=.30, length=.42, proud=.03)
        b.box((0, h + .07, 0), (w * 1.32, .17, w * 1.32), b.pick(colors), bevel=.035, cuts=1, dent=(.018, .3))
        if ball:
            b.ball((0, h + .36, 0), w * .36, b.pick(colors), sides=10, rows=7, dent=(.02, .2))


def coffin_lid(b, l=2.5, w=.95, *, splintered=.0, color=TIMBER):
    """Boards cut to a coffin's shape, foot at y = 0, facing +Z. splintered: how far the broken ends reach (metres)."""
    foot, wide, head, y1 = w * .29, w * .5, w * .30, l * .70

    def reach(x):
        x = abs(x)
        return (0 if x <= foot else y1 * (x - foot) / (wide - foot)), (l if x <= head else l - (l - y1) * (x - head) / (wide - head))
    marks = [-wide + .01, -wide * .52, -.02, wide * .45, wide - .01]
    for x0, x1 in zip(marks, marks[1:]):
        mid = [x for x in (-head, head, -foot, foot) if x0 + .03 < x < x1 - .03]
        low = [(x, reach(x)[0]) for x in sorted([x0 + .012, *mid, x1 - .012])]
        high = [(x, reach(x)[1]) for x in sorted([x0 + .012, *mid, x1 - .012], reverse=True)]
        if splintered:
            cut = splintered * b.rng.uniform(.2, 1.0)
            high = [(x1 - .012, high[0][1] - cut), (x1 * .7 + x0 * .3, l - cut * .4), (x1 * .45 + x0 * .55, high[0][1] - cut * 1.3), (x1 * .2 + x0 * .8, l - cut * .7), (x0 + .012, high[-1][1] - cut * 1.1)]
        b.plate(low + high, .06, b.pick(color, .16), at=(0, 0, b.rng.random() * .02), bevel=.008, grain=None)
    for y in (l * .22, l * .66):
        b.box((0, y, .05), (w * .72, .12, .05), b.pick(color), rot=(0, 0, b.vary(3)), bevel=.01)


def coffin(b, l=2.5, w=.95, h=.46, color=TIMBER):
    """An open coffin lying along Z, head to -Z."""
    foot, wide, head, z1 = w * .29, w * .5, w * .30, l * (.5 - .70)
    ring = [(foot, l / 2), (wide, z1), (head, -l / 2), (-head, -l / 2), (-wide, z1), (-foot, l / 2)]
    for (x0, z0), (x1, z1_) in zip(ring, ring[1:] + ring[:1]):
        for y0, y1 in ((0, h * .5), (h * .5, h)):
            c = b.pick(color, .16)
            b.beam((x0, (y0 + y1) / 2, z0), (x1, (y0 + y1) / 2 + b.vary(.015), z1_), c, size=(h * .49, .06), face=(z0 - z1_, 0, x1 - x0), bow=0)
    with b.at((0, .05, 0), rot=(-90, 0, 0)):
        b.plate([(x, -z) for x, z in ring], .04, M.wood("#1b1410"), bevel=0)


def candles(b, at, n=3, size=1.0, spread=.18, *, flame=FLAME, glow=GLOW):
    """Stubs of tallow burning in a pool of their own wax. glow: the glass that lights the stones round them at night."""
    x0, y0, z0 = at
    for i in range(n):
        a = 2.4 * i + b.rng.random()
        r, h = spread * (i > 0) * b.rng.uniform(.7, 1.2), size * b.rng.uniform(.16, .46)
        x, z = x0 + r * sin(a), z0 + r * cos(a)
        b.lathe([(.12 * size, 0), (.085 * size, .04), (.072 * size, h * .7), (.080 * size, h)], b.pick(WAX), center=(x, y0, z), sides=7, crease=60)
        b.lathe([(.055 * size, h), (.050 * size, h + .02)], glow, center=(x, y0, z), sides=6)
        b.limb([((x, y0 + h, z), .02), ((x, y0 + h + .05 * size, z), .042 * size), ((x, y0 + h + .11 * size, z), .030 * size), ((x + b.vary(.02), y0 + h + .21 * size, z), .004)], flame, sides=6, crease=85, ao=0, dirt=0)


def brazier(b, at, h=1.05, r=.42, *, lean=0):
    """An iron fire basket on three legs, heaped with burning coals."""
    with b.at(at, rot=(b.vary(3), b.rng.random() * 120, lean)):
        for k in range(3):
            a = 2 * pi * k / 3
            b.limb([((sin(a) * r * 1.15, -.15, cos(a) * r * 1.15), .040), ((sin(a) * r * .45, h * .62, cos(a) * r * .45), .036), ((sin(a) * r * .95, h, cos(a) * r * .95), .034)], b.pick(RUST), sides=5)
        for y, k in ((h * .62, .56), (h * .82, .84), (h, 1.0)):
            b.ring((0, y, 0), r * k, .022, b.pick(RUST), height=.075, sides=12, tube=4)
        for k in range(9):
            a = 2 * pi * (k + .5) / 9
            b.limb([((sin(a) * r * .55, h * .60, cos(a) * r * .55), .022), ((sin(a) * r, h * 1.02, cos(a) * r), .022), ((sin(a) * r * 1.12, h * 1.14, cos(a) * r * 1.12), .012)], b.pick(RUST), sides=4)
        b.lathe([(.02, h * .60), (r * .50, h * .62), (r * .90, h * .96), (r * .5, h * 1.04), (.02, h * 1.08)], M.rock("#1f1a17"), sides=10, dent=(.05, .14))
        for k in range(15):
            a, d = 2.4 * k, r * .84 * (k / 15) ** .5
            b.boulder((sin(a) * d, h * (1.06 - .10 * d / r), cos(a) * d), b.rng.uniform(.12, .19), [M.rock("#241f1b"), M.plain("#a8401a"), M.rock("#332b26"), M.glass("#e06a20"), M.plain("#5e2413")][k % 5], faces=6, detail=0, sink=.3)
        b.fire((0, h * 1.05, 0), "basket")


def dry_flowers(b, at, size=.42):
    """A withered bunch tied with cord, lying down."""
    x, y, z = at
    a = b.rng.random() * 6
    for k in range(4):
        q = a + b.vary(.35)
        b.card(("daisy", "wheat", "hay", "poppy")[k], (x, y + .05 + .02 * k, z), (cos(q), .16 + .08 * k, sin(q)), size, size, mix("#716650", "#594f3b", b.rng.random()), face=(0, 1, .2), normal=(0, 1, .2), sway=.05)


def dead_tree(b, at, h, *, color="#6a5e50", seed_turn=0.0, claws=5):
    """Bare, hollow and clawed."""
    x, _, z = at
    b.trunk([((x, -.2, z), .38), ((x + .10, h * .16, z), .29), ((x - .06, h * .34, z + .05), .25), ((x + .12, h * .50, z), .19), ((x + .02, h * .66, z - .05), .12), ((x + .2, h * .80, z), .05)], color, roots=6, flare=1.7, sides=9)
    tips = []
    for i in range(claws):
        a = seed_turn + 2 * pi * i / claws + b.vary(.3)
        tips += b.bough((x + .06, h * (.34 + .28 * i / claws), z), (sin(a), .45, cos(a)), h * .28 * (1 - .06 * i), .13, color, depth=2, forks=2, bend=.55, rise=.16, sides=5)
    for t in tips[::2]:
        b.card("twigs", t, (b.vary(.8), .8, b.vary(.8)), .65, .65, "#4a4a48", sway=.25)
    b.ball((x + .02, h * .27, z + .25), (.13, .24, .07), M.plain("#14100c"), sides=8, rows=5)      # the hollow


# ---- a burial house -----------------------------------------------------------------
def burial_house(b, w, d, eave, top, *, stone=GREY, door=(.95, 1.75), base=.28, tiles=None, tile=(.34, .46), missing=.02, sag=.06, hole=None):
    """A small stone crypt, its door gap facing +Z. The door itself and the top of the gable are left to you.
    hole: (front, back) z where the right-hand roof has fallen in."""
    front, (dw, dh) = d / 2, door
    b.courses(b.rect(w + .40, d + .40), -.25, base, stone, course=.30, length=.75, cap=True)
    b.courses(b.rect(w, d), base, eave, stone, course=.32, length=.66, proud=.05, core_depth=.2, holes=[(w / 2 - dw / 2, base, w / 2 + dw / 2, base + dh)])
    b.box((0, base + dh / 2, front - .34), (dw + .1, dh + .1, .04), DARK, bevel=0, dirt=0)
    rise = top - eave
    for z, turned in ((front, 0), (-front, 180)):
        with b.at((0, eave, z), rot=(0, turned, 0)):
            b.plate([(-w / 2, -.02), (w / 2, -.02), (0, rise - .06)], .22, M.masonry("#716d62"), at=(0, 0, -.13), bevel=0)
            if not turned:
                b.stonework(w * .98, rise, stone, course=.28, length=.5, proud=.04, core=None, skip=lambda x, y, _: abs(x) > w / 2 * (1 - (y + .14) / rise))
    over, ez = w / 2 + .20, front + .12
    ey = eave - .20 * rise / (w / 2)
    for z0, z1 in ((ez - .15, hole[0]), (hole[1], -ez)) if hole else ((ez - .15, -ez),):
        b.slope((over, ey, z0), (over, ey, z1), (0, top, z1), (0, top, z0), tiles, kind="slate", size=tile, thick=.045, sag=sag * (.3 if hole else 1), missing=missing, seed=1)
    if hole:        # what still hangs there: snapped rafters, slates about to go, the dark below
        far, near = hole[1], hole[0]
        b.box((w * .26, eave - .30, (near + far) / 2), (w * .5, .05, near - far + .5), DARK, bevel=0, dirt=0)
        for i, reach in enumerate((.62, .30, .78)):
            z = near + (far - near) * (i + .5) / 3
            b.beam((over - .05, ey - .02, z), (over * (1 - reach), ey + (top - ey) * reach - .12, z + b.vary(.12)), OLD_TIMBER, size=(.10, .12))
        for _ in range(8):
            z, t = b.rng.choice((near, far)) + b.vary(.10), b.rng.uniform(.05, .9)
            with b.at((over * (1 - t), ey + (top - ey) * t + .03, z), rot=(0, 0, -degrees(atan2(top - ey, over)))), b.at(rot=(b.vary(9), b.vary(40), b.vary(7))):
                b.box((0, 0, 0), (tile[1] * .8, .045, tile[0] * .8), b.pick(SLATE, .14), bevel=0)
    b.slope((-over, ey, -ez), (-over, ey, ez - .15), (0, top, ez - .15), (0, top, -ez), tiles, kind="slate", size=tile, thick=.045, sag=sag, missing=missing, seed=4)
    b.ridge((0, top + .02, ez - .2), (0, top + .02, -ez), tiles, kind="slate", size=.20, sag=sag)
    # Jambs, a lintel, and copings up the gable.
    for s in (-1, 1):
        stones_along(b, (s * (dw / 2 + .11), base, front + .04), (s * (dw / 2 + .11), base + dh, front + .04), (.24, .22), stone, each=.55)
        stones_along(b, (s * (over + .04), ey + .02, ez - .08), (s * .06, top + .10, ez - .08), (.17, .32), stone, each=.62, face=(0, 0, 1))
    b.beam((-dw / 2 - .32, base + dh + .13, front + .06), (dw / 2 + .32, base + dh + .13, front + .06), b.pick(stone), size=(.30, .26), bow=0)


# ---- the models ---------------------------------------------------------------------
@model("buildings/lair_graveyard.glb")
def lair_graveyard():
    """Overrun: graves burst open from below, railings flattened, fires lit at the gate."""
    b = Build(5, dirt=1.25)
    e = 4.30

    # A crypt with its roof fallen in and its door torn off.
    with b.at((-2.15, 0, -2.45), rot=(0, 9, -1.5)):
        burial_house(b, 2.7, 2.7, 2.15, 3.55, stone=DARK_STONE + GREY[:2], tile=(.42, .52), missing=.06, sag=.16, hole=(.55, -.55))
        skull(b, (0, 2.36, 1.40), .66, color=M.stone("#7d796e"))
        with b.at((1.15, .0, 2.0), rot=(-74, 30, 0)):
            b.plate([(-.5, 0), (.5, 0), (.48, 1.05), (.30, 1.45), (-.1, 1.62), (-.46, 1.2)], .16, b.pick(GREY), bevel=.03, dent=(.015, .3))

    # Three graves broken open from inside.
    open_grave(b, (-2.35, 0, 1.75), yaw=8)
    with b.at((-1.45, .30, 2.05), rot=(-24, 60, 62)):
        coffin_lid(b, splintered=.45)
    headstone(b, (-2.55, 0, -.02), "shouldered", 1.15, 1.55, lean=9, tip=-9, yaw=8, sign="skull", lines=2)
    hand(b, (-2.75, .30, 1.35), yaw=20, size=1.25)

    open_grave(b, (1.95, 0, 1.35), w=1.3, yaw=-10)
    with b.at((1.80, .16, 1.55), rot=(-14, -10, 4)):
        coffin(b)
        ribs(b, (0, .08, .1), .85)
        skull(b, (0, .12, -.88), .42, rot=(-35, 14, 0))
    with b.at((3.35, .05, 1.75), rot=(-17, 78, 9)):
        coffin_lid(b, splintered=.3)
    wheel_cross(b, (1.75, 0, -.55), 1.15, 2.05, lean=-8, tip=-6, yaw=-10)
    b.beam((.60, .1, 2.35), (.98, 1.65, 2.05), OLD_TIMBER, size=(.07, .07))         # the spade they were buried with
    b.plate([(-.17, .05), (.17, .05), (.16, -.34), (0, -.46), (-.16, -.34)], .03, b.pick(RUST), at=(.58, .28, 2.37), rot=(10, 0, -13))

    open_grave(b, (.30, 0, -1.55), w=1.0, l=1.9, yaw=24, high=.34)
    hand(b, (.15, .25, -1.25), yaw=-15, size=1.05)

    # The rest lean every way.
    headstone(b, (-.05, 0, -3.3), "pointed", .95, 1.75, lean=-12, tip=4, yaw=6, sign="cross")
    headstone(b, (3.55, 0, -.35), "round", .95, 1.15, lean=14, tip=-14, yaw=-16)
    headstone(b, (-3.75, 0, .35), "gabled", .85, 1.35, lean=-11, tip=6, yaw=14, snapped=(.80, .35))
    headstone(b, (1.05, 0, -3.45), "rough", 1.05, 1.15, lean=7, tip=-10, yaw=-12)
    wooden_cross(b, (-.55, 0, .55), .85, 1.35, lean=-17, tip=-10, yaw=12)
    wooden_cross(b, (3.75, 0, 2.75), .75, 1.15, lean=15, tip=12, yaw=-20)
    obelisk(b, (-3.65, 0, 3.05), .44, 2.0, lean=-10, tip=5, yaw=20)
    dead_tree(b, (2.45, 0, -3.10), 5.0, seed_turn=.6)

    # Railings: gaps, a length trodden flat, a gate hanging by one hinge.
    railings(b, [(-1.25, e), (-e, e), (-e, -e), (e, -e), (e, e), (1.25, e)], states={1: "bent", 3: "gone", 4: "bent", 8: "bent", 12: "bent", 13: "down", 15: "bent"})
    gate_pier(b, (-1.12, 0, e), lean=4)
    gate_pier(b, (1.12, 0, e), lean=-7, ball=False, h=1.65)
    with b.at((.80, .06, e - .05), rot=(16, 118, -14)):
        grille(b, 1.25, 1.60, every=.30, bent=.09)
    brazier(b, (-1.75, 0, 3.45))
    brazier(b, (1.80, 0, 3.40), lean=6)

    for i, (x, z) in enumerate(((.1, 3.5), (.55, .35), (-.2, 1.9), (3.1, 3.4), (-3.4, -.7))):
        flag(b, (x, .03, z), .7, .55) if i < 3 else skull(b, (x, .02, z), .42, rot=(-20, 40 * i, 24))
    skull(b, (-.72, .02, 3.15), .44, rot=(-14, 24, -10))
    for x, z, q in ((.62, 3.05, .4), (-.35, 2.75, 1.9), (.95, -.35, 2.5), (-1.2, .35, .9), (3.0, .25, 2.2)):
        bone(b, (x - .30 * cos(q), .06, z - .30 * sin(q)), (x + .30 * cos(q), .08, z + .30 * sin(q)), .055)
    b.tufts([(-e, e), (-e, -e), (e, -e), (e, e)], 34, .50, "#6a6a3c")
    b.tufts([(-3.6, .3), (-.5, .5), (1.4, -.5), (3.5, -.4)], 14, .42, "#6f6d42", spray="hay")
    return b


@model("buildings/poi_graveyard.glb")
def poi_graveyard():
    """The village graveyard: walled, mossy, still visited."""
    b = Build(9, dirt=1.45)
    e = 5.70
    dry_wall(b, [(-1.45, e), (-3.6, e + .06), (-e, e - .08), (-e + .10, 1.4), (-e - .04, -2.0), (-e + .05, -e)])
    dry_wall(b, [(-e, -e), (-1.2, -e + .08), (2.4, -e - .02), (e, -e + .04)])
    dry_wall(b, [(e, -e), (e - .10, -1.6), (e + .03, 2.2), (e - .06, e - .05), (3.4, e + .05), (1.45, e)], fallen={1: 2.1})
    lychgate(b, (0, 0, e - .35))

    with b.at((-1.9, 0, -3.35), rot=(0, 5, 0)):
        burial_house(b, 3.1, 3.3, 2.25, 4.25, tile=(.37, .50), missing=.02, sag=.10, door=(1.0, 1.7))
        b.door((0, .28, 1.46), .98, 1.68, TIMBER, frame=OLD_TIMBER, arch=0, step=None)
        for z in (1.72, 2.05):
            stones_along(b, (-.8, .28 - (z - 1.72) * .45, z), (.8, .28 - (z - 1.72) * .45, z), (.18, .36), each=.8, face=(0, 0, 1))
        with b.at((0, 2.78, 1.72)):     # a round light over the door, and a cross on the gable
            b.lathe([(.26, 0), (.26, .03)], GLOW, rot=(90, 0, 0), sides=10)
            b.ring((0, 0, .03), .29, .06, b.pick(GREY), rot=(90, 0, 0), sides=12, tube=5)
            b.box((0, 0, .04), (.05, .52, .05), b.pick(GREY), bevel=0)
            b.box((0, 0, .04), (.52, .05, .05), b.pick(GREY), bevel=0)
        with b.at((0, 4.22, 1.68)):
            b.box((0, .06, 0), (.34, .26, .30), b.pick(GREY), bevel=.03)
            b.plate(_weathered(b, _outline("cross", .55, .85), .01, 0), .14, b.pick(GREY), bevel=.02, at=(0, .1, 0), rot=(0, 0, -4))
        candles(b, (-.95, .28, 1.85), 3, .9)
        b.ivy((1.05, .2, 1.72), 1.1, 2.0)
        b.ivy((1.62, .1, .3), 2.2, 2.3, yaw=90)

    yew(b, (3.35, 0, -3.15))

    # Uneven rows, heads to the back.
    rows = (
        (-4.65, 1.75, "round", 1.05, 1.25, 7, -7, "cross"), (-3.05, 1.95, "shouldered", 1.15, 1.55, -5, -5, "ring"), (-1.55, 1.60, "rough", .95, 1.00, 9, 5, None),
        (1.60, 1.85, "pointed", 1.00, 1.60, -6, -4, "cross"), (4.75, 1.55, "round", .95, 1.10, -12, -9, None),
        (-4.80, -1.05, "gabled", .95, 1.45, 5, -6, "cross"), (1.45, -1.05, "shouldered", 1.05, 1.35, 8, -8, "skull"), (4.70, -.95, "rough", 1.10, 1.25, -7, -6, "ring"),
    )
    for i, (x, z, kind, w, h, lean, tip, sign) in enumerate(rows):
        yaw = b.vary(8)
        headstone(b, (x, 0, z), kind, w, h, lean=lean, tip=tip, yaw=yaw, sign=sign, lines=2 if sign else 3)
        if i not in (2, 7):
            grassy_grave(b, (x + .05, 0, z + 1.35), yaw=yaw)
        b.tufts([(x - w * .5, z + .14), (x + w * .5, z + .14)], 4, .38)
    wheel_cross(b, (3.15, 0, 1.35), 1.25, 2.25, lean=4, tip=-5, yaw=-4)
    for s in (-1, 1):       # the best plot in the yard has a kerb
        stones_along(b, (3.15 + s * .62, .05, 1.7), (3.15 + s * .62, .05, 3.6), (.26, .16), each=.6, face=(1, 0, 0))
    stones_along(b, (2.5, .05, 3.65), (3.8, .05, 3.65), (.26, .16), each=.6)
    chest_tomb(b, (-3.0, 0, 3.9 - .2), yaw=94, w=1.0, l=2.1)
    headstone(b, (1.75, 0, 4.15), "round", .80, .85, lean=-9, tip=7, snapped=(.55, -.3), yaw=12)
    wooden_cross(b, (4.75, 0, 4.0), .75, 1.15, lean=6, yaw=-8)
    obelisk(b, (-4.85, 0, -3.7), .42, 2.1, lean=3, tip=-3, yaw=10)

    # What the living leave.
    candles(b, (3.15, .10, 2.05), 3, .9)
    candles(b, (-2.55, .98, 3.65), 2, .8)
    candles(b, (1.45, .05, -.55), 2, .8)
    for x, y, z in ((3.05, .10, 2.7), (-3.1, .98, 3.72), (-3.05, .22, 2.5), (1.6, .2, 2.5), (-4.75, .22, -.2)):
        dry_flowers(b, (x, y, z), .62)
    for i in range(10):         # worn path from the gate to the door
        t = i / 9
        flag(b, (-1.75 * t * t + b.vary(.12) + (.32 if i % 2 else -.25), .02, 4.75 - 5.85 * t), .85, .70)
    b.tufts([(-e, e - .4), (-e + .4, -e + .5), (e - .4, -e + .5), (e - .4, e - .4)], 40, .44)
    b.tufts([(-4.6, 3), (4.6, -2.4), (-4.4, 0), (4.4, 3.6)], 26, .32, spread=.7)
    b.tufts([(-3.6, 1.9), (3.9, 2.2), (4.3, -.6)], 9, .40, "#808080", spray="daisy", spread=.4)
    return b


def dry_wall(b, path, h=.80, thick=.52, fallen=None):
    """Field stones stacked without mortar, both faces showing, topped with whatever lay flat or stood upright.
    fallen: {leg: distance along it} where a length has slid down into the grass."""
    rows = 3
    for i, ((x0, z0), (x1, z1)) in enumerate(zip(path, path[1:])):
        ln = hypot(x1 - x0, z1 - z0)
        gap = (fallen or {}).get(i)
        dips = [(b.rng.random() * ln, b.rng.uniform(.08, .20), b.rng.uniform(.7, 1.6)) for _ in range(2)]

        def height(x):
            low = sum(deep * max(0.0, 1 - abs(x - c) / wide) for c, deep, wide in dips)
            return 1 - low / h - (.86 * max(0.0, 1 - (abs(x - gap) / 1.25) ** 2) if gap is not None else 0)
        with b.at((x0, 0, z0), rot=(0, degrees(atan2(-(z1 - z0), x1 - x0)), 0)):
            if gap is None:
                b.box((ln / 2, h * .30, 0), (ln, h * .60, thick * .45), M.earth("#3a3429"), bevel=0)
            for r in range(rows + 1):
                x = -.05
                while x < ln:
                    upright = r == rows and b.rng.random() < .35
                    w = min(b.rng.uniform(.15, .24) if upright else b.rng.uniform(.38, .90), ln + .06 - x)
                    k = height(x + w / 2)
                    y0, y1 = (-.22 if r == 0 else h * k * r / rows), h * k * (r + 1) / rows
                    if r == rows:
                        y1 = y0 + (b.rng.uniform(.24, .36) if upright else b.rng.uniform(.10, .19))
                    d = thick / 2 * (1.14 - .09 * r) * b.rng.uniform(.88, 1.08)
                    if w > .12 and (k > .55 or r < 1 or r < rows * k):
                        stone(b, (x + .012, y0, -d + b.vary(.05)), (x + w - .012, y1 - .015 + b.vary(.02), d + b.vary(.05)))
                    x += w
            if gap is not None:
                for _ in range(11):
                    b.boulder((gap + b.vary(1.1), 0, b.rng.uniform(.25, .95)), (b.rng.uniform(.26, .48), b.rng.uniform(.18, .30), b.rng.uniform(.24, .40)), b.pick(GREY + STONE[:2]), faces=7, detail=0)


def stone(b, low, high, color=None):
    """One rough block between two corners, its front and back faces chamfered."""
    (x0, y0, z0), (x1, y1, z1) = low, high
    e = min(.06, (x1 - x0) * .2, (y1 - y0) * .25)
    v = []
    for z, k in ((z0, e), (z0 + e, 0), (z1 - e, 0), (z1, e)):
        v += [(x + b.vary(.022), y + b.vary(.018), z + b.vary(.02)) for x, y in ((x0 + k, y0 + k), (x1 - k, y0 + k), (x1 - k, y1 - k), (x0 + k, y1 - k))]
    f = [(4 * r + j, 4 * r + (j + 1) % 4, 4 * r + 4 + (j + 1) % 4, 4 * r + 4 + j) for r in range(3) for j in range(4)] + [(0, 1, 2, 3), (12, 13, 14, 15)]
    b.solid(v, f, color or b.pick(GREY + STONE[:2], .14), crease=30)


def lychgate(b, at, w=2.9, d=1.75, eave=2.05, top=3.55):
    """The roofed gate where a coffin rests before the burial. Its gable looks at the road."""
    oak = OLD_TIMBER
    with b.at(at):
        for x in (-1, 1):
            px = x * (w / 2 - .30)
            b.courses(b.rect(.60, d - .1, (px, 0)), -.25, .62, GREY, course=.30, length=.6, cap=True)
            for z in (-1, 1):
                b.beam((px, .5, z * d * .36), (px + b.vary(.04), eave + .1, z * d * .36), oak, size=(.24, .24))
                b.beam((px, 1.30, z * d * .36), (px - x * .62, eave + .02, z * d * .36), oak, size=(.15, .13), bow=.06)
            b.beam((px, eave + .05, -d * .56), (px, eave + .08, d * .56), oak, size=(.20, .20))
        for z in (-1, 1):
            b.beam((-w * .54, eave + .08, z * d * .40), (w * .54, eave + .03, z * d * .40), oak, size=(.24, .22))
            b.beam((0, eave + .1, z * d * .40), (0, top - .1, z * d * .40), oak, size=(.17, .16))
            for x in (-1, 1):
                b.beam((x * w * .30, eave + .1, z * d * .40), (x * .05, eave + .72, z * d * .40), oak, size=(.12, .11), bow=.05)
        ox, oz, ey = w / 2 + .26, d / 2 + .16, eave - .18
        b.slope((ox, ey, oz), (ox, ey, -oz), (0, top, -oz), (0, top, oz), SHINGLE, size=(.29, .50), thick=.040, sag=.08, seed=2, missing=.02)
        b.slope((-ox, ey, -oz), (-ox, ey, oz), (0, top, oz), (0, top, -oz), SHINGLE, size=(.29, .50), thick=.040, sag=.08, seed=6, missing=.03)
        b.ridge((0, top + .02, -oz - .03), (0, top + .02, oz + .03), SHINGLE, sag=.08, size=.20)
        for x in (-1, 1):
            for z in (-1, 1):
                b.beam((x * (ox + .02), ey - .08, z * (oz - .02)), (x * .03, top - .06, z * (oz - .02)), oak, size=(.06, .20), face=(0, 1, 0), bow=.015)
        wooden_cross(b, (0, top + .1, oz - .10), .42, .62, lean=3)
        with b.at((-w / 2 + .62, .12, d * .1), rot=(0, -62, 0)), b.at((.55, 0, 0)):        # one leaf of the gate stands open
            b.planks(1.05, 1.15, oak, board=.20, gap=.05, back=False, uneven=.05)
            for y in (.22, .92):
                b.box((0, y, -.03), (1.05, .13, .05), b.pick(oak), bevel=.01)
        b.lantern((.62, eave - .34, d * .40), .32, hang=.12)


def yew(b, at):
    """Older than the church: a squat twisted trunk under a dark, heavy crown."""
    x, _, z = at
    bark = "#5b4030"
    b.trunk([((x, -.2, z), .52), ((x + .08, .7, z), .42), ((x - .05, 1.4, z), .38), ((x + .05, 2.0, z), .26)], bark, roots=7, flare=1.6)
    limbs = []
    for i in range(6):
        a = i * 1.05 + .3
        limbs += b.bough((x, 1.25 + .12 * i, z), (sin(a), .50, cos(a)), 1.35, .16, bark, depth=1, forks=2, bend=.45, sides=5)
    greens = ["#2f3b26", "#37442a", "#29352a", "#3f4a2c"]
    b.leaves(limbs, "spruce", .95, greens[0], per=3, colors=greens, center=(x, 2.4, z), spread=.35)
    b.crown((x, 2.95, z), (2.05, 1.65, 2.0), "pine", .98, greens[0], 150, colors=greens, hollow=.70)


@model("buildings/poi_gravestone.glb", ao_reach=.6)
def poi_gravestone():
    """Somebody carried a stone up here for a hero, and left the hero's sword and helmet with it."""
    b = Build(14, dirt=1.2)
    grey = M.stone("#87837a")
    wheel_cross(b, (.05, 0, -.92), 1.25, 2.12, thick=.32, lean=4, tip=-7, yaw=3, paint=grey, carved=True)
    mound(b, (0, 0, .25), .82, 1.18, .40, M.earth("#5a5132"), sides=18)
    for k in range(13):         # a ring of field stones
        a = 2 * pi * k / 13 + b.vary(.1)
        if cos(a) > -.8:
            b.boulder((sin(a) * .95, 0, .25 + cos(a) * 1.12), (b.rng.uniform(.26, .40), b.rng.uniform(.22, .32), .28), b.pick(GREY), faces=7, detail=0, sink=.3)

    with b.at((.16, .30, .50), rot=(-5, 16, -7)):       # the sword, and the helmet hung on it
        with b.at((0, .92, 0), rot=(90, 0, 0)), b.at(rot=(0, 0, 90)):
            b.blade(1.15, .19, .055, M.metal("#8a7d70"), point=.1, chipped=.022)
        b.box((0, .62, 0), (.035, .56, .064), M.metal("#4a3f37"), bevel=0)      # the fuller
        b.limb([((-.44, .88, 0), .058), ((-.30, .93, 0), .036), ((0, .94, 0), .050), ((.30, .96, 0), .036), ((.44, .93, 0), .058)], b.pick(RUST), sides=6)
        b.limb([((0, .95, 0), .048), ((0, 1.36, 0), .042)], M.leather("#4a3626"), sides=6)
        with b.at((.04, 1.18, .02), rot=(14, -8, 11)):
            steel = M.metal("#7c7a74")
            b.body([(-.02, .235, (.25, .27)), (.16, .235, (.25, .27)), (.32, .205, (.22, .235)), (.44, .12, (.13, .14)), (.52, .02, .02)], steel, sides=12, dent=(.022, .16), crease=60)
            b.ring((0, .0, 0), (.245, .268), .02, M.metal("#80683e"), height=.07, sides=14, tube=4)
            b.box((0, .07, .262), (.055, .24, .03), steel, bevel=.008)
            for s in (-1, 1):
                b.box((s * .105, .10, .245), (.12, .05, .02), DARK, rot=(0, s * 22, 0), bevel=0)
        b.sheet(lambda u, v: (.06 + (u - .5) * .22 + .36 * v + .03 * sin(6 * v), .93 - .52 * v + .05 * u * v, .07 + .06 * sin(5 * v + 3 * u)), 4, 7, .012, M.cloth("#7a2f28"), dirt=1.3)
    with b.at((-.72, .10, -.42), rot=(-24, 24, 8)):     # his shield against the stone
        b.lathe([(.02, .06), (.26, .045), (.40, .0), (.41, -.03), (.02, -.02)], [M.wood("#5d3a30"), M.wood("#6a4a38"), M.metal("#5f5850"), M.wood("#40301f")], center=(0, .36, 0), rot=(90, 0, 0), sides=16, dent=(.012, .2))
        b.ring((0, .36, -.005), .405, .022, b.pick(RUST), rot=(90, 0, 0), sides=16, tube=5)
        b.lathe([(.12, .03), (.09, .10), (.02, .13)], M.metal("#75706a"), center=(0, .36, .02), rot=(90, 0, 0), sides=9)
    candles(b, (.62, .16, -.40), 2, .75, .15)
    for i in range(16):
        a = b.rng.random() * 2 * pi
        b.tuft((sin(a) * b.rng.uniform(.7, 1.15), .02, .15 + cos(a) * b.rng.uniform(.8, 1.25)), b.rng.uniform(.34, .55), "#808080" if i % 4 else "#66733a", spray=("grass", "daisy", "bluebell", "poppy")[i % 4], n=2)
    b.tufts([(-.6, -.75), (.75, -.75)], 6, .5)
    for _ in range(12):         # turf taking the mound back
        x, z = b.vary(.62), .25 + b.vary(.85)
        b.tuft((x, .37 * (1 - (x / .9) ** 2 - ((z - .25) / 1.25) ** 2), z), b.rng.uniform(.16, .28), "#6d7440", n=2)
    return b
