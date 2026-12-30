"""Resumable, owner-scoped server-sent run events."""

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from aetherforge_api.accounts import current_subject
from aetherforge_api.database import SessionLocal
from aetherforge_api.event_history import read_event_page
from aetherforge_api.run_store import get_active_owner_id
from aetherforge_api.schemas.run import RunEventResponse

router = APIRouter(prefix="/runs", tags=["events"])
MAX_SEQUENCE = 2**63 - 1


def event_frame(event: RunEventResponse) -> str:
    """Encode a validated event without allowing summaries to inject SSE fields."""
    return f"id: {event.sequence}\nevent: run-event\ndata: {event.model_dump_json()}\n\n"


def stream_cursor(after_sequence: int, last_event_id: str | None) -> int:
    """Use the browser reconnect cursor when supplied; reject malformed IDs."""
    if last_event_id is None:
        return after_sequence
    if (
        not last_event_id.isascii()
        or not last_event_id.isdecimal()
        or len(last_event_id) > 19
        or int(last_event_id) > MAX_SEQUENCE
    ):
        raise HTTPException(status_code=422, detail="Invalid Last-Event-ID.")
    return max(after_sequence, int(last_event_id))


@router.get("/{run_id}/stream")
async def stream_run_events(
    run_id: UUID,
    request: Request,
    after_sequence: Annotated[int, Query(ge=0, le=MAX_SEQUENCE)] = 0,
) -> StreamingResponse:
    """Stream ordered events; each poll opens a short database session."""
    cursor = stream_cursor(after_sequence, request.headers.get("last-event-id"))
    subject = current_subject()

    def read_page() -> list[RunEventResponse] | None:
        with SessionLocal() as session:
            owner_id = get_active_owner_id(session, subject)
            if owner_id is None:
                return None
            page = read_event_page(
                session, owner_id=owner_id, run_id=run_id, after_sequence=cursor, limit=100
            )
            return None if page is None else [RunEventResponse.model_validate(row) for row in page]

    # In a thread, so a slow database does not hold up everybody else's requests.
    if await run_in_threadpool(read_page) is None:
        raise HTTPException(status_code=404, detail="Run not found.")

    async def generate() -> AsyncIterator[str]:
        nonlocal cursor
        yield "retry: 3000\n\n"
        while not await request.is_disconnected():
            events = await run_in_threadpool(read_page)
            if events is None:
                break
            for event in events:
                yield event_frame(event)
                cursor = event.sequence
            if len(events) == 100:
                continue
            yield ": keepalive\n\n"
            await asyncio.sleep(2)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
