"""Close and reopen logic of an opportunity.

This module holds the business rules of ticket 2066:

* outcome no_deal requires a lost_reason from the fixed dictionary,
* deal_cents is an optional integer number of cents and is never estimated,
* closing a deal flips the demand item to deal,
* closing publishes opportunity.closed, which triggers two subscribers: the
  historical result counters of the candidate company and the creation of the
  cooperated relation,
* the closing summary lands on the timeline of both companies,
* an opportunity on hold can be reopened within the configured window.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import AppConfig, get_settings
from app.context import get_current_session, session_scope
from app.events import OPPORTUNITY_CLOSED, EventBus, bus as default_bus
from app.integrations.crm import (
    CrmTimelinePort,
    StubCrmClient,
    build_close_timeline_writes,
    count_timeline_entries,
)
from app.models import (
    CompanyPerformanceStat,
    CompanyRelation,
    DemandItem,
    DealRecord,
    Opportunity,
    utcnow,
)
from app.schemas import CloseRequest, CloseResponse, TimelineEntry

STATUS_OPEN = "open"
STATUS_ON_HOLD = "on_hold"
STATUS_CLOSED = "closed"
DEMAND_ITEM_DEAL = "deal"
RELATION_COOPERATED = "cooperated"
RELATION_SOURCE = "deal_record"


class DomainError(Exception):
    """A business rule violation mapped to an HTTP status code."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


@dataclass
class CloseOutcome:
    """The result of a close call."""

    response: CloseResponse
    timeline_entry_count: int
    performance_stat_updates: int
    relation_created: bool


TenantScope = tuple[UUID, UUID]


def get_opportunity(
    session: Session,
    opportunity_id: UUID,
    scope: TenantScope | None = None,
) -> Opportunity | None:
    """Return a not deleted opportunity row, narrowed to one tenant when asked.

    The caller's org and site come from the request headers, so an identifier
    that belongs to another tenant is answered exactly like a missing one: the
    service never writes a deal, a relation or a timeline entry for a tenant it
    was not called on.
    """
    stmt = select(Opportunity).where(Opportunity.id == opportunity_id, Opportunity.deleted_at.is_(None))
    if scope is not None:
        org_id, site_id = scope
        stmt = stmt.where(Opportunity.org_id == org_id, Opportunity.site_id == site_id)
    return session.execute(stmt).scalar_one_or_none()


def update_performance_stat(event) -> None:
    """Subscriber one: refresh the historical result counters of a company.

    This is the S3-MATCH-022 landing zone.  The counter of the candidate
    company is raised by one and the successful counter is raised when the
    outcome is a deal.
    """
    session = get_current_session()
    payload = event.payload
    org_id = UUID(str(payload["org_id"]))
    site_id = UUID(str(payload["site_id"]))
    company_id = UUID(str(payload["candidate_company_id"]))
    stmt = select(CompanyPerformanceStat).where(
        CompanyPerformanceStat.org_id == org_id,
        CompanyPerformanceStat.site_id == site_id,
        CompanyPerformanceStat.company_id == company_id,
    )
    stat = session.execute(stmt).scalar_one_or_none()
    if stat is None:
        stat = CompanyPerformanceStat(
            org_id=org_id,
            site_id=site_id,
            company_id=company_id,
            closed_count=0,
            successful_count=0,
            created_by=str(payload.get("actor", "system")),
        )
        session.add(stat)
    stat.closed_count = (stat.closed_count or 0) + 1
    if payload.get("outcome") == "deal":
        stat.successful_count = (stat.successful_count or 0) + 1
    stat.updated_at = utcnow()
    session.flush()


def create_cooperation_relation(event) -> None:
    """Subscriber two: create the cooperated relation of a closed deal.

    This is the S3-MATCH-016 landing zone.  The relation is idempotent on the
    deal id, so the same event delivered twice does not create a second
    relation.
    """
    session = get_current_session()
    payload = event.payload
    org_id = UUID(str(payload["org_id"]))
    site_id = UUID(str(payload["site_id"]))
    deal_id = UUID(str(payload["deal_id"]))
    stmt = select(CompanyRelation).where(
        CompanyRelation.org_id == org_id,
        CompanyRelation.site_id == site_id,
        CompanyRelation.deal_id == deal_id,
    )
    existing = session.execute(stmt).scalar_one_or_none()
    if existing is not None:
        return
    session.add(
        CompanyRelation(
            org_id=org_id,
            site_id=site_id,
            company_a=UUID(str(payload["requester_company_id"])),
            company_b=UUID(str(payload["candidate_company_id"])),
            relation_type=RELATION_COOPERATED,
            source=RELATION_SOURCE,
            deal_id=deal_id,
            outcome=payload.get("outcome"),
            created_by=str(payload.get("actor", "system")),
        )
    )
    session.flush()


SUBSCRIBERS = (update_performance_stat, create_cooperation_relation)


def register_subscribers(event_bus: EventBus) -> None:
    """Register the two subscribers required by the ticket on the bus."""
    existing = event_bus.subscribers(OPPORTUNITY_CLOSED)
    for handler in SUBSCRIBERS:
        if handler not in existing:
            event_bus.subscribe(OPPORTUNITY_CLOSED, handler)


def close_opportunity(
    session: Session,
    opportunity_id: UUID,
    payload: CloseRequest,
    actor: str,
    event_bus: EventBus | None = None,
    crm_client: CrmTimelinePort | None = None,
    config: AppConfig | None = None,
    scope: TenantScope | None = None,
) -> CloseOutcome:
    """Close an opportunity and run the whole chain of side effects."""
    bus = event_bus if event_bus is not None else default_bus
    settings = config if config is not None else get_settings()
    crm = crm_client if crm_client is not None else StubCrmClient(settings.crm_base_url)

    opportunity = get_opportunity(session, opportunity_id, scope)
    if opportunity is None:
        raise DomainError(404, "opportunity_not_found", "opportunity " + str(opportunity_id) + " does not exist")
    if opportunity.status == STATUS_CLOSED:
        raise DomainError(409, "opportunity_already_closed", "opportunity is already closed")
    if opportunity.status != STATUS_OPEN:
        raise DomainError(
            409,
            "opportunity_not_open",
            "opportunity is " + opportunity.status + " and cannot be closed",
        )

    closed_at = utcnow()
    deal = DealRecord(
        opportunity_id=opportunity.id,
        org_id=opportunity.org_id,
        site_id=opportunity.site_id,
        deal_cents=payload.deal_cents,
        feedback_a=payload.feedback_a,
        feedback_b=payload.feedback_b,
        outcome=payload.outcome,
        lost_reason=payload.lost_reason,
        summary=payload.summary,
        closed_at=closed_at,
        created_by=actor,
    )
    session.add(deal)
    session.flush()

    stmt = (
        select(DemandItem)
        .where(DemandItem.opportunity_id == opportunity.id, DemandItem.deleted_at.is_(None))
        .order_by(DemandItem.created_at)
        .limit(1)
    )
    demand_item = session.execute(stmt).scalar_one_or_none()
    demand_item_status = None
    if payload.outcome == "deal" and demand_item is not None:
        demand_item.status = DEMAND_ITEM_DEAL
        demand_item.updated_at = closed_at
        session.flush()
        demand_item_status = demand_item.status

    opportunity.status = STATUS_CLOSED
    opportunity.closed_at = closed_at
    opportunity.updated_at = closed_at
    session.flush()

    writes = build_close_timeline_writes(
        deal,
        [opportunity.requester_company_id, opportunity.candidate_company_id],
        closed_at,
    )
    entries = crm.write_timeline_entries(session, writes)

    register_subscribers(bus)
    subscribers_triggered = bus.subscriber_count(OPPORTUNITY_CLOSED)
    with session_scope(session):
        bus.publish(
            OPPORTUNITY_CLOSED,
            {
                "opportunity_id": str(opportunity.id),
                "deal_id": str(deal.id),
                "outcome": payload.outcome,
                "demand_item_id": str(demand_item.id) if demand_item is not None else None,
                "org_id": str(opportunity.org_id),
                "site_id": str(opportunity.site_id),
                "requester_company_id": str(opportunity.requester_company_id),
                "candidate_company_id": str(opportunity.candidate_company_id),
                "occurred_at": closed_at.isoformat(),
                "actor": actor,
            },
        )

    rel_stmt = select(CompanyRelation).where(
        CompanyRelation.org_id == opportunity.org_id,
        CompanyRelation.site_id == opportunity.site_id,
        CompanyRelation.deal_id == deal.id,
    )
    relation = session.execute(rel_stmt).scalar_one_or_none()
    stat_stmt = select(CompanyPerformanceStat).where(
        CompanyPerformanceStat.org_id == opportunity.org_id,
        CompanyPerformanceStat.site_id == opportunity.site_id,
        CompanyPerformanceStat.company_id == opportunity.candidate_company_id,
    )
    stat = session.execute(stat_stmt).scalar_one_or_none()
    session.flush()

    response = CloseResponse(
        opportunity_id=opportunity.id,
        opportunity_status=opportunity.status,
        outcome=payload.outcome,
        lost_reason=payload.lost_reason,
        deal_cents=deal.deal_cents,
        feedback_a=deal.feedback_a,
        feedback_b=deal.feedback_b,
        summary=deal.summary,
        deal_id=deal.id,
        demand_item_id=demand_item.id if demand_item is not None else None,
        demand_item_status=demand_item_status,
        event_name=OPPORTUNITY_CLOSED,
        event_published=True,
        subscribers_triggered=subscribers_triggered,
        timeline_entries=[
            TimelineEntry(
                id=entry.id,
                company_id=entry.company_id,
                kind=entry.kind,
                ref_id=entry.ref_id,
                summary=entry.summary,
                outcome=entry.outcome,
            )
            for entry in entries
        ],
        cooperation_relation_id=relation.id if relation is not None else None,
        closed_at=closed_at.isoformat(),
    )
    return CloseOutcome(
        response=response,
        timeline_entry_count=count_timeline_entries(session, deal.id),
        performance_stat_updates=1 if stat is not None else 0,
        relation_created=relation is not None,
    )


def reopen_opportunity(
    session: Session,
    opportunity_id: UUID,
    actor: str,
    config: AppConfig | None = None,
    scope: TenantScope | None = None,
) -> Opportunity:
    """Reopen an opportunity that sits on hold within the reopen window."""
    settings = config if config is not None else get_settings()
    opportunity = get_opportunity(session, opportunity_id, scope)
    if opportunity is None:
        raise DomainError(404, "opportunity_not_found", "opportunity " + str(opportunity_id) + " does not exist")
    if opportunity.status != STATUS_ON_HOLD:
        raise DomainError(
            409,
            "opportunity_not_on_hold",
            "opportunity is " + opportunity.status + " and cannot be reopened",
        )
    reference = opportunity.on_hold_at if opportunity.on_hold_at is not None else opportunity.updated_at
    age = utcnow() - reference
    window = timedelta(days=settings.hold_window_days)
    if age > window:
        raise DomainError(
            409,
            "reopen_window_expired",
            "opportunity has been on hold for "
            + str(age.days)
            + " days, the reopen window is "
            + str(settings.hold_window_days)
            + " days",
        )
    opportunity.status = STATUS_OPEN
    opportunity.on_hold_at = None
    opportunity.updated_at = utcnow()
    session.flush()
    return opportunity
