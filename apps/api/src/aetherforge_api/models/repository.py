"""SQLAlchemy model for an allowlisted repository registration."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class RepositoryRecord(Base):
    """Safe repository metadata; no URL, local path, or credential is stored."""

    __tablename__ = "repositories"
    __table_args__ = (
        UniqueConstraint("id", "owner_id", name="uq_repositories_id_owner"),
        UniqueConstraint(
            "owner_id",
            "source_type",
            "provider_repo_id",
            name="uq_repositories_owner_source_provider_id",
        ),
        CheckConstraint(
            "source_type IN ('github', 'bundled')", name="ck_repositories_source_github"
        ),
        CheckConstraint(
            "provider_repo_id ~ '^[0-9]+$'",
            name="ck_repositories_provider_id_numeric",
        ),
        CheckConstraint("length(trim(display_name)) > 0", name="ck_repositories_name_nonblank"),
        CheckConstraint("length(trim(default_ref)) > 0", name="ck_repositories_ref_nonblank"),
        CheckConstraint("status IN ('active', 'inactive')", name="ck_repositories_status_valid"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_type: Mapped[str] = mapped_column(String(16), nullable=False, default="github")
    provider_repo_id: Mapped[str] = mapped_column(String(32), nullable=False)
    default_ref: Mapped[str] = mapped_column(String(255), nullable=False, default="main")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
