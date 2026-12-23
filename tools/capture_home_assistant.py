#!/usr/bin/env python3
"""Takes the home page's screenshots (site/README.md): a real
Home Assistant with this working tree's integration and two made-up consoles
(tools/fake_agent.py's documents, invented games and names), its dashboards made
of Home Assistant's own cards, in each language and both themes.

    python3 tools/capture_home_assistant.py site/assets/shots [--language fr --language de]

It starts a Mosquitto and a Home Assistant of its own, in a temporary
folder (port 8123 has to be free), and stops them at the end. It needs `mosquitto`,
and a Python 3.14 with:

    uv pip install -r requirements_test.txt playwright pillow

and Playwright's Chromium (`playwright install chromium`, or its path in
CHROMIUM). The texts Home Assistant does not have (the rooms, the headings) are
the site's own, `shot_*` in site/i18n/. What it shows is in the published
release: an entity of the next one has no place here.
"""

import argparse
import asyncio
import datetime
import io
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import time
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

import aiohttp
from PIL import Image, ImageDraw
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import fake_agent  # noqa: E402

# Home Assistant's own port: with another one, it asks to confirm it over the page.
BROKER, HTTP = 18830, 8123
URL = f"http://localhost:{HTTP}"
CLIENT = f"{URL}/"
CONFIG = """\
homeassistant:
  time_zone: Europe/Paris
  country: FR
frontend:
config:
history:
recorder:
logger:
  default: error
"""
# The languages, by the site's catalogs; Home Assistant's own code when it differs.
CODES = {"en-US": "en"}
SKIP = {"fr-CA"}  # Home Assistant has it not: the site shows French's

GAMES = {
    "0100A00000010000": "Starlit Garden",
    "0100A00000020000": "Comet Kart Racers",
    "0100A00000030000": "Moonhop Odyssey",
}
GARDEN, KARTS, _ = GAMES
LEA, TOM = "A1" * 16, "B2" * 16
LIVING, KIDS = "a1b2c3d4", "e5f6a7b8"

# ---- The games' icons, drawn.


def icon(game: str) -> bytes:
    top, bottom = ((38, 28, 92), (28, 84, 140)) if game == GARDEN else ((250, 140, 60), (120, 30, 90))
    image = Image.new("RGB", (512, 512))
    draw = ImageDraw.Draw(image)
    for y in range(512):
        draw.line([(0, y), (512, y)], fill=tuple(int(a + (b - a) * y / 511) for a, b in zip(top, bottom, strict=True)))
    if game == GARDEN:
        stars = random.Random(3)
        for _ in range(40):
            x, y, s = stars.randrange(512), stars.randrange(300), stars.choice([2, 3, 4])
            draw.ellipse([x, y, x + s, y + s], fill=(235, 240, 255))
        draw.ellipse([340, 70, 430, 160], fill=(255, 226, 150))
        draw.ellipse([-120, 330, 380, 820], fill=(40, 140, 100))
        draw.ellipse([200, 370, 720, 900], fill=(28, 104, 84))
        for x, h, petals in ((110, 90, (255, 150, 190)), (190, 120, (255, 210, 120)), (270, 80, (190, 160, 255))):
            draw.line([(x, 400), (x, 400 - h)], fill=(20, 70, 55), width=9)
            draw.ellipse([x - 30, 368 - h, x + 30, 428 - h], fill=petals)
            draw.ellipse([x - 11, 387 - h, x + 11, 409 - h], fill=(255, 250, 225))
    else:
        draw.ellipse([150, 90, 362, 302], fill=(255, 220, 140))
        draw.polygon([(0, 512), (210, 290), (302, 290), (512, 512)], fill=(60, 30, 70))
        draw.rounded_rectangle([170, 370, 342, 440], 30, fill=(0, 200, 190))
        draw.rounded_rectangle([205, 325, 307, 390], 26, fill=(12, 40, 80))
        draw.ellipse([158, 415, 218, 475], fill=(20, 16, 30))
        draw.ellipse([294, 415, 354, 475], fill=(20, 16, 30))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=92)
    return out.getvalue()


# ---- The consoles.


def documents(console: str, name: str, played: int, limit: int, game: str, share: float, bedtime: str) -> dict:
    """A console's documents: today, and the finished days of seven months."""
    now, today = int(time.time()), datetime.date.today()
    state = fake_agent.playguard_state()
    state.update(ts=now, local_date=today.isoformat(), weekday=today.isoweekday() % 7)
    state["console"].update(id=console, name=name, app_version="1.4.0")
    state["timer"].update(limit_today_min=limit, remaining_min=limit - played, used_min=played, extended_today_min=0)
    state["timer"]["bedtime"]["start"] = bedtime
    playing = {"app_id": game, "name": GAMES[game], "since": now - 2400}
    state["activity_today"] = {"used_min": played, "now_playing": playing}

    def day(date: datetime.date, total: int, lea: int, final: bool) -> dict:
        accounts = [(LEA, lea), (TOM, total - lea)]
        return {
            "schema": 1,
            "source": "agent",
            "ts": now,
            "local_date": date.isoformat(),
            "final": final,
            "total_s": total * 60,
            "total_min": total,
            "per_app": [{"app_id": game, "s": total * 60, "min": total}],
            "per_account": [{"uid": uid, "s": m * 60, "min": m} for uid, m in accounts],
            "now_playing": None if final else {"app_id": game, "since": playing["since"]},
        }

    system = fake_agent.fixture("system.json")
    system["ts"] = now
    system["power"]["battery_pct"] = 87 if console == LIVING else 64
    docs = {
        "capabilities": fake_agent.capabilities("playguard"),
        "playguard/state": state,
        "playguard/activity": day(today, played, int(played * share), False),
        "playguard/names": {"schema": 1, "games": GAMES, "accounts": {LEA: "Léa", TOM: "Tom"}},
        "system": system,
    }
    luck = random.Random(console)
    for back in range(1, 215):
        date = today - datetime.timedelta(days=back)
        base = 105 if date.weekday() in (2, 5, 6) else 50
        base *= 1.35 if date.month in (7, 8) else 1
        total = int(base * luck.uniform(0.6, 1.25))
        lea = min(total, int(total * share * luck.uniform(0.75, 1.2)))
        docs[f"playguard/activity/{date}"] = day(date, total, lea, True)
    return docs


def consoles() -> list[fake_agent.FakeAgent]:
    agents = []
    for console, name, *rest in (
        (LIVING, "Living room", 95, 150, GARDEN, 0.56, "21:00:00"),
        (KIDS, "Kids room", 40, 90, KARTS, 0.4, "20:30:00"),
    ):
        agent = fake_agent.FakeAgent(f"boreale/{console}", documents(console, name, *rest), "127.0.0.1", BROKER, None)
        agent.connect()
        time.sleep(1)
        for game in (GARDEN, KARTS):
            agent._client.publish(f"boreale/{console}/icon/{game}", icon(game), qos=1, retain=True)
        agents.append(agent)
    return agents


def living(agents: list[fake_agent.FakeAgent], availability: str) -> None:
    """The living room's console goes to sleep, or wakes up."""
    agents[0]._client.publish(f"{agents[0].base}/availability", availability, qos=1, retain=True).wait_for_publish(5)


# ---- Home Assistant.


def call(path: str, data: dict | None = None, token: str = "", form: bool = False) -> Any:
    body = None if data is None else (urllib.parse.urlencode(data) if form else json.dumps(data)).encode()
    headers = {"Content-Type": "application/x-www-form-urlencoded" if form else "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with urllib.request.urlopen(urllib.request.Request(URL + path, body, headers), timeout=30) as answer:
            text = answer.read()
    except urllib.error.HTTPError as error:
        sys.exit(f"capture: {path}: {error.code} {error.read()[:300]!r}")
    return json.loads(text) if text else None


def wait(path: str = "/api/onboarding") -> None:
    """Until Home Assistant answers."""
    for _ in range(480):
        try:
            urllib.request.urlopen(f"{URL}{path}", timeout=2).close()
            return
        except OSError:
            time.sleep(0.25)


def set_up() -> dict:
    """The first user, MQTT on the broker, and the consoles found there; the user's tokens."""
    wait()
    user = {"client_id": CLIENT, "name": "Demo", "username": "demo", "password": "demo-demo", "language": "en"}
    code = call("/api/onboarding/users", user)["auth_code"]
    tokens = call("/auth/token", {"grant_type": "authorization_code", "code": code, "client_id": CLIENT}, form=True)
    token = tokens["access_token"]
    call("/api/onboarding/core_config", {}, token)
    call("/api/onboarding/analytics", {}, token)
    call("/api/onboarding/integration", {"client_id": CLIENT, "redirect_uri": CLIENT}, token)
    flows = "/api/config/config_entries/flow"
    flow = call(flows, {"handler": "mqtt"}, token)["flow_id"]
    other = {"set_client_cert": False, "set_ca_cert": "off"}
    broker = {"broker": "127.0.0.1", "port": BROKER, "protocol": "5", "other_settings": other}
    call(f"{flows}/{flow}", broker, token)
    return tokens


async def commands(token: str, *messages: dict) -> list:
    """Commands of Home Assistant's websocket, one after the other; their results."""
    results = []
    async with aiohttp.ClientSession() as session, session.ws_connect(f"{URL}/api/websocket") as socket:
        await socket.receive_json()
        await socket.send_json({"type": "auth", "access_token": token})
        await socket.receive_json()
        for number, message in enumerate(messages, 1):
            await socket.send_json({"id": number, **message})
            while (answer := await socket.receive_json()).get("id") != number:
                pass
            if not answer["success"]:
                sys.exit(f"capture: {message['type']}: {answer['error']}")
            results.append(answer["result"])
    return results


def dashboards(texts: dict) -> dict[str, dict]:
    """The three dashboards, by their address: Home Assistant's own cards."""
    named = {"type": "entity"}  # the entity's own name, without the console's

    def minutes(n: int) -> str:
        return "+" + texts["shot_min"].replace("{n}", str(n))

    def size(columns: int, rows: int | None = None) -> dict:
        return {"columns": columns} | ({"rows": rows} if rows else {})

    def tile(entity: str, columns: int, **more: Any) -> dict:
        return {"type": "tile", "entity": entity, "name": named, "grid_options": size(columns), **more}

    def extra(room: str, name: str, button: str) -> dict:
        target = {"entity_id": f"button.{room}_extra_time_{button}"}
        action = {"action": "perform-action", "perform_action": "button.press", "target": target}
        return {"type": "button", "name": name, "show_icon": False, "tap_action": action, "grid_options": size(4, 1)}

    def console(room: str, title: str, mark: str, limit: int) -> dict:
        battery = {"type": "entity", "entity": f"sensor.{room}_battery", "color": "green"}
        cards = [
            {"type": "heading", "heading": title, "icon": mark, "heading_style": "title", "badges": [battery]},
            {
                "type": "picture",
                "image": "",
                "image_entity": f"image.{room}_current_app_icon",
                "grid_options": size(4, 2),
            },
            tile(f"sensor.{room}_now_playing", 8, color="cyan"),
            tile(f"sensor.{room}_play_time_today", 8, color="blue"),
            {
                "type": "gauge",
                "entity": f"sensor.{room}_screen_time_remaining",
                "name": texts["shot_left"],
                "min": 0,
                "max": limit,
                "severity": {"green": 30, "yellow": 10, "red": 0},
                "grid_options": size(12, 3),
            },
            extra(room, minutes(15), "15_min"),
            extra(room, minutes(30), "30_min"),
            extra(room, "+" + texts["shot_hour"].replace("{n}", "1"), "1_h"),
            tile(f"time.{room}_bedtime", 12, color="indigo"),
        ]
        return {"type": "grid", "cards": cards}

    def children(**more: Any) -> dict:
        series = [
            {"entity": f"playguard:{LIVING}_account_{uid.lower()}", "name": name}
            for uid, name in ((LEA, "Léa"), (TOM, "Tom"))
        ]
        return {"type": "statistics-graph", "entities": series, "stat_types": ["mean"], "chart_type": "bar", **more}

    def view(title: str, sections: list, columns: int) -> dict:
        return {"title": title, "path": "v", "type": "sections", "max_columns": columns, "sections": sections}

    today = "number.living_room_max_screentime_today"
    rules = [
        {"type": "heading", "heading": texts["shot_rules"], "icon": "mdi:sofa", "heading_style": "title"},
        tile("binary_sensor.living_room_online", 12),
        tile(today, 12, color="blue", features=[{"type": "numeric-input", "style": "buttons"}]),
        tile("select.living_room_profile", 12, color="cyan", features=[{"type": "select-options"}]),
        tile("time.living_room_bedtime", 6, color="indigo"),
        tile("time.living_room_wake_up_time", 6, color="amber"),
        tile("switch.living_room_block_all_games", 12, features=[{"type": "toggle"}], features_position="inline"),
    ]
    rooms = [
        console("living_room", texts["shot_living"], "mdi:sofa", 150),
        console("kids_room", texts["shot_kids"], "mdi:teddy-bear", 90),
    ]
    history = [
        {"type": "heading", "heading": texts["shot_living"], "icon": "mdi:sofa", "heading_style": "title"},
        children(period="week", days_to_show=182, grid_options=size(12, 5)),
    ]
    return {
        "dashboard": view(texts["shot_home"], rooms, 2),
        "rules": view(texts["shot_home"], [{"type": "grid", "cards": rules}], 1),
        "history": view(texts["shot_home"], [{"type": "grid", "cards": history}], 1),
    }


# ---- The pictures: dashboard, suffix, width and height of the window, and how
# much of its top is left out (Home Assistant's own bar, shown once). At twice
# its size, then WebP; the ones without a phone's cut are narrow already. The
# dashboard and its phone's cut stand side by side: one height for both.
PICTURES = [
    ("dashboard", "", 840, 582, 0),
    ("dashboard", "-phone", 390, 582, 0),
    ("rules", "", 520, 564, 64),
    ("history", "", 520, 446, 64),
]
READY = """name => {
  const all = (root, out = []) => { for (const e of root.querySelectorAll('*')) { out.push(e); if (e.shadowRoot) all(e.shadowRoot, out) } return out };
  const seen = all(document), at = t => seen.filter(e => e.localName === t);
  return at('hui-section').length > 0 && !at('ha-spinner').length && (name !== 'history' || at('canvas').length > 0)
    && (name !== 'dashboard' || at('ha-gauge').length > 0);
}"""


async def capture(browser: Any, tokens: dict, out: Path, code: str, language: str, *names: str) -> None:
    async def picture(theme: str, name: str, suffix: str, width: int, height: int, top: int) -> None:
        context = await browser.new_context(
            viewport={"width": width, "height": max(height, 900)},  # a chart below the window is never drawn
            device_scale_factor=2,
            color_scheme=theme,
            locale=code,
            timezone_id="Europe/Paris",
            reduced_motion="reduce",
        )
        session = json.dumps({**tokens, "hassUrl": URL, "clientId": CLIENT, "expires": 0})
        await context.add_init_script(
            f"localStorage.hassTokens={json.dumps(session)};localStorage.selectedLanguage={json.dumps(json.dumps(language))};"
            "localStorage.dockedSidebar='\"always_hidden\"'"
        )
        page = await context.new_page()
        await page.goto(f"{URL}/boreale-{name}/v")
        await page.wait_for_function(READY, arg=name, timeout=60000)
        await page.wait_for_timeout(2500)  # the charts are drawn, the entities named
        shot = Image.open(
            io.BytesIO(await page.screenshot(clip={"x": 0, "y": top, "width": width, "height": height - top}))
        ).convert("RGB")
        target = out / code.lower() / f"{name}{suffix}-{theme}.webp"
        target.parent.mkdir(parents=True, exist_ok=True)
        shot.save(target, "WEBP", quality=82, method=6)
        await context.close()

    await asyncio.gather(*(picture(theme, *one) for theme in ("light", "dark") for one in PICTURES if one[0] in names))


async def take(out: Path, languages: list[str], tokens: dict, agents: list[fake_agent.FakeAgent]) -> None:
    token = tokens["access_token"]
    flows = "/api/config/config_entries/flow"
    for _ in range(30):
        found = [
            f for f in (await commands(token, {"type": "config_entries/flow/progress"}))[0] if f["handler"] == "boreale"
        ]
        if len(found) == 2:
            break
        await asyncio.sleep(1)
    entries = [call(f"{flows}/{f['flow_id']}", {}, token)["result"]["entry_id"] for f in found]
    for _ in range(60):  # the finished days reach the recorder a little after the consoles
        kept = (await commands(token, {"type": "recorder/list_statistic_ids"}))[0]
        if any(s["statistic_id"].startswith(f"playguard:{LIVING}_account_") for s in kept):
            break
        await asyncio.sleep(1)
    else:
        sys.exit("capture: the finished days are not in Home Assistant's statistics")
    for name in ("dashboard", "rules", "history"):
        new = {"url_path": f"boreale-{name}", "title": name, "mode": "storage"}
        await commands(token, {"type": "lovelace/dashboards/create", **new})
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        for code in languages:
            language = CODES.get(code, code)
            texts = json.loads((ROOT / "site" / "i18n" / f"{code}.json").read_text(encoding="utf-8"))
            await commands(token, {"type": "config/core/update", "language": language})
            for agent in agents:  # a profile's name is whoever made it's
                state = agent.docs["playguard/state"]
                state["profiles"] = [texts["shot_school"], texts["shot_holidays"]]
                state["timer"]["profile"] = texts["shot_school"]
                state["ts"] += 1
                agent.publish("playguard/state", state)
            for entry in entries:  # its entities take the language's names
                call(f"/api/config/config_entries/entry/{entry}/reload", {}, token)
            await asyncio.sleep(2)
            for name, view in dashboards(texts).items():
                config = {"title": "Boréale", "views": [view]}
                await commands(token, {"type": "lovelace/config/save", "url_path": f"boreale-{name}", "config": config})
            await capture(browser, tokens, out, code, language, "dashboard", "history")
            living(agents, "offline")  # the rules are changed while the console sleeps
            await asyncio.sleep(1)
            await capture(browser, tokens, out, code, language, "rules")
            living(agents, "online")
            print(f"capture: {code}", flush=True)
        await browser.close()


def main() -> None:
    known = sorted(p.stem for p in (ROOT / "site" / "i18n").glob("*.json") if p.stem not in SKIP)
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("out", type=Path, help="the folder of the pictures, one folder to each language in it")
    parser.add_argument("--language", action="append", choices=known, help="one of the site's; all of them without it")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ha-shots-") as folder:
        config = Path(folder)
        (config / "configuration.yaml").write_text(CONFIG, encoding="utf-8")
        (config / "custom_components").mkdir()
        (config / "custom_components" / "boreale").symlink_to(ROOT / "custom_components" / "boreale")
        (config / "mosquitto.conf").write_text(f"listener {BROKER} 127.0.0.1\nallow_anonymous true\n", encoding="utf-8")
        log = (config / "log").open("w")
        running = [subprocess.Popen(["mosquitto", "-c", str(config / "mosquitto.conf")], stdout=log, stderr=log)]
        try:
            hass = [sys.executable, "-m", "homeassistant", "-c", folder]
            running.append(subprocess.Popen(hass, stdout=log, stderr=log))
            time.sleep(1)
            agents = consoles()
            asyncio.run(take(args.out, args.language or known, set_up(), agents))
            for agent in agents:
                agent.leave()
        finally:
            for process in reversed(running):
                process.terminate()
                process.wait(30)


if __name__ == "__main__":
    main()
