"""
Named autonomous LLM decision moments (WK50 Phase 2A).

Pure policy helpers: sim-time only, no pygame/UI, no hero mutation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from config import TILE_SIZE
from game.entities.hero import HeroState

# WK127-T9: shared cooldown predicate (no import cycle: ai.behaviors.shopping
# pulls in movement/view_compat/contracts only, none of which import this module).
from ai.behaviors.shopping import shop_cooldown_active
from ai.quest_chain_context import quest_chain_status_allowed_actions, select_focus_quest_chain

# HP band aliases (fractions of max)
_MOMENT_LOW_HP = 0.50
_MOMENT_CRITICAL_HP = 0.25
_MOMENT_RECOVERED_HP = 0.95
_MOMENT_LOSS_RECENT = 0.25  # lost >= 25% max HP since full
_MOMENT_SHOP_GOLD_MIN = 30
_MOMENT_NEAR_SHOP_TILES = 6
_POST_COMBAT_MEMORY_MS = 120_000
_NEAR_ENEMY_POST_COMBAT_TILES = 3.0


class DecisionMomentType(str, Enum):
    LOW_HEALTH_COMBAT = "low_health_combat"
    POST_COMBAT_INJURED = "post_combat_injured"
    RESTED_AND_READY = "rested_and_ready"
    SHOPPING_OPPORTUNITY = "shopping_opportunity"
    IDLE_SEEKING_ACTIVITY = "idle_seeking_activity"
    QUEST_OFFER = "quest_offer"  # WK126-T6: standing at a quest-giver NPC
    QUEST_CHAIN = "quest_chain"  # WK138: active quest-chain decision point


# WK165 (audit P2-15): per-moment reply validity windows, SIM-time ms. An async
# LLM/mock reply older than its moment's window is dropped loudly by
# ai.behaviors.llm_bridge.apply_llm_decision instead of being consumed as a
# (possibly quest) verdict. Floors sit well above LLM_TIMEOUT (5s wall ~ 10s
# sim at 2x FAST speed) so legitimate replies are never dropped; the ceiling is
# the WK134 pending-decision watchdog (20s), which abandons anything slower.
MOMENT_VALIDITY_WINDOW_MS: dict[str, int] = {
    DecisionMomentType.LOW_HEALTH_COMBAT.value: 12_000,
    DecisionMomentType.QUEST_OFFER.value: 15_000,
    DecisionMomentType.QUEST_CHAIN.value: 20_000,
    DecisionMomentType.POST_COMBAT_INJURED.value: 20_000,
    DecisionMomentType.RESTED_AND_READY.value: 20_000,
    DecisionMomentType.SHOPPING_OPPORTUNITY.value: 20_000,
    DecisionMomentType.IDLE_SEEKING_ACTIVITY.value: 20_000,
}
DEFAULT_MOMENT_VALIDITY_WINDOW_MS = 20_000


def moment_validity_window_ms(moment_type_value: str) -> int:
    """Sim-ms a reply to this moment type stays consumable (WK165 / P2-15)."""
    return int(
        MOMENT_VALIDITY_WINDOW_MS.get(
            str(moment_type_value or ""), DEFAULT_MOMENT_VALIDITY_WINDOW_MS
        )
    )


# WK126-T6 action carriers for the QUEST_OFFER moment. The semantic verbs
# accept_quest/decline_quest cannot transit ai.llm_brain._parse_response (it
# hard-rejects any action outside the seven ai.vocab.ToolAction strings) nor
# decision_output_validator.validate_autonomous_decision (which also forces
# obey_defy to "Obey") — both are outside Agent 06's WK133 lane. The moment
# therefore carries the decision on two EXISTING tool-action verbs the prompt
# explains to the model (quest_offer.decision_rule in the autonomous context):
#   explore  = accept_quest  (set out on the quest)
#   retreat  = decline_quest (beg off and withdraw)
# ai/behaviors/quest_offer.py maps them back to the real accept/decline.
QUEST_OFFER_ACCEPT_ACTION = "explore"
QUEST_OFFER_DECLINE_ACTION = "retreat"


@dataclass(frozen=True, slots=True)
class DecisionMoment:
    moment_type: DecisionMomentType
    urgency: int
    reason: str
    allowed_actions: tuple[str, ...]
    context_focus: tuple[str, ...]
    cooldown_ms: int

    def allowed_actions_set(self) -> frozenset[str]:
        return frozenset(self.allowed_actions)

    def to_prompt_dict(self) -> dict[str, Any]:
        return {
            "type": self.moment_type.value,
            "urgency": self.urgency,
            "reason": self.reason,
            "allowed_actions": list(self.allowed_actions),
            "context_focus": list(self.context_focus),
            "cooldown_ms": self.cooldown_ms,
        }


def _hero_state(hero: Any) -> Any:
    return getattr(hero, "state", None)


def _health_fraction(hero: Any) -> float:
    try:
        return float(getattr(hero, "health_percent", 0.0) or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _has_live_enemy_target(hero: Any) -> bool:
    t = getattr(hero, "target", None)
    return t is not None and hasattr(t, "is_alive") and bool(getattr(t, "is_alive", False))


def _nearest_enemy_tiles(hero: Any, game_state: dict) -> float | None:
    best: float | None = None
    for enemy in game_state.get("enemies", []) or []:
        if not getattr(enemy, "is_alive", False):
            continue
        try:
            d = float(hero.distance_to(enemy.x, enemy.y)) / float(TILE_SIZE or 1)
        except Exception:
            continue
        best = d if best is None else min(best, d)
    return best


def _recent_combat_memory(hero: Any, now_ms: int) -> bool:
    mem = getattr(hero, "profile_memory", None) or ()
    for e in mem:
        try:
            ts = int(getattr(e, "sim_time_ms", 0) or 0)
        except (TypeError, ValueError):
            continue
        if now_ms - ts > _POST_COMBAT_MEMORY_MS:
            continue
        et = str(getattr(e, "event_type", "") or "").lower()
        tags = getattr(e, "tags", ()) or ()
        tag_s = " ".join(str(x).lower() for x in tags)
        subj = str(getattr(e, "subject_type", "") or "").lower()
        if "combat" in et or "damage" in et or "combat" in tag_s or subj == "enemy":
            return True
    return False


def _inside_recovery_building(hero: Any) -> bool:
    if not getattr(hero, "is_inside_building", False):
        return False
    inn = getattr(hero, "inside_building", None)
    slug = getattr(getattr(inn, "building_type", None), "value", None)
    if slug is None and inn is not None:
        slug = getattr(inn, "building_type", "")
    slug = str(slug or "").lower()
    return slug in {"castle", "inn", "house", "farm"}


def _near_safety(hero: Any, game_state: dict) -> bool:
    for building in game_state.get("buildings", []) or []:
        bt = getattr(building, "building_type", None)
        if hasattr(bt, "value"):
            bt = getattr(bt, "value", bt)
        if str(bt or "").lower() not in {"castle", "inn", "marketplace"}:
            continue
        try:
            if hero.distance_to(building.center_x, building.center_y) < TILE_SIZE * 5:
                return True
        except Exception:
            continue
    return False


def _quest_chain_forced_retreat(hero: Any, game_state: dict) -> bool:
    hp = _health_fraction(hero)
    try:
        pots = int(getattr(hero, "potions", 0) or 0)
    except (TypeError, ValueError):
        pots = 0

    if hp <= _MOMENT_CRITICAL_HP:
        return True

    near_enemy = _nearest_enemy_tiles(hero, game_state)
    high_danger = near_enemy is not None and near_enemy <= 3.0

    if hp < _MOMENT_LOW_HP and pots <= 0 and (high_danger or not _near_safety(hero, game_state)):
        return True
    return False


def _quest_chain_needs_supplies(hero: Any) -> bool:
    try:
        pots = int(getattr(hero, "potions", 0) or 0)
    except (TypeError, ValueError):
        pots = 0
    return pots <= 0


def _chain_value(chain: Any, key: str, default: Any = None) -> Any:
    if isinstance(chain, dict):
        return chain.get(key, default)
    return getattr(chain, key, default)


def _active_chain_assigned_hero_ids(chains: Any) -> set[str]:
    out: set[str] = set()
    for chain in chains or ():
        status = str(_chain_value(chain, "status", "") or "").lower()
        if status != "active":
            continue
        assigned = _chain_value(chain, "assigned_hero_id", None)
        if assigned not in (None, ""):
            out.add(str(assigned))
    return out


def _hero_id_of(candidate: Any) -> str:
    return str(getattr(candidate, "hero_id", getattr(candidate, "id", "")) or "")


def _offer_candidate_eligible(
    candidate: Any, *, chain_id: Any, assigned_ids: set[str], now_ms: int
) -> bool:
    """WK165 (audit P1-5): who may receive an offered-chain accept decision."""
    if not getattr(candidate, "is_alive", False):
        return False
    if getattr(candidate, "is_captured", False):
        return False
    state = getattr(candidate, "state", None)
    if state in {HeroState.FIGHTING, HeroState.RETREATING, HeroState.CAPTURED, HeroState.DEAD}:
        return False
    if _health_fraction(candidate) < _MOMENT_LOW_HP:
        return False
    cid = _hero_id_of(candidate)
    if cid and cid in assigned_ids:
        return False  # already committed to a live chain — no double-booking
    decline_map = getattr(candidate, "_quest_chain_decline_until_ms", None) or {}
    try:
        until = int(decline_map.get(chain_id, decline_map.get(str(chain_id), 0)) or 0)
    except (TypeError, ValueError):
        until = 0
    return int(now_ms) >= until


def _hero_is_nearest_offer_candidate(
    hero: Any, focus: dict, game_state: dict, now_ms: int
) -> bool:
    """WK165 (audit P1-5): an offered chain triggers at most ONE bounded
    accept-decision — for the nearest eligible candidate — instead of firing
    kingdom-wide for every non-fighting hero. Deterministic: pure reads,
    distance then hero_id tie-break, no RNG.
    """
    chains = game_state.get("quest_chains", ()) or ()
    assigned_ids = _active_chain_assigned_hero_ids(chains)
    chain_id = focus.get("chain_id", 0)

    target = focus.get("target_position")
    anchor: tuple[float, float] | None = None
    if isinstance(target, (list, tuple)) and len(target) == 2:
        try:
            anchor = (float(target[0]), float(target[1]))
        except (TypeError, ValueError):
            anchor = None

    best: tuple[float, str] | None = None
    best_is_hero = False
    for candidate in game_state.get("heroes", []) or []:
        if not _offer_candidate_eligible(
            candidate, chain_id=chain_id, assigned_ids=assigned_ids, now_ms=now_ms
        ):
            continue
        if anchor is None:
            dist = 0.0
        else:
            try:
                dist = float(candidate.distance_to(anchor[0], anchor[1]))
            except Exception:
                continue
        key = (dist, _hero_id_of(candidate))
        if best is None or key < best:
            best = key
            best_is_hero = candidate is hero
    return best_is_hero


def _near_marketplace(hero: Any, game_state: dict) -> bool:
    for b in game_state.get("buildings", []) or []:
        if getattr(b, "building_type", None) != "marketplace":
            continue
        try:
            if hero.distance_to(b.center_x, b.center_y) < TILE_SIZE * _MOMENT_NEAR_SHOP_TILES:
                return True
        except Exception:
            continue
    return False


def _shopping_need(hero: Any) -> bool:
    try:
        pots = int(getattr(hero, "potions", 0) or 0)
        max_p = int(getattr(hero, "max_potions", 0) or 0)
    except (TypeError, ValueError):
        pots, max_p = 0, 0
    # WK127-T8 NOTE: deliberately NOT aligned to the do_shopping buy rule
    # (potions < 2): the WK50 Phase-2A decision contract (characterized by
    # tests/test_wk50_phase2a_decision_contracts.py) fires the shopping moment
    # for any non-full potion belt, and the moment only OFFERS buy_item to the
    # LLM — the WK127-T2 zero-purchase cooldown above is the orbit backstop.
    if max_p > 0 and pots < max_p:
        return True
    return _health_fraction(hero) < 0.99


def moment_low_health_combat(hero: Any) -> DecisionMoment | None:
    if _hero_state(hero) != HeroState.FIGHTING:
        return None
    hp = _health_fraction(hero)
    if hp >= _MOMENT_LOW_HP:
        return None
    urgency = 2 if hp < _MOMENT_CRITICAL_HP else 1
    reason = "critical HP in combat" if urgency == 2 else "low HP while fighting"
    return DecisionMoment(
        moment_type=DecisionMomentType.LOW_HEALTH_COMBAT,
        urgency=urgency,
        reason=reason,
        allowed_actions=("fight", "retreat", "use_potion"),
        context_focus=("enemies", "potions", "health", "allies", "safety"),
        cooldown_ms=4_000,
    )


def moment_quest_offer(hero: Any, *, now_ms: int) -> DecisionMoment | None:
    """WK126-T6: the hero is standing at a quest-giver with a staged open offer.

    Fires only while ``hero._pending_quest_offer`` is set (staged by the
    ``quest_offer`` arrival handler) and unexpired, and never during combat.
    DIGEST-INERT: the attribute is absent/None unless a hero actually reached a
    quest-giver, which is structurally impossible in the WK67 digest scenario
    (no givers exist), so this is a pure-read no-op there.
    """
    offer = getattr(hero, "_pending_quest_offer", None)
    if not isinstance(offer, dict):
        return None
    if _hero_state(hero) == HeroState.FIGHTING:
        return None
    if int(now_ms) >= int(offer.get("expires_ms", 0) or 0):
        return None
    return DecisionMoment(
        moment_type=DecisionMomentType.QUEST_OFFER,
        urgency=1,
        reason="standing at a quest-giver; decide whether to accept the offered quest",
        allowed_actions=(QUEST_OFFER_ACCEPT_ACTION, QUEST_OFFER_DECLINE_ACTION),
        context_focus=("quest_offer", "personality", "health", "distances"),
        cooldown_ms=2_000,
    )


def moment_quest_chain(hero: Any, game_state: dict, now_ms: int) -> DecisionMoment | None:
    chains = game_state.get("quest_chains", ()) or ()
    if not chains:
        return None
    if _hero_state(hero) in {HeroState.FIGHTING, HeroState.RETREATING}:
        return None

    focus = select_focus_quest_chain(hero, chains)
    if focus is None:
        return None

    status = str(focus.get("status", "") or "").lower()
    if status not in {"active", "offered"}:
        return None

    # WK165 (audit P1-5): select_focus_quest_chain only returns an ACTIVE chain
    # when it is assigned to THIS hero. An OFFERED chain is a bounded
    # accept-decision for the single nearest eligible candidate — never a
    # kingdom-wide moment.
    if status == "offered" and not _hero_is_nearest_offer_candidate(
        hero, focus, game_state, int(now_ms)
    ):
        return None

    forced_retreat = _quest_chain_forced_retreat(hero, game_state)
    needs_supplies = _quest_chain_needs_supplies(hero)
    allowed_actions = quest_chain_status_allowed_actions(
        focus,
        survival_forced=forced_retreat,
        needs_supplies=needs_supplies,
    )
    if not allowed_actions:
        return None

    chain_name = str(focus.get("name", "") or focus.get("chain_type", "") or "quest chain")
    phase_title = str(focus.get("current_phase_title", "") or focus.get("current_phase_id", "") or "")
    reward_gold = int(focus.get("reward_gold", 0) or 0)
    target_name = str(focus.get("target_name", "") or "")
    boss_name = str(focus.get("known_boss_name", "") or "")
    elite_name = str(focus.get("elite_target_name", "") or "")

    if forced_retreat:
        reason = f"{chain_name}: survival gate requires retreat before pressing on"
        urgency = 2
    elif status == "active":
        if "prepare_supplies" in allowed_actions and needs_supplies:
            reason = f"{chain_name}: resupply before continuing {phase_title or 'current phase'}"
        else:
            reason = f"{chain_name}: continue phase {phase_title or 'current phase'}"
        if target_name:
            reason += f" toward {target_name}"
        if boss_name:
            reason += f"; boss {boss_name}"
        if elite_name and elite_name != target_name:
            reason += f"; elite {elite_name}"
        urgency = 1
    else:
        reason = f"{chain_name} offered"
        if reward_gold > 0:
            reason += f" ({reward_gold}g)"
        reason += "; decide whether to accept"
        urgency = 1

    return DecisionMoment(
        moment_type=DecisionMomentType.QUEST_CHAIN,
        urgency=urgency,
        reason=reason,
        allowed_actions=allowed_actions,
        context_focus=("quest_chains", "boss_encounters", "elite_enemies", "health", "supplies", "safety", "phase_history"),
        cooldown_ms=8_000,
    )


def moment_post_combat_injured(hero: Any, game_state: dict, now_ms: int) -> DecisionMoment | None:
    if _hero_state(hero) == HeroState.FIGHTING:
        return None
    if _has_live_enemy_target(hero):
        return None
    hp = _health_fraction(hero)
    try:
        max_hp = max(1, int(getattr(hero, "max_hp", 1) or 1))
        cur_hp = int(getattr(hero, "hp", 0) or 0)
    except (TypeError, ValueError):
        max_hp, cur_hp = 1, 0
    lost_frac = 1.0 - (float(cur_hp) / float(max_hp))
    try:
        pots = int(getattr(hero, "potions", 0) or 0)
    except (TypeError, ValueError):
        pots = 0

    injured = (hp < _MOMENT_LOW_HP and pots <= 1) or (lost_frac >= _MOMENT_LOSS_RECENT and hp < 0.90)
    if not injured:
        return None

    near = _nearest_enemy_tiles(hero, game_state)
    if near is not None and near <= _NEAR_ENEMY_POST_COMBAT_TILES and hp > _MOMENT_CRITICAL_HP:
        return None

    if not _recent_combat_memory(hero, now_ms) and not (hp < _MOMENT_LOW_HP and pots <= 1):
        return None

    return DecisionMoment(
        moment_type=DecisionMomentType.POST_COMBAT_INJURED,
        urgency=1,
        reason="wounded after combat; recovery choices",
        allowed_actions=("retreat", "move_to", "buy_item", "use_potion", "explore"),
        context_focus=("safety_places", "supplies", "recent_memory", "shops"),
        cooldown_ms=8_000,
    )


def moment_rested_and_ready(hero: Any) -> DecisionMoment | None:
    st = _hero_state(hero)
    hp = _health_fraction(hero)
    if hp < _MOMENT_RECOVERED_HP:
        return None
    if st == HeroState.RESTING:
        pass
    elif _inside_recovery_building(hero):
        pass
    else:
        return None

    return DecisionMoment(
        moment_type=DecisionMomentType.RESTED_AND_READY,
        urgency=0,
        reason="recovered in safety; choose next objective",
        allowed_actions=("leave_building", "explore", "move_to", "buy_item"),
        context_focus=("bounties", "known_places", "personality", "memory"),
        cooldown_ms=15_000,
    )


def moment_idle_seeking_activity(hero: Any, game_state: dict) -> DecisionMoment | None:
    """Healthy idle heroes with no immediate task should pick useful activity (WK61-R4-BUG-005)."""
    if _hero_state(hero) != HeroState.IDLE:
        return None
    if getattr(hero, "is_inside_building", False):
        return None
    if _health_fraction(hero) < 0.65:
        return None
    if getattr(hero, "target_position", None) is not None:
        return None
    awareness_radius = TILE_SIZE * 5
    for enemy in game_state.get("enemies", []) or []:
        if not getattr(enemy, "is_alive", False):
            continue
        try:
            if hero.distance_to(enemy.x, enemy.y) <= awareness_radius:
                return None
        except Exception:
            continue
    return DecisionMoment(
        moment_type=DecisionMomentType.IDLE_SEEKING_ACTIVITY,
        urgency=0,
        reason="idle with no immediate task; choose useful activity",
        allowed_actions=("explore", "move_to", "accept_bounty", "buy_item"),
        context_focus=("bounties", "known_places", "shops", "personality"),
        cooldown_ms=6_000,
    )


def moment_shopping_opportunity(hero: Any, game_state: dict) -> DecisionMoment | None:
    if _hero_state(hero) == HeroState.FIGHTING:
        return None
    # WK127-T2: the last completed trip bought nothing — no shopping moment
    # until the zero-purchase cooldown (sim-time) expires.
    if shop_cooldown_active(hero):
        return None
    try:
        gold = int(getattr(hero, "gold", 0) or 0)
    except (TypeError, ValueError):
        gold = 0
    if gold < _MOMENT_SHOP_GOLD_MIN:
        return None
    if not _near_marketplace(hero, game_state):
        return None
    if not _shopping_need(hero):
        return None

    return DecisionMoment(
        moment_type=DecisionMomentType.SHOPPING_OPPORTUNITY,
        urgency=0,
        reason="near marketplace with gold and a purchase need",
        allowed_actions=("buy_item", "leave_building", "move_to", "explore"),
        context_focus=("shop_items", "gold", "known_places"),
        cooldown_ms=12_000,
    )


def determine_decision_moment(hero: Any, game_state: dict, *, now_ms: int) -> DecisionMoment | None:
    """
    Return the highest-priority decision moment for this hero, or None.

    Ordering: low-health combat > quest offer (WK126) > quest chain for the
    ASSIGNED hero (WK138/WK165) > post-combat injured > rested-and-ready >
    shopping > offered-chain accept decision (WK165, non-assigned heroes) >
    idle activity.

    WK165 (audit P1-5): ``moment_quest_chain`` now only fires for the hero's
    OWN assigned chain or as the single nearest-candidate accept decision for
    an offered chain. The accept decision (``accept_chain`` offered) ranks
    BELOW post-combat-injured/shopping — a wounded or restocking hero recovers
    before taking on a new chain. Assigned-chain moments (continue/resupply/
    survival retreat) keep their WK138 priority slot.
    """
    if getattr(hero, "is_captured", False) or _hero_state(hero) == HeroState.CAPTURED:
        return None
    m = moment_low_health_combat(hero)
    if m is not None:
        return m
    # WK126-T6: a staged quest offer outranks the non-combat moments — the hero
    # deliberately walked to the NPC and the offer is short-lived. Inert when no
    # offer is staged (plain attribute read; see moment_quest_offer).
    m = moment_quest_offer(hero, now_ms=now_ms)
    if m is not None:
        return m
    m_chain = moment_quest_chain(hero, game_state, now_ms)
    offer_decision = m_chain is not None and "accept_chain" in m_chain.allowed_actions_set()
    if m_chain is not None and not offer_decision:
        return m_chain
    m = moment_post_combat_injured(hero, game_state, now_ms)
    if m is not None:
        return m
    m = moment_rested_and_ready(hero)
    if m is not None:
        return m
    m = moment_shopping_opportunity(hero, game_state)
    if m is not None:
        return m
    if m_chain is not None:
        return m_chain
    return moment_idle_seeking_activity(hero, game_state)


def consult_suppressed_by_request_state(hero: Any, now_ms: int, cooldown_ms: int) -> str | None:
    """Return a short reason string if an LLM consult should not start, else None."""
    try:
        last = int(getattr(hero, "last_llm_decision_time", 0) or 0)
    except (TypeError, ValueError):
        last = 0
    if now_ms - last < cooldown_ms:
        return "cooldown"
    if getattr(hero, "pending_llm_decision", False):
        return "pending_request"
    return None


def decision_moment_from_prompt_dict(data: Any) -> DecisionMoment | None:
    """Rebuild a DecisionMoment from ``DecisionMoment.to_prompt_dict()`` JSON."""
    if not isinstance(data, dict):
        return None
    raw_type = data.get("type")
    try:
        moment_type = DecisionMomentType(str(raw_type))
    except (TypeError, ValueError):
        return None
    allowed_raw = data.get("allowed_actions")
    if not isinstance(allowed_raw, list) or not allowed_raw:
        return None
    allowed = tuple(str(x).strip().lower() for x in allowed_raw if str(x).strip())
    if not allowed:
        return None
    focus_raw = data.get("context_focus") or ()
    if isinstance(focus_raw, list):
        context_focus = tuple(str(x) for x in focus_raw)
    elif isinstance(focus_raw, tuple):
        context_focus = tuple(str(x) for x in focus_raw)
    else:
        context_focus = ()
    try:
        urgency = int(data.get("urgency", 0))
    except (TypeError, ValueError):
        urgency = 0
    try:
        cooldown_ms = int(data.get("cooldown_ms", 0))
    except (TypeError, ValueError):
        cooldown_ms = 0
    reason = str(data.get("reason", "") or "")
    return DecisionMoment(
        moment_type=moment_type,
        urgency=urgency,
        reason=reason,
        allowed_actions=allowed,
        context_focus=context_focus,
        cooldown_ms=cooldown_ms,
    )
