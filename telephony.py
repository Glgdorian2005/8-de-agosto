from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

from livekit import agents, api

import config
from logging_utils import redact_phone
from state import CallState

logger = logging.getLogger("super-rico.telephony")


def normalize_phone(value: str | None) -> str | None:
    if not value:
        return None
    stripped = value.strip()
    if stripped.startswith("+"):
        return "+" + re.sub(r"\D", "", stripped)
    digits = re.sub(r"\D", "", stripped)
    if len(digits) == 10:
        return f"+1{digits}"
    if len(digits) == 11 and digits.startswith("1"):
        return f"+{digits}"
    return stripped or None


def _json_loads(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    try:
        data = json.loads(value)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _phone_from_attributes(attributes: dict[str, str]) -> str | None:
    candidates = [
        "sip.phoneNumber",
        "sip.phone_number",
        "sip.from",
        "sip.trunkPhoneNumber",
        "caller_phone",
        "phone_number",
    ]
    for key in candidates:
        phone = normalize_phone(attributes.get(key))
        if phone:
            return phone
    return None


def get_first_remote_participant(ctx: agents.JobContext):
    for participant in ctx.room.remote_participants.values():
        return participant
    return None


def infer_call_identity(ctx: agents.JobContext) -> tuple[str, str | None, str | None]:
    metadata = {}
    metadata.update(_json_loads(getattr(ctx.job, "metadata", None)))
    metadata.update(_json_loads(getattr(ctx.room, "metadata", None)))

    participant = get_first_remote_participant(ctx)
    attributes = getattr(participant, "attributes", {}) if participant else {}

    caller_phone = (
        normalize_phone(metadata.get("customer_phone"))
        or normalize_phone(metadata.get("caller_phone"))
        or normalize_phone(metadata.get("phone_number"))
        or _phone_from_attributes(attributes)
    )
    called_number = normalize_phone(metadata.get("called_number"))

    call_id = (
        metadata.get("call_id")
        or attributes.get("sip.callID")
        or attributes.get("sip.callId")
        or getattr(participant, "sid", None)
        or ctx.room.name
    )

    logger.info("Inbound call identity inferred: call=%s caller=%s", call_id, redact_phone(caller_phone))
    return str(call_id), caller_phone, called_number


def get_sip_participant_identity(ctx: agents.JobContext) -> str | None:
    participant = get_first_remote_participant(ctx)
    return getattr(participant, "identity", None) if participant else None


async def transfer_to_human(ctx: agents.JobContext, state: CallState) -> str:
    if state.transfer_attempted:
        return "Transfer was already attempted."

    destination = normalize_phone(config.HUMAN_TRANSFER_NUMBER)
    if not destination:
        return "Human transfer is not configured."

    participant_identity = get_sip_participant_identity(ctx)
    if not participant_identity:
        return "Could not identify the caller for transfer."

    state.transfer_attempted = True
    logger.info("Transferring caller %s to configured human destination.", participant_identity)

    await ctx.api.sip.transfer_sip_participant(
        api.TransferSIPParticipantRequest(
            room_name=ctx.room.name,
            participant_identity=participant_identity,
            transfer_to=destination,
            play_dialtone=False,
        )
    )
    return "Transfer initiated successfully."


async def end_call(ctx: agents.JobContext, state: CallState, delay_seconds: float = 0.75) -> str:
    if state.end_call_requested:
        return "Call ending already requested."
    state.end_call_requested = True
    await asyncio.sleep(delay_seconds)
    ctx.shutdown()
    return "Call ended."
