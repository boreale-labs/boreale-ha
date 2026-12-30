"""Who plays on the linked consoles, and how long each person played on all of them.

An account id means nothing on another console, so a parent says in PlayGuard which accounts are the same person.
Each console of the group publishes that table, retained, on `<prefix>/<id>/playguard/people` (schema 1, boreale-link's
reference, "Who plays on the linked consoles"). A person's time is the sum of their accounts' play time on the consoles
set up here: each account once, on its own console. An account the table does not name stays on its own, as its
console's account sensors; the dashboard shows it apart.

A person with two accounts or more gets two sensors, today and the last seven days, on the device of each console
they have an account on. They are never a sum to add up across devices: each says the whole household.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import re
from typing import TYPE_CHECKING, Any, Final

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import Platform, UnitOfTime
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from . import group, play
from .const import DOMAIN
from .coordinator import PlayGuardConsole
from .statistics import day_start

if TYPE_CHECKING:
    from . import PlayGuardConfigEntry

# Sent after anything a console says: a person's time comes from several of them.
SIGNAL: Final = f"{DOMAIN}_people"
_PERSON_ID: Final = re.compile(r"[0-9a-z_-]{1,16}")
_UID: Final = re.compile(r"[0-9A-F]{32}")
DAYS: Final = 7


@dataclass(frozen=True)
class Person:
    """One person of the table: the accounts that are theirs, each a console's id and an account id (upper case)."""

    id: str
    name: str
    accounts: tuple[tuple[str, str], ...]


def consoles_of(console: PlayGuardConsole) -> set[str]:
    """The ids of the console's group: itself and those its agent counts with it."""
    return {console.console_id, *(member["id"] for member in group.members(console))}


def table(console: PlayGuardConsole) -> list[Person] | None:
    """The table in force in the console's group: the newest any of its consoles here told (the highest
    revision, else the one the lowest console id wrote, as the agents choose). None when none told one."""
    name = (console.common or {}).get("group")
    if not console.common_active or not name:
        return None
    docs = [
        doc
        for other in (console, *group.linked(console))
        if (doc := other.people) is not None and doc.get("group") == name
    ]
    if not docs:
        return None
    doc = min(docs, key=lambda d: (-(play.as_minutes(d.get("rev")) or 0), str(d.get("by") or "")))
    return _persons(doc, consoles_of(console))


def _persons(doc: dict[str, Any], here: set[str]) -> list[Person]:
    """The persons of a table, with their accounts on the consoles of the group. An entry that cannot be read is
    skipped alone, and an account belongs to the first person that names it: nobody is counted twice."""
    out: list[Person] = []
    ids: set[str] = set()
    taken: set[tuple[str, str]] = set()
    for row in doc.get("people") or []:
        if not isinstance(row, dict):
            continue
        person, name = row.get("id"), row.get("name")
        if not isinstance(person, str) or not _PERSON_ID.fullmatch(person) or person in ids:
            continue
        if not isinstance(name, str) or not name.strip():
            continue
        accounts = []
        for account in row.get("accounts") or []:
            if not isinstance(account, dict):
                continue
            where, uid = account.get("console"), account.get("uid")
            if not isinstance(where, str) or not isinstance(uid, str) or where not in here:
                continue
            key = (where, uid.upper())
            if _UID.fullmatch(key[1]) and key not in taken:
                taken.add(key)
                accounts.append(key)
        if accounts:
            ids.add(person)
            out.append(Person(person, name.strip(), tuple(accounts)))
    return out


def days_of(console: PlayGuardConsole, uid: str) -> dict[str, int] | None:
    """An account's minutes by day, over the week its console tells; None when it says nothing of accounts."""
    rows = play.table(console, "accounts", "uid", "per_account")
    if rows is None:
        return None
    days = play.window(console)
    return dict(zip(days, rows.get(uid) or [0] * len(days), strict=True))


def played(console: PlayGuardConsole, person: Person, days: set[str]) -> tuple[dict[str, int], list[str]]:
    """(minutes on each console that told them, by its name; the consoles of this person that did not)."""
    here = {other.console_id: other for other in group.consoles(console.hass)}
    told: dict[str, int] = {}
    missing: list[str] = []
    for where, uid in person.accounts:
        name = group.console_name(console.hass, where)
        by_day = days_of(other, uid) if (other := here.get(where)) is not None else None
        if by_day is None:
            missing.append(name)
        else:
            told[name] = told.get(name, 0) + sum(m for day, m in by_day.items() if day in days)
    return told, sorted(set(missing) - set(told))


def last_days(today: date, count: int) -> set[str]:
    return {(today - timedelta(days=back)).isoformat() for back in range(count)}


class PersonSensor(group.GroupEntity, SensorEntity):
    """A person's play time on every console of the group, today or over the last seven days."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _unrecorded_attributes = frozenset({"consoles", "not_counted"})

    def __init__(self, console: PlayGuardConsole, person: Person, period: str) -> None:
        super().__init__(console, group.GroupDef(key=f"person_{period}", platform=Platform.SENSOR))
        self.person_id = person.id
        self.period = period
        self._attr_unique_id = f"{console.console_id}_person_{person.id}_{period}"
        self._attr_translation_placeholders = {"person": person.name}
        if period == "today":
            # May go down within the day (the accounts matched again): `last_reset` says where it starts.
            self._attr_state_class = SensorStateClass.TOTAL
        else:
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_suggested_unit_of_measurement = UnitOfTime.HOURS
            self._attr_suggested_display_precision = 1

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL, self._handle_update))
        # A new day starts with no console saying a thing.
        self.async_on_remove(async_track_time_change(self.hass, self._midnight, hour=0, minute=0, second=1))

    @callback
    def _midnight(self, _now: datetime) -> None:
        self.async_write_ha_state()

    @property
    def person(self) -> Person | None:
        return next((p for p in table(self.console) or [] if p.id == self.person_id), None)

    @property
    def wanted(self) -> bool:
        """Hidden once the table no longer gives this person an account here; not while no table is told."""
        if not self.console.common_active:
            return False
        if (persons := table(self.console)) is None:
            return True
        return any(
            p.id == self.person_id and any(where == self.console.console_id for where, _ in p.accounts) for p in persons
        )

    @callback
    def _handle_update(self) -> None:
        if (person := self.person) is not None and self._attr_translation_placeholders != {"person": person.name}:
            self._attr_translation_placeholders = {"person": person.name}
            self.__dict__.pop("name", None)  # Entity.name is cached; HA's own _attr_ setters clear it so
        super()._handle_update()

    @property
    def available(self) -> bool:
        return super().available and self.wanted and self.person is not None

    def _played(self) -> tuple[dict[str, int], list[str]]:
        if (person := self.person) is None:
            return {}, []
        return played(self.console, person, last_days(dt_util.now().date(), 1 if self.period == "today" else DAYS))

    @property
    def native_value(self) -> int | None:
        told, _ = self._played()
        return sum(told.values()) if told else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        told, missing = self._played()
        # `not_counted`: consoles of this person whose time is not in the total (not set up here, or their
        # accounts' time not published).
        return {"consoles": told, "not_counted": missing}

    @property
    def last_reset(self) -> datetime | None:
        if self.period != "today":
            return None
        return day_start(dt_util.now().date().isoformat(), dt_util.get_default_time_zone())


@callback
def async_add(entry: PlayGuardConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Adds a person's sensors the first time the table gives them an account here and another elsewhere (one
    account alone has that account's own sensors)."""
    console = entry.runtime_data
    added: set[str] = set()

    @callback
    def add() -> None:
        new = [
            p
            for p in table(console) or []
            if p.id not in added and len(p.accounts) > 1 and any(w == console.console_id for w, _ in p.accounts)
        ]
        added.update(p.id for p in new)
        if new:
            async_add_entities(PersonSensor(console, p, period) for p in new for period in ("today", "week"))

    add()
    entry.async_on_unload(async_dispatcher_connect(console.hass, SIGNAL, add))
