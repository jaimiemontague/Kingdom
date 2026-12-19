"""WK162 / W10 — Welcome card gates (Agent 08).

Covers:
- headless/QA bypass: default-skip under DETERMINISTIC_SIM / pytest, explicit
  KINGDOM_SKIP_WELCOME=1/0 overrides, and maybe_open_fresh_session honoring it
  (every existing fixture starts unpaused with no modal — untouched).
- the Easy/Normal/Hard pick writes the AUTHORITATIVE DifficultySystem the
  moment a pill is clicked — BEFORE play starts — and Begin unpauses.
- time-to-first-meaningful-choice: the card is fully interactive (3 guidance
  lines + difficulty pick + Begin) at sim-time 0, i.e. < 30 s, while paused.
- modal input containment: clicks/keys never leak to the world while visible.
- first-run F3 auto-hint queues one 6 s tip-class message; '?' chip toggles
  hud.show_help.
"""

from __future__ import annotations

import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from game.sim.timebase import now_ms as sim_now_ms, set_sim_now_ms
from game.systems.difficulty import DifficultyLevel, DifficultySystem
from game.ui import hud_messages
from game.ui.welcome_card import (
    DIFFICULTY_CHOICES,
    FIRST_RUN_F3_TIP,
    HelpChip,
    WELCOME_GUIDANCE_LINES,
    WelcomeCard,
    should_show_welcome,
)


@pytest.fixture(autouse=True)
def _pygame_session():
    pygame.init()
    pygame.display.set_mode((1, 1))
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(0)
    pygame.quit()


def _engine_stub():
    return SimpleNamespace(paused=False, hud=None)


def _card(engine=None, ds=None):
    return WelcomeCard(1280, 720, difficulty_system=ds, engine=engine)


# ---------------------------------------------------------------------------
# Bypass gate
# ---------------------------------------------------------------------------

def test_gate_default_skips_under_pytest(monkeypatch):
    # PYTEST_CURRENT_TEST is live right now — the no-override default is skip.
    monkeypatch.delenv("KINGDOM_SKIP_WELCOME", raising=False)
    monkeypatch.delenv("DETERMINISTIC_SIM", raising=False)
    assert "PYTEST_CURRENT_TEST" in os.environ
    assert should_show_welcome() is False


def test_gate_default_skips_under_deterministic_sim(monkeypatch):
    monkeypatch.delenv("KINGDOM_SKIP_WELCOME", raising=False)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setenv("DETERMINISTIC_SIM", "1")
    assert should_show_welcome() is False


def test_gate_explicit_overrides(monkeypatch):
    monkeypatch.setenv("KINGDOM_SKIP_WELCOME", "1")
    assert should_show_welcome() is False
    monkeypatch.setenv("KINGDOM_SKIP_WELCOME", "0")
    # Forced show wins even under DETERMINISTIC_SIM + pytest.
    monkeypatch.setenv("DETERMINISTIC_SIM", "1")
    assert should_show_welcome() is True


def test_gate_shows_for_a_real_player_session(monkeypatch):
    monkeypatch.delenv("KINGDOM_SKIP_WELCOME", raising=False)
    monkeypatch.delenv("DETERMINISTIC_SIM", raising=False)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    assert should_show_welcome() is True


def test_maybe_open_respects_gate_so_fixtures_stay_untouched(monkeypatch):
    monkeypatch.delenv("KINGDOM_SKIP_WELCOME", raising=False)
    engine = _engine_stub()
    card = _card(engine=engine)
    assert card.maybe_open_fresh_session() is False  # pytest default = skip
    assert card.visible is False
    assert engine.paused is False  # the fixture's session starts unpaused


def test_maybe_open_opens_once_when_forced(monkeypatch):
    monkeypatch.setenv("KINGDOM_SKIP_WELCOME", "0")
    engine = _engine_stub()
    card = _card(engine=engine)
    assert card.maybe_open_fresh_session() is True
    assert card.visible and engine.paused
    card.begin()
    assert card.maybe_open_fresh_session() is False  # once per session


# ---------------------------------------------------------------------------
# Difficulty is authoritative BEFORE play
# ---------------------------------------------------------------------------

def test_difficulty_pick_hits_authoritative_state_before_begin():
    ds = DifficultySystem(default_level=DifficultyLevel.NORMAL)
    engine = _engine_stub()
    card = _card(engine=engine, ds=ds)
    card.open()
    surface = pygame.Surface((1280, 720))
    card.render(surface)
    assert set(card.difficulty_rects) == {k for k, _l, _d in DIFFICULTY_CHOICES}
    easy = card.difficulty_rects["easy"]
    assert card.handle_click(easy.center) is True
    # Authoritative state reached while the world is STILL paused (pre-play).
    assert ds.current == DifficultyLevel.EASY
    assert engine.paused is True and card.visible is True
    assert card.handle_click(card.begin_rect.center) is True
    assert card.visible is False and card.begin_completed is True
    assert engine.paused is False
    assert ds.current == DifficultyLevel.EASY


def test_keyboard_pick_and_begin():
    ds = DifficultySystem(default_level=DifficultyLevel.NORMAL)
    engine = _engine_stub()
    card = _card(engine=engine, ds=ds)
    card.open()
    assert card.handle_key("3") is True
    assert ds.current == DifficultyLevel.HARD
    assert card.handle_key("enter") is True
    assert card.visible is False and engine.paused is False


def test_locked_difficulty_is_respected():
    ds = DifficultySystem(default_level=DifficultyLevel.NORMAL)
    ds.lock_difficulty()
    card = _card(engine=_engine_stub(), ds=ds)
    card.open()
    card.handle_key("1")
    assert ds.current == DifficultyLevel.NORMAL  # locked: pick does not stick


# ---------------------------------------------------------------------------
# Time-to-first-meaningful-choice < 30 s, guidance visible
# ---------------------------------------------------------------------------

def test_first_meaningful_choice_available_at_sim_time_zero():
    set_sim_now_ms(0)
    ds = DifficultySystem(default_level=DifficultyLevel.NORMAL)
    engine = _engine_stub()
    card = _card(engine=engine, ds=ds)
    card.open()
    surface = pygame.Surface((1280, 720))
    card.render(surface)
    # Guidance is the 3-line contract: hire-before-goblins, B/N, Space/F3.
    assert len(WELCOME_GUIDANCE_LINES) == 3
    joined = " ".join(WELCOME_GUIDANCE_LINES)
    for token in ("press H", "B ", "N ", "Space", "F3"):
        assert token in joined, f"guidance lost its {token!r} affordance"
    # The pick + Begin are interactive NOW, the sim has not advanced, and the
    # world is paused: first meaningful choice at 0 s < 30 s by construction.
    assert len(card.difficulty_rects) == 3 and card.begin_rect is not None
    assert int(sim_now_ms()) == 0 < 30_000
    assert engine.paused is True
    # And the same holds at both acceptance capture sizes.
    for size in ((1280, 720), (1920, 1080)):
        card.on_resize(*size)
        card.render(pygame.Surface(size))
        assert len(card.difficulty_rects) == 3 and card.begin_rect is not None


def test_modal_consumes_all_input_while_visible():
    card = _card(engine=_engine_stub(), ds=None)
    card.open()
    surface = pygame.Surface((1280, 720))
    card.render(surface)
    assert card.handle_click((2, 2)) is True          # outside the panel
    assert card.handle_key("space") is True           # would recenter the camera
    assert card.handle_key("h") is True               # would hire
    assert card.visible is True                       # neither closed the card
    card.begin()
    assert card.handle_click((2, 2)) is False         # input flows again
    assert card.handle_key("space") is False


# ---------------------------------------------------------------------------
# First-run F3 auto-hint + '?' chip
# ---------------------------------------------------------------------------

def _hud_stub():
    return SimpleNamespace(messages=[], message_duration=3000)


def test_first_run_begin_queues_one_6s_f3_tip(monkeypatch):
    monkeypatch.setenv("KINGDOM_FORCE_FIRST_RUN", "1")
    hud = _hud_stub()
    card = WelcomeCard(1280, 720, engine=_engine_stub(), hud=hud)
    card.open()
    card.begin()
    assert len(hud.messages) == 1
    tip = hud.messages[0]
    assert tip["text"] == FIRST_RUN_F3_TIP
    assert tip["duration"] == hud_messages.TIP_MESSAGE_DURATION_MS == 6000
    assert tip["priority"] == 1


def test_returning_player_gets_no_tip(monkeypatch):
    monkeypatch.delenv("KINGDOM_FORCE_FIRST_RUN", raising=False)
    monkeypatch.setattr("game.ui.welcome_card.is_first_run", lambda: False)
    hud = _hud_stub()
    card = WelcomeCard(1280, 720, engine=_engine_stub(), hud=hud)
    card.open()
    card.begin()
    assert hud.messages == []


def test_help_chip_toggles_hud_help():
    class HudWithHelp:
        def __init__(self):
            self.show_help = False

        def toggle_help(self):
            self.show_help = not self.show_help

    chip = HelpChip()
    surface = pygame.Surface((1280, 720))
    chip.render(surface, (0, 0), top_bar_height=48)
    hud = HudWithHelp()
    assert chip.rect is not None
    assert chip.handle_click(chip.rect.center, hud) is True
    assert hud.show_help is True
    assert chip.handle_click((5, 5), hud) is False  # miss: not consumed
    assert hud.show_help is True
