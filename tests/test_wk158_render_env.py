"""WK158 W6 — lighting foundation + nature grade pure-logic tests (Agent 09).

Headless coverage for the env-gated render work: the documented grade math,
the one shared sun direction, shader-source contracts (incl. the rule-11
"no custom p3d_* sampler names" guardrail), and the fog-of-war retint.
"""
from __future__ import annotations

import colorsys
import math

import pytest


# ---------------------------------------------------------------------------
# Grade math
# ---------------------------------------------------------------------------


def test_authored_kenney_teal_foliage_maps_into_green_band():
    from game.graphics import env_grade

    # Authored Nature Kit factors (root-cause evidence in env_grade docstring).
    foliage = {
        "leafsDark": (0.1686, 0.651, 0.6667),
        "leafsGreen": (0.1608, 0.7882, 0.6706),
        "grass": (0.1725, 0.8471, 0.7216),
    }
    for name, rgb in foliage.items():
        out = env_grade.grade_nature_color(*rgb)
        h, s, v = colorsys.rgb_to_hsv(*out)
        hue = h * 360.0
        assert env_grade.GRADE_HUE_MIN <= hue <= env_grade.GRADE_HUE_MAX, (name, hue)
        # value preserved exactly; saturation eased, never increased
        _, s0, v0 = colorsys.rgb_to_hsv(*rgb)
        assert v == pytest.approx(v0, abs=1e-6), name
        assert s <= s0 + 1e-6, name


def test_bark_stone_and_flower_colors_pass_through_ungraded():
    from game.graphics import env_grade

    untouched = [
        (0.8, 0.4627, 0.3686),      # woodBarkDark (hue 13)
        (0.8863, 0.5137, 0.3412),   # woodBark / dirt (hue 19)
        (0.7216, 0.8863, 0.9098),   # stone #B8E2E7 (in band, but pale-neutral guard: v0.91/s0.21)
        (0.8784, 0.2902, 0.3137),   # colorRed
        (1.0, 1.0, 1.0),            # default white
        (0.92, 0.97, 0.96),         # snow/near-white (sat < 0.15 floor)
    ]
    for rgb in untouched:
        assert env_grade.grade_nature_color(*rgb) == rgb


def test_capture_round1_pale_mint_family_is_now_graded():
    """PM capture round 1: pastel mint/aqua foliage (sat ~0.15-0.40, in the
    140-205 hue band, value below the pale-neutral guard) escaped band v1 —
    band v2 must catch it while value stays preserved."""
    from game.graphics import env_grade

    pale_family = [
        (0.55, 0.85, 0.75),   # pastel mint, sat 0.35 v 0.85
        (0.66, 0.84, 0.80),   # paler aqua, sat ~0.21 v 0.84
        (0.47, 0.78, 0.75),   # washed teal, sat ~0.40 v 0.78
        (0.52, 0.80, 0.68),   # mint-green boundary (hue ~154)
    ]
    for rgb in pale_family:
        out = env_grade.grade_nature_color(*rgb)
        assert out != rgb, f"pale fixture must grade: {rgb}"
        h, s, v = colorsys.rgb_to_hsv(*out)
        # hsv->rgb->hsv roundtrip wobbles ~1e-7 at the clamp edge
        assert env_grade.GRADE_HUE_MIN - 0.01 <= h * 360.0 <= env_grade.GRADE_HUE_MAX + 0.01
        _, _, v0 = colorsys.rgb_to_hsv(*rgb)
        assert v == pytest.approx(v0, abs=1e-6)


def test_water_and_stone_names_are_denied_regardless_of_color():
    """Ponds/lakes are teal BY DESIGN — the name denylist must win even for
    colors that would otherwise qualify (and the merged water surface never
    passes through the grade at all; its palette is explicit)."""
    from game.graphics import env_grade

    teal = (0.1686, 0.651, 0.6667)  # leafsDark — definitely in-band
    for name in ("water", "floor_ground_water", "pond_surface", "lake01",
                 "iceShard", "snowPatch", "stone", "stoneDark",
                 "assets/models/environment/path_stone.glb"):
        assert env_grade.grade_nature_color(*teal, name=name) == teal, name
        assert env_grade.grade_name_denied(name), name
    # foliage names stay gradable
    for name in ("leafsDark", "grass", "plant_bushLarge", "tree_meadow_tall.obj", "", None):
        assert not env_grade.grade_name_denied(name), name
    assert env_grade.grade_nature_color(*teal, name="leafsDark") != teal


def test_grade_is_idempotent_safe_for_shared_vertex_data():
    """The legacy vertex-branch regrade runs on shared/cached geometry per
    Entity creation — a second application must be a no-op."""
    from game.graphics import env_grade

    for rgb in [(0.1686, 0.651, 0.6667), (0.55, 0.85, 0.75), (0.1725, 0.8471, 0.7216)]:
        once = env_grade.grade_nature_color(*rgb)
        twice = env_grade.grade_nature_color(*once)
        assert twice == pytest.approx(once, abs=1e-9)


def test_grade_is_deterministic_and_knob_off_is_identity(monkeypatch):
    from game.graphics import env_grade

    a = env_grade.grade_nature_color(0.1686, 0.651, 0.6667)
    b = env_grade.grade_nature_color(0.1686, 0.651, 0.6667)
    assert a == b
    monkeypatch.setattr(env_grade, "ENV_GRADE_ON", False)
    assert env_grade.maybe_grade_nature_color((0.1686, 0.651, 0.6667, 1.0)) == (
        0.1686, 0.651, 0.6667, 1.0,
    )
    assert env_grade.nature_value_multiplier() is None
    monkeypatch.setattr(env_grade, "ENV_GRADE_ON", True)
    assert env_grade.nature_value_multiplier() == pytest.approx(env_grade.ENV_GRADE_VALUE)
    graded = env_grade.maybe_grade_nature_color((0.1686, 0.651, 0.6667, 1.0))
    assert graded[:3] == env_grade.grade_nature_color(0.1686, 0.651, 0.6667)


def _vertex_colored_geom_node(colors):
    from panda3d.core import (
        Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat,
        GeomVertexWriter, InternalName,
    )

    fmt = GeomVertexFormat.get_v3c4()
    vd = GeomVertexData("stub", fmt, Geom.UH_static)
    vw = GeomVertexWriter(vd, InternalName.get_vertex())
    cw = GeomVertexWriter(vd, InternalName.get_color())
    for i, col in enumerate(colors):
        vw.add_data3(float(i), 0.0, 0.0)
        cw.add_data4f(*col)
    tris = GeomTriangles(Geom.UH_static)
    for base in range(0, len(colors) - 2, 3):
        tris.add_vertices(base, base + 1, base + 2)
        tris.close_primitive()
    geom = Geom(vd)
    geom.add_primitive(tris)
    gn = GeomNode("stub")
    gn.add_geom(geom)
    return gn


def _read_vertex_colors(gn, n):
    from panda3d.core import GeomVertexReader, InternalName

    rd = GeomVertexReader(gn.get_geom(0).get_vertex_data(), InternalName.get_color())
    return [tuple(round(v, 4) for v in rd.get_data4f()) for _ in range(n)]


def test_vertex_color_branch_regrades_foliage_keeps_bark_bytes_and_denies_water(monkeypatch):
    """Capture round 1 escape path: baked VERTEX colors (ursina-imported OBJ
    meadow trees) must regrade in place — foliage greens, bark stays
    byte-identical (packed-uint8 truncation must not ratchet pass-through
    colors), repeat application is a byte no-op, water-named models are
    denied entirely."""
    from panda3d.core import NodePath

    from game.graphics import env_grade
    from game.graphics.kenney_material import _apply_gltf_color_and_shading

    monkeypatch.setattr(env_grade, "ENV_GRADE_ON", True)
    teal = (0.161, 0.788, 0.671, 1.0)   # leafsGreen family
    bark = (0.886, 0.514, 0.341, 1.0)
    gn = _vertex_colored_geom_node([teal, teal, teal, bark, bark, bark])
    baseline = _read_vertex_colors(gn, 6)
    _apply_gltf_color_and_shading(
        NodePath(gn), nature_grade=True, model_label="tree_meadow_tall.obj"
    )
    once = _read_vertex_colors(gn, 6)
    h = colorsys.rgb_to_hsv(*once[0][:3])[0] * 360.0
    assert 94.9 <= h <= 135.1, "foliage vertex colors must grade green"
    assert once[3] == baseline[3], "bark vertex bytes untouched"
    _apply_gltf_color_and_shading(
        NodePath(gn), nature_grade=True, model_label="tree_meadow_tall.obj"
    )
    assert _read_vertex_colors(gn, 6) == once, "second pass is a byte no-op"

    pond = _vertex_colored_geom_node([teal, teal, teal])
    pond_base = _read_vertex_colors(pond, 3)
    _apply_gltf_color_and_shading(
        NodePath(pond), nature_grade=True, model_label="pond_water_prop.glb"
    )
    assert _read_vertex_colors(pond, 3) == pond_base, "water-named model stays teal"


# ---------------------------------------------------------------------------
# The one sun
# ---------------------------------------------------------------------------


def test_sun_direction_is_normalized_and_matches_directional_light_offset():
    from game.graphics import env_grade

    sx, sy, sz = env_grade.SUN_DIR_WORLD
    assert math.hypot(sx, math.hypot(sy, sz)) == pytest.approx(1.0, abs=2e-3)
    # Derived from the DirectionalLight placement (+55, +95, +40).
    n = math.sqrt(55**2 + 95**2 + 40**2)
    assert (sx, sy, sz) == pytest.approx((55 / n, 95 / n, 40 / n), abs=1e-3)
    # Flat ground normalization: ambient + diffuse * sun.y == 1.0 exactly.
    assert env_grade.TERRAIN_AMBIENT + env_grade.TERRAIN_DIFFUSE * sy == pytest.approx(1.0)


def test_all_three_lighting_models_share_the_sun_constant():
    from game.graphics import env_grade
    from game.graphics import terrain_fog_shader as tfs
    from game.graphics.kenney_material import _factor_lit_frag_world_sun

    sun_token = f"{env_grade.SUN_DIR_WORLD[0]:.4f}"
    if env_grade.ENV_LIGHTING_ON:
        assert sun_token in tfs.TERRAIN_VERTEX_SRC
        assert "p3d_Normal" in tfs.TERRAIN_VERTEX_SRC
    assert sun_token in _factor_lit_frag_world_sun()
    import game.graphics.instanced_nature_renderer as inr

    frag = inr.instanced_nature_shader.fragment
    if env_grade.ENV_LIGHTING_ON:
        assert sun_token in frag


# ---------------------------------------------------------------------------
# Shader source contracts
# ---------------------------------------------------------------------------


def test_terrain_shader_consumes_fog_and_declares_no_custom_p3d_samplers():
    import re

    from game.graphics import env_grade
    from game.graphics import terrain_fog_shader as tfs

    if env_grade.ENV_FOG_ON:
        assert "u_horizonColor" in tfs.TERRAIN_FRAGMENT_SRC
        assert "v_fog_factor" in tfs.TERRAIN_VERTEX_SRC
    # Rule 11: custom samplers must NOT use reserved p3d_* names. Only the
    # Panda-provided base texture sampler may be p3d_Texture0.
    for src in (tfs.TERRAIN_VERTEX_SRC, tfs.TERRAIN_FRAGMENT_SRC):
        for m in re.finditer(r"uniform\s+sampler2D\s+(\w+)", src):
            name = m.group(1)
            assert not name.startswith("p3d_") or name == "p3d_Texture0", name
    if env_grade.ENV_SPLAT_ON:
        for sampler in ("surface_splat", "surface_tint", "dirt_texture", "sand_texture"):
            assert sampler in tfs.TERRAIN_FRAGMENT_SRC


def test_nature_shader_fog_mix_applies_after_alpha_discard():
    from game.graphics import env_grade
    import game.graphics.instanced_nature_renderer as inr

    frag = inr.instanced_nature_shader.fragment
    if not env_grade.ENV_FOG_ON:
        pytest.skip("fog knob off in this environment")
    assert "u_horizonColor" in frag
    assert frag.index("discard") < frag.index("mix(fragColor.rgb, u_horizonColor")


def test_round2_foliage_fog_is_squared_and_horizon_is_desaturated():
    """Capture round 2: fogged graded greens washed to mint against the
    saturated blue horizon. Foliage fog must use the squared response and
    the display horizon must ease toward luminance (haze, not cyan)."""
    import colorsys as cs

    from game.graphics import env_grade
    import game.graphics.instanced_nature_renderer as inr

    if env_grade.ENV_FOG_ON:
        assert "v_fog_factor = ff * ff" in inr.instanced_nature_shader.vertex
    # display horizon: saturation strictly drops, luminance preserved
    r, g, b = env_grade.LEGACY_SKY_RGB
    dr, dg, db = env_grade.display_horizon_rgb(r, g, b)
    _, s0, _ = cs.rgb_to_hsv(r, g, b)
    _, s1, _ = cs.rgb_to_hsv(dr, dg, db)
    assert s1 < s0, "display horizon must be a hazier (less saturated) blue"
    lum0 = 0.2126 * r + 0.7152 * g + 0.0722 * b
    lum1 = 0.2126 * dr + 0.7152 * dg + 0.0722 * db
    assert lum1 == pytest.approx(lum0, abs=1e-6)
    # the perceptual check that failed round 2: graded foliage mixed 50-65%
    # toward the DISPLAY horizon must stay OUT of the mint band
    foliage = (0.322, 0.737, 0.238)  # graded leafsGreen x value x light
    for f in (0.25, 0.5, 0.65):
        ff = f * f  # the nature shader response
        mixed = tuple(c + (h - c) * ff for c, h in zip(foliage, (dr, dg, db)))
        h_deg = cs.rgb_to_hsv(*mixed)[0] * 360.0
        assert h_deg < 150.0, f"fogged foliage at f={f} reads mint (hue {h_deg:.1f})"


# ---------------------------------------------------------------------------
# Fog-of-war retint
# ---------------------------------------------------------------------------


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
