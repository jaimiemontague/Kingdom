"""Buildings, trees, rocks and props from the World Forge: GLB reader (no Panda objects here).

``tools/world_forge`` sculpts these models. Each is an ordinary glTF file with one mesh whose
vertices also say what they are made of, which ordinary viewers ignore. ``world_model_node``
turns them into GPU geometry and ``world_model_shader`` draws them.

In the file +Y is up, +Z is the front and +X is the viewer's right when looking at the front.
The game world has +Z going away from the default camera, so Z is mirrored on load.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import struct

import numpy as np

from game.paths import PROJECT_ROOT

GENERATOR = "Kingdom World Forge"
TEXTURE_DIR = PROJECT_ROOT / "assets" / "textures" / "world"
SURFACES = TEXTURE_DIR / "surfaces.png"     # one square tile per material, stacked (world_forge/surfaces.py)
FOLIAGE = TEXTURE_DIR / "foliage.png"       # sheet of leaf, grass and flower sprays (world_forge/foliage.py)

LEAF = 64           # flag on a material number: a spray card, drawn from FOLIAGE
GLASS = 128         # flag: window pane or lantern, lit while somebody is home

VERTEX_DTYPE = np.dtype([
    ("vertex", "<f4", 3), ("normal", "<f4", 3), ("color", "u1", 4), ("texcoord", "<f4", 2), ("surface", "u1", 4),
])
_COMPONENT = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


@dataclass(frozen=True)
class WorldModel:
    name: str
    vertices: np.ndarray    # VERTEX_DTYPE; colour alpha = lamplight this point catches
    indices: np.ndarray
    fires: tuple            # ((x, y, z), kind) anchors for live flames, in model metres
    glow: tuple             # colour of its windows, lanterns or runes, brightest channel 1

    @property
    def has_lamps(self) -> bool:
        return bool((self.vertices["surface"][:, 0] & GLASS).any())


@lru_cache(maxsize=None)
def is_world_model(path) -> bool:
    """True when this file came from the World Forge (Kenney pieces still use the old loader)."""
    try:
        with open(path, "rb") as f:
            return GENERATOR.encode() in f.read(256)
    except OSError:
        return False


def read_world_model(path) -> WorldModel:
    path = Path(path)
    raw = path.read_bytes()
    magic, version, length, json_len = struct.unpack_from("<4sIII", raw)
    if (magic, version, length) != (b"glTF", 2, len(raw)):
        raise ValueError(f"invalid GLB header in {path}")
    doc = json.loads(raw[20:20 + json_len])
    if doc["asset"].get("generator") != GENERATOR:
        raise ValueError(f"{path} is not a World Forge model")
    blob = memoryview(raw)[28 + json_len:]

    def array(index):
        acc = doc["accessors"][index]
        view = doc["bufferViews"][acc["bufferView"]]
        width = _WIDTH[acc["type"]]
        out = np.frombuffer(blob, _COMPONENT[acc["componentType"]], acc["count"] * width, view.get("byteOffset", 0))
        return out.reshape(acc["count"], width) if width > 1 else out

    prim = doc["meshes"][0]["primitives"][0]
    attrs = prim["attributes"]
    pos = array(attrs["POSITION"])
    vertices = np.zeros(len(pos), VERTEX_DTYPE)
    vertices["vertex"] = pos * (1, 1, -1)
    vertices["normal"] = array(attrs["NORMAL"]) * (1, 1, -1)
    paint = array(attrs["COLOR_0"]).astype(np.float32) / 65535.0
    vertices["color"][:, :3] = np.rint(255 * paint[:, :3] ** (1 / 2.2))
    vertices["color"][:, 3] = np.rint(255 * array(attrs["_LAMPLIGHT"]))
    vertices["texcoord"] = array(attrs["TEXCOORD_0"]) * (1, -1) + (0, 1)       # glTF counts V from the top
    vertices["surface"] = array(attrs["_SURFACE"])
    # A solid part keeps its height above the model's own ground in the unused picture coordinate:
    # still right after many models are merged into one mesh on a slope.
    kind = vertices["surface"][:, 0]
    solid = (kind & LEAF) == 0
    vertices["texcoord"][solid] = np.stack([np.zeros(solid.sum()), pos[solid, 1]], 1)
    panes = vertices["color"][(kind & GLASS) != 0][:, :3].astype(float)
    glow = panes.mean(0) if len(panes) else np.array((201, 143, 60))
    fires = tuple(((x, y, -z), kind) for (x, y, z), kind in doc["asset"].get("extras", {}).get("fires", ()))
    return WorldModel(path.stem, vertices, array(prim["indices"]), fires, tuple((glow / max(1.0, glow.max())).tolist()))
