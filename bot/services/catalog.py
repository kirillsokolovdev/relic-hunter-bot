"""Admin catalog operations, independent of Telegram."""

import csv
import io
import logging

import aiohttp

from bot import repository
from bot.constants import MOSCOW_TZ, RARITY_LABELS, REGION_LABELS
from bot.services import artifact_images, dates, met_api

FIELDS = ("title", "region", "rarity")
DEPARTMENTS = {"Egyptian Art", "Greek and Roman Art", "Ancient West Asian Art"}
CSV_COLUMNS = ("met_object_id", "title", "region", "rarity", "is_published", "is_hidden", "has_draft")
REGION_ORDER = {region: index for index, region in enumerate(REGION_LABELS)}
RARITY_ORDER = {rarity: index for index, rarity in enumerate(RARITY_LABELS)}


async def open_exhibit(db, images_dir, object_id, now):
    row = await repository.catalog_artifact(db, object_id)
    if row is not None:
        return row
    exhibit = await met_api.fetch_object(object_id)
    if isinstance(exhibit, str):
        return exhibit
    try:
        await artifact_images.fetch_photo(exhibit.image, artifact_images.photo_path(images_dir, object_id))
    except (aiohttp.ClientError, TimeoutError, OSError, ValueError) as error:
        logging.warning("Could not store Met photo %s: %s", object_id, type(error).__name__)
        return "unavailable"
    translated = dates.translate_date(exhibit.date)
    return await repository.import_artifact(
        db, exhibit, translated or exhibit.date or None, bool(exhibit.date and not translated), now
    )


def current(row, field):
    draft = row[f"draft_{field}"]
    return row[field] if draft is None else draft


def has_draft(row):
    return any(row[f"draft_{field}"] is not None for field in FIELDS)


def report_values(row):
    return tuple(row[field] if row["is_published"] else current(row, field) for field in FIELDS)


def _csv_sort_key(record):
    object_id, title, region, rarity, *_ = record
    return (
        REGION_ORDER.get(region, len(REGION_ORDER)),
        RARITY_ORDER.get(rarity, len(RARITY_ORDER)),
        title.casefold(),
        object_id,
    )


async def export_csv(db, now):
    rows = await repository.catalog_rows(db)
    records = [
        (row["met_object_id"], *report_values(row), row["is_published"], row["is_hidden"], int(has_draft(row)))
        for row in rows
    ]
    records.sort(key=_csv_sort_key)
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(CSV_COLUMNS)
    counters = {"total": len(records), "unpublished": 0, "hidden": 0, "with_draft": 0}
    for object_id, title, region, rarity, published, hidden, draft in records:
        region_name = REGION_LABELS[region].split(" ", 1)[1] if region is not None else ""
        # CSV quoting preserves separators but does not force a spreadsheet to read text.
        if title.startswith(("\t", "\r", "\n")) or title.lstrip().startswith(
            ("=", "+", "-", "@", "＝", "＋", "－", "＠")
        ):
            title = "'" + title
        writer.writerow((object_id, title, region_name, RARITY_LABELS.get(rarity, ""), published, hidden, draft))
        counters["unpublished"] += 1 - published
        counters["hidden"] += hidden
        counters["with_draft"] += draft
    day = now.astimezone(MOSCOW_TZ).date().isoformat()
    return f"catalog_{day}.csv", output.getvalue().encode("utf-8-sig"), counters


async def change(db, object_id, revision, action, value, now):
    row = await repository.catalog_artifact(db, object_id)
    if row is None:
        return None, "missing"
    if row["revision"] != revision:
        return row, "stale"

    published = row["is_published"]
    if action in FIELDS:
        valid = {
            "region": value in REGION_LABELS,
            "rarity": value in RARITY_LABELS,
            "title": isinstance(value, str) and 1 <= len(value.strip()) <= 100,
        }
        if not valid[action]:
            return row, "invalid"
        if action == "title":
            value = value.strip()
        if published:
            changes = {f"draft_{action}": None if value == row[action] else value}
        else:
            changes = {action: value}
    elif action == "publish":
        if current(row, "region") is None or current(row, "rarity") is None:
            return row, "incomplete"
        changes = {field: current(row, field) for field in FIELDS}
        changes.update({f"draft_{field}": None for field in FIELDS})
        changes["is_published"] = 1
    elif action == "reset" and published:
        changes = {f"draft_{field}": None for field in FIELDS}
    elif action in {"hide", "restore"} and published:
        changes = {"is_hidden": int(action == "hide")}
    else:
        return row, "invalid"

    if all(row[field] == value for field, value in changes.items()):
        return row, "ok"
    saved = await repository.update_catalog_artifact(db, row, changes, now)
    return await repository.catalog_artifact(db, object_id), "ok" if saved else "stale"
