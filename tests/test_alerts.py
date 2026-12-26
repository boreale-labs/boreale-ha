"""The alerts on the parents' phones: when each one comes, what it says, what its button does."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock, patch
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.boreale.alerts import clock
from custom_components.boreale.config_flow import PlayGuardConfigFlow
from custom_components.boreale.const import CONF_ALERTS, CONF_TAKE_OVER, DOMAIN

from .conftest import BASE, CONSOLE_ID, publish
from .test_config_flow import _discover_system

ZONE = ZoneInfo("Europe/Paris")
GAME = "0100000000010000"
ALL = ["time_left", "time_up", "bedtime"]


def at(hour: int, minute: int = 0, day: int = 5) -> datetime:
    return datetime(2026, 10, day, hour, minute, tzinfo=ZONE)


class Phones:
    """The Home Assistant app's side: which phones take notifications, and what each was sent."""

    def __init__(self) -> None:
        self.silent: set[str] = set()
        self.gone: set[str] = set()
        self.sent: list[SimpleNamespace] = []

    async def async_get_actions(self, hass: HomeAssistant, device_id: str) -> list[dict[str, str]]:
        return [] if device_id in self.silent | self.gone else [{"type": "notify"}]

    async def async_call_action_from_config(self, hass, config: dict, variables: dict, context) -> None:
        assert config["domain"] == "mobile_app" and config["type"] == "notify"
        if config["device_id"] in self.gone:
            raise HomeAssistantError("no such phone")
        said = {key: config.get(key) for key in ("title", "message", "data")}
        self.sent.append(SimpleNamespace(phone=config["device_id"], **said))

    def take(self) -> list[tuple[str | None, str]]:
        """The notifications since the last call."""
        said = [(n.title, n.message) for n in self.sent]
        self.sent.clear()
        return said


@pytest.fixture
def phones(hass: HomeAssistant):
    app = Phones()
    hass.config.components.add("mobile_app")
    with patch("custom_components.boreale.alerts.async_get_device_automation_platform", AsyncMock(return_value=app)):
        yield app


def add_phone(hass: HomeAssistant, name: str) -> str:
    entry = MockConfigEntry(domain="mobile_app", title=name, data={"webhook_id": name})
    entry.add_to_hass(hass)
    registry = dr.async_get(hass)
    return registry.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("mobile_app", name)}, name=name
    ).id


class House:
    """A console, its state, and the time."""

    def __init__(self, hass: HomeAssistant, state: dict, freezer: FrozenDateTimeFactory, phones: Phones) -> None:
        self.hass, self.state, self.freezer, self.phones = hass, state, freezer, phones
        state["link"] |= {"policy": "auto", "remote_timer_writes": True}
        state["console"]["read_only"] = False

    async def say(
        self, *, playing: bool = True, left: int | None = 60, blocked: str | None = None, **timer: Any
    ) -> None:
        """The console publishes its state, now."""
        now = dt_util.now()
        self.state |= {"ts": int(now.timestamp()), "local_date": now.date().isoformat()}
        self.state["activity_today"]["now_playing"] = {"app_id": GAME, "since": 0} if playing else None
        self.state["timer"] |= {
            "remaining_min": left,
            "limit_reached": blocked is not None,
            "blocked_by": blocked,
            **timer,
        }
        publish(self.hass, "state", self.state)
        await self.settle()

    async def until(self, when: datetime) -> None:
        self.freezer.move_to(when)
        async_fire_time_changed(self.hass, when)
        await self.settle()

    async def settle(self) -> None:
        await self.hass.async_block_till_done(wait_background_tasks=True)

    async def press(self, action: str) -> None:
        self.hass.bus.async_fire("mobile_app_notification_action", {"action": action})
        await self.settle()

    def button(self) -> str:
        """The last notification's button."""
        [action] = self.phones.sent[-1].data["actions"]
        assert action["title"] == "+15 min"
        assert action["authenticationRequired"] is True  # not from the lock screen of a phone lying around
        return action["action"]


@pytest.fixture
async def house(hass: HomeAssistant, mqtt_mock, entry: MockConfigEntry, state: dict, phones, freezer, request):
    """A console at four in the afternoon, a game on, an hour left, bedtime at 21:30; one phone, every alert."""
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to(at(16))
    alerts = {"phones": [add_phone(hass, "Pixel")], "when": ALL, "before": 10, "minutes": 15}
    alerts |= getattr(request, "param", {})
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_ALERTS: alerts})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    house = House(hass, state, freezer, phones)
    publish(hass, "availability", "online", retain=True)
    publish(hass, "names", {"schema": 1, "games": {GAME: "Moonhop Odyssey"}, "accounts": {}})
    await house.say()
    assert phones.sent == []
    yield house
    if entry.state is ConfigEntryState.LOADED:
        assert await hass.config_entries.async_unload(entry.entry_id)


LEFT = ("Salon: 10 min left", "Moonhop Odyssey · Play ends at 17:00")
UP = ("Salon: time is up", "Moonhop Odyssey · The day's limit is reached")


async def test_time_almost_up(house: House) -> None:
    await house.until(at(16, 49))
    assert house.phones.take() == []
    await house.until(at(16, 50))
    [sent] = house.phones.sent
    assert (sent.title, sent.message) == LEFT
    assert sent.data["tag"] == f"boreale_{CONSOLE_ID}" and sent.data["channel"] == "Play time"
    assert sent.data["push"] == {"interruption-level": "time-sensitive"} and sent.data["priority"] == "high"
    house.button()
    assert "url" not in sent.data  # no Boréale dashboard to open
    house.phones.take()
    # Told once: the minutes that follow, and one that comes back by rounding, say nothing.
    for minute, left in ((51, 9), (52, 9), (53, 8)):
        await house.until(at(16, minute))
        await house.say(left=left)
    # Nor does a pause, which moves the end.
    await house.say(playing=False, left=7)
    await house.until(at(17, 40))
    await house.say(left=7)
    assert house.phones.take() == []


async def test_more_time_given_elsewhere(house: House) -> None:
    """The notification that is no longer true goes, and the next end is told too."""
    await house.until(at(16, 50))
    house.phones.take()
    await house.until(at(16, 55))
    await house.say(left=35)
    [cleared] = house.phones.sent
    assert cleared.message == "clear_notification" and cleared.data == {"tag": f"boreale_{CONSOLE_ID}"}
    house.phones.take()
    await house.until(at(17, 20))
    assert house.phones.take() == [("Salon: 10 min left", "Moonhop Odyssey · Play ends at 17:30")]
    # Five minutes, still under the ten: the notification follows, without a sound.
    await house.until(at(17, 25))
    await house.say(left=5)
    await house.until(at(17, 26))
    await house.say(left=9)
    assert house.phones.sent[-1].data["alert_once"] is True and "priority" not in house.phones.sent[-1].data
    assert house.phones.take() == [("Salon: 9 min left", "Moonhop Odyssey · Play ends at 17:35")]


async def test_the_next_day_starts_over(house: House) -> None:
    await house.until(at(16, 50))
    house.phones.take()
    await house.until(at(16, 0, day=6))
    await house.say(left=8)  # a day that starts with less than the ten minutes
    assert house.phones.take() == [("Salon: 8 min left", "Moonhop Odyssey · Play ends at 16:08")]


async def test_bedtime_comes_first(house: House) -> None:
    """Extra time does not move bedtime: no button."""
    await house.until(at(21))
    await house.say(left=60)
    await house.until(at(21, 20))
    assert "actions" not in house.phones.sent[-1].data
    assert house.phones.take() == [("Salon: 10 min left", "Moonhop Odyssey · Bedtime is at 21:30")]


async def test_time_up(house: House) -> None:
    await house.until(at(16, 50))
    await house.until(at(17))
    house.phones.take()
    await house.say(playing=False, left=0, blocked="limit")
    house.button()
    assert house.phones.take() == [UP]
    await house.say(playing=False, left=0, blocked="limit")
    assert house.phones.take() == []
    await house.say(playing=False, left=30)  # time given on the console: the notification goes
    assert house.phones.take() == [(None, "clear_notification")]


async def test_a_block_that_interrupts_nobody(house: House) -> None:
    await house.say(playing=False)
    await house.until(at(16, 30))
    await house.say(playing=False, left=0, blocked="limit")
    assert house.phones.take() == []


async def test_blocked_at_bedtime(house: House) -> None:
    await house.until(at(21, 29))
    await house.say(left=60)
    house.phones.take()
    await house.until(at(21, 30))
    await house.say(playing=False, blocked="bedtime")
    assert "actions" not in house.phones.sent[-1].data
    assert house.phones.take() == [("Salon: it is bedtime", "Moonhop Odyssey · Games again at 06:00")]
    await house.say(blocked="bedtime")
    await house.until(at(21, 40))
    assert house.phones.take() == []
    await house.until(at(6, 0, day=6))
    await house.say(playing=False)
    assert house.phones.take() == [(None, "clear_notification")]


async def test_blocked_at_bedtime_without_a_wake_up_time(house: House) -> None:
    await house.until(at(21, 30))
    await house.say(playing=True, bedtime={"enabled": True, "start": "21:30:00", "end": None})
    house.phones.take()
    await house.say(blocked="bedtime")
    assert house.phones.take() == [("Salon: it is bedtime", "Moonhop Odyssey · Games are blocked")]


async def test_still_playing_after_bedtime(house: House) -> None:
    """The play timer is off: nothing blocks, so bedtime is worth telling."""
    await house.until(at(21, 25))
    await house.say(enabled=False)
    await house.until(at(21, 31))
    assert house.phones.take() == []
    await house.until(at(21, 32))
    assert house.phones.take() == [("Salon: it is bedtime", "Moonhop Odyssey · The game is still on")]
    await house.until(at(1, day=6))
    await house.say(enabled=False)
    assert house.phones.take() == []  # once a night
    await house.until(at(2, day=7))
    await house.say(enabled=False)
    assert len(house.phones.take()) == 1  # the next one, a game started long after midnight


async def test_asleep(house: House) -> None:
    """A console asleep: nobody plays, whatever its last state says; and what it says first is not news."""
    publish(house.hass, "availability", "offline")
    await house.until(at(16, 55))
    publish(house.hass, "availability", "online")
    await house.settle()
    assert house.phones.take() == []  # its state is still the one from before
    await house.say(blocked="limit", left=0)
    assert house.phones.take() == []
    await house.say(left=30)
    await house.until(at(17, 15))
    assert len(house.phones.take()) == 1


@pytest.mark.parametrize("state_first", [True, False])
async def test_asleep_since_before_home_assistant_started(house: House, state_first: bool) -> None:
    """The console went to sleep in the middle of a game, then Home Assistant restarted: the retained state is
    still an old one when the console wakes up after bedtime, before it says anything new."""
    hass = house.hass
    [entry] = hass.config_entries.async_entries(DOMAIN)
    assert await hass.config_entries.async_reload(entry.entry_id)
    retained = [("state", house.state), ("availability", "offline")]
    for sub, payload in retained if state_first else reversed(retained):
        publish(hass, sub, payload, retain=True)
        await house.settle()
    await house.until(at(22))
    publish(hass, "availability", "online")
    await house.settle()
    assert house.phones.take() == []
    await house.say(playing=False, blocked="bedtime")
    assert house.phones.take() == []


async def test_started_beside_a_console_that_plays(house: House) -> None:
    """Home Assistant restarted while somebody plays: the retained state is the present one."""
    hass = house.hass
    [entry] = hass.config_entries.async_entries(DOMAIN)
    assert await hass.config_entries.async_reload(entry.entry_id)
    publish(hass, "state", house.state, retain=True)
    publish(hass, "availability", "online", retain=True)
    await house.settle()
    await house.until(at(16, 50))
    assert len(house.phones.take()) == 1


@pytest.mark.parametrize("house", [{"when": []}], indirect=True)
async def test_no_alert_chosen(house: House) -> None:
    await house.until(at(16, 50))
    await house.say(blocked="limit", left=0)
    await house.say(blocked="bedtime", left=0)
    await house.say(enabled=False)
    await house.until(at(21, 40))
    assert house.phones.take() == []


async def test_two_phones_one_gone(house: House, entry: MockConfigEntry) -> None:
    gone, other = "removed", add_phone(house.hass, "iPhone")
    house.phones.gone.add(gone)
    alerts = {**entry.options[CONF_ALERTS], "phones": [gone, other]}
    house.hass.config_entries.async_update_entry(entry, options={CONF_ALERTS: alerts})
    await house.hass.config_entries.async_reload(entry.entry_id)
    publish(house.hass, "availability", "online")
    await house.say(left=10)
    assert [n.phone for n in house.phones.sent] == [other]


# ---- the button ----


def _given(mqtt_mock) -> list[str]:
    calls = [c.args for c in mqtt_mock.async_publish.call_args_list]
    return [payload for topic, payload, *_ in calls if topic == f"{BASE}/add_bonus_time/set"]


def _answer(house: House, **answer: Any) -> Any:
    """The console answers the order as soon as it is sent."""

    async def answered(self: Any, key: str, payload: str) -> None:
        publish(house.hass, "event", {"schema": 1, "entity": key, "payload": payload, **answer})

    return patch.multiple("custom_components.boreale.coordinator", ORDER_TIMEOUT=5), patch(
        "custom_components.boreale.coordinator.PlayGuardConsole.async_send", answered
    )


async def _press_answered(house: House, **answer: Any) -> tuple[str | None, str]:
    button = house.button()
    house.phones.take()
    wait, send = _answer(house, **answer)
    with wait, send:
        await house.press(button)
    assert house.phones.sent[-1].data["alert_once"] is True
    [said] = house.phones.take()
    return said


async def test_extra_time(house: House) -> None:
    await house.until(at(16, 50))
    said = await _press_answered(house, event_type="command_applied")
    assert said == ("Salon: 15 min more", "Play ends at 17:15")
    await house.say(left=25)
    assert house.phones.take() == []  # what the phones show is true: nothing to clear
    await house.until(at(17, 5))
    assert len(house.phones.take()) == 1


async def test_extra_time_up_to_bedtime(house: House) -> None:
    await house.until(at(21, 10))
    await house.say(left=10)
    said = await _press_answered(house, event_type="command_applied")
    assert said == ("Salon: 15 min more", "Play ends at 21:30")


async def test_extra_time_without_bedtime(house: House) -> None:
    await house.say(left=10, bedtime={"enabled": False})
    said = await _press_answered(house, event_type="command_applied")
    assert said == ("Salon: 15 min more", "Play ends at 16:25")


async def test_extra_time_once_it_is_up(house: House) -> None:
    await house.say(left=0, blocked="limit")
    assert await _press_answered(house, event_type="command_applied") == ("Salon: 15 min more", "Play can go on")


async def test_extra_time_to_confirm(house: House) -> None:
    await house.say(left=10)
    said = await _press_answered(house, event_type="command_waiting")
    assert said == ("Salon", "Sent, to be accepted on the console")


async def test_extra_time_refused(house: House) -> None:
    await house.say(left=10)
    said = await _press_answered(house, event_type="command_rejected", reason="busy")
    assert said == ("Salon", "Salon refused this order: PlayGuard could not do it now, try again.")


async def test_extra_time_that_cannot_be_sent(house: House) -> None:
    await house.say(left=10)
    button = house.button()
    house.phones.take()
    with patch("custom_components.boreale.coordinator.mqtt.async_publish", side_effect=HomeAssistantError("no broker")):
        await house.press(button)
    assert house.phones.take() == [("Salon", "no broker")]


async def test_the_button_works_once(house: House, mqtt_mock) -> None:
    """Two parents press it: fifteen minutes, not thirty. The console asleep gets them when it wakes up."""
    await house.until(at(16, 50))
    button = house.button()
    house.phones.take()
    publish(house.hass, "availability", "offline")
    await house.press(button)
    await house.press(button)
    assert len(_given(mqtt_mock)) == 1
    assert house.phones.take() == [("Salon", "Sent, applied when the console wakes up")]


async def test_a_button_too_old(house: House, mqtt_mock) -> None:
    await house.until(at(16, 50))
    button = house.button()
    house.phones.take()
    await house.until(at(18))
    await house.press(button)
    assert _given(mqtt_mock) == []
    assert house.phones.take() == [("Salon", "This notification is too old: no time was added")]


@pytest.mark.parametrize(
    "action",
    [
        None,
        "PLAYGUARD_MORE_x",
        "BOREALE_MORE_00000000_15_0",
        f"BOREALE_MORE_{CONSOLE_ID}_15",
        f"BOREALE_MORE_{CONSOLE_ID}_x_0",
        f"BOREALE_MORE_{CONSOLE_ID}_1440_0",
    ],
)
async def test_other_buttons(house: House, mqtt_mock, action: Any) -> None:
    await house.press(action)
    assert _given(mqtt_mock) == [] and house.phones.take() == []


async def test_no_button_when_the_console_refuses_orders(house: House) -> None:
    house.state["link"]["remote_timer_writes"] = False
    await house.say(left=10)
    assert "actions" not in house.phones.sent[-1].data


async def test_it_opens_the_dashboard(house: House) -> None:
    assert await async_setup_component(house.hass, "lovelace", {})
    ours = Mock(async_load=AsyncMock(return_value={"strategy": {"type": "custom:boreale"}}))
    house.hass.data[LOVELACE_DATA].dashboards["family"] = ours
    await house.say(left=10)
    data = house.phones.sent[-1].data
    assert data["url"] == data["clickAction"] == "/family"


async def test_the_clock(hass: HomeAssistant) -> None:
    evening, morning = at(21, 5), at(0, 30).time()
    await hass.config.async_set_time_zone("Europe/Paris")
    assert (clock(hass, evening), clock(hass, morning)) == ("21:05", "00:30")
    hass.config.country = "US"
    assert (clock(hass, evening), clock(hass, morning)) == ("9:05 PM", "12:30 AM")
    hass.config.language = "es-419"
    assert clock(hass, evening) == "21:05"


# ---- choosing the phones ----


def _suggested(result: dict) -> dict[str, Any]:
    return {str(key): (key.description or {}).get("suggested_value") for key in result["data_schema"].schema}


async def _alerts_form(hass: HomeAssistant, entry: MockConfigEntry) -> Any:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    return await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "alerts"})


async def test_options(hass: HomeAssistant, setup, phones: Phones) -> None:
    mine, silent = add_phone(hass, "Pixel"), add_phone(hass, "Old")
    phones.silent.add(silent)
    form = await _alerts_form(hass, setup)
    assert form["step_id"] == "alerts" and form["description_placeholders"] == {"note": ""}
    typed = {"phones": [mine, silent], "when": ["bedtime", "time_left"], "before": 20.0, "minutes": 30.0}
    configure = hass.config_entries.options.async_configure
    form = await configure(form["flow_id"], typed)
    assert form["errors"] == {"phones": "phone_silent"}
    assert _suggested(form)["phones"] == [mine, silent]
    done = await configure(form["flow_id"], {**typed, "phones": [mine]})
    assert done["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done(wait_background_tasks=True)
    kept = {"phones": [mine], "when": ["time_left", "bedtime"], "before": 20, "minutes": 30}
    assert setup.options == {CONF_TAKE_OVER: True, CONF_ALERTS: kept}
    assert phones.take() == [("Salon", "This phone will be told when play time runs out.")]
    # Again: a phone already chosen is not told a second time, one removed since is not proposed.
    form = await _alerts_form(hass, setup)
    assert _suggested(form) == kept
    phones.gone.add(mine)
    assert _suggested(await _alerts_form(hass, setup))["phones"] == []
    phones.gone.clear()
    await configure(form["flow_id"], {**typed, "phones": [mine]})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert phones.take() == []
    # The other settings leave them alone.
    menu = await hass.config_entries.options.async_init(setup.entry_id)
    form = await configure(menu["flow_id"], {"next_step_id": "settings"})
    await configure(form["flow_id"], {CONF_TAKE_OVER: False, "keep_values_asleep": True, "notify_refused": True})
    await hass.async_block_till_done()
    assert setup.options[CONF_ALERTS] == kept and setup.options[CONF_TAKE_OVER] is False


async def test_options_say_what_is_missing(hass: HomeAssistant, setup, state: dict) -> None:
    form = await _alerts_form(hass, setup)
    assert "Install the Home Assistant app" in form["description_placeholders"]["note"]


async def test_options_say_why_there_is_no_button(hass: HomeAssistant, setup, state: dict, phones: Phones) -> None:
    add_phone(hass, "Pixel")
    state["link"]["remote_timer_writes"] = False
    publish(hass, "state", state)
    note = (await _alerts_form(hass, setup))["description_placeholders"]["note"]
    assert "no button. Orders may not change the play timer" in note


async def test_options_of_an_entry_not_loaded(hass: HomeAssistant, entry: MockConfigEntry, phones: Phones) -> None:
    entry.add_to_hass(hass)
    # Migrated once: Home Assistant 2027.1 opens no options for an entry that may still have to be.
    hass.config_entries.async_update_entry(entry, minor_version=PlayGuardConfigFlow.MINOR_VERSION)
    mine = add_phone(hass, "Pixel")
    form = await _alerts_form(hass, entry)
    typed = {"phones": [mine], "when": ALL, "before": 10, "minutes": 15}
    await hass.config_entries.options.async_configure(form["flow_id"], typed)
    assert [title for title, _ in phones.take()] == ["Salon"]


async def test_set_up_with_a_phone(hass: HomeAssistant, mqtt_mock, phones: Phones) -> None:
    """Adding a console asks who is told, once a phone has the app; and says so on it."""
    mine = add_phone(hass, "Pixel")
    phones.silent.add(mine)
    form, asked = await _discover_until_alerts(hass)
    assert asked["errors"] == {} and set(_suggested(asked).values()) == {None}
    configure = hass.config_entries.flow.async_configure
    typed = {"phones": [mine], "when": ALL, "before": 10, "minutes": 15}
    assert (await configure(asked["flow_id"], typed))["errors"] == {"phones": "phone_silent"}
    phones.silent.clear()
    done = await configure(asked["flow_id"], typed)
    assert done["type"] is FlowResultType.CREATE_ENTRY and done["description"] == "ready"
    assert done["options"] == {CONF_TAKE_OVER: True, CONF_ALERTS: typed}
    await hass.async_block_till_done(wait_background_tasks=True)
    assert phones.take() == [("Salon", "This phone will be told when play time runs out.")]


async def _discover_until_alerts(hass: HomeAssistant) -> tuple[Any, Any]:
    add_phone(hass, "Other")
    form = await _discover_form(hass)
    asked = await hass.config_entries.flow.async_configure(form["flow_id"], {})
    assert asked["step_id"] == "alerts"
    return form, asked


async def _discover_form(hass: HomeAssistant) -> Any:
    from .test_config_flow import _discover_new

    return await _discover_new(hass)


async def test_set_up_without_choosing_one(hass: HomeAssistant, mqtt_mock, phones: Phones) -> None:
    _, asked = await _discover_until_alerts(hass)
    done = await hass.config_entries.flow.async_configure(asked["flow_id"], {"before": 10, "minutes": 15})
    assert done["description"] == "playguard"  # how to do it later
    assert done["options"][CONF_ALERTS]["phones"] == [] and phones.take() == []


async def test_set_up_without_playguard(hass: HomeAssistant, mqtt_mock, phones: Phones) -> None:
    """Pulka alone has no play time to tell about: nothing is asked, then or later."""
    add_phone(hass, "Pixel")
    form = await _discover_system(hass, None)
    done = await hass.config_entries.flow.async_configure(form["flow_id"], {})
    assert done["type"] is FlowResultType.CREATE_ENTRY and done["description"] == "ready"


async def test_the_phones_of_the_first_console_are_proposed(hass: HomeAssistant, mqtt_mock, phones: Phones) -> None:
    chosen = {"phones": ["a phone"], "when": ["time_up"], "before": 20, "minutes": 30}
    MockConfigEntry(
        domain=DOMAIN, unique_id="b1b2c3d4", data={"console_id": "b1b2c3d4"}, options={CONF_ALERTS: chosen}
    ).add_to_hass(hass)
    add_phone(hass, "Pixel")
    menu = await _discover_form(hass)
    form = await hass.config_entries.flow.async_configure(menu["flow_id"], {"next_step_id": "confirm"})
    asked = await hass.config_entries.flow.async_configure(form["flow_id"], {})
    assert _suggested(asked) == chosen
