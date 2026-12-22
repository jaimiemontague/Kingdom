"""Paint the ground: turf, forest litter, trodden earth, road stones, shingle and bare rock.

    .venv\\Scripts\\python.exe tools/world_forge/ground.py

Writes ``assets/textures/world/ground.png``: one seamless SIZE x SIZE tile per layer, stacked in
the order of ``LAYERS``. RGB is the colour with the game's own sunlight already falling on it
(the sun never moves), A is height, so stones stand out of the grass where two layers meet.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from math import cos, pi, sin
from pathlib import Path
import sys

import numpy as np
from PIL import Image

import surfaces
from surfaces import base

LAYERS = ("turf", "litter", "earth", "road", "shingle", "crag")
SIZE = 1024
TILES = 4.0             # map tiles covered by one repeat
OUT = surfaces.OUT.parent / "ground.png"
sys.path.insert(0, str(surfaces.ROOT))
from game.graphics.env_grade import SUN_DIR_WORLD  # noqa: E402

SUN = np.array([SUN_DIR_WORLD[i] for i in (0, 2, 1)])       # east, north, up

surfaces.SIZE = base.SIZE = SIZE
surfaces.V, surfaces.U = base.V, base.U = V, U = np.mgrid[0:SIZE, 0:SIZE] / SIZE     # V runs south
noise, cells, unit = base.noise, surfaces.cells, base.unit


def hexed(*codes):
    return np.array([[int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)] for c in codes])


def ramp(t, *codes):
    """Colour along a gradient of hex codes, t from 0 to 1."""
    colors = hexed(*codes)
    x = np.clip(t, 0, 1) * (len(colors) - 1)
    i = np.clip(x.astype(int), 0, len(colors) - 2)
    f = (x - i)[..., None]
    return colors[i] * (1 - f) + colors[i + 1] * f


def lit(color, height, depth, ambient=.50):
    """Shade by the slope of ``height`` and darken the hollows."""
    gu = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * .5 * depth
    gv = (np.roll(height, 1, 0) - np.roll(height, -1, 0)) * .5 * depth       # north is up
    n = np.stack([-gu, -gv, np.ones_like(gu)], -1)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    shade = ambient + (1 - ambient) / SUN[2] * np.clip(n @ SUN, 0, None)
    wide = np.fft.irfft2(np.fft.rfft2(height) * _blur(9), height.shape)
    hollow = np.clip((wide - height) * .55, -.12, .55)
    return color * (shade * (1 - hollow))[..., None]


def _blur(radius):
    f = np.fft.rfftfreq(SIZE)[None, :] ** 2 + np.fft.fftfreq(SIZE)[:, None] ** 2
    return np.exp(-2 * (pi * radius) ** 2 * f)


def stamp(color, height, at, mask, rgb, high):
    """Lay a small painted patch over the tile, wrapping round the edges."""
    h, w = mask.shape
    rows = (np.arange(h) + int(at[1]) - h // 2) % SIZE
    cols = (np.arange(w) + int(at[0]) - w // 2) % SIZE
    grid = np.ix_(rows, cols)
    m = mask[..., None]
    color[grid] = color[grid] * (1 - m) + rgb * m
    height[grid] = height[grid] * (1 - mask) + high * mask


def blade(rng, length, width, angle):
    """One grass blade seen from above: mask and lengthwise position."""
    r = int(length) + 3
    y, x = np.mgrid[-r:r + 1, -r:r + 1].astype(float)
    along = x * cos(angle) + y * sin(angle)
    across = -x * sin(angle) + y * cos(angle) - rng.uniform(-.012, .012) * along ** 2
    t = along / length
    half = width * np.clip(1 - np.abs(t) ** 1.6, 0, 1)
    return np.clip(half - np.abs(across) + .5, 0, 1) * (np.abs(t) < 1), t


def turf():
    rng = np.random.default_rng(1)
    clump = unit(noise(400, 3, 16))
    dry = unit(noise(401, 1.5, 7))
    color = ramp(unit(noise(402, 10, 80)), "#2b3018", "#3a3b20", "#463f28")
    height = noise(403, 4, 40) * .5
    codes = [hexed("#46562a", "#53652f", "#637238"), hexed("#6d7440", "#7f7d4a", "#948a58")]
    for i in range(21000):
        x, y = rng.integers(0, SIZE, 2)
        lush = clump[y, x]
        length = rng.uniform(7, 17) * (.65 + .6 * lush)
        mask, t = blade(rng, length, rng.uniform(.8, 1.7), rng.uniform(0, 2 * pi))
        straw = rng.random() < .05 + .24 * max(0, dry[y, x] - .45)
        c = codes[int(straw)][rng.integers(3)] * rng.uniform(.80, 1.16) * (.72 + .36 * i / 21000)
        rgb = c * (1 + .24 * t)[..., None]
        stamp(color, height, (x, y), mask * .94, rgb, .5 + 1.6 * i / 21000 + .7 * lush)
    return lit(color * (.86 + .26 * clump)[..., None], height, .55, .62), height


def litter():
    """Under the trees: last year's leaves, needles, twigs and moss."""
    rng = np.random.default_rng(2)
    color = ramp(unit(noise(410, 4, 50)), "#241d13", "#33291a", "#41351f")
    height = noise(411, 4, 40) * .5
    moss = np.clip(.62 * noise(412, 2, 9) + .50 * noise(415, 14, 70) - .52, 0, 1)
    leaves = hexed("#5d4526", "#6d5230", "#4b3a22", "#7a5e36", "#584a2c", "#665034")
    for i in range(7600):
        x, y = rng.integers(0, SIZE, 2)
        if rng.random() < .40:                          # needle or twig
            mask, t = blade(rng, rng.uniform(6, 18), rng.uniform(.5, 1.0), rng.uniform(0, 2 * pi))
        else:
            mask, t = blade(rng, rng.uniform(5, 11), rng.uniform(2.2, 4.4), rng.uniform(0, 2 * pi))
        c = leaves[rng.integers(len(leaves))] * rng.uniform(.70, 1.18)
        stamp(color, height, (x, y), mask * .95, c * (1 + .18 * t)[..., None], .4 + 1.7 * i / 7600)
    fuzz = noise(413, 40, 200)
    m = np.clip(moss * 1.25, 0, .80)[..., None]
    color = color * (1 - m) + ramp(unit(fuzz + noise(414, 6, 30)), "#2e3a17", "#465424", "#5d6a30") * m
    return lit(color, height + moss * .7 + .25 * fuzz * moss, .60, .60), height + moss


def free_spot(rng, taken, size):
    """Somewhere no larger stone lies yet, or None."""
    for _ in range(12):
        at = rng.integers(0, SIZE, 2)
        ring = [(0, 0)] + [(size * .85 * cos(a), size * .85 * sin(a)) for a in np.arange(8) * pi / 4]
        if not any(taken[int(at[1] + dy) % SIZE, int(at[0] + dx) % SIZE] for dx, dy in ring):
            return at


def pebbles(seed, count, low, high, codes, color, height, lift=1.6, sunk=.2):
    """Scatter stones, largest first, each resting on the ground under it."""
    rng = np.random.default_rng(seed)
    taken = np.zeros((SIZE, SIZE), bool)
    ground = height.copy()
    codes = hexed(*codes)
    for size in np.sort(rng.uniform(0, 1, count) ** 3.2)[::-1] * (high - low) + low:
        r = int(size * 1.5) + 3
        y, x = np.mgrid[-r:r + 1, -r:r + 1].astype(float)
        a = rng.uniform(0, pi)
        u, v = (x * cos(a) + y * sin(a)) / size, (-x * sin(a) + y * cos(a)) / (size * rng.uniform(.58, .92))
        th = np.arctan2(v, u)
        edge = 1 + sum(rng.uniform(-w, w) * np.cos(k * th + rng.uniform(0, 6)) for k, w in ((2, .10), (3, .075), (4, .04), (5, .02)))
        d = np.hypot(u, v) / edge
        mask = np.clip((1 - d) * size * .8, 0, 1)
        dome = np.sqrt(np.clip(1 - d ** 2.6, 0, 1))
        at = free_spot(rng, taken, size)
        if at is None:
            continue
        floor = ground[at[1], at[0]] + sunk
        grid = np.ix_((np.arange(2 * r + 1) + at[1] - r) % SIZE, (np.arange(2 * r + 1) + at[0] - r) % SIZE)
        taken[grid] |= d < 1
        grain = 1 + .05 * rng.standard_normal(mask.shape)
        c = codes[rng.integers(len(codes))] * rng.uniform(.80, 1.14)
        rim = np.clip(1.25 - d, 0, 1)
        shadow = np.clip((1.28 - d) * 3, 0, 1) * (1 - mask) * .42
        stamp(color, height, at, shadow, np.zeros(3) + .06, floor - .4)
        stamp(color, height, at, mask, (c * (.72 + .30 * rim[..., None])) * grain[..., None], floor + lift * dome * (size / high) ** .45)


def earth():
    """Trodden bare ground: cart ruts, scuffs, small stones, straw."""
    rough = noise(420, 4, 60) + .6 * noise(421, 40, 260)
    broad = noise(422, 1.5, 7)
    color = ramp(unit(broad + .45 * rough), "#4a3a27", "#5b4932", "#6c5a40", "#7b694c")
    height = rough * .45 + broad * .5
    pebbles(423, 1500, 1.5, 9, ("#7d705c", "#8b7d67", "#6a5f4f", "#94866e"), color, height, 1.3)
    rng = np.random.default_rng(424)
    for _ in range(420):
        mask, t = blade(rng, rng.uniform(5, 15), .8, rng.uniform(0, 2 * pi))
        stamp(color, height, rng.integers(0, SIZE, 2), mask * .8, hexed("#94804f")[0] * rng.uniform(.8, 1.1) * np.ones((*mask.shape, 1)), 1.0)
    return lit(color, height, .75, .50), height * .8


def road():
    """An old road: worn field stones trodden into the mud."""
    rough = noise(430, 4, 60) + .6 * noise(431, 40, 260)
    color = ramp(unit(noise(432, 2, 9) + .4 * rough), "#3f3224", "#50402d", "#614f38")
    height = rough * .4 - .4
    pebbles(433, 1150, 10, 36, ("#7c7566", "#8a8272", "#6c6558", "#948872", "#787263", "#857660"), color, height, 2.6)
    pebbles(434, 1500, 2, 8, ("#7d705c", "#8b7d67", "#6a5f4f"), color, height, 1.0, .1)
    mud = np.clip(noise(435, 2, 12) - .1, 0, 1)[..., None] * .55
    color = color * (1 - mud) + ramp(unit(rough), "#4b3b29", "#66543b") * mud
    return lit(color, height, .75, .50), height


def shingle():
    """Lake shore: wet sand and rolled stones."""
    rough = noise(440, 30, 300) + .5 * noise(441, 4, 40)
    color = ramp(unit(noise(442, 2, 10) + .35 * rough), "#7d6e55", "#8f7f63", "#a08f71")
    height = rough * .22 + noise(443, 2, 9, (1.0, 2.5)) * .5
    pebbles(444, 2300, 2, 22, ("#8d8676", "#a1998a", "#76706a", "#b0a68f", "#6b645c", "#978a74"), color, height, 1.7, .1)
    return lit(color, height, .75, .52), height


def crag():
    """Stony hill ground: broken bedrock, scree and thin grass."""
    height, shade = 0, 0
    for seed, count, deep in ((450, 34, 1.0), (460, 170, .5)):
        d1, d2, which = cells(seed, count, (1.45, .8), warp=.0045)
        rng = np.random.default_rng(seed + 1)
        level = rng.random(count)[which]
        lean = rng.normal(0, 1, (count, 2))[which]
        seam = np.clip((d2 - d1) * (26 / deep), 0, 1) ** .5
        height = height + deep * (seam * 1.5 + level * 1.8 + .5 * (lean[..., 0] * np.sin(2 * pi * U) + lean[..., 1] * np.sin(2 * pi * V)))
        shade = shade + deep * (.30 * level + .30 * seam)
    rough = noise(452, 5, 60) + .6 * noise(453, 40, 220)
    height = height + rough * .40
    color = ramp(shade * .85 + .30 * unit(rough) + .22 * unit(noise(454, 2, 9)) - .12, "#443f35", "#5f5a4c", "#777161", "#8d8571")
    pebbles(455, 1300, 2, 13, ("#7c7667", "#8a8474", "#686255"), color, height, 1.0)
    grass = np.clip(.75 * noise(456, 2, 12) + .55 * noise(458, 16, 90) - .30 - .25 * (shade - .5), 0, 1)[..., None]
    grass = np.clip(grass * 1.5, 0, .86)
    color = color * (1 - grass) + ramp(unit(noise(457, 60, 300)), "#3a4224", "#525a2e", "#6d6d42") * grass
    return lit(color, height, .62, .52), height


def paint(name):
    color, height = globals()[name]()
    out = np.concatenate([np.clip(color, 0, 1), unit(height)[..., None]], 2)
    return np.rint(out * 255).astype(np.uint8)


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(6) as pool:
        sheet = np.concatenate(list(pool.map(paint, LAYERS)))
    sheet[..., 3] &= 0xF8
    sheet[..., :3] &= 0xFE
    Image.fromarray(sheet, "RGBA").save(OUT, optimize=True)
    print("wrote", OUT, sheet.shape, OUT.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
