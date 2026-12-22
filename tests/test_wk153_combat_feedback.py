"""W1 focused expectations; prepared during W0 freeze, run only after release."""
from dataclasses import FrozenInstanceError, replace
from types import MappingProxyType, SimpleNamespace as NS

import pytest

from game.graphics.combat_feedback import (
    CombatFeedback, ENEMY_CORPSE_MS, MAX_GHOSTS, MAX_NUMBERS, MAX_PARTICLE_BIRTHS, MAX_DECALS, MAX_PARTICLES,
)
from game.graphics.projectile_presentation import projectile_pose, windup_frame
from game.graphics.vfx import VFXSystem


class World:
    width = height = 32

    def __init__(self):
        self.visibility = [[2] * self.width for _ in range(self.height)]

def unit(eid="target", hp=100, **kwargs):
    values = dict(entity_id=eid, kind="hero", x=96, y=96, is_alive=True,
                  hp=hp, max_hp=100, layer=0, is_inside_building=False,
                  anim_trigger=None, anim_trigger_seq=0)
    values.update(kwargs)
    return NS(**values)


def event(seq, kind="hero_attack", time=1000, **kwargs):
    visible = kwargs.pop("visible_at_emit", True)
    return NS(seq=seq, type=kind, time_ms=time, visible_at_emit=visible,
              payload=MappingProxyType(dict(x=96, y=96, layer=0, **kwargs)))


def tick(state, now, events=(), units=(), *, world=None, layer=0, buildings=(), session=1):
    world = world or state._world or World()
    snapshot = NS(world=world, hero_dtos=units, enemy_dtos=(), peasant_dtos=(), guard_dtos=(),
                  tax_collector_dto=None, building_dtos=buildings, sim_time_ms=now)
    frame = NS(render_time_ms=now, presentation_events=events, presentation_session_id=session)
    state.update(snapshot, frame, active_layer=layer)
    return snapshot, frame


def test_many_ticks_then_repeated_frame_counts_actual_damage_once():
    state = CombatFeedback()
    tick(state, 900, units=(unit(),))
    hits = (event(1, target_id="target", damage=500, applied_damage=7),
            event(2, time=1050, target_id="target", damage=500, applied_damage=9))
    snapshot, frame = tick(state, 1060, hits, (unit(hp=84),))
    assert len(state.numbers) == 1 and state.numbers[0].amount == 16
    state.update(snapshot, frame)
    assert len(state.numbers) == 1 and state.numbers[0].amount == 16
    assert state.bursts == []


def test_damage_heal_same_window_net_fallback_does_not_duplicate():
    state = CombatFeedback()
    tick(state, 900, units=(unit(hp=70),))
    events = (event(1, target_id="target", applied_damage=20),
              event(2, "hero_heal", target_id="target", amount=40, applied_heal=8))
    tick(state, 1050, events, (unit(hp=58),))
    assert [(n.kind, n.amount) for n in state.numbers] == [("damage", 20), ("heal", 8)]


def test_first_observation_max_hp_visibility_and_removal_never_make_numbers_or_ghosts():
    state = CombatFeedback()
    world = World()
    tick(state, 0, units=(unit(hp=70),), world=world)
    tick(state, 50, units=(unit(hp=90, max_hp=120),))
    world.visibility[3][3] = 1
    tick(state, 100, units=(unit(hp=40, max_hp=120),))
    world.visibility[3][3] = 2
    tick(state, 150, units=(unit(hp=20, max_hp=120),))
    tick(state, 200)
    assert state.numbers == state.ghosts == []


def test_hp_fallback_reports_only_unannotated_remainder():
    state = CombatFeedback()
    tick(state, 900, units=(unit(),))
    tick(state, 1050, (event(1, target_id="target", applied_damage=7),), (unit(hp=89),))
    assert sum(n.amount for n in state.numbers) == 11


def test_deadline_age_pause_and_late_delivery():
    state = CombatFeedback()
    death = event(1, "enemy_died", enemy_id="e", enemy_type="goblin")
    tick(state, 1100, (death,))
    assert len(state.ghosts) == 1
    for _ in range(50):
        tick(state, 1100, (death,))
    assert len(state.ghosts) == 1
    tick(state, 1000 + ENEMY_CORPSE_MS, (death,))
    assert state.ghosts == []
    tick(state, 1100 + ENEMY_CORPSE_MS, (event(2, "enemy_died", enemy_id="late", enemy_type="goblin"),))
    assert state.ghosts == []


@pytest.mark.parametrize("visible,layer,inside", [(False, 0, False), (True, 1, False), (True, 0, True)])
def test_death_birth_fails_closed(visible, layer, inside):
    state = CombatFeedback()
    e = event(1, "hero_died", visible_at_emit=visible, hero_id="h", is_inside_building=inside)
    e.payload = MappingProxyType({**e.payload, "layer": layer})
    tick(state, 1001, (e,))
    assert state.ghosts == []
    # Seeing the tile/changing layer later cannot replay the consumed birth.
    tick(state, 1100, (e,), layer=layer)
    assert state.ghosts == []


def test_reward_is_not_death_and_new_session_clears_feedback():
    state = CombatFeedback()
    tick(state, 1001, (event(1, "enemy_killed", gold=12),))
    assert state.ghosts == [] and state.bursts == []
    assert state.numbers[0].amount == 12
    tick(state, 1001, session=2)
    assert state.numbers == state.ghosts == []


def test_caps_hold_under_overload_without_mutating_input():
    state = CombatFeedback()
    events = tuple(event(i + 1, "hero_died", hero_id=f"h{i}", hero_class="warrior") for i in range(80))
    tick(state, 1001, events)
    assert len(state.ghosts) == MAX_GHOSTS
    assert sum(b.count for b in state.bursts) <= MAX_PARTICLE_BIRTHS
    hits = tuple(event(100 + i, target_id=f"e{i}", applied_damage=1) for i in range(100))
    tick(state, 1002, hits)
    assert len(state.numbers) == MAX_NUMBERS
    assert sum(b.count for b in state.bursts) <= MAX_PARTICLE_BIRTHS
    assert events[0].payload["hero_id"] == "h0"


def test_boss_locked_geometry_clear_even_when_hidden_and_expire_without_resolve():
    state = CombatFeedback()
    tell = event(1, "boss_ability_telegraphed", boss_id="boss", ability_id="cone", shape="cone",
                 direction=(0, -1), range_tiles=4, angle_degrees=60, resolve_at_ms=1700)
    tick(state, 1050, (tell,))
    assert len(state.decals) == 1
    assert (state.decals[0].dx, state.decals[0].dy, state.decals[0].radius_px) == (0, -1, 128)
    tick(state, 1100, (tell, event(2, "boss_defeated", boss_id="boss", visible_at_emit=False)))
    assert state.decals == []
    tell.seq = 3
    tick(state, 1200, (tell,))
    tick(state, 1700)
    assert state.decals == []


def test_building_threshold_uses_hp_ratio_and_pause_does_not_emit_again():
    state = CombatFeedback()
    building = NS(entity_id="b", hp=24, max_hp=100, is_constructed=True,
                  center_x=96, center_y=96, width=64, height=64, is_damaged=False)
    tick(state, 1000, buildings=(building,))
    assert {b.kind for b in state.bursts} == {"smoke", "fire"}
    tick(state, 1000, buildings=(building,))
    assert state.bursts == []
    building.hp = 50
    tick(state, 1200, buildings=(building,))
    assert state.bursts == []


def test_ranged_actual_hit_flashes_without_launch_burst():
    state = CombatFeedback()
    tick(state, 1050, (event(1, target_id="target", applied_damage=10, is_ranged=True),))
    assert state.flash("target") > 0
    assert state.bursts == []
    tick(state, 1300, (event(2, "projectile_impact", time=1290, projectile_kind="arrow"),))
    assert len(state.bursts) == 1


def test_numbers_toggle_does_not_disable_other_event_consumers():
    state = CombatFeedback(numbers=False)
    tick(state, 1050, (event(1, target_id="target", applied_damage=10),))
    assert state.numbers == []
    assert state.flash("target") > 0 and state.bursts


def test_projectile_snapshot_is_frozen_and_expiry_is_once_between_frames():
    vfx = VFXSystem()
    vfx.set_world_particles_enabled(False)
    vfx.on_event(dict(type="ranged_projectile", from_x=10, from_y=20, to_x=90, to_y=20,
                      time_ms=1000, layer=1, target_id="e", attack_seq=3))
    p = vfx.get_active_projectiles()[0]
    with pytest.raises(FrozenInstanceError):
        p.age = 99
    vfx.update(.05, now_ms=1000)
    assert vfx.get_active_projectiles()[0].age == 0
    vfx.update(.6, now_ms=1600)
    assert p.age == 0 and vfx.get_active_projectiles() == []
    events = vfx.drain_presentation_events()
    assert len(events) == 1 and events[0]["layer"] == 1
    assert events[0]["time_ms"] == 1600
    assert vfx.drain_presentation_events() == ()
    assert vfx._particles == []


def test_projectile_seconds_arc_endpoints_and_no_mutation():
    p = NS(from_x=0, from_y=10, to_x=100, to_y=30, age=.1, lifetime=.4, kind="arrow")
    assert projectile_pose(p, .1) == pytest.approx((50, 20, .28))
    assert projectile_pose(p, 5) == pytest.approx((100, 30, 0), abs=1e-6)
    assert p.age == .1
    p.kind = "magic"
    assert projectile_pose(p, .1)[2] == 0


def test_disabled_projectile_cleanup_is_not_arrival_and_outbox_is_bounded():
    vfx = VFXSystem()
    for i in range(140):
        vfx.on_event(dict(type="ranged_projectile", from_x=i, from_y=20, to_x=90, to_y=20))
    vfx.update(1)
    assert len(vfx.drain_presentation_events()) == 128
    assert vfx.presentation_events_dropped == 12
    vfx.on_event(dict(type="ranged_projectile", from_x=0, from_y=0, to_x=90, to_y=20))
    vfx.enabled = False
    vfx.update(1)
    assert vfx.drain_presentation_events() == ()


def test_windup_pose_uses_ms_deadline_and_safe_old_dto_default():
    clip = NS(frames=[None] * 8)
    dto = NS(attack_windup_seq=1, attack_windup_started_ms=1000, attack_windup_resolve_ms=1500)
    assert windup_frame(dto, {"attack": clip}, 1000) == ("attack", 0)
    assert windup_frame(dto, {"attack": clip}, 1500) == ("attack", 4)
    assert windup_frame(NS(), {"attack": clip}, 2000) is None


def test_particle_ring_reuses_storage_caps_slots_and_skips_idle_uploads():
    from game.graphics.combat_feedback import Burst, MAX_PARTICLES
    from game.graphics.instanced_vfx_renderer import InstancedVFXRenderer, PARTICLE_STRIDE

    class Buffer:
        def __init__(self):
            self.data = bytearray(MAX_PARTICLES * PARTICLE_STRIDE)
            self.writes = 0

        def modify_ram_image(self):
            self.writes += 1
            return self.data

    renderer = InstancedVFXRenderer()
    renderer._particle_data = Buffer()
    original = renderer._particle_data.data
    renderer.feedback.bursts.append(Burst(96, 96, 0, 1000, "hit", MAX_PARTICLE_BIRTHS, 1))
    for _ in range(30):
        renderer._pack_particle_births(1.0)
    assert renderer._particle_data.data is original
    assert renderer._particle_count == MAX_PARTICLES
    assert len(original) == MAX_PARTICLES * PARTICLE_STRIDE
    assert renderer.particle_overwrites > 0
    renderer.feedback.bursts.clear()
    renderer._pack_particle_births(1.1)
    assert renderer._particle_data.writes == 30


def test_boss_decal_budget_and_hidden_terminal_clear():
    state = CombatFeedback()
    events = tuple(event(i + 1, "boss_ability_telegraphed", boss_id=f"boss{i}", shape="circle",
                         ability_id="rally", range_tiles=2, resolve_at_ms=2000) for i in range(25))
    tick(state, 1001, events)
    assert len(state.decals) == MAX_DECALS
    tick(state, 1050, (event(30, "boss_phase_changed", boss_id="boss0", visible_at_emit=False),))
    assert all(decal.boss_id != "boss0" for decal in state.decals)


@pytest.mark.parametrize("hero_class", ["warrior", "ranger", "rogue", "wizard", "cleric"])
def test_hero_death_clip_is_real_atlas_art_with_distinct_terminal_pose(hero_class):
    from game.graphics.hero_sprites import HeroSpriteLibrary
    from game.graphics.unit_atlas import FRAME_SIZE, UnitAtlasBuilder
    clip = HeroSpriteLibrary.clips_for(hero_class, FRAME_SIZE)["dead"]
    assert not clip.loop and len(clip.frames) == 4
    assert clip.frames[-1].get_bounding_rect().width > clip.frames[-1].get_bounding_rect().height
    atlas = UnitAtlasBuilder.get()
    assert atlas.lookup_uv("hero", hero_class, "dead", 3) != atlas.lookup_uv("hero", "warrior", "idle", 0)


def test_presentation_diagnostics_are_read_only_and_record_real_sequence_gaps():
    from game.graphics.instanced_vfx_renderer import InstancedVFXRenderer
    renderer = InstancedVFXRenderer()
    tick(renderer.feedback, 1001, (event(3, target_id="target", applied_damage=1),))
    diagnostic = renderer.presentation_diagnostics()
    assert diagnostic["missed_event_sequences"] == 2
    assert diagnostic["gpu_nodes"] == 0
    with pytest.raises(TypeError):
        diagnostic["particle_capacity"] = 99999
    vfx = VFXSystem()
    assert vfx.presentation_diagnostics()["impact_outbox_capacity"] == 128


def test_number_toggle_consumes_disabled_events_and_hp_baseline_without_replay():
    from game.graphics.instanced_vfx_renderer import InstancedVFXRenderer
    renderer = InstancedVFXRenderer()
    state = renderer.feedback
    tick(state, 900, units=(unit(),))
    renderer.set_options(numbers=False)
    hit = event(1, target_id="target", applied_damage=7)
    snapshot, frame = tick(state, 1050, (hit,), (unit(hp=90),))
    assert state.numbers == []  # Both event7 and fallback3 consumed while hidden.
    renderer.set_options(numbers=True)
    state.update(snapshot, frame)
    assert state.numbers == []
    tick(state, 1100, (hit, event(2, time=1100, target_id="target", applied_damage=5)), (unit(hp=85),))
    assert len(state.numbers) == 1 and state.numbers[0].amount == 5


def test_renderer_number_preference_caches_before_fx_and_updates_after_creation():
    from game.graphics.ursina_renderer import UrsinaRenderer
    renderer = UrsinaRenderer.__new__(UrsinaRenderer)
    renderer.set_combat_numbers_enabled(False)
    assert renderer._combat_numbers_enabled is False
    choices = []
    renderer._combat_vfx = NS(set_options=lambda **values: choices.append(values))
    renderer.set_combat_numbers_enabled(True)
    assert choices == [{"numbers": True}]


def test_building_particles_anchor_above_rendered_roof_and_cache_bounds():
    import struct
    from game.graphics.combat_feedback import Burst
    from game.graphics.instanced_vfx_renderer import InstancedVFXRenderer, PARTICLE_STRIDE

    class Buffer:
        def __init__(self):
            self.data = bytearray(MAX_PARTICLES * PARTICLE_STRIDE)

        def modify_ram_image(self):
            return self.data

    queries = []
    building = NS(_ks_last_position=(0, 0, 0), _ks_last_scale=(1, 1, 1),
                  get_tight_bounds=lambda scene: queries.append(scene) or (NS(y=0), NS(y=2)))
    renderer = InstancedVFXRenderer()
    renderer._particle_data = Buffer()
    renderer.feedback.bursts = [Burst(96, 96, 0, 1000, "fire", 1, 1, 6, "house"),
                                Burst(96, 96, 0, 1000, "smoke", 1, 2, 6, "house")]
    renderer._pack_particle_births(1.0, {"house": building})
    fire = struct.unpack_from("16f", renderer._particle_data.data, 0)
    smoke = struct.unpack_from("16f", renderer._particle_data.data, PARTICLE_STRIDE)
    assert fire[1] == pytest.approx(2.08)
    assert smoke[1] == pytest.approx(2.3)
    assert len(queries) == 1
    renderer._pack_particle_births(1.0, {"house": building})
    assert len(queries) == 1
    building._ks_last_position = (0, 1, 0)
    renderer._pack_particle_births(1.0, {"house": building})
    assert len(queries) == 2
    renderer.set_options(enabled=False)
    assert not renderer._building_roofs


@pytest.mark.parametrize("payload", [
    {"x": "bad", "y": 96},
    {"origin_position": (96, 96, 96)},
    {"x": 96, "y": 96, "layer": "bad"},
    {"x": float("nan"), "y": 96},
    {"x": 96, "y": float("inf")},
])
@pytest.mark.parametrize("visible", [False, True])
def test_malformed_event_positions_fail_closed_and_consume_sequence(payload, visible):
    state = CombatFeedback()
    invalid = NS(seq=1, type="enemy_died", time_ms=1000, visible_at_emit=visible,
                 payload=MappingProxyType(dict(enemy_id="bad", enemy_type="goblin", **payload)))
    tick(state, 1050, (invalid,))
    assert state._last_seq == 1
    assert not state.ghosts and not state.numbers and not state.bursts
    # Correcting an already-consumed event cannot resurrect a denied birth.
    tick(state, 1060, (event(1, "enemy_died", enemy_id="bad", enemy_type="goblin"),))
    assert not state.ghosts


def test_type_aware_rubble_keeps_three_fragments_reuses_and_expires(monkeypatch):
    import ursina
    from game.graphics import ursina_misc_props_sync as props
    created, destroyed = [], []

    def entity(**kwargs):
        result = NS(**kwargs)
        created.append(result)
        return result

    monkeypatch.setattr(props, "Entity", entity)
    monkeypatch.setattr(props, "mark_scene_ignore", lambda entity: None)
    monkeypatch.setattr(props, "_environment_model_path", lambda name: name)
    monkeypatch.setattr(props, "_terrain_height_ok", lambda: False)
    monkeypatch.setattr(ursina, "destroy", destroyed.append)
    records = tuple(NS(record_id=index, grid_x=index * 3, grid_y=0, width_tiles=2,
                       height_tiles=2, building_type=kind) for index, kind in enumerate(("house", "temple")))
    renderer = NS(_rubble_entities={})
    props.sync_snapshot_rubble(renderer, NS(rubble_records=records))
    assert len(created) == 6 and all(len(parts) == 3 for parts in renderer._rubble_entities.values())
    assert created[0].color != created[3].color
    assert all(part.model.startswith("rock_small") for part in created)
    props.sync_snapshot_rubble(renderer, NS(rubble_records=records))
    assert len(created) == 6
    props.sync_snapshot_rubble(renderer, NS(rubble_records=()))
    assert len(destroyed) == 6 and not renderer._rubble_entities


@pytest.mark.parametrize("enemy_type", ["dragon", "bandit_lord", "demon_overlord"])
@pytest.mark.parametrize("action", ["idle", "hurt", "dead"])
def test_procedural_enemy_tints_preserve_original_alpha_silhouette(monkeypatch, enemy_type, action):
    import pygame
    from game.graphics import enemy_sprites as sprites
    library = sprites.EnemySpriteLibrary
    spec = sprites.EnemySpriteSpec(size=48)
    tint = library._type_color(enemy_type)
    with monkeypatch.context() as patch:
        patch.setattr(sprites, "_tint_rgb_preserving_alpha", lambda *_: None)
        originals = library._procedural_frames(enemy_type, action, tint, spec)
    frames = library._procedural_frames(enemy_type, action, tint, spec)
    assert len(frames) == len(originals)
    for source, frame in zip(originals, frames):
        assert (pygame.surfarray.array_alpha(frame) == pygame.surfarray.array_alpha(source)).all()
        assert frame.get_at((0, 0)).a == frame.get_at((47, 47)).a == 0
        assert 0 < pygame.surfarray.array_alpha(frame).sum() < 48 * 48 * 255
        assert not frame.get_locked()
        if action != "idle":
            assert pygame.image.tobytes(frame, "RGB") != pygame.image.tobytes(source, "RGB")
