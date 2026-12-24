"""The games that came home (arrivals.py), over a restart: the recorder has those of before."""

from __future__ import annotations

from datetime import timedelta
import json
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.recorder import Recorder
from homeassistant.core import HomeAssistant, State
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_mqtt_message
from pytest_homeassistant.components.recorder.common import async_wait_recording_done

from custom_components.boreale.arrivals import FINISHED, Told, async_told, read
from custom_components.boreale.const import CONF_CONSOLE_ID, CONF_PREFIX, CONF_TREE, DOMAIN

from .conftest import CONSOLE_ID

TREE = f"boreale/{CONSOLE_ID}"
WEEK = timedelta(days=7)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock: Recorder, enable_custom_integrations: None) -> None:
    """The recorder first: it must start before Home Assistant does."""


def test_each_event_is_read_once() -> None:
    """Its state is written again when Pulka comes back, or after a restart."""
    when = dt_util.utcnow()
    came = {"event_type": FINISHED, "title": "Pixel Cats"}
    states = [
        State("event.pulka", "unknown"),
        State("event.pulka", when.isoformat(), came),
        State("event.pulka", "unavailable"),
        State("event.pulka", when.isoformat(), came),
        State("event.pulka", (when + timedelta(minutes=1)).isoformat(), {"event_type": "queue_empty", "title": None}),
        State("event.pulka", "not a time", came),
    ]
    assert read(states) == [Told(when, FINISHED, "Pixel Cats")]


async def test_over_a_restart(hass: HomeAssistant, freezer: FrozenDateTimeFactory, mqtt_mock) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Salon",
        unique_id=CONSOLE_ID,
        data={CONF_CONSOLE_ID: CONSOLE_ID, CONF_PREFIX: "boreale", CONF_TREE: 2},
        minor_version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    async def titles() -> list[str]:
        return [one.title for one in await async_told(hass, entry.runtime_data, dt_util.utcnow() - WEEK)]

    async def came(title: str) -> None:
        freezer.tick(timedelta(minutes=1))
        event = {"schema": 1, "event_type": FINISHED, "title": title}
        async_fire_mqtt_message(hass, f"{TREE}/pulka/event", json.dumps(event))
        await hass.async_block_till_done()

    async def announced() -> None:
        capabilities = {"schema": 1, "platform": "switch", "modules": {"pulka": {"version": "1.2.0"}}}
        state = {"schema": 1, "version": "1.2.0", "downloads": {}, "last_installed": None, "storage": {}}
        for sub, doc in (("capabilities", capabilities), ("pulka/state", state)):
            async_fire_mqtt_message(hass, f"{TREE}/{sub}", json.dumps(doc), retain=True)
        async_fire_mqtt_message(hass, f"{TREE}/availability", "online", retain=True)
        await hass.async_block_till_done()

    assert await titles() == []  # Pulka was never there: no entity either
    await announced()
    await came("Pixel Cats")
    assert await titles() == ["Pixel Cats"]
    await async_wait_recording_done(hass)

    freezer.tick(timedelta(minutes=1))
    assert await hass.config_entries.async_reload(entry.entry_id)
    await announced()
    await came("Comet Kart Racers")
    assert await titles() == ["Pixel Cats", "Comet Kart Racers"]
    with patch("homeassistant.components.recorder.history.get_significant_states") as history:
        assert len(await titles()) == 2  # what was before is read once
    history.assert_not_called()

    freezer.tick(WEEK + timedelta(minutes=1))
    assert await titles() == []
