"""Alarm state machine.

idle --occurrence--> ringing --timeout--> snoozed --pause over--> ringing ...
ringing/snoozed --dismiss--> idle (dismissed event)
ringing --timeout at max_attempts--> idle (missed event)

The engine never reads the clock or sets timers itself. The caller passes
`now` (timezone-aware) to every method and calls `tick` at `next_wakeup()`.
Every method returns the events it produced.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta, tzinfo

from .const import CATCHUP_WINDOW, AlarmStatus, EventType, Reason
from .models import Alarm, AlarmEvent, AlarmState
from .schedule import is_occurrence, next_occurrence

# A single tick handles at most an overdue occurrence followed by a catch-up ring.
_MAX_STEPS_PER_TICK = 3


class AlarmEngine:
    """Keeps every alarm and its runtime state."""

    def __init__(self, tz: tzinfo, catchup: timedelta = CATCHUP_WINDOW) -> None:
        """Initialize the engine."""
        self._tz = tz
        self._catchup = catchup
        self._alarms: dict[str, Alarm] = {}
        self._states: dict[str, AlarmState] = {}

    @property
    def alarms(self) -> Mapping[str, Alarm]:
        """Return all alarms by id."""
        return self._alarms

    def state(self, alarm_id: str) -> AlarmState:
        """Return the runtime state of an alarm."""
        return self._states[alarm_id]

    def states(self) -> dict[str, AlarmState]:
        """Return all runtime states by id."""
        return dict(self._states)

    def load(
        self,
        alarms: Iterable[Alarm],
        states: Mapping[str, AlarmState],
        now: datetime,
    ) -> None:
        """Load alarms with their persisted states after a (re)start.

        Idle alarms are rescheduled from the current configuration, except an
        occurrence of the current schedule that passed while Home Assistant
        was down: it is kept so that `tick(now)`, called next, can still ring
        it within the catch-up window or report it as missed.
        """
        self._alarms = {alarm.id: alarm for alarm in alarms}
        self._states = {
            alarm_id: states.get(alarm_id) or AlarmState() for alarm_id in self._alarms
        }
        for alarm_id, state in self._states.items():
            alarm = self._alarms[alarm_id]
            self._validate_skip(alarm, state)
            trigger = state.next_trigger
            overdue = (
                trigger is not None
                and trigger <= now
                and is_occurrence(alarm, trigger, self._tz)
            )
            if state.status is AlarmStatus.IDLE and not overdue:
                self._reschedule(alarm, state, now)

    def set_alarm(self, alarm: Alarm, now: datetime) -> None:
        """Add a new alarm or replace the configuration of an existing one."""
        previous = self._alarms.get(alarm.id)
        state = self._states.setdefault(alarm.id, AlarmState())
        self._alarms[alarm.id] = alarm
        if previous is not None and alarm.is_once and _schedule_changed(previous, alarm):
            state.enabled = True
        self._validate_skip(alarm, state)
        if not state.active and (previous is None or _schedule_changed(previous, alarm)):
            self._reschedule(alarm, state, now)

    def remove_alarm(self, alarm_id: str) -> list[AlarmEvent]:
        """Remove an alarm, dismissing it first when it is active."""
        events: list[AlarmEvent] = []
        alarm = self._alarms[alarm_id]
        state = self._states[alarm_id]
        if state.active:
            events.append(self._event(alarm, state, EventType.DISMISSED, Reason.REMOVED))
        del self._alarms[alarm_id]
        del self._states[alarm_id]
        return events

    def set_enabled(
        self, alarm_id: str, enabled: bool, now: datetime
    ) -> list[AlarmEvent]:
        """Turn an alarm on or off. Turning off ends an active cycle."""
        alarm = self._alarms[alarm_id]
        state = self._states[alarm_id]
        events: list[AlarmEvent] = []
        state.enabled = enabled
        if not enabled and state.active:
            events.append(self._event(alarm, state, EventType.DISMISSED, Reason.DISABLED))
            self._reset_cycle(state)
        if not state.active:
            self._reschedule(alarm, state, now)
        return events

    def set_skip_next(self, alarm_id: str, skip: bool, now: datetime) -> list[AlarmEvent]:
        """Skip the next scheduled occurrence, or cancel the skip.

        Skipping again while a skip is pending changes nothing. Skipping a
        one-time alarm turns it off.
        """
        alarm = self._alarms[alarm_id]
        state = self._states[alarm_id]
        if not skip:
            state.skipped = None
        elif alarm.is_once:
            return self.set_enabled(alarm_id, False, now)
        elif state.skipped is not None and state.skipped > now:
            return []
        elif state.status is AlarmStatus.IDLE and state.next_trigger is not None:
            state.skipped = state.next_trigger
        else:
            state.skipped = next_occurrence(alarm, now, self._tz)
        if not state.active:
            self._reschedule(alarm, state, now)
        return []

    def snooze(
        self,
        alarm_id: str | None,
        now: datetime,
        source: str | None = None,
        minutes: int | None = None,
    ) -> list[AlarmEvent]:
        """Snooze one ringing alarm, or every ringing alarm when id is None."""
        events: list[AlarmEvent] = []
        for alarm, state in self._targets(alarm_id):
            if state.status is not AlarmStatus.RINGING:
                continue
            state.status = AlarmStatus.SNOOZED
            state.next_trigger = now + timedelta(
                minutes=minutes if minutes is not None else alarm.snooze_minutes
            )
            events.append(
                self._event(alarm, state, EventType.SNOOZED, Reason.MANUAL, source)
            )
        return events

    def dismiss(
        self, alarm_id: str | None, now: datetime, source: str | None = None
    ) -> list[AlarmEvent]:
        """Dismiss one active alarm, or every active alarm when id is None."""
        events: list[AlarmEvent] = []
        for alarm, state in self._targets(alarm_id):
            if not state.active:
                continue
            events.append(
                self._event(alarm, state, EventType.DISMISSED, Reason.MANUAL, source)
            )
            self._end_cycle(alarm, state, now)
        return events

    def next_wakeup(self) -> datetime | None:
        """Return when `tick` has to be called next.

        A pending skip counts too, so that it is cleared once it has passed.
        """
        moments = [
            moment
            for state in self._states.values()
            for moment in (state.next_trigger, state.skipped)
            if moment is not None
        ]
        return min(moments, default=None)

    def next_alarm(self) -> tuple[Alarm, datetime] | None:
        """Return the alarm that is scheduled to ring next."""
        upcoming = [
            (state.next_trigger, alarm_id)
            for alarm_id, state in self._states.items()
            if state.status is AlarmStatus.IDLE and state.next_trigger
        ]
        if not upcoming:
            return None
        when, alarm_id = min(upcoming)
        return self._alarms[alarm_id], when

    def tick(self, now: datetime) -> list[AlarmEvent]:
        """Process every transition that is due at `now`."""
        events: list[AlarmEvent] = []
        for alarm_id in list(self._alarms):
            alarm = self._alarms[alarm_id]
            state = self._states[alarm_id]
            for _ in range(_MAX_STEPS_PER_TICK):
                if state.next_trigger is None or state.next_trigger > now:
                    break
                events.extend(self._step(alarm, state, now))
            if state.skipped is not None and state.skipped <= now:
                state.skipped = None
        return events

    def _step(self, alarm: Alarm, state: AlarmState, now: datetime) -> list[AlarmEvent]:
        assert state.next_trigger is not None
        overdue = now - state.next_trigger > self._catchup
        if state.status is AlarmStatus.IDLE:
            state.occurrence = state.next_trigger
            if overdue:
                return self._report_overdue(alarm, state, now)
            state.attempt = 0
            return self._ring(alarm, state, now, Reason.SCHEDULED)
        if overdue:
            return self._report_overdue(alarm, state, now)
        if state.status is AlarmStatus.RINGING:
            return self._on_ring_timeout(alarm, state, now)
        return self._ring(alarm, state, now, Reason.SNOOZE_END)

    def _report_overdue(
        self, alarm: Alarm, state: AlarmState, now: datetime
    ) -> list[AlarmEvent]:
        """Report a wake-up lost to downtime, then catch up on a recent one."""
        event = self._event(alarm, state, EventType.MISSED, Reason.OVERDUE)
        skipped = state.skipped
        self._end_cycle(alarm, state, now)
        if state.enabled:
            recent = next_occurrence(alarm, now - self._catchup, self._tz, skipped)
            if recent is not None and recent <= now:
                state.next_trigger = recent
        return [event]

    def _on_ring_timeout(
        self, alarm: Alarm, state: AlarmState, now: datetime
    ) -> list[AlarmEvent]:
        if state.attempt >= alarm.max_attempts:
            event = self._event(alarm, state, EventType.MISSED, Reason.MAX_ATTEMPTS)
            self._end_cycle(alarm, state, now)
            return [event]
        if alarm.repeat_interval == 0:
            return self._ring(alarm, state, now, Reason.TIMEOUT)
        state.status = AlarmStatus.SNOOZED
        state.next_trigger = now + timedelta(seconds=alarm.repeat_interval)
        return [self._event(alarm, state, EventType.SNOOZED, Reason.TIMEOUT)]

    def _ring(
        self, alarm: Alarm, state: AlarmState, now: datetime, reason: Reason
    ) -> list[AlarmEvent]:
        state.status = AlarmStatus.RINGING
        state.attempt += 1
        state.next_trigger = now + timedelta(seconds=alarm.ring_duration)
        return [self._event(alarm, state, EventType.RINGING, reason)]

    def _end_cycle(self, alarm: Alarm, state: AlarmState, now: datetime) -> None:
        """Finish a wake-up. A one-time alarm turns off unless it was edited
        to a different time in the meantime."""
        occurrence = state.occurrence
        self._reset_cycle(state)
        if alarm.is_once and (
            occurrence is None or is_occurrence(alarm, occurrence, self._tz)
        ):
            state.enabled = False
        self._reschedule(alarm, state, now)

    @staticmethod
    def _reset_cycle(state: AlarmState) -> None:
        state.status = AlarmStatus.IDLE
        state.attempt = 0
        state.occurrence = None
        state.next_trigger = None

    def _reschedule(self, alarm: Alarm, state: AlarmState, now: datetime) -> None:
        if state.skipped is not None and state.skipped <= now:
            state.skipped = None
        if not state.enabled:
            state.next_trigger = None
            return
        state.next_trigger = next_occurrence(alarm, now, self._tz, state.skipped)
        if state.next_trigger is None and alarm.is_once:
            state.enabled = False

    def _validate_skip(self, alarm: Alarm, state: AlarmState) -> None:
        """Drop a skip that does not match the current schedule."""
        if state.skipped is not None and (
            alarm.is_once or not is_occurrence(alarm, state.skipped, self._tz)
        ):
            state.skipped = None

    def _targets(self, alarm_id: str | None) -> list[tuple[Alarm, AlarmState]]:
        ids = list(self._alarms) if alarm_id is None else [alarm_id]
        return [(self._alarms[i], self._states[i]) for i in ids]

    @staticmethod
    def _event(
        alarm: Alarm,
        state: AlarmState,
        event_type: EventType,
        reason: Reason,
        source: str | None = None,
    ) -> AlarmEvent:
        return AlarmEvent(
            type=event_type,
            alarm_id=alarm.id,
            name=alarm.name,
            tag=alarm.tag,
            attempt=state.attempt,
            reason=reason,
            occurrence=state.occurrence,
            source=source,
        )


def _schedule_changed(old: Alarm, new: Alarm) -> bool:
    return (old.time, old.days, old.date) != (new.time, new.days, new.date)
