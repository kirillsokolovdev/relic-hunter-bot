from datetime import datetime, timedelta, timezone

from bot.services.shovels import minutes_until, recalc

NOW = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)


def minutes_ago(minutes: int) -> datetime:
    return NOW - timedelta(minutes=minutes)


def test_full_stock_stays_full_and_tick_is_now():
    shovels, tick = recalc(10, minutes_ago(500), NOW)
    assert shovels == 10
    assert tick == NOW


def test_less_than_30_minutes_adds_nothing():
    shovels, tick = recalc(3, minutes_ago(29), NOW)
    assert shovels == 3
    assert tick == minutes_ago(29)


def test_partial_tick_keeps_the_remainder():
    # 45 minutes: one shovel, and the tick moves by 30 minutes only.
    shovels, tick = recalc(3, minutes_ago(45), NOW)
    assert shovels == 4
    assert tick == minutes_ago(15)


def test_several_ticks():
    shovels, tick = recalc(2, minutes_ago(100), NOW)
    assert shovels == 5
    assert tick == minutes_ago(10)


def test_stock_is_capped_at_10_and_tick_is_now():
    shovels, tick = recalc(3, minutes_ago(600), NOW)
    assert shovels == 10
    assert tick == NOW


def test_empty_stock_is_full_after_5_hours():
    shovels, _ = recalc(0, minutes_ago(299), NOW)
    assert shovels == 9
    shovels, _ = recalc(0, minutes_ago(300), NOW)
    assert shovels == 10


def test_clock_going_back_does_not_take_shovels():
    future_tick = NOW + timedelta(minutes=40)
    shovels, tick = recalc(4, future_tick, NOW)
    assert shovels == 4
    assert tick == future_tick


def test_spending_from_full_stock_starts_regen_from_now():
    # Full stock: the tick is "now". After spending 1, the next shovel comes in 30 minutes.
    shovels, tick = recalc(10, minutes_ago(1000), NOW)
    shovels = shovels - 1
    assert minutes_until(10, shovels, tick, NOW) == 30


def test_minutes_until_example_from_sow():
    # ФТ-11: «Нужно 3 🪏, у вас 1. Хватит через 52 мин».
    assert minutes_until(3, 1, minutes_ago(8), NOW) == 52


def test_minutes_until_is_zero_when_enough():
    assert minutes_until(3, 5, minutes_ago(8), NOW) == 0


def test_minutes_until_rounds_up():
    tick = NOW - timedelta(minutes=29, seconds=30)
    assert minutes_until(1, 0, tick, NOW) == 1
