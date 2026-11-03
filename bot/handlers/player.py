"""Player commands. M0 has only /help; /start, /dig, /deep and /shovels come in M2."""

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from bot.texts import HELP_TEXT

router = Router()


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    # In a group the bot answers as a reply to the player's message (ФТ-03).
    if message.chat.type == "private":
        await message.answer(HELP_TEXT)
    else:
        await message.reply(HELP_TEXT)
