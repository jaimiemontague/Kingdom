"""
Presentation shell for the running match: window/pygame, main loop, HUD, audio, and VFX.

The architecture refactor (see ``.cursor/plans/master_plan_architecture_refactor.md``) calls this
role *PresentationLayer*. The public class name remains ``GameEngine`` for import compatibility
with existing code and tests; it composes :class:`game.sim_engine.SimEngine` (``self.sim``) for
all simulation state and ticking.
"""
import os
import time
import pygame
from dataclasses import dataclass
from typing import TYPE_CHECKING
from config import (
    WINDOW_WIDTH, WINDOW_HEIGHT, FPS, TILE_SIZE,
    LAIR_BOUNTY_COST,
    BOUNTY_REWARD_LOW,
    BOUNTY_REWARD_MED,
    BOUNTY_REWARD_HIGH,
    EARLY_PACING_NUDGE_MODE,
    DETERMINISTIC_SIM,
    SIM_TICK_HZ,
    SIM_SEED,
    DEFAULT_BORDERLESS,
    DEFAULT_SPEED_TIER,
    CONVERSATION_COOLDOWN_MS,
    CONVERSATION_HISTORY_LIMIT,
)
from game.graphics.vfx import VFXSystem
from game.audio.audio_system import AudioSystem
from game.world import World, Visibility

from game.entities import Castle, Hero, TaxCollector, Peasant, Guard
from game.systems import CombatSystem, EconomySystem, EnemySpawner, BountySystem, LairSystem, NeutralBuildingSystem
from game.systems.buffs import BuffSystem
from game.ui import HUD, BuildingMenu, DebugPanel, BuildingPanel, DevToolsPanel
from game.ui.building_list_panel import BuildingListPanel
from game.ui.pause_menu import PauseMenu
from game.ui.build_catalog_panel import BuildCatalogPanel
from game.game_commands import EngineCommandHub
from game.presentation.selection_state import SelectionState
from game.input_handler import InputHandler
from game.display_manager import DisplayManager
from game.building_factory import BuildingFactory
from game.cleanup_manager import CleanupManager
from game.events import EventBus, GameEventType
from game.logging import get_logger
from game.types import BountyType, HeroClass
from game.graphics.pygame_renderer import PygameRenderer, PygameWorldRenderContext
from game.graphics.renderers import RendererRegistry
from game.sim.timebase import get_time_multiplier, set_time_multiplier
from ai.context_builder import ContextBuilder

from game.input_manager import InputManager
from game.sim_engine import SimEngine
from game.engine_facades.camera_display import EngineCameraDisplay
from game.engine_facades.combat_feedback import CombatPresentationBridge
from game.engine_facades.render_coordinator import EngineRenderCoordinator

if TYPE_CHECKING:
    from game.sim.snapshot import (
        PresentationFrameState,
        RenderSnapshot,
        SimStateSnapshot,
    )

@dataclass(frozen=True)
class GameOutcome:
    """WK160 item 5 — the single per-session outcome record.

    Latched exactly once per session by :meth:`GameEngine._latch_outcome`
    (defeat on ``castle_destroyed``; victory only through the explicit
    :meth:`GameEngine.record_victory` seam — no data-driven scenario goals
    exist yet, see docs/scenarios.md). All fields are primitives captured at
    latch time so the record stays valid across sim teardown and Restart.
    """

    result: str                      # "defeat" | "victory"
    reason: str                      # e.g. "castle_destroyed", goal id
    sim_time_ms: int                 # authoritative survived time (sim clock)
    heroes_lost: tuple = ()          # dicts: name / hero_class / level / killer
    bosses_slain: tuple = ()         # display names
    gold_taxes: int = 0              # economy.total_tax_collected at latch
    gold_treasury: int = 0           # economy.player_gold at latch
    quests_completed: int = 0
    quests_failed: int = 0


class _SessionOutcomeStats:
    """WK160: presentation-side session tallies feeding the GameOutcome record.

    Subscribes (additively, by event name, defensive on payload shape) to the
    sim bus. Pure observer: never mutates sim state, so it is inert for the
    WK67 digest. ``bind`` to a NEW bus resets the tallies and leaves handlers
    on any previous bus inert (the hud_notifications re-bind pattern).
    """

    EVENTS = (
        "hero_died", "boss_defeated",
        "quest_completed", "quest_failed",
        "quest_chain_completed", "quest_chain_failed",
    )

    def __init__(self) -> None:
        self._bus = None
        self.reset()

    def reset(self) -> None:
        self.heroes_lost: list[dict] = []
        self.bosses_slain: list[str] = []
        self.quests_completed = 0
        self.quests_failed = 0

    def bind(self, bus) -> None:
        if bus is None or self._bus is bus:
            return
        self._bus = bus
        self.reset()
        for event_type in self.EVENTS:
            bus.subscribe(event_type, lambda event, bound=bus: (
                self._on_event(event) if self._bus is bound else None
            ))

    def _on_event(self, event: dict) -> None:
        kind = str(event.get("type", ""))
        if kind == "hero_died":
            self.heroes_lost.append({
                "name": str(event.get("name") or event.get("hero_name") or "A hero"),
                "hero_class": str(event.get("hero_class") or ""),
                "level": int(event.get("level", 0) or 0),
                "killer": str(event.get("killer_type") or ""),
            })
        elif kind == "boss_defeated":
            self.bosses_slain.append(str(event.get("name") or event.get("boss_type") or "Boss"))
        elif kind.endswith("completed"):
            self.quests_completed += 1
        elif kind.endswith("failed"):
            self.quests_failed += 1


class GameEngine:
    """
    PresentationLayer implementation: wraps ``SimEngine``, owns pygame display, input, HUD, and the
    main loop; sim logic lives on ``self.sim``.
    """
    
    def __init__(
        self,
        early_nudge_mode: str | None = None,
        input_manager: InputManager | None = None,
        headless: bool = False,
        headless_ui: bool = False,
        *,
        playtest_start: bool = False,
    ):
        self.headless = headless
        self.headless_ui = headless_ui
        self.playtest_start = bool(playtest_start) or os.environ.get("KINGDOM_PLAYTEST_START", "").strip() == "1"
        pygame.init()
        pygame.font.init()
        
        self.input_manager = input_manager

        # Stage 2: simulation core moved into SimEngine.
        self.sim = SimEngine(early_nudge_mode=early_nudge_mode)

        # WK63: Presentation-owned selection state (stores entity IDs, not object refs).
        self.selection = SelectionState()

        # Camera dt is presentation-owned (camera moves independently of sim tick rate).
        self._camera_dt = 0.0

        # Fixed-rate simulation accumulator (decouples sim Hz from render Hz).
        self._sim_accumulator = 0.0
        
        # Camera state (always needed for simulation coordinate queries)
        self.camera_x = 0
        self.camera_y = 0
        # Ursina: last floor-ray hit in sim pixels (see ursina_app._engine_screen_pos_for_pointer).
        # EditorCamera pans/orbits in world space; engine.camera_x/y follow the 2D scroll path — mixing
        # them breaks placement/selection unless we prefer this ray hit when present.
        self._ursina_pointer_world_sim: tuple[float, float] | None = None
        self.zoom = 1.0
        self.default_zoom = 1.0
        self.clock = pygame.time.Clock()
        self.running = True
        self.paused = False
        self._castle_loss_handled = False
        # WK160 item 5: one GameOutcome record per session + Restart plumbing.
        self.outcome: GameOutcome | None = None
        self._pending_restart = False
        self._session_stats = _SessionOutcomeStats()
        self._session_stats.bind(self.event_bus)
        # UI-only members; replaced in the UI branch below (None when headless).
        self.defeat_modal = None
        self.alert_pack = None
        self.welcome_card = None
        self._combat_presentation = CombatPresentationBridge()
        # Presentation preference, retained for this session like display/audio settings.
        self.combat_numbers_enabled = os.environ.get("KINGDOM_COMBAT_NUMBERS", "1").strip().lower() not in (
            "0", "false", "off", "no",
        )
        self._combat_numbers_callback = None
        self.event_bus.subscribe("*", self._session_guarded(self._capture_combat_presentation_event))
        self.event_bus.subscribe(
            GameEventType.CASTLE_DESTROYED, self._session_guarded(self._on_castle_destroyed_event)
        )

        # Universal command/chat input (opened with Enter key)
        self._command_mode = False
        self._command_buffer = ""

        # Perf counters (diagnostic, always safe to init)
        self.show_perf = False
        self._perf_last_ms = 0
        self._perf_pf_calls = 0
        self._perf_pf_failures = 0
        self._perf_pf_total_ms = 0.0
        self._perf_overlay_next_update_ms = 0
        self._perf_overlay_panel = None
        self._perf_overlay_dirty = True
        self._perf_snapshot = {"fps": 0.0, "heroes": 0, "enemies": 0, "peasants": 0, "guards": 0}
        self._perf_events_ms = 0.0
        self._perf_update_ms = 0.0
        self._perf_render_ms = 0.0
        self._last_frame_sim_ticks = 0
        self._last_frame_dt_ms = 0.0
        self._sim_tick_counter = 0
        self._smoothness_frame_times: list[float] = []
        self._smoothness_max_frames = 300

        self.renderer_registry = None if headless and not headless_ui else RendererRegistry()
        self._renderer_prune_accum_s = 0.0

        if not headless and not headless_ui:
            # -----------------------------
            # Display / window mode (WK7: runtime switching)
            # -----------------------------
            initial_mode = "borderless" if DEFAULT_BORDERLESS else "windowed"
            self.display_mode = initial_mode
            self.window_size = (1280, 720)
            self._pending_display_settings: tuple[str, tuple[int, int] | None] | None = None
            self._borderless_drag_active = False
            self._borderless_drag_start_pos = None
            self._borderless_drag_window_offset = None
            self.display_manager = DisplayManager(self)
            # Bootstrap window before EngineCameraDisplay exists (facades created after full UI init).
            self.display_manager.apply_settings(self.display_mode, self.window_size)
            self.screenshot_hide_ui = False
            # WK158 capture hygiene: perf panel is opt-in (F-key toggle / KINGDOM_SHOW_PERF=1), not a shipping default.
            self.show_perf = os.environ.get("KINGDOM_SHOW_PERF", "0") == "1"
            # Render surfaces
            self._view_surface = None
            self._view_surface_size = (0, 0)
            self._scaled_surface = pygame.Surface((self.window_width, self.window_height))
            self._pause_overlay = pygame.Surface((self.window_width, self.window_height), pygame.SRCALPHA)
            self._pause_overlay.fill((0, 0, 0, 128))
            self._pause_font = None
            self._last_ui_cursor_pos = (0, 0)
        elif headless_ui:
            # Virtual screen for Ursina overlay; match UrsinaApp default (windowed, bordered)
            self.display_mode = "windowed"
            self.window_size = (1920, 1080)
            self._pending_display_settings = None
            self._borderless_drag_active = False
            self._borderless_drag_start_pos = None
            self._borderless_drag_window_offset = None
            self.display_manager = None
            self.screenshot_hide_ui = False
            # WK158 capture hygiene: perf panel is opt-in (F-key toggle / KINGDOM_SHOW_PERF=1), not a shipping default.
            self.show_perf = os.environ.get("KINGDOM_SHOW_PERF", "0") == "1"
            self.window_width = 1920
            self.window_height = 1080
            self._view_surface = None
            self._view_surface_size = (0, 0)
            
            # Use SRCALPHA so the background is transparent and Ursina shows through
            self.screen = pygame.Surface((self.window_width, self.window_height), pygame.SRCALPHA)
            self._scaled_surface = pygame.Surface((self.window_width, self.window_height), pygame.SRCALPHA)
            self._pause_overlay = pygame.Surface((self.window_width, self.window_height), pygame.SRCALPHA)
            self._pause_overlay.fill((0, 0, 0, 128))
            self._pause_font = None
            self._last_ui_cursor_pos = (0, 0)
        else:
            # Headless stubs so attribute access doesn't crash
            self.display_mode = "headless"
            self.window_size = (1, 1)
            self._pending_display_settings = None
            self._borderless_drag_active = False
            self._borderless_drag_start_pos = None
            self._borderless_drag_window_offset = None
            self.display_manager = None
            self.screenshot_hide_ui = True
            self.window_width = 1
            self.window_height = 1
            self._view_surface = None
            self._view_surface_size = (0, 0)
            self._scaled_surface = None
            self._pause_overlay = None
            self._pause_font = None
            self.screen = None
        
        # (Sim-owned state moved to self.sim; keep compat via property forwarding below.)

        if not headless or headless_ui:
            # Audio, UI, VFX — only needed for Pygame rendering
            self.audio_system = AudioSystem(enabled=True)
            self.hud = HUD(self.window_width, self.window_height)
            self.micro_view = self.hud._micro_view
            self._last_conversation_request_ms = -CONVERSATION_COOLDOWN_MS
            self._previous_micro_view_mode = None
            self._last_interior_rumble_sim_ms: float | None = None
            self.building_menu = BuildingMenu()
            self.building_list_panel = BuildingListPanel(self.window_width, self.window_height)
            self.debug_panel = DebugPanel(self.window_width, self.window_height)
            self.dev_tools_panel = DevToolsPanel(self.event_bus, self.window_width, self.window_height)
            self.building_panel = BuildingPanel(
                self.window_width,
                self.window_height,
                on_request_ursina_hud_upload=self._request_ursina_hud_upload,
            )
            self.pause_menu = PauseMenu(self.window_width, self.window_height, engine=self, audio_system=self.audio_system, difficulty_system=self.difficulty_system)
            self.build_catalog_panel = BuildCatalogPanel(self.window_width, self.window_height)
            # WK160: outcome modal + alert pack (presentation-only, additive).
            from game.ui.defeat_modal import DefeatModal
            from game.ui.alert_pack import AlertPack
            self.defeat_modal = DefeatModal(self.window_width, self.window_height)
            self.alert_pack = AlertPack()
            self.alert_pack.bind(self.event_bus)
            # W10 welcome card (wiring request honored this round): fully
            # self-gating (KINGDOM_SKIP_WELCOME + auto-skip under
            # DETERMINISTIC_SIM/pytest), so fixtures/digests are untouched.
            try:
                from game.ui.welcome_card import WelcomeCard

                self.welcome_card = WelcomeCard(
                    self.window_width, self.window_height,
                    difficulty_system=self.difficulty_system, engine=self, hud=self.hud,
                )
                self.welcome_card.maybe_open_fresh_session()
            except Exception:
                self.welcome_card = None  # W10 module absent/broken: never fatal
            self.input_handler = InputHandler(EngineCommandHub(self))
            self.cleanup_manager = CleanupManager(self)
            self.vfx_system = VFXSystem()
            self.event_bus.subscribe("*", self._session_guarded(self.audio_system.on_event))
            self.event_bus.subscribe("*", self._session_guarded(self.vfx_system.on_event))
            self.pygame_renderer = PygameRenderer(
                PygameWorldRenderContext(
                    renderer_registry=self.renderer_registry,
                    bounty_system=self.sim.bounty_system,
                    vfx_system=self.vfx_system,
                    building_menu=self.building_menu,
                    building_list_panel=self.building_list_panel,
                    economy=self.sim.economy,
                )
            )
            # WK37 Stage2: bridge sim HUD_MESSAGE events into UI toasts.
            self.event_bus.subscribe(
                GameEventType.HUD_MESSAGE, self._session_guarded(self._on_hud_message_event)
            )
            # WK60: wave event toasts (prominent countdown banner)
            self.event_bus.subscribe("wave_incoming", self._session_guarded(self._on_wave_incoming_event))
            self.event_bus.subscribe("wave_cleared", self._session_guarded(self._on_wave_cleared_event))
            self.hud.bind_event_bus(self.event_bus)
            if hasattr(getattr(self, "hud", None), "_alert_watcher"):
                try:
                    self.hud._alert_watcher.subscribe(self.event_bus)
                except Exception:
                    pass
            # Start ambient loop on game start (audio only if present)
            if self.audio_system is not None:
                self.audio_system.set_ambient("ambient_loop", volume=0.4)
        else:
            # Headless stubs: _NullStub silently absorbs any .method() or .attr access
            class _NullStub:
                """Swallows all attribute access and method calls."""
                def __getattr__(self, name):
                    return _NullStub()
                def __call__(self, *a, **kw):
                    return _NullStub()
                def __bool__(self):
                    return False
                def __iter__(self):
                    return iter([])
            _s = _NullStub()
            self.audio_system = None  # Keep None so event_bus doesn't subscribe
            self.hud = _s
            self.micro_view = _s
            self._last_conversation_request_ms = 0
            self._previous_micro_view_mode = None
            self._last_interior_rumble_sim_ms = None
            self.building_menu = _s
            self.building_list_panel = _s
            self.debug_panel = _s
            self.dev_tools_panel = _s
            self.building_panel = _s
            self.pause_menu = _s
            self.build_catalog_panel = _s
            self.input_handler = None
            self.cleanup_manager = CleanupManager(self)
            self.vfx_system = None
            self.pygame_renderer = None

        # Initialize starting buildings (pure simulation)
        self.sim.setup_initial_state()
        if self.playtest_start:
            from game.sim.playtest_quick_start import apply_playtest_quick_start

            apply_playtest_quick_start(self)
        # Presentation-owned camera framing is handled by setup_initial_state() wrapper.
        self._camera_display = EngineCameraDisplay(self)
        self._render_coordinator = EngineRenderCoordinator(self)

    def _request_ursina_hud_upload(self) -> None:
        """Ursina: mark pygame HUD buffer dirty so the GPU texture re-uploads (e.g. thin building-panel bars)."""
        setattr(self, "_ursina_hud_force_upload", True)

    def _session_guarded(self, callback):
        """WK160: bind a presentation handler to the CURRENT session's bus.

        Bound-method subscriptions live on the bus they were registered with;
        after a Restart the dead session's bus could still be flushed by a
        stale reference and would otherwise drive handlers against the NEW
        session (e.g. re-pausing it with an old castle_destroyed event). The
        returned wrapper no-ops unless the engine's live bus is still the one
        it was registered on (the hud_notifications re-bind pattern).
        """
        bound_bus = self.event_bus

        def _handler(event, _cb=callback, _bus=bound_bus):
            if self.sim.event_bus is _bus:
                _cb(event)

        # Introspection contract: tests/tools identify subscribed handlers by the
        # original bound method (e.g. AudioSystem.on_event); expose it.
        _handler.__wrapped__ = callback
        return _handler

    def _on_hud_message_event(self, event: dict) -> None:
        """Presentation hook: render sim-emitted HUD toasts."""
        try:
            text = event.get("text") or event.get("message") or ""
            color = event.get("color") or (255, 255, 255)
            if text and hasattr(self, "hud") and self.hud:
                self.hud.add_message(str(text), tuple(color))
        except Exception:
            pass

    def _on_castle_destroyed_event(self, event: dict) -> None:
        if getattr(self, "_castle_loss_handled", False):
            return
        self._castle_loss_handled = True
        self.paused = True
        self._ursina_hud_force_upload = True
        # WK160 item 5: latch the session outcome exactly once (the modal shows
        # over the paused world; Restart/Quit are the only ways out).
        self._latch_outcome("defeat", "castle_destroyed")

    # ------------------------------------------------------------------
    # WK160 item 5 — GameOutcome latch + Restart (03-lane outcome seams)
    # ------------------------------------------------------------------

    def _latch_outcome(self, result: str, reason: str) -> None:
        """Record the single per-session GameOutcome and show the modal.

        Idempotent: the first latch wins; later castle events / victory calls
        are no-ops until :meth:`restart_session` clears the record.
        """
        if self.outcome is not None:
            return
        self.outcome = self.build_game_outcome(result, reason)
        self.paused = True
        self._castle_loss_handled = True
        dm = getattr(self, "defeat_modal", None)
        if dm is not None:
            try:
                dm.show(self.outcome, self._outcome_chronicle_rows())
            except Exception:
                get_logger(__name__).exception("WK160 outcome modal show failed")
        self._ursina_hud_force_upload = True

    def build_game_outcome(self, result: str, reason: str) -> "GameOutcome":
        """Capture the outcome stats as primitives (defensive reads only)."""
        stats = self._session_stats
        bosses = list(stats.bosses_slain)
        if not bosses:
            # Fallback read-model: the boss system keeps a defeated list.
            try:
                for boss in getattr(self.sim.boss_encounter_system, "defeated_bosses", ()) or ():
                    bosses.append(str(getattr(boss, "name", "") or getattr(boss, "enemy_type", "") or "Boss"))
            except Exception:
                pass
        economy = getattr(self.sim, "economy", None)
        return GameOutcome(
            result=str(result),
            reason=str(reason),
            sim_time_ms=int(getattr(self.sim, "_sim_now_ms", 0) or 0),
            heroes_lost=tuple(stats.heroes_lost),
            bosses_slain=tuple(bosses),
            gold_taxes=int(getattr(economy, "total_tax_collected", 0) or 0),
            gold_treasury=int(getattr(economy, "player_gold", 0) or 0),
            quests_completed=int(stats.quests_completed),
            quests_failed=int(stats.quests_failed),
        )

    def _outcome_chronicle_rows(self) -> list:
        """Chronicle teaser rows for the modal — reuses the committed Quest
        Journal history read-model (wk165); read-only, no new sim state."""
        try:
            from game.ui.quest_journal_panel import collect_journal_data

            data = collect_journal_data(self.get_game_state())
            return [
                entry for entry in data.get("chronicle", ())
                if str(getattr(entry, "status", "")) in ("completed", "failed", "abandoned")
            ]
        except Exception:
            return []

    def record_victory(self, reason: str = "scenario_goal") -> None:
        """WK160 victory seam. No def-level scenario goals exist yet
        (docs/scenarios.md is still the draft spec), so nothing auto-calls
        this; the scenario layer latches a victory through here when goals
        land. Defeat-only is the shipped behavior this round."""
        self._latch_outcome("victory", str(reason))

    def request_restart(self) -> None:
        """Queue a Restart; applied at the frame-safe point in
        ``lifecycle.tick_simulation`` (mirrors ``_pending_display_settings``)."""
        self._pending_restart = True

    def restart_session(self) -> None:
        """WK160: tear down the dead session and create ONE new seeded session.

        Builds on the WK151 reset contract: ``SimEngine.__init__`` re-applies
        ``set_sim_seed(config.SIM_SEED)`` and runs ``_reset_global_sim_state``
        (entity/quest/bounty ID counters, research unlocks, ambient-AI memory,
        path caches, deterministic AI RNG). Seed derivation is therefore
        IDENTICAL to process start: a restarted session is byte-equal to a
        fresh process launched with the same ``SIM_SEED`` (pinned by
        tests/test_wk68_determinism_reset.py::test_restart_session_matches_fresh_process_digest).

        Presentation side: clears the outcome latch, selection, pending UI/AI
        callbacks (fresh event bus + fresh UI components + fresh AI controller
        instance), VFX/ghost pools (fresh VFXSystem / RendererRegistry), and
        counters. Pause (unpaused, NORMAL speed), audio (ambient restarted) and
        camera (centered on the castle at default zoom) get intentional
        new-session defaults.
        """
        early_mode = getattr(self.sim, "_early_nudge_mode", None)
        old_ai = self.sim.ai_controller
        # W10 welcome-card contract: the difficulty the player picked on the
        # welcome card is a PLAYER choice, not session state — it survives
        # Restart (documented decision; the card itself does NOT reopen).
        old_difficulty = getattr(getattr(self.sim, "difficulty_system", None), "current", None)

        # 1. Drop the old outcome latch + modal FIRST.
        self.outcome = None
        self._pending_restart = False
        self._castle_loss_handled = False
        if self.defeat_modal is not None:
            self.defeat_modal.hide()

        # 2. Presentation state owned by the dead session.
        self.selection = SelectionState()
        self._command_mode = False
        self._command_buffer = ""
        if getattr(self, "input_handler", None) is not None:
            try:
                self.input_handler.cancel_bounty_placement()
            except Exception:
                pass

        # 3. ONE new seeded session (constructor applies the reset contract).
        self.sim = SimEngine(early_nudge_mode=early_mode)
        # Re-apply the player's difficulty pick to the fresh DifficultySystem
        # (same pre-play write the welcome card performed in session one; a
        # default-difficulty session re-applies the default — a no-op, so the
        # wk68 restart digest pin is unaffected).
        if old_difficulty is not None:
            try:
                self.sim.difficulty_system.set_difficulty(old_difficulty)
            except Exception:
                pass

        # 4. Fresh AI controller of the same class/brain — no pending per-hero
        #    callbacks or caches from the old session survive. Falls back to
        #    carrying the old instance if the controller type is non-standard.
        if old_ai is not None:
            try:
                self.sim.ai_controller = type(old_ai)(
                    llm_brain=getattr(old_ai, "llm_brain", None)
                )
            except Exception:
                self.sim.ai_controller = old_ai

        # 5. Engine subscriptions on the NEW bus. Every handler is
        #    session-guarded, so the dead session's bus is inert even if a
        #    stale reference flushes it later.
        self._combat_presentation = CombatPresentationBridge()
        self.event_bus.subscribe("*", self._session_guarded(self._capture_combat_presentation_event))
        self.event_bus.subscribe(
            GameEventType.CASTLE_DESTROYED, self._session_guarded(self._on_castle_destroyed_event)
        )
        self._session_stats.bind(self.event_bus)

        # 6. Frame accumulator + presentation counters.
        self._sim_accumulator = 0.0
        self._camera_dt = 0.0
        self._sim_tick_counter = 0
        self._last_frame_sim_ticks = 0
        self._renderer_prune_accum_s = 0.0
        self._previous_micro_view_mode = None
        self._last_interior_rumble_sim_ms = None

        if self.renderer_registry is not None:
            # Fresh registry drops per-entity renderer instances (incl. death
            # ghosts) from the dead session.
            self.renderer_registry = RendererRegistry()

        # 7. UI rebuild: every component that captured old-session references.
        if not self.headless or self.headless_ui:
            from game.ui.defeat_modal import DefeatModal
            from game.ui.alert_pack import AlertPack

            self.hud = HUD(self.window_width, self.window_height)
            self.micro_view = self.hud._micro_view
            self._last_conversation_request_ms = -CONVERSATION_COOLDOWN_MS
            self.building_menu = BuildingMenu()
            self.building_list_panel = BuildingListPanel(self.window_width, self.window_height)
            self.dev_tools_panel = DevToolsPanel(self.event_bus, self.window_width, self.window_height)
            self.building_panel = BuildingPanel(
                self.window_width,
                self.window_height,
                on_request_ursina_hud_upload=self._request_ursina_hud_upload,
            )
            self.pause_menu = PauseMenu(
                self.window_width, self.window_height, engine=self,
                audio_system=self.audio_system, difficulty_system=self.difficulty_system,
            )
            self.build_catalog_panel = BuildCatalogPanel(self.window_width, self.window_height)
            self.defeat_modal = DefeatModal(self.window_width, self.window_height)
            self.alert_pack = AlertPack()
            self.alert_pack.bind(self.event_bus)
            # W10 welcome card: a RESTARTED session is not a fresh session —
            # the player already chose a difficulty (preserved above), so the
            # card is rebuilt against the new HUD but deliberately NOT opened.
            try:
                from game.ui.welcome_card import WelcomeCard

                self.welcome_card = WelcomeCard(
                    self.window_width, self.window_height,
                    difficulty_system=self.difficulty_system, engine=self, hud=self.hud,
                )
            except Exception:
                self.welcome_card = None
            self.vfx_system = VFXSystem()
            self.pygame_renderer = PygameRenderer(
                PygameWorldRenderContext(
                    renderer_registry=self.renderer_registry,
                    bounty_system=self.sim.bounty_system,
                    vfx_system=self.vfx_system,
                    building_menu=self.building_menu,
                    building_list_panel=self.building_list_panel,
                    economy=self.sim.economy,
                )
            )
            self.event_bus.subscribe(
                GameEventType.HUD_MESSAGE, self._session_guarded(self._on_hud_message_event)
            )
            self.event_bus.subscribe("wave_incoming", self._session_guarded(self._on_wave_incoming_event))
            self.event_bus.subscribe("wave_cleared", self._session_guarded(self._on_wave_cleared_event))
            self.hud.bind_event_bus(self.event_bus)
            try:
                self.hud._alert_watcher.subscribe(self.event_bus)
            except Exception:
                pass
            if self.audio_system is not None:
                self.event_bus.subscribe("*", self._session_guarded(self.audio_system.on_event))
                try:
                    self.audio_system.stop_interior_ambient()
                except Exception:
                    pass
                # Intentional new-session audio default (same as first boot).
                self.audio_system.set_ambient("ambient_loop", volume=0.4)
            self.event_bus.subscribe("*", self._session_guarded(self.vfx_system.on_event))

        # 8. Pause/speed new-session defaults (SimEngine ctor already reset the
        #    sim clock to 0 and the speed tier; mirror the pause flag here).
        self.paused = False
        set_time_multiplier(DEFAULT_SPEED_TIER)

        # 9. Initial sim state + camera framing — same order as process start.
        self.sim.setup_initial_state()
        if self.playtest_start:
            from game.sim.playtest_quick_start import apply_playtest_quick_start

            apply_playtest_quick_start(self)
        try:
            castle = next((b for b in self.buildings if getattr(b, "building_type", None) == "castle"), None)
            self.center_on_castle(reset_zoom=True, castle=castle)
            self.clamp_camera()
        except Exception:
            pass
        self._ursina_hud_force_upload = True

    def _on_wave_incoming_event(self, event: dict) -> None:
        """WK60: Route wave_incoming event to HUD wave toast banner."""
        try:
            if hasattr(self, "hud") and self.hud:
                self.hud.on_wave_incoming(event)
        except Exception:
            pass

    def _on_wave_cleared_event(self, event: dict) -> None:
        """WK60: Route wave_cleared event to HUD wave toast banner."""
        try:
            if hasattr(self, "hud") and self.hud:
                self.hud.on_wave_cleared(event)
        except Exception:
            pass

    # ----- Universal command/chat input (Enter key) -----

    def toggle_command_mode(self) -> None:
        """Flip the command input mode on/off."""
        self._command_mode = not self._command_mode
        if self._command_mode:
            self._command_buffer = ""

    def process_command(self, text: str) -> None:
        """Handle a typed command or chat message from the universal input."""
        from game import console
        return console.process_command(self, text)

    # ---------------------------------------------------------------------
    # Stage 2: backward-compat property forwarding (engine.<x> -> sim.<x>)
    # ---------------------------------------------------------------------
    @property
    def world(self):
        return self.sim.world

    @property
    def event_bus(self):
        return self.sim.event_bus

    @property
    def buildings(self):
        return self.sim.buildings

    @buildings.setter
    def buildings(self, v):
        self.sim.buildings = v

    @property
    def heroes(self):
        return self.sim.heroes

    @heroes.setter
    def heroes(self, v):
        self.sim.heroes = v

    @property
    def enemies(self):
        return self.sim.enemies

    @enemies.setter
    def enemies(self, v):
        self.sim.enemies = v

    @property
    def bounties(self):
        return self.sim.bounties

    @bounties.setter
    def bounties(self, v):
        self.sim.bounties = v

    @property
    def peasants(self):
        return self.sim.peasants

    @peasants.setter
    def peasants(self, v):
        self.sim.peasants = v

    @property
    def guards(self):
        return self.sim.guards

    @guards.setter
    def guards(self, v):
        self.sim.guards = v

    @property
    def peasant_spawn_timer(self):
        return self.sim.peasant_spawn_timer

    @peasant_spawn_timer.setter
    def peasant_spawn_timer(self, v):
        self.sim.peasant_spawn_timer = v

    @property
    def combat_system(self):
        return self.sim.combat_system

    @property
    def economy(self):
        return self.sim.economy

    @property
    def spawner(self):
        return self.sim.spawner

    @property
    def lair_system(self):
        return self.sim.lair_system

    @property
    def neutral_building_system(self):
        return self.sim.neutral_building_system

    @property
    def buff_system(self):
        return self.sim.buff_system

    @property
    def difficulty_system(self):
        return self.sim.difficulty_system

    @property
    def wave_event_system(self):
        return self.sim.wave_event_system

    @property
    def building_factory(self):
        return self.sim.building_factory

    @property
    def bounty_system(self):
        return self.sim.bounty_system

    # --- WK63: Selection properties backed by SelectionState (ID-based lookup) ---

    @property
    def selected_hero(self):
        # WK122: the "hero" slot can hold a Hero, a Guard, or the TaxCollector.
        kind = self.selection.selected_hero_kind
        if kind == "guard":
            sel_id = self.selection.selected_hero_id
            for g in self.sim.guards:
                if getattr(g, "entity_id", None) == sel_id and getattr(g, "is_alive", False):
                    return g
            self.selection.clear_hero()  # stale / dead reference
            return None
        if kind == "tax_collector":
            for tc in self.sim.tax_collectors:
                if tc.entity_id == self.selection.selected_hero_id:
                    return tc
            self.selection.clear_hero()
            return None
        # kind == 'hero' (or None): existing behavior, byte-identical.
        if self.selection.selected_hero_id is None:
            return None
        for h in self.sim.heroes:
            if h.hero_id == self.selection.selected_hero_id:
                return h
        self.selection.clear_hero()  # stale reference
        return None

    @selected_hero.setter
    def selected_hero(self, v):
        # WK122: route Guard / TaxCollector into the shared "hero" slot with a kind tag.
        if v is None:
            self.selection.clear_hero()
        elif isinstance(v, Guard):
            self.selection.select_hero(v.entity_id, kind="guard")
        elif isinstance(v, TaxCollector):
            self.selection.select_hero(v.entity_id, kind="tax_collector")
        else:
            self.selection.select_hero(v.hero_id, kind="hero")

    @property
    def selected_building(self):
        if self.selection.selected_building_id is None:
            return None
        for b in self.sim.buildings:
            if getattr(b, "entity_id", None) == self.selection.selected_building_id:
                return b
        self.selection.selected_building_id = None
        return None

    @selected_building.setter
    def selected_building(self, v):
        if v is None:
            self.selection.clear_building()
        else:
            self.selection.select_building(v.entity_id)

    @property
    def selected_enemy(self):
        if self.selection.selected_enemy_id is None:
            return None
        for e in self.sim.enemies:
            if getattr(e, "entity_id", None) == self.selection.selected_enemy_id:
                return e
        self.selection.selected_enemy_id = None
        return None

    @selected_enemy.setter
    def selected_enemy(self, v):
        if v is None:
            self.selection.clear_enemy()
        else:
            self.selection.select_enemy(v.entity_id)

    @property
    def selected_peasant(self):
        if self.selection.selected_peasant_id is None:
            return None
        for p in self.sim.peasants:
            if getattr(p, "entity_id", None) == self.selection.selected_peasant_id:
                return p
        self.selection.selected_peasant_id = None
        return None

    @selected_peasant.setter
    def selected_peasant(self, v):
        if v is None:
            self.selection.clear_peasant()
        else:
            self.selection.select_peasant(v.entity_id)

    @property
    def ai_controller(self):
        return self.sim.ai_controller

    @ai_controller.setter
    def ai_controller(self, v):
        self.sim.ai_controller = v

    @property
    def tax_collectors(self):
        return self.sim.tax_collectors

    @property
    def tax_collector(self):
        return self.sim.tax_collector

    @tax_collector.setter
    def tax_collector(self, v):
        self.sim.tax_collector = v

    # Sim time + early pacing nudge state (compat: tests and engine methods access these attrs)
    @property
    def _sim_now_ms(self):
        return self.sim._sim_now_ms

    @_sim_now_ms.setter
    def _sim_now_ms(self, v):
        self.sim._sim_now_ms = v

    @property
    def _early_nudge_elapsed_s(self):
        return self.sim._early_nudge_elapsed_s

    @_early_nudge_elapsed_s.setter
    def _early_nudge_elapsed_s(self, v):
        self.sim._early_nudge_elapsed_s = v

    @property
    def _early_nudge_tip_shown(self):
        return self.sim._early_nudge_tip_shown

    @_early_nudge_tip_shown.setter
    def _early_nudge_tip_shown(self, v):
        self.sim._early_nudge_tip_shown = v

    @property
    def _early_nudge_starter_bounty_done(self):
        return self.sim._early_nudge_starter_bounty_done

    @_early_nudge_starter_bounty_done.setter
    def _early_nudge_starter_bounty_done(self, v):
        self.sim._early_nudge_starter_bounty_done = v

    @property
    def _early_nudge_mode(self):
        return self.sim._early_nudge_mode

    @_early_nudge_mode.setter
    def _early_nudge_mode(self, v):
        self.sim._early_nudge_mode = v

    @property
    def _fog_revision(self) -> int:
        return int(getattr(self.sim, "_fog_revision", 0))

    @_fog_revision.setter
    def _fog_revision(self, v: int) -> None:
        self.sim._fog_revision = int(v)

    @property
    def _fog_revealers_snapshot(self):
        return getattr(self.sim, "_fog_revealers_snapshot", None)

    @_fog_revealers_snapshot.setter
    def _fog_revealers_snapshot(self, v) -> None:
        self.sim._fog_revealers_snapshot = v

    def _update_fog_of_war(self) -> None:
        """SimEngine owns the authoritative fog update; keep a thin wrapper for legacy call sites / profilers."""
        self.sim._update_fog_of_war()
        
    def setup_initial_state(self):
        """Backward-compat wrapper (Stage 2): sim owns initial state."""
        self.sim.setup_initial_state()
        try:
            castle = next((b for b in self.buildings if getattr(b, "building_type", None) == "castle"), None)
            self.center_on_castle(reset_zoom=True, castle=castle)
            self.clamp_camera()
        except Exception:
            pass
        
    def handle_events(self):
        """Process input events."""
        if not self.input_manager:
            return
        if self.input_handler is None:
            return
        self.input_handler.process_events()

    def request_display_settings(self, display_mode: str, window_size: tuple[int, int] | None = None):
        """Queue a display mode change to be applied at a safe point (between frames)."""
        self._pending_display_settings = (str(display_mode), window_size)

    def bind_combat_numbers_callback(self, callback):
        """Attach the native renderer and apply the current presentation choice."""
        self._combat_numbers_callback = callback
        if callback is not None:
            callback(self.combat_numbers_enabled)

    def set_combat_numbers_enabled(self, enabled: bool):
        """Change number visibility without changing combat or other effects."""
        self.combat_numbers_enabled = bool(enabled)
        if self._combat_numbers_callback is not None:
            self._combat_numbers_callback(self.combat_numbers_enabled)
    
    def select_building_for_placement(self, building_type: str) -> bool:
        """Select a building type for placement if checks pass."""
        return self.input_handler.select_building_for_placement(building_type)
    
    def handle_keydown(self, event):
        """Handle keyboard input."""
        self.input_handler.handle_keydown(event)
    
    def handle_mousedown(self, event):
        """Handle mouse clicks."""
        self.input_handler.handle_mousedown(event)
    
    def handle_mousemove(self, event):
        """Handle mouse movement."""
        self.input_handler.handle_mousemove(event)
    
    def pointer_world_xy(self, screen_pos: tuple) -> tuple[float, float]:
        """Sim-world (px, py) under the HUD cursor; prefers Ursina floor-ray hit when valid."""
        wptr = getattr(self, "_ursina_pointer_world_sim", None)
        if wptr is not None and getattr(self, "_ursina_viewer", False):
            return float(wptr[0]), float(wptr[1])
        return self.screen_to_world(screen_pos[0], screen_pos[1])

    def try_select_hero(self, screen_pos: tuple) -> bool:
        """Try to select a hero at the given screen position. Returns True if selected."""
        from game.engine_facades import selection
        return selection.try_select_hero(self, screen_pos)

    def try_select_hero_at_world(self, wx: float, wy: float, radius: float = 24.0) -> bool:
        """Pick the closest live hero within ``radius`` px of world position (watch-card map — WK52)."""
        from game.engine_facades import selection
        return selection.try_select_hero_at_world(self, wx, wy, radius)

    def try_select_tax_collector(self, screen_pos: tuple) -> bool:
        """Try to select the tax collector at the given screen position. Returns True if selected. (wk16)"""
        from game.engine_facades import selection
        return selection.try_select_tax_collector(self, screen_pos)

    def try_select_guard(self, screen_pos: tuple) -> bool:
        """Try to select a guard at the given screen position. Returns True if selected."""
        from game.engine_facades import selection
        return selection.try_select_guard(self, screen_pos)

    def try_select_peasant(self, screen_pos: tuple) -> bool:
        """Try to select a peasant at the given screen position. Returns True if selected."""
        from game.engine_facades import selection
        return selection.try_select_peasant(self, screen_pos)

    def try_select_enemy(self, screen_pos: tuple) -> bool:
        """Try to select an enemy at the given screen position. Returns True if selected (WK61)."""
        from game.engine_facades import selection
        return selection.try_select_enemy(self, screen_pos)

    def try_ursina_select_unit_at_screen(self, screen_pos: tuple) -> bool:
        """Ursina-only screen-space unit pick (WK61-R4-BUG-002). Returns True if selected."""
        from game.engine_facades import selection
        return selection.try_ursina_select_unit_at_screen(self, screen_pos)

    def try_select_building(self, screen_pos: tuple) -> bool:
        """Try to select a building at the given screen position. Returns True if selected."""
        from game.engine_facades import selection
        return selection.try_select_building(self, screen_pos)

    def try_hire_hero(self):
        """Try to hire a hero from the selected guild building or auto-locate one."""
        from game.engine_facades import actions
        return actions.try_hire_hero(self)

    def place_building(self, grid_x: int, grid_y: int):
        """Place the selected building."""
        from game.engine_facades import actions
        return actions.place_building(self, grid_x, grid_y)

    def place_bounty(self, screen_pos: tuple[int, int] | None = None, reward: int | None = None):
        """Place a bounty at the current mouse position."""
        from game.engine_facades import actions
        return actions.place_bounty(self, screen_pos=screen_pos, reward=reward)

    def place_goto_flag(self, screen_pos: tuple[int, int] | None = None):
        """Place a Go-To Flag at the current mouse position."""
        from game.engine_facades import actions
        return actions.place_goto_flag(self, screen_pos)

    def update(self, dt: float):
        """Update game state."""
        from game.engine_facades import lifecycle
        return lifecycle.update(self, dt)

    def send_player_message(self, hero, text: str):
        """Send a player message to a hero in conversation (wk14). Queues LLM request and sets chat panel waiting."""
        chat_panel = getattr(self.hud, "_chat_panel", None)
        if not chat_panel:
            return
        llm = getattr(self.ai_controller, "llm_brain", None)
        if not llm:
            return
        from ai.story_dialogue import response

        reply = response(getattr(self.sim, "stories", None), hero, text)
        if reply:
            chat_panel.receive_response(reply)
            return
        now_ms = pygame.time.get_ticks()
        if now_ms - self._last_conversation_request_ms < CONVERSATION_COOLDOWN_MS:
            return
        self._last_conversation_request_ms = now_ms
        history = (getattr(chat_panel, "conversation_history", []) or [])[-CONVERSATION_HISTORY_LIMIT:]
        # WK68 R4 (finishes Move 5): build the conversation prompt context from the
        # read-only AiGameView (NO live sim/world/economy/engine), projected to the
        # legacy context shape ContextBuilder consumes.
        from ai.behaviors.view_compat import view_to_legacy_context

        context = ContextBuilder.build_hero_context(
            hero, view_to_legacy_context(self.sim.build_ai_view())
        )
        llm.request_conversation(chat_panel.request_key, context, history, text)
        chat_panel.request_sent(text, now_ms + CONVERSATION_COOLDOWN_MS)

    def _poll_conversation_response(self):
        """When chat is active, poll LLM for conversation response and push to chat panel (wk14)."""
        chat_panel = getattr(self.hud, "_chat_panel", None)
        llm = getattr(self.ai_controller, "llm_brain", None)
        if not chat_panel or not llm:
            return
        if not getattr(chat_panel, "is_active", lambda: False)():
            return
        hero_target = getattr(chat_panel, "hero_target", None)
        if not hero_target:
            return
        response_dict = llm.get_conversation_response(chat_panel.request_key)
        if response_dict is not None:
            spoken = response_dict.get("spoken_response", response_dict.get("text", "I'm thinking..."))
            tool_action = response_dict.get("tool_action")
            physical_committed = False
            if tool_action:
                from game.sim.direct_prompt_exec import apply_validated_direct_prompt_physical

                # WK68 R4 (finishes Move 5): the chat path consumes the read-only
                # AiGameView (NO live sim/world/economy/engine), not the live UI
                # state dict. build_ai_view exposes exactly the read + command
                # surface this path needs.
                ai_view = self.sim.build_ai_view()
                response_dict["action"] = tool_action
                physical_committed = bool(
                    apply_validated_direct_prompt_physical(
                        self.ai_controller,
                        hero_target,
                        response_dict,
                        ai_view,
                        player_message=chat_panel.last_question,
                        source="chat",
                    )
                )
            direct_feedback = {
                "tool_action": response_dict.get("tool_action"),
                "obey_defy": response_dict.get("obey_defy"),
                "interpreted_intent": response_dict.get("interpreted_intent"),
                "refusal_reason": response_dict.get("refusal_reason"),
                "safety_assessment": response_dict.get("safety_assessment"),
                "physical_committed": physical_committed,
            }
            from ai.story_dialogue import response

            spoken = response(getattr(self.sim, "stories", None), hero_target, getattr(chat_panel, "last_question", ""),
                              spoken or "I'm thinking...", committed=physical_committed)
            chat_panel.receive_response(spoken, direct_feedback=direct_feedback)

    def _prepare_sim_and_camera(self, dt: float) -> bool:
        """Check pause/menu state and update camera. Returns True if sim should tick."""
        from game.engine_facades import lifecycle
        return lifecycle._prepare_sim_and_camera(self, dt)

    # -----------------------------------------------------------------------
    # WK62 Task C: Dead sim-era helpers removed.
    # The following methods were deleted because all authoritative sim logic
    # now lives in SimEngine.update():
    #   _update_ai_and_heroes, _apply_entity_separation,
    #   _update_world_systems, _update_peasants, _update_enemies,
    #   _update_guards, _spawn_enemies, _process_combat,
    #   _route_combat_events, _cleanup_after_combat, _process_bounties,
    #   _update_neutral_systems, _update_buildings
    # tools/ursina_frame_profiler.py references some of these and will need
    # updating to wrap SimEngine methods instead (follow-up ticket).
    # -----------------------------------------------------------------------

    def _update_render_animations(self, dt: float):
        """Advance render-only entity animation state."""
        from game.engine_facades import lifecycle
        return lifecycle._update_render_animations(self, dt)

    def _finalize_update(self, dt: float):
        """Finalize per-frame UI and VFX updates."""
        if self.headless:
            # Flush + VFX: headless sim/observers must still age projectiles so snapshots stay in sync
            # with the pygame path and Ursina (projectile positions depend on vfx.update).
            self._flush_event_bus()
            if self.vfx_system is not None and hasattr(self.vfx_system, "update"):
                try:
                    self._advance_vfx_presentation(dt)
                except Exception:
                    pass
            return
        # wk14: Interior building-under-attack rumble (throttled by sim time)
        from game.ui.micro_view_manager import ViewMode
        from game.events import GameEventType
        from game.sim.timebase import now_ms as sim_now_ms
        if (
            getattr(self.micro_view, "mode", None) == ViewMode.INTERIOR
            and getattr(self.micro_view, "interior_building", None) is not None
            and getattr(self.micro_view.interior_building, "is_under_attack", False)
        ):
            now_ms = float(sim_now_ms())
            last = getattr(self, "_last_interior_rumble_sim_ms", None)
            if last is None or (now_ms - last) >= 3000:
                self.event_bus.emit({"type": GameEventType.INTERIOR_BUILDING_UNDER_ATTACK.value})
                self._last_interior_rumble_sim_ms = now_ms
        self._flush_event_bus()

        # Update HUD
        self.hud.update()

        # Drop renderer instances for entities that no longer exist.
        self._renderer_prune_accum_s += float(dt)
        if self._renderer_prune_accum_s >= 1.0:
            self._renderer_prune_accum_s = 0.0
            self.renderer_registry.prune(
                heroes=self.heroes,
                enemies=self.enemies,
                peasants=self.peasants,
                tax_collectors=self.tax_collectors,
            )

        # Update VFX (after simulation state is updated).
        if self.vfx_system is not None and hasattr(self.vfx_system, "update"):
            try:
                self._advance_vfx_presentation(dt)
            except Exception:
                get_logger(__name__).exception("VFX update/render failed")  # behavior unchanged; now observable

    def _capture_combat_presentation_event(self, event):
        self._combat_presentation.capture(event, self.world, now_ms=int(self.sim._sim_now_ms))

    def _advance_vfx_presentation(self, dt):
        drain = getattr(self.vfx_system, "drain_presentation_events", None)
        if callable(drain):
            self.vfx_system.update(dt, now_ms=int(self.sim._sim_now_ms))
            for event in drain():
                self._capture_combat_presentation_event(event)
        else:  # Legacy VFX/test fixtures retain the update(dt) call contract.
            self.vfx_system.update(dt)

    def _flush_event_bus(self):
        """Flush queued events once per frame after updating listener context."""
        set_particle_mode = getattr(getattr(self, "vfx_system", None), "set_world_particles_enabled", None)
        if callable(set_particle_mode):
            set_particle_mode(not bool(getattr(self, "_ursina_skip_world_render", False)))
        if self.audio_system is not None:
            win_w = int(self.window_width)
            win_h = int(self.window_height)
            self.audio_system.set_listener_view(
                self.camera_x, self.camera_y, self.zoom,
                win_w, win_h, self.world
            )
        self.event_bus.flush()
        # WK61-FEAT-002: Tick enemy ambient sounds (per-type growls/hisses/clatters).
        if self.audio_system is not None:
            try:
                self.audio_system.update_enemy_ambient(self.enemies)
            except Exception:
                pass  # Non-authoritative: never crash sim for audio
    
    def _cleanup_destroyed_buildings(self, emit_messages: bool = True):
        """Remove buildings at hp <= 0 (except castle) and clear references."""
        before = len(self.buildings)
        self.cleanup_manager.cleanup_destroyed_buildings(emit_messages=emit_messages)
        if len(self.buildings) != before:
            from game.systems.pathfinding import invalidate_blocked_cache
            invalidate_blocked_cache()
    
    def apply_display_settings(self, display_mode: str, window_size: tuple[int, int] | None = None):
        """Apply display mode settings (fullscreen/borderless/windowed)."""
        return self._camera_display.apply_display_settings(display_mode, window_size)

    def screen_to_world(self, screen_x: float, screen_y: float) -> tuple[float, float]:
        """Convert screen-space pixels to world-space pixels, accounting for zoom."""
        return self._camera_display.screen_to_world(screen_x, screen_y)

    def clamp_camera(self):
        """Clamp camera to world bounds given current zoom."""
        return self._camera_display.clamp_camera()

    def center_on_castle(self, reset_zoom: bool = True, castle=None):
        """Center camera on the castle; optionally reset zoom to the starting zoom."""
        return self._camera_display.center_on_castle(reset_zoom=reset_zoom, castle=castle)

    def center_camera_on_world_pos(self, world_x: float, world_y: float) -> None:
        """Snap presentation camera to center on world pixel coordinates (pygame + Ursina)."""
        self._camera_display.center_on_world_px(world_x, world_y)
        fn = getattr(self, "_ursina_recenter_fn", None)
        if callable(fn):
            try:
                fn(float(world_x), float(world_y))
            except Exception:
                pass
        setattr(self, "_ursina_hud_force_upload", True)

    def _find_hero_by_id(self, hero_id: str):
        for h in self.heroes:
            if str(getattr(h, "hero_id", "")) == str(hero_id):
                return h
        return None

    def apply_hud_pin_action(self, action: str) -> None:
        """WK51: Pin / unpin / recall (UI state + camera + selection only)."""
        from game.engine_facades import actions
        return actions.apply_hud_pin_action(self, action)

    def capture_screenshot(self):
        """Capture a screenshot to docs/screenshots/manual/ with timestamp filename."""
        return self._camera_display.capture_screenshot()

    def set_zoom(self, new_zoom: float):
        """Set zoom with clamping."""
        return self._camera_display.set_zoom(new_zoom)

    def zoom_by(self, factor: float):
        """Zoom in/out around the mouse cursor."""
        return self._camera_display.zoom_by(factor)

    def update_camera(self, dt: float):
        """Update camera position based on WASD + mouse edge scrolling."""
        return self._camera_display.update_camera(dt)

    def get_game_state(self) -> dict:
        """Get current game state for AI and UI.

        WK32: each entry in ``buildings`` has ``construction_progress`` in [0, 1] for staged build visuals;
        ``buildings_construction_progress`` matches ``buildings`` order for consumers that need parallel arrays.
        """
        gs = self.sim.get_game_state(
            screen_w=int(getattr(self, "window_width", WINDOW_WIDTH)),
            screen_h=int(getattr(self, "window_height", WINDOW_HEIGHT)),
            display_mode=getattr(self, "display_mode", "windowed"),
            window_size=getattr(self, "window_size", (WINDOW_WIDTH, WINDOW_HEIGHT)),
            placing_building_type=getattr(getattr(self, "building_menu", None), "selected_building", None),
            debug_ui=bool(getattr(getattr(self, "debug_panel", None), "visible", False)),
            micro_view_mode=getattr(getattr(self, "micro_view", None), "mode", None),
            micro_view_building=getattr(getattr(self, "micro_view", None), "interior_building", None),
            micro_view_quest_hero=getattr(getattr(self, "micro_view", None), "quest_hero", None),
            micro_view_quest_data=getattr(getattr(self, "micro_view", None), "quest_data", None),
            right_panel_rect=getattr(getattr(self, "hud", None), "_right_rect", None),
            llm_available=getattr(self.ai_controller, "llm_brain", None) is not None,
            ui_cursor_pos=getattr(self, "_last_ui_cursor_pos", None),
        )
        # WK63: Override selection state from presentation-owned SelectionState.
        gs["selected_hero"] = self.selected_hero
        gs["selected_building"] = self.selected_building
        gs["selected_peasant"] = self.selected_peasant
        gs["selected_enemy"] = self.selected_enemy
        # Recompute selected_hero_profile from updated selected_hero.
        _sel = gs["selected_hero"]
        if _sel is not None:
            _sel_id = str(getattr(_sel, "hero_id", "") or "")
            gs["selected_hero_profile"] = gs.get("hero_profiles_by_id", {}).get(_sel_id)
        else:
            gs["selected_hero_profile"] = None
        # Expose the presentation-layer engine for HUD command mode rendering.
        gs["engine"] = self
        pending_bounty = getattr(getattr(self, "input_handler", None), "pending_bounty_reward", None)
        gs["placing_bounty"] = pending_bounty is not None
        gs["pending_bounty_reward"] = pending_bounty
        return gs

    def build_snapshot(self) -> "RenderSnapshot":
        """Build a frozen snapshot of current SIM TRUTH for renderers (read-only).

        WK67 Move 4 / L6: this returns a ``RenderSnapshot`` carrying sim truth ONLY
        (entities/world/fog/economy/effects). Per-frame presentation state
        (camera/zoom/screen/paused/running/pause-menu/selection/blend/tick) is built
        separately by :meth:`build_presentation_frame` and the two are passed together
        to the renderer as ``renderer.update(render_snapshot, frame)``.
        """
        vfx_projectiles: tuple = ()
        if self.vfx_system is not None:
            # VFXSystem exposes get_active_projectiles() — there is no .active_projectiles attr;
            # using getattr(..., "active_projectiles", ()) made Ursina snapshots always empty.
            getter = getattr(self.vfx_system, "get_active_projectiles", None)
            if callable(getter):
                vfx_projectiles = tuple(getter())
            else:
                vfx_projectiles = tuple(getattr(self.vfx_system, "active_projectiles", ()))

        return self.sim.build_snapshot(vfx_projectiles=vfx_projectiles)

    def build_presentation_frame(self) -> "PresentationFrameState":
        """Build the per-frame presentation state from engine-owned state (WK67 Move 4).

        Camera/zoom/screen/pause/selection/blend/tick are presentation, not sim
        truth — they live here, not on the sim snapshot. Selection comes from the
        presentation-owned ``SelectionState`` (``self.selected_*``), exactly as the
        UI dict path resolves it (see :meth:`get_game_state`). Renderers read these
        via the ``frame`` arg of ``renderer.update(render_snapshot, frame)``.
        """
        from game.sim.snapshot import PresentationFrameState

        blend = 0.0
        if self._FIXED_SIM_DT > 0:
            blend = max(0.0, min(1.0, self._sim_accumulator / self._FIXED_SIM_DT))

        bridge = getattr(self, "_combat_presentation", None)
        if bridge is None:  # Minimal/headless fixtures may bypass normal init.
            bridge = self._combat_presentation = CombatPresentationBridge()
        menu_visible = bool(getattr(getattr(self, "pause_menu", None), "visible", False))
        presentation_paused = bool(self.paused) or menu_visible
        render_time_ms = bridge.render_time_ms(
            int(getattr(self.sim, "_sim_now_ms", 0)), blend, self._FIXED_SIM_DT,
            frozen=presentation_paused or get_time_multiplier() == 0,
        )
        return PresentationFrameState(
            camera_x=float(getattr(self, "camera_x", 0.0) or 0.0),
            camera_y=float(getattr(self, "camera_y", 0.0) or 0.0),
            zoom=float(getattr(self, "zoom", 1.0) or 1.0),
            default_zoom=float(getattr(self, "default_zoom", 1.0) or 1.0),
            screen_w=int(getattr(self, "window_width", 0) or 0),
            screen_h=int(getattr(self, "window_height", 0) or 0),
            paused=presentation_paused,
            running=bool(getattr(self, "running", True)),
            pause_menu_visible=menu_visible,
            sim_blend_fraction=blend,
            sim_tick_id=self._sim_tick_counter,
            render_time_ms=render_time_ms,
            presentation_session_id=bridge.session_id,
            presentation_events=bridge.snapshot(),
            selected_hero=self.selected_hero,
            selected_building=self.selected_building,
        )

    def render(self):
        """Render the game."""
        return self._render_coordinator.render()

    def _render_hero_minimap(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        hero,
        snapshot: "SimStateSnapshot",
    ):
        """Render a secondary map view centered on a specific hero (WK18). Uses the same
        world draw path as :class:`PygameRenderer` via ``render_minimap_contents`` and the
        current frame ``SimStateSnapshot`` (no second sim query for entity lists).
        """
        return self._render_coordinator._render_hero_minimap(surface, rect, hero, snapshot)

    def render_perf_overlay(self, surface: pygame.Surface):
        return self._render_coordinator.render_perf_overlay(surface)

    # Fixed-rate simulation constants (decouples sim Hz from render Hz).
    _FIXED_SIM_DT = 1.0 / 20.0   # 50ms per sim tick (20 Hz sim rate)
    _MAX_TICKS_PER_FRAME = 4      # Safety cap: never run more than 4 ticks per render frame

    def tick_simulation(self, dt: float) -> tuple[float, float]:
        """
        Advance the game simulation using a fixed-rate accumulator loop.
        The sim runs at 20 Hz regardless of render frame rate; the accumulator
        carries leftover time to the next frame for natural interpolation.
        Returns a tuple of (events_ms, update_ms) covering ALL ticks this frame.
        """
        from game.engine_facades import lifecycle
        return lifecycle.tick_simulation(self, dt)

    def render_pygame(self) -> float:
        """
        Execute the standard Pygame rendering pipeline and UI overlays.
        Returns render_ms for profiling.
        """
        return self._render_coordinator.render_pygame()

    def run(self):
        """Main game loop for standard Pygame playback."""
        while self.running:
            if DETERMINISTIC_SIM:
                # Keep realtime pacing, but do not use wall-clock delta for simulation.
                self.clock.tick(FPS)
                dt = 1.0 / max(1, int(SIM_TICK_HZ))
            else:
                tick_ms = self.clock.tick(FPS)
                dt = tick_ms / 1000.0  # Delta time in seconds

            # Step 1: Simulate
            evt_ms, upd_ms = self.tick_simulation(dt)

            # Step 2: Render
            rnd_ms = self.render_pygame()

            # Perf timings (EMA). Diagnostic only: must not affect simulation state.
            if getattr(self, "show_perf", False):
                alpha = 0.12
                self._perf_events_ms = evt_ms if self._perf_events_ms <= 0 else (self._perf_events_ms * (1 - alpha) + evt_ms * alpha)
                self._perf_update_ms = upd_ms if self._perf_update_ms <= 0 else (self._perf_update_ms * (1 - alpha) + upd_ms * alpha)
                self._perf_render_ms = rnd_ms if self._perf_render_ms <= 0 else (self._perf_render_ms * (1 - alpha) + rnd_ms * alpha)
        
        pygame.quit()

# Public alias: ``GameEngine`` is the name used in imports and tests; refactor docs use "PresentationLayer".
PresentationLayer = GameEngine

