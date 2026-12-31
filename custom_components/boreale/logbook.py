"""The console's events in the logbook: "Salon started Kart Rally Deluxe",
"Salon refused Limit Monday: 5000: value out of range". Pulka's too: "Salon
downloaded Kart Rally Deluxe"."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.components.logbook.const import LOGBOOK_ENTRY_MESSAGE, LOGBOOK_ENTRY_NAME
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.translation import async_get_cached_translations

from .const import DOMAIN, EVENT_PLAYGUARD, EVENT_PULKA, SHELF_CAUSES
from .coordinator import PlayGuardConsole


def _console(hass: HomeAssistant, console_id: Any) -> PlayGuardConsole | None:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is not ConfigEntryState.LOADED or not isinstance(entry.runtime_data, PlayGuardConsole):
            continue  # a bridge is no console
        if entry.runtime_data.console_id == console_id:
            return entry.runtime_data
    return None


@callback
def async_describe_events(
    hass: HomeAssistant,
    async_describe_event: Callable[[str, str, Callable[[Event], dict[str, str]]], None],
) -> None:
    """Describes the console's events."""

    @callback
    def describe(event: Event) -> dict[str, str]:
        data = dict(event.data)
        event_type = str(data.get("event_type"))
        console = _console(hass, data.get("console_id"))
        texts = async_get_cached_translations(hass, hass.config.language, "exceptions", DOMAIN)
        key = f"{event_type}_{data.get('blocked_by')}" if event_type == "play_blocked" else event_type
        text = texts.get(f"component.{DOMAIN}.exceptions.logbook_{key}.message")
        values = {
            "game": data.get("game") or data.get("app_id") or "?",
            "minutes": data.get("minutes")
            if event_type in ("time_added", "time_requested")
            else data.get("minutes_left"),
            "order": console.order_text(data, texts) if console else str(data.get("entity")),
            "reason": console.reason_text(data, texts) if console else str(data.get("reason")),
        }
        return {
            LOGBOOK_ENTRY_NAME: console.name if console else "PlayGuard",
            LOGBOOK_ENTRY_MESSAGE: text.format(**values) if text else event_type,
        }

    @callback
    def describe_shelf(event: Event) -> dict[str, str]:
        data = event.data
        event_type = str(data.get("event_type"))
        console = _console(hass, data.get("console_id"))
        texts = async_get_cached_translations(hass, hass.config.language, "exceptions", DOMAIN)

        def told(key: str) -> str | None:
            return texts.get(f"component.{DOMAIN}.exceptions.{key}.message")

        why = None
        if event_type == "download_failed":
            cause = data.get("cause")
            why = (told(f"shelf_cause_{cause}") if cause in SHELF_CAUSES else None) or data.get("reason")
        text = told(f"logbook_{event_type}_why" if why else f"logbook_{event_type}")
        return {
            LOGBOOK_ENTRY_NAME: console.name if console else "Pulka",
            LOGBOOK_ENTRY_MESSAGE: text.format(game=data.get("title") or "?", why=why) if text else event_type,
        }

    async_describe_event(DOMAIN, EVENT_PLAYGUARD, describe)
    async_describe_event(DOMAIN, EVENT_PULKA, describe_shelf)
