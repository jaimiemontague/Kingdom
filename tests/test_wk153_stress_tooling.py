"""Stress harness evidence must not depend on render batching or hide failed gates."""
import csv
import json
from types import SimpleNamespace
import sys

import pytest

from tools import mythos_fps_soak as soak


def units(n):
    return [SimpleNamespace(is_alive=True) for _ in range(n)]


class Scenario:
    def __init__(self):
        self.refills = []

    def force_spawn_enemies(self, engine, n):
        engine.enemies.extend(units(n))
        self.refills.append((engine.sim._sim_now_ms, "enemy", n))
        return n

    def topup_heroes(self, engine, target):
        n = max(0, target - soak.living_count(engine.heroes))
        engine.heroes.extend(units(n))
        self.refills.append((engine.sim._sim_now_ms, "hero", n))
        return n

    def spawn_heroes(self, engine, n):
        engine.heroes.extend(units(n))

    def _prewarm_building_prefabs(self):
        pass

    def add_buildings(self, engine, target):
        engine.buildings.extend(units(max(0, target - len(engine.buildings))))

    def _active_building_count(self, engine):
        return len(engine.buildings)

    def scenario_counts(self, engine):
        return {"heroes": len(engine.heroes), "enemies": len(engine.enemies),
                "enemies_alive": soak.living_count(engine.enemies), "buildings": len(engine.buildings)}


def fixture_engine(heroes=24, enemies=80):
    engine = SimpleNamespace(heroes=units(heroes), enemies=units(enemies), buildings=units(7),
                             sim=SimpleNamespace(_sim_now_ms=0), paused=False)

    def update(dt, game_state=None):
        if engine.paused:
            return "paused"
        engine.sim._sim_now_ms += round(dt * 1000)
        for population in (engine.heroes, engine.enemies):
            next(unit for unit in population if unit.is_alive).is_alive = False
        return "updated"

    engine.sim.update = update
    return engine


def run_frames(frame_deltas):
    engine, scenario = fixture_engine(), Scenario()
    state = soak.install_stress_replenishment(engine, scenario)
    accumulated_ms = 0
    for frame_ms in frame_deltas:
        accumulated_ms += frame_ms
        while accumulated_ms >= 50:
            engine.sim.update(.05)
            accumulated_ms -= 50
    return engine, scenario.refills, state


def test_replenishment_is_identical_across_render_batch_sizes():
    single = run_frames([50] * 100)
    batched = run_frames([200] * 25)
    irregular = run_frames([10, 20, 70, 100] * 25)
    assert single[1:] == batched[1:] == irregular[1:]
    assert single[2]["steps"] == 100 and single[2]["refills"] == 10
    assert single[2]["last_refill_sim_ms"] == 5000
    assert single[1] == [(t, kind, 10) for t in range(500, 5001, 500) for kind in ("enemy", "hero")]
    for engine, _, _ in (single, batched, irregular):
        assert soak.living_count(engine.heroes) == 24
        assert soak.living_count(engine.enemies) == 80


def test_pause_does_not_refill_and_natural_surplus_is_preserved():
    engine, scenario = fixture_engine(28, 88), Scenario()
    state = soak.install_stress_replenishment(engine, scenario)
    engine.paused = True
    for _ in range(20):
        assert engine.sim.update(.05) == "paused"
    assert state["steps"] == state["refills"] == 0 and not scenario.refills
    engine.paused = False
    # No attrition; a natural surplus must not be trimmed by a refill.
    engine.sim._sim_now_ms = 500
    engine.sim.update(.05)
    assert soak.living_count(engine.heroes) == 27 and soak.living_count(engine.enemies) == 87
    assert scenario.refills == [(550, "enemy", 0), (550, "hero", 0)]


def test_initial_targets_include_starters_and_never_trim_units():
    engine, scenario = fixture_engine(4, 3), Scenario()
    counts = soak.build_stress_scenario(engine, scenario)
    assert counts == {"heroes": 24, "enemies": 80, "enemies_alive": 80, "buildings": 24}
    assert scenario.refills == [(0, "enemy", 77)]
    with pytest.raises(RuntimeError, match="refusing to trim"):
        soak.build_stress_scenario(fixture_engine(25, 80), scenario)


def valid_resources():
    return {
        "renderer": {"particles_live": 23, "particle_slots": 90, "particle_births_this_frame": 4,
                     "ghosts_live": 2, "numbers_live": 3, "decals_live": 0, "gpu_nodes": 19,
                     "tracked_units": 104, "building_emitters": 4, "building_roof_cache": 24,
                     "missed_event_sequences": 0},
        "legacy_vfx": {"projectiles_live": 2, "projectile_capacity": 256,
                       "impact_outbox_size": 0, "impact_outbox_capacity": 128,
                       "pygame_particles_live": 0},
        "ring_retention_evictions": 9999,
    }


def write_csv(path):
    rows = [dict(wall_ts=t, fps_ema=60, shot=0, sim_ms=t * 1000, paused=0,
                 castle_protected=1, castle_hp=1,
                 resource_diagnostics=json.dumps(valid_resources())) for t in range(60, 181, 2)]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


@pytest.mark.parametrize("log,passed", [
    ("[fps-probe-window 60:180] frames=7200 p10_fps=40.0", True),
    ("[fps-probe-window 60:180] frames=7200 p10_fps=39.9", False),
    ("[fps-probe-window 60:180] frames=7200 p10_fps=nan", False),
    ("[fps-probe-window 60:180] frames=0 p10_fps=60.0", False),
    ("[fps-probe-window 50:180] frames=7200 p10_fps=60.0", False),
    ("[fps-probe-window 60:180] no samples in window", False),
    (None, False),
])
def test_raw_frame_gate_cannot_hide_behind_passing_ema(tmp_path, log, passed):
    path = tmp_path / "soak.csv"
    write_csv(path)
    result = soak.compute_verdict(path, 1, 3, raw_probe_log=log, require_resources=True)
    assert result["fps_pass"] and result["live_pass"] and result["resource_pass"]
    assert result["gate_pass"] is passed and result["raw_frame_pass"] is passed
    if not passed:
        assert result["errors"]


def test_resource_overflow_loss_missing_or_legacy_particles_fail():
    assert soak.resource_sample_errors(valid_resources()) == []  # ring eviction != loss
    for key, value in (("particles_live", 2049), ("gpu_nodes", 20), ("missed_event_sequences", 1)):
        sample = valid_resources()
        sample["renderer"][key] = value
        assert soak.resource_sample_errors(sample)
    sample = valid_resources()
    sample["legacy_vfx"]["pygame_particles_live"] = 1
    assert soak.resource_sample_errors(sample)
    assert soak.resource_sample_errors({})


def test_sample_diagnostics_reports_actual_step_and_population_categories():
    sample = valid_resources()
    engine = SimpleNamespace(
        _FIXED_SIM_DT=.05, _mythos_replenishment={"steps": 10, "refills": 1},
        buildings=[SimpleNamespace(is_poi=False), SimpleNamespace(is_poi=True),
                   SimpleNamespace(is_poi=False, is_lair=True)],
        vfx_system=SimpleNamespace(presentation_diagnostics=lambda: sample["legacy_vfx"]),
        _combat_presentation=SimpleNamespace(retention_evictions=9999),
    )
    app = SimpleNamespace(renderer=SimpleNamespace(
        _combat_vfx=SimpleNamespace(presentation_diagnostics=lambda: sample["renderer"])))
    result = soak.sample_stress_diagnostics(app, engine)
    assert result["sim_step_ms"] == 50
    assert (result["active_buildings"], result["poi_buildings"], result["lair_buildings"]) == (1, 1, 1)
    assert result["replenishment"] == engine._mythos_replenishment
    assert result["replenishment"] is not engine._mythos_replenishment
    assert json.loads(json.dumps(result)) == result


@pytest.mark.parametrize("p10,expected_exit", [(39.9, 1), (40, 0)])
def test_main_exit_includes_raw_gate_and_pins_child_seed(tmp_path, monkeypatch, p10, expected_exit):
    monkeypatch.setattr(soak, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(soak, "TMP_DIR", tmp_path / "tmp")
    monkeypatch.setattr(soak, "SHOT_ROOT", tmp_path / "shots")
    monkeypatch.setenv("SIM_SEED", "99")
    monkeypatch.setattr(sys, "argv", ["soak", "--stress-smoke", "--seed", "11"])

    def fake_process(cmd, *, env, **kwargs):
        assert env["SIM_SEED"] == "11" and env["DETERMINISTIC_SIM"] == "1"
        assert env["PYTHONHASHSEED"] == "0" and env["KINGDOM_FAST_DT_SCALING"] == "0"
        write_csv(tmp_path / "tmp/soak_out_fast_maximized.csv")
        return SimpleNamespace(stdout=[f"[fps-probe-window 60:180] frames=7200 p10_fps={p10}\n"], wait=lambda: 0)

    monkeypatch.setattr(soak.subprocess, "Popen", fake_process)
    assert soak.main() == expected_exit
    assert soak.os.environ["SIM_SEED"] == "99"
