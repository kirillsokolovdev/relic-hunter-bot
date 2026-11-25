"""Create the tables and load the starter catalog: python scripts/seed_db.py

Starter exhibits are added already published (SOW 8.2).
Running the script again is safe: exhibits that are already in the database are not changed,
so the admin's edits are never overwritten.
"""

import argparse
import asyncio
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import aiohttp

# Let "import bot" work when the script is started as python scripts/seed_db.py
sys.path.insert(0, str(Path(__file__).parent.parent))

from bot import repository  # noqa: E402
from bot.config import get_db_path  # noqa: E402
from bot.constants import REGION_LABELS  # noqa: E402
from bot.paths import ARTIFACTS_SEED_PATH, SEED_PHOTOS_DIR, artifact_images_dir  # noqa: E402
from bot.services import artifact_images  # noqa: E402


def read_seed() -> list[dict]:
    items = json.loads(ARTIFACTS_SEED_PATH.read_text(encoding="utf-8"))
    expected = {
        (region, rarity): count
        for region in REGION_LABELS
        for rarity, count in (("common", 9), ("rare", 4), ("legendary", 2))
    }
    actual = Counter((item["region"], item["rarity"]) for item in items)
    if actual != expected or len({item["met_object_id"] for item in items}) != len(items):
        raise ValueError("Starter catalog must have 60 unique exhibits, with 9/4/2 rarities per region")
    return items


async def seed_catalog(db, items, now) -> int:
    added = 0
    async with repository.transaction(db):
        for item in items:
            if await repository.insert_artifact(db, **item, is_published=True, now=now):
                added += 1
    return added


def install_seed_photos(items, images_dir: Path) -> None:
    for item in items:
        object_id = item["met_object_id"]
        source = artifact_images.photo_path(SEED_PHOTOS_DIR, object_id)
        destination = artifact_images.photo_path(images_dir, object_id)
        if not destination.is_file():
            artifact_images.install_photo(destination, source.read_bytes())


async def backfill_photos(db, images_dir: Path) -> list[int]:
    failed = []
    for row in await repository.catalog_rows(db):
        object_id = row["met_object_id"]
        destination = artifact_images.photo_path(images_dir, object_id)
        try:
            await artifact_images.fetch_photo(row["image_url"], destination)
        except (aiohttp.ClientError, TimeoutError, OSError, ValueError) as error:
            print(f"Could not store photo for {object_id}: {type(error).__name__}", file=sys.stderr)
            failed.append(object_id)
    return failed


async def main(backfill_media: bool) -> None:
    db_path = get_db_path()
    items = read_seed()
    images_dir = artifact_images_dir(db_path)
    install_seed_photos(items, images_dir)
    db = await repository.connect(db_path)
    try:
        await repository.create_tables(db)
        added = await seed_catalog(db, items, datetime.now(timezone.utc))
        print(f"{db_path}: added {added} of {len(items)} exhibits, {len(items) - added} were already there.")
        if backfill_media and await backfill_photos(db, images_dir):
            raise SystemExit("Some photos could not be saved. Run --backfill-media again to retry them.")
    finally:
        await db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed the published starter catalog and install its photos.")
    parser.add_argument("--backfill-media", action="store_true", help="fetch missing photos for existing Met imports")
    asyncio.run(main(parser.parse_args().backfill_media))
