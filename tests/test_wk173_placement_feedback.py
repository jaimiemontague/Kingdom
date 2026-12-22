"""wk173 3D placement-feedback lane (G1 ghost / G2 bounty marker / G3 site outline).

Headless coverage for everything that does not need a GPU:

* G1 tint decision mirrors the real click path (BuildingMenu.preview_valid ->
  castle-tier gate -> affordability) so green never lies; footprint snapping uses
  the SAME tile BuildingMenu.update_preview_world_pixels picks (ghost under the
  cursor); terrain-conforming mesh maths; per-frame contract (mesh regenerated
  only when the snapped tile changes, hidden when nothing is armed / pointer off
  the world / underground, bounty disc only while a bounty is armed).
* G2 bounty marker lifecycle with fake ursina entities: created once per bounty,
  positions/scale dirty-gated, every part (incl. the label plate) destroyed on
  claim; the label scale regression (0.15 world scale) cannot come back.
* G3 site-outline bookkeeping: player sites only, removed on completion/death,
  rebuilt only when the footprint changes.
"""
from __future__ import annotations

import math
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import config
from game.graphics import placement_feedback_math as pfm
from game.ui.building_menu import BuildingMenu


# ---------------------------------------------------------------------------
# G1 — tint decision
# ---------------------------------------------------------------------------
class TestGhostState:
    def test_blocked_spot_is_red_even_when_rich(self):
        assert pfm.placement_ghost_state(preview_valid=False, gold=10_000, cost=100) == pfm.GHOST_BLOCKED

    def test_blocked_wins_over_gate_and_gold(self):
        state = pfm.placement_ghost_state(preview_valid=False, gold=0, cost=100, gate_allowed=False)
        assert state == pfm.GHOST_BLOCKED

    def test_gate_checked_before_gold(self):
        # actions.place_building refuses the tier gate before buy_building.
        state = pfm.placement_ghost_state(preview_valid=True, gold=0, cost=100, gate_allowed=False)
        assert state == pfm.GHOST_GATED

    def test_unaffordable(self):
        assert pfm.placement_ghost_state(preview_valid=True, gold=99, cost=100) == pfm.GHOST_UNAFFORDABLE

    def test_exact_gold_is_valid(self):
        # Economy.buy_building: ``player_gold >= cost`` succeeds.
        assert pfm.placement_ghost_state(preview_valid=True, gold=100, cost=100) == pfm.GHOST_VALID

    def test_labels(self):
        assert pfm.ghost_label_text(pfm.GHOST_VALID, 150) == "$150"
        assert pfm.ghost_label_text(pfm.GHOST_BLOCKED, 150) == "Blocked"
        assert pfm.ghost_label_text(pfm.GHOST_UNAFFORDABLE, 150) == "Need $150"
        assert pfm.ghost_label_text(pfm.GHOST_GATED, 150) == "Castle tier cap"

    def test_colours_are_distinct_and_legible(self):
        g = pfm.GHOST_RGB[pfm.GHOST_VALID]
        r = pfm.GHOST_RGB[pfm.GHOST_BLOCKED]
        a = pfm.GHOST_RGB[pfm.GHOST_UNAFFORDABLE]
        assert g[1] > g[0] and g[1] > g[2], "valid must read green"
        assert r[0] > r[1] and r[0] > r[2], "blocked must read red"
        assert len({g, r, a}) == 3
        # The refusal-orange must not read as the construction-site rope yellow.
        from game.graphics import ursina_site_outline

        site = ursina_site_outline._SITE_RGB
        assert abs(a[1] - site[1]) >= 0.25


class _World:
    """Minimal world for BuildingMenu.can_place."""

    def __init__(self, buildable: bool = True):
        self.buildable = buildable
        self.width = 200
        self.height = 200

    def is_buildable(self, gx, gy, w, h):
        return self.buildable


class _Building:
    def __init__(self, gx, gy, w, h, building_type="castle"):
        self.grid_x, self.grid_y, self.size = gx, gy, (w, h)
        self.building_type = building_type
        self.is_constructed = True

    def occupies_tile(self, x, y):
        return self.grid_x <= x < self.grid_x + self.size[0] and self.grid_y <= y < self.grid_y + self.size[1]


class TestGhostUsesTheClickValidity:
    """The ghost reads BuildingMenu.preview_valid/preview_grid_pos — the exact
    values mouse.py's click path uses (get_placement)."""

    def test_snapped_tile_matches_click_tile_and_contains_pointer(self):
        menu = BuildingMenu()
        menu.select_building("marketplace")
        wx_sim, wy_sim = 10 * 32 + 7.5, 12 * 32 + 30.0  # inside tile (10, 12)
        menu.update_preview_world_pixels(wx_sim, wy_sim, _World(), [])
        assert menu.preview_grid_pos == (10, 12)
        assert menu.get_placement() == (10, 12)
        w, h = config.BUILDING_SIZES["marketplace"]
        x0, x1, z0, z1 = pfm.footprint_world_bounds(*menu.preview_grid_pos, w, h)
        px, pz = wx_sim / 32.0, -wy_sim / 32.0
        assert x0 <= px <= x1 and z1 <= pz <= z0, "pointer must be inside the ghost footprint"
        # top-left tile of the footprint is the pointer tile
        assert x0 <= px <= x0 + 1.0 and z0 - 1.0 <= pz <= z0

    def test_occupied_tile_turns_ghost_red_and_click_is_refused(self):
        menu = BuildingMenu()
        menu.select_building("marketplace")
        castle = _Building(10, 10, 3, 3)
        menu.update_preview_world_pixels(11 * 32 + 1, 11 * 32 + 1, _World(), [castle])
        assert menu.preview_valid is False
        assert menu.get_placement() is None
        state = pfm.placement_ghost_state(preview_valid=menu.preview_valid, gold=5000, cost=100)
        assert state == pfm.GHOST_BLOCKED

    def test_unbuildable_terrain_is_red(self):
        menu = BuildingMenu()
        menu.select_building("inn")
        menu.update_preview_world_pixels(40 * 32, 40 * 32, _World(buildable=False), [])
        assert pfm.placement_ghost_state(
            preview_valid=menu.preview_valid, gold=5000, cost=150
        ) == pfm.GHOST_BLOCKED

    def test_green_only_when_click_would_place(self):
        menu = BuildingMenu()
        menu.select_building("marketplace")
        menu.update_preview_world_pixels(50 * 32, 50 * 32, _World(), [])
        cost = config.BUILDING_COSTS["marketplace"]
        state = pfm.placement_ghost_state(preview_valid=menu.preview_valid, gold=cost, cost=cost)
        assert state == pfm.GHOST_VALID
        assert menu.get_placement() is not None


# ---------------------------------------------------------------------------
# G1/G3 — footprint geometry
# ---------------------------------------------------------------------------
class TestFootprintMaths:
    @pytest.mark.parametrize("w,h", [(1, 1), (2, 2), (3, 2), (3, 4)])
    def test_bounds_size_matches_tiles(self, w, h):
        x0, x1, z0, z1 = pfm.footprint_world_bounds(10, 12, w, h)
        tile_wu = config.TILE_SIZE / 32.0
        assert math.isclose(x1 - x0, w * tile_wu)
        assert math.isclose(z0 - z1, h * tile_wu)
        assert math.isclose(x0, 10 * tile_wu) and math.isclose(z0, -12 * tile_wu)

    def test_mesh_counts_and_indices(self):
        bounds = pfm.footprint_world_bounds(4, 6, 3, 2)
        verts, tris, cols = pfm.build_footprint_mesh(bounds, lambda x, z: 0.0, samples_per_unit=2)
        nv = len(verts) // 3
        assert len(verts) % 3 == 0 and len(tris) % 3 == 0
        assert len(cols) == nv * 4
        assert min(tris) >= 0 and max(tris) < nv
        # fill grid (3*2+1)*(2*2+1) + edges 2*(6+1)*2 + 2*(4+1)*2
        assert nv == 7 * 5 + 2 * 7 * 2 + 2 * 5 * 2

    def test_mesh_stays_inside_footprint_and_hugs_terrain(self):
        bounds = pfm.footprint_world_bounds(2, 3, 2, 2)
        x0, x1, z0, z1 = bounds

        def slope(x, z):
            return 0.25 * x - 0.1 * z

        verts, _tris, cols = pfm.build_footprint_mesh(bounds, slope, lift=0.04, edge=0.12)
        for i in range(0, len(verts), 3):
            x, y, z = verts[i], verts[i + 1], verts[i + 2]
            assert x0 - 1e-9 <= x <= x1 + 1e-9
            assert z1 - 1e-9 <= z <= z0 + 1e-9
            assert 0.04 - 1e-9 <= y - slope(x, z) <= 0.04 + 0.006 + 1e-9
        alphas = set(round(cols[i + 3], 3) for i in range(0, len(cols), 4))
        assert alphas == {0.3, 1.0}

    def test_max_height_over(self):
        bounds = pfm.footprint_world_bounds(0, 0, 2, 2)
        assert pfm.max_height_over(bounds, lambda x, z: x) == pytest.approx(2.0)


class TestMarkerScreenScale:
    def test_reference_fov_is_unity(self):
        assert pfm.marker_screen_scale(pfm.REFERENCE_FOV_DEG) == 1.0

    def test_zoom_in_shrinks_zoom_out_grows_clamped(self):
        assert pfm.marker_screen_scale(24.0) < 1.0
        assert pfm.marker_screen_scale(70.0) > 1.0
        assert pfm.marker_screen_scale(95.0) == 2.6
        assert pfm.marker_screen_scale(8.0) == 0.6

    def test_quantized_for_dirty_gates(self):
        assert pfm.marker_screen_scale(42.0001) == pfm.marker_screen_scale(42.0)

    def test_bad_input_is_unity(self):
        assert pfm.marker_screen_scale(None) == 1.0
        assert pfm.marker_screen_scale(0.0) == 1.0


# ---------------------------------------------------------------------------
# G3 — site outline bookkeeping
# ---------------------------------------------------------------------------
def _dto(eid="b1", *, constructed=False, neutral=False, lair=False, poi=False, hp=1.0,
         bt="marketplace", gx=5, gy=6, size=(2, 2)):
    return SimpleNamespace(entity_id=eid, is_constructed=constructed, is_neutral=neutral,
                           is_lair=lair, is_poi=poi, hp=hp, building_type=bt,
                           grid_x=gx, grid_y=gy, size=size, width=size[0] * 32, height=size[1] * 32)


class TestSiteOutlinePlan:
    def test_wanted_rules(self):
        assert pfm.site_outline_wanted(_dto())
        assert not pfm.site_outline_wanted(_dto(constructed=True))
        assert not pfm.site_outline_wanted(_dto(neutral=True)), "auto-grown neutral sites excluded"
        assert not pfm.site_outline_wanted(_dto(lair=True))
        assert not pfm.site_outline_wanted(_dto(poi=True))
        assert not pfm.site_outline_wanted(_dto(hp=0))
        assert not pfm.site_outline_wanted(_dto(bt="castle"))

    def test_lifecycle(self):
        existing: dict = {}
        build, remove = pfm.plan_site_outlines(existing, [_dto("a"), _dto("b", gx=9)])
        assert sorted(e for e, _ in build) == ["a", "b"] and remove == []
        existing = dict(build)
        # steady state: nothing to do
        assert pfm.plan_site_outlines(existing, [_dto("a"), _dto("b", gx=9)]) == ([], [])
        # b finishes construction, a stays
        build, remove = pfm.plan_site_outlines(existing, [_dto("a"), _dto("b", gx=9, constructed=True)])
        assert build == [] and remove == ["b"]
        # a vanishes (destroyed / cleaned up)
        build, remove = pfm.plan_site_outlines({"a": existing["a"]}, [])
        assert remove == ["a"]

    def test_footprint_change_rebuilds(self):
        existing = {"a": (5, 6, 2, 2)}
        build, remove = pfm.plan_site_outlines(existing, [_dto("a", gx=6)])
        assert build == [("a", (6, 6, 2, 2))] and remove == []

    def test_key_falls_back_to_pixel_size(self):
        d = _dto(size=(0, 0))
        d.width, d.height = 96, 64
        assert pfm.site_outline_key(d) == (5, 6, 3, 2)


class _FakeEnt:
    def __init__(self, *a, **k):
        self.enabled = True
        self.destroyed = False


class TestSiteOutlineSync:
    def test_sync_creates_removes_and_layer_toggles(self, monkeypatch):
        from game.graphics import ursina_site_outline as so
        import ursina

        made: list = []
        destroyed: list = []

        def _make(key):
            ent = _FakeEnt()
            ent.key = key
            made.append(ent)
            return ent

        monkeypatch.setattr(so, "_make_outline_entity", _make)
        monkeypatch.setattr(ursina, "destroy", lambda e: destroyed.append(e))
        r = SimpleNamespace(_camera_active_layer=0)
        snap = SimpleNamespace(building_dtos=(_dto("a"), _dto("n", neutral=True)))
        so.sync_construction_site_outlines(r, snap)
        so.sync_construction_site_outlines(r, snap)  # second frame: no re-creation
        assert len(made) == 1 and set(r._site_outlines) == {"a"}

        r._camera_active_layer = 1
        so.sync_construction_site_outlines(r, snap)
        assert made[0].enabled is False
        r._camera_active_layer = 0
        so.sync_construction_site_outlines(r, snap)
        assert made[0].enabled is True

        snap_done = SimpleNamespace(building_dtos=(_dto("a", constructed=True),))
        so.sync_construction_site_outlines(r, snap_done)
        assert destroyed == [made[0]] and r._site_outlines == {}


# ---------------------------------------------------------------------------
# G1 — per-frame ghost contract (fake entities; no GPU)
# ---------------------------------------------------------------------------
class _FakeMesh:
    def __init__(self):
        self.vertices = []
        self.triangles = []
        self.colors = []
        self.generated = 0

    def generate(self):
        self.generated += 1


class _FakeGhostEnt:
    def __init__(self):
        self.model = _FakeMesh()
        self.enabled = False
        self.color_writes = 0
        self._color = None

    @property
    def color(self):
        return self._color

    @color.setter
    def color(self, v):
        self._color = v
        self.color_writes += 1


class _FakeLabel:
    def __init__(self):
        self.enabled = False
        self.text = ""
        self.color = None
        self.scale = None
        self.world_position = None


def _ghost_owner(*, armed="marketplace", ptr=(320.0, 320.0), gold=2000, valid=True,
                 bounty=None, layer=0):
    menu = SimpleNamespace(selected_building=armed, preview_grid_pos=(10, 10), preview_valid=valid)
    sim = SimpleNamespace(building_gate_state=lambda bt: {"allowed": True})
    eng = SimpleNamespace(
        _ursina_viewer=True,
        _ursina_pointer_world_sim=ptr,
        building_menu=menu,
        input_handler=SimpleNamespace(pending_bounty_reward=bounty),
        economy=SimpleNamespace(player_gold=gold),
        sim=sim,
        buildings=[],
        hud=SimpleNamespace(last_bounty_probe={"eligible": True}),
    )
    return SimpleNamespace(engine=eng, _camera_active_layer=layer)


@pytest.fixture()
def fake_ghost(monkeypatch):
    from game.graphics import ursina_placement_ghost as upg

    ghost = upg.PlacementGhost()
    g_ent, lbl, disc = _FakeGhostEnt(), _FakeLabel(), _FakeGhostEnt()
    # Pre-seed the lazily-created persistent entities (what _ensure_* caches).
    ghost._ghost, ghost._label, ghost._disc = g_ent, lbl, disc
    monkeypatch.setattr(upg, "fit_label_plate", lambda _l: None)
    monkeypatch.setattr(upg, "_screen_scale", lambda: 1.0)
    return ghost, g_ent, lbl, disc


class TestGhostFrameContract:
    def test_hidden_when_nothing_armed(self, fake_ghost):
        ghost, g_ent, lbl, disc = fake_ghost
        ghost.sync(_ghost_owner(armed=None))
        assert not g_ent.enabled and not disc.enabled and ghost.last_state is None

    def test_shows_and_regenerates_mesh_only_on_tile_change(self, fake_ghost):
        ghost, g_ent, lbl, _disc = fake_ghost
        owner = _ghost_owner()
        for _ in range(5):
            ghost.sync(owner)
        assert g_ent.enabled and lbl.enabled
        assert g_ent.model.generated == 1, "mesh must not be rebuilt every frame"
        assert g_ent.color_writes == 1, "tint must only be written on state change"
        assert ghost.last_state == pfm.GHOST_VALID and lbl.text == "$100"
        owner.engine.building_menu.preview_grid_pos = (11, 10)
        ghost.sync(owner)
        assert g_ent.model.generated == 2

    def test_state_change_retints(self, fake_ghost):
        ghost, g_ent, lbl, _disc = fake_ghost
        owner = _ghost_owner()
        ghost.sync(owner)
        owner.engine.building_menu.preview_valid = False
        ghost.sync(owner)
        assert ghost.last_state == pfm.GHOST_BLOCKED and lbl.text == "Blocked"
        assert g_ent.color_writes == 2

    def test_hidden_over_hud_or_underground(self, fake_ghost):
        ghost, g_ent, lbl, _disc = fake_ghost
        ghost.sync(_ghost_owner())
        assert g_ent.enabled
        ghost.sync(_ghost_owner(ptr=None))  # pointer over HUD chrome / no floor hit
        assert not g_ent.enabled and not lbl.enabled
        ghost.sync(_ghost_owner())
        ghost.sync(_ghost_owner(layer=1))
        assert not g_ent.enabled

    def test_gate_refusal_shows_gated(self, fake_ghost):
        ghost, _g, lbl, _d = fake_ghost
        owner = _ghost_owner(armed="temple")
        owner.engine.sim.building_gate_state = lambda bt: {"allowed": False}
        ghost.sync(owner)
        assert ghost.last_state == pfm.GHOST_GATED and lbl.text == "Castle tier cap"

    def test_bounty_disc_only_while_bounty_armed(self, fake_ghost):
        ghost, g_ent, _lbl, disc = fake_ghost
        ghost.sync(_ghost_owner(armed=None, bounty=60))
        assert disc.enabled and not g_ent.enabled
        ghost.sync(_ghost_owner(armed=None, bounty=None))
        assert not disc.enabled
        ghost.sync(_ghost_owner(armed=None, bounty=60, ptr=None))
        assert not disc.enabled

    def test_entry_point_never_raises(self):
        from game.graphics import ursina_placement_ghost as upg

        class _Boom:
            def __getattr__(self, name):
                raise RuntimeError("boom")

        owner = SimpleNamespace(engine=SimpleNamespace(
            _ursina_pointer_world_sim=(1.0, 1.0), building_menu=_Boom(), _ursina_viewer=True),
            _camera_active_layer=0)
        upg.sync_placement_ghost(owner)  # must not raise
        upg.sync_placement_ghost(owner)
        assert owner._wk173_placement_ghost_failed is True


# ---------------------------------------------------------------------------
# G2 — bounty marker lifecycle (fake ursina entities; no GPU)
# ---------------------------------------------------------------------------
class _Part:
    created = 0

    def __init__(self, *a, **k):
        type(self).created += 1
        self.kw = k
        self.writes: dict = {}
        self.text = k.get("text", "")

    def __setattr__(self, name, value):
        if name in ("position", "scale"):
            self.__dict__.setdefault("writes", {})
            self.writes[name] = self.writes.get(name, 0) + 1
        object.__setattr__(self, name, value)

    def set_depth_test(self, *_): pass
    def set_depth_write(self, *_): pass
    def set_bin(self, *_): pass
    def setLightOff(self, *_): pass
    def hide(self, *_): pass
    def setTransparency(self, *_): pass


def _bounty(bid, *, reward=60, claimed=False, x=320.0, y=320.0, btype="explore"):
    return SimpleNamespace(bounty_id=bid, reward=reward, claimed=claimed, x=x, y=y, bounty_type=btype)


@pytest.fixture()
def bounty_env(monkeypatch):
    import ursina

    from game.graphics import ursina_misc_props_sync as mp
    from game.graphics import ursina_placement_ghost as upg
    from game.graphics import ursina_unit_overlays as uo
    from game.graphics.ursina_renderer import UrsinaRenderer

    _Part.created = 0
    destroyed: list = []
    monkeypatch.setattr(mp, "Entity", _Part)
    monkeypatch.setattr(mp, "Text", _Part)
    monkeypatch.setattr(mp, "_plant_flag", lambda root, model: setattr(root, "flag", model))
    monkeypatch.setattr(mp, "mark_scene_ignore", lambda e: None)
    monkeypatch.setattr(mp, "_terrain_height_ok", lambda: False)
    monkeypatch.setattr(uo, "configure_ks_overlay", lambda e: None)

    def _plate(lbl):
        if getattr(lbl, "_ks_label_plate", None) is None:
            lbl._ks_label_plate = _Part()

    monkeypatch.setattr(upg, "fit_label_plate", _plate)
    monkeypatch.setattr(ursina, "destroy", lambda e: destroyed.append(e))
    k = {"value": 1.0}
    monkeypatch.setattr(pfm, "marker_screen_scale", lambda *_a, **_k: k["value"])
    r = object.__new__(UrsinaRenderer)
    r._bounty_entities = {}
    return mp, r, destroyed, k


class TestBountyMarkerLifecycle:
    def test_marker_sizes_are_visible_at_default_zoom(self):
        from pathlib import Path

        from game.graphics import ursina_misc_props_sync as mp
        from game.graphics.ursina_renderer import UrsinaRenderer as R
        from game.graphics.world_model_asset import read_world_model

        # Regression guard for p1 frame_0019: 0.6 pole / 0.18 pennant / 0.15 text.
        assert R._BOUNTY_POLE_HEIGHT >= 1.2
        for flag in (mp._BOUNTY_FLAG, mp._GOTO_FLAG):
            points = read_world_model(Path(__file__).resolve().parents[1] / flag).vertices["vertex"]
            assert points[:, 0].max() >= 0.5
            assert R._BOUNTY_POLE_HEIGHT <= points[:, 1].max() < R._BOUNTY_POLE_HEIGHT + R._BOUNTY_TEXT_OFFSET_Y
        assert mp._BOUNTY_TEXT_SCALE >= 10.0  # hero name labels are ~9.3

    def test_create_once_gate_writes_and_destroy_on_claim(self, bounty_env):
        mp, r, destroyed, k = bounty_env
        snap = SimpleNamespace(bounty_dtos=(_bounty(1), _bounty(2, x=640.0)))
        mp.sync_snapshot_bounties(r, snap, set())
        created_after_first = _Part.created
        assert set(r._bounty_entities) == {1, 2}
        assert all(len(parts) == 3 for parts in r._bounty_entities.values())
        root1 = r._bounty_entities[1][0]
        assert root1.writes == {"position": 1, "scale": 1}

        for _ in range(4):
            mp.sync_snapshot_bounties(r, snap, set())
        assert _Part.created == created_after_first, "no per-frame entity creation"
        assert root1.writes == {"position": 1, "scale": 1}, "position/scale dirty-gated"

        k["value"] = 1.5  # zoom changed
        mp.sync_snapshot_bounties(r, snap, set())
        assert root1.writes["scale"] == 2

        parts1 = list(r._bounty_entities[1])
        plate = parts1[2]._ks_label_plate
        claimed = SimpleNamespace(bounty_dtos=(_bounty(1, claimed=True), _bounty(2, x=640.0)))
        mp.sync_snapshot_bounties(r, claimed, set())
        assert set(r._bounty_entities) == {2}
        for part in parts1:
            assert part in destroyed
        assert plate in destroyed, "label plate must not orphan"

    def test_reward_label_and_cancel(self, bounty_env):
        mp, r, destroyed, _k = bounty_env
        mp.sync_snapshot_bounties(r, SimpleNamespace(bounty_dtos=(_bounty(7, reward=150),)), set())
        text = r._bounty_entities[7][2]
        assert text.text == "$150"
        mp.sync_snapshot_bounties(r, SimpleNamespace(bounty_dtos=()), set())  # cancelled/expired
        assert r._bounty_entities == {}
        assert text in destroyed

    def test_pure_bookkeeping_helpers(self):
        dtos = [_bounty(1), _bounty(2, claimed=True), SimpleNamespace(bounty_id=None, claimed=False)]
        assert [b.bounty_id for b in pfm.active_bounties(dtos)] == [1]
        assert pfm.stale_bounty_ids({1, 2, 3}, {1}) == {2, 3}
