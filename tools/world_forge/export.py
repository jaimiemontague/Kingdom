"""Write a finished building or plant as a plain glTF 2.0 file (.glb)."""
from __future__ import annotations

import json
import struct

import numpy as np

GENERATOR = "Kingdom World Forge"       # game/graphics/world_model_asset.py looks for this


def write_glb(path, mesh):
    blob, views, accessors = bytearray(), [], []

    def put(data, kind, target, bounds=False, normalized=False):
        code = {"uint8": 5121, "uint16": 5123, "uint32": 5125, "float32": 5126}[str(data.dtype)]
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": data.nbytes, "target": target})
        blob.extend(data.tobytes())
        acc = {"bufferView": len(views) - 1, "componentType": code, "count": len(data), "type": kind}
        if normalized:
            acc["normalized"] = True
        if bounds:
            acc["min"], acc["max"] = data.min(0).tolist(), data.max(0).tolist()
        accessors.append(acc)
        return len(accessors) - 1

    count = len(mesh["pos"])
    color = np.ones((count, 4), np.uint16) * 65535
    color[:, :3] = np.rint(mesh["color"] * 65535)
    length = np.linalg.norm(mesh["normal"], axis=1, keepdims=True)
    normal = np.where(length > 1e-6, mesh["normal"] / np.maximum(length, 1e-6), (0, 1, 0))
    prim = {
        "attributes": {
            "POSITION": put(mesh["pos"].astype(np.float32), "VEC3", 34962, bounds=True),
            "NORMAL": put(normal.astype(np.float32), "VEC3", 34962),
            "COLOR_0": put(color, "VEC4", 34962, normalized=True),
            "TEXCOORD_0": put((mesh["uv"] * (1, -1) + (0, 1)).astype(np.float32), "VEC2", 34962),
            # material and flags, how sheltered, how worn (128 = flat; on leaves: sway), how dirty
            "_SURFACE": put(np.rint(np.clip(mesh["surface"] * (1, 255, 255, 255), 0, 255)).astype(np.uint8), "VEC4", 34962),
            "_LAMPLIGHT": put(mesh["lamp"].astype(np.float32), "SCALAR", 34962),
        },
        "indices": put(mesh["indices"].astype(np.uint16 if count < 65536 else np.uint32), "SCALAR", 34963), "material": 0,
    }
    while len(blob) % 4:
        blob.append(0)
    doc = {
        "asset": {"generator": GENERATOR, "version": "2.0", "extras": {"fires": [[[round(float(v), 3) for v in at], kind] for at, kind in mesh["fires"]]}},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": path.stem, "mesh": 0}],
        "meshes": [{"name": path.stem, "primitives": [prim]}],
        "materials": [{"name": "Vertex colours", "doubleSided": True, "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 1}}],
        "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}],
    }
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<4sIII", b"glTF", 2, 28 + len(text) + len(blob), len(text)) + b"JSON" + text
                     + struct.pack("<I", len(blob)) + b"BIN\0" + blob)
