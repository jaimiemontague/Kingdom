"""Building placement selection — mechanical extraction of InputHandler.

WK77 Round B-2e: ``select_building_for_placement`` moved verbatim from
``game/input_handler.py`` (WK69/WK75/WK76 pure-move pattern). Takes the live
``InputHandler`` as ``ih``; the body is the original method body with ``self.``
rewritten to ``ih.``. ``game/input_handler.py`` keeps a 1-line delegating wrapper.
Behavior is byte-identical.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from config import BOUNTY_REWARD_HIGH, BOUNTY_REWARD_LOW, BOUNTY_REWARD_MED

if TYPE_CHECKING:
    from game.input_handler import InputHandler


def select_building_for_placement(ih: "InputHandler", building_type: str) -> bool:
    """
    Unified method for selecting a building for placement.
    Called by both hotkeys and panel clicks.
    Returns True if selection succeeded, False otherwise.
    """
    c = ih.commands

    # Check affordability
    if not c.economy.can_afford_building(building_type):
        c.hud.add_message("Not enough gold!", (255, 100, 100))
        return False

    # Check prerequisites. Empty list = no prerequisite (e.g. temple).
    from config import BUILDING_PREREQUISITES
    if building_type in BUILDING_PREREQUISITES:
        required = BUILDING_PREREQUISITES[building_type]
        if required:
            has_prereq = False
            for building in c.buildings:
                if building.building_type in required and getattr(building, "is_constructed", False):
                    has_prereq = True
                    break
            if not has_prereq:
                req_names = ", ".join(b.replace("_", " ").title() for b in required)
                c.hud.add_message(f"Requires: {req_names}", (255, 200, 100))
                return False

    # Check constraints (mutually exclusive)
    from config import BUILDING_CONSTRAINTS
    if building_type in BUILDING_CONSTRAINTS:
        excluded = BUILDING_CONSTRAINTS[building_type]
        for building in c.buildings:
            if building.building_type in excluded:
                excl_name = building.building_type.replace("_", " ").title()
                c.hud.add_message(f"Cannot build: {excl_name} exists", (255, 200, 100))
                return False

    # All checks passed - select building
    ih.cancel_bounty_placement()
    c.building_menu.select_building(building_type)
    # Close panel if open
    if c.building_list_panel.visible:
        c.building_list_panel.close()
    return True


def report_blocked_placement(ih: "InputHandler") -> str:
    """wk173 U2b: a map click on an invalid spot while a building is armed.

    Same channel + sound as the no-funds failure ("Not enough gold!":
    ``hud.add_message`` in red + the ``ui_error`` sfx). Placement stays armed
    so the player can try another spot. Returns the message shown.
    """
    c = ih.commands
    menu = c.building_menu
    reason = ""
    fn = getattr(menu, "placement_block_reason", None)
    if callable(fn):
        try:
            reason = str(fn(c.world, c.buildings) or "")
        except Exception:
            reason = ""
    text = f"Can't build there: {reason}" if reason else "Can't build there"
    c.hud.add_message(text, (255, 100, 100))
    audio = getattr(c, "audio_system", None)
    if audio is not None:
        audio.play_sfx("ui_error")
    return text


def arm_bounty_placement(ih: "InputHandler", reward: int | None = None) -> None:
    """Choose the reward now; the next world click alone may spend gold."""
    c = ih.commands
    if reward is None:
        manager = getattr(c, "input_manager", None)
        mods = manager.get_key_mods() if manager is not None else {}
        if mods.get("ctrl"):
            reward = BOUNTY_REWARD_HIGH
        elif mods.get("shift"):
            reward = BOUNTY_REWARD_MED
        else:
            reward = BOUNTY_REWARD_LOW
    ih.pending_bounty_reward = int(reward)
    c.building_menu.cancel_selection()
    for panel in (c.building_list_panel, c.build_catalog_panel):
        if panel.visible:
            panel.close()
