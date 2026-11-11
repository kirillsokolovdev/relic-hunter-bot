"""All SQL queries live here. The rest of the code never talks to the database directly.

The connection works in autocommit mode: every statement is saved at once.
When several statements must be saved together, wrap them in transaction().
Never call db.commit() outside this file.
"""

import asyncio
import weakref
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path

import aiosqlite

SCHEMA_PATH = Path(__file__).parent.parent / "schema.sql"

# The bot shares one connection between all handlers. SQLite transactions do not
# separate two coroutines that use the same connection, so we also need a lock:
# only one transaction at a time per connection.
# A weak dictionary forgets a connection (and its lock) once the connection is gone.
_transaction_locks: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()

# True while the current coroutine is inside transaction(). Used to catch nesting,
# which would otherwise wait for its own lock forever.
_in_transaction: ContextVar[bool] = ContextVar("in_transaction", default=False)


def _check_aware(now: datetime) -> None:
    """All times are stored in UTC, so a time without a timezone is a bug."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware (UTC)")


async def connect(db_path: str | Path) -> aiosqlite.Connection:
    # isolation_level=None: Python does not open hidden transactions for us.
    db = await aiosqlite.connect(db_path, isolation_level=None)
    db.row_factory = aiosqlite.Row
    # SQLite does not check foreign keys unless this is turned on for every connection.
    await db.execute("PRAGMA foreign_keys = ON")
    return db


async def create_tables(db: aiosqlite.Connection) -> None:
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    await db.executescript(schema)


@asynccontextmanager
async def transaction(db: aiosqlite.Connection):
    """Run several queries as one unit: either all of them are saved or none.

    transaction() cannot be nested: put all the queries into one block.
    """
    if _in_transaction.get():
        raise RuntimeError("transaction() cannot be nested")

    if db not in _transaction_locks:
        _transaction_locks[db] = asyncio.Lock()

    async with _transaction_locks[db]:
        token = _in_transaction.set(True)
        try:
            # IMMEDIATE takes the write lock at once, so other processes
            # (for example a backup or the seed script) wait for us.
            await db.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                await db.rollback()
                raise
            await db.commit()
        finally:
            _in_transaction.reset(token)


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
    _check_aware(now)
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


async def update_shovels(
    db: aiosqlite.Connection,
    telegram_id: int,
    old_shovels: int,
    old_tick: str,
    new_shovels: int,
    new_tick: datetime,
) -> bool:
    """Save the new shovels, but only if the row still has the old values we read.

    `old_tick` is the text exactly as it was read from the database.
    Return False if someone changed the row in between (then nothing is saved).
    """
    cursor = await db.execute(
        """
        UPDATE users SET shovels = ?, last_shovel_tick = ?
        WHERE telegram_id = ? AND shovels = ? AND last_shovel_tick = ?
        """,
        (new_shovels, new_tick.isoformat(), telegram_id, old_shovels, old_tick),
    )
    return cursor.rowcount == 1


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


async def get_published_artifact(db: aiosqlite.Connection, met_object_id: int) -> aiosqlite.Row | None:
    """A published exhibit by ID, or None. Hidden exhibits are returned too (ФТ-20)."""
    cursor = await db.execute(
        "SELECT * FROM artifacts WHERE met_object_id = ? AND is_published = 1",
        (met_object_id,),
    )
    return await cursor.fetchone()


async def insert_artifact(
    db: aiosqlite.Connection,
    met_object_id: int,
    title: str,
    region: str,
    rarity: str,
    object_date: str | None,
    image_url: str,
    museum_url: str,
    is_published: bool,
    now: datetime,
) -> bool:
    """Add an exhibit to the catalog. Return False if this ID is already there (nothing is changed)."""
    _check_aware(now)
    now_text = now.isoformat()
    cursor = await db.execute(
        """
        INSERT INTO artifacts (met_object_id, title, region, rarity, object_date, image_url,
                               museum_url, is_published, added_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (met_object_id) DO NOTHING
        """,
        (met_object_id, title, region, rarity, object_date, image_url, museum_url,
         int(is_published), now_text, now_text),
    )
    return cursor.rowcount == 1


async def set_tg_file_id(db: aiosqlite.Connection, met_object_id: int, file_id: str) -> None:
    """Remember the Telegram file_id of the exhibit photo (SOW 8.1).

    updated_at is not changed: it only tracks the admin's edits.
    """
    await db.execute(
        "UPDATE artifacts SET tg_file_id = ? WHERE met_object_id = ?",
        (file_id, met_object_id),
    )


# finds


async def add_find(db: aiosqlite.Connection, user_id: int, met_object_id: int, now: datetime) -> bool:
    """Put the exhibit into the player's museum. Return False if it was already there."""
    cursor = await db.execute(
        "INSERT OR IGNORE INTO finds (user_id, met_object_id, found_at) VALUES (?, ?, ?)",
        (user_id, met_object_id, now.isoformat()),
    )
    return cursor.rowcount == 1


async def user_finds(db: aiosqlite.Connection, user_id: int) -> list[aiosqlite.Row]:
    """The player's museum: published exhibits, the oldest find first.

    Hidden exhibits stay in the museum (ФТ-20). Only the published columns are read,
    never the draft_* ones.
    """
    cursor = await db.execute(
        """
        SELECT a.met_object_id, a.title, a.region, a.rarity
        FROM finds AS f
        JOIN artifacts AS a ON a.met_object_id = f.met_object_id
        WHERE f.user_id = ? AND a.is_published = 1
        ORDER BY f.found_at, a.met_object_id
        """,
        (user_id,),
    )
    return list(await cursor.fetchall())


# digs


async def log_dig(db: aiosqlite.Connection, user_id: int, command: str, outcome: str, now: datetime) -> None:
    await db.execute(
        "INSERT INTO digs (user_id, command, outcome, created_at) VALUES (?, ?, ?, ?)",
        (user_id, command, outcome, now.isoformat()),
    )
