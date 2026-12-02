"""Tests for opt-in debug error and console tail logging in fmf_common."""

from __future__ import annotations

import json
import sys
from types import SimpleNamespace

import fmf_common


def test_debug_logging_disabled_by_default(monkeypatch, tmp_path):
    monkeypatch.delenv(fmf_common.DEBUG_ENV_VAR, raising=False)
    monkeypatch.setattr(fmf_common, "App", None)
    monkeypatch.setattr(fmf_common, "DIAGNOSTICS_DIR", str(tmp_path))
    monkeypatch.setattr(fmf_common, "DEBUG_LOG_PATH", str(tmp_path / "debug-errors.jsonl"))
    fmf_common.uninstall_debug_error_logging()

    orig_hook = sys.excepthook
    assert fmf_common.is_debug_logging_enabled() is False
    assert fmf_common.install_debug_error_logging() is False
    assert sys.excepthook is orig_hook

    try:
        raise ValueError("should not be logged")
    except ValueError as exc:
        fmf_common.write_debug_error(type(exc), exc, exc.__traceback__)

    assert not (tmp_path / "debug-errors.jsonl").exists()


def test_debug_logging_enabled_via_env_captures_traceback_and_breadcrumbs(monkeypatch, tmp_path):
    monkeypatch.setenv(fmf_common.DEBUG_ENV_VAR, "1")
    monkeypatch.setattr(fmf_common, "DIAGNOSTICS_DIR", str(tmp_path))
    log_file = tmp_path / "debug-errors.jsonl"
    monkeypatch.setattr(fmf_common, "DEBUG_LOG_PATH", str(log_file))
    monkeypatch.setattr(
        fmf_common, "_read_widget_tail", lambda name, max_lines=80: [f"{name}: line1"]
    )
    fmf_common._BREADCRUMBS.clear()
    fmf_common.uninstall_debug_error_logging()

    chained: list[str] = []
    monkeypatch.setattr(sys, "excepthook", lambda t, v, tb: chained.append(str(v)))

    try:
        assert fmf_common.is_debug_logging_enabled() is True
        assert fmf_common.install_debug_error_logging() is True
        fmf_common.record_breadcrumb("command", "Sketcher_CreateArc")

        try:
            raise RuntimeError("hook sketch exploded")
        except RuntimeError as exc:
            sys.excepthook(type(exc), exc, exc.__traceback__)

        assert chained == ["hook sketch exploded"]
        assert log_file.is_file()
        record = json.loads(log_file.read_text(encoding="utf-8").strip())
        assert record["errorType"] == "RuntimeError"
        assert record["error"] == "hook sketch exploded"
        assert "RuntimeError: hook sketch exploded" in record["traceback"]
        assert any(b["message"] == "Sketcher_CreateArc" for b in record["breadcrumbs"])
        assert record["reportViewTail"] == ["Report view: line1"]
        assert record["pythonConsoleTail"] == ["Python console: line1"]
    finally:
        fmf_common.uninstall_debug_error_logging()


def test_debug_logging_enabled_via_freecad_pref_and_overridden_by_env(monkeypatch):
    monkeypatch.delenv(fmf_common.DEBUG_ENV_VAR, raising=False)
    fake_param = SimpleNamespace(
        GetBool=lambda key, default=False: key == fmf_common.DEBUG_PREF_KEY
    )
    fake_app = SimpleNamespace(ParamGet=lambda group: fake_param)
    monkeypatch.setattr(fmf_common, "App", fake_app)

    assert fmf_common.is_debug_logging_enabled() is True

    monkeypatch.setenv(fmf_common.DEBUG_ENV_VAR, "0")
    assert fmf_common.is_debug_logging_enabled() is False
