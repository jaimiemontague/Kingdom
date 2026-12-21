"""
Shared hiring/tax behavior for hero-recruiting buildings.
"""

import config
from .base import is_temple_building_type
from .types import BuildingType


def hero_capacity(building_type) -> int:
    if building_type == BuildingType.WIZARD_GUILD or is_temple_building_type(building_type):
        return config.TEMPLE_AND_WIZARD_MAX_HEROES
    return config.GUILD_MAX_HEROES


class TaxStashMixin:
    """Mixin for buildings that hold taxable gold until TaxCollector collects."""

    def _init_tax_stash(self) -> None:
        self.stored_tax_gold = 0

    @property
    def has_tax_stash_data(self) -> bool:
        """WK61-R6: True when hold-G overlay may read ``stored_tax_gold`` (including $0)."""
        return True

    def get_overlay_tax_gold(self) -> int:
        """Taxable gold for hold-G overlay; 0 when empty, never None."""
        return int(getattr(self, "stored_tax_gold", 0) or 0)

    def add_tax_gold(self, amount: int) -> None:
        self.stored_tax_gold += int(amount)

    def collect_taxes(self) -> int:
        amount = int(self.stored_tax_gold)
        self.stored_tax_gold = 0
        return amount


class HiringBuilding(TaxStashMixin):
    """Mixin for building types that can hire heroes and store tax gold."""

    def _init_hiring_state(self) -> None:
        self._init_tax_stash()
        self.heroes_hired = 0
        self.max_heroes = hero_capacity(self.building_type)
        self.rest_recovery_rate = config.GUILD_REST_RECOVERY_RATE

    def can_hire(self) -> bool:
        """WK60: Returns False when guild has reached its hero cap."""
        return self.heroes_hired < self.max_heroes

    def hire_hero(self) -> None:
        if self.can_hire():
            self.heroes_hired += 1

    def on_hero_death(self) -> None:
        self.release_slot()

    def release_slot(self) -> None:
        """Release one membership or construction reservation."""
        if self.heroes_hired > 0:
            self.heroes_hired -= 1
