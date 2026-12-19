"""WK148 ranger-rest stability and global hostile-damage regressions.

The ranger test exercises the exact chipped-but-safe guild contract that caused
the player-visible flicker.  The monster matrix preserves pre-WK148, WK148, and
WK149 values at every difficulty, then proves the current 7/5 total scale is
applied once at delivery rather than stacking on WK148's 6/5 result.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from ai.basic_ai import BasicAI
from config import (
    GUARDHOUSE_ARROW_DAMAGE,
    HERO_BASE_ATTACK,
    MONSTER_DAMAGE_SCALE_DENOMINATOR,
    MONSTER_DAMAGE_SCALE_NUMERATOR,
)
from game.content.elite_affixes import apply_elite_affixes
from game.entities.buildings.defensive import Guardhouse
from game.entities.buildings.guilds import RangerGuild
from game.entities.enemy import (
    ENEMY_STATS,
    Bandit,
    BanditLord,
    DemonOverlord,
    Dragon,
    Goblin,
    GoblinWarchief,
    Skeleton,
    SkeletonArcher,
    Spider,
    Wolf,
    Zombie,
    scale_monster_damage,
)
from game.entities.guard import Guard
from game.entities.hero import Hero, HeroState
from game.events import GameEventType
from game.systems.combat import CombatSystem
from game.systems.difficulty import DifficultyLevel, DifficultySystem


class _DamageTarget:
    """Minimal live target that records raw damage delivered by an attacker."""

    def __init__(self) -> None:
        self.x = 0.0
        self.y = 0.0
        self.hp = 10_000
        self.is_inside_building = False
        self.enemy_type = "damage_target"
        self.received: list[int] = []

    @property
    def is_alive(self) -> bool:
        return self.hp > 0

    def take_damage(self, amount: int) -> bool:
        delivered = int(amount)
        self.received.append(delivered)
        self.hp = max(0, self.hp - delivered)
        return self.hp <= 0


# (factory, pre-WK148 effective hit, WK148 outgoing hit, WK149 outgoing hit).
# These ten types are the complete canonical EnemyStats registry plus the
# SkeletonArcher special constructor used by spawners/lairs/waves.
_DAMAGE_MATRIX = {
    "goblin": (Goblin, {"easy": (10, 12, 14), "normal": (14, 17, 20), "hard": (18, 22, 25)}),
    "wolf": (Wolf, {"easy": (4, 5, 6), "normal": (6, 7, 8), "hard": (8, 10, 11)}),
    "skeleton": (Skeleton, {"easy": (6, 7, 8), "normal": (9, 11, 13), "hard": (12, 14, 17)}),
    "skeleton_archer": (
        SkeletonArcher,
        {"easy": (4, 5, 6), "normal": (6, 7, 8), "hard": (8, 10, 11)},
    ),
    "spider": (Spider, {"easy": (3, 4, 4), "normal": (4, 5, 6), "hard": (5, 6, 7)}),
    "bandit": (Bandit, {"easy": (6, 7, 8), "normal": (9, 11, 13), "hard": (12, 14, 17)}),
    # wk178 graveyard undead (attack 10).
    "zombie": (Zombie, {"easy": (7, 8, 10), "normal": (10, 12, 14), "hard": (13, 16, 18)}),
    "goblin_warchief": (
        GoblinWarchief,
        {"easy": (15, 18, 21), "normal": (21, 25, 29), "hard": (27, 32, 38)},
    ),
    "bandit_lord": (
        BanditLord,
        {"easy": (14, 17, 20), "normal": (20, 24, 28), "hard": (26, 31, 36)},
    ),
    "demon_overlord": (
        DemonOverlord,
        {"easy": (21, 25, 29), "normal": (30, 36, 42), "hard": (39, 47, 55)},
    ),
    "dragon": (Dragon, {"easy": (27, 32, 38), "normal": (39, 47, 55), "hard": (51, 61, 71)}),
}


def _difficulty_cases():
    for enemy_type, (factory, by_level) in _DAMAGE_MATRIX.items():
        for level_name, (pre_wk148, wk148, wk149) in by_level.items():
            yield pytest.param(
                enemy_type,
                factory,
                DifficultyLevel(level_name),
                pre_wk148,
                wk148,
                wk149,
                id=f"{enemy_type}-{level_name}",
            )


def test_ranger_completes_one_rest_cycle_inside_chipped_safe_guild() -> None:
    """Persistent chip damage must not eject and re-admit a resting ranger.

    Before the WK148 AI fix, the first ``handle_resting`` call popped the hero
    out because ``guild.is_damaged`` was true.  That made this test fail before
    any healing occurred and was the source of the rapid visual oscillation.
    """

    events: list[dict] = []
    guild = RangerGuild(4, 5)
    guild.set_event_bus(SimpleNamespace(emit=events.append))
    guild.hp = guild.max_hp - 40
    guild.last_damage_time_ms = None

    ranger = Hero(guild.center_x, guild.center_y, hero_class="ranger", name="WK148 Ranger")
    ranger.home_building = guild
    ranger.hp = ranger.max_hp - 12
    ranger.damage_since_left_home = 12
    initial_hp = ranger.hp

    assert guild.is_damaged is True
    assert guild.is_under_attack is False
    assert ranger.start_resting_at_building(guild) is True

    ai = BasicAI(llm_brain=None)
    ai.handle_resting(ranger, 1.0 / 60.0, SimpleNamespace())
    assert ranger.state == HeroState.RESTING
    assert ranger.is_inside_building is True
    assert ranger.inside_building is guild

    for _ in range(600):
        if ranger.state != HeroState.RESTING:
            break
        ai.handle_resting(ranger, 1.0 / 60.0, SimpleNamespace())

    assert ranger.hp == ranger.max_hp
    assert ranger.hp > initial_hp
    assert ranger.state == HeroState.IDLE
    assert ranger.is_inside_building is False
    assert ranger.inside_building is None
    assert ranger.damage_since_left_home == 0

    event_types = [event["type"] for event in events]
    assert event_types.count(GameEventType.HERO_ENTERED_BUILDING.value) == 1
    assert event_types.count(GameEventType.HERO_EXITED_BUILDING.value) == 1


def test_canonical_damage_inventory_is_exhaustive() -> None:
    registry_types = set(ENEMY_STATS)
    matrix_types = set(_DAMAGE_MATRIX)

    assert registry_types == matrix_types - {"skeleton_archer"}
    assert len(matrix_types) == 11  # wk178: + zombie
    assert {factory(0.0, 0.0).enemy_type for factory, _ in _DAMAGE_MATRIX.values()} == matrix_types


@pytest.mark.parametrize(
    "enemy_type,factory,level,pre_wk148,wk148,wk149",
    list(_difficulty_cases()),
)
def test_all_monster_damage_composes_after_difficulty_and_scales_once(
    enemy_type,
    factory,
    level: DifficultyLevel,
    pre_wk148: int,
    wk148: int,
    wk149: int,
) -> None:
    enemy = factory(0.0, 0.0)
    DifficultySystem(default_level=level).apply_to_enemy(enemy)

    assert enemy.enemy_type == enemy_type
    assert enemy.attack_power == pre_wk148
    assert enemy.effective_attack_power == pre_wk148
    assert (pre_wk148 * 6 + 2) // 5 == wk148
    assert scale_monster_damage(pre_wk148) == wk149
    assert enemy.outgoing_attack_damage == wk149
    assert scale_monster_damage(wk148) != wk149

    # Exercise the real common hit boundary.  One call with `wk149` proves
    # neither the melee/ranged class nor take_damage applies another scale.
    target = _DamageTarget()
    enemy.target = target
    enemy.do_attack()
    assert target.received == [wk149]


def test_rounding_rule_is_exact_integer_seven_fifths() -> None:
    assert MONSTER_DAMAGE_SCALE_NUMERATOR == 7
    assert MONSTER_DAMAGE_SCALE_DENOMINATOR == 5
    assert [scale_monster_damage(value) for value in range(0, 11)] == [
        0,
        1,
        3,
        4,
        6,
        7,
        8,
        10,
        11,
        13,
        14,
    ]


def test_difficulty_elite_aura_and_frenzy_modifiers_precede_final_scale() -> None:
    elite = Goblin(0.0, 0.0)
    DifficultySystem(default_level=DifficultyLevel.EASY).apply_to_enemy(elite)
    assert elite.attack_power == 10

    apply_elite_affixes(
        elite,
        ("banner_bearer", "frenzied"),
        nearby_enemies=(),
        now_ms=1_000,
        spawn_key="wk148-order",
    )
    assert elite.effective_attack_power == 12
    assert elite.outgoing_attack_damage == 17

    elite.take_damage(elite.max_hp - int(elite.max_hp * 0.4))
    assert elite.elite_frenzy_active is True
    assert elite.effective_attack_power == 16
    assert elite.outgoing_attack_damage == 22

    target = _DamageTarget()
    elite.target = target
    elite.do_attack()
    assert target.received == [22]

    aura_source = Goblin(0.0, 0.0)
    aura_ally = Goblin(1.0, 0.0)
    apply_elite_affixes(
        aura_source,
        ("banner_bearer",),
        nearby_enemies=(aura_ally,),
        now_ms=2_000,
        spawn_key="wk148-aura",
    )
    assert aura_ally.effective_attack_power == 16
    assert aura_ally.outgoing_attack_damage == 22

    aura_target = _DamageTarget()
    aura_ally.target = aura_target
    aura_ally.do_attack()
    assert aura_target.received == [22]


def test_friendly_base_stats_and_pinned_w1_hero_attack_delivery(monkeypatch) -> None:
    monkeypatch.setattr("game.sim.determinism._BASE_SEED", 11)
    hero = Hero(0.0, 0.0, hero_class="warrior", hero_id="wk148_friendly", name="WK148 Friendly")
    hero_target = _DamageTarget()
    hero.state = HeroState.FIGHTING
    hero.target = hero_target
    CombatSystem().process_combat([hero], [hero_target], [])
    assert HERO_BASE_ATTACK == 10
    # W1 intentional variance: seed11/this ID's first BLAKE2s attack is noncritical;
    # independent Decimal calculation gives 9.061043..., rounded half up to 9.
    assert hero_target.received == [9]

    guard = Guard(0.0, 0.0)
    guard_target = _DamageTarget()
    guard.target = guard_target
    guard.update(0.0, [guard_target])
    assert guard.attack_power == 8
    assert guard_target.received == [8]

    guardhouse = Guardhouse(0, 0)
    guardhouse_target = _DamageTarget()
    guardhouse_target.x = guardhouse.center_x
    guardhouse_target.y = guardhouse.center_y
    guardhouse.update(0.0, [], [guardhouse_target])
    assert GUARDHOUSE_ARROW_DAMAGE == 12
    assert guardhouse.arrow_damage == 12
    assert guardhouse_target.received == [12, 12]
