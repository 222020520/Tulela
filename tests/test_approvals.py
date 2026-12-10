"""Tests for persistent approval request lifecycle behavior."""

import sqlite3

import pytest

from tulela.core.approvals import ApprovalRequestError, ApprovalStore


def test_expired_approved_request_persists_expired_status(tmp_path) -> None:
    database = tmp_path / "approvals.sqlite3"
    store = ApprovalStore(database)
    request = store.create("memory.remember", {"content": "test"})
    store.decide(request["id"], approved=True)

    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE approval_requests SET expires_at = ? WHERE id = ?",
            ("2000-01-01T00:00:00+00:00", request["id"]),
        )

    with pytest.raises(ApprovalRequestError, match="expired"):
        store.consume(request["id"], "memory.remember")

    with sqlite3.connect(database) as connection:
        status = connection.execute(
            "SELECT status FROM approval_requests WHERE id = ?",
            (request["id"],),
        ).fetchone()[0]

    assert status == "expired"
