"""Exit zero and nominal tick counts cannot stand in for real capture evidence."""
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "wk154_capture_verified", ROOT / ".cursor/plans/evidence/wk154_qa/capture_clipping_verified.py")
CAPTURE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CAPTURE)


def test_successful_ursina_exit_without_final_manifest_fails(monkeypatch, tmp_path):
    original_install = CAPTURE.audit._install_capture_patch
    original_finalize = CAPTURE.audit._finalize_manifest
    monkeypatch.setattr(CAPTURE.audit, "_parse_args", lambda: SimpleNamespace(
        proof=True, full=False, dry_run=False, out=str(tmp_path)))
    def early_exit():
        raise SystemExit(0)
    monkeypatch.setattr(CAPTURE.audit, "main", early_exit)
    with pytest.raises(FileNotFoundError):
        CAPTURE.main()
    assert CAPTURE.audit._install_capture_patch is original_install
    assert CAPTURE.audit._finalize_manifest is original_finalize


def test_complete_artifacts_required_in_addition_to_verified_actual_time(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    outputs = []
    for index in range(1, 21):
        name = f"unit-fixture-{index}.png"
        path = raw / name
        Image.new("RGB", (1536, 864), (index, 20, 30)).save(path)
        outputs.append(dict(index=index, filename=name, pose_key=str(index),
                            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                            sim_tick=index * 60, sim_ms=index * 3000, candidate_count=1))
    manifest = {
        "completed_ticks": 1200, "completed_shots": 20,
        "pose_catalog": [{"key": str(i)} for i in range(1, 21)], "outputs": outputs,
        "actual_time_verification": dict(every_step_verified=True, paused=False,
            initial_sim_ms=0, final_sim_ms=60000, elapsed_sim_ms=60000,
            completed_50ms_steps=1200, source_drift=[], source_files_unchanged=1),
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "candidates.csv").write_text("unit_id\n" + "fixture\n" * 20, encoding="utf-8")
    assert CAPTURE.verify_capture_output(tmp_path, expected_ticks=1200, expected_shots=20)["pass"]

    # Nominal ticks and all PNGs still exist, but a frozen real clock is rejected.
    manifest["actual_time_verification"]["elapsed_sim_ms"] = 50
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(AssertionError):
        CAPTURE.verify_capture_output(tmp_path, expected_ticks=1200, expected_shots=20)
    manifest["actual_time_verification"]["elapsed_sim_ms"] = 60000
    path.write_text(json.dumps(manifest), encoding="utf-8")
    (raw / outputs[-1]["filename"]).unlink()
    with pytest.raises(FileNotFoundError):
        CAPTURE.verify_capture_output(tmp_path, expected_ticks=1200, expected_shots=20)
