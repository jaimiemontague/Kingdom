"""Rehouse displaced guild members without hiring, teleporting or changing jobs."""

from __future__ import annotations

from game.entities.hero import HeroState


def _change_home(hero, home):
    if hero.home_building is home:
        return
    hero.home_building = home
    hero.needs_inn_check_in = (
        home is not None and home.building_type == "inn" and hero.inside_building is not home
    )
    # A going_home arrival looks up the CURRENT home. Do not let the old
    # waypoint move someone across the map when their destination changes.
    target = getattr(hero, "target", None)
    if isinstance(target, dict) and target.get("type") == "going_home":
        hero.target = None
        hero.target_position = None
        hero._ai_exterior_route = None
        if hero.state == HeroState.MOVING:
            hero.state = HeroState.IDLE


def homes_destroyed(sim, destroyed):
    """Process a whole batch in hire order, after exits and footprint removal."""
    for hero in sim.heroes:
        home = getattr(hero, "home_building", None)
        if home is None or home not in destroyed:
            continue
        _change_home(hero, None)
        if getattr(hero, "is_alive", False) and hasattr(home, "can_hire"):
            hero.displaced_from = home.building_type
            sim.displaced_heroes.append(hero)
    rehouse_heroes(sim)


def rehouse_heroes(sim):
    """Oldest losses first. A worksite holds a slot but cannot provide shelter."""
    queue = getattr(sim, "displaced_heroes", None)
    if not queue:
        return

    guilds = {}
    inns = {}
    for building in sim.buildings:
        if building.hp <= 0:
            continue
        if hasattr(building, "can_hire"):
            guilds.setdefault(building.building_type, []).append(building)
        elif building.building_type == "inn" and building.is_constructed:
            inns[building] = building.max_occupants - len(building.occupants)

    waiting = []
    for hero in queue:
        reserved = hero.reserved_guild
        if not hero.is_alive:
            if reserved is not None:
                reserved.on_hero_death()
                hero.reserved_guild = None
            continue
        choices = guilds.get(hero.displaced_from, ())
        if reserved is not None and reserved not in choices:
            hero.reserved_guild = reserved = None
        ready = reserved if reserved and reserved.is_constructed else next(
            (b for b in choices if b.is_constructed and b.can_hire()), None
        )
        if ready is not None:
            if ready is not reserved:
                if reserved is not None:
                    reserved.release_slot()
                ready.hire_hero()
            hero.reserved_guild = None
            hero.displaced_from = None
            _change_home(hero, ready)
            continue
        if reserved is None:
            site = next((b for b in choices if b.can_hire()), None)
            if site is not None:
                site.hire_hero()
                hero.reserved_guild = site
        # A guest already here can keep their own bed even when the inn is full.
        if hero.home_building is None and hero.inside_building in inns:
            _change_home(hero, hero.inside_building)
        if hero.home_building in inns and hero not in hero.home_building.occupants:
            inns[hero.home_building] -= 1
        waiting.append(hero)

    # Retain existing lodgers before offering free beds to the rest of the queue.
    for hero in waiting:
        if hero.home_building is None:
            inn = min((b for b, beds in inns.items() if beds > 0 and not b.is_under_attack),
                      key=lambda b: hero.distance_to(b.center_x, b.center_y), default=None)
            if inn is not None:
                _change_home(hero, inn)
                inns[inn] -= 1
    sim.displaced_heroes = waiting
