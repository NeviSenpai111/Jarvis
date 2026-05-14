from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import aiosqlite

log = logging.getLogger(__name__)


SCHEMA = """
CREATE TABLE IF NOT EXISTS scheduled (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL CHECK (kind IN ('timer', 'reminder')),
    text TEXT,
    fires_at TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    fired_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_scheduled_pending
    ON scheduled (fires_at) WHERE fired_at IS NULL;
"""


@dataclass(slots=True)
class ScheduledItem:
    id: int
    kind: str
    text: str | None
    fires_at: datetime


class Storage:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._db: aiosqlite.Connection | None = None

    async def open(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self.db_path)
        await self._db.executescript(SCHEMA)
        await self._db.commit()

    async def close(self) -> None:
        if self._db is not None:
            await self._db.close()
            self._db = None

    @property
    def db(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("Storage not opened")
        return self._db

    async def add_scheduled(self, kind: str, text: str | None, fires_at: datetime) -> int:
        cur = await self.db.execute(
            "INSERT INTO scheduled (kind, text, fires_at) VALUES (?, ?, ?)",
            (kind, text, fires_at.isoformat()),
        )
        await self.db.commit()
        return cur.lastrowid or 0

    async def due_items(self, now: datetime) -> list[ScheduledItem]:
        cur = await self.db.execute(
            "SELECT id, kind, text, fires_at FROM scheduled "
            "WHERE fired_at IS NULL AND fires_at <= ? ORDER BY fires_at",
            (now.isoformat(),),
        )
        rows = await cur.fetchall()
        return [
            ScheduledItem(
                id=row[0],
                kind=row[1],
                text=row[2],
                fires_at=datetime.fromisoformat(row[3]),
            )
            for row in rows
        ]

    async def mark_fired(self, item_id: int, fired_at: datetime) -> None:
        await self.db.execute(
            "UPDATE scheduled SET fired_at = ? WHERE id = ?",
            (fired_at.isoformat(), item_id),
        )
        await self.db.commit()

    async def list_pending(self, kind: str | None = None) -> list[ScheduledItem]:
        if kind is None:
            cur = await self.db.execute(
                "SELECT id, kind, text, fires_at FROM scheduled "
                "WHERE fired_at IS NULL ORDER BY fires_at"
            )
        else:
            cur = await self.db.execute(
                "SELECT id, kind, text, fires_at FROM scheduled "
                "WHERE fired_at IS NULL AND kind = ? ORDER BY fires_at",
                (kind,),
            )
        rows = await cur.fetchall()
        return [
            ScheduledItem(
                id=row[0],
                kind=row[1],
                text=row[2],
                fires_at=datetime.fromisoformat(row[3]),
            )
            for row in rows
        ]

    async def cancel_pending(self, kind: str | None = None) -> int:
        """Soft-delete pending items by marking them fired. Returns count.

        We don't hard-delete so history is preserved for debugging."""
        marker = datetime.now().isoformat()
        if kind is None:
            cur = await self.db.execute(
                "UPDATE scheduled SET fired_at = ? WHERE fired_at IS NULL",
                (marker,),
            )
        else:
            cur = await self.db.execute(
                "UPDATE scheduled SET fired_at = ? WHERE fired_at IS NULL AND kind = ?",
                (marker, kind),
            )
        await self.db.commit()
        return cur.rowcount or 0

    async def cancel_latest(self, kind: str | None = None) -> ScheduledItem | None:
        items = await self.list_pending(kind)
        if not items:
            return None
        # "Latest" meaning most-recently-created — that's the one a user just
        # set, which is what they almost always want to undo.
        if kind is None:
            cur = await self.db.execute(
                "SELECT id, kind, text, fires_at FROM scheduled "
                "WHERE fired_at IS NULL ORDER BY id DESC LIMIT 1"
            )
        else:
            cur = await self.db.execute(
                "SELECT id, kind, text, fires_at FROM scheduled "
                "WHERE fired_at IS NULL AND kind = ? ORDER BY id DESC LIMIT 1",
                (kind,),
            )
        row = await cur.fetchone()
        if row is None:
            return None
        item = ScheduledItem(
            id=row[0],
            kind=row[1],
            text=row[2],
            fires_at=datetime.fromisoformat(row[3]),
        )
        await self.db.execute(
            "UPDATE scheduled SET fired_at = ? WHERE id = ?",
            (datetime.now().isoformat(), item.id),
        )
        await self.db.commit()
        return item
