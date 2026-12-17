"""Shared fixtures for PostgreSQL-backed API integration tests."""

from collections.abc import Iterator

import pytest
from aetherforge_api.database import engine
from aetherforge_api.dependencies import get_db_session
from aetherforge_api.main import app
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


@pytest.fixture
def db_session() -> Iterator[Session]:
    """Provide a database session whose changes roll back after each test."""
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


@pytest.fixture
def api_client(db_session: Session) -> Iterator[TestClient]:
    """Create an API test client using the current rollback-only session."""
    app.dependency_overrides[get_db_session] = lambda: db_session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db_session, None)
