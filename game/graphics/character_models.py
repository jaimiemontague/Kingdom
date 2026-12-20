"""Project Kingdom's rigged low-poly GLBs into the shared unit atlas once.

This small reader is deliberately specific to tools/build_character_models.py:
flat triangle lists, rigid skin, Z-axis joint rotations and a single root.
Moving the work to clip creation keeps models out of the per-actor draw loop.
"""
from functools import lru_cache
import json
import logging
import os
import struct

import config
import numpy as np
import pygame

from game.graphics.animation import AnimationClip
from game.paths import PROJECT_ROOT


_ENABLED = os.getenv("KINGDOM_CHARACTER_MODELS", "1") != "0"
_ROOT = PROJECT_ROOT / "assets" / "models"
_LOG = logging.getLogger(__name__)


def _read(path):
    raw = path.read_bytes()
    magic, version, length, n = struct.unpack_from("<4sIII", raw)
    if (magic, version, length) != (b"glTF", 2, len(raw)):
        raise ValueError("Invalid GLB header")
    doc = json.loads(raw[20:20+n])
    if doc["asset"].get("generator") != "Kingdom Miniatures":
        raise ValueError("Expected Kingdom rigid skin format")
    data = memoryview(raw)[28+n:]

    def array(index):
        accessor = doc["accessors"][index]
        view = doc["bufferViews"][accessor["bufferView"]]
        dtype = "<f4" if accessor["componentType"] == 5126 else "u1"
        out = np.frombuffer(data, dtype, count=view["byteLength"]//np.dtype(dtype).itemsize,
                            offset=view.get("byteOffset", 0))
        return out.reshape(accessor["count"], -1)

    return doc, array


def _project(points, colors, size, name):
    # Shallow three-quarter view with broad cool skylight and warm key.
    # Face sorting happens at load only. Supersample to retain fine equipment.
    width = size*3
    pose = points.reshape(-1, 3, 3)
    normal = np.cross(pose[:, 1]-pose[:, 0], pose[:, 2]-pose[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-6)
    light = np.clip(.76 + normal @ np.array([-.32, .39, .23], np.float32), .46, 1.22)
    rgb = np.minimum(255, colors * light[:, None] + [4, 3, 8]).astype(np.uint8)
    # Recessed faces first. The dark edge is external, never between triangles.
    idx = (pose[:,:,2].mean(axis=1)).argsort(kind="stable")
    xy = (pose[:, :, :2]*[1,-1] + [23,44])*(width/48)
    xy = xy.round().astype(np.int32)
    if name != "dragon":
        idx = idx[normal[idx,2] > .001]
    frame = pygame.Surface((width, width), pygame.SRCALPHA)
    draw = pygame.draw.polygon
    frame.lock()
    for color, tri in zip(rgb[idx].tolist(), xy[idx].tolist()):
        draw(frame, color, tri)
    frame.unlock()
    # Leave transparent space around the outside to avoid atlas bleed.
    ink = pygame.mask.from_surface(frame).to_surface(setcolor=(23,19,36,255), unsetcolor=(0,0,0,0))
    result = pygame.Surface((width, width), pygame.SRCALPHA)
    pen = max(1, round(width/64))
    for offset in ((0,pen), (pen,0), (0,-pen), (-pen,0)):
        result.blit(ink, offset)
    result.blit(frame, (0,0))
    # Reserve a gutter so bilinear sampling never exposes a neighbouring cell.
    pygame.draw.rect(result, (0,0,0,0), result.get_rect(), 3)
    return pygame.transform.smoothscale(result, (size,size))


def _convert(path, size):
    doc, array = _read(path)
    attrs = doc["meshes"][0]["primitives"][0]["attributes"]
    skin = doc["skins"][0]
    bones = array(attrs["JOINTS_0"])[:,0]
    pivots = np.array([doc["nodes"][j]["translation"] for j in skin["joints"]], np.float32)
    local = array(attrs["POSITION"]) - pivots[bones]
    linear = array(attrs["COLOR_0"])[::3,:3].astype(np.float32)/255
    colors = 255*linear**(1/2.2)
    view = np.array([[.993, .025, -.117], [0,.978,.21], [.12,-.21,.97]], np.float32)
    clips = {}
    for animation in doc["animations"]:
        samplers = animation["samplers"]
        times = array(samplers[0]["input"])[:,0]
        count = len(times)
        offsets = np.tile(pivots, (count,1,1))
        angles = np.zeros((count,len(pivots)), np.float32)
        for channel in animation["channels"]:
            target = channel["target"]
            values = array(samplers[channel["sampler"]]["output"])
            if target["path"] == "translation":
                offsets[:, target["node"]] = values
            else:
                angles[:, target["node"]] = 2*np.arctan2(values[:,2], values[:,3])
        angles[:,1:] += angles[:,0:1]
        frames = []
        for off, angle in zip(offsets, angles):
            c, s = np.cos(angle), np.sin(angle)
            rot = np.tile(np.eye(3,dtype=np.float32), (len(pivots),1,1))
            rot[:,0,0], rot[:,1,1], rot[:,0,1], rot[:,1,0] = c,c,s,-s
            off[1:] = off[1:] @ rot[0] + off[0]
            points = np.einsum("vi,vij->vj", local, rot[bones]) + off[bones]
            frames.append(_project(points @ view, colors, size, path.stem))
        clips[animation["name"]] = AnimationClip(frames, float(times[1]), animation["extras"]["loop"])
    return clips


@lru_cache(maxsize=64)
def _master(group, name):
    if not _ENABLED or not name.isidentifier():
        return None
    path = _ROOT/group/(name+".glb")
    if not path.is_file():
        return None
    try:
        return _convert(path, config.UNIT_ATLAS_CELL_PX)
    except (ValueError, KeyError, IndexError, OSError, struct.error):
        _LOG.exception("Could not read %s, using the legacy unit art", path)
        return None


def model_clips(group, name, size):
    clips = _master(group, name)
    if not clips or size == config.UNIT_ATLAS_CELL_PX:
        return clips
    scale = pygame.transform.smoothscale if size < config.UNIT_ATLAS_CELL_PX else pygame.transform.scale
    return {action: AnimationClip([scale(f, (size, size)) for f in clip.frames], clip.frame_time_sec, clip.loop)
            for action, clip in clips.items()}
