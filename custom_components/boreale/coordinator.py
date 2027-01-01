"""The coordinator: one console on the broker, its topics, its last
documents, its orders. Pushed, not polled: the entities listen to it.

Everything arrives retained but the events, so a restart of Home Assistant
gets the last state back at once, and an order sent while the console sleeps
waits on the broker (orders are retained; the console clears them once
handled).
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable, Coroutine
from datetime import datetime
from functools import partial
import json
import logging
import time
from typing import TYPE_CHECKING, Any

from homeassistant.components import mqtt
from homeassistant.components.mqtt import ReceiveMessage
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform, __version__ as HA_VERSION
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.translation import async_get_translations
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from . import orders
from .const import (
    CONF_AUTO_DISABLED,
    CONF_AUTO_HANDLED,
    CONF_CONSOLE_ID,
    CONF_FORMER_IDS,
    CONF_KEEP_VALUES,
    CONF_PREFIX,
    CONF_TAKE_OVER,
    CONF_TREE,
    CONF_UNPUBLISHED,
    DEFAULT_PREFIX,
    DOMAIN,
    EVENT_PLAYGUARD,
    EVENT_PULKA,
    EVENT_TIME_REQUESTED,
    EVENT_TYPES,
    GROUP_OUTCOME_S,
    KAIHEN_FORK_NAMES,
    LIMIT_ORDERS,
    MANUFACTURER,
    MODEL,
    MODEL_NAMES,
    MODULE,
    NATIVE_STATES_MAX,
    ONE_SHOT_ORDERS,
    ORDER_BURST,
    ORDER_DUPLICATE_WINDOW,
    ORDER_EXPIRY_S,
    ORDER_SCHEMA,
    ORDER_TIME_REQUEST,
    ORDER_TIMEOUT,
    ORDER_WINDOW,
    PUBLISH_HARDWARE,
    PUBLISH_SERIAL,
    PULKA,
    PULKA_FORMER,
    PULKA_MODULES,
    REFUSAL_REASONS,
    REQUEST_ID_RE,
    REQUEST_PENDING,
    SCHEMA,
    SHELF_EVENT_TYPES,
    SHELF_PAUSE,
    STATISTICS_DELAY,
    SWITCH2,
    TOPIC_COMMON,
    TOPIC_GROUP,
    TOPIC_INTEGRATION,
    TOPIC_PEOPLE,
    TOPIC_TIME_REQUEST,
    WRITE_NONE,
    WRITE_TIMER,
    tree_prefix,
    tree_topic,
)
from .docs import learn_more
from .entities import ENTITIES, dig, is_older, is_playguard_agent, is_published, release_of
from .leftovers import async_clear_leftovers
from .orders import OrderTracker, is_extra_time
from .reasons import inactive_keys, unlocked
from .shapes import shaped

if TYPE_CHECKING:
    from .group import StepWatch

_LOGGER = logging.getLogger(__name__)

REPORT_MAX = 128 * 1024
# The console's answer to an order.
APPLIED = "command_applied"
REFUSED = "command_rejected"
WAITING = "command_waiting"
# What became of an order for the group that the console asked about.
ASK_WAITING, ASK_APPLIED, ASK_REFUSED, ASK_EXPIRED = "waiting", "applied", "refused", "expired"
# The refusals a setting on the console explains, and whether the state still
# says it: a repair issue tells which setting, until the state shows it changed.
SETTINGS_REFUSING: dict[str, Callable[[dict[str, Any]], bool]] = {
    "read_only": lambda state: bool((state.get("console") or {}).get("read_only")),
    "policy_off": lambda state: (state.get("link") or {}).get("policy") == "off",
    "timer_writes_disabled": lambda state: not (state.get("link") or {}).get("remote_timer_writes"),
}


MAX_DOCUMENT = 256 * 1024  # bytes a retained document may weigh before it is ignored
MAX_DOCUMENT_BY_TOPIC = {"games": 1024 * 1024}  # the games list is the one that grows with the library
MAX_DEPTH = 32  # nesting a document may reach; the console's own are far shallower


def _too_deep(doc: Any, depth: int = 0) -> bool:
    """Whether a decoded document nests deeper than MAX_DEPTH (iterative: no recursion limit to hit)."""
    stack = [(doc, depth)]
    while stack:
        item, level = stack.pop()
        if isinstance(item, dict):
            children: Any = item.values()
        elif isinstance(item, list):
            children = item
        else:
            continue
        if level >= MAX_DEPTH:
            return True
        stack.extend((child, level + 1) for child in children)
    return False


def _json(payload: str | bytes | bytearray, limit: int = MAX_DOCUMENT) -> dict[str, Any] | None:
    """A document, or None (an empty retained message clears the topic, and so
    does one over `limit` bytes or nested deeper than MAX_DEPTH: not read)."""
    if not payload:
        return None
    if len(payload) > limit:
        return None
    try:
        doc = json.loads(payload)
    except ValueError:
        _LOGGER.debug("Not JSON, ignored: %.120s", payload)
        return None
    except RecursionError:
        _LOGGER.debug("Not JSON, ignored: %.120s", payload)
        return None
    if not isinstance(doc, dict) or _too_deep(doc):
        return None
    return doc


def order_time() -> float:
    """Now, in POSIX seconds: the stamp of a one-shot order."""
    return dt_util.utcnow().timestamp()


def order_clock() -> float:
    """Monotonic seconds: the pace of orders."""
    return time.monotonic()


def _without_time(doc: dict[str, Any]) -> dict[str, Any]:
    """A state without its build time (`ts`), the one key that moves with no news."""
    return {k: v for k, v in doc.items() if k != "ts"}


def _asked(payload: Any) -> dict[str, Any]:
    """The request's id and minutes, from a `time_requested` event's payload "<id>:<minutes>"
    (None each when it is not of that shape: the event is still told)."""
    request_id, _, minutes = payload.partition(":") if isinstance(payload, str) else ("", "", "")
    good = REQUEST_ID_RE.match(request_id) is not None and minutes.isdecimal() and len(minutes) <= 4
    return {"request_id": request_id if good else None, "minutes": int(minutes) if good else None}


def shelf_details(doc: dict[str, Any]) -> dict[str, Any]:
    """What one of Pulka's events says beside its type; a value of the wrong
    kind, or an empty one, is None."""
    texts = {key: v if isinstance(v := doc.get(key), str) and v else None for key in ("title", "reason", "cause")}
    pending = doc.get("pending")
    return texts | {"pending": pending if isinstance(pending, int) and not isinstance(pending, bool) else None}


class PlayGuardConsole:
    """The console behind one config entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._oversize_warned: set[str] = set()
        self.console_id: str = entry.data[CONF_CONSOLE_ID]
        self.tree: int = entry.data.get(CONF_TREE, 1)
        self.prefix: str = entry.data.get(CONF_PREFIX, DEFAULT_PREFIX)
        self.base = f"{self.prefix}/{self.console_id}"  # the device's topics

        self.state: dict[str, Any] | None = None
        self.system: dict[str, Any] | None = None  # the console itself (versions, storage, power, network)
        self.games: dict[str, Any] | None = None  # the games installed and played, with their totals
        # What the device is and which homebrews publish on it (tree 2 only).
        self.capabilities: dict[str, Any] | None = None
        # Every Boréale homebrew's shared bell (Boréale's tree only).
        self.notices: dict[str, Any] | None = None
        # Pulka's state, while it publishes through the agent (tree 2 only).
        # By module: the app's name, and the one it had before (const.PULKA_FORMER).
        self._pulka_states: dict[str, dict[str, Any] | None] = {}
        # The play time its group of linked consoles shares, as its agent works it out (tree 2 only): group.py.
        self.common: dict[str, Any] | None = None
        self.common_told = False  # the topic said something, were it "no group"
        # Its card for the consoles it may be linked to: the revision of its play-time settings (group.py).
        self.group_card: dict[str, Any] | None = None
        self.step_watch: StepWatch | None = None
        # The child's last request for more time (tree 2 only), None without one.
        self.time_request: dict[str, Any] | None = None
        # Who plays on the linked consoles, as PlayGuard says it (people.py).
        self.people: dict[str, Any] | None = None
        # The version of the integration last told to the console (retained), for the diagnostics.
        self.published_version: str | None = None
        self.online: bool | None = None
        self.broker_away = False  # Home Assistant's own link to the broker is down: nobody knows how the console is
        self.activity: dict[str, Any] | None = None
        self.names: dict[str, Any] = {}
        self.week: dict[str, Any] | None = None
        self.finals: dict[str, dict[str, Any]] = {}  # "YYYY-MM-DD" -> a finished day's activity
        self.report: str | None = None
        self.icons: dict[str, bytes] = {}  # application id (upper case) -> its icon, a JPEG
        self.last_event: dict[str, Any] | None = None
        self.last_seen: datetime | None = None  # the last document it published while we listened
        # What PlayGuard does not publish (the state's link.publishes), as the
        # last state said it: kept in the entry, so the entities of what is
        # off are not created again at the next start.
        self.unpublished: frozenset[str] = frozenset(entry.data.get(CONF_UNPUBLISHED, ()))

        self._listeners: list[tuple[Callable[[], None], bool]] = []  # (listener, follows the clock)
        self._event_listeners: list[Callable[[dict[str, Any]], None]] = []
        self._shelf_event_listeners: list[Callable[[dict[str, Any]], None]] = []
        # What Pulka said of its games since this start, and before it (arrivals.py: read once, when asked for).
        self.started = dt_util.utcnow()
        self.shelf_told: deque[tuple[datetime, dict[str, Any]]] = deque(maxlen=50)
        self.shelf_recorded: list[Any] | None = None
        # The limits' orders the broker keeps until the console has handled them (it empties each one then):
        # what was asked for and is not in force yet, whoever sent it, over a restart too.
        self.limits_waiting: dict[str, str] = {}
        self._order_log: dict[str, list[tuple[str, float]]] = {}  # key -> (payload, when sent) of the last orders
        # The orders whose action waits for the console's answer: (order, payload, answer).
        self._waiters: list[tuple[str, str, asyncio.Future[dict[str, Any] | None]]] = []
        self._unsubscribe: list[CALLBACK_TYPE] = []
        self._statistics_timer: CALLBACK_TYPE | None = None
        # The orders for the group that were to be confirmed on the console, by entity (_follow_group_order).
        self.group_orders: dict[str, dict[str, Any]] = {}
        self._group_timers: dict[str, CALLBACK_TYPE] = {}
        self.statistics_right = False  # their days checked (async_right_days), once per start
        self._discovery_sent = False
        self._leftovers_cleared = False  # what it left under its former ids, once per start
        self._native_states = 0
        self._issue_schema = f"newer_schema_{self.console_id}"
        self._newer: dict[str, int] = {}  # topic -> the newer schema its last document came in
        self._issue_native = f"native_discovery_{self.console_id}"
        self._issue_agent = f"agent_version_{self.console_id}"
        self._issue_functions = f"functions_back_{self.console_id}"
        self._issue_conflict = f"common_conflict_{self.console_id}"
        self.tracked = OrderTracker(self)

    # ---- topics ----

    def topic(self, sub: str) -> str:
        """`sub` on the console's tree: "state", "limit_mon/set"."""
        return tree_topic(self.prefix, self.console_id, self.tree, sub)

    async def async_start(self) -> None:
        """Subscribes to the console's topics. On tree 1, to tree 2's too: the
        console moves there with its update to a PlayGuard on Boréale's tree.
        Everything at once: each subscription waits for the broker, and one after
        the other that is the longest part of the set-up on a small machine. The
        version goes out in the background."""
        started = time.monotonic()
        self._unsubscribe.append(mqtt.async_subscribe_connection_status(self.hass, self._on_broker))
        async with asyncio.TaskGroup() as group:
            group.create_task(self._async_subscribe(self.tree, self.prefix))
            if self.tree == 1:
                group.create_task(self._async_subscribe(2, tree_prefix(self.prefix)))
            group.create_task(self.async_texts())  # loaded for the logbook, which reads them from the cache
        if self.tracked.orders:
            self.tracked.render()  # orders the broker gave back before the words were loaded
        # The version is told in the background: the broker's acknowledgement is no reason to hold the set-up.
        self.entry.async_create_background_task(
            self.hass, self.async_publish_version(), f"{DOMAIN} {self.console_id} version"
        )
        _LOGGER.debug("%s: subscribed and ready in %.2f s", self.base, time.monotonic() - started)

    async def _async_subscribe(self, tree: int, prefix: str) -> None:
        topics: dict[str, Callable[[ReceiveMessage], None]] = {
            "state": self._on_state,
            "system": self._on_system,
            "games": self._on_games,
            "availability": self._on_availability,
            "activity": self._on_activity,
            "activity/+": self._on_final,
            "names": self._on_names,
            "week": self._on_week,
            "event": self._on_event,
            "report": self._on_report,
        }
        if tree >= 2:
            topics["capabilities"] = self._on_capabilities
            topics["notices"] = self._on_notices
            topics[TOPIC_COMMON] = self._on_common
            topics[TOPIC_GROUP] = self._on_group_card
            topics[TOPIC_PEOPLE] = self._on_people
            topics[TOPIC_TIME_REQUEST] = self._on_time_request
            for module in PULKA_MODULES:
                topics[f"{module}/state"] = partial(self._on_pulka, module)
                topics[f"{module}/event"] = partial(self._on_pulka_event, module)
        # Under a prefix of one's own, these are the same topics on both trees: they do not tell which one it is on.
        same = {"availability", "system", "icon/+"} if tree > self.tree and prefix == self.prefix else frozenset()
        subscriptions = [
            mqtt.async_subscribe(
                self.hass,
                tree_topic(prefix, self.console_id, tree, sub),
                self._via(tree, handler, moves=sub not in same),
                qos=1,
            )
            for sub, handler in topics.items()
        ]
        subscriptions.append(
            mqtt.async_subscribe(
                self.hass, tree_topic(prefix, self.console_id, tree, "+/set"), partial(self._on_order, tree), qos=1
            )
        )
        # The games' icons: raw JPEG, not text.
        subscriptions.append(
            mqtt.async_subscribe(
                self.hass,
                tree_topic(prefix, self.console_id, tree, "icon/+"),
                self._via(tree, self._on_icon, moves="icon/+" not in same),
                qos=1,
                encoding=None,
            )
        )
        # Each one is kept as it comes, so that a failure of one undoes the others at the stop.
        async with asyncio.TaskGroup() as group:
            for subscription in subscriptions:
                group.create_task(self._async_keep(subscription))

    async def _async_keep(self, subscription: Coroutine[Any, Any, CALLBACK_TYPE]) -> None:
        self._unsubscribe.append(await subscription)

    def _via(
        self, tree: int, handler: Callable[[ReceiveMessage], None], *, moves: bool = True
    ) -> Callable[[ReceiveMessage], None]:
        """`handler` for the messages of `tree`. The first one of a newer tree
        moves the entry there; the older tree is then left behind (what the
        console clears there is not read). Without `moves`, a topic both trees
        have: the older tree's handler reads it until the entry has moved."""

        @callback
        def _on(msg: ReceiveMessage) -> None:
            if tree < self.tree:
                return
            if tree > self.tree:
                if not moves:
                    return
                self._move_to(tree)
            handler(msg)

        return _on

    @callback
    def _move_to(self, tree: int) -> None:
        """The console publishes on a newer tree: orders and the integration's
        version go there, and the entry keeps it (only that tree from the
        next start)."""
        prefix = tree_prefix(self.prefix)
        _LOGGER.info("%s moved to Boréale's topic tree (%s/%s/)", self.name, prefix, self.console_id)
        self.tree, self.prefix = tree, prefix
        self.limits_waiting.clear()  # the console clears the older tree's orders
        self.tracked.lost_broker()
        self.base = f"{prefix}/{self.console_id}"
        self.hass.config_entries.async_update_entry(
            self.entry, data={**self.entry.data, CONF_PREFIX: prefix, CONF_TREE: tree}
        )
        self.entry.async_create_background_task(
            self.hass, self.async_publish_version(), f"{DOMAIN} {self.console_id} version"
        )

    async def async_publish_version(self) -> None:
        """Tells the console which version of the integration (and of Home
        Assistant) runs, retained: it reads it at its next connection too,
        and PlayGuard warns of a newer release. Not worth failing the set-up."""
        integration = await async_get_integration(self.hass, DOMAIN)
        doc = {"schema": SCHEMA, "version": str(integration.version), "homeassistant": HA_VERSION}
        try:
            await mqtt.async_publish(
                self.hass,
                self.topic(TOPIC_INTEGRATION),
                json.dumps(doc, separators=(",", ":")),
                qos=1,
                retain=True,
            )
        except HomeAssistantError as err:
            _LOGGER.warning("%s: could not tell the console the integration's version: %r", self.base, err)
        else:
            self.published_version = str(integration.version)
            _LOGGER.debug("%s: the console is told version %s", self.base, integration.version)

    async def async_clear_version(self) -> None:
        """The integration is gone: the console no longer warns of its releases."""
        await mqtt.async_publish(self.hass, self.topic(TOPIC_INTEGRATION), "", qos=1, retain=True)

    @callback
    def async_stop(self) -> None:
        """Unsubscribes. Its repair issues stay: they belong to the entry
        (`config_entry_id`), which Home Assistant hides while it is disabled
        and removes with it, and a reload must not make an ignored one come back."""
        for unsub in self._unsubscribe:
            unsub()
        self._unsubscribe.clear()
        for key in list(self._group_timers):
            self._drop_group_order(key)
        self.tracked.stop()
        if self._statistics_timer:
            self._statistics_timer()
            self._statistics_timer = None

    @callback
    def async_add_listener(self, listener: Callable[[], None], *, clock: bool = False) -> CALLBACK_TYPE:
        """Called after every document that says something new; returns the
        removal. With `clock`, also after a state that only moved in time (its
        `ts`, or the very same document): what is counted from the state's
        time or from when the console spoke follows it."""
        entry = (listener, clock)
        self._listeners.append(entry)
        return lambda: self._listeners.remove(entry)

    @callback
    def async_add_event_listener(self, listener: Callable[[dict[str, Any]], None]) -> CALLBACK_TYPE:
        """Called with every event the console publishes."""
        self._event_listeners.append(listener)
        return lambda: self._event_listeners.remove(listener)

    def async_add_shelf_event_listener(self, listener: Callable[[dict[str, Any]], None]) -> CALLBACK_TYPE:
        """Called with every event Pulka publishes (`pulka/event`)."""
        self._shelf_event_listeners.append(listener)
        return lambda: self._shelf_event_listeners.remove(listener)

    @callback
    def _changed(self, *, clock_only: bool = False) -> None:
        """Tells the listeners; `clock_only`: nothing new but the time, so only
        those that follow it."""
        for listener, clock in list(self._listeners):
            if clock or not clock_only:
                try:
                    listener()
                except Exception:  # one that fails does not keep the news from the others
                    _LOGGER.exception("%s: an entity could not follow the console", self.base)

    @callback
    def _seen(self, msg: ReceiveMessage) -> None:
        """The console spoke now: a message published while we listen (a
        retained one handed over at subscription may be hours old)."""
        if not msg.retain:
            self.last_seen = dt_util.utcnow()

    def _document(self, msg: ReceiveMessage, kind: str | None = None) -> dict[str, Any] | None:
        """The topic's document, or None; one that is over its size cap is
        ignored with a single Warning per topic (a later one is Debug). Of a
        `kind` in shapes.py, without its values of the wrong type."""
        sub = str(msg.topic).rsplit("/", 1)[-1]
        limit = MAX_DOCUMENT_BY_TOPIC.get(sub, MAX_DOCUMENT)
        if msg.payload and len(msg.payload) > limit:
            level = logging.DEBUG if sub in self._oversize_warned else logging.WARNING
            self._oversize_warned.add(sub)
            _LOGGER.log(
                level,
                "%s: %s document of %d bytes is over the %d bytes cap, ignored",
                self.base,
                sub,
                len(msg.payload),
                limit,
            )
            return None
        doc = _json(msg.payload, limit)
        return shaped(kind, doc) if doc is not None and kind is not None else doc

    @callback
    def _on_state(self, msg: ReceiveMessage) -> None:
        doc = self._document(msg, "state")
        if doc is None:
            return
        self._seen(msg)
        if not self._readable("state", doc):
            return
        self._follow_extra_time(self.state, doc)
        unchanged = self.state is not None and _without_time(self.state) == _without_time(doc)
        self.state = doc
        self._clear_refusals()
        self._update_device()
        self._take_over()
        self._follow_publishes()
        self._follow_functions()
        if unchanged:
            _LOGGER.debug(
                "%s: the state says nothing new (only its time), only the clock followers are told", self.base
            )
        self._changed(clock_only=unchanged)

    @callback
    def _on_system(self, msg: ReceiveMessage) -> None:
        self._seen(msg)
        doc = self._document(msg, "system")
        if not self._readable("system", doc):
            return
        self.system = doc
        self._check_agent()
        self._follow_publishes()
        self._update_device()
        self._changed()

    @callback
    def _on_games(self, msg: ReceiveMessage) -> None:
        self._seen(msg)
        doc = self._document(msg, "games")
        if not self._readable("games", doc):
            return
        self.games = doc
        self._changed()

    @callback
    def _on_capabilities(self, msg: ReceiveMessage) -> None:
        doc = self._document(msg, "capabilities")
        if not self._readable("capabilities", doc):
            return
        was_absent = self.playguard_absent
        had_pulka = self.has_pulka
        self.capabilities = doc
        self._follow_publishes()
        self._update_device()
        if self.has_pulka != had_pulka:
            if self.has_pulka:
                _LOGGER.info("%s: Pulka is announced, its entities come back", self.base)
            else:
                _LOGGER.info(
                    "%s: Pulka is no longer announced (closed, or no agent): its entities are unavailable and hidden",
                    self.base,
                )
        _LOGGER.debug("%s: capabilities, modules %s", self.base, sorted((doc or {}).get("modules") or {}))
        if self.playguard_absent != was_absent:
            _LOGGER.info(
                "%s: PlayGuard %s: its entities %s",
                self.name,
                "is closed" if self.playguard_absent else "is open again",
                "are unavailable until it opens" if self.playguard_absent else "have their values again",
            )
        self._clear_former_pulka()
        self._changed()

    @callback
    def _on_common(self, msg: ReceiveMessage) -> None:
        """What the agent worked out of the group's common play time (`playguard/common`, retained). Cleared
        when PlayGuard's module leaves the broker; `"active":false` once the console has no group."""
        doc = self._document(msg, "common")
        if not self._readable(TOPIC_COMMON, doc):
            return
        if doc is not None:
            self._seen(msg)
        before = self.common
        self.common, self.common_told = doc, True
        self._follow_conflict()
        if doc != before:
            _LOGGER.debug(
                "%s: common play time: %s",
                self.base,
                "cleared"
                if doc is None
                else f"group {doc.get('group')}, {doc.get('status')}, {doc.get('played_min')} min played, "
                f"{doc.get('left_min')} min left, {len(doc.get('members') or [])} linked console(s)",
            )
        self._changed()

    @callback
    def _on_group_card(self, msg: ReceiveMessage) -> None:
        """The console's card (`playguard/group`, retained). Cleared when PlayGuard's module leaves the broker."""
        doc = self._document(msg, "group")
        if not self._readable(TOPIC_GROUP, doc):
            return
        if doc is not None:
            self._seen(msg)
        self.group_card = doc
        self._changed()

    @callback
    def _on_people(self, msg: ReceiveMessage) -> None:
        """Which accounts of the linked consoles are the same person (`playguard/people`, retained). Cleared
        with the group."""
        doc = self._document(msg, "people")
        if not self._readable(TOPIC_PEOPLE, doc):
            return
        if doc is not None:
            self._seen(msg)
        if doc != self.people:
            _LOGGER.debug(
                "%s: who plays: %s",
                self.base,
                "cleared" if doc is None else f"revision {doc.get('rev')}, {len(doc.get('people') or [])} person(s)",
            )
        self.people = doc
        self._changed()

    @callback
    def _follow_conflict(self) -> None:
        """Linked consoles whose group settings differ at the same revision (changed on two of them at once):
        the stricter ones apply until a parent saves the group again. A repair issue says so meanwhile."""
        if self.common_active and (self.common or {}).get("conflict") is True:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self._issue_conflict,
                config_entry_id=self.entry.entry_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="common_conflict",
                learn_more_url=learn_more(self.hass, "common_conflict"),
                translation_placeholders={"name": self.name},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, self._issue_conflict)

    @property
    def common_active(self) -> bool:
        """Whether this console shares its play time with linked consoles now."""
        return self.common is not None and self.common.get("active") is True

    @callback
    def _on_pulka(self, module: str, msg: ReceiveMessage) -> None:
        doc = self._document(msg, "pulka")
        if not self._readable(f"{module}/state", doc):
            return
        if doc is None:
            _LOGGER.debug("%s: Pulka's state is cleared (%s/state)", self.base, module)
        else:
            _LOGGER.debug(
                "%s: Pulka's state, version %s, %s downloads pending",
                self.base,
                doc.get("version"),
                (doc.get("downloads") or {}).get("pending") if isinstance(doc.get("downloads"), dict) else None,
            )
            _LOGGER.debug("%s: Pulka's state keys: %s", self.base, sorted(doc))
        self._pulka_states[module] = doc
        self._clear_former_pulka()
        self._changed()

    @callback
    def _on_pulka_event(self, module: str, msg: ReceiveMessage) -> None:
        """Something Pulka did (a download finished or failed, the queue
        emptied). Not retained: one kept by the broker is an old one (a restart
        of Home Assistant must not tell it again), so it is not told."""
        if msg.retain:
            _LOGGER.debug("%s/%s/event: a retained event, not told", self.base, module)
            return
        doc = self._document(msg)
        if doc is None:
            return
        self._seen(msg)
        if not self._readable(f"{module}/event", doc):
            return
        _LOGGER.debug("%s/%s/event: %s", self.base, module, doc.get("event_type"))
        if doc.get("event_type") in SHELF_EVENT_TYPES and isinstance(doc.get("title"), str) and doc["title"]:
            self.shelf_told.append((dt_util.utcnow(), doc))
        for listener in list(self._shelf_event_listeners):
            listener(doc)
        self._fire_shelf(doc)

    @property
    def playguard_absent(self) -> bool:
        """Whether the console says it runs without PlayGuard's module
        (`capabilities` lists modules, and not PlayGuard). Unknown (no
        capabilities yet, an older console): not absent."""
        modules = (self.capabilities or {}).get("modules")
        return isinstance(modules, dict) and MODULE not in modules

    @property
    def pulka_module(self) -> str | None:
        """The name Pulka is announced under (`capabilities`: its session with
        the agent is open), its former one with a build from before the
        rename; None while it is closed."""
        modules = (self.capabilities or {}).get("modules")
        if not isinstance(modules, dict):
            return None
        return next((module for module in PULKA_MODULES if module in modules), None)

    @property
    def has_pulka(self) -> bool:
        """Whether the console announces Pulka."""
        return self.pulka_module is not None

    @property
    def pulka_reports(self) -> bool:
        """Whether Pulka is open and has given its state."""
        return self.has_pulka and self.pulka is not None

    @property
    def pulka(self) -> dict[str, Any] | None:
        """Pulka's state: of the module announced, else the last one known."""
        if module := self.pulka_module:
            return self._pulka_states.get(module)
        return next((doc for module in PULKA_MODULES if (doc := self._pulka_states.get(module))), None)

    def pulka_takes(self, order: str) -> bool:
        """Whether this Pulka takes `order`: its state lists them in `orders`.
        A build from before the list takes the pause, and nothing else."""
        orders = (self.pulka or {}).get("orders")
        return order in orders if isinstance(orders, list) else order == SHELF_PAUSE

    @callback
    def _clear_former_pulka(self) -> None:
        """The console runs the renamed app: the state retained under its former
        name is stale, and the app can only write under its own. Emptied on the
        broker, unless a build from before is open too."""
        modules = (self.capabilities or {}).get("modules")
        if not isinstance(modules, dict) or PULKA not in modules or PULKA_FORMER in modules:
            return
        if self._pulka_states.pop(PULKA_FORMER, None) is None:
            return
        self.entry.async_create_background_task(
            self.hass, self._async_clear_former_pulka(), f"{DOMAIN} {self.console_id} former module"
        )

    async def _async_clear_former_pulka(self) -> None:
        topic = f"{self.base}/{PULKA_FORMER}/state"
        try:
            await mqtt.async_publish(self.hass, topic, "", qos=1, retain=True)
        except HomeAssistantError as err:
            _LOGGER.warning("%s: could not empty the former topic %s: %r", self.base, topic, err)
        else:
            _LOGGER.info("%s: the console runs Pulka, the former topic %s is emptied", self.base, topic)

    async def async_pulka_order(self, sub: str, payload: str) -> None:
        """An order for Pulka's module (`pause_downloads/set`), not retained: it
        is for the session open now. Boréale's tree only."""
        if self.tree < 2:
            _LOGGER.debug("%s: Pulka order %s not sent: the console's topic tree has no module", self.base, sub)
            return
        _LOGGER.debug("%s: Pulka order %s sent", self.base, sub)
        try:
            await mqtt.async_publish(
                self.hass, f"{self.base}/{self.pulka_module or PULKA}/{sub}", payload, qos=1, retain=False
            )
        except HomeAssistantError as err:
            _LOGGER.error("%s: Pulka order %s could not be sent: %r", self.base, sub, err)
            raise

    @callback
    def _on_notices(self, msg: ReceiveMessage) -> None:
        doc = self._document(msg, "notices")
        if not self._readable("notices", doc):
            return
        self.notices = doc
        self._changed()

    @callback
    def _on_time_request(self, msg: ReceiveMessage) -> None:
        """The request a child made, or its removal (an empty message: none, or requests turned off)."""
        self._seen(msg)
        doc = self._document(msg, TOPIC_TIME_REQUEST)
        if not self._readable(TOPIC_TIME_REQUEST, doc):
            return
        self.time_request = doc
        self._changed()

    @property
    def waiting_request(self) -> str | None:
        """The id of the request that waits for an answer, None without one."""
        doc = self.time_request or {}
        request_id = doc.get("id")
        if doc.get("status") != REQUEST_PENDING or not isinstance(request_id, str):
            return None
        return request_id if REQUEST_ID_RE.match(request_id) else None

    @property
    def platform(self) -> str:
        """The device's platform, as it says it (capabilities, else its system
        document); a console from before Boréale's tree is a Switch."""
        for doc in (self.capabilities, self.system):
            if isinstance(platform := (doc or {}).get("platform"), str) and platform:
                return platform
        return "switch"

    @property
    def switch2(self) -> bool | None:
        """Whether it is a Switch 2: its platform, or its hardware model. None
        while no document says which (just after a restart)."""
        model = dig(self.system, ("hardware", "model"))
        if model == SWITCH2 or SWITCH2 in (dig(self.capabilities, ("platform",)), dig(self.system, ("platform",))):
            return True
        return None if self.capabilities is None and self.system is None else False

    @property
    def kaihen(self) -> str | None:
        """A Switch 2's kaiHEN release, followed by the fork it comes from when
        it can be told ("20261219.1 (Sean)"). None on a Switch 1."""
        release = dig(self.system, ("versions", "kaihen"))
        if not self.switch2 or not isinstance(release, str) or not release:
            return None
        fork = dig(self.system, ("versions", "kaihen_fork"))
        name = KAIHEN_FORK_NAMES.get(fork) if isinstance(fork, str) else None
        return f"{release} ({name})" if name else release

    def document(self, topic: str) -> dict[str, Any] | None:
        """The last document of `topic`: "state", "system" or "games"."""
        return {"system": self.system, "games": self.games, TOPIC_COMMON: self.common}.get(topic, self.state)

    @callback
    def _on_availability(self, msg: ReceiveMessage) -> None:
        if msg.payload not in ("online", "offline"):
            return
        online = msg.payload == "online"
        # Once when it goes, once when it is back: not on every message.
        if not online and self.online is not False:
            _LOGGER.info(
                "%s is offline (asleep, off or out of reach): %s",
                self.name,
                "its entities keep their last values, its orders wait for it"
                if self.keep_values
                else "its entities are unavailable",
            )
        elif online and self.online is False:
            _LOGGER.info("%s is back online", self.name)
        if online:
            self._seen(msg)
            if self.online is not None:
                # Back (or told again after a reconnection): a broker that lost its
                # retained messages has forgotten the integration's version too.
                _LOGGER.debug("%s: telling the console the integration's version again", self.name)
                self.entry.async_create_background_task(
                    self.hass, self.async_publish_version(), f"{DOMAIN} {self.console_id} version again"
                )
            self._clear_leftovers()
        self.online = online
        self.tracked.render()  # why an order waits depends on it
        self._changed()

    @callback
    def _clear_leftovers(self) -> None:
        """The console speaks under this id: what it left under the ones before
        is stale. (An id set up on its own is another console.)"""
        others = {e.unique_id for e in self.hass.config_entries.async_entries(DOMAIN, include_ignore=False)}
        former = [i for i in self.entry.data.get(CONF_FORMER_IDS, ()) if i not in others]
        if self._leftovers_cleared or not former:
            return
        self._leftovers_cleared = True
        self.entry.async_create_background_task(
            self.hass,
            async_clear_leftovers(self.hass, self.name, self.prefix, former),
            f"{DOMAIN} {self.console_id} leftovers",
        )

    @property
    def online_entity(self) -> str:
        """The entity that says whether the console is there: the one whose
        permissions stand for the whole console (the dashboard, the actions)."""
        unique_id = f"{self.console_id}_online"
        found = er.async_get(self.hass).async_get_entity_id(Platform.BINARY_SENSOR, DOMAIN, unique_id)
        return found or f"{Platform.BINARY_SENSOR}.{unique_id}"

    @property
    def reachable(self) -> bool:
        """On the broker, as its availability topic says (not known yet: yes), and the broker within reach."""
        return self.online is not False and not self.broker_away

    @property
    def keep_values(self) -> bool:
        """Whether the entities keep their last values while the console is off
        the broker (the entry's option, on by default)."""
        return bool(self.entry.options.get(CONF_KEEP_VALUES, True))

    @callback
    def _on_activity(self, msg: ReceiveMessage) -> None:
        self._seen(msg)
        doc = self._document(msg, "activity")
        if not self._readable("activity", doc):
            return
        self.activity = doc
        self._changed()

    @callback
    def _on_order(self, tree: int, msg: ReceiveMessage) -> None:
        """An order as the broker keeps it: its value while it waits, empty
        once the console has handled it. Says nothing of the console itself:
        not a sign of life, and no reason to move to a newer tree."""
        key, value = msg.topic.split("/")[-2], str(msg.payload)
        if tree != self.tree or key == "discovery":
            return
        if value:
            self.tracked.seen(key, value)
        else:
            self.tracked.cleared(key)
        self._changed()
        if key not in LIMIT_ORDERS or value == self.limits_waiting.get(key, ""):
            return
        self.limits_waiting.pop(key, None)  # the last one sent comes last
        if value:
            self.limits_waiting[key] = value
        self._changed()

    @callback
    def _on_broker(self, connected: bool) -> None:
        """What the console does while the broker is away is not told, its last
        will included: it is not known to be there. Nor is an order emptied
        meanwhile: what still waits is said again once the broker is back."""
        self.broker_away = not connected
        if not connected:
            self.limits_waiting.clear()
            self.tracked.lost_broker()
        self._changed()

    @callback
    def _on_final(self, msg: ReceiveMessage) -> None:
        date = msg.topic.rsplit("/", 1)[-1]
        doc = self._document(msg, "activity")
        if not self._readable(f"activity/{date}", doc):
            return  # the day it may have had stays
        if doc is None:
            self.finals.pop(date, None)  # the console keeps 14 days and clears the older ones
            self._changed()
            return
        self.finals[date] = doc
        self._schedule_statistics()
        self._changed()  # the week moves on with it

    @callback
    def _on_names(self, msg: ReceiveMessage) -> None:
        self._seen(msg)
        doc = self._document(msg, "names")
        if not self._readable("names", doc):
            return
        self.names = doc or {}
        self._changed()

    @callback
    def _on_week(self, msg: ReceiveMessage) -> None:
        self._seen(msg)
        doc = self._document(msg, "week")
        if not self._readable("week", doc):
            return
        self.week = doc
        self._changed()
        if self.week:
            self._schedule_statistics()  # its finished days, per account

    @callback
    def _on_event(self, msg: ReceiveMessage) -> None:
        doc = self._document(msg)
        if doc is None:
            return
        self._seen(msg)
        if not self._readable("event", doc):
            self._release_waiters()  # an answer it cannot read: no point waiting out the delay
            return
        if doc.get("event_type") == EVENT_TIME_REQUESTED:
            doc = {**doc, **_asked(doc.get("payload"))}
        self.last_event = doc
        self._answer(doc)
        for listener in list(self._event_listeners):
            listener(doc)
        self._fire(doc)

    @callback
    def _follow_extra_time(self, before: dict[str, Any] | None, after: dict[str, Any]) -> None:
        """Extra time given: the day's extended minutes went up since the last
        state of the same day (the console publishes no event for it)."""
        if not before or before.get("local_date") != after.get("local_date"):
            return
        old, new = (
            t.get("extended_today_min") if isinstance(t := doc.get("timer"), dict) else None for doc in (before, after)
        )
        if not isinstance(old, int) or not isinstance(new, int) or isinstance(old, bool) or new <= old:
            return
        doc = {
            "schema": 1,
            "source": "state",
            "ts": after.get("ts"),
            "event_type": "time_added",
            "minutes": new - old,
            "extended_today_min": new,
        }
        for listener in list(self._event_listeners):
            listener(doc)
        self._fire(doc)

    @callback
    def _fire(self, doc: dict[str, Any]) -> None:
        """The event on Home Assistant's bus, with the console's device (the
        logbook describes it)."""
        if doc.get("event_type") not in EVENT_TYPES:
            return
        device = dr.async_get(self.hass).async_get_device_by_identifier((DOMAIN, self.console_id), self.entry.entry_id)
        app_id = doc.get("app_id")
        keys = ["event_type", "entity", "payload", "reason", "rc", "minutes_left", "blocked_by", "minutes"]
        if doc.get("event_type") == EVENT_TIME_REQUESTED:
            keys.append("request_id")
        data = {k: doc.get(k) for k in keys}
        self.hass.bus.async_fire(
            EVENT_PLAYGUARD,
            {
                "device_id": device.id if device else None,
                "console_id": self.console_id,
                **data,
                "app_id": app_id,
                "game": self.game_name(app_id) if isinstance(app_id, str) else None,
            },
        )

    @callback
    def _fire_shelf(self, doc: dict[str, Any]) -> None:
        """What Pulka did, on Home Assistant's bus with the console's device
        (the logbook describes it)."""
        if doc.get("event_type") not in SHELF_EVENT_TYPES:
            return
        device = dr.async_get(self.hass).async_get_device_by_identifier((DOMAIN, self.console_id), self.entry.entry_id)
        self.hass.bus.async_fire(
            EVENT_PULKA,
            {
                "device_id": device.id if device else None,
                "console_id": self.console_id,
                "event_type": doc["event_type"],
                **shelf_details(doc),
            },
        )

    @callback
    def _on_icon(self, msg: ReceiveMessage) -> None:
        """A game's icon, or its clearing (an empty retained message)."""
        app_id = msg.topic.rsplit("/", 1)[-1].upper()
        payload = msg.payload if isinstance(msg.payload, (bytes, bytearray)) else msg.payload.encode()
        if payload:
            self.icons[app_id] = bytes(payload)
        else:
            self.icons.pop(app_id, None)
        self._changed()

    @callback
    def _on_report(self, msg: ReceiveMessage) -> None:
        text = msg.payload if isinstance(msg.payload, str) else msg.payload.decode(errors="replace")
        self.report = text[:REPORT_MAX] or None

    # ---- the device ----

    @property
    def name(self) -> str:
        """The console's name in PlayGuard, else the entry's title."""
        name = ((self.state or {}).get("console") or {}).get("name")
        return name or self.entry.title

    def _device_details(self) -> dict[str, str | None]:
        """The console as Nintendo names it, as PlayGuard's discovery does:
        its model and model number (the system document), the system it
        runs as its software ("23.0.1 · Atmosphère 1.10.1"). Unknown while
        PlayGuard does not publish its versions and hardware."""
        model = dig(self.system, ("hardware", "model"))
        if self.switch2:
            model = SWITCH2  # an agent may name the platform before the model
        name, number = MODEL_NAMES.get(model, (MODEL, None)) if isinstance(model, str) else (MODEL, None)
        firmware = dig(self.system, ("versions", "firmware")) or dig(self.state, ("console", "firmware"))
        atmosphere = dig(self.system, ("versions", "atmosphere")) or dig(self.state, ("console", "atmosphere"))
        kaihen = self.kaihen
        if self.switch2:
            atmosphere = None  # there is none there
        system = None
        if isinstance(firmware, str):
            if isinstance(atmosphere, str):
                system = f"{firmware} \u00b7 Atmosph\u00e8re {atmosphere}"
            else:
                system = f"{firmware} \u00b7 kaiHEN {kaihen}" if kaihen else firmware
        return {"name": self.name, "model": name, "model_id": number, "sw_version": system, "hw_version": None}

    @property
    def device_info(self) -> DeviceInfo:
        """The device all the entities belong to."""
        details = self._device_details()
        return DeviceInfo(
            identifiers={(DOMAIN, self.console_id)},
            name=details["name"],
            manufacturer=MANUFACTURER,
            model=details["model"],
            model_id=details["model_id"],
            sw_version=details["sw_version"],
        )

    @callback
    def _update_device(self) -> None:
        registry = dr.async_get(self.hass)
        device = registry.async_get_device_by_identifier((DOMAIN, self.console_id), self.entry.entry_id)
        if device is None:
            return
        details = self._device_details()
        name = details["name"] if device.name_by_user is None else device.name
        wanted = {**details, "name": name, "manufacturer": MANUFACTURER}
        if any(getattr(device, k) != v for k, v in wanted.items()):
            registry.async_update_device(
                device.id,
                name=name,
                manufacturer=MANUFACTURER,
                model=details["model"],
                model_id=details["model_id"],
                sw_version=details["sw_version"],
                hw_version=details["hw_version"],
            )

    # ---- what is published ----

    @callback
    def _follow_publishes(self) -> None:
        """PlayGuard says what it publishes (link.publishes; an older one does
        not: everything). The entities of what it turned off go; what it
        turned back on comes back with a reload of the entry. (PlayGuard
        closed is not that: its entities stay, unavailable, see
        `playguard_absent`.)"""
        publishes = dig(self.state, ("link", "publishes"))
        switch2 = self.switch2
        if isinstance(publishes, dict):
            off = {k for k, v in publishes.items() if v is False}
            if PUBLISH_HARDWARE in off:
                off.add(PUBLISH_SERIAL)  # the serial number goes with the hardware
        elif switch2 is not None and switch2 != (SWITCH2 in self.unpublished):
            off = set(self.unpublished)
        else:
            return
        # Kept while no document says which console it is.
        if switch2 or (switch2 is None and SWITCH2 in self.unpublished):
            off.add(SWITCH2)
        else:
            off.discard(SWITCH2)
        unpublished = frozenset(off)
        if unpublished == self.unpublished:
            self._remove_unpublished()
            return
        # What only a Switch 2 has comes with the reload, as what comes back does.
        back = (self.unpublished - unpublished) | ({SWITCH2} & (unpublished - self.unpublished))
        self.unpublished = unpublished
        self.hass.config_entries.async_update_entry(
            self.entry, data={**self.entry.data, CONF_UNPUBLISHED: sorted(unpublished)}
        )
        self._remove_unpublished()
        if back:
            _LOGGER.debug("%s publishes %s again: its entities come back", self.base, ", ".join(sorted(back)))
            self.hass.config_entries.async_schedule_reload(self.entry.entry_id)

    @callback
    def _remove_unpublished(self) -> None:
        """Removes the entities of what the console does not publish."""
        if not self.unpublished:
            return
        registry = er.async_get(self.hass)
        for definition in ENTITIES:
            if is_published(definition, self.unpublished):
                continue
            unique_id = f"{self.console_id}_{definition.key}"
            entity_id = registry.async_get_entity_id(definition.platform, DOMAIN, unique_id)
            if entity_id:
                registry.async_remove(entity_id)

    # ---- functions the console has off ----

    @callback
    def _follow_functions(self) -> None:
        """The sensors of a function the console says is off (the play timer
        without a limit, no week budget, no breaks) have nothing to show: they
        are disabled, once, as the integration's own doing. A function back
        on while they are still so raises a repair issue that offers to enable
        them or to leave them. What the user disabled, or enabled again,
        stays as they chose: it is never touched nor asked about again."""
        inactive, active = inactive_keys(self.state)
        if not inactive and not active:
            return
        registry = er.async_get(self.hass)
        waiting = set(self.entry.data.get(CONF_AUTO_DISABLED, ()))
        handled = set(self.entry.data.get(CONF_AUTO_HANDLED, ()))
        for definition in ENTITIES:
            key = definition.key
            if key in handled or key not in inactive | active:
                continue
            entity_id = registry.async_get_entity_id(definition.platform, DOMAIN, f"{self.console_id}_{key}")
            reg = registry.async_get(entity_id) if entity_id else None
            if entity_id is None or reg is None:
                continue
            ours = reg.disabled_by is er.RegistryEntryDisabler.INTEGRATION
            if key in waiting and not ours:  # the user enabled it again, or disabled it themselves
                waiting.discard(key)
                handled.add(key)
            elif key in inactive and key not in waiting:
                if reg.disabled_by is None:
                    registry.async_update_entity(entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION)
                    waiting.add(key)
                else:  # the user's own choice
                    handled.add(key)
        self._save_functions(waiting, handled)
        self._functions_issue(registry, waiting & active)

    def _save_functions(self, waiting: set[str], handled: set[str]) -> None:
        mine = {CONF_AUTO_DISABLED: sorted(waiting), CONF_AUTO_HANDLED: sorted(handled)}
        if any(sorted(self.entry.data.get(k, ())) != v for k, v in mine.items()):
            self.hass.config_entries.async_update_entry(self.entry, data={**self.entry.data, **mine})

    @callback
    def _functions_issue(self, registry: er.EntityRegistry, back: set[str]) -> None:
        """The repair issue for what the integration disabled and the console
        has on again."""
        names = []
        for definition in ENTITIES:
            entity_id = registry.async_get_entity_id(definition.platform, DOMAIN, f"{self.console_id}_{definition.key}")
            reg = registry.async_get(entity_id) if entity_id else None
            if definition.key in back and reg is not None:
                names.append(reg.original_name or reg.name or definition.key)
        if not names:
            ir.async_delete_issue(self.hass, DOMAIN, self._issue_functions)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._issue_functions,
            config_entry_id=self.entry.entry_id,
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key="functions_back",
            learn_more_url=learn_more(self.hass, "functions_back"),
            translation_placeholders={"name": self.name, "entities": ", ".join(names)},
            data={"entry_id": self.entry.entry_id},
        )

    @callback
    def async_answer_functions(self, enable: bool) -> None:
        """The repair's answer: enables what the integration disabled and the
        console has on again, or leaves it disabled; not asked about again."""
        registry = er.async_get(self.hass)
        inactive, active = inactive_keys(self.state)
        waiting = set(self.entry.data.get(CONF_AUTO_DISABLED, ()))
        handled = set(self.entry.data.get(CONF_AUTO_HANDLED, ()))
        for definition in ENTITIES:
            if definition.key not in waiting or definition.key not in active:
                continue
            entity_id = registry.async_get_entity_id(definition.platform, DOMAIN, f"{self.console_id}_{definition.key}")
            reg = registry.async_get(entity_id) if entity_id else None
            if (
                enable
                and entity_id is not None
                and reg is not None
                and reg.disabled_by is er.RegistryEntryDisabler.INTEGRATION
            ):
                registry.async_update_entity(entity_id, disabled_by=None)
            waiting.discard(definition.key)
            handled.add(definition.key)
        self._save_functions(waiting, handled)
        ir.async_delete_issue(self.hass, DOMAIN, self._issue_functions)

    @callback
    def _readable(self, topic: str, doc: dict[str, Any] | None) -> bool:
        """Whether a topic's document is one this integration reads. One of a
        newer schema is not (its fields may mean something else): the last
        one it knew stays, and a repair issue says so until every topic is
        back to a schema it knows. A document without `schema` is schema 1;
        None (a topic cleared) is read."""
        schema = (doc or {}).get("schema", 1)
        newer = isinstance(schema, int) and not isinstance(schema, bool) and schema > SCHEMA
        if newer:
            if topic not in self._newer:
                _LOGGER.warning(
                    "%s/%s: schema %s is newer than this integration reads (%s): not read",
                    self.base,
                    topic,
                    schema,
                    SCHEMA,
                )
            self._newer[topic] = schema
            _LOGGER.debug("%s/%s: schema %s, newer than %s: not read", self.base, topic, schema, SCHEMA)
        else:
            self._newer.pop(topic, None)
        if self._newer:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self._issue_schema,
                config_entry_id=self.entry.entry_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="newer_schema",
                learn_more_url=learn_more(self.hass, "newer_schema"),
                translation_placeholders={
                    "name": self.name,
                    "schema": str(max(self._newer.values())),
                    "known": str(SCHEMA),
                },
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, self._issue_schema)
        return not newer

    @callback
    def _check_agent(self) -> None:
        """A repair issue while the console runs an older agent than it could.

        The agent says whose numbers its version follows (`versions.agent_source`),
        and is compared with that program's version only: boreale-link's releases
        with the newest its checks found, the agent PlayGuard compiled with
        PlayGuard's (its update, offered at start-up, was put off). Any other
        source, or a boreale-link build of another channel, picked on purpose:
        nothing to compare."""
        versions = (self.system or {}).get("versions") or {}
        app, agent, build = versions.get("app"), versions.get("agent"), versions.get("agent_build")
        source = versions.get("agent_source")
        found: tuple[str, dict[str, str]] | None = None  # the repair's translation key and placeholders
        if source == "boreale-link":
            installed, latest = release_of(agent), release_of(dig(self.system, ("latest", "agent")))
            if versions.get("agent_channel") == "release" and installed and latest and is_older(installed, latest):
                found = "agent_release", {"agent": installed, "latest": latest}
        # An agent from before `agent_source` does not say it: its number tells.
        elif source == "playguard" or (source is None and is_playguard_agent(agent)):
            # `app` is the app's full build (`1.4.0+abc1234`, `1.4.1-dev.653+abc1234`); `agent` is only
            # the version the app compiled it from (a development build leads to the next release, the
            # agent says the last one), `agent_build` the full build, in the app's own format.
            if isinstance(app, str) and app and isinstance(build, str) and build:
                agent, behind = build, app != build
            else:  # an agent that does not publish its build yet: the releases
                app_release, agent_release = release_of(app), release_of(agent)
                behind = bool(app_release and agent_release and app_release != agent_release)
            if behind and isinstance(app, str) and isinstance(agent, str):
                found = "agent_version", {"app": app, "agent": agent}
        if found:
            key, placeholders = found
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self._issue_agent,
                config_entry_id=self.entry.entry_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=key,
                learn_more_url=learn_more(self.hass, key),
                translation_placeholders={"name": self.name, **placeholders},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, self._issue_agent)

    @callback
    def _take_over(self) -> None:
        """Turns the console's own discovery off (these entities replace it),
        or back on when the option says so. Still on after it was asked off,
        the same entities are there twice: a repair issue says so."""
        want_native = not self.entry.options.get(CONF_TAKE_OVER, True)
        have_native = bool(((self.state or {}).get("link") or {}).get("ha_discovery"))
        if have_native and not want_native and self._discovery_sent:
            self._native_states += 1
            if self._native_states >= NATIVE_STATES_MAX:
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    self._issue_native,
                    config_entry_id=self.entry.entry_id,
                    is_fixable=True,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key="native_discovery",
                    learn_more_url=learn_more(self.hass, "native_discovery"),
                    translation_placeholders={"name": self.name},
                    data={"entry_id": self.entry.entry_id},
                )
        else:
            self._native_states = 0
            ir.async_delete_issue(self.hass, DOMAIN, self._issue_native)
        if self._discovery_sent or want_native == have_native:
            return
        self._discovery_sent = True
        payload = "ON" if want_native else "OFF"
        _LOGGER.debug("%s: the console's own discovery %s", self.base, payload)
        self.entry.async_create_background_task(
            self.hass, self.async_send("discovery", payload), f"{DOMAIN} {self.console_id} discovery"
        )

    async def async_turn_native_off(self) -> None:
        """Asks the console again to turn its own discovery off (the repair)."""
        self._native_states = 0
        await self.async_send("discovery", "OFF")

    # ---- orders ----

    @property
    def asks(self) -> bool:
        """Whether the console asks before it carries an order out (PlayGuard's *Ask on the console*)."""
        return bool(dig(self.state, ("link", "policy")) == "ask")

    @property
    def confirms_group(self) -> bool:
        """Whether an order for the group can be confirmed on this console: its agent says so (`capabilities`)."""
        return dig(self.capabilities, ("modules", MODULE, "group_confirm")) is True

    @callback
    def _follow_group_order(self, event: str, key: str, payload: str, reason: Any) -> None:
        """Keeps what became of an order for the group that was to be confirmed on the console, for the
        household's card: waiting for it, then applied, refused or expired. A waiting one is dropped when the
        broker drops its order, an outcome after GROUP_OUTCOME_S."""
        asked = self.group_orders.get(key)
        same = (
            asked is not None and asked["status"] == ASK_WAITING and asked["payload"].casefold() == payload.casefold()
        )
        if not (same or self.asks or event == WAITING):
            return  # carried out without asking: the answer to the action says it all
        if event == WAITING:
            status, lasts = ASK_WAITING, ORDER_EXPIRY_S
        elif event == APPLIED:
            status, lasts = ASK_APPLIED, GROUP_OUTCOME_S
        else:
            status, lasts = (ASK_EXPIRED if reason == "expired" else ASK_REFUSED), GROUP_OUTCOME_S
        self._drop_group_order(key)
        self.group_orders[key] = {
            "entity": key,
            "payload": payload,
            "status": status,
            "reason": reason if isinstance(reason, str) and status != ASK_APPLIED else None,
            "at": dt_util.utcnow().timestamp(),
        }

        @callback
        def _forget(_now: datetime) -> None:
            self._group_timers.pop(key, None)
            self.group_orders.pop(key, None)
            self._changed()

        self._group_timers[key] = async_call_later(self.hass, lasts, _forget)
        self._changed()

    @callback
    def _drop_group_order(self, key: str) -> None:
        if timer := self._group_timers.pop(key, None):
            timer()
        self.group_orders.pop(key, None)

    def check_order(self, key: str, write: str, payload: str) -> None:
        """Refuses an order the console would refuse anyway, saying why."""
        if write == WRITE_NONE:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="read_only_entity")
        if self.state is None:
            return  # nothing known yet: the console decides (the order waits on the broker)
        # Unlocking parental controls needs the timer writes too; locking them again never does.
        unlocking = key == "parental_controls" and payload == "UNLOCK"
        for reason, refusing in SETTINGS_REFUSING.items():
            if reason == "timer_writes_disabled" and not (write == WRITE_TIMER or unlocking):
                continue
            if refusing(self.state):
                self._refusal_issue(reason)
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key=reason)
        # Under "ask", an order for the group waits for a PlayGuard that confirms it on the console. An older
        # agent or PlayGuard never asks: the order would wait for nothing.
        if key.startswith("group_") and self.asks and not self.confirms_group:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="group_needs_auto")

    @property
    def timer_refusal(self) -> str | None:
        """Why the console would refuse any order that changes the play timer (a
        setting's refusal, `SETTINGS_REFUSING`), None when it takes them or is not known yet."""
        if self.state is None:
            return None
        return next((reason for reason, refusing in SETTINGS_REFUSING.items() if refusing(self.state)), None)

    @staticmethod
    def wire_payload(key: str, payload: str, now: float) -> str:
        """What goes on the broker for an order: a one-shot order says when it
        was sent (so the agent can drop it once it is too old), the others
        stay plain text."""
        if key in ONE_SHOT_ORDERS or (key == "parental_controls" and payload == "LOCK"):
            return json.dumps({"schema": ORDER_SCHEMA, "ts": int(now), "value": payload}, separators=(",", ":"))
        return payload

    async def async_send(self, key: str, payload: str) -> None:
        """Publishes an order, retained: it waits on the broker if the console sleeps."""
        wire = self.wire_payload(key, payload, order_time())
        one_shot = wire != payload
        _LOGGER.debug("%s: order %s sent, retained%s", self.base, key, ", stamped, expiring" if one_shot else "")
        _LOGGER.debug("%s: order %s payload %s", self.base, key, wire)
        if key != "discovery":
            # Before publishing: the console's answer can come before the publication returns.
            self.tracked.seen(key, wire, sent=True)
            self._changed()
        try:
            await mqtt.async_publish(
                self.hass,
                self.topic(f"{key}/set"),
                wire,
                qos=1,
                retain=True,
                message_expiry_interval=ORDER_EXPIRY_S if one_shot else None,
            )
        except HomeAssistantError:
            self.tracked.cleared(key)  # it never left
            raise

    async def async_order(self, key: str, write: str, payload: str) -> str | None:
        """Checks, then sends an order. While the console is on the broker, waits
        for its answer: refused, the action fails, saying why. Applied, waiting
        for PlayGuard, or no answer in time: the action returns (the order
        waits on the broker; a later refusal raises a notification). Returns the
        answer (APPLIED or WAITING), None without one."""
        self.check_order(key, write, payload)
        # Extra time sent again before the first has an answer would add twice on a console that is there.
        # Away, the broker keeps one order per topic: sending again only renews it.
        if (
            self.online is True
            and is_extra_time(key)
            and (waiting := self.tracked.pending(key)) is not None
            and waiting.value.casefold() == payload.casefold()
            and dt_util.utcnow().timestamp() - waiting.since < orders.REPEAT_GUARD_S
        ):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="order_already_waiting")
        now = order_clock()
        sent = [(p, t) for p, t in self._order_log.get(key, []) if now - t < ORDER_WINDOW]
        if (
            sent
            and sent[-1][0] == payload
            and now - sent[-1][1] < ORDER_DUPLICATE_WINDOW
            and key not in ONE_SHOT_ORDERS
        ):
            _LOGGER.info(
                "%s: order %s %s dropped: identical to the last one, sent %.2f s ago",
                self.base,
                key,
                payload,
                now - sent[-1][1],
            )
            return None
        if len(sent) >= ORDER_BURST:
            _LOGGER.warning(
                "%s: order %s %s refused: %d orders in %.0f s, too fast (an automation looping?)",
                self.base,
                key,
                payload,
                len(sent),
                ORDER_WINDOW,
            )
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="orders_too_fast")
        self._order_log[key] = [*sent, (payload, now)]
        if self.online is not True:
            await self.async_send(key, payload)
            return None
        waiter = (key, payload.casefold(), self.hass.loop.create_future())
        self._waiters.append(waiter)
        try:
            await self.async_send(key, payload)
            async with asyncio.timeout(ORDER_TIMEOUT):
                doc = await waiter[2]
        except TimeoutError:
            _LOGGER.debug("%s: no answer to %s yet, it waits on the broker", self.base, key)
            return None
        finally:
            self._waiters.remove(waiter)
        if doc is not None and doc.get("event_type") == REFUSED:
            _LOGGER.warning("%s: order %s refused by the console", self.base, key)
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="refused",
                translation_placeholders={"name": self.name, "reason": await self._async_reason(doc)},
            )
        return str(doc["event_type"]) if doc is not None else None

    @property
    def orders_waiting(self) -> int:
        """The actions waiting for the console's answer now."""
        return len(self._waiters)

    @callback
    def _release_waiters(self) -> None:
        """The console answers in a schema this integration does not read: the
        actions waiting return now, as they would after the delay (the order
        stays on the broker; the repair issue says why nothing was confirmed)."""
        for _, _, answer in self._waiters:
            if not answer.done():
                answer.set_result(None)

    @callback
    def _answer(self, doc: dict[str, Any]) -> None:
        """The console's answer to an order: to the action waiting for it, else
        and to the orders' notification (orders.py). Not for the integration's own order (its discovery)."""
        event_type, key, payload = doc.get("event_type"), doc.get("entity"), doc.get("payload")
        if event_type not in (APPLIED, REFUSED, WAITING) or key == "discovery":
            return
        sent = payload.casefold() if isinstance(payload, str) else None
        if isinstance(key, str):
            status = {APPLIED: orders.APPLIED, REFUSED: orders.REFUSED, WAITING: orders.CONFIRM}[event_type]
            self.tracked.answer(status, key, doc)
        if isinstance(key, str) and key.startswith("group_") and isinstance(payload, str):
            self._follow_group_order(event_type, key, payload, doc.get("reason"))
        for order, value, answer in self._waiters:
            if order == key and value == sent and not answer.done():
                answer.set_result(doc)
                return
        if event_type == REFUSED and doc.get("reason") in SETTINGS_REFUSING:
            self._refusal_issue(str(doc["reason"]))

    def _issue_refused(self, reason: str) -> str:
        return f"refused_{reason}_{self.console_id}"

    @callback
    def _refusal_issue(self, reason: str) -> None:
        """An order refused because of a setting on the console: a repair
        issue says which, until the state shows it changed."""
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._issue_refused(reason),
            config_entry_id=self.entry.entry_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=f"refused_{reason}",
            learn_more_url=learn_more(self.hass, f"refused_{reason}"),
            translation_placeholders={"name": self.name},
        )

    @callback
    def _clear_refusals(self) -> None:
        for reason, refusing in SETTINGS_REFUSING.items():
            if self.state is not None and not refusing(self.state):
                ir.async_delete_issue(self.hass, DOMAIN, self._issue_refused(reason))

    async def async_texts(self) -> dict[str, str]:
        """The integration's messages, in Home Assistant's language."""
        return await async_get_translations(self.hass, self.hass.config.language, "exceptions", [DOMAIN])

    async def _async_reason(self, doc: dict[str, Any]) -> str:
        return self.reason_text(doc, await self.async_texts())

    def reason_text(self, doc: dict[str, Any], texts: dict[str, str]) -> str:
        """Why the console refused, in words."""
        reason, rc = doc.get("reason"), doc.get("rc")
        key = f"reason_{reason}" if reason in REFUSAL_REASONS else "reason_other"
        if reason == "no_limit_today" and unlocked(self.state):
            key = "reason_no_limit_unlocked"  # an agent that reads the unlock as "no limit"
        text = texts.get(f"component.{DOMAIN}.exceptions.{key}.message")
        return text.format(reason=reason, rc=rc or "-") if text else str(reason)

    def order_text(self, doc: dict[str, Any], texts: dict[str, str]) -> str:
        """An event's order, by its entity's name, with its value (but a press)."""
        payload = doc.get("payload")
        if doc.get("entity") == ORDER_TIME_REQUEST:  # no entity of its own, and an id nobody wants to read
            return texts.get(f"component.{DOMAIN}.exceptions.order_time_request.message") or ORDER_TIME_REQUEST
        key = str(doc.get("entity"))
        # Orders of actions, without an entity to name them.
        said = {"add_bonus_time": "order_extra", "group_add_bonus_time": "order_group_extra"}.get(key)
        if key == "limits_week":
            said, payload = "order_limits_week", None
        if said and (text := texts.get(f"component.{DOMAIN}.exceptions.{said}.message")):
            return text.format(minutes=payload)
        order = self._order_name(key)
        if isinstance(payload, str) and payload and payload.upper() != "PRESS":
            order = f"{order}: {payload}"
        return order

    def _order_name(self, key: str) -> str:
        """An order by its entity's name, else by its key (an action's own order)."""
        from .group import GROUP_ENTITIES  # noqa: PLC0415  (it imports this module)

        registry = er.async_get(self.hass)
        for known, platform in [(d.key, d.platform) for d in ENTITIES] + [(d.key, d.platform) for d in GROUP_ENTITIES]:
            if known != key:
                continue
            entity_id = registry.async_get_entity_id(platform, DOMAIN, f"{self.console_id}_{key}")
            state = self.hass.states.get(entity_id) if entity_id else None
            if state is not None:
                return state.name
        return key

    # ---- statistics ----

    @callback
    def _schedule_statistics(self) -> None:
        if self._statistics_timer:
            self._statistics_timer()

        @callback
        def _run(_now: Any) -> None:
            self._statistics_timer = None
            from .statistics import async_import_days  # noqa: PLC0415 (the recorder may not be there)

            self.entry.async_create_background_task(
                self.hass, async_import_days(self.hass, self), f"{DOMAIN} {self.console_id} statistics"
            )

        self._statistics_timer = async_call_later(self.hass, STATISTICS_DELAY, _run)

    # ---- names ----

    def game_name(self, app_id: str | None) -> str | None:
        """A game's name from the names document, else None."""
        if not app_id:
            return None
        return (self.names.get("games") or {}).get(app_id.upper())

    def account_name(self, uid: str | None) -> str | None:
        """An account's name (its nickname on the console) from the names document, else None."""
        if not uid:
            return None
        return (self.names.get("accounts") or {}).get(uid.upper())
