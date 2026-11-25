"""Admin panel: /admin, password, reply menu (С-5, С-10, ФТ-21 – ФТ-27).

Works only in the private chat. In a group /admin gets no answer (ФТ-21).
This router must be included first: it catches the password and the menu buttons
before the other routers see them.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import aiosqlite
from aiogram import F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, Message, ReplyKeyboardRemove

from bot import keyboards, media, repository, texts
from bot.callbacks import CardAction
from bot.config import Config
from bot.constants import PASSWORD_WAIT_MINUTES
from bot.middlewares import AdminMiddleware
from bot.services import admin_auth, catalog, stats

router = Router()
router.message.filter(F.chat.type == "private")

# Handlers that need an active admin session. AdminMiddleware checks the session
# after a handler here has matched the message.
session_router = Router()
session_router.message.middleware(AdminMiddleware())
session_router.callback_query.middleware(AdminMiddleware())


class AdminStates(StatesGroup):
    waiting_password = State()
    waiting_title = State()


async def send_welcome(message: Message, db: aiosqlite.Connection, expires_at: datetime) -> None:
    """А-2: the welcome text with the admin menu under the input field."""
    counters = await repository.catalog_counters(db)
    text = texts.admin_welcome_text(expires_at, counters)
    await message.answer(text, reply_markup=keyboards.admin_menu_keyboard())


@router.message(Command("admin"))
async def admin_command(message: Message, db: aiosqlite.Connection, state: FSMContext) -> None:
    user_id = message.from_user.id
    now = datetime.now(timezone.utc)

    # С-5, step 2
    minutes = await admin_auth.minutes_blocked(db, user_id, now)
    if minutes > 0:
        await state.clear()
        await message.answer(texts.login_blocked_text(minutes))
        return

    # С-5, step 3 (ФТ-26): an active session shows the menu without a password.
    if await admin_auth.session_state(db, user_id, now) == "active":
        await state.clear()
        expires_at = await admin_auth.session_expires_at(db, user_id)
        await send_welcome(message, db, expires_at)
        return

    # С-5, step 4
    await state.set_state(AdminStates.waiting_password)
    await state.update_data(asked_at=now.isoformat())
    await message.answer(texts.ASK_PASSWORD_TEXT)


# Table №4: a command instead of the password cancels the wait and runs as usual.
# The attempt is not counted. SkipHandler passes the message on to the next routers.
@router.message(AdminStates.waiting_password, F.text.startswith("/"))
async def command_instead_of_password(message: Message, state: FSMContext) -> None:
    await state.clear()
    raise SkipHandler()


@router.message(AdminStates.waiting_password, F.text, ~F.text.startswith("/"))
async def password_entered(message: Message, db: aiosqlite.Connection, state: FSMContext, config: Config) -> None:
    data = await state.get_data()
    await state.clear()

    now = datetime.now(timezone.utc)
    asked_at = datetime.fromisoformat(data["asked_at"])
    if now - asked_at > timedelta(minutes=PASSWORD_WAIT_MINUTES):
        # The wait is over (PLAN.md, issue 11): this is plain text, which is ignored.
        return

    # ФТ-24: delete the password from the chat right away.
    try:
        await message.delete()
    except TelegramBadRequest:
        await message.answer(texts.DELETE_PASSWORD_MANUALLY_TEXT)

    result = await admin_auth.try_login(db, message.from_user.id, message.text, config.admin_password_hash, now)
    if result.ok:
        await send_welcome(message, db, result.expires_at)
    elif result.minutes_blocked > 0:
        await message.answer(texts.login_blocked_text(result.minutes_blocked))
    else:
        await message.answer(texts.wrong_password_text(result.attempts_left))


# ---------- During an admin session (checked by AdminMiddleware) ----------


@session_router.message(F.text == texts.LOGOUT_BUTTON)
async def logout(message: Message, db: aiosqlite.Connection) -> None:
    """С-10: the session ends and the menu disappears."""
    await admin_auth.end_session(db, message.from_user.id)
    await message.answer(texts.LOGOUT_TEXT, reply_markup=ReplyKeyboardRemove())


@session_router.message(F.text == texts.CATALOG_BUTTON)
async def export_catalog(message: Message, db: aiosqlite.Connection) -> None:
    filename, data, counters = await catalog.export_csv(db, datetime.now(timezone.utc))
    await message.answer_document(BufferedInputFile(data, filename), caption=texts.catalog_export_caption(counters))


@session_router.message(F.text == texts.STATS_BUTTON)
async def show_stats(message: Message, db: aiosqlite.Connection) -> None:
    summary = await stats.summary(db, datetime.now(timezone.utc))
    for text in texts.stats_messages(*summary):
        await message.answer(text)


MENU_BUTTONS = {texts.CATALOG_BUTTON, texts.STATS_BUTTON, texts.LOGOUT_BUTTON}


async def send_card(message, db, images_dir, row):
    await media.send_artifact_photo(
        message, db, images_dir, row, texts.admin_card_caption(row), reply_markup=keyboards.admin_card_keyboard(row)
    )


@router.message(AdminStates.waiting_title, F.text.startswith("/") | F.text.in_(MENU_BUTTONS))
async def cancel_rename(message: Message, state: FSMContext) -> None:
    await state.clear()
    raise SkipHandler()


@session_router.message(AdminStates.waiting_title, ~F.text.startswith("/"), ~F.text.in_(MENU_BUTTONS))
async def rename_exhibit(message: Message, db: aiosqlite.Connection, images_dir: Path, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if not 1 <= len(title) <= 100:
        await message.answer(texts.TITLE_INVALID)
        return
    pending = await state.get_data()
    await state.clear()
    row, result = await catalog.change(
        db, pending["object_id"], pending["revision"], "title", title, datetime.now(timezone.utc)
    )
    if result != "ok":
        await message.answer(texts.CARD_STALE if result == "stale" else texts.CARD_INVALID)
        if row is not None:
            await send_card(message, db, images_dir, row)
        return
    for message_id in (pending["prompt_id"], message.message_id, pending["card_id"]):
        try:
            await message.bot.delete_message(message.chat.id, message_id)
        except TelegramBadRequest:
            pass
    await send_card(message, db, images_dir, row)


@session_router.message(F.text.regexp(r"^[0-9]+$"))
async def exhibit_id(message: Message, db: aiosqlite.Connection, images_dir: Path) -> None:
    digits = message.text.lstrip("0")
    if not digits or len(digits) > 19 or int(digits) > 2**63 - 1:
        await message.answer(texts.CATALOG_ERRORS["missing"].format(object_id=message.text[:40]))
        return
    object_id = int(digits)
    row = await catalog.open_exhibit(db, images_dir, object_id, datetime.now(timezone.utc))
    if isinstance(row, str):
        await message.answer(texts.CATALOG_ERRORS[row].format(object_id=object_id))
        return
    await send_card(message, db, images_dir, row)


async def refresh_card(message: Message, row, menu: str = "") -> None:
    text = texts.admin_card_caption(row)
    keyboard = keyboards.admin_card_keyboard(row, menu)
    try:
        if message.photo:
            await message.edit_caption(caption=text, reply_markup=keyboard)
        else:
            await message.edit_text(text, reply_markup=keyboard)
    except TelegramBadRequest as error:
        if "message is not modified" not in error.message.lower():
            raise


@session_router.callback_query(CardAction.filter())
async def card_action(callback: CallbackQuery, callback_data: CardAction, db: aiosqlite.Connection,
                      state: FSMContext) -> None:
    message = callback.message
    action, value = callback_data.action, callback_data.value
    if not 0 < callback_data.object_id <= 2**63 - 1:
        await callback.answer(texts.CARD_INVALID)
        return
    row = await repository.catalog_artifact(db, callback_data.object_id)
    if row is None:
        await callback.answer(texts.ARTIFACT_NOT_FOUND_TEXT)
        return
    if row["revision"] != callback_data.revision:
        await callback.answer(texts.CARD_STALE)
        await refresh_card(message, row)
        return
    if action == "rename":
        await callback.answer()
        prompt = await message.answer(texts.title_prompt(catalog.current(row, "title")))
        await state.set_state(AdminStates.waiting_title)
        await state.set_data({
            "object_id": row["met_object_id"], "revision": row["revision"],
            "prompt_id": prompt.message_id, "card_id": message.message_id,
        })
        return
    if action == "back" or (action in {"region", "rarity"} and not value):
        await callback.answer()
        await refresh_card(message, row, action)
        return
    if action not in {"region", "rarity", "publish", "reset", "hide", "restore"}:
        await callback.answer(texts.CARD_INVALID)
        return
    row, result = await catalog.change(
        db, row["met_object_id"], row["revision"], action, value, datetime.now(timezone.utc)
    )
    toast = {
        "ok": texts.CARD_SAVED, "stale": texts.CARD_STALE, "incomplete": texts.CARD_INCOMPLETE,
    }.get(result, texts.CARD_INVALID)
    await callback.answer(toast)
    if row is not None and result in {"ok", "stale"}:
        await refresh_card(message, row)


# Table №4: any other text during a session gets a hint. Commands go on to the other routers.
@session_router.message(F.text, ~F.text.startswith("/"))
async def other_text(message: Message) -> None:
    await message.answer(texts.SEND_ID_ONLY_DIGITS_TEXT)


router.include_router(session_router)
