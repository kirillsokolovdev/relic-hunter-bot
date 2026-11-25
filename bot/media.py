"""Sending photos with Telegram file_id caching (SOW 8.1, Table №7).

The first time a local photo is uploaded, Telegram gives it a file_id.
After that we send the file_id, so the photo is not uploaded again.
- Exhibit photos: the file_id is saved in artifacts.tg_file_id.
- Joke and collapse pictures: the file_id is kept in memory, so after a restart
  each picture is uploaded once more.
"""

import asyncio
import logging
from pathlib import Path

import aiosqlite
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.types import FSInputFile, Message

from bot import repository
from bot.paths import IMAGES_DIR, SEED_PHOTOS_DIR
from bot.services.artifact_images import photo_path

# Picture file name -> Telegram file_id
_file_ids: dict[str, str] = {}


async def retry_rate_limited_send(send, *args, **kwargs) -> Message:
    while True:
        try:
            return await send(*args, **kwargs)
        except TelegramRetryAfter as error:
            await asyncio.sleep(error.retry_after)


async def _send_photo(message: Message, photo, caption: str, **kwargs) -> Message:
    """In a private chat send a normal message; in a group reply to the player (ФТ-03)."""
    send = message.answer_photo if message.chat.type == "private" else message.reply_photo
    return await retry_rate_limited_send(send, photo, caption=caption, **kwargs)


async def send_text(message: Message, text: str, **kwargs) -> Message:
    send = message.answer if message.chat.type == "private" else message.reply
    return await retry_rate_limited_send(send, text, **kwargs)


async def send_artifact_photo(
    message: Message, db: aiosqlite.Connection, images_dir: Path, artifact, caption: str, *, reply_markup=None,
) -> bool:
    """Send the exhibit card, with a text fallback if its photo cannot be sent."""
    options = {} if reply_markup is None else {"reply_markup": reply_markup}
    if artifact["tg_file_id"]:
        try:
            await _send_photo(message, artifact["tg_file_id"], caption, **options)
            return True
        except TelegramBadRequest:
            # A cached file ID can be invalid after a bot token change.
            pass

    object_id = artifact["met_object_id"]
    photo = photo_path(images_dir, object_id)
    if not photo.is_file():
        photo = photo_path(SEED_PHOTOS_DIR, object_id)
    if photo.is_file():
        try:
            sent = await _send_photo(message, FSInputFile(photo), caption, **options)
        except TelegramBadRequest:
            logging.warning("Telegram rejected the local photo of exhibit %s", object_id)
        else:
            await repository.set_tg_file_id(db, object_id, sent.photo[-1].file_id)
            return True
    else:
        logging.warning("Local photo missing for exhibit %s", object_id)
    await send_text(message, caption, **options)
    return False


async def send_local_photo(message: Message, filename: str, caption: str) -> None:
    """Send a picture from data/images/ (a joke or the collapse)."""
    if filename in _file_ids:
        await _send_photo(message, _file_ids[filename], caption)
        return

    sent = await _send_photo(message, FSInputFile(IMAGES_DIR / filename), caption)
    _file_ids[filename] = sent.photo[-1].file_id
