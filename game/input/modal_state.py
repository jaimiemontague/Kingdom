"""wk173 U2c/U2d: shared "which modal owns the input right now" predicates.

``blocking_modal_open(engine)`` answers the question every hotkey dispatch
site needs: is a modal that owns the keyboard up (pause menu,
session-outcome/defeat modal, welcome card, demolish confirm, memorial card,
building-interior overlay)? While True, gameplay and camera hotkeys must not
fire; only the modal's own keys work.

Read-only and presentation-side: nothing here touches sim state, RNG or time.
Visibility checks use ``is True`` so duck-typed/Mock fixtures (whose
auto-attributes are truthy) never read as an open modal.
"""

from __future__ import annotations

from typing import Any

# Engine-level modals (attributes on GameEngine).
_ENGINE_MODAL_ATTRS = ("pause_menu", "defeat_modal", "welcome_card")
# HUD-owned modal overlays (attributes on engine.hud).
_HUD_MODAL_ATTRS = ("demolish_confirm_overlay", "memorial_card", "building_interior_overlay", "wall_editor")


def _visible(obj: Any) -> bool:
    return obj is not None and getattr(obj, "visible", False) is True


def resolve_engine(obj: Any) -> Any:
    """The live engine behind an EngineCommandHub (``_engine``) or the engine itself."""
    return getattr(obj, "_engine", obj)


def open_blocking_modal(engine: Any) -> str | None:
    """Name of the topmost-checked blocking modal that is open, else None."""
    engine = resolve_engine(engine)
    if engine is None:
        return None
    for attr in _ENGINE_MODAL_ATTRS:
        if _visible(getattr(engine, attr, None)):
            return attr
    hud = getattr(engine, "hud", None)
    if hud is not None:
        for attr in _HUD_MODAL_ATTRS:
            if _visible(getattr(hud, attr, None)):
                return attr
    return None


def blocking_modal_open(engine: Any) -> bool:
    """True while a modal that owns the keyboard is visible."""
    return open_blocking_modal(engine) is not None
