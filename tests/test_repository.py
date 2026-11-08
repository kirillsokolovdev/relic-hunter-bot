import asyncio
import sqlite3
from datetime import datetime, timezone

import pytest

from bot import repository

NOW = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)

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


async def test_write_outside_transaction_does_not_break_the_next_one(db):
    await repository.upsert_user(db, 1, "player", 10, NOW)
    async with repository.transaction(db):
        await repository.upsert_user(db, 2, "other", 10, NOW)
    assert await repository.get_user(db, 2) is not None


async def test_nested_transaction_fails_instead_of_hanging(db):
    async def nested():
        async with repository.transaction(db):
            async with repository.transaction(db):
                pass

    with pytest.raises(RuntimeError):
        await asyncio.wait_for(nested(), timeout=1)


async def test_failed_transaction_is_rolled_back(db):
    with pytest.raises(ZeroDivisionError):
        async with repository.transaction(db):
            await repository.upsert_user(db, 1, "player", 10, NOW)
            1 / 0
    assert await repository.get_user(db, 1) is None


async def test_update_shovels_saves_when_row_is_unchanged(db):
    await repository.upsert_user(db, 1, "player", 10, NOW)
    saved = await repository.update_shovels(db, 1, 10, NOW.isoformat(), 9, NOW)
    assert saved is True
    user = await repository.get_user(db, 1)
    assert user["shovels"] == 9


async def test_update_shovels_refuses_when_row_has_changed(db):
    await repository.upsert_user(db, 1, "player", 10, NOW)
    saved = await repository.update_shovels(db, 1, 7, NOW.isoformat(), 6, NOW)
    assert saved is False
    user = await repository.get_user(db, 1)
    assert user["shovels"] == 10


async def test_upsert_user_rejects_time_without_timezone(db):
    with pytest.raises(ValueError):
        await repository.upsert_user(db, 1, "player", 10, datetime(2026, 11, 8, 12, 0))
