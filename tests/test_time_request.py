"""A child asks for more time: the request's sensor, its event and trigger, and the answer's action."""

from __future__ import annotations

import json
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_mqtt_message
import voluptuous as vol

from custom_components.boreale.const import CONF_CONSOLE_ID, CONF_PREFIX, CONF_TAKE_OVER, CONF_TREE, DOMAIN

from .conftest import CONSOLE_ID, stamped

TREE = f"boreale/{CONSOLE_ID}"
REQUEST = {
    "schema": 1,
    "source": "agent",
    "id": "1a2b3c4d",
    "ts": 1798000000,
    "expires_ts": 1798001800,
    "minutes": 30,
    "status": "pending",
    "granted_min": 0,
}


def _say(hass: HomeAssistant, sub: str, doc: Any) -> None:
    async_fire_mqtt_message(hass, f"{TREE}/{sub}", doc if isinstance(doc, str) else json.dumps(doc))


@pytest.fixture
async def console(hass: HomeAssistant, mqtt_mock, state: dict) -> MockConfigEntry:
    """A console on Boréale's tree, where the request is published."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Salon",
        unique_id=CONSOLE_ID,
        data={CONF_CONSOLE_ID: CONSOLE_ID, CONF_PREFIX: "boreale", CONF_TREE: 2},
        options={CONF_TAKE_OVER: True},
        minor_version=6,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    _say(hass, "availability", "online")
    _say(hass, "playguard/state", state)
    await hass.async_block_till_done()
    # An answer waits for the console's: offline, the action returns once sent.
    _say(hass, "availability", "offline")
    await hass.async_block_till_done()
    return entry


def _sensor(hass: HomeAssistant):
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{CONSOLE_ID}_time_request")
    return hass.states.get(entity_id) if entity_id else None


def _device(hass: HomeAssistant) -> str:
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, CONSOLE_ID), entry.entry_id)
    assert device
    return device.id


def _answers(mqtt_mock) -> list[str]:
    topic = f"{TREE}/playguard/time_request_answer/set"
    return [c.args[1] for c in mqtt_mock.async_publish.call_args_list if c.args[0] == topic]


async def _answer(hass: HomeAssistant, **data: Any) -> None:
    await hass.services.async_call(DOMAIN, "answer_time_request", {"device_id": _device(hass), **data}, blocking=True)


async def test_sensor_created_at_the_first_request(hass: HomeAssistant, console) -> None:
    assert _sensor(hass) is None
    _say(hass, "playguard/time_request", REQUEST)
    await hass.async_block_till_done()
    state = _sensor(hass)
    assert state.state == "pending"
    assert state.attributes["request_id"] == "1a2b3c4d" and state.attributes["minutes"] == 30
    _say(hass, "playguard/time_request", {**REQUEST, "status": "granted", "granted_min": 15})
    await hass.async_block_till_done()
    assert _sensor(hass).state == "granted" and _sensor(hass).attributes["granted_minutes"] == 15
    # Requests turned off: the document goes.
    _say(hass, "playguard/time_request", "")
    await hass.async_block_till_done()
    assert _sensor(hass).state == "unknown"
    # A registered sensor is there again at once after a reload.
    assert await hass.config_entries.async_reload(console.entry_id)
    await hass.async_block_till_done()
    assert _sensor(hass) is not None


async def test_a_newer_schema_is_left_alone(hass: HomeAssistant, console) -> None:
    _say(hass, "playguard/time_request", {**REQUEST, "schema": 2})
    await hass.async_block_till_done()
    assert _sensor(hass) is None


async def test_answer_the_waiting_request(hass: HomeAssistant, console, mqtt_mock) -> None:
    _say(hass, "playguard/time_request", REQUEST)
    await hass.async_block_till_done()
    await _answer(hass, minutes=15)
    await _answer(hass, minutes=0, request_id="9f9f9f9f")
    assert _answers(mqtt_mock) == [stamped("1a2b3c4d:15"), stamped("9f9f9f9f:0")]


@pytest.mark.parametrize("doc", [None, {**REQUEST, "status": "declined"}, {**REQUEST, "id": "a:5"}])
async def test_nothing_waits(hass: HomeAssistant, console, mqtt_mock, doc) -> None:
    if doc:
        _say(hass, "playguard/time_request", doc)
        await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError) as err:
        await _answer(hass, minutes=15)
    assert err.value.translation_key == "no_waiting_request"
    assert _answers(mqtt_mock) == []


@pytest.mark.parametrize("data", [{"minutes": 3}, {"minutes": 181}, {"minutes": 15, "request_id": "a:30"}])
async def test_bounds(hass: HomeAssistant, console, mqtt_mock, data) -> None:
    with pytest.raises(vol.Invalid):
        await _answer(hass, **data)
    assert _answers(mqtt_mock) == []


async def test_event(hass: HomeAssistant, console) -> None:
    """The event says the request and the minutes, on its entity and on the bus."""
    told: list[dict[str, Any]] = []
    hass.bus.async_listen("playguard_event", lambda event: told.append(dict(event.data)))
    event = {"schema": 1, "source": "agent", "ts": 1798000000, "event_type": "time_requested"}
    _say(hass, "playguard/event", {**event, "payload": "1a2b3c4d:30"})
    await hass.async_block_till_done()
    entity_id = er.async_get(hass).async_get_entity_id("event", DOMAIN, f"{CONSOLE_ID}_events")
    attributes = hass.states.get(entity_id).attributes
    assert attributes["request_id"] == "1a2b3c4d" and attributes["minutes"] == 30
    assert told[-1]["request_id"] == "1a2b3c4d" and told[-1]["minutes"] == 30
    # A payload of another shape is still told, without them.
    _say(hass, "playguard/event", {**event, "ts": 1798000001, "payload": "odd"})
    await hass.async_block_till_done()
    assert told[-1]["request_id"] is None and told[-1]["minutes"] is None
