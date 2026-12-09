"""Player-facing damage-number preference in the existing Graphics menu."""
from pathlib import Path
from types import SimpleNamespace

import pygame
import pytest

from game.ui.pause_menu import PauseMenu


@pytest.fixture(autouse=True)
def pygame_ready(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield
    pygame.quit()


class SettingsEngine:
    _ursina_viewer = True

    def __init__(self, enabled=True):
        self.combat_numbers_enabled = enabled
        self.number_choices = []
        self.display_choices = []

    def get_game_state(self):
        return {"display_mode": "windowed", "window_size": (1024, 576)}

    def set_combat_numbers_enabled(self, enabled):
        self.combat_numbers_enabled = bool(enabled)
        self.number_choices.append(bool(enabled))

    def request_display_settings(self, mode, size):
        self.display_choices.append((mode, size))


def open_graphics(menu):
    menu.open()
    menu.handle_click(menu.page_buttons["graphics"].center)
    assert menu.current_page == "graphics"


@pytest.mark.parametrize("initial", [True, False], ids=["default_on", "default_off"])
def test_damage_numbers_toggle_reads_engine_and_preserves_session_choice(initial):
    engine = SettingsEngine(initial)
    sounds = []
    menu = PauseMenu(1024, 576, engine, SimpleNamespace(play_sfx=sounds.append))
    open_graphics(menu)
    menu.render(pygame.Surface((1024, 576)))
    assert menu.damage_numbers_button.text == f"Damage numbers: {'On' if initial else 'Off'}"
    sounds.clear()
    assert menu.handle_click(menu.damage_numbers_button.rect.center) == (
        f"graphics_combat_numbers_{'off' if initial else 'on'}"
    )
    assert engine.number_choices == [not initial]
    assert engine.display_choices == []
    assert sounds == ["ui_click"]

    menu.close()
    menu.on_resize(1920, 1080)
    open_graphics(menu)
    menu.render(pygame.Surface((1920, 1080)))
    assert menu.damage_numbers_button.text == f"Damage numbers: {'Off' if initial else 'On'}"
    assert menu.modal.get_panel_rect().contains(menu.damage_numbers_button.rect)
    menu.handle_click(menu.damage_numbers_button.rect.center)
    assert engine.number_choices == [not initial, initial]
    assert engine.display_choices == []


def test_damage_number_button_does_not_intercept_display_mode_or_other_pages():
    engine = SettingsEngine()
    menu = PauseMenu(1024, 576, engine)
    open_graphics(menu)
    panel = menu.modal.get_panel_rect()
    menu.handle_click((panel.x + 100, panel.y + 150))
    assert engine.display_choices == [("fullscreen", (1024, 576))]
    assert engine.number_choices == []
    menu._position_damage_numbers_button()
    menu.current_page = "controls"
    menu.handle_click(menu.damage_numbers_button.rect.center)
    assert engine.number_choices == []


def test_real_menu_engine_callback_clears_numbers_without_replaying_disabled_damage(monkeypatch):
    from game.engine import GameEngine
    from game.graphics.instanced_vfx_renderer import InstancedVFXRenderer

    monkeypatch.setenv("KINGDOM_COMBAT_NUMBERS", "0")
    engine = GameEngine(headless=True)
    renderer = InstancedVFXRenderer()
    feedback = renderer.feedback
    world = SimpleNamespace(width=8, height=8, visibility=[[2] * 8 for _ in range(8)])
    engine.bind_combat_numbers_callback(lambda enabled: renderer.set_options(numbers=enabled))
    assert not engine.combat_numbers_enabled and not feedback.numbers_enabled
    monkeypatch.setenv("KINGDOM_COMBAT_NUMBERS", "1")
    menu = PauseMenu(1024, 576, engine)
    open_graphics(menu)
    menu._position_damage_numbers_button()

    def toggle():
        menu.handle_click(menu.damage_numbers_button.rect.center)

    def hit(seq, when, amount):
        return SimpleNamespace(seq=seq, type="enemy_attack_landed", time_ms=when, visible_at_emit=True,
                               payload=dict(x=96, y=96, layer=0, target_id="cora", target_kind="hero",
                                            applied_damage=amount))

    def present(hp, when, events=()):
        hero = SimpleNamespace(entity_id="cora", kind="hero", x=96, y=96, is_alive=True,
                               hp=hp, max_hp=100, layer=0, is_inside_building=False,
                               anim_trigger=None, anim_trigger_seq=0)
        snapshot = SimpleNamespace(world=world, hero_dtos=(hero,), enemy_dtos=(), peasant_dtos=(),
                                   guard_dtos=(), tax_collector_dto=None, building_dtos=(), sim_time_ms=when)
        frame = SimpleNamespace(render_time_ms=when, presentation_events=events, presentation_session_id=153)
        feedback.update(snapshot, frame)

    toggle()  # Player choice overrides the startup environment default.
    assert engine.combat_numbers_enabled and feedback.numbers_enabled
    present(100, 900)
    first_hit = hit(1, 1000, 7)
    present(93, 1000, (first_hit,))
    assert [number.amount for number in feedback.numbers] == [7]
    assert feedback.flashes and feedback.bursts
    toggle()
    assert not feedback.numbers and feedback.enabled
    assert feedback.flashes and feedback.bursts  # Number toggle leaves other effects alone.

    disabled_hit = hit(2, 1050, 11)
    present(82, 1050, (first_hit, disabled_hit))
    present(75, 1100, (first_hit, disabled_hit))  # Additional DTO-only loss while disabled.
    assert not feedback.numbers
    assert feedback._last_seq == 2 and feedback._hp["cora"][0] == 75
    toggle()
    present(75, 1100, (first_hit, disabled_hit))
    assert not feedback.numbers  # Neither old events nor old HP changes replay.
    present(70, 1150, (first_hit, disabled_hit, hit(3, 1150, 5)))
    assert [number.amount for number in feedback.numbers] == [5]

    replacement = []
    engine.bind_combat_numbers_callback(replacement.append)
    assert replacement == [True]
    engine.set_combat_numbers_enabled(False)
    assert replacement == [True, False]


@pytest.mark.parametrize("size", [(1024, 576), (1920, 1080)])
@pytest.mark.parametrize("enabled", [True, False], ids=["on", "off"])
def test_damage_number_graphics_menu_capture(size, enabled):
    engine = SettingsEngine(enabled)
    menu = PauseMenu(*size, engine=engine)
    open_graphics(menu)
    surface = pygame.Surface(size)
    surface.fill((38, 56, 45))
    menu.render(surface, mouse_pos=(0, 0))
    button = menu.damage_numbers_button
    assert menu.modal.get_panel_rect().contains(button.rect)
    assert button.font.size(button.text)[0] < button.rect.width - 24
    assert button.rect.top > menu.modal.get_panel_rect().y + 290
    out = Path("docs/screenshots/wk153_hud/settings")
    out.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surface, str(out / f"numbers_{'on' if enabled else 'off'}_{size[0]}.png"))

