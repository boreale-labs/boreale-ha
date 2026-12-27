"""The maintenance of a Lantern bridge, through its own API: the options, the sensor, the two actions."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import aiohttp
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import CONF_TOKEN, CONF_URL
from homeassistant.core import Context, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized, UnknownUser
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import probatio
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.boreale import bridge_maintenance
from custom_components.boreale.bridge import GONE_AFTER
from custom_components.boreale.bridge_maintenance import MAX_ANSWER, bridge_address
from custom_components.boreale.const import CONF_BRIDGE_API, CONF_BRIDGE_ID, CONF_KIND, DOMAIN, KIND_BRIDGE
from custom_components.boreale.diagnostics import async_get_config_entry_diagnostics

from .test_bridge import STATE, UID, _entry, _issues, _publish

URL = "http://bridge.example.org:8080"
API = f"{URL}/api/bridge/v1"
OPTIONS = {CONF_BRIDGE_API: {CONF_URL: URL, CONF_TOKEN: "lbr_first"}}
RIGHTS = ["status.read", "maintenance.write"]
NONE = {"schema": 1, "state": "none", "downloads": 0}
SENSOR = f"bridge_{UID}_bridge_maintenance"
WAITING = f"bridge_{UID}_bridge_waiting"
QUIET = {"schema": 1, "mode": "auto", "open": False, "downloading": 0, "waiting": 0, "least": 4_000_000}


def _at(**ahead: float) -> str:
    return (dt_util.utcnow() + timedelta(**ahead)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _active(**changes: Any) -> dict[str, Any]:
    end = _at(hours=2)
    return {
        "schema": 1,
        "state": "active",
        "start": _at(minutes=-1),
        "end": end,
        "over": end,
        "resume": True,
        "grace_minutes": 15,
        "text": "A larger disk.",
        "downloads": 3,
        **changes,
    }


@pytest.fixture(autouse=True)
def at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bridge_maintenance, "SETTLE", 0)


async def _settle(hass: HomeAssistant) -> None:
    await hass.async_block_till_done(wait_background_tasks=True)


async def _set_up(
    hass: HomeAssistant,
    aioclient_mock,
    doc: dict | None = None,
    state: dict = STATE,
    line: dict[str, Any] | None = None,
    **answer: Any,
) -> MockConfigEntry:
    """A bridge with its API in the options."""
    aioclient_mock.get(f"{API}/maintenance", **(answer or {"json": doc or NONE}))
    aioclient_mock.get(f"{API}/queue", **(line or {"json": QUIET}))
    entry = _entry()
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options=OPTIONS)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _settle(hass)
    _publish(hass, "availability", "online", retain=True)
    _publish(hass, "state", state, retain=True)
    await _settle(hass)
    return entry


def _again(aioclient_mock, doc: dict | None = None, **answer: Any) -> None:
    """What the bridge says from now on."""
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{API}/maintenance", **(answer or {"json": doc}))
    aioclient_mock.get(f"{API}/queue", json=QUIET)


async def _minute(hass: HomeAssistant, seconds: float = 61) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await _settle(hass)


def _sensor(hass: HomeAssistant):
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, SENSOR)
    return hass.states.get(entity_id) if entity_id else None


# -- the options --


@pytest.mark.parametrize(
    ("typed", "address"),
    [
        ("http://bridge.example.org:8080", URL),
        (" bridge.example.org:8080/ ", URL),
        (f"{URL}/admin/maintenance?x=1#y", URL),
        (f"{URL}/api/bridge/v1/", URL),
        ("https://example.org/games/admin", "https://example.org/games"),
        ("ftp://example.org", None),
        ("http://me:secret@example.org", None),
        ("http://", None),
        ("http://example.org:port", None),
        ("", None),
    ],
)
def test_the_address_is_found_in_what_is_typed(typed: str, address: str | None) -> None:
    assert bridge_address(typed) == address


def _waiting(hass: HomeAssistant):
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, WAITING)
    return hass.states.get(entity_id) if entity_id else None


def _good(aioclient_mock, base: str = API, name: str = "Shelf") -> None:
    aioclient_mock.get(f"{base}/token", json={"schema": 1, "rights": RIGHTS})
    aioclient_mock.get(f"{base}/status", json={"schema": 1, "name": name})
    aioclient_mock.get(f"{base}/maintenance", json=NONE)
    aioclient_mock.get(f"{base}/queue", json=QUIET)


async def _plain(hass: HomeAssistant) -> MockConfigEntry:
    """A bridge without its API."""
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _settle(hass)
    _publish(hass, "state", STATE, retain=True)
    await _settle(hass)
    return entry


async def _configure(hass: HomeAssistant, entry: MockConfigEntry, **typed: str):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "maintenance"
    result = await hass.config_entries.options.async_configure(result["flow_id"], typed)
    await _settle(hass)
    return result


async def test_nothing_is_there_until_it_is_asked_for(hass: HomeAssistant, mqtt_mock, aioclient_mock) -> None:
    await _plain(hass)
    assert _sensor(hass) is None
    assert aioclient_mock.call_count == 0


async def test_an_address_and_a_token_bring_the_sensor_and_no_address_takes_it_away(
    hass: HomeAssistant, mqtt_mock, aioclient_mock
) -> None:
    entry = await _plain(hass)
    _good(aioclient_mock)
    result = await _configure(hass, entry, url="bridge.example.org:8080/admin", token=" lbr_first ")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == OPTIONS
    assert _sensor(hass).state == "none"
    assert _waiting(hass).state == "0"
    assert aioclient_mock.mock_calls[0][3]["Authorization"] == "Bearer lbr_first"

    # Opened again, the form has the address and never the token.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    shown = {str(key): (key.description or {}).get("suggested_value") for key in result["data_schema"].schema}
    assert shown == {"url": URL, "token": None}
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"url": URL})
    assert result["type"] is FlowResultType.CREATE_ENTRY and entry.options == OPTIONS

    await _configure(hass, entry)
    assert entry.options == {}
    assert _sensor(hass) is None
    assert _waiting(hass) is None


async def test_the_token_kept_is_never_sent_to_another_address(hass: HomeAssistant, mqtt_mock, aioclient_mock) -> None:
    entry = await _set_up(hass, aioclient_mock)
    calls = aioclient_mock.call_count
    result = await _configure(hass, entry, url="http://elsewhere.example.org")
    assert result["errors"] == {"token": "token_needed"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"url": "ftp://x", "token": "t"})
    assert result["errors"] == {"url": "invalid_url"}
    assert aioclient_mock.call_count == calls


@pytest.mark.parametrize(
    ("token", "status", "maintenance", "error"),
    [
        ({"exc": aiohttp.ClientConnectionError()}, {}, {}, "cannot_connect"),
        ({"exc": TimeoutError()}, {}, {}, "cannot_connect"),
        ({"status": 401, "json": {"detail": "No such token."}}, {}, {}, "invalid_auth"),
        ({"status": 404}, {}, {}, "api_off"),
        ({"status": 302, "headers": {"Location": "https://example.org"}}, {}, {}, "api_off"),
        ({"text": "<html>a router</html>"}, {}, {}, "api_off"),
        ({"text": "[]"}, {}, {}, "api_off"),
        ({"text": " " * (MAX_ANSWER + 1)}, {}, {}, "api_off"),
        ({"status": 403, "json": {"detail": "On the local network only."}}, {}, {}, "refused"),
        ({"json": {"schema": 2, "rights": RIGHTS}}, {}, {}, "newer_api"),
        ({"json": {"schema": 1, "rights": RIGHTS[:1]}}, {}, {}, "missing_rights"),
        ({"json": {"schema": 1}}, {}, {}, "missing_rights"),
        ({"json": {"schema": 1, "rights": RIGHTS}}, {"json": {"schema": 1, "name": "Attic"}}, {}, "other_bridge"),
        (
            {"json": {"schema": 1, "rights": RIGHTS}},
            {"json": {"schema": 1, "name": "Shelf"}},
            {"status": 404},  # a bridge from before the maintenance
            "api_off",
        ),
    ],
)
async def test_what_does_not_work_is_said_and_kept_nowhere(
    hass: HomeAssistant, mqtt_mock, aioclient_mock, token: dict, status: dict, maintenance: dict, error: str
) -> None:
    entry = await _plain(hass)
    for path, answer in (("token", token), ("status", status), ("maintenance", maintenance)):
        aioclient_mock.get(f"{API}/{path}", **answer)
    result = await _configure(hass, entry, url=URL, token="lbr_first")
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": error}
    assert entry.options == {}


async def test_a_bridge_not_heard_yet_is_not_compared(hass: HomeAssistant, mqtt_mock, aioclient_mock) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    _good(aioclient_mock, name="Attic")
    result = await _configure(hass, entry, url=URL, token="lbr_first")
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_a_token_that_is_over_is_asked_for_again(hass: HomeAssistant, mqtt_mock, aioclient_mock) -> None:
    entry = await _set_up(hass, aioclient_mock, status=401, json={"detail": "This token has expired."})
    assert entry.state is ConfigEntryState.LOADED  # the rest of the bridge goes on
    assert _sensor(hass).state == "unavailable"
    [flow] = hass.config_entries.flow.async_progress()
    assert flow["context"]["source"] == SOURCE_REAUTH and flow["step_id"] == "reauth_confirm"

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{API}/token", status=401)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"token": "lbr_wrong"})
    assert result["errors"] == {"base": "invalid_auth"}
    assert result["description_placeholders"]["url"] == URL

    aioclient_mock.clear_requests()
    _good(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"token": "lbr_second"})
    await _settle(hass)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_successful"
    assert entry.options == {CONF_BRIDGE_API: {CONF_URL: URL, CONF_TOKEN: "lbr_second"}}
    assert _sensor(hass).state == "none"


# -- the sensor --


async def test_the_sensor_says_what_is_planned_and_under_way(hass: HomeAssistant, mqtt_mock, aioclient_mock) -> None:
    await _set_up(hass, aioclient_mock)
    state = _sensor(hass)
    assert state.state == "none" and state.attributes["options"] == ["none", "planned", "active"]
    assert "start" not in state.attributes

    planned = _active(state="planned", start=_at(hours=1), downloads=0)
    del planned["end"]  # without one, it is over after a day
    _again(aioclient_mock, planned)
    await _minute(hass)
    state = _sensor(hass)
    assert state.state == "planned"
    assert state.attributes["start"] == dt_util.parse_datetime(planned["start"])
    assert state.attributes["end"] is None
    assert state.attributes["latest_end"] == dt_util.parse_datetime(planned["over"])

    _again(aioclient_mock, _active())
    await _minute(hass)
    state = _sensor(hass)
    assert state.state == "active"
    assert state.attributes["downloads"] == 3 and state.attributes["automatic_end"] is True
    assert "A larger disk." not in str(state.attributes)

    _again(aioclient_mock, _active(state="paused"))  # a state a newer bridge would add
    await _minute(hass)
    assert _sensor(hass).state == "unknown"

    _again(aioclient_mock, status=503)
    await _minute(hass)
    assert _sensor(hass).state == "unavailable"


async def test_a_line_of_the_journal_has_it_read_at_once(hass: HomeAssistant, mqtt_mock, aioclient_mock) -> None:
    await _set_up(hass, aioclient_mock)
    _again(aioclient_mock, _active())
    _publish(hass, "event", {"schema": 1, "ts": 1, "kind": "scan", "subject": "", "detail": ""})
    await _settle(hass)
    assert aioclient_mock.call_count == 0
    _publish(hass, "event", {"schema": 1, "ts": 1, "kind": "maintenance_started", "subject": "", "detail": ""})
    await _settle(hass)
    assert _sensor(hass).state == "active"
    journal = er.async_get(hass).async_get_entity_id("event", DOMAIN, f"bridge_{UID}_bridge_journal")
    assert hass.states.get(journal).attributes["event_type"] == "maintenance_started"


# -- the repairs held back --


async def test_a_source_that_does_not_answer_is_no_news_during_one(
    hass: HomeAssistant, mqtt_mock, aioclient_mock
) -> None:
    await _set_up(hass, aioclient_mock, _active())
    assert not [issue for issue in _issues(hass) if "bridge_source" in issue]
    _again(aioclient_mock, NONE)
    await _minute(hass)
    assert [issue for issue in _issues(hass) if "bridge_source" in issue]


async def test_a_bridge_gone_during_one_is_waited_for(hass: HomeAssistant, mqtt_mock, aioclient_mock, freezer) -> None:
    await _set_up(hass, aioclient_mock, _active())
    _publish(hass, "availability", "offline")
    await _settle(hass)
    _again(aioclient_mock, exc=aiohttp.ClientConnectionError())
    issue = (DOMAIN, f"bridge_gone_{UID}")

    async def later(seconds: float) -> None:
        freezer.tick(seconds)
        async_fire_time_changed(hass)
        await _settle(hass)

    await later(GONE_AFTER + 1)
    assert issue not in ir.async_get(hass).issues
    await later(3600)
    assert issue not in ir.async_get(hass).issues
    await later(3600 + GONE_AFTER)
    assert issue in ir.async_get(hass).issues


# -- the actions --


async def _call(hass: HomeAssistant, action: str, context: Context | None = None, **data: Any) -> None:
    await hass.services.async_call(DOMAIN, action, data, blocking=True, context=context)


async def test_one_is_begun_with_what_was_chosen(hass: HomeAssistant, mqtt_mock, aioclient_mock) -> None:
    await _set_up(hass, aioclient_mock)
    aioclient_mock.put(f"{API}/maintenance", json=_active())
    await _call(hass, "start_maintenance")
    method, url, body, _ = aioclient_mock.mock_calls[-1]
    assert (method, str(url), body) == ("PUT", f"{API}/maintenance", {"resume": True})
    assert _sensor(hass).state == "active"  # the answer says it: nothing is awaited

    await hass.config.async_set_time_zone("Europe/Paris")
    await _call(
        hass,
        "start_maintenance",
        start="2027-01-08 21:30:00",
        duration={"hours": 1, "minutes": 30},
        message=" A larger\ndisk. ",
        automatic_end=False,
        finish_downloads={"minutes": 0},
    )
    assert aioclient_mock.mock_calls[-1][2] == {
        "resume": False,
        "start": "2027-01-08T20:30:00Z",
        "minutes": 90,
        "text": "A larger disk.",
        "grace_minutes": 0,
    }


async def test_it_is_ended(hass: HomeAssistant, mqtt_mock, aioclient_mock) -> None:
    await _set_up(hass, aioclient_mock, _active())
    aioclient_mock.delete(f"{API}/maintenance", json=NONE)
    await _call(hass, "end_maintenance")
    assert _sensor(hass).state == "none"


@pytest.mark.parametrize(
    "data", [{"message": "é" * 300}, {"duration": {"seconds": 5}}, {"duration": {"days": 8}}, {"finish_downloads": 1e6}]
)
async def test_what_the_bridge_would_not_take_is_refused_here(
    hass: HomeAssistant, mqtt_mock, aioclient_mock, data: dict
) -> None:
    await _set_up(hass, aioclient_mock)
    with pytest.raises(probatio.Invalid):
        await _call(hass, "start_maintenance", **data)


@pytest.mark.parametrize(
    ("answer", "key"),
    [
        ({"status": 400, "json": {"detail": "The start is past."}}, "bridge_refused"),
        ({"exc": aiohttp.ClientConnectionError()}, "bridge_unreachable"),
        ({"status": 401}, "bridge_token_refused"),
    ],
)
async def test_a_refusal_is_said(hass: HomeAssistant, mqtt_mock, aioclient_mock, answer: dict, key: str) -> None:
    await _set_up(hass, aioclient_mock)
    aioclient_mock.put(f"{API}/maintenance", **answer)
    with pytest.raises(HomeAssistantError) as refused:
        await _call(hass, "start_maintenance")
    assert refused.value.translation_key == key
    if key == "bridge_refused":
        assert refused.value.translation_placeholders == {"name": "Shelf", "reason": "The start is past."}
    await _settle(hass)
    asked = [flow["context"]["source"] for flow in hass.config_entries.flow.async_progress()]
    assert asked == ([SOURCE_REAUTH] if key == "bridge_token_refused" else [])


async def test_the_bridge_is_the_one_named_or_the_only_one(hass: HomeAssistant, mqtt_mock, aioclient_mock) -> None:
    assert await async_setup_component(hass, DOMAIN, {})

    async def refused(**data: Any) -> str | None:
        with pytest.raises(ServiceValidationError) as error:
            await _call(hass, "end_maintenance", **data)
        return error.value.translation_key

    assert await refused() == "no_bridge_targeted"
    shelf = await _set_up(hass, aioclient_mock)
    aioclient_mock.delete(f"{API}/maintenance", json=NONE)
    other = MockConfigEntry(
        domain=DOMAIN, title="Attic", unique_id="bridge_attic", data={CONF_KIND: KIND_BRIDGE, CONF_BRIDGE_ID: "attic"}
    )
    other.add_to_hass(hass)
    assert await hass.config_entries.async_setup(other.entry_id)
    await _settle(hass)

    def device(entry: MockConfigEntry) -> str:
        return dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)[0].id

    await _call(hass, "end_maintenance")  # the only one with its API
    await _call(hass, "end_maintenance", device_id=device(shelf))
    assert await refused(device_id=device(other)) == "bridge_api_missing"
    assert await refused(device_id="nothing") == "no_bridge_targeted"

    hass.config_entries.async_update_entry(other, options=OPTIONS)
    await hass.config_entries.async_reload(other.entry_id)
    await _settle(hass)
    assert await refused() == "which_bridge"


async def test_who_may_only_look_does_not_begin_one(
    hass: HomeAssistant, mqtt_mock, aioclient_mock, hass_read_only_user, hass_admin_user
) -> None:
    await _set_up(hass, aioclient_mock)
    aioclient_mock.put(f"{API}/maintenance", json=_active())
    with pytest.raises(Unauthorized):
        await _call(hass, "start_maintenance", context=Context(user_id=hass_read_only_user.id))
    with pytest.raises(UnknownUser):
        await _call(hass, "start_maintenance", context=Context(user_id="nobody"))
    await _call(hass, "start_maintenance", context=Context(user_id=hass_admin_user.id))
    assert _sensor(hass).state == "active"


async def test_the_diagnostics_have_neither_the_token_nor_the_words(
    hass: HomeAssistant, mqtt_mock, aioclient_mock
) -> None:
    entry = await _set_up(hass, aioclient_mock, _active())
    given = await async_get_config_entry_diagnostics(hass, entry)
    assert given["maintenance"]["document"]["state"] == "active"
    for secret in ("lbr_first", "bridge.example.org", "A larger disk."):
        assert secret not in str(given)


async def test_the_waiting_line_is_counted_and_nobody_is_named(hass: HomeAssistant, mqtt_mock, aioclient_mock) -> None:
    full = {**QUIET, "open": True, "downloading": 3, "waiting": 5, "wait": 240}
    entry = await _set_up(hass, aioclient_mock, line={"json": full})
    state = _waiting(hass)
    assert state.state == "5"
    assert {k: state.attributes[k] for k in ("open", "downloading", "wait")} == {
        "open": True,
        "downloading": 3,
        "wait": 240,
    }
    assert not any("places" in str(call[1]) for call in aioclient_mock.mock_calls)  # who waits is never asked
    given = await async_get_config_entry_diagnostics(hass, entry)
    assert given["waiting_line"] == {"answers": True, "document": full}

    _again(aioclient_mock, NONE)
    await _minute(hass)
    state = _waiting(hass)
    assert state.state == "0" and state.attributes["open"] is False and state.attributes["wait"] is None


@pytest.mark.parametrize(
    "answer",
    [
        {"status": 404},  # a bridge from before the line
        {"status": 500},
        {"exc": aiohttp.ClientError()},
        {"json": {**QUIET, "waiting": "many"}},
        {"json": {**QUIET, "waiting": True}},
        {"json": {**QUIET, "schema": 2}},
    ],
)
async def test_a_line_that_cannot_be_read_takes_nothing_else_with_it(
    hass: HomeAssistant, mqtt_mock, aioclient_mock, answer: dict
) -> None:
    await _set_up(hass, aioclient_mock, line=answer)
    assert _waiting(hass).state == "unavailable"
    assert _sensor(hass).state == "none"


async def test_a_refused_token_asks_for_another_from_the_line_too(
    hass: HomeAssistant, mqtt_mock, aioclient_mock
) -> None:
    await _set_up(hass, aioclient_mock, line={"status": 401})
    assert any(flow["context"]["source"] == SOURCE_REAUTH for flow in hass.config_entries.flow.async_progress())
