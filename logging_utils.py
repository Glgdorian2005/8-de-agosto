from __future__ import annotations

import re
from typing import Any


PHONE_RE = re.compile(r"\+?\d[\d\s().-]{7,}\d")


def redact_phone(value: str | None) -> str | None:
    if not value:
        return value
    digits = re.sub(r"\D", "", value)
    if len(digits) < 4:
        return "[phone]"
    return f"[phone:***{digits[-4:]}]"


def redact_text(value: str) -> str:
    return PHONE_RE.sub(lambda match: redact_phone(match.group(0)) or "[phone]", value)


def redact_data(data: Any) -> Any:
    if isinstance(data, str):
        return redact_text(data)
    if isinstance(data, list):
        return [redact_data(item) for item in data]
    if isinstance(data, dict):
        redacted: dict[str, Any] = {}
        for key, value in data.items():
            lowered = key.lower()
            if "phone" in lowered or "number" in lowered:
                redacted[key] = redact_phone(str(value)) if value is not None else None
            else:
                redacted[key] = redact_data(value)
        return redacted
    return data
