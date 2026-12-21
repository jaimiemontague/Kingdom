"""WK120 (roadmap Move 12, faithful form): the per-hero AI decision dispatch ("task
router") extracted verbatim from BasicAI.update_hero. BasicAI keeps a 1-line delegating
wrapper; this function takes the BasicAI instance as ``ai``. Byte-faithful move — no
behavior change (WK67 digest byte-identical).

NOTE: the roadmap's competitive propose()->TaskProposal re-architecture is a separate,
behavior-affecting enhancement (it would shift the WK67 digest) and is intentionally NOT
done here — see the WK120 plan §0."""
from __future__ import annotations

from ai import lair_hunting
from ai.behaviors import bounty_pursuit, daily_life, movement, quest_offer, recovery, tactics
from ai.behaviors.llm_bridge import release_lost_destination
from ai.behaviors.targeting import release_cross_layer_target
from ai.behaviors.view_compat import as_ai_view, view_to_legacy_context
from ai.context_builder import ContextBuilder
from ai.prompt_templates import get_fallback_decision
from config import TILE_SIZE
from game.entities.hero import HeroState
from game.sim.direct_prompt_commit import (
    clear_direct_prompt_commit,
    expire_direct_prompt_commit_if_timed_out,
)
from game.sim.timebase import now_ms as sim_now_ms

# WK134: watchdog for a hung/slow provider. A pending LLM request whose answer
# has not arrived within this many sim-ms is abandoned (pending_llm_decision
# cleared) so the hero can consult again — otherwise a provider that ignores
# LLM_TIMEOUT (or a wedged worker) suppresses every future consult AND the
# quest-giver approach forever. Sim-time on purpose (deterministic under pause /
# FAST speed); generously above LLM_TIMEOUT (5s wall) and CONVERSATION_TIMEOUT
# (8s wall) even at 2x sim speed.
PENDING_LLM_DECISION_TIMEOUT_MS = 20_000

# WK161 (W9; findings-ledger item 1 — Director decision, implemented here):
# quest-chain / bounty commitment vs the castle-defense recall-from-anywhere.
# The recall below pulls EVERY hero from ANY distance whenever the castle is
# hit or has an enemy within 6 tiles — under NORMAL wave pressure that is
# nearly always, so the scout_fortress assignee was yanked home every wave
# (twice within ~4 tiles of the fortress in a 35-min soak) and the chain never
# completed. A COMMITTED hero (assignee of an active quest chain, or holding a
# live bounty commitment) now resists that generic recall unless the threat is
# real FOR IT: the castle is critical (HP < 50%), or the hero is local to the
# threatened castle (within 10 tiles — building_threatened() evaluated from the
# hero's own reach). The same rule covers the home-guild recall (5-tile
# threat, pulls from anywhere too). A committed hero that IS recalled keeps a
# resume note and goes straight back to its chain leg / bounty once the
# threat clears (wk154 resumable route + wk165 chain re-pin seams). Inert in
# the WK67 digest (no chains, no bounties): no RNG, pure reads.
_RECALL_LOCAL_TILES = 10.0
_RECALL_CRITICAL_HP_PCT = 0.5
_RECALL_RESUME_TTL_MS = 180_000
_RECALL_ANNOUNCE_GAP_MS = 15_000
# WK169 (lever 1, opening all-hands window): for the first 150 sim-s — the
# scripted 0:30 Goblin Warband plus the first table raid (fires at 2:00) — the
# commitment-resist above is INACTIVE: every hero, committed or not, answers a
# castle/home recall during the initial assault the opening was tuned against
# (wk137/wk167). A committed hero recalled in the window still gets the wk161
# resume note and returns to its bounty/chain leg once the threat clears.
# Measured (wk169 evidence): zero resists ever fired before 90 s on 40 NORMAL
# seeds, so this is a guard on the window, not a retune of it. Pure read of the
# sim clock; inert in the WK67 digest (no commitments there).
_RECALL_RESIST_OPENING_GRACE_MS = 150_000


def _recall_commitment(hero, view, now_ms: int) -> dict | None:
    """The live commitment a recall would interrupt, or None (pure read)."""
    from ai.quest_chain_context import assigned_active_chain

    chain = assigned_active_chain(hero, getattr(view, "quest_chains", ()) or ())
    if chain is not None:
        return {
            "kind": "chain",
            "chain_id": str(chain.get("chain_id", "") or ""),
            "name": str(chain.get("name", "") or chain.get("chain_type", "") or "quest chain"),
        }
    if bounty_pursuit.bounty_commitment_active(hero, view, now_ms=now_ms):
        return {"kind": "bounty", "target": dict(hero.target), "name": "bounty"}
    # WK170b: a tracking/marching/assaulting natural lair-hunt member obeys the
    # same contract (pure read; None for every hero that never joined a hunt).
    return lair_hunting.recall_commitment(hero)


def _commitment_resists_recall(hero, building, *, now_ms: int) -> bool:
    """True when the threat is NOT real for this committed hero.

    WK169: always False inside the opening all-hands window (see
    _RECALL_RESIST_OPENING_GRACE_MS) so the gate and the resume check agree.
    """
    if int(now_ms) < _RECALL_RESIST_OPENING_GRACE_MS:
        return False
    try:
        hp_pct = float(getattr(building, "hp", 1) or 0) / max(1.0, float(getattr(building, "max_hp", 1) or 1))
    except (TypeError, ValueError):
        hp_pct = 1.0
    if hp_pct < _RECALL_CRITICAL_HP_PCT:
        return False
    return hero.distance_to(building.center_x, building.center_y) > TILE_SIZE * _RECALL_LOCAL_TILES


def _recall_gate(ai, hero, view, building, now_ms: int, *, recall_kind: str) -> bool:
    """WK161: True iff ``hero`` RESISTS this recall (caller skips the defend).

    When the hero is recalled despite a commitment, a resume note is stored
    so the commitment picks up again after the threat clears.
    """
    commitment = _recall_commitment(hero, view, now_ms)
    if commitment is None:
        return False
    if _commitment_resists_recall(hero, building, now_ms=now_ms):
        last = int(getattr(hero, "_recall_resist_announced_ms", -_RECALL_ANNOUNCE_GAP_MS) or 0)
        if now_ms - last >= _RECALL_ANNOUNCE_GAP_MS:
            hero._recall_resist_announced_ms = int(now_ms)
            hero._recall_resist_count = int(getattr(hero, "_recall_resist_count", 0) or 0) + 1
            what = {"chain": "the quest", "lair_hunt": "the hunt"}.get(commitment["kind"], "the bounty")
            ai.record_decision(
                hero,
                action="resist_recall",
                reason=f"Pressing on with {commitment['name']}: the {recall_kind} can hold without me",
                intent=getattr(hero, "intent", "idle") or "idle",
                inputs_summary={"recall": recall_kind, "commitment": commitment["kind"]},
                source="system",
            )
            from ai.behaviors import daily_life

            daily_life.announce_commitment(
                view, hero, now_ms=now_ms, motive="resist_recall",
                phrase=f"Pressing on with {commitment['name']}",
                bark=f"{what.capitalize()} can't wait!",
                reason=f"resist_{recall_kind}_recall",
            )
        return True
    if getattr(hero, "_recall_resume", None) is None:
        note = dict(commitment)
        note["at_ms"] = int(now_ms)
        note["recall"] = recall_kind
        hero._recall_resume = note
    return False


def _chain_assignee_defers_need(hero, view, anchor) -> bool:
    """WK161 (same Director rule, need-recalls): an active-chain assignee at
    >= 50% HP that is far (> 10 tiles) from ``anchor`` (the food stand / home it
    would walk back to) defers the generic meal / rest-after-a-scratch trip —
    soak evidence: the 60 s hunger redirect and the 10-damage rest trip pulled
    the scout_fortress assignee 120 tiles home from 2 tiles short of the
    fortress. Survival is untouched (below 50% HP the normal cycle runs; the
    chain's own survival gate forces retreat_to_heal). Pure read, no RNG.
    """
    if anchor is None:
        return False
    if float(getattr(hero, "health_percent", 1.0) or 1.0) < _RECALL_CRITICAL_HP_PCT:
        return False
    try:
        far = hero.distance_to(anchor.center_x, anchor.center_y) > TILE_SIZE * _RECALL_LOCAL_TILES
    except (AttributeError, TypeError):
        return False
    if not far:
        return False
    from ai.quest_chain_context import assigned_active_chain

    return assigned_active_chain(hero, getattr(view, "quest_chains", ()) or ()) is not None


_CHAIN_CONTINUE_RETRY_MS = 1_000
# On-axis staging distance beyond the footprint face (tiles) + final-approach window.
_CHAIN_STAGE_TILES = 3.5
_CHAIN_FINAL_APPROACH_MS = 8_000


def _footprint_containing(buildings, point):
    """The live building whose blocked footprint contains ``point`` (or None)."""
    tx = int(float(point[0]) // TILE_SIZE)
    ty = int(float(point[1]) // TILE_SIZE)
    for building in buildings or ():
        size = getattr(building, "size", None)
        gx = getattr(building, "grid_x", None)
        gy = getattr(building, "grid_y", None)
        if not size or gx is None or gy is None:
            continue
        if gx <= tx < gx + int(size[0]) and gy <= ty < gy + int(size[1]):
            return building
    return None


def _stage_chain_leg_approach(hero, view, now_ms: int) -> None:
    """WK161: reach a chain goal that sits INSIDE a blocked footprint.

    Chain phases complete when the assignee is within 2 tiles of the goal
    (quest_chain._TARGET_REACH_RADIUS_PX). A goal at the center of a 3x3 lair
    is only reachable through a FACE whose middle tile is walkable: a diagonal
    approach pins the hero on a corner at ~2.01-2.16 tiles (measured), stuck
    recovery then resets it to a patrol back to its zone near the castle — the
    second half of the scout_fortress yo-yo. Outside a usable face band the
    leg is staged 3.5 tiles out on the nearest usable face axis; on arrival
    there the re-pinned leg gets an 8 s final-approach window (no re-staging)
    and the straight approach meets the face (measured 1.50-1.64 tiles).
    Only rewrites ``target_position`` of a chain leg; no RNG; inert without a
    chain leg (WK67 digest has none).
    """
    if hero.state != HeroState.MOVING:
        return
    task = getattr(hero, "target", None)
    if not isinstance(task, dict) or not task.get("quest_chain_id"):
        return
    tp = getattr(hero, "target_position", None)
    if not tp:
        return
    if task.get("approach_target") is not None:
        return  # staged: hold the waypoint until arrival (no S<->goal flapping)
    goal = (float(tp[0]), float(tp[1]))
    note = getattr(hero, "_chain_stage_note", None)
    if note is not None and note[0] == goal:
        if now_ms < int(note[2]):
            return  # final approach in progress
        if hero.distance_to(*note[1]) <= TILE_SIZE * 2.0:
            hero._chain_stage_note = (goal, note[1], int(now_ms) + _CHAIN_FINAL_APPROACH_MS)
            return
    building = _footprint_containing(view.buildings, goal)
    if building is None:
        return
    from game.sim.placement import is_legal_point, is_legal_tile
    from game.systems.pathfinding import blocked_tiles_for

    blocked = blocked_tiles_for(view.buildings)
    world = view.world
    gx0, gy0 = int(building.grid_x), int(building.grid_y)
    w, h = int(building.size[0]), int(building.size[1])
    half_w = float(w) * TILE_SIZE / 2.0
    half_h = float(h) * TILE_SIZE / 2.0
    gx, gy = goal
    dx = float(hero.x) - gx
    dy = float(hero.y) - gy
    # Faces: (axis_x, axis_y, middle tile just outside the footprint).
    faces = (
        (-1.0, 0.0, (gx0 - 1, gy0 + h // 2)),
        (1.0, 0.0, (gx0 + w, gy0 + h // 2)),
        (0.0, -1.0, (gx0 + w // 2, gy0 - 1)),
        (0.0, 1.0, (gx0 + w // 2, gy0 + h)),
    )
    usable = []
    for ax, ay, tile in faces:
        if world is not None and not is_legal_tile(world, blocked, tile):
            continue
        in_band = (ax and abs(dy) <= half_h and ax * dx >= half_w) or (ay and abs(dx) <= half_w and ay * dy >= half_h)
        if in_band:
            return  # the straight approach from here meets a walkable face
        reach = (half_w if ax else half_h) + _CHAIN_STAGE_TILES * TILE_SIZE
        stage = (gx + ax * reach, gy + ay * reach)
        if world is not None and not is_legal_point(world, blocked, stage):
            continue
        usable.append((hero.distance_to(*stage), stage))
    if not usable:
        return  # no walkable face within reach: leave the leg as published
    usable.sort(key=lambda row: (row[0], row[1]))
    stage = usable[0][1]
    task["approach_target"] = (gx, gy)
    hero._chain_stage_note = (goal, stage, 0)
    if tuple(tp) != stage:
        hero.set_target_position(*stage)


def _maybe_continue_chain_leg(ai, hero, view, now_ms: int) -> bool:
    """WK161: an IDLE, healthy, supplied chain assignee goes straight back to
    its leg (the wk165 deterministic rail, applied without waiting out the
    8 s decision-moment cooldown — those idle windows let patrol-zone /
    ambient / meal steps walk the assignee back toward the castle). Resupply
    (no potions) and survival (< 50% HP) still go through the QUEST_CHAIN
    moment. Throttled per hero; inert without an assigned active chain.
    """
    if getattr(hero, "is_inside_building", False):
        return False
    if hero.state != HeroState.IDLE:
        # A generic patrol fallback (idle zone patrol / stuck-recovery reset)
        # walks an assignee back toward the castle; the leg pre-empts it.
        task = getattr(hero, "target", None)
        if not (hero.state == HeroState.MOVING and isinstance(task, dict) and task.get("type") == "patrol"):
            return False
    if float(getattr(hero, "health_percent", 1.0) or 1.0) < _RECALL_CRITICAL_HP_PCT:
        return False
    if int(getattr(hero, "potions", 0) or 0) <= 0:
        return False
    if now_ms < int(getattr(hero, "_chain_continue_after_ms", 0) or 0):
        return False
    from ai.quest_chain_context import assigned_active_chain

    chain = assigned_active_chain(hero, getattr(view, "quest_chains", ()) or ())
    if chain is None:
        return False
    hero._chain_continue_after_ms = int(now_ms + _CHAIN_CONTINUE_RETRY_MS)
    from ai.behaviors.llm_bridge import _quest_chain_move_to_phase

    if not _quest_chain_move_to_phase(ai, hero, chain):
        return False
    ai.record_decision(
        hero,
        action="continue_phase",
        reason=f"Back on the trail: {chain.get('name', '') or 'quest chain'}",
        intent="pursuing_quest_chain",
        inputs_summary={"chain_id": str(chain.get("chain_id", "") or "")},
        source="system",
    )
    return True


def _defer_new_meal_for_chain(ai, hero, view) -> bool:
    """WK161: True when a NEW hunger meal trip should wait (chain assignee far
    from the nearest food stand). An in-progress buy_meal trip always runs."""
    if not getattr(hero, "hunger_urgent", False):
        return False
    target = getattr(hero, "target", None)
    if isinstance(target, dict) and target.get("type") == "buy_meal":
        return False
    stand = ai.hunger_behavior.find_nearest_food_stand(hero, view.buildings)
    # WK170b: same rule for a tracking/marching/assaulting lair-hunt member (pure read).
    return _chain_assignee_defers_need(hero, view, stand) or lair_hunting.member_defers_need(hero, stand)


def _maybe_resume_after_recall(ai, hero, view, now_ms: int) -> bool:
    """WK161: a recalled committed hero returns to its commitment once safe."""
    note = getattr(hero, "_recall_resume", None)
    if not note:
        return False
    if now_ms - int(note.get("at_ms", 0) or 0) > _RECALL_RESUME_TTL_MS:
        hero._recall_resume = None
        return False
    if hero.state not in (HeroState.IDLE, HeroState.MOVING) or getattr(hero, "is_inside_building", False):
        return False
    # Only once the recalling threat has actually cleared (else the resume and
    # the recall would alternate tick by tick).
    castle = view.castle
    if castle is not None and (
        getattr(castle, "is_under_attack", False) or ai.defense_behavior.building_threatened(view, castle, 6)
    ):
        if _commitment_resists_recall(hero, castle, now_ms=now_ms) is False:
            return False
    home = getattr(hero, "home_building", None)
    if note.get("recall") == "home" and home is not None and ai.defense_behavior.building_threatened(view, home, 5):
        if _commitment_resists_recall(hero, home, now_ms=now_ms) is False:
            return False
    tgt = getattr(hero, "target", None)
    if isinstance(tgt, dict):
        # Recall artifacts: the castle rally task, or the hero's own chain leg /
        # bounty dict whose destination a home-defense walk redirected.
        ttype = tgt.get("type")
        artifact = (
            ttype == "defend_castle"
            or (note.get("kind") == "chain" and "quest_chain_id" in tgt)
            or (note.get("kind") == "bounty" and ttype == "bounty")
        )
        if not artifact:
            # The hero has since taken a different task; the recall is over.
            hero._recall_resume = None
            return False
    elif tgt is not None and bool(getattr(tgt, "is_alive", False)):
        return False  # still engaged with a live defense target
    if note.get("kind") == "chain":
        from ai.behaviors.llm_bridge import _quest_chain_move_to_phase
        from ai.quest_chain_context import assigned_active_chain

        chain = assigned_active_chain(hero, getattr(view, "quest_chains", ()) or ())
        if chain is None or str(chain.get("chain_id", "") or "") != str(note.get("chain_id", "") or ""):
            hero._recall_resume = None
            return False
        if float(getattr(hero, "health_percent", 1.0) or 1.0) < 0.5:
            return False  # heal first (rest/retreat cycle); resume stays pending
        if not _quest_chain_move_to_phase(ai, hero, chain):
            hero._recall_resume = None
            return False
        hero._recall_resume = None
        hero._recall_resumed_count = int(getattr(hero, "_recall_resumed_count", 0) or 0) + 1
        ai.record_decision(
            hero,
            action="resume_chain",
            reason=f"Threat cleared; back to {note.get('name', 'the quest')}",
            intent="pursuing_quest_chain",
            inputs_summary={"chain_id": str(note.get("chain_id", "") or "")},
            source="system",
        )
        return True
    saved = note.get("target")
    hero._recall_resume = None
    if not isinstance(saved, dict):
        return False
    previous = hero.target
    hero.target = dict(saved)
    if ai.bounty_behavior.resume_committed_bounty(ai, hero, view):
        hero._recall_resumed_count = int(getattr(hero, "_recall_resumed_count", 0) or 0) + 1
        ai.record_decision(
            hero,
            action="resume_bounty",
            reason="Threat cleared; back to the bounty",
            intent="pursuing_bounty",
            inputs_summary={"bounty_id": saved.get("bounty_id")},
            source="system",
        )
        return True
    hero.target = previous
    return False


def _deliver_pending_llm_reply(ai, hero, view) -> None:
    """Apply an arrived async LLM reply (or run the WK134 stale-request watchdog).

    Shared by the normal consult path and the WK174 regroup-reflex early return,
    so a strategic reply (e.g. a health ``retreat``) still lands while the reflex
    owns the hero; llm_bridge defers non-survival replies during a regroup.
    """
    if not (hero.pending_llm_decision and ai.llm_brain):
        return
    decision = ai.llm_brain.get_decision(hero.name)
    if decision:
        context = ContextBuilder.build_hero_context(hero, view_to_legacy_context(view))
        src = decision.get("decision_source") or (
            "mock" if getattr(ai.llm_brain, "provider_name", None) == "mock" else "llm"
        )
        ai.llm_bridge_behavior.apply_llm_decision(
            ai, hero, decision, view, source=src, context=context
        )
        hero.pending_llm_decision = False
    else:
        # WK134 watchdog: never let a hung provider wedge this hero —
        # pending_llm_decision must ALWAYS clear (see constant above).
        last = int(getattr(hero, "last_llm_decision_time", 0) or 0)
        if sim_now_ms() - last > PENDING_LLM_DECISION_TIMEOUT_MS:
            hero.pending_llm_decision = False
            hero._llm_request_stamp = None
            ai._debug_log(
                f"{hero.name} -> abandoned stale LLM request (> "
                f"{PENDING_LLM_DECISION_TIMEOUT_MS}ms, provider slow/hung)",
                throttle_key=f"{hero.name}_llm_pending_timeout",
            )


def _routine_patrol(hero) -> bool:
    """Only a provisional outing can give way to a pending choice."""
    task = hero.target
    if not isinstance(task, dict) or task.get("type") not in ("patrol", "explore_frontier"):
        return False
    # These primitives also carry Herald expeditions and protected journeys.
    accepted = getattr(hero, "_accepted_quest_trip", None)
    if accepted and task is accepted[1]:
        return False
    return len(task) == 1 and hero.intent != "returning_to_safety"


def update_hero(ai, hero, dt: float, view) -> None:
    """Update AI for a single hero."""
    # WK67 Move 5: the sim drives this with an AiGameView. A few callers/tests
    # may still pass the legacy game_state dict; normalize to the view surface.
    view = as_ai_view(view)
    movement.release_invalid_ambient_defense_target(hero, view)
    release_lost_destination(hero, view)
    # Defense can return before state dispatch, so invalidate impossible live
    # pursuits before any priority/commitment gate or intent derivation.
    if not getattr(hero, "is_captured", False) and hero.state != HeroState.CAPTURED:
        release_cross_layer_target(hero)
    # Keep intent non-empty even if we make no decision this tick.
    ai.refresh_intent(hero, view)
    expire_direct_prompt_commit_if_timed_out(hero)

    if getattr(hero, "is_captured", False) or hero.state == HeroState.CAPTURED:
        hero.pending_llm_decision = False
        return

    # WK2 Build A: stuck detection + deterministic recovery.
    ai.stuck_recovery_behavior._update_stuck_and_recover(ai, hero, view)

    # A local alarm used to re-engage a retreating hero on the very next tick.
    if recovery.try_emergency_retreat(ai, hero, dt, view):
        if tactics.is_regrouping(hero):
            tactics.tick(ai, hero, view, int(sim_now_ms()))  # close the interrupted rally
        return

    # WK174: regroup reflex (ai/behaviors/tactics.py). Runs BEFORE every engage
    # tier: a hero whose fight is hopeless alone falls back to allies / a defended
    # building instead of charging, and re-engages once the odds turn. Last stands
    # (threatened Castle nearby, nowhere better, cornered) fall through so the
    # castle tier below still defends. Lair-hunt members are left to their hunt.
    # DIGEST RAIL: tactics.tick's first statement is a sim-clock gate (10 s), so
    # the WK67 300-tick scenario is byte-identical (no read, write, or roll).
    if tactics.tick(ai, hero, view, int(sim_now_ms())):
        _deliver_pending_llm_reply(ai, hero, view)
        return

    # WK15: Castle under attack — urgent priority: drop everything (including popping out) and defend.
    # WK161: committed heroes far from a non-critical castle resist (see _recall_gate).
    castle = view.castle
    if (
        castle
        and getattr(castle, "is_under_attack", False)
        and not _recall_gate(ai, hero, view, castle, int(sim_now_ms()), recall_kind="castle")
    ):
        clear_direct_prompt_commit(hero)
        if getattr(hero, "is_inside_building", False):
            hero.pop_out_of_building()
            setattr(hero, "pending_task", None)
            setattr(hero, "pending_task_building", None)
        ai.defense_behavior.defend_castle(ai, hero, view, castle)
        return

    # WK11: Finalize deferred task when hero just left a building (pending_task set, not inside).
    if not hero.is_inside_building:
        pending = getattr(hero, "pending_task", None)
        pending_building = getattr(hero, "pending_task_building", None)
        if pending and pending_building:
            ai._finalize_deferred_task(hero, view)
            return

    # Handle resting state first (doesn't need LLM).
    if hero.state == HeroState.RESTING:
        if bounty_pursuit.bounty_commitment_active(hero, view, now_ms=sim_now_ms()):
            if ai.bounty_behavior.resume_committed_bounty(ai, hero, view):
                return
        ai.handle_resting(hero, dt, view)
        return

    if hero.is_inside_building and daily_life.hold_indoor_visit(ai, hero, view):
        return

    # Priority: defend castle when actually threatened (unless already fighting).
    # WK127-T1: was `castle.is_damaged or is_under_attack` — a merely-chipped
    # castle with no enemies near must NOT hijack every hero, forever.
    # building_threatened checks is_under_attack first, then enemies within
    # 6 tiles — one tile wider than the home-guild gate (5) because the castle
    # is the kingdom anchor and defend_castle pulls heroes from anywhere.
    castle = view.castle
    if (
        castle
        and ai.defense_behavior.building_threatened(view, castle, 6)
        and hero.state != HeroState.FIGHTING
        and not _recall_gate(ai, hero, view, castle, int(sim_now_ms()), recall_kind="castle")
    ):
        clear_direct_prompt_commit(hero)
        ai.defense_behavior.defend_castle(ai, hero, view, castle)
        return

    # WK161: a committed hero that WAS recalled resumes its chain leg / bounty
    # as soon as the threat has cleared (inert unless a resume note exists).
    if _maybe_resume_after_recall(ai, hero, view, int(sim_now_ms())):
        return
    if _maybe_continue_chain_leg(ai, hero, view, int(sim_now_ms())):
        return
    _stage_chain_leg_approach(hero, view, int(sim_now_ms()))

    if getattr(view, "wall_attackers", ()) and ai.defense_behavior.answer_wall_alarm(hero, view):
        return

    # WK15: Warriors prioritize defending economic buildings (farm, food_stand) under attack.
    if hero.state != HeroState.FIGHTING and getattr(hero, "hero_class", "") == "warrior":
        if ai.defense_behavior.defend_economic_building_warrior(ai, hero, view):
            return

    # WK124-T4b: Clerics seek and support wounded/fighting allies. Returns False
    # (no takeover, no state change) when no ally needs support, so the cleric
    # falls through to her default behavior. This is inert in the WK67 digest
    # scenario (nobody wounded, no combat) → digest byte-identical. Class-gated.
    if hero.state != HeroState.FIGHTING and getattr(hero, "hero_class", "") == "cleric":
        if ai.support_behavior.cleric_seek_and_support(ai, hero, view):
            return

    # Priority: defend home building when actually threatened.
    # WK127-T1: was `is_damaged` (any missing HP, forever) — with repairs
    # stalled that pinned heroes IDLE at their guild permanently. 5 tiles =
    # the radius defend_home_building already scans for its target.
    if (
        hero.home_building
        and ai.defense_behavior.building_threatened(view, hero.home_building, 5)
        and hero.state != HeroState.FIGHTING
        and not _recall_gate(ai, hero, view, hero.home_building, int(sim_now_ms()), recall_kind="home")
    ):
        ai.defense_behavior.defend_home_building(ai, hero, view)
        return

    # Priority: defend nearby neutral buildings if under attack.
    if hero.state != HeroState.FIGHTING:
        if ai.defense_behavior.defend_neutral_building_if_visible(ai, hero, view):
            return

    # WK61-R12: hunger meals for all non-retreating heroes (including FIGHTING when HP > critical).
    # WK161: a far-afield chain assignee defers a NEW meal trip (never an
    # in-progress one) — see _chain_assignee_defers_need.
    if hero.state not in (HeroState.RETREATING, HeroState.DEAD) and not _defer_new_meal_for_chain(ai, hero, view):
        if ai.hunger_behavior.tick_meal_hunger(ai, hero, view):
            target = getattr(hero, "target", None)
            if isinstance(target, dict) and target.get("type") == "buy_meal":
                return

    # Healthy heroes with a live bounty commitment should keep that promise
    # before any passive rest/home handling can steal the tick.
    if hero.state == HeroState.IDLE:
        if bounty_pursuit.bounty_commitment_active(hero, view, now_ms=sim_now_ms()):
            if ai.bounty_behavior.resume_committed_bounty(ai, hero, view):
                return

    # WK170b: natural lair-hunting drive (background layer — every defense /
    # survival / meal / bounty tier above has already claimed the hero if it
    # wanted to; quests/bounties/chains are never poached). DIGEST RAIL: the
    # first statement of lair_hunting.tick is a sim-clock gate (2:00), so the
    # WK67 300-tick scenario is byte-identical (no read, write, or roll).
    if lair_hunting.tick(ai, hero, view, int(sim_now_ms())):
        return

    from ai.hero_plans import pursue_plan

    if pursue_plan(ai, hero, view, int(sim_now_ms())):
        return

    # Check if hero should go home to rest (priority check, only if home is safe).
    # WK161: a far-afield chain assignee above 50% HP does not walk home for a scratch.
    if (
        hero.state == HeroState.IDLE
        and hero.should_go_home_to_rest()
        and not _chain_assignee_defers_need(hero, view, hero.home_building)
    ):
        if hero.can_rest_at_home():
            if ai.bounty_behavior.resume_committed_bounty(ai, hero, view):
                return
            # Bugfix v1.3.4: don't route to Inn/home to rest if enemies are nearby
            # and the hero isn't critically low HP. Let the state machine engage instead.
            enemies = view.enemies
            combat_guard_radius = TILE_SIZE * 5  # ~5 tiles / 160px
            enemies_nearby = any(
                getattr(e, "is_alive", False) and hero.distance_to(e.x, e.y) <= combat_guard_radius
                for e in enemies
            )
            if enemies_nearby and hero.health_percent > 0.25:
                ai._debug_log(
                    f"{hero.name} -> skipping rest (enemies nearby, hp={hero.health_percent:.0%})",
                    throttle_key=f"{hero.name}_skip_rest_enemy",
                )
            else:
                ai.send_home_to_rest(hero, view)
                return

    # Do not start another consult while walking. The ordinary idle handler
    # starts a patrol on the very tick we ask, so keep collecting that reply
    # during routine travel without making the hero stand still.
    if not ai._is_committed_destination(hero):
        # Check if we need an LLM decision.
        if ai.llm_bridge_behavior.should_consult_llm(ai, hero, view):
            # If no LLM brain is wired, still choose via deterministic fallback so
            # the no-LLM path produces stable intent/decision logging.
            if ai.llm_brain:
                ai.llm_bridge_behavior.request_llm_decision(ai, hero, view)
            else:
                context = ContextBuilder.build_hero_context(hero, view_to_legacy_context(view))
                decision = get_fallback_decision(context)
                # WK161: the fallback ranks hunger above the chain, so a far-
                # afield assignee was sent 120 tiles home for a meal from the
                # fortress gate. Same deferral as the hunger tier above.
                if not (
                    str(decision.get("action", "") or "") == "seek_meal"
                    and _defer_new_meal_for_chain(ai, hero, view)
                ):
                    ai.llm_bridge_behavior.apply_llm_decision(
                        ai,
                        hero,
                        decision,
                        view,
                        source="fallback",
                        context=context,
                    )

        # Handle LLM decision response.
        _deliver_pending_llm_reply(ai, hero, view)
    elif hero.pending_llm_decision:
        if _routine_patrol(hero):
            _deliver_pending_llm_reply(ai, hero, view)
        else:
            hero.pending_llm_decision = False
            hero._llm_request_stamp = None

    # State machine behavior.
    if hero.state == HeroState.IDLE:
        ai.handle_idle(hero, view)
    elif hero.state == HeroState.MOVING:
        ai.handle_moving(hero, view)
    elif hero.state == HeroState.FIGHTING:
        ai.handle_fighting(hero, view)
    elif hero.state == HeroState.RETREATING:
        ai.handle_retreating(hero, view)
    elif hero.state == HeroState.SHOPPING:
        ai.handle_shopping(hero, view)

    # WK126-T5: LOWEST-priority tier — occasional walk to an open quest-giver.
    # Runs AFTER the state dispatch so every higher tier (survival, defense,
    # hunger, rest, bounty, shopping, enemy engage, drink, POI) has already
    # claimed the hero if it wanted to; it may only preempt the terminal
    # patrol/idle wander (enforced inside via the preemptible-target guard).
    # DIGEST RAIL: the function's FIRST guard is `if not view.quest_givers:
    # return False` — no RNG draw, no sim-time read, no hero mutation when no
    # givers exist, so the WK67 digest scenario is byte-identical.
    quest_offer.maybe_approach_quest_giver(ai, hero, view)
