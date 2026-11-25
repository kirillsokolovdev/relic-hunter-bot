"""Admin login: password check, sessions and the lockout after wrong passwords (ФТ-22 - ФТ-27).

Rules (PLAN.md, issue 12):
- 3 wrong passwords within 60 minutes block login for 60 minutes, counted from the 3rd one.
- Only wrong passwords after the last correct one count.
"""

import asyncio
import hashlib
import math
from dataclasses import dataclass
from datetime import datetime, timedelta

import aiosqlite
import bcrypt

from bot import repository
from bot.constants import ADMIN_SESSION_HOURS, LOCKOUT_MINUTES, LOGIN_WINDOW_MINUTES, MAX_LOGIN_FAILURES


@dataclass
class LoginResult:
    ok: bool
    # Wrong passwords the admin may still send before the block (0 when blocked)
    attempts_left: int = 0
    # More than 0 means login is blocked for this many minutes
    minutes_blocked: int = 0
    # When the new session ends (only when ok is True)
    expires_at: datetime | None = None


async def sync_credentials(db: aiosqlite.Connection, password_hash: str) -> None:
    """Check the configured credential against the previous startup."""
    fingerprint = hashlib.sha256(password_hash.encode("utf-8")).hexdigest()
    await repository.sync_admin_credentials(db, fingerprint)


async def check_password(password: str, password_hash: str) -> bool:
    """Compare the password with the bcrypt hash from ADMIN_PASSWORD_HASH."""
    if password_hash == "":
        return False
    try:
        return await asyncio.to_thread(bcrypt.checkpw, password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


async def failures_since(
    db: aiosqlite.Connection, telegram_id: int, now: datetime, minutes: int
) -> list[datetime]:
    """Wrong passwords in the last `minutes` minutes that came after the last correct one."""
    since = now - timedelta(minutes=minutes)
    last_success = await repository.last_successful_login(db, telegram_id)
    if last_success is not None:
        last_success_time = datetime.fromisoformat(last_success)
        if last_success_time > since:
            since = last_success_time

    times = await repository.failed_attempts_since(db, telegram_id, since)
    failures = []
    for text in times:
        failures.append(datetime.fromisoformat(text))
    return failures


async def minutes_blocked(db: aiosqlite.Connection, telegram_id: int, now: datetime) -> int:
    """0 if the admin may log in. Otherwise the minutes left until the block ends (rounded up)."""
    # A block can only come from failures in the last window + lockout minutes.
    failures = await failures_since(db, telegram_id, now, LOGIN_WINDOW_MINUTES + LOCKOUT_MINUTES)
    if len(failures) < MAX_LOGIN_FAILURES:
        return 0

    # Nobody can send a password while blocked, so if there is a block, the latest
    # failure started it. Then it and the 2 failures before it fit into 60 minutes.
    latest = failures[-1]
    first_of_three = failures[-MAX_LOGIN_FAILURES]
    if latest - first_of_three > timedelta(minutes=LOGIN_WINDOW_MINUTES):
        return 0

    blocked_until = latest + timedelta(minutes=LOCKOUT_MINUTES)
    seconds_left = (blocked_until - now).total_seconds()
    if seconds_left <= 0:
        return 0
    return math.ceil(seconds_left / 60)


async def try_login(
    db: aiosqlite.Connection, telegram_id: int, password: str, password_hash: str, now: datetime
) -> LoginResult:
    """Check the password, save the attempt and start a session if it is correct."""
    minutes = await minutes_blocked(db, telegram_id, now)
    if minutes > 0:
        # A blocked admin's password is not checked and not counted.
        return LoginResult(ok=False, minutes_blocked=minutes)

    if await check_password(password, password_hash):
        expires_at = now + timedelta(hours=ADMIN_SESSION_HOURS)
        async with repository.transaction(db):
            await repository.add_login_attempt(db, telegram_id, True, now)
            await repository.save_admin_session(db, telegram_id, expires_at)
        return LoginResult(ok=True, expires_at=expires_at)

    await repository.add_login_attempt(db, telegram_id, False, now)
    failures = await failures_since(db, telegram_id, now, LOGIN_WINDOW_MINUTES)
    attempts_left = MAX_LOGIN_FAILURES - len(failures)
    if attempts_left <= 0:
        return LoginResult(ok=False, minutes_blocked=LOCKOUT_MINUTES)
    return LoginResult(ok=False, attempts_left=attempts_left)


async def session_state(db: aiosqlite.Connection, telegram_id: int, now: datetime) -> str:
    """"active", "expired" (the session row is there but too old) or "none"."""
    session = await repository.get_admin_session(db, telegram_id)
    if session is None:
        return "none"
    expires_at = datetime.fromisoformat(session["expires_at"])
    if now < expires_at:
        return "active"
    return "expired"


async def session_expires_at(db: aiosqlite.Connection, telegram_id: int) -> datetime | None:
    session = await repository.get_admin_session(db, telegram_id)
    if session is None:
        return None
    return datetime.fromisoformat(session["expires_at"])


async def end_session(db: aiosqlite.Connection, telegram_id: int) -> None:
    """Logout, or cleanup after the «Сессия истекла» message. Drafts are not touched (С-10)."""
    await repository.delete_admin_session(db, telegram_id)
