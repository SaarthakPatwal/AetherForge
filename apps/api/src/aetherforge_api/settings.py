"""Application settings loaded from environment variables."""

from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _empty_allowlist() -> list[AllowedGitHubRepository]:
    """Create the default empty demo repository allowlist."""
    return []


class AllowedGitHubRepository(BaseModel):
    """Administrator-approved public GitHub repository metadata."""

    model_config = ConfigDict(extra="forbid")

    provider_repo_id: str = Field(pattern=r"^[0-9]+$", min_length=1, max_length=32)
    display_name: str = Field(min_length=1, max_length=200)
    default_ref: str = Field(default="main", min_length=1, max_length=255)

    @field_validator("display_name", "default_ref")
    @classmethod
    def reject_blank_values(cls, value: str) -> str:
        """Reject whitespace-only metadata values."""
        if not value.strip():
            raise ValueError("Value must not be blank.")
        return value


class Settings(BaseSettings):
    """Configuration for connecting to local PostgreSQL."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: SecretStr | None = Field(
        default=None, repr=False, validation_alias="DATABASE_URL"
    )
    postgres_db: str = ""
    model_provider: Literal["none", "ollama", "openai", "openrouter"] = Field(
        default="none", validation_alias="AETHERFORGE_MODEL_PROVIDER"
    )
    model_name: str = Field(default="", validation_alias="AETHERFORGE_MODEL_NAME")
    ollama_url: str = Field(
        default="http://127.0.0.1:11434/v1", validation_alias="AETHERFORGE_OLLAMA_URL"
    )
    # Repository source, diffs, and test logs stay on this machine unless this is set.
    allow_source_egress: bool = Field(
        default=False, validation_alias="AETHERFORGE_ALLOW_SOURCE_EGRESS"
    )
    router_url: str | None = Field(default=None, validation_alias="AETHERFORGE_ROUTER_URL")
    openai_api_key: SecretStr | None = Field(default=None, repr=False)
    openai_api_key_file: Path | None = Field(default=None, repr=False)
    openrouter_api_key: SecretStr | None = Field(default=None, repr=False)
    fixed_runner_url: str | None = Field(
        default=None, validation_alias="AETHERFORGE_FIXED_RUNNER_URL"
    )
    postgres_user: str = ""
    postgres_password: SecretStr = Field(default=SecretStr(""), repr=False)
    postgres_password_file: Path | None = Field(default=None, repr=False)
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    database_pool_mode: Literal["default", "serverless"] = Field(
        default="default", validation_alias="AETHERFORGE_DATABASE_POOL_MODE"
    )
    demo_owner_subject: str = Field(
        default="local-demo",
        validation_alias="AETHERFORGE_DEMO_OWNER_SUBJECT",
    )
    allowed_github_repositories: list[AllowedGitHubRepository] = Field(
        default_factory=_empty_allowlist,
        validation_alias="AETHERFORGE_ALLOWED_GITHUB_REPOSITORIES",
    )

    @model_validator(mode="after")
    def load_secret_files(self) -> Self:
        """Read deployment secrets from mounted files without logging their values."""
        try:
            if self.postgres_password_file is not None:
                self.postgres_password = SecretStr(
                    self.postgres_password_file.read_text(encoding="utf-8").strip()
                )
            if self.openai_api_key_file is not None:
                self.openai_api_key = SecretStr(
                    self.openai_api_key_file.read_text(encoding="utf-8").strip()
                )
        except OSError:
            raise ValueError("Configured secret file could not be read.") from None
        if self.database_url is None and not (
            self.postgres_db and self.postgres_user and self.postgres_password.get_secret_value()
        ):
            raise ValueError(
                "DATABASE_URL or PostgreSQL database, user, and password are required."
            )
        return self

    @model_validator(mode="after")
    def ensure_unique_allowlisted_repository_ids(self) -> Self:
        """Prevent ambiguous entries in the administrator allowlist."""
        repository_ids = [repo.provider_repo_id for repo in self.allowed_github_repositories]
        if len(repository_ids) != len(set(repository_ids)):
            raise ValueError("Allowlisted GitHub repository IDs must be unique.")
        return self


settings = Settings()  # pyright: ignore[reportCallIssue]  # Values load from environment.
