"""WK158 W6 — lighting and atmosphere, without a window.

Headless coverage for the env-gated render work: the one shared sun direction, shader-source contracts (incl. the rule-11
"no custom p3d_* sampler names" guardrail), and the fog-of-war retint.
"""
from __future__ import annotations

import colorsys
import math

import pytest


# ---------------------------------------------------------------------------
# The one sun
# ---------------------------------------------------------------------------


def test_sun_direction_is_normalized_and_matches_directional_light_offset():
    from game.graphics import env_grade

    sx, sy, sz = env_grade.SUN_DIR_WORLD
    assert math.hypot(sx, math.hypot(sy, sz)) == pytest.approx(1.0, abs=2e-3)
    # Derived from the DirectionalLight placement (+58, +95, -35).
    n = math.sqrt(58**2 + 95**2 + 35**2)
    assert (sx, sy, sz) == pytest.approx((58 / n, 95 / n, -35 / n), abs=1e-3)
    # Flat ground normalization: ambient + diffuse * sun.y == 1.0 exactly.
    assert env_grade.TERRAIN_AMBIENT + env_grade.TERRAIN_DIFFUSE * sy == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Fog-of-war retint
# ---------------------------------------------------------------------------


def _shader_sources():
    from game.graphics import terrain_fog_shader as ground, ursina_water as water, world_model_shader as world

    return {"ground": (ground.TERRAIN_VERTEX_SRC, ground.TERRAIN_FRAGMENT_SRC), "water": (water._VERTEX, water._fragment()),
            "world": (world.VERTEX, world.FRAGMENT), "scatter": (world.INSTANCED_VERTEX, world.FRAGMENT)}


def test_everything_is_lit_by_the_same_sun_and_fades_into_the_same_haze():
    from game.graphics import env_grade
    from game.graphics.kenney_material import _factor_lit_frag_world_sun

    sun = f"{env_grade.SUN_DIR_WORLD[0]:.4f}"
    assert sun in _factor_lit_frag_world_sun()
    for name, sources in _shader_sources().items():
        assert any(sun in s for s in sources), name
        assert "u_horizonColor" in sources[1], name


def test_everything_shares_one_fair_day():
    """Ground, water, buildings, plants and characters take their light and paint from the same place."""
    from game.graphics import env_grade, unit_model_shader

    fragments = {name: sources[1] for name, sources in _shader_sources().items()}
    fragments["characters"] = unit_model_shader.FRAGMENT
    for name, source in fragments.items():
        assert env_grade.SUNNY_GLSL in source, name
        assert source.count("sunny(") > 1, name        # used, not only defined


def test_shaders_use_no_reserved_sampler_names_and_all_know_the_fog_of_war():
    import re

    for name, sources in _shader_sources().items():
        for m in re.finditer(r"uniform\s+\w*sampler\w*\s+(\w+)", "".join(sources)):
            assert not m.group(1).startswith("p3d_"), (name, m.group(1))
        assert "sightMap" in "".join(sources), name


def test_horizon_is_hazier_than_the_sky_but_as_bright():
    from game.graphics import env_grade

    r, g, b = env_grade.LEGACY_SKY_RGB
    shown = env_grade.display_horizon_rgb(r, g, b)
    assert colorsys.rgb_to_hsv(*shown)[1] < colorsys.rgb_to_hsv(r, g, b)[1]
    luminance = lambda c: 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    assert luminance(shown) == pytest.approx(luminance((r, g, b)), abs=1e-6)


def test_fow_retint_honors_knob_and_legacy_default_params_stay_charcoal(monkeypatch):
    import numpy as np

    from game.graphics import env_grade
    from game.graphics.ursina_fog_overlay import write_fog_rgba
    from game.world import Visibility

    monkeypatch.setattr(env_grade, "ENV_FOW_TINT_ON", True)
    unseen, seen = env_grade.fow_colors()
    assert unseen == env_grade.FOW_UNSEEN_SLATE
    assert seen == env_grade.FOW_SEEN_SLATE
    monkeypatch.setattr(env_grade, "ENV_FOW_TINT_ON", False)
    assert env_grade.fow_colors() == (env_grade.FOW_UNSEEN_LEGACY, env_grade.FOW_UNSEEN_LEGACY)

    rows = [[int(Visibility.UNSEEN), int(Visibility.SEEN), int(Visibility.VISIBLE)]]
    buf = bytearray(12)
    # Default params: legacy charcoal — pre-WK158 callers/tests unchanged.
    write_fog_rgba(buf, rows, 3, 1, 128)
    px = np.frombuffer(buf, dtype=np.uint8).reshape(1, 3, 4)
    assert tuple(px[0, 0, :3]) == (51, 51, 58)
    # Retinted call paints the slate colors.
    write_fog_rgba(buf, rows, 3, 1, 128, env_grade.FOW_UNSEEN_SLATE, env_grade.FOW_SEEN_SLATE)
    px = np.frombuffer(buf, dtype=np.uint8).reshape(1, 3, 4)
    assert tuple(px[0, 0, :3]) == env_grade.FOW_UNSEEN_SLATE
    assert tuple(px[0, 1, :3]) == env_grade.FOW_SEEN_SLATE
    assert tuple(px[0, 2]) == (0, 0, 0, 0)


# ---------------------------------------------------------------------------
# Zone palette helpers
# ---------------------------------------------------------------------------


def test_zone_model_filter_narrows_by_stem_and_never_returns_empty():
    from game.graphics import env_grade

    models = [
        "assets/models/environment/tree_pineTallA.glb",
        "assets/models/environment/tree_pineSmallB.glb",
        "assets/models/environment/tree_oak.glb",
        "assets/models/environment/tree_default.glb",
    ]
    darkwood = env_grade.filter_models_by_stems(models, env_grade.ZONE_TREE_STEMS["darkwood"])
    assert darkwood == ["assets/models/environment/tree_pineTallA.glb"]
    # No match -> full list fallback (never zero trees).
    assert env_grade.filter_models_by_stems(models, ("nonexistent_stem",)) == models
