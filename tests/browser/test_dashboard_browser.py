"""Real Chromium against the real API, worker, and PostgreSQL; opt in explicitly.

Only the model and the Docker sandbox are scripted. Records roll back afterwards.
"""

import os
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import pytest
from aetherforge_api.database import engine
from aetherforge_api.dependencies import get_db_session
from aetherforge_api.main import app
from aetherforge_api.public_demo import app as public_app
from aetherforge_api.repo_source import Fetch, http_fetch
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.run_store import get_active_owner_id
from aetherforge_api.seed_agents import seed_demo_agents
from aetherforge_api.settings import settings
from aetherforge_api.worker import RunWorker
from fastapi import FastAPI
from fastapi.testclient import TestClient
from playwright.sync_api import Page, Route, expect, sync_playwright
from sqlalchemy.orm import Session, sessionmaker

from tests.integration.api.test_own_agents import report
from tests.integration.api.test_question_swarm import answers
from tests.support import (
    RIGHT_FIX,
    WRONG_FIX,
    ScriptedModel,
    repair_answers,
    repository_fetch,
    scripted_verifier,
)

pytestmark = pytest.mark.skipif(
    os.getenv("AETHERFORGE_BROWSER_TESTS") != "1", reason="opt-in Chromium tests"
)
ORIGIN = "http://aetherforge.test"


@contextmanager
def browser_page(target: FastAPI, *, mobile: bool) -> Generator[Page]:
    """Serve every browser request from the application, without a network port."""
    with TestClient(target) as client, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 390 if mobile else 1440, "height": 900})
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        def respond(route: Route) -> None:
            path = route.request.url.removeprefix(ORIGIN)
            if path.endswith("/stream"):
                # The page must also work by polling when the live stream is unavailable.
                route.abort()
                return
            response = client.request(
                route.request.method,
                path,
                content=route.request.post_data_buffer,
                headers={"Content-Type": "application/json"},
            )
            route.fulfill(
                status=response.status_code,
                headers={"Content-Type": response.headers.get("content-type", "text/plain")},
                body=response.content,
            )

        page.route("**/*", respond)
        yield page
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert not errors
        browser.close()


@pytest.fixture
def owned_session(monkeypatch: pytest.MonkeyPatch) -> Iterator[Session]:
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        subject = f"browser-{uuid4()}"
        monkeypatch.setattr(settings, "demo_owner_subject", subject)
        monkeypatch.setattr(settings, "router_url", None)
        seed_demo_repositories(session, owner_subject=subject, repositories=[])
        seed_demo_agents(session)
        app.dependency_overrides[get_db_session] = lambda: session
        try:
            yield session
        finally:
            app.dependency_overrides.pop(get_db_session, None)
            session.close()
            transaction.rollback()


def work(session: Session, model: ScriptedModel | None = None, fetch: Fetch = http_fetch) -> None:
    worker = RunWorker(
        sessionmaker(
            bind=session.connection(),
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        ),
        model=model,
        owner_id=get_active_owner_id(session, settings.demo_owner_subject),
        verifier=scripted_verifier(lambda diff: "min(cap" in diff),
        fetch=fetch,
    )
    assert worker.run_once()
    session.expire_all()


@pytest.mark.parametrize("mobile", [False, True])
def test_repair_from_objective_to_decision(
    mobile: bool, owned_session: Session, tmp_path: Path
) -> None:
    answers = repair_answers(WRONG_FIX, RIGHT_FIX)
    markup = '<img src=x onerror="window.injected=true">'
    answers["ReviewAnswer"] = [
        {"verdict": "concern", "summary": f"Unusual text {markup}", "residual_risk": "None known."}
    ]
    with browser_page(app, mobile=mobile) as page:
        page.goto(f"{ORIGIN}/dashboard/")
        expect(page.locator("#registry")).to_contain_text("Patch Author")
        page.get_by_role("button", name="Demos").click()
        page.get_by_label("Repair code").check()
        page.locator("#repair-case").select_option("backoff")
        assert "cap" in page.locator("#objective").input_value()
        page.locator("#submit").click()
        expect(page.locator("#status")).to_have_text("Queued")
        work(owned_session, ScriptedModel(answers))
        page.locator("#refresh").click()
        expect(page.locator("#status")).to_have_text("Needs your decision")
        expect(page.locator("#tasks")).to_contain_text("Why: covers python.repair")
        expect(page.locator("#outcome")).to_contain_text("attempt 2")
        expect(page.locator("#outcome")).to_contain_text("Patch by Patch Author AI model")
        expect(page.locator("#outcome")).to_contain_text("Before the patch: checks fail")
        expect(page.locator("#outcome")).to_contain_text("After the patch: checks pass")
        expect(page.locator("#calls")).to_contain_text("Model: test/scripted")
        # Text written by a model is shown literally and never becomes markup.
        expect(page.locator("#outcome")).to_contain_text(markup)
        assert page.evaluate("window.injected === undefined")
        page.screenshot(path=str(tmp_path / "repair.png"), full_page=True)
        page.locator("#comment").fill("Checked the diff and the tests.")
        # Nothing is preselected: a decision needs a deliberate choice.
        page.locator("#decide").click()
        expect(page.locator("#status")).to_have_text("Needs your decision")
        page.get_by_role("radio", name="Approve").check()
        page.locator("#decide").click()
        expect(page.locator("#status")).to_have_text("Approved")
        expect(page.locator("#saved-review")).to_contain_text("Checked the diff")
        expect(page.locator("#review")).to_be_hidden()

        page.get_by_role("button", name="Demos").click()
        page.locator("#submit").click()
        expect(page.locator("#status")).to_have_text("Queued")
        page.on("dialog", lambda dialog: dialog.accept())
        page.locator("#cancel").click()
        expect(page.locator("#status")).to_have_text("Cancelled")


@pytest.mark.parametrize("mobile", [False, True])
def test_risk_investigation_with_failure_and_follow_up(
    mobile: bool, owned_session: Session
) -> None:
    with browser_page(app, mobile=mobile) as page:
        page.goto(f"{ORIGIN}/dashboard/")
        page.get_by_role("button", name="Demos").click()
        page.get_by_label("Investigate risk").check()
        expect(page.locator("#risk-signal")).to_contain_text("fictional North region")
        page.locator("#simulate").select_option("risk.incident")
        page.locator("#submit").click()
        expect(page.locator("#status")).to_have_text("Queued")
        work(owned_session)
        page.locator("#refresh").click()
        expect(page.locator("#status")).to_have_text("Needs your decision")
        expect(page.locator("#tasks")).to_contain_text("failed and was replaced")
        expect(page.locator("#graph")).to_contain_text("↻")
        expect(page.locator("#facts")).to_contain_text("low")
        expect(page.locator("#outcome")).to_contain_text("Contradictions")
        expect(page.locator("#run")).not_to_contain_text("wider outage")
        page.get_by_label("Investigate further").check()
        page.locator("#comment").fill("Explain the late deliveries.")
        page.locator("#decide").click()
        page.locator("#follow-up").click()
        expect(page.locator("#kind")).to_contain_text("follow-up run")
        expect(page.locator("#status")).to_have_text("Queued")


@pytest.mark.parametrize("mobile", [False, True])
def test_public_showcase_replays_fictional_cases(mobile: bool) -> None:
    with browser_page(public_app, mobile=mobile) as page:
        page.goto(f"{ORIGIN}/risk-demo/")
        expect(page.locator("#signal")).to_contain_text("overnight batch failures")
        expect(page.locator("#agents")).to_contain_text("Incident Analyst")
        expect(page.locator("#findings")).not_to_contain_text("wider outage")
        page.locator("#cases button").nth(2).click()
        expect(page.locator("#agents")).to_contain_text("Third-Party Analyst")
        expect(page.locator("#boundary")).to_contain_text("human review")


def test_missing_setup_and_server_errors_are_explained(owned_session: Session) -> None:
    with browser_page(app, mobile=False) as page:
        page.route(
            "**/api/v1/repositories",
            lambda route: route.fulfill(status=200, content_type="application/json", body="[]"),
        )
        page.goto(f"{ORIGIN}/dashboard/")
        page.get_by_role("button", name="Demos").click()
        expect(page.locator("#repair-hint")).to_contain_text("No repository is enrolled")
        expect(page.locator("#submit")).to_be_disabled()
        page.route(
            "**/api/v1/runs?*",
            lambda route: route.fulfill(status=503, content_type="text/plain", body="Unavailable"),
        )
        page.locator("#refresh").click()
        expect(page.locator("#message")).to_contain_text("unreadable response (503)")


@pytest.mark.parametrize("mobile", [False, True])
def test_question_shows_the_team_and_the_answer(mobile: bool, owned_session: Session) -> None:
    files = {"shop/cart.py": "def cart_total(items):\n    return sum(items[1:])\n"}
    with browser_page(app, mobile=mobile) as page:
        page.goto(f"{ORIGIN}/dashboard/")
        page.locator("#repo-url").fill("https://github.com/someone/shop")
        page.locator("#question").fill("Why is cart_total wrong for a list of items?")
        page.locator("#submit").click()
        expect(page.locator("#status")).to_have_text("Queued")
        work(owned_session, fetch=repository_fetch(files))
        page.locator("#refresh").click()
        expect(page.locator("#status")).to_have_text("Needs your decision")
        expect(page.locator("#tasks")).to_contain_text("Keyword Searcher")
        expect(page.locator("#outcome")).to_contain_text("Code the answer relies on")
        link = page.locator("#outcome .files a")
        expect(link).to_have_text("shop/cart.py")
        expect(link).to_have_attribute(
            "href", f"https://github.com/someone/shop/blob/{'a' * 40}/shop/cart.py"
        )
        expect(page.locator("#usage")).to_contain_text("/50")
        expect(page.locator("#trace")).to_contain_text("ready for a human decision")

        # A rejected answer says so, and the same question can be asked again.
        page.get_by_label("Reject").check()
        page.locator("#comment").fill("Wrong file.")
        page.locator("#decide").click()
        expect(page.locator("#status")).to_have_text("Rejected")
        page.locator("#again").click()
        assert "cart_total" in page.locator("#question").input_value()
        assert page.locator("#repo-url").input_value() == "https://github.com/someone/shop"
        expect(page.locator("#runs")).to_contain_text("Closed")


@pytest.mark.parametrize("mobile", [False, True])
def test_a_person_creates_an_agent_and_sees_it_in_the_graph(
    mobile: bool, owned_session: Session, tmp_path: Path
) -> None:
    markup = "<b>Slow</b> Finder"
    files = {"shop/cart.py": "def cart_total(items):\n    return sum(items[1:])\n"}
    script = {**answers("concern", "pass"), "OwnReport": report("Nothing is slow.")}
    with browser_page(app, mobile=mobile) as page:
        page.on("dialog", lambda dialog: dialog.accept())
        page.goto(f"{ORIGIN}/dashboard/")
        expect(page.locator("#own-fields")).to_be_hidden()
        page.get_by_role("button", name="Agents").click()
        page.locator("#own-form-title").click()
        page.locator("#own-name").fill("Slow Finder")
        page.locator("#own-description").fill("Looks for slow code")
        page.locator("#own-instructions").fill("Look for loops inside loops and name the lines.")
        page.locator("#own-save").click()
        expect(page.locator("#own-list")).to_contain_text("Slow Finder")
        page.get_by_role("button", name="Change Slow Finder").click()
        page.locator("#own-name").fill(markup)
        page.locator("#own-save").click()
        # A name is always shown as text.
        expect(page.locator("#own-list strong")).to_have_text(markup)
        expect(page.locator("#registry")).not_to_contain_text("Finder Slow")

        page.get_by_role("button", name="Ask", exact=True).click()
        page.locator("#own-choice input").check()
        page.locator("#repo-url").fill("https://github.com/someone/shop")
        page.locator("#question").fill("Why is cart_total wrong for a list of items?")
        page.locator("#submit").click()
        expect(page.locator("#status")).to_have_text("Queued")
        work(owned_session, ScriptedModel(script), fetch=repository_fetch(files))
        page.locator("#refresh").click()
        expect(page.locator("#status")).to_have_text("Needs your decision")
        graph = page.locator("#graph")
        titles = ["Map the repository", "Find the relevant code", markup, "Explain again"]
        for title in titles:
            expect(graph).to_contain_text(title)
        # The dispute added two tasks to the plan, drawn with a dashed outline.
        expect(graph.locator(".added")).to_have_count(2)
        page.screenshot(path=str(tmp_path / "graph.png"), full_page=True)
        graph.locator("a").first.click()
        expect(page.locator(".card:target")).to_contain_text("Map the repository")

        page.get_by_role("button", name="Agents").click()
        page.get_by_role("button", name="Remove").click()
        expect(page.locator("#own-list")).to_contain_text("None yet")
        expect(page.locator("#own-fields")).to_be_hidden()
