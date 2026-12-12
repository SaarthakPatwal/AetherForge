from uuid import uuid4

import pytest
from aetherforge_core.domain.review_decision import ReviewDecision, ReviewOutcome


def test_review_decision_accepts_approval_without_comment() -> None:
    decision = ReviewDecision(
        id=uuid4(),
        run_id=uuid4(),
        outcome=ReviewOutcome.APPROVE,
    )

    assert decision.outcome is ReviewOutcome.APPROVE


@pytest.mark.parametrize(
    "outcome",
    [ReviewOutcome.REJECT, ReviewOutcome.INVESTIGATE],
)
def test_review_decision_accepts_explained_non_approval(
    outcome: ReviewOutcome,
) -> None:
    decision = ReviewDecision(
        id=uuid4(),
        run_id=uuid4(),
        outcome=outcome,
        comment="The patch needs additional evidence.",
    )

    assert decision.comment == "The patch needs additional evidence."


@pytest.mark.parametrize(
    ("outcome", "comment"),
    [
        (ReviewOutcome.REJECT, None),
        (ReviewOutcome.REJECT, " "),
        (ReviewOutcome.INVESTIGATE, None),
        (ReviewOutcome.INVESTIGATE, " "),
    ],
)
def test_review_decision_requires_comment_for_non_approval(
    outcome: ReviewOutcome,
    comment: str | None,
) -> None:
    with pytest.raises(ValueError, match="A comment is required"):
        ReviewDecision(
            id=uuid4(),
            run_id=uuid4(),
            outcome=outcome,
            comment=comment,
        )
