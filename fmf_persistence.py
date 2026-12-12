"""Batched preference persistence service.

Buffers parameter mutations and flushes via App.saveParameter() only at
explicit user or lifecycle commit boundaries, eliminating saveParameter()
churn during active modeling, viewport navigation, and workbench switching.
"""

from __future__ import annotations

from typing import Any

_parameters_dirty: bool = False
_flush_count: int = 0


def _get_app() -> Any | None:
    try:
        import FreeCAD as App

        return App
    except ImportError:
        return None


def mark_parameters_dirty() -> None:
    """Flag that FreeCAD parameter values have changed and need persisting."""
    global _parameters_dirty
    _parameters_dirty = True


def is_parameters_dirty() -> bool:
    """Return whether unflushed parameter changes exist."""
    return _parameters_dirty


def flush_parameters(*, force: bool = False) -> bool:
    """Save parameters to disk if dirty or forced, leaving failed saves pending."""
    global _parameters_dirty, _flush_count
    if not _parameters_dirty and not force:
        return False

    _flush_count += 1
    save_fn = getattr(_get_app(), "saveParameter", None)
    if not callable(save_fn):
        _parameters_dirty = True
        return False

    # A new dirty mark during the save belongs to the next flush.
    _parameters_dirty = False
    try:
        save_fn()
    except Exception:
        _parameters_dirty = True
        return False
    return True


def snapshot() -> dict[str, Any]:
    """Return inspectable persistence dirty state and flush metrics."""
    return {
        "parameters_dirty": _parameters_dirty,
        "flush_count": _flush_count,
    }


def reset() -> None:
    """Reset the dirty flag and flush count without saving."""
    global _parameters_dirty, _flush_count
    _parameters_dirty = False
    _flush_count = 0
