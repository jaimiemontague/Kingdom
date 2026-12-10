"""WK158 W6 — prefab integration flip tests (Agent 15's content, Agent 09 wiring).

Covers: all five typed lair mappings + unknown-lair fallback, guild _v2
identity variants, deterministic graphics-local house pick (incl. stage-ladder
sharing), legacy knob-off behavior, and the windmill-ruin bounds fix.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest


def _lair(bts, gx=10, gy=10):
    return SimpleNamespace(is_lair=True, building_type=bts, grid_x=gx, grid_y=gy)


def _bld(bts, gx=10, gy=10):
    return SimpleNamespace(is_lair=False, building_type=bts, grid_x=gx, grid_y=gy)


@pytest.fixture(autouse=True)
def _variants_on(monkeypatch):
    from game.graphics import ursina_prefabs as up

    monkeypatch.delenv("KINGDOM_URSINA_PREFAB_TEST", raising=False)
    monkeypatch.setattr(up, "_ENV_PREFAB_VARIANTS_ON", True)
    yield


@pytest.mark.parametrize("bts,expected", [
    ("goblin_camp", "lair_goblin_camp_v1.json"),
    ("wolf_den", "lair_wolf_den_v1.json"),
    ("skeleton_crypt", "lair_skeleton_crypt_v1.json"),
    ("spider_nest", "lair_spider_nest_v1.json"),
    ("bandit_camp", "lair_bandit_camp_v1.json"),
])
def test_all_five_lair_types_resolve_their_authored_prefabs(bts, expected):
    from game.graphics.ursina_prefabs import _resolve_prefab_path

    path = _resolve_prefab_path(bts, _lair(bts))
    assert path is not None and path.is_file()
    assert path.name == expected


def test_unknown_lair_type_falls_back_to_generic_lair_v1():
    from game.graphics.ursina_prefabs import _resolve_prefab_path

    path = _resolve_prefab_path("future_dragon_roost", _lair("future_dragon_roost"))
    assert path is not None and path.name == "lair_v1.json"


@pytest.mark.parametrize("bts", ["warrior_guild", "rogue_guild", "ranger_guild", "wizard_guild"])
def test_guilds_resolve_v2_identity_variants(bts):
    from game.graphics.ursina_prefabs import _resolve_prefab_path

    path = _resolve_prefab_path(bts, _bld(bts))
    assert path is not None and path.is_file()
    assert path.name == f"{bts}_v2.json"


def test_house_pick_is_deterministic_graphics_local_and_covers_all_variants():
    from game.graphics import ursina_prefabs as up

    seen: set[str] = set()
    for gx in range(0, 40):
        for gy in range(0, 10):
            a = up._resolve_prefab_path("house", _bld("house", gx, gy))
            b = up._resolve_prefab_path("house", _bld("house", gx, gy))
            assert a == b, "same grid pos must always pick the same variant"
            assert a is not None and a.is_file()
            assert a.name in up._PREFAB_HOUSE_VARIANTS
            seen.add(a.name)
    assert seen == set(up._PREFAB_HOUSE_VARIANTS), "all three variants appear"
    # graphics-local hash — pure function of grid pos, no random module state
    import random

    state = random.getstate()
    up._resolve_prefab_path("house", _bld("house", 7, 7))
    assert random.getstate() == state, "house pick must never touch global RNG"


def test_house_variants_share_the_base_construction_stage_ladder():
    from pathlib import Path

    from game.graphics.ursina_prefabs import (
        _PREFAB_BUILDINGS_DIR,
        _stage_prefab_path_candidates,
    )

    for variant in ("peasant_house_small_b_v1.json", "peasant_house_small_c_v1.json"):
        cands = _stage_prefab_path_candidates(_PREFAB_BUILDINGS_DIR / variant, "20")
        hit = next((c for c in cands if c.is_file()), None)
        assert hit is not None, f"{variant} must resolve a build_20 stage"
        assert hit.name == "peasant_house_small_build_20_v1.json"


def test_knob_off_restores_legacy_mapping(monkeypatch):
    from game.graphics import ursina_prefabs as up

    monkeypatch.setattr(up, "_ENV_PREFAB_VARIANTS_ON", False)
    assert up._resolve_prefab_path("goblin_camp", _lair("goblin_camp")).name == "lair_v1.json"
    assert up._resolve_prefab_path("warrior_guild", _bld("warrior_guild")).name == "warrior_guild_v1.json"
    assert up._resolve_prefab_path("house", _bld("house", 3, 9)).name == "peasant_house_small_v1.json"


def test_windmill_ruin_bounds_are_clean_after_wk158_transform_fix():
    """The WK150-class worst offender (1.19-tile overhang, 1.39u sunk) must
    stay fixed: run Agent 15's bounds validator on the prefab."""
    import subprocess
    import sys
    from pathlib import Path

    repo = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, str(repo / "tools" / "validate_prefab_bounds.py"),
         "--prefab", "poi_windmill_ruin_v1", "--strict"],
        capture_output=True, text=True, cwd=str(repo), timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
