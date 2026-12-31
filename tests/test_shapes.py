"""A value of the wrong kind, anywhere in a document: read as absent, by everyone, and nobody fails."""

from __future__ import annotations

from collections.abc import Iterator
import copy
import json
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry, MockUser, async_fire_mqtt_message

from custom_components.boreale import dashboard, play
from custom_components.boreale.const import CONF_CONSOLE_ID, CONF_PREFIX, CONF_TREE, DOMAIN
from custom_components.boreale.entities import ENTITIES
from custom_components.boreale.shapes import shaped

from .broker.conftest import fake_agent
from .conftest import CONSOLE_ID, fixture, publish
from .test_bridge import BASE as BRIDGE_BASE, STATE as BRIDGE, _set_up as bridge_set_up

GAME, LEA = "0100000000010000", "00112233445566778899AABBCCDDEEFF"
WRONG: list[Any] = ["text", 7, [], {}, [{"a": 1}], 10**30]
DAY = {**fixture("activity.json"), "per_account": [{"uid": LEA, "min": 5}]}
DOCUMENTS: dict[str, dict[str, Any]] = {
    "playguard/state": fixture("state.json"),
    "system": fixture("system.json"),
    "playguard/games": fixture("games.json"),
    "playguard/activity": DAY,
    "playguard/activity/2026-10-04": {**DAY, "local_date": "2026-10-04", "final": True},
    "playguard/names": {"schema": 1, "games": {GAME: "Moonhop Odyssey"}, "accounts": {LEA: "Léa"}},
    "playguard/week": {
        "schema": 1,
        "days": ["2026-10-03", "2026-10-04"],
        "games": [{"app_id": GAME, "min": [1, 2]}],
        "accounts": [{"uid": LEA, "min": [1, 2]}],
        "homebrew_min": [0, 1],
    },
    "pulka/state": {
        "schema": 1,
        "version": "0.1.0",
        "orders": ["pause_downloads"],
        "downloads": {"pending": 1, "failure": {"title": "Kart Rally Deluxe", "cause": "cause_network"}},
        "storage": {"free": 3},
    },
    "playguard/common": fake_agent.common_time(away=True),
    "playguard/time_request": {
        "schema": 1,
        "id": "1a2b3c4d",
        "ts": 1798000000,
        "expires_ts": 1798001800,
        "minutes": 30,
        "status": "pending",
        "granted_min": 0,
    },
    "notices": {"schema": 1, "todo": 1, "error": 0, "homebrews": [{"module": "pulka", "notices": [{"title": "t"}]}]},
    "capabilities": {"schema": 1, "platform": "switch", "modules": {"playguard": {"version": "1.4.0"}, "pulka": {}}},
}


def _damaged(doc: Any, whole: Any = None, at: tuple[Any, ...] = ()) -> Iterator[tuple[str, dict[str, Any]]]:
    """`doc` with each of its values in turn, at any depth, replaced by each wrong one."""
    whole = doc if whole is None else whole
    for key, value in doc.items() if isinstance(doc, dict) else enumerate(doc[:1]):
        for wrong in WRONG:
            out = copy.deepcopy(whole)
            inside = out
            for step in at:
                inside = inside[step]
            inside[key] = wrong
            yield f"{'.'.join(map(str, (*at, key)))}: {wrong!r}", out
        if isinstance(value, (dict, list)):
            yield from _damaged(value, whole, (*at, key))


@pytest.mark.parametrize("sub", DOCUMENTS)
async def test_a_wrong_value_fails_nobody(
    hass: HomeAssistant, mqtt_mock, hass_admin_user: MockUser, caplog: pytest.LogCaptureFixture, sub: str
) -> None:
    registry = er.async_get(hass)
    for d in ENTITIES:  # those off by default too
        registry.async_get_or_create(str(d.platform), DOMAIN, f"{CONSOLE_ID}_{d.key}")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Salon",
        unique_id=CONSOLE_ID,
        data={CONF_CONSOLE_ID: CONSOLE_ID, CONF_PREFIX: "boreale", CONF_TREE: 2},
        minor_version=6,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    def say(topic: str, doc: dict[str, Any]) -> None:
        async_fire_mqtt_message(hass, f"boreale/{CONSOLE_ID}/{topic}", json.dumps(doc))

    async_fire_mqtt_message(hass, f"boreale/{CONSOLE_ID}/availability", "online")
    for topic, doc in DOCUMENTS.items():
        say(topic, doc)
    await hass.async_block_till_done()
    console = entry.runtime_data
    assert console.state and console.week and console.pulka_reports and console.common_active
    caplog.set_level(logging.ERROR)
    caplog.clear()
    for what, doc in _damaged(DOCUMENTS[sub]):
        say(sub, doc)
        await hass.async_block_till_done()
        assert caplog.text == "", what
        play.today(console)
        play.week(console)
        await dashboard.async_console(hass, console, hass_admin_user)


async def test_one_that_fails_does_not_keep_the_news_from_the_others(
    hass: HomeAssistant, setup, state: dict, caplog: pytest.LogCaptureFixture
) -> None:
    told: list[bool] = []

    def fails() -> None:
        raise ValueError("odd")

    removes = [
        setup.runtime_data.async_add_listener(fails),
        setup.runtime_data.async_add_listener(lambda: told.append(True)),
    ]
    state["timer"]["remaining_min"] = 12
    publish(hass, "state", state)
    await hass.async_block_till_done()
    assert told and "could not follow the console" in caplog.text
    for remove in removes:
        remove()


def test_what_is_kept() -> None:
    doc = {"schema": 1, "days": ["2026-10-03", 4], "games": [None, 5, {"app_id": 3, "min": [1]}], "new": {"x": 1}}
    assert shaped("week", doc) == {"schema": 1, "games": [None, {"min": [1]}], "new": {"x": 1}}
    assert shaped("state", {"ts": 5, "timer": None, "link": "auto"}) == {"ts": 5, "timer": None}


async def test_a_wrong_value_from_a_bridge_fails_nobody(
    hass: HomeAssistant, mqtt_mock, caplog: pytest.LogCaptureFixture
) -> None:
    await bridge_set_up(hass, mqtt_mock)
    caplog.set_level(logging.ERROR)
    caplog.clear()
    full = {
        **BRIDGE,
        "problems": 1,
        "update": {"latest": "0.2.0", "available": True},
        "backup": {"last": 1_000_000, "size": 5, "ok": True},
        "index": {"files": 3, "problems": 0, "checked": 1_000_000},
    }
    for what, doc in _damaged(full):
        if doc["schema"] == 1 and isinstance(doc["bridge"], dict):
            async_fire_mqtt_message(hass, f"{BRIDGE_BASE}/state", json.dumps(doc))
            await hass.async_block_till_done()
            assert caplog.text == "", what
