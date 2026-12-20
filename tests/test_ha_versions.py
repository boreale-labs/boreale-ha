"""Which Home Assistant the tests run against, and the deprecation signal."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import re

from homeassistant.const import __version__ as HA_VERSION

from .deprecations import deprecations

ROOT = Path(__file__).resolve().parents[1]


def _release(version: str) -> tuple[int, int]:
    """(year, month) of a Home Assistant version: '2026.12.3', '2027.1.0.dev20261220' ..."""
    match = re.match(r"(\d+)\.(\d+)", version)
    assert match, version
    return int(match.group(1)), int(match.group(2))


def test_tests_run_on_the_release_hacs_asks_for() -> None:
    """The harness is never older than the minimum release the integration announces:
    what hacs.json promises is what the suite plays (the Python tests of a release
    older than that would say nothing about it)."""
    minimum = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))["homeassistant"]
    assert _release(HA_VERSION) >= _release(minimum), f"tests on {HA_VERSION}, hacs.json asks for {minimum}"


def test_the_harness_pin_is_not_below_hacs() -> None:
    """requirements_test.txt names one Home Assistant release (pytest-homeassistant's
    version is the release it pins): never below the minimum hacs.json announces (the
    nightly run plays the minimum itself, and `dev`, over it)."""
    pin = re.search(r"^pytest-homeassistant==(\S+)", (ROOT / "requirements_test.txt").read_text(), re.M)
    assert pin, "requirements_test.txt pins pytest-homeassistant"
    minimum = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))["homeassistant"]
    assert _release(pin.group(1)) >= _release(minimum)


def test_a_deprecation_of_ours_is_seen() -> None:
    """The detector itself, on the lines Home Assistant writes."""
    ours = logging.LogRecord(
        "homeassistant.helpers.frame",
        logging.WARNING,
        __file__,
        1,
        "The deprecated function 'x' was called from the boreale integration; this will stop working "
        "in Home Assistant 2027.1. Please report it to the author of the 'boreale' custom integration",
        None,
        None,
    )
    other = logging.LogRecord(
        "homeassistant.helpers.frame",
        logging.WARNING,
        __file__,
        1,
        "Detected that integration 'hue' uses a deprecated function",
        None,
        None,
    )
    quiet = logging.LogRecord("custom_components.boreale", logging.INFO, __file__, 1, "deprecated, boreale", None, None)
    assert deprecations([ours, other, quiet]) == [f"homeassistant.helpers.frame: {ours.getMessage()}"]
