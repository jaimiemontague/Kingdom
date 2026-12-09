"""Primitive combat metadata shared by deterministic damage producers."""


def combat_id(entity) -> str:
    return str(getattr(entity, "hero_id", None) or getattr(entity, "entity_id", "") or "")


def combat_position(entity) -> tuple[float, float]:
    if hasattr(entity, "building_type"):
        return float(entity.center_x), float(entity.center_y)
    return float(getattr(entity, "x", 0.0)), float(getattr(entity, "y", 0.0))


def target_kind(entity) -> str:
    if hasattr(entity, "hero_id") or hasattr(entity, "hero_class"):
        return "hero"
    if hasattr(entity, "building_type"):
        return "building"
    if hasattr(entity, "home_building"):
        return "guard"
    if hasattr(entity, "target_guild"):
        return "tax_collector"
    return "peasant"


def landed_payload(attacker, target, damage: int, hp_before: int, *,
                   attack_seq: int, time_ms: int) -> dict:
    x, y = combat_position(target)
    return {
        "type": "enemy_attack_landed", "time_ms": int(time_ms),
        "attacker_id": combat_id(attacker), "enemy_type": str(attacker.enemy_type),
        "target_id": combat_id(target), "target_kind": target_kind(target),
        "attack_seq": int(attack_seq), "damage": int(damage),
        "applied_damage": max(0, int(hp_before) - max(0, int(getattr(target, "hp", hp_before)))),
        "x": x, "y": y, "from_x": float(attacker.x), "from_y": float(attacker.y),
        "is_ranged": bool(getattr(attacker, "is_ranged_attacker", False)),
        "layer": int(getattr(target, "layer", 0)),
    }
