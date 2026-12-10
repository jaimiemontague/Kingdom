"""WK159 W7 UI — typed-bounty UX, Decrees chip/panel, income legibility.

Covers hit-tests, state routing, and the defensive-absence contract: every
new control renders layout-complete and disabled-with-reason while the W7
engine seams are missing, and binds to the landed seam names
(sim.resolve_typed_bounty_target / sim.activate_decree / game_state
read-models) when they exist.
"""

from types import SimpleNamespace
from unittest.mock import Mock

import pygame
import pytest

from config import BOUNTY_REWARD_LOW, BOUNTY_REWARD_MED, BOUNTY_REWARD_HIGH, COLOR_GOLD, TILE_SIZE
from game.ui import sovereign_seams
from game.ui.hud import HUD


@pytest.fixture(autouse=True)
def pygame_ready(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield
    pygame.quit()


def _armed_state(size, *, engine=None, gold=1000, reward=BOUNTY_REWARD_LOW, **extra):
    state = {
        "heroes": [], "bounties": [], "gold": gold,
        "placing_bounty": True, "pending_bounty_reward": reward,
        "ui_cursor_pos": (size[0] // 2, size[1] // 2),
    }
    if engine is not None:
        state["engine"] = engine
    state.update(extra)
    return state


# ---------------------------------------------------------------------------
# Deliverable 1 — reward-tier picker + armed cursor label
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("size", [(1920, 1080), (1024, 576)])
def test_tier_popover_renders_all_tiers_and_rearms_for_free(size):
    hud = HUD(*size)
    engine = SimpleNamespace(input_handler=SimpleNamespace(arm_bounty_placement=Mock()))
    state = _armed_state(size, engine=engine)
    surface = pygame.Surface(size)
    hud.render(surface, state)

    assert set(hud.bounty_tier_rects) == {BOUNTY_REWARD_LOW, BOUNTY_REWARD_MED, BOUNTY_REWARD_HIGH}
    panel = hud._bounty_tier_panel_rect
    assert panel is not None and surface.get_rect().contains(panel)
    # Layering: never over the speed control, the armed-placement banner, or
    # the Bounty button's armed gold outline (committed evaluation contract).
    assert not panel.colliderect(hud._speed_rect)
    if hud._placing_banner_rect is not None:
        assert not panel.colliderect(hud._placing_banner_rect)
    bounty = hud._command_bar.bounty_button_rect()
    assert not panel.colliderect(bounty)
    assert surface.get_at(bounty.topleft)[:3] == COLOR_GOLD

    chip = hud.bounty_tier_rects[BOUNTY_REWARD_MED]
    assert hud.handle_click(chip.center, state) == "placement_hint_click"
    engine.input_handler.arm_bounty_placement.assert_called_once_with(BOUNTY_REWARD_MED)
    # Chips are HUD chrome: an armed click there may never become a paid placement.
    assert hud.virtual_pointer_in_hud_chrome(chip.center, surface, state)


def test_tier_popover_absent_when_not_armed():
    hud = HUD(1024, 576)
    surface = pygame.Surface((1024, 576))
    hud.render(surface, {"heroes": [], "bounties": []})
    assert hud.bounty_tier_rects == {}
    assert hud._bounty_tier_panel_rect is None


def test_cursor_label_prefers_the_landed_sim_resolver_seam():
    hud = HUD(1024, 576)
    resolver = Mock(return_value={
        "kind": "attack_lair", "eligible": True, "reason": None,
        "cost": 90, "affordable": True, "target_id": "L1",
        "target_type": "goblin_camp", "target_x": 100.0, "target_y": 100.0,
    })
    engine = SimpleNamespace(
        sim=SimpleNamespace(resolve_typed_bounty_target=resolver),
        pointer_world_xy=lambda pos: (100.0, 100.0),
        input_handler=SimpleNamespace(arm_bounty_placement=Mock()),
    )
    state = _armed_state((1024, 576), engine=engine, sim=engine.sim, reward=BOUNTY_REWARD_MED)
    hud.render(pygame.Surface((1024, 576)), state)

    probe = hud.last_bounty_probe
    assert probe is not None and probe["source"] == "seam"
    assert probe["kind"] == "attack"
    assert probe["cost"] == 90  # tier-scaled lair cost from the resolver
    assert probe["target_id"] == "L1"
    assert probe["eligible"] is True
    resolver.assert_called_with(100.0, 100.0)


def _lair(gx, gy, *, discovered=True):
    return SimpleNamespace(
        grid_x=gx, grid_y=gy, size=(2, 2), hp=250, is_lair=True,
        stash_gold=90, is_discovered=discovered, building_type="goblin_camp",
        entity_id="lair-1", center_x=(gx + 1) * TILE_SIZE, center_y=(gy + 1) * TILE_SIZE,
    )


def _own_building(gx, gy, *, under_attack=False):
    return SimpleNamespace(
        grid_x=gx, grid_y=gy, size=(2, 2), hp=300, is_neutral=False, is_poi=False,
        is_lair=False, building_type="farm", entity_id="b-1",
        center_x=(gx + 1) * TILE_SIZE, center_y=(gy + 1) * TILE_SIZE,
        is_under_attack=under_attack,
    )


def test_local_fallback_attack_defend_and_reasons():
    wx, wy = 10 * TILE_SIZE + 5, 10 * TILE_SIZE + 5

    # Discovered lair -> ATTACK eligible.
    info = sovereign_seams.probe_bounty_target(
        {"buildings": [_lair(10, 10)], "gold": 500}, wx, wy, 60)
    assert (info["kind"], info["eligible"], info["source"]) == ("attack", True, "local")

    # Undiscovered lair reads as plain ground (fog-honest, mirrors the engine resolver).
    info = sovereign_seams.probe_bounty_target(
        {"buildings": [_lair(10, 10, discovered=False)], "gold": 500}, wx, wy, 60)
    assert (info["kind"], info["eligible"]) == ("explore", True)

    # Own threatened building -> DEFEND eligible.
    info = sovereign_seams.probe_bounty_target(
        {"buildings": [_own_building(10, 10, under_attack=True)], "gold": 500}, wx, wy, 60)
    assert (info["kind"], info["eligible"]) == ("defend", True)

    # Own safe building -> explore drop with a "not threatened" hint.
    info = sovereign_seams.probe_bounty_target(
        {"buildings": [_own_building(10, 10)], "gold": 500}, wx, wy, 60)
    assert (info["kind"], info["eligible"]) == ("explore", True)
    assert "not threatened" in info["hint"].lower()

    # Can't afford blocks any kind with the reason.
    info = sovereign_seams.probe_bounty_target(
        {"buildings": [_lair(10, 10)], "gold": 10}, wx, wy, 60)
    assert info["eligible"] is False
    assert info["reason"].startswith("Can't afford")


def test_seam_duplicate_and_out_of_bounds_reasons_are_humanized():
    sim = SimpleNamespace(resolve_typed_bounty_target=lambda x, y: {
        "kind": "attack_lair", "eligible": False, "reason": "duplicate_bounty",
        "target_id": "L1", "target_type": "goblin_camp",
    })
    info = sovereign_seams.probe_bounty_target({"sim": sim, "gold": 500}, 1.0, 2.0, 60)
    assert info["eligible"] is False
    assert info["reason"] == "Already has a bounty"

    sim = SimpleNamespace(resolve_typed_bounty_target=lambda x, y: {
        "kind": None, "eligible": False, "reason": "out_of_bounds",
    })
    info = sovereign_seams.probe_bounty_target({"sim": sim, "gold": 500}, -5.0, 2.0, 60)
    assert info["reason"] == "Out of bounds"


# ---------------------------------------------------------------------------
# Deliverable 4 — Decrees chip + panel
# ---------------------------------------------------------------------------

def _decree_state(**over):
    state = {
        "enabled": True, "known": True, "decree_id": "call_to_arms",
        "name": "Call to Arms", "player_copy": "Rally the realm.",
        "cost": 40, "duration_ms": 30_000, "cooldown_ms": 90_000,
        "active": False, "remaining_ms": 0, "cooldown_remaining_ms": 0,
        "affordable": True, "threat_present": True,
        "can_activate": True, "reason": None,
    }
    state.update(over)
    return state


@pytest.mark.parametrize("size", [(1920, 1080), (1024, 576)])
def test_decrees_chip_toggles_panel_and_is_chrome(size):
    hud = HUD(*size)
    surface = pygame.Surface(size)
    state = {"heroes": [], "bounties": []}
    hud.render(surface, state)
    chip = hud._top_bar.decrees_rect
    assert chip is not None
    assert chip.right < hud._top_bar.quit_rect.left  # never under Quit

    assert hud.handle_click(chip.center, state) == "placement_hint_click"
    assert hud.decree_panel.visible
    hud.render(surface, state)
    panel = hud.decree_panel.panel_rect
    assert panel is not None and surface.get_rect().contains(panel)
    assert panel.top >= hud.top_bar_height  # anchored below the top bar
    assert hud.virtual_pointer_in_hud_chrome(panel.center, surface, state)
    assert hud.virtual_pointer_in_hud_chrome(chip.center, surface, state)

    # Seams absent -> pending: the Call button holds no live hit-rect action.
    assert hud.decree_panel._call_button_enabled is False
    assert hud.decree_panel._last_state["reason"] == sovereign_seams.PENDING_REASON

    # Click outside closes and is consumed.
    outside = (panel.left - 20, panel.bottom + 40)
    assert hud.handle_click(outside, state) == "placement_hint_click"
    assert not hud.decree_panel.visible


def test_decree_call_button_issues_through_the_landed_seam():
    hud = HUD(1024, 576)
    surface = pygame.Surface((1024, 576))
    activate = Mock(return_value={"ok": True})
    engine = SimpleNamespace(sim=SimpleNamespace(activate_decree=activate))
    state = {"heroes": [], "bounties": [], "engine": engine,
             "decree_state": _decree_state()}
    hud.decree_panel.open()
    hud.render(surface, state)
    assert hud.decree_panel._call_button_enabled is True
    assert hud.handle_click(hud.decree_panel.call_button_rect.center, state) == "placement_hint_click"
    activate.assert_called_once()


@pytest.mark.parametrize("over,expect_enabled,expect_fragment", [
    ({"active": True, "remaining_ms": 12_000}, False, "ACTIVE"),
    ({"can_activate": False, "reason": "cooldown", "cooldown_remaining_ms": 55_000}, False, "Cooldown"),
    ({"can_activate": False, "reason": "no_threat"}, False, "No active threat"),
    ({"can_activate": False, "reason": "insufficient_gold"}, False, "Not enough gold"),
])
def test_decree_panel_states_disable_with_reason(over, expect_enabled, expect_fragment):
    hud = HUD(1024, 576)
    engine = SimpleNamespace(sim=SimpleNamespace(activate_decree=Mock()))
    state = {"heroes": [], "bounties": [], "engine": engine,
             "decree_state": _decree_state(**over), "sim_now_ms": 1000}
    hud.decree_panel.open()
    hud.render(pygame.Surface((1024, 576)), state)
    assert hud.decree_panel._call_button_enabled is expect_enabled
    normalized = hud.decree_panel._last_state
    if over.get("active"):
        assert normalized["active"] is True and normalized["remaining_s"] == 12
    else:
        assert normalized["available"] is False


# ---------------------------------------------------------------------------
# Deliverable 3 — income/min + pending stash + coin toast
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("size", [(1920, 1080), (1024, 576)])
def test_income_and_stash_readouts_track_the_landed_read_models(size):
    hud = HUD(*size)
    surface = pygame.Surface(size)
    hud.render(surface, {"heroes": [], "bounties": [],
                         "income_per_min": 12, "pending_tax_gold": 34})
    assert hud._top_bar.income_rect is not None
    assert hud._top_bar.stash_rect is not None
    assert "Delivered tax" in hud._top_bar._income_tooltip_text
    assert "Undelivered tax" in hud._top_bar._stash_tooltip_text

    # Seams absent -> layout-complete dimmed readouts with pending tooltips.
    hud.render(surface, {"heroes": [], "bounties": []})
    assert hud._top_bar.income_rect is not None
    assert "awaiting engine support" in hud._top_bar._income_tooltip_text
    # pending-stash local fallback is None without buildings -> pending text
    assert "awaiting engine support" in hud._top_bar._stash_tooltip_text


def test_pending_stash_local_fallback_sums_sim_truth():
    gs = {
        "buildings": [SimpleNamespace(stored_tax_gold=11), SimpleNamespace(stored_tax_gold=7)],
        "sim": SimpleNamespace(tax_collectors=[SimpleNamespace(carried_gold=5)]),
    }
    assert sovereign_seams.read_pending_stash(gs) == (23, "local")
    assert sovereign_seams.read_pending_stash({"pending_tax_gold": 99}) == (99, "seam")


def test_coin_toast_subscribes_by_name_and_never_uses_the_banner_lane():
    from game.sim.timebase import set_sim_now_ms

    set_sim_now_ms(0)
    hud = HUD(1024, 576)
    subscriptions = {}
    bus = SimpleNamespace(subscribe=lambda name, fn: subscriptions.setdefault(name, fn))
    sim = SimpleNamespace(event_bus=bus)
    surface = pygame.Surface((1024, 576))
    hud.render(surface, {"heroes": [], "bounties": [], "sim": sim, "sim_now_ms": 0})
    assert sovereign_seams.TAX_DELIVERED_EVENT in subscriptions

    subscriptions["tax_delivered"]({"amount": 36, "x": 50.0, "y": 60.0})
    assert len(hud._coin_toasts) == 1
    hud.render(surface, {"heroes": [], "bounties": [], "sim": sim, "sim_now_ms": 200})
    assert len(hud._coin_toasts) == 1          # alive within TTL
    assert hud._wave_toast_text is None        # banner lane untouched

    hud.render(surface, {"heroes": [], "bounties": [], "sim": sim, "sim_now_ms": 60_000})
    assert hud._coin_toasts == []              # expired


def test_zero_or_negative_tax_amounts_never_toast():
    hud = HUD(1024, 576)
    hud._on_tax_delivered({"amount": 0})
    hud._on_tax_delivered({"amount": -5})
    hud._on_tax_delivered({})
    assert hud._coin_toasts == []


# ---------------------------------------------------------------------------
# WK159 fold-in — legacy top-bar boss text panel retired (W8 alert-pack bar)
# ---------------------------------------------------------------------------

def test_legacy_top_bar_boss_panel_retired_for_alert_pack_bar():
    hud = HUD(1024, 576)
    snapshot = SimpleNamespace(
        name="Ashwing the Red", boss_type="dragon", status="active",
        hp_pct=0.62, current_phase="air", current_phase_title="Air And Fire",
        latest_telegraph="fire_breath",
    )
    sim = SimpleNamespace(boss_encounter_system=SimpleNamespace(
        get_active_boss_snapshots=lambda: (snapshot,),
        get_active_elite_snapshots=lambda: (),
    ))
    surface = pygame.Surface((1024, 576))
    hud.render(surface, {"heroes": [], "bounties": [], "sim": sim})
    # Even with a live boss snapshot the legacy 16px text panel stays retired;
    # the W8 alert-pack top-center HP bar owns boss display now.
    assert hud._top_bar.boss_panel_rect is None
    # Income/stash chips live INSIDE the top bar — vertically clear of the
    # top-center boss-bar zone (which starts at top_bar_height + 6).
    for rect in (hud._top_bar.income_rect, hud._top_bar.stash_rect):
        assert rect is not None and rect.bottom <= hud.top_bar_height


# ---------------------------------------------------------------------------
# WK159 fold-in (wk162) — W10 onboarding render wiring owned by hud.py
# ---------------------------------------------------------------------------

def test_w10_onboarding_modules_wired_and_clear_of_top_bar_additions():
    from game.sim.timebase import set_sim_now_ms

    set_sim_now_ms(20_000)
    hud = HUD(1024, 576)
    hud._session_start_ms = 0
    surface = pygame.Surface((1024, 576))
    state = {"heroes": [], "bounties": []}
    hud.render(surface, state)

    assert hud.royal_objectives is not None
    rect = hud.royal_objectives.panel_rect(surface, hud.top_bar_height)
    assert rect.top >= hud.top_bar_height          # below the bar: clear of income chips
    assert not rect.colliderect(hud._top_bar.decrees_rect)
    assert surface.get_rect().contains(rect)

    assert hud._hire_nudge is not None
    assert hud._hire_nudge.active(hud, state) is True  # 8s+ with zero heroes

    assert hud.help_chip is not None and hud.help_chip.rect is not None
    assert hud.help_chip.rect.top >= hud.top_bar_height
    assert not hud.help_chip.rect.colliderect(hud._top_bar.decrees_rect)

    # The nudge latches off at the first hero and never returns.
    state_with_hero = {"heroes": [SimpleNamespace(hero_id="h1")], "bounties": []}
    assert hud._hire_nudge.active(hud, state_with_hero) is False
    assert hud._hire_nudge.active(hud, state) is False

    # Objectives yield while the decree panel claims their corner.
    hud.decree_panel.open()
    hud.render(surface, state)  # modal_visible path must not raise


# ---------------------------------------------------------------------------
# Defensive absence — nothing may raise with no engine/seams at all
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("size", [(1920, 1080), (1024, 576)])
def test_every_new_surface_renders_without_engine(size):
    hud = HUD(*size)
    surface = pygame.Surface(size)
    hud.decree_panel.open()
    hud._on_tax_delivered({"amount": 12})
    state = _armed_state(size)  # no engine key at all
    hud.render(surface, state)
    hud.render(surface, {"heroes": [], "bounties": []})
    # Clicks on the new chrome stay consumed even with nothing bound.
    hud.render(surface, state)
    chip = hud.bounty_tier_rects[BOUNTY_REWARD_HIGH]
    assert hud.handle_click(chip.center, state) == "placement_hint_click"
