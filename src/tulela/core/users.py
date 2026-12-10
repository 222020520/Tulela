"""Local user storage with salted scrypt password hashing."""

import hashlib
import hmac
import re
import secrets
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

_USERNAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{2,63}$")
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_LENGTH = 64
_SALT_LENGTH = 16


class UserAlreadyExistsError(ValueError):
    """Raised when a normalized username is already registered."""


class UserStore:
    """Persist local users without exposing password hashes through public methods."""

    def __init__(self, db_path: str | Path = ".tulela/users.sqlite3") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _normalize_username(username: str) -> str:
        normalized = username.strip().lower()
        if not _USERNAME_PATTERN.fullmatch(normalized):
            raise ValueError(
                "Username must be 3-64 characters and use letters, numbers, "
                "periods, underscores, or hyphens."
            )
        return normalized

    @staticmethod
    def _hash_password(password: str, salt: bytes | None = None) -> str:
        if not isinstance(password, str) or not 12 <= len(password) <= 256:
            raise ValueError("Password must contain between 12 and 256 characters.")
        salt = salt or secrets.token_bytes(_SALT_LENGTH)
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=_SCRYPT_N,
            r=_SCRYPT_R,
            p=_SCRYPT_P,
            dklen=_SCRYPT_LENGTH,
        )
        return (
            f"scrypt\u0024{_SCRYPT_N}\u0024{_SCRYPT_R}\u0024{_SCRYPT_P}"
            f"\u0024{salt.hex()}\u0024{digest.hex()}"
        )

    @staticmethod
    def _verify_password(password: str, encoded_hash: str) -> bool:
        try:
            algorithm, n, r, p, salt_hex, digest_hex = encoded_hash.split("\u0024")
            if algorithm != "scrypt":
                return False
            expected = bytes.fromhex(digest_hex)
            actual = hashlib.scrypt(
                password.encode("utf-8"),
                salt=bytes.fromhex(salt_hex),
                n=int(n),
                r=int(r),
                p=int(p),
                dklen=len(expected),
            )
        except (ValueError, TypeError, MemoryError):
            return False
        return hmac.compare_digest(actual, expected)

    @staticmethod
    def _public_user(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "username": row["username"],
            "created_at": row["created_at"],
            "enabled": bool(row["enabled"]),
        }

    def create_user(self, username: str, password: str) -> dict[str, Any]:
        """Create a local user and return only non-secret account fields."""
        normalized = self._normalize_username(username)
        password_hash = self._hash_password(password)
        user = {
            "id": str(uuid4()),
            "username": normalized,
            "created_at": datetime.now(UTC).isoformat(),
            "enabled": True,
        }
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO users (id, username, password_hash, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (user["id"], normalized, password_hash, user["created_at"]),
                )
        except sqlite3.IntegrityError as exc:
            raise UserAlreadyExistsError("Username is already registered.") from exc
        return user

    def authenticate(self, username: str, password: str) -> dict[str, Any] | None:
        """Verify credentials and return a public user record, or None."""
        try:
            normalized = self._normalize_username(username)
        except (AttributeError, ValueError):
            return None
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE username = ?", (normalized,)
            ).fetchone()
        if row is None or not row["enabled"]:
            return None
        if not self._verify_password(password, row["password_hash"]):
            return None
        return self._public_user(row)

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        """Return non-secret account details by stable user ID."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        return self._public_user(row) if row is not None else None

    def get_user(self, username: str) -> dict[str, Any] | None:
        """Return non-secret account details for a normalized username."""
        try:
            normalized = self._normalize_username(username)
        except (AttributeError, ValueError):
            return None
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE username = ?", (normalized,)
            ).fetchone()
        return self._public_user(row) if row is not None else None
