"""Exercise Kingdom's managed EditorCamera with real Ursina scene transforms."""
import math
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace


def test_navigate_then_orbit():
    # Panda's coordinate system and Ursina's camera, scene and input are global.
    path = Path(__file__).resolve()
    env = dict(os.environ, KINGDOM_URSINA_EDITORCAMERA="1", KINGDOM_URSINA_PREFAB_TEST_LAYOUT="0")
    result = subprocess.run(
        [sys.executable, str(path)], cwd=path.parents[1], env=env,
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _drive_camera():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from panda3d.core import CollisionRay, LensNode, PerspectiveLens, loadPrcFileData

    loadPrcFileData("camera-navigation", "coordinate-system y-up-left")
    from ursina import Vec3, camera, held_keys, mouse, time, window

    from game.graphics import terrain_height, ursina_app_camera as rig

    engine = SimpleNamespace(buildings=[], zoom=1.0, default_zoom=1.0)
    owner = SimpleNamespace(
        engine=engine, _map_center_xz=(125.0, -125.0), input_manager=None,
        _camera_active_layer=0, _camera_transitioning=False, _atmo_fog=None,
    )
    rig._setup_ursina_camera_for_castle(owner)
    pivot = owner._editor_camera
    time.dt = 1 / 60
    radius = -camera.z

    def step(n=1, *, middle=False, right=False, dx=0.0, dy=0.0, w=False):
        held_keys["right mouse"] = mouse.right = int(right)
        held_keys["middle mouse"] = mouse.middle = int(middle)
        held_keys["w"] = int(w)
        mouse.velocity = Vec3(dx, dy, 0)
        for _ in range(n):
            rig.update_camera_rig(owner, time.dt)

    def ground(ray=None):
        # Intersect the center ray with the fixture's flat or gently sloping terrain.
        origin, direction = camera.world_position, camera.forward if ray is None else ray
        assert direction.y < 0
        hit = origin
        for _ in range(6):
            h = terrain_height.get_terrain_height(hit.x, hit.z)
            hit = origin + direction * ((h - origin.y) / direction.y)
        return hit

    def orbit():
        target = ground()
        step(15, right=True, dx=0.03)
        assert (ground() - target).length() < 0.001, (target, ground(), pivot.position)
        assert (pivot.position - target).length() < 0.001
        assert abs(camera.z + radius) < 0.001

    # Multiple drags out from the castle, a quarter turn and a zoom at the new heading.
    for sign in (-1, 1):
        rig._reset_camera_to_default(owner)
        for _ in range(4):
            step(15, middle=True, dy=sign * 0.015)
            step()
        assert sign * (ground().z + 125) < -50
        target = ground()
        initial_pitch = pivot.rotation_x
        step(12, right=True, dy=0.01)  # Tilt down to a shallow ~15° viewing angle.
        assert abs(pivot.rotation_x - (initial_pitch - 24)) < 0.001
        assert (ground() - target).length() < 0.001
        orbit()
        step(20, right=True, dy=-0.01)  # Tilt back up at the new heading.
        assert abs(pivot.rotation_x - (initial_pitch + 16)) < 0.001
        assert (ground() - target).length() < 0.001
        engine.zoom = 2.0
        step(45)
        assert math.isclose(camera.fov, 21.0)
        step(20, middle=True, dy=sign * 0.012)
        orbit()

    # The visible focus stops at the edge and leaves it on the first reverse drag.
    rig._reset_camera_to_default(owner)
    step(150, middle=True, dy=-0.015)
    assert abs(ground().z) < 0.001
    step(middle=True, dy=0.015)
    assert ground().z < -0.1

    # On a slope, moving with the orbit button held must give the same pan as W.
    terrain_height.init_heightmap([[0, 2], [2, 4]], 2, 2, 250, 250, rows_toward_negative_z=True)
    rig._reset_camera_to_default(owner)
    step(60, w=True)
    step(60)
    reference = ground()
    orbit()
    rig._reset_camera_to_default(owner)
    step(60, w=True, right=True)
    step(60)
    assert (ground() - reference).length() < 0.001
    orbit()

    # Skimming the surface must not dislodge the eye from its orbit axis.
    step(20, right=True, dy=0.015)
    eye = camera.world_position
    assert eye.y >= terrain_height.get_terrain_height(eye.x, eye.z) + 1.0
    step(12, right=True, dy=-0.015)
    orbit()

    # A real perspective lens, with no display. Zooming under an off-center
    # cursor changes both the post-zoom ray and the height of the new pivot.
    type(window).aspect_ratio = property(lambda self: 16 / 9)
    camera.perspective_lens = PerspectiveLens()
    camera.perspective_lens.set_aspect_ratio(window.aspect_ratio)
    camera.lens_node = LensNode("test", camera.perspective_lens)
    type(mouse).x = property(lambda self: -0.19)
    type(mouse).y = property(lambda self: -0.09)
    owner.input_manager = SimpleNamespace(is_mouse_focused=lambda: True, pointer_in_window=lambda: True)
    owner._pointer_cache_result = ((0, 0), "world")
    rig._reset_camera_to_default(owner)
    step()

    def under_cursor():
        ray = CollisionRay()
        ray.set_from_lens(camera.lens_node, mouse.x * 2 / window.aspect_ratio, mouse.y * 2)
        return ground(camera.get_net_transform().get_mat().xform_vec(ray.get_direction()))

    anchor = under_cursor()
    for zoom in (0.75, 1.15):
        engine.zoom = zoom
        step(45)
        assert (under_cursor() - anchor).length() < 0.005, (anchor, under_cursor())


if __name__ == "__main__":
    _drive_camera()
