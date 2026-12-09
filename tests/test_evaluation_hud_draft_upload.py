"""Typed drafts must invalidate the real HUD upload gate before submission."""
from types import SimpleNamespace

import pygame
import pytest

from game.entities.hero import Hero
from game.graphics import ursina_app_ui_overlay as overlay
from game.ui.hud import HUD


@pytest.fixture(autouse=True)
def pygame_ready(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    monkeypatch.delenv("KINGDOM_HUD_ZEROCOPY_BANDS", raising=False)
    pygame.init()
    pygame.display.set_mode((1, 1))
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: 0)
    monkeypatch.setattr(overlay, "camera", SimpleNamespace(aspect_ratio=16 / 9))
    overlay._hud_zero_copy_reset_for_tests()
    yield
    overlay._hud_zero_copy_reset_for_tests()
    pygame.quit()


@pytest.mark.parametrize("zero_copy", [False, True])
@pytest.mark.parametrize("size", [(1024, 576), (1920, 1080), (2048, 1152)])
@pytest.mark.parametrize("pinned", [False, True])
def test_draft_pixels_invalidate_fingerprint_and_reach_texture(size, pinned, zero_copy, monkeypatch):
    monkeypatch.setenv("KINGDOM_HUD_ZEROCOPY", "1" if zero_copy else "0")
    hud = HUD(*size)
    hero = Hero(0.0, 0.0, hero_id="draft_upload_hero", name="Gareth")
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
    owner = SimpleNamespace(
        _last_ui_overlay_scale=None, ui_overlay=SimpleNamespace(),
        engine=SimpleNamespace(screen=surface), _hud_composite_texture=None,
        _hud_composite_size=None, _hud_quick_sig=None, _hud_prev_raw=None,
    )

    def render():
        surface.fill((0, 0, 0, 0))
        hud.render(surface, state)

    render()
    empty = surface.copy()
    empty_sig = overlay._hud_quick_fingerprint(surface)
    overlay._refresh_ui_overlay_texture(owner)
    chat.handle_keydown(pygame.event.Event(pygame.KEYDOWN, key=0, unicode="H"))
    chat.handle_generic_keydown("h", {})
    render()
    assert chat._input_text == "Hh"
    assert pygame.image.tobytes(surface, "RGBA") != pygame.image.tobytes(empty, "RGBA")

    # No clock/hover/status changes may hide a stale draft by invalidating some
    # unrelated sampled row. Outside the input rectangle, every pixel is equal.
    without_draft = surface.copy()
    without_draft.blit(empty, chat._input_rect, chat._input_rect)
    assert pygame.image.tobytes(without_draft, "RGBA") == pygame.image.tobytes(empty, "RGBA")
    assert overlay._hud_quick_fingerprint(surface) != empty_sig
    overlay._refresh_ui_overlay_texture(owner)
    texture = owner._hud_composite_texture._texture
    assert bytes(texture.get_ram_image_as("RGBA")) == pygame.image.tobytes(surface, "RGBA")
    assert not surface.get_locked()

    # Backspace needs the same visible update, with no forced upload flag.
    chat.handle_generic_keydown("backspace", {})
    render()
    overlay._refresh_ui_overlay_texture(owner)
    assert bytes(texture.get_ram_image_as("RGBA")) == pygame.image.tobytes(surface, "RGBA")
