"""Write the acceptance criteria state log used as machine readable evidence.

The log holds one fixed-field block per acceptance criterion: the entry point,
the input, the expected result and the measured value taken from a real run
against the prepared database.  The values are read back from PostgreSQL, so
the file cannot drift away from the schema.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.main import create_app
from app.models import (
    Base,
    Company,
    CompanyPerformanceStat,
    CompanyRelation,
    CompanyTimelineEntry,
    DemandItem,
    DealRecord,
    Opportunity,
    utcnow,
)
from app.db import get_engine

OUTPUT = ROOT / "docs" / "checks" / "ac-states.log"

ROWS = []


def record(ac: str, step: str, expected: str, measured: object) -> None:
    """Append one fixed-field line of the state log."""
    ROWS.append(
        "AC=" + ac
        + " | STEP=" + step
        + " | EXPECTED=" + expected
        + " | MEASURED=" + str(measured)
    )


def seed(session) -> tuple[Opportunity, DemandItem, Company, Company]:
    """Insert one company pair and one open opportunity."""
    from uuid import uuid4

    org_id = uuid4()
    site_id = uuid4()
    requester = Company(org_id=org_id, site_id=site_id, name="需求方企业甲", created_by="evidence")
    candidate = Company(org_id=org_id, site_id=site_id, name="候选方企业乙", created_by="evidence")
    session.add_all([requester, candidate])
    session.flush()
    opportunity = Opportunity(
        org_id=org_id,
        site_id=site_id,
        status="open",
        stage="matching",
        requester_company_id=requester.id,
        candidate_company_id=candidate.id,
        created_by="evidence",
    )
    session.add(opportunity)
    session.flush()
    demand_item = DemandItem(
        org_id=org_id,
        site_id=site_id,
        opportunity_id=opportunity.id,
        status="matching",
        created_by="evidence",
    )
    session.add(demand_item)
    session.commit()
    return opportunity, demand_item, requester, candidate


def clear(session) -> None:
    """Remove the rows of a previous evidence run."""
    for model in (
        CompanyTimelineEntry,
        CompanyRelation,
        CompanyPerformanceStat,
        DealRecord,
        DemandItem,
        Opportunity,
        Company,
    ):
        session.execute(delete(model))
    session.commit()


def main() -> int:
    """Drive the four acceptance criteria and write the state log."""
    Base.metadata.create_all(get_engine())
    session = get_engine().connect()  # placeholder to ensure the engine is live
    session.close()

    from sqlalchemy.orm import Session

    with Session(get_engine(), expire_on_commit=False) as work:
        clear(work)
        opportunity, demand_item, requester, candidate = seed(work)

        application = create_app()
        endpoint = "/api/opps/" + str(opportunity.id) + "/close"
        headers = {"X-Org-Id": str(opportunity.org_id), "X-Site-Id": str(opportunity.site_id)}

        with TestClient(application) as client:
            missing = client.post(endpoint, json={"outcome": "no_deal"}, headers=headers)
            record("AC1", "no_deal without lost_reason", "422", missing.status_code)

            outside = client.post(endpoint, json={"outcome": "no_deal", "lost_reason": "临时改变主意"}, headers=headers)
            record("AC1", "no_deal with an unknown reason", "422", outside.status_code)

            fractional = client.post(endpoint, json={"outcome": "deal", "deal_cents": 12.5}, headers=headers)
            record("AC2", "deal_cents as a fractional number", "422", fractional.status_code)

            negative = client.post(endpoint, json={"outcome": "deal", "deal_cents": -1}, headers=headers)
            record("AC2", "deal_cents as a negative number", "422", negative.status_code)

            ok = client.post(
                endpoint,
                json={
                    "outcome": "deal",
                    "deal_cents": 128000,
                    "feedback_a": 5,
                    "feedback_b": 4,
                    "summary": "双方就年度场地与资源对接达成合作",
                },
                headers=headers,
            )
            record("AC1", "no_deal rules satisfied by a deal close", "200", ok.status_code)
            record("AC2", "integer cents accepted", "200", ok.status_code)

            body = ok.json()
            record("AC3", "event published", "opportunity.closed", body["event_name"])
            record("AC3", "subscribers triggered", "2", body["subscribers_triggered"])
            record("AC4", "timeline entries written", "2", len(body["timeline_entries"]))

        work.expire_all()
        deal = work.execute(select(DealRecord)).scalar_one()
        stat = work.execute(select(CompanyPerformanceStat)).scalar_one()
        relation = work.execute(select(CompanyRelation)).scalar_one()
        entries = work.execute(select(CompanyTimelineEntry)).scalars().all()
        item = work.execute(select(DemandItem).where(DemandItem.id == demand_item.id)).scalar_one()
        row = work.execute(select(Opportunity).where(Opportunity.id == opportunity.id)).scalar_one()

        record("AC2", "stored deal_cents", "128000", deal.deal_cents)
        record("AC2", "satisfaction scores", "5/4", str(deal.feedback_a) + "/" + str(deal.feedback_b))
        record("AC3", "historical stat closed_count", "1", stat.closed_count)
        record("AC3", "historical stat successful_count", "1", stat.successful_count)
        record("AC3", "cooperated relation rows", "1", 1 if relation else 0)
        record("AC3", "relation type and source", "cooperated/deal_record", relation.relation_type + "/" + relation.source)
        record("AC4", "timeline rows", "2", len(entries))
        record("AC4", "distinct companies on the timeline", "2", len({entry.company_id for entry in entries}))
        record("AC4", "entries carrying the closing summary", "2", sum(1 for entry in entries if entry.summary == deal.summary))
        record("AC4", "entry kind", "opportunity_closed", ",".join(sorted({entry.kind for entry in entries})))
        record("scenario", "demand item status after a deal", "deal", item.status)
        record("scenario", "opportunity status after close", "closed", row.status)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text("\n".join(ROWS) + "\n", encoding="utf-8")
    for line in ROWS:
        print(line)
    print("ac-states: " + str(len(ROWS)) + " lines written to docs/checks/ac-states.log")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
