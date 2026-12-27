"""A Lantern bridge: its state, pushed over MQTT.

The bridge (https://github.com/boreale-labs/lantern-bridge) publishes under
`<prefix>/<bridge id>`: `state`, a retained JSON document with a `schema`
(this reads schema 1, and skips a newer one), and `availability` (`online` or
`offline`, its last will), and `event`, one journal line as it happens (not
retained). `order/rescan` makes it read its sources again.

Its maintenance and its waiting line are not on the broker: they take the bridge's own API, which whoever
wants them sets in the options (bridge_maintenance.py).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
import json
import logging
import re
from typing import Any

from homeassistant.components import mqtt
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass
from homeassistant.components.button import ButtonEntity
from homeassistant.components.event import EventEntity
from homeassistant.components.mqtt import ReceiveMessage
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.components.update import UpdateEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .bridge_maintenance import STATES as MAINTENANCE_STATES, BridgeLine, BridgeMaintenance
from .const import CONF_BRIDGE_API, CONF_BRIDGE_ID, CONF_BRIDGE_PREFIX, DEFAULT_BRIDGE_PREFIX, DOMAIN
from .coordinator import MAX_DOCUMENT, _json
from .docs import learn_more
from .shapes import shaped

_LOGGER = logging.getLogger(__name__)

type BridgeConfigEntry = ConfigEntry[BridgeHub]

SCHEMA = 1
STATUSES = ["ok", "warn", "fail"]
GONE_AFTER = 600  # seconds without the bridge before a repair says so (a restart is not worth one)
MAX_EVENT = 16 * 1024  # bytes a journal line may weigh (one line is a few hundred) before it is skipped
REPEATED_AFTER = 3  # invalid states in a row before the log says so at Warning (one is noise)
MAINTENANCE = "bridge_maintenance"  # the key of the sensor
WAITING = "bridge_waiting"  # the key of the sensor of the waiting line
RESCAN = "rescan"  # the kind of the repair that asks the bridge to read its sources again


def parse_state(payload: str | bytes | bytearray) -> dict[str, Any] | None:
    """A bridge's state document of a schema this reads, else None."""
    doc = _json(payload)  # one cap and one depth for every reader, as for a console
    if doc is None or not isinstance(doc.get("schema"), int) or isinstance(doc["schema"], bool):
        return None
    return shaped("bridge", doc) if 1 <= doc["schema"] <= SCHEMA else None


def bridge_of(topic: str, payload: str | bytes | bytearray) -> tuple[str, str, str] | None:
    """(prefix, bridge id, name) of a bridge's `<prefix>/<id>/state` message, else None."""
    parts = topic.split("/")
    if len(parts) < 3 or parts[-1] != "state" or (doc := parse_state(payload)) is None:
        return None
    who = doc.get("bridge")
    uid = who.get("uid") if isinstance(who, dict) else None
    if not isinstance(uid, str) or parts[-2] != uid:
        return None
    name = who.get("name") if isinstance(who, dict) else None
    if not isinstance(name, str) or not name:
        name = "Lantern bridge"
    return "/".join(parts[:-2]), uid, name


def newer_schema(payload: str | bytes | bytearray) -> int | None:
    """The schema of a state document this version does not read yet, else None."""
    doc = _json(payload)
    schema = doc.get("schema") if doc is not None else None
    return schema if isinstance(schema, int) and not isinstance(schema, bool) and schema > SCHEMA else None


def state_problem(payload: str | bytes | bytearray) -> str:
    """Why a state document is not read, in a few words (for the log; never the payload itself)."""
    if len(payload) > MAX_DOCUMENT:
        return "too large"
    try:
        doc = json.loads(payload) if payload else None
    except ValueError, RecursionError:
        return "not JSON"
    if not isinstance(doc, dict):
        return "empty" if not payload else "not a JSON object"
    if _json(payload) is None:
        return "too large or nested too deep"
    schema = doc.get("schema")
    if not isinstance(schema, int) or isinstance(schema, bool):
        return "no integer schema"
    return f"schema {schema}, this version reads 1 to {SCHEMA}"


class BridgeHub:
    """One bridge on the broker: its last state and whether it is there."""

    def __init__(self, hass: HomeAssistant, entry: BridgeConfigEntry) -> None:
        self.hass = hass
        self.bridge_id: str = entry.data[CONF_BRIDGE_ID]
        self.prefix: str = entry.data.get(CONF_BRIDGE_PREFIX, DEFAULT_BRIDGE_PREFIX)
        self.title = entry.title
        self.base = f"{self.prefix}/{self.bridge_id}"
        self.state: dict[str, Any] | None = None
        self.online: bool | None = None  # None: no availability seen yet
        self.broker_away = False  # Home Assistant's own link to the broker is down: nobody knows how the bridge is
        self._listeners: list[Callable[[], None]] = []
        self._event_listeners: list[Callable[[str, dict[str, Any]], None]] = []
        self._unsub: list[CALLBACK_TYPE] = []
        self.entry_id = entry.entry_id
        # The repairs that follow the state (a source down, the disk): refreshed together.
        self._derived_ids = re.compile(rf"bridge_(source|disk)_{re.escape(self.bridge_id)}(_|$)")
        self._gone: CALLBACK_TYPE | None = None
        self._issue_gone = f"bridge_gone_{self.bridge_id}"
        self._issue_schema = f"bridge_schema_{self.bridge_id}"
        self._invalid = 0  # states in a row that were not read
        self._warned_newer = False
        api = entry.options.get(CONF_BRIDGE_API)
        self.maintenance = BridgeMaintenance(hass, entry, api) if api else None  # None: not asked for
        self.line = BridgeLine(hass, entry, self.maintenance.api) if self.maintenance is not None else None

    @property
    def device_info(self) -> DeviceInfo:
        who = (self.state or {}).get("bridge") or {}
        return DeviceInfo(
            identifiers={(DOMAIN, f"bridge_{self.bridge_id}")},
            manufacturer="JigSawFr",
            model="Lantern bridge",
            name=who.get("name") or self.title,
            sw_version=who.get("version"),
        )

    async def async_start(self) -> None:
        self._unsub = [
            mqtt.async_subscribe_connection_status(self.hass, self._on_broker),
            await mqtt.async_subscribe(self.hass, f"{self.base}/state", self._on_state, 1),
            await mqtt.async_subscribe(self.hass, f"{self.base}/availability", self._on_availability, 1),
            await mqtt.async_subscribe(self.hass, f"{self.base}/event", self._on_event, 1),
        ]
        if (maintenance := self.maintenance) is not None:
            self._unsub.append(maintenance.async_add_listener(self._on_maintenance))
            self._unsub.append(self.async_add_event_listener(maintenance.async_heard))
            # Not waited for: a bridge that does not answer keeps nothing else from starting.
            maintenance.config_entry.async_create_background_task(
                self.hass, maintenance.async_refresh(), "boreale maintenance"
            )
        if (line := self.line) is not None:
            line.config_entry.async_create_background_task(self.hass, line.async_refresh(), "boreale waiting line")

    @callback
    def _on_broker(self, connected: bool) -> None:
        self.broker_away = not connected
        self._notify()

    @callback
    def _on_maintenance(self) -> None:
        """It began or ended: the repairs held back meanwhile follow."""
        if self.state is not None:
            self._repair()

    @property
    def closed_until(self) -> datetime | None:
        """Until when the bridge is in maintenance, None when it is not (or nobody knows)."""
        return self.maintenance.closed_until if self.maintenance is not None else None

    @callback
    def async_stop(self) -> None:
        for unsub in self._unsub:
            unsub()
        self._unsub = []
        if self._gone is not None:
            self._gone()
            self._gone = None

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def async_add_event_listener(self, listener: Callable[[str, dict[str, Any]], None]) -> CALLBACK_TYPE:
        self._event_listeners.append(listener)
        return lambda: self._event_listeners.remove(listener)

    @callback
    def _on_event(self, message: ReceiveMessage) -> None:
        """A journal line: schema 1 and a known shape, else skipped (a newer schema is not guessed at)."""
        doc = _json(message.payload, MAX_EVENT)
        if doc is None or doc.get("schema") != SCHEMA or not isinstance(doc.get("kind"), str):
            return
        data = {k: doc[k] for k in ("subject", "detail", "ts") if isinstance(doc.get(k), (str, int))}
        for listener in list(self._event_listeners):
            listener(doc["kind"], data)

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    @property
    def name(self) -> str:
        return ((self.state or {}).get("bridge") or {}).get("name") or self.title

    @callback
    def _on_state(self, message: ReceiveMessage) -> None:
        if (doc := parse_state(message.payload)) is None:
            self._invalid += 1
            problem = state_problem(message.payload)
            newer = newer_schema(message.payload)
            if newer is not None:
                if not self._warned_newer:  # once per run of newer states, not per message
                    self._warned_newer = True
                    _LOGGER.warning("%s: a state of a newer schema was skipped (%s)", self.base, problem)
                else:
                    _LOGGER.debug("%s: a state was skipped (%s)", self.base, problem)
            elif self._invalid == REPEATED_AFTER:
                _LOGGER.warning("%s: %d states in a row were skipped, the last: %s", self.base, self._invalid, problem)
            else:
                _LOGGER.debug("%s: a state was skipped (%s)", self.base, problem)
            if newer is not None:
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    self._issue_schema,
                    config_entry_id=self.entry_id,
                    is_fixable=False,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key="bridge_newer_schema",
                    learn_more_url=learn_more(self.hass, "bridge_newer_schema"),
                    translation_placeholders={"name": self.name, "schema": str(newer), "known": str(SCHEMA)},
                )
            return
        if self._invalid:
            _LOGGER.debug("%s: states are read again after %d skipped", self.base, self._invalid)
        self._invalid = 0
        self._warned_newer = False
        ir.async_delete_issue(self.hass, DOMAIN, self._issue_schema)
        self.state = doc
        self._update_device()
        self._repair()
        self._notify()

    @callback
    def _update_device(self) -> None:
        """The device page follows the bridge's name and version (its entities are created before its first state)."""
        registry = dr.async_get(self.hass)
        device = registry.async_get_device_by_identifier((DOMAIN, f"bridge_{self.bridge_id}"), self.entry_id)
        version = v if isinstance(v := self.read("bridge", "version"), str) else None
        if device is None or (device.name, device.sw_version) == (self.name, version):
            return
        registry.async_update_device(device.id, name=self.name, sw_version=version)

    @callback
    def _repair(self) -> None:
        """The repairs that follow the state: one per source that does not answer (not during a maintenance:
        it is likely what is being worked on), one for the disk."""
        wanted: dict[
            str, tuple[str, ir.IssueSeverity, bool, dict[str, str], dict[str, str | int | float | None] | None]
        ] = {}
        closed = self.closed_until is not None
        for source in self.read("sources") or []:
            if closed:
                break
            if isinstance(source, dict) and source.get("up") is False and isinstance(source.get("id"), str):
                wanted[f"bridge_source_{self.bridge_id}_{source['id']}"] = (
                    "bridge_source_down",
                    ir.IssueSeverity.WARNING,
                    True,
                    {"name": self.name, "source": source["id"]},
                    {"entry_id": self.entry_id, "kind": RESCAN},
                )
        for check in self.read("checks") or []:
            if isinstance(check, dict) and check.get("name") == "disk" and check.get("status") in ("warn", "fail"):
                wanted[f"bridge_disk_{self.bridge_id}"] = (
                    "bridge_disk",
                    ir.IssueSeverity.ERROR if check["status"] == "fail" else ir.IssueSeverity.WARNING,
                    False,
                    {"name": self.name},
                    None,
                )
        # Created again stay as they are (an ignored one stays ignored); the
        # others, also from before a restart, go.
        with ir.async_refresh_issues(
            self.hass, DOMAIN, issue_id_pattern=self._derived_ids, config_entry_id=self.entry_id
        ):
            for issue, (key, severity, fixable, placeholders, data) in wanted.items():
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    issue,
                    config_entry_id=self.entry_id,
                    is_fixable=fixable,
                    severity=severity,
                    translation_key=key,
                    learn_more_url=learn_more(self.hass, key),
                    translation_placeholders=placeholders,
                    data=data,
                )

    @callback
    def _raise_gone(self, _now: object) -> None:
        self._gone = None
        if (until := self.closed_until) is not None:  # its machine is being worked on: count from the end
            left = (until - dt_util.utcnow()).total_seconds()
            self._gone = async_call_later(self.hass, left + GONE_AFTER, self._raise_gone)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._issue_gone,
            config_entry_id=self.entry_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="bridge_gone",
            learn_more_url=learn_more(self.hass, "bridge_gone"),
            translation_placeholders={"name": self.name},
        )

    @callback
    def _on_availability(self, message: ReceiveMessage) -> None:
        online = str(message.payload) == "online"
        if online != self.online:
            (_LOGGER.info if online else _LOGGER.warning)(
                "%s: the bridge is %s", self.base, "back" if online else "gone"
            )
        self.online = online
        if online:
            if self._gone is not None:
                self._gone()
                self._gone = None
            ir.async_delete_issue(self.hass, DOMAIN, self._issue_gone)
        elif self._gone is None:
            self._gone = async_call_later(self.hass, GONE_AFTER, self._raise_gone)
        self._notify()

    def entity_id_of(self, key: str) -> str | None:
        """The entity id of one of its sensors, once it has it."""
        return er.async_get(self.hass).async_get_entity_id("sensor", DOMAIN, f"bridge_{self.bridge_id}_{key}")

    @property
    def maintenance_entity(self) -> str | None:
        """The entity id of its maintenance sensor, once it has one."""
        return self.entity_id_of(MAINTENANCE)

    async def async_rescan(self) -> None:
        await mqtt.async_publish(self.hass, f"{self.base}/order/rescan", "", 0, False)

    def check(self, name: str) -> str | None:
        """The status of one of the bridge's checks (`ok`, `warn`, `fail`), None when it makes none."""
        for check in self.read("checks") or []:
            status = check.get("status") if isinstance(check, dict) and check.get("name") == name else None
            if isinstance(status, str) and status in STATUSES:
                return status
        return None

    def read(self, *path: str) -> Any:
        value: Any = self.state
        for key in path:
            value = value.get(key) if isinstance(value, dict) else None
        return value


async def async_setup_entry(hass: HomeAssistant, entry: BridgeConfigEntry) -> BridgeHub:
    hub = BridgeHub(hass, entry)
    entry.runtime_data = hub
    return hub


class BridgeEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub: BridgeHub, key: str) -> None:
        self.hub = hub
        self._attr_unique_id = f"bridge_{hub.bridge_id}_{key}"
        self._attr_translation_key = key

    @property
    def device_info(self) -> DeviceInfo:
        return self.hub.device_info

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.hub.async_add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """Known once the bridge's state arrived (retained), while it is not gone (its last will)
        and the broker is within reach."""
        return self.hub.state is not None and self.hub.online is not False and not self.hub.broker_away


class BridgeStatus(BridgeEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATUSES

    def __init__(self, hub: BridgeHub) -> None:
        super().__init__(hub, "bridge_status")

    @property
    def native_value(self) -> str | None:
        status = self.hub.read("status")
        return status if status in STATUSES else None


class BridgeVersion(BridgeEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hub: BridgeHub) -> None:
        super().__init__(hub, "bridge_version")

    @property
    def native_value(self) -> str | None:
        version = self.hub.read("bridge", "version")
        return version if isinstance(version, str) else None


class BridgeFigure(BridgeEntity, SensorEntity):
    """A counter of the state document."""

    def __init__(self, hub: BridgeHub, key: str, path: tuple[str, ...], state_class: SensorStateClass) -> None:
        super().__init__(hub, key)
        self._path = path
        self._attr_state_class = state_class

    @property
    def native_value(self) -> float | None:
        value = self.hub.read(*self._path)
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


class BridgeSourcesDown(BridgeEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, hub: BridgeHub) -> None:
        super().__init__(hub, "bridge_sources_down")

    @property
    def native_value(self) -> int | None:
        sources = self.hub.read("sources")
        if not isinstance(sources, list):
            return None
        return sum(1 for s in sources if isinstance(s, dict) and not s.get("up"))


class BridgeSourcesDegraded(BridgeEntity, SensorEntity):
    """Sources that answer but slowly or badly; each source's own state (`ok`, `degraded`, `down`) is an attribute."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, hub: BridgeHub) -> None:
        super().__init__(hub, "bridge_sources_degraded")

    def _sources(self) -> list[dict[str, Any]] | None:
        sources = self.hub.read("sources")
        if not isinstance(sources, list):
            return None
        return [s for s in sources if isinstance(s, dict) and isinstance(s.get("id"), str)]

    @property
    def native_value(self) -> int | None:
        sources = self._sources()
        return None if sources is None else sum(1 for s in sources if s.get("up") is not False and s.get("degraded"))

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Per source: its state, and how long its last read took (seconds, when the bridge says)."""
        sources = self._sources()
        if sources is None:
            return None
        states = {
            s["id"]: "down" if s.get("up") is False else "degraded" if s.get("degraded") else "ok" for s in sources
        }
        latency = {
            s["id"]: round(s["latency"], 2)
            for s in sources
            if isinstance(s.get("latency"), (int, float)) and not isinstance(s["latency"], bool)
        }
        return {"sources": states, "latency": latency}


class BridgeLastBackup(BridgeEntity, SensorEntity):
    """When the bridge's scheduled backup last wrote an archive (unavailable while scheduled backups are off)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hub: BridgeHub) -> None:
        super().__init__(hub, "bridge_last_backup")

    @property
    def available(self) -> bool:
        return super().available and isinstance(self.hub.read("backup"), dict)

    @property
    def native_value(self) -> datetime | None:
        last = self.hub.read("backup", "last")
        if not isinstance(last, int) or isinstance(last, bool):
            return None  # none made yet
        try:
            return datetime.fromtimestamp(last, UTC)
        except OverflowError, OSError, ValueError:
            return None


class BridgeProblems(BridgeEntity, SensorEntity):
    """How many of the bridge's checks are not good (the bridge counts them; an older one has no count)."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, hub: BridgeHub) -> None:
        super().__init__(hub, "bridge_problems")

    @property
    def native_value(self) -> int | None:
        value = self.hub.read("problems")
        return value if isinstance(value, int) and not isinstance(value, bool) else None


class BridgeMaintenanceSensor(BridgeEntity, SensorEntity):
    """Whether the bridge is in maintenance, or one is planned. Only with its API in the options."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = MAINTENANCE_STATES
    _unrecorded_attributes = frozenset({"downloads"})

    def __init__(self, hub: BridgeHub, maintenance: BridgeMaintenance) -> None:
        super().__init__(hub, MAINTENANCE)
        self._maintenance = maintenance

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._maintenance.async_add_listener(self._handle_update))

    @property
    def available(self) -> bool:
        """The API answers: it does without the broker."""
        return self._maintenance.last_update_success and self._maintenance.data is not None

    @property
    def native_value(self) -> str | None:
        return self._maintenance.state

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Its hours, and how many consoles still download: at 0, nothing is read any more."""
        if self._maintenance.state in (None, "none"):
            return None
        document = self._maintenance.data
        return {
            "start": self._maintenance.moment("start"),
            "end": self._maintenance.moment("end"),
            "latest_end": self._maintenance.moment("over"),
            "automatic_end": document.get("resume"),
            "downloads": document.get("downloads"),
        }


class BridgeWaiting(BridgeEntity, SensorEntity):
    """How many consoles wait for their turn to download. Only with the bridge's API in the options."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, hub: BridgeHub, line: BridgeLine) -> None:
        super().__init__(hub, WAITING)
        self._line = line

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._line.async_add_listener(self._handle_update))

    @property
    def available(self) -> bool:
        """The API answers, and the bridge has a waiting line."""
        return self._line.last_update_success and self._line.figure("waiting") is not None

    @property
    def native_value(self) -> int | None:
        return self._line.figure("waiting")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Whether one that comes now waits, how many have their turn, and about how long it would be."""
        return {
            "open": self._line.open,
            "downloading": self._line.figure("downloading"),
            "wait": self._line.figure("wait"),
        }


#: What the bridge's journal says happened (lantern-bridge, admin/__init__.py `_JOURNAL`).
JOURNAL_KINDS = (
    "started",
    "scan",
    "source_down",
    "source_up",
    "update",
    "settings",
    "paired",
    "pairing_refused",
    "revoked",
    "restored",
    "source_degraded",
    "source_recovered",
    "backup_done",
    "backup_failed",
    "index_rebuilt",
    "index_corrupt",
    "maintenance_planned",
    "maintenance_changed",
    "maintenance_started",
    "maintenance_ended",
    "maintenance_cancelled",
)


class BridgeJournal(BridgeEntity, EventEntity):
    """One event per line of the bridge's journal, for automations (a source down, a device paired…)."""

    _attr_event_types = list(JOURNAL_KINDS)

    def __init__(self, hub: BridgeHub) -> None:
        super().__init__(hub, "bridge_journal")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.hub.async_add_event_listener(self._handle_event))

    @callback
    def _handle_event(self, kind: str, data: dict[str, Any]) -> None:
        if kind in JOURNAL_KINDS:  # a kind a newer bridge adds is not a type this knows
            self._trigger_event(kind, data)
            self.async_write_ha_state()


#: The journal's lines about messages, told by an entity of their own: the bridge's kind, and what it is here.
MESSAGE_KINDS = {"message": "received", "message_sent": "sent"}


class BridgeMessages(BridgeEntity, EventEntity):
    """A message between an account and whoever runs the bridge: who and from which device, never what it says
    (the bridge does not publish the text). An administrator's name is left out too."""

    _attr_event_types = list(MESSAGE_KINDS.values())
    _unrecorded_attributes = frozenset({"account", "device"})  # who writes, and when, is not a history to keep

    def __init__(self, hub: BridgeHub) -> None:
        super().__init__(hub, "bridge_messages")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.hub.async_add_event_listener(self._handle_event))

    @callback
    def _handle_event(self, kind: str, data: dict[str, Any]) -> None:
        if (event_type := MESSAGE_KINDS.get(kind)) is None:
            return
        account = data.get("subject") or None
        attributes: dict[str, Any] = {"account": account, "ts": data.get("ts")}
        if event_type == "received":
            attributes["device"] = data.get("detail") or None
        else:
            attributes["everyone"] = account is None  # an announcement has no account
        self._trigger_event(event_type, attributes)
        self.async_write_ha_state()


class BridgeReachable(BridgeEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hub: BridgeHub) -> None:
        super().__init__(hub, "bridge_reachable")

    @property
    def available(self) -> bool:
        return not self.hub.broker_away  # else it says that the other entities are not

    @property
    def is_on(self) -> bool:
        return self.hub.online is True


class BridgeCheckProblem(BridgeEntity, BinarySensorEntity):
    """On while one of the bridge's checks is not good; unavailable when the bridge makes no such check."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hub: BridgeHub, key: str, check: str) -> None:
        super().__init__(hub, key)
        self._check = check

    @property
    def available(self) -> bool:
        return super().available and self.hub.check(self._check) is not None

    @property
    def is_on(self) -> bool | None:
        status = self.hub.check(self._check)
        return None if status is None else status != "ok"


class BridgeRescan(BridgeEntity, ButtonEntity):
    def __init__(self, hub: BridgeHub) -> None:
        super().__init__(hub, "bridge_rescan")

    @property
    def available(self) -> bool:
        return self.hub.online is not False  # an order waits for nobody: it is not retained

    async def async_press(self) -> None:
        await self.hub.async_rescan()


RELEASE_PAGE = "https://github.com/boreale-labs/lantern-bridge/releases/tag/"


class BridgeUpdate(BridgeEntity, UpdateEntity):
    """The bridge's version and, when its own check found one, the newer release. Nothing is installed from here."""

    _attr_title = "Lantern bridge"

    def __init__(self, hub: BridgeHub) -> None:
        super().__init__(hub, "bridge_update")

    @property
    def installed_version(self) -> str | None:
        version = self.hub.read("bridge", "version")
        return version if isinstance(version, str) and version else None

    @property
    def latest_version(self) -> str | None:
        """The release the bridge's check found; unknown (not the installed one) without a check."""
        latest = self.hub.read("update", "latest")
        return latest.removeprefix("v") if isinstance(latest, str) and latest else None

    @property
    def has_update(self) -> bool:
        """The bridge says itself whether a newer release exists (`available`)."""
        return self.hub.read("update", "available") is True

    @property
    def release_url(self) -> str | None:
        latest = self.hub.read("update", "latest")
        newer = self.has_update and isinstance(latest, str) and latest
        return RELEASE_PAGE + latest if newer else None


FIGURES = (
    ("bridge_titles", ("library", "titles"), SensorStateClass.MEASUREMENT),
    ("bridge_files_pending", ("files", "pending"), SensorStateClass.MEASUREMENT),
    ("bridge_transfers", ("traffic", "transfers"), SensorStateClass.MEASUREMENT),
    ("bridge_errors", ("traffic", "errors"), SensorStateClass.TOTAL_INCREASING),
)


def async_add_sensors(entry: BridgeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    hub = entry.runtime_data
    if hub.maintenance is not None:
        async_add_entities([BridgeMaintenanceSensor(hub, hub.maintenance)])
    elif (entity_id := hub.maintenance_entity) is not None:  # turned off in the options: nothing stays behind
        er.async_get(hub.hass).async_remove(entity_id)
    if hub.line is not None:
        async_add_entities([BridgeWaiting(hub, hub.line)])
    elif (entity_id := hub.entity_id_of(WAITING)) is not None:
        er.async_get(hub.hass).async_remove(entity_id)
    async_add_entities(
        [
            BridgeStatus(hub),
            BridgeVersion(hub),
            BridgeSourcesDown(hub),
            BridgeSourcesDegraded(hub),
            BridgeLastBackup(hub),
            BridgeProblems(hub),
        ]
        + [BridgeFigure(hub, key, path, state_class) for key, path, state_class in FIGURES]
    )


def async_add_binary_sensors(entry: BridgeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    hub = entry.runtime_data
    async_add_entities(
        [
            BridgeReachable(hub),
            BridgeCheckProblem(hub, "bridge_backup_problem", "backup"),
            BridgeCheckProblem(hub, "bridge_index_problem", "index"),
        ]
    )


def async_add_updates(entry: BridgeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([BridgeUpdate(entry.runtime_data)])


def async_add_buttons(entry: BridgeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([BridgeRescan(entry.runtime_data)])


def async_add_events(entry: BridgeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([BridgeJournal(entry.runtime_data), BridgeMessages(entry.runtime_data)])
