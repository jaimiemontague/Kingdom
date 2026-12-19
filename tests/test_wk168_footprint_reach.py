"""WK168 — footprint-aware quest-phase reach + Playtest Lab intent column.

FIX 1 (game/systems/quest.py + game/systems/quest_chain.py): proximity
completion checks used to require the hero within 2.0 tiles of the target
CENTER. A building/POI center is inside its blocked footprint, so:
  * a 3x3 lair pins a diagonal approach on its corner at ~2.01-2.16 tiles
    (wk161 measurement) -> never completes from a diagonal;
  * a 5x5 target (Ancient Ruins — the relic_of_the_old_shrine scout/collect
    target; also poi_bandit_fortress) has its closest legal standing point at
    ~3.0 tiles -> STRUCTURALLY UNREACHABLE, the chain stalls forever.
Reach is now measured to the footprint's reach hull (tile-center rect of the
footprint, expanded by the unchanged 2-tile radius). Pinned here:
  * 1x1 parity — the nearest hull point IS the center (bitwise), and the reach
    predicate equals the legacy center check over a dense sweep + boundaries;
  * 3x3 AND 5x5 complete from all 8 approach directions: pure geometry at the
    contact/standing points, real QuestChainSystem/QuestSystem phases, and a
    real Hero walking (real A*/collision on an open grid) to the center goal;
  * entity targets (no grid footprint) keep center distance;
  * snapshot goal points inside a footprint (Ashwing's hoard) inherit it.

FIX 2 (tools/playtest_session.py): the per-minute hero ``intent`` column read
nonexistent ``hero.current_intent``; it now reads describe_hero_motive
defensively with a ``hero.intent`` fallback (Hero never grows current_intent —
the WK67 digest hashes that getattr).

Run (PowerShell, repo root):
    .venv\\Scripts\\python.exe -m pytest tests/test_wk168_footprint_reach.py -q
"""

from __future__ import annotations

import math
import os
import sys
from types import SimpleNamespace

import pytest

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from config import TILE_SIZE  # noqa: E402
from game.content.quest_chains import (  # noqa: E402
    ASSAULT_GATE,
    CLAIM_HOARD,
    COLLECT_ITEM,
    DELIVER_ITEM,
    INTERCEPT_TOLL_TAKER,
    SCOUT_FORTRESS,
    SLAY_ASHWING,
)
from game.entities.enemy import Bandit  # noqa: E402
from game.entities.hero import Hero, HeroState  # noqa: E402
from game.entities.lair import BanditCamp  # noqa: E402
from game.entities.poi import POI_DEFINITIONS, PointOfInterest  # noqa: E402
from game.events import EventBus, GameEventType  # noqa: E402
from game.sim import timebase  # noqa: E402
from game.sim.timebase import set_sim_now_ms  # noqa: E402
from game.systems import navigation as nav  # noqa: E402
from game.systems import pathfinding as paths  # noqa: E402
from game.systems.protocol import SystemContext  # noqa: E402
from game.systems.quest import (  # noqa: E402
    QuestSystem,
    footprint_reach_point,
    footprint_reach_rect,
    footprint_tiles,
)
from game.systems.quest_chain import (  # noqa: E402
    QuestChainSystem,
    _TARGET_REACH_RADIUS_PX,
    _TargetInfo,
)
from game.world import Visibility  # noqa: E402
from tools import playtest_session as ps  # noqa: E402

T = float(TILE_SIZE)
R = float(_TARGET_REACH_RADIUS_PX)

DIRECTIONS = {
    "E": (1, 0), "SE": (1, 1), "S": (0, 1), "SW": (-1, 1),
    "W": (-1, 0), "NW": (-1, -1), "N": (0, -1), "NE": (1, -1),
}


@pytest.fixture(autouse=True)
def _isolated_sim(monkeypatch):
    set_sim_now_ms(0)
    monkeypatch.setattr(nav, "_pathfinding_budget", nav.PathfindingBudget())
    paths.invalidate_blocked_cache()
    yield
    paths.invalidate_blocked_cache()
    set_sim_now_ms(0)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

class _PointHero:
    """Duck-typed hero WITHOUT distance_to (exercises the squared fallback)."""

    def __init__(self, x: float, y: float, hero_id: str = "wk168_point"):
        self.x = float(x)
        self.y = float(y)
        self.hero_id = hero_id
        self.name = "Point"
        self.hp = 100
        self.max_hp = 100
        self.gold = 0
        self.is_alive = True
        self.is_captured = False


def _legacy_chain_reach(hero, position) -> bool:
    """Verbatim pre-WK168 QuestChainSystem._hero_reached_target (center only)."""
    if position is None:
        return False
    tx, ty = float(position[0]), float(position[1])
    if hasattr(hero, "distance_to") and callable(getattr(hero, "distance_to")):
        return float(hero.distance_to(tx, ty)) <= R
    dx = float(getattr(hero, "x", 0.0)) - tx
    dy = float(getattr(hero, "y", 0.0)) - ty
    return (dx * dx + dy * dy) <= R * R


def _center(target) -> tuple[float, float]:
    return float(target.center_x), float(target.center_y)


def _at(target, off_tiles_x: float, off_tiles_y: float) -> tuple[float, float]:
    cx, cy = _center(target)
    return cx + off_tiles_x * T, cy + off_tiles_y * T


def _ruins(gx: int = 20, gy: int = 20) -> PointOfInterest:
    return PointOfInterest(gx, gy, POI_DEFINITIONS["poi_ancient_ruins"])


def _ctx(*, heroes=(), enemies=(), pois=(), buildings=(), castle=None, bus=None, world=None):
    return SystemContext(
        heroes=list(heroes),
        enemies=list(enemies),
        buildings=list(buildings),
        world=world,
        economy=None,
        event_bus=bus,
        pois=list(pois),
        castle=castle,
    )


def _standing_points(size: int) -> dict[str, tuple[float, float]]:
    """Per direction: tile offsets of (a) the hero pinned against the footprint
    face/corner (boundary + 0.05 tile) and (b) the centre of the first-ring
    tile — the closest LEGAL standing tile (5x5 orthogonal -> 3.0 tiles)."""
    half = size / 2.0
    out = {}
    for name, (dx, dy) in DIRECTIONS.items():
        out[f"{name}_contact"] = (dx * (half + 0.05), dy * (half + 0.05))
        out[f"{name}_ring"] = (dx * (half + 0.5), dy * (half + 0.5))
    return out


# ---------------------------------------------------------------------------
# The shared helper: footprint detection + hull geometry
# ---------------------------------------------------------------------------

def test_footprint_detection_buildings_vs_entities():
    ruins = _ruins()
    assert ruins.size == (5, 5)
    assert footprint_tiles(ruins) == (20, 20, 5, 5)
    lair = BanditCamp(10, 10)
    assert footprint_tiles(lair) == (10, 10, 3, 3)

    # Entities never have a footprint: enemies/heroes carry an INT size and no grid.
    bandit = Bandit(400.0, 400.0)
    assert isinstance(getattr(bandit, "size", None), int)
    assert footprint_tiles(bandit) is None and footprint_reach_rect(bandit) is None
    hero = Hero(100.0, 100.0, hero_class="warrior", hero_id="wk168_h")
    assert footprint_reach_rect(hero) is None
    assert footprint_reach_rect(SimpleNamespace(x=5.0, y=5.0)) is None
    assert footprint_reach_rect(SimpleNamespace(size=(3, 3), x=5.0, y=5.0)) is None  # no grid
    assert footprint_reach_rect(None) is None


def test_reach_hull_is_the_tile_center_rect_and_1x1_collapses_to_its_center():
    ruins = _ruins(20, 20)            # tiles 20..24 -> tile centres 20.5..24.5
    x0, y0, x1, y1 = footprint_reach_rect(ruins)
    assert (x0, y0, x1, y1) == (20.5 * T, 20.5 * T, 24.5 * T, 24.5 * T)
    lair = BanditCamp(10, 10)          # tiles 10..12 -> 10.5..12.5
    assert footprint_reach_rect(lair) == (10.5 * T, 10.5 * T, 12.5 * T, 12.5 * T)
    shrine = PointOfInterest(7, 9, POI_DEFINITIONS["poi_shrine"])
    assert shrine.size == (1, 1)
    cx, cy = _center(shrine)
    assert footprint_reach_rect(shrine) == (cx, cy, cx, cy)


# ---------------------------------------------------------------------------
# 1x1 parity pin (behavior unchanged there, bit-for-bit)
# ---------------------------------------------------------------------------

def _parity_offsets() -> list[tuple[float, float]]:
    offsets = [(float(dx), float(dy)) for dx in range(-100, 101, 4) for dy in range(-100, 101, 4)]
    d = R / math.sqrt(2.0)
    for ox, oy in ((R, 0.0), (-R, 0.0), (0.0, R), (0.0, -R), (d, d), (-d, d), (d, -d), (-d, -d)):
        offsets.append((ox, oy))
        offsets.append((math.nextafter(ox, math.inf), oy))
        offsets.append((math.nextafter(ox, -math.inf), oy))
        offsets.append((ox, math.nextafter(oy, math.inf)))
    offsets.append((R + 1e-6, 0.0))
    offsets.append((0.0, -(R + 1e-6)))
    return offsets


@pytest.mark.parametrize("hero_kind", ["real_hero_distance_to", "duck_hero_squared"])
def test_1x1_parity_pin_chain_reach_matches_legacy_center_check(hero_kind):
    shrine = PointOfInterest(20, 20, POI_DEFINITIONS["poi_shrine"])
    info = QuestChainSystem()._capture_target(shrine)
    assert info.position == _center(shrine)
    rect = info.reach_rect
    assert rect == (info.position[0], info.position[1], info.position[0], info.position[1])
    cx, cy = info.position
    hero = (Hero(cx, cy, hero_class="warrior", hero_id="wk168_parity")
            if hero_kind == "real_hero_distance_to" else _PointHero(cx, cy))
    checked = inside = 0
    for ox, oy in _parity_offsets():
        hero.x, hero.y = cx + ox, cy + oy
        # Bitwise: the measured point IS the legacy center.
        assert footprint_reach_point(hero, info.position, rect) == (cx, cy)
        new = QuestChainSystem._hero_reached_target(hero, info.position, rect)
        assert new == _legacy_chain_reach(hero, info.position), (ox, oy)
        checked += 1
        inside += int(new)
    assert checked > 2600 and 0 < inside < checked
    # The exact 2.0-tile boundary still reaches; one ulp past it does not.
    hero.x, hero.y = cx + R, cy
    assert QuestChainSystem._hero_reached_target(hero, info.position, rect) is True
    hero.x = math.nextafter(cx + R, math.inf)
    assert QuestChainSystem._hero_reached_target(hero, info.position, rect) is False


def test_1x1_parity_pin_find_poi_boundary_unchanged():
    def run(hero_x: float) -> bool:
        poi = PointOfInterest(20, 20, POI_DEFINITIONS["poi_mysterious_well"])
        assert poi.size == (1, 1)
        qs = QuestSystem()
        hero = Hero(hero_x, float(poi.center_y), hero_class="warrior", hero_id="wk168_fp1")
        quest = qs.create_quest("b1", "find_poi", poi, 60)
        quest.accept(hero)
        qs.update(_ctx(heroes=[hero], buildings=[poi], bus=EventBus()), 1 / 60)
        return bool(quest.completed)

    cx = float(PointOfInterest(20, 20, POI_DEFINITIONS["poi_mysterious_well"]).center_x)
    assert run(cx + R) is True                                  # exactly 2.0 tiles
    assert run(math.nextafter(cx + R, math.inf)) is False       # one ulp past
    assert run(cx + 2.5 * T) is False                           # no 1x1 widening


# ---------------------------------------------------------------------------
# 3x3 and 5x5: all 8 approach directions (pure geometry, chain helper)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("size,target_factory", [
    (3, lambda: BanditCamp(20, 20)),
    (3, lambda: PointOfInterest(20, 20, POI_DEFINITIONS["poi_dragon_cave"])),
    (5, lambda: _ruins(20, 20)),
    (5, lambda: PointOfInterest(20, 20, POI_DEFINITIONS["poi_bandit_fortress"])),
], ids=["3x3_bandit_camp", "3x3_dragon_cave", "5x5_ancient_ruins", "5x5_bandit_fortress"])
def test_all_8_directions_reach_at_contact_and_first_ring_points(size, target_factory):
    target = target_factory()
    assert tuple(target.size) == (size, size)
    info = QuestChainSystem()._capture_target(target)
    legacy_hits = {}
    for label, (ox, oy) in _standing_points(size).items():
        hero = _PointHero(*_at(target, ox, oy))
        assert QuestChainSystem._hero_reached_target(hero, info.position, info.reach_rect), label
        legacy_hits[label] = _legacy_chain_reach(hero, info.position)
    if size == 5:
        # Structurally unreachable before: every legal point is > 2.0 tiles out.
        assert not any(legacy_hits.values()), legacy_hits
    else:
        # 3x3: the legacy check failed every diagonal (corner pin).
        assert not any(v for k, v in legacy_hits.items() if len(k.split("_")[0]) == 2)


@pytest.mark.parametrize("diag_tiles", [2.01, 2.08, 2.16])
@pytest.mark.parametrize("direction", ["SE", "SW", "NW", "NE"])
def test_3x3_measured_diagonal_corner_pins_now_reach(diag_tiles, direction):
    lair = BanditCamp(20, 20)
    info = QuestChainSystem()._capture_target(lair)
    dx, dy = DIRECTIONS[direction]
    axis = diag_tiles / math.sqrt(2.0)
    hero = _PointHero(*_at(lair, dx * axis, dy * axis))
    assert _legacy_chain_reach(hero, info.position) is False   # the wk161 stall
    assert QuestChainSystem._hero_reached_target(hero, info.position, info.reach_rect) is True


@pytest.mark.parametrize("direction", list(DIRECTIONS))
def test_5x5_out_of_reach_points_still_do_not_complete(direction):
    ruins = _ruins()
    info = QuestChainSystem()._capture_target(ruins)
    dx, dy = DIRECTIONS[direction]
    hull_half = 2.0  # (5 - 1) / 2 tiles
    if dx and dy:
        step = (R / T + 0.05) / math.sqrt(2.0)
        off = (dx * (hull_half + step), dy * (hull_half + step))
    else:
        off = (dx * (hull_half + R / T + 0.05), dy * (hull_half + R / T + 0.05))
    hero = _PointHero(*_at(ruins, *off))
    assert QuestChainSystem._hero_reached_target(hero, info.position, info.reach_rect) is False


def test_entity_targets_keep_center_distance():
    system = QuestChainSystem()
    ruins = _ruins(20, 20)
    # An enemy standing INSIDE a building footprint is still a point target.
    bandit = Bandit(float(ruins.center_x), float(ruins.center_y))
    info = system._capture_target(bandit)
    assert info.reach_rect is None
    hero = _PointHero(*_at(ruins, 3.0, 0.0))    # 3 tiles from the bandit
    assert QuestChainSystem._hero_reached_target(hero, info.position, info.reach_rect) is False
    hero.x = float(bandit.x) + R
    assert QuestChainSystem._hero_reached_target(hero, info.position, info.reach_rect) is True
    # Legacy call shape (no rect) is unchanged center distance.
    assert QuestChainSystem._hero_reached_target(hero, info.position) is True


def test_snapshot_point_inside_a_footprint_inherits_its_hull_and_outside_does_not():
    fortress = PointOfInterest(20, 20, POI_DEFINITIONS["poi_bandit_fortress"])  # 5x5
    ctx = _ctx(pois=[fortress])
    gate_inside = _TargetInfo(entity_id="gate_blackbanner", name="Gate",
                              position=_at(fortress, 2.0, 0.0))
    widened = QuestChainSystem._with_containing_footprint(gate_inside, ctx)
    hull = footprint_reach_rect(fortress)
    assert widened.position == gate_inside.position
    assert widened.reach_rect == hull  # the gate point already lies on the hull
    # From the far (W) face the gate was 4.5+ tiles away; now the fortress reaches.
    hero = _PointHero(*_at(fortress, -2.55, 0.0))
    assert _legacy_chain_reach(hero, gate_inside.position) is False
    assert QuestChainSystem._hero_reached_target(hero, widened.position, widened.reach_rect) is True

    outside = _TargetInfo(entity_id="x", name="x", position=_at(fortress, 6.0, 0.0))
    assert QuestChainSystem._with_containing_footprint(outside, ctx) is outside
    # Enemies are never consulted as containers.
    ctx_enemy_only = _ctx(enemies=[SimpleNamespace(grid_x=20, grid_y=20, size=(5, 5),
                                                   center_x=fortress.center_x, center_y=fortress.center_y)])
    assert QuestChainSystem._with_containing_footprint(gate_inside, ctx_enemy_only) is gate_inside


def test_defeat_phase_snapshot_points_never_inherit_a_footprint():
    """Entity phases (toll-taker intercept) stay plain points even when their
    snapshot position sits inside the fortress; the proximity gate does not."""
    system = QuestChainSystem()
    bus = EventBus()
    fortress = PointOfInterest(20, 20, POI_DEFINITIONS["poi_bandit_fortress"])  # 5x5
    hero = Hero(0.0, 0.0, hero_class="warrior", hero_id="wk168_gate", name="Gate")
    ctx = _ctx(heroes=[hero], pois=[fortress], bus=bus)
    set_sim_now_ms(1_000)
    chain = system.start_blackbanners_toll(ctx=ctx, hero=hero, event_bus=bus, now_ms=1_000)
    phases = {p.objective_type: p for p in system.get_definition(chain.chain_type).phases}

    elite = system._resolve_live_target(chain, phases[INTERCEPT_TOLL_TAKER], ctx, allow_missing=True)
    tx, ty = int(elite.position[0] // TILE_SIZE), int(elite.position[1] // TILE_SIZE)
    assert 20 <= tx < 25 and 20 <= ty < 25, "fixture: the elite snapshot point is inside the fortress"
    assert elite.reach_rect is None

    gate = system._resolve_live_target(chain, phases[ASSAULT_GATE], ctx, allow_missing=True)
    assert gate.reach_rect == footprint_reach_rect(fortress)


# ---------------------------------------------------------------------------
# Real systems: the relic chain on Ancient Ruins (5x5) from all 8 directions
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("direction", list(DIRECTIONS))
def test_relic_chain_scouts_and_collects_at_5x5_ruins_from_every_direction(direction):
    system = QuestChainSystem()
    bus = EventBus()
    ruins = _ruins(30, 30)
    shrine = PointOfInterest(5, 5, POI_DEFINITIONS["poi_shrine"])
    hero = Hero(0.0, 0.0, hero_class="warrior", hero_id="wk168_relic", name="Astra")
    ctx = _ctx(heroes=[hero], pois=[ruins, shrine], bus=bus)

    set_sim_now_ms(1_000)
    chain = system.start_relic_of_the_old_shrine(ctx=ctx, hero=hero, event_bus=bus, now_ms=1_000)
    assert chain is not None and chain.status == "active" and chain.current_phase_index == 0

    dx, dy = DIRECTIONS[direction]
    ring = 3.0  # first-ring tile centre: 5/2 + 0.5 tiles per axis
    hero.x, hero.y = _at(ruins, dx * ring, dy * ring)
    assert _legacy_chain_reach(hero, _center(ruins)) is False  # pre-fix: stuck forever
    set_sim_now_ms(2_000)
    system.update(ctx, 1 / 60)
    assert chain.facts["relic_scouted"] is True, direction
    assert chain.current_phase_id == COLLECT_ITEM

    # Collect from the face contact on the same side (also >2 tiles from center).
    hero.x, hero.y = _at(ruins, dx * 2.55, dy * 2.55)
    set_sim_now_ms(3_000)
    system.update(ctx, 1 / 60)
    assert chain.facts["relic_collected"] is True, direction
    assert chain.current_phase_id == DELIVER_ITEM

    # 1x1 shrine delivery: exactly the legacy 2.0-tile radius.
    hero.x, hero.y = _at(shrine, 2.0 + 0.05, 0.0)
    set_sim_now_ms(4_000)
    system.update(ctx, 1 / 60)
    assert chain.status == "active", "1x1 target must not widen past 2.0 tiles"
    hero.x, hero.y = _at(shrine, 2.0, 0.0)
    set_sim_now_ms(4_100)
    system.update(ctx, 1 / 60)
    assert chain.status == "completed"


@pytest.mark.parametrize("direction", list(DIRECTIONS))
def test_blackbanner_scout_fortress_on_3x3_camp_from_every_direction(direction):
    system = QuestChainSystem()
    bus = EventBus()
    camp = BanditCamp(30, 30)
    hero = Hero(0.0, 0.0, hero_class="warrior", hero_id="wk168_bb", name="Brina")
    ctx = _ctx(heroes=[hero], buildings=[camp], bus=bus)

    set_sim_now_ms(1_000)
    chain = system.start_blackbanners_toll(ctx=ctx, hero=hero, event_bus=bus, now_ms=1_000)
    assert chain is not None and chain.current_phase_id == SCOUT_FORTRESS
    dx, dy = DIRECTIONS[direction]
    contact = 1.5 + 0.05 if not (dx and dy) else 2.16 / math.sqrt(2.0)  # face / measured corner pin
    hero.x, hero.y = _at(camp, dx * contact, dy * contact)
    set_sim_now_ms(2_000)
    system.update(ctx, 1 / 60)
    assert chain.current_phase_id == INTERCEPT_TOLL_TAKER, direction


@pytest.mark.parametrize("direction", ["SE", "SW", "NW", "NE"])
def test_ashwing_hoard_snapshot_at_cave_center_claims_from_diagonal_corner(direction):
    """The hoard is a snapshot point at the 3x3 Dragon Cave center (no live
    object): it inherits the cave footprint, so the diagonal corner pin claims."""
    quest_system = QuestChainSystem()
    events: list = []
    bus = SimpleNamespace(emit=events.append)
    hero = Hero(0.0, 0.0, hero_class="warrior", hero_id="wk168_ash", name="Cora")
    hero.add_gold = lambda amount: setattr(hero, "gold", hero.gold + int(amount))
    cave = PointOfInterest(20, 12, POI_DEFINITIONS["poi_dragon_cave"])
    shrine = PointOfInterest(18, 12, POI_DEFINITIONS["poi_shrine"])
    ctx = SystemContext(heroes=[hero], enemies=[], buildings=[], world=object(), economy=object(),
                        event_bus=bus, pois=[cave, shrine], castle=None)
    dx, dy = DIRECTIONS[direction]
    pin = 2.16 / math.sqrt(2.0)

    set_sim_now_ms(1_000)
    chain = quest_system.start_ashwings_hoard(ctx=ctx, hero=hero, event_bus=bus, now_ms=1_000)
    hero.x, hero.y = _at(cave, dx * pin, dy * pin)                 # scout from the corner
    set_sim_now_ms(1_100)
    quest_system.update(ctx, 1 / 60)
    assert chain.facts["dragon_cave_scouted"] is True
    hero.x, hero.y = _center(shrine)
    set_sim_now_ms(1_200)
    quest_system.update(ctx, 1 / 60)
    assert chain.current_phase_id == SLAY_ASHWING
    boss = ctx.enemies[0]
    boss.take_damage(boss.hp)  # lethal whatever the boss HP (wk175)
    assert boss.is_alive is False
    chain.facts["boss_target_defeated"] = True
    set_sim_now_ms(1_300)
    quest_system.update(ctx, 1 / 60)
    assert chain.current_phase_id == CLAIM_HOARD

    hero.x, hero.y = _at(cave, dx * pin, dy * pin)
    assert _legacy_chain_reach(hero, chain.facts["hoard_target_position"]) is False
    set_sim_now_ms(1_400)
    quest_system.update(ctx, 1 / 60)
    assert chain.status == "completed", direction


@pytest.mark.parametrize("direction", list(DIRECTIONS))
def test_find_poi_on_5x5_ruins_completes_from_every_direction(direction):
    qs = QuestSystem()
    events: list = []
    bus = EventBus()
    bus.subscribe("*", events.append)
    ruins = _ruins(20, 20)
    dx, dy = DIRECTIONS[direction]
    hero = Hero(*_at(ruins, dx * 3.0, dy * 3.0), hero_class="warrior", hero_id="wk168_fp", name="Dain")
    quest = qs.create_quest("b1", "find_poi", ruins, 60)
    quest.accept(hero)
    qs.update(_ctx(heroes=[hero], buildings=[ruins], bus=bus), 1 / 60)
    bus.flush()
    assert quest.completed is True, direction
    assert any(e["type"] == GameEventType.QUEST_COMPLETED.value for e in events)


# ---------------------------------------------------------------------------
# Real movement: a Hero walks at the published goal (the footprint CENTER)
# from 8 directions with real A*/collision; where it ends up now reaches.
# ---------------------------------------------------------------------------

class _OpenGrid:
    """All-grass open grid (stub World: the attrs Hero/navigation/A* read)."""

    def __init__(self, w: int = 64, h: int = 64):
        self.width = w
        self.height = h
        self.visibility = [[Visibility.SEEN for _ in range(w)] for _ in range(h)]

    def world_to_grid(self, x, y):
        return int(x // TILE_SIZE), int(y // TILE_SIZE)

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height


def _walk(target, direction: str, goal: tuple[float, float], *, start_tiles: float = 7.0,
          ticks: int = 900) -> Hero:
    """Real Hero.update movement (A* + recovery + collision) toward ``goal``."""
    world = _OpenGrid()
    buildings = [target]
    dx, dy = DIRECTIONS[direction]
    hero = Hero(*_at(target, dx * start_tiles, dy * start_tiles), hero_class="warrior",
                hero_id=f"wk168_walk_{direction}", name="Walker")
    hero.set_target_position(*goal)
    game_state = {"world": world, "buildings": buildings}
    now = 10_000
    for _ in range(ticks):
        now += 17
        timebase.set_sim_now_ms(now)
        hero.state = HeroState.MOVING   # the leg stays published (AI keeps re-pinning it)
        hero.target_position = goal
        hero.update(1 / 60, game_state)
    return hero


def _assert_walk_reaches(target, hero, *, size: int, label: str) -> None:
    gx, gy, w, h = footprint_tiles(target)
    tx, ty = int(hero.x // TILE_SIZE), int(hero.y // TILE_SIZE)
    assert not (gx <= tx < gx + w and gy <= ty < gy + h), "hero walked into the footprint"
    info = QuestChainSystem()._capture_target(target)
    assert QuestChainSystem._hero_reached_target(hero, info.position, info.reach_rect), (
        label, round(math.hypot(hero.x - info.position[0], hero.y - info.position[1]) / T, 3))
    if size == 5:
        assert _legacy_chain_reach(hero, info.position) is False  # structural stall pre-fix


_WALK_TARGETS = [(3, lambda: BanditCamp(28, 28)), (5, lambda: _ruins(28, 28))]


@pytest.mark.parametrize("direction", list(DIRECTIONS))
@pytest.mark.parametrize("size,target_factory", _WALK_TARGETS, ids=["3x3", "5x5"])
def test_real_hero_walking_at_the_center_goal_ends_within_reach(size, target_factory, direction):
    """The published chain leg is the footprint CENTER (blocked). Wherever the
    real pathfinder's blocked-goal recovery parks the hero (today: a corner
    pin), the footprint-aware reach completes; 5x5 never did before."""
    target = target_factory()
    hero = _walk(target, direction, _center(target))
    _assert_walk_reaches(target, hero, size=size, label=direction)


@pytest.mark.parametrize("direction", list(DIRECTIONS))
@pytest.mark.parametrize("size,target_factory", _WALK_TARGETS, ids=["3x3", "5x5"])
def test_real_hero_side_approach_ends_within_reach_from_all_8_directions(size, target_factory, direction):
    """Eight DISTINCT real-movement end points: the hero walks to the legal
    first-ring tile on its own side (what a staged/straight approach yields)."""
    target = target_factory()
    dx, dy = DIRECTIONS[direction]
    ring = size / 2.0 + 0.5
    hero = _walk(target, direction, _at(target, dx * ring, dy * ring))
    assert math.hypot(hero.x - _at(target, dx * ring, dy * ring)[0],
                      hero.y - _at(target, dx * ring, dy * ring)[1]) < 0.25 * T, "did not arrive"
    _assert_walk_reaches(target, hero, size=size, label=direction)


# ---------------------------------------------------------------------------
# FIX 2: Playtest Lab intent column
# ---------------------------------------------------------------------------

class _NoCurrentIntentHero:
    intent = "pursuing_quest_chain"

    @property
    def current_intent(self):  # pragma: no cover - must never be read
        raise AssertionError("sampler must not read hero.current_intent")


def test_sampler_intent_uses_describe_hero_motive_when_available(monkeypatch):
    monkeypatch.setattr(ps, "_motive_fn", lambda hero: {"motive": "quest_chain",
                                                          "phrase": "Questing: Scout (Ancient Ruins)"})
    assert ps.hero_intent_fields(_NoCurrentIntentHero()) == ("quest_chain", "Questing: Scout (Ancient Ruins)")


def test_sampler_intent_falls_back_to_hero_intent(monkeypatch):
    hero = _NoCurrentIntentHero()
    monkeypatch.setattr(ps, "_motive_fn", None)                       # function absent
    assert ps.hero_intent_fields(hero) == ("pursuing_quest_chain", "")
    monkeypatch.setattr(ps, "_motive_fn", lambda h: None)             # nothing better
    assert ps.hero_intent_fields(hero) == ("pursuing_quest_chain", "")

    def _boom(h):
        raise RuntimeError("boom")

    monkeypatch.setattr(ps, "_motive_fn", _boom)                      # call fails
    assert ps.hero_intent_fields(hero) == ("pursuing_quest_chain", "")
    monkeypatch.setattr(ps, "_motive_fn", lambda h: {"motive": "", "phrase": "x"})
    assert ps.hero_intent_fields(hero) == ("pursuing_quest_chain", "x")


def test_sampler_resolver_survives_missing_function(monkeypatch):
    import ai.behaviors.daily_life as daily_life

    monkeypatch.setattr(ps, "_motive_fn", ps._MOTIVE_FN_UNRESOLVED)
    monkeypatch.delattr(daily_life, "describe_hero_motive", raising=False)
    assert ps._resolve_motive_fn() is None
    assert ps.hero_intent_fields(_NoCurrentIntentHero()) == ("pursuing_quest_chain", "")


def test_hero_never_grows_current_intent():
    """WK67 digest guard: the digest hashes getattr(hero, 'current_intent', '')."""
    hero = Hero(0.0, 0.0, hero_class="warrior", hero_id="wk168_ci")
    assert not hasattr(hero, "current_intent")
