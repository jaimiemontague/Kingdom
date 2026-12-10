"""WK160 item 4 — boss identity separation, Demon Overlord slam, elite seeding.

  * BOSS_DEFS (keyed by enemy_type) now maps bandit_lord to a GENERIC
    "Bandit Warlord" def; only the Blackbanner chain's own boss (wk142 kill
    hook marker) resolves to the named Rusk def, so wave/POI lords can no
    longer prime Blackbanner revenge state (wk165 chain-fact contract kept).
  * The Demon Overlord has a real BossDef with a telegraphed Ground Slam:
    announced 1.4 s ahead, authoritative circle geometry (angle 360), impact
    through the shared cooldown-ability resolver, same-layer only.
  * Elite raiders are seeded into every 2nd scheduled table wave (~3.5 min
    cadence); boss-class entries and boss-containing waves are never seeded.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from game.content.bosses import (
    BANDIT_WARLORD_BOSS_DEF,
    BOSS_DEFS,
    DEMON_GROUND_SLAM,
    DEMON_OVERLORD_BOSS_DEF,
    RUSK_BLACKBANNER_BOSS_DEF,
)
from game.entities.enemy import (
    Bandit,
    BanditLord,
    DemonOverlord,
    Goblin,
    scale_monster_damage,
)
from game.events import EventBus
from game.sim.determinism import set_sim_seed
from game.sim.timebase import set_sim_now_ms
from game.systems.boss_encounter import BossEncounterSystem
from game.systems.protocol import SystemContext
from game.systems.wave_events import WaveEventDef, WaveEventSystem


@pytest.fixture(autouse=True)
def _clock():
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(0)


class _Hero:
    def __init__(self, *, hero_id="wk160_h", name="Vael", x=0.0, y=0.0, layer=0, hp=500):
        self.hero_id = hero_id
        self.name = name
        self.x = float(x)
        self.y = float(y)
        self.layer = layer
        self.hp = hp
        self.max_hp = hp
        self.is_alive = True
        self.is_captured = False

    def take_damage(self, amount):
        self.hp -= int(amount)
        if self.hp <= 0:
            self.is_alive = False
            return True
        return False

    def distance_to(self, x, y):
        return ((self.x - x) ** 2 + (self.y - y) ** 2) ** 0.5


def _ctx(heroes, enemies, bus):
    return SystemContext(heroes=heroes, enemies=enemies, buildings=[], world=None,
                         economy=SimpleNamespace(player_gold=0), event_bus=bus)


def _bus():
    events = []
    return SimpleNamespace(emit=events.append), events


# ---------------------------------------------------------------------------
# Registry identity
# ---------------------------------------------------------------------------

def test_registry_maps_bandit_lord_to_generic_warlord():
    assert BOSS_DEFS["bandit_lord"] is BANDIT_WARLORD_BOSS_DEF
    assert BANDIT_WARLORD_BOSS_DEF.display_name_template == "Bandit Warlord"
    assert RUSK_BLACKBANNER_BOSS_DEF.display_name_template == "Rusk Blackbanner"
    assert BOSS_DEFS["demon_overlord"] is DEMON_OVERLORD_BOSS_DEF


def test_demon_slam_def_contract():
    assert DEMON_GROUND_SLAM.trigger == "cooldown"
    assert DEMON_GROUND_SLAM.cooldown_ms == 10_000
    assert DEMON_GROUND_SLAM.telegraph_ms == 1_400
    assert int(DEMON_GROUND_SLAM.payload["damage"]) == 30
    assert float(DEMON_GROUND_SLAM.payload["angle_degrees"]) == 360.0
    assert scale_monster_damage(30) == 42  # the old untelegraphed number, now announced


def test_wave_bandit_lord_is_generic_and_cannot_prime_revenge():
    system = BossEncounterSystem()
    bus, _events = _bus()
    lord = BanditLord(320.0, 320.0)
    system.register_boss(lord, event_bus=bus, now_ms=1000)

    assert lord.name == "Bandit Warlord"
    assert lord.boss_def is BANDIT_WARLORD_BOSS_DEF

    hero = _Hero()
    system.record_killed_hero(lord, hero, hero_id=hero.hero_id, hero_name=hero.name,
                              detail="boss_killed_hero", now_ms=2000)
    assert getattr(lord, "_wk142_blackbanner_revenge_snapshot", None) is None
    assert getattr(lord, "_wk142_blackbanner_kill_memory", None) is None


def test_chain_marked_bandit_lord_is_rusk_and_primes_revenge():
    system = BossEncounterSystem()
    bus, _events = _bus()
    lord = BanditLord(320.0, 320.0)
    # The Blackbanner chain attaches its kill hook at reveal time; that marker
    # (not the enemy_type) is what grants the named identity.
    lord._wk142_blackbanner_kill_hook_attached = True
    system.register_boss(lord, event_bus=bus, now_ms=1000)

    assert lord.name == "Rusk Blackbanner"
    assert lord.boss_def is RUSK_BLACKBANNER_BOSS_DEF

    hero = _Hero()
    system.record_killed_hero(lord, hero, hero_id=hero.hero_id, hero_name=hero.name,
                              detail="blackbanner_revenge", now_ms=2000)
    memory = getattr(lord, "_wk142_blackbanner_kill_memory", None)
    snapshot = getattr(lord, "_wk142_blackbanner_revenge_snapshot", None)
    assert memory is not None and memory.boss_name == "Rusk Blackbanner"
    assert snapshot is not None and snapshot.status == "active"


# ---------------------------------------------------------------------------
# Demon Overlord ground slam lifecycle
# ---------------------------------------------------------------------------

def test_demon_slam_is_telegraphed_authoritative_and_same_layer():
    system = BossEncounterSystem()
    bus, events = _bus()
    overlord = DemonOverlord(320.0, 320.0)
    near = _Hero(hero_id="h_near", name="Near", x=360.0, y=320.0, layer=0)
    below = _Hero(hero_id="h_below", name="Below", x=360.0, y=320.0, layer=-1)
    far = _Hero(hero_id="h_far", name="Far", x=320.0 + 3000.0, y=320.0, layer=0)
    overlord.target = near
    ctx = _ctx([near, below, far], [overlord], bus)

    set_sim_now_ms(1000)
    system.register_boss(overlord, event_bus=bus, now_ms=1000)
    assert overlord.name == "The Demon Overlord"
    system.update(ctx, 1 / 60)

    telegraphs = [e for e in events if e["type"] == "boss_ability_telegraphed"]
    assert len(telegraphs) == 1
    tele = telegraphs[0]
    assert tele["ability_id"] == "demon_ground_slam"
    assert tele["telegraph_ms"] == 1400
    assert tele["resolve_at_ms"] == 2400
    assert tele["warning_event"] == "demon_slam_telegraph"

    # Authoritative: NO damage lands before the telegraph resolves.
    set_sim_now_ms(2399)
    system.update(ctx, 1 / 60)
    assert near.hp == near.max_hp
    assert not [e for e in events if e["type"] == "boss_ability_resolved"]

    set_sim_now_ms(2400)
    system.update(ctx, 1 / 60)
    resolved = [e for e in events if e["type"] == "boss_ability_resolved"]
    assert len(resolved) == 1
    impact = resolved[0]
    assert impact["ability_id"] == "demon_ground_slam"
    assert impact["impact_event"] == "demon_slam_impact"
    assert impact["damage"] == scale_monster_damage(30) == 42
    assert near.hp == near.max_hp - 42          # in range, same layer: hit
    assert below.hp == below.max_hp             # other layer: untouched
    assert far.hp == far.max_hp                 # out of range: untouched
    assert "h_near" in impact["hit_hero_ids"]
    assert "h_below" not in impact["hit_hero_ids"]


# ---------------------------------------------------------------------------
# Elite raiders in table waves
# ---------------------------------------------------------------------------

def _fire_table_wave(waves, ctx, index, composition, name="Test Wave"):
    # Keep the real schedule and the scripted opener parked so only the wave
    # under test spawns (elapsed_sec stays 0; the next table slot is minutes
    # away at every index used here).
    waves._initial_wave_done = True
    waves._next_table_index = index
    wave = WaveEventDef(name, 99.0, composition, "random_edge", 40)
    waves._spawn_wave(wave, ctx)  # advance_table=True: the scheduled-table path
    ticks = 0
    while waves._pending_spawns and ticks < 200:
        waves.update(ctx, 0.0)
        ticks += 1
    return [e for e in ctx.enemies if getattr(e, "is_alive", False)]


def test_even_index_table_waves_carry_exactly_one_elite():
    set_sim_seed(7)
    bus = EventBus()
    for index, expected in ((0, 1), (1, 0), (2, 1), (3, 0)):
        waves = WaveEventSystem()
        ctx = SystemContext(heroes=[], enemies=[], buildings=[], world=None,
                            economy=SimpleNamespace(player_gold=0), event_bus=bus)
        spawned = _fire_table_wave(waves, ctx, index, [(Goblin, 6)])
        elites = [e for e in spawned if getattr(e, "is_elite", False)]
        assert len(elites) == expected, (
            f"table index {index}: expected {expected} elite(s), got {len(elites)}")
        for elite in elites:
            assert tuple(getattr(elite, "elite_affix_ids", ())), "elite rolled no affixes"


def test_boss_waves_are_never_elite_seeded():
    set_sim_seed(7)
    bus = EventBus()
    waves = WaveEventSystem()
    ctx = SystemContext(heroes=[], enemies=[], buildings=[], world=None,
                        economy=SimpleNamespace(player_gold=0), event_bus=bus)
    spawned = _fire_table_wave(waves, ctx, 6, [(BanditLord, 2), (Bandit, 8)],
                               name="Boss Wave")
    assert [e for e in spawned if getattr(e, "is_elite", False)] == []
    lords = [e for e in spawned if getattr(e, "enemy_type", "") == "bandit_lord"]
    assert len(lords) == 2


def test_initial_wave_path_is_not_elite_seeded():
    set_sim_seed(7)
    waves = WaveEventSystem()
    bus = EventBus()
    ctx = SystemContext(heroes=[], enemies=[], buildings=[], world=None,
                        economy=SimpleNamespace(player_gold=0), event_bus=bus)
    dt = 0.05
    while waves.elapsed_sec < 30.1:
        waves.update(ctx, dt)
    ticks = 0
    while waves._pending_spawns and ticks < 400:
        waves.update(ctx, dt)
        ticks += 1
    assert ctx.enemies, "initial wave did not spawn"
    assert [e for e in ctx.enemies if getattr(e, "is_elite", False)] == []
