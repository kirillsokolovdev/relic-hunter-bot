# AGENTS.md

## Project

«Раскопки» is a Russian-language Telegram collector game. Players spend shovels to discover Metropolitan Museum artifacts and build personal collections across private and group chats.

See the [README](README.md) for setup and test commands, the [SOW](docs/SOW.md) for numbered requirements and scenarios, and the [release plan](docs/PLAN.md) for milestone status and design decisions.

Leave the existing `.env` untouched. Keep the bot token and admin password hash out of Git and tool output. Use a temporary `DB_PATH` for seed checks and keep unlimited-shovel settings disabled in production.

## Architecture and conventions

- `bot/main.py` registers routers in the order admin → museum → player → fallback. Keep museum deep links ahead of the generic `/start` handler. Group game responses reply to the player's message. Keep `/admin` private and out of public menus and help.
- Keep Telegram handling in `bot/handlers/`, `bot/middlewares.py`, `bot/keyboards.py` and `bot/media.py`. Keep game and auth logic in `bot/services/` free of aiogram imports, and keep SQL in `bot/repository.py`. Put Russian user-facing text in `bot/texts.py` and game rules in `bot/constants.py`.
- Player state is keyed by Telegram ID. SQLite stores the catalog, finds, dig history and admin sessions and attempts. Store timestamps as UTC ISO strings and display admin times in Moscow time. Password prompts use in-memory FSM state.
- Keep shovel spending, find insertion and dig logging atomic. The bot shares one SQLite connection, so account for concurrent operations when changing transaction code.
- Digs use published, visible exhibits. Museums show published values and keep existing finds when an exhibit is hidden. Artifact photo IDs are stored in SQLite. Joke and collapse photo IDs are cached in memory.
- Keep changes simple, readable and within the SOW. Use the existing pytest fixtures and fake Telegram messages for local checks.
