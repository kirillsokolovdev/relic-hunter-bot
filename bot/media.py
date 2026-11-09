"""Sending photos with Telegram file_id caching (SOW 8.1, Table №7).

The first time a photo is sent, Telegram downloads or receives it and gives it a file_id.
After that we send the file_id, so the photo is not uploaded again.
- Exhibit photos: the file_id is saved in artifacts.tg_file_id.
- Joke and collapse pictures: the file_id is kept in memory, so after a restart
  each picture is uploaded once more.
"""

import logging

import aiosqlite
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import FSInputFile, Message

from bot import repository
from bot.paths import IMAGES_DIR

# Picture file name -> Telegram file_id
_file_ids: dict[str, str] = {}


async def _send_photo(message: Message, photo, caption: str) -> Message:
    """In a private chat send a normal message; in a group reply to the player (ФТ-03)."""
    if message.chat.type == "private":
        return await message.answer_photo(photo, caption=caption)
    return await message.reply_photo(photo, caption=caption)


async def _send_text(message: Message, text: str) -> Message:
    if message.chat.type == "private":
        return await message.answer(text)
    return await message.reply(text)


async def send_artifact_photo(message: Message, db: aiosqlite.Connection, artifact, caption: str) -> None:
    """Send the exhibit photo with the caption."""
    if artifact["tg_file_id"]:
        await _send_photo(message, artifact["tg_file_id"], caption)
        return

    try:
        sent = await _send_photo(message, artifact["image_url"], caption)
    except TelegramBadRequest as error:
        # Telegram could not download the photo. The dig is already saved,
        # so the player still gets the result, just without the photo.
        logging.warning("Could not send photo of %s: %s", artifact["met_object_id"], error)
        await _send_text(message, caption)
        return

    # Telegram sends several sizes of the photo; the last one is the largest.
    file_id = sent.photo[-1].file_id
    await repository.set_tg_file_id(db, artifact["met_object_id"], file_id)


async def send_local_photo(message: Message, filename: str, caption: str) -> None:
    """Send a picture from data/images/ (a joke or the collapse)."""
    if filename in _file_ids:
        await _send_photo(message, _file_ids[filename], caption)
        return

    sent = await _send_photo(message, FSInputFile(IMAGES_DIR / filename), caption)
    _file_ids[filename] = sent.photo[-1].file_id
