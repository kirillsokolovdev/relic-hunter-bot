"""Create the tables and load the starter catalog: python scripts/seed_db.py

Starter exhibits are added already published (SOW 8.2).
Running the script again is safe: exhibits that are already in the database are not changed,
so the admin's edits are never overwritten.
"""

import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# Let "import bot" work when the script is started as python scripts/seed_db.py
sys.path.insert(0, str(Path(__file__).parent.parent))

from bot import repository  # noqa: E402
from bot.config import get_db_path  # noqa: E402
from bot.paths import ARTIFACTS_SEED_PATH  # noqa: E402


async def main() -> None:
    db_path = get_db_path()
    items = json.loads(ARTIFACTS_SEED_PATH.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)

    db = await repository.connect(db_path)
    try:
        await repository.create_tables(db)
        added = 0
        async with repository.transaction(db):
            for item in items:
                is_new = await repository.insert_artifact(
                    db,
                    met_object_id=item["met_object_id"],
                    title=item["title"],
                    region=item["region"],
                    rarity=item["rarity"],
                    object_date=item["object_date"],
                    image_url=item["image_url"],
                    museum_url=item["museum_url"],
                    is_published=True,
                    now=now,
                )
                if is_new:
                    added = added + 1
    finally:
        await db.close()

    print(f"{db_path}: added {added} of {len(items)} exhibits, {len(items) - added} were already there.")


if __name__ == "__main__":
    asyncio.run(main())
