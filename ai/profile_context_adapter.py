"""
Profile + tactical context for autonomous LLM decision moments (WK50 Phase 2A).

Produces bounded JSON-ready dicts — no raw entity objects in output.
"""

from __future__ import annotations

from typing import Any

from ai.context_builder import ContextBuilder
from ai.decision_moments import DecisionMoment, DecisionMomentType
from ai.quest_chain_context import quest_chain_prompt_block, select_focus_quest_chain
from game.sim.hero_profile import HeroProfileSnapshot, build_hero_profile_snapshot


_MAX_PLACES = 8
_MAX_MEMORY = 10
_MAX_ENEMIES = 5
_MAX_ALLIES = 5
_MAX_BOUNTIES = 5
_MAX_POIS = 4
_MAX_QUEST_CHAINS = 3
_MAX_STORY_FACTS = 3


def _compact_profile_dict(snapshot: HeroProfileSnapshot) -> dict[str, Any]:
    d = snapshot.to_dict()
    # Drop last_decision blob from prompt to save tokens; situation uses tactical context.
    d.pop("last_decision", None)
    # Bounded copies live under known_places / recent_memory at top level.
    d["known_places_count"] = len(snapshot.known_places)
    d["recent_memory_count"] = len(snapshot.recent_memory)
    d.pop("known_places", None)
    d.pop("recent_memory", None)
    return d


def _sort_places_for_moment(
    places: tuple[Any, ...], moment: DecisionMoment
) -> tuple[Any, ...]:
    def rank(p: Any) -> tuple[int, int, str]:
        slug = str(getattr(p, "place_type", "") or "").lower()
        pri = 2
        if moment.moment_type == DecisionMomentType.LOW_HEALTH_COMBAT:
            if slug in {"castle", "inn"}:
                pri = 0
            elif slug in {"marketplace", "blacksmith"}:
                pri = 1
        elif moment.moment_type == DecisionMomentType.POST_COMBAT_INJURED:
            if slug in {"castle", "inn", "marketplace"}:
                pri = 0
        elif moment.moment_type == DecisionMomentType.SHOPPING_OPPORTUNITY:
            if slug in {"marketplace", "blacksmith"}:
                pri = 0
        elif moment.moment_type == DecisionMomentType.RESTED_AND_READY:
            if slug == "castle":
                pri = 0
        lm = int(getattr(p, "last_seen_ms", 0) or 0)
        pid = str(getattr(p, "place_id", ""))
        return (pri, -lm, pid)

    return tuple(sorted(places, key=rank))[:_MAX_PLACES]


def _filter_known_places(snapshot: HeroProfileSnapshot, moment: DecisionMoment) -> list[dict[str, Any]]:
    ordered = _sort_places_for_moment(snapshot.known_places, moment)
    out: list[dict[str, Any]] = []
    for p in ordered:
        out.append(
            {
                "place_id": str(getattr(p, "place_id", "")),
                "place_type": str(getattr(p, "place_type", "")),
                "display_name": str(getattr(p, "display_name", "")),
                "tile": tuple(getattr(p, "tile", (0, 0))),
                "last_seen_ms": int(getattr(p, "last_seen_ms", 0) or 0),
            }
        )
    return out


def _filter_recent_memory(snapshot: HeroProfileSnapshot, moment: DecisionMoment) -> list[dict[str, Any]]:
    entries = list(snapshot.recent_memory)
    if moment.moment_type == DecisionMomentType.POST_COMBAT_INJURED:
        entries.sort(
            key=lambda e: (-int(getattr(e, "importance", 1) or 1), -int(getattr(e, "sim_time_ms", 0) or 0))
        )
    else:
        entries.sort(key=lambda e: (-int(getattr(e, "sim_time_ms", 0) or 0), int(getattr(e, "entry_id", 0) or 0)))
    out: list[dict[str, Any]] = []
    for e in entries[:_MAX_MEMORY]:
        out.append(
            {
                "entry_id": int(getattr(e, "entry_id", 0) or 0),
                "event_type": str(getattr(e, "event_type", "")),
                "sim_time_ms": int(getattr(e, "sim_time_ms", 0) or 0),
                "summary": str(getattr(e, "summary", ""))[:200],
                "importance": int(getattr(e, "importance", 1) or 1),
            }
        )
    return out


def _compact_situation(hero: Any, game_state: dict) -> dict[str, Any]:
    full = ContextBuilder.build_hero_context(hero, game_state)
    enemies = list(full.get("nearby_enemies") or [])[:_MAX_ENEMIES]
    allies = list(full.get("nearby_allies") or [])[:_MAX_ALLIES]
    bounties = list(full.get("bounty_options") or [])[:_MAX_BOUNTIES]
    out = {
        "current_state": full.get("current_state"),
        "current_location_label": full.get("current_location"),
        "situation": full.get("situation"),
        "nearby_enemies": enemies,
        "nearby_allies": allies,
        "bounty_options": bounties,
        "shop_items": full.get("shop_items") if full.get("shop_items") else [],
        "distances": full.get("distances", {}),
        "hero_stat_block": full.get("hero_stat_block", ""),
    }
    quest_chains = list(full.get("quest_chains") or [])[:_MAX_QUEST_CHAINS]
    if full.get("life"):
        out["life"] = full["life"]
        out["company"] = full.get("building_occupants", [])
    if quest_chains:
        out["quest_chains"] = quest_chains
    for key in (
        "captured_heroes",
        "rescue_opportunities",
        "boss_kill_memories",
        "revenge_opportunities",
    ):
        items = list(full.get(key) or [])[:_MAX_STORY_FACTS]
        if items:
            out[key] = items
    # WK132: compact nearby-POI strings (<= _MAX_POIS). Key is OMITTED entirely
    # when no POIs are nearby — keeps the no-POI WK67 digest prompts unchanged.
    from ai.behaviors.poi_awareness import format_nearby_pois_compact

    pois_compact = format_nearby_pois_compact(full.get("nearby_pois") or [], limit=_MAX_POIS)
    if pois_compact:
        out["nearby_pois"] = pois_compact
    return out


def _compact_quest_offer(hero: Any) -> dict[str, Any] | None:
    """WK126-T6: compact quest-offer block for the QUEST_OFFER decision moment.

    Reads the plain-data offer staged on the hero by the quest_offer arrival
    handler (no live sim objects — same boundary discipline as nearby_pois).
    Returns None when nothing is staged, so non-quest prompts are unchanged
    (the WK67 digest scenario never stages an offer).
    """
    offer = getattr(hero, "_pending_quest_offer", None)
    if not isinstance(offer, dict):
        return None
    from config import TILE_SIZE
    from ai.decision_moments import (
        QUEST_OFFER_ACCEPT_ACTION,
        QUEST_OFFER_DECLINE_ACTION,
    )

    try:
        dist_tiles = round(
            float(hero.distance_to(float(offer.get("x", 0.0)), float(offer.get("y", 0.0))))
            / float(TILE_SIZE),
            1,
        )
    except Exception:
        dist_tiles = 0.0
    block: dict[str, Any] = {
        "quest_type": str(offer.get("quest_type", "") or ""),
        "target": str(offer.get("target", "") or ""),
        "reward_gold": int(offer.get("reward", 0) or 0),
        "objective_distance_tiles": dist_tiles,
        "decision_rule": (
            f"This is a quest offer. To ACCEPT the quest (accept_quest) respond with "
            f"action '{QUEST_OFFER_ACCEPT_ACTION}'. To DECLINE it (decline_quest) "
            f"respond with action '{QUEST_OFFER_DECLINE_ACTION}'."
        ),
    }
    count = int(offer.get("count", 1) or 1)
    if count > 1:
        block["kill_count_required"] = count
    return block


def build_llm_context_for_moment(
    hero: Any,
    game_state: dict,
    moment: DecisionMoment,
    *,
    now_ms: int | None = None,
) -> dict[str, Any]:
    snapshot = build_hero_profile_snapshot(hero, None, now_ms=now_ms)
    profile_core = _compact_profile_dict(snapshot)
    out = {
        "moment": moment.to_prompt_dict(),
        "hero_profile": profile_core,
        "current_situation": _compact_situation(hero, game_state),
        "known_places": _filter_known_places(snapshot, moment),
        "recent_memory": _filter_recent_memory(snapshot, moment),
        "allowed_actions": list(moment.allowed_actions),
    }
    # WK126-T6: quest-offer context (type, target, reward, distance) — key is
    # OMITTED entirely except for the QUEST_OFFER moment, keeping every other
    # prompt byte-identical (same pattern as the WK132 nearby_pois key).
    if moment.moment_type == DecisionMomentType.QUEST_OFFER:
        quest_block = _compact_quest_offer(hero)
        if quest_block is not None:
            out["quest_offer"] = quest_block
    if moment.moment_type == DecisionMomentType.QUEST_CHAIN:
        focus = select_focus_quest_chain(hero, out["current_situation"].get("quest_chains") or [])
        if focus is not None:
            out["quest_chain"] = quest_chain_prompt_block(focus, moment.allowed_actions)
    return out
