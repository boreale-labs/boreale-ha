#!/usr/bin/env python3
"""A real Home Assistant with this working tree's integration and made-up
consoles in the middle of an afternoon, whatever the hour: what the
dashboard's browser tests (browser/) and its pictures are taken from.

    python3 tools/dashboard_lab.py                 # stays up: http://localhost:8123, demo / demo-demo
    python3 tools/dashboard_lab.py --pictures .github/readme

The consoles, all invented: the living room (PlayGuard and Pulka, a game on),
the playroom (PlayGuard alone, asleep) and upstairs (Pulka alone). Two users
beside `demo`, who runs the house: `guest`, who does not, and `reader`,
who may only look. It needs what tools/capture_home_assistant.py does.
"""

import argparse
import asyncio
import contextlib
import copy
import datetime
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from typing import Any

HOUR = 16  # it is a little after four in the lab

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))


def afternoon() -> str:
    """A time zone where it is HOUR o'clock now (POSIX signs: Etc/GMT+7 is seven hours behind)."""
    behind = (datetime.datetime.now(datetime.UTC).hour - HOUR) % 24
    return f"Etc/GMT{behind:+d}" if behind <= 12 else f"Etc/GMT{behind - 24:+d}"


os.environ["TZ"] = ZONE = afternoon()
time.tzset()

import capture_home_assistant as ha  # noqa: E402
import fake_agent  # noqa: E402
from PIL import Image  # noqa: E402

LIVING, PLAYROOM, UPSTAIRS = ha.LIVING, ha.KIDS, "c9d0e1f2"
GARDEN, KARTS = ha.GARDEN, ha.KARTS
# The living room's day: a game, from and to, in minutes before now.
PLAYED = ((KARTS, 330, 298), (GARDEN, 214, 176), (GARDEN, 25, 0))
# Its days before, the last one first: minutes of each game, and Léa's share.
WEEK = ((70, 35, 60), (120, 72, 96), (0, 0, 0), (64, 48, 40), (90, 55, 100), (45, 20, 25))
PLAYROOM_PLAYED = ((KARTS, 280, 240),)
ROOMS = {"en": ("Living room", "Playroom", "Upstairs"), "fr": ("Salon", "Sous-sol", "Studio")}


def usual_limits(school: int, weekend: int) -> dict[str, int]:
    """Each day's limit."""
    days = fake_agent.fixture("state.json")["timer"]["limits"]
    return {day: weekend if day in ("sat", "sun") else school for day in days}


def played_before(docs: dict[str, Any]) -> None:
    """The living room's six days before today: two games, a day off, a day too long."""
    today = datetime.date.today()
    for back, (garden, karts, lea) in enumerate(WEEK, 1):
        doc = docs[f"playguard/activity/{today - datetime.timedelta(days=back)}"]
        total = garden + karts
        doc.update(total_s=total * 60, total_min=total)
        doc["per_app"] = [{"app_id": g, "s": m * 60, "min": m} for g, m in ((GARDEN, garden), (KARTS, karts)) if m]
        doc["per_account"] = [
            {"uid": uid, "s": m * 60, "min": m} for uid, m in ((ha.LEA, lea), (ha.TOM, total - lea)) if m
        ]


def living_room(name: str) -> dict[str, Any]:
    now = int(time.time())
    docs = ha.documents(LIVING, name, 95, 150, GARDEN, 0.56, "21:00:00")
    state = docs["playguard/state"]
    state["activity_today"]["now_playing"]["since"] = now - 25 * 60
    state["timer"]["limits"] = usual_limits(150, 180)
    state["timer"]["profile"] = "School week"
    state["link"]["policy"] = "auto"
    played_before(docs)
    docs["capabilities"] = fake_agent.capabilities("playguard", "pulka")
    docs["pulka/state"] = {**copy.deepcopy(fake_agent.SHELF_STATE), "last_installed": "Moonhop Odyssey"}
    return docs


def playroom(name: str) -> dict[str, Any]:
    docs = ha.documents(PLAYROOM, name, 40, 90, KARTS, 0.4, "20:30:00")
    state = docs["playguard/state"]
    state["ts"] -= 95 * 60
    state["activity_today"]["now_playing"] = None
    state["timer"]["limits"] = usual_limits(90, 90)
    return docs


def upstairs(name: str) -> dict[str, Any]:
    system = fake_agent.fixture("system.json")
    system["ts"] = int(time.time())
    system["hardware"]["nickname"] = name
    return {
        "capabilities": fake_agent.capabilities("pulka"),
        "pulka/state": {**copy.deepcopy(fake_agent.SHELF_STATE), "last_installed": "Comet Kart Racers"},
        "system": system,
    }


class Lab:
    """Home Assistant, its broker and its consoles, in a temporary folder; a context manager."""

    def __init__(self, language: str = "en", copy_integration: bool = False) -> None:
        self.language = language
        self.copy_integration = copy_integration  # to change it under Home Assistant, as an update does
        self.agents: dict[str, fake_agent.FakeAgent] = {}
        self.tokens: dict[str, dict] = {}
        self.entries: dict[str, str] = {}
        self._running: list[subprocess.Popen] = []

    def __enter__(self) -> Lab:
        self._folder = tempfile.TemporaryDirectory(prefix="ha-lab-", ignore_cleanup_errors=True)
        self.folder = Path(self._folder.name)
        config = ha.CONFIG.replace("Europe/Paris", ZONE)
        (self.folder / "configuration.yaml").write_text(config, encoding="utf-8")
        (self.folder / "custom_components").mkdir()
        self.integration = self.folder / "custom_components" / "boreale"
        if self.copy_integration:
            shutil.copytree(ROOT / "custom_components" / "boreale", self.integration)
        else:
            self.integration.symlink_to(ROOT / "custom_components" / "boreale")
        try:
            # Without a file: Ubuntu's AppArmor profile lets it read only /etc/mosquitto.
            self._start("mosquitto", "-p", str(ha.BROKER))
            self.start_home_assistant()
            self._wait()
            self.tokens["demo"] = ha.set_up()
            self.command({"type": "config/core/update", "language": self.language})
            self.tokens["guest"] = self._user("guest", "system-users")
            self.tokens["reader"] = self._user("reader", "system-read-only")
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_: object) -> None:
        for agent in self.agents.values():
            agent.leave()
        for process in reversed(self._running):
            process.terminate()
        for process in self._running:
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(30)
        self._folder.cleanup()

    def _start(self, *command: str) -> subprocess.Popen:
        log = (self.folder / "log").open("a")
        self._running.append(subprocess.Popen(command, cwd=self.folder, stdout=log, stderr=log))
        return self._running[-1]

    def start_home_assistant(self) -> None:
        self._hass = self._start(sys.executable, "-m", "homeassistant", "-c", str(self.folder))

    def restart_home_assistant(self) -> None:
        """Until the consoles are there again."""
        self.stop_home_assistant()
        self.start_home_assistant()
        self._wait()

    def _wait(self) -> None:
        """Until Home Assistant answers; what it said when it stops instead."""
        for _ in range(480):
            if any(process.poll() is not None for process in self._running):
                sys.exit(f"lab: Home Assistant or Mosquitto stopped\n{(self.folder / 'log').read_text()[-2000:]}")
            if ha.answers():
                return
            time.sleep(0.25)
        sys.exit("lab: Home Assistant does not answer")

    def stop_home_assistant(self) -> None:
        self._hass.terminate()
        self._hass.wait(60)
        self._running.remove(self._hass)

    # -- Home Assistant's side --

    @property
    def token(self) -> str:
        return self.tokens["demo"]["access_token"]

    def command(self, *messages: dict, user: str = "demo") -> list:
        return asyncio.run(ha.commands(self.tokens[user]["access_token"], *messages))

    def _user(self, name: str, group: str) -> dict:
        """A user of the house who does not run it: `system-users` may do everything else, `system-read-only` only looks."""
        created = self.command({"type": "config/auth/create", "name": name.title(), "group_ids": [group]})
        user = {"username": name, "password": f"{name}-{name}"}
        create = {"type": "config/auth_provider/homeassistant/create", "user_id": created[0]["user"]["id"], **user}
        self.command(create)
        start = {"client_id": ha.CLIENT, "handler": ["homeassistant", None], "redirect_uri": ha.CLIENT}
        flow = ha.call("/auth/login_flow", start)["flow_id"]
        code = ha.call(f"/auth/login_flow/{flow}", {"client_id": ha.CLIENT, **user})["result"]
        return ha.call(
            "/auth/token", {"grant_type": "authorization_code", "code": code, "client_id": ha.CLIENT}, form=True
        )

    def add(self, console: str, docs: dict[str, Any], played: tuple = (), icons: tuple = (GARDEN, KARTS)) -> None:
        """A console comes on the broker and is added; `played` goes to the recorder as its day."""
        agent = fake_agent.FakeAgent(f"boreale/{console}", docs, "127.0.0.1", ha.BROKER, None)
        agent.obeys = True
        agent.connect()
        for game in icons:
            agent._client.publish(f"{agent.base}/icon/{game}", ha.icon(game), qos=1, retain=True)
        self.agents[console] = agent
        flows = "/api/config/config_entries/flow"
        for _ in range(60):
            found = [
                f
                for f in self.command({"type": "config_entries/flow/progress"})[0]
                if f["handler"] == "boreale" and f["context"].get("unique_id") == console
            ]
            if found:
                break
            time.sleep(0.5)
        else:
            sys.exit(f"lab: {console} was not discovered")
        flow = f"{flows}/{found[0]['flow_id']}"
        added = ha.call(flow, {}, self.token)
        if added["type"] == "menu":  # another console is there: is it the same one, under a new id?
            ha.call(flow, {"next_step_id": "confirm"}, self.token)
            added = ha.call(flow, {}, self.token)
        if "result" not in added:
            sys.exit(f"lab: {console} was not added: {added}")
        self.entries[console] = added["result"]["entry_id"]
        if played:
            self._remember(console, played)

    def entity(self, console: str, key: str) -> str:
        """An entity's id, by its key: the ids follow the language and the names."""
        for entry in self.command({"type": "config/entity_registry/list"})[0]:
            if entry["platform"] == "boreale" and entry["unique_id"] == f"{console}_{key}":
                return entry["entity_id"]
        sys.exit(f"lab: no entity {key} for {console}")

    def _remember(self, console: str, played: tuple) -> None:
        """Writes the day in the recorder's database, as if Home Assistant had been there."""
        now = time.time()
        playing, online = self.entity(console, "now_playing"), self.entity(console, "online")
        rows = [(online, "on", now - 400 * 60)]
        for game, start, end in played:
            rows.append((playing, ha.GAMES[game], now - start * 60))
            if end:
                rows.append((playing, "unknown", now - end * 60))
        for _ in range(60):
            with contextlib.closing(sqlite3.connect(self.folder / "home-assistant_v2.db", timeout=20)) as base:
                kept = dict(base.execute("SELECT entity_id, metadata_id FROM states_meta"))
                if playing in kept and online in kept:
                    base.executemany(
                        "INSERT INTO states (metadata_id, state, last_updated_ts, last_reported_ts, origin_idx) VALUES (?, ?, ?, ?, 0)",
                        [(kept[entity], state, at, at) for entity, state, at in rows],
                    )
                    base.commit()
                    return
            time.sleep(0.5)
        sys.exit("lab: the recorder keeps nothing")

    def add_all(self) -> None:
        living, play, up = ROOMS.get(self.language, ROOMS["en"])
        self.add(LIVING, living_room(living), PLAYED)
        self.add(PLAYROOM, playroom(play), PLAYROOM_PLAYED)
        self.sleep(PLAYROOM)
        self.add(UPSTAIRS, upstairs(up))
        time.sleep(2)  # it listens to the last one by then
        for title in ("Comet Kart Racers", "Pixel Cats", "Moonhop Odyssey"):
            for console in (LIVING, UPSTAIRS):
                self.download(console, title)

    def dashboard(self, path: str = "boreale-lab", **options: Any) -> str:
        """The dashboard, as *Add dashboard* makes it."""
        return self.save(path, {"strategy": {"type": "custom:boreale", **options}})

    def save(self, path: str, config: dict[str, Any]) -> str:
        """A dashboard with a configuration of its own."""
        self.command(
            {"type": "lovelace/dashboards/create", "url_path": path, "title": "Boréale", "mode": "storage"},
            {"type": "lovelace/config/save", "url_path": path, "config": config},
        )
        return f"{ha.URL}/{path}"

    def device(self, console: str) -> str:
        """A console's device, by its id."""
        for device in self.command({"type": "config/device_registry/list"})[0]:
            if self.entries[console] in device["config_entries"]:
                return device["id"]
        sys.exit(f"lab: no device for {console}")

    # -- the consoles' side --

    def publish(self, console: str, sub: str, **changes: Any) -> dict:
        """A document again, changed: `timer={...}` is merged one level down."""
        agent = self.agents[console]
        doc = copy.deepcopy(agent.docs[sub])
        for key, value in changes.items():
            if isinstance(value, dict) and isinstance(doc.get(key), dict):
                doc[key].update(value)
            else:
                doc[key] = value
        agent.publish(sub, doc)
        return doc

    def download(self, console: str, title: str, kind: str = "download_finished", pending: int = 3) -> None:
        """Pulka says what became of a download: not retained, as the agent does."""
        agent = self.agents[console]
        doc = {
            "schema": 1,
            "event_type": kind,
            "ts": int(time.time()),
            "title": title,
            "reason": None,
            "pending": pending,
        }
        agent._client.publish(f"{agent.base}/pulka/event", json.dumps(doc), qos=1).wait_for_publish(5)

    def link(self, away: bool = True, **changes: Any) -> None:
        """The living room and the playroom share three hours a day (linked in PlayGuard). `away`: the living
        room counts without the playroom, which sleeps, and keeps its offline buffer for it. What the playroom
        told before it slept stays on the broker. `changes` go to the living room's common time."""
        today = datetime.date.today().isoformat()
        for console, other, own, used, lost in ((LIVING, PLAYROOM, 95, 40, away), (PLAYROOM, LIVING, 40, 70, False)):
            doc = fake_agent.common_time(lost, own=own, used=used, quota=180, other=other) | {"local_date": today}
            doc |= changes if console == LIVING else {}
            self.agents[console].docs["playguard/common"] = doc  # an order for the group changes this one
            self.agents[console].publish("playguard/common", doc)
            if console == LIVING:  # its agent lowers its limit to what the household has left
                self.publish(
                    console,
                    "playguard/state",
                    timer={"limit_today_min": doc["limit_min"], "remaining_min": doc["left_min"]},
                )
        # Who is who, said in PlayGuard: Léa's account on each console is one person. Tom's two are not matched yet.
        lea = [{"console": console, "uid": ha.LEA.lower()} for console in (LIVING, PLAYROOM)]
        table = {"schema": 1, "group": "7f3a9c21", "rev": 1, "by": LIVING}
        self.agents[LIVING].publish(
            "playguard/people", table | {"people": [{"id": "p1", "name": "Léa", "accounts": lea}]}
        )

    def asks(self, on: bool, confirms: bool = True) -> None:
        """The living room's console asks before it carries an order out, or no longer; `confirms`: its agent
        can ask for an order for the group too."""
        agent = self.agents[LIVING]
        capabilities = agent.docs["capabilities"]
        module = {**capabilities["modules"]["playguard"], "group_confirm": confirms}
        agent.docs["capabilities"] = {**capabilities, "modules": {**capabilities["modules"], "playguard": module}}
        agent.publish("capabilities", agent.docs["capabilities"])
        state = agent.docs["playguard/state"]
        state["link"] = {**state["link"], "policy": "ask" if on else "auto"}
        agent.publish("playguard/state", state)

    def unlink(self) -> None:
        """Each console on its own again."""
        for console in (LIVING, PLAYROOM):
            alone = {"schema": 1, "group": None, "active": False, "status": "off", "members": []}
            self.agents[console].publish("playguard/common", alone)
        self.agents[LIVING].publish("playguard/people", "")
        self.publish(LIVING, "playguard/state")

    def sleep(self, console: str) -> None:
        self._available(console, "offline")

    def wake(self, console: str) -> None:
        self._available(console, "online")

    def _available(self, console: str, value: str) -> None:
        agent = self.agents[console]
        agent.asleep = value == "offline"
        if not agent.asleep:
            agent.carry_out()
        agent._client.publish(f"{agent.base}/availability", value, qos=1, retain=True).wait_for_publish(5)

    # -- the browser's side --

    async def page(self, browser: Any, *, user: str = "demo", language: str | None = None, **context: Any) -> Any:
        """A page signed in as `user`; `context` is Playwright's (viewport, color_scheme…)."""
        opened = await browser.new_context(
            **{"viewport": {"width": 390, "height": 844}, "reduced_motion": "reduce", **context}
        )
        session = json.dumps({**self.tokens[user], "hassUrl": ha.URL, "clientId": ha.CLIENT, "expires": 0})
        code = json.dumps(json.dumps(language or self.language))
        await opened.add_init_script(
            f"localStorage.hassTokens={json.dumps(session)};localStorage.selectedLanguage={code};"
            "localStorage.dockedSidebar='\"always_hidden\"'"
        )
        return await opened.new_page()


async def views(lab: Lab, browser: Any, url: str, theme: str) -> Image.Image:
    """The first console's week and rules, side by side."""
    page = await lab.page(browser, viewport={"width": 1180, "height": 900}, color_scheme=theme, device_scale_factor=2)
    cards = []
    for view in ("week", "rules"):
        await page.goto(f"{url}/{view}")
        card = page.locator(f"boreale-{view}").first
        await card.locator(".title").wait_for(timeout=60000)
        await page.wait_for_timeout(1500)
        cards.append(Image.open(io.BytesIO(await card.screenshot())).convert("RGB"))
    await page.context.close()
    gap = 48
    size = (sum(card.width for card in cards) + 3 * gap, max(card.height for card in cards) + 2 * gap)
    both = Image.new("RGB", size, cards[0].getpixel((0, 0)))
    left = gap
    for card in cards:
        both.paste(card, (left, gap))
        left += card.width + gap
    return both


async def household(lab: Lab, browser: Any, url: str, theme: str) -> Image.Image:
    """The household's card: the living room and the playroom linked, both there."""
    page = await lab.page(browser, viewport={"width": 1180, "height": 1300}, color_scheme=theme, device_scale_factor=2)
    await page.goto(f"{url}/household")
    card = page.locator("boreale-household").first
    await card.locator(".parts li").first.wait_for(timeout=60000)
    await page.wait_for_timeout(1500)
    shot = Image.open(io.BytesIO(await card.screenshot())).convert("RGB")
    await page.context.close()
    return shot


async def pictures(lab: Lab, out: Path) -> None:
    from playwright.async_api import async_playwright

    url = await asyncio.to_thread(lab.dashboard)
    out.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        for theme in ("dark", "light"):
            for name, width, height in (("phone", 390, 844), ("tablet", 1180, 800)):
                size = {"width": width, "height": height}
                page = await lab.page(browser, viewport=size, color_scheme=theme, device_scale_factor=2)
                await page.goto(url)
                await page.locator("boreale-today .figure").first.wait_for(timeout=60000)
                await page.wait_for_timeout(1500)
                language = "" if lab.language == "en" else f"-{lab.language}"
                shot = Image.open(io.BytesIO(await page.screenshot()))
                shot.convert("RGB").save(out / f"dashboard-{name}{language}-{theme}.webp", quality=86, method=6)
                await page.context.close()
            both = await views(lab, browser, url, theme)
            both.save(out / f"dashboard-views{language}-{theme}.webp", quality=86, method=6)
        # Last: linked, the living room's day is no longer the one of the pictures above.
        await asyncio.to_thread(lab.wake, PLAYROOM)
        await asyncio.to_thread(lab.link, False)
        for theme in ("dark", "light"):
            shot = await household(lab, browser, url, theme)
            shot.save(out / f"dashboard-household{language}-{theme}.webp", quality=86, method=6)
        await browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--language", default="en")
    parser.add_argument("--pictures", type=Path, help="takes the pictures (the README's) into this folder, then stops")
    args = parser.parse_args()
    with Lab(args.language) as lab:
        lab.add_all()
        if args.pictures:
            asyncio.run(pictures(lab, args.pictures))
            return
        print(f"lab: {lab.dashboard()} (demo / demo-demo, guest / guest-guest), Ctrl-C to stop", flush=True)
        with contextlib.suppress(KeyboardInterrupt):
            while True:
                time.sleep(3600)


if __name__ == "__main__":
    main()
