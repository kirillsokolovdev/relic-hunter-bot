"""Entry point: python -m bot.main"""

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import SimpleEventIsolation
from aiogram.types import BotCommand, BotCommandScopeAllGroupChats, BotCommandScopeAllPrivateChats

from bot import repository
from bot.config import load_config
from bot.handlers import admin, fallback, museum, player
from bot.jokes import load_jokes
from bot.middlewares import UserMiddleware
from bot.paths import COLLAPSE_IMAGE, IMAGES_DIR, artifact_images_dir
from bot.services import admin_auth
from bot.texts import COMMAND_DESCRIPTIONS, GROUP_COMMANDS, PRIVATE_COMMANDS


def make_commands(names: list[str]) -> list[BotCommand]:
    commands = []
    for name in names:
        commands.append(BotCommand(command=name, description=COMMAND_DESCRIPTIONS[name]))
    return commands


async def set_command_menus(bot: Bot) -> None:
    """ФТ-01: different menus for private and group chats."""
    await bot.set_my_commands(make_commands(PRIVATE_COMMANDS), scope=BotCommandScopeAllPrivateChats())
    await bot.set_my_commands(make_commands(GROUP_COMMANDS), scope=BotCommandScopeAllGroupChats())


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    config = load_config()

    jokes = load_jokes()
    if not (IMAGES_DIR / COLLAPSE_IMAGE).exists():
        raise RuntimeError(f"Collapse picture not found: {IMAGES_DIR / COLLAPSE_IMAGE}")

    bot = Bot(token=config.bot_token, default=DefaultBotProperties(parse_mode="HTML"))
    dispatcher = Dispatcher(events_isolation=SimpleEventIsolation())
    # Handlers can get these as "db", "jokes" and "config" arguments.
    dispatcher["jokes"] = jokes
    dispatcher["config"] = config
    dispatcher["images_dir"] = artifact_images_dir(config.db_path)

    if config.dev_unlimited_shovels:
        logging.warning("DEV_UNLIMITED_SHOVELS is on: every player has unlimited shovels!")
    if config.unlimited_user_ids:
        logging.warning("Unlimited shovels for users: %s", sorted(config.unlimited_user_ids))
    if config.admin_password_hash == "":
        logging.warning("ADMIN_PASSWORD_HASH is not set: nobody can log in as admin. See scripts/set_admin_password.py")

    museum.router.message.middleware(UserMiddleware())
    player.router.message.middleware(UserMiddleware())
    # The admin router goes first: it catches the password and the admin menu buttons.
    dispatcher.include_router(admin.router)
    # The museum router goes before the player router, so «/start a<id>» opens a card
    # and does not show the greeting.
    dispatcher.include_router(museum.router)
    dispatcher.include_router(player.router)
    # The fallback router must be the last one.
    dispatcher.include_router(fallback.router)

    db = await repository.connect(config.db_path)
    try:
        await repository.create_tables(db)
        await admin_auth.sync_credentials(db, config.admin_password_hash)
        dispatcher["db"] = db
        await set_command_menus(bot)
        await dispatcher.start_polling(bot)
    finally:
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
