"""SQLAlchemy engine and session setup."""

from sqlalchemy import URL, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from aetherforge_api.settings import settings

database_url = URL.create(
    drivername="postgresql+psycopg",
    username=settings.postgres_user,
    password=settings.postgres_password.get_secret_value(),
    host=settings.postgres_host,
    port=settings.postgres_port,
    database=settings.postgres_db,
)

engine = (
    create_engine(
        database_url,
        poolclass=NullPool,
        connect_args={"prepare_threshold": None},
    )
    if settings.database_pool_mode == "serverless"
    else create_engine(database_url, pool_pre_ping=True)
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)
