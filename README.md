# Super Rico Forestville LiveKit Inbound Agent

Inbound restaurant phone agent for Super Rico Forestville.

## Runtime Flow

```text
Twilio Elastic SIP Trunking
-> LiveKit SIP / dispatch rule
-> LiveKit Python agent
-> pre-call customer context webhook
-> Soniox STT
-> OpenAI gpt-4o-mini
-> Azure Speech Adam Multilingual TTS
-> n8n MCP tools for Ticket, PaymentLink, and customer memory
```

The customer lookup is not an LLM tool. It runs before the first greeting and the call continues without memory if the lookup fails or times out.

## Required Environment

Copy `.env.example` to `.env` and fill the real values locally. Do not commit `.env`.

Important variables:

- `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`
- `OPENAI_API_KEY`
- `SONIOX_API_KEY`
- `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION`
- `N8N_MCP_URL`, `N8N_MCP_BEARER_TOKEN`
- `PRECALL_CUSTOMER_CONTEXT_URL`
- `HUMAN_TRANSFER_NUMBER` when SIP REFER transfer is ready

## Run

```powershell
python agent.py start
```

The LiveKit SIP inbound trunk and dispatch rule must point to:

```text
super-rico-forestville-inbound
```

## Production Notes

- The prompt lives in `prompts/super_rico_forestville_system_prompt.txt`.
- `Ticket Forestville` maps to MCP tool `Call 'Ticket SuperRico'`.
- `PaymentLink Forestville` maps to MCP tool `Call 'PaymentLink SuperRico'`.
- `Upsert Customer Forestville` maps to MCP tool `Call 'Upsert Customer SuperRico'`.
- `Lookup Customer` is intentionally not exposed to the LLM in this migration.
- The old outbound scripts and dashboard remain in the repo but are not part of the inbound production path.
