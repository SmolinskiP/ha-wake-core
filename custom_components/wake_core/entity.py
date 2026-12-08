"""Base entities for Wake Core."""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .runtime import WakeCoreRuntime


class WakeCoreEntity(Entity):
    """Entity refreshed after every engine change."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, runtime: WakeCoreRuntime) -> None:
        """Initialize the entity."""
        self._runtime = runtime

    async def async_added_to_hass(self) -> None:
        """Subscribe to engine changes."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self._runtime.signal_update, self.async_write_ha_state
            )
        )


class WakeCoreHubEntity(WakeCoreEntity):
    """Entity describing all alarms together."""

    def __init__(self, runtime: WakeCoreRuntime, key: str) -> None:
        """Initialize the entity."""
        super().__init__(runtime)
        entry_id = runtime.entry.entry_id
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="Wake Core",
            manufacturer="Wake Core",
            entry_type=DeviceEntryType.SERVICE,
        )


class WakeCoreAlarmEntity(WakeCoreEntity):
    """Entity belonging to one alarm.

    Home Assistant removes it together with the alarm subentry. Until then
    it must not touch the engine, which may already have dropped the alarm.
    """

    def __init__(self, runtime: WakeCoreRuntime, alarm_id: str, key: str) -> None:
        """Initialize the entity."""
        super().__init__(runtime)
        self._alarm_id = alarm_id
        self._attr_unique_id = f"{alarm_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, alarm_id)},
            name=runtime.engine.alarms[alarm_id].name,
            manufacturer="Wake Core",
            model="Alarm",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def _exists(self) -> bool:
        return self._alarm_id in self._runtime.engine.alarms

    @property
    def available(self) -> bool:
        """Return False once the alarm was removed."""
        return self._exists

    async def async_added_to_hass(self) -> None:
        """Subscribe to engine changes while the alarm exists."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self._runtime.signal_update, self._async_update
            )
        )

    @callback
    def _async_update(self) -> None:
        if self._exists:
            self.async_write_ha_state()
