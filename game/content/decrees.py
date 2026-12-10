"""WK159 item 4 — Royal Decree definitions (decision D6: Call to Arms first).

WK151 architecture, kept exactly:

* Dev flag ``KINGDOM_ROYAL_DECREES`` — DEFAULT ON (flipped after the wk159
  paired A/B evidence passed; see ``decrees_enabled``); "0" is the kill
  switch. While disabled the activate command refuses (no charge) and the AI
  view never carries a decree snapshot — byte-identical to pre-WK159.
* FROZEN SCORING SNAPSHOT: activation freezes a ``RoyalDecreeSnapshot`` from
  the def at that moment; later config/def changes never drift a live decree.
* SCORE MODIFIERS, NEVER ORDERS: the snapshot carries only additive modifiers
  consumed read-only by the defend-class scoring/gating sites in
  ``ai/behaviors/defense.py`` / ``ai/task_router.py``. It never retargets,
  never cancels commitments, and draws zero RNG.
* REAL-THREAT GATE: the modifiers apply only while a real threat exists
  (``building_threatened`` on an own building, or live enemies near the
  castle) — checked per tick by ``SimEngine.build_ai_view``.
* Duration + cooldown + cost: sim-time ms; expiry/cooldown advance ONLY in
  ``SimEngine.update`` (never during reads/rendering).

All values are sim-time milliseconds / gold.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

ROYAL_DECREES_ENV = "KINGDOM_ROYAL_DECREES"


def decrees_enabled() -> bool:
    """Dev flag gate. DEFAULT ON since the wk159 paired A/B evidence passed
    (.cursor/plans/evidence/wk159_call_to_arms_ab/ab_table.md: 4 fixed seeds,
    default AI, subprocess arms — treatment rallies 6/6 defenders in 0.4 s vs
    1.0-3.8 s first / 10.5 s-never third responder in control; farm saved on
    2/4 seeds vs 0/4). "0" remains the full kill switch: hidden UI, refused
    command, no view snapshot — byte-identical to pre-WK159."""
    return os.environ.get(ROYAL_DECREES_ENV, "1") != "0"


@dataclass(frozen=True)
class DecreeDef:
    """Static decree definition (content table entry)."""

    decree_id: str
    name: str
    cost: int
    duration_ms: int
    cooldown_ms: int
    # Defend-class score modifiers (Call to Arms): additive willingness bonus
    # for the stochastic neutral-building defense gate (clamped to 1.0 at the
    # consumption site — the RNG draw COUNT is unchanged), and additive tiles
    # on the defend threat-scan radii (castle 6 / home 5 / econ 8 / neutral 6).
    defend_willingness_bonus: float = 0.0
    defend_radius_bonus_tiles: int = 0
    player_copy: str = ""


CALL_TO_ARMS = DecreeDef(
    decree_id="call_to_arms",
    name="Call to Arms",
    cost=150,
    duration_ms=90_000,     # 90 sim-seconds of raised defend scoring
    cooldown_ms=180_000,    # 3 sim-minutes from expiry before re-proclaiming
    defend_willingness_bonus=0.35,
    defend_radius_bonus_tiles=4,
    player_copy="Rallies heroes to defend the kingdom while enemies threaten it.",
)

DECREES: dict[str, DecreeDef] = {
    CALL_TO_ARMS.decree_id: CALL_TO_ARMS,
}


@dataclass(frozen=True)
class RoyalDecreeSnapshot:
    """Frozen activation snapshot (WK151 'frozen scoring snapshot' rule).

    Built once at activation by ``SimEngine.activate_decree`` and never
    mutated; the AI view carries it read-only while the decree is active AND
    a real threat exists. All fields are primitives.
    """

    decree_id: str
    name: str
    activated_ms: int
    active_until_ms: int
    cooldown_until_ms: int
    defend_willingness_bonus: float
    defend_radius_bonus_tiles: int


def get_decree(decree_id: str) -> DecreeDef | None:
    return DECREES.get(str(decree_id or "").strip().lower())
