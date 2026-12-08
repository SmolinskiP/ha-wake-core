"""Wake Core: alarm clock engine for Home Assistant."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_CORE_CONFIG_UPDATE, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import CARD_URL, DOMAIN
from .runtime import WakeCoreRuntime
from .services import async_setup_services

PLATFORMS = [Platform.BINARY_SENSOR, Platform.EVENT, Platform.SENSOR, Platform.SWITCH]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type WakeCoreConfigEntry = ConfigEntry[WakeCoreRuntime]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the Lovelace card and register services."""
    integration = await async_get_integration(hass, DOMAIN)
    card = Path(__file__).parent / "frontend" / "wake-core-card.js"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(card), True)]
    )
    add_extra_js_url(hass, f"{CARD_URL}?v={integration.version}")
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: WakeCoreConfigEntry) -> bool:
    """Set up Wake Core from a config entry."""
    runtime = WakeCoreRuntime(hass, entry)
    await runtime.async_load()
    entry.runtime_data = runtime
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Pick up alarms saved while the platforms were being set up.
    runtime.async_sync_subentries()

    @callback
    def _async_started(_hass: HomeAssistant) -> None:
        runtime.async_start()

    @callback
    def _async_core_config_updated(event: Event) -> None:
        if "time_zone" in event.data:
            hass.config_entries.async_schedule_reload(entry.entry_id)

    entry.async_on_unload(async_at_started(hass, _async_started))
    entry.async_on_unload(
        hass.bus.async_listen(EVENT_CORE_CONFIG_UPDATE, _async_core_config_updated)
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WakeCoreConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: WakeCoreConfigEntry) -> None:
    """Delete the stored alarm state."""
    await WakeCoreRuntime(hass, entry).async_remove_storage()


async def _async_update_listener(
    hass: HomeAssistant, entry: WakeCoreConfigEntry
) -> None:
    """Apply added, edited and removed alarms without reloading."""
    entry.runtime_data.async_sync_subentries()
