from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from livekit import agents
from livekit.agents import function_tool

import config
import telephony
from n8n_mcp_client import MCPToolError, N8NMCPClient, assert_ok_response
from schemas import FinalOrderPayload, UpsertCustomerPayload
from state import CallState

logger = logging.getLogger("super-rico.tools")


def _fingerprint(data: dict[str, Any]) -> str:
    serialized = json.dumps(data, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _favorite_items(items: list[dict[str, Any]]) -> list[str]:
    favorites: list[str] = []
    for item in items:
        name = item.get("name")
        if name:
            favorites.append(str(name))
    return favorites[:10]


class ForestvilleTools:
    def __init__(self, ctx: agents.JobContext, state: CallState, mcp_client: N8NMCPClient) -> None:
        self.ctx = ctx
        self.state = state
        self.mcp = mcp_client

    async def _try_upsert_customer(
        self,
        final_payload: FinalOrderPayload,
        payment_method: str,
        preferred_language: str,
    ) -> None:
        if self.state.memory_save_attempted:
            return

        customer_phone = final_payload.customerPhone or self.state.effective_phone()
        if not customer_phone:
            return

        try:
            upsert_payload = UpsertCustomerPayload(
                customerPhone=customer_phone,
                customerName=final_payload.customerName,
                preferredLanguage=preferred_language,
                lastOrderSummary=final_payload.customerFacingSummary,
                favoriteItems=_favorite_items([item.model_dump(exclude_none=True) for item in final_payload.items]),
                pickupTime=final_payload.pickupTime,
                paymentMethod=payment_method,  # type: ignore[arg-type]
                items=final_payload.items,
            )
            self.state.memory_save_attempted = True
            response = await self.mcp.call_tool(
                config.MCP_TOOL_UPSERT_CUSTOMER,
                upsert_payload.model_dump(exclude_none=True),
            )
            assert_ok_response(response, "success")
            self.state.memory_save_succeeded = True
        except Exception as exc:
            self.state.memory_save_succeeded = False
            logger.warning("Customer memory save failed after final order: %s", exc)

    @function_tool(
        name="ticket_forestville",
        description=(
            "Create the Super Rico Forestville pay-at-pickup order only after the final workflow gate "
            "is satisfied. Use direct top-level arguments and a non-empty items array using qty."
        ),
    )
    async def ticket_forestville(
        self,
        callId: str,
        customerName: str,
        pickupTime: str,
        quotedSubtotal: str,
        customerFacingSummary: str,
        items: list[dict[str, Any]],
        customerPhone: str | None = None,
        preferredLanguage: str = "English",
        ledgerFingerprint: str | None = None,
    ) -> str:
        payload = FinalOrderPayload(
            callId=callId or self.state.call_id or "use_header_call_id",
            customerPhone=customerPhone or self.state.effective_phone(),
            customerName=customerName,
            pickupTime=pickupTime,
            quotedSubtotal=quotedSubtotal,
            customerFacingSummary=customerFacingSummary,
            items=items,
            ledgerFingerprint=ledgerFingerprint,
        )
        fingerprint = ledgerFingerprint or _fingerprint(payload.workflow_payload(include_phone=False))
        if not self.state.can_run_final_tool("pay_at_pickup", fingerprint):
            return "A final order workflow has already been called for this order. Do not call it again."

        self.state.mark_final_tool_started("pay_at_pickup", fingerprint)
        try:
            response = await self.mcp.call_tool(
                config.MCP_TOOL_TICKET,
                payload.workflow_payload(include_phone=False),
            )
            assert_ok_response(response, "ok")
        except Exception as exc:
            self.state.final_tool_already_called = False
            self.state.final_action_chosen = None
            self.state.final_ledger_fingerprint = None
            if isinstance(exc, MCPToolError):
                logger.warning("Ticket workflow failed: %s", exc)
            raise

        await self._try_upsert_customer(payload, "pay_at_pickup", preferredLanguage)
        return (
            "Ticket Forestville succeeded. The customer can pay at pickup. "
            "Now give the configured customer-facing success closeout and then call end_call_tool."
        )

    @function_tool(
        name="payment_link_forestville",
        description=(
            "Create and send the Super Rico Forestville Square payment link by SMS only after the final "
            "workflow gate is satisfied. Use direct top-level arguments and a non-empty items array using qty."
        ),
    )
    async def payment_link_forestville(
        self,
        callId: str,
        customerPhone: str,
        customerName: str,
        pickupTime: str,
        quotedSubtotal: str,
        customerFacingSummary: str,
        items: list[dict[str, Any]],
        preferredLanguage: str = "English",
        ledgerFingerprint: str | None = None,
    ) -> str:
        payload = FinalOrderPayload(
            callId=callId or self.state.call_id or "use_header_call_id",
            customerPhone=customerPhone or self.state.effective_phone(),
            customerName=customerName,
            pickupTime=pickupTime,
            quotedSubtotal=quotedSubtotal,
            customerFacingSummary=customerFacingSummary,
            items=items,
            ledgerFingerprint=ledgerFingerprint,
        )
        fingerprint = ledgerFingerprint or _fingerprint(payload.workflow_payload(include_phone=True))
        resend_same_link = (
            self.state.final_action_chosen == "payment_link"
            and self.state.final_tool_already_called
            and self.state.final_ledger_fingerprint == fingerprint
            and not self.state.link_resend_attempted
        )
        if not resend_same_link and not self.state.can_run_final_tool("payment_link", fingerprint):
            return "A final order workflow has already been called for this order. Do not call it again."

        if resend_same_link:
            self.state.link_resend_attempted = True
        self.state.mark_final_tool_started("payment_link", fingerprint)
        try:
            response = await self.mcp.call_tool(
                config.MCP_TOOL_PAYMENT_LINK,
                payload.workflow_payload(include_phone=True),
            )
            assert_ok_response(response, "ok")
        except Exception as exc:
            self.state.final_tool_already_called = False
            self.state.final_action_chosen = None
            self.state.final_ledger_fingerprint = None
            if isinstance(exc, MCPToolError):
                logger.warning("PaymentLink workflow failed: %s", exc)
            raise

        await self._try_upsert_customer(payload, "payment_link", preferredLanguage)
        return (
            "PaymentLink Forestville succeeded and the SMS link workflow reported success. "
            "Ask the caller whether they received the link. Do not say the order is paid."
        )

    @function_tool(
        name="transfer_to_human",
        description="Transfer the caller to a human only for the escalation cases in the system prompt.",
    )
    async def transfer_to_human(self) -> str:
        return await telephony.transfer_to_human(self.ctx, self.state)

    @function_tool(
        name="end_call_tool",
        description="End the LiveKit call after the final customer-facing message has been spoken.",
    )
    async def end_call_tool(self) -> str:
        return await telephony.end_call(self.ctx, self.state)

    def as_list(self) -> list[Any]:
        return [
            self.ticket_forestville,
            self.payment_link_forestville,
            self.transfer_to_human,
            self.end_call_tool,
        ]
