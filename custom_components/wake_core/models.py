"""Alarm configuration, runtime state and engine events.

This module and the engine are pure Python, without Home Assistant imports,
so the scheduling logic can be tested in isolation.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any

from .const import (
    CONF_DATE,
    CONF_DAYS,
    CONF_MAX_ATTEMPTS,
    CONF_MEDIA_CONTENT_ID,
    CONF_MEDIA_CONTENT_TYPE,
    CONF_MEDIA_PLAYER,
    CONF_NAME,
    CONF_REPEAT_INTERVAL,
    CONF_RING_DURATION,
    CONF_SNOOZE_MINUTES,
    CONF_TAG,
    CONF_TIME,
    CONF_VOLUME,
    DEFAULT_MAX_ATTEMPTS,
    DEFAULT_REPEAT_INTERVAL,
    DEFAULT_RING_DURATION,
    DEFAULT_SNOOZE_MINUTES,
    MAX_ATTEMPTS_LIMIT,
    MAX_REPEAT_INTERVAL,
    MAX_RING_DURATION,
    MAX_SNOOZE_MINUTES,
    WEEKDAYS,
    AlarmStatus,
    EventType,
    Reason,
)


@dataclass(frozen=True, slots=True)
class Alarm:
    """User configuration of a single alarm."""

    id: str
    name: str
    time: time
    days: frozenset[int] = frozenset()
    date: date | None = None
    tag: str | None = None
    ring_duration: int = DEFAULT_RING_DURATION
    repeat_interval: int = DEFAULT_REPEAT_INTERVAL
    snooze_minutes: int = DEFAULT_SNOOZE_MINUTES
    max_attempts: int = DEFAULT_MAX_ATTEMPTS
    media_player: str | None = None
    media_content_id: str | None = None
    media_content_type: str | None = None
    volume: int | None = None

    def __post_init__(self) -> None:
        """Validate the configuration."""
        if not self.name:
            raise ValueError("name must not be empty")
        if not self.days <= set(range(7)):
            raise ValueError("days must be weekday numbers 0-6")
        if self.days and self.date is not None:
            raise ValueError("date is only allowed for one-time alarms")
        if not 1 <= self.ring_duration <= MAX_RING_DURATION:
            raise ValueError(f"ring_duration must be 1-{MAX_RING_DURATION} seconds")
        if not 0 <= self.repeat_interval <= MAX_REPEAT_INTERVAL:
            raise ValueError(
                f"repeat_interval must be 0-{MAX_REPEAT_INTERVAL} seconds"
            )
        if not 1 <= self.snooze_minutes <= MAX_SNOOZE_MINUTES:
            raise ValueError(f"snooze_minutes must be 1-{MAX_SNOOZE_MINUTES}")
        if not 1 <= self.max_attempts <= MAX_ATTEMPTS_LIMIT:
            raise ValueError(f"max_attempts must be 1-{MAX_ATTEMPTS_LIMIT}")
        if self.volume is not None and not 0 <= self.volume <= 100:
            raise ValueError("volume must be between 0 and 100")
        if self.media_player and not self.media_content_id:
            raise ValueError("media_content_id is required with media_player")

    @property
    def is_once(self) -> bool:
        """Return True for a one-time alarm."""
        return not self.days

    @property
    def has_sound(self) -> bool:
        """Return True when the alarm plays media by itself."""
        return bool(self.media_player and self.media_content_id)

    @classmethod
    def from_config(cls, alarm_id: str, data: Mapping[str, Any]) -> Alarm:
        """Build an alarm from stored configuration data."""
        raw_date = data.get(CONF_DATE)
        return cls(
            id=alarm_id,
            name=data[CONF_NAME].strip(),
            time=_parse_time(data[CONF_TIME]),
            days=frozenset(WEEKDAYS.index(day) for day in data.get(CONF_DAYS, ())),
            date=date.fromisoformat(raw_date) if raw_date else None,
            tag=(data.get(CONF_TAG) or "").strip() or None,
            ring_duration=int(data.get(CONF_RING_DURATION, DEFAULT_RING_DURATION)),
            repeat_interval=int(
                data.get(CONF_REPEAT_INTERVAL, DEFAULT_REPEAT_INTERVAL)
            ),
            snooze_minutes=int(data.get(CONF_SNOOZE_MINUTES, DEFAULT_SNOOZE_MINUTES)),
            max_attempts=int(data.get(CONF_MAX_ATTEMPTS, DEFAULT_MAX_ATTEMPTS)),
            media_player=data.get(CONF_MEDIA_PLAYER) or None,
            media_content_id=data.get(CONF_MEDIA_CONTENT_ID) or None,
            media_content_type=data.get(CONF_MEDIA_CONTENT_TYPE) or None,
            volume=None if data.get(CONF_VOLUME) is None else int(data[CONF_VOLUME]),
        )

    def to_config(self) -> dict[str, Any]:
        """Return the configuration as stored data."""
        return {
            CONF_NAME: self.name,
            CONF_TIME: self.time.strftime("%H:%M:%S"),
            CONF_DAYS: [WEEKDAYS[day] for day in sorted(self.days)],
            CONF_DATE: self.date.isoformat() if self.date else None,
            CONF_TAG: self.tag,
            CONF_RING_DURATION: self.ring_duration,
            CONF_REPEAT_INTERVAL: self.repeat_interval,
            CONF_SNOOZE_MINUTES: self.snooze_minutes,
            CONF_MAX_ATTEMPTS: self.max_attempts,
            CONF_MEDIA_PLAYER: self.media_player,
            CONF_MEDIA_CONTENT_ID: self.media_content_id,
            CONF_MEDIA_CONTENT_TYPE: self.media_content_type,
            CONF_VOLUME: self.volume,
        }


def _parse_time(value: str) -> time:
    """Parse H:MM or H:MM:SS, with or without a leading zero."""
    parts = [int(part) for part in value.split(":")]
    if not 2 <= len(parts) <= 3:
        raise ValueError(f"invalid time {value!r}")
    return time(*parts)


def _dt_to_str(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _dt_from_str(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


@dataclass(slots=True)
class AlarmState:
    """Runtime state of an alarm, persisted across restarts.

    next_trigger is the moment the engine has to act next: the scheduled
    occurrence while idle, the end of ringing while ringing and the end of
    the pause while snoozed. All datetimes are timezone-aware UTC.
    """

    enabled: bool = True
    status: AlarmStatus = AlarmStatus.IDLE
    attempt: int = 0
    occurrence: datetime | None = None
    next_trigger: datetime | None = None
    skipped: datetime | None = None

    @property
    def active(self) -> bool:
        """Return True while ringing or snoozed."""
        return self.status is not AlarmStatus.IDLE

    def to_dict(self) -> dict[str, Any]:
        """Serialize for storage."""
        return {
            "enabled": self.enabled,
            "status": self.status.value,
            "attempt": self.attempt,
            "occurrence": _dt_to_str(self.occurrence),
            "next_trigger": _dt_to_str(self.next_trigger),
            "skipped": _dt_to_str(self.skipped),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> AlarmState:
        """Deserialize from storage."""
        return cls(
            enabled=data.get("enabled", True),
            status=AlarmStatus(data.get("status", AlarmStatus.IDLE)),
            attempt=data.get("attempt", 0),
            occurrence=_dt_from_str(data.get("occurrence")),
            next_trigger=_dt_from_str(data.get("next_trigger")),
            skipped=_dt_from_str(data.get("skipped")),
        )


@dataclass(frozen=True, slots=True)
class AlarmEvent:
    """Something that happened to an alarm."""

    type: EventType
    alarm_id: str
    name: str
    tag: str | None
    attempt: int
    reason: Reason
    occurrence: datetime | None
    source: str | None = None

    def as_dict(self) -> dict[str, Any]:
        """Return event data for the Home Assistant event bus."""
        return {
            "alarm_id": self.alarm_id,
            "name": self.name,
            "tag": self.tag,
            "attempt": self.attempt,
            "reason": self.reason.value,
            "source": self.source,
            "occurrence": _dt_to_str(self.occurrence),
        }
