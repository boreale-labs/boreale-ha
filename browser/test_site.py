"""The integration's cards live on ha.boreale.dev's home page (site/assets/live.js), under the site's own policy."""

from collections.abc import Iterator
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import sys
import threading

from playwright.async_api import async_playwright, expect
import pytest

ROOT = Path(__file__).resolve().parents[1]


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_: object) -> None:
        pass


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    out = tmp_path_factory.mktemp("site") / "built"
    environment = {**os.environ, "SITE_OFFLINE": "1"}
    subprocess.run([sys.executable, ROOT / "tools" / "build_site.py", out], check=True, env=environment)
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=out))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


@pytest.mark.parametrize(
    ("path", "theme", "width"), [("", "dark", 1280), ("fr/", "light", 390), ("fr/?day=2026-12-24", "dark", 390)]
)
async def test_the_cards_answer_on_the_site(site: str, path: str, theme: str, width: int) -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        page = await browser.new_page(viewport={"width": width, "height": 844}, color_scheme=theme)
        asked, wrong = [], []
        page.on("request", lambda request: asked.append(request.url))
        page.on("pageerror", lambda error: wrong.append(str(error)))
        # What the page's Content-Security-Policy refuses is said in the console.
        page.on("console", lambda message: message.type == "error" and wrong.append(message.text))
        page.on("response", lambda answer: answer.ok or wrong.append(f"{answer.status} {answer.url}"))
        await page.goto(site + path)
        await page.wait_for_load_state("networkidle")
        assert not [url for url in asked if "/assets/cards/" in url]  # not before one comes near

        await page.locator("#live").scroll_into_view_if_needed()
        today = page.locator("boreale-today")
        await expect(today.locator(".figure")).to_contain_text("55" if await weekday(page) else "1")
        await expect(today.locator(".card")).to_have_css("position", "relative")  # it has its style
        if "?day=" in path:  # Christmas Eve: the feast's drawings are fetched beside the cards
            await expect(today.locator(".flyer path").first).to_be_attached()
        before = await today.locator(".detail").first.text_content()
        for _ in range(2):  # shown, then sent
            await today.locator("button").nth(1).click()
        await expect(today.locator(".detail").first).not_to_have_text(before or "")

        for view in ("week", "rules"):
            await page.locator(f"[data-view={view}]").click()
            await expect(page.locator(f"boreale-{view} .title")).to_be_visible()
        await page.locator("boreale-rules .days button").first.click()
        await expect(page.locator("boreale-rules .editor")).to_be_visible()
        # The household: the living room linked to another console, which the other views do not show.
        await page.locator("[data-view=household]").click()
        home = page.locator("boreale-household")
        await expect(home.locator(".parts:not(.who) li")).to_have_count(2)
        await expect(home.locator(".who li")).to_have_count(3)  # Léa, one person, and Tom's two accounts apart
        await expect(home.locator(".settings div")).to_have_count(1)
        # Extra time for everyone: the demonstration takes it too (a first press shows it, a second gives it).
        half = home.locator(".row button").nth(1)
        await half.click()
        await half.click()
        await expect(home.locator(".settings div")).to_have_count(2)
        await page.locator("[data-view=today]").click()
        await expect(today.locator(".detail")).to_have_count(1)
        assert all(url.startswith((site, "data:")) for url in asked)
        await browser.close()
    assert not wrong


async def weekday(page: object) -> bool:
    """Whether today, in the made-up living room, has a school day's limit."""
    script = "import('/assets/live-data.js').then((m) => new m.Demo('', '').today)"
    return await page.evaluate(script) not in ("sat", "sun")
