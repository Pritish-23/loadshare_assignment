"""Phase 0 check: run one SELECT query through the SQLite MCP server."""

import asyncio
import sys
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient


PROJECT_ROOT = Path(__file__).resolve().parent
DATABASE_PATH = PROJECT_ROOT / "data" / "loadshare_mcp.sqlite"


async def main() -> None:
    """Connect to the MCP server and invoke only its read_query tool."""
    server_executable = (
        Path(sys.executable).parent / "mcp-server-sqlite.exe"
    )

    client = MultiServerMCPClient(
        {
            "sqlite": {
                "command": str(server_executable),
                "args": [
                    "--db-path",
                    str(DATABASE_PATH),
                ],
                "transport": "stdio",
            }
        }
    )

    all_tools = await client.get_tools()

    # This is a deliberate safety boundary: the LLM will receive only
    # read_query, never write_query, create_table, or append_insight.
    read_query_tool = next(
        tool for tool in all_tools if tool.name == "read_query"
    )

    result = await read_query_tool.ainvoke(
        {
            "query": """
                SELECT
                    city,
                    SUM(total_orders) AS total_orders
                FROM quick_commerce_orders_gold
                GROUP BY city
                ORDER BY total_orders DESC
                LIMIT 3
            """
        }
    )

    print("MCP query result:")
    print(result)


if __name__ == "__main__":
    asyncio.run(main())