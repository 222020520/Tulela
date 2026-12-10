"""Secure, expiring device pairing and revocable device credentials."""

import hashlib
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4


class DevicePairingError(ValueError):
    """Raised when a pairing request is invalid or cannot change state."""


class DeviceStore:
    """Persist pairing requests and devices without storing bearer credentials."""

    def __init__(self, db_path: str | Path = ".tulela/devices.sqlite3") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS pairing_codes (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    code_hash TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    consumed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS devices (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    client_device_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    token_hash TEXT UNIQUE,
                    created_at TEXT NOT NULL,
                    last_seen_at TEXT,
                    revoked_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_devices_user
                    ON devices(user_id, created_at);
                CREATE TABLE IF NOT EXISTS pairing_requests (
                    id TEXT PRIMARY KEY,
                    device_id TEXT NOT NULL UNIQUE,
                    poll_secret_hash TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    redeemed_at TEXT,
                    FOREIGN KEY(device_id) REFERENCES devices(id)
                );
                """
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _hash(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    def create_pairing_code(
        self, user_id: str, *, ttl_seconds: int = 300
    ) -> dict[str, str]:
        """Create a one-use code that expires within 15 minutes."""
        if not user_id:
            raise ValueError("A host user ID is required.")
        if not 60 <= ttl_seconds <= 900:
            raise ValueError("Pairing code lifetime must be 60 to 900 seconds.")
        now = datetime.now(UTC)
        code = secrets.token_urlsafe(9)
        item = {
            "id": str(uuid4()),
            "code": code,
            "created_at": now.isoformat(),
            "expires_at": (now + timedelta(seconds=ttl_seconds)).isoformat(),
        }
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO pairing_codes (id, user_id, code_hash, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (item["id"], user_id, self._hash(code), item["created_at"], item["expires_at"]),
            )
        return item

    def claim_pairing(
        self, code: str, *, name: str, platform: str, client_device_id: str
    ) -> dict[str, str]:
        """Claim a pairing code and create a pending device request."""
        name = name.strip()
        platform = platform.strip().lower()
        client_device_id = client_device_id.strip()
        if not name or len(name) > 80:
            raise ValueError("Device name must contain 1 to 80 characters.")
        if platform not in {"android", "windows", "ios"}:
            raise ValueError("Unsupported device platform.")
        if not client_device_id or len(client_device_id) > 128:
            raise ValueError("A valid client device ID is required.")
        if not isinstance(code, str) or not code:
            raise DevicePairingError("Pairing code is invalid or expired.")

        now = datetime.now(UTC)
        request_id = str(uuid4())
        device_id = str(uuid4())
        poll_secret = secrets.token_urlsafe(32)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM pairing_codes WHERE code_hash = ?",
                (self._hash(code),),
            ).fetchone()
            if (
                row is None
                or row["consumed_at"] is not None
                or datetime.fromisoformat(row["expires_at"]) <= now
            ):
                raise DevicePairingError("Pairing code is invalid, expired, or already used.")
            expires_at = min(
                datetime.fromisoformat(row["expires_at"]),
                now + timedelta(minutes=10),
            ).isoformat()
            connection.execute(
                """
                INSERT INTO devices
                    (id, user_id, name, platform, client_device_id, status, created_at)
                VALUES (?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    device_id,
                    row["user_id"],
                    name,
                    platform,
                    client_device_id,
                    now.isoformat(),
                ),
            )
            connection.execute(
                """
                INSERT INTO pairing_requests
                    (id, device_id, poll_secret_hash, status, created_at, expires_at)
                VALUES (?, ?, ?, 'pending', ?, ?)
                """,
                (request_id, device_id, self._hash(poll_secret), now.isoformat(), expires_at),
            )
            connection.execute(
                "UPDATE pairing_codes SET consumed_at = ? WHERE id = ?",
                (now.isoformat(), row["id"]),
            )
        return {
            "request_id": request_id,
            "poll_secret": poll_secret,
            "status": "pending",
            "expires_at": expires_at,
        }

    def approve_pairing(self, user_id: str, request_id: str) -> dict[str, str]:
        """Approve a pending request belonging to this host account."""
        now = datetime.now(UTC)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT r.id, r.device_id, r.status, r.expires_at, d.user_id, d.status AS device_status
                FROM pairing_requests AS r
                JOIN devices AS d ON d.id = r.device_id
                WHERE r.id = ?
                """,
                (request_id,),
            ).fetchone()
            if row is None or row["user_id"] != user_id:
                raise DevicePairingError("Pairing request was not found.")
            if row["status"] != "pending" or row["device_status"] != "pending":
                raise DevicePairingError("Pairing request is no longer pending.")
            if datetime.fromisoformat(row["expires_at"]) <= now:
                connection.execute(
                    "UPDATE pairing_requests SET status = 'expired' WHERE id = ?",
                    (request_id,),
                )
                connection.execute(
                    "UPDATE devices SET status = 'expired' WHERE id = ?",
                    (row["device_id"],),
                )
                connection.commit()
                raise DevicePairingError("Pairing request has expired.")
            connection.execute(
                "UPDATE pairing_requests SET status = 'approved' WHERE id = ?",
                (request_id,),
            )
            connection.execute(
                "UPDATE devices SET status = 'approved' WHERE id = ?",
                (row["device_id"],),
            )
        return {"request_id": request_id, "device_id": row["device_id"], "status": "approved"}

    def redeem_pairing(self, request_id: str, poll_secret: str) -> dict[str, Any]:
        """Exchange an approved request secret for a one-time device bearer token."""
        now = datetime.now(UTC)
        token = secrets.token_urlsafe(32)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT r.*, d.user_id, d.name, d.platform, d.status AS device_status
                FROM pairing_requests AS r
                JOIN devices AS d ON d.id = r.device_id
                WHERE r.id = ?
                """,
                (request_id,),
            ).fetchone()
            if (
                row is None
                or not secrets.compare_digest(row["poll_secret_hash"], self._hash(poll_secret))
            ):
                raise DevicePairingError("Pairing request credentials are invalid.")
            if row["status"] == "pending":
                raise DevicePairingError("Pairing request is awaiting Windows approval.")
            if row["status"] != "approved" or row["device_status"] != "approved":
                raise DevicePairingError("Pairing request is no longer redeemable.")
            if datetime.fromisoformat(row["expires_at"]) <= now:
                connection.execute(
                    "UPDATE pairing_requests SET status = 'expired' WHERE id = ?",
                    (request_id,),
                )
                connection.execute(
                    "UPDATE devices SET status = 'expired' WHERE id = ?",
                    (row["device_id"],),
                )
                connection.commit()
                raise DevicePairingError("Pairing request has expired.")
            connection.execute(
                "UPDATE pairing_requests SET status = 'redeemed', redeemed_at = ? WHERE id = ?",
                (now.isoformat(), request_id),
            )
            connection.execute(
                "UPDATE devices SET status = 'active', token_hash = ? WHERE id = ?",
                (self._hash(token), row["device_id"]),
            )
        return {
            "device_id": row["device_id"],
            "device_token": token,
            "name": row["name"],
            "platform": row["platform"],
            "status": "active",
        }

    def list_devices(self, user_id: str) -> list[dict[str, Any]]:
        """List devices owned by a host account without returning credentials."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, name, platform, status, created_at, last_seen_at, revoked_at
                FROM devices WHERE user_id = ? ORDER BY created_at DESC
                """,
                (user_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def revoke_device(self, user_id: str, device_id: str) -> bool:
        """Revoke a device and invalidate its bearer token immediately."""
        now = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            changed = connection.execute(
                """
                UPDATE devices
                SET status = 'revoked', token_hash = NULL, revoked_at = ?
                WHERE id = ? AND user_id = ? AND status IN ('active', 'approved', 'pending')
                """,
                (now, device_id, user_id),
            ).rowcount
            if changed:
                connection.execute(
                    """
                    UPDATE pairing_requests SET status = 'revoked'
                    WHERE device_id = ? AND status IN ('pending', 'approved')
                    """,
                    (device_id,),
                )
        return changed == 1

    def authenticate_device(self, token: str) -> dict[str, Any] | None:
        """Resolve an active device bearer token and update its last-seen time."""
        if not isinstance(token, str) or not token:
            return None
        now = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, user_id, name, platform, status
                FROM devices WHERE token_hash = ? AND status = 'active'
                """,
                (self._hash(token),),
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                "UPDATE devices SET last_seen_at = ? WHERE id = ?",
                (now, row["id"]),
            )
        return dict(row)
