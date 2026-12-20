"""WK167 — ambient arrive->re-issue flicker regression + observe_sync seeding parity.

Part 1 (unit): a hero whose published ambient trip has arrived must NOT be
re-issued the identical destination (IDLE<->MOVING flicker, up to 60 toggles/s
pre-fix — forensics in .cursor/plans/evidence/wk155_m3_investigation/). The
daily_life side must CONSUME the trip: refresh the target cooldown, clear the
active trip, and linger at the destination.

Part 2 (subprocess): tools/observe_sync.py must seed identically in script
mode and module mode (the pre-fix "chimera": module-mode runs left the AI RNG
stream at base seed 1 while world streams used SIM_SEED, because the seed
bootstrap lived inside ``if __name__ == "__main__":``). Subprocess-only, with
SIM_SEED exported before any config import (sim-seed harness pitfall).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from ai.behaviors import daily_life
from config import TILE_SIZE
from game.entities.hero import HeroState

PROJECT_ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# Part 1 fixtures (same stub pattern as tests/test_wk145_*).
# ---------------------------------------------------------------------------

class _Hero:
    def __init__(self, hero_id: str, name: str, hero_class: str, personality: str,
                 x: float, y: float, *, hp: int = 100, max_hp: int = 100, gold: int = 0) -> None:
        self.hero_id = hero_id
        self.name = name
        self.hero_class = hero_class
        self.personality = personality
        self.x = float(x)
        self.y = float(y)
        self.hp = int(hp)
        self.max_hp = int(max_hp)
        self.gold = int(gold)
        self.state = HeroState.IDLE
        self.target = None
        self.target_position = None
        self.intent = "idle"
        self.last_decision = None
        self.damage_since_left_home = 0
        self.home_building = None
        self.is_alive = True

    @property
    def health_percent(self) -> float:
        return float(self.hp) / float(self.max_hp) if self.max_hp else 1.0

    def distance_to(self, x: float, y: float) -> float:
        from math import hypot

        return hypot(self.x - float(x), self.y - float(y))

    def set_target_position(self, x: float, y: float) -> None:
        self.target_position = (float(x), float(y))

    def enter_building_briefly(self, building, duration_sec):
        self.is_inside_building = True
        self.inside_building = building
        self.inside_timer = duration_sec

    def record_decision(self, *, action: str, reason: str, now_ms: int, context: dict) -> None:
        self.last_decision = {"action": action, "reason": reason, "now_ms": int(now_ms),
                              "context": dict(context)}


class _Building:
    def __init__(self, building_type: str, x: float, y: float, **attrs) -> None:
        self.building_type = building_type
        self.center_x = float(x)
        self.center_y = float(y)
        self.entity_id = attrs.pop("entity_id", building_type)
        for key, value in attrs.items():
            setattr(self, key, value)


class _FixedAI:
    def __init__(self) -> None:
        self._debug_log = lambda *args, **kwargs: None

    def set_intent(self, hero: _Hero, intent: str) -> None:
        hero.intent = str(intent or "idle")

    def record_decision(self, hero: _Hero, *, action: str, reason: str, intent: str,
                        inputs_summary: dict, source: str, now_ms: int) -> None:
        hero.record_decision(action=action, reason=reason, now_ms=now_ms,
                             context={"intent": intent, "source": source,
                                      "inputs_summary": dict(inputs_summary)})


def _make_view_and_hero() -> tuple[SimpleNamespace, _Hero]:
    castle = _Building("castle", 15 * TILE_SIZE, 15 * TILE_SIZE)
    inn = _Building("inn", 17 * TILE_SIZE, 15 * TILE_SIZE)
    market = _Building("marketplace", 13 * TILE_SIZE, 15 * TILE_SIZE)
    blacksmith = _Building("blacksmith", 19 * TILE_SIZE, 15 * TILE_SIZE)
    herald = _Building("herald_post", 15 * TILE_SIZE, 17 * TILE_SIZE)
    # Start several tiles away from every building so the published ambient
    # trip is a genuine journey (issued destination != hero position).
    hero = _Hero("wk167_h1", "Rill", "rogue", "greedy but cowardly",
                 10 * TILE_SIZE, 10 * TILE_SIZE, gold=80)
    view = SimpleNamespace(
        world=None,
        buildings=[castle, inn, market, blacksmith, herald],
        heroes=[hero],
        pois=[],
        enemies=[],
        bounties=[],
        castle=castle,
    )
    return view, hero


def _simulate_generic_arrival(hero: _Hero) -> None:
    """Mirror movement.handle_moving's default arrival branch (<=1.5 tiles):
    move the hero onto the destination, clear target_position, go IDLE, and
    keep ``hero.target`` (that is exactly what the real branch does)."""
    assert hero.target_position is not None
    hero.x, hero.y = float(hero.target_position[0]), float(hero.target_position[1])
    hero.target_position = None
    hero.state = HeroState.IDLE


def test_arrived_ambient_trip_is_consumed_not_reissued(monkeypatch) -> None:
    """Core WK167 regression: at the ambient destination, the hero must not
    re-enter MOVING for the same destination within the cooldown."""
    clock = {"now": 20_000}
    monkeypatch.setattr(daily_life, "sim_now_ms", lambda: clock["now"])
    ai = _FixedAI()
    view, hero = _make_view_and_hero()
    daily_life.reset_ambient_memory()

    assert daily_life.try_daily_life(ai, hero, view) is True
    assert hero.state == HeroState.MOVING
    assert hero.target_position is not None
    issued_dest = tuple(hero.target_position)
    snapshot = daily_life.get_ambient_snapshot(hero)
    trip_key = snapshot["active_target_key"]
    assert snapshot["trip_issued"] is True
    cooldown_until = int(snapshot["target_cooldowns"][trip_key])

    # Movement arrives and clears to IDLE without consuming the trip.
    _simulate_generic_arrival(hero)
    clock["now"] += 17

    # Pre-fix behavior: this call re-published issued_dest and set MOVING.
    assert daily_life.try_daily_life(ai, hero, view) is True
    assert hero.state == HeroState.IDLE, "arrived trip must be consumed, not re-issued"
    assert hero.target_position is None

    snapshot = daily_life.get_ambient_snapshot(hero)
    assert snapshot["active_motive"] == ""
    assert snapshot["trip_issued"] is False
    assert snapshot["linger_until_ms"] > clock["now"]
    # Visited: cooldown refreshed from arrival time (>= the selection-time one).
    assert int(snapshot["target_cooldowns"][trip_key]) >= cooldown_until
    assert snapshot["behavior_trace"][-1]["reason"] == "arrived_consume"

    # Within the linger window the hero stays put — no MOVING re-entry, and in
    # particular never toward the same destination.
    for _ in range(20):
        clock["now"] += 100
        assert daily_life.try_daily_life(ai, hero, view) is True
        assert hero.state == HeroState.IDLE
        assert hero.target_position is None


def test_post_linger_selection_avoids_cooled_target(monkeypatch) -> None:
    """After the linger expires, the next ambient pick must not re-target the
    just-visited destination (its cooldown is active)."""
    clock = {"now": 20_000}
    monkeypatch.setattr(daily_life, "sim_now_ms", lambda: clock["now"])
    ai = _FixedAI()
    view, hero = _make_view_and_hero()
    daily_life.reset_ambient_memory()

    assert daily_life.try_daily_life(ai, hero, view) is True
    first_key = daily_life.get_ambient_snapshot(hero)["active_target_key"]
    _simulate_generic_arrival(hero)
    clock["now"] += 17
    assert daily_life.try_daily_life(ai, hero, view) is True  # consume
    linger_until = daily_life.get_ambient_snapshot(hero)["linger_until_ms"]

    clock["now"] = int(linger_until) + 100
    # Simulate Hero.update's timed exit before the next idle decision.
    hero.is_inside_building, hero.inside_building, hero.inside_timer = False, None, 0.0
    assert daily_life.try_daily_life(ai, hero, view) is True  # fresh selection
    snapshot = daily_life.get_ambient_snapshot(hero)
    assert snapshot["active_motive"] != ""
    assert snapshot["active_target_key"] != first_key
    assert hero.state == HeroState.MOVING


def test_mid_route_clear_still_resumes_trip(monkeypatch) -> None:
    """A trip cleared FAR from its destination is not an arrival: daily_life
    must keep resuming it (pre-WK167 behavior preserved)."""
    clock = {"now": 20_000}
    monkeypatch.setattr(daily_life, "sim_now_ms", lambda: clock["now"])
    ai = _FixedAI()
    view, hero = _make_view_and_hero()
    daily_life.reset_ambient_memory()

    assert daily_life.try_daily_life(ai, hero, view) is True
    snapshot = daily_life.get_ambient_snapshot(hero)
    trip_key = snapshot["active_target_key"]

    # Interrupt mid-route, >1.5 tiles from the destination (hero still at the
    # castle; ambient targets in this view are >=2 tiles away).
    hero.target_position = None
    hero.state = HeroState.IDLE
    assert hero.distance_to(*snapshot["active_target_xy"]) > 1.5 * TILE_SIZE

    clock["now"] += 17
    assert daily_life.try_daily_life(ai, hero, view) is True
    assert hero.state == HeroState.MOVING
    assert daily_life.get_ambient_snapshot(hero)["active_target_key"] == trip_key


# ---------------------------------------------------------------------------
# Part 2: observe_sync module-vs-script seeding parity (subprocess only).
# ---------------------------------------------------------------------------

_PARITY_SEED = 5
_PARITY_ARGS = ["--seconds", "8", "--heroes", "3", "--seed", str(_PARITY_SEED)]


def _child_env(seed: int) -> dict[str, str]:
    env = dict(os.environ)
    env.update({
        "SIM_SEED": str(seed),
        "DETERMINISTIC_SIM": "1",
        "PYTHONHASHSEED": "0",
        "SDL_VIDEODRIVER": "dummy",
        "SDL_AUDIODRIVER": "dummy",
    })
    return env


def _run_observe(mode: str, seed: int) -> str:
    if mode == "script":
        cmd = [sys.executable, str(PROJECT_ROOT / "tools" / "observe_sync.py"), *_PARITY_ARGS]
    else:  # module mode: argv set BEFORE import, exactly like runpy/import callers
        snippet = (
            "import sys; sys.argv = ['tools/observe_sync.py'] + "
            f"{_PARITY_ARGS!r}; "
            "import tools.observe_sync as m; raise SystemExit(m.main())"
        )
        cmd = [sys.executable, "-c", snippet]
    completed = subprocess.run(
        cmd, cwd=str(PROJECT_ROOT), env=_child_env(seed),
        capture_output=True, text=True, timeout=300,
    )
    assert completed.returncode == 0, (
        f"{mode} run failed rc={completed.returncode}\n{completed.stdout}\n{completed.stderr}"
    )
    return completed.stdout


def test_observe_sync_module_and_script_runs_are_identical() -> None:
    """WK167 Fix 2: module-mode runs must seed the AI stream from SIM_SEED,
    producing byte-identical simulation output to script-mode runs (pre-fix
    they diverged: AI stream frozen at base seed 1 = the M3 chimera)."""
    script_out = _run_observe("script", _PARITY_SEED)
    module_out = _run_observe("module", _PARITY_SEED)
    assert script_out == module_out


def test_observe_sync_import_seeds_ai_stream_before_main() -> None:
    """Importing tools.observe_sync must already have applied SIM_SEED to the
    determinism base seed (AI modules derive their streams at import time)."""
    snippet = (
        "import sys; sys.argv = ['tools/observe_sync.py', '--seed', '7']; "
        "import tools.observe_sync; "
        "from game.sim.determinism import get_sim_seed; print('BASE', get_sim_seed())"
    )
    completed = subprocess.run(
        [sys.executable, "-c", snippet], cwd=str(PROJECT_ROOT), env=_child_env(7),
        capture_output=True, text=True, timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    assert "BASE 7" in completed.stdout
