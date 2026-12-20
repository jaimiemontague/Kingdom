"""Read-only descriptions for the objects a player can inspect inside a building."""
from __future__ import annotations

from dataclasses import dataclass

import config
from game.content import items
from game.content.buildings import BUILDING_DEFS
from game.entities.buildings.base import castle_tier, castle_tier_gates
from game.ui.building_renderers import normalize_building_type_key


@dataclass(frozen=True)
class Exhibit:
    icon: str
    name: str
    source: str
    description: str
    stat: str = ""
    price: str = ""


def _stock_entry(kind: str, stock: dict) -> Exhibit:
    # Prices and bonuses belong to this shop. The registry only supplies context.
    item = items.ITEMS.get(stock.get("id")) or items.find_by_name(stock["name"])
    key = item.item_id if item else stock["name"]
    category = stock["type"].title()
    if kind == "blacksmith" and key in items.BLACKSMITH_WEAPON_RESEARCH_STOCK:
        source = "Tier 2  ·  Weapon Upgrades"
    elif kind == "blacksmith" and key in items.BLACKSMITH_ARMOR_RESEARCH_STOCK:
        source = "Tier 2  ·  Armor Upgrades"
    elif kind == "blacksmith" and key in items.BLACKSMITH_BASE_STOCK:
        source = f"Tier 1  ·  Standard {category}"
    elif key == "healing_potion":
        source = "Potion research  ·  Consumable"
    else:
        source = f"{item.rarity.title()}  ·  {category}" if item else category
        if stock.get("style"):
            source += f"  ·  {stock['style'].title()}"

    stat = ""
    if "attack" in stock:
        stat = f"+{stock['attack']} attack"
    elif "defense" in stock:
        stat = f"+{stock['defense']} defense"
    elif "effect" in stock:
        stat = f"Heals {stock['effect']} HP"
    return Exhibit(key, stock["name"], source, item.flavor if item else "", stat,
                   f"{stock['price']} gold")


def exhibits(building) -> tuple[Exhibit, ...]:
    """Only show stock the hero shopping code can actually see, in shop order."""
    kind = normalize_building_type_key(building.building_type)
    if hasattr(building, "get_available_items"):
        return tuple(_stock_entry(kind, item) for item in building.get_available_items())

    result = []
    if kind == "inn":
        result.append(Exhibit("ale", "The taproom", "Innkeeper",
                              "The innkeeper collects a fee when a hero arrives.",
                              "Entry fee", f"{config.INN_ENTRY_FEE} gold"))
    definition = BUILDING_DEFS.get(kind)
    if definition and definition.hero_class and hasattr(building, "max_heroes"):
        recruit = definition.hero_class
        result.append(Exhibit(recruit, f"{recruit.title()} recruitment", "Hiring hall",
                              "Hire from the building panel." if building.can_hire() else "All places are filled.",
                              f"{building.heroes_hired} / {building.max_heroes} hired",
                              f"{config.HERO_HIRE_COST} gold"))
    if hasattr(building, "rest_recovery_rate"):
        # HeroRestMixin accumulates 50 times the building rate each sim second.
        fee = f"{config.INN_LOITER_FEE_GOLD_PER_SEC:g} gold / sec" if kind == "inn" else ""
        result.append(Exhibit("bed", "Guest rooms" if kind == "inn" else "Rest quarters",
                              "Recovery", "Heroes recover health while resting here.",
                              f"+{building.rest_recovery_rate * 50:g} HP / sec", fee))
    if kind == "trading_post" and hasattr(building, "income_amount"):
        result.append(Exhibit("gold", "Caravan trade", "Trading post",
                              f"Caravans have brought in {building.total_income_generated} gold.",
                              f"Every {building.income_interval:g} sec", f"{building.income_amount} gold"))
    if kind == "guardhouse" and hasattr(building, "arrow_damage"):
        result.append(Exhibit("long_bow", "Arrow slits", "Garrison",
                              f"The watch fires every {building.arrow_cooldown_sec:g} seconds while in range.",
                              f"{building.arrow_damage} damage / arrow",
                              f"{building.attack_range / config.TILE_SIZE:g} tiles"))
    if kind == "food_stand":
        result.append(Exhibit("meal", "Hot meal", "Food stand", "Hungry heroes stop here for a meal.",
                              price=f"{config.FOOD_MEAL_COST_GOLD} gold"))
    if kind in ("house", "farm") and hasattr(building, "tax_per_minute"):
        result.append(Exhibit("gold", "Local taxes", "Tax collector",
                              f"{building.stored_tax_gold} gold awaits collection.",
                              f"{building.tax_per_minute:g} gold / min"))
    if kind == "herald_post":
        result.append(Exhibit("dispatch", "Quest notices", "Royal herald",
                              "Create a quest from the Herald's Post to give heroes a new objective."))
    if kind in ("castle", "palace"):
        tier = castle_tier(building)
        gates = castle_tier_gates(tier)
        result.append(Exhibit("gold", "Royal household", f"Tier {tier}",
                              f"Room for {gates['max_peasants']} peasants and {gates['max_castle_guards']} castle guards.",
                              f"{building.hp} / {building.max_hp} HP"))
    if getattr(building, "is_lair", False):
        result.append(Exhibit("gold", "Hidden spoils", f"Threat level {building.threat_level}",
                              "Defeat the lair to claim its hoard.", price=f"{building.stash_gold} gold"))
    if getattr(building, "poi_def", None):
        site = building.poi_def
        result.append(Exhibit(kind, site.display_name, site.interaction_type.title(),
                              site.description.partition(". ")[0].rstrip(".") + ".",
                              f"Difficulty {site.difficulty_tier}"))
    return tuple(result)
