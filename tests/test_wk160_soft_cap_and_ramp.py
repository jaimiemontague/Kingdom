"""WK160 items 2+3 — soft-cap spawn-timer scaling and the late-game HP ramp.

Soft cap (Agent-03-class coordination, implemented in spawner/wave_events):
    trickle spawn timers scale 0.5x at 60 alive, linearly down to 0x at 80;
    below 60 alive the accumulation is bit-identical to the legacy path.

Late ramp (item 3, declared constants):
    enemy max HP scales linearly from 1.0x at 600 sim-s (minute 10) to the
    1.6x cap at 1800 sim-s (minute 30); damage is untouched.
"""

from __future__ import annotations

from types import SimpleNamespace

from game.entities.enemy import ENEMY_STATS, Goblin
from game.events import EventBus
from game.sim.determinism import set_sim_seed
from game.systems.protocol import SystemContext
from game.systems.spawner import (
    EnemySpawner,
    LATE_RAMP_FULL_SEC,
    LATE_RAMP_HP_CAP,
    LATE_RAMP_START_SEC,
    SOFT_CAP_SCALE_START_ALIVE,
    SOFT_CAP_SCALE_ZERO_ALIVE,
    apply_late_game_hp_ramp,
    late_game_hp_scale,
    soft_cap_spawn_scale,
)
from game.systems.wave_events import WaveEventDef, WaveEventSystem


class OpenWorld:
    width = height = 250

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height


def _alive_stub(n):
    return [SimpleNamespace(is_alive=True) for _ in range(n)]


def _make_ctx(enemies):
    return SystemContext(heroes=[], enemies=enemies, buildings=[], world=OpenWorld(),
                         economy=SimpleNamespace(player_gold=0), event_bus=EventBus())


# ---------------------------------------------------------------------------
# Soft-cap scale curve
# ---------------------------------------------------------------------------

def test_soft_cap_scale_curve():
    assert SOFT_CAP_SCALE_START_ALIVE == 60
    assert SOFT_CAP_SCALE_ZERO_ALIVE == 80
    assert soft_cap_spawn_scale(0) == 1.0
    assert soft_cap_spawn_scale(59) == 1.0
    assert soft_cap_spawn_scale(60) == 0.5
    assert soft_cap_spawn_scale(70) == 0.25
    assert soft_cap_spawn_scale(80) == 0.0
    assert soft_cap_spawn_scale(200) == 0.0


def test_spawner_timer_freezes_at_eighty_alive():
    set_sim_seed(5)
    spawner = EnemySpawner(OpenWorld())
    spawner.initial_no_spawn_ms = 0
    ctx = _make_ctx(_alive_stub(80))

    for _ in range(200):
        spawner.update(ctx, 1.0)  # 200 sim-seconds at 0x
    assert spawner.spawn_timer == 0
    assert spawner.total_spawned == 0
    assert spawner.elapsed_ms >= 200_000  # the session clock still advances


def test_spawner_timer_halves_at_sixty_alive():
    set_sim_seed(5)
    spawner = EnemySpawner(OpenWorld())
    spawner.initial_no_spawn_ms = 0
    ctx = _make_ctx(_alive_stub(60))
    spawner.update(ctx, 1.0)
    assert spawner.spawn_timer == 500.0  # 1000 ms * 0.5


def test_spawner_timer_unscaled_below_sixty_alive():
    set_sim_seed(5)
    a = EnemySpawner(OpenWorld())
    b = EnemySpawner(OpenWorld())
    a.initial_no_spawn_ms = b.initial_no_spawn_ms = 0
    ctx = _make_ctx(_alive_stub(59))
    for _ in range(7):
        a.update(ctx, 1 / 60)
        b.spawn(1 / 60)  # legacy no-context path
    assert a.spawn_timer == b.spawn_timer > 0  # bit-identical accumulation


# ---------------------------------------------------------------------------
# Late-game HP ramp curve
# ---------------------------------------------------------------------------

def test_late_ramp_curve_declared_constants():
    assert LATE_RAMP_START_SEC == 600.0
    assert LATE_RAMP_FULL_SEC == 1800.0
    assert LATE_RAMP_HP_CAP == 1.6
    assert late_game_hp_scale(0.0) == 1.0
    assert late_game_hp_scale(600.0) == 1.0
    assert abs(late_game_hp_scale(1200.0) - 1.3) < 1e-9
    assert abs(late_game_hp_scale(1800.0) - 1.6) < 1e-9
    assert abs(late_game_hp_scale(7200.0) - 1.6) < 1e-9


def test_ramp_scales_hp_only_damage_untouched():
    base = ENEMY_STATS["goblin"]
    e = Goblin(10.0, 10.0)
    apply_late_game_hp_ramp(e, 1200.0)
    assert e.max_hp == max(1, int(round(base.hp * 1.3)))
    assert e.hp == e.max_hp
    assert e.attack_power == base.attack_power  # damage untouched

    f = Goblin(10.0, 10.0)
    apply_late_game_hp_ramp(f, 599.0)
    assert f.max_hp == base.hp  # before minute 10: no-op


def test_trickle_spawner_applies_ramp_after_minute_ten():
    set_sim_seed(5)
    spawner = EnemySpawner(OpenWorld())
    spawner.initial_no_spawn_ms = 0
    spawner.elapsed_ms = 1_200_000.0  # minute 20
    spawner._spawned_first_wave_archer = True
    spawner.total_spawned = 1
    spawner.spawn_timer = 10 ** 9  # force a wave on the next tick
    spawned = spawner.spawn(0.001, buildings=[])
    assert spawned, "forced trickle wave did not spawn"
    expected_scale = late_game_hp_scale(spawner.elapsed_ms / 1000.0)
    for e in spawned:
        twin = type(e)(0.0, 0.0)  # un-ramped baseline of the same class
        assert e.max_hp == max(1, int(round(twin.max_hp * expected_scale)))
        assert e.hp == e.max_hp
        assert e.attack_power == twin.attack_power


def test_wave_events_apply_ramp_after_minute_ten():
    set_sim_seed(7)
    waves = WaveEventSystem()
    ctx = _make_ctx([])
    ctx.world = None
    waves.elapsed_sec = 1800.0  # minute 30: full 1.6x
    waves._initial_wave_done = True   # isolate from the scripted opener
    waves._next_table_index = 1000    # park the schedule far in the future
    raid = WaveEventDef("Goblin Raid", 99.0, [(Goblin, 4)], "random_edge", 40)
    waves._spawn_wave(raid, ctx, advance_table=False)
    while waves._pending_spawns:
        waves.update(ctx, 0.0)
    base_hp = ENEMY_STATS["goblin"].hp
    spawned = [e for e in ctx.enemies if getattr(e, "enemy_type", "") == "goblin"]
    assert spawned
    for e in spawned:
        if getattr(e, "is_elite", False):
            continue  # elite affixes may multiply HP on top of the ramp
        assert e.max_hp == max(1, int(round(base_hp * 1.6)))
        assert e.attack_power == ENEMY_STATS["goblin"].attack_power


def test_initial_wave_window_is_not_ramped():
    set_sim_seed(7)
    waves = WaveEventSystem()
    ctx = _make_ctx([])
    ctx.world = None
    dt = 0.05
    while waves.elapsed_sec < 30.1:
        waves.update(ctx, dt)
    while waves._pending_spawns:
        waves.update(ctx, dt)
    goblins = [e for e in ctx.enemies if getattr(e, "enemy_type", "") == "goblin"
               and not getattr(e, "is_elite", False)]
    assert goblins
    assert all(e.max_hp == ENEMY_STATS["goblin"].hp for e in goblins)
