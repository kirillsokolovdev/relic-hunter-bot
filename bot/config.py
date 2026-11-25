"""Reads bot settings from environment variables (and the .env file)."""

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv


@dataclass
class Config:
    bot_token: str
    admin_password_hash: str
    db_path: str
    # Telegram IDs of players who never run out of shovels (for testing)
    unlimited_user_ids: set[int] = field(default_factory=set)
    # If True, every player has unlimited shovels (local development only)
    dev_unlimited_shovels: bool = False

    def has_unlimited_shovels(self, user_id: int) -> bool:
        if self.dev_unlimited_shovels:
            return True
        return user_id in self.unlimited_user_ids


def parse_user_ids(text: str) -> set[int]:
    """Turn "123, 456" into {123, 456}. An empty string gives an empty set."""
    user_ids = set()
    for part in text.split(","):
        part = part.strip()
        if part == "":
            continue
        try:
            user_ids.add(int(part))
        except ValueError:
            raise RuntimeError(
                f"UNLIMITED_SHOVELS_USER_IDS must be numbers separated by commas, got {part!r}"
            )
    return user_ids


def parse_flag(text: str) -> bool:
    """"1", "true" or "yes" (any case) means on. Anything else means off."""
    return text.strip().lower() in ("1", "true", "yes")


def get_db_path() -> str:
    """The database path alone. The seed script needs it without a bot token."""
    load_dotenv()
    return os.getenv("DB_PATH", "relic_hunter.db")


def load_config() -> Config:
    load_dotenv()

    bot_token = os.getenv("BOT_TOKEN", "")
    if bot_token == "":
        raise RuntimeError("BOT_TOKEN is not set. Copy .env.example to .env and fill it in.")

    # bcrypt hash of the admin password (ФТ-22). Empty means admin login is impossible.
    admin_password_hash = os.getenv("ADMIN_PASSWORD_HASH", "")
    db_path = get_db_path()

    unlimited_user_ids = parse_user_ids(os.getenv("UNLIMITED_SHOVELS_USER_IDS", ""))
    dev_unlimited_shovels = parse_flag(os.getenv("DEV_UNLIMITED_SHOVELS", ""))

    return Config(
        bot_token=bot_token,
        admin_password_hash=admin_password_hash,
        db_path=db_path,
        unlimited_user_ids=unlimited_user_ids,
        dev_unlimited_shovels=dev_unlimited_shovels,
    )
