"""WK159 items 2/3 — typed bounties + lifecycle (engine lane).

Covers the wk165 exactly-once settlement standard for every new command:
insufficient-gold, stale-target, repeat-input (duplicate), and
expiry/completion/reset ordering. All through the REAL command path
(``SimEngine.place_player_bounty`` / ``SimEngine.update``), headless.

Style mirrors tests/test_wk67_ai_boundary.py: ``GameEngine(headless=True)``
with ``pygame.quit()`` in a finally.
"""
from __future__ import annotations

import pygame
import pytest

from config import (
    BOUNTY_EXPIRY_REFUND_FRACTION,
    BOUNTY_VISIBLE_TILE_PAYOUT_FRACTION,
    LAIR_BOUNTY_COST,
    TILE_SIZE,
)
from game.engine import GameEngine
from game.entities.hero import Hero
from game.types import BountyType
from game.world import Visibility


@pytest.fixture()
def engine():
    eng = GameEngine(headless=True)
    try:
        yield eng
    finally:
        pygame.quit()


def _castle(sim):
    return next(b for b in sim.buildings if getattr(b, "building_type", None) == "castle")


def _reveal(sim, wx: float, wy: float, state=Visibility.SEEN):
    gx, gy = sim.world.world_to_grid(wx, wy)
    sim.world.visibility[gy][gx] = state


def _events_of(bus_log: list, event_type: str) -> list:
    return [e for e in bus_log if e.get("type") == event_type]


def _tap_events(sim) -> list:
    log: list = []
    original_emit = sim.event_bus.emit

    def tap(event):
        if isinstance(event, dict):
            log.append(dict(event))
        return original_emit(event)

    # NOTE: emit_batch delegates to emit (events.py:211) — wrapping emit alone
    # sees every event exactly once.
    sim.event_bus.emit = tap
    return log


# ---------------------------------------------------------------------------
# Typed targeting through the real command
# ---------------------------------------------------------------------------

def test_undiscovered_lair_resolves_to_explore(engine):
    sim = engine.sim
    lair = sim.lair_system.lairs[0]
    resolved = sim.resolve_typed_bounty_target(lair.center_x, lair.center_y)
    assert resolved["kind"] == BountyType.EXPLORE.value


def test_discovered_lair_places_attack_lair_at_tier_scaled_cost(engine):
    sim = engine.sim
    lair = sim.lair_system.lairs[0]
    _reveal(sim, lair.center_x, lair.center_y)
    resolved = sim.resolve_typed_bounty_target(lair.center_x, lair.center_y)
    assert resolved["kind"] == BountyType.ATTACK_LAIR.value
    expected_cost = int(LAIR_BOUNTY_COST) * max(1, int(lair.threat_level))
    assert resolved["cost"] == expected_cost

    gold_before = sim.economy.player_gold
    state = sim.place_player_bounty(lair.center_x, lair.center_y, reward=25)
    assert state["ok"] and state["kind"] == BountyType.ATTACK_LAIR.value
    assert state["cost"] == expected_cost
    assert sim.economy.player_gold == gold_before - expected_cost
    placed = sim.bounty_system.get_unclaimed_bounties()[-1]
    assert placed.target is lair and placed.escrowed


def test_tier2_lair_costs_double(engine):
    sim = engine.sim
    lair = next((l for l in sim.lair_system.lairs if int(l.threat_level) >= 2), None)
    if lair is None:
        pytest.skip("no tier-2 lair on this seed's map")
    _reveal(sim, lair.center_x, lair.center_y)
    resolved = sim.resolve_typed_bounty_target(lair.center_x, lair.center_y)
    assert resolved["cost"] == int(LAIR_BOUNTY_COST) * int(lair.threat_level)


def test_duplicate_target_refused_without_charge(engine):
    sim = engine.sim
    lair = sim.lair_system.lairs[0]
    _reveal(sim, lair.center_x, lair.center_y)
    assert sim.place_player_bounty(lair.center_x, lair.center_y, reward=25)["ok"]
    gold = sim.economy.player_gold
    repeat = sim.place_player_bounty(lair.center_x, lair.center_y, reward=25)
    assert not repeat["ok"] and repeat["reason"] == "duplicate_bounty"
    assert sim.economy.player_gold == gold  # no charge


def test_insufficient_gold_charges_nothing(engine):
    sim = engine.sim
    sim.economy.player_gold = 5
    state = sim.place_player_bounty(100.0, 100.0, reward=150)
    assert not state["ok"] and state["reason"] == "insufficient_gold"
    assert sim.economy.player_gold == 5
    assert sim.bounty_system.get_unclaimed_bounties() == []


def test_stale_expectation_refused_without_charge(engine):
    sim = engine.sim
    gold = sim.economy.player_gold
    state = sim.place_player_bounty(
        100.0, 100.0, reward=25, expected_kind=BountyType.ATTACK_LAIR.value
    )
    assert not state["ok"] and state["reason"] == "stale_target"
    assert sim.economy.player_gold == gold


def test_destroyed_lair_between_preview_and_click_is_stale(engine):
    sim = engine.sim
    lair = sim.lair_system.lairs[0]
    _reveal(sim, lair.center_x, lair.center_y)
    preview = sim.resolve_typed_bounty_target(lair.center_x, lair.center_y)
    assert preview["kind"] == BountyType.ATTACK_LAIR.value
    lair.hp = 0  # dies before the click lands
    gold = sim.economy.player_gold
    state = sim.place_player_bounty(
        lair.center_x,
        lair.center_y,
        reward=25,
        expected_kind=preview["kind"],
        expected_target_id=preview["target_id"],
    )
    assert not state["ok"] and state["reason"] == "stale_target"
    assert sim.economy.player_gold == gold


def test_own_threatened_building_places_defend_bounty(engine):
    sim = engine.sim
    from game.entities.enemy import Goblin

    guild = next(b for b in sim.buildings if b.building_type == "warrior_guild")
    assert (
        sim.resolve_typed_bounty_target(guild.center_x, guild.center_y)["kind"]
        == BountyType.EXPLORE.value
    ), "safe own building must stay a plain explore drop"
    sim.enemies.append(Goblin(guild.center_x + 2 * TILE_SIZE, guild.center_y))
    resolved = sim.resolve_typed_bounty_target(guild.center_x, guild.center_y)
    assert resolved["kind"] == BountyType.DEFEND_BUILDING.value and resolved["eligible"]
    state = sim.place_player_bounty(
        guild.center_x, guild.center_y, reward=60,
        expected_kind=resolved["kind"], expected_target_id=resolved["target_id"],
    )
    assert state["ok"] and state["cost"] == 60
    placed = sim.bounty_system.get_unclaimed_bounties()[-1]
    assert placed.bounty_type == BountyType.DEFEND_BUILDING.value
    assert placed.target is guild


# ---------------------------------------------------------------------------
# Lifecycle: expiry 50% refund, exactly-once, ordering
# ---------------------------------------------------------------------------

def test_expiry_refunds_half_exactly_once(engine):
    sim = engine.sim
    events = _tap_events(sim)
    state = sim.place_player_bounty(100.0, 100.0, reward=60)
    assert state["ok"]
    bounty = sim.bounty_system.get_unclaimed_bounties()[-1]
    gold_after_place = sim.economy.player_gold

    bounty.expires_at_ms = sim._sim_now_ms + 100  # pull the deadline close
    engine.update(0.2)  # crosses the deadline
    expected_refund = int(60 * float(BOUNTY_EXPIRY_REFUND_FRACTION))
    assert sim.economy.player_gold == gold_after_place + expected_refund
    assert bounty.settled and bounty.settle_outcome == "expired"
    assert len(_events_of(events, "bounty_expired")) == 1
    refund_txs = [t for t in sim.economy.transaction_log if t.get("type") == "bounty_refund"]
    assert len(refund_txs) == 1 and refund_txs[0]["amount"] == expected_refund

    # Repeat ticks can never double-settle (bounty is culled; latch holds).
    for _ in range(5):
        engine.update(0.2)
    assert sim.economy.player_gold == gold_after_place + expected_refund
    assert len(_events_of(events, "bounty_expired")) == 1
    assert bounty not in sim.bounty_system.bounties


def test_claim_beats_expiry_on_the_same_tick(engine):
    sim = engine.sim
    hero = Hero(100.0, 100.0, hero_class="warrior", hero_id="wk159_h1", name="Claimer")
    sim.heroes.append(hero)
    state = sim.place_player_bounty(hero.x + 4.0, hero.y, reward=60)
    assert state["ok"] and state["kind"] == BountyType.EXPLORE.value
    bounty = sim.bounty_system.get_unclaimed_bounties()[-1]
    bounty.expires_at_ms = sim._sim_now_ms + 1  # due the very next tick
    gold_before = sim.economy.player_gold
    engine.update(0.1)
    # check_claims runs before the lifecycle pass: the standing hero claims.
    assert bounty.settle_outcome == "claimed" and bounty.claimed_by == hero.name
    # No expiry refund on top of the claim (exactly-once).
    assert all(t.get("type") != "bounty_refund" or t.get("kind") == "bounty_visible_tile"
               for t in sim.economy.transaction_log)
    assert sim.economy.player_gold >= gold_before  # never double-debited


def test_expired_bounty_cannot_be_claimed_later(engine):
    sim = engine.sim
    state = sim.place_player_bounty(100.0, 100.0, reward=60)
    bounty = sim.bounty_system.get_unclaimed_bounties()[-1]
    bounty.expires_at_ms = sim._sim_now_ms + 1
    engine.update(0.1)
    assert bounty.settle_outcome == "expired"
    hero = Hero(bounty.x, bounty.y, hero_class="warrior", hero_id="wk159_h2", name="Late")
    assert bounty.claim(hero) is False
    assert hero.gold == 0 and hero.taxed_gold == 0


def test_unfunded_bounty_never_refunds(engine):
    sim = engine.sim
    bounty = sim.bounty_system.place_bounty(
        100.0, 100.0, 60, BountyType.EXPLORE.value, escrowed=False,
        expires_at_ms=sim._sim_now_ms + 1,
    )
    gold = sim.economy.player_gold
    engine.update(0.1)
    assert bounty.settled and bounty.settle_outcome == "expired"
    assert sim.economy.player_gold == gold
    assert all(t.get("type") != "bounty_refund" for t in sim.economy.transaction_log)


# ---------------------------------------------------------------------------
# Explore visible-tile payout rule
# ---------------------------------------------------------------------------

def test_explore_on_visible_tile_pays_fraction_and_refunds_rest(engine):
    sim = engine.sim
    castle = _castle(sim)
    wx, wy = castle.center_x + 3 * TILE_SIZE, castle.center_y
    assert sim._tile_currently_visible(wx, wy)
    state = sim.place_player_bounty(wx, wy, reward=60)
    assert state["ok"]
    bounty = sim.bounty_system.get_unclaimed_bounties()[-1]
    assert bounty.placed_tile_visible is True

    hero = Hero(wx, wy, hero_class="warrior", hero_id="wk159_h3", name="Loiterer")
    sim.heroes.append(hero)
    gold_before = sim.economy.player_gold
    engine.update(0.1)
    payout = int(60 * float(BOUNTY_VISIBLE_TILE_PAYOUT_FRACTION))
    gross = hero.gold + hero.taxed_gold
    assert gross == payout, f"visible-tile claim must pay {payout}, hero got {gross}"
    assert sim.economy.player_gold == gold_before + (60 - payout)


def test_explore_on_dark_tile_pays_full(engine):
    sim = engine.sim
    state = sim.place_player_bounty(80.0, 80.0, reward=60)  # far corner: unseen
    assert state["ok"]
    bounty = sim.bounty_system.get_unclaimed_bounties()[-1]
    assert bounty.placed_tile_visible is False
    hero = Hero(80.0, 80.0, hero_class="warrior", hero_id="wk159_h4", name="Scout")
    sim.heroes.append(hero)
    engine.update(0.1)
    assert hero.gold + hero.taxed_gold == 60


def test_legacy_placement_without_visibility_capture_pays_full(engine):
    sim = engine.sim
    bounty = sim.bounty_system.place_bounty(100.0, 100.0, 60, BountyType.EXPLORE.value)
    assert bounty.placed_tile_visible is None
    hero = Hero(100.0, 100.0, hero_class="warrior", hero_id="wk159_h5", name="Legacy")
    assert bounty.claim(hero)
    assert hero.gold + hero.taxed_gold == 60


# ---------------------------------------------------------------------------
# Assigned-hero claim preference
# ---------------------------------------------------------------------------

def test_assigned_hero_wins_simultaneous_claim(engine):
    sim = engine.sim
    first = Hero(100.0, 100.0, hero_class="warrior", hero_id="wk159_h6", name="First")
    assigned = Hero(100.0, 104.0, hero_class="rogue", hero_id="wk159_h7", name="Assigned")
    sim.heroes.extend([first, assigned])
    bounty = sim.bounty_system.place_bounty(102.0, 102.0, 60, BountyType.EXPLORE.value)
    bounty.assign(assigned.name)
    claimed = sim.bounty_system.check_claims(sim.heroes)
    assert claimed and claimed[0][1] is assigned, "assigned hero must take precedence"


# ---------------------------------------------------------------------------
# defend_building settlement ordering
# ---------------------------------------------------------------------------

def _place_defend(sim, guild):
    from game.entities.enemy import Goblin

    enemy = Goblin(guild.center_x + 2 * TILE_SIZE, guild.center_y)
    sim.enemies.append(enemy)
    resolved = sim.resolve_typed_bounty_target(guild.center_x, guild.center_y)
    state = sim.place_player_bounty(
        guild.center_x, guild.center_y, reward=60,
        expected_kind=resolved["kind"], expected_target_id=resolved["target_id"],
    )
    assert state["ok"]
    return enemy, sim.bounty_system.get_unclaimed_bounties()[-1]


def test_defend_settles_to_nearby_hero_after_threat_clears(engine):
    sim = engine.sim
    guild = next(b for b in sim.buildings if b.building_type == "warrior_guild")
    enemy, bounty = _place_defend(sim, guild)
    defender = Hero(guild.center_x + TILE_SIZE, guild.center_y,
                    hero_class="warrior", hero_id="wk159_h8", name="Defender")
    sim.heroes.append(defender)
    sim.enemies.remove(enemy)  # threat ends
    for _ in range(40):  # > 3 s under-attack window + 5 s grace
        engine.update(0.5)
    assert bounty.settle_outcome == "claimed" and bounty.claimed_by == defender.name
    assert defender.gold + defender.taxed_gold == 60


def test_defend_refunds_half_when_no_hero_present(engine):
    sim = engine.sim
    guild = next(b for b in sim.buildings if b.building_type == "ranger_guild")
    enemy, bounty = _place_defend(sim, guild)
    gold_after_place = sim.economy.player_gold
    sim.enemies.remove(enemy)
    for _ in range(40):
        engine.update(0.5)
    assert bounty.settle_outcome == "refunded"
    # Exactly one 50% refund in the ledger (background faucets — e.g. a small
    # tax delivery — may also credit the treasury during the 20 sim-sec run,
    # so assert the refund transaction, not a strict gold total).
    refunds = [t for t in sim.economy.transaction_log if t.get("type") == "bounty_refund"]
    assert len(refunds) == 1 and refunds[0]["amount"] == 30
    assert sim.economy.player_gold >= gold_after_place + 30


def test_defend_forfeits_when_target_destroyed(engine):
    sim = engine.sim
    guild = next(b for b in sim.buildings if b.building_type == "warrior_guild")
    enemy, bounty = _place_defend(sim, guild)
    gold_after_place = sim.economy.player_gold
    guild.hp = 0  # defense failed
    engine.update(0.5)
    assert bounty.settle_outcome == "forfeited"
    assert sim.economy.player_gold == gold_after_place  # no refund on failure
    assert all(t.get("type") != "bounty_refund" for t in sim.economy.transaction_log)
