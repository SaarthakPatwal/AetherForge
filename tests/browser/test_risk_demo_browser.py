"""Real browser renders the synthetic API's two investigation reports."""

import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from aetherforge_api.main import app
from fastapi.testclient import TestClient
from playwright.sync_api import Route, expect, sync_playwright

pytestmark = pytest.mark.skipif(
    os.getenv("AETHERFORGE_BROWSER_TESTS") != "1", reason="opt-in Chromium tests"
)
ASSETS = Path(__file__).resolve().parents[2] / "apps/api/src/aetherforge_api/risk_dashboard"


@pytest.mark.parametrize("mobile", [False, True])
def test_synthetic_risk_page_with_real_api_responses(mobile: bool) -> None:
    handler = partial(SimpleHTTPRequestHandler, directory=str(ASSETS))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with TestClient(app) as api, sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 390 if mobile else 1440, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))

            def respond(route: Route) -> None:
                path = route.request.url.split("/api/v1", 1)[1]
                response = api.get("/api/v1" + path)
                route.fulfill(
                    status=response.status_code,
                    content_type="application/json",
                    body=response.text,
                )

            page.route("**/api/v1/risk-demo/**", respond)
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            expect(page.locator("#signal")).to_contain_text("overnight batch failures")
            expect(page.locator("#agents li")).to_have_count(4)
            expect(page.locator("#agents")).to_contain_text("Incident analyst")
            expect(page.locator("#findings")).not_to_contain_text("inc-unapproved-1")
            expect(page.locator("#concerns")).to_contain_text("enterprise-wide impact")
            page.locator("#cases button").nth(1).click()
            expect(page.locator("#agents")).to_contain_text("Policy analyst")
            expect(page.locator("#agents")).not_to_contain_text("Incident analyst")
            expect(page.locator("#boundary")).to_contain_text("human review")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert not errors
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
