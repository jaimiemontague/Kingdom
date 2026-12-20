"""Shared health-bar colors and visibility for both Ursina unit paths."""
from __future__ import annotations

import os


# Linear RGB for Ursina and the instanced shader. Only the width tracks HP.
FRIENDLY_HP = (0.32, 0.88, 0.66)
ENEMY_HP = (0.98, 0.20, 0.21)

_BOSS_TYPES = frozenset(("goblin_warchief", "bandit_lord", "demon_overlord", "dragon"))
_RECENT_HIT_SECONDS = 1.5


class UnitHealthBarPolicy:
    """Keep heroes/bosses readable while healthy background units stay quiet.

    The optional legacy mode is latched once for A/B captures. Damage tracking
    belongs to the renderer and is pruned with its entity state, never the sim.
    """

    def __init__(self) -> None:
        self.show_full = os.environ.get("KINGDOM_SHOW_FULL_HEALTH_BARS", "0").lower() in (
            "1", "true", "yes", "on",
        )
        self._state: dict[str, tuple[float, float]] = {}

    def visible(self, dto, now: float, selected_id: str | None = None) -> bool:
        hp = float(dto.hp)
        max_hp = float(dto.max_hp)
        if hp <= 0 or max_hp <= 0:
            return False
        if (
            self.show_full or dto.kind == "hero" or dto.entity_id == selected_id
            or (dto.kind == "enemy" and str(dto.enemy_type) in _BOSS_TYPES)
        ):
            return True
        previous = self._state.get(dto.entity_id)
        until = previous[1] if previous is not None else -1.0
        if previous is not None and hp < previous[0]:
            until = now + _RECENT_HIT_SECONDS
        if previous is None or previous[0] != hp:
            self._state[dto.entity_id] = (hp, until)
        return hp < max_hp or now < until

    def forget(self, entity_id) -> None:
        self._state.pop(entity_id, None)

    def prune(self, active_ids: set) -> None:
        for entity_id in tuple(self._state):
            if entity_id not in active_ids:
                del self._state[entity_id]
