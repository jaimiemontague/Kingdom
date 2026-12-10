"""WK170c — guards patrol a circuit around their post (Agent 06 lane).

Owner playtest (Ursina, --no-llm): "Guards are just standing around, not
patrolling."

FINDING: patrol NEVER existed. ``game/entities/guard.py`` has documented
"Simple defensive unit: patrols around home" since its first commit
(7c707988), but every revision only walked home and stood IDLE within 2 tiles
(git log --follow: no patrol code in any version). The 35-sim-min soak showed
guards' mean max distance from home ~0.8 tile when not chasing.

FIX: a minimal, readable patrol — a square circuit PATROL_RING_TILES beyond
the home footprint (4 legal tile-center corners), a short crc32-salted dwell
at each corner, sibling guards start on different corners, combat preempts
every tick (find_target runs first) and the circuit resumes afterwards.
Deterministic (sim-ms timers, no RNG); guards first spawn at 30 s so the
change is inert in the 300-tick WK67 digest window.

These tests FAIL pre-fix (guards never leave their post) and pass post-fix.
"""

from __future__ import annotations

import math
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("DETERMINISTIC_SIM", "1")

import pygame

from config import SIM_TICK_HZ, TILE_SIZE
from game.entities.enemy import Enemy
from game.entities.guard import Guard, GuardState

_DT = 1.0 / float(SIM_TICK_HZ)


def _build_engine():
    from ai.basic_ai import BasicAI
    from game.engine import GameEngine
    from game.sim.determinism import set_sim_seed

    engine = GameEngine(headless=True)
    set_sim_seed(20261210)
    engine.ai_controller = BasicAI(llm_brain=None)
    engine.sim.spawner.spawn = lambda dt, *, buildings=None, **_kw: []  # type: ignore[assignment]
    engine.sim.lair_system.spawn_enemies = lambda dt, buildings: []  # type: ignore[assignment]
    return engine


def _guardhouse(engine):
    return next(b for b in engine.buildings if getattr(b, "building_type", None) == "guardhouse")


def _add_guards(engine, n: int) -> list[Guard]:
    from game.systems.navigation import repair_spawn_position

    gh = _guardhouse(engine)
    out = []
    for _ in range(n):
        g = Guard(gh.center_x + TILE_SIZE, gh.center_y, home_building=gh)
        assert repair_spawn_position(g, engine.world, engine.buildings, gh)
        engine.sim.guards.append(g)
        out.append(g)
    return out


def _quiet_tick(engine):
    engine.update(_DT)
    engine.enemies.clear()


def test_guards_walk_a_circuit_around_their_post():
    """2 sim-min, no enemies: every guard leaves its post, covers >= 3 distinct
    corners, keeps moving (not a statue), and siblings do not stack."""
    pygame.init()
    try:
        engine = _build_engine()
        gh = _guardhouse(engine)
        guards = _add_guards(engine, 3)
        hx, hy = float(gh.center_x), float(gh.center_y)

        ticks = int(SIM_TICK_HZ * 120)
        window = int(SIM_TICK_HZ * 10)
        max_home = [0.0] * len(guards)
        corners = [set() for _ in guards]
        moved_windows = [0] * len(guards)
        windows = 0
        last = [(g.x, g.y) for g in guards]
        path = [0.0] * len(guards)
        stacked = 0
        samples = 0
        for t in range(ticks):
            _quiet_tick(engine)
            for i, g in enumerate(guards):
                max_home[i] = max(max_home[i], math.hypot(g.x - hx, g.y - hy) / TILE_SIZE)
                path[i] += math.hypot(g.x - last[i][0], g.y - last[i][1])
                last[i] = (g.x, g.y)
                idx = getattr(g, "_patrol_index", None)
                cache = getattr(g, "_patrol_cache", None)
                if g.state == GuardState.IDLE and idx is not None and cache and cache[1]:
                    corners[i].add(int(idx - 1) % len(cache[1]))
            if t >= SIM_TICK_HZ * 20 and t % SIM_TICK_HZ == 0:
                for a in range(len(guards)):
                    for b in range(a + 1, len(guards)):
                        samples += 1
                        if math.hypot(guards[a].x - guards[b].x, guards[a].y - guards[b].y) < TILE_SIZE:
                            stacked += 1
            if (t + 1) % window == 0 and t >= SIM_TICK_HZ * 20:
                windows += 1
                for i in range(len(guards)):
                    if path[i] >= TILE_SIZE * 2:
                        moved_windows[i] += 1
                path = [0.0] * len(guards)
            elif (t + 1) % window == 0:
                path = [0.0] * len(guards)

        visited = [int(getattr(g, "patrol_corners_visited", 0)) for g in guards]
        print(f"WK170C_GUARD max_home_tiles={[round(m, 1) for m in max_home]} "
              f"corners_visited={visited} distinct={[len(c) for c in corners]} "
              f"moved_windows={moved_windows}/{windows} stacked={stacked}/{samples}")
        for i, g in enumerate(guards):
            assert max_home[i] >= 3.0, (
                f"guard {g.entity_id} never left its post (max {max_home[i]:.1f} tiles from home; "
                "pre-fix guards stand within ~1 tile)"
            )
            assert len(corners[i]) >= 3 and visited[i] >= 6, (
                f"guard {g.entity_id} covered {len(corners[i])} distinct corners / {visited[i]} "
                "arrivals in 2 sim-min — not walking a circuit"
            )
            assert moved_windows[i] >= windows - 2, (
                f"guard {g.entity_id} stood still in {windows - moved_windows[i]} of {windows} "
                "10-s windows after the first round started"
            )
        assert stacked <= samples * 0.05, f"sibling guards stack on one spot ({stacked}/{samples} samples)"
    finally:
        try:
            pygame.quit()
        except Exception:
            pass


def test_patrolling_guard_fights_then_resumes_circuit():
    """Combat preempts the patrol; after the kill the guard resumes its round."""
    pygame.init()
    try:
        engine = _build_engine()
        (guard,) = _add_guards(engine, 1)
        for _ in range(int(SIM_TICK_HZ * 20)):
            _quiet_tick(engine)
        assert getattr(guard, "_patrol_index", None) is not None, "patrol never started"

        goblin = Enemy(guard.x + TILE_SIZE * 3, guard.y, "goblin")
        engine.enemies.append(goblin)
        engaged = False
        for _ in range(int(SIM_TICK_HZ * 20)):
            engine.update(_DT)
            if guard.target is goblin:
                engaged = True
            if engaged and not goblin.is_alive:
                break
        assert engaged, "guard ignored a goblin 3 tiles away while patrolling"
        if goblin.is_alive:
            goblin.hp = 0
        engine.enemies.clear()

        before = guard.patrol_corners_visited
        for _ in range(int(SIM_TICK_HZ * 25)):
            _quiet_tick(engine)
        assert guard.target is None
        assert guard.patrol_corners_visited >= before + 2, (
            f"guard did not resume its circuit after the fight "
            f"({before} -> {guard.patrol_corners_visited} corners in 25 sim-s)"
        )
    finally:
        try:
            pygame.quit()
        except Exception:
            pass


def test_patrol_waypoints_are_legal_and_siblings_start_apart():
    pygame.init()
    try:
        from game.sim.placement import is_legal_point
        from game.systems.pathfinding import blocked_tiles_for

        engine = _build_engine()
        a, b = _add_guards(engine, 2)
        wa = a._patrol_waypoints(engine.world, engine.buildings)
        wb = b._patrol_waypoints(engine.world, engine.buildings)
        assert wa == wb and len(wa) >= 3, f"waypoints differ or too few: {wa} vs {wb}"
        blocked = blocked_tiles_for(engine.buildings)
        assert all(is_legal_point(engine.world, blocked, p) for p in wa)
        assert a._patrol_ordinal() % len(wa) != b._patrol_ordinal() % len(wa), (
            "consecutively spawned guards start on the same corner"
        )
    finally:
        try:
            pygame.quit()
        except Exception:
            pass
