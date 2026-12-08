"""Tests for the alarm state machine."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.wake_core.const import AlarmStatus, EventType, Reason
from custom_components.wake_core.engine import AlarmEngine
from custom_components.wake_core.models import Alarm, AlarmState

TZ = ZoneInfo("Europe/Warsaw")
EVERY_DAY = frozenset(range(7))
# Tuesday 2026-12-08 06:00 local
START = datetime(2026, 12, 8, 6, 0, tzinfo=TZ).astimezone(UTC)
SEVEN = datetime(2026, 12, 8, 7, 0, tzinfo=TZ).astimezone(UTC)


def make_alarm(alarm_id: str = "a", **kwargs) -> Alarm:
    kwargs.setdefault("time", time(7, 0))
    kwargs.setdefault("days", EVERY_DAY)
    kwargs.setdefault("ring_duration", 180)
    return Alarm(id=alarm_id, name=f"Alarm {alarm_id}", **kwargs)


def engine_with(*alarms: Alarm) -> AlarmEngine:
    engine = AlarmEngine(TZ)
    engine.load(alarms, {}, START)
    return engine


def kinds(events) -> list[tuple[EventType, Reason, int]]:
    return [(e.type, e.reason, e.attempt) for e in events]


def test_rings_at_scheduled_time() -> None:
    engine = engine_with(make_alarm())
    assert engine.next_wakeup() == SEVEN
    assert engine.tick(SEVEN - timedelta(seconds=1)) == []

    events = engine.tick(SEVEN)
    assert kinds(events) == [(EventType.RINGING, Reason.SCHEDULED, 1)]
    assert events[0].occurrence == SEVEN
    state = engine.state("a")
    assert state.status is AlarmStatus.RINGING
    assert state.next_trigger == SEVEN + timedelta(minutes=3)


def test_timeout_without_pause_rings_again() -> None:
    engine = engine_with(make_alarm())
    engine.tick(SEVEN)
    events = engine.tick(SEVEN + timedelta(minutes=3))
    assert kinds(events) == [(EventType.RINGING, Reason.TIMEOUT, 2)]


def test_timeout_with_pause_snoozes_then_rings() -> None:
    engine = engine_with(make_alarm(repeat_interval=120))
    engine.tick(SEVEN)
    t = SEVEN + timedelta(minutes=3)
    assert kinds(engine.tick(t)) == [(EventType.SNOOZED, Reason.TIMEOUT, 1)]
    assert engine.state("a").next_trigger == t + timedelta(minutes=2)
    assert kinds(engine.tick(t + timedelta(minutes=2))) == [
        (EventType.RINGING, Reason.SNOOZE_END, 2)
    ]


def test_missed_after_max_attempts_and_rescheduled() -> None:
    engine = engine_with(make_alarm(max_attempts=2))
    engine.tick(SEVEN)
    engine.tick(SEVEN + timedelta(minutes=3))
    events = engine.tick(SEVEN + timedelta(minutes=6))
    assert kinds(events) == [(EventType.MISSED, Reason.MAX_ATTEMPTS, 2)]
    state = engine.state("a")
    assert state.status is AlarmStatus.IDLE
    assert state.next_trigger == SEVEN + timedelta(days=1)


def test_manual_snooze() -> None:
    engine = engine_with(make_alarm(snooze_minutes=9))
    engine.tick(SEVEN)
    t = SEVEN + timedelta(minutes=1)
    events = engine.snooze("a", t, source="card")
    assert kinds(events) == [(EventType.SNOOZED, Reason.MANUAL, 1)]
    assert events[0].source == "card"
    assert engine.state("a").next_trigger == t + timedelta(minutes=9)
    assert engine.snooze("a", t) == []


def test_snooze_minutes_override() -> None:
    engine = engine_with(make_alarm())
    engine.tick(SEVEN)
    engine.snooze("a", SEVEN, minutes=2)
    assert engine.state("a").next_trigger == SEVEN + timedelta(minutes=2)


def test_dismiss_all_includes_snoozed() -> None:
    engine = engine_with(make_alarm("a"), make_alarm("b", repeat_interval=60))
    engine.tick(SEVEN)
    engine.snooze("b", SEVEN)
    events = engine.dismiss(None, SEVEN + timedelta(seconds=30), source="voice")
    assert sorted(e.alarm_id for e in events) == ["a", "b"]
    assert all(e.type is EventType.DISMISSED and e.source == "voice" for e in events)
    assert all(not engine.state(i).active for i in ("a", "b"))


def test_dismiss_idle_does_nothing() -> None:
    engine = engine_with(make_alarm())
    assert engine.dismiss("a", START) == []


def test_once_alarm_turns_off_after_dismiss() -> None:
    engine = engine_with(make_alarm(days=frozenset()))
    engine.tick(SEVEN)
    engine.dismiss("a", SEVEN)
    state = engine.state("a")
    assert not state.enabled
    assert state.next_trigger is None


def test_once_alarm_with_past_date_turns_off() -> None:
    engine = engine_with(make_alarm(days=frozenset(), date=date(2026, 12, 1)))
    assert not engine.state("a").enabled


def test_catchup_within_window_rings() -> None:
    engine = engine_with(make_alarm())
    events = engine.tick(SEVEN + timedelta(minutes=5))
    assert kinds(events) == [(EventType.RINGING, Reason.SCHEDULED, 1)]


def test_overdue_beyond_window_is_missed() -> None:
    engine = engine_with(make_alarm())
    events = engine.tick(SEVEN + timedelta(minutes=30))
    assert kinds(events) == [(EventType.MISSED, Reason.OVERDUE, 0)]
    assert engine.state("a").next_trigger == SEVEN + timedelta(days=1)


def test_skip_next_and_resume() -> None:
    engine = engine_with(make_alarm())
    engine.set_skip_next("a", True, START)
    assert engine.state("a").skipped == SEVEN
    assert engine.state("a").next_trigger == SEVEN + timedelta(days=1)
    engine.set_skip_next("a", False, START)
    assert engine.state("a").next_trigger == SEVEN


def test_skip_is_cleared_after_it_passes() -> None:
    engine = engine_with(make_alarm())
    engine.set_skip_next("a", True, START)
    tomorrow = SEVEN + timedelta(days=1)
    engine.tick(tomorrow)
    engine.dismiss("a", tomorrow)
    state = engine.state("a")
    assert state.skipped is None
    assert state.next_trigger == SEVEN + timedelta(days=2)


def test_skip_next_while_ringing_skips_following_occurrence() -> None:
    engine = engine_with(make_alarm())
    engine.tick(SEVEN)
    engine.set_skip_next("a", True, SEVEN)
    engine.dismiss("a", SEVEN + timedelta(minutes=1))
    assert engine.state("a").next_trigger == SEVEN + timedelta(days=2)


def test_skip_next_on_once_alarm_turns_it_off() -> None:
    engine = engine_with(make_alarm(days=frozenset()))
    engine.set_skip_next("a", True, START)
    assert not engine.state("a").enabled


def test_disable_while_ringing_dismisses() -> None:
    engine = engine_with(make_alarm())
    engine.tick(SEVEN)
    events = engine.set_enabled("a", False, SEVEN)
    assert kinds(events) == [(EventType.DISMISSED, Reason.DISABLED, 1)]
    assert engine.state("a").next_trigger is None
    engine.set_enabled("a", True, SEVEN + timedelta(minutes=1))
    assert engine.state("a").next_trigger == SEVEN + timedelta(days=1)


def test_remove_while_ringing_dismisses() -> None:
    engine = engine_with(make_alarm())
    engine.tick(SEVEN)
    events = engine.remove_alarm("a")
    assert kinds(events) == [(EventType.DISMISSED, Reason.REMOVED, 1)]
    assert "a" not in engine.alarms
    assert engine.next_wakeup() is None


def test_edit_reschedules_idle_alarm() -> None:
    engine = engine_with(make_alarm())
    engine.set_alarm(make_alarm(time=time(6, 30)), START)
    assert engine.next_wakeup() == SEVEN - timedelta(minutes=30)


def test_reload_with_new_config_reschedules() -> None:
    engine = engine_with(make_alarm())
    states = engine.states()
    reloaded = AlarmEngine(TZ)
    reloaded.load([make_alarm(time=time(6, 30))], states, START)
    assert reloaded.next_wakeup() == SEVEN - timedelta(minutes=30)


def test_restart_mid_ringing_continues() -> None:
    engine = engine_with(make_alarm())
    engine.tick(SEVEN)
    stored = {k: v.to_dict() for k, v in engine.states().items()}

    restarted = AlarmEngine(TZ)
    restarted.load(
        [make_alarm()],
        {k: AlarmState.from_dict(v) for k, v in stored.items()},
        SEVEN + timedelta(minutes=4),
    )
    events = restarted.tick(SEVEN + timedelta(minutes=4))
    assert kinds(events) == [(EventType.RINGING, Reason.TIMEOUT, 2)]


def test_restart_long_after_ringing_reports_missed() -> None:
    engine = engine_with(make_alarm())
    engine.tick(SEVEN)
    restarted = AlarmEngine(TZ)
    later = SEVEN + timedelta(hours=2)
    restarted.load([make_alarm()], engine.states(), later)
    events = restarted.tick(later)
    assert kinds(events) == [(EventType.MISSED, Reason.OVERDUE, 1)]
    assert not restarted.state("a").active


def test_occurrence_during_active_cycle_is_ignored() -> None:
    engine = engine_with(make_alarm())
    engine.tick(SEVEN)
    engine.snooze("a", SEVEN, minutes=60 * 25)
    assert engine.tick(SEVEN + timedelta(days=1)) == []
    assert engine.state("a").status is AlarmStatus.SNOOZED


def test_next_alarm_picks_earliest_idle() -> None:
    engine = engine_with(make_alarm("a"), make_alarm("b", time=time(6, 45)))
    alarm, when = engine.next_alarm()
    assert alarm.id == "b"
    assert when == SEVEN - timedelta(minutes=15)


def test_state_roundtrip() -> None:
    state = AlarmState(
        enabled=False,
        status=AlarmStatus.SNOOZED,
        attempt=3,
        occurrence=SEVEN,
        next_trigger=SEVEN + timedelta(minutes=9),
        skipped=SEVEN + timedelta(days=1),
    )
    assert AlarmState.from_dict(state.to_dict()) == state


def test_alarm_config_roundtrip() -> None:
    alarm = make_alarm(days=frozenset({0, 4}), tag="gentle", volume=40)
    assert Alarm.from_config("a", alarm.to_config()) == alarm


@pytest.mark.parametrize(
    "kwargs",
    [
        {"name": ""},
        {"days": frozenset({7})},
        {"days": frozenset({1}), "date": date(2026, 12, 24)},
        {"ring_duration": 0},
        {"repeat_interval": -1},
        {"snooze_minutes": 0},
        {"max_attempts": 0},
        {"volume": 101},
    ],
)
def test_invalid_config_rejected(kwargs) -> None:
    base = {"id": "a", "name": "x", "time": time(7, 0)}
    with pytest.raises(ValueError):
        Alarm(**(base | kwargs))


def test_double_skip_is_idempotent() -> None:
    engine = engine_with(make_alarm())
    engine.set_skip_next("a", True, START)
    engine.set_skip_next("a", True, START)
    assert engine.state("a").skipped == SEVEN
    assert engine.next_wakeup() == SEVEN


def test_skip_clears_at_skipped_time() -> None:
    engine = engine_with(make_alarm())
    engine.set_skip_next("a", True, START)
    assert engine.next_wakeup() == SEVEN
    assert engine.tick(SEVEN) == []
    state = engine.state("a")
    assert state.skipped is None
    assert state.next_trigger == SEVEN + timedelta(days=1)


def test_skip_on_disabled_alarm() -> None:
    engine = engine_with(make_alarm())
    engine.set_enabled("a", False, START)
    engine.set_skip_next("a", True, START)
    assert engine.state("a").skipped == SEVEN
    engine.set_enabled("a", True, START)
    assert engine.state("a").next_trigger == SEVEN + timedelta(days=1)


def test_edit_drops_skip_of_old_schedule() -> None:
    engine = engine_with(make_alarm())
    engine.set_skip_next("a", True, START)
    engine.set_alarm(make_alarm(time=time(6, 30)), START)
    state = engine.state("a")
    assert state.skipped is None
    assert state.next_trigger == SEVEN - timedelta(minutes=30)


def test_multi_day_outage_catches_up_recent_occurrence() -> None:
    engine = engine_with(make_alarm())
    stored = engine.states()
    back = SEVEN + timedelta(days=1, minutes=5)
    restarted = AlarmEngine(TZ)
    restarted.load([make_alarm()], stored, back)
    events = restarted.tick(back)
    assert kinds(events) == [
        (EventType.MISSED, Reason.OVERDUE, 0),
        (EventType.RINGING, Reason.SCHEDULED, 1),
    ]
    assert events[1].occurrence == SEVEN + timedelta(days=1)


def test_reload_ignores_overdue_trigger_of_old_schedule() -> None:
    engine = engine_with(make_alarm())
    stored = engine.states()
    reloaded = AlarmEngine(TZ)
    now = SEVEN + timedelta(minutes=1)
    reloaded.load([make_alarm(time=time(8, 0))], stored, now)
    assert reloaded.tick(now) == []
    assert reloaded.next_wakeup() == SEVEN + timedelta(hours=1)


def test_once_alarm_edited_while_ringing_stays_on() -> None:
    engine = engine_with(make_alarm(days=frozenset()))
    engine.tick(SEVEN)
    engine.set_alarm(make_alarm(days=frozenset(), date=date(2026, 12, 9)), SEVEN)
    engine.dismiss("a", SEVEN + timedelta(minutes=1))
    state = engine.state("a")
    assert state.enabled
    assert state.next_trigger == SEVEN + timedelta(days=1)


def test_once_alarm_reenabled_by_new_date() -> None:
    engine = engine_with(make_alarm(days=frozenset()))
    engine.tick(SEVEN)
    engine.dismiss("a", SEVEN)
    assert not engine.state("a").enabled
    engine.set_alarm(make_alarm(days=frozenset(), date=date(2026, 12, 20)), SEVEN)
    state = engine.state("a")
    assert state.enabled
    assert state.next_trigger == SEVEN + timedelta(days=12)


def test_recurring_turned_once_while_ringing_keeps_next() -> None:
    engine = engine_with(make_alarm())
    engine.tick(SEVEN)
    engine.set_alarm(make_alarm(days=frozenset(), date=date(2026, 12, 9)), SEVEN)
    engine.dismiss("a", SEVEN)
    assert engine.state("a").next_trigger == SEVEN + timedelta(days=1)


def test_time_parsing_accepts_unpadded_hour() -> None:
    alarm = Alarm.from_config("a", {"name": " Work ", "time": "7:05", "tag": " "})
    assert alarm.time == time(7, 5)
    assert alarm.name == "Work"
    assert alarm.tag is None


def test_media_player_requires_content() -> None:
    with pytest.raises(ValueError):
        make_alarm(media_player="media_player.bedroom")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"ring_duration": 7201},
        {"repeat_interval": 7201},
        {"snooze_minutes": 121},
        {"max_attempts": 101},
    ],
)
def test_upper_bounds(kwargs) -> None:
    with pytest.raises(ValueError):
        make_alarm(**kwargs)


def test_rename_keeps_due_trigger() -> None:
    engine = engine_with(make_alarm())
    just_after = SEVEN + timedelta(seconds=1)
    engine.set_alarm(Alarm(id="a", name="Renamed", time=time(7, 0), days=EVERY_DAY), just_after)
    assert engine.state("a").next_trigger == SEVEN
    assert kinds(engine.tick(just_after)) == [(EventType.RINGING, Reason.SCHEDULED, 1)]


def test_catch_up_respects_skip() -> None:
    engine = engine_with(make_alarm())
    engine.tick(SEVEN)
    engine.set_skip_next("a", True, SEVEN)
    stored = engine.states()
    back = SEVEN + timedelta(days=1, minutes=5)
    restarted = AlarmEngine(TZ)
    restarted.load([make_alarm()], stored, back)
    events = restarted.tick(back)
    assert kinds(events) == [(EventType.MISSED, Reason.OVERDUE, 1)]
    assert restarted.state("a").next_trigger == SEVEN + timedelta(days=2)
    assert restarted.state("a").skipped is None
