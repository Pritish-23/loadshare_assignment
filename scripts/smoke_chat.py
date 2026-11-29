"""Run a realistic multi-turn smoke test against the RCA agent."""

from app.graph import graph


def print_turn(number: int, question: str, result: dict) -> None:
    """Print the key graph decisions and the final reply for one chat turn."""
    tool_output = result.get("tool_output", {})

    print("\n" + "=" * 72)
    print(f"Turn {number}: {question}")
    print("-" * 72)
    print("Parsed intent:", result.get("parsed", {}).get("intent"))
    print("Resolved:", result.get("resolved", {}))
    print("Tools called:", tool_output.get("tools_called", []))
    print("-" * 72)
    print(result["reply"])


def main() -> None:
    """Run city, store, drill-down, context-switch, and MCP paths."""
    config = {
        "configurable": {
            "thread_id": "smoke-chat-session",
        }
    }

    questions = [
        "How did Bangalore do on 2026-04-22?",
        "Why did STORE 1 underperform that day?",
        "Walk me through the morning hours at STORE 1.",
        "What about STORE 8?",
        "How did STORE 9 do?",
        "Which five stores had the most no-shows on 2026-04-22?",
    ]

    for number, question in enumerate(questions, start=1):
        result = graph.invoke(
            {"user_message": question},
            config=config,
        )
        print_turn(number, question, result)


if __name__ == "__main__":
    main()