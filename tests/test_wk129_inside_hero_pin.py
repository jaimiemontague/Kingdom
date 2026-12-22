"""WK129 no-sweep regression, updated for W2's approved hidden-interior policy.

Inside bodies remain absent after the short door fade. First outside frame
snaps to its legal exit; later ordinary movement still interpolates.
"""
from __future__ import annotations

import os
import struct
from types import SimpleNamespace

import pytest

# Headless: never bring up a real display/audio device.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")


@pytest.fixture(scope="module")
def ursina_app():
    """Offscreen Ursina bootstrap — same pattern as test_mythos_instanced_overlays."""
    try:
        from panda3d.core import load_prc_file_data

        load_prc_file_data("", "window-type offscreen\n")
        load_prc_file_data("", "audio-library-name null\n")
        import ursina  # noqa: F401
        from ursina import Ursina
    except Exception as e:  # pragma: no cover - environment dependent
        pytest.skip(f"Panda3D/Ursina unavailable for offscreen test: {e}")

    try:
        app = Ursina()
    except Exception as e:  # pragma: no cover - environment dependent
        pytest.skip(f"Could not initialise offscreen Ursina: {e}")

    yield app

    try:
        app.destroy()
    except Exception:
        pass


def _hero(x, y, *, inside=False, center=None, state="IDLE"):
    from game.sim.render_dto import UnitDTO

    return UnitDTO(
        entity_id="ranger1",
        kind="hero",
        x=float(x),
        y=float(y),
        facing=1,
        is_alive=True,
        hp=80.0,
        max_hp=100.0,
        size=20,
        state_name=state,
        anim_trigger=None,
        anim_trigger_seq=0,
        hero_class="ranger",
        name="Brina",
        is_inside_building=bool(inside),
        inside_building_center=center,
    )


def _snap(h):
    return SimpleNamespace(
        hero_dtos=(h,),
        enemy_dtos=(),
        peasant_dtos=(),
        guard_dtos=(),
        tax_collector_dto=None,
        vfx_projectiles=(),
        world=None,
    )


def _packed_pos(tex):
    raw = bytes(tex.get_ram_image())
    return struct.unpack_from("ffff", raw, 0)[:3]


# Sim-px coords: guild center 1 tile (32px) from the door — well below the
# 3.0-world-unit snap threshold, i.e. the exact regime the interpolator lerps.
DOOR = (320.0, 320.0)
CENTER = (352.0, 320.0)
EXIT = (384.0, 320.0)
BLENDS = (0.2, 0.5, 0.8)


def _expected_world(px_xy, scale_half):
    from game.graphics.instanced_unit_renderer import HERO_SCALE
    from game.graphics.terrain_height import get_terrain_height, is_initialized
    from game.graphics.ursina_coords import sim_px_to_world_xz

    wx, wz = sim_px_to_world_xz(*px_xy)
    ty = get_terrain_height(wx, wz) if is_initialized() else 0.0
    from game.graphics.unit_ground_anchor import foot_fraction
    from ursina import camera
    lift=HERO_SCALE*foot_fraction('hero','ranger')
    return (wx+camera.up.x*lift,ty+camera.up.y*lift+.025,wz+camera.up.z*lift)


@pytest.mark.parametrize("center", [CENTER, None])
def test_inside_hero_hidden_without_facade_sweep(ursina_app,center):
    from game.graphics.instanced_unit_renderer import InstancedUnitRenderer
    r=InstancedUnitRenderer()
    presentation=SimpleNamespace(fades={})
    for blend in BLENDS:
        r.update(_snap(_hero(*DOOR)),1,sim_blend=blend,active_layer=0,inside_presentation=presentation)
    for tick in range(2,7):
        for blend in BLENDS:
            r.update(_snap(_hero(*CENTER,inside=True,center=center,state="RESTING")),
                     tick,sim_blend=blend,active_layer=0,inside_presentation=presentation)
            assert r._geom_node_inside.get_instance_count()==0
            assert r._geom_node_inside.is_hidden()
            assert r._geom_node_outside.get_instance_count()==0
            assert r._hp_bar_geom_node.get_instance_count()==0
            assert r.label_sources==[]
    r.destroy()


def test_exit_resnaps_cleanly_to_outside_position(ursina_app, monkeypatch):
    monkeypatch.setenv("KINGDOM_UNIT_MODELS", "0")      # reads the billboard buffer; wk204 covers the 3D body
    from game.graphics.instanced_unit_renderer import InstancedUnitRenderer

    r = InstancedUnitRenderer()
    for b in BLENDS:
        r.update(_snap(_hero(*DOOR)), 1, sim_blend=b, active_layer=0, inside_presentation=SimpleNamespace(fades={}))
    for tick in (2, 3, 4):
        for b in BLENDS:
            r.update(
                _snap(_hero(*CENTER, inside=True, center=CENTER)),
                tick,
                sim_blend=b,
                active_layer=0,
                inside_presentation=SimpleNamespace(fades={}),
            )

    # Tick 5: popped out (center + 1 tile). The very first outside frame must
    # pack EXACTLY the exit position — not a lerp from the building anchor.
    expected_exit = _expected_world(EXIT, 0.5)
    for b in BLENDS:
        r.update(_snap(_hero(*EXIT)), 5, sim_blend=b, active_layer=0, inside_presentation=SimpleNamespace(fades={}))
        assert r._geom_node_outside.get_instance_count() == 1
        assert r._geom_node_inside.get_instance_count() == 0
        pos = _packed_pos(r._instance_buffer)
        assert pos == pytest.approx(expected_exit, abs=1e-4), (
            f"blend={b}: exit frame packed at {pos}, expected a clean snap to "
            f"{expected_exit} — exiting lerps from the building anchor"
        )

    # Subsequent ordinary OUTSIDE movement must still interpolate (the pin is
    # scoped to the inside transition; normal smoothing is unchanged).
    moved = (EXIT[0] + 16.0, EXIT[1])  # half a tile — interpolation regime
    r.update(_snap(_hero(*moved)), 6, sim_blend=0.5, active_layer=0, inside_presentation=SimpleNamespace(fades={}))
    pos = _packed_pos(r._instance_buffer)
    lo = _expected_world(EXIT, 0.5)[0]
    hi = _expected_world(moved, 0.5)[0]
    assert lo < pos[0] < hi, (
        "outside movement after an exit must still interpolate between ticks"
    )
