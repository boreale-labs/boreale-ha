"""The play time a group of linked consoles shares: its entities with the first common time a console
tells, a linked console out of reach, the settings in conflict, and what the parents' phones are told."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_mqtt_message, async_fire_time_changed
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.boreale import dashboard
from custom_components.boreale.const import (
    CONF_ALERTS,
    CONF_CONSOLE_ID,
    CONF_KEEP_VALUES,
    CONF_PREFIX,
    CONF_TAKE_OVER,
    CONF_TREE,
    DOMAIN,
    GROUP_OUTCOME_S,
    HIDDEN_HERE,
)
from custom_components.boreale.group import GROUP_ENTITIES, STEP_DELAY_S

from .conftest import CONSOLE_ID
from .test_alerts import Phones, add_phone

OTHER = "1a2b3c4d"  # the console linked to ours
TREE = f"boreale/{CONSOLE_ID}"
COMMON = f"{TREE}/playguard/common"
MEMBER = {"id": OTHER, "online": True, "how": "live", "used_min": 35, "buffer_min": 0, "counted_min": 35}
SHARED = {
    "schema": 1,
    "group": "7f3a9c21",
    "active": True,
    "status": "ok",
    "local_date": "2026-12-29",
    "quota_min": 120,
    "offline_cap_min": 15,
    "reserved_min": 0,
    "conflict": False,
    "applied": True,
    "limit_min": 85,
    "own_min": 40,
    "others_min": 35,
    "played_min": 75,
    "left_min": 45,
    "members": [MEMBER],
}
AWAY = {
    **SHARED,
    "status": "degraded",
    "limit_min": 70,
    "others_min": 50,
    "played_min": 90,
    "left_min": 30,
    "members": [{**MEMBER, "online": False, "how": "away", "buffer_min": 15, "counted_min": 50}],
}
NO_GROUP = {"schema": 1, "group": None, "active": False, "status": "off", "members": []}


def _entry(console_id: str = CONSOLE_ID, **options: Any) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Salon",
        unique_id=console_id,
        data={CONF_CONSOLE_ID: console_id, CONF_PREFIX: "boreale", CONF_TREE: 2},
        options={CONF_TAKE_OVER: True, **options},
        minor_version=3,
    )


def _named(state: dict, name: str) -> dict:
    """The state of another console: the same, under its own name."""
    return {**state, "console": {**state["console"], "name": name}}


@pytest.fixture
def tree_entry() -> MockConfigEntry:
    return _entry()


def _id(hass: HomeAssistant, key: str) -> str | None:
    platform = next(d.platform for d in GROUP_ENTITIES if d.key == key)
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{CONSOLE_ID}_{key}")


def _state(hass: HomeAssistant, key: str) -> Any:
    entity_id = _id(hass, key)
    assert entity_id, key
    return hass.states.get(entity_id)


async def _tell(hass: HomeAssistant, doc: dict | str, topic: str = COMMON, retain: bool = False) -> None:
    async_fire_mqtt_message(hass, topic, doc if isinstance(doc, str) else json.dumps(doc), retain=retain)
    await hass.async_block_till_done(wait_background_tasks=True)


async def _start(hass: HomeAssistant, entry: MockConfigEntry, state: dict, console_id: str = CONSOLE_ID) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    base = f"boreale/{console_id}"
    async_fire_mqtt_message(hass, f"{base}/playguard/state", json.dumps(state), retain=True)
    async_fire_mqtt_message(hass, f"{base}/availability", "online", retain=True)
    await hass.async_block_till_done()


async def test_no_entity_without_a_group(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """A console that never told a common time, or says it has no group, gets none of these entities."""
    await _start(hass, tree_entry, state)
    assert all(_id(hass, d.key) is None for d in GROUP_ENTITIES)
    await _tell(hass, NO_GROUP)
    assert all(_id(hass, d.key) is None for d in GROUP_ENTITIES)
    assert tree_entry.runtime_data.common_active is False


async def test_common_time(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """The household's play time and what is left, as the console's agent worked them out."""
    await _start(hass, tree_entry, state)
    await _tell(hass, SHARED)
    assert _state(hass, "common_played").state == "75"
    assert _state(hass, "common_left").state == "45"
    status = _state(hass, "common_time")
    assert status.state == "ok"
    assert status.attributes["options"] == ["off", "waiting", "ok", "degraded", "isolated"]
    assert status.attributes["limit"] == 120
    assert status.attributes["offline_buffer"] == 15
    assert status.attributes["reserved"] == 0
    assert (status.attributes["this_console"], status.attributes["other_consoles"]) == (40, 35)
    assert status.attributes["applied"] is True and status.attributes["conflict"] is False
    [linked] = status.attributes["consoles"]
    assert linked == {**MEMBER, "name": OTHER}  # not set up here: known by its id
    lost = _state(hass, "common_console_lost")
    assert lost.state == STATE_OFF
    assert lost.attributes["consoles"] == [] and lost.attributes["set_aside"] == 0
    # On the console's own device, like every entity of the console.
    registry = er.async_get(hass)
    devices = {registry.async_get(_id(hass, d.key)).device_id for d in GROUP_ENTITIES}
    assert devices == {registry.async_get(_id(hass, "common_played")).device_id} and None not in devices
    assert devices == {
        e.device_id for e in er.async_entries_for_config_entry(registry, tree_entry.entry_id) if e.device_id
    }


async def test_a_linked_console_out_of_reach(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """The other console left the network: its buffer is set aside, and the problem is on until it is back."""
    await _start(hass, _entry(OTHER), _named(state, "Chambre"), OTHER)
    await _start(hass, tree_entry, state)
    await _tell(hass, AWAY)
    lost = _state(hass, "common_console_lost")
    assert lost.state == STATE_ON
    assert lost.attributes["consoles"] == ["Chambre"]  # set up here too: by its name
    assert lost.attributes["set_aside"] == 15
    assert _state(hass, "common_time").state == "degraded"
    assert _state(hass, "common_left").state == "30"
    await _tell(hass, SHARED)
    assert _state(hass, "common_console_lost").state == STATE_OFF
    assert _state(hass, "common_time").attributes["consoles"][0]["name"] == "Chambre"


@pytest.mark.parametrize("status", ["waiting", "isolated"])
async def test_not_known_yet(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict, status: str) -> None:
    """Minutes the agent cannot tell are unknown, not zero."""
    await _start(hass, tree_entry, state)
    unknown = dict.fromkeys(("own_min", "others_min", "played_min", "left_min", "limit_min"))
    await _tell(hass, {**SHARED, "status": status, **unknown, "members": [{"id": OTHER, "how": "unknown"}]})
    assert _state(hass, "common_time").state == status
    assert _state(hass, "common_played").state == STATE_UNKNOWN
    assert _state(hass, "common_left").state == STATE_UNKNOWN
    [linked] = _state(hass, "common_time").attributes["consoles"]
    assert linked["online"] is None and linked["used_min"] is None and linked["buffer_min"] == 0


async def test_values_of_another_kind(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """A status, a member or minutes that are not what they should be read as unknown."""
    await _start(hass, tree_entry, state)
    members = [MEMBER, "text", {"id": ""}, {"id": "0badc0de", "how": "elsewhere", "used_min": -4}]
    await _tell(hass, {**SHARED, "status": "new", "played_min": "many", "left_min": True, "members": members})
    assert _state(hass, "common_time").state == STATE_UNKNOWN
    assert _state(hass, "common_played").state == STATE_UNKNOWN
    assert _state(hass, "common_left").state == STATE_UNKNOWN
    consoles = _state(hass, "common_time").attributes["consoles"]
    assert [c["id"] for c in consoles] == [OTHER, "0badc0de"]
    assert consoles[1]["how"] == "unknown" and consoles[1]["used_min"] is None


async def test_group_left_and_back(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """Without a group the entities are unavailable and hidden, not removed; a new group shows them again."""
    await _start(hass, tree_entry, state)
    await _tell(hass, SHARED)
    registry = er.async_get(hass)
    ids = [_id(hass, d.key) for d in GROUP_ENTITIES]
    await _tell(hass, NO_GROUP)
    for entity_id in ids:
        assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
        assert registry.async_get(entity_id).hidden_by is er.RegistryEntryHider.INTEGRATION
        assert registry.async_get(entity_id).options[DOMAIN] == {HIDDEN_HERE: True}
    await _tell(hass, SHARED)
    for entity_id in ids:
        assert hass.states.get(entity_id).state != STATE_UNAVAILABLE
        assert registry.async_get(entity_id).hidden_by is None
        assert DOMAIN not in registry.async_get(entity_id).options


async def test_hidden_by_the_user_stays_hidden(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """An entity the user hid is theirs: a group that comes back does not show it."""
    await _start(hass, tree_entry, state)
    await _tell(hass, SHARED)
    registry = er.async_get(hass)
    played, left = _id(hass, "common_played"), _id(hass, "common_left")
    registry.async_update_entity(played, hidden_by=er.RegistryEntryHider.USER)
    await _tell(hass, NO_GROUP)
    assert registry.async_get(played).hidden_by is er.RegistryEntryHider.USER
    # One the user showed again while it was hidden here is not hidden a second time.
    registry.async_update_entity(left, hidden_by=None)
    await _tell(hass, {**NO_GROUP, "ts": 2})
    assert registry.async_get(left).hidden_by is None
    await _tell(hass, SHARED)
    assert registry.async_get(played).hidden_by is er.RegistryEntryHider.USER


async def test_cleared_with_playguard(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """The topic is cleared when PlayGuard's module leaves the broker: unavailable, never hidden for that."""
    await _start(hass, tree_entry, state)
    await _tell(hass, SHARED)
    await _tell(hass, "")
    entity_id = _id(hass, "common_played")
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
    assert er.async_get(hass).async_get(entity_id).hidden_by is None
    assert tree_entry.runtime_data.common is None


@pytest.mark.parametrize("keep", [True, False])
async def test_console_asleep(hass: HomeAssistant, mqtt_mock, state: dict, keep: bool) -> None:
    """The console itself away: its entities keep what it last told, or are unavailable, as the entry's
    option says for all of them."""
    await _start(hass, _entry(**{CONF_KEEP_VALUES: keep}), state)
    await _tell(hass, SHARED)
    await _tell(hass, "offline", f"{TREE}/availability")
    assert _state(hass, "common_played").state == ("75" if keep else STATE_UNAVAILABLE)
    assert _state(hass, "common_console_lost").state == (STATE_OFF if keep else STATE_UNAVAILABLE)


async def test_known_after_a_restart(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """The entities a start finds in the registry are there at once, before the console speaks."""
    await _start(hass, tree_entry, state)
    await _tell(hass, SHARED)
    ids = [_id(hass, d.key) for d in GROUP_ENTITIES]
    assert await hass.config_entries.async_unload(tree_entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_setup(tree_entry.entry_id)
    await hass.async_block_till_done()
    for entity_id in ids:
        assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
        assert er.async_get(hass).async_get(entity_id).hidden_by is None  # nothing told yet: nothing changes
    async_fire_mqtt_message(hass, f"{TREE}/availability", "online", retain=True)
    await _tell(hass, AWAY, retain=True)
    assert _state(hass, "common_console_lost").state == STATE_ON


async def test_newer_schema_is_not_read(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """A common time of a schema this integration does not know keeps the last one read, and a repair says so."""
    await _start(hass, tree_entry, state)
    await _tell(hass, SHARED)
    await _tell(hass, {**AWAY, "schema": 2, "played_min": 5})
    assert _state(hass, "common_played").state == "75"
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"newer_schema_{CONSOLE_ID}") is not None
    await _tell(hass, AWAY)
    assert _state(hass, "common_played").state == "90"
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"newer_schema_{CONSOLE_ID}") is None


async def test_settings_in_conflict(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """Two consoles changed the group at once: a repair says to save it again, until one of them did."""
    await _start(hass, tree_entry, state)
    issues, issue_id = ir.async_get(hass), f"common_conflict_{CONSOLE_ID}"
    await _tell(hass, SHARED)
    assert issues.async_get_issue(DOMAIN, issue_id) is None
    await _tell(hass, {**SHARED, "conflict": True})
    issue = issues.async_get_issue(DOMAIN, issue_id)
    assert issue is not None and issue.translation_key == "common_conflict"
    assert issue.translation_placeholders == {"name": "Salon"}
    assert issue.learn_more_url == "https://ha.boreale.dev/repairs/#common_conflict"
    assert issue.is_fixable is False and issue.severity is ir.IssueSeverity.WARNING
    assert _state(hass, "common_time").attributes["conflict"] is True
    await _tell(hass, SHARED)
    assert issues.async_get_issue(DOMAIN, issue_id) is None
    await _tell(hass, {**SHARED, "conflict": True})
    await _tell(hass, NO_GROUP)  # unlinked: nothing left to disagree on
    assert issues.async_get_issue(DOMAIN, issue_id) is None


async def test_diagnostics(hass: HomeAssistant, hass_client, mqtt_mock, tree_entry, state: dict) -> None:
    await _start(hass, tree_entry, state)
    await _tell(hass, AWAY)
    diagnostics = await get_diagnostics_for_config_entry(hass, hass_client, tree_entry)
    assert diagnostics["common"]["status"] == "degraded"
    assert diagnostics["common"]["members"][0]["how"] == "away"


# ---- the parents' phones ----


@pytest.fixture
def phones(hass: HomeAssistant):
    app = Phones()
    hass.config.components.add("mobile_app")
    with patch("custom_components.boreale.alerts.async_get_device_automation_platform", AsyncMock(return_value=app)):
        yield app


def _told(phones: Phones) -> list[tuple[str | None, str, str]]:
    said = [(n.title, n.message, n.data["tag"]) for n in phones.sent]
    phones.sent.clear()
    return said


def _alerts(hass: HomeAssistant, *when: str) -> dict[str, Any]:
    return {CONF_ALERTS: {"phones": [add_phone(hass, "Pixel")], "when": list(when), "before": 10, "minutes": 15}}


TAG = f"boreale_{OTHER}_lost"
LOST = (
    "1a2b3c4d is out of the group",
    "Out of reach or asleep: 15 min of the common play time are kept for it until it is back. "
    "The count may be off meanwhile.",
    TAG,
)


async def test_phones_told_of_a_lost_console(hass: HomeAssistant, mqtt_mock, state: dict, phones: Phones) -> None:
    """Told once when a linked console goes out of reach, taken away when it is back."""
    await _start(hass, _entry(**_alerts(hass, "console_lost")), state)
    await _tell(hass, SHARED)
    assert _told(phones) == []
    await _tell(hass, AWAY)
    assert _told(phones) == [LOST]
    await _tell(hass, {**AWAY, "played_min": 95, "left_min": 25})  # still away: said once
    assert _told(phones) == []
    await _tell(hass, SHARED)
    assert _told(phones) == [(None, "clear_notification", TAG)]
    await _tell(hass, AWAY)
    assert _told(phones) == [LOST]
    await _tell(hass, NO_GROUP)  # unlinked while it was away: nothing left to wait for
    assert _told(phones) == [(None, "clear_notification", TAG)]


async def test_phones_name_a_console_set_up_here(hass: HomeAssistant, mqtt_mock, state: dict, phones: Phones) -> None:
    await _start(hass, _entry(OTHER), _named(state, "Chambre"), OTHER)
    await _start(hass, _entry(**_alerts(hass, "console_lost")), state)
    await _tell(hass, SHARED)
    await _tell(hass, AWAY)
    [(title, _text, tag)] = _told(phones)
    assert title == "Chambre is out of the group" and tag == TAG


async def test_phones_not_told_of_old_news(hass: HomeAssistant, mqtt_mock, state: dict, phones: Phones) -> None:
    """What Home Assistant finds when it starts is no news, nor is the last word of a console itself away."""
    entry = _entry(**_alerts(hass, "console_lost"))
    await _start(hass, entry, state)
    await _tell(hass, AWAY, retain=True)
    assert _told(phones) == []
    await _tell(hass, SHARED)
    assert _told(phones) == [(None, "clear_notification", TAG)]
    await _tell(hass, "offline", f"{TREE}/availability")
    await _tell(hass, AWAY)  # a retained word handed over while the console sleeps
    assert _told(phones) == []
    await _tell(hass, "")  # PlayGuard's module left
    assert _told(phones) == []
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_phones_alert_not_chosen(hass: HomeAssistant, mqtt_mock, state: dict, phones: Phones) -> None:
    await _start(hass, _entry(**_alerts(hass, "time_up")), state)
    await _tell(hass, SHARED)
    await _tell(hass, AWAY)
    assert _told(phones) == []


async def test_platform_is_only_the_ones_it_has() -> None:
    assert {d.platform for d in GROUP_ENTITIES} == {
        Platform.SENSOR,
        Platform.BINARY_SENSOR,
        Platform.NUMBER,
        Platform.BUTTON,
    }


PLAYROOM = f"boreale/{OTHER}"


def _auto(state: dict) -> dict:
    """A console that carries remote orders out without asking."""
    return {**state, "link": {**state.get("link", {}), "policy": "auto"}}


def _sent(mqtt_mock) -> list[tuple[str, str]]:
    """The orders published for a group: (topic, value)."""
    out = []
    for call in mqtt_mock.async_publish.call_args_list:
        topic, payload = call.args[0], call.args[1]
        if "/playguard/group_" in topic and topic.endswith("/set"):
            value = json.loads(payload)["value"] if payload.startswith("{") else payload
            out.append((topic.removesuffix("/set").replace("/playguard/", " "), value))
    return out


def _device(hass: HomeAssistant, console_id: str = CONSOLE_ID) -> str:
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(Platform.SENSOR, DOMAIN, f"{console_id}_common_time")
    assert entity_id
    return str(registry.async_get(entity_id).device_id)


async def _linked_pair(hass: HomeAssistant, entry: MockConfigEntry, state: dict) -> None:
    """Both consoles set up and on the broker, sharing their time."""
    await _start(hass, _entry(OTHER), _named(_auto(state), "Chambre"), OTHER)
    await _start(hass, entry, _auto(state))
    await _tell(hass, SHARED)
    await _tell(hass, {**SHARED, "members": [{**MEMBER, "id": CONSOLE_ID}]}, f"{PLAYROOM}/playguard/common")


async def test_extra_time_is_shown(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    await _start(hass, tree_entry, state)
    await _tell(hass, {**SHARED, "extra_min": 30})
    assert _state(hass, "common_extra").state == "30"
    assert _state(hass, "group_offline_cap").state == "15"


async def test_group_orders_from_the_entities(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """A button and the number send their order to this console; extra time is stamped as a one-shot."""
    await _start(hass, tree_entry, _auto(state))
    await _tell(hass, SHARED)
    button = _id(hass, "group_add_bonus_time_30")
    number = _id(hass, "group_offline_cap")
    await hass.async_block_till_done()
    with patch("custom_components.boreale.coordinator.ORDER_TIMEOUT", 0):
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
        await hass.services.async_call("number", "set_value", {"entity_id": number, "value": 20}, blocking=True)
    assert _sent(mqtt_mock) == [(f"{TREE} group_add_bonus_time_30", "PRESS"), (f"{TREE} group_offline_cap", "20")]


async def test_an_action_orders_one_console_of_a_group(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    """Both consoles of a group targeted: one order; and it goes to the one that is there."""
    await _linked_pair(hass, tree_entry, state)
    target = {"device_id": [_device(hass), _device(hass, OTHER)], "minutes": 45}
    with patch("custom_components.boreale.coordinator.ORDER_TIMEOUT", 0):
        await hass.services.async_call(DOMAIN, "add_group_bonus_time", target, blocking=True)
        assert len(_sent(mqtt_mock)) == 1
        mqtt_mock.async_publish.reset_mock()
        async_fire_mqtt_message(hass, f"{TREE}/availability", "offline")
        await hass.async_block_till_done()
        await hass.services.async_call(
            DOMAIN, "set_group_offline_buffer", {"device_id": _device(hass), "minutes": 0}, blocking=True
        )
    assert _sent(mqtt_mock) == [(f"{PLAYROOM} group_offline_cap", "0")]


async def test_no_group_order_without_a_group(hass: HomeAssistant, mqtt_mock, tree_entry, state: dict) -> None:
    await _start(hass, tree_entry, state)
    await _tell(hass, SHARED)
    device = _device(hass)
    await _tell(hass, NO_GROUP)
    with pytest.raises(ServiceValidationError) as error:
        await hass.services.async_call(
            DOMAIN, "add_group_bonus_time", {"device_id": device, "minutes": 30}, blocking=True
        )
    assert error.value.translation_key == "not_linked"
    assert _sent(mqtt_mock) == []


async def test_no_group_order_under_ask_without_a_playguard_that_confirms(
    hass: HomeAssistant, mqtt_mock, tree_entry, state: dict
) -> None:
    """Under "ask" the console would never carry it out: refused at once, nothing left on the broker."""
    await _start(hass, tree_entry, {**state, "link": {**state.get("link", {}), "policy": "ask"}})
    await _tell(hass, SHARED)
    with pytest.raises(ServiceValidationError) as error:
        await hass.services.async_call(
            DOMAIN, "set_group_offline_buffer", {"device_id": _device(hass), "minutes": 30}, blocking=True
        )
    assert error.value.translation_key == "group_needs_auto"
    assert _sent(mqtt_mock) == []


async def test_a_group_order_is_confirmed_on_the_console(
    hass: HomeAssistant, mqtt_mock, tree_entry, state: dict, hass_admin_user, freezer
) -> None:
    """Under "ask" with a PlayGuard that confirms for the group: the order goes out, and the card is told
    that it waits, then what became of it, for a while."""
    await _start(hass, tree_entry, {**state, "link": {**state.get("link", {}), "policy": "ask"}})
    await _tell(hass, {"schema": 1, "modules": {"playguard": {"group_confirm": True}}}, f"{TREE}/capabilities")
    await _tell(hass, SHARED)
    console = tree_entry.runtime_data

    async def card() -> list[dict]:
        seen = await dashboard.async_console(hass, console, hass_admin_user)
        return [{k: v for k, v in order.items() if k != "at"} for order in seen["common"]["orders"]]

    with patch("custom_components.boreale.coordinator.ORDER_TIMEOUT", 0):
        await hass.services.async_call(
            DOMAIN, "add_group_bonus_time", {"device_id": _device(hass), "minutes": 30}, blocking=True
        )
    assert _sent(mqtt_mock) == [(f"{TREE} group_add_bonus_time", "30")]
    event = {"schema": 1, "entity": "group_add_bonus_time", "payload": "30", "rc": None}
    waiting = {"event_type": "command_waiting", "reason": "waiting_for_confirmation"}
    order = {"entity": "group_add_bonus_time", "payload": "30"}
    for kind, reason, status in (
        ("command_applied", None, "applied"),
        ("command_rejected", "not_confirmed", "refused"),
        ("command_rejected", "expired", "expired"),
    ):
        await _tell(hass, event | waiting, f"{TREE}/playguard/event")
        assert await card() == [order | {"status": "waiting"}]
        await _tell(hass, event | {"event_type": kind, "reason": reason}, f"{TREE}/playguard/event")
        assert await card() == [order | {"status": status}]
    freezer.tick(GROUP_OUTCOME_S + 1)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert await card() == []


async def test_a_group_order_carried_out_at_once_leaves_the_card_alone(
    hass: HomeAssistant, mqtt_mock, tree_entry, state: dict
) -> None:
    await _start(hass, tree_entry, {**state, "link": {**state.get("link", {}), "policy": "auto"}})
    await _tell(hass, SHARED)
    event = {"schema": 1, "entity": "group_offline_cap", "payload": "20", "event_type": "command_applied"}
    await _tell(hass, event, f"{TREE}/playguard/event")
    assert tree_entry.runtime_data.group_orders == {}


async def test_a_console_behind_on_the_settings(
    hass: HomeAssistant, mqtt_mock, tree_entry, state: dict, freezer
) -> None:
    """A linked console that keeps older play-time settings for minutes is a repair, on the one that is ahead."""
    await _linked_pair(hass, tree_entry, state)
    registry = ir.async_get(hass)
    issue = f"common_out_of_step_{CONSOLE_ID}"
    await _tell(hass, {"schema": 1, "time": {"rev": 8}}, f"{TREE}/playguard/group")
    await _tell(hass, {"schema": 1, "time": {"rev": 7}}, f"{PLAYROOM}/playguard/group")
    assert registry.async_get_issue(DOMAIN, issue) is None  # it has a few minutes to take them
    freezer.tick(STEP_DELAY_S + 1)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    found = registry.async_get_issue(DOMAIN, issue)
    assert found and found.translation_placeholders["behind"] == "Chambre"
    assert registry.async_get_issue(DOMAIN, f"common_out_of_step_{OTHER}") is None
    await _tell(hass, {"schema": 1, "time": {"rev": 8}}, f"{PLAYROOM}/playguard/group")
    assert registry.async_get_issue(DOMAIN, issue) is None
