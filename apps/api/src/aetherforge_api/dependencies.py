"""FastAPI dependencies shared by the API routes."""

from collections.abc import Generator

from sqlalchemy.orm import Session

from aetherforge_api.database import SessionLocal


def get_db_session() -> Generator[Session]:
    """Yield a database session and close it after the request."""
    with SessionLocal() as session:
        yield session
