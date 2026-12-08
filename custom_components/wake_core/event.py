"""Alarm event entities."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WakeCoreConfigEntry
from .const import EventType
from .entity import WakeCoreAlarmEntity
from .models import AlarmEvent
from .runtime import WakeCoreRuntime

PARALLEL_UPDATES = 0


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
            [AlarmEventEntity(runtime, alarm_id)], config_subentry_id=alarm_id
        )

    for alarm_id in runtime.engine.alarms:
        _async_add(alarm_id)
    entry.async_on_unload(
        async_dispatcher_connect(hass, runtime.signal_new_alarm, _async_add)
    )


class AlarmEventEntity(WakeCoreAlarmEntity, EventEntity):
    """Fires ringing, snoozed, dismissed and missed events of one alarm."""

    _attr_translation_key = "alarm"
    _attr_event_types = [event_type.value for event_type in EventType]

    def __init__(self, runtime: WakeCoreRuntime, alarm_id: str) -> None:
        """Initialize the event entity."""
        super().__init__(runtime, alarm_id, "event")

    async def async_added_to_hass(self) -> None:
        """Subscribe to the events of this alarm."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                self._runtime.signal_event(self._alarm_id),
                self._handle_event,
            )
        )

    @callback
    def _handle_event(self, event: AlarmEvent) -> None:
        self._trigger_event(event.type.value, event.as_dict())
        self.async_write_ha_state()
