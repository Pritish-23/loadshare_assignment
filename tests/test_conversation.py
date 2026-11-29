"""Scripted multi-turn smoke test for the conversational graph."""

from app.graph import build_graph


def test_five_turn_contextual_conversation() -> None:
    """The graph preserves date and hour context across store switches."""
    graph = build_graph()
    config = {
        "configurable": {
            "thread_id": "automated-conversation-test",
        }
    }

    questions = [
        "How did Bangalore do on 2026-04-22?",
        "Why did STORE 1 underperform that day?",
        "Walk me through the morning hours at STORE 1.",
        "What about STORE 8?",
        "How did STORE 9 do?",
    ]

    results = [
        graph.invoke({"user_message": question}, config=config)
        for question in questions
    ]

    first, second, third, fourth, fifth = results

    assert first["parsed"]["intent"] == "city_summary"
    assert first["tool_output"]["tools_called"] == ["city_summary"]

    assert second["tool_output"]["tools_called"] == ["store_rca"]
    assert second["context"]["date"] == "2026-04-22"

    assert third["context"]["hour_start"] == 5
    assert third["context"]["hour_end"] == 11
    assert third["tool_output"]["tools_called"] == ["store_rca"]

    assert fourth["context"]["hour_start"] == 5
    assert fourth["context"]["hour_end"] == 11
    assert fourth["tool_output"]["resolved_entities"]["store"] == "STORE_008"

    assert fifth["tool_output"]["resolved_entities"]["store"] == "STORE_009"
    assert fifth["context"]["date"] == "2026-04-22"