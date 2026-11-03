"""Entry point: python -m bot.main"""

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties

from bot import repository
from bot.config import load_config
from bot.handlers import player


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    config = load_config()

    db = await repository.connect(config.db_path)
    await repository.create_tables(db)

    bot = Bot(token=config.bot_token, default=DefaultBotProperties(parse_mode="HTML"))
    dispatcher = Dispatcher()
    # Handlers can get the connection as a "db" argument.
    dispatcher["db"] = db
    dispatcher.include_router(player.router)

    try:
        await dispatcher.start_polling(bot)
    finally:
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
