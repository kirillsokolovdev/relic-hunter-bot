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

# Connection held by the current transaction. Used to avoid reacquiring its lock.
_in_transaction: ContextVar[aiosqlite.Connection | None] = ContextVar("in_transaction", default=None)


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
    cursor = await db.execute("PRAGMA table_info(artifacts)")
    columns = {row["name"] for row in await cursor.fetchall()}
    if "revision" in columns:
        return

    # Rebuild the parent table with foreign keys disabled on this connection.
    # The original name is restored before foreign keys are enabled again.
    artifact_body = schema.split("CREATE TABLE IF NOT EXISTS artifacts (", 1)[1].split("\n);", 1)[0]
    definition = f"CREATE TABLE artifacts_new ({artifact_body}\n)"
    names = (
        "met_object_id, title, region, rarity, object_date, image_url, museum_url, "
        "tg_file_id, is_published, is_hidden, draft_title, draft_region, draft_rarity, added_at, updated_at"
    )
    await db.execute("PRAGMA foreign_keys = OFF")
    try:
        async with transaction(db):
            cursor = await db.execute("PRAGMA table_info(artifacts)")
            if any(row["name"] == "revision" for row in await cursor.fetchall()):
                return
            await db.execute(definition)
            await db.execute(f"INSERT INTO artifacts_new ({names}) SELECT {names} FROM artifacts")
            await db.execute("DROP TABLE artifacts")
            await db.execute("ALTER TABLE artifacts_new RENAME TO artifacts")
            cursor = await db.execute("PRAGMA foreign_key_check")
            if await cursor.fetchone() is not None:
                raise RuntimeError("Catalog migration failed foreign key validation")
    finally:
        await db.execute("PRAGMA foreign_keys = ON")


def _lock(db: aiosqlite.Connection) -> asyncio.Lock:
    if db not in _transaction_locks:
        _transaction_locks[db] = asyncio.Lock()
    return _transaction_locks[db]


async def _execute(db: aiosqlite.Connection, sql: str, parameters: tuple = ()):
    if _in_transaction.get() is db:
        return await db.execute(sql, parameters)
    async with _lock(db):
        return await db.execute(sql, parameters)


@asynccontextmanager
async def transaction(db: aiosqlite.Connection):
    """Run several queries as one unit: either all of them are saved or none.

    transaction() cannot be nested: put all the queries into one block.
    """
    if _in_transaction.get():
        raise RuntimeError("transaction() cannot be nested")

    async with _lock(db):
        token = _in_transaction.set(db)
        try:
            # IMMEDIATE takes the write lock at once, so other processes
            # (for example a backup or the seed script) wait for us.
            await db.execute("BEGIN IMMEDIATE")
            yield
            await db.commit()
        except BaseException:
            # aiosqlite can finish a queued BEGIN even if its await was cancelled.
            # Queue the rollback before releasing the connection to another handler.
            await db.rollback()
            raise
        finally:
            _in_transaction.reset(token)


# users


async def get_user(db: aiosqlite.Connection, telegram_id: int) -> aiosqlite.Row | None:
    cursor = await _execute(db, "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,))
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
    await _execute(
        db,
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
    cursor = await _execute(
        db,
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
    cursor = await _execute(
        db,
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
    cursor = await _execute(
        db,
        "SELECT * FROM artifacts WHERE met_object_id = ? AND is_published = 1",
        (met_object_id,),
    )
    return await cursor.fetchone()


async def insert_artifact(
    db: aiosqlite.Connection,
    met_object_id: int,
    title: str,
    region: str | None,
    rarity: str | None,
    object_date: str | None,
    image_url: str,
    museum_url: str,
    is_published: bool,
    now: datetime,
) -> bool:
    """Add an exhibit to the catalog. Return False if this ID is already there (nothing is changed)."""
    _check_aware(now)
    now_text = now.isoformat()
    cursor = await _execute(
        db,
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
    await _execute(
        db,
        "UPDATE artifacts SET tg_file_id = ? WHERE met_object_id = ?",
        (file_id, met_object_id),
    )


# finds


async def add_find(db: aiosqlite.Connection, user_id: int, met_object_id: int, now: datetime) -> bool:
    """Put the exhibit into the player's museum. Return False if it was already there."""
    cursor = await _execute(
        db,
        "INSERT OR IGNORE INTO finds (user_id, met_object_id, found_at) VALUES (?, ?, ?)",
        (user_id, met_object_id, now.isoformat()),
    )
    return cursor.rowcount == 1


async def user_finds(db: aiosqlite.Connection, user_id: int) -> list[aiosqlite.Row]:
    """The player's museum: published exhibits, the oldest find first.

    Hidden exhibits stay in the museum (ФТ-20). Only the published columns are read,
    never the draft_* ones.
    """
    cursor = await _execute(
        db,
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
    await _execute(
        db,
        "INSERT INTO digs (user_id, command, outcome, created_at) VALUES (?, ?, ?, ?)",
        (user_id, command, outcome, now.isoformat()),
    )


# admin


async def sync_admin_credentials(db: aiosqlite.Connection, fingerprint: str) -> None:
    """Revoke sessions on a password change or when first upgrading to this check."""
    async with transaction(db):
        cursor = await _execute(
            db,
            """INSERT INTO admin_credentials (id, fingerprint) VALUES (1, ?)
               ON CONFLICT (id) DO UPDATE SET fingerprint = excluded.fingerprint
               WHERE admin_credentials.fingerprint <> excluded.fingerprint""",
            (fingerprint,),
        )
        if cursor.rowcount:
            await _execute(db, "DELETE FROM admin_sessions")


async def add_login_attempt(db: aiosqlite.Connection, telegram_id: int, success: bool, now: datetime) -> None:
    _check_aware(now)
    await _execute(
        db,
        "INSERT INTO admin_login_attempts (telegram_id, attempted_at, success) VALUES (?, ?, ?)",
        (telegram_id, now.isoformat(), int(success)),
    )


async def last_successful_login(db: aiosqlite.Connection, telegram_id: int) -> str | None:
    """Time of the last correct password, or None if there was none."""
    cursor = await _execute(
        db,
        "SELECT MAX(attempted_at) AS last FROM admin_login_attempts WHERE telegram_id = ? AND success = 1",
        (telegram_id,),
    )
    row = await cursor.fetchone()
    return row["last"]


async def failed_attempts_since(db: aiosqlite.Connection, telegram_id: int, since: datetime) -> list[str]:
    """Times of wrong passwords after `since`, the oldest first."""
    _check_aware(since)
    cursor = await _execute(
        db,
        """
        SELECT attempted_at FROM admin_login_attempts
        WHERE telegram_id = ? AND success = 0 AND attempted_at > ?
        ORDER BY attempted_at
        """,
        (telegram_id, since.isoformat()),
    )
    rows = await cursor.fetchall()
    times = []
    for row in rows:
        times.append(row["attempted_at"])
    return times


async def get_admin_session(db: aiosqlite.Connection, telegram_id: int) -> aiosqlite.Row | None:
    cursor = await _execute(db, "SELECT * FROM admin_sessions WHERE telegram_id = ?", (telegram_id,))
    return await cursor.fetchone()


async def save_admin_session(db: aiosqlite.Connection, telegram_id: int, expires_at: datetime) -> None:
    """Start a session, or extend the one that already exists."""
    _check_aware(expires_at)
    await _execute(
        db,
        """
        INSERT INTO admin_sessions (telegram_id, expires_at) VALUES (?, ?)
        ON CONFLICT (telegram_id) DO UPDATE SET expires_at = excluded.expires_at
        """,
        (telegram_id, expires_at.isoformat()),
    )


async def delete_admin_session(db: aiosqlite.Connection, telegram_id: int) -> None:
    await _execute(db, "DELETE FROM admin_sessions WHERE telegram_id = ?", (telegram_id,))


async def catalog_counters(db: aiosqlite.Connection) -> dict:
    """ФТ-41: how many exhibits there are in total, unpublished, hidden and with a draft."""
    cursor = await _execute(
        db,
        """
        SELECT
            COUNT(*) AS total,
            COALESCE(SUM(is_published = 0), 0) AS unpublished,
            COALESCE(SUM(is_hidden = 1), 0) AS hidden,
            COALESCE(SUM(draft_title IS NOT NULL OR draft_region IS NOT NULL OR draft_rarity IS NOT NULL), 0)
                AS with_draft
        FROM artifacts
        """
    )
    row = await cursor.fetchone()
    return {
        "total": row["total"],
        "unpublished": row["unpublished"],
        "hidden": row["hidden"],
        "with_draft": row["with_draft"],
    }


async def catalog_rows(db: aiosqlite.Connection) -> list[aiosqlite.Row]:
    cursor = await _execute(
        db,
        """SELECT met_object_id, title, region, rarity, is_published, is_hidden,
                  draft_title, draft_region, draft_rarity, image_url
           FROM artifacts ORDER BY met_object_id""",
    )
    return list(await cursor.fetchall())


async def activity_counts(
    db: aiosqlite.Connection, since_players: datetime, since_digs: datetime, now: datetime,
) -> aiosqlite.Row:
    now_text = now.isoformat()
    cursor = await _execute(
        db,
        """SELECT (SELECT COUNT(*) FROM users) AS players_total,
                  (SELECT COUNT(*) FROM users WHERE last_seen_at BETWEEN ? AND ?) AS players_active,
                  (SELECT COUNT(*) FROM digs) AS digs_total,
                  (SELECT COUNT(*) FROM digs WHERE created_at BETWEEN ? AND ?) AS digs_recent""",
        (since_players.isoformat(), now_text, since_digs.isoformat(), now_text),
    )
    return await cursor.fetchone()


async def catalog_artifact(db: aiosqlite.Connection, object_id: int):
    cursor = await _execute(
        db,
        """SELECT a.*, (SELECT COUNT(*) FROM finds WHERE met_object_id = a.met_object_id) AS museum_count
           FROM artifacts AS a WHERE a.met_object_id = ?""",
        (object_id,),
    )
    return await cursor.fetchone()


async def import_artifact(db: aiosqlite.Connection, exhibit, date: str | None, untranslated: bool, now: datetime):
    await _execute(
        db,
        """INSERT INTO artifacts (met_object_id, title, object_date, image_url, museum_url,
                                  department, date_untranslated, added_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (met_object_id) DO NOTHING""",
        (exhibit.id, exhibit.title, date, exhibit.image, exhibit.url, exhibit.department,
         int(untranslated), now.isoformat(), now.isoformat()),
    )
    return await catalog_artifact(db, exhibit.id)


async def update_catalog_artifact(db: aiosqlite.Connection, row, changes: dict, now: datetime) -> bool:
    # Column names come exclusively from the catalog service.
    assignments = ", ".join(f"{field} = ?" for field in changes)
    cursor = await _execute(
        db,
        f"""UPDATE artifacts SET {assignments}, updated_at = ?, revision = revision + 1
            WHERE met_object_id = ? AND revision = ?""",
        (*changes.values(), now.isoformat(), row["met_object_id"], row["revision"]),
    )
    return cursor.rowcount == 1
