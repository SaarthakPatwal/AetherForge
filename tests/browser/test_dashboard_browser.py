"""Real Chromium interactions with deterministic API responses; opt in explicitly."""

import json
import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast

import pytest
from playwright.sync_api import Route, expect, sync_playwright

pytestmark = pytest.mark.skipif(
    os.getenv("AETHERFORGE_BROWSER_TESTS") != "1", reason="opt-in Chromium tests"
)
ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("mobile", [False, True])
def test_submit_inspect_review_and_cancel(mobile: bool, tmp_path: Path) -> None:
    handler = partial(
        SimpleHTTPRequestHandler, directory=str(ROOT / "apps/api/src/aetherforge_api/dashboard")
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    records: list[dict[str, Any]] = []
    reviews: dict[str, Any] = {}
    script_text = '<img src=x onerror="window.injected=true">'

    def respond(route: Route) -> None:
        path = route.request.url.split("/api/v1", 1)[1].split("?", 1)[0]
        data: Any = []
        if path == "/repositories":
            data = [{"id": "repo", "display_name": "Browser test repository"}]
        elif path == "/runs":
            if route.request.method == "POST":
                payload = cast(dict[str, Any], route.request.post_data_json)
                record = {
                    "id": str(len(records) + 1),
                    "objective": payload["objective"],
                    "status": "awaiting_review",
                }
                records.append(record)
                data = record
            else:
                data = records
        else:
            parts = path.strip("/").split("/")
            record = next(item for item in records if item["id"] == parts[1])
            suffix = parts[2] if len(parts) > 2 else ""
            if not suffix:
                data = record
            elif suffix == "review":
                if route.request.method == "POST":
                    reviews[record["id"]] = route.request.post_data_json
                    record["status"] = "completed"
                data = reviews.get(record["id"], {})
            elif suffix == "cancel":
                record["status"] = "cancelled"
                data = record
            elif suffix == "patch-proposals":
                data = [{"summary": "Candidate patch", "diff": script_text}]
            elif suffix == "tests":
                data = [
                    {
                        "phase": "patched",
                        "exit_code": 0,
                        "duration_ms": 10,
                        "image_digest": "python@sha256:test",
                        "output": "All checks passed",
                    }
                ]
        route.fulfill(status=200, content_type="application/json", body=json.dumps(data))

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 390 if mobile else 1440, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.route("**/api/v1/**", respond)
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.locator("#objective").fill("Repair pagination")
            page.locator("#submit").click()
            expect(page.locator("#title")).to_have_text("Repair pagination")
            expect(page.locator("#patches")).to_contain_text(script_text)
            assert page.evaluate("window.injected === undefined")
            expect(page.locator("#tests")).to_contain_text("All checks passed")
            page.locator("#comment").fill("Verified baseline and patched tests")
            page.locator("#decide").click()
            expect(page.locator("#saved-review")).to_contain_text("approve:")
            expect(page.locator("#decide")).to_be_disabled()
            page.locator("#objective").fill("Second task")
            page.locator("#submit").click()
            expect(page.locator("#title")).to_have_text("Second task")
            # Review text must not carry over to a different run.
            expect(page.locator("#comment")).to_have_value("")
            page.on("dialog", lambda dialog: dialog.accept())
            page.locator("#cancel").click()
            expect(page.locator("#status")).to_contain_text("cancelled")
            expect(page.locator("#cancel")).to_be_disabled()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.screenshot(path=str(tmp_path / "dashboard.png"), full_page=True)
            page.route(
                "**/api/v1/repositories",
                lambda route: route.fulfill(status=200, content_type="application/json", body="[]"),
            )
            page.reload()
            expect(page.locator("#submit")).to_be_disabled()
            expect(page.locator("#message")).to_contain_text("No enrolled repositories")
            page.route(
                "**/api/v1/runs?*",
                lambda route: route.fulfill(
                    status=503, content_type="text/plain", body="Unavailable"
                ),
            )
            page.locator("#refresh").click()
            expect(page.locator("#message")).to_contain_text("unreadable response (503)")
            assert not errors
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
