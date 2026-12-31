"""Diagnostics: what the console last published, its last report included."""

from __future__ import annotations

from typing import Any, cast

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry

from . import PlayGuardConfigEntry, group, is_bridge
from .bridge import BridgeHub

# What may name someone: the console's name and nickname (often a child's),
# the saved profiles' names, the accounts' ids; the serial number, the
# Wi-Fi network's name and the console's address. Game names go too (the ids
# stay), Pulka's last installed game with them.
TO_REDACT = {"name", "nickname", "profiles", "uid", "serial", "ssid", "ip", "last_installed"}

# In Pulka's state, the game being downloaded and the one that failed.
TO_REDACT_PULKA = {"current", "title"}

# The open repairs travel with the diagnostics (Home Assistant 2025.8), with
# their placeholders: the console's name (often a child's), the entities'
# names, the profile's name, the agent and the reason it gave. Home Assistant
# reads this set from 2027.1 on and masks those keys in the issues; before,
# it is unused and harmless.
ISSUE_KEYS_TO_REDACT = {"name", "entities", "profile", "agent", "reason"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: PlayGuardConfigEntry) -> dict[str, Any]:
    """The documents as received, less what may name or locate someone.
    PlayGuard never publishes the PIN or the broker's credentials, and the
    serial number only when asked to; the report is the one the console
    published (Remote access › Publish the diagnostic reports)."""
    if is_bridge(entry):
        hub = cast("BridgeHub", entry.runtime_data)
        return async_redact_data(
            {
                "entry": {"data": dict(entry.data)},
                "online": hub.online,
                "state": hub.state,
                # None: its API is not in the options. Neither its address nor the token is given.
                "maintenance": None
                if (maintenance := hub.maintenance) is None
                else {"answers": maintenance.last_update_success, "document": maintenance.data},
                "waiting_line": None
                if (line := hub.line) is None
                else {"answers": line.last_update_success, "document": line.data},
            },
            {"bridge_id", "uid", "name", "id", "text"},
        )
    console = entry.runtime_data
    return async_redact_data(
        {
            "entry": {"data": dict(entry.data), "options": dict(entry.options)},
            "online": console.online,
            "state": console.state,
            "system": console.system,
            "capabilities": console.capabilities,
            # Pulka's state as the agent relays it (its games' names redacted),
            # and what the integration told the console and still waits for.
            "pulka": {
                "announced": console.has_pulka,
                "module": console.pulka_module,
                "state": async_redact_data(console.pulka, TO_REDACT_PULKA),
            },
            # The common play time of its group of linked consoles (the consoles by their ids).
            "common": console.common,
            "time_settings_revision": group.time_rev(console),
            "integration": {"published_version": console.published_version},
            "orders_waiting": console.orders_waiting,
            "games": {
                "installed": (console.games or {}).get("installed"),
                "listed": len((console.games or {}).get("games") or {}),
            },
            "activity": console.activity,
            "week": console.week,
            "names": {
                "games": len((console.names or {}).get("games") or {}),
                "accounts": len((console.names or {}).get("accounts") or {}),
            },
            "finished_days": sorted(console.finals),
            "last_event": console.last_event,
            "report": console.report,
        },
        TO_REDACT,
    )


async def async_get_device_diagnostics(
    hass: HomeAssistant, entry: PlayGuardConfigEntry, device: DeviceEntry
) -> dict[str, Any]:
    """The console's device: the same as its entry (one console per entry)."""
    return await async_get_config_entry_diagnostics(hass, entry)
