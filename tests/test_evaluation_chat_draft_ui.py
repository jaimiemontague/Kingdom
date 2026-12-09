"""Draft text must remain visible before submission in either chat layout."""
from pathlib import Path

import pygame
import pytest

from game.entities.hero import Hero
from game.ui.hud import HUD


@pytest.fixture(autouse=True)
def pygame_ready(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))
    # Keep the cursor phase fixed so pixel differences measure the draft alone.
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: 0)
    yield
    pygame.quit()


@pytest.mark.parametrize("size", [(1920, 1080), (1024, 576), (2048, 1152)])
@pytest.mark.parametrize("pinned", [False, True])
def test_chat_draft_typing_backspace_and_submit_pixels(size, pinned):
    hud = HUD(*size)
    hero = Hero(0.0, 0.0, hero_id="draft_hero", name="Gareth")
    if pinned:
        hud._pin_slot.pin(hero.hero_id, 0)
        hud._pin_slot._just_pinned = False
        hud._watch_card_expanded = True
        hud._chat_visible = True
    chat = hud._chat_panel
    chat.start_conversation(hero)
    state = {
        "heroes": [hero], "selected_hero": hero, "selected_building": None,
        "hero_profiles_by_id": {hero.hero_id: object()}, "bounties": [],
        "llm_available": True, "paused": True,
    }
    surface = pygame.Surface(size, pygame.SRCALPHA, 32)

    def render_input():
        surface.fill((0, 0, 0, 0))
        hud.render(surface, state)
        assert chat._input_rect is not None
        return pygame.image.tobytes(surface.subsurface(chat._input_rect), "RGBA")

    empty = render_input()
    chat.handle_keydown(pygame.event.Event(pygame.KEYDOWN, key=0, unicode="H"))
    first_letter = render_input()
    assert first_letter != empty
    chat.handle_generic_keydown("h", {})
    draft = render_input()
    assert draft != first_letter
    assert chat._input_text == "Hh"

    directory = Path("docs/screenshots/evaluation_polish_agent08/fixtures")
    directory.mkdir(parents=True, exist_ok=True)
    layout = "pinned" if pinned else "unpinned"
    pygame.image.save(surface, str(directory / f"chat_draft_{layout}_{size[0]}.png"))

    chat.handle_generic_keydown("backspace", {})
    assert render_input() == first_letter
    chat.handle_generic_keydown("h", {})
    assert render_input() == draft
    assert chat.handle_generic_keydown("enter", {}) == "send_message"
    assert chat.get_pending_message() == "Hh"
    assert chat.conversation_history[-1] == {"role": "player", "text": "Hh"}
    assert render_input() == empty
    chat.receive_response("Ready when you are.")
    render_input()
    assert chat.conversation_history[-1]["text"] == "Ready when you are."
    pygame.image.save(surface, str(directory / f"chat_sent_{layout}_{size[0]}.png"))
