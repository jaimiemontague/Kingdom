"""
Simple A* pathfinding implementation.
WK17: Bounded path cache to reduce allocation churn (memory leak mitigation).
WK59: Perf pass — cached blocked tiles, larger path cache, reduced expansions for long paths.
"""
import heapq
from config import TILE_SIZE

# Bounded path cache: key (start, goal) -> path. FIFO eviction.
_PATH_CACHE: dict[tuple[tuple[int, int], tuple[int, int]], list] = {}
_PATH_CACHE_MAX = 1024
_PATH_CACHE_WORLD = None

# Lifecycle revision plus exact topology catches direct fixture/list mutations too.
_BUILDINGS_REVISION = 0
_BLOCKED_CACHE: set[tuple[int, int]] = set()
_BLOCKED_CACHE_KEY: tuple = ()


def _rebuild_blocked_cache(buildings: list) -> set[tuple[int, int]]:
    """Rebuild the blocked tiles set from buildings and cache it."""
    global _BLOCKED_CACHE, _BLOCKED_CACHE_KEY
    topology = tuple(
        (b.grid_x, b.grid_y, b.size[0], b.size[1], getattr(b, "is_constructed", True))
        for b in (buildings or ())
        if getattr(b, "size", None)
        and getattr(b, "grid_x", None) is not None
        and getattr(b, "grid_y", None) is not None
    )
    cache_key = (_BUILDINGS_REVISION, topology)
    if cache_key == _BLOCKED_CACHE_KEY:
        return _BLOCKED_CACHE

    blocked: set[tuple[int, int]] = set()
    for gx, gy, width, height, _constructed in topology:
        for dx in range(width):
            for dy in range(height):
                blocked.add((gx + dx, gy + dy))
    _PATH_CACHE.clear()
    _BLOCKED_CACHE = blocked
    _BLOCKED_CACHE_KEY = cache_key
    return blocked


def invalidate_blocked_cache() -> None:
    """Call when buildings are added/removed/destroyed to force cache rebuild."""
    global _BLOCKED_CACHE_KEY, _BUILDINGS_REVISION
    _BUILDINGS_REVISION += 1
    _BLOCKED_CACHE_KEY = ()
    _PATH_CACHE.clear()


def heuristic(a: tuple, b: tuple) -> float:
    """Manhattan distance heuristic."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def octile_heuristic(a: tuple, b: tuple) -> float:
    """Octile distance under the EXACT existing edge costs (1 cardinal, 1.414 diagonal).

    WK155 R3: admissible/consistent for the eight-way solver because it equals
    (max-min)*1 + min*1.414 = max + 0.414*min — it uses 1.414 exactly, not
    sqrt(2). Only explicitly opted-in nonhero queries use it; the legacy
    Manhattan default (and every hero caller) is unchanged.
    """
    dx = abs(a[0] - b[0])
    dy = abs(a[1] - b[1])
    return max(dx, dy) + 0.414 * min(dx, dy)


def get_neighbors(pos: tuple, world) -> list:
    """Get walkable neighboring tiles."""
    x, y = pos
    neighbors = []
    
    # 4-directional movement
    for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
        nx, ny = x + dx, y + dy
        if world.is_walkable(nx, ny):
            neighbors.append((nx, ny))
    
    # 8-directional (diagonal) movement
    for dx, dy in [(1, 1), (1, -1), (-1, 1), (-1, -1)]:
        nx, ny = x + dx, y + dy
        # Only allow diagonal if both adjacent tiles are walkable
        if (world.is_walkable(nx, ny) and 
            world.is_walkable(x + dx, y) and 
            world.is_walkable(x, y + dy)):
            neighbors.append((nx, ny))
    
    return neighbors


def _find_path_legacy(
    world,
    start: tuple,
    goal: tuple,
    buildings: list = None,
    *,
    max_expansions: int = 8000,
    strict_building_corners: bool = False,
    allow_partial: bool = False,
    octile: bool = False,
) -> tuple[list, int]:
    """
    Find a path from start to goal using A*.

    Args:
        world: The World object with tile data
        start: (grid_x, grid_y) starting position
        goal: (grid_x, grid_y) target position
        buildings: Optional list of buildings to avoid

    Returns:
        (path, expansions_used) where path is a list of (grid_x, grid_y)
        positions forming the path (or [] if no path found), and
        expansions_used is the number of A* nodes expanded (for budget tracking).
    """
    if start == goal:
        return [start], 0

    global _PATH_CACHE_WORLD
    if world is not _PATH_CACHE_WORLD:
        _PATH_CACHE.clear()
        _PATH_CACHE_WORLD = world
    blocked = _rebuild_blocked_cache(buildings)
    partial_on_limit = False
    if allow_partial and strict_building_corners:
        from game.sim.placement import is_legal_tile
        partial_on_limit = is_legal_tile(world, blocked, start) and is_legal_tile(world, blocked, goal)

    # Scale max_expansions by distance — short paths don't need 8000 nodes.
    dist = abs(start[0] - goal[0]) + abs(start[1] - goal[1])
    if max_expansions == 8000:
        max_expansions = min(8000, max(800, dist * 12))

    # Check if goal is walkable; adjust to nearest walkable if not
    if not world.is_walkable(goal[0], goal[1]):
        for radius in range(1, 5):
            for dx in range(-radius, radius + 1):
                for dy in range(-radius, radius + 1):
                    test_pos = (goal[0] + dx, goal[1] + dy)
                    if world.is_walkable(test_pos[0], test_pos[1]):
                        goal = test_pos
                        break
                else:
                    continue
                break
            else:
                continue
            break

    # Goal remapping can select the tile we already occupy.
    if start == goal:
        return [start], 0

    # Match the actual eight-way movement rules, including the legacy exception
    # that an unwalkable/blocked start can step out. Reverse neighbors omit an
    # unwalkable start, so check its actual forward ingress before rejecting.
    direct_start_ingress = (
        max(abs(start[0] - goal[0]), abs(start[1] - goal[1])) == 1
        and goal in get_neighbors(start, world)
    )
    if not world.is_walkable(*goal) or not (
        direct_start_ingress
        or any(cell not in blocked for cell in get_neighbors(goal, world))
    ):
        return [], 0

    # WK155 R3: the nonhero octile mode keys its cache entries separately so an
    # opted-in nonhero request can never seed (or be served) a legacy/hero route.
    if octile:
        cache_key = ("octile_strict", start, goal) if strict_building_corners else ("octile", start, goal)
    else:
        cache_key = ("strict_corners", start, goal) if strict_building_corners else (start, goal)
    h = octile_heuristic if octile else heuristic
    cached = _PATH_CACHE.get(cache_key)
    if cached is not None:
        # Validate cached path still valid (each cell walkable or goal; non-goal not blocked)
        valid = True
        for cell in cached:
            if cell == goal:
                continue
            if cell in blocked:
                valid = False
                break
            if not world.is_walkable(cell[0], cell[1]):
                valid = False
                break
        if valid and strict_building_corners:
            # Tree growth can change an orthogonal tile without changing either
            # diagonal endpoint or the world identity. Strict callers must not
            # keep receiving an unsafe cached edge at zero expansions.
            from game.sim.placement import is_legal_tile
            for previous, cell in zip(cached, cached[1:]):
                if previous[0] != cell[0] and previous[1] != cell[1]:
                    if not (is_legal_tile(world, blocked, (previous[0], cell[1])) and
                            is_legal_tile(world, blocked, (cell[0], previous[1]))):
                        valid = False
                        break
        if valid:
            return list(cached), 0
        if strict_building_corners:
            _PATH_CACHE.pop(cache_key, None)

    # A* algorithm
    open_set = []
    heapq.heappush(open_set, (0, start))
    came_from = {}
    g_score = {start: 0}
    f_score = {start: h(start, goal)}
    open_set_hash = {start}
    best_prefix = (h(start, goal), 0, start) if partial_on_limit else None

    expansions = 0
    while open_set:
        current = heapq.heappop(open_set)[1]
        open_set_hash.discard(current)
        expansions += 1
        if max_expansions is not None and expansions >= int(max_expansions):
            # Safety valve: avoid pathological searches on large maps (prevents multi-hundred-ms A*).
            if best_prefix is not None and best_prefix[2] != start:
                # Only an opted-in strict caller may use already-explored
                # progress. Never cache this prefix as a route to the goal.
                current = best_prefix[2]
                path = [current]
                while current in came_from:
                    current = came_from[current]
                    path.append(current)
                path.reverse()
                return path, expansions
            return [], expansions

        if current == goal:
            # Reconstruct path
            path = []
            while current in came_from:
                path.append(current)
                current = came_from[current]
            path.append(start)
            path.reverse()
            # WK17: Store in bounded cache (FIFO eviction)
            if len(_PATH_CACHE) >= _PATH_CACHE_MAX:
                first = next(iter(_PATH_CACHE))
                del _PATH_CACHE[first]
            _PATH_CACHE[cache_key] = path
            return path, expansions

        if best_prefix is not None:
            candidate = (h(current, goal), g_score[current], current)
            if candidate < best_prefix:
                best_prefix = candidate

        for neighbor in get_neighbors(current, world):
            if strict_building_corners and neighbor[0] != current[0] and neighbor[1] != current[1]:
                if (neighbor[0], current[1]) in blocked or (current[0], neighbor[1]) in blocked:
                    continue
            # Skip if blocked by building (unless it's the goal)
            if neighbor in blocked and neighbor != goal:
                continue

            # Diagonal movement costs more
            if abs(neighbor[0] - current[0]) + abs(neighbor[1] - current[1]) == 2:
                move_cost = 1.414
            else:
                move_cost = 1

            tentative_g = g_score[current] + move_cost

            if neighbor not in g_score or tentative_g < g_score[neighbor]:
                came_from[neighbor] = current
                g_score[neighbor] = tentative_g
                f_score[neighbor] = tentative_g + h(neighbor, goal)

                if neighbor not in open_set_hash:
                    heapq.heappush(open_set, (f_score[neighbor], neighbor))
                    open_set_hash.add(neighbor)

    # No path found
    return [], expansions


def grid_to_world_path(grid_path: list) -> list:
    """Convert a grid path to world coordinates (center of each tile)."""
    world_path = []
    for gx, gy in grid_path:
        wx = gx * TILE_SIZE + TILE_SIZE // 2
        wy = gy * TILE_SIZE + TILE_SIZE // 2
        world_path.append((wx, wy))
    return world_path


# ---------------------------------------------------------------------------
# WK57 Wave 4: Layer-aware pathfinding wrapper
# ---------------------------------------------------------------------------

class LayerPathfinder:
    """Layer-aware pathfinding wrapper.

    Same-layer surface paths delegate to existing find_path().
    Cross-layer paths route through cave entrances.
    Underground paths use A* on the area's walkability grid.
    """

    def __init__(self, world, underground_areas: dict):
        self._world = world
        self._underground_areas = underground_areas
        self._cave_entrances: dict[tuple[int, int], str] = {}  # (grid_x, grid_y) -> area_id
        for area_id, area in underground_areas.items():
            self._cave_entrances[(area.entrance_grid_x, area.entrance_grid_y)] = area_id

    def find_layer_path(self, start_x, start_y, start_layer, goal_x, goal_y, goal_layer):
        """Find path between any two points, potentially across layers.

        Returns list of (x, y, layer) tuples, or empty list if no path.
        """
        if start_layer == goal_layer == 0:
            # Pure surface path -- delegate to existing pathfinder
            path, _expansions = find_path(self._world, (start_x, start_y), (goal_x, goal_y))
            return [(x, y, 0) for x, y in path] if path else []

        if start_layer == goal_layer == -1:
            # Pure underground path within same area
            return self._find_underground_path(start_x, start_y, goal_x, goal_y)

        if start_layer == 0 and goal_layer == -1:
            # Surface to underground: route to cave entrance, then descend
            area = self._find_area_for_underground_pos(goal_x, goal_y)
            if area is None:
                return []
            entrance = (area.entrance_grid_x, area.entrance_grid_y)

            # Surface path to entrance
            surface_path, _expansions = find_path(self._world, (start_x, start_y), (entrance[0], entrance[1]))
            if not surface_path:
                return []

            # Underground path from entrance to goal
            ug_path = self._find_underground_path(entrance[0], entrance[1], goal_x, goal_y)

            result = [(x, y, 0) for x, y in surface_path]
            result.extend(ug_path)
            return result

        if start_layer == -1 and goal_layer == 0:
            # Underground to surface: underground path to entrance, ascend, then surface
            area = self._find_area_for_underground_pos(start_x, start_y)
            if area is None:
                return []
            entrance = (area.entrance_grid_x, area.entrance_grid_y)

            ug_path = self._find_underground_path(start_x, start_y, entrance[0], entrance[1])

            surface_path, _expansions = find_path(self._world, (entrance[0], entrance[1]), (goal_x, goal_y))
            if not surface_path:
                return ug_path  # at least get to entrance

            result = list(ug_path)
            result.extend([(x, y, 0) for x, y in surface_path])
            return result

        return []

    def _find_underground_path(self, start_x, start_y, goal_x, goal_y):
        """A* pathfinding within an underground area using the walkability grid."""
        # Find which area these coords belong to
        area = self._find_area_for_underground_pos(start_x, start_y)
        if area is None:
            area = self._find_area_for_underground_pos(goal_x, goal_y)
        if area is None:
            return []

        # Convert world grid coords to underground local coords
        cx = area.total_width // 2

        def to_local(gx, gy):
            return (gx - area.entrance_grid_x + cx, gy - area.entrance_grid_y)

        def to_world(lx, lz):
            return (lx - cx + area.entrance_grid_x, lz + area.entrance_grid_y)

        sx, sz = to_local(start_x, start_y)
        gx_l, gz_l = to_local(goal_x, goal_y)

        # Clamp to grid bounds (entrance tile might be at edge)
        sx = max(0, min(area.total_width - 1, sx))
        sz = max(0, min(area.total_height - 1, sz))
        gx_l = max(0, min(area.total_width - 1, gx_l))
        gz_l = max(0, min(area.total_height - 1, gz_l))

        # Simple A* on the walkability grid (4-directional)
        def ug_heuristic(a, b):
            return abs(a[0] - b[0]) + abs(a[1] - b[1])

        start_node = (sx, sz)
        goal_node = (gx_l, gz_l)

        open_set = [(ug_heuristic(start_node, goal_node), 0, start_node)]
        came_from: dict = {}
        g_score: dict = {start_node: 0}

        while open_set:
            _, _, current = heapq.heappop(open_set)

            if current == goal_node:
                # Reconstruct path
                path = []
                while current in came_from:
                    wx, wy = to_world(*current)
                    path.append((wx, wy, -1))
                    current = came_from[current]
                wx, wy = to_world(*current)
                path.append((wx, wy, -1))
                path.reverse()
                return path

            for dx, dz in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nx, nz = current[0] + dx, current[1] + dz
                if 0 <= nx < area.total_width and 0 <= nz < area.total_height:
                    if not area.walkability[nz][nx]:
                        continue
                    new_g = g_score[current] + 1
                    if (nx, nz) not in g_score or new_g < g_score[(nx, nz)]:
                        g_score[(nx, nz)] = new_g
                        f = new_g + ug_heuristic((nx, nz), goal_node)
                        heapq.heappush(open_set, (f, new_g, (nx, nz)))
                        came_from[(nx, nz)] = current

        return []  # no path found

    def _find_area_for_underground_pos(self, world_gx, world_gy):
        """Find which UndergroundArea contains the given world grid position."""
        for area in self._underground_areas.values():
            # Check if pos is within area bounds
            dx = world_gx - area.entrance_grid_x
            dy = world_gy - area.entrance_grid_y
            cx = area.total_width // 2
            lx = dx + cx
            lz = dy
            if 0 <= lx < area.total_width and 0 <= lz < area.total_height:
                if area.walkability[lz][lx]:
                    return area
        return None




def blocked_tiles_for(buildings) -> set[tuple[int, int]]:
    """Shared read-only view of the existing lifecycle/topology footprint cache."""
    return _rebuild_blocked_cache(buildings)


def _escape_footprint_tiles(start, buildings):
    """Only the containing footprint may be crossed while escaping an old trap."""
    containing, others = set(), set()
    for building in buildings or ():
        gx, gy = getattr(building, "grid_x", None), getattr(building, "grid_y", None)
        size = getattr(building, "size", None)
        if gx is None or gy is None or not size:
            continue
        cells = {(gx + x, gy + y) for x in range(size[0]) for y in range(size[1])}
        (containing if start in cells else others).update(cells)
    return containing - others


def find_path_to_any(world, start, goals, buildings=None, *, max_expansions=1024):
    """Bounded cardinal recovery/query search; never called for a successful route.

    Cardinal recovery cannot cut building corners. It may leave the containing
    footprint, but never crosses another footprint or nonwalkable terrain.
    """
    from game.sim.placement import is_legal_tile
    blocked = blocked_tiles_for(buildings)
    targets = tuple(dict.fromkeys(tile for tile in goals if is_legal_tile(world, blocked, tile)))
    if not targets or max_expansions <= 0:
        return [], 0
    if start in targets:
        return [start], 0
    allowed = _escape_footprint_tiles(start, buildings) if start in blocked else set()
    distance = lambda tile: min(heuristic(tile, goal) for goal in targets)
    queue = [(distance(start), 0, start[1], start[0])]
    costs, previous, closed = {start: 0}, {}, set()
    expansions = 0
    reached_goal = None
    while queue and expansions < max_expansions:
        _, cost, y, x = heapq.heappop(queue)
        current = (x, y)
        if current in closed:
            continue
        closed.add(current)
        expansions += 1
        if current in targets:
            if reached_goal is None or targets.index(current) < targets.index(reached_goal):
                reached_goal = current
            if current == targets[0]:
                break
        for neighbor in ((x, y - 1), (x - 1, y), (x + 1, y), (x, y + 1)):
            nx, ny = neighbor
            if not (0 <= nx < world.width and 0 <= ny < world.height and world.is_walkable(nx, ny)):
                continue
            if neighbor in blocked and neighbor not in allowed:
                continue
            new_cost = cost + 1
            if new_cost >= costs.get(neighbor, float("inf")):
                continue
            costs[neighbor] = new_cost
            previous[neighbor] = current
            heapq.heappush(queue, (new_cost + distance(neighbor), new_cost, ny, nx))
    if reached_goal is None:
        return [], expansions
    result = [reached_goal]
    while result[-1] in previous:
        result.append(previous[result[-1]])
    return list(reversed(result)), expansions


def find_path(world, start, goal, buildings=None, *, max_expansions=8000, strict_building_corners=False,
              allow_partial=False, octile=False):
    """Keep every successful legacy route; recover only an invalid failed endpoint.

    ``octile``: WK155 R3 explicit nonhero opt-in — admissible octile heuristic
    (exact 1.414 diagonal cost) with an isolated cache key. Legacy default and
    the cardinal ``find_path_to_any`` recovery are unchanged.
    """
    # Don't exhaust the A* budget trying to cross a completely locked ring.
    town = getattr(world, "fortifications", None)
    if town and any((start in r.interior) != (goal in r.interior) for r in getattr(town, 'sealed', ())):
        return [], 0
    path, spent = _find_path_legacy(world, start, goal, buildings, max_expansions=max_expansions,
                                   strict_building_corners=strict_building_corners, allow_partial=allow_partial,
                                   octile=octile)
    if path:
        return path, spent
    blocked = blocked_tiles_for(buildings)
    if start not in blocked and goal not in blocked and world.is_walkable(*goal):
        return path, spent
    distance = heuristic(start, goal)
    limit = min(8000, max(800, distance * 12)) if max_expansions == 8000 else max_expansions
    remaining = min(1024, max(0, int(limit if limit is not None else 8000) - spent))
    if remaining <= 0:
        return [], spent
    from game.sim.placement import footprint_perimeter, is_legal_tile
    goals = [goal]
    if not is_legal_tile(world, blocked, goal):
        goals = []
        for building in buildings or ():
            gx, gy = getattr(building, "grid_x", None), getattr(building, "grid_y", None)
            size = getattr(building, "size", None)
            if gx is not None and gy is not None and size and gx <= goal[0] < gx + size[0] and gy <= goal[1] < gy + size[1]:
                goals.extend(footprint_perimeter((gx, gy, *size)))
        if not goals:
            goals = [(goal[0] + dx, goal[1] + dy) for radius in range(1, 5)
                     for dy in range(-radius, radius + 1)
                     for dx in range(-radius, radius + 1) if abs(dx) + abs(dy) == radius]
    recovery, used = find_path_to_any(world, start, goals, buildings, max_expansions=remaining)
    return recovery, spent + used
