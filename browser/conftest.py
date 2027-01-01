"""One Home Assistant and its consoles (tools/dashboard_lab.py) for every test, a browser for each."""

from collections.abc import Awaitable, Callable, Iterator
import os
from pathlib import Path
import sys
from typing import Any

from playwright.async_api import async_playwright
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import dashboard_lab  # noqa: E402

PICTURES = os.environ.get("BROWSER_PICTURES")  # a folder: what each page shows when its test fails


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """BROWSER_SHARD=1/2 keeps every other test, so CI runs the halves side by side."""
    shard = os.environ.get("BROWSER_SHARD")
    if not shard:
        return
    part, parts = (int(number) for number in shard.split("/"))
    kept = items[part - 1 :: parts]
    config.hook.pytest_deselected(items=[item for item in items if item not in kept])
    items[:] = kept


@pytest.fixture(scope="session")
def lab() -> Iterator[dashboard_lab.Lab]:
    with dashboard_lab.Lab(copy_integration=True) as lab:
        lab.add_all()
        lab.url = lab.dashboard()
        yield lab


@pytest.fixture
async def opened(lab: dashboard_lab.Lab, request: pytest.FixtureRequest) -> Any:
    """Opens a page of the dashboard, signed in; its errors fail the test."""
    pages, errors = [], []

    async def go(path: str = "", **options: Any) -> Any:
        page = await lab.page(browser, **options)
        # (The page asks for its service worker again when Home Assistant restarts: not ours.)
        page.on("pageerror", lambda error: "ServiceWorker" in str(error) or errors.append(str(error)))
        pages.append(page)
        await page.goto(lab.url + path)
        return page

    open_page: Callable[..., Awaitable[Any]] = go
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        yield open_page
        if PICTURES:
            Path(PICTURES).mkdir(parents=True, exist_ok=True)
            for i, page in enumerate(pages):
                await page.screenshot(path=Path(PICTURES) / f"{request.node.name}-{i}.png")
        await browser.close()
    assert not errors
