"""Middlewares: code that runs before a handler."""

from datetime import datetime, timezone

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove

from bot import repository, texts
from bot.constants import MAX_SHOVELS
from bot.services import admin_auth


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


class AdminMiddleware(BaseMiddleware):
    """Lets a message reach an admin handler only during an active session.

    - Active session: the handler runs.
    - Expired session: «Сессия истекла…», the menu is removed and the session row
      is deleted, so the message is shown once (ФТ-27, PLAN.md issue 13).
    - No session: nothing happens. A player who types «📊 Статистика» gets no answer,
      so nobody learns about the admin panel.
    """

    async def __call__(self, handler, event, data):
        callback = isinstance(event, CallbackQuery)
        message = event.message if callback else event
        if not isinstance(message, Message) or message.chat.type != "private":
            if callback:
                await event.answer()
            return None

        db = data["db"]
        user_id = event.from_user.id
        now = datetime.now(timezone.utc)

        state = await admin_auth.session_state(db, user_id, now)
        if state == "active":
            return await handler(event, data)

        if state == "expired":
            await admin_auth.end_session(db, user_id)
            fsm = data.get("state")
            if fsm is not None:
                await fsm.clear()
            if callback:
                await event.answer()
            await message.answer(texts.SESSION_EXPIRED_TEXT, reply_markup=ReplyKeyboardRemove())
        elif callback:
            await event.answer()
        return None
