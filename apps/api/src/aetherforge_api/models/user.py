"""SQLAlchemy model for a repository owner identity."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class UserRecord(Base):
    """User identity used to scope repository ownership."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("provider_subject", name="uq_users_provider_subject"),
        CheckConstraint("length(trim(provider_subject)) > 0", name="ck_users_subject_nonblank"),
        CheckConstraint("status IN ('active', 'suspended')", name="ck_users_status_valid"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    provider_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    # Null for the single configured owner, who never signs in with a password.
    password_hash: Mapped[str | None] = mapped_column(String(200))
    failed_logins: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
