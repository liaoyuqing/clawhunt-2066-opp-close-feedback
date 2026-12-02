"""AC1 and AC2 over HTTP: lost reason and integer cents are enforced."""
from __future__ import annotations

from sqlalchemy import select

from app.models import DealRecord, Opportunity
from helpers import close, deal_payload, no_deal_payload


def test_ac1_no_deal_without_reason_returns_422(client, open_opp) -> None:
    """AC1: a no_deal close without a reason is refused with 422."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, {"outcome": "no_deal"})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert "lost_reason" in response.text
    assert any(item["reason"] for item in body["error"]["details"])


def test_ac1_no_deal_reason_outside_dictionary_returns_422(client, open_opp) -> None:
    """AC1: a reason outside the fixed dictionary is refused with 422."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, {"outcome": "no_deal", "lost_reason": "预算还没批下来"})
    assert response.status_code == 422
    assert "lost_reason" in response.text


def test_ac1_no_deal_with_dictionary_reason_returns_200(client, session, open_opp) -> None:
    """AC1: a legal no_deal close is stored with its reason."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, no_deal_payload())
    assert response.status_code == 200
    body = response.json()
    assert body["outcome"] == "no_deal"
    assert body["lost_reason"] == "价格不合适"
    row = session.execute(select(DealRecord)).scalar_one()
    assert row.lost_reason == "价格不合适"
    assert row.outcome == "no_deal"


def test_ac1_deal_with_reason_returns_422(client, open_opp) -> None:
    """AC1: a lost reason on a deal is refused with 422."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, deal_payload(lost_reason="时机不对"))
    assert response.status_code == 422


def test_ac2_fractional_cents_return_422(client, session, open_opp) -> None:
    """AC2: a fractional amount is refused with 422 and nothing is written."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, deal_payload(deal_cents=12.5))
    assert response.status_code == 422
    assert "deal_cents" in response.text
    assert session.execute(select(DealRecord)).scalars().all() == []


def test_ac2_negative_cents_return_422(client, session, open_opp) -> None:
    """AC2: a negative amount is refused with 422."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, deal_payload(deal_cents=-1))
    assert response.status_code == 422
    assert session.execute(select(DealRecord)).scalars().all() == []


def test_ac2_zero_cents_is_a_legal_amount(client, session, open_opp) -> None:
    """AC2: zero is an integer number of cents and is accepted."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, deal_payload(deal_cents=0))
    assert response.status_code == 200
    row = session.execute(select(DealRecord)).scalar_one()
    assert row.deal_cents == 0


def test_ac2_missing_cents_stay_null_and_are_not_estimated(client, session, open_opp) -> None:
    """AC2: without an amount the column stays empty, the service does not guess."""
    opportunity, _ = open_opp
    payload = deal_payload()
    payload.pop("deal_cents")
    response = close(client, opportunity.id, payload)
    assert response.status_code == 200
    assert response.json()["deal_cents"] is None
    row = session.execute(select(DealRecord)).scalar_one()
    assert row.deal_cents is None
    assert isinstance(row.deal_cents, type(None))


def test_deal_close_stores_the_integer_amount(client, session, open_opp) -> None:
    """A deal close persists the amount the employee typed."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, deal_payload(deal_cents=128000))
    assert response.status_code == 200
    row = session.execute(select(DealRecord)).scalar_one()
    assert row.deal_cents == 128000


def test_satisfaction_is_written_back(client, session, open_opp) -> None:
    """The two satisfaction scores land in the deal record."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, deal_payload(feedback_a=5, feedback_b=2))
    assert response.status_code == 200
    row = session.execute(select(DealRecord)).scalar_one()
    assert (row.feedback_a, row.feedback_b) == (5, 2)


def test_close_unknown_opportunity_returns_404(client) -> None:
    """An unknown identifier is a 404, not a 422."""
    response = close(client, "3f6c1f0e-2f4e-4c48-9a55-2b1d5a6c7e80", deal_payload())
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "opportunity_not_found"


def test_close_rejects_non_uuid_identifier(client) -> None:
    """A malformed identifier is refused before the service runs."""
    response = close(client, "not-a-uuid", deal_payload())
    assert response.status_code == 422


def test_close_twice_returns_409(client, session, open_opp) -> None:
    """A closed opportunity cannot be closed again."""
    opportunity, _ = open_opp
    assert close(client, opportunity.id, deal_payload()).status_code == 200
    second = close(client, opportunity.id, deal_payload())
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "opportunity_already_closed"


def test_close_on_hold_opportunity_returns_409(client, held_opp) -> None:
    """An opportunity on hold must be reopened before it is closed."""
    opportunity, _ = held_opp
    response = close(client, opportunity.id, deal_payload())
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "opportunity_not_open"


def test_close_marks_the_opportunity_closed(client, session, open_opp) -> None:
    """The close call flips the opportunity status and stamps the moment."""
    opportunity, _ = open_opp
    assert close(client, opportunity.id, deal_payload()).status_code == 200
    session.expire_all()
    row = session.execute(select(Opportunity).where(Opportunity.id == opportunity.id)).scalar_one()
    assert row.status == "closed"
    assert row.closed_at is not None


def test_demand_item_becomes_deal_on_success(client, session, open_opp) -> None:
    """A successful close moves the demand line to deal."""
    opportunity, demand_item = open_opp
    response = close(client, opportunity.id, deal_payload())
    assert response.status_code == 200
    assert response.json()["demand_item_status"] == "deal"
    session.expire_all()
    row = session.get(type(demand_item), demand_item.id)
    assert row.status == "deal"


def test_demand_item_stays_matching_without_a_deal(client, session, open_opp) -> None:
    """A lost opportunity leaves the demand line in matching."""
    opportunity, demand_item = open_opp
    response = close(client, opportunity.id, no_deal_payload())
    assert response.status_code == 200
    assert response.json()["demand_item_status"] is None
    session.expire_all()
    row = session.get(type(demand_item), demand_item.id)
    assert row.status == "matching"
