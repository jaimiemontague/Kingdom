"""Trees that sprout, grow and are felled, and the log piles they leave.

Both live in ``owner.scatter``; the dictionaries on the renderer (``_tree_entities``,
``_log_stack_entities``) only remember which number a tile's tree or pile has there.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

import config

from game.graphics.ursina_coords import SCALE, sim_px_to_world_xz
from game.graphics.ursina_environment import (
    TREE_SCALE_MULTIPLIER,
    _environment_model_path,
    _environment_tree_model_list,
    _scatter_model_index,
)
from game.world import TileType

if TYPE_CHECKING:
    from game.graphics.ursina_terrain_fog_collab import UrsinaTerrainFogCollab


class PlantedTree(NamedTuple):
    thing: int      # its number in the scatter
    full: float     # scale when fully grown


def _spot(tx: int, ty: int) -> tuple[float, float, float]:
    from game.graphics.terrain_height import get_terrain_height, is_initialized

    ts = int(config.TILE_SIZE)
    x, z = sim_px_to_world_xz(tx * ts + ts * 0.5, ty * ts + ts * 0.5)
    return x, (get_terrain_height(x, z) if is_initialized() else 0.0), z


def _share(value) -> float:
    return max(0.0, min(1.0, float(value)))


def sync_dynamic_trees(owner, world, snapshot_trees) -> None:
    """Match the forest to the simulation: new saplings, growth, felled trees."""
    trees = getattr(owner._r, "_tree_entities", None)
    if not trees or not snapshot_trees or getattr(owner._r, "_terrain_entity", None) is None:
        return
    # Growth comes in steps minutes apart; every fourth frame is plenty.
    owner._tree_sync_tick_counter += 1
    if owner._tree_sync_tick_counter % 4 != 1:
        return
    growth = {(int(t.grid_x), int(t.grid_y)): _share(t.growth_percentage) for t in snapshot_trees}
    if growth == owner._last_growth_by_tile:
        return
    owner._last_growth_by_tile = growth

    models = _environment_tree_model_list()
    scale = float(config.TILE_SIZE) / SCALE * float(TREE_SCALE_MULTIPLIER)
    for tile, grown in growth.items():
        tree = trees.get(tile)
        if tree is None:
            from game.graphics.ursina_terrain_build import natural_size

            full = scale * natural_size(*tile, 41)
            model = models[_scatter_model_index(*tile, len(models), salt=41)]
            tree = trees[tile] = PlantedTree(owner.scatter.add(model, *_spot(*tile), full, tile), full)
        owner.scatter.resize(tree.thing, tree.full * (0.25 + 0.75 * grown))     # saplings stay visible
    for tile in trees.keys() - growth.keys():
        if int(world.get_tile(*tile)) != int(TileType.TREE):
            owner.scatter.remove(trees.pop(tile).thing)


def sync_log_stacks(owner, world, snapshot_log_stacks) -> None:
    """A pile of logs where a tree was felled; it shrinks as peasants carry it off."""
    piles = getattr(owner._r, "_log_stack_entities", None)
    if piles is None or getattr(owner._r, "_terrain_entity", None) is None:
        return
    want = {(int(s.grid_x), int(s.grid_y)): _share(getattr(s, "scale", 1.0)) for s in snapshot_log_stacks or ()}
    if not want and not piles:
        return
    model = _environment_model_path("log_stack_hearthwood")
    scale = float(config.TILE_SIZE) / SCALE
    for tile, left in want.items():
        if tile not in piles:
            piles[tile] = owner.scatter.add(model, *_spot(*tile), scale, tile)
        owner.scatter.resize(piles[tile], scale * left)
    for tile in piles.keys() - want.keys():
        owner.scatter.remove(piles.pop(tile))
