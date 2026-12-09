"""Exceptional movement must preserve real W1 timing and immutable FX history."""
from types import SimpleNamespace

import pytest

from game.entities.enemy import Goblin, SkeletonArcher
from game.entities.hero import Hero
from game.events import EventBus
from game.graphics.vfx import VFXSystem
from game.sim.combat_feedback import emit_new_deaths
from game.sim.relocation import relocate_entity
from game.sim import timebase


@pytest.mark.parametrize("return_before_deadline", [False, True])
def test_relocation_keeps_windup_until_exact_deadline_and_uses_current_range(
        monkeypatch, return_before_deadline):
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", 1000)
    attacker = Goblin(128, 128)
    target = Hero(144, 128, hero_id="wk154-relocation-target", name="Target")
    attacker.target = target
    attacker.update(0, [target], [], [])
    deadline = attacker.attack_windup_resolve_ms
    cooldown = attacker.attack_cooldown
    hp = target.hp
    sequence = attacker.attack_seq
    assert deadline == 1350
    assert relocate_entity(attacker, (400., 128.))
    assert attacker.attack_windup_resolve_ms == deadline
    assert attacker.attack_windup_seq == sequence
    assert attacker.attack_cooldown == cooldown and attacker.target is target
    timebase._SIM_NOW_MS = deadline - 1
    attacker.update(.349, [target], [], [])
    assert target.hp == hp and attacker.drain_combat_events() == ()
    assert attacker.attack_windup_seq == sequence
    if return_before_deadline:
        relocate_entity(attacker, (128., 128.))
    timebase._SIM_NOW_MS = deadline
    attacker.update(.001, [target], [], [])
    events = attacker.drain_combat_events()
    assert len(events) == int(return_before_deadline)
    assert (target.hp < hp) is return_before_deadline
    assert attacker.attack_windup_seq == 0
    assert attacker.attack_seq == sequence
    # Enemy cooldown is milliseconds; update's dt is seconds.
    assert attacker.attack_cooldown == pytest.approx(cooldown - 350)
    attacker.update(0, [target], [], [])
    assert attacker.drain_combat_events() == ()


def test_relocation_keeps_real_projectile_endpoint_and_never_invents_death(monkeypatch):
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", 1000)
    attacker = SkeletonArcher(128, 128)
    target = Hero(208, 128, hero_id="wk154-projectile-target", name="Target")
    attacker.target = target
    attacker.update(0, [target], [], [])
    timebase._SIM_NOW_MS = 1500
    attacker.update(.5, [target], [], [])
    launch = dict(attacker._last_ranged_event)  # Real enemy producer after its deadline.
    assert launch["type"] == "ranged_projectile"
    assert launch["time_ms"] == 1500 and launch["attack_seq"] == 1
    vfx = VFXSystem()
    vfx.set_world_particles_enabled(False)
    vfx.on_event(launch)
    vfx.update(0, now_ms=1500)
    original, = vfx.get_active_projectiles()
    bus, deaths = EventBus(), []
    bus.subscribe("*", deaths.append)
    sim = SimpleNamespace(heroes=[target], enemies=[attacker], event_bus=bus, _sim_now_ms=1500)
    relocate_entity(attacker, (512., 512.))
    relocate_entity(target, (640., 512.))
    assert attacker._last_ranged_event == launch
    assert vfx.get_active_projectiles()[0] == original
    emit_new_deaths(sim)
    bus.flush()
    assert deaths == []
    vfx.update(1, now_ms=2500)
    arrival, = vfx.drain_presentation_events()
    assert arrival["x"] == launch["to_x"] == 208
    assert arrival["y"] == launch["to_y"] == 128
    assert arrival["target_id"] == target.hero_id and arrival["attack_seq"] == 1
    assert vfx.drain_presentation_events() == ()
    assert vfx.get_active_projectiles() == []
    attacker.take_damage(9999)
    sim._sim_now_ms = 2500
    emit_new_deaths(sim)
    emit_new_deaths(sim)
    bus.flush()
    assert len(deaths) == 1 and deaths[0]["type"] == "enemy_died"
    assert (deaths[0]["x"], deaths[0]["y"]) == (512., 512.)
