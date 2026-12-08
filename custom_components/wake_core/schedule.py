"""Computing alarm occurrences in local time, DST included."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta, tzinfo

from .models import Alarm

# Two weeks always contain the next match even when one occurrence is skipped.
_SEARCH_DAYS = 15


def localize(day: date, at: time, tz: tzinfo) -> datetime:
    """Return the UTC instant of a wall-clock time on a given day.

    A time that does not exist because of the spring DST change is moved
    forward by the size of the gap (02:30 becomes 03:30). A time that occurs
    twice in autumn resolves to its first occurrence.
    """
    wall = datetime.combine(day, at.replace(tzinfo=None), tzinfo=tz)
    return wall.astimezone(UTC)


def is_in_past(alarm: Alarm, now: datetime, tz: tzinfo) -> bool:
    """Return True for a one-time alarm whose date and time have passed."""
    return alarm.date is not None and localize(alarm.date, alarm.time, tz) <= now


def is_occurrence(alarm: Alarm, moment: datetime, tz: tzinfo) -> bool:
    """Return True when `moment` is an occurrence of the alarm's schedule."""
    return next_occurrence(alarm, moment - timedelta(microseconds=1), tz) == moment


def next_occurrence(
    alarm: Alarm,
    after: datetime,
    tz: tzinfo,
    skip: datetime | None = None,
) -> datetime | None:
    """Return the first occurrence strictly after `after`, or None.

    `skip` is an occurrence to leave out, used by "skip next".
    """
    if alarm.date is not None:
        occurrence = localize(alarm.date, alarm.time, tz)
        if occurrence > after and occurrence != skip:
            return occurrence
        return None

    # Start a day early: a DST gap can push the previous day's time past midnight.
    start = after.astimezone(tz).date() - timedelta(days=1)
    for offset in range(_SEARCH_DAYS + 1):
        day = start + timedelta(days=offset)
        if alarm.days and day.weekday() not in alarm.days:
            continue
        occurrence = localize(day, alarm.time, tz)
        if occurrence <= after or occurrence == skip:
            continue
        return occurrence
    return None
