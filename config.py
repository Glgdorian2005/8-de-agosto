import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(".env")

BASE_DIR = Path(__file__).resolve().parent

# Restaurant/runtime identity
RESTAURANT_NAME = os.getenv("RESTAURANT_NAME", "Super Rico Forestville")
RESTAURANT_TIMEZONE = os.getenv("RESTAURANT_TIMEZONE", "America/New_York")
AGENT_NAME = os.getenv("LIVEKIT_AGENT_NAME", "super-rico-forestville-inbound")
_prompt_path = Path(
    os.getenv(
        "SYSTEM_PROMPT_PATH",
        str(BASE_DIR / "prompts" / "super_rico_forestville_system_prompt.txt"),
    )
)
PROMPT_PATH = _prompt_path if _prompt_path.is_absolute() else BASE_DIR / _prompt_path

DEFAULT_GREETING = os.getenv(
    "DEFAULT_GREETING", "Super Rico Forestville. How may I help you?"
)

# Providers
SONIOX_STT_MODEL = os.getenv("SONIOX_STT_MODEL", "stt-rt-v5")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
AZURE_SPEECH_REGION = os.getenv("AZURE_SPEECH_REGION", "eastus")
AZURE_TTS_VOICE = os.getenv(
    "AZURE_TTS_VOICE", "en-US-AdamMultilingualNeural"
)

# n8n MCP
N8N_MCP_URL = os.getenv("N8N_MCP_URL")
N8N_MCP_BEARER_TOKEN = os.getenv("N8N_MCP_BEARER_TOKEN")
N8N_TOOL_TIMEOUT_SECONDS = float(os.getenv("N8N_TOOL_TIMEOUT_SECONDS", "30"))

MCP_TOOL_TICKET = os.getenv("MCP_TOOL_TICKET", "Call 'Ticket SuperRico'")
MCP_TOOL_PAYMENT_LINK = os.getenv(
    "MCP_TOOL_PAYMENT_LINK", "Call 'PaymentLink SuperRico'"
)
MCP_TOOL_UPSERT_CUSTOMER = os.getenv(
    "MCP_TOOL_UPSERT_CUSTOMER", "Call 'Upsert Customer SuperRico'"
)

# Pre-call customer context
PRECALL_CUSTOMER_CONTEXT_URL = os.getenv("PRECALL_CUSTOMER_CONTEXT_URL")
PRECALL_CUSTOMER_CONTEXT_TIMEOUT_SECONDS = float(
    os.getenv("PRECALL_CUSTOMER_CONTEXT_TIMEOUT_SECONDS", "20")
)

# Telephony
HUMAN_TRANSFER_NUMBER = os.getenv("HUMAN_TRANSFER_NUMBER")


def load_system_prompt() -> str:
    """Load the production prompt exactly as stored on disk."""
    return PROMPT_PATH.read_text(encoding="utf-8")
