"""Request and response schemas for the close endpoint.

The field rules of the ticket are enforced here:

* outcome is either deal or no_deal,
* lost_reason is mandatory for no_deal and must come from the fixed dictionary,
* lost_reason is forbidden for deal,
* deal_cents is an optional non negative integer number of cents,
* feedback_a and feedback_b are optional integers between 1 and 5.
"""
from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.validation import ensure_integer_cents, ensure_integer_rating

OUTCOME_DEAL = "deal"
OUTCOME_NO_DEAL = "no_deal"

LOST_REASON_DICT = ("需求变化", "价格不合适", "能力不匹配", "时机不对", "其他")


class CloseRequest(BaseModel):
    """Body of POST /api/opps/{id}/close."""

    model_config = ConfigDict(extra="forbid")

    outcome: Literal["deal", "no_deal"]
    lost_reason: str | None = None
    deal_cents: int | None = None
    feedback_a: int | None = None
    feedback_b: int | None = None
    summary: str | None = None

    @field_validator("deal_cents", mode="before")
    @classmethod
    def _check_deal_cents(cls, value: int | None) -> int | None:
        """Reject fractional and negative amounts."""
        if value is None:
            return None
        return ensure_integer_cents(value, "deal_cents")

    @field_validator("feedback_a", "feedback_b", mode="before")
    @classmethod
    def _check_feedback(cls, value: int | None, info: Any) -> int | None:
        """Reject scores outside the 1 to 5 scale."""
        if value is None:
            return None
        return ensure_integer_rating(value, info.field_name)

    @field_validator("lost_reason", mode="before")
    @classmethod
    def _check_lost_reason(cls, value: str | None) -> str | None:
        """Reject values outside the fixed dictionary."""
        if value is None:
            return None
        if value not in LOST_REASON_DICT:
            raise ValueError("lost_reason must be one of: " + " / ".join(LOST_REASON_DICT))
        return value

    @model_validator(mode="after")
    def _check_outcome_reason(self) -> "CloseRequest":
        """Require lost_reason for no_deal and forbid it for deal."""
        if self.outcome == OUTCOME_NO_DEAL and not self.lost_reason:
            raise ValueError("lost_reason is required when outcome is no_deal")
        if self.outcome == OUTCOME_DEAL and self.lost_reason is not None:
            raise ValueError("lost_reason must not be provided when outcome is deal")
        return self


class TimelineEntry(BaseModel):
    """A CRM timeline entry returned in the close response."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    company_id: UUID
    kind: str
    ref_id: UUID
    summary: str | None = None
    outcome: str | None = None


class CloseResponse(BaseModel):
    """Body returned by POST /api/opps/{id}/close."""

    model_config = ConfigDict(frozen=True)

    opportunity_id: UUID
    opportunity_status: str
    outcome: str
    lost_reason: str | None = None
    deal_cents: int | None = None
    feedback_a: int | None = None
    feedback_b: int | None = None
    summary: str | None = None
    deal_id: UUID
    demand_item_id: UUID | None = None
    demand_item_status: str | None = None
    event_name: str
    event_published: bool
    subscribers_triggered: int
    timeline_entries: list[TimelineEntry]
    cooperation_relation_id: UUID | None = None
    closed_at: str
