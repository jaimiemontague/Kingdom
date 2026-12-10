"""WK170f — a ranger in the wild must not pace back and forth in one spot.

Owner playtest (``python main.py --no-llm``): "every once in a while a ranger in
the wild will sort of go back and forth in one spot — doesn't last long but it
is buggy."

Oscillation signature (same as the realistic soak): >= 3 heading reversals
(turn > 120 deg between consecutive >= 0.5 px steps) inside a 2-sim-second
window while the net displacement over that window is < 0.5 tile.

Two mover root causes, both reproduced in the 35-sim-min NORMAL soak (enemies +
gold) and both "self-recovering" only because a stall detector eventually fired:

1. Refused-step ping-pong. An explore target on unwalkable terrain is remapped
   by the planner to the first terrain-walkable ring tile, which can lie inside
   a POI/lair footprint; A* accepts a blocked goal as the endpoint.
   ``follow_path(validate_step=True)`` refuses that last step and wipes the
   path; the identical cached replan starts at the current tile's center BEHIND
   the hero -> 16 px back and forth at full speed until the WK170c 4 s
   net-progress detector ended the trip. WK170c bounded it; this removes it:
   the trajectory up to the refusal is unchanged (so proximity arrivals such as
   2x2 POI visits see the same positions), but a refused step into an
   unenterable LAST tile now spends the route (``Hero._note_refused_final_step``
   / ``_route_spent``: no replan walks the hero back), and
   ``movement.handle_moving`` treats the end of a route that cannot reach its
   goal tile as "arrived as close as possible" for ambient trips.

2. Direct-steer threshold flip. Far goals (> 20 tiles, > 12 in black fog) use
   direct steering; on crossing under the threshold the hero plans a route
   whose first waypoint is its own tile center, often BEHIND it. Stepping back
   re-crossed the threshold, direct steering stepped forward again: a 2 px
   per-tick vibration in place. Fix: hysteresis — a hero already following a
   route to the same goal tile keeps following it.

These tests fail on the pre-fix code and pass post-fix.
"""

from __future__ import annotations

import math
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("DETERMINISTIC_SIM", "1")

import pygame

from config import SIM_TICK_HZ, TILE_SIZE
from game.entities.hero import Hero, HeroState

_DT = 1.0 / float(SIM_TICK_HZ)
_NO_HUNGER_MS = 10**12
_WIN = int(SIM_TICK_HZ * 2)  # 2 sim-seconds


def oscillation_events(samples: list[tuple[float, float]], *, win: int = _WIN,
                       min_reversals: int = 3, net_px: float = TILE_SIZE * 0.5) -> int:
    """Count oscillation episodes (merged runs of signature windows) in a track."""
    revs = [0] * len(samples)
    last = None
    for i in range(1, len(samples)):
        sx = samples[i][0] - samples[i - 1][0]
        sy = samples[i][1] - samples[i - 1][1]
        step = math.hypot(sx, sy)
        if step < 0.5:
            continue
        if last is not None and (sx * last[0] + sy * last[1]) / (step * last[2]) < -0.5:
            revs[i] = 1
        last = (sx, sy, step)
    episodes = 0
    in_episode = False
    for i in range(win, len(samples)):
        x0, y0 = samples[i - win]
        hit = (sum(revs[i - win + 1:i + 1]) >= min_reversals
               and math.hypot(samples[i][0] - x0, samples[i][1] - y0) < net_px)
        if hit and not in_episode:
            episodes += 1
        in_episode = hit
    return episodes


def _reversals(samples: list[tuple[float, float]]) -> int:
    count = 0
    last = None
    for i in range(1, len(samples)):
        sx = samples[i][0] - samples[i - 1][0]
        sy = samples[i][1] - samples[i - 1][1]
        step = math.hypot(sx, sy)
        if step < 0.5:
            continue
        if last is not None and (sx * last[0] + sy * last[1]) / (step * last[2]) < -0.5:
            count += 1
        last = (sx, sy, step)
    return count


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


def _clear_area(engine, x0, y0, x1, y1):
    from game.systems.pathfinding import blocked_tiles_for
    from game.world import TileType, Visibility

    blocked = blocked_tiles_for(engine.buildings)
    world = engine.world
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            assert (x, y) not in blocked, f"test area overlaps a building at {(x, y)}"
            world.set_tile(x, y, TileType.GRASS)
            world.visibility[y][x] = Visibility.VISIBLE


def _add_ranger(engine, x: float, y: float, hero_id: str) -> Hero:
    h = Hero(x, y, hero_class="ranger", hero_id=hero_id, name=hero_id)
    h.home_building = next(b for b in engine.buildings if getattr(b, "building_type", None) == "ranger_guild")
    h.gold = 0
    h.next_meal_due_ms = _NO_HUNGER_MS
    engine.heroes.append(h)
    return h


def test_unreachable_explore_goal_beside_poi_does_not_pace():
    """Mechanism 1 (soak: seed 3 @ 12-16 s, ranger MOVING|explore_frontier beside
    a treasure-cache POI). The goal is in a lake; the planner's remap lands on a
    1x1 POI tile. Pre-fix: ~4 s of 16 px pacing (signature episode) until the
    WK170c detector fired. Post-fix: walk to the last enterable tile, done."""
    from game.entities.poi import POI_DEFINITIONS, PointOfInterest
    from game.systems.pathfinding import invalidate_blocked_cache
    from game.world import TileType

    pygame.init()
    try:
        engine = _build_engine()
        castle = _castle(engine)
        wx, wy = int(castle.grid_x) + 24, int(castle.grid_y) - 16   # lake center
        _clear_area(engine, wx - 9, wy - 12, wx + 6, wy + 6)
        for y in range(wy - 3, wy + 4):
            for x in range(wx - 3, wx + 4):
                engine.world.set_tile(x, y, TileType.WATER)
        # (wx-4, wy-4) is the planner's first radius-4 remap candidate.
        poi = PointOfInterest(wx - 4, wy - 4, POI_DEFINITIONS["poi_treasure_cache"])
        poi.is_discovered = True
        poi.is_interacted = True
        poi.is_depleted = False
        engine.buildings.append(poi)
        engine.sim.pois.append(poi)
        invalidate_blocked_cache()

        hero = _add_ranger(engine, (wx - 4 + 0.5) * TILE_SIZE, (wy - 8 + 0.5) * TILE_SIZE, "wk170f_pace")
        goal = ((wx + 0.5) * TILE_SIZE, (wy + 0.5) * TILE_SIZE)
        hero.set_target_position(*goal)
        hero.target = {"type": "explore_frontier"}
        hero._frontier_commit_until_ms = 0

        track: list[tuple[float, float]] = []
        trip_end_t = None
        still_run = longest_still = 0
        for t in range(int(SIM_TICK_HZ * 8)):
            engine.update(_DT)
            engine.enemies.clear()
            hero.next_meal_due_ms = _NO_HUNGER_MS
            on_trip = hero.state == HeroState.MOVING and hero.target_position == goal
            if on_trip:
                # Count standing still only once the walk has begun (the first
                # route waits on the legacy replan throttle at sim t=0).
                moved = bool(track) and math.hypot(hero.x - track[0][0], hero.y - track[0][1]) > 0.1
                if moved and math.hypot(hero.x - track[-1][0], hero.y - track[-1][1]) < 0.1:
                    still_run += 1
                    longest_still = max(longest_still, still_run)
                else:
                    still_run = 0
                track.append((hero.x, hero.y))
            elif trip_end_t is None:
                trip_end_t = t
                break
        events = oscillation_events(track)
        revs = _reversals(track)
        edge_gap = (wy - 4) * TILE_SIZE - hero.y   # px short of the POI footprint's top edge
        print(f"WK170F_POI_PACE events={events} reversals={revs} trip_end_tick={trip_end_t} "
              f"longest_still_ticks={longest_still} edge_gap_px={edge_gap:.2f} "
              f"resolutions={getattr(hero, 'unreachable_resolutions', 0)}")
        assert events == 0, f"ranger paced back and forth beside the POI ({events} signature episode(s))"
        assert revs == 0, f"{revs} heading reversals on a straight walk to an unreachable goal"
        assert trip_end_t is not None, "the unreachable explore trip never ended"
        assert longest_still <= int(SIM_TICK_HZ * 0.25), (
            f"hero stood {longest_still} ticks in MOVING at the end of its route before the trip ended")
        assert 0.0 < edge_gap <= 2.5, "same closest approach as pre-fix: stopped at the footprint edge"
        assert int(getattr(hero, "unreachable_resolutions", 0)) >= 1
        from ai.behaviors.stuck_recovery import unreachable_goal_blocked

        assert unreachable_goal_blocked(hero, wx, wy), "frontier pickers must skip the unreachable goal"
    finally:
        try:
            pygame.quit()
        except Exception:
            pass


def test_direct_steer_threshold_crossing_does_not_vibrate():
    """Mechanism 2 (soak: seed 7 @ 803 s, MOVING|patrol, 2 px per-tick flip for
    2.6 s+). A far goal straight north, placed so the 20-tile direct-steer
    threshold is crossed 12 px past a tile center (the route's first waypoint
    is behind the hero and beyond follow_path's 10 px pop radius)."""
    pygame.init()
    try:
        engine = _build_engine()
        castle = _castle(engine)
        cx, ty = int(castle.grid_x) + 30, int(castle.grid_y) - 8   # hero column / crossing tile row
        _clear_area(engine, cx - 2, ty - 26, cx + 2, ty + 6)
        # dist <= 20 tiles first holds at y <= ty*32 + 4 (12 px north of tile ty's
        # center). The +1 px start makes the 2 px/tick walk cross it at ty*32 + 3,
        # so the back-step lands 11 px from the waypoint (> follow_path's 10 px pop
        # radius) and re-crosses the threshold — the soak's exact geometry.
        hero = _add_ranger(engine, (cx + 0.5) * TILE_SIZE, (ty + 4 + 0.5) * TILE_SIZE + 1.0, "wk170f_flip")
        goal = ((cx + 0.5) * TILE_SIZE, float(ty * TILE_SIZE + 4 - 20 * TILE_SIZE))
        hero.set_target_position(*goal)
        hero.target = {"type": "patrol"}

        track: list[tuple[float, float]] = []
        arrived = False
        for _ in range(int(SIM_TICK_HZ * 10)):
            engine.update(_DT)
            engine.enemies.clear()
            hero.next_meal_due_ms = _NO_HUNGER_MS
            if hero.state == HeroState.MOVING and hero.target_position == goal:
                track.append((hero.x, hero.y))
            else:
                arrived = math.hypot(hero.x - goal[0], hero.y - goal[1]) <= TILE_SIZE * 1.5
                break
        events = oscillation_events(track)
        revs = _reversals(track)
        print(f"WK170F_THRESHOLD_FLIP events={events} reversals={revs} arrived={arrived} "
              f"ticks={len(track)} resolutions={getattr(hero, 'unreachable_resolutions', 0)}")
        assert events == 0, f"hero vibrated at the direct-steer threshold ({events} signature episode(s))"
        # At most ONE back-step to the route's first waypoint (back + forward =
        # 2 reversals); pre-fix this flipped every tick until a detector fired.
        assert revs <= 2, f"{revs} heading reversals on a straight 24-tile walk"
        assert arrived, "the patrol trip must end by arriving, not by a stall-detector bail-out"
        assert int(getattr(hero, "unreachable_resolutions", 0)) == 0
    finally:
        try:
            pygame.quit()
        except Exception:
            pass


def test_small_poi_visit_still_arrives_from_every_side():
    """Guard: a 2x2 POI (the abandoned camp) is reached only by walking toward
    its blocked center tile up to the footprint edge (adjacent tile centers are
    >= 1.58 tiles from the center). The fix must keep that approach — the visit
    ARRIVES (no 'unreachable' resolution, no pacing) orthogonally and diagonally."""
    from game.entities.poi import POI_DEFINITIONS, PointOfInterest
    from game.systems.pathfinding import invalidate_blocked_cache

    pygame.init()
    try:
        for label, (dx, dy) in (("orthogonal", (7, 1)), ("diagonal", (5, 5))):
            engine = _build_engine()
            castle = _castle(engine)
            gx, gy = int(castle.grid_x) + 24, int(castle.grid_y) - 20
            _clear_area(engine, gx - 3, gy - 3, gx + 9, gy + 9)
            poi = PointOfInterest(gx, gy, POI_DEFINITIONS["poi_abandoned_camp"])
            assert tuple(poi.size) == (2, 2)
            poi.is_discovered = True
            poi.is_interacted = True
            poi.is_depleted = False
            engine.buildings.append(poi)
            engine.sim.pois.append(poi)
            invalidate_blocked_cache()
            hero = _add_ranger(engine, (gx + dx + 0.5) * TILE_SIZE, (gy + dy + 0.5) * TILE_SIZE,
                               f"wk170f_camp_{label}")
            goal = ((gx + 1.0) * TILE_SIZE, (gy + 1.0) * TILE_SIZE)   # 2x2 center = tile corner
            hero.set_target_position(*goal)
            hero.target = {"type": "visit_poi", "poi": poi}

            track: list[tuple[float, float]] = []
            ended = False
            for _ in range(int(SIM_TICK_HZ * 8)):
                engine.update(_DT)
                engine.enemies.clear()
                hero.next_meal_due_ms = _NO_HUNGER_MS
                tgt = hero.target
                if isinstance(tgt, dict) and tgt.get("type") == "visit_poi":
                    track.append((hero.x, hero.y))
                else:
                    ended = True
                    break
            d_tiles = math.hypot(hero.x - goal[0], hero.y - goal[1]) / TILE_SIZE
            print(f"WK170F_CAMP_VISIT {label} ended={ended} ticks={len(track)} d_center_tiles={d_tiles:.2f} "
                  f"events={oscillation_events(track)} resolutions={getattr(hero, 'unreachable_resolutions', 0)}")
            assert ended, f"{label}: the camp visit never completed"
            assert d_tiles <= 1.5, f"{label}: visit ended {d_tiles:.2f} tiles from the camp center"
            assert int(getattr(hero, "unreachable_resolutions", 0)) == 0, f"{label}: resolved as unreachable"
            assert oscillation_events(track) == 0
    finally:
        invalidate_blocked_cache()
        try:
            pygame.quit()
        except Exception:
            pass


def test_refused_final_step_spends_route_contract():
    """Unit: a refused step into an unenterable LAST tile spends the route (goal
    kept, no replan while the tile stays unenterable); a refusal toward an
    enterable tile, or by a hero trapped on an illegal tile, keeps the legacy
    replan."""
    from game.systems.pathfinding import invalidate_blocked_cache
    from game.world import TileType

    class _B:
        def __init__(self, gx, gy, w, h):
            self.grid_x, self.grid_y, self.size = gx, gy, (w, h)
            self.hp = 10
            self.is_constructed = True
            self.building_type = "wk170f_block"

    pygame.init()
    try:
        engine = _build_engine()
        castle = _castle(engine)
        gx, gy = int(castle.grid_x) + 30, int(castle.grid_y) - 20
        _clear_area(engine, gx, gy, gx + 6, gy)
        world = engine.world
        world.set_tile(gx + 6, gy, TileType.WATER)
        block = _B(gx + 4, gy, 2, 1)   # tiles (gx+4, gy) and (gx+5, gy) blocked
        with_block = list(engine.buildings) + [block]
        invalidate_blocked_cache()

        def c(x):
            return ((x + 0.5) * TILE_SIZE, (gy + 0.5) * TILE_SIZE)

        # A hero standing on an illegal tile (trapped in a footprint) refuses every
        # step: never "route spent" — keep the legacy replan / trapped recovery.
        trapped = Hero((gx + 4.5) * TILE_SIZE, (gy + 0.5) * TILE_SIZE, hero_class="ranger",
                       hero_id="wk170f_trapped", name="Trapped")
        trapped._note_refused_final_step(c(gx + 5), world, with_block, (gx + 5, gy))
        assert trapped._path_goal is None and trapped._route_short_goal is None

        hero = Hero((gx + 4) * TILE_SIZE - 1.0, (gy + 0.5) * TILE_SIZE, hero_class="ranger",
                    hero_id="wk170f_spent", name="Spent")
        # Refused toward an ENTERABLE tile: legacy replan (nothing recorded).
        hero._path_goal = None
        hero._note_refused_final_step(c(gx + 2), world, with_block, (gx + 2, gy))
        assert hero._path_goal is None and hero._route_short_goal is None
        # Refused into the footprint: route spent, goal key kept, stop point recorded.
        hero._note_refused_final_step(c(gx + 4), world, with_block, (gx + 4, gy))
        assert hero._path_goal == (gx + 4, gy)
        assert hero._route_short_goal == ((gx + 4, gy), hero.x, hero.y, (gx + 4, gy))
        assert hero._route_spent(world, with_block, (gx + 4, gy))
        assert not hero._route_spent(world, with_block, (gx + 3, gy)), "a new goal replans"
        # Footprint gone -> the replan is re-enabled.
        invalidate_blocked_cache()
        assert not hero._route_spent(world, list(engine.buildings), (gx + 4, gy))
    finally:
        invalidate_blocked_cache()
        try:
            pygame.quit()
        except Exception:
            pass


def test_short_route_arrival_requires_route_end_and_spares_committed_work():
    """Unit: the 'arrived as close as possible' test needs the same goal tile, an
    exhausted path and the hero at the route end; committed trips (quest/bounty/
    rescue payloads) are never resolved by it."""
    from ai.behaviors.movement import _route_end_reached_short_of_goal
    from ai.behaviors.stuck_recovery import _resolve_ambient_stall

    hero = Hero(100.0, 100.0, hero_class="ranger", hero_id="wk170f_unit", name="Unit")
    hero.target_position = (500.0, 500.0)
    goal_tile = (int(500.0 // TILE_SIZE), int(500.0 // TILE_SIZE))
    hero._route_short_goal = (goal_tile, 104.0, 100.0, (5, 4))
    hero.path = []
    assert _route_end_reached_short_of_goal(hero)
    hero.path = [(120.0, 100.0)]
    assert not _route_end_reached_short_of_goal(hero), "route not walked yet"
    hero.path = []
    hero.x = 100.0 + TILE_SIZE
    assert not _route_end_reached_short_of_goal(hero), "path wiped mid-route is not arrival"
    hero.x = 100.0
    hero.target_position = (900.0, 500.0)
    assert not _route_end_reached_short_of_goal(hero), "a different goal tile is not this route"
    hero._route_short_goal = None
    assert not _route_end_reached_short_of_goal(hero)

    class _AI:
        def record_decision(self, *a, **k):
            pass

    hero.state = HeroState.MOVING
    hero.target_position = (500.0, 500.0)
    hero.target = {"type": "patrol", "quest_id": "q1"}
    assert not _resolve_ambient_stall(_AI(), hero, 1_000)
    assert hero.state == HeroState.MOVING and hero.target_position == (500.0, 500.0)
