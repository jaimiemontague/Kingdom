"""WK156 / W4 "Camera & Control Feel" — pure camera math + state (Agent 09, solo wave).

Headless, ursina-free helpers behind the single yaw-relative pan path, the
requested-vs-displayed zoom split, the 250 ms focus glide, the double-click
follow lifecycle, and the edge-scroll input vector. The live integration
(`ursina_app_camera.update_camera_rig`) only wires these to the real rig, so
every tunable and curve here is testable without a GPU.

Tunables (chosen defaults — the Sovereign may retune by feel):
* ``PAN_REFERENCE_SPEED_WU``    55.0  world-units/sec at the reference FOV (pre-W4 value kept)
* ``PAN_VELOCITY_TAU_SEC``      0.120 exponential velocity time constant (roadmap-fixed)
* ``PAN_MAX_INPUT_DT_SEC``      0.050 presentation-dt clamp for camera integration (roadmap-fixed)
* ``EDGE_SCROLL_MARGIN_PX``     24    virtual pixels from each viewport edge
* ``ZOOM_EASE_TAU_SEC``         0.040 displayed-zoom time constant (~95 % settled in ~120 ms)
* ``FOCUS_GLIDE_SEC``           0.25  bounded smoothstep glide for ordinary focus (roadmap-fixed)
* ``FOLLOW_TRACK_TAU_SEC``      0.120 follow-target easing time constant
* ``FOLLOW_SNAP_JUMP_WU``       3.0   displayed-target jump (world units) treated as a
                                      relocation/motion-epoch re-anchor → snap, not chase
* ``DOUBLE_CLICK_MAX_MS``       300   double-click time window (taste default per seam map)
* ``DOUBLE_CLICK_MAX_PX``       6     double-click pointer-travel window (virtual px)
* ``FOV_MIN_DEG`` / ``FOV_MAX_DEG``  8 / 95 (pre-existing perspective clamp, unchanged)

Determinism note: nothing here touches sim state or wall clocks — callers pass
``dt`` / timestamps in; this module is pure arithmetic + plain state records.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

# --- tunable defaults -------------------------------------------------------
PAN_REFERENCE_SPEED_WU: float = 55.0
PAN_VELOCITY_TAU_SEC: float = 0.120
PAN_MAX_INPUT_DT_SEC: float = 0.050
EDGE_SCROLL_MARGIN_PX: int = 24
ZOOM_EASE_TAU_SEC: float = 0.040
ZOOM_SNAP_EPSILON: float = 1e-4
FOCUS_GLIDE_SEC: float = 0.25
FOLLOW_TRACK_TAU_SEC: float = 0.120
FOLLOW_SNAP_JUMP_WU: float = 3.0
DOUBLE_CLICK_MAX_MS: float = 300.0
DOUBLE_CLICK_MAX_PX: float = 6.0
FOV_MIN_DEG: float = 8.0
FOV_MAX_DEG: float = 95.0


# --- dt / damping primitives ------------------------------------------------
def clamp_dt(dt: float, max_dt: float = PAN_MAX_INPUT_DT_SEC) -> float:
    """Nonnegative, finite presentation dt clamped to ``max_dt`` (50 ms default)."""
    try:
        d = float(dt)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(d) or d <= 0.0:
        return 0.0
    return min(d, float(max_dt))


def exp_blend(dt: float, tau: float) -> float:
    """Fraction of the remaining gap closed after ``dt`` with time constant ``tau``."""
    if tau <= 0.0:
        return 1.0
    if dt <= 0.0:
        return 0.0
    return 1.0 - math.exp(-dt / tau)


def step_velocity(
    vel: tuple[float, float],
    desired: tuple[float, float],
    dt: float,
    tau: float = PAN_VELOCITY_TAU_SEC,
) -> tuple[float, float]:
    """Exponentially approach ``desired`` velocity (the ~120 ms damping curve)."""
    k = exp_blend(dt, tau)
    return (vel[0] + (desired[0] - vel[0]) * k, vel[1] + (desired[1] - vel[1]) * k)


def smoothstep(u: float) -> float:
    u = max(0.0, min(1.0, float(u)))
    return u * u * (3.0 - 2.0 * u)


# --- yaw-relative pan basis ---------------------------------------------------
def pan_basis_from_yaw_deg(yaw_deg: float) -> tuple[tuple[float, float], tuple[float, float]]:
    """Floor-plane (forward, right) unit vectors as (x, z) pairs for a given rig yaw.

    Matches the ursina convention used by the pre-W4 pan block: at yaw 0,
    forward is +Z (W pans up-screen / north) and right is +X (D pans east).
    """
    r = math.radians(float(yaw_deg))
    forward = (math.sin(r), math.cos(r))
    right = (math.cos(r), -math.sin(r))
    return forward, right


def fov_pan_scale(displayed_fov_deg: float, reference_fov_deg: float) -> float:
    """FOV-proportional speed scale: far (wide) views traverse more ground/sec.

    ``tan(fov/2)`` is proportional to the visible ground span, so this keeps the
    *on-screen* pan rate roughly constant across the zoom range.
    """
    ref = max(1.0, min(179.0, float(reference_fov_deg)))
    cur = max(1.0, min(179.0, float(displayed_fov_deg)))
    denom = math.tan(math.radians(ref) * 0.5)
    if denom <= 1e-9:
        return 1.0
    return math.tan(math.radians(cur) * 0.5) / denom


def combine_pan_input(
    key_x: float, key_z: float, edge_x: float, edge_z: float
) -> tuple[float, float]:
    """One shared keyboard+edge input vector, per-axis clamped, diagonals normalized.

    Corner edge input (or W+D) must not accelerate diagonally: the combined
    vector is normalized when its magnitude exceeds 1.
    """
    ix = max(-1.0, min(1.0, float(key_x) + float(edge_x)))
    iz = max(-1.0, min(1.0, float(key_z) + float(edge_z)))
    mag = math.hypot(ix, iz)
    if mag > 1.0:
        ix /= mag
        iz /= mag
    return ix, iz


def desired_pan_velocity(
    input_x: float,
    input_z: float,
    yaw_deg: float,
    displayed_fov_deg: float,
    reference_fov_deg: float,
    reference_speed: float = PAN_REFERENCE_SPEED_WU,
) -> tuple[float, float]:
    """World-space (vx, vz) target velocity for the shared pan path."""
    forward, right = pan_basis_from_yaw_deg(yaw_deg)
    scale = reference_speed * fov_pan_scale(displayed_fov_deg, reference_fov_deg)
    vx = (forward[0] * input_z + right[0] * input_x) * scale
    vz = (forward[1] * input_z + right[1] * input_x) * scale
    return vx, vz


# --- map bounds ---------------------------------------------------------------
def map_world_bounds() -> tuple[float, float, float, float]:
    """(min_x, max_x, min_z, max_z) of the floor pivot in Ursina world units.

    Derived from the actual map extents through the sim-px → world mapping
    (``x`` positive, world ``z`` negative) — NOT the 2D top-left/window clamp.
    """
    import config
    from game.graphics.ursina_coords import sim_px_to_world_xz

    x0, z0 = sim_px_to_world_xz(0.0, 0.0)
    x1, z1 = sim_px_to_world_xz(
        float(config.MAP_WIDTH * config.TILE_SIZE),
        float(config.MAP_HEIGHT * config.TILE_SIZE),
    )
    return (min(x0, x1), max(x0, x1), min(z0, z1), max(z0, z1))


def clamp_pivot_and_velocity(
    x: float,
    z: float,
    vx: float,
    vz: float,
    bounds: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    """Clamp the floor pivot to map bounds and clear outward velocity at a bound.

    Clearing the outward component prevents the "sticky overshoot" where banked
    velocity keeps pressing into the edge after the key is released.
    """
    min_x, max_x, min_z, max_z = bounds
    cx, cz, cvx, cvz = float(x), float(z), float(vx), float(vz)
    if cx <= min_x:
        cx = min_x
        if cvx < 0.0:
            cvx = 0.0
    elif cx >= max_x:
        cx = max_x
        if cvx > 0.0:
            cvx = 0.0
    if cz <= min_z:
        cz = min_z
        if cvz < 0.0:
            cvz = 0.0
    elif cz >= max_z:
        cz = max_z
        if cvz > 0.0:
            cvz = 0.0
    return cx, cz, cvx, cvz


# --- zoom: requested vs displayed ---------------------------------------------
def effective_zoom_bounds(
    reference_fov_deg: float,
    default_zoom: float,
    zoom_min: float,
    zoom_max: float,
    fov_min_deg: float = FOV_MIN_DEG,
    fov_max_deg: float = FOV_MAX_DEG,
) -> tuple[float, float]:
    """Requested-zoom limits that map 1:1 onto the effective FOV range.

    Under ``fov = reference_fov / (zoom / default_zoom)`` the perspective clamp
    (8..95°) makes wheel steps outside these limits visually dead. Clamping the
    *request* here removes the dead notches: every effective step changes the
    displayed zoom. With 42/1/0.3/5 these are ~0.442105 and 5.0.
    """
    ref = float(reference_fov_deg)
    dz = float(default_zoom) if default_zoom else 1.0
    lo = max(float(zoom_min), ref * dz / float(fov_max_deg))
    hi = min(float(zoom_max), ref * dz / float(fov_min_deg))
    if hi < lo:
        hi = lo
    return lo, hi


def clamp_zoom_request(requested: float, lo: float, hi: float) -> float:
    try:
        r = float(requested)
    except (TypeError, ValueError):
        return lo
    if not math.isfinite(r) or r <= 0.0:
        return lo
    return max(lo, min(hi, r))


def step_displayed_zoom(
    displayed: float,
    requested: float,
    dt: float,
    tau: float = ZOOM_EASE_TAU_SEC,
    snap_epsilon: float = ZOOM_SNAP_EPSILON,
) -> float:
    """Ease displayed zoom toward the (already clamped) request; snap when close.

    The snap keeps the camera/lens byte-stable on idle frames so the
    stationary-pointer cache in ``_engine_screen_pos_for_pointer`` stays warm.
    """
    d = float(displayed) if displayed and math.isfinite(displayed) else float(requested)
    r = float(requested)
    nxt = d + (r - d) * exp_blend(dt, tau)
    if abs(nxt - r) <= snap_epsilon * max(1.0, abs(r)):
        return r
    return nxt


def fov_for_zoom(
    displayed_zoom: float,
    default_zoom: float,
    reference_fov_deg: float,
    fov_min_deg: float = FOV_MIN_DEG,
    fov_max_deg: float = FOV_MAX_DEG,
) -> float:
    """The existing ``reference_fov / (zoom/default_zoom)`` mapping + clamp."""
    dz = float(default_zoom) if default_zoom else 1.0
    z = float(displayed_zoom) / dz if displayed_zoom else 1.0
    z = max(z, 1e-6)
    return max(fov_min_deg, min(fov_max_deg, float(reference_fov_deg) / z))


# --- focus glide ---------------------------------------------------------------
@dataclass
class FocusGlide:
    """Bounded ~250 ms smoothstep glide from the live pivot to a target."""

    start_x: float
    start_z: float
    target_x: float
    target_z: float
    duration: float = FOCUS_GLIDE_SEC
    elapsed: float = 0.0

    def step(self, dt: float) -> tuple[float, float, bool]:
        """Advance; returns (pivot_x, pivot_z, done)."""
        self.elapsed += max(0.0, float(dt))
        if self.duration <= 0.0 or self.elapsed >= self.duration:
            return self.target_x, self.target_z, True
        k = smoothstep(self.elapsed / self.duration)
        return (
            self.start_x + (self.target_x - self.start_x) * k,
            self.start_z + (self.target_z - self.start_z) * k,
            False,
        )


# --- double-click recognition ---------------------------------------------------
@dataclass
class DoubleClickTracker:
    """Two world hits on the SAME live hero id within the time+travel window.

    Timestamps are real input-callback seconds (monotonic), never sim ticks.
    """

    max_interval_ms: float = DOUBLE_CLICK_MAX_MS
    max_travel_px: float = DOUBLE_CLICK_MAX_PX
    _last_id: str | None = None
    _last_t: float = -1e18
    _last_pos: tuple[float, float] = (0.0, 0.0)

    def feed(self, hero_id: str, t_sec: float, pos: tuple[float, float]) -> bool:
        hid = str(hero_id)
        t = float(t_sec)
        px, py = float(pos[0]), float(pos[1])
        is_double = (
            self._last_id == hid
            and (t - self._last_t) * 1000.0 <= self.max_interval_ms
            and (t - self._last_t) >= 0.0
            and math.hypot(px - self._last_pos[0], py - self._last_pos[1])
            <= self.max_travel_px
        )
        if is_double:
            # Consume: a triple click should not chain a second follow trigger.
            self._last_id = None
            self._last_t = -1e18
        else:
            self._last_id = hid
            self._last_t = t
            self._last_pos = (px, py)
        return is_double

    def reset(self) -> None:
        self._last_id = None
        self._last_t = -1e18
        self._last_pos = (0.0, 0.0)


# --- follow lifecycle -------------------------------------------------------------
@dataclass
class FollowState:
    """Presentation-only camera follow of one stable hero identity.

    Never moves the hero and never stores a live entity reference — only the
    stable id plus the presentation-session identity it was created under.
    """

    hero_id: str | None = None
    session_id: object = None
    last_target: tuple[float, float] | None = None
    snap_jump_wu: float = FOLLOW_SNAP_JUMP_WU

    @property
    def active(self) -> bool:
        return self.hero_id is not None

    def begin(self, hero_id: str, session_id: object) -> None:
        self.hero_id = str(hero_id)
        self.session_id = session_id
        self.last_target = None

    def clear(self) -> None:
        self.hero_id = None
        self.session_id = None
        self.last_target = None

    def update_target(self, target_x: float, target_z: float) -> tuple[float, float, bool]:
        """Record the hero's displayed ground target; detect relocation jumps.

        Returns (target_x, target_z, snapped). A jump larger than
        ``snap_jump_wu`` in one frame is a W2 relocation / W3 motion-epoch
        re-anchor: the camera must snap rather than chase stale coordinates.
        """
        snapped = False
        if self.last_target is not None:
            dx = target_x - self.last_target[0]
            dz = target_z - self.last_target[1]
            if math.hypot(dx, dz) > self.snap_jump_wu:
                snapped = True
        self.last_target = (target_x, target_z)
        return target_x, target_z, snapped


# --- edge scrolling ------------------------------------------------------------------
def edge_scroll_vector(
    px: float,
    py: float,
    width: int,
    height: int,
    margin_px: int = EDGE_SCROLL_MARGIN_PX,
) -> tuple[float, float]:
    """Screen-sense (right, forward) input from the pointer's viewport position.

    Left edge → (-1, 0); right → (+1, 0); top → (0, +1) (up-screen = pan
    forward/north, matching W); bottom → (0, -1). Corners combine; the caller
    normalizes diagonals via ``combine_pan_input``.
    """
    w = max(1, int(width))
    h = max(1, int(height))
    m = max(0, int(margin_px))
    x = float(px)
    y = float(py)
    ix = -1.0 if x <= m else (1.0 if x >= (w - 1) - m else 0.0)
    iz = 1.0 if y <= m else (-1.0 if y >= (h - 1) - m else 0.0)
    return ix, iz


def edge_scroll_allowed(
    *,
    window_focused: bool,
    pointer_inside_window: bool,
    pointer_kind: str,
    pause_menu_visible: bool,
    modal_overlay_visible: bool,
    chat_active: bool,
    sidebar_drag_active: bool,
) -> bool:
    """Suppression policy for edge scrolling (one place, headlessly testable).

    * window unfocused or pointer outside the native window → never edge-scroll
      (the pre-W4 ``is_mouse_focused() == True`` stub caused permanent edge pan
      after alt-tab);
    * pointer over opaque HUD chrome (kind ``"ui"``) → suppress (panel edges are
      not map edges). ``"ui_fallback"`` (sky/horizon ray miss) still scrolls —
      pushing the pointer to the top edge over the skyline is intended panning;
    * pause menu / modal overlays (memorial, building interior) / active chat
      typing / sidebar split drag → suppress.
    """
    if not window_focused or not pointer_inside_window:
        return False
    if pause_menu_visible or modal_overlay_visible or chat_active or sidebar_drag_active:
        return False
    if pointer_kind == "ui":
        return False
    return True
