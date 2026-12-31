"""Pulka's module: its entities once the console announces it, its state
and the pause button, what happens when it leaves and comes back."""

from __future__ import annotations

import json
from unittest.mock import patch

from homeassistant.components import automation
from homeassistant.components.button import SERVICE_PRESS
from homeassistant.components.diagnostics import REDACTED
from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er, intent
from homeassistant.helpers.llm import LLM_API_ASSIST, LLMContext
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_mqtt_message,
    async_mock_service,
)
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.boreale import llm, logbook
from custom_components.boreale.const import (
    CONF_CONSOLE_ID,
    CONF_KEEP_VALUES,
    CONF_PREFIX,
    CONF_TAKE_OVER,
    CONF_TREE,
    DOMAIN,
    EVENT_PULKA,
)
from custom_components.boreale.intent import INTENT_DOWNLOADS

from .conftest import CONSOLE_ID, fixture

TREE = f"boreale/{CONSOLE_ID}"
SHELF = f"{TREE}/pulka"
FORMER = f"{TREE}/playshelf"  # the module's name before the app was renamed
KEYS = {
    Platform.SENSOR: (
        "shelf_pending",
        "shelf_progress",
        "shelf_current",
        "shelf_paused",
        "shelf_last_installed",
        "shelf_free",
    ),
    Platform.BINARY_SENSOR: ("shelf_downloading", "shelf_failed"),
    Platform.BUTTON: ("shelf_pause",),
    Platform.EVENT: ("shelf_events",),
    Platform.UPDATE: ("shelf_update",),
}
STATE = {
    "schema": 1,
    "version": "1.2.0+abc1234",
    "downloads": {"pending": 3, "running": 1, "paused": 0, "failed": 0, "progress": 42},
    "last_installed": "Pixel Cats",
    "storage": {"free": 5368709120},
}


@pytest.fixture
def tree_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Salon",
        unique_id=CONSOLE_ID,
        data={CONF_CONSOLE_ID: CONSOLE_ID, CONF_PREFIX: "boreale", CONF_TREE: 2},
        options={CONF_TAKE_OVER: True},
        minor_version=3,
    )


def _capabilities(*modules: str) -> str:
    known = {
        "playguard": {"schema": 1, "version": "1.4.0"},
        "pulka": {"version": "1.2.0"},
        "playshelf": {"version": "0.0.0"},
    }
    return json.dumps({"schema": 1, "platform": "switch", "modules": {m: known[m] for m in modules}})


def _id(hass: HomeAssistant, platform: Platform, key: str) -> str | None:
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{CONSOLE_ID}_{key}")


async def _start(hass: HomeAssistant, entry: MockConfigEntry, state: dict) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    async_fire_mqtt_message(hass, f"{TREE}/playguard/state", json.dumps(state), retain=True)
    async_fire_mqtt_message(hass, f"{TREE}/availability", "online", retain=True)
    await hass.async_block_till_done()


async def test_nothing_until_announced(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    await _start(hass, tree_entry, state)
    subscribed = {c.args[0] for c in mqtt_mock.async_subscribe.call_args_list}
    assert f"{SHELF}/state" in subscribed
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard"), retain=True)
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(STATE), retain=True)
    await hass.async_block_till_done()
    assert not tree_entry.runtime_data.has_pulka
    assert all(_id(hass, p, k) is None for p, keys in KEYS.items() for k in keys)


async def test_entities_and_values(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    await _start(hass, tree_entry, state)
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(STATE), retain=True)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"), retain=True)
    await hass.async_block_till_done()
    console = tree_entry.runtime_data
    assert console.has_pulka and console.pulka["version"] == "1.2.0+abc1234"

    def value(platform: Platform, key: str) -> str:
        entity_id = _id(hass, platform, key)
        assert entity_id, key
        return hass.states.get(entity_id).state

    assert value(Platform.SENSOR, "shelf_pending") == "3"
    assert value(Platform.SENSOR, "shelf_progress") == "42"
    assert value(Platform.SENSOR, "shelf_last_installed") == "Pixel Cats"
    assert value(Platform.BINARY_SENSOR, "shelf_downloading") == STATE_ON
    assert value(Platform.BINARY_SENSOR, "shelf_failed") == "off"

    # Nothing runs and nothing was installed: no progress, no last game; a failure turns the problem on.
    quiet = {**STATE, "downloads": {"pending": 0, "running": 0, "paused": 0, "failed": 2, "progress": None}}
    quiet["last_installed"] = None
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(quiet))
    await hass.async_block_till_done()
    assert value(Platform.SENSOR, "shelf_progress") == STATE_UNKNOWN
    assert value(Platform.SENSOR, "shelf_last_installed") == STATE_UNKNOWN
    assert value(Platform.BINARY_SENSOR, "shelf_downloading") == "off"
    assert value(Platform.BINARY_SENSOR, "shelf_failed") == STATE_ON

    # A key it does not know is skipped; a document of a newer schema is not read (the last one stays).
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps({**STATE, "something_new": [1]}))
    await hass.async_block_till_done()
    assert value(Platform.SENSOR, "shelf_pending") == "3"
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps({**quiet, "schema": 99}))
    await hass.async_block_till_done()
    assert value(Platform.SENSOR, "shelf_pending") == "3"
    # Nothing like a number where one is expected: unknown, not an error.
    async_fire_mqtt_message(
        hass, f"{SHELF}/state", json.dumps({**STATE, "downloads": {"pending": "x", "failed": True}})
    )
    await hass.async_block_till_done()
    assert value(Platform.SENSOR, "shelf_pending") == STATE_UNKNOWN
    assert value(Platform.BINARY_SENSOR, "shelf_failed") == STATE_UNKNOWN


async def test_pause_button(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    await _start(hass, tree_entry, state)
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(STATE), retain=True)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"), retain=True)
    await hass.async_block_till_done()
    mqtt_mock.async_publish.reset_mock()
    await hass.services.async_call(
        "button", SERVICE_PRESS, {ATTR_ENTITY_ID: _id(hass, Platform.BUTTON, "shelf_pause")}, blocking=True
    )
    # Not retained: pressed while Pulka is closed it does nothing, it does not pause a later session.
    assert [c.args for c in mqtt_mock.async_publish.call_args_list] == [
        (f"{SHELF}/pause_downloads/set", "PRESS", 1, False)
    ]


async def test_resume_button(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """Only with a Pulka that takes the order: its state lists it."""
    await _start(hass, tree_entry, state)
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(STATE), retain=True)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"), retain=True)
    await hass.async_block_till_done()
    pause = _id(hass, Platform.BUTTON, "shelf_pause")
    assert _id(hass, Platform.BUTTON, "shelf_resume") is None
    assert hass.states.get(pause).state != STATE_UNAVAILABLE

    # Updated: it takes both.
    newer = {**STATE, "orders": ["pause_downloads", "resume_downloads"]}
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(newer))
    await hass.async_block_till_done()
    resume = _id(hass, Platform.BUTTON, "shelf_resume")
    assert hass.states.get(resume).state != STATE_UNAVAILABLE
    mqtt_mock.async_publish.reset_mock()
    await hass.services.async_call("button", SERVICE_PRESS, {ATTR_ENTITY_ID: resume}, blocking=True)
    assert [c.args for c in mqtt_mock.async_publish.call_args_list] == [
        (f"{SHELF}/resume_downloads/set", "PRESS", 1, False)
    ]

    # The older one put back: the button stays, unavailable.
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(STATE))
    await hass.async_block_till_done()
    assert hass.states.get(resume).state == STATE_UNAVAILABLE
    assert hass.states.get(pause).state != STATE_UNAVAILABLE


async def _announced(hass: HomeAssistant, entry: MockConfigEntry, state: dict) -> str:
    """Pulka announced, its state read: the id of its events entity."""
    await _start(hass, entry, state)
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(STATE), retain=True)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"), retain=True)
    await hass.async_block_till_done()
    entity_id = _id(hass, Platform.EVENT, "shelf_events")
    assert entity_id
    return entity_id


def _event(hass: HomeAssistant, entity_id: str) -> tuple[str, dict]:
    state = hass.states.get(entity_id)
    return state.attributes["event_type"], dict(state.attributes)


async def test_events(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """A download finished or failed, the queue emptied: one event each, with the game's title."""
    entity_id = await _announced(hass, tree_entry, state)
    assert hass.states.get(entity_id).state == STATE_UNKNOWN  # nothing happened yet

    async_fire_mqtt_message(
        hass,
        f"{SHELF}/event",
        json.dumps({"schema": 1, "ts": 10, "event_type": "download_finished", "title": "Pixel Cats", "pending": 2}),
    )
    await hass.async_block_till_done()
    kind, attributes = _event(hass, entity_id)
    assert kind == "download_finished"
    assert (attributes["title"], attributes["pending"], attributes["reason"], attributes["ts"]) == (
        "Pixel Cats",
        2,
        None,
        10,
    )

    async_fire_mqtt_message(
        hass,
        f"{SHELF}/event",
        json.dumps(
            {"event_type": "download_failed", "title": "Pixel Cats", "reason": "no space left", "cause": "no_space"}
        ),
    )
    await hass.async_block_till_done()
    kind, attributes = _event(hass, entity_id)
    assert (kind, attributes["reason"], attributes["cause"]) == ("download_failed", "no space left", "no_space")

    async_fire_mqtt_message(hass, f"{SHELF}/event", json.dumps({"event_type": "queue_empty", "pending": 0}))
    await hass.async_block_till_done()
    kind, attributes = _event(hass, entity_id)
    assert (kind, attributes["title"], attributes["pending"]) == ("queue_empty", None, 0)


async def test_events_not_read(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """What it cannot read is skipped, and does not touch the last event."""
    entity_id = await _announced(hass, tree_entry, state)
    async_fire_mqtt_message(hass, f"{SHELF}/event", json.dumps({"event_type": "queue_empty"}))
    await hass.async_block_till_done()
    last = hass.states.get(entity_id).state
    assert last != STATE_UNKNOWN

    for payload in (
        "garbage",
        json.dumps(["download_finished"]),
        json.dumps({"event_type": "something_new", "title": "x"}),  # a type it does not know (a newer Pulka)
        json.dumps({"event_type": "download_finished", "schema": 99, "title": "x"}),  # a newer schema
        json.dumps({"title": "x"}),
    ):
        async_fire_mqtt_message(hass, f"{SHELF}/event", payload)
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state == last, payload

    # One the broker kept is an old one: not told again after a restart.
    async_fire_mqtt_message(hass, f"{SHELF}/event", json.dumps({"event_type": "download_failed"}), retain=True)
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == last

    # A title that is not text, a count that is not a number: dropped, not an error.
    async_fire_mqtt_message(
        hass, f"{SHELF}/event", json.dumps({"event_type": "download_finished", "title": 5, "pending": True})
    )
    await hass.async_block_till_done()
    kind, attributes = _event(hass, entity_id)
    assert (kind, attributes["title"], attributes["pending"]) == ("download_finished", None, None)


async def test_events_unavailable_when_pulka_leaves(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    entity_id = await _announced(hass, tree_entry, state)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard"))
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE


async def test_leaves_and_comes_back(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    await _start(hass, tree_entry, state)
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(STATE), retain=True)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"), retain=True)
    await hass.async_block_till_done()
    pending = _id(hass, Platform.SENSOR, "shelf_pending")
    assert hass.states.get(pending).state == "3"

    # Pulka closed: no longer announced, its entities stay, unavailable.
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard"))
    await hass.async_block_till_done()
    assert hass.states.get(pending).state == STATE_UNAVAILABLE
    assert hass.states.get(_id(hass, Platform.BUTTON, "shelf_pause")).state == STATE_UNAVAILABLE

    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"))
    await hass.async_block_till_done()
    assert hass.states.get(pending).state == "3"

    # The console out of reach: the entry keeps the last values (its option, on by default).
    async_fire_mqtt_message(hass, f"{TREE}/availability", "offline")
    await hass.async_block_till_done()
    assert hass.states.get(pending).state == "3"


async def test_unavailable_when_the_console_is_out_of_reach(hass: HomeAssistant, mqtt_mock, state: dict) -> None:
    """With the entry set not to keep the last values, the console off the broker makes them unavailable."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Salon",
        unique_id=CONSOLE_ID,
        data={CONF_CONSOLE_ID: CONSOLE_ID, CONF_PREFIX: "boreale", CONF_TREE: 2},
        options={CONF_TAKE_OVER: True, CONF_KEEP_VALUES: False},
        minor_version=3,
    )
    await _start(hass, entry, state)
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(STATE), retain=True)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"), retain=True)
    await hass.async_block_till_done()
    pending = _id(hass, Platform.SENSOR, "shelf_pending")
    assert hass.states.get(pending).state == "3"
    async_fire_mqtt_message(hass, f"{TREE}/availability", "offline")
    await hass.async_block_till_done()
    assert hass.states.get(pending).state == STATE_UNAVAILABLE


async def test_known_entities_stay_after_a_restart(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """The entities the registry knows come back at set-up, unavailable until the
    console announces the module again: not lost, not shown as removed."""
    await _start(hass, tree_entry, state)
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(STATE), retain=True)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"), retain=True)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(tree_entry.entry_id)
    await hass.async_block_till_done()
    pending = _id(hass, Platform.SENSOR, "shelf_pending")
    assert hass.states.get(pending).state == STATE_UNAVAILABLE
    assert not tree_entry.runtime_data.has_pulka
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(STATE), retain=True)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"), retain=True)
    await hass.async_block_till_done()
    assert hass.states.get(pending).state == "3"


def _hidden(hass: HomeAssistant, entity_id: str) -> er.RegistryEntryHider | None:
    return er.async_get(hass).async_get(entity_id).hidden_by


async def _say(hass: HomeAssistant, *modules: str) -> None:
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", *modules))
    await hass.async_block_till_done()


async def test_nothing_until_the_first_state(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """Announced without a state: nothing to show yet, so nothing is created."""
    await _start(hass, tree_entry, state)
    await _say(hass, "pulka")
    assert tree_entry.runtime_data.has_pulka
    assert all(_id(hass, p, k) is None for p, keys in KEYS.items() for k in keys)
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(STATE), retain=True)
    await hass.async_block_till_done()
    assert all(_id(hass, p, k) for p, keys in KEYS.items() for k in keys)


async def test_hidden_while_closed(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """Pulka closed: hidden, not removed, a restart included; shown again when it opens."""
    await _announced(hass, tree_entry, state)
    # (shelf_free is disabled by default: it is on no page. The update stays: test_update.)
    ids = [_id(hass, p, k) for p, keys in KEYS.items() for k in keys if k not in ("shelf_free", "shelf_update")]
    assert {_hidden(hass, i) for i in ids} == {None}
    await _say(hass)
    assert {_hidden(hass, i) for i in ids} == {er.RegistryEntryHider.INTEGRATION}
    assert {hass.states.get(i).state for i in ids} == {STATE_UNAVAILABLE}

    assert await hass.config_entries.async_reload(tree_entry.entry_id)
    await _say(hass)
    assert {_hidden(hass, i) for i in ids} == {er.RegistryEntryHider.INTEGRATION}

    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(STATE), retain=True)
    await _say(hass, "pulka")
    assert {_hidden(hass, i) for i in ids} == {None}
    assert hass.states.get(_id(hass, Platform.SENSOR, "shelf_pending")).state == "3"


async def test_a_restart_or_a_sleeping_console_hides_nothing(
    hass: HomeAssistant, mqtt_mock, tree_entry, state: dict
) -> None:
    """Until the console has said what it runs, and Pulka its state, they are left as they were."""
    await _announced(hass, tree_entry, state)
    pending = _id(hass, Platform.SENSOR, "shelf_pending")
    async_fire_mqtt_message(hass, f"{TREE}/availability", "offline")
    await hass.async_block_till_done()
    assert _hidden(hass, pending) is None
    assert await hass.config_entries.async_reload(tree_entry.entry_id)
    await hass.async_block_till_done()
    assert _hidden(hass, pending) is None
    await _say(hass, "pulka")  # its state has yet to come
    assert _hidden(hass, pending) is None


async def test_the_users_choice_wins(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    await _announced(hass, tree_entry, state)
    registry = er.async_get(hass)
    pending, progress = (_id(hass, Platform.SENSOR, k) for k in ("shelf_pending", "shelf_progress"))
    registry.async_update_entity(pending, hidden_by=er.RegistryEntryHider.USER)
    await _say(hass)
    assert _hidden(hass, progress) is er.RegistryEntryHider.INTEGRATION
    registry.async_update_entity(progress, hidden_by=None)  # shown again by the user while Pulka is closed
    for modules in ((), ("pulka",), ()):
        await _say(hass, *modules)
        assert _hidden(hass, pending) is er.RegistryEntryHider.USER
        assert _hidden(hass, progress) is None


async def test_a_button_an_older_pulka_does_not_take_is_hidden(
    hass: HomeAssistant, mqtt_mock, tree_entry, state: dict
) -> None:
    await _announced(hass, tree_entry, state)
    newer = {**STATE, "orders": ["pause_downloads", "resume_downloads"]}
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(newer))
    await hass.async_block_till_done()
    resume = _id(hass, Platform.BUTTON, "shelf_resume")
    assert _hidden(hass, resume) is None
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(STATE))
    await hass.async_block_till_done()
    assert _hidden(hass, resume) is er.RegistryEntryHider.INTEGRATION
    assert _hidden(hass, _id(hass, Platform.BUTTON, "shelf_pause")) is None


async def test_an_old_tree_has_no_module(hass: HomeAssistant, mqtt_mock, setup) -> None:
    """A console still on the old tree has no Pulka, and an order for it goes nowhere."""
    console = setup.runtime_data
    assert console.tree == 1 and not console.has_pulka
    mqtt_mock.async_publish.reset_mock()
    await console.async_pulka_order("pause_downloads/set", "PRESS")
    assert mqtt_mock.async_publish.call_count == 0


async def test_diagnostics_carry_pulka_without_the_game_name(
    hass: HomeAssistant, hass_client, mqtt_mock, tree_entry, state: dict
) -> None:
    await _start(hass, tree_entry, state)
    failure = {"title": "Sky Fort", "cause": "no_space"}
    named = {**STATE, "downloads": {**STATE["downloads"], "current": "Tiny Farm", "failure": failure}}
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(named), retain=True)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"), retain=True)
    await hass.async_block_till_done()
    diag = await get_diagnostics_for_config_entry(hass, hass_client, tree_entry)
    assert diag["pulka"]["announced"] is True
    assert diag["pulka"]["state"]["downloads"]["pending"] == 3
    assert diag["pulka"]["state"]["last_installed"] == REDACTED
    assert not any(game in json.dumps(diag) for game in ("Pixel Cats", "Tiny Farm", "Sky Fort"))
    assert diag["orders_waiting"] == 0
    assert diag["integration"]["published_version"]


def _emptied(mqtt_mock) -> list[tuple]:
    return [c.args for c in mqtt_mock.async_publish.call_args_list if c.args[0].startswith(FORMER)]


async def test_a_build_from_before_the_rename(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """The console still runs the app under its former name: same entities, the order and
    the events under that name, and nothing of it is emptied."""
    await _start(hass, tree_entry, state)
    async_fire_mqtt_message(hass, f"{FORMER}/state", json.dumps(STATE), retain=True)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "playshelf"), retain=True)
    await hass.async_block_till_done()
    console = tree_entry.runtime_data
    assert (console.has_pulka, console.pulka_module) == (True, "playshelf")
    assert hass.states.get(_id(hass, Platform.SENSOR, "shelf_pending")).state == "3"
    async_fire_mqtt_message(hass, f"{FORMER}/event", json.dumps({"event_type": "queue_empty"}))
    await hass.async_block_till_done()
    assert _event(hass, _id(hass, Platform.EVENT, "shelf_events"))[0] == "queue_empty"
    assert _emptied(mqtt_mock) == []
    await hass.services.async_call(
        "button", SERVICE_PRESS, {ATTR_ENTITY_ID: _id(hass, Platform.BUTTON, "shelf_pause")}, blocking=True
    )
    assert _emptied(mqtt_mock) == [(f"{FORMER}/pause_downloads/set", "PRESS", 1, False)]


@pytest.mark.parametrize("stale_first", [True, False])
async def test_the_rename_keeps_the_entities(
    hass: HomeAssistant, mqtt_mock, tree_entry, state: dict, stale_first: bool
) -> None:
    """An entity created before the rename keeps its id; the console's first Pulka fills
    it, and the state left under the former name is emptied, once."""
    tree_entry.add_to_hass(hass)
    old = er.async_get(hass).async_get_or_create(
        "sensor",
        DOMAIN,
        f"{CONSOLE_ID}_shelf_pending",
        config_entry=tree_entry,
        suggested_object_id="salon_playshelf_downloads_left",
    )
    assert await hass.config_entries.async_setup(tree_entry.entry_id)
    await hass.async_block_till_done()
    async_fire_mqtt_message(hass, f"{TREE}/availability", "online", retain=True)
    stale = json.dumps({**STATE, "downloads": {"pending": 9}})
    announced = _capabilities("playguard", "pulka")
    messages = [(f"{FORMER}/state", stale), (f"{SHELF}/state", json.dumps(STATE)), (f"{TREE}/capabilities", announced)]
    for topic, payload in messages if stale_first else reversed(messages):
        async_fire_mqtt_message(hass, topic, payload, retain=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert old.entity_id == "sensor.salon_playshelf_downloads_left" == _id(hass, Platform.SENSOR, "shelf_pending")
    assert hass.states.get(old.entity_id).state == "3"
    assert _emptied(mqtt_mock) == [(f"{FORMER}/state", "", 1, True)]
    # The broker hands the emptied topic back, the console speaks again: nothing more to empty.
    async_fire_mqtt_message(hass, f"{FORMER}/state", "")
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", announced)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(_emptied(mqtt_mock)) == 1


async def test_both_builds_open(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """Both announced: Pulka's state is shown, the other's is left alone while it is open."""
    await _start(hass, tree_entry, state)
    async_fire_mqtt_message(hass, f"{FORMER}/state", json.dumps({**STATE, "downloads": {"pending": 9}}), retain=True)
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(STATE), retain=True)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("pulka", "playshelf"), retain=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(_id(hass, Platform.SENSOR, "shelf_pending")).state == "3"
    assert _emptied(mqtt_mock) == []


async def test_a_broker_that_fails_while_emptying(
    hass: HomeAssistant, mqtt_mock, tree_entry, state: dict, caplog: pytest.LogCaptureFixture
) -> None:
    await _start(hass, tree_entry, state)
    async_fire_mqtt_message(hass, f"{FORMER}/state", json.dumps(STATE), retain=True)
    with patch("custom_components.boreale.coordinator.mqtt.async_publish", side_effect=HomeAssistantError("down")):
        async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("pulka"), retain=True)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert "could not empty the former topic" in caplog.text


async def test_update(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict, latest_release) -> None:
    """Pulka's full build against its latest release; it stays while Pulka is closed."""
    latest_release.return_value = {"tag_name": "v1.0.0", "html_url": "https://example.org/v1.0.0", "name": "1.0.0"}
    await _start(hass, tree_entry, state)
    build = {**STATE, "version": "1.0.0-dev.517+abc1234"}
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(build), retain=True)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"), retain=True)
    await hass.async_block_till_done()
    entity_id = _id(hass, Platform.UPDATE, "shelf_update")
    assert entity_id
    update = hass.states.get(entity_id)
    assert update.state == STATE_ON
    assert update.attributes["installed_version"] == "1.0.0-dev.517+abc1234"
    assert update.attributes["latest_version"] == "1.0.0"

    # Pulka closed: the version installed is still known, nothing is hidden.
    await _say(hass, "playguard")
    assert hass.states.get(entity_id).state == STATE_ON
    assert _hidden(hass, entity_id) is None

    # The release installed: up to date.
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps({**STATE, "version": "1.0.0+def5678"}))
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_OFF


@pytest.mark.parametrize(
    ("version", "release", "installed"),
    [
        ("1.0.0", {}, None),  # a build from before it said its full build: not to be believed
        ("1.0.0", {"tag_name": "v1.1.0"}, None),
        ("1.0.0-dev.517+abc1234", {}, "1.0.0-dev.517+abc1234"),  # no release yet
        (None, {}, None),
        ("1.0.0-dev.517+abc1234", None, "1.0.0-dev.517+abc1234"),  # GitHub out of reach
    ],
)
async def test_no_update_is_made_up(
    hass: HomeAssistant, mqtt_mock, tree_entry, state: dict, latest_release, version, release, installed
) -> None:
    latest_release.return_value = release
    await _start(hass, tree_entry, state)
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps({**STATE, "version": version}), retain=True)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"), retain=True)
    await hass.async_block_till_done()
    update = hass.states.get(_id(hass, Platform.UPDATE, "shelf_update"))
    assert update.state == STATE_UNKNOWN
    assert update.attributes["installed_version"] == installed


async def test_events_on_the_bus_and_logbook(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """Each of Pulka's events is fired on the bus and worded for the logbook."""
    await _announced(hass, tree_entry, state)
    events = async_capture_events(hass, EVENT_PULKA)
    described = {}
    logbook.async_describe_events(hass, lambda domain, event, fn: described.setdefault(event, fn))

    for doc in (
        {"event_type": "download_finished", "title": "Pixel Cats", "pending": 2},
        {"event_type": "download_failed", "title": "Pixel Cats", "reason": "no room", "cause": "no_space"},
        {"event_type": "download_failed", "title": "Pixel Cats", "reason": "odd thing", "cause": "other"},
        {"event_type": "download_failed", "title": "Pixel Cats"},
        {"event_type": "queue_empty", "title": None, "pending": 0},
        {"event_type": "something_new"},
    ):
        async_fire_mqtt_message(hass, f"{SHELF}/event", json.dumps(doc))
    async_fire_mqtt_message(hass, f"{SHELF}/event", json.dumps({"event_type": "queue_empty"}), retain=True)
    await hass.async_block_till_done()

    assert [e.data["event_type"] for e in events] == [
        "download_finished",
        "download_failed",
        "download_failed",
        "download_failed",
        "queue_empty",
    ]
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, CONSOLE_ID), tree_entry.entry_id)
    assert device
    assert events[0].data["device_id"] == device.id
    assert [described[EVENT_PULKA](e)["message"] for e in events] == [
        "downloaded Pixel Cats",
        "could not download Pixel Cats: not enough free space",
        "could not download Pixel Cats: odd thing",
        "could not download Pixel Cats",
        "has no download left in Pulka",
    ]
    assert described[EVENT_PULKA](events[0])["name"] == "Salon"


@pytest.mark.parametrize(
    ("trigger", "event_type"),
    [
        ("download_finished", "download_finished"),
        ("download_failed", "download_failed"),
        ("queue_emptied", "queue_empty"),
    ],
)
async def test_triggers(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict, trigger: str, event_type: str) -> None:
    """The console's device as the target, set while Pulka is closed (its entity
    hidden): the trigger follows once Pulka is back."""
    await _announced(hass, tree_entry, state)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard"), retain=True)
    await hass.async_block_till_done()
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, CONSOLE_ID), tree_entry.entry_id)
    assert device
    calls = async_mock_service(hass, "test", "automation")
    config = {
        "triggers": [{"trigger": f"boreale.{trigger}", "target": {"device_id": device.id}}],
        "actions": [{"action": "test.automation", "data": {"event": "{{ trigger.to_state.attributes.event_type }}"}}],
    }
    assert await async_setup_component(hass, automation.DOMAIN, {automation.DOMAIN: config})
    await hass.async_block_till_done()

    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"), retain=True)
    await hass.async_block_till_done()
    for ts, kind in enumerate(("download_finished", "download_failed", "queue_empty")):
        async_fire_mqtt_message(hass, f"{SHELF}/event", json.dumps({"event_type": kind, "ts": ts}))
        await hass.async_block_till_done()
    assert [c.data["event"] for c in calls] == [event_type]


async def test_current_and_paused(hass: HomeAssistant, tree_entry, mqtt_mock) -> None:
    state = fixture("state.json")
    await _start(hass, tree_entry, state)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"))
    busy = {**STATE, "downloads": {**STATE["downloads"], "paused": 2, "current": "Tiny Farm" + "!" * 300}}
    async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps(busy))
    await hass.async_block_till_done()
    current, paused = (_id(hass, Platform.SENSOR, k) for k in ("shelf_current", "shelf_paused"))
    assert hass.states.get(current).state.startswith("Tiny Farm!") and len(hass.states.get(current).state) == 255
    assert hass.states.get(paused).state == "2"
    # Nothing running, or a value of the wrong kind: unknown.
    for downloads in ({"current": None, "paused": "x"}, {"current": 3}):
        async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps({**STATE, "downloads": downloads}))
        await hass.async_block_till_done()
        assert hass.states.get(current).state == STATE_UNKNOWN
        assert hass.states.get(paused).state == STATE_UNKNOWN


async def _ask(hass: HomeAssistant, **slots: str) -> intent.IntentResponse:
    return await intent.async_handle(hass, "test", INTENT_DOWNLOADS, {k: {"value": v} for k, v in slots.items()})


async def test_downloads_intent(hass: HomeAssistant, tree_entry, mqtt_mock) -> None:
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "intent", {})
    await _start(hass, tree_entry, fixture("state.json"))
    with pytest.raises(intent.IntentHandleError, match="No console with Pulka"):
        await _ask(hass)
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard", "pulka"))

    async def told(downloads: dict) -> str:
        async_fire_mqtt_message(hass, f"{SHELF}/state", json.dumps({**STATE, "downloads": downloads}))
        await hass.async_block_till_done()
        return (await _ask(hass)).speech["plain"]["speech"]

    busy = {"pending": 4, "running": 1, "paused": 1, "failed": 1, "progress": 42, "current": "Tiny Farm"}
    assert await told(busy) == "Salon is downloading Tiny Farm, 42% done. Waiting: 2. Paused: 1. Failed: 1."
    assert await told({**busy, "progress": None, "paused": 0, "failed": 0, "pending": 1}) == (
        "Salon is downloading Tiny Farm."
    )
    assert await told({"pending": 1, "running": 1}) == "Salon: downloads running: 1."
    assert await told({"pending": 2, "running": 0, "paused": 2}) == "Salon: nothing is downloading. Paused: 2."
    response = await _ask(hass, name="salon")
    assert response.speech_slots["open"] is True and response.speech_slots["paused"] == 2
    # Pulka closed: still the console with Pulka, nothing of its last state told.
    async_fire_mqtt_message(hass, f"{TREE}/capabilities", _capabilities("playguard"))
    await hass.async_block_till_done()
    response = await _ask(hass)
    assert response.speech["plain"]["speech"] == "Pulka is not open on Salon, or the console is out of reach."
    assert response.speech_slots["open"] is False and response.speech_slots["paused"] == 0
    # An assistant gets it as a tool, on a console that had Pulka.
    entity_id = _id(hass, Platform.SENSOR, "shelf_current")
    async_expose_entity(hass, "conversation", entity_id, True)
    context = LLMContext(platform="test", context=None, language="en", assistant="conversation", device_id=None)
    tools = llm.async_get_tools(hass, context, LLM_API_ASSIST)
    assert f"{DOMAIN}__{INTENT_DOWNLOADS}" in [t.name for t in tools.tools]
