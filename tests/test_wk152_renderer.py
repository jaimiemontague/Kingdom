"""W0 renderer behavior: fog parity, facing, pause, visibility and live VFX data."""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
import struct

import pytest

from game.sim.render_dto import UnitDTO


def _unit(entity_id="unit", kind="enemy", **changes):
    values = dict(
        entity_id=entity_id, kind=kind, x=100.0, y=100.0, facing=1,
        is_alive=True, hp=100.0, max_hp=100.0, size=18, state_name="MOVING",
        anim_trigger=None, anim_trigger_seq=0,
    )
    values.update(changes)
    return UnitDTO(**values)


@pytest.mark.parametrize("alpha", [-5, 0, 64, 128, 255, 300])
def test_fog_rgba_is_exact_with_asymmetric_rows_and_unknown_values(alpha):
    from game.graphics.ursina_fog_overlay import write_fog_rgba
    from game.world import Visibility

    rows = [[0, 1, 2, -1, 9], [2, 2, 1, 0, 2], [1, 0, 2, 1, 0]]
    colors = {
        int(Visibility.VISIBLE): bytes((0, 0, 0, 0)),
        int(Visibility.SEEN): bytes((51, 51, 58, max(0, min(255, alpha)))),
    }
    expected = b"".join(
        colors.get(value, bytes((51, 51, 58, 255)))
        for row in reversed(rows) for value in row
    )
    output = bytearray(len(expected))
    write_fog_rgba(output, rows, 5, 3, alpha)
    assert bytes(output) == expected
    rows[0][0] = Visibility.VISIBLE
    write_fog_rgba(output, rows, 5, 3, alpha)
    assert output[-20:-16] == bytes(4), "reused buffers must not retain old fog"


@pytest.mark.parametrize("building", [
    "temple_agrela", "temple_dauros", "temple_fervus", "temple_krypta",
    "temple_krolm", "temple_helia", "temple_lunord", "palace",
])
def test_deity_temples_and_palace_resolve_existing_3d_prefabs(building, monkeypatch):
    from game.graphics.ursina_prefabs import _resolve_prefab_path

    monkeypatch.delenv("KINGDOM_URSINA_PREFAB_TEST", raising=False)
    path = _resolve_prefab_path(building, SimpleNamespace(is_lair=False))
    assert path is not None and path.is_file()
    assert path.name == ("castle_v1.json" if building == "palace" else "temple_v1.json")


def test_both_renderers_face_targets_and_ignore_jitter_but_accumulate_slow_motion():
    from game.graphics.instanced_unit_renderer import InstancedUnitRenderer
    from game.graphics.ursina_units_anim import facing_from_dto

    instanced = object.__new__(InstancedUnitRenderer)
    instanced._facing_by_id = {}
    legacy = SimpleNamespace(_unit_facing_state={})
    sequence = [
        (_unit(target_x=80), -1),
        (_unit(x=100.2), -1),
        (_unit(x=100.4), -1),
        (_unit(x=100.7), 1),
        (_unit(x=100.6), 1),
        (_unit(x=100.6, target_x=80), -1),
    ]
    for dto, expected in sequence:
        assert instanced._facing_for_dto(dto) == expected
        assert facing_from_dto(legacy, dto) == expected


def test_live_animation_freezes_on_speed_and_menu_pause_without_resume_jump(monkeypatch):
    import config
    from game.graphics import ursina_units_anim as anim

    monkeypatch.setattr(config, "DETERMINISTIC_SIM", False)
    monkeypatch.setattr(anim, "_live_clock_wall", None)
    monkeypatch.setattr(anim, "_live_clock_value", 0.0)
    monkeypatch.setattr(anim, "_live_clock_paused", False)
    wall = [10.0]
    speed = [1.0]
    monkeypatch.setattr(anim.time, "perf_counter", lambda: wall[0])
    monkeypatch.setattr(anim, "get_time_multiplier", lambda: speed[0])
    assert anim.anim_clock_seconds(0) == 10.0
    wall[0] = 11.0
    assert anim.anim_clock_seconds(1) == 11.0
    speed[0] = 0.0
    wall[0] = 20.0
    assert anim.anim_clock_seconds(1) == 11.0
    wall[0] = 60.0
    speed[0] = 1.0
    assert anim.anim_clock_seconds(1) == 11.0
    wall[0] = 61.0
    assert anim.anim_clock_seconds(2) == 12.0
    wall[0] = 70.0
    assert anim.anim_clock_seconds(2, paused=True) == 12.0
    wall[0] = 90.0
    assert anim.anim_clock_seconds(2) == 12.0


def test_compact_health_bars_preserve_heroes_bosses_selection_and_recent_damage(monkeypatch):
    from game.graphics.unit_health_bar_policy import UnitHealthBarPolicy

    monkeypatch.delenv("KINGDOM_SHOW_FULL_HEALTH_BARS", raising=False)
    policy = UnitHealthBarPolicy()
    healthy = _unit()
    assert not policy.visible(healthy, 0)
    assert policy.visible(replace(healthy, hp=60), 1)
    assert policy.visible(healthy, 2)
    assert not policy.visible(healthy, 2.6)
    assert policy.visible(_unit("hero", "hero"), 3)
    assert policy.visible(_unit("boss", enemy_type="goblin_warchief"), 3)
    assert policy.visible(healthy, 3, selected_id=healthy.entity_id)
    assert not policy.visible(replace(healthy, hp=0), 3, selected_id=healthy.entity_id)
    policy.prune(set())
    assert policy._state == {}
    monkeypatch.setenv("KINGDOM_SHOW_FULL_HEALTH_BARS", "1")
    assert UnitHealthBarPolicy().visible(healthy, 10)


def test_ursina_disables_particles_but_preserves_projectiles_and_rubble():
    from game.graphics.vfx import VFXSystem

    vfx = VFXSystem()
    hit = {"type": "hero_attack", "x": 30, "y": 40}
    vfx.on_event(hit)
    assert vfx._particles
    vfx.set_world_particles_enabled(False)
    assert not vfx._particles
    for event_type in ("hero_attack", "enemy_killed", "lair_cleared", "hero_heal"):
        vfx.on_event(dict(hit, type=event_type))
    assert not vfx._particles
    vfx.on_event(dict(hit, type="building_destroyed", building_type="house", w=32, h=32))
    assert len(vfx._debris) == 1
    vfx.on_event({
        "type": "ranged_projectile", "from_x": 0, "from_y": 0,
        "to_x": 100, "to_y": 0,
    })
    assert len(vfx.get_active_projectiles()) == 1
    vfx.update(0.1)
    assert 0 < vfx.get_active_projectiles()[0].progress < 1
    vfx.update(1.0)
    assert not vfx.get_active_projectiles()
    vfx.set_world_particles_enabled(True)
    vfx.on_event(hit)
    assert vfx._particles


class _Buffer:
    def __init__(self):
        self.data = bytearray(65536)

    def modify_ram_image(self):
        return self.data

    def reload(self):
        pass


def test_arrow_sprite_tip_points_right_before_directional_mirroring(monkeypatch):
    from game.graphics import vfx

    monkeypatch.setattr(vfx, "_PROJ_BILLBOARD_CACHE", None)
    surface = vfx.get_projectile_billboard_surface()
    height = [sum(surface.get_at((x, y)).a > 0 for y in range(32)) for x in range(32)]
    assert 0 < height[30] < height[24] > height[15] > 0, "a head that narrows to the right, wider than the shaft"


class _Node:
    def set_instance_count(self, count):
        self.count = count

    def show(self):
        self.hidden = False

    def hide(self):
        self.hidden = True


def test_instanced_worker_and_arrow_uvs_follow_direction_and_bar_policy(monkeypatch):
    import config
    from game.graphics import instanced_unit_renderer as mod
    from game.graphics.unit_health_bar_policy import UnitHealthBarPolicy

    monkeypatch.setattr(config, "DETERMINISTIC_SIM", True)
    monkeypatch.delenv("KINGDOM_SHOW_FULL_HEALTH_BARS", raising=False)
    monkeypatch.setattr(mod, "_terrain_height_ok", lambda: False)
    monkeypatch.setattr(mod.InstancedUnitRenderer, "_ensure_initialized", lambda self: None)
    monkeypatch.setattr(mod.InstancedUnitRenderer, "_resolve_unit_anim_clip_frame", lambda *args: ("idle", 0))
    monkeypatch.setattr(mod.WorkerSpriteLibrary, "clips_for", lambda *args, **kwargs: {})
    renderer = object.__new__(mod.InstancedUnitRenderer)
    renderer._atlas_builder = SimpleNamespace(lookup_uv=lambda *args: (0.1, 0.2, 0.05, 0.05))
    renderer._instance_buffer = _Buffer()
    renderer._instance_buffer_inside = _Buffer()
    renderer._hp_bar_buffer = _Buffer()
    renderer._geom = object()
    renderer._geom_node_outside = _Node()
    renderer._geom_node_inside = _Node()
    renderer._hp_bar_geom_node = _Node()
    renderer._shadow_geom_node = None
    renderer._unit_anim_state = {}
    renderer._interp_pos_by_id = {}
    renderer._facing_by_id = {}
    renderer._inside_ids = set()
    renderer._hp_bar_policy = UnitHealthBarPolicy()
    renderer._overflow_logged = False
    peasants = (_unit("p", "peasant", target_x=70),)
    guards = (_unit("g", "guard", target_x=70, hp=50),)
    tc = _unit("tc", "tax_collector", target_x=70)
    arrow = SimpleNamespace(x=100, y=100, from_x=120, to_x=80, kind="arrow")
    snapshot = SimpleNamespace(
        world=None, hero_dtos=(), enemy_dtos=(), peasant_dtos=peasants,
        guard_dtos=guards, tax_collector_dto=tc, vfx_projectiles=(arrow,),
    )
    renderer.update(snapshot, 1)
    assert renderer._geom_node_outside.count == 4
    assert renderer._hp_bar_geom_node.count == 1, "only the wounded guard needs a bar"
    for index in range(4):
        uv = struct.unpack_from("ffff", renderer._instance_buffer.data, index * 48 + 16)
        assert uv == pytest.approx((0.15, 0.2, -0.05, 0.05))
    arrow_data = struct.unpack_from("ffff", renderer._instance_buffer.data, 3 * 48)
    assert abs(arrow_data[3]) == pytest.approx(0.15)
