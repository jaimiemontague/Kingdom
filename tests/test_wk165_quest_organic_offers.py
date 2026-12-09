"""WK165 organic quest-chain offers from POI discovery (audit #7 / W9).

Discovering a bandit fortress / dragon cave / ancient ruins while a built
Herald's Post stands auto-OFFERS the matching story chain once per type,
through the existing SimEngine.create_quest_chain launcher seam (escrow,
duplicate guard, giver_id stamping → the "!" lights via the existing
giver.is_open sync). Digest-inert: no POIs/givers in the WK67 scenario.
"""

from __future__ import annotations

import pytest

from game.content.quest_chains import BLACKBANNERS_TOLL, RELIC_OF_THE_OLD_SHRINE
from game.entities.buildings.base import Building
from game.entities.poi import POI_DEFINITIONS, PointOfInterest
from game.entities.quest_giver import QuestGiver
from game.sim.timebase import set_sim_now_ms
from game.sim_engine import SimEngine


@pytest.fixture(autouse=True)
def _sim_time_reset():
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(0)


def _sim_with_post_and_fortress(*, with_post: bool = True, discovered: bool = True):
    sim = SimEngine()
    sim.poi_interaction_system._sim_engine = sim
    if with_post:
        post = Building(10, 10, "herald_post")
        post.is_constructed = True
        post.construction_started = True
        sim.buildings.append(post)
        sim.quest_givers.append(QuestGiver(post))
    fortress = PointOfInterest(30, 30, POI_DEFINITIONS["poi_bandit_fortress"])
    fortress.is_discovered = bool(discovered)
    sim.pois.append(fortress)
    return sim, fortress


def _run_offer_hook(sim):
    # The hook rides check_interactions (ticked by the engine each frame).
    sim.poi_interaction_system.check_interactions(
        sim.heroes or [object()], sim.pois, sim.world, sim.economy, sim.event_bus, 1 / 60
    )


def _chain_types(sim):
    return [c.chain_type for c in sim.quest_chain_system.chains]


def test_discovered_fortress_with_built_post_auto_offers_the_toll_chain_once():
    sim, _fortress = _sim_with_post_and_fortress()
    gold_before = sim.economy.player_gold

    _run_offer_hook(sim)
    assert _chain_types(sim) == [BLACKBANNERS_TOLL.chain_type]
    chain = sim.quest_chain_system.chains[0]
    assert chain.status == "offered"
    assert chain.facts["giver_id"] == sim.quest_givers[0].giver_id
    assert sim.quest_givers[0].is_open is True, "'!' lights via the launcher seam"
    assert sim.economy.player_gold == gold_before - BLACKBANNERS_TOLL.launch_escrow_gold

    # Once per type: re-running the hook never spams a second offer.
    _run_offer_hook(sim)
    _run_offer_hook(sim)
    assert _chain_types(sim) == [BLACKBANNERS_TOLL.chain_type]


def test_undiscovered_fortress_or_missing_post_offers_nothing():
    sim, _ = _sim_with_post_and_fortress(discovered=False)
    _run_offer_hook(sim)
    assert _chain_types(sim) == []

    sim2, _ = _sim_with_post_and_fortress(with_post=False)
    _run_offer_hook(sim2)
    assert _chain_types(sim2) == []


def test_broke_treasury_defers_the_organic_offer_and_retries_after_a_minute():
    sim, _ = _sim_with_post_and_fortress()
    sim.economy.player_gold = BLACKBANNERS_TOLL.launch_escrow_gold - 1

    set_sim_now_ms(10_000)
    _run_offer_hook(sim)
    assert _chain_types(sim) == []

    # Still within the retry gate: no attempt even after gold arrives.
    sim.economy.player_gold = 1_000
    set_sim_now_ms(10_000 + 30_000)
    _run_offer_hook(sim)
    assert _chain_types(sim) == []

    # After the retry window the offer lands.
    set_sim_now_ms(10_000 + 60_001)
    _run_offer_hook(sim)
    assert _chain_types(sim) == [BLACKBANNERS_TOLL.chain_type]


def test_discovered_ruins_offer_the_relic_chain_via_the_same_hook():
    sim = SimEngine()
    sim.poi_interaction_system._sim_engine = sim
    post = Building(10, 10, "herald_post")
    post.is_constructed = True
    post.construction_started = True
    sim.buildings.append(post)
    sim.quest_givers.append(QuestGiver(post))
    ruins = PointOfInterest(28, 28, POI_DEFINITIONS["poi_ancient_ruins"])
    ruins.is_discovered = True
    sim.pois.append(ruins)

    _run_offer_hook(sim)
    assert _chain_types(sim) == [RELIC_OF_THE_OLD_SHRINE.chain_type]
    assert sim.quest_chain_system.chains[0].status == "offered"
