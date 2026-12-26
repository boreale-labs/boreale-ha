"""Finding the consoles: by MQTT discovery, or by hand."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
import logging
import re
from typing import Any

from homeassistant.components import mqtt
from homeassistant.components.mqtt import ReceiveMessage, valid_publish_topic
from homeassistant.components.mqtt.const import CONF_BROKER, CONF_TRANSPORT, DOMAIN as MQTT_DOMAIN, TRANSPORT_WEBSOCKETS
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_PORT, CONF_TOKEN, CONF_URL
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import area_registry as ar, device_registry as dr
from homeassistant.helpers.selector import (
    AreaSelector,
    DeviceSelector,
    DeviceSelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.mqtt import MqttServiceInfo, ReceivePayloadType
from homeassistant.helpers.translation import async_get_translations
import probatio

from . import async_add_former_id, async_merge_console, former_ids
from .alerts import PHONE_DOMAIN, async_phones, async_say_hello
from .bridge import BridgeHub, bridge_of, parse_state
from .bridge_maintenance import BridgeApi, BridgeApiError, bridge_address
from .const import (
    ALERTS,
    CONF_ALERTS,
    CONF_BEFORE,
    CONF_BRIDGE_API,
    CONF_BRIDGE_ID,
    CONF_BRIDGE_PREFIX,
    CONF_CONSOLE_ID,
    CONF_FORMER_IDS,
    CONF_IMPORTED,
    CONF_KEEP_VALUES,
    CONF_KIND,
    CONF_MINUTES,
    CONF_NOTIFY_REFUSED,
    CONF_PHONES,
    CONF_PREFIX,
    CONF_TAKE_OVER,
    CONF_TREE,
    CONF_WHEN,
    CONSOLE_ID_RE,
    DEFAULT_BRIDGE_PREFIX,
    DEFAULT_PREFIX,
    DOMAIN,
    KIND_BRIDGE,
    LEGACY_DOMAIN,
    MODULE,
    tree_prefix,
    tree_topic,
)
from .coordinator import PlayGuardConsole, _json
from .dashboard import async_dashboard_path

_LOGGER = logging.getLogger(__name__)
# How long a flow waits for the console's state on the broker. Retained, it
# comes at once when the console ever published, even asleep.
STATE_TIMEOUT = 10.0
# The system document is retained: it is there at once or not at all.
SYSTEM_TIMEOUT = 3.0
# How long adding a console by hand listens for the consoles' states, retained
# under a prefix of one level or two, on either tree, before it lists them.
SCAN_TIMEOUT = 3.0
SCAN_TOPICS = ("+/+/state", "+/+/+/state", "+/+/+/+/state", "+/+/system", "+/+/+/system")
CONF_AREA = "area"
CONF_ADVANCED = "advanced"
CONF_CONSOLE = "console"
CONF_MERGE = "merge"
MANUAL = "manual"  # the list's last choice: another console, by its id

# Where the first steps after a console lead, in Home Assistant itself.
# (`target`: the page is loaded again. One opened before the first console does not have the dashboard's
# script, and Home Assistant would not offer Boréale; the pages' own links do not load anything.)
DASHBOARDS_LINK = '<a href="/config/lovelace/dashboards" target="_self">'
ALERTS_URL = "/config/integrations/integration/boreale"
ADD_MQTT_URL = "/config/integrations/dashboard/add?domain=mqtt"
MQTT_URL = "/config/integrations/integration/mqtt"
# A broker only Home Assistant reaches by this name: itself, or one of its apps (core-mosquitto, a0d7b954-emqx).
OWN_BROKER_RE = re.compile(r"localhost|127\..*|::1|(core|local|[0-9a-f]{8})-[\w-]+")

BRIDGE_SCHEMA = probatio.Schema({probatio.Required(CONF_BRIDGE_PREFIX, default=DEFAULT_BRIDGE_PREFIX): str})
TOKEN_FIELD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off"))
BRIDGE_API_SCHEMA = probatio.Schema(
    {
        probatio.Optional(CONF_URL): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
        probatio.Optional(CONF_TOKEN): TOKEN_FIELD,
    }
)
TOKEN_SCHEMA = probatio.Schema({probatio.Required(CONF_TOKEN): TOKEN_FIELD})
MANUAL_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_CONSOLE_ID): str,
        probatio.Required(CONF_ADVANCED): section(
            probatio.Schema({probatio.Required(CONF_PREFIX, default=DEFAULT_PREFIX): str}), {"collapsed": True}
        ),
    }
)
CONFIRM_SCHEMA = probatio.Schema({probatio.Optional(CONF_AREA): AreaSelector()})
RECONFIGURE_SCHEMA = probatio.Schema({probatio.Required(CONF_PREFIX): str})
ALERTS_SCHEMA = probatio.Schema(
    {
        probatio.Optional(CONF_PHONES, default=list): DeviceSelector(
            DeviceSelectorConfig(filter=[{"integration": PHONE_DOMAIN}], multiple=True)
        ),
        probatio.Optional(CONF_WHEN, default=lambda: list(ALERTS)): SelectSelector(
            SelectSelectorConfig(
                options=list(ALERTS), multiple=True, mode=SelectSelectorMode.LIST, translation_key="alerts"
            )
        ),
        probatio.Required(CONF_BEFORE, default=10): NumberSelector(
            NumberSelectorConfig(min=5, max=60, step=5, unit_of_measurement="min")
        ),
        probatio.Required(CONF_MINUTES, default=15): NumberSelector(
            NumberSelectorConfig(min=5, max=180, step=5, unit_of_measurement="min")
        ),
    }
)
OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_TAKE_OVER, default=True): bool,
        probatio.Required(CONF_KEEP_VALUES, default=True): bool,
        probatio.Required(CONF_NOTIFY_REFUSED, default=True): bool,
    }
)


def _valid_prefix(prefix: str, console_id: str) -> bool:
    try:
        valid_publish_topic(f"{prefix}/{console_id}/state")
    except probatio.Invalid:
        return False
    return True


def _state(payload: str | bytes | bytearray) -> dict[str, Any] | None:
    """A PlayGuard state document, else None."""
    doc = _json(payload)  # capped in size and depth, as every reader of the broker
    return doc if doc is not None and "schema" in doc else None


def _where(topic: str) -> tuple[str, str, int] | None:
    """A state topic's (prefix, console id, tree), else None:
    `<prefix>/<id>/state` (tree 1) or `<prefix>/<id>/playguard/state` (tree 2).
    The console's system document (`<prefix>/<id>/system`, tree 2) says the
    same of a console that runs without PlayGuard."""
    parts = topic.split("/")
    if len(parts) >= 3 and parts[-1] == "system" and CONSOLE_ID_RE.match(parts[-2]):
        return "/".join(parts[:-2]), parts[-2], 2
    if len(parts) < 3 or parts[-1] != "state":
        return None
    tree = 2 if len(parts) >= 4 and parts[-2] == MODULE and CONSOLE_ID_RE.match(parts[-3]) else 1
    parts = parts[: -1 - (tree - 1)]
    if not CONSOLE_ID_RE.match(parts[-1]):
        return None
    return "/".join(parts[:-1]), parts[-1], tree


def _name_of(doc: dict[str, Any]) -> str:
    """The console's name in its state (the name PlayGuard was given) or, in a
    system document, its nickname."""
    named = (doc.get("console") or {}).get("name") or (doc.get("hardware") or {}).get("nickname")
    return named if isinstance(named, str) and named else "Nintendo Switch"


def _broker(hass: HomeAssistant) -> str:
    """The broker's address, as a console can reach it: what to type on the console."""
    [entry, *_] = hass.config_entries.async_entries(MQTT_DOMAIN, include_ignore=False, include_disabled=False)
    host, port = str(entry.data.get(CONF_BROKER, "")), entry.data.get(CONF_PORT, 1883)
    if OWN_BROKER_RE.fullmatch(host) and hass.config.api is not None:
        host = hass.config.api.local_ip
    # Over websockets, the port is not the one a console uses.
    return host if entry.data.get(CONF_TRANSPORT) == TRANSPORT_WEBSOCKETS else f"{host}:{port}"


def _area_named(hass: HomeAssistant, name: str) -> str | None:
    """The area that has the console's name ("Living room"), the likely one."""
    areas = ar.async_get(hass)
    area = areas.async_get_area_by_name(name) or next(iter(areas.async_get_areas_by_alias(name)), None)
    return area.id if area is not None else None


async def _async_alerts(hass: HomeAssistant, user_input: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """The alerts' form as the options keep it, and its errors: a phone chosen must take notifications."""
    phones = user_input[CONF_PHONES]
    alerts = {
        CONF_PHONES: phones,
        CONF_WHEN: [alert for alert in ALERTS if alert in user_input[CONF_WHEN]],
        CONF_BEFORE: int(user_input[CONF_BEFORE]),
        CONF_MINUTES: int(user_input[CONF_MINUTES]),
    }
    reached = await async_phones(hass, phones)
    return alerts, {} if len(reached) == len(phones) else {CONF_PHONES: "phone_silent"}


async def _async_api_error(hass: HomeAssistant, entry: ConfigEntry, url: str, token: str) -> str | None:
    """Why the bridge's API cannot be used with this token, None when it can."""
    hub = entry.runtime_data if entry.state is ConfigEntryState.LOADED else None
    name = hub.name if isinstance(hub, BridgeHub) and hub.state is not None else None
    try:
        await BridgeApi(hass, url, token).async_check(name)
    except BridgeApiError as err:
        _LOGGER.debug("%s: the API of the bridge cannot be used: %s", entry.title, err)
        return err.key
    return None


def _posix(value: Any) -> int | None:
    """A state's `ts` (the POSIX time it was built), else None."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _moved_back(entry: ConfigEntry | None, prefix: str, tree: int, doc: dict[str, Any]) -> bool:
    """Whether a known console's entry follows it to `prefix`: only for a
    state newer than the last one its coordinator read. A state left
    retained under the console's former prefix is older, and an entry not
    loaded yet waits for the console's next state (every poll interval).
    An entry on tree 1 follows the console to tree 2 by itself."""
    if entry is None:
        return False
    known, known_tree = entry.data.get(CONF_PREFIX, DEFAULT_PREFIX), entry.data.get(CONF_TREE, 1)
    if (known, known_tree) == (prefix, tree) or (known_tree, tree) == (1, 2) and tree_prefix(known) == prefix:
        return False
    if entry.state is not ConfigEntryState.LOADED or (console := getattr(entry, "runtime_data", None)) is None:
        return False
    found, last = _posix(doc.get("ts")), _posix((console.state or {}).get("ts"))
    return found is not None and last is not None and last < found


def _bridge_moved(entry: ConfigEntry, found: MqttServiceInfo) -> bool:
    """Whether a known bridge's entry follows it to where this state was found: when the bridge publishes it
    now, or when it is newer than the last one read. One left retained under its former prefix, which every
    start of Home Assistant finds again, is neither."""
    if not found.retain:
        return True
    hub = entry.runtime_data if entry.state is ConfigEntryState.LOADED else None
    known = _posix((hub.state or {}).get("ts")) if isinstance(hub, BridgeHub) else None
    last = _posix((parse_state(found.payload) or {}).get("ts"))
    return known is not None and last is not None and known < last


async def _async_wait_for_state(
    hass: HomeAssistant, prefix: str, console_id: str
) -> tuple[dict[str, Any], str, int] | None:
    """The console's state on the broker under this prefix, on tree 1, or on
    tree 2 where that prefix goes (the old default "playguard" to
    "boreale"): (state, prefix, tree), or None."""
    received: asyncio.Future[tuple[dict[str, Any], str, int]] = hass.loop.create_future()

    @callback
    def _on_state(msg: ReceiveMessage) -> None:
        if (doc := _state(msg.payload)) is not None and (where := _where(msg.topic)) and not received.done():
            received.set_result((doc, where[0], where[2]))

    unsubscribe = [
        await mqtt.async_subscribe(hass, tree_topic(at, console_id, tree, "state"), _on_state, qos=1)
        for at, tree in ((prefix, 1), (tree_prefix(prefix), 2))
    ]
    unsubscribe.append(  # a console without PlayGuard says nothing on `state`
        await mqtt.async_subscribe(hass, tree_topic(tree_prefix(prefix), console_id, 2, "system"), _on_state, qos=1)
    )
    try:
        async with asyncio.timeout(STATE_TIMEOUT):
            return await received
    except TimeoutError:
        return None
    finally:
        for remove in unsubscribe:
            remove()


def _former_of(doc: dict[str, Any] | None) -> str | None:
    """The id the console had before (a system document's `identity.former_id`),
    only when the console's id now comes from its NAND (`id_source` "nand"): a
    console that cannot read it keeps its stored id and has no former one."""
    identity = (doc or {}).get("identity")
    if not isinstance(identity, dict) or identity.get("id_source") != "nand":
        return None
    former = identity.get("former_id")
    return former if isinstance(former, str) and CONSOLE_ID_RE.match(former) else None


async def _async_wait_for_retained[T](
    hass: HomeAssistant, topic: str, read: Callable[[ReceivePayloadType], T | None]
) -> T | None:
    """What `read` makes of a retained message (it comes at once), else None."""
    received: asyncio.Future[T] = hass.loop.create_future()

    @callback
    def _on_message(msg: ReceiveMessage) -> None:
        if (value := read(msg.payload)) is not None and not received.done():
            received.set_result(value)

    unsubscribe = await mqtt.async_subscribe(hass, topic, _on_message, qos=1)
    try:
        async with asyncio.timeout(SYSTEM_TIMEOUT):
            return await received
    except TimeoutError:
        return None
    finally:
        unsubscribe()


async def _async_wait_for_system(hass: HomeAssistant, prefix: str, console_id: str) -> dict[str, Any] | None:
    """The console's system document, else None."""
    return await _async_wait_for_retained(hass, tree_topic(prefix, console_id, 2, "system"), _state)


async def _async_is_online(hass: HomeAssistant, prefix: str, console_id: str, tree: int) -> bool:
    """Whether the broker says a console not set up is connected."""
    topic = tree_topic(prefix, console_id, tree, "availability")
    return await _async_wait_for_retained(hass, topic, lambda payload: payload) == "online"


async def _async_scan(hass: HomeAssistant) -> dict[str, tuple[str, str, int, int, bool]]:
    """The consoles whose state is on the broker: {id: (prefix, name, ts, tree,
    whether it has PlayGuard)},
    the newest state when one is under two prefixes (a console moved)."""
    found: dict[str, tuple[str, str, int, int, bool]] = {}
    by_state: set[str] = set()  # the consoles whose state was seen: its name and time win over the system document's

    @callback
    def _on_state(msg: ReceiveMessage) -> None:
        if (where := _where(msg.topic)) is None or (doc := _state(msg.payload)) is None:
            return
        prefix, console_id, tree = where
        is_system = msg.topic.endswith("/system")
        if is_system and console_id in by_state:
            return
        if not is_system:
            if console_id not in by_state:
                found.pop(console_id, None)  # what its system document gave
            by_state.add(console_id)
        ts = _posix(doc.get("ts")) or 0
        if console_id not in found or found[console_id][2] < ts:
            found[console_id] = (prefix, _name_of(doc), ts, tree, not is_system)

    unsubscribe = [await mqtt.async_subscribe(hass, topic, _on_state, qos=0) for topic in SCAN_TOPICS]
    try:
        await asyncio.sleep(SCAN_TIMEOUT)
    finally:
        for remove in unsubscribe:
            remove()
    return found


async def _async_wait_for_bridge(
    hass: HomeAssistant, prefix: str, bridge_id: str | None = None, skip: set[str] | None = None
) -> tuple[str, str, str] | None:
    """The first bridge (not in `skip`) whose state is on the broker under `prefix`: (prefix, id, name), else
    None. A state is retained, so it comes at once when the bridge ever published."""
    found: asyncio.Future[tuple[str, str, str]] = hass.loop.create_future()

    @callback
    def _on_state(msg: ReceiveMessage) -> None:
        who = bridge_of(msg.topic, msg.payload)
        if who is not None and who[0] == prefix and who[1] not in (skip or set()) and not found.done():
            found.set_result(who)

    unsub = await mqtt.async_subscribe(hass, f"{prefix}/{bridge_id or '+'}/state", _on_state, 1)
    try:
        async with asyncio.timeout(STATE_TIMEOUT):
            return await found
    except TimeoutError:
        return None
    finally:
        unsub()


class PlayGuardConfigFlow(ConfigFlow, domain=DOMAIN):
    """A console per entry, its id as the unique id."""

    VERSION = 1
    # 2: no sensor per game, nor its option (the migration in __init__.py).
    # 4: PlayGuard closed keeps its entities (the migration drops the marker it left).
    # 5: no alert for PlayGuard closed, nor its option (the migration drops it).
    # 6: the ids the console had before are kept in the entry (the migration reads the last one).
    MINOR_VERSION = 6

    def __init__(self) -> None:
        self._console_id = ""
        self._prefix = DEFAULT_PREFIX
        self._tree = 1
        self._name = ""
        self._found: dict[str, tuple[str, str, int, int, bool]] = {}
        self._former: str | None = None
        self._ts: int | None = None  # when the document that made the console found was built
        self._plays = True  # it has PlayGuard, as far as is known
        self._area: str | None = None
        self._alerts: dict[str, Any] | None = None  # as the options keep them, once asked
        self._bridge = (DEFAULT_BRIDGE_PREFIX, "", "Lantern bridge")

    async def async_step_mqtt(self, discovery_info: MqttServiceInfo) -> ConfigFlowResult:
        """A console published its state (`playguard/<id>/state`, or
        `boreale/<id>/playguard/state` on Boréale's tree; retained: at every
        start of Home Assistant too)."""
        if (bridge := bridge_of(discovery_info.topic, discovery_info.payload)) is not None:
            return await self._found_bridge(*bridge, discovery_info)
        where = _where(discovery_info.topic)
        if where is None or (doc := _state(discovery_info.payload)) is None:
            return self.async_abort(reason="invalid_discovery_info")
        self._prefix, self._console_id, self._tree = where
        self._plays = not discovery_info.topic.endswith("/system")
        entry = await self.async_set_unique_id(self._console_id)
        if entry is None and (legacy := self._legacy_entry(self._console_id)) is not None:
            return self._import(legacy)
        # Already set up: the entry follows the console back to this prefix
        # (and reloads) only when the state is newer than its own.
        moved = _moved_back(entry, self._prefix, self._tree, doc)
        self._abort_if_unique_id_configured(
            updates={CONF_PREFIX: self._prefix, CONF_TREE: self._tree} if moved else None
        )
        self._name = _name_of(doc)
        self._ts = _posix(doc.get("ts"))
        self.context["title_placeholders"] = {"name": self._name}
        candidates = self._merge_candidates()
        if (known := self._had_this_id(candidates)) is not None:
            if (here := await self._async_lives_here(known)) is None:
                return await self.async_step_same_console()
            if not here:
                return self.async_abort(reason="already_configured")
            _LOGGER.info("%s: its console is back under %s, an id it had before", known.title, self._console_id)
            await async_merge_console(self.hass, known, self._console_id, self._prefix, self._tree)
            return self.async_abort(reason="merged", description_placeholders={"name": known.title})
        if (known := await self._left_behind_by(candidates)) is not None:
            _LOGGER.info(
                "%s: what is left on the broker under %s, its console's former id, is not another console",
                known.title,
                self._console_id,
            )
            return self.async_abort(reason="already_configured")
        if candidates and discovery_info.topic.endswith("/system"):
            self._former = _former_of(doc)
        elif candidates:
            self._former = _former_of(await self._system_doc())
        if (known := self._former_entry()) is not None:
            _LOGGER.info("%s: its console says it was %s before (reset or reinstall)", known.title, self._former)
            if not self._is_live(known):
                await async_merge_console(self.hass, known, self._console_id, self._prefix, self._tree)
                return self.async_abort(reason="merged", description_placeholders={"name": known.title})
        if candidates:
            return await self.async_step_same_console()
        return await self.async_step_confirm()

    async def _system_doc(self) -> dict[str, Any] | None:
        """The system document, where the console has one (the second tree)."""
        if self._tree != 2:
            return None
        return await _async_wait_for_system(self.hass, self._prefix, self._console_id)

    def _had_this_id(self, candidates: dict[str, ConfigEntry]) -> ConfigEntry | None:
        """The console already set up that had this id before, as its entry remembers it."""
        return next((e for e in candidates.values() if self._console_id in former_ids(self.hass, e)), None)

    async def _async_lives_here(self, entry: ConfigEntry) -> bool | None:
        """The console of `entry` and the one found are the same: whether it
        speaks under the id found (True) or still under the entry's, the id
        found being only what it left on the broker (False). The one online,
        else the one heard last (the entry's when it cannot be told: the id
        found is asked about again once it is online). None: both are online,
        so they are two."""
        prefix, tree = entry.data.get(CONF_PREFIX, DEFAULT_PREFIX), entry.data.get(CONF_TREE, 1)
        known_id = entry.data[CONF_CONSOLE_ID]
        console = getattr(entry, "runtime_data", None) if entry.state is ConfigEntryState.LOADED else None
        if (there := getattr(console, "online", None)) is None:  # not loaded, or not read yet
            there = await _async_is_online(self.hass, prefix, known_id, tree)
        here = await _async_is_online(self.hass, self._prefix, self._console_id, self._tree)
        if here or there:
            return None if here and there else here
        docs = [console.state, console.system] if console is not None else []
        if not any(docs):
            topics = [tree_topic(prefix, known_id, tree, "state")]
            if tree == 2:
                topics.append(tree_topic(prefix, known_id, tree, "system"))
            docs = await asyncio.gather(*(_async_wait_for_retained(self.hass, topic, _state) for topic in topics))
        heard = max((_posix((doc or {}).get("ts")) or 0 for doc in docs), default=0)
        return 0 < heard <= (self._ts or 0)

    async def _left_behind_by(self, candidates: dict[str, ConfigEntry]) -> ConfigEntry | None:
        """The console already set up that had this id before, if any: its
        retained messages stay on the broker under the former id, and every
        start of Home Assistant finds them again. An id still online is a
        console of its own (an SD card copied over): the user decides."""
        for entry in candidates.values():
            if entry.data.get(CONF_TREE, 1) != 2:
                continue  # no system document there
            doc = getattr(getattr(entry, "runtime_data", None), "system", None)
            if doc is None:  # not loaded, or not read yet
                doc = await _async_wait_for_system(
                    self.hass, entry.data.get(CONF_PREFIX, DEFAULT_PREFIX), entry.data[CONF_CONSOLE_ID]
                )
            if _former_of(doc) == self._console_id:
                online = await _async_is_online(self.hass, self._prefix, self._console_id, self._tree)
                return None if online else entry
        return None

    def _former_entry(self) -> ConfigEntry | None:
        """The console set up under the id this one had before, if any."""
        if self._former is None or self._former == self._console_id:
            return None
        return next(
            (
                e
                for e in self._async_current_entries(include_ignore=False)
                if e.data.get(CONF_KIND) != KIND_BRIDGE and e.unique_id == self._former
            ),
            None,
        )

    @staticmethod
    def _is_live(entry: ConfigEntry) -> bool:
        """Whether the console of the entry is on the broker right now: then
        the new id may be a second console (an SD card copied over), and the
        user decides."""
        console = getattr(entry, "runtime_data", None)
        return entry.state is ConfigEntryState.LOADED and getattr(console, "online", None) is True

    def _merge_candidates(self) -> dict[str, ConfigEntry]:
        """The consoles already set up that this one may be again (after a
        reset or a reinstall its id is new): {entry id: entry}, the ones
        that are not loaded first."""
        entries = [
            e
            for e in self._async_current_entries(include_ignore=False)
            if e.data.get(CONF_KIND) != KIND_BRIDGE and e.unique_id != self._console_id
        ]
        entries.sort(key=lambda e: (e.unique_id != self._former, e.state is ConfigEntryState.LOADED, e.title))
        return {e.entry_id: e for e in entries}

    async def async_step_same_console(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """A new console, or one already set up that came back under a new id?"""
        return self.async_show_menu(
            step_id="same_console",
            menu_options=["confirm", "merge"],
            description_placeholders={"name": self._name},
        )

    async def async_step_merge(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Which console is this one: its entry follows it, entities and history
        kept. When the id found is only what the console left on the broker, the
        entry stays on the living one and remembers the other."""
        candidates = self._merge_candidates()
        if user_input is not None and (entry := candidates.get(user_input[CONF_MERGE])) is not None:
            if await self._async_lives_here(entry) is False:
                _LOGGER.info("%s: %s is an id its console had before", entry.title, self._console_id)
                async_add_former_id(self.hass, entry, self._console_id)
                return self.async_abort(reason="already_configured")
            await async_merge_console(self.hass, entry, self._console_id, self._prefix, self._tree)
            return self.async_abort(reason="merged", description_placeholders={"name": entry.title})
        options = [SelectOptionDict(value=k, label=e.title) for k, e in candidates.items()]
        selector = SelectSelector(SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST))
        return self.async_show_form(
            step_id="merge",
            data_schema=probatio.Schema({probatio.Required(CONF_MERGE): selector}),
            description_placeholders={"name": self._name},
        )

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Add the console found, and in which area?"""
        if user_input is None and self._legacy_entry(self._console_id) is not None:
            user_input = {}  # taken over as it is, its area too: nothing to ask
        if user_input is not None:
            self._area = user_input.get(CONF_AREA)
            if self._legacy_entry(self._console_id) is None and await self._has_playguard():
                if await async_phones(self.hass):
                    return await self.async_step_alerts()
            return await self._create()
        self._set_confirm_only()
        return self.async_show_form(
            step_id="confirm",
            data_schema=self.add_suggested_values_to_schema(
                CONFIRM_SCHEMA, {CONF_AREA: _area_named(self.hass, self._name)}
            ),
            description_placeholders={"name": self._name},
        )

    async def async_step_alerts(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Who is told that time runs out: asked when a phone has the Home Assistant app."""
        errors: dict[str, str] = {}
        if user_input is not None:
            alerts, errors = await _async_alerts(self.hass, user_input)
            if not errors:
                self._alerts = alerts
                return await self._create()
        else:  # as for the consoles already there
            entries = self._async_current_entries(include_ignore=False)
            user_input = next((e.options[CONF_ALERTS] for e in entries if CONF_ALERTS in e.options), {})
        return self.async_show_form(
            step_id="alerts",
            data_schema=self.add_suggested_values_to_schema(ALERTS_SCHEMA, user_input),
            description_placeholders={"name": self._name},
            errors=errors,
        )

    async def async_on_create_entry(self, result: ConfigFlowResult) -> ConfigFlowResult:
        """The console's device is there: put it in the area chosen. The phones chosen say they work."""
        if self._alerts and (phones := self._alerts[CONF_PHONES]):
            await async_say_hello(self.hass, self._console_id, result["title"], phones)
        if self._area is not None:
            devices = dr.async_get(self.hass)
            device = devices.async_get_device_by_identifier((DOMAIN, self._console_id), result["result"].entry_id)
            if device is not None:
                devices.async_update_device(device.id, area_id=self._area)
        return result

    async def _no_mqtt(self) -> ConfigFlowResult | None:
        """Why MQTT cannot be used, and where to see to it; None when it can."""
        if await mqtt.async_wait_for_mqtt_client(self.hass) and mqtt.is_connected(self.hass):
            return None
        if self.hass.config_entries.async_entries(MQTT_DOMAIN, include_ignore=False):
            return self.async_abort(reason="mqtt_not_ready", description_placeholders={"mqtt_url": MQTT_URL})
        return self.async_abort(reason="mqtt_missing", description_placeholders={"mqtt_url": ADD_MQTT_URL})

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """A console or a Lantern bridge."""
        return self.async_show_menu(step_id="user", menu_options=["console", "bridge"])

    async def _found_bridge(
        self, prefix: str, bridge_id: str, name: str, found: MqttServiceInfo | None = None
    ) -> ConfigFlowResult:
        """A bridge's state is on the broker: add it, or follow it to its new prefix."""
        self._bridge = (prefix, bridge_id, name)
        entry = await self.async_set_unique_id(f"bridge_{bridge_id}")
        moved = entry is not None and found is not None and _bridge_moved(entry, found)
        self._abort_if_unique_id_configured(updates={CONF_BRIDGE_PREFIX: prefix} if moved else None)
        self.context["title_placeholders"] = {"name": name}
        return await self.async_step_confirm_bridge()

    async def async_step_confirm_bridge(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Add the bridge found?"""
        prefix, bridge_id, name = self._bridge
        if user_input is not None:
            return self.async_create_entry(
                title=name,
                description="bridge",
                description_placeholders={"name": name},
                data={CONF_KIND: KIND_BRIDGE, CONF_BRIDGE_ID: bridge_id, CONF_BRIDGE_PREFIX: prefix},
            )
        self._set_confirm_only()
        return self.async_show_form(step_id="confirm_bridge", description_placeholders={"name": name})

    async def async_step_bridge(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """A Lantern bridge by its topic prefix: the first one not set up whose state is on the broker."""
        if (aborted := await self._no_mqtt()) is not None:
            return aborted
        errors: dict[str, str] = {}
        if user_input is not None:
            prefix = user_input[CONF_BRIDGE_PREFIX].strip().strip("/")
            if not _valid_prefix(prefix, "x"):
                errors[CONF_BRIDGE_PREFIX] = "invalid_prefix"
            else:
                configured = {
                    str(e.unique_id).removeprefix("bridge_")
                    for e in self._async_current_entries(include_ignore=False)
                    if e.unique_id
                }
                if (found := await _async_wait_for_bridge(self.hass, prefix, skip=configured)) is None:
                    errors["base"] = "no_bridge"
                else:
                    return await self._found_bridge(*found)
        return self.async_show_form(
            step_id="bridge",
            data_schema=self.add_suggested_values_to_schema(BRIDGE_SCHEMA, user_input or {}),
            errors=errors,
        )

    async def async_step_console(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The consoles on the broker not set up yet, to pick one; another one
        by its id."""
        if (aborted := await self._no_mqtt()) is not None:
            return aborted
        if user_input is not None:
            if (console_id := user_input[CONF_CONSOLE]) not in self._found:
                return await self.async_step_manual()
            self._console_id = console_id
            self._prefix, self._name, _, self._tree, self._plays = self._found[console_id]
            return await self.async_step_confirm()
        configured = self._async_current_ids(include_ignore=False)
        for entry in self._merge_candidates().values():
            configured.update(former_ids(self.hass, entry))
        self._found = {k: v for k, v in (await _async_scan(self.hass)).items() if k not in configured}
        if not self._found:
            return await self.async_step_not_found()
        names = [found[1] for found in self._found.values()]
        options = [
            SelectOptionDict(value=k, label=name if names.count(name) == 1 else f"{name} ({k})")
            for k, (_, name, *_) in sorted(self._found.items(), key=lambda kv: (kv[1][1], kv[0]))
        ]
        options.append(SelectOptionDict(value=MANUAL, label="Another console, by its id"))
        selector = SelectSelector(
            SelectSelectorConfig(options=options, translation_key=CONF_CONSOLE, mode=SelectSelectorMode.LIST)
        )
        return self.async_show_form(
            step_id="console", data_schema=probatio.Schema({probatio.Required(CONF_CONSOLE): selector})
        )

    async def async_step_not_found(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """No console on the broker: what to check on it, then search again."""
        return self.async_show_menu(
            step_id="not_found",
            menu_options=["console", "manual"],
            description_placeholders={"broker": _broker(self.hass)},
        )

    async def async_step_manual(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """A console by its id (Console › Remote access › Console id), once its
        state is seen on the broker."""
        errors: dict[str, str] = {}
        if user_input is not None:
            console_id = user_input[CONF_CONSOLE_ID].strip().lower()
            prefix = user_input[CONF_ADVANCED][CONF_PREFIX].strip().strip("/")
            if not CONSOLE_ID_RE.match(console_id):
                errors[CONF_CONSOLE_ID] = "invalid_console_id"
            elif not _valid_prefix(prefix, console_id):
                errors["base"] = "invalid_prefix"  # (a field in a section shows no error of its own)
            elif console_id in self._async_current_ids(include_ignore=False):
                return self.async_abort(reason="already_configured")
            elif (found := await _async_wait_for_state(self.hass, prefix, console_id)) is None:
                errors["base"] = "no_state"
            else:
                doc, self._prefix, self._tree = found
                self._console_id, self._name = console_id, _name_of(doc)
                self._plays = "hardware" not in doc
                return await self.async_step_confirm()
        return self.async_show_form(
            step_id="manual",
            data_schema=self.add_suggested_values_to_schema(MANUAL_SCHEMA, user_input or {}),
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Another topic prefix (sync.conf's topic_prefix on the console)."""
        entry = self._get_reconfigure_entry()
        if entry.data.get(CONF_KIND) == KIND_BRIDGE:
            return await self.async_step_reconfigure_bridge(user_input)
        if (aborted := await self._no_mqtt()) is not None:
            return aborted
        errors: dict[str, str] = {}
        if user_input is not None:
            prefix = user_input[CONF_PREFIX].strip().strip("/")
            console_id = entry.data[CONF_CONSOLE_ID]
            if not _valid_prefix(prefix, console_id):
                errors[CONF_PREFIX] = "invalid_prefix"
            elif (found := await _async_wait_for_state(self.hass, prefix, console_id)) is None:
                errors["base"] = "no_state"
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PREFIX: found[1], CONF_TREE: found[2]}
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                RECONFIGURE_SCHEMA, {CONF_PREFIX: entry.data.get(CONF_PREFIX, DEFAULT_PREFIX)}
            ),
            description_placeholders={"name": entry.title},
            errors=errors,
        )

    async def async_step_reconfigure_bridge(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The topic prefix the bridge publishes under now (`[mqtt] prefix` in its settings)."""
        entry = self._get_reconfigure_entry()
        if (aborted := await self._no_mqtt()) is not None:
            return aborted
        errors: dict[str, str] = {}
        if user_input is not None:
            prefix = user_input[CONF_BRIDGE_PREFIX].strip().strip("/")
            if not _valid_prefix(prefix, "x"):
                errors[CONF_BRIDGE_PREFIX] = "invalid_prefix"
            elif await _async_wait_for_bridge(self.hass, prefix, entry.data[CONF_BRIDGE_ID]) is None:
                errors["base"] = "no_bridge"
            else:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_BRIDGE_PREFIX: prefix})
        return self.async_show_form(
            step_id="reconfigure_bridge",
            data_schema=self.add_suggested_values_to_schema(
                BRIDGE_SCHEMA, {CONF_BRIDGE_PREFIX: entry.data.get(CONF_BRIDGE_PREFIX, DEFAULT_BRIDGE_PREFIX)}
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The bridge no longer takes the token of its API (over, or revoked)."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Another token, for the same address."""
        entry = self._get_reauth_entry()
        url = entry.options[CONF_BRIDGE_API][CONF_URL]
        errors: dict[str, str] = {}
        if user_input is not None:
            token = user_input[CONF_TOKEN].strip()
            if (error := await _async_api_error(self.hass, entry, url, token)) is None:
                api = {CONF_URL: url, CONF_TOKEN: token}
                return self.async_update_reload_and_abort(entry, options={**entry.options, CONF_BRIDGE_API: api})
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=TOKEN_SCHEMA,
            description_placeholders={"name": entry.title, "url": url},
            errors=errors,
        )

    def _legacy_entry(self, console_id: str) -> ConfigEntry | None:
        """The entry of the integration before Boréale for this console, if any."""
        for entry in self.hass.config_entries.async_entries(LEGACY_DOMAIN, include_ignore=False):
            if entry.unique_id == console_id:
                return entry
        return None

    def _import(self, legacy: ConfigEntry) -> ConfigFlowResult:
        """The console was set up with the integration before Boréale: its
        entry is taken over as it is, without asking (its set-up moves the
        device, the entities and their history; __init__.py)."""
        return self.async_create_entry(
            title=legacy.title,
            description="taken_over",
            description_placeholders={"name": legacy.title},
            data={**legacy.data, CONF_TREE: legacy.data.get(CONF_TREE, 1), CONF_IMPORTED: legacy.entry_id},
            options=dict(legacy.options),
        )

    async def _create(self) -> ConfigFlowResult:
        # Only now: a flow that holds the id keeps the console out of Discovered, and one
        # left open (a page closed) would hold it until the next start of Home Assistant.
        await self.async_set_unique_id(self._console_id, raise_on_progress=False)
        self._abort_if_unique_id_configured()
        if (legacy := self._legacy_entry(self._console_id)) is not None:
            return self._import(legacy)
        for entry in self._merge_candidates().values():  # a console of its own, the user says
            if self._console_id in (former := former_ids(self.hass, entry)):
                data = {**entry.data, CONF_FORMER_IDS: [i for i in former if i != self._console_id]}
                self.hass.config_entries.async_update_entry(entry, data=data)
        return self.async_create_entry(
            title=self._name or "Nintendo Switch",
            description=await self._next_steps(),
            description_placeholders=self._links(),
            data={CONF_CONSOLE_ID: self._console_id, CONF_PREFIX: self._prefix, CONF_TREE: self._tree},
            options={CONF_TAKE_OVER: True} | ({CONF_ALERTS: self._alerts} if self._alerts else {}),
        )

    def _links(self) -> dict[str, str]:
        return {"name": self._name, "dashboards": DASHBOARDS_LINK, "end": "</a>", "alerts_url": ALERTS_URL}

    async def _has_playguard(self) -> bool:
        if not self._plays:  # known by its system document, which may have come before PlayGuard's state
            topic = tree_topic(self._prefix, self._console_id, self._tree, "state")
            self._plays = await _async_wait_for_retained(self.hass, topic, _state) is not None
        return self._plays

    async def _next_steps(self) -> str:
        """The text that ends the set-up: the dashboard unless it is there already,
        and the alerts for a console with PlayGuard, unless a phone was chosen."""
        told = self._alerts is not None and self._alerts[CONF_PHONES]
        key = "playguard" if not told and await self._has_playguard() else "ready"
        return key if await async_dashboard_path(self.hass) is None else f"{key}_on_dashboard"

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return BridgeOptionsFlow() if config_entry.data.get(CONF_KIND) == KIND_BRIDGE else PlayGuardOptionsFlow()


class BridgeOptionsFlow(OptionsFlowWithReload):
    """The bridge's own API, for its maintenance: optional, and nothing is added without it."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self.async_step_maintenance()  # (the texts of `init` are the console's)

    async def async_step_maintenance(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The address and a token; no address turns it off. The token kept is never shown again."""
        known: dict[str, str] = self.config_entry.options.get(CONF_BRIDGE_API, {})
        errors: dict[str, str] = {}
        if user_input is not None:
            typed, token = user_input.get(CONF_URL, "").strip(), user_input.get(CONF_TOKEN, "").strip()
            if not typed:
                options = {k: v for k, v in self.config_entry.options.items() if k != CONF_BRIDGE_API}
                return self.async_create_entry(data=options)
            url = bridge_address(typed)
            if not token and url is not None and url == known.get(CONF_URL):
                token = known[CONF_TOKEN]  # left out: the same (never sent to another address)
            if url is None:
                errors[CONF_URL] = "invalid_url"
            elif not token:
                errors[CONF_TOKEN] = "token_needed"
            elif (error := await _async_api_error(self.hass, self.config_entry, url, token)) is not None:
                errors["base"] = error
            else:
                api = {CONF_URL: url, CONF_TOKEN: token}
                return self.async_create_entry(data={**self.config_entry.options, CONF_BRIDGE_API: api})
        shown = {CONF_URL: known.get(CONF_URL, "")} if user_input is None else {CONF_URL: user_input.get(CONF_URL, "")}
        return self.async_show_form(
            step_id="maintenance",
            data_schema=self.add_suggested_values_to_schema(BRIDGE_API_SCHEMA, shown),
            errors=errors,
        )


class PlayGuardOptionsFlow(OptionsFlowWithReload):
    """The alerts on the parents' phones; and how the integration behaves:
    whether the console's own discovery stays off, whether the sensors keep
    their last values while the console sleeps, whether a late refusal raises
    a notification (the entry reloads when one changes)."""

    @property
    def _console(self) -> PlayGuardConsole | None:
        loaded = self.config_entry.state is ConfigEntryState.LOADED
        return self.config_entry.runtime_data if loaded else None

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        console = self._console
        if console is not None and console.state is None and console.playguard_absent:
            return await self.async_step_settings()  # Pulka alone: no play time to tell about
        return self.async_show_menu(step_id="init", menu_options=["alerts", "settings"])

    async def async_step_alerts(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Which phones are told, and when."""
        known = self.config_entry.options.get(CONF_ALERTS, {})
        errors: dict[str, str] = {}
        if user_input is not None:
            alerts, errors = await _async_alerts(self.hass, user_input)
            if not errors:
                if new := [phone for phone in alerts[CONF_PHONES] if phone not in known.get(CONF_PHONES, ())]:
                    name = (console := self._console) and console.name or self.config_entry.title
                    await async_say_hello(self.hass, self.config_entry.data[CONF_CONSOLE_ID], name, new)
                return self.async_create_entry(data={**self.config_entry.options, CONF_ALERTS: alerts})
        elif known:  # a phone removed since is no longer there to choose
            user_input = {**known, CONF_PHONES: await async_phones(self.hass, known[CONF_PHONES])}
        return self.async_show_form(
            step_id="alerts",
            data_schema=self.add_suggested_values_to_schema(ALERTS_SCHEMA, user_input or {}),
            description_placeholders={"note": await self._note()},
            errors=errors,
        )

    async def _note(self) -> str:
        """What keeps the alerts, or their button, from working; empty when nothing does."""
        texts = await async_get_translations(self.hass, self.hass.config.language, "exceptions", [DOMAIN])
        prefix = f"component.{DOMAIN}.exceptions"
        if not await async_phones(self.hass):
            return "\n\n" + texts[f"{prefix}.alert_no_phone.message"]
        if (console := self._console) is not None and (refusal := console.timer_refusal) is not None:
            return "\n\n" + texts[f"{prefix}.alert_no_button.message"] + " " + texts[f"{prefix}.{refusal}.message"]
        return ""

    async def async_step_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data={**self.config_entry.options, **user_input})
        return self.async_show_form(
            step_id="settings",
            data_schema=self.add_suggested_values_to_schema(OPTIONS_SCHEMA, self.config_entry.options),
        )
