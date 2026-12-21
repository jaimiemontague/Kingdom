"""
SimEngine: pure simulation core (no UI/camera/display/audio/VFX).

Stage 2 refactor: split the former GameEngine "god object" into:
- SimEngine (this file): owns world + event bus + entities + systems + sim-owned state.
- PresentationLayer (still in game/engine.py for now): owns pygame init, camera, UI, rendering, audio, VFX.
"""

from __future__ import annotations

import math
from collections import deque
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # type-only; avoids a runtime import cycle with game.entities
    from game.entities.builder_peasant import LumberOps
    from game.sim.ai_view import AiGameView

from game.world import Visibility, World
from game.events import EventBus, GameEventType
from game.sim.determinism import clone_rng, get_rng, set_sim_seed
from game.sim.timebase import set_time_multiplier
from game.sim.timebase import set_sim_now_ms, get_time_multiplier

from config import (
    EARLY_PACING_NUDGE_MODE,
    SIM_SEED,
    DEFAULT_SPEED_TIER,
    STARTING_BUILDINGS,
)

from game.systems import (
    CombatSystem,
    EconomySystem,
    EnemySpawner,
    BountySystem,
    LairSystem,
    NeutralBuildingSystem,
)
from game.systems.buffs import BuffSystem
from game.systems.cleric_heal import ClericHealSystem
from game.systems.quest import QuestSystem
from game.systems.quest_chain import QuestChainSystem
from game.systems.difficulty import DifficultySystem, DifficultyLevel
from game.systems.wave_events import WaveEventSystem
from game.building_factory import BuildingFactory
from game.systems.protocol import SystemContext
from game.systems.pathfinding import invalidate_blocked_cache
from game.types import BountyType, HeroClass

from config import (
    TILE_SIZE,
    MAP_WIDTH,
    MAP_HEIGHT,
    MAX_ALIVE_ENEMIES,
    LAIR_BOUNTY_COST,
    DETERMINISTIC_SIM,
    PLAYER_BUILDING_VISION_TILES,
    PLAYER_GUILD_EXTRA_VISION_TILES,
    PLAYER_GUILD_TYPES,
    POI_DISCOVERY_RANGE_TILES,
)

from game.entities import Castle, Hero, TaxCollector, Peasant, Guard
from game.entities.builder_peasant import BuilderPeasant
from game.entities.quest_giver import QuestGiver
from game.entities.nature import LogStack, Tree
from game.systems.nature import NatureSystem
from game.systems.poi_interaction import POIInteractionSystem


# WK123 C2: how long (sim-ms) a dead hero is retained in ``self.heroes`` after death.
# Within this grace window the hero keeps building a ``HeroProfileSnapshot`` (so the
# watch card, recall button, pin-name capture, low-health-alert cooldown and the
# memorial/pin-liveness reads at hud.py:776/783 see exactly what they see today for a
# freshly-dead pinned hero); past it, the hero is culled in the dead-entity cleanup
# block so per-frame profile cost is bounded by O(alive + recently-dead) instead of
# O(all-time hires). 30 s comfortably exceeds the pin's 10 s fallen-display window
# (PIN_FALLEN_DISPLAY_MS) so nothing the player can interact with changes inside it.
DEAD_HERO_RETENTION_MS = 30_000

# ---------------------------------------------------------------------------
# Mythos S5 (sim-tick) env gates Ã¢â‚¬â€ read once at import. Each defaults to the
# OPTIMIZED path; the hatch restores pre-change behavior for A/B measurement
# (tools/mythos_tick_bench.py) and debugging. All optimized paths are
# value-equivalent to the originals (parity-pinned in tests/test_mythos_sim_tick.py;
# the WK67 AI-decision digest stays byte-identical).
# ---------------------------------------------------------------------------
import os as _os

# tree-growth-incremental: "1" restores the per-tick full dict rebuild.
_TREE_DICT_FULL_REBUILD = _os.environ.get("KINGDOM_TREE_DICT_FULL_REBUILD", "0") == "1"
# tree-blocking-set-walkability: "0" detaches the set from World (fallback chain).
_TREE_BLOCK_SET_ENABLED = _os.environ.get("KINGDOM_TREE_BLOCK_SET", "1") != "0"
# lazy-hero-profiles: "0" restores eager per-call profile builds.
_LAZY_HERO_PROFILES = _os.environ.get("KINGDOM_LAZY_HERO_PROFILES", "1") != "0"


class SimEngine:
    """
    Headless simulation core.

    This class must not depend on pygame UI concepts (camera, window, panels).
    """

    def __init__(self, early_nudge_mode: str | None = None):
        # Determinism knobs (future multiplayer enablement).
        # Seed early so world gen + initial lairs are reproducible when enabled.
        set_sim_seed(SIM_SEED)
        # WK68 Round R0 (Agent 04 Ã¢â‚¬â€ NetworkingDeterminism): a single sim-owned
        # per-build reset of every piece of module/class-global mutable state that
        # the sim reads, so two same-seed in-process GameEngine builds produce
        # byte-identical AI behavior. This folds in the WK67 `Peasant._spawn_counter`
        # fog reset and extends it to RESEARCH_UNLOCKS, the entity-ID counters, and
        # the shared AI RNG. See `_reset_global_sim_state` for the full rationale +
        # the digest guardrail it preserves.
        self._reset_global_sim_state()
        self._sim_now_ms = 0
        from game.sim.motion_presentation import MotionPresentation
        self._motion_presentation = MotionPresentation()
        self._castle_loss_notified = False
        # wk12 Chronos: 5-tier speed control; default NORMAL (0.5x).
        set_time_multiplier(DEFAULT_SPEED_TIER)

        # Early pacing nudge state (sim-owned; driven by sim dt).
        self._early_nudge_elapsed_s = 0.0
        self._early_nudge_tip_shown = False
        self._early_nudge_starter_bounty_done = False
        self._early_nudge_mode = (early_nudge_mode or EARLY_PACING_NUDGE_MODE or "auto").strip().lower()

        # Initialize game world (pure simulation)
        self.world = World()
        self.event_bus = EventBus()

        # Game objects (entity lists)
        self.buildings = []
        self.pois = []  # WK54: quick-access list (POIs also live in self.buildings)
        self.heroes = []
        # WK173 S3: every hero name used this session (alive, dead or culled).
        # Hire sites pass taken_hero_names() as Hero(taken_names=...) so a drawn
        # name already in use resolves with NO extra RNG draw. Restart builds a
        # fresh SimEngine, so this is per-session by construction. RNG-free.
        self.hero_names_used: set[str] = set()
        self.enemies = []
        self._reset_poi_combat_spawns()
        self.bounties = []
        self.trees: list[Tree] = []
        # WK46 Stage 3: render-facing chopped logs (tile-anchored; non-blocking).
        self.log_stacks: list[LogStack] = []
        self.peasants = []
        self.guards = []
        self.peasant_spawn_timer = 0.0

        # WK44 Stage 2: nature growth system.
        self.nature_system = NatureSystem()
        self._tree_growth_by_tile: dict[tuple[int, int], float] = {}
        # Mythos S5 (tree-blocking-set-walkability): tiles whose tree growth is
        # >= 0.75 (the blocking threshold, world.py is_walkable/is_buildable).
        # Maintained in lockstep with _tree_growth_by_tile via _set_tree_growth /
        # _remove_tree_growth / _rebuild_tree_blocking_set so World's TREE branch
        # is one set lookup instead of the 5-call growth-lookup chain.
        self._blocked_tree_tiles: set[tuple[int, int]] = set()
        self._init_trees_from_world()
        self.world.tree_growth_lookup = self._tree_growth_lookup
        if _TREE_BLOCK_SET_ENABLED:
            self.world.blocked_tree_tiles = self._blocked_tree_tiles

        # WK60: Difficulty system (shared by spawner, lair system, wave events)
        self.difficulty_system = DifficultySystem()

        # Systems (sim-owned)
        self.combat_system = CombatSystem()
        self.economy = EconomySystem()
        self.spawner = EnemySpawner(self.world, difficulty=self.difficulty_system)
        # WK160 item 3 seam (Agent 05, flagged for Agent 03 review): pass the
        # bus so late-game lair regrowth can announce itself (lairs.py).
        self.lair_system = LairSystem(self.world, difficulty=self.difficulty_system, opening_start_ms=self._sim_now_ms, event_bus=self.event_bus)
        self.wave_event_system = WaveEventSystem(difficulty=self.difficulty_system)
        # wk178: every 20 hero deaths a graveyard rises near the town.
        from game.systems.graveyards import GraveyardSystem
        self.graveyard_system = GraveyardSystem()
        self.neutral_building_system = NeutralBuildingSystem(self.world)
        self.buff_system = BuffSystem()
        # WK124-T4a: clerics heal wounded allied heroes (deterministic, no RNG).
        # Inert when no ally is wounded -> keeps the WK67 AI-decision digest green.
        self.cleric_heal_system = ClericHealSystem()
        self.building_factory = BuildingFactory()
        self.bounty_system = BountySystem()
        # WK159 item 4: royal-decree runtime state (SimEngine-owned; WK151
        # architecture). ``_active_decree`` is a frozen RoyalDecreeSnapshot or
        # None; expiry/cooldown advance ONLY inside update(). Inert (None/0)
        # until the player command activates one — digest-safe by construction.
        self._active_decree = None
        self._decree_cooldown_until_ms = 0
        self._decree_threat_cache = (-1, False)  # (sim_ms, threat_present)
        self.poi_interaction_system = POIInteractionSystem()
        # WK126: player-funded quests (Herald's Post). Mirrors bounty_system; the
        # system tick EARLY-RETURNS when there are no quests and givers spawn only
        # from a constructed Herald's Post, so the WK67 digest scenario (no posts,
        # no quests) never executes any quest path.
        self.quest_system = QuestSystem()
        # WK138: quest-chain runtime registration. The system is a no-op while
        # no chains are live, so wiring it here keeps the cadence/read-model
        # surface available without changing the empty/default path.
        self.quest_chain_system = QuestChainSystem()
        # WK165 P2-21: quest/chain event subscribers are quest-critical — their
        # faults latch on the bus (and RE-RAISE under DETERMINISTIC_SIM/tests)
        # instead of vanishing in the subscriber sandbox, because a silently
        # disabled defeat hook stalls a chain forever. Render/audio subscribers
        # keep production swallow semantics. Inert while neither system
        # subscribes (no chains live) — digest-safe in the WK67 scenario.
        self.event_bus.mark_critical_owner(self.quest_system)
        self.event_bus.mark_critical_owner(self.quest_chain_system)
        # WK139: boss/elite encounter runtime registration. The system itself
        # early-returns when no bosses/elites are active, so registering it here
        # keeps the read-model surface available without changing the empty/default path.
        from game.systems.boss_encounter import BossEncounterSystem
        self.boss_encounter_system = BossEncounterSystem()
        self.quest_givers: list[QuestGiver] = []
        # WK131: seeded item drops on ENEMY_KILLED (constructing draws no RNG;
        # rolls happen only when a kill event routes through _route_combat_events,
        # so the WK67 digest scenario Ã¢â‚¬â€ which has no enemies Ã¢â‚¬â€ never draws).
        from game.systems.loot import LootSystem
        self.loot_system = LootSystem()

        # WK61-FEAT-004: Rubble records for destroyed buildings.
        self.rubble_records: list = []

        # Selection: WK63 moved to GameEngine.selection (SelectionState); WK67
        # Move 5 deleted the dead sim-side `selected_*` stubs. The live selection
        # is owned by presentation/selection_state.py and the GameEngine wrapper
        # overrides gs["selected_*"] from SelectionState (engine.py:1475-1479).

        # WK57: Underground areas keyed by area_id
        self.underground_areas = {}

        # AI controller (wired by main.py / UrsinaApp)
        self.ai_controller = None
        self.stories = None

        # Tax collector (created after castle is placed)
        self.tax_collector = None

        # Fog-of-war dirty check state (Ursina consumes via snapshot.fog_revision)
        self._fog_revision = 0
        self._fog_revealers_snapshot = None

        # WK125-T2: publish the pause-frozen sim clock NOW (= 0) so entities
        # constructed before the first update() (e.g. starter heroes/buildings)
        # stamp their timestamps from sim-time, not the wall clock. Without this
        # now_ms() would still fall back to pygame.time.get_ticks() during the
        # construction window, giving a huge first-stamp (negative stuck-delta /
        # delayed first meal) on the very first tick.
        set_sim_now_ms(self._sim_now_ms)

    def _reset_global_sim_state(self) -> None:
        """WK68 R0: reset every module/class-global piece of sim state per build.

        Several sim subsystems keep *module-level* or *class-level* mutable state
        that Ã¢â‚¬â€ unlike instance state Ã¢â‚¬â€ survives across `SimEngine`/`GameEngine`
        constructions inside one process. With seeded determinism that carry-over
        makes two same-seed in-process builds diverge (the keystone WK67
        AI-decision digest drifts build-to-build; observed in the
        `tests/test_wk67_ai_boundary.py` PM NOTE). A *fresh* process starts clean,
        so this reset is a NO-OP on the first build in a process and only matters
        on the 2nd+ in-process build Ã¢â‚¬â€ which is why it leaves the WK67 digest
        (`b73961Ã¢â‚¬Â¦`) byte-identical (see the digest guardrail note below).

        Resets, in order:
        1. `Peasant._spawn_counter` (class-global) Ã¢â‚¬â€ drives the deterministic idle
           offset slot (peasant.py). Carry-over moves a fog revealer's grid tile
           and drifts `_fog_revision` Ã‚Â±1 cross-instance (WK67 fog reset).
        2. The monotonic entity-ID counters (`_next_*_id`) in each entity module Ã¢â‚¬â€
           IDs are labels, not positions, so these do not move the digest, but
           folding them in here makes ID streams reproducible across in-process
           builds (a guardrail for any future ID-keyed determinism).
        3. `RESEARCH_UNLOCKS` (module-global dict in buildings/base.py) Ã¢â‚¬â€ mutated
           in place by `unlock_research()` and never reset; a prior build/test
           that unlocks weapon/armor upgrades changes the blacksmith catalogue and
           shifts hero shopping/decisions.
        4. The shared AI RNG `ai.basic_ai._AI_RNG` Ã¢â‚¬â€ re-seeded to the per-build
           seed so the patrol/wander stream does not keep advancing from where the
           previous in-process build's tick loop left off.

        The `_AI_RNG` reseed (step 4) is GUARDED behind `config.DETERMINISTIC_SIM`:
        in normal (non-deterministic) play `_AI_RNG` stays at its shipped
        import-frozen state, so this reset is a zero-real-play-behavior change
        there. The reseed only runs under deterministic mode, where it exists
        purely so in-process captures/tests reproduce. The other three resets
        (steps 1-3) are UNCONDITIONAL Ã¢â‚¬â€ they are per-new-game correctness, not
        determinism-only.

        DIGEST GUARDRAIL (read before changing the `_AI_RNG` reseed):
        The WK67 keystone digest `b73961Ã¢â‚¬Â¦` was captured from
        `_build_digest_engine`, which re-seeds `_AI_RNG` with `.seed(SIM_SEED)`
        BEFORE building the engine (the "reference recipe"). To keep that digest
        byte-identical, this reset re-applies *exactly that same* reseed under
        deterministic mode: `_AI_RNG.seed(int(config.SIM_SEED))`. NOTE: the
        natural fresh-import state of `_AI_RNG` is
        `random.Random(_derive_seed("ai_basic"))` (base seed at import time),
        which is NOT the same state as `.seed(SIM_SEED)`; reseeding to that
        derived state instead WOULD move the digest. We deliberately mirror the
        established `.seed(SIM_SEED)` reference recipe so the digest pin holds and
        deterministic in-process builds stay reproducible. (Proper per-sim RNG
        injection is the deferred Round B `research_state.py`/RNG-injection
        refactor.)
        """
        import config
        import ai.basic_ai as _basic_ai
        import game.entities.buildings.base as _buildings_base
        from game.entities import enemy as _enemy
        from game.entities import guard as _guard
        from game.entities import peasant as _peasant
        from game.entities import rubble as _rubble

        invalidate_blocked_cache()

        # 1. Class-global peasant idle-offset counter (fog-revision determinism).
        Peasant._spawn_counter = 0

        # 2. Monotonic per-entity-module ID counters (deterministic spawn-order IDs).
        _enemy._next_enemy_id = 0
        _guard._next_guard_id = 0
        _peasant._next_peasant_id = 0
        _rubble._next_rubble_id = 0
        _buildings_base._next_building_id = 0
        # WK126: quest-ID counter (class-global on Quest, same family as above).
        from game.systems.quest import Quest as _Quest
        _Quest._NEXT_ID = 1
        # WK160 (Restart on the WK151 1C reset contract): the remaining
        # module/class-global carriers named by the contract. All are no-ops on
        # the first build in a fresh process (empty/initial state), so the WK67
        # keystone digest is unmoved; they only matter for 2nd+ in-process
        # builds — exactly the production Restart path.
        from game.systems.bounty import Bounty as _Bounty
        _Bounty._NEXT_ID = 1
        try:
            # Ambient daily-life memory holds stale live target_ref objects from
            # the previous session (WK151 1C bullet 1).
            from ai.behaviors.daily_life import reset_ambient_memory as _reset_ambient
            _reset_ambient()
        except Exception:
            pass
        try:
            # Pathfinding per-frame budget/diagnostic counters (WK151 1C bullet
            # 3; the path cache + blocked-tile cache/key are already cleared by
            # invalidate_blocked_cache() above).
            from game.systems.perf_stats import reset_pathfinding as _reset_pf
            _reset_pf()
        except Exception:
            pass

        # 3. Kingdom-wide research-unlock dict (module-global, mutated in place).
        for _research_key in _buildings_base.RESEARCH_UNLOCKS:
            _buildings_base.RESEARCH_UNLOCKS[_research_key] = False

        # 3b. WK159: tax-stance module mirror (game/systems/economy.py). A stance
        #     chosen in a prior in-process build must not leak into this one;
        #     "normal" == exactly TAX_RATE, so this is a no-op on a fresh process.
        from game.systems.economy import reset_tax_stance as _reset_tax_stance
        _reset_tax_stance()

        # 4. Shared AI RNG re-seed Ã¢â‚¬â€ ONLY under deterministic mode. In normal play
        #    _AI_RNG stays at its shipped import-frozen state (zero real-play
        #    behavior change); the reseed exists purely so deterministic in-process
        #    captures/tests reproduce (mirrors the WK67 digest reference recipe so
        #    the keystone digest stays byte-identical Ã¢â‚¬â€ see the guardrail note).
        if config.DETERMINISTIC_SIM:
            _basic_ai._AI_RNG.seed(int(config.SIM_SEED))

    def _init_trees_from_world(self) -> None:
        from game.sim import lumber
        lumber.init_trees_from_world(self)

    # ------------------------------------------------------------------
    # Mythos S5: tree growth index maintenance (dict + blocking-tile set)
    # ------------------------------------------------------------------
    # The blocking set mirrors {k for k, g in _tree_growth_by_tile.items() if
    # g >= 0.75} (the world.py walkability threshold). ALL growth-dict writes
    # must go through these helpers (or _rebuild_tree_blocking_set after a bulk
    # replace) so the two can never desync Ã¢â‚¬â€ pinned by tests/test_mythos_sim_tick.py.

    def _set_tree_growth(self, key: tuple[int, int], growth: float) -> None:
        self._tree_growth_by_tile[key] = growth
        if growth >= 0.75:
            self._blocked_tree_tiles.add(key)
        else:
            self._blocked_tree_tiles.discard(key)

    def _remove_tree_growth(self, key: tuple[int, int]) -> None:
        self._tree_growth_by_tile.pop(key, None)
        self._blocked_tree_tiles.discard(key)

    def _rebuild_tree_blocking_set(self) -> None:
        """Recompute the blocking set from the growth dict (bulk-replace sites)."""
        blocked = self._blocked_tree_tiles
        blocked.clear()
        for k, g in self._tree_growth_by_tile.items():
            if g >= 0.75:
                blocked.add(k)

    def _tree_growth_lookup(self, tx: int, ty: int) -> float:
        from game.sim import lumber
        return lumber.tree_growth_lookup(self, tx, ty)

    def remove_trees_in_footprint(self, grid_x: int, grid_y: int, w_tiles: int, h_tiles: int) -> int:
        from game.sim import lumber
        return lumber.remove_trees_in_footprint(self, grid_x, grid_y, w_tiles, h_tiles)

    def _emit_hud_message(self, text: str, color_rgb: tuple[int, int, int] | None = None) -> None:
        self.event_bus.emit(
            {
                "type": GameEventType.HUD_MESSAGE.value,
                "text": str(text),
                "color": tuple(color_rgb or (255, 255, 255)),
            }
        )

    def _on_boss_spawned(self, event: dict) -> None:
        """WK58: Handle boss_spawned event Ã¢â‚¬â€ add boss entity to enemies list."""
        boss = event.get("boss")
        if boss is not None and hasattr(self, "enemies"):
            self.enemies.append(boss)

    def _reset_poi_combat_spawns(self) -> None:
        """Keep object/world references private to this engine's pending registry."""
        for request in getattr(self, "_poi_spawn_requests", {}).values():
            self._finish_poi_combat_spawn(request, "cancelled")
        self._poi_spawn_session = getattr(self, "_poi_spawn_session", 0) + 1
        self._poi_spawn_world = self.world
        self._poi_spawn_requests = {}
        self._poi_spawn_pending = deque()
        self._poi_spawn_next_id = 0

    def _ensure_poi_spawn_world(self) -> None:
        if getattr(self, "_poi_spawn_world", None) is not self.world:
            self._reset_poi_combat_spawns()

    def _begin_poi_combat_spawn(self, poi, count, enemy_types, origin) -> dict:
        """Register once before queued emission; return primitive event metadata."""
        self._ensure_poi_spawn_world()
        activation = int(getattr(poi, "interaction_count", 0))
        if (getattr(poi, "_combat_spawn_session", None) == self._poi_spawn_session
                and getattr(poi, "_combat_spawn_activation", None) == activation):
            return {"poi_spawn_session": self._poi_spawn_session,
                    "poi_spawn_request_id": poi._combat_spawn_request_id,
                    "poi_spawn_activation": activation}
        self._poi_spawn_next_id += 1
        key = self._poi_spawn_next_id
        poi._combat_spawn_session = self._poi_spawn_session
        poi._combat_spawn_request_id = key
        poi._combat_spawn_activation = activation
        poi._combat_spawn_status = "pending"
        request = {"id": key, "session": self._poi_spawn_session, "activation": activation,
                   "poi": poi, "world": self.world, "origin": tuple(origin),
                   "footprint": (poi.grid_x, poi.grid_y, *poi.size),
                   "count": int(count), "types": tuple(enemy_types) or ("goblin",),
                   "state": "awaiting_event", "next_ms": 0}
        self._poi_spawn_requests[key] = request
        if not self._poi_spawn_is_current(request) or request["count"] <= 0:
            self._finish_poi_combat_spawn(request, "cancelled")
            self._poi_spawn_requests.pop(key, None)
        return {"poi_spawn_session": self._poi_spawn_session,
                "poi_spawn_request_id": key, "poi_spawn_activation": activation}

    def _poi_spawn_is_current(self, request) -> bool:
        poi = request["poi"]
        return bool(request["world"] is self.world
                    and request["session"] == self._poi_spawn_session
                    and any(poi is item for item in self.pois)
                    and any(poi is item for item in self.buildings)
                    and getattr(poi, "is_alive", False)
                    and (poi.grid_x, poi.grid_y, *poi.size) == request["footprint"]
                    and getattr(poi, "interaction_count", 0) == request["activation"]
                    and getattr(poi, "_combat_spawn_request_id", None) == request["id"]
                    and getattr(poi, "_combat_spawn_session", None) == request["session"])

    @staticmethod
    def _finish_poi_combat_spawn(request, state) -> None:
        request["state"] = state
        poi = request["poi"]
        if (getattr(poi, "_combat_spawn_session", None) == request["session"]
                and getattr(poi, "_combat_spawn_request_id", None) == request["id"]):
            poi._combat_spawn_status = state

    def _commit_poi_combat_spawn(self, request) -> bool:
        """True means resolved (committed/cancelled); False retains the encounter."""
        if not self._poi_spawn_is_current(request):
            self._finish_poi_combat_spawn(request, "cancelled")
            self._poi_spawn_requests.pop(request["id"], None)
            return True
        from config import TILE_SIZE
        from game.entities.enemy import Goblin, Skeleton, Bandit
        from game.sim.placement import repair_perimeter_point
        from game.systems.pathfinding import blocked_tiles_for

        classes = {"goblin": Goblin, "skeleton": Skeleton, "bandit": Bandit}
        rng = get_rng("poi_combat_spawn")
        preview = clone_rng(rng)
        blocked = blocked_tiles_for(self.buildings)
        plan = []
        poi = request["poi"]
        for index in range(request["count"]):
            kind = request["types"][index % len(request["types"])]
            legacy = (request["origin"][0] + (preview.random() - .5) * TILE_SIZE,
                      request["origin"][1] + (preview.random() - .5) * TILE_SIZE)
            point = repair_perimeter_point(
                self.world, blocked, request["footprint"], legacy,
                stable_key=f"poi_combat:{poi.entity_id}:{request['activation']}", slot_counter=index)
            if point is None:
                return False
            plan.append((classes.get(kind, Goblin), point))
        rng.setstate(preview.getstate())
        for enemy_class, point in plan:
            self.enemies.append(enemy_class(*point))
        self._finish_poi_combat_spawn(request, "committed")
        self._poi_spawn_requests.pop(request["id"], None)
        return True

    def _retry_poi_combat_spawns(self, dt: float) -> None:
        """One queued encounter per active update; rotate even a not-yet-due head."""
        if dt <= 0:
            return
        self._ensure_poi_spawn_world()
        if not self._poi_spawn_pending:
            return
        key = self._poi_spawn_pending.popleft()
        request = self._poi_spawn_requests.get(key)
        if request is None:
            return
        if not self._poi_spawn_is_current(request):
            self._finish_poi_combat_spawn(request, "cancelled")
            self._poi_spawn_requests.pop(key, None)
            return
        if self._sim_now_ms >= request["next_ms"]:
            if self._commit_poi_combat_spawn(request):
                return
            request["next_ms"] = self._sim_now_ms + 500
        self._poi_spawn_pending.append(key)

    def _on_poi_combat_triggered(self, event: dict) -> None:
        """Consume a current producer activation once, retaining no-space births."""
        self._ensure_poi_spawn_world()
        key = event.get("poi_spawn_request_id")
        if not isinstance(key, int):
            return
        request = self._poi_spawn_requests.get(key)
        if (request is None or request["state"] != "awaiting_event"
                or request["poi"] is not event.get("poi")
                or request["session"] != event.get("poi_spawn_session")
                or request["activation"] != event.get("poi_spawn_activation")):
            return
        request["state"] = "pending"
        if not self._commit_poi_combat_spawn(request):
            request["next_ms"] = self._sim_now_ms + 500
            self._poi_spawn_pending.append(key)

    def setup_initial_state(self) -> None:
        """Set up initial sim state (no camera/UI side effects)."""
        # WK58: Listen for boss spawn events from POI interactions.
        # WK56: Listen for POI combat trigger events to spawn enemies.
        if hasattr(self, "event_bus") and self.event_bus:
            self.event_bus.subscribe("boss_spawned", self._on_boss_spawned)
            self.event_bus.subscribe("poi_combat_triggered", self._on_poi_combat_triggered)

        center_x = MAP_WIDTH // 2 - 1
        center_y = MAP_HEIGHT // 2 - 1

        castle = Castle(center_x, center_y)
        if hasattr(castle, "is_constructed"):
            castle.is_constructed = True
        if hasattr(castle, "construction_started"):
            castle.construction_started = True
        self.buildings.append(castle)
        if hasattr(castle, "set_event_bus"):
            castle.set_event_bus(self.event_bus)

        self.tax_collector = TaxCollector(castle)

        for dy in range(castle.size[1]):
            for dx in range(castle.size[0]):
                self.world.set_tile(center_x + dx, center_y + dy, 2)  # PATH

        # WK60 Feature 6: Place pre-constructed starting buildings around the castle.
        for btype, gx, gy in STARTING_BUILDINGS:
            bld = self.building_factory.create(btype, gx, gy)
            if bld is None:
                continue
            bld.is_constructed = True
            bld.construction_started = True
            bld.hp = bld.max_hp
            self.buildings.append(bld)
            if hasattr(bld, "set_event_bus"):
                bld.set_event_bus(self.event_bus)
            # Clear trees from the footprint before placing path tiles.
            bw, bh = bld.size
            self.remove_trees_in_footprint(gx, gy, bw, bh)
            # Lay path tiles under the footprint (same pattern as castle).
            for dy in range(bh):
                for dx in range(bw):
                    self.world.set_tile(gx + dx, gy + dy, 2)  # PATH

        self.lair_system.spawn_initial_lairs(self.buildings, castle)

        # WK54: Generate POIs after buildings and lairs are placed
        try:
            from game.systems.poi_placement import POIPlacementSystem
            from game.sim.determinism import get_rng

            poi_system = POIPlacementSystem()
            poi_rng = get_rng("poi_placement")
            pois = poi_system.generate_pois(
                self.world, self.buildings,
                getattr(self.lair_system, 'lairs', []), poi_rng,
            )
            for poi in pois:
                poi.is_constructed = True
                self.buildings.append(poi)
            self.pois = pois  # quick-access list (also in self.buildings)
        except Exception:
            self.pois = []

        # WK57: Generate underground areas for cave/mine entrances
        self.underground_areas = {}
        try:
            from game.underground import generate_underground_area
            ug_rng = get_rng("underground_gen")
            for poi in getattr(self, 'pois', []):
                poi_type = getattr(getattr(poi, 'poi_def', None), 'poi_type', '')
                if poi_type in ('poi_cave_entrance', 'poi_mine_entrance'):
                    area = generate_underground_area(poi, ug_rng)
                    self.underground_areas[area.area_id] = area
        except (ImportError, Exception):
            self.underground_areas = {}

        # WK57 Wave 5: Wire underground areas into POI interaction system
        self.poi_interaction_system._underground_areas = self.underground_areas
        self.poi_interaction_system._sim_engine = self

        # WK57 Wave 4: Init underground fog grids + layer-aware pathfinder
        for _area_id, _area in self.underground_areas.items():
            self.world.init_underground_fog(_area)
        try:
            from game.systems.pathfinding import LayerPathfinder
            self.layer_pathfinder = LayerPathfinder(self.world, self.underground_areas)
        except (ImportError, Exception):
            self.layer_pathfinder = None

        # WK54: Flatten terrain under all buildings (including POIs)
        if hasattr(self.world, 'flatten_building_footprints'):
            self.world.flatten_building_footprints(self.buildings)

        self._update_fog_of_war()

        from config import KINGDOM_STORIES
        if KINGDOM_STORIES:
            from game.systems.realm_stories import RealmStories
            self.stories = RealmStories(self)

    def _build_system_context(self) -> SystemContext:
        castle = next(
            (b for b in self.buildings if getattr(b, "building_type", None) == "castle"),
            None,
        )
        return SystemContext(
            heroes=self.heroes,
            enemies=self.enemies,
            buildings=self.buildings,
            world=self.world,
            economy=self.economy,
            event_bus=self.event_bus,
            peasants=self.peasants,
            guards=self.guards,
            bounties=self.bounty_system.get_unclaimed_bounties(),
            pois=list(getattr(self, "pois", []) or []),
            rubble_records=list(getattr(self, "rubble_records", []) or []),
            lairs=list(getattr(self.lair_system, "lairs", []) or []),
            castle=castle,
            quest_givers=self.quest_givers,
            tax_collector=self.tax_collector,
        )

    def get_game_state(
        self,
        *,
        screen_w: int,
        screen_h: int,
        display_mode: str,
        window_size: tuple[int, int],
        placing_building_type,
        debug_ui: bool,
        micro_view_mode,
        micro_view_building,
        micro_view_quest_hero,
        micro_view_quest_data,
        right_panel_rect,
        llm_available: bool,
        ui_cursor_pos,
    ) -> dict:
        from game.sim.hero_profile import LazyHeroProfiles, build_hero_profile_snapshot
        from game.sim.timebase import now_ms as sim_now_ms

        _ms = int(sim_now_ms())
        # WK123 C2: profiles cover alive heroes plus dead heroes still inside
        # the retention window. ``build_hero_profile_snapshot`` is the heaviest
        # per-hero per-frame work (it sorts known_places + profile_memory), so
        # skipping long-dead heroes bounds this O(all-time hires) cost to
        # O(alive + recently-dead). The window is enforced here AND by the cull in
        # ``tick`` Ã¢â‚¬â€ heroes past it are removed from self.heroes entirely. Within the
        # window the profile is identical to today's, preserving the watch-card /
        # recall / memorial reads for a freshly-dead pinned hero.
        #
        # Mythos S5 (lazy-hero-profiles): the eligible-id set is resolved HERE
        # (same as the old eager loop), but each snapshot is built only on first
        # HUD access (LazyHeroProfiles) Ã¢â‚¬â€ repo-wide the mapping is read via
        # .get()/`in` for at most the pinned/selected hero per frame, so the
        # ~26-hero x 20Hz eager build was almost entirely waste.
        # KINGDOM_LAZY_HERO_PROFILES=0 restores the eager build (A/B hatch).
        _eligible: dict[str, object] = {}
        for _h in self.heroes:
            _hid = getattr(_h, "hero_id", None)
            if _hid is None:
                continue
            if not getattr(_h, "is_alive", True):
                _dead_since = getattr(_h, "_dead_since_ms", None)
                if _dead_since is not None and (_ms - int(_dead_since)) > DEAD_HERO_RETENTION_MS:
                    continue
            _eligible[str(_hid)] = _h
        if _LAZY_HERO_PROFILES:
            hero_profiles_by_id: dict[str, object] = LazyHeroProfiles(_eligible, self, _ms)
        else:
            hero_profiles_by_id = {
                _hid: build_hero_profile_snapshot(_h, self, now_ms=_ms)
                for _hid, _h in _eligible.items()
            }
        # WK67 Move 5: dead sim-side selection reads removed. Selection is
        # presentation-owned; the GameEngine wrapper overrides these keys from
        # SelectionState and recomputes selected_hero_profile (engine.py:1475-1486).

        castle = next((b for b in self.buildings if getattr(b, "building_type", None) == "castle"), None)

        # WK159 item 6: income legibility read-model (realized vs pending shown
        # DISTINCTLY). Realized = income ledger (tax deliveries + trading-post
        # credits already in the treasury). Pending = gold en route: building
        # tax stashes, the collector's carried gold, heroes' reserved taxed_gold.
        _pending_buildings = sum(int(getattr(b, "stored_tax_gold", 0) or 0) for b in self.buildings)
        _pending_collector = int(getattr(self.tax_collector, "carried_gold", 0) or 0)
        _pending_heroes = sum(
            int(getattr(h, "taxed_gold", 0) or 0)
            for h in self.heroes
            if getattr(h, "is_alive", True)
        )
        return {
            "screen_w": int(screen_w),
            "screen_h": int(screen_h),
            "sim_now_ms": _ms,
            "kingdom_history": self.stories.history if self.stories else "",
            "kingdom_name": self.stories.name if self.stories else "",
            "kingdom_news": self.stories.news if self.stories else (),
            # --- WK159 additive UI read-models (engine lane -> UI lane) ---
            "income_per_min": int(self.economy.income_per_min(_ms)),
            "income_breakdown_per_min": self.economy.income_breakdown_per_min(_ms),
            "pending_tax_gold": int(_pending_buildings + _pending_collector + _pending_heroes),
            "pending_tax_breakdown": {
                "buildings": int(_pending_buildings),
                "collector": int(_pending_collector),
                "heroes": int(_pending_heroes),
            },
            "tax_stance": str(getattr(self.economy, "tax_stance", "normal")),
            "tax_stance_state": self.tax_stance_state(),
            "castle_tier_state": self.castle_tier_state(),
            "decree_state": self.decree_state(),
            "display_mode": str(display_mode),
            "window_size": tuple(window_size),
            "gold": self.economy.player_gold,
            "heroes": self.heroes,
            "peasants": self.peasants,
            "guards": self.guards,
            "enemies": self.enemies,
            "buildings": self.buildings,
            "buildings_construction_progress": tuple(
                float(getattr(b, "construction_progress", 1.0)) for b in self.buildings
            ),
            "bounties": self.bounty_system.get_unclaimed_bounties(),
            "bounty_system": self.bounty_system,
            "wave": self.spawner.wave_number,
            # WK67 Move 5: sim no longer owns selection. These keys are placeholders
            # the GameEngine wrapper overrides from the presentation SelectionState
            # (engine.py:1475-1486); a direct (unwrapped) get_game_state() call gets
            # None selection, which is correct Ã¢â‚¬â€ the sim has no selection truth.
            "selected_hero": None,
            "hero_profiles_by_id": hero_profiles_by_id,
            "selected_hero_profile": None,
            "selected_building": None,
            "selected_peasant": None,
            "castle": castle,
            "economy": self.economy,
            "world": self.world,
            # WK46 Stage 3: pragmatic bridge so BuilderPeasant can call sim helpers without imports/cycles.
            "sim": self,
            "placing_building_type": placing_building_type,
            "debug_ui": bool(debug_ui),
            "micro_view_mode": micro_view_mode,
            "micro_view_building": micro_view_building,
            "micro_view_quest_hero": micro_view_quest_hero,
            "micro_view_quest_data": micro_view_quest_data,
            "right_panel_rect": right_panel_rect,
            "llm_available": bool(llm_available),
            "ui_cursor_pos": ui_cursor_pos,
        }

    def build_ai_view(self) -> "AiGameView":
        """Build the read-only AI-facing view of sim state (WK67 Move 5 / L3).

        This is the AI consumer path Ã¢â‚¬â€ separate from :meth:`get_game_state` (the
        UI dict). It exposes a read-only :class:`WorldView` and immutable facts
        (``player_gold``, ``wave``, read-only ``castle``); it carries NO
        ``economy``/``sim``/``engine``, so the AI can no longer hold or mutate a
        live sim service through it. Entity lists stay live (AI reads, never
        writes Ã¢â‚¬â€ AI-side DTOs are deferred).
        """
        from game.sim.ai_view import AiGameView, WorldView
        from game.sim.hero_commands import SimCommandSink

        castle = next(
            (b for b in self.buildings if getattr(b, "building_type", None) == "castle"),
            None,
        )
        # WK126-T4 / WK138 / WK139 populate: plain-data quest, quest-giver, chain,
        # boss, and elite snapshots for the AI (no live object refs the AI could
        # mutate). WK142 adds capture/rescue/revenge facts on the same primitive
        # read-model path. Each tuple defaults to () on a no-content engine, which
        # keeps the digest-safe no-op path intact. Passed conditionally so this
        # populate code lands cleanly even if one of the read-model fields ships
        # in a parallel wave.
        _read_model_kwargs = {}
        walls = getattr(self.world, "fortifications", None)
        if walls and walls.alerts:
            _read_model_kwargs["wall_attackers"] = tuple(
                e.entity_id for e in self.enemies
                if getattr(e, "wall_alarm_until", 0) > walls.time and e.is_alive
            )
        _view_fields = getattr(AiGameView, "__dataclass_fields__", {})
        if "quests" in _view_fields:
            _read_model_kwargs["quests"] = tuple(
                q.to_ai_info() for q in self.quest_system.get_active_quests()
            )
        if "quest_givers" in _view_fields:
            _read_model_kwargs["quest_givers"] = tuple(g.to_ai_info() for g in self.quest_givers)
        if "quest_chains" in _view_fields:
            _read_model_kwargs["quest_chains"] = self._active_quest_chain_views()
        if "captured_heroes" in _view_fields:
            _read_model_kwargs["captured_heroes"] = self._active_captured_hero_views()
        if "rescue_opportunities" in _view_fields:
            _read_model_kwargs["rescue_opportunities"] = self._active_rescue_opportunity_views()
        if "boss_kill_memories" in _view_fields:
            _read_model_kwargs["boss_kill_memories"] = self._active_boss_kill_memory_views()
        if "revenge_opportunities" in _view_fields:
            _read_model_kwargs["revenge_opportunities"] = self._active_revenge_opportunity_views()
        _boss_views = self._active_boss_encounter_views()
        _elite_views = self._active_elite_views()
        if "boss_encounters" in _view_fields:
            _read_model_kwargs["boss_encounters"] = _boss_views
        if "elite_enemies" in _view_fields:
            _read_model_kwargs["elite_enemies"] = _elite_views
        if "elite_encounters" in _view_fields:
            _read_model_kwargs["elite_encounters"] = _elite_views
        view = AiGameView(
            world=WorldView(self.world),
            heroes=tuple(self.heroes),
            enemies=tuple(self.enemies),
            buildings=tuple(self.buildings),
            bounties=tuple(self.bounty_system.get_unclaimed_bounties()),
            pois=tuple(self.pois),
            player_gold=int(self.economy.player_gold),
            castle=castle,
            wave=int(self.spawner.wave_number),
            # WK67 Move 6 (L3b): the AI proposes the shopping purchase through this
            # sim-owned synchronous sink; the sim applies it immediately.
            commands=SimCommandSink(self),
            **_read_model_kwargs,
        )
        # WK159 item 4 (Call to Arms): attach the FROZEN decree snapshot to the
        # view ONLY while the decree is active AND a real threat exists this
        # tick (WK151 'active only while a real threat exists'). Attached via
        # the established frozen-dataclass side-channel (same mechanism as the
        # Mythos per-tick threat memo in ai/behaviors/defense.py) so AiGameView
        # keeps its field list; defense.py reads it with getattr(view,
        # "royal_decree", None) — absent == pre-WK159 behavior, byte-identical.
        # Formalizing the field on AiGameView is flagged to Agent 03.
        _decree = self._active_decree
        if (
            _decree is not None
            and self._sim_now_ms < int(_decree.active_until_ms)
            and self._decree_threat_present()
        ):
            object.__setattr__(view, "royal_decree", _decree)
        return view

    def _active_read_model_views(self, system_attr: str, *getter_names: str) -> tuple:
        """Return a read-model tuple from a system, or () when unavailable."""
        system = getattr(self, system_attr, None)
        if system is None:
            return ()
        for getter_name in getter_names:
            getter = getattr(system, getter_name, None)
            if callable(getter):
                values = getter()
                return () if values is None else tuple(values)
        return ()

    def _active_read_model_views_from_systems(
        self,
        system_attrs: tuple[str, ...],
        *getter_names: str,
    ) -> tuple:
        """Return a read-model tuple from the first system exposing a getter."""
        for system_attr in system_attrs:
            system = getattr(self, system_attr, None)
            if system is None:
                continue
            for getter_name in getter_names:
                getter = getattr(system, getter_name, None)
                if callable(getter):
                    values = getter()
                    return () if values is None else tuple(values)
        return ()

    def _active_quest_chain_views(self) -> tuple:
        """Return read-only quest-chain snapshots, or () when no chains are live."""
        return self._active_read_model_views(
            "quest_chain_system",
            "get_active_chain_snapshots",
            "get_active_chain_views",
            "get_active_chains",
        )

    def _active_boss_encounter_views(self) -> tuple:
        """Return read-only boss snapshots, or () when no bosses are live."""
        return self._active_read_model_views(
            "boss_encounter_system",
            "get_active_boss_snapshots",
            "get_active_boss_views",
            "get_active_boss_encounters",
        )

    def _active_elite_views(self) -> tuple:
        """Return read-only elite snapshots, or () when no elites are live."""
        return self._active_read_model_views(
            "boss_encounter_system",
            "get_active_elite_snapshots",
            "get_active_elite_views",
            "get_active_elites",
        )

    def _active_captured_hero_views(self) -> tuple:
        """Return read-only captured-hero snapshots, or () when no captures are live."""
        return self._active_read_model_views_from_systems(
            ("quest_chain_system", "capture_system", "rescue_system", "rescue_revenge_system"),
            "get_active_captured_hero_snapshots",
            "get_active_captured_heroes",
            "get_active_capture_snapshots",
        )

    def _active_rescue_opportunity_views(self) -> tuple:
        """Return read-only rescue-opportunity snapshots, or () when none are live."""
        return self._active_read_model_views_from_systems(
            ("quest_chain_system", "capture_system", "rescue_system", "rescue_revenge_system"),
            "get_active_rescue_opportunity_snapshots",
            "get_active_rescue_opportunities",
            "get_active_rescue_views",
        )

    def _active_boss_kill_memory_views(self) -> tuple:
        """Return read-only boss-kill memories, or () when none are live."""
        return self._active_read_model_views_from_systems(
            ("boss_encounter_system", "revenge_system", "rescue_revenge_system"),
            "get_active_boss_kill_memory_snapshots",
            "get_active_boss_kill_memories",
            "get_active_boss_kill_memory_views",
        )

    def _active_revenge_opportunity_views(self) -> tuple:
        """Return read-only revenge-opportunity snapshots, or () when none are live."""
        return self._active_read_model_views_from_systems(
            ("boss_encounter_system", "revenge_system", "rescue_revenge_system"),
            "get_active_revenge_opportunity_snapshots",
            "get_active_revenge_opportunities",
            "get_active_revenge_views",
        )

    def _normalize_player_quest_chain_type(self, chain_type) -> str | None:
        """Return the supported Herald's Post chain id, or None."""
        from game.content.quest_chains import (
            ASHWINGS_HOARD,
            BLACKBANNERS_TOLL,
            RELIC_OF_THE_OLD_SHRINE,
        )

        raw = getattr(chain_type, "chain_type", chain_type)
        value = str(raw or "")
        supported = {
            RELIC_OF_THE_OLD_SHRINE.chain_type,
            BLACKBANNERS_TOLL.chain_type,
            ASHWINGS_HOARD.chain_type,
        }
        return value if value in supported else None

    def _live_quest_giver_for_post(self, giver_id) -> QuestGiver | None:
        """Resolve a live QuestGiver whose Herald's Post can still offer work."""
        gid = str(giver_id or "")
        if not gid:
            return None
        for giver in self.quest_givers:
            if str(getattr(giver, "giver_id", "") or "") != gid:
                continue
            post = getattr(giver, "post", None)
            if post not in self.buildings:
                return None
            if str(getattr(post, "building_type", "") or "") != "herald_post":
                return None
            if getattr(post, "is_constructed", True) is not True:
                return None
            if int(getattr(post, "hp", 1) or 0) <= 0:
                return None
            return giver
        return None

    def _live_player_quest_chain_of_type(self, chain_type: str):
        system = getattr(self, "quest_chain_system", None)
        if system is None:
            return None
        for chain in list(getattr(system, "chains", []) or []):
            if (
                str(getattr(chain, "chain_type", "") or "") == str(chain_type)
                and str(getattr(chain, "status", "") or "") in {"offered", "active"}
            ):
                return chain
        return None

    def _has_open_quest_chain_for_giver(self, giver_id) -> bool:
        gid = str(giver_id or "")
        if not gid:
            return False
        system = getattr(self, "quest_chain_system", None)
        if system is None:
            return False
        for chain in list(getattr(system, "chains", []) or []):
            if str(getattr(chain, "status", "") or "") != "offered":
                continue
            facts = getattr(chain, "facts", {}) or {}
            if str(facts.get("giver_id", "") or "") == gid:
                return True
        return False

    @property
    def lumber_ops(self) -> "LumberOps":
        """Typed lumber accessor for sim entities (WK67 Move 6 / L3b).

        ``SimEngine`` already implements ``find_nearest_choppable_tree_for_builder``
        / ``chop_tree_at`` / ``harvest_log_at`` (the :class:`LumberOps` surface), so
        it is its own facade. The BuilderPeasant receives this through the
        sim-internal peasant update context instead of pulling the live ``sim`` out
        of the UI ``game_state`` dict.
        """
        return self

    def _live_chain_assigned_hero_ids(self) -> set[str]:
        """Hero ids already booked by a live (offered/active) quest chain.

        WK165 P1-6 seam: the auto-accept launcher consults this so one hero can
        never be double-booked across two live chains. Empty (and RNG-free)
        whenever no chains exist — digest-inert in the WK67 scenario.
        """
        system = getattr(self, "quest_chain_system", None)
        if system is None:
            return set()
        assigned: set[str] = set()
        for chain in list(getattr(system, "chains", []) or []):
            if str(getattr(chain, "status", "") or "") not in ("offered", "active"):
                continue
            hero_id = str(getattr(chain, "assigned_hero_id", "") or "")
            if hero_id:
                assigned.add(hero_id)
        return assigned

    def taken_hero_names(self) -> set[str]:
        """WK173 S3: names a new unnamed hire must not reuse this session.

        The session registry (names of every hero hired so far, including dead
        heroes already TTL-culled from ``self.heroes``) plus whatever is on the
        roster now (covers heroes added by non-hire paths). A fresh set, used
        for membership only — never iterated into sim state.
        """
        taken = set(getattr(self, "hero_names_used", ()) or ())
        for hero in self.heroes:
            name = getattr(hero, "name", None)
            if name:
                taken.add(str(name))
        return taken

    def register_hero_name(self, name) -> None:
        """WK173 S3: record a hired hero's name for the rest of the session."""
        if not name:
            return
        used = getattr(self, "hero_names_used", None)
        if used is None:
            used = self.hero_names_used = set()
        used.add(str(name))

    def _nearest_healthy_chain_hero(self, giver):
        # WK165 P1-6: exclude heroes already assigned to another live chain —
        # two back-to-back launches used to auto-book the same nearest hero.
        assigned = self._live_chain_assigned_hero_ids()
        candidates = (
            hero for hero in self.heroes
            if getattr(hero, "is_alive", False)
            and not getattr(hero, "is_captured", False)
            and str(getattr(hero, "hero_id", "") or "") not in assigned
            and float(getattr(hero, "hp", 0)) >= 0.5 * max(1, float(getattr(hero, "max_hp", 1)))
        )
        return min(
            candidates,
            key=lambda hero: (
                (float(hero.x) - giver.x) ** 2 + (float(hero.y) - giver.y) ** 2,
                str(hero.hero_id),
            ),
            default=None,
        )

    def create_quest_chain(
        self,
        giver_id,
        chain_type,
        hero_id=None,
        *,
        auto_accept: bool = True,
    ):
        """Start or offer a real WK138-WK143 quest chain from a Herald's Post.

        This is the player/test launcher seam for the Herald's Post UI. It only
        works for an existing QuestGiver attached to a live, constructed
        Herald's Post. Duplicate offered/active player-triggerable chains return
        the existing live instance instead of creating another.
        """
        giver = self._live_quest_giver_for_post(giver_id)
        if giver is None:
            return None

        normalized_type = self._normalize_player_quest_chain_type(chain_type)
        if normalized_type is None:
            return None

        existing = self._live_player_quest_chain_of_type(normalized_type)
        if existing is not None:
            facts = getattr(existing, "facts", None)
            if isinstance(facts, dict):
                facts.setdefault("giver_id", str(giver.giver_id))
            if str(getattr(existing, "status", "") or "") == "offered":
                giver.is_open = True
            return existing

        hero = None
        resolved_hero_id = None
        if hero_id is not None:
            resolved_hero_id = str(hero_id)
            hero = self.find_hero_by_id(resolved_hero_id)
            if hero is None or not getattr(hero, "is_alive", False) or getattr(hero, "is_captured", False):
                return None
        elif auto_accept:
            hero = self._nearest_healthy_chain_hero(giver)
            if hero is not None:
                resolved_hero_id = str(hero.hero_id)
            else:
                # An offer can wait for a recruit; an active unassigned chain fails on its first tick.
                auto_accept = False

        ctx = self._build_system_context()
        launchers = {
            "relic_of_the_old_shrine": (
                "start_relic_of_the_old_shrine",
                "offer_relic_of_the_old_shrine",
            ),
            "blackbanners_toll": (
                "start_blackbanners_toll",
                "offer_blackbanners_toll",
            ),
            "ashwings_hoard": (
                "start_ashwings_hoard",
                "offer_ashwings_hoard",
            ),
        }
        start_name, offer_name = launchers[normalized_type]
        method_name = start_name if auto_accept else offer_name
        launcher = getattr(self.quest_chain_system, method_name, None)
        if not callable(launcher):
            return None

        chain = launcher(
            ctx=ctx,
            hero=hero,
            hero_id=resolved_hero_id,
            event_bus=self.event_bus,
        )
        if chain is None:
            return None

        facts = getattr(chain, "facts", None)
        if isinstance(facts, dict):
            facts["giver_id"] = str(giver.giver_id)
        if not auto_accept or str(getattr(chain, "status", "") or "") == "offered":
            giver.is_open = True
        return chain

    def start_quest_chain_from_post(
        self,
        giver_id,
        chain_type,
        hero_id=None,
        *,
        auto_accept: bool = True,
    ):
        """Compatibility alias for UI/playtest callers."""
        return self.create_quest_chain(
            giver_id,
            chain_type,
            hero_id=hero_id,
            auto_accept=auto_accept,
        )

    def create_quest(self, giver_id, quest_type, target, reward, *, count=1):
        """WK126: fund (escrow) + arm a quest on a Herald's Post giver.

        THE engine action the quest-create UI (T9) calls on confirm: debits the
        treasury via ``economy.fund_quest`` (returns ``None`` if the player cannot
        afford it Ã¢â‚¬â€ no quest is created), creates the ``Quest``, emits
        ``QUEST_OFFERED``, and flips the giver's ``is_open`` immediately so the
        "!" marker shows without waiting a tick. Never called in the WK67 digest
        scenario (player-UI only).
        """
        reward = int(reward)
        if not self.economy.fund_quest(reward):
            return None
        quest = self.quest_system.create_quest(
            giver_id, quest_type, target, reward, count=count
        )
        self.event_bus.emit(
            {
                "type": GameEventType.QUEST_OFFERED.value,
                "quest_id": int(quest.quest_id),
                "quest_type": str(quest.quest_type),
                "giver_id": str(quest.giver_id),
                "reward": reward,
            }
        )
        gid = str(giver_id)
        for giver in self.quest_givers:
            if giver.giver_id == gid:
                giver.is_open = True
        return quest

    # ==================================================================
    # WK159 — The Sovereign's Hand: engine-side command seams.
    #
    # Every command below is the AUTHORITATIVE path (validation + atomic
    # treasury debit + state change + event). The UI lane emits these
    # commands and renders the returned/read-model state; it never mutates
    # economy or sim state itself. All of them are player-gated: never
    # called in the WK67 digest scenario, so they are digest-safe by
    # construction.
    # ==================================================================

    def town_defenses(self):
        from game.systems.fortifications import Fortifications
        if self.world.fortifications is None:
            self.world.fortifications = Fortifications(self)
        return self.world.fortifications

    def _castle_building(self):
        return next(
            (b for b in self.buildings if getattr(b, "building_type", None) == "castle"),
            None,
        )

    # ------------------------------------------------------------------
    # Item 4 — Royal decree: Call to Arms (WK151 architecture, decision D6)
    # ------------------------------------------------------------------
    def _decree_threat_present(self) -> bool:
        """True while a REAL threat exists: live enemies near the castle, or
        any own building threatened (recent damage / enemy within 6 tiles).

        Read-only + deterministic; memoized per sim tick (same value for every
        caller within one update). Cheap early-out when no enemy is alive.
        """
        cache_ms, cache_val = self._decree_threat_cache
        if cache_ms == self._sim_now_ms:
            return cache_val
        from game.systems.building_threat import building_threatened

        result = False
        enemies_alive = [e for e in self.enemies if getattr(e, "is_alive", False)]
        if enemies_alive:
            castle = self._castle_building()
            if castle is not None and building_threatened(castle, enemies_alive, radius_tiles=20):
                result = True
            else:
                for b in self.buildings:
                    if getattr(b, "hp", 0) <= 0:
                        continue
                    if getattr(b, "is_neutral", False) or getattr(b, "is_poi", False):
                        continue
                    if getattr(b, "is_lair", False) or hasattr(b, "stash_gold"):
                        continue
                    if building_threatened(b, enemies_alive, radius_tiles=6):
                        result = True
                        break
        self._decree_threat_cache = (self._sim_now_ms, result)
        return result

    def activate_decree(self, decree_id: str = "call_to_arms") -> dict:
        """Proclaim a royal decree. Atomic: every failure charges nothing.

        Validation order (WK151): disabled -> unknown -> already-active ->
        cooldown -> no-threat -> insufficient gold. On success the scoring
        snapshot is FROZEN here (later def/config changes never drift a live
        decree) and expiry/cooldown advance only in update().
        """
        from game.content.decrees import RoyalDecreeSnapshot, decrees_enabled, get_decree

        def _fail(reason: str) -> dict:
            state = self.decree_state(decree_id)
            state.update({"ok": False, "reason": reason})
            return state

        if not decrees_enabled():
            return _fail("disabled")
        decree = get_decree(decree_id)
        if decree is None:
            return _fail("unknown_decree")
        now_ms = int(self._sim_now_ms)
        if self._active_decree is not None and now_ms < int(self._active_decree.active_until_ms):
            return _fail("already_active")
        if now_ms < int(self._decree_cooldown_until_ms):
            return _fail("cooldown")
        if not self._decree_threat_present():
            return _fail("no_threat")
        if not self.economy.pay_decree(decree.decree_id, decree.cost):
            return _fail("insufficient_gold")

        snapshot = RoyalDecreeSnapshot(
            decree_id=decree.decree_id,
            name=decree.name,
            activated_ms=now_ms,
            active_until_ms=now_ms + int(decree.duration_ms),
            cooldown_until_ms=now_ms + int(decree.duration_ms) + int(decree.cooldown_ms),
            defend_willingness_bonus=float(decree.defend_willingness_bonus),
            defend_radius_bonus_tiles=int(decree.defend_radius_bonus_tiles),
        )
        self._active_decree = snapshot
        self._decree_cooldown_until_ms = int(snapshot.cooldown_until_ms)
        self.event_bus.emit({
            "type": "royal_decree_activated",
            "decree_id": decree.decree_id,
            "cost": int(decree.cost),
            "active_until_ms": int(snapshot.active_until_ms),
        })
        self._emit_hud_message(f"Decree proclaimed: {decree.name}!", (255, 215, 0))
        state = self.decree_state(decree_id)
        state.update({"ok": True, "reason": None})
        return state

    def decree_state(self, decree_id: str = "call_to_arms") -> dict:
        """Authoritative decree read-model for the UI lane (primitives only)."""
        from game.content.decrees import decrees_enabled, get_decree

        enabled = decrees_enabled()
        decree = get_decree(decree_id)
        now_ms = int(self._sim_now_ms)
        active = (
            self._active_decree is not None
            and now_ms < int(self._active_decree.active_until_ms)
            and str(self._active_decree.decree_id) == str(decree_id)
        )
        cooldown_remaining = max(0, int(self._decree_cooldown_until_ms) - now_ms)
        if decree is None:
            return {
                "enabled": bool(enabled),
                "decree_id": str(decree_id),
                "known": False,
                "active": False,
                "can_activate": False,
                "reason": "unknown_decree",
            }
        affordable = int(self.economy.player_gold) >= int(decree.cost)
        threat = self._decree_threat_present() if enabled else False
        reason = None
        if not enabled:
            reason = "disabled"
        elif active:
            reason = "already_active"
        elif cooldown_remaining > 0:
            reason = "cooldown"
        elif not threat:
            reason = "no_threat"
        elif not affordable:
            reason = "insufficient_gold"
        return {
            "enabled": bool(enabled),
            "known": True,
            "decree_id": str(decree.decree_id),
            "name": str(decree.name),
            "player_copy": str(decree.player_copy),
            "cost": int(decree.cost),
            "duration_ms": int(decree.duration_ms),
            "cooldown_ms": int(decree.cooldown_ms),
            "active": bool(active),
            "activated_ms": int(self._active_decree.activated_ms) if active else None,
            "active_until_ms": int(self._active_decree.active_until_ms) if active else None,
            "remaining_ms": max(0, int(self._active_decree.active_until_ms) - now_ms) if active else 0,
            "cooldown_until_ms": int(self._decree_cooldown_until_ms),
            "cooldown_remaining_ms": 0 if active else cooldown_remaining,
            "affordable": bool(affordable),
            "threat_present": bool(threat),
            "can_activate": bool(reason is None),
            "reason": reason,
        }

    # ------------------------------------------------------------------
    # Item 5 — Tax stance (Low / Normal / High)
    # ------------------------------------------------------------------
    def set_tax_stance(self, stance: str) -> dict:
        """Set the kingdom tax stance. Normal == exactly today's TAX_RATE flow."""
        before = str(getattr(self.economy, "tax_stance", "normal"))
        ok = self.economy.set_tax_stance(stance)
        state = self.tax_stance_state()
        state["ok"] = bool(ok)
        state["reason"] = None if ok else "unknown_stance"
        if ok and state["stance"] != before:
            self.event_bus.emit({
                "type": "tax_stance_changed",
                "stance": state["stance"],
                "rate": float(state["rate"]),
            })
            self._emit_hud_message(
                f"Tax stance: {state['stance'].title()} ({int(round(state['rate'] * 100))}%)",
                (255, 215, 0),
            )
        return state

    def tax_stance_state(self) -> dict:
        """Authoritative tax-stance read-model for the UI lane."""
        from game.systems.economy import TAX_STANCE_RATES

        stance = str(getattr(self.economy, "tax_stance", "normal"))
        return {
            "stance": stance,
            "rate": float(TAX_STANCE_RATES.get(stance, TAX_STANCE_RATES["normal"])),
            "stances": {name: float(rate) for name, rate in TAX_STANCE_RATES.items()},
        }

    # ------------------------------------------------------------------
    # Item 5 — Castle tiers ("Upgrade Castle", Palace contract revived)
    # ------------------------------------------------------------------
    def upgrade_castle(self) -> dict:
        """Upgrade the castle to the next tier ($500 / $1000, Palace parity).

        Atomic: unaffordable / max-tier / no-castle charge nothing. Effects:
        HP contract + caps on the castle instance; gates apply to NEW
        hires/builds only (existing buildings/heroes untouched).
        """
        from game.entities.buildings.base import (
            CASTLE_MAX_TIER,
            castle_tier,
            castle_tier_gates,
        )

        def _fail(reason: str) -> dict:
            state = self.castle_tier_state()
            state.update({"ok": False, "reason": reason})
            return state

        castle = self._castle_building()
        if castle is None:
            return _fail("no_castle")
        level = castle_tier(castle)
        if level >= CASTLE_MAX_TIER:
            return _fail("max_tier")
        cost = int(castle_tier_gates(level)["upgrade_cost"])
        if not self.economy.pay_castle_upgrade(cost, to_level=level + 1):
            return _fail("insufficient_gold")

        new_level = level + 1
        gates = castle_tier_gates(new_level)
        castle.level = new_level
        # Palace.upgrade parity: the new HP contract applies in full.
        castle.max_hp = int(gates["max_hp"])
        castle.hp = int(gates["max_hp"])
        castle.max_peasants = int(gates["max_peasants"])
        castle.max_tax_collectors = int(gates["max_tax_collectors"])
        castle.max_castle_guards = int(gates["max_castle_guards"])
        self.event_bus.emit({
            "type": "castle_upgraded",
            "level": int(new_level),
            "cost": int(cost),
        })
        self._emit_hud_message(f"Castle upgraded to Tier {new_level}!", (255, 215, 0))
        state = self.castle_tier_state()
        state.update({"ok": True, "reason": None})
        return state

    def castle_tier_state(self) -> dict:
        """Authoritative castle-tier read-model for the UI lane."""
        from game.entities.buildings.base import (
            CASTLE_MAX_TIER,
            castle_tier,
            castle_tier_gates,
            is_gated_guild_building_type,
            is_temple_building_type,
        )

        castle = self._castle_building()
        if castle is None:
            return {"tier": 0, "max_tier": CASTLE_MAX_TIER, "can_upgrade": False, "reason": "no_castle"}
        level = castle_tier(castle)
        gates = castle_tier_gates(level)
        cost = int(gates["upgrade_cost"])
        guild_count = sum(
            1 for b in self.buildings
            if getattr(b, "hp", 0) > 0 and is_gated_guild_building_type(getattr(b, "building_type", ""))
        )
        temple_count = sum(
            1 for b in self.buildings
            if getattr(b, "hp", 0) > 0 and is_temple_building_type(getattr(b, "building_type", ""))
        )
        at_max = level >= CASTLE_MAX_TIER
        affordable = (not at_max) and int(self.economy.player_gold) >= cost
        reason = None
        if at_max:
            reason = "max_tier"
        elif not affordable:
            reason = "insufficient_gold"
        return {
            "tier": int(level),
            "max_tier": int(CASTLE_MAX_TIER),
            "upgrade_cost": 0 if at_max else cost,
            "can_upgrade": bool(reason is None),
            "affordable": bool(affordable),
            "reason": reason,
            "gates": {k: int(v) for k, v in gates.items()},
            "next_gates": (
                {k: int(v) for k, v in castle_tier_gates(level + 1).items()} if not at_max else None
            ),
            "counts": {
                "guilds": int(guild_count),
                "temples": int(temple_count),
            },
        }

    def building_gate_state(self, building_type) -> dict:
        """Castle-tier build gate for ONE building type (NEW builds only).

        The placement facade refuses a gated build; the UI lane uses this to
        grey the catalog entry with a reason. Non-gated types always pass.
        """
        from game.entities.buildings.base import (
            castle_tier,
            castle_tier_gates,
            is_gated_guild_building_type,
            is_temple_building_type,
        )

        bt = str(getattr(building_type, "value", building_type) or "").lower()
        castle = self._castle_building()
        level = castle_tier(castle) if castle is not None else 1
        gates = castle_tier_gates(level)
        if is_gated_guild_building_type(bt):
            cap = int(gates["max_guilds"])
            count = sum(
                1 for b in self.buildings
                if getattr(b, "hp", 0) > 0 and is_gated_guild_building_type(getattr(b, "building_type", ""))
            )
            allowed = count < cap
            return {
                "building_type": bt, "allowed": bool(allowed), "gate": "guilds",
                "cap": cap, "count": int(count), "tier": int(level),
                "reason": None if allowed else "guild_cap",
            }
        if is_temple_building_type(bt):
            cap = int(gates["max_temples"])
            count = sum(
                1 for b in self.buildings
                if getattr(b, "hp", 0) > 0 and is_temple_building_type(getattr(b, "building_type", ""))
            )
            allowed = count < cap
            return {
                "building_type": bt, "allowed": bool(allowed), "gate": "temples",
                "cap": cap, "count": int(count), "tier": int(level),
                "reason": None if allowed else "temple_cap",
            }
        return {"building_type": bt, "allowed": True, "gate": None, "cap": None,
                "count": None, "tier": int(level), "reason": None}

    def _castle_peasant_cap(self, castle) -> int:
        """Baseline regular-peasant workforce cap (castle tier raises it).

        Default 2 == the pre-WK159 hard-coded baseline (tier-1 Palace parity),
        so an un-upgraded castle is digest-identical.
        """
        try:
            return max(1, int(getattr(castle, "max_peasants", 2) or 2))
        except (TypeError, ValueError):
            return 2

    # ------------------------------------------------------------------
    # Items 2/3 — typed bounty targeting + authoritative placement command
    # ------------------------------------------------------------------
    def _tile_ever_seen(self, world_x: float, world_y: float) -> bool:
        """True when the tile has ever been revealed (SEEN or VISIBLE)."""
        gx, gy = self.world.world_to_grid(world_x, world_y)
        vis = getattr(self.world, "visibility", None)
        if vis is None or gy < 0 or gx < 0 or gy >= len(vis) or gx >= len(vis[gy]):
            return False
        return vis[gy][gx] != Visibility.UNSEEN

    def _tile_currently_visible(self, world_x: float, world_y: float) -> bool:
        gx, gy = self.world.world_to_grid(world_x, world_y)
        vis = getattr(self.world, "visibility", None)
        if vis is None or gy < 0 or gx < 0 or gy >= len(vis) or gx >= len(vis[gy]):
            return False
        return vis[gy][gx] == Visibility.VISIBLE

    def _building_at_world(self, world_x: float, world_y: float):
        for b in self.buildings:
            if getattr(b, "hp", 0) <= 0:
                continue
            rect = b.get_rect() if hasattr(b, "get_rect") else None
            if rect is not None and rect.collidepoint(world_x, world_y):
                return b
        return None

    @staticmethod
    def _is_own_defendable_building(building) -> bool:
        if building is None or getattr(building, "hp", 1) <= 0:
            return False
        if getattr(building, "is_neutral", False) or getattr(building, "is_poi", False):
            return False
        if getattr(building, "is_lair", False) or hasattr(building, "stash_gold"):
            return False
        return True

    def _duplicate_target_bounty(self, bounty_type: str, target) -> bool:
        for b in self.bounty_system.get_unclaimed_bounties():
            if getattr(b, "bounty_type", "") == bounty_type and getattr(b, "target", None) is target:
                return True
        return False

    def attack_lair_bounty_cost(self, lair) -> int:
        """Tier-scaled ATTACK_LAIR cost: base * threat_level (90 / 180 today)."""
        from config import LAIR_BOUNTY_TIER_COST_MULT

        threat_level = max(1, int(getattr(lair, "threat_level", 1) or 1))
        return int(round(float(LAIR_BOUNTY_COST) * threat_level * float(LAIR_BOUNTY_TIER_COST_MULT)))

    def resolve_typed_bounty_target(self, world_x: float, world_y: float) -> dict:
        """AUTHORITATIVE eligibility read for an armed bounty at a world point.

        The UI lane calls this (via the facade) for hover preview and passes
        the resolved kind/target back as the expectation on placement; the
        placement command re-resolves so eligibility can never be decided by
        the UI. Primitives only.
        """
        from game.systems.building_threat import building_threatened

        world_px_w = self.world.width * TILE_SIZE
        world_px_h = self.world.height * TILE_SIZE
        if not (0 <= world_x < world_px_w and 0 <= world_y < world_px_h):
            return {"kind": None, "eligible": False, "reason": "out_of_bounds"}

        building = self._building_at_world(world_x, world_y)
        gold = int(self.economy.player_gold)

        if building is not None and (getattr(building, "is_lair", False) or hasattr(building, "stash_gold")):
            # Lairs are typed targets only once DISCOVERED (tile ever seen).
            if self._tile_ever_seen(float(building.center_x), float(building.center_y)):
                if self._duplicate_target_bounty(BountyType.ATTACK_LAIR.value, building):
                    return {
                        "kind": BountyType.ATTACK_LAIR.value, "eligible": False,
                        "reason": "duplicate_bounty",
                        "target_id": str(getattr(building, "entity_id", "")),
                        "target_type": str(getattr(building, "building_type", "")),
                    }
                cost = self.attack_lair_bounty_cost(building)
                return {
                    "kind": BountyType.ATTACK_LAIR.value, "eligible": True, "reason": None,
                    "cost": int(cost), "affordable": gold >= cost,
                    "target_id": str(getattr(building, "entity_id", "")),
                    "target_type": str(getattr(building, "building_type", "")),
                    "threat_level": int(getattr(building, "threat_level", 1) or 1),
                    "target_x": float(building.center_x), "target_y": float(building.center_y),
                }
            # Undiscovered lair == dark fog to the player: plain explore drop.
            building = None

        if building is not None and self._is_own_defendable_building(building):
            if building_threatened(building, self.enemies, radius_tiles=6):
                if self._duplicate_target_bounty(BountyType.DEFEND_BUILDING.value, building):
                    return {
                        "kind": BountyType.DEFEND_BUILDING.value, "eligible": False,
                        "reason": "duplicate_bounty",
                        "target_id": str(getattr(building, "entity_id", "")),
                        "target_type": str(getattr(building, "building_type", "")),
                    }
                return {
                    "kind": BountyType.DEFEND_BUILDING.value, "eligible": True, "reason": None,
                    "cost": None,  # armed reward tier prices a defend bounty
                    "target_id": str(getattr(building, "entity_id", "")),
                    "target_type": str(getattr(building, "building_type", "")),
                    "target_x": float(building.center_x), "target_y": float(building.center_y),
                }
            # Own-but-safe building: fall through to a plain explore drop.

        visible_now = self._tile_currently_visible(world_x, world_y)
        return {
            "kind": BountyType.EXPLORE.value, "eligible": True, "reason": None,
            "cost": None, "placed_tile_visible": bool(visible_now),
            "pays_full": not visible_now,
        }

    def place_player_bounty(
        self,
        world_x: float,
        world_y: float,
        *,
        reward: int,
        expected_kind: str | None = None,
        expected_target_id: str | None = None,
    ) -> dict:
        """THE authoritative armed-click bounty command (items 2/3).

        Resolves the typed target at the click, validates eligibility +
        affordability, debits the escrow atomically and places the bounty.
        ``expected_kind`` / ``expected_target_id`` (from the UI's last
        ``resolve_typed_bounty_target`` preview) make stale targets an
        explicit no-charge failure instead of a silent explore drop.
        """
        resolved = self.resolve_typed_bounty_target(world_x, world_y)
        state = dict(resolved)
        state.update({"ok": False, "placed": False, "reward": int(reward)})

        if resolved.get("reason") == "out_of_bounds":
            return state
        if expected_kind is not None and str(resolved.get("kind")) != str(expected_kind):
            state["reason"] = "stale_target"
            return state
        if expected_target_id is not None and str(resolved.get("target_id", "")) != str(expected_target_id):
            state["reason"] = "stale_target"
            return state
        if not resolved.get("eligible", False):
            return state

        kind = str(resolved["kind"])
        target = None
        placed_tile_visible = None
        if kind == BountyType.ATTACK_LAIR.value:
            cost = int(resolved["cost"])
            target = self._building_at_world(world_x, world_y)
            if target is None or str(getattr(target, "entity_id", "")) != str(resolved.get("target_id", "")):
                state["reason"] = "stale_target"
                return state
        elif kind == BountyType.DEFEND_BUILDING.value:
            cost = int(reward)
            target = self._building_at_world(world_x, world_y)
            if target is None or str(getattr(target, "entity_id", "")) != str(resolved.get("target_id", "")):
                state["reason"] = "stale_target"
                return state
        else:
            cost = int(reward)
            placed_tile_visible = bool(resolved.get("placed_tile_visible", False))

        if not self.economy.add_bounty(cost):
            state.update({"reason": "insufficient_gold", "cost": int(cost)})
            return state

        bx, by = float(world_x), float(world_y)
        if target is not None:
            bx = float(getattr(target, "center_x", bx))
            by = float(getattr(target, "center_y", by))
        bounty = self.bounty_system.place_bounty(
            bx,
            by,
            cost,
            kind,
            target=target,
            placed_tile_visible=placed_tile_visible,
            escrowed=True,
        )
        self.event_bus.emit({
            "type": GameEventType.BOUNTY_PLACED.value,
            "x": float(bx),
            "y": float(by),
            "bounty_type": kind,
            "reward": int(cost),
            "bounty_id": int(getattr(bounty, "bounty_id", 0) or 0),
            "target_id": str(resolved.get("target_id", "") or ""),
        })
        state.update({
            "ok": True,
            "placed": True,
            "reason": None,
            "kind": kind,
            "cost": int(cost),
            "bounty_id": int(getattr(bounty, "bounty_id", 0) or 0),
            "expires_at_ms": int(getattr(bounty, "expires_at_ms", 0) or 0),
            "x": float(bx),
            "y": float(by),
            "gold_after": int(self.economy.player_gold),
        })
        return state

    def find_hero_by_id(self, hero_id: str):
        """Resolve a live hero by its stable ``hero_id`` (WK67 Move 6).

        The hero-command applier (``game.sim.hero_commands.apply_hero_command``)
        uses this to resolve the proposing hero before mutating it; the AI never
        gets the hero object, only proposes a command carrying the id.
        Returns the hero or ``None`` if no live hero matches.
        """
        if hero_id is None:
            return None
        target = str(hero_id)
        for hero in self.heroes:
            if str(getattr(hero, "hero_id", "")) == target:
                return hero
        return None

    def build_snapshot(
        self,
        *,
        vfx_projectiles: tuple,
    ):
        # WK67 Move 4 / L6: the sim snapshot is SIM TRUTH only Ã¢â‚¬â€ it no longer
        # accepts any presentation kwargs (camera/zoom/screen/paused/running/
        # pause_menu_visible/selected_*/sim_blend_fraction/sim_tick_id). Those are
        # engine-owned presentation state built into PresentationFrameState by
        # GameEngine.build_presentation_frame. ``vfx_projectiles`` stays a passed-in
        # kwarg (sim-effect data the sim doesn't store on itself frame-to-frame).
        from game.sim.snapshot import RenderSnapshot
        from game.sim.render_dto import (
            unit_dto_from,
            building_dto_from,
            bounty_dto_from,
        )

        castle = next((b for b in self.buildings if getattr(b, "building_type", None) == "castle"), None)

        # WK68 R3 (Agent 03): bounty UI metrics are computed HERE, in the
        # render-prep path, immediately before the bounty DTOs are built Ã¢â‚¬â€ so
        # ``bounty_dto_from`` reads freshly-computed ``b.responders`` /
        # ``b.attractiveness_tier``. This call MUST live in build_snapshot (NOT in
        # the core ``SimEngine.update`` tick and NOT in ``build_ai_view``): it
        # mutates the live bounties' responders/attractiveness_tier, which
        # ``game/sim/contracts.py`` feeds into the WK67 AI contract. The WK67
        # AI-decision digest (b73961Ã¢â‚¬Â¦) is computed by a HEADLESS sim that ticks but
        # does NOT build render snapshots, so running this only at render-prep time
        # keeps that digest byte-identical while giving Ursina (the default
        # renderer) correct bounty metrics too. Relocated out of pygame_renderer
        # (the last render-path reader of the live entity tuples) for WK68 R3 / L1.
        if hasattr(self.bounty_system, "update_ui_metrics"):
            try:
                self.bounty_system.update_ui_metrics(
                    self.heroes,
                    self.enemies,
                    self.buildings,
                )
            except Exception:
                pass

        # WK66 Round A-1 (ADDITIVE): build frozen render DTOs alongside the live
        # tuples. tile_visible is computed here from the sim's fog grid so the
        # render boundary does not have to read world.visibility for it.
        _world = self.world
        _world_vis = getattr(_world, "is_tile_visible_at", None)
        _bounties = self.bounty_system.get_unclaimed_bounties()
        _tax = getattr(self, "tax_collector", None)
        _captured_views = self._active_captured_hero_views()
        _rescue_views = self._active_rescue_opportunity_views()
        _boss_kill_memory_views = self._active_boss_kill_memory_views()
        _revenge_views = self._active_revenge_opportunity_views()
        _boss_views = self._active_boss_encounter_views()
        _elite_views = self._active_elite_views()
        def project_unit(entity, kind):
            return unit_dto_from(entity, kind, motion=self._motion_presentation.project(
                entity, kind, self._sim_now_ms, world=self.world))
        return RenderSnapshot(
            world=self.world,
            pois=tuple(getattr(self, 'pois', ())),
            trees=tuple(self.trees),
            log_stacks=tuple(self.log_stacks),
            fog_revision=int(getattr(self, "_fog_revision", 0)),
            sim_time_ms=int(self._sim_now_ms),
            gold=int(getattr(self.economy, "player_gold", 0)),
            wave=int(getattr(self.spawner, "wave_number", 0)),
            buildings_construction_progress=tuple(
                float(getattr(b, "construction_progress", 1.0)) for b in self.buildings
            ),
            castle=castle,
            vfx_projectiles=tuple(vfx_projectiles or ()),
            underground_areas=getattr(self, 'underground_areas', None),
            rubble_records=tuple(getattr(self, 'rubble_records', ())),
            # WK66 Round A-1: frozen render DTOs (additive; consumers flip in W2).
            # WK123 C2: skip dead heroes/peasants/guards at build time. Every render
            # consumer of these DTO tuples already early-outs on ``not is_alive``
            # (ursina_unit_sync :117/:289/:350, instanced_unit_renderer :466/:517/:537/:580,
            # and the pygame registry render_hero/peasant/guard via hero_renderer:130 /
            # worker_renderer:148,234 / registry:100) Ã¢â‚¬â€ so a dead unit's DTO is built every
            # frame only to be discarded. Skipping it removes the all-time accumulation that
            # made per-frame DTO cost scale with total hires instead of with the living set.
            # Enemies/guards are already culled when dead (cleanup block below), but the
            # guard filter is a cheap belt-and-suspenders guard against a mid-tick death.
            hero_dtos=tuple(project_unit(h, "hero") for h in self.heroes if getattr(h, "is_alive", True)),
            enemy_dtos=tuple(project_unit(e, "enemy") for e in self.enemies),
            peasant_dtos=tuple(project_unit(p, "peasant") for p in self.peasants if getattr(p, "is_alive", True)),
            guard_dtos=tuple(project_unit(g, "guard") for g in self.guards if getattr(g, "is_alive", True)),
            tax_collector_dto=(
                project_unit(_tax, "tax_collector") if _tax is not None else None
            ),
            building_dtos=tuple(
                building_dto_from(
                    b,
                    tile_visible=bool(
                        _world_vis(float(getattr(b, "x", 0.0)), float(getattr(b, "y", 0.0)))
                    ) if _world_vis is not None else True,
                )
                for b in self.buildings
            ),
            bounty_dtos=tuple(bounty_dto_from(b) for b in _bounties),
            quest_chains=self._active_quest_chain_views(),
            captured_heroes=_captured_views,
            rescue_opportunities=_rescue_views,
            boss_kill_memories=_boss_kill_memory_views,
            revenge_opportunities=_revenge_views,
            boss_encounters=_boss_views,
            elite_enemies=_elite_views,
            elite_encounters=_elite_views,
        )

    # ---------------------------------------------------------------------
    # WK46 Stage 3: Lumberjack builder helpers (deterministic + fog-respecting)
    # ---------------------------------------------------------------------
    @staticmethod
    def _wood_yield_for_growth(growth: float) -> int:
        from game.sim import lumber
        return lumber.wood_yield_for_growth(growth)

    def find_nearest_choppable_tree_for_builder(self, from_tx: int, from_ty: int) -> tuple[int, int, float] | None:
        from game.sim import lumber
        return lumber.find_nearest_choppable_tree_for_builder(self, from_tx, from_ty)

    def chop_tree_at(self, tx: int, ty: int) -> float | None:
        from game.sim import lumber
        return lumber.chop_tree_at(self, tx, ty)

    def harvest_log_at(self, tx: int, ty: int) -> int:
        from game.sim import lumber
        return lumber.harvest_log_at(self, tx, ty)

    def _update_enemy_commander(self, ctx):
        brain = getattr(self.ai_controller, "llm_brain", None)
        commander = getattr(self.lair_system, "commander", None)
        if getattr(brain, "enemy_commander_enabled", False) and brain.running:
            if commander is None:
                from game.systems.enemy_commander import EnemyCommander
                commander = EnemyCommander()
                self.lair_system.commander = self.wave_event_system.commander = commander
            commander.update(brain, self.lair_system, ctx)
            return commander
        if commander is not None:
            if commander.pending is not None:
                commander.pending.cancel()
            for enemy in self.enemies:
                if getattr(enemy, "_rally", None) is not None:
                    commander.release(enemy)
            self.lair_system.commander = self.wave_event_system.commander = None
        return None

    def update(self, dt: float, game_state: dict) -> None:
        """Core sim update loop (no UI/render/vfx)."""
        self._motion_presentation.begin(self)
        # Reset per-frame pathfinding budget before any entity updates.
        from game.systems.navigation import get_pathfinding_budget
        get_pathfinding_budget().begin_frame()

        # Sim-time accounting: ALWAYS drive a monotonic, pause-frozen sim clock so
        # now_ms() never falls back to the real wall clock (pygame.time.get_ticks()).
        # update() is the ONLY set_sim_now_ms caller and is skipped while paused
        # (lifecycle._prepare_sim_and_camera returns False), so this clock freezes on
        # pause and never jumps on resume / with app uptime. DETERMINISTIC_SIM now
        # governs ONLY RNG/order determinism, not the clock Ã¢â‚¬â€ DET=1 already used this
        # exact accumulator, so the WK67 digest stays byte-identical.
        self._sim_now_ms += int(round(float(dt) * 1000.0))
        set_sim_now_ms(self._sim_now_ms)
        self._retry_poi_combat_spawns(dt)

        # Ensure all buildings have event bus for interior enter/exit events.
        for building in self.buildings:
            if getattr(building, "_event_bus", None) is None and hasattr(building, "set_event_bus"):
                building.set_event_bus(self.event_bus)

        system_ctx = self._build_system_context()

        # WK44 Stage 2: tree growth (affects world blocking + renderer scale).
        # Mythos S5 (tree-growth-incremental): NatureSystem.tick now reports the
        # trees whose growth actually changed (growth is discrete Ã¢â‚¬â€ 2-minute stage
        # boundaries Ã¢â‚¬â€ so most ticks change nothing). We update only those keys
        # instead of rebuilding the whole ~2k-entry dict + key-tuple churn every
        # tick. Removal paths (chop / building footprint) already pop their keys
        # in game/sim/lumber.py, so the incremental mapping is value-identical to
        # the old full rebuild (pinned by tests/test_mythos_sim_tick.py parity).
        # KINGDOM_TREE_DICT_FULL_REBUILD=1 restores the pre-change rebuild (A/B hatch).
        pre_keys = set(self._tree_growth_by_tile.keys()) if _TREE_DICT_FULL_REBUILD else ()
        try:
            # WK45: NatureSystem may spawn new saplings and may need world context.
            changed_trees = self.nature_system.tick(dt, self.trees, world=self.world, buildings=self.buildings)  # type: ignore[call-arg]
        except TypeError:
            changed_trees = self.nature_system.tick(dt, self.trees)

        # Ensure world tiles reflect newly spawned saplings (TileType.TREE immediately),
        # and keep growth lookup consistent for buildability/blocking rules.
        if _TREE_DICT_FULL_REBUILD or changed_trees is None:
            # Pre-change path (env hatch, or a legacy/stubbed NatureSystem.tick that
            # returns None Ã¢â‚¬â€ fall back to the full rebuild so the dict can't go stale).
            if self.trees:
                # First refresh growth lookup so newly spawned saplings don't default to 1.0.
                self._tree_growth_by_tile = {
                    t.key: float(getattr(t, "growth_percentage", 0.25)) for t in self.trees
                }
                self._rebuild_tree_blocking_set()
                new_keys = set(self._tree_growth_by_tile.keys()) - set(pre_keys)
                if new_keys:
                    try:
                        from game.world import TileType

                        for tx, ty in sorted(new_keys):
                            if int(self.world.get_tile(int(tx), int(ty))) != int(TileType.TREE):
                                self.world.set_tile(int(tx), int(ty), int(TileType.TREE))
                    except Exception:
                        pass
        elif changed_trees:
            growth_map = self._tree_growth_by_tile
            new_keys: list[tuple[int, int]] = []
            for t in changed_trees:
                k = t.key
                if k not in growth_map:
                    new_keys.append(k)
                self._set_tree_growth(k, float(getattr(t, "growth_percentage", 0.25)))
            if new_keys:
                try:
                    from game.world import TileType

                    for tx, ty in sorted(new_keys):
                        if int(self.world.get_tile(int(tx), int(ty))) != int(TileType.TREE):
                            self.world.set_tile(int(tx), int(ty), int(TileType.TREE))
                except Exception:
                    pass

        walls = getattr(self.world, "fortifications", None)
        if walls and walls.rings:
            walls.begin_tick(dt)

        # AI + hero updates
        # WK67 Move 5 (L3): the AI consumes a read-only AiGameView built from sim
        # state Ã¢â‚¬â€ NOT the live UI dict (which still carries world/economy/sim/engine
        # for the UI/HUD/hero paths). Agent 06 migrates BasicAI.update + behaviors to
        # read the view in the immediately-following task; until then the AI path is
        # transitionally broken (BasicAI still expects the dict). The full-suite + AI
        # digest gate is AFTER Agent 06.
        for hero in self.heroes:
            bind = getattr(hero, "bind_navigation_context", None)
            if callable(bind):
                bind(self.world, self.buildings)
        if self.ai_controller:
            if self.stories is not None:
                self.stories.update(self._sim_now_ms)
            self.ai_controller.update(dt, self.heroes, self.build_ai_view())

        from game.entities.hero import HeroState
        for hero in self.heroes:
            if getattr(hero, "llm_move_request", None) is not None:
                wx, wy = hero.llm_move_request
                hero.set_target_position(wx, wy)
                hero.llm_move_request = None
        for hero in self.heroes:
            hero.update(dt, game_state)

        # WK57 Wave 5E: Check if underground heroes should retreat
        if self.underground_areas:
            from game.underground import check_underground_hero_retreat
            for hero in self.heroes:
                if getattr(hero, "is_alive", False) and getattr(hero, "layer", 0) == -1:
                    check_underground_hero_retreat(hero, self.underground_areas)

        # Fog + buffs + early pacing (castle from game_state)
        self._update_fog_of_war()
        self.buff_system.update(system_ctx, dt)
        # WK124-T4a: cleric heals (mirrors the buff_system tick; no-op when no
        # ally is wounded, so the WK67 digest scenario stays byte-identical).
        self.cleric_heal_system.update(system_ctx, dt)
        castle = game_state.get("castle")
        self._maybe_apply_early_pacing_nudge(dt, castle)

        # Peasants
        self.peasant_spawn_timer += dt
        # Keep the baseline "regular" peasant workforce alive. BuilderPeasants are
        # task-specific and should not suppress the baseline workforce for
        # player-placed buildings. WK159 item 5: the baseline cap is the castle
        # tier contract (``castle.max_peasants``, default 2 == the pre-WK159
        # hard-coded value; Upgrade Castle raises it — NEW spawns only).
        alive_regular_peasants = [
            p
            for p in self.peasants
            if getattr(p, "is_alive", False) and not isinstance(p, BuilderPeasant)
            and not getattr(p, 'is_wall_builder', False)
        ]
        if (
            not getattr(self, "_worker_scale_shot_hold", False)
            and castle
            and len(alive_regular_peasants) < self._castle_peasant_cap(castle)
            and self.peasant_spawn_timer >= 5.0
        ):
            self.peasant_spawn_timer = 0.0
            from game.systems.navigation import repair_spawn_position
            peasant = Peasant(castle.center_x, castle.center_y)
            if repair_spawn_position(peasant, self.world, self.buildings, castle):
                self.peasants.append(peasant)
        # WK67 Move 6 (L3b): build the sim-internal peasant update context. It
        # carries the typed lumber accessor (``lumber_ops``) so BuilderPeasant no
        # longer fishes the live ``sim`` out of the UI ``game_state`` dict. We
        # extend the existing dict rather than the UI dict in place so the UI
        # contract is untouched and the typed accessor is sim-owned.
        peasant_ctx = dict(game_state)
        peasant_ctx["lumber_ops"] = self.lumber_ops
        for peasant in self.peasants:
            peasant.update(dt, peasant_ctx)

        # Enemies + ranged events
        commander = self._update_enemy_commander(system_ctx)
        enemy_ranged_events: list[dict] = []
        for enemy in self.enemies:
            if commander and commander.march(enemy, self.lair_system, self.buildings, dt, self._sim_now_ms):
                continue
            enemy.update(dt, self.heroes, self.peasants, self.buildings, guards=self.guards, world=self.world)
            drain_combat_events = getattr(enemy, "drain_combat_events", None)
            if callable(drain_combat_events):
                self.event_bus.emit_batch(drain_combat_events())
        for enemy in self.enemies:
            if hasattr(enemy, "_last_ranged_event") and enemy._last_ranged_event is not None:
                enemy_ranged_events.append(enemy._last_ranged_event)
                enemy._last_ranged_event = None

        # Guards
        for guard in self.guards:
            guard.update(dt, self.enemies, world=self.world, buildings=self.buildings)

        # Spawning (cap). wk175: the raid-intensity dial lifts the ceiling by
        # its extra raider budget (exactly MAX_ALIVE_ENEMIES at dial <= 1.0).
        _max_alive_fn = getattr(self.lair_system, "max_alive_enemies", None)
        max_alive = int(_max_alive_fn()) if callable(_max_alive_fn) else int(MAX_ALIVE_ENEMIES)
        alive_enemy_count = len([e for e in self.enemies if getattr(e, "is_alive", False)])
        remaining_slots = max(0, max_alive - alive_enemy_count)
        if remaining_slots > 0:
            # WK160 item 2 seam (Agent 05, flagged for Agent 03 review): the
            # trickle spawner reads the live alive count for the soft cap
            # (0.5x timers at 60 alive -> 0x at 80; see spawner.py).
            new_enemies = self.spawner.spawn(dt, buildings=self.buildings, alive_enemies=alive_enemy_count)
            if new_enemies:
                if commander:
                    for enemy in new_enemies[:remaining_slots]:
                        commander.dispatch(enemy, "wild")
                self.enemies.extend(new_enemies[:remaining_slots])
            alive_enemy_count = len([e for e in self.enemies if getattr(e, "is_alive", False)])
            remaining_slots = max(0, max_alive - alive_enemy_count)
            if remaining_slots > 0:
                lair_enemies = self.lair_system.spawn_enemies(dt, self.buildings)
                if lair_enemies:
                    self.enemies.extend(lair_enemies[:remaining_slots])

        # WK60 Feature 1: Wave events (fires on timer, independent from trickle/lair spawns)
        self.wave_event_system.update(system_ctx, dt)

        # Separation (copied from engine; sim-owned)
        self._apply_entity_separation(dt)

        if walls and walls.rings:
            walls.check_crossings()
        # Combat
        self.combat_system.update(system_ctx, dt)
        if enemy_ranged_events:
            self.event_bus.emit_batch(enemy_ranged_events)
        events = self.combat_system.get_emitted_events()
        self._route_combat_events(events)
        # WK139: post-combat boss lane hook. When Agent 05 lands the real system
        # it can react to the freshly routed combat state; the None default keeps
        # the no-boss path inert.
        boss_encounter_system = getattr(self, "boss_encounter_system", None)
        if boss_encounter_system is not None:
            boss_encounter_system.update(system_ctx, dt)


        # W1: capture actual death before removal, independent of gold credit.
        #
        # WK165 defeat-fact ordering contract (audit P0-1/P0-3 — pinned by
        # tests/test_wk165_defeat_facts_plumbing.py). Within one tick:
        #   1. combat_system.update queued ENEMY_KILLED on the bus (hero kills
        #      only, with killer hero/hero_id);
        #   2. emit_new_deaths (here) queues exactly one ENEMY_DIED per enemy
        #      death — ANY killer (hero/guard/other) — while the corpse is
        #      still in self.enemies;
        #   3. the cull below REBINDS self.enemies: a ctx built before it
        #      (line ~1276) keeps aliasing the stale pre-cull list, a ctx built
        #      after it has no corpse. Subscribers must not rely on either —
        #      the event payloads are self-contained (enemy_id/enemy_type/
        #      name/x/y [+ killer fields]) and are the ONLY supported way to
        #      detect chain-relevant deaths;
        #   4. quest/chain systems update with the tick ctx;
        #   5. guardhouse-arrow (tower) kills land later in _update_buildings —
        #      the second emit_new_deaths call there catches them the same
        #      tick, and the next tick's cull (always after that tick's
        #      emit_new_deaths) can never outrun the one-shot emission;
        #   6. the engine flushes the bus once per frame AFTER update()
        #      returns, so subscribers always receive death events post-cull,
        #      in emission order.
        from game.sim.combat_feedback import emit_new_deaths
        emit_new_deaths(self)
        # wk178: hero deaths counted above may raise a graveyard (inert until
        # the 20th death, so never inside the WK67 digest window).
        self.graveyard_system.update(self)

        # R2-F: Dead-entity cleanup Ã¢â‚¬â€ only rebuild lists when something died
        # or every 60 ticks as a fallback safety net.
        if len(events) > 0:
            self._dead_entity_dirty = True
        cleanup_tick = getattr(self, '_cleanup_tick', 0)
        self._cleanup_tick = cleanup_tick + 1
        if getattr(self, '_dead_entity_dirty', False) or cleanup_tick % 60 == 0:
            # WK125-T1: read death time through timebase.now_ms() Ã¢â‚¬â€ the SAME single
            # clock the get_game_state profile-build retention window reads (hero_profile.py).
            # update() now ALWAYS publishes self._sim_now_ms via set_sim_now_ms in BOTH
            # modes, so now_ms() == self._sim_now_ms here in real play; the pre-WK125
            # wall-clock divergence (now_ms() on pygame ticks while self._sim_now_ms
            # stayed 0 in the non-deterministic path) is gone. We deliberately keep the
            # timebase read (not self._sim_now_ms) so the death-stamp and the profile
            # build remain a SINGLE clock even if a caller drives time via timebase
            # directly Ã¢â‚¬â€ the WK123-C2 contract the dead-hero TTL test pins.
            from game.sim.timebase import now_ms as _sim_now_ms
            _now_ms = int(_sim_now_ms())
            # WK60 Feature 3: decrement guild hero count for newly dead heroes
            for hero in self.heroes:
                if not getattr(hero, "is_alive", True) and not getattr(hero, "_guild_death_processed", False):
                    hero._guild_death_processed = True
                    # WK123 C2: stamp the moment of death (sim-ms) so the profile-build
                    # retention window in get_game_state and the hero cull below share a
                    # single death time. Stamped exactly once, alongside the existing
                    # one-shot guild-death bookkeeping.
                    hero._dead_since_ms = _now_ms
                    home = getattr(hero, "home_building", None)
                    if home is not None and hasattr(home, "on_hero_death"):
                        home.on_hero_death()
                    # Actual death event was emitted above; guild/retention timing is unchanged.
            self.enemies = [e for e in self.enemies if getattr(e, "is_alive", False)]
            self.guards = [g for g in self.guards if getattr(g, "is_alive", False)]
            # WK123 C2: cull dead PEASANTS immediately (they have no memorial / pin /
            # profile UX Ã¢â‚¬â€ nothing reads a dead peasant Ã¢â‚¬â€ so this mirrors the
            # enemy/guard cull and bounds self.peasants by the living set).
            self.peasants = [p for p in self.peasants if getattr(p, "is_alive", False)]
            # WK123 C2: TTL-cull dead HEROES. A dead hero is kept (and keeps building a
            # profile) until DEAD_HERO_RETENTION_MS after death, preserving the memorial /
            # pin-liveness / watch-card reads for a freshly-dead pinned hero; past the
            # window it is removed so per-frame hero work is bounded by O(alive +
            # recently-dead) instead of O(all-time hires). A hero that died this tick may
            # not yet carry a stamp (defensive ``is None`` keeps it until next pass).
            self.heroes = [
                h
                for h in self.heroes
                if getattr(h, "is_alive", True)
                or (
                    getattr(h, "_dead_since_ms", None) is None
                    or (_now_ms - int(getattr(h, "_dead_since_ms"))) <= DEAD_HERO_RETENTION_MS
                )
            ]
            self._dead_entity_dirty = False

        # WK61-FIX: Destroyed-building cleanup (was missing from SimEngine Ã¢â‚¬â€ only ran
        # in the old presentation-layer path via CleanupManager).
        self._cleanup_destroyed_buildings()

        # WK159 item 4: decree expiry advances ONLY here (never during reads).
        if self._active_decree is not None and self._sim_now_ms >= int(self._active_decree.active_until_ms):
            _expired_decree = self._active_decree
            self._active_decree = None
            self.event_bus.emit({
                "type": "royal_decree_expired",
                "decree_id": str(_expired_decree.decree_id),
                "cooldown_until_ms": int(_expired_decree.cooldown_until_ms),
            })
            self._emit_hud_message(f"Decree ended: {_expired_decree.name}.", (220, 220, 255))

        # Bounties
        claimed = self.bounty_system.check_claims(self.heroes)
        bounty_claimed_events = []
        for bounty, hero in claimed:
            # WK159 item 6: toast the ACTUAL payout (visible-tile explore pays
            # a fraction); the event keeps the face-value reward and adds the
            # paid amount so UI/telemetry can show both.
            _paid = int(getattr(bounty, "paid_out", bounty.reward) or bounty.reward)
            self._emit_hud_message(f"{hero.name} claimed bounty: +${_paid}!", (255, 215, 0))
            bounty_claimed_events.append(
                {
                    "type": GameEventType.BOUNTY_CLAIMED.value,
                    "x": float(bounty.x),
                    "y": float(bounty.y),
                    "reward": bounty.reward,
                    "paid": _paid,
                    "hero": hero.name,
                    "hero_id": str(getattr(hero, "hero_id", "") or ""),
                }
            )
            # WK159: explore placed on already-visible ground pays the hero a
            # fraction; the remainder returns to the treasury exactly once.
            _refund_due = int(getattr(bounty, "refund_due", 0) or 0)
            if _refund_due > 0:
                bounty.refund_due = 0
                self.economy.refund_bounty_escrow(
                    _refund_due,
                    kind="bounty_visible_tile",
                    reference=str(getattr(bounty, "bounty_id", "") or ""),
                )
                self.economy.note_income(self._sim_now_ms, "bounty_refund", _refund_due)
        if bounty_claimed_events:
            self.event_bus.emit_batch(bounty_claimed_events)

        # WK159 items 2/3: lifecycle settlement (expiry with 50% no-fault
        # refund + defend_building success/forfeit). Exactly-once: the system
        # latches ``settled`` per bounty; the engine applies treasury refunds
        # and emits one event per outcome. No RNG; inert while no bounty
        # crosses a settlement condition (digest window never does).
        _lifecycle_events = []
        for outcome in self.bounty_system.update_lifecycle(
            self._sim_now_ms, self.heroes, self.buildings, self.enemies
        ):
            _b = outcome["bounty"]
            _kind = str(outcome["kind"])
            if _kind == "claimed":
                _hero = outcome["hero"]
                kind = getattr(_b.target, "building_type", "the building")
                building_name = str(getattr(kind, "value", kind)).replace("_", " ").title()
                self._emit_hud_message(
                    f"{_hero.name} defended {building_name}: +${_b.reward}!",
                    (255, 215, 0),
                )
                _lifecycle_events.append({
                    "type": GameEventType.BOUNTY_CLAIMED.value,
                    "x": float(_b.x),
                    "y": float(_b.y),
                    "reward": int(_b.reward),
                    "hero": str(_hero.name),
                    "hero_id": str(getattr(_hero, "hero_id", "") or ""),
                    "bounty_type": str(getattr(_b, "bounty_type", "") or ""),
                })
                continue
            _refund = int(outcome.get("refund", 0) or 0)
            if _refund > 0:
                self.economy.refund_bounty_escrow(
                    _refund,
                    kind=f"bounty_{_kind}",
                    reference=str(getattr(_b, "bounty_id", "") or ""),
                )
                self.economy.note_income(self._sim_now_ms, "bounty_refund", _refund)
            _lifecycle_events.append({
                "type": "bounty_expired" if _kind == "expired" else f"bounty_{_kind}",
                "x": float(_b.x),
                "y": float(_b.y),
                "reward": int(_b.reward),
                "refund": _refund,
                "reason": str(outcome.get("reason", "") or ""),
                "bounty_id": int(getattr(_b, "bounty_id", 0) or 0),
                "bounty_type": str(getattr(_b, "bounty_type", "") or ""),
            })
            if _kind == "expired":
                self._emit_hud_message(
                    f"Bounty expired (${_b.reward}) — ${_refund} returned to the treasury.",
                    (220, 220, 255),
                )
            elif _kind == "refunded":
                self._emit_hud_message(
                    f"Threat passed — bounty stood down (${_refund} returned).",
                    (220, 220, 255),
                )
        if _lifecycle_events:
            self.event_bus.emit_batch(_lifecycle_events)
        self.bounty_system.cleanup()

        # WK126: quests. QuestSystem.update EARLY-RETURNS (no events, no RNG, no
        # mutation) when there are no quests Ã¢â‚¬â€ digest guard #2. The giver-lifecycle
        # block below is gated on quest_givers existing at all; the WK67 digest
        # scenario has no Herald's Post, so neither branch ever runs there.
        self.quest_system.update(system_ctx, dt)
        # WK138: quest-chain cadence hook. Empty-update is a no-op when no
        # chains are live, so this stays digest-stable in the WK67 scenario.
        self.quest_chain_system.update(system_ctx, dt)
        if self.quest_givers:
            # Cull NPCs whose post was destroyed (mirrors guard cleanup Ã¢â‚¬â€ the
            # destroyed post has already been removed from self.buildings).
            # WK133 QA fix: a destroyed post also FAILS its OPEN (unaccepted)
            # offer Ã¢â‚¬â€ the NPC is gone, so the offer is unreachable and would
            # otherwise leak as a zombie open quest in view.quests. Accepted
            # quests survive (the hook skips them; it also early-returns when
            # there are no quests, preserving digest guard #2).
            dead_givers = [g for g in self.quest_givers if g.post not in self.buildings]
            if dead_givers:
                self.quest_givers = [g for g in self.quest_givers if g.post in self.buildings]
                for dead_giver in dead_givers:
                    self.quest_system.on_giver_destroyed(dead_giver.giver_id, self.event_bus)
            # Mirror the open-offer state onto each NPC (drives the "!" marker
            # and the AI candidate list).
            for giver in self.quest_givers:
                giver.is_open = (
                    self.quest_system.has_open_quest_for(giver.giver_id)
                    or self._has_open_quest_chain_for_giver(giver.giver_id)
                )

        # Neutral systems
        self.neutral_building_system.tick(
            dt, self.buildings, self.heroes, self.peasants, castle,
            placement_context=self,
        )
        if self.tax_collector:
            # WK159 item 6: tax-delivery legibility. The collector deposits
            # directly into economy.player_gold/total_tax_collected inside its
            # update (tax_collector.py:~243); there was NO per-delivery event.
            # Detect the deposit by total_tax_collected delta (that counter is
            # ONLY incremented at the deposit site) and emit one event per
            # delivery with the amount + the collector's position for the
            # castle "+N" toast. Read-only instrumentation: no tx-log append
            # (the WK67 digest hashes the log LENGTH), no RNG, no state writes
            # beyond the UI-only income ledger.
            _tax_before = int(getattr(self.economy, "total_tax_collected", 0) or 0)
            self.tax_collector.update(dt, self.buildings, self.economy, world=self.world)
            if walls and walls.rings:
                walls.check_collector()
            _tax_delta = int(getattr(self.economy, "total_tax_collected", 0) or 0) - _tax_before
            if _tax_delta > 0:
                self.economy.note_income(self._sim_now_ms, "tax", _tax_delta)
                self.event_bus.emit({
                    "type": "tax_delivered",
                    "amount": int(_tax_delta),
                    "x": float(getattr(self.tax_collector, "x", 0.0)),
                    "y": float(getattr(self.tax_collector, "y", 0.0)),
                })

        # Buildings
        self._update_buildings(dt)
        emit_new_deaths(self)  # Guardhouse arrows are a late damage source.

        # WK61-FEAT-004: Expire old rubble records (2-minute lifetime).
        if self.rubble_records:
            from game.sim.timebase import now_ms as _rubble_now_ms
            _rub_now = int(_rubble_now_ms())
            self.rubble_records = [
                r for r in self.rubble_records
                if _rub_now - r.created_ms < r.duration_ms
            ]

        # WK55: POI discovery Ã¢â‚¬â€ check if any hero is within discovery range of undiscovered POIs
        self._check_poi_discovery()

        # WK56: POI interactions Ã¢â‚¬â€ tick cooldowns and resolve proximity interactions
        self.poi_interaction_system.tick_cooldowns(getattr(self, 'pois', []), dt)
        self.poi_interaction_system.check_interactions(
            self.heroes, getattr(self, 'pois', []), self.world,
            self.economy, self.event_bus, dt)
        self._motion_presentation.finish(self)

    # --- Below are sim helpers copied/adapted from engine.py ---
    def _check_poi_discovery(self):
        from game.sim import poi_discovery
        poi_discovery.check_poi_discovery(self)

    def _cleanup_destroyed_buildings(self) -> None:
        from game.sim import building_lifecycle
        building_lifecycle.cleanup_destroyed_buildings(self)

    def _update_buildings(self, dt: float) -> None:
        from game.sim.timebase import now_ms as sim_now_ms

        from game.systems.navigation import repair_spawn_position
        now_ms = int(sim_now_ms())
        for building in self.buildings:
            if getattr(building, "research_in_progress", None):
                advance = getattr(building, "advance_research", None)
                if callable(advance):
                    advance(now_ms)

        # WK159 item 1 — probe-informed diminishing returns on passive-income
        # spam (rule of record in config.PASSIVE_INCOME_DIMINISHING_LADDER:
        # 1.0/0.75/0.5/0.25 by CONSTRUCTION ORDER per type; the first instance
        # is exactly unchanged). entity_id is zero-padded monotonic, so string
        # sort == construction order (deterministic, no RNG). The digest
        # scenario has one marketplace and zero trading posts -> index 0 ->
        # multiplier 1.0 -> byte-identical.
        from config import PASSIVE_INCOME_DIMINISHING_LADDER as _LADDER

        def _ladder_mult(index: int) -> float:
            if index < 0:
                return 1.0
            if index >= len(_LADDER):
                return float(_LADDER[-1])
            return float(_LADDER[index])

        _tp_order = {}
        _mp_order = {}
        for _b in sorted(
            (b for b in self.buildings
             if getattr(b, "hp", 0) > 0 and getattr(b, "is_constructed", True)),
            key=lambda b: str(getattr(b, "entity_id", "")),
        ):
            if _b.building_type == "trading_post":
                _tp_order[id(_b)] = len(_tp_order)
            elif _b.building_type == "marketplace":
                _mp_order[id(_b)] = len(_mp_order)

        building_ranged_events = []
        for building in self.buildings:
            if building.building_type == "trading_post" and hasattr(building, "update"):
                # WK159 item 1: the N-th post earns the diminished per-interval
                # income (10/8/5/2 g per interval). income_amount is the plain
                # attribute TradingPost.update credits each interval, so the
                # assignment IS the cap — economic.py stays untouched.
                if hasattr(building, "income_amount"):
                    building.income_amount = max(
                        1, int(round(10 * _ladder_mult(_tp_order.get(id(building), 0))))
                    )
                # WK159 item 6/probe: attribute direct treasury credits from
                # passive buildings (TradingPost.update does
                # ``economy.player_gold += income`` with no event/tx). Delta
                # detection keeps economic.py untouched and appends NOTHING to
                # the transaction log (digest hashes its length) — the Playtest
                # Lab taps every bus event, so the probe can decompose the
                # residual faucet into tax vs trading-post income.
                _gold_before = int(self.economy.player_gold)
                building.update(dt, self.economy)
                _gold_delta = int(self.economy.player_gold) - _gold_before
                if _gold_delta > 0:
                    self.economy.note_income(self._sim_now_ms, "trading_post", _gold_delta)
                    self.event_bus.emit({
                        "type": "trading_post_income",
                        "amount": int(_gold_delta),
                        "building_id": str(getattr(building, "entity_id", "") or ""),
                        "x": float(getattr(building, "center_x", 0.0)),
                        "y": float(getattr(building, "center_y", 0.0)),
                    })
            elif building.building_type == "marketplace" and hasattr(building, "update"):
                # WK159 item 1: diminishing passive stash accrual for the N-th
                # marketplace (floor of accrual * multiplier; first unchanged).
                # Applied as a post-accrual adjustment at the call site so the
                # rng draw count/order inside Marketplace.update is identical.
                _stash_before = int(getattr(building, "stored_tax_gold", 0) or 0)
                building.update(dt, self.economy)
                _accrued = int(getattr(building, "stored_tax_gold", 0) or 0) - _stash_before
                if _accrued > 0:
                    _mult = _ladder_mult(_mp_order.get(id(building), 0))
                    _allowed = int(_accrued * _mult)
                    if _allowed < _accrued:
                        building.stored_tax_gold = _stash_before + _allowed
            elif building.building_type == "guardhouse" and hasattr(building, "update"):
                # WK60: pass enemies list for arrow attacks (Feature 5)
                should_spawn = building.update(dt, [g for g in self.guards if g.home_building == building], enemies=self.enemies)
                if should_spawn:
                    g = Guard(building.center_x + TILE_SIZE, building.center_y, home_building=building)
                    if repair_spawn_position(g, self.world, self.buildings, building):
                        self.guards.append(g)
                        if hasattr(building, "guards_spawned"):
                            building.guards_spawned += 1
            elif building.building_type == "herald_post":
                # WK126: spawn exactly ONE Quest-Giver NPC beside a CONSTRUCTED
                # Herald's Post (guardhouseÃ¢â€ â€™guard pattern). Cap 1 per post; the
                # NPC is culled in the quest block of update() when the post is
                # destroyed. The WK67 digest scenario has no herald_post, so this
                # branch is structurally unreachable there.
                if getattr(building, "is_constructed", False) and not any(
                    g.post is building for g in self.quest_givers
                ):
                    if now_ms >= int(getattr(building, "_next_giver_spawn_attempt_ms", 0)):
                        giver = QuestGiver(building)
                        if repair_spawn_position(giver, self.world, self.buildings, building):
                            self.quest_givers.append(giver)
                        else:
                            building._next_giver_spawn_attempt_ms = now_ms + 500
            elif building.building_type == "palace":
                max_guards = getattr(building, "max_palace_guards", 0)
                if max_guards > 0 and getattr(building, "is_constructed", True):
                    current = len([g for g in self.guards if g.home_building == building])
                    if current < max_guards and now_ms >= int(getattr(building, "_next_palace_spawn_attempt_ms", 0)):
                        g = Guard(building.center_x + TILE_SIZE, building.center_y, home_building=building)
                        if repair_spawn_position(g, self.world, self.buildings, building):
                            self.guards.append(g)
                        else:
                            building._next_palace_spawn_attempt_ms = now_ms + 500
            elif building.building_type == "castle":
                # WK159 item 5: castle-tier honor guards (Palace contract revived
                # onto the Castle). ``max_castle_guards`` is set ONLY by the
                # Upgrade Castle command (tier 2 -> 1, tier 3 -> 2); the default
                # 0 keeps an un-upgraded castle byte-identical to pre-WK159.
                max_guards = int(getattr(building, "max_castle_guards", 0) or 0)
                if max_guards > 0 and getattr(building, "is_constructed", True):
                    current = len([g for g in self.guards if g.home_building == building])
                    if current < max_guards and now_ms >= int(getattr(building, "_next_castle_spawn_attempt_ms", 0)):
                        g = Guard(building.center_x + TILE_SIZE, building.center_y, home_building=building)
                        if repair_spawn_position(g, self.world, self.buildings, building):
                            self.guards.append(g)
                        else:
                            building._next_castle_spawn_attempt_ms = now_ms + 500

        for building in self.buildings:
            # WK122-BUG-B1: collect ALL ranged events. Buildings that fire a
            # multi-arrow volley (e.g. Guardhouse) expose a non-empty
            # ``_last_ranged_events`` LIST with one event per arrow (distinct
            # origins). Previously only the singular ``_last_ranged_event`` (the
            # first arrow) was collected, so arrow #2 was silently dropped and a
            # single ProjectileVFX spawned. Prefer the plural list when present;
            # otherwise fall back to the singular field (buildings that only set
            # the singular). Clear both so events fire exactly once.
            events_list = getattr(building, "_last_ranged_events", None)
            if events_list:
                building_ranged_events.extend(events_list)
                building._last_ranged_events = []
                building._last_ranged_event = None
            elif getattr(building, "_last_ranged_event", None) is not None:
                building_ranged_events.append(building._last_ranged_event)
                building._last_ranged_event = None
        if building_ranged_events:
            self.event_bus.emit_batch(building_ranged_events)

    def _apply_entity_separation(self, dt: float) -> None:
        from game.sim import separation
        motion = getattr(self, "_motion_presentation", None)
        before = motion.separation_start(self) if motion is not None else ()
        separation.apply_entity_separation(self, dt)
        if motion is not None:
            motion.separation_finish(before)

    def _route_combat_events(self, events: list) -> None:
        for event in events:
            if event.get("type") == GameEventType.ENEMY_KILLED.value:
                self._emit_hud_message(
                    f"{event['hero']} slew a {event['enemy']}! (+{event['gold']}g, +{event['xp']}xp)",
                    (255, 215, 0),
                )
                # WK131: seeded loot roll for the killer (bosses always drop
                # rare+; regular enemies small common-drop chance). The drop
                # goes straight to the killer's inventory: auto-equip if
                # better, else backpack (carried for selling).
                try:
                    killer = next(
                        (h for h in self.heroes if getattr(h, "name", None) == event.get("hero")),
                        None,
                    )
                    if killer is not None:
                        item = self.loot_system.roll_enemy_drop(str(event.get("enemy", "")))
                        if item is not None:
                            outcome = self.loot_system.grant_item(killer, item)
                            if outcome != "dropped":
                                verb = "equipped" if outcome == "equipped" else "picked up"
                                self._emit_hud_message(
                                    f"{event['hero']} {verb} {item.name}!",
                                    (170, 220, 255),
                                )
                except Exception:
                    pass
                # WK126-T7 (slay_enemy_type): kill-counter progress for the
                # ACCEPTING hero. Gated on quests existing Ã¢â‚¬â€ a complete no-op in
                # the WK67 digest scenario (no quests, and no enemies anyway).
                # getattr: this method is also driven unbound against duck-typed
                # stubs without a quest_system (tests/test_wk131_items.py).
                _quest_system = getattr(self, "quest_system", None)
                if _quest_system is not None and _quest_system.quests:
                    killer = next(
                        (h for h in self.heroes if getattr(h, "name", None) == event.get("hero")),
                        None,
                    )
                    _quest_system.on_enemy_killed(
                        str(event.get("enemy", "")), killer, self.event_bus
                    )
            elif event.get("type") == GameEventType.CASTLE_DESTROYED.value:
                if not getattr(self, "_castle_loss_notified", False):
                    self._castle_loss_notified = True
                    self._emit_hud_message("GAME OVER - Castle Destroyed!", (255, 0, 0))
            elif event.get("type") == GameEventType.LAIR_CLEARED.value:
                lair_name = event.get("lair_type", "lair").replace("_", " ").title()
                gold = event.get("gold", 0)
                hero_name = event.get("hero", "A hero")
                self._emit_hud_message(f"{hero_name} cleared {lair_name}! (+{gold}g)", (255, 215, 0))
                lair_obj = event.get("lair_obj")

                bounty_claimed_events = []
                try:
                    hero_obj = next((h for h in self.heroes if getattr(h, "name", None) == hero_name), None)
                    if hero_obj is not None and lair_obj is not None:
                        for b in list(getattr(self.bounty_system, "bounties", []) or []):
                            if getattr(b, "claimed", False):
                                continue
                            if getattr(b, "bounty_type", None) != BountyType.ATTACK_LAIR.value:
                                continue
                            if getattr(b, "target", None) is lair_obj:
                                if b.claim(hero_obj):
                                    bounty_claimed_events.append(
                                        {
                                            "type": GameEventType.BOUNTY_CLAIMED.value,
                                            "x": float(b.x),
                                            "y": float(b.y),
                                            "reward": b.reward,
                                            "hero": hero_name,
                                            "hero_id": str(getattr(hero_obj, "hero_id", "") or ""),
                                        }
                                    )
                except Exception:
                    pass

                if bounty_claimed_events:
                    self.event_bus.emit_batch(bounty_claimed_events)

                # WK126-T7 (raid_lair): complete accepted quests targeting this
                # lair (mirrors the attack_lair bounty match above). Gated on
                # quests existing Ã¢â‚¬â€ a complete no-op in the WK67 digest scenario.
                # getattr mirrors the ENEMY_KILLED hook (unbound stub callers).
                _quest_system = getattr(self, "quest_system", None)
                if _quest_system is not None and _quest_system.quests:
                    _quest_system.on_lair_cleared(lair_obj, self.heroes, self.event_bus)

                if lair_obj in self.buildings:
                    self.buildings.remove(lair_obj)
                if lair_obj in getattr(self.lair_system, "lairs", []):
                    self.lair_system.lairs.remove(lair_obj)

    def _maybe_apply_early_pacing_nudge(self, dt: float, castle) -> None:
        from game.sim import early_pacing
        early_pacing.maybe_apply_early_pacing_nudge(self, dt, castle)

    def _nearest_lair_to(self, x: float, y: float):
        from game.sim import early_pacing
        return early_pacing.nearest_lair_to(self, x, y)

    def _update_fog_of_war(self) -> None:
        from game.sim import fog
        fog.update_fog_of_war(self)
