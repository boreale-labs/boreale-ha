"""The Boréale dashboard: its script, served by Home Assistant, and the data
its cards read.

`www/` holds plain JavaScript modules, two landscapes and a font. Home
Assistant serves them under an address that carries a hash of their content
(`/boreale_static/<hash>/`): an update of the integration changes the address,
so a browser never runs an old script from its cache, and the modules it
imports come from the same version.

The cards read one subscription, `boreale/dashboard/subscribe`: every console's
day, from its documents and not from its entities (whose ids depend on the
language, and which can be disabled), sent again when something changed. Its
`schema` goes up when a field changes meaning; a field added keeps it, and a
page left open over an update that reads an older one asks to be loaded again
(www/store.js).
"""

from __future__ import annotations

import base64
from collections.abc import Callable
from datetime import datetime, timedelta
import hashlib
import logging
from pathlib import Path
from typing import Any, Final
import zlib

from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace.const import LOVELACE_DATA, ConfigNotFound
from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry, ConfigEntryChange, ConfigEntryState
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey
import probatio

from . import play
from .arrivals import arrivals, async_told, missed
from .const import CONF_CONSOLE_ID, DAYS, DOMAIN, SHELF_RESUME
from .coordinator import SETTINGS_REFUSING, PlayGuardConsole
from .orders import extra_minutes

_LOGGER = logging.getLogger(__name__)

SCHEMA: Final = 1
FOLDER: Final = Path(__file__).parent / "www"
STATIC: Final = "/boreale_static"
STRATEGY: Final = "custom:boreale"
SCRIPT: HassKey[str] = HassKey(f"{DOMAIN}_script")

NO_LIMIT: Final = 1440  # minutes: a limit of a whole day is no limit
COOLDOWN: Final = 1.0  # seconds: a console's documents come in bursts
REFRESH: Final = timedelta(minutes=1)  # bedtime and midnight come without news from the console
ARRIVED: Final = 12  # games Pulka's card may list: four beside the day, all of these on its own view
ARRIVED_WITHIN: Final = timedelta(days=7)
AHEAD: Final = 60  # seconds a console's clock may be ahead of Home Assistant's


async def async_dashboard_path(hass: HomeAssistant) -> str | None:
    """Where a Boréale dashboard is, when there is one."""
    if (lovelace := hass.data.get(LOVELACE_DATA)) is None:
        return None
    for path, dashboard in lovelace.dashboards.items():
        try:
            config = await dashboard.async_load(False)
        except ConfigNotFound:
            continue
        if (config.get("strategy") or {}).get("type") == STRATEGY:
            return f"/{path or 'lovelace'}"
    return None


def fingerprint(folder: Path) -> str:
    """A hash of what is served, names included."""
    digest = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        content = path.read_bytes()
        digest.update(f"{path.relative_to(folder).as_posix()}\0{len(content)}\0".encode())
        digest.update(content)
    return digest.hexdigest()[:12]


async def async_setup(hass: HomeAssistant) -> None:
    """The folder and the commands, once for every console. (A static path
    cannot be taken back; the script is only loaded while a console is set up.)"""
    base = f"{STATIC}/{await hass.async_add_executor_job(fingerprint, FOLDER)}"
    await hass.http.async_register_static_paths([StaticPathConfig(base, str(FOLDER), True)])
    hass.data[SCRIPT] = f"{base}/boreale.js"
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_icon)
    _LOGGER.debug("The dashboard's script is served at %s", hass.data[SCRIPT])


@callback
def async_load(hass: HomeAssistant) -> None:
    """Home Assistant's pages load the script (each address is kept once)."""
    add_extra_js_url(hass, hass.data[SCRIPT])


@callback
def async_unload(hass: HomeAssistant, entry: ConfigEntry[Any]) -> None:
    """No page loads it any more once `entry` was the last console."""
    if not any(
        other.entry_id != entry.entry_id and _wanted(other) for other in hass.config_entries.async_entries(DOMAIN)
    ):
        remove_extra_js_url(hass, hass.data[SCRIPT])


def _wanted(entry: ConfigEntry[Any]) -> bool:
    """A console set up, or that Home Assistant is setting up again."""
    return CONF_CONSOLE_ID in entry.data and entry.state in (
        ConfigEntryState.LOADED,
        ConfigEntryState.SETUP_IN_PROGRESS,
        ConfigEntryState.SETUP_RETRY,
    )


# ---- What a console's card shows.


def _consoles(hass: HomeAssistant) -> list[PlayGuardConsole]:
    return [
        entry.runtime_data
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED and isinstance(entry.runtime_data, PlayGuardConsole)
    ]


def _timestamp(value: datetime | None) -> int | None:
    return int(value.timestamp()) if value is not None else None


def _next(clock: Any, now: datetime) -> datetime | None:
    """The next time a clock shows "HH:MM:SS", from `now` (local) on."""
    time = dt_util.parse_time(clock) if isinstance(clock, str) else None
    if time is None:
        return None
    today = datetime.combine(now.date(), time, now.tzinfo)
    return today if today > now else datetime.combine(now.date() + timedelta(days=1), time, now.tzinfo)


def _game(console: PlayGuardConsole, app_id: str | None, name: str | None) -> dict[str, Any]:
    """A game; `icon` changes with its picture (ws_icon has it), None without one."""
    icon = console.icons.get(app_id.upper()) if app_id else None
    return {"app_id": app_id, "name": name or app_id, "icon": f"{zlib.crc32(icon):08x}" if icon else None}


async def _async_day(hass: HomeAssistant, console: PlayGuardConsole, now: datetime) -> dict[str, Any] | None:
    """PlayGuard's side; None for a console that never had it."""
    state = console.state
    if state is None:
        return None if console.has_pulka or console.playguard_absent else {"status": "waiting"}
    if console.playguard_absent:
        return {"status": "closed"}
    if not console.reachable and not console.keep_values:
        return {"status": "hidden"}

    today = play.today(console)
    timer = state.get("timer") or {}
    controls = state.get("controls") or {}
    midnight = dt_util.start_of_local_day(now)
    limit, left, minutes = today["limit_minutes"], today["remaining_minutes"], today["minutes"]
    playing, blocked_by, spoke = today["now_playing"], today["blocked_by"], state.get("ts")
    if limit is not None and (used := play.as_minutes(timer.get("used_min"))) is not None:
        minutes = used  # what the limit counts, so that both figures agree
    said = play.parse_date(state.get("local_date"))
    if not console.reachable and said is not None and said < now.date():
        # Asleep since another day: nothing was played today, and the day's own limit applies.
        usual = play.as_minutes((timer.get("limits") or {}).get(DAYS[now.isoweekday() % 7]))
        if usual is not None:
            limit = usual if usual < NO_LIMIT else None
        minutes, left, playing, blocked_by, spoke = 0, limit, None, None, None
    if timer.get("enabled") is False:  # neither its limit nor its bedtime blocks
        limit = left = blocked_by = None

    unlocked = controls.get("enabled") is False or controls.get("temp_unlocked") is True
    bed = night_until = None
    if timer.get("enabled") is not False and (bedtime := today["bedtime"]) is not None:
        bed, wake = _next(bedtime["start"], now), _next(bedtime["end"], now)
        if wake is not None and (blocked_by == "bedtime" or (bed is not None and wake < bed)):
            night_until = wake  # it wakes before it goes to bed: this is the night
    ahead = isinstance(spoke, int) and 0 < spoke <= now.timestamp() + AHEAD
    refused = next((reason for reason, refusing in SETTINGS_REFUSING.items() if refusing(state)), None)
    return {
        "status": "ok",
        "minutes": minutes,
        "limit": limit,
        "left": left,
        "playing": _game(console, playing["app_id"], playing["name"]) if playing else None,
        "as_of": spoke if ahead else int(now.timestamp()),  # when `left` was true
        "bed": _timestamp(bed),
        "night_until": _timestamp(night_until),
        "locked": timer.get("console_locked") is True,
        "unlocked": unlocked,
        "refused": refused,
        # What was sent and has no answer yet, oldest first (orders.py).
        "pending": [
            {"entity": o.key, "minutes": extra_minutes(o.key, o.value), "status": o.status}
            for o in console.tracked.waiting()
        ],
        "asks": console.asks,
        "confirms": console.confirms_group,
        "day_start": _timestamp(midnight),
        "day_end": _timestamp(dt_util.start_of_local_day(now.date() + timedelta(days=1))),
        "sessions": await _async_played(hass, console, midnight, now, playing),
    }


async def _async_played(
    hass: HomeAssistant, console: PlayGuardConsole, midnight: datetime, now: datetime, playing: dict[str, Any] | None
) -> list[dict[str, Any]]:
    """Today's games on the clock: the recorder's, and the one going on (which
    the recorder has a little later, and not from before a restart)."""
    from .calendar import async_sessions  # noqa: PLC0415  (the platform imports the package)

    ids = {name: app_id for app_id, name in (console.names.get("games") or {}).items()}
    out = [
        {
            **_game(console, ids.get(event.summary), event.summary),
            "start": int(event.start_datetime_local.timestamp()),
            "end": int(event.end_datetime_local.timestamp()),
        }
        for event in await async_sessions(hass, console.console_id, midnight, now)
    ]
    if playing is not None and console.reachable:
        start = ((console.state or {}).get("activity_today") or {}).get("now_playing", {}).get("since")
        end = int(now.timestamp())
        if out and out[-1]["name"] == playing["name"] and out[-1]["end"] >= end - 300:
            out[-1]["end"] = end
        elif isinstance(start, int) and start < end:
            start = max(start, int(midnight.timestamp()), out[-1]["end"] if out else 0)
            out.append({**_game(console, playing["app_id"], playing["name"]), "start": start, "end": end})
    return out


def _week(console: PlayGuardConsole, now: datetime, minutes: int | None) -> dict[str, Any]:
    """The seven days up to today: each one's minutes, all together, by account and by game.
    `minutes` is today's, as the day's card says it."""
    known = play.window(console)
    last = play.parse_date(known[-1]) if known else None
    today = now.date()
    if last is not None and console.reachable:
        today = last  # its own date, while it is there to say it
    days = [(today - timedelta(days=back)).isoformat() for back in range(6, -1, -1)]

    def spread(row: list[int]) -> list[int]:
        said = dict(zip(known, row, strict=False))
        return [said.get(day, 0) for day in days]

    totals = spread(list(play.week_days(console).values()))
    if minutes is not None:
        totals[-1] = minutes
    people = play.table(console, "accounts", "uid", "per_account")
    games = ((app_id, spread(row)) for app_id, row in play.week_games(console).items())
    return {
        "days": days,
        "minutes": totals,
        # None: the console does not say who played (its accounts' time is not published).
        "accounts_known": people is not None,
        "people": [
            {"id": uid, "name": console.account_name(uid) or uid[:8], "minutes": spread(row)}
            for uid, row in (people or {}).items()
        ],
        "games": [
            {**_game(console, app_id, console.game_name(app_id)), "minutes": row} for app_id, row in games if any(row)
        ],
    }


def _limit(value: Any) -> int | None:
    """A limit in minutes; None for none (a whole day)."""
    minutes = play.as_minutes(value)
    return minutes if minutes is not None and minutes < NO_LIMIT else None


def _rules(console: PlayGuardConsole, ids: dict[str, str]) -> dict[str, Any]:
    """The days' limits, those the console has not applied yet, and what else says when to stop."""
    timer = (console.state or {}).get("timer") or {}
    said = timer.get("limits") or {}
    limits = {day: _limit(said[day]) for day in DAYS if play.as_minutes(said.get(day)) is not None}
    waiting: dict[str, int | None] = {}
    for key, value in console.limits_waiting.items():
        values = value.split(",") if key == "limits_week" else [value]
        if not all(v.strip().isdecimal() for v in values):
            continue  # the console will refuse it
        minutes = [_limit(int(v)) for v in values]
        if key == "limits_week":
            if len(minutes) == len(DAYS):
                waiting |= dict(zip(DAYS, minutes, strict=True))
        else:
            waiting |= dict.fromkeys(DAYS if key == "limit_uniform" else [key.removeprefix("limit_")], minutes[0])
    bedtime, profile = timer.get("bedtime") or {}, timer.get("profile")
    hours = [bedtime.get("start"), bedtime.get("end")]
    return {
        "on": timer.get("enabled") is not False,
        "limits": limits,
        "waiting": {day: m for day, m in waiting.items() if day not in limits or limits[day] != m},
        "bed": hours if bedtime.get("enabled") and all(dt_util.parse_time(_text(h) or "") for h in hours) else None,
        "profile": profile if isinstance(profile, str) and profile else None,
        "entities": {key: ids.get(key) for key in ("bedtime_enabled", "bedtime_alarm", "bedtime_end_time", "profile")},
    }


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


async def _async_pulka(
    hass: HomeAssistant, console: PlayGuardConsole, ids: dict[str, str], known: bool, now: datetime
) -> dict[str, Any] | None:
    """Pulka's side; None for a console that never had it."""
    if not known and not console.pulka_reports:
        return None
    doc = console.pulka or {}
    downloads, storage = doc.get("downloads") or {}, doc.get("storage") or {}
    failure = downloads.get("failure")
    if not isinstance(failure, dict):
        failure = {}
    told = await async_told(hass, console, now - ARRIVED_WITHIN)
    home = arrivals(told)
    app_ids = {name: app_id for app_id, name in (console.names.get("games") or {}).items()}
    midnight = dt_util.start_of_local_day(now)
    return {
        "open": console.pulka_reports and (console.reachable or console.keep_values),
        "pending": play.as_minutes(downloads.get("pending")) or 0,
        "running": play.as_minutes(downloads.get("running")) or 0,
        "paused": play.as_minutes(downloads.get("paused")) or 0,
        "failed": play.as_minutes(downloads.get("failed")) or 0,
        "progress": play.as_minutes(downloads.get("progress")),
        "current": _text(downloads.get("current")),
        "last_installed": _text(doc.get("last_installed")),
        "arrived": [
            {**_game(console, app_ids.get(title), title), "at": int(when.timestamp()), "today": when >= midnight}
            for title, when in home[:ARRIVED]
        ],
        "week": len(home),  # arrived over the last seven days, the ones not listed too
        # A build from before `failure` only tells it in its events, without a cause.
        "missed": _text(failure.get("title")) or missed(told),
        "cause": _text(failure.get("cause")),
        "free": play.as_minutes(storage.get("free")),
        "entity": ids.get("shelf_progress"),  # unavailable while Pulka is closed
        "pause": ids.get("shelf_pause"),
        "resume": ids.get("shelf_resume") if console.pulka_takes(SHELF_RESUME) else None,
    }


def _common(console: PlayGuardConsole, now: datetime) -> dict[str, Any] | None:
    """The play time its group shares, as its agent counts it; None for a console without a group.

    `id` is the console's own, by which the others name it in `consoles`: a page puts the consoles of one
    group together with it. Nothing is worked out here either."""
    from . import group, people  # noqa: PLC0415  (their alerts import this module)

    if not console.common_active:
        return None
    doc = console.common or {}
    status, name = doc.get("status"), doc.get("group")
    said = play.parse_date(doc.get("local_date"))
    return {
        "id": console.console_id,
        "group": name if isinstance(name, str) and name else None,
        "status": status if status in group.STATUSES else None,
        # A console that left: its values are not kept, or it told them on another day than this one.
        "stale": not console.reachable and (not console.keep_values or (said is not None and said < now.date())),
        "played": group.minutes(doc.get("played_min")),
        "left": group.minutes(doc.get("left_min")),
        "limit": group.minutes(doc.get("quota_min")),
        "buffer": group.minutes(doc.get("offline_cap_min")),
        "reserved": group.minutes(doc.get("reserved_min")),
        "extra": group.minutes(doc.get("extra_min")) or 0,
        "own": group.minutes(doc.get("own_min")),
        "applied": doc.get("applied") is True,
        "conflict": doc.get("conflict") is True,
        # The orders for the group this console was to confirm: waiting, or what became of them.
        "orders": [
            {k: order[k] for k in ("entity", "payload", "status", "at")} for order in console.group_orders.values()
        ],
        # Who is who across the group's consoles (people.py); None while no console told it.
        "people": None
        if (persons := people.table(console)) is None
        else [
            {"id": p.id, "name": p.name, "accounts": [{"console": w, "uid": u} for w, u in p.accounts]} for p in persons
        ],
        "consoles": [
            {
                "id": member["id"],
                "name": member["name"],
                "how": member["how"],
                "minutes": member["used_min"],
                "set_aside": member["buffer_min"],
            }
            for member in group.members(console)
        ],
    }


async def async_console(hass: HomeAssistant, console: PlayGuardConsole, user: User) -> dict[str, Any] | None:
    """A console as `user` may see it; None when they may not."""
    prefix = f"{console.console_id}_"
    entities = er.async_entries_for_config_entry(er.async_get(hass), console.entry.entry_id)
    known = {e.unique_id.removeprefix(prefix): e for e in entities if e.unique_id.startswith(prefix)}
    ids = {key: e.entity_id for key, e in known.items() if e.disabled_by is None}
    # What says whether it is there stands for the whole console.
    may, online = user.permissions.check_entity, console.online_entity
    if not may(online, POLICY_READ):
        return None
    now = dt_util.now()
    day = await _async_day(hass, console, now)
    if day is not None and day["status"] == "ok":
        day |= {"week": _week(console, now, day["minutes"]), "rules": _rules(console, ids)}
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, console.console_id), console.entry.entry_id)
    spoke = (console.state or {}).get("ts")
    return {
        "entry_id": console.entry.entry_id,
        "device_id": device.id if device else None,
        "name": (device and (device.name_by_user or device.name)) or console.entry.title,
        "online": console.reachable,
        "switch2": console.switch2 is True,
        "kaihen": console.kaihen,
        "seen": spoke if isinstance(spoke, int) and 0 < spoke <= now.timestamp() + AHEAD else None,
        "control": may(online, POLICY_CONTROL),
        "playguard": day,
        "common": _common(console, now),
        "pulka": await _async_pulka(hass, console, ids, any(key.startswith("shelf_") for key in known), now),
    }


# ---- The commands.


@websocket_api.websocket_command({probatio.Required("type"): "boreale/dashboard/subscribe"})
@websocket_api.async_response
async def ws_subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The consoles' day, now and each time it changes."""
    last: list[dict[str, Any]] | None = None
    listening: list[CALLBACK_TYPE] = []

    async def send() -> None:
        nonlocal last
        consoles = [await async_console(hass, console, connection.user) for console in _consoles(hass)]
        shown = [console for console in consoles if console is not None]
        if shown == last or not active:
            return
        last = shown
        connection.send_message(websocket_api.event_message(msg["id"], {"schema": SCHEMA, "consoles": shown}))

    debouncer = Debouncer(hass, _LOGGER, cooldown=COOLDOWN, immediate=False, function=send)

    @callback
    def refresh(_now: datetime | None = None) -> None:
        debouncer.async_schedule_call()

    @callback
    def listen() -> None:
        while listening:
            listening.pop()()
        for console in _consoles(hass):
            listening.append(console.async_add_listener(refresh, clock=True))
            listening.append(console.async_add_shelf_event_listener(lambda _doc: refresh()))

    @callback
    def entry_changed(_change: ConfigEntryChange, entry: ConfigEntry[Any]) -> None:
        if entry.domain == DOMAIN:
            listen()
            refresh()

    active = True
    undo: list[Callable[[], None]] = [
        async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, entry_changed),
        async_track_time_interval(hass, refresh, REFRESH),
        debouncer.async_shutdown,
    ]

    @callback
    def stop() -> None:
        nonlocal active
        active = False
        for end in (*undo, *listening):
            end()
        listening.clear()

    listen()
    connection.subscriptions[msg["id"]] = stop
    connection.send_result(msg["id"])
    await send()


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "boreale/dashboard/icon",
        probatio.Required("entry_id"): str,
        probatio.Required("app_id"): str,
    }
)
@websocket_api.async_response
async def ws_icon(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """A game's icon, a JPEG in base64 (asked for once by a page, not sent with each change)."""
    for console in _consoles(hass):
        if console.entry.entry_id == msg["entry_id"] and await async_console(hass, console, connection.user):
            if (icon := console.icons.get(msg["app_id"].upper())) is not None:
                connection.send_result(msg["id"], {"jpeg": base64.b64encode(icon).decode()})
                return
    connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such icon")
