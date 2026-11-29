"""Inspect parsed intent and routing for the five-turn conversation."""

from app.graph import build_graph


graph = build_graph()
config = {
    "configurable": {
        "thread_id": "diagnostic-conversation",
    }
}

questions = [
    "How did Bangalore do on 2026-04-22?",
    "Why did STORE 1 underperform that day?",
    "Walk me through the morning hours at STORE 1.",
    "What about STORE 8?",
    "How did STORE 9 do?",
]

for number, question in enumerate(questions, start=1):
    result = graph.invoke(
        {"user_message": question},
        config=config,
    )

    print(f"\n--- Turn {number} ---")
    print("Question:", question)
    print("Parsed:", result.get("parsed"))
    print("Context:", result.get("context"))
    print("Resolved:", result.get("resolved"))
    print("Tools:", result["tool_output"].get("tools_called"))
    print("Tool output:", result["tool_output"]["markdown"][:300])