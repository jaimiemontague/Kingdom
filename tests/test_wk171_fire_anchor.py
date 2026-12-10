"""WK171 — burning-building fire anchors to the rendered structure (headless).

Sovereign playtest: "fire should appear more centered in the building structure —
on windmills/farms ... it's like the fire isn't even associated with the building".
Root cause: the burning fire sat at the SIM footprint centre at the single highest
vertex of the building entity (sail tip / tower top / the damage HP-bar quad), with
its spread sized by the sim footprint. These contracts pin the visual-bounds model.
"""
from __future__ import annotations

import struct
from types import SimpleNamespace as NS

import pytest

# Measured in-engine (tools/wk170d_visual_capture_patch.py fire_anchor scene,
# KINGDOM_WK171_FIRE_DUMP=1): farm_v2 at sim centre (112.50, -131.00).
_FARM_PIECES = [
    ((111.12, 2.11, -131.25), (113.02, 4.32, -130.99)),  # windmill (sails)
    ((111.64, 0.72, -131.00), (112.50, 1.72, -130.20)),  # wall-door
    ((111.64, 1.72, -131.00), (112.50, 2.72, -130.20)),  # tower
    ((111.64, 2.72, -131.00), (112.50, 3.72, -130.20)),  # tower
    ((111.59, 3.72, -130.65), (112.12, 4.34, -130.15)),  # roof corners x4
    ((112.02, 3.72, -130.65), (112.55, 4.34, -130.15)),
    ((112.02, 3.72, -131.05), (112.55, 4.34, -130.55)),
    ((111.59, 3.72, -131.05), (112.12, 4.34, -130.55)),
    ((112.74, 0.66, -131.77), (113.37, 1.30, -131.29)),  # wheat
    ((112.15, 0.71, -132.04), (112.79, 0.77, -131.08)),  # dirt row
    ((111.36, 0.72, -131.96), (112.30, 1.13, -131.89)),  # fence
    ((113.37, 0.66, -131.79), (113.77, 1.47, -131.41)),  # crops
    ((112.70, 0.66, -130.81), (113.16, 2.16, -130.39)),  # corn
    ((111.54, 0.72, -131.50), (111.75, 1.02, -131.30)),  # barrel
]
_FARM_SIM_CENTRE = (112.50, -131.00)
_TOWER = (111.64, 112.50, -131.00, -130.20)  # x0, x1, z0, z1 of the mill body


def test_farm_fire_centres_on_the_windmill_tower_not_the_footprint():
    from game.graphics.ursina_fire_vfx import structure_fire_anchor

    cx, seat, cz, w, d, top = structure_fire_anchor(_FARM_PIECES)
    x0, x1, z0, z1 = _TOWER
    assert x0 < cx < x1 and z0 < cz < z1, "anchor inside the mill body footprint"
    # The old anchor (sim footprint centre) sat on the tower's SE corner edge.
    assert abs(cx - (x0 + x1) / 2) < 0.1 and abs(cz - (z0 + z1) / 2) < 0.15
    assert ((cx - _FARM_SIM_CENTRE[0]) ** 2 + (cz - _FARM_SIM_CENTRE[1]) ** 2) ** 0.5 > 0.4
    assert top == pytest.approx(4.34)
    assert 2.72 < seat < 3.72, "seated in the upper tower, below the cap — not on the sail tip"
    assert w < 2.0 and d < 1.2, "spread sized by the mill body, not the 3x2 sim footprint"


def test_low_clutter_never_drags_the_anchor():
    from game.graphics.ursina_fire_vfx import structure_fire_anchor

    house = [((0.0, 0.0, 0.0), (1.0, 1.0, 1.0)), ((0.0, 1.0, 0.0), (1.0, 2.0, 1.0))]
    base = structure_fire_anchor(house)
    cluttered = house + [((3.0, 0.0, 3.0), (5.0, 0.4, 5.0)), ((-4.0, 0.0, 0.0), (-3.0, 0.6, 1.0))]
    assert structure_fire_anchor(cluttered) == pytest.approx(base)
    cx, seat, cz, w, d, top = base
    assert (cx, cz, w, d, top) == pytest.approx((0.5, 0.5, 1.0, 1.0, 2.0))
    assert 1.0 < seat < 2.0, "flames seat in the roof band"


def test_anchor_handles_empty_and_degenerate_bounds():
    from game.graphics.ursina_fire_vfx import structure_fire_anchor

    assert structure_fire_anchor([]) is None
    assert structure_fire_anchor(None) is None
    assert structure_fire_anchor([((0, 0, 0), (float("nan"), 1, 1))]) is None
    flat = structure_fire_anchor([((2.0, 1.0, 3.0), (2.0, 1.0, 3.0))])
    assert flat[:3] == pytest.approx((2.0, 1.0, 3.0))


class _P:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z


class _Piece:
    def __init__(self, lo, hi, *, billboard=False, enabled=True):
        self._b = (_P(*lo), _P(*hi))
        self.billboard = billboard
        self.enabled = enabled
        self.model = object()
        self.calls = 0

    def get_tight_bounds(self, _other):
        self.calls += 1
        return self._b


def _house_entity(pos=(0.0, 0.0, 0.0)):
    walls = _Piece((0.0, 0.0, 0.0), (1.0, 1.0, 1.0))
    roof = _Piece((0.0, 1.0, 0.0), (1.0, 2.0, 1.0))
    hp_bar = _Piece((0.43, 2.5, 0.5), (0.57, 2.55, 0.5), billboard=True)
    ent = NS(model=None, children=[walls, roof, hp_bar], _ks_hp_bar=hp_bar,
             _ks_last_position=pos, _ks_last_scale=(1.0, 1.0, 1.0), _ks_prefab_path="house.json")
    return ent, walls, roof, hp_bar


def test_piece_bounds_exclude_the_damage_hp_bar_and_overlays():
    from game.graphics.ursina_fire_vfx import entity_piece_bounds, structure_fire_anchor

    ent, _walls, _roof, hp_bar = _house_entity()
    ent.children.append(_Piece((0.0, 0.0, 0.0), (1.0, 9.0, 1.0), enabled=False))  # stashed
    bounds = entity_piece_bounds(ent)
    assert len(bounds) == 2 and hp_bar.calls == 0
    assert structure_fire_anchor(bounds)[5] == pytest.approx(2.0), "roof top, not the HP bar"


class _Buffer:
    def __init__(self, n):
        self.data = bytearray(n * 32)

    def modify_ram_image(self):
        return self.data


class _Node:
    def __init__(self):
        self.count = None
        self.visible = False
        self.inputs = {}

    def set_instance_count(self, n):
        self.count = n

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False

    def set_shader_input(self, name, value):
        self.inputs[name] = value


def _renderer():
    from game.graphics import ursina_fire_vfx as fx

    r = fx.FireVFXRenderer()
    r._initialized = True
    r._node = _Node()
    r._data = _Buffer(fx.MAX_FIRE_INSTANCES)
    return r


def _snapshot(hp, eid="b7"):
    world = NS(width=8, height=8, visibility=[[2] * 8 for _ in range(8)])
    dto = NS(entity_id=eid, is_constructed=True, hp=hp, max_hp=100, center_x=96.0,
             center_y=96.0, width=64.0, height=64.0)
    return NS(world=world, building_dtos=(dto,))


def _flames(r):
    from game.graphics import ursina_fire_vfx as fx

    out = []
    for i in range(r._count):
        inst = struct.unpack_from("8f", r._data.data, i * 32)
        if inst[6] == fx.KIND_FLAME:
            out.append(inst)
    return out


def test_renderer_seats_burning_fire_on_the_rendered_structure(monkeypatch):
    from game.graphics import ursina_fire_vfx as fx

    monkeypatch.setattr(fx, "FIRE_VFX_ON", True)
    r = _renderer()
    ent, walls, _roof, _hp = _house_entity()
    roof_calls = []
    r.update(_snapshot(10), NS(render_time_ms=0.0), building_entities={"b7": ent},
             roof_fn=lambda eid: roof_calls.append(eid) or 9.0)
    assert not roof_calls, "visual anchor replaces the legacy roof-height path"
    src = r._last_sources[0]
    assert src[0] == "burn" and src[1:4] == pytest.approx((0.5, fx.SEAT_FRAC * 2.0, 0.5), abs=1e-3)
    flames = _flames(r)
    assert flames and all(0.0 <= f[0] <= 1.0 and 0.0 <= f[2] <= 1.0 for f in flames)
    assert all(f[7] < 0.0 for f in flames), "structure flames carry the view-ray pull flag"
    # Cached: same entity + transform -> no new bounds queries, no repack.
    calls, uploads = walls.calls, r.uploads
    r.update(_snapshot(10), NS(render_time_ms=50.0), building_entities={"b7": ent}, roof_fn=None)
    assert walls.calls == calls and r.uploads == uploads
    # Moved (position dirty key changed) -> re-anchored.
    ent._ks_last_position = (5.0, 0.0, 0.0)
    r.update(_snapshot(10), NS(render_time_ms=60.0), building_entities={"b7": ent}, roof_fn=None)
    assert walls.calls == calls + 1
    # Repaired -> anchor cache released.
    r.update(_snapshot(90), NS(render_time_ms=70.0), building_entities={"b7": ent}, roof_fn=None)
    assert r._count == 0 and "b7" not in r._burn_anchor_cache


def test_legacy_layout_is_untouched_without_pull():
    from game.graphics import ursina_fire_vfx as fx

    legacy = fx.burning_instances(10.0, -5.0, 3.0, 2.0, 2.0, 0.1, "b1")
    assert all(i[7] > 0.0 for i in legacy), "no pull -> positive width / unused slots"
    pulled = fx.burning_instances(10.0, -5.0, 3.0, 2.0, 2.0, 0.1, "b1", pull=0.8)
    assert [i[:7] for i in pulled] == [i[:7] for i in legacy], "pull never moves an instance"
    for inst in pulled:
        expect = 1.0 if inst[6] == fx.KIND_GLOW else -0.8
        assert inst[7] == pytest.approx(expect)


def test_elongated_body_spreads_flames_along_its_length():
    from game.graphics import ursina_fire_vfx as fx

    flames = [i for i in fx.burning_instances(0.0, 0.0, 2.0, 4.0, 1.0, 0.01, "inn")
              if i[6] == fx.KIND_FLAME]
    assert max(abs(f[0]) for f in flames) > 2.0 * max(abs(f[2]) for f in flames)
    assert all(abs(f[0]) <= 0.3 * 4.0 + 1e-6 and abs(f[2]) <= 0.3 * 1.0 + 1e-6 for f in flames)


def test_shader_pulls_only_flagged_instances_and_keeps_campfire_width():
    from game.graphics import ursina_fire_vfx as fx

    src = fx.FIRE_VERTEX
    assert "float pull = b.w < 0.0 ? -b.w : 0.0;" in src
    assert "(b.w > 0.0 ? b.w : 0.62)" in src
    assert "normalize(-v.xyz) * pull" in src
    # Campfires / braziers keep a positive width ratio -> never pulled.
    for kind in ("campfire", "brazier"):
        assert all(i[7] > 0.0 for i in fx.campfire_instances(0, 0, 0, 0.4, "k", kind))
