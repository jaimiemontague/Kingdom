"""WK170c — a ranger must not "tweak back and forth" on a POI (Agent 06 lane).

Owner playtest (Ursina, --no-llm): "a ranger that's just sort of tweaking back
and forth, right on the campsite" (an Abandoned Camp POI).

ROOT CAUSE (reproduced in the realistic soak, seed 3 @ 17-40 s: ranger
``MOVING|explore_frontier`` on tile (117,117) beside a treasure-cache POI at
(117,116), 180-192 px travelled per 3 s with ~0 net, 23+ s):

* The explore target was an unwalkable black-fog tile (lake). The A* goal
  remap in ``game/systems/pathfinding.py::_find_path_legacy`` picks the first
  TERRAIN-walkable tile in a ring and ignores building footprints, so it
  chose the POI tile; A* accepts a blocked goal as the endpoint.
* ``Hero.update`` -> ``follow_path(validate_step=True)`` refuses the step into
  the footprint and clears the path; the replan returns the identical route
  whose first waypoint is the hero's own tile center -> 16 px back-and-forth at
  full speed, forever.
* The WK2 stuck detector counts any >= 0.25-tile displacement as progress, so
  every swing re-armed it and recovery never fired.
* Separately, visit_poi trips to >= 3x3 POIs (footprint blocked, center >= 1.5
  tiles from any walkable tile) could never meet the 1.5-tile arrival test.

FIX (AI lane): net-progress stall detection in ``ai/behaviors/stuck_recovery``
(no progress out of a 1-tile circle for 4 s while the goal is unchanged and
> 1.5 tiles away) ends ambient/explore trips as "reached as close as possible"
(goal area remembered so frontier/POI pickers skip it; a live ambient trip is
consumed with its normal dwell + cooldowns), committed tasks enter the WK2
ladder; footprint-reach arrival for visit_poi to >= 3x3 POIs in
``ai/behaviors/movement``. The pathfinding remap is handed off (shared infra).

These tests FAIL pre-fix and pass post-fix.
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


def _add_poi(engine, poi_type: str, gx: int, gy: int):
    from game.entities.poi import POI_DEFINITIONS, PointOfInterest
    from game.systems.pathfinding import invalidate_blocked_cache

    poi = PointOfInterest(gx, gy, POI_DEFINITIONS[poi_type])
    poi.is_discovered = True
    poi.is_interacted = True  # keep POI interactions (loot/combat spawns) out of the measurement
    poi.is_depleted = False
    engine.buildings.append(poi)
    engine.sim.pois.append(poi)
    invalidate_blocked_cache()
    return poi


def _add_ranger(engine, x: float, y: float) -> Hero:
    h = Hero(x, y, hero_class="ranger", hero_id="wk170c_ranger", name="Wk170cRanger")
    h.home_building = next(b for b in engine.buildings if getattr(b, "building_type", None) == "ranger_guild")
    h.gold = 0
    h.next_meal_due_ms = _NO_HUNGER_MS
    engine.heroes.append(h)
    return h


def test_remapped_goal_on_poi_tile_does_not_pingpong():
    """The soak geometry: explore target in a lake whose first walkable ring
    tile (radius 4) is a 1x1 POI. Pre-fix: endless 16 px ping-pong beside the
    POI (WK2 detector re-armed by every swing)."""
    from game.systems.pathfinding import invalidate_blocked_cache
    from game.world import TileType

    pygame.init()
    try:
        engine = _build_engine()
        castle = _castle(engine)
        wx, wy = int(castle.grid_x) + 24, int(castle.grid_y) - 16   # lake center W
        _clear_area(engine, wx - 9, wy - 12, wx + 6, wy + 6)
        for y in range(wy - 3, wy + 4):
            for x in range(wx - 3, wx + 4):
                engine.world.set_tile(x, y, TileType.WATER)
        poi = _add_poi(engine, "poi_treasure_cache", wx - 4, wy - 4)  # first radius-4 ring tile
        invalidate_blocked_cache()

        hero = _add_ranger(engine, (wx - 4 + 0.5) * TILE_SIZE, (wy - 8 + 0.5) * TILE_SIZE)
        goal = ((wx + 0.5) * TILE_SIZE, (wy + 0.5) * TILE_SIZE)
        hero.set_target_position(*goal)
        hero.target = {"type": "explore_frontier"}
        hero.state = HeroState.MOVING
        hero._frontier_commit_until_ms = 0

        # Longest stretch MOVING toward this goal without leaving a 1-tile circle.
        anchor = None
        anchor_t = 0
        longest = 0
        resolved_at = None
        for t in range(int(SIM_TICK_HZ * 20)):
            engine.update(_DT)
            engine.enemies.clear()
            hero.next_meal_due_ms = _NO_HUNGER_MS
            toward_goal = hero.state == HeroState.MOVING and hero.target_position == goal
            if toward_goal:
                if anchor is None or math.hypot(hero.x - anchor[0], hero.y - anchor[1]) >= TILE_SIZE:
                    anchor, anchor_t = (hero.x, hero.y), t
                longest = max(longest, t - anchor_t)
            else:
                anchor = None
                if resolved_at is None and t > 0:
                    resolved_at = t
        longest_s = longest / float(SIM_TICK_HZ)
        near = math.hypot(hero.x - poi.center_x, hero.y - poi.center_y) / TILE_SIZE
        print(f"WK170C_POI_PINGPONG longest_no_progress_s={longest_s:.2f} resolved_at_tick={resolved_at} "
              f"resolutions={getattr(hero, 'unreachable_resolutions', 0)} hero_to_poi_tiles={near:.2f}")
        assert longest_s <= 5.0, (
            f"ranger oscillated beside the POI for {longest_s:.1f} s without net progress toward an "
            "unreachable goal (pre-fix: the whole 20 s window)"
        )
        assert int(getattr(hero, "unreachable_resolutions", 0)) >= 1
        # The goal area is remembered: the frontier picker skips it now.
        from ai.behaviors.stuck_recovery import unreachable_goal_blocked

        assert unreachable_goal_blocked(hero, wx, wy)
    finally:
        try:
            pygame.quit()
        except Exception:
            pass


def test_visit_to_large_poi_arrives_at_its_footprint():
    """visit_poi to a 4x4 POI center: arrival at the footprint edge, no
    standing-still-in-MOVING stall first (pre-fix: never within 1.5 tiles of
    the center; only the WK2 stuck ladder eventually nudged the hero)."""
    pygame.init()
    try:
        engine = _build_engine()
        castle = _castle(engine)
        gx, gy = int(castle.grid_x) + 22, int(castle.grid_y) - 18
        _clear_area(engine, gx - 10, gy - 4, gx + 8, gy + 8)
        poi = _add_poi(engine, "poi_graveyard", gx, gy)
        assert tuple(poi.size) == (4, 4)
        hero = _add_ranger(engine, (gx - 8 + 0.5) * TILE_SIZE, (gy + 1 + 0.5) * TILE_SIZE)
        hero.set_target_position(float(poi.center_x), float(poi.center_y))
        hero.target = {"type": "visit_poi", "poi": poi}
        hero.state = HeroState.MOVING

        left, top = gx * TILE_SIZE, gy * TILE_SIZE
        right, bottom = left + 4 * TILE_SIZE, top + 4 * TILE_SIZE
        first_adjacent = None
        arrived = None
        stuck_events = 0
        for t in range(int(SIM_TICK_HZ * 20)):
            engine.update(_DT)
            engine.enemies.clear()
            hero.next_meal_due_ms = _NO_HUNGER_MS
            dx = max(left - hero.x, 0.0, hero.x - right)
            dy = max(top - hero.y, 0.0, hero.y - bottom)
            # Standing on a tile beside the footprint (center 0.5 tile from the
            # edge; diagonal corner tiles ~0.71) = as close as the hero can get.
            if first_adjacent is None and math.hypot(dx, dy) <= TILE_SIZE * 1.05:
                first_adjacent = t
            if getattr(hero, "stuck_active", False):
                stuck_events += 1
            tgt = hero.target
            if arrived is None and not (isinstance(tgt, dict) and tgt.get("type") == "visit_poi"):
                arrived = t
                break
        print(f"WK170C_POI_VISIT first_adjacent_tick={first_adjacent} arrived_tick={arrived} "
              f"stuck_ticks={stuck_events}")
        assert first_adjacent is not None and arrived is not None, "hero never reached/finished the POI visit"
        wait_s = (arrived - first_adjacent) / float(SIM_TICK_HZ)
        assert wait_s <= 0.5 and stuck_events == 0, (
            f"hero stood at the POI footprint for {wait_s:.2f} s (stuck ticks {stuck_events}) before the "
            "visit completed - the 1.5-tile center arrival is unreachable for a 4x4 footprint"
        )
    finally:
        try:
            pygame.quit()
        except Exception:
            pass


def test_ambient_trip_marked_unreachable_is_consumed_with_dwell():
    """A stalled ambient trip is consumed (dwell + target cooldown) instead of
    being re-published forever by daily_life's hold path."""
    from ai.behaviors import daily_life

    class _Hero:
        hero_id = "wk170c_unit"
        name = "Unit"
        x, y = 100.0, 100.0
        state = HeroState.IDLE
        target_position = None
        target = None
        hp = max_hp = 100
        health_percent = 1.0
        is_inside_building = False

        def distance_to(self, x, y):
            return math.hypot(self.x - x, self.y - y)

    hero = _Hero()
    daily_life.reset_ambient_memory(hero.hero_id)
    mem = daily_life.get_ambient_memory(hero)
    mem.update({
        "active_motive": "poi_scout", "active_target_key": "poi:x", "active_target_xy": (900.0, 900.0),
        "active_primitive": "visit_poi", "trip_issued": True, "issued_target_position": (900.0, 900.0),
    })
    assert not daily_life._ambient_trip_arrived(hero, mem)
    assert daily_life.mark_trip_reached_unreachable(hero)
    assert daily_life._ambient_trip_arrived(hero, mem)

    class _AI:
        def record_decision(self, *a, **k):
            pass

        def set_intent(self, *a, **k):
            pass

        def _debug_log(self, *a, **k):
            pass

    assert daily_life._consume_arrived_ambient_trip(_AI(), hero, mem, now_ms=50_000)
    assert mem["active_motive"] == "" and mem["linger_until_ms"] > 50_000
    assert mem["target_cooldowns"].get("poi:x", 0) > 50_000
    assert mem.get("arrived_unreachable_xy") is None
    daily_life.reset_ambient_memory(hero.hero_id)
