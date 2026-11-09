from datetime import datetime, timezone

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendPhoto
from aiogram.types import FSInputFile

from bot import media, repository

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


async def test_first_artifact_send_uses_url_and_saves_file_id(db):
    await add_artifact(db)
    message = FakeMessage()

    await media.send_artifact_photo(message, db, await get_artifact(db), "caption")

    assert message.calls == [("answer_photo", "https://example.com/img.jpg", "caption")]
    artifact = await get_artifact(db)
    assert artifact["tg_file_id"] == "new_file_id"


async def test_saving_file_id_does_not_change_updated_at(db):
    await add_artifact(db)
    before = (await get_artifact(db))["updated_at"]
    await media.send_artifact_photo(FakeMessage(), db, await get_artifact(db), "caption")
    assert (await get_artifact(db))["updated_at"] == before


async def test_second_artifact_send_uses_file_id(db):
    await add_artifact(db)
    await media.send_artifact_photo(FakeMessage(), db, await get_artifact(db), "caption")

    message = FakeMessage()
    await media.send_artifact_photo(message, db, await get_artifact(db), "caption")

    assert message.calls == [("answer_photo", "new_file_id", "caption")]


async def test_artifact_photo_failure_sends_text(db):
    await add_artifact(db)
    message = FakeMessage(fail_photo=True)

    await media.send_artifact_photo(message, db, await get_artifact(db), "caption")

    assert message.calls[-1] == ("answer", "caption")
    assert (await get_artifact(db))["tg_file_id"] is None


async def test_in_group_bot_replies_to_player(db):
    await add_artifact(db)
    message = FakeMessage(chat_type="supergroup")

    await media.send_artifact_photo(message, db, await get_artifact(db), "caption")

    assert message.calls[0][0] == "reply_photo"


async def test_local_photo_is_uploaded_once_then_sent_by_file_id():
    first = FakeMessage()
    await media.send_local_photo(first, "collapse.png", "caption")
    assert isinstance(first.calls[0][1], FSInputFile)

    second = FakeMessage()
    await media.send_local_photo(second, "collapse.png", "caption")
    assert second.calls == [("answer_photo", "new_file_id", "caption")]
