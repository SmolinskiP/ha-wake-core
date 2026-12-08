"""Constants for Wake Core."""

from __future__ import annotations

from datetime import timedelta
from enum import StrEnum
from typing import Final

DOMAIN: Final = "wake_core"

SUBENTRY_ALARM: Final = "alarm"

STORAGE_VERSION: Final = 1
STORAGE_SAVE_DELAY: Final = 2

CATCHUP_WINDOW: Final = timedelta(minutes=10)

DEFAULT_RING_DURATION: Final = 180
DEFAULT_REPEAT_INTERVAL: Final = 0
DEFAULT_SNOOZE_MINUTES: Final = 9
DEFAULT_MAX_ATTEMPTS: Final = 10

MAX_RING_DURATION: Final = 7200
MAX_REPEAT_INTERVAL: Final = 7200
MAX_SNOOZE_MINUTES: Final = 120
MAX_ATTEMPTS_LIMIT: Final = 100

WEEKDAYS: Final = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

CONF_NAME: Final = "name"
CONF_TIME: Final = "time"
CONF_DAYS: Final = "days"
CONF_DATE: Final = "date"
CONF_TAG: Final = "tag"
CONF_RING_DURATION: Final = "ring_duration"
CONF_REPEAT_INTERVAL: Final = "repeat_interval"
CONF_SNOOZE_MINUTES: Final = "snooze_minutes"
CONF_MAX_ATTEMPTS: Final = "max_attempts"
CONF_MEDIA_PLAYER: Final = "media_player"
CONF_MEDIA_CONTENT_ID: Final = "media_content_id"
CONF_MEDIA_CONTENT_TYPE: Final = "media_content_type"
CONF_VOLUME: Final = "volume"

ATTR_ALARM_ID: Final = "alarm_id"
ATTR_SOURCE: Final = "source"
ATTR_MINUTES: Final = "minutes"
ATTR_SKIP: Final = "skip"

SERVICE_CREATE: Final = "create"
SERVICE_UPDATE: Final = "update"
SERVICE_DELETE: Final = "delete"
SERVICE_SNOOZE: Final = "snooze"
SERVICE_DISMISS: Final = "dismiss"
SERVICE_SKIP_NEXT: Final = "skip_next"

CARD_URL: Final = "/wake_core/wake-core-card.js"


class AlarmStatus(StrEnum):
    """Runtime status of an alarm."""

    IDLE = "idle"
    RINGING = "ringing"
    SNOOZED = "snoozed"


class EventType(StrEnum):
    """Events emitted by the engine."""

    RINGING = "ringing"
    SNOOZED = "snoozed"
    DISMISSED = "dismissed"
    MISSED = "missed"


class Reason(StrEnum):
    """Why an event happened."""

    SCHEDULED = "scheduled"
    SNOOZE_END = "snooze_end"
    TIMEOUT = "timeout"
    MANUAL = "manual"
    MAX_ATTEMPTS = "max_attempts"
    OVERDUE = "overdue"
    DISABLED = "disabled"
    REMOVED = "removed"
