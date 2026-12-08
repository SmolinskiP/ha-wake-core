"""Service actions of Wake Core."""

from __future__ import annotations

from datetime import date, time
from types import MappingProxyType
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import (
    ATTR_ALARM_ID,
    ATTR_MINUTES,
    ATTR_SKIP,
    ATTR_SOURCE,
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
    DOMAIN,
    MAX_ATTEMPTS_LIMIT,
    MAX_REPEAT_INTERVAL,
    MAX_RING_DURATION,
    MAX_SNOOZE_MINUTES,
    SERVICE_CREATE,
    SERVICE_DELETE,
    SERVICE_DISMISS,
    SERVICE_SKIP_NEXT,
    SERVICE_SNOOZE,
    SERVICE_UPDATE,
    SUBENTRY_ALARM,
    WEEKDAYS,
)
from .models import Alarm
from .runtime import WakeCoreRuntime
from .schedule import is_in_past

_SNOOZE_MINUTES = vol.All(vol.Coerce(int), vol.Range(min=1, max=MAX_SNOOZE_MINUTES))

_OPTIONAL_FIELDS = {
    vol.Optional(CONF_DAYS): [vol.In(WEEKDAYS)],
    vol.Optional(CONF_DATE): vol.Any(None, cv.date),
    vol.Optional(CONF_TAG): vol.Any(None, cv.string),
    vol.Optional(CONF_RING_DURATION): vol.All(
        vol.Coerce(int), vol.Range(min=1, max=MAX_RING_DURATION)
    ),
    vol.Optional(CONF_REPEAT_INTERVAL): vol.All(
        vol.Coerce(int), vol.Range(min=0, max=MAX_REPEAT_INTERVAL)
    ),
    vol.Optional(CONF_SNOOZE_MINUTES): _SNOOZE_MINUTES,
    vol.Optional(CONF_MAX_ATTEMPTS): vol.All(
        vol.Coerce(int), vol.Range(min=1, max=MAX_ATTEMPTS_LIMIT)
    ),
    vol.Optional(CONF_MEDIA_PLAYER): vol.Any(None, cv.entity_domain("media_player")),
    vol.Optional(CONF_MEDIA_CONTENT_ID): vol.Any(None, cv.string),
    vol.Optional(CONF_MEDIA_CONTENT_TYPE): vol.Any(None, cv.string),
    vol.Optional(CONF_VOLUME): vol.Any(
        None, vol.All(vol.Coerce(int), vol.Range(min=0, max=100))
    ),
}

CREATE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME): cv.string,
        vol.Required(CONF_TIME): cv.time,
        **_OPTIONAL_FIELDS,
    }
)

UPDATE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ALARM_ID): cv.string,
        vol.Optional(CONF_NAME): cv.string,
        vol.Optional(CONF_TIME): cv.time,
        **_OPTIONAL_FIELDS,
    }
)

DELETE_SCHEMA = vol.Schema({vol.Required(ATTR_ALARM_ID): cv.string})

SNOOZE_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_ALARM_ID): cv.string,
        vol.Optional(ATTR_MINUTES): _SNOOZE_MINUTES,
        vol.Optional(ATTR_SOURCE): cv.string,
    }
)

DISMISS_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_ALARM_ID): cv.string,
        vol.Optional(ATTR_SOURCE): cv.string,
    }
)

SKIP_NEXT_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ALARM_ID): cv.string,
        vol.Optional(ATTR_SKIP, default=True): cv.boolean,
    }
)


def _get_entry(hass: HomeAssistant) -> ConfigEntry[WakeCoreRuntime]:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="not_loaded"
        )
    return entries[0]


def _get_subentry(entry: ConfigEntry, alarm_id: str) -> ConfigSubentry:
    subentry = entry.subentries.get(alarm_id)
    if subentry is None or subentry.subentry_type != SUBENTRY_ALARM:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unknown_alarm",
            translation_placeholders={"alarm_id": alarm_id},
        )
    return subentry


def _check_alarm_id(runtime: WakeCoreRuntime, alarm_id: str | None) -> None:
    if alarm_id is not None and alarm_id not in runtime.engine.alarms:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unknown_alarm",
            translation_placeholders={"alarm_id": alarm_id},
        )


def _to_config(values: dict[str, Any]) -> dict[str, Any]:
    """Validate merged service data and return it in stored form."""
    data = dict(values)
    if isinstance(data.get(CONF_TIME), time):
        data[CONF_TIME] = data[CONF_TIME].isoformat()
    if isinstance(data.get(CONF_DATE), date):
        data[CONF_DATE] = data[CONF_DATE].isoformat()
    try:
        alarm = Alarm.from_config("validation", data)
    except ValueError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_alarm",
            translation_placeholders={"error": str(err)},
        ) from err
    if is_in_past(alarm, dt_util.utcnow(), dt_util.get_default_time_zone()):
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="date_in_past"
        )
    return alarm.to_config()


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the service actions."""

    async def create(call: ServiceCall) -> ServiceResponse:
        entry = _get_entry(hass)
        data = _to_config(dict(call.data))
        subentry = ConfigSubentry(
            data=MappingProxyType(data),
            subentry_type=SUBENTRY_ALARM,
            title=data[CONF_NAME],
            unique_id=None,
        )
        hass.config_entries.async_add_subentry(entry, subentry)
        entry.runtime_data.async_sync_subentries()
        return {ATTR_ALARM_ID: subentry.subentry_id}

    async def update(call: ServiceCall) -> None:
        entry = _get_entry(hass)
        values = dict(call.data)
        subentry = _get_subentry(entry, values.pop(ATTR_ALARM_ID))
        if values.get(CONF_DAYS):
            values.setdefault(CONF_DATE, None)
        data = _to_config(dict(subentry.data) | values)
        hass.config_entries.async_update_subentry(
            entry, subentry, data=data, title=data[CONF_NAME]
        )
        entry.runtime_data.async_sync_subentries()

    async def delete(call: ServiceCall) -> None:
        entry = _get_entry(hass)
        subentry = _get_subentry(entry, call.data[ATTR_ALARM_ID])
        hass.config_entries.async_remove_subentry(entry, subentry.subentry_id)
        entry.runtime_data.async_sync_subentries()

    async def snooze(call: ServiceCall) -> None:
        runtime = _get_entry(hass).runtime_data
        alarm_id = call.data.get(ATTR_ALARM_ID)
        _check_alarm_id(runtime, alarm_id)
        runtime.async_snooze(
            alarm_id, call.data.get(ATTR_SOURCE), call.data.get(ATTR_MINUTES)
        )

    async def dismiss(call: ServiceCall) -> None:
        runtime = _get_entry(hass).runtime_data
        alarm_id = call.data.get(ATTR_ALARM_ID)
        _check_alarm_id(runtime, alarm_id)
        runtime.async_dismiss(alarm_id, call.data.get(ATTR_SOURCE))

    async def skip_next(call: ServiceCall) -> None:
        runtime = _get_entry(hass).runtime_data
        alarm_id = call.data[ATTR_ALARM_ID]
        _check_alarm_id(runtime, alarm_id)
        runtime.async_set_skip_next(alarm_id, call.data[ATTR_SKIP])

    hass.services.async_register(
        DOMAIN,
        SERVICE_CREATE,
        create,
        schema=CREATE_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(DOMAIN, SERVICE_UPDATE, update, schema=UPDATE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_DELETE, delete, schema=DELETE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_SNOOZE, snooze, schema=SNOOZE_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_DISMISS, dismiss, schema=DISMISS_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SKIP_NEXT, skip_next, schema=SKIP_NEXT_SCHEMA
    )
