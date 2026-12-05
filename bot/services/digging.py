"""Digging: choose the outcome (SOW Table №1), choose the exhibit (ФТ-12), save the result."""

import random
from dataclasses import dataclass
from datetime import datetime

import aiosqlite

from bot import repository
from bot.constants import DIG_COST, OUTCOME_CHANCES, RARITIES, RARITY_FALLBACK_ORDER
from bot.services import shovels as shovel_math


@dataclass
class DigResult:
    enough_shovels: bool
    cost: int
    # Shovels left after the dig, or the current number if there were not enough
    shovels: int
    # Minutes until the player has enough shovels; 0 when enough_shovels is True
    minutes_to_wait: int = 0
    # "common", "rare", "legendary", "joke" or "collapse"; None if the dig did not happen
    outcome: str | None = None
    # The found exhibit; None for a joke or a collapse
    artifact: aiosqlite.Row | None = None
    # True if the exhibit was already in the player's museum (ФТ-13)
    is_duplicate: bool = False


def roll_outcome(command: str, rng: random.Random) -> str:
    """Pick an outcome with the chances from Table №1."""
    roll = rng.randint(1, 100)
    total = 0
    for outcome, chance in OUTCOME_CHANCES[command]:
        total += chance
        if roll <= total:
            return outcome
    raise ValueError(f"Chances for {command} add up to less than 100")


async def pick_artifact(db: aiosqlite.Connection, rarity: str) -> aiosqlite.Row | None:
    """A random exhibit of this rarity. If there is none, try the other rarities (ФТ-12).

    Returns None when no published, visible exhibit is available.
    """
    for candidate_rarity in RARITY_FALLBACK_ORDER[rarity]:
        artifact = await repository.random_artifact_by_rarity(db, candidate_rarity)
        if artifact is not None:
            return artifact
    return None


async def dig(
    db: aiosqlite.Connection,
    user_id: int,
    command: str,
    now: datetime,
    rng: random.Random | None = None,
    unlimited: bool = False,
) -> DigResult:
    """Spend shovels and dig once. `command` is "dig" or "deep".

    The player must already be registered. Everything happens in one transaction,
    so two quick /dig commands cannot spend the same shovel twice.

    If `unlimited` is True (testing), shovels are not checked or spent
    and the player's shovel data is not changed. The dig itself works as usual.
    """
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware (UTC)")
    if rng is None:
        rng = random.Random()
    cost = DIG_COST[command]

    async with repository.transaction(db):
        user = await repository.get_user(db, user_id)
        if user is None:
            raise ValueError(f"User {user_id} is not registered")

        last_tick = datetime.fromisoformat(user["last_shovel_tick"])
        shovels, last_tick = shovel_math.recalc(user["shovels"], last_tick, now)

        if not unlimited:
            # ФТ-11: not enough shovels, the dig does not happen.
            if shovels < cost:
                wait = shovel_math.minutes_until(cost, shovels, last_tick, now)
                return DigResult(enough_shovels=False, cost=cost, shovels=shovels, minutes_to_wait=wait)

            shovels = shovels - cost
            saved = await repository.update_shovels(
                db, user_id, user["shovels"], user["last_shovel_tick"], shovels, last_tick
            )
            if not saved:
                # Should never happen: the transaction lock keeps other digs out.
                raise RuntimeError("Shovels changed during the dig")

        outcome = roll_outcome(command, rng)
        artifact = None
        is_duplicate = False

        if outcome in RARITIES:
            artifact = await pick_artifact(db, outcome)
            if artifact is None:
                # No published, visible exhibit is available. Award a joke (PLAN.md, issue 1).
                outcome = "joke"
            else:
                # Log the rarity that the player actually got, not the rolled one.
                outcome = artifact["rarity"]
                is_new = await repository.add_find(db, user_id, artifact["met_object_id"], now)
                is_duplicate = not is_new

        await repository.log_dig(db, user_id, command, outcome, now)

    return DigResult(
        enough_shovels=True,
        cost=cost,
        shovels=shovels,
        outcome=outcome,
        artifact=artifact,
        is_duplicate=is_duplicate,
    )
