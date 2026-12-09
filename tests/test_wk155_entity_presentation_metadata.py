"""Actual entity commits expose presentation metadata without changing decisions."""
from types import SimpleNamespace

import pytest

from game.entities.enemy import Goblin
from game.entities.guard import Guard
from game.entities.hero import Hero
from game.entities.peasant import Peasant
from game.sim.timebase import set_sim_now_ms


@pytest.fixture(autouse=True)
def simulation_clock():
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(None)


def hero_at(x=352, y=320):
    return Hero(x, y, "warrior", hero_id="metadata-control", name="Metadata control")


def building():
    return SimpleNamespace(center_x=320, center_y=320, hp=100, max_hp=100,
                           is_under_attack=False)


def transfer_seq(actor):
    return getattr(actor, "_motion_transfer_seq", 0)


def test_guard_actual_strikes_have_distinct_sequence_and_valid_zero_time():
    guard, enemy = Guard(0, 0), Goblin(10, 0)
    guard.target = enemy
    hp = enemy.hp
    assert (guard.attack_seq, guard._last_strike_time_ms) == (0, -1)

    guard.update(0, [enemy])
    assert enemy.hp == hp - guard.attack_power
    assert (guard.attack_seq, guard._last_strike_time_ms) == (1, 0)
    assert guard.attack_cooldown == guard.attack_cooldown_max == 1.2

    guard.take_damage(1)
    hurt_seq = guard._anim_trigger_seq
    set_sim_now_ms(50)
    guard.update(.05, [enemy])
    assert enemy.hp == hp - guard.attack_power
    assert (guard.attack_seq, guard._last_strike_time_ms) == (1, 0)
    assert guard._anim_trigger_seq == hurt_seq

    set_sim_now_ms(1250)
    guard.update(1.2, [enemy])
    assert enemy.hp == hp - 2 * guard.attack_power
    assert (guard.attack_seq, guard._last_strike_time_ms) == (2, 1250)


def test_guard_killing_strike_retains_metadata_after_target_clears():
    guard, enemy = Guard(0, 0), Goblin(10, 0)
    enemy.hp = guard.attack_power
    guard.target = enemy
    set_sim_now_ms(73)
    guard.update(0, [enemy])
    assert not enemy.is_alive and guard.target is None
    assert (guard.attack_seq, guard._last_strike_time_ms) == (1, 73)


def test_failed_damage_call_does_not_publish_a_strike():
    def failed_damage(_amount):
        raise RuntimeError("damage did not commit")

    guard = Guard(0, 0)
    guard.target = SimpleNamespace(x=10, y=0, layer=0, is_alive=True,
                                   take_damage=failed_damage)
    with pytest.raises(RuntimeError, match="did not commit"):
        guard.update(0, [])
    assert (guard.attack_seq, guard._last_strike_time_ms) == (0, -1)


@pytest.mark.parametrize("method", ["start_resting_at_building", "enter_building_briefly"])
def test_actual_building_entry_marks_once_and_repeated_entry_is_not_a_transfer(method):
    hero, home = hero_at(), building()
    getattr(hero, method)(home)
    assert hero.is_inside_building and (hero.x, hero.y) == (320, 320)
    assert transfer_seq(hero) == 1
    getattr(hero, method)(home)
    assert transfer_seq(hero) == 1


def test_failed_entry_and_failed_exit_leave_transfer_marker_unchanged(monkeypatch):
    hero, home = hero_at(), building()
    assert not hero.start_resting_at_building(None)
    home.is_under_attack = True
    assert not hero.start_resting_at_building(home)
    hero.enter_building_briefly(None)
    assert transfer_seq(hero) == 0

    home.is_under_attack = False
    hero.enter_building_briefly(home)
    hero.bind_navigation_context(object(), [home])
    monkeypatch.setattr("game.systems.navigation.resolve_spawn_position", lambda *a, **k: None)
    assert hero.pop_out_of_building() is None
    assert hero.is_inside_building and transfer_seq(hero) == 1
    assert (hero.x, hero.y) == (320, 320)


def test_reentrant_same_update_entry_exit_marks_both_with_equal_final_flags_and_xy():
    hero, home = hero_at(), building()
    start = (hero.x, hero.y, hero.is_inside_building)
    relocation = getattr(hero, "_relocation_seq", 0)
    home.on_hero_enter = lambda actor: actor.pop_out_of_building()
    hero.enter_building_briefly(home)
    assert (hero.x, hero.y, hero.is_inside_building) == start
    assert transfer_seq(hero) == 2
    assert getattr(hero, "_relocation_seq", 0) == relocation


def test_destroyed_exit_detach_marks_actual_boundary_and_retry_does_not_repeat():
    hero, home = hero_at(), building()
    hero.enter_building_briefly(home)
    hero._pending_building_exit = home
    hero.detach_destroyed_exit(home)
    assert not hero.is_inside_building and transfer_seq(hero) == 2
    hero.detach_destroyed_exit(home)
    assert transfer_seq(hero) == 2
    hero.pop_out_of_building(force_retry=True)
    assert transfer_seq(hero) == 3 and (hero.x, hero.y) == (352, 320)


def test_capture_release_round_trip_and_layer_round_trip_are_each_visible():
    hero = hero_at()
    hero.begin_capture(captor_boss_id="control", captured_at_ms=0)
    assert hero.is_captured and transfer_seq(hero) == 1
    assert hero.release_capture(rescued_at_ms=0) is not None
    assert not hero.is_captured and transfer_seq(hero) == 2
    assert hero.release_capture(rescued_at_ms=0) is None
    assert transfer_seq(hero) == 2

    hero.begin_descent("control-area", 1, 1)
    assert hero.layer == -1 and transfer_seq(hero) == 3
    hero.begin_descent("control-area", 1, 1)
    assert transfer_seq(hero) == 3
    hero.begin_ascent()
    assert hero.layer == 0 and transfer_seq(hero) == 4
    hero.begin_ascent()
    assert transfer_seq(hero) == 4


def test_peasant_refuge_and_departure_mark_only_actual_commits(monkeypatch):
    home, peasant = building(), Peasant(320, 320)
    home.is_under_attack = True
    state = {"castle": home, "buildings": [], "world": None}
    peasant.update(.05, state)
    assert peasant.is_inside_castle and transfer_seq(peasant) == 1
    peasant.update(.05, state)
    assert transfer_seq(peasant) == 1

    monkeypatch.setattr("game.systems.navigation.repair_spawn_position", lambda *a: False)
    assert not peasant._leave_castle(object(), [], home)
    assert peasant.is_inside_castle and transfer_seq(peasant) == 1
    assert peasant._leave_castle(None, [], home)
    assert not peasant.is_inside_castle and transfer_seq(peasant) == 2
    assert peasant._leave_castle(None, [], home)
    assert transfer_seq(peasant) == 2
