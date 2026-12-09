"""Layer selection and actual damage obey the existing windup legality contract."""
from types import SimpleNamespace

import pytest

from game.entities.enemy import Goblin, SkeletonArcher
from game.entities.hero import Hero, HeroState
from game.entities.lair import GoblinCamp
from game.systems.combat import CombatSystem


def unit(x, layer=0):
    return SimpleNamespace(x=x, y=0, hp=100, is_alive=True, layer=layer,
                           is_captured=False, is_inside_building=False)


def building(x, layer=0):
    return SimpleNamespace(center_x=x, center_y=0, hp=100, layer=layer,
                           is_targetable=True, building_type='guild')


@pytest.mark.parametrize('kind', ['hero', 'peasant', 'guard', 'building'])
@pytest.mark.parametrize('layer', [0, -1])
def test_acquisition_ignores_nearer_other_layer_and_preserves_legal_tie_order(kind, layer):
    enemy = Goblin(0, 0)
    enemy.layer = layer
    factory = building if kind == 'building' else unit
    wrong, first, tied = factory(1, layer - 1), factory(20, layer), factory(20, layer)
    rosters = dict(heroes=[], peasants=[], buildings=[], guards=[])
    rosters[{'hero': 'heroes', 'peasant': 'peasants', 'guard': 'guards',
             'building': 'buildings'}[kind]] = [wrong, first, tied]
    assert enemy.find_target(**rosters) is first


def test_wrong_layer_near_town_building_does_not_change_legal_candidate_bias():
    enemy = Goblin(0, 0)
    hero, guild = unit(1000), building(800)
    # Far from legal town, the existing 1.0 bias chooses the guild; a nearby
    # underground building must not switch it to the 0.7 near-town bias.
    assert enemy.find_target([hero], [], [building(1, -1), guild]) is guild


@pytest.mark.parametrize('enemy_type', [Goblin, SkeletonArcher])
def test_update_releases_changed_layer_target_and_reacquires(enemy_type):
    enemy = enemy_type(0, 0)
    departed, available = unit(200), unit(250)
    enemy.target = departed
    assert not enemy._needs_new_target()
    departed.layer = -1
    assert enemy._needs_new_target()
    enemy.update(0, [departed, available], [], [])
    assert enemy.target is available
    available.layer = -1
    enemy.update(0, [departed, available], [], [])
    assert enemy.target is None


@pytest.mark.parametrize('enemy_type', [Goblin, SkeletonArcher])
def test_real_enemy_damage_rejects_cross_layer_and_same_layer_lands_once(enemy_type, monkeypatch):
    clock = [1000]
    monkeypatch.setattr('game.entities.enemy.now_ms', lambda: clock[0])
    enemy = enemy_type(0, 0)
    wrong = Hero(1, 0, hero_id='wrong', name='Wrong')
    wrong.layer = -1
    valid = Hero(20, 0, hero_id='valid', name='Valid')
    wrong_hp, valid_hp = wrong.hp, valid.hp
    enemy.target = wrong
    enemy.do_attack()
    assert wrong.hp == wrong_hp and not enemy.drain_combat_events()
    assert enemy.attack_seq == 0 and enemy.attack_cooldown == 0
    enemy.update(0, [wrong, valid], [], [])
    assert enemy.target is valid and enemy.attack_seq == 1
    duration = enemy.attack_windup_resolve_ms - clock[0]
    clock[0] += duration
    enemy.update(duration / 1000, [wrong, valid], [], [])
    landed, = enemy.drain_combat_events()
    assert landed['target_id'] == valid.hero_id and landed['applied_damage'] == valid_hp - valid.hp > 0
    assert wrong.hp == wrong_hp
    assert enemy.attack_cooldown == enemy.attack_cooldown_max - duration
    enemy.update(0, [wrong, valid], [], [])
    assert enemy.drain_combat_events() == () and enemy.attack_seq == 1


def fighter(layer=0):
    hero = Hero(0, 0, hero_id='layer-fighter', name='Fighter')
    hero.state, hero.layer = HeroState.FIGHTING, layer
    return hero


@pytest.mark.parametrize('layer', [0, -1])
def test_real_hero_ignores_nearer_other_layer_without_changing_committed_damage(layer):
    hero, control = fighter(layer), fighter(layer)
    wrong, valid, control_enemy = Goblin(1, 0), Goblin(20, 0), Goblin(20, 0)
    wrong.layer, valid.layer, control_enemy.layer = layer - 1, layer, layer
    before = wrong.hp
    combat = CombatSystem()
    hit, = combat.process_combat([hero], [wrong, valid], [])
    reference, = combat.process_combat([control], [control_enemy], [])
    assert hit['type'] == 'hero_attack' and hit['target_id'] == valid.entity_id
    for field in ('damage', 'applied_damage', 'crit', 'attack_seq'):
        assert hit[field] == reference[field]
    assert valid.hp == control_enemy.hp and wrong.hp == before
    assert hero.attack_cooldown == hero.attack_cooldown_max == control.attack_cooldown
    assert combat.process_combat([hero], [wrong, valid], []) == []
    assert hero.attack_seq == control.attack_seq == 1


def test_only_wrong_layer_enemy_does_not_consume_hero_sequence_or_cooldown():
    hero, enemy = fighter(-1), Goblin(1, 0)
    hp = enemy.hp
    assert CombatSystem().process_combat([hero], [enemy], []) == []
    assert enemy.hp == hp and hero.attack_seq == hero.attack_cooldown == 0


@pytest.mark.parametrize('layer', [0, -1])
def test_lair_priority_and_actual_damage_require_same_layer(layer):
    hero, lair = fighter(layer), GoblinCamp(0, 0)
    hero.x, hero.y = lair.center_x, lair.center_y
    hero.target, lair.layer = lair, layer - 1
    hp = lair.hp
    combat = CombatSystem()
    assert not combat._hero_has_lair_in_strike_range(hero)
    assert combat.process_combat([hero], [], [lair]) == []
    assert lair.hp == hp and hero.attack_seq == hero.attack_cooldown == 0
    enemy = Goblin(hero.x + 1, hero.y)
    enemy.layer = layer
    hit, = combat.process_combat([hero], [enemy], [lair])
    assert hit['type'] == 'hero_attack' and lair.hp == hp
    hero.attack_cooldown, lair.layer = 0, layer
    enemy_hp = enemy.hp
    assert combat._hero_has_lair_in_strike_range(hero)
    hit, = combat.process_combat([hero], [enemy], [lair])
    assert hit['type'] == 'hero_attack_lair' and hit['applied_damage'] == hp - lair.hp > 0
    assert enemy.hp == enemy_hp and hero.attack_seq == 2
    assert hero.attack_cooldown == hero.attack_cooldown_max
    assert combat.process_combat([hero], [enemy], [lair]) == []


def test_missing_layer_keeps_legacy_surface_semantics():
    enemy, legacy = Goblin(0, 0), unit(20)
    del legacy.layer
    assert enemy.find_target([legacy], [], []) is legacy
    assert enemy._legal_attack_target(legacy) and not enemy._needs_new_target()
    hero = fighter()
    del hero.layer
    hit, = CombatSystem().process_combat([hero], [enemy], [])
    assert hit['type'] == 'hero_attack' and hit['layer'] == 0
    enemy.layer = -1
    assert enemy._needs_new_target() and not enemy._legal_attack_target(legacy)
