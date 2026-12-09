"""Safe native floor inputs and deterministic data, independent of Python hash."""
from dataclasses import asdict
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys

import pytest

# `noise` is an optional native C extension. On Jaimie's current machine the
# Windows Application Control policy blocks the compiled `_perlin` DLL, so a
# bare `import noise` makes the WHOLE suite's collection error out (plain
# ImportError raised from inside the package, not ModuleNotFoundError). Guard
# it conditionally: every test still collects and reports SKIPPED (visible
# under -rs) when the DLL is blocked, and runs in full on machines where
# `noise` loads. (Module-level pytest.importorskip would skip identically but
# exits 5/NO_TESTS_COLLECTED on a solo run under pytest 9, so the collected
# skipif form is used.) Durable fix: WD-D3 pure-Python noise parity port
# (wave wk157).
try:
    import noise
except ImportError:  # e.g. "An Application Control policy has blocked this file"
    noise = None

pytestmark = pytest.mark.skipif(
    noise is None,
    reason="native 'noise' C extension unavailable "
           "(e.g. Windows App Control blocks the _perlin DLL on this machine)",
)

from config import UNDERGROUND_CAVE_NOISE_FREQ, UNDERGROUND_DEPTH
from game.entities.poi import PointOfInterest, POI_DEFINITIONS
from game.sim.determinism import get_rng
from game.underground import generate_underground_area


@pytest.mark.parametrize("position", [(169, 90), (0, 0), (255, 255), (64, 128)])
def test_native_floor_inputs_use_safe_base_and_keep_sample_spacing(monkeypatch, position):
    """Reject unsafe inputs before entering C; retain the actual C implementation."""
    calls = []
    native = noise.pnoise2

    def checked_noise(x, y, **kwargs):
        # With base0, the512-entry permutation table's nested sums are<=510.
        assert kwargs["base"] == 0
        assert kwargs["octaves"] == 2
        assert math.isfinite(x) and math.isfinite(y)
        assert 0 <= x < 512 and 0 <= y < 512
        calls.append((x, y))
        return native(x, y, **kwargs)

    monkeypatch.setattr(noise, "pnoise2", checked_noise)
    poi = PointOfInterest(*position, POI_DEFINITIONS["poi_cave_entrance"])
    area = generate_underground_area(poi, random.Random(147))
    assert len(calls) == area.total_width * area.total_height
    assert 0 <= calls[0][0] < 256 and 0 <= calls[0][1] < 256
    assert calls[1][0] - calls[0][0] == pytest.approx(UNDERGROUND_CAVE_NOISE_FREQ)
    assert calls[area.total_width][1] - calls[0][1] == pytest.approx(UNDERGROUND_CAVE_NOISE_FREQ)
    assert all(math.isfinite(h) for row in area.floor_heightmap for h in row)


@pytest.mark.parametrize("poi_type", ["poi_cave_entrance", "poi_mine_entrance"])
def test_noise_availability_cannot_change_gameplay_layout_or_rng(monkeypatch, poi_type):
    poi = PointOfInterest(169, 90, POI_DEFINITIONS[poi_type])
    native_rng, fallback_rng = random.Random(123), random.Random(123)
    stdlib_before, shared_before = random.getstate(), get_rng().getstate()
    with_noise = generate_underground_area(poi, native_rng)
    # Missing optional native dependency must retain the original flat fallback.
    monkeypatch.setitem(sys.modules, "noise", None)
    without_noise = generate_underground_area(poi, fallback_rng)
    native_fields, fallback_fields = asdict(with_noise), asdict(without_noise)
    native_fields.pop("floor_heightmap")
    floor = fallback_fields.pop("floor_heightmap")
    assert native_fields == fallback_fields
    assert all(h == -UNDERGROUND_DEPTH for row in floor for h in row)
    assert native_rng.getstate() == fallback_rng.getstate()
    assert random.getstate() == stdlib_before
    assert get_rng().getstate() == shared_before


def test_recomputing_floor_does_not_depend_on_or_advance_rng():
    poi = PointOfInterest(169, 90, POI_DEFINITIONS["poi_cave_entrance"])
    rng = random.Random(3)
    area = generate_underground_area(poi, rng)
    before = asdict(area)
    for _ in range(19):
        rng.random()
    advanced = rng.getstate()
    area.compute_layout(rng)
    assert asdict(area) == before
    assert rng.getstate() == advanced


def test_floor_exactly_repeats_across_fresh_python_hash_seeds():
    # This observes the actual producer's float bits, not a duplicate offset formula.
    code = """
import json, random
from game.entities.poi import PointOfInterest, POI_DEFINITIONS
from game.underground import generate_underground_area
floors = []
for position in ((169,90),(0,0),(255,255),(64,128)):
    poi = PointOfInterest(*position, POI_DEFINITIONS['poi_cave_entrance'])
    area = generate_underground_area(poi, random.Random(147))
    floors.append([[h.hex() for h in row] for row in area.floor_heightmap])
print('FLOORS=' + json.dumps(floors, separators=(',',':')))
"""
    outputs = []
    for seed in (0, 1, 42):
        env = os.environ.copy()
        env.update(PYTHONHASHSEED=str(seed), SIM_SEED="3", DETERMINISTIC_SIM="1",
                   PYTHON_DOTENV_DISABLED="1", SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        child = subprocess.run([sys.executable, "-c", code],
                               cwd=Path(__file__).resolve().parents[1], env=env,
                               capture_output=True, text=True, timeout=20)
        assert child.returncode == 0, child.stderr
        lines = [line[7:] for line in child.stdout.splitlines() if line.startswith("FLOORS=")]
        assert len(lines) == 1
        outputs.append(json.loads(lines[0]))
    assert outputs[0] == outputs[1] == outputs[2]
    assert len({json.dumps(floor) for floor in outputs[0]}) == 4
