"""Existing WK150 capture with an actual simulation-time integrity contract.

QA-only wrapper: unchanged fixture/poses/CSV/rubric; no production patches.
Request the asserted framebuffer size and fail if a nominal tick is paused.
"""
from pathlib import Path
import hashlib
import csv
import json
import sys

SCRIPT_PATH = Path(__file__).resolve()
ROOT = SCRIPT_PATH.parents[4]
sys.path.insert(0, str(ROOT))

from tools import capture_clipping_audit as audit


def source_hashes():
    paths = {SCRIPT_PATH, ROOT / "config.py", ROOT / "main.py"}
    for directory in ("game", "ai", "tools", "tests"):
        paths.update((ROOT / directory).rglob("*.py"))
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(paths) if not any(x in p.parts for x in ("__pycache__", "node_modules", ".venv"))}


original_finalize = audit._finalize_manifest


def finalize_with_actual_time(state):
    engine = state["engine"]
    verified = engine._wk154_capture_clock
    actual_elapsed = int(engine.sim._sim_now_ms) - verified["initial_sim_ms"]
    expected_elapsed = int(state["target_ticks"]) * 50
    assert actual_elapsed == expected_elapsed, (actual_elapsed, expected_elapsed)
    assert verified["completed_steps"] == int(state["target_ticks"])
    assert not engine.paused, "Capture ended in a paused/defeated session"
    current = source_hashes()
    drift = sorted(p for p in verified["source_hashes"].keys() | current.keys()
                   if verified["source_hashes"].get(p) != current.get(p))
    assert not drift, f"Source drift during native audit: {drift}"
    original_finalize(state)
    manifest = json.loads(state["manifest_path"].read_text(encoding="utf-8"))
    manifest["actual_time_verification"] = {
        "initial_sim_ms": verified["initial_sim_ms"],
        "final_sim_ms": int(engine.sim._sim_now_ms),
        "elapsed_sim_ms": actual_elapsed,
        "completed_50ms_steps": verified["completed_steps"],
        "presentation_hold_calls": verified["hold_calls"],
        "paused": bool(engine.paused),
        "every_step_verified": True,
        "source_files_unchanged": len(current),
        "source_drift": drift,
        "fixture_limit": "WK150 fixed 60 buildings/30 heroes; ordinary enemies/workers/guards disabled by the existing audit fixture. Separate all-kind combat movement soak required.",
    }
    manifest["source_hashes"] = verified["source_hashes"]
    state["manifest_path"].write_text(json.dumps(manifest, indent=2), encoding="utf-8")


original_install = audit._install_capture_patch


def install_verified_capture(ns, out_dir):
    original_install(ns, out_dir)
    from game.graphics import ursina_app
    previous_init = ursina_app.UrsinaApp.__init__

    def init(self, ai_controller_factory):
        previous_init(self, ai_controller_factory)
        from panda3d.core import WindowProperties
        from ursina import application
        properties = WindowProperties()
        properties.setSize(*audit.LOCKED_CAPTURE_RESOLUTION)
        application.base.win.requestProperties(properties)
        engine = self.engine
        verified = {
            "initial_sim_ms": int(engine.sim._sim_now_ms),
            "completed_steps": 0, "hold_calls": 0,
            "source_hashes": source_hashes(),
        }
        engine._wk154_capture_clock = verified
        previous_tick = engine.tick_simulation

        def tick(dt):
            before = int(engine.sim._sim_now_ms)
            before_tick = int(engine._sim_tick_counter)
            result = previous_tick(dt)
            after = int(engine.sim._sim_now_ms)
            delta_tick = int(engine._sim_tick_counter) - before_tick
            assert delta_tick in (0, 1), (delta_tick, before, after)
            assert after - before == delta_tick * 50, (delta_tick, before, after)
            if delta_tick:
                assert not engine.paused, "Defeat/pause interrupted native fixture"
                verified["completed_steps"] += 1
            else:
                verified["hold_calls"] += 1
            return result

        engine.tick_simulation = tick

    ursina_app.UrsinaApp.__init__ = init


def verify_capture_output(out_dir, *, expected_ticks, expected_shots):
    """A clean process exit without complete, current PNG evidence is failure."""
    from PIL import Image

    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    actual = manifest["actual_time_verification"]
    assert actual["every_step_verified"] and not actual["paused"]
    assert actual["elapsed_sim_ms"] == expected_ticks * 50
    assert actual["final_sim_ms"] - actual["initial_sim_ms"] == expected_ticks * 50
    assert actual["completed_50ms_steps"] == expected_ticks
    assert not actual["source_drift"]
    assert manifest["completed_ticks"] == expected_ticks
    assert manifest["completed_shots"] == expected_shots
    outputs = manifest["outputs"]
    assert len(outputs) == expected_shots
    assert {int(o["index"]) for o in outputs} == set(range(1, expected_shots + 1))
    expected_poses = {p["key"] for p in manifest["pose_catalog"]}
    assert len(expected_poses) == 20
    for start in range(0, expected_shots, 20):
        assert {o["pose_key"] for o in outputs[start:start + 20]} == expected_poses
    for shot in outputs:
        path = out_dir / "raw" / shot["filename"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == shot["sha256"], path
        with Image.open(path) as picture:
            assert picture.size == (1536, 864), (path, picture.size)
            picture.verify()
        assert shot["sim_ms"] == int(shot["sim_tick"]) * 50
    with (out_dir / "candidates.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows and len(rows) == sum(o["candidate_count"] for o in outputs)
    result = {"pass": True, "shots": len(outputs), "candidate_rows": len(rows),
              "actual_sim_ms": actual["elapsed_sim_ms"], "poses_per_minute": 20,
              "source_files_unchanged": actual["source_files_unchanged"],
              "limit": "Artifact and timing verification; visual classification remains separate."}
    (out_dir / "qa_verification.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main():
    # Read arguments before the existing runner rewrites sys.argv/__main__.
    ns = audit._parse_args()
    default_out = audit.DEFAULT_OUT / "proof" if ns.proof else audit.DEFAULT_OUT
    out_dir = audit._resolve_out(ns.out or str(default_out))
    old_install, old_finalize = audit._install_capture_patch, audit._finalize_manifest
    audit._install_capture_patch = install_verified_capture
    audit._finalize_manifest = finalize_with_actual_time
    try:
        try:
            status = audit.main()
        except SystemExit as exc:
            # Ursina application.quit() raises SystemExit even on a complete capture.
            # A successful quit still requires every artifact postcondition below.
            status = 0 if exc.code is None else int(exc.code)
    finally:
        audit._install_capture_patch, audit._finalize_manifest = old_install, old_finalize
    if status == 0 and not ns.dry_run:
        print(json.dumps(verify_capture_output(
            out_dir, expected_ticks=24000 if ns.full else 1200,
            expected_shots=400 if ns.full else 20,
        )), flush=True)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
