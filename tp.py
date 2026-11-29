"""Manual verification for the graph's MCP-backed ad-hoc route."""

from app.graph import graph


config = {
    "configurable": {
        "thread_id": "adhoc-mcp-test",
    }
}

result = graph.invoke(
    {
        "user_message": (
            "Which five stores had the most no-shows on 2026-04-22?"
        )
    },
    config=config,
)

print("Intent:", result["parsed"]["intent"])
print("Tools:", result["tool_output"]["tools_called"])
print()
print(result["reply"])