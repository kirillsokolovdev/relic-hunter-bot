import asyncio
import random
from datetime import datetime, timedelta, timezone

import pytest

from bot import repository
from bot.constants import OUTCOME_CHANCES
from bot.services.digging import dig, pick_artifact, roll_outcome

NOW = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)
USER_ID = 111


class FixedRng:
    """A fake random generator: randint always returns the same number."""

    def __init__(self, value: int):
        self.value = value

    def randint(self, low: int, high: int) -> int:
        return self.value


# Rolls that give a known outcome (see Table №1)
ROLL_COMMON = 1
ROLL_LEGENDARY_ON_DIG = 85  # dig: common 1-60, rare 61-80, legendary 81-85, joke 86-100
ROLL_JOKE_ON_DIG = 100
ROLL_COLLAPSE_ON_DEEP = 100  # deep: ..., joke 56-65, collapse 66-100


async def add_artifact(db, met_object_id, rarity, is_published=1, is_hidden=0):
    await db.execute(
        """
        INSERT INTO artifacts (met_object_id, title, region, rarity, image_url, museum_url,
                               is_published, is_hidden, added_at, updated_at)
        VALUES (?, ?, 'egypt', ?, 'https://example.com/img.jpg', 'https://example.com',
                ?, ?, ?, ?)
        """,
        (met_object_id, f"Экспонат {met_object_id}", rarity, is_published, is_hidden,
         NOW.isoformat(), NOW.isoformat()),
    )


async def add_user(db, shovels=10, last_tick=NOW):
    async with repository.transaction(db):
        await repository.upsert_user(db, USER_ID, "player", 10, NOW)
        await db.execute(
            "UPDATE users SET shovels = ?, last_shovel_tick = ? WHERE telegram_id = ?",
            (shovels, last_tick.isoformat(), USER_ID),
        )


async def count_rows(db, table):
    cursor = await db.execute(f"SELECT COUNT(*) FROM {table}")
    row = await cursor.fetchone()
    return row[0]


# ---------- roll_outcome ----------


def test_chances_add_up_to_100():
    for command, chances in OUTCOME_CHANCES.items():
        total = 0
        for _, chance in chances:
            total += chance
        assert total == 100, command


@pytest.mark.parametrize("command", ["dig", "deep"])
def test_outcome_distribution_matches_table_1(command):
    rng = random.Random(12345)
    rolls = 100_000
    counts = {}
    for _ in range(rolls):
        outcome = roll_outcome(command, rng)
        counts[outcome] = counts.get(outcome, 0) + 1

    for outcome, chance in OUTCOME_CHANCES[command]:
        actual_percent = counts.get(outcome, 0) * 100 / rolls
        assert abs(actual_percent - chance) < 1, (outcome, actual_percent)


def test_dig_never_collapses():
    rng = random.Random(1)
    for _ in range(10_000):
        assert roll_outcome("dig", rng) != "collapse"


# ---------- pick_artifact ----------


async def test_pick_artifact_of_rolled_rarity(db):
    await add_artifact(db, 1, "common")
    await add_artifact(db, 2, "rare")
    artifact = await pick_artifact(db, "rare")
    assert artifact["met_object_id"] == 2


async def test_pick_artifact_falls_back_to_lower_rarity(db):
    await add_artifact(db, 1, "common")
    await add_artifact(db, 2, "rare")
    artifact = await pick_artifact(db, "legendary")
    assert artifact["met_object_id"] == 2


async def test_pick_artifact_falls_back_to_higher_when_nothing_lower(db):
    await add_artifact(db, 3, "legendary")
    artifact = await pick_artifact(db, "common")
    assert artifact["met_object_id"] == 3


async def test_pick_artifact_skips_unpublished_and_hidden(db):
    await add_artifact(db, 1, "common", is_published=0)
    await add_artifact(db, 2, "common", is_hidden=1)
    assert await pick_artifact(db, "common") is None


# ---------- dig ----------


async def test_dig_spends_one_shovel_and_adds_find(db):
    await add_artifact(db, 1, "common")
    await add_user(db)

    result = await dig(db, USER_ID, "dig", NOW, FixedRng(ROLL_COMMON))

    assert result.enough_shovels
    assert result.shovels == 9
    assert result.outcome == "common"
    assert result.artifact["met_object_id"] == 1
    assert not result.is_duplicate
    user = await repository.get_user(db, USER_ID)
    assert user["shovels"] == 9
    assert await count_rows(db, "finds") == 1
    assert await count_rows(db, "digs") == 1


async def test_deep_spends_three_shovels(db):
    await add_artifact(db, 1, "common")
    await add_user(db)
    result = await dig(db, USER_ID, "deep", NOW, FixedRng(ROLL_COMMON))
    assert result.shovels == 7


async def test_duplicate_find_is_not_added_again(db):
    await add_artifact(db, 1, "common")
    await add_user(db)

    first = await dig(db, USER_ID, "dig", NOW, FixedRng(ROLL_COMMON))
    second = await dig(db, USER_ID, "dig", NOW, FixedRng(ROLL_COMMON))

    assert not first.is_duplicate
    assert second.is_duplicate
    assert await count_rows(db, "finds") == 1
    assert await count_rows(db, "digs") == 2


async def test_not_enough_shovels_changes_nothing(db):
    await add_artifact(db, 1, "common")
    await add_user(db, shovels=1, last_tick=NOW - timedelta(minutes=8))

    result = await dig(db, USER_ID, "deep", NOW, FixedRng(ROLL_COMMON))

    assert not result.enough_shovels
    assert result.cost == 3
    assert result.shovels == 1
    assert result.minutes_to_wait == 52
    assert result.outcome is None
    user = await repository.get_user(db, USER_ID)
    assert user["shovels"] == 1
    assert await count_rows(db, "digs") == 0


async def test_regenerated_shovels_are_used(db):
    await add_artifact(db, 1, "common")
    # 0 stored, but 95 minutes passed: 3 shovels, enough for /deep.
    await add_user(db, shovels=0, last_tick=NOW - timedelta(minutes=95))

    result = await dig(db, USER_ID, "deep", NOW, FixedRng(ROLL_COMMON))

    assert result.enough_shovels
    assert result.shovels == 0
    user = await repository.get_user(db, USER_ID)
    # The 5 leftover minutes are kept: the tick moved by 3 × 30 minutes.
    assert user["last_shovel_tick"] == (NOW - timedelta(minutes=5)).isoformat()


async def test_spending_from_full_stock_saves_tick_as_now(db):
    await add_artifact(db, 1, "common")
    await add_user(db, shovels=10, last_tick=NOW - timedelta(hours=7))

    await dig(db, USER_ID, "dig", NOW, FixedRng(ROLL_COMMON))

    user = await repository.get_user(db, USER_ID)
    assert user["shovels"] == 9
    assert user["last_shovel_tick"] == NOW.isoformat()


async def test_joke_is_logged_and_not_added_to_museum(db):
    await add_artifact(db, 1, "common")
    await add_user(db)

    result = await dig(db, USER_ID, "dig", NOW, FixedRng(ROLL_JOKE_ON_DIG))

    assert result.outcome == "joke"
    assert result.artifact is None
    assert result.shovels == 9
    assert await count_rows(db, "finds") == 0
    cursor = await db.execute("SELECT outcome FROM digs")
    assert (await cursor.fetchone())["outcome"] == "joke"


async def test_collapse_spends_shovels_and_gives_nothing(db):
    await add_artifact(db, 1, "common")
    await add_user(db)

    result = await dig(db, USER_ID, "deep", NOW, FixedRng(ROLL_COLLAPSE_ON_DEEP))

    assert result.outcome == "collapse"
    assert result.artifact is None
    assert result.shovels == 7
    assert await count_rows(db, "finds") == 0


async def test_fallback_logs_the_rarity_actually_given(db):
    await add_artifact(db, 1, "common")
    await add_user(db)

    result = await dig(db, USER_ID, "dig", NOW, FixedRng(ROLL_LEGENDARY_ON_DIG))

    assert result.outcome == "common"
    cursor = await db.execute("SELECT outcome FROM digs")
    assert (await cursor.fetchone())["outcome"] == "common"


async def test_empty_catalog_gives_a_joke(db):
    await add_user(db)
    result = await dig(db, USER_ID, "dig", NOW, FixedRng(ROLL_COMMON))
    assert result.outcome == "joke"
    assert result.artifact is None


async def test_two_quick_digs_cannot_spend_the_same_shovel(db):
    await add_artifact(db, 1, "common")
    await add_user(db, shovels=1)

    results = await asyncio.gather(
        dig(db, USER_ID, "dig", NOW, FixedRng(ROLL_COMMON)),
        dig(db, USER_ID, "dig", NOW, FixedRng(ROLL_COMMON)),
    )

    successes = 0
    for result in results:
        if result.enough_shovels:
            successes += 1
    assert successes == 1
    user = await repository.get_user(db, USER_ID)
    assert user["shovels"] == 0


async def test_unlimited_dig_works_with_no_shovels_and_changes_nothing(db):
    await add_artifact(db, 1, "common")
    await add_user(db, shovels=0)
    user_before = tuple(await repository.get_user(db, USER_ID))

    result = await dig(db, USER_ID, "dig", NOW, FixedRng(ROLL_COMMON), unlimited=True)

    assert result.enough_shovels
    assert result.outcome == "common"
    assert result.shovels == 0
    assert tuple(await repository.get_user(db, USER_ID)) == user_before
    assert await count_rows(db, "finds") == 1
    assert await count_rows(db, "digs") == 1


async def test_unlimited_deep_works_with_one_shovel(db):
    await add_artifact(db, 1, "common")
    await add_user(db, shovels=1)

    result = await dig(db, USER_ID, "deep", NOW, FixedRng(ROLL_COMMON), unlimited=True)

    assert result.enough_shovels
    assert result.shovels == 1
    user = await repository.get_user(db, USER_ID)
    assert user["shovels"] == 1


async def test_not_unlimited_still_blocks_with_no_shovels(db):
    await add_user(db, shovels=0)
    result = await dig(db, USER_ID, "dig", NOW, FixedRng(ROLL_COMMON), unlimited=False)
    assert not result.enough_shovels


async def test_unknown_user_raises(db):
    with pytest.raises(ValueError):
        await dig(db, 999, "dig", NOW, FixedRng(ROLL_COMMON))


# ---------- users ----------


async def test_upsert_user_keeps_shovels_and_updates_username(db):
    await add_user(db, shovels=4)
    later = NOW + timedelta(hours=1)

    async with repository.transaction(db):
        await repository.upsert_user(db, USER_ID, "new_name", 10, later)

    user = await repository.get_user(db, USER_ID)
    assert user["shovels"] == 4
    assert user["username"] == "new_name"
    assert user["last_seen_at"] == later.isoformat()
    assert user["created_at"] == NOW.isoformat()


# ---------- bad input ----------


def test_roll_outcome_fails_when_chances_are_below_100(monkeypatch):
    monkeypatch.setitem(OUTCOME_CHANCES, "dig", [("common", 50), ("joke", 45)])
    with pytest.raises(ValueError):
        roll_outcome("dig", FixedRng(100))


async def test_dig_rejects_time_without_timezone(db):
    await add_user(db)
    with pytest.raises(ValueError):
        await dig(db, USER_ID, "dig", datetime(2026, 11, 8, 12, 0))
