"""Next alarm sensor."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WakeCoreConfigEntry
from .const import ATTR_ALARM_ID
from .entity import WakeCoreHubEntity
from .runtime import WakeCoreRuntime

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WakeCoreConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the next alarm sensor."""
    async_add_entities([NextAlarmSensor(entry.runtime_data)])


class NextAlarmSensor(WakeCoreHubEntity, SensorEntity):
    """When the next alarm rings."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, runtime: WakeCoreRuntime) -> None:
        """Initialize the sensor."""
        super().__init__(runtime, "next_alarm")

    @property
    def native_value(self) -> datetime | None:
        """Return the time of the next alarm."""
        if (upcoming := self._runtime.engine.next_alarm()) is None:
            return None
        return upcoming[1]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return which alarm rings next."""
        if (upcoming := self._runtime.engine.next_alarm()) is None:
            return {ATTR_ALARM_ID: None, "name": None, "tag": None}
        alarm = upcoming[0]
        return {ATTR_ALARM_ID: alarm.id, "name": alarm.name, "tag": alarm.tag}
