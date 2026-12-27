"""The maintenance and the waiting line of a Lantern bridge, through the bridge's own API.

The broker carries the bridge's state and one order, not its maintenance: that takes the API
(`/api/bridge/v1`, docs/api.md of lantern-bridge), its address and a token. Whoever wants it gives them in
the bridge's options; without them nothing here runs, and the bridge has no more entities than before.

`GET /maintenance` is read once a minute, and right after the bridge's journal says on the broker that
something changed. The API never closes during a maintenance: the token that began it can end it.

`GET /queue`, how the waiting line goes, is read once a minute too. It counts consoles and names none:
nothing here says who waits, nor for which game (the bridge gives that to `people.read`, not asked for).
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from datetime import datetime, timedelta
import json
import logging
import re
from typing import TYPE_CHECKING, Any

import aiohttp
from homeassistant.const import CONF_TOKEN, CONF_URL
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from yarl import URL

from .const import DOMAIN

if TYPE_CHECKING:
    from .bridge import BridgeConfigEntry

_LOGGER = logging.getLogger(__name__)

SCHEMA = 1
STATES = ["none", "planned", "active"]
RIGHTS = frozenset({"status.read", "maintenance.write"})  # what the token has to hold
EVERY = timedelta(minutes=1)
PATIENCE = 10  # seconds the bridge has to answer
MAX_ANSWER = 64 * 1024  # bytes of an answer that are read: a maintenance is a few hundred
SETTLE = 3  # seconds between the journal's line and what the API says of it
MAX_MESSAGE = 512  # bytes of the words shown on the consoles, as the bridge has it

# What somebody may paste after the bridge's own address: a page of it, or the API's.
_PAGE = re.compile(r"/(admin|account|status|api/bridge)(/.*)?$")


class BridgeApiError(Exception):
    """The API did not do what was asked: `key`, and what the bridge says of it."""

    def __init__(self, key: str, reason: str = "") -> None:
        super().__init__(f"{key}: {reason}" if reason else key)
        self.key, self.reason = key, reason


def bridge_address(text: str) -> str | None:
    """The bridge's address out of what was typed, None when it is none."""
    text = text.strip()
    try:
        url = URL(text if "://" in text else f"http://{text}")
        if url.scheme not in ("http", "https") or not url.host or url.user or url.password:
            return None
        return str(url.with_path(_PAGE.sub("", url.path)).with_query(None).with_fragment(None)).rstrip("/")
    except ValueError:
        return None


def _document(body: bytes) -> dict[str, Any]:
    try:
        doc = json.loads(body)
    except ValueError, RecursionError:
        return {}
    return doc if isinstance(doc, dict) else {}


class BridgeApi:
    """The few addresses of the API that are used here."""

    def __init__(self, hass: HomeAssistant, url: str, token: str) -> None:
        self._session = async_get_clientsession(hass)
        self._base = f"{url}/api/bridge/v1"
        self._token = token

    async def _ask(self, method: str, path: str, body: Mapping[str, Any] | None = None) -> dict[str, Any]:
        try:
            async with (
                asyncio.timeout(PATIENCE),
                self._session.request(
                    method,
                    f"{self._base}{path}",
                    json=body,
                    headers={"Authorization": f"Bearer {self._token}"},
                    allow_redirects=False,  # the token goes to the address that was given, and nowhere else
                ) as answer,
            ):
                status = answer.status
                read = bytearray()
                async for chunk in answer.content.iter_chunked(MAX_ANSWER):
                    read += chunk
                    if len(read) > MAX_ANSWER:
                        break
        except (TimeoutError, aiohttp.ClientError, ValueError) as err:
            raise BridgeApiError("cannot_connect", type(err).__name__) from err
        doc = _document(bytes(read)) if len(read) <= MAX_ANSWER else {}
        detail = doc.get("detail")
        reason = detail if isinstance(detail, str) else f"HTTP {status}"
        if status == 401:
            raise BridgeApiError("invalid_auth", reason)
        if status == 404 or 300 <= status < 400:  # the API is off by default, and its address then is none
            raise BridgeApiError("api_off", reason)
        if status != 200:
            raise BridgeApiError("refused", reason)
        schema = doc.get("schema")
        if not isinstance(schema, int) or isinstance(schema, bool):
            raise BridgeApiError("api_off", "this is not the bridge's API")
        if schema > SCHEMA:
            raise BridgeApiError("newer_api", f"schema {schema}, this version reads {SCHEMA}")
        return doc

    async def async_check(self, name: str | None) -> None:
        """Whether the token opens what is needed, on the bridge of this name (None: not known yet)."""
        rights = (await self._ask("GET", "/token")).get("rights")
        if not isinstance(rights, list) or not RIGHTS.issubset(r for r in rights if isinstance(r, str)):
            raise BridgeApiError("missing_rights")
        if name is not None and (await self._ask("GET", "/status")).get("name") != name:
            raise BridgeApiError("other_bridge")
        await self.async_get()  # a bridge from before the maintenance has the API without this

    async def async_get(self) -> dict[str, Any]:
        return await self._ask("GET", "/maintenance")

    async def async_queue(self) -> dict[str, Any]:
        return await self._ask("GET", "/queue")

    async def async_plan(self, plan: Mapping[str, Any]) -> dict[str, Any]:
        return await self._ask("PUT", "/maintenance", plan)

    async def async_end(self) -> dict[str, Any]:
        return await self._ask("DELETE", "/maintenance")


class BridgeMaintenance(DataUpdateCoordinator[dict[str, Any]]):
    """The maintenance planned or under way, as the bridge last said it."""

    config_entry: BridgeConfigEntry

    def __init__(self, hass: HomeAssistant, entry: BridgeConfigEntry, options: Mapping[str, str]) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{entry.title} maintenance", update_interval=EVERY)
        self.api = BridgeApi(hass, options[CONF_URL], options[CONF_TOKEN])

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.api.async_get()
        except BridgeApiError as err:
            if err.key == "invalid_auth":
                raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="bridge_token_refused") from err
            raise UpdateFailed(str(err)) from err

    @property
    def state(self) -> str | None:
        state = (self.data or {}).get("state")
        return state if state in STATES else None

    def moment(self, key: str) -> datetime | None:
        """One of its times: `start`, `end` or `over`."""
        value = (self.data or {}).get(key)
        return dt_util.parse_datetime(value) if isinstance(value, str) else None

    @property
    def closed_until(self) -> datetime | None:
        """While the bridge is in maintenance, as far as is known: when that is over in any case. It is then
        likely being worked on, so what does not answer is no news."""
        over = self.moment("over") if self.state == "active" else None
        return over if over is not None and dt_util.utcnow() < over else None

    async def async_plan(self, plan: Mapping[str, Any]) -> None:
        await self._async_change(self.api.async_plan(plan))

    async def async_end(self) -> None:
        await self._async_change(self.api.async_end())

    async def _async_change(self, asked: Any) -> None:
        """What the bridge answers is the maintenance as it is now; a refusal is said in its own words."""
        try:
            self.async_set_updated_data(await asked)
        except BridgeApiError as err:
            if err.key == "invalid_auth":
                self.config_entry.async_start_reauth(self.hass)
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="bridge_token_refused") from err
            key = "bridge_unreachable" if err.key == "cannot_connect" else "bridge_refused"
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key=key,
                translation_placeholders={"name": self.config_entry.title, "reason": err.reason},
            ) from err

    @callback
    def async_heard(self, kind: str, _data: dict[str, Any]) -> None:
        """A line of the bridge's journal: read again when it is about the maintenance."""
        if kind.startswith("maintenance_"):
            self.config_entry.async_create_background_task(self.hass, self._async_read_soon(), "boreale maintenance")

    async def _async_read_soon(self) -> None:
        await asyncio.sleep(SETTLE)
        await self.async_refresh()


class BridgeLine(DataUpdateCoordinator[dict[str, Any]]):
    """The waiting line as the bridge last said it: empty with a bridge that has none (an older one)."""

    config_entry: BridgeConfigEntry

    def __init__(self, hass: HomeAssistant, entry: BridgeConfigEntry, api: BridgeApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{entry.title} waiting line", update_interval=EVERY)
        self.api = api

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.api.async_queue()
        except BridgeApiError as err:
            if err.key == "api_off":  # no such address; an API turned off is what the maintenance says
                return {}
            if err.key == "invalid_auth":
                raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="bridge_token_refused") from err
            raise UpdateFailed(str(err)) from err

    def figure(self, key: str) -> int | None:
        """One of its counts: `waiting`, `downloading` or `wait` (seconds)."""
        value = (self.data or {}).get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None

    @property
    def open(self) -> bool | None:
        """Whether a console that asks for a game now waits."""
        value = (self.data or {}).get("open")
        return value if isinstance(value, bool) else None
