"""WK159 W7 "The Sovereign's Hand" — defensive UI bindings to engine seams.

The W7 engine lane (Agent 03/05) is landing command seams in
``game/engine_facades/actions.py`` + sim read-models IN PARALLEL with this UI.
Every read here therefore resolves by *name* with graceful absence:

* a missing seam never raises — the caller gets ``None`` / ``present=False``
  and renders the control disabled with a "pending" reason;
* nothing in this module mutates sim state — the only callables returned are
  the engine's own action seams, invoked from HUD click handlers.

Seam names consumed (engine lane: matching any ONE name per group is enough):

===============================  =============================================
read-model / action              names probed (in order)
===============================  =============================================
income per minute                game_state["income_per_min"],
                                 engine.get_income_per_min(),
                                 economy.income_per_min
pending (undelivered) tax stash  game_state["pending_tax_stash"],
                                 engine.get_pending_tax_stash(),
                                 economy.pending_tax_stash
                                 (local fallback: sum of building
                                 ``stored_tax_gold`` + collector carried gold)
tax stance (read)                game_state["tax_stance"],
                                 engine.get_tax_stance(),
                                 economy.tax_stance
tax stance (set)                 engine.set_tax_stance(stance),
                                 economy.set_tax_stance(stance)
castle upgrade (read)            engine.get_castle_upgrade_info(),
                                 castle.get_upgrade_info(),
                                 castle.can_upgrade()/upgrade_cost/tier
castle upgrade (action)          engine.upgrade_castle(),
                                 castle.upgrade(economy)
decree state (read)              game_state["decree_state"],
                                 engine.get_decree_state(),
                                 engine.get_call_to_arms_state()
Call to Arms (action)            engine.issue_call_to_arms(),
                                 engine.issue_decree("call_to_arms")
typed-bounty hover probe         engine.probe_typed_bounty_target(wx, wy, r),
                                 engine.get_bounty_target_info(wx, wy, r)
tax delivery event               EventBus name "tax_delivered"
                                 ({"amount", "x", "y"})
===============================  =============================================
"""

from __future__ import annotations

from typing import Any, Callable

from config import TILE_SIZE

TAX_STANCES: tuple[str, ...] = ("low", "normal", "high")
TAX_STANCE_EFFECTS: dict[str, str] = {
    "low": "Heroes keep more gold; treasury grows slowly",
    "normal": "Today's balance: 25% of hero earnings",
    "high": "Richer treasury; heroes shop less often",
}
TAX_DELIVERED_EVENT = "tax_delivered"
PENDING_REASON = "Awaiting engine support"

BOUNTY_KIND_ATTACK = "attack"
BOUNTY_KIND_DEFEND = "defend"
BOUNTY_KIND_EXPLORE = "explore"


def resolve_callable(obj: Any, names: tuple[str, ...]) -> Callable | None:
    """First callable attribute of ``obj`` matching one of ``names`` (else None)."""
    if obj is None:
        return None
    for name in names:
        fn = getattr(obj, name, None)
        if callable(fn):
            return fn
    return None


def _call_quiet(fn: Callable | None, *args) -> Any:
    """Call a seam defensively: a mid-flight seam may raise or want fewer args."""
    if fn is None:
        return None
    try:
        return fn(*args)
    except TypeError:
        try:
            return fn()
        except Exception:
            return None
    except Exception:
        return None


def _engine(game_state: dict) -> Any:
    return (game_state or {}).get("engine")


def _facade_action(game_state: dict, name: str, *args) -> Callable | None:
    """Bind a game/engine_facades/actions callable by name (engine-first).

    Preference order: a GameEngine method of that name (future wrapper), then
    the facade module function partially applied to the live engine (today's
    landed seams: try_upgrade_castle / set_tax_stance / activate_decree —
    they add the HUD failure toasts). Returns a zero-arg callable or None.
    """
    eng = _engine(game_state)
    if eng is None:
        return None
    fn = getattr(eng, name, None)
    if callable(fn):
        return (lambda _fn=fn, _a=args: _fn(*_a))
    try:
        from game.engine_facades import actions as _actions
    except Exception:
        return None
    fn = getattr(_actions, name, None)
    if not callable(fn):
        return None
    return (lambda _fn=fn, _eng=eng, _a=args: _fn(_eng, *_a))


def _economy(game_state: dict) -> Any:
    gs = game_state or {}
    eco = gs.get("economy")
    if eco is None:
        eco = getattr(_engine(gs), "economy", None)
    return eco


def _as_int(value: Any) -> int | None:
    try:
        if value is None or isinstance(value, bool):
            return None
        return int(value)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Item 6 — income legibility read-models
# ---------------------------------------------------------------------------

def read_income_per_min(game_state: dict) -> int | None:
    """Delivered treasury income per sim-minute, or None while the seam is absent."""
    gs = game_state or {}
    for key in ("income_per_min", "treasury_income_per_min"):
        value = _as_int(gs.get(key))
        if value is not None:
            return value
    fn = resolve_callable(_engine(gs), ("get_income_per_min", "get_treasury_income_per_min"))
    value = _as_int(_call_quiet(fn))
    if value is not None:
        return value
    return _as_int(getattr(_economy(gs), "income_per_min", None))


def read_pending_stash(game_state: dict) -> tuple[int | None, str]:
    """(pending undelivered tax, source) — source in {"seam", "local", "absent"}.

    The landed WK159 read-model key is ``pending_tax_gold`` (sim_engine
    get_game_state). The local fallback sums sim truth the hold-G overlay
    already renders (building ``stored_tax_gold``) plus collector
    ``carried_gold`` — read-only.
    """
    gs = game_state or {}
    for key in ("pending_tax_gold", "pending_tax_stash", "pending_stash"):
        value = _as_int(gs.get(key))
        if value is not None:
            return value, "seam"
    fn = resolve_callable(_engine(gs), ("get_pending_tax_stash", "get_pending_stash"))
    value = _as_int(_call_quiet(fn))
    if value is not None:
        return value, "seam"
    value = _as_int(getattr(_economy(gs), "pending_tax_stash", None))
    if value is not None:
        return value, "seam"

    total = 0
    found = False
    try:
        for b in gs.get("buildings") or ():
            stored = _as_int(getattr(b, "stored_tax_gold", None))
            if stored is not None:
                total += max(0, stored)
                found = True
        sim = gs.get("sim")
        for c in getattr(sim, "tax_collectors", None) or ():
            carried = _as_int(getattr(c, "carried_gold", None))
            if carried is not None:
                total += max(0, carried)
                found = True
    except Exception:
        return None, "absent"
    if found:
        return total, "local"
    return None, "absent"


# ---------------------------------------------------------------------------
# Item 5 — castle tier / tax stance
# ---------------------------------------------------------------------------

def _sim(game_state: dict) -> Any:
    gs = game_state or {}
    sim = gs.get("sim")
    if sim is None:
        sim = getattr(_engine(gs), "sim", None)
    return sim


def read_tax_stance(game_state: dict) -> dict:
    """{"current", "available", "reason", "setter", "rates"}.

    Landed WK159 contract: game_state["tax_stance"] (str) +
    game_state["tax_stance_state"] ({stance, rate, stances}); the command seam
    is sim.set_tax_stance(stance).
    """
    gs = game_state or {}
    current = gs.get("tax_stance")
    if not isinstance(current, str):
        state = gs.get("tax_stance_state")
        if isinstance(state, dict):
            current = state.get("stance")
    if not isinstance(current, str):
        fn = resolve_callable(_engine(gs), ("get_tax_stance",))
        current = _call_quiet(fn)
    if not isinstance(current, str):
        current = getattr(_economy(gs), "tax_stance", None)
    current = current.lower() if isinstance(current, str) else None
    if current not in TAX_STANCES:
        current = None

    rates: dict[str, float] = {}
    state = gs.get("tax_stance_state")
    if isinstance(state, dict) and isinstance(state.get("stances"), dict):
        try:
            rates = {str(k): float(v) for k, v in state["stances"].items()}
        except Exception:
            rates = {}

    setter = None
    if _engine(gs) is not None and resolve_callable(_sim(gs), ("set_tax_stance",)) is not None:
        # Facade adds the failure toast; it delegates to sim.set_tax_stance.
        fn = _facade_action(gs, "set_tax_stance")
        if fn is not None:
            setter = (lambda stance, _gs=gs: _facade_action(_gs, "set_tax_stance", str(stance))())
    if setter is None:
        setter = resolve_callable(_sim(gs), ("set_tax_stance",))
    if setter is None:
        setter = resolve_callable(_engine(gs), ("set_tax_stance",))
    if setter is None:
        setter = resolve_callable(_economy(gs), ("set_tax_stance",))
    available = setter is not None
    return {
        "current": current if current is not None else ("normal" if available else None),
        "available": available,
        "reason": "" if available else PENDING_REASON,
        "setter": setter,
        "rates": rates,
    }


_CASTLE_REASON_TEXT = {
    "max_tier": "Max tier reached",
    "insufficient_gold": "Not enough gold",
    "no_castle": "No castle standing",
}


def read_castle_upgrade(game_state: dict, castle: Any) -> dict:
    """Castle tier + upgrade affordance.

    Landed WK159 contract: game_state["castle_tier_state"]
    ({tier, max_tier, upgrade_cost, can_upgrade, affordable, reason, gates,
    next_gates, counts}); command seam sim.upgrade_castle().

    Returns {"tier", "max_tier", "next_cost", "can_upgrade", "reason",
    "action", "present"}. ``action`` is a zero-arg callable or None.
    """
    gs = game_state or {}
    eng = _engine(gs)
    economy = _economy(gs)

    info = gs.get("castle_tier_state")
    if not isinstance(info, dict):
        info = _call_quiet(resolve_callable(_sim(gs), ("castle_tier_state",)))
    if not isinstance(info, dict):
        info = _call_quiet(resolve_callable(eng, ("get_castle_upgrade_info",)))
    if not isinstance(info, dict):
        info = _call_quiet(resolve_callable(castle, ("get_upgrade_info",)))
    if isinstance(info, dict):
        action = _facade_action(gs, "try_upgrade_castle")
        if action is None:
            action = resolve_callable(_sim(gs), ("upgrade_castle",))
        if action is None:
            action = resolve_callable(eng, ("upgrade_castle",))
        if action is None:
            up = resolve_callable(castle, ("upgrade",))
            if up is not None:
                action = (lambda _up=up, _eco=economy: _call_quiet(_up, _eco))
        cost = _as_int(info.get("upgrade_cost"))
        if cost is None:
            cost = _as_int(info.get("cost") if "cost" in info else info.get("next_cost"))
        raw_reason = str(info.get("reason", "") or "")
        return {
            "tier": _as_int(info.get("tier")) or 1,
            "max_tier": _as_int(info.get("max_tier")),
            "next_cost": cost if (cost or 0) > 0 else None,
            "can_upgrade": bool(info.get("can_upgrade", False)),
            "reason": _CASTLE_REASON_TEXT.get(raw_reason, raw_reason),
            "action": action,
            "present": True,
        }

    tier = _as_int(getattr(castle, "tier", None))
    if tier is None:
        tier = _as_int(getattr(castle, "castle_tier", None))
    can_fn = resolve_callable(castle, ("can_upgrade",))
    up_fn = resolve_callable(castle, ("upgrade",))
    if can_fn is not None and up_fn is not None:
        cost = _as_int(getattr(castle, "upgrade_cost", None))
        can = bool(_call_quiet(can_fn))
        reason = ""
        if not can:
            reason = str(getattr(castle, "upgrade_locked_reason", "") or "Locked")
        return {
            "tier": tier or 1,
            "max_tier": None,
            "next_cost": cost,
            "can_upgrade": can,
            "reason": reason,
            "action": (lambda _up=up_fn, _eco=economy: _call_quiet(_up, _eco)),
            "present": True,
        }
    return {
        "tier": tier or 1,
        "max_tier": None,
        "next_cost": None,
        "can_upgrade": False,
        "reason": PENDING_REASON,
        "action": None,
        "present": False,
    }


# ---------------------------------------------------------------------------
# Item 4 — Call to Arms decree state
# ---------------------------------------------------------------------------

_DECREE_REASON_TEXT = {
    "disabled": "Decrees are not yet enabled",
    "unknown_decree": "Unknown decree",
    "already_active": "Already active",
    "cooldown": "On cooldown",
    "no_threat": "No active threat",
    "insufficient_gold": "Not enough gold",
}


def read_decree_state(game_state: dict) -> dict:
    """Normalized Call to Arms state.

    Landed WK159 contract: game_state["decree_state"] (sim.decree_state() —
    {enabled, known, name, player_copy, cost, duration_ms, cooldown_ms,
    active, remaining_ms, cooldown_remaining_ms, affordable, threat_present,
    can_activate, reason}); command seam sim.activate_decree("call_to_arms").

    Returns {"present", "active", "remaining_s", "cooldown_s", "duration_s",
    "cost", "available", "reason", "issue", "name", "copy"} — ``issue`` is a
    zero-arg callable or None.
    """
    gs = game_state or {}
    eng = _engine(gs)
    raw = gs.get("decree_state")
    if not isinstance(raw, dict):
        raw = _call_quiet(resolve_callable(_sim(gs), ("decree_state",)))
    if not isinstance(raw, dict):
        raw = _call_quiet(resolve_callable(eng, ("get_decree_state", "get_call_to_arms_state")))
    issue = None
    if eng is not None and resolve_callable(_sim(gs), ("activate_decree",)) is not None:
        # Facade adds the failure toasts; it delegates to sim.activate_decree.
        issue = _facade_action(gs, "activate_decree", "call_to_arms")
    if issue is None:
        issue = resolve_callable(_sim(gs), ("activate_decree",))
    if issue is None:
        issue = resolve_callable(eng, ("issue_call_to_arms",))
    if issue is None:
        fn = resolve_callable(eng, ("issue_decree",))
        if fn is not None:
            issue = (lambda _fn=fn: _call_quiet(_fn, "call_to_arms"))

    if not isinstance(raw, dict):
        return {
            "present": False, "active": False, "remaining_s": 0, "cooldown_s": 0,
            "duration_s": None, "cost": None, "available": False,
            "reason": PENDING_REASON, "issue": None, "name": "Call to Arms", "copy": "",
        }
    # Engines may nest per-decree state: {"call_to_arms": {...}}.
    if isinstance(raw.get("call_to_arms"), dict):
        raw = raw["call_to_arms"]

    def _secs(*keys: str) -> int:
        for key in keys:
            value = raw.get(key)
            number = _as_int(value)
            if number is not None:
                return max(0, number if not key.endswith("_ms") else number // 1000)
        return 0

    active = bool(raw.get("active", False))
    cooldown_s = 0 if active else _secs("cooldown_remaining_s", "cooldown_s", "cooldown_remaining_ms")
    can_activate = raw.get("can_activate", raw.get("available", False))
    available = bool(can_activate) and not active and cooldown_s <= 0
    raw_reason = raw.get("reason")
    reason = _DECREE_REASON_TEXT.get(str(raw_reason or ""), str(raw_reason or ""))
    if not available and not reason and not active:
        reason = "On cooldown" if cooldown_s > 0 else "No active threat"
    return {
        "present": True,
        "active": active,
        "remaining_s": _secs("remaining_s", "active_remaining_s", "remaining_ms"),
        "cooldown_s": cooldown_s,
        "duration_s": _as_int(raw.get("duration_s")) if raw.get("duration_s") is not None else _secs("duration_ms") or None,
        "cost": _as_int(raw.get("cost")),
        "available": available and issue is not None,
        "reason": reason,
        "issue": issue,
        "name": str(raw.get("name", "") or "Call to Arms"),
        "copy": str(raw.get("player_copy", "") or ""),
    }


# ---------------------------------------------------------------------------
# Item 2 — typed-bounty hover eligibility
# ---------------------------------------------------------------------------

def _building_at_world(buildings, world_x: float, world_y: float):
    for b in buildings or ():
        try:
            gx, gy = int(getattr(b, "grid_x")), int(getattr(b, "grid_y"))
        except Exception:
            continue
        size = getattr(b, "size", (1, 1)) or (1, 1)
        bw = max(1, int(size[0])) * TILE_SIZE
        bh = max(1, int(size[1])) * TILE_SIZE
        bx, by = gx * TILE_SIZE, gy * TILE_SIZE
        if bx <= world_x < bx + bw and by <= world_y < by + bh:
            return b
    return None


def _is_lair(b: Any) -> bool:
    # Mirrors engine_facades duck-typing (is_lair flag or a stash_gold attr).
    return bool(getattr(b, "is_lair", False)) or hasattr(b, "stash_gold")


def _is_player_building(b: Any) -> bool:
    if getattr(b, "hp", 1) <= 0:
        return False
    if getattr(b, "is_neutral", False) or getattr(b, "is_poi", False) or _is_lair(b):
        return False
    raw = getattr(b, "building_type", "")
    key = str(getattr(raw, "value", raw) or "").lower()
    return not key.endswith("_lair")


def _lair_discovered(world: Any, b: Any) -> bool:
    explicit = getattr(b, "is_discovered", None)
    if explicit is not None:
        return bool(explicit)
    vis = getattr(world, "visibility", None)
    if not isinstance(vis, list):
        return False
    size = getattr(b, "size", (1, 1)) or (1, 1)
    try:
        gx, gy = int(getattr(b, "grid_x")), int(getattr(b, "grid_y"))
        for ty in range(gy, gy + max(1, int(size[1]))):
            if ty < 0 or ty >= len(vis):
                continue
            row = vis[ty]
            for tx in range(gx, gx + max(1, int(size[0]))):
                if 0 <= tx < len(row) and int(row[tx]) != 0:  # SEEN or VISIBLE
                    return True
    except Exception:
        return False
    return False


def _type_label(raw_type: Any) -> str:
    """Human label from a building-type string OR enum ('BuildingType.CASTLE'
    / BountyType-style reprs must never leak into the HUD — WK52 lesson)."""
    key = getattr(raw_type, "value", raw_type)
    s = str(key or "").strip()
    if "." in s:
        s = s.split(".")[-1]
    return s.replace("_", " ").title() if s else ""


def _display_name(b: Any) -> str:
    return _type_label(getattr(b, "building_type", "")) or "Building"


_BOUNTY_REASON_TEXT = {
    "out_of_bounds": "Out of bounds",
    "duplicate_bounty": "Already has a bounty",
    "not_discovered": "Not discovered",
    "not_threatened": "Not threatened",
    "insufficient_gold": "Can't afford",
    "stale_target": "Target changed — re-aim",
}


def _normalize_kind(raw_kind: Any) -> str:
    kind = str(raw_kind or BOUNTY_KIND_EXPLORE)
    if kind in ("attack_lair", BOUNTY_KIND_ATTACK):
        return BOUNTY_KIND_ATTACK
    if kind in ("defend_building", BOUNTY_KIND_DEFEND):
        return BOUNTY_KIND_DEFEND
    return BOUNTY_KIND_EXPLORE


def probe_bounty_target(game_state: dict, world_x: float, world_y: float, reward: int) -> dict:
    """Pending-type preview for the armed-bounty cursor label.

    Prefers the AUTHORITATIVE engine resolver
    (sim.resolve_typed_bounty_target — landed WK159 seam) and mirrors its
    semantics in a read-only local fallback. Display only — placement is
    re-resolved engine-side (sim.place_player_bounty).

    Returns {"kind", "target_name", "target_id", "eligible", "reason",
    "hint", "cost", "source"}. ``reason`` blocks; ``hint`` is informational
    (e.g. an own-but-safe building falls through to an explore drop).
    """
    gs = game_state or {}
    armed = int(reward or 0)
    gold = _as_int(gs.get("gold"))

    fn = resolve_callable(_sim(gs), ("resolve_typed_bounty_target",))
    if fn is None:
        fn = resolve_callable(_engine(gs), ("resolve_typed_bounty_target",
                                            "probe_typed_bounty_target",
                                            "get_bounty_target_info"))
    if fn is not None:
        raw = None
        try:
            raw = fn(float(world_x), float(world_y))
        except TypeError:
            try:
                raw = fn(float(world_x), float(world_y), armed)
            except Exception:
                raw = None
        except Exception:
            raw = None
        if isinstance(raw, dict):
            kind = _normalize_kind(raw.get("kind", raw.get("type")))
            cost = _as_int(raw.get("cost"))
            if cost is None:
                cost = armed  # defend/explore are priced by the armed tier
            eligible = bool(raw.get("eligible", False))
            raw_reason = str(raw.get("reason") or "")
            reason = _BOUNTY_REASON_TEXT.get(raw_reason, raw_reason.replace("_", " ").title() if raw_reason else "")
            affordable = raw.get("affordable")
            if affordable is None:
                affordable = gold is None or gold >= cost
            if eligible and not affordable:
                eligible, reason = False, f"Can't afford (${cost})"
            name = str(raw.get("target_name") or "")
            if not name:
                name = _type_label(raw.get("target_type"))
            hint = ""
            if kind == BOUNTY_KIND_EXPLORE and raw.get("pays_full") is False:
                hint = "Visible ground — reduced payout"
            return {
                "kind": kind, "target_name": name,
                "target_id": str(raw.get("target_id", "") or ""),
                "eligible": eligible, "reason": reason, "hint": hint,
                "cost": int(cost), "source": "seam",
            }

    def _result(kind: str, name: str, eligible: bool, reason: str, *,
                cost: int, target_id: str = "", hint: str = "") -> dict:
        affordable = gold is None or gold >= cost
        if eligible and not affordable:
            eligible, reason = False, f"Can't afford (${cost})"
        return {
            "kind": kind, "target_name": name, "target_id": target_id,
            "eligible": eligible, "reason": reason, "hint": hint,
            "cost": cost, "source": "local",
        }

    # Local fallback mirrors the engine resolver's fog-honest semantics:
    # an undiscovered lair reads as plain ground (no fog leak) and an
    # own-but-safe building falls through to an explore drop with a hint.
    b = _building_at_world(gs.get("buildings"), float(world_x), float(world_y))
    if b is not None and _is_lair(b) and getattr(b, "hp", 1) > 0 and _lair_discovered(gs.get("world"), b):
        return _result(BOUNTY_KIND_ATTACK, _display_name(b), True, "",
                       cost=armed, target_id=str(getattr(b, "entity_id", "") or ""))
    if b is not None and not _is_lair(b) and _is_player_building(b):
        threatened = False
        try:
            from game.systems.building_threat import building_threatened
            threatened = building_threatened(b, gs.get("enemies") or ())
        except Exception:
            threatened = bool(getattr(b, "is_under_attack", False))
        if threatened:
            return _result(BOUNTY_KIND_DEFEND, _display_name(b), True, "",
                           cost=armed, target_id=str(getattr(b, "entity_id", "") or ""))
        return _result(BOUNTY_KIND_EXPLORE, "", True, "", cost=armed,
                       hint=f"{_display_name(b)} safe — not threatened")
    return _result(BOUNTY_KIND_EXPLORE, "", True, "", cost=armed)
