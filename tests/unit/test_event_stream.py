"""SSE encoding and reconnect cursor boundary checks."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from aetherforge_api.api.routes.event_stream import event_frame, stream_cursor
from aetherforge_api.schemas.run import RunEventResponse
from fastapi import HTTPException


def test_frame_keeps_untrusted_summary_inside_json() -> None:
    event = RunEventResponse(
        id=uuid4(),
        run_id=uuid4(),
        sequence=7,
        event_type="run.started",
        summary="message\nevent: injected\nid: 100",
        occurred_at=datetime.now(UTC),
    )
    frame = event_frame(event)
    assert frame.startswith("id: 7\nevent: run-event\ndata: {")
    assert frame.count("\nevent:") == 1
    assert frame.count("\nid:") == 0
    assert "\\nevent: injected" in frame


@pytest.mark.parametrize("cursor,header,expected", [(0, None, 0), (4, "7", 7), (9, "7", 9)])
def test_reconnect_cursor(cursor: int, header: str | None, expected: int) -> None:
    assert stream_cursor(cursor, header) == expected


@pytest.mark.parametrize("header", ["-1", "x", "1\nevent: injected", "１", str(2**63)])
def test_reject_malformed_last_event_id(header: str) -> None:
    with pytest.raises(HTTPException) as caught:
        stream_cursor(0, header)
    assert caught.value.status_code == 422
