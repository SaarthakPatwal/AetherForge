"""Read-only routes for the controlled local demo repository catalog."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from aetherforge_api.dependencies import get_db_session
from aetherforge_api.repository_catalog import get_active_repository, list_active_repositories
from aetherforge_api.schemas.errors import ErrorResponse
from aetherforge_api.schemas.repository import RepositoryResponse
from aetherforge_api.settings import settings

router = APIRouter(prefix="/repositories", tags=["repositories"])


@router.get("", response_model=list[RepositoryResponse])
def read_repositories(
    session: Annotated[Session, Depends(get_db_session)],
) -> list[RepositoryResponse]:
    """List active repositories registered for the configured local demo identity."""
    repositories = list_active_repositories(
        session,
        owner_subject=settings.demo_owner_subject,
    )
    return [RepositoryResponse.model_validate(repository) for repository in repositories]


@router.get(
    "/{repository_id}",
    response_model=RepositoryResponse,
    responses={404: {"model": ErrorResponse}},
)
def read_repository(
    repository_id: UUID,
    session: Annotated[Session, Depends(get_db_session)],
) -> RepositoryResponse:
    """Return safe active repository metadata by opaque AetherForge UUID."""
    repository = get_active_repository(
        session,
        repository_id,
        owner_subject=settings.demo_owner_subject,
    )
    if repository is None:
        raise HTTPException(status_code=404, detail="Repository not found.")
    return RepositoryResponse.model_validate(repository)
