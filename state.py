from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CustomerContext:
    customer_lookup_done: bool = False
    customer_found: bool = False
    customer_phone: str | None = None
    customer_name: str | None = None
    preferred_language: str | None = None
    last_order_summary: str | None = None
    favorite_items: list[str] = field(default_factory=list)
    order_count: int | None = None
    call_id: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class CallState:
    call_id: str
    room_name: str
    caller_phone: str | None = None
    called_number: str | None = None
    customer: CustomerContext = field(default_factory=CustomerContext)
    final_action_chosen: str | None = None
    final_tool_already_called: bool = False
    final_ledger_fingerprint: str | None = None
    memory_save_attempted: bool = False
    memory_save_succeeded: bool = False
    link_resend_attempted: bool = False
    transfer_attempted: bool = False
    end_call_requested: bool = False

    def effective_phone(self) -> str | None:
        return self.customer.customer_phone or self.caller_phone

    def can_run_final_tool(self, action: str, ledger_fingerprint: str | None) -> bool:
        if not ledger_fingerprint:
            return not self.final_tool_already_called
        if self.final_tool_already_called and self.final_ledger_fingerprint == ledger_fingerprint:
            return False
        if self.final_action_chosen and self.final_action_chosen != action:
            return False
        return True

    def mark_final_tool_started(self, action: str, ledger_fingerprint: str | None) -> None:
        self.final_action_chosen = action
        self.final_tool_already_called = True
        self.final_ledger_fingerprint = ledger_fingerprint
