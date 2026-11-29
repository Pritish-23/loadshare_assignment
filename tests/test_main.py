"""Tests for the FastAPI web boundary."""

from fastapi.testclient import TestClient

from app.main import app


class FakeGraph:
    """Small graph double that records how the API invokes it."""

    def __init__(self) -> None:
        self.received_state: dict | None = None
        self.received_config: dict | None = None

    def invoke(self, state: dict, config: dict) -> dict:
        """Return a representative graph result without an LLM call."""
        self.received_state = state
        self.received_config = config

        return {
            "reply": "Deterministic response",
            "parsed": {"intent": "city_summary"},
            "resolved": {
                "city": "bangalore",
                "date": "2026-04-22",
            },
            "tool_output": {
                "tools_called": ["city_summary"],
                "resolved_entities": {
                    "city": "bangalore",
                    "city_display_name": "Bangalore",
                    "date": "2026-04-22",
                },
            },
        }


def test_frontend_route_serves_chat_page() -> None:
    """The root route returns the static chat page."""
    client = TestClient(app)

    response = client.get("/")

    assert response.status_code == 200
    assert "Delivery Operations RCA Agent" in response.text


def test_chat_endpoint_invokes_graph_with_session_id(
    monkeypatch,
) -> None:
    """The HTTP session ID becomes the LangGraph thread ID."""
    fake_graph = FakeGraph()
    monkeypatch.setattr("app.main.graph", fake_graph)

    client = TestClient(app)

    response = client.post(
        "/chat",
        json={
            "session_id": "browser-session-123",
            "message": "How did Bangalore do?",
        },
    )

    assert response.status_code == 200
    assert fake_graph.received_state == {
        "user_message": "How did Bangalore do?",
    }
    assert fake_graph.received_config == {
        "configurable": {
            "thread_id": "browser-session-123",
        }
    }

    assert response.json() == {
        "reply": "Deterministic response",
        "debug": {
            "intent": "city_summary",
            "resolved_entities": {
                "city": "bangalore",
                "city_display_name": "Bangalore",
                "date": "2026-04-22",
            },
            "tools_called": ["city_summary"],
        },
    }


def test_chat_endpoint_rejects_empty_message() -> None:
    """Invalid input is rejected before it reaches the graph."""
    client = TestClient(app)

    response = client.post(
        "/chat",
        json={
            "session_id": "browser-session-123",
            "message": "",
        },
    )

    assert response.status_code == int("422")