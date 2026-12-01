"""Shared LLM configuration for MopBot9000.

Every agent gets its chat model from get_llm(), so the provider, model
and API key are configured in one place.
"""

import os
from functools import lru_cache

from dotenv import load_dotenv
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_groq import ChatGroq

# Read .env into the environment once, when this module is first imported.
load_dotenv()

# Groq retires models over time: check console.groq.com/docs/models and
# update this, or set GROQ_MODEL in .env to override it without a code change.
DEFAULT_MODEL = "openai/gpt-oss-120b"


@lru_cache(maxsize=None)
def get_llm(model: str | None = None, temperature: float = 0.0) -> BaseChatModel:
    """Return a shared Groq chat model.

    Args:
        model: Groq model name. Falls back to the GROQ_MODEL env var,
            then to DEFAULT_MODEL.
        temperature: 0.0 (default) gives consistent, repeatable answers,
            which suits classification and extraction. Raise it for
            more varied wording.

    Raises:
        RuntimeError: if GROQ_API_KEY is not set.

    Calls with the same arguments return the same cached instance.
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is not set. Copy .env.example to .env and add your key "
            "from https://console.groq.com/keys"
        )

    model_name = model or os.getenv("GROQ_MODEL") or DEFAULT_MODEL

    return ChatGroq(
        model=model_name,
        temperature=temperature,
        api_key=api_key,
        max_retries=2,  # retry brief network errors and rate limits
    )