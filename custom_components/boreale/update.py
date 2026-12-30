"""The updates: PlayGuard's and Pulka's versions on the console against their
latest releases on GitHub, with the release notes, and the system's (firmware, Atmosphère,
hekate) and this integration's against what the agent's checks found. Installed on the console itself (PlayGuard offers it
when it checks for updates): nothing to install from here.

Not polled: the release is read when the entity is added, then again with
the console's documents once six hours have passed (a console asleep does
not change its version)."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import Any, cast

import aiohttp
from awesomeversion import AwesomeVersion, AwesomeVersionCompareException
from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.const import EntityCategory, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from . import PlayGuardConfigEntry, bridge, is_bridge, pulka
from .bridge import BridgeConfigEntry
from .const import DOMAIN
from .entities import dig, for_platform
from .entity import PlayGuardEntity
from .pulka import ShelfEntity

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 0
# GitHub's releases: read again after six hours.
CHECK_EVERY = timedelta(hours=6)
RETRY_AFTER = timedelta(minutes=15)  # when GitHub did not answer
RELEASES = "https://api.github.com/repos/boreale-labs/PlayGuard/releases/latest"
SHELF_RELEASES = "https://api.github.com/repos/boreale-labs/Pulka/releases/latest"
TIMEOUT = aiohttp.ClientTimeout(total=20)
SUMMARY_MAX = 255  # Home Assistant's limit for release_summary


def is_newer(latest: str, installed: str) -> bool:
    """Whether `latest` is a newer release than `installed`, as Home Assistant reads `has_update`.

    The build after a `+` is not a version (`1.4.0+abc1234` is the 1.4.0 release),
    a development build (`1.4.0-dev.7`) is older than the release it leads to,
    and versions that cannot be compared but differ count as an update, as
    Home Assistant's own comparison does."""
    latest, installed = latest.partition("+")[0], installed.partition("+")[0]
    if latest == installed:
        return False
    try:
        return AwesomeVersion(latest) > AwesomeVersion(installed)
    except AwesomeVersionCompareException:
        return True


async def async_setup_entry(
    hass: HomeAssistant, entry: PlayGuardConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    if is_bridge(entry):
        bridge.async_add_updates(cast(BridgeConfigEntry, entry), async_add_entities)
        return
    console = entry.runtime_data
    async_add_entities(
        (PlayGuardUpdate if d.latest is None else SystemUpdate)(console, d)
        for d in for_platform(Platform.UPDATE, console.unpublished)
    )
    pulka.async_add(entry, Platform.UPDATE, async_add_entities, ShelfUpdate)


async def async_latest_release(hass: HomeAssistant, url: str = RELEASES) -> dict[str, Any] | None:
    """The latest release at `url` on GitHub: empty when the app has none yet,
    None when it cannot be read."""
    session = async_get_clientsession(hass)
    try:
        async with session.get(url, timeout=TIMEOUT, headers={"Accept": "application/vnd.github+json"}) as resp:
            if resp.status == 404:
                return {}
            resp.raise_for_status()
            release = await resp.json()
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        _LOGGER.debug("The latest release at %s could not be read: %r", url, err)
        return None
    return release if isinstance(release, dict) else None


class ReleaseUpdate(UpdateEntity):
    """An app of the console against its latest release on GitHub. The entity
    gives `installed_version` and `console`, and calls `_check` when it is
    added and at each of the console's documents."""

    console: Any
    releases: str  # the address of the latest release

    _attr_supported_features = UpdateEntityFeature.RELEASE_NOTES

    # Set on the class: the entities' own __init__ does not go on to this one's.
    _release: dict[str, Any] | None = None
    _checked: datetime | None = None

    @callback
    def _check(self) -> None:
        """Reads the latest release again once it is six hours old, or sooner when it could not be read."""
        now = dt_util.utcnow()
        if self._checked is not None and now - self._checked < CHECK_EVERY:
            return
        self._checked = now
        self.console.entry.async_create_background_task(
            self.hass, self._async_read(), f"{self.title} {self.console.console_id} release"
        )

    async def _async_read(self) -> None:
        release = await async_latest_release(self.hass, self.releases)
        if release is not None:  # else the last one read stays
            self._release = release
            self.async_write_ha_state()
        else:
            self._checked = dt_util.utcnow() - CHECK_EVERY + RETRY_AFTER

    @property
    def latest_version(self) -> str | None:
        """The latest release read from GitHub; unknown (not the installed one) until it was read."""
        tag = (self._release or {}).get("tag_name")
        return tag.removeprefix("v") if isinstance(tag, str) and tag else None

    @property
    def has_update(self) -> bool:
        latest, installed = self.latest_version, self.installed_version
        return latest is not None and installed is not None and is_newer(latest, installed)

    @property
    def release_url(self) -> str | None:
        url = (self._release or {}).get("html_url")
        return url if isinstance(url, str) else None

    @property
    def release_summary(self) -> str | None:
        name = (self._release or {}).get("name")
        return name[:SUMMARY_MAX] if isinstance(name, str) and name else None

    async def async_release_notes(self) -> str | None:
        body = (self._release or {}).get("body")
        return body if isinstance(body, str) and body else None


class PlayGuardUpdate(PlayGuardEntity, ReleaseUpdate):
    """PlayGuard on the console: its version (the app's full build, else the
    agent's) and the latest release."""

    follows_clock = True  # counted from the current time

    releases = RELEASES
    _attr_title = "PlayGuard"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._check()

    @callback
    def _handle_update(self) -> None:
        self._check()
        super()._handle_update()

    @property
    def installed_version(self) -> str | None:
        version = (
            dig(self.console.system, ("versions", "app"))
            or dig(self.console.state, ("console", "app_version"))
            or dig(self.console.state, ("console", "agent_version"))
        )
        return version if isinstance(version, str) and version else None


class ShelfUpdate(ShelfEntity, ReleaseUpdate):
    """Pulka on the console: the full build its state gives and the latest
    release. Unlike Pulka's other entities it stays while Pulka is closed (the
    version installed does not change then), neither unavailable nor hidden."""

    releases = SHELF_RELEASES
    _attr_title = "Pulka"
    _attr_entity_category = EntityCategory.CONFIG

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._check()

    @callback
    def _handle_update(self) -> None:
        self._check()
        super()._handle_update()

    @callback
    def _sync_hidden(self) -> None:
        """Never hidden."""

    @property
    def available(self) -> bool:
        return self.console.pulka is not None and (self.console.reachable or self.console.keep_values)

    @property
    def installed_version(self) -> str | None:
        """Pulka's full build ("1.4.0+<commit>", "1.4.0-dev.7+<commit>"). A
        bare number comes from a build from before it said so, which called
        itself 1.0.0 before that release existed: unknown."""
        version = version_of(dig(self.console.pulka, ("version",)))
        return version if version and ("+" in version or "-" in version) else None


def version_of(value: Any) -> str | None:
    """A version as the documents give it: text, without a leading "v"."""
    return value.removeprefix("v") if isinstance(value, str) and value else None


class SystemUpdate(PlayGuardEntity, UpdateEntity):
    """What the console runs (firmware, Atmosphère, hekate) or this
    integration, against the newest version the agent's checks found
    (`latest` of the system document). Nothing is installed from here.
    Without the checks (off by default on the agent) the newest is unknown,
    not "up to date"."""

    _attr_supported_features = UpdateEntityFeature(0)

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self._integration: str | None = None  # this integration's version, for integration_update

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self.definition.key == "integration_update":
            version = (await async_get_integration(self.hass, DOMAIN)).version
            self._integration = str(version) if version else None

    @property
    def installed_version(self) -> str | None:
        if self.definition.key == "integration_update":
            return self._integration
        return version_of(self.read())

    @property
    def latest_version(self) -> str | None:
        return version_of(dig(self.console.system, self.definition.latest))
