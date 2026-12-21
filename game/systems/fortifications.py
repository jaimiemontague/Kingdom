"""Town defenses. Plans are immutable. Each two-tile gate shares one state."""

from __future__ import annotations

from dataclasses import dataclass, field

import config
from config import TILE_SIZE as T
from game.sim.relocation import exposed_surface, unit_roster
from game.systems.pathfinding import invalidate_blocked_cache
from game.systems.wall_plan import InvalidOutline, Survey, Tile, WallPlan, adjacent, footprint
from game.world import TileType


def center(tile):
    return (tile[0] + .5) * T, (tile[1] + .5) * T


@dataclass(eq=False)
class Section:
    tiles: tuple[Tile, ...]
    ring: int
    side: str
    max_hp: int
    hp: int = 0
    built: bool = False
    locked: bool = False
    lift: float = 0.0
    hold: float = 0.0
    repair_at: float = 0.0
    worker: object = None
    # For each traversable span, the two cardinal landings (inside, outside).
    crossings: dict[Tile, tuple[Tile, Tile]] = field(default_factory=dict)

    @property
    def gate(self):
        return len(self.tiles) == 2

    @property
    def solid(self):
        return self.hp > 0 and self.lift < 1

    @property
    def status(self):
        if not self.built:
            return "Planned"
        if not self.hp:
            return "Breach" if self.crossings else "Collapsed"
        if self.locked:
            return "Closing" if self.lift else "Locked"
        return "Automatic" if self.gate else "Standing"

    @property
    def stone(self):
        return config.WALL_GATE_STONE if self.gate else 1


class Fortifications:
    def __init__(self, sim):
        self.sim = sim
        self.rings: list[WallPlan] = []
        self.by_tile: dict[Tile, Section] = {}
        self.gates: list[Section] = []
        self.work: list[Section] = []
        self.reserved_tiles = set()
        self.blocked = set()  # route planning: automatic gates accept friendly requests
        self.preview = None
        self.revision = 0
        self.time = 0.
        self.quarry = None
        self.alerts = {}
        self._positions = []
        self._staff_at = 0.
        self.remaining = 0
        self.gaps = set()
        self.sealed = ()
        self.vicinity = set()

    def survey(self):
        return Survey(self.sim, self.rings)

    def order(self, plan):
        if self.remaining or len(self.rings) >= 2:
            raise InvalidOutline("Finish the current ring first." if self.remaining else "Both rings ordered.")
        survey = self.survey()
        checked = survey.validate(plan.boundary, plan.gates)
        if checked != plan:
            raise InvalidOutline("The estimate changed. Review the outline again.")
        if self.quarry is None:
            area = footprint(survey.castle)
            quarry = sorted({n for t in area for n in adjacent(t)
                             if survey.clear(n) and n in plan.interior})
            if not quarry:
                raise InvalidOutline("Leave room for a stone supply beside the castle.")
        if not self.sim.economy.pay_for_wall(plan.cost, len(self.rings) + 1):
            raise InvalidOutline(f"Need {plan.cost} gold to order this wall.")
        if self.quarry is None:
            self.quarry = quarry[0]
            self.reserved_tiles.add(self.quarry)
            self.clear_tree(self.quarry)
        # Clear the narrow inner work lane and both gate landings. The
        # crew clears the actual wall footprint as each section goes up.
        lane = {n for t in plan.boundary for n in adjacent(t) if n in plan.interior}
        for tile in sorted(lane | plan.landings):
            self.clear_tree(tile)
        self.rings.append(plan)
        self.reserved_tiles.update(plan.boundary | plan.landings | lane)
        self.vicinity.update((i, j) for x, y in plan.boundary
                             for i in range(x-1, x+2) for j in range(y-1, y+2))
        self.preview = None
        doors = {t for pair in plan.gates for t in pair}
        for tiles in (*plan.gates, *((t,) for t in sorted(plan.boundary - doors))):
            x, y = tiles[0]
            dx, dy = x - survey.cx, y - survey.cy
            vertical = (tiles[1][0] == x) if len(tiles) == 2 else abs(dx) > abs(dy)
            side = ("East" if dx > 0 else "West") if vertical else ("South" if dy > 0 else "North")
            section = Section(tiles, len(self.rings), side,
                              config.WALL_GATE_HP if len(tiles) == 2 else config.WALL_HP)
            if section.gate:
                self.gates.append(section)
            for t in tiles:
                self.by_tile[t] = section
                # A destroyed bend has both free neighbors on the same side.
                # Reaching town diagonally would cut through intact masonry.
                free = [n for n in adjacent(t) if n not in plan.boundary]
                if len(free) == 2:
                    a, b = free
                    if (a in plan.interior) != (b in plan.interior):
                        section.crossings[t] = (a, b) if a in plan.interior else (b, a)
            self.work.append(section)
            self.remaining += 1
        self.revision += 1
        self._staff_at = 0

    def clear_tree(self, tile):
        if self.sim.world.get_tile(*tile) == TileType.TREE:
            self.sim.remove_trees_in_footprint(*tile, 1, 1)

    def _changed(self, section):
        if section.hp and (not section.gate or section.locked and not section.lift):
            self.blocked.update(section.tiles)
        else:
            self.blocked.difference_update(section.tiles)
        self.sealed = tuple(r for r in self.rings if r.boundary <= self.blocked)
        invalidate_blocked_cache()
        self.revision += 1

    def finish(self, section):
        for tile in section.tiles:
            self.clear_tree(tile)
        if not section.built:
            self.remaining -= 1
        section.built = True
        section.hp = section.max_hp
        section.worker = None
        self.gaps.difference_update(section.tiles)
        self.work.remove(section)
        self._changed(section)
        if not self.work:
            self.sim._emit_hud_message(f"Ring {section.ring} secure. All sections standing.")

    def toggle(self, gate, *, confirm=False):
        if not gate.gate or gate.hp <= 0:
            return "This gate must be standing first."
        if not gate.locked and not confirm:
            others = [g for g in self.gates if g.ring == gate.ring and g is not gate]
            if not any(g.hp and not g.locked for g in others):
                return "Last gate. Locking it may strand travelers."
        gate.locked = not gate.locked
        gate.hold = 0
        self._changed(gate)
        return ""

    def _alarm(self, section, reason, enemy):
        key = section.ring, section.side
        if key not in self.alerts or reason != "under attack":
            what = "gate" if section.gate else "wall"
            self.sim._emit_hud_message(f"{section.side} {what} {reason}!", (255, 150, 78))
            for guard in self.sim.guards:
                if guard.target is None and guard.distance_to(*center(section.tiles[0])) <= config.WALL_RESPONSE_RADIUS * T:
                    guard.target = enemy
        self.alerts[key] = (center(section.tiles[0]), self.time + config.WALL_ALARM_S)
        enemy.wall_alarm_until = self.time + config.WALL_ALARM_S

    def hit(self, section, amount, enemy):
        if not section.solid:
            return
        old = section.hp
        section.hp = max(0, old - amount)
        section.repair_at = self.time + config.WALL_REPAIR_DELAY_S
        if section not in self.work:
            self.work.insert(0, section)
        if not section.hp:
            section.lift = section.hold = 0
            self.gaps.update(section.crossings)
            self._changed(section)
        elif old * 2 >= section.max_hp > section.hp * 2:
            self.revision += 1
        reason = "under attack" if section.hp else ("breached" if section.crossings else "collapsed")
        self._alarm(section, reason, enemy)

    def begin_tick(self, dt):
        from game.entities.wall_builder import staff_work
        self.time += dt
        if self.alerts:
            self.alerts = {k: v for k, v in self.alerts.items() if v[1] > self.time}
        if self.work and self.time >= self._staff_at:
            staff_work(self)
            self._staff_at = self.time + 1
        self._positions.clear()
        self._collectors = []
        near, hostile, occupied = set(), set(), set()
        for key, unit in unit_roster(self.sim):
            if not exposed_surface(unit):
                continue
            tile = self.sim.world.world_to_grid(unit.x, unit.y)
            if tile not in self.vicinity:
                continue
            enemy = key.startswith("enemy:")
            entry = (unit, tile, unit.x, unit.y, enemy)
            if key.startswith("tax_collector"):
                self._collectors.append(entry)
            else:
                self._positions.append(entry)
            occupied.add(tile)
            (hostile if enemy else near).add(tile)
        self.occupied = occupied
        for gate in self.gates:
            if not gate.hp:
                continue
            doorway = gate.tiles
            approaching = [(i, j) for x, y in doorway for i in range(x - 1, x + 2)
                           for j in range(y - 1, y + 2)]
            if not gate.locked and any(t in near for t in approaching) and (
                    gate.lift == 1 or not any(t in hostile for t in approaching)):
                gate.hold = config.WALL_GATE_HOLD_S
            else:
                gate.hold = max(0., gate.hold - dt)
            if gate.hold or any(t in occupied for t in doorway):
                gate.lift = min(1., gate.lift + dt / config.WALL_GATE_TRAVEL_S)
            elif gate.lift:
                gate.lift = max(0., gate.lift - dt / config.WALL_GATE_TRAVEL_S)
                if gate.locked and not gate.lift:
                    self._changed(gate)

    def check_collector(self):
        if self._collectors:
            self.check_crossings(self._collectors)

    def check_crossings(self, entries=None):
        """Enforce the physical grille on direct, cached and separation steps.

        Automatic gates remain routable while the grille travels. A rejected
        step keeps the approach waypoint, so the traveler waits for passage.
        """
        for unit, old, x, y, enemy in (self._positions if entries is None else entries):
            if not exposed_surface(unit):
                continue
            tile = self.sim.world.world_to_grid(unit.x, unit.y)
            if tile == old:
                continue
            section = self.by_tile.get(tile)
            if section and (section.solid or (section.locked and section.hp and old not in section.tiles)):
                unit.x, unit.y = x, y
                if section.locked or not section.gate:
                    unit.path = []
                continue
            if enemy and section and section.gate and section.hp and old not in section.tiles:
                self._alarm(section, "crossed by an enemy", unit)

    def barrier(self, attacker, target):
        """First solid wall on the shot or approach, including corner contacts."""
        if getattr(attacker, "layer", 0) or not self.rings:
            return None
        x, y = attacker.x / T, attacker.y / T
        u = target.x / T if hasattr(target, "x") else target.center_x / T
        v = target.y / T if hasattr(target, "y") else target.center_y / T
        i, j, gx, gy = int(x), int(y), int(u), int(v)
        sx, sy = (1 if u > x else -1), (1 if v > y else -1)
        dx = 1 / abs(u - x) if x != u else float("inf")
        dy = 1 / abs(v - y) if y != v else float("inf")
        tx = abs(i + (sx > 0) - x) * dx if x != u else dx
        ty = abs(j + (sy > 0) - y) * dy if y != v else dy
        # No need to trace distant cross-map goals. The approach is checked
        # again each tick, before a near-wall swing or a ranged shot.
        for _ in range(20):
            if i == gx and j == gy:
                break
            if abs(tx - ty) < 1e-10:
                for n in ((i + sx, j), (i, j + sy)):
                    s = self.by_tile.get(n)
                    if s and s.solid:
                        return s
            if tx < ty:
                i, tx = i + sx, tx + dx
            else:
                j, ty = j + sy, ty + dy
            s = self.by_tile.get((i, j))
            if s and s.solid:
                return s
        return None

    def _passage_goal(self, enemy, ring, limit):
        """Aim beyond a passable hole, never at the rubble underfoot."""
        from game.systems.pathfinding import blocked_tiles_for

        openings = [t for t in self.gaps if self.by_tile[t].ring == ring]
        for gate in self.gates:
            if gate.ring == ring and gate.lift == 1 and not gate.locked:
                openings.extend(gate.crossings)
        if not openings:
            return None
        plan = self.rings[ring - 1]
        world = self.sim.world
        start = world.world_to_grid(enemy.x, enemy.y)
        target = enemy.target
        target_pos = (target.x, target.y) if hasattr(target, "x") else (target.center_x, target.center_y)
        entering = world.world_to_grid(*target_pos) in plan.interior
        if start not in plan.boundary and (start in plan.interior) == entering:
            return None
        blocked = blocked_tiles_for(self.sim.buildings)
        best = None
        for tile in openings:
            distance = enemy.distance_to(*center(tile))
            if distance >= limit:
                continue
            inside, outside = self.by_tile[tile].crossings[tile]
            approach, landing = (outside, inside) if entering else (inside, outside)
            if landing in blocked or not world.is_walkable(*landing):
                continue
            if start not in plan.boundary and (approach in blocked or not world.is_walkable(*approach)):
                continue
            candidate = (distance, tile, landing)
            if best is None or candidate < best:
                best = candidate
        return best[2] if best else None

    def siege(self, enemy, dt, now):
        """Attack the obstructing face, or use a nearby opening instead."""
        from game.entities.enemy import EnemyState
        from game.systems.navigation import advance_along_path_to
        section = self.barrier(enemy, enemy.target)
        if not section:
            return False
        tile = min(section.tiles, key=lambda t: enemy.distance_to(*center(t)))
        distance = enemy.distance_to(*center(tile))
        if distance > 6 * T:
            return False
        enemy._release_obstacle_route()
        # A nearby breach or raised gate is quicker than chopping through
        # intact masonry. Only consider openings on the blocking ring.
        goal = self._passage_goal(enemy, section.ring, distance + 3 * T)
        if goal is None and distance <= max(1.55 * T, enemy.attack_range):
            enemy.state = EnemyState.ATTACKING
            if enemy.attack_cooldown <= 0:
                enemy.attack_seq += 1
                enemy._queue_render_animation("attack")
                enemy.attack_cooldown = enemy.attack_cooldown_max
                self.hit(section, enemy.outgoing_attack_damage, enemy)
            return True
        if goal is None:
            from game.systems.pathfinding import blocked_tiles_for
            blocked = blocked_tiles_for(self.sim.buildings)
            goal = min((n for t in section.tiles for n in adjacent(t)
                        if n not in blocked and n not in self.by_tile and self.sim.world.is_walkable(*n)),
                       key=lambda t: (enemy.distance_to(*center(t)), t), default=None)
            if not goal:
                return False
        enemy.state = EnemyState.MOVING
        advance_along_path_to(enemy, self.sim.world, self.sim.buildings, *center(goal),
                              dt, now, validate_step=True, nonhero_profile=True)
        return True
