"""wk204: units are 3D characters. Timing, heading, fallback and the asset contract."""
from __future__ import annotations

from math import cos, sin
import os
from types import SimpleNamespace as NS

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from game.graphics.unit_model_asset import WORLD_HEIGHT, ModelClip, load_model
from game.graphics.unit_model_presenter import STRIKE_FADE_MS, UnitModelPresenter
from game.sim.render_dto import UnitDTO


# ---- a stand-in model whose rows say which clip is showing --------------------
CLIPS = {
    "idle": ModelClip(0, 10, 2.0, True),
    "walk": ModelClip(100, 20, 0.6, True),
    "attack": ModelClip(200, 41, 1.0, False, 0.5),
    "hurt": ModelClip(300, 11, 0.4, False),
    "dead": ModelClip(400, 31, 1.0, False),
}
IMPACT_ROW = 220


class StubModel:
    name, stride, world_scale, clips = "stub", 1.0, 1.0, CLIPS

    def clip(self, *names):
        return next((CLIPS[n] for n in names if n in CLIPS), CLIPS["idle"])


class StubBatch:
    def __init__(self):
        self.shown = []

    def model(self, name):
        return StubModel()

    def begin(self):
        self.shown = []

    def add(self, name, x, y, z, scale, cy, sy, a, b, mix, flash, opacity, selected, variety):
        self.shown.append(NS(cos=cy, sin=sy, row=a if mix < 0.5 else b, opacity=opacity, x=x))

    def flush(self):
        return len(self.shown)


class Stage:
    """Runs the presenter frame by frame with scripted motion and landed blows."""

    def __init__(self):
        self.travel, self.blow, self.now = 0.0, None, 1000.0
        self.p = UnitModelPresenter(StubBatch())

    def record(self, dto):
        return NS(phase_px=self.travel)

    def landed(self, eid):
        return self.blow

    def frame(self, dto=None, base="idle", ms=16.0, ghost=None):
        self.now += ms
        self.p.begin(self, render_ms=self.now, sim_ms=self.now, clock_s=self.now / 1000.0)
        if ghost is not None:
            self.p.draw_corpse(ghost, 0, 0, 0)
        else:
            self.p.draw(dto, "stub", 0, 0, 0, base)
        return self.p.batch.shown[-1]


def unit(kind="enemy", **kw):
    return UnitDTO(**{**dict(entity_id="u1", kind=kind, x=100.0, y=100.0, facing=1, is_alive=True, hp=10.0,
                             max_hp=10.0, size=18, state_name="", anim_trigger=None, anim_trigger_seq=0), **kw})


@pytest.mark.parametrize("windup_ms", [200, 350, 700])
def test_enemy_blow_connects_when_the_sim_says_it_does(windup_ms):
    s = Stage()
    s.frame(unit())
    start = s.now
    dto = unit(attack_seq=1, attack_windup_seq=1, attack_windup_started_ms=int(start),
               attack_windup_resolve_ms=int(start) + windup_ms)
    rows = []
    while s.now < start + windup_ms:
        shown = s.frame(dto, ms=10.0)
        if s.now - start > STRIKE_FADE_MS + 10.0:
            rows.append(shown.row)
    # After the short blend out of idle the swing only ever moves forward...
    assert all(200 <= r <= IMPACT_ROW for r in rows)
    assert rows == sorted(rows)
    # ...and reaches the contact pose on the tick the damage lands, then follows through.
    assert rows[-1] >= IMPACT_ROW - 1
    s.blow = (1, start + windup_ms, 140.0, 100.0)
    after = [s.frame(unit(attack_seq=1)).row for _ in range(20)]
    assert after[0] >= IMPACT_ROW and max(after) > IMPACT_ROW + 5 and after == sorted(after)


def test_hero_swing_leads_into_the_end_of_the_cooldown():
    s = Stage()
    aim = dict(committed_target_id="e", committed_target_x=140.0, committed_target_y=100.0)
    s.frame(unit("hero", attack_cooldown_remaining_ms=900.0, **aim))
    assert s.frame(unit("hero", attack_cooldown_remaining_ms=880.0, **aim)).row < 100      # still waiting
    for left in range(480, 0, -20):
        shown = s.frame(unit("hero", attack_cooldown_remaining_ms=float(left), **aim), ms=20.0)
    assert IMPACT_ROW - 2 <= shown.row <= IMPACT_ROW


def test_running_depends_on_moving_not_on_the_state_name():
    s = Stage()
    for _ in range(30):
        shown = s.frame(unit(), base="walk")
    assert shown.row < 100, "a blocked unit must stand, not run on the spot"
    for _ in range(30):
        s.travel += 1.5
        shown = s.frame(unit(own_motion_samples=((0, 1.5, 0.0),)), base="idle")
    assert 100 <= shown.row < 120


def test_hurt_never_cancels_a_swing_but_shows_otherwise():
    s = Stage()
    s.frame(unit())
    flinch = [s.frame(unit(anim_trigger="hurt", anim_trigger_seq=1)).row for _ in range(8)]
    assert flinch[-1] >= 300
    start = s.now
    windup = dict(attack_seq=1, attack_windup_seq=1, attack_windup_started_ms=int(start),
                  attack_windup_resolve_ms=int(start) + 350)
    for seq in range(1, 9):         # hit again on every frame of the wind-up
        shown = s.frame(unit(anim_trigger="hurt", anim_trigger_seq=seq, **windup))
    assert 200 <= shown.row < 300


def test_units_turn_to_face_their_target_and_fall_that_way():
    s = Stage()
    aim = dict(committed_target_id="h", committed_target_x=200.0, committed_target_y=100.0)
    for _ in range(40):
        shown = s.frame(unit(**aim))
    assert (shown.cos, shown.sin) == pytest.approx((0.0, 1.0), abs=0.02)       # +x is the unit's own left at yaw 0
    ghost = NS(entity_id="u1", kind="enemy", sprite="stub", facing=-1, born_ms=s.now, life_ms=1700.0)
    fall = [s.frame(ghost=ghost) for _ in range(100)]
    assert all((f.cos, f.sin) == pytest.approx((shown.cos, shown.sin)) for f in fall)
    assert fall[-1].row == 430 and fall[40].opacity == 1.0 and fall[-1].opacity < 0.5


# ---- in the renderer --------------------------------------------------------------
@pytest.fixture(scope="module")
def ursina_app():
    try:
        from panda3d.core import load_prc_file_data

        load_prc_file_data("", "window-type offscreen\naudio-library-name null\n")
        from ursina import Ursina

        app = Ursina()
    except Exception as e:  # pragma: no cover - environment dependent
        pytest.skip(f"Panda3D/Ursina unavailable for offscreen test: {e}")
    yield app
    try:
        app.destroy()
    except Exception:
        pass


def _update(r, dto, tick, blend, fades=None):
    snapshot = NS(hero_dtos=(dto,), enemy_dtos=(), peasant_dtos=(), guard_dtos=(), tax_collector_dto=None,
                  vfx_projectiles=(), world=None)
    r.update(snapshot, tick, sim_blend=blend, active_layer=0, inside_presentation=NS(fades=fades or {}))
    return r._models.batch._pending["warrior"] if r._models is not None else None


def test_renderer_draws_the_body_instead_of_the_sprite(ursina_app, monkeypatch):
    from game.graphics.instanced_unit_renderer import InstancedUnitRenderer

    hero = unit("hero", hero_class="warrior")
    r = InstancedUnitRenderer()
    assert len(_update(r, hero, 1, 0.5)) == 1
    assert r._geom_node_outside.get_instance_count() == 0
    r.destroy()

    monkeypatch.setenv("KINGDOM_UNIT_MODELS", "0")
    r = InstancedUnitRenderer()
    assert _update(r, hero, 1, 0.5) is None
    assert r._geom_node_outside.get_instance_count() == 1
    r.destroy()


def test_body_glides_between_ticks_and_snaps_out_of_a_doorway(ursina_app):
    from game.graphics.instanced_unit_renderer import InstancedUnitRenderer

    def hero(x, **kw):
        return unit("hero", hero_class="warrior", x=x, y=320.0, **kw)

    r = InstancedUnitRenderer()
    _update(r, hero(320.0), 1, 0.0)
    assert _update(r, hero(352.0), 2, 0.5)[0][0] == pytest.approx(10.5)
    assert _update(r, hero(352.0), 2, 0.9)[0][0] == pytest.approx(10.9)
    for tick in (3, 4):
        assert _update(r, hero(352.0, is_inside_building=True, inside_building_center=(352.0, 320.0)), tick, 0.5) == []
    for blend in (0.2, 0.8):
        assert _update(r, hero(384.0), 5, blend)[0][0] == pytest.approx(12.0)
    r.destroy()


def test_overhead_markers_clear_a_tall_boss_but_leave_a_goblin_alone(ursina_app, monkeypatch):
    """Health bar, name and damage numbers all read the same lift."""
    from ursina import camera

    from game.graphics.instanced_unit_renderer import InstancedUnitRenderer

    monkeypatch.setattr(camera, "rotation_x", 40.0)      # the game looks down on the town
    boss = unit(entity_id="boss", enemy_type="demon_overlord", size=32, hp=5, max_hp=10)
    goblin = unit(entity_id="small", enemy_type="goblin", size=18, hp=5, max_hp=10, x=400.0)
    r = InstancedUnitRenderer()
    snapshot = NS(hero_dtos=(), enemy_dtos=(boss, goblin), peasant_dtos=(), guard_dtos=(), tax_collector_dto=None,
                  vfx_projectiles=(), world=None)
    r.update(snapshot, 1, sim_blend=0.5, active_layer=0, inside_presentation=NS(fades={}))
    assert r.head_lifts.get("boss", 0.0) > 0.0
    assert "small" not in r.head_lifts
    r.destroy()


# ---- the art ------------------------------------------------------------------------
def test_characters_are_made_of_real_materials():
    """Each paint names a material, and the shader has a texture tile for every one of them."""
    from game.graphics.unit_model_asset import read_surfaces
    from game.graphics.unit_model_shader import FRAGMENT

    size, rows = read_surfaces()
    tiles = len(rows) // size
    assert len(rows) == tiles * size and f"GRIME = {tiles - 1}.0" in FRAGMENT     # grime is the last tile
    for name in WORLD_HEIGHT:
        model = load_model(name)
        material = model.vertices["surface"][model.indices, 0] & 15
        assert material.max() < tiles - 1
        assert (material == 0).mean() < 0.35, f"{name} is mostly bare plastic: give its paints a material"


def test_every_unit_the_game_can_draw_has_a_height():
    from game.entities.enemy import ENEMY_STATS

    heroes = {"warrior", "ranger", "rogue", "wizard", "cleric"}
    townsfolk = {"guard", "peasant", "peasant_builder", "tax_collector", "herald"}
    assert set(ENEMY_STATS) | heroes | townsfolk <= set(WORLD_HEIGHT)


@pytest.mark.parametrize("name", sorted(WORLD_HEIGHT))
def test_character_file_meets_the_clip_contract(name):
    model = load_model(name)
    assert model is not None, f"assets/models/characters/{name}.glb is missing or unreadable"
    assert model.clips["idle"].loop
    if name != "herald":            # stands at the quest post and never walks or fights
        assert model.clips["walk"].loop and model.stride > 0
        assert not model.clips["dead"].loop and not model.clips["hurt"].loop
    for clip in ("attack", "attack2"):
        if clip in model.clips:
            assert not model.clips[clip].loop and 0.05 < model.clips[clip].impact < 0.95
