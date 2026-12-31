"""Pulka's entities: what the Pulka homebrew says through the agent.

Pulka publishes its `state` (boreale/<id>/pulka/state, schema 1) and
takes orders (`<entity>/set`) while it is open and the PlayGuard agent holds
the console's broker connection; the agent lists it in `capabilities` while
its session is open. The entities are created with the first state of an
announced Pulka, on the console's device (one device a console). They are
unavailable while the module is not announced or the console is out of reach.
Pulka closed (or no agent), they are hidden too, so that Home Assistant's own
dashboards do not list them (the device page still does, marked hidden); they
stay in the registry, with their ids and history, for the dashboards and
automations that name them. Its update entity (update.ShelfUpdate) stays
available and visible: the version installed does not change while it is
closed.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass
from homeassistant.components.button import ButtonEntity
from homeassistant.components.event import EventEntity
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import MAX_LENGTH_STATE_STATE, PERCENTAGE, Platform, UnitOfInformation
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PlayGuardConfigEntry
from .const import DOMAIN, HIDDEN_HERE, SHELF_EVENT_TYPES, SHELF_PAUSE, SHELF_RESUME
from .coordinator import PlayGuardConsole, shelf_details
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
    text: bool = False  # a sensor whose value is a game's title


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
    ShelfDef(key="shelf_current", platform=Platform.SENSOR, path=("downloads", "current"), text=True),
    ShelfDef(
        key="shelf_paused",
        platform=Platform.SENSOR,
        path=("downloads", "paused"),
        state_class=SensorStateClass.MEASUREMENT,
    ),
    ShelfDef(key="shelf_last_installed", platform=Platform.SENSOR, path=("last_installed",), text=True),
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
    ShelfDef(key="shelf_update", platform=Platform.UPDATE),  # update.ShelfUpdate
)


@callback
def has_had_pulka(hass: HomeAssistant, console: PlayGuardConsole) -> bool:
    """Whether Pulka is open on the console, or was: its entities stay in the registry."""
    prefix = f"{console.console_id}_shelf_"
    return console.has_pulka or any(
        e.unique_id.startswith(prefix)
        for e in er.async_entries_for_config_entry(er.async_get(hass), console.entry.entry_id)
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
        self._sync_hidden()

    @callback
    def _handle_update(self) -> None:
        self._sync_hidden()
        self.async_write_ha_state()

    @property
    def reports(self) -> bool:
        """Whether the Pulka open now says something of this entity."""
        return self.console.pulka_reports

    @callback
    def _sync_hidden(self) -> None:
        """Hidden while Pulka does not report, shown again when it does. Nothing
        changes until the console has said which modules it runs and an announced
        Pulka has given its state: a restart does not make them blink. What the
        user chose wins: an entity they hid stays hidden, and one they showed
        while it was hidden here is never hidden again (HIDDEN_HERE is left)."""
        console = self.console
        if console.capabilities is None or (console.has_pulka and console.pulka is None):
            return
        registry = er.async_get(self.hass)
        if (entry := registry.async_get(self.entity_id)) is None:
            return
        hidden_here = HIDDEN_HERE in entry.options.get(DOMAIN, {})
        if self.reports:
            if entry.hidden_by is er.RegistryEntryHider.INTEGRATION:
                registry.async_update_entity(self.entity_id, hidden_by=None)
                registry.async_update_entity_options(self.entity_id, DOMAIN, None)
        elif entry.hidden_by is None and not hidden_here:
            registry.async_update_entity(self.entity_id, hidden_by=er.RegistryEntryHider.INTEGRATION)
            registry.async_update_entity_options(self.entity_id, DOMAIN, {HIDDEN_HERE: True})

    @property
    def available(self) -> bool:
        """The module announced, its state known, the console shown."""
        return self.reports and (self.console.reachable or self.console.keep_values)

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
        """A number for the counts, the percents and the room; text for a game's title. Anything else: unknown."""
        value = self.read()
        if self.definition.text:  # a state holds 255 characters
            return value[:MAX_LENGTH_STATE_STATE] if isinstance(value, str) and value else None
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
    def reports(self) -> bool:
        """An older Pulka may have come back: not every build takes every order."""
        return super().reports and self.console.pulka_takes(self.order)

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
        attributes = {"ts": doc.get("ts"), **shelf_details(doc)}
        self._trigger_event(event_type, attributes)
        self.async_write_ha_state()


@callback
def async_add(
    entry: PlayGuardConfigEntry,
    platform: Platform,
    async_add_entities: AddConfigEntryEntitiesCallback,
    factory: Callable[[PlayGuardConsole, ShelfDef], ShelfEntity] | None = None,
) -> None:
    """Adds the Pulka entities of `platform`: at once those the registry
    knows (they are unavailable until Pulka reports, not lost), the others with
    the first state of an announced Pulka, a button once its order is taken."""
    console = entry.runtime_data
    definitions = [d for d in SHELF_ENTITIES if d.platform == platform]
    added: set[str] = set()

    def build(definition: ShelfDef) -> ShelfEntity:
        if factory is not None:  # a platform whose entity lives in its own module
            return factory(console, definition)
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
        if known is None and not console.pulka_reports:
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
