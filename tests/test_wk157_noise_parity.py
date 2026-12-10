"""WK157 WD D-3: the pure-Python ``pnoise2`` port is bit-exact with noise 1.2.2.

``game/sim/perlin_compat.py`` replaces the native ``noise`` C extension when its
DLL cannot load (Windows App Control blocks ``_perlin`` on Jaimie's machine,
which used to leave the whole world FLAT: ``heightmap = None``).

Verification ladder pinned here (evidence: .cursor/plans/evidence/wk157_noise/):

(a) Unit vectors -- 40 inputs (negatives, near-integers, float32 input rounding,
    repeat wrapping, octave/persistence/lacunarity variants, non-zero bases and
    the exact production call shapes) pinned as float hex. The pins come from an
    INDEPENDENT transliteration of ``_perlin.c`` written with numpy float32
    scalars (``_ref_pnoise2`` below; raw C indexing, IndexError where C would
    read out of bounds); both the port and the reference must reproduce them,
    and a seeded random sweep must agree bit-for-bit.
(a') C-native oracle -- wk155 recorded the real native ``_perlin`` output on
    this very machine (cp313 win_amd64 .pyd, before App Control blocked it):
    full 12x64 grids, octaves=2, at base 0 (4 areas) and at bases 48/166/171/
    197/260 (every C read in bounds). Their sha256 digests are embedded as
    literals; the port must reproduce every bit of all 6,912 values.
(b) Worldgen level -- with the port forced, generate_heightmap produces a
    non-None (2*th+1) x (2*tw+1) grid with relief, identical across fresh
    processes for one SIM_SEED, different across seeds.
(5) Fallback chain -- blocking ``noise`` makes worldgen/underground use the
    port (never None), with outputs identical to the unblocked path.

Dual-path behaviour: on machines where the native C lib imports,
``test_native_and_port_agree_bit_for_bit`` compares native vs port directly
and the blocked-vs-unblocked subprocess tests become true native-vs-port
comparisons. Here (native blocked) that one test SKIPS with the reason shown
under ``-rs`` and every other test runs against the port alone.

The full-size surface oracle is tests/test_wk86_worldgen_extract.py's heightmap
pin (minted with working native noise), which un-skips once the port is active.
"""
from __future__ import annotations

from array import array
import hashlib
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys

import numpy as np
import pytest

import game.sim.perlin_compat as perlin_compat
from game.sim.perlin_compat import PERM, GRAD3_XY, pnoise2

try:  # The native C extension: plain ImportError when its DLL is blocked.
    import noise as _native_noise
except ImportError:
    _native_noise = None

_ROOT = Path(__file__).resolve().parents[1]
_CHILD_ENV = {
    "DETERMINISTIC_SIM": "1",
    "PYTHON_DOTENV_DISABLED": "1",
    "SDL_VIDEODRIVER": "dummy",
    "SDL_AUDIODRIVER": "dummy",
    "PYTHONDONTWRITEBYTECODE": "1",
}

_F32 = array("f", [0.0])


def _f32(v: float) -> float:
    _F32[0] = v
    return _F32[0]


# ---------------------------------------------------------------------------
# Independent reference: literal _perlin.c transliteration on np.float32.
# ---------------------------------------------------------------------------
_F = np.float32
_REF_GRAD3 = [[_F(c) for c in row] for row in (
    (1, 1, 0), (-1, 1, 0), (1, -1, 0), (-1, -1, 0),
    (1, 0, 1), (-1, 0, 1), (1, 0, -1), (-1, 0, -1),
    (0, 1, 1), (0, -1, 1), (0, 1, -1), (0, -1, -1),
    (1, 0, -1), (-1, 0, -1), (0, -1, 1), (0, 1, 1))]


def _ref_perm(k: int) -> int:
    if not 0 <= k < 512:
        raise IndexError(f"C would read PERM[{k}] out of bounds")
    return PERM[k]


def _ref_noise2(x, y, rx, ry, base):
    i = int(np.floor(np.fmod(x, rx)))
    j = int(np.floor(np.fmod(y, ry)))
    ii = int(np.fmod(_F(i + 1), rx))
    jj = int(np.fmod(_F(j + 1), ry))
    i, j = (i & 255) + base, (j & 255) + base
    ii, jj = (ii & 255) + base, (jj & 255) + base
    x = x - np.floor(x)
    y = y - np.floor(y)
    fx = x * x * x * (x * (x * _F(6) - _F(15)) + _F(10))
    fy = y * y * y * (y * (y * _F(6) - _F(15)) + _F(10))
    A, B = _ref_perm(i), _ref_perm(ii)
    AA, AB = _ref_perm(A + j), _ref_perm(A + jj)
    BA, BB = _ref_perm(B + j), _ref_perm(B + jj)

    def grad2(h, gx, gy):
        g = _REF_GRAD3[h & 15]
        return gx * g[0] + gy * g[1]

    def lerp(t, a, b):
        return a + t * (b - a)

    one = _F(1)
    return lerp(fy, lerp(fx, grad2(_ref_perm(AA), x, y), grad2(_ref_perm(BA), x - one, y)),
                lerp(fx, grad2(_ref_perm(AB), x, y - one), grad2(_ref_perm(BB), x - one, y - one)))


def _ref_pnoise2(x, y, octaves=1, persistence=0.5, lacunarity=2.0,
                 repeatx=1024.0, repeaty=1024.0, base=0) -> float:
    # Raise on overflow/invalid (outside the defined domain); float32 underflow to
    # subnormals is ordinary IEEE behaviour (no FTZ in C or here), so allow it.
    with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
        x, y = _F(x), _F(y)
        p, lac, rx, ry = _F(persistence), _F(lacunarity), _F(repeatx), _F(repeaty)
        if octaves == 1:
            return float(_ref_noise2(x, y, rx, ry, base))
        freq, amp, mx, total = _F(1), _F(1), _F(0), _F(0)
        for _ in range(octaves):
            total = total + _ref_noise2(x * freq, y * freq, rx * freq, ry * freq, base) * amp
            mx = mx + amp
            freq = freq * lac
            amp = amp * p
        return float(total / mx)


def _c_reads_in_bounds(x, y, octaves=1, persistence=0.5, lacunarity=2.0,
                       repeatx=1024.0, repeaty=1024.0, base=0) -> bool:
    """True iff native noise2 reads only PERM[0..511] for every octave."""
    del persistence  # amplitude only; cannot affect indexing
    x, y, lac = _f32(x), _f32(y), _f32(lacunarity)
    rx, ry = _f32(repeatx), _f32(repeaty)
    freq = 1.0
    for _ in range(octaves):
        coords = []
        for v, rep in ((_f32(x * freq), _f32(rx * freq)), (_f32(y * freq), _f32(ry * freq))):
            if not (math.isfinite(v) and math.isfinite(rep) and rep != 0.0):
                return False
            c = math.floor(math.fmod(v, rep))
            cc = int(math.fmod(_f32(float(c + 1)), rep))
            coords.append(((c & 255) + base, (cc & 255) + base))
        (i, ii), (j, jj) = coords
        if min(i, ii, j, jj) < 0 or max(i, ii) > 511:
            return False
        if max(PERM[i], PERM[ii]) + max(j, jj) > 511:
            return False
        freq = _f32(freq * lac)
    return True


# ---------------------------------------------------------------------------
# Release-source tables.
# ---------------------------------------------------------------------------

def test_perm_and_grad_tables_match_release_header():
    assert len(PERM) == 512
    assert PERM[:256] == PERM[256:]
    assert sorted(PERM[:256]) == list(range(256))
    # sha256 of the 512 bytes parsed straight from noise-1.2.2 _noise.h.
    assert hashlib.sha256(bytes(PERM)).hexdigest() == (
        "e73e7a0c5373709f5377ed0fe29345dcec4ac34177bfef2b02062f302c22503b")
    # grad2 indexes the 3-D GRAD3 table: rows 12..15 are NOT the textbook 2-D set.
    assert GRAD3_XY[12:] == ((1.0, 0.0), (-1.0, 0.0), (0.0, -1.0), (0.0, 1.0))
    assert [tuple(float(c) for c in row[:2]) for row in _REF_GRAD3] == list(GRAD3_XY)


# ---------------------------------------------------------------------------
# (a) Unit vectors.
# ---------------------------------------------------------------------------
_PINS = [
    # default single octave, assorted incl. negatives
    ((0.0, 0.0), {}, '0x0.0p+0'),
    ((0.5, 0.5), {}, '-0x1.0000000000000p-3'),
    ((0.25, 0.75), {}, '0x1.f8f9000000000p-4'),
    ((1.3, 2.7), {}, '0x1.3e89f40000000p-3'),
    ((-0.5, 0.25), {}, '-0x1.9a80000000000p-2'),
    ((3.7, -2.2), {}, '0x1.f8068c0000000p-3'),
    ((-3.7, -2.2), {}, '-0x1.8f33080000000p-2'),
    ((-123.456, 78.9), {}, '0x1.c0bb680000000p-3'),
    ((200.125, -255.875), {}, '-0x1.ef3b900000000p-3'),
    ((5000.3, -7000.6), {}, '-0x1.4a35240000000p-2'),
    ((-0.0, -0.0), {}, '0x0.0p+0'),
    ((7, -3), {}, '0x0.0p+0'),  # ints accepted as C floats
    # float32 quirks
    ((-1e-09, 0.3), {}, '0x0.0p+0'),  # x - floorf(x) rounds UP to exactly 1.0f
    ((0.3, -1e-09), {}, '0x1.1869800000000p-3'),
    ((16777217.0, 0.5), {}, '0x0.0p+0'),  # input rounds to 2**24 in float32
    ((0.1, 0.2), {}, '0x1.74e9e20000000p-4'),
    ((1e-07, 1e-07), {}, '0x1.ad7f2a0000000p-24'),
    # repeat wrapping (fmodf, then (int)fmodf(i + 1, repeat))
    ((1023.75, 1024.25), {}, '-0x1.057c800000000p-2'),
    ((-1023.75, -1024.25), {}, '0x1.99f2000000000p-4'),
    ((3.5, 7.5), {'repeatx': 4.0, 'repeaty': 8.0}, '0x1.0000000000000p-2'),
    ((-0.5, -0.5), {'repeatx': 4.0, 'repeaty': 8.0}, '0x0.0p+0'),
    ((11.25, 6.75), {'repeatx': 4.0, 'repeaty': 8.0}, '-0x1.7d66000000000p-5'),
    ((2.9, -5.1), {'repeatx': 3.3, 'repeaty': 7.5}, '-0x1.b5a6200000000p-4'),
    ((300.7, 40.2), {'repeatx': 256.0}, '0x1.7a2a440000000p-3'),
    # octave loop
    ((0.37, 0.61), {'octaves': 2}, '0x1.042a660000000p-5'),
    ((-4.2, 9.9), {'octaves': 3}, '-0x1.11d7e60000000p-3'),
    ((12.34, -56.78), {'octaves': 4, 'persistence': 0.7, 'lacunarity': 1.7}, '-0x1.2fec060000000p-2'),
    ((1.5, 2.5), {'octaves': 6, 'persistence': 0.25, 'lacunarity': 2.5}, '0x1.12b2c60000000p-3'),
    ((0.9, -0.9), {'octaves': 3, 'persistence': -0.3}, '-0x1.2cc0c80000000p-3'),
    ((5.5, 6.5), {'octaves': 3, 'repeatx': 4.0, 'repeaty': 4.0}, '0x1.24924a0000000p-4'),
    # base offsets (C reads stay in bounds at these coordinates)
    ((0.6, 0.4), {'base': 1}, '0x1.5c3de80000000p-1'),
    ((2.2, 3.3), {'base': 2}, '0x1.8354820000000p-3'),
    ((4.4, 1.1), {'base': 3}, '0x1.0f5cd80000000p-1'),
    ((7.1, 8.2), {'base': 100}, '0x1.7b40f40000000p-5'),
    ((9.75, 0.125), {'base': 200, 'octaves': 2}, '-0x1.1730fa0000000p-2'),
    # production call shapes: worldgen hill/mountain/detail @ SIM_SEED=1, underground floor
    ((124.5 * 0.04, 77.0 * 0.04), {'base': 1}, '0x1.ea9ea00000000p-5'),
    ((124.5 * 0.10, 77.0 * 0.10), {'base': 2}, '0x1.5c9c000000000p-10'),
    ((124.5 * 0.25, 77.0 * 0.25), {'base': 3}, '0x1.6589cc0000000p-4'),
    ((5 * 0.3 + 53.1875, 17 * 0.3 + 10.4609375), {'octaves': 2, 'base': 0}, '-0x1.63f0ae0000000p-4'),
    ((11 * 0.3 + 248.38671875, 56 * 0.3 + 229.03125), {'octaves': 2, 'base': 0}, '0x1.67b3500000000p-3'),
]


def _pin_id(pin):
    (x, y), kwargs, _ = pin
    return f"{x!r},{y!r}," + ",".join(f"{k}={v}" for k, v in kwargs.items())


@pytest.mark.parametrize("pin", _PINS, ids=_pin_id)
def test_unit_vector_pins_port_and_independent_reference(pin):
    (x, y), kwargs, expected = pin
    assert _c_reads_in_bounds(x, y, **kwargs)
    got = pnoise2(x, y, **kwargs)
    assert type(got) is float
    assert got.hex() == expected, f"port drifted at {pin}"
    assert _ref_pnoise2(x, y, **kwargs).hex() == expected, f"reference disagrees at {pin}"
    assert _f32(got) == got  # a float32 value, widened like PyFloat_FromDouble((double)f)


def test_random_sweep_matches_independent_reference():
    rng = random.Random(157)  # local, test-only stream
    compared = 0
    for k in range(3000):
        mode = k % 5
        if mode == 0:
            x, y = rng.uniform(-50, 50), rng.uniform(-50, 50)
        elif mode == 1:
            x = rng.uniform(-1, 1) * 10 ** rng.uniform(-9, 3)
            y = rng.uniform(-1, 1) * 10 ** rng.uniform(-9, 3)
        elif mode == 2:
            x = rng.randint(-300, 300) + rng.choice([0, 1e-7, -1e-7, 1e-9, -1e-9, 0.5])
            y = rng.randint(-300, 300) * 0.25
        elif mode == 3:
            x, y = rng.uniform(-3000, 3000), rng.uniform(-1e6, 1e6)
        else:
            x, y = rng.uniform(0, 70), rng.uniform(0, 70)
        kwargs = {"base": rng.choice([0, 0, 1, 2, 3, 40, 120])}
        if rng.random() < 0.5:
            kwargs["octaves"] = rng.randint(1, 5)
        if rng.random() < 0.3:
            kwargs["persistence"] = rng.choice([0.5, 0.7, -0.3, 1.3])
        if rng.random() < 0.3:
            kwargs["lacunarity"] = rng.choice([2.0, 1.7, 2.5])
        if rng.random() < 0.3:
            kwargs["repeatx"] = rng.choice([4.0, 7.5, 3.3, 256.0, 1e6])
        if rng.random() < 0.3:
            kwargs["repeaty"] = rng.choice([4.0, 7.5, 3.3, 256.0, 1e6])
        try:
            expected = _ref_pnoise2(x, y, **kwargs)
        except (IndexError, FloatingPointError):
            continue  # C out-of-bounds read / numpy overflow: outside the defined domain
        got = pnoise2(x, y, **kwargs)
        assert got.hex() == expected.hex(), (x, y, kwargs, got.hex(), expected.hex())
        compared += 1
    assert compared > 2500


def test_fraction_rounds_up_to_one_like_c():
    """C ``x -= floorf(x)`` in float32: -1e-9 -> 1.0f (a double port gives 0.999999999)."""
    scratch = array("f", [0.0])
    i, ii, frac, frac_m1, fade = perlin_compat._axis(_f32(-1e-09), 1024.0, 0, scratch)
    # i = (int)floorf(fmodf(-1e-9, 1024)) = -1 -> & 255 = 255; ii = (int)fmodf(0, 1024) = 0
    assert (i, ii) == (255, 0)
    assert frac == 1.0 and frac_m1 == 0.0 and fade == 1.0
    # integral and -0.0 inputs give +0.0 fractions (C: x - x == +0.0)
    for v in (0.0, -0.0, -3.0, 2.0):
        frac = perlin_compat._axis(v, 1024.0, 0, scratch)[2]
        assert frac.hex() == "0x0.0p+0"


def test_argument_parsing_matches_py_noise2():
    with pytest.raises(ValueError, match="Expected octaves value > 0"):
        pnoise2(0.5, 0.5, octaves=0)
    with pytest.raises(TypeError):
        pnoise2(0.5, 0.5, octaves=2.0)  # "i" format rejects floats
    with pytest.raises(TypeError):
        pnoise2("0.5", 0.5)  # "f" format rejects str
    with pytest.raises(OverflowError):
        pnoise2(0.5, 0.5, base=2 ** 31)
    with pytest.raises(TypeError):
        pnoise2(0.5, 0.5, bogus=1)
    # positional order == C kwlist order: x, y, octaves, persistence, lacunarity, repeatx, repeaty, base
    assert pnoise2(12.34, -56.78, 4, 0.7, 1.7, 1024.0, 1024.0, 0).hex() == '-0x1.2fec060000000p-2'
    assert pnoise2(True, 0.25).hex() == pnoise2(1.0, 0.25).hex()


def test_out_of_bounds_base_is_deterministic_period_256_extension():
    """C reads past PERM (UB, measured nondeterministic in wk155); the port is periodic."""
    assert not _c_reads_in_bounds(3.0, 300.5, base=830)
    a = pnoise2(3.25, 300.5, octaves=2, base=830)
    assert a == pnoise2(3.25, 300.5, octaves=2, base=830)
    assert a.hex() == pnoise2(3.25, 300.5, octaves=2, base=830 - 256 * 3).hex()
    # Non-finite input follows x86-64 C (fmodf(inf) = NaN, inf - floorf(inf) = NaN), no raise.
    assert math.isnan(pnoise2(0.5, float("inf")))


# ---------------------------------------------------------------------------
# (a') C-native oracle: wk155 recorded the real _perlin output on this machine.
# ---------------------------------------------------------------------------
# area_id -> sha256(json.dumps(12x64 grid of float.hex)) for
#   -10.0 + (pnoise2(x*.3 + ox, z*.3 + oz, octaves=2, base=0) + 1.0) * .5 * 1.5
# with (ox, oz) from sha256(area_id) exactly as game/underground.py derives them.
_NATIVE_BASE0_GRIDS = {
    "underground_169_90": "06559d9ffb997241c0f5735706654472bf4f8de1319708a924796ff6d202c3f1",
    "underground_0_0": "c2853e7c9799fb6f15000667fe7f099051437f7859b06b547077b8f181c2616e",
    "underground_255_255": "c9f9b984c2431bf47c073aa682c2981d6dfd9b95a910c779cd2df9116c5374bc",
    "underground_64_128": "961b65b451f256a24b0ce8c99ffe56ab926d6b5bc4ca066ad1057f247dc14e18",
}
# base -> same digest for pnoise2(x*.3, z*.3, octaves=2, base=base): wk155's
# "original" grids whose every C PERM read was in bounds (others were UB).
_NATIVE_BASED_GRIDS = {
    48: "5d63aa14308eb002954c7e01eecf374f62fb0fe38c0eaa0a4dcf6105ab9f3113",
    166: "611f4e7619d1fc0462803b6566cb2bafa96664834c6527f39ab890680687d097",
    171: "494760efeaeacc42cf5e0eb9f76595422cd9a6ecbdcbe02bce77677ad48c48e1",
    197: "5cde028c39055427a94274456e92b720f5e7013e9d89a8520291ebe7ad2282b3",
    260: "a100d752402f2708ce565ffc5f7bc313694047bd91be91514830e6aa0455c9bf",
}


def _grid_digest(fn) -> str:
    grid = [[(-10.0 + (fn(x * .3, z * .3) + 1.0) * .5 * 1.5).hex() for x in range(12)]
            for z in range(64)]
    return hashlib.sha256(json.dumps(grid).encode()).hexdigest()


@pytest.mark.parametrize("area_id", sorted(_NATIVE_BASE0_GRIDS))
def test_port_reproduces_native_base0_grids(area_id):
    seed = hashlib.sha256(area_id.encode("utf-8")).digest()
    ox = int.from_bytes(seed[:2], "big") / 256.0
    oz = int.from_bytes(seed[2:4], "big") / 256.0
    digest = _grid_digest(lambda x, z: pnoise2(x + ox, z + oz, octaves=2, base=0))
    assert digest == _NATIVE_BASE0_GRIDS[area_id]


@pytest.mark.parametrize("base", sorted(_NATIVE_BASED_GRIDS))
def test_port_reproduces_native_nonzero_base_grids(base):
    assert all(_c_reads_in_bounds(x * .3, z * .3, octaves=2, base=base)
               for z in range(64) for x in range(12))
    digest = _grid_digest(lambda x, z: pnoise2(x, z, octaves=2, base=base))
    assert digest == _NATIVE_BASED_GRIDS[base]


# ---------------------------------------------------------------------------
# (b) + (5) Worldgen / underground fallback chain.
# ---------------------------------------------------------------------------
_WORLDGEN_CHILD = r'''
import hashlib, json, sys
if sys.argv[1] == "block":
    sys.modules["noise"] = None  # simulate the blocked / absent native DLL
from types import SimpleNamespace
import config
import game.sim.perlin_compat as pc
import game.worldgen as wg
from game.world import TileType
tw, th = 48, 36
tiles = [[TileType.GRASS] * tw for _ in range(th)]
for y in range(4, 9):
    for x in range(30, 38):
        tiles[y][x] = TileType.WATER
w = SimpleNamespace(width=tw, height=th, tiles=tiles, heightmap=None,
                    heightmap_grid_w=0, heightmap_grid_h=0)
wg.generate_heightmap(w)
hm = w.heightmap
out = {"is_port": wg._pnoise2 is pc.pnoise2, "sim_seed": int(config.SIM_SEED),
       "present": hm is not None, "rows": len(hm or []), "cols": len((hm or [[]])[0]),
       "grid": [w.heightmap_grid_w, w.heightmap_grid_h]}
if hm is not None:
    out["sha"] = hashlib.sha256(",".join(v.hex() for r in hm for v in r).encode()).hexdigest()
    out["relief"] = max(map(max, hm)) - min(map(min, hm))
print("WK157=" + json.dumps(out))
'''


def _worldgen_child(mode: str, sim_seed: str, hash_seed: str) -> dict:
    env = os.environ.copy()
    env.update(_CHILD_ENV, SIM_SEED=sim_seed, PYTHONHASHSEED=hash_seed)
    child = subprocess.run([sys.executable, "-c", _WORLDGEN_CHILD, mode], cwd=_ROOT, env=env,
                           capture_output=True, text=True, timeout=120)
    assert child.returncode == 0, child.stderr
    lines = [ln[len("WK157="):] for ln in child.stdout.splitlines() if ln.startswith("WK157=")]
    assert len(lines) == 1, child.stdout
    return json.loads(lines[0])


def test_worldgen_heightmap_restored_deterministic_and_seeded():
    tw, th = 48, 36
    a = _worldgen_child("block", "1", "0")
    b = _worldgen_child("block", "1", "1")
    c = _worldgen_child("block", "2", "0")
    for run in (a, b, c):
        assert run["is_port"] is True
        assert run["present"] is True, "heightmap must never be None (flat world)"
        assert (run["rows"], run["cols"]) == (2 * th + 1, 2 * tw + 1)
        assert run["grid"] == [2 * tw + 1, 2 * th + 1]
        assert run["relief"] > 0.5, "terrain relief expected, got a flat field"
    assert a["sim_seed"] == b["sim_seed"] == 1 and c["sim_seed"] == 2
    assert a["sha"] == b["sha"], "same SIM_SEED must give byte-identical heightmaps"
    assert a["sha"] != c["sha"], "different SIM_SEED must give a different heightmap"


def test_worldgen_native_and_blocked_paths_identical():
    """Natural chain vs native blocked. With the C lib installed this is native-vs-port;
    on this machine both resolve to the port (still proves the chain never yields None)."""
    natural = _worldgen_child("natural", "1", "0")
    blocked = _worldgen_child("block", "1", "0")
    assert natural["is_port"] is (_native_noise is None)
    assert blocked["is_port"] is True
    assert natural["present"] and blocked["present"]
    assert natural["sha"] == blocked["sha"]


def test_in_process_chain_resolution():
    import game.worldgen as worldgen

    if _native_noise is None:
        assert worldgen._pnoise2 is perlin_compat.pnoise2
    else:
        assert worldgen._pnoise2 is _native_noise.pnoise2


def test_underground_engages_port_when_native_blocked(monkeypatch):
    from game.entities.poi import PointOfInterest, POI_DEFINITIONS
    from game.underground import generate_underground_area

    calls = []
    real = perlin_compat.pnoise2

    def spy(*args, **kwargs):
        calls.append(kwargs)
        return real(*args, **kwargs)

    poi = PointOfInterest(169, 90, POI_DEFINITIONS["poi_cave_entrance"])
    reference = generate_underground_area(poi, random.Random(147))
    monkeypatch.setitem(sys.modules, "noise", None)
    monkeypatch.setattr(perlin_compat, "pnoise2", spy)
    area = generate_underground_area(poi, random.Random(147))
    assert len(calls) == area.total_width * area.total_height
    assert all(kw == {"octaves": 2, "base": 0} for kw in calls)
    floor = [[h.hex() for h in row] for row in area.floor_heightmap]
    assert floor == [[h.hex() for h in row] for row in reference.floor_heightmap]
    assert len({h for row in floor for h in row}) > 1, "floor must not be flat"


# ---------------------------------------------------------------------------
# Dual path: native C vs port, bit-for-bit (runs only where the C lib loads).
# ---------------------------------------------------------------------------

def _dual_path_inputs():
    rng = random.Random(1570)
    cases = [((x, y), kw) for (x, y), kw, _ in _PINS]
    for _ in range(2000):
        kw = {"base": rng.choice([0, 1, 2, 3, 4, 5])}
        if rng.random() < 0.4:
            kw["octaves"] = rng.randint(2, 4)
        cases.append(((rng.uniform(-80, 80), rng.uniform(-80, 80)), kw))
    for gz in range(0, 501, 25):  # worldgen call shapes, SIM_SEED 1..3
        for gx in range(0, 501, 25):
            for seed in (1, 2, 3):
                for off, freq in ((0, 0.04), (1, 0.10), (2, 0.25)):
                    cases.append(((gx / 2.0 * freq, gz / 2.0 * freq), {"base": seed + off}))
    return [c for c in cases if _c_reads_in_bounds(*c[0], **c[1])]


@pytest.mark.skipif(
    _native_noise is None,
    reason="native 'noise' C extension not importable here (e.g. Windows App Control "
           "blocks the _perlin DLL); port-only checks in this module still ran. On a "
           "machine with the C lib this compares native vs port bit-for-bit.",
)
def test_native_and_port_agree_bit_for_bit():
    mismatches = []
    for (x, y), kw in _dual_path_inputs():
        native = _native_noise.pnoise2(x, y, **kw)
        port = pnoise2(x, y, **kw)
        if native.hex() != port.hex():
            mismatches.append(((x, y), kw, native.hex(), port.hex()))
    assert not mismatches, mismatches[:10]
