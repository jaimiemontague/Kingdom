"""WK162 / W10 — Royal Objectives: a read-only 5-step starter checklist (Agent 08).

Guidance only — NOT a reward system. The five steps track ACTUAL completion
facts derived from existing sim state (defensive reads; no event
subscriptions, no sim writes, no RNG):

    1. Hire 3 heroes            — 3 distinct hero ids ever observed in state.
    2. Survive the Goblin Warband — the WK137 scripted initial wave has fired
       (``wave_event_system._initial_wave_done``) AND is no longer the active
       wave (cleared) AND the castle still stands.
    3. Post a bounty on a lair  — any bounty whose ``bounty_type`` is
       ``attack_lair`` (or whose target is a lair), claimed or not.
    4. Build an Inn or Temple   — a CONSTRUCTED inn/temple exists.
    5. Herald's Post + first quest — a constructed herald_post exists AND at
       least one quest or story chain has ever been created.

Every step LATCHES: once observed complete it stays ticked even if the
underlying list is pruned (dead heroes, claimed bounties, destroyed
buildings). Completion pings go through the QUIET lifecycle banner lane
(``hud_notifications.queue_banner`` at priority 0) — never duplicate wave /
quest toasts, no gold, no XP.

Rendering is compact (right-aligned under the top bar, ~250 px wide) so it
never covers the combat center. It yields to the F3 help overlay (same
corner) and hides itself ~10 s after all five steps are done.

Wiring (hud.py is W7-owned; exact request in the wk162 report):
    * per-frame in HUD.render tail:
        ``royal_objectives.update(game_state, hud=self)``
        ``royal_objectives.render(surface, top_bar_height=self.top_bar_height,
                                  help_visible=self.show_help)``
"""

from __future__ import annotations

import pygame

from game.sim.timebase import now_ms as sim_now_ms
from game.ui.theme import UITheme

# (step_id, checklist label, quiet-toast label)
OBJECTIVE_STEPS: tuple[tuple[str, str, str], ...] = (
    ("hire3", "Hire 3 heroes (H)", "Hire 3 heroes"),
    ("warband", "Survive the Goblin Warband", "Survive the Goblin Warband"),
    ("bounty_lair", "Post a bounty on a lair (B)", "Bounty a lair"),
    ("inn_temple", "Build an Inn or Temple", "Build an Inn or Temple"),
    ("herald_quest", "Herald's Post + first quest", "Post your first quest"),
)

PANEL_W = 252
ROW_H = 17
HIDE_AFTER_COMPLETE_MS = 10_000


def _buildings_of(game_state: dict) -> list:
    return list(game_state.get("buildings") or [])


def _sim_of(game_state: dict):
    sim = game_state.get("sim")
    if sim is None:
        engine = game_state.get("engine")
        sim = getattr(engine, "sim", None)
    return sim


class RoyalObjectivesPanel:
    """Compact, read-only starter checklist with latched completion facts."""

    def __init__(self) -> None:
        self.theme = UITheme()
        self.visible = True
        self.done: dict[str, bool] = {key: False for key, _l, _t in OBJECTIVE_STEPS}
        self._announced: set[str] = set()
        self._seen_hero_ids: set[str] = set()
        self._all_complete_ms: int | None = None
        self._initial_wave_name: str = self._read_initial_wave_name()

    # ------------------------------------------------------------------
    # Fact derivation (read-only, defensive)
    # ------------------------------------------------------------------

    @staticmethod
    def _read_initial_wave_name() -> str:
        try:
            from config import INITIAL_WAVE

            return str(getattr(INITIAL_WAVE, "name", "Goblin Warband"))
        except Exception:
            return "Goblin Warband"

    def _fact_hire3(self, game_state: dict) -> bool:
        for hero in list(game_state.get("heroes") or []):
            hid = str(getattr(hero, "hero_id", "") or "")
            if hid:
                self._seen_hero_ids.add(hid)
        return len(self._seen_hero_ids) >= 3

    def _fact_warband(self, game_state: dict) -> bool:
        sim = _sim_of(game_state)
        ws = getattr(sim, "wave_event_system", None)
        if ws is None:
            return False
        if not bool(getattr(ws, "_initial_wave_done", False)):
            return False
        active = getattr(ws, "_active_wave_def", None)
        if active is not None and str(getattr(active, "name", "")) == self._initial_wave_name:
            return False  # the warband is still on the field
        # Survived means the castle still stands when the warband is gone.
        for b in _buildings_of(game_state):
            if str(getattr(b, "building_type", "")) == "castle":
                return int(getattr(b, "hp", 0)) > 0
        return False

    def _fact_bounty_lair(self, game_state: dict) -> bool:
        sim = _sim_of(game_state)
        system = getattr(sim, "bounty_system", None)
        for bounty in list(getattr(system, "bounties", []) or []):
            if str(getattr(bounty, "bounty_type", "")) == "attack_lair":
                return True
            target = getattr(bounty, "target", None)
            if target is not None and bool(getattr(target, "is_lair", False)):
                return True
        return False

    def _fact_inn_temple(self, game_state: dict) -> bool:
        for b in _buildings_of(game_state):
            if str(getattr(b, "building_type", "")) in ("inn", "temple"):
                if bool(getattr(b, "is_constructed", True)) and int(getattr(b, "hp", 1)) > 0:
                    return True
        return False

    def _fact_herald_quest(self, game_state: dict) -> bool:
        has_post = any(
            str(getattr(b, "building_type", "")) == "herald_post"
            and bool(getattr(b, "is_constructed", True))
            for b in _buildings_of(game_state)
        )
        if not has_post:
            return False
        sim = _sim_of(game_state)
        qs = getattr(sim, "quest_system", None)
        if len(list(getattr(qs, "quests", []) or [])) > 0:
            return True
        qcs = getattr(sim, "quest_chain_system", None)
        if qcs is not None:
            for attr in ("chains", "completed_chains", "failed_chains"):
                if len(list(getattr(qcs, attr, []) or [])) > 0:
                    return True
        return False

    # ------------------------------------------------------------------
    # Update (latch + quiet toast on completion)
    # ------------------------------------------------------------------

    def update(self, game_state: dict, hud=None) -> None:
        facts = {
            "hire3": self._fact_hire3,
            "warband": self._fact_warband,
            "bounty_lair": self._fact_bounty_lair,
            "inn_temple": self._fact_inn_temple,
            "herald_quest": self._fact_herald_quest,
        }
        for key, _label, toast in OBJECTIVE_STEPS:
            if self.done[key]:
                continue  # latched
            try:
                complete = bool(facts[key](game_state))
            except Exception:
                complete = False  # defensive: a mid-refactor seam never crashes the HUD
            if complete:
                self.done[key] = True
                self._announce(key, toast, hud)
        if all(self.done.values()) and self._all_complete_ms is None:
            self._all_complete_ms = int(sim_now_ms())

    def _announce(self, key: str, toast_label: str, hud) -> None:
        if key in self._announced:
            return  # never duplicate the completion ping
        self._announced.add(key)
        if hud is None or not hasattr(hud, "_lifecycle_queue"):
            return
        try:
            from game.ui import hud_notifications

            hud_notifications.queue_banner(
                hud, f"Royal objective complete — {toast_label}", (170, 220, 170), 0,
            )
        except Exception:
            pass

    @property
    def all_complete(self) -> bool:
        return all(self.done.values())

    def next_step_key(self) -> str | None:
        for key, _label, _toast in OBJECTIVE_STEPS:
            if not self.done[key]:
                return key
        return None

    # ------------------------------------------------------------------
    # Render (compact; never covers combat center; yields to F3 overlay)
    # ------------------------------------------------------------------

    def panel_rect(self, surface: pygame.Surface, top_bar_height: int) -> pygame.Rect:
        height = 26 + len(OBJECTIVE_STEPS) * ROW_H + 8
        return pygame.Rect(
            surface.get_width() - PANEL_W - 8,
            int(top_bar_height) + 32,  # below the '?' chip / F3 hint line
            PANEL_W,
            height,
        )

    def render(self, surface: pygame.Surface, *, top_bar_height: int = 48,
               help_visible: bool = False, modal_visible: bool = False) -> None:
        if not self.visible or help_visible or modal_visible:
            return
        if self.all_complete and self._all_complete_ms is not None:
            if int(sim_now_ms()) - self._all_complete_ms > HIDE_AFTER_COMPLETE_MS:
                return
        rect = self.panel_rect(surface, top_bar_height)

        panel = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        panel.fill((20, 22, 34, 215))
        pygame.draw.rect(panel, (120, 110, 70), panel.get_rect(), 1)

        title = self.theme.font_small.render("Royal Objectives", True, (230, 210, 145))
        panel.blit(title, (8, 6))
        done_n = sum(1 for v in self.done.values() if v)
        counter = self.theme.font_small.render(
            f"{done_n}/{len(OBJECTIVE_STEPS)}", True, (180, 180, 195))
        panel.blit(counter, (rect.width - counter.get_width() - 8, 6))

        y = 24
        next_key = self.next_step_key()
        for key, label, _toast in OBJECTIVE_STEPS:
            is_done = self.done[key]
            is_next = key == next_key
            mark = "[x]" if is_done else "[ ]"
            if is_done:
                color = (150, 205, 150)
            elif is_next:
                color = (235, 225, 180)
            else:
                color = (150, 150, 165)
            row = self.theme.font_small.render(f"{mark} {label}", True, color)
            panel.blit(row, (10, y))
            if is_next:
                pygame.draw.rect(panel, (90, 82, 50), pygame.Rect(4, y - 1, 3, ROW_H - 3))
            y += ROW_H

        surface.blit(panel, rect.topleft)
