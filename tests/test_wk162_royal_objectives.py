"""WK162 / W10 — Royal Objectives checklist gates (Agent 08).

Read-only guidance: the five steps complete from ACTUAL state facts, latch
forever, ping the quiet lifecycle banner lane exactly once each (priority 0,
no rewards), and the compact panel never renders over a modal / the F3
overlay and stays in the top-right corner band.
"""

from __future__ import annotations

import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from game.sim.timebase import set_sim_now_ms
from game.ui.royal_objectives import (
    HIRE_TARGET,
    OBJECTIVE_STEPS,
    PANEL_W,
    RoyalObjectivesPanel,
)


@pytest.fixture(autouse=True)
def _pygame_session():
    pygame.init()
    pygame.display.set_mode((1, 1))
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(0)
    pygame.quit()


def _hero(hid):
    return SimpleNamespace(hero_id=hid, is_alive=True)


def _castle(hp=500):
    return SimpleNamespace(building_type="castle", hp=hp, is_constructed=True)


def _sim(**overrides):
    # The warband step is covered against the REAL WaveEventSystem lifecycle
    # in tests/test_wk173_objectives_onboarding.py (a hand-built wave stub
    # here is how the wk162 version shipped broken). This stub never clears.
    ws = SimpleNamespace(initial_wave_cleared=lambda: False)
    sim = SimpleNamespace(
        wave_event_system=ws,
        bounty_system=SimpleNamespace(bounties=[]),
        quest_system=SimpleNamespace(quests=[]),
        quest_chain_system=SimpleNamespace(chains=[], completed_chains=[], failed_chains=[]),
    )
    for key, value in overrides.items():
        setattr(sim, key, value)
    return sim


def _state(sim=None, heroes=(), buildings=None):
    return {
        "sim": sim or _sim(),
        "heroes": list(heroes),
        "buildings": [_castle()] if buildings is None else list(buildings),
    }


def _hud_stub():
    return SimpleNamespace(_lifecycle_queue=[], _lifecycle_current=None)


def _heroes(*ids):
    return [_hero(hid) for hid in ids]


def test_hire_step_counts_distinct_heroes_and_latches_through_deaths():
    panel = RoyalObjectivesPanel()
    first = [f"h{i}" for i in range(HIRE_TARGET - 1)]
    panel.update(_state(heroes=_heroes(*first)))
    assert panel.done["hire_heroes"] is False
    # Half the roster died, one more hired: HIRE_TARGET DISTINCT hires ever -> complete.
    panel.update(_state(heroes=_heroes(*first[len(first) // 2:], "late")))
    assert panel.done["hire_heroes"] is True
    panel.update(_state(heroes=[]))  # everyone dead: stays latched
    assert panel.done["hire_heroes"] is True


def test_bounty_step_needs_a_lair_bounty():
    panel = RoyalObjectivesPanel()
    sim = _sim()
    sim.bounty_system.bounties = [SimpleNamespace(bounty_type="explore", target=None)]
    panel.update(_state(sim=sim))
    assert panel.done["bounty_lair"] is False
    sim.bounty_system.bounties.append(
        SimpleNamespace(bounty_type="attack_lair", target=None, claimed=True))
    panel.update(_state(sim=sim))
    assert panel.done["bounty_lair"] is True       # claimed still counts (fact happened)


def test_inn_or_temple_must_be_constructed():
    panel = RoyalObjectivesPanel()
    inn = SimpleNamespace(building_type="inn", is_constructed=False, hp=100)
    panel.update(_state(buildings=[_castle(), inn]))
    assert panel.done["inn_temple"] is False
    inn.is_constructed = True
    panel.update(_state(buildings=[_castle(), inn]))
    assert panel.done["inn_temple"] is True


def test_herald_step_needs_post_plus_first_quest_or_chain():
    panel = RoyalObjectivesPanel()
    post = SimpleNamespace(building_type="herald_post", is_constructed=True, hp=100)
    sim = _sim()
    panel.update(_state(sim=sim, buildings=[_castle(), post]))
    assert panel.done["herald_quest"] is False     # post alone is not enough
    sim.quest_system.quests = [SimpleNamespace(quest_id=1)]
    panel.update(_state(sim=sim, buildings=[_castle(), post]))
    assert panel.done["herald_quest"] is True
    # A story chain also satisfies the "first quest" half.
    panel2 = RoyalObjectivesPanel()
    sim2 = _sim()
    sim2.quest_chain_system.chains = [SimpleNamespace(chain_id=1)]
    panel2.update(_state(sim=sim2, buildings=[_castle(), post]))
    assert panel2.done["herald_quest"] is True


def test_completion_pings_quiet_lane_exactly_once_no_rewards():
    panel = RoyalObjectivesPanel()
    hud = _hud_stub()
    state = _state(heroes=_heroes(*(f"h{i}" for i in range(HIRE_TARGET))))
    panel.update(state, hud=hud)
    panel.update(state, hud=hud)
    panel.update(state, hud=hud)
    pings = [e for e in hud._lifecycle_queue if "Royal objective" in e["text"]]
    assert len(pings) == 1                          # once, ever
    assert pings[0]["priority"] == 0                # quiet lane, lowest priority
    assert f"Hire {HIRE_TARGET} heroes" in pings[0]["text"]
    assert "$" not in pings[0]["text"]              # guidance, not a reward


def test_panel_is_compact_right_aligned_and_yields_to_overlays():
    panel = RoyalObjectivesPanel()
    surface = pygame.Surface((1280, 720))
    rect = panel.panel_rect(surface, 48)
    assert rect.width == PANEL_W <= 260             # compact: never a combat cover
    assert rect.right <= 1280 - 4                   # inside the screen
    assert rect.x >= 1280 - PANEL_W - 12            # pinned to the right band
    assert rect.height <= 26 + len(OBJECTIVE_STEPS) * 17 + 8
    # Renders when free; stays off while the F3 overlay / a modal is up.
    before = surface.copy()
    panel.render(surface, top_bar_height=48, help_visible=True)
    assert pygame.image.tobytes(surface, "RGB") == pygame.image.tobytes(before, "RGB")
    panel.render(surface, top_bar_height=48, modal_visible=True)
    assert pygame.image.tobytes(surface, "RGB") == pygame.image.tobytes(before, "RGB")
    panel.render(surface, top_bar_height=48)
    assert pygame.image.tobytes(surface, "RGB") != pygame.image.tobytes(before, "RGB")


def test_broken_seam_never_crashes_the_hud():
    panel = RoyalObjectivesPanel()

    class Exploding:
        def __getattr__(self, name):
            raise RuntimeError("mid-refactor seam")

    state = {"sim": Exploding(), "heroes": [], "buildings": Exploding()}
    panel.update(state)                             # must not raise
    assert panel.all_complete is False
