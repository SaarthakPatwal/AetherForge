"""Owner-scoped task inspection routes for repair runs."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.accounts import current_subject
from aetherforge_api.dependencies import get_db_session
from aetherforge_api.models import TaskAssignmentRecord, TaskDependencyRecord
from aetherforge_api.run_store import get_active_owner_id
from aetherforge_api.schemas.errors import ErrorResponse
from aetherforge_api.schemas.task import TaskAssignmentResponse, TaskResponse
from aetherforge_api.task_store import list_run_tasks

router = APIRouter(prefix="/runs", tags=["tasks"])


@router.get(
    "/{run_id}/tasks",
    response_model=list[TaskResponse],
    responses={404: {"model": ErrorResponse}},
)
def read_run_tasks(
    run_id: UUID,
    session: Annotated[Session, Depends(get_db_session)],
) -> list[TaskResponse]:
    """List tasks and their dependency/assignment metadata for an owned run."""
    owner_id = get_active_owner_id(session, current_subject())
    tasks = (
        list_run_tasks(session, owner_id=owner_id, run_id=run_id) if owner_id is not None else None
    )
    if tasks is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    if not tasks:
        return []

    task_ids = [task.id for task in tasks]
    assignments = session.scalars(
        select(TaskAssignmentRecord)
        .where(
            TaskAssignmentRecord.run_id == run_id,
            TaskAssignmentRecord.task_id.in_(task_ids),
        )
        .order_by(TaskAssignmentRecord.assigned_at, TaskAssignmentRecord.id)
    ).all()
    dependencies = session.scalars(
        select(TaskDependencyRecord)
        .where(
            TaskDependencyRecord.run_id == run_id,
            TaskDependencyRecord.task_id.in_(task_ids),
        )
        .order_by(TaskDependencyRecord.task_id, TaskDependencyRecord.depends_on_task_id)
    ).all()

    assignments_by_task: dict[UUID, list[TaskAssignmentResponse]] = {}
    for assignment in assignments:
        assignments_by_task.setdefault(assignment.task_id, []).append(
            TaskAssignmentResponse.model_validate(assignment)
        )
    dependencies_by_task: dict[UUID, list[UUID]] = {}
    for dependency in dependencies:
        dependencies_by_task.setdefault(dependency.task_id, []).append(
            dependency.depends_on_task_id
        )

    return [
        TaskResponse(
            id=task.id,
            title=task.title,
            description=task.description,
            required_capabilities=tuple(task.required_capabilities),
            status=task.status,
            optional=task.optional,
            attempt_count=task.attempt_count,
            dependencies=tuple(dependencies_by_task.get(task.id, [])),
            assignments=tuple(assignments_by_task.get(task.id, [])),
            created_at=task.created_at,
            updated_at=task.updated_at,
        )
        for task in tasks
    ]
