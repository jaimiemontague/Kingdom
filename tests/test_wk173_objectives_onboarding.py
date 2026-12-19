"""WK173 — objectives & onboarding fixes from the pilot playtests (U1a-U1e).

The wk162 Royal Objectives shipped green against hand-built stubs while two
steps were dead in the live game. These tests drive REAL objects:

* U1a — the hire step asks for HIRE_TARGET (12) heroes and shows n/12 progress
  inside the 252 px panel.
* U1b — "Survive the Goblin Warband" ticks after the real WaveEventSystem
  clears the scripted opener, in a live SimEngine game_state (real Castle,
  whose ``building_type`` is a ``(str, Enum)`` — ``str()`` of it is never
  "castle", the wk162 root cause) and also when a table wave retired the
  warband to the WK160 straggler list first.
* U1c — the sim's early-pacing starter bounty (game-posted, attack_lair) and a
  player's explore bounty on bare ground never tick "Post a bounty on a lair";
  the player's own typed lair bounty does.
* U1d — the welcome card says press H now, 12 heroes, 0:30, and fits.
* U1e — the boss bar says where the boss is relative to the castle (real
  BossEncounterSystem snapshot) and its click still centers the camera.
"""

from __future__ import annotations

import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from config import INITIAL_WAVE, TILE_SIZE
from game.content.bosses import WARCHIEF_BOSS_DEF
from game.entities.buildings.castle import Castle
from game.entities.buildings.economic import Inn
from game.entities.buildings.temples import TempleAgrela
from game.entities.enemy import GoblinWarchief
from game.events import EventBus
from game.sim.determinism import set_sim_seed
from game.sim.timebase import set_sim_now_ms
from game.systems.boss_encounter import BossEncounterSystem
from game.systems.difficulty import DifficultyLevel, DifficultySystem
from game.systems.protocol import SystemContext
from game.systems.wave_events import WaveEventSystem
from game.ui.alert_pack import AlertPack, boss_locator_text
from game.ui.royal_objectives import (
    HIRE_TARGET,
    OBJECTIVE_STEPS,
    PANEL_W,
    RoyalObjectivesPanel,
    _building_type_key,
)
from game.ui.welcome_card import WELCOME_GUIDANCE_LINES, WelcomeCard


@pytest.fixture(autouse=True)
def _pygame_session():
    pygame.init()
    pygame.display.set_mode((1, 1))
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(0)
    pygame.quit()


# ---------------------------------------------------------------------------
# U1a — hire 12, with progress
# ---------------------------------------------------------------------------

def _heroes(n, prefix="h"):
    return [SimpleNamespace(hero_id=f"{prefix}{i}", is_alive=True) for i in range(n)]


def test_hire_step_asks_for_twelve_and_never_three():
    assert HIRE_TARGET == 12
    key, label, toast = OBJECTIVE_STEPS[0]
    assert key == "hire_heroes"
    assert label == "Hire 12 heroes (H)" and toast == "Hire 12 heroes"
    for _key, row, ping in OBJECTIVE_STEPS:
        assert "Hire 3" not in row and "Hire 3" not in ping


def test_hire_progress_tally_counts_up_and_clears_when_done():
    panel = RoyalObjectivesPanel()
    state = {"heroes": _heroes(5), "buildings": [], "sim": None}
    panel.update(state)
    assert panel.done["hire_heroes"] is False
    assert panel.row_progress("hire_heroes") == "5/12"
    assert panel.row_progress("warband") is None          # only counted steps tally
    panel.update({"heroes": _heroes(HIRE_TARGET), "buildings": [], "sim": None})
    assert panel.done["hire_heroes"] is True
    assert panel.row_progress("hire_heroes") is None      # done rows show no tally


def test_hire_row_with_tally_fits_the_252px_panel():
    panel = RoyalObjectivesPanel()
    font = panel.theme.font_small
    label = next(lbl for k, lbl, _t in OBJECTIVE_STEPS if k == "hire_heroes")
    worst = font.size(f"[ ] {label}")[0] + font.size("11/12")[0]
    # 10 px left inset + label + >=8 px gap + tally + 8 px right inset.
    assert 10 + worst + 8 + 8 <= PANEL_W
    # And the tally really renders (pixels differ from a tally-less panel).
    panel.update({"heroes": _heroes(7), "buildings": [], "sim": None})
    with_tally = pygame.Surface((1280, 720))
    panel.render(with_tally, top_bar_height=48)
    panel.done["hire_heroes"] = True
    without = pygame.Surface((1280, 720))
    panel.render(without, top_bar_height=48)
    assert pygame.image.tobytes(with_tally, "RGB") != pygame.image.tobytes(without, "RGB")


# ---------------------------------------------------------------------------
# U1b — the warband step against the REAL wave lifecycle
# ---------------------------------------------------------------------------

def test_real_castle_building_type_is_an_enum_whose_str_is_not_castle():
    """Documents the trap the wk162 check fell into."""
    castle = Castle(10, 10)
    assert castle.building_type == "castle"
    assert str(castle.building_type) != "castle"
    assert _building_type_key(castle) == "castle"


def _live_state(sim):
    return sim.get_game_state(
        screen_w=1280, screen_h=720, display_mode="windowed", window_size=(1280, 720),
        placing_building_type=None, debug_ui=False, micro_view_mode=None,
        micro_view_building=None, micro_view_quest_hero=None, micro_view_quest_data=None,
        right_panel_rect=None, llm_available=False, ui_cursor_pos=None)


def _tick(sim, dt=0.05):
    sim.update(dt, _live_state(sim))
    sim.event_bus.flush()


def test_warband_ticks_after_the_real_warband_is_cleared_in_a_live_sim():
    from game.sim_engine import SimEngine

    set_sim_seed(7)
    sim = SimEngine()
    sim.setup_initial_state()
    panel = RoyalObjectivesPanel()
    ws = sim.wave_event_system

    # The live UI dict carries the SimEngine under "sim" and real buildings.
    state = _live_state(sim)
    assert state["sim"] is sim
    assert any(isinstance(b, Castle) for b in state["buildings"])

    ticks = 0
    while (not ws._initial_wave_done or ws._pending_spawns) and ticks < 2000:
        _tick(sim)
        ticks += 1
        panel.update(_live_state(sim))
        assert panel.done["warband"] is False, "ticked before the warband was beaten"
    assert ws._initial_wave_done, "the scripted Goblin Warband never spawned"
    assert ws.initial_wave_cleared() is False

    warband = list(ws._active_wave_enemies)
    assert any(getattr(e, "enemy_type", "") == "goblin_warchief" for e in warband)
    for enemy in warband:
        enemy.take_damage(10 ** 9)
    _tick(sim)

    assert ws.initial_wave_cleared() is True
    panel.update(_live_state(sim))
    assert panel.done["warband"] is True


def _wave_ctx_with_castle():
    castle = Castle(124, 124)
    ctx = SystemContext(
        heroes=[], enemies=[], buildings=[castle], world=None,
        economy=SimpleNamespace(player_gold=0), event_bus=EventBus(),
    )
    ctx.castle = castle
    return ctx, castle


def test_warband_retired_to_stragglers_does_not_tick_until_its_survivors_die():
    set_sim_seed(7)
    waves = WaveEventSystem(difficulty=DifficultySystem(DifficultyLevel.NORMAL))
    ctx, castle = _wave_ctx_with_castle()
    state = {"sim": SimpleNamespace(wave_event_system=waves), "buildings": [castle]}
    panel = RoyalObjectivesPanel()

    dt = 0.05
    while not waves._initial_wave_done or waves._pending_spawns:
        waves.update(ctx, dt)
    warband = list(waves._active_wave_enemies)
    assert warband

    # Keep the warband alive until the first table wave comes due: WK160 retires
    # it to the straggler list and the table wave takes the active slot.
    ticks = 0
    while not waves._straggler_waves and ticks < 6000:
        waves.update(ctx, dt)
        ticks += 1
    assert waves._straggler_waves, "no table wave retired the warband"
    assert waves._active_wave_def is not None
    assert waves._active_wave_def.name != INITIAL_WAVE.name
    assert waves.initial_wave_cleared() is False
    panel.update(state)
    assert panel.done["warband"] is False, "ticked while warband survivors still live"

    for enemy in warband:
        enemy.hp = 0
    waves.update(ctx, dt)
    assert not waves._straggler_waves
    assert waves.initial_wave_cleared() is True
    panel.update(state)
    assert panel.done["warband"] is True


def test_warband_needs_a_standing_castle():
    set_sim_seed(7)
    waves = WaveEventSystem(difficulty=DifficultySystem(DifficultyLevel.NORMAL))
    ctx, castle = _wave_ctx_with_castle()
    dt = 0.05
    while not waves._initial_wave_done or waves._pending_spawns:
        waves.update(ctx, dt)
    for enemy in list(waves._active_wave_enemies):
        enemy.hp = 0
    waves.update(ctx, dt)
    assert waves.initial_wave_cleared() is True

    panel = RoyalObjectivesPanel()
    castle.hp = 0
    panel.update({"sim": SimpleNamespace(wave_event_system=waves), "buildings": [castle]})
    assert panel.done["warband"] is False
    castle.hp = castle.max_hp
    panel.update({"sim": SimpleNamespace(wave_event_system=waves), "buildings": [castle]})
    assert panel.done["warband"] is True


def test_initial_wave_cleared_is_false_before_the_warband_spawns():
    waves = WaveEventSystem()
    assert waves.initial_wave_cleared() is False


# ---------------------------------------------------------------------------
# U1c — only the player's lair bounty counts
# ---------------------------------------------------------------------------

def test_lair_step_ignores_ground_bounty_and_starter_bounty_but_ticks_for_player_lair_bounty():
    from game.sim import early_pacing
    from game.sim_engine import SimEngine
    from game.world import Visibility

    set_sim_seed(7)
    sim = SimEngine()
    sim.setup_initial_state()
    castle = next(b for b in sim.buildings if isinstance(b, Castle))
    panel = RoyalObjectivesPanel()

    # 1. Player explore bounty on bare ground (the pilot's $60 rally flag).
    gx = float(castle.center_x) - 6 * TILE_SIZE
    gy = float(castle.center_y) - 4 * TILE_SIZE
    placed = sim.place_player_bounty(gx, gy, reward=60)
    assert placed["ok"] and placed["kind"] == "explore"
    panel.update(_live_state(sim))
    assert panel.done["bounty_lair"] is False

    # 2. A hero claims it (the real proximity claim), leaving no open bounty.
    claimer = SimpleNamespace(is_alive=True, x=gx, y=gy, name="Nova", gold=0)
    assert sim.bounty_system.check_claims([claimer])
    sim.bounty_system.cleanup()
    assert sim.bounty_system.get_unclaimed_bounties() == []

    # 3. At 90 s the sim's early-pacing nudge posts a starter lair bounty
    #    itself — exactly what ticked the objective in the p1 session.
    early_pacing.maybe_apply_early_pacing_nudge(sim, 91.0, castle)
    starters = [b for b in sim.bounty_system.bounties if b.bounty_type == "attack_lair"]
    assert len(starters) == 1 and starters[0].auto_placed is True
    panel.update(_live_state(sim))
    assert panel.done["bounty_lair"] is False, "credited the player for the game's bounty"

    # 4. The player posts a bounty on a (discovered) lair: now it ticks.
    lair = next(lr for lr in sim.lair_system.lairs if lr is not starters[0].target)
    lgx, lgy = sim.world.world_to_grid(float(lair.center_x), float(lair.center_y))
    sim.world.visibility[lgy][lgx] = Visibility.SEEN
    mine = sim.place_player_bounty(float(lair.center_x), float(lair.center_y), reward=60)
    assert mine["ok"] and mine["kind"] == "attack_lair"
    panel.update(_live_state(sim))
    assert panel.done["bounty_lair"] is True


# ---------------------------------------------------------------------------
# Same root cause as U1b: inn/temple vs real (enum-typed) buildings
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("building_cls", [Inn, TempleAgrela])
def test_inn_or_temple_ticks_for_real_constructed_buildings(building_cls):
    panel = RoyalObjectivesPanel()
    building = building_cls(130, 130)
    building.is_constructed = False
    panel.update({"buildings": [Castle(124, 124), building], "sim": None, "heroes": []})
    assert panel.done["inn_temple"] is False
    building.is_constructed = True
    panel.update({"buildings": [Castle(124, 124), building], "sim": None, "heroes": []})
    assert panel.done["inn_temple"] is True


# ---------------------------------------------------------------------------
# U1d — welcome card copy
# ---------------------------------------------------------------------------

def test_welcome_line_says_press_h_now_twelve_heroes_before_0_30():
    line = WELCOME_GUIDANCE_LINES[0]
    assert "press H now" in line
    assert f"{HIRE_TARGET} heroes" in line
    assert "0:30" in line or INITIAL_WAVE.trigger_sec != 30.0
    assert "at a guild" not in line  # read as "build a guild first"


@pytest.mark.parametrize("size", [(1280, 720), (1600, 900), (1920, 1080)])
def test_welcome_lines_fit_inside_the_card(size):
    card = WelcomeCard(*size)
    card.open()
    card.render(pygame.Surface(size))
    inner_w = card.modal.get_panel_rect().width - 2 * 18
    for line in WELCOME_GUIDANCE_LINES:
        assert card.theme.font_body.size(line)[0] <= inner_w, line


# ---------------------------------------------------------------------------
# U1e — boss bar locator
# ---------------------------------------------------------------------------

def test_boss_locator_text_bearing_and_distance():
    castle = (1000.0, 1000.0)
    assert boss_locator_text((1000.0 + 10 * TILE_SIZE, 1000.0 - 10 * TILE_SIZE), castle) \
        == "14 tiles NORTH-EAST of the castle"
    assert boss_locator_text((1000.0, 1000.0 + 20 * TILE_SIZE), castle) \
        == "20 tiles SOUTH of the castle"
    assert boss_locator_text((1000.0 + 2 * TILE_SIZE, 1000.0), castle) == "At the castle walls"


def _hud():
    from game.ui.hud import HUD

    return HUD(1600, 900)


def test_locator_line_fits_every_boss_bar_width():
    font = _hud().font_small
    # A map-corner boss: the longest distance + bearing the locator can print.
    worst = boss_locator_text((0.0, 0.0), (199 * TILE_SIZE, 199 * TILE_SIZE))
    assert "NORTH-WEST" in worst
    # _render_boss_bar: bar_w in [280, 430], text inset 8 px on each side.
    wide = AlertPack.locator_line(font, worst, 430 - 16)
    assert wide.endswith("click to look") and font.size(wide)[0] <= 430 - 16
    narrow = AlertPack.locator_line(font, worst, 280 - 16)
    assert font.size(narrow)[0] <= 280 - 16    # drops the hint, keeps the where
    assert narrow == worst


def test_boss_bar_names_where_the_real_warchief_is_and_click_centers_there():
    castle = Castle(124, 124)
    chief = GoblinWarchief(float(castle.center_x) - 20 * TILE_SIZE,
                           float(castle.center_y) - 1 * TILE_SIZE)
    system = BossEncounterSystem(definitions={"goblin_warchief": WARCHIEF_BOSS_DEF})
    system.register_boss(chief, boss_def=WARCHIEF_BOSS_DEF, event_bus=EventBus(), now_ms=0)
    centered = []
    state = {
        "sim": SimpleNamespace(boss_encounter_system=system),
        "castle": castle,
        "buildings": [castle],
        "engine": SimpleNamespace(center_camera_on_world_pos=lambda x, y: centered.append((x, y))),
    }
    pack = AlertPack()
    snapshot = pack._primary_boss(pack._boss_snapshots(state))
    expected = boss_locator_text(snapshot.position, pack._building_center(castle))
    assert expected == "20 tiles WEST of the castle"

    pack.render(pygame.Surface((1600, 900), pygame.SRCALPHA), state, _hud())
    assert pack.boss_bar_rect is not None
    assert pack.boss_bar_rect.height == 56                # title + locator + HP rows
    assert pack.handle_click(pack.boss_bar_rect.center, state)
    assert centered == [(float(chief.x), float(chief.y))]


def test_boss_bar_without_a_castle_keeps_the_compact_bar():
    chief = GoblinWarchief(400.0, 400.0)
    system = BossEncounterSystem(definitions={"goblin_warchief": WARCHIEF_BOSS_DEF})
    system.register_boss(chief, boss_def=WARCHIEF_BOSS_DEF, event_bus=EventBus(), now_ms=0)
    pack = AlertPack()
    pack.render(pygame.Surface((1600, 900), pygame.SRCALPHA),
                {"sim": SimpleNamespace(boss_encounter_system=system), "buildings": []}, _hud())
    assert pack.boss_bar_rect is not None and pack.boss_bar_rect.height == 40
