"""WK166 — Quest Journal panel gates (Agent 08).

Covers the r1_08_journal_and_lane journal half:
- J toggles the journal through the REAL keyboard path; ESC closes it first
  (before the pause menu) and the modal consumes clicks
- collect_journal_data sections: active / offered / chronicle, with assigned
  hero, reward, live objective and per-phase elapsed sim-time derived from
  TODAY's snapshots (phase history records)
- wk165 fields light up automatically when present (stall_reason, escrow_state,
  per-phase started_ms, bounded resolved history via get_resolved_chain_snapshots)
  and degrade gracefully when absent
- Abandon is confirm-click and routes to quest_chain_system.abandon_chain /
  the simple-quest fail path
- hero click returns the select action (and centers via the engine seam);
  Center target centers the camera
- the Create Quest modal keeps creation only: compact summary + "Open Journal
  (J)" link instead of the embedded ledger, and the Story Chain buttons gain
  one-line description/reward/strength text
"""

from __future__ import annotations

import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from game.sim.contracts import (
    QuestChainHistorySummary,
    QuestChainPhaseSnapshot,
    QuestChainSnapshot,
)
from game.sim.timebase import set_sim_now_ms
from game.ui.quest_journal_panel import (
    QuestJournalPanel,
    collect_journal_data,
    format_sim_duration,
)
from game.ui.quest_create_panel import QuestCreatePanel


@pytest.fixture(autouse=True)
def _pygame_session():
    pygame.init()
    pygame.display.set_mode((1, 1))
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(0)
    pygame.quit()


def _phase(phase_id, title, status, *, history=(), **extra):
    snap = QuestChainPhaseSnapshot(
        phase_id=phase_id,
        title=title,
        objective_type="scout_location",
        status=status,
        assigned_hero_id="hero_1",
        target_id="ruins",
        target_name="Ancient Ruins",
        target_position=(320.0, 160.0),
        history=tuple(history),
    )
    if extra:
        # wk165 stand-in: snapshots may gain fields like started_ms; model that
        # with a namespace wrapper the UI reads by name.
        return SimpleNamespace(**{**snap.to_dict(), "history": tuple(history), **extra})
    return snap


def _active_chain_snapshot():
    history = (
        QuestChainHistorySummary(event="phase_started", phase_id="scout", status="active", at_ms=10_000),
        QuestChainHistorySummary(event="phase_completed", phase_id="scout", status="completed", at_ms=70_000),
    )
    phases = (
        _phase("scout", "Scout the Ancient Ruins", "completed", history=history),
        _phase("collect", "Recover the Relic", "active",
               history=(QuestChainHistorySummary(event="phase_started", phase_id="collect",
                                                 status="active", at_ms=70_000),)),
        _phase("deliver", "Deliver the Relic", "upcoming"),
    )
    return QuestChainSnapshot(
        chain_id=1661,
        chain_type="relic_of_the_old_shrine",
        name="Relic of the Old Shrine",
        status="active",
        assigned_hero_id="hero_1",
        current_phase_id="collect",
        current_phase_title="Recover the Relic",
        current_objective_type="collect_item",
        target_id="ruins",
        target_name="Ancient Ruins",
        target_position=(320.0, 160.0),
        phases=phases,
    )


def _game_state(chains=(), quests=(), chain_system_extra=None, heroes=None, sim_now=130_000):
    hero = SimpleNamespace(hero_id="hero_1", name="Aldous", x=320.0, y=160.0)
    heroes = list(heroes) if heroes is not None else [hero]
    system = SimpleNamespace(
        get_active_chain_snapshots=lambda: tuple(chains),
        get_chain=lambda chain_id, include_archived=True: None,
        get_definition=lambda chain_type: SimpleNamespace(
            reward_profile=SimpleNamespace(gold=180), difficulty_tier=2,
        ),
        completed_chains=[],
        failed_chains=[],
    )
    for key, value in (chain_system_extra or {}).items():
        setattr(system, key, value)
    sim = SimpleNamespace(
        heroes=heroes,
        quest_chain_system=system,
        quest_system=SimpleNamespace(get_active_quests=lambda: list(quests)),
        event_bus=SimpleNamespace(subscribe=lambda *a, **k: None),
    )
    return {"sim": sim, "heroes": heroes, "sim_now_ms": sim_now}


# --------------------------------------------------------------------------------------
# 1. Data collection: sections, hero, reward, elapsed from TODAY's snapshots
# --------------------------------------------------------------------------------------
def test_collect_journal_data_sections_and_phase_elapsed():
    state = _game_state(chains=(_active_chain_snapshot(),))
    data = collect_journal_data(state)
    assert len(data["active"]) == 1 and not data["offered"] and not data["chronicle"]
    entry = data["active"][0]
    assert entry.name == "Relic of the Old Shrine"
    assert entry.hero_name == "Aldous"
    assert entry.reward_gold == 180
    assert entry.objective == "Recover the Relic"
    assert entry.abandonable
    # Per-phase elapsed sim-time from phase history records (no wk165 fields).
    rows = {row.title: row for row in entry.phases}
    assert rows["Scout the Ancient Ruins"].elapsed_text == "took 1m 00s"
    assert rows["Recover the Relic"].elapsed_text == "1m 00s elapsed"
    assert rows["Deliver the Relic"].elapsed_text == ""


def test_offered_chain_and_simple_quests_sectioning():
    offered = SimpleNamespace(
        chain_id=2, chain_type="blackbanners_toll", name="Blackbanner's Toll",
        status="offered", assigned_hero_id=None, current_phase_title="Scout the Bandit Fortress",
        target_name="Bandit Fortress", target_position=(64.0, 64.0), phases=(),
    )
    open_quest = SimpleNamespace(
        quest_id=7, quest_type="slay_enemy_type", target="goblin", count=5, progress=0,
        reward=60, is_open=True, accepted_by_name="",
    )
    accepted_quest = SimpleNamespace(
        quest_id=8, quest_type="find_poi",
        target=SimpleNamespace(center_x=100.0, center_y=90.0, poi_def=SimpleNamespace(display_name="Old Shrine")),
        count=1, progress=0, reward=90, is_open=False, accepted_by_name="Brina",
    )
    state = _game_state(chains=(offered,), quests=(open_quest, accepted_quest))
    data = collect_journal_data(state)
    assert [e.name for e in data["offered"]] == ["Blackbanner's Toll", "Slay Enemies - 5x goblin"]
    assert [e.name for e in data["active"]] == ["Find POI - Old Shrine"]
    assert data["active"][0].hero_name == "Brina"
    assert data["active"][0].target_position == (100.0, 90.0)


# --------------------------------------------------------------------------------------
# 2. wk165 fields light up by name; absence degrades gracefully
# --------------------------------------------------------------------------------------
def test_wk165_fields_light_up_stall_escrow_started_ms_and_history():
    stalled = SimpleNamespace(
        chain_id=3, chain_type="relic_of_the_old_shrine", name="Relic of the Old Shrine",
        status="active", stall_reason="hero_captured", escrow_state="escrowed",
        assigned_hero_id="hero_1", current_phase_title="Recover the Relic",
        target_name="Ancient Ruins", target_position=(320.0, 160.0),
        phases=(_phase("collect", "Recover the Relic", "active", started_ms=100_000),),
    )
    resolved = SimpleNamespace(
        chain_id=4, name="Blackbanner's Toll", status="failed", reward_gold=520,
        assigned_hero_id="hero_1", failed_at_ms=90_000, fail_reason="hero_captured",
        escrow_state="refunded",
    )
    state = _game_state(
        chains=(stalled,),
        chain_system_extra={"get_resolved_chain_snapshots": lambda: (resolved,)},
    )
    data = collect_journal_data(state)
    entry = data["active"][0]
    assert entry.status == "stalled"
    assert entry.stall_reason == "hero_captured"
    assert entry.escrow_text == "escrowed"
    # wk165 per-phase started_ms wins over history scanning.
    assert entry.phases[0].elapsed_text == "30s elapsed"
    # Bounded resolved history read model feeds the Chronicle.
    assert len(data["chronicle"]) == 1
    chron = data["chronicle"][0]
    assert chron.status == "failed"
    assert chron.outcome_reason == "hero_captured"
    assert chron.escrow_text == "refunded"
    assert chron.resolved_ago_text == "40s ago"


def test_chronicle_falls_back_to_archived_instance_lists_today():
    completed = SimpleNamespace(
        chain_id=5, name="Relic of the Old Shrine", status="completed", reward_gold=180,
        assigned_hero_id="hero_1", completed_at_ms=60_000,
        history=[{"event": "chain_completed", "status": "completed", "at_ms": 60_000}],
        facts={},
    )
    abandoned = SimpleNamespace(
        chain_id=6, name="Blackbanner's Toll", status="failed", reward_gold=520,
        assigned_hero_id=None, failed_at_ms=80_000,
        history=[{"event": "chain_failed", "status": "failed", "at_ms": 80_000,
                  "reason": "abandoned"}],
        facts={},
    )
    state = _game_state(chain_system_extra={
        "completed_chains": [completed], "failed_chains": [abandoned],
    })
    data = collect_journal_data(state)
    assert [e.name for e in data["chronicle"]] == ["Blackbanner's Toll", "Relic of the Old Shrine"]
    assert data["chronicle"][0].status == "abandoned"  # failed + reason=abandoned
    assert data["chronicle"][1].status == "completed"


# --------------------------------------------------------------------------------------
# 3. Render: sections draw readable lines incl. stall banner + empty states
# --------------------------------------------------------------------------------------
@pytest.mark.parametrize("size", [(1024, 576), (1920, 1080)])
def test_render_active_section_lines(size):
    panel = QuestJournalPanel(*size)
    panel.open()
    stalled = SimpleNamespace(
        chain_id=3, chain_type="relic_of_the_old_shrine", name="Relic of the Old Shrine",
        status="active", stall_reason="hero_captured",
        assigned_hero_id="hero_1", current_phase_title="Recover the Relic",
        target_name="Ancient Ruins", target_position=(320.0, 160.0),
        phases=(_phase("collect", "Recover the Relic", "active", started_ms=100_000),),
    )
    state = _game_state(chains=(stalled,))
    surface = pygame.Surface(size)
    lines = panel.render(surface, state)
    joined = "\n".join(lines)
    assert "Quest Journal" in joined
    assert "Active (1)" in joined and "Offered (0)" in joined and "Chronicle (0)" in joined
    assert "Relic of the Old Shrine [Stalled]" in joined
    assert "Hero: Aldous" in joined
    assert "Reward: $180" in joined
    assert "Objective: Recover the Relic - Ancient Ruins" in joined
    assert "STALLED - the hero was captured" in joined
    assert any(line.startswith("NOW Recover the Relic") for line in lines)
    assert "Abandon" in lines and "Center target" in lines
    # Interactive rects registered for hero / center / abandon.
    assert panel._hero_rects and panel._center_rects and panel._abandon_rects


def test_render_empty_states_per_tab():
    panel = QuestJournalPanel(1024, 576)
    panel.open()
    state = _game_state()
    surface = pygame.Surface((1024, 576))
    for section, text in (
        ("active", "No quests underway"),
        ("offered", "Nothing on offer"),
        ("chronicle", "No resolved quests yet"),
    ):
        panel.section = section
        lines = panel.render(surface, state)
        assert any(text in line for line in lines), section


# --------------------------------------------------------------------------------------
# 4. Clicks: tabs, hero select+center, center target, confirm-click Abandon
# --------------------------------------------------------------------------------------
def _rendered_panel(state, size=(1280, 720)):
    panel = QuestJournalPanel(*size)
    panel.open()
    surface = pygame.Surface(size)
    panel.render(surface, state)
    return panel, surface


def test_hero_click_selects_and_centers():
    centered = []
    state = _game_state(chains=(_active_chain_snapshot(),))
    state["engine"] = SimpleNamespace(
        center_camera_on_world_pos=lambda x, y: centered.append((x, y)),
        audio_system=None,
    )
    panel, _ = _rendered_panel(state)
    rect, hero_id = panel._hero_rects[0]
    assert hero_id == "hero_1"
    action = panel.handle_click(rect.center, state)
    assert isinstance(action, dict) and action["type"] == "select_hero"
    assert getattr(action["hero"], "name", "") == "Aldous"
    assert centered == [(320.0, 160.0)]
    assert panel.visible is False  # journal closes to show the hero


def test_center_target_click_centers_camera():
    centered = []
    state = _game_state(chains=(_active_chain_snapshot(),))
    state["engine"] = SimpleNamespace(
        center_camera_on_world_pos=lambda x, y: centered.append((x, y)),
        audio_system=None,
    )
    panel, _ = _rendered_panel(state)
    rect, pos = panel._center_rects[0]
    assert panel.handle_click(rect.center, state) is True
    assert centered == [(320.0, 160.0)]
    assert panel.visible is True


def test_abandon_requires_confirm_click_then_routes_to_abandon_chain():
    calls = []
    state = _game_state(chains=(_active_chain_snapshot(),))
    state["sim"].quest_chain_system.abandon_chain = (
        lambda chain_id, event_bus=None, **kw: calls.append((chain_id, event_bus)) or True
    )
    panel, surface = _rendered_panel(state)
    rect, key = panel._abandon_rects[0]
    assert panel.handle_click(rect.center, state) is True
    assert calls == []  # armed, not executed
    assert panel._pending_abandon_key == key
    panel.render(surface, state)  # re-render shows Confirm?
    rect, key = panel._abandon_rects[0]
    assert panel.handle_click(rect.center, state) is True
    assert len(calls) == 1 and calls[0][0] == 1661
    # Clicking elsewhere clears a pending confirm instead of abandoning.
    panel.render(surface, state)
    rect, key = panel._abandon_rects[0]
    panel.handle_click(rect.center, state)
    assert panel._pending_abandon_key == key
    panel.handle_click(panel.modal.get_panel_rect().topleft, state)
    assert panel._pending_abandon_key == ""


def test_simple_quest_abandon_uses_fail_path():
    failed = []
    quest = SimpleNamespace(
        quest_id=9, quest_type="slay_enemy_type", target="goblin", count=5, progress=1,
        reward=60, is_open=False, accepted_by_name="Brina",
    )
    state = _game_state(quests=(quest,))
    state["sim"].quest_system._fail = lambda q, bus, *, reason: failed.append((q, reason))
    panel, surface = _rendered_panel(state)
    rect, key = panel._abandon_rects[0]
    panel.handle_click(rect.center, state)
    panel.render(surface, state)
    rect, key = panel._abandon_rects[0]
    panel.handle_click(rect.center, state)
    assert failed == [(quest, "abandoned")]


def test_tab_clicks_switch_sections_and_outside_click_closes():
    state = _game_state(chains=(_active_chain_snapshot(),))
    panel, _ = _rendered_panel(state)
    assert panel.handle_click(panel.tab_rects["chronicle"].center, state) is True
    assert panel.section == "chronicle"
    assert panel.handle_click((2, 2), state) is True  # outside -> close, consumed
    assert panel.visible is False


# --------------------------------------------------------------------------------------
# 5. Real key routing: J toggles, ESC closes before the pause menu
# --------------------------------------------------------------------------------------
def test_j_and_esc_key_routing_through_real_input_path():
    from game.engine import GameEngine
    from game.input_manager import InputEvent

    engine = GameEngine(headless=False, headless_ui=True)
    try:
        journal = engine.hud.quest_journal
        assert journal.visible is False
        engine.input_handler.handle_keydown(InputEvent(type="KEYDOWN", key="j"))
        assert journal.visible is True
        engine.input_handler.handle_keydown(InputEvent(type="KEYDOWN", key="j"))
        assert journal.visible is False
        engine.input_handler.handle_keydown(InputEvent(type="KEYDOWN", key="j"))
        assert journal.visible is True
        engine.input_handler.handle_keydown(InputEvent(type="KEYDOWN", key="esc"))
        assert journal.visible is False
        assert getattr(engine.pause_menu, "visible", False) is False  # ESC consumed
        # HUD click routing: open journal, a click inside is consumed.
        journal.open()
        surface = pygame.Surface((1024, 576))
        state = engine.get_game_state()
        journal.render(surface, state)
        action = engine.hud.handle_click(journal.modal.get_panel_rect().center, state)
        assert action == "quest_journal_click"
    finally:
        pygame.quit()


def test_help_overlay_lists_journal_hotkey():
    from game.ui.hud import HUD

    hud = HUD(1024, 576)
    hud.show_help = True
    hud._render_help(pygame.Surface((1024, 576)), origin=(0, 0))
    # The cache is built from the lines list; rebuild logic keeps the J line.
    assert hud._help_panel_cache is not None
    # (text content asserted via source constant — the render is cached pixels)
    import inspect
    from game.ui import hud as hud_module
    assert "J Quest Journal" in inspect.getsource(hud_module.HUD._render_help)


# --------------------------------------------------------------------------------------
# 6. Create Quest modal: creation only + Journal link + chain descriptions
# --------------------------------------------------------------------------------------
def test_create_modal_shows_journal_summary_and_opens_journal():
    journal = QuestJournalPanel(1024, 768)
    engine = SimpleNamespace(hud=SimpleNamespace(quest_journal=journal), audio_system=None)
    state = _game_state(chains=(_active_chain_snapshot(),))
    panel = QuestCreatePanel(1024, 768)
    panel.open(SimpleNamespace(entity_id="post", center_x=0.0, center_y=0.0),
               {"sim": state["sim"], "engine": engine, "world": None})
    surface = pygame.Surface((1024, 768))
    panel.render(surface, economy=SimpleNamespace(player_gold=500))
    assert panel.journal_rect is not None
    assert panel._board is None  # embedded ledger is gone (creation only)
    # Chain description lines read def fields with fallbacks (reward from def).
    summary = panel._story_chain_summary("relic_of_the_old_shrine", "Relic")
    assert "Relic:" in summary and "$180" in summary and "Best for" in summary
    # wk165 def fields win when present.
    panel._sim.quest_chain_system.get_definition = lambda ct: SimpleNamespace(
        description="March on the toll gate", reward_profile=SimpleNamespace(gold=520),
        prerequisite_text="a scouted fortress", recommended_strength_text="level 5+",
        difficulty_tier=5,
    )
    summary = panel._story_chain_summary("blackbanners_toll", "Blackbanner")
    assert summary == "Blackbanner: March on the toll gate | $520 | Needs a scouted fortress | Best for level 5+"
    # The link closes the modal and opens the Journal.
    panel.handle_click(panel.journal_rect.center, SimpleNamespace(player_gold=500))
    assert panel.visible is False
    assert journal.visible is True


def test_format_sim_duration_units():
    assert format_sim_duration(5_000) == "5s"
    assert format_sim_duration(65_000) == "1m 05s"
    assert format_sim_duration(3_780_000) == "1h 03m"
    assert format_sim_duration(None) == "-"
