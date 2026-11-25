import asyncio
from contextvars import Context
from datetime import datetime, timezone
from unittest.mock import MagicMock

import aiohttp
import pytest

from bot import keyboards, repository, texts
from bot.callbacks import CardAction
from bot.services import artifact_images, catalog, dates, met_api

NOW = datetime(2026, 11, 24, tzinfo=timezone.utc)
EXHIBIT = met_api.Exhibit(7, "Vase <A>", "Dynasty 18", "https://example.org/img", "https://example.org/7", "Asian Art")


@pytest.mark.parametrize(("source", "expected"), [
    ("ca. 1550–1300 B.C.", "ок. 1550–1300 гг. до н. э."),
    ("604–562 B.C.", "604–562 гг. до н. э."),
    ("ca. 600 B.C.", "ок. 600 г. до н. э."),
    ("A.D. 14–68", "14–68 гг. н. э."),
    ("4th century B.C.", "IV в. до н. э."),
    ("2nd–1st century B.C.", "II–I вв. до н. э."),
    ("2nd century A.D.", "II в. н. э."),
    ("late 4th century B.C.", "конец IV в. до н. э."),
    ("early 1st century A.D.", "начало I в. н. э."),
    ("mid-5th century B.C.", "середина V в. до н. э."),
    ("2nd millennium B.C.", "II тыс. до н. э."),
    ("Dynasty 18", None),
])
def test_translate_date(source, expected):
    assert dates.translate_date(source) == expected


@pytest.mark.parametrize(("status", "overrides", "expected"), [
    (200, {}, "ok"),
    (404, {}, "missing"),
    (200, {"primaryImageSmall": ""}, "no_photo"),
    (200, {"isPublicDomain": False}, "not_public"),
    (500, {}, "unavailable"),
    (200, {"objectID": 99}, "unavailable"),
    (200, None, "unavailable"),
])
async def test_met_lookup(monkeypatch, status, overrides, expected):
    response = MagicMock(status=status)
    if status == 500:
        response.raise_for_status.side_effect = aiohttp.ClientConnectionError()
    if overrides is not None:
        async def read_json():
            return {
                "objectID": 7, "title": EXHIBIT.title, "objectDate": EXHIBIT.date,
                "primaryImageSmall": EXHIBIT.image, "objectURL": EXHIBIT.url,
                "department": EXHIBIT.department, "isPublicDomain": True,
                **overrides,
            }
        response.json = read_json

    request = MagicMock()
    request.__aenter__.return_value = response
    if overrides is None:
        request.__aenter__.side_effect = TimeoutError()
    session = MagicMock()
    session.__aenter__.return_value.get = MagicMock(return_value=request)
    factory = MagicMock(return_value=session)
    monkeypatch.setattr(met_api.aiohttp, "ClientSession", factory)
    result = await met_api.fetch_object(7)
    assert result == (EXHIBIT if expected == "ok" else expected)
    assert factory.call_args.kwargs["timeout"].total == 10


async def test_import_is_idempotent_and_existing_rows_skip_api(db, monkeypatch, tmp_path):
    calls = []
    ready = asyncio.Event()

    async def fetch(object_id):
        calls.append(object_id)
        if len(calls) == 2:
            ready.set()
        await asyncio.wait_for(ready.wait(), timeout=1)
        return EXHIBIT

    monkeypatch.setattr(met_api, "fetch_object", fetch)
    photo_calls = []

    async def fetch_photo(url, destination):
        photo_calls.append((url, destination))

    monkeypatch.setattr(artifact_images, "fetch_photo", fetch_photo)
    first, second = await asyncio.gather(
        catalog.open_exhibit(db, tmp_path, 7, NOW), catalog.open_exhibit(db, tmp_path, 7, NOW)
    )
    assert dict(first) == dict(second)
    assert first["region"] is None and first["rarity"] is None
    assert not first["is_published"]
    assert first["object_date"] == EXHIBIT.date and first["date_untranslated"]
    assert dict(await catalog.open_exhibit(db, tmp_path, 7, NOW)) == dict(first)
    assert calls == [7, 7]
    assert photo_calls == [(EXHIBIT.image, tmp_path / "7.jpg")] * 2


async def test_failed_photo_download_keeps_new_import_retryable(db, monkeypatch, tmp_path):
    async def fetch_object(_object_id):
        return EXHIBIT

    async def fail(_url, _destination):
        raise TimeoutError()

    monkeypatch.setattr(met_api, "fetch_object", fetch_object)
    monkeypatch.setattr(artifact_images, "fetch_photo", fail)
    assert await catalog.open_exhibit(db, tmp_path, 7, NOW) == "unavailable"
    assert await repository.catalog_artifact(db, 7) is None

    async def store(_url, destination):
        destination.touch()

    monkeypatch.setattr(artifact_images, "fetch_photo", store)
    row = await catalog.open_exhibit(db, tmp_path, 7, NOW)
    assert row["met_object_id"] == 7
    assert (tmp_path / "7.jpg").is_file()


async def test_catalog_draft_lifecycle(db):
    row = await repository.import_artifact(db, EXHIBIT, EXHIBIT.date, True, NOW)

    async def change(action, value=""):
        nonlocal row
        row, result = await catalog.change(db, 7, row["revision"], action, value, NOW)
        return result

    assert "Отдел музея: Asian Art" in texts.admin_card_caption(row)
    assert "Vase &lt;A&gt;" in texts.admin_card_caption(row)
    assert await change("publish") == "incomplete"
    assert await change("hide") == "invalid"
    assert await change("region", "egypt") == "ok"
    assert await change("rarity", "rare") == "ok"
    assert await change("publish") == "ok"
    await repository.upsert_user(db, 1, None, 10, NOW)
    await repository.add_find(db, 1, 7, NOW)

    old_revision = row["revision"]
    assert await change("title", "  Новое название  ") == "ok"
    assert "ЕСТЬ НЕОПУБЛИКОВАННЫЕ ИЗМЕНЕНИЯ" in texts.admin_card_caption(row)
    assert "(у игроков: Vase &lt;A&gt;)" in texts.admin_card_caption(row)
    assert "Есть в музеях игроков: 1" in texts.admin_card_caption(row)
    assert await change("region", "greece") == "ok"
    assert (await repository.user_finds(db, 1))[0]["title"] == EXHIBIT.title
    _, result = await catalog.change(db, 7, old_revision, "publish", "", NOW)
    assert result == "stale"
    assert await change("title", EXHIBIT.title) == "ok"
    assert row["draft_title"] is None
    assert await change("hide") == "ok"
    assert "СКРЫТ" in texts.admin_card_caption(row)
    assert row["draft_region"] == "greece"
    assert await repository.random_artifact_by_rarity(db, "rare") is None
    assert (await repository.user_finds(db, 1))[0]["region"] == "egypt"
    assert await change("restore") == "ok"
    assert await change("reset") == "ok"
    assert not catalog.has_draft(row)
    assert await change("region", "greece") == "ok"
    assert await change("publish") == "ok"
    assert (await repository.user_finds(db, 1))[0]["region"] == "greece"
    assert (await repository.random_artifact_by_rarity(db, "rare"))["region"] == "greece"

    longest = dict(row, met_object_id=2**63 - 1, revision=2**63 - 1)
    for buttons in keyboards.admin_card_keyboard(longest, "region").inline_keyboard:
        for button in buttons:
            assert len(button.callback_data.encode()) <= 64
            assert CardAction.unpack(button.callback_data).object_id == 2**63 - 1


async def test_migration_preserves_existing_data(tmp_path):
    db = await repository.connect(tmp_path / "old.db")
    try:
        schema = repository.SCHEMA_PATH.read_text()
        start = schema.index("    updated_at    TEXT")
        end = schema.index("\n);", start)
        legacy = schema[:start] + "    updated_at    TEXT    NOT NULL" + schema[end:]
        legacy = legacy.replace("region        TEXT    CHECK", "region        TEXT    NOT NULL CHECK", 1)
        legacy = legacy.replace("rarity        TEXT    CHECK", "rarity        TEXT    NOT NULL CHECK", 1)
        await db.executescript(legacy)
        await repository.insert_artifact(db, 1, "Vase", "egypt", "rare", None, EXHIBIT.image, EXHIBIT.url, True, NOW)
        await repository.set_tg_file_id(db, 1, "existing")
        await repository.upsert_user(db, 2, None, 10, NOW)
        await repository.add_find(db, 2, 1, NOW)
        await repository.save_admin_session(db, 3, NOW)
        await repository.create_tables(db)
        await repository.create_tables(db)
        assert (await repository.catalog_artifact(db, 1))["tg_file_id"] == "existing"
        assert (await repository.user_finds(db, 2))[0]["met_object_id"] == 1
        assert await repository.get_admin_session(db, 3) is not None
        assert await (await db.execute("PRAGMA foreign_key_check")).fetchall() == []
        assert "idx_finds_met_object_id" in {row["name"] for row in await (await db.execute("PRAGMA index_list(finds)")).fetchall()}
        assert (await repository.import_artifact(db, EXHIBIT, None, False, NOW))["region"] is None
    finally:
        await db.close()


async def test_rollback_preserves_concurrent_registration(db):
    started = asyncio.Event()

    async def register():
        started.set()
        await repository.upsert_user(db, 1, "player", 10, NOW)

    with pytest.raises(RuntimeError, match="abort"):
        async with repository.transaction(db):
            register_task = asyncio.create_task(register(), context=Context())
            await started.wait()
            assert not register_task.done()
            raise RuntimeError("abort")
    await register_task
    assert (await repository.get_user(db, 1))["username"] == "player"
