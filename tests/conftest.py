from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

import pytest

from config import TILE_SIZE
from game.systems.economy import EconomySystem


# --- Slow tests (wk175 fast gate) -------------------------------------------
# `qa_smoke --quick` deselects `slow` tests (`-m "not slow"`); `--full` runs
# them. A test belongs here when it takes more than ~8 s on its own: long soaks,
# multi-minute sims, subprocess matrices. New slow tests can use
# `@pytest.mark.slow` (or `pytestmark = pytest.mark.slow`) instead of this list.
_SLOW_FILES = frozenset({
    "test_wk124_ranger_idle_soak.py",      # ~45 s late-game roam soak
    "test_wk126_quest_soak.py",            # ~290 s quest soaks (15 sim-min)
    "test_wk131_items_soak.py",            # ~170 s item soaks
    "test_wk137_initial_wave_balance.py",  # ~130 s warband balance matrix
    "test_wk170a_raid_integration.py",     # ~10 s live-engine raid march
})
_SLOW_TESTS = frozenset({
    "test_wk164_playtest_lab.py::test_fingerprint_identical_across_subprocess_runs",
    "test_wk68_determinism_reset.py::test_per_build_reset_makes_in_process_builds_deterministic",
})


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "slow: takes more than ~8 s; skipped by qa_smoke --quick, run by --full"
    )


def pytest_collection_modifyitems(config, items):
    slow_mark = pytest.mark.slow
    for item in items:
        fname = item.path.name
        if fname in _SLOW_FILES or f"{fname}::{item.name}" in _SLOW_TESTS:
            item.add_marker(slow_mark)
    _spread_slow_tests_across_xdist_workers(config, items)


def _spread_slow_tests_across_xdist_workers(config, items) -> None:
    """Under pytest-xdist, put one slow test at the head of each worker's first chunk.

    xdist hands every worker a run of consecutive items to start with:
    ``len(items) // workers`` long under ``--dist worksteal`` (what qa_smoke
    uses; idle workers then steal from the END of busy workers' queues), a
    quarter of that under the default ``--dist load``. Placing slow test k at
    position k * chunk starts the long soaks at t=0 on different workers instead
    of queueing back to back on one worker. Serial runs keep the normal order.
    Deterministic, so every worker collects the same order.
    """
    import os

    workers = int(os.environ.get("PYTEST_XDIST_WORKER_COUNT", "0") or 0)
    if workers <= 1:
        return
    slow = [it for it in items if it.get_closest_marker("slow")]
    if not slow:
        return
    fast = [it for it in items if not it.get_closest_marker("slow")]
    dist = str(getattr(config.option, "dist", "load") or "load")
    chunk = len(items) // workers if dist == "worksteal" else (len(items) // workers) // 4
    chunk = max(2, chunk)
    ordered = []
    for k, it in enumerate(slow):
        ordered.append(it)
        ordered.extend(fast[k * (chunk - 1):(k + 1) * (chunk - 1)])
    ordered.extend(fast[len(slow) * (chunk - 1):])
    items[:] = ordered


@dataclass
class FakeWorld:
    blocked_tiles: set[tuple[int, int]]

    def is_walkable(self, x: int, y: int) -> bool:
        return (int(x), int(y)) not in self.blocked_tiles


class FakeHero:
    def __init__(
        self,
        *,
        name: str = "Hero",
        x: float = 0.0,
        y: float = 0.0,
        attack: int = 10,
        attack_range: float = float(TILE_SIZE * 2),
        hp: int = 100,
    ) -> None:
        self.name = name
        self.x = float(x)
        self.y = float(y)
        self.hp = int(hp)
        self.max_hp = int(hp)
        self.attack = int(attack)
        self.attack_range = float(attack_range)
        self.attack_cooldown = 0
        self.attack_cooldown_max = 1000
        self.can_attack = True
        self.is_inside_building = False
        self.attack_blocked_reason = ""
        self._inside_attack_blocks = 0
        self.is_ranged_attacker = False
        self._ranged_spec: dict[str, object] = {
            "kind": "arrow",
            "color": (200, 200, 200),
            "size_px": 2,
        }
        self.target = None
        self.gold = 0
        self.xp = 0
        self.buffs: list[dict[str, object]] = []

    @property
    def is_alive(self) -> bool:
        return self.hp > 0

    def distance_to(self, x: float, y: float) -> float:
        return math.hypot(self.x - float(x), self.y - float(y))

    def add_gold(self, amount: int) -> None:
        self.gold += int(amount)

    def add_xp(self, amount: int) -> None:
        self.xp += int(amount)

    def compute_attack_damage(self, target: object | None = None) -> int:
        _ = target
        return int(self.attack)

    def on_attack_landed(self, target: object | None = None, damage: int = 0, killed: bool = False) -> None:
        _ = (target, damage, killed)

    def get_ranged_spec(self) -> dict[str, object]:
        return dict(self._ranged_spec)

    def apply_or_refresh_buff(
        self,
        *,
        name: str,
        atk_delta: int = 0,
        def_delta: int = 0,
        duration_s: float = 1.0,
        now_ms: int,
    ) -> None:
        expires_at_ms = int(now_ms + float(duration_s) * 1000.0)
        for buff in self.buffs:
            if buff["name"] == name:
                buff["atk_delta"] = int(atk_delta)
                buff["def_delta"] = int(def_delta)
                buff["expires_at_ms"] = expires_at_ms
                return
        self.buffs.append(
            {
                "name": name,
                "atk_delta": int(atk_delta),
                "def_delta": int(def_delta),
                "expires_at_ms": expires_at_ms,
            }
        )

    def remove_expired_buffs(self, now_ms: int) -> None:
        self.buffs = [buff for buff in self.buffs if int(buff["expires_at_ms"]) > int(now_ms)]


class FakeEnemy:
    def __init__(
        self,
        *,
        x: float = 0.0,
        y: float = 0.0,
        enemy_type: str = "goblin",
        hp: int = 30,
        attack_power: int = 5,
        gold_reward: int = 10,
        xp_reward: int = 25,
    ) -> None:
        self.x = float(x)
        self.y = float(y)
        self.enemy_type = str(enemy_type)
        self.hp = int(hp)
        self.max_hp = int(hp)
        self.attack_power = int(attack_power)
        self.gold_reward = int(gold_reward)
        self.xp_reward = int(xp_reward)
        self.attackers: set[str] = set()
        self.target = None

    @property
    def is_alive(self) -> bool:
        return self.hp > 0

    def register_attacker(self, hero: FakeHero) -> None:
        self.attackers.add(str(hero.name))

    def take_damage(self, amount: int) -> bool:
        self.hp = max(0, self.hp - int(amount))
        return self.hp <= 0


class FakeBuilding:
    def __init__(
        self,
        *,
        grid_x: int = 0,
        grid_y: int = 0,
        building_type: str = "marketplace",
        hp: int = 200,
        max_hp: int | None = None,
        is_lair: bool = False,
    ) -> None:
        self.grid_x = int(grid_x)
        self.grid_y = int(grid_y)
        self.building_type = str(building_type)
        self.hp = int(hp)
        self.max_hp = int(max_hp if max_hp is not None else hp)
        self.is_lair = bool(is_lair)
        self.is_constructed = True
        self.construction_started = True
        self.is_damaged = self.hp < self.max_hp
        self.is_under_attack = False
        self.x = float(self.grid_x * TILE_SIZE)
        self.y = float(self.grid_y * TILE_SIZE)
        self.center_x = self.x + TILE_SIZE
        self.center_y = self.y + TILE_SIZE
        self.clear_gold = 0
        self.threat_level = 1

    def take_damage(self, amount: int, attacker: object | None = None) -> bool:
        _ = attacker
        self.hp = max(0, self.hp - int(amount))
        self.is_damaged = self.hp < self.max_hp
        return self.hp <= 0

    def on_cleared(self, hero: object | None = None) -> dict[str, int]:
        _ = hero
        return {"gold": int(self.clear_gold), "threat_level": int(self.threat_level)}


@pytest.fixture(autouse=True)
def _pygame_display_and_font_ready():
    """Every test starts with pygame's display + font modules initialised.

    ~200 tests end with ``pygame.quit()`` and some tests silently relied on an
    earlier test in the same file having called ``pygame.init()``. Under
    pytest-xdist a file's tests can land on different workers, right after a
    quit, and then fail (seen: test_wk52_watch_card chevron test, ~1 run in 10).
    Only display + font are touched (no display mode is set, the mixer is left
    alone so audio tests keep their own init parameters). Cheap when already up.
    """
    try:
        import pygame
    except Exception:  # pragma: no cover - pygame is a hard dependency
        yield
        return
    if not pygame.display.get_init():
        pygame.display.init()
    if not pygame.font.get_init():
        pygame.font.init()
    yield


@pytest.fixture(autouse=True, scope="module")
def _pristine_pathfinding_caches_per_test_file():
    """Every test FILE starts (and leaves) game.systems.pathfinding pristine.

    Suite-wide promotion of the WK155 consumer-side fixes in
    test_wk155_motion_retention / test_wk155_motion_observer (third recurrence
    of the wk163 Task-B leak class). A leak scan of the full suite found 19
    files leaving the module-global _PATH_CACHE_WORLD validity token bound to
    test-local worlds (MagicMock, Grid, MockWorld, FlatGrid) plus their path /
    blocked caches. Module scope makes each file see exactly the state it sees
    when run standalone, while cache warmth *within* a file is untouched, so no
    in-file behavior changes. The monotonic _BUILDINGS_REVISION counter is
    deliberately left alone. Cost: one dict clear per file boundary.
    """
    from game.systems import pathfinding

    def reset() -> None:
        pathfinding._PATH_CACHE.clear()
        pathfinding._PATH_CACHE_WORLD = None
        pathfinding._BLOCKED_CACHE = set()
        pathfinding._BLOCKED_CACHE_KEY = ()

    reset()
    yield
    reset()


@pytest.fixture
def make_world() -> Callable[..., FakeWorld]:
    def _factory(*, blocked_tiles: set[tuple[int, int]] | None = None) -> FakeWorld:
        return FakeWorld(blocked_tiles=set(blocked_tiles or set()))

    return _factory


@pytest.fixture
def make_hero() -> Callable[..., FakeHero]:
    def _factory(**kwargs) -> FakeHero:
        return FakeHero(**kwargs)

    return _factory


@pytest.fixture
def make_enemy() -> Callable[..., FakeEnemy]:
    def _factory(**kwargs) -> FakeEnemy:
        return FakeEnemy(**kwargs)

    return _factory


@pytest.fixture
def make_building() -> Callable[..., FakeBuilding]:
    def _factory(**kwargs) -> FakeBuilding:
        return FakeBuilding(**kwargs)

    return _factory


@pytest.fixture
def make_economy() -> Callable[..., EconomySystem]:
    def _factory(*, player_gold: int | None = None) -> EconomySystem:
        economy = EconomySystem()
        if player_gold is not None:
            economy.player_gold = int(player_gold)
        return economy

    return _factory


@pytest.fixture
def unit_sim_frame(monkeypatch):
    """Supply the clock/budget boundary omitted by direct entity unit tests.

    W2-QA-BUILDER-CLOCK: enter once around a fixture frame's entire entity loop,
    never once per entity. SimEngine.update owns this boundary in real play.
    Fresh globals keep these tests independent of prior suite engine/budget use;
    monkeypatch restores the exact previous clock value and budget object.
    """
    from contextlib import contextmanager

    from game.sim import timebase
    from game.systems import navigation

    monkeypatch.setattr(timebase, "_SIM_NOW_MS", 0)
    monkeypatch.setattr(navigation, "_pathfinding_budget", navigation.PathfindingBudget())

    @contextmanager
    def frame(dt: float):
        navigation.get_pathfinding_budget().begin_frame()
        timebase.set_sim_now_ms(timebase.now_ms() + round(float(dt) * 1000))
        yield

    return frame
