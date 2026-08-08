from __future__ import annotations

import json
import logging
from typing import Any

import httpx

import config
from logging_utils import redact_data
from state import CustomerContext

logger = logging.getLogger("super-rico.precall")


def _normalize_scalar(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool) or isinstance(value, int):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        lowered = stripped.lower()
        if lowered == "true":
            return True
        if lowered == "false":
            return False
        if lowered in {"null", "undefined", "unknown"}:
            return None
        if stripped.isdigit():
            return int(stripped)
        if stripped.startswith("[") or stripped.startswith("{"):
            try:
                return json.loads(stripped)
            except json.JSONDecodeError:
                return stripped
        return stripped
    return value


def _normalize_values(values: dict[str, Any]) -> dict[str, Any]:
    return {key: _normalize_scalar(value) for key, value in values.items()}


def _context_from_values(values: dict[str, Any], fallback_call_id: str, fallback_phone: str | None) -> CustomerContext:
    favorite_items = values.get("favorite_items") or []
    if isinstance(favorite_items, str):
        favorite_items = [favorite_items]
    if not isinstance(favorite_items, list):
        favorite_items = []

    return CustomerContext(
        customer_lookup_done=bool(values.get("customer_lookup_done")),
        customer_found=bool(values.get("customer_found")),
        customer_phone=values.get("customer_phone") or fallback_phone,
        customer_name=values.get("customer_name"),
        preferred_language=values.get("preferred_language"),
        last_order_summary=values.get("last_order_summary"),
        favorite_items=[str(item) for item in favorite_items],
        order_count=values.get("order_count") if isinstance(values.get("order_count"), int) else None,
        call_id=values.get("call_id") or fallback_call_id,
        raw=values,
    )


def build_precall_payload(call_id: str, caller_phone: str | None) -> dict[str, Any]:
    return {
        "message": {
            "type": "assistant-request",
            "call": {
                "id": call_id,
                "type": "inboundPhoneCall",
                "customer": {"number": caller_phone},
                "status": "ringing",
                "phoneCallProvider": "twilio",
            },
            "customer": {"number": caller_phone},
        }
    }


async def fetch_customer_context(call_id: str, caller_phone: str | None) -> CustomerContext:
    if not config.PRECALL_CUSTOMER_CONTEXT_URL:
        logger.info("Pre-call customer context URL is not configured.")
        return CustomerContext(call_id=call_id, customer_phone=caller_phone)

    payload = build_precall_payload(call_id, caller_phone)
    timeout = config.PRECALL_CUSTOMER_CONTEXT_TIMEOUT_SECONDS

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                config.PRECALL_CUSTOMER_CONTEXT_URL,
                json=payload,
                headers={"Content-Type": "application/json"},
            )
            response.raise_for_status()
            data = response.json()
    except Exception as exc:
        logger.warning("Pre-call lookup failed; continuing without memory: %s", exc)
        return CustomerContext(call_id=call_id, customer_phone=caller_phone)

    values = (
        data.get("assistantOverrides", {})
        .get("variableValues", {})
    )
    if not isinstance(values, dict):
        logger.warning("Pre-call lookup returned invalid shape: %s", redact_data(data))
        return CustomerContext(call_id=call_id, customer_phone=caller_phone)

    normalized = _normalize_values(values)
    logger.info("Pre-call context loaded: %s", redact_data(normalized))
    return _context_from_values(normalized, call_id, caller_phone)
