"""Messages that no other handler took. This router must be included last.

In a private chat an unknown command gets a hint; plain text is ignored (Table №4).
In groups nothing is answered: other bots may be in the chat.
"""

from aiogram import F, Router
from aiogram.types import Message

from bot.texts import UNKNOWN_COMMAND_TEXT

router = Router()


@router.message(F.chat.type == "private", F.text.startswith("/"))
async def unknown_command(message: Message) -> None:
    await message.answer(UNKNOWN_COMMAND_TEXT)
