"""Everything that grows or lies about: trees, bushes, tufts, flowers, rocks, path stones, log piles, rubble.

One instanced draw call per model, whatever the number. A place on the map costs one row of four
numbers; each time the view moves on, the rows near it are copied to the graphics card. The shader
turns each thing its own way, sways it in the wind and hides it on ground nobody has seen.

The sun's camera looks at a different piece of the map than the player's, so models that throw a
shadow have a second node, and a second selection, that only the sun sees.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from game.graphics.sun_shadow import SUN_BIT, shadows_changed
from game.graphics.world_model_asset import is_world_model
from game.paths import PROJECT_ROOT

_FLAT = ("grass", "flower", "path_stone")       # too low to throw a shadow worth drawing
_GRID = 8                                       # tiles; the selection moves in steps of this


class _Kind:
    """All copies of one model."""

    def __init__(self, path: str):
        self.path = path
        self.casts = not Path(path).stem.startswith(_FLAT)
        self.rows = np.zeros((64, 4), np.float32)       # world position, scale (0 = nothing here)
        self.tiles = np.zeros((64, 2), np.int32)
        self.count = 0
        self.free: list[int] = []
        self.dirty = True
        self.view = self.sun = None

    def add(self, row, tile) -> int:
        if self.free:
            i = self.free.pop()
        else:
            i = self.count
            self.count += 1
            if i == len(self.rows):
                self.rows = np.concatenate([self.rows, np.zeros_like(self.rows)])
                self.tiles = np.concatenate([self.tiles, np.zeros_like(self.tiles)])
        self.rows[i], self.tiles[i] = row, tile
        self.dirty = True
        return i

    def add_many(self, rows, tiles) -> None:
        end = self.count + len(rows)
        room = max(len(self.rows), 2 ** (end - 1).bit_length())
        for name in ("rows", "tiles"):
            old = getattr(self, name)
            new = np.zeros((room, old.shape[1]), old.dtype)
            new[:self.count] = old[:self.count]
            new[self.count:end] = rows if name == "rows" else tiles
            setattr(self, name, new)
        self.count = end
        self.dirty = True

    def within(self, rects) -> np.ndarray:
        x, y = self.tiles[:self.count].T
        near = np.zeros(self.count, bool)
        for x0, y0, x1, y1 in rects:
            near |= (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)
        rows = self.rows[:self.count]
        return rows[near & (rows[:, 3] > 0)]


class _Copies:
    """One node that draws many copies of a model."""

    def __init__(self, path, parent, *, sun: bool):
        from panda3d.core import BitMask32, GeomNode, NodePath, OmniBoundingVolume

        from game.graphics.sun_shadow import cast_shadow
        from game.graphics.world_model_node import dress, world_model_geom

        node = GeomNode(("shade of " if sun else "") + Path(path).stem)
        node.add_geom(world_model_geom(path))
        node.set_bounds(OmniBoundingVolume())           # Panda's culler cannot see where the copies stand
        node.set_final(True)
        self.node = dress(NodePath(node), instanced=True)
        self.node.reparent_to(parent)
        if sun:
            self.node.hide(BitMask32(0x7fffffff & ~SUN_BIT))
            cast_shadow(self.node, instanced=True)
        self.room = 0
        self.data = None

    def show(self, rows) -> None:
        from panda3d.core import GeomEnums, Texture

        n = len(rows)
        if n > self.room:
            self.room = max(256, 2 ** (n - 1).bit_length())
            self.data = Texture("copies")
            self.data.setup_buffer_texture(self.room, Texture.T_float, Texture.F_rgba32, GeomEnums.UH_dynamic)
            self.node.set_shader_input("instanceData", self.data)
        if n:
            memoryview(self.data.modify_ram_image()).cast("B")[:n * 16] = np.ascontiguousarray(rows).tobytes()
            self.node.set_instance_count(n)
            self.node.unstash()
        else:
            self.node.stash()                           # an instance count of 0 would draw one


class WorldScatter:
    def __init__(self, parent=None):
        self._parent = parent
        self._kinds: dict[str, _Kind] = {}
        self._things: list[tuple[_Kind, int] | None] = []
        self._rects = None

    def __len__(self) -> int:
        return sum(t is not None for t in self._things)

    def add(self, model: str, x: float, y: float, z: float, scale: float, tile: tuple[int, int]) -> int:
        """Put one down. Returns its number, for ``resize`` and ``remove``."""
        kind = self._kind(model)
        self._things.append((kind, kind.add((x, y, z, scale), tile)))
        self._touched(kind)
        return len(self._things) - 1

    def _kind(self, model: str) -> _Kind:
        kind = self._kinds.get(model)
        if kind is None:
            kind = self._kinds[model] = _Kind(model)
        return kind

    def sow(self, model: str, rows, tiles) -> None:
        """Put down many at once, for good: they have no numbers. ``rows`` are x, y, z, scale."""
        if len(rows):
            self._touched(kind := self._kind(model))
            kind.add_many(rows, tiles)

    def mow(self, tiles) -> None:
        """Nothing low (grass, flowers) grows on these tiles any more."""
        marks = [x << 16 | y for x, y in tiles]
        for kind in self._kinds.values():
            if not kind.casts:
                at = kind.tiles[:kind.count]
                gone = np.isin(at[:, 0] << 16 | at[:, 1], marks) & (kind.rows[:kind.count, 3] > 0)
                if gone.any():
                    kind.rows[:kind.count][gone, 3] = 0
                    kind.dirty = True

    def resize(self, thing: int, scale: float) -> None:
        kind, row = self._things[thing]
        if kind.rows[row, 3] != np.float32(scale):
            kind.rows[row, 3] = scale
            self._touched(kind)

    def remove(self, thing: int) -> None:
        kind, row = self._things[thing]
        self._things[thing] = None
        kind.rows[row] = 0
        kind.free.append(row)
        self._touched(kind)

    def count(self, prefix: str = "") -> int:
        return sum(1 for t in self._things if t and Path(t[0].path).stem.startswith(prefix))

    def tiles(self, prefix: str = "") -> set[tuple[int, int]]:
        """Where things stand whose model name starts like this."""
        return {tuple(t[0].tiles[t[1]].tolist()) for t in self._things if t and Path(t[0].path).stem.startswith(prefix)}

    @staticmethod
    def _touched(kind) -> None:
        kind.dirty = True
        if kind.casts:
            shadows_changed()

    def _root(self):
        if self._parent is None:
            from ursina import scene

            self._parent = scene
        return self._parent

    def show(self, *rects) -> None:
        """Draw what stands on these tiles: (left, top, right, bottom), inclusive."""
        rects = tuple((x0 // _GRID * _GRID - 2, y0 // _GRID * _GRID - 2, x1 // _GRID * _GRID + _GRID + 1,
                       y1 // _GRID * _GRID + _GRID + 1) for x0, y0, x1, y1 in rects)
        moved = rects != self._rects
        self._rects = rects
        for kind in self._kinds.values():
            if not (moved or kind.dirty):
                continue
            if kind.view is None:
                if not is_world_model(PROJECT_ROOT / kind.path):
                    print(f"[scatter] no model {kind.path}")        # a missing rock must not stop the game
                    kind.count, kind.dirty, kind.casts = 0, False, False
                    continue
                kind.view = _Copies(kind.path, self._root(), sun=False)
            kind.view.show(kind.within(rects))
            kind.dirty = False

    @property
    def drawn(self) -> int:
        """How many are on screen now."""
        return sum(k.view.node.get_instance_count() for k in self._kinds.values() if k.view and not k.view.node.is_stashed())

    def shade(self, x: float, z: float, reach: float) -> None:
        """The sun's picture is about to be drawn round (x, z): give it the trees there."""
        far = reach * 1.35 + 3
        rect = ((int(x - far), int(-z - far), int(x + far), int(-z + far)),)
        for kind in self._kinds.values():
            if kind.casts:
                if kind.sun is None:
                    kind.sun = _Copies(kind.path, self._root(), sun=True)
                kind.sun.show(kind.within(rect))

    def destroy(self) -> None:
        for kind in self._kinds.values():
            for copies in (kind.view, kind.sun):
                if copies is not None:
                    copies.node.remove_node()
        self._kinds.clear()
        self._things.clear()
        self._rects = None
