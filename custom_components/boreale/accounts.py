"""The console's user accounts, and the entity ids of their sensors.

An account's sensors created before the console said its name have the start of
the account's id in their entity id (`…_a1b2c3d4`). A repair offers to put the
name there instead. Never done alone: automations and dashboards may use the id.
"""

from __future__ import annotations

import re

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.util import slugify

from .const import DOMAIN
from .coordinator import PlayGuardConsole
from .docs import learn_more

ACCOUNT_IDS = "account_ids"


def short_id(uid: str) -> str:
    """What stands for an account without a name: the start of its id."""
    return uid[:8]


def account_ids(console: PlayGuardConsole) -> set[str]:
    """The accounts the console speaks of (upper case): named, or with play
    time in the play log or the week."""
    uids = set(console.names.get("accounts") or {})
    for doc in [console.activity or {}, *console.finals.values()]:
        uids |= {a.get("uid") for a in doc.get("per_account") or [] if isinstance(a, dict)}
    uids |= {a.get("uid") for a in (console.week or {}).get("accounts") or [] if isinstance(a, dict)}
    return {u.upper() for u in uids if isinstance(u, str) and len(u) == 32}


def registered(hass: HomeAssistant, console: PlayGuardConsole) -> list[tuple[str, er.RegistryEntry]]:
    """The accounts' sensors in the registry, each with its account."""
    prefix = f"{console.console_id}_account_"
    return [
        (e.unique_id.removeprefix(prefix).rsplit("_", 1)[0], e)
        for e in er.async_entries_for_config_entry(er.async_get(hass), console.entry.entry_id)
        if e.domain == Platform.SENSOR and e.unique_id.startswith(prefix)
    ]


def _unreadable(hass: HomeAssistant, console: PlayGuardConsole) -> list[tuple[str, str, re.Pattern[str]]]:
    """(account, entity id, where the start of the account's id is in it)."""
    out = []
    for uid, entry in registered(hass, console):
        code = re.compile(rf"(?<![0-9a-z]){re.escape(short_id(uid).lower())}(?![0-9a-z])")
        if code.search(entry.entity_id.partition(".")[2]):
            out.append((uid, entry.entity_id, code))
    return out


def renames(hass: HomeAssistant, console: PlayGuardConsole) -> dict[str, str]:
    """{entity id: the one with the account's name}, for the accounts named by now.
    Only the code changes, so an id the user edited keeps the rest of it."""
    registry = er.async_get(hass)
    out: dict[str, str] = {}
    for uid, entity_id, code in _unreadable(hass, console):
        name = slugify(console.account_name(uid) or "")
        if not name or name == "unknown":  # not named yet, or a name with nothing an id can hold
            continue
        domain, _, object_id = entity_id.partition(".")
        out[entity_id] = registry.async_get_available_entity_id(
            domain, code.sub(name, object_id), reserved_entity_ids=set(out.values())
        )
    return out


@callback
def async_sync_issue(hass: HomeAssistant, console: PlayGuardConsole) -> None:
    """The repair, while an id has a code its account's name can replace. It is
    deleted only once no id has one: a repair the user ignored would else be
    forgotten at each start, before the names arrive."""
    issue_id = f"{ACCOUNT_IDS}_{console.console_id}"
    if found := renames(hass, console):
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            config_entry_id=console.entry.entry_id,  # gone with the entry
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ACCOUNT_IDS,
            learn_more_url=learn_more(hass, "account_ids"),
            translation_placeholders={
                "name": console.name,
                "ids": "\n".join(f"- `{old}` → `{new}`" for old, new in sorted(found.items())),
            },
            data={"entry_id": console.entry.entry_id},
        )
    elif not _unreadable(hass, console):
        ir.async_delete_issue(hass, DOMAIN, issue_id)


@callback
def async_rename(hass: HomeAssistant, console: PlayGuardConsole) -> None:
    """The repair's answer. Home Assistant moves the history and the statistics with the id."""
    registry = er.async_get(hass)
    for old, new in renames(hass, console).items():
        registry.async_update_entity(old, new_entity_id=new)
