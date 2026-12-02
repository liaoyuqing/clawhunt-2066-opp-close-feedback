"""Unit tests of the request model rules (no database, no HTTP)."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas import CloseRequest


def test_deal_without_lost_reason_is_accepted() -> None:
    """A deal close does not carry a lost reason."""
    model = CloseRequest.model_validate({"outcome": "deal", "deal_cents": 100})
    assert model.lost_reason is None


def test_deal_with_lost_reason_is_rejected() -> None:
    """A lost reason on a deal is a contradiction and is rejected."""
    with pytest.raises(ValidationError):
        CloseRequest.model_validate({"outcome": "deal", "lost_reason": "价格不合适"})


def test_no_deal_requires_lost_reason() -> None:
    """no_deal must name a reason."""
    with pytest.raises(ValidationError):
        CloseRequest.model_validate({"outcome": "no_deal"})


def test_no_deal_accepts_every_dictionary_value() -> None:
    """All five dictionary values are legal."""
    for reason in ("需求变化", "价格不合适", "能力不匹配", "时机不对", "其他"):
        model = CloseRequest.model_validate({"outcome": "no_deal", "lost_reason": reason})
        assert model.lost_reason == reason


def test_no_deal_rejects_reason_outside_dictionary() -> None:
    """A free text reason is refused."""
    with pytest.raises(ValidationError):
        CloseRequest.model_validate({"outcome": "no_deal", "lost_reason": "客户临时改变主意"})


def test_unknown_outcome_is_rejected() -> None:
    """Only deal and no_deal exist."""
    with pytest.raises(ValidationError):
        CloseRequest.model_validate({"outcome": "won"})


def test_unknown_field_is_rejected() -> None:
    """The body does not accept fields the ticket does not define."""
    with pytest.raises(ValidationError):
        CloseRequest.model_validate({"outcome": "deal", "deal_amount": 100})


@pytest.mark.parametrize("value", [12.5, -1, "1200", True])
def test_bad_deal_cents_are_rejected(value) -> None:
    """Fractional, negative, textual and boolean amounts break the integer rule."""
    with pytest.raises(ValidationError):
        CloseRequest.model_validate({"outcome": "deal", "deal_cents": value})


@pytest.mark.parametrize("value", [0, 1, 125000])
def test_good_deal_cents_are_accepted(value: int) -> None:
    """Zero and positive integers are legal amounts in cents."""
    model = CloseRequest.model_validate({"outcome": "deal", "deal_cents": value})
    assert model.deal_cents == value


def test_missing_deal_cents_stays_none() -> None:
    """The service never estimates an amount that the employee left out."""
    model = CloseRequest.model_validate({"outcome": "deal"})
    assert model.deal_cents is None


@pytest.mark.parametrize("field", ["feedback_a", "feedback_b"])
@pytest.mark.parametrize("value", [0, 6, -1, 3.5, "4", True])
def test_bad_satisfaction_scores_are_rejected(field: str, value) -> None:
    """A score outside the integer 1 to 5 scale is refused."""
    with pytest.raises(ValidationError):
        CloseRequest.model_validate({"outcome": "deal", field: value})


@pytest.mark.parametrize("field", ["feedback_a", "feedback_b"])
@pytest.mark.parametrize("value", [1, 2, 3, 4, 5])
def test_satisfaction_boundaries_are_accepted(field: str, value: int) -> None:
    """One and five are the inclusive boundaries of the scale."""
    model = CloseRequest.model_validate({"outcome": "deal", field: value})
    assert getattr(model, field) == value


@pytest.mark.parametrize("field", ["feedback_a", "feedback_b"])
def test_satisfaction_stays_optional(field: str) -> None:
    """The scores may be left empty."""
    model = CloseRequest.model_validate({"outcome": "deal", field: None})
    assert getattr(model, field) is None
