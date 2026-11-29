"""LangGraph orchestration for the conversational RCA agent."""

from typing import Literal, TypedDict

from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field

from app.llm import get_llm
from app.prompts import (
    ADHOC_SQL_SYSTEM_PROMPT,
    RESPOND_SYSTEM_PROMPT,
    UNDERSTAND_SYSTEM_PROMPT,
)
from app.config import DEFAULT_DATE, HOUR_BUCKETS
from app.data_loader import load_gold_dataframe
from app.tools import run_city_summary, run_store_rca
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from app.mcp_client import run_read_only_query_sync


class ParsedQuestion(BaseModel):
    """Structured interpretation of one user message."""

    intent: Literal[
        "city_summary",
        "store_rca",
        "hour_drilldown",
        "adhoc_query",
        "clarify",
        "chitchat",
    ]
    city: str | None = Field(
        default=None,
        description="City named by the user, if any.",
    )
    store: str | None = Field(
        default=None,
        description="Store name or store ID named by the user, if any.",
    )
    date: str | None = Field(
        default=None,
        description="Date in YYYY-MM-DD format, if explicitly mentioned.",
    )
    hour_start: int | None = Field(
        default=None,
        description="First requested clock hour, from 0 through 23.",
    )
    hour_end: int | None = Field(
        default=None,
        description="Last requested clock hour, from 0 through 23.",
    )
    hour_bucket: str | None = Field(
        default=None,
        description=(
            "Named time bucket such as morning, afternoon, evening, "
            "night, or late night."
        ),
    )
    uses_previous_context: bool = Field(
        default=False,
        description=(
            "True when the request depends on prior conversation context, "
            "such as 'that day' or 'what about the other store'."
        ),
    )

class AdhocSqlQuery(BaseModel):
    """Structured SQL returned by the LLM for the MCP ad-hoc path."""

    query: str = Field(
        description=(
            "One SQLite SELECT statement for the user's ad-hoc data question."
        ),
    )


class AgentState(TypedDict, total=False):
    """State shared between nodes during one chat session."""

    user_message: str
    parsed: dict
    context: dict
    resolved: dict
    clarify: str | None
    tool_output: dict
    reply: str


def understand(state: AgentState) -> dict:
    """Use structured LLM output to classify the current user message."""
    llm = get_llm()
    structured_llm = llm.with_structured_output(ParsedQuestion)

    result = structured_llm.invoke(
        [
            ("system", UNDERSTAND_SYSTEM_PROMPT),
            HumanMessage(content=state["user_message"]),
        ]
    )

    return {"parsed": result.model_dump()}

def resolve_context(state: AgentState) -> dict:
    """Merge parsed entities with prior context and enforce fixed rules."""
    parsed = state["parsed"]
    previous_context = state.get("context", {})

    intent = parsed["intent"]
    city = parsed.get("city") or previous_context.get("city")
    store = parsed.get("store") or previous_context.get("store")

    # If the model identifies a store but is uncertain about the intent, use the
    # deterministic store RCA path rather than dropping the request. This makes
    # follow-ups such as "What about STORE 8?" robust to model variation.
    if intent == "clarify" and parsed.get("store"):
        intent = "store_rca"

    # The plan permits analysis only for the date in the supplied data.
    requested_date = parsed.get("date") or previous_context.get(
        "date",
        DEFAULT_DATE.isoformat(),
    )

    if requested_date != DEFAULT_DATE.isoformat():
        return {
            "clarify": (
                f"Only {DEFAULT_DATE.isoformat()} is available in the "
                "provided dataset."
            )
        }

    hour_start = parsed.get("hour_start")
    hour_end = parsed.get("hour_end")
    hour_bucket = parsed.get("hour_bucket")

    # A named time bucket is a deterministic configuration rule. It wins over
    # numeric ranges guessed by the LLM, as shown by the morning=6 example.
    if hour_bucket:
        normalized_bucket = hour_bucket.strip().lower()

        if normalized_bucket not in HOUR_BUCKETS:
            return {
                "clarify": (
                    f"I do not recognize the time bucket '{hour_bucket}'. "
                    f"Available buckets are: {', '.join(HOUR_BUCKETS)}."
                )
            }

        hour_start, hour_end = HOUR_BUCKETS[normalized_bucket]

    # A store switch such as "What about STORE 2?" keeps the prior window.
    # When no new window or bucket was named, preserve the existing one.
    if (
        parsed.get("uses_previous_context")
        and hour_start is None
        and hour_end is None
    ):
        hour_start = previous_context.get("hour_start")
        hour_end = previous_context.get("hour_end")

    resolved = {
        "intent": intent,
        "city": city,
        "store": store,
        "date": requested_date,
        "hour_start": hour_start,
        "hour_end": hour_end,
    }

    # Save only durable conversational facts. The current message and parsed
    # object are still kept separately in graph state.
    context = {
        "city": city,
        "store": store,
        "date": requested_date,
        "hour_start": hour_start,
        "hour_end": hour_end,
    }

    return {
        "resolved": resolved,
        "context": context,
        "clarify": None,
    }


def generate_adhoc_sql(question: str) -> str:
    """Ask the LLM for one structured, read-only SQLite SELECT query."""
    llm = get_llm()
    structured_llm = llm.with_structured_output(AdhocSqlQuery)

    result = structured_llm.invoke(
        [
            ("system", ADHOC_SQL_SYSTEM_PROMPT),
            HumanMessage(content=question),
        ]
    )

    return result.query


def execute_deterministic_tool(state: AgentState) -> dict:
    """Run the deterministic city or store tool selected by the resolver."""
    if state.get("clarify"):
        return {
            "tool_output": {
                "markdown": state["clarify"],
                "tools_called": [],
            }
        }

    resolved = state["resolved"]
    intent = resolved["intent"]

    # Keeping the data load here is simple and safe for the first version.
    # We can cache it later only if profiling shows a real need.
    dataframe = load_gold_dataframe()

    if intent == "city_summary":
        if not resolved["city"]:
            return {
                "tool_output": {
                    "markdown": "Please tell me which city to analyse.",
                    "tools_called": [],
                }
            }

        result = run_city_summary(
            dataframe,
            city_text=resolved["city"],
            analysis_date=resolved["date"],
        )

        return {
            "tool_output": {
                "markdown": result["markdown"],
                "tools_called": ["city_summary"],
                "resolved_entities": result["resolved_entities"],
            }
        }

    if intent in {"store_rca", "hour_drilldown"}:
        if not resolved["store"]:
            return {
                "tool_output": {
                    "markdown": "Please tell me which store to analyse.",
                    "tools_called": [],
                }
            }

        result = run_store_rca(
            dataframe,
            store_text=resolved["store"],
            analysis_date=resolved["date"],
            hour_start=resolved["hour_start"],
            hour_end=resolved["hour_end"],
        )

        return {
            "tool_output": {
                "markdown": result["markdown"],
                "tools_called": ["store_rca"],
                "resolved_entities": result["resolved_entities"],
            }
        }

    if intent == "adhoc_query":
        try:
            query = generate_adhoc_sql(state["user_message"])
            rows = run_read_only_query_sync(query)
        except ValueError as error:
            return {
                "tool_output": {
                    "markdown": (
                        "I could not safely run that ad-hoc data query: "
                        f"{error}"
                    ),
                    "tools_called": [],
                }
            }

        markdown = (
            "## Ad-hoc query result\n\n"
            f"Question: {state['user_message']}\n\n"
            "Executed through the read-only SQLite MCP tool:\n\n"
            "```sql\n"
            f"{query}\n"
            "```\n\n"
            f"{rows}"
        )

        return {
            "tool_output": {
                "markdown": markdown,
                "tools_called": ["mcp_sql_read_query"],
                "resolved_entities": {
                    "date": resolved["date"],
                },
            }
        }

    return {
        "tool_output": {
            "markdown": (
                "I can help analyse a city or store's OR2A performance. "
                "Try asking about Bangalore or STORE_001."
            ),
            "tools_called": [],
        }
    }

def respond(state: AgentState) -> dict:
    """Return deterministic output without allowing the LLM to rewrite it."""
    tool_output = state["tool_output"]
    markdown = tool_output["markdown"]

    if not tool_output.get("tools_called"):
        return {"reply": markdown}

    if tool_output["tools_called"] == ["mcp_sql_read_query"]:
        lead_in = "Here are the results of the read-only ad-hoc data query."
    else:
        lead_in = (
            "Here is the deterministic analysis based on the RCA playbook."
        )

    return {
        "reply": f"{lead_in}\n\n{markdown}"
    }

def build_graph():
    """Build and compile the conversational RCA graph."""
    graph_builder = StateGraph(AgentState)

    graph_builder.add_node("understand", understand)
    graph_builder.add_node("resolve_context", resolve_context)
    graph_builder.add_node(
        "execute_deterministic_tool",
        execute_deterministic_tool,
    )
    graph_builder.add_node("respond", respond)

    graph_builder.add_edge(START, "understand")
    graph_builder.add_edge("understand", "resolve_context")
    graph_builder.add_edge("resolve_context", "execute_deterministic_tool")
    graph_builder.add_edge(
        "execute_deterministic_tool",
        "respond",
    )
    graph_builder.add_edge("respond", END)

    # MemorySaver keeps context for the lifetime of this Python process.
    # The frontend will provide a thread_id for each chat session.
    return graph_builder.compile(checkpointer=MemorySaver())


graph = build_graph()