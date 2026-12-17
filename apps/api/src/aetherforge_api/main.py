"""FastAPI application entry point."""

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from aetherforge_api.api.routes.agents import router as agents_router

app = FastAPI(title="AetherForge API", version="0.1.0")
app.include_router(agents_router, prefix="/api/v1")


@app.exception_handler(HTTPException)
async def handle_http_exception(
    request: Request,
    exception: HTTPException,
) -> JSONResponse:
    """Return HTTP errors in the documented public error shape."""
    del request
    code = "not_found" if exception.status_code == 404 else "http_error"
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
