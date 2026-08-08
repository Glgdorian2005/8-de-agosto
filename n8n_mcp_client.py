from __future__ import annotations

import json
import logging
from datetime import timedelta
from typing import Any

import httpx

import config
from logging_utils import redact_data

logger = logging.getLogger("super-rico.mcp")


class MCPToolError(RuntimeError):
    pass


def _json_from_text(text: str) -> Any:
    stripped = text.strip()
    if not stripped:
        return None
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(stripped[start : end + 1])
            except json.JSONDecodeError:
                return stripped
        return stripped


def _extract_result_payload(result: Any) -> Any:
    structured = getattr(result, "structuredContent", None)
    if structured is not None:
        return structured

    content = getattr(result, "content", None) or []
    parsed_parts: list[Any] = []
    for block in content:
        text = getattr(block, "text", None)
        if text is not None:
            parsed_parts.append(_json_from_text(text))

    if len(parsed_parts) == 1:
        return parsed_parts[0]
    if parsed_parts:
        return parsed_parts
    return result


class N8NMCPClient:
    def __init__(self) -> None:
        self.url = config.N8N_MCP_URL
        self.bearer_token = config.N8N_MCP_BEARER_TOKEN
        self.timeout_seconds = config.N8N_TOOL_TIMEOUT_SECONDS

    def _headers(self) -> dict[str, str]:
        if not self.bearer_token:
            raise MCPToolError("N8N_MCP_BEARER_TOKEN is not configured.")
        return {"Authorization": f"Bearer {self.bearer_token}"}

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> Any:
        if not self.url:
            raise MCPToolError("N8N_MCP_URL is not configured.")

        try:
            from mcp import ClientSession
            from mcp.client.streamable_http import streamable_http_client
        except Exception as exc:
            raise MCPToolError("The mcp Python package is required for n8n MCP tools.") from exc

        try:
            async with httpx.AsyncClient(headers=self._headers(), timeout=self.timeout_seconds) as http_client:
                async with streamable_http_client(self.url, http_client=http_client) as (
                    read_stream,
                    write_stream,
                    _,
                ):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        result = await session.call_tool(
                            tool_name,
                            arguments=arguments,
                            read_timeout_seconds=timedelta(seconds=self.timeout_seconds),
                        )
        except Exception as exc:
            logger.error("MCP tool transport failed for %s: %s", tool_name, exc)
            raise MCPToolError(f"{tool_name} failed") from exc

        if getattr(result, "isError", False):
            logger.error("MCP tool reported error for %s: %s", tool_name, redact_data(_extract_result_payload(result)))
            raise MCPToolError(f"{tool_name} returned an error")

        payload = _extract_result_payload(result)
        logger.info("MCP tool %s returned: %s", tool_name, redact_data(payload))
        return payload


def assert_ok_response(payload: Any, success_key: str) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise MCPToolError("MCP tool returned an invalid response.")
    if payload.get(success_key) is not True:
        raise MCPToolError("MCP tool did not return a successful response.")
    return payload
