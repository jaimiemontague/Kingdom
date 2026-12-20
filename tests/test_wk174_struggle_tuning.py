"""WK174 struggle tuning — one test per knob, on and off.

L1 (owner-approved 2026-12-16, "the no free full heal sounds like a good idea"):
a level-up heals only the max-HP it adds (+20) instead of a full heal.
Knob: ``config.HERO_LEVEL_UP_FULL_HEAL`` (False = WK174 rule; True = the old
full heal, one-line revert). Read by ``game.entities.hero`` at import, so the
tests flip the module attribute.
"""

from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import config  # noqa: E402
import game.entities.hero as hero_mod  # noqa: E402
from game.entities.hero import Hero  # noqa: E402


def _hero(hp: int | None = None) -> Hero:
    h = Hero(0.0, 0.0, hero_class="warrior", hero_id="wk174_l1", name="Tess")
    if hp is not None:
        h.hp = hp
    return h


# ---------------------------------------------------------------- L1


def test_l1_shipped_default_is_no_full_heal() -> None:
    assert config.HERO_LEVEL_UP_FULL_HEAL is False
    assert hero_mod.HERO_LEVEL_UP_FULL_HEAL is False


def test_l1_off_level_up_heals_only_the_added_hp(monkeypatch) -> None:
    monkeypatch.setattr(hero_mod, "HERO_LEVEL_UP_FULL_HEAL", False)
    h = _hero(hp=25)
    max_before = h.max_hp
    h.level_up()
    assert h.level == 2
    assert h.max_hp == max_before + 20  # per-level HP gain unchanged
    assert h.hp == 25 + 20  # only the added HP, not a full heal
    assert h.hp < h.max_hp


def test_l1_off_full_hp_hero_stays_full(monkeypatch) -> None:
    monkeypatch.setattr(hero_mod, "HERO_LEVEL_UP_FULL_HEAL", False)
    h = _hero()
    assert h.hp == h.max_hp
    h.level_up()
    assert h.hp == h.max_hp  # +20 of +20: a healthy hero is unaffected


def test_l1_off_missing_hp_carries_over_and_never_exceeds_max(monkeypatch) -> None:
    monkeypatch.setattr(hero_mod, "HERO_LEVEL_UP_FULL_HEAL", False)
    h = _hero()
    h.hp = h.max_hp - 5
    h.level_up()
    assert h.hp == h.max_hp - 5  # the 5 missing HP stay missing
    h.hp = h.max_hp + 50  # defensive: an over-max hp is clamped, never raised
    h.level_up()
    assert h.hp == h.max_hp


def test_l1_off_multi_level_add_xp(monkeypatch) -> None:
    monkeypatch.setattr(hero_mod, "HERO_LEVEL_UP_FULL_HEAL", False)
    h = _hero(hp=10)
    need = h.xp_to_level + int(h.xp_to_level * 1.5)  # exactly two level-ups
    h.add_xp(need)
    assert h.level == 3
    assert h.hp == 10 + 40
    assert h.max_hp == config.HERO_BASE_HP + 40


def test_l1_on_restores_old_full_heal(monkeypatch) -> None:
    monkeypatch.setattr(hero_mod, "HERO_LEVEL_UP_FULL_HEAL", True)
    h = _hero(hp=25)
    h.level_up()
    assert h.hp == h.max_hp


# ---------------------------------------------------------------- L3
#
# War-party raiders hit HEROES harder as the session goes on. Knob:
# config.LAIR_RAID_HERO_HIT_RAMP_PER_MIN_BY_DIFFICULTY (0.0 = off, exactly no
# effect), LAIR_RAID_HERO_HIT_RAMP_START_SECONDS, LAIR_RAID_HERO_HIT_RAMP_MAX_MULT.
# The multiplier is stamped on the raider at release (LairSystem) and applied
# in Enemy.do_attack to hero targets only, before the hero's defense.

from types import SimpleNamespace  # noqa: E402

import game.systems.lairs as lairs_mod  # noqa: E402
from game.entities.enemy import Enemy  # noqa: E402


def _hit_target(**attrs):
    rec = {"hits": []}
    target = SimpleNamespace(is_alive=True, x=0.0, y=0.0, hp=500, **attrs)

    def _take_damage(amount: int, *a, **k) -> bool:
        rec["hits"].append(int(amount))
        return False

    target.take_damage = _take_damage
    return target, rec


def _swing(enemy: Enemy, target) -> None:
    enemy.target = target
    enemy.attack_cooldown = 0
    enemy.do_attack()


def test_l3_off_rate_returns_exactly_one(monkeypatch) -> None:
    monkeypatch.setitem(lairs_mod.LAIR_RAID_HERO_HIT_RAMP_PER_MIN_BY_DIFFICULTY, "normal", 0.0)
    for t in (0.0, 300.0, 900.0, 3600.0):
        assert lairs_mod.raid_hero_hit_mult("normal", t) == 1.0


def test_l3_on_ramp_shape(monkeypatch) -> None:
    monkeypatch.setitem(lairs_mod.LAIR_RAID_HERO_HIT_RAMP_PER_MIN_BY_DIFFICULTY, "normal", 0.12)
    monkeypatch.setattr(lairs_mod, "LAIR_RAID_HERO_HIT_RAMP_START_SECONDS", 240.0)
    monkeypatch.setattr(lairs_mod, "LAIR_RAID_HERO_HIT_RAMP_MAX_MULT", 2.5)
    assert lairs_mod.raid_hero_hit_mult("normal", 0.0) == 1.0
    assert lairs_mod.raid_hero_hit_mult("normal", 240.0) == 1.0
    assert abs(lairs_mod.raid_hero_hit_mult("normal", 300.0) - 1.12) < 1e-9
    assert abs(lairs_mod.raid_hero_hit_mult("normal", 840.0) - 2.2) < 1e-9
    assert lairs_mod.raid_hero_hit_mult("normal", 3600.0) == 2.5  # capped


def test_l3_raider_hits_hero_harder_buildings_and_others_unchanged() -> None:
    raider = Enemy(0, 0, enemy_type="skeleton")
    base = raider.outgoing_attack_damage
    raider.raid_hero_hit_mult = 2.0

    hero, hero_rec = _hit_target(hero_id="h1", hero_class="warrior", is_inside_building=False)
    _swing(raider, hero)
    assert hero_rec["hits"] == [base * 2]

    other, other_rec = _hit_target()  # a peasant/guard-like target: not a hero
    _swing(raider, other)
    assert other_rec["hits"] == [base]


def test_l3_unstamped_enemy_is_unchanged() -> None:
    plain = Enemy(0, 0, enemy_type="skeleton")
    base = plain.outgoing_attack_damage
    hero, rec = _hit_target(hero_id="h2", hero_class="ranger", is_inside_building=False)
    _swing(plain, hero)
    assert rec["hits"] == [base]


def test_l3_mult_one_is_a_no_op() -> None:
    raider = Enemy(0, 0, enemy_type="bandit")
    base = raider.outgoing_attack_damage
    raider.raid_hero_hit_mult = 1.0
    hero, rec = _hit_target(hero_id="h3", hero_class="cleric", is_inside_building=False)
    _swing(raider, hero)
    assert rec["hits"] == [base]


def test_l3_easy_and_hard_stay_off() -> None:
    rates = config.LAIR_RAID_HERO_HIT_RAMP_PER_MIN_BY_DIFFICULTY
    assert rates["easy"] == 0.0
    assert rates["hard"] == 0.0


def test_l3_shipped_normal_ramp() -> None:
    assert config.LAIR_RAID_HERO_HIT_RAMP_PER_MIN_BY_DIFFICULTY["normal"] == 0.12
    assert config.LAIR_RAID_HERO_HIT_RAMP_START_SECONDS == 240.0
    assert config.LAIR_RAID_HERO_HIT_RAMP_MAX_MULT == 2.0
    assert lairs_mod.raid_hero_hit_mult("normal", 239.0) == 1.0
    assert abs(lairs_mod.raid_hero_hit_mult("normal", 540.0) - 1.6) < 1e-9
    assert lairs_mod.raid_hero_hit_mult("normal", 1200.0) == 2.0
    assert lairs_mod.raid_hero_hit_mult("easy", 1200.0) == 1.0
    assert lairs_mod.raid_hero_hit_mult("hard", 1200.0) == 1.0


# ---------------------------------------------------------------- L2
#
# Economy (config-only): HERO_HIRE_COST 100 -> 300, STARTING_GOLD 2100 -> 6300
# (21 hires, as before), NEUTRAL_TAX_PER_MINUTE house/farm halved (food stand unchanged),
# MARKETPLACE_PASSIVE_TAX_* halved (wk181 raised the market again; its band is
# no longer pinned here, only its wiring).

import game.systems.economy as econ_mod  # noqa: E402
import game.entities.buildings.economic as economic_mod  # noqa: E402
from game.entities.neutral_buildings import House, Farm, FoodStand  # noqa: E402


def test_l2_shipped_economy_values() -> None:
    assert config.HERO_HIRE_COST == 300
    assert config.STARTING_GOLD == 6300
    assert config.STARTING_GOLD == 21 * config.HERO_HIRE_COST  # same 21 hires as 2100 @ 100
    # fills both starting guilds and keeps 5 hires in reserve for the warband
    assert config.STARTING_GOLD - config.GUILD_MAX_HEROES * 2 * config.HERO_HIRE_COST == 5 * config.HERO_HIRE_COST


def test_l2_hire_charges_the_configured_cost() -> None:
    econ = econ_mod.EconomySystem()
    assert econ.player_gold == config.STARTING_GOLD
    econ.player_gold = config.HERO_HIRE_COST - 1
    assert econ.can_afford_hero() is False
    assert econ.hire_hero() is False
    econ.player_gold = config.HERO_HIRE_COST
    assert econ.hire_hero() is True
    assert econ.player_gold == 0


def test_l2_revert_values_restore_old_economy(monkeypatch) -> None:
    monkeypatch.setattr(econ_mod, "HERO_HIRE_COST", 100)
    monkeypatch.setattr(econ_mod, "STARTING_GOLD", 2100)
    econ = econ_mod.EconomySystem()
    assert econ.player_gold == 2100
    for _ in range(21):
        assert econ.hire_hero() is True
    assert econ.player_gold == 0


def test_l2_town_income_follows_the_knob(monkeypatch) -> None:
    batch = config.NEUTRAL_TAX_BATCH_GOLD
    for key, cls in (("house", House), ("farm", Farm), ("food_stand", FoodStand)):
        building = cls(0, 0)
        assert building.tax_per_minute == config.NEUTRAL_TAX_PER_MINUTE[key] > 0
        monkeypatch.setitem(config.NEUTRAL_TAX_PER_MINUTE, key, 1.5 * batch)
        building = cls(0, 0)
        building.update(60.0)
        assert building.stored_tax_gold == batch
        building.update(60.0)
        assert building.stored_tax_gold == 3 * batch  # Half-batches carry over.


def test_l2_marketplace_passive_band_follows_the_knob() -> None:
    assert economic_mod.MARKETPLACE_PASSIVE_TAX_MIN == config.MARKETPLACE_PASSIVE_TAX_MIN
    assert economic_mod.MARKETPLACE_PASSIVE_TAX_MAX == config.MARKETPLACE_PASSIVE_TAX_MAX
    assert economic_mod.MARKETPLACE_PASSIVE_TAX_INTERVAL_MS == config.MARKETPLACE_PASSIVE_TAX_INTERVAL_MS
    assert 0 < config.MARKETPLACE_PASSIVE_TAX_MIN <= config.MARKETPLACE_PASSIVE_TAX_MAX
