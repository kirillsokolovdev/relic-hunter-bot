"""Shovel math (SOW Formula №1)"""

import math
from datetime import datetime, timedelta

from bot.constants import MAX_SHOVELS, SHOVEL_REGEN_MINUTES

REGEN_PERIOD = timedelta(minutes=SHOVEL_REGEN_MINUTES)


def recalc(stored: int, last_tick: datetime, now: datetime) -> tuple[int, datetime]:
    """Return the current number of shovels and the new time of the last tick.

    L = min(10, L_stored + floor((t_now - t_last) / 30 min)).
    t_last moves forward by 30 min for every added shovel.
    With a full stock, t_last is the current time.
    """
    if stored >= MAX_SHOVELS:
        return MAX_SHOVELS, now

    gained = (now - last_tick) // REGEN_PERIOD
    # If the clock went backwards, do not take shovels away.
    if gained < 0:
        gained = 0

    shovels = stored + gained
    if shovels >= MAX_SHOVELS:
        return MAX_SHOVELS, now

    new_tick = last_tick + gained * REGEN_PERIOD
    return shovels, new_tick


def minutes_until(need: int, shovels: int, last_tick: datetime, now: datetime) -> int:
    """How many minutes until the player has 'need' shovels. 0 if they already have them.

    `shovels` and `last_tick` must already be recalculated with recalc().
    """
    if shovels >= need:
        return 0

    missing = need - shovels
    ready_at = last_tick + missing * REGEN_PERIOD
    seconds_left = (ready_at - now).total_seconds()
    # Round up, so the player never comes back a minute too early.
    return math.ceil(seconds_left / 60)
