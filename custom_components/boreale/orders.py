"""What becomes of the orders sent to a console, told as it happens.

An order waits on the broker, retained, until the console has handled it (the agent then empties it). Between
the two it is *pending*: one notification per console says what was sent and what became of it, and a repair
issue stays while an order has had no answer for a moment. Nothing here is stored: after a restart the broker
says again what waits. Nothing is written on the broker either.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
from typing import TYPE_CHECKING, Any, Final

from homeassistant.components import persistent_notification
from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.translation import async_get_cached_translations
from homeassistant.util import dt as dt_util

from .const import CONF_NOTIFY_REFUSED, DOMAIN, ONE_SHOT_ORDERS
from .docs import learn_more

if TYPE_CHECKING:
    from .coordinator import PlayGuardConsole

SENT, CONFIRM, APPLIED, REFUSED, EXPIRED = "sent", "confirm", "applied", "refused", "expired"
PENDING: Final = (SENT, CONFIRM)
# The console's default delay for a one-shot order (`order_ttl_min`, which it does not publish) and the
# difference it allows between the clocks: past both, it refuses the order as too old.
ONE_SHOT_TTL_S: Final = 30 * 60
CLOCK_SKEW_S: Final = 5 * 60
# An order with no answer for this long gets the repair issue.
REPAIR_DELAY_S: Final = 15
# For this long, the same extra time sent again to a console that has not answered is taken for a
# repeated press, and refused. Later it is wanted.
REPEAT_GUARD_S: Final = 60
# How long the notification keeps an outcome.
APPLIED_KEPT_S: Final = 5 * 60
REFUSED_KEPT_S: Final = 60 * 60


def is_one_shot(key: str, value: str) -> bool:
    """Whether the console drops the order once it is too old (const.ONE_SHOT_ORDERS)."""
    return key in ONE_SHOT_ORDERS or (key == "parental_controls" and value == "LOCK")


def is_extra_time(key: str) -> bool:
    """An order that adds time: sent twice and carried out twice, it adds twice."""
    return "add_bonus_time" in key


def extra_minutes(key: str, value: str) -> int:
    """The minutes an order adds, 0 for any other order."""
    if not is_extra_time(key):
        return 0
    amount = value if key.endswith("add_bonus_time") else key.rsplit("_", 1)[-1]
    return int(amount) if amount.isdecimal() else 0


def _read(wire: str) -> tuple[str, int | None]:
    """An order as the broker keeps it: its value, and when it was sent if it says so."""
    if wire.startswith("{"):
        try:
            doc = json.loads(wire)
        except ValueError, RecursionError:
            return wire, None
        if isinstance(doc, dict) and isinstance(value := doc.get("value"), str):
            ts = doc.get("ts")
            return value, ts if type(ts) is int and 0 < ts < 2**33 else None
    return wire, None


@dataclass
class Order:
    """One order, by its topic: the broker keeps only the last value of each."""

    key: str
    value: str
    status: str
    since: float  # when it was first sent, or first seen
    expires: float | None  # when the console will refuse it, None for a setting
    times: int = 1  # sent again while the console was away: still one order
    reason: str | None = None
    rc: Any = None
    shown: datetime | None = None  # when its outcome came


class OrderTracker:
    """The orders of one console, and what the notification and the repair issue say of them."""

    def __init__(self, console: PlayGuardConsole) -> None:
        self.console = console
        self.hass = console.hass
        self.orders: dict[str, Order] = {}
        self._timers: dict[str, CALLBACK_TYPE] = {}
        self.notification = f"{DOMAIN}_{console.console_id}_orders"
        self._issue = f"orders_pending_{console.console_id}"
        self._notified = False

    @property
    def notifies(self) -> bool:
        return bool(self.console.entry.options.get(CONF_NOTIFY_REFUSED, True))

    def pending(self, key: str) -> Order | None:
        order = self.orders.get(key)
        return order if order is not None and order.status in PENDING else None

    def waiting(self) -> list[Order]:
        """What the console has not answered yet, oldest first."""
        return sorted((o for o in self.orders.values() if o.status in PENDING), key=lambda o: o.since)

    @callback
    def seen(self, key: str, wire: str, *, sent: bool = False) -> None:
        """An order on the broker: just sent from here (`sent`), or read there."""
        value, ts = _read(wire)
        now = dt_util.utcnow().timestamp()
        known = self.orders.get(key)
        if known is not None and known.value == value and not sent:
            return  # our own order come back, or said again by the broker
        times = 1
        if sent and known is not None and known.status == SENT and known.value == value:
            times = known.times + 1 if self.console.online is not True else 1
        since = float(ts) if ts and not sent else now
        expires = since + ONE_SHOT_TTL_S + CLOCK_SKEW_S if is_one_shot(key, value) else None
        order = Order(key, value, SENT, since, expires, times)
        self.orders[key] = order
        if expires is not None and expires <= now:
            self._finish(order, EXPIRED)
        else:
            self._schedule(order)
        self.render()

    @callback
    def cleared(self, key: str) -> None:
        """The broker's copy is emptied: handled, or taken back. An outcome already said stays."""
        if self.pending(key) is not None:
            self._drop(key)
            self.render()

    @callback
    def answer(self, status: str, key: str, doc: dict[str, Any]) -> None:
        """The console's answer: `status` is APPLIED, REFUSED or CONFIRM."""
        order = self.orders.get(key)
        if order is None:
            if status == APPLIED:
                return  # carried out, and nobody saw it wait
            value = doc.get("payload")
            now = dt_util.utcnow().timestamp()
            value = value if isinstance(value, str) else ""
            order = self.orders[key] = Order(
                key, value, SENT, now, now + ONE_SHOT_TTL_S + CLOCK_SKEW_S if is_one_shot(key, value) else None
            )
            self._schedule(order)
        reason, rc = doc.get("reason"), doc.get("rc")
        order.reason = reason if isinstance(reason, str) else None
        order.rc = rc
        if status == CONFIRM:
            order.status = CONFIRM
        else:
            self._finish(order, EXPIRED if status == REFUSED and reason == "expired" else status)
        self.render()

    @callback
    def lost_broker(self) -> None:
        """What is emptied while the broker is away is not told: what still waits is said again."""
        for key in [o.key for o in self.waiting()]:
            self._drop(key)
        ir.async_delete_issue(self.hass, DOMAIN, self._issue)

    @callback
    def stop(self) -> None:
        for timer in self._timers.values():
            timer()
        self._timers.clear()

    def _drop(self, key: str) -> None:
        if timer := self._timers.pop(key, None):
            timer()
        self.orders.pop(key, None)

    def _finish(self, order: Order, status: str) -> None:
        order.status, order.shown = status, dt_util.utcnow()
        if timer := self._timers.pop(order.key, None):
            timer()

        @callback
        def _forget(_now: datetime) -> None:
            self._timers.pop(order.key, None)
            self.orders.pop(order.key, None)
            self.render()

        kept = APPLIED_KEPT_S if status == APPLIED else REFUSED_KEPT_S
        self._timers[order.key] = async_call_later(self.hass, kept, _forget)

    def _schedule(self, order: Order) -> None:
        """Comes back when the repair issue is due, then when the order is too old."""
        if timer := self._timers.pop(order.key, None):
            timer()
        now = dt_util.utcnow().timestamp()
        due = order.since + REPAIR_DELAY_S
        at = due if now < due else order.expires
        if at is None:
            return

        @callback
        def _at(_now: datetime) -> None:
            self._timers.pop(order.key, None)
            if order.expires is not None and dt_util.utcnow().timestamp() >= order.expires:
                self._finish(order, EXPIRED)
            else:
                self._schedule(order)
            self.render()

        self._timers[order.key] = async_call_later(self.hass, max(at - now, 0), _at)

    # ---- what is said ----

    def _texts(self) -> dict[str, str]:
        return async_get_cached_translations(self.hass, self.hass.config.language, "exceptions", DOMAIN)

    def _text(self, texts: dict[str, str], key: str, **values: Any) -> str:
        return texts.get(f"component.{DOMAIN}.exceptions.{key}.message", key).format(**values)

    def _line(self, texts: dict[str, str], order: Order) -> str:
        name = self.console.order_text({"entity": order.key, "payload": order.value}, texts)
        if order.status == APPLIED:
            state = self._text(texts, "order_applied")
        elif order.status == REFUSED:
            doc = {"reason": order.reason, "rc": order.rc}
            state = self._text(texts, "order_refused", reason=self.console.reason_text(doc, texts))
        elif order.status == EXPIRED:
            state = self._text(texts, "order_expired")
        else:
            if order.status == CONFIRM:
                state = self._text(texts, "order_confirm")
            elif self.console.online is True:
                state = self._text(texts, "order_no_answer")
            else:
                state = self._text(texts, "order_away")
            if order.expires is None:
                state = f"{state} {self._text(texts, 'order_kept')}"
            else:
                at = dt_util.as_local(dt_util.utc_from_timestamp(order.expires)).strftime("%H:%M")
                state = f"{state} {self._text(texts, 'order_until', time=at)}"
            if order.times > 1:
                state = f"{state} {self._text(texts, 'order_once', times=order.times)}"
        return f"- **{name}**: {state}"

    def _list(self, texts: dict[str, str], orders: list[Order]) -> str:
        lines = [self._line(texts, o) for o in orders]
        adds = [m for o in orders if o.status in PENDING and (m := extra_minutes(o.key, o.value))]
        if len(adds) > 1:
            lines += ["", self._text(texts, "order_extra_total", minutes=sum(adds))]
        return "\n".join(lines)

    @callback
    def render(self) -> None:
        """Brings the notification and the repair issue up to date."""
        texts = self._texts()
        orders = sorted(self.orders.values(), key=lambda o: o.since)
        if orders and self.notifies:
            title = self._text(texts, "orders_title", name=self.console.name)
            persistent_notification.async_create(self.hass, self._list(texts, orders), title, self.notification)
            self._notified = True
        elif self._notified:
            persistent_notification.async_dismiss(self.hass, self.notification)
            self._notified = False

        now = dt_util.utcnow().timestamp()
        late = [o for o in self.waiting() if now >= o.since + REPAIR_DELAY_S]
        if not late:
            ir.async_delete_issue(self.hass, DOMAIN, self._issue)
            return
        if any(o.status == CONFIRM for o in late):
            key = "orders_pending_confirm"
        elif self.console.online is not True:
            key = "orders_pending_away"
        else:
            key = "orders_pending_no_answer"
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._issue,
            config_entry_id=self.console.entry.entry_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=key,
            learn_more_url=learn_more(self.hass, key),
            translation_placeholders={"name": self.console.name, "orders": self._list(texts, late)},
        )
