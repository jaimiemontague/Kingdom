"""The growing of trees and log piles lives in ``ursina_terrain_growth_sync``; the fog collab only forwards to it.

Checks the wrappers and that neither module imports the other at load time.
"""
from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

# Headless: never bring up a real display when the ursina collab is imported.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import game.graphics.ursina_terrain_growth_sync as growth_sync
from game.graphics.ursina_terrain_fog_collab import UrsinaTerrainFogCollab


# The two functions WK104 moved into ursina_terrain_growth_sync.py.
MOVED_FUNCTIONS = (
    "sync_dynamic_trees",
    "sync_log_stacks",
)

# wrapper-name -> module-function-name (the delegation contract). Wrapper names are
# identical to the module function names here (the public method names are preserved).
WRAPPER_TO_FN = {
    "sync_dynamic_trees": "sync_dynamic_trees",
    "sync_log_stacks": "sync_log_stacks",
}


# ---------------------------------------------------------------------------
# (1) EXISTENCE — moved functions + the relocated DTO + the back-import identity
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name", MOVED_FUNCTIONS)
def test_moved_function_lives_on_growth_sync(name: str) -> None:
    """The moved function is present on ursina_terrain_growth_sync and callable."""
    assert hasattr(growth_sync, name), f"{name} missing from ursina_terrain_growth_sync"
    assert callable(getattr(growth_sync, name)), f"{name} is not callable"


@pytest.mark.parametrize("name", MOVED_FUNCTIONS)
def test_moved_function_is_owner_first(name: str) -> None:
    """Each moved module function has an ``owner``-first signature (the WK92 owner-arg
    pattern): the first positional parameter is the collab owner."""
    import inspect

    sig = inspect.signature(getattr(growth_sync, name))
    params = list(sig.parameters)
    assert params, f"{name} has no parameters; expected an owner-first signature"
    assert params[0] == "owner", (
        f"{name} first param is {params[0]!r}; expected 'owner' (owner-arg pure-move)"
    )


# ---------------------------------------------------------------------------
# (2) WRAPPERS DELEGATE — runtime spy + source/AST belt-and-suspenders
# ---------------------------------------------------------------------------
def _bare_collab() -> UrsinaTerrainFogCollab:
    """A bare ``UrsinaTerrainFogCollab`` instance with no ``__init__`` run.

    Constructing a real collab needs an ursina window; ``object.__new__`` gives us an
    instance whose bound wrapper method we can call without the heavy graphics
    construction. The wrapper doesn't touch any instance state itself — it just
    forwards ``self`` — so the bare instance is sufficient to prove delegation.
    """
    return object.__new__(UrsinaTerrainFogCollab)


@pytest.mark.parametrize("name", MOVED_FUNCTIONS)
def test_wrapper_delegates(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """``UrsinaTerrainFogCollab.<name>`` -> ``growth_sync.<name>(self, world, snapshot)``.

    Spy+monkeypatch the module function and assert the collab is forwarded as ``self``
    (first arg), the remaining args pass through, and the result is returned. Both
    moved fns share the same ``(world, snapshot)`` arg shape.
    """
    fc = _bare_collab()
    calls: list[tuple] = []
    sentinel = object()

    def spy(owner, arg1, arg2):  # noqa: ANN001 - test spy
        calls.append((owner, arg1, arg2))
        return sentinel

    monkeypatch.setattr(growth_sync, name, spy)

    world_marker = object()
    snap_marker = object()
    result = getattr(fc, name)(world_marker, snap_marker)

    assert result is sentinel, "wrapper must return the module function's result"
    assert len(calls) == 1, "module function must be called exactly once"
    owner, arg1, arg2 = calls[0]
    assert owner is fc, "collab (self) must be forwarded as the first arg"
    assert arg1 is world_marker, "world must be forwarded"
    assert arg2 is snap_marker, "snapshot must be forwarded"


def test_wrappers_call_growth_sync_module_in_source() -> None:
    """Source/AST belt-and-suspenders: every wrapper body contains a call to
    ``ursina_terrain_growth_sync.<fn>(self, ...)`` with ``self`` as the first argument.
    This pins the delegation even if a future monkeypatch path changed."""
    src_path = Path(sys.modules[UrsinaTerrainFogCollab.__module__].__file__)
    tree = ast.parse(src_path.read_text(encoding="utf-8-sig"), filename=str(src_path))

    found: dict[str, bool] = {w: False for w in WRAPPER_TO_FN}

    class _Visitor(ast.NodeVisitor):
        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
            if node.name not in WRAPPER_TO_FN:
                return
            target_fn = WRAPPER_TO_FN[node.name]
            for call in ast.walk(node):
                if not isinstance(call, ast.Call):
                    continue
                fn = call.func
                # match ursina_terrain_growth_sync.<target_fn>(self, ...)
                if (
                    isinstance(fn, ast.Attribute)
                    and fn.attr == target_fn
                    and isinstance(fn.value, ast.Name)
                    and fn.value.id == "ursina_terrain_growth_sync"
                    and call.args
                    and isinstance(call.args[0], ast.Name)
                    and call.args[0].id == "self"
                ):
                    found[node.name] = True

    _Visitor().visit(tree)
    missing = [w for w, ok in found.items() if not ok]
    assert not missing, (
        "wrapper(s) do not call ursina_terrain_growth_sync.<fn>(self, ...) in source: "
        f"{missing}"
    )


# ---------------------------------------------------------------------------
# (3) AST NO-CYCLE GUARD — new module has no module-top runtime fog_collab import
# ---------------------------------------------------------------------------
def test_growth_sync_has_no_module_top_import_of_fog_collab() -> None:
    """AST guard: ursina_terrain_growth_sync must not import ursina_terrain_fog_collab
    at module top (the dependency points one way: fog_collab -> growth_sync). A
    ``TYPE_CHECKING``-guarded import of ``UrsinaTerrainFogCollab`` is allowed and is NOT
    a runtime import, so we only flag UNCONDITIONAL module-top imports (those whose
    parent is the module body, not a ``if TYPE_CHECKING:`` block)."""
    src_path = Path(growth_sync.__file__)
    tree = ast.parse(src_path.read_text(encoding="utf-8-sig"), filename=str(src_path))
    offenders: list[str] = []
    # iter_child_nodes -> module-top statements only; nodes inside an
    # ``if TYPE_CHECKING:`` block are NOT direct children of the module, so a
    # TYPE_CHECKING-guarded import is correctly NOT flagged here.
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.endswith("ursina_terrain_fog_collab"):
                    offenders.append(f"import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod.endswith("ursina_terrain_fog_collab"):
                offenders.append(f"from {mod} import ...")
    assert not offenders, (
        "ursina_terrain_growth_sync has a module-top (runtime) import of "
        f"ursina_terrain_fog_collab (would risk a cycle): {offenders}"
    )


# ---------------------------------------------------------------------------
# (4) NO CYCLE — fresh subprocess, BOTH import orders
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "first,second",
    [
        (
            "game.graphics.ursina_terrain_growth_sync",
            "game.graphics.ursina_terrain_fog_collab",
        ),
        (
            "game.graphics.ursina_terrain_fog_collab",
            "game.graphics.ursina_terrain_growth_sync",
        ),
    ],
)
def test_fresh_subprocess_imports_both_orders(first: str, second: str) -> None:
    """A fresh interpreter can import both modules in EITHER order without a
    module-load cycle. Runs out-of-process so already-imported modules in this session
    cannot mask an import-order bug."""
    repo_root = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env.setdefault("SDL_VIDEODRIVER", "dummy")
    code = (
        "import importlib;"
        f"importlib.import_module({first!r});"
        f"importlib.import_module({second!r});"
        "print('OK')"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0, (
        f"fresh import {first} -> {second} failed (rc={proc.returncode}).\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )
    assert "OK" in proc.stdout, f"missing OK marker. STDOUT:\n{proc.stdout}"
