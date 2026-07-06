from __future__ import annotations

import os
import tempfile

import pytest

from app.db.models import init_db, rebind_engine


@pytest.fixture()
def lock_service():
    db_path = os.path.join(tempfile.mkdtemp(), "lock.db")
    url = f"sqlite:///{db_path}"
    rebind_engine(url)
    init_db()
    from app.security import pin

    yield pin


def test_default_status_no_pin(lock_service):
    status = lock_service.get_status()
    assert status["pin_set"] is False
    assert status["enabled"] is False


def test_set_pin_rejects_non_four_digits(lock_service):
    with pytest.raises(lock_service.PinError):
        lock_service.set_pin("12")
    with pytest.raises(lock_service.PinError):
        lock_service.set_pin("abcd")


def test_set_and_verify(lock_service):
    status = lock_service.set_pin("1234")
    assert status["pin_set"] and status["enabled"]
    assert lock_service.verify_pin("1234")["ok"] is True
    assert lock_service.verify_pin("0000")["ok"] is False


def test_changing_pin_requires_current(lock_service):
    lock_service.set_pin("1234")
    with pytest.raises(lock_service.PinError):
        lock_service.set_pin("5678", current_pin="0000")
    lock_service.change_pin("1234", "5678")
    assert lock_service.verify_pin("5678")["ok"] is True
    assert lock_service.verify_pin("1234")["ok"] is False


def test_brute_force_cooldown(lock_service):
    lock_service.set_pin("1234")
    for _ in range(lock_service.FAIL_THRESHOLD - 1):
        assert lock_service.verify_pin("0000")["cooldown_seconds"] == 0
    locked = lock_service.verify_pin("0000")
    assert locked["cooldown_seconds"] > 0
    # Correct PIN is blocked while the cooldown is active.
    assert lock_service.verify_pin("1234")["ok"] is False


def test_disable_requires_pin(lock_service):
    lock_service.set_pin("1234")
    with pytest.raises(lock_service.PinError):
        lock_service.disable("0000")
    status = lock_service.disable("1234")
    assert status["pin_set"] is False
    assert status["enabled"] is False


def test_timeout_config_clamped(lock_service):
    lock_service.set_pin("1234")
    assert lock_service.set_config(lock_timeout_seconds=10)["lock_timeout_seconds"] == 60
    assert lock_service.set_config(lock_timeout_seconds=99999)["lock_timeout_seconds"] == 3600
    assert lock_service.set_config(lock_timeout_seconds=600)["lock_timeout_seconds"] == 600
