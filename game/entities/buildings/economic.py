"""
Economic building entities.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from config import (
    INN_ENTRY_FEE,
    INN_REST_RECOVERY_RATE,
    MARKETPLACE_PASSIVE_TAX_INTERVAL_MS,
    MARKETPLACE_PASSIVE_TAX_MAX,
    MARKETPLACE_PASSIVE_TAX_MIN,
    MARKETPLACE_UPGRADE_COST,
    MARKETPLACE_UPGRADE_RATE_MULT,
    RESEARCH_POTIONS_DURATION_MS,
    POTION_RESEARCH_COST,
    RESEARCH_DURATION_MS_PER_100_GOLD,
    TRADING_POST_INCOME_INTERVAL_SEC,
)
from game.content import items as items_registry
from game.sim.determinism import get_rng
from game.sim.timebase import now_ms as sim_now_ms

from .base import Building, is_research_unlocked, unlock_research
from .hiring_mixin import TaxStashMixin
from .types import BuildingType

if TYPE_CHECKING:
    from game.entities.hero import Hero


class Marketplace(TaxStashMixin, Building):
    """Building where heroes can buy items."""

    def __init__(self, grid_x: int, grid_y: int):
        super().__init__(grid_x, grid_y, BuildingType.MARKETPLACE)
        self._init_tax_stash()
        self.income_upgraded = False
        self._passive_tax_next_ms = int(sim_now_ms()) + self.passive_tax_interval_ms
        self.potions_researched = True
        self.potion_price = 15
        # WK131: stock sourced from the item registry. to_shop_dict reproduces
        # the pre-WK131 hardcoded dicts exactly (same names/types/styles/prices/
        # stats), so visible shop stock is unchanged for existing saves/tests.
        self.items = [items_registry.to_shop_dict(item_id) for item_id in items_registry.MARKETPLACE_STOCK]

    @property
    def passive_tax_interval_ms(self) -> int:
        rate = MARKETPLACE_UPGRADE_RATE_MULT if self.income_upgraded else 1.0
        return max(1, round(MARKETPLACE_PASSIVE_TAX_INTERVAL_MS / rate))

    def can_upgrade(self) -> bool:
        return self.is_constructed and self.hp > 0 and not self.income_upgraded

    def get_upgrade_cost(self) -> int:
        return MARKETPLACE_UPGRADE_COST

    def upgrade(self, economy) -> bool:
        """Accelerate only this market, preserving progress toward its next payment."""
        cost = self.get_upgrade_cost()
        if not self.can_upgrade() or economy.player_gold < cost:
            return False
        now = int(sim_now_ms())
        remaining = max(0, self._passive_tax_next_ms - now)
        old_interval = self.passive_tax_interval_ms
        economy.player_gold -= cost
        self.income_upgraded = True
        self._passive_tax_next_ms = now + round(remaining * self.passive_tax_interval_ms / old_interval)
        return True

    def get_available_items(self) -> list:
        """Get list of items available for purchase."""
        items = self.items.copy()
        # Add potions if researched
        if self.potions_researched:
            items.insert(0, items_registry.to_shop_dict("healing_potion", price=self.potion_price))
        return items

    def can_sell_potions(self) -> bool:
        """Check if marketplace can sell potions."""
        return self.potions_researched

    def start_research_potions(self, economy) -> bool:
        """Start timed potions research (wk15). Deducts gold and starts timer; completion in advance_research."""
        if self.potions_researched or getattr(self, "research_in_progress", None):
            return False
        if economy.player_gold < POTION_RESEARCH_COST:
            return False
        economy.player_gold -= POTION_RESEARCH_COST
        self.research_in_progress = "potions"
        self.research_started_ms = sim_now_ms()
        self.research_duration_ms = RESEARCH_POTIONS_DURATION_MS
        return True

    def advance_research(self, now_ms: int) -> None:
        """Complete potions research when timer elapses."""
        if getattr(self, "research_in_progress", None) != "potions":
            return
        if now_ms - self.research_started_ms < self.research_duration_ms:
            return
        self.potions_researched = True
        self.research_in_progress = None
        self.research_started_ms = 0
        self.research_duration_ms = 0

    @property
    def research_progress(self) -> float:
        if not getattr(self, "research_in_progress", None):
            return 0.0
        elapsed = sim_now_ms() - getattr(self, "research_started_ms", 0)
        duration = getattr(self, "research_duration_ms", 1)
        return max(0.0, min(1.0, float(elapsed) / float(duration)))

    def update(self, dt: float, economy=None) -> None:
        """WK61-R11: passive taxable income accrues into stored_tax_gold."""
        _ = (dt, economy)
        if not getattr(self, "is_constructed", True):
            return
        if self.hp <= 0:
            return
        now_ms = int(sim_now_ms())
        if now_ms < self._passive_tax_next_ms:
            return
        rng = get_rng("market_passive_tax")
        amount = rng.randint(MARKETPLACE_PASSIVE_TAX_MIN, MARKETPLACE_PASSIVE_TAX_MAX)
        self.add_tax_gold(amount)
        self._passive_tax_next_ms = now_ms + self.passive_tax_interval_ms


class Blacksmith(TaxStashMixin, Building):
    """Building where heroes can upgrade weapons and armor."""

    def __init__(self, grid_x: int, grid_y: int):
        super().__init__(grid_x, grid_y, BuildingType.BLACKSMITH)
        self._init_tax_stash()
        self.upgrades_sold = 0
        self.researched_items = []

        # Research options (similar to Library pattern) — $200 each
        self.available_research = [
            {"name": "Weapon Upgrades", "cost": 200, "researched": is_research_unlocked("Weapon Upgrades")},
            {"name": "Armor Upgrades", "cost": 200, "researched": is_research_unlocked("Armor Upgrades")},
        ]

        # Mirror global unlocks into this instance for display/UX
        for item in self.available_research:
            if item["researched"]:
                self.researched_items.append(item["name"])

        # WK131: stock sourced from the item registry at the blacksmith discount
        # (40% below marketplace price — reproduces the pre-WK131 hardcoded
        # prices exactly: Iron Sword 48, Leather 36, Steel 90, Mithril 150,
        # Chain 72, Plate 120).
        def _smith_dict(item_id: str) -> dict:
            item = items_registry.get_item(item_id)
            return items_registry.to_shop_dict(item_id, price=item.blacksmith_price)

        # Base items (always available) — prices 40% lower
        self.base_items = [_smith_dict(i) for i in items_registry.BLACKSMITH_BASE_STOCK]

        # Upgraded items (gated by research) — prices 40% lower
        self.upgraded_weapons = [_smith_dict(i) for i in items_registry.BLACKSMITH_WEAPON_RESEARCH_STOCK]

        self.upgraded_armor = [_smith_dict(i) for i in items_registry.BLACKSMITH_ARMOR_RESEARCH_STOCK]

    def can_research(self, research_name: str) -> bool:
        """Check if a research can be performed."""
        if is_research_unlocked(research_name):
            return False
        for item in self.available_research:
            if item["name"] == research_name and not item["researched"]:
                return True
        return False

    def research(self, research_name: str, economy, game_state: dict | None = None) -> bool:
        """Start timed research if affordable (wk15); completion happens in advance_research."""
        if hasattr(self, "is_constructed") and not self.is_constructed:
            return False
        if is_research_unlocked(research_name):
            return False
        if getattr(self, "research_in_progress", None):
            return False
        for item in self.available_research:
            if item["name"] == research_name and not item["researched"]:
                cost = item.get("cost", 300)
                if economy.player_gold >= cost:
                    economy.player_gold -= cost
                    self.research_in_progress = research_name
                    self.research_started_ms = sim_now_ms()
                    self.research_duration_ms = (cost // 100) * RESEARCH_DURATION_MS_PER_100_GOLD
                    if self.research_duration_ms < 10_000:
                        self.research_duration_ms = 10_000
                    return True
        return False

    def advance_research(self, now_ms: int) -> None:
        """Complete blacksmith research when timer elapses."""
        key = getattr(self, "research_in_progress", None)
        if not key:
            return
        if now_ms - self.research_started_ms < self.research_duration_ms:
            return
        for item in self.available_research:
            if item["name"] == key and not item.get("researched", False):
                item["researched"] = True
                self.researched_items.append(key)
                unlock_research(key)
                break
        self.research_in_progress = None
        self.research_started_ms = 0
        self.research_duration_ms = 0

    @property
    def research_progress(self) -> float:
        if not getattr(self, "research_in_progress", None):
            return 0.0
        elapsed = sim_now_ms() - getattr(self, "research_started_ms", 0)
        duration = getattr(self, "research_duration_ms", 1)
        return max(0.0, min(1.0, float(elapsed) / float(duration)))

    def get_available_items(self) -> list:
        """Get list of items available for purchase (gated by research)."""
        items = self.base_items.copy()

        # Add upgraded weapons if researched
        if is_research_unlocked("Weapon Upgrades"):
            items.extend(self.upgraded_weapons)

        # Add upgraded armor if researched
        if is_research_unlocked("Armor Upgrades"):
            items.extend(self.upgraded_armor)

        return items

    def has_upgrades_available(self) -> bool:
        """Check if any upgrades are available (researched and affordable for heroes)."""
        return is_research_unlocked("Weapon Upgrades") or is_research_unlocked("Armor Upgrades")

    def on_hero_enter(self, hero: Hero) -> None:
        """Track occupants so hero physically enters (disappears from map) like Inn. WK18-BUG-001."""
        super().on_hero_enter(hero)

    def on_hero_exit(self, hero: Hero) -> None:
        """Remove hero from occupants when they leave."""
        super().on_hero_exit(hero)


class Inn(Building):
    """Building where heroes can rest and recover HP faster."""

    def __init__(self, grid_x: int, grid_y: int):
        super().__init__(grid_x, grid_y, BuildingType.INN)
        self.rest_recovery_rate = INN_REST_RECOVERY_RATE  # WK61-TUNE-003: 7x healing in inns (was 0.02)
        self.drink_income_gold = 0

    @property
    def heroes_resting(self) -> list:
        """Backward compatibility: same as base class occupants."""
        return self.occupants

    @property
    def gold_earned_from_drinks(self) -> int:
        """Backward compatibility for panel display."""
        return int(getattr(self, "drink_income_gold", 0))

    @gold_earned_from_drinks.setter
    def gold_earned_from_drinks(self, value: int) -> None:
        """Allow AI/other code to set via setattr (writes to drink_income_gold)."""
        self.drink_income_gold = max(0, int(value))

    def on_hero_enter(self, hero: Hero) -> None:
        """Track heroes currently inside the inn; deduct entry fee. WK18-FEAT-002."""
        super().on_hero_enter(hero)
        # Temporary residents can come home and recover even when penniless.
        if getattr(hero, "displaced_from", None) and hero.home_building is self:
            hero.needs_inn_check_in = False
            return
        entry_fee = max(0, int(getattr(hero, "gold", 0)))
        entry_fee = min(entry_fee, INN_ENTRY_FEE)
        if entry_fee > 0:
            hero.gold -= entry_fee
            self.drink_income_gold += entry_fee

    def on_hero_exit(self, hero: Hero) -> None:
        """Remove hero from current inn occupants when they leave."""
        super().on_hero_exit(hero)

    def record_drink_purchase(self, amount: int) -> None:
        """Accumulate gold earned from hero drink purchases."""
        self.drink_income_gold += max(0, int(amount))


class TradingPost(Building):
    """Building that generates passive income through trade caravans."""

    def __init__(self, grid_x: int, grid_y: int):
        super().__init__(grid_x, grid_y, BuildingType.TRADING_POST)
        self.income_timer = 0.0
        self.income_interval = TRADING_POST_INCOME_INTERVAL_SEC
        self.income_amount = 10  # Gold per interval
        self.total_income_generated = 0

    def update(self, dt: float, economy):
        """Update income generation."""
        if not self.is_constructed:
            return

        self.income_timer += dt
        if self.income_timer >= self.income_interval:
            self.income_timer = 0.0
            economy.player_gold += self.income_amount
            self.total_income_generated += self.income_amount
