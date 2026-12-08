"""Alarm switches."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WakeCoreConfigEntry
from .const import ATTR_ALARM_ID, AlarmStatus
from .entity import WakeCoreAlarmEntity
from .runtime import WakeCoreRuntime

PARALLEL_UPDATES = 0

_ICONS = {
    AlarmStatus.RINGING: "mdi:alarm-bell",
    AlarmStatus.SNOOZED: "mdi:alarm-snooze",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WakeCoreConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add one entity per alarm, now and whenever an alarm is added."""
    runtime = entry.runtime_data

    @callback
    def _async_add(alarm_id: str) -> None:
        async_add_entities(
            [AlarmSwitch(runtime, alarm_id)], config_subentry_id=alarm_id
        )

    for alarm_id in runtime.engine.alarms:
        _async_add(alarm_id)
    entry.async_on_unload(
        async_dispatcher_connect(hass, runtime.signal_new_alarm, _async_add)
    )


class AlarmSwitch(WakeCoreAlarmEntity, SwitchEntity):
    """Turns an alarm on or off and exposes its full state."""

    _attr_name = None

    def __init__(self, runtime: WakeCoreRuntime, alarm_id: str) -> None:
        """Initialize the switch."""
        super().__init__(runtime, alarm_id, "switch")

    @property
    def is_on(self) -> bool:
        """Return True when the alarm is enabled."""
        return self._runtime.engine.state(self._alarm_id).enabled

    @property
    def icon(self) -> str:
        """Return an icon reflecting the alarm status."""
        state = self._runtime.engine.state(self._alarm_id)
        if not state.enabled:
            return "mdi:alarm-off"
        return _ICONS.get(state.status, "mdi:alarm")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return configuration and runtime state for cards and automations."""
        alarm = self._runtime.engine.alarms[self._alarm_id]
        state = self._runtime.engine.state(self._alarm_id)
        return {
            ATTR_ALARM_ID: self._alarm_id,
            "status": state.status.value,
            "attempt": state.attempt,
            "next_trigger": _iso(state.next_trigger),
            "occurrence": _iso(state.occurrence),
            "skip_next": state.skipped is not None,
            "skipped": _iso(state.skipped),
            **alarm.to_config(),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable the alarm."""
        self._runtime.async_set_enabled(self._alarm_id, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable the alarm."""
        self._runtime.async_set_enabled(self._alarm_id, False)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None
