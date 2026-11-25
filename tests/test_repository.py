import asyncio
import sqlite3
import threading
from datetime import datetime, timezone

import pytest

from bot import repository

NOW = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)

ALL_TABLES = {"users", "artifacts", "finds", "digs", "admin_sessions", "admin_credentials", "admin_login_attempts"}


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


async def test_failed_commit_rolls_back_and_allows_next_transaction(db, tmp_path):
    await db.execute("PRAGMA busy_timeout = 0")
    reader = sqlite3.connect(tmp_path / "test.db")
    try:
        reader.execute("BEGIN")
        reader.execute("SELECT * FROM users").fetchall()
        with pytest.raises(sqlite3.OperationalError, match="database is locked"):
            async with repository.transaction(db):
                await repository.upsert_user(db, 1, "rolled back", 10, NOW)
    finally:
        reader.close()

    assert await repository.get_user(db, 1) is None
    async with repository.transaction(db):
        await repository.upsert_user(db, 2, "committed", 10, NOW)
    assert await repository.get_user(db, 2) is not None


async def test_cancelled_begin_allows_next_transaction(db):
    loop = asyncio.get_running_loop()
    began = asyncio.Event()
    release = threading.Event()

    def trace(statement):
        if statement == "BEGIN IMMEDIATE":
            loop.call_soon_threadsafe(began.set)
            release.wait(timeout=5)

    async def interrupted_transaction():
        async with repository.transaction(db):
            pytest.fail("The cancelled transaction entered its body")

    await db.set_trace_callback(trace)
    task = asyncio.create_task(interrupted_transaction())
    try:
        await asyncio.wait_for(began.wait(), timeout=2)
    finally:
        task.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        await db.set_trace_callback(None)

    async with repository.transaction(db):
        await repository.upsert_user(db, 1, "committed", 10, NOW)
    assert await repository.get_user(db, 1) is not None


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


# ---------- catalog_counters ----------


async def add_test_artifact(db, met_object_id, is_published):
    await repository.insert_artifact(
        db, met_object_id, "Title", "egypt", "common", None,
        "https://example.com/a.jpg", "https://example.com/a", is_published, NOW,
    )


async def test_catalog_counters_empty_catalog(db):
    counters = await repository.catalog_counters(db)
    assert counters == {"total": 0, "unpublished": 0, "hidden": 0, "with_draft": 0}


async def test_catalog_counters(db):
    await add_test_artifact(db, 1, True)
    await add_test_artifact(db, 2, False)
    await add_test_artifact(db, 3, True)
    await add_test_artifact(db, 4, True)
    await db.execute("UPDATE artifacts SET is_hidden = 1 WHERE met_object_id = 3")
    await db.execute("UPDATE artifacts SET draft_rarity = 'rare' WHERE met_object_id = 4")

    counters = await repository.catalog_counters(db)
    assert counters == {"total": 4, "unpublished": 1, "hidden": 1, "with_draft": 1}
