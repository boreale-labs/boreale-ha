"""Boréale: the Boréale homebrews in Home Assistant, through MQTT (for now
PlayGuard, a Nintendo Switch's parental controls).

PlayGuard (https://github.com/boreale-labs/PlayGuard) publishes the console's
state, play time and events on an MQTT broker and takes orders from it. This
integration finds the consoles on the broker by itself, replaces the
console's own Home Assistant discovery with the same entities, adds game names,
the week's play time and long-term statistics, and offers services. It was
the integration "playguard" before Boréale: its entries are taken over.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import partial
import logging
from time import monotonic  # (not `import time`: the platform module time.py is in the package)
from typing import Any, cast

from homeassistant.components import mqtt, persistent_notification
from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import IntegrationNotFound, async_get_integration

from . import bridge, dashboard, people
from .alerts import Alerts
from .const import (
    ALERT_CONSOLE_LOST,
    CONF_ALERTS,
    CONF_CONSOLE_ID,
    CONF_FORMER_IDS,
    CONF_IMPORTED,
    CONF_KIND,
    CONF_PHONES,
    CONF_PREFIX,
    CONF_TREE,
    CONF_UNPUBLISHED,
    CONF_WHEN,
    CONSOLE_ID_RE,
    DOMAIN,
    KIND_BRIDGE,
    LEGACY_DOMAIN,
    RETIRED,
)
from .coordinator import PlayGuardConsole
from .docs import learn_more
from .group import LostWatch, StepWatch
from .services import async_setup_services
from .statistics import async_move_statistics

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CALENDAR,
    Platform.EVENT,
    Platform.IMAGE,
    Platform.LOCK,
    Platform.MEDIA_PLAYER,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TIME,
    Platform.UPDATE,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# A bridge's entry holds a BridgeHub instead (bridge.py) and sets up only these platforms.
BRIDGE_PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.EVENT,
    Platform.SENSOR,
    Platform.UPDATE,
]

TAKEN_OVER_ISSUE = "taken_over"
_CLOSED_MARKER = "no_playguard"  # what entries below 1.4 kept in `unpublished` while PlayGuard was closed

type PlayGuardConfigEntry = ConfigEntry[PlayGuardConsole]


def is_bridge(entry: ConfigEntry[Any]) -> bool:
    return entry.data.get(CONF_KIND) == KIND_BRIDGE


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """The services, and the dashboard's script and data, once for every console."""
    async_setup_services(hass)
    await dashboard.async_setup(hass)
    return True


_APP_CLOSED_OPTION = "app_closed_hours"  # dropped by the 1.4 to 1.5 step


async def async_migrate_entry(hass: HomeAssistant, entry: PlayGuardConfigEntry) -> None:
    """1.1 to 1.2: no sensor per game any more, nor its option. Each game stays
    on Games installed (its games attribute) and in the statistics.
    1.2 to 1.3: the lock Parental controls replaces the switch Unlocked, the
    button Turn parental controls back on and the binary sensor Temporarily
    unlocked. (An entry from a newer integration, Home Assistant refuses
    before asking.)
    1.3 to 1.4: PlayGuard closed no longer takes its entities out of the
    registry (they stay, unavailable): the marker the entry kept for it is
    dropped. Remove this step, and the constant, once no entry below 1.4 is
    expected (after the release that brings it has been out for a few months).
    1.4 to 1.5: no alert for PlayGuard closed for hours, nor its option
    (`app_closed_hours`): the key is dropped. Remove this step, and the key,
    once no entry below 1.5 is expected (a few months after the release).
    1.5 to 1.6: the ids the console had before are kept in the entry
    (CONF_FORMER_IDS), read once from the entity registry (former_ids). Remove
    this step, and that reading, once no entry below 1.6 is expected (a few
    months after the release).
    Returns nothing; a failure raises (Home Assistant then shows the entry as
    failed to migrate, with the error), as the core's own integrations do."""
    if not is_bridge(entry):
        _retire(hass, entry, entry.minor_version)
        if entry.minor_version < 4:
            unpublished = [k for k in entry.data.get(CONF_UNPUBLISHED, ()) if k != _CLOSED_MARKER]
            data = {k: v for k, v in entry.data.items() if k != CONF_UNPUBLISHED}
            if unpublished:
                data[CONF_UNPUBLISHED] = unpublished
            hass.config_entries.async_update_entry(entry, data=data)
        if former := former_ids(hass, entry):
            hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_FORMER_IDS: former})
    options = {k: v for k, v in entry.options.items() if k != _APP_CLOSED_OPTION}
    hass.config_entries.async_update_entry(entry, options=options, minor_version=6)


def _retire(hass: HomeAssistant, entry: PlayGuardConfigEntry, minor_version: int) -> None:
    """What an entry of `minor_version` had and no longer has (see above)."""
    registry = er.async_get(hass)
    console_id = entry.data[CONF_CONSOLE_ID]
    retired = {f"{console_id}_{key}": platform for platform, key in RETIRED}
    for reg in er.async_entries_for_config_entry(registry, entry.entry_id):
        game = minor_version < 2 and reg.unique_id.startswith(f"{console_id}_game_")
        if (game and reg.domain == Platform.SENSOR) or retired.get(reg.unique_id) == reg.domain:
            registry.async_remove(reg.entity_id)
    if "game_sensors" in entry.options:
        options = {k: v for k, v in entry.options.items() if k != "game_sensors"}
        hass.config_entries.async_update_entry(entry, options=options)


async def _async_legacy_installed(hass: HomeAssistant) -> bool:
    """Whether Home Assistant still finds the integration before Boréale (its
    folder custom_components/playguard) on disk."""
    try:
        await async_get_integration(hass, LEGACY_DOMAIN)
    except IntegrationNotFound:
        return False
    return True


async def async_sync_taken_over_issue(hass: HomeAssistant, create: bool = False) -> None:
    """The repair that says the consoles moved from the old integration, kept
    true. Right after a take-over (`create`) it is made, asking to remove the
    old integration if Home Assistant still finds it. At every later start an
    existing one follows what is on disk: still found, it asks for the removal;
    removed since (it is persistent, so it would else stay for ever), the
    request goes away. The notice that the actions' names changed stays, until
    ignored."""
    registry = ir.async_get(hass)
    issue = registry.async_get_issue(DOMAIN, TAKEN_OVER_ISSUE)
    if issue is None and not create:
        return
    installed = await _async_legacy_installed(hass)
    if issue is not None and not create:
        if installed == (issue.translation_key == "taken_over_installed"):
            return
        if not installed and issue.translation_key == "taken_over_installed":
            _LOGGER.info("The integration %s is gone: its repair is closed", LEGACY_DOMAIN)
            ir.async_delete_issue(hass, DOMAIN, TAKEN_OVER_ISSUE)
            return
    _LOGGER.debug(
        "Repair %s: the integration %s is %s", TAKEN_OVER_ISSUE, LEGACY_DOMAIN, "found" if installed else "gone"
    )
    ir.async_create_issue(
        hass,
        DOMAIN,
        TAKEN_OVER_ISSUE,
        is_fixable=False,
        is_persistent=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key="taken_over_installed" if installed else "taken_over",
        learn_more_url=learn_more(hass, "taken_over"),
        translation_placeholders={"legacy": LEGACY_DOMAIN},
    )


async def _async_take_over(hass: HomeAssistant, entry: PlayGuardConfigEntry) -> None:
    """An entry imported from the integration before Boréale ("playguard"):
    its device and entities move to this one, entity ids, history, names,
    areas and dashboards included; the long-term statistics keep their ids
    (STATISTICS_SOURCE). The old entry is then removed, and ignored there,
    so the old integration, if still installed, does not offer the console
    again."""
    data = {k: v for k, v in entry.data.items() if k != CONF_IMPORTED}
    old = hass.config_entries.async_get_entry(entry.data[CONF_IMPORTED])
    if old is not None and old.domain == LEGACY_DOMAIN:
        if old.state is ConfigEntryState.LOADED:
            await hass.config_entries.async_unload(old.entry_id)
        console_id = data[CONF_CONSOLE_ID]
        devices = dr.async_get(hass)
        device = devices.async_get_device_by_identifier((LEGACY_DOMAIN, console_id), old.entry_id)
        # The entities first: a device moved to another entry takes away
        # the entities still on the entry it leaves.
        entities = er.async_get(hass)
        for reg in er.async_entries_for_config_entry(entities, old.entry_id):
            try:
                entities.async_update_entity_platform(
                    reg.entity_id,
                    DOMAIN,
                    new_config_entry_id=entry.entry_id,
                    new_device_id=device.id if device is not None else None,
                )
            except ValueError as err:  # still loaded: the old entry would not unload
                _LOGGER.warning("%s: %s stays with %s: %s", entry.title, reg.entity_id, LEGACY_DOMAIN, err)
        if device is not None:
            devices.async_update_device(
                device.id, new_config_entry_id=entry.entry_id, new_identifiers={(DOMAIN, console_id)}
            )
        _retire(hass, entry, old.minor_version)
        await hass.config_entries.async_remove(old.entry_id)
        _LOGGER.info("%s: taken over from the integration %s", entry.title, LEGACY_DOMAIN)
        if await _async_legacy_installed(hass):
            await hass.config_entries.flow.async_init(
                LEGACY_DOMAIN,
                context={"source": SOURCE_IGNORE},
                data={"unique_id": entry.unique_id, "title": entry.title},
            )
        await async_sync_taken_over_issue(hass, create=True)
    hass.config_entries.async_update_entry(entry, data=data)


def former_ids(hass: HomeAssistant, entry: ConfigEntry) -> list[str]:
    """The ids the console of `entry` had before its present one. An entry of
    before 1.6 did not keep them: the entity registry has the last one, in the
    unique ids its entities had (a flow may ask before the entry migrates)."""
    if CONF_FORMER_IDS in entry.data or entry.minor_version >= 6:
        return list(entry.data.get(CONF_FORMER_IDS, ()))
    before = {
        (reg.previous_unique_id or "").partition("_")[0]
        for reg in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    }
    return sorted(i for i in before if CONSOLE_ID_RE.match(i) and i != entry.data[CONF_CONSOLE_ID])


@callback
def async_add_former_id(hass: HomeAssistant, entry: ConfigEntry, console_id: str) -> None:
    """`console_id` is one the console of `entry` had before."""
    former = [*(i for i in former_ids(hass, entry) if i != console_id), console_id]
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_FORMER_IDS: former})


async def async_merge_console(
    hass: HomeAssistant, entry: PlayGuardConfigEntry, console_id: str, prefix: str, tree: int
) -> None:
    """The console of `entry` came back under another id (reset, reinstall:
    the id is new): the entry follows it. Its entities (entity ids, names,
    areas, history, dashboards) and its device are renamed to the new id and the
    entry reloads on the new topics. Its long-term statistics are copied under
    the new id too, then cleared under the old one (statistics.py). The old id
    stays known (CONF_FORMER_IDS): what it left on the broker is not proposed.
    """
    old_id = entry.data[CONF_CONSOLE_ID]
    former = [*(i for i in former_ids(hass, entry) if i not in (console_id, old_id)), old_id]
    if entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(entry.entry_id)
    entities = er.async_get(hass)
    for reg in er.async_entries_for_config_entry(entities, entry.entry_id):
        if reg.unique_id.startswith(f"{old_id}_"):
            entities.async_update_entity(
                reg.entity_id, new_unique_id=f"{console_id}_{reg.unique_id.removeprefix(old_id + '_')}"
            )
    devices = dr.async_get(hass)
    if (device := devices.async_get_device_by_identifier((DOMAIN, old_id), entry.entry_id)) is not None:
        devices.async_update_device(device.id, new_identifiers={(DOMAIN, console_id)})
    # Its repairs name the old id: those that still hold are told again under the new one.
    for domain, issue_id in list(ir.async_get(hass).issues):
        if domain == DOMAIN and issue_id.endswith(f"_{old_id}"):
            ir.async_delete_issue(hass, DOMAIN, issue_id)
    persistent_notification.async_dismiss(hass, f"{DOMAIN}_{old_id}_refused")
    await async_move_statistics(hass, old_id, console_id)
    hass.config_entries.async_update_entry(
        entry,
        unique_id=console_id,
        data={
            **entry.data,
            CONF_CONSOLE_ID: console_id,
            CONF_PREFIX: prefix,
            CONF_TREE: tree,
            CONF_FORMER_IDS: former,
        },
    )
    _LOGGER.info("%s: its console is now %s (was %s): entities and device moved", entry.title, console_id, old_id)
    hass.config_entries.async_schedule_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: PlayGuardConfigEntry) -> None:
    """One console, or one bridge. A start that cannot happen yet raises
    ConfigEntryNotReady (Home Assistant retries it by itself, with a growing
    delay) instead of returning False."""
    started = monotonic()
    if not is_bridge(entry):
        dashboard.async_load(hass)  # first: a page opened while MQTT is awaited has the cards too
    if not await mqtt.async_wait_for_mqtt_client(hass):
        raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="mqtt_not_ready")
    if is_bridge(entry):
        hub = await bridge.async_setup_entry(hass, cast("bridge.BridgeConfigEntry", entry))
        await hass.config_entries.async_forward_entry_setups(entry, BRIDGE_PLATFORMS)
        entry.async_on_unload(hub.async_stop)
        await _async_start(entry, hub.async_start)  # after the platforms: the retained state arrives at once
        return
    if CONF_IMPORTED in entry.data:
        await _async_take_over(hass, entry)
    else:
        await async_sync_taken_over_issue(hass)
    console = PlayGuardConsole(hass, entry)
    entry.runtime_data = console
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Undone on unload, and when a subscription fails half way.
    entry.async_on_unload(console.async_stop)
    # A person's time comes from several consoles: each one's news reaches their sensors.
    said = partial(async_dispatcher_send, hass, people.SIGNAL)
    entry.async_on_unload(console.async_add_listener(said))
    entry.async_on_unload(said)  # gone: what it counted is not any more
    console.step_watch = StepWatch(console)
    console.step_watch.async_start()
    entry.async_on_unload(console.step_watch.async_stop)
    if (options := entry.options.get(CONF_ALERTS)) and options[CONF_PHONES]:
        alerts = Alerts(console, options)
        alerts.async_start()
        entry.async_on_unload(alerts.async_stop)
        if ALERT_CONSOLE_LOST in options[CONF_WHEN]:
            watch = LostWatch(console, options[CONF_PHONES])
            watch.async_start()
            entry.async_on_unload(watch.async_stop)
    # After the platforms: the retained documents arrive at once.
    _LOGGER.debug("%s: platforms up in %.2f s (MQTT wait and take-over included)", entry.title, monotonic() - started)
    await _async_start(entry, console.async_start)
    _LOGGER.debug("%s: set up in %.2f s", entry.title, monotonic() - started)


async def _async_start(entry: PlayGuardConfigEntry, start: Callable[[], Awaitable[None]]) -> None:
    """The subscriptions of an entry. MQTT refusing them (the broker or its
    client is going away) is a start for later, not a failure of the entry."""
    try:
        await start()
    except HomeAssistantError as err:
        _LOGGER.warning("%s: its MQTT subscriptions failed, new try later: %s", entry.title, err)
        raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="mqtt_not_ready") from err


async def async_unload_entry(hass: HomeAssistant, entry: PlayGuardConfigEntry) -> None:
    """A platform that does not unload leaves the entry failed to unload."""
    if not await hass.config_entries.async_unload_platforms(entry, BRIDGE_PLATFORMS if is_bridge(entry) else PLATFORMS):
        raise ConfigEntryError(translation_domain="homeassistant", translation_key="async_unload_entry_failed")
    if not is_bridge(entry):
        dashboard.async_unload(hass, entry)


async def async_remove_entry(hass: HomeAssistant, entry: PlayGuardConfigEntry) -> None:
    """The console's own discovery comes back when the integration goes, and
    the console forgets the integration's version. (A bridge has nothing to give back.)"""
    if is_bridge(entry) or not mqtt.mqtt_config_entry_enabled(hass):
        return
    console = PlayGuardConsole(hass, entry)
    try:
        await console.async_send("discovery", "ON")
        await console.async_clear_version()
    except (HomeAssistantError, KeyError) as err:  # KeyError: MQTT never set up
        _LOGGER.warning("%s: the console's own discovery could not be turned back on: %r", console.base, err)
