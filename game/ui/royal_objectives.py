"""WK162 / W10 — Royal Objectives: a read-only 5-step starter checklist (Agent 08).

Guidance only — NOT a reward system. The five steps track ACTUAL completion
facts derived from existing sim state (defensive reads; no event
subscriptions, no sim writes, no RNG):

    1. Hire 12 heroes           — HIRE_TARGET distinct hero ids ever observed
       in state (the row shows "n/12" progress until done).
    2. Survive the Goblin Warband — the WK137 scripted opener has spawned and
       none of its enemies remain (``WaveEventSystem.initial_wave_cleared()``,
       which also covers a warband retired to the WK160 straggler list) AND
       the castle still stands.
    3. Post a bounty on a lair  — any PLAYER bounty whose ``bounty_type`` is
       ``attack_lair`` (or whose target is a lair), claimed or not. The sim's
       early-pacing starter bounty (``auto_placed``) never counts.
    4. Build an Inn or Temple   — a CONSTRUCTED inn/temple exists.
    5. Herald's Post + first quest — a constructed herald_post exists AND at
       least one quest or story chain has ever been created.

WK173 (pilot findings, owner ruling 2026-12-15): step 1 asks for 12, not 3 —
the 0:30 warband kills a 3-hero kingdom every time. Building types are read
through ``_building_type_key`` because ``BuildingType`` is a ``(str, Enum)``
whose ``str()`` is ``"BuildingType.CASTLE"`` (never ``"castle"``), which is
why "Survive the Goblin Warband" (and "Build an Inn or Temple") never ticked
against real buildings.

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

# WK173 U1a (owner ruling: "tutorial should say 12"): the 0:30 Goblin Warband
# beats a 3-hero kingdom every time, so the opening objective asks for a dozen
# hires. Shared with the welcome card copy (game/ui/welcome_card.py).
HIRE_TARGET = 12

# (step_id, checklist label, quiet-toast label)
OBJECTIVE_STEPS: tuple[tuple[str, str, str], ...] = (
    ("hire_heroes", f"Hire {HIRE_TARGET} heroes (H)", f"Hire {HIRE_TARGET} heroes"),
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


def _building_type_key(building) -> str:
    """Lower-case type id for enum OR plain-string ``building_type`` values.

    ``BuildingType`` is a ``(str, Enum)``: ``BuildingType.CASTLE == "castle"``
    holds, but ``str(BuildingType.CASTLE)`` is ``"BuildingType.CASTLE"`` on
    Python 3.11+, so string-compare the ``.value`` instead.
    """
    bt = getattr(building, "building_type", "")
    return str(getattr(bt, "value", bt) or "").lower()


class RoyalObjectivesPanel:
    """Compact, read-only starter checklist with latched completion facts."""

    def __init__(self) -> None:
        self.theme = UITheme()
        self.visible = True
        self.done: dict[str, bool] = {key: False for key, _l, _t in OBJECTIVE_STEPS}
        self._announced: set[str] = set()
        self._seen_hero_ids: set[str] = set()
        self._all_complete_ms: int | None = None
        self._panel_key = self._panel_image = None

    # ------------------------------------------------------------------
    # Fact derivation (read-only, defensive)
    # ------------------------------------------------------------------

    @property
    def heroes_hired(self) -> int:
        """Distinct hero ids observed so far (the hire step's progress)."""
        return len(self._seen_hero_ids)

    def _fact_hire_heroes(self, game_state: dict) -> bool:
        for hero in list(game_state.get("heroes") or []):
            hid = str(getattr(hero, "hero_id", "") or "")
            if hid:
                self._seen_hero_ids.add(hid)
        return len(self._seen_hero_ids) >= HIRE_TARGET

    def _fact_warband(self, game_state: dict) -> bool:
        ws = getattr(_sim_of(game_state), "wave_event_system", None)
        cleared = getattr(ws, "initial_wave_cleared", None)
        if not callable(cleared) or not cleared():
            return False
        # Survived means the castle still stands once the warband is gone.
        castle = next(
            (b for b in _buildings_of(game_state) if _building_type_key(b) == "castle"), None)
        return castle is not None and int(getattr(castle, "hp", 0) or 0) > 0

    def _fact_bounty_lair(self, game_state: dict) -> bool:
        system = getattr(_sim_of(game_state), "bounty_system", None)
        for bounty in list(getattr(system, "bounties", []) or []):
            # The early-pacing starter bounty (game/sim/early_pacing.py) is the
            # GAME posting on a lair after the player's own bounties were all
            # claimed — never credit the player for it (WK173 U1c).
            if bool(getattr(bounty, "auto_placed", False)):
                continue
            btype = getattr(bounty, "bounty_type", "")
            if str(getattr(btype, "value", btype)) == "attack_lair":
                return True
            target = getattr(bounty, "target", None)
            if target is not None and bool(getattr(target, "is_lair", False)):
                return True
        return False

    def _fact_inn_temple(self, game_state: dict) -> bool:
        for b in _buildings_of(game_state):
            key = _building_type_key(b)
            if key == "inn" or key == "temple" or key.startswith("temple_"):
                if bool(getattr(b, "is_constructed", True)) and int(getattr(b, "hp", 1)) > 0:
                    return True
        return False

    def _fact_herald_quest(self, game_state: dict) -> bool:
        has_post = any(
            _building_type_key(b) == "herald_post"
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
            "hire_heroes": self._fact_hire_heroes,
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

    def row_progress(self, key: str) -> str | None:
        """Right-aligned progress tally for an unfinished counted step."""
        if key == "hire_heroes" and not self.done[key]:
            return f"{min(self.heroes_hired, HIRE_TARGET)}/{HIRE_TARGET}"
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

        key = (tuple(self.done.values()),self.row_progress("hire_heroes"),rect.size)
        if key == self._panel_key:
            surface.blit(self._panel_image, rect.topleft)
            return
        self._panel_key = key
        panel = pygame.Surface(rect.size, pygame.SRCALPHA)
        self._panel_image = panel
        pygame.draw.rect(panel,(16,27,41,237),panel.get_rect(),border_radius=7)
        pygame.draw.rect(panel,(79,100,116),panel.get_rect(),1,border_radius=7)

        title = self.theme.font_small.render("Royal Objectives", True, (230, 210, 145))
        panel.blit(title, (8, 6))
        done_n = sum(1 for v in self.done.values() if v)
        counter = self.theme.font_small.render(
            f"{done_n}/{len(OBJECTIVE_STEPS)}", True, (180, 180, 195))
        panel.blit(counter, (rect.width - counter.get_width() - 8, 6))

        pygame.draw.line(panel,(61,76,95),(9,22),(rect.width-10,22),2)
        if done_n:
            pygame.draw.line(panel,(236,190,98),(9,22),(9+(rect.width-19)*done_n//len(OBJECTIVE_STEPS),22),2)
        y = 28
        next_key = self.next_step_key()
        for key, label, _toast in OBJECTIVE_STEPS:
            is_done = self.done[key]
            is_next = key == next_key
            if is_next:
                pygame.draw.rect(panel,(61,58,52),(5,y-1,rect.width-10,ROW_H-1),border_radius=3)
            if is_done:
                color = (150, 205, 150)
            elif is_next:
                color = (235, 225, 180)
            else:
                color = (150, 150, 165)
            if is_done:
                pygame.draw.lines(panel,(118,225,179),False,[(10,y+6),(13,y+9),(19,y+2)],2)
            elif is_next:
                pygame.draw.polygon(panel,(246,195,98),[(11,y+2),(19,y+6),(11,y+10)])
            else:
                pygame.draw.circle(panel,(113,132,151),(14,y+6),3,1)
            row = self.theme.font_small.render(label, True, color)
            panel.blit(row, (25, y))
            progress = self.row_progress(key)
            if progress:
                tally = self.theme.font_small.render(progress, True, (200, 190, 140))
                panel.blit(tally, (rect.width - tally.get_width() - 8, y))
            y += ROW_H

        surface.blit(panel, rect.topleft)
