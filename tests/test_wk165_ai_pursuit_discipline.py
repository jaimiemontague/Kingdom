"""WK165 r1_06 — quest-chain assignment discipline + deterministic pursuit.

Audit items covered (``.cursor/plans/kingdom2_audits/quest_audit_20261209.md``):

* P1-5 (one chain hijacks every hero): ``select_focus_quest_chain`` returns an
  ACTIVE chain only to its assigned hero; an OFFERED chain fires at most ONE
  bounded accept-decision for the nearest eligible candidate; the offered
  accept decision ranks BELOW post-combat-injured/shopping; the deterministic
  fallback branch is assignment-aware (no more ``quest_chains[0]``).
* W9 / audit #3 (deterministic pursuit): an assigned, healthy chain hero gets
  ``continue_phase`` toward the live phase target with NO async model
  round-trip (``source="system"``); the model keeps the real decision points
  (resupply offered when potions are out).
* P2-15 (stale-decision race): async llm/mock replies carry a request stamp
  (moment type + sim-time); replies older than the moment's validity window
  are dropped loudly; a reply to a NON-quest_offer moment is never consumed
  as a quest verdict; stamp-less calls keep the legacy contract.

No QuestChainSystem.update() is driven here (Agent 05 owns that file and is
editing it in parallel this sprint); chains are boundary snapshots, the same
shape the wk141/wk143 policy pins use.
"""

from __future__ import annotations

import json
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from ai.basic_ai import BasicAI
from ai.behaviors.llm_bridge import apply_llm_decision, request_llm_decision
from ai.decision_moments import (
    DecisionMomentType,
    determine_decision_moment,
    moment_quest_chain,
    moment_validity_window_ms,
)
from ai.prompt_templates import get_fallback_decision
from ai.quest_chain_context import select_focus_quest_chain
from config import TILE_SIZE
from game.content.quest_chains import get_chain_def
from game.entities.hero import Hero, HeroState
from game.sim.timebase import set_sim_now_ms

NOW_MS = 2_000_000
_BB_REWARD = int(get_chain_def("blackbanners_toll").reward_profile.gold)


@pytest.fixture(autouse=True)
def _sim_clock():
    set_sim_now_ms(NOW_MS)
    yield
    set_sim_now_ms(0)


def _hero(hero_id: str, name: str, x: float = 128.0, y: float = 96.0) -> Hero:
    hero = Hero(float(x), float(y), hero_class="warrior", hero_id=hero_id, name=name)
    hero.state = HeroState.IDLE
    hero.intent = "idle"
    hero.hp = int(hero.max_hp)
    hero.potions = 2
    hero.gold = 120
    hero.weapon = None
    hero.armor = None
    hero.accessory = None
    hero.backpack = []
    hero.personality = "balanced and reliable"
    return hero


def _chain(
    status: str = "active",
    assigned: str | None = None,
    *,
    chain_id: int = 9,
    pos: tuple[float, float] | None = (448.0, 224.0),
):
    return SimpleNamespace(
        chain_id=chain_id,
        chain_type="blackbanners_toll",
        name="Blackbanner's Toll",
        status=status,
        assigned_hero_id=assigned,
        current_phase_id="intercept_toll_taker",
        current_phase_title="Intercept the Toll-Taker",
        current_objective_type="intercept_toll_taker",
        target_id="elite_blackbanner_toll_taker",
        target_name="Toll-Taker",
        target_position=pos,
        phases=(),
        history=(),
    )


def _game_state(heroes: list, chains: tuple = (), buildings: tuple = ()):
    return {
        "world": None,
        "buildings": list(buildings),
        "enemies": [],
        "heroes": list(heroes),
        "bounties": [],
        "pois": [],
        "castle": None,
        "quest_chains": list(chains),
    }


def _view(game_state: dict):
    return SimpleNamespace(
        **{k: v for k, v in game_state.items() if k != "quest_chains"},
        quest_chains=tuple(game_state.get("quest_chains") or ()),
        player_gold=0,
        wave=0,
        commands=None,
    )


class _FakeBrain:
    provider_name = "mock"

    def __init__(self):
        self.requests: list = []
        self.popped = 0
        self.responses: dict = {}

    def get_decision(self, key):
        self.popped += 1
        return self.responses.pop(key, None)

    def request_decision(self, key, context):
        self.requests.append((key, context))


# ---------------------------------------------------------------------------
# P1-5: assignment discipline — focus + moment
# ---------------------------------------------------------------------------

def test_active_chain_focuses_only_its_assigned_hero():
    assigned = _hero("h_assigned", "Astra")
    bystander = _hero("h_bystander", "Borin", x=600.0, y=600.0)
    chains = (_chain("active", "h_assigned"),)
    gs = _game_state([assigned, bystander], chains)

    own = select_focus_quest_chain(assigned, chains)
    assert own is not None and own["chain_id"] == 9

    # The old "any active chain" fallthrough is gone: no focus, no moment.
    assert select_focus_quest_chain(bystander, chains) is None
    assert moment_quest_chain(bystander, gs, now_ms=NOW_MS) is None

    m = moment_quest_chain(assigned, gs, now_ms=NOW_MS)
    assert m is not None and m.moment_type == DecisionMomentType.QUEST_CHAIN
    assert m.allowed_actions == ("continue_phase", "retreat_to_heal")


def test_offered_chain_fires_for_exactly_the_nearest_eligible_candidate():
    near = _hero("h_near", "Astra", x=438.0, y=224.0)  # ~10px from target
    far = _hero("h_far", "Borin", x=1500.0, y=1500.0)
    chains = (_chain("offered"),)
    gs = _game_state([near, far], chains)

    m_near = moment_quest_chain(near, gs, now_ms=NOW_MS)
    assert m_near is not None
    assert set(m_near.allowed_actions) == {"accept_chain", "decline_chain"}
    assert moment_quest_chain(far, gs, now_ms=NOW_MS) is None


def test_offered_chain_skips_wounded_declined_and_already_assigned_candidates():
    near = _hero("h_near", "Astra", x=438.0, y=224.0)
    far = _hero("h_far", "Borin", x=1500.0, y=1500.0)
    chains = (_chain("offered"),)
    gs = _game_state([near, far], chains)

    # Wounded nearest (below the 50% eligibility floor) → next candidate fires.
    near.hp = int(near.max_hp * 0.4)
    assert moment_quest_chain(near, gs, now_ms=NOW_MS) is None
    assert moment_quest_chain(far, gs, now_ms=NOW_MS) is not None
    near.hp = int(near.max_hp)

    # Declined nearest (per-chain cooldown) → next candidate fires.
    near._quest_chain_decline_until_ms = {9: NOW_MS + 60_000}
    assert moment_quest_chain(near, gs, now_ms=NOW_MS) is None
    assert moment_quest_chain(far, gs, now_ms=NOW_MS) is not None
    near._quest_chain_decline_until_ms = {}

    # Nearest already assigned to another live chain → no double-booking; the
    # unassigned hero gets the accept decision, the assignee keeps her own.
    chains2 = (_chain("active", "h_near", chain_id=3, pos=(128.0, 96.0)), _chain("offered"))
    gs2 = _game_state([near, far], chains2)
    m_near = moment_quest_chain(near, gs2, now_ms=NOW_MS)
    assert m_near is not None and "continue_phase" in m_near.allowed_actions
    m_far = moment_quest_chain(far, gs2, now_ms=NOW_MS)
    assert m_far is not None and "accept_chain" in m_far.allowed_actions


def test_offer_decision_ranks_below_shopping_but_above_idle():
    hero = _hero("h_shopper", "Astra")
    hero.hp = int(hero.max_hp * 0.95)  # shopping need, NOT post-combat injured
    market = SimpleNamespace(
        building_type="marketplace", center_x=hero.x + TILE_SIZE, center_y=hero.y
    )
    chains = (_chain("offered"),)

    gs = _game_state([hero], chains, buildings=(market,))
    assert moment_quest_chain(hero, gs, now_ms=NOW_MS) is not None  # sanity
    m = determine_decision_moment(hero, gs, now_ms=NOW_MS)
    assert m is not None
    assert m.moment_type == DecisionMomentType.SHOPPING_OPPORTUNITY

    # Without the shop, the accept decision still beats idle wandering.
    gs2 = _game_state([hero], chains)
    m2 = determine_decision_moment(hero, gs2, now_ms=NOW_MS)
    assert m2 is not None and m2.moment_type == DecisionMomentType.QUEST_CHAIN
    assert "accept_chain" in m2.allowed_actions


def test_assigned_chain_moment_keeps_its_priority_over_shopping():
    hero = _hero("h_assigned", "Astra")
    hero.hp = int(hero.max_hp * 0.95)
    market = SimpleNamespace(
        building_type="marketplace", center_x=hero.x + TILE_SIZE, center_y=hero.y
    )
    gs = _game_state([hero], (_chain("active", "h_assigned"),), buildings=(market,))
    m = determine_decision_moment(hero, gs, now_ms=NOW_MS)
    assert m is not None and m.moment_type == DecisionMomentType.QUEST_CHAIN
    assert "continue_phase" in m.allowed_actions


# ---------------------------------------------------------------------------
# P1-5: the deterministic fallback branch is assignment-aware
# ---------------------------------------------------------------------------

def _fallback_context(hero_id: str, chains: list[dict], **sit_overrides):
    sit = {
        "critical_health": False,
        "low_health": False,
        "in_combat": False,
        "can_shop": False,
        "enemies_nearby": False,
        "near_safety": True,
        "hunger_urgent": False,
        "can_afford_meal": False,
        "outnumbered": False,
    }
    sit.update(sit_overrides)
    return {
        "hero": {"id": hero_id, "name": "T", "health_percent": 100, "gold": 100},
        "inventory": {"potions": 2},
        "situation": sit,
        "shop_items": [],
        "market_catalog_items": [],
        "quest_chains": chains,
    }


def _chain_dict(status: str, assigned: str | None, reward: int = _BB_REWARD) -> dict:
    return {
        "chain_id": 9,
        "chain_type": "blackbanners_toll",
        "name": "Blackbanner's Toll",
        "status": status,
        "assigned_hero_id": assigned,
        "current_phase_id": "intercept_toll_taker",
        "current_phase_title": "Intercept the Toll-Taker",
        "target_id": "elite_blackbanner_toll_taker",
        "target_name": "Toll-Taker",
        "target_position": [448.0, 224.0],
        "reward_gold": reward,
    }


def test_fallback_ignores_chains_assigned_to_someone_else():
    ctx = _fallback_context("h_me", [_chain_dict("active", "h_other")])
    assert get_fallback_decision(ctx)["action"] == "explore"


def test_fallback_continues_own_assigned_chain():
    ctx = _fallback_context("h_me", [_chain_dict("active", "h_me")])
    assert get_fallback_decision(ctx)["action"] == "continue_phase"


def test_fallback_accepts_offered_chain_only_when_healthy_and_out_of_combat():
    assert _BB_REWARD >= 50  # the accept threshold this pin relies on
    ctx = _fallback_context("h_me", [_chain_dict("offered", None)])
    assert get_fallback_decision(ctx)["action"] == "accept_chain"

    wounded = _fallback_context("h_me", [_chain_dict("offered", None)], low_health=True)
    assert get_fallback_decision(wounded)["action"] != "accept_chain"

    fighting = _fallback_context(
        "h_me", [_chain_dict("offered", None)], in_combat=True, enemies_nearby=True
    )
    assert get_fallback_decision(fighting)["action"] != "accept_chain"


def test_fallback_skips_offered_accept_for_non_chain_moments():
    ctx = _fallback_context("h_me", [_chain_dict("offered", None)])
    ctx["wk50_autonomous"] = {"moment": {"type": "post_combat_injured"}}
    assert get_fallback_decision(ctx)["action"] != "accept_chain"
    ctx["wk50_autonomous"] = {"moment": {"type": "quest_chain"}}
    assert get_fallback_decision(ctx)["action"] == "accept_chain"


# ---------------------------------------------------------------------------
# W9 / audit #3: deterministic pursuit rail
# ---------------------------------------------------------------------------

def test_assigned_healthy_hero_pursues_deterministically_without_llm_roundtrip():
    hero = _hero("h_assigned", "Astra")
    brain = _FakeBrain()
    ai = BasicAI(llm_brain=brain)
    gs = _game_state([hero], (_chain("active", "h_assigned"),))

    request_llm_decision(ai, hero, _view(gs))

    assert isinstance(hero.target, dict) and hero.target["type"] == "visit_poi"
    assert hero.target["quest_chain_id"] == "9"
    assert hero.target_position == (448.0, 224.0)
    assert hero.intent == "pursuing_quest_chain"
    assert hero.pending_llm_decision is False
    assert brain.requests == [] and brain.popped == 0  # NO round-trip at all
    assert getattr(hero.last_decision, "action", None) == "continue_phase"
    assert hero.last_llm_decision_time == NOW_MS  # keeps the moment cadence


def test_pursuit_rail_defers_to_model_when_supplies_are_out():
    hero = _hero("h_assigned", "Astra")
    hero.potions = 0  # prepare_supplies joins the allowed verbs
    brain = _FakeBrain()
    ai = BasicAI(llm_brain=brain)
    gs = _game_state([hero], (_chain("active", "h_assigned"),))

    request_llm_decision(ai, hero, _view(gs))

    assert len(brain.requests) == 1  # the real decision point stays the model's
    assert hero.pending_llm_decision is True
    stamp = getattr(hero, "_llm_request_stamp", None)
    assert isinstance(stamp, dict)
    assert stamp["moment_type"] == "quest_chain"
    assert stamp["requested_ms"] == NOW_MS


# ---------------------------------------------------------------------------
# P2-15: stale-decision hygiene
# ---------------------------------------------------------------------------

def _minimal_apply_context():
    return {"hero": {}, "inventory": {}, "situation": {}}


def test_stale_reply_is_dropped_loudly_and_never_applied():
    hero = _hero("h_stale", "Astra")
    ai = BasicAI(llm_brain=None)
    window = moment_validity_window_ms("quest_chain")
    hero._llm_request_stamp = {
        "moment_type": "quest_chain",
        "requested_ms": NOW_MS - window - 1,
    }

    apply_llm_decision(
        ai,
        hero,
        {"action": "continue_phase", "target": "", "reasoning": "late"},
        _view(_game_state([hero], (_chain("active", "h_stale"),))),
        source="mock",
        context=_minimal_apply_context(),
    )

    assert hero.target is None and hero.target_position is None  # nothing applied
    assert getattr(hero, "_stale_llm_replies_dropped", 0) == 1
    assert getattr(hero.last_decision, "action", None) == "drop_stale_reply"
    assert getattr(hero, "_llm_request_stamp", None) is None  # consumed


def test_fresh_stamped_reply_still_applies():
    hero = _hero("h_fresh", "Astra")
    ai = BasicAI(llm_brain=None)
    hero._llm_request_stamp = {"moment_type": "quest_chain", "requested_ms": NOW_MS - 1_000}
    ctx = _minimal_apply_context()
    ctx["quest_chains"] = [_chain_dict("active", "h_fresh")]

    apply_llm_decision(
        ai,
        hero,
        {"action": "continue_phase", "target": "", "reasoning": "on time"},
        _view(_game_state([hero], (_chain("active", "h_fresh"),))),
        source="mock",
        context=ctx,
    )

    assert isinstance(hero.target, dict) and hero.target["type"] == "visit_poi"
    assert hero.target_position == (448.0, 224.0)
    assert getattr(hero, "_stale_llm_replies_dropped", 0) == 0


def _staged_offer(hero: Hero, giver_id: str = "g1") -> None:
    hero._pending_quest_offer = {
        "giver_id": giver_id,
        "quest_id": 1,
        "quest_type": "raid_lair",
        "target": "lair_001",
        "reward": 140,
        "count": 1,
        "x": 800.0,
        "y": 800.0,
        "staged_ms": NOW_MS,
        "expires_ms": NOW_MS + 30_000,
    }


def test_reply_to_non_quest_offer_moment_is_never_a_quest_verdict():
    hero = _hero("h_offer", "Astra")
    ai = BasicAI(llm_brain=None)
    _staged_offer(hero)
    hero._llm_request_stamp = {
        "moment_type": "post_combat_injured",
        "requested_ms": NOW_MS - 1_000,
    }

    apply_llm_decision(
        ai,
        hero,
        {"action": "retreat", "target": "castle", "reasoning": "hurt"},
        _view(_game_state([hero])),
        source="mock",
        context=_minimal_apply_context(),
    )

    # The offer survives untouched (no decline cooldown, no accept) and the
    # generic action executed instead.
    assert not getattr(hero, "_quest_decline_until_ms", None)
    assert isinstance(hero._pending_quest_offer, dict)
    assert hero.state == HeroState.RETREATING


def test_stampless_reply_keeps_the_legacy_quest_verdict_contract():
    hero = _hero("h_legacy", "Astra")
    ai = BasicAI(llm_brain=None)
    _staged_offer(hero)

    apply_llm_decision(
        ai,
        hero,
        {"action": "retreat", "target": "", "reasoning": "no thanks"},
        _view(_game_state([hero])),
        source="mock",
        context=_minimal_apply_context(),
    )

    # Direct/legacy callers (no stamp) still consume the verdict: a decline.
    assert hero._quest_decline_until_ms.get("g1", 0) > NOW_MS
    assert hero._pending_quest_offer is None
    assert hero.state == HeroState.IDLE  # generic retreat NOT executed


# ---------------------------------------------------------------------------
# Mock responder: no set-iteration nondeterminism left
# ---------------------------------------------------------------------------

def test_mock_autonomous_pick_fallback_is_sorted_not_set_order():
    from ai.providers.mock_provider import MockProvider

    blob = {
        "context": {
            "moment": {"type": "mystery_moment"},
            "allowed_actions": ["zeta_verb", "alpha_verb"],
        },
        "allowed_actions": ["zeta_verb", "alpha_verb"],
    }
    prompt = json.dumps(blob) + "\n\nRespond with a single JSON object."
    decision = json.loads(MockProvider()._mock_autonomous_decision(prompt))
    assert decision["action"] == "alpha_verb"  # sorted()[0], never set order
