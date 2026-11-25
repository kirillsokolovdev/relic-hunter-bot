# AGENTS.md

## Project

«Раскопки» is a Russian-language Telegram collector game. Players spend shovels to discover Metropolitan Museum artifacts and build personal collections across private and group chats.

- [docs/SOW.md](docs/SOW.md) defines requirements and scenarios. References such as ФТ-xx, С-x, Э-x and А-x refer to that document.
- [docs/PLAN.md](docs/PLAN.md) records milestones and decisions that clarify the SOW. Use the current code to determine what has shipped.
- Player commands, museums, and private admin sign-in and logout are wired up. Admins can open or import Met exhibits by ID, edit and publish drafts, and hide or restore exhibits. The Catalog and Statistics buttons are placeholders for CSV export and the statistics report.
- The starter data contains six exhibits and four jokes, plus a collapse image. The SOW requires 60 exhibits and at least 10 jokes. Deployment, backups, and load testing are planned milestones.

## Commands

Run from the repository root with the project virtual environment active. The SOW specifies Python 3.11+. The commands below were checked locally with Python 3.13 and the pins in `requirements.txt`.

```sh
python -m pip install -r requirements.txt
python scripts/seed_db.py
python scripts/set_admin_password.py
python -m bot.main
python -m pytest
python -m pytest tests/test_shovels.py::test_empty_stock_is_full_after_5_hours
```

- `seed_db.py` creates the schema and loads starter exhibits as published. It skips existing IDs. Set `DB_PATH` to a temporary path for smoke checks. The default is `relic_hunter.db`.
- `set_admin_password.py` prompts twice and prints a bcrypt hash for `ADMIN_PASSWORD_HASH`. Treat its output as a credential.
- `bot.main` requires `BOT_TOKEN` and starts Telegram long polling. A missing `ADMIN_PASSWORD_HASH` disables admin login. See `.env.example` for settings. Leave the existing `.env` untouched and keep credentials out of Git and tool output.
- `UNLIMITED_SHOVELS_USER_IDS` accepts comma-separated Telegram IDs. `DEV_UNLIMITED_SHOVELS=1` bypasses spending for everyone. Both settings are for local testing and should stay disabled in production.
- Pytest uses temporary SQLite databases and can run without a bot token or Telegram access.

## Architecture and conventions

- `bot/main.py` registers routers in the order admin → museum → player → fallback. Keep museum deep links ahead of the generic `/start` handler. Group game responses reply to the player's message. Keep `/admin` private and out of public menus and help.
- Keep Telegram handling in `bot/handlers/`, `bot/middlewares.py`, `bot/keyboards.py` and `bot/media.py`. Keep game and auth logic in `bot/services/` free of aiogram imports, and keep SQL in `bot/repository.py`. Put Russian user-facing text in `bot/texts.py` and game rules in `bot/constants.py`.
- Player state is keyed by Telegram ID. SQLite stores the catalog, finds, dig history and admin sessions and attempts. Store timestamps as UTC ISO strings and display admin times in Moscow time. Password prompts use in-memory FSM state.
- Keep shovel spending, find insertion and dig logging atomic. The bot shares one SQLite connection, so account for concurrent operations when changing transaction code.
- Digs use published, visible exhibits. Museums show published values and keep existing finds when an exhibit is hidden. Artifact photo IDs are stored in SQLite. Joke and collapse photo IDs are cached in memory.
- Keep changes simple, readable and within the SOW. Use the existing pytest fixtures and fake Telegram messages for local checks.
