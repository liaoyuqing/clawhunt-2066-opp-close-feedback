"""Payload builders and small helpers shared by the test modules."""
from __future__ import annotations

from uuid import uuid4

#: Tenant the requests are sent on.  The company_pair fixture overwrites it with
#: the organisation the seeded companies belong to; the default keeps the plain
#: payload-validation tests free of tenant noise.
CURRENT_TENANT: dict[str, str] = {"org_id": str(uuid4()), "site_id": str(uuid4())}


def tenant_headers(org_id=None, site_id=None) -> dict[str, str]:
    """Headers that carry the caller's organisation and site."""
    return {
        "X-Org-Id": str(org_id if org_id is not None else CURRENT_TENANT["org_id"]),
        "X-Site-Id": str(site_id if site_id is not None else CURRENT_TENANT["site_id"]),
    }


def deal_payload(**overrides) -> dict:
    """Return a valid deal payload, with the given overrides applied."""
    payload = {
        "outcome": "deal",
        "deal_cents": 128000,
        "feedback_a": 5,
        "feedback_b": 4,
        "summary": "双方就年度场地与资源对接达成合作",
    }
    payload.update(overrides)
    return payload


def no_deal_payload(**overrides) -> dict:
    """Return a valid no_deal payload, with the given overrides applied."""
    payload = {
        "outcome": "no_deal",
        "lost_reason": "价格不合适",
        "feedback_a": 3,
        "feedback_b": None,
        "summary": "报价高于候选方预算，本轮未能成交",
    }
    payload.update(overrides)
    return payload


def close(client, opportunity_id, payload, headers=None):
    """POST a close request and return the response."""
    return client.post(
        "/api/opps/" + str(opportunity_id) + "/close",
        json=payload,
        headers=tenant_headers() if headers is None else headers,
    )


def reopen(client, opportunity_id, headers=None):
    """POST a reopen request and return the response."""
    return client.post(
        "/api/opps/" + str(opportunity_id) + "/reopen",
        headers=tenant_headers() if headers is None else headers,
    )
