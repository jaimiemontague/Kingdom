"""Rigged 3D character models: GLB reader and pose baker (no Panda objects here).

``tools/character_forge`` sculpts and animates the models and writes them to
``assets/models/characters/<name>.glb`` as ordinary skinned glTF files. This
module turns one file into two arrays the GPU can use directly:

* an interleaved vertex table (position, normal, colour, two joints, one weight,
  glow, and what the surface is made of), and
* a table of skinning matrices, one row block per animation frame.

Playing an animation is then just choosing two rows and a blend factor per unit,
so a crowd costs one instanced draw per character type (``unit_model_batch``).

glTF is right-handed with +Z towards the viewer; the game world is left-handed
with +Z away from the default camera. Everything is mirrored in Z on load, so a
model that faces +Z in its file faces the default camera at yaw 0.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import json
import logging
import os
import struct

import numpy as np

from game.paths import PROJECT_ROOT

MODEL_DIR = PROJECT_ROOT / "assets" / "models" / "characters"
SURFACES = MODEL_DIR / "surfaces.png"       # one square tile per material, stacked (character_forge/surfaces.py)
GENERATOR = "Kingdom Character Forge"
_LOG = logging.getLogger(__name__)

# In-game standing height (world units, 1 = one tile) of each character's
# nominal body height. Hats, horns and raised weapons extend past it.
# Enemy ``size`` still multiplies bosses on top of this.
WORLD_HEIGHT = {
    "warrior": 1.02, "ranger": 1.00, "rogue": 0.98, "wizard": 1.00, "cleric": 1.00,
    "guard": 0.98, "peasant": 0.86, "peasant_builder": 0.86, "tax_collector": 0.90, "herald": 0.90,
    "goblin": 0.78, "skeleton": 0.94, "skeleton_archer": 0.94, "bandit": 0.94, "zombie": 0.94,
    "wolf": 0.66, "spider": 0.62,
    "goblin_warchief": 0.92, "bandit_lord": 0.94, "demon_overlord": 1.02, "dragon": 1.00,
}

VERTEX_DTYPE = np.dtype([
    ("vertex", "<f4", 3), ("normal", "<f4", 3), ("color", "u1", 4), ("skin", "<f4", 4), ("surface", "u1", 4),
])


def unit_models_env_enabled() -> bool:
    """3D characters are the default. ``KINGDOM_UNIT_MODELS=0`` restores the billboards."""
    return os.environ.get("KINGDOM_UNIT_MODELS", "1").strip().lower() not in ("0", "false", "no", "off")


@dataclass(frozen=True)
class ModelClip:
    first: int          # first frame's row block in the bone table
    frames: int
    seconds: float
    loop: bool
    impact: float = 0.0  # fraction of the clip at which an attack connects

    def rows(self, t: float) -> tuple[float, float, float]:
        """Two neighbouring frames and their blend for clip fraction ``t``."""
        if self.loop:
            f = (t % 1.0) * self.frames
            a = int(f) % self.frames
            return self.first + a, self.first + (a + 1) % self.frames, f - int(f)
        f = min(1.0, max(0.0, t)) * (self.frames - 1)
        a = min(int(f), max(0, self.frames - 2))
        return self.first + a, self.first + min(a + 1, self.frames - 1), f - a


@dataclass(frozen=True)
class UnitModel:
    name: str
    vertices: np.ndarray    # VERTEX_DTYPE
    indices: np.ndarray     # u2/u4 triangle list
    joints: tuple[str, ...]
    bones: np.ndarray       # float32 [frames * joints, 3, 4]
    clips: dict[str, ModelClip] = field(hash=False)
    height: float           # nominal body height in model metres
    stride: float           # ground covered by one walk loop, model metres
    radius: float           # half width, model metres
    top: float              # head height standing at rest, model metres (ignores spear and horn tips)

    @property
    def world_scale(self) -> float:
        return WORLD_HEIGHT.get(self.name, 0.94) / self.height

    def clip(self, *names: str) -> ModelClip:
        for name in names:
            if name in self.clips:
                return self.clips[name]
        return self.clips["idle"]


_COMPONENT = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def _quat_to_matrix(q: np.ndarray) -> np.ndarray:
    x, y, z, w = np.moveaxis(q, -1, 0)
    return np.stack([
        1 - 2*(y*y + z*z), 2*(x*y - z*w), 2*(x*z + y*w),
        2*(x*y + z*w), 1 - 2*(x*x + z*z), 2*(y*z - x*w),
        2*(x*z - y*w), 2*(y*z + x*w), 1 - 2*(x*x + y*y),
    ], axis=-1).reshape(q.shape[:-1] + (3, 3))


def read_model(path) -> UnitModel:
    """Parse a Character Forge GLB and bake every clip to skinning matrices."""
    raw = path.read_bytes()
    magic, version, length, json_len = struct.unpack_from("<4sIII", raw)
    if (magic, version, length) != (b"glTF", 2, len(raw)):
        raise ValueError("invalid GLB header")
    doc = json.loads(raw[20:20 + json_len])
    if doc["asset"].get("generator") != GENERATOR:
        raise ValueError("not a Character Forge model")
    blob = memoryview(raw)[28 + json_len:]

    def array(index: int) -> np.ndarray:
        acc = doc["accessors"][index]
        view = doc["bufferViews"][acc["bufferView"]]
        width = _WIDTH[acc["type"]]
        out = np.frombuffer(blob, _COMPONENT[acc["componentType"]], acc["count"] * width,
                            view.get("byteOffset", 0) + acc.get("byteOffset", 0))
        return out.reshape(acc["count"], width) if width > 1 else out

    prim = doc["meshes"][0]["primitives"][0]
    attrs = prim["attributes"]
    pos = array(attrs["POSITION"])
    vertices = np.zeros(len(pos), VERTEX_DTYPE)
    vertices["vertex"] = pos * (1, 1, -1)
    vertices["normal"] = array(attrs["NORMAL"]) * (1, 1, -1)
    linear = array(attrs["COLOR_0"])[:, :3].astype(np.float32) / 65535.0
    vertices["color"][:, :3] = np.rint(255 * linear ** (1 / 2.2))
    vertices["color"][:, 3] = 255
    vertices["skin"][:, :2] = array(attrs["JOINTS_0"])[:, :2]
    vertices["skin"][:, 2] = array(attrs["WEIGHTS_0"])[:, 1] / 255.0
    vertices["skin"][:, 3] = array(attrs["_GLOW"])
    vertices["surface"] = array(attrs["_SURFACE"])
    # No winding change: the left-handed view mirrors the mirrored mesh straight back.
    indices = array(prim["indices"])

    skin = doc["skins"][0]
    joint_nodes = skin["joints"]
    order = {node: i for i, node in enumerate(joint_nodes)}
    parent = [-1] * len(joint_nodes)
    for node, i in order.items():
        for child in doc["nodes"][node].get("children", ()):
            if child in order:
                parent[order[child]] = i
    rest = np.array([doc["nodes"][n].get("translation", (0, 0, 0)) for n in joint_nodes], np.float32)
    bind = rest.copy()
    for i, p in enumerate(parent):
        if p >= 0:
            bind[i] += bind[p]

    rows, clips, first = [], {}, 0
    for anim in doc["animations"]:
        times = array(anim["samplers"][0]["input"])
        count = len(times)
        rot = np.zeros((count, len(rest), 4), np.float32)
        rot[..., 3] = 1
        move = np.tile(rest, (count, 1, 1))
        for channel in anim["channels"]:
            joint = order[channel["target"]["node"]]
            values = array(anim["samplers"][channel["sampler"]]["output"])
            (rot if channel["target"]["path"] == "rotation" else move)[:, joint] = values
        local = _quat_to_matrix(rot)
        world = np.empty_like(local)
        origin = np.empty_like(move)
        for i, p in enumerate(parent):
            if p < 0:
                world[:, i], origin[:, i] = local[:, i], move[:, i]
            else:
                world[:, i] = world[:, p] @ local[:, i]
                origin[:, i] = origin[:, p] + np.einsum("fij,fj->fi", world[:, p], move[:, i])
        block = np.empty((count, len(rest), 3, 4), np.float32)
        block[..., :3] = world
        block[..., 3] = origin - np.einsum("fjab,jb->fja", world, bind)
        block[..., 2, :] *= -1      # S * M * S, S = diag(1, 1, -1)
        block[..., :, 2] *= -1
        rows.append(block.reshape(-1, 3, 4))
        extras = anim.get("extras", {})
        loop = bool(extras.get("loop", True))
        # A loop's file repeats frame 0 at the end for other viewers. Drop it.
        used = count - 1 if loop and count > 2 else count
        clips[anim["name"]] = ModelClip(first, used, float(times[-1]), loop, float(extras.get("impact", 0.0)))
        first += count
    extras = doc["asset"].get("extras", {})
    bones = np.concatenate(rows)
    rest_pose = bones[clips["idle"].first * len(rest):][:len(rest), 1]
    point = np.c_[vertices["vertex"], np.ones(len(vertices), np.float32)]
    j0, j1, w1 = vertices["skin"][:, 0].astype(int), vertices["skin"][:, 1].astype(int), vertices["skin"][:, 2]
    y = (rest_pose[j0] * point).sum(1) * (1 - w1) + (rest_pose[j1] * point).sum(1) * w1
    return UnitModel(
        name=path.stem, vertices=vertices, indices=indices,
        joints=tuple(doc["nodes"][n]["name"] for n in joint_nodes),
        bones=bones, clips=clips, top=float(np.percentile(y, 99)),
        height=float(extras["height"]), stride=float(extras["stride"]), radius=float(extras["radius"]),
    )


def read_surfaces() -> tuple[int, np.ndarray]:
    """(tile size, RGBA rows) of the shared material tiles; row 0 is the bottom of the first tile."""
    import pygame

    sheet = pygame.image.load(str(SURFACES))
    size, height = sheet.get_size()
    return size, np.frombuffer(pygame.image.tobytes(sheet, "RGBA"), np.uint8).reshape(height, size, 4)


@lru_cache(maxsize=None)
def load_model(name: str) -> UnitModel | None:
    """The cached model for a unit type, or None when it has no usable file."""
    if not name.isidentifier():
        return None
    path = MODEL_DIR / f"{name}.glb"
    if not path.is_file():
        return None
    try:
        return read_model(path)
    except (ValueError, KeyError, IndexError, OSError, struct.error):
        _LOG.exception("Could not read %s; that unit falls back to its billboard", path)
        return None
