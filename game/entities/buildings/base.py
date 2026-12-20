"""
Core building primitives and shared research state.
"""

from dataclasses import dataclass

# Monotonic entity ID allocation (deterministic: follows construction order).
_next_building_id = 0


def _allocate_building_id() -> str:
    global _next_building_id
    _next_building_id += 1
    return f"b{_next_building_id:08d}"


from config import (
    BUILDING_COLORS,
    BUILDING_COSTS,
    BUILDING_MAX_OCCUPANTS,
    BUILDING_SIZES,
    TILE_SIZE,
)
from game.sim.timebase import now_ms as sim_now_ms

from game.events import GameEventType

from .types import BuildingType

#
# Kingdom-wide research unlocks
# -----------------------------
# NOTE: This is intentionally lightweight (in-process) state. Libraries mirror this so
# research behaves like a global tech tree and can't be purchased repeatedly across
# multiple libraries in a single run.
#
RESEARCH_UNLOCKS = {
    "Advanced Healing": False,
    "Fire Magic": False,
    "Defensive Spells": False,
    "Weapon Upgrades": False,
    "Armor Upgrades": False,
}


@dataclass(frozen=True)
class BuildingRect:
    """Lightweight rectangle helper used for building hit tests."""

    x: float
    y: float
    width: float
    height: float

    def collidepoint(self, px: float, py: float) -> bool:
        return (self.x <= px < (self.x + self.width)) and (self.y <= py < (self.y + self.height))


def is_research_unlocked(name: str) -> bool:
    return bool(RESEARCH_UNLOCKS.get(name, False))


def unlock_research(name: str) -> None:
    if name in RESEARCH_UNLOCKS:
        RESEARCH_UNLOCKS[name] = True


# ---------------------------------------------------------------------------
# WK159 item 5 — Castle tier contract ("Upgrade Castle" revives the coded
# Palace upgrade; costs and per-tier peasant/collector/guard/HP values are the
# EXISTING Palace contract verbatim: special.py Palace.upgrade (L1 2/1/0/500,
# L2 $500 -> 4/2/1/750, L3 $1000 -> 6/3/2/1000). New W7 gates (guild count /
# temple variants / decree slots) restrict NEW builds only — a base that
# already exceeds a cap keeps everything it has (no retroactive restrictions).
# ---------------------------------------------------------------------------
CASTLE_MAX_TIER = 3

CASTLE_TIER_CONTRACT: dict[int, dict] = {
    1: {
        "upgrade_cost": 500,       # cost to reach tier 2 (Palace parity)
        "max_hp": 500,             # Castle.__init__ parity
        "max_peasants": 2,         # == today's hard-coded SimEngine baseline
        "max_tax_collectors": 1,   # declared cap (dormant in the Palace contract too)
        "max_castle_guards": 0,
        "max_guilds": 4,           # NEW W7 gate: hero guilds (warrior/ranger/rogue/wizard)
        "max_temples": 1,          # NEW W7 gate: temple-family buildings
        "decree_slots": 1,
    },
    2: {
        "upgrade_cost": 1000,      # cost to reach tier 3 (Palace parity)
        "max_hp": 750,
        "max_peasants": 4,
        "max_tax_collectors": 2,
        "max_castle_guards": 1,
        "max_guilds": 6,
        "max_temples": 2,
        "decree_slots": 1,
    },
    3: {
        "upgrade_cost": 0,         # max tier
        "max_hp": 1000,
        "max_peasants": 6,
        "max_tax_collectors": 3,
        "max_castle_guards": 2,
        "max_guilds": 99,
        "max_temples": 99,
        "decree_slots": 2,
    },
}

# Building-type families the tier gates count. Guild gate counts the four hero
# guilds (the Temple hires clerics but is gated by the temple family below).
CASTLE_GATED_GUILD_TYPES = frozenset(
    {"warrior_guild", "ranger_guild", "rogue_guild", "wizard_guild"}
)


def castle_tier(castle) -> int:
    """Authoritative castle tier: ``castle.level`` defaulting to 1 (pre-WK159 castles)."""
    try:
        return max(1, min(CASTLE_MAX_TIER, int(getattr(castle, "level", 1) or 1)))
    except (TypeError, ValueError):
        return 1


def castle_tier_gates(level: int) -> dict:
    """The frozen gate/cap values for a tier (copy — callers may not mutate the table)."""
    return dict(CASTLE_TIER_CONTRACT.get(int(level), CASTLE_TIER_CONTRACT[1]))


def is_temple_building_type(building_type) -> bool:
    bt = str(getattr(building_type, "value", building_type) or "").lower()
    return bt == "temple" or bt.startswith("temple_")


def is_gated_guild_building_type(building_type) -> bool:
    bt = str(getattr(building_type, "value", building_type) or "").lower()
    return bt in CASTLE_GATED_GUILD_TYPES


class Building:
    """Base class for all buildings."""

    def __init__(self, grid_x: int, grid_y: int, building_type: BuildingType | str):
        self.entity_id: str = _allocate_building_id()
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.building_type = building_type
        self.size = BUILDING_SIZES.get(building_type, (1, 1))
        self.color = BUILDING_COLORS.get(building_type, (128, 128, 128))
        self.cost = BUILDING_COSTS.get(building_type, 100)
        self.hp = 200
        self.max_hp = 200
        self.last_damage_time_ms = None  # pygame ticks when last damaged (for "under attack" behavior)
        self.placed_time_ms = sim_now_ms()

        # Construction state (used for newly placed buildings).
        # Default: existing/starting buildings are fully constructed and targetable.
        self.is_constructed = True
        self.construction_started = True
        self._work_accum = 0.0  # fractional HP accumulator for build/repair work

        # Universal occupancy (Sprint 1 Chronos): all buildings track occupants.
        self.occupants: list = []
        self.max_occupants: int = BUILDING_MAX_OCCUPANTS.get(
            getattr(building_type, "value", building_type), 8
        )
        self._event_bus = None  # Set by engine for EventBus emit on enter/exit

        # WK15: Timed research (optional; used by Marketplace, Blacksmith, Library).
        self.research_in_progress = None  # str key or None
        self.research_started_ms = 0
        self.research_duration_ms = 0

    def advance_research(self, now_ms: int) -> None:
        """Override in subclasses that support timed research. Base: no-op."""
        pass

    @property
    def research_progress_0_to_1(self) -> float | None:
        """Progress of current research (0.0–1.0) for UI progress bar; None if none in progress."""
        if not self.research_in_progress or self.research_duration_ms <= 0:
            return None
        now = sim_now_ms()
        elapsed = now - self.research_started_ms
        if elapsed >= self.research_duration_ms:
            return 1.0
        return min(1.0, max(0.0, elapsed / self.research_duration_ms))

    @property
    def world_x(self) -> float:
        return self.grid_x * TILE_SIZE

    @property
    def world_y(self) -> float:
        return self.grid_y * TILE_SIZE

    @property
    def center_x(self) -> float:
        return self.world_x + (self.size[0] * TILE_SIZE) / 2

    @property
    def center_y(self) -> float:
        return self.world_y + (self.size[1] * TILE_SIZE) / 2

    # Compatibility: many systems treat "targets" as having x/y coordinates.
    # For buildings, use the center point.
    @property
    def x(self) -> float:
        return self.center_x

    @property
    def y(self) -> float:
        return self.center_y

    @property
    def width(self) -> int:
        return self.size[0] * TILE_SIZE

    @property
    def height(self) -> int:
        return self.size[1] * TILE_SIZE

    @property
    def render_state(self) -> "Building":
        """Render accessor used by render-side systems."""
        return self

    def get_rect(self) -> BuildingRect:
        """Get the building's bounding rectangle."""
        return BuildingRect(
            self.world_x, self.world_y,
            self.width, self.height
        )

    def occupies_tile(self, grid_x: int, grid_y: int) -> bool:
        """Check if building occupies a specific grid tile."""
        return (self.grid_x <= grid_x < self.grid_x + self.size[0] and
                self.grid_y <= grid_y < self.grid_y + self.size[1])

    def take_damage(self, amount: int) -> bool:
        """Take damage from an attack. Returns True if destroyed."""
        self.hp = max(0, self.hp - amount)
        self.last_damage_time_ms = sim_now_ms()
        return self.hp <= 0

    @property
    def is_alive(self) -> bool:
        """WK61-BUG-003: Whether this building has HP remaining. Used by enemy retargeting."""
        return self.hp > 0

    def get_hp_state(self) -> dict[str, int]:
        """Expose HP for selection/UI/renderer state (WK61-R4-BUG-006)."""
        return {
            "hp": int(getattr(self, "hp", 0) or 0),
            "max_hp": int(getattr(self, "max_hp", 0) or 0),
        }

    @property
    def has_tax_stash_data(self) -> bool:
        """WK61-R6: False when building does not participate in hold-G tax overlay."""
        return False

    def get_overlay_tax_gold(self) -> int | None:
        """Taxable gold for hold-G overlay; None when this building has no tax stash field."""
        return None

    @property
    def is_targetable(self) -> bool:
        """Whether enemies can attack this building."""
        if self.hp <= 0:
            return False
        if self.building_type == BuildingType.CASTLE:
            return True
        return bool(self.construction_started)

    @property
    def construction_progress(self) -> float:
        """
        Build progress for staged construction visuals (WK32): 0.0 at placement, 1.0 when fully built.

        Derived from existing HP build curve (no new RNG): unconstructed buildings rise from hp=1 to max_hp;
        damaged-but-built buildings read as 1.0 (repair does not rewind this metric).
        """
        if getattr(self, "is_constructed", True):
            return 1.0
        mh = int(self.max_hp)
        if mh <= 1:
            return 1.0 if self.hp >= mh else 0.0
        span = float(mh - 1)
        raw = (float(self.hp) - 1.0) / span
        return min(1.0, max(0.0, raw))

    def mark_unconstructed(self):
        """Set this building to its just-placed construction state."""
        self.is_constructed = False
        self.construction_started = False
        self.hp = 1
        self._work_accum = 0.0

    def start_construction(self):
        """Called when a peasant starts building; becomes targetable immediately."""
        self.construction_started = True

    def apply_work(self, dt: float, percent_per_sec: float = 0.01) -> bool:
        """
        Apply build/repair work while a peasant is adjacent.

        Increases HP by (percent_per_sec * max_hp) per second until full.
        Returns True if building is now fully repaired/constructed.
        """
        # Import after entity registry initialization (systems also imports lairs).
        from game.systems.pathfinding import invalidate_blocked_cache

        if self.hp >= self.max_hp:
            self.hp = self.max_hp
            if not self.is_constructed:
                invalidate_blocked_cache()
            self.is_constructed = True
            return True

        # Accumulate fractional work and apply integer HP increases.
        self._work_accum += self.max_hp * percent_per_sec * dt
        add = int(self._work_accum)
        if add > 0:
            self._work_accum -= add
            self.hp = min(self.max_hp, self.hp + add)

        if self.hp >= self.max_hp:
            self.hp = self.max_hp
            if not self.is_constructed:
                invalidate_blocked_cache()
            self.is_constructed = True
            return True

        return False

    @property
    def is_damaged(self) -> bool:
        """Check if building has taken any damage."""
        return self.hp < self.max_hp

    @property
    def is_under_attack(self) -> bool:
        """True if the building was damaged recently (prevents permanent 'defend forever')."""
        if self.last_damage_time_ms is None:
            return False
        return (sim_now_ms() - self.last_damage_time_ms) < 3000

    @property
    def is_fully_repaired(self) -> bool:
        """Check if building is at full health."""
        return self.hp >= self.max_hp

    def set_event_bus(self, event_bus) -> None:
        """Set EventBus for emitting hero_entered_building / hero_exited_building (called by engine)."""
        self._event_bus = event_bus

    def on_hero_enter(self, hero) -> None:
        """Track hero as occupant; emit event. Call from hero when entering."""
        if hero in self.occupants:
            return
        # Zero visitor slots excludes casual visits at selection time. A hero
        # actually sheltering here still needs a roster entry and a safe exit.
        if self.is_full():
            return
        self.occupants.append(hero)
        # Both brief visits and rest come through here. A prior home deposit
        # leaves no reserved gold to transfer a second time.
        if hasattr(hero, "transfer_taxes_to"):
            hero.transfer_taxes_to(self)
        if self._event_bus is not None:
            self._event_bus.emit({
                "type": GameEventType.HERO_ENTERED_BUILDING.value,
                "hero": hero,
                "hero_id": str(getattr(hero, "hero_id", "") or ""),
                "building": self,
            })

    def on_hero_exit(self, hero) -> None:
        """Remove hero from occupants; emit event. Call from hero when leaving."""
        try:
            self.occupants.remove(hero)
            if self._event_bus is not None:
                self._event_bus.emit({
                    "type": GameEventType.HERO_EXITED_BUILDING.value,
                    "hero": hero,
                    "building": self,
                })
        except ValueError:
            pass

    def get_occupant_count(self) -> int:
        return len(self.occupants)

    def is_full(self) -> bool:
        return self.max_occupants > 0 and len(self.occupants) >= self.max_occupants
