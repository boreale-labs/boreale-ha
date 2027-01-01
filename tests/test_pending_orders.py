"""An order from the moment it is sent: the notification that follows it, the repair issue while it has no
answer, its expiry."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr, issue_registry as ir
import pytest
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.boreale.const import CONF_NOTIFY_REFUSED, CONF_TAKE_OVER, DOMAIN
from custom_components.boreale.orders import extra_minutes

from .conftest import CONSOLE_ID, publish

NOTIFICATION = f"{DOMAIN}_{CONSOLE_ID}_orders"
ISSUE = f"orders_pending_{CONSOLE_ID}"


@pytest.fixture(autouse=True)
def quick():
    """No answer comes in these tests unless they publish one."""
    with patch("custom_components.boreale.coordinator.ORDER_TIMEOUT", 0):
        yield


def _message(hass: HomeAssistant) -> str | None:
    told = persistent_notification._async_get_or_create_notifications(hass).get(NOTIFICATION)
    return told["message"] if told else None


def _issue(hass: HomeAssistant):
    return ir.async_get(hass).async_get_issue(DOMAIN, ISSUE)


async def _send(hass: HomeAssistant, minutes: int = 15) -> None:
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, CONSOLE_ID), entry.entry_id)
    await hass.services.async_call(
        DOMAIN, "add_bonus_time", {"device_id": device.id, "minutes": minutes}, blocking=True
    )


async def _later(hass: HomeAssistant, freezer, seconds: float) -> None:
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def _event(event_type: str, entity: str, payload: str, reason: str | None = None) -> dict:
    return {"schema": 1, "event_type": event_type, "entity": entity, "payload": payload, "reason": reason}


async def _availability(hass: HomeAssistant, value: str) -> None:
    publish(hass, "availability", value)
    await hass.async_block_till_done()


async def test_away_then_applied(hass: HomeAssistant, setup, freezer) -> None:
    await _availability(hass, "offline")
    await _send(hass)
    assert "waiting for the console (asleep, off or out of reach). Expires at" in _message(hass)
    assert _issue(hass) is None  # not for an order just sent
    await _later(hass, freezer, 16)
    assert _issue(hass).translation_key == "orders_pending_away"
    assert "waiting for the console" in _issue(hass).translation_placeholders["orders"]

    await _send(hass)  # again: one order on the broker, not two
    assert "Sent 2 times: it still counts once." in _message(hass)

    await _availability(hass, "online")
    publish(hass, "event", _event("command_applied", "add_bonus_time", "15"))
    publish(hass, "add_bonus_time/set", "")
    await hass.async_block_till_done()
    assert "✅ applied." in _message(hass)
    assert _issue(hass) is None
    await _later(hass, freezer, 5 * 60 + 1)
    assert _message(hass) is None


async def test_total_of_the_extra_time(hass: HomeAssistant, setup) -> None:
    await _availability(hass, "offline")
    await _send(hass, 15)
    publish(hass, "add_bonus_time_30/set", "PRESS")
    await hass.async_block_till_done()
    assert "Extra time waiting: 45 min in all." in _message(hass)


async def test_expires(hass: HomeAssistant, setup, freezer) -> None:
    await _availability(hass, "offline")
    await _send(hass)
    await _later(hass, freezer, 16)
    await _later(hass, freezer, 36 * 60)
    assert "⌛ expired" in _message(hass)
    assert _issue(hass) is None
    # The broker still says the old order: it does not come back as waiting.
    assert setup.runtime_data.tracked.waiting() == []
    await _later(hass, freezer, 60 * 60 + 1)
    assert _message(hass) is None


async def test_a_setting_does_not_expire(hass: HomeAssistant, setup, freezer) -> None:
    await _availability(hass, "offline")
    publish(hass, "limit_mon/set", "90")
    await hass.async_block_till_done()
    await _later(hass, freezer, 16)
    await _later(hass, freezer, 48 * 3600)
    assert "Kept until the console takes it." in _message(hass)
    assert _issue(hass)
    publish(hass, "limit_mon/set", "")  # taken, or taken back
    await hass.async_block_till_done()
    assert _message(hass) is None
    assert _issue(hass) is None


async def test_pressed_again_with_no_answer(hass: HomeAssistant, setup) -> None:
    """A console that is there would add the time twice: refused, saying why."""
    await _send(hass)
    with pytest.raises(ServiceValidationError) as err:
        await _send(hass)
    assert err.value.translation_key == "order_already_waiting"
    await _send(hass, 30)  # another amount is a wanted one
    publish(hass, "event", _event("command_applied", "add_bonus_time", "30"))
    await hass.async_block_till_done()
    await _send(hass, 30)  # answered: wanted again


async def test_to_confirm_on_the_console(hass: HomeAssistant, setup, freezer) -> None:
    await _send(hass)
    publish(hass, "event", _event("command_waiting", "add_bonus_time", "15", "waiting_for_confirmation"))
    await _later(hass, freezer, 16)
    assert "waiting to be accepted on the console" in _message(hass)
    assert _issue(hass).translation_key == "orders_pending_confirm"


async def test_no_answer_and_a_waiting_nobody_sent(hass: HomeAssistant, setup, freezer) -> None:
    publish(hass, "event", _event("command_waiting", "stop_today", "PRESS", "waiting_for_confirmation"))
    await _send(hass)
    await _later(hass, freezer, 16)
    assert "sent, no answer yet" in _message(hass)
    assert _issue(hass)


async def test_option_off_keeps_the_repair(hass: HomeAssistant, setup, freezer) -> None:
    hass.config_entries.async_update_entry(setup, options={CONF_TAKE_OVER: True, CONF_NOTIFY_REFUSED: False})
    await hass.async_block_till_done()
    await _send(hass)
    await _later(hass, freezer, 16)
    assert _message(hass) is None
    assert _issue(hass)


async def test_broker_away(hass: HomeAssistant, setup, freezer) -> None:
    """What is emptied meanwhile is not told: what still waits is said again by the broker."""
    await _send(hass)
    await _later(hass, freezer, 16)
    setup.runtime_data._on_broker(False)
    assert setup.runtime_data.tracked.waiting() == []
    assert _issue(hass) is None


@pytest.mark.parametrize(
    ("key", "value", "minutes"),
    [
        ("add_bonus_time", "20", 20),
        ("group_add_bonus_time_60", "PRESS", 60),
        ("add_bonus_time", "x", 0),
        ("stop_today", "PRESS", 0),
    ],
)
def test_extra_minutes(key: str, value: str, minutes: int) -> None:
    assert extra_minutes(key, value) == minutes


async def test_pressed_again_much_later(hass: HomeAssistant, setup, freezer) -> None:
    await _send(hass)
    freezer.tick(timedelta(seconds=61))
    await _send(hass)
