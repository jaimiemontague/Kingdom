"""WK166 — Quest Journal panel (Agent 08).

Standalone hotkey panel (J; registered in help/F3) that finally gives quests a
player-facing surface outside the Create Quest modal (quest audit #6 / UX gaps
1-5). Centered modal modeled on ``QuestCreatePanel`` / ``InventoryPanel``.

Sections (tabs):
- Active    — accepted quest chains + accepted simple quests
- Offered   — offered chains + open Herald's Post quests
- Chronicle — recently resolved chains (completed / failed / abandoned)
- Herald    - the realm's founding account and reports from the simulation

Per entry: name + phase timeline, assigned hero (clickable -> select+center),
live objective text, per-phase elapsed sim-time, stall banner with reason,
reward incl. escrow state, click-to-center on the target, and a confirm-click
Abandon button wired to ``abandon_chain`` / the quest-fail path.

wk165 compatibility (quests land IN PARALLEL): every new fact — bounded
resolved history, ``stall_reason``, ``escrow_state``, per-phase ``started_ms``
— is read BY NAME with graceful absence. The panel is fully functional against
today's snapshots (phase elapsed falls back to the phase history records and
the live chain's ``current_phase_started_ms``) and automatically lights up when
the wk165 fields appear.

Determinism note: presentation-only. The only sim mutations are the explicit
player action Abandon (``quest_chain_system.abandon_chain`` / quest-fail path)
on a confirmed click. Elapsed values read sim-time from the game_state snapshot
(``sim_now_ms``), never wall clock.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pygame

from game.sim.timebase import now_ms as sim_now_ms
from game.ui.chat_panel import _wrap_text
from game.ui.quest_view_panel import QuestViewPanel, quest_target_label
from game.ui.theme import UITheme
from game.ui.widgets import ModalPanel, NineSlice, TextLabel


SECTION_ORDER: tuple[str, ...] = ("active", "offered", "chronicle", "herald")

SECTION_LABELS = {
    "active": "Active",
    "offered": "Offered",
    "chronicle": "Chronicle",
    "herald": "Herald",
}

_EMPTY_COPY = {
    "active": "No quests underway. Accept an offer or create one at the Herald's Post.",
    "offered": "Nothing on offer. Open the Herald's Post to create a quest.",
    "chronicle": "No resolved quests yet - finished and failed quests will be chronicled here.",
}

_QUEST_TYPE_LABELS = {
    "raid_lair": "Raid Lair",
    "slay_enemy_type": "Slay Enemies",
    "find_poi": "Find POI",
    "explore_far": "Explore Far",
}

_STATUS_LABELS = {
    "offered": "Offered",
    "active": "Active",
    "stalled": "Stalled",
    "completed": "Completed",
    "failed": "Failed",
    "abandoned": "Abandoned",
}

_STATUS_COLORS = {
    "offered": (190, 210, 255),
    "active": (220, 190, 90),
    "stalled": (255, 176, 86),
    "completed": (110, 200, 110),
    "failed": (235, 120, 120),
    "abandoned": (200, 160, 120),
}

_PHASE_LABELS = {
    "offered": "OFFERED",
    "active": "NOW",
    "completed": "DONE",
    "upcoming": "NEXT",
    "failed": "FAIL",
}

_PHASE_COLORS = {
    "offered": (180, 180, 170),
    "active": (220, 190, 90),
    "completed": (110, 200, 110),
    "upcoming": (160, 160, 170),
    "failed": (230, 120, 120),
}

# Reason copy shared shape with hud_notifications.FAILURE_REASONS (kept local so
# the journal renders even if the notification module changes shape).
REASON_COPY = {
    "hero_died": "the hero fell",
    "hero_lost": "the hero was lost",
    "hero_missing": "the hero went missing",
    "hero_captured": "the hero was captured",
    "target_missing": "the target is missing",
    "target_gone": "the target is gone",
    "target_lost": "the target was lost",
    "target_cleared": "the target was already cleared",
    "target_cleared_by_others": "the target was cleared by others",
    "captured_target_missing": "the captive could not be found",
    "giver_destroyed": "the Herald's Post was destroyed",
    "timeout": "time ran out",
    "expired": "the offer expired",
    "abandoned": "abandoned by royal decree",
    "no_hero": "no hero has taken it up",
    "no_hero_assigned": "no hero has taken it up",
    "hero_distracted": "the hero is off-task",
    "target_unreachable": "the target cannot be reached",
    "no_progress": "no progress is being made",
    "quest_timeout": "no progress for too long",
}


def reason_text(reason: str) -> str:
    key = str(reason or "").strip()
    if not key:
        return ""
    return REASON_COPY.get(key, key.replace("_", " "))


def _read(obj: Any, name: str, default: Any = None) -> Any:
    """Field read that works for snapshots, SimpleNamespace stand-ins and dicts."""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def format_sim_duration(ms: Any) -> str:
    """'45s' / '12m 05s' / '1h 03m' — sim-time, '—' when unknown."""
    try:
        value = int(ms)
    except (TypeError, ValueError):
        return "-"
    if value < 0:
        return "-"
    seconds = value // 1000
    if seconds < 60:
        return f"{seconds}s"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes}m {seconds % 60:02d}s"
    return f"{minutes // 60}h {minutes % 60:02d}m"


@dataclass(slots=True)
class PhaseRow:
    status: str
    title: str
    elapsed_text: str = ""


@dataclass(slots=True)
class JournalEntry:
    kind: str                      # "chain" | "quest"
    key: str
    name: str
    status: str                    # offered/active/stalled/completed/failed/abandoned
    section: str                   # active/offered/chronicle
    hero_id: str = ""
    hero_name: str = ""
    objective: str = ""
    target_name: str = ""
    target_position: tuple[float, float] | None = None
    reward_gold: int = 0
    escrow_text: str = ""          # "" until wk165 escrow facts exist
    stall_reason: str = ""
    phases: list[PhaseRow] = field(default_factory=list)
    resolved_at_ms: int = 0
    resolved_ago_text: str = ""
    outcome_reason: str = ""
    abandonable: bool = False
    abandon_id: Any = None


def _sim_from(game_state: dict[str, Any]) -> Any:
    return game_state.get("sim") or getattr(game_state.get("engine"), "sim", None)


def _sim_now(game_state: dict[str, Any]) -> int:
    try:
        value = game_state.get("sim_now_ms")
        if value is not None:
            return int(value)
    except (TypeError, ValueError):
        pass
    return int(sim_now_ms())


def _escrow_display(source: Any, facts: dict[str, Any]) -> str:
    """wk165 escrow state by name with graceful absence ('' hides the suffix)."""
    state = str(_read(source, "escrow_state", "") or "")
    if not state and isinstance(facts, dict):
        state = str(facts.get("escrow_state", "") or "")
        if not state and facts.get("reward_escrowed"):
            state = "escrowed"
    state = state.strip().lower()
    if not state:
        return ""
    return {
        "escrowed": "escrowed",
        "held": "escrowed",
        "paid": "paid out",
        "released": "paid out",
        "refunded": "refunded",
        "forfeit": "forfeit",
        "forfeited": "forfeit",
    }.get(state, state.replace("_", " "))


def _phase_times(phase: Any) -> tuple[int | None, int | None]:
    """(started_ms, completed_ms) from wk165 fields, else from phase history."""
    started = _read(phase, "started_ms", None)
    completed = _read(phase, "completed_ms", None)
    try:
        started = int(started) if started is not None else None
    except (TypeError, ValueError):
        started = None
    try:
        completed = int(completed) if completed is not None else None
    except (TypeError, ValueError):
        completed = None
    if started is None or completed is None:
        for record in tuple(_read(phase, "history", ()) or ()):
            event = str(_read(record, "event", "") or "")
            at_ms = _read(record, "at_ms", None)
            try:
                at_ms = int(at_ms)
            except (TypeError, ValueError):
                continue
            if started is None and event == "phase_started":
                started = at_ms
            elif completed is None and event == "phase_completed":
                completed = at_ms
    return started, completed


def _live_chain(game_state: dict[str, Any], chain: Any) -> Any:
    sim = _sim_from(game_state)
    system = getattr(sim, "quest_chain_system", None)
    getter = getattr(system, "get_chain", None)
    if not callable(getter):
        return None
    try:
        return getter(_read(chain, "chain_id", None))
    except Exception:
        return None


def _stall_reason_of(chain: Any, live: Any, facts: dict[str, Any]) -> str:
    """wk165 stall facts, read by name with graceful absence."""
    for source in (chain, live):
        if source is None:
            continue
        reason = str(_read(source, "stall_reason", "") or "")
        if reason:
            return reason
        if str(_read(source, "status", "") or "") == "stalled":
            return str(_read(source, "stall_reason", "") or "stalled")
        if _read(source, "stalled", False):
            return str(_read(source, "stall_reason", "") or "stalled")
    if isinstance(facts, dict):
        reason = str(facts.get("stall_reason", "") or "")
        if reason:
            return reason
    return ""


def _chain_entry(game_state: dict[str, Any], chain: Any, now_ms: int) -> JournalEntry:
    status = str(_read(chain, "status", "") or "").strip().lower()
    live = _live_chain(game_state, chain)
    facts = _read(live, "facts", None)
    if not isinstance(facts, dict):
        facts = {}
    stall_reason = _stall_reason_of(chain, live, facts)
    hero_id = str(_read(chain, "assigned_hero_id", "") or "")
    hero_name = QuestViewPanel._hero_name_from_id(game_state, hero_id)
    reward = QuestViewPanel._chain_reward_gold(game_state, chain)

    phases: list[PhaseRow] = []
    live_phase_started = _read(live, "current_phase_started_ms", None)
    for phase in tuple(_read(chain, "phases", ()) or ()):
        p_status = str(_read(phase, "status", "") or "upcoming")
        started, completed = _phase_times(phase)
        elapsed_text = ""
        if p_status == "active":
            if started is None and live_phase_started is not None:
                try:
                    started = int(live_phase_started)
                except (TypeError, ValueError):
                    started = None
            if started is not None:
                elapsed_text = f"{format_sim_duration(max(0, now_ms - started))} elapsed"
        elif p_status in ("completed", "failed") and started is not None and completed is not None:
            elapsed_text = f"took {format_sim_duration(max(0, completed - started))}"
        phases.append(PhaseRow(status=p_status, title=str(_read(phase, "title", "") or "Phase"),
                               elapsed_text=elapsed_text))

    objective = str(_read(chain, "current_phase_title", "") or "")
    target_name = str(_read(chain, "target_name", "") or "")
    target_position = _read(chain, "target_position", None)
    if isinstance(target_position, (tuple, list)) and len(target_position) >= 2:
        try:
            target_position = (float(target_position[0]), float(target_position[1]))
        except (TypeError, ValueError):
            target_position = None
    else:
        target_position = None

    section = "offered" if status == "offered" else "active"
    if status in ("completed", "failed", "abandoned"):
        section = "chronicle"
    display_status = "stalled" if (stall_reason and status in ("active", "stalled")) else status

    return JournalEntry(
        kind="chain",
        key=f"chain:{_read(chain, 'chain_id', '')}",
        name=str(_read(chain, "name", "") or "Quest Chain"),
        status=display_status or "active",
        section=section,
        hero_id=hero_id,
        hero_name=hero_name,
        objective=objective,
        target_name=target_name,
        target_position=target_position,
        reward_gold=int(reward or 0),
        escrow_text=_escrow_display(chain, facts),
        stall_reason=stall_reason,
        phases=phases,
        abandonable=status in ("offered", "active", "stalled"),
        abandon_id=_read(chain, "chain_id", None),
    )


def _quest_entry(game_state: dict[str, Any], quest: Any) -> JournalEntry:
    qtype = str(_read(quest, "quest_type", "") or "")
    type_label = _QUEST_TYPE_LABELS.get(qtype, qtype.replace("_", " ").title() or "Quest")
    target_name = quest_target_label(quest)
    is_open = bool(_read(quest, "is_open", False))
    hero_name = "" if is_open else str(_read(quest, "accepted_by_name", "") or "")
    objective = target_name
    if qtype == "slay_enemy_type" and not is_open:
        objective = (f"{target_name} "
                     f"({int(_read(quest, 'progress', 0) or 0)}/{int(_read(quest, 'count', 1) or 1)})")
    stall_reason = str(_read(quest, "stall_reason", "") or "")
    if not stall_reason and _read(quest, "stalled_at_ms", None) is not None:
        # wk165 watchdog: Quest.stalled_at_ms set once QUEST_STALLED fires.
        stall_reason = "quest_timeout"

    target = _read(quest, "target", None)
    position: tuple[float, float] | None = None
    for x_name, y_name in (("center_x", "center_y"), ("x", "y")):
        tx = getattr(target, x_name, None)
        ty = getattr(target, y_name, None)
        if tx is not None and ty is not None:
            try:
                position = (float(tx), float(ty))
            except (TypeError, ValueError):
                position = None
            break

    return JournalEntry(
        kind="quest",
        key=f"quest:{_read(quest, 'quest_id', id(quest))}",
        name=f"{type_label} - {target_name}",
        status="stalled" if stall_reason else ("offered" if is_open else "active"),
        section="offered" if is_open else "active",
        hero_id=str(_read(quest, "accepted_by", "") or _read(quest, "accepted_by_id", "") or ""),
        hero_name=hero_name,
        objective=objective,
        target_name=target_name,
        target_position=position,
        reward_gold=int(_read(quest, "reward", 0) or 0),
        escrow_text=_escrow_display(quest, {}) or "escrowed",
        stall_reason=stall_reason,
        abandonable=True,
        abandon_id=quest,
    )


def _resolved_chain_records(game_state: dict[str, Any]) -> list[Any]:
    """wk165 bounded resolved history when it exists, archived lists otherwise."""
    sim = _sim_from(game_state)
    system = getattr(sim, "quest_chain_system", None)
    # wk165 read models first (by name, graceful absence).
    for getter_name in (
        "get_resolved_chain_snapshots",
        "get_recent_resolved_chains",
        "get_chain_history_snapshots",
        "get_resolved_chains",
    ):
        getter = getattr(system, getter_name, None)
        if callable(getter):
            try:
                records = list(getter() or [])
            except Exception:
                records = []
            if records:
                return records
    for key in ("quest_chain_history", "resolved_quest_chains"):
        records = game_state.get(key)
        if records:
            try:
                return list(records)
            except TypeError:
                return [records]
    out: list[Any] = []
    for attr in ("completed_chains", "failed_chains"):
        try:
            out.extend(list(getattr(system, attr, ()) or ()))
        except TypeError:
            pass
    return out


def _resolved_entry(game_state: dict[str, Any], record: Any, now_ms: int) -> JournalEntry:
    status = str(_read(record, "status", "") or "").strip().lower() or "completed"
    reason = str(_read(record, "fail_reason", "") or _read(record, "reason", "") or "")
    if not reason:
        for item in reversed(list(_read(record, "history", ()) or ())):
            event = str(_read(item, "event", "") or "")
            if event in ("chain_failed", "chain_completed"):
                reason = str(_read(item, "reason", "") or "")
                break
    if status == "failed" and reason == "abandoned":
        status = "abandoned"

    resolved_at = 0
    for name in ("resolved_at_ms", "completed_at_ms", "failed_at_ms"):
        value = _read(record, name, 0)
        try:
            value = int(value or 0)
        except (TypeError, ValueError):
            value = 0
        resolved_at = max(resolved_at, value)
    ago = f"{format_sim_duration(max(0, now_ms - resolved_at))} ago" if resolved_at > 0 else ""

    hero_id = str(_read(record, "assigned_hero_id", "") or "")
    hero_name = str(_read(record, "hero_name", "") or "") or QuestViewPanel._hero_name_from_id(game_state, hero_id)
    facts = _read(record, "facts", None)
    if not isinstance(facts, dict):
        facts = {}

    return JournalEntry(
        kind="chain",
        key=f"resolved:{_read(record, 'chain_id', id(record))}",
        name=str(_read(record, "name", "") or "Quest Chain"),
        status=status,
        section="chronicle",
        hero_id=hero_id,
        hero_name=hero_name,
        reward_gold=int(_read(record, "reward_gold", 0) or 0),
        escrow_text=_escrow_display(record, facts),
        resolved_at_ms=resolved_at,
        resolved_ago_text=ago,
        outcome_reason=reason,
        abandonable=False,
    )


def collect_journal_data(game_state: dict[str, Any]) -> dict[str, list[JournalEntry]]:
    """Pure read-model collection (headless-testable; never mutates sim state)."""
    now_ms = _sim_now(game_state)
    data: dict[str, list[JournalEntry]] = {"active": [], "offered": [], "chronicle": []}

    for chain in QuestViewPanel._active_chain_snapshots_from(game_state):
        entry = _chain_entry(game_state, chain, now_ms)
        data[entry.section].append(entry)

    for quest in QuestViewPanel._active_quests_from(game_state):
        entry = _quest_entry(game_state, quest)
        data[entry.section].append(entry)

    resolved = [_resolved_entry(game_state, record, now_ms)
                for record in _resolved_chain_records(game_state)]
    resolved.sort(key=lambda e: -int(e.resolved_at_ms))
    data["chronicle"].extend(resolved[:12])
    return data


class QuestJournalPanel:
    """Centered modal Quest Journal (J). Presentation-only except Abandon."""

    def __init__(self, screen_width: int, screen_height: int):
        self.screen_width = int(screen_width)
        self.screen_height = int(screen_height)
        self.visible = False
        self.section = "active"
        self.scroll_px = 0
        self.theme = UITheme()
        # Readable at 1024x576 AND 1920x1080 (no 7px text): 26/20/18px fonts.
        self._font_header = pygame.font.Font(None, 30)
        self._font_name = pygame.font.Font(None, 24)
        self._font_body = pygame.font.Font(None, 20)
        self._font_small = pygame.font.Font(None, 18)

        self._panel_tex_modal = "assets/ui/kingdomsim_ui_cc0/panels/panel_modal.png"
        self._button_tex_normal = "assets/ui/kingdomsim_ui_cc0/buttons/button_normal.png"
        self._button_tex_hover = "assets/ui/kingdomsim_ui_cc0/buttons/button_hover.png"
        self._slice_border = 6

        self.modal = ModalPanel(
            screen_width=self.screen_width,
            screen_height=self.screen_height,
            panel_width=640,
            panel_height=620,
            texture_path=self._panel_tex_modal,
            slice_border=8,
        )

        # Hit rects rebuilt every render.
        self.close_rect: pygame.Rect | None = None
        self.tab_rects: dict[str, pygame.Rect] = {}
        self._hero_rects: list[tuple[pygame.Rect, str]] = []
        self._center_rects: list[tuple[pygame.Rect, tuple[float, float]]] = []
        self._abandon_rects: list[tuple[pygame.Rect, str]] = []
        self._abandon_by_key: dict[str, JournalEntry] = {}
        self._pending_abandon_key: str = ""
        self._content_h = 0
        self._viewport: pygame.Rect | None = None
        self._mouse_pos: tuple[int, int] = (0, 0)
        self.feedback: str = ""
        self._herald_key = None
        self._herald_rows = ()

    # ------------------------------------------------------------------
    # Open / close / resize
    # ------------------------------------------------------------------
    def open(self, game_state: dict[str, Any] | None = None, section: str = "") -> None:
        self.visible = True
        if section in SECTION_ORDER:
            self.section = section
        self.scroll_px = 0
        self._pending_abandon_key = ""
        self.feedback = ""

    def close(self) -> None:
        self.visible = False
        self._pending_abandon_key = ""
        self.feedback = ""

    def toggle(self, game_state: dict[str, Any] | None = None) -> None:
        if self.visible:
            self.close()
        else:
            self.open(game_state)

    def on_resize(self, screen_width: int, screen_height: int) -> None:
        self.screen_width = int(screen_width)
        self.screen_height = int(screen_height)
        self.modal.screen_width = self.screen_width
        self.modal.screen_height = self.screen_height
        self.modal._backdrop_cache = None

    def _ensure_screen_size(self, surface: pygame.Surface) -> None:
        w, h = surface.get_size()
        if (w, h) != (self.screen_width, self.screen_height):
            self.on_resize(w, h)
        self.modal.panel_height = max(400, min(640, self.screen_height - 24))
        self.modal.panel_width = max(480, min(680, self.screen_width - 40))

    def update_hover(self, pos: tuple[int, int]) -> None:
        self._mouse_pos = (int(pos[0]), int(pos[1]))

    # ------------------------------------------------------------------
    # Scroll
    # ------------------------------------------------------------------
    def apply_scroll(self, wheel_y: int) -> bool:
        if not self.visible:
            return False
        viewport_h = self._viewport.height if self._viewport is not None else 400
        max_scroll = max(0, self._content_h - viewport_h)
        if max_scroll <= 0 and self.scroll_px <= 0:
            return True  # modal still captures the wheel
        self.scroll_px = max(0, min(max_scroll, self.scroll_px - int(wheel_y) * 28))
        return True

    # ------------------------------------------------------------------
    # Click handling
    # ------------------------------------------------------------------
    def handle_click(self, pos: tuple[int, int], game_state: dict[str, Any]) -> dict | bool | None:
        """Returns a dict action (hero select) or True when consumed."""
        if not self.visible:
            return None
        from game.ui.ui_feedback import play_ui_sound, state_audio
        audio = state_audio(game_state or {})
        point = (int(pos[0]), int(pos[1]))
        panel_rect = self.modal.get_panel_rect()

        if self.close_rect is not None and self.close_rect.collidepoint(point):
            self.close()
            play_ui_sound(audio)
            return True
        if not panel_rect.collidepoint(point):
            self.close()
            return True

        for key, rect in self.tab_rects.items():
            if rect.collidepoint(point):
                if key != self.section:
                    self.section = key
                    self.scroll_px = 0
                    self._pending_abandon_key = ""
                    self.feedback = ""
                play_ui_sound(audio)
                return True

        for rect, hero_id in self._hero_rects:
            if rect.collidepoint(point):
                hero = self._find_hero(game_state, hero_id)
                if hero is None:
                    self.feedback = "That hero is no longer with us."
                    play_ui_sound(audio, "ui_error")
                    return True
                self._center_on(game_state, getattr(hero, "x", None), getattr(hero, "y", None))
                # No sound here: HUD.handle_click plays the click for dict actions.
                self.close()
                return {"type": "select_hero", "hero": hero}

        for rect, position in self._center_rects:
            if rect.collidepoint(point):
                self._center_on(game_state, position[0], position[1])
                play_ui_sound(audio, "ui_confirm")
                return True

        for rect, key in self._abandon_rects:
            if rect.collidepoint(point):
                if self._pending_abandon_key == key:
                    ok = self._abandon(game_state, key)
                    self._pending_abandon_key = ""
                    self.feedback = "Quest abandoned." if ok else "Could not abandon that quest."
                    play_ui_sound(audio, "ui_confirm" if ok else "ui_error")
                else:
                    self._pending_abandon_key = key
                    self.feedback = "Click Confirm to abandon - the escrow follows the refund rules."
                    play_ui_sound(audio)
                return True

        # Any other click inside the panel clears a pending confirm.
        if self._pending_abandon_key:
            self._pending_abandon_key = ""
            self.feedback = ""
        return True

    @staticmethod
    def _find_hero(game_state: dict[str, Any], hero_id: str) -> Any:
        if not hero_id:
            return None
        sim = _sim_from(game_state)
        heroes = game_state.get("heroes") or getattr(sim, "heroes", ()) or ()
        for hero in heroes:
            if str(getattr(hero, "hero_id", "") or "") == str(hero_id):
                return hero
        return None

    @staticmethod
    def _center_on(game_state: dict[str, Any], x: Any, y: Any) -> None:
        if x is None or y is None:
            return
        engine = game_state.get("engine")
        center = getattr(engine, "center_camera_on_world_pos", None)
        if callable(center):
            try:
                center(float(x), float(y))
            except (TypeError, ValueError):
                pass

    def _abandon(self, game_state: dict[str, Any], key: str) -> bool:
        entry = self._abandon_by_key.get(key)
        if entry is None or not entry.abandonable:
            return False
        sim = _sim_from(game_state)
        bus = getattr(sim, "event_bus", None)
        if entry.kind == "chain":
            system = getattr(sim, "quest_chain_system", None)
            abandon = getattr(system, "abandon_chain", None)
            if not callable(abandon):
                return False
            try:
                return bool(abandon(entry.abandon_id, event_bus=bus))
            except Exception:
                return False
        # Simple quest: wk165 public abandon first, then the quest-fail path
        # (same refund semantics the sim applies to a failed quest).
        quest_system = getattr(sim, "quest_system", None)
        quest = entry.abandon_id
        for name in ("abandon_quest", "cancel_quest"):
            fn = getattr(quest_system, name, None)
            if callable(fn):
                try:
                    fn(quest, event_bus=bus, reason="abandoned")
                    return True
                except TypeError:
                    try:
                        fn(quest)
                        return True
                    except Exception:
                        return False
                except Exception:
                    return False
        fail = getattr(quest_system, "_fail", None)
        if callable(fail):
            try:
                fail(quest, bus, reason="abandoned")
                return True
            except Exception:
                return False
        return False

    # ------------------------------------------------------------------
    # Render
    # ------------------------------------------------------------------
    def _pill(self, surface: pygame.Surface, rect: pygame.Rect, text: str, *,
              selected: bool = False, danger: bool = False) -> None:
        hovered = rect.collidepoint(self._mouse_pos)
        if danger:
            pygame.draw.rect(surface, (84, 42, 42) if (hovered or selected) else (62, 38, 40), rect)
            border = (230, 120, 120) if (hovered or selected) else (150, 90, 90)
        else:
            tex = self._button_tex_hover if (hovered or selected) else self._button_tex_normal
            if not NineSlice.render(surface, rect, tex, border=self._slice_border):
                pygame.draw.rect(surface, (70, 80, 100) if (hovered or selected) else (50, 50, 65), rect)
            border = (220, 190, 90) if selected else ((120, 130, 160) if hovered else self.theme.panel_border)
        pygame.draw.rect(surface, border, rect, 2 if selected else 1)
        label = self._font_small.render(text, True, (240, 225, 225) if danger else self.theme.text)
        surface.blit(label, (rect.centerx - label.get_width() // 2,
                             rect.centery - label.get_height() // 2))

    def render(self, surface: pygame.Surface, game_state: dict[str, Any]) -> list[str]:
        """Render the journal; returns the text lines drawn (headless assertions)."""
        lines: list[str] = []
        if not self.visible:
            return lines
        self._ensure_screen_size(surface)
        self.modal.render_backdrop(surface)
        self.modal.render_panel(surface)
        panel_rect = self.modal.get_panel_rect()
        pad = 14

        # Header.
        header_rect = pygame.Rect(panel_rect.x + 8, panel_rect.y + 8, panel_rect.width - 16, 40)
        if not NineSlice.render(surface, header_rect, self._button_tex_normal, border=self._slice_border):
            pygame.draw.rect(surface, (45, 45, 60), header_rect)
            pygame.draw.rect(surface, self.theme.panel_border, header_rect, 1)
        title = self._font_header.render("Quest Journal", True, self.theme.text)
        shadow = self._font_header.render("Quest Journal", True, (20, 20, 30))
        ty = header_rect.y + (header_rect.height - title.get_height()) // 2
        surface.blit(shadow, (header_rect.x + 13, ty + 1))
        surface.blit(title, (header_rect.x + 12, ty))
        lines.append("Quest Journal")
        hint = self._font_small.render("J / Esc closes", True, (185, 185, 200))
        surface.blit(hint, (header_rect.right - 40 - hint.get_width(),
                            header_rect.y + (header_rect.height - hint.get_height()) // 2))

        close_rect = pygame.Rect(header_rect.right - 28, header_rect.y + (header_rect.height - 20) // 2, 20, 20)
        self._pill(surface, close_rect, "X")
        self.close_rect = pygame.Rect(close_rect)

        game_state = game_state or {}
        data = collect_journal_data(game_state)
        news = game_state.get("kingdom_news") or ()

        # Tabs.
        self.tab_rects = {}
        tabs_y = header_rect.bottom + 8
        sections = SECTION_ORDER if news or game_state.get("kingdom_history") else SECTION_ORDER[:-1]
        if self.section not in sections:
            self.section = "active"
            self.scroll_px = 0
        tab_w = (panel_rect.width - pad * 2 - 6 * (len(sections) - 1)) // len(sections)
        for i, key in enumerate(sections):
            rect = pygame.Rect(panel_rect.x + pad + i * (tab_w + 6), tabs_y, tab_w, 28)
            count = len(news) if key == "herald" else len(data[key])
            label = f"{SECTION_LABELS[key]} ({count})"
            self._pill(surface, rect, label, selected=(key == self.section))
            self.tab_rects[key] = rect
            lines.append(label)

        # Content viewport.
        footer_h = 26
        viewport = pygame.Rect(panel_rect.x + pad, tabs_y + 28 + 8,
                               panel_rect.width - pad * 2,
                               panel_rect.bottom - pad - footer_h - (tabs_y + 28 + 8))
        self._viewport = pygame.Rect(viewport)
        pygame.draw.rect(surface, (30, 32, 40), viewport)
        pygame.draw.rect(surface, (70, 70, 90), viewport, 1)

        self._hero_rects = []
        self._center_rects = []
        self._abandon_rects = []
        self._abandon_by_key = {}

        entries = data.get(self.section, [])
        clip_before = surface.get_clip()
        surface.set_clip(viewport)
        try:
            y = viewport.y + 8 - int(self.scroll_px)
            if self.section == "herald":
                y = self._render_herald(surface, viewport, y, game_state, lines)
            elif not entries:
                msg = _EMPTY_COPY.get(self.section, "Nothing here yet.")
                empty = self._font_body.render(msg, True, (165, 170, 185))
                surface.blit(empty, (viewport.x + 10, viewport.y + 12))
                lines.append(msg)
                y += empty.get_height() + 12
            for entry in entries:
                y = self._render_entry(surface, viewport, y, entry, lines)
            self._content_h = (y + int(self.scroll_px)) - viewport.y
        finally:
            surface.set_clip(clip_before)

        max_scroll = max(0, self._content_h - viewport.height)
        self.scroll_px = max(0, min(self.scroll_px, max_scroll))
        if max_scroll > 0:
            # Simple scrollbar.
            track = pygame.Rect(viewport.right - 6, viewport.y + 2, 4, viewport.height - 4)
            pygame.draw.rect(surface, (55, 58, 70), track)
            knob_h = max(24, int(track.height * viewport.height / max(1, self._content_h)))
            knob_y = track.y + int((track.height - knob_h) * (self.scroll_px / max_scroll))
            pygame.draw.rect(surface, (120, 125, 150), pygame.Rect(track.x, knob_y, 4, knob_h))

        # Footer: feedback / hint.
        hint = "Click a hero to select & center - wheel scrolls"
        if self.section == "herald":
            hint = "Reports appear newest first." + (" Scroll for earlier news." if max_scroll else "")
        footer_text = self.feedback or hint
        footer_color = (230, 150, 120) if self.feedback else (150, 155, 170)
        pos = (panel_rect.x + pad, panel_rect.bottom - pad - self._font_small.get_height())
        TextLabel.render(surface, self._font_small, footer_text, pos, footer_color, shadow_color=(36, 32, 25))
        lines.append(footer_text)
        return lines

    def _render_herald(self, surface, viewport, y, state, lines):
        """Display verified reports separately from the quest archive and its controls."""
        name = str(state.get("kingdom_name") or "Kingdom").strip()
        history = str(state.get("kingdom_history") or "").strip()
        news = tuple(state.get("kingdom_news") or ())
        width = viewport.width - 60
        key = (width, name, history, news)
        if self._herald_key != key:
            self._herald_key = key
            rows = [(history, "", _wrap_text(self._font_body, history, width))]
            for report in news:
                stamp, gap, text = report.partition("   ")
                if not gap or ":" not in stamp:
                    stamp, text = "", report
                space = 56 if stamp else 0
                rows.append((report, stamp, _wrap_text(self._font_body, text, width - space)))
            self._herald_rows = rows

        gold = (238, 198, 125)
        rule = (127, 105, 78)
        ink = (229, 230, 224)
        x = viewport.left + 30
        title = self._truncate(f"The {name} Herald", width, self._font_header)
        title_w = self._font_header.size(title)[0]
        tx = viewport.centerx - title_w // 2
        y += 7
        TextLabel.render(surface, self._font_header, title, (tx, y), gold)
        lines.append(title)
        middle = y + self._font_header.get_height() // 2
        if tx - x > 12:
            pygame.draw.line(surface, rule, (x, middle), (tx - 10, middle))
            pygame.draw.line(surface, rule, (tx + title_w + 10, middle), (x + width, middle))
        y += self._font_header.get_height() + 13
        for index, (text, stamp, wrapped) in enumerate(self._herald_rows):
            if not text:
                continue
            if index <= 1:
                heading = "FOUNDING RECORD" if index == 0 else "REPORTS FROM THE REALM"
                TextLabel.render(surface, self._font_small, heading, (x, y), gold)
                lines.append(heading)
                y += self._font_small.get_height() + 6
            if stamp:
                TextLabel.render(surface, self._font_small, stamp, (x, y), (138, 210, 194))
            elif index:
                pygame.draw.circle(surface, (114, 195, 181), (x - 12, y + 7), 3)
            for row in wrapped:
                if y + self._font_body.get_height() >= viewport.top and y < viewport.bottom:
                    TextLabel.render(surface, self._font_body, row, (x + 56 if stamp else x, y), ink)
                y += self._font_body.get_height() + 4
            lines.append(text)
            y += 6
            if index < len(self._herald_rows) - 1:
                pygame.draw.line(surface, (60, 66, 82) if index else rule, (x, y), (x + width, y))
            y += 10
        if not news:
            empty = "No reports have reached the Herald yet."
            TextLabel.render(surface, self._font_body, empty, (x, y), (174, 182, 195))
            lines.append(empty)
            y += self._font_body.get_height() + 12
        return y

    def _render_entry(self, surface: pygame.Surface, viewport: pygame.Rect,
                      y: int, entry: JournalEntry, lines: list[str]) -> int:
        pad_x = 10
        inner_x = viewport.x + 8
        inner_w = viewport.width - 16 - 8  # room for scrollbar
        name_h = self._font_name.get_height()
        body_h = self._font_body.get_height()
        small_h = self._font_small.get_height()

        rows_h = name_h + 4 + body_h + 4  # name + hero/reward row
        if entry.section != "chronicle" and entry.objective:
            rows_h += body_h + 4
        if entry.stall_reason:
            rows_h += body_h + 6
        if entry.section == "chronicle":
            rows_h += body_h + 4
        rows_h += len(entry.phases) * (small_h + 3)
        button_row = entry.abandonable or entry.target_position is not None
        if button_row:
            rows_h += 26 + 6
        card_h = rows_h + 14

        card = pygame.Rect(inner_x, y, inner_w, card_h)
        if card.bottom >= viewport.y and card.y <= viewport.bottom:
            pygame.draw.rect(surface, (38, 41, 50), card)
            border_color = _STATUS_COLORS.get(entry.status, (70, 70, 90))
            pygame.draw.rect(surface, (70, 70, 90), card, 1)
            pygame.draw.rect(surface, border_color, pygame.Rect(card.x, card.y, 3, card.height))

            cx = card.x + pad_x
            cy = card.y + 7
            cw = card.width - pad_x * 2

            # Name + status chip.
            status_label = _STATUS_LABELS.get(entry.status, entry.status.title() or "Unknown")
            chip = self._font_small.render(status_label.upper(), True, border_color)
            name_text = self._truncate(entry.name, cw - chip.get_width() - 12, self._font_name)
            name_surf = self._font_name.render(name_text, True, (240, 225, 175))
            surface.blit(name_surf, (cx, cy))
            surface.blit(chip, (card.right - pad_x - chip.get_width(), cy + 3))
            lines.append(f"{entry.name} [{status_label}]")
            cy += name_h + 4

            # Hero (clickable) + reward incl. escrow state.
            hero_label = f"Hero: {entry.hero_name or 'Unassigned'}"
            hero_surf = self._font_body.render(hero_label, True, (150, 200, 240) if entry.hero_id else (170, 175, 190))
            surface.blit(hero_surf, (cx, cy))
            if entry.hero_id and entry.hero_name:
                hero_rect = pygame.Rect(cx, cy, hero_surf.get_width(), hero_surf.get_height())
                pygame.draw.line(surface, (110, 160, 205),
                                 (hero_rect.x, hero_rect.bottom - 1), (hero_rect.right, hero_rect.bottom - 1), 1)
                self._hero_rects.append((hero_rect.inflate(6, 6), entry.hero_id))
            reward_label = f"Reward: ${entry.reward_gold}"
            if entry.escrow_text:
                reward_label += f" ({entry.escrow_text})"
            reward_surf = self._font_body.render(reward_label, True, (225, 200, 120))
            surface.blit(reward_surf, (card.right - pad_x - reward_surf.get_width(), cy))
            lines.append(f"{hero_label} | {reward_label}")
            cy += body_h + 4

            # Live objective text.
            if entry.section != "chronicle" and entry.objective:
                objective = f"Objective: {entry.objective}"
                if entry.target_name and entry.target_name not in entry.objective:
                    objective += f" - {entry.target_name}"
                obj_surf = self._font_body.render(self._truncate(objective, cw, self._font_body),
                                                  True, (225, 228, 235))
                surface.blit(obj_surf, (cx, cy))
                lines.append(objective)
                cy += body_h + 4

            # Stall banner with reason.
            if entry.stall_reason:
                stall_text = f"STALLED - {reason_text(entry.stall_reason)}"
                band = pygame.Rect(cx - 4, cy - 1, cw + 8, body_h + 4)
                pygame.draw.rect(surface, (74, 52, 30), band)
                pygame.draw.rect(surface, (255, 176, 86), band, 1)
                stall_surf = self._font_body.render(self._truncate(stall_text, cw, self._font_body),
                                                    True, (255, 196, 120))
                surface.blit(stall_surf, (cx, cy + 1))
                lines.append(stall_text)
                cy += body_h + 6

            # Chronicle outcome line.
            if entry.section == "chronicle":
                outcome_bits = []
                if entry.outcome_reason and entry.status in ("failed", "abandoned"):
                    outcome_bits.append(f"Outcome: {reason_text(entry.outcome_reason)}")
                else:
                    outcome_bits.append(f"Outcome: {status_label}")
                if entry.resolved_ago_text:
                    outcome_bits.append(entry.resolved_ago_text)
                outcome = " - ".join(outcome_bits)
                out_surf = self._font_body.render(self._truncate(outcome, cw, self._font_body),
                                                  True, border_color)
                surface.blit(out_surf, (cx, cy))
                lines.append(outcome)
                cy += body_h + 4

            # Phase timeline with per-phase elapsed sim-time.
            for row in entry.phases:
                label = _PHASE_LABELS.get(row.status, row.status.upper() or "NEXT")
                text = f"{label} {row.title}"
                if row.elapsed_text:
                    text += f" - {row.elapsed_text}"
                row_surf = self._font_small.render(self._truncate(text, cw - 8, self._font_small),
                                                   True, _PHASE_COLORS.get(row.status, (170, 170, 180)))
                surface.blit(row_surf, (cx + 8, cy))
                lines.append(text)
                cy += small_h + 3

            # Buttons: Center target / Abandon (confirm-click).
            if button_row:
                by = card.bottom - 7 - 24
                bx = card.right - pad_x
                if entry.abandonable and entry.abandon_id is not None:
                    pending = self._pending_abandon_key == entry.key
                    label = "Confirm?" if pending else "Abandon"
                    w = max(84, self._font_small.size(label)[0] + 22)
                    rect = pygame.Rect(bx - w, by, w, 24)
                    self._pill(surface, rect, label, danger=True, selected=pending)
                    self._abandon_rects.append((pygame.Rect(rect), entry.key))
                    self._abandon_by_key[entry.key] = entry
                    bx = rect.x - 8
                    lines.append(label)
                if entry.target_position is not None:
                    label = "Center target"
                    w = max(100, self._font_small.size(label)[0] + 22)
                    rect = pygame.Rect(bx - w, by, w, 24)
                    self._pill(surface, rect, label)
                    self._center_rects.append((pygame.Rect(rect), entry.target_position))
                    lines.append(label)
        return y + card_h + 8

    @staticmethod
    def _truncate(text: str, max_px: int, font: pygame.font.Font) -> str:
        s = str(text or "")
        if max_px <= 0 or font.size(s)[0] <= max_px:
            return s
        while s and font.size(s + "...")[0] > max_px:
            s = s[:-1]
        return s + "..."
