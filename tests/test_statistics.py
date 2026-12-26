"""Finished days as long-term statistics."""

from __future__ import annotations

from datetime import timedelta
from functools import partial
from unittest.mock import patch

from homeassistant.components.recorder import Recorder
from homeassistant.components.recorder.statistics import get_metadata, statistics_during_period
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import async_fire_time_changed
from pytest_homeassistant.components.recorder.common import async_wait_recording_done, do_adhoc_statistics

from custom_components.boreale.const import DOMAIN, STATISTICS_SOURCE
from custom_components.boreale.statistics import account_id, day_start, game_id, total_id

from .conftest import CONSOLE_ID, publish

UID = "0123456789ABCDEF0123456789ABCDEF"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock: Recorder, enable_custom_integrations: None) -> None:
    """The recorder first: it must start before Home Assistant does."""


def _day(date: str, total: int, games: dict[str, int]) -> dict:
    return {
        "schema": 1,
        "source": "app",
        "ts": 1,
        "local_date": date,
        "final": True,
        "total_s": total * 60,
        "total_min": total,
        "per_app": [{"app_id": a, "s": m * 60, "min": m} for a, m in games.items()],
        "per_account": None,
    }


async def test_finished_days(hass: HomeAssistant, mqtt_mock, entry) -> None:
    await hass.config.async_set_time_zone("Europe/Paris")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    publish(hass, "names", {"schema": 1, "ts": 1, "games": {"0100000000010000": "Moonhop Odyssey"}}, retain=True)
    publish(hass, "activity/2026-10-04", _day("2026-10-04", 90, {"0100000000010000": 60, "01000A10041EA000": 30}), True)
    publish(hass, "activity/2026-10-03", _day("2026-10-03", 45, {"0100000000010000": 45}), True)
    publish(hass, "activity/2026-09-01", "", True)  # cleared by the console: nothing
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)

    tz = dt_util.get_time_zone("Europe/Paris")
    start = day_start("2026-10-03", tz)
    assert start.isoformat() == "2026-10-02T22:00:00+00:00"  # Paris midnight, summer time

    total, moonhop, kart = (
        total_id(CONSOLE_ID),
        game_id(CONSOLE_ID, "0100000000010000"),
        game_id(CONSOLE_ID, "01000A10041EA000"),
    )
    stats = await hass.async_add_executor_job(
        statistics_during_period, hass, start, None, {total, moonhop, kart}, "hour", None, {"mean"}
    )
    assert [r["mean"] for r in stats[total]] == [45.0, 90.0]
    assert [r["mean"] for r in stats[moonhop]] == [45.0, 60.0]
    assert [r["mean"] for r in stats[kart]] == [0.0, 30.0]  # not played on the 3rd
    metadata = await hass.async_add_executor_job(partial(get_metadata, hass, statistic_ids={total}))
    assert metadata[total][1]["unit_of_measurement"] == "min"


async def test_odd_days(hass: HomeAssistant, mqtt_mock, entry) -> None:
    """A topic that is not a date, a day not finished, entries that are not a game."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    publish(hass, "activity/not-a-date", _day("2026-10-01", 10, {}), True)
    publish(hass, "activity/2026-10-02", {**_day("2026-10-02", 20, {}), "final": False}, True)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)
    assert not await hass.async_add_executor_job(partial(get_metadata, hass, statistic_source=STATISTICS_SOURCE))

    odd = {**_day("2026-10-04", 0, {}), "total_min": None}
    odd["per_app"] = ["junk", {"app_id": "not-hex!", "min": 5}, {"app_id": "0100000000010000", "min": "x"}]
    odd["per_app"].append({"app_id": "0100000000010000", "min": 5})
    publish(hass, "activity/2026-10-04", odd, True)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=20))
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)
    metadata = await hass.async_add_executor_job(partial(get_metadata, hass, statistic_source=STATISTICS_SOURCE))
    assert set(metadata) == {game_id(CONSOLE_ID, "0100000000010000")}  # no total: it had none


async def test_accounts(hass: HomeAssistant, mqtt_mock, entry) -> None:
    """Each account's days: the week's but its last, a finished day's when it has them."""
    lea, tom = "00112233445566778899AABBCCDDEEFF", "FFEEDDCCBBAA99887766554433221100"
    await hass.config.async_set_time_zone("Europe/Paris")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    publish(hass, "names", {"schema": 1, "ts": 1, "games": {}, "accounts": {lea: "Léa"}}, retain=True)
    week = {
        "schema": 1,
        "ts": 1,
        "days": ["2026-10-02", "2026-10-03", "2026-10-04", "not-a-date"],
        "games": [],
        "accounts": [{"uid": lea, "min": [30, 45, 50, 99]}, {"uid": "not-hex", "min": [1, 1, 1, 1]}, {"uid": tom}],
    }
    publish(hass, "week", week, retain=True)
    day = _day("2026-10-03", 60, {"0100000000010000": 60})
    day["per_account"] = [{"uid": tom, "s": 3600, "min": 60}, {"uid": lea, "min": None}]
    publish(hass, "activity/2026-10-03", day, True)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)

    start = day_start("2026-10-02", dt_util.get_time_zone("Europe/Paris"))
    ids = {account_id(CONSOLE_ID, lea), account_id(CONSOLE_ID, tom)}
    stats = await hass.async_add_executor_job(statistics_during_period, hass, start, None, ids, "hour", None, {"mean"})
    # The 3rd is the finished day's (Léa's figure there is no number: 0); the 4th is the week's.
    assert [r["mean"] for r in stats[account_id(CONSOLE_ID, lea)]] == [30.0, 0.0, 50.0]
    assert [r["mean"] for r in stats[account_id(CONSOLE_ID, tom)]] == [0.0, 60.0, 0.0]
    metadata = await hass.async_add_executor_job(partial(get_metadata, hass, statistic_ids=ids))
    assert metadata[account_id(CONSOLE_ID, lea)][1]["name"] == "Salon — Léa"


async def test_a_week_without_accounts_keeps_their_history(hass: HomeAssistant, mqtt_mock, entry) -> None:
    """A week table that does not say the accounts' times is no word that they played nothing."""
    lea = "00112233445566778899AABBCCDDEEFF"
    await hass.config.async_set_time_zone("Europe/Paris")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    days = ["2026-10-02", "2026-10-03", "2026-10-04", "2026-10-05"]
    week = {"schema": 1, "ts": 1, "days": days, "games": [], "accounts": [{"uid": lea, "min": [30, 45, 50, 1]}]}
    finished = {**_day("2026-10-04", 55, {}), "per_account": [{"uid": lea, "s": 3300, "min": 55}]}

    async def imported() -> list[float]:
        await hass.async_block_till_done()
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
        await hass.async_block_till_done()
        await async_wait_recording_done(hass)
        start, ids = day_start(days[0], dt_util.get_time_zone("Europe/Paris")), {account_id(CONSOLE_ID, lea)}
        stats = await hass.async_add_executor_job(
            statistics_during_period, hass, start, None, ids, "hour", None, {"mean"}
        )
        return [r["mean"] for r in stats[account_id(CONSOLE_ID, lea)]]

    publish(hass, "week", week, retain=True)
    assert await imported() == [30.0, 45.0, 50.0]
    publish(hass, "week", {k: v for k, v in week.items() if k != "accounts"})
    publish(hass, "activity/2026-10-04", finished, True)
    assert await imported() == [30.0, 45.0, 55.0]


async def test_week_alone(hass: HomeAssistant, mqtt_mock, entry) -> None:
    """A week without accounts, and one of a single day (not over): nothing."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    publish(hass, "week", {"schema": 1, "ts": 1, "days": ["2026-10-04"], "games": [], "accounts": []}, True)
    publish(hass, "week", {"schema": 1, "ts": 1, "days": "junk", "games": []})
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)
    assert not await hass.async_add_executor_job(partial(get_metadata, hass, statistic_source=STATISTICS_SOURCE))


async def test_newer_schema(hass: HomeAssistant, mqtt_mock, entry) -> None:
    """A finished day or a week of a newer schema imports nothing; the day known before stays."""
    lea = "00112233445566778899AABBCCDDEEFF"
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    publish(hass, "activity/2026-10-03", _day("2026-10-03", 45, {"0100000000010000": 45}), True)
    publish(hass, "activity/2026-10-03", {**_day("2026-10-03", 99, {"0100000000020000": 99}), "schema": 2})
    publish(hass, "activity/2026-10-04", {**_day("2026-10-04", 90, {"0100000000020000": 90}), "schema": 2}, True)
    week = {"schema": 2, "ts": 1, "days": ["2026-10-02", "2026-10-03"], "accounts": [{"uid": lea, "min": [30, 0]}]}
    publish(hass, "week", week, True)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)

    console = entry.runtime_data
    assert set(console.finals) == {"2026-10-03"} and console.finals["2026-10-03"]["total_min"] == 45
    assert console.week is None
    metadata = await hass.async_add_executor_job(partial(get_metadata, hass, statistic_source=STATISTICS_SOURCE))
    assert set(metadata) == {total_id(CONSOLE_ID), game_id(CONSOLE_ID, "0100000000010000")}
    start = day_start("2026-10-03", dt_util.get_time_zone(hass.config.time_zone))
    stats = await hass.async_add_executor_job(
        statistics_during_period, hass, start, None, {total_id(CONSOLE_ID)}, "hour", None, {"mean"}
    )
    assert [r["mean"] for r in stats[total_id(CONSOLE_ID)]] == [45.0]


async def test_half_hour_zones(hass: HomeAssistant, mqtt_mock, entry) -> None:
    """Midnight between two hours: a day's point is on that day, and those 0.10.0 wrote on the eve move to theirs."""
    from custom_components.boreale import statistics

    await hass.config.async_set_time_zone("Asia/Kolkata")
    tz = dt_util.get_time_zone("Asia/Kolkata")

    async def imported(*days: dict) -> dict[str, float]:
        for day in days:
            publish(hass, f"activity/{day['local_date']}", day)
        await hass.async_block_till_done()
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
        await hass.async_block_till_done(wait_background_tasks=True)
        await async_wait_recording_done(hass)
        rows = await hass.async_add_executor_job(
            statistics_during_period, hass, dt_util.utc_from_timestamp(0), None, {total}, "hour", None, {"mean"}
        )
        return {f"{dt_util.utc_from_timestamp(r['start']).astimezone(tz):%m-%d %H:%M}": r["mean"] for r in rows[total]}

    total = total_id(CONSOLE_ID)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    right = statistics.day_start
    with patch.object(statistics, "day_start", lambda *a: right(*a) - timedelta(hours=1)):
        early = await imported(_day("2026-10-01", 30, {}), _day("2026-10-03", 45, {}))
    assert early == {"09-30 23:30": 30.0, "10-02 23:30": 45.0}

    assert await hass.config_entries.async_reload(entry.entry_id)
    days = {"10-01 00:30": 30.0, "10-03 00:30": 45.0, "10-04 00:30": 90.0}
    assert await imported(_day("2026-10-04", 90, {})) == days
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert await imported(_day("2026-10-04", 90, {})) == days  # nothing left to move


async def test_merge_moves_the_statistics(hass: HomeAssistant, mqtt_mock, entry) -> None:
    """A console that came back under a new id keeps its statistics: copied under the new id, cleared under the old."""
    from custom_components.boreale import async_merge_console

    await hass.config.async_set_time_zone("Europe/Paris")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    publish(hass, "names", {"schema": 1, "ts": 1, "games": {"0100000000010000": "Moonhop Odyssey"}}, retain=True)
    publish(hass, "activity/2026-10-04", _day("2026-10-04", 90, {"0100000000010000": 60}), True)
    publish(hass, "activity/2026-10-03", _day("2026-10-03", 45, {"0100000000010000": 45}), True)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)

    await async_merge_console(hass, entry, "e5f6a7b8", "playguard", 1)
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)

    start = day_start("2026-10-03", dt_util.get_time_zone("Europe/Paris"))
    old = {total_id(CONSOLE_ID), game_id(CONSOLE_ID, "0100000000010000")}
    new = {total_id("e5f6a7b8"), game_id("e5f6a7b8", "0100000000010000")}
    stats = await hass.async_add_executor_job(
        statistics_during_period, hass, start, None, old | new, "hour", None, {"mean"}
    )
    assert not old & stats.keys()
    assert [r["mean"] for r in stats[total_id("e5f6a7b8")]] == [45.0, 90.0]
    assert [r["mean"] for r in stats[game_id("e5f6a7b8", "0100000000010000")]] == [45.0, 60.0]
    metadata = await hass.async_add_executor_job(partial(get_metadata, hass, statistic_ids=new))
    assert metadata[total_id("e5f6a7b8")][1]["unit_of_measurement"] == "min"


async def test_merge_without_statistics(hass: HomeAssistant, mqtt_mock, entry) -> None:
    """Nothing recorded yet: nothing to move."""
    from custom_components.boreale.statistics import async_move_statistics

    assert await async_move_statistics(hass, CONSOLE_ID, "e5f6a7b8") == 0


def _account_today(hass: HomeAssistant) -> str:
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{CONSOLE_ID}_account_{UID}_today")
    assert entity_id
    return entity_id


async def test_account_today_can_go_down(hass: HomeAssistant, mqtt_mock, entry, freezer) -> None:
    """A homebrew given to someone else takes its time from the first account's
    day: Home Assistant's own statistics take it back too, and midnight alone
    starts a new day."""
    await hass.config.async_set_time_zone("Europe/Paris")
    # The hour to come: the recorder marks the five minutes before it started as
    # compiled, which is this hour's first period from five to ten past.
    period = dt_util.utc_from_timestamp((dt_util.utcnow().timestamp() // 3600 + 1) * 3600)
    freezer.move_to(period + timedelta(seconds=10))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    async def today(date: str, minutes: int) -> State:
        freezer.tick(10)
        account = {"uid": UID, "s": minutes * 60, "min": minutes}
        publish(hass, "activity", _day(date, 60, {}) | {"final": False, "per_account": [account]})
        await hass.async_block_till_done()
        return hass.states.get(_account_today(hass))

    publish(hass, "names", {"schema": 1, "ts": 1, "games": {}, "accounts": {UID: "Léa"}})
    await today("2026-10-04", 0)  # its entity is created
    await today("2026-10-04", 60)
    given_away = await today("2026-10-04", 20)
    next_day = await today("2026-10-05", 30)
    await async_wait_recording_done(hass)
    do_adhoc_statistics(hass, start=period)
    await async_wait_recording_done(hass)

    stats = await hass.async_add_executor_job(
        statistics_during_period, hass, period, None, {next_day.entity_id}, "5minute", None, {"state", "sum"}
    )
    # 20 the first day, 30 the next
    assert [(r["state"], r["sum"]) for r in stats[next_day.entity_id]] == [(30.0, 50.0)]
    assert given_away.attributes["last_reset"] == "2026-10-03T22:00:00+00:00"  # midnight in Paris
    assert next_day.attributes["last_reset"] == "2026-10-04T22:00:00+00:00"


async def test_account_today_without_a_date(hass: HomeAssistant, setup) -> None:
    """A day the console does not date: the time, and no start of the day."""
    account = {"uid": UID, "s": 600, "min": 10}
    publish(hass, "names", {"schema": 1, "ts": 1, "games": {}, "accounts": {UID: "Léa"}})
    publish(hass, "activity", _day("soon", 10, {}) | {"final": False, "per_account": [account]})
    await hass.async_block_till_done()
    state = hass.states.get(_account_today(hass))
    assert state.state == "10"
    assert state.attributes.get("last_reset") is None
