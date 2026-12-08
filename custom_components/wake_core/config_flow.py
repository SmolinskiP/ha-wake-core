"""Config flow and alarm subentry flow for Wake Core."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    SubentryFlowResult,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    DateSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TimeSelector,
)
from homeassistant.util import dt as dt_util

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
    DOMAIN,
    SUBENTRY_ALARM,
    WEEKDAYS,
)
from .models import Alarm
from .schedule import is_in_past

SECTION_BEHAVIOR = "behavior"
SECTION_SOUND = "sound"

_MINUTES = NumberSelector(
    NumberSelectorConfig(
        min=0, max=120, step=0.5, unit_of_measurement="min", mode=NumberSelectorMode.BOX
    )
)

FORM_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME): TextSelector(),
        vol.Required(CONF_TIME): TimeSelector(),
        vol.Optional(CONF_DAYS): SelectSelector(
            SelectSelectorConfig(
                options=list(WEEKDAYS),
                multiple=True,
                mode=SelectSelectorMode.LIST,
                translation_key="weekday",
            )
        ),
        vol.Optional(CONF_DATE): DateSelector(),
        vol.Optional(CONF_TAG): TextSelector(),
        vol.Required(SECTION_BEHAVIOR): section(
            vol.Schema(
                {
                    vol.Required(CONF_RING_DURATION): _MINUTES,
                    vol.Required(CONF_REPEAT_INTERVAL): _MINUTES,
                    vol.Required(CONF_SNOOZE_MINUTES): NumberSelector(
                        NumberSelectorConfig(
                            min=1,
                            max=120,
                            unit_of_measurement="min",
                            mode=NumberSelectorMode.BOX,
                        )
                    ),
                    vol.Required(CONF_MAX_ATTEMPTS): NumberSelector(
                        NumberSelectorConfig(
                            min=1, max=100, mode=NumberSelectorMode.BOX
                        )
                    ),
                }
            ),
            {"collapsed": True},
        ),
        vol.Required(SECTION_SOUND): section(
            vol.Schema(
                {
                    vol.Optional(CONF_MEDIA_PLAYER): EntitySelector(
                        EntitySelectorConfig(domain="media_player")
                    ),
                    vol.Optional(CONF_MEDIA_CONTENT_ID): TextSelector(),
                    vol.Optional(CONF_MEDIA_CONTENT_TYPE): TextSelector(),
                    vol.Optional(CONF_VOLUME): NumberSelector(
                        NumberSelectorConfig(
                            min=0,
                            max=100,
                            unit_of_measurement="%",
                            mode=NumberSelectorMode.SLIDER,
                        )
                    ),
                }
            ),
            {"collapsed": True},
        ),
    }
)

DEFAULTS: dict[str, Any] = {
    CONF_TIME: "07:00:00",
    CONF_DAYS: list(WEEKDAYS[:5]),
    CONF_RING_DURATION: DEFAULT_RING_DURATION,
    CONF_REPEAT_INTERVAL: DEFAULT_REPEAT_INTERVAL,
    CONF_SNOOZE_MINUTES: DEFAULT_SNOOZE_MINUTES,
    CONF_MAX_ATTEMPTS: DEFAULT_MAX_ATTEMPTS,
    CONF_MEDIA_CONTENT_TYPE: "music",
}


def _form_values(data: dict[str, Any]) -> dict[str, Any]:
    """Turn stored alarm data into suggested form values."""
    values = {key: value for key, value in data.items() if value is not None}
    behavior = {
        CONF_RING_DURATION: values.pop(CONF_RING_DURATION) / 60,
        CONF_REPEAT_INTERVAL: values.pop(CONF_REPEAT_INTERVAL) / 60,
        CONF_SNOOZE_MINUTES: values.pop(CONF_SNOOZE_MINUTES),
        CONF_MAX_ATTEMPTS: values.pop(CONF_MAX_ATTEMPTS),
    }
    sound = {
        key: values.pop(key)
        for key in (
            CONF_MEDIA_PLAYER,
            CONF_MEDIA_CONTENT_ID,
            CONF_MEDIA_CONTENT_TYPE,
            CONF_VOLUME,
        )
        if key in values
    }
    return values | {SECTION_BEHAVIOR: behavior, SECTION_SOUND: sound}


def _alarm_data(user_input: dict[str, Any]) -> dict[str, Any]:
    """Flatten form input into stored alarm data."""
    behavior = user_input[SECTION_BEHAVIOR]
    sound = user_input[SECTION_SOUND]
    return {
        CONF_NAME: user_input[CONF_NAME].strip(),
        CONF_TIME: user_input[CONF_TIME],
        CONF_DAYS: user_input.get(CONF_DAYS, []),
        CONF_DATE: user_input.get(CONF_DATE),
        CONF_TAG: (user_input.get(CONF_TAG) or "").strip() or None,
        CONF_RING_DURATION: round(behavior[CONF_RING_DURATION] * 60),
        CONF_REPEAT_INTERVAL: round(behavior[CONF_REPEAT_INTERVAL] * 60),
        CONF_SNOOZE_MINUTES: int(behavior[CONF_SNOOZE_MINUTES]),
        CONF_MAX_ATTEMPTS: int(behavior[CONF_MAX_ATTEMPTS]),
        CONF_MEDIA_PLAYER: sound.get(CONF_MEDIA_PLAYER),
        CONF_MEDIA_CONTENT_ID: sound.get(CONF_MEDIA_CONTENT_ID),
        CONF_MEDIA_CONTENT_TYPE: sound.get(CONF_MEDIA_CONTENT_TYPE),
        CONF_VOLUME: sound.get(CONF_VOLUME),
    }


def _validate(data: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not data[CONF_NAME]:
        errors[CONF_NAME] = "name_required"
    if data[CONF_DAYS] and data[CONF_DATE]:
        errors[CONF_DATE] = "date_with_days"
    if data[CONF_RING_DURATION] < 1:
        errors["base"] = "ring_duration_too_short"
    if data[CONF_MEDIA_PLAYER] and not data[CONF_MEDIA_CONTENT_ID]:
        errors["base"] = "media_content_required"
    if errors:
        return errors
    try:
        alarm = Alarm.from_config("validation", data)
    except ValueError:
        return {"base": "invalid_alarm"}
    if is_in_past(alarm, dt_util.utcnow(), dt_util.get_default_time_zone()):
        errors[CONF_DATE] = "date_in_past"
    return errors


class WakeCoreConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create the single Wake Core entry."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm the setup."""
        if user_input is not None:
            return self.async_create_entry(title="Wake Core", data={})
        return self.async_show_form(step_id="user")

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Alarms are subentries."""
        return {SUBENTRY_ALARM: AlarmSubentryFlow}


class AlarmSubentryFlow(ConfigSubentryFlow):
    """Add or edit one alarm."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Add an alarm."""
        return self._async_form("user", user_input, DEFAULTS)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Edit an alarm."""
        current = dict(self._get_reconfigure_subentry().data)
        return self._async_form("reconfigure", user_input, current)

    @callback
    def _async_form(
        self,
        step_id: str,
        user_input: dict[str, Any] | None,
        current: dict[str, Any],
    ) -> SubentryFlowResult:
        errors: dict[str, str] = {}
        suggested = _form_values(DEFAULTS | current)
        if user_input is not None:
            data = _alarm_data(user_input)
            errors = _validate(data)
            if not errors:
                data = Alarm.from_config("validation", data).to_config()
                if step_id == "user":
                    return self.async_create_entry(title=data[CONF_NAME], data=data)
                return self.async_update_and_abort(
                    self._get_entry(),
                    self._get_reconfigure_subentry(),
                    title=data[CONF_NAME],
                    data=data,
                )
            suggested = user_input
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(FORM_SCHEMA, suggested),
            errors=errors,
        )
