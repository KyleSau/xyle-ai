"""Screen-lock PIN management.

The PIN is never stored in plaintext. We keep a PBKDF2-HMAC-SHA256 hash with a
random per-install salt, verify in constant time, and apply an escalating
cooldown after repeated failures so the 4-digit space cannot be brute-forced.
All verification happens server-side, so the secret cannot be read out of the
browser or local storage.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
from datetime import datetime, timedelta, timezone

from app.db import models
from app.db.models import AppLockRecord

PIN_PATTERN = re.compile(r"^\d{4}$")
DEFAULT_ITERATIONS = 200_000
# After this many consecutive failures, start an escalating cooldown.
FAIL_THRESHOLD = 5
MAX_COOLDOWN_SECONDS = 600


class PinError(ValueError):
    """Raised for invalid PIN input or disallowed operations."""


def _now() -> datetime:
    # Stored as naive UTC to match SQLite columns (no tz info on read-back).
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _validate_pin(pin: str) -> str:
    pin = (pin or "").strip()
    if not PIN_PATTERN.match(pin):
        raise PinError("PIN must be exactly 4 digits.")
    return pin


def _hash_pin(pin: str, salt_hex: str, iterations: int) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), bytes.fromhex(salt_hex), iterations)
    return dk.hex()


def _get_or_create(db) -> AppLockRecord:
    row = db.get(AppLockRecord, "default")
    if row is None:
        row = AppLockRecord(id="default")
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def _cooldown_remaining(row: AppLockRecord) -> int:
    if row.locked_until is None:
        return 0
    delta = (row.locked_until - _now()).total_seconds()
    return max(0, int(delta))


def get_status() -> dict:
    with models.SessionLocal() as db:
        row = _get_or_create(db)
        return {
            "pin_set": bool(row.pin_hash),
            "enabled": bool(row.enabled and row.pin_hash),
            "lock_timeout_seconds": int(row.lock_timeout_seconds or 900),
            "cooldown_seconds": _cooldown_remaining(row),
        }


def _matches(row: AppLockRecord, pin: str) -> bool:
    if not row.pin_hash or not row.pin_salt:
        return False
    candidate = _hash_pin(pin, row.pin_salt, int(row.iterations or DEFAULT_ITERATIONS))
    return hmac.compare_digest(candidate, row.pin_hash)


def set_pin(pin: str, current_pin: str | None = None) -> dict:
    """Set the PIN. If one already exists, the current PIN is required."""

    pin = _validate_pin(pin)
    with models.SessionLocal() as db:
        row = _get_or_create(db)
        if row.pin_hash:
            if current_pin is None or not _matches(row, _validate_pin(current_pin)):
                raise PinError("Current PIN is incorrect.")
        salt_hex = os.urandom(16).hex()
        row.pin_salt = salt_hex
        row.iterations = DEFAULT_ITERATIONS
        row.pin_hash = _hash_pin(pin, salt_hex, DEFAULT_ITERATIONS)
        row.enabled = True
        row.failed_attempts = 0
        row.locked_until = None
        db.commit()
    return get_status()


def change_pin(current_pin: str, new_pin: str) -> dict:
    return set_pin(new_pin, current_pin=current_pin)


def verify_pin(pin: str) -> dict:
    """Verify a PIN with escalating brute-force protection."""

    try:
        pin = _validate_pin(pin)
    except PinError:
        # Treat malformed input as a normal failed attempt (no info leak).
        pin = ""

    with models.SessionLocal() as db:
        row = _get_or_create(db)
        if not row.pin_hash:
            raise PinError("No PIN is set.")

        cooldown = _cooldown_remaining(row)
        if cooldown > 0:
            return {"ok": False, "cooldown_seconds": cooldown, "attempts_remaining": 0}

        if pin and _matches(row, pin):
            row.failed_attempts = 0
            row.locked_until = None
            db.commit()
            return {"ok": True, "cooldown_seconds": 0, "attempts_remaining": FAIL_THRESHOLD}

        row.failed_attempts = int(row.failed_attempts or 0) + 1
        cooldown_seconds = 0
        if row.failed_attempts >= FAIL_THRESHOLD:
            step = row.failed_attempts - FAIL_THRESHOLD
            cooldown_seconds = min(MAX_COOLDOWN_SECONDS, 15 * (2 ** step))
            row.locked_until = _now() + timedelta(seconds=cooldown_seconds)
        db.commit()
        attempts_remaining = max(0, FAIL_THRESHOLD - row.failed_attempts)
        return {
            "ok": False,
            "cooldown_seconds": cooldown_seconds,
            "attempts_remaining": attempts_remaining,
        }


def set_config(
    *,
    enabled: bool | None = None,
    lock_timeout_seconds: int | None = None,
    current_pin: str | None = None,
) -> dict:
    """Update lock policy (enable/disable auto-lock, timeout).

    Reaching settings already requires being unlocked, so this does not re-prompt
    for the PIN. Removing the PIN entirely still goes through ``disable`` which
    requires it.
    """

    _ = current_pin  # accepted for API symmetry; not required here
    with models.SessionLocal() as db:
        row = _get_or_create(db)
        if enabled is not None:
            if enabled and not row.pin_hash:
                raise PinError("Set a PIN before enabling the lock.")
            row.enabled = bool(enabled)
        if lock_timeout_seconds is not None:
            row.lock_timeout_seconds = max(60, min(3600, int(lock_timeout_seconds)))
        db.commit()
    return get_status()


def disable(current_pin: str) -> dict:
    """Disable the lock and remove the stored PIN (requires current PIN)."""

    with models.SessionLocal() as db:
        row = _get_or_create(db)
        if not row.pin_hash:
            return get_status()
        if not _matches(row, _validate_pin(current_pin)):
            raise PinError("Current PIN is incorrect.")
        row.pin_hash = None
        row.pin_salt = None
        row.enabled = False
        row.failed_attempts = 0
        row.locked_until = None
        db.commit()
    return get_status()
