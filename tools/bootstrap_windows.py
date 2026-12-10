"""Prepare or check the Windows development venv without changing .env.

From PowerShell: py -3.13 tools/bootstrap_windows.py --help
Setup notes: .cursor/plans/windows_development_setup.md
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


REPO_ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS = REPO_ROOT / "requirements.txt"
NATIVE_BUILD_HINT = (
    "noise 1.2.2 may need a native build on Python 3.13. Install Visual Studio "
    "2022 Build Tools with the Desktop development with C++ workload, MSVC "
    "x64/x86 tools and a Windows SDK, then retry. See "
    ".cursor/plans/windows_development_setup.md. (If the installed native DLL "
    "is blocked at import, the game uses its bit-exact pure-Python port.)"
)

# Metadata excludes direct-install URLs and environment variables (which can
# contain credentials). No providers are initialized and no .env is read.
CHECK_CODE = r'''
import importlib.metadata as metadata
import json
import platform
from pathlib import Path
import sys
from packaging.requirements import Requirement

for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    line = line.split("#", 1)[0].strip()
    if not line:
        continue
    req = Requirement(line)
    if req.marker is not None and not req.marker.evaluate():
        continue
    version = metadata.version(req.name)
    if version not in req.specifier:
        raise RuntimeError(f"{req.name} {version} does not satisfy {req.specifier}")

import numpy
import pygame
from panda3d.core import PandaSystem
from PIL import Image

# Perlin noise (WD D-3): the game uses native `noise` when its DLL loads and
# otherwise the bit-exact pure-Python port game.sim.perlin_compat. A blocked
# native DLL (e.g. Windows App Control) is therefore NOT fatal; any native/port
# disagreement IS (it would make worlds machine-dependent).
from game.sim.perlin_compat import pnoise2 as port_pnoise2
try:
    import noise
except ImportError:
    noise = None
# (x, y, kwargs, expected float hex) -- the underground probe is a value the
# native DLL itself produced in wk155 evidence.
probes = [
    (0.25, 0.5, {"base": 1}, None),
    (124.5 * 0.04, 77.0 * 0.04, {"base": 1}, "0x1.ea9ea00000000p-5"),
    (5 * 0.3 + 53.1875, 17 * 0.3 + 10.4609375, {"octaves": 2, "base": 0}, "-0x1.63f0ae0000000p-4"),
]
for x, y, kwargs, expected in probes:
    port_value = port_pnoise2(x, y, **kwargs)
    assert isinstance(port_value, float)
    assert expected is None or port_value.hex() == expected, "pure-Python noise port drifted"
    if noise is not None:
        assert noise.pnoise2(x, y, **kwargs).hex() == port_value.hex(), (
            "native noise and the pure-Python port disagree")

surface = pygame.Surface((2, 2), pygame.SRCALPHA, 32)
pixels = pygame.surfarray.pixels2d(surface)
assert isinstance(pixels, numpy.ndarray) and pixels.shape == (2, 2)
del pixels
print(json.dumps({
    "python": sys.version,
    "executable": sys.executable,
    "platform": platform.platform(),
    "noise_impl": "native" if noise is not None else "pure-python port (native noise not importable)",
    "packages": sorted({f"{d.metadata['Name']}=={d.version}" for d in metadata.distributions()}),
}, indent=2))
'''


def child_environment(repo_root: Path) -> dict[str, str]:
    """Isolate bytecode from OneDrive; leave the caller's environment intact."""
    env = os.environ.copy()
    repo_id = hashlib.sha256(str(repo_root).encode("utf-8")).hexdigest()[:12]
    cache_root = Path(env.get("LOCALAPPDATA") or tempfile.gettempdir())
    env["PYTHONPYCACHEPREFIX"] = str(cache_root / "Kingdom" / "pycache" / repo_id)
    env["PYTHON_DOTENV_DISABLED"] = "1"
    env["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    return env


def run(command: list[str], env: dict[str, str], *, capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(command, cwd=REPO_ROOT, env=env, check=True,
                          capture_output=capture, text=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--venv", type=Path, default=REPO_ROOT / ".venv",
                        help="Development venv directory (default: repository .venv).")
    parser.add_argument("--check-only", action="store_true",
                        help="Check the existing venv offline; do not create it or install packages.")
    parser.add_argument("--constraints", type=Path,
                        help="Optional pip constraints for an explicitly chosen environment snapshot.")
    args = parser.parse_args(argv)
    if sys.platform != "win32":
        parser.error("This bootstrap targets Windows; see requirements.txt for other platforms.")

    venv_dir = args.venv.resolve()
    python = venv_dir / "Scripts" / "python.exe"
    if args.constraints and not args.constraints.is_file():
        parser.error(f"Constraints file does not exist: {args.constraints}")
    if args.check_only and args.constraints:
        parser.error("--constraints applies to installation; omit it with --check-only.")
    env = child_environment(REPO_ROOT)
    try:
        if not python.is_file():
            if args.check_only:
                parser.error(f"No venv Python at {python}; run without --check-only to create it.")
            if venv_dir.exists() and any(venv_dir.iterdir()):
                parser.error(f"Refusing to reuse a nonempty directory without a venv Python: {venv_dir}")
            if sys.version_info < (3, 13):
                parser.error("Create the development environment with Python 3.13 or newer.")
            run([sys.executable, "-m", "venv", str(venv_dir)], env)
        if not (venv_dir / "pyvenv.cfg").is_file():
            parser.error(f"Not a Python venv: {venv_dir}")
        run([str(python), "-c", "import sys; assert sys.version_info >= (3, 13), 'Python 3.13+ required'"], env)
        if not args.check_only:
            command = [str(python), "-m", "pip", "install", "-r", str(REQUIREMENTS)]
            if args.constraints:
                command.extend(["-c", str(args.constraints.resolve())])
            print(NATIVE_BUILD_HINT, flush=True)
            # No --upgrade: preserve already-satisfied packages in an existing venv.
            run(command, env)
        run([str(python), "-m", "pip", "check"], env)
        checked = run([str(python), "-c", CHECK_CODE, str(REQUIREMENTS)], env, capture=True)
        provenance = json.loads(checked.stdout)
        provenance["requirements_sha256"] = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
        provenance["constraints_sha256"] = (
            hashlib.sha256(args.constraints.read_bytes()).hexdigest() if args.constraints else None
        )
        provenance["check_only"] = args.check_only
        output = REPO_ROOT / "local" / "setup"
        output.mkdir(parents=True, exist_ok=True)
        (output / "installed_packages.txt").write_text("\n".join(provenance["packages"]) + "\n", encoding="utf-8")
        (output / "environment.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
        print(f"Dependency checks passed. Package provenance: {output}")
        print("Full QA is separate: .\\.venv\\Scripts\\python.exe tools/qa_smoke.py --quick")
        return 0
    except subprocess.CalledProcessError as exc:
        if exc.stdout:
            print(exc.stdout, file=sys.stderr)
        if exc.stderr:
            print(exc.stderr, file=sys.stderr)
        print(f"Dependency setup/check failed (exit {exc.returncode}). {NATIVE_BUILD_HINT}", file=sys.stderr)
        return exc.returncode or 1


if __name__ == "__main__":
    raise SystemExit(main())
