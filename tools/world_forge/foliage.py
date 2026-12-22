"""Paint the leaf, needle, grass and flower sprays that trees and plants are hung with.

    .venv\\Scripts\\python.exe tools/world_forge/foliage.py

Writes ``assets/textures/world/foliage.png``: GRID x GRID cells in the order of ``SPRAYS``.
Each spray grows from the middle of its cell's bottom edge. Leaves are painted around mid
grey: the shader multiplies by twice the card's own colour, so one spray serves every season.
Flowers and ears keep their own colours; hang those on a "#808080" card.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from math import cos, pi, sin
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

SPRAYS = ("ash", "oak", "birch", "pine", "spruce", "fern", "ivy", "grass", "hay", "reed", "wheat", "daisy", "poppy",
          "bluebell", "twigs", "moss")
GRID = 4
CELL = 512
OVER = 3                # painted larger, then shrunk
N = CELL * OVER
OUT = Path(__file__).resolve().parents[2] / "assets" / "textures" / "world" / "foliage.png"


class Cell:
    def __init__(self, seed):
        self.rng = np.random.default_rng(seed)
        self.image = Image.new("RGBA", (N, N), (0, 0, 0, 0))
        self.draw = ImageDraw.Draw(self.image)

    @staticmethod
    def px(p):
        """Cell units: x from -0.5 to 0.5, y from 0 (bottom) to 1."""
        return (p[0] + .5) * N, (1 - p[1]) * N

    def paint(self, value, tint=(1, 1, 1)):
        return tuple(int(np.clip(value * t * 255, 0, 255)) for t in tint) + (255,)

    def poly(self, pts, value, tint=(1, 1, 1)):
        self.draw.polygon([self.px(p) for p in pts], fill=self.paint(value, tint))

    def line(self, pts, width, value, tint=(1, 1, 1)):
        """A stem that tapers from ``width`` to a third of it."""
        pts = np.asarray(pts, float)
        for i in range(len(pts) - 1):
            w = width * (1 - .66 * i / max(1, len(pts) - 1)) * N
            self.draw.line([self.px(pts[i]), self.px(pts[i + 1])], fill=self.paint(value, tint), width=max(2, int(w)))

    def leaf(self, at, angle, length, width, value, outline, tint=(1, 1, 1), fold=.16):
        """outline(t) -> half width 0..1 along the leaf. The two halves catch the light differently."""
        ts = np.linspace(0, 1, 29)
        half = np.array([outline(t) for t in ts]) * width / 2
        bend = self.rng.uniform(-.35, .35)
        a = angle + bend * ts
        step = length / 28
        x = at[0] + np.concatenate([[0], np.cumsum(np.cos(a[:-1]) * step)])
        y = at[1] + np.concatenate([[0], np.cumsum(np.sin(a[:-1]) * step)])
        nx, ny = -np.sin(a), np.cos(a)
        mid = np.stack([x, y], 1)
        left = mid + np.stack([nx, ny], 1) * half[:, None]
        right = mid - np.stack([nx, ny], 1) * half[:, None]
        lit = fold if ny.mean() > 0 else -fold
        self.poly([*mid, *left[::-1]], value * (1 + lit), tint)
        self.poly([*mid, *right[::-1]], value * (1 - lit), tint)
        self.line(mid[:-1], max(.0022, width * .05), value * 1.28, tint)

    def twig(self, start, angle, length, curl=.5, n=9):
        a, p, out = angle, np.array(start, float), [np.array(start, float)]
        turn = self.rng.uniform(-curl, curl) / n
        for _ in range(n):
            a += turn + self.rng.normal(0, .035)
            p = p + np.array([cos(a), sin(a)]) * length / n
            out.append(p.copy())
        return np.array(out)


def ovate(t):
    return sin(pi * t ** .72) ** .85


def oaken(t):
    return (sin(pi * min(1, t ** .60)) ** .6) * (.80 + .20 * sin(t * pi * 6.6 + .6))


def lance(t):
    return sin(pi * t ** .8) ** .9


def fork(c, count, gap, low=.30, stem=(.62, .50, .40)):
    """The bare twigs of a spray, painted. Returns them, one per tuft of leaves, back ones first.

    Tufts keep ``gap`` apart, so sky shows between them even when the spray is only a few pixels wide."""
    rng = c.rng
    main = c.twig((0, 0), pi / 2, .74, .30, 12)
    c.line(main, .011, .34, stem)
    tips = [main[-1] + (0, .06)]
    for _ in range(4000):
        p = np.array([rng.uniform(-.40, .40), rng.uniform(low, .88)])
        if len(tips) < count and abs(p[0]) < .10 + .55 * p[1] and np.hypot(p[0], p[1] - .5) < .46 and min(np.hypot(*(p - q)) for q in tips) > gap:
            tips.append(p)
    twigs = []
    for p in tips:
        root = main[int(np.clip((p[1] - abs(p[0]) * .75) * 13, 1, 11))]
        sag = np.array([0, -.10 * abs(p[0] - root[0])])
        twigs.append(np.array([root + (p - root) * t + sag * 4 * t * (1 - t) for t in np.linspace(0, 1, 8)]))
        c.line(twigs[-1], .0065, .34, stem)
    return [twigs[i] for i in rng.permutation(len(twigs))]


def glow(c, rank, y):
    """How light a tuft is: back ones and those near the stem are darkest."""
    return (.34 + .25 * rank) * (.66 + .60 * y) * c.rng.uniform(.84, 1.16)


def aim(line, k=-1):
    return np.arctan2(*(line[k] - line[k - 1])[::-1])


def shed(c, warm):
    """A leaf's tint: near its tuft's, now and then a yellowed or browned one."""
    if c.rng.random() < .04:
        return c.rng.uniform(1.2, 1.45), 1.06, .62
    warm = warm + c.rng.normal(0, .025)
    return 1 + warm, 1.0, 1 - 1.3 * warm


def ash(c):
    """Feathered leaves: pairs of leaflets down a thin stalk, a handful of them to a tuft."""
    rng = c.rng
    twigs = fork(c, 9, .235)
    for i, line in enumerate(twigs):
        warm = rng.uniform(-.04, .08)
        for j, off in enumerate(rng.permutation(np.linspace(-1.5, 1.5, 9))):
            light = glow(c, i / len(twigs), line[-1][1]) * (.78 + .05 * j)
            stalk = c.twig(line[-1 - j % 5] + rng.normal(0, .012, 2), aim(line) + off + rng.normal(0, .2), rng.uniform(.065, .125), 1.2, 5)
            c.line(stalk, .0035, light * .9, (1.05, 1, .8))
            for k in range(1, 6):
                for s in (1, -1) if k < 5 else (0,):
                    c.leaf(stalk[k], aim(stalk, k) + s * rng.uniform(.75, 1.05), rng.uniform(.040, .055), .019, light * rng.uniform(.84, 1.2), ovate, shed(c, warm), .09)


def oak(c):
    """Lobed leaves in rosettes at the ends of short twigs."""
    rng = c.rng
    twigs = fork(c, 10, .215)
    for i, line in enumerate(twigs):
        warm = rng.uniform(-.04, .08)
        for k, off in enumerate(rng.permutation(np.linspace(-2.3, 2.3, 17))):
            ln = rng.uniform(.058, .086) * (1.1 - .12 * abs(off))
            at = line[-1 - k % 4] + rng.normal(0, .014, 2)
            c.leaf(at, aim(line) + off, ln, ln * .54, glow(c, i / len(twigs), line[-1][1]) * (.74 + .032 * k), oaken, shed(c, warm), .10)


def birch(c):
    """Long thin whips strung with little leaves."""
    rng = c.rng
    twigs = fork(c, 12, .175, .24, (.55, .42, .36))
    for i, line in enumerate(twigs):
        warm = rng.uniform(-.04, .08)
        for t in np.sort(rng.uniform(.25, 1, 30)):
            k = min(int(t * 7), 6)
            p = line[k] + (line[k + 1] - line[k]) * (t * 7 - k)
            c.leaf(p + rng.normal(0, .011, 2), aim(line, k + 1) + rng.choice((1, -1)) * rng.uniform(.2, 1.6), rng.uniform(.030, .046), .026,
                   glow(c, i / len(twigs), p[1]) * 1.06, ovate, shed(c, warm), .09)


def needles(c, line, length, count, light, lean=(.35, .95)):
    """Needles on both sides of a twig, leaning towards its tip."""
    rng = c.rng
    for t in rng.uniform(0, len(line) - 1, count):
        k = min(int(t), len(line) - 2)
        p = line[k] + (line[k + 1] - line[k]) * (t - k)
        b = aim(line, k + 1) + rng.choice((-1, 1)) * rng.uniform(*lean)
        warm = rng.uniform(-.05, .10)
        c.line([p, p + np.array([cos(b), sin(b)]) * length * rng.uniform(.65, 1.1)], .0042, light * rng.uniform(.66, 1.32), (1 + warm, 1, 1 - warm))


def pine(c):
    """Brushes of long needles at the ends of bare forked twigs."""
    twigs = fork(c, 9, .25, .28, (.85, .62, .46))
    for i, line in enumerate(twigs):
        for turned in (-.7, .7, 0):
            brush = c.twig(line[-3], aim(line) + turned, .11, .4, 5)
            light = glow(c, i / len(twigs), line[-1][1]) * (1.12 if turned == 0 else .92)
            needles(c, brush, .082, 60, light * .74, (.3, 1.5))
            needles(c, brush, .074, 60, light * 1.15, (.1, 1.1))


def spruce(c):
    """A drooping spruce bough: separate brushes of short needles down both sides, gaps between them."""
    rng = c.rng
    main = c.twig((0, 0), pi / 2, .94, .25, 24)
    c.line(main, .011, .30, (1.15, .85, .62))
    brushes = [(main[:13], .1)]
    for k in range(3, 23, 2):
        t = k / 24
        for s in (1, -1):
            if rng.random() < .10:
                continue
            ln = (.40 * (1 - t) ** .8 + .06) * rng.uniform(.55, 1.15) * min(1.0, .50 + t * 2)
            line = c.twig(main[min(23, k + (s > 0))], pi / 2 - s * rng.uniform(.70, .98), ln, .5, 8)
            brushes.append((line, t))
            if ln > .15:
                brushes.append((c.twig(line[4], aim(line, 5) - s * .45, ln * .5, .4, 5), t))
    brushes = [brushes[i] for i in rng.permutation(len(brushes))] + [(main[12:], .55)]
    for i, (line, t) in enumerate(brushes):
        c.line(line, .0045, .28, (1.15, .85, .62))
        needles(c, line, .030, int(520 * np.hypot(*(line[-1] - line[0]))) + 24, glow(c, i / len(brushes), .20 + .55 * t), (.5, 1.0))


def fern(c):
    """Bracken: a frond of fronds, each side leaf cut into fingers, some of them browned."""
    rng = c.rng
    main = c.twig((0, 0), pi / 2, .96, .30, 26)
    order = [(k, s) for k in range(3, 26) for s in (1, -1)]
    for k, s in order:
        t = k / 26
        ln = (.45 * sin(pi * min(1, .20 + t * .82)) ** .75 + .015) * rng.uniform(.86, 1.08)
        if rng.random() < .05:
            continue
        side = c.twig(main[k], pi / 2 - s * (1.18 - .40 * t + rng.normal(0, .05)), ln, .55, 14)
        sere = rng.random() < .06
        tint, v = ((1.20, .96, .66), .44) if sere else ((1 + rng.uniform(-.05, .08), 1, .90), rng.uniform(.38, .54))
        for j in range(1, 15):
            u = j / 14
            a = np.arctan2(*(side[j] - side[j - 1])[::-1])
            for q in (1, -1):
                c.leaf(side[j], a + q * (1.05 - .3 * u), (.062 * (1 - u) ** .8 + .008) * (1.15 - .55 * t), .019 * (1.2 - .6 * t), v * (1.05 if q > 0 else .84) * rng.uniform(.88, 1.10), lance, tint)
        c.line(side, .0045, v * .8, (1.0, .95, .7))
    c.line(main, .012, .36, (1.12, .92, .60))


def ivy(c):
    rng = c.rng
    lobes = ((-1.15, .62), (-.60, .84), (0, 1.05), (.60, .84), (1.15, .62))
    for line in [c.twig((rng.uniform(-.3, .3), rng.uniform(0, .2)), pi / 2 + rng.uniform(-.6, .6), rng.uniform(.6, .95), .9) for _ in range(8)]:
        c.line(line, .007, .30, (1.0, .75, .55))
    for i in range(330):
        p = np.array([rng.normal(0, .185), .48 + rng.normal(0, .20)])
        if not (-.44 < p[0] < .44 and .05 < p[1] < .93):
            continue
        s = rng.uniform(.044, .072)
        a = rng.normal(-pi / 2, .7)
        v = (.27 + .30 * i / 330) * rng.uniform(.85, 1.15)
        pts = [p]
        for off, r in lobes:
            pts += [p + s * .62 * np.array([cos(a + off - .29), sin(a + off - .29)]), p + s * r * np.array([cos(a + off), sin(a + off)])]
        pts.append(p + s * .42 * np.array([cos(a + 1.2), sin(a + 1.2)]))
        c.poly(pts, v)
        for off, r in lobes[1:4]:
            c.line([p, p + s * r * .85 * np.array([cos(a + off), sin(a + off)])], .0028, v * 1.35)


def blades(c, count, height, width, lean, dry=0.0, heads=False, green=(1, 1, .80), root=.62):
    """A fan of grass. root: how dark it is at the foot, so a clump grows out of shade and not out of a hard edge."""
    rng = c.rng
    for i in range(count):
        x = rng.normal(0, .085)
        a = pi / 2 - x * lean * 5 + rng.normal(0, .10)
        h = height * rng.uniform(.45, 1.0) * (1 - .30 * min(1, abs(a - pi / 2)))
        line = c.twig((x, -.02), a, h, 1.0, 10)
        w = width * rng.uniform(.6, 1.2)
        d = np.gradient(line, axis=0)
        d = np.stack([-d[:, 1], d[:, 0]], 1) / np.maximum(1e-6, np.hypot(*d.T))[:, None]
        t = np.arange(len(line)) / (len(line) - 1)
        taper = (np.minimum(1, .60 + 1.4 * t) * (1 - t ** 1.9))[:, None] * w / 2
        depth = i / count
        brown = rng.random() < dry
        tint = (1.22, 1.04, .68) if brown else (green[0] * (1 + rng.uniform(-.08, .12)), *green[1:])
        base = (.30 + .24 * depth) * rng.uniform(.85, 1.15) * (1.12 if brown else 1)
        for k in range(len(line) - 1):          # lighter towards the tip
            v = base * (root + (1.24 - root) * (k / (len(line) - 1)) ** .8)
            c.poly([line[k] + d[k] * taper[k], line[k + 1] + d[k + 1] * taper[k + 1], line[k + 1], line[k]], v * 1.10, tint)
            c.poly([line[k] - d[k] * taper[k], line[k + 1] - d[k + 1] * taper[k + 1], line[k + 1], line[k]], v * .88, tint)
        if heads and rng.random() < .40:
            for k in range(24):
                t = rng.uniform(.70, 1.0) * (len(line) - 1)
                j = min(int(t), len(line) - 2)
                p = line[j] + rng.normal(0, .008, 2)
                c.leaf(p, a + rng.choice((-1, 1)) * rng.uniform(.2, .7), .030, .010, rng.uniform(.42, .60), lance, (1.12, 1.0, .76))


def grass(c):
    blades(c, 46, .92, .042, 1.15, .07, green=(.94, 1, .80), root=.28)


def hay(c):
    blades(c, 40, .98, .015, .75, .40, heads=True, root=.35)


def reed(c):
    blades(c, 26, .98, .026, .45, .22, root=.45)
    for _ in range(5):
        x = c.rng.uniform(-.17, .17)
        line = c.twig((x, 0), pi / 2 - x * 1.0, c.rng.uniform(.74, .92), .2)
        c.line(line, .007, .45, (1.1, 1, .6))
        a, b = line[-3], line[-1]
        c.draw.line([c.px(a), c.px(b)], fill=c.paint(.31, (1.25, .82, .52)), width=int(.026 * N))


def wheat(c):
    rng = c.rng
    for i in range(30):
        x = rng.normal(0, .15)
        line = c.twig((x, 0), pi / 2 - x * .5 + rng.normal(0, .05), rng.uniform(.70, .84), .5)
        v = rng.uniform(.50, .72)
        c.line(line, .007, v * .8, (1.18, 1.0, .58))
        a = np.arctan2(*(line[-1] - line[-2])[::-1])
        for k in range(9):
            p = line[-1] + np.array([cos(a), sin(a)]) * k * .014
            for s in (1, -1):
                c.leaf(p, a + s * .42, .036, .015, v * rng.uniform(.9, 1.25), ovate, (1.22, 1.0, .55))
                c.line([p, p + np.array([cos(a + s * .22), sin(a + s * .22)]) * .085], .0024, v, (1.2, 1, .6))


MEADOW = (.88, .98, .52)        # flowers keep their own colours, so their leaves must match the turf by themselves


def stems(c, count, height, bend=.6):
    """Flower stalks fanning out of the leaves, the back ones first. Yields (stalk, how near the front)."""
    for i in range(count):
        x = c.rng.uniform(-.13, .13)
        line = c.twig((x, 0), pi / 2 - x * 3.2 + c.rng.normal(0, .08), c.rng.uniform(*height), bend)
        line[:, 0] = .41 * np.tanh(line[:, 0] / .41)        # keep the blooms inside the cell
        yield line, i / count


def daisy(c):
    """Ox-eye daisies: small, tousled, seen half from the side, some with petals gone."""
    rng = c.rng
    blades(c, 40, .62, .034, 1.2, .08, green=MEADOW, root=.35)
    for line, near in stems(c, 9, (.44, .74)):
        c.line(line, .009, .36, MEADOW)
        for k in (2, 4, 6):
            c.leaf(line[k], pi / 2 + rng.choice((-1, 1)) * rng.uniform(.6, 1.1), .11, .026, .38, oaken, MEADOW)
        p, face = line[-1], rng.uniform(.38, .85)
        tip = rng.uniform(-.5, .5)
        r = .058 * rng.uniform(.78, 1.12)
        along, up = np.array([cos(tip), sin(tip)]), np.array([-sin(tip), cos(tip)]) * face
        for k in rng.permutation(14):
            if rng.random() < .10:
                continue
            a = 2 * pi * k / 14 + rng.normal(0, .09)
            d, e = along * cos(a) + up * sin(a), up * cos(a) - along * sin(a)
            far = r * rng.uniform(.80, 1.10)
            c.poly([p + d * r * .2 - e * r * .07, p + d * far * .7 - e * r * .13, p + d * far, p + d * far * .7 + e * r * .13, p + d * r * .2 + e * r * .07],
                   (.60 + .16 * near + .10 * sin(a)) * rng.uniform(.88, 1.06), (1, .98, .90))
        q = r * .32
        c.draw.ellipse([*c.px((p[0] - q, p[1] + q * face)), *c.px((p[0] + q, p[1] - q * face * .8))], fill=c.paint(.60, (1.05, .74, .22)))
        c.draw.ellipse([*c.px((p[0] - q * .6, p[1] + q * face)), *c.px((p[0] + q * .3, p[1] + q * face * .1))], fill=c.paint(.72, (1.05, .78, .28)))


def poppy(c):
    """Field poppies: crumpled bowls on thin stalks, a few still nodding in bud, one or two gone to seed."""
    rng = c.rng
    blades(c, 38, .60, .030, 1.2, .14, green=MEADOW, root=.35)
    for i, (line, near) in enumerate(stems(c, 10, (.40, .70), .8)):
        c.line(line, .007, .36, MEADOW)
        for k in (1, 3, 4):
            c.leaf(line[k], pi / 2 + rng.choice((-1, 1)) * rng.uniform(.5, 1.0), .15, .034, .36, oaken, MEADOW)
        p = line[-1]
        if i % 5 == 1:          # bud, hanging its head
            c.leaf(p, -pi / 2 + rng.normal(0, .4), .062, .036, .38, ovate, MEADOW)
            continue
        if i % 5 == 3:          # seed pod
            c.leaf(p - (0, .01), pi / 2, .052, .036, .44, ovate, (1.05, 1, .70))
            c.line([p + (-.016, .042), p + (.016, .042)], .010, .34, (1.05, 1, .70))
            continue
        r = .078 * rng.uniform(.75, 1.10)
        lean = rng.uniform(-.45, .45)
        across, up = np.array([cos(lean), sin(lean)]), np.array([-sin(lean), cos(lean)])

        def petal(side, width, low, high, v):
            n = 9
            rim = [side * across * r + (across * (u - .5) * width * 2 + up * (low + (high - low) * sin(pi * u) ** .5 + rng.normal(0, .06))) * r for u in np.linspace(0, 1, n)]
            c.poly([p, *(p + q for q in rim)], v, (1.0, .23, .15))
            for q in rim[1:-1:2]:
                c.line([p + q * .35, p + q * .92], .003, v * .74, (1.0, .21, .14))
        petal(0, .95, .25, 1.10, .36)
        c.draw.ellipse([*c.px(p + np.array([-.30, .62]) * r), *c.px(p + np.array([.30, .22]) * r)], fill=c.paint(.09, (1, .9, .9)))
        petal(-.30, .62, .10, .72, .50 + .08 * near)
        petal(.34, .58, .08, .62, .44 + .08 * near)


def bluebell(c):
    """Bluebells: arching stalks with the bells all hanging off one side."""
    rng = c.rng
    blades(c, 44, .62, .034, 1.15, .03, green=(.76, .96, .50), root=.35)
    for line, near in stems(c, 10, (.62, .92), .3):
        side = 1 if line[-1][0] > line[0][0] else -1
        bend = np.linspace(0, 1, len(line))[:, None] ** 2.6 * (side * .07, -.09)
        line = line + bend
        c.line(line, .009, .34, (.80, 1.0, .62))
        for k in range(9):
            t = (.50 + .50 * k / 8) * (len(line) - 1)
            j = min(int(t), len(line) - 2)
            p = line[j] + (line[j + 1] - line[j]) * (t - j)
            size = .060 * (1.1 - .45 * k / 8)
            c.leaf(p, -pi / 2 + side * rng.uniform(.05, .65), size, size * .62, (.36 + .13 * near) * rng.uniform(.85, 1.2), lambda t: min(1, 2.6 * t) ** .6 * (.72 + .28 * t), (.74, .76, 1.12))


def twigs(c):
    rng = c.rng

    def grow(p, a, length, width, depth):
        line = c.twig(p, a, length, .5, 7)
        c.line(line, width, rng.uniform(.34, .50), (1.05, .92, .78))
        if depth:
            for k in range(2, 8):
                if rng.random() < .75:
                    grow(line[k], a + rng.choice((-1, 1)) * rng.uniform(.4, 1.0), length * rng.uniform(.38, .60), width * .55, depth - 1)
    for a in (0, .28, -.30):
        grow((0, 0), pi / 2 + a, .58, .015, 3)


def moss(c):
    """Hangs: turn the card upside down."""
    rng = c.rng
    for i in range(300):
        x = rng.normal(0, .17)
        ln = rng.uniform(.25, .95) * max(.1, 1 - abs(x) * 1.7)
        line = c.twig((x, 0), pi / 2 + rng.normal(0, .08), ln, .7, 9)
        c.line(line, rng.uniform(.004, .010), (.30 + .26 * i / 300) * rng.uniform(.8, 1.2), (1.0 + rng.uniform(-.05, .1), 1, .82))


def soften(a, radius):
    f = np.fft.rfftfreq(a.shape[1])[None, :] ** 2 + np.fft.fftfreq(a.shape[0])[:, None] ** 2
    return np.maximum(0, np.fft.irfft2(np.fft.rfft2(a) * np.exp(-2 * (pi * radius) ** 2 * f), a.shape))


def finish(name):
    c = Cell(sum(map(ord, name)) * 31)
    globals()[name](c)
    im = c.image.resize((CELL, CELL), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32)
    rgb, alpha = a[..., :3], a[..., 3:] / 255
    # Bleed colour outward so mipmaps never pick up a dark fringe.
    flat, weight = rgb * alpha, alpha
    out = np.where(alpha > .02, rgb, 0)
    for radius in (2, 5, 12, 40):
        blur = [soften(x, radius) for x in (*np.moveaxis(flat, 2, 0), weight[..., 0])]
        near = np.stack(blur[:3], 2) / np.maximum(blur[3], 1e-4)[..., None]
        out = np.where((out.sum(2, keepdims=True) == 0) & (blur[3][..., None] > 1e-3), near, out)
    mean = flat.sum((0, 1)) / max(1e-6, weight.sum())
    out = np.where(out.sum(2, keepdims=True) == 0, mean, out)
    return np.rint(np.clip(np.concatenate([out, alpha * 255], 2), 0, 255)).astype(np.uint8)


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(8) as pool:
        made = list(pool.map(finish, SPRAYS))
    sheet = np.concatenate([np.concatenate(made[r * GRID:(r + 1) * GRID], 1) for r in range(GRID)], 0)
    Image.fromarray(sheet, "RGBA").save(OUT, optimize=True)
    print("wrote", OUT, sheet.shape, OUT.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
