"""Services: the same scalar orders as the entities, with the same bounds;
and the play time, as a response. Each one takes a target (devices, entities,
areas, floors, labels) and reaches every PlayGuard console it designates."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import timedelta
import logging
from typing import Any, cast

from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized, UnknownUser
from homeassistant.helpers import config_validation as cv, device_registry as dr, service
from homeassistant.util import dt as dt_util
from homeassistant.util.json import JsonValueType
import probatio

from . import group, play
from .bridge import BridgeHub
from .bridge_maintenance import MAX_MESSAGE, BridgeMaintenance
from .const import DAYS, DOMAIN, ORDER_TIME_REQUEST, REQUEST_ID_RE, WRITE_FREE, WRITE_TIMER
from .coordinator import PlayGuardConsole

ATTR_MINUTES = "minutes"
ATTR_DAY = "day"
ATTR_WEEK = "week"
ATTR_PROFILE = "profile"
ATTR_REQUEST_ID = "request_id"
ATTR_DAY_OF_WEEK = "day_of_week"
ATTR_MAX_PLAY_TIME = "max_play_time"
ATTR_BEDTIME_START = "bedtime_start"
ATTR_BEDTIME_END = "bedtime_end"
ATTR_PERIOD = "period"
ATTR_START = "start"
ATTR_DURATION = "duration"
ATTR_MESSAGE = "message"
ATTR_AUTOMATIC_END = "automatic_end"
ATTR_FINISH_DOWNLOADS = "finish_downloads"

_LOGGER = logging.getLogger(__name__)

# The target keys Home Assistant puts in the call's data (`device_id`,
# `entity_id`, `area_id`, `floor_id`, `label_id`). A call written with the old
# `device_id` field alone is the same call, so it keeps working.
_TARGET = dict(cv.TARGET_SERVICE_FIELDS)

_LIMIT = probatio.All(probatio.Coerce(int), probatio.Range(min=0, max=1440))

SET_LIMITS_SCHEMA = probatio.All(
    probatio.Schema(
        {
            **_TARGET,
            probatio.Optional(ATTR_MINUTES): _LIMIT,
            probatio.Optional(ATTR_DAY, default="all"): probatio.In(("all", "today", *DAYS)),
            probatio.Optional(ATTR_WEEK): probatio.All(cv.ensure_list, [_LIMIT], probatio.Length(min=7, max=7)),
        }
    ),
    cv.has_at_least_one_key(ATTR_MINUTES, ATTR_WEEK),
)
# Same field names as Home Assistant's own Nintendo parental controls action,
# so an automation written for one runs on the other with the device changed.
DAY_OF_WEEK = {
    day: DAYS[i] for i, day in enumerate(("sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"))
}
DAILY_RESTRICTIONS_SCHEMA = probatio.Schema(
    {
        **_TARGET,
        probatio.Required(ATTR_DAY_OF_WEEK): probatio.In(tuple(DAY_OF_WEEK)),
        probatio.Optional(ATTR_MAX_PLAY_TIME): _LIMIT,
        probatio.Optional(ATTR_BEDTIME_START): cv.time,
        probatio.Optional(ATTR_BEDTIME_END): cv.time,
    }
)
BONUS_SCHEMA = probatio.Schema(
    {
        **_TARGET,
        probatio.Required(ATTR_MINUTES): probatio.All(probatio.Coerce(int), probatio.Range(min=5, max=180)),
    }
)
# 0 declines; anything else is the extra time given, within the console's bounds.
ANSWER_SCHEMA = probatio.Schema(
    {
        **_TARGET,
        probatio.Required(ATTR_MINUTES): probatio.All(
            probatio.Coerce(int), probatio.Any(0, probatio.Range(min=5, max=180))
        ),
        probatio.Optional(ATTR_REQUEST_ID): probatio.All(cv.string, probatio.Match(REQUEST_ID_RE.pattern)),
    }
)
GROUP_BUFFER_SCHEMA = probatio.Schema({**_TARGET, probatio.Required(ATTR_MINUTES): _LIMIT})
PROFILE_SCHEMA = probatio.Schema(
    {
        **_TARGET,
        probatio.Required(ATTR_PROFILE): probatio.All(cv.string, probatio.Length(min=1, max=32)),
    }
)
DEVICE_SCHEMA = probatio.Schema({**_TARGET})
PLAY_TIME_SCHEMA = probatio.Schema(
    {
        **_TARGET,
        probatio.Optional(ATTR_PERIOD, default="today"): probatio.In(("today", "week")),
    }
)


def _message(value: Any) -> str:
    """The words shown on the consoles, as long as the bridge takes them."""
    text = " ".join(cv.string(value).split())
    if len(text.encode()) > MAX_MESSAGE:
        raise probatio.Invalid(f"longer than {MAX_MESSAGE} bytes")
    return text


# The bridge's own bounds: a minute to seven days, and downloads that go on for a day at most.
_BRIDGE = {probatio.Optional(ATTR_DEVICE_ID): cv.string}
START_MAINTENANCE_SCHEMA = probatio.Schema(
    {
        **_BRIDGE,
        probatio.Optional(ATTR_START): cv.datetime,
        probatio.Optional(ATTR_DURATION): probatio.All(
            cv.time_period, probatio.Range(min=timedelta(minutes=1), max=timedelta(days=7))
        ),
        probatio.Optional(ATTR_MESSAGE): _message,
        probatio.Optional(ATTR_AUTOMATIC_END, default=True): cv.boolean,
        probatio.Optional(ATTR_FINISH_DOWNLOADS): probatio.All(
            cv.time_period, probatio.Range(min=timedelta(0), max=timedelta(days=1))
        ),
    }
)
END_MAINTENANCE_SCHEMA = probatio.Schema(_BRIDGE)

# Service -> (order, write class) for the ones that take no value.
PRESS = {
    "stop_today": ("stop_today", WRITE_TIMER),
    "lock_now": ("lock_now", WRITE_FREE),
    "sync_now": ("sync_now", WRITE_FREE),
    "request_report": ("export_report", WRITE_FREE),
}


async def _consoles(hass: HomeAssistant, call: ServiceCall) -> list[PlayGuardConsole]:
    """The loaded PlayGuard consoles the call's target designates, whether it
    names their devices, their entities, or an area, a floor or a label that
    holds them; what belongs to another integration, or to a Lantern bridge, is
    left out. A target that designates no console is refused, saying so."""
    consoles: list[PlayGuardConsole] = []
    for entry_id in sorted(await service.async_extract_config_entry_ids(call)):
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
            continue
        if isinstance(entry.runtime_data, PlayGuardConsole):
            consoles.append(entry.runtime_data)
    if not consoles:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_console_targeted")
    _LOGGER.debug("%s reaches %d console(s): %s", call.service, len(consoles), [c.name for c in consoles])
    return consoles


async def _to_order(hass: HomeAssistant, call: ServiceCall) -> list[PlayGuardConsole]:
    """The same, for an action that changes something: refused to a user who may
    not control one of them, as Home Assistant refuses its entities' own actions
    (a call without a user is an automation's)."""
    consoles = await _consoles(hass, call)
    await _may_control(hass, call, [console.online_entity for console in consoles])
    return consoles


async def _to_groups(hass: HomeAssistant, call: ServiceCall) -> list[PlayGuardConsole]:
    """One console of each group the call designates: an order for a group is sent once. A console that says
    it has no group is refused."""
    chosen: dict[str, PlayGuardConsole] = {}
    for console in await _to_order(hass, call):
        if console.common_told and not console.common_active:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="not_linked", translation_placeholders={"name": console.name}
            )
        chosen.setdefault(group.group_id(console), console)
    return list(chosen.values())


async def _may_control(hass: HomeAssistant, call: ServiceCall, entity_ids: list[str]) -> None:
    if (user_id := call.context.user_id) is None:
        return
    user = await hass.auth.async_get_user(user_id)
    if user is None:
        raise UnknownUser(context=call.context, permission=POLICY_CONTROL)
    for entity_id in entity_ids:
        if not user.permissions.check_entity(entity_id, POLICY_CONTROL):
            raise Unauthorized(context=call.context, entity_id=entity_id, permission=POLICY_CONTROL)


async def _bridge_maintenance(hass: HomeAssistant, call: ServiceCall) -> BridgeMaintenance:
    """The maintenance of the bridge the call names, or of the only one there is."""
    bridges = [
        entry.runtime_data
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        if isinstance(entry.runtime_data, BridgeHub)
    ]
    if (device_id := call.data.get(ATTR_DEVICE_ID)) is not None:
        device = dr.async_get(hass).async_get(device_id)
        named = device.config_entries if device is not None else set()
        bridges = [hub for hub in bridges if hub.entry_id in named]
    if not bridges:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_bridge_targeted")
    ready = [hub for hub in bridges if hub.maintenance is not None]
    if not ready:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="bridge_api_missing",
            translation_placeholders={"name": bridges[0].name},
        )
    if len(ready) > 1:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="which_bridge")
    [hub] = ready
    assert hub.maintenance is not None  # (for the type checker: they were just sorted out)
    # Its sensor is what a user may control or not; without one, only an administrator.
    await _may_control(hass, call, [hub.maintenance_entity or f"sensor.{DOMAIN}_maintenance"])
    return hub.maintenance


async def _each(consoles: list[PlayGuardConsole], act: Callable[[PlayGuardConsole], Awaitable[object]]) -> None:
    """Runs the action on each console: one that refuses does not keep the
    others from being reached, and the first refusal is raised at the end."""
    first: HomeAssistantError | None = None
    for console in consoles:
        try:
            await act(console)
        except HomeAssistantError as err:
            _LOGGER.warning("%s: %s", console.name, err)
            first = first or err
    if first is not None:
        raise first


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Registers the services."""

    async def set_limits(call: ServiceCall) -> None:
        consoles = await _to_order(hass, call)
        if ATTR_WEEK in call.data:
            value = ",".join(str(m) for m in call.data[ATTR_WEEK])
            await _each(consoles, lambda console: console.async_order("limits_week", WRITE_TIMER, value))
            return
        day, minutes = call.data[ATTR_DAY], str(call.data[ATTR_MINUTES])
        key = {"all": "limit_uniform", "today": "max_screentime_today"}.get(day, f"limit_{day}")
        await _each(consoles, lambda console: console.async_order(key, WRITE_TIMER, minutes))

    async def update_daily_restrictions(call: ServiceCall) -> None:
        # Unlike the native action, an omitted field is left as it is, and the
        # bedtime is the console's one, for every day (it has no per-day bedtime).
        consoles = await _to_order(hass, call)
        start, end = call.data.get(ATTR_BEDTIME_START), call.data.get(ATTR_BEDTIME_END)
        if (start is None) != (end is None):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="bedtime_both")

        async def apply(console: PlayGuardConsole) -> None:
            if ATTR_MAX_PLAY_TIME in call.data:
                day = DAY_OF_WEEK[call.data[ATTR_DAY_OF_WEEK]]
                await console.async_order(f"limit_{day}", WRITE_TIMER, str(call.data[ATTR_MAX_PLAY_TIME]))
            if start is not None and end is not None:
                await console.async_order("bedtime_alarm", WRITE_TIMER, start.strftime("%H:%M"))
                await console.async_order("bedtime_end_time", WRITE_TIMER, end.strftime("%H:%M"))
                await console.async_order("bedtime_enabled", WRITE_TIMER, "ON")

        await _each(consoles, apply)

    async def add_bonus_time(call: ServiceCall) -> None:
        minutes = str(call.data[ATTR_MINUTES])
        await _each(
            await _to_order(hass, call), lambda console: console.async_order("add_bonus_time", WRITE_TIMER, minutes)
        )

    async def answer_time_request(call: ServiceCall) -> None:
        consoles = await _to_order(hass, call)
        minutes, named = call.data[ATTR_MINUTES], call.data.get(ATTR_REQUEST_ID)
        # Without an id: each console of the target that has a request waiting.
        asked = {c.console_id: named or c.waiting_request for c in consoles}
        if not any(asked.values()):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_waiting_request")
        await _each(
            [c for c in consoles if asked[c.console_id]],
            lambda c: c.async_order(ORDER_TIME_REQUEST, WRITE_TIMER, f"{asked[c.console_id]}:{minutes}"),
        )

    async def add_group_bonus_time(call: ServiceCall) -> None:
        minutes = str(call.data[ATTR_MINUTES])
        await _each(await _to_groups(hass, call), lambda c: group.async_group_order(c, group.ORDER_EXTRA, minutes))

    async def set_group_offline_buffer(call: ServiceCall) -> None:
        minutes = str(call.data[ATTR_MINUTES])
        await _each(await _to_groups(hass, call), lambda c: group.async_group_order(c, group.ORDER_BUFFER, minutes))

    async def apply_profile(call: ServiceCall) -> None:
        consoles = await _to_order(hass, call)
        profile = call.data[ATTR_PROFILE]
        # Every console is checked before any is changed: a profile one of them
        # does not know leaves them all as they were.
        for console in consoles:
            known = (console.state or {}).get("profiles")
            if isinstance(known, list) and profile not in known:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="no_such_profile",
                    translation_placeholders={"profile": profile},
                )
        await _each(consoles, lambda console: console.async_order("profile", WRITE_TIMER, profile))

    async def press(call: ServiceCall) -> None:
        key, write = PRESS[call.service]
        await _each(await _to_order(hass, call), lambda console: console.async_order(key, write, "PRESS"))

    async def get_play_time(call: ServiceCall) -> ServiceResponse:
        consoles = await _consoles(hass, call)
        week = call.data[ATTR_PERIOD] == "week"
        answers: list[JsonValueType] = [
            {"console": c.name, **(play.week(c) if week else play.today(c))} for c in consoles
        ]
        # One console: its answer as it always was; several: one answer each.
        if len(answers) == 1:
            return cast("ServiceResponse", answers[0])
        return {"consoles": answers}

    async def start_maintenance(call: ServiceCall) -> None:
        maintenance = await _bridge_maintenance(hass, call)
        plan: dict[str, Any] = {"resume": call.data[ATTR_AUTOMATIC_END]}
        if (start := call.data.get(ATTR_START)) is not None:  # without a zone: Home Assistant's
            plan["start"] = dt_util.as_utc(start).strftime("%Y-%m-%dT%H:%M:%SZ")
        if (duration := call.data.get(ATTR_DURATION)) is not None:
            plan["minutes"] = max(1, round(duration.total_seconds() / 60))
        if message := call.data.get(ATTR_MESSAGE):
            plan["text"] = message
        if (finish := call.data.get(ATTR_FINISH_DOWNLOADS)) is not None:
            plan["grace_minutes"] = round(finish.total_seconds() / 60)
        await maintenance.async_plan(plan)

    async def end_maintenance(call: ServiceCall) -> None:
        await (await _bridge_maintenance(hass, call)).async_end()

    hass.services.async_register(DOMAIN, "start_maintenance", start_maintenance, schema=START_MAINTENANCE_SCHEMA)
    hass.services.async_register(DOMAIN, "end_maintenance", end_maintenance, schema=END_MAINTENANCE_SCHEMA)
    hass.services.async_register(DOMAIN, "set_limits", set_limits, schema=SET_LIMITS_SCHEMA)
    hass.services.async_register(
        DOMAIN, "update_daily_restrictions", update_daily_restrictions, schema=DAILY_RESTRICTIONS_SCHEMA
    )
    hass.services.async_register(DOMAIN, "add_bonus_time", add_bonus_time, schema=BONUS_SCHEMA)
    hass.services.async_register(DOMAIN, "answer_time_request", answer_time_request, schema=ANSWER_SCHEMA)
    hass.services.async_register(DOMAIN, "add_group_bonus_time", add_group_bonus_time, schema=BONUS_SCHEMA)
    hass.services.async_register(
        DOMAIN, "set_group_offline_buffer", set_group_offline_buffer, schema=GROUP_BUFFER_SCHEMA
    )
    hass.services.async_register(DOMAIN, "apply_profile", apply_profile, schema=PROFILE_SCHEMA)
    hass.services.async_register(
        DOMAIN, "get_play_time", get_play_time, schema=PLAY_TIME_SCHEMA, supports_response=SupportsResponse.ONLY
    )
    for name in PRESS:
        hass.services.async_register(DOMAIN, name, press, schema=DEVICE_SCHEMA)
