"""Read-only SQLite MCP access for open-ended operational questions."""

import os
import asyncio
import re
import sys
from pathlib import Path
import sqlite3
import pandas as pd

from langchain_mcp_adapters.client import MultiServerMCPClient


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SQLITE_DATABASE_PATH = PROJECT_ROOT / "data" / "loadshare_mcp.sqlite"
CSV_PATH = PROJECT_ROOT / "data" / "quick_commerce_orders_gold_20260422.csv"
GOLD_TABLE_NAME = "quick_commerce_orders_gold"


def ensure_mcp_database() -> None:
    """Create the local SQLite copy from the CSV when it is missing."""
    if SQLITE_DATABASE_PATH.exists():
        return

    dataframe = pd.read_csv(CSV_PATH)

    connection = sqlite3.connect(SQLITE_DATABASE_PATH)
    try:
        dataframe.to_sql(
            GOLD_TABLE_NAME,
            connection,
            if_exists="replace",
            index=False,
        )
    finally:
        connection.close()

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

    ensure_mcp_database()
    
    if not is_safe_select_query(query):
        raise ValueError("Only one read-only SELECT query is allowed.")

    executable_name = (
        "mcp-server-sqlite.exe"
        if os.name == "nt"
        else "mcp-server-sqlite"
    )

    server_executable = Path(sys.executable).parent / executable_name

    if not server_executable.exists():
        raise FileNotFoundError(
            f"Could not find MCP server executable: {server_executable}"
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