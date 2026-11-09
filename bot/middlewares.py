"""Middlewares: code that runs before a handler."""

from datetime import datetime, timezone

from aiogram import BaseMiddleware

from bot import repository
from bot.constants import MAX_SHOVELS


class UserMiddleware(BaseMiddleware):
    """Registers the player on any game command, or updates their username
    and last visit (ФТ-02, ФТ-05).

    It is added with router.message.middleware(...), so it runs only when one of
    the router's handlers matched the message. Other messages are not saved (ФТ-04).
    """

    async def __call__(self, handler, event, data):
        user = event.from_user
        if user is not None:
            now = datetime.now(timezone.utc)
            await repository.upsert_user(data["db"], user.id, user.username, MAX_SHOVELS, now)
        return await handler(event, data)
