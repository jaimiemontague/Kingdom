"""WK158 / W6 "Living Kingdom" — the single documented environment grade.

One module owns every lighting / palette / atmosphere constant the W6 render
wave introduces, plus the env knobs that gate them. Pure logic lives at the
top (unit-testable headlessly, no ursina import); the only ursina/panda3d
touch-point is :func:`apply_global_shader_inputs`, which is import-lazy.

Why this module exists (root-cause record, WK158 cyan-conifer audit)
--------------------------------------------------------------------
The "cyan conifers" are **authored, not a color-space bug**:

* The Kenney Nature Kit foliage materials are literally teal in the source
  GLB ``baseColorFactor``s — ``leafsDark`` = #2AA6AA (hue 182°),
  ``leafsGreen``/``grass`` = #29C8AB/#2BD8B8 (hue 169°). Kenney's own
  official isometric renders of the same models (``kenney_nature-kit/
  Isometric/tree_pineTallA_NE.png``) show the lit foliage at #2EB1B5 —
  the pack is teal by design.
* Our instanced nature path renders those factors near-faithfully: the
  2026-10-24 live capture's lit tree faces sample at ~#219185 (hue ~174°),
  i.e. authored factor × the shader's lambert term. No sRGB mishandling is
  in play for these flat-factor materials.
* The historical 0.65 (tree) / 0.75 (nature pack) / 1.2 (scatter
  brightness) multipliers were brightness patches stacked on top of a hue
  that was never green — they darkened the teal without fixing it, and the
  instanced tree path never applied them at all (legacy/instanced
  inconsistency).

The honest fix is therefore a **deliberate, documented hue grade**: remap the
saturated teal band (hue 150–200°, sat > 0.4) into Majesty forest greens
(95–135°), preserve value, slightly desaturate, and collapse the brightness
patches into ONE value constant applied identically on both tree paths.
Bark / stone / flower materials sit far outside the band (hue < 35° or
sat < 0.25) and are untouched.

The one sun
-----------
``SUN_DIR_WORLD`` is the world-space surface-to-sun direction derived from
the existing scene DirectionalLight placement (+55, +95, +40 from map
center — ``UrsinaRenderer._setup_scene_lighting``). All three lighting
models consume it when ``KINGDOM_ENV_LIGHTING`` is on:

* terrain lambert (``terrain_fog_shader``) — vertex-stage, normalized so
  flat ground (ny=1) keeps today's brightness exactly;
* instanced nature (``instanced_nature_shader``) — replaces the old
  ad-hoc (0.35, 0.85, 0.40);
* factor-lit (``kenney_material``) — world-space normals replace the
  VIEW-space key light (building shading no longer swims as the camera
  orbits).

Env knobs (all read once at import; restart to change — capture runs are
separate processes, so the PM's A/B loop works unchanged)
----------------------------------------------------------
KINGDOM_ENV_LIGHTING   default 1  terrain lambert + shared world sun in the
                                  factor-lit and nature shaders.
KINGDOM_ENV_FOG        default 1  exponential distance fog in terrain+nature
                                  shaders toward u_horizonColor; matching
                                  clear color.
KINGDOM_ENV_FOG_DENSITY default 0.0038  exp fog density per world unit.
KINGDOM_ENV_SKY        default 1  gradient sky card + horizon-matched clear
                                  color (legacy: flat 0.53/0.72/0.88).
KINGDOM_ENV_EDGE_FADE  default 1  terrain fades into the horizon color over
                                  the outer map tiles (kills the hard edge).
KINGDOM_ENV_FOW_TINT   default 1  fog-of-war charcoal (51,51,58) -> blue
                                  slate harmonized with the horizon.
KINGDOM_ENV_GRADE      default 1  the teal->green nature grade + ONE value
                                  constant replacing the 0.65/0.75/1.2 stack
                                  (0 restores the legacy multipliers bit-for-
                                  bit, including the instanced/legacy tint
                                  inconsistency).
KINGDOM_ENV_GRADE_VALUE default 0.85  the single nature value multiplier.
KINGDOM_ENV_SPLAT      default 1  per-tile surface splat (dirt roads, worn
                                  ground, shoreline sand, zone tint).
KINGDOM_ENV_ROADS      default 1  PATH tiles render as dirt road + sparse
                                  stones instead of a stone hex per tile
                                  (requires SPLAT; off -> legacy hexes).
KINGDOM_ENV_ZONE_SCATTER default 1  world.rock_tiles (WK132) consumed +
                                  zone-keyed tree/doodad/rock palettes.
KINGDOM_ENV_GROUND_MIPS default 1  ground albedo gets a mip chain
                                  (LINEAR_MIPMAP_LINEAR min / NEAREST mag,
                                  anisotropy 4) — kills zoomed-out shimmer.
KINGDOM_ENV_PREFAB_VARIANTS default 1  Agent 15's lair/guild/house prefab
                                  mapping flip (0 = legacy lair_v1 and _v1
                                  guild/house mapping).
KINGDOM_ENV_TREE_COLOR_MULT    (existing knob, kept) legacy tree multiplier;
                                  only active with KINGDOM_ENV_GRADE=0.
KINGDOM_URSINA_ENV_SCATTER_BRIGHTNESS (existing knob, kept) legacy scatter
                                  brightness; only active with GRADE=0.

Determinism: nothing here touches sim state, RNG streams, or the heightmap.
All hashing is graphics-local (same xor-mult family the scatter code uses).
"""
from __future__ import annotations

import colorsys
import os

# ---------------------------------------------------------------------------
# Knob readers (read once at import)
# ---------------------------------------------------------------------------


def _flag(name: str, default: str = "1") -> bool:
    return str(os.environ.get(name, default)).strip().lower() in ("1", "true", "yes", "on")


def _flt(name: str, default: float, lo: float, hi: float) -> float:
    try:
        raw = os.environ.get(name, "").strip()
        v = float(raw) if raw else float(default)
    except (TypeError, ValueError):
        v = float(default)
    return max(lo, min(hi, v))


ENV_LIGHTING_ON: bool = _flag("KINGDOM_ENV_LIGHTING")
ENV_FOG_ON: bool = _flag("KINGDOM_ENV_FOG")
ENV_SKY_ON: bool = _flag("KINGDOM_ENV_SKY")
ENV_EDGE_FADE_ON: bool = _flag("KINGDOM_ENV_EDGE_FADE")
ENV_FOW_TINT_ON: bool = _flag("KINGDOM_ENV_FOW_TINT")
ENV_GRADE_ON: bool = _flag("KINGDOM_ENV_GRADE")
ENV_SPLAT_ON: bool = _flag("KINGDOM_ENV_SPLAT")
ENV_ROADS_ON: bool = _flag("KINGDOM_ENV_ROADS") and ENV_SPLAT_ON
ENV_ZONE_SCATTER_ON: bool = _flag("KINGDOM_ENV_ZONE_SCATTER")
ENV_GROUND_MIPS_ON: bool = _flag("KINGDOM_ENV_GROUND_MIPS")
ENV_PREFAB_VARIANTS_ON: bool = _flag("KINGDOM_ENV_PREFAB_VARIANTS")

# WK158 capture round 2 finding (GPU-loop verified): the fog mix toward the
# saturated cyan-blue zone horizon ROTATES graded forest green through
# mint/cyan hues long before it fades — mid-distance forests read pastel
# mint even though the grade ran (pixel-diff proved 23.9k of 27.3k "mint"
# pixels changed with the grade; the remainder is ground texture + ponds).
# Three levers fix the perceptual wash, all documented here:
#   * ENV_FOG_DENSITY default trimmed 0.0038 -> 0.0030;
#   * ENV_HORIZON_DESAT (new): the DISPLAY horizon (fog target + clear color
#     + sky-card bottom, one consistent pipeline) is the zone color eased
#     toward its own luminance — real haze is unsaturated, and a greyer
#     target halves the hue rotation of fogged greens;
#   * NATURE_FOG_EXPONENT: foliage fog factor is squared in the instanced
#     nature shader (terrain stays linear) — distant trees keep their hue
#     until they are genuinely at the horizon.
ENV_FOG_DENSITY: float = _flt("KINGDOM_ENV_FOG_DENSITY", 0.0030, 0.0, 0.05)
ENV_GRADE_VALUE: float = _flt("KINGDOM_ENV_GRADE_VALUE", 0.85, 0.3, 1.2)
ENV_HORIZON_DESAT: float = _flt("KINGDOM_ENV_HORIZON_DESAT", 0.35, 0.0, 1.0)
NATURE_FOG_EXPONENT: float = 2.0  # implemented as ff*ff in the nature shader
# Round 2 live-loop finding #2: without a start offset, exp fog at the
# default gameplay camera distance (~55 wu) applies a flat ~0.15 haze over
# the WHOLE top-down view — a pale veil, not atmosphere. Fog now begins
# beyond the gameplay range and builds with real distance:
# f = 1 - exp(-density * max(0, viewDist - start)).
ENV_FOG_START: float = _flt("KINGDOM_ENV_FOG_START", 60.0, 0.0, 500.0)

# ---------------------------------------------------------------------------
# The one sun (world space, surface -> sun), from the DirectionalLight offset
# (+55, +95, +40): normalize((55, 95, 40)).
# ---------------------------------------------------------------------------
SUN_DIR_WORLD: tuple[float, float, float] = (0.4707, 0.8131, 0.3424)
# Secondary fill for the factor-lit shader (cool bounce opposite the sun,
# kept low so silhouettes stay readable). Normalized.
FILL_DIR_WORLD: tuple[float, float, float] = (-0.6689, 0.4304, -0.6062)

# Terrain lambert response: shade = TERRAIN_AMBIENT + TERRAIN_DIFFUSE*ndotl.
# TERRAIN_DIFFUSE is chosen so FLAT ground (ndotl = sun.y = 0.8131) lands at
# exactly 1.0 — flat areas keep today's albedo; only slopes gain form.
TERRAIN_AMBIENT: float = 0.62
TERRAIN_DIFFUSE: float = (1.0 - TERRAIN_AMBIENT) / SUN_DIR_WORLD[1]

# ---------------------------------------------------------------------------
# Sky / horizon / fog-of-war palette
# ---------------------------------------------------------------------------
# Legacy flat sky (WK53) — kept as the knob-off value and the zone-fog rest
# color so KINGDOM_ENV_SKY=0 is byte-identical to today.
LEGACY_SKY_RGB: tuple[float, float, float] = (0.53, 0.72, 0.88)
# Gradient sky card: zenith (top) -> horizon (bottom). The horizon tone is
# the same color the terrain fog mixes toward, so the map edge disappears
# into the sky instead of silhouetting against it.
SKY_ZENITH_RGB: tuple[float, float, float] = (0.40, 0.60, 0.84)
SKY_HORIZON_RGB: tuple[float, float, float] = (0.66, 0.78, 0.90)

# Fog-of-war retint: charcoal -> blue-slate (harmonizes with the horizon).
# Round 2 live loop: SEEN darkened from (56,66,88) — at the 50% overlay
# alpha the brighter slate washed the whole explored ground toward pale
# mint; the darker value keeps the blue "memory veil" reading while the
# ground stays green underneath.
FOW_UNSEEN_LEGACY: tuple[int, int, int] = (51, 51, 58)
FOW_UNSEEN_SLATE: tuple[int, int, int] = (40, 48, 66)
FOW_SEEN_SLATE: tuple[int, int, int] = (46, 54, 70)

# World-edge fade width in fog-UV units (map fraction): ~6 tiles on a 250
# tile map.
EDGE_FADE_UV: float = 0.025

# ---------------------------------------------------------------------------
# The nature grade (teal band -> Majesty green)
# ---------------------------------------------------------------------------
# WK158 capture round 1 (PM): the first band (hue 150-200, sat >= 0.40)
# caught the saturated teals but let a PALE mint/aqua foliage family escape
# (pastel sats ~0.15-0.40 — e.g. the vertex-colored OBJ meadow trees and any
# lighting-lifted pale faces), visibly splitting the foliage population.
# Band v2 widens qualification and replaces the blunt saturation floor with
# two explicit protections:
#   * a NAME denylist for things that are teal/blue BY DESIGN (water, ponds,
#     ice, snow) and the pale blue-grey Kenney stone family — names are
#     checked wherever a material/model name is available;
#   * a PALE-NEUTRAL guard (val >= 0.88 AND sat <= 0.30) that protects
#     unnamed near-white/blue-grey colors (stone #B8E2E7 is v0.91/s0.21)
#     while keeping genuine pastel-mint foliage (v <= ~0.85) gradable.
# The remap itself is unchanged: value-preserving, idempotent (graded greens
# land at hue 95-135, outside the 140-205 qualification band, so re-grading
# is a no-op — safe on shared/cached geometry).
# NOTE: the merged lake surface (ursina_water.py) never passes through this
# grade at all — its teal is an explicit authored palette (WATER_*_RGB).
GRADE_TEAL_HUE_LO: float = 140.0
GRADE_TEAL_HUE_HI: float = 205.0
GRADE_TEAL_SAT_MIN: float = 0.15
GRADE_PALE_GUARD_VAL: float = 0.88
GRADE_PALE_GUARD_SAT: float = 0.30
# Material/model-name tokens that must NEVER be hue-graded (substring match,
# case-insensitive). "stone" covers Kenney's stone/stoneDark path-stone
# materials (#B8E2E7 family).
GRADE_DENY_NAME_TOKENS: tuple[str, ...] = (
    "water", "pond", "lake", "river", "ice", "snow", "stone",
)
# Target mapping: hue' = 110 + (hue - 168.8) * 1.5, clamped to [95, 135].
# grass/leafsGreen (168.8°) -> 110° meadow green; leafsDark (181.9°) ->
# 129.7° cool conifer green. Saturation eases 15% toward the muted ground.
GRADE_HUE_PIVOT_SRC: float = 168.8
GRADE_HUE_PIVOT_DST: float = 110.0
GRADE_HUE_SLOPE: float = 1.5
GRADE_HUE_MIN: float = 95.0
GRADE_HUE_MAX: float = 135.0
GRADE_SAT_MULT: float = 0.85


def grade_name_denied(name: str | None) -> bool:
    """True when a material/model name marks the color as teal-by-design."""
    if not name:
        return False
    low = str(name).lower()
    return any(tok in low for tok in GRADE_DENY_NAME_TOKENS)


def grade_nature_color(
    r: float, g: float, b: float, name: str | None = None
) -> tuple[float, float, float]:
    """Hue-remap one linear-float RGB color if it qualifies as teal foliage.

    Pure function (graphics-local, deterministic, idempotent). Colors outside
    the band, name-denied colors (water/ice/snow/stone families) and pale
    neutrals are returned unchanged. Value (brightness) is preserved exactly;
    the overall nature brightness is governed separately by
    :func:`nature_value_multiplier`.
    """
    if grade_name_denied(name):
        return (r, g, b)
    h, s, v = colorsys.rgb_to_hsv(max(0.0, r), max(0.0, g), max(0.0, b))
    hue_deg = h * 360.0
    if not (GRADE_TEAL_HUE_LO <= hue_deg <= GRADE_TEAL_HUE_HI and s >= GRADE_TEAL_SAT_MIN):
        return (r, g, b)
    if v >= GRADE_PALE_GUARD_VAL and s <= GRADE_PALE_GUARD_SAT:
        return (r, g, b)  # pale neutral (stone/snow-class), not foliage
    new_hue = GRADE_HUE_PIVOT_DST + (hue_deg - GRADE_HUE_PIVOT_SRC) * GRADE_HUE_SLOPE
    new_hue = max(GRADE_HUE_MIN, min(GRADE_HUE_MAX, new_hue))
    nr, ng, nb = colorsys.hsv_to_rgb(new_hue / 360.0, s * GRADE_SAT_MULT, v)
    return (nr, ng, nb)


def maybe_grade_nature_color(rgba, name: str | None = None) -> tuple[float, float, float, float]:
    """Apply the grade to an (r, g, b, a) tuple when KINGDOM_ENV_GRADE is on."""
    r, g, b = float(rgba[0]), float(rgba[1]), float(rgba[2])
    a = float(rgba[3]) if len(rgba) > 3 else 1.0
    if not ENV_GRADE_ON:
        return (r, g, b, a)
    nr, ng, nb = grade_nature_color(r, g, b, name)
    return (nr, ng, nb, a)


def nature_value_multiplier() -> float | None:
    """The ONE documented nature value constant when the grade is on.

    Replaces the legacy stack: 0.65 (env tree) / 0.75 (nature pack) x 1.2
    (scatter brightness) — and, on the instanced tree path, replaces "no
    multiplier at all" so both tree paths finally match. Returns ``None``
    when the grade is off (callers keep the legacy stack untouched).
    """
    return ENV_GRADE_VALUE if ENV_GRADE_ON else None


# ---------------------------------------------------------------------------
# Fog-of-war colors
# ---------------------------------------------------------------------------


def fow_colors() -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """(unseen_rgb, seen_rgb) honoring KINGDOM_ENV_FOW_TINT."""
    if ENV_FOW_TINT_ON:
        return FOW_UNSEEN_SLATE, FOW_SEEN_SLATE
    return FOW_UNSEEN_LEGACY, FOW_UNSEEN_LEGACY


def display_horizon_rgb(r: float, g: float, b: float) -> tuple[float, float, float]:
    """The DISPLAY horizon for a zone-fog color: eased toward its own
    luminance by ENV_HORIZON_DESAT (capture round 2 — see knob block above).

    Applied uniformly to the fog target (u_horizonColor), the clear color
    and the sky-card bottom so the three stay one consistent haze; 0.0
    disables (raw zone color, the pre-round-2 look).
    """
    d = ENV_HORIZON_DESAT
    if d <= 0.0:
        return (float(r), float(g), float(b))
    lum = 0.2126 * float(r) + 0.7152 * float(g) + 0.0722 * float(b)
    return (
        float(r) + (lum - float(r)) * d,
        float(g) + (lum - float(g)) * d,
        float(b) + (lum - float(b)) * d,
    )


# ---------------------------------------------------------------------------
# Zone ground-tint palette (multiplier colors; (1,1,1) = neutral)
# ---------------------------------------------------------------------------
# Brighten the grass base before dirt, sand and the regional tints are blended.
GRASS_BASE_TINT: tuple[float, float, float] = (1.06, 1.20, 0.94)
ZONE_GROUND_TINT: dict[str, tuple[float, float, float]] = {
    "castle_town": (1.04, 1.02, 0.94),   # warm, tended
    "darkwood": (0.82, 0.95, 0.86),      # cool deep-forest green
    "mountains": (0.95, 0.96, 1.02),     # desaturated cool rock
    "canyon_land": (1.10, 1.00, 0.86),   # warm dust
}
ZONE_GROUND_TINT_DEFAULT: tuple[float, float, float] = (1.0, 1.0, 1.0)

# Zone-keyed scatter palettes (stem-prefix filters over the existing model
# lists; selection still uses the per-tile hash, so placement is unchanged).
ZONE_TREE_STEMS: dict[str, tuple[str, ...]] = {
    "darkwood": ("tree_pinetall", "tree_pineround"),
    "mountains": ("tree_pinesmall", "tree_pineround"),
    "canyon_land": ("tree_simple", "tree_default", "tree_pinesmall"),
    "castle_town": ("tree_default", "tree_oak", "tree_simple", "tree_meadow"),
}
ZONE_DOODAD_STEMS: dict[str, tuple[str, ...]] = {
    "darkwood": ("mushroom", "log", "stump"),
    "mountains": ("stone_tall", "rock_tall", "rock_small", "stone_small"),
    "canyon_land": ("rock", "stone"),
    "castle_town": ("bush", "plant_bush"),
}
# Rock model choice per zone (used for the WK132 rock_tiles pass).
ZONE_ROCK_STEMS: dict[str, tuple[str, ...]] = {
    "mountains": ("rock_tall", "stone_tall"),
    "canyon_land": ("rock_tall", "rock_small"),
    "darkwood": ("rock_small", "stone_small"),
    "castle_town": ("stone_small",),
}


def filter_models_by_stems(models: list[str], stems: tuple[str, ...]) -> list[str]:
    """Stable-order sublist of ``models`` whose basename starts with any stem.

    Falls back to the full list when the filter matches nothing (a zone must
    never render zero trees because a pack file went missing).
    """
    import os.path as _osp

    out = [m for m in models if _osp.basename(m).lower().startswith(tuple(s.lower() for s in stems))]
    return out if out else list(models)


# ---------------------------------------------------------------------------
# Global shader inputs (the only ursina/panda3d touch-point)
# ---------------------------------------------------------------------------
_globals_applied = False


def apply_global_shader_inputs(force: bool = False) -> bool:
    """Bind the shared W6 uniforms on Panda's ``render`` root (idempotent).

    ``u_horizonColor`` lives at the render root so the zone-fog lerp
    (ursina_app_frame) can retarget it for every consuming shader with one
    call. Returns True when inputs were (re)applied.
    """
    global _globals_applied
    if _globals_applied and not force:
        return False
    try:
        from ursina import scene  # noqa: F401  (ensures ursina is booted)
        from direct.showbase.ShowBaseGlobal import base as _base

        render = getattr(_base, "render", None)
        if render is None:
            return False
        from panda3d.core import LVecBase3f

        render.set_shader_input(
            "u_horizonColor", LVecBase3f(*display_horizon_rgb(*LEGACY_SKY_RGB))
        )
        _globals_applied = True
        return True
    except Exception:
        return False


def set_global_horizon_color(r: float, g: float, b: float) -> None:
    """Retarget the shared horizon/fog color (zone-fog lerp hook)."""
    try:
        from direct.showbase.ShowBaseGlobal import base as _base

        render = getattr(_base, "render", None)
        if render is None:
            return
        from panda3d.core import LVecBase3f

        render.set_shader_input("u_horizonColor", LVecBase3f(float(r), float(g), float(b)))
    except Exception:
        pass
