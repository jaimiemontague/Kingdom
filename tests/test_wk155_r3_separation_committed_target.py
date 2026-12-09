"""WK155 R3 committed-combat-target primitive + additive DTO projection (D1).

The per-unit authoritative fact (id + xy) exists ONLY on actual combat
commitment: a locked authoritative windup, or a valid committed combat target
(committed attack state + live combat unit). A building-goal ``target_x`` is
never a combat target; renderers fall back to bounded landed-only evidence.
"""
from types import SimpleNamespace

import pytest

from game.sim.contracts import CommittedCombatTarget, committed_combat_target
from game.sim.render_dto import unit_dto_from


def _unit(key, x=50.0, y=60.0, state="MOVING", id_field="hero_id", **kwargs):
    data = {
        id_field: key, "x": float(x), "y": float(y), "is_alive": True, "layer": 0,
        "is_inside_building": False, "is_inside_castle": False, "is_captured": False,
        "state": SimpleNamespace(name=state), "target": None,
    }
    data.update(kwargs)
    return SimpleNamespace(**data)


def _building(key="lair-1", x=96.0, y=96.0):
    return SimpleNamespace(entity_id=key, building_type="lair", x=x, y=y,
                           center_x=x, center_y=y, hp=50, is_alive=True, layer=0)


def test_locked_windup_fact_uses_locked_xy_and_windup_target_id():
    hero = _unit("h1", x=200.0, y=210.0)
    enemy = _unit("e1", id_field="entity_id", state="ATTACKING",
                  attack_windup_seq=3, attack_windup_target_x=200.0,
                  attack_windup_target_y=210.0, _windup_target=hero,
                  target=hero, enemy_type="goblin")
    fact = committed_combat_target(enemy)
    assert fact == CommittedCombatTarget("h1", 200.0, 210.0)
    # The locked xy stays authoritative even after the live target moves.
    hero.x = 999.0
    assert committed_combat_target(enemy).x == 200.0


def test_locked_windup_against_a_building_is_a_committed_strike():
    lair = _building()
    enemy = _unit("e1", id_field="entity_id", state="ATTACKING",
                  attack_windup_seq=2, attack_windup_target_x=96.0,
                  attack_windup_target_y=96.0, _windup_target=lair,
                  target=lair, enemy_type="goblin")
    assert committed_combat_target(enemy) == CommittedCombatTarget("lair-1", 96.0, 96.0)


def test_fighting_hero_with_live_enemy_target_commits():
    enemy = _unit("e9", id_field="entity_id", x=120.0, y=130.0, enemy_type="goblin")
    hero = _unit("h1", state="FIGHTING", target=enemy)
    assert committed_combat_target(hero) == CommittedCombatTarget("e9", 120.0, 130.0)


def test_attacking_guard_with_live_enemy_target_commits():
    enemy = _unit("e2", id_field="entity_id", x=70.0, y=71.0, enemy_type="goblin")
    guard = _unit("g1", id_field="entity_id", state="ATTACKING", target=enemy)
    assert committed_combat_target(guard) == CommittedCombatTarget("e2", 70.0, 71.0)


@pytest.mark.parametrize("case", [
    "building_goal", "position_tuple", "not_committed_state", "dead_target",
    "captured_target", "interior_target", "cross_layer", "no_stable_id",
    "dead_self",
])
def test_no_commitment_cases_return_none(case):
    enemy = _unit("e1", id_field="entity_id", x=10.0, y=10.0, enemy_type="goblin")
    hero = _unit("h1", state="FIGHTING", target=enemy)
    if case == "building_goal":
        hero.target = _building()  # a building target_x is NEVER a combat target
    elif case == "position_tuple":
        hero.target = (10.0, 10.0)
    elif case == "not_committed_state":
        hero.state = SimpleNamespace(name="MOVING")  # pursuit is not commitment
    elif case == "dead_target":
        enemy.is_alive = False
    elif case == "captured_target":
        enemy.is_captured = True
    elif case == "interior_target":
        enemy.is_inside_building = True
    elif case == "cross_layer":
        enemy.layer = 1
    elif case == "no_stable_id":
        enemy.entity_id = None
    elif case == "dead_self":
        hero.is_alive = False
    assert committed_combat_target(hero) is None


def test_windup_without_retained_target_identity_falls_back_conservatively():
    # A pending seq without the retained windup target never fabricates an id.
    enemy = _unit("e1", id_field="entity_id", state="MOVING",
                  attack_windup_seq=5, attack_windup_target_x=10.0,
                  attack_windup_target_y=11.0, _windup_target=None,
                  enemy_type="goblin")
    assert committed_combat_target(enemy) is None


def test_dto_projects_the_fact_additively_and_building_goal_stays_excluded():
    enemy = _unit("e9", id_field="entity_id", x=120.0, y=130.0, enemy_type="goblin")
    hero = _unit("h1", state="FIGHTING", target=enemy)
    dto = unit_dto_from(hero, "hero")
    assert (dto.committed_target_id, dto.committed_target_x, dto.committed_target_y) \
        == ("e9", 120.0, 130.0)
    # Building-goal flattening keeps the EXISTING target_x metadata, while the
    # committed-target projection stays empty (no inferred strike).
    hero.target = _building(x=400.0)
    dto = unit_dto_from(hero, "hero")
    assert dto.target_x == 400.0
    assert dto.committed_target_id is None
    assert dto.committed_target_x is None and dto.committed_target_y is None
    # No commitment at all -> the additive defaults stay None.
    idle = _unit("h2", state="IDLE")
    dto = unit_dto_from(idle, "hero")
    assert (dto.committed_target_id, dto.committed_target_x, dto.committed_target_y) \
        == (None, None, None)
