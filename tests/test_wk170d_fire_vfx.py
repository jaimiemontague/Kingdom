"""WK170d — procedural fire VFX contracts (headless; presentation-only)."""
from __future__ import annotations

import json
import re
import struct
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_fire_models_map_campfires_and_braziers():
    from game.graphics.ursina_fire_vfx import fire_kind_for_model

    assert fire_kind_for_model("Models/GLB format/campfire-pit.glb") == "campfire"
    assert fire_kind_for_model("Models\\GLB format\\fire-basket-graveyard.glb") == "brazier"
    assert fire_kind_for_model("Models/GLB format/barrel.glb") is None


def test_campfire_layout_is_deterministic_and_complete():
    from game.graphics import ursina_fire_vfx as fx

    a = fx.campfire_instances(1.0, 2.0, 3.0, 0.4, "camp:0", "campfire", ground_y=1.9)
    assert a == fx.campfire_instances(1.0, 2.0, 3.0, 0.4, "camp:0", "campfire", ground_y=1.9)
    kinds = [inst[6] for inst in a]
    assert kinds.count(fx.KIND_FLAME) == 3 and kinds.count(fx.KIND_EMBER) == 4
    assert fx.KIND_GLOW in kinds and fx.KIND_SMOKE in kinds
    pool = next(inst for inst in a if inst[6] == fx.KIND_POOL)
    assert pool[1] == pytest.approx(1.9), "light pool sits on the rendered ground"
    assert all(len(inst) == 8 for inst in a)
    other = fx.campfire_instances(1.0, 2.0, 3.0, 0.4, "camp:1", "campfire")
    assert [i[4] for i in other] != [i[4] for i in a], "seeds come from the stable key"
    brazier = [i[6] for i in fx.campfire_instances(0, 0, 0, 0.3, "b", "brazier")]
    assert brazier.count(fx.KIND_FLAME) == 1


def test_burning_layout_scales_with_damage_and_stays_on_the_roof():
    from game.graphics import ursina_fire_vfx as fx

    def flames(ratio):
        return [i for i in fx.burning_instances(10.0, -5.0, 3.0, 2.0, 2.0, ratio, "b1")
                if i[6] == fx.KIND_FLAME]

    light, heavy = flames(0.24), flames(0.01)
    assert len(heavy) > len(light) >= 2
    assert max(i[3] for i in heavy) > max(i[3] for i in light)
    for inst in heavy:
        assert abs(inst[0] - 10.0) <= 1.0 and abs(inst[2] + 5.0) <= 1.0
        assert inst[1] == pytest.approx(3.0 - 0.12)


def test_fire_shader_uses_presentation_clock_and_never_zero_alpha():
    from game.graphics import ursina_fire_vfx as fx

    for src in (fx.FIRE_VERTEX, fx.FIRE_FRAGMENT):
        assert "uniform float fireTime" in src
        for m in re.finditer(r"uniform\s+\w+\s+(\w+)", src):
            assert not m.group(1).startswith("p3d_Texture"), "no custom p3d_* samplers"
    # Panda's M_alpha drops alpha == 0 fragments: additive kinds must keep a tiny alpha.
    assert not re.search(r"fragColor\s*=\s*vec4\([^;]*,\s*0\.0\)\s*;", fx.FIRE_FRAGMENT)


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


def _snapshot(hp):
    world = NS(width=8, height=8, visibility=[[2] * 8 for _ in range(8)])
    dto = NS(entity_id="b7", is_constructed=True, hp=hp, max_hp=100, center_x=96.0,
             center_y=96.0, width=64.0, height=64.0)
    return NS(world=world, building_dtos=(dto,))


def test_renderer_repacks_only_when_sources_change_and_uses_render_clock(monkeypatch):
    from game.graphics import ursina_fire_vfx as fx

    monkeypatch.setattr(fx, "FIRE_VFX_ON", True)
    r = _renderer()
    frame = NS(render_time_ms=2500.0)
    r.update(_snapshot(10), frame, building_entities={}, roof_fn=lambda eid: 2.0)
    assert r.uploads == 1 and r._node.visible and r._node.count > 0
    assert r._node.inputs["fireTime"] == pytest.approx(2.5)
    first = struct.unpack_from("8f", r._data.data, 0)
    assert first[1] == pytest.approx(2.0 - 0.12, abs=1e-5), "flames anchor on the roof"
    r.update(_snapshot(10), NS(render_time_ms=2600.0), building_entities={}, roof_fn=lambda eid: 2.0)
    assert r.uploads == 1, "same sources -> no re-upload, only the clock moves"
    r.update(_snapshot(60), frame, building_entities={}, roof_fn=lambda eid: 2.0)
    # Panda's instance count 0 means "draw one singleton" — the node must HIDE instead.
    assert r._count == 0 and not r._node.visible, "repaired building stops burning"
    r.update(_snapshot(10), frame, active_layer=1, building_entities={}, roof_fn=lambda eid: 2.0)
    assert not r._node.visible, "underground camera hides surface fire"


def test_burning_flames_respect_fog_of_war(monkeypatch):
    from game.graphics import ursina_fire_vfx as fx

    monkeypatch.setattr(fx, "FIRE_VFX_ON", True)
    r = _renderer()
    snap = _snapshot(10)
    snap.world.visibility = [[1] * 8 for _ in range(8)]  # SEEN, not VISIBLE
    r.update(snap, NS(render_time_ms=0.0), building_entities={}, roof_fn=lambda eid: 2.0)
    assert not r._node.visible


def test_combat_fire_bursts_are_small_buoyant_sparks():
    from game.graphics.combat_feedback import Burst, MAX_PARTICLES
    from game.graphics.instanced_vfx_renderer import InstancedVFXRenderer, PARTICLE_STRIDE

    class Buffer:
        def __init__(self):
            self.data = bytearray(MAX_PARTICLES * PARTICLE_STRIDE)

        def modify_ram_image(self):
            return self.data

    renderer = InstancedVFXRenderer()
    renderer._particle_data = Buffer()
    renderer.feedback.bursts = [Burst(96, 96, 0, 1000, "fire", 3, 1, 6, "")]
    renderer._pack_particle_births(1.0)
    for i in range(3):
        p = struct.unpack_from("16f", renderer._particle_data.data, i * PARTICLE_STRIDE)
        size, kind, gravity = p[11], p[12], p[14]
        assert size < 0.12 and kind == 2.0 and gravity > 0.0


def test_buildings_say_where_their_fires_burn():
    from game.graphics.ursina_fire_vfx import FORGED_FIRE_SIZE
    from game.graphics.world_model_asset import read_world_model

    burning = set()
    for path in (ROOT / "assets" / "prefabs" / "buildings").glob("*.json"):
        for piece in json.loads(path.read_text(encoding="utf-8"))["pieces"]:
            model = ROOT / "assets" / "models" / piece["model"]
            if piece["model"].startswith("buildings/"):
                for spot, kind in read_world_model(model).fires:
                    assert kind in FORGED_FIRE_SIZE, (path.name, kind)
                    burning.add(path.name)
    assert {"ranger_guild_v2.json", "poi_dragon_cave_v1.json", "lair_goblin_camp_v1.json"} <= burning


def test_flames_of_a_burning_house_stand_on_its_roof():
    import numpy as np

    from game.graphics import ursina_fire_vfx as fx
    from game.graphics.world_model_asset import read_world_model

    path = "assets/models/buildings/house.glb"
    spots = fx.roof_spots(path)
    assert 2 < len(spots) <= fx.ROOF_SPOTS and len(set(spots)) == len(spots)
    points = read_world_model(ROOT / path).vertices["vertex"]
    low, high = points.min(0), points.max(0)
    for spot in spots:
        assert (low < spot).all() and (spot < high).all() and spot[1] > .4 * high[1]
    flames = [[i for i in fx.burning_instances(0, 0, 0, 2, 2, ratio, "h", spots=spots) if i[6] == fx.KIND_FLAME]
              for ratio in (.24, .02)]
    assert len(flames[0]) < len(flames[1]) and np.mean([f[3] for f in flames[0]]) < np.mean([f[3] for f in flames[1]])
    for f in flames[1]:
        assert min(np.hypot(f[0] - x, f[2] - z) for x, _, z in spots) < .4
