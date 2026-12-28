"""A Switch 2 beside a Switch 1: its model, its system, and nothing of Atmosphère's."""

from __future__ import annotations

from homeassistant.const import STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.boreale.const import CONF_UNPUBLISHED, DOMAIN
from custom_components.boreale.entities import BY_KEY, ENTITIES, MODELS

from .conftest import CONSOLE_ID, fixture, publish

SWITCH1 = [d for d in ENTITIES if d.switch1]
SWITCH2_ONLY = [d for d in ENTITIES if d.switch2]


def _switch2_system(**hardware: str | None) -> dict:
    doc = fixture("system.json")
    doc["platform"] = "switch2"
    doc["versions"] |= {"atmosphere": None, "hekate": None, "kaihen": "20261219.1"}
    doc["hardware"] |= {"model": None, "system": None, "prodinfo_blanked": None} | hardware
    return doc


def _there(hass: HomeAssistant, key: str) -> str | None:
    return er.async_get(hass).async_get_entity_id(BY_KEY[key].platform, DOMAIN, f"{CONSOLE_ID}_{key}")


def _state(hass: HomeAssistant, key: str) -> str:
    entity_id = _there(hass, key)
    assert entity_id is not None, key
    state = hass.states.get(entity_id)
    assert state is not None
    return state.state


def _device(hass: HomeAssistant, entry) -> dr.DeviceEntry:
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, CONSOLE_ID), entry.entry_id)
    assert device is not None
    return device


async def test_a_switch_2(hass: HomeAssistant, setup) -> None:
    assert {d.key for d in SWITCH1} == {
        "atmosphere",
        "atmosphere_update",
        "hekate",
        "hekate_update",
        "system_storage",
        "prodinfo_blanked",
    }
    assert all(_there(hass, d.key) for d in SWITCH1)

    publish(hass, "system", _switch2_system())
    await hass.async_block_till_done()

    device = _device(hass, setup)
    assert (device.model, device.model_id) == ("Nintendo Switch 2", "BEE-001")
    assert device.sw_version == "23.0.1 · kaiHEN 20261219.1"
    assert not [d.key for d in SWITCH1 if _there(hass, d.key)]
    assert _there(hass, "model") and _there(hass, "screen_time_remaining")
    assert all(_there(hass, d.key) for d in SWITCH2_ONLY)
    assert "switch2" in setup.data[CONF_UNPUBLISHED]

    # The same after a restart, before and after its documents arrive again.
    await hass.config_entries.async_reload(setup.entry_id)
    await hass.async_block_till_done()
    assert not [d.key for d in SWITCH1 if _there(hass, d.key)]
    publish(hass, "system", _switch2_system(), retain=True)
    await hass.async_block_till_done()
    assert not [d.key for d in SWITCH1 if _there(hass, d.key)]


async def test_the_model_names_a_switch_2(hass: HomeAssistant, setup) -> None:
    doc = _switch2_system(model="switch2")
    del doc["platform"]
    publish(hass, "system", doc)
    await hass.async_block_till_done()
    assert _device(hass, setup).model == "Nintendo Switch 2"
    assert MODELS[-1] == "switch2"


async def test_a_switch_1_keeps_everything(hass: HomeAssistant, setup) -> None:
    publish(hass, "system", fixture("system.json"))
    await hass.async_block_till_done()
    assert _device(hass, setup).model_id == "HEG-001"
    assert all(_there(hass, d.key) for d in SWITCH1)
    assert not [d.key for d in SWITCH2_ONLY if _there(hass, d.key)]
    assert "switch2" not in setup.data.get(CONF_UNPUBLISHED, [])


async def _says(hass: HomeAssistant, state: dict, doc: dict) -> None:
    """A Switch 2's first document reloads the entry: the broker then hands its retained ones over again."""
    publish(hass, "system", doc, retain=True)
    await hass.async_block_till_done()
    publish(hass, "availability", "online", retain=True)
    publish(hass, "state", state, retain=True)
    publish(hass, "system", doc, retain=True)
    await hass.async_block_till_done()


async def test_the_kaihen_fork_is_named(hass: HomeAssistant, setup, state: dict) -> None:
    doc = _switch2_system(model="switch2")
    doc["versions"]["kaihen_fork"] = "sean"
    await _says(hass, state, doc)
    assert _device(hass, setup).sw_version == "23.0.1 · kaiHEN 20261219.1 (Sean)"
    assert _state(hass, "kaihen") == "20261219.1"
    assert _state(hass, "kaihen_fork") == "sean"

    # One it cannot tell, or one a newer agent names, is not an error.
    for fork in ("unknown", "newer", None, ["sean"]):
        doc["versions"]["kaihen_fork"] = fork
        publish(hass, "system", doc)
        await hass.async_block_till_done()
        assert _device(hass, setup).sw_version == "23.0.1 · kaiHEN 20261219.1", fork
        assert _state(hass, "kaihen_fork") == ("unknown" if fork == "unknown" else STATE_UNKNOWN), fork


async def test_an_older_agent_on_a_switch_2(hass: HomeAssistant, setup, state: dict) -> None:
    doc = _switch2_system()
    del doc["versions"]["kaihen"]
    await _says(hass, state, doc)
    assert _device(hass, setup).sw_version == "23.0.1"
    assert _state(hass, "kaihen") == STATE_UNKNOWN
