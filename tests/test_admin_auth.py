from datetime import datetime, timedelta, timezone

import bcrypt

from bot import repository
from bot.services import admin_auth

NOW = datetime(2026, 11, 14, 12, 0, tzinfo=timezone.utc)
ADMIN = 111
PASSWORD = "secret"
# rounds=4 is the fastest bcrypt setting, so the tests don't wait.
PASSWORD_HASH = bcrypt.hashpw(PASSWORD.encode("utf-8"), bcrypt.gensalt(rounds=4)).decode("utf-8")


def minutes_later(minutes: float) -> datetime:
    return NOW + timedelta(minutes=minutes)


async def login(db, password, now, user_id=ADMIN):
    return await admin_auth.try_login(db, user_id, password, PASSWORD_HASH, now)


async def fail_three_times(db, start: datetime):
    for i in range(3):
        await login(db, "wrong", start + timedelta(minutes=i))


# ---------- check_password ----------


async def test_check_password():
    assert await admin_auth.check_password(PASSWORD, PASSWORD_HASH) is True
    assert await admin_auth.check_password("wrong", PASSWORD_HASH) is False


async def test_empty_or_broken_hash_always_fails():
    assert await admin_auth.check_password(PASSWORD, "") is False
    assert await admin_auth.check_password(PASSWORD, "not a hash") is False


# ---------- login and lockout ----------


async def test_correct_password_starts_24_hour_session(db):
    result = await login(db, PASSWORD, NOW)
    assert result.ok is True
    assert result.expires_at == NOW + timedelta(hours=24)
    assert await admin_auth.session_state(db, ADMIN, NOW) == "active"


async def test_wrong_password_counts_down_attempts(db):
    first = await login(db, "wrong", NOW)
    assert first.ok is False
    assert first.attempts_left == 2
    second = await login(db, "wrong", minutes_later(1))
    assert second.attempts_left == 1
    assert await admin_auth.session_state(db, ADMIN, NOW) == "none"


async def test_third_failure_blocks_for_60_minutes(db):
    await login(db, "wrong", NOW)
    await login(db, "wrong", minutes_later(1))
    third = await login(db, "wrong", minutes_later(2))
    assert third.ok is False
    assert third.minutes_blocked == 60


async def test_blocked_admin_cannot_log_in_even_with_right_password(db):
    await fail_three_times(db, NOW)
    result = await login(db, PASSWORD, minutes_later(10))
    assert result.ok is False
    assert result.minutes_blocked == 52
    assert await admin_auth.session_state(db, ADMIN, minutes_later(10)) == "none"


async def test_block_ends_60_minutes_after_third_failure(db):
    # Failures at 0, 1 and 2 minutes: blocked until minute 62.
    await fail_three_times(db, NOW)
    assert await admin_auth.minutes_blocked(db, ADMIN, minutes_later(61.5)) == 1
    assert await admin_auth.minutes_blocked(db, ADMIN, minutes_later(62)) == 0
    result = await login(db, PASSWORD, minutes_later(62))
    assert result.ok is True


async def test_blocked_minutes_are_rounded_up(db):
    await fail_three_times(db, NOW)
    assert await admin_auth.minutes_blocked(db, ADMIN, minutes_later(2.5)) == 60


async def test_failures_older_than_60_minutes_do_not_count(db):
    # At minute 60.5 the failure at minute 0 is too old; the one at minute 1 still counts.
    await login(db, "wrong", NOW)
    await login(db, "wrong", minutes_later(1))
    result = await login(db, "wrong", minutes_later(60.5))
    assert result.minutes_blocked == 0
    assert result.attempts_left == 1


async def test_after_block_ends_all_attempts_are_back(db):
    await fail_three_times(db, NOW)
    result = await login(db, "wrong", minutes_later(62))
    assert result.minutes_blocked == 0
    assert result.attempts_left == 2


async def test_success_resets_the_count(db):
    await login(db, "wrong", NOW)
    await login(db, "wrong", minutes_later(1))
    await login(db, PASSWORD, minutes_later(2))
    result = await login(db, "wrong", minutes_later(3))
    assert result.attempts_left == 2


async def test_lockout_is_per_user(db):
    await fail_three_times(db, NOW)
    result = await login(db, PASSWORD, minutes_later(5), user_id=222)
    assert result.ok is True


async def test_lockout_survives_restart(tmp_path):
    path = tmp_path / "restart.db"
    db = await repository.connect(path)
    await repository.create_tables(db)
    await fail_three_times(db, NOW)
    await db.close()

    db = await repository.connect(path)
    try:
        assert await admin_auth.minutes_blocked(db, ADMIN, minutes_later(10)) == 52
    finally:
        await db.close()


# ---------- sessions ----------


async def test_session_state_none_active_expired(db):
    assert await admin_auth.session_state(db, ADMIN, NOW) == "none"
    await login(db, PASSWORD, NOW)
    assert await admin_auth.session_state(db, ADMIN, NOW + timedelta(hours=23, minutes=59)) == "active"
    assert await admin_auth.session_state(db, ADMIN, NOW + timedelta(hours=24)) == "expired"


async def test_session_expires_at(db):
    assert await admin_auth.session_expires_at(db, ADMIN) is None
    await login(db, PASSWORD, NOW)
    assert await admin_auth.session_expires_at(db, ADMIN) == NOW + timedelta(hours=24)


async def test_end_session(db):
    await login(db, PASSWORD, NOW)
    await admin_auth.end_session(db, ADMIN)
    assert await admin_auth.session_state(db, ADMIN, NOW) == "none"


async def test_logging_in_again_extends_the_session(db):
    await login(db, PASSWORD, NOW)
    await login(db, PASSWORD, minutes_later(60))
    assert await admin_auth.session_expires_at(db, ADMIN) == minutes_later(60) + timedelta(hours=24)


async def test_upgrading_revokes_sessions_without_changing_login_history(db):
    await login(db, PASSWORD, NOW)

    await admin_auth.sync_credentials(db, PASSWORD_HASH)

    assert await admin_auth.session_state(db, ADMIN, NOW) == "none"
    assert await repository.last_successful_login(db, ADMIN) == NOW.isoformat()


async def test_startup_revokes_sessions_when_password_hash_changes_or_is_removed(tmp_path):
    path = tmp_path / "credentials.db"
    db = await repository.connect(path)
    try:
        await repository.create_tables(db)
        await admin_auth.sync_credentials(db, PASSWORD_HASH)
        assert (await login(db, PASSWORD, NOW)).ok
    finally:
        await db.close()

    db = await repository.connect(path)
    try:
        await repository.create_tables(db)
        await admin_auth.sync_credentials(db, PASSWORD_HASH)
        assert await admin_auth.session_state(db, ADMIN, NOW) == "active"

        new_password = "new secret"
        new_hash = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt(rounds=4)).decode()
        await admin_auth.sync_credentials(db, new_hash)
        assert await admin_auth.session_state(db, ADMIN, NOW) == "none"
        assert (await admin_auth.try_login(db, ADMIN, new_password, new_hash, NOW)).ok

        await admin_auth.sync_credentials(db, "")
        assert await admin_auth.session_state(db, ADMIN, NOW) == "none"
    finally:
        await db.close()
