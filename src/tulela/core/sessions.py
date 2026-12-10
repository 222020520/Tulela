"""Opaque, expiring local login sessions with hashed bearer tokens."""

import hashlib
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4


class SessionStore:
    """Persist revocable sessions without storing the bearer token itself."""

    def __init__(self, db_path: str | Path = ".tulela/sessions.sqlite3") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    revoked_at TEXT
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id, expires_at)"
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _token_hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def create_session(
        self, user_id: str, *, ttl_seconds: int = 43_200
    ) -> dict[str, Any]:
        """Create a session and return its bearer token exactly once."""
        if not user_id:
            raise ValueError("A user ID is required.")
        if not 60 <= ttl_seconds <= 2_592_000:
            raise ValueError("Session lifetime must be between 60 and 2592000 seconds.")
        now = datetime.now(UTC)
        expires_at = now + timedelta(seconds=ttl_seconds)
        token = secrets.token_urlsafe(32)
        session = {
            "id": str(uuid4()),
            "user_id": user_id,
            "created_at": now.isoformat(),
            "expires_at": expires_at.isoformat(),
            "token": token,
        }
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO sessions (id, user_id, token_hash, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    session["id"],
                    user_id,
                    self._token_hash(token),
                    session["created_at"],
                    session["expires_at"],
                ),
            )
        return session

    def get_session(self, token: str) -> dict[str, str] | None:
        """Return session metadata for a valid token, or None."""
        if not isinstance(token, str) or not token:
            return None
        token_hash = self._token_hash(token)
        now = datetime.now(UTC)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM sessions WHERE token_hash = ?", (token_hash,)
            ).fetchone()
            if row is None or row["revoked_at"] is not None:
                return None
            if datetime.fromisoformat(row["expires_at"]) <= now:
                connection.execute(
                    "UPDATE sessions SET revoked_at = ? WHERE id = ?",
                    (now.isoformat(), row["id"]),
                )
                return None
        return {
            "id": row["id"],
            "user_id": row["user_id"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
        }

    def revoke_session(self, token: str) -> bool:
        """Revoke a bearer token; return whether an active session was changed."""
        if not isinstance(token, str) or not token:
            return False
        now = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            changed = connection.execute(
                """
                UPDATE sessions SET revoked_at = ?
                WHERE token_hash = ? AND revoked_at IS NULL AND expires_at > ?
                """,
                (now, self._token_hash(token), now),
            ).rowcount
        return changed == 1
