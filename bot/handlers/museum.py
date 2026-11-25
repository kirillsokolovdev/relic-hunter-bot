"""/museum, the button from a group and the exhibit cards opened from the museum list."""

from pathlib import Path

import aiosqlite
from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import LinkPreviewOptions, Message

from bot import keyboards, media, repository, texts
from bot.services import museum

router = Router()


async def send(message: Message, text: str) -> None:
    """In a private chat send a normal message; in a group reply to the player (ФТ-03).

    The link preview is off: the list is full of t.me links.
    """
    no_preview = LinkPreviewOptions(is_disabled=True)
    await media.send_text(message, text, link_preview_options=no_preview)


async def send_full_museum(message: Message, db: aiosqlite.Connection) -> None:
    """The full list with a link for every title (Э-7). Used in the private chat."""
    finds = await repository.user_finds(db, message.from_user.id)
    if not finds:
        await send(message, texts.EMPTY_MUSEUM_TEXT)
        return

    bot_info = await message.bot.me()
    for text in museum.build_messages(finds, bot_info.username):
        await send(message, text)


async def send_group_summary(message: Message, db: aiosqlite.Connection) -> None:
    """In a group: one reply with the counts and a button to the private museum."""
    finds = await repository.user_finds(db, message.from_user.id)
    if not finds:
        await send(message, texts.EMPTY_MUSEUM_TEXT)
        return

    bot_info = await message.bot.me()
    summary = texts.museum_group_summary(museum.count_by_region(finds))
    keyboard = keyboards.open_museum_keyboard(bot_info.username)
    await media.send_text(message, summary, reply_markup=keyboard)


@router.message(Command("museum"))
async def show(message: Message, db: aiosqlite.Connection) -> None:
    if message.chat.type == "private":
        await send_full_museum(message, db)
    else:
        await send_group_summary(message, db)


# Deep link «/start museum»: the button from a group. The link has no owner ID,
# so everyone who presses it sees their own museum.
@router.message(CommandStart(deep_link=True, magic=F.args == "museum"), F.chat.type == "private")
async def open_museum(message: Message, db: aiosqlite.Connection) -> None:
    await send_full_museum(message, db)


# Deep link «/start a<id>» (SOW §10). This router is registered before player.router.
# If the payload does not look like a<digits>, this handler does not match
# and the player gets the usual greeting from player.start_command.
@router.message(CommandStart(deep_link=True, magic=F.args.regexp(r"^a\d+$")), F.chat.type == "private")
async def open_card(message: Message, command: CommandObject, db: aiosqlite.Connection, images_dir: Path) -> None:
    digits = command.args[1:].lstrip("0")
    met_object_id = int(digits) if 0 < len(digits) <= 19 else 0
    artifact = None
    if 0 < met_object_id <= 2**63 - 1:
        artifact = await repository.get_published_artifact(db, met_object_id)
    if artifact is None:
        await message.answer(texts.ARTIFACT_NOT_FOUND_TEXT)
        return

    caption = texts.museum_card_caption(artifact)
    await media.send_artifact_photo(message, db, images_dir, artifact, caption)
