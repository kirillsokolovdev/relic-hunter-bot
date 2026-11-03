import sqlite3

import pytest

from bot import repository

ALL_TABLES = {"users", "artifacts", "finds", "digs", "admin_sessions", "admin_login_attempts"}


async def test_all_tables_are_created(db):
    cursor = await db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    rows = await cursor.fetchall()
    names = {row["name"] for row in rows}
    assert ALL_TABLES <= names


async def test_create_tables_twice_does_not_fail(db):
    await repository.create_tables(db)


async def test_find_for_unknown_user_is_rejected(db):
    with pytest.raises(sqlite3.IntegrityError):
        await db.execute(
            "INSERT INTO finds (user_id, met_object_id, found_at) VALUES (1, 1, '2026-11-02T00:00:00+00:00')"
        )
