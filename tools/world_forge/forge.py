"""Sculpt buildings, landmarks, trees and rocks, and write the game's model files.

    & "$env:LOCALAPPDATA\\Programs\\blender-5.3.1-windows-x64\\blender.exe" --background --factory-startup `
        --python tools/world_forge/forge.py -- house inn

No names builds everything. Each file in ``roster/`` holds one or more functions marked
``@model("buildings/house.glb")`` that return a finished ``Build``. A name is the roster file
(all its models) or one model's file name without ".glb".
Look at the result with ``tools/world_forge/preview.py``.
"""
import importlib
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))

from export import write_glb  # noqa: E402
from roster import MODELS  # noqa: E402

OUT = HERE.parents[1] / "assets" / "models"


def main(names):
    files = sorted(p.stem for p in (HERE / "roster").glob("*.py") if not p.stem.startswith("_"))
    failed = []
    wanted = set(names)
    for stem in files if not names or wanted - set(files) else [n for n in files if n in wanted]:
        try:
            importlib.import_module(f"roster.{stem}")
        except Exception:       # somebody else's file may be half written: only a problem if we came for it
            if names and stem not in wanted:
                print(f"skipped roster/{stem}.py: it does not load")
                continue
            import traceback
            traceback.print_exc()
            failed.append(stem)
    known = {Path(rel).stem for rel in MODELS} | {fn.__module__.split(".")[-1] for fn, _ in MODELS.values()}
    failed += sorted(wanted - known - set(failed))
    for rel, (fn, ao) in MODELS.items():
        if names and Path(rel).stem not in wanted and fn.__module__.split(".")[-1] not in wanted:
            continue
        started = time.perf_counter()
        try:
            mesh = fn().finish(**ao)
            write_glb(OUT / rel, mesh)
            lo, hi = mesh["pos"].min(0), mesh["pos"].max(0)
            print(f"FORGED {rel}: {len(mesh['indices']) // 3} triangles, x {lo[0]:.2f}..{hi[0]:.2f}  y {lo[1]:.2f}..{hi[1]:.2f}  "
                  f"z {lo[2]:.2f}..{hi[2]:.2f}, {(OUT / rel).stat().st_size // 1024} KB, {time.perf_counter() - started:.1f}s", flush=True)
        except Exception:
            import traceback
            traceback.print_exc()
            failed.append(rel)
    if failed:
        print("FAILED", *failed, flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
