"""W0 QA tools must reject misleading seeds, captures and idle performance runs."""
from __future__ import annotations

import ast
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from tools import determinism_guard as guard
from tools import mythos_fps_soak as soak
from tools import qa_smoke

ROOT = Path(__file__).resolve().parents[1]


def test_profile_seed_overrides_parent_before_child_import(monkeypatch):
    monkeypatch.setenv("SIM_SEED", "999")
    monkeypatch.setenv("DETERMINISTIC_SIM", "0")
    seen = {}

    def run(cmd, **kwargs):
        seen.update(kwargs)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(qa_smoke.subprocess, "run", run)
    assert qa_smoke._run_profile(["--seed", "17", "--seconds", "1"], title="seed") == 0
    assert seen["env"]["SIM_SEED"] == "17"
    assert seen["env"]["DETERMINISTIC_SIM"] == "1"
    assert os.environ["SIM_SEED"] == "999"


@pytest.mark.parametrize("declared,requested,expected", [(7, 7, 0), (7, 9, 1)])
def test_observe_cli_rejects_seed_mismatch_before_running(declared, requested, expected):
    env = dict(os.environ, SIM_SEED=str(declared), PYTHON_DOTENV_DISABLED="1",
               SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    run = subprocess.run(
        [sys.executable, str(ROOT / "tools/observe_sync.py"), "--seed", str(requested),
         "--seconds", "0.1", "--heroes", "1", "--no-enemies"],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=60,
    )
    assert run.returncode == expected, run.stdout + run.stderr
    if expected:
        assert "disagrees with --seed" in run.stderr
        assert "[observe] No duplicate" not in run.stdout
    else:
        assert f"[observe] deterministic seed={requested}" in run.stdout


@pytest.mark.parametrize("source", [
    "import random as r\nr.choices([1], k=1)",
    "from random import sample as pick\npick([1], 1)",
    "from random import gauss\ngauss(0, 1)",
    "import random\nrandom.Random(123)",
    "from uuid import uuid4 as new_id\nnew_id()",
    "import numpy as np\nnp.random.default_rng(123)",
    "from numpy.random import choice as choose\nchoose([1])",
])
def test_guard_covers_new_rng_aliases(tmp_path, source):
    path = tmp_path / "simulation.py"
    path.write_text(source, encoding="utf-8")
    assert [f["kind"] for f in guard.scan_file(path)] == ["global_rng"]


def test_guard_scans_world_engine_and_facades():
    paths = {p.relative_to(ROOT).as_posix() for p in guard.DEFAULT_SCAN_DIRS}
    assert {"game/sim_engine.py", "game/world.py", "game/worldgen.py", "game/engine_facades"} <= paths


def test_presentation_clock_exception_is_exact_and_does_not_allow_rng(tmp_path, monkeypatch):
    monkeypatch.setattr(guard, "PROJECT_ROOT", tmp_path)
    folder = tmp_path / "game/engine_facades"
    folder.mkdir(parents=True)
    path = folder / "render_coordinator.py"
    path.write_text(
        "import pygame, random\nclass EngineRenderCoordinator:\n"
        "    def render_perf_overlay(self):\n        pygame.time.get_ticks()\n        random.Random()\n"
        "    def update_simulation(self):\n        pygame.time.get_ticks()\n", encoding="utf-8",
    )
    findings = guard.scan_file(path)
    assert sorted(f["kind"] for f in findings) == ["global_rng", "wall_clock_time"]
    other = folder / "lifecycle.py"
    other.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    assert len(guard.scan_file(other)) == 3


def test_screenshot_filename_clock_exception_is_function_specific(tmp_path, monkeypatch):
    monkeypatch.setattr(guard, "PROJECT_ROOT", tmp_path)
    folder = tmp_path / "game/engine_facades"
    folder.mkdir(parents=True)
    path = folder / "camera_display.py"
    path.write_text(
        "from datetime import datetime\nclass EngineCameraDisplay:\n"
        "    def capture_screenshot(self):\n        datetime.now()\n"
        "    def tick(self):\n        datetime.now()\n", encoding="utf-8",
    )
    assert len(guard.scan_file(path)) == 1


def _capture_engine():
    import pygame
    return SimpleNamespace(
        paused=True, zoom=1.0, screen=pygame.Surface((20, 20)),
        update=lambda dt: None, render=lambda: None,
    )


@pytest.mark.parametrize("stage", ["update", "apply", "render"])
def test_capture_failure_is_not_written_as_success(tmp_path, monkeypatch, stage):
    from tools import capture_screenshots as capture
    from tools.screenshot_scenarios import Shot
    engine = _capture_engine()

    def fail(*args):
        raise RuntimeError(f"failed {stage}")

    shot = Shot("proof.png", "proof", 0, 0, apply=fail if stage == "apply" else None)
    if stage != "apply":
        setattr(engine, stage, fail)
    monkeypatch.setattr(capture, "GameEngine", lambda: engine)
    monkeypatch.setattr(capture, "BasicAI", lambda **kwargs: None)
    monkeypatch.setattr(capture, "_configure_engine_surface", lambda *args: None)
    monkeypatch.setattr(capture, "get_scenario", lambda *args, **kwargs: [shot])
    monkeypatch.setattr(sys, "argv", ["capture", "--scenario", "ui_panels", "--out", str(tmp_path), "--ticks", "1"])
    assert capture.main() == 1
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "failed"
    assert manifest["outputs"] == []
    assert manifest["errors"][0]["error"] == f"RuntimeError: failed {stage}"
    assert not (tmp_path / "proof.png").exists()
    assert engine.paused is True


def test_capture_registry_preserves_aliases_and_rejects_unknown_before_boot(monkeypatch, tmp_path):
    from tools import capture_screenshots as capture
    from tools import screenshot_scenarios as scenarios
    assert scenarios.resolve_scenario("v1.3_after") is scenarios.scenario_ui_polish_after
    assert scenarios.resolve_scenario("ui_audio_blacksmith") is scenarios.scenario_ui_audio_blacksmith
    assert scenarios.resolve_scenario("quest_chain_live_ashwing") is scenarios.scenario_quest_chain_live_ashwing
    monkeypatch.setattr(capture, "GameEngine", lambda: pytest.fail("Unknown scenario booted game"))
    monkeypatch.setattr(sys, "argv", ["capture", "--scenario", "typo", "--out", str(tmp_path / "out")])
    with pytest.raises(ValueError, match="Unknown scenario: typo"):
        capture.main()
    assert not (tmp_path / "out").exists()


class _Castle:
    building_type = SimpleNamespace(value="castle")

    def __init__(self):
        self.hp = 5
        self.damage_calls = 0

    def take_damage(self, amount):
        self.hp -= amount
        self.damage_calls += 1
        self.last_damage_time_ms = 9000
        return self.hp <= 0


def test_stress_protection_preserves_damage_path_and_other_castles():
    fixture, real = _Castle(), _Castle()
    engine = SimpleNamespace(buildings=[fixture])
    assert soak.protect_stress_castle(engine) is fixture
    assert fixture.take_damage(100) is False
    assert fixture.hp == 1
    assert fixture.damage_calls == 1 and fixture.last_damage_time_ms == 9000
    assert engine._mythos_protected_castle is fixture
    assert real.take_damage(100) is True and real.hp < 0


def _write_soak(path, *, change=None, missing=None):
    rows = [dict(wall_ts=t, fps_ema=60, shot=0, sim_ms=t * 1000,
                 paused=0, castle_protected=1, castle_hp=1) for t in range(60, 181, 2)]
    if change:
        for row in rows:
            row.update(change)
    if missing:
        for row in rows:
            row.pop(missing)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


@pytest.mark.parametrize("change,missing", [
    ({"paused": 1}, None), ({"sim_ms": 7000}, None),
    ({"castle_protected": 0}, None), ({"castle_hp": 0}, None),
    ({"fps_ema": 39}, None), ({"fps_ema": "nan"}, None),
    (None, "sim_ms"),
])
def test_stress_gate_rejects_invalid_or_idle_workload(tmp_path, change, missing):
    path = tmp_path / "soak.csv"
    _write_soak(path, change=change, missing=missing)
    result = soak.compute_verdict(path, 1, 3)
    assert not result["gate_pass"]


def test_stress_gate_names_ema_and_requires_full_window(tmp_path):
    path = tmp_path / "soak.csv"
    _write_soak(path)
    verdict = soak.compute_verdict(path, 1, 3, raw_probe_log=
        "[fps-probe-window 60:180] frames=7200 p10_fps=60.0")
    assert verdict["gate_pass"] and verdict["live_pass"]
    assert verdict["metric"] == "sampled_fps_ema"
    assert verdict["p10"] == 60
    assert not soak.compute_verdict(path, 1, 4)["gate_pass"]


def test_generated_stress_patch_compiles_and_smoke_preset_dry_run(tmp_path, monkeypatch):
    monkeypatch.setattr(soak, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(soak, "TMP_DIR", tmp_path / "tmp")
    monkeypatch.setattr(soak, "SHOT_ROOT", tmp_path / "shots")
    monkeypatch.setattr(sys, "argv", ["soak", "--stress-smoke", "--dry-run", "--label", "proof"])
    assert soak.main() == 0
    patch = next((tmp_path / "tmp").glob("_soak_patch_*.py"))
    tree = ast.parse(patch.read_text(encoding="utf-8"))
    compile(tree, str(patch), "exec")
    assignments = {node.targets[0].id: ast.literal_eval(node.value) for node in tree.body
                   if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
    assert assignments["_WIN_START_S"] == 60 and assignments["_WIN_END_S"] == 180
    assert assignments["_MINUTES"] == 3 and assignments["_ENEMIES"] == 80
