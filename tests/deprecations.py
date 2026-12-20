"""Home Assistant's deprecations that come from this integration.

Home Assistant does not break an integration the day it drops an API: it logs a
warning (`report_usage`, `report_deprecated`...) for a few releases, and its
release blog names the same phrase to look for. A test that fails on that line is
how a deprecation of 2027.x shows up in the nightly run against HA `dev` (and in a
PR, on the release the tests install) before it becomes an error for a user.
"""

from __future__ import annotations

import logging

# What marks a record as ours: the integration's domain, or its folder, in the
# message ("... detected in integration boreale at custom_components/boreale/...").
OURS = ("custom_components/boreale", "integration boreale", "'boreale'", '"boreale"')
# Home Assistant's own words for it (`helpers/frame.py`, `helpers/deprecation.py`).
SIGNS = ("deprecat", "will stop working", "will be removed", "will break")


def deprecations(records: list[logging.LogRecord]) -> list[str]:
    """The warnings and errors among `records` that are a deprecation of this integration."""
    found: list[str] = []
    for record in records:
        if record.levelno < logging.WARNING:
            continue
        message = record.getMessage()
        lowered = message.lower()
        if any(sign in lowered for sign in SIGNS) and any(mark in message for mark in OURS):
            found.append(f"{record.name}: {message}")
    return found
