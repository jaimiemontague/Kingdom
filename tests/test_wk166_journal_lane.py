"""WK166 — dedicated quest notification lane + tracker upgrades (Agent 08).

Covers the r1_08_journal_and_lane lane half (audit #9 / UX gap 8):
- quest banners render in their own lane BELOW a live wave toast instead of
  waiting behind it (lane independence), while the shared slot keeps the wk152
  behavior when no wave toast is live
- failure/STALLED banners never age out unseen and survive the queue cap
- reason-specific copy incl. the wk165 reasons (hero_captured, target_missing,
  captured_target_missing, expired, abandoned) and quest_chain_stalled wiring
  by event-name string
- combat-spawned rescue/revenge offers name where they actually originate
- tracker gains assigned-hero + reward (+ stall) lines and pins a finished
  card ~20 s with outcome color
"""

from __future__ import annotations

import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from game.events import EventBus
from game.sim.timebase import set_sim_now_ms, set_time_multiplier
from game.ui import hud_notifications
from game.ui.hud import HUD
from game.ui.quest_tracker_overlay import QuestTrackerOverlay, active_quest_tracker_items


@pytest.fixture(autouse=True)
def _pygame_session(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))
    set_sim_now_ms(0)
    yield
    set_time_multiplier(0.5)
    set_sim_now_ms(0)
    pygame.quit()


def emit(bus, event_type, **fields):
    bus.emit({"type": event_type, **fields})
    bus.flush()


# --------------------------------------------------------------------------------------
# 1. Lane independence: quest banner renders below a live wave toast
# --------------------------------------------------------------------------------------
def test_quest_banner_renders_in_dedicated_lane_below_live_wave_toast(monkeypatch):
    wall = [1000]
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: wall[0])
    hud = HUD(1024, 576)
    bus = EventBus()
    hud.bind_event_bus(bus)
    surface = pygame.Surface((1024, 576))

    hud.on_wave_incoming({"name": "Goblin Raid", "seconds": 10, "deadline_ms": 10000})
    emit(bus, "quest_chain_accepted", chain_id=1, name="Blackbanner", hero="Cora", hero_id="cora")
    emit(bus, "quest_chain_failed", chain_id=1, reason="hero_captured")

    hud._render_wave_toast(surface)
    assert hud._wave_banner_live is True
    assert hud._toast_banner_cache_key[0].startswith("INCOMING")
    wave_rect = pygame.Rect(hud._toast_banner_rect)

    hud._render_quest_banner_lane(surface)
    assert hud._lifecycle_current is not None
    assert hud._quest_banner_cache_key[0] == "Blackbanner failed - Cora: the hero was captured."
    quest_rect = pygame.Rect(hud._quest_banner_rect)
    # Alignment/layering: the quest lane sits strictly below the wave toast.
    assert quest_rect.top >= wave_rect.bottom + 6
    assert not quest_rect.colliderect(wave_rect)
    # Both lanes push the message stack down.
    assert hud._toast_banner_height >= quest_rect.bottom - hud.top_bar_height

    # Without a wave toast the shared slot takes over and the lane no-ops.
    hud._wave_toast_text = None
    hud._render_wave_toast(surface)
    assert hud._wave_banner_live is False
    before = hud._lifecycle_current
    hud._render_quest_banner_lane(surface)
    assert hud._lifecycle_current is before


def test_full_hud_render_shows_both_lanes(monkeypatch):
    hud = HUD(1024, 576)
    bus = EventBus()
    hud.bind_event_bus(bus)
    hud.on_wave_incoming({"name": "Goblin Raid", "seconds": 10, "deadline_ms": 10000})
    emit(bus, "quest_chain_accepted", chain_id=1, name="Blackbanner", hero="Cora", hero_id="cora")
    emit(bus, "quest_chain_failed", chain_id=1, reason="target_missing")
    surface = pygame.Surface((1024, 576))
    hud.render(surface, {"sim_now_ms": 2000})
    assert hud._toast_banner_cache_key[0].startswith("INCOMING")
    assert hud._quest_banner_cache_key[0] == "Blackbanner failed - Cora: the target is missing."


# --------------------------------------------------------------------------------------
# 2. Failures / stalls: sticky, reason-specific, never age out unseen
# --------------------------------------------------------------------------------------
def test_stalled_event_queues_sticky_reason_banner(monkeypatch):
    wall = [1000]
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: wall[0])
    hud = HUD(1024, 576)
    bus = EventBus()
    hud.bind_event_bus(bus)
    emit(bus, "quest_chain_stalled", chain_id=3, name="Ashwing's Hoard",
         hero="Brina", hero_id="brina", reason="target_unreachable")
    entry = hud._lifecycle_queue[0]
    assert entry["text"] == "Ashwing's Hoard stalled - the target cannot be reached."
    assert entry["priority"] == 3
    assert entry["duration_ms"] == hud_notifications.FAILURE_BANNER_MS
    # Critical banners survive far beyond the 20 s ordinary age-out.
    wall[0] += 120000
    shown = hud_notifications.current_banner(hud)
    assert shown is entry


@pytest.mark.parametrize("reason,copy", [
    ("hero_captured", "the hero was captured"),
    ("target_missing", "the target is missing"),
    ("captured_target_missing", "the captive could not be found"),
    ("expired", "the offer expired"),
    ("abandoned", "abandoned by royal decree"),
])
def test_failure_reason_copy(reason, copy):
    hud = HUD(1024, 576)
    bus = EventBus()
    hud.bind_event_bus(bus)
    emit(bus, "quest_chain_failed", chain_id=4, name="Blackbanner's Toll",
         hero="Cora", hero_id="cora", reason=reason)
    assert hud._lifecycle_queue[0]["text"] == f"Blackbanner's Toll failed - Cora: {copy}."


def test_queue_cap_never_drops_critical_banners():
    hud = HUD(1024, 576)
    bus = EventBus()
    hud.bind_event_bus(bus)
    for i in range(3):
        emit(bus, "quest_chain_failed", chain_id=10 + i, name=f"Chain {i}",
             hero="Cora", hero_id="cora", reason="hero_captured")
    for i in range(8):
        emit(bus, "quest_chain_phase_started", chain_id=20, name="Noise", phase_title=f"Step {i}")
    critical = [e for e in hud._lifecycle_queue if e["priority"] >= 3]
    assert len(critical) == 3  # every failure retained
    assert len(hud._lifecycle_queue) <= 4


# --------------------------------------------------------------------------------------
# 3. Offered copy names the real origin for combat-spawned chains
# --------------------------------------------------------------------------------------
def test_rescue_offer_names_captive_and_location():
    hud = HUD(1024, 576)
    bus = EventBus()
    hud.bind_event_bus(bus)
    emit(bus, "quest_chain_offered", chain_id=5, chain_type="blackbanner_rescue",
         name="Break the Blackbanner Cells", target_name="Bandit Fortress",
         captured_hero_name="Astra")
    assert hud._lifecycle_queue[0]["text"] == (
        "Break the Blackbanner Cells - Astra is held at Bandit Fortress"
    )


def test_revenge_offer_names_fallen_and_location():
    hud = HUD(1024, 576)
    bus = EventBus()
    hud.bind_event_bus(bus)
    emit(bus, "quest_chain_offered", chain_id=6, chain_type="blackbanner_revenge",
         name="Avenge the Fallen", origin_target_name="Darkwood",
         fallen_hero_name="Mira")
    assert hud._lifecycle_queue[0]["text"] == "Avenge the Fallen - Avenge Mira at Darkwood"


def test_post_offer_copy_unchanged_for_giver_chains():
    hud = HUD(1024, 576)
    bus = EventBus()
    hud.bind_event_bus(bus)
    emit(bus, "quest_chain_offered", chain_id=7, chain_type="blackbanners_toll",
         name="Blackbanner's Toll")
    assert hud._lifecycle_queue[0]["text"] == "Blackbanner's Toll offered at the Herald's Post"


# --------------------------------------------------------------------------------------
# 4. Tracker: hero + reward (+ stall) lines; finished card pinned ~20 s
# --------------------------------------------------------------------------------------
def _chain_snapshot(**extra):
    base = dict(
        chain_id=166, chain_type="relic_of_the_old_shrine", name="Relic of the Old Shrine",
        status="active", assigned_hero_id="hero_1", current_phase_title="Recover the Relic",
        target_name="Ancient Ruins", target_position=(320.0, 160.0),
        phases=(SimpleNamespace(phase_id="collect", title="Recover the Relic", status="active",
                                target_name="Ancient Ruins", target_position=(320.0, 160.0)),),
    )
    base.update(extra)
    return SimpleNamespace(**base)


def _tracker_state(chain):
    hero = SimpleNamespace(hero_id="hero_1", name="Aldous")
    sim = SimpleNamespace(
        heroes=[hero],
        quest_chain_system=SimpleNamespace(
            get_active_chain_snapshots=lambda: (chain,),
            get_chain=lambda cid, include_archived=True: None,
            get_definition=lambda ct: SimpleNamespace(reward_profile=SimpleNamespace(gold=180)),
        ),
        quest_system=SimpleNamespace(get_active_quests=lambda: ()),
    )
    return {"sim": sim, "heroes": [hero]}


def test_tracker_items_carry_hero_reward_and_stall_fields():
    item = active_quest_tracker_items(_tracker_state(_chain_snapshot()))[0]
    assert item.hero_name == "Aldous"
    assert item.reward_gold == 180
    assert item.stall_reason == ""
    stalled = active_quest_tracker_items(
        _tracker_state(_chain_snapshot(stall_reason="hero_captured"))
    )[0]
    assert stalled.stall_reason == "hero_captured"


def test_tracker_renders_hero_reward_and_finished_pin(monkeypatch):
    wall = [1000]
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: wall[0])
    from game.ui.theme import UITheme

    overlay = QuestTrackerOverlay(UITheme())
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    top = pygame.Rect(0, 0, 1280, 48)
    state = _tracker_state(_chain_snapshot())
    overlay.render(surface, state, top)
    assert overlay.hit_rect is not None

    overlay.push_finished("Relic of the Old Shrine", "completed", reward_gold=180, hero_name="Aldous")
    assert len(overlay._finished) == 1
    # Finished card survives even with no live items (pinned ~20 s)...
    empty_state = _tracker_state(_chain_snapshot())
    empty_state["sim"].quest_chain_system.get_active_chain_snapshots = lambda: ()
    overlay.render(surface, empty_state, top)
    assert overlay._finished  # still pinned
    # ...and expires after 20 s.
    wall[0] += 20001
    overlay.render(surface, empty_state, top)
    assert not overlay._finished


def test_completed_event_pushes_finished_card_to_tracker():
    hud = HUD(1024, 576)
    bus = EventBus()
    hud.bind_event_bus(bus)
    emit(bus, "quest_chain_accepted", chain_id=8, name="Relic of the Old Shrine",
         hero="Aldous", hero_id="hero_1")
    emit(bus, "quest_chain_completed", chain_id=8, name="Relic of the Old Shrine",
         hero="Aldous", hero_id="hero_1", reward_gold=180)
    finished = hud._quest_tracker._finished
    assert len(finished) == 1
    assert finished[0]["outcome"] == "completed"
    assert finished[0]["reward_gold"] == 180
    emit(bus, "quest_chain_failed", chain_id=9, name="Blackbanner's Toll",
         hero="Cora", hero_id="cora", reason="hero_captured")
    outcomes = {f["name"]: f["outcome"] for f in hud._quest_tracker._finished}
    assert outcomes["Blackbanner's Toll"] == "failed"
