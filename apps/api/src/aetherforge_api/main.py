"""FastAPI application entry point."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from aetherforge_api.api.routes.agents import router as agents_router
from aetherforge_api.api.routes.automated_reviews import router as automated_reviews_router
from aetherforge_api.api.routes.cancellation import router as cancellation_router
from aetherforge_api.api.routes.event_stream import router as event_stream_router
from aetherforge_api.api.routes.evidence import router as evidence_router
from aetherforge_api.api.routes.health import router as health_router
from aetherforge_api.api.routes.patch_proposals import router as patch_proposals_router
from aetherforge_api.api.routes.repositories import router as repositories_router
from aetherforge_api.api.routes.review import router as review_router
from aetherforge_api.api.routes.runs import router as runs_router
from aetherforge_api.api.routes.swarm import router as swarm_router
from aetherforge_api.api.routes.tasks import router as tasks_router
from aetherforge_api.api.routes.test_executions import router as tests_router

app = FastAPI(title="AetherForge API", version="0.2.0")
app.mount(
    "/dashboard",
    StaticFiles(directory=Path(__file__).parent / "dashboard", html=True),
    name="dashboard",
)
app.include_router(agents_router, prefix="/api/v1")
app.include_router(automated_reviews_router, prefix="/api/v1")
app.include_router(evidence_router, prefix="/api/v1")
app.include_router(event_stream_router, prefix="/api/v1")
app.include_router(repositories_router, prefix="/api/v1")
app.include_router(runs_router, prefix="/api/v1")
app.include_router(tasks_router, prefix="/api/v1")
app.include_router(tests_router, prefix="/api/v1")
app.include_router(health_router)
app.include_router(patch_proposals_router, prefix="/api/v1")
app.include_router(review_router, prefix="/api/v1")
app.include_router(swarm_router, prefix="/api/v1")
app.include_router(cancellation_router, prefix="/api/v1")


@app.get("/", include_in_schema=False)
def index() -> RedirectResponse:
    """Open the workspace directly."""
    return RedirectResponse("/dashboard/", status_code=307)


@app.exception_handler(HTTPException)
async def handle_http_exception(
    request: Request,
    exception: HTTPException,
) -> JSONResponse:
    """Return HTTP errors in the documented public error shape."""
    del request
    codes = {404: "not_found", 503: "service_unavailable"}
    code = codes.get(exception.status_code, "http_error")
    message = exception.detail
    return JSONResponse(
        status_code=exception.status_code,
        content={"code": code, "message": message},
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_exception(
    request: Request,
    exception: RequestValidationError,
) -> JSONResponse:
    """Return input validation errors without exposing internal details."""
    del request, exception
    return JSONResponse(
        status_code=422,
        content={
            "code": "validation_error",
            "message": "Request validation failed.",
        },
    )
