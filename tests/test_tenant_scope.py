"""Tenant isolation: a caller only reaches the rows of its own organisation."""
from __future__ import annotations

from uuid import uuid4

from sqlalchemy import func, select

from app.models import CompanyRelation, CompanyTimelineEntry, DealRecord
from helpers import close, deal_payload, no_deal_payload, reopen, tenant_headers


def _count(session, model) -> int:
    return session.execute(select(func.count()).select_from(model)).scalar_one()


def test_close_without_tenant_headers_is_refused(client, open_opp) -> None:
    """A request that names no organisation cannot close anything."""
    opportunity, _ = open_opp
    response = client.post("/api/opps/" + str(opportunity.id) + "/close", json=deal_payload())
    assert response.status_code == 422
    assert response.json()["detail"]["error"]["code"] == "tenant_headers_required"


def test_close_with_a_non_uuid_tenant_is_refused(client, open_opp) -> None:
    """Malformed tenant headers are answered before any database work."""
    opportunity, _ = open_opp
    response = close(
        client,
        opportunity.id,
        deal_payload(),
        headers={"X-Org-Id": "not-a-uuid", "X-Site-Id": str(uuid4())},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["error"]["code"] == "tenant_headers_invalid"


def test_close_from_another_organisation_writes_nothing(client, session, open_opp) -> None:
    """An identifier of another tenant is answered like a missing one."""
    opportunity, _ = open_opp
    response = close(
        client,
        opportunity.id,
        deal_payload(),
        headers={"X-Org-Id": str(uuid4()), "X-Site-Id": str(uuid4())},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "opportunity_not_found"
    assert _count(session, DealRecord) == 0
    assert _count(session, CompanyRelation) == 0
    assert _count(session, CompanyTimelineEntry) == 0


def test_close_from_another_site_of_the_same_organisation_is_refused(client, session, open_opp) -> None:
    """The site is part of the scope, not only the organisation."""
    opportunity, _ = open_opp
    response = close(
        client,
        opportunity.id,
        deal_payload(),
        headers=tenant_headers(site_id=uuid4()),
    )
    assert response.status_code == 404
    assert _count(session, DealRecord) == 0


def test_no_deal_is_refused_across_tenants_too(client, session, open_opp) -> None:
    """The isolation does not depend on the outcome of the close."""
    opportunity, _ = open_opp
    response = close(
        client,
        opportunity.id,
        no_deal_payload(),
        headers={"X-Org-Id": str(uuid4()), "X-Site-Id": str(uuid4())},
    )
    assert response.status_code == 404
    assert _count(session, DealRecord) == 0


def test_reopen_from_another_organisation_is_refused(client, session, held_opp) -> None:
    """The reopen path is scoped the same way as the close path."""
    opportunity, _ = held_opp
    response = reopen(
        client,
        opportunity.id,
        headers={"X-Org-Id": str(uuid4()), "X-Site-Id": str(uuid4())},
    )
    assert response.status_code == 404
    session.refresh(opportunity)
    assert opportunity.status == "on_hold"


def test_the_owning_tenant_still_closes_the_opportunity(client, session, open_opp) -> None:
    """The positive control: the same request succeeds on the owning tenant."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, deal_payload())
    assert response.status_code == 200
    assert response.json()["outcome"] == "deal"
    assert response.json()["event_published"] is True
    assert _count(session, DealRecord) == 1
