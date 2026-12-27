"""Read-only public showcase for bundled fictional investigations."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from aetherforge_api.api.routes.risk_demo import router as risk_demo_router

app = FastAPI(
    title="AetherForge synthetic risk demo",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.mount(
    "/risk-demo",
    StaticFiles(directory=Path(__file__).parent / "risk_dashboard", html=True),
    name="risk-demo",
)
app.include_router(risk_demo_router, prefix="/api/v1")


@app.get("/", include_in_schema=False)
def index() -> RedirectResponse:
    """Take visitors directly to the interactive fictional investigation."""
    return RedirectResponse("/risk-demo/", status_code=307)


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    """Report only that the standalone HTTP process is responding."""
    return {"status": "ok"}
