"""Current-build regressions: projected label clutter and native F12 paths."""
from types import SimpleNamespace

from panda3d.core import Filename, Mat4, OrthographicLens, PNMImage


def test_f12_converts_os_path_and_returns_existing_png(tmp_path, monkeypatch):
    from game.graphics import ursina_screenshot as capture

    target = tmp_path / "capture with spaces.png"
    monkeypatch.setattr(capture, "build_screenshot_filepath", lambda: str(target))

    class Base:
        def screenshot(self, *, namePrefix, defaultFilename):
            assert defaultFilename == 0
            # ShowBase does exactly this conversion before saveScreenshot().
            filename = Filename(namePrefix)
            assert filename == Filename.fromOsSpecific(str(target))
            image = PNMImage(3, 2, 3)
            image.fill(0.2, 0.4, 0.6)
            return filename if image.write(filename) else None

    assert capture.save_ursina_window_screenshot(Base()) == str(target)
    image = PNMImage()
    assert image.read(Filename.fromOsSpecific(str(target)))
    assert (image.getXSize(), image.getYSize()) == (3, 2)


def test_f12_does_not_claim_success_without_file(tmp_path, monkeypatch):
    from game.graphics import ursina_screenshot as capture

    target = tmp_path / "missing.png"
    monkeypatch.setattr(capture, "build_screenshot_filepath", lambda: str(target))
    base = SimpleNamespace(screenshot=lambda **kwargs: Filename(kwargs["namePrefix"]))
    assert capture.save_ursina_window_screenshot(base) is None


def test_disabled_native_status_does_not_read_snapshot():
    from game.graphics.ursina_renderer import UrsinaRenderer

    class Snapshot:
        def __getattribute__(self, name):
            raise AssertionError("disabled duplicate status must not scan the snapshot")

    owner = object.__new__(UrsinaRenderer)
    owner.status_text = None
    owner._update_debug_status_text(Snapshot())


def test_projected_labels_reserve_space_and_allow_separated_units():
    from game.graphics.instanced_unit_labels import InstancedUnitLabelPool

    pool = InstancedUnitLabelPool(max_labels=16)
    lens = OrthographicLens()
    lens.setFilmSize(20, 20)
    pool._projection = (Mat4.identMat(), lens)
    up = (0, 0, 1)
    assert pool._reserve_label("[ Selected ]", 10, (0, 10, 0), 0.6, up)
    assert not pool._reserve_label("Neighbor", 10, (0.1, 10, 0), 0.6, up)
    assert pool._reserve_label("Farther", 10, (4, 10, 0), 0.6, up)
    assert len(pool._occupied_rects) == 2


def test_selected_name_wins_cluster_and_pool_reuses_nodes(monkeypatch):
    from game.graphics import instanced_unit_labels as labels

    class Label:
        def __init__(self):
            self.text = ""
            self._enabled = True

        def set_depth_test(self, enabled):
            self.depth_test = enabled

    # Always-on mode: the crowded-cluster layout only matters there.
    pool = labels.InstancedUnitLabelPool(max_labels=8, focus_only=False)

    def create_label():
        pool._created_total += 1
        return Label()

    # Project all test units into the same occupied rectangle. The first name
    # must belong to the selected hero even when enemies were supplied first.
    def begin_layout(enabled=True):
        pool._occupied_rects.clear()

    def reserve(text, scale, pos, y_off, up):
        if pool._occupied_rects:
            return False
        pool._occupied_rects.append((0, 0, 1, 1))
        return True

    monkeypatch.setattr(pool, "_create_label", create_label)
    monkeypatch.setattr(pool, "_begin_layout", begin_layout)
    monkeypatch.setattr(pool, "_reserve_label", reserve)
    sources = [
        ("enemy", SimpleNamespace(entity_id="enemy", enemy_type="goblin"), (0, 0, 1)),
        ("hero", SimpleNamespace(entity_id="selected", name="Aldric", gold=10), (0, 0, 1)),
        ("hero", SimpleNamespace(entity_id="neighbor", name="Roland", gold=20), (0, 0, 1)),
    ]
    for _ in range(20):
        pool.sync(sources, zoom_ratio=1.0, selected_id="selected")
    assert set(pool._assigned) == {("selected", "name")}
    label = pool._assigned[("selected", "name")]
    assert label.text == "[ Aldric ]"
    assert label.color == labels._SELECTED_COLOR
    assert pool.pool_entity_count == 1


def test_far_zoom_without_selection_skips_projection(monkeypatch):
    from game.graphics.instanced_unit_labels import InstancedUnitLabelPool

    pool = InstancedUnitLabelPool()
    calls = []
    monkeypatch.setattr(pool, "_begin_layout", lambda enabled=True: calls.append(enabled))
    pool.sync([], zoom_ratio=0.3)
    assert calls == [False]
    assert pool.pool_entity_count == 0


def test_ursina_hooks_route_characters_once_and_preserve_edit_keys(monkeypatch):
    import __main__
    from game.graphics.ursina_app_input import _install_ursina_input_hook

    queued = []
    owner = SimpleNamespace(
        engine=SimpleNamespace(_command_mode=False, hud=SimpleNamespace(
            _chat_panel=SimpleNamespace(is_active=lambda: True))),
        input_manager=SimpleNamespace(queue_event=queued.append),
    )
    # Restore the process-global hooks after the test.
    monkeypatch.setattr(__main__, "input", None, raising=False)
    monkeypatch.setattr(__main__, "text_input", None, raising=False)
    _install_ursina_input_hook(owner)
    for key, text in (("h", "H"), ("space", " "), ("equals", "+"), ("é", "é")):
        __main__.input(key)
        __main__.text_input(text)
    assert len(queued) == 4
    assert "".join(event.raw_event.unicode for event in queued) == "H +é"
    for key in ("backspace", "enter", "escape"):
        __main__.input(key)
    assert [event.key for event in queued[4:]] == ["backspace", "enter", "esc"]
    __main__.text_input("\n")
    assert len(queued) == 7


def test_ursina_hooks_keep_world_hotkeys_and_command_typing(monkeypatch):
    import __main__
    from game.graphics.ursina_app_input import _install_ursina_input_hook

    queued = []
    owner = SimpleNamespace(
        engine=SimpleNamespace(_command_mode=False, hud=None),
        input_manager=SimpleNamespace(queue_event=queued.append),
    )
    monkeypatch.setattr(__main__, "input", None, raising=False)
    monkeypatch.setattr(__main__, "text_input", None, raising=False)
    _install_ursina_input_hook(owner)
    __main__.input("h")
    __main__.text_input("h")
    assert len(queued) == 1
    assert queued[0].key == "h"
    owner.engine._command_mode = True
    __main__.input("r")
    __main__.text_input("R")
    assert len(queued) == 2
    assert queued[1].raw_event.unicode == "R"


def test_text_ingress_diagnostics_are_bounded_and_do_not_log_payload(monkeypatch, capsys):
    import __main__
    from game.graphics.ursina_app_input import _install_ursina_input_hook

    monkeypatch.setenv("KINGDOM_URSINA_DEBUG_INPUT", "1")
    monkeypatch.setattr(__main__, "input", None, raising=False)
    monkeypatch.setattr(__main__, "text_input", None, raising=False)
    owner = SimpleNamespace(
        engine=SimpleNamespace(_command_mode=True),
        input_manager=SimpleNamespace(queue_event=lambda event: None),
    )
    _install_ursina_input_hook(owner)
    for _ in range(80):
        __main__.text_input("private payload")
    output = capsys.readouterr().out
    assert output.count("source=text") == 64
    assert "hooks_installed input=1 text_input=1" in output
    assert "private payload" not in output


def test_debug_probe_uses_ursina_text_boundary_only_when_enabled(monkeypatch):
    import __main__
    from ursina import application
    from game.graphics.ursina_app_input import _install_ursina_input_hook

    queued = []
    boundary = []
    owner = SimpleNamespace(
        engine=SimpleNamespace(_command_mode=True),
        input_manager=SimpleNamespace(queue_event=queued.append),
    )
    monkeypatch.setattr(__main__, "input", None, raising=False)
    monkeypatch.setattr(__main__, "text_input", None, raising=False)

    def text_boundary(text):
        boundary.append(text)
        __main__.text_input(text)

    monkeypatch.setattr(application, "base", SimpleNamespace(text_input=text_boundary), raising=False)
    monkeypatch.setenv("KINGDOM_URSINA_DEBUG_INPUT", "1")
    _install_ursina_input_hook(owner)
    __main__.input("f8")
    assert boundary == ["H"]
    assert len(queued) == 1 and queued[0].raw_event.unicode == "H"
    monkeypatch.delenv("KINGDOM_URSINA_DEBUG_INPUT")
    _install_ursina_input_hook(owner)
    __main__.input("f8")
    assert boundary == ["H"]
    assert queued[-1].key == "f8"
