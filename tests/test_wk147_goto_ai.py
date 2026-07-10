from __future__ import annotations

import math

from ai.behaviors import bounty_pursuit
from config import GOTO_FLAG_ATTRACT_RADIUS_TILES, GOTO_FLAG_COST, GOTO_FLAG_STRONG_RADIUS_TILES, TILE_SIZE
from game.entities.hero import HeroState
from game.systems.bounty import Bounty


class _FixedRNG:
    def uniform(self, a: float, b: float) -> float:
        return (float(a) + float(b)) / 2.0


class _AI:
    def __init__(self) -> None:
        self._ai_rng = _FixedRNG()


class _Hero:
    def __init__(self, *, x: float = 0.0, y: float = 0.0, state: HeroState = HeroState.IDLE) -> None:
        self.x = float(x)
        self.y = float(y)
        self.hero_class = "warrior"
        self.state = state

    def distance_to(self, x: float, y: float) -> float:
        return math.hypot(self.x - float(x), self.y - float(y))


def _goto_bounty(distance_tiles: float) -> Bounty:
    return Bounty(distance_tiles * TILE_SIZE, 0, reward=GOTO_FLAG_COST, bounty_type="goto")


def test_goto_score_is_high_inside_strong_radius() -> None:
    ai = _AI()
    hero = _Hero()
    bounty = _goto_bounty(max(1.0, GOTO_FLAG_STRONG_RADIUS_TILES - 1.0))

    score = bounty_pursuit.score_bounty(ai, hero, bounty, buildings=[], enemies=[])

    assert score >= 1.5


def test_goto_score_is_moderate_between_strong_and_max_radius() -> None:
    ai = _AI()
    hero = _Hero()
    midpoint_tiles = (GOTO_FLAG_STRONG_RADIUS_TILES + GOTO_FLAG_ATTRACT_RADIUS_TILES) / 2.0
    bounty = _goto_bounty(midpoint_tiles)

    score = bounty_pursuit.score_bounty(ai, hero, bounty, buildings=[], enemies=[])

    assert 0.25 <= score <= 0.75


def test_goto_score_is_negative_beyond_attract_radius() -> None:
    ai = _AI()
    hero = _Hero()
    bounty = _goto_bounty(GOTO_FLAG_ATTRACT_RADIUS_TILES + 1.0)

    score = bounty_pursuit.score_bounty(ai, hero, bounty, buildings=[], enemies=[])

    assert score < 0.0


def test_regular_distant_bounty_is_not_clamped_by_goto_radius() -> None:
    ai = _AI()
    hero = _Hero()
    distance_tiles = GOTO_FLAG_ATTRACT_RADIUS_TILES + 5.0
    bounty = Bounty(distance_tiles * TILE_SIZE, 0, reward=2500, bounty_type="explore")

    score = bounty_pursuit.score_bounty(ai, hero, bounty, buildings=[], enemies=[])

    assert score > 0.15


def test_goto_score_does_not_pull_fighting_heroes() -> None:
    ai = _AI()
    hero = _Hero(state=HeroState.FIGHTING)
    bounty = _goto_bounty(max(1.0, GOTO_FLAG_STRONG_RADIUS_TILES - 1.0))

    score = bounty_pursuit.score_bounty(ai, hero, bounty, buildings=[], enemies=[])

    assert score < 0.0
