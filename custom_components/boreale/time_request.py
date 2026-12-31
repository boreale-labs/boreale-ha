"""The child's request for more time (boreale-link, "Time requests"): a sensor that says where it stands.

The parent turns *Time requests* on in PlayGuard first; without it the console publishes nothing. So the
sensor is created at the console's first request (at once for a console whose sensor is already registered),
under the console's device."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import Platform
from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import PlayGuardConfigEntry
from .const import DOMAIN, REQUEST_STATUSES
from .coordinator import PlayGuardConsole

KEY = "time_request"


@callback
def async_add(entry: PlayGuardConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Adds the sensor: at once when the registry knows it, else at the first request."""
    console = entry.runtime_data
    remove: CALLBACK_TYPE | None = None

    @callback
    def add() -> None:
        nonlocal remove
        if remove is not None:
            remove()
            remove = None
        async_add_entities([TimeRequestSensor(console)])

    registry = er.async_get(console.hass)
    if registry.async_get_entity_id(Platform.SENSOR, DOMAIN, f"{console.console_id}_{KEY}"):
        add()
        return

    @callback
    def follow() -> None:
        if console.time_request is not None:
            add()

    remove = console.async_add_listener(follow)
    entry.async_on_unload(lambda: remove() if remove is not None else None)
    follow()


class TimeRequestSensor(SensorEntity):
    """Waiting, granted, declined or expired; unknown without a request."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = KEY
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(REQUEST_STATUSES)

    def __init__(self, console: PlayGuardConsole) -> None:
        self.console = console
        self._attr_unique_id = f"{console.console_id}_{KEY}"
        self._attr_device_info = console.device_info

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.console.async_add_listener(self._handle_update))

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Nothing here depends on the entity id."""
        Entity.async_entity_id_changed(self, old_entity_id)

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """While the console is shown, as its other entities."""
        return self.console.reachable or self.console.keep_values

    @property
    def native_value(self) -> str | None:
        status = (self.console.time_request or {}).get("status")
        return status if status in REQUEST_STATUSES else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        doc = self.console.time_request
        if doc is None:
            return None
        expires = doc.get("expires_ts")
        return {
            "request_id": doc.get("id"),
            "minutes": doc.get("minutes"),
            "granted_minutes": doc.get("granted_min"),
            "expires": dt_util.utc_from_timestamp(expires).isoformat() if expires else None,
        }
