"""What came home: the games Pulka finished downloading, for its card.

Pulka's state only names the last one. Its events name each of them as it
happens (`pulka/event`): those since the integration started are kept on the
console, the older ones are read once in the recorder's history of the *Pulka
events* entity (none without the recorder, or with the entity disabled)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any, NamedTuple

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SHELF_EVENT_TYPES
from .coordinator import PlayGuardConsole

FINISHED, FAILED = SHELF_EVENT_TYPES[:2]


class Told(NamedTuple):
    """Something Pulka said of a game."""

    when: datetime
    kind: str
    title: str


def read(states: Iterable[State]) -> list[Told]:
    """The events in the entity's history, each one once: its state is the time
    of the event, written again after a restart or when Pulka comes back."""
    out: dict[str, Told] = {}
    for state in states:
        if state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            continue
        when, title = dt_util.parse_datetime(state.state), state.attributes.get("title")
        if when is not None and isinstance(title, str) and title:
            out[state.state] = Told(when, str(state.attributes.get("event_type")), title)
    return list(out.values())


async def _async_recorded(hass: HomeAssistant, console: PlayGuardConsole, start: datetime) -> list[Told]:
    entity_id = er.async_get(hass).async_get_entity_id("event", DOMAIN, f"{console.console_id}_shelf_events")
    if entity_id is None or "recorder" not in hass.config.components:
        return []
    from homeassistant.components.recorder import history  # noqa: PLC0415
    from homeassistant.helpers.recorder import get_instance  # noqa: PLC0415

    found: dict[str, list[Any]] = await get_instance(hass).async_add_executor_job(
        lambda: history.get_significant_states(
            hass, start, console.started, [entity_id], significant_changes_only=False
        )
    )
    return [told for told in read(found.get(entity_id, [])) if told.when < console.started]


async def async_told(hass: HomeAssistant, console: PlayGuardConsole, start: datetime) -> list[Told]:
    """What Pulka said of its games since `start`, the oldest first."""
    if console.shelf_recorded is None:
        console.shelf_recorded = await _async_recorded(hass, console, start)
    live = (Told(when, doc["event_type"], doc["title"]) for when, doc in console.shelf_told)
    return [told for told in (*console.shelf_recorded, *live) if told.when >= start]


def arrivals(told: list[Told]) -> list[tuple[str, datetime]]:
    """The games that came, the last one first, each one once: the game, its
    update and its add-ons are as many downloads."""
    out: dict[str, datetime] = {}
    for one in reversed(told):
        if one.kind == FINISHED:
            out.setdefault(one.title, one.when)
    return list(out.items())


def missed(told: list[Told]) -> str | None:
    """The last game that failed and did not come since."""
    for one in reversed(told):
        if one.kind == FAILED and not any(
            o.kind == FINISHED and o.title == one.title and o.when > one.when for o in told
        ):
            return one.title
    return None
