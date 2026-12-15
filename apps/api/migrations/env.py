"""Alembic environment configuration for AetherForge's API database."""

import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context

repository_root = Path(__file__).resolve().parents[3]
api_source = repository_root / "apps" / "api" / "src"
sys.path.insert(0, str(api_source))

from aetherforge_api.database import engine  # noqa: E402
from aetherforge_api.models import AgentCardRecord  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = AgentCardRecord.metadata


def run_migrations_offline() -> None:
    """Configure Alembic to generate SQL without opening a connection."""
    context.configure(
        url=engine.url.render_as_string(hide_password=False),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations using the API's configured SQLAlchemy engine."""
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
