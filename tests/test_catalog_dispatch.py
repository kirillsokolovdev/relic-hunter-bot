from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import bcrypt
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import SimpleEventIsolation
from aiogram.types import CallbackQuery, Chat, FSInputFile, Message, PhotoSize, Update, User

from bot import repository, texts
from bot.callbacks import CardAction
from bot.config import Config
from bot.handlers import admin, fallback, museum, player


async def test_admin_catalog_conversation(db, monkeypatch, tmp_path):
    now = datetime.now(timezone.utc)
    await repository.insert_artifact(
        db, 7, "Vase", "egypt", "rare", None,
        "https://example.org/img", "https://example.org/7", True, now,
    )
    await repository.insert_artifact(
        db, 8, "Bowl", "egypt", "common", None,
        "https://example.org/bowl.jpg", "https://example.org/8", True, now,
    )
    (tmp_path / "7.jpg").touch()
    (tmp_path / "8.jpg").touch()
    await repository.save_admin_session(db, 1, now + timedelta(hours=1))
    await repository.save_admin_session(db, 3, now - timedelta(hours=1))
    await repository.save_admin_session(db, 4, now - timedelta(hours=1))
    answer = AsyncMock(return_value=SimpleNamespace(message_id=100))
    photo = AsyncMock(return_value=SimpleNamespace(photo=[SimpleNamespace(file_id="photo-id")]))
    document = AsyncMock()
    edit = AsyncMock()
    edit_text = AsyncMock()
    toast = AsyncMock()
    delete = AsyncMock()
    delete_password = AsyncMock()
    monkeypatch.setattr(Message, "answer", answer)
    monkeypatch.setattr(Message, "answer_photo", photo)
    monkeypatch.setattr(Message, "answer_document", document)
    monkeypatch.setattr(Message, "edit_caption", edit)
    monkeypatch.setattr(Message, "edit_text", edit_text)
    monkeypatch.setattr(CallbackQuery, "answer", toast)
    monkeypatch.setattr(Bot, "delete_message", delete)
    monkeypatch.setattr(Message, "delete", delete_password)

    password_hash = bcrypt.hashpw(b"local-test", bcrypt.gensalt(rounds=4)).decode()
    config = Config("", password_hash, str(tmp_path / "test.db"))
    dispatcher = Dispatcher(db=db, config=config, images_dir=tmp_path, events_isolation=SimpleEventIsolation())
    routers = (admin.router, museum.router, player.router, fallback.router)
    for router in routers:
        dispatcher.include_router(router)
    bot = Bot("123456:local-test")
    update_id = 0

    async def send(text=None, *, action=None, value="", revision=0, user_id=1, chat_type="private", object_id=7):
        nonlocal update_id
        update_id += 1
        user = User(id=user_id, is_bot=False, first_name="Admin")
        chat = Chat(id=user_id if chat_type == "private" else -123, type=chat_type)
        photos = None
        if action is not None and object_id == 7:
            photos = [PhotoSize(file_id="photo-id", file_unique_id="unique", width=1, height=1)]
        message = Message(message_id=update_id, date=now, chat=chat, from_user=user, text=text, photo=photos)
        if action is None:
            update = Update(update_id=update_id, message=message)
        else:
            data = CardAction(action=action, object_id=object_id, revision=revision, value=value).pack()
            callback = CallbackQuery(id=str(update_id), from_user=user, chat_instance="chat", message=message, data=data)
            update = Update(update_id=update_id, callback_query=callback)
        await dispatcher.feed_update(bot, update)

    try:
        await send("/admin", user_id=2)
        assert answer.call_args.args[0] == texts.ASK_PASSWORD_TEXT
        await send("/help", user_id=2)
        assert answer.call_args.args[0] == texts.HELP_TEXT

        await send("/start a8", user_id=2)
        assert isinstance(photo.call_args.args[0], FSInputFile)
        assert photo.call_args.args[0].path == tmp_path / "8.jpg"
        assert (await repository.catalog_artifact(db, 8))["tg_file_id"] == "photo-id"

        calls = answer.await_count
        await send(texts.STATS_BUTTON, user_id=2)
        await send(texts.CATALOG_BUTTON, user_id=2)
        assert answer.await_count == calls
        document.assert_not_awaited()
        await send(texts.CATALOG_BUTTON, user_id=4)
        assert answer.call_args.args[0] == texts.SESSION_EXPIRED_TEXT
        document.assert_not_awaited()
        await send(texts.CATALOG_BUTTON)
        assert document.call_args.args[0].filename.startswith("catalog_")
        assert "Экспонатов в каталоге: 2" in document.call_args.kwargs["caption"]
        await send("/admin")
        assert "С черновиком: 0" in answer.call_args.args[0]

        await send("7")
        assert isinstance(photo.call_args.args[0], FSInputFile)
        assert photo.call_args.args[0].path == tmp_path / "7.jpg"
        assert "ОПУБЛИКОВАН" in photo.call_args.kwargs["caption"]
        await send(action="region")
        assert any("✓" in row[0].text for row in edit.call_args.kwargs["reply_markup"].inline_keyboard)
        await send(action="region", value="greece")
        assert (await repository.catalog_artifact(db, 7))["draft_region"] == "greece"
        await send(action="publish")
        assert toast.call_args.args[0] == texts.CARD_STALE

        await send(action="rename", revision=1)
        await send("x" * 101)
        assert answer.call_args.args[0] == texts.TITLE_INVALID
        await send("/help")
        assert answer.call_args.args[0] == texts.HELP_TEXT
        await send(action="rename", revision=1)
        await send(texts.STATS_BUTTON)
        assert "<b>Статистика</b>" in answer.call_args.args[0]
        assert "С черновиком: 7" in answer.call_args.args[0]
        await send("/admin", user_id=5)
        await send("local-test", user_id=5)
        delete_password.assert_awaited_once()
        assert "С черновиком: 1" in answer.call_args.args[0]
        await send(action="rename", revision=1)
        await send("  New Vase  ")
        assert delete.await_count == 3
        assert photo.call_args.args[0] == "photo-id"
        assert (await repository.catalog_artifact(db, 7))["draft_title"] == "New Vase"

        edit_count = edit.await_count
        await send(action="publish", revision=2, user_id=2)
        await send(action="publish", revision=2, chat_type="group")
        await send(action="publish", revision=2, user_id=3)
        assert answer.call_args.args[0] == texts.SESSION_EXPIRED_TEXT
        assert edit.await_count == edit_count
        assert (await repository.catalog_artifact(db, 7))["title"] == "Vase"

        await send(action="publish", revision=2)
        assert (await repository.catalog_artifact(db, 7))["title"] == "New Vase"

        await repository.insert_artifact(
            db, 9, "No photo", "egypt", "common", None,
            "https://example.org/9.jpg", "https://example.org/9", True, now,
        )
        photo_count = photo.await_count
        await send("9")
        assert photo.await_count == photo_count
        assert "Название: No photo" in answer.call_args.args[0]
        region_button = answer.call_args.kwargs["reply_markup"].inline_keyboard[1][0]
        assert CardAction.unpack(region_button.callback_data).action == "region"

        await send(action="region", object_id=9)
        assert any("✓" in row[0].text for row in edit_text.call_args.kwargs["reply_markup"].inline_keyboard)
        await send(action="region", value="greece", object_id=9)
        assert (await repository.catalog_artifact(db, 9))["draft_region"] == "greece"
        assert "Регион: 🏛 Греция" in edit_text.call_args.args[0]
    finally:
        for router in routers:
            dispatcher.sub_routers.remove(router)
            router._parent_router = None
        await dispatcher.fsm.close()
        await bot.session.close()
