"""Runtime glue between the engine and Home Assistant."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
from typing import Any

import voluptuous as vol

from homeassistant.components.media_player import (
    ATTR_MEDIA_CONTENT_ID,
    ATTR_MEDIA_CONTENT_TYPE,
    ATTR_MEDIA_VOLUME_LEVEL,
    DOMAIN as MEDIA_PLAYER_DOMAIN,
    SERVICE_PLAY_MEDIA,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_ENTITY_ID, SERVICE_MEDIA_STOP, SERVICE_VOLUME_SET
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    STORAGE_SAVE_DELAY,
    STORAGE_VERSION,
    SUBENTRY_ALARM,
    AlarmStatus,
    EventType,
)
from .engine import AlarmEngine
from .models import Alarm, AlarmEvent, AlarmState

_LOGGER = logging.getLogger(__name__)


class WakeCoreRuntime:
    """Owns the engine of one config entry, its timer, storage and sound."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the runtime."""
        self.hass = hass
        self.entry = entry
        self.engine = AlarmEngine(dt_util.get_default_time_zone())
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._unsub_timer: Callable[[], None] | None = None
        self._started = False
        self._stopped = False
        # Play requests by alarm; a request is dropped once its ring ends.
        self._requests: dict[str, object] = {}
        # Players that are playing an alarm, by alarm.
        self._playing: dict[str, str] = {}
        self._player_locks: dict[str, asyncio.Lock] = {}

    @property
    def signal_update(self) -> str:
        """Dispatcher signal sent after any change."""
        return f"{DOMAIN}_{self.entry.entry_id}_update"

    @property
    def signal_new_alarm(self) -> str:
        """Dispatcher signal carrying the id of an added alarm."""
        return f"{DOMAIN}_{self.entry.entry_id}_new_alarm"

    def signal_event(self, alarm_id: str) -> str:
        """Dispatcher signal carrying the events of one alarm."""
        return f"{DOMAIN}_{self.entry.entry_id}_{alarm_id}_event"

    async def async_load(self) -> None:
        """Load alarms from subentries and their states from storage."""
        stored = await self._store.async_load() or {}
        states = {
            alarm_id: AlarmState.from_dict(data)
            for alarm_id, data in stored.get("states", {}).items()
        }
        self.engine.load(
            self._alarms_from_subentries().values(), states, dt_util.utcnow()
        )

    @callback
    def async_start(self) -> None:
        """Process what became due while stopped, resume sound and arm the timer.

        Called once Home Assistant has started, so that automations and media
        players are ready for a catch-up ring.
        """
        self._started = True
        events = self.engine.tick(dt_util.utcnow())
        rang = {event.alarm_id for event in events if event.type is EventType.RINGING}
        self._apply(events)
        for alarm_id, alarm in self.engine.alarms.items():
            if (
                alarm_id not in rang
                and self.engine.state(alarm_id).status is AlarmStatus.RINGING
            ):
                self._async_play(alarm)

    async def async_stop(self) -> None:
        """Cancel the timer, silence alarms and write the state to storage."""
        self._stopped = True
        if self._unsub_timer:
            self._unsub_timer()
            self._unsub_timer = None
        self._requests.clear()
        for player in set(self._playing.values()):
            await self._async_media_stop(player)
        self._playing.clear()
        await self._store.async_save(self._data_to_save())

    async def async_remove_storage(self) -> None:
        """Delete the stored state."""
        await self._store.async_remove()

    @callback
    def async_sync_subentries(self) -> None:
        """Apply added, edited and deleted alarm subentries to the engine."""
        if self._stopped:
            return
        now = dt_util.utcnow()
        current = self._alarms_from_subentries()
        known = dict(self.engine.alarms)
        events: list[AlarmEvent] = []

        for alarm_id in known.keys() - current.keys():
            events.extend(self.engine.remove_alarm(alarm_id))

        device_registry = dr.async_get(self.hass)
        for alarm_id, alarm in current.items():
            previous = known.get(alarm_id)
            if previous == alarm:
                continue
            self.engine.set_alarm(alarm, now)
            if previous is None:
                async_dispatcher_send(self.hass, self.signal_new_alarm, alarm_id)
                continue
            if previous.media_player != alarm.media_player:
                self._async_stop_sound(alarm_id)
                if self.engine.state(alarm_id).status is AlarmStatus.RINGING:
                    self._async_play(alarm)
            if device := device_registry.async_get_device({(DOMAIN, alarm_id)}):
                device_registry.async_update_device(device.id, name=alarm.name)

        self._apply(events, known)

    @callback
    def async_set_enabled(self, alarm_id: str, enabled: bool) -> None:
        """Turn an alarm on or off."""
        self._apply(self.engine.set_enabled(alarm_id, enabled, dt_util.utcnow()))

    @callback
    def async_set_skip_next(self, alarm_id: str, skip: bool) -> None:
        """Skip the next occurrence of an alarm, or cancel the skip."""
        self._apply(self.engine.set_skip_next(alarm_id, skip, dt_util.utcnow()))

    @callback
    def async_snooze(
        self, alarm_id: str | None, source: str | None, minutes: int | None
    ) -> None:
        """Snooze one or all ringing alarms."""
        self._apply(self.engine.snooze(alarm_id, dt_util.utcnow(), source, minutes))

    @callback
    def async_dismiss(self, alarm_id: str | None, source: str | None) -> None:
        """Dismiss one or all active alarms."""
        self._apply(self.engine.dismiss(alarm_id, dt_util.utcnow(), source))

    def _alarms_from_subentries(self) -> dict[str, Alarm]:
        alarms: dict[str, Alarm] = {}
        for subentry_id, subentry in self.entry.subentries.items():
            if subentry.subentry_type != SUBENTRY_ALARM:
                continue
            try:
                alarms[subentry_id] = Alarm.from_config(subentry_id, subentry.data)
            except (KeyError, ValueError) as err:
                _LOGGER.error("Ignoring invalid alarm %s: %s", subentry.title, err)
        return alarms

    @callback
    def _on_timer(self, _now: Any) -> None:
        self._unsub_timer = None
        if not self._stopped:
            self._apply(self.engine.tick(dt_util.utcnow()))

    @callback
    def _apply(
        self, events: list[AlarmEvent], alarms: dict[str, Alarm] | None = None
    ) -> None:
        """Publish events, drive sound, persist state and rearm the timer.

        `alarms` resolves events of alarms that were removed from the engine.
        """
        alarms = alarms or dict(self.engine.alarms)
        for event in events:
            _LOGGER.debug("%s", event)
            self.hass.bus.async_fire(f"{DOMAIN}_{event.type}", event.as_dict())
            async_dispatcher_send(self.hass, self.signal_event(event.alarm_id), event)
            if event.type is EventType.RINGING:
                if (alarm := alarms.get(event.alarm_id)) is not None:
                    self._async_play(alarm)
            else:
                self._async_stop_sound(event.alarm_id)

        if self._stopped:
            return
        self._store.async_delay_save(self._data_to_save, STORAGE_SAVE_DELAY)
        self._schedule()
        async_dispatcher_send(self.hass, self.signal_update)

    @callback
    def _schedule(self) -> None:
        if self._unsub_timer:
            self._unsub_timer()
            self._unsub_timer = None
        if not self._started:
            return
        if (when := self.engine.next_wakeup()) is not None:
            self._unsub_timer = async_track_point_in_utc_time(
                self.hass, self._on_timer, when
            )

    @callback
    def _async_play(self, alarm: Alarm) -> None:
        if not alarm.has_sound or self._stopped:
            return
        request = self._requests[alarm.id] = object()
        self.hass.async_create_task(self._async_play_media(alarm, request))

    @callback
    def _async_stop_sound(self, alarm_id: str) -> None:
        """End the sound of an alarm.

        A pending play request is cancelled. A player that is playing the
        alarm is stopped unless another alarm is playing on it.
        """
        self._requests.pop(alarm_id, None)
        player = self._playing.pop(alarm_id, None)
        if player is not None and player not in self._playing.values():
            self.hass.async_create_task(self._async_media_stop(player))

    def _lock(self, player: str) -> asyncio.Lock:
        return self._player_locks.setdefault(player, asyncio.Lock())

    async def _async_play_media(self, alarm: Alarm, request: object) -> None:
        player = alarm.media_player
        assert player is not None

        def current() -> bool:
            return self._requests.get(alarm.id) is request

        async with self._lock(player):
            if not current():
                return
            if alarm.volume is not None:
                await self._async_call(
                    SERVICE_VOLUME_SET,
                    {ATTR_ENTITY_ID: player, ATTR_MEDIA_VOLUME_LEVEL: alarm.volume / 100},
                )
                if not current():
                    return
            played = await self._async_call(
                SERVICE_PLAY_MEDIA,
                {
                    ATTR_ENTITY_ID: player,
                    ATTR_MEDIA_CONTENT_ID: alarm.media_content_id,
                    ATTR_MEDIA_CONTENT_TYPE: alarm.media_content_type or "music",
                },
            )
            if not played:
                return
            if current():
                self._playing[alarm.id] = player
            elif player not in self._playing.values():
                await self._async_call(SERVICE_MEDIA_STOP, {ATTR_ENTITY_ID: player})

    async def _async_media_stop(self, player: str) -> None:
        async with self._lock(player):
            await self._async_call(SERVICE_MEDIA_STOP, {ATTR_ENTITY_ID: player})

    async def _async_call(self, service: str, data: dict[str, Any]) -> bool:
        """Call a media player service and return True on success."""
        try:
            await self.hass.services.async_call(
                MEDIA_PLAYER_DOMAIN, service, data, blocking=True
            )
        except (HomeAssistantError, vol.Invalid) as err:
            _LOGGER.warning(
                "%s.%s on %s failed: %s",
                MEDIA_PLAYER_DOMAIN,
                service,
                data[ATTR_ENTITY_ID],
                err,
            )
            return False
        return True

    def _data_to_save(self) -> dict[str, Any]:
        return {
            "states": {
                alarm_id: state.to_dict()
                for alarm_id, state in self.engine.states().items()
            }
        }
