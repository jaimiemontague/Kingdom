"""WK158 r1_15 — self-tests for tools/validate_prefab_bounds.py (QA-track item 9).

Covers: GLB accessor-bounds extraction, prefab composition math (runtime
centroid/fit-scale mirror), warn-first exit behavior, --strict failure on a
synthetic overhanging prefab, and piece classification.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = PROJECT_ROOT / "tools" / "validate_prefab_bounds.py"


@pytest.fixture(scope="module")
def vpb():
    spec = importlib.util.spec_from_file_location("validate_prefab_bounds", TOOL_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["validate_prefab_bounds"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_model_aabb_known_retro_wall(vpb):
    """wall-paint.glb is a 1-unit Retro wall tile: bounds must be valid and ~1 wide."""
    mm = vpb.model_local_aabb("Models/GLB format/wall-paint.glb")
    assert mm is not None
    mn, mx = mm
    assert all(mx[i] >= mn[i] for i in range(3))
    width_x = mx[0] - mn[0]
    assert 0.5 <= width_x <= 1.6, f"unexpected retro wall width {width_x}"


def test_lair_v1_analysis_clean(vpb):
    rep, findings = vpb.analyze_prefab(vpb.PREFAB_DIR / "lair_v1.json")
    assert rep.footprint == (2.0, 2.0)
    assert rep.piece_count == 2
    assert not [f for f in findings if f.severity == "error"]
    # Composed bounds exist and are sane (crypt fits its 2x2 footprint).
    assert rep.bounds_tiles["x_max"] > rep.bounds_tiles["x_min"]
    assert max(rep.overhang_tiles.values()) < 0.5


def test_full_tree_is_warn_first(vpb):
    """Default (non-strict) run over ALL real prefabs must exit 0 — warn-first."""
    rc = vpb.run(None, strict=False, report=False, json_out=None)
    assert rc == 0


def test_synthetic_overhang_warns_and_strict_fails(vpb, tmp_path):
    """A structural wall authored 3 tiles outside a 1x1 footprint must warn.

    Two pieces at the SAME position => position spread 0 => effective footprint
    = declared 1x1 => fit scale 1.0, but the second wall is rotated so its mesh
    cannot shrink the cluster; we instead place one wall and give it scale 7 so
    the mesh extends far beyond the 1x1 declared footprint while the position
    bbox stays a point (the exact WK150 overhang class the tool exists for).
    """
    prefab = {
        "prefab_id": "overhang_test_v1",
        "building_type": "house",
        "footprint_tiles": [1, 1],
        "ground_anchor_y": 0.0,
        "rotation_steps": 90,
        "attribution": ["kenney_retro-fantasy-kit"],
        "pieces": [
            {
                "model": "Models/GLB format/wall-paint.glb",
                "pos": [0.0, 0.0, 0.0],
                "rot": [0, 0, 0],
                "scale": [7.0, 1.0, 7.0],
            }
        ],
    }
    pdir = tmp_path / "buildings"
    pdir.mkdir()
    (pdir / "overhang_test_v1.json").write_text(json.dumps(prefab), encoding="utf-8")

    rep, findings = vpb.analyze_prefab(pdir / "overhang_test_v1.json")
    assert max(rep.structural_overhang_tiles.values()) > 0.5
    assert any(f.code == "structural_overhang" for f in findings)

    # Warn-first default: exit 0. Strict: exit 1.
    assert vpb.run(None, strict=False, report=False, json_out=None, prefab_dir=pdir) == 0
    assert vpb.run(None, strict=True, report=False, json_out=None, prefab_dir=pdir) == 1


def test_rotation_90_swaps_axes(vpb):
    """A 90-degree yaw must swap the mesh's X/Z extents (engine-exact Euler)."""
    mm = vpb.model_local_aabb("Models/GLB format/roof-high-side.glb")
    assert mm is not None
    mn, mx = mm

    def fitted_extents(rot_y: float) -> tuple[float, float]:
        mat = vpb.piece_matrix((0, 0, 0), (0, rot_y, 0), (1, 1, 1))
        box = vpb.AABB()
        box.add_aabb_transformed(mn, mx, mat)
        return (box.mx[0] - box.mn[0], box.mx[2] - box.mn[2])

    ex0, ez0 = fitted_extents(0.0)
    ex90, ez90 = fitted_extents(90.0)
    assert ex90 == pytest.approx(ez0, abs=1e-4)
    assert ez90 == pytest.approx(ex0, abs=1e-4)


def test_classification(vpb):
    assert vpb.classify_piece("Models/GLB format/wall-paint-door.glb") == "door"
    assert vpb.classify_piece("Models/GLB format/banner-red-fantasy-town.glb") == "flag"
    assert vpb.classify_piece("Models/GLB format/roof-high-side.glb") == "roof"
    assert vpb.classify_piece("Models/GLB format/stairs-stone.glb") == "ramp"
    assert vpb.classify_piece("Models/GLB format/wall-block-half-fantasy-town.glb") == "foundation"
    assert vpb.classify_piece("Models/GLB format/wall-paint.glb") == "structural"


def test_missing_model_is_error_not_crash(vpb, tmp_path):
    prefab = {
        "prefab_id": "missing_model_v1",
        "building_type": "house",
        "footprint_tiles": [1, 1],
        "ground_anchor_y": 0.0,
        "rotation_steps": 90,
        "attribution": ["kenney_retro-fantasy-kit"],
        "pieces": [
            {"model": "Models/GLB format/does-not-exist.glb", "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1]}
        ],
    }
    pdir = tmp_path / "buildings"
    pdir.mkdir()
    (pdir / "missing_model_v1.json").write_text(json.dumps(prefab), encoding="utf-8")
    rep, findings = vpb.analyze_prefab(pdir / "missing_model_v1.json")
    assert any(f.code == "piece_model_missing" and f.severity == "error" for f in findings)
    # Warn-first default still exits 0 even on errors (report-only tool).
    assert vpb.run(None, strict=False, report=False, json_out=None, prefab_dir=pdir) == 0
    assert vpb.run(None, strict=True, report=False, json_out=None, prefab_dir=pdir) == 1
