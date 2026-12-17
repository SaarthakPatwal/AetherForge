"""Consistent public API error response schema."""

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Safe error details returned to API clients."""

    code: str
    message: str
