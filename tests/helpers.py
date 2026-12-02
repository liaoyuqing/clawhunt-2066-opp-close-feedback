"""Payload builders and small helpers shared by the test modules."""
from __future__ import annotations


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


def close(client, opportunity_id, payload):
    """POST a close request and return the response."""
    return client.post("/api/opps/" + str(opportunity_id) + "/close", json=payload)


def reopen(client, opportunity_id):
    """POST a reopen request and return the response."""
    return client.post("/api/opps/" + str(opportunity_id) + "/reopen")
