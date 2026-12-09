"""WK156 / W4: edge scrolling — vector geometry + the suppression policy matrix."""
from __future__ import annotations

import pytest

from game.graphics import ursina_app_camera_math as m


# ---------------------------------------------------------------------------
# geometry
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "px,py,expected",
    [
        (0, 540, (-1.0, 0.0)),        # left edge
        (24, 540, (-1.0, 0.0)),       # on the margin line
        (25, 540, (0.0, 0.0)),        # just inside
        (1919, 540, (1.0, 0.0)),      # right edge
        (960, 0, (0.0, 1.0)),         # top edge pans forward/north (like W)
        (960, 1079, (0.0, -1.0)),     # bottom edge pans south
        (0, 0, (-1.0, 1.0)),          # corner combines (normalized later)
        (960, 540, (0.0, 0.0)),       # center
    ],
)
def test_edge_vector(px, py, expected):
    assert m.edge_scroll_vector(px, py, 1920, 1080) == expected


def test_corner_edge_input_does_not_accelerate_diagonally():
    ex, ez = m.edge_scroll_vector(0, 0, 1920, 1080)
    ix, iz = m.combine_pan_input(0.0, 0.0, ex, ez)
    assert (ix * ix + iz * iz) == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# suppression matrix
# ---------------------------------------------------------------------------
_BASE = dict(
    window_focused=True,
    pointer_inside_window=True,
    pointer_kind="world",
    pause_menu_visible=False,
    modal_overlay_visible=False,
    chat_active=False,
    sidebar_drag_active=False,
)


def test_edge_scroll_allowed_in_the_plain_case():
    assert m.edge_scroll_allowed(**_BASE) is True


@pytest.mark.parametrize(
    "override",
    [
        {"window_focused": False},            # alt-tab: no permanent edge pan
        {"pointer_inside_window": False},     # pointer left the window
        {"pointer_kind": "ui"},               # pointer over opaque HUD chrome
        {"pause_menu_visible": True},         # ESC menu open
        {"modal_overlay_visible": True},      # memorial / building interior
        {"chat_active": True},                # typing
        {"sidebar_drag_active": True},        # dragging the sidebar split
    ],
)
def test_edge_scroll_suppressed(override):
    kwargs = dict(_BASE)
    kwargs.update(override)
    assert m.edge_scroll_allowed(**kwargs) is False


def test_sky_pointer_still_scrolls():
    """'ui_fallback' = floor ray missed (horizon/sky) — pushing the pointer to
    the top edge over the skyline is intended panning, not a HUD hover."""
    kwargs = dict(_BASE)
    kwargs["pointer_kind"] = "ui_fallback"
    assert m.edge_scroll_allowed(**kwargs) is True


# ---------------------------------------------------------------------------
# the live focus gate is real now
# ---------------------------------------------------------------------------
def test_ursina_input_manager_focus_is_not_a_constant_true():
    """The pre-W4 ``is_mouse_focused`` returned a literal True, which made
    edge scrolling impossible to suppress after alt-tab. The implementation
    must now consult the native window (headless fallback stays True)."""
    import inspect

    from game.ursina_input_manager import UrsinaInputManager

    src = inspect.getsource(UrsinaInputManager.is_mouse_focused)
    assert "get_foreground" in src
    src_ptr = inspect.getsource(UrsinaInputManager.pointer_in_window)
    assert "hasMouse" in src_ptr
