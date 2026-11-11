"""Inline buttons."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot import texts
from bot.services import museum


def open_museum_keyboard(bot_username: str) -> InlineKeyboardMarkup:
    """The only button players get: it opens the player's own museum in the private chat."""
    button = InlineKeyboardButton(text=texts.OPEN_MUSEUM_BUTTON, url=museum.museum_link(bot_username))
    return InlineKeyboardMarkup(inline_keyboard=[[button]])
