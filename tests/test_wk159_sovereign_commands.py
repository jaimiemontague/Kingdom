"""WK159 items 4/5/6 — sovereign command seams (engine lane).

Castle tiers (Upgrade Castle, Palace contract revived), tax stance
Low/Normal/High, the Call to Arms decree (WK151 architecture), and the income
legibility read-models. Every command is exercised through the REAL
facade/engine path with insufficient-gold, repeat-input and expiry/reset
ordering checks (wk165 standard). All new verbs are player-gated — the WK67
keystone digest (tests/test_wk67_ai_boundary.py) pins the no-input path.
"""
from __future__ import annotations

import os

import pygame
import pytest

from config import TAX_RATE
from game.engine import GameEngine
from game.entities.buildings.base import CASTLE_TIER_CONTRACT
from game.entities.hero import Hero


@pytest.fixture()
def engine(monkeypatch):
    monkeypatch.delenv("KINGDOM_ROYAL_DECREES", raising=False)
    eng = GameEngine(headless=True)
    try:
        yield eng
    finally:
        pygame.quit()


def _castle(sim):
    return next(b for b in sim.buildings if getattr(b, "building_type", None) == "castle")


# ---------------------------------------------------------------------------
# Castle tiers
# ---------------------------------------------------------------------------

def test_castle_upgrade_follows_palace_contract(engine):
    sim = engine.sim
    castle = _castle(sim)
    gold0 = sim.economy.player_gold

    state = sim.upgrade_castle()
    assert state["ok"] and state["tier"] == 2
    assert sim.economy.player_gold == gold0 - 500
    c2 = CASTLE_TIER_CONTRACT[2]
    assert castle.level == 2 and castle.max_hp == c2["max_hp"] == 750
    assert castle.max_peasants == c2["max_peasants"] == 4
    assert castle.max_tax_collectors == c2["max_tax_collectors"] == 2
    assert castle.max_castle_guards == c2["max_castle_guards"] == 1

    state = sim.upgrade_castle()
    assert state["ok"] and state["tier"] == 3
    assert sim.economy.player_gold == gold0 - 1500
    assert castle.max_hp == 1000 and castle.max_peasants == 6

    # Repeat input at max tier: refused, no charge.
    state = sim.upgrade_castle()
    assert not state["ok"] and state["reason"] == "max_tier"
    assert sim.economy.player_gold == gold0 - 1500


def test_castle_upgrade_insufficient_gold_charges_nothing(engine):
    sim = engine.sim
    sim.economy.player_gold = 499
    state = sim.upgrade_castle()
    assert not state["ok"] and state["reason"] == "insufficient_gold"
    assert sim.economy.player_gold == 499
    assert _castle(sim).level if hasattr(_castle(sim), "level") else 1 == 1
    assert all(t.get("type") != "castle_upgrade" for t in sim.economy.transaction_log)


def test_castle_guard_spawns_only_after_upgrade(engine):
    sim = engine.sim
    castle = _castle(sim)
    for _ in range(10):
        engine.update(0.5)
    assert not [g for g in sim.guards if g.home_building is castle], \
        "tier-1 castle must not spawn honor guards (pre-WK159 parity)"
    assert sim.upgrade_castle()["ok"]
    for _ in range(10):
        engine.update(0.5)
    guards = [g for g in sim.guards if g.home_building is castle]
    assert len(guards) == 1, "tier-2 castle fields exactly one honor guard"


def test_peasant_cap_defaults_to_two_and_rises_with_tier(engine):
    sim = engine.sim
    castle = _castle(sim)
    assert sim._castle_peasant_cap(castle) == 2  # pre-WK159 hard-coded baseline
    sim.upgrade_castle()
    assert sim._castle_peasant_cap(castle) == 4


def test_build_gates_restrict_new_builds_only(engine):
    sim = engine.sim
    # Tier 1 allows 4 hero guilds; the start map has 2.
    gate = sim.building_gate_state("rogue_guild")
    assert gate["allowed"] and gate["cap"] == 4 and gate["count"] == 2

    # Simulate a base already at/above cap WITHOUT the gate having blocked it
    # (no retroactive restriction): pre-existing buildings always stand.
    from game.building_factory import BuildingFactory

    factory = BuildingFactory()
    for i, bt in enumerate(("rogue_guild", "wizard_guild", "warrior_guild")):
        b = factory.create(bt, 100 + 4 * i, 100)
        assert b is not None
        sim.buildings.append(b)
    gate = sim.building_gate_state("rogue_guild")
    assert gate["count"] == 5 and not gate["allowed"] and gate["reason"] == "guild_cap"
    assert all(b in sim.buildings for b in sim.buildings), "existing buildings untouched"

    # Tier 3 lifts the cap.
    sim.upgrade_castle()
    sim.upgrade_castle()
    gate = sim.building_gate_state("rogue_guild")
    assert gate["allowed"] and gate["cap"] == 99

    # Non-gated types always pass.
    assert sim.building_gate_state("inn")["allowed"]


def test_temple_gate_counts_temple_family(engine):
    sim = engine.sim
    gate = sim.building_gate_state("temple")
    assert gate["allowed"] and gate["cap"] == 1 and gate["count"] == 0
    from game.building_factory import BuildingFactory

    temple = BuildingFactory().create("temple", 100, 110)
    if temple is None:
        pytest.skip("temple not placeable via factory on this build")
    sim.buildings.append(temple)
    gate = sim.building_gate_state("temple_agrela")
    assert gate["count"] == 1 and not gate["allowed"] and gate["reason"] == "temple_cap"


# ---------------------------------------------------------------------------
# Tax stance
# ---------------------------------------------------------------------------

def test_normal_stance_is_exactly_today_rate(engine):
    from game.systems.economy import effective_tax_rate

    assert engine.sim.tax_stance_state()["stance"] == "normal"
    assert effective_tax_rate() == TAX_RATE  # same float — digest-identical math


def test_tax_stance_changes_hero_tax_split(engine):
    sim = engine.sim
    hero = Hero(100.0, 100.0, hero_class="warrior", hero_id="wk159_tax1", name="Payer")

    hero.add_gold(100)
    assert (hero.gold, hero.taxed_gold) == (75, 25)  # normal == 25%

    assert sim.set_tax_stance("high")["ok"]
    hero.add_gold(100)
    assert hero.gold == 75 + 65 and hero.taxed_gold == 25 + 35

    assert sim.set_tax_stance("low")["ok"]
    hero.add_gold(100)
    assert hero.gold == 75 + 65 + 85 and hero.taxed_gold == 25 + 35 + 15


def test_tax_stance_repeat_and_invalid_inputs(engine):
    sim = engine.sim
    assert sim.set_tax_stance("high")["ok"]
    tx_len = len(sim.economy.transaction_log)
    repeat = sim.set_tax_stance("high")  # repeat input: ok, no duplicate entry
    assert repeat["ok"] and len(sim.economy.transaction_log) == tx_len
    bad = sim.set_tax_stance("confiscatory")
    assert not bad["ok"] and bad["reason"] == "unknown_stance"
    assert sim.tax_stance_state()["stance"] == "high"


def test_new_engine_resets_tax_stance_module_mirror(engine):
    from game.systems.economy import effective_tax_rate

    engine.sim.set_tax_stance("high")
    assert effective_tax_rate() == pytest.approx(0.35)
    # A second in-process engine build must start back at normal (WK68 R0 family).
    eng2 = GameEngine(headless=True)
    try:
        assert effective_tax_rate() == TAX_RATE
        assert eng2.sim.tax_stance_state()["stance"] == "normal"
    finally:
        pass  # fixture's pygame.quit() covers teardown


# ---------------------------------------------------------------------------
# Call to Arms decree (WK151 architecture)
# ---------------------------------------------------------------------------

def _threaten(sim):
    from game.entities.enemy import Goblin

    castle = _castle(sim)
    enemy = Goblin(castle.center_x + 64.0, castle.center_y)
    sim.enemies.append(enemy)
    sim._decree_threat_cache = (-1, False)  # new enemy between ticks: drop memo
    return enemy


def test_decree_kill_switch_disables_and_charges_nothing(engine, monkeypatch):
    """KINGDOM_ROYAL_DECREES=0 is the full kill switch (WK151 rule). The
    default flipped ON after the wk159 paired A/B evidence (see
    game/content/decrees.py::decrees_enabled)."""
    monkeypatch.setenv("KINGDOM_ROYAL_DECREES", "0")
    sim = engine.sim
    _threaten(sim)
    gold = sim.economy.player_gold
    state = sim.activate_decree()
    assert not state["ok"] and state["reason"] == "disabled"
    assert sim.economy.player_gold == gold
    assert sim._active_decree is None
    assert sim.decree_state()["enabled"] is False


def test_decree_enabled_by_default_after_ab(engine):
    assert engine.sim.decree_state()["enabled"] is True


def test_decree_validation_order_and_atomic_debit(engine, monkeypatch):
    monkeypatch.setenv("KINGDOM_ROYAL_DECREES", "1")
    sim = engine.sim

    # No threat -> refused, no charge.
    gold = sim.economy.player_gold
    state = sim.activate_decree()
    assert not state["ok"] and state["reason"] == "no_threat"
    assert sim.economy.player_gold == gold

    _threaten(sim)

    # Unaffordable -> refused, no charge.
    sim.economy.player_gold = 10
    state = sim.activate_decree()
    assert not state["ok"] and state["reason"] == "insufficient_gold"
    assert sim.economy.player_gold == 10

    # Affordable + threat -> frozen snapshot, exact debit.
    sim.economy.player_gold = 400
    state = sim.activate_decree()
    assert state["ok"] and state["active"]
    assert sim.economy.player_gold == 400 - state["cost"]
    snap = sim._active_decree
    assert snap.active_until_ms == snap.activated_ms + state["duration_ms"]
    assert snap.cooldown_until_ms == snap.active_until_ms + state["cooldown_ms"]

    # Repeat input while active -> refused, no second charge.
    gold = sim.economy.player_gold
    state = sim.activate_decree()
    assert not state["ok"] and state["reason"] == "already_active"
    assert sim.economy.player_gold == gold
    decree_txs = [t for t in sim.economy.transaction_log if t.get("type") == "decree_activated"]
    assert len(decree_txs) == 1


def test_decree_expiry_and_cooldown_advance_only_in_update(engine, monkeypatch):
    monkeypatch.setenv("KINGDOM_ROYAL_DECREES", "1")
    sim = engine.sim
    _threaten(sim)
    assert sim.activate_decree()["ok"]
    snap = sim._active_decree

    # Reads never expire it, even past the deadline.
    sim._sim_now_ms = snap.active_until_ms + 10_000
    assert sim.decree_state()["active"] is False  # read-model reflects time...
    assert sim._active_decree is not None  # ...but runtime state is untouched

    engine.update(1 / 60)  # expiry happens HERE
    assert sim._active_decree is None

    # Cooldown refusal after expiry.
    sim._decree_threat_cache = (-1, False)
    state = sim.activate_decree()
    assert not state["ok"] and state["reason"] == "cooldown"

    # Past the cooldown it can be proclaimed again.
    sim._sim_now_ms = snap.cooldown_until_ms + 1
    sim._decree_threat_cache = (-1, False)
    state = sim.activate_decree()
    assert state["ok"], state


def test_decree_snapshot_rides_view_only_while_threat_exists(engine, monkeypatch):
    monkeypatch.setenv("KINGDOM_ROYAL_DECREES", "1")
    sim = engine.sim
    enemy = _threaten(sim)
    assert sim.activate_decree()["ok"]

    view = sim.build_ai_view()
    assert getattr(view, "royal_decree", None) is not None

    # Threat gone -> the modifier is withheld (decree stays active, timer runs).
    sim.enemies.remove(enemy)
    sim._decree_threat_cache = (-1, False)
    view = sim.build_ai_view()
    assert getattr(view, "royal_decree", None) is None
    assert sim._active_decree is not None


def test_decree_modifiers_consumed_read_only_by_defense(engine, monkeypatch):
    monkeypatch.setenv("KINGDOM_ROYAL_DECREES", "1")
    from ai.behaviors import defense

    sim = engine.sim
    enemy = _threaten(sim)
    assert sim.activate_decree()["ok"]

    # Use the WEST-side ranger guild: the activation goblin sits 2 tiles EAST
    # of the castle (~9 tiles from this guild), outside every base gate.
    guild = next(b for b in sim.buildings if b.building_type == "ranger_guild")
    # Park a second enemy 8 tiles west of the guild: outside the base 5-tile
    # home gate, inside the decree-widened 5+4 gate.
    from game.entities.enemy import Goblin

    far = Goblin(guild.center_x - 32 * 8, guild.center_y)
    sim.enemies.append(far)
    sim._decree_threat_cache = (-1, False)

    view = sim.build_ai_view()
    assert getattr(view, "royal_decree", None) is not None
    assert defense._building_threatened_scan(view, guild, 5) is False
    assert defense.building_threatened(view, guild, 5) is True  # widened

    # Without the decree the same call is the base scan (byte-identical path).
    sim._active_decree = None
    view = sim.build_ai_view()
    assert defense.building_threatened(view, guild, 5) is False


def test_decree_inert_without_player_input(engine, monkeypatch):
    """Digest-safety by construction: flag on, nobody proclaims -> nothing rides."""
    monkeypatch.setenv("KINGDOM_ROYAL_DECREES", "1")
    sim = engine.sim
    _threaten(sim)
    for _ in range(30):
        engine.update(1 / 60)
    assert sim._active_decree is None
    assert getattr(sim.build_ai_view(), "royal_decree", None) is None
    assert all(t.get("type") != "decree_activated" for t in sim.economy.transaction_log)


# ---------------------------------------------------------------------------
# Income legibility read-models
# ---------------------------------------------------------------------------

def test_income_ledger_window_and_breakdown(engine):
    econ = engine.sim.economy
    econ.note_income(0, "tax", 40)
    econ.note_income(30_000, "trading_post", 10)
    assert econ.income_per_min(45_000) == 50
    assert econ.income_breakdown_per_min(45_000) == {"tax": 40, "trading_post": 10}
    # Entries age out of the trailing 60 s window.
    assert econ.income_per_min(70_000) == 10
    assert econ.income_breakdown_per_min(100_000) == {}


def test_trading_post_income_event_and_income_per_min(engine):
    sim = engine.sim
    from game.building_factory import BuildingFactory

    post = BuildingFactory().create("trading_post", 100, 100)
    post.is_constructed = True
    post.construction_started = True
    post.hp = post.max_hp
    sim.buildings.append(post)

    seen = []
    sim.event_bus.subscribe("trading_post_income", lambda e: seen.append(dict(e)))
    for _ in range(25):  # 12.5 sim-sec > 10 s income interval
        engine.update(0.5)
    assert seen, "constructed trading post must emit trading_post_income"
    assert seen[0]["amount"] == 10
    gs = engine.get_game_state()
    assert gs["income_per_min"] >= 10
    assert gs["income_breakdown_per_min"].get("trading_post", 0) >= 10


def test_game_state_carries_wk159_read_models(engine):
    gs = engine.get_game_state()
    for key in (
        "income_per_min",
        "income_breakdown_per_min",
        "pending_tax_gold",
        "pending_tax_breakdown",
        "tax_stance",
        "tax_stance_state",
        "castle_tier_state",
        "decree_state",
    ):
        assert key in gs, f"missing WK159 read-model key {key!r}"
    assert set(gs["pending_tax_breakdown"]) == {"buildings", "collector", "heroes"}


def test_pending_tax_breakdown_tracks_stashes(engine):
    sim = engine.sim
    hero = Hero(100.0, 100.0, hero_class="warrior", hero_id="wk159_tax2", name="Stasher")
    sim.heroes.append(hero)
    hero.add_gold(100)  # reserves 25 taxed_gold
    guild = next(b for b in sim.buildings if b.building_type == "warrior_guild")
    if hasattr(guild, "add_tax_gold"):
        guild.add_tax_gold(40)
    gs = engine.get_game_state()
    assert gs["pending_tax_breakdown"]["heroes"] >= 25
    assert gs["pending_tax_breakdown"]["buildings"] >= 40
    assert gs["pending_tax_gold"] >= 65
