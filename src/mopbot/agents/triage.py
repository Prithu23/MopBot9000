"""Triage Agent: classify a customer message and extract the key facts.

Use triage(message) directly, or triage_node(state) as a LangGraph node.
"""

import re
from datetime import date
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field, field_validator

from mopbot.llm import get_llm

IssueType = Literal["error_code", "warranty", "hardware", "connectivity", "maintenance", "general"]


class TriageResult(BaseModel):
    """Structured triage of one customer message."""

    issue_type: IssueType = Field(description=(
        "error_code: the robot shows an error code like E03. "
        "warranty: coverage, claims, repairs or returns. "
        "hardware: physical fault or noise with no error code. "
        "connectivity: Wi-Fi, app or pairing. "
        "maintenance: cleaning, parts, filters, brushes. "
        "general: anything else."
    ))
    model: str | None = Field(None, description="Product model, e.g. 'Zephyr S3'. null if not mentioned.")
    error_code: str | None = Field(None, description="Error code like 'E03'. null if none mentioned.")
    purchase_date: str | None = Field(None, description=(
        "Purchase date as YYYY-MM-DD. null if the customer does not say when they bought it. "
        "Never guess."
    ))
    customer_request: str = Field(description="One short sentence: what the customer wants.")

    @field_validator("error_code")
    @classmethod
    def normalize_error_code(cls, v):
        """'e3', 'E3', 'error 03' -> 'E03'. Anything that isn't a code -> None."""
        if v is None:
            return None
        m = re.search(r"(\d{1,2})", v)
        return f"E{int(m.group(1)):02d}" if m else None

    @field_validator("purchase_date")
    @classmethod
    def valid_iso_date(cls, v):
        """Keep only real YYYY-MM-DD dates. A bad date is worse than no date."""
        if v is None:
            return None
        try:
            return date.fromisoformat(v).isoformat()
        except ValueError:
            return None


SYSTEM_PROMPT = """You are the triage step of a support assistant for Zephyr robot vacuums.
Classify the customer's message and extract facts. Today's date is {today}.

Rules:
- Extract only what the customer actually says. If a fact is not stated, use null.
- Convert stated purchase dates to YYYY-MM-DD. Resolve relative dates ("last March",
  "two months ago") using today's date. If only the month is known, use the 1st of
  that month. If no year can be worked out, use null.
- Error codes look like E03. If the customer writes "error 4" or "e4", return "E04".
- If the customer names only "S3", the model is "Zephyr S3".
- Do not answer the question. Only triage it."""


def triage(message: str, today: date | None = None) -> TriageResult:
    """Triage one customer message."""
    today = today or date.today()
    llm = get_llm().with_structured_output(TriageResult)
    return llm.invoke([
        SystemMessage(SYSTEM_PROMPT.format(today=today.isoformat())),
        HumanMessage(message),
    ])


def triage_node(state: dict) -> dict:
    """LangGraph node. Reads state["customer_message"], writes state["triage"].

    The key names must match the team's shared graph state.
    """
    return {"triage": triage(state["customer_message"])}
