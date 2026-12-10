"""Persistent, expiring approval requests for sensitive local tool operations."""

import json
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any


class ApprovalRequestError(ValueError):
    """Raised when an approval request is missing, expired, or in the wrong state."""


class ApprovalStore:
    """Store pending tool calls and enforce one-time approval consumption."""

    def __init__(self, db_path: str | Path = ".tulela/approvals.sqlite3") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS approval_requests (
                    id TEXT PRIMARY KEY,
                    tool_name TEXT NOT NULL,
                    arguments_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    decided_at TEXT
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_approval_status ON approval_requests(status, expires_at)"
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def create(
        self, tool_name: str, arguments: dict[str, Any], *, ttl_seconds: int = 600
    ) -> dict[str, str]:
        now = datetime.now(UTC)
        request_id = secrets.token_urlsafe(24)
        expires_at = now + timedelta(seconds=ttl_seconds)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO approval_requests
                    (id, tool_name, arguments_json, status, created_at, expires_at)
                VALUES (?, ?, ?, 'pending', ?, ?)
                """,
                (
                    request_id,
                    tool_name,
                    json.dumps(arguments, separators=(",", ":"), sort_keys=True),
                    now.isoformat(),
                    expires_at.isoformat(),
                ),
            )
        return {
            "id": request_id,
            "tool_name": tool_name,
            "status": "pending",
            "created_at": now.isoformat(),
            "expires_at": expires_at.isoformat(),
        }

    def decide(self, request_id: str, *, approved: bool) -> dict[str, str]:
        now = datetime.now(UTC)
        new_status = "approved" if approved else "rejected"
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status, expires_at FROM approval_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
            if row is None:
                raise ApprovalRequestError("Approval request was not found.")
            if row["status"] != "pending":
                raise ApprovalRequestError("Approval request is no longer pending.")
            if datetime.fromisoformat(row["expires_at"]) <= now:
                connection.execute(
                    "UPDATE approval_requests SET status = 'expired' WHERE id = ?",
                    (request_id,),
                )
                connection.commit()
                raise ApprovalRequestError("Approval request has expired.")
            connection.execute(
                "UPDATE approval_requests SET status = ?, decided_at = ? WHERE id = ?",
                (new_status, now.isoformat(), request_id),
            )
        return {"id": request_id, "status": new_status}

    def consume(self, request_id: str, tool_name: str) -> dict[str, Any]:
        now = datetime.now(UTC)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM approval_requests WHERE id = ?", (request_id,)
            ).fetchone()
            if row is None:
                raise ApprovalRequestError("Approval request was not found.")
            if row["tool_name"] != tool_name:
                raise ApprovalRequestError("Approval request does not match this tool.")
            if row["status"] != "approved":
                raise ApprovalRequestError("Tool call has not been approved.")
            if datetime.fromisoformat(row["expires_at"]) <= now:
                connection.execute(
                    "UPDATE approval_requests SET status = 'expired' WHERE id = ?",
                    (request_id,),
                )
                connection.commit()
                raise ApprovalRequestError("Approval request has expired.")
            changed = connection.execute(
                "UPDATE approval_requests SET status = 'consumed' WHERE id = ? AND status = 'approved'",
                (request_id,),
            ).rowcount
            if changed != 1:
                raise ApprovalRequestError("Approval request has already been consumed.")
            return json.loads(row["arguments_json"])
