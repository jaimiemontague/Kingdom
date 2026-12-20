"""Health emergencies, ordinary retreats and deferred building tasks."""

from __future__ import annotations

from typing import TYPE_CHECKING

import config
from ai.decision_moments import _MOMENT_LOW_HP
from config import TILE_SIZE
from game.entities.buildings.base import is_temple_building_type
from game.entities.hero import HeroState
from game.sim.determinism import get_rng
from game.systems.navigation import best_adjacent_tile, get_pathfinding_budget

from ai.behaviors.movement import (
    at_building, building_open_for_visit, exterior_destination, repaired_destination_reached,
)

if TYPE_CHECKING:
    from ai.basic_ai import BasicAI


def _healing_shelters(hero, view):
    """Keep a usable route, otherwise try the closest safe rest sites first."""
    route = getattr(hero, "_ai_exterior_route", None)
    current = route.building if route and route.mode == "emergency" and route.point else None
    sites = []
    for building in view.buildings:
        kind = getattr(building, "building_type", None)
        can_rest = (building is hero.home_building or kind == "castle"
                    or (kind == "inn" and hero.gold > config.INN_ENTRY_FEE)
                    or is_temple_building_type(kind))
        if not can_rest or not building_open_for_visit(hero, building, shelter=True):
            continue
        if building is current:
            yield building
        else:
            sites.append(building)
    yield from sorted(sites, key=lambda b: hero.distance_to(b.center_x, b.center_y))


def try_emergency_retreat(ai: "BasicAI", hero, dt: float, view) -> bool:
    """Don't wait for a decision cooldown or let a defense order undo a lifesaving retreat."""
    hp = getattr(hero, "health_percent", 1.0)
    if hp > config.HERO_EMERGENCY_RETREAT_HP_FRACTION and not (
        hero.state == HeroState.RESTING and hp < _MOMENT_LOW_HP
    ):
        return False
    if getattr(hero, "layer", 0) != 0 or getattr(hero, "_pending_building_exit", None):
        return False
    if hero.state == HeroState.RESTING:
        # Don't run back into a siege immediately after healing a single point.
        # A direct hit on this shelter still forces an exit in handle_resting.
        ai.handle_resting(hero, dt, view)
        return True
    if hero.is_inside_building or getattr(hero, "pending_task", None):
        return False
    if getattr(hero, "potions", 0) > 0 and hero.use_potion():
        if hero.health_percent > config.HERO_EMERGENCY_RETREAT_HP_FRACTION:
            return False

    for shelter in _healing_shelters(hero, view):
        arrived = at_building(hero, shelter)
        point = None
        if not arrived:
            point = exterior_destination(
                hero, view.world, view.buildings, shelter,
                (shelter.center_x, shelter.center_y), mode="emergency",
            )
            if point is None and not get_pathfinding_budget().budget_available():
                # A busy tick isn't proof there's no escape. Aim at a legal
                # perimeter tile until a route can be planned next tick.
                tile = best_adjacent_tile(view.world, view.buildings, shelter, hero.x, hero.y)
                if tile:
                    point = ((tile[0] + 0.5) * TILE_SIZE, (tile[1] + 0.5) * TILE_SIZE)
            if point is None:
                continue
        if hero.state != HeroState.RETREATING:
            ai.record_decision(
                hero, action="retreat_to_heal", reason="Critically wounded, taking shelter",
                intent="returning_to_safety", source="system",
            )
        hero.pending_llm_decision = False
        hero.llm_move_request = None
        hero.target = None
        hero._target_commit_until_ms = 0
        hero.target_position = point
        hero.state = HeroState.RETREATING
        if arrived:
            if shelter is hero.home_building or shelter.building_type == "castle":
                hero.transfer_taxes_to_home()
            hero.start_resting_at_building(shelter)
        return True
    return False


def handle_retreating(ai: "BasicAI", hero, view) -> None:
    """Handle retreating state - flee to safety."""
    buildings = view.buildings
    world = getattr(view, "world", None)

    # V1.3 extension: use potion during retreat if available and health is low.
    if hero.health_percent < 0.7 and hero.potions > 0:
        hero.use_potion()
        ai._debug_log(f"{hero.name} -> using potion while retreating (health={hero.health_percent:.1%})")

    nearest_safe = None
    nearest_dist = float("inf")

    for building in buildings:
        if building.building_type in ["castle", "marketplace"]:
            dist = hero.distance_to(building.center_x, building.center_y)
            if dist < nearest_dist:
                nearest_dist = dist
                nearest_safe = building

    if nearest_safe:
        legacy = (nearest_safe.center_x, nearest_safe.center_y)
        if nearest_dist < TILE_SIZE * 2 or repaired_destination_reached(
            hero, world, buildings, nearest_safe, legacy, mode="retreat",
        ):
            hero.state = HeroState.IDLE
        else:
            hero.target_position = exterior_destination(
                hero, world, buildings, nearest_safe, legacy, mode="retreat",
            )


def finalize_deferred_task(ai: "BasicAI", hero, view) -> None:
    """Run deferred task on pop-out (WK11): shopping purchase, get_drink payment, or clear rest_inn."""
    pending = getattr(hero, "pending_task", None)
    pending_building = getattr(hero, "pending_task_building", None)
    if not pending or not pending_building:
        return
    if pending == "shopping":
        # WK67 Move 6: do_shopping proposes the purchase through the sim-owned
        # synchronous command sink (view.commands), so it takes the AiGameView
        # directly now (it projects its own legacy context for the journey
        # trigger). The view carries no economy/sim/engine.
        ai.shopping_behavior.do_shopping(ai, hero, pending_building, view)
    elif pending == "get_drink":
        rng = get_rng("ai_basic")
        cost = int(rng.randint(5, 10))
        cost = min(cost, hero.gold)
        hero.gold -= cost
        current = getattr(pending_building, "gold_earned_from_drinks", 0)
        setattr(pending_building, "gold_earned_from_drinks", current + cost)
    # rest_inn: nothing to finalize (healing happened while inside)
    setattr(hero, "pending_task", None)
    setattr(hero, "pending_task_building", None)
    hero.state = HeroState.IDLE
