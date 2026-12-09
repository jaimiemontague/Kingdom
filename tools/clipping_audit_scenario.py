"""WK150 deterministic unit/building clipping-audit fixture.

This module mutates a live ``GameEngine`` only when called by the dedicated capture
tool.  It deliberately does not add a production scenario or change gameplay code.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import math
from typing import Any, Iterable

from config import MAP_HEIGHT, MAP_WIDTH, TILE_SIZE
from game.content.buildings import BUILDING_DEFS
from game.entities.hero import Hero
from game.entities.neutral_buildings import Farm, House


SEED = 3
FIXED_DT = 0.05
CAPTURE_EVERY_TICKS = 60
FULL_TICKS = 24_000
FULL_SHOTS = 400
BUILDING_GAP_TILES = 1
ROW_WIDTH_TILES = 36

HERO_COUNTS: dict[str, int] = {
    "warrior": 6,
    "ranger": 6,
    "rogue": 6,
    "wizard": 6,
    "cleric": 6,
}
HOME_BY_CLASS: dict[str, str] = {
    "warrior": "warrior_guild",
    "ranger": "ranger_guild",
    "rogue": "rogue_guild",
    "wizard": "wizard_guild",
    "cleric": "temple",
}


@dataclass(frozen=True, slots=True)
class CameraPose:
    key: str
    label: str
    yaw_deg: float
    pitch_deg: float
    span_tiles: float
    focus_kind: str = "base"


@dataclass(frozen=True, slots=True)
class FixtureResult:
    castle: Any
    district_bounds: tuple[int, int, int, int]
    building_counts: dict[str, int]
    hero_counts: dict[str, int]


_COMPASS: tuple[tuple[str, float], ...] = (
    ("n", 0.0),
    ("ne", 45.0),
    ("e", 90.0),
    ("se", 135.0),
    ("s", 180.0),
    ("sw", 225.0),
    ("w", 270.0),
    ("nw", 315.0),
)

CAMERA_POSES: tuple[CameraPose, ...] = tuple(
    CameraPose(f"normal_{key}", f"Normal {key.upper()}", yaw, 42.0, 48.0)
    for key, yaw in _COMPASS
) + tuple(
    CameraPose(f"low_{key}", f"Low sector {key.upper()}", yaw, 25.0, 20.0, f"sector_{key}")
    for key, yaw in _COMPASS
) + (
    CameraPose("overview_top", "Near top-down overview", 0.0, 82.0, 56.0),
    CameraPose("dense_heroes", "Densest hero-cluster candidate", 35.0, 35.0, 8.0, "dense_heroes"),
    CameraPose("smallest_clearance", "Smallest signed clearance", 145.0, 31.0, 8.0, "smallest_clearance"),
    CameraPose("priority_candidate", "Highest-priority candidate", 255.0, 27.0, 7.0, "priority_candidate"),
)

PROOF_POSE_INDICES: tuple[int, ...] = tuple(range(20))


def active_building_types() -> tuple[str, ...]:
    """Return the locked non-lair/non-POI registry in registry order."""
    return tuple(
        key
        for key, definition in BUILDING_DEFS.items()
        if not definition.is_lair and not definition.is_poi
    )


def expected_building_counts() -> dict[str, int]:
    counts = {key: 1 for key in active_building_types()}
    counts.update({"house": 20, "farm": 10, "food_stand": 10})
    return counts


def _building_key(building: Any) -> str:
    raw = getattr(building, "building_type", "")
    return str(getattr(raw, "value", raw) or "").strip().lower()


def _rect_for(building: Any) -> tuple[int, int, int, int]:
    width, height = getattr(building, "size", (1, 1))
    x0 = int(getattr(building, "grid_x"))
    y0 = int(getattr(building, "grid_y"))
    return x0, y0, x0 + int(width) - 1, y0 + int(height) - 1


def _rect_gap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> int:
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    dx = max(0, bx0 - ax1, ax0 - bx1)
    dy = max(0, by0 - ay1, ay0 - by1)
    return max(dx, dy)


def _row_pack_specs(specs: Iterable[tuple[str, tuple[int, int]]]) -> list[list[tuple[str, tuple[int, int]]]]:
    rows: list[list[tuple[str, tuple[int, int]]]] = []
    row: list[tuple[str, tuple[int, int]]] = []
    used = 0
    for spec in specs:
        width = int(spec[1][0])
        needed = width if not row else width + BUILDING_GAP_TILES
        if row and used + needed > ROW_WIDTH_TILES:
            rows.append(row)
            row = []
            used = 0
            needed = width
        row.append(spec)
        used += needed
    if row:
        rows.append(row)
    return rows


def _fixture_specs() -> list[tuple[str, tuple[int, int]]]:
    remaining = expected_building_counts()
    remaining["castle"] -= 1
    specs: list[tuple[str, tuple[int, int]]] = []

    # Round-robin the three repeated neutral types through the civic roster so
    # every district sector exercises both small and large footprints.
    civic = [key for key in active_building_types() if key not in {"castle", "house", "farm", "food_stand"}]
    neutral_cycle = ["house", "farm", "house", "food_stand"]
    cycle_index = 0
    for key in civic:
        specs.append((key, BUILDING_DEFS[key].size))
        remaining[key] -= 1
        for _ in range(2):
            for _attempt in range(len(neutral_cycle)):
                neutral = neutral_cycle[cycle_index % len(neutral_cycle)]
                cycle_index += 1
                if remaining[neutral] > 0:
                    specs.append((neutral, BUILDING_DEFS[neutral].size))
                    remaining[neutral] -= 1
                    break
    for key in ("house", "farm", "food_stand"):
        specs.extend((key, BUILDING_DEFS[key].size) for _ in range(remaining[key]))
        remaining[key] = 0
    if any(remaining.values()):
        raise AssertionError(f"Unpacked building counts: {remaining}")
    return specs


def planned_positions(castle: Any) -> list[tuple[str, int, int]]:
    """Row-pack the 59 non-castle buildings above and below the central castle."""
    rows = _row_pack_specs(_fixture_specs())
    cx = int(getattr(castle, "grid_x")) + int(getattr(castle, "size", (3, 3))[0]) // 2
    castle_y0 = int(getattr(castle, "grid_y"))
    castle_y1 = castle_y0 + int(getattr(castle, "size", (3, 3))[1]) - 1
    next_above = castle_y0 - BUILDING_GAP_TILES
    next_below = castle_y1 + BUILDING_GAP_TILES + 1
    out: list[tuple[str, int, int]] = []
    for row_index, row in enumerate(rows):
        row_width = sum(size[0] for _, size in row) + BUILDING_GAP_TILES * (len(row) - 1)
        row_height = max(size[1] for _, size in row)
        start_x = int(cx - row_width // 2)
        if row_index % 2 == 0:
            row_y = next_above - row_height
            next_above = row_y - BUILDING_GAP_TILES
        else:
            row_y = next_below
            next_below = row_y + row_height + BUILDING_GAP_TILES
        x = start_x
        for key, size in row:
            out.append((key, x, row_y))
            x += int(size[0]) + BUILDING_GAP_TILES
    return out


def _make_building(engine: Any, key: str, grid_x: int, grid_y: int) -> Any:
    if key == "house":
        building = House(grid_x, grid_y, is_constructed=True)
    elif key == "farm":
        building = Farm(grid_x, grid_y, is_constructed=True)
    else:
        building = engine.building_factory.create(key, grid_x, grid_y)
    if building is None:
        raise RuntimeError(f"BuildingFactory could not create {key!r}")
    building.is_constructed = True
    building.construction_started = True
    if hasattr(building, "hp") and hasattr(building, "max_hp"):
        building.hp = building.max_hp
    if hasattr(building, "set_event_bus"):
        building.set_event_bus(engine.event_bus)
    engine.sim.remove_trees_in_footprint(grid_x, grid_y, *building.size)
    return building


def _reveal_world(world: Any) -> None:
    visibility = getattr(world, "visibility", None)
    if not isinstance(visibility, list):
        return
    for y, row in enumerate(visibility):
        for x in range(len(row)):
            row[x] = 2
    if hasattr(world, "_currently_visible"):
        world._currently_visible = {(x, y) for y, row in enumerate(visibility) for x in range(len(row))}


def _perimeter_tiles(home: Any, buildings: list[Any]) -> Iterable[tuple[int, int]]:
    hx0, hy0, hx1, hy1 = _rect_for(home)
    occupied = {_rect_for(building) for building in buildings}
    for radius in range(1, 10):
        x0, y0, x1, y1 = hx0 - radius, hy0 - radius, hx1 + radius, hy1 + radius
        candidates = (
            [(x, y0) for x in range(x0, x1 + 1)]
            + [(x1, y) for y in range(y0 + 1, y1 + 1)]
            + [(x, y1) for x in range(x1 - 1, x0 - 1, -1)]
            + [(x0, y) for y in range(y1 - 1, y0, -1)]
        )
        for tx, ty in candidates:
            if not (1 <= tx < MAP_WIDTH - 1 and 1 <= ty < MAP_HEIGHT - 1):
                continue
            if any(rx0 <= tx <= rx1 and ry0 <= ty <= ry1 for rx0, ry0, rx1, ry1 in occupied):
                continue
            yield tx, ty


def _spawn_heroes(engine: Any, buildings: list[Any]) -> None:
    engine.heroes = []
    used_tiles: set[tuple[int, int]] = set()
    homes = {_building_key(building): building for building in buildings}
    for hero_class, count in HERO_COUNTS.items():
        home = homes[HOME_BY_CLASS[hero_class]]
        candidates = _perimeter_tiles(home, buildings)
        spawned = 0
        while spawned < count:
            tile = next(candidates)
            if tile in used_tiles:
                continue
            used_tiles.add(tile)
            tx, ty = tile
            hero = Hero((tx + 0.5) * TILE_SIZE, (ty + 0.5) * TILE_SIZE, hero_class=hero_class)
            hero.hero_id = f"wk150-{hero_class}-{spawned + 1:02d}"
            hero.home_building = home
            hero.gold = 200
            if hasattr(hero, "set_event_bus"):
                hero.set_event_bus(engine.event_bus)
            engine.heroes.append(hero)
            spawned += 1
        if hasattr(home, "heroes_hired"):
            home.heroes_hired = count


def _disable_roster_drift(engine: Any) -> None:
    sim = engine.sim
    engine.enemies = []
    engine.peasants = []
    engine.guards = []
    sim.pois = []
    sim.quest_givers = []
    sim.tax_collector = None
    sim._worker_scale_shot_hold = True
    if hasattr(sim, "spawner"):
        sim.spawner.spawn = lambda _dt, *, buildings=None: []
    if hasattr(sim, "lair_system"):
        sim.lair_system.lairs = []
        sim.lair_system.spawn_enemies = lambda _dt, _buildings: []
    if hasattr(sim, "wave_event_system"):
        sim.wave_event_system.update = lambda _ctx, _dt: None
    if hasattr(sim, "neutral_building_system"):
        sim.neutral_building_system.tick = lambda *_args, **_kwargs: None
    # Guardhouse/palace/Herald updates create guards or NPCs. Their economic
    # timers are irrelevant to this evidence fixture, so suppress the whole block.
    sim._update_buildings = lambda _dt: None


def build_fixture(engine: Any) -> FixtureResult:
    """Replace the startup population with the exact WK150 fixture."""
    castle = next((b for b in engine.buildings if _building_key(b) == "castle"), None)
    if castle is None:
        raise RuntimeError("Startup castle is required for the WK150 fixture")
    castle.is_constructed = True
    castle.construction_started = True
    castle.hp = castle.max_hp
    if hasattr(castle, "set_event_bus"):
        castle.set_event_bus(engine.event_bus)
    engine.buildings = [castle]
    engine.sim.pois = []

    for key, grid_x, grid_y in planned_positions(castle):
        engine.buildings.append(_make_building(engine, key, grid_x, grid_y))

    _spawn_heroes(engine, engine.buildings)
    _disable_roster_drift(engine)
    _reveal_world(engine.world)
    engine.screenshot_hide_ui = True
    engine.show_perf = False
    engine.selected_hero = None
    engine.selected_building = None

    summary = validate_fixture(engine)
    rects = [_rect_for(building) for building in engine.buildings]
    district_bounds = (
        min(rect[0] for rect in rects),
        min(rect[1] for rect in rects),
        max(rect[2] for rect in rects),
        max(rect[3] for rect in rects),
    )
    return FixtureResult(
        castle=castle,
        district_bounds=district_bounds,
        building_counts=summary["building_counts"],
        hero_counts=summary["hero_counts"],
    )


def validate_fixture(engine: Any, *, check_initial_positions: bool = True) -> dict[str, Any]:
    buildings = list(engine.buildings)
    heroes = list(engine.heroes)
    building_counts = Counter(_building_key(building) for building in buildings)
    hero_counts = Counter(str(getattr(hero, "hero_class", "")) for hero in heroes)
    expected_buildings = expected_building_counts()
    if dict(building_counts) != expected_buildings:
        raise AssertionError(f"Building counts differ: actual={dict(building_counts)} expected={expected_buildings}")
    if dict(hero_counts) != HERO_COUNTS:
        raise AssertionError(f"Hero counts differ: actual={dict(hero_counts)} expected={HERO_COUNTS}")
    if len(buildings) != 60 or len(heroes) != 30:
        raise AssertionError(f"Fixture totals differ: buildings={len(buildings)} heroes={len(heroes)}")

    rects = [_rect_for(building) for building in buildings]
    for index, (building, rect) in enumerate(zip(buildings, rects, strict=True)):
        x0, y0, x1, y1 = rect
        if not (0 <= x0 <= x1 < MAP_WIDTH and 0 <= y0 <= y1 < MAP_HEIGHT):
            raise AssertionError(f"Out-of-bounds building: {_building_key(building)} {rect}")
        if not getattr(building, "is_constructed", False) or int(building.hp) != int(building.max_hp):
            raise AssertionError(f"Building is not finalized: {_building_key(building)}")
        for other_index in range(index):
            if _rect_gap(rect, rects[other_index]) < 2:
                raise AssertionError(
                    f"Building gap violation: {_building_key(building)} {rect} vs "
                    f"{_building_key(buildings[other_index])} {rects[other_index]}"
                )

    hero_tiles: set[tuple[int, int]] = set()
    for hero in heroes:
        tile = (int(hero.x // TILE_SIZE), int(hero.y // TILE_SIZE))
        if check_initial_positions:
            if tile in hero_tiles:
                raise AssertionError(f"Duplicate hero start tile: {tile}")
            hero_tiles.add(tile)
            if any(x0 <= tile[0] <= x1 and y0 <= tile[1] <= y1 for x0, y0, x1, y1 in rects):
                raise AssertionError(f"Hero starts inside a building: {hero.hero_id} at {tile}")
        expected_home = HOME_BY_CLASS[str(hero.hero_class)]
        if _building_key(hero.home_building) != expected_home:
            raise AssertionError(f"Wrong home for {hero.hero_id}: {_building_key(hero.home_building)}")

    return {
        "building_total": len(buildings),
        "building_counts": dict(building_counts),
        "hero_total": len(heroes),
        "hero_counts": dict(hero_counts),
        "minimum_building_gap_tiles": min(
            _rect_gap(rects[i], rects[j])
            for i in range(len(rects))
            for j in range(i)
        ),
    }


def _ground_anchor_signed_clearance_tiles(hero: Any, building: Any) -> float:
    """Signed point-to-rectangle clearance; this is not a unit-radius footprint test."""
    px = float(hero.x) / TILE_SIZE
    py = float(hero.y) / TILE_SIZE
    x0, y0, x1, y1 = _rect_for(building)
    # Tile footprints occupy [grid, grid+size] in continuous coordinates.
    right = float(x1 + 1)
    bottom = float(y1 + 1)
    dx = max(float(x0) - px, 0.0, px - right)
    dy = max(float(y0) - py, 0.0, py - bottom)
    if dx > 0.0 or dy > 0.0:
        return math.hypot(dx, dy)
    return -min(px - x0, right - px, py - y0, bottom - py)


def candidate_rows(engine: Any, *, threshold_tiles: float = 1.5) -> list[dict[str, Any]]:
    """Return nearby/overlapping hero-building pairs sorted by audit priority."""
    rows: list[dict[str, Any]] = []
    for hero in engine.heroes:
        # Intentional inside-building presentation is excluded globally by the
        # WK150 rubric, even if stale metadata cannot name the host building.
        if bool(getattr(hero, "is_inside_building", False)):
            continue
        for building in engine.buildings:
            clearance = _ground_anchor_signed_clearance_tiles(hero, building)
            if clearance > threshold_tiles:
                continue
            rows.append(
                {
                    "unit_id": str(getattr(hero, "hero_id", "")),
                    "unit_name": str(getattr(hero, "name", "")),
                    "unit_class": str(getattr(hero, "hero_class", "")),
                    "unit_x": round(float(hero.x), 3),
                    "unit_y": round(float(hero.y), 3),
                    "building_type": _building_key(building),
                    "building_grid_x": int(building.grid_x),
                    "building_grid_y": int(building.grid_y),
                    "ground_anchor_signed_clearance_tiles": round(clearance, 5),
                    "intentional_inside_presentation": False,
                    "ground_anchor_inside_footprint": clearance < 0.0,
                    "ground_anchor_overlap_candidate": clearance < 0.0,
                }
            )
    return sorted(
        rows,
        key=lambda row: (
            not row["ground_anchor_overlap_candidate"],
            float(row["ground_anchor_signed_clearance_tiles"]),
            row["unit_id"],
            row["building_type"],
            row["building_grid_y"],
            row["building_grid_x"],
        ),
    )


def _dense_hero_focus(engine: Any) -> tuple[float, float]:
    heroes = list(engine.heroes)
    if not heroes:
        return 0.0, 0.0
    best = max(
        heroes,
        key=lambda hero: sum(
            1
            for other in heroes
            if (float(hero.x) - float(other.x)) ** 2 + (float(hero.y) - float(other.y)) ** 2
            <= (6 * TILE_SIZE) ** 2
        ),
    )
    nearby = [
        hero
        for hero in heroes
        if (float(best.x) - float(hero.x)) ** 2 + (float(best.y) - float(hero.y)) ** 2
        <= (6 * TILE_SIZE) ** 2
    ]
    return (
        sum(float(hero.x) for hero in nearby) / len(nearby),
        sum(float(hero.y) for hero in nearby) / len(nearby),
    )


def pose_focus_sim_xy(engine: Any, fixture: FixtureResult, pose: CameraPose) -> tuple[float, float]:
    if pose.focus_kind == "base":
        x0, y0, x1, y1 = fixture.district_bounds
        return ((x0 + x1 + 1) * 0.5 * TILE_SIZE, (y0 + y1 + 1) * 0.5 * TILE_SIZE)
    if pose.focus_kind.startswith("sector_"):
        x0, y0, x1, y1 = fixture.district_bounds
        cx = (x0 + x1 + 1) * 0.5
        cy = (y0 + y1 + 1) * 0.5
        dx = max(4.0, (x1 - x0 + 1) * 0.28)
        dy = max(4.0, (y1 - y0 + 1) * 0.28)
        offsets = {
            "n": (0.0, -dy), "ne": (dx, -dy), "e": (dx, 0.0), "se": (dx, dy),
            "s": (0.0, dy), "sw": (-dx, dy), "w": (-dx, 0.0), "nw": (-dx, -dy),
        }
        ox, oy = offsets[pose.focus_kind.removeprefix("sector_")]
        return (cx + ox) * TILE_SIZE, (cy + oy) * TILE_SIZE
    if pose.focus_kind == "dense_heroes":
        return _dense_hero_focus(engine)
    candidates = candidate_rows(engine)
    if candidates:
        row = candidates[0]
        building = next(
            b
            for b in engine.buildings
            if _building_key(b) == row["building_type"]
            and int(b.grid_x) == row["building_grid_x"]
            and int(b.grid_y) == row["building_grid_y"]
        )
        hero = next(h for h in engine.heroes if str(h.hero_id) == row["unit_id"])
        return (
            (float(hero.x) + float(building.center_x)) * 0.5,
            (float(hero.y) + float(building.center_y)) * 0.5,
        )
    return float(fixture.castle.center_x), float(fixture.castle.center_y)
