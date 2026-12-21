"""Verified, interruptible multi-leg journeys. The map owns all facts and destinations."""
from __future__ import annotations

import math
from dataclasses import dataclass

import config
from config import TILE_SIZE as TILE
from game.entities.hero import HeroState
from game.sim.placement import nearest_legal_tile
from game.systems.hero_lives import remember
from game.systems.navigation import best_adjacent_tile
from game.systems.pathfinding import blocked_tiles_for


def bearing(start, end):
    dx, dy = end[0] - start[0], start[1] - end[1]
    return ("east", "northeast", "north", "northwest", "west", "southwest", "south", "southeast")[
        int(math.floor(math.atan2(dy, dx) * 4 / math.pi + 0.5)) % 8]


def center(building):
    return building.center_x, building.center_y


def slug(building):
    kind = building.building_type
    return str(getattr(kind, "value", kind))


def label(building):
    return getattr(getattr(building, "poi_def", None), "display_name", "") or (
        slug(building).removeprefix("poi_").replace("_", " ").title())


def active(building):
    return (building.hp > 0 and getattr(building, "is_constructed", True)
            and not getattr(building, "is_depleted", False))


def _world(tile):
    return ((tile[0] + .5) * TILE, (tile[1] + .5) * TILE) if tile else None


@dataclass(frozen=True)
class Lead:
    kind: str
    site: object
    anchor: tuple
    site_type: str
    direction: str
    objective: str
    key: str
    destination: tuple

    def valid(self, buildings):
        # Instance identity excludes a replacement camp even on the same tile.
        return (active(self.site) and self.key == str(self.site.entity_id) and self.site_type == slug(self.site)
                and self.anchor == center(self.site)
                and any(b is self.site for b in buildings))

    def current(self, sim):
        if not self.valid(sim.buildings):
            return False
        if self.kind == "survey":
            return any(p is self.site for p in sim.pois)
        if self.kind == "trail":
            return any(lair is self.site for lair in sim.lair_system.lairs)
        return True

    @classmethod
    def build(cls, sim, castle, site, kind):
        if not active(site) or site is castle:
            return None
        start, end = center(castle), center(site)
        direction = bearing(start, end)
        # Unseen destinations are described only as a sector. A raid needs
        # actual source evidence and a confirmed sighting before naming a camp.
        if kind == "trail":
            tracks = {"goblin_camp": "goblin", "skeleton_crypt": "skeleton", "spider_nest": "spider",
                      "bandit_camp": "bandit", "wolf_den": "wolf"}.get(slug(site), "raider")
            task = f"Trace {tracks} tracks {direction} of the castle"
        elif kind == "survey":
            task = (f"Study the {label(site)} {direction} of the castle" if site.is_discovered
                    else f"Survey the wilds {direction} of the castle")
        elif kind == "watch":
            task = f"Stand watch at the {label(site)}"
        else:
            return None
        if kind == "trail":
            # Stop within vision, well short of a blind melee charge.
            distance = max(TILE, math.dist(start, end))
            point = tuple(int((b + (a - b) * 5 * TILE / distance) // TILE) for a, b in zip(start, end))
            dest = _world(nearest_legal_tile(sim.world, blocked_tiles_for(sim.buildings), point, max_radius=3))
            if dest and not 3 * TILE <= math.dist(end, dest) <= 6 * TILE:
                dest = None
        else:
            dest = _world(best_adjacent_tile(sim.world, sim.buildings, site, *start))
        if not dest:
            return None
        return cls(kind, site, end, slug(site), direction, task, str(site.entity_id), dest)


def rally_at(sim, building, hero):
    return _world(best_adjacent_tile(sim.world, sim.buildings, building, hero.x, hero.y))


@dataclass
class Expedition:
    lead: Lead
    leader: object
    friend: object | None
    home: object
    rally: tuple
    source: str
    until: int
    phase: str = ""
    since: int = 0
    announced: str = ""
    resupply: bool = False
    finding: str = ""
    together: bool = False
    wait_since: int | None = None
    catch_up: bool = False
    tried_market: bool = False

    def members(self):
        return (self.leader, self.friend) if self.friend else (self.leader,)

    def advance(self, phase, now):
        self.phase, self.since = phase, now
        for h in self.members():
            other = self.friend if h is self.leader else self.leader
            together = " with " + other.name if other else ""
            if phase == "asking":
                line = "Awaiting your reply"
            elif phase == "supply":
                line = "Seek supplies" if h is self.leader else f"Wait for {self.leader.name}"
            elif phase == "meet":
                line = f"Meet {other.name} by the {label(self.home)}"
            elif phase == "report":
                line = f"Return to the {label(self.home)} to report"
            elif phase == "observe":
                line = "Keep watch" if self.lead.kind == "watch" else "Inspect the site"
            else:
                line = self.lead.objective + together
            if phase in ("meet", "supply", "asking"):
                line += " · " + self.lead.objective
            h.story_plan = line
            h._personal_plan = self

    def destination(self, hero):
        if self.phase in ("asking", "meet", "supply", "report"):
            return self.rally
        # The escort follows the same trail. Keep it close if it falls behind.
        if self.catch_up and self.phase == "out" and hero is self.leader:
            return (hero.x, hero.y)
        return self.lead.destination

    def bark(self):
        if self.phase == "report":
            return "Back to tell the others!"
        if self.phase == "meet":
            return f"Meet me at the {label(self.home)}, {self.friend.name}!"
        return self.lead.objective + "."

    def ready(self, now):
        self.until = now + config.STORY_TRIP_TIMEOUT_MS
        self.leader.petition = ""
        self.advance("supply" if self.resupply else ("meet" if self.friend else "out"), now)
        for hero in self.members():
            objective = self.lead.objective
            remember(hero, "intention", f"I set out to {objective[0].lower() + objective[1:]}.", now)

    def release(self, hero, now):
        from ai.hero_plans import stop_walking

        stop_walking(hero)
        hero._personal_plan = None
        hero.story_plan = hero.petition = hero.plan_reason = ""
        hero._story_rest_until = now + config.STORY_HERO_COOLDOWN_MS

    def part(self, now):
        self.release(self.friend, now)
        self.friend = None
        self.together = False
        self.catch_up = False
        self.advance("out" if self.phase == "meet" else self.phase, now)

    def _near(self, hero, destination, tiles=2.5):
        return (hero.is_alive and hero.state in (HeroState.IDLE, HeroState.MOVING)
                and not hero.is_inside_building and not getattr(hero, "layer", 0)
                and not getattr(hero, "is_captured", False) and hero.distance_to(*destination) <= tiles * TILE)

    def update(self, sim, now):
        """Return terminal reason, or keep a suspended/active plan alive."""
        h = self.leader
        if not h.is_alive or getattr(h, "is_captured", False):
            return "lost"
        if not self.lead.current(sim) or not active(self.home) or self.home not in sim.buildings:
            return "changed"
        if now >= self.until:
            return "expired"
        if self.friend and (not self.friend.is_alive or getattr(self.friend, "is_captured", False)):
            if self.phase == "asking":
                return "separated"
            self.part(now)
            if self.lead.kind == "trail":
                return "separated"
        if self.phase == "asking":
            return ""
        if self.phase == "meet":
            if all(self._near(member, self.rally, 3) for member in self.members()):
                self.together = True
                for member, other in ((h, self.friend), (self.friend, h)):
                    remember(member, "meeting", f"I set out with {other.name} from the {label(self.home)}.", now)
                self.advance("out", now)
            elif now - self.since >= 24_000:
                return "separated"
        elif self.phase == "out":
            # Wait briefly for a travelling companion, never indefinitely for
            # someone pulled away by an alarm, shopping or a different order.
            self.catch_up = False
            if self.friend and self.together:
                gap = h.distance_to(self.friend.x, self.friend.y)
                if gap <= 4 * TILE:
                    self.wait_since = None
                elif gap > 5 * TILE:
                    if self.wait_since is None:
                        self.wait_since = now
                    target = self.friend.target
                    self.catch_up = (now - self.wait_since < 3_000 and isinstance(target, dict)
                                     and target.get("hero_plan", False))
                    if now - self.wait_since >= 15_000:
                        if self.lead.kind == "trail":
                            return "separated"
                        self.part(now)
            if self._near(h, self.lead.destination, 2):
                self.advance("observe", now)
        elif self.phase == "observe":
            if not self._near(h, self.lead.destination, 2):
                self.advance("out", now)
            elif now - self.since >= (8_000 if self.lead.kind == "watch" else 1_500):
                if not self._verify(sim):
                    return "unconfirmed"
                remember(h, "observation", self.finding, now)
                if self.friend and self._near(self.friend, self.lead.destination, 4):
                    remember(self.friend, "observation", self.finding, now)
                self.advance("report", now)
        elif self.phase == "report" and (self._near(h, self.rally, 3) or (
                h.is_inside_building and h.inside_building is self.home and not h.layer)):
            return "reported"
        return ""

    def _verify(self, sim):
        lead = self.lead
        if lead.kind == "watch":
            self.finding = f"I stood watch at the {label(lead.site)}."
        else:
            if not sim._tile_currently_visible(*lead.anchor) or self.leader.distance_to(*lead.anchor) > 7 * TILE:
                return False
            if lead.kind == "survey" and not lead.site.is_discovered:
                return False
            self.finding = f"I saw the {label(lead.site)} {lead.direction} of the castle."
        return True
