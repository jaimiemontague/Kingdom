"""Build characters: sculpt, animate, bake, export.

    & "$env:LOCALAPPDATA\\Programs\\blender-5.3.1-windows-x64\\blender.exe" --background --factory-startup `
        --python tools/character_forge/forge.py -- warrior ranger

No names builds the whole roster. Each character is ``roster/<name>.py`` with a
``build()`` that returns ``dict(sculpt=, clips={...}, height=, stride=)``.
Look at the result with ``tools/character_forge/preview.py``.
"""
import importlib
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))

from export import write_glb  # noqa: E402
import rig as rigging  # noqa: E402

OUT = HERE.parents[1] / "assets" / "models" / "characters"


def forge(name):
    started = time.perf_counter()
    made = importlib.import_module(f"roster.{name}").build()
    sculpt = made["sculpt"]
    mesh = sculpt.finish(**made.get("ao", {}))
    baked = {k: (c, *rigging.bake(sculpt.rig, c)) for k, c in made["clips"].items()}
    write_glb(OUT / f"{name}.glb", sculpt.rig, mesh, baked, height=made["height"], stride=made["stride"])
    print(f"FORGED {name}: {len(mesh['indices']) // 3} triangles, {len(mesh['pos'])} vertices, "
          f"{len(sculpt.rig.names)} joints, clips {sorted(baked)}, {time.perf_counter() - started:.1f}s", flush=True)


if __name__ == "__main__":
    names = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    failed = []
    for each in names or sorted(p.stem for p in (HERE / "roster").glob("*.py") if not p.stem.startswith("_")):
        try:
            forge(each)
        except Exception:
            import traceback
            traceback.print_exc()
            failed.append(each)
    if failed:
        print("FAILED", *failed, flush=True)
        sys.exit(1)
