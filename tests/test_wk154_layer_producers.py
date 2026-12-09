"""Targeted damage/healing respects layers without changing legal deliveries."""
from types import SimpleNamespace

import pytest

from config import CLERIC_HEAL_AMOUNT, CLERIC_HEAL_COOLDOWN_MS, GUARDHOUSE_ARROWS_PER_SHOT
from game.content.bosses import ASHWING_BOSS_DEF
from game.entities.buildings.defensive import Guardhouse
from game.entities.enemy import Dragon, Goblin
from game.entities.guard import Guard
from game.entities.hero import Hero
from game.systems.boss_encounter import BossEncounterSystem
from game.systems.cleric_heal import ClericHealSystem
from game.systems.protocol import SystemContext


@pytest.mark.parametrize('layer', [0, -1])
def test_guard_legal_order_damage_cooldown_and_target_layer_transition(layer):
    guard = Guard(0, 0)
    if layer: guard.layer = layer  # Absence means surface for legacy guards.
    wrong, first, tied = Goblin(1, 0), Goblin(20, 0), Goblin(20, 0)
    wrong.layer, first.layer, tied.layer = layer - 1, layer, layer
    before = [enemy.hp for enemy in (wrong, first, tied)]
    guard.update(0, [wrong, first, tied])
    assert guard.target is first
    assert [enemy.hp for enemy in (wrong, first, tied)] == [before[0], before[1] - guard.attack_power, before[2]]
    assert guard.attack_cooldown == guard.attack_cooldown_max
    guard.update(.1, [wrong, first, tied])
    assert first.hp == before[1] - guard.attack_power
    first.layer = layer - 1
    guard.update(guard.attack_cooldown, [wrong, first, tied])
    assert guard.target is tied and tied.hp == before[2] - guard.attack_power
    assert first.hp == before[1] - guard.attack_power


def test_guard_only_wrong_layer_target_is_released_without_damage_or_cooldown():
    guard, enemy = Guard(0, 0), Goblin(1, 0)
    enemy.layer = -1
    guard.target = enemy
    hp = enemy.hp
    guard.update(0, [enemy])
    assert guard.target is None and enemy.hp == hp and guard.attack_cooldown == 0


@pytest.mark.parametrize('layer', [0, -1])
def test_guardhouse_volley_legal_order_and_layer_change_between_deliveries(layer):
    tower = Guardhouse(0, 0)
    tower.layer = layer
    wrong, first, tied = (Goblin(tower.center_x + offset, tower.center_y) for offset in (1, 20, 20))
    wrong.layer, first.layer, tied.layer = layer - 1, layer, layer
    for enemy in (wrong, first, tied): enemy.hp = 1000
    tower.update(0, [], [wrong, first, tied])
    loss = tower.arrow_damage * GUARDHOUSE_ARROWS_PER_SHOT
    assert tower.target is first and first.hp == 1000 - loss
    assert wrong.hp == tied.hp == 1000
    assert tower._arrow_timer == tower.arrow_cooldown_sec and tower._arrow_attack_seq == 1
    assert len(tower._last_ranged_events) == GUARDHOUSE_ARROWS_PER_SHOT
    assert all(e['target_id'] == first.entity_id and e['layer'] == layer and e['attack_seq'] == 1
               for e in tower._last_ranged_events)
    tower._last_ranged_events = []  # Engine collects and clears the outbox.
    tower.update(.1, [], [wrong, first, tied])
    assert tower._last_ranged_events == [] and first.hp == 1000 - loss
    first.layer = layer - 1
    tower.update(0, [], [wrong, first, tied])
    assert tower.target is None and tower._last_ranged_events == []
    tower.update(tower._arrow_timer, [], [wrong, first, tied])
    assert tower.target is tied and tied.hp == 1000 - loss and first.hp == 1000 - loss
    assert tower._arrow_attack_seq == 2
    assert all(e['target_id'] == tied.entity_id and e['attack_seq'] == 2 for e in tower._last_ranged_events)


def test_tower_only_wrong_layer_candidate_consumes_no_volley():
    tower = Guardhouse(0, 0)
    enemy = Goblin(tower.center_x, tower.center_y)
    enemy.layer = -1
    hp = enemy.hp
    tower.update(0, [], [enemy])
    assert enemy.hp == hp and tower.target is None
    assert tower._arrow_timer == tower._arrow_attack_seq == 0 and tower._last_ranged_events == []


def hero(identity, x, layer=0, hero_class='warrior'):
    result = Hero(x, 0, hero_class, hero_id=identity, name=identity)
    result.layer = layer
    return result


@pytest.mark.parametrize('layer', [0, -1])
def test_cleric_legal_tie_order_cooldown_and_layer_change_before_next_heal(layer, monkeypatch):
    clock = [1000]
    monkeypatch.setattr('game.systems.cleric_heal.sim_now_ms', lambda: clock[0])
    cleric = hero('cleric', 0, layer, 'cleric')
    wrong, first, tied = hero('wrong', 1, layer-1), hero('a', 20, layer), hero('b', 20, layer)
    for ally in (wrong, first, tied): ally.hp = 1
    events, system = [], ClericHealSystem()
    system._run_heals([cleric, wrong, tied, first], events.append)
    event, = events
    assert event['target_id'] == 'a' and event['attack_seq'] == 1 and event['layer'] == layer
    assert first.hp == 1 + CLERIC_HEAL_AMOUNT and wrong.hp == tied.hp == 1
    assert cleric._heal_cooldown_until_ms == 1000 + CLERIC_HEAL_COOLDOWN_MS
    clock[0] += CLERIC_HEAL_COOLDOWN_MS - 1
    system._run_heals([cleric, wrong, tied, first], events.append)
    assert len(events) == 1
    first.layer = layer - 1
    clock[0] += 1
    system._run_heals([cleric, wrong, tied, first], events.append)
    assert events[-1]['target_id'] == 'b' and events[-1]['attack_seq'] == 2
    assert tied.hp == 1 + CLERIC_HEAL_AMOUNT and first.hp == 1 + CLERIC_HEAL_AMOUNT and wrong.hp == 1


def test_cleric_only_other_layer_ally_consumes_no_cooldown_or_sequence():
    cleric, ally = hero('cleric', 0, hero_class='cleric'), hero('patient', 1, -1)
    ally.hp = 1
    events = []
    ClericHealSystem()._run_heals([cleric, ally], events.append)
    assert events == [] and ally.hp == 1
    assert getattr(cleric, '_heal_seq', 0) == 0 and cleric._heal_cooldown_until_ms == 0


def cone_fixture(monkeypatch, layer=0, wrong_target=False):
    clock = [1000]
    monkeypatch.setattr('game.systems.boss_encounter.sim_now_ms', lambda: clock[0])
    boss = Dragon(320, 320)
    boss.layer = layer
    wrong, first, departing = hero('wrong', 352, layer-1), hero('valid', 384, layer), hero('departing', 400, layer)
    for ally in (wrong, first, departing): ally.y = 320
    boss.target = wrong if wrong_target else first
    events = []
    bus = SimpleNamespace(emit=events.append)
    ctx = SystemContext(heroes=[wrong, first, departing], enemies=[boss], buildings=[],
                        world=None, economy=None, event_bus=bus)
    system = BossEncounterSystem()
    system.register_boss(boss, boss_def=ASHWING_BOSS_DEF, event_bus=bus, now_ms=1000)
    boss.hp = 450
    clock[0] = 1100
    system.update(ctx, 0)
    system.update(ctx, 0)
    return system, ctx, boss, (wrong, first, departing), events, clock


@pytest.mark.parametrize('layer', [0, -1])
def test_boss_telegraph_candidate_ignores_nearer_retained_wrong_layer(layer, monkeypatch):
    system, ctx, boss, (_, first, _), events, clock = cone_fixture(monkeypatch, layer, True)
    assert events[-1]['type'] == 'boss_ability_telegraphed'
    assert events[-1]['target_hero_id'] == first.hero_id and boss.target is first


@pytest.mark.parametrize('layer', [0, -1])
@pytest.mark.parametrize('selected_changes_layer', [False, True])
def test_boss_cone_resolves_current_layer_with_locked_geometry_and_one_hit(layer, selected_changes_layer, monkeypatch):
    system, ctx, boss, (wrong, first, departing), events, clock = cone_fixture(monkeypatch, layer)
    tell = events[-1]
    hps = [ally.hp for ally in (wrong, first, departing)]
    leaving, remaining = (first, departing) if selected_changes_layer else (departing, first)
    leaving.layer = layer - 1
    clock[0] = tell['resolve_at_ms'] - 1
    system.update(ctx, 0)
    assert [ally.hp for ally in (wrong, first, departing)] == hps
    clock[0] += 1
    system.update(ctx, 0)
    landed, = [event for event in events if event['type'] == 'enemy_attack_landed']
    assert landed['target_id'] == remaining.hero_id and landed['damage'] == 34
    assert landed['applied_damage'] == max(1, 34 - remaining.defense)
    assert wrong.hp == hps[0] and leaving.hp == hps[1 if selected_changes_layer else 2]
    assert not hasattr(wrong, 'scorched') and not hasattr(leaving, 'scorched')
    resolved = events[-1]
    assert resolved['hit_hero_ids'] == (remaining.hero_id,)
    assert resolved['target_hero_id'] == first.hero_id  # Telegraph identity stays locked.
    assert resolved['direction'] == tell['direction'] and resolved['origin_position'] == tell['origin_position']
    count, hp = len(events), remaining.hp
    system.update(ctx, 0)
    assert len(events) == count and remaining.hp == hp


@pytest.mark.parametrize('layer', [0, -1])
def test_boss_cannot_begin_next_telegraph_against_only_other_layer_heroes(layer, monkeypatch):
    system, ctx, boss, allies, events, clock = cone_fixture(monkeypatch, layer)
    clock[0] = events[-1]['resolve_at_ms']
    for ally in allies: ally.layer = layer - 1
    system.update(ctx, 0)
    assert events[-1]['hit_hero_ids'] == ()
    tell_count = sum(e['type'] == 'boss_ability_telegraphed' for e in events)
    clock[0] += 100000
    system.update(ctx, 0)
    assert sum(e['type'] == 'boss_ability_telegraphed' for e in events) == tell_count


def test_boss_cone_missing_layer_defaults_to_surface(monkeypatch):
    system, ctx, boss, (wrong, first, departing), events, clock = cone_fixture(monkeypatch)
    del first.layer
    departing.layer = -1
    clock[0] = events[-1]['resolve_at_ms']
    system.update(ctx, 0)
    assert events[-1]['hit_hero_ids'] == (first.hero_id,)
