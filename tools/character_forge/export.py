"""Write a finished character as a standard skinned glTF 2.0 file (.glb)."""
from __future__ import annotations

import json
import struct

import numpy as np

GENERATOR = "Kingdom Character Forge"


def write_glb(path, rig, mesh, baked, *, height, stride):
    """baked: {name: (Clip, rotations, positions)}"""
    blob = bytearray()
    views, accessors = [], []

    def put(data, kind, target=None, bounds=False, normalized=False):
        code = {"uint8": 5121, "uint16": 5123, "uint32": 5125, "float32": 5126}[str(data.dtype)]
        while len(blob) % 4:
            blob.append(0)
        view = {"buffer": 0, "byteOffset": len(blob), "byteLength": data.nbytes}
        if target:
            view["target"] = target
        blob.extend(data.tobytes())
        views.append(view)
        acc = {"bufferView": len(views) - 1, "componentType": code, "count": len(data), "type": kind}
        if normalized:
            acc["normalized"] = True
        if bounds:
            flat = data.reshape(len(data), -1)
            acc["min"], acc["max"] = flat.min(0).tolist(), flat.max(0).tolist()
        accessors.append(acc)
        return len(accessors) - 1

    count = len(mesh["pos"])
    color = np.ones((count, 4), np.uint16) * 65535
    color[:, :3] = np.rint(mesh["color"] * 65535)
    joints = np.zeros((count, 4), np.uint8)
    joints[:, :2] = mesh["joints"]
    weights = np.zeros((count, 4), np.uint8)
    weights[:, 1] = np.rint(mesh["weight"] * 255)
    weights[:, 0] = 255 - weights[:, 1]
    length = np.linalg.norm(mesh["normal"], axis=1, keepdims=True)      # a sliver's normal can round to nothing
    normal = np.where(length > 1e-6, mesh["normal"] / np.maximum(length, 1e-6), (0, 1, 0))
    index = mesh["indices"].astype(np.uint16 if count < 65536 else np.uint32)
    prim = {
        "attributes": {
            "POSITION": put(mesh["pos"].astype(np.float32), "VEC3", 34962, bounds=True),
            "NORMAL": put(normal.astype(np.float32), "VEC3", 34962),
            "COLOR_0": put(color, "VEC4", 34962, normalized=True),
            "JOINTS_0": put(joints, "VEC4", 34962),
            "WEIGHTS_0": put(weights, "VEC4", 34962, normalized=True),
            "_GLOW": put(mesh["glow"].astype(np.float32), "SCALAR", 34962),
            # material number, how sheltered, how worn (128 = flat), how dirty
            "_SURFACE": put(np.rint(mesh["surface"] * (1, 255, 255, 255)).astype(np.uint8), "VEC4", 34962),
        },
        "indices": put(index, "SCALAR", 34963), "material": 0,
    }
    n = len(rig.names)
    nodes = []
    for name in rig.names:
        parent = rig.parent[name]
        t = rig[name] - rig[parent] if parent else rig[name]
        nodes.append({"name": name, "translation": [round(v, 6) for v in t]})
    for i, name in enumerate(rig.names):
        kids = [k for k, c in enumerate(rig.names) if rig.parent[c] == name]
        if kids:
            nodes[i]["children"] = kids
    nodes.append({"name": path.stem, "mesh": 0, "skin": 0})
    inverse = np.tile(np.eye(4, dtype=np.float32), (n, 1, 1))
    inverse[:, 3, :3] = [-np.array(rig[name]) for name in rig.names]    # column-major
    skin = {"joints": list(range(n)), "inverseBindMatrices": put(inverse.reshape(n, 16), "MAT4"), "skeleton": 0}

    animations = []
    for clip_name, (clip, rot, pos) in baked.items():
        frames = len(rot)
        times = put(np.linspace(0, clip.seconds, frames).astype(np.float32), "SCALAR", bounds=True)
        samplers, channels = [], []
        for j, name in enumerate(rig.names):
            rest = nodes[j]["translation"]
            tracks = []
            if not np.allclose(rot[:, j], (0, 0, 0, 1), atol=1e-5):
                tracks.append(("rotation", rot[:, j].astype(np.float32), "VEC4"))
            if not np.allclose(pos[:, j], rest, atol=1e-5):
                tracks.append(("translation", pos[:, j].astype(np.float32), "VEC3"))
            for target, values, kind in tracks:
                samplers.append({"input": times, "output": put(values, kind), "interpolation": "LINEAR"})
                channels.append({"sampler": len(samplers) - 1, "target": {"node": j, "path": target}})
        if not channels:            # glTF needs at least one channel
            samplers.append({"input": times, "output": put(rot[:, 0].astype(np.float32), "VEC4")})
            channels.append({"sampler": 0, "target": {"node": 0, "path": "rotation"}})
        extras = {"loop": clip.loop}
        if clip.impact:
            extras["impact"] = clip.impact
        animations.append({"name": clip_name, "samplers": samplers, "channels": channels, "extras": extras})

    while len(blob) % 4:
        blob.append(0)
    radius = float(np.percentile(np.hypot(mesh["pos"][:, 0], mesh["pos"][:, 2]), 90))
    doc = {
        "asset": {"version": "2.0", "generator": GENERATOR,
                  "extras": {"height": round(height, 4), "stride": round(stride, 4), "radius": round(radius, 4)}},
        "scene": 0, "scenes": [{"nodes": [0, n]}], "nodes": nodes, "skins": [skin],
        "meshes": [{"name": path.stem, "primitives": [prim]}],
        "materials": [{"name": "Vertex colours", "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 1}}],
        "animations": animations, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}],
    }
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<4sIII", b"glTF", 2, 28 + len(text) + len(blob), len(text)) + b"JSON" + text
                     + struct.pack("<I", len(blob)) + b"BIN\0" + blob)
