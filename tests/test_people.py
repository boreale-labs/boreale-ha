"""Who plays on the linked consoles: a person's play time on all of them, from the table a parent made in
PlayGuard, each account counted once, on its own console."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest

from custom_components.boreale.const import DOMAIN

from .conftest import CONSOLE_ID
from .test_group import MEMBER, OTHER, SHARED, TREE, _entry, _named, _start, _tell

OTHER_TREE = f"boreale/{OTHER}"
ANA, ANA_B, LEO, MAX = "A" * 32, "B" * 32, "C" * 32, "D" * 32


def _table(rev: int = 1, by: str = CONSOLE_ID, group: str = "7f3a9c21", **more: Any) -> dict[str, Any]:
    people = more.get(
        "people",
        [
            # Lower case, as the console writes people.json.
            {
                "id": "p1",
                "name": "Ana",
                "accounts": [{"console": CONSOLE_ID, "uid": ANA.lower()}, {"console": OTHER, "uid": ANA_B.lower()}],
            },
            {"id": "p2", "name": "Leo", "accounts": [{"console": CONSOLE_ID, "uid": LEO.lower()}]},
        ],
    )
    return {"schema": 1, "group": group, "rev": rev, "by": by, "people": people}


def _log(accounts: dict[str, int], date: str | None = None) -> dict[str, Any]:
    return {
        "local_date": date or dt_util.now().date().isoformat(),
        "total_min": sum(accounts.values()),
        "per_app": [],
        "per_account": [{"uid": uid, "min": minutes} for uid, minutes in accounts.items()],
    }


async def _pair(hass: HomeAssistant, state: dict) -> None:
    """Two consoles set up here, linked: each tells its group."""
    await _start(hass, _entry(), state)
    await _start(hass, _entry(OTHER), _named(state, "Basement"), OTHER)
    await _tell(hass, SHARED)
    await _tell(hass, {**SHARED, "members": [{**MEMBER, "id": CONSOLE_ID}]}, f"{OTHER_TREE}/playguard/common")


def _entity(hass: HomeAssistant, console: str, person: str = "p1", period: str = "today") -> str | None:
    return er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{console}_person_{person}_{period}")


def _state(hass: HomeAssistant, console: str = CONSOLE_ID, person: str = "p1", period: str = "today") -> Any:
    entity_id = _entity(hass, console, person, period)
    assert entity_id
    return hass.states.get(entity_id)


async def test_a_person_across_consoles(hass: HomeAssistant, mqtt_mock, state: dict) -> None:
    await _pair(hass, state)
    yesterday = (dt_util.now().date() - timedelta(days=1)).isoformat()
    await _tell(hass, _log({ANA: 40, LEO: 10, MAX: 5}), f"{TREE}/playguard/activity")
    await _tell(hass, _log({ANA_B: 35}), f"{OTHER_TREE}/playguard/activity")
    await _tell(hass, _log({ANA_B: 20}, yesterday), f"{OTHER_TREE}/playguard/activity/{yesterday}")
    assert _entity(hass, CONSOLE_ID) is None  # no table: each account on its own
    await _tell(hass, _table(), f"{TREE}/playguard/people")

    for console in (CONSOLE_ID, OTHER):  # on each console Ana has an account on, the household's total
        today = _state(hass, console)
        assert today.state == "75"
        assert today.attributes["consoles"] == {"Salon": 40, "Basement": 35}
        assert today.attributes["not_counted"] == []
        assert today.attributes["friendly_name"].endswith("Ana's household play time today")
        assert float(_state(hass, console, period="week").state) == pytest.approx(95 / 60)
    # One account alone has that account's own sensors.
    assert _entity(hass, CONSOLE_ID, "p2") is None


async def test_the_newest_table_counts(hass: HomeAssistant, mqtt_mock, state: dict) -> None:
    await _pair(hass, state)
    await _tell(hass, _log({ANA: 40}), f"{TREE}/playguard/activity")
    await _tell(hass, _log({ANA_B: 35}), f"{OTHER_TREE}/playguard/activity")
    await _tell(hass, _table(), f"{TREE}/playguard/people")
    renamed = _table(rev=2, by=OTHER)
    renamed["people"][0]["name"] = "Ana B."
    await _tell(hass, renamed, f"{OTHER_TREE}/playguard/people")
    assert _state(hass).attributes["friendly_name"].endswith("Ana B.'s household play time today")
    # Another group's table, or a newer schema, is not this group's table.
    await _tell(hass, _table(rev=9, group="00000000", people=[]), f"{OTHER_TREE}/playguard/people")
    assert _state(hass).state == "75"  # the other console's table is gone: ours, revision 1
    assert _state(hass).attributes["friendly_name"].endswith("Ana's household play time today")
    await _tell(hass, {**_table(rev=10), "schema": 2, "people": []}, f"{TREE}/playguard/people")
    assert _state(hass).state == "75"


async def test_an_account_is_counted_once(hass: HomeAssistant, mqtt_mock, state: dict) -> None:
    await _pair(hass, state)
    await _tell(hass, _log({ANA: 40}), f"{TREE}/playguard/activity")
    await _tell(hass, _log({ANA_B: 35}), f"{OTHER_TREE}/playguard/activity")
    ours, theirs = {"console": CONSOLE_ID, "uid": ANA}, {"console": OTHER, "uid": ANA_B}
    people = [
        {"id": "p1", "name": "Ana", "accounts": [ours, ours, theirs, {"console": "ffffffff", "uid": LEO}]},
        {"id": "p3", "name": "Twice", "accounts": [ours, theirs]},
        "nobody",
        {"id": "Not An Id", "name": "Nobody", "accounts": [ours, theirs]},
        {"id": "p4", "name": "  ", "accounts": [ours, theirs]},
        {"id": "p5", "name": "Ghost", "accounts": [{"console": CONSOLE_ID, "uid": "short"}, {"uid": ANA}, "none"]},
    ]
    await _tell(hass, _table(people=people), f"{TREE}/playguard/people")
    assert _state(hass).state == "75"
    assert all(_entity(hass, CONSOLE_ID, person) is None for person in ("p3", "p4", "p5"))


async def test_a_console_not_counted(hass: HomeAssistant, mqtt_mock, state: dict) -> None:
    """A linked console Home Assistant does not have: its time is not in the total, and the sensor says so."""
    await _start(hass, _entry(), state)
    await _tell(hass, SHARED)
    await _tell(hass, _table(), f"{TREE}/playguard/people")
    assert _state(hass).state == STATE_UNKNOWN  # nothing told of anyone yet
    await _tell(hass, _log({ANA: 40}), f"{TREE}/playguard/activity")
    assert _state(hass).state == "40"
    assert _state(hass).attributes["not_counted"] == [OTHER]


async def test_a_person_taken_apart(hass: HomeAssistant, mqtt_mock, state: dict) -> None:
    await _pair(hass, state)
    await _tell(hass, _log({ANA: 40}), f"{TREE}/playguard/activity")
    await _tell(hass, _table(), f"{TREE}/playguard/people")
    registry = er.async_get(hass)
    entity_id = _entity(hass, CONSOLE_ID)
    await _tell(hass, _table(rev=2, people=[]), f"{TREE}/playguard/people")
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
    assert registry.async_get(entity_id).hidden_by is er.RegistryEntryHider.INTEGRATION
    await _tell(hass, _table(rev=3), f"{TREE}/playguard/people")
    assert hass.states.get(entity_id).state == "40"
    assert registry.async_get(entity_id).hidden_by is None
