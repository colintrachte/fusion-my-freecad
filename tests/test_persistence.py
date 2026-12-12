"""Tests for fmf_persistence service."""

from __future__ import annotations

import pytest

import fmf_persistence as persistence


@pytest.fixture(autouse=True)
def clean_persistence():
    persistence.reset()
    yield
    persistence.reset()


def test_persistence_dirty_tracking(env):
    assert persistence.is_parameters_dirty() is False
    assert persistence.flush_parameters() is False
    assert env.saved_parameters == 0

    persistence.mark_parameters_dirty()
    assert persistence.is_parameters_dirty() is True

    success = persistence.flush_parameters()
    assert success is True
    assert persistence.is_parameters_dirty() is False
    assert env.saved_parameters == 1


def test_persistence_force_flush(env):
    assert persistence.is_parameters_dirty() is False
    success = persistence.flush_parameters(force=True)
    assert success is True
    assert env.saved_parameters == 1


@pytest.mark.parametrize("force", [False, True], ids=["dirty", "forced"])
def test_failed_save_is_retried_on_the_next_normal_flush(env, monkeypatch, force):
    def fail_save():
        raise OSError("preferences could not be written")

    if not force:
        persistence.mark_parameters_dirty()
    with monkeypatch.context() as patch:
        patch.setattr(env.app, "saveParameter", fail_save)
        assert persistence.flush_parameters(force=force) is False

    assert persistence.is_parameters_dirty() is True
    assert persistence.flush_parameters() is True
    assert persistence.is_parameters_dirty() is False
    assert persistence.flush_parameters() is False
    assert env.saved_parameters == 1
    assert persistence.snapshot()["flush_count"] == 2


def test_unavailable_save_keeps_preferences_dirty(env, monkeypatch):
    persistence.mark_parameters_dirty()
    with monkeypatch.context() as patch:
        patch.delattr(env.app, "saveParameter")
        assert persistence.flush_parameters() is False

    assert persistence.flush_parameters() is True
    assert persistence.is_parameters_dirty() is False
    assert env.saved_parameters == 1


def test_persistence_reset():
    persistence.mark_parameters_dirty()
    assert persistence.is_parameters_dirty() is True
    persistence.reset()
    assert persistence.is_parameters_dirty() is False


def test_persistence_snapshot_and_flush_count(env):
    snap = persistence.snapshot()
    assert snap["parameters_dirty"] is False
    assert snap["flush_count"] == 0

    persistence.mark_parameters_dirty()
    assert persistence.snapshot()["parameters_dirty"] is True

    persistence.flush_parameters()
    snap2 = persistence.snapshot()
    assert snap2["parameters_dirty"] is False
    assert snap2["flush_count"] == 1

    persistence.reset()
    assert persistence.snapshot()["flush_count"] == 0
