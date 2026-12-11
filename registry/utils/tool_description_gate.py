"""Registration-time check that every tool of an MCP server has a description.

LLM APIs such as Amazon Bedrock reject a whole request when one tool description is
empty (``toolSpec.description`` must have length >= 1), and an MCP client sends every
connected tool in one request. One tool without a description therefore breaks the
session for every other server loaded next to it. This module connects to the server
being registered, lists its tools and reports the ones with an empty or
whitespace-only description.

The check is deliberately one-sided: it only rejects on positive evidence. A server
that cannot be reached, needs per-user credentials the registry does not hold, or
answers too slowly is not rejected, because nothing is known about its tools.
"""

import asyncio
import logging
from typing import Any

from ..common.log_redaction import redact_url
from ..core import mcp_client as mcp_client_service
from ..core.config import settings

logger = logging.getLogger(__name__)


# Offending tool names listed in an error message; the rest are summarised as a count.
MAX_TOOL_NAMES_IN_MESSAGE: int = 20


def find_tools_without_description(
    tools: list[dict[str, Any]],
) -> list[str]:
    """Return the names of tools whose description is missing, empty or whitespace-only.

    Args:
        tools: Tool dicts as returned by the MCP client (``name`` and ``description``).

    Returns:
        Tool names in list order. A tool without a name is reported as ``<unnamed>``.
    """
    missing: list[str] = []
    for tool in tools:
        description = tool.get("description")
        if isinstance(description, str) and description.strip():
            continue
        missing.append(str(tool.get("name") or "<unnamed>"))
    return missing


def describe_missing_descriptions(
    names: list[str],
) -> str:
    """Build the user-facing rejection message for tools without a description."""
    shown = names[:MAX_TOOL_NAMES_IN_MESSAGE]
    listed = ", ".join(f"'{name}'" for name in shown)
    hidden = len(names) - len(shown)
    if hidden > 0:
        listed += f" and {hidden} more"
    noun = "tool has" if len(names) == 1 else "tools have"
    return (
        f"{len(names)} {noun} an empty description: {listed}. "
        "Every tool needs a non-empty description, because LLM APIs such as Amazon Bedrock "
        "reject a request that contains a tool with an empty one, which would break every "
        "session that loads this server. Add a description to each tool and register again."
    )


async def tools_missing_description_for_registration(
    server_entry: dict[str, Any],
) -> list[str]:
    """Connect to the server being registered and list its tools without a description.

    Args:
        server_entry: The server dict about to be stored (credentials already encrypted, which
            is the shape the MCP client expects).

    Returns:
        Names of tools with an empty description; an empty list when the check is off, the
        server has no URL (local stdio), or the tools could not be listed.
    """
    if not settings.require_tool_descriptions:
        return []

    base_url = server_entry.get("proxy_pass_url")
    if not base_url:
        return []

    try:
        tools = await asyncio.wait_for(
            mcp_client_service.get_tools_from_server_with_server_info(base_url, server_entry),
            timeout=settings.tool_description_check_timeout_seconds,
        )
    except TimeoutError:
        logger.warning(
            "Tool description check skipped: tools/list from %s took longer than %.0fs",
            redact_url(base_url),
            settings.tool_description_check_timeout_seconds,
        )
        return []
    except Exception as e:
        logger.warning(
            "Tool description check skipped: could not list tools from %s (%s)",
            redact_url(base_url),
            type(e).__name__,
        )
        return []

    if tools is None:
        logger.info(
            "Tool description check skipped: tools could not be listed from %s",
            redact_url(base_url),
        )
        return []

    missing = find_tools_without_description(tools)
    if missing:
        logger.warning(
            "Tool description check failed for %s: %d of %d tools have no description",
            redact_url(base_url),
            len(missing),
            len(tools),
        )
    return missing
