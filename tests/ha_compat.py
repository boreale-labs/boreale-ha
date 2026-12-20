"""The repair issues' link to their entry, for a test bench older than the
Home Assistant the integration asks for (hacs.json: 2026.11, which adds
`config_entry_id` and `async_refresh_issues`). On a bench that has them
nothing is changed; on an older one `async_create_issue` takes the argument
and remembers it, and `async_refresh_issues` does what Home Assistant's does
(it deletes the issues of the set that were not created again), so that what
the integration asks of Home Assistant can still be checked. What Home Assistant
then does with the link (hiding the issues of a disabled entry, deleting those
of a removed one) is its own, and is only tested where it exists (`HAS_ENTRY_LINK`)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import inspect
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

HAS_ENTRY_LINK = "config_entry_id" in inspect.signature(ir.async_create_issue).parameters
OWNERS: dict[tuple[str, str], str | None] = {}  # (domain, issue_id) -> the entry it was last created for


def owner(domain: str, issue_id: str) -> str | None:
    """The entry an issue was last created for (the bench's own record on an older Home Assistant)."""
    if HAS_ENTRY_LINK:
        issue = ir.async_get(_hass()).async_get_issue(domain, issue_id)
        return issue.config_entry_id if issue else None
    return OWNERS.get((domain, issue_id))


def _hass() -> HomeAssistant:
    from homeassistant.core import async_get_hass

    return async_get_hass()


def install(monkeypatch: Any) -> None:
    if HAS_ENTRY_LINK:
        return
    OWNERS.clear()
    create = ir.async_create_issue

    def async_create_issue(
        hass: HomeAssistant, domain: str, issue_id: str, *, config_entry_id: str | None = None, **kwargs: Any
    ) -> None:
        OWNERS[(domain, issue_id)] = config_entry_id
        create(hass, domain, issue_id, **kwargs)

    @contextmanager
    def async_refresh_issues(
        hass: HomeAssistant,
        domain: str,
        *,
        issue_id_pattern: str | re.Pattern[str] | None = None,
        config_entry_id: str | None = None,
    ) -> Iterator[None]:
        selected = [
            issue_id
            for (issue_domain, issue_id) in ir.async_get(hass).issues
            if issue_domain == domain
            and (issue_id_pattern is None or re.match(issue_id_pattern, issue_id))
            and (config_entry_id is None or OWNERS.get((domain, issue_id)) == config_entry_id)
        ]
        for issue_id in selected:
            OWNERS.pop((domain, issue_id), None)  # back when created again
        yield
        for issue_id in selected:
            if (domain, issue_id) not in OWNERS:
                ir.async_delete_issue(hass, domain, issue_id)

    monkeypatch.setattr(ir, "async_create_issue", async_create_issue)
    monkeypatch.setattr(ir, "async_refresh_issues", async_refresh_issues, raising=False)
