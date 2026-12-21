"""Deterministic crowd separation with bounded legal-placement recovery.

Ordinary legal pushes retain the historical cadence, traversal and force math.
Recovery only handles sustained failed movement; command relocation is separate.
This module never imports SimEngine at runtime.

WK155 R3 — ordinary-state contract additions (Agent 03; stage-b for Agent 11)
-----------------------------------------------------------------------------
``apply_entity_separation`` now branches on the exact ``len(sim.enemies) == 0``
condition. The no-enemy path is the byte-exact legacy W2 behavior (recovery,
cadence, traversal order and force arithmetic unchanged). While any enemy is
present, ``_apply_enemy_present_phase2`` applies the accepted before-only
radius/cadence/safety policy (see ``policy_recommendation.json`` under
``.cursor/plans/evidence/wk155_engine_preparation/r1l_contract/``) with the
R3fix ordinary-cap amendment below.

WK155 R3fix — ordinary-cap amendment (Director-approvable; evidence under
``.cursor/plans/evidence/wk155_separation_r3fix/``)
-----------------------------------------------------------------------------
The accepted policy capped the ordinary aggregate force at
``min(120*dt, 0.3*sum(norm(qualified own phase delta)))``. The locked R3
after-measurements failed on that mechanic: budget starvation left crowd
contacts unresolved for whole seconds (mean enemy-window contact 7.1 ticks vs
1.5 under the legacy force; endpoint-overlap, ranger p95 jerk and the fixed-30
casualty cohort all regressed). Per the R3fix round the ordinary aggregate cap
is now the ABSOLUTE W2 bound ``120*dt`` alone; the qualified own-travel
interval machinery is RETAINED UNCHANGED as observational exposure accounting
(checkpoints, incarnation tokens, transfer/relocation invalidation,
consume-at-every-scheduled-opportunity, no banking), and the force law never
reads it. Radii, smoothstep shape, alternating halves, attack-skip,
coincidence/recovery safety and the legal endpoint veto are unchanged.

Simulation state (never read from DTO/render/presentation):

- ``sim._separation_phase2``: a :class:`SeparationPhaseState` registry —
  per-actor incarnation token, stable half assignment, previous separation
  return checkpoint ``(pos, tick)`` and the pending qualified own-travel sum.
  Its only inputs are authoritative entity/sim fields listed in
  ``_phase_token`` plus positions, dt and sim time. Since R3fix the pending
  own-travel sum is OBSERVATIONAL ONLY (diagnostic exposure accounting): the
  committed force depends only on positions/radii/dt and the safety bounds.
- ``entity._motion_transfer_seq`` (the WK155 R2 transfer marker) keeps the R3
  classification as an authoritative simulation input of this registry; a
  transfer commit between checkpoints invalidates the own-motion interval so
  transferred distance is never credited as own travel in the diagnostics.
  The notification API (``game.sim.motion_presentation.mark_motion_transfer``)
  and all call sites keep their shape.
- ``SeparationPhaseState.counters`` are deterministic observational
  diagnostics with exact denominators; physics never reads them back.
  ``ordinary_zero_budget`` counts nonzero ordinary requests whose retained
  own-travel diagnostic budget was zero — exactly the pushes the pre-amendment
  policy would have suppressed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING
from game.sim.tax_collection import collectors_for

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
    # WK155 R3: the exact len(sim.enemies)==0 path below is the frozen legacy
    # branch (recovery/cadence/order/arithmetic unchanged). Any present enemy
    # routes to the accepted phase-2 policy instead.
    if len(sim.enemies) != 0:
        _apply_enemy_present_phase2(sim, dt)
        return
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
    alive.extend(tc for tc in collectors_for(sim) if getattr(tc, "is_alive", True))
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


# ---------------------------------------------------------------------------
# WK155 R3 — enemy-present separation phase 2 (accepted before-only policy)
# ---------------------------------------------------------------------------
# Radii are measured camera-right body-envelope CROWD PROXIES from the accepted
# policy_recommendation.json — not demonstrated circular floor colliders.
# Hero-hero pairs and any pair containing an unmeasured kind keep the legacy
# 16px threshold; other known pairs use the declared body-proxy sum.
_PAIR_FALLBACK_PX = 16.0
_BODY_RADIUS_PX = {
    "warrior": 5.58,
    "ranger": 6.2,
    "rogue": 6.2,
    "wizard": 4.34,
    "cleric": 3.7199999999999998,
    "goblin": 3.5,
    "spider": 10.5,
    "goblin_warchief": 4.666666666666666,
    "guard": 4.5,
    "peasant": 4.62,
    "peasant_builder": 4.62,
    "tax_collector": 7.9799999999999995,
}
# Grid cell must cover the largest declared pair threshold (spider+spider).
_PHASE2_CELL_PX = max(_PAIR_FALLBACK_PX, 2.0 * max(_BODY_RADIUS_PX.values()))
_PHASE2_STRENGTH_PER_SEC = 250.0   # declared smoothstep scale: R * 250 * dt * s
_PHASE2_ABS_CAP_PER_SEC = 120.0    # absolute W2 per-application displacement bound
_PHASE2_OWN_BUDGET_FRACTION = 0.3  # R3fix: diagnostic-only fraction (the
                                   # pre-amendment cap; the force law no
                                   # longer reads the own-travel budget)

_PHASE2_COUNTER_KEYS = (
    "calls", "intervals_qualified", "intervals_unknown", "budget_invalidations",
    "recovery_invalidations", "opportunities", "own_budget_px_consumed",
    "ordinary_zero_request", "ordinary_zero_budget", "ordinary_capped",
    "ordinary_uncapped", "ordinary_applied_px", "attack_skip_pairs",
    "coincidence_pushes", "coincidence_requested_px", "absolute_capped",
    "veto_zeroed", "veto_slide", "applied_nonzero", "committed_px",
)


def _radius_key(kind: str, entity) -> str:
    if kind == "hero":
        return str(getattr(entity, "hero_class", "") or "")
    if kind == "enemy":
        return str(getattr(entity, "enemy_type", "") or "")
    if kind == "peasant":
        return str(getattr(entity, "render_worker_type", "peasant") or "peasant")
    return kind  # "guard" / "tax_collector"


def _pair_threshold_px(kind_i: str, key_i: str, kind_j: str, key_j: str) -> float:
    if kind_i == "hero" and kind_j == "hero":
        return _PAIR_FALLBACK_PX  # preserved even when FIGHTING (no override)
    radius_i = _BODY_RADIUS_PX.get(key_i)
    radius_j = _BODY_RADIUS_PX.get(key_j)
    if radius_i is None or radius_j is None:
        return _PAIR_FALLBACK_PX  # any unmeasured-kind pair
    return radius_i + radius_j


def _phase_half(entity, index: int) -> int:
    """Stable per-incarnation alternating half (10 opportunities/s at 20 Hz)."""
    import zlib
    return zlib.crc32(_coincidence_key(entity, index).encode("utf-8")) % 2


def _phase_token(entity) -> tuple:
    """Incarnation token qualifying one own-motion interval (R3 contract).

    ``_motion_transfer_seq`` is the WK155 R2 transfer marker, PROMOTED here to
    an authoritative R3 physics fact: a transfer commit between checkpoints
    makes the interval unknown, so transferred distance is never spent as own
    travel. ``_relocation_seq`` covers command/recovery relocation the same way.
    """
    return (
        type(entity).__name__,
        bool(getattr(entity, "is_alive", True)),
        int(getattr(entity, "layer", 0)),
        bool(getattr(entity, "is_inside_building", False)),
        bool(getattr(entity, "is_inside_castle", False)),
        bool(getattr(entity, "is_captured", False)),
        getattr(entity, "underground_area_id", None),
        int(getattr(entity, "_relocation_seq", 0)),
        int(getattr(entity, "_motion_transfer_seq", 0)),
        bool(getattr(entity, "_pending_exit_detached", False)),
    )


@dataclass
class _PhaseRecord:
    entity: object  # retained identity until the roster prune, like recovery records
    token: tuple
    half: int
    return_pos: tuple[float, float]
    return_tick: int
    pending_own_px: float = 0.0


class SeparationPhaseState:
    """Authoritative enemy-present phase registry (sim-owned, deterministic).

    Reads only authoritative entity/sim fields — never a DTO, render cache or
    presentation own/ground history. ``counters`` are observational
    diagnostics; force decisions never read them back.
    """

    __slots__ = ("records", "last_ms", "counters")

    def __init__(self):
        self.records: dict[int, _PhaseRecord] = {}
        self.last_ms: int | None = None
        self.counters: dict[str, float] = {key: 0 for key in _PHASE2_COUNTER_KEYS}

    def reset(self) -> None:
        self.records.clear()
        self.last_ms = None
        self.counters = {key: 0 for key in _PHASE2_COUNTER_KEYS}


def phase2_diagnostics(sim) -> dict:
    """Copy of the phase-2 counters; empty when phase 2 has never run."""
    state = getattr(sim, "_separation_phase2", None)
    return dict(state.counters) if state is not None else {}


def _apply_enemy_present_phase2(sim, dt: float) -> None:
    """Accepted radius/cadence/safety policy (R3fix ordinary-cap amendment).

    Ordinary aggregate force per scheduled actor opportunity is capped at the
    absolute W2 bound ``120*dt`` (R3fix: the own-travel budget term is removed
    from the force cap — budget starvation left crowd contacts unresolved and
    regressed the locked overlap/jerk/casualty measurements). The qualified
    own-travel interval accounting is retained UNCHANGED as observational
    exposure diagnostics: pending own travel is still accumulated between
    checkpoints, still invalidated by identity/transfer/relocation/recovery
    epochs, and still consumed at every scheduled opportunity with no banking
    — but the force law never reads it. A missing previous checkpoint is
    still unknown/zero in those diagnostics. The W2 exact-coincidence escape
    and bounded trapped recovery stay separate at their accepted bounds; a
    coincident neighbour never pushes a commit past the absolute cap.
    """
    import math

    state = getattr(sim, "_separation_phase2", None)
    if state is None:
        state = sim._separation_phase2 = SeparationPhaseState()
    now = int(getattr(sim, "_sim_now_ms", 0))
    if state.last_ms is not None and now < state.last_ms:
        state.reset()  # new session/clock reset: no retained budgets
    counters = state.counters
    counters["calls"] += 1

    tick = getattr(sim, "_separation_tick", 0)
    sim._separation_tick = tick + 1

    alive = []
    kinds = []
    for kind, lst in (("hero", sim.heroes), ("enemy", sim.enemies),
                      ("peasant", sim.peasants), ("guard", sim.guards)):
        for ent in lst:
            if getattr(ent, "is_alive", True):
                alive.append(ent)
                kinds.append(kind)
    for collector in collectors_for(sim):
        if getattr(collector, "is_alive", True):
            alive.append(collector)
            kinds.append("tax_collector")

    # 1) Entry checkpoints BEFORE recovery: one qualified own interval per
    #    actor is (current separation entry) - (previous separation return),
    #    same retained incarnation, committed at the immediately previous call.
    records = state.records
    active = set()
    entry_reloc = []
    for index, ent in enumerate(alive):
        token = _phase_token(ent)
        entry_reloc.append(int(getattr(ent, "_relocation_seq", 0)))
        key = id(ent)
        active.add(key)
        record = records.get(key)
        ex, ey = float(ent.x), float(ent.y)
        if record is None or record.entity is not ent:
            records[key] = _PhaseRecord(ent, token, _phase_half(ent, index),
                                        (ex, ey), tick - 1)
            counters["intervals_unknown"] += 1
        elif (record.token != token or record.return_tick != tick - 1
                or not (math.isfinite(ex) and math.isfinite(ey)
                        and math.isfinite(record.return_pos[0])
                        and math.isfinite(record.return_pos[1]))):
            record.token = token
            record.pending_own_px = 0.0  # unknown interval invalidates the budget
            counters["intervals_unknown"] += 1
            counters["budget_invalidations"] += 1
        else:
            record.pending_own_px += math.hypot(ex - record.return_pos[0],
                                                ey - record.return_pos[1])
            counters["intervals_qualified"] += 1

    # 2) Bounded trapped recovery, unchanged; a recovery within the current
    #    phase invalidates that actor's pending budget (policy epoch join).
    _recover_trapped(sim)
    for index, ent in enumerate(alive):
        if int(getattr(ent, "_relocation_seq", 0)) != entry_reloc[index]:
            records[id(ent)].pending_own_px = 0.0
            counters["recovery_invalidations"] += 1

    # 3) Scheduled-half force application (stable alternating halves).
    if len(alive) >= 2:
        from game.systems.pathfinding import blocked_tiles_for
        world = getattr(sim, "world", None)
        blocked = blocked_tiles_for(getattr(sim, "buildings", ())) if world is not None else set()
        initial_positions = [(ent.x, ent.y) for ent in alive]
        keys = [_coincidence_key(ent, index) for index, ent in enumerate(alive)]
        radius_keys = [_radius_key(kinds[index], ent) for index, ent in enumerate(alive)]
        cell = _PHASE2_CELL_PX
        grid: dict[tuple[int, int], list[int]] = {}
        for idx, ent in enumerate(alive):
            if (getattr(ent, "is_inside_building", False) or getattr(ent, "is_inside_castle", False)
                    or getattr(ent, "is_captured", False)):
                continue
            cx = int(ent.x // cell)
            cy = int(ent.y // cell)
            bucket = grid.get((cx, cy))
            if bucket is None:
                grid[(cx, cy)] = [idx]
            else:
                bucket.append(idx)

        scheduled_half = tick % 2
        abs_cap = _PHASE2_ABS_CAP_PER_SEC * dt
        for grid_key, indices in grid.items():
            kx, ky = grid_key
            neighbours: list[int] = []
            for ox in range(kx - 1, kx + 2):
                for oy in range(ky - 1, ky + 2):
                    nb = grid.get((ox, oy))
                    if nb is not None:
                        neighbours.extend(nb)

            for i in indices:
                ent = alive[i]
                record = records[id(ent)]
                if record.half != scheduled_half:
                    continue
                counters["opportunities"] += 1
                budget_px = record.pending_own_px
                record.pending_own_px = 0.0  # diagnostic consume; no banking
                counters["own_budget_px_consumed"] += budget_px
                # R3fix amendment: the committed ordinary force is bounded by
                # the absolute W2 cap alone; budget_px stays diagnostic-only.
                ordinary_cap = abs_cap
                ent_windup = bool(getattr(ent, "attack_windup_seq", 0))
                odx = ody = 0.0  # ordinary component (budget-capped)
                cdx = cdy = 0.0  # exact-coincidence escape (separate W2 exception)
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
                        push = _PAIR_FALLBACK_PX * _PHASE2_STRENGTH_PER_SEC * dt
                        cdx += ux * push
                        cdy += uy * push
                        counters["coincidence_pushes"] += 1
                        continue
                    if ent_windup or bool(getattr(other, "attack_windup_seq", 0)):
                        # Pending authoritative enemy windup skips the ordinary
                        # pair force; no hero swing/cosmetic/cooldown inference.
                        counters["attack_skip_pairs"] += 1
                        continue
                    pair_r = _pair_threshold_px(kinds[i], radius_keys[i],
                                                kinds[j], radius_keys[j])
                    dx = ex - other.x
                    dy = ey - other.y
                    d2 = dx * dx + dy * dy
                    if d2 < pair_r * pair_r and d2 > 1e-12:
                        dist = math.sqrt(d2)
                        q = 1.0 - dist / pair_r
                        if q < 0.0:
                            q = 0.0
                        elif q > 1.0:
                            q = 1.0
                        s = q * q * (3.0 - 2.0 * q)
                        magnitude = pair_r * _PHASE2_STRENGTH_PER_SEC * dt * s
                        odx += dx / dist * magnitude
                        ody += dy / dist * magnitude
                ordinary_norm = math.hypot(odx, ody)
                if ordinary_norm > 0.0:
                    if _PHASE2_OWN_BUDGET_FRACTION * budget_px <= 0.0:
                        # Diagnostic overlay only (R3fix): the pre-amendment
                        # policy budget would have suppressed this push.
                        counters["ordinary_zero_budget"] += 1
                    if ordinary_norm > ordinary_cap:
                        scale = ordinary_cap / ordinary_norm
                        odx *= scale
                        ody *= scale
                        counters["ordinary_capped"] += 1
                    else:
                        counters["ordinary_uncapped"] += 1
                else:
                    counters["ordinary_zero_request"] += 1
                counters["ordinary_applied_px"] += math.hypot(odx, ody)
                counters["coincidence_requested_px"] += math.hypot(cdx, cdy)
                dx_sum = odx + cdx
                dy_sum = ody + cdy
                if dx_sum != 0.0 or dy_sum != 0.0:
                    step = math.hypot(dx_sum, dy_sum)
                    if step > abs_cap:  # absolute W2 push bound on the commit
                        scale = abs_cap / step
                        dx_sum *= scale
                        dy_sum *= scale
                        counters["absolute_capped"] += 1
                    pushed_x, pushed_y = _legal_push(world, blocked, ent, dx_sum, dy_sum)
                    if pushed_x == 0.0 and pushed_y == 0.0:
                        counters["veto_zeroed"] += 1
                    else:
                        if (pushed_x, pushed_y) != (dx_sum, dy_sum):
                            counters["veto_slide"] += 1
                        ent.x += pushed_x
                        ent.y += pushed_y
                        counters["applied_nonzero"] += 1
                        counters["committed_px"] += math.hypot(pushed_x, pushed_y)

    # 4) Return checkpoints: the committed single source for the next interval.
    for ent in alive:
        record = records[id(ent)]
        record.token = _phase_token(ent)
        record.return_pos = (float(ent.x), float(ent.y))
        record.return_tick = tick
    for key in tuple(records):
        if key not in active:
            del records[key]
    state.last_ms = now
