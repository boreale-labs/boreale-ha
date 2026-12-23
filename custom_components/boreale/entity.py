"""The base of every PlayGuard entity."""

from __future__ import annotations

from typing import Any

from homeassistant.const import EntityCategory
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .coordinator import PlayGuardConsole
from .entities import EntityDef, dig


class PlayGuardEntity(Entity):
    """An entity reading the console's documents."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    # Counted from the state's time or from when the console spoke: written
    # again by a state that only moved in time.
    follows_clock = False

    def __init__(self, console: PlayGuardConsole, definition: EntityDef) -> None:
        self.console = console
        self.definition = definition
        self._attr_unique_id = f"{console.console_id}_{definition.key}"
        self._attr_translation_key = definition.key
        self._attr_device_info = console.device_info
        self._attr_entity_registry_enabled_default = definition.enabled and not definition.rare
        self._attr_entity_category = self._category()

    def _category(self) -> EntityCategory | None:
        """The section of the device page. An entity already registered stays
        in its own: a section also decides what an area's actions and the
        voice assistants reach."""
        category = self.definition.category
        if self.definition.section is None:
            return EntityCategory(category) if category else None
        registry = er.async_get(self.console.hass)
        entity_id = registry.async_get_entity_id(self.definition.platform, DOMAIN, self._attr_unique_id or "")
        if entity_id and (entry := registry.async_get(entity_id)):
            return entry.entity_category
        return EntityCategory(self.definition.section)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.console.async_add_listener(self._handle_update, clock=self.follows_clock))

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Nothing here depends on the entity id: it may change in place
        (Home Assistant 2026.11 and later; not called before)."""
        super().async_entity_id_changed(old_entity_id)

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """Known once the console's document arrived (retained: at once after
        a restart), while the console is shown (`shown`)."""
        return self.console.document(self.definition.topic) is not None and self.shown

    @property
    def shown(self) -> bool:
        """While the console is on the broker (its last will says when it is
        not), or while the entry keeps the last values. A control keeps its
        last value then too: what it sends waits on the broker, retained, and
        is carried out when the console wakes up."""
        return (self.console.reachable or self.console.keep_values) and not self.playguard_closed

    @property
    def playguard_closed(self) -> bool:
        """PlayGuard's app is closed while the agent stays on the broker
        (`capabilities` lists no PlayGuard module): what needs its documents
        is unavailable, not removed, so that dashboards and automations keep
        their entities."""
        return self.definition.playguard and self.console.playguard_absent

    def read(self) -> Any:
        """This entity's value in its document (not `value`: NumberEntity has one)."""
        doc = self.console.document(self.definition.topic)
        value = dig(doc, self.definition.path)
        if value is None and self.definition.fallback:
            value = dig(doc, self.definition.fallback)
        return value

    async def async_order(self, payload: str) -> None:
        """Sends this entity's order (retained: it waits if the console sleeps)."""
        await self.console.async_order(self.definition.key, self.definition.write, payload)
