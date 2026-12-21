"""
Deterministic screenshot scenarios for the Visual Snapshot System.

These scenarios should:
- Avoid wall-clock dependencies (use sim-time ticks if advancing)
- Avoid LLM usage
- Be deterministic under a fixed seed
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

from config import GOTO_FLAG_COST, STARTING_BUILDINGS, TAX_STASH_BUILDING_TYPES, TILE_SIZE, MAP_WIDTH, MAP_HEIGHT
from ai.behaviors import daily_life
from game.content.bosses import BossAbilityDef, BossDef, BossPhaseDef
from game.entities.building import Building
from game.entities.hero import Hero
from game.entities.enemy import Enemy, Goblin, GoblinWarchief
from game.entities.enemy import Dragon
from game.entities.poi import POI_DEFINITIONS, PointOfInterest
from game.entities.quest_giver import QuestGiver
from game.sim.timebase import set_sim_now_ms
from game.sim.contracts import QuestChainHistorySummary, QuestChainPhaseSnapshot, QuestChainSnapshot
from game.systems.boss_encounter import BossEncounterSystem
from game.systems.protocol import SystemContext
from game.world import TileType


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = PROJECT_ROOT / "tools" / "assets_manifest.json"


@dataclass(frozen=True)
class Shot:
    filename: str
    label: str
    # World-space center to frame
    center_x: float
    center_y: float
    zoom: float = 1.0
    ticks: int = 0
    meta: dict[str, Any] | None = None
    # Optional per-shot mutator hook (selection/UI toggles/etc)
    apply: Callable[[Any], None] | None = None
    # Optional override for capture surface (defaults to CLI --size)
    width: int | None = None
    height: int | None = None


def _load_asset_manifest(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _reveal_all(world) -> None:
    """Disable fog-of-war for captures by marking all tiles VISIBLE if the grid exists."""
    vis = getattr(world, "visibility", None)
    if not isinstance(vis, list):
        return
    try:
        # Visibility.VISIBLE == 2 (see game/world.py)
        for y in range(len(vis)):
            row = vis[y]
            for x in range(len(row)):
                row[x] = 2
        # Also keep currently_visible consistent if the implementation uses it.
        if hasattr(world, "_currently_visible"):
            world._currently_visible = {(x, y) for y in range(len(vis)) for x in range(len(vis[y]))}
    except Exception:
        return


def _clear_non_castle_buildings(engine) -> None:
    engine.buildings = [b for b in engine.buildings if getattr(b, "building_type", "") == "castle"]


def _clear_dynamic_entities(engine) -> None:
    engine.enemies = []
    engine.peasants = []
    engine.guards = []
    try:
        engine.bounty_system.bounties = []
    except Exception:
        pass


def _place_building(engine, building_type: str, gx: int, gy: int) -> Building:
    b = Building(gx, gy, building_type=str(building_type))
    # Make it look "built" and targetable.
    if hasattr(b, "is_constructed"):
        b.is_constructed = True
    if hasattr(b, "construction_started"):
        b.construction_started = True
    # Some entities expose is_targetable as a read-only property; don't force-set it for screenshots.
    if hasattr(b, "max_hp") and hasattr(b, "hp"):
        b.hp = getattr(b, "max_hp", b.hp)
    engine.buildings.append(b)
    return b


def _place_hero(engine, hero_class: str, x: float, y: float) -> Hero:
    h = Hero(float(x), float(y), hero_class=str(hero_class))
    engine.heroes.append(h)
    return h


def _place_enemy(engine, enemy_type: str, x: float, y: float) -> Enemy:
    e = Enemy(float(x), float(y), enemy_type=str(enemy_type))
    engine.enemies.append(e)
    return e


def _place_poi(engine, poi_type: str, gx: int, gy: int) -> PointOfInterest:
    poi = PointOfInterest(int(gx), int(gy), POI_DEFINITIONS[str(poi_type)])
    poi.is_discovered = True
    poi.grants_vision = True
    engine.buildings.append(poi)
    pois = getattr(engine.sim, "pois", None)
    if isinstance(pois, list):
        pois.append(poi)
    else:
        engine.sim.pois = [poi]
    return poi


def _ensure_quest_giver(engine, post: Building) -> QuestGiver:
    for giver in list(getattr(engine.sim, "quest_givers", []) or []):
        if getattr(giver, "post", None) is post:
            return giver
    giver = QuestGiver(post)
    engine.sim.quest_givers.append(giver)
    return giver


def _tile_center_px(gx: int, gy: int) -> tuple[float, float]:
    return (gx * TILE_SIZE + TILE_SIZE / 2.0, gy * TILE_SIZE + TILE_SIZE / 2.0)


def _find_terrain_focus(world, *, window: int = 12, step: int = 4) -> tuple[int, int]:
    """
    Find a deterministic terrain focus area with trees + paths and minimal water.
    Returns a grid coordinate to center the camera.
    """
    width = int(getattr(world, "width", MAP_WIDTH))
    height = int(getattr(world, "height", MAP_HEIGHT))
    tiles = getattr(world, "tiles", None)
    if tiles is None:
        return (width // 2, height // 2)

    best_score = None
    best_pos = (width // 2, height // 2)
    max_x = max(1, width - window - 1)
    max_y = max(1, height - window - 1)

    for gy in range(2, max_y, step):
        for gx in range(2, max_x, step):
            trees = 0
            paths = 0
            water = 0
            for y in range(gy, gy + window):
                row = tiles[y]
                for x in range(gx, gx + window):
                    tile = row[x]
                    if tile == TileType.TREE:
                        trees += 1
                    elif tile == TileType.PATH:
                        paths += 1
                    elif tile == TileType.WATER:
                        water += 1
            score = trees * 2 + paths - water * 3
            if best_score is None or score > best_score:
                best_score = score
                best_pos = (gx + window // 2, gy + window // 2)

    return best_pos


def _fit_grid_positions(
    *,
    building_types: list[str],
    building_sizes: dict[str, tuple[int, int]],
    start_gx: int,
    start_gy: int,
    max_cols: int = 6,
    padding_tiles: int = 1,
) -> dict[str, tuple[int, int]]:
    """
    Lay out buildings in a deterministic grid using their footprint sizes.
    Returns mapping building_type -> (grid_x, grid_y).
    """
    positions: dict[str, tuple[int, int]] = {}
    cx = int(start_gx)
    cy = int(start_gy)
    col = 0
    row_h = 0

    for bt in building_types:
        w, h = building_sizes.get(bt, (2, 2))
        if col >= max_cols:
            col = 0
            cx = int(start_gx)
            cy += row_h + padding_tiles
            row_h = 0

        positions[bt] = (cx, cy)
        cx += w + padding_tiles
        row_h = max(row_h, h)
        col += 1

    return positions


def scenario_building_catalog(engine, *, seed: int, asset_manifest_path: Path = DEFAULT_MANIFEST) -> list[Shot]:
    """
    Place one instance of each building type (from tools/assets_manifest.json) in a grid.
    Capture:
    - one overview
    - one close-up per building type
    """
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    asset_manifest = _load_asset_manifest(asset_manifest_path)
    building_types: list[str] = list(asset_manifest.get("buildings", {}).get("types", []))
    # Castle already exists; we still include it as a shot target, but don't place a second one.
    place_types = [bt for bt in building_types if bt != "castle"]

    # Resolve sizes from config (imported via Building class module).
    from config import BUILDING_SIZES

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        # If engine didn't build one for some reason, create it at center.
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    # Grid start slightly above-left of castle footprint.
    start_gx = max(2, int(getattr(castle, "grid_x", MAP_WIDTH // 2)) - 18)
    start_gy = max(2, int(getattr(castle, "grid_y", MAP_HEIGHT // 2)) - 10)

    positions = _fit_grid_positions(
        building_types=place_types,
        building_sizes=BUILDING_SIZES,
        start_gx=start_gx,
        start_gy=start_gy,
        max_cols=6,
        padding_tiles=1,
    )

    # Place the catalog buildings.
    placed: dict[str, Building] = {}
    for bt, (gx, gy) in positions.items():
        placed[bt] = _place_building(engine, bt, gx, gy)

    # Frame overview roughly centered on the grid.
    # Use castle as anchor; the layout is designed to sit near the castle.
    shots: list[Shot] = []

    shots.append(
        Shot(
            filename="building_catalog_overview.png",
            label="Building Catalog (Overview)",
            center_x=float(getattr(castle, "center_x", getattr(castle, "x", 0.0))),
            center_y=float(getattr(castle, "center_y", getattr(castle, "y", 0.0))),
            zoom=1.0,
            ticks=0,
            meta={"scenario": "building_catalog", "seed": int(seed)},
        )
    )

    # Close-up per building type (including castle).
    def _b_center(obj) -> tuple[float, float]:
        return float(getattr(obj, "center_x", getattr(obj, "x", 0.0))), float(getattr(obj, "center_y", getattr(obj, "y", 0.0)))

    if castle is not None:
        cx, cy = _b_center(castle)
        shots.append(
            Shot(
                filename="building_castle_closeup.png",
                label="Building: castle",
                center_x=cx,
                center_y=cy,
                zoom=2.0,
                ticks=0,
                meta={"building_type": "castle"},
            )
        )

    for bt in building_types:
        if bt == "castle":
            continue
        b = placed.get(bt)
        if b is None:
            continue
        cx, cy = _b_center(b)
        shots.append(
            Shot(
                filename=f"building_{bt}_closeup.png",
                label=f"Building: {bt}",
                center_x=cx,
                center_y=cy,
                zoom=2.0,
                ticks=0,
                meta={"building_type": bt},
            )
        )

    return shots


def scenario_enemy_catalog(engine, *, seed: int, asset_manifest_path: Path = DEFAULT_MANIFEST) -> list[Shot]:
    """
    Spawn one instance of each enemy type (from tools/assets_manifest.json) in a neat row.
    Capture:
    - overview (row)
    - one close-up per enemy type
    """
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    asset_manifest = _load_asset_manifest(asset_manifest_path)
    enemy_types: list[str] = list(asset_manifest.get("enemies", {}).get("types", []))

    # Anchor near the castle but with enough empty space around for close-ups.
    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    base_gx = max(2, int(getattr(castle, "grid_x", MAP_WIDTH // 2)) - 10)
    base_gy = min(MAP_HEIGHT - 4, int(getattr(castle, "grid_y", MAP_HEIGHT // 2)) + 10)

    placed: dict[str, Enemy] = {}
    for i, et in enumerate(enemy_types):
        gx = min(MAP_WIDTH - 3, base_gx + i * 3)
        gy = base_gy
        x, y = _tile_center_px(gx, gy)
        placed[et] = _place_enemy(engine, et, x, y)

    # Overview: center on the row midpoint.
    if enemy_types:
        mid = enemy_types[len(enemy_types) // 2]
        mx, my = float(getattr(placed[mid], "x", 0.0)), float(getattr(placed[mid], "y", 0.0))
    else:
        mx, my = float(getattr(castle, "center_x", 0.0)), float(getattr(castle, "center_y", 0.0))

    shots: list[Shot] = [
        Shot(
            filename="enemy_catalog_overview.png",
            label="Enemy Catalog (Overview)",
            center_x=mx,
            center_y=my,
            zoom=2.0,
            meta={"scenario": "enemy_catalog", "seed": int(seed)},
        )
    ]

    for et in enemy_types:
        e = placed.get(et)
        if e is None:
            continue
        shots.append(
            Shot(
                filename=f"enemy_{et}_closeup.png",
                label=f"Enemy: {et}",
                center_x=float(getattr(e, "x", 0.0)),
                center_y=float(getattr(e, "y", 0.0)),
                zoom=3.0,
                meta={"enemy_type": et},
            )
        )

    return shots


def scenario_base_overview(engine, *, seed: int) -> list[Shot]:
    """
    A representative 'starter town' overview: castle + several core buildings + a few heroes/enemies.
    Intended for style comparisons (scale/readability/contrast).
    """
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))

    # Small curated set of buildings that matter most for readability.
    layout = [
        ("marketplace", cgx + 6, cgy - 2),
        ("inn", cgx + 6, cgy + 2),
        ("blacksmith", cgx - 7, cgy - 2),
        ("guardhouse", cgx - 7, cgy + 3),
        ("warrior_guild", cgx + 2, cgy - 7),
        ("ranger_guild", cgx - 3, cgy - 7),
        ("wizard_guild", cgx + 1, cgy + 7),
        ("rogue_guild", cgx - 3, cgy + 7),
        ("house", cgx + 10, cgy + 6),
        ("farm", cgx + 12, cgy + 9),
        ("food_stand", cgx + 9, cgy + 10),
    ]

    for bt, gx, gy in layout:
        gx = max(2, min(MAP_WIDTH - 3, int(gx)))
        gy = max(2, min(MAP_HEIGHT - 3, int(gy)))
        _place_building(engine, bt, gx, gy)

    # Place a few heroes near the castle for a representative crowd.
    hx, hy = _tile_center_px(cgx + 3, cgy + 1)
    _place_hero(engine, "warrior", hx, hy)
    hx, hy = _tile_center_px(cgx + 4, cgy + 2)
    _place_hero(engine, "ranger", hx, hy)
    hx, hy = _tile_center_px(cgx + 2, cgy + 3)
    _place_hero(engine, "rogue", hx, hy)
    hx, hy = _tile_center_px(cgx + 1, cgy + 2)
    _place_hero(engine, "wizard", hx, hy)

    # Place a couple enemies off to the side to check combat readability layers.
    ex, ey = _tile_center_px(cgx - 12, cgy + 10)
    _place_enemy(engine, "goblin", ex, ey)
    ex, ey = _tile_center_px(cgx - 14, cgy + 10)
    _place_enemy(engine, "wolf", ex, ey)

    def _apply_world_clean(engine2):
        engine2.selected_hero = None
        engine2.selected_building = None
        if hasattr(engine2, "debug_panel"):
            engine2.debug_panel.visible = False
        engine2.screenshot_hide_ui = True

    def _apply_ui_default(engine2):
        engine2.selected_hero = None
        engine2.selected_building = None
        if hasattr(engine2, "debug_panel"):
            engine2.debug_panel.visible = False
        engine2.screenshot_hide_ui = False

    cx = float(getattr(castle, "center_x", getattr(castle, "x", 0.0)))
    cy = float(getattr(castle, "center_y", getattr(castle, "y", 0.0)))
    return [
        Shot(
            filename="base_overview__Z1__world_clean.png",
            label="Base Overview (Z1, world clean)",
            center_x=cx,
            center_y=cy,
            zoom=1.0,
            meta={"scenario": "base_overview", "seed": int(seed), "zoom": 1.0, "ui": "world_clean"},
            apply=_apply_world_clean,
        ),
        Shot(
            filename="base_overview__Z1__ui_default.png",
            label="Base Overview (Z1, UI default)",
            center_x=cx,
            center_y=cy,
            zoom=1.0,
            meta={"scenario": "base_overview", "seed": int(seed), "zoom": 1.0, "ui": "ui_default"},
            apply=_apply_ui_default,
        ),
        Shot(
            filename="base_overview__Z2__world_clean.png",
            label="Base Overview (Z2, world clean)",
            center_x=cx,
            center_y=cy,
            zoom=1.6,
            meta={"scenario": "base_overview", "seed": int(seed), "zoom": 1.6, "ui": "world_clean"},
            apply=_apply_world_clean,
        ),
        Shot(
            filename="base_overview__Z2__ui_default.png",
            label="Base Overview (Z2, UI default)",
            center_x=cx,
            center_y=cy,
            zoom=1.6,
            meta={"scenario": "base_overview", "seed": int(seed), "zoom": 1.6, "ui": "ui_default"},
            apply=_apply_ui_default,
        ),
    ]


def scenario_wk147_goto_flag_verify(engine, *, seed: int) -> list[Shot]:
    """
    WK147 visual proof: command bar Go-To control, live world marker styling, and
    HUD.show_center_error overlay. This is screenshot setup only; mechanics remain
    owned by game systems.
    """
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    # Keep seeded bounties stable during --ticks advancement.
    engine.heroes = []

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        castle = _place_building(engine, "castle", MAP_WIDTH // 2 - 1, MAP_HEIGHT // 2 - 1)

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))

    # Put readable owned buildings close to the seeded marker pair.
    _place_building(engine, "marketplace", max(2, cgx + 5), max(2, cgy - 2))
    _place_building(engine, "inn", max(2, cgx - 7), max(2, cgy + 1))

    normal_gx = max(2, min(MAP_WIDTH - 3, cgx - 5))
    normal_gy = max(2, min(MAP_HEIGHT - 3, cgy + 5))
    goto_gx = max(2, min(MAP_WIDTH - 3, cgx + 5))
    goto_gy = max(2, min(MAP_HEIGHT - 3, cgy + 5))
    normal_x, normal_y = _tile_center_px(normal_gx, normal_gy)
    goto_x, goto_y = _tile_center_px(goto_gx, goto_gy)

    normal_bounty = engine.bounty_system.place_bounty(
        normal_x,
        normal_y,
        reward=75,
        bounty_type="explore",
    )
    goto_bounty = engine.bounty_system.place_bounty(
        goto_x,
        goto_y,
        reward=int(GOTO_FLAG_COST),
        bounty_type="goto",
    )
    normal_bounty.responders = 1
    normal_bounty.responder_count = 1
    normal_bounty.attractiveness_tier = "med"
    normal_bounty.ui_responders = 1
    normal_bounty.ui_attractiveness = "med"
    goto_bounty.responders = 2
    goto_bounty.responder_count = 2
    goto_bounty.attractiveness_tier = "high"
    goto_bounty.ui_responders = 2
    goto_bounty.ui_attractiveness = "high"

    cx = float(getattr(castle, "center_x", getattr(castle, "x", 0.0)))
    cy = float(getattr(castle, "center_y", getattr(castle, "y", 0.0)))
    marker_cx = (normal_x + goto_x) / 2.0
    marker_cy = (normal_y + goto_y) / 2.0

    def _clear_selection(eng: Any) -> None:
        eng.enemies = []
        eng.peasants = []
        eng.guards = []
        eng.show_perf = False
        eng.selected_hero = None
        eng.selected_building = None
        eng.selected_enemy = None
        eng.selected_peasant = None
        hud = getattr(eng, "hud", None)
        if hud is not None:
            try:
                hud._wave_toast_text = None
                hud._wave_toast_countdown_end_ms = 0
            except Exception:
                pass
        if hasattr(eng, "debug_panel"):
            eng.debug_panel.visible = False
        if hasattr(eng, "building_panel"):
            eng.building_panel.deselect()

    def _show_ui(eng: Any) -> None:
        _clear_selection(eng)
        eng.screenshot_hide_ui = False

    def _show_world_markers(eng: Any) -> None:
        _clear_selection(eng)
        eng.screenshot_hide_ui = True

    def _show_center_error(eng: Any) -> None:
        _show_ui(eng)
        show_center_error = getattr(getattr(eng, "hud", None), "show_center_error", None)
        if callable(show_center_error):
            show_center_error(
                "Go-To Flag must be within 5 tiles of a player building.",
                duration_ms=2500,
            )

    shared_meta = {
        "scenario": "wk147_goto_flag_verify",
        "seed": int(seed),
        "goto_bounty_type": "goto",
        "goto_reward": int(GOTO_FLAG_COST),
        "normal_bounty_type": "explore",
        "normal_reward": 75,
        "normal_grid": [int(normal_gx), int(normal_gy)],
        "goto_grid": [int(goto_gx), int(goto_gy)],
    }

    return [
        Shot(
            filename="wk147_goto_flag__01_command_bar_button.png",
            label="WK147 Go-To command bar button",
            center_x=cx,
            center_y=cy,
            zoom=1.0,
            ticks=0,
            apply=_show_ui,
            meta={**shared_meta, "proof": "goto_command_bar_button"},
        ),
        Shot(
            filename="wk147_goto_flag__02_marker_comparison.png",
            label="WK147 Go-To marker vs normal bounty marker",
            center_x=marker_cx,
            center_y=marker_cy,
            zoom=2.0,
            ticks=0,
            apply=_show_world_markers,
            meta={**shared_meta, "proof": "goto_marker_distinct_from_normal_bounty"},
        ),
        Shot(
            filename="wk147_goto_flag__03_center_error_overlay.png",
            label="WK147 HUD center error overlay",
            center_x=cx,
            center_y=cy,
            zoom=1.0,
            ticks=0,
            apply=_show_center_error,
            meta={
                **shared_meta,
                "proof": "hud_show_center_error",
                "error_text": "Go-To Flag must be within 5 tiles of a player building.",
            },
        ),
    ]


def scenario_ui_panels(engine, *, seed: int) -> list[Shot]:
    """
    Capture UI manageability/readability: right info panel (hero/building) + debug panel.
    Uses per-shot apply() hooks to toggle selection and panel visibility.
    """
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))

    # Ensure we have at least one building + hero to select.
    inn = _place_building(engine, "inn", cgx + 6, cgy + 2)
    hx, hy = _tile_center_px(cgx + 3, cgy + 1)
    hero = _place_hero(engine, "warrior", hx, hy)

    # WK131: dress the scenario hero in full gear (weapon + armor + accessory +
    # backpack loot) so the hero-panel Gear block and watch-card gear line are
    # visible in the captures. Capture-only state — never runs in the game.
    try:
        from game.content.items import get_item

        for item_id in ("steel_sword", "chain_mail", "hawk_signet"):
            hero.equip(get_item(item_id))
        hero.add_to_backpack(get_item("healing_potion"))
        hero.add_to_backpack(get_item("swiftness_draught"))
    except Exception:
        pass

    def _apply_clear(engine2):
        engine2.selected_hero = None
        engine2.selected_building = None
        try:
            engine2.screenshot_hide_ui = False
        except Exception:
            pass
        if hasattr(engine2, "debug_panel"):
            engine2.debug_panel.visible = False
        if hasattr(engine2, "building_panel"):
            engine2.building_panel.deselect()

    def _apply_select_hero(engine2):
        _apply_clear(engine2)
        if hasattr(engine2, "hud"):
            engine2.hud.right_panel_visible = True
        engine2.selected_hero = hero

    def _apply_select_building(engine2):
        _apply_clear(engine2)
        if hasattr(engine2, "hud"):
            engine2.hud.right_panel_visible = True
        engine2.selected_building = inn
        if hasattr(engine2, "building_panel"):
            engine2.building_panel.select_building(inn, getattr(engine2, "heroes", []))

    def _apply_marketplace_taxable_gold(engine2):
        from game.entities.buildings.economic import Marketplace

        _apply_clear(engine2)
        if hasattr(engine2, "hud"):
            engine2.hud.right_panel_visible = True
        mp = Marketplace(cgx + 4, cgy - 2)
        mp.is_constructed = True
        mp.potions_researched = True
        mp.stored_tax_gold = 42
        engine2.buildings.append(mp)
        engine2.selected_building = mp
        if hasattr(engine2, "building_panel"):
            engine2.building_panel.select_building(mp, getattr(engine2, "heroes", []))

    def _apply_sidebar_pin_split(engine2):
        from game.sim.timebase import now_ms as sim_now_ms

        _apply_select_hero(engine2)
        hid = str(getattr(hero, "hero_id", "") or "")
        if hasattr(engine2, "hud"):
            engine2.hud._pin_slot.pin(hid, int(sim_now_ms()))
            engine2.hud._pin_slot.pinned_name = str(getattr(hero, "name", "Hero"))
            engine2.hud._pin_slot._just_pinned = False
            engine2.hud._watch_card_expanded = True
            engine2.hud._left_split_fracs = {"main": 0.32, "watch": 0.68}

    def _apply_pinned_chat(engine2):
        """WK115 BUG 3: pinned watch hero with Chat pressed — card must grow to fit chat."""
        from game.sim.timebase import now_ms as sim_now_ms

        _apply_select_hero(engine2)
        hid = str(getattr(hero, "hero_id", "") or "")
        hud = getattr(engine2, "hud", None)
        if hud is not None:
            hud._pin_slot.pin(hid, int(sim_now_ms()))
            hud._pin_slot.pinned_name = str(getattr(hero, "name", "Hero"))
            hud._pin_slot._just_pinned = False
            hud._watch_card_expanded = True
            hud._chat_visible = True
            # Small watch fraction so the un-grown split would be too short for the
            # chatbox; the BUG 3 fix must grow the watch segment to fit the chat band.
            hud._left_split_fracs = {"main": 0.7, "watch": 0.3}
            cp = getattr(hud, "_chat_panel", None)
            if cp is not None:
                cp.start_conversation(hero)
                cp.conversation_history.clear()
                cp.conversation_history.extend(
                    [
                        {"role": "player", "text": "Hold the gate while I rally the others."},
                        {"role": "hero", "text": "Aye, my liege — nothing passes me."},
                        {"role": "player", "text": "Good. Watch the treeline."},
                    ]
                )

    def _apply_debug_open(engine2):
        _apply_select_hero(engine2)
        if hasattr(engine2, "debug_panel"):
            engine2.debug_panel.visible = True

    def _apply_right_panel_hidden(engine2):
        _apply_clear(engine2)
        if hasattr(engine2, "hud"):
            engine2.hud.right_panel_visible = False
        engine2.selected_hero = hero

    def _apply_select_tax_collector(engine2):
        _apply_clear(engine2)
        if hasattr(engine2, "hud"):
            engine2.hud.right_panel_visible = True
        tc = getattr(engine2, "tax_collector", None)
        if tc is not None:
            engine2.selected_hero = tc

    cx = float(getattr(castle, "center_x", getattr(castle, "x", 0.0)))
    cy = float(getattr(castle, "center_y", getattr(castle, "y", 0.0)))
    return [
        Shot(
            filename="ui_panels_hero.png",
            label="UI Panels: Hero Selected (Right Panel)",
            center_x=cx,
            center_y=cy,
            zoom=1.4,
            meta={"scenario": "ui_panels", "mode": "hero"},
            apply=_apply_select_hero,
        ),
        Shot(
            filename="ui_panels_hidden.png",
            label="UI Panels: Right Panel Hidden",
            center_x=cx,
            center_y=cy,
            zoom=1.4,
            meta={"scenario": "ui_panels", "mode": "hidden"},
            apply=_apply_right_panel_hidden,
        ),
        Shot(
            filename="ui_panels_building.png",
            label="UI Panels: Building Selected (Right Panel)",
            center_x=cx,
            center_y=cy,
            zoom=1.4,
            meta={"scenario": "ui_panels", "mode": "building"},
            apply=_apply_select_building,
        ),
        Shot(
            filename="ui_panels_debug.png",
            label="UI Panels: Debug Panel Open",
            center_x=cx,
            center_y=cy,
            zoom=1.4,
            meta={"scenario": "ui_panels", "mode": "debug"},
            apply=_apply_debug_open,
        ),
        Shot(
            filename="ui_panels_tax_collector.png",
            label="UI Panels: Tax Collector Selected (Left Panel)",
            center_x=cx,
            center_y=cy,
            zoom=1.4,
            meta={"scenario": "ui_panels", "mode": "tax_collector"},
            apply=_apply_select_tax_collector,
        ),
        Shot(
            filename="ui_panels_sidebar_split.png",
            label="UI Panels: Pinned Watch + Hero Split (WK61-R10)",
            center_x=cx,
            center_y=cy,
            zoom=1.4,
            meta={"scenario": "ui_panels", "mode": "sidebar_split"},
            apply=_apply_sidebar_pin_split,
        ),
        Shot(
            filename="ui_panels_marketplace_tax.png",
            label="UI Panels: Marketplace Taxable Gold $42 (WK61-R10)",
            center_x=cx,
            center_y=cy,
            zoom=1.4,
            meta={"scenario": "ui_panels", "mode": "marketplace_tax"},
            apply=_apply_marketplace_taxable_gold,
        ),
        Shot(
            filename="ui_panels_pinned_chat.png",
            label="UI Panels: Pinned Watch Hero + Chat Open (WK115 BUG 3)",
            center_x=cx,
            center_y=cy,
            zoom=1.4,
            meta={"scenario": "ui_panels", "mode": "pinned_chat"},
            apply=_apply_pinned_chat,
        ),
    ]


def scenario_ui_pause_menu(engine, *, seed: int) -> list[Shot]:
    """Capture the ESC pause menu UI."""
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)
    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    def _apply_pause(engine2):
        try:
            engine2.screenshot_hide_ui = False
        except Exception:
            pass
        if hasattr(engine2, "pause_menu"):
            engine2.pause_menu.open()
            engine2.pause_menu.current_page = "main"

    cx = float(getattr(castle, "center_x", getattr(castle, "x", 0.0)))
    cy = float(getattr(castle, "center_y", getattr(castle, "y", 0.0)))
    return [
        Shot(
            filename="ui_pause_menu.png",
            label="UI: Pause Menu (ESC)",
            center_x=cx,
            center_y=cy,
            zoom=1.2,
            meta={"scenario": "ui_pause_menu", "seed": int(seed)},
            apply=_apply_pause,
        ),
    ]


def scenario_ui_build_catalog(engine, *, seed: int) -> list[Shot]:
    """Capture the castle build catalog UI."""
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)
    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    def _apply_catalog(engine2):
        try:
            engine2.screenshot_hide_ui = False
        except Exception:
            pass
        if hasattr(engine2, "build_catalog_panel"):
            engine2.build_catalog_panel.open()

    cx = float(getattr(castle, "center_x", getattr(castle, "x", 0.0)))
    cy = float(getattr(castle, "center_y", getattr(castle, "y", 0.0)))
    return [
        Shot(
            filename="ui_build_catalog.png",
            label="UI: Build Catalog",
            center_x=cx,
            center_y=cy,
            zoom=1.2,
            meta={"scenario": "ui_build_catalog", "seed": int(seed)},
            apply=_apply_catalog,
        ),
    ]


def scenario_ui_audio_blacksmith(engine, *, seed: int) -> list[Shot]:
    """
    V1.3 extension capture set:
    - Audio page (3 sliders)
    - Blacksmith panel with research/purchase info
    """
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))
    blacksmith = _place_building(engine, "blacksmith", cgx + 6, cgy - 2)

    def _apply_audio(engine2):
        if hasattr(engine2, "screenshot_hide_ui"):
            engine2.screenshot_hide_ui = False
        if hasattr(engine2, "pause_menu"):
            engine2.pause_menu.open()
            engine2.pause_menu.current_page = "audio"

    def _apply_blacksmith(engine2):
        if hasattr(engine2, "screenshot_hide_ui"):
            engine2.screenshot_hide_ui = False
        if hasattr(engine2, "hud"):
            engine2.hud.right_panel_visible = True
        engine2.selected_hero = None
        engine2.selected_building = blacksmith

    cx = float(getattr(castle, "center_x", getattr(castle, "x", 0.0)))
    cy = float(getattr(castle, "center_y", getattr(castle, "y", 0.0)))
    bx = float(getattr(blacksmith, "center_x", getattr(blacksmith, "x", 0.0)))
    by = float(getattr(blacksmith, "center_y", getattr(blacksmith, "y", 0.0)))

    return [
        Shot(
            filename="ui_audio_page.png",
            label="UI: Audio Page (3 Sliders)",
            center_x=cx,
            center_y=cy,
            zoom=1.2,
            meta={"scenario": "ui_audio_blacksmith", "seed": int(seed), "page": "audio"},
            apply=_apply_audio,
        ),
        Shot(
            filename="ui_blacksmith_panel.png",
            label="UI: Blacksmith Panel",
            center_x=bx,
            center_y=by,
            zoom=1.6,
            meta={"scenario": "ui_audio_blacksmith", "seed": int(seed), "panel": "blacksmith"},
            apply=_apply_blacksmith,
        ),
    ]


def scenario_ui_polish_after(engine, *, seed: int) -> list[Shot]:
    """
    V1.3 UI polish capture set:
    - base overview (UI on)
    - right panel states (hero/building + hidden + debug)
    - pause menu
    - build catalog
    """
    shots: list[Shot] = []
    shots.extend(scenario_base_overview(engine, seed=int(seed)))
    shots.extend(scenario_ui_panels(engine, seed=int(seed)))
    shots.extend(scenario_ui_pause_menu(engine, seed=int(seed)))
    shots.extend(scenario_ui_build_catalog(engine, seed=int(seed)))
    return shots


def scenario_world_variation(engine, *, seed: int) -> list[Shot]:
    """
    V1.3 terrain/trees variety capture set (UI visible).
    Focuses on grass + trees + paths without fog edits.
    """
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    focus_gx, focus_gy = _find_terrain_focus(engine.world)
    focus_x, focus_y = _tile_center_px(focus_gx, focus_gy)

    def _apply_ui_visible(engine2):
        if hasattr(engine2, "screenshot_hide_ui"):
            engine2.screenshot_hide_ui = False

    return [
        Shot(
            filename="world_variation_overview.png",
            label="World Variation (Overview)",
            center_x=focus_x,
            center_y=focus_y,
            zoom=1.6,
            ticks=0,
            apply=_apply_ui_visible,
            meta={"scenario": "world_variation", "seed": int(seed)},
        ),
        Shot(
            filename="world_variation_closeup.png",
            label="World Variation (Close-up)",
            center_x=focus_x,
            center_y=focus_y,
            zoom=2.4,
            ticks=0,
            apply=_apply_ui_visible,
            meta={"scenario": "world_variation", "seed": int(seed), "zoom": "closeup"},
        ),
    ]


def _place_worker(engine, worker_type: str, x: float, y: float):
    """Place a worker (peasant or tax_collector) at the given coordinates."""
    if worker_type == "peasant":
        from game.entities.peasant import Peasant
        w = Peasant(float(x), float(y))
        engine.peasants.append(w)
        return w
    elif worker_type == "tax_collector":
        from game.entities.tax_collector import TaxCollector
        # TaxCollector needs a castle reference; use the first castle found
        castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
        if castle is None:
            # Create a dummy castle if none exists
            gx = MAP_WIDTH // 2 - 1
            gy = MAP_HEIGHT // 2 - 1
            castle = _place_building(engine, "castle", gx, gy)
        w = TaxCollector(castle)
        w.x = float(x)
        w.y = float(y)
        engine.tax_collector = w
        return w
    else:
        raise ValueError(f"Unknown worker type: {worker_type}")


def scenario_worker_catalog(engine, *, seed: int, asset_manifest_path: Path = DEFAULT_MANIFEST) -> list[Shot]:
    """
    Spawn one instance of each worker type (peasant, tax_collector) near the castle.
    Capture:
    - overview (both workers visible)
    - one close-up per worker type
    """
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    asset_manifest = _load_asset_manifest(asset_manifest_path)
    worker_types: list[str] = list(asset_manifest.get("workers", {}).get("types", []))

    # Anchor near the castle
    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))

    placed: dict[str, object] = {}
    for i, wt in enumerate(worker_types):
        gx = cgx + 4 + i * 3
        gy = cgy + 2
        x, y = _tile_center_px(gx, gy)
        placed[wt] = _place_worker(engine, wt, x, y)

    # Overview: center on the midpoint between workers
    if worker_types:
        mid = worker_types[len(worker_types) // 2]
        w = placed.get(mid)
        if w is not None:
            mx, my = float(getattr(w, "x", 0.0)), float(getattr(w, "y", 0.0))
        else:
            mx, my = float(getattr(castle, "center_x", 0.0)), float(getattr(castle, "center_y", 0.0))
    else:
        mx, my = float(getattr(castle, "center_x", 0.0)), float(getattr(castle, "center_y", 0.0))

    shots: list[Shot] = [
        Shot(
            filename="worker_catalog_overview.png",
            label="Worker Catalog (Overview)",
            center_x=mx,
            center_y=my,
            zoom=2.0,
            meta={"scenario": "worker_catalog", "seed": int(seed)},
        )
    ]

    for wt in worker_types:
        w = placed.get(wt)
        if w is None:
            continue
        shots.append(
            Shot(
                filename=f"worker_{wt}_closeup.png",
                label=f"Worker: {wt}",
                center_x=float(getattr(w, "x", 0.0)),
                center_y=float(getattr(w, "y", 0.0)),
                zoom=3.0,
                meta={"worker_type": wt},
            )
        )

    return shots


def scenario_ranged_projectiles(engine, *, seed: int) -> list[Shot]:
    """
    Capture ranged projectiles mid-flight.
    Places a ranged attacker (ranger or skeleton_archer) and a target, then advances
    sim ticks to trigger an attack and capture when projectile is visible.
    """
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    # Place castle as anchor
    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))

    # Place a ranged attacker (ranger) and a target (enemy)
    attacker_x, attacker_y = _tile_center_px(cgx - 5, cgy)
    target_x, target_y = _tile_center_px(cgx + 5, cgy)

    attacker = _place_hero(engine, "ranger", attacker_x, attacker_y)
    target = _place_enemy(engine, "goblin", target_x, target_y)

    # Set up attack state (attacker targets the enemy)
    if hasattr(attacker, "target"):
        attacker.target = target
    if hasattr(attacker, "state"):
        attacker.state = "attack"  # or whatever the attack state constant is

    # Center point between attacker and target (where projectile should be mid-flight)
    mid_x = (attacker_x + target_x) / 2.0
    mid_y = (attacker_y + target_y) / 2.0

    shots: list[Shot] = [
        Shot(
            filename="ranged_projectiles_overview.png",
            label="Ranged Projectiles (Overview)",
            center_x=mid_x,
            center_y=mid_y,
            zoom=2.0,
            ticks=20,  # WK5 Build B: Updated for slower projectiles (250-450ms = 15-27 ticks at 60 FPS). 20 ticks = mid-flight.
            meta={"scenario": "ranged_projectiles", "seed": int(seed), "attacker": "ranger", "target": "goblin"},
        ),
        Shot(
            filename="ranged_projectiles_closeup.png",
            label="Ranged Projectiles (Close-up)",
            center_x=mid_x,
            center_y=mid_y,
            zoom=3.5,
            ticks=25,  # WK5 Build B: Updated for slower projectiles. 25 ticks = later in flight, still visible.
            meta={"scenario": "ranged_projectiles", "seed": int(seed), "zoom": "closeup"},
        ),
    ]

    return shots


def scenario_building_debris(engine, *, seed: int) -> list[Shot]:
    """
    Capture building debris after manual demolition.
    Places a house, advances a few ticks, demolishes it deterministically, then captures post-demolish frame showing debris.
    
    WK5 Hotfix: Ensures debris is clearly visible after demolition.
    """
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    # Place castle as anchor
    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))

    # Place a house building near the castle
    house_gx = cgx + 4
    house_gy = cgy + 2
    house = _place_building(engine, "house", house_gx, house_gy)

    # Get building center for camera (use this even after demolition for debris location)
    house_x = float(getattr(house, "center_x", getattr(house, "x", 0.0)))
    house_y = float(getattr(house, "center_y", getattr(house, "y", 0.0)))

    # Create a closure to capture the house reference for demolition
    # Note: apply() is called AFTER tick advance, so we demolish it after letting it settle
    def demolish_house(eng):
        """Demolish the house by setting hp=0 and calling cleanup to trigger debris spawning."""
        # Find the house by grid position (deterministic lookup)
        for b in eng.buildings:
            if (getattr(b, "building_type", "") == "house" and
                int(getattr(b, "grid_x", -1)) == house_gx and
                int(getattr(b, "grid_y", -1)) == house_gy):
                b.hp = 0
                # Call cleanup to trigger debris spawning (emit_messages=False to avoid HUD noise)
                if hasattr(eng, "_cleanup_destroyed_buildings"):
                    eng._cleanup_destroyed_buildings(emit_messages=False)
                break

    shots: list[Shot] = [
        Shot(
            filename="building_debris_overview.png",
            label="Building Debris (Overview)",
            center_x=house_x,
            center_y=house_y,
            zoom=2.0,
            ticks=3,  # Advance 3 ticks to let building settle visually
            apply=demolish_house,  # Demolish after tick advance (cleanup triggers debris event)
            meta={"scenario": "building_debris", "seed": int(seed), "building_type": "house"},
        ),
        Shot(
            filename="building_debris_closeup.png",
            label="Building Debris (Close-up)",
            center_x=house_x,
            center_y=house_y,
            zoom=3.5,
            ticks=1,  # Advance 1 tick after demolition to ensure debris VFX is spawned and visible
            meta={"scenario": "building_debris", "seed": int(seed), "zoom": "closeup"},
        ),
    ]

    return shots


def scenario_bounty_in_black_fog(engine, *, seed: int) -> list[Shot]:
    """
    Capture bounty marker visible in solid black fog (UNSEEN visibility).
    Places a bounty at unrevealed coordinates and ensures the marker is visible.
    
    WK6: Ensures bounties are visible even in black fog and Rangers can path to them.
    """
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    
    # Place castle as anchor
    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))

    # Reveal only the castle area (keep bounty area in black fog)
    # Use _reveal_all for now, then manually set bounty area to UNSEEN
    _reveal_all(engine.world)
    
    # Place bounty at unrevealed coordinates (far from castle, in black fog)
    bounty_gx = cgx + 20
    bounty_gy = cgy + 15
    bounty_x, bounty_y = _tile_center_px(bounty_gx, bounty_gy)
    
    # Ensure bounty tile and surrounding area are UNSEEN (black fog)
    from game.world import Visibility
    if hasattr(engine.world, "visibility"):
        vis = engine.world.visibility
        # Set bounty area to UNSEEN (black fog)
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                tx = bounty_gx + dx
                ty = bounty_gy + dy
                if 0 <= tx < len(vis[0]) and 0 <= ty < len(vis):
                    vis[ty][tx] = Visibility.UNSEEN
        # Also clear from currently_visible set if it exists
        if hasattr(engine.world, "_currently_visible"):
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    tx = bounty_gx + dx
                    ty = bounty_gy + dy
                    engine.world._currently_visible.discard((tx, ty))

    # Place bounty using bounty system
    if hasattr(engine, "bounty_system"):
        engine.bounty_system.place_bounty(bounty_x, bounty_y, reward=100, bounty_type="explore")
    else:
        # Fallback: create bounty manually if system not available
        from game.systems.bounty import Bounty
        if not hasattr(engine, "bounties"):
            engine.bounties = []
        bounty = Bounty(bounty_x, bounty_y, reward=100, bounty_type="explore")
        engine.bounties.append(bounty)

    shots: list[Shot] = [
        Shot(
            filename="bounty_in_black_fog_overview.png",
            label="Bounty in Black Fog (Overview)",
            center_x=bounty_x,
            center_y=bounty_y,
            zoom=2.0,
            ticks=0,
            meta={"scenario": "bounty_in_black_fog", "seed": int(seed), "bounty_type": "explore"},
        ),
        Shot(
            filename="bounty_in_black_fog_closeup.png",
            label="Bounty in Black Fog (Close-up)",
            center_x=bounty_x,
            center_y=bounty_y,
            zoom=3.5,
            ticks=0,
            meta={"scenario": "bounty_in_black_fog", "seed": int(seed), "zoom": "closeup"},
        ),
    ]

    return shots


def scenario_building_menu_open(engine, *, seed: int) -> list[Shot]:
    """
    Capture build menu panel when open.
    Opens the build menu and captures the clickable building list UI.
    
    WK6: Ensures build menu UI is visible and functional.
    """
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    # Place castle as anchor
    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    # Place a few buildings for context
    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))
    _place_building(engine, "marketplace", cgx + 6, cgy - 2)
    _place_building(engine, "inn", cgx + 6, cgy + 2)

    # Get castle center for camera
    castle_x = float(getattr(castle, "center_x", getattr(castle, "x", 0.0)))
    castle_y = float(getattr(castle, "center_y", getattr(castle, "y", 0.0)))

    # Apply hook to open build list panel (WK6)
    def _open_build_menu(eng):
        """Open the build list panel (BuildingListPanel)."""
        # Ensure UI is visible (not hidden for screenshots)
        if hasattr(eng, "screenshot_hide_ui"):
            eng.screenshot_hide_ui = False
        # Open building list panel (WK6 implementation)
        if hasattr(eng, "building_list_panel"):
            eng.building_list_panel.visible = True
            # Ensure panel is properly initialized
            if hasattr(eng.building_list_panel, "toggle"):
                # Use toggle to ensure proper state
                if not eng.building_list_panel.visible:
                    eng.building_list_panel.toggle()

    shots: list[Shot] = [
        Shot(
            filename="building_menu_open_overview.png",
            label="Building Menu Open (Overview)",
            center_x=castle_x,
            center_y=castle_y,
            zoom=1.5,
            ticks=0,
            apply=_open_build_menu,
            meta={"scenario": "building_menu_open", "seed": int(seed), "ui": "menu_open"},
        ),
        Shot(
            filename="building_menu_open_closeup.png",
            label="Building Menu Open (Close-up)",
            center_x=castle_x,
            center_y=castle_y,
            zoom=2.5,
            ticks=0,
            apply=_open_build_menu,
            meta={"scenario": "building_menu_open", "seed": int(seed), "zoom": "closeup", "ui": "menu_open"},
        ),
    ]

    return shots


def scenario_wk52_pin_alerts(engine, *, seed: int) -> list[Shot]:
    """WK52: Pinned hero watch card, radar minimap, memorial overlay."""
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))
    _place_building(engine, "inn", cgx + 6, cgy + 2)
    hx, hy = _tile_center_px(cgx + 3, cgy + 1)
    hero = _place_hero(engine, "warrior", hx, hy)
    _place_enemy(engine, "wolf", hx + 180.0, hy + 120.0)

    from game.sim.timebase import now_ms as sim_now_ms

    cx = float(getattr(castle, "center_x", getattr(castle, "x", 0.0)))
    cy = float(getattr(castle, "center_y", getattr(castle, "y", 0.0)))

    def _prep_base(eng: Any) -> None:
        eng.screenshot_hide_ui = False
        eng.selected_hero = hero

    def _prep(eng: Any) -> None:
        _prep_base(eng)
        eng.hud._pin_slot.pin(str(hero.hero_id), int(sim_now_ms()))
        eng.hud._pin_slot.pinned_name = str(hero.name)

    def _apply_left_unpinned(eng: Any) -> None:
        _prep_base(eng)
        eng.hud._pin_slot.unpin()

    def _apply_expanded(eng: Any) -> None:
        _prep(eng)
        eng.hud._watch_card_expanded = True

    def _apply_minimized(eng: Any) -> None:
        _prep(eng)
        eng.hud._watch_card_expanded = False

    def _apply_radar(eng: Any) -> None:
        _apply_expanded(eng)

    def _apply_memorial(eng: Any) -> None:
        _prep(eng)
        from game.ui.memorial_card import MemorialRecord

        eng.hud._pending_memorial = MemorialRecord(
            hero_id=str(hero.hero_id),
            name=str(hero.name),
            hero_class="warrior",
            level=5,
            enemies_defeated=12,
            bounties_claimed=3,
            gold_earned=400,
        )
    def _apply_building_menu(eng: Any) -> None:
        _prep(eng)
        eng.hud._watch_card_expanded = True
        wg = next((b for b in eng.buildings if getattr(b, "building_type", "") == "warrior_guild"), None)
        if wg is None:
            wg = _place_building(eng, "warrior_guild", cgx + 5, cgy + 2)
        eng.selected_building = wg
        eng.selected_peasant = None
        eng.building_panel.select_building(wg, eng.heroes)

    def _apply_building_interior(eng: Any) -> None:
        _apply_building_menu(eng)
        wg = eng.selected_building
        if wg is not None and hasattr(eng.hud, "building_interior_overlay"):
            eng.hud.building_interior_overlay.show(wg)
            eng.paused = True

    return [
        Shot(
            filename="wk52_watch_card_expanded.png",
            label="WK52 watch card expanded",
            center_x=cx,
            center_y=cy,
            zoom=1.0,
            ticks=0,
            apply=_apply_expanded,
            meta={"scenario": "wk52_pin_alerts", "seed": int(seed)},
        ),
        Shot(
            filename="wk52_watch_card_minimized.png",
            label="WK52 watch card minimized",
            center_x=cx,
            center_y=cy,
            zoom=1.0,
            ticks=0,
            apply=_apply_minimized,
            meta={"scenario": "wk52_pin_alerts", "seed": int(seed)},
        ),
        Shot(
            filename="wk52_pin_radar_minimap.png",
            label="WK52 radar minimap",
            center_x=cx,
            center_y=cy,
            zoom=1.0,
            ticks=0,
            apply=_apply_radar,
            meta={"scenario": "wk52_pin_alerts", "seed": int(seed)},
        ),
        Shot(
            filename="wk52_left_menu_unpinned.png",
            label="WK52 Heroes column unpinned vs minimap",
            center_x=cx,
            center_y=cy,
            zoom=1.0,
            ticks=0,
            apply=_apply_left_unpinned,
            meta={"scenario": "wk52_pin_alerts", "seed": int(seed)},
        ),
        Shot(
            filename="wk52_building_menu.png",
            label="WK52 building menu left column with pin",
            center_x=cx,
            center_y=cy,
            zoom=1.0,
            ticks=0,
            apply=_apply_building_menu,
            meta={"scenario": "wk52_pin_alerts", "seed": int(seed)},
        ),
        Shot(
            filename="wk52_building_interior.png",
            label="WK52 building interior overlay",
            center_x=cx,
            center_y=cy,
            zoom=1.0,
            ticks=0,
            apply=_apply_building_interior,
            meta={"scenario": "wk52_pin_alerts", "seed": int(seed)},
        ),
        Shot(
            filename="wk52_memorial_card.png",
            label="WK52 memorial card",
            center_x=cx,
            center_y=cy,
            zoom=1.0,
            ticks=0,
            apply=_apply_memorial,
            meta={"scenario": "wk52_pin_alerts", "seed": int(seed)},
        ),
    ]


def _building_type_key(building) -> str:
    bt = getattr(building, "building_type", "")
    return str(getattr(bt, "value", bt) or "").strip().lower()


def _seed_tax_gold_for_capture(engine) -> list[str]:
    """Seed deterministic tax gold on every tax-stash building (WK61 hold-G capture)."""
    seeded: list[str] = []
    for building in list(getattr(engine, "buildings", []) or []):
        bts = _building_type_key(building)
        if bts not in TAX_STASH_BUILDING_TYPES:
            continue
        if hasattr(building, "add_tax_gold"):
            building.add_tax_gold(42)
        else:
            building.stored_tax_gold = 42
        seeded.append(bts)
    return seeded


URSINA_CAPTURE_SCENARIOS: dict[str, dict[str, object]] = {
    "town_walls": {
        "patch_path": "tools/town_walls_capture.py",
        "default_ticks": 240,
        "default_out_subdir": "wk186_town_walls",
        "stem": "walls",
        "env": {"KINGDOM_URSINA_REVEAL_ON_START": "1", "KINGDOM_URSINA_FPS_OVERLAY": "0"},
    },
    # WK158 W6 (Agent 09; tools/ is Agent 12's lane — flagged for review): the
    # default capture framing is ~39deg top-down and never shows the W6 sky
    # card / horizon fog / world-edge fade. This scenario tilts the wk156 rig
    # to a low pitch + widens the lens (patch re-stamps the pose each tick).
    # PM framing knobs: KINGDOM_WK158_SKY_PITCH (13), KINGDOM_WK158_SKY_YAW
    # (25), KINGDOM_WK158_SKY_ZOOM (0.6). For the fogged "floating void"
    # comparison leg, run with KINGDOM_URSINA_REVEAL_ON_START=0. A/B the sky
    # itself with KINGDOM_ENV_SKY/KINGDOM_ENV_FOG/KINGDOM_ENV_EDGE_FADE=0.
    "wk158_sky_horizon": {
        "patch_path": "tools/wk158_sky_horizon_capture_patch.py",
        "default_ticks": 480,
        "default_out_subdir": "wk158_sky_horizon",
        "stem": "sky_horizon",
        "env": {
            "KINGDOM_URSINA_REVEAL_ON_START": "1",
            "KINGDOM_URSINA_FPS_OVERLAY": "0",
        },
    },
    "wk61_hold_g_tax_overlay": {
        "patch_path": "tools/wk61_r10_capture_patch.py",
        "default_ticks": 5400,
        "default_out_subdir": "wk61_r10_hold_g",
        "stem": "hold_g_tax_overlay",
        "env": {
            "KINGDOM_URSINA_PREFAB_TEST_LAYOUT": "1",
            "KINGDOM_URSINA_REVEAL_ON_START": "1",
            "KINGDOM_URSINA_EDITORCAMERA": "0",
            "KINGDOM_URSINA_CAM_FOCUS_SPAN": "32",
        },
    },
    # WK67 Round A-2 (Wave 5): the primary (Ursina) renderer had NO registered
    # melee-combat capture scenario — thin coverage of the unit-render/anim boundary.
    # This spawns a warrior hero adjacent to a goblin near the castle, forces a melee
    # strike + hurt one-shot, and holds the pose for a byte-reproducible capture under
    # DETERMINISTIC_SIM (fixed castle-focus camera at blend=0; FPS/frame-time debug
    # overlay disabled by the patch so only the deterministic scene is in the PNG).
    "ursina_melee_combat": {
        # ~8s warmup (480 ticks at 60 Hz) so terrain/models/shaders are fully loaded
        # before the grab — the held strike pose is tick-independent, but the scene
        # must have rendered. A shorter warmup can capture a pre-render (blank) frame
        # on a cold model cache.
        "patch_path": "tools/wk67_combat_capture_patch.py",
        "default_ticks": 480,
        "default_out_subdir": "wk67_combat",
        "stem": "ursina_melee_combat",
        "env": {
            "KINGDOM_URSINA_REVEAL_ON_START": "1",
            "KINGDOM_URSINA_EDITORCAMERA": "0",
            "KINGDOM_URSINA_CAM_FOCUS_BUILDING_TYPE": "castle",
            "KINGDOM_URSINA_CAM_FOCUS_SPAN": "16",
        },
    },
    # WK122-T3: deterministic guardhouse two-arrow capture (Jaimie's explicit ask —
    # "start the game with the guard tower firing at an enemy and screenshot to make
    # sure you see 2 distinct arrows"). The patch places the REAL Guardhouse + ONE
    # goblin within GUARDHOUSE_ARROW_RANGE_TILES (default 3 tiles apart), holds the
    # goblin alive/in-range, resets _arrow_timer each tick so the live Guardhouse.update
    # genuinely fires (faithfulness/integration proof), and pins two mid-flight
    # ProjectileVFX (distinct guardhouse origins, factor 40 X / 8 Y -> +/-20px / +/-4px,
    # the same the real building uses -> same target) AFTER the tick so the grab always
    # shows two distinct arrow billboards. Fixed oblique camera framed (tight, span 4)
    # on the TWO-ARROW midpoint so the small billboards read; FPS overlay disabled.
    # PM can iterate framing without code edits via env knobs (no default override
    # needed here): KINGDOM_WK122_SEP_TILES (int 3), KINGDOM_WK122_CAM_SPAN (4.0),
    # KINGDOM_WK122_CAM_ELEV (0.8), KINGDOM_WK122_PROGRESS (0.4),
    # KINGDOM_WK122_ARROW_OFFSET_X (40.0), KINGDOM_WK122_ARROW_OFFSET_Y (8.0).
    "ursina_guardhouse_arrows": {
        "patch_path": "tools/wk122_guardhouse_arrows_capture_patch.py",
        "default_ticks": 480,
        "default_out_subdir": "wk122_guardhouse_arrows",
        "stem": "guardhouse_arrows",
        "env": {
            "KINGDOM_URSINA_REVEAL_ON_START": "1",
            "KINGDOM_URSINA_EDITORCAMERA": "0",
        },
    },
    # WK124-T3: deterministic WIZARD spell capture. The patch places ONE real
    # Hero(hero_class="wizard") + ONE goblin ~3 tiles apart (inside the wizard's
    # 4.5-tile WIZARD_ATTACK_RANGE_TILES), holds the enemy alive/in-range, resets
    # the wizard attack_cooldown each tick so the live CombatSystem genuinely emits
    # a ranged_projectile {projectile_kind:"magic"} (faithfulness/integration proof),
    # and pins ONE mid-flight ProjectileVFX(kind="magic") AFTER the tick so the grab
    # always shows the purple magic orb. The wizard's "attack" (staff cast) clip is
    # locked to a mid-cast frame so the body cast-pose holds. Fixed oblique camera
    # framed (span 5) on the held orb; FPS overlay disabled. PM framing knobs (no
    # default override needed): KINGDOM_WK124_SEP_TILES (3), KINGDOM_WK124_CAM_SPAN
    # (5.0), KINGDOM_WK124_CAM_ELEV (0.8), KINGDOM_WK124_PROGRESS (0.45). Scene is
    # selected by KINGDOM_WK124_SCENE=wizard (set below).
    "ursina_wizard_cast": {
        "patch_path": "tools/wk124_wizard_cleric_capture_patch.py",
        "default_ticks": 480,
        "default_out_subdir": "wk124_wizard_cast",
        "stem": "wizard_cast",
        "env": {
            "KINGDOM_URSINA_REVEAL_ON_START": "1",
            "KINGDOM_URSINA_EDITORCAMERA": "0",
            "KINGDOM_URSINA_DISABLE_NEUTRAL_SPAWN": "1",
            "KINGDOM_WK124_SCENE": "wizard",
        },
    },
    # WK124-T4: deterministic CLERIC heal capture. The patch places ONE real
    # Hero(hero_class="cleric") + ONE wounded Hero(hero_class="warrior") ally ~2 tiles
    # apart (inside CLERIC_HEAL_RADIUS_TILES=4), re-wounds the ally below the 0.85
    # heal threshold and resets the cleric _heal_cooldown_until_ms each tick so the
    # live ClericHealSystem genuinely emits hero_heal (faithfulness), and pins ONE
    # mid-flight ProjectileVFX(kind="heal") AFTER the tick so the grab always shows the
    # GREEN heal bolt cleric->ally. (The green particle burst is pygame-only; the heal
    # billboard is what reads in the Ursina 3D path.) Fixed oblique camera framed
    # (span 5) on the held bolt; FPS overlay disabled. Same KINGDOM_WK124_* framing
    # knobs as the wizard scene. Scene selected by KINGDOM_WK124_SCENE=cleric.
    "ursina_cleric_heal": {
        "patch_path": "tools/wk124_wizard_cleric_capture_patch.py",
        "default_ticks": 480,
        "default_out_subdir": "wk124_cleric_heal",
        "stem": "cleric_heal",
        "env": {
            "KINGDOM_URSINA_REVEAL_ON_START": "1",
            "KINGDOM_URSINA_EDITORCAMERA": "0",
            "KINGDOM_URSINA_DISABLE_NEUTRAL_SPAWN": "1",
            "KINGDOM_WK124_SCENE": "cleric",
        },
    },
    # WK132: one-shot capture of a single new POI prefab placed (discovered) south of
    # the castle with a fixed footprint-framed oblique camera. Select the POI with
    # KINGDOM_WK132_POI (mysterious_well | ruined_outpost | windmill_ruin |
    # ancient_ruins | dragon_cave); framing knobs KINGDOM_WK132_CAM_SPAN /
    # KINGDOM_WK132_CAM_ELEV. Run once per POI, overriding the env var:
    #   $env:KINGDOM_WK132_POI="dragon_cave"; python tools/run_ursina_capture_once.py `
    #       --scenario ursina_wk132_poi --out docs/screenshots/wk132_pois --stem dragon_cave
    "ursina_wk132_poi": {
        "patch_path": "tools/wk132_poi_capture_patch.py",
        "default_ticks": 480,
        "default_out_subdir": "wk132_pois",
        "stem": "wk132_poi",
        "env": {
            "KINGDOM_URSINA_REVEAL_ON_START": "1",
            "KINGDOM_URSINA_EDITORCAMERA": "0",
            "KINGDOM_URSINA_DISABLE_NEUTRAL_SPAWN": "1",
        },
    },
    # WK133: Herald's Post + Quest-Giver NPC + yellow "!" capture. Places a constructed
    # post, the sim spawns the giver, a quest is armed via the real engine action so
    # is_open flips and the "!" shows. KINGDOM_WK133_ARM_QUEST=0 captures the off state.
    "ursina_wk133_quest_giver": {
        "patch_path": "tools/wk133_quest_giver_capture_patch.py",
        "default_ticks": 600,
        "default_out_subdir": "wk133_quest_giver",
        "stem": "quest_giver",
        "env": {
            "KINGDOM_URSINA_REVEAL_ON_START": "1",
            "KINGDOM_URSINA_EDITORCAMERA": "0",
            "KINGDOM_URSINA_DISABLE_NEUTRAL_SPAWN": "1",
        },
    },
    # WK146: Ursina proof for the Herald's Post Story Chains launcher path.
    # The patch selects a constructed Herald's Post, starts a real Blackbanner chain,
    # and keeps the existing QuestCreatePanel modal open in the 3D HUD overlay.
    "ursina_wk146_quest_chain_launcher": {
        "patch_path": "tools/wk146_quest_chain_launcher_capture_patch.py",
        "default_ticks": 480,
        "default_out_subdir": "wk146_ursina_quest_chain_launcher",
        "stem": "wk146_ursina_quest_chain_launcher",
        "env": {
            "KINGDOM_URSINA_REVEAL_ON_START": "1",
            "KINGDOM_URSINA_EDITORCAMERA": "0",
            "KINGDOM_URSINA_DISABLE_NEUTRAL_SPAWN": "1",
            "KINGDOM_WK146_URSINA_CAM_SPAN": "14",
        },
    },
    # WK170d (Agent 09; additive — flagged for Agent 12): owner-playtest visual
    # fixes. One patch, three scenes (KINGDOM_WK170D_SCENE): units held in
    # hurt/death poses (black-square repro), the lake's diagonal shoreline, and
    # a Ranger Guild campfire beside a 15%-HP burning guild. Framing knobs:
    # KINGDOM_WK170D_CAM_SPAN / KINGDOM_WK170D_CAM_ELEV / KINGDOM_WK170D_COAST_DIR.
    "wk170d_combat_alpha": {
        "patch_path": "tools/wk170d_visual_capture_patch.py",
        "default_ticks": 480,
        "default_out_subdir": "wk170d_visual",
        "stem": "combat_alpha",
        "env": {
            "KINGDOM_URSINA_REVEAL_ON_START": "1",
            "KINGDOM_URSINA_EDITORCAMERA": "0",
            "KINGDOM_URSINA_DISABLE_NEUTRAL_SPAWN": "1",
            "KINGDOM_URSINA_FPS_OVERLAY": "0",
            "KINGDOM_WK170D_SCENE": "combat",
        },
    },
    "wk170d_coast": {
        "patch_path": "tools/wk170d_visual_capture_patch.py",
        "default_ticks": 480,
        "default_out_subdir": "wk170d_visual",
        "stem": "coast",
        "env": {
            "KINGDOM_URSINA_REVEAL_ON_START": "1",
            "KINGDOM_URSINA_EDITORCAMERA": "0",
            "KINGDOM_URSINA_DISABLE_NEUTRAL_SPAWN": "1",
            "KINGDOM_URSINA_FPS_OVERLAY": "0",
            "KINGDOM_WK170D_SCENE": "coast",
        },
    },
    "wk170d_fire": {
        "patch_path": "tools/wk170d_visual_capture_patch.py",
        "default_ticks": 720,  # 12 s: the first frames build terrain; let fire run
        "default_out_subdir": "wk170d_visual",
        "stem": "fire",
        "env": {
            "KINGDOM_URSINA_REVEAL_ON_START": "1",
            "KINGDOM_URSINA_EDITORCAMERA": "0",
            "KINGDOM_URSINA_DISABLE_NEUTRAL_SPAWN": "1",
            "KINGDOM_URSINA_FPS_OVERLAY": "0",
            "KINGDOM_WK170D_SCENE": "fire",
        },
    },
    # WK171 fire anchor: every burnable building type at 15% HP (+ a full-HP
    # Ranger Guild campfire control). Frame one with KINGDOM_WK171_FIRE_FOCUS=
    # farm|house_a|house_b|house_c|marketplace|warrior_guild|ranger_guild|inn|
    # blacksmith|trading_post|food_stand|guardhouse|herald_post|wizard_guild|
    # rogue_guild|temple|palace|wide|row2|row3 (default wide).
    "wk171_fire_anchor": {
        "patch_path": "tools/wk170d_visual_capture_patch.py",
        "default_ticks": 720,
        "default_out_subdir": "wk171_fire_anchor",
        "stem": "fire_anchor",
        "env": {
            "KINGDOM_URSINA_REVEAL_ON_START": "1",
            "KINGDOM_URSINA_EDITORCAMERA": "0",
            "KINGDOM_URSINA_DISABLE_NEUTRAL_SPAWN": "1",
            "KINGDOM_URSINA_FPS_OVERLAY": "0",
            "KINGDOM_WK170D_SCENE": "fire_anchor",
        },
    },
}


def get_ursina_capture_scenario(scenario_name: str) -> dict[str, object]:
    """Return Ursina one-shot capture config for ``tools/run_ursina_capture_once.py --scenario``."""
    key = str(scenario_name).strip()
    cfg = URSINA_CAPTURE_SCENARIOS.get(key)
    if cfg is None:
        known = ", ".join(sorted(URSINA_CAPTURE_SCENARIOS))
        raise ValueError(f"Unknown Ursina capture scenario: {key!r} (known: {known})")
    return dict(cfg)


def scenario_wk61_hold_g_tax_overlay(engine, *, seed: int) -> list[Shot]:
    """WK61 R10: WK60 starting buildings + hold-G tax overlay (seed tax, force G held)."""
    _clear_dynamic_entities(engine)
    _reveal_all(engine.world)

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    for btype, gx, gy in STARTING_BUILDINGS:
        existing = next(
            (b for b in engine.buildings if _building_type_key(b) == str(btype).strip().lower()),
            None,
        )
        if existing is None:
            placed = _place_building(engine, str(btype), int(gx), int(gy))
            placed.is_constructed = True

    seeded = _seed_tax_gold_for_capture(engine)
    cx = float(getattr(castle, "center_x", getattr(castle, "x", 0.0)))
    cy = float(getattr(castle, "center_y", getattr(castle, "y", 0.0)))

    def _apply_hold_g(eng: Any) -> None:
        from game.graphics.ursina_renderer import set_tax_gold_overlay_held

        _seed_tax_gold_for_capture(eng)
        set_tax_gold_overlay_held(True)
        eng.screenshot_hide_ui = False
        eng.selected_hero = None
        eng.selected_peasant = None
        eng.selected_building = None
        if hasattr(eng, "debug_panel"):
            eng.debug_panel.visible = False

    return [
        Shot(
            filename="wk61_hold_g_tax_overlay.png",
            label="WK61 R10: hold-G tax overlay on starting buildings",
            center_x=cx,
            center_y=cy,
            zoom=1.2,
            ticks=0,
            apply=_apply_hold_g,
            meta={
                "scenario": "wk61_hold_g_tax_overlay",
                "seed": int(seed),
                "seeded_tax_types": sorted(set(seeded)),
                "starting_buildings": list(STARTING_BUILDINGS),
            },
        ),
    ]


def scenario_wk61_guardhouse_hp_panel(engine, *, seed: int) -> list[Shot]:
    """WK61 R5: selected Guardhouse left panel shows HP above Demolish."""
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))
    guardhouse = _place_building(engine, "guardhouse", cgx - 7, cgy + 3)
    guardhouse.is_constructed = True

    cx = float(getattr(guardhouse, "center_x", getattr(guardhouse, "x", 0.0)))
    cy = float(getattr(guardhouse, "center_y", getattr(guardhouse, "y", 0.0)))

    def _apply_select_guardhouse(eng: Any) -> None:
        eng.screenshot_hide_ui = False
        eng.selected_hero = None
        eng.selected_peasant = None
        eng.selected_building = guardhouse
        if hasattr(eng, "building_panel"):
            eng.building_panel.select_building(guardhouse, eng.heroes)
        if hasattr(eng, "debug_panel"):
            eng.debug_panel.visible = False

    return [
        Shot(
            filename="wk61_guardhouse_hp_panel.png",
            label="WK61 R5: Guardhouse selected with HP in left panel",
            center_x=cx,
            center_y=cy,
            zoom=1.6,
            ticks=0,
            apply=_apply_select_guardhouse,
            meta={"scenario": "wk61_guardhouse_hp_panel", "seed": int(seed), "ticket": "WK61-R5-BUG-001"},
        ),
    ]


def scenario_wk61_hero_menu_chat(engine, *, seed: int) -> list[Shot]:
    """WK61 R9: Hero menu chat split layout — readable chat without pin."""
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))
    hx, hy = _tile_center_px(cgx + 3, cgy + 1)
    hero = _place_hero(engine, "warrior", hx, hy)
    hero.name = "Sir Aldric"

    cx = float(getattr(castle, "center_x", getattr(castle, "x", 0.0)))
    cy = float(getattr(castle, "center_y", getattr(castle, "y", 0.0)))

    def _apply_hero_menu_chat(eng: Any) -> None:
        eng.screenshot_hide_ui = False
        eng.selected_building = None
        eng.selected_peasant = None
        eng.selected_hero = hero
        if hasattr(eng, "debug_panel"):
            eng.debug_panel.visible = False
        hud = getattr(eng, "hud", None)
        if hud is not None:
            hud._pin_slot.unpin()
            cp = hud._chat_panel
            cp.start_conversation(hero)
            cp.conversation_history.clear()
            cp.conversation_history.extend(
                [
                    {"role": "player", "text": "Scout the eastern woods for threats."},
                    {
                        "role": "hero",
                        "text": "I'll range ahead and report anything that moves in the treeline.",
                    },
                    {"role": "player", "text": "Stay within sight of the castle walls."},
                    {"role": "hero", "text": "Understood, my liege."},
                ]
            )

    return [
        Shot(
            filename="wk61_hero_menu_chat_1024.png",
            label="WK61 R9: Hero menu chat readable split (1024x576)",
            center_x=cx,
            center_y=cy,
            zoom=1.4,
            ticks=0,
            width=1024,
            height=576,
            apply=_apply_hero_menu_chat,
            meta={"scenario": "wk61_hero_menu_chat", "seed": int(seed), "ticket": "WK61-R9-BUG-001"},
        ),
        Shot(
            filename="wk61_hero_menu_chat_1920.png",
            label="WK61 R9: Hero menu chat readable split (1920x1080)",
            center_x=cx,
            center_y=cy,
            zoom=1.4,
            ticks=0,
            width=1920,
            height=1080,
            apply=_apply_hero_menu_chat,
            meta={"scenario": "wk61_hero_menu_chat", "seed": int(seed), "ticket": "WK61-R9-BUG-001"},
        ),
    ]


def scenario_ursina_melee_combat(engine, *, seed: int) -> list[Shot]:
    """WK67 Round A-2 (Wave 5): hero strikes an adjacent enemy (strike + hurt one-shot).

    Mirrors ``tools/wk67_combat_capture_patch.py`` (the registered Ursina capture
    scenario) for the pygame render path: a warrior hero on a tile adjacent to a goblin
    near the castle, with the hero in FIGHTING state targeting the enemy and the
    strike/hurt one-shot anim triggers stamped so the captured frame shows a melee pose.
    """
    from game.entities.hero import HeroState

    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))

    hero_x, hero_y = _tile_center_px(cgx + 2, cgy + 3)
    enemy_x, enemy_y = _tile_center_px(cgx + 3, cgy + 3)  # one tile east → melee range

    hero = _place_hero(engine, "warrior", hero_x, hero_y)
    hero.name = "Sir Aldric"
    enemy = _place_enemy(engine, "goblin", enemy_x, enemy_y)

    if hasattr(hero, "state"):
        hero.state = HeroState.FIGHTING
    hero.target = enemy
    enemy.target = hero

    def _force_strike(eng: Any) -> None:
        eng.screenshot_hide_ui = True
        eng.selected_hero = None
        eng.selected_peasant = None
        eng.selected_building = None
        if hasattr(eng, "debug_panel"):
            eng.debug_panel.visible = False
        # Stamp the one-shot triggers so the renderer plays strike + hurt this frame.
        hero._render_anim_trigger = "attack"
        hero._anim_trigger_seq = int(getattr(hero, "_anim_trigger_seq", 0) or 0) + 1
        enemy._render_anim_trigger = "hurt"
        enemy._anim_trigger_seq = int(getattr(enemy, "_anim_trigger_seq", 0) or 0) + 1

    mid_x = (hero_x + enemy_x) / 2.0
    mid_y = (hero_y + enemy_y) / 2.0

    return [
        Shot(
            filename="ursina_melee_combat.png",
            label="WK67 W5: hero melee strike + enemy hurt (adjacent)",
            center_x=mid_x,
            center_y=mid_y,
            zoom=3.0,
            ticks=0,
            apply=_force_strike,
            meta={
                "scenario": "ursina_melee_combat",
                "seed": int(seed),
                "hero": "warrior",
                "enemy": "goblin",
            },
        ),
    ]


def scenario_wk133_quest_ui(engine, *, seed: int) -> list[Shot]:
    """WK133 (WK126-T9): Herald's Post quest UI — selected-post card with the
    'Create Quest' button, the quest-create modal mid-flow, and the modal's
    active-quest board with an open quest listed."""
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))

    # Constructed Herald's Post + a discovered lair to target (world is revealed).
    from game.entities.lair import GoblinCamp

    post = _place_building(engine, "herald_post", cgx + 5, cgy + 1)
    engine.buildings.append(GoblinCamp(cgx + 14, cgy + 6))
    hx, hy = _tile_center_px(cgx + 3, cgy + 2)
    _place_hero(engine, "warrior", hx, hy)

    def _base(eng: Any) -> None:
        eng.screenshot_hide_ui = False
        eng.selected_hero = None
        eng.selected_peasant = None
        if hasattr(eng, "debug_panel"):
            eng.debug_panel.visible = False
        eng.economy.player_gold = 500
        eng.selected_building = post
        eng.building_panel.select_building(post, eng.heroes)
        qcp = eng.building_panel.quest_create_panel
        if qcp.visible:
            qcp.close()

    def _apply_post_selected(eng: Any) -> None:
        _base(eng)

    def _apply_create_panel(eng: Any) -> None:
        _base(eng)
        qcp = eng.building_panel.quest_create_panel
        qcp.open(post, eng.get_game_state())
        # Mid-flow state: raid type chosen, first discovered lair targeted, Med reward.
        qcp.selected_type = "raid_lair"
        qcp.target_index = 0
        qcp.reward_key = "med"

    def _apply_active_quest(eng: Any) -> None:
        _base(eng)
        qs = eng.sim.quest_system
        if not qs.get_active_quests():
            eng.sim.create_quest(
                getattr(post, "entity_id", None), "slay_enemy_type", "goblin", 140, count=5
            )
        qcp = eng.building_panel.quest_create_panel
        qcp.open(post, eng.get_game_state())

    px = float(getattr(post, "center_x", getattr(post, "x", 0.0)))
    py = float(getattr(post, "center_y", getattr(post, "y", 0.0)))
    return [
        Shot(
            filename="wk133_herald_post_selected.png",
            label="WK133: Herald's Post selected (Create Quest button)",
            center_x=px,
            center_y=py,
            zoom=1.4,
            ticks=0,
            apply=_apply_post_selected,
            meta={"scenario": "wk133_quest_ui", "seed": int(seed), "shot": "post_selected"},
        ),
        Shot(
            filename="wk133_quest_create_panel.png",
            label="WK133: Quest-create modal (raid_lair mid-flow)",
            center_x=px,
            center_y=py,
            zoom=1.4,
            ticks=0,
            apply=_apply_create_panel,
            meta={"scenario": "wk133_quest_ui", "seed": int(seed), "shot": "create_panel"},
        ),
        Shot(
            filename="wk133_quest_board_active.png",
            label="WK133: Active-quest board with an open quest",
            center_x=px,
            center_y=py,
            zoom=1.4,
            ticks=0,
            apply=_apply_active_quest,
            meta={"scenario": "wk133_quest_ui", "seed": int(seed), "shot": "active_quest_board"},
        ),
    ]


def scenario_wk135_inventory_ui(engine, *, seed: int) -> list[Shot]:
    """WK135: hero inventory UI — the exact Sovereign repro (ONE hero in an empty
    world with exactly 5 items: equipped steel_sword/chain_mail/hawk_signet + 2
    backpack items) for the BEFORE shots (hero panel Gear text + watch card),
    plus AFTER shots of the InventoryPanel window at 1024x576 and 1920x1080 and
    the hero panel with its Inventory button."""
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))
    hx, hy = _tile_center_px(cgx + 3, cgy + 1)
    hero = _place_hero(engine, "warrior", hx, hy)
    hero.name = "Sir Aldric"

    # Exactly 5 items: 3 equipped + 2 carried in the backpack (registry ItemDefs).
    from game.content.items import get_item

    for item_id in ("steel_sword", "chain_mail", "hawk_signet"):
        hero.equip(get_item(item_id))
    hero.add_to_backpack(get_item("dagger"))
    hero.add_to_backpack(get_item("long_bow"))
    hero.potions = 1  # consumables-row state (potion counter, not a backpack item)

    def _apply_select_hero(eng: Any) -> None:
        eng.screenshot_hide_ui = False
        eng.selected_building = None
        eng.selected_peasant = None
        eng.selected_enemy = None
        eng.selected_hero = hero
        # Keep the documented world empty: ticks may have spawned enemies/peasants.
        _clear_dynamic_entities(eng)
        eng.show_perf = False
        if hasattr(eng, "debug_panel"):
            eng.debug_panel.visible = False
        if hasattr(eng, "building_panel"):
            eng.building_panel.deselect()
        hud = getattr(eng, "hud", None)
        if hud is not None:
            hud._pin_slot.unpin()
            inv = getattr(hud, "inventory_panel", None)
            if inv is not None and getattr(inv, "visible", False):
                inv.close()

    def _apply_pinned_watch(eng: Any) -> None:
        from game.sim.timebase import now_ms as sim_now_ms

        _apply_select_hero(eng)
        hud = getattr(eng, "hud", None)
        if hud is not None:
            hud._pin_slot.pin(str(getattr(hero, "hero_id", "") or ""), int(sim_now_ms()))
            hud._pin_slot.pinned_name = str(getattr(hero, "name", "Hero"))
            hud._pin_slot._just_pinned = False
            hud._watch_card_expanded = True
            hud._left_split_fracs = {"main": 0.45, "watch": 0.55}

    def _apply_inventory_open(eng: Any) -> None:
        _apply_select_hero(eng)
        inv = getattr(getattr(eng, "hud", None), "inventory_panel", None)
        if inv is not None:
            inv.open(hero)

    cx = float(getattr(castle, "center_x", getattr(castle, "x", 0.0)))
    cy = float(getattr(castle, "center_y", getattr(castle, "y", 0.0)))
    meta = {"scenario": "wk135_inventory_ui", "seed": int(seed)}
    return [
        Shot(
            filename="wk135_before_hero_panel_1920.png",
            label="WK135 before: hero panel Gear text block (5 items)",
            center_x=cx, center_y=cy, zoom=1.4, ticks=0,
            apply=_apply_select_hero,
            meta={**meta, "shot": "before_hero_panel"},
        ),
        Shot(
            filename="wk135_before_watch_card_1920.png",
            label="WK135 before: pinned watch card gear line (5 items)",
            center_x=cx, center_y=cy, zoom=1.4, ticks=0,
            apply=_apply_pinned_watch,
            meta={**meta, "shot": "before_watch_card"},
        ),
        Shot(
            filename="wk135_inventory_window_1920.png",
            label="WK135 after: inventory window open (1920x1080)",
            center_x=cx, center_y=cy, zoom=1.4, ticks=0,
            width=1920, height=1080,
            apply=_apply_inventory_open,
            meta={**meta, "shot": "inventory_window_1920"},
        ),
        Shot(
            filename="wk135_hero_panel_inventory_button_1920.png",
            label="WK135 after: hero panel with Inventory button",
            center_x=cx, center_y=cy, zoom=1.4, ticks=0,
            apply=_apply_select_hero,
            meta={**meta, "shot": "hero_panel_inventory_button"},
        ),
        Shot(
            filename="wk135_watch_card_bag_button_1920.png",
            label="WK135 after: pinned watch card with Bag button",
            center_x=cx, center_y=cy, zoom=1.4, ticks=0,
            apply=_apply_pinned_watch,
            meta={**meta, "shot": "watch_card_bag_button"},
        ),
        # NOTE: the 1024x576 shot stays LAST — tools/capture_screenshots.py only
        # reconfigures the surface when a shot's size differs from the CLI size,
        # so a non-CLI-size shot would leak its surface into later default shots.
        Shot(
            filename="wk135_inventory_window_1024.png",
            label="WK135 after: inventory window open (1024x576)",
            center_x=cx, center_y=cy, zoom=1.4, ticks=0,
            width=1024, height=576,
            apply=_apply_inventory_open,
            meta={**meta, "shot": "inventory_window_1024"},
        ),
    ]


def scenario_boss_encounter_showcase(engine, *, seed: int) -> list[Shot]:
    """WK139: Goblin Warchief rally-state capture with boss UI, crown, elite badge, and telegraph."""
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    try:
        engine.heroes = []
    except Exception:
        pass
    try:
        engine.sim.quest_givers = []
        engine.sim.pois = []
    except Exception:
        pass
    try:
        engine.sim.spawner.set_enabled(False)
    except Exception:
        pass

    castle_gx = MAP_WIDTH // 2 - 1
    castle_gy = MAP_HEIGHT // 2 - 1
    boss_gx, boss_gy = castle_gx + 6, castle_gy + 2
    elite_gx, elite_gy = castle_gx + 9, castle_gy + 3
    boss_x, boss_y = _tile_center_px(boss_gx, boss_gy)
    elite_x, elite_y = _tile_center_px(elite_gx, elite_gy)
    center_x = (boss_x + elite_x) / 2.0
    center_y = (boss_y + elite_y) / 2.0

    def _apply_showcase(eng: Any) -> None:
        # Build a fresh, capture-only scene so the screenshot shows the live boss
        # read model without any stray world state from the 900-tick warmup.
        _clear_dynamic_entities(eng)
        _clear_non_castle_buildings(eng)
        _reveal_all(eng.world)

        try:
            eng.heroes = []
            eng.sim.quest_givers = []
            eng.sim.pois = []
        except Exception:
            pass
        eng.screenshot_hide_ui = False
        eng.show_perf = False
        eng.selected_hero = None
        eng.selected_peasant = None
        eng.selected_building = None
        eng.selected_enemy = None
        if hasattr(eng, "debug_panel"):
            eng.debug_panel.visible = False
        hud = getattr(eng, "hud", None)
        if hud is not None:
            hud.show_help = False
            hud._session_start_ms = -100000
            hud._poi_toasts = []
            hud._wave_toast_text = None
            hud._wave_toast_countdown_end_ms = 0

        vfx = getattr(eng, "vfx_system", None)
        if vfx is not None:
            vfx._particles = []
            vfx._projectiles = []
            vfx._debris = []
            vfx._boss_telegraphs = {}

        castle = next((b for b in eng.buildings if getattr(b, "building_type", "") == "castle"), None)
        if castle is None:
            castle = _place_building(eng, "castle", castle_gx, castle_gy)
        else:
            if hasattr(castle, "is_constructed"):
                castle.is_constructed = True

        boss = GoblinWarchief(boss_x, boss_y)
        elite = Goblin(elite_x, elite_y)
        eng.enemies = [boss, elite]

        set_sim_now_ms(15_000)
        eng._sim_now_ms = 15_000
        eng.sim.boss_encounter_system = BossEncounterSystem()
        boss_system = eng.sim.boss_encounter_system

        boss_system.register_boss(boss, event_bus=eng.sim.event_bus, now_ms=15_000)
        boss_system.register_elite(
            elite,
            affix_ids=("banner_bearer", "ironhide"),
            event_bus=eng.sim.event_bus,
            now_ms=15_000,
        )

        boss.hp = max(1, int(round(float(getattr(boss, "max_hp", 1) or 1) * 0.42)))
        ctx = SystemContext(
            heroes=eng.heroes,
            enemies=eng.enemies,
            buildings=eng.buildings,
            world=eng.world,
            economy=eng.sim.economy,
            event_bus=eng.sim.event_bus,
            castle=castle,
        )
        boss_system.update(ctx, 0.0)
        eng.event_bus.flush()

        if hud is not None:
            hud._poi_toasts = []
            hud._wave_toast_text = None
            hud._wave_toast_countdown_end_ms = 0

    return [
        Shot(
            filename="boss_encounter_showcase.png",
            label="WK139: Goblin Warchief rally telegraph with elite marker",
            center_x=center_x,
            center_y=center_y,
            zoom=2.0,
            ticks=0,
            apply=_apply_showcase,
            meta={
                "scenario": "boss_encounter_showcase",
                "seed": int(seed),
                "boss": "goblin_warchief",
                "elite_affixes": ("banner_bearer", "ironhide"),
                "state": "rally_telegraph",
            },
        ),
    ]


ASHWING_FIRE_BREATH = BossAbilityDef(
    ability_id="fire_breath",
    display_name="Fire Breath",
    trigger="cooldown",
    cooldown_ms=9_000,
    telegraph_ms=1_400,
    payload={
        "shape": "cone",
        "range": 9.0,
        "damage": 24,
        "status": "scorched",
        "warning_event": "dragon_fire_telegraph",
        "impact_event": "dragon_fire_impact",
    },
)

ASHWING_SLEEPING_HOARD = BossPhaseDef(
    phase_id="sleeping_hoard",
    starts_below_hp_pct=1.0,
    title="Sleeping Hoard",
    abilities=("fire_breath",),
)

ASHWING_AIR_AND_FIRE = BossPhaseDef(
    phase_id="air_and_fire",
    starts_below_hp_pct=0.55,
    title="Air And Fire",
    abilities=("fire_breath",),
    on_enter_event="boss_phase_changed",
)

ASHWING_BOSS_DEF = BossDef(
    boss_type="dragon",
    display_name_template="Ashwing the Red",
    base_enemy_type="dragon",
    difficulty_tier=5,
    phases=(ASHWING_SLEEPING_HOARD, ASHWING_AIR_AND_FIRE),
    abilities=(ASHWING_FIRE_BREATH,),
    loot_table_id="ashwing_hoard_loot",
    weakness_tags=("fire-ward", "shrine-ember"),
    memory_tags=("defeated_by", "killed_hero"),
)


def _build_ashwing_chain_snapshot(
    *,
    hero_id: str,
    cave_position: tuple[float, float],
) -> tuple[QuestChainSnapshot, SimpleNamespace]:
    scout = QuestChainPhaseSnapshot(
        phase_id="scout_dragon_cave",
        title="Scout the Dragon Cave",
        objective_type="scout_location",
        status="completed",
        assigned_hero_id=hero_id,
        target_id="poi_dragon_cave",
        target_name="Dragon Cave",
        target_position=cave_position,
        history=(
            QuestChainHistorySummary(
                event="phase_started",
                phase_id="scout_dragon_cave",
                phase_title="Scout the Dragon Cave",
                status="completed",
                hero_id=hero_id,
                target_id="poi_dragon_cave",
                target_name="Dragon Cave",
                target_position=cave_position,
                at_ms=9_000,
            ),
            QuestChainHistorySummary(
                event="phase_completed",
                phase_id="scout_dragon_cave",
                phase_title="Scout the Dragon Cave",
                status="completed",
                hero_id=hero_id,
                target_id="poi_dragon_cave",
                target_name="Dragon Cave",
                target_position=cave_position,
                at_ms=10_000,
            ),
        ),
    )
    prepare = QuestChainPhaseSnapshot(
        phase_id="prepare_hunt",
        title="Prepare for Ashwing",
        objective_type="prepare_hunt",
        status="active",
        assigned_hero_id=hero_id,
        target_id="poi_dragon_cave",
        target_name="Dragon Cave",
        target_position=cave_position,
        history=(
            QuestChainHistorySummary(
                event="phase_started",
                phase_id="prepare_hunt",
                phase_title="Prepare for Ashwing",
                status="active",
                hero_id=hero_id,
                target_id="poi_dragon_cave",
                target_name="Dragon Cave",
                target_position=cave_position,
                at_ms=11_000,
            ),
        ),
    )
    slay = QuestChainPhaseSnapshot(
        phase_id="slay_ashwing",
        title="Slay Ashwing the Red",
        objective_type="slay_named_boss",
        status="upcoming",
        assigned_hero_id=hero_id,
        target_id="ashwing_the_red",
        target_name="Ashwing the Red",
        target_position=cave_position,
    )
    claim = QuestChainPhaseSnapshot(
        phase_id="claim_hoard",
        title="Claim Ashwing's Hoard",
        objective_type="claim_hoard",
        status="upcoming",
        assigned_hero_id=hero_id,
        target_id="ashwing_hoard",
        target_name="Ashwing's Hoard",
        target_position=cave_position,
    )
    snapshot = QuestChainSnapshot(
        chain_id=143,
        chain_type="ashwings_hoard",
        name="Ashwing's Hoard",
        status="active",
        assigned_hero_id=hero_id,
        current_phase_id="prepare_hunt",
        current_phase_title="Prepare for Ashwing",
        current_objective_type="prepare_hunt",
        target_id="poi_dragon_cave",
        target_name="Dragon Cave",
        target_position=cave_position,
        phases=(scout, prepare, slay, claim),
        history=(
            QuestChainHistorySummary(
                event="chain_offered",
                status="offered",
                hero_id=hero_id,
                target_id="poi_dragon_cave",
                target_name="Dragon Cave",
                target_position=cave_position,
                at_ms=8_500,
            ),
            QuestChainHistorySummary(
                event="chain_accepted",
                status="active",
                hero_id=hero_id,
                target_id="poi_dragon_cave",
                target_name="Dragon Cave",
                target_position=cave_position,
                at_ms=9_500,
            ),
        ),
    )
    live_chain = SimpleNamespace(
        chain_id=143,
        chain_type="ashwings_hoard",
        reward_gold=520,
        facts={
            "boss_target_revealed": True,
            "boss_target_name": "Ashwing the Red",
            "known_weakness": "shrine ember ward",
            "target_location_name": "Dragon Cave",
            "preparation_note": "Ward the shrine before the fire breath.",
        },
    )
    return snapshot, live_chain


def scenario_dragon_hunt_showcase(engine, *, seed: int) -> list[Shot]:
    """WK143: Dragon Hunt showcase with Ashwing, Dragon Cave, fire telegraph, and ledger proof."""
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    try:
        engine.heroes = []
        engine.enemies = []
        engine.guards = []
        engine.peasants = []
    except Exception:
        pass
    try:
        engine.sim.quest_system = SimpleNamespace(get_active_quests=lambda: ())
    except Exception:
        pass
    try:
        engine.sim.quest_chain_system = None
    except Exception:
        pass

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        gx = MAP_WIDTH // 2 - 1
        gy = MAP_HEIGHT // 2 - 1
        castle = _place_building(engine, "castle", gx, gy)

    castle_gx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    castle_gy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))

    post = _place_building(engine, "herald_post", castle_gx + 5, castle_gy + 1)
    cave_def = POI_DEFINITIONS["poi_dragon_cave"]
    cave = PointOfInterest(castle_gx + 13, castle_gy - 2, cave_def)
    cave.is_discovered = True
    cave.grants_vision = True
    engine.buildings.append(cave)

    hero_x, hero_y = _tile_center_px(castle_gx + 3, castle_gy + 1)
    hero = _place_hero(engine, "warrior", hero_x, hero_y)
    hero.name = "Astra"

    dragon_x = float(cave.center_x)
    dragon_y = float(cave.center_y)
    dragon = Dragon(dragon_x, dragon_y)
    dragon.name = "Ashwing the Red"
    dragon.target = hero
    dragon.hp = max(1, int(round(float(dragon.max_hp) * 0.48)))
    engine.enemies = [dragon]

    engine.sim.pois = [cave]
    try:
        engine.hud._session_start_ms = -100_000
        engine.hud._poi_toasts = []
        engine.hud._poi_toast_ids = {id(cave)}
        engine.hud._wave_toast_text = None
        engine.hud._wave_toast_countdown_end_ms = 0
        engine.hud._wave_toast_start_ms = 0
        engine.hud._pin_slot.unpin()
        engine.hud._watch_card_expanded = False
        engine.hud._chat_visible = False
    except Exception:
        pass
    try:
        engine.show_perf = False
        engine.screenshot_hide_ui = False
        engine.selected_hero = None
        engine.selected_building = None
        engine.selected_enemy = None
        engine.selected_peasant = None
        if hasattr(engine, "debug_panel"):
            engine.debug_panel.visible = False
        if hasattr(engine, "building_panel"):
            engine.building_panel.deselect()
        if hasattr(engine, "pause_menu") and hasattr(engine.pause_menu, "visible"):
            engine.pause_menu.visible = False
    except Exception:
        pass

    boss_system = BossEncounterSystem(definitions={"dragon": ASHWING_BOSS_DEF})
    engine.sim.boss_encounter_system = boss_system
    now_ms = 15_000
    set_sim_now_ms(now_ms)
    boss_system.register_boss(dragon, boss_def=ASHWING_BOSS_DEF, event_bus=engine.event_bus, now_ms=now_ms)
    dragon.latest_telegraph = "fire_breath"
    dragon.latest_boss_telegraph = "fire_breath"
    dragon.current_boss_phase_title = "Air And Fire"
    dragon.boss_phase_title = "Air And Fire"
    dragon.current_boss_ability_id = "fire_breath"
    dragon.current_boss_ability_name = "Fire Breath"
    dragon.current_boss_ability_trigger = "cooldown"
    dragon.current_boss_ability_cooldown_ms = 9_000
    dragon.current_boss_ability_telegraph_ms = 1_400
    dragon.current_boss_ability_payload = dict(ASHWING_FIRE_BREATH.payload)
    try:
        engine.vfx_system.on_event(
            {
                "type": "boss_ability_telegraphed",
                "boss_id": str(getattr(dragon, "entity_id", "") or ""),
                "boss_type": "dragon",
                "name": "Ashwing the Red",
                "ability_id": "fire_breath",
                "ability_name": "Fire Breath",
                "current_phase_title": "Air And Fire",
                "telegraph_ms": 1_400,
                "resolve_at_ms": now_ms + 1_400,
                "detail": "dragon_fire_telegraph",
                "time_ms": now_ms,
            }
        )
    except Exception:
        pass

    chain_snapshot, live_chain = _build_ashwing_chain_snapshot(
        hero_id=str(getattr(hero, "hero_id", "") or ""),
        cave_position=(float(cave.center_x), float(cave.center_y)),
    )
    quest_chain_system = SimpleNamespace(
        get_active_chain_snapshots=lambda: (chain_snapshot,),
        get_active_chain_views=lambda: (chain_snapshot,),
        get_active_chains=lambda: (chain_snapshot,),
        get_chain=lambda chain_id, include_archived=True: live_chain if int(chain_id) == int(live_chain.chain_id) else None,
        get_definition=lambda chain_type: SimpleNamespace(reward_profile=SimpleNamespace(gold=520)),
    )
    engine.sim.quest_chain_system = quest_chain_system

    def _show_world(eng: Any) -> None:
        eng.screenshot_hide_ui = False
        eng.selected_hero = None
        eng.selected_building = None
        eng.selected_enemy = None
        eng.selected_peasant = None
        if hasattr(eng, "building_panel"):
            eng.building_panel.deselect()
            eng.building_panel.visible = False

    def _show_ledger_modal(eng: Any) -> None:
        eng.screenshot_hide_ui = False
        eng.selected_hero = None
        eng.selected_enemy = None
        eng.selected_peasant = None
        if hasattr(eng, "building_panel"):
            eng.building_panel.select_building(post, getattr(eng, "heroes", []))
            eng.building_panel.quest_create_panel.open(post, eng.get_game_state())

    cave_cx = float(cave.center_x)
    cave_cy = float(cave.center_y)
    return [
        Shot(
            filename="dragon_hunt_showcase_world.png",
            label="WK143: Ashwing by the Dragon Cave with fire telegraph",
            center_x=cave_cx,
            center_y=cave_cy,
            zoom=2.1,
            ticks=0,
            apply=_show_world,
            meta={
                "scenario": "dragon_hunt_showcase",
                "seed": int(seed),
                "shot": "world",
                "boss": "Ashwing the Red",
                "phase": "Air And Fire",
            },
        ),
        Shot(
            filename="dragon_hunt_showcase_ledger.png",
            label="WK143: Dragon Hunt ledger and quest-create modal",
            center_x=cave_cx,
            center_y=cave_cy,
            zoom=1.8,
            ticks=0,
            apply=_show_ledger_modal,
            meta={
                "scenario": "dragon_hunt_showcase",
                "seed": int(seed),
                "shot": "ledger",
                "boss": "Ashwing the Red",
                "chain": "Ashwing's Hoard",
            },
        ),
    ]


def _wk146_reset_live_scene(engine) -> None:
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    engine.heroes = []
    engine.enemies = []
    try:
        engine.sim.quest_givers = []
        engine.sim.pois = []
    except Exception:
        pass
    try:
        engine.sim.lair_system.lairs = []
    except Exception:
        pass
    try:
        # Keep the live chain stable during screenshot warmup ticks; the scenario
        # still launches through the real SimEngine action below.
        engine.ai_controller = None
    except Exception:
        pass
    try:
        engine.sim.spawner.set_enabled(False)
    except Exception:
        pass
    try:
        wave_system = engine.sim.wave_event_system
        wave_system._pending_spawns = []
        wave_system._active_wave_enemies = []
        wave_system._initial_wave_done = True
        wave_system._initial_warning_emitted = True
        wave_system.update = lambda *_args, **_kwargs: None
    except Exception:
        pass
    qcs = getattr(engine.sim, "quest_chain_system", None)
    if qcs is not None:
        for attr in ("chains", "archived_chains", "_archived_chains"):
            value = getattr(qcs, attr, None)
            if isinstance(value, list):
                value.clear()
            elif isinstance(value, dict):
                value.clear()
        try:
            qcs.update = lambda *_args, **_kwargs: None
        except Exception:
            pass
    try:
        engine.sim.combat_system.update = lambda *_args, **_kwargs: None
    except Exception:
        pass

    try:
        engine.show_perf = False
        engine.screenshot_hide_ui = False
        engine.selected_hero = None
        engine.selected_building = None
        engine.selected_enemy = None
        engine.selected_peasant = None
        if hasattr(engine, "debug_panel"):
            engine.debug_panel.visible = False
        if hasattr(engine, "pause_menu") and hasattr(engine.pause_menu, "visible"):
            engine.pause_menu.visible = False
        hud = getattr(engine, "hud", None)
        if hud is not None:
            hud._session_start_ms = -100_000
            hud._poi_toasts = []
            hud._wave_toast_text = None
            hud._wave_toast_countdown_end_ms = 0
    except Exception:
        pass


def _wk146_freeze_enemies(engine) -> None:
    for enemy in list(getattr(engine, "enemies", []) or []):
        try:
            enemy.speed = 0.0
            enemy.target = None
            enemy.path = []
            enemy._approach_target = None
            enemy._approach_pos = None
        except Exception:
            pass


def _wk146_stage_approach_heroes(
    heroes: list[Hero],
    *,
    target_x: float,
    target_y: float,
    offsets: tuple[tuple[float, float], ...],
) -> None:
    for hero, (dx_tiles, dy_tiles) in zip(heroes, offsets):
        hero.x = float(target_x) + float(dx_tiles) * TILE_SIZE
        hero.y = float(target_y) + float(dy_tiles) * TILE_SIZE
        try:
            hero.set_target_position(float(target_x), float(target_y))
        except Exception:
            hero.target_position = (float(target_x), float(target_y))


def _wk146_move_enemy(enemy: Enemy, x: float, y: float) -> None:
    enemy.x = float(x)
    enemy.y = float(y)
    try:
        enemy.hp = max(1, int(getattr(enemy, "max_hp", getattr(enemy, "hp", 1)) or 1))
        enemy.speed = 0.0
        enemy.target = None
        enemy.path = []
    except Exception:
        pass


def _wk146_keep_hero_live(engine, hero: Hero) -> None:
    if hero not in getattr(engine, "heroes", []):
        engine.heroes.append(hero)
    try:
        hero.hp = max(1, int(getattr(hero, "max_hp", getattr(hero, "hp", 1)) or 1))
    except Exception:
        pass


def _wk146_keep_enemy_live(engine, enemy: Enemy) -> None:
    if enemy not in getattr(engine, "enemies", []):
        engine.enemies.append(enemy)
    try:
        enemy.hp = max(1, int(getattr(enemy, "max_hp", getattr(enemy, "hp", 1)) or 1))
    except Exception:
        pass


def _wk146_grid(gx: int, gy: int, *, footprint: int = 1) -> tuple[int, int]:
    max_x = max(2, MAP_WIDTH - int(footprint) - 2)
    max_y = max(2, MAP_HEIGHT - int(footprint) - 2)
    return max(2, min(max_x, int(gx))), max(2, min(max_y, int(gy)))


def _wk146_build_town(engine) -> tuple[Building, Building, QuestGiver, list[Hero]]:
    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        castle = _place_building(engine, "castle", MAP_WIDTH // 2 - 1, MAP_HEIGHT // 2 - 1)
    if hasattr(castle, "is_constructed"):
        castle.is_constructed = True

    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))
    town_buildings = (
        ("inn", -5, -2),
        ("marketplace", -2, -5),
        ("blacksmith", 3, -4),
        ("warrior_guild", 5, 3),
        ("ranger_guild", -7, 4),
        ("rogue_guild", 8, -1),
        ("wizard_guild", -8, -4),
        ("temple", 2, 6),
        ("house", -3, 5),
        ("house", 7, 6),
    )
    for building_type, dx, dy in town_buildings:
        gx, gy = _wk146_grid(cgx + dx, cgy + dy)
        _place_building(engine, building_type, gx, gy)

    post_gx, post_gy = _wk146_grid(cgx + 5, cgy + 1)
    post = _place_building(engine, "herald_post", post_gx, post_gy)
    giver = _ensure_quest_giver(engine, post)

    hero_specs = (
        ("warrior", -12, -8, "Astra"),
        ("ranger", -6, 2, "Borin"),
        ("rogue", 3, -7, "Cerys"),
        ("wizard", 8, 5, "Dain"),
        ("cleric", -9, 6, "Elowen"),
        ("warrior", 10, -5, "Fenn"),
        ("ranger", -2, 9, "Garrick"),
        ("rogue", 12, 2, "Hale"),
        ("wizard", 0, -10, "Iris"),
        ("warrior", 5, 9, "Jory"),
    )
    heroes: list[Hero] = []
    for hero_class, dx, dy, name in hero_specs:
        hx, hy = _tile_center_px(*_wk146_grid(cgx + dx, cgy + dy))
        hero = _place_hero(engine, hero_class, hx, hy)
        hero.name = name
        heroes.append(hero)
    return castle, post, giver, heroes


def _wk146_open_post_modal(engine, post: Building) -> None:
    engine.screenshot_hide_ui = False
    engine.selected_hero = None
    engine.selected_enemy = None
    engine.selected_peasant = None
    engine.selected_building = post
    if hasattr(engine, "building_panel"):
        engine.building_panel.select_building(post, getattr(engine, "heroes", []))
        engine.building_panel.quest_create_panel.open(post, engine.get_game_state())


def _wk146_chain_snapshot(engine, chain_type: str):
    qcs = getattr(engine.sim, "quest_chain_system", None)
    if qcs is None:
        return None
    for snapshot in qcs.get_active_chain_snapshots():
        if str(getattr(snapshot, "chain_type", "") or "") == str(chain_type):
            return snapshot
    return None


def _wk146_chain_meta(
    engine,
    *,
    seed: int,
    scenario: str,
    shot: str,
    chain_type: str,
    target_poi: PointOfInterest,
) -> dict[str, Any]:
    snapshot = _wk146_chain_snapshot(engine, chain_type)
    poi_def = getattr(target_poi, "poi_def", None)
    return {
        "scenario": scenario,
        "seed": int(seed),
        "shot": shot,
        "chain_type": str(chain_type),
        "current_phase": str(getattr(snapshot, "current_phase_id", "") or ""),
        "current_phase_title": str(getattr(snapshot, "current_phase_title", "") or ""),
        "hero_count": int(len(getattr(engine, "heroes", []) or [])),
        "target_poi_id": str(getattr(target_poi, "entity_id", "") or ""),
        "target_poi_name": str(getattr(poi_def, "display_name", "") or getattr(target_poi, "building_type", "")),
        "target_poi_type": str(getattr(poi_def, "poi_type", "") or getattr(target_poi, "building_type", "")),
    }


def scenario_quest_chain_launcher_ui(engine, *, seed: int) -> list[Shot]:
    """WK146: constructed Herald's Post with the live quest-create modal and board open."""
    _wk146_reset_live_scene(engine)
    _castle, post, _giver, heroes = _wk146_build_town(engine)

    px = float(getattr(post, "center_x", getattr(post, "x", 0.0)))
    py = float(getattr(post, "center_y", getattr(post, "y", 0.0)))

    def _apply_launcher(eng: Any) -> None:
        _wk146_open_post_modal(eng, post)

    return [
        Shot(
            filename="quest_chain_launcher_ui.png",
            label="WK146: Herald's Post quest-chain launcher modal",
            center_x=px,
            center_y=py,
            zoom=1.25,
            ticks=0,
            apply=_apply_launcher,
            meta={
                "scenario": "quest_chain_launcher_ui",
                "seed": int(seed),
                "shot": "launcher_modal",
                "hero_count": int(len(heroes)),
                "herald_post_id": str(getattr(post, "entity_id", "") or ""),
                "quest_board": "visible",
            },
        ),
    ]


def scenario_quest_chain_live_blackbanner(engine, *, seed: int) -> list[Shot]:
    """WK146: live Blackbanner's Toll chain launched through SimEngine."""
    _wk146_reset_live_scene(engine)
    castle, post, giver, heroes = _wk146_build_town(engine)
    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))
    fortress_gx, fortress_gy = _wk146_grid(cgx + 25, cgy + 10, footprint=5)
    fortress = _place_poi(engine, "poi_bandit_fortress", fortress_gx, fortress_gy)
    fx = float(getattr(fortress, "center_x", getattr(fortress, "x", 0.0)))
    fy = float(getattr(fortress, "center_y", getattr(fortress, "y", 0.0)))
    staged_bandits: list[Enemy] = []
    for dx, dy in ((2.7, 1.2), (3.8, -0.2), (-3.2, 1.8)):
        staged_bandits.append(_place_enemy(engine, "bandit", fx + dx * TILE_SIZE, fy + dy * TILE_SIZE))

    chain = engine.sim.create_quest_chain(
        giver.giver_id,
        "blackbanners_toll",
        hero_id=str(getattr(heroes[0], "hero_id", "") or ""),
    )
    if chain is None:
        raise RuntimeError("WK146 Blackbanner scenario failed to launch live quest chain")
    _wk146_stage_approach_heroes(
        heroes[:3],
        target_x=fx,
        target_y=fy,
        offsets=((-7.0, -2.4), (-6.2, 0.4), (-7.6, 2.7)),
    )
    elite_id = str(getattr(chain, "facts", {}).get("elite_target_entity_id", "") or "")
    elite_enemy = None
    for enemy in list(getattr(engine, "enemies", []) or []):
        enemy_id = str(getattr(enemy, "entity_id", "") or "")
        story_name = str(getattr(enemy, "elite_story_name", "") or getattr(enemy, "name", "") or "")
        if enemy_id == elite_id or story_name == "Blackbanner Toll-Taker":
            elite_enemy = enemy
            _wk146_move_enemy(enemy, fx - 3.2 * TILE_SIZE, fy - 2.0 * TILE_SIZE)
            chain.facts["elite_target_position"] = (float(enemy.x), float(enemy.y))
            chain.facts["elite_target_name"] = "Blackbanner Toll-Taker"
            break
    _wk146_freeze_enemies(engine)

    def _refresh_blackbanner_tableau(eng: Any) -> None:
        _wk146_stage_approach_heroes(
            heroes[:3],
            target_x=fx,
            target_y=fy,
            offsets=((-7.0, -2.4), (-6.2, 0.4), (-7.6, 2.7)),
        )
        for hero in heroes[:3]:
            _wk146_keep_hero_live(eng, hero)
        enemy_positions = (
            (fx - 3.2 * TILE_SIZE, fy - 2.0 * TILE_SIZE),
            (fx - 2.5 * TILE_SIZE, fy + 0.3 * TILE_SIZE),
            (fx - 3.0 * TILE_SIZE, fy + 2.3 * TILE_SIZE),
            (fx + 2.9 * TILE_SIZE, fy - 1.0 * TILE_SIZE),
        )
        visible_enemies = [e for e in ([elite_enemy] if elite_enemy is not None else []) + staged_bandits]
        for enemy, (ex, ey) in zip(visible_enemies, enemy_positions):
            _wk146_keep_enemy_live(eng, enemy)
            _wk146_move_enemy(enemy, ex, ey)
        if elite_enemy is not None:
            chain.facts["elite_target_position"] = (float(elite_enemy.x), float(elite_enemy.y))
        _wk146_freeze_enemies(eng)

    world_meta = _wk146_chain_meta(
        engine,
        seed=seed,
        scenario="quest_chain_live_blackbanner",
        shot="world",
        chain_type="blackbanners_toll",
        target_poi=fortress,
    )
    ledger_meta = dict(world_meta, shot="ledger")

    def _show_world(eng: Any) -> None:
        _refresh_blackbanner_tableau(eng)
        eng.screenshot_hide_ui = False
        eng.selected_hero = None
        eng.selected_building = None
        eng.selected_enemy = None
        eng.selected_peasant = None
        if hasattr(eng, "building_panel"):
            eng.building_panel.deselect()
            eng.building_panel.visible = False

    def _show_ledger(eng: Any) -> None:
        _wk146_open_post_modal(eng, post)

    return [
        Shot(
            filename="quest_chain_live_blackbanner_world.png",
            label="WK146: Blackbanner's Toll world proof",
            center_x=fx - TILE_SIZE * 1.3,
            center_y=fy,
            zoom=2.05,
            ticks=0,
            apply=_show_world,
            meta=world_meta,
        ),
        Shot(
            filename="quest_chain_live_blackbanner_ledger.png",
            label="WK146: Blackbanner's Toll ledger proof",
            center_x=fx,
            center_y=fy,
            zoom=1.25,
            ticks=0,
            apply=_show_ledger,
            meta=ledger_meta,
        ),
    ]


def scenario_quest_chain_live_ashwing(engine, *, seed: int) -> list[Shot]:
    """WK146: live Ashwing's Hoard chain launched through SimEngine."""
    _wk146_reset_live_scene(engine)
    castle, post, giver, heroes = _wk146_build_town(engine)
    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))
    cave_gx, cave_gy = _wk146_grid(cgx + 24, cgy - 12, footprint=3)
    cave = _place_poi(engine, "poi_dragon_cave", cave_gx, cave_gy)
    shrine_gx, shrine_gy = _wk146_grid(cgx + 7, cgy - 7)
    _place_poi(engine, "poi_shrine", shrine_gx, shrine_gy)

    chain = engine.sim.start_quest_chain_from_post(
        giver.giver_id,
        "ashwings_hoard",
        hero_id=str(getattr(heroes[0], "hero_id", "") or ""),
    )
    if chain is None:
        raise RuntimeError("WK146 Ashwing scenario failed to launch live quest chain")

    reveal = getattr(engine.sim.quest_chain_system, "_reveal_ashwing", None)
    if callable(reveal):
        reveal(
            chain,
            engine.sim._build_system_context(),
            event_bus=engine.event_bus,
            now_ms=0,
        )

    cx = float(getattr(cave, "center_x", getattr(cave, "x", 0.0)))
    cy = float(getattr(cave, "center_y", getattr(cave, "y", 0.0)))
    dragon_x = cx + TILE_SIZE * 5.0
    dragon_y = cy + TILE_SIZE * 2.8
    _wk146_stage_approach_heroes(
        heroes[:3],
        target_x=dragon_x,
        target_y=dragon_y,
        offsets=((-6.4, -2.1), (-5.4, 0.2), (-6.2, 2.4)),
    )
    dragon_enemy = None
    for enemy in list(getattr(engine, "enemies", []) or []):
        if str(getattr(enemy, "enemy_type", "") or "") != "dragon":
            continue
        dragon_enemy = enemy
        _wk146_move_enemy(enemy, dragon_x, dragon_y)
        try:
            enemy.target = None
            enemy.speed = 0.0
        except Exception:
            pass
        facts = getattr(chain, "facts", None)
        if isinstance(facts, dict):
            facts["boss_target_position"] = (float(enemy.x), float(enemy.y))
        break
    _wk146_freeze_enemies(engine)

    def _refresh_ashwing_tableau(eng: Any) -> None:
        _reveal_all(eng.world)
        eng.heroes = list(heroes)
        for hero in heroes:
            _wk146_keep_hero_live(eng, hero)
        _wk146_stage_approach_heroes(
            heroes[:3],
            target_x=dragon_x,
            target_y=dragon_y,
            offsets=((-6.4, -2.1), (-5.4, 0.2), (-6.2, 2.4)),
        )
        if dragon_enemy is not None:
            eng.enemies = [dragon_enemy]
            _wk146_keep_enemy_live(eng, dragon_enemy)
            _wk146_move_enemy(dragon_enemy, dragon_x, dragon_y)
            try:
                dragon_enemy.name = "Ashwing the Red"
                dragon_enemy.boss_name = "Ashwing the Red"
                dragon_enemy.boss_display_name = "Ashwing the Red"
                dragon_enemy.size = max(52, int(getattr(dragon_enemy, "size", 36) or 36))
                dragon_enemy.color = (240, 70, 24)
            except Exception:
                pass
            facts = getattr(chain, "facts", None)
            if isinstance(facts, dict):
                facts["boss_target_position"] = (float(dragon_enemy.x), float(dragon_enemy.y))
                facts["boss_target_name"] = "Ashwing the Red"
                facts["boss_target_revealed"] = True
        _wk146_freeze_enemies(eng)
    world_meta = _wk146_chain_meta(
        engine,
        seed=seed,
        scenario="quest_chain_live_ashwing",
        shot="world",
        chain_type="ashwings_hoard",
        target_poi=cave,
    )
    ledger_meta = dict(world_meta, shot="ledger")

    def _show_world(eng: Any) -> None:
        _refresh_ashwing_tableau(eng)
        eng.screenshot_hide_ui = False
        eng.selected_hero = None
        eng.selected_building = None
        eng.selected_enemy = dragon_enemy
        eng.selected_peasant = None
        if hasattr(eng, "building_panel"):
            eng.building_panel.deselect()
            eng.building_panel.visible = False

    def _show_ledger(eng: Any) -> None:
        _wk146_open_post_modal(eng, post)

    return [
        Shot(
            filename="quest_chain_live_ashwing_world.png",
            label="WK146: Ashwing's Hoard world proof",
            center_x=cx + TILE_SIZE * 2.1,
            center_y=cy + TILE_SIZE * 1.1,
            zoom=2.0,
            ticks=0,
            apply=_show_world,
            meta=world_meta,
        ),
        Shot(
            filename="quest_chain_live_ashwing_ledger.png",
            label="WK146: Ashwing's Hoard ledger proof",
            center_x=cx,
            center_y=cy,
            zoom=1.25,
            ticks=0,
            apply=_show_ledger,
            meta=ledger_meta,
        ),
    ]


def scenario_hero_agency_showcase(engine, *, seed: int) -> list[Shot]:
    """WK144: hero-agency showcase with ten heroes spread across town, POIs, and frontier targets."""
    _clear_dynamic_entities(engine)
    _reveal_all(engine.world)

    try:
        engine.heroes = []
        engine.enemies = []
        engine.guards = []
        engine.peasants = []
    except Exception:
        pass
    try:
        engine.sim.pois = []
        engine.sim.quest_givers = []
    except Exception:
        pass

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        castle = _place_building(engine, "castle", MAP_WIDTH // 2 - 1, MAP_HEIGHT // 2 - 1)

    castle_gx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    castle_gy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))
    castle_cx = float(getattr(castle, "center_x", getattr(castle, "x", 0.0)))
    castle_cy = float(getattr(castle, "center_y", getattr(castle, "y", 0.0)))

    def _ensure_building(building_type: str, gx: int, gy: int) -> Building:
        existing = next((b for b in engine.buildings if getattr(b, "building_type", "") == building_type), None)
        if existing is not None:
            return existing
        return _place_building(engine, building_type, gx, gy)

    inn = _ensure_building("inn", castle_gx + 4, castle_gy - 1)
    marketplace = _ensure_building("marketplace", castle_gx + 1, castle_gy + 4)
    blacksmith = _ensure_building("blacksmith", castle_gx - 5, castle_gy - 2)
    herald_post = _ensure_building("herald_post", castle_gx + 5, castle_gy + 3)
    house = _ensure_building("house", castle_gx - 4, castle_gy + 4)
    warrior_guild = _ensure_building("warrior_guild", castle_gx + 6, castle_gy - 1)
    ranger_guild = _ensure_building("ranger_guild", castle_gx - 6, castle_gy - 1)
    rogue_guild = _ensure_building("rogue_guild", castle_gx - 3, castle_gy + 7)
    wizard_guild = _ensure_building("wizard_guild", castle_gx + 3, castle_gy - 7)
    temple = _ensure_building("temple", castle_gx + 0, castle_gy + 7)

    lair = _place_building(engine, "goblin_camp", castle_gx + 18, castle_gy + 7)
    if hasattr(lair, "is_lair"):
        lair.is_lair = True
    if hasattr(lair, "max_hp") and hasattr(lair, "hp"):
        lair.hp = getattr(lair, "max_hp", getattr(lair, "hp", 100))

    shrine_def = POI_DEFINITIONS["poi_shrine"]
    outpost_def = POI_DEFINITIONS["poi_ruined_outpost"]
    shrine = PointOfInterest(castle_gx + 12, castle_gy - 8, shrine_def)
    shrine.is_discovered = True
    shrine.grants_vision = True
    outpost = PointOfInterest(castle_gx - 13, castle_gy + 9, outpost_def)
    outpost.is_discovered = True
    outpost.grants_vision = True
    engine.buildings.extend([shrine, outpost])
    engine.sim.pois = [shrine, outpost]

    enemy_goblin = _place_enemy(engine, "goblin", * _tile_center_px(castle_gx + 20, castle_gy + 8))
    enemy_wolf = _place_enemy(engine, "wolf", * _tile_center_px(castle_gx + 17, castle_gy + 6))

    hero_specs = [
        ("ag-01", "Aldous", "warrior", "brave and aggressive", castle_gx + 2, castle_gy + 1, {"hp": 35}),
        ("ag-02", "Brina", "ranger", "balanced and reliable", castle_gx + 4, castle_gy - 1, {"gold": 12}),
        ("ag-03", "Cora", "rogue", "greedy but cowardly", castle_gx + 1, castle_gy + 4, {"gold": 80}),
        ("ag-04", "Doran", "cleric", "cautious and strategic", castle_gx + 0, castle_gy + 7, {"hp": 40}),
        ("ag-05", "Elara", "wizard", "balanced and reliable", castle_gx + 3, castle_gy - 7, {"gold": 60}),
        ("ag-06", "Fenn", "warrior", "balanced and reliable", castle_gx - 5, castle_gy - 2, {"gold": 30}),
        ("ag-07", "Gwen", "ranger", "brave and aggressive", castle_gx - 6, castle_gy - 1, {}),
        ("ag-08", "Hale", "rogue", "balanced and reliable", castle_gx - 4, castle_gy + 4, {"gold": 15}),
        ("ag-09", "Iris", "cleric", "greedy but cowardly", castle_gx - 13, castle_gy + 9, {"hp": 80}),
        ("ag-10", "Jory", "wizard", "cautious and strategic", castle_gx + 18, castle_gy + 7, {}),
    ]

    heroes: list[Hero] = []
    for hero_id, name, hero_class, personality, gx, gy, attrs in hero_specs:
        x, y = _tile_center_px(int(gx), int(gy))
        hero = _place_hero(engine, hero_class, x, y)
        hero.hero_id = hero_id
        hero.name = name
        hero.personality = personality
        hero.hp = int(attrs.get("hp", hero.hp))
        hero.max_hp = int(attrs.get("max_hp", hero.max_hp))
        hero.gold = int(attrs.get("gold", hero.gold))
        hero.home_building = attrs.get("home_building", None)
        hero.damage_since_left_home = int(attrs.get("damage_since_left_home", getattr(hero, "damage_since_left_home", 0)))
        heroes.append(hero)

    engine.heroes = heroes

    # Seed a frontier-looking wedge for the ambient chooser before the
    # screenshot pass reveals the entire map for visual clarity.
    world = engine.world
    visibility = getattr(world, "visibility", None)
    if isinstance(visibility, list) and visibility and isinstance(visibility[0], list):
        from game.world import Visibility

        fog_x0 = max(0, castle_gx + 10)
        fog_x1 = min(len(visibility[0]), castle_gx + 22)
        fog_y0 = max(0, castle_gy + 2)
        fog_y1 = min(len(visibility), castle_gy + 15)
        for gy in range(fog_y0, fog_y1):
            row = visibility[gy]
            for gx in range(fog_x0, fog_x1):
                row[gx] = Visibility.UNSEEN

    daily_life.reset_ambient_memory()
    set_sim_now_ms(20_000)
    ai = SimpleNamespace(_debug_log=lambda *args, **kwargs: None)
    view = SimpleNamespace(
        world=world,
        buildings=list(engine.buildings),
        heroes=heroes,
        pois=list(engine.sim.pois),
        enemies=list(engine.enemies),
        bounties=[],
        castle=castle,
        boss_encounters=[],
    )

    snapshots: list[dict[str, Any]] = []
    for hero in heroes:
        daily_life.try_daily_life(ai, hero, view)
        snapshot = daily_life.get_ambient_snapshot(hero)
        snapshots.append(snapshot)

    motive_counts = Counter(str(s.get("active_motive", "") or "") for s in snapshots if str(s.get("active_motive", "") or ""))
    cluster_keys = sorted({str(s.get("last_cluster_key", "") or "") for s in snapshots if str(s.get("last_cluster_key", "") or "")})
    assignments = [
        {
            "hero_id": str(hero.hero_id),
            "name": str(hero.name),
            "motive": str(snapshot.get("active_motive", "") or ""),
            "target_key": str(snapshot.get("active_target_key", "") or ""),
            "cluster_key": str(snapshot.get("last_cluster_key", "") or ""),
        }
        for hero, snapshot in zip(heroes, snapshots, strict=True)
    ]

    farthest_assignment = max(
        (
            (
                float(snapshot["active_target_xy"][0]),
                float(snapshot["active_target_xy"][1]),
                str(snapshot.get("active_target_key", "") or ""),
            )
            for snapshot in snapshots
            if isinstance(snapshot.get("active_target_xy"), (tuple, list)) and len(snapshot["active_target_xy"]) == 2
        ),
        key=lambda row: ((row[0] - castle_cx) ** 2 + (row[1] - castle_cy) ** 2),
        default=(castle_cx, castle_cy, "castle"),
    )
    farthest_x, farthest_y, farthest_key = farthest_assignment

    def _clear_capture_ui(eng: Any) -> None:
        eng.screenshot_hide_ui = True
        eng.show_perf = False
        eng.selected_hero = None
        eng.selected_building = None
        eng.selected_enemy = None
        eng.selected_peasant = None
        if hasattr(eng, "debug_panel"):
            eng.debug_panel.visible = False

    overview_meta = {
        "scenario": "hero_agency_showcase",
        "seed": int(seed),
        "hero_count": len(heroes),
        "motive_counts": dict(sorted(motive_counts.items())),
        "cluster_keys": cluster_keys,
        "assignments": assignments,
        "focus": "overview",
    }
    detail_meta = {
        "scenario": "hero_agency_showcase",
        "seed": int(seed),
        "hero_count": len(heroes),
        "motive_counts": dict(sorted(motive_counts.items())),
        "cluster_keys": cluster_keys,
        "focus": "detail",
        "detail_target_key": farthest_key,
    }

    # Keep the world fully visible for the capture and provide a tidy, readable
    # town-plus-frontier layout.
    _reveal_all(engine.world)

    engine.screenshot_hide_ui = True
    engine.show_perf = False
    engine.selected_hero = None
    engine.selected_building = None
    engine.selected_enemy = None
    engine.selected_peasant = None
    if hasattr(engine, "debug_panel"):
        engine.debug_panel.visible = False

    return [
        Shot(
            filename="hero_agency_showcase_world.png",
            label="WK144: hero agency spread across town and frontier",
            center_x=castle_cx,
            center_y=castle_cy,
            zoom=1.0,
            ticks=1800,
            meta=overview_meta,
            apply=_clear_capture_ui,
        ),
        Shot(
            filename="hero_agency_showcase_detail.png",
            label="WK144: outer destination cluster",
            center_x=float(farthest_x),
            center_y=float(farthest_y),
            zoom=1.6,
            ticks=0,
            meta=detail_meta,
            apply=_clear_capture_ui,
        ),
    ]


def scenario_ranger_guild_rest_stability(engine, *, seed: int) -> list[Shot]:
    """WK148 temporal proof frames for the ranger/guild rest oscillation.

    The matching observer trace is the primary pass/fail proof. These tightly
    spaced frames make the same pre-fix outside -> hidden-inside -> outside
    cycle visually inspectable. The PM command supplies 480 ticks globally;
    negative per-shot offsets intentionally reduce this scenario to zero ticks
    for the initial frame and one deterministic 60 Hz tick between later frames.
    """
    del seed  # Setup is deterministic and contains no random choices.

    castle = next(
        (b for b in engine.buildings if str(getattr(getattr(b, "building_type", None), "value", getattr(b, "building_type", ""))) == "castle"),
        None,
    )
    if castle is None:
        raise RuntimeError("ranger_guild_rest_stability requires the starting castle")

    _clear_non_castle_buildings(engine)
    _clear_dynamic_entities(engine)
    engine.heroes = []
    engine.peasants = []
    engine.guards = []

    guild_gx = int(castle.grid_x) + 6
    guild_gy = int(castle.grid_y) + 1
    ranger_guild = _place_building(engine, "ranger_guild", guild_gx, guild_gy)
    ranger_guild.hp = max(1, int(ranger_guild.max_hp) - 40)
    ranger_guild.last_damage_time_ms = None

    # Flatten the local patch so route-to-building always chooses the same
    # adjacent tile, independent of procedural terrain at the requested seed.
    width, height = getattr(ranger_guild, "size", (2, 2))
    for gy in range(guild_gy - 3, guild_gy + int(height) + 4):
        for gx in range(guild_gx - 3, guild_gx + int(width) + 4):
            engine.world.set_tile(gx, gy, TileType.GRASS)

    ranger = _place_hero(
        engine,
        "ranger",
        float(ranger_guild.center_x) + float(TILE_SIZE),
        float(ranger_guild.center_y),
    )
    ranger.name = "WK148 Trace Ranger"
    ranger.debug_id = "wk148-ranger"
    ranger.home_building = ranger_guild
    ranger.hp = max(1, int(ranger.max_hp) - 12)
    ranger.hp_when_left_home = int(ranger.max_hp)
    ranger.damage_since_left_home = 12
    ranger.gold = 120
    ranger.state = ranger.state.IDLE
    ranger.target = None
    ranger.target_position = None

    _reveal_all(engine.world)
    engine.screenshot_hide_ui = True
    engine.show_perf = False
    engine.selected_hero = None
    engine.selected_building = None
    engine.selected_enemy = None
    engine.selected_peasant = None
    if hasattr(engine, "debug_panel"):
        engine.debug_panel.visible = False

    def _apply_frame(eng: Any, meta: dict[str, Any]) -> None:
        # Engine visibility updates run between temporal frames; restore the
        # fully revealed proof view so fog changes cannot masquerade as flicker.
        _reveal_all(eng.world)
        eng.screenshot_hide_ui = True
        eng.show_perf = False
        eng.selected_hero = None
        eng.selected_building = None
        eng.selected_enemy = None
        eng.selected_peasant = None
        if hasattr(eng, "debug_panel"):
            eng.debug_panel.visible = False
        state = getattr(getattr(ranger, "state", None), "name", getattr(ranger, "state", "?"))
        meta.update(
            {
                "state": str(state),
                "inside": bool(getattr(ranger, "is_inside_building", False)),
                "x": float(ranger.x),
                "y": float(ranger.y),
                "hp": int(ranger.hp),
                "guild_is_damaged": bool(ranger_guild.is_damaged),
                "guild_is_under_attack": bool(ranger_guild.is_under_attack),
            }
        )

    shots: list[Shot] = []
    for frame in range(1, 10):
        meta: dict[str, Any] = {
            "scenario": "ranger_guild_rest_stability",
            "frame": int(frame),
            "sample_interval_ticks": 0 if frame == 1 else 1,
        }
        per_shot_ticks = -480 if frame == 1 else -479
        shots.append(
            Shot(
                filename=f"ranger_guild_rest_stability__{frame:02d}.png",
                label=f"WK148 ranger rest temporal frame {frame:02d}",
                center_x=float(ranger_guild.center_x),
                center_y=float(ranger_guild.center_y),
                zoom=2.0,
                ticks=per_shot_ticks,
                meta=meta,
                apply=lambda eng, frame_meta=meta: _apply_frame(eng, frame_meta),
            )
        )
    return shots


def scenario_wk166_quest_journal(engine, *, seed: int) -> list[Shot]:
    """WK166 (Agent 08): Quest Journal (J) + dedicated quest-notification lane.

    Stages every journal/notification state: Active tab (live chain with hero,
    per-phase elapsed, stalled chain with reason + escrow), Offered tab,
    Chronicle tab (completed / failed-with-reason / abandoned), empty journal,
    the confirm-click Abandon state, the quest banner lane below a live wave
    toast with the tracker's hero/reward lines, the pinned finished tracker
    card, and the creation-only Create Quest modal with the Journal link.
    Chain state uses read-model stand-ins (same pattern as dragon_hunt_showcase)
    so the shots are deterministic; simple quests go through the real
    ``sim.create_quest`` action.
    """
    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        castle = _place_building(engine, "castle", MAP_WIDTH // 2 - 1, MAP_HEIGHT // 2 - 1)
    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))

    post = _place_building(engine, "herald_post", cgx + 5, cgy + 1)
    hx, hy = _tile_center_px(cgx + 3, cgy + 2)
    hero = _place_hero(engine, "warrior", hx, hy)
    hero.name = "Aldous"
    hero_id = str(getattr(hero, "hero_id", "") or "")
    try:
        engine.ai_controller = None
        engine.sim.spawner.set_enabled(False)
    except Exception:
        pass

    NOW_MS = 200_000

    def _chain_rows() -> tuple:
        active = QuestChainSnapshot(
            chain_id=9001,
            chain_type="relic_of_the_old_shrine",
            name="Relic of the Old Shrine",
            status="active",
            assigned_hero_id=hero_id,
            current_phase_id="collect",
            current_phase_title="Recover the Relic",
            current_objective_type="collect_item",
            target_id="ruins",
            target_name="Ancient Ruins",
            target_position=(float(post.center_x) + 480.0, float(post.center_y) - 320.0),
            phases=(
                QuestChainPhaseSnapshot(
                    phase_id="scout", title="Scout the Ancient Ruins",
                    objective_type="scout_location", status="completed",
                    assigned_hero_id=hero_id, target_name="Ancient Ruins",
                    history=(
                        QuestChainHistorySummary(event="phase_started", phase_id="scout", at_ms=20_000),
                        QuestChainHistorySummary(event="phase_completed", phase_id="scout", at_ms=95_000),
                    ),
                ),
                QuestChainPhaseSnapshot(
                    phase_id="collect", title="Recover the Relic",
                    objective_type="collect_item", status="active",
                    assigned_hero_id=hero_id, target_name="Ancient Ruins",
                    history=(
                        QuestChainHistorySummary(event="phase_started", phase_id="collect", at_ms=95_000),
                    ),
                ),
                QuestChainPhaseSnapshot(
                    phase_id="deliver", title="Deliver the Relic",
                    objective_type="deliver_item", status="upcoming",
                    assigned_hero_id=hero_id, target_name="The Castle",
                ),
            ),
        )
        # wk165 stand-in fields (stall_reason / escrow_state / started_ms) via
        # namespace snapshots — the journal reads them by name.
        stalled = SimpleNamespace(
            chain_id=9002, chain_type="ashwings_hoard", name="Ashwing's Hoard",
            status="active", stall_reason="target_unreachable", escrow_state="escrowed",
            assigned_hero_id=hero_id, current_phase_id="prepare",
            current_phase_title="Prepare the Hunt", current_objective_type="prepare_hunt",
            target_name="Dragon Cave",
            target_position=(float(post.center_x) - 560.0, float(post.center_y) + 420.0),
            phases=(
                SimpleNamespace(phase_id="scout_cave", title="Scout the Dragon Cave",
                                status="completed", started_ms=10_000, completed_ms=60_000,
                                target_name="Dragon Cave", history=()),
                SimpleNamespace(phase_id="prepare", title="Prepare the Hunt", status="active",
                                started_ms=60_000, target_name="Dragon Cave", history=()),
                SimpleNamespace(phase_id="slay", title="Slay Ashwing the Red", status="upcoming",
                                target_name="Ashwing the Red", history=()),
            ),
        )
        offered = SimpleNamespace(
            chain_id=9003, chain_type="blackbanner_rescue", name="Break the Blackbanner Cells",
            status="offered", assigned_hero_id=None, current_phase_id="reach",
            current_phase_title="Reach the Bandit Fortress", current_objective_type="rescue_hero",
            target_name="Bandit Fortress",
            target_position=(float(post.center_x) + 220.0, float(post.center_y) + 640.0),
            phases=(
                SimpleNamespace(phase_id="reach", title="Reach the Bandit Fortress",
                                status="offered", target_name="Bandit Fortress", history=()),
                SimpleNamespace(phase_id="free", title="Free the Captive",
                                status="upcoming", target_name="Astra", history=()),
            ),
        )
        return active, stalled, offered

    def _install_chain_mock(eng: Any, *, chains: tuple = (), chronicle: bool = False) -> None:
        completed = [SimpleNamespace(
            chain_id=9101, name="Relic of the Old Shrine", status="completed",
            reward_gold=180, assigned_hero_id=hero_id, completed_at_ms=120_000,
            history=[{"event": "chain_completed", "status": "completed", "at_ms": 120_000}],
            facts={"escrow_state": "paid"},
        )] if chronicle else []
        failed = [
            SimpleNamespace(
                chain_id=9102, name="Blackbanner's Toll", status="failed",
                reward_gold=520, assigned_hero_id=hero_id, failed_at_ms=150_000,
                history=[{"event": "chain_failed", "status": "failed", "at_ms": 150_000,
                          "reason": "hero_captured"}],
                facts={"escrow_state": "refunded"},
            ),
            SimpleNamespace(
                chain_id=9103, name="Ashwing's Hoard", status="failed",
                reward_gold=520, assigned_hero_id=None, failed_at_ms=90_000,
                history=[{"event": "chain_failed", "status": "failed", "at_ms": 90_000,
                          "reason": "abandoned"}],
                facts={},
            ),
        ] if chronicle else []
        eng.sim.quest_chain_system = SimpleNamespace(
            update=lambda *a, **k: None,
            chains=list(chains),
            get_active_chain_snapshots=lambda: tuple(chains),
            get_active_chain_views=lambda: tuple(chains),
            get_active_chains=lambda: tuple(chains),
            get_chain=lambda chain_id, include_archived=True: None,
            get_definition=lambda chain_type: SimpleNamespace(
                reward_profile=SimpleNamespace(gold=520 if chain_type != "relic_of_the_old_shrine" else 180),
                difficulty_tier=5 if chain_type != "relic_of_the_old_shrine" else 2,
            ),
            completed_chains=completed,
            failed_chains=failed,
        )

    def _base(eng: Any, *, chains: tuple = (), chronicle: bool = False, quests: bool = False) -> None:
        eng.screenshot_hide_ui = False
        eng.selected_hero = None
        eng.selected_peasant = None
        eng.selected_building = None
        eng.selected_enemy = None
        if hasattr(eng, "debug_panel"):
            eng.debug_panel.visible = False
        eng.show_perf = False
        if hasattr(eng, "building_panel"):
            eng.building_panel.deselect()
        set_sim_now_ms(NOW_MS)
        eng.economy.player_gold = 500
        _install_chain_mock(eng, chains=chains, chronicle=chronicle)
        qs = eng.sim.quest_system
        try:
            qs.quests.clear()
        except Exception:
            pass
        if quests:
            open_quest = eng.sim.create_quest(
                getattr(post, "entity_id", None), "slay_enemy_type", "goblin", 60, count=5
            )
            accepted = eng.sim.create_quest(
                getattr(post, "entity_id", None), "find_poi", post, 90
            )
            if accepted is not None:
                accepted.accept(hero)
            _ = open_quest
        journal = eng.hud.quest_journal
        journal.close()
        eng.hud._quest_tracker._finished = []
        eng.hud._wave_toast_text = None
        if getattr(eng.hud, "_lifecycle_queue", None):
            eng.hud._lifecycle_queue.clear()
        eng.hud._lifecycle_current = None

    def _show_journal(eng: Any, section: str, *, chains=(), chronicle=False, quests=False,
                      pending_abandon: str = "") -> None:
        _base(eng, chains=chains, chronicle=chronicle, quests=quests)
        journal = eng.hud.quest_journal
        journal.open(section=section)
        if pending_abandon:
            journal._pending_abandon_key = pending_abandon
            journal.feedback = "Click Confirm to abandon - the escrow follows the refund rules."

    def _show_lane(eng: Any) -> None:
        from game.ui import hud_notifications as _hn

        _base(eng, chains=_chain_rows(), quests=False)
        eng.hud.on_wave_incoming({"name": "Goblin Warband", "seconds": 30,
                                  "deadline_ms": NOW_MS + 30_000})
        # Skip the 400 ms fade-in so the same-frame capture shows full alpha.
        eng.hud._wave_toast_start_ms -= 600
        _hn.on_event(eng.hud, {
            "type": "quest_chain_stalled", "chain_id": 9002, "name": "Ashwing's Hoard",
            "hero": "Aldous", "hero_id": hero_id, "reason": "target_unreachable",
        })
        notice = _hn.current_banner(eng.hud)
        if notice is not None:
            notice["started_ms"] -= 600

    def _show_finished_pin(eng: Any) -> None:
        _base(eng, chains=_chain_rows()[:1], quests=False)
        eng.hud._quest_tracker.push_finished(
            "Relic of the Old Shrine", "completed", reward_gold=180, hero_name="Aldous")
        eng.hud._quest_tracker.push_finished(
            "Blackbanner's Toll", "failed", hero_name="Cora", reason="hero fell")

    def _show_create_modal(eng: Any) -> None:
        _base(eng, chains=_chain_rows(), quests=True)
        eng.selected_building = post
        eng.building_panel.select_building(post, eng.heroes)
        eng.building_panel.quest_create_panel.open(post, eng.get_game_state())

    px = float(getattr(post, "center_x", 0.0))
    py = float(getattr(post, "center_y", 0.0))
    meta = {"scenario": "wk166_quest_journal", "seed": int(seed)}
    return [
        Shot(filename="wk166_journal_active.png",
             label="WK166: Journal Active tab (live chain, stalled chain, accepted quest)",
             center_x=px, center_y=py, zoom=1.4, ticks=0,
             apply=lambda eng: _show_journal(eng, "active", chains=_chain_rows(), quests=True),
             meta={**meta, "shot": "journal_active"}),
        Shot(filename="wk166_journal_offered.png",
             label="WK166: Journal Offered tab (offered chain + open quest)",
             center_x=px, center_y=py, zoom=1.4, ticks=0,
             apply=lambda eng: _show_journal(eng, "offered", chains=_chain_rows(), quests=True),
             meta={**meta, "shot": "journal_offered"}),
        Shot(filename="wk166_journal_chronicle.png",
             label="WK166: Journal Chronicle tab (completed / failed / abandoned)",
             center_x=px, center_y=py, zoom=1.4, ticks=0,
             apply=lambda eng: _show_journal(eng, "chronicle", chains=(), chronicle=True),
             meta={**meta, "shot": "journal_chronicle"}),
        Shot(filename="wk166_journal_empty.png",
             label="WK166: Journal empty state",
             center_x=px, center_y=py, zoom=1.4, ticks=0,
             apply=lambda eng: _show_journal(eng, "active"),
             meta={**meta, "shot": "journal_empty"}),
        Shot(filename="wk166_journal_abandon_confirm.png",
             label="WK166: Journal confirm-click Abandon armed",
             center_x=px, center_y=py, zoom=1.4, ticks=0,
             apply=lambda eng: _show_journal(eng, "active", chains=_chain_rows(),
                                             pending_abandon="chain:9001"),
             meta={**meta, "shot": "journal_abandon_confirm"}),
        Shot(filename="wk166_notification_lane.png",
             label="WK166: quest stall banner in dedicated lane under live wave toast + tracker hero/reward",
             center_x=px, center_y=py, zoom=1.4, ticks=0,
             apply=_show_lane,
             meta={**meta, "shot": "notification_lane"}),
        Shot(filename="wk166_tracker_finished_pin.png",
             label="WK166: finished quest cards pinned on the tracker with outcome colors",
             center_x=px, center_y=py, zoom=1.4, ticks=0,
             apply=_show_finished_pin,
             meta={**meta, "shot": "tracker_finished_pin"}),
        Shot(filename="wk166_create_modal_journal_link.png",
             label="WK166: Create Quest modal — creation only + Open Journal link + chain descriptions",
             center_x=px, center_y=py, zoom=1.4, ticks=0,
             apply=_show_create_modal,
             meta={**meta, "shot": "create_modal_journal_link"}),
    ]


def scenario_wk159_sovereign_ui(engine, *, seed: int) -> list[Shot]:
    """WK159 W7 (Agent 08): sovereign-verb UI states.

    Stages the armed-bounty tier picker + pending-type cursor labels (attack /
    defend / can't-afford / duplicate through the REAL sim resolver), the
    castle card (live seams + seam-absent pending state), the Royal Decrees
    panel (ready / active-burning / cooldown / pending) and the income/stash +
    coin-toast legibility readouts. Seam-absent states are staged by shadowing
    the sim instance attributes (staged LAST so live shots stay live).
    """
    import os

    from game.entities.lair import GoblinCamp

    _clear_dynamic_entities(engine)
    _clear_non_castle_buildings(engine)
    _reveal_all(engine.world)

    castle = next((b for b in engine.buildings if getattr(b, "building_type", "") == "castle"), None)
    if castle is None:
        castle = _place_building(engine, "castle", MAP_WIDTH // 2 - 1, MAP_HEIGHT // 2 - 1)
    cgx = int(getattr(castle, "grid_x", MAP_WIDTH // 2))
    cgy = int(getattr(castle, "grid_y", MAP_HEIGHT // 2))

    lair = GoblinCamp(cgx + 9, cgy - 2)
    engine.buildings.append(lair)
    goblin = _place_enemy(engine, "goblin", (cgx - 3) * TILE_SIZE, (cgy + 1) * TILE_SIZE)
    goblin.hp = max(1, int(getattr(goblin, "hp", 1)))
    try:
        engine.ai_controller = None
        engine.sim.spawner.set_enabled(False)
    except Exception:
        pass

    def _screen_pos(eng: Any, wx: float, wy: float) -> tuple[int, int]:
        z = float(getattr(eng, "zoom", 1.0) or 1.0)
        return (int((wx - float(eng.camera_x)) * z), int((wy - float(eng.camera_y)) * z))

    def _base(eng: Any, *, gold: int = 1000) -> None:
        eng.screenshot_hide_ui = False
        eng.selected_hero = None
        eng.selected_peasant = None
        eng.selected_enemy = None
        eng.selected_building = None
        if hasattr(eng, "building_panel"):
            eng.building_panel.deselect()
        if hasattr(eng, "debug_panel"):
            eng.debug_panel.visible = False
        eng.show_perf = False
        eng.input_handler.cancel_bounty_placement()
        eng.hud.decree_panel.close()
        eng.hud._coin_toasts = []
        eng.hud._wave_toast_text = None
        eng.economy.player_gold = int(gold)
        os.environ.pop("KINGDOM_ROYAL_DECREES", None)
        # Keep the W10 pre-wave hire nudge out of the non-W10 shots (this
        # scenario stages no heroes, which would otherwise arm it everywhere).
        nudge = getattr(eng.hud, "_hire_nudge", None)
        if nudge is not None:
            nudge._hired_latched = True
        # The W10 welcome card auto-shows on a fresh capture profile and dims
        # the whole frame — close it so the wk159 states are visible.
        wc = getattr(eng, "welcome_card", None)
        if wc is not None:
            wc.visible = False
            for attr, value in (("_shown_once", True), ("begin_completed", True)):
                try:
                    setattr(wc, attr, value)
                except Exception:
                    pass
        # The welcome card holds the realm paused until Begin — unpause so the
        # captures show live-play chrome, not the PAUSED overlay.
        eng.paused = False

    def _armed(eng: Any, reward: int, world_xy: tuple[float, float], *, gold: int = 1000) -> None:
        _base(eng, gold=gold)
        eng.input_handler.arm_bounty_placement(int(reward))
        eng._last_ui_cursor_pos = _screen_pos(eng, world_xy[0], world_xy[1])

    def _show_castle_live(eng: Any) -> None:
        _base(eng)
        eng.selected_building = castle
        eng.building_panel.select_building(castle, eng.heroes)

    def _show_decree(eng: Any, mode: str) -> None:
        _base(eng)
        os.environ["KINGDOM_ROYAL_DECREES"] = "1"
        sim = eng.sim
        if mode == "active":
            sim.activate_decree("call_to_arms")
        elif mode == "cooldown":
            sim._active_decree = None
            sim._decree_cooldown_until_ms = int(sim._sim_now_ms) + 55_000
        eng.hud.decree_panel.open()

    def _show_decree_pending(eng: Any) -> None:
        _base(eng)
        # Seam-absence staging: shadow the instance attrs the read-models probe.
        eng.sim.decree_state = lambda *a, **k: None
        eng.sim.activate_decree = None
        eng.hud.decree_panel.open()

    def _show_castle_pending(eng: Any) -> None:
        _base(eng)
        eng.sim.castle_tier_state = lambda *a, **k: None
        eng.sim.upgrade_castle = None
        eng.sim.set_tax_stance = None
        eng.sim.tax_stance_state = lambda *a, **k: None
        eng.economy.set_tax_stance = None
        eng.selected_building = castle
        eng.building_panel.select_building(castle, eng.heroes)

    def _show_income(eng: Any) -> None:
        _base(eng)
        now = int(eng.sim._sim_now_ms)
        for offset, amount in ((50_000, 14), (30_000, 11), (8_000, 12)):
            try:
                eng.economy.note_income(max(0, now - offset), "tax", amount)
            except Exception:
                break
        try:
            castle.stored_tax_gold = 23
        except Exception:
            pass

    def _show_coin_toast(eng: Any) -> None:
        _show_income(eng)
        eng.hud._coin_toasts = [{
            "amount": 36,
            "x": float(castle.center_x),
            "y": float(castle.center_y) - 24.0,
            "start_ms": int(eng.sim._sim_now_ms),
        }]

    def _place_duplicate_then_hover(eng: Any) -> None:
        _armed(eng, 60, (float(lair.center_x), float(lair.center_y)))
        eng.sim.place_player_bounty(float(lair.center_x), float(lair.center_y), reward=60)

    def _show_w10_onboarding(eng: Any) -> None:
        # WK159 fold-in (wk162): objectives checklist + '?' chip + hire nudge.
        _base(eng)
        nudge = getattr(eng.hud, "_hire_nudge", None)
        if nudge is not None:
            nudge._hired_latched = False
        eng.hud._session_start_ms = int(eng.sim._sim_now_ms) - 10_000

    def _show_boss_bar(eng: Any) -> None:
        # WK159 fold-in: legacy top-bar boss text panel retired — prove the
        # W8 alert-pack top-center HP bar is the only boss display and the
        # income/stash chips stay clear of its zone. Staged LAST (replaces
        # the sim's boss system for the shot).
        _base(eng)
        dragon = Dragon(cx + 10 * TILE_SIZE, cy - 6 * TILE_SIZE)
        eng.enemies.append(dragon)
        boss_system = BossEncounterSystem(definitions={"dragon": ASHWING_BOSS_DEF})
        eng.sim.boss_encounter_system = boss_system
        boss_system.register_boss(
            dragon, boss_def=ASHWING_BOSS_DEF, event_bus=eng.event_bus,
            now_ms=int(eng.sim._sim_now_ms),
        )

    cx, cy = float(castle.center_x), float(castle.center_y)
    ground = (cx - 6 * TILE_SIZE, cy - 4 * TILE_SIZE)
    meta = {"scenario": "wk159_sovereign_ui", "seed": int(seed)}
    return [
        Shot(filename="wk159_tier_picker_explore.png",
             label="WK159: armed $25 — tier picker chips + Explore cursor label",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=lambda eng: _armed(eng, 25, ground), meta={**meta, "shot": "tier_picker"}),
        Shot(filename="wk159_armed_attack_lair.png",
             label="WK159: armed over discovered lair — ATTACK label + tier-scaled cost",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=lambda eng: _armed(eng, 60, (float(lair.center_x), float(lair.center_y))),
             meta={**meta, "shot": "armed_attack"}),
        Shot(filename="wk159_armed_defend_castle.png",
             label="WK159: armed over own threatened building — DEFEND label",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=lambda eng: _armed(eng, 60, (cx, cy)), meta={**meta, "shot": "armed_defend"}),
        Shot(filename="wk159_armed_cant_afford.png",
             label="WK159: armed $150 with $10 — Can't afford reason",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=lambda eng: _armed(eng, 150, ground, gold=10),
             meta={**meta, "shot": "cant_afford"}),
        Shot(filename="wk159_armed_duplicate_bounty.png",
             label="WK159: lair already carries an attack bounty — duplicate reason",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=_place_duplicate_then_hover, meta={**meta, "shot": "duplicate"}),
        Shot(filename="wk159_castle_panel_live.png",
             label="WK159: castle card — tier line, Upgrade Castle $500, tax-stance chips (live seams)",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=_show_castle_live, meta={**meta, "shot": "castle_live"}),
        Shot(filename="wk159_decree_ready.png",
             label="WK159: Decrees panel — Call to Arms ready (threat present, flag on)",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=lambda eng: _show_decree(eng, "ready"), meta={**meta, "shot": "decree_ready"}),
        Shot(filename="wk159_decree_active_burning.png",
             label="WK159: Call to Arms ACTIVE — burning banner + top-bar chip countdown",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=lambda eng: _show_decree(eng, "active"), meta={**meta, "shot": "decree_active"}),
        Shot(filename="wk159_decree_cooldown.png",
             label="WK159: Call to Arms on cooldown — disabled with countdown reason",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=lambda eng: _show_decree(eng, "cooldown"), meta={**meta, "shot": "decree_cooldown"}),
        Shot(filename="wk159_income_stash_readout.png",
             label="WK159: top-bar income/min + pending-stash readouts (live read-models)",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=_show_income, meta={**meta, "shot": "income"}),
        Shot(filename="wk159_coin_toast.png",
             label="WK159: +$36 coin toast at the castle on tax delivery",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=_show_coin_toast, meta={**meta, "shot": "coin_toast"}),
        Shot(filename="wk159_w10_onboarding.png",
             label="WK159 fold-in: Royal Objectives + '?' chip + pre-wave hire nudge (W10 wiring)",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=_show_w10_onboarding, meta={**meta, "shot": "w10_onboarding"}),
        Shot(filename="wk159_decree_pending.png",
             label="WK159: decree seam absent — pending/disabled-with-reason (staged last)",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=_show_decree_pending, meta={**meta, "shot": "decree_pending"}),
        Shot(filename="wk159_castle_panel_pending.png",
             label="WK159: castle card with seams absent — Upgrade (pending) + disabled chips (staged last)",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=_show_castle_pending, meta={**meta, "shot": "castle_pending"}),
        Shot(filename="wk159_boss_bar_retired_top_bar.png",
             label="WK159 fold-in: boss active — alert-pack top-center HP bar only; legacy top-bar text panel retired",
             center_x=cx, center_y=cy, zoom=1.0, ticks=0,
             apply=_show_boss_bar, meta={**meta, "shot": "boss_bar_retired"}),
    ]


def scenario_building_interiors(engine, *, seed: int) -> list[Shot]:
    """Exercise real room hit targets, including a researched forge and a full inn."""
    from game.entities.buildings import Blacksmith, Inn, Marketplace, WarriorGuild, RESEARCH_UNLOCKS

    castle = next(b for b in engine.buildings if b.building_type == "castle")
    initial = RESEARCH_UNLOCKS.copy()

    def room(cls, count, select=None, *, potions_only=False, action=None):
        def apply(eng):
            eng.screenshot_hide_ui = False
            eng.welcome_card.visible = False
            eng.show_perf = False
            eng.paused = True
            RESEARCH_UNLOCKS.update(initial)
            if cls is Blacksmith:
                RESEARCH_UNLOCKS.update({"Weapon Upgrades": True, "Armor Upgrades": True})
            building = cls(castle.grid_x + 4, castle.grid_y)
            if potions_only:
                building.items.clear()
            for i, role in enumerate(("warrior", "ranger", "wizard", "rogue", "cleric", "warrior")[:count]):
                hero = Hero(building.center_x, building.center_y, hero_class=role,
                            hero_id=f"guest{i}", name=("Aldric", "Rowan", "Lys", "Galen", "Elise", "Bryn")[i])
                hero.enter_building_briefly(building)
            eng.selected_building = building
            eng.building_panel.select_building(building, eng.heroes)
            overlay = eng.hud.building_interior_overlay
            overlay.show(building, engine=eng)
            if select:
                overlay.render(eng.screen, (0, 0))
                hit = next(rect for rect, item in overlay._item_rects if item.icon == select)
                overlay.handle_click(hit.center)
            if action:
                overlay.render(eng.screen, (0, 0))
                overlay.handle_click(overlay._buttons[action].center)
        return apply

    x, y = castle.center_x, castle.center_y
    return [
        Shot("blacksmith.png", "Weapon research", x, y, apply=room(Blacksmith, 2, "steel_sword")),
        Shot("market.png", "Full stock", x, y, apply=room(Marketplace, 1, "healing_potion")),
        Shot("inn.png", "Full inn", x, y, apply=room(Inn, 6, "bed")),
        Shot("taproom.png", "Inn casks", x, y, apply=room(Inn, 3, "ale")),
        Shot("barkeep.png", "Meet Bram", x, y, apply=room(Inn, 3, action="talk")),
        Shot("inn_hosts.png", "Inn host and visitors", x, y, apply=room(Inn, 4)),
        Shot("guild.png", "Recruitment", x, y, apply=room(WarriorGuild, 0, "warrior")),
        Shot("seals.png", "Seal book", x, y, apply=room(Marketplace, 0, action="book")),
        Shot("forge.png", "Forge game", x, y, apply=room(Blacksmith, 0, action="play")),
        Shot("potions.png", "Potion only", x, y, apply=room(Marketplace, 0, potions_only=True)),
        Shot("dice.png", "Tavern dice", x, y, width=640, height=480, apply=room(Inn, 2, action="play")),
        Shot("casks.png", "Small taproom", x, y, width=640, height=480, apply=room(Inn, 6, "ale")),
        Shot("compact.png", "Small HUD", x, y, width=640, height=480, apply=room(Marketplace, 3, "long_bow")),
    ]


def scenario_town_walls(engine, *, seed: int) -> list[Shot]:
    from game.ui.wall_planner import WallEditor

    castle = engine.sim._castle_building()

    def show(eng):
        eng.screenshot_hide_ui = eng.welcome_card.visible = eng.show_perf = eng.paused = False
        eng.selected_building = castle
        eng.building_panel.select_building(castle, eng.heroes)
        eng.render()
        panel = eng.building_panel
        panel.update_hover(panel.walls.rects["order"].center)

    def edit(eng):
        show(eng)
        WallEditor(eng, eng.building_panel.walls, edit=True)

    def inspect(eng):
        eng.hud.wall_editor.close()
        show(eng)
        controls = eng.building_panel.walls
        town = controls.town
        town.order(controls.plan)
        for s in list(town.work):
            town.finish(s)
        town.toggle(town.gates[0])
        WallEditor(eng, controls, edit=False)

    xy = castle.center_x, castle.center_y
    return [
        Shot("survey.png", "Castle estimate", *xy, zoom=.65, apply=show),
        Shot("edit.png", "Survey", *xy, apply=edit),
        Shot("gate.png", "Gate controls", *xy, width=640, height=480, apply=inspect),
    ]


SCENARIO_REGISTRY: dict[str, Callable[..., list[Shot]]] = {
    "town_walls": scenario_town_walls,
    'building_interiors': scenario_building_interiors,
    'building_catalog': scenario_building_catalog,
    'enemy_catalog': scenario_enemy_catalog,
    'base_overview': scenario_base_overview,
    'wk147_goto_flag_verify': scenario_wk147_goto_flag_verify,
    'ranger_guild_rest_stability': scenario_ranger_guild_rest_stability,
    'ui_panels': scenario_ui_panels,
    'ui_pause_menu': scenario_ui_pause_menu,
    'ui_build_catalog': scenario_ui_build_catalog,
    'ui_audio_blacksmith': scenario_ui_audio_blacksmith,
    'v1_3_audio_blacksmith': scenario_ui_audio_blacksmith,
    'ui_polish_after': scenario_ui_polish_after,
    'v1_3_after': scenario_ui_polish_after,
    'v1.3_after': scenario_ui_polish_after,
    'world_variation': scenario_world_variation,
    'terrain_variety': scenario_world_variation,
    'v1_3_world_variation': scenario_world_variation,
    'worker_catalog': scenario_worker_catalog,
    'ranged_projectiles': scenario_ranged_projectiles,
    'building_debris': scenario_building_debris,
    'bounty_in_black_fog': scenario_bounty_in_black_fog,
    'building_menu_open': scenario_building_menu_open,
    'wk52_pin_alerts': scenario_wk52_pin_alerts,
    'wk61_hold_g_tax_overlay': scenario_wk61_hold_g_tax_overlay,
    'wk61_guardhouse_hp_panel': scenario_wk61_guardhouse_hp_panel,
    'wk61_hero_menu_chat': scenario_wk61_hero_menu_chat,
    'ursina_melee_combat': scenario_ursina_melee_combat,
    'boss_encounter_showcase': scenario_boss_encounter_showcase,
    'hero_agency_showcase': scenario_hero_agency_showcase,
    'dragon_hunt_showcase': scenario_dragon_hunt_showcase,
    'quest_chain_launcher_ui': scenario_quest_chain_launcher_ui,
    'quest_chain_live_blackbanner': scenario_quest_chain_live_blackbanner,
    'quest_chain_live_ashwing': scenario_quest_chain_live_ashwing,
    'wk133_quest_ui': scenario_wk133_quest_ui,
    'wk135_inventory_ui': scenario_wk135_inventory_ui,
    'wk166_quest_journal': scenario_wk166_quest_journal,
    'wk159_sovereign_ui': scenario_wk159_sovereign_ui,
}


def resolve_scenario(scenario_name: str) -> Callable[..., list[Shot]]:
    name = str(scenario_name).strip()
    try:
        return SCENARIO_REGISTRY[name]
    except KeyError as exc:
        raise ValueError(f"Unknown scenario: {name}; available: {', '.join(sorted(SCENARIO_REGISTRY))}") from exc


def get_scenario(engine, scenario_name: str, *, seed: int) -> list[Shot]:
    return resolve_scenario(scenario_name)(engine, seed=int(seed))
