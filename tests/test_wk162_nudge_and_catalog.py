"""WK162 / W10 — pre-wave hire nudge, tip-class messages, catalog role text.

- PreWaveHireNudge: arms at >= 8 sim-seconds with zero heroes hired; persists
  (no fade-out) until the first hire; latches OFF forever after it (it must
  not return when heroes later die).
- add_tip_message: tip-class guidance stays readable 6 s (the generic message
  cap is 3 s).
- Build catalog: every placeable building carries one truthful role line;
  key mechanics stay named (inn food service, herald quests, guild hires).
"""

from __future__ import annotations

import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from game.sim.timebase import set_sim_now_ms
from game.ui import hud_messages
from game.ui.build_catalog_panel import (
    BUILDING_ROLE_TEXT,
    BuildCatalogPanel,
    PLACEABLE_BUILDINGS,
    building_role_text,
)
from game.ui.hud_messages import NUDGE_AT_SIM_MS, NUDGE_TEXT, PreWaveHireNudge


@pytest.fixture(autouse=True)
def _pygame_session():
    pygame.init()
    pygame.display.set_mode((1, 1))
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(0)
    pygame.quit()


def _hud_stub():
    return SimpleNamespace(
        messages=[],
        message_duration=3000,
        top_bar_height=48,
        _session_start_ms=0,
        _toast_banner_height=0,
        font_medium=pygame.font.Font(None, 24),
    )


# ---------------------------------------------------------------------------
# Pre-wave hire nudge
# ---------------------------------------------------------------------------

def test_nudge_arms_at_8_sim_seconds_with_zero_heroes():
    hud = _hud_stub()
    nudge = PreWaveHireNudge()
    state = {"heroes": []}
    set_sim_now_ms(NUDGE_AT_SIM_MS - 1)
    assert nudge.active(hud, state) is False
    set_sim_now_ms(NUDGE_AT_SIM_MS)
    assert nudge.active(hud, state) is True
    # Persistent: still up seconds later while nobody is hired (the warband
    # warning fires at ~20 s — the nudge coexists until the first hire).
    set_sim_now_ms(25_000)
    assert nudge.active(hud, state) is True
    assert "$" in NUDGE_TEXT and "(H)" in NUDGE_TEXT


def test_nudge_latches_off_at_first_hire_and_never_returns():
    hud = _hud_stub()
    nudge = PreWaveHireNudge()
    set_sim_now_ms(10_000)
    assert nudge.active(hud, {"heroes": [object()]}) is False  # hired: off
    # All heroes died at 2 minutes: the nudge must NOT come back.
    set_sim_now_ms(120_000)
    assert nudge.active(hud, {"heroes": []}) is False


def test_nudge_respects_session_start_offset():
    hud = _hud_stub()
    hud._session_start_ms = 50_000  # restarted session reuses the sim clock
    nudge = PreWaveHireNudge()
    set_sim_now_ms(55_000)
    assert nudge.active(hud, {"heroes": []}) is False  # only 5 s into session
    set_sim_now_ms(58_000)
    assert nudge.active(hud, {"heroes": []}) is True


def test_nudge_renders_a_visible_banner():
    hud = _hud_stub()
    nudge = PreWaveHireNudge()
    set_sim_now_ms(9_000)
    surface = pygame.Surface((1280, 720))
    before = pygame.image.tobytes(surface, "RGB")
    nudge.render(hud, surface, {"heroes": []})
    assert pygame.image.tobytes(surface, "RGB") != before


# ---------------------------------------------------------------------------
# Tip-class messages (6 s)
# ---------------------------------------------------------------------------

def test_tip_messages_last_six_seconds():
    hud = _hud_stub()
    hud_messages.add_tip_message(hud, "Tip: press F3 any time.")
    assert len(hud.messages) == 1
    entry = hud.messages[0]
    assert entry["duration"] == hud_messages.TIP_MESSAGE_DURATION_MS == 6000
    assert entry["duration"] >= 6000 > hud.message_duration  # readable > generic 3 s
    assert entry["priority"] == 1


# ---------------------------------------------------------------------------
# Catalog role text
# ---------------------------------------------------------------------------

def test_every_placeable_building_has_a_role_line():
    assert set(BUILDING_ROLE_TEXT) == set(PLACEABLE_BUILDINGS)
    for btype in PLACEABLE_BUILDINGS:
        role = building_role_text(btype)
        assert role, f"{btype} lost its role line"
        assert len(role) <= 90, f"{btype} role line is not one line: {role!r}"


def test_role_lines_name_the_real_mechanics():
    assert "food" in building_role_text("inn").lower()          # r22 food service
    assert "rest" in building_role_text("inn").lower()
    assert "quest" in building_role_text("herald_post").lower()
    for guild in ("warrior_guild", "ranger_guild", "rogue_guild", "wizard_guild", "temple"):
        assert "(H)" in building_role_text(guild), f"{guild} must point at the hire key"
    assert "guard" in building_role_text("guardhouse").lower()


def test_role_text_prefers_future_def_field(monkeypatch):
    # Defensive seam: if BUILDING_DEFS ever grows a role_text field, it wins.
    import game.ui.build_catalog_panel as bcp

    class _Def:
        role_text = "Single-source line."

    monkeypatch.setitem(bcp.BUILDING_DEFS, "inn", _Def())
    assert bcp.building_role_text("inn") == "Single-source line."


def test_catalog_renders_role_footer_for_hovered_building():
    panel = BuildCatalogPanel(1280, 720)
    panel.open()
    economy = SimpleNamespace(player_gold=5000)
    surface = pygame.Surface((1280, 720))
    panel.hovered_building = None
    panel.render(surface, economy, [])
    plain = pygame.image.tobytes(surface, "RGB")
    idx = panel.placeable_buildings.index("inn")
    panel.hovered_building = (idx, "inn")
    surface2 = pygame.Surface((1280, 720))
    panel.render(surface2, economy, [])
    assert pygame.image.tobytes(surface2, "RGB") != plain  # footer changed
