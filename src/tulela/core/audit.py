"""Persistent, privacy-conscious audit trail for local tool activity."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4


class AuditStore:
    """Store tool audit events in a local SQLite database."""

    def __init__(self, db_path: str | Path = ".tulela/audit.sqlite3") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS tool_audit (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    argument_names TEXT NOT NULL,
                    detail TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_tool_audit_created_at "
                "ON tool_audit(created_at DESC)"
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def record(
        self,
        *,
        actor: str,
        tool_name: str,
        status: str,
        argument_names: list[str],
        detail: str = "",
    ) -> dict[str, Any]:
        event = {
            "id": str(uuid4()),
            "created_at": datetime.now(UTC).isoformat(),
            "actor": actor,
            "tool_name": tool_name,
            "status": status,
            "argument_names": sorted(argument_names),
            "detail": detail[:500],
        }
        import json

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO tool_audit
                (id, created_at, actor, tool_name, status, argument_names, detail)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event["id"],
                    event["created_at"],
                    event["actor"],
                    event["tool_name"],
                    event["status"],
                    json.dumps(event["argument_names"]),
                    event["detail"],
                ),
            )
        return event

    def list_events(self, limit: int = 50) -> list[dict[str, Any]]:
        import json

        if not 1 <= limit <= 200:
            raise ValueError("Audit limit must be between 1 and 200.")
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM tool_audit ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "id": row["id"],
                "created_at": row["created_at"],
                "actor": row["actor"],
                "tool_name": row["tool_name"],
                "status": row["status"],
                "argument_names": json.loads(row["argument_names"]),
                "detail": row["detail"],
            }
            for row in rows
        ]
