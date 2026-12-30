"""The play time a group of linked consoles shares: what each console's agent works out and tells.

Consoles linked in PlayGuard share their play-time settings and each day's limit. Each agent counts what the other consoles played, lowers
its own console's limit, and publishes the result, retained, on `<prefix>/<id>/playguard/common` (schema 1):
played and left for the household, the settings in force, and each linked console as it sees it. Nothing is
worked out here. An order for the group goes to one console of it, and the others follow. A console that leaves the network (or sleeps) is `away` for the others, which set its offline
buffer aside until it is back: the common time may be off meanwhile, and this is what the parents are told.

The entities are created with the first common time a console tells, on the console's own device, and are
hidden while it has no group (like Pulka's while it is closed): they keep their ids and history.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import logging
from typing import TYPE_CHECKING, Any, Final

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass
from homeassistant.components.button import ButtonEntity
from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EntityCategory, Platform, UnitOfTime
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_call_later

from .alerts import COLOR, async_notify
from .const import DOMAIN, HIDDEN_HERE, WRITE_TIMER
from .coordinator import PlayGuardConsole
from .docs import learn_more
from .entities import dig

if TYPE_CHECKING:
    from . import PlayGuardConfigEntry

_LOGGER = logging.getLogger(__name__)

# What the common time is, as the agent says it ("off": no limit today; a console without a group says it too,
# with `active` false).
STATUSES: Final = ("off", "waiting", "ok", "degraded", "isolated")
# How a linked console counts: told now, told on another day, nothing told, out of reach (its buffer set aside).
HOWS: Final = ("live", "stale", "unknown", "away")
AWAY: Final = "away"
# The orders for the group (boreale-link's reference, "Orders for the group").
ORDER_BUFFER: Final = "group_offline_cap"
ORDER_EXTRA: Final = "group_add_bonus_time"
EXTRA_PRESSES: Final = (15, 30, 60)
# How long two linked consoles may hold different play-time settings before a repair says so: the one that is
# behind takes the others' within a minute, or when PlayGuard leaves its screen.
STEP_DELAY_S: Final = 300


@dataclass(frozen=True, kw_only=True)
class GroupDef:
    """One entity of the common play time."""

    key: str  # object id, and the unique id's end
    platform: Platform
    path: tuple[str, ...] | None = None  # the minutes it shows, in the document
    press: int | None = None  # a button: the extra minutes it gives


GROUP_ENTITIES: tuple[GroupDef, ...] = (
    GroupDef(key="common_time", platform=Platform.SENSOR),
    GroupDef(key="common_played", platform=Platform.SENSOR, path=("played_min",)),
    GroupDef(key="common_left", platform=Platform.SENSOR, path=("left_min",)),
    GroupDef(key="common_console_lost", platform=Platform.BINARY_SENSOR),
    GroupDef(key="common_extra", platform=Platform.SENSOR, path=("extra_min",)),
    GroupDef(key=ORDER_BUFFER, platform=Platform.NUMBER, path=("offline_cap_min",)),
    *(GroupDef(key=f"{ORDER_EXTRA}_{m}", platform=Platform.BUTTON, press=m) for m in EXTRA_PRESSES),
)


def minutes(value: Any) -> int | None:
    """Whole minutes, None when not known."""
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def console_name(hass: HomeAssistant, console_id: str) -> str:
    """The name of a linked console: the one Home Assistant knows it by when it is set up here, else its id."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED and isinstance(other := entry.runtime_data, PlayGuardConsole):
            if other.console_id == console_id:
                return other.name
    return console_id


def members(console: PlayGuardConsole) -> list[dict[str, Any]]:
    """The consoles linked to `console`, as its agent counts them today."""
    if not console.common_active:
        return []
    out = []
    for member in (console.common or {}).get("members") or []:
        if not isinstance(member, dict) or not isinstance(console_id := member.get("id"), str) or not console_id:
            continue
        how = member.get("how")
        out.append(
            {
                "id": console_id,
                "name": console_name(console.hass, console_id),
                "online": online if isinstance(online := member.get("online"), bool) else None,
                "how": how if how in HOWS else "unknown",
                "used_min": minutes(member.get("used_min")),
                "buffer_min": minutes(member.get("buffer_min")) or 0,
                "counted_min": minutes(member.get("counted_min")),
            }
        )
    return out


def lost(console: PlayGuardConsole) -> list[dict[str, Any]]:
    """The linked consoles out of reach now: the others set their offline buffer aside."""
    return [member for member in members(console) if member["how"] == AWAY]


def consoles(hass: HomeAssistant) -> list[PlayGuardConsole]:
    """The consoles set up in Home Assistant."""
    return [
        entry.runtime_data
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED and isinstance(entry.runtime_data, PlayGuardConsole)
    ]


def linked(console: PlayGuardConsole) -> list[PlayGuardConsole]:
    """The consoles linked to `console` that are set up here."""
    ids = {member["id"] for member in members(console)}
    return [other for other in consoles(console.hass) if other.console_id in ids]


def group_id(console: PlayGuardConsole) -> str:
    """What tells one group from another: its id, else the console's own."""
    name = (console.common or {}).get("group")
    return name if isinstance(name, str) and name else console.console_id


def speaker(console: PlayGuardConsole) -> PlayGuardConsole:
    """The console an order for the group goes to: this one while it is on the broker, else a linked one that
    is, else this one (the order waits for it)."""
    if console.online is True:
        return console
    return next((other for other in linked(console) if other.online is True), console)


async def async_group_order(console: PlayGuardConsole, key: str, payload: str) -> None:
    """Sends an order for `console`'s group, to one console only: sent to two, they would hold different
    settings at the same revision."""
    target = speaker(console)
    if target is not console:
        _LOGGER.debug("%s: order %s for the group goes to %s, which is there", console.name, key, target.name)
    await target.async_order(key, WRITE_TIMER, payload)


def time_rev(console: PlayGuardConsole) -> int | None:
    """The revision of the play-time settings the console's card tells."""
    return minutes(dig(console.group_card, ("time", "rev")))


def behind(console: PlayGuardConsole) -> list[str]:
    """The linked consoles, on the broker, whose play-time settings are older than this one's."""
    if console.online is not True or (mine := time_rev(console)) is None:
        return []
    return [o.name for o in linked(console) if o.online is True and (rev := time_rev(o)) is not None and rev < mine]


class StepWatch:
    """A repair while a linked console has not taken the group's play-time settings for a few minutes. The
    console ahead raises it, naming those behind. Consoles not set up here cannot be told."""

    def __init__(self, console: PlayGuardConsole) -> None:
        self.console = console
        self.hass = console.hass
        self._issue = f"common_out_of_step_{console.console_id}"
        self._timer: CALLBACK_TYPE | None = None
        self._unsubscribe: CALLBACK_TYPE | None = None

    @callback
    def async_start(self) -> None:
        self._unsubscribe = self.console.async_add_listener(self._update)

    @callback
    def async_stop(self) -> None:
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        self._cancel()

    @callback
    def _cancel(self) -> None:
        if self._timer is not None:
            self._timer()
            self._timer = None

    @callback
    def _update(self) -> None:
        # What one console says changes what another's watch should find: each of them looks again.
        for console in consoles(self.hass):
            if console.step_watch is not None:
                console.step_watch.check()

    @callback
    def check(self) -> None:
        if not (names := behind(self.console)):
            self._cancel()
            ir.async_delete_issue(self.hass, DOMAIN, self._issue)
        elif ir.async_get(self.hass).async_get_issue(DOMAIN, self._issue) is not None:
            self._raise(names)  # its names may have changed
        elif self._timer is None:
            self._timer = async_call_later(self.hass, STEP_DELAY_S, self._late)

    @callback
    def _late(self, _now: datetime) -> None:
        self._timer = None
        if names := behind(self.console):
            _LOGGER.info("%s: %s has not taken the group's play-time settings", self.console.name, ", ".join(names))
            self._raise(names)

    @callback
    def _raise(self, names: list[str]) -> None:
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._issue,
            config_entry_id=self.console.entry.entry_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="common_out_of_step",
            learn_more_url=learn_more(self.hass, "common_out_of_step"),
            translation_placeholders={"name": self.console.name, "behind": ", ".join(names)},
        )


class GroupEntity(Entity):
    """An entity reading the console's common play time."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, console: PlayGuardConsole, definition: GroupDef) -> None:
        self.console = console
        self.definition = definition
        self._attr_unique_id = f"{console.console_id}_{definition.key}"
        self._attr_translation_key = definition.key
        self._attr_device_info = console.device_info

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.console.async_add_listener(self._handle_update))
        self._sync_hidden()

    @callback
    def _handle_update(self) -> None:
        self._sync_hidden()
        self.async_write_ha_state()

    @property
    def wanted(self) -> bool:
        """Whether the entity is shown: while the console has a group."""
        return self.console.common_active

    @callback
    def _sync_hidden(self) -> None:
        """Hidden while the console has no group, shown again when it has one. Nothing changes until the
        console has told its common time since this start. What the user chose wins, as for Pulka's."""
        if not self.console.common_told or self.console.common is None:
            return
        registry = er.async_get(self.hass)
        if (entry := registry.async_get(self.entity_id)) is None:
            return
        hidden_here = HIDDEN_HERE in entry.options.get(DOMAIN, {})
        if self.wanted:
            if entry.hidden_by is er.RegistryEntryHider.INTEGRATION:
                registry.async_update_entity(self.entity_id, hidden_by=None)
                registry.async_update_entity_options(self.entity_id, DOMAIN, None)
        elif entry.hidden_by is None and not hidden_here:
            registry.async_update_entity(self.entity_id, hidden_by=er.RegistryEntryHider.INTEGRATION)
            registry.async_update_entity_options(self.entity_id, DOMAIN, {HIDDEN_HERE: True})

    @property
    def available(self) -> bool:
        """A group, its common time told, the console shown."""
        return self.console.common_active and (self.console.reachable or self.console.keep_values)


class CommonMinutesSensor(GroupEntity, SensorEntity):
    """Played by the household today, or what this console may still play of the common time."""

    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int | None:
        return minutes(dig(self.console.common, self.definition.path))


class CommonTimeSensor(GroupEntity, SensorEntity):
    """How the common time stands, with the settings in force and each linked console."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(STATUSES)

    @property
    def native_value(self) -> str | None:
        status = (self.console.common or {}).get("status")
        return status if status in STATUSES else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        doc = self.console.common or {}
        return {
            "limit": minutes(doc.get("quota_min")),
            "offline_buffer": minutes(doc.get("offline_cap_min")),
            "reserved": minutes(doc.get("reserved_min")),
            "this_console": minutes(doc.get("own_min")),
            "other_consoles": minutes(doc.get("others_min")),
            "applied": doc.get("applied") is True,
            "conflict": doc.get("conflict") is True,
            "consoles": members(self.console),
        }


class ConsoleLostSensor(GroupEntity, BinarySensorEntity):
    """On while a linked console is out of reach: its offline buffer is set aside, the common time may be off."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool:
        return bool(lost(self.console))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        away = lost(self.console)
        return {"consoles": [member["name"] for member in away], "set_aside": sum(m["buffer_min"] for m in away)}


class GroupBufferNumber(GroupEntity, NumberEntity):
    """What a console that lost the others may still play: the group's, set through this console or a linked one."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_native_min_value = 0
    _attr_native_max_value = 1440
    _attr_native_step = 5
    _attr_mode = NumberMode.BOX

    @property
    def native_value(self) -> int | None:
        return minutes(dig(self.console.common, self.definition.path))

    async def async_set_native_value(self, value: float) -> None:
        await async_group_order(self.console, ORDER_BUFFER, str(int(round(value))))


class GroupExtraButton(GroupEntity, ButtonEntity):
    """Extra time for the whole group today, counted once whichever console plays it."""

    async def async_press(self) -> None:
        await async_group_order(self.console, self.definition.key, "PRESS")


@callback
def async_add(
    entry: PlayGuardConfigEntry, platform: Platform, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Adds the common time's entities of `platform`: at once those the registry knows (unavailable until the
    console tells its common time, not lost), the others the first time the console has a group."""
    console = entry.runtime_data
    definitions = [d for d in GROUP_ENTITIES if d.platform == platform]
    added: set[str] = set()

    def build(definition: GroupDef) -> GroupEntity:
        if platform == Platform.BINARY_SENSOR:
            return ConsoleLostSensor(console, definition)
        if platform == Platform.NUMBER:
            return GroupBufferNumber(console, definition)
        if platform == Platform.BUTTON:
            return GroupExtraButton(console, definition)
        return (CommonMinutesSensor if definition.path else CommonTimeSensor)(console, definition)

    @callback
    def add(known: set[str] | None = None) -> None:
        if known is None and not console.common_active:
            return
        new = [d for d in definitions if d.key not in added and (known is None or d.key in known)]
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


class LostWatch:
    """Tells the parents' phones when a console linked to this one goes out of reach, and takes the
    notification away when it is back. One notification per lost console, whichever console reports it."""

    def __init__(self, console: PlayGuardConsole, phones: list[str]) -> None:
        self.console = console
        self.hass = console.hass
        self.phones = phones
        self._away: set[str] | None = None  # the consoles out of reach in the last common time read
        self._unsubscribe: CALLBACK_TYPE | None = None

    @callback
    def async_start(self) -> None:
        self._unsubscribe = self.console.async_add_listener(self._update)

    @callback
    def async_stop(self) -> None:
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None

    @callback
    def _update(self) -> None:
        console = self.console
        if not console.common_told or console.common is None or console.online is not True:
            return  # nothing told, or an old word of a console that is itself away
        away = {member["id"]: member for member in lost(console)}
        before, self._away = self._away, set(away)
        if before is None:
            return  # what Home Assistant finds when it starts is no news
        for console_id in sorted(set(away) - before):
            member = away[console_id]
            _LOGGER.info(
                "%s: the linked console %s is out of reach, %d min set aside for it",
                console.name,
                member["name"],
                member["buffer_min"],
            )
            self._send(console_id, member["name"], member["buffer_min"])
        for console_id in sorted(before - set(away)):
            _LOGGER.info(
                "%s: the linked console %s is counted again", console.name, console_name(self.hass, console_id)
            )
            self._send(console_id)

    def _send(self, console_id: str, name: str | None = None, minutes: int = 0) -> None:
        self.console.entry.async_create_background_task(
            self.hass, self._async_send(console_id, name, minutes), f"{DOMAIN} {console_id} out of reach"
        )

    async def _async_send(self, console_id: str, name: str | None, minutes: int) -> None:
        data: dict[str, Any] = {"tag": f"{DOMAIN}_{console_id}_lost"}
        if name is None:
            await async_notify(self.hass, self.phones, "clear_notification", None, data)
            return
        texts = await self.console.async_texts()

        def text(key: str) -> str:
            return texts[f"component.{DOMAIN}.exceptions.alert_{key}.message"].format(name=name, minutes=minutes)

        data |= {"channel": text("channel"), "color": COLOR}
        await async_notify(self.hass, self.phones, text("lost_text"), text("lost"), data)
