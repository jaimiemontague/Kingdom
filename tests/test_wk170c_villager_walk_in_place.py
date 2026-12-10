"""WK170c — villagers (peasants / builder peasants) must not walk in place.

Owner playtest (Ursina, --no-llm): "I have a villager just sort of randomly
walking in place for a while. Eventually went back to the castle."

ROOT CAUSES (35-sim-min realistic soak, tmp/wk170c/before; sim-real motion —
the position genuinely oscillates, this is not a presentation artifact; the
live walk clip only advances with displayed travel, so a truly still unit
shows a frozen stride, while these units visibly stepped back and forth):

1. Shared idle spot. Every legacy ``Peasant._idle_offsets`` entry (<= 0.9
   tile from the castle center) lies INSIDE the 3x3 castle footprint, so
   ``exterior_destination_for`` repaired all of them to the same nearest
   perimeter tile. Two idle peasants walked back to one point every tick while
   crowd separation (16 px) pushed them apart: continuous back-and-forth.
   Idle peasants also stayed in ``MOVING`` forever (walk state at rest).
2. Shared work spot. Peasants repairing/building the same site all walked to
   the same repaired exterior point every tick even while WORKING -> the same
   separation tug-of-war (727-782 WORKING-jitter windows per 35-min run).
3. Builder peasants travelling to an (unwalkable) TREE tile: the A* goal remap
   in ``game/systems/pathfinding.py`` (_find_path_legacy, first
   terrain-walkable tile in a ring, ignoring building footprints) can end the
   route INSIDE a neighbouring footprint; ``follow_path(validate_step=True)``
   refuses that last step and clears the path, the replan returns the same
   route, and the builder trembles at the footprint edge at full speed
   (path ~256 px / 3 s, net ~2 px), never reaching chop range.

FIXES: per-slot idle tiles just outside the footprint + an IDLE state with a
settle tolerance (game/entities/peasant.py); work starts from wherever the
peasant first stands within reach, with reach hysteresis while WORKING
(peasant.py); builders walk to a legal tile beside the tree
(game/entities/builder_peasant.py). The pathfinding remap itself is handed
off (shared navigation infra, outside this lane).

All tests here FAIL pre-fix and pass post-fix.
"""

from __future__ import annotations

import math
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("DETERMINISTIC_SIM", "1")

import pygame

from config import SIM_TICK_HZ, TILE_SIZE
from game.entities.peasant import Peasant, PeasantState

_DT = 1.0 / float(SIM_TICK_HZ)
_WIN = int(SIM_TICK_HZ * 3)  # 3 sim-s rolling window


def _jitter_windows(trace: list[tuple[float, float]]) -> int:
    """Count non-overlapping 3-s windows with >= 24 px travelled but <= 10 px net
    (the soak's walk-in-place signature)."""
    n = 0
    for start in range(0, len(trace) - _WIN, _WIN):
        seg = trace[start:start + _WIN + 1]
        path = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(seg, seg[1:]))
        net = math.hypot(seg[-1][0] - seg[0][0], seg[-1][1] - seg[0][1])
        if path >= 24.0 and net <= 10.0:
            n += 1
    return n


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


def _castle(engine):
    return next(b for b in engine.buildings if getattr(b, "building_type", None) == "castle")


def _regular_peasants(engine) -> list:
    from game.entities.builder_peasant import BuilderPeasant

    return [p for p in engine.sim.peasants if p.is_alive and not isinstance(p, BuilderPeasant)]


def _wait_for_two_peasants(engine) -> list:
    for _ in range(int(SIM_TICK_HZ * 30)):
        engine.update(_DT)
        engine.enemies.clear()
        ps = _regular_peasants(engine)
        if len(ps) >= 2:
            return ps[:2]
    raise AssertionError("castle never spawned two peasants in 30 sim-s")


def _converge(engine, peasants, point) -> None:
    """Put both peasants on one spot with fresh routes (as after a shared trip)."""
    from game.systems.navigation import invalidate_movement_after_relocation

    for i, p in enumerate(peasants):
        p.x, p.y = point[0] + 3.0 * i, point[1]
        p.is_inside_castle = False
        invalidate_movement_after_relocation(p)
        p._exterior_destination_cache = None


def test_idle_spots_are_distinct_and_outside_the_castle():
    class _Castle:
        center_x = 4016.0
        center_y = 4016.0
        size = (3, 3)
        grid_x = 124
        grid_y = 124

    castle = _Castle()
    spots = [Peasant(0.0, 0.0)._idle_spot(castle) for _ in range(8)]
    assert len(set(spots)) == 8, f"idle slots collide: {spots}"
    left, top = castle.grid_x * TILE_SIZE, castle.grid_y * TILE_SIZE
    right, bottom = left + 3 * TILE_SIZE, top + 3 * TILE_SIZE
    for x, y in spots:
        assert not (left <= x < right and top <= y < bottom), f"idle spot {(x, y)} inside the castle footprint"


def test_idle_peasants_settle_instead_of_walking_in_place():
    """Two idle peasants arriving from the same spot: pre-fix they share one
    repaired idle point and separation-jitter (walk state) indefinitely."""
    pygame.init()
    try:
        engine = _build_engine()
        castle = _castle(engine)
        peasants = _wait_for_two_peasants(engine)
        _converge(engine, peasants, (castle.center_x + TILE_SIZE * 4.5, castle.center_y + TILE_SIZE * 0.5))

        traces = [[] for _ in peasants]
        idle_samples = [0, 0]
        samples = 0
        for t in range(int(SIM_TICK_HZ * 45)):
            engine.update(_DT)
            engine.enemies.clear()
            if t >= SIM_TICK_HZ * 15:
                samples += 1
                for i, p in enumerate(peasants):
                    traces[i].append((p.x, p.y))
                    if p.state.name == "IDLE":
                        idle_samples[i] += 1
        jit = [_jitter_windows(tr) for tr in traces]
        idle_frac = [n / samples for n in idle_samples]
        sep = math.hypot(peasants[0].x - peasants[1].x, peasants[0].y - peasants[1].y) / TILE_SIZE
        print(f"WK170C_PEASANT_IDLE jitter_windows={jit} idle_frac={[round(f, 3) for f in idle_frac]} "
              f"final_sep_tiles={sep:.2f} out={[p._idle_outside for p in peasants]}")
        assert all(p._idle_outside and p.target_building is None for p in peasants), (
            "scenario invalid: peasants were not idling outside"
        )
        assert sum(jit) == 0, f"idle peasants walk in place: {jit} jitter windows (3 s, >=24 px travelled, <=10 px net)"
        assert min(idle_frac) >= 0.9, (
            f"idle peasants are not in an idle state at rest (IDLE fraction {idle_frac}); "
            "pre-fix they stayed MOVING (walk clip) forever"
        )
        assert sep >= 1.0, f"idle peasants share one spot ({sep:.2f} tiles apart)"
    finally:
        try:
            pygame.quit()
        except Exception:
            pass


def test_peasants_sharing_a_repair_site_do_not_tug_of_war():
    """Two peasants repairing one building from the same approach: pre-fix they
    both walk to the same exterior point while WORKING -> separation jitter."""
    pygame.init()
    try:
        engine = _build_engine()
        guild = next(b for b in engine.buildings if getattr(b, "building_type", None) == "warrior_guild")
        peasants = _wait_for_two_peasants(engine)
        _converge(engine, peasants, (guild.center_x + TILE_SIZE * 3.5, guild.center_y + TILE_SIZE * 0.5))

        traces = [[] for _ in peasants]
        working = [0, 0]
        samples = 0
        for t in range(int(SIM_TICK_HZ * 30)):
            guild.hp = min(guild.hp, guild.max_hp - 150)  # sustained repair job
            engine.update(_DT)
            engine.enemies.clear()
            if t >= SIM_TICK_HZ * 8:
                samples += 1
                for i, p in enumerate(peasants):
                    traces[i].append((p.x, p.y))
                    if p.state == PeasantState.WORKING and p.target_building is guild:
                        working[i] += 1
        jit = [_jitter_windows(tr) for tr in traces]
        print(f"WK170C_PEASANT_WORK jitter_windows={jit} working_frac={[round(w / samples, 3) for w in working]}")
        assert sum(jit) == 0, f"peasants tug-of-war at the shared work spot: {jit} jitter windows"
        assert min(working) >= samples * 0.9, f"peasants not working the shared repair ({working}/{samples})"
    finally:
        try:
            pygame.quit()
        except Exception:
            pass


def test_builder_reaches_tree_beside_a_footprint():
    """A tree whose ring-scan goal remap lands on a neighbouring footprint:
    pre-fix the builder trembles at the footprint edge and never chops."""
    from game.entities.builder_peasant import BuilderPeasant, BuilderPeasantPhase
    from game.world import TileType, Visibility, World
    from game.systems.pathfinding import invalidate_blocked_cache

    world = World()
    tx, ty = 60, 60
    for y in range(ty - 8, ty + 9):
        for x in range(tx - 8, tx + 9):
            world.set_tile(x, y, TileType.GRASS)
            world.visibility[y][x] = Visibility.VISIBLE
    world.set_tile(tx, ty, TileType.TREE)

    class _Footprint:  # e.g. a plot/POI corner diagonal-adjacent to the tree
        def __init__(self, gx, gy):
            self.grid_x, self.grid_y, self.size = gx, gy, (1, 1)
            self.hp = self.max_hp = 100
            self.is_constructed = True
            self.center_x = (gx + 0.5) * TILE_SIZE
            self.center_y = (gy + 0.5) * TILE_SIZE

    blocker = _Footprint(tx - 1, ty - 1)
    plot = _Footprint(tx - 6, ty + 6)  # the builder's (unbuilt) house plot
    plot.is_constructed = False
    plot.construction_started = False
    plot.building_type = "house"
    invalidate_blocked_cache()
    # Start directly above the blocker (the soak geometry: builder (127,129),
    # blocker (127,130), tree (128,131)) so the direct step is illegal and the
    # detour route is planned to the remapped (blocked) goal.
    b = BuilderPeasant((tx - 1 + 0.5) * TILE_SIZE, (ty - 2 + 0.5) * TILE_SIZE, castle=blocker, target_building=plot)
    b._needs_departure_repair = False
    b.phase = BuilderPeasantPhase.MOVE_TO_TREE
    b._target_tree_tile = (tx, ty)
    game_state = {"world": world, "buildings": [blocker], "lumber_ops": None}

    trace = []
    chopped_at = None
    for t in range(int(SIM_TICK_HZ * 15)):
        b.update(_DT, game_state)
        trace.append((b.x, b.y))
        if b.phase == BuilderPeasantPhase.CHOPPING:
            chopped_at = t
            break
    jit = _jitter_windows(trace)
    print(f"WK170C_BUILDER chopped_at_tick={chopped_at} jitter_windows={jit} pos=({b.x:.1f},{b.y:.1f})")
    assert chopped_at is not None, (
        f"builder never reached chop range of a tree next to a footprint in 15 sim-s "
        f"(phase={b.phase}, jitter_windows={jit}) - the remapped-goal tremble"
    )
    assert jit == 0
