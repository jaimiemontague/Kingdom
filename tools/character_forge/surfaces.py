"""Paint the surface textures every 3D character shares: weave, grain, scratches, rings, grime.

    .venv\\Scripts\\python.exe tools/character_forge/surfaces.py

Writes ``assets/models/characters/surfaces.png``: one SIZE x SIZE tile per material,
stacked top to bottom in the order of ``LAYERS``. Every tile repeats seamlessly.

Channels: R, G = slope of the surface (sideways, up; 128 is flat), B = lighter or
darker than the paint (128 is unchanged), A = wear (255 is most worn: bare metal
rust, scuffed leather, stain).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

SIZE = 256
LAYERS = ("plain", "cloth", "leather", "metal", "skin", "fur", "wood", "bone", "hide", "mail", "grime")
OUT = Path(__file__).resolve().parents[2] / "assets" / "models" / "characters" / "surfaces.png"

V, U = np.mgrid[0:SIZE, 0:SIZE] / SIZE         # V grows downwards in the image; flipped on save


def unit(a):
    a = a - a.min()
    return a / max(1e-9, a.max())


def noise(seed, low, high, stretch=(1.0, 1.0)):
    """Seamless noise with features between 1/high and 1/low of the tile. stretch > 1 lengthens along (u, v)."""
    rng = np.random.default_rng(seed)
    f = np.fft.fftfreq(SIZE) * SIZE
    fv, fu = np.meshgrid(f * stretch[1], f * stretch[0], indexing="ij")
    k = np.hypot(fu, fv)
    keep = np.exp(-(k / high) ** 4) * (1 - np.exp(-(k / max(low, 1e-6)) ** 4)) / np.maximum(k, 1.0)
    keep[0, 0] = 0
    out = np.fft.ifft2(np.fft.fft2(rng.standard_normal((SIZE, SIZE))) * keep).real
    return out / out.std()


def cells(seed, count, stretch=(1.0, 1.0)):
    """Seamless Worley noise: distance to the nearest and second nearest point, and which point."""
    rng = np.random.default_rng(seed)
    pts = rng.random((count, 2))
    d = np.empty((count, SIZE, SIZE), np.float32)
    for i, (pu, pv) in enumerate(pts):
        du = np.abs(U - pu)
        dv = np.abs(V - pv)
        d[i] = np.hypot(np.minimum(du, 1 - du) / stretch[0], np.minimum(dv, 1 - dv) / stretch[1])
    order = np.argsort(d, axis=0)[:2]
    near = np.take_along_axis(d, order, axis=0)
    return near[0], near[1], order[0]


def strokes(seed, count, length, width, spread=np.pi):
    """Seamless random scratches. Returns 0..1 coverage."""
    rng = np.random.default_rng(seed)
    out = np.zeros((SIZE, SIZE))
    for _ in range(count):
        cu, cv, a = rng.random(), rng.random(), rng.uniform(-spread / 2, spread / 2)
        ln, wd = length * rng.uniform(.3, 1), width * rng.uniform(.5, 1.4)
        du = (U - cu + .5) % 1 - .5
        dv = (V - cv + .5) % 1 - .5
        along, across = du * np.cos(a) + dv * np.sin(a), -du * np.sin(a) + dv * np.cos(a)
        across = across + along ** 2 * rng.uniform(-1.5, 1.5)
        out = np.maximum(out, np.exp(-(across / wd) ** 2) * np.clip(1.2 - np.abs(along) / ln, 0, 1) * rng.uniform(.4, 1))
    return out


def tile(height, tone, wear, depth):
    """height: any units, depth scales it into slope. tone: -1..1. wear: 0..1."""
    du = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * .5 * depth
    dv = (np.roll(height, 1, 0) - np.roll(height, -1, 0)) * .5 * depth     # up the tile
    rgba = np.stack([.5 - du * .5, .5 - dv * .5, .5 + tone * .5, wear], -1)
    return np.rint(np.clip(rgba, 0, 1) * 255).astype(np.uint8)


def plain():
    n = noise(1, 3, 30)
    return tile(n, .10 * noise(2, 2, 12) + .05 * noise(3, 12, 60), unit(n), .25)


def cloth():
    """Coarse homespun: over-under weave, uneven threads, slubs and rubbed patches."""
    threads = 34
    wob_u, wob_v = noise(10, 1, 7) * .0022, noise(11, 1, 7) * .0022
    a, b = (U + wob_u) * threads, (V + wob_v) * threads
    over = (np.floor(a) + np.floor(b)) % 2
    warp = np.sqrt(np.clip(1 - (2 * (a % 1) - 1) ** 2, 0, 1)) * (.62 + .38 * np.sin(np.pi * (b % 1)))
    weft = np.sqrt(np.clip(1 - (2 * (b % 1) - 1) ** 2, 0, 1)) * (.62 + .38 * np.sin(np.pi * (a % 1)))
    h = np.where(over > 0, warp, weft)
    rng = np.random.default_rng(12)
    per_warp = rng.normal(0, 1, threads)[np.floor(a).astype(int) % threads]
    per_weft = rng.normal(0, 1, threads)[np.floor(b).astype(int) % threads]
    thread_tone = np.where(over > 0, per_warp, per_weft)
    creases = noise(13, 1.5, 7, (1.0, 2.2))
    tone = .42 * (h - .62) + .085 * thread_tone + .10 * noise(14, 2, 14) + .05 * creases
    wear = unit(noise(15, 1.5, 12) + .5 * h)
    return tile(h * .85 + creases * 1.5, tone, wear, .62)


def leather():
    """Creased hide: small pebbled cells, long folds, pale scuffs."""
    d1, d2, which = cells(20, 420)
    crack = np.clip((d2 - d1) * 46, 0, 1) ** .6
    folds = noise(21, 2, 11, (1.0, 1.9))
    ridged = -np.abs(noise(22, 2, 9))
    scuff = strokes(23, 44, .10, .0035)
    tone = .30 * (crack - .78) + .13 * noise(24, 2, 16) + .20 * np.clip(ridged + .35, -.6, .2) + .32 * scuff
    tone += .05 * np.random.default_rng(25).normal(0, 1, 420)[which]
    wear = np.clip(unit(noise(26, 1.5, 10)) * .8 + scuff * .8, 0, 1)
    return tile(crack * 1.5 + folds * 1.2 + ridged * 1.6 - scuff * .5, tone, wear, .52)


def metal():
    """Hammered plate: shallow dents, scratches, pits, blooms of rust and tarnish."""
    dents = noise(30, 2.5, 9)
    fine = strokes(31, 230, .16, .0022)
    deep = strokes(32, 16, .22, .0050)
    # Pits gather where rust has been, instead of dotting the plate evenly.
    pit = np.clip(noise(33, 26, 90) - 1.75 + .55 * noise(37, 1.5, 8), 0, 1.2)
    bloom = noise(34, 1.5, 22) + .45 * noise(35, 14, 60)
    tone = .11 * noise(36, 1.5, 12) + .24 * fine - .34 * deep - .26 * np.clip(pit, 0, 1) - .06 * np.abs(dents)
    wear = np.clip((bloom + .1) * .34 + .30 * np.clip(pit, 0, 1), 0, 1)
    return tile(dents * 3.3 - fine * .8 - deep * 2.6 - pit * 1.1, tone, wear, .55)


def skin():
    """Weathered skin: pores, fine wrinkles, blotches."""
    d1, d2, _ = cells(40, 900)
    grain = np.clip((d2 - d1) * 60, 0, 1)
    lines = -np.abs(noise(41, 4, 20, (2.2, 1.0)))
    tone = .10 * noise(42, 2, 10) + .07 * noise(43, 10, 40) + .10 * (grain - .7) + .07 * lines
    return tile(grain * .55 + lines * .9 + noise(44, 3, 14) * .5, tone, unit(noise(45, 2, 14)), .50)


def fur():
    """Matted strands running up and down the tile."""
    bend = noise(50, 1, 5) * .018
    rows = np.rint((U + bend) * SIZE).astype(int) % SIZE
    strands = np.take_along_axis(noise(51, 9, 90, (1.0, 9.0)), rows, 1)
    clumps = np.take_along_axis(noise(52, 4, 26, (1.0, 4.0)), rows, 1)
    tone = .26 * strands * .8 + .20 * clumps
    return tile(strands * .75 + clumps * 1.7, tone, unit(clumps), .62)


def wood():
    """Split, weathered timber: grain up and down the tile, checks and a few knots."""
    warp = noise(60, 1, 5, (1.0, 2.0)) * .035
    for ku, kv, r in ((.27, .33, .06), (.74, .79, .05)):
        du, dv = (U - ku + .5) % 1 - .5, ((V - kv + .5) % 1 - .5) * .55
        warp = warp + .085 * np.exp(-(du ** 2 + dv ** 2) / r ** 2) * du / r * 1.6
    x = np.rint((U + warp) * SIZE).astype(int) % SIZE
    grain = np.take_along_axis(noise(61, 6, 80, (1.0, 14.0)), x, 1)
    bands = np.take_along_axis(noise(62, 3, 14, (1.0, 7.0)), x, 1)
    split = np.clip(np.take_along_axis(noise(63, 8, 40, (1.0, 11.0)), x, 1) - 1.5, 0, 1)
    tone = .17 * grain + .17 * bands - .75 * split
    return tile(grain * .9 + bands * .8 - split * 4, tone, unit(bands), .58)


def bone():
    """Old bone: pits, hairline cracks, brown staining."""
    crack = np.exp(-(noise(70, 2, 12, (1.0, 1.8)) / .055) ** 2)
    pits = np.clip(noise(71, 14, 50) - 1.15, 0, 1.5)
    tone = -.42 * crack - .34 * pits + .12 * noise(72, 2, 14) + .05 * noise(73, 14, 60)
    return tile(noise(74, 3, 14) * 1.1 - crack * 1.3 - pits * 1.6, tone, unit(noise(75, 1.5, 9)), .55)


def hide():
    """Thick hide or scales: raised plates with dark seams."""
    d1, d2, which = cells(80, 170, (1.25, 1.0))
    seam = np.clip((d2 - d1) * 24, 0, 1) ** .7
    dome = np.clip(1 - d1 * 11, -1, 1)
    tone = .50 * (seam - .8) + .10 * dome + .07 * noise(81, 3, 20) + .07 * np.random.default_rng(82).normal(0, 1, 170)[which]
    return tile(seam * 3.0 + dome * 1.8 + noise(83, 6, 30) * .35, tone, unit(noise(84, 2, 10)), .60)


def mail():
    """Interlinked rings, every other row leaning the other way."""
    across, down = 16, 20
    best = np.full((SIZE, SIZE), -9.0)
    for row in range(-1, down + 1):
        shift = .5 * (row % 2)
        lean = .16 if row % 2 else -.16
        cv = (row + .5) / down
        dv = (V - cv) * down
        du = ((U * across - shift) % 1 - .5)
        r = np.hypot(du * 1.02, (dv + lean * du) * .80)
        ring = 1 - ((r - .43) / .125) ** 2
        best = np.maximum(best, np.where(ring > 0, np.sqrt(np.clip(ring, 0, 1)) + .25 * du * (1 if row % 2 else -1), -9))
    h = np.where(best < -1, -.7, best)
    tone = np.where(best < -1, -.50, .30 * h - .08) + .07 * noise(90, 2, 14)
    return tile(h * 2.0, tone, unit(noise(91, 1.5, 12)), .42)


def grime():
    """Large marks laid over everything, about a metre and a half to the tile.

    R, G: broad dents and rumples. B: dirt blotches. A: drips, smears and splatter.
    """
    rumple = noise(100, 2, 9)
    blot = noise(101, 2, 26) + .55 * noise(102, 9, 50)
    drip = noise(103, 5, 60, (1.0, 7.0)) + .5 * noise(104, 2, 12)
    drops = np.zeros((SIZE, SIZE))
    rng = np.random.default_rng(105)
    for _ in range(190):
        du, dv = (U - rng.random() + .5) % 1 - .5, (V - rng.random() + .5) % 1 - .5
        drops = np.maximum(drops, np.clip(1.6 - np.hypot(du, dv * rng.uniform(.6, 1.1)) / rng.uniform(.003, .013), 0, 1))
    marks = np.clip(.42 + .20 * drip, 0, 1)
    return tile(rumple * 3.0, .36 * blot, np.maximum(marks, drops), .42)


def main():
    sheet = np.concatenate([globals()[name]()[::-1] for name in LAYERS])   # row 0 of each tile = bottom
    OUT.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(sheet, "RGBA").save(OUT, optimize=True)
    print("wrote", OUT, sheet.shape, OUT.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
