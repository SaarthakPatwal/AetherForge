from datetime import UTC, datetime
from uuid import uuid4

import pytest
from aetherforge_core.domain.run_event import RunEvent


def test_run_event_accepts_valid_values() -> None:
    event = RunEvent(
        id=uuid4(),
        run_id=uuid4(),
        sequence=1,
        event_type="run.started",
        occurred_at=datetime.now(UTC),
        summary="The run started.",
    )

    assert event.sequence == 1


@pytest.mark.parametrize(
    ("sequence", "event_type", "occurred_at", "summary"),
    [
        (0, "run.started", datetime.now(UTC), "Started."),
        (1, " ", datetime.now(UTC), "Started."),
        (1, "run.started", datetime.now(UTC), " "),
        (1, "run.started", datetime.now(), "Started."),
    ],
)
def test_run_event_rejects_invalid_values(
    sequence: int,
    event_type: str,
    occurred_at: datetime,
    summary: str,
) -> None:
    with pytest.raises(ValueError):
        RunEvent(
            id=uuid4(),
            run_id=uuid4(),
            sequence=sequence,
            event_type=event_type,
            occurred_at=occurred_at,
            summary=summary,
        )
