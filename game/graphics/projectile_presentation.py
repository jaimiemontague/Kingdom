"""Frozen projectile values and one shared seconds-based render interpolation."""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True, slots=True)
class ProjectileSnapshot:
    projectile_id: int
    spawn_time_ms: int
    layer: int
    target_id: str
    attack_seq: int
    from_x: float
    from_y: float
    to_x: float
    to_y: float
    progress: float
    lifetime: float
    age: float
    color: tuple[int, int, int]
    tip_color: tuple[int, int, int]
    size_px: int
    kind: str

    @property
    def x(self):
        return self.from_x + (self.to_x - self.from_x) * self.progress

    @property
    def y(self):
        return self.from_y + (self.to_y - self.from_y) * self.progress

    @classmethod
    def from_projectile(cls, p):
        return cls(p.projectile_id, p.spawn_time_ms, p.layer, p.target_id, p.attack_seq,
                   p.from_x, p.from_y, p.to_x, p.to_y, p.progress, p.lifetime, p.age,
                   tuple(p.color), tuple(p.tip_color), p.size_px, p.kind)


def projectile_pose(projectile, extra_seconds: float = 0.0):
    """Return simulation x/y and WORLD-unit arc; age/lifetime are seconds.

    Engine render_time_ms already includes the real step and pause clamp, so
    callers pass max(0, render_time_ms - sim_time_ms) / 1000. No hardcoded tick.
    """
    # Old narrow renderer fixtures carry only x/y and kind. They have no flight
    # timeline to interpolate; preserve their already-computed position.
    if not hasattr(projectile, "lifetime") or not hasattr(projectile, "age"):
        return float(projectile.x), float(projectile.y), 0.0
    life = max(0.000001, float(projectile.lifetime))
    age = min(life, max(0.0, float(projectile.age)) + max(0.0, float(extra_seconds)))
    progress = age / life
    x = projectile.from_x + (projectile.to_x - projectile.from_x) * progress
    y = projectile.from_y + (projectile.to_y - projectile.from_y) * progress
    arc = math.sin(math.pi * progress) * .28 if projectile.kind == "arrow" else 0.0
    return x, y, arc


def windup_frame(dto, clips, render_time_ms: float):
    """Hold a readable anticipation pose through the sim-owned pending swing.

    Uses the first half of the shipped attack clip, not a new sim animation
    trigger or W3 cadence redesign. Returns None when no swing is pending.
    """
    if not getattr(dto, "attack_windup_seq", 0):
        return None
    start = float(getattr(dto, "attack_windup_started_ms", 0))
    end = float(getattr(dto, "attack_windup_resolve_ms", 0))
    clip = clips.get("attack")
    if end <= start or clip is None:
        return None
    progress = min(1.0, max(0.0, (render_time_ms - start) / (end - start)))
    return "attack", min(len(clip.frames) - 1, int(progress * max(1, len(clip.frames) // 2)))
