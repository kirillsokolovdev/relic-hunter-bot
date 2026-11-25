"""Run the SOW load check on a temporary SQLite database."""

import asyncio
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot import repository, texts  # noqa: E402
from bot.constants import MAX_SHOVELS  # noqa: E402
from bot.services import digging, museum, stats  # noqa: E402
from scripts.seed_db import read_seed, seed_catalog  # noqa: E402

PLAYERS = 1000
DIGS_PER_PLAYER = 100
LIMIT_MS = 100
REGEN_TIME = timedelta(minutes=90)


async def benchmark(db) -> bool:
    now = datetime.now(timezone.utc)
    start = now - (DIGS_PER_PLAYER - 1) * REGEN_TIME
    await seed_catalog(db, read_seed(), start)
    async with repository.transaction(db):
        for user_id in range(1, PLAYERS + 1):
            await repository.upsert_user(db, user_id, None, MAX_SHOVELS, start)

    rng = random.Random(42)
    dug = 0
    elapsed = 0
    for round_number in range(DIGS_PER_PLAYER):
        moment = start + round_number * REGEN_TIME
        command = "dig" if round_number % 2 == 0 else "deep"
        for user_id in range(1, PLAYERS + 1):
            started = perf_counter()
            result = await digging.dig(db, user_id, command, moment, rng)
            elapsed += perf_counter() - started
            dug += int(result.enough_shovels)
    expected_digs = PLAYERS * DIGS_PER_PLAYER
    dig_average = 1000 * elapsed / expected_digs

    started = perf_counter()
    for user_id in range(1, PLAYERS + 1):
        finds = await repository.user_finds(db, user_id)
        museum.build_messages(finds, "relic_hunter_bot")
    museum_average = 1000 * (perf_counter() - started) / PLAYERS

    started = perf_counter()
    for _ in range(100):
        summary = await stats.summary(db, now)
        texts.stats_messages(*summary)
    stats_average = 1000 * (perf_counter() - started) / 100

    counts = summary[0]
    print(f"Players: {counts['players_total']:,} | Logged digs: {counts['digs_total']:,}")
    for name, value in (("Dig", dig_average), ("Museum", museum_average), ("Statistics", stats_average)):
        print(f"{name}: {value:.2f} ms average (limit {LIMIT_MS} ms)")
    return (
        counts["players_total"] == PLAYERS
        and counts["digs_total"] == dug == expected_digs
        and max(dig_average, museum_average, stats_average) <= LIMIT_MS
    )


async def main() -> bool:
    with TemporaryDirectory(prefix="relic-load-") as directory:
        db = await repository.connect(Path(directory) / "load.db")
        try:
            await repository.create_tables(db)
            return await benchmark(db)
        finally:
            await db.close()


if __name__ == "__main__":
    raise SystemExit(0 if asyncio.run(main()) else 1)
