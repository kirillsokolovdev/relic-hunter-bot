"""Statistics for the private admin menu (ФТ-40)."""

from datetime import timedelta, timezone

from bot import repository
from bot.constants import REGION_LABELS
from bot.services.catalog import has_draft, report_values


async def summary(db, now):
    now = now.astimezone(timezone.utc)
    async with repository.transaction(db):
        counts = await repository.activity_counts(db, now - timedelta(days=7), now - timedelta(days=1), now)
        rows = await repository.catalog_rows(db)

    regions = dict.fromkeys(REGION_LABELS, 0)
    unpublished = []
    hidden = []
    drafts = []
    for row in rows:
        object_id = row["met_object_id"]
        _, region, _ = report_values(row)
        if region is not None:
            regions[region] += 1
        if not row["is_published"]:
            unpublished.append(object_id)
        if row["is_hidden"]:
            hidden.append(object_id)
        if has_draft(row):
            drafts.append(object_id)
    return dict(counts), regions, unpublished, hidden, drafts
