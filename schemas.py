from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Side(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    qty: int = Field(default=1, ge=1)
    alias_key: str | None = None


class OrderItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    qty: int = Field(default=1, ge=1)
    sides: list[Side] = Field(default_factory=list)
    modifiers: list[Side] = Field(default_factory=list)
    alias_key: str | None = None
    notes: str = ""

    @field_validator("sides", "modifiers", mode="before")
    @classmethod
    def normalize_choice_list(cls, value: Any) -> list[Any]:
        if value is None:
            return []
        if not isinstance(value, list):
            return value
        normalized: list[Any] = []
        for item in value:
            if isinstance(item, str):
                normalized.append({"name": item, "qty": 1})
            else:
                normalized.append(item)
        return normalized

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("item name is required")
        return value


class FinalOrderPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    callId: str = "use_header_call_id"
    customerPhone: str | None = None
    customerName: str
    pickupTime: str
    quotedSubtotal: str
    customerFacingSummary: str
    items: list[OrderItem]
    ledgerFingerprint: str | None = None

    @field_validator("items")
    @classmethod
    def items_must_not_be_empty(cls, value: list[OrderItem]) -> list[OrderItem]:
        if not value:
            raise ValueError("items must not be empty")
        return value

    def workflow_payload(self, include_phone: bool = True) -> dict[str, Any]:
        data = self.model_dump(exclude_none=True, exclude={"ledgerFingerprint"})
        if not include_phone:
            data.pop("customerPhone", None)
        return data


class UpsertCustomerPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customerPhone: str
    customerName: str
    preferredLanguage: str
    lastOrderSummary: str
    favoriteItems: list[str] = Field(default_factory=list)
    pickupTime: str
    paymentMethod: Literal["pay_at_pickup", "payment_link"]
    items: list[OrderItem]

    @field_validator("items")
    @classmethod
    def items_must_not_be_empty(cls, value: list[OrderItem]) -> list[OrderItem]:
        if not value:
            raise ValueError("items must not be empty")
        return value
