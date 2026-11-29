"""FastAPI application for the conversational delivery-operations RCA agent."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.graph import graph


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_PATH = PROJECT_ROOT / "frontend" / "index.html"

app = FastAPI(
    title="Loadshare Delivery Operations RCA Agent",
)


class ChatRequest(BaseModel):
    """Request body sent by the browser for one chat turn."""

    session_id: str = Field(
        min_length=1,
        description="Unique browser-session identifier used as LangGraph thread_id.",
    )
    message: str = Field(
        min_length=1,
        description="User's chat message.",
    )


class ChatResponse(BaseModel):
    """Reply and explainable execution metadata returned to the browser."""

    reply: str
    debug: dict


@app.get("/")
def serve_frontend() -> FileResponse:
    """Serve the single static chat page."""
    if not FRONTEND_PATH.exists():
        raise HTTPException(
            status_code=500,
            detail="Frontend file is missing.",
        )

    return FileResponse(FRONTEND_PATH)


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    """Run one LangGraph turn within the browser's chat session."""
    config = {
        "configurable": {
            "thread_id": request.session_id,
        }
    }

    result = graph.invoke(
        {"user_message": request.message},
        config=config,
    )

    tool_output = result.get("tool_output", {})

    return ChatResponse(
        reply=result["reply"],
        debug={
            "intent": result.get("parsed", {}).get("intent"),
            "resolved_entities": tool_output.get(
                "resolved_entities",
                result.get("resolved", {}),
            ),
            "tools_called": tool_output.get("tools_called", []),
        },
    )