"""The Boréale dashboard: its script, served by Home Assistant, and the data its cards read (browser/ tries the page)."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.auth.models import User
from homeassistant.auth.permissions import PolicyPermissions
from homeassistant.components import mqtt
from homeassistant.components.calendar import CalendarEvent
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import Unauthorized, UnknownUser
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_mqtt_message, async_fire_time_changed

from custom_components.boreale import dashboard
from custom_components.boreale.const import CONF_CONSOLE_ID, CONF_KEEP_VALUES, CONF_PREFIX, CONF_TREE, DOMAIN

from .conftest import BASE, CONSOLE_ID, publish

NOW = datetime(2026, 10, 5, 16, 0, tzinfo=dt_util.UTC)  # a Monday
TS = int(NOW.timestamp())
GAME = "0100000000010000"
JPEG = b"\xff\xd8\xff\xe0 an icon"
SESSIONS = "custom_components.boreale.calendar.async_sessions"
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
async def afternoon(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to(NOW)


@pytest.fixture
def state(state: dict) -> dict:
    """The example, spoken a minute ago, on this Monday."""
    state |= {"ts": TS - 60, "local_date": "2026-10-05"}
    state["activity_today"]["now_playing"]["since"] = TS - 1500
    return state


async def _tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float = 2) -> None:
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def _subscribe(hass_ws_client: Any, token: str | None = None) -> tuple[Any, list[dict]]:
    """A page's subscription, and its first consoles."""
    client = await (hass_ws_client(access_token=token) if token else hass_ws_client())
    await client.send_json_auto_id({"type": "boreale/dashboard/subscribe"})
    assert (await client.receive_json())["success"]
    event = (await client.receive_json())["event"]
    assert event["schema"] == dashboard.SCHEMA
    return client, event["consoles"]


async def _consoles(hass: HomeAssistant, entry: MockConfigEntry, user: User) -> dict[str, Any]:
    console = await dashboard.async_console(hass, entry.runtime_data, user)
    assert console is not None
    return console


async def test_what_a_card_reads(hass: HomeAssistant, setup, hass_ws_client) -> None:
    async_fire_mqtt_message(hass, f"{BASE}/icon/{GAME}", JPEG, retain=True)
    await hass.async_block_till_done()
    client, [console] = await _subscribe(hass_ws_client)
    day = console.pop("playguard")
    assert console["entry_id"] == setup.entry_id and console["device_id"]
    assert (console["name"], console["online"], console["seen"]) == ("Salon", True, TS - 60)
    assert console["control"] is True and console["pulka"] is None

    icon = day["playing"].pop("icon")
    assert day["playing"] == {"app_id": GAME, "name": "Moonhop Odyssey"} and icon
    [session] = day.pop("sessions")
    assert (session["name"], session["start"], session["end"]) == ("Moonhop Odyssey", TS - 1500, TS)
    del day["playing"]
    week, rules = day.pop("week"), day.pop("rules")
    assert (week["days"][0], week["days"][-1], week["minutes"][-1]) == ("2026-09-29", "2026-10-05", 75)
    assert rules["limits"]["sun"] == 180 and rules["limits"]["sat"] is None
    midnight = TS - 16 * 3600
    assert day == {
        "status": "ok",
        "minutes": 75,  # what the limit counts, not the activity's 74
        "limit": 120,
        "left": 45,
        "as_of": TS - 60,
        "bed": midnight + 21 * 3600 + 1800,
        "night_until": None,
        "locked": False,
        "unlocked": False,
        "refused": None,
        "pending": [],
        "asks": True,
        "confirms": False,
        "day_start": midnight,
        "day_end": midnight + 24 * 3600,
    }

    ask = {"type": "boreale/dashboard/icon", "entry_id": setup.entry_id}
    await client.send_json_auto_id(ask | {"app_id": GAME.lower()})
    assert base64.b64decode((await client.receive_json())["result"]["jpeg"]) == JPEG
    for other in (ask | {"app_id": "01"}, ask | {"app_id": GAME, "entry_id": "another"}):
        await client.send_json_auto_id(other)
        assert (await client.receive_json())["error"]["code"] == "not_found"


async def test_it_is_sent_again_when_it_changes(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, setup, state: dict, hass_ws_client
) -> None:
    client, _ = await _subscribe(hass_ws_client)
    state["timer"] |= {"remaining_min": 30, "used_min": 90}
    publish(hass, "state", state)
    publish(hass, "state", state)
    await _tick(hass, freezer)
    [console] = (await client.receive_json())["event"]["consoles"]
    assert console["playguard"]["left"] == 30

    # The console goes with its entry, and comes back with it.
    assert await hass.config_entries.async_unload(setup.entry_id)
    await _tick(hass, freezer)
    assert (await client.receive_json())["event"]["consoles"] == []
    assert await hass.config_entries.async_setup(setup.entry_id)
    await hass.async_block_till_done()
    await _tick(hass, freezer)
    [console] = (await client.receive_json())["event"]["consoles"]
    assert console["name"] == "Salon"

    # Unsubscribed: nothing follows.
    await client.send_json_auto_id({"type": "unsubscribe_events", "subscription": 1})
    assert (await client.receive_json())["success"]
    publish(hass, "state", state)
    await _tick(hass, freezer)
    await client.send_json_auto_id({"type": "ping"})
    assert (await client.receive_json())["type"] == "pong"


async def test_who_may_see_and_press(
    hass: HomeAssistant, setup, hass_ws_client, hass_read_only_access_token: str, hass_read_only_user: User
) -> None:
    _, [console] = await _subscribe(hass_ws_client, hass_read_only_access_token)
    assert console["control"] is False
    # A user whose policy leaves the console out does not see it, nor its icons.
    async_fire_mqtt_message(hass, f"{BASE}/icon/{GAME}", JPEG, retain=True)
    await hass.async_block_till_done()
    with patch.object(User, "permissions", PolicyPermissions({"entities": {"domains": {"light": True}}}, None)):
        hass_read_only_user.groups = []
        client, consoles = await _subscribe(hass_ws_client, hass_read_only_access_token)
        assert consoles == []
        await client.send_json_auto_id({"type": "boreale/dashboard/icon", "entry_id": setup.entry_id, "app_id": GAME})
        assert (await client.receive_json())["error"]["code"] == "not_found"


async def test_night_and_bedtime(hass: HomeAssistant, freezer, setup, hass_admin_user: User) -> None:
    midnight = TS - 16 * 3600
    freezer.move_to(NOW + timedelta(hours=6))  # 22:00, bedtime was 21:30
    day = (await _consoles(hass, setup, hass_admin_user))["playguard"]
    assert day["night_until"] == midnight + 30 * 3600
    freezer.move_to(NOW + timedelta(hours=13, minutes=30))  # 5:30
    day = (await _consoles(hass, setup, hass_admin_user))["playguard"]
    assert day["night_until"] == midnight + 30 * 3600
    freezer.move_to(NOW + timedelta(hours=14, minutes=30))  # 6:30
    day = (await _consoles(hass, setup, hass_admin_user))["playguard"]
    assert day["night_until"] is None and day["bed"] == midnight + 24 * 3600 + 21 * 3600 + 1800


async def test_asleep_since_yesterday(hass: HomeAssistant, freezer, setup, hass_admin_user: User) -> None:
    """Nothing was played today, and today's own limit applies."""
    publish(hass, "availability", "offline")
    freezer.move_to(NOW + timedelta(days=1))
    console = await _consoles(hass, setup, hass_admin_user)
    day = console["playguard"]
    assert console["online"] is False and console["seen"] == TS - 60
    assert (day["minutes"], day["limit"], day["left"], day["playing"]) == (0, 120, 120, None)
    freezer.move_to(NOW + timedelta(days=5))  # Saturday, without a limit
    day = (await _consoles(hass, setup, hass_admin_user))["playguard"]
    assert (day["minutes"], day["limit"], day["left"]) == (0, None, None)


async def test_asleep_with_its_values_hidden(hass: HomeAssistant, setup, hass_admin_user: User) -> None:
    hass.config_entries.async_update_entry(setup, options={**setup.options, CONF_KEEP_VALUES: False})
    await hass.async_block_till_done()
    publish(hass, "availability", "offline")
    assert (await _consoles(hass, setup, hass_admin_user))["playguard"] == {"status": "hidden"}


def _finished(hass: HomeAssistant, day: str, accounts: dict[str, int], games: dict[str, int]) -> None:
    total = sum(games.values())
    publish(
        hass,
        f"activity/{day}",
        {
            "schema": 1,
            "local_date": day,
            "final": True,
            "total_min": total,
            "per_app": [{"app_id": app_id, "s": m * 60, "min": m} for app_id, m in games.items()],
            "per_account": [{"uid": uid, "s": m * 60, "min": m} for uid, m in accounts.items()],
        },
    )


async def test_the_week(hass: HomeAssistant, freezer, setup, hass_admin_user: User) -> None:
    """Seven days up to today: everyone's, each account's, each game's."""
    lea, tom, kart = "A1" * 16, "B2" * 16, "01000A10041EA000"
    publish(hass, "names", {"schema": 1, "games": {GAME: "Moonhop Odyssey"}, "accounts": {lea: "Léa"}})
    _finished(hass, "2026-10-03", {lea: 60, tom: 30}, {GAME: 90})
    _finished(hass, "2026-10-04", {tom: 20}, {kart: 20})
    await hass.async_block_till_done()
    week = (await _consoles(hass, setup, hass_admin_user))["playguard"]["week"]
    assert week["days"][-3:] == ["2026-10-03", "2026-10-04", "2026-10-05"]
    assert week["minutes"] == [0, 0, 0, 0, 90, 20, 75]
    assert week["people"] == [
        {"id": lea, "name": "Léa", "minutes": [0, 0, 0, 0, 60, 0, 0]},
        {"id": tom, "name": "B2B2B2B2", "minutes": [0, 0, 0, 0, 30, 20, 0]},
    ]
    assert {game["app_id"]: game["minutes"][4:] for game in week["games"]} == {GAME: [90, 0, 60], kart: [0, 20, 14]}

    # Asleep for two days: nobody played since, and its week goes on.
    publish(hass, "availability", "offline")
    freezer.move_to(NOW + timedelta(days=2))
    week = (await _consoles(hass, setup, hass_admin_user))["playguard"]["week"]
    assert week["days"][-1] == "2026-10-07"
    assert week["minutes"] == [0, 0, 90, 20, 74, 0, 0]


async def test_the_rules_and_what_waits(hass: HomeAssistant, setup, state: dict, hass_admin_user: User) -> None:
    """A limit asked for waits as long as the broker keeps its order."""

    async def rules() -> dict[str, Any]:
        await hass.async_block_till_done()
        return (await _consoles(hass, setup, hass_admin_user))["playguard"]["rules"]

    said = await rules()
    assert (said["on"], said["bed"], said["profile"], said["waiting"]) == (True, ["21:30:00", "06:00:00"], None, {})
    assert said["entities"]["bedtime_alarm"].startswith("time.")

    async_fire_mqtt_message(hass, f"{BASE}/limit_mon/set", "90", retain=True)
    async_fire_mqtt_message(hass, f"{BASE}/limit_tue/set", "120", retain=True)  # what it is already
    async_fire_mqtt_message(hass, f"{BASE}/limit_wed/set", "a lot", retain=True)
    async_fire_mqtt_message(hass, f"{BASE}/stop_today/set", "PRESS", retain=True)
    assert (await rules())["waiting"] == {"mon": 90}
    async_fire_mqtt_message(hass, f"{BASE}/limits_week/set", "60,60,60,60,60,60,1440", retain=True)
    assert (await rules())["waiting"] == dict.fromkeys(("sun", "mon", "tue", "wed", "thu", "fri"), 60)
    async_fire_mqtt_message(hass, f"{BASE}/limits_week/set", "60,60")
    assert (await rules())["waiting"] == {"mon": 90}
    async_fire_mqtt_message(hass, f"{BASE}/limits_week/set", "")
    async_fire_mqtt_message(hass, f"{BASE}/limit_uniform/set", "1440", retain=True)
    assert (await rules())["waiting"] == dict.fromkeys(("sun", "mon", "tue", "wed", "thu", "fri"))

    # Said again by the broker once it is back, if it still waits.
    async_dispatcher_send(hass, mqtt.MQTT_CONNECTION_STATE, False)
    assert (await rules())["waiting"] == {}
    async_fire_mqtt_message(hass, f"{BASE}/limit_mon/set", "90")
    assert (await rules())["waiting"] == {"mon": 90}

    # The console empties each order once handled.
    for key in ("limit_mon", "limit_uniform", "limit_wed"):
        async_fire_mqtt_message(hass, f"{BASE}/{key}/set", "")
    state["timer"] |= {"bedtime": {"enabled": False}, "profile": "School week", "enabled": False}
    publish(hass, "state", state)
    said = await rules()
    assert (said["on"], said["bed"], said["profile"], said["waiting"]) == (False, None, "School week", {})
    # On without an hour, or with one that is none: the cards have no time to write.
    for hours in ({"start": None, "end": "06:00:00"}, {"start": "21:30:00", "end": "soon"}):
        state["timer"]["bedtime"] = {"enabled": True, **hours}
        publish(hass, "state", state)
        assert (await rules())["bed"] is None


async def test_who_may_not_control_a_console_orders_nothing(
    hass: HomeAssistant, setup, state: dict, mqtt_mock, hass_read_only_user: User, hass_admin_user: User
) -> None:
    """The actions refuse what the cards do not offer."""
    state["link"]["remote_timer_writes"] = True
    publish(hass, "state", state)
    await hass.async_block_till_done()
    device = er.async_get(hass).async_get(setup.runtime_data.online_entity).device_id
    orders = {"set_limits": {"day": "mon", "minutes": 90}, "add_bonus_time": {"minutes": 15}, "stop_today": {}}

    async def order(action: str, user_id: str | None) -> None:
        data = {**orders[action], "device_id": device}
        with patch("custom_components.boreale.coordinator.ORDER_TIMEOUT", 0):
            await hass.services.async_call(DOMAIN, action, data, blocking=True, context=Context(user_id=user_id))

    mqtt_mock.async_publish.reset_mock()
    for action in orders:
        with pytest.raises(Unauthorized):
            await order(action, hass_read_only_user.id)
    with pytest.raises(UnknownUser):
        await order("set_limits", "nobody")
    mqtt_mock.async_publish.assert_not_called()
    await order("set_limits", hass_admin_user.id)
    await order("stop_today", None)  # an automation's
    assert mqtt_mock.async_publish.call_count == 2
    # Looking is still allowed.
    ask = {"device_id": device}
    context = Context(user_id=hass_read_only_user.id)
    assert await hass.services.async_call(
        DOMAIN, "get_play_time", ask, blocking=True, return_response=True, context=context
    )


async def test_a_timer_off_counts_but_does_not_stop(
    hass: HomeAssistant, setup, state: dict, hass_admin_user: User
) -> None:
    state["timer"] |= {"enabled": False, "bedtime": {"enabled": True, "start": "21:30:00", "end": "06:00:00"}}
    state["link"]["remote_timer_writes"] = False
    state["controls"]["temp_unlocked"] = True
    publish(hass, "state", state)
    day = (await _consoles(hass, setup, hass_admin_user))["playguard"]
    assert (day["minutes"], day["limit"], day["left"], day["bed"], day["night_until"]) == (75, None, None, None, None)
    assert day["unlocked"] and day["refused"]


async def test_nothing_heard_yet(hass: HomeAssistant, mqtt_mock, entry: MockConfigEntry, hass_admin_user: User) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    console = await _consoles(hass, entry, hass_admin_user)
    assert (console["playguard"], console["seen"]) == ({"status": "waiting"}, None)


async def test_the_day_s_games(hass: HomeAssistant, setup, state: dict, hass_admin_user: User) -> None:
    """The recorder's, and the one going on, which it may not have yet."""

    async def played(*sessions: tuple[str, int, int]) -> list[tuple[str, int, int]]:
        events = [
            CalendarEvent(summary=name, start=NOW - timedelta(minutes=start), end=NOW - timedelta(minutes=end))
            for name, start, end in sessions
        ]
        with patch(SESSIONS, return_value=events):
            day = (await _consoles(hass, setup, hass_admin_user))["playguard"]
        return [(p["name"], (TS - p["start"]) // 60, (TS - p["end"]) // 60) for p in day["sessions"]]

    kart = ("Kart Rally Deluxe", 200, 100)
    assert await played(kart) == [kart, ("Moonhop Odyssey", 25, 0)]
    assert await played(("Moonhop Odyssey", 60, 2)) == [("Moonhop Odyssey", 60, 0)]
    assert await played(("Kart Rally Deluxe", 200, 20)) == [("Kart Rally Deluxe", 200, 20), ("Moonhop Odyssey", 20, 0)]
    state["activity_today"]["now_playing"] = None
    publish(hass, "state", state)
    assert await played(kart) == [kart]


async def test_pulka(hass: HomeAssistant, freezer: FrozenDateTimeFactory, mqtt_mock, hass_admin_user: User) -> None:
    """A console with Pulka alone, then with PlayGuard closed beside it."""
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
    tree = f"boreale/{CONSOLE_ID}"
    pulka = {
        "schema": 1,
        "version": "1.2.0",
        "downloads": {"pending": 3, "running": 1, "paused": 0, "failed": 0, "progress": 42},
        "last_installed": "Pixel Cats",
        "storage": {"free": 5368709120},
    }

    async def say(sub: str, doc: Any, retain: bool = True) -> dict[str, Any]:
        payload = doc if isinstance(doc, str) else json.dumps(doc)
        async_fire_mqtt_message(hass, f"{tree}/{sub}", payload, retain=retain)
        await hass.async_block_till_done()
        return await _consoles(hass, entry, hass_admin_user)

    await say("availability", "online")
    await say("capabilities", {"schema": 1, "platform": "switch", "modules": {"pulka": {"version": "1.2.0"}}})
    console = await say("pulka/state", pulka)
    registry = er.async_get(hass)
    assert console["playguard"] is None
    assert console["pulka"] == {
        "open": True,
        "pending": 3,
        "running": 1,
        "paused": 0,
        "failed": 0,
        "progress": 42,
        "current": None,
        "last_installed": "Pixel Cats",
        "arrived": [],
        "week": 0,
        "missed": None,
        "cause": None,
        "free": 5368709120,
        "entity": registry.async_get_entity_id("sensor", DOMAIN, f"{CONSOLE_ID}_shelf_progress"),
        "pause": registry.async_get_entity_id("button", DOMAIN, f"{CONSOLE_ID}_shelf_pause"),
        "resume": None,
    }
    # A newer Pulka: the game on its way, why the last one failed, and the order to take the downloads up again.
    pulka["orders"] = ["pause_downloads", "resume_downloads"]
    pulka["downloads"] |= {"current": "Tiny Farm", "failure": {"title": "Sky Fort", "cause": "no_space"}}
    said = (await say("pulka/state", pulka, False))["pulka"]
    assert (said["current"], said["missed"], said["cause"]) == ("Tiny Farm", "Sky Fort", "no_space")
    assert said["resume"] == registry.async_get_entity_id("button", DOMAIN, f"{CONSOLE_ID}_shelf_resume") is not None
    # Back to an older one: the button is left out, and the failures are those of its events.
    del pulka["orders"], pulka["downloads"]["current"], pulka["downloads"]["failure"]
    said = (await say("pulka/state", pulka, False))["pulka"]
    assert (said["current"], said["missed"], said["cause"], said["resume"]) == (None, None, None, None)

    # What it says as it does it: the games that came, each one once, then the one that did not.
    async def event(kind: str, title: str) -> dict[str, Any]:
        freezer.tick(timedelta(minutes=1))
        return (await say("pulka/event", {"event_type": kind, "title": title}, False))["pulka"]

    await event("download_finished", "Pixel Cats")
    await event("download_finished", "Comet Kart Racers")
    await event("download_finished", "Pixel Cats")  # its update
    said = await event("download_failed", "Moonhop Odyssey")
    assert said["arrived"] == [
        {"app_id": None, "name": "Pixel Cats", "icon": None, "at": TS + 180, "today": True},
        {"app_id": None, "name": "Comet Kart Racers", "icon": None, "at": TS + 120, "today": True},
    ]
    assert said["missed"] == "Moonhop Odyssey"
    said = await event("download_finished", "Moonhop Odyssey")
    assert said["missed"] is None and len(said["arrived"]) == said["week"] == 3

    # The day after they are not today's any more; a week later, no longer there.
    freezer.tick(timedelta(days=1))
    said = (await _consoles(hass, entry, hass_admin_user))["pulka"]
    assert [game["today"] for game in said["arrived"]] == [False] * 3
    freezer.tick(timedelta(days=7))
    assert (await _consoles(hass, entry, hass_admin_user))["pulka"]["arrived"] == []

    # Closed: its card stays, and says so.
    console = await say(
        "capabilities", {"schema": 1, "platform": "switch", "modules": {"playguard": {"version": "1.4.0"}}}, False
    )
    assert console["pulka"]["open"] is False


async def test_the_common_time_of_linked_consoles(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, mqtt_mock, state: dict, hass_admin_user: User
) -> None:
    """What the household's card reads: the common time as the console's agent tells it, nothing worked out."""
    other = "1a2b3c4d"
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Salon",
        unique_id=CONSOLE_ID,
        data={CONF_CONSOLE_ID: CONSOLE_ID, CONF_PREFIX: "boreale", CONF_TREE: 2},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    base = f"boreale/{CONSOLE_ID}"

    async def tell(sub: str, doc: Any) -> dict[str, Any] | None:
        async_fire_mqtt_message(hass, f"{base}/{sub}", doc if isinstance(doc, str) else json.dumps(doc), retain=False)
        await hass.async_block_till_done()
        return (await _consoles(hass, entry, hass_admin_user))["common"]

    assert await tell("playguard/state", state) is None  # not linked: no household
    await tell("availability", "online")
    member = {"id": other, "online": False, "how": "away", "used_min": 35, "buffer_min": 15, "counted_min": 50}
    doc = {
        "schema": 1,
        "group": "7f3a9c21",
        "active": True,
        "status": "degraded",
        "local_date": "2026-10-05",
        "quota_min": 120,
        "offline_cap_min": 15,
        "reserved_min": 0,
        "conflict": False,
        "orders": [],
        "applied": True,
        "limit_min": 70,
        "own_min": 40,
        "others_min": 50,
        "played_min": 90,
        "left_min": 30,
        "members": [member],
    }
    assert await tell("playguard/common", doc) == {
        "id": CONSOLE_ID,
        "group": "7f3a9c21",
        "status": "degraded",
        "stale": False,
        "played": 90,
        "left": 30,
        "limit": 120,
        "buffer": 15,
        "reserved": 0,
        "extra": 0,
        "own": 40,
        "applied": True,
        "conflict": False,
        "orders": [],
        "people": None,  # who is who: not told yet
        "consoles": [{"id": other, "name": other, "how": "away", "minutes": 35, "set_aside": 15}],
    }

    accounts = [{"console": CONSOLE_ID, "uid": "a" * 32}, {"console": other, "uid": "b" * 32}]
    table = {"schema": 1, "group": "7f3a9c21", "rev": 1, "by": CONSOLE_ID}
    said = await tell("playguard/people", table | {"people": [{"id": "p1", "name": "Ana", "accounts": accounts}]})
    assert said["people"] == [
        {"id": "p1", "name": "Ana", "accounts": [{"console": a["console"], "uid": a["uid"].upper()} for a in accounts]}
    ]

    # Values of another kind are not known, and a way of counting this version has not heard of is "unknown".
    odd = doc | {"status": "new", "quota_min": "120", "conflict": True, "applied": False}
    said = await tell("playguard/common", odd | {"members": [{**member, "how": "later", "used_min": None}, {"id": ""}]})
    assert (said["status"], said["limit"], said["conflict"], said["applied"]) == (None, None, True, False)
    assert said["consoles"] == [{"id": other, "name": other, "how": "unknown", "minutes": None, "set_aside": 15}]

    # Asleep: what it told stays while it is from today (its values are kept), then it is another day's.
    assert (await tell("availability", "offline"))["stale"] is False
    freezer.move_to(NOW + timedelta(days=1))
    assert (await tell("availability", "offline"))["stale"] is True
    hass.config_entries.async_update_entry(entry, options={CONF_KEEP_VALUES: False})
    await hass.async_block_till_done()
    freezer.move_to(NOW)
    assert (await tell("availability", "offline"))["stale"] is True  # hidden while it sleeps
    assert (await tell("availability", "online"))["stale"] is False

    # Out of its group again.
    assert (
        await tell("playguard/common", {"schema": 1, "group": None, "active": False, "status": "off", "members": []})
        is None
    )


async def test_playguard_closed(hass: HomeAssistant, setup, hass_admin_user: User) -> None:
    with patch.object(type(setup.runtime_data), "playguard_absent", True):
        assert (await _consoles(hass, setup, hass_admin_user))["playguard"] == {"status": "closed"}


async def test_the_script_is_loaded_while_there_is_a_console(hass: HomeAssistant, setup, hass_client_no_auth) -> None:
    [url] = [u for u in hass.data[DATA_EXTRA_MODULE_URL].urls if u.startswith(dashboard.STATIC)]
    assert url == hass.data[dashboard.SCRIPT]
    client = await hass_client_no_auth()
    folder = url.rsplit("/", 1)[0]
    for path in (p for p in dashboard.FOLDER.rglob("*") if p.is_file()):
        answer = await client.get(f"{folder}/{path.relative_to(dashboard.FOLDER).as_posix()}")
        assert answer.status == 200 and "max-age" in answer.headers["Cache-Control"], path.name
        assert await answer.read() == path.read_bytes()

    second = MockConfigEntry(
        domain=DOMAIN,
        title="Playroom",
        unique_id="e5f6a7b8",
        data={CONF_CONSOLE_ID: "e5f6a7b8", CONF_PREFIX: "playguard"},
        minor_version=3,
    )
    second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(second.entry_id)
    assert await hass.config_entries.async_unload(setup.entry_id)
    assert url in hass.data[DATA_EXTRA_MODULE_URL].urls
    assert await hass.config_entries.async_unload(second.entry_id)
    assert url not in hass.data[DATA_EXTRA_MODULE_URL].urls


def test_the_address_follows_the_content(tmp_path: Path) -> None:
    """A browser keeps a script for a month: another content has another address."""
    (tmp_path / "a.js").write_text("1")
    (tmp_path / "b.js").write_text("2")
    first = dashboard.fingerprint(tmp_path)
    assert re.fullmatch(r"[0-9a-f]{12}", first) and dashboard.fingerprint(tmp_path) == first
    (tmp_path / "b.js").write_text("3")
    second = dashboard.fingerprint(tmp_path)
    (tmp_path / "b.js").rename(tmp_path / "c.js")
    third = dashboard.fingerprint(tmp_path)
    (tmp_path / "feasts").mkdir()
    (tmp_path / "feasts" / "pine.svg").write_text("4")
    assert len({first, second, third, dashboard.fingerprint(tmp_path)}) == 4


# ---- The script's own files.


def _texts() -> dict[str, dict[str, str]]:
    source = (dashboard.FOLDER / "text.js").read_text(encoding="utf-8")
    return json.loads(source.split("TEXT =", 1)[1].rstrip().removesuffix(";"))


def test_the_cards_speak_every_language_of_the_integration() -> None:
    texts = _texts()
    assert set(texts) == {p.stem for p in (dashboard.FOLDER.parent / "translations").glob("*.json")}
    assert "—" not in json.dumps(texts, ensure_ascii=False)
    for language, words in texts.items():
        assert words.keys() == texts["en"].keys(), language
        for key, text in words.items():
            assert text.strip() == text and text, f"{language}: {key}"
            if key == "hours_minutes":  # "1 h 05" or "1 Std. 5 Min."
                assert set(re.findall(r"\{(\w+)\}", text)) in ({"h", "m"}, {"h", "mm"}), language
            else:
                holders = (sorted(re.findall(r"\{\w+\}", t)) for t in (text, texts["en"][key]))
                assert next(holders) == next(holders), f"{language}: {key}"


def test_every_text_is_used_and_every_import_is_there() -> None:
    sources = {p.name: p.read_text(encoding="utf-8") for p in dashboard.FOLDER.glob("*.js")}
    code = "\n".join(text for name, text in sources.items() if name != "text.js")
    unused = [key for key in _texts()["en"] if not re.search(rf"\b{key}\b", code)]
    assert not unused
    for name, text in sources.items():
        for module in re.findall(r'from "\./([^"]+)"|import "\./([^"]+)"', text):
            assert "".join(module) in sources, f"{name}: {module}"
    # Nothing is loaded from another server.
    assert not re.findall(r"https?://(?!www\.w3\.org|github\.com/boreale-labs/)[^\s\"'`]+", code)


def test_the_page_and_the_integration_read_the_same_schema() -> None:
    store = (dashboard.FOLDER / "store.js").read_text(encoding="utf-8")
    assert f"export const SCHEMA = {dashboard.SCHEMA};" in store
