"""Create the configured chat model for the agent."""

import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI


def get_setting(name: str) -> str | None:
    """Read a setting from environment variables or Streamlit Secrets."""
    value = os.getenv(name)

    if value:
        return value

    # Streamlit Cloud provides secrets through st.secrets rather than
    # necessarily exposing them as normal environment variables.
    try:
        from streamlit import secrets

        return secrets.get(name)
    except Exception:
        # Normal local FastAPI usage does not require Streamlit Secrets.
        return None


def get_llm() -> ChatOpenAI:
    """Return the configured OpenAI chat model."""
    load_dotenv()

    provider = get_setting("LLM_PROVIDER")
    model_name = get_setting("LLM_MODEL")

    if provider != "openai":
        raise ValueError(
            "This project is currently configured only for "
            "LLM_PROVIDER=openai."
        )

    if not model_name:
        raise ValueError("LLM_MODEL is missing from the configuration.")

    return ChatOpenAI(
        model=model_name,
        temperature=0,
    )