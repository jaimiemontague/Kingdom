"""What a fallen building leaves: heaps on its own ground, the same every time, gone when the sim forgets them."""
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from game.graphics import ursina_misc_props_sync as props

ROOT = Path(__file__).resolve().parents[1]


class Scatter:
    def __init__(self):
        self.things = {}

    def add(self, model, x, y, z, scale, tile):
        self.things[len(self.things)] = (model, x, y, z, scale, tile)
        return len(self.things) - 1

    def remove(self, thing):
        self.things[thing] = None


def _record(kind="house", size=2, number=15300):
    return NS(record_id=number, grid_x=20, grid_y=30, width_tiles=size, height_tiles=size, building_type=kind)


def test_heaps_lie_on_the_ground_of_the_lot_and_go_with_the_record(monkeypatch):
    monkeypatch.setattr(props, "_terrain_height_ok", lambda: True)
    monkeypatch.setattr(props, "get_terrain_height", lambda x, z: .2 * x + .3 * z)
    scatter = Scatter()
    r = NS(_rubble_entities={}, _terrain_fog=NS(scatter=scatter))
    snapshot = NS(rubble_records=(_record(),))
    props.sync_snapshot_rubble(r, snapshot)
    made = dict(scatter.things)
    assert made
    for model, x, y, z, scale, (tx, ty) in made.values():
        assert (ROOT / model).is_file()
        assert 20 <= x <= 22 and -32 <= z <= -30 and (tx, ty) == (int(x), int(-z))
        assert y == pytest.approx(.2 * x + .3 * z)
    props.sync_snapshot_rubble(r, snapshot)
    assert scatter.things == made, "laid once"
    props.sync_snapshot_rubble(r, NS(rubble_records=()))
    assert not r._rubble_entities and not any(scatter.things.values())


def test_heaps_repeat_and_grow_with_the_building():
    assert props.rubble_heaps(_record()) == props.rubble_heaps(_record())
    assert props.rubble_heaps(_record()) != props.rubble_heaps(_record(number=15301))
    counts = [sum(len(props.rubble_heaps(_record(size=size, number=n))) for n in range(20)) for size in (1, 2, 3)]
    assert counts[0] < counts[1] < counts[2]


def test_stone_houses_leave_more_masonry_than_timber_ones():
    def walls(kind):
        heaps = [h[0] for n in range(40) for h in props.rubble_heaps(_record(kind, 3, n))]
        return sum("rubble_0" in h or "rubble_5" in h for h in heaps) / len(heaps)

    assert walls("temple") > .3 > walls("house")
