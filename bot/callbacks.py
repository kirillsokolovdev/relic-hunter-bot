"""Compact callback data for one version of an admin exhibit card."""

from aiogram.filters.callback_data import CallbackData


class CardAction(CallbackData, prefix="ac"):
    action: str
    object_id: int
    revision: int
    value: str = ""
