"""Unit tests for human review decision validation."""

import pytest
from aetherforge_api.schemas.review_decision import ReviewDecisionCreateRequest
from pydantic import ValidationError


def test_review_request_accepts_supported_decision_and_normalizes_comment() -> None:
    request = ReviewDecisionCreateRequest(
        decision="approve",
        comment="  The evidence supports this proposal.  ",
    )

    assert request.decision == "approve"
    assert request.comment == "The evidence supports this proposal."


@pytest.mark.parametrize("decision", ["merge", "defer", "APPROVE"])
def test_review_request_rejects_unsupported_decisions(decision: str) -> None:
    with pytest.raises(ValidationError):
        ReviewDecisionCreateRequest(decision=decision, comment="Reviewed.")  # type: ignore[arg-type]


def test_review_request_rejects_blank_comment() -> None:
    with pytest.raises(ValidationError):
        ReviewDecisionCreateRequest(decision="investigate", comment="  ")


def test_review_request_rejects_comment_over_limit() -> None:
    with pytest.raises(ValidationError):
        ReviewDecisionCreateRequest(decision="reject", comment="x" * 2001)
