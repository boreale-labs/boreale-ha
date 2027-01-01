"""A Lantern bridge: found on the broker or by its prefix, its state pushed over MQTT, one order."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
import json
import logging
from pathlib import Path
from typing import Any
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.components import mqtt
from homeassistant.components.repairs import repairs_flow_manager
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.service_info.mqtt import MqttServiceInfo
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_mqtt_message,
    async_fire_time_changed,
)

from custom_components.boreale.bridge import (
    GONE_AFTER,
    MAX_EVENT,
    BridgeMessages,
    bridge_of,
    newer_schema,
    parse_state,
    state_problem,
)
from custom_components.boreale.const import (
    CONF_BRIDGE_ID,
    CONF_BRIDGE_PREFIX,
    CONF_KIND,
    DEFAULT_BRIDGE_PREFIX,
    DOMAIN,
    KIND_BRIDGE,
)
from custom_components.boreale.coordinator import MAX_DEPTH, MAX_DOCUMENT
from custom_components.boreale.diagnostics import async_get_config_entry_diagnostics

from .conftest import start_console_flow  # noqa: F401  (the console path is tested in test_config_flow)

UID = "0c9c2a8e-5d3a-4c7e-8b0a-6f1d2e3c4b5a"
BASE = f"lantern-bridge/{UID}"
STATE: dict[str, Any] = {
    "schema": 1,
    "ts": 1_000_000,
    "bridge": {"uid": UID, "name": "Shelf", "version": "0.1.0"},
    "status": "ok",
    "checks": [{"name": "disk", "status": "ok"}],
    "library": {"titles": 12, "apps": 14},
    "files": {"hashed": 30, "pending": 3, "pending_bytes": 100},
    "traffic": {"requests": 9, "sent_bytes": 1000, "errors": 4, "refused": 0, "transfers": 1},
    "sources": [{"id": "games", "kind": "folder", "up": True}, {"id": "shop", "kind": "tinfoil", "up": False}],
    "uptime": 60,
}
INTEGRATION = Path(__file__).parent.parent / "custom_components" / "boreale"


def _info(topic: str, payload: str) -> MqttServiceInfo:
    return MqttServiceInfo(
        topic=topic, payload=payload, qos=0, retain=True, subscribed_topic="lantern-bridge/+/state", timestamp=0
    )


def _publish(hass: HomeAssistant, sub: str, doc: Any, retain: bool = False) -> None:
    async_fire_mqtt_message(hass, f"{BASE}/{sub}", doc if isinstance(doc, str) else json.dumps(doc), retain=retain)


def _entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Shelf",
        unique_id=f"bridge_{UID}",
        data={CONF_KIND: KIND_BRIDGE, CONF_BRIDGE_ID: UID, CONF_BRIDGE_PREFIX: DEFAULT_BRIDGE_PREFIX},
        minor_version=3,
    )


async def _set_up(hass: HomeAssistant, mqtt_mock, state: dict | None = STATE) -> MockConfigEntry:
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    _publish(hass, "availability", "online", retain=True)
    if state is not None:
        _publish(hass, "state", state, retain=True)
    await hass.async_block_till_done()
    return entry


def _state(hass: HomeAssistant, platform: str, key: str):
    entity_id = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"bridge_{UID}_bridge_{key}")
    assert entity_id, key
    return hass.states.get(entity_id)


def test_a_state_is_read_by_its_schema_and_its_topic() -> None:
    assert parse_state(json.dumps(STATE)) == STATE
    for bad in ("", "not json", "[]", json.dumps({**STATE, "schema": 2}), json.dumps({**STATE, "schema": True})):
        assert parse_state(bad) is None
    assert bridge_of(f"{BASE}/state", json.dumps(STATE)) == ("lantern-bridge", UID, "Shelf")
    assert bridge_of(f"a/b/{UID}/state", json.dumps(STATE)) == ("a/b", UID, "Shelf")
    assert bridge_of("lantern-bridge/other/state", json.dumps(STATE)) is None  # not the id the state gives
    assert bridge_of(f"{BASE}/availability", json.dumps(STATE)) is None
    nameless = {**STATE, "bridge": {"uid": UID}}
    assert bridge_of(f"{BASE}/state", json.dumps(nameless)) == ("lantern-bridge", UID, "Lantern bridge")


async def test_found_on_the_broker(hass: HomeAssistant, mqtt_mock) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_MQTT}, data=_info(f"{BASE}/state", json.dumps(STATE))
    )
    assert result["step_id"] == "confirm_bridge" and result["description_placeholders"] == {"name": "Shelf"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY and result["title"] == "Shelf"
    assert result["data"] == {CONF_KIND: KIND_BRIDGE, CONF_BRIDGE_ID: UID, CONF_BRIDGE_PREFIX: "lantern-bridge"}


async def test_found_again_under_another_prefix_it_follows(hass: HomeAssistant, mqtt_mock) -> None:
    entry = await _set_up(hass, mqtt_mock)
    moved = f"home/shelf/{UID}/state"
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_MQTT},
        data=_info(moved, json.dumps({**STATE, "ts": STATE["ts"] + 60})),
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert entry.data[CONF_BRIDGE_PREFIX] == "home/shelf"


async def test_a_state_left_under_its_former_prefix_does_not_take_it_back(hass: HomeAssistant, mqtt_mock) -> None:
    """Every start of Home Assistant finds it again on the broker, before or after the bridge's present one."""
    entry = _entry()
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_BRIDGE_PREFIX: "home/shelf"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    left = _info(f"{BASE}/state", json.dumps(STATE))

    async def found(info: MqttServiceInfo) -> str:
        await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_MQTT}, data=info)
        await hass.async_block_till_done()
        return entry.data[CONF_BRIDGE_PREFIX]

    assert await found(left) == "home/shelf"
    present = json.dumps({**STATE, "ts": STATE["ts"] + 60})
    async_fire_mqtt_message(hass, f"home/shelf/{UID}/state", present, retain=True)
    await hass.async_block_till_done()
    assert await found(left) == "home/shelf"
    # The bridge itself speaks there now: set back to its default prefix.
    assert await found(replace(left, retain=False)) == "lantern-bridge"


async def _manual(hass: HomeAssistant, prefix: str, answer: dict | None):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.MENU and result["menu_options"] == ["console", "bridge"]
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "bridge"})
    assert result["step_id"] == "bridge"
    found = None if answer is None else ("lantern-bridge", UID, "Shelf")
    with patch("custom_components.boreale.config_flow._async_wait_for_bridge", return_value=found):
        return await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_BRIDGE_PREFIX: prefix})


async def test_added_by_its_prefix(hass: HomeAssistant, mqtt_mock) -> None:
    result = await _manual(hass, "/lantern-bridge/", STATE)
    assert result["step_id"] == "confirm_bridge"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY and result["data"][CONF_BRIDGE_ID] == UID


async def test_by_prefix_errors(hass: HomeAssistant, mqtt_mock) -> None:
    assert (await _manual(hass, "a/#", STATE))["errors"] == {CONF_BRIDGE_PREFIX: "invalid_prefix"}
    assert (await _manual(hass, "lantern-bridge", None))["errors"] == {"base": "no_bridge"}


async def test_by_prefix_listens_for_the_state_for_real(hass: HomeAssistant, mqtt_mock) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "bridge"})
    with patch("custom_components.boreale.config_flow.STATE_TIMEOUT", 0.01):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_BRIDGE_PREFIX: "nothing"})
    assert result["errors"] == {"base": "no_bridge"}


async def test_a_bridge_set_up_is_not_offered_twice(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock)
    captured: dict[str, Any] = {}

    async def wait(_hass, prefix, bridge_id=None, skip=None):
        captured["skip"] = skip

    with patch("custom_components.boreale.config_flow._async_wait_for_bridge", wait):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "bridge"})
        await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_BRIDGE_PREFIX: "lantern-bridge"})
    assert captured["skip"] == {UID}


async def test_reconfigured_to_another_prefix(hass: HomeAssistant, mqtt_mock) -> None:
    entry = await _set_up(hass, mqtt_mock)
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure_bridge"
    with patch("custom_components.boreale.config_flow._async_wait_for_bridge", return_value=None):
        bad = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_BRIDGE_PREFIX: "home/shelf"})
    assert bad["errors"] == {"base": "no_bridge"}
    invalid = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_BRIDGE_PREFIX: "a/+"})
    assert invalid["errors"] == {CONF_BRIDGE_PREFIX: "invalid_prefix"}
    with patch(
        "custom_components.boreale.config_flow._async_wait_for_bridge", return_value=("home/shelf", UID, "Shelf")
    ):
        done = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_BRIDGE_PREFIX: "home/shelf"})
    assert done["type"] is FlowResultType.ABORT and entry.data[CONF_BRIDGE_PREFIX] == "home/shelf"


async def test_its_status_and_figures_are_pushed(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock)
    assert _state(hass, "sensor", "status").state == "ok" and _state(hass, "sensor", "version").state == "0.1.0"
    assert _state(hass, "sensor", "titles").state == "12" and _state(hass, "sensor", "files_pending").state == "3"
    assert _state(hass, "sensor", "errors").state == "4" and _state(hass, "sensor", "transfers").state == "1"
    assert _state(hass, "sensor", "sources_down").state == "1"
    assert _state(hass, "binary_sensor", "reachable").state == "on"
    _publish(hass, "state", {**STATE, "status": "warn", "bridge": {**STATE["bridge"], "version": "0.2.0"}})
    await hass.async_block_till_done()
    assert _state(hass, "sensor", "status").state == "warn"


async def test_the_device_follows_the_bridges_name_and_version(hass: HomeAssistant, mqtt_mock) -> None:
    entry = await _set_up(hass, mqtt_mock)
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert (device.name, device.sw_version) == ("Shelf", "0.1.0")
    _publish(hass, "state", {**STATE, "bridge": {"uid": UID, "name": "Attic", "version": "0.2.0"}})
    await hass.async_block_till_done()
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert (device.name, device.sw_version) == ("Attic", "0.2.0")


async def test_the_update_entity_follows_the_bridges_own_check(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock)
    entity_id = er.async_get(hass).async_get_entity_id("update", DOMAIN, f"bridge_{UID}_bridge_update")
    assert entity_id
    # No check in the state (off, or not made yet): the newest is unknown, not the installed version.
    shown = hass.states.get(entity_id)
    assert shown.state == "unknown" and shown.attributes["installed_version"] == "0.1.0"
    assert shown.attributes["latest_version"] is None and shown.attributes["release_url"] is None
    # A newer release found by the bridge.
    _publish(hass, "state", {**STATE, "update": {"available": True, "latest": "v0.2.0"}})
    await hass.async_block_till_done()
    shown = hass.states.get(entity_id)
    assert shown.state == "on" and shown.attributes["latest_version"] == "0.2.0"
    assert shown.attributes["release_url"].endswith("/releases/tag/v0.2.0")
    # Checked and up to date: not an update.
    _publish(hass, "state", {**STATE, "update": {"available": False, "latest": "v0.1.0"}})
    await hass.async_block_till_done()
    shown = hass.states.get(entity_id)
    assert shown.state == "off" and shown.attributes["release_url"] is None
    # No release named, or a malformed answer: unknown, and no update claimed.
    for answer in ({"available": True, "latest": None}, "nonsense"):
        _publish(hass, "state", {**STATE, "update": answer})
        await hass.async_block_till_done()
        shown = hass.states.get(entity_id)
        assert shown.state == "unknown" and shown.attributes["release_url"] is None, answer
    # The entity cannot install anything.
    assert not shown.attributes["supported_features"]


async def test_a_state_this_version_does_not_read_is_skipped(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock)
    for bad in ("garbage", json.dumps({**STATE, "schema": 2, "status": "fail"})):
        _publish(hass, "state", bad)
    await hass.async_block_till_done()
    assert _state(hass, "sensor", "status").state == "ok"


def test_why_a_state_is_not_read() -> None:
    assert state_problem("") == "empty"
    assert state_problem("nope") == "not JSON"
    assert state_problem("[]") == "not a JSON object"
    assert state_problem(json.dumps({"schema": "1"})) == "no integer schema"
    assert state_problem(json.dumps({"schema": 2})) == "schema 2, this version reads 1 to 1"


async def test_states_not_read_are_logged_by_their_reason(hass: HomeAssistant, mqtt_mock, caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="custom_components.boreale.bridge")
    await _set_up(hass, mqtt_mock)
    _publish(hass, "state", "nope")
    await hass.async_block_till_done()
    assert "a state was skipped (not JSON)" in caplog.text
    # Ours only: a slow runner makes asyncio warn about its own tasks.
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING and r.name.startswith("custom_components.")]
    for _ in range(2):
        _publish(hass, "state", "[]")
    await hass.async_block_till_done()
    assert [r.levelno for r in caplog.records if "in a row" in r.getMessage()] == [logging.WARNING]
    # A newer schema warns once per run, then the log goes back to Debug until a state is read.
    for _ in range(2):
        _publish(hass, "state", {**STATE, "schema": 2})
    await hass.async_block_till_done()
    assert caplog.text.count("a state of a newer schema was skipped") == 1
    _publish(hass, "state", STATE)
    await hass.async_block_till_done()
    assert "states are read again after" in caplog.text
    _publish(hass, "state", {**STATE, "schema": 2})
    await hass.async_block_till_done()
    assert caplog.text.count("a state of a newer schema was skipped") == 2


async def test_nothing_is_known_before_its_state_and_all_goes_when_it_does(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock, state=None)
    assert _state(hass, "sensor", "status").state == "unavailable"
    assert _state(hass, "binary_sensor", "reachable").state == "on"
    _publish(hass, "state", STATE)
    await hass.async_block_till_done()
    assert _state(hass, "sensor", "status").state == "ok"
    _publish(hass, "availability", "offline")  # live: the retained flag is for a new subscription
    await hass.async_block_till_done()
    assert _state(hass, "sensor", "status").state == "unavailable"
    assert _state(hass, "binary_sensor", "reachable").state == "off"
    assert _state(hass, "button", "rescan").state == "unavailable"


async def test_the_rescan_button_orders_it_unretained(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock)
    entity_id = er.async_get(hass).async_get_entity_id("button", DOMAIN, f"bridge_{UID}_bridge_rescan")
    assert entity_id
    mqtt_mock.async_publish.reset_mock()
    await hass.services.async_call("button", "press", {"entity_id": entity_id}, blocking=True)
    mqtt_mock.async_publish.assert_called_once()
    assert mqtt_mock.async_publish.call_args.args == (f"{BASE}/order/rescan", "", 0, False)


async def test_unloaded_and_removed_like_any_entry(hass: HomeAssistant, mqtt_mock) -> None:
    entry = await _set_up(hass, mqtt_mock)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert await hass.config_entries.async_remove(entry.entry_id) == {"require_restart": False}


async def test_diagnostics_do_not_give_the_id_or_the_name(hass: HomeAssistant, mqtt_mock) -> None:
    entry = await _set_up(hass, mqtt_mock)
    report = await async_get_config_entry_diagnostics(hass, entry)
    text = json.dumps(report)
    assert report["state"]["status"] == "ok" and UID not in text and "Shelf" not in text


def test_every_bridge_entity_is_named_and_has_its_icon() -> None:
    names = json.loads((INTEGRATION / "translations" / "en.json").read_text(encoding="utf-8"))["entity"]
    icons = json.loads((INTEGRATION / "icons.json").read_text(encoding="utf-8"))["entity"]
    keys = {
        "sensor": ["status", "version", "titles", "files_pending", "transfers", "errors", "sources_down", "problems"]
        + ["sources_degraded", "last_backup"],
        "binary_sensor": ["reachable", "backup_problem", "index_problem"],
        "button": ["rescan"],
        "update": ["update"],
        "event": ["journal", "messages"],
    }
    for platform, found in keys.items():
        for key in found:
            assert f"bridge_{key}" in names[platform] and f"bridge_{key}" in icons[platform], key


def _issues(hass: HomeAssistant) -> dict[str, ir.IssueEntry]:
    return {
        issue_id: issue
        for (domain, issue_id), issue in ir.async_get(hass).issues.items()
        if domain == DOMAIN and issue_id.startswith("bridge_")
    }


async def test_a_source_that_does_not_answer_is_a_repair_that_goes_with_it(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock)
    issues = _issues(hass)
    assert list(issues) == [f"bridge_source_{UID}_shop"]  # STATE has the shop down, the folder up
    issue = issues[f"bridge_source_{UID}_shop"]
    assert issue.is_fixable and issue.translation_key == "bridge_source_down"
    assert issue.translation_placeholders == {"name": "Shelf", "source": "shop"}
    assert issue.severity is ir.IssueSeverity.WARNING
    up = {
        **STATE,
        "sources": [{"id": "games", "kind": "folder", "up": True}, {"id": "shop", "kind": "tinfoil", "up": True}],
    }
    _publish(hass, "state", up)
    await hass.async_block_till_done()
    assert _issues(hass) == {}


async def test_the_repair_asks_the_bridge_to_read_its_sources_again(hass: HomeAssistant, mqtt_mock) -> None:
    assert await async_setup_component(hass, "repairs", {})
    await _set_up(hass, mqtt_mock)
    mqtt_mock.async_publish.reset_mock()
    flows = repairs_flow_manager(hass)
    result = await flows.async_init(DOMAIN, context={"issue_id": f"bridge_source_{UID}_shop"})
    assert result["step_id"] == "confirm"
    result = await flows.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mqtt_mock.async_publish.call_args.args == (f"{BASE}/order/rescan", "", 0, False)


async def test_a_repair_for_an_entry_that_is_not_loaded_orders_nothing(hass: HomeAssistant, mqtt_mock) -> None:
    assert await async_setup_component(hass, "repairs", {})
    entry = await _set_up(hass, mqtt_mock)
    flows = repairs_flow_manager(hass)
    result = await flows.async_init(DOMAIN, context={"issue_id": f"bridge_source_{UID}_shop"})
    ir.async_create_issue(  # the repair is still there when the entry is unloaded: the order has nobody to go to
        hass, DOMAIN, "bridge_other", is_fixable=True, severity=ir.IssueSeverity.WARNING,
        translation_key="bridge_source_down", translation_placeholders={"name": "x", "source": "y"},
        data={"entry_id": entry.entry_id, "kind": "rescan"},
    )  # fmt: skip
    await hass.config_entries.async_unload(entry.entry_id)
    mqtt_mock.async_publish.reset_mock()
    other = await flows.async_init(DOMAIN, context={"issue_id": "bridge_other"})
    done = await flows.async_configure(other["flow_id"], {})
    assert done["type"] is FlowResultType.CREATE_ENTRY and not mqtt_mock.async_publish.called
    assert result["step_id"] == "confirm"


async def test_the_disk_is_a_repair_by_its_gravity(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock, {**STATE, "checks": [{"name": "disk", "status": "warn"}]})
    issue = _issues(hass)[f"bridge_disk_{UID}"]
    assert issue.severity is ir.IssueSeverity.WARNING and not issue.is_fixable
    _publish(hass, "state", {**STATE, "checks": [{"name": "disk", "status": "fail"}]})
    await hass.async_block_till_done()
    assert _issues(hass)[f"bridge_disk_{UID}"].severity is ir.IssueSeverity.ERROR
    _publish(hass, "state", {**STATE, "checks": [{"name": "disk", "status": "ok"}, "odd", {"name": "x"}]})
    await hass.async_block_till_done()
    assert f"bridge_disk_{UID}" not in _issues(hass)


async def test_a_bridge_gone_for_a_while_is_a_repair_but_not_a_restart(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock)
    _publish(hass, "availability", "offline")
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=GONE_AFTER // 2))
    await hass.async_block_till_done()
    assert f"bridge_gone_{UID}" not in _issues(hass)  # not yet
    _publish(hass, "availability", "offline")  # a second will changes nothing
    _publish(hass, "availability", "online")
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=GONE_AFTER + 5))
    await hass.async_block_till_done()
    assert f"bridge_gone_{UID}" not in _issues(hass)  # it came back in time: the timer is gone
    _publish(hass, "availability", "offline")
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=GONE_AFTER + 5))
    await hass.async_block_till_done()
    assert _issues(hass)[f"bridge_gone_{UID}"].translation_key == "bridge_gone"
    _publish(hass, "availability", "online")
    await hass.async_block_till_done()
    assert f"bridge_gone_{UID}" not in _issues(hass)


async def test_a_newer_schema_is_a_repair_until_a_state_is_read(hass: HomeAssistant, mqtt_mock) -> None:
    assert newer_schema(json.dumps({**STATE, "schema": 2})) == 2
    for fine in (
        "",
        "nope",
        "[]",
        json.dumps(STATE),
        json.dumps({**STATE, "schema": True}),
        json.dumps({"schema": "2"}),
    ):
        assert newer_schema(fine) is None
    await _set_up(hass, mqtt_mock, None)
    _publish(hass, "state", "nope")  # not a state at all: nothing to say
    await hass.async_block_till_done()
    assert _issues(hass) == {}
    _publish(hass, "state", {**STATE, "schema": 2})
    await hass.async_block_till_done()
    issue = _issues(hass)[f"bridge_schema_{UID}"]
    assert issue.translation_placeholders == {"name": "Shelf", "schema": "2", "known": "1"}
    _publish(hass, "state", STATE)
    await hass.async_block_till_done()
    assert f"bridge_schema_{UID}" not in _issues(hass)


async def test_an_unload_does_not_close_the_repairs_of_the_entry(hass: HomeAssistant, mqtt_mock) -> None:
    entry = await _set_up(hass, mqtt_mock)
    _publish(hass, "availability", "offline")
    await hass.async_block_till_done()
    issues = _issues(hass)
    assert issues
    assert all(
        ir.async_get(hass).async_get_issue(DOMAIN, issue_id).config_entry_id == entry.entry_id for issue_id in issues
    )
    ir.async_ignore_issue(hass, DOMAIN, f"bridge_source_{UID}_shop", True)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert set(_issues(hass)) == set(
        issues
    )  # Home Assistant hides them with a disabled entry, deletes them with a removed one
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    _publish(hass, "state", STATE, retain=True)
    await hass.async_block_till_done()
    assert _issues(hass)[f"bridge_source_{UID}_shop"].dismissed_version is not None  # still ignored


async def test_a_source_repair_left_from_before_a_restart_goes_with_the_next_state(
    hass: HomeAssistant, mqtt_mock
) -> None:
    entry = await _set_up(hass, mqtt_mock)
    ir.async_create_issue(  # a source the bridge no longer has: nothing in memory remembers it
        hass,
        DOMAIN,
        f"bridge_source_{UID}_old",
        config_entry_id=entry.entry_id,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="bridge_source_down",
    )
    assert f"bridge_source_{UID}_old" in _issues(hass)
    _publish(hass, "state", STATE)
    await hass.async_block_till_done()
    assert list(_issues(hass)) == [f"bridge_source_{UID}_shop"]


async def test_the_problems_are_counted_and_each_journal_line_is_an_event(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock, {**STATE, "problems": 2})
    assert _state(hass, "sensor", "problems").state == "2"
    seen = _state(hass, "event", "journal")
    assert seen is not None and seen.state == "unknown"  # nothing happened since it was set up
    line = {"schema": 1, "ts": 1_000_100, "kind": "source_down", "subject": "shop", "detail": "gone"}
    _publish(hass, "event", line)
    await hass.async_block_till_done()
    seen = _state(hass, "event", "journal")
    assert seen.attributes["event_type"] == "source_down"
    assert seen.attributes["subject"] == "shop" and seen.attributes["detail"] == "gone"
    for skipped in (
        {**line, "schema": 2, "kind": "scan"},  # a newer schema is not guessed at
        {**line, "kind": "from_the_future"},  # a kind this version does not know
        {"schema": 1, "kind": 3},
        "not json",
    ):
        _publish(hass, "event", skipped)
        await hass.async_block_till_done()
    assert _state(hass, "event", "journal").attributes["event_type"] == "source_down"


async def test_an_older_bridge_without_a_count_leaves_the_sensor_unknown(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock)
    assert _state(hass, "sensor", "problems").state == "unknown"


def _deep(levels: int) -> dict[str, Any]:
    doc: dict[str, Any] = {"schema": 1}
    for _ in range(levels):
        doc = {"schema": 1, "in": doc}
    return doc


def test_a_state_over_the_cap_or_too_deep_is_not_read() -> None:
    padded = json.dumps({**STATE, "pad": "x" * MAX_DOCUMENT})
    deep = json.dumps(_deep(MAX_DEPTH + 1))
    for bad in (padded, deep):
        assert parse_state(bad) is None
        assert bridge_of(f"{BASE}/state", bad) is None
        assert newer_schema(bad) is None
    assert state_problem(padded) == "too large"
    assert state_problem(deep) == "too large or nested too deep"
    assert parse_state(json.dumps(_deep(MAX_DEPTH - 2))) is not None


async def test_a_state_over_the_cap_leaves_the_last_one_and_is_logged(hass: HomeAssistant, mqtt_mock, caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="custom_components.boreale.bridge")
    await _set_up(hass, mqtt_mock, STATE)
    _publish(hass, "state", json.dumps({**STATE, "status": "fail", "pad": "x" * MAX_DOCUMENT}))
    await hass.async_block_till_done()
    assert _state(hass, "sensor", "status").state == "ok"
    assert "too large" in caplog.text


async def test_a_journal_line_over_the_cap_is_not_an_event(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock, STATE)
    line = {"schema": 1, "ts": 1_000_100, "kind": "source_down", "subject": "shop", "detail": "x" * MAX_EVENT}
    _publish(hass, "event", line)
    await hass.async_block_till_done()
    assert _state(hass, "event", "journal").state == "unknown"
    _publish(hass, "event", {**line, "detail": "gone"})
    await hass.async_block_till_done()
    assert _state(hass, "event", "journal").state != "unknown"


NEWER = {
    **STATE,
    "checks": [{"name": "disk", "status": "ok"}, {"name": "index", "status": "ok"}, {"name": "backup", "status": "ok"}],
    "sources": [
        {"id": "games", "kind": "folder", "up": True, "degraded": False, "latency": 0.03},
        {"id": "slow", "kind": "tinfoil", "up": True, "degraded": True, "latency": 18.456},
        {"id": "shop", "kind": "tinfoil", "up": False, "degraded": False, "latency": None},
    ],
    "index": {"ok": True, "rebuilt": False},
    "backup": {"last": 1_700_000_000, "ok": True, "count": 3},
}


async def test_an_older_bridge_has_no_backup_or_index_entities_to_show(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock)
    assert _state(hass, "sensor", "last_backup").state == "unavailable"
    assert _state(hass, "binary_sensor", "backup_problem").state == "unavailable"
    assert _state(hass, "binary_sensor", "index_problem").state == "unavailable"
    assert _state(hass, "sensor", "sources_degraded").state == "0"  # no `degraded` key: nothing is degraded


async def test_the_degraded_sources_the_last_backup_and_the_index_are_shown(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock, NEWER)
    degraded = _state(hass, "sensor", "sources_degraded")
    assert degraded.state == "1"  # a source that is down is not also counted as degraded
    assert degraded.attributes["sources"] == {"games": "ok", "slow": "degraded", "shop": "down"}
    assert degraded.attributes["latency"] == {"games": 0.03, "slow": 18.46}
    assert _state(hass, "sensor", "last_backup").state == "2023-11-14T22:13:20+00:00"
    assert _state(hass, "binary_sensor", "backup_problem").state == "off"
    assert _state(hass, "binary_sensor", "index_problem").state == "off"

    late = {
        **NEWER,
        "checks": [{"name": "backup", "status": "warn"}, {"name": "index", "status": "fail"}],
        "backup": {"last": None, "ok": False, "count": 0},
    }
    _publish(hass, "state", late)
    await hass.async_block_till_done()
    assert _state(hass, "binary_sensor", "backup_problem").state == "on"
    assert _state(hass, "binary_sensor", "index_problem").state == "on"
    assert _state(hass, "sensor", "last_backup").state == "unknown"  # none made yet, but backups are on


async def test_the_new_journal_lines_are_events(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock)
    for kind in (
        "source_degraded",
        "source_recovered",
        "backup_done",
        "backup_failed",
        "index_rebuilt",
        "index_corrupt",
    ):
        _publish(hass, "event", {"schema": 1, "kind": kind, "subject": "slow", "ts": 1})
        await hass.async_block_till_done()
        assert _state(hass, "event", "journal").attributes["event_type"] == kind


async def test_a_message_is_an_event_with_who_and_never_what(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock)
    assert _state(hass, "event", "messages").state == "unknown"  # none yet, or a bridge without messages
    line = {"schema": 1, "ts": 1_000_100, "kind": "message", "subject": "lea", "detail": "Salon", "actor": ""}
    _publish(hass, "event", {**line, "body": "a secret"})  # a key this does not know goes nowhere
    await hass.async_block_till_done()
    seen = _state(hass, "event", "messages")
    assert {k: seen.attributes[k] for k in ("event_type", "account", "device", "ts")} == {
        "event_type": "received",
        "account": "lea",
        "device": "Salon",
        "ts": 1_000_100,
    }
    assert "a secret" not in str(seen.attributes)
    assert _state(hass, "event", "journal").state == "unknown"  # told once, by its own entity

    _publish(hass, "event", {**line, "detail": ""})  # written on the bridge's page: no device
    await hass.async_block_till_done()
    assert _state(hass, "event", "messages").attributes["device"] is None


async def test_what_an_administrator_sends_does_not_name_them(hass: HomeAssistant, mqtt_mock) -> None:
    await _set_up(hass, mqtt_mock)
    line = {"schema": 1, "ts": 1, "kind": "message_sent", "subject": "lea", "detail": "", "actor": "the-admin"}
    _publish(hass, "event", line)
    await hass.async_block_till_done()
    seen = _state(hass, "event", "messages").attributes
    assert seen["event_type"] == "sent" and seen["account"] == "lea" and seen["everyone"] is False
    assert "the-admin" not in str(seen)

    _publish(hass, "event", {**line, "subject": "", "detail": "to everyone"})
    await hass.async_block_till_done()
    seen = _state(hass, "event", "messages").attributes
    assert seen["account"] is None and seen["everyone"] is True

    # The journal's other lines, known or not, are not messages.
    before = _state(hass, "event", "messages").state
    for kind in ("scan", "message_from_the_future"):
        _publish(hass, "event", {**line, "kind": kind})
        await hass.async_block_till_done()
    assert _state(hass, "event", "messages").state == before


def test_who_writes_is_not_kept_in_the_history() -> None:
    assert {"account", "device"} <= BridgeMessages._unrecorded_attributes


async def test_the_broker_away(hass: HomeAssistant, mqtt_mock) -> None:
    """Home Assistant cut off from the broker: nothing is known of the bridge until it is back."""
    await _set_up(hass, mqtt_mock)

    def seen() -> list[str]:
        return [_state(hass, "binary_sensor", "reachable").state, _state(hass, "sensor", "status").state]

    here = seen()
    assert here[0] == "on" and here[1] != "unavailable"
    for up, said in ((False, ["unavailable"] * 2), (True, here)):
        async_dispatcher_send(hass, mqtt.MQTT_CONNECTION_STATE, up)
        await hass.async_block_till_done()
        assert seen() == said
