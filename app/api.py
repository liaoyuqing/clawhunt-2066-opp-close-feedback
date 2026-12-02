"""HTTP routes of the opportunity close service."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db import get_session_factory
from app.events import EventBus
from app.integrations.crm import StubCrmClient
from app.schemas import CloseRequest
from app.services.close import DomainError, close_opportunity, reopen_opportunity

router = APIRouter(prefix="/api", tags=["opportunity"])


def get_session() -> Session:
    """Yield a database session for one request."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def get_bus(request: Request) -> EventBus:
    """Return the event bus bound to the application."""
    return request.app.state.event_bus


def get_crm_client(request: Request) -> StubCrmClient:
    """Return the CRM port bound to the application."""
    return request.app.state.crm_client


def tenant_scope(request: Request) -> tuple[UUID, UUID]:
    """Resolve the caller's tenant from the request headers.

    Both headers are mandatory: a service that guesses the tenant would let a
    caller reach another organisation's rows by identifier alone.
    """
    raw_org = request.headers.get("X-Org-Id")
    raw_site = request.headers.get("X-Site-Id")
    if not raw_org or not raw_site:
        raise HTTPException(
            status_code=422,
            detail=error_body("tenant_headers_required", "X-Org-Id and X-Site-Id are required"),
        )
    try:
        return UUID(raw_org), UUID(raw_site)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=error_body("tenant_headers_invalid", "X-Org-Id and X-Site-Id must be UUID values"),
        ) from exc


def error_body(code: str, message: str) -> dict:
    """Build the uniform error envelope of the service."""
    return {"error": {"code": code, "message": message}}


@router.post("/opps/{opportunity_id}/close", status_code=200, summary="Close an opportunity")
def close_opportunity_endpoint(
    opportunity_id: UUID,
    payload: CloseRequest,
    request: Request,
    session: Session = Depends(get_session),
    event_bus: EventBus = Depends(get_bus),
    crm_client: StubCrmClient = Depends(get_crm_client),
    scope: tuple[UUID, UUID] = Depends(tenant_scope),
):
    """Close an opportunity and run the closing chain of side effects.

    The body is validated by CloseRequest, so a rule violation of the ticket
    (missing lost_reason for no_deal, fractional or negative deal_cents, a
    satisfaction score outside 1 to 5) is answered with 422 before any write.
    A valid body is answered with 200 and the resulting deal, event and
    timeline state.
    """
    actor = request.headers.get("X-Actor", "workspace-user")
    try:
        outcome = close_opportunity(
            session,
            opportunity_id,
            payload,
            actor,
            event_bus=event_bus,
            crm_client=crm_client,
            scope=scope,
        )
    except DomainError as exc:
        return JSONResponse(status_code=exc.status_code, content=error_body(exc.code, exc.message))
    session.commit()
    return outcome.response.model_dump(mode="json")


@router.post("/opps/{opportunity_id}/reopen", status_code=200, summary="Reopen an opportunity on hold")
def reopen_opportunity_endpoint(
    opportunity_id: UUID,
    request: Request,
    session: Session = Depends(get_session),
    scope: tuple[UUID, UUID] = Depends(tenant_scope),
):
    """Reopen an opportunity that has been on hold within the reopen window."""
    actor = request.headers.get("X-Actor", "workspace-user")
    try:
        opportunity = reopen_opportunity(session, opportunity_id, actor, scope=scope)
    except DomainError as exc:
        return JSONResponse(status_code=exc.status_code, content=error_body(exc.code, exc.message))
    session.commit()
    return {"opportunity_id": str(opportunity.id), "opportunity_status": opportunity.status}
