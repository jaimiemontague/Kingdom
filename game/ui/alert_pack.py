"""WK160 W8 alert pack — attention direction for threat moments (Agent 08 lane).

Four presentation-only alerts, all additive and defensive (they read sim truth
by name with graceful absence and share the committed notification lane via
``hud_notifications.queue_banner`` — critical banners never die unseen, and
nothing here preempts a quest-critical banner: equal priority never evicts).

1. Wave direction banner — "<Wave> attacks from the NORTH!" The direction is
   read from the wave payload when the sim provides one (``direction`` /
   ``edge`` / ``origin`` fields, consumed by name), otherwise derived from the
   actual spawn positions of enemies that appear during the warning window.
2. Castle-HP alarm — one-shot critical banners at <50% and <25% plus a pulsing
   click-to-center chip under the top bar while the castle is below half.
3. Under-attack radar pings — pulsing rings on the radar for buildings whose
   ``is_under_attack`` window is live; clicking a ping centers the camera.
4. Boss HP bar — top-center bar with phase pips and a telegraph ("tell") flash,
   reading the committed boss snapshot read-model (same defensive getters the
   top bar uses). Click centers on the boss. WK173 U1e: a second line says
   WHERE the boss is — distance + compass bearing from the castle ("14 tiles
   NORTH-EAST of the castle - click to look").

Owned by the engine (``engine.alert_pack``); rendered from the render
coordinator right after ``hud.render``; radar overlays are composed through the
``compose_radar_alerts`` hook in game/ui/hud_radar.py.
"""

from __future__ import annotations

import math
from typing import Any

import pygame

from game.sim.timebase import now_ms as sim_now_ms
from game.ui import hud_notifications

_PING_CAP = 12
_WAVE_WATCH_GRACE_MS = 20000   # keep watching for spawns this long past the warning deadline
_WAVE_ARROW_LIFETIME_MS = 90000
_DIR_BANNER_COLOR = (255, 170, 90)
_ALARM_50_COLOR = (255, 120, 60)
_ALARM_25_COLOR = (255, 60, 60)
_CHIP_BG = (60, 18, 18)
_BOSS_BAR_BG = (26, 22, 32)
_BOSS_HP_FILL = (200, 50, 50)
_BOSS_HP_BACK = (60, 30, 34)
_TELL_FLASH = (255, 230, 120)
_LOCATOR_COLOR = (240, 205, 140)
_BOSS_BAR_H = 40
_BOSS_BAR_H_WITH_LOCATOR = 56
# Castle footprint is 3x3 tiles: within this many tiles of its center the
# boss is fighting at the walls, and a bearing would be noise.
_AT_CASTLE_TILES = 3


def compass_name(dx: float, dy: float) -> str:
    """8-way compass word for a world-space vector (screen-space: -y is north)."""
    if dx == 0 and dy == 0:
        return ""
    angle = math.degrees(math.atan2(-dy, dx)) % 360.0  # 0=E, 90=N
    names = ("EAST", "NORTH-EAST", "NORTH", "NORTH-WEST",
             "WEST", "SOUTH-WEST", "SOUTH", "SOUTH-EAST")
    return names[int(((angle + 22.5) % 360.0) // 45.0)]


def boss_locator_text(boss_pos: tuple[float, float],
                      castle_center: tuple[float, float]) -> str:
    """WK173 U1e: where the boss is, relative to the castle, in tiles."""
    from config import TILE_SIZE

    dx = float(boss_pos[0]) - float(castle_center[0])
    dy = float(boss_pos[1]) - float(castle_center[1])
    tiles = int(round(math.hypot(dx, dy) / float(TILE_SIZE)))
    if tiles <= _AT_CASTLE_TILES:
        return "At the castle walls"
    return f"{tiles} tiles {compass_name(dx, dy)} of the castle"


def _payload_direction(event: dict) -> str:
    """Direction from a wave payload, consumed by name with graceful absence."""
    raw = str(event.get("direction", "") or event.get("edge", "") or "").strip().lower()
    mapped = {
        "top": "NORTH", "north": "NORTH", "bottom": "SOUTH", "south": "SOUTH",
        "left": "WEST", "west": "WEST", "right": "EAST", "east": "EAST",
        "north-east": "NORTH-EAST", "north-west": "NORTH-WEST",
        "south-east": "SOUTH-EAST", "south-west": "SOUTH-WEST",
    }.get(raw, "")
    if mapped:
        return mapped
    # Spawn-position style payloads (origin / spawn_positions) resolve later
    # against the castle once update() sees the castle position.
    return ""


def _entity_key(entity: Any) -> str:
    return str(getattr(entity, "entity_id", "") or id(entity))


def _queue_lane_banner(hud: Any, text: str, color: tuple, priority: int, *,
                       duration_ms: int = 5500) -> bool:
    """Queue through the committed notification lane; no-op when the HUD has
    no lane yet (``bind_event_bus`` not called — e.g. bare test fixtures)."""
    if hud is None or not hasattr(hud, "_lifecycle_queue"):
        return False
    hud_notifications.queue_banner(hud, text, color, priority, duration_ms=duration_ms)
    return True


class AlertPack:
    """Presentation-only threat alerts (see module docstring)."""

    def __init__(self) -> None:
        self._bus: Any | None = None
        # Wave direction state
        self._wave_name: str = ""
        self._wave_watch_until_ms: int = 0
        self._wave_known_ids: set[str] | None = None
        self._wave_new_positions: list[tuple[float, float]] = []
        self._wave_first_new_ms: int = 0
        self._wave_direction: str = ""
        self._wave_anchor: tuple[float, float] | None = None
        self._wave_arrow_until_ms: int = 0
        self._wave_payload_origin: tuple[float, float] | None = None
        self._wave_banner_queued: bool = False
        # Castle alarm state
        self._alarm_50_fired = False
        self._alarm_25_fired = False
        self._castle_chip_rect: pygame.Rect | None = None
        self._castle_center: tuple[float, float] | None = None
        # Boss bar state
        self.boss_bar_rect: pygame.Rect | None = None
        self._boss_position: tuple[float, float] | None = None
        # Radar click state (screen-space, rebuilt each render)
        self._radar_inner_rect: pygame.Rect | None = None
        self._ping_screen: list[tuple[int, int, float, float]] = []
        self._arrow_screen: tuple[int, int] | None = None

    # ------------------------------------------------------------------
    # Event wiring (additive subscriptions; stale-bus handlers go inert,
    # mirroring the committed hud_notifications re-bind pattern)
    # ------------------------------------------------------------------

    def bind(self, bus: Any) -> None:
        if bus is None or self._bus is bus:
            return
        self._bus = bus
        for event_type in ("wave_incoming", "wave_cleared", "wave_spawned"):
            bus.subscribe(event_type, lambda event, bound=bus, kind=event_type: (
                self._on_wave_event(kind, event) if self._bus is bound else None
            ))

    def _on_wave_event(self, kind: str, event: dict) -> None:
        now = int(sim_now_ms())
        if kind in ("wave_incoming", "wave_spawned"):
            self._wave_name = str(event.get("name", "") or "Enemy wave")
            deadline = int(event.get("deadline_ms", now) or now)
            self._wave_watch_until_ms = max(now, deadline) + _WAVE_WATCH_GRACE_MS
            self._wave_known_ids = None  # snapshot on next update
            self._wave_new_positions = []
            self._wave_first_new_ms = 0
            self._wave_direction = _payload_direction(event)
            self._wave_banner_queued = False
            self._wave_anchor = None
            self._wave_payload_origin = None
            origin = event.get("origin") or event.get("anchor")
            positions = event.get("spawn_positions") or ()
            try:
                if origin is not None and len(origin) >= 2:
                    self._wave_payload_origin = (float(origin[0]), float(origin[1]))
                elif positions:
                    xs = [float(p[0]) for p in positions]
                    ys = [float(p[1]) for p in positions]
                    self._wave_payload_origin = (sum(xs) / len(xs), sum(ys) / len(ys))
            except Exception:
                self._wave_payload_origin = None
            if self._wave_direction:
                self._wave_arrow_until_ms = now + _WAVE_ARROW_LIFETIME_MS
        elif kind == "wave_cleared":
            self._wave_watch_until_ms = 0
            self._wave_arrow_until_ms = 0
            self._wave_direction = ""
            self._wave_anchor = None
            self._wave_known_ids = None

    # ------------------------------------------------------------------
    # Per-frame update + render (called right after hud.render)
    # ------------------------------------------------------------------

    def render(self, surface: pygame.Surface, game_state: dict, hud: Any) -> None:
        now = int(game_state.get("sim_now_ms", sim_now_ms()))
        self._update_castle_alarm(game_state, hud, now)
        self._update_wave_direction(game_state, hud, now)
        self._render_castle_chip(surface, hud)
        self._render_boss_bar(surface, game_state, hud)
        self._rebuild_radar_click_targets(game_state, hud)

    # ---------------- castle alarm ----------------

    @staticmethod
    def _find_castle(game_state: dict) -> Any | None:
        for b in game_state.get("buildings") or ():
            if str(getattr(b, "building_type", "") or "") == "castle":
                return b
        return None

    @staticmethod
    def _building_center(b: Any) -> tuple[float, float]:
        cx = getattr(b, "center_x", None)
        cy = getattr(b, "center_y", None)
        if cx is not None and cy is not None:
            return float(cx), float(cy)
        from config import TILE_SIZE
        size = getattr(b, "size", (1, 1))
        return (
            (float(getattr(b, "grid_x", 0)) + size[0] / 2.0) * TILE_SIZE,
            (float(getattr(b, "grid_y", 0)) + size[1] / 2.0) * TILE_SIZE,
        )

    def _castle_hp_frac(self, game_state: dict) -> float | None:
        castle = self._find_castle(game_state)
        if castle is None:
            return None
        self._castle_center = self._building_center(castle)
        try:
            max_hp = float(getattr(castle, "max_hp", 0) or 0)
            if max_hp <= 0:
                return None
            return max(0.0, float(getattr(castle, "hp", 0) or 0)) / max_hp
        except Exception:
            return None

    def _update_castle_alarm(self, game_state: dict, hud: Any, now: int) -> None:
        frac = self._castle_hp_frac(game_state)
        if frac is None:
            return
        # Hysteresis re-arm: repairs above threshold+10% allow a later re-alarm.
        if frac >= 0.60:
            self._alarm_50_fired = False
        if frac >= 0.35:
            self._alarm_25_fired = False
        pct = int(round(frac * 100))
        if frac < 0.25 and not self._alarm_25_fired and frac > 0.0:
            self._alarm_25_fired = True
            self._alarm_50_fired = True
            _queue_lane_banner(
                hud, f"THE CASTLE IS FALLING - {pct}% remains!", _ALARM_25_COLOR, 3,
                duration_ms=8000)
        elif frac < 0.50 and not self._alarm_50_fired and frac > 0.0:
            self._alarm_50_fired = True
            _queue_lane_banner(
                hud, f"The Castle is under siege - {pct}% remains!", _ALARM_50_COLOR, 3,
                duration_ms=8000)
        self._castle_alarm_frac = frac

    def _render_castle_chip(self, surface: pygame.Surface, hud: Any) -> None:
        self._castle_chip_rect = None
        frac = getattr(self, "_castle_alarm_frac", None)
        if frac is None or frac >= 0.50 or frac <= 0.0:
            return
        severe = frac < 0.25
        font = getattr(hud, "font_small", None) or pygame.font.Font(None, 18)
        label = font.render(f"CASTLE {int(round(frac * 100))}%", True, (255, 235, 235))
        pad_x, pad_y = 10, 6
        w = label.get_width() + pad_x * 2 + 14
        h = label.get_height() + pad_y * 2
        top = int(getattr(hud, "top_bar_height", 48)) + 8
        rect = pygame.Rect(12, top, w, h)
        pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() / (120.0 if severe else 260.0))
        border = _ALARM_25_COLOR if severe else _ALARM_50_COLOR
        bg = pygame.Surface((w, h), pygame.SRCALPHA)
        bg.fill((*_CHIP_BG, 230))
        surface.blit(bg, rect.topleft)
        pygame.draw.rect(surface, border, rect, 2 + int(pulse * 2))
        # alarm dot
        dot_x = rect.x + pad_x // 2 + 4
        pygame.draw.circle(surface, border, (dot_x, rect.centery), 4 + int(pulse * 2))
        surface.blit(label, (dot_x + 8, rect.y + pad_y))
        self._castle_chip_rect = rect

    # ---------------- wave direction ----------------

    def _update_wave_direction(self, game_state: dict, hud: Any, now: int) -> None:
        castle_center = self._castle_center
        # Payload-provided origin resolves as soon as the castle center is known.
        if (not self._wave_direction and self._wave_payload_origin is not None
                and castle_center is not None):
            dx = self._wave_payload_origin[0] - castle_center[0]
            dy = self._wave_payload_origin[1] - castle_center[1]
            self._wave_direction = compass_name(dx, dy)
            self._wave_anchor = self._wave_payload_origin
            self._wave_arrow_until_ms = now + _WAVE_ARROW_LIFETIME_MS

        watching = self._wave_watch_until_ms and now <= self._wave_watch_until_ms
        if watching and self._wave_direction == "":
            enemies = game_state.get("enemies") or ()
            if self._wave_known_ids is None:
                self._wave_known_ids = {_entity_key(e) for e in enemies}
            else:
                for e in enemies:
                    key = _entity_key(e)
                    if key in self._wave_known_ids:
                        continue
                    self._wave_known_ids.add(key)
                    try:
                        self._wave_new_positions.append(
                            (float(getattr(e, "x", 0.0)), float(getattr(e, "y", 0.0))))
                    except Exception:
                        continue
                    if self._wave_first_new_ms == 0:
                        self._wave_first_new_ms = now
                # Resolve once the spawn cluster is readable (>=3 spawns, or
                # 1.5 sim-seconds after the first one appeared).
                if self._wave_new_positions and (
                    len(self._wave_new_positions) >= 3
                    or now - self._wave_first_new_ms >= 1500
                ):
                    xs = [p[0] for p in self._wave_new_positions]
                    ys = [p[1] for p in self._wave_new_positions]
                    anchor = (sum(xs) / len(xs), sum(ys) / len(ys))
                    self._wave_anchor = anchor
                    if castle_center is not None:
                        self._wave_direction = compass_name(
                            anchor[0] - castle_center[0], anchor[1] - castle_center[1])
                    self._wave_arrow_until_ms = now + _WAVE_ARROW_LIFETIME_MS

        if self._wave_direction and not self._wave_banner_queued:
            name = self._wave_name or "The enemy"
            # Priority 2: shares the lane politely — never evicts a live
            # quest-critical (priority 3) banner (queue_banner evicts only on
            # strictly greater priority).
            if _queue_lane_banner(
                hud, f"{name} attacks from the {self._wave_direction}!",
                _DIR_BANNER_COLOR, 2, duration_ms=6500,
            ):
                self._wave_banner_queued = True

    # ---------------- boss bar ----------------

    @staticmethod
    def _boss_snapshots(game_state: dict) -> tuple:
        sim = game_state.get("sim") or getattr(game_state.get("engine"), "sim", None)
        system = getattr(sim, "boss_encounter_system", None)
        if system is None:
            return ()
        for getter_name in ("get_active_boss_snapshots", "get_active_boss_views",
                            "get_active_boss_encounters"):
            getter = getattr(system, getter_name, None)
            if not callable(getter):
                continue
            try:
                return tuple(getter() or ())
            except Exception:
                continue
        return ()

    @staticmethod
    def _primary_boss(bosses: tuple) -> Any | None:
        if not bosses:
            return None

        def _priority(snapshot: Any) -> tuple[int, float]:
            status = str(getattr(snapshot, "status", "") or "")
            try:
                hp = float(getattr(snapshot, "hp_pct", 0.0) or 0.0)
            except Exception:
                hp = 1.0
            return (0 if status == "active" else 1, hp)

        return min(bosses, key=_priority)

    @staticmethod
    def _phase_pips(boss: Any) -> tuple[int, int]:
        """(current_phase_index, total_phases) from the boss def, defensively."""
        try:
            from game.content.bosses import boss_def_for_enemy_type

            definition = boss_def_for_enemy_type(str(getattr(boss, "boss_type", "") or ""))
            phases = tuple(getattr(definition, "phases", ()) or ())
            if phases:
                current = str(getattr(boss, "current_phase", "") or "")
                for index, phase in enumerate(phases):
                    if str(getattr(phase, "phase_id", "")) == current:
                        return index, len(phases)
                return 0, len(phases)
        except Exception:
            pass
        return 0, 1

    @staticmethod
    def _snapshot_position(boss: Any) -> tuple[float, float] | None:
        pos = getattr(boss, "position", None)
        if pos is None:
            return None
        try:
            return (float(pos[0]), float(pos[1]))
        except Exception:
            return None

    @staticmethod
    def locator_line(font: Any, locator: str, max_width: int) -> str:
        """The locator plus the click hint, or the bare locator on narrow bars."""
        hinted = f"{locator} - click to look"
        return hinted if font.size(hinted)[0] <= max_width else locator

    @classmethod
    def _locator_castle_center(cls, game_state: dict) -> tuple[float, float] | None:
        """The standing castle's center for the boss locator.

        Prefers the sim's own resolved ``game_state["castle"]``; the building
        scan is the fallback for bare states that carry only ``buildings``.
        """
        castle = game_state.get("castle")
        if castle is None:
            castle = cls._find_castle(game_state)
        if castle is None:
            return None
        try:
            if float(getattr(castle, "hp", 1) or 0) <= 0:
                return None
        except Exception:
            return None
        return cls._building_center(castle)

    def _render_boss_bar(self, surface: pygame.Surface, game_state: dict, hud: Any) -> None:
        self.boss_bar_rect = None
        self._boss_position = None
        boss = self._primary_boss(self._boss_snapshots(game_state))
        if boss is None:
            return
        boss_pos = self._snapshot_position(boss)
        castle_center = self._locator_castle_center(game_state)
        locator = ""
        if boss_pos is not None and castle_center is not None:
            locator = boss_locator_text(boss_pos, castle_center)
        sw = surface.get_width()
        bar_w = max(280, min(430, int(sw * 0.36)))
        bar_h = _BOSS_BAR_H_WITH_LOCATOR if locator else _BOSS_BAR_H
        top = int(getattr(hud, "top_bar_height", 48)) + 6
        # Share the lane politely: drop below any live banner stack this frame.
        banner_h = int(getattr(hud, "_toast_banner_height", 0) or 0)
        if banner_h > 0:
            top = int(getattr(hud, "top_bar_height", 48)) + banner_h + 6
        rect = pygame.Rect((sw - bar_w) // 2, top, bar_w, bar_h)
        # The legacy top-right boss TEXT panel (top_bar.py, W7 lane) still
        # renders this round; on narrow windows the centered bar would overlap
        # it, so dodge below. Wiring request filed for top_bar to retire the
        # text panel once this bar is accepted.
        legacy_rect = getattr(getattr(hud, "_top_bar", None), "boss_panel_rect", None)
        if legacy_rect is not None and rect.colliderect(legacy_rect):
            rect.top = int(legacy_rect.bottom) + 6

        name = str(getattr(boss, "name", "") or getattr(boss, "boss_type", "Boss"))
        phase_title = str(getattr(boss, "current_phase_title", "") or "")
        try:
            hp_pct = max(0.0, min(1.0, float(getattr(boss, "hp_pct", 0.0) or 0.0)))
        except Exception:
            hp_pct = 0.0
        telegraph = str(getattr(boss, "latest_telegraph", "") or "").strip()

        bg = pygame.Surface((bar_w, bar_h), pygame.SRCALPHA)
        bg.fill((*_BOSS_BAR_BG, 235))
        surface.blit(bg, rect.topleft)

        # Tell flash: pulse the frame while a telegraph is live.
        if telegraph:
            pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() / 90.0)
            flash = tuple(int(c * pulse + b * (1 - pulse))
                          for c, b in zip(_TELL_FLASH, (120, 60, 60)))
            pygame.draw.rect(surface, flash, rect, 3)
        else:
            pygame.draw.rect(surface, (150, 60, 60), rect, 2)

        font = getattr(hud, "font_small", None) or pygame.font.Font(None, 18)
        title_text = name if not phase_title else f"{name} - {phase_title}"
        label = font.render(title_text, True, (255, 225, 210))
        surface.blit(label, (rect.x + 8, rect.y + 4))
        if locator:
            where = font.render(self.locator_line(font, locator, bar_w - 16), True, _LOCATOR_COLOR)
            surface.blit(where, (rect.x + 8, rect.y + 6 + label.get_height()))

        # HP bar
        hp_rect = pygame.Rect(rect.x + 8, rect.y + bar_h - 16, bar_w - 16, 9)
        pygame.draw.rect(surface, _BOSS_HP_BACK, hp_rect)
        fill_w = int(hp_rect.width * hp_pct)
        if fill_w > 0:
            pygame.draw.rect(surface, _BOSS_HP_FILL,
                             pygame.Rect(hp_rect.x, hp_rect.y, fill_w, hp_rect.height))
        pygame.draw.rect(surface, (20, 16, 20), hp_rect, 1)

        # Phase pips (right-aligned above the HP bar)
        index, total = self._phase_pips(boss)
        pip_r = 4
        px = rect.right - 10 - pip_r
        py = rect.y + 9
        for p in range(total - 1, -1, -1):
            color = (255, 210, 120) if p <= index else (90, 80, 90)
            pygame.draw.circle(surface, color, (px, py), pip_r)
            pygame.draw.circle(surface, (20, 16, 20), (px, py), pip_r, 1)
            px -= pip_r * 2 + 4

        # Tell text (tiny, under the title) when telegraphing.
        if telegraph:
            tell = font.render(telegraph.replace("_", " ").title() + "!", True, _TELL_FLASH)
            surface.blit(tell, (rect.right - tell.get_width() - 8 - (total * (pip_r * 2 + 4)),
                                rect.y + 4))

        self.boss_bar_rect = rect
        self._boss_position = boss_pos

    # ---------------- radar overlays ----------------

    def radar_pings(self, game_state: dict) -> list[tuple[float, float, bool]]:
        """(wx, wy, is_castle) for every building with a live under-attack window."""
        pings: list[tuple[float, float, bool]] = []
        walls = getattr(game_state.get("world"), "fortifications", None)
        if walls:
            pings.extend((x, y, False) for (x, y), _ in walls.alerts.values())
        for b in game_state.get("buildings") or ():
            if not getattr(b, "is_under_attack", False):
                continue
            if not getattr(b, "is_alive", True):
                continue
            wx, wy = self._building_center(b)
            pings.append((wx, wy, str(getattr(b, "building_type", "")) == "castle"))
            if len(pings) >= _PING_CAP:
                break
        return pings

    def _arrow_live(self, now: int) -> bool:
        return bool(self._wave_anchor is not None and self._wave_direction
                    and now <= self._wave_arrow_until_ms)

    def radar_signature(self, game_state: dict) -> tuple:
        """Cheap force-recompose key piece for the throttled radar overlay."""
        now = int(sim_now_ms())
        pings = self.radar_pings(game_state)
        arrow = self._arrow_live(now)
        if not pings and not arrow:
            return ()
        # 300ms pulse bucket keeps the pings/arrow visibly alive on the radar.
        return (self._wave_direction if arrow else "", len(pings), now // 300)

    def compose_radar_alerts(self, target: pygame.Surface, local: pygame.Rect,
                             game_state: dict, world_w: int, world_h: int) -> None:
        """Draw pings + wave arrow onto the (padded) radar overlay surface."""
        from game.ui.hud_radar import world_to_radar

        now = int(sim_now_ms())
        pulse = 0.5 + 0.5 * math.sin(now / 180.0)
        for wx, wy, is_castle in self.radar_pings(game_state):
            rx, ry = world_to_radar(wx, wy, local, world_w, world_h)
            radius = (4 if is_castle else 3) + int(pulse * 2)
            color = (255, 70, 40) if is_castle else (255, 120, 50)
            pygame.draw.circle(target, color, (rx, ry), radius, 1)
            pygame.draw.circle(target, color, (rx, ry), 1)

        if self._arrow_live(now) and self._wave_anchor is not None:
            # world_to_radar clamps to the radar edge, which is exactly the
            # edge-arrow anchor we want for an off-map / far-away wave origin.
            ax, ay = world_to_radar(
                self._wave_anchor[0], self._wave_anchor[1], local, world_w, world_h)
            # Inset the tip so the triangle body never pokes past the radar
            # frame into the bottom-bar chrome (wings extend +-4px, tail -8px).
            ax = max(local.left + 5, min(local.right - 6, ax))
            ay = max(local.top + 5, min(local.bottom - 6, ay))
            cx, cy = local.centerx, local.centery
            dx, dy = ax - cx, ay - cy
            length = math.hypot(dx, dy) or 1.0
            ux, uy = dx / length, dy / length
            tip = (ax, ay)
            base = (ax - ux * 8, ay - uy * 8)
            left = (base[0] - uy * 4, base[1] + ux * 4)
            right = (base[0] + uy * 4, base[1] - ux * 4)
            color = (255, 170, 60) if pulse > 0.4 else (255, 220, 120)
            pygame.draw.polygon(target, color, (tip, left, right))
            pygame.draw.polygon(target, (40, 24, 8), (tip, left, right), 1)

    def _rebuild_radar_click_targets(self, game_state: dict, hud: Any) -> None:
        self._ping_screen = []
        self._arrow_screen = None
        inner = getattr(hud, "_radar_inner_rect", None)
        self._radar_inner_rect = inner
        if inner is None:
            return
        from config import MAP_HEIGHT, MAP_WIDTH, TILE_SIZE
        from game.ui.hud_radar import world_to_radar

        world_w = MAP_WIDTH * TILE_SIZE
        world_h = MAP_HEIGHT * TILE_SIZE
        for wx, wy, _is_castle in self.radar_pings(game_state):
            sx, sy = world_to_radar(wx, wy, inner, world_w, world_h)
            self._ping_screen.append((sx, sy, wx, wy))
        if self._arrow_live(int(sim_now_ms())) and self._wave_anchor is not None:
            self._arrow_screen = world_to_radar(
                self._wave_anchor[0], self._wave_anchor[1], inner, world_w, world_h)

    # ------------------------------------------------------------------
    # Clicks (routed from game/input/mouse.py after HUD panels decline)
    # ------------------------------------------------------------------

    def handle_click(self, pos: tuple[int, int], game_state: dict) -> bool:
        engine = game_state.get("engine")
        center = getattr(engine, "center_camera_on_world_pos", None)
        if not callable(center):
            return False
        x, y = int(pos[0]), int(pos[1])
        if self._castle_chip_rect is not None and self._castle_chip_rect.collidepoint((x, y)):
            if self._castle_center is not None:
                center(*self._castle_center)
                return True
        if self.boss_bar_rect is not None and self.boss_bar_rect.collidepoint((x, y)):
            if self._boss_position is not None:
                center(*self._boss_position)
                return True
        inner = self._radar_inner_rect
        if inner is not None and inner.collidepoint((x, y)):
            for sx, sy, wx, wy in self._ping_screen:
                if abs(sx - x) <= 7 and abs(sy - y) <= 7:
                    center(wx, wy)
                    return True
            if self._arrow_screen is not None and self._wave_anchor is not None:
                ax, ay = self._arrow_screen
                if abs(ax - x) <= 10 and abs(ay - y) <= 10:
                    center(*self._wave_anchor)
                    return True
        return False
