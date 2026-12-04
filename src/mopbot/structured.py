"""Ask the shared Groq model for a Pydantic object, with a per-request timeout.

`get_llm().bind(timeout=...)` placed before `with_structured_output()` silently
drops the timeout, so it is bound onto the model step inside the chain instead.
"""

import json
import os
import re
import time

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableSequence
from pydantic import BaseModel

from mopbot.llm import get_llm

LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "60"))


def structured(schema: type[BaseModel], temperature: float = 0.0, timeout: float = LLM_TIMEOUT,
               method: str = "function_calling"):
    chain = get_llm(temperature=temperature).with_structured_output(schema, method=method)
    if isinstance(chain, RunnableSequence):
        return RunnableSequence(chain.first.bind(timeout=timeout), *chain.middle, chain.last)
    return chain


RATE_LIMIT_RETRIES = 5


def _invoke(chain, messages):
    """Invoke, waiting out Groq's per-minute token limit (free tier: 8k tokens/min)."""
    for attempt in range(RATE_LIMIT_RETRIES + 1):
        try:
            return chain.invoke(messages)
        except Exception as exc:
            if type(exc).__name__ != "RateLimitError" or attempt == RATE_LIMIT_RETRIES:
                raise
            m = re.search(r"try again in ([\d.]+)(ms|s)", str(exc))
            wait = (float(m.group(1)) / (1000 if m.group(2) == "ms" else 1)) if m else 10
            time.sleep(min(wait + 1, 60))


def ask(schema: type[BaseModel], system: str, user: str, temperature: float = 0.0) -> BaseModel:
    """One structured LLM call.

    Tries tool calling first. If the model answers in prose instead of calling the
    tool (Groq: "tool_use_failed"), or the reply doesn't fit the schema, asks again
    in JSON mode with the schema spelled out in the prompt.
    """
    messages = [SystemMessage(system), HumanMessage(user)]
    try:
        return _invoke(structured(schema, temperature), messages)
    except Exception as exc:
        if type(exc).__name__ in {"APITimeoutError", "AuthenticationError", "RateLimitError"}:
            raise
    json_system = (f"{system}\n\nReply with ONE JSON object only, matching this JSON schema:\n"
                   f"{json.dumps(schema.model_json_schema())}")
    try:
        return _invoke(structured(schema, temperature, method="json_mode"),
                       [SystemMessage(json_system), HumanMessage(user)])
    except Exception as exc:
        if type(exc).__name__ in {"APITimeoutError", "AuthenticationError", "RateLimitError"}:
            raise
    # Last try: tool calling again, slightly warmer so the model doesn't repeat the same reply.
    return _invoke(structured(schema, min(temperature + 0.3, 1.0)), messages)
