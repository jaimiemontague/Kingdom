"""Independent QA metric checks prevent false duration/coverage acceptance."""
from enum import Enum, auto
import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "wk154_movement_observer", ROOT / ".cursor/plans/evidence/wk154_qa/movement_observer.py")
OBSERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(OBSERVER)


class State(Enum):
    MOVING = auto()
    WAITING = auto()


def make_actor(name, **extra):
    data = dict(hero_id=name, x=176., y=176., state=State.MOVING,
                is_alive=True, layer=0, path=[], is_inside_building=False)
    data.update(extra)
    return SimpleNamespace(**data)


def scene(heroes=(), collector=None):
    return SimpleNamespace(
        _sim_now_ms=0, heroes=list(heroes), enemies=[], peasants=[], guards=[],
        quest_givers=[], tax_collector=collector,
        world=SimpleNamespace(width=100, height=100, is_walkable=lambda x, y: True),
        buildings=[SimpleNamespace(grid_x=5, grid_y=5, size=(3, 4),
                                   building_type="temple_fervus", hp=100)],
    )


def test_observer_separates_waiting_interiors_failed_motion_and_half_open_edge():
    moving = make_actor("moving")
    inside = make_actor("inside", is_inside_building=True)
    edge = make_actor("edge", x=8 * 32.)
    collector = make_actor("waiting", state=State.WAITING)
    sim = scene([moving, inside, edge], collector)
    stream = io.StringIO()
    observer = OBSERVER.MovementObserver(stream)
    for now in (50, 100, 150):
        sim._sim_now_ms = now
        observer.sample(sim)
    report = observer.finish()
    episodes = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert len(episodes) == 2  # No intentional interior or half-open edge overlap.
    hero = next(e for e in episodes if e["kind"] == "hero")
    waiting = next(e for e in episodes if e["kind"] == "collector")
    assert hero["max_failed_progress_ms"] == 100 and hero["intent_samples"] == 3
    assert (hero["first_intent_ms"], hero["last_intent_ms"]) == (50, 150)
    assert hero["last_context"]["state"] == "MOVING"
    assert waiting["max_failed_progress_ms"] == 0
    assert waiting["stationary_without_intent_samples"] == 3
    assert report["minutes"][0]["intentional_interior_samples"]["hero"] == 3


def test_observer_does_not_count_forced_relocation_as_moving_exposure():
    actor = make_actor("hero", x=100.)
    sim = scene([actor])
    observer = OBSERVER.MovementObserver(io.StringIO())
    sim._sim_now_ms = 50
    observer.sample(sim)
    actor.x = 300.
    actor._relocation_seq = 1
    sim._sim_now_ms = 100
    observer.sample(sim)
    actor.x += 2
    sim._sim_now_ms = 150
    observer.sample(sim)
    actor.is_inside_building = True
    actor.x = 1000
    sim._sim_now_ms = 200
    observer.sample(sim)
    actor.is_inside_building = False
    actor.x = 1100
    sim._sim_now_ms = 250
    observer.sample(sim)
    row = observer.finish()["minutes"][0]
    assert row["relocation_samples"]["hero"] == 1
    assert row["relocation_distance_pixels"]["hero"] == 200
    assert row["moving_actor_samples"]["hero"] == 1
    assert row["distance_pixels"]["hero"] == 2
    assert row["nonexterior_motion_samples"]["hero"] == 2


def test_observer_rejects_nominal_ticks_with_frozen_time_and_splits_reused_ids():
    sim = scene([make_actor("same-id")])
    stream = io.StringIO()
    observer = OBSERVER.MovementObserver(stream)
    sim._sim_now_ms = 50
    observer.sample(sim)
    with pytest.raises(AssertionError, match="sim clock"):
        observer.sample(sim)
    sim.heroes = [make_actor("same-id")]
    sim._sim_now_ms = 100
    observer.sample(sim)
    report = observer.finish()
    rows = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert report["observed_actor_identities"] == 2
    assert len({r["actor"] for r in rows}) == 2
    assert rows[0]["end_reason"] == "actor_removed_or_dead"


def test_nonwalkable_terrain_is_distinct_from_building_geometry():
    enemy = make_actor("enemy", x=32., y=32.)
    sim = scene()
    sim.enemies = [enemy]
    sim.world.is_walkable = lambda x, y: (x, y) != (1, 1)
    sim.world.get_tile = lambda x, y: "WATER"
    observer = OBSERVER.MovementObserver(io.StringIO())
    for now in (50, 100, 150):
        sim._sim_now_ms = now
        observer.sample(sim)
    report = observer.finish()
    assert report["overlap_samples_by_kind_building"] == {}
    assert report["nonwalkable_samples_by_kind_terrain"] == {"enemy|terrain:WATER": 3}
    assert report["max_failed_progress_ms"] == 100
    assert report["worst_100_episodes"][0]["obstacle"]["category"] == "terrain"


@pytest.mark.parametrize("change, expected", [
    ({"is_inside_building": True}, "entered_intentional_interior"),
    ({"is_captured": True}, "became_captured"),
    ({"layer": -1}, "changed_to_underground"),
    ({"x": 300., "_relocation_seq": 1}, "cleared_after_relocation"),
])
def test_exclusions_do_not_masquerade_as_successful_ordinary_escape(change, expected):
    actor = make_actor("hero")
    sim = scene([actor])
    stream = io.StringIO()
    observer = OBSERVER.MovementObserver(stream)
    sim._sim_now_ms = 50
    observer.sample(sim)
    for key, value in change.items():
        setattr(actor, key, value)
    sim._sim_now_ms = 100
    observer.sample(sim)
    observer.finish()
    episode = json.loads(stream.getvalue())
    assert episode["end_reason"] == expected


@pytest.mark.parametrize("moves,removed,relocated,expected", [
    (False, True, False, "obstacle_disappeared"),
    (True, False, False, "cleared_by_movement"),
    (True, True, False, "cleared_by_movement_and_obstacle_disappearance"),
    (True, False, True, "cleared_after_relocation"),
    (True, True, True, "cleared_after_relocation_and_obstacle_disappearance"),
])
def test_observer_closure_distinguishes_motion_removal_and_relocation(moves, removed, relocated, expected):
    actor = make_actor("hero")
    sim = scene([actor])
    stream = io.StringIO()
    observer = OBSERVER.MovementObserver(stream)
    sim._sim_now_ms = 50
    observer.sample(sim)
    if moves:
        actor.x = 300.
    if removed:
        sim.buildings.clear()
    if relocated:
        actor._relocation_seq = 1
    sim._sim_now_ms = 100
    observer.sample(sim)
    observer.finish()
    episode = json.loads(stream.getvalue())
    assert episode["end_reason"] == expected
    assert episode["duration_ms"] == 50 and episode["max_failed_progress_ms"] == 0
    assert episode["closure"] == {
        "actor_present": True, "position_before": [176., 176.],
        "position_after": [300. if moves else 176., 176.],
        "displacement_pixels": 124. if moves else 0.,
        "relocation_changed": relocated, "recorded_obstacle_geometry_present": not removed,
    }


@pytest.mark.parametrize("tile", [(5, 5), (9, 5), None])
def test_builder_resource_metadata_is_passive_and_preserves_v4_metrics(tile):
    import copy
    old_spec = importlib.util.spec_from_file_location(
        "wk154_observer_v4_control", ROOT / ".cursor/plans/evidence/wk154_qa/observer_v5/movement_observer_v4.py")
    old = importlib.util.module_from_spec(old_spec)
    old_spec.loader.exec_module(old)
    builder_type = type("BuilderPeasant", (SimpleNamespace,), {})
    actor = builder_type(**vars(make_actor("builder", state=State.WAITING)))
    actor.phase = "HARVESTING"
    actor._target_tree_tile = tile
    actor.castle = SimpleNamespace(entity_id="castle", center_x=400., center_y=400.)
    actor.path = [(180., 176.)]  # Existing residual-path intent proxy is retained.
    sim = scene()
    sim.peasants = [actor]
    sim._tree_growth_by_tile = {tile: .75} if tile is not None else {}
    sim.log_stacks = []
    actor._travel_route = (sim.world, actor.phase, (400., 400.), 0, 0)
    streams = [io.StringIO(), io.StringIO()]
    observers = [old.MovementObserver(streams[0]), OBSERVER.MovementObserver(streams[1])]

    for now in (50, 100, 150):
        sim._sim_now_ms = now
        if now == 100:
            sim._tree_growth_by_tile.clear()
            if tile is not None:
                sim.log_stacks.append(SimpleNamespace(grid_x=tile[0], grid_y=tile[1]))
        if now == 150:
            actor.x = 300.
            actor.phase = "RETURN_TO_CASTLE"
            actor._target_tree_tile = None
        before_actor = copy.deepcopy(vars(actor))
        before_resources = copy.deepcopy((sim._tree_growth_by_tile, sim.log_stacks))
        for observer in observers:
            observer.sample(sim)
            assert vars(actor) == before_actor
            assert (sim._tree_growth_by_tile, sim.log_stacks) == before_resources
            assert sim._sim_now_ms == now
    reports = [observer.finish() for observer in observers]
    rows = [json.loads(stream.getvalue()) for stream in streams]

    def old_fields(value):
        if isinstance(value, dict):
            return {key: old_fields(item) for key, item in value.items()
                    if key not in {"actor_class", "first_context", "builder", "closure_builder_context",
                                   "closure_builder_context_source", "entry_previous_position", "entry_previous_exposed",
                                   "entry_previous_relocation_seq", "entry_displacement_pixels", "obstacle_entity_id",
                                   "closure_obstacle", "next_waypoint", "target_position", "schema"}}
        if isinstance(value, list):
            return [old_fields(item) for item in value]
        return value

    assert old_fields(rows[0]) == old_fields(rows[1])
    assert old_fields(reports[0]) == old_fields(reports[1])
    row = rows[1]
    assert reports[1]["schema"] == "wk154-movement-observer-5"
    assert row["actor_class"] == "BuilderPeasant"
    first, last = row["first_context"]["builder"], row["last_context"]["builder"]
    assert first["resource_tile"] == (list(tile) if tile else None)
    assert first["resource_in_recorded_footprint"] == (tile == (5, 5) if tile else None)
    assert first["tree_present"] == (True if tile else None)
    assert first["log_present"] == (False if tile else None)
    assert last["tree_present"] == (False if tile else None)
    assert last["log_present"] == (True if tile else None)
    assert last["castle_id"] == "castle" and last["castle_center"] == [400., 400.]
    assert last["next_waypoint"] == [180., 176.] and last["committed_travel_goal"] == [400., 400.]
    assert row["closure_builder_context"]["resource_tile"] is None
    assert row["closure_builder_context"]["home_return_phase"] is True
    assert row["closure_builder_context_source"] == "current_roster"
    assert row["closure"]["displacement_pixels"] == 124.


def test_actor_class_is_concrete_even_without_fixture_spawn_receipt():
    archer = type("SkeletonArcher", (SimpleNamespace,), {})(**vars(make_actor("archer")))
    sim = scene()
    sim.enemies = [archer]
    stream = io.StringIO()
    observer = OBSERVER.MovementObserver(stream)
    sim._sim_now_ms = 50
    observer.sample(sim)
    sim.enemies.clear()
    sim._sim_now_ms = 100
    observer.sample(sim)
    observer.finish()
    row = json.loads(stream.getvalue())
    assert row["actor_class"] == "SkeletonArcher"
    assert row["closure"]["actor_present"] is False
    assert row["closure"]["position_before"] == [176., 176.]
    assert row["closure"]["position_after"] is None
    assert row["closure"]["recorded_obstacle_geometry_present"] is True


def test_first_entry_retains_prior_anchor_and_current_context_without_inventing_history():
    actor = make_actor("hero", x=159.)
    sim = scene([actor])
    stream = io.StringIO()
    observer = OBSERVER.MovementObserver(stream)
    sim._sim_now_ms = 50
    observer.sample(sim)
    actor.x = 161.
    actor.path = [(200., 176.)]
    sim._sim_now_ms = 100
    observer.sample(sim)
    actor.state = State.WAITING
    actor.path.clear()
    sim._sim_now_ms = 150
    observer.sample(sim)
    observer.finish()
    row = json.loads(stream.getvalue())
    assert row["entry_previous_position"] == [159., 176.]
    assert row["entry_displacement_pixels"] == 2.
    assert row["entry_previous_exposed"] is True
    assert row["first_context"]["state"] == "MOVING"
    assert row["first_context"]["path_length"] == 1
    assert row["first_context"]["next_waypoint"] == [200., 176.]
    assert row["last_context"]["state"] == "WAITING"
    assert row["last_context"]["path_length"] == 0


def test_removed_builder_keeps_explicit_home_terminal_evidence_without_changing_closure():
    actor = type("BuilderPeasant", (SimpleNamespace,), {})(**vars(make_actor("builder")))
    actor.castle = SimpleNamespace(entity_id="home", center_x=176., center_y=176.)
    actor.phase = "RETURN_TO_CASTLE"
    actor.should_despawn = False
    sim = scene()
    sim.peasants = [actor]
    stream = io.StringIO()
    observer = OBSERVER.MovementObserver(stream)
    sim._sim_now_ms = 50
    observer.sample(sim)
    actor.should_despawn = True
    sim.peasants.clear()
    sim._sim_now_ms = 100
    observer.sample(sim)
    observer.finish()
    row = json.loads(stream.getvalue())
    assert row["entry_previous_position"] is None  # A newly observed actor has no preceding sample.
    assert row["end_reason"] == "actor_removed_or_dead"
    assert row["closure"]["actor_present"] is False
    assert row["closure_builder_context_source"] == "retained_previous_roster_object"
    assert row["closure_builder_context"]["home_return_phase"] is True
    assert row["closure_builder_context"]["home_despawn_requested"] is True
    assert row["closure_builder_context"]["within_existing_48px_home_boundary"] is True


def test_closure_distinguishes_original_building_from_same_footprint_replacement():
    actor = make_actor("hero")
    sim = scene([actor])
    sim.buildings[0].entity_id = "original-temple"
    stream = io.StringIO()
    observer = OBSERVER.MovementObserver(stream)
    sim._sim_now_ms = 50
    observer.sample(sim)
    replacement = SimpleNamespace(**vars(sim.buildings[0]))
    replacement.entity_id = "replacement-temple"
    sim.buildings[:] = [replacement]
    actor.x = 300.
    sim._sim_now_ms = 100
    observer.sample(sim)
    observer.finish()
    row = json.loads(stream.getvalue())
    assert row["obstacle_entity_id"] == "original-temple"
    assert row["closure"]["recorded_obstacle_geometry_present"] is True
    assert row["closure_obstacle"]["original_building_object_present"] is False
    assert row["closure_obstacle"]["observed_position"] is None
    assert row["end_reason"] == "cleared_by_movement"  # Existing v4 classification is unchanged.
