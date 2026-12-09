"""Exercise the real Ursina orientation API in an isolated, window-free process."""
from pathlib import Path
import os
import subprocess
import sys


def test_audit_camera_sequence_is_upright_and_order_independent():
    env = dict(os.environ, PYTHON_DOTENV_DISABLED='1')
    result = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--control'],
                            cwd=Path(__file__).resolve().parents[1], env=env,
                            text=True, capture_output=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert '800 ordered poses verified' in result.stdout


def _actual_camera_control():
    import math
    from unittest.mock import patch
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from panda3d.core import loadPrcFileData
    loadPrcFileData('wk154-camera-control', 'coordinate-system y-up-left')
    import ursina
    from ursina import Entity, Vec3
    from tools import capture_clipping_audit as audit
    from tools.clipping_audit_scenario import CAMERA_POSES
    from game.graphics import terrain_height

    # No window is created. Entity.look_at and world_rotation_z are the installed
    # Ursina/Panda APIs; only terrain querying and the global camera are replaced.
    camera = Entity()
    camera.fov = 42
    expected = {}

    def apply(index):
        pose = CAMERA_POSES[index % len(CAMERA_POSES)]
        kwargs = {'focus_override': (3000.0 + index, 3500.0 - index)}
        if pose.focus_kind in {'dense_heroes', 'smallest_clearance', 'priority_candidate'}:
            kwargs.update(yaw_override=(106.88659 + index * 3.1) % 360,
                          span_override=7.25)
        metadata = audit._apply_camera(None, None, pose, **kwargs)
        focus = Vec3(*metadata['focus_world'])
        desired = (focus - camera.world_position).normalized()
        assert (camera.forward - desired).length() < .00002
        assert abs(float(camera.world_rotation_z)) < .0001, (index, camera.world_rotation)
        assert camera.up.y > 0, (index, camera.up)
        assert abs(camera.up.y - math.cos(math.radians(pose.pitch_deg))) < .00002
        assert camera.fov == 42
        return tuple(camera.world_position), tuple(camera.forward), tuple(camera.up), metadata

    with patch.object(ursina, 'camera', camera), patch.object(terrain_height, 'is_initialized', return_value=False):
        # Establish each pose independently, then revisit the same 400 targets in
        # both orders without resetting orientation between look_at calls.
        for index in range(400):
            camera.rotation = Vec3(0, 0, 0)
            expected[index] = apply(index)
        for order in (range(400), reversed(range(400))):
            camera.rotation = Vec3(17, 71, 139)
            for index in order:
                actual = apply(index)
                for got, wanted in zip(actual[:3], expected[index][:3]):
                    assert max(abs(a-b) for a, b in zip(got, wanted)) < .0001, index
                # Explicitly preserve schedule/focus/FOV while correcting roll.
                for field in ('focus_sim_x', 'focus_sim_y', 'focus_world', 'position_world',
                              'yaw_deg', 'pitch_deg', 'span_tiles', 'focus_kind', 'fov'):
                    assert actual[3][field] == expected[index][3][field], (index, field)
    print('800 ordered poses verified')


if __name__ == '__main__':
    _actual_camera_control()
