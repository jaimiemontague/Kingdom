"""Layer legality for default-AI live combat targets."""

from game.entities.hero import HeroState


def same_layer(hero, target) -> bool:
    """Legacy live entities without layer metadata belong to the surface."""
    return int(getattr(hero, "layer", 0)) == int(getattr(target, "layer", 0))


def release_cross_layer_target(hero) -> bool:
    """Release only a live combat object's invalid pursuit after a layer change.

    Destination dictionaries (including portal/exit tasks) and unrelated timers
    are untouched. Encounter snapshots have no authoritative layer and are not
    live combat objects; their consumers must resolve them through the AI view.
    """
    target = getattr(hero, "target", None)
    if not (hasattr(target, "enemy_type") or getattr(target, "is_lair", False)):
        return False
    if same_layer(hero, target):
        return False
    hero.target = None
    hero.target_position = None
    hero._target_commit_until_ms = 0
    if hero.state in (HeroState.MOVING, HeroState.FIGHTING):
        hero.state = HeroState.IDLE
    return True
