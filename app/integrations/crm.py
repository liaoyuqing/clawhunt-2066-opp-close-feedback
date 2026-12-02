"""CRM integration port and its stub implementation.

Ticket 2066 depends on S2-CRM (CRM core objects).  That ticket has not
published its client yet, so this delivery ships a stub that persists the
timeline entry into the local company_timeline_entry table and records every
call.  When S2-CRM lands, replace StubCrmClient with a real client that posts
the same payload to the CRM base URL; the call site does not change.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import CompanyTimelineEntry, DealRecord

TIMELINE_KIND = "opportunity_closed"


@dataclass(frozen=True)
class TimelineWrite:
    """One timeline entry handed to the CRM port."""

    org_id: UUID
    site_id: UUID
    company_id: UUID
    kind: str
    ref_id: UUID
    summary: str | None
    outcome: str | None
    occurred_at: datetime
    created_by: str


class CrmTimelinePort(Protocol):
    """The contract the close service relies on."""

    def write_timeline_entries(self, session: Session, writes: list[TimelineWrite]) -> list[CompanyTimelineEntry]:
        """Persist one timeline entry per write and return the stored rows."""
        ...


@dataclass
class StubCrmClient:
    """In-process CRM stub used until S2-CRM publishes its client."""

    base_url: str = ""
    calls: list[dict[str, Any]] = field(default_factory=list)

    def write_timeline_entries(self, session: Session, writes: list[TimelineWrite]) -> list[CompanyTimelineEntry]:
        """Store the timeline entries locally and log the stub calls."""
        stored: list[CompanyTimelineEntry] = []
        for write in writes:
            self.calls.append(
                {
                    "method": "POST",
                    "path": "/api/crm/company-timeline-entries",
                    "org_id": str(write.org_id),
                    "site_id": str(write.site_id),
                    "company_id": str(write.company_id),
                    "kind": write.kind,
                    "ref_id": str(write.ref_id),
                    "summary": write.summary,
                    "outcome": write.outcome,
                    "occurred_at": write.occurred_at.isoformat(),
                }
            )
            entry = CompanyTimelineEntry(
                org_id=write.org_id,
                site_id=write.site_id,
                company_id=write.company_id,
                kind=write.kind,
                ref_id=write.ref_id,
                summary=write.summary,
                outcome=write.outcome,
                occurred_at=write.occurred_at,
                created_by=write.created_by,
            )
            session.add(entry)
            stored.append(entry)
        session.flush()
        return stored


def build_close_timeline_writes(
    deal: DealRecord,
    company_ids: list[UUID],
    occurred_at: datetime,
) -> list[TimelineWrite]:
    """Build one timeline write per company taking part in the deal."""
    return [
        TimelineWrite(
            org_id=deal.org_id,
            site_id=deal.site_id,
            company_id=company_id,
            kind=TIMELINE_KIND,
            ref_id=deal.id,
            summary=deal.summary,
            outcome=deal.outcome,
            occurred_at=occurred_at,
            created_by=deal.created_by,
        )
        for company_id in company_ids
    ]


def count_timeline_entries(session: Session, ref_id: UUID) -> int:
    """Count the timeline entries stored for one deal record."""
    stmt = select(func.count()).select_from(CompanyTimelineEntry).where(CompanyTimelineEntry.ref_id == ref_id)
    return int(session.execute(stmt).scalar_one())
