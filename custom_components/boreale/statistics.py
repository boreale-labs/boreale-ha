"""Finished days as long-term statistics.

The console publishes each finished day once (`activity/<date>`, retained for
14 days). Each becomes one point per day in the recorder's external
statistics: the day's total, and each game's, in minutes, at the day's local
midnight. Months of history in Home Assistant, with no database of ours.
Importing the same day again replaces it.

Each account's daily time too: from PlayGuard's week table (`week`, every
day but its last, which may not be over), and from a finished day that
carries it (`per_account`, only when PlayGuard had read the accounts).

Only documents of a schema the integration knows get here: the coordinator
keeps one of a newer schema out (`_readable`), so nothing is imported from it.
"""

from __future__ import annotations

from datetime import datetime, timedelta, tzinfo
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import STATISTICS_SOURCE

if TYPE_CHECKING:
    from homeassistant.components.recorder.models import StatisticData, StatisticMetaData

    from .coordinator import PlayGuardConsole

_LOGGER = logging.getLogger(__name__)


def total_id(console_id: str) -> str:
    """The statistic of a console's daily total."""
    return f"{STATISTICS_SOURCE}:{console_id}_play_time"


def game_id(console_id: str, app_id: str) -> str:
    """The statistic of one game's daily time."""
    return f"{STATISTICS_SOURCE}:{console_id}_game_{app_id.lower()}"


def account_id(console_id: str, uid: str) -> str:
    """The statistic of one account's daily time."""
    return f"{STATISTICS_SOURCE}:{console_id}_account_{uid.lower()}"


def day_start(date: str, time_zone: tzinfo) -> datetime | None:
    """A date's local midnight, in UTC, on a whole hour (statistics are hourly):
    the first one of that day where midnight falls between two (India, Newfoundland)."""
    try:
        day = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=time_zone)
    except ValueError:
        return None
    start = dt_util.as_utc(day)
    past = timedelta(minutes=start.minute, seconds=start.second, microseconds=start.microsecond)
    return start - past + timedelta(hours=1) if past else start


def _minutes(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


async def async_import_days(hass: HomeAssistant, console: PlayGuardConsole) -> None:
    """Imports every finished day known."""
    if "recorder" not in hass.config.components:
        return
    from homeassistant.components.recorder.models import StatisticData  # noqa: PLC0415
    from homeassistant.components.recorder.statistics import (  # noqa: PLC0415
        async_add_external_statistics,
    )

    if not console.statistics_right:
        console.statistics_right = True
        await async_right_days(hass, console.console_id)
    time_zone = dt_util.get_time_zone(hass.config.time_zone) or dt_util.DEFAULT_TIME_ZONE
    days: list[tuple[datetime, dict[str, Any]]] = []
    for date, doc in sorted(console.finals.items()):
        start = day_start(date, time_zone)
        if start is not None and doc.get("final", True):
            days.append((start, doc))
    accounts, covered = _accounts(console, days, time_zone)
    if not days and not covered:
        return

    def point(start: datetime, minutes: float) -> StatisticData:
        return StatisticData(start=start, mean=minutes, min=minutes, max=minutes)

    totals = [point(start, m) for start, doc in days if (m := _minutes(doc.get("total_min"))) is not None]
    if totals:
        async_add_external_statistics(hass, _meta(total_id(console.console_id), f"{console.name} play time"), totals)

    # Each game played on one of these days, with 0 on the others.
    games: dict[str, dict[datetime, float]] = {}
    for start, doc in days:
        for app in doc.get("per_app") or []:
            app_id = app.get("app_id") if isinstance(app, dict) else None
            minutes = _minutes(app.get("min")) if isinstance(app, dict) else None
            if isinstance(app_id, str) and app_id.isalnum() and minutes is not None:
                games.setdefault(app_id, {})[start] = minutes
    for app_id, played in games.items():
        name = console.game_name(app_id) or app_id
        rows = [point(start, played.get(start, 0.0)) for start, _ in days]
        async_add_external_statistics(
            hass, _meta(game_id(console.console_id, app_id), f"{console.name} — {name}"), rows
        )

    # Each account, on every day some document gave the accounts' times for.
    for uid, played in accounts.items():
        name = console.account_name(uid) or uid
        rows = [point(start, played.get(start, 0.0)) for start in sorted(covered)]
        async_add_external_statistics(
            hass, _meta(account_id(console.console_id, uid), f"{console.name} — {name}"), rows
        )
    _LOGGER.debug(
        "%s: %d day(s), %d game(s), %d account(s) imported as statistics",
        console.base,
        len(days),
        len(games),
        len(accounts),
    )


async def async_right_days(hass: HomeAssistant, console_id: str) -> int:
    """Up to 0.10.0, where local midnight is not on a whole hour, a day's point was
    written in the hour before: on the eve. Those points move to their day, the
    series written again without them. Returns how many series were put right.
    Remove some months after 0.11.0."""
    if "recorder" not in hass.config.components:
        return 0
    zone = dt_util.get_time_zone(hass.config.time_zone) or dt_util.DEFAULT_TIME_ZONE

    def early(row: Any) -> bool:
        local = dt_util.utc_from_timestamp(row["start"]).astimezone(zone)
        return local.hour == 23 and local.minute != 0

    if not (dt_util.now(zone).utcoffset() or timedelta()) % timedelta(hours=1):
        return 0  # midnight on a whole hour: nothing was ever early
    from homeassistant.components.recorder.statistics import async_add_external_statistics  # noqa: PLC0415
    from homeassistant.helpers.recorder import get_instance  # noqa: PLC0415

    listed, rows = await _async_series(hass, console_id)
    wrong = [s for s in listed if any(early(r) for r in rows.get(s["statistic_id"], []))]
    if not wrong:
        return 0
    # Queued before the copies: the recorder runs its tasks in order.
    get_instance(hass).async_clear_statistics([s["statistic_id"] for s in wrong])
    for series in wrong:
        points = rows[series["statistic_id"]]
        # A day also written at its own hour since keeps that one.
        moved = [{**r, "start": r["start"] + 3600} for r in points if early(r)]
        kept = {r["start"]: r for r in [*moved, *(r for r in points if not early(r))]}
        async_add_external_statistics(
            hass, _meta(series["statistic_id"], series.get("name")), _points([kept[start] for start in sorted(kept)])
        )
    _LOGGER.debug("%s: %d statistic series put on their own days", console_id, len(wrong))
    return len(wrong)


async def async_move_statistics(hass: HomeAssistant, old_id: str, new_id: str) -> int:
    """A console came back under another id: its statistics (the total, each
    game, each account) are copied under the new id, hour by hour, then the
    old ones are cleared. Home Assistant does not rename an external
    statistic. Returns how many series moved."""
    if "recorder" not in hass.config.components:
        return 0
    from homeassistant.components.recorder.statistics import async_add_external_statistics  # noqa: PLC0415
    from homeassistant.helpers.recorder import get_instance  # noqa: PLC0415

    listed, rows = await _async_series(hass, old_id)
    if not listed:
        return 0
    prefix = f"{STATISTICS_SOURCE}:{old_id}_"
    for series in listed:
        old = series["statistic_id"]
        new = f"{STATISTICS_SOURCE}:{new_id}_{old.removeprefix(prefix)}"
        async_add_external_statistics(hass, _meta(new, series.get("name")), _points(rows.get(old, [])))
    # Queued after the copies: the recorder runs its tasks in order.
    get_instance(hass).async_clear_statistics([s["statistic_id"] for s in listed])
    _LOGGER.debug("%s -> %s: %d statistic series moved", old_id, new_id, len(listed))
    return len(listed)


async def _async_series(hass: HomeAssistant, console_id: str) -> tuple[list[Any], dict[str, list[Any]]]:
    """A console's statistics as the recorder lists them, and every point of each."""
    from homeassistant.components.recorder.statistics import (  # noqa: PLC0415
        async_list_statistic_ids,
        statistics_during_period,
    )
    from homeassistant.helpers.recorder import get_instance  # noqa: PLC0415

    prefix = f"{STATISTICS_SOURCE}:{console_id}_"
    listed: list[Any] = [s for s in await async_list_statistic_ids(hass) if s["statistic_id"].startswith(prefix)]
    if not listed:
        return [], {}
    rows: dict[str, list[Any]] = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        datetime(1970, 1, 2, tzinfo=dt_util.UTC),
        None,
        {s["statistic_id"] for s in listed},
        "hour",
        None,
        {"mean", "min", "max"},
    )
    return listed, rows


def _points(rows: list[Any]) -> list[StatisticData]:
    """The recorder's points, as they are written."""
    return [
        {"start": dt_util.utc_from_timestamp(r["start"]), "mean": mean, "min": low, "max": high}
        for r in rows
        if (mean := r.get("mean")) is not None
        and (low := r.get("min")) is not None
        and (high := r.get("max")) is not None
    ]


def _meta(statistic_id: str, name: str | None) -> StatisticMetaData:
    from homeassistant.components.recorder.models import StatisticMeanType, StatisticMetaData  # noqa: PLC0415

    return StatisticMetaData(
        mean_type=StatisticMeanType.ARITHMETIC,
        has_sum=False,
        name=name,
        source=STATISTICS_SOURCE,
        statistic_id=statistic_id,
        unit_class="duration",
        unit_of_measurement=UnitOfTime.MINUTES,
    )


def _uid(value: Any) -> str | None:
    """An account's id: 32 hex characters."""
    if isinstance(value, str) and len(value) == 32:
        try:
            int(value, 16)
        except ValueError:
            return None
        return value.upper()
    return None


def _accounts(
    console: PlayGuardConsole, days: list[tuple[datetime, dict[str, Any]]], time_zone: tzinfo
) -> tuple[dict[str, dict[datetime, float]], set[datetime]]:
    """{account: {day: minutes}}, and the days they cover (an account not
    listed on one of them played 0 that day)."""
    accounts: dict[str, dict[datetime, float]] = {}
    covered: set[datetime] = set()
    week = console.week or {}
    dates = week.get("days")
    dates = dates if isinstance(dates, list) else []
    starts = [day_start(d, time_zone) if isinstance(d, str) else None for d in dates[:-1]]  # its last may not be over
    rows = week.get("accounts")
    if isinstance(rows, list):  # without them the table says nothing of the accounts: not that they played 0
        covered.update(s for s in starts if s is not None)
    for row in rows if isinstance(rows, list) else []:
        uid = _uid(row.get("uid")) if isinstance(row, dict) else None
        if uid is None or not isinstance(row.get("min"), list):
            continue
        for start, minutes in zip(starts, row["min"], strict=False):
            if start is not None and (m := _minutes(minutes)) is not None:
                accounts.setdefault(uid, {})[start] = m
    # A finished day that carries the accounts has the last word on that day.
    for start, doc in days:
        rows = doc.get("per_account")
        if not isinstance(rows, list):
            continue
        covered.add(start)
        for played in accounts.values():
            played.pop(start, None)
        for row in rows:
            uid = _uid(row.get("uid")) if isinstance(row, dict) else None
            if uid is not None and (m := _minutes(row.get("min"))) is not None:
                accounts.setdefault(uid, {})[start] = m
    return accounts, covered
