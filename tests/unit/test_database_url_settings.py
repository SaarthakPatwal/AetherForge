"""A hosted database URL can replace the local split PostgreSQL settings."""

from aetherforge_api.settings import Settings


def test_full_database_url_is_kept_private() -> None:
    url = "postgresql://demo:private-password@db.example.invalid/neondb?sslmode=require"
    config = Settings.model_validate({"DATABASE_URL": url})

    assert config.database_url is not None
    assert config.database_url.get_secret_value() == url
    assert "private-password" not in repr(config)
