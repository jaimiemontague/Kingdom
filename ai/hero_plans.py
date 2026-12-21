"""Execute one leg of an accepted expedition, underneath ordinary emergency duties."""
from __future__ import annotations

from ai import lair_hunting
from ai.behaviors import daily_life, shopping
from game.entities.hero import HeroState
import config


def available(hero, view, now: int) -> bool:
    if (not getattr(hero, "life", None) or not hero.is_alive or hero.is_inside_building
            or getattr(hero, "layer", 0) or hero.state not in (HeroState.IDLE, HeroState.MOVING)
            or hero.health_percent < config.STORY_MIN_HEALTH or hero.hunger_urgent
            or getattr(hero, "_lair_hunt", None) or getattr(hero, "llm_move_request", None)
            or lair_hunting._priority_commitment(hero, view, now)):
        return False
    target = hero.target
    if target is not None and (not isinstance(target, dict)
                               or target.get("type") not in ("patrol", "explore_frontier")
                               or target.get("direction") or target.get("autonomous_site")):
        return False
    return not hero.should_go_home_to_rest()


def stop_walking(hero):
    """An invalidated lead must not cancel a superseding order or combat."""
    if isinstance(hero.target, dict) and hero.target.get("hero_plan"):
        hero.target = None
        hero.target_position = None
        if hero.state == HeroState.MOVING:
            hero.state = HeroState.IDLE


def pursue_plan(ai, hero, view, now: int) -> bool:
    trip = getattr(hero, "_personal_plan", None)
    if trip is None or trip.phase == "asking" or not available(hero, view, now):
        return False
    if not trip.lead.valid(view.buildings) or now >= trip.until:
        stop_walking(hero)
        return False

    # A live, eligible player bounty wins over a personal outing. The plan
    # survives the detour, as it does a defense alarm or short recovery.
    if view.bounties and hero.state == HeroState.IDLE and ai.bounty_behavior.maybe_take_bounty(ai, hero, view):
        return True
    hero.pending_llm_decision = False
    hero._llm_request_stamp = None
    if hero is trip.leader and trip.phase == "supply":
        market = shopping.find_marketplace_with_potions(view.buildings)
        if market and not trip.tried_market and not hero.potions and not shopping.shop_cooldown_active(hero):
            affordable = any(i["type"] == "potion" and i["price"] <= hero.gold
                             for i in market.get_available_items())
            if affordable:
                trip.tried_market = True
                shopping.go_shopping(ai, hero, "Health Potion", view)
                return True
        trip.advance("meet" if trip.friend else "out", now)

    destination = trip.destination(hero)
    if not destination:
        return False
    if hero.distance_to(*destination) <= config.TILE_SIZE * 1.35:
        stop_walking(hero)
        # Brief waits are interruptible by the ordinary movement/engage reflex.
        if any(e.is_alive and getattr(e, "layer", 0) == hero.layer
               and hero.distance_to(e.x, e.y) < 3 * config.TILE_SIZE for e in view.enemies):
            return False
        if hero.state == HeroState.MOVING:
            hero.target = hero.target_position = None
            hero.state = HeroState.IDLE
        return True
    if hero.state != HeroState.MOVING or not isinstance(hero.target, dict) or (
            not hero.target.get("hero_plan") or hero.target_position != destination):
        hero.set_target_position(*destination)
        hero.target = {"type": "patrol", "hero_plan": True}
        ai.set_intent(hero, "on_expedition")
        ai.record_decision(hero, action="expedition", reason=hero.story_plan,
                           source=trip.source, intent="on_expedition")
        if hero is trip.leader and trip.announced != trip.phase:
            trip.announced = trip.phase
            daily_life.announce_commitment(view, hero, now_ms=now, motive="expedition",
                                         phrase=hero.story_plan, bark=trip.bark(), reason=trip.phase)
    # Keep current collision, pathing, threat response and stuck recovery.
    ai.handle_moving(hero, view)
    return True
