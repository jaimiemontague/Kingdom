"""Simulation producer contracts for readable combat; no renderer needed."""

import random
from types import SimpleNamespace

import pytest

from game.entities.enemy import Enemy, Goblin, SkeletonArcher
from game.entities.hero import Hero, HeroState
from game.systems.combat import CombatSystem
from game.systems.cleric_heal import ClericHealSystem


class Victim:
    def __init__(self, x=16, hp=1000, defense=0):
        self.x, self.y, self.hp = x, 0, hp
        self.hero_id, self.layer = 'victim', 0
        self.defense = defense
        self.is_captured = self.is_inside_building = False

    @property
    def is_alive(self):
        return self.hp > 0

    def take_damage(self, damage):
        self.hp = max(0, self.hp - max(1, damage - self.defense))
        return not self.is_alive


@pytest.fixture
def clock(monkeypatch):
    value = [1000]
    monkeypatch.setattr('game.entities.enemy.now_ms', lambda: value[0])
    return value


@pytest.mark.parametrize('kind,duration', [('goblin', 350), ('wolf', 200),
    ('skeleton', 500), ('bandit', 500), ('spider', 350),
    ('goblin_warchief', 700), ('bandit_lord', 700), ('dragon', 700)])
def test_type_specific_windup_has_one_animation_and_no_first_delay_stack(clock, kind, duration):
    enemy, victim = Enemy(0, 0, kind), Victim()
    enemy.target = victim
    enemy.update(0, [victim], [], [])
    assert enemy.attack_windup_seq == enemy.attack_seq == 1
    assert enemy.attack_windup_resolve_ms == 1000 + duration
    assert enemy.attack_cooldown == enemy.attack_cooldown_max
    assert victim.hp == 1000
    sequence = enemy._anim_trigger_seq
    clock[0] += duration - 1
    enemy.update((duration - 1) / 1000, [victim], [], [])
    assert victim.hp == 1000
    clock[0] += 1
    enemy.update(0.001, [victim], [], [])
    assert victim.hp == 1000 - enemy.outgoing_attack_damage
    assert enemy.attack_windup_seq == 0
    assert enemy.attack_windup_target_x is None
    assert enemy._anim_trigger_seq == sequence
    landed, = enemy.drain_combat_events()
    assert landed['attack_seq'] == 1 and landed['time_ms'] == clock[0]
    assert enemy.drain_combat_events() == ()


@pytest.mark.parametrize('cancel', ['retarget', 'inside', 'inside_castle', 'captured', 'layer', 'target_dead', 'attacker_dead'])
def test_pending_swing_cancels_without_damage_or_cooldown_reset(clock, cancel):
    enemy, victim = Goblin(0, 0), Victim()
    enemy.target = victim
    enemy.update(0, [victim], [], [])
    if cancel == 'retarget': enemy.target = Victim()
    elif cancel == 'inside': victim.is_inside_building = True
    elif cancel == 'inside_castle': victim.is_inside_castle = True
    elif cancel == 'captured': victim.is_captured = True
    elif cancel == 'layer': victim.layer = -1
    elif cancel == 'target_dead': victim.hp = 0
    elif cancel == 'attacker_dead': enemy.take_damage(9999)
    hp = victim.hp
    clock[0] += 100
    enemy.update(0.1, [victim, enemy.target] if cancel == 'retarget' else [victim], [], [])
    assert victim.hp == hp and enemy.drain_combat_events() == ()
    assert enemy.attack_windup_seq == 0
    assert enemy.attack_cooldown > 0


@pytest.mark.parametrize('moved_actor', ['target', 'attacker'])
def test_temporary_range_excursion_during_tell_can_land_at_deadline(clock, moved_actor):
    enemy = Goblin(0, 0)
    victim = Victim(x=enemy.attack_range)
    enemy.target = victim
    enemy.update(0, [victim], [], [])
    if moved_actor == 'target':
        victim.x += 1
    else:
        enemy.x -= 1  # A separation nudge with a stationary target.
    clock[0] = 1349
    enemy.update(.349, [victim], [], [])
    assert enemy.attack_windup_seq == 1 and victim.hp == 1000
    assert enemy.drain_combat_events() == ()
    victim.x, enemy.x = enemy.attack_range, 0
    clock[0] = 1350
    enemy.update(.001, [victim], [], [])
    assert victim.hp == 1000 - enemy.outgoing_attack_damage
    assert len(enemy.drain_combat_events()) == 1
    enemy.update(0, [victim], [], [])
    assert enemy.drain_combat_events() == ()


def test_still_outside_exact_range_at_deadline_misses_without_extra_reach(clock):
    enemy = Goblin(0, 0)
    victim = Victim(x=enemy.attack_range)
    enemy.target = victim
    enemy.update(0, [victim], [], [])
    victim.x += .01
    clock[0] = 1349
    enemy.update(.349, [victim], [], [])
    assert enemy.attack_windup_seq == 1
    clock[0] = 1350
    enemy.update(.001, [victim], [], [])
    assert victim.hp == 1000 and enemy.drain_combat_events() == ()
    assert enemy.attack_windup_seq == 0 and enemy.attack_cooldown > 0


@pytest.mark.parametrize('fallback', [False, True])
def test_archer_normal_and_stand_shoot_branches_wait_and_hold_position(clock, fallback):
    enemy = SkeletonArcher(0, 0)
    victim = Victim(x=(enemy.min_range + enemy.attack_range) / 2)
    enemy.target = victim
    if fallback:
        enemy._kite_attempts = enemy._max_kite_attempts
        victim.x = 10
    enemy.update(0, [victim], [], [])
    assert enemy.attack_windup_resolve_ms == 1500
    clock[0] = 1499
    enemy.update(0.499, [victim], [], [])
    assert enemy.x == 0 and victim.hp == 1000
    clock[0] = 1500
    enemy.update(0.001, [victim], [], [])
    assert victim.hp < 1000 and enemy._last_ranged_event['attack_seq'] == 1
    assert enemy._last_ranged_event['time_ms'] == 1500


def test_hitch_resolves_once_and_later_cadence_is_measured_from_start(clock):
    enemy, victim = Goblin(0, 0), Victim()
    enemy.target = victim
    enemy.update(0, [victim], [], [])
    clock[0] = 5000
    enemy.update(4, [victim], [], [])
    assert len(enemy.drain_combat_events()) == 1
    assert enemy.attack_seq == 1 and not enemy.attack_windup_seq
    enemy.update(0, [victim], [], [])
    assert enemy.attack_seq == 2 and enemy.attack_windup_resolve_ms == 5350
    assert enemy.drain_combat_events() == ()


def test_direct_attack_metadata_snapshots_loss_before_capture_and_retarget(clock):
    enemy, victim = SkeletonArcher(0, 0), Victim(hp=3)
    enemy.target = victim
    def capture(target, **kwargs):
        target.hp = 10
        target.x = 999
        enemy.target = Victim(x=500)
    enemy.on_hero_killed = capture
    enemy.do_attack()
    event, = enemy.drain_combat_events()
    assert event['damage'] == enemy.outgoing_attack_damage
    assert event['applied_damage'] == 3
    assert event['target_id'] == 'victim' and event['target_kind'] == 'hero'
    assert event['x'] == 16 and event['layer'] == 0
    assert enemy._last_ranged_event['to_x'] == 16
    assert not hasattr(victim, '_last_killer_type')


def test_enemy_outbox_is_bounded_and_direct_calls_are_immediate(clock):
    enemy, victim = Goblin(0, 0), Victim(hp=10000)
    enemy.target = victim
    for _ in range(12): enemy.do_attack()
    events = enemy.drain_combat_events()
    assert len(events) == 8
    assert [event['attack_seq'] for event in events] == list(range(5, 13))
    assert victim.hp == 10000 - 12 * enemy.outgoing_attack_damage


def test_enemy_landed_loss_accounts_for_defense(clock):
    enemy, victim = Goblin(0, 0), Victim(defense=5)
    enemy.target = victim
    enemy.do_attack()
    event, = enemy.drain_combat_events()
    assert event['applied_damage'] == max(1, event['damage'] - 5)


def test_hash_attacks_replay_without_consuming_random_streams():
    from game.sim.determinism import get_rng
    first = Hero(0, 0, hero_id='stable', name='Stable')
    second = Hero(0, 0, hero_id='stable', name='Stable')
    global_state, sim_state = random.getstate(), get_rng().getstate()
    a = [(first.compute_attack_damage(), first._last_attack_crit) for _ in range(200)]
    b = [(second.compute_attack_damage(), second._last_attack_crit) for _ in range(200)]
    assert a == b and first.attack_seq == second.attack_seq == 200
    assert random.getstate() == global_state and get_rng().getstate() == sim_state
    assert any(critical for _, critical in a)


@pytest.mark.parametrize('sequence,expected,critical', [(1, 9, False), (15, 19, True)])
def test_pinned_noncritical_and_critical_values(sequence, expected, critical, monkeypatch):
    monkeypatch.setattr('game.sim.determinism._BASE_SEED', 11)
    # Independently calculated with Decimal + BLAKE2s at seed11: 9.061043...
    # and 18.907519..., normalized by 1.06 and rounded half up.
    hero = Hero(0, 0, hero_id='wk148_friendly', name='Pinned')
    hero.attack_seq = sequence - 1
    assert hero.base_attack == 10
    assert hero.compute_attack_damage() == expected
    assert hero._last_attack_crit is critical


@pytest.mark.parametrize('hero_class,rate', [('warrior', .08), ('ranger', .12)])
def test_hero_predefense_distribution_stays_near_normalized_expectation(hero_class, rate, monkeypatch):
    monkeypatch.setattr('game.sim.determinism._BASE_SEED', 11)
    hero = Hero(0, 0, hero_class, hero_id='distribution', name='Distribution')
    hero.base_attack = 100
    damages, criticals = [], 0
    for _ in range(10000):
        damages.append(hero.compute_attack_damage())
        criticals += hero._last_attack_crit
    assert abs(sum(damages) / len(damages) - 100) < 1.5
    assert abs(criticals / len(damages) - rate) < .01


def test_hero_attack_reports_clamped_loss_and_same_committed_sequence():
    hero = Hero(0, 0, hero_id='attacker', name='Attacker')
    hero.state = HeroState.FIGHTING
    enemy = Goblin(10, 0)
    enemy.hp = 1
    events = CombatSystem().process_combat([hero], [enemy], [])
    hit = next(event for event in events if event['type'] == 'hero_attack')
    assert hit['damage'] >= 1 and hit['applied_damage'] == 1
    assert hit['attack_seq'] == hero.attack_seq == 1
    assert hit['crit'] == hero._last_attack_crit
    assert hit['target_id'] == enemy.entity_id and hit['attacker_id'] == hero.hero_id
    assert next(event for event in events if event['type'] == 'enemy_killed')['time_ms'] == hit['time_ms']


def test_uncommitted_hero_attacks_do_not_advance_hash_sequence():
    hero = Hero(0, 0, hero_id='idle', name='Idle')
    hero.state = HeroState.FIGHTING
    combat = CombatSystem()
    assert combat.process_combat([hero], [], []) == []
    hero.attack_cooldown = 100
    assert combat.process_combat([hero], [Goblin(10, 0)], []) == []
    assert hero.attack_seq == 0


def test_heal_metadata_preserves_nominal_amount_and_clamps_actual_overheal(monkeypatch):
    monkeypatch.setattr('game.systems.cleric_heal.sim_now_ms', lambda: 1234)
    healer = Hero(0, 0, 'cleric', hero_id='healer', name='Healer')
    target = Hero(0, 0, hero_id='patient', name='Patient')
    target.hp, target.max_hp = 1, 4
    events = []
    ClericHealSystem()._run_heals([healer, target], events.append)
    event, = events
    assert event['applied_heal'] == 3 and event['amount'] > 3
    assert event['target_id'] == 'patient' and event['healer_id'] == 'healer'
    assert event['time_ms'] == 1234 and event['attack_seq'] == 1


def test_castle_collapse_keeps_one_shot_and_adds_identity_footprint():
    castle = SimpleNamespace(hp=0, building_type='castle', entity_id='castle',
                             center_x=64, center_y=64, size=(3, 3), layer=0)
    combat = CombatSystem()
    event, = combat.process_combat([], [], [castle])
    assert event['building_id'] == 'castle' and event['w'] == event['h'] == 96
    assert event['layer'] == 0 and isinstance(event['time_ms'], int)
    assert combat.process_combat([], [], [castle]) == []


def test_paused_clock_keeps_pending_swing_and_fresh_enemy_starts_clean(clock):
    enemy = Goblin(0, 0)
    enemy.target = Victim()
    enemy.update(0, [enemy.target], [], [])
    for _ in range(20):
        enemy.update(0, [enemy.target], [], [])
    assert enemy.attack_windup_resolve_ms == 1350
    assert enemy.target.hp == 1000
    assert enemy.drain_combat_events() == ()
    fresh = Goblin(0, 0)
    assert fresh.attack_seq == fresh.attack_windup_seq == 0


def test_guardhouse_projectiles_share_volley_identity_time_and_layer(monkeypatch):
    from game.entities.buildings.defensive import Guardhouse
    monkeypatch.setattr('game.entities.buildings.defensive.now_ms', lambda: 3456)
    building = Guardhouse(2, 2)
    enemy = Goblin(building.center_x + 20, building.center_y)
    building.update(0, [], [enemy])
    assert building._last_ranged_events
    for event in building._last_ranged_events:
        assert event['time_ms'] == 3456 and event['target_id'] == enemy.entity_id
        assert event['layer'] == 0 and event['attack_seq'] == 1


def test_rally_geometry_and_boss_cues_have_world_metadata(monkeypatch):
    from game.entities.enemy import GoblinWarchief
    from game.systems.boss_encounter import BossEncounterSystem
    from game.systems.protocol import SystemContext
    clock = [1000]
    monkeypatch.setattr('game.systems.boss_encounter.sim_now_ms', lambda: clock[0])
    boss = GoblinWarchief(160, 160)
    events = []
    bus = SimpleNamespace(emit=events.append)
    ctx = SystemContext(heroes=[], enemies=[boss], buildings=[], world=None,
                        economy=None, event_bus=bus)
    system = BossEncounterSystem()
    system.register_boss(boss, event_bus=bus, now_ms=clock[0])
    boss.hp = int(boss.max_hp * .4)
    clock[0] = 2000
    system.update(ctx, 0)
    telegraph = next(event for event in events if event['type'] == 'boss_ability_telegraphed')
    assert telegraph['shape'] == 'circle' and telegraph['range_tiles'] == 5
    assert telegraph['origin_position'] == (160.0, 160.0)
    for event in events:
        assert event['x'] == 160 and event['y'] == 160 and event['layer'] == 0


def test_cone_landed_damage_and_resolve_keep_locked_geometry(monkeypatch):
    from game.content.bosses import ASHWING_BOSS_DEF
    from game.entities.enemy import Dragon
    from game.systems.boss_encounter import BossEncounterSystem
    from game.systems.protocol import SystemContext
    clock = [1000]
    monkeypatch.setattr('game.systems.boss_encounter.sim_now_ms', lambda: clock[0])
    boss = Dragon(320, 320)
    hero = Hero(384, 320, hero_id='cone', name='Cone')
    boss.target = hero
    events = []
    bus = SimpleNamespace(emit=events.append)
    ctx = SystemContext(heroes=[hero], enemies=[boss], buildings=[], world=None,
                        economy=None, event_bus=bus)
    system = BossEncounterSystem()
    system.register_boss(boss, boss_def=ASHWING_BOSS_DEF, event_bus=bus, now_ms=1000)
    boss.hp = 450
    clock[0] = 1100
    system.update(ctx, 0)
    system.update(ctx, 0)
    tell = events[-1]
    hero.hp = 3
    clock[0] = tell['resolve_at_ms']
    system.update(ctx, 0)
    landed = next(event for event in events if event['type'] == 'enemy_attack_landed')
    resolved = events[-1]
    assert landed['damage'] == 34 and landed['applied_damage'] == 3
    assert landed['ability_id'] == 'ashwing_fire_breath' and landed['attack_seq'] == 0
    assert landed['target_id'] == 'cone' and landed['layer'] == 0
    assert resolved['direction'] == tell['direction']
    assert resolved['origin_position'] == tell['origin_position']
