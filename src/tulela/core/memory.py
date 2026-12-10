"""Small, local SQLite-backed memory store; uses only the Python standard library."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


class MemoryStore:
    """Persistent local memory with simple text search and no network dependency."""

    def __init__(self, database_path: str | Path = ".tulela/memory.sqlite3") -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    tags TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_memories_created_at ON memories(created_at)"
            )

    def remember(self, content: str, tags: list[str] | None = None) -> dict[str, Any]:
        cleaned = content.strip()
        if not cleaned:
            raise ValueError("Memory content cannot be empty.")
        normalized_tags = sorted({tag.strip() for tag in (tags or []) if tag.strip()})
        item = {
            "id": str(uuid4()),
            "content": cleaned,
            "tags": normalized_tags,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO memories (id, content, tags, created_at) VALUES (?, ?, ?, ?)",
                (item["id"], item["content"], json.dumps(normalized_tags), item["created_at"]),
            )
        return item

    def list_memories(self, limit: int = 50) -> list[dict[str, Any]]:
        bounded_limit = max(1, min(limit, 200))
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, content, tags, created_at FROM memories "
                "ORDER BY created_at DESC LIMIT ?",
                (bounded_limit,),
            ).fetchall()
        return [self._row_to_item(row) for row in rows]

    def search(self, query: str, limit: int = 50) -> list[dict[str, Any]]:
        term = query.strip()
        if not term:
            return []
        bounded_limit = max(1, min(limit, 200))
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, content, tags, created_at FROM memories "
                "WHERE content LIKE ? ORDER BY created_at DESC LIMIT ?",
                (f"%{term}%", bounded_limit),
            ).fetchall()
        return [self._row_to_item(row) for row in rows]

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "content": row["content"],
            "tags": json.loads(row["tags"]),
            "created_at": row["created_at"],
        }
