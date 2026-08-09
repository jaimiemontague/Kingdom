"""WK150 unit/building clipping-audit fixture and evidence-contract regressions.

These tests validate the dedicated tools-only audit without launching the 20-minute
Ursina run.  One headless engine exercises the real 60-building/30-hero fixture;
small synthetic output files exercise manifest, cadence, candidate-JSON, and hash
validation at the full 400-shot cardinality.
"""
from __future__ import annotations

import copy
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest


os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("DETERMINISTIC_SIM", "1")
os.environ.setdefault("SIM_SEED", "3")

from ai.basic_ai import BasicAI
from config import MAP_HEIGHT, MAP_WIDTH, TILE_SIZE
from game.engine import GameEngine
from game.sim.determinism import set_sim_seed
from tools import capture_clipping_audit as capture
from tools.clipping_audit_scenario import (
    CAMERA_POSES,
    CAPTURE_EVERY_TICKS,
    FIXED_DT,
    FULL_SHOTS,
    FULL_TICKS,
    HERO_COUNTS,
    HOME_BY_CLASS,
    SEED,
    active_building_types,
    build_fixture,
    candidate_rows,
    expected_building_counts,
    validate_fixture,
)


EXPECTED_ACTIVE_TYPES = {
    "castle",
    "warrior_guild",
    "ranger_guild",
    "rogue_guild",
    "wizard_guild",
    "marketplace",
    "blacksmith",
    "inn",
    "trading_post",
    "temple",
    "temple_agrela",
    "temple_dauros",
    "temple_fervus",
    "temple_krypta",
    "temple_krolm",
    "temple_helia",
    "temple_lunord",
    "guardhouse",
    "herald_post",
    "palace",
    "house",
    "farm",
    "food_stand",
}
EXPECTED_HERO_COUNTS = {
    "warrior": 6,
    "ranger": 6,
    "rogue": 6,
    "wizard": 6,
    "cleric": 6,
}
EXPECTED_RESOLUTION = (1536, 864)
ALLOWED_RENDER_MODES = {"prefab", "mesh_3d", "billboard"}
REQUIRED_CANDIDATE_FIELDS = {
    "unit_id",
    "unit_name",
    "unit_class",
    "unit_x",
    "unit_y",
    "building_type",
    "building_grid_x",
    "building_grid_y",
    "ground_anchor_signed_clearance_tiles",
    "intentional_inside_presentation",
    "ground_anchor_inside_footprint",
    "ground_anchor_overlap_candidate",
    "building_render_mode",
}


def _building_key(building) -> str:
    raw = getattr(building, "building_type", "")
    return str(getattr(raw, "value", raw) or "").strip().lower()


def _building_rect(building) -> tuple[int, int, int, int]:
    width, height = (int(value) for value in building.size)
    x0, y0 = int(building.grid_x), int(building.grid_y)
    return x0, y0, x0 + width - 1, y0 + height - 1


@pytest.fixture(scope="module")
def audit_engine():
    set_sim_seed(SEED)
    engine = GameEngine(headless=True, headless_ui=True)
    engine.ai_controller = BasicAI(llm_brain=None)
    fixture = build_fixture(engine)
    yield engine, fixture
    try:
        import pygame

        pygame.quit()
    except Exception:
        pass


def test_locked_registry_counts_runtime_and_pose_catalog_contracts():
    assert set(active_building_types()) == EXPECTED_ACTIVE_TYPES
    assert len(active_building_types()) == 23

    expected = {building_type: 1 for building_type in EXPECTED_ACTIVE_TYPES}
    expected.update({"house": 20, "farm": 10, "food_stand": 10})
    assert expected_building_counts() == expected
    assert sum(expected.values()) == 60

    assert HERO_COUNTS == EXPECTED_HERO_COUNTS
    assert HOME_BY_CLASS == {
        "warrior": "warrior_guild",
        "ranger": "ranger_guild",
        "rogue": "rogue_guild",
        "wizard": "wizard_guild",
        "cleric": "temple",
    }

    assert FIXED_DT == pytest.approx(0.05)
    assert CAPTURE_EVERY_TICKS == 60
    assert FULL_TICKS == 24_000
    assert FULL_SHOTS == 400
    assert FULL_TICKS * FIXED_DT == pytest.approx(1_200.0)
    assert FULL_TICKS // CAPTURE_EVERY_TICKS == FULL_SHOTS
    assert int(60 / (CAPTURE_EVERY_TICKS * FIXED_DT)) == 20

    keys = [pose.key for pose in CAMERA_POSES]
    assert len(keys) == len(set(keys)) == 20
    assert keys[:8] == [
        "normal_n", "normal_ne", "normal_e", "normal_se",
        "normal_s", "normal_sw", "normal_w", "normal_nw",
    ]
    assert keys[8:16] == [
        "low_n", "low_ne", "low_e", "low_se",
        "low_s", "low_sw", "low_w", "low_nw",
    ]
    assert keys[16:] == [
        "overview_top", "dense_heroes", "smallest_clearance", "priority_candidate",
    ]


def test_dry_run_pins_actual_config_seed_before_engine_imports():
    """A hostile inherited SIM_SEED must not override the audit's advertised seed 3."""
    code = (
        "import os, sys\n"
        "os.environ['SIM_SEED'] = '99'\n"
        "import tools.capture_clipping_audit as capture\n"
        "sys.argv = ['capture_clipping_audit.py', '--dry-run']\n"
        "rc = capture.main()\n"
        "import config\n"
        "print(f'WK150_ACTUAL_CONFIG_SEED={config.SIM_SEED}')\n"
        "raise SystemExit(rc)\n"
    )
    env = dict(os.environ)
    env["SIM_SEED"] = "99"
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(Path(__file__).resolve().parents[1]),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert '"seed": 3' in proc.stdout
    assert "WK150_ACTUAL_CONFIG_SEED=3" in proc.stdout


def test_real_fixture_has_exact_finalized_layout_and_distinct_outside_starts(audit_engine):
    engine, fixture = audit_engine
    summary = validate_fixture(engine, check_initial_positions=True)

    assert summary["building_total"] == 60
    assert summary["building_counts"] == expected_building_counts()
    assert summary["hero_total"] == 30
    assert summary["hero_counts"] == EXPECTED_HERO_COUNTS
    # Inclusive footprint rectangles separated by 2 mean one empty tile remains.
    assert summary["minimum_building_gap_tiles"] >= 2
    assert fixture.building_counts == expected_building_counts()
    assert fixture.hero_counts == EXPECTED_HERO_COUNTS

    rects = [_building_rect(building) for building in engine.buildings]
    for building, (x0, y0, x1, y1) in zip(engine.buildings, rects, strict=True):
        assert 0 <= x0 <= x1 < MAP_WIDTH
        assert 0 <= y0 <= y1 < MAP_HEIGHT
        assert building.is_constructed is True
        assert int(building.hp) == int(building.max_hp)

    start_tiles = [(int(hero.x // TILE_SIZE), int(hero.y // TILE_SIZE)) for hero in engine.heroes]
    assert len(start_tiles) == len(set(start_tiles)) == 30
    for hero, tile in zip(engine.heroes, start_tiles, strict=True):
        assert not any(x0 <= tile[0] <= x1 and y0 <= tile[1] <= y1 for x0, y0, x1, y1 in rects)
        assert _building_key(hero.home_building) == HOME_BY_CLASS[str(hero.hero_class)]

    homes = {_building_key(building): building for building in engine.buildings}
    for home_type in HOME_BY_CLASS.values():
        assert int(homes[home_type].heroes_hired) == 6


def test_final_fixture_validation_allows_later_hero_convergence(audit_engine):
    engine, _fixture = audit_engine
    first, second = engine.heroes[:2]
    original = (float(second.x), float(second.y))
    try:
        second.x, second.y = float(first.x), float(first.y)
        with pytest.raises(AssertionError, match="Duplicate hero start tile"):
            validate_fixture(engine, check_initial_positions=True)
        summary = validate_fixture(engine, check_initial_positions=False)
        assert summary["building_total"] == 60
        assert summary["hero_total"] == 30
    finally:
        second.x, second.y = original
    validate_fixture(engine, check_initial_positions=True)


def test_candidate_rows_are_structured_json_and_exclude_intentional_inside_units(audit_engine):
    engine, fixture = audit_engine
    hero = engine.heroes[0]
    original = (
        float(hero.x),
        float(hero.y),
        bool(getattr(hero, "is_inside_building", False)),
        getattr(hero, "inside_building", None),
    )
    try:
        hero.x = float(fixture.castle.center_x)
        hero.y = float(fixture.castle.center_y)
        hero.is_inside_building = False
        hero.inside_building = None
        rows = candidate_rows(engine)
        castle_row = next(
            row for row in rows
            if row["unit_id"] == hero.hero_id and row["building_type"] == "castle"
        )
        assert castle_row["ground_anchor_signed_clearance_tiles"] < 0.0
        assert castle_row["ground_anchor_inside_footprint"] is True
        assert castle_row["ground_anchor_overlap_candidate"] is True
        assert castle_row["intentional_inside_presentation"] is False
        json.dumps(rows)

        hero.is_inside_building = True
        hero.inside_building = fixture.castle
        assert all(row["unit_id"] != hero.hero_id for row in candidate_rows(engine))
    finally:
        hero.x, hero.y, hero.is_inside_building, hero.inside_building = original


def test_unknown_renderer_mode_is_resolved_to_a_canonical_mode(audit_engine):
    engine, _fixture = audit_engine
    building = next(building for building in engine.buildings if _building_key(building) == "temple_dauros")
    row = {
        "building_type": "temple_dauros",
        "building_grid_x": int(building.grid_x),
        "building_grid_y": int(building.grid_y),
        "building_render_mode": "unknown",
    }
    renderer = SimpleNamespace(
        _entities={building.entity_id: SimpleNamespace(_ks_building_mode="unknown")}
    )

    capture._add_building_render_modes(engine, renderer, [row])

    assert row["building_render_mode"] in ALLOWED_RENDER_MODES


def _candidate_template(audit_engine) -> dict:
    engine, _fixture = audit_engine
    rows = candidate_rows(engine)
    assert rows, "real fixture should expose at least one nearby unit/building pair"
    candidate = copy.deepcopy(rows[0])
    candidate["building_render_mode"] = "prefab"
    assert REQUIRED_CANDIDATE_FIELDS <= set(candidate)
    return candidate


def _synthetic_state(
    tmp_path: Path,
    audit_engine,
    *,
    full: bool,
    resolution: tuple[int, int] = EXPECTED_RESOLUTION,
    render_mode: str = "prefab",
) -> dict:
    engine, _fixture = audit_engine
    out_dir = tmp_path / ("full" if full else "single")
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True)
    count = FULL_SHOTS if full else 1
    candidate_csv_rows: list[dict] = []
    outputs: list[dict] = []
    pose_catalog = [
        {
            "index": index + 1,
            "key": pose.key,
            "label": pose.label,
            "yaw_deg": pose.yaw_deg,
            "pitch_deg": pose.pitch_deg,
            "span_tiles": pose.span_tiles,
            "focus_kind": pose.focus_kind,
        }
        for index, pose in enumerate(CAMERA_POSES)
    ]
    template = _candidate_template(audit_engine)
    template["building_render_mode"] = render_mode

    for index in range(1, count + 1):
        tick = index * CAPTURE_EVERY_TICKS
        sim_seconds = tick * FIXED_DT
        minute = int((sim_seconds - 0.001) // 60) + 1
        pose = CAMERA_POSES[(index - 1) % len(CAMERA_POSES)]
        filename = f"shot_{index:04d}_m{minute:02d}_{pose.key}.png"
        path = raw_dir / filename
        # Synthetic bytes are sufficient here: the finalizer's contract is file
        # presence + byte hash. Framebuffer/image decoding belongs to the proof run.
        path.write_bytes(b"WK150 synthetic hash artifact " + str(index).encode("ascii"))
        candidate = copy.deepcopy(template)
        output = {
            "index": index,
            "filename": filename,
            "pose_index": ((index - 1) % len(CAMERA_POSES)) + 1,
            "pose_key": pose.key,
            "pose_label": pose.label,
            "sim_tick": tick,
            "sim_ms": int(round(sim_seconds * 1000)),
            "sim_minute": minute,
            "sim_second": round(sim_seconds % 60.0, 3),
            "seed": SEED,
            "entity_counts": {"buildings": 60, "heroes": 30, "enemies": 0, "peasants": 0, "guards": 0},
            "camera": {"yaw_deg": pose.yaw_deg, "pitch_deg": pose.pitch_deg, "focus_kind": pose.focus_kind},
            "candidates": [candidate],
            "candidate_count": 1,
            "target_candidate": candidate,
            "settle_frames_remaining": 0,
            "resolution": {"width": resolution[0], "height": resolution[1]},
            "sha256": capture._sha256(path),
        }
        outputs.append(output)
        candidate_csv_rows.append(
            {
                "shot_index": index,
                "filename": filename,
                "sim_tick": tick,
                "sim_ms": output["sim_ms"],
                "pose_key": pose.key,
                **candidate,
            }
        )

    summary = validate_fixture(engine, check_initial_positions=False)
    return {
        "mode": "full" if full else "synthetic",
        "seed": SEED,
        "actual_config_seed": SEED,
        "fixed_dt": FIXED_DT,
        "capture_every_ticks": CAPTURE_EVERY_TICKS,
        "target_ticks": FULL_TICKS if full else CAPTURE_EVERY_TICKS,
        "sim_tick": FULL_TICKS if full else CAPTURE_EVERY_TICKS,
        "target_shots": count,
        "outputs": outputs,
        "engine": engine,
        "out_dir": out_dir,
        "raw_dir": raw_dir,
        "manifest_path": out_dir / "manifest.json",
        "candidates_path": out_dir / "candidates.csv",
        "initial_fixture": summary,
        "pose_catalog": pose_catalog,
        "candidate_csv_rows": candidate_csv_rows,
        "target_building_type_counts": {template["building_type"]: count},
    }


def test_full_synthetic_manifest_has_400_hash_valid_cadenced_outputs(tmp_path, audit_engine):
    state = _synthetic_state(tmp_path, audit_engine, full=True)
    capture._finalize_manifest(state)

    manifest = json.loads(state["manifest_path"].read_text(encoding="utf-8"))
    assert manifest["schema_version"] == capture.MANIFEST_SCHEMA
    assert manifest["status"] == "complete"
    assert manifest["mode"] == "full"
    assert manifest["seed"] == manifest["actual_config_seed"] == SEED
    assert manifest["completed_ticks"] == manifest["target_ticks"] == FULL_TICKS
    assert manifest["simulated_seconds"] == pytest.approx(1_200.0)
    assert manifest["completed_shots"] == manifest["target_shots"] == FULL_SHOTS
    assert (
        manifest["observed_resolution"]["width"],
        manifest["observed_resolution"]["height"],
    ) == EXPECTED_RESOLUTION
    metric_contract = manifest["candidate_metric_contract"]
    assert metric_contract["anchor"] == "hero ground-contact point"
    assert metric_contract["building_shape"] == "axis-aligned occupied tile rectangle"
    assert "negative means anchor is inside" in metric_contract["clearance_units"]
    assert "navigation radius" in metric_contract["not_measured"]

    outputs = manifest["outputs"]
    assert [output["index"] for output in outputs] == list(range(1, FULL_SHOTS + 1))
    assert [output["sim_tick"] for output in outputs] == list(
        range(CAPTURE_EVERY_TICKS, FULL_TICKS + 1, CAPTURE_EVERY_TICKS)
    )
    assert [output["sim_ms"] for output in outputs] == list(range(3_000, 1_200_001, 3_000))

    per_minute: dict[int, list[str]] = {}
    for output in outputs:
        per_minute.setdefault(int(output["sim_minute"]), []).append(output["pose_key"])
        path = state["raw_dir"] / output["filename"]
        assert capture._sha256(path) == output["sha256"]
        assert isinstance(output["candidates"], list) and output["candidates"]
        for candidate in output["candidates"]:
            assert REQUIRED_CANDIDATE_FIELDS <= set(candidate)
            assert candidate["building_render_mode"] in ALLOWED_RENDER_MODES
            json.dumps(candidate)

    pose_keys = {pose.key for pose in CAMERA_POSES}
    assert sorted(per_minute) == list(range(1, 21))
    assert all(len(keys) == 20 and set(keys) == pose_keys for keys in per_minute.values())

    with state["candidates_path"].open(newline="", encoding="utf-8") as handle:
        csv_rows = list(csv.DictReader(handle))
    assert len(csv_rows) == FULL_SHOTS
    assert set(csv_rows[0]) == {
        "shot_index", "filename", "sim_tick", "sim_ms", "pose_key",
        *REQUIRED_CANDIDATE_FIELDS,
    }


def test_full_finalizer_rejects_any_noncanonical_run_totals(tmp_path, audit_engine):
    state = _synthetic_state(tmp_path, audit_engine, full=True)
    canonical = {
        "target_ticks": FULL_TICKS,
        "sim_tick": FULL_TICKS,
        "target_shots": FULL_SHOTS,
    }
    bad_values = {
        "target_ticks": FULL_TICKS - CAPTURE_EVERY_TICKS,
        "sim_tick": FULL_TICKS - CAPTURE_EVERY_TICKS,
        "target_shots": FULL_SHOTS - 1,
    }
    for field, bad_value in bad_values.items():
        state.update(canonical)
        state[field] = bad_value
        with pytest.raises(AssertionError, match="24,000|24000|400|full|target"):
            capture._finalize_manifest(state)
    state.update(canonical)


def test_manifest_rejects_uniform_but_wrong_resolution(tmp_path, audit_engine):
    state = _synthetic_state(tmp_path, audit_engine, full=False, resolution=(1280, 720))
    with pytest.raises(AssertionError, match="1536x864|1536.*864|resolution"):
        capture._finalize_manifest(state)


def test_manifest_rejects_unknown_building_render_mode(tmp_path, audit_engine):
    state = _synthetic_state(tmp_path, audit_engine, full=False, render_mode="unknown")
    with pytest.raises(AssertionError, match="render mode|building_render_mode|unknown"):
        capture._finalize_manifest(state)
