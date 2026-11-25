import codecs
import csv
import io
from datetime import datetime, timedelta, timezone

from bot import repository, texts
from bot.services import catalog, stats

NOW = datetime(2026, 11, 24, 21, tzinfo=timezone.utc)


async def add_exhibit(db, object_id, title, region=None, rarity=None, published=True):
    await repository.insert_artifact(
        db, object_id, title, region, rarity, None, "https://example.org/p.jpg",
        "https://example.org", published, NOW,
    )


async def test_catalog_export_uses_moscow_day_csv_quoting_and_effective_values(db):
    await add_exhibit(db, 1, 'Чаша; "рыбы"\nс лотосами', "egypt", "rare")
    await catalog.change(db, 1, 0, "title", "Черновик", NOW)
    await catalog.change(db, 1, 1, "hide", "", NOW)
    await add_exhibit(db, 2, "Зеркало", "egypt", "common")
    await add_exhibit(db, 3, "Амфора", "greece", "common")
    await add_exhibit(db, 4, "Статуэтка", published=False)
    await catalog.change(db, 4, 0, "region", "egypt", NOW)
    await catalog.change(db, 4, 1, "rarity", "legendary", NOW)
    await add_exhibit(db, 5, "Без региона", published=False)
    await add_exhibit(db, 6, "амулет", "egypt", "common")

    filename, data, counters = await catalog.export_csv(db, NOW)

    assert filename == "catalog_2026-11-25.csv"
    assert data.startswith(codecs.BOM_UTF8)
    assert list(csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=";")) == [
        list(catalog.CSV_COLUMNS),
        ["6", "амулет", "Египет", "Common", "1", "0", "0"],
        ["2", "Зеркало", "Египет", "Common", "1", "0", "0"],
        ["1", 'Чаша; "рыбы"\nс лотосами', "Египет", "Rare", "1", "1", "1"],
        ["4", "Статуэтка", "Египет", "Legendary", "0", "0", "0"],
        ["3", "Амфора", "Греция", "Common", "1", "0", "0"],
        ["5", "Без региона", "", "", "0", "0", "0"],
    ]
    assert counters == {"total": 6, "unpublished": 2, "hidden": 1, "with_draft": 1}


async def test_catalog_export_writes_formula_like_titles_as_text(db):
    titles = ("=1+1", "+2", "-3", "@4", "  =5", "\t6", "\r7", "\n8", "＝9", "Чаша")
    for object_id, title in enumerate(titles, start=1):
        await add_exhibit(db, object_id, title, "egypt", "rare")

    _, data, _ = await catalog.export_csv(db, NOW)

    rows = csv.DictReader(io.StringIO(data.decode("utf-8-sig")), delimiter=";")
    actual = {int(row["met_object_id"]): row["title"] for row in rows}
    expected = ["'" + title for title in titles[:-1]] + ["Чаша"]
    assert actual == dict(enumerate(expected, start=1))
    assert (await repository.catalog_artifact(db, 1))["title"] == "=1+1"


async def test_stats_counts_inclusive_windows_and_published_regions(db):
    week_start = NOW - timedelta(days=7)
    day_start = NOW - timedelta(days=1)
    microsecond = timedelta(microseconds=1)
    for user_id, last_seen_at in enumerate((week_start - microsecond, week_start, NOW), start=1):
        await repository.upsert_user(db, user_id, None, 10, last_seen_at)
    for moment in (day_start - microsecond, day_start, NOW):
        await repository.log_dig(db, 1, "dig", "joke", moment)

    await add_exhibit(db, 10, "Чаша", "egypt", "rare")
    await catalog.change(db, 10, 0, "region", "greece", NOW)
    await catalog.change(db, 10, 1, "hide", "", NOW)
    await add_exhibit(db, 9, "Сосуд", "rome", published=False)
    await add_exhibit(db, 7, "Без региона", published=False)

    counts, regions, unpublished, hidden, drafts = await stats.summary(db, NOW)

    assert counts == {"players_total": 3, "players_active": 2, "digs_total": 3, "digs_recent": 2}
    assert regions == {"egypt": 1, "greece": 0, "rome": 1, "mesopotamia": 0}
    assert unpublished == [7, 9]
    assert hidden == drafts == [10]


async def test_empty_reports_and_long_id_lists(db):
    _, data, counters = await catalog.export_csv(db, NOW)
    assert data.decode("utf-8-sig").splitlines() == [";".join(catalog.CSV_COLUMNS)]
    assert set(counters.values()) == {0}
    counts, regions, unpublished, hidden, drafts = await stats.summary(db, NOW)
    assert set(counts.values()) == set(regions.values()) == {0}
    assert unpublished == hidden == drafts == []

    ids = list(range(10000, 11500))
    pages = texts.stats_messages(counts, regions, ids, hidden, drafts)
    assert all(0 < len(page) <= 4000 for page in pages)
    reported_ids = [
        int(value)
        for page in pages
        for line in page.splitlines()
        if line.startswith("Неопубликованные: ")
        for value in line.split(": ", 1)[1].split(", ")
    ]
    assert reported_ids == ids
