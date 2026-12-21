"""
Hero entity with stats, inventory, and AI state machine.
"""
import math
from hashlib import blake2s
from enum import Enum, auto
from typing import TYPE_CHECKING
from game.systems.buffs import Buff
from game.sim.determinism import get_rng, get_sim_seed
from game.sim.timebase import now_ms as sim_now_ms
from game.sim.motion_presentation import mark_motion_transfer
from game.sim.contracts import HeroDecisionRecord  # type hint for Hero.last_decision (set in __init__)
from game.sim.hero_profile import HeroMemoryEntry, KnownPlaceSnapshot  # type hints in __init__
from config import (
    TILE_SIZE, HERO_BASE_HP, HERO_BASE_ATTACK, HERO_BASE_DEFENSE,
    HERO_LEVEL_UP_FULL_HEAL,
    HERO_SPEED, COLOR_BLUE, HUNGER_INTERVAL_MS,
    WIZARD_ATTACK_RANGE_TILES, WIZARD_SPELL_COLOR, WIZARD_SPELL_SIZE_PX,
)
from game.sim.hero_guardrails_tunables import PATH_REPLAN_MIN_INTERVAL_MS
from game.sim.contracts import HeroCaptureState

if TYPE_CHECKING:
    from game.entities.buildings.base import Building


class HeroState(Enum):
    IDLE = auto()
    MOVING = auto()
    FIGHTING = auto()
    SHOPPING = auto()
    RETREATING = auto()
    RESTING = auto()
    DEAD = auto()
    CAPTURED = auto()


# Random hero names
HERO_NAMES = [
    "Brock", "Aria", "Theron", "Lyra", "Gareth", "Mira", "Roland", "Elara",
    "Cedric", "Kira", "Magnus", "Freya", "Aldric", "Seraphina", "Dante", "Nova"
]

_ROMAN_NUMERALS = (
    (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
    (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
)


def _roman(value: int) -> str:
    out = []
    n = int(value)
    for amount, glyph in _ROMAN_NUMERALS:
        while n >= amount:
            out.append(glyph)
            n -= amount
    return "".join(out)


def unique_hero_name(drawn: str, taken) -> str:
    """WK173 S3: resolve a drawn name against the names already used this session.

    Pure and draw-free, so the seeded RNG stream is untouched: returns ``drawn`` if
    it is free; otherwise linear-probes HERO_NAMES from the drawn index to the next
    unused name; once every base name is used, the same probe over "<name> II",
    then "<name> III", ... (``taken`` is only ever membership-tested).
    """
    if drawn not in taken:
        return drawn
    n = len(HERO_NAMES)
    start = HERO_NAMES.index(drawn) if drawn in HERO_NAMES else 0
    rank = 1
    while True:  # terminates: ``taken`` is finite, every rank adds n new candidates
        suffix = "" if rank == 1 else " " + _roman(rank)
        for k in range(n):
            candidate = HERO_NAMES[(start + k) % n] + suffix
            if candidate not in taken:
                return candidate
        rank += 1


_fallback_hero_seq = 0


def _allocate_fallback_hero_id() -> str:
    """Monotonic id when caller did not supply ``hero_id`` (deterministic spawn order)."""
    global _fallback_hero_seq
    _fallback_hero_seq += 1
    return f"h{_fallback_hero_seq:08d}"


# WK71: behavior clusters extracted into MRO-identical mixins. Imported AFTER
# ``HeroState`` is defined above so the mixin modules (which import HeroState
# from this module at load time) resolve without a circular-import error.
from game.entities.hero_rest import HeroRestMixin
from game.entities.hero_economy import HeroEconomyMixin
from game.entities.hero_memory import HeroMemoryMixin


class Hero(HeroRestMixin, HeroEconomyMixin, HeroMemoryMixin):
    """A hero unit controlled by basic AI + LLM decisions."""
    
    def __init__(
        self,
        x: float,
        y: float,
        hero_class: str = "warrior",
        *,
        hero_id: str | None = None,
        name: str | None = None,
        taken_names=None,
    ):
        self.x = x
        self.y = y
        self.hero_class = hero_class
        # Stable profile identity (never ``id(self)``); optional explicit id from engine/tests.
        hid = str(hero_id).strip() if hero_id is not None else ""
        self.hero_id = hid if hid else _allocate_fallback_hero_id()
        # Deterministic (seeded) identity when determinism is enabled.
        if name is not None:
            # An explicit name always wins (taken_names is ignored).
            self.name = str(name)
        else:
            # WK173 S3: exactly ONE seeded draw per unnamed hero, here, as before
            # (RNG stream unchanged); a collision with ``taken_names`` (the
            # session's used names, threaded by the hire sites) resolves with
            # no further draws.
            drawn = get_rng().choice(HERO_NAMES)
            self.name = unique_hero_name(drawn, taken_names) if taken_names else drawn

        self._event_bus: object | None = None  # WK52: set by engine after spawn

        # Stats
        self.level = 1
        self.xp = 0
        self.xp_to_level = 100
        self.hp = HERO_BASE_HP
        self.max_hp = HERO_BASE_HP
        self.base_attack = HERO_BASE_ATTACK
        self.base_defense = HERO_BASE_DEFENSE
        self.speed = HERO_SPEED
        
        # Resources
        self.gold = 0  # Spendable gold
        self.taxed_gold = 0  # Gold reserved for taxes (25% of earnings)

        # Buffs / auras (temporary stat modifiers)
        self.buffs = []  # list[Buff]
        
        # Home building reference (set when hired)
        self.home_building = None
        self.displaced_from = None  # Guild type while waiting for a permanent home.
        self.reserved_guild = None  # Worksite with a slot already counted.
        self.needs_inn_check_in = False
        
        # Healing/rest tracking
        self.hp_when_left_home = self.max_hp  # Track HP when leaving home
        self.hp_healed_this_rest = 0  # Track how much healed during current rest
        self.last_heal_time = 0  # For timing heal ticks
        self.damage_since_left_home = 0  # Track damage taken since leaving
        
        # Inventory
        self.weapon = None  # {"name": str, "attack": int}
        self.armor = None   # {"name": str, "defense": int}
        self.potions = 0
        self.max_potions = 5  # Can carry up to 5 potions
        self.potion_heal_amount = 50
        self._next_potion_ms = 0
        # WK131: accessory slot + small backpack of carried loot (ItemDef refs).
        # Defaults (None / empty) keep attack/defense byte-identical, so the
        # WK67 digest is unaffected (loot is unreachable in the digest scenario).
        self.accessory = None  # {"name","attack","defense","speed","max_hp","id"}
        self.backpack: list = []  # list[game.content.items.ItemDef] carried for selling
        self.backpack_capacity = 5
        self.earned_titles: list[str] = []
        self.current_title: str = ""
        self.hero_title: str = ""
        # Shopping / purchase tracking (sim-time)
        self.last_purchase_ms: int | None = None
        self.last_purchase_type: str = ""
        
        # AI State
        self.state = HeroState.IDLE
        self.target = None  # Could be position tuple, enemy, or building
        self.target_position = None
        self.path = []
        self._direct_obstacle_route = None
        # Grid tile (gx, gy) we last planned A* toward — avoids replanning every tick on sub-tile float jitter.
        self._path_goal: tuple[int, int] | None = None
        self._path_last_replan_ms: int = 0
        # WK170f: (goal_tile, stop_x, stop_y, refused_tile) once this goal's route
        # ended in a refused step into an unenterable last tile (see
        # _note_refused_final_step); None otherwise.
        self._route_short_goal: tuple | None = None

        # Combat
        self.attack_cooldown = 0
        self.attack_seq = 0
        self._last_attack_crit = False
        self.attack_cooldown_max = 1000  # ms between attacks
        # WK5 Hotfix: Rangers have proper ranged attack range (5-7 tiles, using 6 tiles)
        if self.hero_class == "ranger":
            self.attack_range = TILE_SIZE * 6  # 6 tiles = 192 pixels at 32px/tile
        elif self.hero_class == "wizard":
            # WK124-T3a: wizard casts spells at stand-off range (wizard-gated;
            # ranger/cleric/warrior values unchanged).
            self.attack_range = TILE_SIZE * WIZARD_ATTACK_RANGE_TILES
        else:
            self.attack_range = TILE_SIZE * 1.5  # Melee range for other classes

        # WK124-T4a: per-cleric heal cooldown (sim-ms). Inert for non-clerics; not
        # part of the WK67 AI-decision digest (which hashes only x,y,state,intent,
        # target-type,gold).
        self._heal_cooldown_until_ms = 0

        # WK126: quest-giver interaction cooldowns (sim-ms; NOT hashed by the WK67
        # digest). Keys of the decline map are giver_ids (the Herald's Post
        # Building.entity_id strings); a future timestamp means "don't return to
        # that NPC" (15 sim-min decline cooldown, set by Agent 06's T6 handler).
        self._quest_decline_until_ms: dict[str, int] = {}
        self._quest_approach_cooldown_until_ms = 0
        self._quest_offer_commit_until_ms = 0

        # LLM decision tracking
        self.last_llm_decision_time = 0
        self.pending_llm_decision = False
        self.last_llm_action = None
        # WK18: Physical hook — when set by behavior, engine applies to state (move_to).
        self.llm_move_request: tuple[float, float] | None = None

        # Intent + last decision snapshot (for UI/debug/QA).
        # Keep this data simple for future determinism/networking friendliness.
        self.intent = "idle"  # intent taxonomy label
        self.last_decision = None  # {"action","reason","at_ms","inputs_summary","source","intent"}
        self.personality = get_rng().choice([
            "brave and aggressive",
            "cautious and strategic", 
            "greedy but cowardly",
            "balanced and reliable"
        ])

        # Thin, UI/AI-facing "why did you do that?" records.
        # Kept small and deterministic-friendly (sim time only).
        self.intent: str = "idle"
        self.last_decision: HeroDecisionRecord | None = None
        self._intent_prev_key: tuple | None = None
        
        # WK57: Layer tracking (0 = surface, -1 = underground)
        self.layer = 0
        # WK57 Wave 5: Underground area tracking
        self.underground_area_id: str | None = None  # which area hero is in
        self.underground_local_x: int = 0  # position in area local coords
        self.underground_local_z: int = 0

        # Visual
        self.size = 20
        self.color = COLOR_BLUE
        self._render_anim_trigger: str | None = None
        self._anim_trigger_seq: int = 0  # WK66 Move 1a: monotonic one-shot trigger counter

        # Building interaction
        self.is_inside_building = False
        self.inside_building = None
        self.inside_timer = 0.0  # for short non-rest "enter" moments (e.g. shopping)
        self._navigation_world = None
        self._navigation_buildings = ()
        self._pending_building_exit = None
        self._pending_exit_detached = False
        self._next_exit_retry_ms = 0
        self.pending_task: str | None = None
        self.pending_task_building: Building | None = None
        self._rest_heal_progress = 0.0

        # WK61-R10: hero hunger — meal cadence for food-stand economy loop (Agent 06 drives AI).
        self.next_meal_due_ms: int = int(sim_now_ms()) + int(HUNGER_INTERVAL_MS)

        # -----------------------------
        # WK2 contracts: combat gating + stuck signals (Hero-owned, UI-readable)
        # -----------------------------
        self.can_attack: bool = True
        self.attack_blocked_reason: str = ""
        self.is_captured: bool = False
        self.capture_state: HeroCaptureState | None = None

        self.stuck_active: bool = False
        self.stuck_since_ms: int | None = None
        self.last_progress_ms: int = int(sim_now_ms())
        self.last_progress_pos: tuple[float, float] = (float(self.x), float(self.y))
        self.unstuck_attempts: int = 0
        self.stuck_reason: str = ""
        # Internal bookkeeping for backoff/caps (not a public contract)
        self._last_unstuck_attempt_ms: int = 0
        self._unstuck_attempts_for_target: int = 0
        self._unstuck_target_key: tuple | None = None

        # WK5: Ranged attacker interface.
        # WK124-T3a: wizard is also a ranged attacker (casts a magic projectile);
        # ranger keeps its existing arrow visuals (see get_ranged_spec).
        self.is_ranged_attacker = self.hero_class in ("ranger", "wizard")
        
        # WK6: Per-hero revealed tile tracking (for XP awards)
        # Only used for Rangers; other classes can ignore this
        self._revealed_tiles: set[tuple[int, int]] = set()  # (grid_x, grid_y) tuples
        
        # Anti-oscillation commitment windows (sim-time based; controlled by AI)
        self._target_commit_until_ms: int = 0
        self._bounty_commit_until_ms: int = 0

        # WK49: Bounded profile memory + known places + career counters (mutable sim state).
        self._next_profile_memory_entry_id: int = 1
        self.profile_memory: list[HeroMemoryEntry] = []
        self.known_places: dict[str, KnownPlaceSnapshot] = {}
        # WK123 perf: monotonically bumped whenever profile_memory / known_places mutate
        # (add / update / evict). build_hero_profile_snapshot caches the sorted-tuple work
        # (the per-frame sort over <=100 places + <=30 memories) keyed on this version, so a
        # hero whose memory hasn't changed this frame reuses the prior sorted tuples instead
        # of re-sorting. Volatile fields (hp/xp/state/intent/location) still rebuild every
        # frame, so the emitted HeroProfileSnapshot is byte-identical to the uncached path.
        self._profile_memory_version: int = 0
        self.profile_career: dict[str, int] = {
            "tiles_revealed": 0,
            "places_discovered": 0,
            "enemies_defeated": 0,
            "bounties_claimed": 0,
            "gold_earned": 0,
            "purchases_made": 0,
        }

    def set_event_bus(self, event_bus) -> None:
        """Wire the sim event bus so level-up can emit HERO_LEVEL_UP (WK52)."""
        self._event_bus = event_bus

    # ------------------------------------------------------------------
    # WK57 Wave 5: Underground transition methods
    # ------------------------------------------------------------------

    def begin_descent(self, area_id: str, entrance_x: int, entrance_y: int):
        """Start descending into an underground area."""
        motion_before = (self.layer, self.underground_area_id,
                         self.underground_local_x, self.underground_local_z)
        self._ai_exterior_route = None
        self.layer = -1
        self.underground_area_id = area_id
        # Place hero at entrance chamber (local coords: center_x, z=0)
        self.underground_local_x = 0
        self.underground_local_z = 0
        if motion_before != (self.layer, self.underground_area_id,
                             self.underground_local_x, self.underground_local_z):
            mark_motion_transfer(self)

    def begin_ascent(self):
        """Start ascending back to surface."""
        motion_before = (self.layer, self.underground_area_id,
                         self.underground_local_x, self.underground_local_z)
        self._ai_exterior_route = None
        self.layer = 0
        self.underground_area_id = None
        self.underground_local_x = 0
        self.underground_local_z = 0
        if motion_before != (self.layer, self.underground_area_id,
                             self.underground_local_x, self.underground_local_z):
            mark_motion_transfer(self)

    @property
    def attack(self) -> int:
        """Total attack including weapon bonus."""
        now_ms_val = sim_now_ms()
        weapon_bonus = self.weapon.get("attack", 0) if self.weapon else 0
        # WK131: accessory attack mod (0 when no accessory — digest-identical).
        accessory_bonus = self.accessory.get("attack", 0) if getattr(self, "accessory", None) else 0
        buff_bonus = 0
        for b in getattr(self, "buffs", []):
            if getattr(b, "expires_at_ms", 0) > now_ms_val:
                buff_bonus += int(getattr(b, "atk_delta", 0))
        return self.base_attack + weapon_bonus + accessory_bonus + buff_bonus + (self.level - 1) * 2
    
    def compute_attack_damage(self, target=None) -> int:
        """Commit one seed-aware BLAKE2s attack, rounded half up exactly.

        Normalize the pre-defense expectation for the 1.75x critical multiplier;
        integer rounding, armor and overkill still affect delivered damage.
        """
        self.attack_seq += 1
        key = f"{get_sim_seed()}:{self.hero_id}:{self.attack_seq}"
        # Fixed domain and independent uint32 lanes; no shared RNG draw and no
        # construction-time seed cache (session/probe reseeding remains valid).
        draws = blake2s(key.encode("utf-8"), digest_size=8, person=b"KngAtk1").digest()
        variance = int.from_bytes(draws[:4], "little")
        critical = int.from_bytes(draws[4:], "little")
        maximum = 4294967295
        chance_percent = 12 if self.hero_class == "ranger" else 8
        self._last_attack_crit = critical * 100 < chance_percent * maximum
        numerator = int(self.attack) * (85 * maximum + 30 * variance)
        numerator *= 7 if self._last_attack_crit else 4
        denominator = maximum * (400 + 3 * chance_percent)
        return max(1, (2 * numerator + denominator) // (2 * denominator))

    @property
    def defense(self) -> int:
        """Total defense including armor bonus."""
        now_ms_val = sim_now_ms()
        armor_bonus = self.armor.get("defense", 0) if self.armor else 0
        # WK131: accessory defense mod (0 when no accessory — digest-identical).
        accessory_bonus = self.accessory.get("defense", 0) if getattr(self, "accessory", None) else 0
        buff_bonus = 0
        for b in getattr(self, "buffs", []):
            if getattr(b, "expires_at_ms", 0) > now_ms_val:
                buff_bonus += int(getattr(b, "def_delta", 0))
        return self.base_defense + armor_bonus + accessory_bonus + buff_bonus + (self.level - 1)

    def apply_or_refresh_buff(
        self,
        name: str,
        atk_delta: int = 0,
        def_delta: int = 0,
        duration_s: float = 1.0,
        now_ms: int | None = None,
    ):
        """Apply a buff by name, or refresh its duration if already present (prevents stacking drift)."""
        if now_ms is None:
            now_ms = sim_now_ms()
        expires_at_ms = int(now_ms + max(0.0, float(duration_s)) * 1000.0)

        # Refresh existing buff if present.
        for b in self.buffs:
            if getattr(b, "name", None) == name:
                b.atk_delta = int(atk_delta)
                b.def_delta = int(def_delta)
                b.expires_at_ms = expires_at_ms
                return

        self.buffs.append(
            Buff(
                name=str(name),
                atk_delta=int(atk_delta),
                def_delta=int(def_delta),
                expires_at_ms=expires_at_ms,
            )
        )

    def remove_expired_buffs(self, now_ms: int | None = None):
        if now_ms is None:
            now_ms = sim_now_ms()
        self.buffs = [b for b in self.buffs if not b.is_expired(now_ms)]

    # ------------------------------------------------------------------
    # WK131: item equip / backpack (registry ItemDef in, legacy dicts kept)
    # ------------------------------------------------------------------

    @staticmethod
    def _accessory_score(attack: int, defense: int, speed: float, max_hp: int) -> float:
        """Single comparable 'power' score for mixed-stat accessories."""
        return float(attack) + float(defense) + float(max_hp) / 8.0 + float(speed) * 10.0

    def equip(self, item) -> bool:
        """Auto-equip-if-better. ``item`` is a ``game.content.items.ItemDef``.

        - weapon/armor: equips iff strictly better than the current slot,
          writing the SAME legacy dict shape ``buy_item`` writes (so all
          existing ``hero.weapon["attack"]`` call sites and combat math are
          unchanged for the same stats).
        - accessory: equips iff its power score beats the current accessory;
          applies/removes max_hp and speed deltas symmetrically.
        - consumable: healing potions absorb into the potion counter when
          there's room (mirrors ``buy_item``); other consumables return False
          (caller stores them in the backpack for selling).
        Returns True iff the item was equipped/absorbed.
        """
        slot = getattr(item, "slot", "")
        if slot == "weapon":
            current = self.weapon.get("attack", 0) if self.weapon else 0
            if int(item.attack) > int(current):
                self.weapon = {"name": item.name, "attack": int(item.attack), "id": item.item_id}
                return True
            return False
        if slot == "armor":
            current = self.armor.get("defense", 0) if self.armor else 0
            if int(item.defense) > int(current):
                self.armor = {"name": item.name, "defense": int(item.defense), "id": item.item_id}
                return True
            return False
        if slot == "accessory":
            new_score = self._accessory_score(item.attack, item.defense, item.speed, item.max_hp)
            old = self.accessory
            if old is not None:
                old_score = self._accessory_score(
                    old.get("attack", 0), old.get("defense", 0),
                    old.get("speed", 0.0), old.get("max_hp", 0),
                )
                if new_score <= old_score:
                    return False
                # Remove the old accessory's max_hp/speed deltas.
                self.max_hp = max(1, int(self.max_hp) - int(old.get("max_hp", 0)))
                self.hp = min(self.hp, self.max_hp)
                self.speed = float(self.speed) - float(old.get("speed", 0.0))
            self.accessory = {
                "name": item.name,
                "attack": int(item.attack),
                "defense": int(item.defense),
                "speed": float(item.speed),
                "max_hp": int(item.max_hp),
                "id": item.item_id,
            }
            if item.max_hp:
                self.max_hp = int(self.max_hp) + int(item.max_hp)
                self.hp = int(self.hp) + int(item.max_hp)
            if item.speed:
                self.speed = float(self.speed) + float(item.speed)
            return True
        if slot == "consumable":
            if int(getattr(item, "effect", 0)) > 0 and self.potions < self.max_potions:
                self.potions += 1
                self.potion_heal_amount = int(item.effect)
                return True
            return False
        return False

    def add_to_backpack(self, item) -> bool:
        """Store an item in the backpack if there's room."""
        if len(self.backpack) >= int(self.backpack_capacity):
            return False
        self.backpack.append(item)
        return True

    def receive_item(self, item) -> str:
        """Loot delivery: auto-equip if better, else carry for selling.

        Returns 'equipped' | 'stored' | 'dropped' (backpack full).
        """
        if self.equip(item):
            return "equipped"
        if self.add_to_backpack(item):
            return "stored"
        return "dropped"

    def award_title(
        self,
        title: str,
        *,
        now_ms: int | None = None,
        memory_summary: str = "",
        subject_type: str = "boss",
        subject_id: str = "",
        subject_name: str = "",
        tags: tuple[str, ...] = (),
    ) -> str:
        """Record an earned title and preserve it in profile memory."""
        cleaned_title = str(title).strip()
        if not cleaned_title:
            return ""

        earned_titles = getattr(self, "earned_titles", None)
        if not isinstance(earned_titles, list):
            earned_titles = [] if earned_titles is None else list(earned_titles)
            self.earned_titles = earned_titles
        if cleaned_title not in earned_titles:
            earned_titles.append(cleaned_title)

        self.current_title = cleaned_title
        self.hero_title = cleaned_title

        if now_ms is None:
            now_ms = int(sim_now_ms())
        summary = str(memory_summary or f"Earned title {cleaned_title}")
        record_memory = getattr(self, "record_profile_memory", None)
        if callable(record_memory):
            try:
                record_memory(
                    event_type="title_awarded",
                    sim_time_ms=int(now_ms),
                    summary=summary,
                    subject_type=str(subject_type),
                    subject_id=str(subject_id),
                    subject_name=str(subject_name),
                    tags=tuple(tags),
                    importance=3,
                )
            except Exception:
                pass
        return cleaned_title

    def sell_backpack_items(self, shop_building=None) -> int:
        """WK131: sell every carried backpack item at a shop.

        Lives on Hero core (NOT HeroEconomyMixin: the WK71 mixin-roster lock in
        tests/test_wk71_hero_mixin_split.py pins that mixin's exact method set).
        Backpack items are by construction things the hero can't use (anything
        usable was auto-equipped on receive), so they all go. Proceeds flow
        through ``add_gold`` so the 25% tax reservation applies naturally.
        Returns the GROSS gold received (0 when the backpack is empty — the
        digest scenario never fills a backpack, so this is a no-op there).
        """
        backpack = getattr(self, "backpack", None)
        if not backpack:
            return 0
        total = 0
        sold_names: list[str] = []
        for item in list(backpack):
            price = int(getattr(item, "sell_price", 0))
            if price > 0:
                self.add_gold(price)
                total += price
            sold_names.append(str(getattr(item, "name", item)))
            backpack.remove(item)
        if total > 0 and self._event_bus is not None:
            try:
                self._event_bus.emit({
                    "type": "hero_sold_items",
                    "hero_id": str(self.hero_id),
                    "hero_name": str(self.name),
                    "items": sold_names,
                    "gold": int(total),
                    "shop_type": str(getattr(shop_building, "building_type", "") or ""),
                })
            except Exception:
                pass
        return total
    
    @property
    def is_alive(self) -> bool:
        return self.hp > 0
    
    @property
    def health_percent(self) -> float:
        return self.hp / self.max_hp

    @property
    def render_state(self) -> "Hero":
        """Render accessor used by render-side systems."""
        return self
    
    def take_damage(self, amount: int) -> bool:
        """Take damage, returns True if killed."""
        if getattr(self, "is_captured", False):
            return False
        actual_damage = max(1, amount - self.defense)
        self.hp = max(0, self.hp - actual_damage)
        self.damage_since_left_home += actual_damage
        # Hurt "one-shot" animation (if still alive)
        if self.hp > 0:
            self._queue_render_animation("hurt")
        if self.hp <= 0:
            self.state = HeroState.DEAD
            self.intent = "idle"
            try:
                self.record_decision(action="dead", reason="killed in combat")
            except Exception:
                pass
            return True
        return False

    def heal(self, amount: int):
        """Heal the hero."""
        self.hp = min(self.max_hp, self.hp + amount)

    def add_xp(self, amount: int):
        """Add experience points, level up if enough."""
        self.xp += amount
        while self.xp >= self.xp_to_level:
            self.xp -= self.xp_to_level
            self.level_up()

    def grant_tile_exploration_xp(self, tiles: int = 1) -> None:
        """XP for revealing overworld tiles (ranger fog). Must route through level-ups."""
        n = int(tiles)
        if n <= 0:
            return
        self.add_xp(n)

    def level_up(self):
        """Level up the hero."""
        self.level += 1
        self.max_hp += 20
        if HERO_LEVEL_UP_FULL_HEAL:
            self.hp = self.max_hp  # pre-WK174: full heal on level up
        else:
            # WK174 L1: heal only the HP the level adds (config knob above).
            self.hp = min(self.max_hp, self.hp + 20)
        self.xp_to_level = int(self.xp_to_level * 1.5)
        if self._event_bus is not None:
            try:
                from game.events import GameEventType

                self._event_bus.emit(
                    {
                        "type": GameEventType.HERO_LEVEL_UP.value,
                        "hero_id": str(self.hero_id),
                        "hero_name": str(self.name),
                        "new_level": int(self.level),
                    }
                )
            except Exception:
                pass
    
    @property
    def hunger_urgent(self) -> bool:
        """True when sim time has reached the next meal deadline."""
        return int(sim_now_ms()) >= int(self.next_meal_due_ms)

    def set_target_position(self, x: float, y: float):
        """Set a position to move towards."""
        self.target_position = (x, y)
        self.state = HeroState.MOVING
    
    def distance_to(self, x: float, y: float) -> float:
        """Calculate distance to a point."""
        return math.sqrt((self.x - x) ** 2 + (self.y - y) ** 2)
    
    def move_towards(self, target_x: float, target_y: float, dt: float):
        """Move towards a target position."""
        dx = target_x - self.x
        dy = target_y - self.y
        dist = math.sqrt(dx * dx + dy * dy)
        
        if dist > 0:
            # Normalize and apply speed
            move_dist = self.speed * dt
            if move_dist >= dist:
                self.x = target_x
                self.y = target_y
            else:
                self.x += (dx / dist) * move_dist
                self.y += (dy / dist) * move_dist
    
    # WK170f — "goes back and forth in one spot" (ranger playtest). A* may END a
    # route on a blocked goal tile, and its unwalkable-goal remap picks the first
    # terrain-walkable ring tile, which can lie inside a POI/lair/building
    # footprint. ``follow_path(validate_step=True)`` refuses the step into that
    # tile and wipes the path; the identical (cached) replan then starts at the
    # current tile's center BEHIND the hero, so it walked back, forward, was
    # refused again, ... at full speed until the WK170c 4 s stall detector fired.
    # The trajectory up to the refusal is left exactly as before (so every
    # proximity/arrival test sees the same positions); the hero simply stops at
    # the refusal point and does not replan that goal while its end tile stays
    # unenterable. ``_route_short_goal`` = (goal_tile, stop_x, stop_y,
    # refused_tile) lets the AI treat that stop as "as close as the map allows".
    # Scope: ONLY the refused-final-step case (the pacing). A remapped route that
    # ends on a legal tile short of the goal keeps its legacy behaviour.

    def _note_refused_final_step(self, final_wp, world, buildings, goal_key) -> None:
        """The step toward the route's LAST waypoint was refused because that tile
        cannot be entered: the route is spent. Stand here; keep the goal key so no
        replan walks the hero back into the same refusal."""
        from game.sim.placement import is_legal_tile
        from game.systems.pathfinding import blocked_tiles_for

        blocked = blocked_tiles_for(buildings)
        tile = (int(final_wp[0] // TILE_SIZE), int(final_wp[1] // TILE_SIZE))
        here = (int(self.x // TILE_SIZE), int(self.y // TILE_SIZE))
        if is_legal_tile(world, blocked, tile) or not is_legal_tile(world, blocked, here):
            # Refused for another reason (new geometry, or the hero itself stands
            # on an illegal tile): keep the legacy replan / trapped recovery.
            return
        self._path_goal = tuple(goal_key)
        self._route_short_goal = (tuple(goal_key), float(self.x), float(self.y), tile)

    def _route_spent(self, world, buildings, goal_key) -> bool:
        """True while this goal's route ended in a refusal whose tile is still
        unenterable (a destroyed footprint re-enables the replan)."""
        short = self._route_short_goal
        if not short or short[0] != tuple(goal_key):
            return False
        from game.sim.placement import is_legal_tile
        from game.systems.pathfinding import blocked_tiles_for

        return not is_legal_tile(world, blocked_tiles_for(buildings), short[3])

    def update(self, dt: float, game_state: dict):
        """Update hero state and behavior."""
        if not self.is_alive:
            self._direct_obstacle_route = None
            self.intent = "idle"
            return
        if getattr(self, "is_captured", False) or self.state == HeroState.CAPTURED:
            self._direct_obstacle_route = None
            try:
                self._update_intent_and_decision(game_state)
            except Exception:
                pass
            self.can_attack = False
            self.attack_blocked_reason = "captured"
            return

        # Keep intent/decision data fresh even when AI is disabled (best-effort, non-blocking).
        try:
            self._update_intent_and_decision(game_state)
        except Exception:
            pass

        if not self._retry_pending_building_exit():
            self.can_attack = False
            self.attack_blocked_reason = "exit_pending"
            return

        # Combat gating: source of truth for Build A is inside-building state.
        # Combat system must treat can_attack=False as a hard gate (no damage/events).
        if getattr(self, "is_inside_building", False):
            self._direct_obstacle_route = None
            self.can_attack = False
            self.attack_blocked_reason = "inside_building"
        else:
            self.can_attack = True
            self.attack_blocked_reason = ""

        # Handle brief "inside building" timer (shopping etc.)
        if self.is_inside_building and self.state != HeroState.RESTING and self.inside_timer > 0:
            # WK18-FEAT-002: Inn loiter fee and eject when broke
            inn = self.inside_building
            if getattr(inn, "building_type", None) == "inn":
                from config import INN_LOITER_FEE_GOLD_PER_SEC
                deduct = max(0.0, float(INN_LOITER_FEE_GOLD_PER_SEC)) * dt
                if deduct > 0 and getattr(self, "gold", 0) > 0:
                    accum = getattr(self, "_loiter_fee_accum", 0.0) + deduct
                    if accum >= 1.0:
                        drop = int(accum)
                        self.gold = max(0, self.gold - drop)
                        self._loiter_fee_accum = accum - drop
                    else:
                        self._loiter_fee_accum = accum
                if getattr(self, "gold", 0) < 1:
                    self.pop_out_of_building()
                    return
            self.inside_timer = max(0.0, self.inside_timer - dt)
            if self.inside_timer <= 0:
                self.pop_out_of_building()
        
        # Update attack cooldown
        if self.attack_cooldown > 0:
            self.attack_cooldown -= dt * 1000
        
        # State machine transitions are handled by `ai/basic_ai.py`.
        # This method only performs movement (now with pathfinding around buildings).
        # Note: RETREATING still moves towards a target_position, so treat it like MOVING here.
        if self.state not in (HeroState.MOVING, HeroState.RETREATING) or not self.target_position:
            self._direct_obstacle_route = None
        if self.state in (HeroState.MOVING, HeroState.RETREATING) and self.target_position and not self.is_inside_building:
            world = game_state.get("world")
            buildings = game_state.get("buildings", [])
            if world:
                from game.systems.navigation import (
                    compute_path_worldpoints, follow_path, best_adjacent_tile,
                    trim_passed_start_waypoint, is_legal_motion_segment,
                )
                from game.world import Visibility

                goal_x, goal_y = self.target_position
                
                # WK6: Fog bounty pathing - use direct steering for long-distance black-fog targets
                # (matches enemy AI pattern for consistency)
                dist = self.distance_to(goal_x, goal_y)
                goal_grid_x, goal_grid_y = world.world_to_grid(goal_x, goal_y)
                now = int(sim_now_ms())
                route_key = (world, (goal_grid_x, goal_grid_y), int(getattr(self, "layer", 0)),
                             int(getattr(self, "_relocation_seq", 0)))
                detour = self._direct_obstacle_route
                if detour is not None and (detour[:4] != route_key or now < detour[4]):
                    self._direct_obstacle_route = None
                elif detour is not None:
                    self._direct_obstacle_route = (*route_key, now)
                goal_in_black_fog = False

                # Check if goal is in black fog (UNSEEN)
                if (0 <= goal_grid_x < world.width and 0 <= goal_grid_y < world.height):
                    goal_visibility = world.visibility[goal_grid_y][goal_grid_x]
                    goal_in_black_fog = (goal_visibility == Visibility.UNSEEN)

                # Use direct steering for far-away targets (avoids expensive A* on large maps).
                # WK59 perf: also use direct steering for long revealed-terrain paths (>20 tiles).
                # WK170f: hysteresis. A hero already following an A* route to THIS goal
                # tile keeps following it even when the straight-line distance climbs
                # back over a threshold. Without it, the route planned on crossing
                # under 20 (or 12) tiles starts at the current tile's center, often a
                # few px BEHIND the hero; stepping back re-crossed the threshold,
                # direct steering stepped forward again, and the hero vibrated 2 px
                # per tick in place until a stall detector broke it (ranger playtest
                # "goes back and forth in one spot").
                following_route = bool(self.path) and self._path_goal == (goal_grid_x, goal_grid_y)
                if self._direct_obstacle_route is None and not following_route and (dist > TILE_SIZE * 20 or (goal_in_black_fog and dist > TILE_SIZE * 12)):
                    from game.systems.navigation import is_legal_motion_segment, step_towards
                    candidate = step_towards(self.x, self.y, goal_x, goal_y, self.speed, dt)[:2]
                    if is_legal_motion_segment(world, buildings, (self.x, self.y), candidate):
                        self.move_towards(goal_x, goal_y, dt)
                        return
                    self._direct_obstacle_route = (*route_key, now)
                    # Unsafe direct steps use the existing path budget/throttle below.

                # Replan when we have no path or the *destination tile* changed (not every float nudge).
                goal_gx, goal_gy = world.world_to_grid(goal_x, goal_y)
                goal_key = (goal_gx, goal_gy)
                path_empty = not self.path
                goal_changed = self._path_goal != goal_key
                need_replan = path_empty or goal_changed
                if need_replan and not goal_changed and self._route_spent(world, buildings, goal_key):
                    # WK170f: this goal's route already ran out at an unenterable
                    # tile; the identical replan would walk the hero back to its
                    # tile center and into the refusal again (pacing). Hold here.
                    need_replan = False

                # WK59 perf: apply rate limit to ALL replans (not just goal-changed).
                # Prevents heroes with failed paths from spamming A* every tick.
                if need_replan:
                    now_ms = int(sim_now_ms())
                    last = int(getattr(self, "_path_last_replan_ms", 0) or 0)
                    # Stagger offset: each hero has a different effective cooldown phase
                    # to spread 30 heroes across a 200ms window instead of all replanning
                    # at the same boundary. Uses stable hero_id via crc32 (determinism-safe).
                    stagger = getattr(self, "_path_stagger_offset_ms", None)
                    if stagger is None:
                        import zlib
                        self._path_stagger_offset_ms = (zlib.crc32(self.hero_id.encode()) % 6) * 40  # 0-200ms spread
                        stagger = self._path_stagger_offset_ms
                    effective_interval = int(PATH_REPLAN_MIN_INTERVAL_MS) + stagger
                    if (now_ms - last) < effective_interval:
                        need_replan = False

                if need_replan:
                    _new_path = compute_path_worldpoints(
                        world, buildings, self.x, self.y, goal_x, goal_y, strict_building_corners=True
                    )
                    if _new_path is not None:
                        if (getattr(self.target, "enemy_type", None) is not None
                                and (len(_new_path) < 2 or is_legal_motion_segment(
                                    world, buildings, (self.x, self.y), _new_path[1]))):
                            trim_passed_start_waypoint(_new_path, self.x, self.y)
                        self._route_short_goal = None  # WK170f: a fresh route is not spent
                        self._path_failed = not _new_path
                        self.path = _new_path
                        self._path_goal = goal_key
                        self._path_last_replan_ms = int(sim_now_ms())
                    elif not self.path:
                        # WK64 A2.1: budget DEFERRED and we have NO path to follow.
                        # Take a checked short step while waiting for a precise route.
                        # Never cross solid geometry or stamp the replan throttle here.
                        from game.systems.navigation import safe_exterior_step
                        safe_exterior_step(self, world, buildings, (goal_x, goal_y), dt)
                        return
                    # else: budget DEFERRED but we still have a path -- keep following it
                    # and retry the replan next frame. Do NOT stamp _path_last_replan_ms
                    # (so the replan is re-attempted ASAP rather than rate-limited 200ms+).

                if not self.path and getattr(self, "_path_failed", False):
                    from game.systems.navigation import safe_exterior_step
                    safe_exterior_step(self, world, buildings, (goal_x, goal_y), dt)
                else:
                    had_path = bool(self.path)
                    final_wp = self.path[0] if len(self.path) == 1 else None
                    if follow_path(self, dt, world=world, buildings=buildings, validate_step=True) and had_path:
                        self._direct_obstacle_route = None
                    elif final_wp is not None and not self.path and self._path_goal is None:
                        self._note_refused_final_step(final_wp, world, buildings, goal_key)
            else:
                self._direct_obstacle_route = None
                self.move_towards(self.target_position[0], self.target_position[1], dt)

    def _queue_render_animation(self, name: str) -> None:
        """Queue a one-shot render animation to be consumed by the renderer."""
        self._render_anim_trigger = str(name)
        # WK66 Move 1a: sim-owned monotonic counter so the renderer can detect a
        # new trigger without writing back (setattr-clear) onto this entity.
        self._anim_trigger_seq = int(getattr(self, "_anim_trigger_seq", 0)) + 1

    def on_attack_landed(self, target, damage: int, killed: bool):
        """Called by CombatSystem when this hero lands an attack."""
        if killed and getattr(target, "enemy_type", None) is not None:
            self.increment_career_stat("enemies_defeated", 1)
        _ = damage
        self._queue_render_animation("attack")

    def get_ranged_spec(self):
        """Projectile metadata for ranged attackers (consumed by CombatSystem).

        WK124-T3a: the WIZARD gets a ``kind: "magic"`` arcane projectile spec.
        Every OTHER class returns ``None`` — combat.py reads this only when
        ``is_ranged_attacker`` and treats ``None`` as "use the default arrow
        spec" (``(spec or {}).get(...)`` → kind "arrow"). The real ``Hero`` had
        no ``get_ranged_spec`` before this sprint, so for the ranger this is
        byte-identical to its prior behavior (the same arrow defaults). Do NOT
        return a non-None spec for non-wizards — that would change the ranger.
        """
        if self.hero_class == "wizard":
            return {
                "kind": "magic",
                "color": WIZARD_SPELL_COLOR,
                "size_px": WIZARD_SPELL_SIZE_PX,
            }
        return None

    def begin_capture(
        self,
        *,
        captor_boss_id: str = "",
        captor_boss_name: str = "",
        captor_boss_type: str = "",
        location_id: str = "",
        location_name: str = "",
        source_chain_id: str = "",
        source_chain_type: str = "",
        captured_at_ms: int | None = None,
    ) -> HeroCaptureState:
        """Mark the hero as captured and keep them alive but unavailable."""
        now_ms = int(sim_now_ms() if captured_at_ms is None else captured_at_ms)
        capture = HeroCaptureState(
            hero_id=str(self.hero_id),
            hero_name=str(self.name),
            captor_boss_id=str(captor_boss_id or ""),
            captor_boss_name=str(captor_boss_name or ""),
            captor_boss_type=str(captor_boss_type or ""),
            location_id=str(location_id or ""),
            location_name=str(location_name or ""),
            source_chain_id=str(source_chain_id or ""),
            source_chain_type=str(source_chain_type or ""),
            captured_at_ms=now_ms,
            status="captured",
        )
        self._pending_building_exit = None
        self._pending_exit_detached = False
        self._next_exit_retry_ms = 0
        self._ai_exterior_route = None
        self.capture_state = capture
        self.is_captured = True
        self.hp = max(1, int(self.hp) or 1)
        self.state = HeroState.CAPTURED
        self.can_attack = False
        self.attack_blocked_reason = "captured"
        self.target = None
        self.target_position = None
        self.path = []
        self._path_goal = None
        self._path_last_replan_ms = 0
        self.pending_task = None
        self.pending_task_building = None
        self.llm_move_request = None
        self.is_inside_building = False
        self.inside_building = None
        self.inside_timer = 0.0
        self.intent = "captured"
        mark_motion_transfer(self)
        try:
            self.record_decision(
                action="captured",
                reason=f"captured by {capture.captor_boss_name or capture.captor_boss_id}",
                now_ms=now_ms,
                context={
                    "captor_boss_id": capture.captor_boss_id,
                    "captor_boss_name": capture.captor_boss_name,
                    "captor_boss_type": capture.captor_boss_type,
                    "location_id": capture.location_id,
                    "location_name": capture.location_name,
                    "source_chain_id": capture.source_chain_id,
                    "source_chain_type": capture.source_chain_type,
                },
            )
        except Exception:
            pass
        try:
            self.record_profile_memory(
                event_type="captured",
                sim_time_ms=now_ms,
                summary=f"Captured by {capture.captor_boss_name or capture.captor_boss_id}",
                subject_type="boss",
                subject_id=capture.captor_boss_id,
                subject_name=capture.captor_boss_name,
                world_pos=(float(self.x), float(self.y)),
                importance=3,
            )
        except Exception:
            pass
        return capture

    def release_capture(self, *, rescued_at_ms: int | None = None) -> HeroCaptureState | None:
        """Clear capture state and nudge the hero toward recovery."""
        capture = getattr(self, "capture_state", None)
        if capture is None:
            return None
        now_ms = int(sim_now_ms() if rescued_at_ms is None else rescued_at_ms)
        self.capture_state = None
        self.is_captured = False
        self.state = HeroState.IDLE
        self.can_attack = True
        self.attack_blocked_reason = ""
        self.target = None
        self.target_position = None
        self.path = []
        self._path_goal = None
        self._path_last_replan_ms = 0
        self.pending_task = None
        self.pending_task_building = None
        self.llm_move_request = None
        self.is_inside_building = False
        self.inside_building = None
        self.inside_timer = 0.0
        mark_motion_transfer(self)
        self.hp = max(int(self.hp), max(1, int(self.max_hp // 4)))
        self.damage_since_left_home = max(int(self.damage_since_left_home), 10)
        self.intent = "returning_to_safety"
        try:
            self.record_decision(
                action="returning_to_safety",
                reason=f"rescued from {capture.captor_boss_name or capture.captor_boss_id}",
                now_ms=now_ms,
                context={
                    "captor_boss_id": capture.captor_boss_id,
                    "captor_boss_name": capture.captor_boss_name,
                    "captor_boss_type": capture.captor_boss_type,
                    "location_id": capture.location_id,
                    "location_name": capture.location_name,
                    "source_chain_id": capture.source_chain_id,
                    "source_chain_type": capture.source_chain_type,
                },
            )
        except Exception:
            pass
        try:
            self.record_profile_memory(
                event_type="rescued",
                sim_time_ms=now_ms,
                summary=f"Rescued from {capture.captor_boss_name or capture.captor_boss_id}",
                subject_type="boss",
                subject_id=capture.captor_boss_id,
                subject_name=capture.captor_boss_name,
                world_pos=(float(self.x), float(self.y)),
                importance=3,
            )
        except Exception:
            pass
        return capture
