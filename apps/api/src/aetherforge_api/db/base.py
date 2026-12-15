"""Shared SQLAlchemy declarative base for API persistence models."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for mapped database records."""
