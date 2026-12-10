"""Tests for secure local bearer sessions."""

import sqlite3
from datetime import UTC, datetime, timedelta

from tulela.core.sessions import SessionStore


def test_session_token_is_hashed_and_can_be_resolved(tmp_path) -> None:
    database = tmp_path / "sessions.sqlite3"
    store = SessionStore(database)
    created = store.create_session("user-123")

    assert created["token"]
    assert store.get_session(created["token"])["user_id"] == "user-123"
    with sqlite3.connect(database) as connection:
        stored_hash = connection.execute(
            "SELECT token_hash FROM sessions WHERE id = ?", (created["id"],)
        ).fetchone()[0]
    assert created["token"] not in stored_hash
    assert stored_hash != created["token"]


def test_revoked_session_cannot_be_reused(tmp_path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    created = store.create_session("user-123")

    assert store.revoke_session(created["token"]) is True
    assert store.get_session(created["token"]) is None
    assert store.revoke_session(created["token"]) is False


def test_expired_session_is_rejected_and_revoked(tmp_path) -> None:
    database = tmp_path / "sessions.sqlite3"
    store = SessionStore(database)
    created = store.create_session("user-123")
    expired = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE sessions SET expires_at = ? WHERE id = ?", (expired, created["id"])
        )

    assert store.get_session(created["token"]) is None
    with sqlite3.connect(database) as connection:
        revoked_at = connection.execute(
            "SELECT revoked_at FROM sessions WHERE id = ?", (created["id"],)
        ).fetchone()[0]
    assert revoked_at is not None


def test_session_lifetime_is_validated(tmp_path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    try:
        store.create_session("user-123", ttl_seconds=30)
    except ValueError as exc:
        assert "lifetime" in str(exc)
    else:
        raise AssertionError("Invalid session lifetime should fail.")
