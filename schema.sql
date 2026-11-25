-- Database tables (SOW Table №11).
-- All times are stored as UTC ISO strings, for example 2026-11-02T12:00:00+00:00.

CREATE TABLE IF NOT EXISTS users (
    telegram_id      INTEGER PRIMARY KEY,
    username         TEXT,
    shovels          INTEGER NOT NULL DEFAULT 10,
    last_shovel_tick TEXT    NOT NULL,
    created_at       TEXT    NOT NULL,
    last_seen_at     TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS artifacts (
    met_object_id INTEGER PRIMARY KEY,
    -- Published version that players see
    title         TEXT    NOT NULL,
    region        TEXT    CHECK (region IN ('egypt', 'greece', 'rome', 'mesopotamia')),
    rarity        TEXT    CHECK (rarity IN ('common', 'rare', 'legendary')),
    object_date   TEXT,
    image_url     TEXT    NOT NULL,
    museum_url    TEXT    NOT NULL,
    tg_file_id    TEXT,
    is_published  INTEGER NOT NULL DEFAULT 0,
    is_hidden     INTEGER NOT NULL DEFAULT 0,
    -- Admin draft; NULL means "not changed"
    draft_title   TEXT,
    draft_region  TEXT    CHECK (draft_region IN ('egypt', 'greece', 'rome', 'mesopotamia')),
    draft_rarity  TEXT    CHECK (draft_rarity IN ('common', 'rare', 'legendary')),
    added_at      TEXT    NOT NULL,
    updated_at    TEXT    NOT NULL,
    department    TEXT,
    date_untranslated INTEGER NOT NULL DEFAULT 0,
    revision      INTEGER NOT NULL DEFAULT 0,
    CHECK (is_published = 0 OR (region IS NOT NULL AND rarity IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS finds (
    user_id       INTEGER NOT NULL REFERENCES users (telegram_id),
    met_object_id INTEGER NOT NULL REFERENCES artifacts (met_object_id),
    found_at      TEXT    NOT NULL,
    PRIMARY KEY (user_id, met_object_id)
);

-- A log: no primary key, rows are only added and counted.
CREATE TABLE IF NOT EXISTS digs (
    user_id    INTEGER NOT NULL REFERENCES users (telegram_id),
    command    TEXT    NOT NULL CHECK (command IN ('dig', 'deep')),
    outcome    TEXT    NOT NULL CHECK (outcome IN ('common', 'rare', 'legendary', 'joke', 'collapse')),
    created_at TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_sessions (
    telegram_id INTEGER PRIMARY KEY,
    expires_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_credentials (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    fingerprint TEXT    NOT NULL
);

-- A log: no primary key, rows are only added and counted.
CREATE TABLE IF NOT EXISTS admin_login_attempts (
    telegram_id  INTEGER NOT NULL,
    attempted_at TEXT    NOT NULL,
    success      INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_digs_created_at ON digs (created_at);
CREATE INDEX IF NOT EXISTS idx_finds_met_object_id ON finds (met_object_id);
