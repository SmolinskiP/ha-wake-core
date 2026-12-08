"""Ringing binary sensor."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WakeCoreConfigEntry
from .const import AlarmStatus
from .entity import WakeCoreHubEntity
from .runtime import WakeCoreRuntime

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WakeCoreConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the ringing binary sensor."""
    async_add_entities([RingingBinarySensor(entry.runtime_data)])


class RingingBinarySensor(WakeCoreHubEntity, BinarySensorEntity):
    """On while any alarm is ringing."""

    def __init__(self, runtime: WakeCoreRuntime) -> None:
        """Initialize the binary sensor."""
        super().__init__(runtime, "ringing")

    def _ringing(self) -> list[str]:
        return [
            alarm_id
            for alarm_id, state in self._runtime.engine.states().items()
            if state.status is AlarmStatus.RINGING
        ]

    @property
    def is_on(self) -> bool:
        """Return True while an alarm rings."""
        return bool(self._ringing())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the ids of the ringing alarms."""
        return {"alarm_ids": self._ringing()}
