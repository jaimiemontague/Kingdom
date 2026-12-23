"""WK158 / W6 "Living Kingdom" — the single documented environment grade.

One module owns every lighting / palette / atmosphere constant the W6 render
wave introduces, plus the env knobs that gate them. Pure logic lives at the
top (unit-testable headlessly, no ursina import); the only ursina/panda3d
touch-point is :func:`apply_global_shader_inputs`, which is import-lazy.

The one sun
-----------
``SUN_DIR_WORLD`` is the world-space surface-to-sun direction derived from
the existing scene DirectionalLight placement (+55, +95, +40 from map
center — ``UrsinaRenderer._setup_scene_lighting``). All three lighting
models consume it when ``KINGDOM_ENV_LIGHTING`` is on:

* terrain lambert (``terrain_fog_shader``) — vertex-stage, normalized so
  flat ground (ny=1) keeps today's brightness exactly;
* buildings, places and nature (``world_model_shader``), with real shadows
  from ``sun_shadow``;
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

Determinism: nothing here touches sim state, RNG streams, or the heightmap.
All hashing is graphics-local (same xor-mult family the scatter code uses).
"""
from __future__ import annotations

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
ENV_SPLAT_ON: bool = _flag("KINGDOM_ENV_SPLAT")
ENV_ROADS_ON: bool = _flag("KINGDOM_ENV_ROADS") and ENV_SPLAT_ON
ENV_ZONE_SCATTER_ON: bool = _flag("KINGDOM_ENV_ZONE_SCATTER")
ENV_GROUND_MIPS_ON: bool = _flag("KINGDOM_ENV_GROUND_MIPS")
ENV_PREFAB_VARIANTS_ON: bool = _flag("KINGDOM_ENV_PREFAB_VARIANTS")

# WK158 capture round 2 finding (GPU-loop verified): the fog mix toward the
# saturated cyan-blue zone horizon ROTATES forest green through
# mint/cyan hues long before it fades — mid-distance forests read pastel mint.
# Two levers fix the perceptual wash, all documented here:
#   * ENV_FOG_DENSITY default trimmed 0.0038 -> 0.0030;
#   * ENV_HORIZON_DESAT (new): the DISPLAY horizon (fog target + clear color
#     + sky-card bottom, one consistent pipeline) is the zone color eased
#     toward its own luminance — real haze is unsaturated, and a greyer
#     target halves the hue rotation of fogged greens.
ENV_FOG_DENSITY: float = _flt("KINGDOM_ENV_FOG_DENSITY", 0.0030, 0.0, 0.05)
ENV_HORIZON_DESAT: float = _flt("KINGDOM_ENV_HORIZON_DESAT", 0.35, 0.0, 1.0)
# Round 2 live-loop finding #2: without a start offset, exp fog at the
# default gameplay camera distance (~55 wu) applies a flat ~0.15 haze over
# the WHOLE top-down view — a pale veil, not atmosphere. Fog now begins
# beyond the gameplay range and builds with real distance:
# f = 1 - exp(-density * max(0, viewDist - start)).
ENV_FOG_START: float = _flt("KINGDOM_ENV_FOG_START", 60.0, 0.0, 500.0)

# ---------------------------------------------------------------------------
# The one sun (world space, surface -> sun), from the DirectionalLight offset
# (+58, +95, -35): normalize((58, 95, -35)). It stands to the front right, so
# the sides of things that face the default camera catch light (wk206).
# ---------------------------------------------------------------------------
SUN_DIR_WORLD: tuple[float, float, float] = (0.4971, 0.8142, -0.3000)
# Secondary fill for the factor-lit shader (cool bounce opposite the sun,
# kept low so silhouettes stay readable). Normalized.
FILL_DIR_WORLD: tuple[float, float, float] = (-0.6689, 0.4304, -0.6062)

# Terrain lambert response: shade = TERRAIN_AMBIENT + TERRAIN_DIFFUSE*ndotl.
# TERRAIN_DIFFUSE is chosen so FLAT ground (ndotl = sun.y) lands at
# exactly 1.0 — flat areas keep today's albedo; only slopes gain form.
TERRAIN_AMBIENT: float = 0.62
TERRAIN_DIFFUSE: float = (1.0 - TERRAIN_AMBIENT) / SUN_DIR_WORLD[1]

# ---------------------------------------------------------------------------
# A fair day (wk207): the light and paint of the whole world, shared by the ground, the water,
# the buildings, the plants and the characters. The models keep the dull colours they were
# sculpted in; ``sunny`` lifts them, so the world gets lighter without losing any detail.
# ---------------------------------------------------------------------------
SUNLIGHT_RGB: tuple[float, float, float] = (1.10, 1.03, 0.89)       # what falls in full sun: warm
SKYLIGHT_RGB: tuple[float, float, float] = (0.97, 1.01, 1.07)       # what is left in the shade: cool
PAINT_LIFT: float = 0.70        # below 1 lightens dark paint most; black and white stay
PAINT_RICHNESS: float = 1.14    # the lift washes colours out a little: put some of that back
GRIME: float = 0.26             # share of the baked dirt, rain marks, mud and rust that shows

SUNNY_GLSL: str = f"""
const vec3 SUNLIGHT = vec3{SUNLIGHT_RGB};
const vec3 SKYLIGHT = vec3{SKYLIGHT_RGB};
vec3 sunny(vec3 paint) {{
    paint = pow(max(paint, 0.0), vec3({PAINT_LIFT:.3f}));
    return max(mix(vec3(dot(paint, vec3(0.30, 0.55, 0.15))), paint, {PAINT_RICHNESS:.3f}), 0.0);
}}
// Bright things ease into white instead of burning out.
vec3 ease(vec3 light) {{
    vec3 over = max(light - 0.78, 0.0);
    return min(light, 0.78) + 0.22 * (1.0 - exp(-over / 0.22));
}}
"""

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

# Fog of war: pale cloud over land nobody has seen, a thin haze over land nobody
# sees now (its strength: config.URSINA_FOG_SEEN_ALPHA). Explored land stays about as
# bright as watched land but loses its colour, which tells the two apart without
# putting most of the screen in the dark (wk207; it was a dark slate before).
FOW_UNSEEN_LEGACY: tuple[int, int, int] = (51, 51, 58)
FOW_UNSEEN_SLATE: tuple[int, int, int] = (142, 162, 182)
FOW_SEEN_SLATE: tuple[int, int, int] = (128, 146, 156)

# World-edge fade width in fog-UV units (map fraction): ~6 tiles on a 250
# tile map.
EDGE_FADE_UV: float = 0.025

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
        from ursina import scene
        from direct.showbase.ShowBaseGlobal import base as _base

        render = getattr(_base, "render", None)
        if render is None:
            return False
        from panda3d.core import LVecBase3f

        render.set_shader_input(
            "u_horizonColor", LVecBase3f(*display_horizon_rgb(*LEGACY_SKY_RGB))
        )
        from game.graphics.world_model_node import prepare_world

        prepare_world(scene)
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
