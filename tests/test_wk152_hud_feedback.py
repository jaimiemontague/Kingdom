"""W0 player feedback regressions using real HUD, event bus, and click paths."""
from pathlib import Path
from types import SimpleNamespace

import pygame
import pytest

from game.events import EventBus
from game.sim.timebase import set_sim_now_ms, set_time_multiplier
from game.ui import hud_notifications
from game.ui.hud import HUD
from game.ui.pause_menu import PauseMenu
from game.ui.quest_create_panel import QuestCreatePanel


@pytest.fixture(autouse=True)
def ui(monkeypatch):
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


def save(surface, name):
    out = Path("docs/screenshots/wk152_hud")
    out.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surface, str(out / name))


def test_wave_countdown_freezes_with_sim_and_does_not_expire_on_wall_clock(monkeypatch):
    wall = [1000]
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: wall[0])
    hud = HUD(1024, 576)
    surface = pygame.Surface((1024, 576))
    hud.on_wave_incoming({"name": "Goblin Raid", "seconds": 10, "deadline_ms": 10000})
    wall[0] = 61000
    hud._render_wave_toast(surface)
    assert "(10s)" in hud._toast_banner_cache_key[0]
    set_sim_now_ms(2000)
    hud._render_wave_toast(surface)
    assert "(8s)" in hud._toast_banner_cache_key[0]
    set_sim_now_ms(9999)
    hud._render_wave_toast(surface)
    assert "(1s)" in hud._toast_banner_cache_key[0]
    set_sim_now_ms(12001)
    hud._render_wave_toast(surface)
    assert hud._wave_toast_text is None


def test_events_notify_unpinned_heroes_and_binding_is_idempotent():
    hud = HUD(1024, 576)
    bus = EventBus()
    hud.bind_event_bus(bus)
    hud.bind_event_bus(bus)
    emit(bus, "hero_level_up", hero_id="cora", hero_name="Cora", new_level=3)
    emit(bus, "hero_died", hero_id="aldous", name="Aldous", killer_type="goblin_warchief")
    assert hud._pin_slot.hero_id is None
    assert len(hud.messages) == 2
    assert hud.messages[0]["text"] == "Cora reached Level 3!"
    assert hud.messages[1]["text"] == "Aldous has died - slain by a goblin warchief."
    assert hud.messages[1]["priority"] > hud.messages[0]["priority"]


def test_pin_level_alert_and_global_level_alert_do_not_duplicate():
    hud = HUD(1024, 576)
    bus = EventBus()
    hud.bind_event_bus(bus)
    hud._pin_slot.pin("cora", 0)
    hud._pin_slot.pinned_name = "Cora"
    hud._alert_watcher.subscribe(bus)
    emit(bus, "hero_level_up", hero_id="cora", hero_name="Cora", new_level=3)
    assert [m["text"] for m in hud.messages] == ["Cora reached Level 3!"]
    assert hud._recall_flash_end_ms > 0


def test_quest_failure_retains_quest_and_hero_context():
    hud = HUD(1024, 576)
    bus = EventBus()
    hud.bind_event_bus(bus)
    emit(bus, "quest_started", quest_id=7, quest_type="find_poi", hero="Cora", hero_id="cora")
    emit(bus, "quest_failed", quest_id=7, quest_type="find_poi", reason="giver_destroyed")
    notice = hud_notifications.current_banner(hud)
    assert notice["text"] == "Find a Landmark failed - Cora: Herald's Post destroyed."
    hud.add_message("A quest failed — the reward is forfeit.")
    assert not hud.messages


@pytest.mark.parametrize("speed", [0.0, 0.25], ids=["paused", "slow"])
@pytest.mark.parametrize("chain", [False, True], ids=["quest", "chain"])
def test_unseen_quest_failure_survives_long_wave_warning(monkeypatch, speed, chain):
    wall = [1000]
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: wall[0])
    hud = HUD(1024, 576)
    bus = EventBus()
    hud.bind_event_bus(bus)
    surface = pygame.Surface((1024, 576))
    set_time_multiplier(speed)
    hud.on_wave_incoming({"name": "Goblin Raid", "seconds": 10, "deadline_ms": 10000})
    if chain:
        emit(bus, "quest_chain_accepted", chain_id=7, name="Blackbanner", hero="Cora", hero_id="cora")
        emit(bus, "quest_chain_failed", chain_id=7, reason="hero_lost")
        expected = "Blackbanner failed - Cora: hero lost."
    else:
        emit(bus, "quest_started", quest_id=7, quest_type="find_poi", hero="Cora", hero_id="cora")
        emit(bus, "quest_failed", quest_id=7, reason="giver_destroyed")
        expected = "Find a Landmark failed - Cora: Herald's Post destroyed."
    hud.add_message("A quest failed — the reward is forfeit.")

    # Thirty wall seconds do not finish either a paused or a 0.25x warning.
    wall[0] += 30000
    set_sim_now_ms(int(30000 * speed))
    hud._render_wave_toast(surface)
    assert hud._toast_banner_cache_key[0].startswith("INCOMING")
    assert hud._lifecycle_current is None
    assert not hud.messages  # The legacy generic failure must not duplicate it.
    assert len(hud._lifecycle_queue) <= 4

    # Once gameplay resumes/passes the warning, actually draw the retained notice.
    set_time_multiplier(0.5)
    set_sim_now_ms(12001)
    wall[0] += 30000
    hud._render_wave_toast(surface)
    assert hud._toast_banner_cache_key[0] == expected
    current = hud._lifecycle_current
    assert current["started_ms"] == wall[0]
    assert sum(item["text"] == expected for item in hud._lifecycle_queue) == 0
    assert not hud.messages

    # Its visible lifetime starts now, regardless of how long it waited unseen.
    wall[0] += 500
    surface.fill((38, 56, 45))
    hud.render(surface, {"sim_now_ms": 12001})
    assert hud._lifecycle_current is current
    assert hud._toast_banner_cache_key[0] == expected
    assert hud._toast_banner_cache.get_alpha() == 255
    if not chain:
        save(surface, f"failure_after_{'pause' if speed == 0 else 'slow'}_1024.png")
    wall[0] += current["duration_ms"]
    hud._render_wave_toast(surface)
    assert hud._lifecycle_current is None
    assert not hud._lifecycle_queue
    assert not hud.messages


def test_notifications_are_bounded_and_failure_preempts_info():
    hud = HUD(1024, 576)
    bus = EventBus()
    hud.bind_event_bus(bus)
    emit(bus, "quest_chain_accepted", chain_id=1, name="Blackbanner", hero="Brina", hero_id="brina")
    hud_notifications.current_banner(hud)
    for i in range(10):
        emit(bus, "quest_chain_phase_started", chain_id=1, name="Blackbanner", phase_title=f"Step {i}")
    emit(bus, "quest_chain_failed", chain_id=1, name="Blackbanner", assigned_hero_id="brina", reason="hero_lost")
    assert len(hud._lifecycle_queue) <= 4
    assert "Blackbanner failed - Brina: hero lost" in hud_notifications.current_banner(hud)["text"]


def test_kills_coalesce_and_cannot_evict_crisis():
    hud = HUD(1024, 576)
    hud.add_message("GAME OVER - Castle Destroyed!", (255, 0, 0))
    for _ in range(5):
        hud.add_message("Aldous slew a wolf! (+8g, +4xp)", (255, 215, 0))
    assert len(hud.messages) == 2
    assert hud.messages[-1]["text"] == "Aldous slew 5 wolves! (+40g, +20xp)"
    for i in range(8):
        hud.add_message(f"Brina slew a goblin_{i}! (+2g, +1xp)", (255, 215, 0))
    assert len(hud.messages) == 5
    assert any(m["text"].startswith("GAME OVER") for m in hud.messages)


def test_rebound_hud_ignores_previous_match_events():
    hud = HUD(1024, 576)
    old, new = EventBus(), EventBus()
    hud.bind_event_bus(old)
    hud.bind_event_bus(new)
    emit(old, "hero_died", name="Old Hero")
    assert not hud.messages
    emit(new, "hero_died", name="New Hero")
    assert len(hud.messages) == 1


def test_ui_click_sound_plays_for_action_only():
    hud = HUD(1024, 576)
    sounds = []
    state = {"engine": SimpleNamespace(audio_system=SimpleNamespace(play_sfx=sounds.append))}
    hud.render(pygame.Surface((1024, 576)), state)
    assert sounds == []
    button = hud._command_bar._buttons[0]
    assert hud.handle_click(button.rect.center, state) == "build_menu_toggle"
    assert sounds == ["ui_click"]
    hud.handle_click((900, 300), state)
    assert sounds == ["ui_click"]


def test_quest_confirm_sound_requires_success():
    sounds = []
    sim = SimpleNamespace(create_quest=lambda *a, **kw: object())
    panel = QuestCreatePanel(1024, 768)
    panel.open(SimpleNamespace(entity_id="post"), {
        "sim": sim, "engine": SimpleNamespace(audio_system=SimpleNamespace(play_sfx=sounds.append)),
    })
    panel.selected_type = "raid_lair"
    panel.target_index = 0
    panel._target_candidates = lambda: [(object(), "Goblin Camp")]
    panel.confirm_rect = pygame.Rect(400, 600, 180, 32)
    panel.handle_click(panel.confirm_rect.center, SimpleNamespace(player_gold=1000))
    assert not panel.visible
    assert sounds == ["ui_confirm"]


@pytest.mark.parametrize("size", [(1024, 576), (1920, 1080)])
def test_feedback_layout_capture(size, monkeypatch):
    hud = HUD(*size)
    bus = EventBus()
    hud.bind_event_bus(bus)
    emit(bus, "hero_died", name="Aldous", killer_type="goblin_warchief")
    emit(bus, "hero_level_up", hero_id="cora", hero_name="Cora", new_level=3)
    for _ in range(5):
        hud.add_message("Brina slew a wolf! (+8g, +4xp)", (255, 215, 0))
    hud.on_wave_incoming({"name": "Goblin Raid", "seconds": 10, "deadline_ms": 10000})
    hud._wave_toast_start_ms -= 500
    set_time_multiplier(0.0)
    surface = pygame.Surface(size)
    surface.fill((38, 56, 45))
    hud.render(surface, {"sim_now_ms": 2000})
    assert "(8s)" in hud._toast_banner_cache_key[0]
    first_button_corner = (hud._speed_rect.x, hud._speed_rect.y)
    assert tuple(surface.get_at(first_button_corner)[:3]) == tuple(hud._speed_bar._accent)
    save(surface, f"feedback_paused_{size[0]}.png")
    hud._wave_toast_text = None
    emit(bus, "quest_chain_accepted", chain_id=1, name="Blackbanner's Toll", hero="Cora", hero_id="cora")
    emit(bus, "quest_chain_failed", chain_id=1, name="Blackbanner's Toll", assigned_hero_id="cora", reason="hero_lost")
    notice = hud_notifications.current_banner(hud)
    notice["started_ms"] -= 500
    surface.fill((38, 56, 45))
    hud.render(surface, {})
    assert hud._toast_banner_cache.get_width() <= size[0] - 40
    save(surface, f"quest_failure_{size[0]}.png")
    hud.show_help = True
    surface.fill((38, 56, 45))
    hud.render(surface, {})
    save(surface, f"help_{size[0]}.png")


def test_engine_binds_global_events_before_first_flush():
    from game.engine import GameEngine
    engine = GameEngine(headless=False, headless_ui=True)
    assert engine.hud._lifecycle_event_bus is engine.event_bus
    engine.event_bus.emit({"type": "hero_died", "name": "Aldous", "hero_id": "h1"})
    engine._flush_event_bus()
    assert any("Aldous has died" in message["text"] for message in engine.hud.messages)


def test_banner_avoids_live_quest_and_boss_panels():
    hud = HUD(1024, 576)
    hud._quest_tracker.hit_rect = pygame.Rect(600, 110, 414, 96)
    hud._top_bar.boss_panel_rect = pygame.Rect(654, 52, 360, 50)
    hud.on_wave_incoming({"name": "Raid", "seconds": 10, "deadline_ms": 10000})
    hud._render_wave_toast(pygame.Surface((1024, 576)))
    assert not hud._toast_banner_rect.colliderect(hud._quest_tracker.hit_rect)
    assert not hud._toast_banner_rect.colliderect(hud._top_bar.boss_panel_rect)
    hud.show_help = True
    hud._render_wave_toast(pygame.Surface((1024, 576)))
    assert hud._toast_banner_rect.right < 714
