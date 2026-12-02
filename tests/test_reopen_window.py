"""The 90 day reopen window of an opportunity on hold."""
from __future__ import annotations

from sqlalchemy import select

from app.models import Opportunity
from helpers import reopen


def test_on_hold_within_the_window_reopens(client, session, held_opp) -> None:
    """An opportunity on hold for 89 days is reopened with 200."""
    opportunity, _ = held_opp
    response = reopen(client, opportunity.id)
    assert response.status_code == 200
    assert response.json()["opportunity_status"] == "open"


def test_reopen_clears_the_hold_timestamp(client, session, held_opp) -> None:
    """Reopening removes the hold marker so the row is open again."""
    opportunity, _ = held_opp
    assert reopen(client, opportunity.id).status_code == 200
    session.expire_all()
    row = session.execute(select(Opportunity).where(Opportunity.id == opportunity.id)).scalar_one()
    assert row.status == "open"
    assert row.on_hold_at is None


def test_on_hold_beyond_the_window_returns_409(client, stale_held_opp) -> None:
    """An opportunity on hold for 91 days is refused with 409."""
    opportunity, _ = stale_held_opp
    response = reopen(client, opportunity.id)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "reopen_window_expired"
    assert "90" in response.json()["error"]["message"]


def test_reopen_records_the_elapsed_days(client, stale_held_opp) -> None:
    """The refusal states how long the opportunity has been on hold."""
    opportunity, _ = stale_held_opp
    message = reopen(client, opportunity.id).json()["error"]["message"]
    assert "has been on hold for 91 days" in message


def test_closed_opportunity_cannot_be_reopened(client, closed_opp) -> None:
    """A closed opportunity is out of the hold flow."""
    opportunity, _ = closed_opp
    response = reopen(client, opportunity.id)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "opportunity_not_on_hold"


def test_open_opportunity_cannot_be_reopened(client, open_opp) -> None:
    """An open opportunity has nothing to reopen."""
    opportunity, _ = open_opp
    response = reopen(client, opportunity.id)
    assert response.status_code == 409


def test_reopen_unknown_opportunity_returns_404(client) -> None:
    """An unknown identifier is a 404."""
    response = reopen(client, "9b1d3c44-6a2e-4f77-8c0a-13d5e6f7a8b9")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "opportunity_not_found"


def test_reopen_then_close_is_allowed(client, held_opp) -> None:
    """After a reopen the opportunity can be closed."""
    from helpers import close, deal_payload

    opportunity, _ = held_opp
    assert reopen(client, opportunity.id).status_code == 200
    assert close(client, opportunity.id, deal_payload()).status_code == 200
