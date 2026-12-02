"""FastAPI application factory of the opportunity close service."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api import router
from app.events import EventBus
from app.integrations.crm import StubCrmClient
from app.services.close import register_subscribers


def _detail(item: dict) -> dict:
    """Flatten one validation error of pydantic into a short record."""
    location = " / ".join(str(part) for part in item.get("loc", [])) or "body"
    return {"field": location, "reason": item.get("msg", "")}


def create_app() -> FastAPI:
    """Build the application with its event bus and CRM port."""
    application = FastAPI(
        title="ClawHunt Opportunity Close API",
        version="1.0.0",
        description=(
            "Opportunity close endpoint with satisfaction write back, "
            "opportunity.closed event publication and CRM timeline write through."
        ),
    )
    event_bus = EventBus()
    register_subscribers(event_bus)
    application.state.event_bus = event_bus
    application.state.crm_client = StubCrmClient()
    application.include_router(router)

    @application.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        """Return the validation failures in the uniform error envelope."""
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "the close request does not satisfy the rules of the ticket",
                    "details": [_detail(item) for item in exc.errors()],
                }
            },
        )

    @application.get("/health", tags=["ops"], summary="Liveness probe")
    def health() -> dict:
        """Return a static liveness payload."""
        return {"status": "ok", "service": "opportunity-close", "version": "1.0.0"}

    return application


app = create_app()
