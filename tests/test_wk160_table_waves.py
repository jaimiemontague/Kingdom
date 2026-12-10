"""WK160 item 2 — clustered table waves + Agent-03-class soft-cap coordination.

Covers:
  * random_edge table waves arrive as ONE tight column from a single edge
    anchor (deterministic clustered placement, wk137 builder reused).
  * all_edges table waves form one tight column PER edge (4 anchors), still
    map-spread overall.
  * W2 footprint legality / transactional no-space is preserved: a fully
    blocked world constructs nothing, keeps the plan queued, and releases it
    once space exists.
  * Overflow slot reservation NEVER trims bosses or elites.
  * Boss-class entries in a truncated spawn plan are never dropped.
  * The wave schedule cannot stall on stragglers: the next table wave fires on
    time while a previous wave's survivors are still alive, and the straggler
    wave still pays its reward when finally cleared.
"""

from __future__ import annotations

from types import SimpleNamespace

from config import MAP_HEIGHT, MAP_WIDTH, MAX_ALIVE_ENEMIES, TILE_SIZE, WAVE_EVENT
from game.entities.enemy import Bandit, BanditLord, Goblin, GoblinWarchief, Wolf
from game.events import EventBus
from game.sim.determinism import set_sim_seed
from game.systems.difficulty import DifficultyLevel, DifficultySystem
from game.systems.protocol import SystemContext
from game.systems.wave_events import (
    TABLE_WAVE_CLUSTER_JITTER_TILES,
    WaveEventDef,
    WaveEventSystem,
)


class Grid:
    width = MAP_WIDTH
    height = MAP_HEIGHT

    def __init__(self, *, open_tiles=None):
        self.open_tiles = open_tiles  # None = everything walkable

    def is_walkable(self, x, y):
        return (0 <= x < self.width and 0 <= y < self.height
                and (self.open_tiles is None or (x, y) in self.open_tiles))


def _make_ctx(enemies=None, world=None, buildings=None):
    return SystemContext(
        heroes=[],
        enemies=list(enemies or []),
        buildings=list(buildings or []) if buildings is not None else [],
        world=world,
        economy=SimpleNamespace(player_gold=0),
        event_bus=EventBus(),
    )


def _drain(waves, ctx, dt=0.05, max_ticks=400):
    ticks = 0
    while waves._pending_spawns and ticks < max_ticks:
        waves.update(ctx, dt)
        ticks += 1


def _edge_distance_tiles(e):
    gx = e.x / TILE_SIZE
    gy = e.y / TILE_SIZE
    return min(gx, gy, (MAP_WIDTH - 1) - gx, (MAP_HEIGHT - 1) - gy)


# ---------------------------------------------------------------------------
# Clustering
# ---------------------------------------------------------------------------

def test_random_edge_table_wave_is_one_edge_column():
    set_sim_seed(7)
    waves = WaveEventSystem()
    ctx = _make_ctx()
    raid = WaveEventDef("Goblin Raid", 99.0, [(Goblin, 8)], "random_edge", 40)
    waves._spawn_wave(raid, ctx, advance_table=False)
    _drain(waves, ctx)

    enemies = [e for e in ctx.enemies if getattr(e, "is_alive", False)]
    assert len(enemies) == 8

    xs = [e.x for e in enemies]
    ys = [e.y for e in enemies]
    spread_tiles = max((max(xs) - min(xs)) / TILE_SIZE, (max(ys) - min(ys)) / TILE_SIZE)
    max_extent = 2 * TABLE_WAVE_CLUSTER_JITTER_TILES + 1
    assert spread_tiles <= max_extent, (
        f"random_edge wave not clustered: spread {spread_tiles:.1f} > {max_extent}")

    # The column sits on the map perimeter, not mid-map.
    for e in enemies:
        assert _edge_distance_tiles(e) <= TABLE_WAVE_CLUSTER_JITTER_TILES + 1 + 1


def test_all_edges_table_wave_is_one_column_per_edge():
    set_sim_seed(7)
    waves = WaveEventSystem()
    ctx = _make_ctx()
    horde = WaveEventDef("Goblin Horde", 99.0, [(Goblin, 16), (Wolf, 4)], "all_edges", 100)
    waves._spawn_wave(horde, ctx, advance_table=False)
    _drain(waves, ctx)

    enemies = [e for e in ctx.enemies if getattr(e, "is_alive", False)]
    assert len(enemies) == 20

    # Every enemy hugs SOME edge, and the wave overall is still map-spread.
    for e in enemies:
        assert _edge_distance_tiles(e) <= TABLE_WAVE_CLUSTER_JITTER_TILES + 1 + 1
    xs = [e.x for e in enemies]
    ys = [e.y for e in enemies]
    overall_spread = max((max(xs) - min(xs)) / TILE_SIZE, (max(ys) - min(ys)) / TILE_SIZE)
    assert overall_spread > 2 * TABLE_WAVE_CLUSTER_JITTER_TILES + 1

    # Column-ness: each enemy travels with its column — at least 3 companions
    # within the column's own jitter box (5 enemies share each edge anchor:
    # 4 goblins + 1 wolf; pairwise Chebyshev distance <= 2 * jitter).
    box = 2 * TABLE_WAVE_CLUSTER_JITTER_TILES
    for e in enemies:
        companions = sum(
            1 for other in enemies
            if other is not e
            and abs(other.x - e.x) / TILE_SIZE <= box
            and abs(other.y - e.y) / TILE_SIZE <= box
        )
        assert companions >= 3, (
            f"enemy at ({e.x:.0f},{e.y:.0f}) marches alone — "
            f"all_edges wave is not column-clustered")


# ---------------------------------------------------------------------------
# Transactional no-space (W2) preserved through the clustered path
# ---------------------------------------------------------------------------

def test_clustered_wave_no_space_is_transactional():
    set_sim_seed(7)
    world = Grid(open_tiles=set())  # nothing is walkable
    waves = WaveEventSystem()
    ctx = _make_ctx(world=world, buildings=[])
    raid = WaveEventDef("Goblin Raid", 99.0, [(Goblin, 6)], "random_edge", 40)
    waves._spawn_wave(raid, ctx, advance_table=False)
    for _ in range(10):
        waves.update(ctx, 0.05)

    assert ctx.enemies == []                       # no constructions
    assert len(waves._pending_spawns) == 6         # plan retained, in order

    world.open_tiles = None                        # space appears
    _drain(waves, ctx)
    assert len([e for e in ctx.enemies if getattr(e, "is_alive", False)]) == 6
    assert waves._pending_spawns == []


# ---------------------------------------------------------------------------
# Overflow: bosses/elites are never trimmed
# ---------------------------------------------------------------------------

def test_overflow_reservation_never_trims_bosses_or_elites():
    set_sim_seed(11)
    wave_cap = int(MAX_ALIVE_ENEMIES * WAVE_EVENT.max_enemy_cap_overflow)
    boss = GoblinWarchief(100.0, 100.0)
    elite = Goblin(132.0, 100.0)
    elite.is_elite = True
    filler = [Goblin(float(i + 1), float(i + 1)) for i in range(wave_cap)]
    ctx = _make_ctx(enemies=[boss, elite, *filler])
    waves = WaveEventSystem()
    raid = WaveEventDef("Goblin Raid", 99.0, [(Goblin, 8)], "random_edge", 40)
    waves._spawn_wave(raid, ctx, advance_table=False)
    _drain(waves, ctx)

    assert boss in ctx.enemies, "overflow trim removed a live boss"
    assert elite in ctx.enemies, "overflow trim removed a live elite"
    spawned = [e for e in ctx.enemies if e not in (boss, elite) and e not in filler]
    assert len(spawned) >= 1, "wave did not spawn despite reservation"


def test_truncated_plan_keeps_boss_class_entries():
    # Fill the map to the wave cap with ELITES (untrimmable), so the incoming
    # plan has zero normal budget: only its boss-class entries may construct.
    set_sim_seed(11)
    wave_cap = int(MAX_ALIVE_ENEMIES * WAVE_EVENT.max_enemy_cap_overflow)
    filler = []
    for i in range(wave_cap):
        e = Goblin(float(i + 1), float(i + 1))
        e.is_elite = True
        filler.append(e)
    ctx = _make_ctx(enemies=list(filler))
    waves = WaveEventSystem(difficulty=DifficultySystem(DifficultyLevel.NORMAL))
    boss_wave = WaveEventDef("Boss Wave", 99.0, [(BanditLord, 2), (Bandit, 8)],
                             "random_edge", 150)
    waves._spawn_wave(boss_wave, ctx, advance_table=False)
    _drain(waves, ctx)

    lords = [e for e in ctx.enemies
             if getattr(e, "enemy_type", "") == "bandit_lord" and getattr(e, "is_alive", False)]
    assert len(lords) == 2, (
        f"boss-class plan entries were dropped in overflow (got {len(lords)} lords)")
    assert all(e in ctx.enemies for e in filler), "an elite was trimmed in overflow"


# ---------------------------------------------------------------------------
# Schedule cannot stall on stragglers
# ---------------------------------------------------------------------------

def test_schedule_fires_next_wave_past_straggler_and_still_pays_reward():
    set_sim_seed(7)
    waves = WaveEventSystem()
    ctx = _make_ctx()
    events = ctx.event_bus._queue  # emit() queues; nothing flushes in this harness
    waves._initial_wave_done = True  # isolate the WK60 table from the scripted opener

    dt = 0.1
    # Run to just past the first table wave (2.0 min) and let it spawn fully.
    while waves.elapsed_sec < 125.0:
        waves.update(ctx, dt)
    _drain(waves, ctx, dt)
    first_wave_enemies = [e for e in ctx.enemies if getattr(e, "is_alive", False)]
    assert first_wave_enemies, "first table wave never spawned"
    first_types = {getattr(e, "enemy_type", "") for e in first_wave_enemies}

    # Leave the stragglers ALIVE and run through the second wave minute (3.75).
    while waves.elapsed_sec < 230.0:
        waves.update(ctx, dt)
    _drain(waves, ctx, dt)
    all_alive = [e for e in ctx.enemies if getattr(e, "is_alive", False)]
    assert len(all_alive) > len(first_wave_enemies), (
        "second table wave did not fire while stragglers were alive — schedule stalled")
    second_types = {getattr(e, "enemy_type", "") for e in all_alive} - first_types
    assert "wolf" in {getattr(e, "enemy_type", "") for e in all_alive}, (
        "Wolf Pack (wave 2) missing — schedule stalled on stragglers")
    _ = second_types

    # Kill everything: BOTH waves must pay out and announce wave_cleared.
    for e in ctx.enemies:
        e.hp = 0
    waves.update(ctx, dt)
    waves.update(ctx, dt)
    cleared = [e for e in events if e.get("type") == "wave_cleared"]
    cleared_names = sorted(e.get("name", "") for e in cleared)
    assert len(cleared) == 2, f"expected both waves to clear, got {cleared_names}"
    assert ctx.economy.player_gold == sum(int(e.get("reward", 0)) for e in cleared)
    assert ctx.economy.player_gold > 0
