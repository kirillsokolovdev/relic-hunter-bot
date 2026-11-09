# Раскопки: architecture, milestones, SOW issues

## Context

The repo contains only [docs/SOW.md](docs/SOW.md) and [CLAUDE.md](CLAUDE.md). No code exists yet. This plan covers four things before any code is written: an architecture that follows SOW §7.3 (Table №10), where each piece of state is stored, which handler implements each scenario (С-1…С-10), a milestone order, and the gaps in the SOW that the customer or the developer needs to decide. Code should be simple, beginner-readable, and limited to what the SOW asks for. The stack is aiogram 3.31, aiosqlite 0.22, aiohttp 3.14, bcrypt 5, and pytest 9 with pytest-asyncio.

---

## 1. Architecture

### Layers (strict)

```
Telegram → handlers/ → services/ → repository.py → SQLite
              ↑ middlewares.py (user registration, admin guard)
```

- **handlers/** parse updates, call services, and render text and keyboards. They contain no SQL and no game math.
- **services/** contain plain async functions. They take a repository object and plain values, and must not import aiogram. This lets the pytest tests run against a temporary SQLite file.
- **repository.py** opens one aiosqlite connection at startup and passes it everywhere. It holds every SQL statement as a small named function, such as `get_user`, `spend_shovels`, `add_find` and `random_artifact_by_rarity`.

### Files (SOW Table №10 plus a few small additions)

| File | Contents |
|---|---|
| `bot/main.py` | Builds the Bot and Dispatcher, opens the DB, registers routers in order (admin, museum, player, fallback), sets the two command menus (private and group scopes) and starts polling |
| `bot/config.py` | Reads `BOT_TOKEN`, `ADMIN_PASSWORD_HASH` and `DB_PATH` from env (python-dotenv) |
| `bot/texts.py` *(new)* | All Russian user-facing strings in one place, so they are easy to review against the SOW |
| `bot/constants.py` *(new)* | Game constants: max 10 shovels, 30 min regen, costs 1/3, the probability tables, region and rarity codes with Russian labels, the 24 h session, 3 attempts per 60 min |
| `bot/handlers/player.py` | `/start` (no payload), `/help`, `/shovels`, `/dig`, `/deep` |
| `bot/handlers/museum.py` | `/museum`, and `/start <payload>` deep links that open a card |
| `bot/handlers/admin.py` | `/admin`, password input, reply menu buttons, numeric ID input, card callbacks, rename input |
| `bot/handlers/fallback.py` *(new)* | Private chat: unknown command → «Такой команды нет…». Groups: nothing is matched, so nothing is answered |
| `bot/keyboards.py` | Admin reply menu, admin card inline keyboards (main / region / rarity), `ReplyKeyboardRemove` |
| `bot/callbacks.py` *(new)* | aiogram `CallbackData` class `CardAction(action, object_id, value)`. This stays under the 64-byte limit |
| `bot/middlewares.py` | `UserMiddleware`: on any handled game command, creates or updates the user row (username, last_seen_at), as ФТ-02 requires. `AdminMiddleware`, used on the admin router only: checks for a private chat and an unexpired `admin_sessions` row, and answers «Сессия истекла…» otherwise |
| `bot/services/shovels.py` | `recalc(stored, last_tick, now) → (shovels, new_tick)` implementing Formula №1, plus `minutes_until(need, …)` |
| `bot/services/digging.py` | `roll_outcome(command, rng)`, `pick_artifact(rarity)` with fallback to the next lower rarity, and `dig(user_id, command)`, which spends shovels, records the find and logs the dig |
| `bot/services/catalog.py` | Create from the Met API, set title/region/rarity (draft or direct), publish, reset, hide/unhide, card state, CSV export |
| `bot/services/met_api.py` | `fetch_object(id)` with a 10 s timeout, returning an ok result or an error kind from Table №5 |
| `bot/services/dates.py` | `translate_date(en) → ru or None` using the regex patterns from Table №14 |
| `bot/services/admin_auth.py` | `check_password`, `is_blocked`/`minutes_left`, `start_session`, `end_session`, `session_state` (active / expired / none) |
| `bot/services/stats.py` *(new; could instead live in catalog.py)* | The numbers for ФТ-40 and ФТ-41 |
| `bot/media.py` *(new)* | `send_photo_cached`: sends by `tg_file_id` when one is stored; otherwise sends by URL or local file and saves the returned file_id (in the DB for artifacts, in an in-memory dict for joke and collapse images) |
| `schema.sql` | Table №11, plus indexes `digs(created_at)` and `finds(met_object_id)` |
| `data/artifacts_seed.json`, `data/jokes.json`, `data/images/` | Content |
| `scripts/seed_db.py`, `set_admin_password.py`, `backup.sh`, `load_test.py` | As described in the SOW |
| `deploy/relic-hunter-bot.service` *(new)* | systemd unit with `Restart=always` |
| `tests/` | `test_shovels`, `test_digging`, `test_dates`, `test_catalog_drafts`, `test_admin_auth` |

### Where state lives

| State | Storage | Why |
|---|---|---|
| Users, shovels, finds, digs, catalog, drafts | SQLite tables from Table №11 | Must be persistent |
| Admin sessions, login attempts | SQLite (`admin_sessions`, `admin_login_attempts`) | The SOW requires that a lockout survives a restart (ФТ-25) |
| "Awaiting password" / "awaiting new title" plus the artifact ID and message IDs to delete | aiogram FSM, `MemoryStorage` | Short-lived. If it is lost on restart, the admin simply repeats the action |
| Joke and collapse image file_ids | Python dict in `media.py` | The SOW says these are kept in memory (§8.1) |
| Artifact photo file_id | `artifacts.tg_file_id` | §8.1 |
| Game rules | `constants.py` | ФТ-11: the admin cannot change rules |

Store all times as UTC ISO strings. Display them in Moscow time (see issue 14).

Shovel spending must be atomic, because two `/dig` commands sent quickly can run concurrently. Recalculate and spend inside one transaction (`BEGIN IMMEDIATE`). The spend is `UPDATE … WHERE shovels = <read value> AND last_shovel_tick = <read value>`, so a row changed by someone else is never overwritten.

### Scenario → handler map

| Scenario | Trigger | Handler → services |
|---|---|---|
| С-1 First launch | `/start` (private, no payload) | `player.start` → UserMiddleware registers the user → welcome text (Э-1) |
| С-1 (group) | any game command | UserMiddleware registers the user. `/start` in a group is ignored (Table №3) |
| С-2 / С-3 Dig | `/dig`, `/deep` (private, or a group with @mention) | `player.dig` → `digging.dig` → reply: exhibit card (Э-2), joke (Э-3), collapse (Э-4) or not enough shovels (Э-5). In groups use `message.reply(...)` |
| — | `/shovels`, `/help` | `player.shovels` (Э-6), `player.help` (Э-9) |
| С-4 Museum list | `/museum` | `museum.show` → `repository.user_finds` → text split by region with HTML links `t.me/<bot>?start=a<id>` (Э-7) |
| С-4 Card | `/start a<id>` deep link | `museum.open_card`, registered before `player.start` and filtered by `CommandStart(deep_link=True)` → published version only (Э-8) |
| С-5 Login | `/admin` (private only) | `admin.enter` → blocked? → active session? menu : set FSM `waiting_password`. Then `admin.password` → delete the message → `admin_auth.check` → menu (А-2) or «Неверный пароль. Осталось попыток: N». A command sent while awaiting the password clears the state and runs normally |
| С-6 / С-7 Open by ID | digits-only text, with an active session | `admin.open_by_id` → `catalog.get_or_create` (DB first; then `met_api` + `dates` for new IDs) → card (А-4) or error (А-3) |
| С-6 / С-7 Edit | callbacks `region`, `rarity`, `set_region:<v>`, `set_rarity:<v>`, `back`, `rename`, `publish`, `reset` | `admin.card_action` → reload from DB (ФТ-37) → `catalog.*` → `edit_message_caption` / `edit_reply_markup` + `callback.answer(toast)` (А-5) |
| С-6 Rename | callback `rename` → FSM `waiting_title` → text | `admin.rename_*` → validate 1–100 chars → save → delete prompt + admin message + old card → send a new card at the bottom (А-6) |
| С-8 Hide / unhide | callbacks `hide` / `unhide` | `catalog.set_hidden` (bypasses the draft) |
| С-9 Catalog | reply button «📋 Каталог» | `catalog.export_csv` → `answer_document(BufferedInputFile)` (А-7) |
| С-9 Stats | reply button «📊 Статистика» | `stats.summary` (А-8) |
| С-10 Logout / expiry | «🚪 Выйти», or any admin action after 24 h | `admin_auth.end_session` + `ReplyKeyboardRemove`. On expiry, AdminMiddleware answers «Сессия истекла…» and removes the keyboard |
| Table №4 fallbacks | other private text | Active session → «Отправьте ID экспоната — только цифры». Otherwise ignore. Unknown `/cmd` → hint |

Router order matters. The admin router comes first, but its non-command text handlers only match when the user is an admin or in an FSM state. The museum deep-link handler comes before plain `/start`, and the fallback router comes last.

---

## 2. Milestones

Each milestone ends with something you can run or test.

1. **M0 Scaffold**: `requirements.txt` (pinned), `.env.example`, `config.py`, `schema.sql`, `repository.py` (connect, create tables), `main.py` with `/help` only, and a pytest setup with a temporary-DB fixture. *Done when the bot answers `/help` and pytest runs.*
2. **M1 Core logic, no Telegram**: `shovels.py`, `digging.py`, the repository functions for users, finds and digs, and unit tests (Formula №1 edge cases, outcome distribution with a seeded RNG, rarity fallback, duplicate find).
3. **M2 Player commands**: `/start`, `/dig`, `/deep`, `/shovels`, `/help`, the UserMiddleware, `texts.py`, `media.py` with file_id caching, `jokes.json` with 4 jokes (10 or more in M7) plus the collapse image (placeholders are fine), command menus for both scopes, group behavior (reply, ignore other messages), and the private unknown-command fallback. A tiny temporary seed of about 6 artifacts.
4. **M3 Museum**: `/museum` grouping and splitting by region, deep-link cards in the private chat.
5. **M4 Admin login**: `set_admin_password.py`, `admin_auth.py` with tests, `/admin` flow, password deletion, lockout, sessions, reply menu, AdminMiddleware, expiry handling.
6. **M5 Admin catalog editing**: `met_api.py`, `dates.py` with tests for every row of Table №14, `catalog.py` draft/publish/reset/hide logic with tests, card rendering for every Table №6 state, region and rarity submenus, rename flow, stale-card handling, department warning.
7. **M6 Catalog CSV and stats**: ФТ-39 (UTF-8 BOM, `;`, sorting, caption), ФТ-40, and the counters on login (ФТ-41).
8. **M7 Content** (executor task; runs in parallel from this week, see the SOW update below): the 60-artifact `artifacts_seed.json` (15 per region; 9/4/2 by rarity; checked as public domain; Russian titles and dates), `seed_db.py`, and joke and collapse images drawn by the executor.
9. **M8 Ops and acceptance**: `load_test.py` (1000×100, under 100 ms on average), `backup.sh` with cron and 3-copy rotation, systemd unit, VPS deploy, README, and a manual pass through every NFR check in Table №7 on iOS, Android, Desktop and Web.

---

## 3. Ambiguities and problems in the SOW

**Game logic**
1. **Empty rarity fallback is incomplete (ФТ-12).** The SOW says to fall back to the next *lower* rarity. It doesn't say what happens when Common itself is empty, or the whole catalog is empty. *Proposal:* try lower rarities first, then higher ones. If nothing is published at all, give a joke find. It is also unclear whether `digs.outcome` should log the *rolled* rarity or the rarity *actually given*. *Proposal:* log the rarity actually given.
2. **The "Копать ещё" hint after a joke or collapse.** С-2 step 5 puts it under every result. ФТ-14 and Э-3/Э-4 list it only for the exhibit card. *Proposal:* show it under all results.
3. **Bare `/dig` in groups.** The SOW expects `/dig@bot`. In privacy mode, Telegram also delivers a bare `/dig` to the bot in some cases (for example, when it was the last bot to post), and aiogram's `Command` filter accepts a bare command. Should a bare `/dig` be answered? *Proposal:* yes. Ignoring it adds code and confuses players.
4. **Museum card for an artifact the viewer doesn't own.** A `/museum` list posted in a group contains links anyone can click. Clicking opens the card of an item the clicker may not have found. Should the card be shown, or should the bot answer «Этого предмета нет в вашем музее»? *Proposal:* show it, since it is educational and harmless. Only published artifacts are shown, and hidden ones are included.
5. **Museum message splitting (ФТ-18).** The SOW splits the list "by regions". A single region can exceed the 4096-character limit on its own, because links are counted in that limit once there are more than about 60 items. *Proposal:* split by region first, then into chunks within a region.
6. **Sort order inside a region** (by date found or by title) is not specified. *Proposal:* by date found.

**Data sources and the NFR**
7. **Contradiction with "digs work without the museum site".** Until an artifact's `tg_file_id` is cached, its first send loads the photo from `images.metmuseum.org` by URL. So the first find of each artifact *does* depend on the Met CDN. Telegram's URL fetching can also fail for some hosts. *Proposal:* `seed_db.py` (and publishing in the admin flow) downloads the image, uploads it once to the admin's chat or a service chat, and stores the file_id. Alternatively, keep the images in `data/images/`. A related point: a file_id is valid only for this bot token.
8. **Many Met dates won't match Table №14.** Examples are "Dynasty 18", "ca. 1479–1458 B.C." with joint reigns, "1st half of the 2nd millennium B.C.", and "B.C.E.". These fall back to English, which is acceptable but common. Admin-added titles also stay in English, which matters for children aged 8+.
9. **Value format in the CSV and the DB.** *Decided:* the DB stores codes (`egypt`, `rare`), and the CSV exports Russian labels so it reads well in Excel. For unpublished artifacts, the CSV exports the admin's current values instead of empty cells. The `is_published` column already marks those rows. ФТ-39 must be amended, because it currently says "published values".

**Admin flow**
10. **Stale card plus Publish/Reset (ФТ-37).** "Refresh the card, then perform the action" means pressing Publish on an old card publishes *another admin's* newer draft, which the admin never saw. *Proposal:* include a version (`updated_at`) in the callback data. If it doesn't match, refresh the card, run no action, and show the toast «Карточка обновлена, проверьте и нажмите ещё раз». Actions with an explicit value (set region X) can still apply after the refresh.
11. **"Awaiting password" has no timeout.** If an admin sends `/admin`, walks away and later types any text, that text is checked as a password and counts as a failed attempt. *Proposal:* the wait expires after 5 min.
12. **Lockout details (ФТ-25).** Does a successful login reset the failure count? Does the 60-minute block start at the 3rd failure? *Proposal:* only failures since the last success count, and the block runs 60 min from the 3rd failure.
13. **«Сессия истекла» reveals the admin panel.** Reply-menu buttons send plain text, so any player who types «📊 Статистика» would get «Сессия истекла, войдите снова: /admin». *Proposal:* show that message only when an *expired* `admin_sessions` row exists for this user. Logout deletes the row, and so does the expiry check once the message has been shown. Everyone else is treated as plain text and ignored.

**Infrastructure and wording**
14. **Timezone.** "Раскопок за сутки", the CSV date and the session end time are all time-dependent. The server is in the EU and the users are in Russia. *Proposal:* store UTC, display Moscow time, and treat "за сутки" as the last 24 h.
15. **Group rate limit and the 2-second response NFR.** The SOW says "the bot waits and sends later", which conflicts with the 2-second limit in busy groups. aiogram doesn't retry `TelegramRetryAfter` automatically. *Proposal:* a small retry wrapper around sends. Accept that the NFR is measured without throttling.
16. **Deleting messages can fail.** The bot can delete only messages younger than 48 h. This affects ФТ-33 (deleting the old card after a rename) and ФТ-24. *Proposal:* ignore deletion errors for the card and its prompt. For the password message, ask the admin to delete it manually, as the SOW already says.
17. **Content is unscheduled work.** *Decided:* the starting catalog is cut to 60 artifacts, 15 per region (9 Common, 4 Rare and 2 Legendary per region). Curation runs alongside development and starts this week. It goes into the SOW as an explicit executor task with its own deadline. The executor draws the joke and collapse images, so they are his own work and the licensing question goes away.
18. **Undefined minor points.** Does `/help` count as a "game command" for registration (ФТ-02)? *Proposal:* yes. Can an unpublished artifact be hidden? Table №6 says no; keep it that way. The username must be updated on every request, because it can change.

---

All other proposals in this section are accepted as decisions.

---

## 4. First step after approval: update docs/SOW.md

Only the changes for items 9 and 17 are listed here. The SOW stays in Russian and keeps its numbering.

- **§8.2 «Стартовый каталог»**: 100 → 60 artifacts, 25 → 15 per region.
- **Table №12**: Common 15 → 9, Rare 7 → 4, Legendary 3 → 2.
- **Table №10**, row `data/artifacts_seed.json`: «100 стартовых экспонатов» → «60».
- **§8.2 «Смешные находки и обвал»** and the legal row of **Table №7**: the images are drawn by the executor (own work).
- **ФТ-39**: region and rarity are exported with Russian labels. For unpublished artifacts, the current values are exported (they have no published version).
- **New paragraph in §10 «Сроки и ресурсы»**: content preparation is an executor task. It covers selecting and translating 60 artifacts and drawing at least 10 joke images plus the collapse image. It starts the week of 2026-11-02, runs alongside development, and must be done by **2026-12-01** (the proposed date, before the «публикация» stage).

Recording the other accepted decisions (items 1–8, 10–16, 18) in the SOW would be a separate edit, and only if you want it.

---

## Verification (once implemented)

- `pytest` covers Formula №1 edge cases (a full stock, a partial tick, spending from a full stock) and the outcome distribution over about 100k rolls (within ±1% of Table №1). It also covers rarity fallback, every Table №14 row, the draft lifecycle (edit, auto-clear, publish, reset, hide), and lockout timing.
- `python scripts/load_test.py`: average under 100 ms for a dig, `/museum` and stats with 1000 users and 100k digs.
- Manual checks with two Telegram accounts and one group:
  - every scenario С-1…С-10
  - `/admin@bot` in the group gives no reply
  - forged callback data from a non-admin is rejected
  - a 4th wrong password leaves the account blocked
  - killing the process: systemd restarts it within 5 min
  - restoring a backup on a test copy works
