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

from custom_components.boreale.config_flow import DASHBOARDS_LINK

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


async def ordered(lab: dashboard_lab.Lab, before: int, console: str = LIVING) -> tuple[str, Any]:
    """The order the console (the living room) received after `before` others."""
    for _ in range(100):
        if len(orders := lab.agents[console].orders) > before:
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
    await expect(living.locator("ul.unseen li")).to_have_count(3)


async def test_pulka_has_its_own_view(opened: Any) -> None:
    page = await opened("/pulka")
    cards = page.locator("boreale-pulka")
    await expect(cards.locator(".name")).to_have_text(["Pulka · Living room", "Pulka · Upstairs"])
    await expect(cards.first).to_contain_text("42%")
    await expect(cards.first.locator("h3")).to_contain_text("this week")
    await expect(cards.first.locator("ul.games li").first).to_be_visible()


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


async def test_what_pulka_brought_home(lab: dashboard_lab.Lab, opened: Any) -> None:
    alone = card(await opened(), "Upstairs", "pulka")
    await expect(alone.locator("h3")).to_have_text("Lately arrived")
    await expect(alone.locator(".games b")).to_have_text(["Moonhop Odyssey", "Pixel Cats", "Comet Kart Racers"])

    async def downloads(**changes: Any) -> None:
        await asyncio.to_thread(lab.publish, UPSTAIRS, "pulka/state", downloads=changes)

    try:
        await downloads(running=0, paused=3, progress=None)
        await expect(alone.locator(".title")).to_have_text("Downloads are paused")
        await expect(alone).to_contain_text("To resume: in Pulka, on the console")
        await expect(button(alone, "Pause")).to_be_hidden()
        await expect(button(alone, "Resume")).to_be_hidden()
        await downloads(running=0, paused=0, pending=0, failed=1)
        await expect(alone).to_contain_text("Failed: 1")
        await asyncio.to_thread(lab.download, UPSTAIRS, "Lantern Valley", "download_failed", 0)
        await expect(alone).to_contain_text("Not downloaded: Lantern Valley")

        # A Pulka that says more, and takes the order to go on.
        async def newer(**changes: Any) -> None:
            orders = ["pause_downloads", "resume_downloads"]
            await asyncio.to_thread(lab.publish, UPSTAIRS, "pulka/state", downloads=changes, orders=orders)

        await newer(running=0, paused=3, progress=None)
        await expect(button(alone, "Resume")).to_be_visible()
        await expect(alone).not_to_contain_text("To resume: in Pulka")
        before = len(lab.agents[UPSTAIRS].orders)
        await button(alone, "Resume").click()
        assert await ordered(lab, before, UPSTAIRS) == ("resume_downloads", "PRESS")
        await newer(progress=12, current="Lantern Valley")
        await expect(button(alone, "Resume")).to_be_hidden()
        await expect(alone.locator(".detail.short")).to_have_text("Lantern Valley")
        await newer(failed=1, failure={"title": "Sky Fort", "cause": "no_space"})
        # "Sent" keeps the line for a few seconds.
        why = "Not downloaded: Sky Fort · not enough free space"
        await expect(alone.get_by_role("status")).to_have_text(why, timeout=15000)
        await newer(failed=1, failure={"title": "Sky Fort", "cause": "a_newer_one"})
        await expect(alone.get_by_role("status")).to_have_text("Not downloaded: Sky Fort")
    finally:
        await asyncio.to_thread(lab.publish, UPSTAIRS, "pulka/state", **lab.agents[LIVING].docs["pulka/state"])


async def test_the_feasts(lab: dashboard_lab.Lab, opened: Any) -> None:
    drawn = "(card) => [...card.shadowRoot.querySelectorAll('.flyer, .fall, .f-branch')].length"
    page = await opened("?day=2026-12-24")
    living = card(page, "Living room")
    await expect(living.locator(".flyer")).to_be_attached()
    await expect(living.locator(".f-branch").first).to_be_attached()
    await expect(living.locator(".figure")).to_have_text("55 min")
    # An ordinary day, the theme's colours, or without them: the shore as it is.
    ordinary = await opened("?day=2026-11-20")
    await expect(card(ordinary, "Living room").locator(".figure")).to_have_text("55 min")
    assert await card(ordinary, "Living room").evaluate(drawn) == 0
    for options in ({"feasts": False}, {"look": "theme"}):
        url = await asyncio.to_thread(lab.dashboard, f"boreale-{next(iter(options))}", **options)
        other = await opened(f"/../{url.rsplit('/', 1)[-1]}?day=2026-12-24")
        await expect(card(other, "Living room").locator(".figure")).to_have_text("55 min")
        assert await card(other, "Living room").evaluate(drawn) == 0


async def test_the_page_follows_the_consoles(lab: dashboard_lab.Lab, opened: Any) -> None:
    playroom = card(await opened(), "Playroom")
    await expect(playroom).to_contain_text("Asleep")
    await asyncio.to_thread(lab.wake, PLAYROOM)
    await expect(playroom).to_contain_text("Nobody is playing")
    await asyncio.to_thread(lab.sleep, PLAYROOM)
    await expect(playroom).to_contain_text("Asleep")


def days(where: Any) -> Any:
    return where.locator(".days button")


async def test_the_week_is_everyone_s_or_one_player_s(opened: Any) -> None:
    page = await opened("/week")
    living = card(page, "Living room", "week")
    await expect(living.locator(".title")).to_have_text("11 h 54 in 7 days")
    await expect(living.locator(".games li")).to_have_count(2)
    await days(living).nth(4).click()
    # Two days ago, under that day's limit: the lab's is half an hour more at the weekend.
    weekend = (datetime.date.today() - datetime.timedelta(days=2)).weekday() >= 5
    limit = "3 h · 12" if weekend else "2 h 30 · 42"
    await expect(living.locator(".detail").first).to_contain_text(f"3 h 12 of {limit} min over")
    await expect(living.locator(".games li").first).to_contain_text("2 h")
    await days(living).nth(4).click()
    await expect(living.locator(".detail").first).to_have_text("1 h 42 a day on average")

    await button(living, "Léa").click()
    await expect(living.locator(".title")).to_have_text("6 h 14 in 7 days")
    await expect(living.locator(".games")).to_be_hidden()  # the console does not say whose games they were
    # Each console has its own choice, kept from one view to the other.
    await expect(card(page, "Playroom", "week").get_by_role("button", name="Everyone")).to_have_class("chosen")
    await page.get_by_role("tab", name="Rules").click()
    await page.get_by_role("tab", name="Week").click()
    await expect(living.locator(".title")).to_have_text("6 h 14 in 7 days")
    await button(living, "Everyone").click()


async def test_a_limit_is_shown_before_it_is_sent(lab: dashboard_lab.Lab, opened: Any) -> None:
    living = card(await opened("/rules"), "Living room", "rules")
    status = living.get_by_role("status")
    await expect(living.locator(".title")).to_have_text("2 h 30 on weekdays ·3 h at weekends")
    before = len(lab.agents[LIVING].orders)
    await living.get_by_role("button", name="Tuesday").click()
    await expect(living.get_by_role("button", name="Set 2 h 30")).to_be_disabled()
    await button(living, "+15 min").click()
    await expect(status).to_have_text("Tuesday: 2 h 30 → 2 h 45")
    await button(living, "Cancel").click()
    await expect(status).to_have_text("Tap a day to change its limit")
    assert len(lab.agents[LIVING].orders) == before

    await living.get_by_role("button", name="Tuesday").click()
    await button(living, "−15 min").click()
    await button(living, "Set 2 h 15").click()
    assert await ordered(lab, before) == ("limit_tue", 135)
    await expect(status).to_have_text("Sent")
    await expect(living.get_by_role("button", name="Tuesday: 2 h 15")).to_be_visible()
    await expect(living.locator(".title")).to_have_text("Each day’s limit")
    await living.get_by_role("button", name="Tuesday").click()
    await button(living, "No limit").click()
    await living.locator(".confirm .chosen").click()
    await expect(living.get_by_role("button", name="Tuesday: No limit")).to_be_visible()
    await living.get_by_role("button", name="Tuesday").click()
    for _ in range(7):  # from no limit, four hours, then down
        await button(living, "−15 min").click()
    await button(living, "Set 2 h 30").click()
    await expect(living.get_by_role("button", name="Tuesday: 2 h 30")).to_be_visible()


async def test_a_sleeping_console_gets_its_limit_when_it_wakes_up(lab: dashboard_lab.Lab, opened: Any) -> None:
    page = await opened("/rules")
    playroom = card(page, "Playroom", "rules")
    waits = "When the console wakes up: Saturday: 1 h 45"
    await playroom.get_by_role("button", name="Saturday").click()
    await button(playroom, "+15 min").click()
    await expect(playroom.get_by_role("status")).to_contain_text("The console gets it when it wakes up")
    await button(playroom, "Set 1 h 45").click()
    await expect(playroom.get_by_role("status")).to_have_text("Sent, applied when the console wakes up")
    await expect(playroom.get_by_role("status")).to_have_text(waits, timeout=10000)
    await page.reload()  # it is the broker that says so, not the page
    await expect(playroom.get_by_role("status")).to_have_text(waits)
    await expect(playroom.get_by_role("button", name="Saturday: 1 h 30")).to_be_visible()
    await asyncio.to_thread(lab.wake, PLAYROOM)
    await expect(playroom.get_by_role("button", name="Saturday: 1 h 45")).to_be_visible()
    await expect(playroom.get_by_role("status")).to_have_text("Tap a day to change its limit")
    await asyncio.to_thread(lab.sleep, PLAYROOM)


async def test_a_limit_the_console_refuses(lab: dashboard_lab.Lab, opened: Any) -> None:
    living = card(await opened("/rules"), "Living room", "rules")
    lab.agents[LIVING].reject_next = True
    await living.get_by_role("button", name="Friday").click()
    await button(living, "+15 min").click()
    await button(living, "Set 2 h 45").click()
    await expect(living.get_by_role("status")).to_contain_text("refused this order")
    await expect(living.get_by_role("button", name="Friday: 2 h 30")).to_be_visible()


async def test_a_limit_that_would_stop_today_s_play(opened: Any) -> None:
    living = card(await opened("/rules"), "Living room", "rules")
    today = datetime.datetime.now().strftime("%A")
    await living.get_by_role("button", name=today).click()
    for _ in range(8):
        await button(living, "−15 min").click()
    await expect(living.get_by_role("status")).to_contain_text("Today’s time would be up: 1 h 35 already played")
    await button(living, "Cancel").click()


async def test_who_may_only_look_changes_no_rule(lab: dashboard_lab.Lab, opened: Any) -> None:
    page = await opened("/rules", user="reader")
    living = card(page, "Living room", "rules")
    await expect(living.get_by_role("status")).to_contain_text("account may look, not change")
    for i in range(7):
        await expect(days(living).nth(i)).to_be_disabled()
    await expect(living.locator(".under").get_by_role("button")).to_have_count(0)
    # Nor by asking Home Assistant without the card.
    before = len(lab.agents[LIVING].orders)
    said = await page.evaluate(
        """() => {
          const { hass } = document.querySelector("home-assistant");
          const device_id = Object.values(hass.devices).find((d) => d.name === "Living room").id;
          return hass.callService("boreale", "set_limits", { day: "mon", minutes: 600 }, { device_id }, false)
            .then(() => "sent", (error) => error.message);
        }"""
    )
    assert said == "Unauthorized"
    assert len(lab.agents[LIVING].orders) == before


async def test_a_card_and_a_section_for_a_dashboard_of_one_s_own(lab: dashboard_lab.Lab, opened: Any) -> None:
    device = await asyncio.to_thread(lab.device, PLAYROOM)
    config = {
        "views": [
            {
                "type": "sections",
                "path": "home",
                "sections": [
                    {"strategy": {"type": "custom:boreale-console", "device_id": device}},
                    {"type": "grid", "cards": [{"type": "custom:boreale-rules"}]},
                ],
            }
        ]
    }
    await asyncio.to_thread(lab.save, "boreale-own", config)
    page = await opened("/../boreale-own/home")
    await expect(page.locator("boreale-today .name, boreale-week .name")).to_have_text(["Playroom", "Playroom"])
    await expect(page.locator("boreale-rules .name")).to_have_text("Living room")  # the first one


async def test_the_card_picker_shows_the_cards(lab: dashboard_lab.Lab, opened: Any) -> None:
    views = [{"type": "sections", "path": "home", "sections": [{"type": "grid", "cards": []}]}]
    await asyncio.to_thread(lab.save, "boreale-picker", {"views": views})
    page = await opened("/../boreale-picker/home?edit=1", viewport={"width": 1280, "height": 900})
    await page.locator("hui-grid-section .add").last.click()
    await page.get_by_role("tab", name="By card").click()
    picker = page.locator("hui-card-picker")
    await picker.get_by_role("textbox").first.fill("Boréale")
    for kind, says in (("today", "Living room"), ("week", "in 7 days"), ("rules", "on weekdays"), ("pulka", "Pulka")):
        await expect(picker.locator(f"boreale-{kind}")).to_contain_text(says)
    # The household's card is offered too; it shows nothing while no console is linked.
    await expect(picker.locator("boreale-household")).to_have_count(1)


@pytest.mark.parametrize("language", LANGUAGES)
async def test_the_week_and_the_rules_fit_a_small_phone(opened: Any, language: str) -> None:
    page = await opened("/week", language=language, viewport={"width": 320, "height": 800})
    cut = """all => all.filter((e) => e.clientWidth && (e.scrollWidth > e.clientWidth + 1
      || e.getBoundingClientRect().right > innerWidth - 8)).map((e) => e.textContent)"""
    week = card(page, "Living room", "week")
    await days(week).nth(4).click()
    assert await week.locator(".title, .detail, .chips button").evaluate_all(cut) == []
    await page.goto(page.url.replace("/week", "/rules"))
    rules = card(page, "Living room", "rules")
    await days(rules).nth(3).click()
    await rules.locator(".stepper button").nth(1).click()
    parts = rules.locator(".title, .title span, .detail, .value, button, .note")
    assert await parts.evaluate_all(cut) == []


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


@pytest.fixture
def linked(lab: dashboard_lab.Lab) -> Any:
    """The living room and the playroom linked in PlayGuard: three hours a day for both. Apart again after the test."""
    lab.link()
    yield lab
    lab.sleep(PLAYROOM)
    lab.unlink()


async def test_the_household_has_its_view(linked: dashboard_lab.Lab, opened: Any) -> None:
    page = await opened("/household")
    home = page.locator("boreale-household")
    # The playroom sleeps: the living room counts without it, and keeps its offline buffer for it.
    await expect(home.locator(".figure")).to_have_text("30 min")
    await expect(home).to_contain_text("Played by the household: 2 h 30 of 3 h")
    await expect(home.locator(".now")).to_have_text("A console is missing")
    await expect(home.get_by_role("status")).to_have_text(
        "Playroom is out of reach: 15 min kept for it until it is back"
    )
    rows = home.locator(".parts:not(.who) li")
    await expect(rows).to_have_count(2)
    for text in ("Living room", "1 h 35", "Starlit Garden"):
        await expect(rows.nth(0)).to_contain_text(text)
    for text in ("Playroom", "40 min", "Out of reach · 15 min kept for it"):
        await expect(rows.nth(1)).to_contain_text(text)
    # Who played: Léa's two accounts are one person, Tom's are not matched yet and stay apart.
    who = home.locator(".who li")
    await expect(who.nth(0)).to_contain_text("Léa")
    await expect(who.nth(0)).to_contain_text("Living room 53 min · Playroom")
    await expect(home.get_by_role("heading", name="Not matched yet")).to_be_visible()
    await expect(who.filter(has_text="Tom")).to_have_count(2)
    await expect(home.locator(".players")).to_contain_text("Linked consoles, Who plays")
    total = await who.nth(0).locator("span").text_content()
    await home.get_by_role("button", name="Week", exact=True).click()
    await expect(who.nth(0).locator("span")).not_to_have_text(total or "")
    await home.get_by_role("button", name="Today", exact=True).click()

    settings = home.locator(".settings div")
    await expect(settings).to_have_text(["Household's limit today3 h"])
    for name in ("+15 min", "+30 min", "+1 h", "−5 min", "+5 min"):
        await expect(home.get_by_role("button", name=name, exact=True)).to_be_enabled()

    # The day of a linked console says the household's too.
    await page.goto(linked.url)
    living = card(page, "Living room")
    await expect(living.locator(".figure")).to_have_text("30 min")
    await expect(living).to_contain_text("Played by the household: 2 h 30 of 3 h")

    # The playroom is back: nothing is kept any more, both are counted as they tell.
    await page.goto(f"{linked.url}/household")
    await asyncio.to_thread(linked.wake, PLAYROOM)
    await asyncio.to_thread(linked.link, False)
    await expect(home.locator(".figure")).to_have_text("45 min")
    await expect(home.locator(".now")).to_have_text("Up to date")
    await expect(home.get_by_role("status")).to_be_empty()
    await expect(rows.nth(1)).not_to_contain_text("Out of reach")

    # Settings changed on both at once, and a limit the living room has not written yet.
    await asyncio.to_thread(lambda: linked.link(False, conflict=True, applied=False))
    await expect(home.get_by_role("status")).to_contain_text("hold different settings")
    await expect(home.get_by_role("status")).to_contain_text("Living room has not applied this limit yet")


async def test_extra_time_and_the_buffer_are_for_the_household(linked: dashboard_lab.Lab, opened: Any) -> None:
    page = await opened("/household")
    home = page.locator("boreale-household")
    await expect(home.locator(".figure")).to_have_text("30 min")
    orders = linked.agents[LIVING].orders
    before = len(orders)
    # The first press shows what it gives, the second sends it, to one console.
    await home.get_by_role("button", name="+30 min", exact=True).click()
    await home.get_by_role("button", name="Give +30 min").click()
    await expect(home.locator(".figure")).to_have_text("1 h")
    await expect(home.locator(".settings div").nth(1)).to_have_text("Extra time for everyone30 min")
    await expect(home).to_contain_text("Played by the household: 2 h 30 of 3 h 30")
    topics = [topic.split("/playguard/")[1] for topic, _ in orders[before:]]
    assert topics == ["group_add_bonus_time/set"]

    await home.get_by_role("button", name="+5 min", exact=True).click()
    await home.get_by_role("button", name="Set 20 min").click()
    await expect(home.locator(".stepper .value")).to_have_text("20 min")
    await expect(home.locator(".buffer button.chosen")).to_be_hidden()


async def test_an_order_for_the_household_is_confirmed_on_a_console(linked: dashboard_lab.Lab, opened: Any) -> None:
    await asyncio.to_thread(linked.asks, True)
    page = await opened("/household")
    home = page.locator("boreale-household")
    await expect(home).to_contain_text("Each change is confirmed on Living room")
    give = home.get_by_role("button", name="+15 min", exact=True)
    await expect(give).to_be_enabled()
    asked = home.locator(".asked li")
    for refusal, said in (
        (None, "accepted on"),
        ("not_confirmed", "refused on"),
        ("expired", "expired, not confirmed on"),
    ):
        await home.get_by_role("button", name="+15 min", exact=True).click()
        await home.get_by_role("button", name="Give +15 min").click()
        await expect(asked).to_have_text("…+15 min for everyone: confirm it on Living room")
        await asyncio.to_thread(linked.agents[LIVING].answer, refusal)
        await expect(asked).to_contain_text(f"+15 min for everyone: {said} Living room")
    await asyncio.to_thread(linked.asks, False)


async def test_a_console_that_cannot_confirm_takes_no_order(linked: dashboard_lab.Lab, opened: Any) -> None:
    await asyncio.to_thread(linked.asks, True, False)
    page = await opened("/household")
    home = page.locator("boreale-household")
    await expect(home).to_contain_text("update PlayGuard and its agent")
    await expect(home.get_by_role("button", name="+15 min", exact=True)).to_be_disabled()
    await asyncio.to_thread(linked.asks, False)


async def test_no_household_without_linked_consoles(opened: Any) -> None:
    page = await opened()
    await expect(card(page, "Living room").locator(".figure")).to_have_text("55 min")
    await expect(page.locator("boreale-household")).to_have_count(0)
    await expect(page.get_by_role("tab", name="Household")).to_have_count(0)


@pytest.mark.parametrize("language", LANGUAGES)
async def test_the_household_fits_a_small_phone(linked: dashboard_lab.Lab, opened: Any, language: str) -> None:
    await asyncio.to_thread(lambda: linked.link(True, conflict=True, applied=False, reserved_min=10))
    page = await opened("/household", language=language, viewport={"width": 320, "height": 800})
    home = page.locator("boreale-household")
    await expect(home.locator(".figure")).to_be_visible()
    await expect(home.locator(".settings div")).to_have_count(2)  # the limit and what is reserved
    cut = """all => all.filter((e) => e.clientWidth && (e.scrollWidth > e.clientWidth + 1
      || e.getBoundingClientRect().right > innerWidth - 8)).map((e) => e.textContent)"""
    parts = home.locator(
        ".name, .now span, .figure, .line, .detail, .note, h3, .parts small, .parts span, .periods button, .settings div"
    )
    assert await parts.evaluate_all(cut) == []


async def test_the_dashboard_is_offered(opened: Any) -> None:
    """Settings › Dashboards › Add dashboard shows it, with its description."""
    page = await opened("/../config/lovelace/dashboards")
    await page.get_by_role("button", name="Add dashboard").click()
    await expect(page.get_by_text("Your consoles’ play time, on the shore")).to_be_visible()


async def test_the_dashboard_is_offered_right_after_the_first_console(lab: dashboard_lab.Lab, opened: Any) -> None:
    """The link that ends the set-up, on a page opened before the first console:
    Home Assistant had not given it the dashboard's script."""
    page = await opened("/../config/integrations/dashboard")
    # As the page would be: no strategy of ours, until it is loaded again.
    await page.evaluate("window.customStrategies = []")
    await page.evaluate(
        "link => document.body.insertAdjacentHTML("
        "'beforeend', `<div style='position:fixed;top:0;left:50%;z-index:9'>${link}Go</a></div>`)",
        DASHBOARDS_LINK,
    )
    await page.get_by_role("link", name="Go", exact=True).click()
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
