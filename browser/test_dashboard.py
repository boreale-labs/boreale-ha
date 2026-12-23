"""The Boréale dashboard in a real Home Assistant and a real browser: what the
cards say, what their buttons send to the console, and a restart or an update
under an open page.

    pip install -r requirements_test.txt -r requirements_browser.txt
    python -m pytest browser        # Mosquitto, Chromium, port 8123 free
"""

import asyncio
import datetime
import json
import re
import time
from typing import Any

import dashboard_lab
from dashboard_lab import LIVING, PLAYROOM, UPSTAIRS
from playwright.async_api import expect
import pytest

STATE = "playguard/state"
LANGUAGES = ("de", "es", "fr", "it", "ja", "ko", "nl", "pt", "pt-BR", "ru", "zh-Hans", "zh-Hant")


def card(page: Any, room: str, kind: str = "today") -> Any:
    return page.locator(f"boreale-{kind}").filter(has_text=room)


def button(where: Any, name: str) -> Any:
    return where.get_by_role("button", name=name, exact=True)


def value(order: tuple[str, str]) -> tuple[str, Any]:
    """An order, as (its name, its value)."""
    topic, payload = order
    name = topic.removesuffix("/set").rsplit("/", 1)[-1]
    try:
        read = json.loads(payload)
    except ValueError:
        return name, payload
    return name, read["value"] if isinstance(read, dict) else read


async def ordered(lab: dashboard_lab.Lab, before: int) -> tuple[str, Any]:
    """The order the living room received after `before` others."""
    for _ in range(100):
        if len(orders := lab.agents[LIVING].orders) > before:
            return value(orders[before])
        await asyncio.sleep(0.1)
    raise AssertionError("no order came")


@pytest.fixture
def living(lab: dashboard_lab.Lab) -> Any:
    """Changes the living room's state; it is put back after the test."""

    async def change(**changes: Any) -> None:
        await asyncio.to_thread(lab.publish, LIVING, STATE, ts=int(time.time()), **changes)

    yield change
    lab.publish(LIVING, STATE, ts=int(time.time()))


async def test_each_console_has_its_place(opened: Any) -> None:
    page = await opened()
    living, playroom = card(page, "Living room"), card(page, "Playroom")
    await expect(living.locator(".figure")).to_have_text("55 min")
    await expect(living).to_contain_text("Starlit Garden")
    await expect(living).to_contain_text("Played: 1 h 35 of 2 h 30")
    await expect(playroom.locator(".figure")).to_have_text("50 min")
    await expect(playroom).to_contain_text("Asleep")
    names = page.locator("boreale-today .name, boreale-pulka .name")
    await expect(names).to_have_text(["Living room", "Pulka", "Playroom", "Pulka · Upstairs"])
    await expect(page.locator("boreale-pulka").first).to_contain_text("42%")
    # The day is read out too: the drawing is not.
    await expect(living.locator("ul.unseen li").first).to_contain_text("Comet Kart Racers")


async def test_more_time_takes_two_presses(lab: dashboard_lab.Lab, opened: Any) -> None:
    living = card(await opened(), "Living room")
    before = len(lab.agents[LIVING].orders)
    await button(living, "+30 min").click()
    await expect(living.locator(".figure")).to_have_text("1 h 25")
    await expect(living.get_by_role("status")).to_contain_text("30 min more: play ends around")
    assert len(lab.agents[LIVING].orders) == before
    await button(living, "Give +30 min").click()
    assert await ordered(lab, before) == ("add_bonus_time", "30")
    await expect(living.get_by_role("status")).to_have_text("Sent", timeout=15000)
    await expect(living.locator(".figure")).to_have_text("55 min")


async def test_done_for_today(lab: dashboard_lab.Lab, opened: Any) -> None:
    living = card(await opened(), "Living room")
    before = len(lab.agents[LIVING].orders)
    await button(living, "Done for today").click()
    await button(living, "Tap again to stop play").click()
    name, _ = await ordered(lab, before)
    assert name == "stop_today"


async def test_what_the_card_says_when_play_stops(opened: Any, living: Any) -> None:
    room = card(await opened(), "Living room")
    nobody = {"now_playing": None}
    title = room.locator(".title")
    await expect(room.locator(".figure")).to_have_text("55 min")

    await living(timer={"remaining_min": 0, "used_min": 150, "limit_reached": True}, activity_today=nobody)
    await expect(title).to_have_text("Time is up")
    await expect(button(room, "+15 min")).to_be_visible()
    await expect(button(room, "Done for today")).to_be_hidden()

    now = datetime.datetime.now()
    clock = [(now + datetime.timedelta(minutes=m)).strftime("%H:%M:00") for m in (-60, 600)]
    bedtime = {"enabled": True, "start": clock[0], "end": clock[1]}
    await living(timer={"limit_reached": True, "blocked_by": "bedtime", "bedtime": bedtime}, activity_today=nobody)
    await expect(title).to_have_text("It is night")
    await expect(room.get_by_role("button")).to_have_count(0)

    await living(timer={"limit_today_min": 1440, "remaining_min": None})
    await expect(title).to_have_text("No limit today")
    await expect(button(room, "Done for today")).to_be_visible()

    await living(link={"remote_timer_writes": False})
    await expect(room.get_by_role("status")).to_contain_text("takes no orders")
    await expect(room.get_by_role("button")).to_have_count(0)


async def test_who_may_only_look_has_no_button(opened: Any) -> None:
    reader = card(await opened(user="reader"), "Living room")
    await expect(reader.locator(".figure")).to_have_text("55 min")
    await expect(reader.get_by_role("button")).to_have_count(0)


async def test_who_does_not_run_the_house(lab: dashboard_lab.Lab, opened: Any) -> None:
    guest = card(await opened(user="guest"), "Living room")
    before = len(lab.agents[LIVING].orders)
    await button(guest, "+15 min").click()
    await button(guest, "Give +15 min").click()
    assert await ordered(lab, before) == ("add_bonus_time", "15")


async def test_pulka_shows_while_it_is_open(lab: dashboard_lab.Lab, opened: Any) -> None:
    page = await opened()
    beside, alone = page.locator("boreale-pulka").first, card(page, "Upstairs", "pulka")
    await expect(beside).to_be_visible()
    await expect(alone).to_contain_text("Downloads:")
    await asyncio.to_thread(lab.sleep, UPSTAIRS)
    await expect(alone).to_contain_text("Pulka is closed")
    await asyncio.to_thread(lab.wake, UPSTAIRS)
    await expect(alone).to_contain_text("Downloads:")


async def test_the_page_follows_the_consoles(lab: dashboard_lab.Lab, opened: Any) -> None:
    playroom = card(await opened(), "Playroom")
    await expect(playroom).to_contain_text("Asleep")
    await asyncio.to_thread(lab.wake, PLAYROOM)
    await expect(playroom).to_contain_text("Nobody is playing")
    await asyncio.to_thread(lab.sleep, PLAYROOM)
    await expect(playroom).to_contain_text("Asleep")


@pytest.mark.parametrize("language", LANGUAGES)
async def test_every_language_fits_a_small_phone(opened: Any, language: str) -> None:
    page = await opened(language=language, viewport={"width": 320, "height": 800})
    living = card(page, "Living room")
    cut = "all => all.filter((e) => e.scrollWidth > e.clientWidth + 1 && e.clientWidth).map((e) => e.textContent)"
    parts = living.locator("button, .figure, .title, .line, .detail, .note")
    await expect(living.locator(".figure")).to_be_visible()
    assert await parts.evaluate_all(cut) == []
    await living.get_by_role("button").nth(1).click()
    await expect(living.get_by_role("status")).not_to_be_empty()
    assert await parts.evaluate_all(cut) == []
    await living.get_by_role("button").nth(0).click()  # another choice, then nothing is sent


async def test_the_theme_s_colours(lab: dashboard_lab.Lab, opened: Any) -> None:
    await asyncio.to_thread(lab.dashboard, "boreale-theme", look="theme")
    page = await opened("/../boreale-theme")
    living = card(page, "Living room")
    await expect(living.locator(".card")).to_have_class(re.compile("plain"))
    await expect(living.locator(".sky")).to_be_hidden()


async def test_the_dashboard_is_offered(opened: Any) -> None:
    """Settings › Dashboards › Add dashboard shows it, with its description."""
    page = await opened("/../config/lovelace/dashboards")
    await page.get_by_role("button", name="Add dashboard").click()
    await expect(page.get_by_text("Your consoles’ play time, on the shore")).to_be_visible()


async def test_a_restart_under_an_open_page(lab: dashboard_lab.Lab, opened: Any, living: Any) -> None:
    room = card(await opened(), "Living room")
    await expect(room.locator(".figure")).to_have_text("55 min")
    await asyncio.to_thread(lab.restart_home_assistant)
    await living(timer={"remaining_min": 40})
    await expect(room.locator(".figure")).to_have_text("40 min", timeout=60000)


async def test_an_update_under_an_open_page(lab: dashboard_lab.Lab, opened: Any) -> None:
    """The last one: it changes the integration."""
    page = await opened()
    await expect(card(page, "Living room").locator(".figure")).to_have_text("55 min")
    for name, line in (("dashboard.py", "SCHEMA: Final = 1"), ("www/store.js", "const SCHEMA = 1")):
        path = lab.integration / name
        text = path.read_text(encoding="utf-8")
        assert text.count(line) == 1
        path.write_text(text.replace(line, line.replace("1", "2")), encoding="utf-8")
    await asyncio.to_thread(lab.restart_home_assistant)
    reload = page.get_by_role("button", name="Reload the page").first
    await expect(reload).to_be_visible(timeout=60000)
    await reload.click()
    await expect(card(page, "Living room").locator(".figure")).to_have_text("55 min", timeout=60000)
