"""All SQL queries live here. The rest of the code never talks to the database directly."""

from pathlib import Path

import aiosqlite

SCHEMA_PATH = Path(__file__).parent.parent / "schema.sql"


async def connect(db_path: str | Path) -> aiosqlite.Connection:
    db = await aiosqlite.connect(db_path)
    db.row_factory = aiosqlite.Row
    # SQLite does not check foreign keys unless this is turned on for every connection.
    await db.execute("PRAGMA foreign_keys = ON")
    return db


async def create_tables(db: aiosqlite.Connection) -> None:
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    await db.executescript(schema)
    await db.commit()
