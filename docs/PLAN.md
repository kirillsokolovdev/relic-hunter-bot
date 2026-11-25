# Раскопки — implementation and release plan

[SOW.md](SOW.md) defines the requirements and acceptance criteria. The documented milestone status is current as of 25 November 2026. For setup, deployment and recovery commands, see [README.md](../README.md).

## 1. Architecture

The dispatcher registers the admin, museum, player and fallback routers in that order. Museum deep links are handled before the generic `/start` command. Handlers and middleware handle Telegram updates. Services implement game and admin logic without importing aiogram. The repository owns the SQL and shares one SQLite connection across handlers. See SOW Table №10 for the file map.

### State and concurrency

| State | Storage |
|---|---|
| Players, shovel balances, finds, digs, exhibits and drafts | SQLite |
| Admin sessions and login attempts | SQLite, keyed by Telegram ID |
| Fingerprint of the configured admin password hash | SQLite. A changed fingerprint revokes existing admin sessions at startup |
| Password and rename prompts | In-memory aiogram FSM state. The rename prompt tracks the exhibit ID, card revision and message IDs |
| Exhibit photos | Bundled JPEGs in `data/artifact_images/` and downloaded JPEGs in `<DB_PATH>.media/` |
| Telegram photo IDs | SQLite for exhibits. In-memory cache for jokes and collapse |
| Rules and content | `bot/constants.py` for mechanics, `data/artifacts_seed.json` for seed entries, `data/jokes.json` and `data/images/` for jokes and collapse |

A dig recalculates the shovel balance, spends shovels, records any new find and logs the outcome in a single `BEGIN IMMEDIATE` transaction. A connection-level lock keeps other handlers from using that connection during a transaction. The balance update checks the previous balance and regeneration timestamp. The unique key on finds enforces one copy of an exhibit per player.

Catalog changes check the exhibit revision before writing. Stale cards are refreshed and the admin is asked to repeat the action. Telegram's cached photo ID does not change the revision.

### Scenario map

| SOW scenario | Current entry points and behavior |
|---|---|
| С-1, first launch | `player.start_command` sends the private welcome. `UserMiddleware` registers users on their first handled player or museum command |
| С-2 and С-3, digging | `player.dig_command` and `player.deep_command` call `digging.dig`. The media helpers reply to the originating message in groups |
| С-4, museum | `museum.show` sends the private list or group summary. `museum.open_museum` handles `/start museum`, and `museum.open_card` handles `/start a<ID>` |
| С-5, sign-in | `admin.admin_command` checks lockout and existing sessions. `admin.password_entered` attempts to delete the message and calls `admin_auth.try_login` |
| С-6 and С-7, catalog editing | `admin.exhibit_id` calls `catalog.open_exhibit`, which checks SQLite before fetching Met data and downloading the photo. `admin.card_action` and `admin.rename_exhibit` handle edits through `catalog.change` |
| С-8, hide and restore | `catalog.change` changes visibility immediately and preserves existing finds |
| С-9, CSV and statistics | `admin.export_catalog` sends the CSV from `catalog.export_csv`. `admin.show_stats` sends the report from `stats.summary` |
| С-10, logout and expiry | `admin.logout` ends the session. On the first admin action after expiry, `AdminMiddleware` removes the session and the reply keyboard |

## 2. Milestones

| Milestone | Status | Scope |
|---|---|---|
| M0, scaffold | Implemented | Pinned dependencies, environment configuration, SQLite schema and pytest setup |
| M1, game logic | Implemented | Shovel regeneration and spending, outcome probabilities, rarity fallback, finds and dig log |
| M2, player commands | Implemented | Player menus and commands, registration, group replies and photo caching |
| M3, museum | Implemented | Private lists, group summaries and deep links |
| M4, admin login | Implemented | Private sign-in and logout, bcrypt, persistent lockout, sessions and credential rotation |
| M5, catalog editor | Implemented | Met import, local photo storage, date translation, revision checks, drafts, publication, hide and restore |
| M6, CSV and statistics | Implemented | CSV export, statistics report and login counters (ФТ-39–ФТ-41) |
| M7, content | Included in the repository | 60 exhibits with 60 bundled photos, 15 exhibits per region with 9 Common, 4 Rare and 2 Legendary. Four jokes and one collapse illustration |
| M8, operations and acceptance | Scripts and configuration ready, live acceptance pending | Load benchmark, backup rotation, systemd unit, cron entry and deployment instructions are in the repo. VPS operation and live Telegram checks still need verification |

## 3. Recorded decisions

The numbers below match the existing references in the code.

1. **Rarity fallback.** Check lower rarities from nearest to lowest, then higher ones from nearest to highest. If no published, visible exhibit is available, award a joke. Log the outcome the player received.
2. **Replay hint.** Display remaining shovels and «Копать ещё: /dig или /deep» on exhibits, jokes and collapse.
3. **Group commands.** Accept a bare command when Telegram delivers it. Ignore commands addressed to other bots.
4. **Direct exhibit links.** Any player can open a published exhibit card, including a hidden exhibit. The group museum button opens the collection of the person who taps it.
5. **Museum pagination.** Split at region boundaries where possible. Continue long regions in subsequent messages with continuous numbering.
6. **Museum sorting.** Within a region, sort by first find date, with exhibit ID as the tie-breaker.
7. **Offline photos.** Bundle seed photos and download new Met photos before inserting their catalog rows. On a cache miss or rejected Telegram photo ID, try the local JPEG. Use `scripts/seed_db.py --backfill-media` to recover missing photos for older imports while the Met site is reachable.
8. **Met metadata.** Apply the date patterns in SOW Table №14. An unrecognized date is stored in the original language and marked on the admin card. Admins may translate imported titles manually.
9. **CSV.** Use UTF-8 with BOM, semicolons and the display labels for region and rarity. Export published values for published entries and current values for unpublished entries.
10. **Stale cards.** Carry the exhibit revision in each callback. A revision mismatch refreshes the card and requires another click, including for region and rarity changes. Rename checks the revision again when text is submitted.
11. **Password prompt.** Wait five minutes. A command cancels the prompt and is handled normally.
12. **Lockout.** Count failures after the last successful login. Three failures within 60 minutes trigger a 60-minute lockout from the third failure. The exact boundary still needs the fix below.
13. **Expiry notice.** Show the notice once for an expired session record and remove the record and keyboard. Users without a session record receive no sign-in hint from the admin buttons.
14. **Time.** Store UTC timestamps and use Moscow time for the session expiry display and CSV filename date. Statistics use rolling seven-day and 24-hour windows.
15. **Rate limits.** Retry group responses after Telegram's requested delay. Check the SOW latency targets in an unthrottled run and test delayed delivery separately.
16. **Message deletion.** Attempt to delete a password message immediately and ask the admin to remove it manually if Telegram rejects the deletion. During a rename, send the updated card even if Telegram rejects deletion of one of the old messages.
17. **Content.** Ship 60 starting exhibits, four illustrated jokes and one collapse illustration. The content milestone deadline remains in SOW §10.
18. **Registration and visibility.** Count `/help` as a game command for registration. Refresh the username and last-seen time on handled player commands. The hide and restore actions apply to published exhibits.

## 4. Open review findings

| Priority | Remaining work |
|---|---|
| P2 | Make the password script reject slash-prefixed passwords. The login handler treats them as commands and leaves the message in the chat. |
| P2 | Handle group commands sent on behalf of a chat before registering or spending for a synthetic Telegram sender. This currently lets anonymous senders share a shovel balance and collection. |
| P2 | Deliver a committed dig result if the original group message disappears before a delayed reply. A local simulation left the shovel spent and the result undelivered. |
| P3 | Make the failure count and lockout use the same 60-minute boundary. At exactly 60 minutes, one path reports an attempt remaining and the other reports a lockout. |

## 5. Verification and acceptance

### Local results

- `python -m pytest` passed all 188 tests on Python 3.13.
- `python scripts/load_test.py` recorded 100,000 digs by 1,000 players in a temporary SQLite database. Average times were 0.44 ms for a dig, 0.12 ms for a museum and 0.91 ms for statistics. The SOW limit is 100 ms per operation on average.
- A fresh seed added 60 published exhibits and a second run added zero duplicates. Four backup runs retained three snapshots. The latest passed the SQLite integrity check and contained all 60 photos.

### Live acceptance still to verify

- Deploy to the VPS and verify automatic recovery within five minutes of stopping the process. Confirm that cron produces three daily snapshots and restore one on a test instance.
- Run С-1–С-10 in Telegram on iOS, Android, Desktop and Web. Use two accounts and a group to check group replies, individual balances and museums, and all private admin controls.
- Measure end-to-end latency with 20 concurrent players. Separately check delayed group responses after rate limiting.
- With Met API and CDN access unavailable, check the first send from a local JPEG with an empty Telegram photo ID, the next send using the cached ID, and the error shown when importing a new exhibit.
- Verify that group `/admin` receives no reply, admin buttons require a valid private session, and a lockout survives restart. Review the logs and database for password or arbitrary message text.
- Complete the image source checks in SOW Table №7.
