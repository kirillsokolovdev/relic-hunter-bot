from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.methods import SendPhoto
from aiogram.types import FSInputFile

from bot import media, repository
from bot.config import Config
from bot.handlers import player
from bot.services import digging

NOW = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)


class FakePhotoSize:
    def __init__(self, file_id):
        self.file_id = file_id


class FakeSentMessage:
    def __init__(self, file_id):
        # Telegram returns several sizes; the last one is the largest.
        self.photo = [FakePhotoSize("small"), FakePhotoSize(file_id)]


class FakeChat:
    def __init__(self, chat_type):
        self.type = chat_type


class FakeMessage:
    """Records what the bot sends instead of calling Telegram."""

    def __init__(self, chat_type="private", fail_photo=False):
        self.chat = FakeChat(chat_type)
        self.fail_photo = fail_photo
        self.calls = []

    async def answer_photo(self, photo, caption):
        return self._photo("answer_photo", photo, caption)

    async def reply_photo(self, photo, caption):
        return self._photo("reply_photo", photo, caption)

    async def answer(self, text):
        self.calls.append(("answer", text))

    async def reply(self, text):
        self.calls.append(("reply", text))

    def _photo(self, method, photo, caption):
        self.calls.append((method, photo, caption))
        if self.fail_photo:
            raise TelegramBadRequest(method=SendPhoto(chat_id=1, photo="x"), message="wrong file")
        return FakeSentMessage("new_file_id")


@pytest.fixture(autouse=True)
def clear_memory_cache():
    media._file_ids.clear()


async def add_artifact(db):
    await repository.insert_artifact(
        db, 1, "Скарабей", "egypt", "common", None,
        "https://example.com/img.jpg", "https://example.com", True, NOW,
    )


async def get_artifact(db):
    cursor = await db.execute("SELECT * FROM artifacts WHERE met_object_id = 1")
    return await cursor.fetchone()


@pytest.fixture
def images_dir(tmp_path):
    (tmp_path / "1.jpg").touch()
    return tmp_path


async def test_first_artifact_send_uses_local_photo_and_saves_file_id(db, images_dir):
    await add_artifact(db)
    message = FakeMessage()

    await media.send_artifact_photo(message, db, images_dir, await get_artifact(db), "caption")

    [(method, upload, caption)] = message.calls
    assert method == "answer_photo" and caption == "caption"
    assert isinstance(upload, FSInputFile) and upload.path == images_dir / "1.jpg"
    artifact = await get_artifact(db)
    assert artifact["tg_file_id"] == "new_file_id"


async def test_artifact_send_uses_bundled_photo_when_database_copy_is_missing(db, tmp_path, monkeypatch):
    await add_artifact(db)
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    photo = bundled / "1.jpg"
    photo.touch()
    monkeypatch.setattr(media, "SEED_PHOTOS_DIR", bundled)
    message = FakeMessage()

    assert await media.send_artifact_photo(message, db, tmp_path / "db.media", await get_artifact(db), "caption")

    [(method, upload, caption)] = message.calls
    assert method == "answer_photo" and caption == "caption"
    assert isinstance(upload, FSInputFile) and upload.path == photo


async def test_saving_file_id_does_not_change_updated_at(db, images_dir):
    await add_artifact(db)
    before = (await get_artifact(db))["updated_at"]
    await media.send_artifact_photo(FakeMessage(), db, images_dir, await get_artifact(db), "caption")
    assert (await get_artifact(db))["updated_at"] == before


async def test_second_artifact_send_uses_file_id(db, images_dir):
    await add_artifact(db)
    await media.send_artifact_photo(FakeMessage(), db, images_dir, await get_artifact(db), "caption")

    message = FakeMessage()
    await media.send_artifact_photo(message, db, images_dir, await get_artifact(db), "caption")

    assert message.calls == [("answer_photo", "new_file_id", "caption")]


async def test_artifact_photo_failure_sends_text(db, images_dir):
    await add_artifact(db)
    message = FakeMessage(fail_photo=True)

    await media.send_artifact_photo(message, db, images_dir, await get_artifact(db), "caption")

    assert message.calls[-1] == ("answer", "caption")
    assert (await get_artifact(db))["tg_file_id"] is None


async def test_stale_file_id_falls_back_to_local_upload(db, images_dir):
    await add_artifact(db)
    await repository.set_tg_file_id(db, 1, "stale-file-id")

    class StalePhotoMessage(FakeMessage):
        async def answer_photo(self, photo, caption):
            self.fail_photo = photo == "stale-file-id"
            return await super().answer_photo(photo, caption)

    message = StalePhotoMessage()
    assert await media.send_artifact_photo(message, db, images_dir, await get_artifact(db), "caption")
    assert [call[0] for call in message.calls] == ["answer_photo", "answer_photo"]
    assert isinstance(message.calls[1][1], FSInputFile)
    assert (await get_artifact(db))["tg_file_id"] == "new_file_id"


@pytest.mark.parametrize(("chat_type", "method"), [("private", "answer_photo"), ("supergroup", "reply_photo")])
async def test_throttled_dig_retries_the_reply_without_digging_again(db, images_dir, monkeypatch, chat_type, method):
    await add_artifact(db)
    await repository.upsert_user(db, 1, None, 10, NOW)
    monkeypatch.setattr(digging, "roll_outcome", lambda command, rng: "common")
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(media.asyncio, "sleep", sleep)

    class ThrottledMessage(FakeMessage):
        from_user = SimpleNamespace(id=1)

        def _photo(self, method, photo, caption):
            sent = super()._photo(method, photo, caption)
            if len(self.calls) == 1:
                raise TelegramRetryAfter(SendPhoto(chat_id=-123, photo="x"), "retry later", retry_after=7)
            return sent

    message = ThrottledMessage(chat_type=chat_type)
    await player.run_dig(message, db, images_dir, [], Config("", "", ""), "dig")

    assert waits == [7]
    assert len(message.calls) == 2 and message.calls[0] == message.calls[1]
    assert message.calls[0][0] == method
    assert (await repository.get_user(db, 1))["shovels"] == 9
    assert len(await repository.user_finds(db, 1)) == 1
    [(dig_count,)] = await db.execute_fetchall("SELECT COUNT(*) FROM digs")
    assert dig_count == 1


async def test_local_photo_is_uploaded_once_then_sent_by_file_id():
    first = FakeMessage()
    await media.send_local_photo(first, "collapse.png", "caption")
    assert isinstance(first.calls[0][1], FSInputFile)

    second = FakeMessage()
    await media.send_local_photo(second, "collapse.png", "caption")
    assert second.calls == [("answer_photo", "new_file_id", "caption")]
