"""Dedicated masons. A work order survives a lost carrier or a gate lock."""

import config
from game.entities.peasant import Peasant, PeasantState
from game.sim.timebase import now_ms
from game.systems.fortifications import center, T
from game.systems.navigation import advance_along_path_to, repair_spawn_position
from game.systems.pathfinding import blocked_tiles_for


def staff_work(town):
    sim = town.sim
    castle = sim._castle_building()
    if castle is None:
        return
    crew = [p for p in sim.peasants if isinstance(p, WallBuilder) and p.is_alive and not p.should_despawn]
    needed = 0
    for job in town.work:
        if job.worker not in crew:
            job.worker = None
        if job.repair_at <= town.time:
            needed += 1
    for _ in range(len(crew), min(config.WALL_CREW_SIZE, needed)):
        worker = WallBuilder(town, castle)
        if repair_spawn_position(worker, sim.world, sim.buildings, castle):
            sim.peasants.append(worker)


class WallBuilder(Peasant):
    render_worker_type = "peasant_builder"
    is_wall_builder = True

    def __init__(self, town, castle):
        super().__init__(castle.center_x, castle.center_y)
        self.town = town
        self.job = None
        self.stone = 0
        self.elapsed = 0.
        self.should_despawn = False
        self.task = "Heading to the quarry"
        self.goal = None
        self.retry = 0

    def _walk(self, goal, dt, radius):
        town = self.town
        x, y = center(goal)
        if self.goal != goal:
            self.goal = goal
            self.path = []
            self._path_goal = None
            self._next_replan_ms = 0
        if self.distance_to(x, y) <= radius:
            return True
        self.state = PeasantState.MOVING
        advance_along_path_to(self, town.sim.world, town.sim.buildings,
                              x, y, dt, now_ms(), validate_step=True, nonhero_profile=True)
        if getattr(self, "_path_failed", False):
            self.task = "Waiting for a clear route"
        return False

    def _claim(self):
        town = self.town
        jobs = (s for s in town.work if s.worker is None and town.time >= s.repair_at)
        job = min(jobs, default=None, key=lambda s: (
            not s.built, s.hp > 0, not s.gate, self.distance_to(*center(s.tiles[0]))))
        if job is not None:
            job.worker = self
            self.job = job
            self.elapsed = 0.
            self.site = None

    def _choose_site(self, job):
        town = self.town
        inside = town.rings[job.ring - 1].interior
        blocked = blocked_tiles_for(town.sim.buildings)
        def candidates():
            for x, y in job.tiles:
                for i in range(x - 1, x + 2):
                    for j in range(y - 1, y + 2):
                        p = i, j
                        if p in inside and p not in blocked and town.sim.world.is_walkable(*p):
                            yield p
        return min(candidates(), default=None,
                   key=lambda t: (self.distance_to(*center(t)), t))

    def update(self, dt, game_state):
        if not self.is_alive or self.should_despawn:
            return
        town = self.town
        if not self.job:
            self._claim()
        job = self.job
        if job is None:
            self.task = "Returning to the castle"
            if self._walk(town.quarry, dt, 1.2 * T):
                self.should_despawn = True
            return
        if job.repair_at > town.time:
            job.worker = self.job = None
            return
        if self.stone < job.stone:
            self.task = "Heading to the quarry"
            if self._walk(town.quarry, dt, 1.25 * T):
                self.state = PeasantState.WORKING
                self.task = "Cutting stone"
                self.elapsed += dt
                if self.elapsed >= config.WALL_MINE_S:
                    self.stone = max(config.WALL_STONE_PER_LOAD, job.stone)
                    self.elapsed = 0.
            return
        self.task = f"Hauling {self.stone} stone"
        if self.site is None or getattr(self, "_path_failed", False) and town.time >= self.retry:
            self.site = self._choose_site(job)
            self.retry = town.time + 1
        if self.site is None or not self._walk(self.site, dt, .55 * T):
            return
        self.state = PeasantState.WORKING
        self.task = ("Repairing " if job.built else "Building ") + ("gate" if job.gate else "wall")
        self.elapsed += dt
        if self.elapsed >= config.WALL_BUILD_S * job.stone:
            if any(t in town.occupied for t in job.tiles):
                self.task = "Waiting for the site to clear"
                return
            town.finish(job)
            self.stone -= job.stone
            self.job = None
            self.elapsed = 0.
