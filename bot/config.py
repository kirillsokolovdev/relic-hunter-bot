"""Reads bot settings from environment variables (and the .env file)."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass
class Config:
    bot_token: str
    admin_password_hash: str
    db_path: str


def get_db_path() -> str:
    """The database path alone. The seed script needs it without a bot token."""
    load_dotenv()
    return os.getenv("DB_PATH", "relic_hunter.db")


def load_config() -> Config:
    load_dotenv()

    bot_token = os.getenv("BOT_TOKEN", "")
    if bot_token == "":
        raise RuntimeError("BOT_TOKEN is not set. Copy .env.example to .env and fill it in.")

    # The password hash is needed only from M4 (admin login).
    admin_password_hash = os.getenv("ADMIN_PASSWORD_HASH", "")
    db_path = get_db_path()

    return Config(
        bot_token=bot_token,
        admin_password_hash=admin_password_hash,
        db_path=db_path,
    )
