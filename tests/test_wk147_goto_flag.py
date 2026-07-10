from __future__ import annotations

import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from config import (
    GOTO_FLAG_ATTRACT_RADIUS_TILES,
    GOTO_FLAG_BUILDING_PROXIMITY_TILES,
    GOTO_FLAG_COST,
    GOTO_FLAG_HOTKEY,
    GOTO_FLAG_STRONG_RADIUS_TILES,
    TILE_SIZE,
)
from game.engine import GameEngine
from game.engine_facades import actions
from game.game_commands import EngineCommandHub
from game.sim.render_dto import bounty_dto_from
from game.systems.bounty import BountySystem
from game.world import Visibility


class _MiniWorld:
    def __init__(self, width: int = 32, height: int = 32) -> None:
        self.width = width
        self.height = height
        self.visibility = [[Visibility.UNSEEN for _ in range(width)] for _ in range(height)]

    def world_to_grid(self, world_x: float, world_y: float) -> tuple[int, int]:
        return int(world_x // TILE_SIZE), int(world_y // TILE_SIZE)

    def mark_visible(self, grid_x: int, grid_y: int) -> None:
        self.visibility[int(grid_y)][int(grid_x)] = Visibility.VISIBLE

    def mark_seen(self, grid_x: int, grid_y: int) -> None:
        self.visibility[int(grid_y)][int(grid_x)] = Visibility.SEEN


class _HudWithCenterError:
    def __init__(self) -> None:
        self.center_errors: list[tuple[str, int]] = []
        self.messages: list[tuple[str, tuple[int, int, int]]] = []

    def show_center_error(self, message: str, duration_ms: int = 2500) -> None:
        self.center_errors.append((str(message), int(duration_ms)))

    def add_message(self, message: str, color: tuple[int, int, int]) -> None:
        self.messages.append((str(message), tuple(color)))


class _HudMessagesOnly:
    def __init__(self) -> None:
        self.messages: list[tuple[str, tuple[int, int, int]]] = []

    def add_message(self, message: str, color: tuple[int, int, int]) -> None:
        self.messages.append((str(message), tuple(color)))


class _EventBusSpy:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def emit(self, event: dict) -> None:
        self.events.append(dict(event))


class _InputSpy:
    def __init__(self, pos: tuple[int, int] = (321, 654)) -> None:
        self.pos = pos
        self.calls = 0

    def get_mouse_pos(self) -> tuple[int, int]:
        self.calls += 1
        return self.pos


def _make_goto_engine(
    make_building,
    make_economy,
    *,
    target_grid: tuple[int, int] = (10, 10),
    visible: bool = True,
    seen: bool = False,
    building_grid: tuple[int, int] = (8, 10),
    building_type: str = "marketplace",
    is_lair: bool = False,
    is_neutral: bool = False,
    player_gold: int = 50,
    hud=None,
):
    world = _MiniWorld()
    if visible:
        world.mark_visible(*target_grid)
    elif seen:
        world.mark_seen(*target_grid)

    building = make_building(
        grid_x=building_grid[0],
        grid_y=building_grid[1],
        building_type=building_type,
        is_lair=is_lair,
    )
    building.is_neutral = bool(is_neutral)

    world_x = (target_grid[0] + 0.5) * TILE_SIZE
    world_y = (target_grid[1] + 0.5) * TILE_SIZE
    input_manager = _InputSpy()

    engine = SimpleNamespace(
        input_manager=input_manager,
        world=world,
        buildings=[building],
        economy=make_economy(player_gold=player_gold),
        bounty_system=BountySystem(),
        event_bus=_EventBusSpy(),
        hud=hud if hud is not None else _HudWithCenterError(),
        audio_system=None,
    )

    def pointer_world_xy(pos: tuple[int, int]) -> tuple[float, float]:
        engine.pointer_call_pos = tuple(pos)
        return world_x, world_y

    engine.pointer_world_xy = pointer_world_xy
    engine.pointer_call_pos = None
    return engine


def test_goto_flag_config_defaults_are_player_facing_contract() -> None:
    assert GOTO_FLAG_COST == 10
    assert GOTO_FLAG_STRONG_RADIUS_TILES == 5
    assert GOTO_FLAG_ATTRACT_RADIUS_TILES == 15
    assert GOTO_FLAG_BUILDING_PROXIMITY_TILES == 5
    assert GOTO_FLAG_HOTKEY == "n"


def test_goto_bounty_is_valid_location_bounty_without_target() -> None:
    system = BountySystem()
    bounty = system.place_bounty(5 * TILE_SIZE, 5 * TILE_SIZE, reward=GOTO_FLAG_COST, bounty_type="goto")

    assert bounty.is_valid(buildings=[]) is True


def test_check_claims_proximity_claims_goto_bounty(make_hero) -> None:
    system = BountySystem()
    hero = make_hero(name="Runner", x=4 * TILE_SIZE, y=4 * TILE_SIZE)
    goto = system.place_bounty(hero.x, hero.y, reward=GOTO_FLAG_COST, bounty_type="goto")
    attack_lair = system.place_bounty(hero.x, hero.y, reward=80, bounty_type="attack_lair", target=object())

    claimed = system.check_claims([hero])

    assert claimed == [(goto, hero)]
    assert goto.claimed is True
    assert attack_lair.claimed is False
    assert hero.gold == GOTO_FLAG_COST
    assert system.total_claimed == 1


def test_goto_bounty_type_survives_render_dto_contract() -> None:
    system = BountySystem()
    goto = system.place_bounty(5 * TILE_SIZE, 5 * TILE_SIZE, reward=GOTO_FLAG_COST, bounty_type="goto")
    explore = system.place_bounty(6 * TILE_SIZE, 5 * TILE_SIZE, reward=25, bounty_type="explore")

    goto_dto = bounty_dto_from(goto)
    explore_dto = bounty_dto_from(explore)

    assert goto_dto.bounty_type == "goto"
    assert explore_dto.bounty_type == "explore"


def test_build_snapshot_bounty_dtos_expose_goto_type_for_renderers() -> None:
    engine = GameEngine(headless=True)
    try:
        engine.bounty_system.place_bounty(
            5 * TILE_SIZE,
            5 * TILE_SIZE,
            reward=GOTO_FLAG_COST,
            bounty_type="goto",
        )
        engine.bounty_system.place_bounty(
            6 * TILE_SIZE,
            5 * TILE_SIZE,
            reward=25,
            bounty_type="explore",
        )
        snap = engine.build_snapshot()
    finally:
        import pygame

        pygame.quit()

    bounty_types = {dto.bounty_type for dto in snap.bounty_dtos}
    assert "goto" in bounty_types
    assert "explore" in bounty_types


def test_place_goto_flag_success_charges_gold_and_places_goto_bounty(make_building, make_economy) -> None:
    engine = _make_goto_engine(make_building, make_economy, player_gold=25)

    bounty = actions.place_goto_flag(engine)

    assert engine.input_manager.calls == 1
    assert engine.pointer_call_pos == engine.input_manager.pos
    assert bounty is engine.bounty_system.bounties[0]
    assert bounty.reward == GOTO_FLAG_COST
    assert bounty.bounty_type == "goto"
    assert bounty.grid_x == 10
    assert bounty.grid_y == 10
    assert engine.economy.player_gold == 25 - GOTO_FLAG_COST
    assert engine.hud.center_errors == []
    assert engine.hud.messages[-1][0].startswith("Go-To Flag placed")
    assert engine.event_bus.events[-1]["type"] == "bounty_placed"
    assert engine.event_bus.events[-1]["bounty_type"] == "goto"
    assert engine.event_bus.events[-1]["reward"] == GOTO_FLAG_COST


def test_place_goto_flag_rejects_seen_or_unseen_fog_without_charging(make_building, make_economy) -> None:
    engine = _make_goto_engine(make_building, make_economy, visible=False, seen=True, player_gold=25)

    result = actions.place_goto_flag(engine)

    assert result is None
    assert engine.bounty_system.bounties == []
    assert engine.economy.player_gold == 25
    assert engine.hud.center_errors == [("Go-To Flag needs visible ground.", 2500)]
    assert engine.hud.messages == []


def test_place_goto_flag_rejects_far_from_player_building_without_charging(make_building, make_economy) -> None:
    engine = _make_goto_engine(
        make_building,
        make_economy,
        target_grid=(10, 10),
        building_grid=(20, 20),
        player_gold=25,
    )

    result = actions.place_goto_flag(engine)

    assert result is None
    assert engine.bounty_system.bounties == []
    assert engine.economy.player_gold == 25
    message, duration_ms = engine.hud.center_errors[-1]
    assert "within 5 tiles" in message
    assert duration_ms == 2500


def test_place_goto_flag_rejects_no_gold_with_add_message_fallback(make_building, make_economy) -> None:
    hud = _HudMessagesOnly()
    engine = _make_goto_engine(make_building, make_economy, player_gold=GOTO_FLAG_COST - 1, hud=hud)

    result = actions.place_goto_flag(engine)

    assert result is None
    assert engine.bounty_system.bounties == []
    assert engine.economy.player_gold == GOTO_FLAG_COST - 1
    assert "Not enough gold" in hud.messages[-1][0]


def test_engine_command_hub_exposes_place_goto_flag() -> None:
    calls: list[str] = []

    def place_goto_flag():
        calls.append("place_goto_flag")

    hub = EngineCommandHub(SimpleNamespace(place_goto_flag=place_goto_flag))

    hub.place_goto_flag()
    assert calls == ["place_goto_flag"]


def test_gameengine_place_goto_flag_wrapper_delegates(monkeypatch) -> None:
    sentinel = object()
    calls: list[tuple[GameEngine, object]] = []

    def spy(engine: GameEngine, screen_pos=None):
        calls.append((engine, screen_pos))
        return sentinel

    monkeypatch.setattr(actions, "place_goto_flag", spy)
    engine = GameEngine(headless=True)
    try:
        result = engine.place_goto_flag(screen_pos=(12, 34))
    finally:
        import pygame

        pygame.quit()

    assert result is sentinel
    assert calls == [(engine, (12, 34))]
