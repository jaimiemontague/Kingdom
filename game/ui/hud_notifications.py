"""Bounded, presentation-only lifecycle notifications for every hero and quest.

WK166 (audit #9 / UX gap 8): quest/chain banners now queue in a DEDICATED lane
that renders independently of the wave toast (see hud_toasts.render_wave_toast),
failures/STALLED banners never age out unseen (they persist in the queue until
they have been displayed for their full duration), and the failure/stall copy is
reason-specific (incl. the wk165 reasons hero_captured / target_missing /
captured_target_missing / expired / abandoned). ``quest_chain_stalled`` is
subscribed by event-name string so the lane lights up when wk165's
QUEST_CHAIN_STALLED event lands — absent today, harmless.
"""

from __future__ import annotations

import pygame

from game.ui import hud_messages


EVENTS = (
    "hero_died", "hero_level_up", "quest_offered", "quest_started",
    "quest_completed", "quest_failed", "quest_declined", "quest_hero_returned",
    "quest_chain_offered", "quest_chain_accepted", "quest_chain_phase_started",
    "quest_chain_phase_completed", "quest_chain_completed", "quest_chain_failed",
    # wk165 lands this event name in parallel; subscribing by string is inert
    # until the sim starts emitting it.
    "quest_chain_stalled", "quest_stalled",
    "boss_defeated",
)
QUEST_NAMES = {
    "raid_lair": "Raid the Lair", "slay_enemy_type": "Hunt Monsters",
    "find_poi": "Find a Landmark", "explore_far": "Explore the Wilds",
}
FAILURE_REASONS = {
    "hero_died": "hero fell", "hero_lost": "hero lost", "hero_missing": "hero missing",
    "hero_captured": "the hero was captured",
    "giver_destroyed": "Herald's Post destroyed", "target_gone": "target no longer available",
    "target_cleared": "target already cleared", "target_cleared_by_others": "target cleared by others",
    "timeout": "time ran out", "expired": "the offer expired", "target_lost": "target lost",
    "target_missing": "the target is missing",
    "captured_target_missing": "the captive could not be found",
    "abandoned": "abandoned by royal decree",
}
STALL_REASONS = {
    "no_hero": "no hero has taken it up", "no_hero_assigned": "no hero has taken it up",
    "hero_distracted": "the hero is off-task", "hero_captured": "the hero was captured",
    "target_unreachable": "the target cannot be reached",
    "target_missing": "the target is missing", "no_progress": "no progress is being made",
    "quest_timeout": "no progress for too long",
}
# Chains spawned from combat (rescue/revenge) do not come from the Herald's Post;
# their offered copy names where they actually originate (audit P1 #10).
_COMBAT_SPAWNED_CHAIN_TYPES = ("blackbanner_rescue", "blackbanner_revenge")
FAILURE_BANNER_MS = 8000


def bind_event_bus(hud, bus) -> None:
    if bus is None or getattr(hud, "_lifecycle_event_bus", None) is bus:
        return
    hud._lifecycle_event_bus = bus
    hud._lifecycle_queue = []
    hud._lifecycle_current = None
    hud._quest_notice_context = {}
    hud._notice_hero_names = {}
    for event_type in EVENTS:
        # A prior match's event bus must not mutate a reused HUD after restart.
        bus.subscribe(event_type, lambda event, bound=bus: (
            on_event(hud, event) if hud._lifecycle_event_bus is bound else None
        ))


def _hero_name(hud, event: dict, context: dict) -> str:
    hero = event.get("hero")
    name = event.get("hero_name") or (hero if isinstance(hero, str) else getattr(hero, "name", ""))
    hero_id = str(event.get("hero_id") or event.get("assigned_hero_id") or context.get("hero_id") or "")
    if name and hero_id:
        hud._notice_hero_names[hero_id] = str(name)
        if len(hud._notice_hero_names) > 128:
            hud._notice_hero_names.pop(next(iter(hud._notice_hero_names)))
    if not name:
        name = context.get("hero") or hud._notice_hero_names.get(hero_id)
    if not name and hero_id:
        state = getattr(hud, "_notification_state", {})
        profile = (state.get("hero_profiles_by_id") or {}).get(hero_id)
        name = getattr(getattr(profile, "identity", None), "name", "")
        if not name:
            name = next((getattr(h, "name", "") for h in state.get("heroes", [])
                         if str(getattr(h, "hero_id", "")) == hero_id), "")
    return str(name or "Unassigned")


def on_event(hud, event: dict) -> None:
    kind = str(event.get("type", ""))
    key = ("chain" if "chain" in kind else "quest", event.get("chain_id", event.get("quest_id")))
    context = hud._quest_notice_context.get(key, {})
    hero = _hero_name(hud, event, context)
    title = str(event.get("name") or event.get("quest_name") or context.get("title")
                or QUEST_NAMES.get(str(event.get("quest_type", "")), "Quest"))
    if key[1] is not None:
        hud._quest_notice_context[key] = {
            "title": title, "hero": hero,
            "hero_id": event.get("hero_id") or event.get("assigned_hero_id") or context.get("hero_id"),
        }
        if len(hud._quest_notice_context) > 64:
            hud._quest_notice_context.pop(next(iter(hud._quest_notice_context)))
    if kind == "hero_died":
        hud_messages.add_priority_message(hud, hero_death_text(event, hero), (255, 110, 110), 3, 6000)
        return
    if kind == "hero_level_up":
        hud_messages.add_priority_message(hud, f"{hero} reached Level {event.get('new_level', '?')}!",
                                          (255, 220, 50), 1, 5000)
        return
    if kind == "boss_defeated":
        name = str(event.get("name") or "Boss")
        killer = str(event.get("defeated_by_hero_name") or "Your heroes")
        queue_banner(hud, f"{killer} defeated {name}!", (255, 220, 100), 2)
        return
    if kind.endswith("failed"):
        reason = str(event.get("reason") or "unknown")
        reason = FAILURE_REASONS.get(reason, reason.replace("_", " "))
        # Priority 3: failures never age out unseen (see current_banner).
        queue_banner(hud, f"{title} failed - {hero}: {reason}.", (255, 130, 130), 3,
                     duration_ms=FAILURE_BANNER_MS)
        _push_finished_card(hud, event, title, hero, outcome="failed")
    elif kind.endswith("stalled"):
        reason = str(event.get("reason") or event.get("stall_reason") or "no progress")
        reason = STALL_REASONS.get(reason, FAILURE_REASONS.get(reason, reason.replace("_", " ")))
        queue_banner(hud, f"{title} stalled - {reason}.", (255, 176, 86), 3,
                     duration_ms=FAILURE_BANNER_MS)
    elif kind.endswith("completed"):
        if "phase" in kind:
            phase = str(event.get("phase_title") or event.get("current_phase_title") or "Objective")
            queue_banner(hud, f"{title}: {phase} complete", (170, 220, 170), 0)
        else:
            reward = int(event.get("reward_gold", event.get("reward", 0)) or 0)
            suffix = f" (+{reward}g)" if reward else ""
            queue_banner(hud, f"{hero} completed {title}!{suffix}", (255, 220, 100), 2)
            _push_finished_card(hud, event, title, hero, outcome="completed")
    elif kind.endswith("offered"):
        queue_banner(hud, _offered_text(event, title), (190, 210, 255), 0)
    elif kind.endswith("accepted") or kind == "quest_started":
        queue_banner(hud, f"{hero} began {title}", (190, 220, 255), 1)
    elif kind.endswith("phase_started"):
        phase = str(event.get("phase_title") or event.get("current_phase_title") or "Next objective")
        queue_banner(hud, f"{title}: {phase}", (190, 210, 255), 0)
    elif kind == "quest_declined":
        queue_banner(hud, f"{hero} declined the quest offer", (190, 210, 255), 0)
    elif kind == "quest_hero_returned":
        queue_banner(hud, f"{hero} returned from a quest", (190, 220, 190), 1)


def hero_death_text(event: dict, fallback_name: str = "A hero") -> str:
    """wk178 (Jaimie: "say the hero's name, their level and class, so like
    'Level 3 ranger, has died'"): "Aldric, Level 3 Ranger, has died - slain by a
    goblin." Level/class are omitted when a payload lacks them."""
    name = str(event.get("name") or event.get("hero_name") or fallback_name)
    level = int(event.get("level", 0) or 0)
    hero_class = str(event.get("hero_class") or "").replace("_", " ").strip().title()
    who = f"Level {level} {hero_class}".strip() if level > 0 else hero_class
    killer = str(event.get("killer_type") or "").replace("_", " ").strip()
    suffix = ""
    if killer and killer != "unknown":
        article = "an" if killer[0].lower() in "aeiou" else "a"
        suffix = f" - slain by {article} {killer}"
    if who:
        return f"{name}, {who}, has died{suffix}."
    return f"{name} has died{suffix}."


def _offered_text(event: dict, title: str) -> str:
    """Offered copy that names where combat-spawned chains actually originate."""
    chain_type = str(event.get("chain_type", "") or "")
    origin = str(event.get("origin_name") or event.get("origin_target_name") or "").strip()
    if chain_type in _COMBAT_SPAWNED_CHAIN_TYPES or origin:
        place = origin or str(event.get("target_name") or "").strip() or "the battlefield"
        if chain_type == "blackbanner_rescue":
            captive = str(event.get("captured_hero_name") or "").strip()
            who = f"{captive} is held" if captive else "A hero is held"
            return f"{title} - {who} at {place}"
        if chain_type == "blackbanner_revenge":
            fallen = str(event.get("fallen_hero_name") or "").strip()
            whom = f"Avenge {fallen}" if fallen else "Vengeance sought"
            return f"{title} - {whom} at {place}"
        return f"{title} offered - from {place}"
    return f"{title} offered at the Herald's Post"


def _push_finished_card(hud, event: dict, title: str, hero: str, *, outcome: str) -> None:
    """Pin a finished quest card on the tracker (~20 s, outcome-colored)."""
    tracker = getattr(hud, "_quest_tracker", None)
    push = getattr(tracker, "push_finished", None)
    if not callable(push):
        return
    reason = str(event.get("reason") or "")
    reason = FAILURE_REASONS.get(reason, reason.replace("_", " ")) if reason else ""
    push(
        name=title,
        outcome=outcome,
        reward_gold=int(event.get("reward_gold", event.get("reward", 0)) or 0),
        hero_name=hero if hero != "Unassigned" else "",
        reason=reason,
    )


def queue_banner(hud, text: str, color: tuple, priority: int, *, duration_ms: int = 5500) -> None:
    queue = hud._lifecycle_queue
    if any(item["text"] == text for item in queue):
        return
    entry = {"text": text, "color": color, "priority": priority,
             "queued_ms": pygame.time.get_ticks(), "duration_ms": int(duration_ms)}
    current = getattr(hud, "_lifecycle_current", None)
    if current and priority > current["priority"]:
        hud._lifecycle_current = None
    queue.append(entry)
    queue.sort(key=lambda item: -item["priority"])
    # WK166: critical (priority >= 3) failure/stall banners are never dropped by
    # the cap; they sort first, so trimming to max(4, len(critical)) keeps every
    # critical entry while bounding ordinary notices (wk152 contract: <= 4 when
    # criticals fit inside the cap).
    critical = sum(1 for item in queue if item["priority"] >= 3)
    del queue[max(4, critical):]


def current_banner(hud):
    now = pygame.time.get_ticks()
    current = getattr(hud, "_lifecycle_current", None)
    if current and now - current["started_ms"] < current["duration_ms"]:
        return current
    hud._lifecycle_current = None
    queue = getattr(hud, "_lifecycle_queue", [])
    while queue:
        entry = queue.pop(0)
        # A simulation-time wave warning can stay visible through a long pause
        # or slow gameplay. Critical failures must receive their full display
        # lifetime once shown; only ordinary unseen notices age out in the queue.
        if entry["priority"] < 3 and now - entry["queued_ms"] > 20000:
            continue
        entry["started_ms"] = now
        hud._lifecycle_current = entry
        return entry
    return None
