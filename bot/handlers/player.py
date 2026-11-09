"""Player commands: /start, /help, /dig, /deep, /shovels."""

import random
from datetime import datetime, timezone

import aiosqlite
from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from bot import media, texts
from bot.config import Config
from bot.paths import COLLAPSE_IMAGE
from bot.services import digging
from bot.services.shovels import current_shovels

router = Router()


async def reply(message: Message, text: str) -> None:
    """In a private chat send a normal message; in a group reply to the player (ФТ-03)."""
    if message.chat.type == "private":
        await message.answer(text)
    else:
        await message.reply(text)


# /start works only in the private chat (Table №3); in groups it is ignored.
@router.message(CommandStart(), F.chat.type == "private")
async def start_command(message: Message) -> None:
    await message.answer(texts.START_TEXT)


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await reply(message, texts.HELP_TEXT)


@router.message(Command("shovels"))
async def shovels_command(message: Message, db: aiosqlite.Connection) -> None:
    now = datetime.now(timezone.utc)
    shovels, minutes_to_next = await current_shovels(db, message.from_user.id, now)
    await reply(message, texts.shovels_text(shovels, minutes_to_next))


@router.message(Command("dig"))
async def dig_command(message: Message, db: aiosqlite.Connection, jokes: list[dict], config: Config) -> None:
    await run_dig(message, db, jokes, config, "dig")


@router.message(Command("deep"))
async def deep_command(message: Message, db: aiosqlite.Connection, jokes: list[dict], config: Config) -> None:
    await run_dig(message, db, jokes, config, "deep")


async def run_dig(
    message: Message, db: aiosqlite.Connection, jokes: list[dict], config: Config, command: str
) -> None:
    now = datetime.now(timezone.utc)
    unlimited = config.has_unlimited_shovels(message.from_user.id)
    result = await digging.dig(db, message.from_user.id, command, now, unlimited=unlimited)

    if not result.enough_shovels:
        await reply(message, texts.not_enough_text(result.cost, result.shovels, result.minutes_to_wait))
        return

    if result.outcome == "joke":
        joke = random.choice(jokes)
        caption = texts.joke_caption(joke["text"], result.shovels)
        await media.send_local_photo(message, joke["image"], caption)
    elif result.outcome == "collapse":
        caption = texts.collapse_caption(result.shovels)
        await media.send_local_photo(message, COLLAPSE_IMAGE, caption)
    else:
        caption = texts.artifact_caption(result.artifact, result.is_duplicate, result.shovels)
        await media.send_artifact_photo(message, db, result.artifact, caption)
