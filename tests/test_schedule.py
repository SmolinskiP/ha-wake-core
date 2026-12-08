"""Tests for occurrence computation."""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from custom_components.wake_core.models import Alarm
from custom_components.wake_core.schedule import is_in_past, localize, next_occurrence

TZ = ZoneInfo("Europe/Warsaw")
WEEKDAYS = frozenset(range(5))


def utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


def local(*args: int) -> datetime:
    return datetime(*args, tzinfo=TZ)


def alarm(**kwargs) -> Alarm:
    kwargs.setdefault("time", time(7, 0))
    return Alarm(id="a", name="Test", **kwargs)


def test_weekly_later_today() -> None:
    # Tuesday 2026-12-08, 06:00 local
    after = local(2026, 12, 8, 6, 0)
    assert next_occurrence(alarm(days=WEEKDAYS), after, TZ) == local(2026, 12, 8, 7, 0)


def test_weekly_skips_to_next_matching_day() -> None:
    # Friday 2026-12-11 after 07:00 -> Monday 2026-12-14
    after = local(2026, 12, 11, 7, 0)
    assert next_occurrence(alarm(days=WEEKDAYS), after, TZ) == local(2026, 12, 14, 7, 0)


def test_occurrence_equal_to_after_is_not_returned() -> None:
    after = local(2026, 12, 8, 7, 0)
    assert next_occurrence(alarm(days=WEEKDAYS), after, TZ) == local(2026, 12, 9, 7, 0)


def test_once_without_date_today_or_tomorrow() -> None:
    assert next_occurrence(alarm(), local(2026, 12, 8, 6, 0), TZ) == local(
        2026, 12, 8, 7, 0
    )
    assert next_occurrence(alarm(), local(2026, 12, 8, 8, 0), TZ) == local(
        2026, 12, 9, 7, 0
    )


def test_once_with_date() -> None:
    once = alarm(date=date(2026, 12, 24))
    assert next_occurrence(once, local(2026, 12, 8, 8, 0), TZ) == local(
        2026, 12, 24, 7, 0
    )
    assert next_occurrence(once, local(2026, 12, 25, 8, 0), TZ) is None


def test_skip_leaves_out_one_occurrence() -> None:
    after = local(2026, 12, 8, 6, 0)
    skip = local(2026, 12, 8, 7, 0)
    assert next_occurrence(alarm(days=WEEKDAYS), after, TZ, skip) == local(
        2026, 12, 9, 7, 0
    )


def test_daily_keeps_wall_time_across_dst() -> None:
    daily = alarm(days=frozenset(range(7)))
    before = next_occurrence(daily, local(2027, 3, 26, 8, 0), TZ)
    after = next_occurrence(daily, before, TZ)
    assert before == utc(2027, 3, 27, 6, 0)  # 07:00 CET
    assert after == utc(2027, 3, 28, 5, 0)  # 07:00 CEST
    assert after.astimezone(TZ).hour == 7


def test_spring_gap_moves_forward() -> None:
    # 2027-03-28 02:30 does not exist in Warsaw, clocks jump 02:00 -> 03:00
    result = localize(date(2027, 3, 28), time(2, 30), TZ)
    assert result == utc(2027, 3, 28, 1, 30)
    assert result.astimezone(TZ).time() == time(3, 30)


def test_autumn_overlap_fires_once() -> None:
    # 2026-10-25 02:30 happens twice in Warsaw; the first one is 00:30 UTC
    daily = alarm(time=time(2, 30), days=frozenset(range(7)))
    first = next_occurrence(daily, local(2026, 10, 25, 0, 0), TZ)
    assert first == utc(2026, 10, 25, 0, 30)
    second = next_occurrence(daily, first, TZ)
    assert second == utc(2026, 10, 26, 1, 30)


def test_gap_crossing_midnight_is_not_lost() -> None:
    # In Nuuk the 2026-03-28 23:30 Saturday alarm falls into the DST gap and
    # moves past midnight; it must still be found from Sunday 00:15.
    nuuk = ZoneInfo("America/Nuuk")
    saturday = alarm(time=time(23, 30), days=frozenset({5}))
    expected = localize(date(2026, 3, 28), time(23, 30), nuuk)
    after = datetime(2026, 3, 29, 0, 15, tzinfo=nuuk)
    assert expected == utc(2026, 3, 29, 1, 30)
    assert next_occurrence(saturday, after, nuuk) == expected


def test_is_in_past() -> None:
    once = alarm(date=date(2026, 12, 8))
    assert is_in_past(once, local(2026, 12, 8, 7, 1), TZ)
    assert not is_in_past(once, local(2026, 12, 8, 6, 59), TZ)
    assert not is_in_past(alarm(), local(2030, 1, 1, 0, 0), TZ)
