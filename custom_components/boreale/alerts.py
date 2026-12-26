"""The alerts on the parents' phones: play about to end, the day's limit
reached, bedtime. Set in the console's options (`alerts`), sent through the
Home Assistant app.

One notification per console on a phone: each new one takes the place of the
last. Where extra time helps (the day's limit, never bedtime), it has a button
that gives some, and what the console answers replaces it."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from datetime import datetime, time, timedelta
import logging
import math
from typing import Any, Final

from homeassistant.components.device_automation import DeviceAutomationType, async_get_device_automation_platform
from homeassistant.const import CONF_DEVICE_ID, CONF_DOMAIN, CONF_TYPE
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util

from . import play
from .const import (
    ALERT_BEDTIME,
    ALERT_TIME_LEFT,
    ALERT_TIME_UP,
    CONF_BEFORE,
    CONF_MINUTES,
    CONF_PHONES,
    CONF_WHEN,
    DOMAIN,
    WRITE_TIMER,
)
from .coordinator import APPLIED, WAITING, PlayGuardConsole
from .dashboard import async_dashboard_path

_LOGGER = logging.getLogger(__name__)

PHONE_DOMAIN: Final = "mobile_app"
EVENT_BUTTON: Final = "mobile_app_notification_action"
BUTTON: Final = "BOREALE_MORE"
# How long a notification's button gives extra time: one found the next morning does not.
BUTTON_VALID: Final = timedelta(hours=1)
# The time left is counted in whole minutes, so it may go back up by one between two states:
# only more than this is extra time (the smallest is five minutes).
ROUNDING: Final = timedelta(minutes=2)
# How long after a game was last seen a block still interrupts somebody.
JUST_PLAYED: Final = timedelta(minutes=5)
# At bedtime the console blocks the games by itself, unless told only to warn: this long after, it has not.
STILL_ON: Final = timedelta(minutes=2)
# Where the clock is read in twelve hours, in English.
TWELVE_HOURS: Final = frozenset({"AU", "CA", "IN", "NZ", "PH", "US"})
COLOR: Final = "#2f6f7e"


async def async_phones(hass: HomeAssistant, devices: Iterable[str] | None = None) -> list[str]:
    """Of these devices (all of them, without any), the phones a notification can be sent to."""
    if PHONE_DOMAIN not in hass.config.components:
        return []
    if devices is None:
        registry = dr.async_get(hass)
        entries = hass.config_entries.async_entries(PHONE_DOMAIN, include_ignore=False, include_disabled=False)
        devices = [d.id for entry in entries for d in dr.async_entries_for_config_entry(registry, entry.entry_id)]
    platform = await async_get_device_automation_platform(hass, PHONE_DOMAIN, DeviceAutomationType.ACTION)
    return [device for device in devices if await platform.async_get_actions(hass, device)]


async def async_notify(
    hass: HomeAssistant, phones: Iterable[str], message: str, title: str | None, data: dict[str, Any]
) -> None:
    """A notification on each phone. One that cannot be reached does not keep the others from theirs."""
    for phone in phones:
        config: dict[str, Any] = {CONF_DEVICE_ID: phone, CONF_DOMAIN: PHONE_DOMAIN, CONF_TYPE: "notify"}
        config |= {"message": message, "data": data} | ({} if title is None else {"title": title})
        try:
            platform = await async_get_device_automation_platform(hass, PHONE_DOMAIN, DeviceAutomationType.ACTION)
            await platform.async_call_action_from_config(hass, config, {}, None)
        except HomeAssistantError as err:
            _LOGGER.warning("The phone %s cannot be told (removed, or without notifications?): %s", phone, err)


def _tag(console_id: str) -> str:
    return f"{DOMAIN}_{console_id}"


async def async_say_hello(hass: HomeAssistant, console_id: str, name: str, phones: Iterable[str]) -> None:
    """A first notification on the phones just chosen: the parent sees at once that they work."""
    texts = await async_get_translations(hass, hass.config.language, "exceptions", [DOMAIN])
    channel, hello = (texts[f"component.{DOMAIN}.exceptions.alert_{key}.message"] for key in ("channel", "hello"))
    data = {"tag": _tag(console_id), "channel": channel, "color": COLOR}
    await async_notify(hass, phones, hello, name, data)


def clock(hass: HomeAssistant, at: datetime | time) -> str:
    """A time of the day, as it is read where the house is."""
    if isinstance(at, datetime):
        at = dt_util.as_local(at).time()
    if hass.config.country in TWELVE_HOURS and hass.config.language.startswith("en"):
        return f"{at.hour % 12 or 12}:{at:%M %p}"
    return f"{at:%H:%M}"


class Alerts:
    """What the parents are told about one console, while its entry is loaded."""

    def __init__(self, console: PlayGuardConsole, options: dict[str, Any]) -> None:
        self.console = console
        self.hass = console.hass
        self.phones: list[str] = options[CONF_PHONES]
        self.when = frozenset(options[CONF_WHEN])
        self.before = timedelta(minutes=options[CONF_BEFORE])
        self.minutes = int(options[CONF_MINUTES])

        self._asleep = True  # until the console says something new, its state is an old one
        self._old_ts: Any = None
        self._blocked: str | None = None  # why games are blocked, in the last state
        self._playing: tuple[str, datetime] | None = None  # the last game seen, and when
        self._was_playing = False  # in the last state
        # Once the end of play was announced: that day, and the least time left since. (The time left, not
        # the end: a pause moves the end, and is no reason to say it again.)
        self._left: tuple[Any, timedelta] | None = None
        self._night: Any = None  # the evening bedtime was announced
        self._shown: str | None = None  # the alert the phones show now
        self._used: set[str] = set()  # the buttons pressed
        self._timer: CALLBACK_TYPE | None = None
        self._unsubscribe: list[CALLBACK_TYPE] = []
        self._sending = asyncio.Lock()  # one after the other, or an older one could replace a newer one

    @callback
    def async_start(self) -> None:
        self._unsubscribe = [
            self.console.async_add_listener(self._update, clock=True),
            self.hass.bus.async_listen(EVENT_BUTTON, self._on_button),
        ]
        _LOGGER.debug("%s: alerts %s to %d phone(s)", self.console.name, sorted(self.when), len(self.phones))

    @callback
    def async_stop(self) -> None:
        for remove in self._unsubscribe:
            remove()
        self._cancel_timer()

    @callback
    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer()
            self._timer = None

    # -- when --

    @callback
    def _update(self, _now: datetime | None = None) -> None:
        """After each document of the console, and at the time the last call asked for."""
        self._cancel_timer()
        console, state = self.console, self.console.state
        if console.online is not True or console.playguard_absent or state is None:
            # Asleep: nobody plays, and its last state says otherwise until the next one.
            # (Home Assistant started meanwhile knows no other: the first one, once the console is known to be away.)
            if not self._asleep or (self._old_ts is None and (console.online is False or console.playguard_absent)):
                self._asleep, self._old_ts = True, (state or {}).get("ts")
                self._was_playing = False
            return
        first = self._asleep
        if first and self._old_ts is not None and state.get("ts") == self._old_ts:
            return
        self._asleep = False
        now = dt_util.utcnow()
        if self._playing is not None and self._was_playing:
            self._playing = self._playing[0], now  # until this very document
        app_id = play.now_playing(console)
        self._was_playing = app_id is not None
        if app_id is not None:
            self._playing = app_id, now
        self._follow_block(state, now, first)
        times = [self._follow_end(state, now), self._follow_bedtime(state, now, app_id is not None)]
        if wanted := [at for at in times if at is not None]:
            _LOGGER.debug("%s: alerts looked at again at %s", console.name, min(wanted))
            self._timer = async_track_point_in_utc_time(self.hass, self._update, min(wanted))

    @callback
    def _follow_block(self, state: dict[str, Any], now: datetime, first: bool) -> None:
        """Games just blocked while somebody played. (A limit lowered with nobody there interrupts no one.)"""
        timer = state.get("timer") or {}
        before = self._blocked
        self._blocked = (timer.get("blocked_by") or "limit") if timer.get("limit_reached") is True else None
        if self._blocked is None and self._shown in (ALERT_TIME_UP, ALERT_BEDTIME) and before is not None:
            self._clear()  # time given elsewhere, or the morning
        if first or self._blocked in (None, before):
            return
        if self._playing is None or now - self._playing[1] > JUST_PLAYED:
            return
        if self._blocked == "limit" and ALERT_TIME_UP in self.when:
            self._tell(ALERT_TIME_UP, "up", "up_text", button=True)
        elif self._blocked == "bedtime" and ALERT_BEDTIME in self.when:
            bedtime = timer.get("bedtime") or {}
            self._night = _night(bedtime, now) or self._night
            wake = dt_util.parse_time(bedtime.get("end") or "")
            self._tell(ALERT_BEDTIME, "bedtime", "bedtime_blocked" if wake else "blocked", time=wake)

    @callback
    def _follow_end(self, state: dict[str, Any], now: datetime) -> datetime | None:
        """Play about to end: told once, again only after more time was given. Returns when to look again."""
        if ALERT_TIME_LEFT not in self.when or (end := play.play_ends(self.console)) is None:
            return None
        at, why = end
        left, today = at - now, state.get("local_date")
        more = self._left is not None and left > self._left[1] + ROUNDING
        if left > self.before:
            if self._left is not None and not more:
                return None
            self._left = None
            if self._shown == ALERT_TIME_LEFT:
                self._clear()  # its minutes are no longer true
            return at - self.before
        if left <= timedelta():
            return None
        told = self._left is not None and self._left[0] == today
        self._left = today, left if more or self._left is None else min(left, self._left[1])
        if not told or (more and self._shown == ALERT_TIME_LEFT):
            minutes = math.ceil(left.total_seconds() / 60)
            text = "left_limit" if why == "limit" else "left_bedtime"
            self._tell(ALERT_TIME_LEFT, "left", text, button=why == "limit", quiet=told, minutes=minutes, time=at)
        return None

    @callback
    def _follow_bedtime(self, state: dict[str, Any], now: datetime, playing: bool) -> datetime | None:
        """A game still played after bedtime: the console only warns, or its play timer is off."""
        bedtime = (state.get("timer") or {}).get("bedtime") or {}
        if ALERT_BEDTIME not in self.when or not playing or self._blocked is not None:
            return None
        if (night := _night(bedtime, now)) is None:
            return _next(bedtime, now)
        if self._night == night:
            return None
        if now < night + STILL_ON:
            return night + STILL_ON
        self._night = night
        self._tell(ALERT_BEDTIME, "bedtime", "bedtime_playing")
        return None

    # -- what --

    @callback
    def _tell(
        self, alert: str, title: str, message: str, *, button: bool = False, quiet: bool = False, **values: Any
    ) -> None:
        """An alert, with the game when its name is known."""
        console = self.console
        self._shown = alert
        data: dict[str, Any] = {"ttl": 0, "priority": "high", "push": {"interruption-level": "time-sensitive"}}
        if quiet:
            data = {"alert_once": True}
        buttons: list[str] = []
        if button and (refusal := console.timer_refusal) is None:
            buttons = [f"{BUTTON}_{console.console_id}_{self.minutes}_{int(dt_util.utcnow().timestamp()):x}"]
        elif button:
            _LOGGER.info("%s: no extra time from the notification, the console refuses it (%s)", console.name, refusal)
        game = console.game_name(self._playing[0]) if self._playing else None
        self._send(title, message, data, buttons, game=game, **{"minutes": self.minutes, **values})

    @callback
    def _send(
        self,
        title: str | None,
        message: str,
        data: dict[str, Any],
        buttons: list[str] | None = None,
        *,
        game: str | None = None,
        reason: HomeAssistantError | None = None,
        **values: Any,
    ) -> None:
        self.console.entry.async_create_background_task(
            self.hass,
            self._async_send(title, message, data, buttons or [], game, reason, values),
            f"{DOMAIN} {self.console.console_id} alert",
        )

    async def _async_send(
        self,
        title: str | None,
        message: str,
        data: dict[str, Any],
        buttons: list[str],
        game: str | None,
        reason: HomeAssistantError | None,
        values: dict[str, Any],
    ) -> None:
        async with self._sending:
            texts = await self.console.async_texts()
            if isinstance(at := values.get("time"), (datetime, time)):
                values["time"] = clock(self.hass, at)
            values["name"] = self.console.name

            def text(key: str) -> str:
                return texts[f"component.{DOMAIN}.exceptions.{key}.message"].format(**values)

            if reason is not None and reason.translation_domain == DOMAIN and reason.translation_key:
                values |= reason.translation_placeholders or {}
                body = text(reason.translation_key)
            else:
                body = text(f"alert_{message}") if reason is None else str(reason)
            heading = text(f"alert_{title}") if title else self.console.name
            data |= {"tag": _tag(self.console.console_id), "channel": text("alert_channel"), "color": COLOR}
            if buttons:
                values["minutes"] = self.minutes
                more = {"title": text("alert_more"), "authenticationRequired": True}  # not from a locked phone
                data["actions"] = [{"action": action, **more} for action in buttons]
            if (path := await async_dashboard_path(self.hass)) is not None:
                data |= {"url": path, "clickAction": path}  # (iOS, Android)
            _LOGGER.debug("%s: told: %s / %s", self.console.name, title, message or reason)
            body = f"{game} · {body}" if game else body
            await async_notify(self.hass, self.phones, body, heading, data)

    @callback
    def _clear(self) -> None:
        """Takes away an alert that is no longer true."""
        self._shown = None

        async def clear() -> None:
            async with self._sending:
                data = {"tag": _tag(self.console.console_id)}
                await async_notify(self.hass, self.phones, "clear_notification", None, data)

        self.console.entry.async_create_background_task(
            self.hass, clear(), f"{DOMAIN} {self.console.console_id} alert over"
        )

    # -- the button --

    @callback
    def _on_button(self, event: Event) -> None:
        """A button of one of this console's notifications. Its name says all there is to know, so
        it works after a restart of Home Assistant too."""
        name = event.data.get("action")
        if not isinstance(name, str) or not name.startswith(f"{BUTTON}_{self.console.console_id}_"):
            return
        try:
            minutes, sent = name.removeprefix(f"{BUTTON}_{self.console.console_id}_").split("_")
            given, age = int(minutes), dt_util.utcnow().timestamp() - int(sent, 16)
        except ValueError:
            return
        if name in self._used or not 5 <= given <= 180:
            return  # two parents, or a finger twice: once is enough
        self._used.add(name)
        quiet = {"alert_once": True}
        self._shown = None
        if age > BUTTON_VALID.total_seconds():
            _LOGGER.info("%s: extra time asked from a notification of %d min ago: too old", self.console.name, age / 60)
            self._send(None, "old", quiet)
            return
        self.console.entry.async_create_background_task(
            self.hass, self._async_give(given, quiet), f"{DOMAIN} {self.console.console_id} extra time"
        )

    async def _async_give(self, minutes: int, quiet: dict[str, Any]) -> None:
        """Gives the time, then says what came of it."""
        _LOGGER.info("%s: %d more minutes asked from a notification", self.console.name, minutes)
        end = play.play_ends(self.console)
        try:
            answer = await self.console.async_order("add_bonus_time", WRITE_TIMER, str(minutes))
        except HomeAssistantError as err:
            self._send(None, "", quiet, reason=err)
            return
        if answer == APPLIED:
            until = self._put_off(end, minutes)
            self._send("given", "left_limit" if until else "given_text", quiet, minutes=minutes, time=until)
        else:
            self._send(None, "waiting" if answer == WAITING else "sent", quiet, minutes=minutes)

    def _put_off(self, end: tuple[datetime, str] | None, minutes: int) -> datetime | None:
        """When play ends with these minutes more: bedtime still comes at its time."""
        if end is None or end[1] != "limit":
            return None
        later = end[0] + timedelta(minutes=minutes)
        bedtime = _next(((self.console.state or {}).get("timer") or {}).get("bedtime") or {}, end[0])
        return later if bedtime is None else min(later, bedtime)


def _start(bedtime: dict[str, Any]) -> time | None:
    return dt_util.parse_time(bedtime.get("start") or "") if bedtime.get("enabled") else None


def _next(bedtime: dict[str, Any], now: datetime) -> datetime | None:
    """The next time bedtime comes."""
    if (start := _start(bedtime)) is None:
        return None
    local = dt_util.as_local(now)
    at = datetime.combine(local.date(), start, local.tzinfo)
    return dt_util.as_utc(at if at > local else at + timedelta(days=1))


def _night(bedtime: dict[str, Any], now: datetime) -> datetime | None:
    """When the night we are in began; None in the day. Without a wake-up time, it ends at midnight."""
    if (start := _start(bedtime)) is None:
        return None
    end = dt_util.parse_time(bedtime.get("end") or "") or time()
    local = dt_util.as_local(now)
    today = datetime.combine(local.date(), start, local.tzinfo)
    if local.time() >= start and (end <= start or local.time() < end):
        return dt_util.as_utc(today)
    if end <= start and local.time() < end:
        return dt_util.as_utc(today - timedelta(days=1))
    return None
