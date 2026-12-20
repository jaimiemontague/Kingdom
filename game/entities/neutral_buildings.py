"""
Neutral (auto-spawned) buildings.

These are not placeable by the player; they appear via NeutralBuildingSystem and
slowly generate taxable income over time.
"""

from __future__ import annotations

from config import BUILDING_SIZES, BUILDING_COLORS, BUILDING_COSTS, NEUTRAL_TAX_BATCH_GOLD, NEUTRAL_TAX_PER_MINUTE
from game.entities.building import Building
from game.entities.buildings.hiring_mixin import TaxStashMixin


class NeutralBuilding(TaxStashMixin, Building):
    """Base for neutral buildings that generate tax passively."""

    is_neutral = True
    is_player_placeable = False

    def __init__(
        self,
        grid_x: int,
        grid_y: int,
        building_type: str,
        *,
        tax_per_minute: float,
        is_constructed: bool = True,
    ):
        super().__init__(grid_x, grid_y, building_type)

        # Ensure config defaults exist (but still allow overrides).
        self.size = BUILDING_SIZES.get(building_type, self.size)
        self.color = BUILDING_COLORS.get(building_type, self.color)
        self.cost = BUILDING_COSTS.get(building_type, 0)

        # Tax storage/collection mirrors guild buildings so TaxCollector can pick it up.
        self._init_tax_stash()
        self._tax_accum = 0.0
        self.tax_per_minute = float(tax_per_minute)

        # Slightly squishier than guilds.
        self.max_hp = 180

        # WK43 Stage 1: neutrals can spawn as unconstructed plots (builder-only).
        self.is_constructed = bool(is_constructed)
        if self.is_constructed:
            self.construction_started = True
            self.hp = self.max_hp
            self.requires_builder_peasant = False
        else:
            self.construction_started = False
            self.hp = 1
            self._work_accum = 0.0
            self.requires_builder_peasant = True

    def update(self, dt: float):
        """
        Generate tax over time.

        Keep fractional payments in `_tax_accum` until the next full batch.
        """
        if self.hp <= 0:
            return
        if not getattr(self, "is_constructed", True):
            return
        batches_per_sec = self.tax_per_minute / (60.0 * NEUTRAL_TAX_BATCH_GOLD)
        self._tax_accum += batches_per_sec * float(dt)
        batches = int(self._tax_accum)
        if batches > 0:
            self._tax_accum -= batches
            self.stored_tax_gold += batches * NEUTRAL_TAX_BATCH_GOLD


class House(NeutralBuilding):
    def __init__(self, grid_x: int, grid_y: int, *, is_constructed: bool = True):
        super().__init__(
            grid_x,
            grid_y,
            "house",
            tax_per_minute=NEUTRAL_TAX_PER_MINUTE["house"],
            is_constructed=is_constructed,
        )


class Farm(NeutralBuilding):
    def __init__(self, grid_x: int, grid_y: int, *, is_constructed: bool = True):
        super().__init__(
            grid_x,
            grid_y,
            "farm",
            tax_per_minute=NEUTRAL_TAX_PER_MINUTE["farm"],
            is_constructed=is_constructed,
        )
        # Farms are larger targets.
        self.max_hp = 220
        if getattr(self, "is_constructed", True):
            self.hp = self.max_hp


class FoodStand(NeutralBuilding):
    def __init__(self, grid_x: int, grid_y: int, *, is_constructed: bool = True):
        super().__init__(
            grid_x,
            grid_y,
            "food_stand",
            tax_per_minute=NEUTRAL_TAX_PER_MINUTE["food_stand"],
            is_constructed=is_constructed,
        )






