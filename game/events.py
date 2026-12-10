"""
Centralized event routing infrastructure.
"""
from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from enum import Enum
from typing import Any


class GameEventType(str, Enum):
    HERO_ATTACK = "hero_attack"
    RANGED_PROJECTILE = "ranged_projectile"
    ENEMY_KILLED = "enemy_killed"
    ENEMY_DIED = "enemy_died"
    ENEMY_ATTACK_LANDED = "enemy_attack_landed"
    HERO_ATTACK_LAIR = "hero_attack_lair"
    LAIR_CLEARED = "lair_cleared"
    CASTLE_DESTROYED = "castle_destroyed"
    BUILDING_PLACED = "building_placed"
    BUILDING_DESTROYED = "building_destroyed"
    BOUNTY_PLACED = "bounty_placed"
    BOUNTY_CLAIMED = "bounty_claimed"
    HERO_LEVEL_UP = "hero_level_up"
    HERO_DIED = "hero_died"
    # WK124-T4a: cleric heals a wounded allied hero (sim emits; VFX/audio consume).
    HERO_HEAL = "hero_heal"
    HERO_ENTERED_BUILDING = "hero_entered_building"
    HERO_EXITED_BUILDING = "hero_exited_building"
    # wk14: interior view feedback (audio; non-authoritative)
    INTERIOR_BUILDING_UNDER_ATTACK = "interior_building_under_attack"
    # wk14: remote exploration (architecture only)
    QUEST_STARTED = "quest_started"
    QUEST_COMPLETED = "quest_completed"
    QUEST_HERO_RETURNED = "quest_hero_returned"
    # WK126: Herald's Post on-map quests. QUEST_STARTED is reused for acceptance
    # (hero takes the offer); QUEST_COMPLETED for detect->pay. New lifecycle events:
    QUEST_OFFERED = "quest_offered"    # player funds + arms a quest on a giver
    QUEST_DECLINED = "quest_declined"  # LLM/hero declines at the NPC (15-min cooldown)
    QUEST_FAILED = "quest_failed"      # target gone / accepting hero died (escrow consumed)
    QUEST_CHAIN_OFFERED = "quest_chain_offered"
    QUEST_CHAIN_ACCEPTED = "quest_chain_accepted"
    QUEST_CHAIN_PHASE_STARTED = "quest_chain_phase_started"
    QUEST_CHAIN_PHASE_COMPLETED = "quest_chain_phase_completed"
    QUEST_CHAIN_COMPLETED = "quest_chain_completed"
    QUEST_CHAIN_FAILED = "quest_chain_failed"
    # WK165: stall watchdog breaches (reason-carrying; consumed by HUD lane + Playtest Lab detectors).
    QUEST_STALLED = "quest_stalled"
    QUEST_CHAIN_STALLED = "quest_chain_stalled"
    # WK139: boss encounter lifecycle and elite spawn events.
    BOSS_ENCOUNTER_STARTED = "boss_encounter_started"
    BOSS_PHASE_CHANGED = "boss_phase_changed"
    BOSS_ABILITY_TELEGRAPHED = "boss_ability_telegraphed"
    BOSS_ABILITY_RESOLVED = "boss_ability_resolved"
    BOSS_DEFEATED = "boss_defeated"
    ELITE_SPAWNED = "elite_spawned"
    # wk18: AI/LLM monitoring dev tools â€” capture prompts and responses for Dev Overlay
    LLM_PROMPT_SENT = "llm_prompt_sent"
    LLM_RESPONSE_RECEIVED = "llm_response_received"
    # wk18: AI/LLM monitoring data tap (Agent 12 emits; Agent 08 Dev Tools overlay consumes)
    LLM_REQUEST = "llm_request"
    LLM_RESPONSE = "llm_response"
    # wk37 Stage2: sim -> presentation bridge for user-facing HUD toasts
    HUD_MESSAGE = "hud_message"
    # WK161 (W9): a hero's ambient motive REALLY changed (never emitted on
    # holds). Plain-data payload: hero_id/hero, motive/from_motive, phase
    # ("moving"|"dwell"), phrase (panel text), bark (overhead text), reason,
    # partner/partner_id (paired social dwell), x/y/layer, time_ms.
    MOTIVE_CHANGED = "motive_changed"


# WK165 P2-17 (audit quest_audit_20261209): BOSS_DEFEATED killer contract.
# Canonical killer keys are ``hero_id`` / ``hero`` — the names ENEMY_KILLED
# already uses and the quest-chain defeat handlers read. The boss-encounter
# emitter's historical ``defeated_by_hero_id`` / ``defeated_by_hero_name`` keys
# are retained as aliases. ``EventBus.emit`` guarantees that whenever either
# spelling carries a non-empty value, the other is present too (single emit, no
# double-emission); empty/None values never overwrite a real one.
_BOSS_DEFEATED_KILLER_ALIASES = (
    ("defeated_by_hero_id", "hero_id"),
    ("defeated_by_hero_name", "hero"),
)

# Bounded fault-latch: silent subscriber faults stop being invisible (WK165 P2-21).
_SUBSCRIBER_FAULT_CAP = 32


def _normalize_boss_defeated_killer(event: dict) -> None:
    for legacy_key, canonical_key in _BOSS_DEFEATED_KILLER_ALIASES:
        for src, dst in ((legacy_key, canonical_key), (canonical_key, legacy_key)):
            value = event.get(src)
            if value is None or str(value) == "":
                continue
            existing = event.get(dst)
            if existing is None or str(existing) == "":
                event[dst] = str(value)


def _strict_subscriber_faults() -> bool:
    """True when a quest-critical subscriber fault must re-raise.

    WK165 P2-21: under DETERMINISTIC_SIM / tests a throwing quest/chain
    subscriber silently disabling defeat detection is a bug we want LOUD.
    ``KINGDOM_EVENT_STRICT=1`` forces strict, ``=0`` forces production swallow
    semantics (both override auto-detection). Evaluated only on the exception
    path — zero cost per event, no RNG, no clock.
    """
    override = os.getenv("KINGDOM_EVENT_STRICT", "")
    if override == "1":
        return True
    if override == "0":
        return False
    return os.getenv("DETERMINISTIC_SIM", "0") == "1" or "PYTEST_CURRENT_TEST" in os.environ


class EventBus:
    """
    Deterministic registration-order event bus.

    Subscribers are called in registration order. Callback exceptions are swallowed
    by the bus so producers do not need per-call-site try/except wrappers.

    WK165 P2-21 (bounded loudness): every swallowed subscriber exception is
    latched into ``self.subscriber_faults`` (bounded list, oldest kept) so QA and
    tests can assert "no silent faults". Subscribers registered with
    ``critical=True`` — or bound to an owner declared via
    ``mark_critical_owner`` (the engine marks the quest/chain systems) — RE-RAISE
    under DETERMINISTIC_SIM / tests instead of being swallowed. Production
    swallow semantics for render/audio subscribers are unchanged.
    """

    def __init__(self):
        self._subscribers: list[tuple[str, Callable[[dict], None]]] = []
        self._queue: list[dict] = []
        self._critical_callbacks: list[Callable[[dict], None]] = []
        self._critical_owners: list[object] = []
        self.subscriber_faults: list[dict] = []

    @staticmethod
    def _normalize_event_type(event_type: Any) -> str | None:
        if event_type is None:
            return None
        if isinstance(event_type, GameEventType):
            return event_type.value
        if isinstance(event_type, Enum):
            value = getattr(event_type, "value", None)
            if isinstance(value, str):
                return value
            if value is None:
                return None
            return str(value)
        return str(event_type)

    def subscribe(
        self,
        event_type: str | GameEventType,
        callback: Callable[[dict], None],
        *,
        critical: bool = False,
    ) -> None:
        normalized = self._normalize_event_type(event_type)
        if not normalized:
            return
        self._subscribers.append((normalized, callback))
        if critical:
            self._critical_callbacks.append(callback)

    def mark_critical_owner(self, owner: object) -> None:
        """Declare every subscriber bound to ``owner`` quest-critical (WK165 P2-21).

        Lets the engine escalate a system's subscribers — current and future —
        without that system changing its ``subscribe`` calls. Identity-based and
        idempotent; marking an owner that never subscribes is inert.
        """
        if owner is None:
            return
        if not any(existing is owner for existing in self._critical_owners):
            self._critical_owners.append(owner)

    def _is_critical_subscriber(self, callback: Callable[[dict], None]) -> bool:
        if any(existing == callback for existing in self._critical_callbacks):
            return True
        owner = getattr(callback, "__self__", None)
        if owner is None:
            return False
        return any(existing is owner for existing in self._critical_owners)

    def _record_subscriber_fault(self, event_type: Any, callback: Callable[[dict], None], exc: Exception) -> None:
        if len(self.subscriber_faults) >= _SUBSCRIBER_FAULT_CAP:
            return
        self.subscriber_faults.append(
            {
                "event_type": str(event_type),
                "subscriber": repr(callback),
                "error": f"{type(exc).__name__}: {exc}",
                "critical": self._is_critical_subscriber(callback),
            }
        )

    def emit(self, event: dict) -> None:
        if not isinstance(event, dict):
            return
        normalized = self._normalize_event_type(event.get("type"))
        if not normalized:
            return
        if event.get("type") != normalized:
            event["type"] = normalized
        # WK165 P2-17: normalize the BOSS_DEFEATED killer payload so handlers
        # reading hero_id/hero and emitters writing defeated_by_hero_id/_name
        # meet on one contract. No-op for every other event type.
        if normalized == GameEventType.BOSS_DEFEATED.value:
            _normalize_boss_defeated_killer(event)
        self._queue.append(event)

    def emit_batch(self, events: Iterable[dict] | None) -> None:
        if not events:
            return
        for event in events:
            self.emit(event)

    def flush(self) -> None:
        if not self._queue:
            return

        for event in self._queue:
            event_type = event.get("type")
            for subscribed_type, callback in self._subscribers:
                if subscribed_type == "*" or subscribed_type == event_type:
                    try:
                        callback(event)
                    except Exception as exc:
                        # Event subscribers are intentionally sandboxed in
                        # production, but never silently: the fault is latched
                        # (bounded), and a quest-critical subscriber re-raises
                        # under DETERMINISTIC_SIM / tests (WK165 P2-21). The
                        # queue is cleared before re-raising so one poisoned
                        # event cannot re-raise on every later flush.
                        self._record_subscriber_fault(event_type, callback, exc)
                        if self._is_critical_subscriber(callback) and _strict_subscriber_faults():
                            self._queue.clear()
                            raise

        self._queue.clear()
