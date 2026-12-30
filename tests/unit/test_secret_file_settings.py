"""Mounted secret files override local environment values without exposing contents."""

from pathlib import Path

import pytest
from aetherforge_api.settings import Settings


def test_mounted_secret_files(tmp_path: Path) -> None:
    db_file = tmp_path / "db-secret"
    model_file = tmp_path / "model-secret"
    db_file.write_text("mounted-db-password\n")
    model_file.write_text("mounted-api-key\n")
    config = Settings.model_validate(
        {
            "postgres_db": "test",
            "postgres_user": "test",
            "postgres_password": "older-value",
            "postgres_password_file": db_file,
            "openai_api_key_file": model_file,
        }
    )
    assert config.postgres_password.get_secret_value() == "mounted-db-password"
    assert config.openai_api_key is not None
    assert config.openai_api_key.get_secret_value() == "mounted-api-key"
    assert "mounted-api-key" not in repr(config)
    assert "mounted-db-password" not in repr(config)


def test_missing_postgres_secret_fails(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        Settings.model_validate(
            {
                "postgres_db": "test",
                "postgres_user": "test",
                "postgres_password_file": tmp_path / "missing",
            }
        )
