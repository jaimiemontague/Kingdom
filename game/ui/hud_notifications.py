"""Bounded, presentation-only lifecycle notifications for every hero and quest."""

from __future__ import annotations

import pygame

from game.ui import hud_messages


EVENTS = (
    "hero_died", "hero_level_up", "quest_offered", "quest_started",
    "quest_completed", "quest_failed", "quest_declined", "quest_hero_returned",
    "quest_chain_offered", "quest_chain_accepted", "quest_chain_phase_started",
    "quest_chain_phase_completed", "quest_chain_completed", "quest_chain_failed",
    "boss_defeated",
)
QUEST_NAMES = {
    "raid_lair": "Raid the Lair", "slay_enemy_type": "Hunt Monsters",
    "find_poi": "Find a Landmark", "explore_far": "Explore the Wilds",
}
FAILURE_REASONS = {
    "hero_died": "hero fell", "hero_lost": "hero lost", "hero_missing": "hero missing",
    "giver_destroyed": "Herald's Post destroyed", "target_gone": "target no longer available",
    "target_cleared": "target already cleared", "target_cleared_by_others": "target cleared by others",
    "timeout": "time ran out", "expired": "time ran out", "target_lost": "target lost",
}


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
        name = str(event.get("name") or event.get("hero_name") or hero)
        killer = str(event.get("killer_type") or "").replace("_", " ")
        suffix = f" - slain by {killer}" if killer and killer != "unknown" else ""
        hud_messages.add_priority_message(hud, f"{name} has fallen{suffix}.", (255, 110, 110), 3, 6000)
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
        queue_banner(hud, f"{title} failed - {hero}: {reason}.", (255, 130, 130), 3)
    elif kind.endswith("completed"):
        if "phase" in kind:
            phase = str(event.get("phase_title") or event.get("current_phase_title") or "Objective")
            queue_banner(hud, f"{title}: {phase} complete", (170, 220, 170), 0)
        else:
            reward = int(event.get("reward_gold", event.get("reward", 0)) or 0)
            suffix = f" (+{reward}g)" if reward else ""
            queue_banner(hud, f"{hero} completed {title}!{suffix}", (255, 220, 100), 2)
    elif kind.endswith("offered"):
        queue_banner(hud, f"{title} offered at the Herald's Post", (190, 210, 255), 0)
    elif kind.endswith("accepted") or kind == "quest_started":
        queue_banner(hud, f"{hero} began {title}", (190, 220, 255), 1)
    elif kind.endswith("phase_started"):
        phase = str(event.get("phase_title") or event.get("current_phase_title") or "Next objective")
        queue_banner(hud, f"{title}: {phase}", (190, 210, 255), 0)
    elif kind == "quest_declined":
        queue_banner(hud, f"{hero} declined the quest offer", (190, 210, 255), 0)
    elif kind == "quest_hero_returned":
        queue_banner(hud, f"{hero} returned from a quest", (190, 220, 190), 1)


def queue_banner(hud, text: str, color: tuple, priority: int) -> None:
    queue = hud._lifecycle_queue
    if any(item["text"] == text for item in queue):
        return
    entry = {"text": text, "color": color, "priority": priority,
             "queued_ms": pygame.time.get_ticks(), "duration_ms": 5500}
    current = getattr(hud, "_lifecycle_current", None)
    if current and priority > current["priority"]:
        hud._lifecycle_current = None
    queue.append(entry)
    queue.sort(key=lambda item: -item["priority"])
    del queue[4:]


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
