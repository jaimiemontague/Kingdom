"""Bit-exact pure-Python port of ``noise`` 1.2.2's ``pnoise2`` (WD D-3).

Why this exists
---------------
``game/worldgen.py`` (surface heightmap) and ``game/underground.py`` (cave
floor) call ``noise.pnoise2``, a C extension. On machines where the compiled
``_perlin`` DLL cannot load (e.g. Windows App Control blocks it), the old import
guard fell back to ``heightmap = None`` -- a completely flat world. This module
is the stdlib-only fallback in the chain ``native noise -> this port`` so the
world is never flat for lack of a DLL.

What "bit-exact" means here
---------------------------
Ported line-by-line from the published release source (PyPI ``noise-1.2.2.zip``,
``_perlin.c`` ``noise2``/``py_noise2`` + ``_noise.h`` ``PERM``/``GRAD3``; release
sha256 below, retained under
``.cursor/plans/evidence/wk155_engine_preparation/noise_determinism/``).
The C code computes in **32-bit float**, not double, so every C float operation
is reproduced as "compute in double, round to float32":

* For a single ``+ - * /`` on two float32 operands, the double result rounded
  to float32 equals the correctly-rounded float32 result (53 >= 2*24 + 2, the
  classic innocuous-double-rounding bound), so this is exact, not "close".
* The float32 rounding is done by assigning into ``array('f')``: CPython's
  ``array`` 'f' setitem uses ``PyArg_Parse(v, "f")`` -> ``(float)dval`` -- the
  *same* converter + C cast that ``py_noise2``'s own ``PyArg_ParseTuple`` uses
  for its float arguments. Read-back is ``PyFloat_FromDouble((double)f)``,
  exactly what ``py_noise2`` returns.

C quirks honored (all deliberately reproduced):

1. Arguments ``x, y, persistence, lacunarity, repeatx, repeaty`` are rounded to
   float32 on entry ("f" format); ``octaves``/``base`` are C ``int`` ("i"
   format: ``__index__`` only, int32 range, else TypeError/OverflowError).
2. ``i = (int)floorf(fmodf(x, repeatx))`` -- fmod keeps the dividend's sign, so
   negative coordinates give negative ``i``; ``i & 255`` then wraps like C's
   two's-complement ``&`` (Python ``&`` on negative ints is identical).
3. ``ii = (int)fmodf(i + 1, repeatx)`` -- the C int ``i + 1`` is converted to
   float32 *before* the fmod (matters for |i| >= 2**24 with a huge repeat) and
   truncated toward zero, not floored.
4. ``x -= floorf(x)`` is a float32 subtraction: for small negative ``x`` the
   fraction can round UP to exactly 1.0 (e.g. x = -1e-9 -> 1.0f). Reproduced.
   ``x - floorf(x)`` is ``+0.0`` for integral x (including -0.0), as in C.
5. Fade ``x*x*x * (x * (x * 6 - 15) + 10)`` evaluated in C order, every
   intermediate rounded to float32; ``lerp(t,a,b) = a + t*(b-a)`` likewise;
   ``x - 1`` / ``y - 1`` are float32 ops (``1 - tiny`` rounds).
6. ``grad2`` uses ``GRAD3[hash & 15][0..1]`` from the 3-D table -- rows 12..15
   are ``(1,0) (-1,0) (0,-1) (0,1)``, NOT the textbook 2-D set. Products with
   the 0/+-1 entries are formed as real IEEE products, so signed zeros match.
7. Octave loop (``octaves > 1``): float32 ``freq``/``amp``/``max``/``total``;
   per octave ``x*freq``, ``y*freq``, ``repeatx*freq``, ``repeaty*freq`` are
   float32 products; ``total += noise*amp``; result ``total / max`` in float32.
   ``octaves <= 0`` raises ``ValueError("Expected octaves value > 0")``.
8. Non-finite / degenerate inputs follow x86-64 C: ``fmodf(inf, r)`` and
   ``fmodf(x, 0)`` give NaN; ``(int)NaN`` / out-of-int32-range give INT_MIN
   (``cvttss2si`` "integer indefinite"); float division by zero gives +-inf/NaN.
   (Strictly these are UB in ISO C; the x86-64 behavior is what shipped wheels do.
   NaN payload bits are not pinned.)

The one intentional divergence -- out-of-bounds ``PERM`` reads
----------------------------------------------------------------
C indexes ``PERM[(i & 255) + base]`` and then ``PERM[A + (j & 255) + base]``
against a 512-entry table with **no bounds check**. Every index is in bounds
iff ``0 <= base`` and ``255 + (j & 255) + base <= 511`` for the coordinates
reached; universally safe only for ``base in {0, 1}``. Out of bounds, the C
extension reads whatever bytes follow the table (wk155 measured this as
run-to-run nondeterminism for base=830). This port uses the table's natural
period-256 extension (``PERM[k] == P[k mod 256]``), which is *identical* for
every in-bounds index and deterministic outside it. Current callers are in
bounds: worldgen uses base = SIM_SEED..SIM_SEED+2 with coords in [0, 62.5] on a
250x250 map (worst case 255 + 63 + SIM_SEED + 2 <= 511, i.e. in bounds for
0 <= SIM_SEED <= 191; the shipped default is 1); underground uses base=0.

Performance
-----------
Per-axis work (fmod/floor/fraction/fade, ~2/3 of the float32 ops) depends only
on (coordinate, repeat, base), and grid callers reuse each coordinate across a
whole row/column, so it is memoized in small bounded dicts. Memoization cannot
change results (pure function of its key). No wall-clock, no RNG: safe on the
sim side of the determinism boundary.
"""
from __future__ import annotations

from array import array as _array
import math as _math
from operator import index as _index

__all__ = ["pnoise2", "PERM", "GRAD3_XY", "SOURCE_SHA256"]

# Provenance of the ported release source (matches
# evidence/wk155_engine_preparation/noise_determinism/package_source_identity.json).
SOURCE_SHA256 = {
    "noise-1.2.2.zip": "36036cdaca131ddd2ab4397fba649af7f074ec08031e1e0a51031d0ae23b509a",
    "_perlin.c": "a0a615a0a8dc9e50128ccb02decd9f162dda6c3b9d1e421f978d165381dc0357",
    "_noise.h": "8af06c35e8f7a8e453d17069e2cadcaefc20875a127bcd1c1d403b39f55cc190",
}

# ``_noise.h`` PERM: Ken Perlin's reference permutation, stored twice (512
# entries). Values copied programmatically from the release header;
# sha256(bytes(PERM)) == e73e7a0c5373709f5377ed0fe29345dcec4ac34177bfef2b02062f302c22503b.
_P256 = (
    151, 160, 137,  91,  90,  15, 131,  13, 201,  95,  96,  53, 194, 233,   7, 225,
    140,  36, 103,  30,  69, 142,   8,  99,  37, 240,  21,  10,  23, 190,   6, 148,
    247, 120, 234,  75,   0,  26, 197,  62,  94, 252, 219, 203, 117,  35,  11,  32,
     57, 177,  33,  88, 237, 149,  56,  87, 174,  20, 125, 136, 171, 168,  68, 175,
     74, 165,  71, 134, 139,  48,  27, 166,  77, 146, 158, 231,  83, 111, 229, 122,
     60, 211, 133, 230, 220, 105,  92,  41,  55,  46, 245,  40, 244, 102, 143,  54,
     65,  25,  63, 161,   1, 216,  80,  73, 209,  76, 132, 187, 208,  89,  18, 169,
    200, 196, 135, 130, 116, 188, 159,  86, 164, 100, 109, 198, 173, 186,   3,  64,
     52, 217, 226, 250, 124, 123,   5, 202,  38, 147, 118, 126, 255,  82,  85, 212,
    207, 206,  59, 227,  47,  16,  58,  17, 182, 189,  28,  42, 223, 183, 170, 213,
    119, 248, 152,   2,  44, 154, 163,  70, 221, 153, 101, 155, 167,  43, 172,   9,
    129,  22,  39, 253,  19,  98, 108, 110,  79, 113, 224, 232, 178, 185, 112, 104,
    218, 246,  97, 228, 251,  34, 242, 193, 238, 210, 144,  12, 191, 179, 162, 241,
     81,  51, 145, 235, 249,  14, 239, 107,  49, 192, 214,  31, 181, 199, 106, 157,
    184,  84, 204, 176, 115, 121,  50,  45, 127,   4, 150, 254, 138, 236, 205,  93,
    222, 114,  67,  29,  24,  72, 243, 141, 128, 195,  78,  66, 215,  61, 156, 180,
)
PERM = _P256 + _P256

# ``_noise.h`` GRAD3 columns [0] and [1] (``grad2`` ignores column [2]).
GRAD3_XY = (
    (1.0, 1.0), (-1.0, 1.0), (1.0, -1.0), (-1.0, -1.0),
    (1.0, 0.0), (-1.0, 0.0), (1.0, 0.0), (-1.0, 0.0),
    (0.0, 1.0), (0.0, -1.0), (0.0, 1.0), (0.0, -1.0),
    (1.0, 0.0), (-1.0, 0.0), (0.0, -1.0), (0.0, 1.0),
)

# _HASH_GRAD[n] = (gx, gy, may_round) for grad2(PERM[n], ...), n in 0..255.
# With one zero coefficient the float32 sum is exactly +-x / +-y / +-0 (no
# rounding possible); only the (+-1, +-1) rows can need float32 rounding.
_HASH_GRAD = tuple(
    (gx, gy, gx != 0.0 and gy != 0.0)
    for gx, gy in (GRAD3_XY[PERM[n] & 15] for n in range(256))
)

_INT_MIN = -2147483648
_INT_MAX = 2147483647
_NAN = float("nan")
_INF = float("inf")
_SCRATCH_BYTES = b"\x00\x00\x00\x00"

# Bounded per-(repeat, base) axis memo. Values are pure functions of the key.
_AXIS_CACHES: dict = {}
_AXIS_CACHE_LIMIT = 1 << 16       # entries per (repeat, base)
_AXIS_CACHE_KEYS_LIMIT = 64       # distinct (repeat, base) pairs


def _c_int_arg(value) -> int:
    """PyArg "i": __index__ only (floats -> TypeError), C int range."""
    n = _index(value)
    if n > _INT_MAX:
        raise OverflowError("signed integer is greater than maximum")
    if n < _INT_MIN:
        raise OverflowError("signed integer is less than minimum")
    return n


def _c_int(v: float) -> int:
    """C ``(int)float`` on x86-64: truncate toward zero; NaN/out-of-range -> INT_MIN."""
    if -2147483648.0 <= v < 2147483648.0:
        return int(v)
    return _INT_MIN


def _c_fmodf(a: float, b: float) -> float:
    """C ``fmodf``: exact (so float32 == double result); NaN on the domain errors."""
    try:
        return _math.fmod(a, b)
    except ValueError:  # fmod(+-inf, b) or fmod(a, 0): C returns NaN
        return _NAN


def _c_floorf(v: float) -> float:
    """C ``floorf``; +-inf/NaN pass through (math.floor would raise)."""
    if v - v == 0.0:  # finite
        return float(_math.floor(v))
    return v


def _c_fdiv(a: float, b: float) -> float:
    """IEEE float division incl. division by zero (Python would raise)."""
    if b != 0.0:
        return a / b
    if a != a or a == 0.0:
        return _NAN
    return _math.copysign(_INF, a) * _math.copysign(1.0, b)


def _axis_cache(rep: float, base: int) -> dict:
    key = (rep, base)
    cache = _AXIS_CACHES.get(key)
    if cache is None:
        if len(_AXIS_CACHES) >= _AXIS_CACHE_KEYS_LIMIT:
            _AXIS_CACHES.clear()
        cache = _AXIS_CACHES[key] = {}
    return cache


def _axis(v: float, rep: float, base: int, a) -> tuple:
    """Everything noise2 derives from ONE coordinate (v, rep: float32 values).

    Returns (i, ii, frac, frac_minus_1, fade) where i/ii are the PERM offsets
    ``((c & 255) + base)`` already reduced mod 256 (see module docstring: equal
    to C for every in-bounds index).
    """
    # int i = (int)floorf(fmodf(x, repeatx));
    i = _c_int(_c_floorf(_c_fmodf(v, rep)))
    # int ii = (int)fmodf(i + 1, repeatx);   (int i+1 -> float first)
    a[0] = float(i + 1)
    ii = _c_int(_c_fmodf(a[0], rep))
    # i = (i & 255) + base;  ii = (ii & 255) + base;
    i = ((i & 255) + base) & 255
    ii = ((ii & 255) + base) & 255
    # x -= floorf(x);
    a[0] = v - _c_floorf(v)
    f = a[0]
    if f == 0.0:
        f = 0.0  # C: x - x == +0.0 under round-to-nearest (also for x == -0.0)
    # fx = x*x*x * (x * (x * 6 - 15) + 10);
    a[0] = f * f
    t = a[0]
    a[0] = t * f
    t = a[0]
    a[0] = f * 6.0
    u = a[0]
    a[0] = u - 15.0
    u = a[0]
    a[0] = f * u
    u = a[0]
    a[0] = u + 10.0
    u = a[0]
    a[0] = t * u
    fade = a[0]
    # the "x - 1" / "y - 1" grad arguments
    a[0] = f - 1.0
    fm1 = a[0]
    return (i, ii, f, fm1, fade)


def _noise2(x: float, y: float, rx: float, ry: float, base: int, a) -> float:
    """``_perlin.c`` noise2(); x, y, rx, ry are float32 values."""
    cache = _axis_cache(rx, base)
    ax = cache.get(x)
    if ax is None:
        if len(cache) >= _AXIS_CACHE_LIMIT:
            cache.clear()
        ax = cache[x] = _axis(x, rx, base, a)
    if ry != rx:
        cache = _axis_cache(ry, base)
    ay = cache.get(y)
    if ay is None:
        if len(cache) >= _AXIS_CACHE_LIMIT:
            cache.clear()
        ay = cache[y] = _axis(y, ry, base, a)

    i, ii, xf, xm1, fx = ax
    j, jj, yf, ym1, fy = ay
    P = PERM
    G = _HASH_GRAD
    A = P[i]
    B = P[ii]

    # grad2(PERM[AA], x, y)        AA = PERM[A + j]
    gx, gy, r = G[P[A + j]]
    g00 = gx * xf + gy * yf
    if r:
        a[0] = g00
        g00 = a[0]
    # grad2(PERM[BA], x - 1, y)    BA = PERM[B + j]
    gx, gy, r = G[P[B + j]]
    g10 = gx * xm1 + gy * yf
    if r:
        a[0] = g10
        g10 = a[0]
    # grad2(PERM[AB], x, y - 1)    AB = PERM[A + jj]
    gx, gy, r = G[P[A + jj]]
    g01 = gx * xf + gy * ym1
    if r:
        a[0] = g01
        g01 = a[0]
    # grad2(PERM[BB], x - 1, y - 1)  BB = PERM[B + jj]
    gx, gy, r = G[P[B + jj]]
    g11 = gx * xm1 + gy * ym1
    if r:
        a[0] = g11
        g11 = a[0]

    # lerp(fx, g00, g10) = g00 + fx * (g10 - g00)
    a[0] = g10 - g00
    t = a[0]
    a[0] = fx * t
    t = a[0]
    a[0] = g00 + t
    l0 = a[0]
    # lerp(fx, g01, g11)
    a[0] = g11 - g01
    t = a[0]
    a[0] = fx * t
    t = a[0]
    a[0] = g01 + t
    l1 = a[0]
    # lerp(fy, l0, l1)
    a[0] = l1 - l0
    t = a[0]
    a[0] = fy * t
    t = a[0]
    a[0] = l0 + t
    return a[0]


def pnoise2(x, y, octaves=1, persistence=0.5, lacunarity=2.0,
            repeatx=1024.0, repeaty=1024.0, base=0):
    """Drop-in for ``noise.pnoise2`` (``_perlin.noise2``); bit-identical in-domain.

    Same signature/keywords/defaults as the C extension. Returns a Python float
    holding a float32 value, exactly as ``PyFloat_FromDouble((double)f)``.
    """
    a = _array("f", _SCRATCH_BYTES)  # per-call scratch: no shared mutable state
    # PyArg_ParseTupleAndKeywords("ff|iffffi"), in argument order.
    a[0] = x
    x = a[0]
    a[0] = y
    y = a[0]
    octaves = _c_int_arg(octaves)
    a[0] = persistence
    persistence = a[0]
    a[0] = lacunarity
    lacunarity = a[0]
    a[0] = repeatx
    repeatx = a[0]
    a[0] = repeaty
    repeaty = a[0]
    base = _c_int_arg(base)

    if octaves == 1:
        return _noise2(x, y, repeatx, repeaty, base, a)
    if octaves > 1:
        freq = 1.0
        amp = 1.0
        mx = 0.0
        total = 0.0
        for _ in range(octaves):
            # total += noise2(x * freq, y * freq, repeatx * freq, repeaty * freq, base) * amp;
            a[0] = x * freq
            xo = a[0]
            a[0] = y * freq
            yo = a[0]
            a[0] = repeatx * freq
            rxo = a[0]
            a[0] = repeaty * freq
            ryo = a[0]
            a[0] = _noise2(xo, yo, rxo, ryo, base, a) * amp
            n = a[0]
            a[0] = total + n
            total = a[0]
            a[0] = mx + amp  # max += amp;
            mx = a[0]
            a[0] = freq * lacunarity  # freq *= lacunarity;
            freq = a[0]
            a[0] = amp * persistence  # amp *= persistence;
            amp = a[0]
        a[0] = _c_fdiv(total, mx)  # (double) (total / max)
        return a[0]
    raise ValueError("Expected octaves value > 0")
