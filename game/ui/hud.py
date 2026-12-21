"""Heads-up display for game information."""

from __future__ import annotations

import pygame

from config import (
    COLOR_GOLD,
    COLOR_UI_BG,
    COLOR_UI_BORDER,
    COLOR_WHITE,
    HERO_HIRE_COST,
    BOUNTY_REWARD_LOW,
    BOUNTY_REWARD_MED,
    BOUNTY_REWARD_HIGH,
)
from game.sim.timebase import now_ms as sim_now_ms
from game.ui import sovereign_seams, kingdom_chrome as chrome
from game.ui.command_bar import CommandBar
from game.ui.decree_panel import DecreePanel
from game.ui.hero_panel import HeroPanel
from game.ui.enemy_panel import EnemyPanel
from game.ui.chat_panel import ChatPanel
from game.ui.hud_layout import (
    HERO_LEFT_MIN_H,
    HERO_MENU_CHAT_GAP,
    HERO_MENU_CHAT_MIN_H,
    HERO_MENU_CHAT_PREFERRED_H,
    HERO_MENU_HERO_MIN_H,
    HUDLayout,
    HUDLayoutManager,
    LEFT_COL_W,
    LEFT_SPLIT_DEFAULT_FRAC_MAIN,
    LEFT_SPLIT_DEFAULT_FRAC_MAIN_SOLO,
    LEFT_SPLIT_DEFAULT_FRAC_WATCH,
    LEFT_SPLIT_HANDLE_H,
    LEFT_SPLIT_HANDLE_HIT_H,
    MEMORIAL_BTN_W,
    RADAR_MINIMAP_H,
    RADAR_MINIMAP_W,
    RECALL_BTN_W,
)
from game.ui.interior_view_panel import InteriorViewPanel
from game.ui.inventory_panel import InventoryPanel
from game.ui.micro_view_manager import MicroViewManager, ViewMode
from game.ui.quest_journal_panel import QuestJournalPanel
from game.ui.quest_tracker_overlay import QuestTrackerOverlay
from game.ui.quest_view_panel import QuestViewPanel
from game.ui.royal_objectives import HIRE_TARGET
from game.ui.speed_control import SpeedControlBar
from game.ui.theme import UITheme
from game.ui.top_bar import TopBar
from game.ui.pin_slot import PinSlot
from game.ui.info_card import InfoCard
from game.ui.ui_actions import UIAction, normalize_ui_action
from game.ui.widgets import Button, HPBar, NineSlice, Panel, TextLabel

# WATCH_CARD_* layout constants moved to game.ui.hud_watch_card (WK96); re-imported
# here so the names stay module attributes of hud — preserving
# `from game.ui.hud import WATCH_CARD_*` (tests/test_wk52_watch_card.py) and the
# bare-name references in the watch-card layout helpers that STAY on HUD.
from game.ui.hud_watch_card import (
    WATCH_CARD_HEADER_H,
    WATCH_CARD_MAP_H,
    WATCH_CARD_STATS_H,
    WATCH_CARD_STATS_COMPACT_H,
    WATCH_CARD_CHAT_H,
    WATCH_CARD_FULL_H_WITH_CHAT,
    WATCH_CARD_FULL_H_NO_CHAT,
    WATCH_CARD_FULL_H,
)
WATCH_MINIMAP_SIZE = LEFT_COL_W


# world_to_radar moved to game.ui.hud_radar (WK93); re-exported here for the
# existing importers (tests/test_wk52_watch_card.py: `from game.ui.hud import world_to_radar`).
from game.ui.hud_radar import world_to_radar  # noqa: E402,F401


def building_display_name(building) -> str:
    """Human-readable building title for HUD chrome (WK52; avoids ``str(Enum)`` 'BuildingType.X' glitches)."""
    gd = getattr(building, "get_display_name", None)
    if callable(gd):
        try:
            name = gd()
            if name:
                return str(name)
        except Exception:
            pass
    dn = getattr(building, "display_name", None)
    if dn:
        return str(dn)
    bt = getattr(building, "building_type", None)
    if bt is None:
        cn = type(building).__name__.replace("Building", "").strip()
        return cn.title() if cn else "Building"
    key = getattr(bt, "value", bt)
    s = str(key)
    return s.replace("_", " ").title()


_HIRE_TIP = f"H  Hire another hero for ${HERO_HIRE_COST} to reinforce the town."
_BOUNTY_TIP = f"B  Choose a bounty (${BOUNTY_REWARD_LOW}), then click the map. Esc cancels."


def _opening_hint(game_state, defenders):
    """Use the existing hint slot. The zero-hero nudge has its own banner."""
    if 0 < defenders < HIRE_TARGET and (game_state.get("gold") or 0) >= HERO_HIRE_COST:
        for building in game_state.get("buildings") or ():
            can_hire = getattr(building, "can_hire", None)
            if (callable(can_hire) and getattr(building, "is_constructed", True)
                    and getattr(building, "hp", 1) > 0 and can_hire()):
                return _HIRE_TIP
    return None if game_state.get("bounties") else _BOUNTY_TIP


class HUD:
    """Displays game information to the player."""

    def __init__(self, screen_width: int, screen_height: int) -> None:
        self.screen_width = int(screen_width)
        self.screen_height = int(screen_height)
        self.theme = UITheme()
        self._layout_mgr = HUDLayoutManager()

        self._frame_outer = (0x14, 0x14, 0x19)
        self._frame_inner = (0x50, 0x50, 0x64)
        self._frame_highlight = (0x6B, 0x6B, 0x84)

        self.top_bar_height = int(getattr(self.theme, "top_bar_h", 48))
        self.bottom_bar_height = int(getattr(self.theme, "bottom_bar_h", 96))
        self.side_panel_width = 360

        self.font_large = pygame.font.Font(None, 32)
        self.font_medium = pygame.font.Font(None, 24)
        self.font_small = pygame.font.Font(None, 18)
        self.font_tiny = pygame.font.Font(None, 16)

        self.show_help = False
        self._help_panel_cache: pygame.Surface | None = None
        self._help_hint_cache = self.font_small.render("F3: Help", True, (180, 180, 180))
        self.right_panel_visible = False

        self._session_start_ms = int(sim_now_ms())
        self._last_placing = None
        self._placing_banner_cache: pygame.Surface | None = None
        self._placing_banner_rect: pygame.Rect | None = None

        self._panel_tex_top = "assets/ui/kingdomsim_ui_cc0/panels/panel_top.png"
        self._panel_tex_bottom = "assets/ui/kingdomsim_ui_cc0/panels/panel_bottom.png"
        self._panel_tex_right = "assets/ui/kingdomsim_ui_cc0/panels/panel_right.png"
        self._button_tex_normal = "assets/ui/kingdomsim_ui_cc0/buttons/button_normal.png"
        self._button_tex_hover = "assets/ui/kingdomsim_ui_cc0/buttons/button_hover.png"
        self._button_tex_pressed = "assets/ui/kingdomsim_ui_cc0/buttons/button_pressed.png"
        self._panel_slice_border = 8
        self._button_slice_border = 6
        self._topbar_sep_color = (70, 70, 90)

        self._panel_top = Panel(
            pygame.Rect(0, 0, 1, 1),
            self.theme.panel_bg,
            self._frame_outer,
            alpha=int(self.theme.panel_alpha),
            border_w=2,
            inner_border_rgb=self._frame_inner,
            inner_border_w=1,
            highlight_rgb=self._frame_highlight,
            highlight_w=1,
            texture_path=self._panel_tex_top,
            slice_border=self._panel_slice_border,
        )
        self._panel_bottom = Panel(
            pygame.Rect(0, 0, 1, 1),
            self.theme.panel_bg,
            self._frame_outer,
            alpha=int(self.theme.panel_alpha),
            border_w=2,
            inner_border_rgb=self._frame_inner,
            inner_border_w=1,
            highlight_rgb=self._frame_highlight,
            highlight_w=1,
            texture_path=self._panel_tex_bottom,
            slice_border=self._panel_slice_border,
        )
        self._panel_right = Panel(
            pygame.Rect(0, 0, 1, 1),
            self.theme.panel_bg,
            self._frame_outer,
            alpha=int(self.theme.panel_alpha),
            border_w=2,
            inner_border_rgb=self._frame_inner,
            inner_border_w=1,
            highlight_rgb=self._frame_highlight,
            highlight_w=1,
            texture_path=self._panel_tex_right,
            slice_border=self._panel_slice_border,
        )
        self._panel_left = Panel(
            pygame.Rect(0, 0, 1, 1),
            self.theme.panel_bg,
            self._frame_outer,
            alpha=int(self.theme.panel_alpha),
            border_w=2,
            inner_border_rgb=self._frame_inner,
            inner_border_w=1,
            highlight_rgb=self._frame_highlight,
            highlight_w=1,
            texture_path=self._panel_tex_top,  # Top panel texture serves fine for blocky 9-slices
            slice_border=self._panel_slice_border,
        )
        self._panel_minimap = Panel(
            pygame.Rect(0, 0, 1, 1),
            self.theme.panel_bg,
            self._frame_outer,
            alpha=int(self.theme.panel_alpha),
            border_w=2,
            inner_border_rgb=self._frame_inner,
            inner_border_w=1,
            highlight_rgb=self._frame_highlight,
            highlight_w=1,
            texture_path=self._panel_tex_bottom,
            slice_border=self._panel_slice_border,
        )

        self._top_bar = TopBar(
            self.theme,
            frame_outer=self._frame_outer,
            sep_color=self._topbar_sep_color,
            button_tex_normal=self._button_tex_normal,
            button_tex_hover=self._button_tex_hover,
            button_tex_pressed=self._button_tex_pressed,
            button_slice_border=self._button_slice_border,
        )
        self._command_bar = CommandBar(
            self.theme,
            frame_inner=self._frame_inner,
            frame_outer=self._frame_outer,
            frame_highlight=self._frame_highlight,
            button_tex_normal=self._button_tex_normal,
            button_tex_hover=self._button_tex_hover,
            button_tex_pressed=self._button_tex_pressed,
            button_slice_border=self._button_slice_border,
        )
        self._speed_bar = SpeedControlBar(
            self.theme,
            frame_outer=self._frame_outer,
            frame_inner=self._frame_inner,
            frame_highlight=self._frame_highlight,
        )
        # WK159 item 4: Royal Decrees panel (opened from the top-bar chip).
        self.decree_panel = DecreePanel(
            self.theme,
            frame_outer=self._frame_outer,
            frame_inner=self._frame_inner,
            frame_highlight=self._frame_highlight,
            button_tex_normal=self._button_tex_normal,
            button_tex_hover=self._button_tex_hover,
            button_tex_pressed=self._button_tex_pressed,
            button_slice_border=self._button_slice_border,
        )
        # WK159 item 2: armed-bounty reward-tier popover + cursor label state.
        self.bounty_tier_rects: dict[int, pygame.Rect] = {}
        self._bounty_tier_panel_rect: pygame.Rect | None = None
        self._bounty_cursor_cache: tuple[tuple, pygame.Surface] | None = None
        self.last_bounty_probe: dict | None = None
        # WK159 item 6: "+$N" coin toasts on tax delivery (event-driven; never
        # uses the shared wave/quest banner lane — see _render_coin_toasts).
        self._coin_toasts: list[dict] = []
        self._tax_toast_subscribed = False
        # WK159 fold-in (wk162 wiring request): W10 onboarding modules — HUD
        # owns instantiation + render only; mouse/keyboard routing is wired by
        # the PM at convergence. Defensive imports: a missing W10 module can
        # never break the HUD.
        try:
            from game.ui.royal_objectives import RoyalObjectivesPanel
            self.royal_objectives = RoyalObjectivesPanel()
        except Exception:
            self.royal_objectives = None
        try:
            from game.ui.hud_messages import PreWaveHireNudge
            self._hire_nudge = PreWaveHireNudge()
        except Exception:
            self._hire_nudge = None
        try:
            from game.ui.welcome_card import HelpChip
            self.help_chip = HelpChip()
        except Exception:
            self.help_chip = None
        self._hero_panel = HeroPanel(
            self.theme,
            frame_inner=self._frame_inner,
            frame_highlight=self._frame_highlight,
        )
        self._enemy_panel = EnemyPanel(
            self.theme,
            frame_inner=self._frame_inner,
            frame_highlight=self._frame_highlight,
        )
        self._interior_panel = InteriorViewPanel(
            self.theme,
            frame_outer=self._frame_outer,
            frame_highlight=self._frame_highlight,
            button_tex_normal=self._button_tex_normal,
            button_tex_hover=self._button_tex_hover,
            button_tex_pressed=self._button_tex_pressed,
            slice_border=self._button_slice_border,
        )
        self._quest_panel = QuestViewPanel(self.theme)
        self._quest_tracker = QuestTrackerOverlay(self.theme)
        self._chat_panel = ChatPanel(self.theme)
        self._right_close_button = Button(
            rect=pygame.Rect(0, 0, 1, 1),
            text="X",
            font=self.theme.font_small,
            enabled=True,
        )

        self.quit_rect: pygame.Rect | None = None
        self.right_close_rect: pygame.Rect | None = None
        self.left_close_rect: pygame.Rect | None = None
        self._right_rect: pygame.Rect | None = None
        self._micro_view = MicroViewManager()
        self._speed_rect: pygame.Rect | None = None
        self.messages: list[dict] = []
        self.message_duration = 3000
        self._center_error_text: str = ""
        self._center_error_until_ms: int = 0
        self._center_error_cache_key: tuple[str, int] | None = None
        self._center_error_cache: pygame.Surface | None = None

        self._pin_slot = PinSlot()
        self.pin_button_rect: pygame.Rect | None = None
        self.recall_rect: pygame.Rect | None = None
        self._recall_label_sig: tuple[str, bool] | None = None
        self._recall_label_surf: pygame.Surface | None = None

        self._watch_card_expanded: bool = False
        self.watch_card_map_rect: pygame.Rect | None = None
        self._watch_card_rect: pygame.Rect | None = None
        self._watch_card_chevron_rect: pygame.Rect | None = None
        self.watch_card_map_world_center: tuple[float, float] | None = None
        self.watch_card_map_world_wh: tuple[float, float] | None = None
        self._watch_card_chat_rect: pygame.Rect | None = None
        self._radar_terrain_cache_key: tuple | None = None
        self._radar_terrain_surface: pygame.Surface | None = None
        # Mythos S3 (hud-radar-throttle-10hz): cached dot-overlay surface + throttle
        # state (composed at ~KINGDOM_RADAR_HZ sim-time; see game/ui/hud_radar.py).
        self._radar_overlay_surface: pygame.Surface | None = None
        self._radar_overlay_force_key: tuple | None = None
        self._radar_overlay_next_ms: int = 0
        # Mythos S3 (hud-compose-trims): command-mode bar font/bg/prompt caches —
        # previously re-created via SysFont + full-width SRCALPHA fill every frame.
        self._cmdmode_font: pygame.font.Font | None = None
        self._cmdmode_hint_font: pygame.font.Font | None = None
        self._cmdmode_bg: pygame.Surface | None = None
        self._cmdmode_prompt_cache: tuple[str, pygame.Surface] | None = None
        self._cmdmode_hint_surf: pygame.Surface | None = None
        self._recall_flash_end_ms: int = 0
        self.memorial_btn_rect: pygame.Rect | None = None

        self._watch_name_sig: tuple[str, int] | None = None
        self._watch_name_surf: pygame.Surface | None = None
        self._watch_chevron_surf: dict[str, pygame.Surface] = {}
        self._watch_stats_sig: tuple | None = None
        self._watch_hp_label_surf: pygame.Surface | None = None
        self._watch_xp_label_surf: pygame.Surface | None = None
        self._watch_lv_label_surf: pygame.Surface | None = None
        self._watch_mana_label_surf: pygame.Surface | None = None
        self._recall_fallen_overlay: pygame.Surface | None = None
        self._recall_flash_overlay: pygame.Surface | None = None
        self._recall_overlay_size: tuple[int, int] | None = None

        from game.ui.memorial_card import MemorialCard

        self.memorial_card = MemorialCard()
        self._pending_memorial = None
        self._memorial_shown_for: str = ""

        from game.ui.building_interior_overlay import BuildingInteriorOverlay

        self.building_interior_overlay = BuildingInteriorOverlay(self.theme)

        from game.ui.demolish_confirm_overlay import DemolishConfirmOverlay

        self.demolish_confirm_overlay = DemolishConfirmOverlay()

        from game.ui.pin_alert_watcher import PinAlertWatcher

        self._alert_watcher = PinAlertWatcher(self._pin_slot, self)

        self._chat_visible: bool = False
        self._chat_close_rect: pygame.Rect | None = None
        self._chat_open_rect: pygame.Rect | None = None
        # WK135: hero inventory window + watch-card Bag-button hit rect.
        self.inventory_panel = InventoryPanel(self.screen_width, self.screen_height)
        self._inventory_open_rect: pygame.Rect | None = None
        # WK166: standalone Quest Journal (J hotkey; Active/Offered/Chronicle).
        self.quest_journal = QuestJournalPanel(self.screen_width, self.screen_height)
        self._hero_menu_chat_rect: pygame.Rect | None = None
        self._hero_menu_hero_rect: pygame.Rect | None = None
        self._info_card = InfoCard()
        self._card_slot_kind: str | None = None
        self._last_left_rect: pygame.Rect | None = None
        self._left_split_fracs: dict[str, float] = {
            "main": LEFT_SPLIT_DEFAULT_FRAC_MAIN,
            "watch": LEFT_SPLIT_DEFAULT_FRAC_WATCH,
            "main_solo": LEFT_SPLIT_DEFAULT_FRAC_MAIN_SOLO,
        }
        self._left_main_rect: pygame.Rect | None = None
        self._left_watch_rect: pygame.Rect | None = None
        self._left_split_handle_rects: dict[str, pygame.Rect] = {}
        self._left_split_drag_kind: str | None = None
        self._left_split_drag_start_y: int = 0
        self._left_split_drag_main_h0: int = 0
        self._left_split_drag_watch_h0: int = 0

        # POI discovery toast notifications (WK55/WK58)
        # Each toast: (message, remaining_ms, interaction_type)
        self._poi_toasts: list[tuple[str, float, str]] = []
        self._POI_TOAST_DURATION_MS = 4000  # milliseconds to show each toast
        self._POI_TOAST_FADE_MS = 500.0  # fade-in / fade-out duration
        self._poi_toast_ids: set[int] = set()  # track which POIs already triggered a toast
        self._poi_last_tick_ms: int = pygame.time.get_ticks()
        self._poi_toast_font: pygame.font.Font = pygame.font.Font(None, 26)  # slightly larger than font_small(18)

        # POI interaction toast subscriptions (lazy-bound to event bus on first render)
        self._poi_interaction_subscribed: bool = False

        # WK60: Wave event toast state (richer than plain hud_message)
        self._wave_toast_text: str | None = None
        self._wave_toast_color: tuple[int, int, int] = (255, 100, 100)
        self._wave_toast_start_ms: int = 0
        self._wave_toast_duration_ms: int = 4000
        self._wave_toast_countdown_end_ms: int = 0  # 0 = no countdown
        self._wave_toast_font: pygame.font.Font = pygame.font.Font(None, 30)
        self._notification_state: dict = {}
        self._lifecycle_event_bus = None

    def bind_event_bus(self, event_bus) -> None:
        from game.ui import hud_notifications
        hud_notifications.bind_event_bus(self, event_bus)

    # ------------------------------------------------------------------
    # WK60: Wave event toast API (consumed by engine EventBus subscription)
    # ------------------------------------------------------------------

    def on_wave_incoming(self, event: dict) -> None:
        from game.ui import hud_toasts
        return hud_toasts.on_wave_incoming(self, event)

    def on_wave_cleared(self, event: dict) -> None:
        from game.ui import hud_toasts
        return hud_toasts.on_wave_cleared(self, event)

    def _render_wave_toast(self, surface: pygame.Surface) -> None:
        from game.ui import hud_toasts
        return hud_toasts.render_wave_toast(self, surface)

    def _render_quest_banner_lane(self, surface: pygame.Surface) -> None:
        from game.ui import hud_toasts
        return hud_toasts.render_quest_lane(self, surface)

    # ------------------------------------------------------------------
    # WK60 Feature 9: DEV MODE HUD label
    # ------------------------------------------------------------------

    def _render_dev_mode_label(self, surface: pygame.Surface) -> None:
        """Render '[DEV MODE]' label in the top-right when config.DEV_MODE is True."""
        from config import DEV_MODE
        if not DEV_MODE:
            return
        text_surf = self.font_small.render("[DEV MODE]", True, (255, 200, 60))
        tw = text_surf.get_size()[0]
        # Top-right corner, semi-transparent background
        x = surface.get_width() - tw - 12
        y = 6
        bg = pygame.Surface((tw + 8, 18), pygame.SRCALPHA)
        bg.fill((20, 20, 40, 140))
        surface.blit(bg, (x - 4, y - 2))
        surface.blit(text_surf, (x, y))

    def effective_card_full_h(self) -> int:
        from game.ui import hud_watch_card
        return hud_watch_card.effective_card_full_h(self)

    def notify_poi_discovered(self, poi_name: str, interaction_type: str = "") -> None:
        from game.ui import hud_toasts
        return hud_toasts.notify_poi_discovered(self, poi_name, interaction_type)

    def _check_poi_discoveries(self, game_state: dict) -> None:
        from game.ui import hud_toasts
        return hud_toasts.check_poi_discoveries(self, game_state)

    # ------------------------------------------------------------------
    # POI interaction toasts (WK59)
    # ------------------------------------------------------------------

    def _ensure_poi_interaction_subscription(self, game_state: dict) -> None:
        from game.ui import hud_toasts
        return hud_toasts.ensure_poi_interaction_subscription(self, game_state)

    def _on_poi_interaction(self, event: dict) -> None:
        from game.ui import hud_toasts
        return hud_toasts.on_poi_interaction(self, event)

    def _on_boss_spawned_toast(self, event: dict) -> None:
        from game.ui import hud_toasts
        return hud_toasts.on_boss_spawned_toast(self, event)

    def _render_poi_toasts(self, surface: pygame.Surface) -> None:
        from game.ui import hud_toasts
        return hud_toasts.render_poi_toasts(self, surface)

    def _desired_watch_card_expanded_h(self) -> int:
        from game.ui import hud_watch_card
        return hud_watch_card.desired_watch_card_expanded_h(self)

    def _effective_watch_card_h(self, screen_h: int) -> int:
        from game.ui import hud_watch_card
        return hud_watch_card.effective_watch_card_h(self, screen_h)

    def _watch_card_body_split(self, ch: int) -> tuple[int, int, int]:
        from game.ui import hud_watch_card
        return hud_watch_card.watch_card_body_split(self, ch)

    def _watch_chat_band_rect(
        self,
        cx: int,
        cy: int,
        cw: int,
        ch: int,
        map_h: int,
        stats_h: int,
        chat_h: int,
        profiles: dict,
        hero_id: str,
        painted_stats_bottom_override: int | None = None,
    ) -> pygame.Rect | None:
        from game.ui import hud_watch_card
        return hud_watch_card.watch_chat_band_rect(
            self, cx, cy, cw, ch, map_h, stats_h, chat_h, profiles, hero_id, painted_stats_bottom_override
        )

    def _left_main_natural_h(self, game_state: dict | None = None) -> int:
        """Last-rendered natural content height of the active left-column panel (0 if unknown).

        Used to size the solo hero/building card to its content (WK115 BUG 1). The
        building panel is owned by the engine (not the HUD), so it is reached via
        ``game_state["engine"].building_panel``; the hero panel lives on the HUD.
        Returns 0 until the panel has rendered once and reported its content height.
        """
        gs = game_state or {}
        if gs.get("selected_building") is not None:
            eng = gs.get("engine")
            bp = getattr(eng, "building_panel", None) if eng is not None else None
            return int(getattr(bp, "last_content_height", 0) or 0)
        # Only the hero panel reports its content height; enemy/peasant summaries do
        # not, so they fall back to the legacy fraction (still no floating bar — the
        # solo resize handle is removed entirely).
        if gs.get("selected_hero") is not None:
            return int(getattr(self._hero_panel, "last_content_height", 0) or 0)
        return 0

    def _left_column_segments_open(self, game_state: dict | None) -> tuple[bool, bool]:
        from game.ui import hud_left_layout
        return hud_left_layout.left_column_segments_open(self, game_state)

    def _normalized_left_split_fracs(self, main_open: bool, watch_open: bool) -> dict[str, float]:
        from game.ui import hud_left_layout
        return hud_left_layout.normalized_left_split_fracs(self, main_open, watch_open)

    def _layout_left_column_segments(
        self,
        top_h: int,
        minimap: pygame.Rect,
        game_state: dict | None,
    ) -> tuple[pygame.Rect, pygame.Rect | None, pygame.Rect | None]:
        from game.ui import hud_left_layout
        return hud_left_layout.layout_left_column_segments(self, top_h, minimap, game_state)

    def _render_left_split_handles(self, surface: pygame.Surface) -> None:
        from game.ui import hud_left_layout
        return hud_left_layout.render_left_split_handles(self, surface)

    def handle_sidebar_split_pointer_down(self, pos: tuple[int, int], game_state: dict) -> bool:
        from game.ui import hud_left_layout
        return hud_left_layout.handle_sidebar_split_pointer_down(self, pos, game_state)

    def handle_sidebar_split_pointer_move(self, pos: tuple[int, int], game_state: dict) -> bool:
        from game.ui import hud_left_layout
        return hud_left_layout.handle_sidebar_split_pointer_move(self, pos, game_state)

    def handle_sidebar_split_pointer_up(self) -> bool:
        from game.ui import hud_left_layout
        return hud_left_layout.handle_sidebar_split_pointer_up(self)

    def _layout_rects_for_screen(
        self, w: int, h: int, *, show_right_panel: bool, game_state: dict | None = None
    ) -> tuple[
        pygame.Rect,
        pygame.Rect,
        pygame.Rect,
        pygame.Rect,
        pygame.Rect,
        pygame.Rect,
        pygame.Rect,
        pygame.Rect,
        pygame.Rect,
    ]:
        from game.ui import hud_left_layout
        return hud_left_layout.layout_rects_for_screen(self, w, h, show_right_panel=show_right_panel, game_state=game_state)

    def _compute_layout(
        self, surface: pygame.Surface, game_state: dict | None = None
    ) -> tuple[
        pygame.Rect,
        pygame.Rect,
        pygame.Rect,
        pygame.Rect,
        pygame.Rect,
        pygame.Rect,
        pygame.Rect,
        pygame.Rect,
        pygame.Rect,
    ]:
        from game.ui import hud_left_layout
        return hud_left_layout.compute_layout(self, surface, game_state)

    def virtual_pointer_in_hud_chrome(
        self, pos: tuple[int, int], surface: pygame.Surface, game_state: dict
    ) -> bool:
        from game.ui import hud_left_layout
        # Delegation contract (wk100): a truthy module result is returned AS-IS;
        # the WK159 chrome check only extends the falsy path.
        res = hud_left_layout.virtual_pointer_in_hud_chrome(self, pos, surface, game_state)
        if res:
            return res
        return self._wk159_pointer_in_chrome(pos, game_state)

    def _wk159_pointer_in_chrome(self, pos: tuple[int, int], game_state: dict) -> bool:
        """WK159 chrome: tier popover (while armed), Decrees chip, decree panel.

        Keeps armed map-clicks on these controls from ever becoming a paid
        placement (engine_facades.actions._bounty_click_hits_world reads this).
        """
        x, y = int(pos[0]), int(pos[1])
        if game_state.get("placing_bounty"):
            panel = self._bounty_tier_panel_rect
            if panel is not None and panel.collidepoint(x, y):
                return True
        dr = getattr(self._top_bar, "decrees_rect", None)
        if dr is not None and dr.collidepoint(x, y):
            return True
        dp = getattr(self, "decree_panel", None)
        if dp is not None and dp.visible and dp.panel_rect is not None and dp.panel_rect.collidepoint(x, y):
            return True
        return False

    def _build_placing_banner(self, text_surf: pygame.Surface) -> pygame.Surface:
        pad_x = 14
        pad_y = 8
        width = text_surf.get_width() + pad_x * 2
        height = text_surf.get_height() + pad_y * 2
        banner = pygame.Surface((width, height), pygame.SRCALPHA)
        rect = pygame.Rect(0, 0, width, height)
        if not NineSlice.render(banner, rect, self._button_tex_hover, border=self._button_slice_border):
            banner.fill((40, 40, 55, 220))
            pygame.draw.rect(banner, self._frame_outer, rect, 2)
            inner = rect.inflate(-4, -4)
            if inner.width > 0 and inner.height > 0:
                pygame.draw.rect(banner, self._frame_inner, inner, 1)
        pygame.draw.line(banner, COLOR_GOLD, (4, 4), (width - 5, 4), 2)
        banner.blit(text_surf, (pad_x, pad_y))
        return banner

    def _draw_section_divider(self, surface: pygame.Surface, x: int, y: int, width: int) -> None:
        if width <= 0:
            return
        pygame.draw.line(surface, self._frame_inner, (x, y), (x + width, y), 1)
        pygame.draw.line(surface, self._frame_highlight, (x, y + 1), (x + width, y + 1), 1)

    def _peasant_action_label(self, peasant) -> str:
        from game.ui import hud_summaries
        return hud_summaries.peasant_action_label(self, peasant)

    def _render_peasant_summary(self, surface: pygame.Surface, peasant, left_rect: pygame.Rect) -> None:
        from game.ui import hud_summaries
        return hud_summaries.render_peasant_summary(self, surface, peasant, left_rect)

    def _render_right_panel_overview(
        self, surface: pygame.Surface, right: pygame.Rect, game_state: dict
    ) -> None:
        """Render OVERVIEW mode content: building summary, or empty hint (wk13 delegate from MicroViewManager)."""
        selected_building = game_state.get("selected_building")
        if selected_building is not None:
            self._render_building_summary(surface, selected_building, right)
        else:
            pad = self._right_panel_top_pad(right)
            TextLabel.render(
                surface,
                self.theme.font_body,
                "Select a building",
                (right.x + int(self.theme.margin), right.y + pad),
                (180, 180, 180),
            )

    def _right_panel_top_pad(self, rect: pygame.Rect) -> int:
        pad = int(self.theme.margin)
        if self.right_close_rect is not None and self.right_close_rect.colliderect(rect):
            pad = max(pad, int(self.right_close_rect.height) + int(self.theme.gutter))
        return pad

    def _render_right_close_button(self, surface: pygame.Surface, right_rect: pygame.Rect) -> None:
        from game.ui import hud_panel_buttons
        return hud_panel_buttons.render_right_close_button(self, surface, right_rect)

    def _render_left_close_button(self, surface: pygame.Surface, left_rect: pygame.Rect) -> None:
        from game.ui import hud_panel_buttons
        return hud_panel_buttons.render_left_close_button(self, surface, left_rect)

    def _render_pin_button(self, surface: pygame.Surface, left_rect: pygame.Rect, game_state: dict) -> None:
        from game.ui import hud_panel_buttons
        return hud_panel_buttons.render_pin_button(self, surface, left_rect, game_state)

    def trigger_recall_flash(self) -> None:
        from game.ui import hud_panel_buttons
        return hud_panel_buttons.trigger_recall_flash(self)

    def _render_hero_watch_card_infocard(
        self,
        surface: pygame.Surface,
        minimap_rect: pygame.Rect,
        game_state: dict,
    ) -> None:
        from game.ui import hud_watch_card
        return hud_watch_card.render_hero_watch_card_infocard(self, surface, minimap_rect, game_state)

    def _render_card_slot(
        self,
        surface: pygame.Surface,
        minimap_rect: pygame.Rect,
        game_state: dict,
    ) -> None:
        from game.ui import hud_watch_card
        return hud_watch_card.render_card_slot(self, surface, minimap_rect, game_state)

    def _render_watch_card_chrome(
        self,
        surface: pygame.Surface,
        minimap_rect: pygame.Rect,
        game_state: dict,
    ) -> None:
        from game.ui import hud_watch_card
        return hud_watch_card.render_watch_card_chrome(self, surface, minimap_rect, game_state)

    def _ensure_radar_terrain_surface(self, inner: pygame.Rect, world) -> pygame.Surface | None:
        from game.ui import hud_radar
        return hud_radar.ensure_radar_terrain_surface(self, inner, world)

    def _render_radar_minimap(
        self,
        surface: pygame.Surface,
        minimap_rect: pygame.Rect,
        game_state: dict,
    ) -> None:
        from game.ui import hud_radar
        return hud_radar.render_radar_minimap(self, surface, minimap_rect, game_state)

    def _render_memorial_button(
        self, surface: pygame.Surface, memorial_rect: pygame.Rect, game_state: dict
    ) -> None:
        from game.ui import hud_panel_buttons
        return hud_panel_buttons.render_memorial_button(self, surface, memorial_rect, game_state)

    def _render_recall_button(self, surface: pygame.Surface, recall_rect: pygame.Rect, game_state: dict) -> None:
        from game.ui import hud_panel_buttons
        return hud_panel_buttons.render_recall_button(self, surface, recall_rect, game_state)

    def _render_building_summary(self, surface: pygame.Surface, building, rect: pygame.Rect) -> None:
        from game.ui import hud_summaries
        return hud_summaries.render_building_summary(self, surface, building, rect)

    def _render_help(self, surface: pygame.Surface, origin: tuple[int, int]) -> None:
        x0, y0 = origin
        if self._help_panel_cache is None:
            pad = 10
            width = 300
            lines = [
                ("Controls (F3 to hide)", COLOR_GOLD),
                ("Build:", (200, 200, 200)),
                ("1 Warrior  2 Market  3 Ranger  4 Rogue  5 Wizard", COLOR_WHITE),
                ("6 Blacksmith  7 Inn  8 Trading Post  9 Herald", COLOR_WHITE),
                ("T Temple  U Guardhouse (2D view only)", COLOR_WHITE),
                ("Actions:", (200, 200, 200)),
                (f"H Hire hero: ${HERO_HIRE_COST} (a guild needs room)", COLOR_WHITE),
                (f"B Choose bounty (${BOUNTY_REWARD_LOW}), then click map", COLOR_WHITE),
                ("Shift/Ctrl+B: larger; Esc cancels free", COLOR_WHITE),
                ("Bounty tier chips show when armed", COLOR_WHITE),
                ("C Decrees (Call to Arms) — also the top-bar chip", COLOR_WHITE),
                ("P Use potion (selected hero)", COLOR_WHITE),
                ("N Go-To flag  I Hero inventory", COLOR_WHITE),
                ("J Quest Journal (active/offered/history)", COLOR_WHITE),
                ("[ Slower  ] Faster  ` Pause / resume", COLOR_WHITE),
                ("View:", (200, 200, 200)),
                ("Space center castle  ESC pause/cancel", COLOR_WHITE),
                ("WASD or screen edge: pan  Home reset cam", COLOR_WHITE),
                ("Wheel, +/-, hold Q/E: zoom (at cursor)", COLOR_WHITE),
                ("RMB drag orbit (L locks)  MMB drag pan", COLOR_WHITE),
                ("Double-click hero: follow (pan cancels)", COLOR_WHITE),
                ("U underground cam (3D)  F1 debug  F2 perf", COLOR_WHITE),
            ]
            height = pad * 2 + len(lines) * 16 + 6
            panel = pygame.Surface((width, height), pygame.SRCALPHA)
            panel.fill((*COLOR_UI_BG, 235))
            pygame.draw.rect(panel, self._frame_outer, (0, 0, width, height), 2)
            inner = pygame.Rect(2, 2, width - 4, height - 4)
            if inner.width > 0 and inner.height > 0:
                pygame.draw.rect(panel, self._frame_inner, inner, 1)
                pygame.draw.line(
                    panel,
                    self._frame_highlight,
                    (inner.left + 1, inner.top + 1),
                    (inner.right - 2, inner.top + 1),
                    1,
                )
                pygame.draw.line(
                    panel,
                    self._frame_highlight,
                    (inner.left + 1, inner.top + 1),
                    (inner.left + 1, inner.bottom - 2),
                    1,
                )
            y = pad
            for text, color in lines:
                line = self.font_tiny.render(text, True, color)
                panel.blit(line, (pad, y))
                y += 16
            self._help_panel_cache = panel
        surface.blit(self._help_panel_cache, (x0, y0))

    def add_message(self, text: str, color: tuple[int, int, int] = COLOR_WHITE) -> None:
        from game.ui import hud_messages
        return hud_messages.add_message(self, text, color)

    def show_center_error(self, message: str, duration_ms: int = 2500) -> None:
        text = str(message or "").strip()
        if not text:
            return
        duration = max(1, int(duration_ms or 2500))
        self._center_error_text = text
        self._center_error_until_ms = int(pygame.time.get_ticks()) + duration
        self._center_error_cache_key = None

    def _wrap_center_error_text(
        self,
        text: str,
        font: pygame.font.Font,
        max_width: int,
    ) -> list[str]:
        words = str(text or "").split()
        if not words:
            return []
        lines: list[str] = []
        current = ""
        for word in words:
            candidate = word if not current else f"{current} {word}"
            if current and font.size(candidate)[0] > max_width:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)
        return lines

    def _get_center_error_surface(self, surface: pygame.Surface) -> pygame.Surface | None:
        text = self._center_error_text
        if not text:
            return None
        max_text_w = max(80, min(760, int(surface.get_width()) - 120))
        cache_key = (text, max_text_w)
        if self._center_error_cache_key == cache_key and self._center_error_cache is not None:
            return self._center_error_cache

        font = self.font_large
        lines = self._wrap_center_error_text(text, font, max_text_w)
        if not lines:
            return None
        rendered = [font.render(line, True, (255, 245, 235)) for line in lines]
        line_h = max(font.get_linesize(), max(s.get_height() for s in rendered))
        pad_x = 28
        pad_y = 20
        panel_w = max(s.get_width() for s in rendered) + pad_x * 2
        panel_h = line_h * len(rendered) + pad_y * 2
        panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
        rect = panel.get_rect()
        pygame.draw.rect(panel, (34, 22, 24, 238), rect, border_radius=8)
        pygame.draw.rect(panel, (255, 108, 92), rect, 3, border_radius=8)
        inner = rect.inflate(-8, -8)
        if inner.width > 0 and inner.height > 0:
            pygame.draw.rect(panel, (110, 54, 54), inner, 1, border_radius=6)

        y = pad_y
        for line, surf in zip(lines, rendered):
            x = (panel_w - surf.get_width()) // 2
            shadow = font.render(line, True, (20, 12, 14))
            panel.blit(shadow, (x + 2, y + 2))
            panel.blit(surf, (x, y))
            y += line_h

        self._center_error_cache_key = cache_key
        self._center_error_cache = panel
        return panel

    def _render_center_error(self, surface: pygame.Surface) -> None:
        if not self._center_error_text:
            return
        if int(pygame.time.get_ticks()) >= int(self._center_error_until_ms):
            self._center_error_text = ""
            self._center_error_until_ms = 0
            self._center_error_cache_key = None
            self._center_error_cache = None
            return
        panel = self._get_center_error_surface(surface)
        if panel is None:
            return
        x = (surface.get_width() - panel.get_width()) // 2
        y = (surface.get_height() - panel.get_height()) // 2
        surface.blit(panel, (x, y))

    def update(self) -> None:
        from game.ui import hud_messages
        return hud_messages.update_messages(self)

    def toggle_help(self) -> None:
        self.show_help = not self.show_help

    def toggle_right_panel(self) -> None:
        """Legacy Tab hook — right HUD column removed (WK52 R4)."""
        pass

    def _uses_pinned_watch_card_chat(self, hero_id: str) -> bool:
        if not hero_id or self._pin_slot.hero_id != hero_id:
            return False
        return bool(self._chat_visible and self._watch_card_expanded)

    def _should_render_hero_menu_chat_popup(self, game_state: dict) -> bool:
        from game.ui import hud_left_layout
        return hud_left_layout.should_render_hero_menu_chat_popup(self, game_state)

    def _hero_menu_chat_desired_h(self, left_h: int) -> int:
        from game.ui import hud_left_layout
        return hud_left_layout.hero_menu_chat_desired_h(self, left_h)

    def _hero_menu_chat_split_rects(
        self, left: pygame.Rect
    ) -> tuple[pygame.Rect, pygame.Rect] | None:
        from game.ui import hud_left_layout
        return hud_left_layout.hero_menu_chat_split_rects(self, left)

    def _render_hero_focus_profile(self, surface: pygame.Surface, rect: pygame.Rect, game_state: dict) -> None:
        from game.ui import hud_summaries
        return hud_summaries.render_hero_focus_profile(self, surface, rect, game_state)

    def on_resize(self, screen_width: int, screen_height: int) -> None:
        self.screen_width = int(screen_width)
        self.screen_height = int(screen_height)
        self.inventory_panel.on_resize(self.screen_width, self.screen_height)
        self.quest_journal.on_resize(self.screen_width, self.screen_height)

    def render_messages(self, surface: pygame.Surface, left_rect: pygame.Rect | None = None) -> None:
        from game.ui import hud_messages
        return hud_messages.render_messages(self, surface, left_rect)

    def render(self, surface: pygame.Surface, game_state: dict) -> None:
        self._notification_state = game_state
        # Right panel vanishes when nothing is selected (maximize map view)
        # Fix: right menu shouldn't come up for building descriptions since left menu already shows it
        has_right_content = self._micro_view.mode != ViewMode.OVERVIEW
        _ = has_right_content  # interior/quest/chat no longer use right column
        self._show_right_panel = False

        _profiles = game_state.get("hero_profiles_by_id") or {}
        if self._pin_slot.hero_id:
            _pprof = _profiles.get(self._pin_slot.hero_id)
            if _pprof is not None:
                _idn = getattr(_pprof, "identity", None)
                if _idn is not None:
                    self._pin_slot.pinned_name = str(getattr(_idn, "name", "") or "")
        pin = self._pin_slot
        if pin.hero_id is not None:
            hero_alive = pin.hero_id in _profiles
            pin.update_liveness(hero_alive=hero_alive, now_ms=int(sim_now_ms()))
        if (
            pin.is_fallen()
            and pin.hero_id is not None
            and pin.hero_id != self._memorial_shown_for
        ):
            _pprof = _profiles.get(pin.hero_id)
            if _pprof is not None:
                from game.ui.memorial_card import MemorialRecord

                _career = getattr(_pprof, "career", None)
                _idn = getattr(_pprof, "identity", None)
                self._pending_memorial = MemorialRecord(
                    hero_id=str(pin.hero_id),
                    name=str(getattr(_idn, "name", pin.pinned_name) if _idn else pin.pinned_name),
                    hero_class=str(getattr(_idn, "hero_class", "hero") if _idn else "hero"),
                    level=int(getattr(_idn, "level", 1) if _idn else 1),
                    enemies_defeated=int(getattr(_career, "enemies_defeated", 0) if _career else 0),
                    bounties_claimed=int(getattr(_career, "bounties_claimed", 0) if _career else 0),
                    gold_earned=int(getattr(_career, "gold_earned", 0) if _career else 0),
                )
                self._memorial_shown_for = str(pin.hero_id)
        self._alert_watcher.check_low_health(_profiles, int(sim_now_ms()))

        if getattr(pin, "_just_pinned", False):
            self._watch_card_expanded = True
            self._chat_visible = False
            pin._just_pinned = False

        top, bottom, left, right, minimap, cmd, speed_rect, recall, memorial = self._compute_layout(
            surface, game_state
        )

        # WK115 BUG 1: for a (non-chat) selected hero, learn the hero card's natural
        # content height up front so the panel background + layout size to the content
        # on THIS frame (no blank padded panel, no first-frame flash). WK130: this now
        # ALSO runs when a hero is pinned (main+watch split) — previously the pinned
        # case laid out the first frame from a STALE last_content_height (whatever the
        # panel rendered last), squeezing the main menu and letting its unclipped
        # content bleed under the watch card for one frame.
        # The building panel already content-sizes its own blit; enemy/peasant fall
        # back to the legacy fraction (still no floating bar — the solo handle is gone).
        _sel_hero = game_state.get("selected_hero")
        if (
            _sel_hero is not None
            and game_state.get("selected_building") is None
            and not self._should_render_hero_menu_chat_popup(game_state)
        ):
            _main = self._left_main_rect
            if _main is not None and _main.width > 0:
                self._hero_panel.measure_content_height(
                    _sel_hero,
                    pygame.Rect(_main.x, _main.y, _main.width, _main.height),
                    debug_ui=bool(game_state.get("debug_ui", False)),
                    hero_profile=game_state.get("selected_hero_profile"),
                )
                # Re-run layout now that last_content_height is known so main_col +
                # the _panel_left background shrink to the content this frame.
                top, bottom, left, right, minimap, cmd, speed_rect, recall, memorial = self._compute_layout(
                    surface, game_state
                )

        self._panel_top.set_rect(top)
        self._panel_bottom.set_rect(bottom)
        main_col = self._left_main_rect if self._left_main_rect is not None else left
        self._panel_left.set_rect(main_col if main_col.height > 0 else left)
        self._panel_right.set_rect(right)
        self._panel_minimap.set_rect(minimap)
        chrome.strip(surface, top, True)
        chrome.strip(surface, bottom, False)

        selected_hero = game_state.get("selected_hero")
        selected_peasant = game_state.get("selected_peasant")
        selected_enemy = game_state.get("selected_enemy")
        self.left_close_rect = None
        main_col = self._left_main_rect if self._left_main_rect is not None else left
        self._last_left_rect = pygame.Rect(main_col) if main_col.width > 0 else None
        sel_building = game_state.get("selected_building")
        hero_panel_rect = main_col
        self._hero_menu_hero_rect = pygame.Rect(main_col)
        self._hero_menu_chat_rect = None
        if selected_hero is not None and sel_building is None:
            if self._should_render_hero_menu_chat_popup(game_state):
                split = self._hero_menu_chat_split_rects(main_col)
                if split is not None:
                    hero_panel_rect, chat_rect = split
                    self._hero_menu_hero_rect = hero_panel_rect
                    self._hero_menu_chat_rect = chat_rect
            self._panel_left.render(surface)
            self._hero_panel.render(
                surface,
                selected_hero,
                hero_panel_rect,
                right_close_rect=None,
                chat_open=self._hero_menu_chat_rect is not None or self._uses_pinned_watch_card_chat(str(getattr(selected_hero, "hero_id", ""))),
                debug_ui=bool(game_state.get("debug_ui", False)),
                hero_profile=game_state.get("selected_hero_profile"),
            )
            if self._hero_menu_chat_rect is not None:
                divider_y = self._hero_menu_chat_rect.top - 2
                pygame.draw.line(
                    surface,
                    self._frame_outer,
                    (main_col.x + 4, divider_y),
                    (main_col.right - 4, divider_y),
                    1,
                )
            # Pin + close must render after HeroPanel header fill or they are painted over (WK51 r6).
            self._render_pin_button(surface, main_col, game_state)
            self._render_left_close_button(surface, main_col)
        elif selected_enemy is not None and sel_building is None:
            self._panel_left.render(surface)
            self._enemy_panel.render(surface, selected_enemy, main_col)
            self._render_left_close_button(surface, main_col)
        elif selected_peasant is not None:
            self._panel_left.render(surface)
            self._render_left_close_button(surface, main_col)
            self._render_peasant_summary(surface, selected_peasant, main_col)

        self._render_left_split_handles(surface)

        self._panel_minimap.render(surface)
        self._render_radar_minimap(surface, minimap, game_state)
        self._render_watch_card_chrome(surface, minimap, game_state)

        if minimap.width > 0 and minimap.height > 0:
            sep_x = minimap.right + int(self.theme.gutter // 2)
            pygame.draw.line(surface, self._frame_outer, (sep_x, bottom.y + 8), (sep_x, bottom.bottom - 8), 2)

        self._render_recall_button(surface, recall, game_state)
        self._render_memorial_button(surface, memorial, game_state)
        sim = game_state.get("sim")
        if self.recall_rect is None:
            tier = getattr(getattr(sim, "difficulty_system", None), "current", None)
            seconds = max(0, int(sim_now_ms() - self._session_start_ms)//1000)
            difficulty = str(getattr(tier, "value", "Kingdom")).title()
            chrome.status(surface, recall, self.theme, difficulty, f"{seconds//60:02d}:{seconds%60:02d}")
        if self.memorial_btn_rect is None:
            carried = game_state.get("pending_tax_breakdown", {}).get("collector")
            if carried is not None:
                chrome.status(surface, memorial, self.theme, "In transit", f"${carried}", chrome.BRASS)


        self.quit_rect = self._top_bar.render(surface, top, game_state)
        game_state["hud_top_bar"] = self._top_bar
        # WK159: the building panel renders after the HUD (render coordinator);
        # stash the frame's game_state so the castle card can resolve the W7
        # engine seams at render time (sovereign_seams reads it defensively).
        _eng_for_panel = game_state.get("engine")
        _bp = getattr(_eng_for_panel, "building_panel", None) if _eng_for_panel is not None else None
        if _bp is not None:
            _bp.seam_game_state = game_state
        self._quest_tracker.render(surface, game_state, top)

        placing = game_state.get("placing_building_type")
        placing_bounty = bool(game_state.get("placing_bounty", False))
        pending_reward = game_state.get("pending_bounty_reward")
        bounty_cost = int(pending_reward if pending_reward is not None else BOUNTY_REWARD_LOW)
        placement_key = ("bounty", bounty_cost) if placing_bounty else ("building", placing)
        if placement_key != self._last_placing:
            self._last_placing = placement_key
            if placing_bounty:
                banner_text = f"Click map to place ${bounty_cost} bounty | Esc cancels"
                text_surf = self.theme.font_body.render(banner_text, True, COLOR_WHITE)
                self._placing_banner_cache = self._build_placing_banner(text_surf)
            elif placing:
                placing_name = str(placing).replace("_", " ").title()
                banner_text = f"Placing: {placing_name} (LMB: place, ESC: cancel)"
                text_surf = self.theme.font_body.render(banner_text, True, COLOR_WHITE)
                self._placing_banner_cache = self._build_placing_banner(text_surf)
            else:
                self._placing_banner_cache = None
        self._placing_banner_rect = None
        if self._placing_banner_cache is not None:
            bx = int(cmd.x + (cmd.width - self._placing_banner_cache.get_width()) // 2) if cmd.width > 0 else int(self.theme.margin)
            by = int(bottom.y - self._placing_banner_cache.get_height() - 6)
            if placing_bounty:
                # Leave the speed row and selected-hero rail unobstructed.
                world_left = int(main_col.right)
                bx = world_left + (surface.get_width() - world_left - self._placing_banner_cache.get_width()) // 2
                by = int(speed_rect.top - self._placing_banner_cache.get_height() - 8)
            self._placing_banner_rect = self._placing_banner_cache.get_rect(topleft=(bx, by))
            surface.blit(self._placing_banner_cache, (bx, by))

        if self.show_help:
            self._render_help(surface, origin=(self.screen_width - 310, 5))

        elapsed_ms = int(sim_now_ms()) - self._session_start_ms
        if elapsed_ms < 90000 and not self.show_help and self._placing_banner_cache is None:
            tip = _opening_hint(game_state, self._top_bar.alive_heroes)
            if tip:
                color = chrome.MINT if tip == _HIRE_TIP else chrome.CREAM
                label = TextLabel.get_surface(self.font_small, tip, color)
                # Stay between the selected-unit panel and the speed controls.
                hint_rect = label.get_rect(bottomleft=(max(20, main_col.right + 16), bottom.y - 8))
                if hint_rect.right < speed_rect.left - 8:
                    pygame.draw.rect(surface, chrome.INK, hint_rect.inflate(16, 10), border_radius=5)
                    surface.blit(label, hint_rect)

        show_left = selected_hero is not None or selected_peasant is not None or selected_enemy is not None
        self._render_wave_toast(surface)
        # WK166: dedicated quest-banner lane — quest failures/stalls no longer
        # wait behind a live wave toast (hud_toasts.render_quest_lane no-ops
        # when the shared slot is free).
        self._render_quest_banner_lane(surface)
        # A pin can own the sidebar even when no unit or building is selected.
        # Keep notices clear of its header and the camera cutout.
        self.render_messages(surface, self._watch_card_rect or (main_col if show_left else None))

        # POI discovery + interaction toasts (WK58/WK59)
        self._ensure_poi_interaction_subscription(game_state)
        self._check_poi_discoveries(game_state)
        self._render_poi_toasts(surface)

        # WK159 item 6: "+$N" coin toast on tax delivery (event-subscribed).
        self._ensure_tax_toast_subscription(game_state)
        self._render_coin_toasts(surface, game_state)

        # WK60: DEV MODE label
        self._render_dev_mode_label(surface)

        _cur = game_state.get("ui_cursor_pos")
        cursor_pos: tuple[int, int] | None
        if _cur is not None and len(_cur) >= 2:
            cursor_pos = (int(_cur[0]), int(_cur[1]))
        else:
            cursor_pos = pygame.mouse.get_pos()
        self._command_bar.render(surface, cmd, mouse_pos=cursor_pos,
                                 placing_bounty=placing_bounty, pending_bounty_reward=bounty_cost,
                                 gold=game_state.get("gold"), building=bool(placing))
        self._speed_bar.render(surface, speed_rect, cursor_pos)
        self._speed_rect = speed_rect

        # WK159 fold-in (wk162): W10 onboarding surfaces. Rendered BEFORE the
        # decree panel so an open decree panel cleanly covers the '?' chip
        # corner; the objectives panel additionally yields (modal_visible)
        # whenever the welcome card, defeat modal or decree panel is up.
        self._render_w10_onboarding(surface, game_state, cursor_pos)

        # WK159 item 2: reward-tier popover above the Bounty button + the
        # armed-cursor pending-type label (ATTACK/DEFEND/Explore + reason).
        self._render_bounty_tier_popover(surface, game_state)
        self._render_bounty_cursor_label(surface, game_state, cursor_pos)

        # WK159 item 4: Royal Decrees panel (anchored under the top-bar chip).
        if self.decree_panel.visible:
            self.decree_panel.render(surface, game_state, getattr(self._top_bar, "decrees_rect", None))

        self._right_rect = None

        if self.memorial_card.visible:
            self.memorial_card.render(surface)
        if (getattr(self, "demolish_confirm_overlay", None) is not None
                and self.demolish_confirm_overlay.visible and not self.building_interior_overlay.visible):
            self.demolish_confirm_overlay.render(surface)

        # WK61-R9: Hero-menu chat split inside left column (shrunk hero sheet + chat band).
        if self._hero_menu_chat_rect is not None and self._should_render_hero_menu_chat_popup(game_state):
            self._chat_panel.render(surface, self._hero_menu_chat_rect, game_state)

        # Command mode input display (universal Enter-key command bar)
        # Mythos S3 (hud-compose-trims): the SysFonts, full-width SRCALPHA bg fill
        # and the prompt/hint text renders were re-created EVERY frame while the
        # bar was open (and the 500ms cursor blink dirtied a full-width HUD band).
        # They are now cached and re-rendered only on buffer/blink/width change —
        # identical pixels, but the band stays clean between blink toggles.
        eng = game_state.get('engine')
        if eng and getattr(eng, '_command_mode', False):
            cmd_text = getattr(eng, '_command_buffer', '')
            cursor = "|" if (pygame.time.get_ticks() // 500) % 2 == 0 else " "
            font = getattr(self, "_cmdmode_font", None)
            if font is None:
                font = self._cmdmode_font = pygame.font.SysFont(None, 28)
            prompt_text = f"> {cmd_text}{cursor}"
            cached = getattr(self, "_cmdmode_prompt_cache", None)
            if cached is None or cached[0] != prompt_text:
                cached = (prompt_text, font.render(prompt_text, True, (255, 255, 200)))
                self._cmdmode_prompt_cache = cached
            prompt_surf = cached[1]
            bar_h = 36
            bg = getattr(self, "_cmdmode_bg", None)
            if bg is None or bg.get_width() != surface.get_width():
                bg = pygame.Surface((surface.get_width(), bar_h), pygame.SRCALPHA)
                bg.fill((20, 20, 40, 220))
                self._cmdmode_bg = bg
            y = surface.get_height() - bar_h - 4
            surface.blit(bg, (0, y))
            surface.blit(prompt_surf, (10, y + 6))
            if not cmd_text:
                hint_surf = getattr(self, "_cmdmode_hint_surf", None)
                if hint_surf is None:
                    hint_font = getattr(self, "_cmdmode_hint_font", None)
                    if hint_font is None:
                        hint_font = self._cmdmode_hint_font = pygame.font.SysFont(None, 22)
                    hint_surf = hint_font.render("Type a command (/help) or message... ESC to close", True, (120, 120, 140))
                    self._cmdmode_hint_surf = hint_surf
                surface.blit(hint_surf, (30, y + 10))

        # WK166: Quest Journal modal (J). Rendered beneath the inventory window
        # so the Bag stays topmost if both are somehow open.
        if self.quest_journal.visible and not self.building_interior_overlay.visible:
            self.quest_journal.update_hover(cursor_pos)
            self.quest_journal.render(surface, game_state)

        # WK135: hero inventory window (topmost HUD element; modal over the world).
        if self.inventory_panel.visible:
            inv_hero = self.inventory_panel.hero
            if inv_hero is None or not bool(getattr(inv_hero, "is_alive", True)):
                self.inventory_panel.close()
            else:
                self.inventory_panel.render(surface, cursor_pos=cursor_pos)
        self._render_center_error(surface)

    # ------------------------------------------------------------------
    # WK159 item 2 — armed-bounty reward tiers + pending-type cursor label
    # ------------------------------------------------------------------

    def _render_bounty_tier_popover(self, surface: pygame.Surface, game_state: dict) -> None:
        """3-chip reward picker ($25/$60/$150) shown while a bounty is armed.

        Clicking a chip re-arms for free (same contract as pressing B again);
        the current tier is highlighted. Rendered above the Bounty button and
        clamped above the speed control so neither is ever covered.
        """
        self.bounty_tier_rects = {}
        self._bounty_tier_panel_rect = None
        if not game_state.get("placing_bounty"):
            return
        anchor = self._command_bar.bounty_button_rect()
        if anchor is None:
            return
        pending = int(game_state.get("pending_bounty_reward") or BOUNTY_REWARD_LOW)
        gold = game_state.get("gold")
        tiers = (int(BOUNTY_REWARD_LOW), int(BOUNTY_REWARD_MED), int(BOUNTY_REWARD_HIGH))

        pad = 6
        gap = 4
        chip_h = 24
        label_surf = self.font_tiny.render("Reward tier", True, (200, 200, 215))
        chip_surfs: list[pygame.Surface] = []
        chip_ws: list[int] = []
        for tier in tiers:
            affordable = not isinstance(gold, int) or gold >= tier
            color = COLOR_WHITE if affordable else (150, 150, 155)
            s = self.theme.font_small.render(f"${tier}", True, color)
            chip_surfs.append(s)
            chip_ws.append(s.get_width() + 18)
        width = max(sum(chip_ws) + gap * (len(tiers) - 1) + pad * 2,
                    label_surf.get_width() + pad * 2)
        height = pad * 2 + label_surf.get_height() + 4 + chip_h

        x = int(anchor.x)
        x = max(4, min(x, surface.get_width() - width - 4))
        y = int(anchor.top) - height - 6
        # Layering: never cover the speed control or the armed-placement
        # banner — hop above whichever overlaps horizontally.
        for avoid in (getattr(self, "_speed_rect", None), self._placing_banner_rect):
            if avoid is not None and x < avoid.right and x + width > avoid.left:
                y = min(y, int(avoid.top) - height - 6)
        panel_rect = pygame.Rect(x, max(0, y), width, height)
        self._bounty_tier_panel_rect = panel_rect

        panel = pygame.Surface((width, height), pygame.SRCALPHA)
        if not NineSlice.render(panel, panel.get_rect(), self._button_tex_normal,
                                border=self._button_slice_border):
            panel.fill((35, 35, 50, 235))
        pygame.draw.rect(panel, self._frame_outer, panel.get_rect(), 2)
        panel.blit(label_surf, (pad, pad))

        cx = pad
        cy = pad + label_surf.get_height() + 4
        for idx, tier in enumerate(tiers):
            chip_local = pygame.Rect(cx, cy, chip_ws[idx], chip_h)
            selected = tier == pending
            bg = (95, 78, 30) if selected else (45, 45, 60)
            pygame.draw.rect(panel, bg, chip_local)
            pygame.draw.rect(panel, COLOR_GOLD if selected else self._frame_inner, chip_local, 2 if selected else 1)
            s = chip_surfs[idx]
            panel.blit(s, (chip_local.x + (chip_local.width - s.get_width()) // 2,
                           chip_local.y + (chip_local.height - s.get_height()) // 2))
            self.bounty_tier_rects[tier] = pygame.Rect(
                panel_rect.x + chip_local.x, panel_rect.y + chip_local.y,
                chip_local.width, chip_local.height,
            )
            cx += chip_ws[idx] + gap
        surface.blit(panel, panel_rect.topleft)

    def _rearm_bounty_tier(self, game_state: dict, reward: int) -> bool:
        """Free tier switch while armed — binds to the input seam by name."""
        eng = game_state.get("engine")
        ih = getattr(eng, "input_handler", None)
        fn = getattr(ih, "arm_bounty_placement", None)
        if callable(fn):
            try:
                fn(int(reward))
                return True
            except Exception:
                return False
        return False

    def _render_bounty_cursor_label(
        self, surface: pygame.Surface, game_state: dict, cursor_pos: tuple[int, int] | None
    ) -> None:
        """Cursor-adjacent pending-type label while a bounty is armed.

        ATTACK over a discovered lair, DEFEND over an own threatened building,
        Explore elsewhere; ineligible targets show the reason. Eligibility
        prefers the W7 engine probe seam, falling back to a read-only local
        inspection (sovereign_seams.probe_bounty_target) — placement itself
        stays authoritative engine-side.
        """
        if not game_state.get("placing_bounty") or cursor_pos is None:
            return
        x, y = int(cursor_pos[0]), int(cursor_pos[1])
        # Skip over bottom/top chrome (no placement possible there).
        if y <= self.top_bar_height or y >= surface.get_height() - self.bottom_bar_height:
            return
        panel = self._bounty_tier_panel_rect
        if panel is not None and panel.collidepoint(x, y):
            return

        reward = int(game_state.get("pending_bounty_reward") or BOUNTY_REWARD_LOW)
        engine = game_state.get("engine")
        world_xy: tuple[float, float] | None = None
        if engine is not None:
            try:
                world_xy = engine.pointer_world_xy((x, y))
            except Exception:
                world_xy = None
        if world_xy is None:
            world_xy = (float(x), float(y))
        info = sovereign_seams.probe_bounty_target(game_state, world_xy[0], world_xy[1], reward)
        # Expose the latest preview so the placement wiring can pass
        # expected_kind / expected_target_id to sim.place_player_bounty
        # (stale-target refusal) — see the wk159 wiring request.
        self.last_bounty_probe = info

        kind = str(info.get("kind", "explore"))
        target = str(info.get("target_name", "") or "")
        eligible = bool(info.get("eligible", False))
        cost = int(info.get("cost", reward))
        kind_label = {"attack": "ATTACK", "defend": "DEFEND"}.get(kind, "Explore")
        head = f"{kind_label} {target}".strip() + f"  ${cost}"
        reason = "" if eligible else str(info.get("reason", "") or "Unavailable")
        sub = reason or str(info.get("hint", "") or "")
        sub_color = (255, 160, 140) if reason else (190, 190, 200)
        head_color = (
            (255, 130, 100) if kind == "attack" else
            (130, 190, 255) if kind == "defend" else (255, 220, 140)
        )
        if not eligible:
            head_color = (170, 170, 175)

        cache_key = (head, sub, sub_color, head_color)
        cached = self._bounty_cursor_cache
        if cached is None or cached[0] != cache_key:
            pad_x, pad_y = 8, 5
            head_surf = self.theme.font_small.render(head, True, head_color)
            sub_surf = self.theme.font_small.render(sub, True, sub_color) if sub else None
            w = max(head_surf.get_width(), sub_surf.get_width() if sub_surf else 0) + pad_x * 2
            h = pad_y * 2 + head_surf.get_height() + (sub_surf.get_height() + 2 if sub_surf else 0)
            tile = pygame.Surface((w, h), pygame.SRCALPHA)
            tile.fill((18, 18, 30, 225))
            pygame.draw.rect(tile, head_color, tile.get_rect(), 1)
            tile.blit(head_surf, (pad_x, pad_y))
            if sub_surf is not None:
                tile.blit(sub_surf, (pad_x, pad_y + head_surf.get_height() + 2))
            cached = (cache_key, tile)
            self._bounty_cursor_cache = cached
        tile = cached[1]
        tx = min(x + 18, surface.get_width() - tile.get_width() - 4)
        ty = min(y + 18, surface.get_height() - self.bottom_bar_height - tile.get_height() - 4)
        surface.blit(tile, (max(0, tx), max(0, ty)))

    # ------------------------------------------------------------------
    # WK159 fold-in (wk162) — W10 onboarding render wiring
    # ------------------------------------------------------------------

    def _render_w10_onboarding(
        self, surface: pygame.Surface, game_state: dict, cursor_pos: tuple[int, int] | None
    ) -> None:
        """Render-wire the W10 modules (objectives / hire nudge / '?' chip).

        HUD owns instantiation + render per the wk162 wiring request; click
        routing stays out of scope (PM wires it at convergence). The
        objectives panel yields to any modal that claims its corner: the W10
        welcome card, the W8 defeat modal (both read defensively off the
        engine) and this round's decree panel.
        """
        engine = game_state.get("engine")
        modal_visible = bool(self.decree_panel.visible)
        for attr in ("welcome_card", "defeat_modal"):
            overlay = getattr(engine, attr, None) if engine is not None else None
            if overlay is not None and bool(getattr(overlay, "visible", False)):
                modal_visible = True
        panel = self.royal_objectives
        if panel is not None:
            try:
                panel.update(game_state, hud=self)
                panel.render(
                    surface,
                    top_bar_height=self.top_bar_height,
                    help_visible=self.show_help,
                    modal_visible=modal_visible,
                )
            except Exception:
                pass
        nudge = self._hire_nudge
        if nudge is not None:
            try:
                nudge.render(self, surface, game_state)
            except Exception:
                pass
        chip = self.help_chip
        if chip is not None:
            try:
                chip.render(
                    surface,
                    cursor_pos,
                    top_bar_height=self.top_bar_height,
                    help_open=self.show_help,
                )
            except Exception:
                pass

    # ------------------------------------------------------------------
    # WK159 item 6 — "+$N" coin toast on tax delivery
    # ------------------------------------------------------------------

    def _ensure_tax_toast_subscription(self, game_state: dict) -> None:
        """Subscribe by event name (TAX_DELIVERED_EVENT) on first render."""
        if self._tax_toast_subscribed:
            return
        sim = game_state.get("sim")
        bus = getattr(sim, "event_bus", None)
        if bus is None:
            return
        try:
            bus.subscribe(sovereign_seams.TAX_DELIVERED_EVENT, self._on_tax_delivered)
        except Exception:
            return
        self._tax_toast_subscribed = True

    def _on_tax_delivered(self, event: dict) -> None:
        try:
            amount = int(event.get("amount", event.get("gold", 0)) or 0)
        except Exception:
            amount = 0
        if amount <= 0:
            return
        self._coin_toasts.append({
            "amount": amount,
            "x": event.get("x"),
            "y": event.get("y"),
            "start_ms": int(sim_now_ms()),
        })
        if len(self._coin_toasts) > 6:
            self._coin_toasts.pop(0)

    def _render_coin_toasts(self, surface: pygame.Surface, game_state: dict) -> None:
        """Small rising "+$N" at the castle (2D) or beside the gold readout.

        Deliberately NOT part of the shared wave/quest banner lane
        (game/ui/hud_toasts.py) — tax feedback can never preempt or displace a
        critical quest banner.
        """
        if not self._coin_toasts:
            return
        now = int(game_state.get("sim_now_ms", sim_now_ms()) or 0)
        duration = 1600.0
        engine = game_state.get("engine")
        use_world = engine is not None and not getattr(engine, "_ursina_viewer", False)
        keep: list[dict] = []
        anchor_idx = 0
        for toast in self._coin_toasts:
            elapsed = max(0, now - int(toast["start_ms"]))
            if elapsed > duration:
                continue
            keep.append(toast)
            frac = elapsed / duration
            alpha = 255 if frac < 0.55 else max(0, int(255 * (1.0 - (frac - 0.55) / 0.45)))
            rise = int(28 * frac)
            pos: tuple[int, int] | None = None
            if use_world and toast.get("x") is not None and toast.get("y") is not None:
                try:
                    zoom = float(getattr(engine, "zoom", 1.0) or 1.0)
                    sx = (float(toast["x"]) - float(getattr(engine, "camera_x", 0.0) or 0.0)) * zoom
                    sy = (float(toast["y"]) - float(getattr(engine, "camera_y", 0.0) or 0.0)) * zoom
                    if 0 <= sx < surface.get_width() and 0 <= sy < surface.get_height():
                        pos = (int(sx), int(sy))
                except Exception:
                    pos = None
            if pos is None:
                gr = getattr(self._top_bar, "gold_text_rect", None)
                if gr is not None:
                    pos = (int(gr.right + 26), int(gr.bottom + 14 + anchor_idx * 16))
                else:
                    pos = (surface.get_width() // 2, self.top_bar_height + 14 + anchor_idx * 16)
                anchor_idx += 1
            text = f"+${int(toast['amount'])}"
            shadow = self.font_medium.render(text, True, (30, 24, 10))
            label = self.font_medium.render(text, True, COLOR_GOLD)
            shadow.set_alpha(alpha)
            label.set_alpha(alpha)
            draw_x = pos[0] - label.get_width() // 2
            draw_y = pos[1] - rise - label.get_height()
            surface.blit(shadow, (draw_x + 1, draw_y + 1))
            surface.blit(label, (draw_x, draw_y))
        self._coin_toasts = keep

    def is_mouse_over_menu(
        self,
        pos: tuple[int, int],
        game_state: dict,
        building_panel,
    ) -> bool:
        from game.ui import hud_menu_scroll
        return hud_menu_scroll.is_mouse_over_menu(self, pos, game_state, building_panel)

    def scroll_active_menu(
        self,
        direction: int,
        pointer_pos: tuple[int, int],
        game_state: dict,
        building_panel,
    ) -> bool:
        from game.ui import hud_menu_scroll
        return hud_menu_scroll.scroll_active_menu(self, direction, pointer_pos, game_state, building_panel)

    def handle_menu_scroll(
        self,
        pos: tuple[int, int],
        wheel_y: int,
        game_state: dict,
        building_panel,
    ) -> bool:
        from game.ui import hud_menu_scroll
        return hud_menu_scroll.handle_menu_scroll(self, pos, wheel_y, game_state, building_panel)

    def handle_click(self, mouse_pos: tuple[int, int], game_state: dict) -> str | dict | None:
        from game.ui.ui_feedback import play_ui_sound, state_audio
        action = self._handle_click(mouse_pos, game_state)
        if action is not None and action not in (
            "placement_hint_click", "sidebar_split_drag", "inventory_click", "quest_journal_click",
        ):
            play_ui_sound(state_audio(game_state))
        return action

    def _handle_click(self, mouse_pos: tuple[int, int], game_state: dict) -> str | dict | None:
        x = int(mouse_pos[0])
        y = int(mouse_pos[1])
        if self.building_interior_overlay.visible:
            result = self.building_interior_overlay.handle_click((x, y), game_state)
            if result is True:
                return "close_building_interior_unpause"
            return result if isinstance(result, dict) else "interior_click"
        profiles = game_state.get("hero_profiles_by_id") or {}
        pin = self._pin_slot
        if pin.hero_id is not None:
            hero_alive = pin.hero_id in profiles
            pin.update_liveness(hero_alive=hero_alive, now_ms=int(sim_now_ms()))

        if self.memorial_card.visible:
            if self.memorial_card.handle_click((x, y)):
                return "close_memorial_unpause"
            return None

        # WK135: inventory window is modal — it consumes every click while open
        # (X / outside-click close inside handle_click).
        if self.inventory_panel.visible:
            self.inventory_panel.handle_click((x, y))
            return "inventory_click"

        # WK166: Quest Journal is modal — it consumes every click while open.
        # A hero click returns the select action (mouse.py completes selection).
        if self.quest_journal.visible:
            journal_action = self.quest_journal.handle_click((x, y), game_state)
            if isinstance(journal_action, dict):
                return journal_action
            return "quest_journal_click"

        # WK159 item 2: armed reward-tier chips — free re-arm at the clicked
        # tier (same contract as pressing B again); consumed, never a paid
        # placement. Returns "placement_hint_click" because that action is
        # already consumed by game/input/mouse.py; see the wiring request for
        # first-class wk159 action names.
        if game_state.get("placing_bounty") and self.bounty_tier_rects:
            for tier_reward, chip_rect in self.bounty_tier_rects.items():
                if chip_rect.collidepoint((x, y)):
                    self._rearm_bounty_tier(game_state, tier_reward)
                    from game.ui.ui_feedback import play_ui_sound, state_audio
                    play_ui_sound(state_audio(game_state))
                    return "placement_hint_click"
            panel_rect = self._bounty_tier_panel_rect
            if panel_rect is not None and panel_rect.collidepoint((x, y)):
                return "placement_hint_click"

        # WK159 item 4: top-bar Decrees chip toggles the decree panel.
        decrees_rect = getattr(self._top_bar, "decrees_rect", None)
        if decrees_rect is not None and decrees_rect.collidepoint((x, y)):
            self.decree_panel.toggle()
            from game.ui.ui_feedback import play_ui_sound, state_audio
            play_ui_sound(state_audio(game_state))
            return "placement_hint_click"

        # WK159 item 4: open decree panel is modal-lite — clicks inside are
        # handled (Call to Arms via the engine seam), clicks outside close it;
        # both are consumed.
        if self.decree_panel.visible:
            if self.decree_panel.handle_click((x, y), game_state):
                from game.ui.ui_feedback import play_ui_sound, state_audio
                play_ui_sound(state_audio(game_state))
                return "placement_hint_click"
            self.decree_panel.close()
            return "placement_hint_click"

        if (game_state.get("placing_bounty") and self._placing_banner_rect is not None
                and self._placing_banner_rect.collidepoint((x, y))):
            return "placement_hint_click"

        if self._quest_tracker.handle_click((x, y)):
            return "quest_tracker_click"

        dco = getattr(self, "demolish_confirm_overlay", None)
        if dco is not None and getattr(dco, "visible", False):
            result = dco.handle_click((x, y))
            if result == "confirm":
                return "confirm_demolish"
            elif result == "cancel":
                dco.hide()
            return None

        from game.ui import hud_left_layout
        for _key, handle_rect in self._left_split_handle_rects.items():
            # WK130: hit-test the standard 8px grab band (LEFT_SPLIT_HANDLE_HIT_H),
            # matching handle_sidebar_split_pointer_down / virtual_pointer_in_hud_chrome.
            if hud_left_layout.split_handle_hit_rect(handle_rect).collidepoint((x, y)):
                if self.handle_sidebar_split_pointer_down((x, y), game_state):
                    return "sidebar_split_drag"
                return "sidebar_split_drag"

        cp = getattr(self, "_chat_panel", None)
        hmcr = getattr(self, "_hero_menu_chat_rect", None)
        if (
            cp is not None
            and cp.is_active()
            and hmcr is not None
            and hmcr.collidepoint((x, y))
        ):
            chat_click = cp.handle_click((x, y), hmcr)
            if chat_click is not None:
                return chat_click

        if (
            getattr(self, "_chat_close_rect", None) is not None
            and self._chat_close_rect.collidepoint((x, y))
            and pin.hero_id is not None
        ):
            self._chat_visible = False
            return "chat_band_close"
        if (
            getattr(self, "_chat_open_rect", None) is not None
            and self._chat_open_rect.collidepoint((x, y))
            and pin.hero_id is not None
        ):
            self._chat_visible = True
            return "chat_band_open"
        # WK135: watch-card Bag button opens the pinned hero's inventory window.
        if (
            getattr(self, "_inventory_open_rect", None) is not None
            and self._inventory_open_rect.collidepoint((x, y))
            and pin.hero_id is not None
        ):
            pinned_hero = next(
                (
                    h
                    for h in (game_state.get("heroes") or [])
                    if str(getattr(h, "hero_id", "") or "") == str(pin.hero_id)
                ),
                None,
            )
            if pinned_hero is not None:
                return {"type": "open_inventory", "hero": pinned_hero}

        if self.quit_rect is not None and self.quit_rect.collidepoint((x, y)):
            return "quit"
        if self.right_close_rect is not None and self.right_close_rect.collidepoint((x, y)):
            return "close_selection"
        if getattr(self, "pin_button_rect", None) is not None and self.pin_button_rect.collidepoint((x, y)):
            sel = game_state.get("selected_hero")
            sel_id = str(getattr(sel, "hero_id", "") or "") if sel is not None else ""
            if not sel_id:
                return None
            if pin.hero_id == sel_id:
                return "unpin_hero"
            return "pin_hero"
        if (
            self._watch_card_expanded
            and getattr(self, "watch_card_map_rect", None) is not None
            and self.watch_card_map_rect.collidepoint((x, y))
            and self._pin_slot.hero_id is not None
        ):
            wc = self.watch_card_map_world_center
            wh = self.watch_card_map_world_wh
            mr = self.watch_card_map_rect
            if (
                wc is not None
                and wh is not None
                and mr is not None
                and mr.width > 0
                and mr.height > 0
            ):
                rel_x = (x - mr.x) / float(mr.width)
                rel_y = (y - mr.y) / float(mr.height)
                wx = wc[0] + (rel_x - 0.5) * wh[0]
                wy = wc[1] + (rel_y - 0.5) * wh[1]
                return {"type": "select_hero_at_world", "wx": wx, "wy": wy}
        chev = getattr(self, "_watch_card_chevron_rect", None)
        if chev is not None and chev.collidepoint((x, y)):
            if self._pin_slot.hero_id is not None:
                self._watch_card_expanded = not self._watch_card_expanded
                return "watch_card_chevron_toggle"
        cp = getattr(self, "_chat_panel", None)
        if (
            self._chat_visible
            and getattr(self, "_watch_card_chat_rect", None) is not None
            and cp is not None
            and self._watch_card_chat_rect.collidepoint((x, y))
            and self._watch_card_expanded
            and pin.hero_id is not None
        ):
            pinned_hero = next(
                (
                    h
                    for h in (game_state.get("heroes") or [])
                    if str(getattr(h, "hero_id", "") or "") == str(pin.hero_id)
                ),
                None,
            )
            chat_active = (
                cp.is_active()
                and pinned_hero is not None
                and getattr(cp, "hero_target", None) is pinned_hero
            )
            if chat_active:
                chat_click = cp.handle_click((x, y), self._watch_card_chat_rect)
                if chat_click is not None:
                    return chat_click
            elif pinned_hero is not None:
                return {"type": "start_conversation", "hero": pinned_hero}
        if (
            getattr(self, "memorial_btn_rect", None) is not None
            and self.memorial_btn_rect.collidepoint((x, y))
            and self._pending_memorial is not None
        ):
            self.memorial_card.show(self._pending_memorial)
            return "open_memorial"
        # WK61-FEAT-005: Check hero panel chat button before close button
        if (
            game_state.get("selected_hero") is not None
            and game_state.get("selected_building") is None
        ):
            hero_click = self._hero_panel.handle_click((x, y))
            if hero_click is not None:
                return hero_click
        if self.left_close_rect is not None and self.left_close_rect.collidepoint((x, y)):
            return "close_selection"
        if getattr(self, "recall_rect", None) is not None and self.recall_rect.collidepoint((x, y)):
            if not pin.is_fallen():
                return "recall_pinned_hero"
            return None
        action = self._command_bar.handle_click((x, y))
        if action:
            return action
        if getattr(self, "_speed_rect", None) is not None and self._speed_bar.handle_click((x, y)):
            from game.ui.ui_feedback import play_ui_sound, state_audio
            play_ui_sound(state_audio(game_state))
            return None
        return None

