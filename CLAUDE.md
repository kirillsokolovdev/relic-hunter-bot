# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

"Раскопки" — a Telegram collector game bot. Players dig for real Metropolitan Museum objects; an admin panel (password-protected, private chat only) manages the catalog.

Requirements are in [docs/SOW.md](docs/SOW.md) (Russian). IDs like ФТ-xx, С-x, Э-x, А-x refer to it.

## Stack

- Python 3.11+ (aiogram 3.31 supports up to 3.14)
- aiogram 3.31.0 (long polling)
- aiosqlite 0.22.1 (SQLite)
- aiohttp 3.14.5 (Met Museum API)
- bcrypt 5.0.0
- pytest 9.2.0
- pytest-asyncio 1.4.1 (to test async code)

Versions are the latest on PyPI as of 2026-10-31. Pin them in `requirements.txt` when it is created.

## Commands

There is no code yet. These are the commands the SOW plans (§7.3).

```bash
pip install -r requirements.txt
python scripts/seed_db.py             # create tables, load starter catalog
python -m bot.main                    # run the bot
pytest                                # run all tests
pytest tests/test_x.py::test_name     # run a single test
```

Testing without shovel limits (set in `.env`, see `.env.example`):

- `UNLIMITED_SHOVELS_USER_IDS=123,456`: these Telegram users never run out of shovels.
- `DEV_UNLIMITED_SHOVELS=1`: everyone has unlimited shovels (local development only).

## Rules

- Keep code simple and beginner-readable. No clever one-liners.
- Don't add features that are not in the SOW.
- Don't touch `.env`.
