"""AC3: opportunity.closed is published and both subscribers run."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.events import OPPORTUNITY_CLOSED
from app.models import CompanyPerformanceStat, CompanyRelation
from app.services.close import create_cooperation_relation
from helpers import close, deal_payload, no_deal_payload


def test_ac3_event_is_published_once(client, app, open_opp) -> None:
    """Exactly one opportunity.closed event leaves the service."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, deal_payload())
    assert response.status_code == 200
    published = app.state.event_bus.published(OPPORTUNITY_CLOSED)
    assert len(published) == 1
    assert published[0].payload["opportunity_id"] == str(opportunity.id)


def test_ac3_event_carries_the_contract_fields(client, app, session, open_opp) -> None:
    """The payload names the deal, the outcome and the two companies."""
    opportunity, demand_item = open_opp
    close(client, opportunity.id, deal_payload())
    payload = app.state.event_bus.published(OPPORTUNITY_CLOSED)[0].payload
    assert payload["outcome"] == "deal"
    from app.models import DealRecord
    deal = session.execute(select(DealRecord)).scalar_one()
    assert payload["deal_id"] == str(deal.id)
    assert payload["demand_item_id"] == str(demand_item.id)
    assert payload["requester_company_id"] is not None
    assert payload["candidate_company_id"] is not None
    assert payload["occurred_at"]


def test_ac3_two_subscribers_are_registered(client, app, open_opp) -> None:
    """The bus holds the two subscribers the ticket requires."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, deal_payload())
    assert response.json()["subscribers_triggered"] == 2
    assert app.state.event_bus.subscriber_count(OPPORTUNITY_CLOSED) == 2


def test_ac3_performance_stat_counter_is_raised(client, session, open_opp) -> None:
    """The historical result counter of the candidate company moves by one."""
    opportunity, _ = open_opp
    assert close(client, opportunity.id, deal_payload()).status_code == 200
    stat = session.execute(select(CompanyPerformanceStat)).scalar_one()
    assert stat.closed_count == 1
    assert stat.successful_count == 1
    assert stat.company_id == opportunity.candidate_company_id


def test_ac3_lost_deal_counts_as_closed_not_successful(client, session, open_opp) -> None:
    """A lost opportunity raises the closed counter only."""
    opportunity, _ = open_opp
    assert close(client, opportunity.id, no_deal_payload()).status_code == 200
    stat = session.execute(select(CompanyPerformanceStat)).scalar_one()
    assert stat.closed_count == 1
    assert stat.successful_count == 0


def test_ac3_second_close_on_another_opportunity_accumulates(client, session, company_pair) -> None:
    """The counter accumulates across opportunities of the same company."""
    from conftest import _make_opportunity

    first, _ = _make_opportunity(session, company_pair)
    second, _ = _make_opportunity(session, company_pair)
    assert close(client, first.id, deal_payload()).status_code == 200
    assert close(client, second.id, no_deal_payload()).status_code == 200
    stat = session.execute(select(CompanyPerformanceStat)).scalar_one()
    assert stat.closed_count == 2
    assert stat.successful_count == 1


def test_ac3_cooperated_relation_is_created(client, session, open_opp) -> None:
    """The second subscriber materialises the cooperated relation."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, deal_payload())
    assert response.status_code == 200
    relation = session.execute(select(CompanyRelation)).scalar_one()
    assert relation.relation_type == "cooperated"
    assert relation.source == "deal_record"
    assert relation.company_a == opportunity.requester_company_id
    assert relation.company_b == opportunity.candidate_company_id
    assert response.json()["cooperation_relation_id"] == str(relation.id)


def test_ac3_replayed_event_keeps_a_single_relation(client, session, app, open_opp) -> None:
    """Delivering the same deal event twice does not create a second relation."""
    opportunity, _ = open_opp
    assert close(client, opportunity.id, deal_payload()).status_code == 200
    event = app.state.event_bus.published(OPPORTUNITY_CLOSED)[0]
    from app.context import session_scope

    with session_scope(session):
        create_cooperation_relation(event)
    session.flush()
    rows = session.execute(select(CompanyRelation)).scalars().all()
    assert len(rows) == 1


def test_ac3_database_constraint_blocks_a_duplicate_relation(client, session, app, open_opp) -> None:
    """Even a caller that skips the guard hits the unique constraint."""
    opportunity, _ = open_opp
    assert close(client, opportunity.id, deal_payload()).status_code == 200
    relation = session.execute(select(CompanyRelation)).scalar_one()
    duplicate = CompanyRelation(
        org_id=relation.org_id,
        site_id=relation.site_id,
        company_a=relation.company_a,
        company_b=relation.company_b,
        relation_type="cooperated",
        source="deal_record",
        deal_id=relation.deal_id,
        created_by="duplicate-probe",
    )
    session.add(duplicate)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
    else:
        raise AssertionError("the unique constraint on deal_id did not fire")
