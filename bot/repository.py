"""All SQL queries live here. The rest of the code never talks to the database directly."""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import aiosqlite

SCHEMA_PATH = Path(__file__).parent.parent / "schema.sql"

# The bot shares one connection between all handlers. SQLite transactions do not
# separate two coroutines that use the same connection, so we also need a lock:
# only one transaction at a time per connection.
_transaction_locks: dict[aiosqlite.Connection, asyncio.Lock] = {}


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


@asynccontextmanager
async def transaction(db: aiosqlite.Connection):
    """Run several queries as one unit: either all of them are saved or none."""
    if db not in _transaction_locks:
        _transaction_locks[db] = asyncio.Lock()

    async with _transaction_locks[db]:
        # IMMEDIATE takes the write lock at once, so other processes
        # (for example a backup or the seed script) wait for us.
        await db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            await db.rollback()
            raise
        await db.commit()


# users


async def get_user(db: aiosqlite.Connection, telegram_id: int) -> aiosqlite.Row | None:
    cursor = await db.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,))
    return await cursor.fetchone()


async def upsert_user(
    db: aiosqlite.Connection,
    telegram_id: int,
    username: str | None,
    shovels: int,
    now: datetime,
) -> None:
    """Create a new player with `shovels` shovels, or update the username and last visit (ФТ-02).

    An existing player keeps their shovels.
    """
    now_text = now.isoformat()
    await db.execute(
        """
        INSERT INTO users (telegram_id, username, shovels, last_shovel_tick, created_at, last_seen_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT (telegram_id) DO UPDATE SET
            username = excluded.username,
            last_seen_at = excluded.last_seen_at
        """,
        (telegram_id, username, shovels, now_text, now_text, now_text),
    )


async def save_shovels(
    db: aiosqlite.Connection,
    telegram_id: int,
    shovels: int,
    last_shovel_tick: datetime,
) -> None:
    await db.execute(
        "UPDATE users SET shovels = ?, last_shovel_tick = ? WHERE telegram_id = ?",
        (shovels, last_shovel_tick.isoformat(), telegram_id),
    )


# artifacts


async def random_artifact_by_rarity(db: aiosqlite.Connection, rarity: str) -> aiosqlite.Row | None:
    """A random published, not hidden exhibit of this rarity, or None if there is none."""
    cursor = await db.execute(
        """
        SELECT * FROM artifacts
        WHERE rarity = ? AND is_published = 1 AND is_hidden = 0
        ORDER BY RANDOM()
        LIMIT 1
        """,
        (rarity,),
    )
    return await cursor.fetchone()


# finds


async def add_find(db: aiosqlite.Connection, user_id: int, met_object_id: int, now: datetime) -> bool:
    """Put the exhibit into the player's museum. Return False if it was already there."""
    cursor = await db.execute(
        "INSERT OR IGNORE INTO finds (user_id, met_object_id, found_at) VALUES (?, ?, ?)",
        (user_id, met_object_id, now.isoformat()),
    )
    return cursor.rowcount == 1


# digs


async def log_dig(db: aiosqlite.Connection, user_id: int, command: str, outcome: str, now: datetime) -> None:
    await db.execute(
        "INSERT INTO digs (user_id, command, outcome, created_at) VALUES (?, ?, ?, ?)",
        (user_id, command, outcome, now.isoformat()),
    )
