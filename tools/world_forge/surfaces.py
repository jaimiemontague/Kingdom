"""Paint the surface tiles that buildings, rocks and trees share: stone, plaster, thatch, bark, grime.

    .venv\\Scripts\\python.exe tools/world_forge/surfaces.py

Writes ``assets/textures/world/surfaces.png``. Same layout and channels as the characters'
sheet (``tools/character_forge/surfaces.py``): one seamless tile per material, stacked in the
order of ``LAYERS``. R, G = slope, B = lighter or darker, A = wear.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
import importlib.util
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
# Both forges have a surfaces.py, so load the characters' one under its own name.
_spec = importlib.util.spec_from_file_location("character_surfaces", ROOT / "tools" / "character_forge" / "surfaces.py")
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)

SIZE = 512
base.SIZE = SIZE
base.V, base.U = V, U = np.mgrid[0:SIZE, 0:SIZE] / SIZE
noise, strokes, tile, unit = base.noise, base.strokes, base.tile, base.unit

# The kit numbers materials in this order (tools/world_forge/kit.py); grime comes last.
LAYERS = ("plain", "cloth", "leather", "metal", "plaster", "straw", "wood", "bone", "stone", "clay", "slate", "rock",
          "bark", "earth", "masonry", "grime")
OUT = ROOT / "assets" / "textures" / "world" / "surfaces.png"


def cells(seed, count, stretch=(1.0, 1.0), jitter=None, warp=0.0):
    """Seamless Worley noise: distance to the nearest and second nearest point, and which point is nearest.

    warp: how far the cell walls wander from straight lines."""
    u, v = (U + warp * noise(seed + 7000, 3, 20), V + warp * noise(seed + 7001, 3, 20)) if warp else (U, V)
    rng = np.random.default_rng(seed)
    pts = rng.random((count, 2)) if jitter is None else jitter(rng)
    near = np.full((SIZE, SIZE), 9.0)
    second = near.copy()
    which = np.zeros((SIZE, SIZE), int)
    for i, (pu, pv) in enumerate(pts):
        du, dv = np.abs(u - pu) % 1, np.abs(v - pv) % 1
        d = np.hypot(np.minimum(du, 1 - du) / stretch[0], np.minimum(dv, 1 - dv) / stretch[1])
        closer = d < near
        second = np.where(closer, near, np.minimum(second, d))
        which[closer] = i
        near = np.where(closer, d, near)
    return near, second, which


base.cells = cells
plain, cloth, leather, metal, bone, grime = base.plain, base.cloth, base.leather, base.metal, base.bone, base.grime


def cracks(seed, count, width, broken=.2, stretch=(1.0, 1.0)):
    """Jagged hairline cracks, 0 to 1. ``broken``: higher leaves fewer, shorter ones."""
    d1, d2, _ = cells(seed, count, stretch, warp=.016)
    return np.exp(-((d2 - d1) / width) ** 2) * np.clip((noise(seed + 9000, 1.5, 7) - broken) * 2.5, 0, 1)


def ridges(seed, low, high, stretch=(1.0, 1.0)):
    return -np.abs(noise(seed, low, high, stretch))


def plaster():
    """Lime daub put on by hand: trowel sweeps, hair cracks, blown patches."""
    lumps = noise(200, 1.5, 9)
    sweep = noise(201, 3, 26, (.55, 1.6))
    crack = cracks(202, 16, .0050, .25)
    grit = noise(204, 40, 150)
    blown = np.clip(noise(205, 1.5, 10) + .35 * noise(206, 12, 60) - 1.35, 0, .5) * 2
    tone = .07 * lumps + .045 * sweep + .045 * grit - .50 * crack - .20 * blown
    return tile(lumps * 2.4 + sweep * .75 + grit * .16 - crack * 1.3 - blown * 1.8, tone, np.clip(unit(noise(207, 1.5, 9)) + .5 * blown, 0, 1), .60)


def straw():
    """Bundled reed and straw running up and down the tile."""
    bend = noise(210, 1, 4) * .0045
    rows = np.rint((U + bend) * SIZE).astype(int) % SIZE
    fine = np.take_along_axis(noise(211, 22, 190, (1.0, 15.0)), rows, 1)
    clump = np.take_along_axis(noise(212, 5, 30, (1.0, 4.5)), rows, 1)
    stray = strokes(213, 210, .085, .0016, spread=1.0).T
    gaps = np.clip(-fine - 1.0, 0, 1.2)
    tone = .17 * fine + .13 * clump + .30 * stray - .34 * gaps + .05 * noise(214, 2, 10)
    return tile(fine * .8 + clump * 1.7 + stray * 1.8 - gaps * 1.6, tone, unit(clump), .62)


def wood():
    """Weathered timber: long grain, checks that open along it, knots, silvered ridges."""
    warp = noise(220, 1, 4, (1.0, 3.2)) * .0085
    for ku, kv, r in ((.21, .30, .040), (.68, .74, .033), (.90, .15, .024)):
        du, dv = (U - ku + .5) % 1 - .5, ((V - kv + .5) % 1 - .5) * .50
        warp = warp + .030 * np.exp(-(du ** 2 + dv ** 2) / r ** 2) * du / r * 1.6
    x = np.rint((U + warp) * SIZE).astype(int) % SIZE
    grain = np.take_along_axis(noise(221, 10, 150, (1.0, 18.0)), x, 1)
    bands = np.take_along_axis(noise(222, 3, 18, (1.0, 8.0)), x, 1)
    split = np.clip(np.take_along_axis(noise(223, 9, 60, (1.0, 12.0)), x, 1) - 1.65, 0, 1)
    tone = .16 * grain + .16 * bands - .85 * split + .04 * noise(224, 2, 9)
    return tile(grain * .85 + bands * .9 - split * 5, tone, unit(bands + .6 * grain), .60)


def stone():
    """One face of a dressed block: tooling marks, pits, chipped edges, lichen."""
    lump = noise(230, 2, 11)
    tool = strokes(231, 300, .045, .0035, spread=.9)
    pits = np.clip(noise(232, 24, 90) - 1.1, 0, 1.6)
    crack = cracks(233, 9, .0065, .55)
    grit = noise(235, 50, 190)
    lichen = np.clip(noise(236, 4, 26) + .5 * noise(237, 20, 90) - 1.25, 0, .8) / .8
    tone = .09 * lump + .06 * noise(238, 2, 8) + .055 * grit - .28 * pits - .50 * crack - .10 * tool + .18 * lichen
    return tile(lump * 1.7 - tool * 1.1 + grit * .22 - pits * 1.3 - crack * 2.2 + lichen * .3, tone, np.maximum(unit(noise(239, 2, 12)) * .7, lichen), .60)


def clay():
    """Fired clay: rough skin, firing blotches, flaked corners, black and yellow lichen spots."""
    skin = noise(240, 14, 90)
    blot = noise(241, 1.5, 9)
    drag = noise(242, 6, 60, (1.0, 6.0))
    flake = np.clip(noise(243, 4, 24) - 1.35, 0, .7)
    spots = np.clip(noise(244, 9, 34) - 1.55, 0, .5) * 2
    tone = .15 * blot + .06 * skin + .05 * drag + .30 * flake - .42 * spots
    return tile(skin * .45 + drag * .4 + blot * .5 - flake * 1.6 + spots * .5, tone, np.maximum(unit(noise(245, 2, 12)) * .75, spots), .55)


def slate():
    """Riven slate: thin flakes breaking away down the tile, scratches, damp patches."""
    d1, d2, which = cells(250, 34, (1.2, .8), warp=.030)
    thick = np.random.default_rng(251).random(34)[which]
    lip = np.exp(-((d2 - d1) / .012) ** 2)
    grain = noise(252, 12, 120, (1.0, 3.5))
    tone = .10 * (thick - .5) + .07 * grain + .08 * noise(253, 1.5, 8) + .12 * strokes(254, 60, .12, .0016) - .16 * lip
    return tile(thick * 5.0 + grain * .4 - lip * .6, tone, unit(noise(255, 1.5, 10)), .60)


def rock():
    """Living rock: broken planes at all angles, deep fissures, weathered grit."""
    out, tones = 0, 0
    for seed, count, deep in ((260, 22, 1.0), (560, 90, .45)):
        d1, d2, which = cells(seed, count, (1.3, .85), warp=.020)
        rng = np.random.default_rng(seed + 1)
        lean = rng.normal(0, 1, (count, 2))[which]
        level = rng.random(count)[which]
        seam = np.exp(-((d2 - d1) / (.014 * deep + .003)) ** 2)
        out = out + deep * (lean[..., 0] * np.sin(2 * np.pi * U) + lean[..., 1] * np.sin(2 * np.pi * V)) * 3.2 + level * 2.6 * deep - seam * 2.4 * deep
        tones = tones + deep * (.15 * (level - .5) - .26 * seam)
    fissure = cracks(262, 7, .010, .15, (.8, 1.4))
    rough = noise(264, 5, 40) + .55 * noise(265, 30, 160)
    tone = tones + .10 * rough - .50 * fissure + .08 * noise(267, 1.5, 7)
    return tile(out + rough * .95 - fissure * 3.5, tone, unit(noise(268, 2, 14)), .60)


def bark():
    """Old bark: long broken plates with black furrows between them, running up the trunk."""
    d1, d2, which = cells(271, 74, (1.0, 4.6), warp=.011)
    plate = np.clip((d2 - d1) * 40, 0, 1) ** .7
    level = np.random.default_rng(276).random(74)[which]
    x = np.rint((U + noise(270, 1, 5, (1.0, 1.6)) * .006) * SIZE).astype(int) % SIZE
    fibre = np.take_along_axis(noise(272, 8, 110, (1.0, 7.0)), x, 1)
    across = np.clip(noise(273, 6, 40, (3.5, 1.0)) - 1.1, 0, 1)
    tone = .56 * (plate - .74) + .16 * (level - .5) + .10 * fibre - .22 * across + .06 * noise(274, 1.5, 8)
    return tile(plate * 5.4 + level * 1.5 * plate + fibre * .8 - across * 2.0, tone, unit(noise(275, 2, 12)), .62)


def earth():
    """Trodden soil, moss and turf: crumbs and small stones."""
    d1, d2, which = cells(280, 260)
    crumb = np.clip(1 - d1 * 26, 0, 1)
    size = np.random.default_rng(281).random(260)[which]
    pebble = np.where(size > .72, crumb, 0)
    rough = noise(282, 4, 60) + .5 * noise(283, 40, 180)
    tone = .15 * rough + .20 * pebble + .08 * noise(284, 1.5, 9)
    return tile(rough * 1.3 + pebble * 2.2, tone, unit(noise(285, 2, 16)), .60)


def masonry():
    """Coursed rubble in lime mortar, for walls too large to build stone by stone."""
    rows = 9

    def laid(rng):
        pts = []
        for r in range(rows):
            n = int(rng.integers(4, 7))
            at = (np.arange(n) + rng.uniform(-.24, .24, n)) / n + rng.random()
            pts += [(a % 1, (r + .5 + rng.uniform(-.14, .14)) / rows) for a in at]
        return np.array(pts)
    d1, d2, which = cells(290, 0, (1.75, 1.0), laid)
    wobble = .0055 * noise(291, 5, 26)
    gap = np.clip((d2 - d1 + wobble) * 26 - .22, 0, 1) ** .55
    count = which.max() + 1
    rng = np.random.default_rng(292)
    shade = rng.normal(0, 1, count)[which]
    tilt = rng.normal(0, 1, (count, 2))[which]
    face = tilt[..., 0] * np.sin(2 * np.pi * U) + tilt[..., 1] * np.sin(2 * np.pi * V)
    rough = noise(293, 6, 46) + .5 * noise(294, 36, 170)
    pits = np.clip(noise(295, 20, 70) - 1.35, 0, 1.4)
    tone = np.where(gap > .35, .15 * shade + .07 * rough - .22 * pits, .03 + .06 * rough) - .36 * np.exp(-((gap - .28) / .17) ** 2)
    return tile(gap * 5.2 + face * 1.1 * gap + rough * .75 - pits, tone, unit(noise(296, 2, 14)), .60)


def paint(name):
    return globals()[name]()[::-1]          # row 0 of each tile = bottom


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(8) as pool:
        sheet = np.concatenate(list(pool.map(paint, LAYERS)))
    sheet[..., 2:] = np.clip(np.rint(sheet[..., 2:] / 4) * 4, 0, 255)       # finer steps never show and do not compress
    sheet[..., :2] = np.clip(np.rint(sheet[..., :2] / 2) * 2, 0, 255)
    Image.fromarray(sheet, "RGBA").save(OUT, optimize=True)
    print("wrote", OUT, sheet.shape, OUT.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
