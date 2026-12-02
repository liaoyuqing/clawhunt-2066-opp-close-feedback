"""Shared fixtures of the opportunity close test suite.

The suite runs against a real PostgreSQL 16 instance, because the schema uses
the UUID, timestamptz and unique constraint features the deployment relies on.
The connection string is read from OPPCLOSE_TEST_DATABASE_URL; there is no
fallback value in the repository.
"""
from __future__ import annotations

import os
import sys
import pathlib
from datetime import timedelta
from uuid import uuid4

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TEST_URL = os.environ.get("OPPCLOSE_TEST_DATABASE_URL", "").strip()
if not TEST_URL:
    raise RuntimeError(
        "OPPCLOSE_TEST_DATABASE_URL is required to run the test suite; "
        "point it at a PostgreSQL 16 database prepared with scripts/prepare_db.py"
    )

# The application reads the same variable names it uses in production, so the
# suite exercises the real configuration path.  The reopen window is pinned to
# the value the requirement names, which keeps the 89 and 91 day boundary cases
# deterministic whatever the reviewer has in their shell.
os.environ["OPPCLOSE_DATABASE_URL"] = TEST_URL
os.environ["OPPCLOSE_HOLD_WINDOW_DAYS"] = "90"
os.environ["OPPCLOSE_CRM_MODE"] = "stub"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.main import create_app
from app.models import Base, Company, DemandItem, Opportunity, utcnow

engine = create_engine(TEST_URL, future=True)
SessionFactory = sessionmaker(bind=engine, future=True, expire_on_commit=False)

TRUNCATE_ORDER = (
    "company_timeline_entry",
    "company_relation",
    "company_performance_stat",
    "deal_record",
    "demand_item",
    "opportunity",
    "company",
)


@pytest.fixture(scope="session", autouse=True)
def schema() -> None:
    """Create the schema once for the whole session."""
    Base.metadata.create_all(engine)
    yield


@pytest.fixture(autouse=True)
def clean_tables() -> None:
    """Truncate every business table before each test."""
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE " + ", ".join(TRUNCATE_ORDER) + " RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture()
def session() -> Session:
    """Yield a session for direct database assertions."""
    session = SessionFactory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def app():
    """Build a fresh application instance for one test."""
    application = create_app()
    return application


@pytest.fixture()
def client(app) -> TestClient:
    """Return a test client bound to the fresh application."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def company_pair(session: Session) -> dict:
    """Insert a requesting company and a candidate company."""
    org_id = uuid4()
    site_id = uuid4()
    requester = Company(org_id=org_id, site_id=site_id, name="需求方企业甲", created_by="fixture")
    candidate = Company(org_id=org_id, site_id=site_id, name="候选方企业乙", created_by="fixture")
    session.add_all([requester, candidate])
    session.commit()
    from helpers import CURRENT_TENANT

    CURRENT_TENANT.update({"org_id": str(org_id), "site_id": str(site_id)})
    return {
        "org_id": org_id,
        "site_id": site_id,
        "requester_id": requester.id,
        "candidate_id": candidate.id,
    }


def _make_opportunity(
    session: Session,
    pair: dict,
    status: str = "open",
    on_hold_days: int | None = None,
    demand_status: str = "matching",
) -> tuple[Opportunity, DemandItem]:
    """Insert one opportunity with its demand item."""
    on_hold_at = None
    if on_hold_days is not None:
        on_hold_at = utcnow() - timedelta(days=on_hold_days)
    opportunity = Opportunity(
        org_id=pair["org_id"],
        site_id=pair["site_id"],
        status=status,
        stage="matching",
        requester_company_id=pair["requester_id"],
        candidate_company_id=pair["candidate_id"],
        on_hold_at=on_hold_at,
        created_by="fixture",
    )
    session.add(opportunity)
    session.flush()
    demand_item = DemandItem(
        org_id=pair["org_id"],
        site_id=pair["site_id"],
        opportunity_id=opportunity.id,
        status=demand_status,
        created_by="fixture",
    )
    session.add(demand_item)
    session.commit()
    return opportunity, demand_item


@pytest.fixture()
def open_opp(session: Session, company_pair: dict) -> tuple[Opportunity, DemandItem]:
    """An opportunity that is open and closeable."""
    return _make_opportunity(session, company_pair)


@pytest.fixture()
def held_opp(session: Session, company_pair: dict) -> tuple[Opportunity, DemandItem]:
    """An opportunity that has been on hold for 89 days."""
    return _make_opportunity(session, company_pair, status="on_hold", on_hold_days=89)


@pytest.fixture()
def stale_held_opp(session: Session, company_pair: dict) -> tuple[Opportunity, DemandItem]:
    """An opportunity that has been on hold for 91 days."""
    return _make_opportunity(session, company_pair, status="on_hold", on_hold_days=91)


@pytest.fixture()
def closed_opp(session: Session, company_pair: dict) -> tuple[Opportunity, DemandItem]:
    """An opportunity that is already closed."""
    return _make_opportunity(session, company_pair, status="closed", demand_status="deal")

