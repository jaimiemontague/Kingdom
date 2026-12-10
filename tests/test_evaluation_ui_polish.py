"""Regression and visual proof for the October current-build UI evaluation."""
from pathlib import Path
from types import SimpleNamespace

import pygame
import pytest

from config import HERO_HIRE_COST, BOUNTY_REWARD_LOW, BOUNTY_REWARD_HIGH, COLOR_GOLD
from game.entities.hero import Hero, HeroState
from game.sim.hero_profile import build_hero_profile_snapshot
from game.ui.hud import HUD
from game.ui.pause_menu import PauseMenu
from game.ui.quest_create_panel import QuestCreatePanel
from game.ui.widgets import TextLabel


@pytest.fixture(autouse=True)
def pygame_ready(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield
    pygame.quit()


def save(surface, name):
    directory = Path("docs/screenshots/evaluation_polish_agent08/fixtures")
    directory.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surface, str(directory / name))


@pytest.mark.parametrize("size", [(1920, 1080), (1024, 576)])
@pytest.mark.parametrize("pinned", [False, True])
def test_chat_input_and_padding_consume_clicks(size, pinned):
    hud = HUD(*size)
    hero = Hero(0.0, 0.0, hero_id="evaluation_hero", name="Gareth")
    if pinned:
        hud._pin_slot.pin(hero.hero_id, 0)
        hud._pin_slot._just_pinned = False
        hud._watch_card_expanded = True
        hud._chat_visible = True
    hud._chat_panel.start_conversation(hero)
    state = {"heroes": [hero], "selected_hero": hero, "selected_building": None,
             "hero_profiles_by_id": {hero.hero_id: object()}, "bounties": []}
    surface = pygame.Surface(size)
    hud.render(surface, state)
    cp = hud._chat_panel
    assert cp._input_rect is not None
    assert hud.handle_click(cp._input_rect.center, state) == "chat_panel_click"
    assert cp.hero_target is hero and cp.is_active()
    rect = hud._watch_card_chat_rect if pinned else hud._hero_menu_chat_rect
    assert cp.handle_click((rect.left + 1, rect.bottom - 1), rect) == "chat_panel_click"
    assert cp.handle_click((rect.right + 1, rect.bottom), rect) is None
    save(surface, f"chat_{'pinned' if pinned else 'unpinned'}_{size[0]}.png")


@pytest.mark.parametrize("size", [(1920, 1080), (1024, 576)])
def test_controls_use_action_prices_and_camera_keys_fit(size):
    menu = PauseMenu(*size)
    keys = dict(menu.keybinds)
    assert f"${HERO_HIRE_COST}" in keys["H"]
    assert f"${BOUNTY_REWARD_LOW}" in keys["B"]
    # Key column ends before the description begins at x + 120.
    assert all(menu.theme.font_body.size(key)[0] <= 86 for key, desc in menu.keybinds if desc)
    surface = pygame.Surface(size)
    menu.open()
    menu.current_page = "controls"
    menu.render(surface)
    save(surface, f"controls_top_{size[0]}.png")
    menu.controls_scroll_px = 10000
    menu.render(surface)
    save(surface, f"controls_bottom_{size[0]}.png")


@pytest.mark.parametrize("size", [(1920, 1080), (1024, 576)])
def test_hero_intent_wraps_above_equipment_and_command_labels_fit(size, monkeypatch):
    hud = HUD(*size)
    hero = Hero(0.0, 0.0, hero_id="internal_debug_id", name="Gareth")
    hero.get_intent_snapshot = lambda **kwargs: {
        "intent": "returning_to_safety",
        "last_decision": {"action": "return_home", "age_ms": 1000,
                          "reason": "Returning to the guild because health is low and a nearby enemy threatens the road."},
    }
    captured = []
    original = TextLabel.render.__func__
    def spy(cls, surface, font, text, pos, color, **kwargs):
        captured.append((str(text), font, pos))
        return original(cls, surface, font, text, pos, color, **kwargs)
    monkeypatch.setattr(TextLabel, "render", classmethod(spy))
    surface = pygame.Surface(size)
    state = {"selected_hero": hero, "heroes": [hero], "bounties": []}
    hud.render(surface, state)
    texts = [row[0] for row in captured]
    assert texts.index("Activity: Idle") < texts.index("Gear")
    assert "Intent: Returning to safety" in texts
    assert not any(text.startswith("id:") for text in texts)
    # Every decision fragment stays within the 246px rail, even on first render.
    first = next(i for i, row in enumerate(captured) if row[0].startswith("Last decision:"))
    last = next(i for i, row in enumerate(captured[first:], first) if row[0].startswith("Intent:"))
    assert last - first >= 2
    for text, font, pos in captured[first:last]:
        assert pos[0] + font.size(text)[0] <= 236
    for button in hud._command_bar._buttons:
        assert button.rect.width >= 110
        assert 34 + button.font.size(button.text)[0] <= button.rect.width
    save(surface, f"hero_intent_{size[0]}.png")


@pytest.mark.parametrize("size", [(1920, 1080), (1024, 576)])
@pytest.mark.parametrize("with_profile", [False, True])
def test_moving_patrol_activity_is_distinct_from_idle_intent(size, with_profile, monkeypatch):
    hud = HUD(*size)
    hero = Hero(0.0, 0.0, hero_id="activity_hero", name="Gareth")
    hero.state = HeroState.MOVING
    hero.target = {"type": "patrol"}
    hero.get_intent_snapshot = lambda **kwargs: {
        "intent": "idle", "last_decision": {"action": "idle", "age_ms": 2000, "reason": "moving"},
    }
    profile = build_hero_profile_snapshot(hero, now_ms=2000) if with_profile else None
    captured = []
    original = TextLabel.render.__func__
    def spy(cls, surface, font, text, pos, color, **kwargs):
        captured.append(str(text))
        return original(cls, surface, font, text, pos, color, **kwargs)
    monkeypatch.setattr(TextLabel, "render", classmethod(spy))
    surface = pygame.Surface(size)
    hud.render(surface, {"selected_hero": hero, "selected_hero_profile": profile,
                         "heroes": [hero], "bounties": []})
    assert "Activity: Patrolling" in captured
    assert "Intent: Idle" in captured
    assert any(text.startswith("Last decision: idle") for text in captured)
    assert not any(text.startswith("Now:") for text in captured)
    assert captured.index("Activity: Patrolling") < captured.index("Gear")
    if with_profile:
        save(surface, f"hero_activity_patrol_{size[0]}.png")


@pytest.mark.parametrize("size", [(1920, 1080), (1024, 576)])
def test_active_ledger_has_room_for_objective_hero_and_reward(size):
    """WK166 contract update: the Create Quest modal keeps CREATION only; the
    objective/hero/reward readout the old embedded ledger carried now lives in
    the Quest Journal (J), which this asserts instead (wk166 handoff, Agent 08).
    The modal keeps a compact summary + an "Open Journal (J)" link."""
    from game.ui.quest_journal_panel import QuestJournalPanel

    phase = SimpleNamespace(title="Intercept the Blackbanner war party", status="active",
                            target_name="Northern road", history=())
    chain = SimpleNamespace(chain_id=1, chain_type="blackbanners_toll", name="Blackbanner's Toll",
                            status="active", assigned_hero_id="gareth", phases=(phase,),
                            reward_gold=260, current_phase_title="Intercept the Blackbanner war party",
                            target_name="Northern road", target_position=None)
    sim = SimpleNamespace(heroes=[SimpleNamespace(hero_id="gareth", name="Gareth")],
                          quest_chain_system=SimpleNamespace(get_active_chain_snapshots=lambda: (chain,)),
                          quest_system=SimpleNamespace(get_active_quests=lambda: ()))

    # The modal: creation only + Journal link + compact counts.
    panel = QuestCreatePanel(*size)
    panel.open(SimpleNamespace(entity_id="post"), {"sim": sim})
    surface = pygame.Surface(size)
    panel.render(surface, economy=SimpleNamespace(player_gold=500))
    assert panel.journal_rect is not None
    assert panel.modal.get_panel_rect().contains(panel.journal_rect)
    active_n, offered_n = panel._journal_counts()
    assert (active_n, offered_n) == (1, 0)

    # The Journal carries the full objective/hero/reward readout with room.
    journal = QuestJournalPanel(*size)
    journal.open()
    lines = journal.render(surface, {"sim": sim, "heroes": sim.heroes, "sim_now_ms": 1000})
    joined = "\n".join(lines)
    assert "Hero: Gareth" in joined
    assert "Reward: $260" in joined
    assert "Objective: Intercept the Blackbanner war party" in joined
    # Entry titles render larger than the old cramped board font.
    assert journal._font_name.get_height() > panel.theme.font_body.get_height()
    save(surface, f"active_ledger_{size[0]}.png")


@pytest.mark.parametrize("size", [(1920, 1080), (1024, 576)])
def test_armed_bounty_instruction_cost_highlight_and_cancel(size):
    hud = HUD(*size)
    hero = Hero(0.0, 0.0, hero_id="bounty_ui_hero", name="Gareth")
    # Placement instructions persist after the onboarding hint's 90-second limit.
    hud._session_start_ms -= 100000
    state = {"selected_hero": hero, "heroes": [hero], "placing_bounty": True,
             "pending_bounty_reward": BOUNTY_REWARD_LOW, "bounties": [],
             "ui_cursor_pos": (size[0] // 2, 300)}
    surface = pygame.Surface(size)
    hud.render(surface, state)
    banner = hud._placing_banner_rect
    assert banner is not None and surface.get_rect().contains(banner)
    assert not banner.colliderect(hud._speed_rect)
    assert banner.left >= 246 and banner.bottom < size[1] - 80
    assert hud.virtual_pointer_in_hud_chrome(banner.center, surface, state)
    assert hud.handle_click(banner.center, state) == "placement_hint_click"
    bar = hud._command_bar
    bounty = bar._buttons[bar._button_actions.index("place_bounty")]
    assert surface.get_at(bounty.rect.topleft)[:3] == COLOR_GOLD
    assert f"${BOUNTY_REWARD_LOW}" in bounty.tooltip
    assert "Gold spent only on placement" in bounty.tooltip
    assert "Esc cancels free" in bounty.tooltip
    low_pixels = pygame.image.tobytes(hud._placing_banner_cache, "RGB")
    save(surface, f"bounty_armed_low_{size[0]}.png")

    state["pending_bounty_reward"] = BOUNTY_REWARD_HIGH
    hud.render(surface, state)
    assert f"${BOUNTY_REWARD_HIGH}" in bounty.tooltip
    assert pygame.image.tobytes(hud._placing_banner_cache, "RGB") != low_pixels
    save(surface, f"bounty_armed_high_{size[0]}.png")

    state.update(placing_bounty=False, pending_bounty_reward=None)
    hud.render(surface, state)
    assert hud._placing_banner_rect is None and hud._placing_banner_cache is None
    assert surface.get_at(bounty.rect.topleft)[:3] != COLOR_GOLD
    assert f"${BOUNTY_REWARD_LOW}" in bounty.tooltip


def test_bounty_controls_describe_choose_then_place():
    controls = dict(PauseMenu(1024, 576).keybinds)
    # WK159: the tier picker made the wording "Choose bounty tier"; the pinned intent is
    # unchanged — B arms a choice first, the map click places (never an instant spend).
    assert "Choose bounty" in controls["B"] and "then click map" in controls["B"]
    assert "Esc cancels free" in controls["B"]
    assert "Shift/Ctrl+B" in controls["B"]
    assert "Cancel placement" in controls["Esc"]
