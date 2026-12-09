"""Prepared only; run after W2 release and production patch application."""
import pytest
from panda3d.core import NodePath, PandaNode


@pytest.mark.parametrize("shadows", [False, True])
def test_empty_and_repopulated_unit_batches_toggle_actual_node_visibility(shadows):
    from game.graphics.instanced_unit_renderer import InstancedUnitRenderer, MAX_INSTANCES

    class Buffer:
        def __init__(self):
            self.data = bytearray(MAX_INSTANCES * 48)

        def modify_ram_image(self):
            return self.data

        def reload(self):
            pass

    renderer = object.__new__(InstancedUnitRenderer)
    renderer._initialized = True
    renderer._instance_buffer = Buffer()
    renderer._instance_buffer_inside = Buffer()
    renderer._geom = object()
    renderer._geom_node_outside = NodePath(PandaNode("outside"))
    renderer._geom_node_inside = NodePath(PandaNode("inside"))
    renderer._hp_bar_geom_node = NodePath(PandaNode("bars"))
    renderer._shadow_geom_node = NodePath(PandaNode("shadow")) if shadows else None
    nodes = [renderer._geom_node_outside, renderer._geom_node_inside, renderer._hp_bar_geom_node]
    if shadows:
        nodes.append(renderer._shadow_geom_node)
    for node in nodes:
        node.set_instance_count(1)
        node.show()
    uv = (0.0, 0.0, .1, .1)
    assert renderer.set_instances([], uv_region=uv) == 0
    assert all(node.is_hidden() for node in nodes)
    assert renderer.set_instances([(1, 0, 1), (2, 0, 2)], uv_region=uv) == 2
    assert not renderer._geom_node_outside.is_hidden()
    assert renderer._geom_node_outside.get_instance_count() == 2
    assert renderer._geom_node_inside.is_hidden() and renderer._hp_bar_geom_node.is_hidden()
    if shadows:
        assert not renderer._shadow_geom_node.is_hidden()
    renderer.set_instances([], uv_region=uv)
    assert all(node.is_hidden() for node in nodes)
