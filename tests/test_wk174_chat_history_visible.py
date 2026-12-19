"""WK174: a visible hero chat box always shows THAT hero's real history.

Owner bug (live play, 2026-12-16): "you can get a chat box to show when clicking the
hero menu but it has no chat history, until you press the chat button in the menu -
then the real chat shows up."

Root cause: ``ChatPanel.render_watch_band`` (the pinned-hero watch-card chat strip)
only drew history when a conversation with the pinned hero was ACTIVE; otherwise it
drew the "No messages yet" placeholder without ever reading the pinned hero's
``conversation_history``. The band becomes visible without a conversation via the
watch-card Chat button (``chat_band_open``), Esc / End while the band is open, closing
the hero menu, or chatting with a different hero.

Fix contract pinned here:
* not-active band = read-only view of the pinned hero's own history, scrolled to the
  latest message, with the existing "> Type to chat…" affordance (no conversation is
  started, so the keyboard is NOT captured);
* "No messages yet" only when that hero's history is genuinely empty;
* never another hero's history in the band;
* the active conversation renders exactly as before;
* history trimming (CONVERSATION_HISTORY_LIMIT) happens IN PLACE so the panel list
  stays ``hero.conversation_history`` (the old slice-rebind detached it and froze the
  hero's list, so the read-only view / a restarted conversation went stale).
"""

from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from config import CONVERSATION_HISTORY_LIMIT
from game.entities.hero import Hero
from game.ui.chat_panel import ChatPanel
from game.ui.theme import UITheme

BAND = pygame.Rect(10, 50, 240, 208)

HISTORY = [
    {"role": "player", "text": "Scout the eastern woods."},
    {"role": "hero", "text": "Aye, I saw smoke past the old mill."},
    {"role": "player", "text": "Report anything you find."},
    {"role": "hero", "text": "Six goblins by the mill. Heading home.", "direct_hint": "Order applied"},
]


class _RecordingFont:
    """Wraps a pygame font and records every string rendered through it."""

    def __init__(self, font: pygame.font.Font) -> None:
        self._font = font
        self.rendered: list[str] = []

    def render(self, text, antialias, color, *args):  # noqa: ANN001 - pygame signature
        self.rendered.append(str(text))
        return self._font.render(text, antialias, color, *args)

    def __getattr__(self, name: str):
        return getattr(self._font, name)


@pytest.fixture(autouse=True)
def _pygame_ready() -> None:
    if not pygame.get_init():
        pygame.init()
    if not pygame.font.get_init():
        pygame.font.init()


def _panel() -> tuple[ChatPanel, _RecordingFont]:
    theme = UITheme()
    rec = _RecordingFont(theme.font_small)
    panel = ChatPanel(theme)
    theme.font_small = rec  # ChatPanel reads theme.font_small at render time
    return panel, rec


def _hero(hid: str, name: str, history: list[dict] | None) -> Hero:
    h = Hero(100.0, 100.0, hero_class="warrior", hero_id=hid, name=name)
    if history is not None:
        h.conversation_history = [dict(e) for e in history]
    return h


def _render_band(panel: ChatPanel, heroes: list, pinned_id: str) -> pygame.Surface:
    surf = pygame.Surface((BAND.right + 10, BAND.bottom + 10))
    surf.fill((255, 0, 255))
    panel.render_watch_band(surf, BAND, {"heroes": heroes, "llm_available": True}, pinned_id)
    return surf


def _msg_area_bytes(panel: ChatPanel, surf: pygame.Surface) -> bytes:
    mr = panel._message_area_rect
    assert mr is not None
    return pygame.image.tobytes(surf.subsurface(mr).copy(), "RGB")


# --------------------------------------------------------------------------------------
# Read-only view (the bug): band visible, no conversation started.
# --------------------------------------------------------------------------------------


def test_band_shows_pinned_hero_history_without_starting_conversation() -> None:
    panel, rec = _panel()
    hero = _hero("h_a", "Gareth", HISTORY)
    _render_band(panel, [hero], "h_a")

    assert "No messages yet" not in rec.rendered
    joined = " ".join(rec.rendered)
    for word in ("Scout", "smoke", "Report", "goblins", "Order applied"):
        assert word in joined, f"history text {word!r} missing from the read-only band"
    # The not-active affordance stays: click to start, keyboard NOT captured.
    assert "> Type to chat…" in rec.rendered
    assert panel.is_active() is False
    assert panel.hero_target is None


def test_read_only_band_matches_active_conversation_render() -> None:
    """The message area is pixel-identical to the live conversation view."""
    hero = _hero("h_a", "Gareth", HISTORY)

    ro_panel, _ = _panel()
    ro = _render_band(ro_panel, [hero], "h_a")
    ro_bytes = _msg_area_bytes(ro_panel, ro)

    live_panel, _ = _panel()
    live_panel.start_conversation(hero)
    live = _render_band(live_panel, [hero], "h_a")
    assert _msg_area_bytes(live_panel, live) == ro_bytes


def test_no_messages_yet_only_for_genuinely_empty_history() -> None:
    legacy_panel, _ = _panel()
    legacy = _render_band(legacy_panel, [], "missing")  # no pinned hero resolvable
    legacy_bytes = _msg_area_bytes(legacy_panel, legacy)

    for history in (None, []):  # never talked (no attribute) / talked-to but empty
        panel, rec = _panel()
        hero = _hero("h_e", "Nova", history)
        surf = _render_band(panel, [hero], "h_e")
        assert "No messages yet" in rec.rendered
        assert _msg_area_bytes(panel, surf) == legacy_bytes  # stripes + hint unchanged
    # Rendering is read-only: it must not create the attribute on the entity.
    fresh = _hero("h_f", "Fresh", None)
    _render_band(_panel()[0], [fresh], "h_f")
    assert not hasattr(fresh, "conversation_history")


def test_band_never_shows_another_heros_history() -> None:
    """Conversation active with B (hero-menu chat) while A is pinned with the band open."""
    a = _hero("h_a", "Gareth", HISTORY)
    b = _hero("h_b", "Cedric", [{"role": "player", "text": "How fares the north road?"},
                                {"role": "hero", "text": "Quiet, sire. Only wolves."}])
    panel, rec = _panel()
    panel.start_conversation(b)
    scroll_before = (panel._scroll_offset, panel._auto_scroll)
    _render_band(panel, [a, b], "h_a")

    joined = " ".join(rec.rendered)
    assert "Scout" in joined and "goblins" in joined
    assert "north road" not in joined and "wolves" not in joined
    assert "No messages yet" not in rec.rendered
    # The live conversation (with B) is untouched by drawing A's read-only band.
    assert panel.hero_target is b and panel.conversation_history is b.conversation_history
    assert (panel._scroll_offset, panel._auto_scroll) == scroll_before


def test_read_only_band_is_scrolled_to_latest_message() -> None:
    long_history = []
    for i in range(CONVERSATION_HISTORY_LIMIT // 2):
        long_history.append({"role": "player", "text": f"Order {i + 1}: hold position."})
        long_history.append({"role": "hero", "text": f"Reply {i + 1}: holding, sire."})
    hero = _hero("h_a", "Gareth", long_history)

    panel, rec = _panel()
    ro = _render_band(panel, [hero], "h_a")
    last = long_history[-1]["text"]
    assert last in rec.rendered, "latest message must be visible in the read-only band"
    assert long_history[0]["text"] not in rec.rendered, "oldest message should be scrolled off"

    live_panel, _ = _panel()
    live_panel.start_conversation(hero)  # auto-scrolls to the bottom
    live = _render_band(live_panel, [hero], "h_a")
    assert _msg_area_bytes(live_panel, live) == _msg_area_bytes(panel, ro)


# --------------------------------------------------------------------------------------
# Real HUD click path: pin -> watch-card Chat button (chat_band_open).
# --------------------------------------------------------------------------------------


def test_hud_watch_card_chat_button_shows_history_without_capturing_keyboard() -> None:
    from game.ui.hud import HUD

    hud = HUD(1920, 1080)
    hero = _hero("wk174_pin", "Gareth", HISTORY)
    theme = UITheme()
    rec = _RecordingFont(theme.font_small)
    theme.font_small = rec
    hud._chat_panel.theme = theme

    hud._pin_slot.pin(hero.hero_id, 0)
    hud._pin_slot.pinned_name = hero.name
    gs = {
        "selected_hero": hero,
        "hero_profiles_by_id": {hero.hero_id: object()},
        "selected_hero_profile": None,
        "heroes": [hero],
        "world": None,
        "debug_ui": False,
        "bounties": [],
        "llm_available": True,
    }
    surf = pygame.Surface((1920, 1080))
    hud.render(surf, gs)  # first pin frame: card expanded, chat band collapsed
    assert hud._chat_visible is False and hud._chat_open_rect is not None

    op = hud._chat_open_rect
    assert hud.handle_click((op.centerx, op.centery), gs) == "chat_band_open"
    rec.rendered.clear()
    hud.render(surf, gs)

    assert hud._watch_card_chat_rect is not None
    assert hud._chat_panel.is_active() is False  # hotkeys keep working
    assert "No messages yet" not in rec.rendered
    joined = " ".join(rec.rendered)
    assert "Scout" in joined and "goblins" in joined

    # Clicking the read-only band still routes to start_conversation for THIS hero.
    band = hud._watch_card_chat_rect
    act = hud.handle_click((band.centerx, band.centery), gs)
    assert isinstance(act, dict) and act.get("type") == "start_conversation"
    assert act.get("hero") is hero


# --------------------------------------------------------------------------------------
# History trimming stays bound to the hero's own list.
# --------------------------------------------------------------------------------------


def test_trimming_keeps_panel_bound_to_hero_history() -> None:
    panel, _ = _panel()
    hero = _hero("h_a", "Gareth", None)
    panel.start_conversation(hero)
    for i in range(CONVERSATION_HISTORY_LIMIT):
        panel.send_message(f"Order {i + 1}")
        panel.get_pending_message()
        panel.receive_response(f"Reply {i + 1}")

    assert panel.conversation_history is hero.conversation_history
    assert len(hero.conversation_history) == CONVERSATION_HISTORY_LIMIT
    assert hero.conversation_history[-1]["text"] == f"Reply {CONVERSATION_HISTORY_LIMIT}"
    assert hero.conversation_history[0]["text"] == f"Order {CONVERSATION_HISTORY_LIMIT // 2 + 1}"

    # Ending keeps the hero's transcript; the read-only band and a restarted
    # conversation both show the newest messages (not a frozen stale copy).
    panel.end_conversation()
    assert hero.conversation_history[-1]["text"] == f"Reply {CONVERSATION_HISTORY_LIMIT}"
    ro_panel, rec = _panel()
    _render_band(ro_panel, [hero], "h_a")
    assert f"Reply {CONVERSATION_HISTORY_LIMIT}" in rec.rendered
    panel.start_conversation(hero)
    assert panel.conversation_history[-1]["text"] == f"Reply {CONVERSATION_HISTORY_LIMIT}"
