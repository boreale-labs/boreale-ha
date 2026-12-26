"""Finding a console: MQTT discovery, by hand, reconfiguring, the options."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import json
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

from homeassistant import config_entries
from homeassistant.components import persistent_notification
from homeassistant.components.lovelace.const import LOVELACE_DATA, ConfigNotFound
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.service_info.mqtt import MqttServiceInfo
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_mqtt_message

from custom_components.boreale.config_flow import _broker
from custom_components.boreale.const import (
    CONF_CONSOLE_ID,
    CONF_FORMER_IDS,
    CONF_KEEP_VALUES,
    CONF_NOTIFY_REFUSED,
    CONF_PREFIX,
    CONF_TAKE_OVER,
    CONF_TREE,
    DOMAIN,
)

from .conftest import CONSOLE_ID, fixture, publish, start_by_id_flow, start_console_flow, typed_id


def _info(topic: str, payload: str) -> MqttServiceInfo:
    return MqttServiceInfo(
        topic=topic, payload=payload, qos=0, retain=True, subscribed_topic="playguard/+/state", timestamp=0
    )


async def _answered(hass: HomeAssistant, mqtt_mock, step: Awaitable, topic: str, payload: str) -> dict:
    """A flow step that waits for the console's state, the console publishing
    `payload` on `topic` once the step listens (after something that is not
    a state, which the step ignores)."""
    task = hass.async_create_task(step)
    for _ in range(100):
        if any(c.args[0] == topic for c in mqtt_mock.async_subscribe.call_args_list):
            break
        await asyncio.sleep(0)
    else:
        pytest.fail(f"nothing subscribed to {topic}")
    async_fire_mqtt_message(hass, topic, "not json")
    async_fire_mqtt_message(hass, topic, payload)
    return await task


@pytest.fixture
def no_wait():
    """No console answers: the flows give up at once."""
    with patch("custom_components.boreale.config_flow.STATE_TIMEOUT", 0.01):
        yield


@pytest.fixture(autouse=True)
def short_system():
    """The system document is retained: a console without one is not waited for."""
    with patch("custom_components.boreale.config_flow.SYSTEM_TIMEOUT", 0.05):
        yield


@pytest.fixture(autouse=True)
def short_scan():
    """Adding a console by hand listens for the consoles briefly."""
    with patch("custom_components.boreale.config_flow.SCAN_TIMEOUT", 0.01):
        yield


async def _scanned(hass: HomeAssistant, mqtt_mock, retained: list[tuple[str, str]]) -> dict:
    """Adding a console by hand, the broker handing these retained states over
    once the flow listens."""
    task = hass.async_create_task(start_console_flow(hass))
    with patch("custom_components.boreale.config_flow.SCAN_TIMEOUT", 0.5):
        for _ in range(100):
            subscribed = {c.args[0] for c in mqtt_mock.async_subscribe.call_args_list}
            if {"+/+/state", "+/+/+/state"} <= subscribed:
                break
            await asyncio.sleep(0.01)
        else:
            pytest.fail("the flow did not listen")
        for topic, payload in retained:
            async_fire_mqtt_message(hass, topic, payload, retain=True)
        return await task


def _choices(result: dict) -> list[tuple[str, str]]:
    [selector] = result["data_schema"].schema.values()
    return [(o["value"], o["label"]) for o in selector.config["options"]]


def _state_of(name: str | None, ts: int) -> str:
    doc = {**fixture("state.json"), "ts": ts}
    doc["console"] = {**doc["console"], "name": name} if name else {}
    return json.dumps(doc)


async def test_discovered(hass: HomeAssistant) -> None:
    info = _info(f"playguard/{CONSOLE_ID}/state", json.dumps(fixture("state.json")))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_MQTT}, data=info
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"
    assert result["description_placeholders"] == {"name": "Salon"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["description"] == "playguard"  # what comes next: the dashboard, an alert
    assert result["title"] == "Salon"
    assert result["data"] == {CONF_CONSOLE_ID: CONSOLE_ID, CONF_PREFIX: "playguard", CONF_TREE: 1}
    assert result["options"] == {CONF_TAKE_OVER: True}
    assert result["result"].unique_id == CONSOLE_ID
    assert (result["result"].version, result["result"].minor_version) == (1, 6)  # nothing to migrate

    # The retained state comes again at every start: already set up.
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_MQTT}, data=info
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.fixture
async def moved(hass: HomeAssistant, mqtt_mock, state: dict) -> MockConfigEntry:
    """A console set up under another prefix, its state (ts 1791000000) read there."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Salon",
        unique_id=CONSOLE_ID,
        data={CONF_CONSOLE_ID: CONSOLE_ID, CONF_PREFIX: "home/playguard"},
        options={CONF_TAKE_OVER: True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    async_fire_mqtt_message(hass, f"home/playguard/{CONSOLE_ID}/state", json.dumps(state))
    await hass.async_block_till_done()
    assert entry.runtime_data.state["ts"] == 1791000000
    return entry


async def _rediscovered(hass: HomeAssistant, ts: object) -> dict:
    """The console's state found under the default prefix, built at `ts`."""
    doc = {**fixture("state.json"), "ts": ts}
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_MQTT},
        data=_info(f"playguard/{CONSOLE_ID}/state", json.dumps(doc)),
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    return result


async def test_rediscovery_ignores_a_stale_state(hass: HomeAssistant, moved) -> None:
    """A state left retained under the console's former prefix (older, or no
    time at all) does not move the entry back."""
    console = moved.runtime_data
    for ts in (1790000000, 1791000000, None, True):
        await _rediscovered(hass, ts)
        assert moved.data[CONF_PREFIX] == "home/playguard", ts
    assert moved.runtime_data is console  # not reloaded


async def test_rediscovery_follows_a_newer_state(hass: HomeAssistant, moved) -> None:
    """The console moved back to the default prefix: the entry follows, and reloads."""
    console = moved.runtime_data
    await _rediscovered(hass, 1792000000)
    assert moved.data[CONF_PREFIX] == "playguard"
    assert moved.state is config_entries.ConfigEntryState.LOADED
    assert moved.runtime_data is not console and moved.runtime_data.base == f"playguard/{CONSOLE_ID}"


async def test_rediscovery_waits_for_a_loaded_entry(hass: HomeAssistant) -> None:
    """Not loaded yet: nothing to compare with; the console's next state will do."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=CONSOLE_ID, data={CONF_CONSOLE_ID: CONSOLE_ID, CONF_PREFIX: "home/playguard"}
    )
    entry.add_to_hass(hass)
    await _rediscovered(hass, 1792000000)
    assert entry.data[CONF_PREFIX] == "home/playguard"


async def test_rediscovery_under_the_same_prefix(hass: HomeAssistant, setup) -> None:
    console = setup.runtime_data
    await _rediscovered(hass, 1792000000)
    assert setup.data[CONF_PREFIX] == "playguard"
    assert setup.runtime_data is console


async def test_discovery_ignores_other_messages(hass: HomeAssistant) -> None:
    for topic, payload in (
        ("playguard/NOT-AN-ID/state", json.dumps(fixture("state.json"))),
        (f"playguard/{CONSOLE_ID}/state", ""),  # cleared
        (f"playguard/{CONSOLE_ID}/state", "not json"),
        (f"playguard/{CONSOLE_ID}/state", json.dumps({"a": 1})),  # no schema: not PlayGuard's
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_MQTT}, data=_info(topic, payload)
        )
        assert result["type"] is FlowResultType.ABORT, topic
        assert result["reason"] == "invalid_discovery_info"


async def test_found_on_the_broker(hass: HomeAssistant, mqtt_mock) -> None:
    """The consoles whose state is on the broker, under a prefix of one level
    or two, to pick from; what is not a console's state is left out."""
    result = await _scanned(
        hass,
        mqtt_mock,
        [
            (f"playguard/{CONSOLE_ID}/state", _state_of("Salon", 1791000000)),
            ("home/playguard/0badc0de/state", _state_of("Chambre", 1791000000)),
            ("old/0badc0de/state", _state_of("Chambre", 1780000000)),  # its former prefix: older
            ("playguard/0000abcd/state", _state_of(None, 1791000000)),  # no name
            ("zigbee2mqtt/bridge/state", json.dumps({"state": "online"})),
            ("playguard/deadbeef/state", "not json"),
        ],
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "console"
    assert _choices(result) == [
        ("0badc0de", "Chambre"),
        ("0000abcd", "Nintendo Switch"),
        (CONSOLE_ID, "Salon"),
        ("manual", "Another console, by its id"),
    ]
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"console": "0badc0de"})
    assert result["step_id"] == "confirm" and result["description_placeholders"] == {"name": "Chambre"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Chambre"
    assert result["data"] == {CONF_CONSOLE_ID: "0badc0de", CONF_PREFIX: "home/playguard", CONF_TREE: 1}
    assert result["result"].unique_id == "0badc0de"


async def test_found_then_by_its_id(hass: HomeAssistant, mqtt_mock) -> None:
    result = await _scanned(hass, mqtt_mock, [(f"playguard/{CONSOLE_ID}/state", _state_of("Salon", 1))])
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"console": "manual"})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "manual"


async def test_found_but_set_up_meanwhile(hass: HomeAssistant, mqtt_mock) -> None:
    result = await _scanned(hass, mqtt_mock, [(f"playguard/{CONSOLE_ID}/state", _state_of("Salon", 1))])
    MockConfigEntry(domain=DOMAIN, unique_id=CONSOLE_ID, data={CONF_CONSOLE_ID: CONSOLE_ID}).add_to_hass(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"console": CONSOLE_ID})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_found_already_set_up(hass: HomeAssistant, setup, mqtt_mock) -> None:
    """A console set up already is not offered: none left, the flow says so."""
    result = await _scanned(hass, mqtt_mock, [(f"playguard/{CONSOLE_ID}/state", _state_of("Salon", 1))])
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "not_found"


async def test_two_consoles_of_one_name_are_told_apart(hass: HomeAssistant, mqtt_mock) -> None:
    result = await _scanned(
        hass,
        mqtt_mock,
        [
            (f"playguard/{CONSOLE_ID}/state", _state_of("Salon", 1)),
            ("playguard/0badc0de/state", _state_of("Salon", 1)),
            ("playguard/0000abcd/state", _state_of("Chambre", 1)),
        ],
    )
    assert [label for _, label in _choices(result)[:-1]] == ["Chambre", "Salon (0badc0de)", f"Salon ({CONSOLE_ID})"]


async def test_search_again(hass: HomeAssistant, mqtt_mock) -> None:
    """The console is set right meanwhile: searching again finds it."""
    result = await start_console_flow(hass)
    found = {CONSOLE_ID: ("playguard", "Salon", 1, 1, True)}
    with patch("custom_components.boreale.config_flow._async_scan", return_value=found):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "console"})
    assert result["step_id"] == "console" and _choices(result)[0] == (CONSOLE_ID, "Salon")


@pytest.mark.parametrize(
    ("broker", "shown"),
    [
        ({"broker": "192.168.1.5", "port": 1883}, "192.168.1.5:1883"),
        ({"broker": "mqtt.example.org"}, "mqtt.example.org:1883"),
        # Only Home Assistant reaches these: the console is told its address.
        ({"broker": "core-mosquitto", "port": 1883}, "192.168.1.2:1883"),
        ({"broker": "a0d7b954-emqx", "port": 1884}, "192.168.1.2:1884"),
        ({"broker": "127.0.0.1", "port": 1883}, "192.168.1.2:1883"),
        # Websockets have a port of their own: the console's is not known.
        ({"broker": "localhost", "port": 9001, "transport": "websockets"}, "192.168.1.2"),
    ],
)
async def test_the_broker_to_type_on_the_console(hass: HomeAssistant, broker: dict, shown: str) -> None:
    # (An ignored discovery of the broker, before the entry in use, has no address.)
    MockConfigEntry(domain="mqtt", source=config_entries.SOURCE_IGNORE).add_to_hass(hass)
    MockConfigEntry(domain="mqtt", data=broker).add_to_hass(hass)
    hass.config.api = Mock(local_ip="192.168.1.2")
    assert _broker(hass) == shown


async def test_by_hand(hass: HomeAssistant, mqtt_mock, no_wait) -> None:
    result = await start_by_id_flow(hass)
    configure = hass.config_entries.flow.async_configure
    result = await configure(result["flow_id"], typed_id("nope"))
    assert result["errors"] == {CONF_CONSOLE_ID: "invalid_console_id"}
    [typed, _] = result["data_schema"].schema
    assert typed.description == {"suggested_value": "nope"}  # to correct, not to type again
    result = await configure(result["flow_id"], typed_id("A1B2C3D4", "bad/+/prefix"))
    assert result["errors"] == {"base": "invalid_prefix"}
    # Nothing from this console under that prefix.
    result = await configure(result["flow_id"], typed_id("A1B2C3D4", "elsewhere"))
    assert result["errors"] == {"base": "no_state"}
    # It answers under the right one.
    step = configure(result["flow_id"], typed_id(" A1B2C3D4 ", "home/playguard/"))
    topic = f"home/playguard/{CONSOLE_ID}/state"
    with patch("custom_components.boreale.config_flow.STATE_TIMEOUT", 5):
        result = await _answered(hass, mqtt_mock, step, topic, json.dumps(fixture("state.json")))
    assert result["step_id"] == "confirm" and result["description_placeholders"] == {"name": "Salon"}
    result = await configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Salon"  # the console's name
    assert result["data"] == {CONF_CONSOLE_ID: CONSOLE_ID, CONF_PREFIX: "home/playguard", CONF_TREE: 1}
    assert result["result"].unique_id == CONSOLE_ID


async def test_by_hand_while_discovered(hass: HomeAssistant, mqtt_mock) -> None:
    """The console waits in Discovered: adding it by hand still works, and it no longer waits."""
    info = _info(f"playguard/{CONSOLE_ID}/state", json.dumps(fixture("state.json")))
    discovered = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_MQTT}, data=info
    )
    assert discovered["step_id"] == "confirm"
    result = await start_by_id_flow(hass)
    topic = f"playguard/{CONSOLE_ID}/state"
    step = hass.config_entries.flow.async_configure(result["flow_id"], typed_id(CONSOLE_ID))
    result = await _answered(hass, mqtt_mock, step, topic, json.dumps(fixture("state.json")))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == CONSOLE_ID
    assert not hass.config_entries.flow.async_progress()


async def test_a_flow_left_open_does_not_hide_the_console(hass: HomeAssistant, mqtt_mock, no_wait) -> None:
    """Its id typed before the console was connected, then the page closed: it
    is discovered all the same."""
    result = await start_by_id_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], typed_id(CONSOLE_ID))
    assert result["errors"] == {"base": "no_state"}
    info = _info(f"playguard/{CONSOLE_ID}/state", json.dumps(fixture("state.json")))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_MQTT}, data=info
    )
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "confirm"


async def test_by_hand_already_configured(hass: HomeAssistant, setup) -> None:
    result = await start_by_id_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], typed_id(CONSOLE_ID))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_mqtt_not_set_up(hass: HomeAssistant) -> None:
    """MQTT is not set up: the flow says so, and leads there."""
    result = await start_console_flow(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "mqtt_missing"
    assert result["description_placeholders"]["mqtt_url"].endswith("/add?domain=mqtt")


async def test_with_a_broker_that_does_not_answer(hass: HomeAssistant, mqtt_mock) -> None:
    with patch("custom_components.boreale.config_flow.mqtt.is_connected", return_value=False):
        result = await start_console_flow(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "mqtt_not_ready"
    assert result["description_placeholders"]["mqtt_url"].endswith("/integration/mqtt")


async def _discover(hass: HomeAssistant, area: str | None = None, **console: str) -> tuple[dict, dict]:
    """The console discovered then added: its form, and what the flow ends with."""
    doc = fixture("state.json")
    doc["console"] = {**doc["console"], **console}
    form = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_MQTT},
        data=_info(f"playguard/{CONSOLE_ID}/state", json.dumps(doc)),
    )
    done = await hass.config_entries.flow.async_configure(form["flow_id"], {"area": area} if area else {})
    assert done["type"] is FlowResultType.CREATE_ENTRY
    return form, done


def _area_of(hass: HomeAssistant, entry: MockConfigEntry) -> str | None:
    return dr.async_get(hass).async_get_device_by_identifier((DOMAIN, CONSOLE_ID), entry.entry_id).area_id


async def test_the_area_chosen_is_the_devices(hass: HomeAssistant, mqtt_mock) -> None:
    area = ar.async_get(hass).async_create("Bibliothèque")
    form, done = await _discover(hass, area.id)
    [asked] = form["data_schema"].schema
    assert asked == "area" and asked.description == {"suggested_value": None}  # no area is called "Salon"
    assert _area_of(hass, done["result"]) == area.id


async def test_no_area_chosen(hass: HomeAssistant, mqtt_mock) -> None:
    _, done = await _discover(hass)
    assert _area_of(hass, done["result"]) is None


@pytest.mark.parametrize("names", [("Salon", set()), ("Séjour", {"Salon"})])
async def test_the_area_named_like_the_console_is_proposed(hass: HomeAssistant, mqtt_mock, names: tuple) -> None:
    area = ar.async_get(hass).async_create(names[0], aliases=names[1])
    form, _ = await _discover(hass)
    [asked] = form["data_schema"].schema
    assert asked.description == {"suggested_value": area.id}


async def test_next_steps_with_a_dashboard_already(hass: HomeAssistant, mqtt_mock) -> None:
    """The dashboard is offered until there is one; other dashboards do not count."""
    assert await async_setup_component(hass, "lovelace", {})
    dashboards = hass.data[LOVELACE_DATA].dashboards
    empty = Mock(async_load=AsyncMock(side_effect=ConfigNotFound))
    other = Mock(async_load=AsyncMock(return_value={"views": []}))
    ours = Mock(async_load=AsyncMock(return_value={"strategy": {"type": "custom:boreale"}}))
    dashboards.update({"empty": empty, "other": other})
    _, done = await _discover(hass)
    assert done["description"] == "playguard"
    links = done["description_placeholders"]
    assert 'target="_self"' in links["dashboards"]  # a full load, or Boréale is not in the list
    assert await hass.config_entries.async_remove(done["result"].entry_id)
    dashboards["ours"] = ours
    _, done = await _discover(hass)
    assert done["description"] == "playguard_on_dashboard"


async def test_reconfigure(hass: HomeAssistant, setup, mqtt_mock, no_wait) -> None:
    result = await setup.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PREFIX: "bad/+/prefix"})
    assert result["errors"] == {CONF_PREFIX: "invalid_prefix"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PREFIX: "elsewhere"})
    assert result["errors"] == {"base": "no_state"}
    step = hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PREFIX: " home/playguard/ "})
    topic = f"home/playguard/{CONSOLE_ID}/state"
    with patch("custom_components.boreale.config_flow.STATE_TIMEOUT", 5):
        result = await _answered(hass, mqtt_mock, step, topic, json.dumps(fixture("state.json")))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert setup.data == {CONF_CONSOLE_ID: CONSOLE_ID, CONF_PREFIX: "home/playguard", CONF_TREE: 1}
    assert setup.options == {CONF_TAKE_OVER: True}

    # Reloaded: the console is heard under the new prefix only.
    async_fire_mqtt_message(hass, f"home/playguard/{CONSOLE_ID}/availability", "online")
    async_fire_mqtt_message(hass, f"playguard/{CONSOLE_ID}/availability", "offline")
    await hass.async_block_till_done()
    online = er.async_get(hass).async_get_entity_id("binary_sensor", DOMAIN, f"{CONSOLE_ID}_online")
    assert hass.states.get(online).state == STATE_ON


async def test_reconfigure_without_mqtt(hass: HomeAssistant, entry) -> None:
    entry.add_to_hass(hass)
    # Set up first (it retries, MQTT being absent): Home Assistant dev refuses to reconfigure an
    # entry that never went through its migration step.
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "mqtt_missing"


async def test_options(hass: HomeAssistant, setup) -> None:
    result = await hass.config_entries.options.async_init(setup.entry_id)
    assert result["type"] is FlowResultType.MENU and result["menu_options"] == ["alerts", "settings"]
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "settings"})
    assert result["step_id"] == "settings"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_TAKE_OVER: False, CONF_KEEP_VALUES: False, CONF_NOTIFY_REFUSED: False},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert setup.options == {
        CONF_TAKE_OVER: False,
        CONF_KEEP_VALUES: False,
        CONF_NOTIFY_REFUSED: False,
    }


async def test_discovered_without_playguard(hass: HomeAssistant, mqtt_mock) -> None:
    """A console that runs without PlayGuard's module says nothing on `state`:
    its system document is enough, and its nickname names it."""
    info = _info(f"boreale/{CONSOLE_ID}/system", json.dumps(fixture("system.json")))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_MQTT}, data=info
    )
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "confirm"
    assert result["description_placeholders"] == {"name": "Switch de Léa"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY and result["title"] == "Switch de Léa"
    assert result["data"] == {CONF_CONSOLE_ID: CONSOLE_ID, CONF_PREFIX: "boreale", CONF_TREE: 2}
    assert result["description"] == "ready"  # no time limit there: no alert to offer

    # Not a document of ours, or a topic that is not a console's: ignored.
    for topic, payload in (
        (f"boreale/{CONSOLE_ID}/system", "not json"),
        (f"boreale/{CONSOLE_ID}/system", json.dumps({"no": "schema"})),
        ("boreale/nope/system", json.dumps(fixture("system.json"))),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_MQTT}, data=_info(topic, payload)
        )
        assert result["type"] is FlowResultType.ABORT and result["reason"] == "invalid_discovery_info"


async def test_scan_lists_a_console_without_playguard(hass: HomeAssistant, mqtt_mock) -> None:
    """Listed by its system document, under its nickname; a state, once seen,
    names it (PlayGuard's name for it) and is not replaced by a system document."""
    other = "b2c3d4e5"
    result = await _scanned(
        hass,
        mqtt_mock,
        [
            (f"boreale/{CONSOLE_ID}/system", json.dumps(fixture("system.json"))),
            (f"boreale/{other}/system", json.dumps(fixture("system.json"))),
            (f"boreale/{other}/playguard/state", _state_of("Chambre", 1790000000)),
            (f"boreale/{other}/system", json.dumps(fixture("system.json"))),
        ],
    )
    labels = dict(_choices(result))
    assert CONSOLE_ID in labels and other in labels
    assert "Switch de Léa" in labels[CONSOLE_ID] and "Chambre" in labels[other]


def test_a_discovered_state_over_the_cap_or_too_deep_is_not_read() -> None:
    from custom_components.boreale.config_flow import _state
    from custom_components.boreale.coordinator import MAX_DEPTH, MAX_DOCUMENT

    assert _state(json.dumps({"schema": 1})) == {"schema": 1}
    assert _state(json.dumps({"schema": 1, "pad": "x" * MAX_DOCUMENT})) is None
    deep: dict = {"schema": 1}
    for _ in range(MAX_DEPTH + 1):
        deep = {"schema": 1, "in": deep}
    assert _state(json.dumps(deep)) is None


NEW_ID = "e5f6a7b8"


async def _discover_new(hass: HomeAssistant) -> dict:
    doc = {**fixture("state.json"), "console": {**fixture("state.json")["console"], "id": NEW_ID}}
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_MQTT},
        data=_info(f"playguard/{NEW_ID}/state", json.dumps(doc)),
    )


async def test_new_id_of_a_known_console_asks(hass: HomeAssistant, setup) -> None:
    result = await _discover_new(hass)
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "same_console"
    assert result["menu_options"] == ["confirm", "merge"]
    # As a new console, it is added next to the first one.
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "confirm"})
    assert result["step_id"] == "confirm"


async def test_merge_moves_the_entities_and_the_device(hass: HomeAssistant, setup) -> None:
    registry = er.async_get(hass)
    old = registry.async_get_entity_id("sensor", DOMAIN, f"{CONSOLE_ID}_console_name") or next(
        r.entity_id for r in er.async_entries_for_config_entry(registry, setup.entry_id)
    )
    unique = registry.async_get(old).unique_id
    count = len(er.async_entries_for_config_entry(registry, setup.entry_id))
    publish(hass, "event", {"schema": 1, "event_type": "command_rejected", "entity": "limit_mon", "reason": "busy"})
    publish(hass, "availability", "offline")  # its console no longer speaks under the former id
    await hass.async_block_till_done(wait_background_tasks=True)
    told = persistent_notification._async_get_or_create_notifications(hass)
    assert f"{DOMAIN}_{CONSOLE_ID}_refused" in told

    result = await _discover_new(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "merge"})
    assert result["step_id"] == "merge"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"merge": setup.entry_id})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "merged"
    await hass.async_block_till_done()

    assert not told  # an order refused under the former id: nothing would take it away later
    assert setup.unique_id == NEW_ID
    assert setup.data[CONF_CONSOLE_ID] == NEW_ID
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
    assert registry.async_get(old).unique_id == unique.replace(CONSOLE_ID, NEW_ID, 1)  # same entity id, new unique id
    assert len(er.async_entries_for_config_entry(registry, setup.entry_id)) == count
    assert not [
        r for r in er.async_entries_for_config_entry(registry, setup.entry_id) if r.unique_id.startswith(CONSOLE_ID)
    ]
    devices = dr.async_get(hass)
    assert devices.async_get_device_by_identifier((DOMAIN, NEW_ID), setup.entry_id) is not None
    assert devices.async_get_device_by_identifier((DOMAIN, CONSOLE_ID), setup.entry_id) is None


def _system_with(identity: dict | None) -> dict:
    doc = {**fixture("system.json")}
    if identity is not None:
        doc["identity"] = identity
    return doc


async def _discover_system(hass: HomeAssistant, identity: dict | None) -> dict:
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_MQTT},
        data=_info(f"boreale/{NEW_ID}/system", json.dumps(_system_with(identity))),
    )


FORMER = {"id_source": "nand", "former_id": CONSOLE_ID}


async def test_former_id_of_a_console_that_is_gone_merges_by_itself(hass: HomeAssistant, setup) -> None:
    registry = er.async_get(hass)
    count = len(er.async_entries_for_config_entry(registry, setup.entry_id))
    publish(hass, "availability", "offline")
    await hass.async_block_till_done()

    result = await _discover_system(hass, FORMER)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "merged"
    await hass.async_block_till_done()

    assert setup.unique_id == NEW_ID
    assert setup.data[CONF_CONSOLE_ID] == NEW_ID
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
    assert len(er.async_entries_for_config_entry(registry, setup.entry_id)) == count
    assert not [
        r for r in er.async_entries_for_config_entry(registry, setup.entry_id) if r.unique_id.startswith(CONSOLE_ID)
    ]


async def test_former_id_of_a_console_still_online_asks(hass: HomeAssistant, setup) -> None:
    """An SD card copied to a second console reads the first one's id as its former id."""
    result = await _discover_system(hass, FORMER)
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "same_console"
    assert setup.unique_id == CONSOLE_ID


@pytest.mark.parametrize(
    "identity",
    [
        None,
        {"id_source": "stored", "former_id": CONSOLE_ID},
        {"id_source": "nand", "former_id": "not an id"},
        {"id_source": "nand", "former_id": "00000000"},  # no entry has it
        {"id_source": "nand", "former_id": NEW_ID},
    ],
)
async def test_without_a_matching_former_id_it_asks(hass: HomeAssistant, setup, identity: dict | None) -> None:
    publish(hass, "availability", "offline")
    await hass.async_block_till_done()
    result = await _discover_system(hass, identity)
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "same_console"
    assert setup.unique_id == CONSOLE_ID


async def test_former_id_is_read_from_the_system_document_of_a_state_discovery(
    hass: HomeAssistant, mqtt_mock, setup
) -> None:
    publish(hass, "availability", "offline")
    await hass.async_block_till_done()
    topic = f"boreale/{NEW_ID}/system"
    doc = {**fixture("state.json"), "console": {**fixture("state.json")["console"], "id": NEW_ID}}
    with patch("custom_components.boreale.config_flow.SYSTEM_TIMEOUT", 5.0):
        task = hass.async_create_task(
            hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": config_entries.SOURCE_MQTT},
                data=_info(f"boreale/{NEW_ID}/playguard/state", json.dumps(doc)),
            )
        )
        for _ in range(100):
            if any(c.args[0] == topic for c in mqtt_mock.async_subscribe.call_args_list):
                break
            await asyncio.sleep(0)
        else:
            pytest.fail(f"nothing subscribed to {topic}")
        async_fire_mqtt_message(hass, topic, json.dumps(_system_with(FORMER)))
        result = await task
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "merged"
    await hass.async_block_till_done()
    assert setup.unique_id == NEW_ID


async def _discover_left_behind(hass: HomeAssistant, mqtt_mock, availability: str | None) -> dict:
    """The state left on the broker under the id a console had before."""
    topic = f"boreale/{OLD_ID}/availability"
    before = len(mqtt_mock.async_subscribe.call_args_list)
    with patch("custom_components.boreale.config_flow.SYSTEM_TIMEOUT", 5.0 if availability else 0.01):
        task = hass.async_create_task(
            hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": config_entries.SOURCE_MQTT},
                data=_info(f"boreale/{OLD_ID}/system", json.dumps(_system_with(None))),
            )
        )
        if availability:
            for _ in range(100):
                if any(c.args[0] == topic for c in mqtt_mock.async_subscribe.call_args_list[before:]):
                    break
                await asyncio.sleep(0.01)
            else:
                pytest.fail(f"nothing subscribed to {topic}")
            async_fire_mqtt_message(hass, topic, availability)
        return await task


OLD_ID = "0badc0de"


@pytest.fixture
async def renamed(hass: HomeAssistant, mqtt_mock) -> MockConfigEntry:
    """A console set up on Boréale's tree whose id was OLD_ID before."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Salon",
        unique_id=CONSOLE_ID,
        data={CONF_CONSOLE_ID: CONSOLE_ID, CONF_PREFIX: "boreale", CONF_TREE: 2},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    system = _system_with({"id_source": "nand", "former_id": OLD_ID})
    async_fire_mqtt_message(hass, f"boreale/{CONSOLE_ID}/system", json.dumps(system))
    await hass.async_block_till_done()
    return entry


@pytest.mark.parametrize("availability", ["offline", None])
async def test_what_a_former_id_left_is_not_a_second_console(
    hass: HomeAssistant, mqtt_mock, renamed, availability: str | None
) -> None:
    result = await _discover_left_behind(hass, mqtt_mock, availability)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert renamed.unique_id == CONSOLE_ID


async def test_a_former_id_still_online_asks(hass: HomeAssistant, mqtt_mock, renamed) -> None:
    """An SD card copied to another console: the user says which one it is."""
    result = await _discover_left_behind(hass, mqtt_mock, "online")
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "same_console"
    assert renamed.unique_id == CONSOLE_ID


async def test_a_former_id_is_read_on_the_broker_before_the_entry_loads(hass: HomeAssistant, mqtt_mock) -> None:
    """At a start of Home Assistant the leftovers may be found first."""
    MockConfigEntry(
        domain=DOMAIN,
        title="Salon",
        unique_id=CONSOLE_ID,
        data={CONF_CONSOLE_ID: CONSOLE_ID, CONF_PREFIX: "boreale", CONF_TREE: 2},
    ).add_to_hass(hass)
    with patch(
        "custom_components.boreale.config_flow._async_wait_for_system",
        return_value=_system_with({"id_source": "nand", "former_id": OLD_ID}),
    ) as read:
        result = await _discover_left_behind(hass, mqtt_mock, "offline")
    read.assert_awaited_once_with(hass, "boreale", CONSOLE_ID)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


# A console that changed ids: what it left on the broker under the former ones is never proposed again.

EARLIER, LATER = 1_797_373_422, 1_798_100_000  # when the former id last spoke, and the new one


async def _discover_id(hass: HomeAssistant, console_id: str, ts: int, on_broker: dict[str, str] | None = None) -> dict:
    """The system document of `console_id` is found; `on_broker` is what the other topics hold."""

    async def _retained(_hass: HomeAssistant, topic: str, read: Callable) -> Any:
        payload = (on_broker or {}).get(topic)
        return None if payload is None else read(payload)

    with patch("custom_components.boreale.config_flow._async_wait_for_retained", _retained):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_MQTT},
            data=_info(f"boreale/{console_id}/system", json.dumps({**_system_with(None), "ts": ts})),
        )
        await hass.async_block_till_done()
        return result


async def _on_tree_2(hass: HomeAssistant, console_id: str, availability: str, ts: int) -> MockConfigEntry:
    """A console set up on Boréale's tree, its documents read."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Salon",
        unique_id=console_id,
        data={CONF_CONSOLE_ID: console_id, CONF_PREFIX: "boreale", CONF_TREE: 2},
        minor_version=5,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    async_fire_mqtt_message(hass, f"boreale/{console_id}/availability", availability)
    async_fire_mqtt_message(hass, f"boreale/{console_id}/system", json.dumps({**_system_with(None), "ts": ts}))
    await hass.async_block_till_done()
    return entry


async def _it_is_the_same(hass: HomeAssistant, result: dict, entry: MockConfigEntry, online: str | None) -> dict:
    """The user answers "a console I already have"; `online` is the discovered id's availability."""
    configure = hass.config_entries.flow.async_configure
    result = await configure(result["flow_id"], {"next_step_id": "merge"})
    with patch("custom_components.boreale.config_flow._async_is_online", return_value=online == "online"):
        result = await configure(result["flow_id"], {"merge": entry.entry_id})
        await hass.async_block_till_done()
    return result


async def test_a_left_id_said_to_be_the_same_console_is_not_proposed_again(hass: HomeAssistant, mqtt_mock) -> None:
    """The console speaks under its id; what an earlier id left is proposed once,
    and the entry does not leave the living id for the dead one."""
    entry = await _on_tree_2(hass, CONSOLE_ID, "online", LATER)
    result = await _discover_id(hass, OLD_ID, EARLIER)
    assert result["step_id"] == "same_console"
    result = await _it_is_the_same(hass, result, entry, "offline")
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "already_configured")
    assert entry.unique_id == entry.data[CONF_CONSOLE_ID] == CONSOLE_ID

    result = await _discover_id(hass, OLD_ID, EARLIER)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "already_configured")
    assert entry.unique_id == CONSOLE_ID


async def test_the_id_left_by_a_merge_is_not_proposed_again(hass: HomeAssistant, mqtt_mock) -> None:
    entry = await _on_tree_2(hass, OLD_ID, "offline", EARLIER)
    result = await _discover_id(hass, CONSOLE_ID, LATER)
    result = await _it_is_the_same(hass, result, entry, "online")
    assert result["reason"] == "merged" and entry.unique_id == CONSOLE_ID

    result = await _discover_id(hass, OLD_ID, EARLIER)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "already_configured")
    assert entry.unique_id == CONSOLE_ID


@pytest.fixture
async def misled(hass: HomeAssistant, mqtt_mock) -> MockConfigEntry:
    """An entry of an earlier version, moved from the console's living id
    (CONSOLE_ID) to what it left under OLD_ID: only the entity registry
    remembers the id before."""
    entry = await _on_tree_2(hass, CONSOLE_ID, "offline", LATER)
    await hass.config_entries.async_unload(entry.entry_id)
    registry = er.async_get(hass)
    for reg in er.async_entries_for_config_entry(registry, entry.entry_id):
        registry.async_update_entity(reg.entity_id, new_unique_id=reg.unique_id.replace(CONSOLE_ID, OLD_ID, 1))
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    dr.async_get(hass).async_update_device(device.id, new_identifiers={(DOMAIN, OLD_ID)})
    data = {CONF_CONSOLE_ID: OLD_ID, CONF_PREFIX: "boreale", CONF_TREE: 2}
    hass.config_entries.async_update_entry(entry, unique_id=OLD_ID, data=data, minor_version=5)
    return entry


@pytest.mark.parametrize("loaded", [True, False])
@pytest.mark.parametrize("availability", ["online", "offline"])
async def test_a_misled_entry_goes_back_to_its_console(
    hass: HomeAssistant, misled, availability: str, loaded: bool
) -> None:
    """Without asking, whether or not the console is awake, and before the
    entry loads too (Home Assistant starts); then nothing is proposed."""
    left = json.dumps({**_system_with(None), "ts": EARLIER})
    if loaded:
        assert await hass.config_entries.async_setup(misled.entry_id)
        await hass.async_block_till_done()
        async_fire_mqtt_message(hass, f"boreale/{OLD_ID}/availability", "offline")
        async_fire_mqtt_message(hass, f"boreale/{OLD_ID}/system", left)
        await hass.async_block_till_done()
    broker = {f"boreale/{CONSOLE_ID}/availability": availability, f"boreale/{OLD_ID}/system": left}
    result = await _discover_id(hass, CONSOLE_ID, LATER, broker)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "merged")
    assert misled.unique_id == misled.data[CONF_CONSOLE_ID] == CONSOLE_ID
    registry = er.async_get(hass)
    assert not [r for r in registry.entities.values() if r.unique_id.startswith(OLD_ID)]

    result = await _discover_id(hass, OLD_ID, EARLIER)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "already_configured")
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_a_former_id_online_next_to_its_console_asks(hass: HomeAssistant, mqtt_mock) -> None:
    """Both speak: there are two consoles (an SD card copied over). Added as a
    new one, it is no longer an id of the first."""
    entry = await _on_tree_2(hass, CONSOLE_ID, "online", LATER)
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_FORMER_IDS: [OLD_ID]})
    result = await _discover_id(hass, OLD_ID, LATER, {f"boreale/{OLD_ID}/availability": "online"})
    assert result["step_id"] == "same_console"
    configure = hass.config_entries.flow.async_configure
    result = await configure(result["flow_id"], {"next_step_id": "confirm"})
    result = await configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.data[CONF_FORMER_IDS] == []
    assert {e.unique_id for e in hass.config_entries.async_entries(DOMAIN)} == {CONSOLE_ID, OLD_ID}


async def test_a_former_id_is_not_listed(hass: HomeAssistant, mqtt_mock) -> None:
    entry = await _on_tree_2(hass, CONSOLE_ID, "offline", LATER)
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_FORMER_IDS: [OLD_ID]})
    found = {OLD_ID: ("boreale", "Salon", EARLIER, 2, True), NEW_ID: ("boreale", "Chambre", LATER, 2, True)}
    with patch("custom_components.boreale.config_flow._async_scan", return_value=found):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "console"})
    [selector] = result["data_schema"].schema.values()
    assert [o["value"] for o in selector.config["options"]] == [NEW_ID, "manual"]


async def test_the_former_ids_are_read_once_from_the_registry(hass: HomeAssistant, misled) -> None:
    assert await hass.config_entries.async_setup(misled.entry_id)
    await hass.async_block_till_done()
    assert misled.minor_version == 6
    assert misled.data[CONF_FORMER_IDS] == [CONSOLE_ID]
