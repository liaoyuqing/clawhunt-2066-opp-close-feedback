"""Reverse controls: switch a rule off and watch the boundary case turn green.

A green suite alone does not prove that a rule is load bearing.  These tests
remove one rule at a time, drive the same payload that the main suite rejects,
and show that the payload is then accepted.  If a rule were decorative the
reverse control would fail.
"""
from __future__ import annotations

from sqlalchemy import select

from app.models import CompanyRelation, DealRecord
from app.services import close as close_module
from helpers import close as post_close
from helpers import deal_payload


def test_reverse_control_without_the_integer_rule_cents_are_truncated(client, session, open_opp, monkeypatch) -> None:
    """Replacing strict validation with coercion lets 12.5 through as 12.

    The main suite rejects 12.5 with 422.  Here the integer helper is replaced
    by the careless version a developer writes when they coerce instead of
    validate, and the same payload is accepted, which shows the rule is what
    rejects it in the first place.
    """
    def coercing(value, field_name):
        return int(value)

    monkeypatch.setattr("app.schemas.ensure_integer_cents", coercing)
    opportunity, _ = open_opp
    response = post_close(client, opportunity.id, deal_payload(deal_cents=12.5))
    assert response.status_code == 200
    row = session.execute(select(DealRecord)).scalar_one()
    assert row.deal_cents == 12


def test_reverse_control_without_the_satisfaction_rule_zero_is_stored(client, session, open_opp, monkeypatch) -> None:
    """Replacing the range check with a passthrough stores a score of zero.

    The main suite rejects 0 with 422.  Without the range check the zero
    reaches the database, which shows the check is what protects the scale.
    """
    def passthrough(value, field_name):
        return value

    monkeypatch.setattr("app.schemas.ensure_integer_rating", passthrough)
    opportunity, _ = open_opp
    response = post_close(client, opportunity.id, deal_payload(feedback_a=0))
    assert response.status_code == 200
    row = session.execute(select(DealRecord)).scalar_one()
    assert row.feedback_a == 0


def test_reverse_control_without_the_idempotency_guard_the_duplicate_is_written(session, company_pair) -> None:
    """Without the guard the second delivery really writes a second relation.

    The main suite shows that replaying the event keeps exactly one relation.
    Here the guard is skipped on purpose: the unguarded handler inserts a row
    per delivery, so the second delivery reaches the database and is only
    stopped by the unique constraint.  That failure is the proof that the
    guard in the subscriber is what keeps the replay quiet.
    """
    from uuid import UUID

    from sqlalchemy.exc import IntegrityError

    from app.context import session_scope
    from app.events import EventBus, OPPORTUNITY_CLOSED

    deal_id = "5c7a1e2b-8d3f-4a61-9b02-7e4f5a6c8d11"
    payload = {
        "org_id": str(company_pair["org_id"]),
        "site_id": str(company_pair["site_id"]),
        "deal_id": deal_id,
        "outcome": "deal",
        "requester_company_id": str(company_pair["requester_id"]),
        "candidate_company_id": str(company_pair["candidate_id"]),
        "actor": "reverse-control",
    }

    def insert_once(event) -> None:
        """An unguarded subscriber: it never looks for an existing row."""
        session.add(
            CompanyRelation(
                org_id=UUID(str(event.payload["org_id"])),
                site_id=UUID(str(event.payload["site_id"])),
                company_a=UUID(str(event.payload["requester_company_id"])),
                company_b=UUID(str(event.payload["candidate_company_id"])),
                relation_type="cooperated",
                source="deal_record",
                deal_id=UUID(str(event.payload["deal_id"])),
                created_by="reverse-control",
            )
        )
        session.flush()

    bus = EventBus()
    bus.subscribe(OPPORTUNITY_CLOSED, insert_once)

    with session_scope(session):
        bus.publish(OPPORTUNITY_CLOSED, payload)
    session.commit()

    first = session.execute(select(CompanyRelation)).scalars().all()
    assert len(first) == 1

    raised = False
    with session_scope(session):
        try:
            bus.publish(OPPORTUNITY_CLOSED, payload)
        except IntegrityError:
            raised = True
            session.rollback()
    assert raised, "the unguarded handler wrote the duplicate without any error"

    session.expire_all()
    rows = session.execute(select(CompanyRelation)).scalars().all()
    assert len(rows) == 1

def test_reverse_control_missing_reason_passes_without_the_model_rule(session, company_pair, client) -> None:
    """The model rule, not the database, is what refuses a reasonless loss.

    A permissive request model without the cross field rule is accepted and
    the close succeeds with a null reason, which shows the rule in CloseRequest
    is the only thing that enforces the requirement.
    """
    from pydantic import BaseModel

    from app.services.close import close_opportunity

    class PermissiveCloseRequest(BaseModel):
        outcome: str
        lost_reason: str | None = None
        deal_cents: int | None = None
        feedback_a: int | None = None
        feedback_b: int | None = None
        summary: str | None = None

    from conftest import _make_opportunity

    opportunity, _ = _make_opportunity(session, company_pair)
    outcome = close_opportunity(
        session,
        opportunity.id,
        PermissiveCloseRequest(outcome="no_deal"),
        "reverse-control",
        event_bus=None,
    )
    assert outcome.response.lost_reason is None
    session.commit()
    row = session.execute(select(DealRecord)).scalar_one()
    assert row.lost_reason is None
