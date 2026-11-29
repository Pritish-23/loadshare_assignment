"""Read-only SQLite MCP access for open-ended operational questions."""

import asyncio
import re
import sys
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SQLITE_DATABASE_PATH = PROJECT_ROOT / "data" / "loadshare_mcp.sqlite"


def is_safe_select_query(query: str) -> bool:
    """Allow one SELECT statement and reject write or multi-statement SQL."""
    normalized = query.strip()

    if not normalized:
        return False

    # A semicolon is allowed only as the final character.
    if ";" in normalized[:-1]:
        return False

    normalized = normalized.rstrip(";").strip()

    # SQLite's write-capable MCP tools are never exposed, but this guard also
    # prevents a malicious or mistaken query from using write SQL through
    # read_query if server behavior changes.
    return bool(re.match(r"^select\b", normalized, flags=re.IGNORECASE))


async def run_read_only_query(query: str) -> str:
    """Run a verified SELECT query through the external SQLite MCP server."""
    if not is_safe_select_query(query):
        raise ValueError("Only one read-only SELECT query is allowed.")

    server_executable = (
        Path(sys.executable).parent / "mcp-server-sqlite.exe"
    )

    client = MultiServerMCPClient(
        {
            "sqlite": {
                "command": str(server_executable),
                "args": [
                    "--db-path",
                    str(SQLITE_DATABASE_PATH),
                ],
                "transport": "stdio",
            }
        }
    )

    tools = await client.get_tools()

    # The installed server advertises write_query, create_table, and
    # append_insight too. We deliberately select only read_query.
    read_query_tool = next(
        tool for tool in tools if tool.name == "read_query"
    )

    result = await read_query_tool.ainvoke({"query": query})

    # The MCP server returns LangChain content blocks. For this server, the
    # first block contains text representing the returned SQLite rows.
    return result[0]["text"]


def run_read_only_query_sync(query: str) -> str:
    """Synchronous wrapper for the current synchronous LangGraph nodes."""
    return asyncio.run(run_read_only_query(query))