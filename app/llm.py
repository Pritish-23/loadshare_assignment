"""Create the configured chat model for the agent."""

import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI


def get_llm() -> ChatOpenAI:
    """Return the configured OpenAI chat model.

    The API key is read by langchain-openai from OPENAI_API_KEY after
    load_dotenv() loads the local .env file.
    """
    load_dotenv()

    provider = os.getenv("LLM_PROVIDER")
    model_name = os.getenv("LLM_MODEL")

    if provider != "openai":
        raise ValueError(
            "This project is currently configured only for "
            "LLM_PROVIDER=openai."
        )

    if not model_name:
        raise ValueError("LLM_MODEL is missing from the .env file.")

    return ChatOpenAI(
        model=model_name,
        temperature=0,
    )