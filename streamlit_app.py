"""Streamlit interface for the Loadshare Delivery Operations RCA Agent."""

from uuid import uuid4

import streamlit as st

from app.graph import graph


st.set_page_config(
    page_title="Loadshare RCA Agent",
    page_icon="📦",
    layout="centered",
)

st.title("Delivery Operations RCA Agent")
st.caption(
    "Ask about city, store, hour-level OR2A, or an open-ended data question."
)


def start_new_session() -> None:
    """Clear displayed messages and create a new LangGraph thread ID."""
    st.session_state.session_id = str(uuid4())
    st.session_state.messages = []


if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid4())

if "messages" not in st.session_state:
    st.session_state.messages = []


if st.button("New session"):
    start_new_session()
    st.rerun()


if not st.session_state.messages:
    st.info(
        "Try: “How did Bangalore do on 2026-04-22?”\n\n"
        "Then: “Walk me through the morning hours at STORE 1.”"
    )


for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

        if message["role"] == "assistant":
            with st.expander("Debug details"):
                st.json(message["debug"])


prompt = st.chat_input("Ask a delivery-operations question...")

if prompt:
    st.session_state.messages.append(
        {
            "role": "user",
            "content": prompt,
        }
    )

    with st.chat_message("user"):
        st.markdown(prompt)

    config = {
        "configurable": {
            "thread_id": st.session_state.session_id,
        }
    }

    with st.chat_message("assistant"):
        with st.spinner("Analysing delivery operations data..."):
            try:
                result = graph.invoke(
                    {"user_message": prompt},
                    config=config,
                )

                tool_output = result.get("tool_output", {})
                debug = {
                    "intent": result.get("parsed", {}).get("intent"),
                    "resolved_entities": tool_output.get(
                        "resolved_entities",
                        result.get("resolved", {}),
                    ),
                    "tools_called": tool_output.get("tools_called", []),
                }

                st.markdown(result["reply"])

                with st.expander("Debug details"):
                    st.json(debug)

                st.session_state.messages.append(
                    {
                        "role": "assistant",
                        "content": result["reply"],
                        "debug": debug,
                    }
                )
            except Exception as error:
                message = (
                    "The agent could not complete this request. "
                    f"Details: {error}"
                )
                st.error(message)

                st.session_state.messages.append(
                    {
                        "role": "assistant",
                        "content": message,
                        "debug": {
                            "intent": None,
                            "resolved_entities": {},
                            "tools_called": [],
                        },
                    }
                )