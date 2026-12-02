"""Shared primitives and runtime definitions for FMF.

Centralizes runtime module declarations, transaction management, UI notifications,
Sketcher command base classes, and non-fatal error logging to eliminate boilerplate
and prevent single-point correction drift.
"""

from __future__ import annotations

import json
import os
import sys
import traceback
import uuid
from collections import deque
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

try:
    import FreeCAD as App
    import FreeCADGui as Gui
except ImportError:
    App = None  # type: ignore[assignment]
    Gui = None  # type: ignore[assignment]

# The canonical tuple of top-level Python runtime files included in the add-on.
# Tools (build_addon_package.py, validate_addon.py) and tests import this tuple directly.
RUNTIME_MODULES: tuple[str, ...] = (
    "Init.py",
    "InitGui.py",
    "fmf_actions.py",
    "fmf_bootstrap.py",
    "fmf_catalog.py",
    "fmf_chrome.py",
    "fmf_common.py",
    "fmf_datum_tools.py",
    "fmf_dressup_tools.py",
    "fmf_export.py",
    "fmf_extrude.py",
    "fmf_lifecycle.py",
    "fmf_parameters_dock.py",
    "fmf_persistence.py",
    "fmf_repair_tools.py",
    "fmf_sketch_tools.py",
    "fmf_transitions.py",
    "fmf_viewport.py",
    "fmf_workbenches.py",
)


# Diagnostics live in this existing runtime module so package composition cannot
# drift when diagnostics are added or changed. Every operation is deliberately
# failure-safe: inability to write a log must never affect FreeCAD startup.
USER_ROOT = App.getUserAppDataDir() if App is not None else os.getcwd()
DIAGNOSTICS_DIR = os.path.join(USER_ROOT, "FMF-Diagnostics")
LOG_PATH = os.path.join(DIAGNOSTICS_DIR, "events.jsonl")
DEBUG_LOG_PATH = os.path.join(DIAGNOSTICS_DIR, "debug-errors.jsonl")
STATUS_PATH = os.path.join(DIAGNOSTICS_DIR, "session-status.json")
DEBUG_PREF_GROUP = "User parameter:BaseApp/Preferences/Mod/FusionMyFreeCAD"
DEBUG_PREF_KEY = "DebugLogging"
DEBUG_ENV_VAR = "FMF_DEBUG_LOG"
DEBUG_TAIL_LINES = 80
MAX_LOG_BYTES = 512 * 1024
MAX_ARCHIVES = 3
SESSION_ID = uuid.uuid4().hex
_BUFFERING = False
_BUFFERED_RECORDS: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
_BREADCRUMBS: deque[dict[str, str]] = deque(maxlen=DEBUG_TAIL_LINES)
_PREV_EXCEPTHOOK: Any = None
_DEBUG_HOOK_INSTALLED = False


def _diagnostic_time() -> str:
    return datetime.now(UTC).astimezone().isoformat()


def _rotate_file(path: str) -> None:
    if not os.path.isfile(path) or os.path.getsize(path) < MAX_LOG_BYTES:
        return
    oldest = f"{path}.{MAX_ARCHIVES}"
    if os.path.exists(oldest):
        os.remove(oldest)
    for index in range(MAX_ARCHIVES - 1, 0, -1):
        source = f"{path}.{index}"
        if os.path.exists(source):
            os.replace(source, f"{path}.{index + 1}")
    os.replace(path, path + ".1")


def _rotate_diagnostics() -> None:
    _rotate_file(LOG_PATH)


def is_debug_logging_enabled() -> bool:
    """Return True only when the user explicitly opts in via env var or FreeCAD preference."""
    env_val = os.environ.get(DEBUG_ENV_VAR, "").strip().lower()
    if env_val in {"1", "true", "yes", "on"}:
        return True
    if env_val in {"0", "false", "no", "off"}:
        return False
    try:
        if App is not None and hasattr(App, "ParamGet"):
            return bool(App.ParamGet(DEBUG_PREF_GROUP).GetBool(DEBUG_PREF_KEY, False))
    except Exception:
        pass
    return False


def record_breadcrumb(source: str, message: str) -> None:
    """Append a lightweight recent-activity entry to the in-memory ring buffer."""
    try:
        _BREADCRUMBS.append({"at": _diagnostic_time(), "source": source, "message": str(message)})
    except Exception:
        pass


def _read_widget_tail(widget_name: str, max_lines: int = DEBUG_TAIL_LINES) -> list[str]:
    """Read the last N lines from a FreeCAD dock widget (e.g. Report view or Python console)."""
    try:
        if Gui is None or not hasattr(Gui, "getMainWindow"):
            return []
        mw = Gui.getMainWindow()
        if mw is None or not hasattr(mw, "findChild"):
            return []
        from PySide import QtWidgets  # type: ignore[import-not-found]

        for cls in (QtWidgets.QPlainTextEdit, QtWidgets.QTextEdit):
            widget = mw.findChild(cls, widget_name)
            if widget is not None and hasattr(widget, "toPlainText"):
                lines = widget.toPlainText().splitlines()
                return lines[-max_lines:]
    except Exception:
        pass
    return []


def _capture_runtime_context() -> dict[str, Any]:
    """Collect active workbench, document, and selection summary safely."""
    ctx: dict[str, Any] = {}
    try:
        if Gui is not None and hasattr(Gui, "activeWorkbench"):
            wb = Gui.activeWorkbench()
            if wb is not None and hasattr(wb, "name"):
                ctx["workbench"] = wb.name()
    except Exception:
        pass
    try:
        if App is not None:
            doc = getattr(App, "ActiveDocument", None)
            if doc is not None:
                ctx["document"] = getattr(doc, "Name", None)
            if hasattr(App, "Version"):
                ctx["freeCADVersion"] = list(App.Version())
    except Exception:
        pass
    try:
        if Gui is not None and hasattr(Gui, "Selection"):
            sel = Gui.Selection.getSelectionEx()
            ctx["selection"] = [
                f"{getattr(item, 'ObjectName', '?')}:{list(getattr(item, 'SubElementNames', ()))}"
                for item in sel[:10]
            ]
    except Exception:
        pass
    return ctx


def write_debug_error(
    exc_type: type[BaseException],
    exc_value: BaseException,
    exc_tb: Any,
    source: str = "sys.excepthook",
) -> None:
    """Write an uncaught exception, console tails, and breadcrumbs to DEBUG_LOG_PATH."""
    if not is_debug_logging_enabled():
        return
    try:
        os.makedirs(DIAGNOSTICS_DIR, exist_ok=True)
        _rotate_file(DEBUG_LOG_PATH)
        payload = {
            "at": _diagnostic_time(),
            "sessionId": SESSION_ID,
            "source": source,
            "errorType": getattr(exc_type, "__name__", str(exc_type)),
            "error": str(exc_value),
            "traceback": "".join(traceback.format_exception(exc_type, exc_value, exc_tb)),
            "context": _capture_runtime_context(),
            "breadcrumbs": list(_BREADCRUMBS),
            "reportViewTail": _read_widget_tail("Report view"),
            "pythonConsoleTail": _read_widget_tail("Python console"),
        }
        with open(DEBUG_LOG_PATH, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, default=str, separators=(",", ":")) + "\n")
    except Exception:
        pass


def _fmf_excepthook(exc_type: type[BaseException], exc_value: BaseException, exc_tb: Any) -> None:
    write_debug_error(exc_type, exc_value, exc_tb, source="sys.excepthook")
    if _PREV_EXCEPTHOOK is not None:
        _PREV_EXCEPTHOOK(exc_type, exc_value, exc_tb)


def install_debug_error_logging() -> bool:
    """Install opt-in sys.excepthook error/console capture. Returns True if active."""
    global _PREV_EXCEPTHOOK, _DEBUG_HOOK_INSTALLED
    if not is_debug_logging_enabled():
        return False
    if _DEBUG_HOOK_INSTALLED:
        return True
    _PREV_EXCEPTHOOK = sys.excepthook
    sys.excepthook = _fmf_excepthook
    _DEBUG_HOOK_INSTALLED = True
    return True


def uninstall_debug_error_logging() -> None:
    """Restore the previous sys.excepthook."""
    global _PREV_EXCEPTHOOK, _DEBUG_HOOK_INSTALLED
    if not _DEBUG_HOOK_INSTALLED:
        return
    if _PREV_EXCEPTHOOK is not None:
        sys.excepthook = _PREV_EXCEPTHOOK
    _PREV_EXCEPTHOOK = None
    _DEBUG_HOOK_INSTALLED = False


def _write_event(level: str, subsystem: str, operation: str, outcome: str, **details: Any) -> None:
    try:
        os.makedirs(DIAGNOSTICS_DIR, exist_ok=True)
        _rotate_diagnostics()
        with open(LOG_PATH, "a", encoding="utf-8") as stream:
            stream.write(
                json.dumps(
                    _event_record(level, subsystem, operation, outcome, details),
                    default=str,
                    separators=(",", ":"),
                )
                + "\n"
            )
    except Exception:
        pass


def _event_record(level, subsystem, operation, outcome, details):
    details = dict(details)
    return {
        "at": _diagnostic_time(),
        "sessionId": SESSION_ID,
        "level": level,
        "subsystem": subsystem,
        "operation": operation,
        "outcome": outcome,
        "packageVersion": details.pop("packageVersion", None),
        "details": details,
    }


def _write_events(records) -> None:
    """Append a buffered startup event batch with one rotation check and open."""
    if not records:
        return
    try:
        os.makedirs(DIAGNOSTICS_DIR, exist_ok=True)
        _rotate_diagnostics()
        with open(LOG_PATH, "a", encoding="utf-8") as stream:
            for arguments, details in records:
                stream.write(
                    json.dumps(
                        _event_record(*arguments, details),
                        default=str,
                        separators=(",", ":"),
                    )
                    + "\n"
                )
    except Exception:
        pass


def event(level: str, subsystem: str, operation: str, outcome: str, **details: Any) -> None:
    """Record one event without affecting product behavior on failure."""
    if _BUFFERING:
        _BUFFERED_RECORDS.append(("event", (level, subsystem, operation, outcome), details))
        return
    _write_event(level, subsystem, operation, outcome, **details)


def diagnostic_exception(
    subsystem: str, operation: str, error: BaseException, **details: Any
) -> None:
    trace = "".join(traceback.format_exception(type(error), error, error.__traceback__))
    details.update(error=str(error), traceback=trace)
    event("error", subsystem, operation, "failed", **details)


def _write_status(state: str, **details: Any) -> None:
    try:
        os.makedirs(DIAGNOSTICS_DIR, exist_ok=True)
        payload = {
            "state": state,
            "sessionId": SESSION_ID,
            "updatedAt": _diagnostic_time(),
            "details": details,
        }
        temporary = STATUS_PATH + ".tmp"
        with open(temporary, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, default=str)
        os.replace(temporary, STATUS_PATH)
    except Exception:
        pass


def set_status(state: str, **details: Any) -> None:
    if _BUFFERING:
        _BUFFERED_RECORDS.append(("status", (state,), details))
        return
    _write_status(state, **details)


def start_session(enabled: bool, package_version: str, freecad_version: Any) -> None:
    global _BUFFERING
    _BUFFERING = True
    _BUFFERED_RECORDS.clear()
    install_debug_error_logging()
    set_status("starting", enabled=enabled, packageVersion=package_version)
    event(
        "info",
        "startup",
        "session",
        "started",
        enabled=enabled,
        packageVersion=package_version,
        freeCADVersion=list(freecad_version),
    )


def flush_diagnostics() -> None:
    """Flush startup records after UI initialization leaves the critical path."""
    global _BUFFERING
    records = tuple(_BUFFERED_RECORDS)
    _BUFFERED_RECORDS.clear()
    _BUFFERING = False
    _write_events([(arguments, details) for kind, arguments, details in records if kind == "event"])
    for kind, arguments, details in records:
        if kind == "status":
            _write_status(*arguments, **details)


def diagnostic_summary() -> str:
    status: dict[str, Any] = {}
    try:
        with open(STATUS_PATH, encoding="utf-8") as stream:
            status = json.load(stream)
    except Exception:
        pass
    return "\n".join(
        (
            "FMF diagnostics",
            f"State: {status.get('state', 'unknown')}",
            f"Session: {status.get('sessionId', SESSION_ID)}",
            f"Updated: {status.get('updatedAt', 'unknown')}",
            f"Folder: {DIAGNOSTICS_DIR}",
        )
    )


@contextmanager
def transaction(document: Any, label: str):
    """Context manager for atomic document transactions with auto-abort on exception."""
    if document is not None and hasattr(document, "openTransaction"):
        document.openTransaction(label)
    try:
        yield
        if document is not None and hasattr(document, "commitTransaction"):
            document.commitTransaction()
    except Exception:
        if document is not None and hasattr(document, "abortTransaction"):
            try:
                document.abortTransaction()
            except Exception:
                pass
        raise


def notify(prefix: str, text: str, error: bool = False) -> None:
    """Show a non-modal result: report view line plus a transient status message."""
    if App is not None and hasattr(App, "Console"):
        printer = App.Console.PrintError if error else App.Console.PrintMessage
        printer(f"FMF {prefix}: {text}\n")
    try:
        if Gui is not None and hasattr(Gui, "getMainWindow"):
            window = Gui.getMainWindow()
            status_bar = window.statusBar() if window is not None else None
            if status_bar is not None:
                status_bar.showMessage(f"{prefix}: {text}", 8000)
    except Exception:
        pass


def log_swallowed(context: str, exc: Exception | None = None) -> None:
    """Log an exception that was caught and handled, preventing silent data-mutation failures."""
    msg = f"FMF: handled failure in {context}"
    if exc is not None:
        msg += f": {exc}"
    record_breadcrumb("swallowed", msg)
    try:
        if App is not None and hasattr(App, "Console") and hasattr(App.Console, "PrintLog"):
            App.Console.PrintLog(msg + "\n")
    except Exception:
        pass


class SketcherCommand:
    """Base class for ribbon commands operating within SketcherWorkbench.

    Provides the canonical, single-point IsActive implementation required for FreeCAD 1.1.
    """

    def IsActive(self) -> bool:
        if App is None or getattr(App, "ActiveDocument", None) is None:
            return False
        try:
            return Gui is not None and Gui.activeWorkbench().name() in {
                "SketcherWorkbench",
                "FMFSketchWorkbench",
            }
        except Exception:
            return False
