"""Pulka's entities: what the Pulka homebrew says through the agent.

Pulka publishes its `state` (boreale/<id>/pulka/state, schema 1) and
takes orders (`<entity>/set`) while it is open and the PlayGuard agent holds
the console's broker connection; the agent lists it in `capabilities` while
its session is open. The entities are created once the console announces the
module, on the console's device (one device a console), and are unavailable
while the module is not announced or the console is out of reach: Pulka
closed, or no agent.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass
from homeassistant.components.button import ButtonEntity
from homeassistant.components.event import EventEntity
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, Platform, UnitOfInformation
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PlayGuardConfigEntry
from .const import SHELF_EVENT_TYPES, SHELF_PAUSE, SHELF_RESUME
from .coordinator import PlayGuardConsole
from .entities import dig


@dataclass(frozen=True, kw_only=True)
class ShelfDef:
    """One entity of the Pulka module."""

    key: str  # object id, and the unique id's end
    platform: Platform
    path: tuple[str, ...] | None = None  # where the value is in the state
    unit: str | None = None
    device_class: str | None = None
    state_class: SensorStateClass | None = None
    suggested_unit: str | None = None
    rare: bool = False  # disabled by default
    order: str | None = None  # a button: what it asks of Pulka


SHELF_ENTITIES: tuple[ShelfDef, ...] = (
    ShelfDef(
        key="shelf_pending",
        platform=Platform.SENSOR,
        path=("downloads", "pending"),
        state_class=SensorStateClass.MEASUREMENT,
    ),
    ShelfDef(
        key="shelf_progress",
        platform=Platform.SENSOR,
        path=("downloads", "progress"),
        unit=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    ShelfDef(key="shelf_last_installed", platform=Platform.SENSOR, path=("last_installed",)),
    ShelfDef(
        key="shelf_free",
        platform=Platform.SENSOR,
        path=("storage", "free"),
        unit=UnitOfInformation.BYTES,
        device_class="data_size",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_unit=UnitOfInformation.GIBIBYTES,
        rare=True,  # the console's own SD card free space says the same
    ),
    ShelfDef(key="shelf_downloading", platform=Platform.BINARY_SENSOR, path=("downloads", "running")),
    ShelfDef(key="shelf_failed", platform=Platform.BINARY_SENSOR, path=("downloads", "failed")),
    ShelfDef(key="shelf_pause", platform=Platform.BUTTON, order=SHELF_PAUSE),
    ShelfDef(key="shelf_resume", platform=Platform.BUTTON, order=SHELF_RESUME),
    ShelfDef(key="shelf_events", platform=Platform.EVENT),
)


class ShelfEntity(Entity):
    """An entity reading Pulka's `state`."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, console: PlayGuardConsole, definition: ShelfDef) -> None:
        self.console = console
        self.definition = definition
        self._attr_unique_id = f"{console.console_id}_{definition.key}"
        self._attr_translation_key = definition.key
        self._attr_device_info = console.device_info
        self._attr_entity_registry_enabled_default = not definition.rare

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.console.async_add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """The module announced, its state known, the console shown."""
        return (
            self.console.has_pulka
            and self.console.pulka is not None
            and (self.console.reachable or self.console.keep_values)
        )

    def read(self) -> Any:
        return dig(self.console.pulka, self.definition.path)


class ShelfSensor(ShelfEntity, SensorEntity):
    """A value of Pulka's state."""

    def __init__(self, console: PlayGuardConsole, definition: ShelfDef) -> None:
        super().__init__(console, definition)
        if definition.unit:
            self._attr_native_unit_of_measurement = definition.unit
        if definition.device_class:
            self._attr_device_class = SensorDeviceClass(definition.device_class)
        if definition.state_class:
            self._attr_state_class = definition.state_class
        if definition.suggested_unit:
            self._attr_suggested_unit_of_measurement = definition.suggested_unit

    @property
    def native_value(self) -> Any:
        """A number for the counts, the percents and the room; text for the last game. Anything else: unknown."""
        value = self.read()
        if self.definition.key == "shelf_last_installed":
            return value if isinstance(value, str) and value else None
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


class ShelfBinarySensor(ShelfEntity, BinarySensorEntity):
    """On while at least one download runs, or one failed."""

    def __init__(self, console: PlayGuardConsole, definition: ShelfDef) -> None:
        super().__init__(console, definition)
        self._attr_device_class = (
            BinarySensorDeviceClass.RUNNING
            if definition.key == "shelf_downloading"
            else BinarySensorDeviceClass.PROBLEM
        )

    @property
    def is_on(self) -> bool | None:
        count = self.read()
        if isinstance(count, bool) or not isinstance(count, int):
            return None
        return count > 0


class ShelfButton(ShelfEntity, ButtonEntity):
    """Pauses Pulka's downloads, or takes them up again. Not kept on the
    broker: pressed while Pulka is closed, it does nothing, rather than
    pausing a later session."""

    def __init__(self, console: PlayGuardConsole, definition: ShelfDef, order: str) -> None:
        super().__init__(console, definition)
        self.order = order

    @property
    def available(self) -> bool:
        """An older Pulka may have come back: not every build takes every order."""
        return super().available and self.console.pulka_takes(self.order)

    async def async_press(self) -> None:
        await self.console.async_pulka_order(f"{self.order}/set", "PRESS")


class ShelfEventEntity(ShelfEntity, EventEntity):
    """What Pulka says on its `event` topic: a download finished or failed,
    the queue emptied. The game's title travels with the event, as an attribute."""

    _attr_event_types = list(SHELF_EVENT_TYPES)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.console.async_add_shelf_event_listener(self._handle_event))

    @callback
    def _handle_event(self, doc: dict[str, Any]) -> None:
        event_type = doc.get("event_type")
        if event_type not in SHELF_EVENT_TYPES:
            return
        attributes: dict[str, Any] = {"ts": doc.get("ts")}
        for key in ("title", "reason", "cause"):
            value = doc.get(key)
            attributes[key] = value if isinstance(value, str) and value else None
        pending = doc.get("pending")
        attributes["pending"] = pending if isinstance(pending, int) and not isinstance(pending, bool) else None
        self._trigger_event(event_type, attributes)
        self.async_write_ha_state()


@callback
def async_add(
    entry: PlayGuardConfigEntry, platform: Platform, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Adds the Pulka entities of `platform`: at once those the registry
    knows (they are unavailable until the module is announced, not lost), the
    others when the console announces the module, a button once its order is taken."""
    console = entry.runtime_data
    definitions = [d for d in SHELF_ENTITIES if d.platform == platform]
    added: set[str] = set()

    def build(definition: ShelfDef) -> ShelfEntity:
        match platform:
            case Platform.SENSOR:
                return ShelfSensor(console, definition)
            case Platform.BINARY_SENSOR:
                return ShelfBinarySensor(console, definition)
            case Platform.EVENT:
                return ShelfEventEntity(console, definition)
            case _:
                return ShelfButton(console, definition, definition.order or SHELF_PAUSE)

    @callback
    def add(known: set[str] | None = None) -> None:
        if known is None and not console.has_pulka:
            return
        new = [
            d
            for d in definitions
            if d.key not in added
            and (d.key in known if known is not None else d.order is None or console.pulka_takes(d.order))
        ]
        added.update(d.key for d in new)
        async_add_entities(build(d) for d in new)

    prefix = f"{console.console_id}_"
    registry = er.async_get(console.hass)
    add(
        {
            e.unique_id.removeprefix(prefix)
            for e in er.async_entries_for_config_entry(registry, entry.entry_id)
            if e.domain == platform and e.unique_id.startswith(prefix)
        }
    )
    add()
    entry.async_on_unload(console.async_add_listener(add))
