"""The calendar of play sessions."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.recorder import Recorder
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.components.recorder.common import async_wait_recording_done

from custom_components.boreale.calendar import rules, sessions
from custom_components.boreale.const import DOMAIN

from .conftest import CONSOLE_ID, publish

T = datetime(2026, 10, 3, 14, 0, tzinfo=dt_util.UTC)


def _state(entity_id: str, state: str, minutes: float) -> State:
    when = T + timedelta(minutes=minutes)
    return State(entity_id, state, last_changed=when, last_updated=when)


def test_sessions() -> None:
    """A game while online, cut by another game, by sleep and by nothing played."""
    playing, online = "sensor.playing", "binary_sensor.online"
    history = {
        playing: [
            _state(playing, "unknown", 0),
            _state(playing, "Moonhop", 10),
            _state(playing, "Glimmer", 40),  # straight from one game to another
            _state(playing, "unknown", 70),
            _state(playing, "Kart", 80),  # still shown while it sleeps
        ],
        online: [_state(online, "on", 0), _state(online, "off", 90), _state(online, "on", 120)],
    }
    found = sessions(history, playing, online, T + timedelta(minutes=150))
    assert [(e.summary, e.start, e.end) for e in found] == [
        ("Moonhop", T + timedelta(minutes=10), T + timedelta(minutes=40)),
        ("Glimmer", T + timedelta(minutes=40), T + timedelta(minutes=70)),
        ("Kart", T + timedelta(minutes=80), T + timedelta(minutes=90)),
        ("Kart", T + timedelta(minutes=120), T + timedelta(minutes=150)),  # awake again, not over
    ]
    # Without Online's history (turned off): online all along.
    assert len(sessions({playing: history[playing]}, playing, online, T + timedelta(minutes=150))) == 3
    assert sessions({}, playing, None, T) == []


def test_the_broker_away_does_not_cut_a_session() -> None:
    """Home Assistant loses the broker for ten minutes: the console went on playing, as far as anyone knows."""
    playing, online = "sensor.playing", "binary_sensor.online"
    history = {
        playing: [_state(playing, "Moonhop", 0)],
        online: [_state(online, "on", 0), _state(online, "unavailable", 20), _state(online, "on", 30)],
    }
    [only] = sessions(history, playing, online, T + timedelta(minutes=60))
    assert (only.start, only.end) == (T, T + timedelta(minutes=60))


def test_a_console_waking_up_does_not_play_what_it_fell_asleep_on() -> None:
    """Asleep on a game, it is online before its first state: the game shown until then is no session."""
    playing, online = "sensor.playing", "binary_sensor.online"

    def found(*changes: State) -> list[tuple[str, int, int]]:
        history = {
            playing: [_state(playing, "Moonhop", 0), *(c for c in changes if c.entity_id == playing)],
            online: [_state(online, "on", 0), _state(online, "off", 30), _state(online, "on", 120)],
        }
        events = sessions(history, playing, online, T + timedelta(minutes=150))
        return [(e.summary, *(int((t - T).total_seconds()) for t in (e.start, e.end))) for e in events]

    seconds = 1 / 60
    slept = ("Moonhop", 0, 30 * 60)
    assert found(_state(playing, "unknown", 120 + 5 * seconds)) == [slept]
    assert found(_state(playing, "Kart", 120 + 5 * seconds)) == [slept, ("Kart", 120 * 60 + 5, 150 * 60)]
    assert found() == [slept, ("Moonhop", 120 * 60, 150 * 60)]  # taken up again
    assert found(_state(playing, "unknown", 130)) == [slept, ("Moonhop", 120 * 60, 130 * 60)]


def test_a_short_break_is_the_same_session() -> None:
    """Home Assistant restarts in the middle of a game: one session. A longer
    break, or another game in between, makes two."""
    playing, online = "sensor.playing", "binary_sensor.online"

    def found(*changes: tuple[str, int]) -> list[tuple[str, int, int]]:
        history = {
            playing: [_state(playing, *change) for change in changes],
            online: [_state(online, "on", 0), _state(online, "unavailable", 30), _state(online, "on", 32)],
        }
        events = sessions(history, playing, online, T + timedelta(minutes=60))
        return [(e.summary, *(int((t - T).total_seconds() // 60) for t in (e.start, e.end))) for e in events]

    restart = (("Moonhop", 0), ("unavailable", 30), ("unknown", 31), ("Moonhop", 33))
    assert found(*restart) == [("Moonhop", 0, 60)]
    assert found(*restart, ("unknown", 40), ("Moonhop", 44)) == [("Moonhop", 0, 60)]  # twice
    assert found(("Moonhop", 0), ("unknown", 10), ("Moonhop", 15)) == [("Moonhop", 0, 10), ("Moonhop", 15, 60)]
    assert found(("Moonhop", 0), ("Kart", 10), ("Moonhop", 12)) == [
        ("Moonhop", 0, 10),
        ("Kart", 10, 12),
        ("Moonhop", 12, 60),
    ]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock: Recorder, enable_custom_integrations: None) -> None:
    """The recorder first: it must start before Home Assistant does."""


async def test_calendar(hass: HomeAssistant, freezer: FrozenDateTimeFactory, setup, state: dict) -> None:
    calendar = er.async_get(hass).async_get_entity_id("calendar", DOMAIN, f"{CONSOLE_ID}_play_sessions")
    assert calendar
    start = dt_util.utcnow()

    doc = dict(state)
    doc["activity_today"] = {"now_playing": None}
    publish(hass, "state", doc)
    await hass.async_block_till_done()
    assert hass.states.get(calendar).state == "off"  # nothing played

    freezer.tick(timedelta(minutes=5))
    publish(hass, "state", state)  # the fixture plays Moonhop Odyssey
    await hass.async_block_till_done()
    current = hass.states.get(calendar)
    assert current.state == "on" and current.attributes["message"] == "Moonhop Odyssey"

    freezer.tick(timedelta(minutes=30))
    publish(hass, "state", doc)
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)

    events = await hass.services.async_call(
        "calendar",
        "get_events",
        {"entity_id": calendar, "start_date_time": start - timedelta(hours=1), "end_date_time": dt_util.utcnow()},
        blocking=True,
        return_response=True,
    )
    [event] = events[calendar]["events"]
    assert event["summary"] == "Moonhop Odyssey"
    assert dt_util.parse_datetime(event["end"]) - dt_util.parse_datetime(event["start"]) == timedelta(minutes=30)


def test_rules() -> None:
    """A limit per day (none for a whole day), the bedtime across midnight."""
    timer = {
        "limits": {"mon": 120, "tue": 1440, "wed": None},
        "uniform_min": None,
        "bedtime": {"enabled": True, "start": "21:30:00", "end": "06:00:00"},
    }
    tz = dt_util.UTC
    found = rules(timer, date(2026, 10, 5), date(2026, 10, 7), tz, "Bedtime", "Limit: {minutes} min")
    assert [(e.summary, e.start, e.end) for e in found] == [
        ("Limit: 120 min", date(2026, 10, 5), date(2026, 10, 6)),
        ("Bedtime", datetime(2026, 10, 5, 21, 30, tzinfo=tz), datetime(2026, 10, 6, 6, 0, tzinfo=tz)),
        ("Bedtime", datetime(2026, 10, 6, 21, 30, tzinfo=tz), datetime(2026, 10, 7, 6, 0, tzinfo=tz)),
        ("Bedtime", datetime(2026, 10, 7, 21, 30, tzinfo=tz), datetime(2026, 10, 8, 6, 0, tzinfo=tz)),
    ]
    # The play timer off: neither the limits nor the bedtime block.
    assert rules({**timer, "enabled": False}, date(2026, 10, 5), date(2026, 10, 7), tz, "B", "L") == []
    # Bedtime off, or its hours unreadable, and a uniform limit.
    off = {"uniform_min": 90, "limits": {}, "bedtime": {"enabled": False, "start": "x", "end": None}}
    [only] = rules(off, date(2026, 10, 5), date(2026, 10, 5), tz, "B", "L {minutes}")
    assert only.summary == "L 90"
    same = {"bedtime": {"enabled": True, "start": "20:00:00", "end": "20:00:00"}}
    assert rules(same, date(2026, 10, 5), date(2026, 10, 5), tz, "B", "L") == []
    # Bedtime ending the same day.
    early = {"bedtime": {"enabled": True, "start": "01:00:00", "end": "05:00:00"}}
    [nap] = rules(early, date(2026, 10, 5), date(2026, 10, 5), tz, "B", "L")
    assert nap.end == datetime(2026, 10, 5, 5, 0, tzinfo=tz)


async def test_rules_calendar(hass: HomeAssistant, freezer: FrozenDateTimeFactory, setup, state: dict) -> None:
    """The entity: the next bedtime now, the events asked for, and nothing when the state has no timer."""
    freezer.move_to(datetime(2026, 10, 5, 20, 0, tzinfo=dt_util.UTC))  # 1 pm in the tests' time zone
    calendar = er.async_get(hass).async_get_entity_id("calendar", DOMAIN, f"{CONSOLE_ID}_play_rules")
    assert calendar
    publish(hass, "state", state)
    await hass.async_block_till_done()
    assert hass.states.get(calendar).state == "off"  # bedtime is this evening
    assert hass.states.get(calendar).attributes["message"] == "Bedtime"
    freezer.move_to(datetime(2026, 10, 6, 5, 0, tzinfo=dt_util.UTC))  # 10 pm
    publish(hass, "state", {**state, "ts": state["ts"] + 1})
    await hass.async_block_till_done()
    assert hass.states.get(calendar).state == "on"
    events = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": calendar,
            "start_date_time": datetime(2026, 10, 5, 7, 0, tzinfo=dt_util.UTC),  # the local Monday
            "end_date_time": datetime(2026, 10, 6, 7, 0, tzinfo=dt_util.UTC),
        },
        blocking=True,
        return_response=True,
    )
    # The night before, up to 6 am, Monday's limit, Monday night.
    assert [e["summary"] for e in events[calendar]["events"]] == ["Bedtime", "Limit: 120 min", "Bedtime"]
    # A state with no timer: nothing, and no next event.
    publish(hass, "state", {**state, "ts": state["ts"] + 2, "timer": None})
    await hass.async_block_till_done()
    assert hass.states.get(calendar).state == "off"
