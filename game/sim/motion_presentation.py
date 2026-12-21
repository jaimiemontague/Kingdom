"""Bounded, presentation-only history of completed simulation movement.

No gameplay reader, entity mutation (except the explicit transfer marker), event,
RNG, or clock source belongs here. A DTO read only validates retained history.

WK155 R3 (Director decision 2): ``entity._motion_transfer_seq`` — the counter
``mark_motion_transfer`` increments — is PROMOTED to an authoritative R3
physics fact: enemy-present separation phase 2 (``game.sim.separation``) reads
it sim-side to invalidate qualified own-motion intervals. Its R2
presentation-only exclusion is superseded and must not be carried into a new
determinism statement. The notification API and every call site keep their
shape, and this module itself still never reads the marker for gameplay.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from game.sim.tax_collection import collectors_for


def mark_motion_transfer(entity) -> None:
    """Notify a successful nonlocomotion boundary, independently of relocation.

    WK155 R3: the incremented ``_motion_transfer_seq`` is authoritative sim
    state (read by separation phase 2), not merely presentation metadata.
    """
    entity._motion_transfer_seq = int(getattr(entity, "_motion_transfer_seq", 0)) + 1


def _position(entity):
    return float(entity.x), float(entity.y)


def _token(entity, kind):
    return (
        kind, type(entity), getattr(entity, "hero_id", None),
        getattr(entity, "entity_id", None), getattr(entity, "hero_class", None),
        int(getattr(entity, "layer", 0)),
        bool(getattr(entity, "is_alive", True)),
        bool(getattr(entity, "is_inside_building", False)),
        bool(getattr(entity, "is_inside_castle", False)),
        bool(getattr(entity, "is_captured", False)),
        id(getattr(entity, "inside_building", None)),
        id(getattr(entity, "capture_state", None)),
        getattr(entity, "underground_area_id", None),
        int(getattr(entity, "_relocation_seq", 0)),
        int(getattr(entity, "_motion_transfer_seq", 0)),
        bool(getattr(entity, "_pending_exit_detached", False)),
    )


def _exterior(entity):
    return (bool(getattr(entity, "is_alive", True))
            and not getattr(entity, "is_inside_building", False)
            and not getattr(entity, "is_inside_castle", False)
            and not getattr(entity, "is_captured", False))


def _roster(sim):
    # Deduplicate actual objects without changing any simulation roster.
    seen = set()
    for kind, name in (("hero", "heroes"), ("enemy", "enemies"),
                       ("peasant", "peasants"), ("guard", "guards")):
        for entity in getattr(sim, name, ()):
            key = id(entity)
            if key not in seen and getattr(entity, "is_alive", True):
                seen.add(key)
                yield kind, entity
    for entity in collectors_for(sim):
        if id(entity) not in seen and getattr(entity, "is_alive", True):
            yield "tax_collector", entity


@dataclass(frozen=True)
class MotionProjection:
    own_motion_total_px: tuple[float, float] | None = None
    own_motion_samples: tuple[tuple[int, float, float], ...] = ()
    motion_epoch: int = 0
    previous_ground_sample: tuple[int, float, float] | None = None


@dataclass
class _Record:
    entity: object  # Retains identity until the next actual roster prune.
    token: tuple
    position: tuple[float, float]
    time_ms: int
    epoch: int
    completed: bool = False
    known: bool = False
    total: tuple[float, float] = (0.0, 0.0)
    samples: tuple[tuple[int, float, float], ...] = ()
    previous_ground: tuple[int, float, float] | None = None


class MotionPresentation:
    """One record per current living actor, at most three samples per record."""

    def __init__(self):
        self._records = {}
        self._starts = {}
        self._pushes = {}
        self._next_epoch = 0
        self._time_ms = None
        self._world = None
        self._active = False

    def _anchor(self, entity, kind, now, *, completed=False):
        # Completed anchors use even generations; a pure stale-history read uses
        # the intervening odd generation. The next real reset cannot collide.
        self._next_epoch += 2
        record = _Record(entity, _token(entity, kind), _position(entity), now,
                         self._next_epoch, completed=completed)
        self._records[id(entity)] = record
        return record

    def begin(self, sim):
        now = int(sim._sim_now_ms)
        if self._world is not sim.world or (self._time_ms is not None and now != self._time_ms):
            self._records.clear()
        self._world = sim.world
        self._starts.clear()
        self._pushes.clear()
        self._active = True
        active = set()
        for kind, entity in _roster(sim):
            key = id(entity)
            active.add(key)
            record = self._records.get(key)
            if (record is None or record.entity is not entity
                    or record.token != _token(entity, kind)
                    or record.position != _position(entity) or record.time_ms != now):
                record = self._anchor(entity, kind, now)
            self._starts[key] = (record, record.position, record.token, _exterior(entity))
        for key in tuple(self._records):
            if key not in active:
                del self._records[key]
        self._time_ms = now

    def separation_start(self, sim):
        if not self._active:
            return ()
        return tuple((kind, entity, _position(entity), _token(entity, kind))
                     for kind, entity in _roster(sim))

    def separation_finish(self, before):
        for kind, entity, position, token in before:
            # A recovery move changes relocation_seq. Its entire step is invalid,
            # so neither recovery nor the pushes that follow it become own motion.
            if token != _token(entity, kind):
                continue
            after = _position(entity)
            key = id(entity)
            prior = self._pushes.get(key, (0.0, 0.0))
            self._pushes[key] = (prior[0] + after[0] - position[0],
                                 prior[1] + after[1] - position[1])

    def finish(self, sim):
        if not self._active:
            return
        now = int(sim._sim_now_ms)
        active = set()
        for kind, entity in _roster(sim):
            key = id(entity)
            active.add(key)
            start = self._starts.get(key)
            position = _position(entity)
            if (start is None or start[0].entity is not entity
                    or now <= start[0].time_ms or not start[3] or not _exterior(entity)
                    or start[2] != _token(entity, kind)
                    or not all(math.isfinite(v) for v in (*start[1], *position))):
                self._anchor(entity, kind, now, completed=now > self._time_ms)
                continue
            record, prior_position, _, _ = start
            push = self._pushes.get(key, (0.0, 0.0))
            own = (position[0] - prior_position[0] - push[0],
                   position[1] - prior_position[1] - push[1])
            total = (record.total[0] + own[0], record.total[1] + own[1])
            if not all(math.isfinite(v) for v in (*own, *total)):
                self._anchor(entity, kind, now, completed=True)
                continue
            record.previous_ground = ((record.time_ms, *prior_position)
                                      if record.completed else None)
            record.total = total
            record.samples = (*record.samples[-2:], (now, *own))
            record.position = position
            record.time_ms = now
            record.completed = record.known = True
        for key in tuple(self._records):
            if key not in active:
                del self._records[key]
        self._starts.clear()
        self._pushes.clear()
        self._active = False
        self._time_ms = now

    def project(self, entity, kind, now_ms, *, world):
        """Pure read: late/paused transfers suppress stale data immediately."""
        record = self._records.get(id(entity))
        if record is None or record.entity is not entity:
            return MotionProjection(motion_epoch=self._next_epoch + 1)
        if (self._world is not world or record.token != _token(entity, kind)
                or record.position != _position(entity)
                or record.time_ms != int(now_ms) or not _exterior(entity)):
            return MotionProjection(motion_epoch=record.epoch + 1)
        return MotionProjection(record.total if record.known else None,
                                record.samples, record.epoch, record.previous_ground)
