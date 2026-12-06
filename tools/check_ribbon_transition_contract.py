"""Reject Ribbon changes that corrupt Sketcher-exit workbench transitions."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FCBINDING = ROOT / "bundled-addons" / "FreeCAD-Ribbon" / "FCBinding.py"
BOOTSTRAP = ROOT / "fmf_bootstrap.py"
GUARD = "self._fmfProgrammaticTabChange"
REBUILD_CALLS = {"self.buildPanels", "self.on_Customize_Clicked", "self._fmfReplacePanel"}


def _definition(tree: ast.AST, name: str, kind: type[ast.AST] = ast.FunctionDef):
    for node in ast.walk(tree):
        if isinstance(node, kind) and node.name == name:
            return node
    raise RuntimeError(f"Ribbon transition contract: {name} is missing")


def _calls(tree: ast.AST) -> list[str]:
    return [ast.unparse(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)]


def _require_nodes(tree: ast.AST, patterns: tuple[str, ...], message: str) -> None:
    # Match Python syntax, independent of comments, whitespace, and quote style.
    actual = {ast.dump(node) for node in ast.walk(tree)}
    for pattern in patterns:
        expected = ast.parse(pattern).body[0]
        if isinstance(expected, ast.Expr):
            expected = expected.value
        if ast.dump(expected) not in actual:
            raise RuntimeError(f"Ribbon transition contract: {message}; missing {pattern}")


def validate(source: str | None = None, bootstrap_source: str | None = None) -> None:
    """Validate passive transition and stable panel-identity invariants."""
    ribbon = ast.parse(FCBINDING.read_text(encoding="utf-8") if source is None else source)
    bootstrap = ast.parse(
        BOOTSTRAP.read_text(encoding="utf-8") if bootstrap_source is None else bootstrap_source
    )
    transition = _definition(ribbon, "onUserChangedWorkbench")
    calls = _calls(transition)
    present = {"self.onWbActivated", "self.ApplicationMenus", *REBUILD_CALLS}.intersection(calls)
    if present:
        raise RuntimeError(
            "Ribbon transition contract: a user tab handler performs transition rebuild work; "
            f"found {sorted(present)}"
        )
    if calls.count("Gui.activateWorkbench") != 1:
        raise RuntimeError(
            "Ribbon transition contract: only a user tab choice may request one workbench change"
        )
    body = transition.body[1:] if ast.get_docstring(transition) is not None else transition.body
    guard = body[0]
    if not isinstance(guard, ast.If) or not isinstance(guard.body[0], ast.Return):
        raise RuntimeError("Ribbon transition contract: programmatic tab changes are not guarded")
    test = guard.test
    conditions = (
        test.values if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or) else [test]
    )
    if GUARD not in {ast.unparse(condition) for condition in conditions}:
        raise RuntimeError("Ribbon transition contract: programmatic tab changes are not guarded")

    selector = _definition(ribbon, "selectFmfWorkbenchContext")
    passive_error = "passive context selection is incomplete"
    _require_nodes(selector, ("workbenchName not in self._fmfBuiltWorkbenches",), passive_error)
    guarded_change = next(
        (node for node in selector.body if isinstance(node, ast.Try) and node.finalbody), None
    )
    if guarded_change is None:
        raise RuntimeError(f"Ribbon transition contract: {passive_error}; missing finally")
    preceding = selector.body[: selector.body.index(guarded_change)]
    _require_nodes(ast.Module(body=preceding, type_ignores=[]), (f"{GUARD} = True",), passive_error)
    _require_nodes(guarded_change, ("self.tabBar().setCurrentIndex(index)",), passive_error)
    _require_nodes(
        ast.Module(body=guarded_change.finalbody, type_ignores=[]),
        (f"{GUARD} = False",),
        passive_error,
    )

    activation = _definition(ribbon, "onWbActivated")
    present = {"Gui.activateWorkbench", *REBUILD_CALLS}.intersection(_calls(activation))
    if present:
        raise RuntimeError(
            "Ribbon transition contract: host activation callback performs forbidden work; "
            f"found {sorted(present)}"
        )
    _require_nodes(
        activation,
        ("self.selectFmfWorkbenchContext(workbenchName)",),
        "host activation must select the Ribbon context",
    )

    resize_calls = _calls(_definition(ribbon, "resizeEvent"))
    if {"QTimer.singleShot", "self._rebuildResponsivePanels", *REBUILD_CALLS}.intersection(
        resize_calls
    ):
        raise RuntimeError("Ribbon transition contract: resize may replace live panel widgets")

    observer = _definition(bootstrap, "_SketchEditWorkbenchObserver", ast.ClassDef)
    observer_calls = _calls(observer)
    if "Gui.activateWorkbench" in observer_calls:
        raise RuntimeError(
            "Ribbon transition contract: sketch edit observers must not activate workbenches"
        )
    if "show_ribbon_context" not in observer_calls:
        raise RuntimeError("Ribbon transition contract: sketch edit presentation is not passive")

    _require_nodes(
        _definition(ribbon, "_fmfReplacePanel"),
        (
            "category.replaceWidget(panel, replacement)",
            "candidate is panel",
            "category._panels.pop(key, None)",
            "category._panels[replacement.objectName()] = replacement",
            "panel.deleteLater()",
        ),
        "panel replacement can retain stale aliases",
    )
    _require_nodes(
        _definition(ribbon, "_resetOnePanel"),
        ("self._fmfReplacePanel(self.currentCategory(), panel, replacement)",),
        "panel reset bypasses safe panel replacement",
    )
    if any(
        isinstance(node, ast.Subscript)
        and isinstance(node.ctx, ast.Store)
        and ast.unparse(node) == "category._panels[replacement.title()]"
        for node in ast.walk(ribbon)
    ):
        raise RuntimeError("Ribbon transition contract: display-title panel aliases are forbidden")


def main() -> None:
    validate()
    print("Ribbon transition contract passed.")


if __name__ == "__main__":
    main()
