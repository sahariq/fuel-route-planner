"""Open the map page in headless Chromium, check it and take screenshots.

pip install -r requirements-dev.txt && playwright install chromium
python manage.py runserver
python scripts/browser_check.py
"""

import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

SERVER = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
SHOTS = Path(__file__).resolve().parent.parent / "screenshots"
SHOTS.mkdir(exist_ok=True)


def wait_for_tiles(page):
    page.wait_for_function(
        """() => { const t = [...document.querySelectorAll('.leaflet-tile')];
                   return t.length && t.every(x => x.complete && x.naturalWidth); }""",
        timeout=30_000,
    )
    page.wait_for_timeout(1500)  # the tiles fade in


with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))

    # 1. A link from the API opens with the route drawn.
    api = page.request.get(f"{SERVER}/api/route/?start=New York, NY&finish=Los Angeles, CA").json()
    page.goto(api["map_url"])
    expect(page.locator("#result")).to_be_visible(timeout=30_000)
    count = api["summary"]["fuel_stops"]
    expect(page.locator("#stops li")).to_have_count(count)
    expect(page.locator(".leaflet-marker-icon")).to_have_count(count + 2)  # plus start and finish
    expect(page.locator("#cost")).to_have_text(f"${api['summary']['total_fuel_cost_usd']:.2f}")
    expect(page.locator("path.leaflet-interactive")).to_have_count(2)
    wait_for_tiles(page)
    page.screenshot(path=SHOTS / "coast-to-coast.png")

    # 2. Clicking a stop opens its details.
    page.locator("#stops button").nth(2).click()
    expect(page.locator(".leaflet-popup")).to_contain_text(api["fuel_stops"][2]["name"])
    wait_for_tiles(page)
    page.screenshot(path=SHOTS / "stop-details.png")

    # 3. The form works, and errors are readable.
    page.goto(SERVER)
    page.get_by_label("Start", exact=True).fill("Chicago, IL")
    page.get_by_label("Finish").fill("Toronto, ON")
    page.get_by_role("button", name="Plan route").click()
    expect(page.locator("#message")).to_contain_text("outside the USA", timeout=30_000)
    wait_for_tiles(page)
    page.screenshot(path=SHOTS / "error.png")
    page.get_by_label("Finish").fill("Dallas, TX")
    page.get_by_role("button", name="Plan route").click()
    expect(page.locator("#result")).to_be_visible(timeout=30_000)
    expect(page.locator("#message")).to_be_hidden()

    # 4. Names from the data are shown as text and never run as HTML.
    hostile = '<img src=x onerror="window.hacked=1">'
    for stop in api["fuel_stops"]:
        stop.update(name=hostile, city=hostile, address=hostile)
    api["start"]["name"], api["warnings"] = hostile, [hostile]
    page.route("**/api/route/**", lambda route: route.fulfill(json=api))
    page.reload()
    expect(page.locator("#stops li")).to_have_count(count)
    page.locator("#stops button").first.click()
    expect(page.locator(".leaflet-popup")).to_contain_text(hostile)
    expect(page.locator("#message")).to_have_text(hostile)
    assert page.evaluate("window.hacked") is None, "a station name ran as HTML"
    assert page.locator("img[src=x]").count() == 0, "a station name became an element"
    page.unroute("**/api/route/**")
    expect(page.locator(".leaflet-control-attribution")).to_contain_text("OpenStreetMap")

    # 5. Phone size.
    page.set_viewport_size({"width": 390, "height": 844})
    page.reload()
    expect(page.locator("#result")).to_be_visible(timeout=30_000)
    wait_for_tiles(page)
    wide = page.evaluate("document.documentElement.scrollWidth > innerWidth")
    page.screenshot(path=SHOTS / "phone.png", full_page=True)
    browser.close()

if problems or wide:
    sys.exit(f"Problems: {problems}, sideways scroll: {wide}")
print(f"Map page checks passed. Screenshots are in {SHOTS}")
