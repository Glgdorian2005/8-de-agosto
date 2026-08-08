from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import certifi
from dotenv import load_dotenv
from livekit import agents
from livekit.agents import Agent, AgentServer, AgentSession, room_io
from livekit.plugins import azure, noise_cancellation, openai, silero, soniox

import config
import precall
import telephony
from n8n_mcp_client import N8NMCPClient
from state import CallState, CustomerContext
from tools_forestville import ForestvilleTools

# Keep this before provider clients are created.
os.environ["SSL_CERT_FILE"] = certifi.where()
load_dotenv(".env")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("super-rico.agent")


def _render_value(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        import json

        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _render_prompt(customer: CustomerContext, call_id: str, caller_phone: str | None) -> str:
    prompt = config.load_system_prompt()
    now = datetime.now(ZoneInfo(config.RESTAURANT_TIMEZONE)).strftime("%B %d, %Y, %I:%M %p")
    prompt = prompt.replace(
        '{{ "now" | date: "%B %d, %Y, %I:%M %p", "America/New_York" }}',
        now,
    )

    values = {
        "customer_lookup_done": customer.customer_lookup_done,
        "customer_found": customer.customer_found,
        "customer_phone": customer.customer_phone or caller_phone,
        "customer_name": customer.customer_name,
        "preferred_language": customer.preferred_language,
        "last_order_summary": customer.last_order_summary,
        "favorite_items": customer.favorite_items,
        "order_count": customer.order_count,
        "call_id": customer.call_id or call_id,
    }
    for key, value in values.items():
        prompt = prompt.replace(f"{{{{{key}}}}}", _render_value(value))

    runtime_guardrails = f"""

[LIVEKIT RUNTIME CONTEXT]
This call is running in LiveKit for an inbound Twilio SIP call.
The pre-call customer context has already been attempted by the runtime before this prompt was rendered.
Do not perform or request any customer lookup during the conversation.
Use callable tools named ticket_forestville, payment_link_forestville, transfer_to_human, and end_call_tool.
Ticket Forestville maps to ticket_forestville.
PaymentLink Forestville maps to payment_link_forestville.
Use callId = {customer.call_id or call_id or "use_header_call_id"} unless the caller clearly gives a different valid call identifier.
Use customerPhone = {customer.customer_phone or caller_phone or "null"} when a payment link needs an SMS number.
"""
    return prompt + runtime_guardrails


def _build_stt():
    return soniox.STT(
        params=soniox.STTOptions(
            model=config.SONIOX_STT_MODEL,
            language_hints=["en", "es"],
            enable_language_identification=True,
        )
    )


def _build_llm():
    responses = getattr(openai, "responses", None)
    if responses is not None:
        return responses.LLM(model=config.OPENAI_MODEL)
    return openai.LLM(model=config.OPENAI_MODEL)


def _build_tts():
    return azure.TTS(
        speech_region=config.AZURE_SPEECH_REGION,
        voice=config.AZURE_TTS_VOICE,
    )


class SuperRicoForestvilleAgent(Agent):
    def __init__(self, instructions: str, tools: list) -> None:
        super().__init__(
            instructions=instructions,
            tools=tools,
        )


server = AgentServer()


@server.rtc_session(agent_name=config.AGENT_NAME)
async def entrypoint(ctx: agents.JobContext):
    logger.info("Starting inbound Forestville agent for room %s", ctx.room.name)

    await ctx.connect()
    try:
        await asyncio.wait_for(ctx.wait_for_participant(), timeout=8)
    except Exception:
        logger.warning("No remote participant detected before pre-call lookup; continuing.")

    call_id, caller_phone, called_number = telephony.infer_call_identity(ctx)
    customer = await precall.fetch_customer_context(call_id, caller_phone)
    if customer.call_id:
        call_id = customer.call_id

    state = CallState(
        call_id=call_id,
        room_name=ctx.room.name,
        caller_phone=caller_phone,
        called_number=called_number,
        customer=customer,
    )

    mcp_client = N8NMCPClient()
    forestville_tools = ForestvilleTools(ctx, state, mcp_client)
    instructions = _render_prompt(customer, call_id, caller_phone)

    session = AgentSession(
        vad=silero.VAD.load(),
        stt=_build_stt(),
        llm=_build_llm(),
        tts=_build_tts(),
        max_tool_steps=4,
    )

    await session.start(
        room=ctx.room,
        agent=SuperRicoForestvilleAgent(
            instructions=instructions,
            tools=forestville_tools.as_list(),
        ),
        room_options=room_io.RoomOptions(
            audio_input=room_io.AudioInputOptions(
                noise_cancellation=noise_cancellation.BVCTelephony(),
            ),
        ),
    )

    await session.generate_reply(
        instructions=(
            f"Greet the caller exactly with: {config.DEFAULT_GREETING} "
            "Then listen for how you can help. Keep it brief."
        )
    )


if __name__ == "__main__":
    agents.cli.run_app(server)
