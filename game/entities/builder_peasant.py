"""
WK43 Stage 1 / WK46 Stage 3: BuilderPeasant

Dedicated peasant that constructs auto-spawned neutral building plots, then returns to the
castle and despawns. Regular peasants must not build these plots.

WK46 Stage 3 adds a local "lumberjack" loop:
- Builder gathers wood from nearby trees (5s chop + 5s harvest) before building.
- Wood is per-builder only (not player/global).
- Trees may only be chopped on tiles with Visibility != UNSEEN (SEEN or VISIBLE).
- Yields by growth: >=1.0 => 10, >=0.75 => 7, >=0.50 => 5; cannot chop below 0.50.
"""

from __future__ import annotations

from enum import Enum, auto
from typing import Any, Protocol

from config import (
    TILE_SIZE,
    BUILDER_CHOP_DURATION_S,
    BUILDER_HARVEST_DURATION_S,
    BUILDER_WOOD_COST_HOUSE,
    BUILDER_WOOD_COST_FOOD_STAND,
    BUILDER_WOOD_COST_FARM,
    BUILDER_MIN_CHOP_GROWTH,
)
from game.entities.peasant import Peasant, PeasantState
from game.world import Visibility


class LumberOps(Protocol):
    """WK67 Move 6 (L3b): typed sim accessor the BuilderPeasant uses to chop/
    harvest, replacing ``game_state.get("sim")``.

    The builder is a *sim entity* (not AI), so this is a typed sim-internal
    accessor — NOT a HeroCommand. ``SimEngine`` implements these methods and
    exposes itself as ``lumber_ops`` through the sim-built peasant update context
    (the sim-internal context dict, not the UI ``get_game_state()`` dict).
    """

    def find_nearest_choppable_tree_for_builder(
        self, from_tx: int, from_ty: int
    ) -> tuple[int, int, float] | None: ...

    def chop_tree_at(self, tx: int, ty: int) -> float | None: ...

    def harvest_log_at(self, tx: int, ty: int) -> int: ...


def _resolve_lumber_ops(game_state: dict) -> Any | None:
    """Return the typed :class:`LumberOps` accessor from the sim-built peasant
    context. Falls back to ``None`` when absent (minimal test harnesses)."""
    return game_state.get("lumber_ops")


class BuilderPeasantPhase(Enum):
    MOVE_TO_PLOT = auto()
    FIND_TREE = auto()
    MOVE_TO_TREE = auto()
    CHOPPING = auto()
    HARVESTING = auto()
    WAIT_ON_PLOT_NO_TREES = auto()
    BUILDING = auto()
    RETURN_TO_CASTLE = auto()
    DESPAWN = auto()


class BuilderPeasant(Peasant):
    def __init__(self, x: float, y: float, *, castle, target_building):
        super().__init__(x, y)
        self.castle = castle
        self.target_building = target_building
        self.phase = BuilderPeasantPhase.MOVE_TO_PLOT
        self.should_despawn = False
        self.wood_inventory = 0
        self._target_tree_tile: tuple[int, int] | None = None
        self._chop_timer_s = 0.0
        self._harvest_timer_s = 0.0
        self._tree_growth_at_chop = 0.0
        self._travel_route = None  # Active resource/home obstacle detour, never work state.

        # Minimal visual distinction until renderer support (Agent 03).
        self.color = (110, 220, 110)

    @property
    def render_worker_type(self) -> str:
        """WorkerSpriteLibrary key (Legacy Vania green-hat builder variant)."""
        return "peasant_builder"

    @classmethod
    def spawn_from_castle(cls, *, castle, target_building) -> "BuilderPeasant":
        x = float(getattr(castle, "center_x", 0.0))
        y = float(getattr(castle, "center_y", 0.0))
        builder = cls(x, y, castle=castle, target_building=target_building)
        builder._needs_departure_repair = True
        return builder

    def _required_wood_for_target(self) -> int:
        bt = getattr(self.target_building, "building_type", "")
        if bt == "farm":
            return int(BUILDER_WOOD_COST_FARM)
        if bt in ("house", "food_stand"):
            if bt == "food_stand":
                return int(BUILDER_WOOD_COST_FOOD_STAND)
            return int(BUILDER_WOOD_COST_HOUSE)
        return 0

    def _tree_growth(self, world, tx: int, ty: int) -> float:
        fn = getattr(world, "tree_growth_lookup", None)
        if callable(fn):
            try:
                return float(fn(int(tx), int(ty)))
            except Exception:
                return 1.0
        return 1.0

    def _wood_yield_for_growth(self, growth_percentage: float) -> int:
        g = float(growth_percentage)
        if g >= 1.0:
            return 10
        if g >= 0.75:
            return 7
        if g >= float(BUILDER_MIN_CHOP_GROWTH):
            return 5
        return 0

    def _tile_center_world(self, tx: int, ty: int) -> tuple[float, float]:
        return ((float(tx) + 0.5) * float(TILE_SIZE), (float(ty) + 0.5) * float(TILE_SIZE))

    def _is_tree_tile_eligible(self, world, tx: int, ty: int) -> bool:
        try:
            from game.world import TileType
        except Exception:
            return False

        if int(world.get_tile(int(tx), int(ty))) != int(TileType.TREE):
            return False

        vis = getattr(world, "visibility", None)
        try:
            if vis is None or vis[int(ty)][int(tx)] == Visibility.UNSEEN:
                return False
        except Exception:
            # If visibility is missing/malformed, be conservative (don't chop).
            return False

        growth = self._tree_growth(world, int(tx), int(ty))
        return self._wood_yield_for_growth(growth) > 0

    def _find_nearest_eligible_tree(self, world, from_tx: int, from_ty: int) -> tuple[int, int] | None:
        """
        Deterministic nearest-tree search.

        Preference: nearest by squared distance; ties broken by (tx, ty).
        """
        # Fast-ish local scan first, then full scan fallback.
        def scan_bounds(x0: int, y0: int, x1: int, y1: int) -> tuple[int, int] | None:
            best: tuple[int, int] | None = None
            best_d2: int | None = None
            for ty in range(int(y0), int(y1) + 1):
                for tx in range(int(x0), int(x1) + 1):
                    if not self._is_tree_tile_eligible(world, tx, ty):
                        continue
                    dx = int(tx) - int(from_tx)
                    dy = int(ty) - int(from_ty)
                    d2 = dx * dx + dy * dy
                    if best_d2 is None or d2 < best_d2 or (d2 == best_d2 and (tx, ty) < best):
                        best_d2 = d2
                        best = (int(tx), int(ty))
            return best

        w = int(getattr(world, "width", 0))
        h = int(getattr(world, "height", 0))
        if w <= 0 or h <= 0:
            return None

        r = 20
        local = scan_bounds(
            max(0, int(from_tx) - r),
            max(0, int(from_ty) - r),
            min(w - 1, int(from_tx) + r),
            min(h - 1, int(from_ty) + r),
        )
        if local is not None:
            return local
        return scan_bounds(0, 0, w - 1, h - 1)

    def _tree_approach_point(self, world, buildings, ttx: int, tty: int) -> tuple[float, float]:
        """WK170c: a legal tile beside the tree to walk to (cached per tree).

        A tree tile is unwalkable, so travelling to its center made the A*
        goal remap (pathfinding._find_path_legacy picks the first
        terrain-walkable tile in a ring, ignoring building footprints) end the
        route INSIDE a footprint whenever one sits next to the tree;
        follow_path(validate_step) refused that last step and the builder
        trembled at the footprint edge at full speed, forever (WK170c soak:
        "walking in place"). Prefer orthogonal neighbours (chop reach 1.2
        tiles), then diagonals; nearest to the builder, ties by tile. No
        reachability search here: the WK154 motion contract pins the plan
        count of a legal direct move at zero. Falls back to the tree center
        when no neighbour is legal.
        """
        cached = getattr(self, "_tree_approach", None)
        from game.sim.placement import is_legal_point, is_legal_tile
        from game.systems.pathfinding import blocked_tiles_for
        blocked = blocked_tiles_for(buildings)
        if cached is not None and cached[0] == (ttx, tty) and is_legal_point(world, blocked, cached[1]):
            return cached[1]
        best = None
        for group in (((1, 0), (-1, 0), (0, 1), (0, -1)), ((1, 1), (-1, 1), (1, -1), (-1, -1))):
            options = []
            for dx, dy in group:
                tile = (int(ttx) + dx, int(tty) + dy)
                if is_legal_tile(world, blocked, tile):
                    px, py = self._tile_center_world(*tile)
                    options.append(((px - self.x) ** 2 + (py - self.y) ** 2, tile, (px, py)))
            if options:
                best = min(options)[2]
                break
        point = best if best is not None else self._tile_center_world(ttx, tty)
        self._tree_approach = ((ttx, tty), point)
        return point

    def _clear_travel_route(self) -> None:
        self._travel_route = None
        self.path = []
        self._path_goal = None
        self._path_commit_until_ms = 0
        self._next_replan_ms = 0

    def _move_travel_towards(self, x, y, dt, game_state) -> bool:
        """Keep legal direct steps; commit to bounded detours after an obstacle."""
        from game.sim.timebase import now_ms
        from game.systems.navigation import (
            advance_along_path_to, get_pathfinding_budget,
            is_legal_motion_segment, step_towards,
        )
        world, buildings = game_state.get("world"), game_state.get("buildings", [])
        if world is None:
            if self._travel_route is not None:
                self._clear_travel_route()
            return self.move_towards(x, y, dt)
        # Only the actual home is an intentional terminal entry. Keep terrain
        # and every other footprint checked, including overlapping buildings.
        if self.phase == BuilderPeasantPhase.RETURN_TO_CASTLE and getattr(self.castle, "hp", 0) > 0:
            buildings = [building for building in buildings if building is not self.castle]
        now = int(now_ms())
        destination = self.castle if self.phase == BuilderPeasantPhase.RETURN_TO_CASTLE else self._target_tree_tile
        token = (world, self.phase, (x, y), destination, int(getattr(self, "_relocation_seq", 0)), now)
        old = self._travel_route
        if old is not None and (old[0] is not world or old[1:3] != token[1:3]
                                or old[3] is not destination or old[4] != token[4] or now < old[5]):
            self._clear_travel_route()
        if self._travel_route is None:
            # Peasant.move_towards intentionally snaps within3px, even at dt0.
            candidate = (x, y) if self.distance_to(x, y) < 3 else step_towards(self.x, self.y, x, y, self.speed, dt)[:2]
            if is_legal_motion_segment(world, buildings, (self.x, self.y), candidate):
                return self.move_towards(x, y, dt)
            self._clear_travel_route()  # A previous plot route is not this trip.
        self._travel_route = token
        had_path = bool(self.path)
        budget = get_pathfinding_budget()
        plans_before = budget._frame_plans
        advance_along_path_to(self, world, buildings, x, y, dt, now, validate_step=True)
        # A deferred, failed or rejected route is not arrival. Keep detour
        # commitment so a safe direct step cannot undo progress next frame.
        if (not self.path and self._path_goal is not None and not getattr(self, "_path_failed", False)
                and (had_path or budget._frame_plans > plans_before)):
            self._clear_travel_route()
        return self.distance_to(x, y) < 3

    def update(self, dt: float, game_state: dict):  # noqa: ARG002 — keep signature consistent with Peasant
        if not self.is_alive:
            return
        self._exterior_work_required = game_state.get("world") is not None

        if self.phase == BuilderPeasantPhase.DESPAWN:
            self.should_despawn = True
            return

        # If the plot no longer exists or is already built, return home.
        if not self.target_building or getattr(self.target_building, "hp", 0) <= 0:
            self.phase = BuilderPeasantPhase.RETURN_TO_CASTLE
        elif getattr(self.target_building, "is_constructed", False):
            self.phase = BuilderPeasantPhase.RETURN_TO_CASTLE
        if (getattr(self, "_needs_departure_repair", False) and game_state.get("world") is not None
                and self.phase not in (BuilderPeasantPhase.RETURN_TO_CASTLE, BuilderPeasantPhase.DESPAWN)):
            from game.sim.timebase import now_ms
            from game.systems.navigation import repair_spawn_position
            now = int(now_ms())
            if now < int(getattr(self, "_departure_last_ms", 0)):
                self._departure_retry_at_ms = 0
            self._departure_last_ms = now
            if now < int(getattr(self, "_departure_retry_at_ms", 0)):
                return
            if not repair_spawn_position(self, game_state["world"], game_state.get("buildings", []), self.castle):
                self._departure_retry_at_ms = now + 250
                return
            self._needs_departure_repair = False
            self._departure_retry_at_ms = 0
        if self._travel_route is not None and self.phase not in (
                BuilderPeasantPhase.MOVE_TO_TREE, BuilderPeasantPhase.RETURN_TO_CASTLE):
            self._clear_travel_route()

        if self.phase == BuilderPeasantPhase.MOVE_TO_PLOT:
            tx, ty = float(self.target_building.center_x), float(self.target_building.center_y)
            from game.systems.navigation import exterior_destination_for, move_exterior_towards
            world, buildings = game_state.get("world"), game_state.get("buildings", [])
            point = exterior_destination_for(self, world, buildings, self.target_building, (tx, ty))
            reached = move_exterior_towards(self, world, buildings, point, dt, validate_step=True)
            self.state = PeasantState.MOVING
            if reached or self._adjacent_to_building(self.target_building):
                # WK46 hotfix: if construction already started, resume building immediately.
                # (prevents double-paying wood when a replacement builder is spawned mid-build)
                if getattr(self.target_building, "construction_started", False):
                    self.phase = BuilderPeasantPhase.BUILDING
                    return
                required = self._required_wood_for_target()
                # Compatibility: some tests/harnesses pass a minimal game_state without world/sim.
                # In that case, skip the wood loop so neutral building construction can still progress.
                if required > 0 and int(self.wood_inventory) < int(required) and (
                    game_state.get("world") is not None or _resolve_lumber_ops(game_state) is not None
                ):
                    self.phase = BuilderPeasantPhase.FIND_TREE
                else:
                    self.phase = BuilderPeasantPhase.BUILDING
            return

        if self.phase == BuilderPeasantPhase.FIND_TREE:
            if self.target_building is not None and getattr(self.target_building, "construction_started", False):
                self.phase = BuilderPeasantPhase.BUILDING
                return
            required = self._required_wood_for_target()
            if required <= 0 or int(self.wood_inventory) >= int(required):
                self.phase = BuilderPeasantPhase.BUILDING
                return

            world = game_state.get("world")
            lumber_ops = _resolve_lumber_ops(game_state)
            if world is None and lumber_ops is None:
                # Minimal harness: no world/lumber means no tree loop possible; proceed to build.
                self.phase = BuilderPeasantPhase.BUILDING
                return

            found: tuple[int, int] | None = None
            found_growth: float | None = None
            if lumber_ops is not None and hasattr(lumber_ops, "find_nearest_choppable_tree_for_builder"):
                try:
                    gx, gy = (0, 0) if world is None else world.world_to_grid(float(self.x), float(self.y))
                    res = lumber_ops.find_nearest_choppable_tree_for_builder(int(gx), int(gy))
                    if res is not None:
                        tx, ty, growth = res
                        found = (int(tx), int(ty))
                        found_growth = float(growth)
                except Exception:
                    found = None

            # Fallback search (test harness / pre-integration).
            if found is None:
                if world is None:
                    # If world isn't available (shouldn't happen in real sim), don't crash; just wait.
                    self.phase = BuilderPeasantPhase.WAIT_ON_PLOT_NO_TREES
                    return
                gx, gy = world.world_to_grid(float(self.x), float(self.y))
                found = self._find_nearest_eligible_tree(world, int(gx), int(gy))

            if found is None:
                self._target_tree_tile = None
                self.phase = BuilderPeasantPhase.WAIT_ON_PLOT_NO_TREES
                return

            self._target_tree_tile = (int(found[0]), int(found[1]))
            self.phase = BuilderPeasantPhase.MOVE_TO_TREE
            if found_growth is not None:
                self._tree_growth_at_chop = float(found_growth)
            return

        if self.phase == BuilderPeasantPhase.WAIT_ON_PLOT_NO_TREES:
            # Spec: if no eligible trees, stand on the assigned plot (no build).
            if self.target_building is None:
                self.phase = BuilderPeasantPhase.RETURN_TO_CASTLE
                return
            px, py = float(self.target_building.center_x), float(self.target_building.center_y)
            from game.systems.navigation import exterior_destination_for, move_exterior_towards
            world, buildings = game_state.get("world"), game_state.get("buildings", [])
            point = exterior_destination_for(self, world, buildings, self.target_building, (px, py))
            reached = move_exterior_towards(self, world, buildings, point, dt, validate_step=True)
            # WK170c: standing on the plot waiting for trees is not walking.
            self.state = PeasantState.IDLE if reached else PeasantState.MOVING
            return

        if self.phase == BuilderPeasantPhase.MOVE_TO_TREE:
            world = game_state.get("world")
            if world is None or self._target_tree_tile is None:
                self.phase = BuilderPeasantPhase.FIND_TREE
                return
            ttx, tty = self._target_tree_tile
            if not self._is_tree_tile_eligible(world, ttx, tty):
                self.phase = BuilderPeasantPhase.FIND_TREE
                return
            wx, wy = self._tile_center_world(ttx, tty)
            # WK170c: walk to a legal tile beside the tree, not the tree tile.
            ax, ay = self._tree_approach_point(world, game_state.get("buildings", []), ttx, tty)
            reached = self._move_travel_towards(ax, ay, dt, game_state)
            self.state = PeasantState.MOVING
            if reached or self.distance_to(wx, wy) <= TILE_SIZE * 1.2:
                if self._travel_route is not None:
                    self._clear_travel_route()
                self._chop_timer_s = 0.0
                self._harvest_timer_s = 0.0
                # If FIND_TREE already supplied a growth value, keep it; otherwise sample now.
                if self._tree_growth_at_chop <= 0.0:
                    self._tree_growth_at_chop = self._tree_growth(world, ttx, tty)
                self.phase = BuilderPeasantPhase.CHOPPING
            return

        if self.phase == BuilderPeasantPhase.CHOPPING:
            world = game_state.get("world")
            if world is None or self._target_tree_tile is None:
                self.phase = BuilderPeasantPhase.FIND_TREE
                return
            ttx, tty = self._target_tree_tile
            if not self._is_tree_tile_eligible(world, ttx, tty):
                self.phase = BuilderPeasantPhase.FIND_TREE
                return

            self.state = PeasantState.WORKING
            self._chop_timer_s += float(dt)
            if self._chop_timer_s >= float(BUILDER_CHOP_DURATION_S):
                lumber_ops = _resolve_lumber_ops(game_state)
                if lumber_ops is not None and hasattr(lumber_ops, "chop_tree_at"):
                    try:
                        res = lumber_ops.chop_tree_at(int(ttx), int(tty))
                        if res is not None:
                            self._tree_growth_at_chop = float(res)
                    except Exception:
                        # If chopping fails, restart search rather than entering harvest with no log pile.
                        self.phase = BuilderPeasantPhase.FIND_TREE
                        return
                self._harvest_timer_s = 0.0
                self.phase = BuilderPeasantPhase.HARVESTING
            return

        if self.phase == BuilderPeasantPhase.HARVESTING:
            world = game_state.get("world")
            if world is None or self._target_tree_tile is None:
                self.phase = BuilderPeasantPhase.FIND_TREE
                return
            ttx, tty = self._target_tree_tile
            # During harvest, the tile is expected to no longer be a TREE tile (it becomes a log pile).
            # If integration isn't present (no sim helper), we still allow harvest to complete and award wood
            # based on the tree growth captured at chop time.

            self.state = PeasantState.WORKING
            self._harvest_timer_s += float(dt)
            if self._harvest_timer_s >= float(BUILDER_HARVEST_DURATION_S):
                lumber_ops = _resolve_lumber_ops(game_state)
                gained: int
                if lumber_ops is not None and hasattr(lumber_ops, "harvest_log_at"):
                    try:
                        gained = int(lumber_ops.harvest_log_at(int(ttx), int(tty)))
                    except Exception:
                        # If the log pile is missing (or integration isn't present),
                        # still award wood based on the growth captured at chop time.
                        gained = int(self._wood_yield_for_growth(self._tree_growth_at_chop))
                else:
                    gained = int(self._wood_yield_for_growth(self._tree_growth_at_chop))
                self.wood_inventory += int(gained)
                self._target_tree_tile = None
                self._chop_timer_s = 0.0
                self._harvest_timer_s = 0.0

                required = self._required_wood_for_target()
                if required > 0 and int(self.wood_inventory) < int(required):
                    self.phase = BuilderPeasantPhase.FIND_TREE
                else:
                    self.phase = BuilderPeasantPhase.MOVE_TO_PLOT
            return

        if self.phase == BuilderPeasantPhase.BUILDING:
            self.state = PeasantState.WORKING
            if hasattr(self.target_building, "start_construction"):
                self.target_building.start_construction()
            if hasattr(self.target_building, "apply_work"):
                done = self.target_building.apply_work(dt, percent_per_sec=0.10)
                if done:
                    # Plot is now a normal constructed building; release builder-only lock.
                    if hasattr(self.target_building, "requires_builder_peasant"):
                        self.target_building.requires_builder_peasant = False
                    self.target_building = None
                    self.phase = BuilderPeasantPhase.RETURN_TO_CASTLE
            return

        if self.phase == BuilderPeasantPhase.RETURN_TO_CASTLE:
            cx = float(getattr(self.castle, "center_x", 0.0))
            cy = float(getattr(self.castle, "center_y", 0.0))
            reached = self._move_travel_towards(cx, cy, dt, game_state)
            self.state = PeasantState.MOVING
            if reached or self.distance_to(cx, cy) <= TILE_SIZE * 1.5:
                if self._travel_route is not None:
                    self._clear_travel_route()
                self.phase = BuilderPeasantPhase.DESPAWN
                self.should_despawn = True
            return

