"""Deterministic crowd separation with bounded legal-placement recovery.

Ordinary legal pushes retain the historical cadence, traversal and force math.
Recovery only handles sustained failed movement; command relocation is separate.
This module never imports SimEngine at runtime.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # type-only; avoids a runtime import cycle with game.sim_engine
    from game.sim_engine import SimEngine


_RECOVERY_INTERVAL_MS = 500
_RECOVERY_GRACE_MS = 5000
_RECOVERY_MAX_ATTEMPTS = 8


def _attempting_movement(entity) -> bool:
    if getattr(entity, "_pending_building_exit", None) is not None:
        return True
    if bool(getattr(entity, "stuck_active", False)):
        return True
    state = str(getattr(getattr(entity, "state", None), "name", ""))
    return bool(getattr(entity, "target_position", None) or getattr(entity, "path", None)
                or state in {"MOVING", "RETREATING", "CHASING", "MOVING_TO_GUILD", "RETURNING"})


def _recover_trapped(sim) -> None:
    """Bounded recovery of failed movement, never an anchor-only idle timer."""
    from config import TILE_SIZE
    from game.sim.placement import is_legal_point, nearest_legal_tile
    from game.sim.relocation import exposed_surface, relocate_entity, unit_roster
    from game.systems.pathfinding import blocked_tiles_for
    world = getattr(sim, "world", None)
    if world is None:
        return
    now = int(getattr(sim, "_sim_now_ms", 0))
    last = int(getattr(sim, "_placement_recovery_last_ms", -1))
    if now < last:
        sim._placement_recovery_records = {}
        sim._placement_recovery_next_ms = 0
        sim._placement_recovery_cursor = 0
    if now < int(getattr(sim, "_placement_recovery_next_ms", 0)):
        return
    sim._placement_recovery_last_ms = now
    sim._placement_recovery_next_ms = now + _RECOVERY_INTERVAL_MS
    records = getattr(sim, "_placement_recovery_records", {})
    sim._placement_recovery_records = records
    blocked = blocked_tiles_for(getattr(sim, "buildings", ()))
    active = set()
    eligible = []
    for key, entity in unit_roster(sim):
        if not exposed_surface(entity) or not _attempting_movement(entity):
            continue
        tile = (int(entity.x // TILE_SIZE), int(entity.y // TILE_SIZE))
        if is_legal_point(world, blocked, (entity.x, entity.y)):
            continue
        active.add(key)
        record = records.get(key)
        if record is None or record["entity"] is not entity:
            records[key] = {"entity": entity, "progress_ms": now,
                            "position": (entity.x, entity.y)}
            continue
        px, py = record["position"]
        if (entity.x - px) ** 2 + (entity.y - py) ** 2 >= 1.0:
            record["position"] = (entity.x, entity.y)
            record["progress_ms"] = now
        elif now - record["progress_ms"] > _RECOVERY_GRACE_MS:
            eligible.append((key, entity, tile))
    for stale in tuple(records):
        if stale not in active:
            del records[stale]
    if not eligible:
        return
    start = int(getattr(sim, "_placement_recovery_cursor", 0)) % len(eligible)
    count = min(_RECOVERY_MAX_ATTEMPTS, len(eligible))
    for offset in range(count):
        key, entity, tile = eligible[(start + offset) % len(eligible)]
        chosen = nearest_legal_tile(world, blocked, tile)
        if chosen is None:
            sim._placement_recovery_failures = int(getattr(sim, "_placement_recovery_failures", 0)) + 1
            continue
        point = (chosen[0] * TILE_SIZE + TILE_SIZE / 2,
                 chosen[1] * TILE_SIZE + TILE_SIZE / 2)
        relocate_entity(entity, point)
        records.pop(key, None)
    sim._placement_recovery_cursor = start + count


def _coincidence_key(entity, index):
    stable = (getattr(entity, "hero_id", None) or getattr(entity, "entity_id", None)
              or getattr(entity, "giver_id", None))
    if stable is None:
        stable = "singleton" if type(entity).__name__ == "TaxCollector" else f"roster_{index}"
    return f"{type(entity).__name__}:{stable}"


def _coincidence_direction(keys, i, j):
    import math
    import zlib
    a, b = sorted((i, j), key=lambda index: (keys[index], index))
    diagon = 1.0 / math.sqrt(2.0)
    directions = ((1.0, 0.0), (diagon, diagon), (0.0, 1.0), (-diagon, diagon),
                  (-1.0, 0.0), (-diagon, -diagon), (0.0, -1.0), (diagon, -diagon))
    dx, dy = directions[zlib.crc32(f"{keys[a]}\0{keys[b]}".encode("utf-8")) % 8]
    sign = 1 if i == a else -1
    return dx * sign, dy * sign


def _legal_push(world, blocked, entity, dx, dy):
    from game.sim.placement import is_legal_point
    if world is None or int(getattr(entity, "layer", 0)) != 0:
        return dx, dy
    if is_legal_point(world, blocked, (entity.x + dx, entity.y + dy)):
        return dx, dy
    slides = ((dx, 0.0), (0.0, dy)) if abs(dx) >= abs(dy) else ((0.0, dy), (dx, 0.0))
    for sx, sy in slides:
        if (sx or sy) and is_legal_point(world, blocked, (entity.x + sx, entity.y + sy)):
            return sx, sy
    return 0.0, 0.0


def apply_entity_separation(sim: "SimEngine", dt: float) -> None:
    _recover_trapped(sim)
    # R2-B: Throttle to every 2 frames — sub-pixel pushes are dt-scaled,
    # so skipping alternating frames has zero visual impact.
    tick = getattr(sim, '_separation_tick', 0)
    sim._separation_tick = tick + 1
    if tick % 2 != 0:
        return

    import math

    min_dist_px = 16.0
    strength_per_sec = 250.0
    max_step = 120.0 * dt
    cell = min_dist_px

    alive = []
    for lst in (sim.heroes, sim.enemies, sim.peasants, sim.guards):
        alive.extend(e for e in lst if getattr(e, "is_alive", True))
    if sim.tax_collector and getattr(sim.tax_collector, "is_alive", True):
        alive.append(sim.tax_collector)
    if len(alive) < 2:
        return

    from game.systems.pathfinding import blocked_tiles_for
    world = getattr(sim, "world", None)
    blocked = blocked_tiles_for(getattr(sim, "buildings", ())) if world is not None else set()
    initial_positions = [(ent.x, ent.y) for ent in alive]
    keys = [_coincidence_key(ent, index) for index, ent in enumerate(alive)]
    grid: dict[tuple[int, int], list[int]] = {}
    for idx, ent in enumerate(alive):
        if (getattr(ent, "is_inside_building", False) or getattr(ent, "is_inside_castle", False)
                or getattr(ent, "is_captured", False)):
            continue
        cx = int(ent.x // cell)
        cy = int(ent.y // cell)
        key = (cx, cy)
        bucket = grid.get(key)
        if bucket is None:
            grid[key] = [idx]
        else:
            bucket.append(idx)

    for key, indices in grid.items():
        kx, ky = key
        neighbours: list[int] = []
        for ox in range(kx - 1, kx + 2):
            for oy in range(ky - 1, ky + 2):
                nb = grid.get((ox, oy))
                if nb is not None:
                    neighbours.extend(nb)

        for i in indices:
            ent = alive[i]
            dx_sum, dy_sum = 0.0, 0.0
            ex, ey = ent.x, ent.y
            for j in neighbours:
                if j == i:
                    continue
                other = alive[j]
                if int(getattr(ent, "layer", 0)) != int(getattr(other, "layer", 0)):
                    continue
                ix, iy = initial_positions[i]
                jx, jy = initial_positions[j]
                if (ix - jx) ** 2 + (iy - jy) ** 2 <= 1e-12:
                    ux, uy = _coincidence_direction(keys, i, j)
                    push = min_dist_px * strength_per_sec * dt
                    dx_sum += ux * push
                    dy_sum += uy * push
                    continue
                dx = ex - other.x
                dy = ey - other.y
                d2 = dx * dx + dy * dy
                if d2 < min_dist_px * min_dist_px and d2 > 1e-12:
                    dist = math.sqrt(d2)
                    push = (min_dist_px - dist) * strength_per_sec * dt / dist
                    dx_sum += dx * push
                    dy_sum += dy * push
            if dx_sum != 0 or dy_sum != 0:
                step = math.sqrt(dx_sum * dx_sum + dy_sum * dy_sum)
                if step > max_step:
                    scale = max_step / step
                    dx_sum *= scale
                    dy_sum *= scale
                dx_sum, dy_sum = _legal_push(world, blocked, ent, dx_sum, dy_sum)
                ent.x += dx_sum
                ent.y += dy_sum
