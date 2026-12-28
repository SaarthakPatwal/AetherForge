"""SQLAlchemy engine and session setup."""

from sqlalchemy import URL, create_engine, make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from aetherforge_api.settings import settings

if settings.database_url is None:
    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.postgres_db,
    )
else:
    supplied_url = make_url(settings.database_url.get_secret_value())
    if supplied_url.get_backend_name() != "postgresql":
        raise ValueError("DATABASE_URL must use PostgreSQL.")
    database_url = supplied_url.set(drivername="postgresql+psycopg")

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
