"""AC4: the closing summary reaches the timeline of both companies."""
from __future__ import annotations

from sqlalchemy import select

from app.models import CompanyTimelineEntry, DealRecord
from helpers import close, deal_payload, no_deal_payload


def _entries(session, deal_id):
    """Return the timeline entries stored for one deal."""
    stmt = select(CompanyTimelineEntry).where(CompanyTimelineEntry.ref_id == deal_id)
    return session.execute(stmt).scalars().all()


def test_ac4_one_entry_per_company(client, session, open_opp) -> None:
    """A close writes exactly two timeline entries, one per company."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, deal_payload())
    assert response.status_code == 200
    deal = session.execute(select(DealRecord)).scalar_one()
    entries = _entries(session, deal.id)
    assert len(entries) == 2
    assert {entry.company_id for entry in entries} == {
        opportunity.requester_company_id,
        opportunity.candidate_company_id,
    }


def test_ac4_entries_share_the_same_summary(client, session, open_opp) -> None:
    """Both companies see the summary the employee wrote."""
    opportunity, _ = open_opp
    summary = "双方就年度场地与资源对接达成合作"
    close(client, opportunity.id, deal_payload(summary=summary))
    deal = session.execute(select(DealRecord)).scalar_one()
    entries = _entries(session, deal.id)
    assert [entry.summary for entry in entries] == [summary, summary]


def test_ac4_entries_carry_the_closed_kind_and_outcome(client, session, open_opp) -> None:
    """Each entry is an opportunity_closed record with the outcome."""
    opportunity, _ = open_opp
    close(client, opportunity.id, no_deal_payload())
    deal = session.execute(select(DealRecord)).scalar_one()
    entries = _entries(session, deal.id)
    assert {entry.kind for entry in entries} == {"opportunity_closed"}
    assert {entry.outcome for entry in entries} == {"no_deal"}


def test_ac4_lost_deal_also_writes_both_timelines(client, session, open_opp) -> None:
    """A lost opportunity is still a closing event on both timelines."""
    opportunity, _ = open_opp
    response = close(client, opportunity.id, no_deal_payload())
    assert response.status_code == 200
    deal = session.execute(select(DealRecord)).scalar_one()
    assert len(_entries(session, deal.id)) == 2


def test_ac4_response_lists_both_entries(client, open_opp) -> None:
    """The response exposes the two entries it wrote."""
    opportunity, _ = open_opp
    body = close(client, opportunity.id, deal_payload()).json()
    assert len(body["timeline_entries"]) == 2
    companies = {item["company_id"] for item in body["timeline_entries"]}
    assert companies == {str(opportunity.requester_company_id), str(opportunity.candidate_company_id)}


def test_ac4_crm_port_receives_two_calls(client, app, open_opp) -> None:
    """The CRM stub is called once per company, with the documented path."""
    opportunity, _ = open_opp
    assert close(client, opportunity.id, deal_payload()).status_code == 200
    calls = app.state.crm_client.calls
    assert len(calls) == 2
    assert {call["path"] for call in calls} == {"/api/crm/company-timeline-entries"}
    assert {call["kind"] for call in calls} == {"opportunity_closed"}


def test_ac4_timeline_rows_are_not_duplicated(client, session, open_opp) -> None:
    """A close writes two rows, not four."""
    opportunity, _ = open_opp
    close(client, opportunity.id, deal_payload())
    total = session.execute(select(CompanyTimelineEntry)).scalars().all()
    assert len(total) == 2
